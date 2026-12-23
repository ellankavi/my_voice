#!/usr/bin/env bash
# Runs on the GPU box (./cloud.sh setup): Python packages for training, and the
# build tools that Unsloth needs to compile llama.cpp for the GGUF export.
set -euo pipefail

if command -v apt-get >/dev/null && [ "$(id -u)" = 0 ]; then
    apt-get update -qq
    apt-get install -y -qq build-essential cmake git curl libcurl4-openssl-dev >/dev/null
fi

command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
export PATH="$HOME/.local/bin:$PATH"

uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python -r requirements-cloud.txt
.venv/bin/python -c "import torch; print('torch', torch.__version__, '| GPU:', torch.cuda.is_available())"
