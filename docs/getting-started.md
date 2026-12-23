# Getting Started & Python Bot Cheat Sheet

Welcome, **William & Xiaodong**! This guide covers everything you need to start coding your own Minecraft Python bots together.

---

## 1. Launching Minecraft `1.21.11`

Because Mineflayer is pinned to `1.21.11` for smooth bot physics and pathfinding:
1. Open the official **Minecraft Launcher**.
2. Click **Installations** at the top → **New Installation**.
3. Name it `Bot World 1.21.11`, select **Version: `release 1.21.11`**, and click **Create**.
4. Play that installation, click **Multiplayer** → **Add Server**, and enter `<Host-LAN-IP>:25565`.

---

## 2. Writing Your Own Bot in 20 Lines of Python

Copy `bots/william/my_first_bot.py` (or `bots/xiaodong/my_first_bot.py`) and edit!

```python
from mcbot import Bot

bot = Bot("WilliamBot", viewer=True)  # viewer=True gives you a live 3D camera link!

@bot.on_spawn
def ready():
    bot.say("Hello! Say !come or !mine oak_log 3")

@bot.on_command("!come")
def come(player, args):
    bot.say(f"Coming, {player}!")
    bot.come_to(player)

@bot.on_command("!mine")
def mine(player, args):
    block = args[0] if args else "oak_log"
    count = int(args[1]) if len(args) > 1 else 3
    got = bot.mine(block, count=count)
    bot.say(f"Mined {got}x {block}!")

bot.run()
```

> **Creating a brand-new bot name?** Because the server whitelist is turned on, add any new bot name once on the server PC (works live — no restart needed!):
> ```bash
> ./scripts/whitelist.sh add MyAwesomeBot
> ```

---

## 3. Python `mcbot` SDK Cheat Sheet

### Event Decorators
| Decorator | When It Runs |
| --- | --- |
| `@bot.on_spawn` | Once right after the bot spawns in the world |
| `@bot.on_chat` | Every chat message: `def fn(player, message):` |
| `@bot.on_command("!cmd")` | When chat starts with `!cmd`: `def fn(player, args):` |
| `@bot.on_player_joined` | When someone joins: `def fn(player):` |
| `@bot.on_death` | If the bot dies: `def fn():` |
| `@bot.on_interval(5)` | Repeats every 5 seconds while running |

### Senses (Reading the World)
- `bot.pos()` → `Position(x, y, z)`
- `bot.health()` → `0.0` to `20.0`
- `bot.food()` → `0.0` to `20.0`
- `bot.inventory()` → list of `Item(name, count)`
- `bot.nearby_players(radius=32)` → list of nearby players
- `bot.nearby_mobs(radius=24, hostile_only=False)` → list of nearby mobs
- `bot.nearby_blocks("oak_log", radius=32)` (or pass a list of block names!) → list of matching blocks
- `bot.time_of_day()` / `bot.is_day()` / `bot.block_light()` → world clock (0–24000), day/night flag, and light level (0–15)
- `bot.state()` → full `BotState` snapshot

### Actions (Moving, Mining, Building, Fighting)
- `bot.say("Hello!")` → send chat message
- `bot.look_at(x, y, z)` / `bot.look_at_player("William")`
- `bot.jump(times=2)`
- `bot.goto(x, y, z)` → walk to exact coordinates
- `bot.come_to("William", distance=2)` → walk over to a player
- `bot.follow("William", distance=3)` → keep following until `bot.stop()`
- `bot.mine("oak_log", count=5)` (or a list like `["oak_log", "birch_log"]`) → find, walk to, dig, and pick up blocks
- `bot.equip("iron_sword")` → hold an item
- `bot.drop("oak_log", count=3)` / `bot.drop_all()` → toss items to the ground
- `bot.place_block(x, y, z, "cobblestone")` → place a single block
- `bot.place_torch()` → place a torch at the bot's feet (if holding torches)
- `bot.build("tower", size=6)` → build `tower`, `bridge`, `wall`, or `shelter`
- `bot.attack_nearest_mob(radius=16)` → fight nearest hostile mob
- `bot.guard(radius=12)` → guard current spot against hostile mobs
- `bot.defend("William", radius=12)` → follow & protect a player
- `bot.stop()` → cancel current action immediately
- `bot.wait(2)` → pause for 2 seconds

---

## 4. Setting Up the AI Companion Bot (`06_ai_companion.py`)

Edit `.env` to pick **Google Gemini** or **local Ollama**:

### Option A: Google Gemini API
```env
AI_PROVIDER=gemini
GEMINI_API_KEY=your-key-from-aistudio.google.com
GEMINI_MODEL=gemini-4-hydrogen
```

### Option B: Local Ollama (Free, Offline)
1. Install Ollama and pull a tool-capable model (e.g., `ollama pull llama3.2` or `ollama pull qwen2.5:7b`).
2. Set in `.env`:
```env
AI_PROVIDER=ollama
OLLAMA_URL=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.2
```

Then run:
```bash
.venv/bin/python bots/templates/06_ai_companion.py
```
In Minecraft chat, talk to it naturally:
- `!ai check your inventory and come over to me`
- `Buddy, chop 4 oak logs and drop them for me`
- `Buddy, build a 5 block tall tower!`

---

## 5. Handy In-Game OP & WorldEdit Tips

Once you've run `./scripts/op.sh add <YourUsername> <WilliamUsername>`, you can use these in chat:
- `/gamemode creative` / `/gamemode survival` — switch modes anytime
- `/time set day` & `/weather clear` — instant sunshine for testing bots
- `/give WilliamBot cobblestone 64` — instantly hand blocks to a builder bot
- `/give GuardBot iron_sword 1` — arm your bodyguard bot
- `/tp MinerBot @p` — teleport a bot straight to you
- **WorldEdit**: `//wand` gives you the wooden axe to build bot testing arenas fast (`//set grass_block`, `//walls stone`, `//undo`)!

---

## 6. Fun Father & Son Bot Coding Challenges

1. **Tag / Hide-and-Seek Bot**: Write a bot that runs away whenever a player comes within 6 blocks (hint: compute the opposite vector from `bot.nearby_players()` and call `bot.goto()`).
2. **Lumberjack Team**: Run `WilliamBot` and `XiaodongBot` together — one chops `oak_log`, the other builds a `shelter`!
3. **Pyramid Builder**: Use nested `for` loops with `bot.place_block(x, y, z, "sandstone")` to construct a stepped pyramid!
4. **Night Watchman**: Use `@bot.on_interval(5)` to check for nearby zombies/creepers and yell warnings in chat before engaging.
5. **Custom AI Personality**: Copy `06_ai_companion.py`, change `SYSTEM_PROMPT` to speak like a pirate or medieval knight, and add a new custom tool!
