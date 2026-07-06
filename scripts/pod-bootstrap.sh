#!/usr/bin/env bash
# RunPod GPU pod bootstrap for the harness-bench (all-in-cloud).
# Run this ONCE inside a fresh RunPod pod (Ubuntu, CUDA base image) over SSH.
# Installs: ollama + model + 5 harnesses + the agent-problem-pack.
#
# Usage:  bash pod-bootstrap.sh
# Env overrides:
#   BENCH_MODEL_TAG   ollama tag to pull   (default: qwen3-coder:30b  == Qwen3-Coder-30B-A3B)
#   BENCH_NUM_CTX     context window       (default: 32768)
set -euo pipefail

BENCH_MODEL_TAG="${BENCH_MODEL_TAG:-qwen3-coder:30b}"
BENCH_NUM_CTX="${BENCH_NUM_CTX:-32768}"
BENCH_BASE="${BENCH_BASE:-/workspace/harness-bench}"   # /workspace is RunPod's persistent volume
BENCH_MODEL="qwen3c-30b-bench"

echo "==> [1/6] system deps (node, git, python/uv, jq)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq curl git jq build-essential ca-certificates zstd >/dev/null
# Node 20 (for npm-based harnesses)
if ! command -v node >/dev/null; then
  curl -fsSL https://deb.nodesource.com/setup_20.x | bash - >/dev/null 2>&1
  apt-get install -y -qq nodejs >/dev/null
fi
# uv (pack uses `uv run pytest`)
if ! command -v uv >/dev/null; then
  curl -fsSL https://astral.sh/uv/install.sh | sh >/dev/null 2>&1
  export PATH="$HOME/.local/bin:$PATH"
fi
echo "    node $(node -v) / npm $(npm -v) / uv $(uv --version 2>&1 | head -1)"

# claude refuses --permission-mode bypassPermissions as root/sudo (hard security check,
# no env/flag bypass — confirmed via anthropics/claude-code issues #9184/#58150/#3490).
# This pod runs everything as root by default, so create a plain user for claude's runs
# only; the other 4 harnesses are unaffected and stay on root. User-authorized 2026-07-02.
if ! id -u bench >/dev/null 2>&1; then
  useradd -m -s /bin/bash bench
  echo "    created non-root user 'bench' for claude's headless runs"
fi

echo "==> [2/6] ollama"
if ! command -v ollama >/dev/null; then
  curl -fsSL https://ollama.com/install.sh | sh
fi
# Pin model storage onto the persistent Volume Disk (/workspace). Ollama defaults to
# $HOME/.ollama/models, which lands on the ephemeral Container Disk (default 20GB on
# RunPod) — the ~19GB model would nearly fill or overflow that on its own.
mkdir -p "$BENCH_BASE"
export OLLAMA_MODELS="$BENCH_BASE/ollama-models"
mkdir -p "$OLLAMA_MODELS"
# start server in background (GPU auto-detected)
pkill -f 'ollama serve' 2>/dev/null || true
nohup ollama serve >/tmp/ollama.log 2>&1 &
sleep 5
ollama --version
echo "    waiting for GPU-backed server..."
until curl -sf http://127.0.0.1:11434/api/tags >/dev/null; do sleep 2; done

echo "==> [3/6] pull model: $BENCH_MODEL_TAG"
ollama pull "$BENCH_MODEL_TAG"

echo "==> [4/6] bake bench Modelfile (num_ctx=$BENCH_NUM_CTX, temp=0)"
cat >"$BENCH_BASE/Modelfile" <<EOF
FROM $BENCH_MODEL_TAG
PARAMETER num_ctx $BENCH_NUM_CTX
PARAMETER temperature 0
EOF
ollama create "$BENCH_MODEL" -f "$BENCH_BASE/Modelfile"
ollama show "$BENCH_MODEL" --parameters | grep -E 'num_ctx|temperature' || true

echo "    warming up model to load it into memory (ollama ps is empty until loaded)..."
ollama run "$BENCH_MODEL" "hi" >/dev/null 2>&1 || true
echo "    asserting GPU-resident load (ollama ps PROCESSOR column)..."
PS_LINE="$(ollama ps | grep "$BENCH_MODEL" || true)"
echo "    $PS_LINE"
if [ -z "$PS_LINE" ]; then
  echo "FATAL: '$BENCH_MODEL' not listed in 'ollama ps' after warm-up — model failed to load." >&2
  exit 1
fi
if ! echo "$PS_LINE" | grep -q '100% GPU'; then
  echo "FATAL: '$BENCH_MODEL' is not 100% GPU-resident (partial/CPU fallback detected)." >&2
  echo "        A CPU fallback makes 30B unusably slow and silently inflates GPU billing." >&2
  echo "        PROCESSOR column was: $(echo "$PS_LINE" | awk '{print $NF, $(NF-1)}')" >&2
  exit 1
fi
echo "    OK: 100% GPU-resident"

echo "==> [5/6] install 5 harnesses (npm globals; names verified on Mac 2026-07-01)"
npm i -g @anthropic-ai/claude-code @openai/codex @qwen-code/qwen-code @earendil-works/pi-coding-agent opencode-ai 2>&1 | tail -3 || true
echo "    versions:"
for h in claude codex qwen pi opencode; do printf "    %-9s " "$h"; ($h --version 2>&1 | head -1) || echo "MISSING"; done

echo "==> [6/6] clone agent-problem-pack"
if [ ! -d "$BENCH_BASE/local-coding-agent-evals" ]; then
  git clone --depth 1 https://github.com/rasbt/local-coding-agent-evals "$BENCH_BASE/local-coding-agent-evals"
fi
cd "$BENCH_BASE/local-coding-agent-evals/agent-problem-pack"
uv sync >/dev/null 2>&1 || true

echo ""
echo "==================== BOOTSTRAP DONE ===================="
echo "model:   $BENCH_MODEL  (from $BENCH_MODEL_TAG)"
echo "pack:    $BENCH_BASE/local-coding-agent-evals/agent-problem-pack"
echo "next:    bash run-bench.sh smoke   # 5x1 gate check on the 30B"
