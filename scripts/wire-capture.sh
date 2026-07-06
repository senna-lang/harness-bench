#!/usr/bin/env bash
# Capture the raw wire-level request/response bodies each harness sends to the model,
# via a TCP tap on 127.0.0.1:11434 (real `ollama serve` moved to 127.0.0.1:11435).
# Run on the pod, after pod-bootstrap.sh. Self-contained PATH (fresh SSH session safe).
set -u
export PATH="$HOME/.local/bin:$PATH"

MODEL="${BENCH_MODEL:-qwen3c-30b-bench}"
BENCH_BASE="${BENCH_BASE:-/workspace/harness-bench}"
PACK="$BENCH_BASE/local-coding-agent-evals/agent-problem-pack"
HERE="$(cd "$(dirname "$0")" && pwd)"
# Land alongside the same campaign's bench data: results/<date>-<model-slug>/wire-capture/
source "$HERE/run_env.sh"
resolve_run_dir "$BENCH_BASE"
OUT="$RUN_DIR/wire-capture"; mkdir -p "$OUT"
PROB="problem-01-tokenizer-regression"

CLAUDE_ISO_DIR="$BENCH_BASE/.claude-iso-config"; mkdir -p "$CLAUDE_ISO_DIR"
chmod -R a+rwX "$CLAUDE_ISO_DIR" 2>/dev/null || true

set_cmd() {
  case "$1" in
    claude)   CMD=(runuser -u bench -- env "HOME=/home/bench" "PATH=$PATH" "CLAUDE_CONFIG_DIR=$CLAUDE_ISO_DIR" ollama launch claude --model "$MODEL" -- --output-format json --permission-mode bypassPermissions -p) ;;
    codex)    CMD=(ollama launch codex    --model "$MODEL" -- exec --json --dangerously-bypass-approvals-and-sandbox --skip-git-repo-check) ;;
    qwen)     CMD=(ollama launch qwen     --model "$MODEL" -- --yolo --output-format json) ;;
    opencode) CMD=(ollama launch opencode --model "$MODEL" -- run --format json --auto) ;;
    pi)       CMD=(ollama launch pi       --model "$MODEL" -- --mode json --no-context-files --no-extensions --no-skills -p) ;;
  esac
}

cd "$PACK" || { echo "pack not found: $PACK"; exit 1; }

for h in claude codex qwen opencode pi; do
  echo "==== $h ===="
  run="wiretap-${h}"
  rundir="runs/${PROB}/${run}"
  rm -rf "$rundir"
  uv run python scripts/pack_tools.py prepare "$PROB" "$run" >/dev/null 2>&1
  ws="$PACK/$rundir/workspace"
  chmod -R a+rwX "$ws" 2>/dev/null || true
  prompt="$(cat "$PACK/$rundir/artifacts/task-prompt.txt")"

  # fresh tap per harness, tagged, so captured files are attributable
  pkill -f "tap_proxy.py" 2>/dev/null || true
  sleep 1
  TAP_TAG="$h" setsid nohup python3 "$HERE/tap_proxy.py" 11434 11435 "$OUT" >"/tmp/tap-$h.log" 2>&1 < /dev/null &
  disown
  sleep 1

  set_cmd "$h"
  raw="$OUT/${h}.stdout.json"
  ( cd "$ws" && timeout -k 30 300 "${CMD[@]}" "$prompt" ) >"$raw" 2>"$OUT/${h}.stderr.txt"
  echo "  exit=$? stdout_bytes=$(wc -c <"$raw" | tr -d ' ')"
  sleep 1
done

pkill -f "tap_proxy.py" 2>/dev/null || true
echo "done. captures in $OUT"
ls -la "$OUT"
