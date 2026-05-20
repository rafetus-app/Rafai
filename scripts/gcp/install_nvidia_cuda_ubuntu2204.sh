#!/usr/bin/env bash
# NVIDIA driver + CUDA Toolkit on Ubuntu 22.04 (GCP g2 + L4).
# Run on the VM: sudo bash install_nvidia_cuda_ubuntu2204.sh
# Reboot when prompted, then: nvidia-smi
set -euo pipefail

if [[ "${EUID:-}" -ne 0 ]]; then
  echo "Run as root: sudo bash $0" >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive

echo "==> Stop Ollama (if installed)"
systemctl stop ollama 2>/dev/null || true
systemctl disable ollama 2>/dev/null || true

echo "==> Base packages"
apt-get update -qq
apt-get install -y -qq \
  build-essential \
  curl \
  wget \
  gnupg \
  ca-certificates \
  pciutils \
  linux-headers-"$(uname -r)" \
  dkms

echo "==> GPU visible to PCI"
lspci | grep -i nvidia || {
  echo "WARNING: no NVIDIA device in lspci — check VM has L4 attached and is stopped/started after GPU attach."
}

echo "==> Install NVIDIA driver (Google Cloud GPU installer)"
DRIVER_SCRIPT=/tmp/install_gpu_driver.py
curl -fsSL -o "$DRIVER_SCRIPT" \
  https://raw.githubusercontent.com/GoogleCloudPlatform/compute-gpu-installation/main/linux/install_gpu_driver.py
python3 "$DRIVER_SCRIPT"

echo "==> CUDA keyring (Ubuntu 22.04)"
KEYRING_DEB=/tmp/cuda-keyring.deb
curl -fsSL -o "$KEYRING_DEB" \
  https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2204/x86_64/cuda-keyring_1.1-1_all.deb
dpkg -i "$KEYRING_DEB"
apt-get update -qq
apt-get install -y -qq cuda-toolkit-12-4

echo "==> Persist PATH for CUDA"
PROFILE=/etc/profile.d/cuda.sh
cat >"$PROFILE" <<'EOF'
export PATH=/usr/local/cuda-12.4/bin${PATH:+:${PATH}}
export LD_LIBRARY_PATH=/usr/local/cuda-12.4/lib64${LD_LIBRARY_PATH:+:${LD_LIBRARY_PATH}}
EOF
chmod 644 "$PROFILE"
# shellcheck disable=SC1091
source "$PROFILE"

echo "==> Driver module (may need reboot if nvidia-smi fails)"
modprobe nvidia 2>/dev/null || true

if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi; then
  echo "SUCCESS: nvidia-smi OK — no reboot required."
  exit 0
fi

echo ""
echo "Driver installed. REBOOT required, then run: nvidia-smi"
echo "  sudo reboot"
