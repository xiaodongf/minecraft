#!/usr/bin/env bash
set -euo pipefail

# Starts the Node.js Mineflayer Bot Bridge + Live Web Status Dashboard

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BRIDGE_DIR="$REPO_ROOT/bridge"

if [[ -f "$REPO_ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$REPO_ROOT/.env"
  set +a
fi

if [[ ! -d "$BRIDGE_DIR/node_modules" ]]; then
  echo "Bridge dependencies not installed. Run ./scripts/setup.sh first." >&2
  exit 1
fi

# Prefer Node >= 22 (required by Mineflayer 4.39+) from nvm if default node is older
if [[ -d "${NVM_DIR:-$HOME/.nvm}/versions/node" ]]; then
  BEST_NODE_BIN=$(find "${NVM_DIR:-$HOME/.nvm}/versions/node" -maxdepth 2 -type d -name 'v2[2-9]*' 2>/dev/null | sort -V | tail -n 1)/bin
  if [[ -x "${BEST_NODE_BIN}/node" ]]; then
    export PATH="${BEST_NODE_BIN}:$PATH"
  fi
fi

BRIDGE_PORT="${BRIDGE_PORT:-8765}"
LAN_IP=$(hostname -I 2>/dev/null | awk '{print $1}' || echo "127.0.0.1")

echo "================================================================"
echo " Starting Minecraft Bot Bridge & Web Dashboard"
echo " Dashboard (local):  http://localhost:${BRIDGE_PORT}"
echo " Dashboard (Wi-Fi):  http://${LAN_IP}:${BRIDGE_PORT}"
echo " Python BRIDGE_URL:  ws://${LAN_IP}:${BRIDGE_PORT}"
echo "================================================================"

cd "$BRIDGE_DIR"
exec node src/index.js
