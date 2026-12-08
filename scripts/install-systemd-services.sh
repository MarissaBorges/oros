#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SYSTEMD_USER_DIR="${HOME}/.config/systemd/user"
mkdir -p "$SYSTEMD_USER_DIR"

cat > "${SYSTEMD_USER_DIR}/oros-server.service" <<EOF
[Unit]
Description=OROS Local Assistant Web & API Server
After=network-online.target pipewire.service

[Service]
Type=simple
WorkingDirectory=${ROOT_DIR}
ExecStart=${ROOT_DIR}/scripts/start-oros.sh
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF

cat > "${SYSTEMD_USER_DIR}/oros-wake.service" <<EOF
[Unit]
Description=OROS Always-On Wake Word Voice Daemon ("OROS")
After=pipewire.service pipewire-pulse.service oros-server.service
Wants=pipewire.service

[Service]
Type=simple
WorkingDirectory=${ROOT_DIR}
ExecStart=${ROOT_DIR}/scripts/start-wake-daemon.sh
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF

cat > "${SYSTEMD_USER_DIR}/oros-spector-whatsapp.service" <<EOF
[Unit]
Description=OROS Spector WhatsApp Web Micro-Bridge (Baileys)
After=network-online.target

[Service]
Type=simple
WorkingDirectory=${ROOT_DIR}
ExecStart=${ROOT_DIR}/scripts/start-spector-whatsapp.sh
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
systemctl --user enable --now oros-server.service oros-wake.service oros-spector-whatsapp.service

echo "Serviços systemd --user instalados e ativos:"
systemctl --user --no-pager status oros-server.service oros-wake.service oros-spector-whatsapp.service || true
