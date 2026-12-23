#!/usr/bin/env bash
set -euo pipefail

# One-time (and idempotent) setup for Xiaodong & William's Minecraft 1.21.11 Server + Bot Playground
# - Installs portable Eclipse Temurin JRE 21 into .tools/java21 (no sudo required)
# - Downloads PaperMC 1.21.11 and WorldEdit into server/
# - Configures .env, server/server.properties (with random RCON password & whitelist enabled), and server/eula.txt
# - Pre-whitelists default starter bot names
# - Installs Node.js Bot Bridge dependencies (bridge/)
# - Creates Python .venv and installs the mcbot SDK + AI extras

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_DIR="$REPO_ROOT/.tools"
JAVA_DIR="$TOOLS_DIR/java21"
SERVER_DIR="$REPO_ROOT/server"
PLUGINS_DIR="$SERVER_DIR/plugins"
BRIDGE_DIR="$REPO_ROOT/bridge"
MC_VERSION="${MC_VERSION:-1.21.11}"

echo "================================================================"
echo " Setting up Minecraft $MC_VERSION Server & Python Bot Playground"
echo " Workspace: $REPO_ROOT"
echo "================================================================"

mkdir -p "$TOOLS_DIR" "$SERVER_DIR" "$PLUGINS_DIR" "$REPO_ROOT/backups"

# 1. Portable Eclipse Temurin JRE 21 (zero sudo)
if [[ -x "$JAVA_DIR/bin/java" ]]; then
  echo "[1/7] Portable Java 21 already installed at .tools/java21"
else
  echo "[1/7] Downloading portable Eclipse Temurin JRE 21 (Linux x64)..."
  ARCH="$(uname -m)"
  case "$ARCH" in
    x86_64) ADOPTIUM_ARCH="x64" ;;
    aarch64|arm64) ADOPTIUM_ARCH="aarch64" ;;
    *) echo "Unsupported CPU architecture: $ARCH" >&2; exit 1 ;;
  esac
  TMP_TAR="$TOOLS_DIR/temurin21.tar.gz"
  curl -fSL \
    "https://api.adoptium.net/v3/binary/latest/21/ga/linux/${ADOPTIUM_ARCH}/jre/hotspot/normal/eclipse" \
    -o "$TMP_TAR"
  rm -rf "$JAVA_DIR"
  mkdir -p "$JAVA_DIR"
  tar -xzf "$TMP_TAR" -C "$JAVA_DIR" --strip-components=1
  rm -f "$TMP_TAR"
fi
"$JAVA_DIR/bin/java" -version 2>&1 | head -n 1

# 2. PaperMC 1.21.11 server JAR
if [[ -f "$SERVER_DIR/paper.jar" ]]; then
  echo "[2/7] PaperMC JAR already present at server/paper.jar"
else
  echo "[2/7] Fetching latest PaperMC $MC_VERSION build..."
  PAPER_META=$(curl -fsSL "https://fill.papermc.io/v3/projects/paper/versions/${MC_VERSION}/builds")
  PAPER_URL=$(python3 -c '
import json, sys
builds = json.loads(sys.stdin.read())
b = builds[0]
dl = b["downloads"]["server:default"]
print(dl["url"])
' <<< "$PAPER_META")
  PAPER_SHA=$(python3 -c '
import json, sys
builds = json.loads(sys.stdin.read())
print(builds[0]["downloads"]["server:default"]["checksums"]["sha256"])
' <<< "$PAPER_META")
  PAPER_BUILD=$(python3 -c '
import json, sys
builds = json.loads(sys.stdin.read())
print(builds[0]["id"])
' <<< "$PAPER_META")
  echo "      Downloading PaperMC $MC_VERSION build #$PAPER_BUILD..."
  curl -fSL "$PAPER_URL" -o "$SERVER_DIR/paper.jar.tmp"
  if command -v sha256sum >/dev/null 2>&1; then
    ACTUAL_SHA=$(sha256sum "$SERVER_DIR/paper.jar.tmp" | awk '{print $1}')
    if [[ "$ACTUAL_SHA" != "$PAPER_SHA" ]]; then
      echo "SHA256 mismatch for paper.jar! Expected $PAPER_SHA, got $ACTUAL_SHA" >&2
      rm -f "$SERVER_DIR/paper.jar.tmp"
      exit 1
    fi
  fi
  mv "$SERVER_DIR/paper.jar.tmp" "$SERVER_DIR/paper.jar"
  echo "      Verified PaperMC $MC_VERSION build #$PAPER_BUILD"
fi

# 3. WorldEdit plugin (Paper 1.21.11 compatible)
if ls "$PLUGINS_DIR"/worldedit*.jar >/dev/null 2>&1; then
  echo "[3/7] WorldEdit plugin already present in server/plugins/"
else
  echo "[3/7] Downloading Java-21-compatible WorldEdit plugin for Paper $MC_VERSION..."
  WE_URL=$(curl -fsSL "https://api.modrinth.com/v2/project/worldedit/version?loaders=%5B%22paper%22%2C%22bukkit%22%2C%22spigot%22%5D&game_versions=%5B%22${MC_VERSION}%22%5D" | python3 -c '
import json, sys
versions = json.load(sys.stdin)
# WorldEdit builds targeting MC 26.x+ require Java 25; prefer latest release built for Java 21 (1.21.x)
releases = [v for v in versions if v.get("version_type") == "release"]
java21_releases = [v for v in releases if not any(gv.startswith("26.") for gv in v.get("game_versions", []))]
chosen = (java21_releases or releases or versions or [None])[0]
if chosen and chosen.get("files"):
    print(chosen["files"][0]["url"])
')
  if [[ -n "$WE_URL" ]]; then
    curl -fSL "$WE_URL" -o "$PLUGINS_DIR/worldedit.jar"
    echo "      Installed server/plugins/worldedit.jar"
  else
    echo "      Warning: Could not find a WorldEdit build for $MC_VERSION; skipping optional plugin."
  fi
fi

# 4. .env, server/eula.txt, server/server.properties, and starter whitelist
echo "[4/7] Configuring .env, EULA, server.properties, and starter whitelist..."
if [[ ! -f "$REPO_ROOT/.env" ]]; then
  cp "$REPO_ROOT/.env.example" "$REPO_ROOT/.env"
  RAND_RCON=$(python3 -c 'import secrets; print(secrets.token_hex(16))')
  python3 - "$REPO_ROOT/.env" "$RAND_RCON" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
pw = sys.argv[2]
txt = p.read_text(encoding="utf-8")
txt = txt.replace("RCON_PASSWORD=change-me-on-setup", f"RCON_PASSWORD={pw}")
p.write_text(txt, encoding="utf-8")
PY
  echo "      Created .env with a generated random RCON password"
else
  echo "      Using existing .env"
fi

RCON_PW=$(python3 - "$REPO_ROOT/.env" <<'PY'
import sys
from pathlib import Path
for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    line = line.strip()
    if line.startswith("RCON_PASSWORD="):
        print(line.split("=", 1)[1].strip())
        break
PY
)

if [[ ! -f "$SERVER_DIR/server.properties" ]]; then
  python3 - "$SERVER_DIR/server.properties.template" "$SERVER_DIR/server.properties" "$RCON_PW" <<'PY'
import sys
from pathlib import Path
src, dst, pw = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
dst.write_text(src.read_text(encoding="utf-8").replace("__RCON_PASSWORD__", pw), encoding="utf-8")
PY
  echo "      Generated server/server.properties (white-list=true, enforce-whitelist=true)"
else
  echo "      Keeping existing server/server.properties"
fi

if [[ ! -f "$SERVER_DIR/eula.txt" ]]; then
  cat > "$SERVER_DIR/eula.txt" <<'EOF'
# Accepted by user during setup (https://aka.ms/MinecraftEULA)
eula=true
EOF
  echo "      Created server/eula.txt (eula=true)"
fi

# Pre-whitelist default starter bot names so starter templates work immediately
bash "$REPO_ROOT/scripts/whitelist.sh" add \
  HelloBot FollowerBot MinerBot GuardBot BuilderBot BuddyAI WilliamBot XiaodongBot XiaodongOracle >/dev/null
echo "      Pre-whitelisted starter bot names in server/whitelist.json"

# 5. Node.js Bot Bridge dependencies
echo "[5/7] Installing Node.js Bot Bridge dependencies (bridge/)..."
# Prefer Node >= 22 (required by Mineflayer 4.39+) from nvm if default node is older
if [[ -d "${NVM_DIR:-$HOME/.nvm}/versions/node" ]]; then
  BEST_NODE_BIN=$(find "${NVM_DIR:-$HOME/.nvm}/versions/node" -maxdepth 2 -type d -name 'v2[2-9]*' 2>/dev/null | sort -V | tail -n 1)/bin
  if [[ -x "${BEST_NODE_BIN}/node" ]]; then
    export PATH="${BEST_NODE_BIN}:$PATH"
  fi
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "Error: npm not found on PATH. Please install Node.js 22+." >&2
  exit 1
fi
echo "      Using Node $(node -v)"
(cd "$BRIDGE_DIR" && npm install --no-audit --no-fund)

# 6. Python virtual environment + mcbot SDK (+ AI extras)
echo "[6/7] Setting up Python virtual environment (.venv) and installing mcbot SDK..."
if [[ ! -d "$REPO_ROOT/.venv" ]]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv "$REPO_ROOT/.venv" --seed
  else
    python3 -m venv "$REPO_ROOT/.venv"
  fi
fi

if command -v uv >/dev/null 2>&1; then
  uv pip install --python "$REPO_ROOT/.venv/bin/python" -e "$REPO_ROOT/sdk[ai]"
else
  "$REPO_ROOT/.venv/bin/pip" install --upgrade pip >/dev/null
  "$REPO_ROOT/.venv/bin/pip" install -e "$REPO_ROOT/sdk[ai]"
fi

# 7. Summary
LAN_IP=$(hostname -I 2>/dev/null | awk '{print $1}' || echo "127.0.0.1")
echo "[7/7] Setup complete!"
echo ""
echo "Next steps:"
echo "  1. Whitelist & OP your Minecraft Java usernames:"
echo "       ./scripts/whitelist.sh add <YourUsername> <WilliamUsername>"
echo "       ./scripts/op.sh add <YourUsername> <WilliamUsername>"
echo "  2. Start the server + Bot Bridge:"
echo "       ./scripts/start-all.sh"
echo "  3. Connect in Minecraft Java $MC_VERSION:"
echo "       ${LAN_IP}:25565"
echo "  4. Open the Bot Mission Control Dashboard:"
echo "       http://${LAN_IP}:8765"
echo "  5. Run your first Python bot:"
echo "       .venv/bin/python bots/templates/01_hello_bot.py"
