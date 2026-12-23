#!/usr/bin/env bash
# Run a trained model on the Mac as a local server (OpenAI-style API on port 8080).
# rewrite.py, compare.py, new_day.py --from-model and my_voice_mcp.py all talk to it.
#
#   ./serve.sh v2          # serves the GGUF in runs/v2
#
# Needs llama.cpp: brew install llama.cpp
set -euo pipefail
cd "$(dirname "$0")"

NAME="${1:?usage: ./serve.sh RUN_NAME  (a folder under runs/)}"
models() { find "runs/$NAME" -name '*.gguf' ! -iname '*mmproj*' 2>/dev/null; }
GGUF=$(models | grep -i q4_k_m | head -1 || true)
[ -n "$GGUF" ] || GGUF=$(models | head -1)
[ -n "$GGUF" ] || { echo "No .gguf in runs/$NAME. Fetch it first: ./cloud.sh pull $NAME"; exit 1; }

echo "serving $GGUF on http://localhost:8080 (Ctrl-C to stop)"
exec llama-server -m "$GGUF" --port 8080 --jinja -c 8192 -ngl 99 \
    --chat-template-kwargs '{"enable_thinking": false}'
