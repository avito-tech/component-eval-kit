#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

server=.runtime/llama-server
weights=.runtime/models/Qwen3-4B-Instruct-2507-Q4_K_M.gguf
if [[ ! -x "$server" || ! -f "$weights" ]]; then
  printf '%s\n' "The local llama-server and Qwen weights are required in .runtime/." >&2
  exit 1
fi

model_port=11435
"$server" -m "$weights" --alias qwen3-4b-instruct-2507 --host 127.0.0.1 \
  --port "$model_port" --ctx-size 2048 --parallel 1 --no-webui > .runtime/model.log 2>&1 &
model_pid=$!
trap 'kill "$model_pid" 2>/dev/null || true; wait "$model_pid" 2>/dev/null || true' EXIT

for attempt in {1..120}; do
  if ! kill -0 "$model_pid" 2>/dev/null; then
    printf '%s\n' "The local model failed to start. See .runtime/model.log." >&2
    exit 1
  fi
  if curl --noproxy '*' --max-time 1 -fs "http://127.0.0.1:$model_port/health" > /dev/null; then
    python3 app.py --model-port "$model_port" "$@"
    exit 0
  fi
  sleep 0.25
done

printf '%s\n' "The local model did not become ready. See .runtime/model.log." >&2
exit 1
