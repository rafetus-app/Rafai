#!/usr/bin/env bash
# Wait for local vLLM, then resume claims_merged.vi_checkpoint (run in tmux on GCP).
set -euo pipefail
cd "$(dirname "$0")/../.."
LOG=data/claims_translate_vi.log
echo "--- resume qwen VM $(date -Is) ---" >>"$LOG"
for _ in $(seq 1 360); do
  if curl -sf http://127.0.0.1:8000/v1/models >/dev/null; then
    echo "vLLM ready $(date -Is)" >>"$LOG"
    break
  fi
  sleep 15
done
export TRANSLATE_BASE_URL=http://127.0.0.1:8000/v1
export TRANSLATE_BACKEND=qwen
exec python3 scripts/translate_claims_vi.py \
  --backend qwen \
  --max-tokens 2048 \
  --batch-size 4 \
  2>&1 | tee -a "$LOG"
