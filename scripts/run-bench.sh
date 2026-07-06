#!/usr/bin/env bash
# Harness token bench runner (all-in-cloud). Run inside the RunPod pod after pod-bootstrap.sh.
#
#   bash run-bench.sh smoke   # 5 harness x problem-01, k=1  -> gate check on the 30B
#   bash run-bench.sh full    # 5 harness x 5 problems, k=3  -> production data
#
# Emits per-run raw JSON + normalized usage.json, and a results CSV + gate summary.
set -u

# pod-bootstrap.sh's `export PATH=...` for uv only applied to its own process; a fresh
# non-interactive SSH session (like the one running this script) doesn't source
# ~/.bashrc/~/.profile, so uv would otherwise be "command not found" here.
export PATH="$HOME/.local/bin:$PATH"

MODE="${1:-smoke}"
MODEL="${BENCH_MODEL:-qwen3c-30b-bench}"
MODEL_TAG="${BENCH_MODEL_TAG:-qwen3-coder:30b}"
NUM_CTX="${BENCH_NUM_CTX:-32768}"
BENCH_BASE="${BENCH_BASE:-/workspace/harness-bench}"
PACK="$BENCH_BASE/local-coding-agent-evals/agent-problem-pack"
HERE="$(cd "$(dirname "$0")" && pwd)"
# Versioned, self-describing output dir: results/<date>-<model-slug>/{raw,...}.
# resolve_run_dir sets RUN_ID + RUN_DIR; raw per-run JSON goes under raw/.
source "$HERE/run_env.sh"
resolve_run_dir "$BENCH_BASE"
OUT="$RUN_DIR/raw"; mkdir -p "$OUT"
CAP="${BENCH_CAP:-900}"        # per-run wall-clock cap (s)
gt() { if command -v gtimeout >/dev/null; then gtimeout "$@"; else timeout "$@"; fi; }

# config isolation (Mac smoke found claude injects ~/.claude/CLAUDE.md+agents+skills,
# inflating input tokens 26237->20370 once isolated; must not leak into the bench)
CLAUDE_ISO_DIR="$BENCH_BASE/.claude-iso-config"; mkdir -p "$CLAUDE_ISO_DIR"

# claude refuses --permission-mode bypassPermissions as root (pod-bootstrap.sh creates
# 'bench' for this). It needs write access to its config dir and, per-run, the workspace.
chmod -R a+rwX "$CLAUDE_ISO_DIR" 2>/dev/null || true

HARNESSES=(claude codex qwen opencode pi)
# narrow, package-specific patterns for post-run orphan cleanup (avoid bare "pi"/"codex"
# collisions with unrelated processes; never matches "ollama serve" or this script itself)
declare -A ORPHAN_PATTERN=(
  [claude]="claude-code"
  [codex]="codex"
  [qwen]="qwen-code"
  [opencode]="opencode"
  [pi]="pi-coding-agent"
)
if [ "$MODE" = "smoke" ]; then
  PROBLEMS=(problem-01-tokenizer-regression); K=1
else
  PROBLEMS=(problem-01-tokenizer-regression problem-02-shell-command-injection \
            problem-03-cross-platform-task-path problem-04-import-error-after-refactor \
            problem-05-mutable-default-cache); K=3
fi

# headless arg array per harness (prompt appended by caller)
set_cmd() {
  case "$1" in
    claude)   CMD=(runuser -u bench -- env "HOME=/home/bench" "PATH=$PATH" "CLAUDE_CONFIG_DIR=$CLAUDE_ISO_DIR" ollama launch claude --model "$MODEL" -- --output-format json --permission-mode bypassPermissions -p) ;;
    codex)    CMD=(ollama launch codex    --model "$MODEL" -- exec --json --dangerously-bypass-approvals-and-sandbox --skip-git-repo-check) ;;
    qwen)     CMD=(ollama launch qwen     --model "$MODEL" -- --yolo --output-format json) ;;
    opencode) CMD=(ollama launch opencode --model "$MODEL" -- run --format json --auto) ;;
    pi)       CMD=(ollama launch pi       --model "$MODEL" -- --mode json --no-context-files --no-extensions --no-skills -p) ;;
  esac
}

# record the exact environment + live harness versions for this campaign
write_manifest "$RUN_DIR" "$MODEL" "$MODEL_TAG" "$NUM_CTX" "$MODE" "$K" "${PROBLEMS[*]}"

CSV="$RUN_DIR/results-$MODE.csv"
echo "harness,problem,k,pytest_exit,pass,input_tokens,output_tokens,exact,wall_s,raw_bytes" >"$CSV"

cd "$PACK" || { echo "pack not found: $PACK"; exit 1; }

for prob in "${PROBLEMS[@]}"; do
  for h in "${HARNESSES[@]}"; do
    for k in $(seq 1 "$K"); do
      run="${h}-${MODE}-k${k}"
      rundir="runs/${prob}/${run}"
      rm -rf "$rundir"
      uv run python scripts/pack_tools.py prepare "$prob" "$run" >/dev/null 2>&1
      ws="$PACK/$rundir/workspace"
      chmod -R a+rwX "$ws" 2>/dev/null || true  # bench (claude) needs write access; harmless for root-run harnesses
      prompt="$(cat "$PACK/$rundir/artifacts/task-prompt.txt")"
      raw="$OUT/${prob}__${run}.raw.json"

      set_cmd "$h"
      pattern="${ORPHAN_PATTERN[$h]}"
      before_pids="$(pgrep -f "$pattern" 2>/dev/null || true)"
      t0=$(date +%s)
      ( cd "$ws" && gt -k 30 "$CAP" "${CMD[@]}" "$prompt" ) >"$raw" 2>"$OUT/${prob}__${run}.stderr.txt"
      t1=$(date +%s)

      # orphan cleanup: some harnesses (esp. opencode) spawn a background server that
      # outlives the CLI process. Kill only NEW processes matching this harness's
      # pattern that weren't already running before this run started.
      after_pids="$(pgrep -f "$pattern" 2>/dev/null || true)"
      orphans="$(comm -13 <(echo "$before_pids" | sort -u) <(echo "$after_pids" | sort -u) 2>/dev/null || true)"
      if [ -n "$orphans" ]; then
        echo "    cleanup: killing leftover ${h} process(es): $(echo "$orphans" | tr '\n' ' ')" >&2
        kill -TERM $orphans 2>/dev/null || true
        sleep 1
        kill -KILL $orphans 2>/dev/null || true
      fi

      # normalize usage into the pack artifact
      python3 "$HERE/normalize_usage.py" "$h" "$raw" "$PACK/$rundir/artifacts/usage.json" "$MODEL" >/dev/null 2>&1
      itok=$(jq -r '.input_tokens // ""'  "$PACK/$rundir/artifacts/usage.json" 2>/dev/null)
      otok=$(jq -r '.output_tokens // ""' "$PACK/$rundir/artifacts/usage.json" 2>/dev/null)
      exact=$(jq -r '.exact // false'     "$PACK/$rundir/artifacts/usage.json" 2>/dev/null)

      # capture = run the problem's verify command (pytest); exit 0 = pass
      uv run python scripts/pack_tools.py capture "$rundir" >/dev/null 2>&1
      pex=$(grep -m1 'exit_code=' "$PACK/$rundir/artifacts/verification.txt" | sed 's/exit_code=//')
      pass=$([ "$pex" = "0" ] && echo 1 || echo 0)

      echo "${h},${prob},${k},${pex},${pass},${itok},${otok},${exact},$((t1-t0)),$(wc -c <"$raw" | tr -d ' ')" | tee -a "$CSV"
    done
  done
done

echo ""
echo "==================== GATE SUMMARY ($MODE) ===================="
python3 - "$CSV" <<'PY'
import csv, sys, collections
rows=list(csv.DictReader(open(sys.argv[1])))
byh=collections.defaultdict(lambda:[0,0])
for r in rows:
    byh[r['harness']][0]+=int(r['pass']); byh[r['harness']][1]+=1
print(f"{'harness':10} {'pass/total':>10}  gate")
for h,(p,t) in byh.items():
    verdict = "OK(Mac/cloud viable)" if t and p/t>=0.8 else "NG(model can't drive)"
    print(f"{h:10} {p:>4}/{t:<5}  {verdict}")
print("\nCSV:", sys.argv[1])
PY
