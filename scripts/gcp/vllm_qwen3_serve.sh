#!/usr/bin/env bash
# Run on the GCP VM (external IP e.g. 34.46.234.163) after NVIDIA drivers + CUDA.
# Opens vLLM OpenAI-compatible API on 0.0.0.0:8000 — allow TCP:8000 in VPC firewall.
set -euo pipefail

MODEL="${TRANSLATE_MODEL:-Qwen/Qwen3-8B}"
PORT="${TRANSLATE_PORT:-8000}"

if ! python3 -c "import vllm" 2>/dev/null; then
  python3 -m pip install -U "vllm>=0.8.0" openai
fi

exec python3 -m vllm.entrypoints.openai.api_server \
  --host 0.0.0.0 \
  --port "$PORT" \
  --model "$MODEL" \
  --dtype auto \
  --max-model-len 4096 \
  --gpu-memory-utilization 0.92 \
  --enforce-eager
