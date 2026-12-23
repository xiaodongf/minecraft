#!/usr/bin/env bash
set -euo pipefail

# Creates a timestamped backup archive of the Minecraft world directories in backups/
# Usage: ./scripts/backup-world.sh [optional-label]

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVER_DIR="$REPO_ROOT/server"
BACKUP_DIR="$REPO_ROOT/backups"
mkdir -p "$BACKUP_DIR"

WORLDS=()
for d in world world_nether world_the_end; do
  if [[ -d "$SERVER_DIR/$d" ]]; then
    WORLDS+=("$d")
  fi
done

if [[ ${#WORLDS[@]} -eq 0 ]]; then
  echo "No world folders found under server/ yet. Start the server once first!" >&2
  exit 1
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
LABEL="${1:-}"
if [[ -n "$LABEL" ]]; then
  SAFE_LABEL="$(echo "$LABEL" | tr -cd 'A-Za-z0-9_-')"
  ARCHIVE="$BACKUP_DIR/world-${STAMP}-${SAFE_LABEL}.tar.gz"
else
  ARCHIVE="$BACKUP_DIR/world-${STAMP}.tar.gz"
fi

# If server is running, flush chunks cleanly via RCON before archiving
RCON_ACTIVE=0
if python3 "$REPO_ROOT/scripts/rcon.py" save-off >/dev/null 2>&1; then
  RCON_ACTIVE=1
  python3 "$REPO_ROOT/scripts/rcon.py" save-all flush >/dev/null 2>&1 || true
  sleep 1
fi

tar -czf "$ARCHIVE" -C "$SERVER_DIR" "${WORLDS[@]}"

if [[ "$RCON_ACTIVE" -eq 1 ]]; then
  python3 "$REPO_ROOT/scripts/rcon.py" save-on >/dev/null 2>&1 || true
fi

SIZE="$(du -h "$ARCHIVE" | awk '{print $1}')"
echo "Backup saved: $ARCHIVE ($SIZE)"
