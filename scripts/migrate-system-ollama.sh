#!/usr/bin/env bash
# Migra o ollama.service do sistema (porta 11434) para /home/ollama (NVMe ext4, 63 GB livres)
# OU para o segundo disco físico /dev/sda1 (HDD 320 GB NTFS) se passar --hdd.
# Execute com: sudo bash scripts/migrate-system-ollama.sh [--hdd]
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Execute com sudo: sudo bash $0 [--hdd]"
  exit 1
fi

USE_HDD="${1:-}"
if [[ "$USE_HDD" == "--hdd" ]]; then
  TARGET_MOUNT="/mnt/hdd-ollama"
  TARGET_MODELS="${TARGET_MOUNT}/ollama-models"
  UUID="6E2AFD302AFCF5C5"
  mkdir -p "$TARGET_MOUNT"
  if ! grep -q "$UUID" /etc/fstab; then
    echo "UUID=${UUID}  ${TARGET_MOUNT}  ntfs3  defaults,nofail,uid=$(id -u ollama),gid=$(id -g ollama),umask=0022  0  0" >> /etc/fstab
  fi
  mountpoint -q "$TARGET_MOUNT" || mount "$TARGET_MOUNT"
  mkdir -p "$TARGET_MODELS"
  PROTECT_HOME="yes"
else
  TARGET_MODELS="/home/ollama-models"
  mkdir -p "$TARGET_MODELS"
  chown -R ollama:ollama "$TARGET_MODELS"
  chmod 755 "$TARGET_MODELS"
  PROTECT_HOME="no"
fi

echo "Parando ollama.service..."
systemctl stop ollama.service

if [[ -d /var/lib/ollama/blobs || -d /var/lib/ollama/manifests ]]; then
  echo "Movendo modelos existentes de /var/lib/ollama para ${TARGET_MODELS}..."
  cp -a /var/lib/ollama/. "${TARGET_MODELS}/"
  rm -rf /var/lib/ollama/blobs /var/lib/ollama/manifests
fi

if [[ "$USE_HDD" != "--hdd" ]]; then
  chown -R ollama:ollama "$TARGET_MODELS"
fi

mkdir -p /etc/systemd/system/ollama.service.d
cat > /etc/systemd/system/ollama.service.d/override.conf <<EOF
[Service]
Environment="CUDA_VISIBLE_DEVICES=0"
Environment="OLLAMA_MODELS=${TARGET_MODELS}"
ProtectHome=${PROTECT_HOME}
EOF

systemctl daemon-reload
systemctl start ollama.service
echo "Pronto! Ollama do sistema migrado para ${TARGET_MODELS}."
df -h / /home
