#!/usr/bin/env bash
set -euo pipefail

# Starts the PaperMC 1.21.11 server with portable Java 21 and applies keepInventory=true via RCON once booted.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVER_DIR="$REPO_ROOT/server"
JAVA_BIN="$REPO_ROOT/.tools/java21/bin/java"

if [[ -f "$REPO_ROOT/.env" ]]; then
  set -a
  # shellcheck disable=SC1091
  source "$REPO_ROOT/.env"
  set +a
fi

if [[ ! -x "$JAVA_BIN" ]]; then
  echo "Portable Java 21 not found. Run ./scripts/setup.sh first." >&2
  exit 1
fi
if [[ ! -f "$SERVER_DIR/paper.jar" ]]; then
  echo "server/paper.jar not found. Run ./scripts/setup.sh first." >&2
  exit 1
fi

MC_MEMORY_MIN="${MC_MEMORY_MIN:-2G}"
MC_MEMORY_MAX="${MC_MEMORY_MAX:-4G}"
MC_PORT="${MC_PORT:-25565}"
LAN_IP=$(hostname -I 2>/dev/null | awk '{print $1}' || echo "127.0.0.1")

echo "================================================================"
echo " Starting PaperMC ${MC_VERSION:-1.21.11} Server"
echo " Local address:  localhost:${MC_PORT}"
echo " Home Wi-Fi IP:  ${LAN_IP}:${MC_PORT}"
echo " Whitelist:      ENABLED (manage with ./scripts/whitelist.sh)"
echo " Stop cleanly:   type 'stop' in console (or press Ctrl+C)"
echo "================================================================"

# Background helper: wait until local RCON is up, then enforce keep_inventory=true
(
  for _ in $(seq 1 60); do
    if out=$(python3 "$REPO_ROOT/scripts/rcon.py" gamerule keep_inventory true 2>/dev/null) && [[ "$out" == *"true"* ]]; then
      echo "[bootstrap] Applied gamerule keep_inventory true"
      break
    elif out=$(python3 "$REPO_ROOT/scripts/rcon.py" gamerule keepInventory true 2>/dev/null) && [[ "$out" == *"true"* ]]; then
      echo "[bootstrap] Applied gamerule keepInventory true"
      break
    fi
    sleep 2
  done
) &
BOOTSTRAP_PID=$!
trap 'kill "$BOOTSTRAP_PID" 2>/dev/null || true' EXIT

cd "$SERVER_DIR"
exec "$JAVA_BIN" \
  -Xms"${MC_MEMORY_MIN}" \
  -Xmx"${MC_MEMORY_MAX}" \
  -XX:+UseG1GC \
  -XX:+ParallelRefProcEnabled \
  -XX:MaxGCPauseMillis=200 \
  -XX:+UnlockExperimentalVMOptions \
  -XX:+DisableExplicitGC \
  -XX:G1NewSizePercent=30 \
  -XX:G1MaxNewSizePercent=40 \
  -XX:G1HeapRegionSize=8M \
  -XX:G1ReservePercent=20 \
  -XX:InitiatingHeapOccupancyPercent=15 \
  -jar paper.jar --nogui
