#!/usr/bin/env bash
set -euo pipefail

# Convenience launcher: starts the Bot Bridge in the background and PaperMC in the foreground.
# Pressing Ctrl+C (or typing 'stop' in the Minecraft console) shuts both down cleanly.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

BRIDGE_PID=""
cleanup() {
  if [[ -n "$BRIDGE_PID" ]] && kill -0 "$BRIDGE_PID" 2>/dev/null; then
    echo "[start-all] Stopping Bot Bridge (PID $BRIDGE_PID)..."
    kill "$BRIDGE_PID" 2>/dev/null || true
    wait "$BRIDGE_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

"$REPO_ROOT/scripts/start-bridge.sh" &
BRIDGE_PID=$!
sleep 1

"$REPO_ROOT/scripts/start-server.sh"
