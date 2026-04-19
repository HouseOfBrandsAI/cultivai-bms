#!/bin/bash
# CultivAI BMS — Raspberry Pi Installation
# Run on the Pi:
#   curl -sSL https://raw.githubusercontent.com/HouseOfBrandsAI/cultivai-bms/main/install.sh | bash

set -euo pipefail

echo "=== CultivAI BMS Installer ==="

# System deps
sudo apt update
sudo apt install -y python3-venv python3-pip mosquitto mosquitto-clients

# Install dir
INSTALL_DIR=/opt/cultivai-bms
sudo mkdir -p "$INSTALL_DIR"
sudo chown "$USER":"$USER" "$INSTALL_DIR"

# Clone or copy
if [ -d ".git" ]; then
    cp -r . "$INSTALL_DIR/"
else
    git clone https://github.com/HouseOfBrandsAI/cultivai-bms.git "$INSTALL_DIR"
fi

# venv + Python deps
cd "$INSTALL_DIR"
python3 -m venv venv
# shellcheck disable=SC1091
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt

# Config
if [ ! -f .env ]; then
    cp .env.example .env
fi
echo "Edit $INSTALL_DIR/config/facility.yaml with your room setup"
echo "Edit $INSTALL_DIR/.env with your MQTT credentials"

# systemd
sudo cp cultivai-bms.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable cultivai-bms

echo "=== Installation complete ==="
echo "Start with: sudo systemctl start cultivai-bms"
echo "Logs:       journalctl -u cultivai-bms -f"
