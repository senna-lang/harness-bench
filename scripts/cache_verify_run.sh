#!/usr/bin/env bash
# llama-server を起動し(cache on/off の2条件)、cache_verify_requests.py で2ターン分の
# prompt 処理時間を記録する。pod 上、/workspace/llamacpp-cache-test/ 前提で実行する。
set -euo pipefail

BASE=/workspace/llamacpp-cache-test
MODEL="$BASE/models/Qwen3-Coder-30B-A3B-Instruct-Q4_K_M.gguf"
BIN="$BASE/llama.cpp/build/bin/llama-server"
PREFIX_FILE="$BASE/claude-prefix-combined.txt"
RESULTS="$BASE/results"
MODE="$1"   # on | off
PORT=8090

mkdir -p "$RESULTS"

EXTRA_FLAGS=()
if [ "$MODE" = "off" ]; then
  EXTRA_FLAGS+=(--no-cache-prompt)
fi

echo "==> starting llama-server (cache=$MODE)"
"$BIN" -m "$MODEL" --port "$PORT" -c 32768 -ngl 999 -np 1 --log-verbosity 1 \
  "${EXTRA_FLAGS[@]}" > "$RESULTS/server-$MODE.log" 2>&1 &
SERVER_PID=$!

cleanup() { kill "$SERVER_PID" 2>/dev/null || true; wait "$SERVER_PID" 2>/dev/null || true; }
trap cleanup EXIT

echo "==> waiting for server health"
for i in $(seq 1 120); do
  if curl -sf "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then break; fi
  sleep 2
done
curl -sf "http://127.0.0.1:$PORT/health" || { echo "FATAL: server never became healthy"; exit 1; }

echo "==> running 2-turn request (cache=$MODE)"
python3 "$BASE/cache_verify_requests.py" "$PREFIX_FILE" "$MODE" "$PORT" "$RESULTS/result-$MODE.json"

echo "==> done (cache=$MODE)"
