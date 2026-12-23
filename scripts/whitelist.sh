#!/usr/bin/env bash
set -euo pipefail

# Manage PaperMC whitelist.json (works both offline and live via RCON whitelist reload)
# Usage:
#   ./scripts/whitelist.sh list
#   ./scripts/whitelist.sh add <username> [username2 ...]
#   ./scripts/whitelist.sh remove <username> [username2 ...]

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WHITELIST_FILE="$REPO_ROOT/server/whitelist.json"

usage() {
  cat <<'EOF'
Usage:
  ./scripts/whitelist.sh list
  ./scripts/whitelist.sh add <username> [username2 ...]
  ./scripts/whitelist.sh remove <username> [username2 ...]

Examples:
  ./scripts/whitelist.sh add William Xiaodong
  ./scripts/whitelist.sh add SuperMinerBot
  ./scripts/whitelist.sh remove OldBot
EOF
}

if [[ $# -lt 1 ]]; then
  usage
  exit 1
fi

ACTION="$1"
shift

python3 - "$ACTION" "$WHITELIST_FILE" "$@" <<'PY'
import hashlib
import json
import sys
import uuid
from pathlib import Path

action = sys.argv[1]
wl_path = Path(sys.argv[2])
names = sys.argv[3:]


def offline_uuid(username: str) -> str:
    # Matches Java UUID.nameUUIDFromBytes("OfflinePlayer:" + username)
    digest = bytearray(hashlib.md5(f"OfflinePlayer:{username}".encode("utf-8")).digest())
    digest[6] = (digest[6] & 0x0F) | 0x30
    digest[8] = (digest[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(digest)))


def load_list() -> list[dict]:
    if not wl_path.exists():
        return []
    raw = wl_path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    return json.loads(raw)


def save_list(entries: list[dict]) -> None:
    wl_path.parent.mkdir(parents=True, exist_ok=True)
    wl_path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")


entries = load_list()

if action == "list":
    if not entries:
        print("Whitelist is currently empty.")
    else:
        print(f"Whitelisted players & bots ({len(entries)}):")
        for e in entries:
            print(f"  - {e['name']} ({e['uuid']})")
    sys.exit(0)

if not names:
    print(f"Error: please provide at least one username to {action}.", file=sys.stderr)
    sys.exit(1)

if action == "add":
    existing_lower = {e["name"].lower(): e for e in entries}
    added = []
    for name in names:
        clean = name.strip()
        if not clean:
            continue
        if clean.lower() in existing_lower:
            print(f"Already whitelisted: {clean}")
            continue
        entry = {"uuid": offline_uuid(clean), "name": clean}
        entries.append(entry)
        existing_lower[clean.lower()] = entry
        added.append(clean)
        print(f"Added to whitelist: {clean} ({entry['uuid']})")
    save_list(entries)
elif action == "remove":
    remove_lower = {n.strip().lower() for n in names if n.strip()}
    kept = []
    removed = []
    for e in entries:
        if e["name"].lower() in remove_lower:
            removed.append(e["name"])
        else:
            kept.append(e)
    for r in removed:
        print(f"Removed from whitelist: {r}")
    for n in names:
        if n.strip().lower() not in {r.lower() for r in removed}:
            print(f"Not found in whitelist: {n}")
    save_list(kept)
else:
    print(f"Unknown action: {action}", file=sys.stderr)
    sys.exit(1)
PY

# If the server is currently running, live-reload the whitelist over local RCON
if [[ "$ACTION" == "add" || "$ACTION" == "remove" ]]; then
  if out=$(python3 "$REPO_ROOT/scripts/rcon.py" whitelist reload 2>/dev/null); then
    echo "Live server updated: ${out:-whitelist reloaded}"
  else
    echo "Note: Server is not running (or RCON not ready yet); changes saved to server/whitelist.json."
  fi
fi
