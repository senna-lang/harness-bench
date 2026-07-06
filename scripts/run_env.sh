#!/usr/bin/env bash
# Shared run-environment helpers for the harness-bench.
# Sourced by run-bench.sh and wire-capture.sh so every campaign lands in a
# self-describing, versioned results directory: results/<date>-<model-slug>/.
#
# The date answers "いつ (when)"; manifest.json answers "どのバージョン (which
# versions)" — 5 independent harness versions can't live in a dir name, so they
# go in the manifest, captured live via `<harness> --version` at bench time.
#
# Env overrides:
#   BENCH_RUN_ID     force a run-id (default: <YYYY-MM-DD>-<model-slug>)
#   BENCH_MODEL_TAG  ollama source tag, used for the slug (default: qwen3-coder:30b)
#   BENCH_MODEL      baked ollama model actually launched (default: qwen3c-30b-bench)

# Resolve RUN_ID + RUN_DIR into the caller's shell. Creates RUN_DIR.
# Usage: resolve_run_dir "$BENCH_BASE"   ->   sets RUN_ID, RUN_DIR
resolve_run_dir() {
  local base="$1"
  local tag="${BENCH_MODEL_TAG:-qwen3-coder:30b}"
  local slug
  slug="$(printf '%s' "$tag" | tr ':/' '--' | tr -cs 'a-zA-Z0-9._-' '-')"
  RUN_ID="${BENCH_RUN_ID:-$(date +%Y-%m-%d)-${slug}}"
  RUN_DIR="$base/results/$RUN_ID"
  mkdir -p "$RUN_DIR"
}

# Write results/<run>/manifest.json capturing the live environment + harness versions.
# Idempotent: safe to call from both smoke and full invocations (env is identical).
# Usage: write_manifest "$RUN_DIR" "$MODEL" "$MODEL_TAG" "$NUM_CTX" "$MODE" "$K" "problem-a problem-b ..."
write_manifest() {
  local run_dir="$1" model="$2" tag="$3" num_ctx="$4" mode="$5" k="$6" problems="$7"
  local gpu="unknown"
  if command -v nvidia-smi >/dev/null 2>&1; then
    gpu="$(nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>/dev/null | head -1 | sed 's/, / /')"
  fi

  # capture live harness versions (best-effort; "?" if a harness is missing).
  # plain vars, not an associative array, so this also runs on macOS bash 3.2.
  local hv
  harness_version() { hv="$( ("$1" --version 2>/dev/null | head -1) || true )"; [ -z "$hv" ] && hv="?"; printf '%s' "$hv"; }
  local v_claude v_codex v_qwen v_pi v_opencode
  v_claude="$(harness_version claude)"
  v_codex="$(harness_version codex)"
  v_qwen="$(harness_version qwen)"
  v_pi="$(harness_version pi)"
  v_opencode="$(harness_version opencode)"

  # Build/merge the manifest via python3 (portable, and RUN_ID is date-based so a
  # smoke run followed by a full run share one dir — merge modes/k/problems rather
  # than overwrite, so both invocations stay recorded). temperature is baked into
  # the Modelfile (default 0) and reproducibility-relevant, so it is recorded here.
  MF_RUN_ID="$(basename "$run_dir")" MF_DATE="$(date +%Y-%m-%d)" \
  MF_GENERATED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
  MF_MODE="$mode" MF_K="$k" MF_TAG="$tag" MF_MODEL="$model" MF_NUM_CTX="$num_ctx" \
  MF_TEMP="${BENCH_TEMPERATURE:-0}" MF_DISPLAY="${BENCH_MODEL_DISPLAY:-$tag}" \
  MF_PROVIDER="${BENCH_PROVIDER:-unknown}" MF_GPU="$gpu" MF_PROBLEMS="$problems" \
  MF_V_CLAUDE="$v_claude" MF_V_CODEX="$v_codex" MF_V_QWEN="$v_qwen" \
  MF_V_PI="$v_pi" MF_V_OPENCODE="$v_opencode" \
  python3 - "$run_dir/manifest.json" <<'PY'
import json, os, sys
path = sys.argv[1]
e = os.environ.get
try:
    with open(path) as f:
        m = json.load(f)
except (FileNotFoundError, ValueError):
    m = {}

mode = e("MF_MODE"); k = int(e("MF_K"))
probs = [p for p in e("MF_PROBLEMS", "").split() if p]

modes = m.get("modes", [])
if mode not in modes:
    modes.append(mode)
k_map = m.get("k", {}); k_map[mode] = k
prob_union = sorted(set(m.get("problems", [])) | set(probs))

m.update({
    "run_id": e("MF_RUN_ID"),
    "date": e("MF_DATE"),
    "generated_at": e("MF_GENERATED_AT"),
    "modes": modes,
    "k": k_map,
    "model": {
        "display": e("MF_DISPLAY"),
        "ollama_tag": e("MF_TAG"),
        "bench_name": e("MF_MODEL"),
        "num_ctx": int(e("MF_NUM_CTX")),
        "temperature": float(e("MF_TEMP")),
    },
    "hardware": {"provider": e("MF_PROVIDER"), "gpu": e("MF_GPU")},
    "problems": prob_union,
    "harness_versions": {
        "claude": e("MF_V_CLAUDE"), "codex": e("MF_V_CODEX"),
        "qwen": e("MF_V_QWEN"), "pi": e("MF_V_PI"), "opencode": e("MF_V_OPENCODE"),
    },
})
with open(path, "w") as f:
    json.dump(m, f, indent=2, ensure_ascii=False)
    f.write("\n")
PY
  echo "    wrote manifest: $run_dir/manifest.json"
}
