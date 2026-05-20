#!/usr/bin/env bash
# Install vLLM + systemd unit for translation API on port 8000 (after nvidia-smi works).
set -euo pipefail

if [[ "${EUID:-}" -ne 0 ]]; then
  echo "Run as root: sudo bash $0" >&2
  exit 1
fi

MODEL="${TRANSLATE_MODEL:-Qwen/Qwen3-8B}"
PORT="${TRANSLATE_PORT:-8000}"
USER_NAME="${SUDO_USER:-letrinhan123}"

apt-get update -qq
apt-get install -y -qq python3-pip python3-venv

sudo -u "$USER_NAME" python3 -m pip install --user -U "vllm>=0.8.0" openai

UNIT=/etc/systemd/system/vllm-translate.service
cat >"$UNIT" <<EOF
[Unit]
Description=vLLM translation API (Qwen)
After=network.target

[Service]
Type=simple
User=$USER_NAME
Environment=TRANSLATE_MODEL=$MODEL
Environment=PATH=/usr/local/cuda-12.4/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
Environment=LD_LIBRARY_PATH=/usr/local/cuda-12.4/lib64
ExecStart=$(sudo -u "$USER_NAME" python3 -c "import sys; print(sys.executable)") -m vllm.entrypoints.openai.api_server --host 0.0.0.0 --port $PORT --model $MODEL --dtype auto --max-model-len 8192
Restart=on-failure
RestartSec=10

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable vllm-translate
systemctl restart vllm-translate
echo "vLLM service: systemctl status vllm-translate"
echo "API: http://0.0.0.0:$PORT/v1"
