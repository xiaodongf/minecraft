#!/usr/bin/env bash
set -euo pipefail

# Restores a world backup archive created by scripts/backup-world.sh
# Usage:
#   ./scripts/restore-world.sh              # lists available backups
#   ./scripts/restore-world.sh <archive>    # restores the given archive

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVER_DIR="$REPO_ROOT/server"
BACKUP_DIR="$REPO_ROOT/backups"

if [[ $# -lt 1 ]]; then
  echo "Available world backups in backups/:"
  ls -lh "$BACKUP_DIR"/world-*.tar.gz 2>/dev/null || echo "  (none yet)"
  echo ""
  echo "To restore a backup (stop the server first!):"
  echo "  ./scripts/restore-world.sh backups/<filename>.tar.gz"
  exit 0
fi

ARCHIVE="$1"
if [[ ! -f "$ARCHIVE" ]]; then
  if [[ -f "$BACKUP_DIR/$ARCHIVE" ]]; then
    ARCHIVE="$BACKUP_DIR/$ARCHIVE"
  else
    echo "Backup file not found: $ARCHIVE" >&2
    exit 1
  fi
fi

# Safety check: refuse to overwrite while server is running
if python3 "$REPO_ROOT/scripts/rcon.py" list >/dev/null 2>&1; then
  echo "Error: Minecraft server appears to be running! Stop it first before restoring." >&2
  exit 1
fi

echo "About to restore: $ARCHIVE"
echo "This will replace server/world, server/world_nether, and server/world_the_end."
read -r -p "Continue? [y/N] " CONFIRM
if [[ ! "$CONFIRM" =~ ^[Yy]$ ]]; then
  echo "Cancelled."
  exit 0
fi

# Take a quick safety backup of the current world before overwriting
if [[ -d "$SERVER_DIR/world" ]]; then
  "$REPO_ROOT/scripts/backup-world.sh" pre-restore || true
fi

rm -rf "$SERVER_DIR/world" "$SERVER_DIR/world_nether" "$SERVER_DIR/world_the_end"
tar -xzf "$ARCHIVE" -C "$SERVER_DIR"
echo "World restored successfully from $ARCHIVE!"
