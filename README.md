# Xiaodong & William's Local Minecraft Server & Python Bot Playground

A self-contained **Minecraft Java `1.21.11`** local server (PaperMC + WorldEdit) paired with a **Node.js Mineflayer Bridge**, a **Live Web Status Dashboard**, optional **3D first-person bot cameras**, and a beginner-friendly **synchronous Python Bot SDK (`mcbot`)** so Xiaodong and William can play together and write Python bots from any laptop on home Wi-Fi.

---

## Architecture

- **Host Linux PC** runs:
  1. **PaperMC `1.21.11` + WorldEdit** on port `25565` (with **portable Java 21** inside `.tools/`, `white-list=true`, `enforce-whitelist=true`, `keepInventory=true`, `difficulty=easy`).
  2. **Bot Bridge & Live Web Dashboard** (`bridge/`) on port `8765` (plus optional per-bot 3D `prismarine-viewer` on ports `3007+`).
- **Xiaodong's & William's laptops** only need **Python 3.10+** and **Minecraft Java Edition `1.21.11`** — no Node.js required on client laptops!

---

## 1. Host PC Quick Start (One-Time Setup)

```bash
./scripts/setup.sh
```

This downloads portable Eclipse Temurin JRE 21, PaperMC `1.21.11`, and WorldEdit, creates `.env` and `server/server.properties`, pre-whitelists the starter bot names, installs `bridge/` npm dependencies, and sets up `.venv` with the `mcbot` Python SDK.

### Add Your & William's Minecraft Usernames to the Whitelist & OP List

Because `white-list=true` is enabled, add both of your Minecraft Java usernames (and any custom bot names you invent later):

```bash
./scripts/whitelist.sh add <XiaodongUsername> <WilliamUsername>
./scripts/op.sh add <XiaodongUsername> <WilliamUsername>
```

Check who is currently whitelisted anytime:

```bash
./scripts/whitelist.sh list
```

### Start the Server + Bot Bridge

```bash
./scripts/start-all.sh
```

*(Or run `./scripts/start-server.sh` and `./scripts/start-bridge.sh` in two separate terminals.)*

> **Firewall note (Ubuntu `ufw`):** If `sudo ufw status` shows `active`, allow home Wi-Fi access (replace subnet if needed):
> ```bash
> sudo ufw allow from 192.168.86.0/24 to any port 25565 proto tcp
> sudo ufw allow from 192.168.86.0/24 to any port 8765 proto tcp
> sudo ufw allow from 192.168.86.0/24 to any port 3007:3020 proto tcp
> ```

---

## 2. Connect to Play (Minecraft Java `1.21.11`)

1. Open **Minecraft Launcher** → **Installations** → **New Installation** → Version: **`release 1.21.11`** → Launch.
2. Go to **Multiplayer** → **Add Server**:
   - **Server Name:** `Xiaodong & William Bot World`
   - **Server Address:** `<Host-LAN-IP>:25565` *(printed when `./scripts/start-all.sh` starts)*
3. Open the **Bot Mission Control Dashboard** in any browser on your home Wi-Fi:
   - `http://<Host-LAN-IP>:8765`

---

## 3. Run Python Bots (From Host PC or William's Laptop)

### On the Host PC
```bash
.venv/bin/python bots/templates/01_hello_bot.py
```

### On William's Laptop (Mac / Windows / Linux — Python Only!)
```bash
git clone https://github.com/xiaodongf/minecraft.git
cd minecraft
python3 -m venv .venv
# Mac/Linux:
.venv/bin/pip install -e "./sdk[ai]"
# Windows PowerShell:
# .venv\Scripts\pip install -e ".\sdk[ai]"

cp .env.example .env
# Edit .env and set:
#   BRIDGE_URL=ws://<Host-LAN-IP>:8765

.venv/bin/python bots/william/my_first_bot.py
```

---

## 4. Included Starter Bots (`bots/templates/`)

| Script | Bot Name | What It Does |
| --- | --- | --- |
| `01_hello_bot.py` | `HelloBot` | Greets players, looks at speakers, responds to `!ping`, `!pos`, `!jump`, `!help` (+ 3D viewer!) |
| `02_follower_bot.py` | `FollowerBot` | Pathfinds over terrain to follow you (`!come`, `!follow`, `!stop`) |
| `03_miner_bot.py` | `MinerBot` | Chops wood / mines blocks & delivers loot (`!mine oak_log 5`, `!inv`, `!deliver`, `!drop`) |
| `04_guard_bot.py` | `GuardBot` | Guards a spot or defends you from hostile mobs (`!guard`, `!defend`, `!mobs`) |
| `05_builder_bot.py` | `BuilderBot` | Builds structures from inventory blocks (`!build tower 5`, `!build bridge 8`, `!build shelter`) |
| `06_ai_companion.py` | `BuddyAI` | Natural-language AI buddy using **Gemini (`gemini-4-hydrogen`)** or **local Ollama** (`!ai ...`) |

Personal sandboxes ready to edit:
- [bots/xiaodong/oracle_bot.py](bots/xiaodong/oracle_bot.py) (`XiaodongOracle` — Beginner's Pacifist Survival Sidekick & Tutor: sunset/creeper alerts, home escort, auto-biome `!wood`/`!stone`, 30+ offline crafting recipes, `!next` milestones, and optional AI `!ask`)
- [bots/william/my_first_bot.py](bots/william/my_first_bot.py) (`WilliamBot`)
- [bots/xiaodong/my_first_bot.py](bots/xiaodong/my_first_bot.py) (`XiaodongBot`)

---

## 5. World Backups & Safety

Before running an ambitious digging or building bot, snapshot the world in 1 second:

```bash
./scripts/backup-world.sh before-builder-test
```

Restore any backup (stop the server first):

```bash
./scripts/restore-world.sh
./scripts/restore-world.sh backups/world-YYYYMMDD-HHMMSS.tar.gz
```

---

## More Guides
See [docs/getting-started.md](docs/getting-started.md) for the complete kid-friendly Python SDK cheat sheet, Gemini/Ollama AI bot setup, WorldEdit tips, and father-and-son bot coding challenges!
