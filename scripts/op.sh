#!/usr/bin/env bash
set -euo pipefail

# Grant or revoke operator (OP) permissions (works both offline and live via RCON)
# Usage:
#   ./scripts/op.sh list
#   ./scripts/op.sh add <username> [username2 ...]
#   ./scripts/op.sh remove <username> [username2 ...]

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OPS_FILE="$REPO_ROOT/server/ops.json"

usage() {
  cat <<'EOF'
Usage:
  ./scripts/op.sh list
  ./scripts/op.sh add <username> [username2 ...]
  ./scripts/op.sh remove <username> [username2 ...]

Examples:
  ./scripts/op.sh add Xiaodong William
  ./scripts/op.sh remove SomePlayer
EOF
}

if [[ $# -lt 1 ]]; then
  usage
  exit 1
fi

ACTION="$1"
shift

python3 - "$ACTION" "$OPS_FILE" "$@" <<'PY'
import hashlib
import json
import sys
import uuid
from pathlib import Path

action = sys.argv[1]
ops_path = Path(sys.argv[2])
names = sys.argv[3:]


def offline_uuid(username: str) -> str:
    digest = bytearray(hashlib.md5(f"OfflinePlayer:{username}".encode("utf-8")).digest())
    digest[6] = (digest[6] & 0x0F) | 0x30
    digest[8] = (digest[8] & 0x3F) | 0x80
    return str(uuid.UUID(bytes=bytes(digest)))


def load_ops() -> list[dict]:
    if not ops_path.exists():
        return []
    raw = ops_path.read_text(encoding="utf-8").strip()
    return json.loads(raw) if raw else []


def save_ops(entries: list[dict]) -> None:
    ops_path.parent.mkdir(parents=True, exist_ok=True)
    ops_path.write_text(json.dumps(entries, indent=2) + "\n", encoding="utf-8")


entries = load_ops()

if action == "list":
    if not entries:
        print("No operators configured yet.")
    else:
        print(f"Server operators ({len(entries)}):")
        for e in entries:
            print(f"  - {e['name']} (level {e.get('level', 4)})")
    sys.exit(0)

if not names:
    print(f"Error: please provide at least one username to {action}.", file=sys.stderr)
    sys.exit(1)

if action == "add":
    existing = {e["name"].lower() for e in entries}
    for name in names:
        clean = name.strip()
        if not clean:
            continue
        if clean.lower() in existing:
            print(f"Already an operator: {clean}")
            continue
        entries.append({
            "uuid": offline_uuid(clean),
            "name": clean,
            "level": 4,
            "bypassesPlayerLimit": False,
        })
        existing.add(clean.lower())
        print(f"Granted OP (level 4): {clean}")
    save_ops(entries)
elif action == "remove":
    rm = {n.strip().lower() for n in names if n.strip()}
    kept = [e for e in entries if e["name"].lower() not in rm]
    save_ops(kept)
    print(f"Removed OP permissions for: {', '.join(names)}")
else:
    print(f"Unknown action: {action}", file=sys.stderr)
    sys.exit(1)
PY

if [[ "$ACTION" == "add" ]]; then
  for name in "$@"; do
    python3 "$REPO_ROOT/scripts/rcon.py" op "$name" 2>/dev/null || true
  done
elif [[ "$ACTION" == "remove" ]]; then
  for name in "$@"; do
    python3 "$REPO_ROOT/scripts/rcon.py" deop "$name" 2>/dev/null || true
  done
fi
