"""Xiaodong's Oracle (`XiaodongOracle`) — Beginner's Pacifist Survival Sidekick & Tutor.

Features:
  - Auto-follows xiaodongfu on join (and also answers commands from William!)
  - Pacifist Scout: never fights mobs; watches the clock for sunset/night/sunrise
    and shouts directional warnings whenever Creepers or hostile mobs approach!
  - Pure Survival Waypoints & Escort: !sethome, !save <name>, !places, !where, !guide [name]
  - Auto-Biome Gathering & Shelter: !wood [n], !stone [n], !coal [n], !dirt [n], !shelter
  - Lighting helper: !torch and !autotorch on|off (when carrying torches)
  - Built-in Offline Minecraft Oracle: !recipe <item>, !mob <name>, !next, !done, !controls
  - Optional AI Q&A: !ask <question> (uses Gemini gemini-4-hydrogen or local Ollama if configured)

Run:
  .venv/bin/python bots/xiaodong/oracle_bot.py
"""

from __future__ import annotations

import json
import math
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

# Allow running from repo root OR bots/xiaodong/
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from mcbot import Bot, BridgeError, Position
from oracle_knowledge import (
    ALL_LOG_BLOCKS,
    CONTROLS_SUMMARY,
    MILESTONES,
    compass_direction,
    horizontal_distance,
    lookup_mob,
    lookup_recipe,
)

OWNER_NAME = os.environ.get("ORACLE_OWNER", "xiaodongfu").strip()
WAYPOINTS_FILE = SCRIPT_DIR / "waypoints.json"
PROGRESS_FILE = SCRIPT_DIR / "progress.json"

ORACLE_SYSTEM_PROMPT = (
    "You are Xiaodong's Oracle, a calm, friendly, pacifist Minecraft tutor helping a brand-new "
    "player (Xiaodong) and his son William in Minecraft Java 1.21.11. "
    "Answer clearly in 1-2 short sentences (under 180 characters total) so it fits cleanly in Minecraft chat."
)


class StateStore:
    """Tiny thread-safe JSON persistence for saved waypoints and beginner milestones."""

    def __init__(self, waypoints_path: Path, progress_path: Path) -> None:
        self._lock = threading.Lock()
        self.waypoints_path = waypoints_path
        self.progress_path = progress_path

    def load_waypoints(self) -> dict[str, dict[str, float]]:
        with self._lock:
            if not self.waypoints_path.exists():
                return {}
            try:
                return json.loads(self.waypoints_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}

    def save_waypoint(self, name: str, pos: Position) -> None:
        key = name.strip().lower()
        with self._lock:
            data = {}
            if self.waypoints_path.exists():
                try:
                    data = json.loads(self.waypoints_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    data = {}
            data[key] = {"x": round(pos.x, 1), "y": round(pos.y, 1), "z": round(pos.z, 1)}
            self.waypoints_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def get_milestone_index(self) -> int:
        with self._lock:
            if not self.progress_path.exists():
                return 0
            try:
                data = json.loads(self.progress_path.read_text(encoding="utf-8"))
                return max(0, min(int(data.get("step", 0)), len(MILESTONES)))
            except (json.JSONDecodeError, ValueError):
                return 0

    def advance_milestone(self) -> int:
        with self._lock:
            idx = 0
            if self.progress_path.exists():
                try:
                    idx = int(json.loads(self.progress_path.read_text(encoding="utf-8")).get("step", 0))
                except (json.JSONDecodeError, ValueError):
                    idx = 0
            idx = min(idx + 1, len(MILESTONES))
            self.progress_path.write_text(json.dumps({"step": idx}, indent=2) + "\n", encoding="utf-8")
            return idx


def ask_optional_ai(question: str) -> str:
    """Answer a free-form Minecraft question via Gemini or Ollama if configured."""
    provider = os.environ.get("AI_PROVIDER", "gemini").strip().lower()

    if provider == "ollama":
        import requests

        url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        model = os.environ.get("OLLAMA_MODEL", "llama3.2").strip()
        try:
            resp = requests.post(
                f"{url}/api/chat",
                json={
                    "model": model,
                    "messages": [
                        {"role": "system", "content": ORACLE_SYSTEM_PROMPT},
                        {"role": "user", "content": question},
                    ],
                    "stream": False,
                },
                timeout=45,
            )
            resp.raise_for_status()
            reply = (resp.json().get("message", {}).get("content") or "").strip()
            return reply[:220] if reply else "I'm not sure — try !recipe or !mob!"
        except Exception as exc:  # noqa: BLE001
            return f"Local Ollama isn't reachable ({str(exc)[:60]}). Offline commands (!recipe, !mob, !next) still work!"

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        return (
            "Free-form !ask needs GEMINI_API_KEY in .env (or AI_PROVIDER=ollama). "
            "Offline !recipe, !mob, !next, and !controls work right now!"
        )

    from google import genai

    model = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen").strip()
    client = genai.Client(api_key=api_key)
    interaction = client.interactions.create(
        model=model,
        system_instruction=ORACLE_SYSTEM_PROMPT,
        input=question,
    )
    reply = (getattr(interaction, "output_text", None) or "").strip()
    return reply[:220] if reply else "I couldn't form an answer — try asking differently!"


class OracleController:
    """Coordinates XiaodongOracle's pacifist scouting, guiding, gathering, and tutoring."""

    def __init__(self, bot: Bot, store: StateStore) -> None:
        self.bot = bot
        self.store = store
        self.auto_torch = False
        self._escort_cancel = threading.Event()
        self._last_time_phase: str | None = None
        self._mob_alert_cooldown: dict[str, float] = {}
        self._last_torch_time = 0.0
        self._busy_lock = threading.Lock()
        self._is_busy = False

    def find_player_pos(self, player_name: str) -> Position | None:
        for p in self.bot.nearby_players(radius=64):
            if p.name.lower() == player_name.lower():
                return p.position
        return None

    def try_follow_owner(self, announce: bool = False) -> bool:
        try:
            if self.find_player_pos(OWNER_NAME):
                self.bot.follow(OWNER_NAME, distance=3)
                if announce:
                    self.bot.say(f"Xiaodong's Oracle is here and following {OWNER_NAME}! Type !help for commands.")
                return True
        except BridgeError:
            pass
        return False

    def cancel_all(self) -> None:
        self._escort_cancel.set()
        self._is_busy = False
        try:
            self.bot.stop()
        except BridgeError:
            pass

    # ------------------------------------------------------------------
    # Proactive Pacifist Scout Watchdogs
    # ------------------------------------------------------------------

    def check_time_and_torches(self) -> None:
        try:
            st = self.bot.state()
        except BridgeError:
            return

        tod = st.time_of_day
        # Classify current Minecraft day phase (0..24000)
        if 11000 <= tod < 12600:
            phase = "sunset"
        elif 12600 <= tod < 23000:
            phase = "night"
        else:
            phase = "day"

        if self._last_time_phase is None:
            # Record initial phase silently on startup (no spurious alert at boot)
            self._last_time_phase = phase
        elif phase != self._last_time_phase:
            self._last_time_phase = phase
            if phase == "sunset":
                self.bot.say("Heads up! Sunset is in ~1 minute — monsters come out soon. Try !shelter or !guide home!")
            elif phase == "night":
                self.bot.say("Night has fallen! Stay near torches or Right-Click a Bed to sleep until morning.")
            elif phase == "day":
                self.bot.say("Good morning! The sun is up — zombies and skeletons are burning away.")

        # Optional auto-torch placement in dark spots when carrying torches
        if self.auto_torch and not self._is_busy and st.block_light < 7:
            now = time.time()
            has_torch = any(i.name in ("torch", "soul_torch") for i in st.inventory)
            if has_torch and now - self._last_torch_time > 6.0:
                try:
                    res = self.bot.place_torch()
                    if res.get("placed"):
                        self._last_torch_time = now
                except BridgeError:
                    pass

    def check_nearby_dangers(self) -> None:
        """Pacifist scout: never fights, shouts directional alerts for Creepers & hostile mobs."""
        try:
            mobs = self.bot.nearby_mobs(radius=14, hostile_only=True)
            bot_pos = self.bot.pos()
        except BridgeError:
            return
        if not mobs:
            return

        owner_pos = self.find_player_pos(OWNER_NAME) or bot_pos
        now = time.time()

        # Prioritize Creepers first, then closest hostile mob within 10 blocks
        creepers = [m for m in mobs if m.name == "creeper" and horizontal_distance(owner_pos, m.position) <= 12]
        if creepers:
            c = min(creepers, key=lambda m: horizontal_distance(owner_pos, m.position))
            if now - self._mob_alert_cooldown.get("creeper", 0.0) > 15.0:
                self._mob_alert_cooldown["creeper"] = now
                dist = int(round(horizontal_distance(owner_pos, c.position)))
                direction = compass_direction(c.position.x - owner_pos.x, c.position.z - owner_pos.z)
                self.bot.say(f"WATCH OUT! Creeper {dist} blocks {direction} — step back so it doesn't explode!")
            return

        close_mobs = [m for m in mobs if horizontal_distance(owner_pos, m.position) <= 10]
        if close_mobs:
            m = min(close_mobs, key=lambda e: horizontal_distance(owner_pos, e.position))
            if now - self._mob_alert_cooldown.get(m.name, 0.0) > 25.0:
                self._mob_alert_cooldown[m.name] = now
                dist = int(round(horizontal_distance(owner_pos, m.position)))
                direction = compass_direction(m.position.x - owner_pos.x, m.position.z - owner_pos.z)
                self.bot.say(f"Scout alert: {m.name} spotted {dist} blocks {direction}!")

    # ------------------------------------------------------------------
    # Gather & Deliver Helper
    # ------------------------------------------------------------------

    def gather_and_deliver(self, player: str, label: str, blocks: str | list[str], count: int) -> None:
        if not self._busy_lock.acquire(blocking=False):
            self.bot.say("I'm busy with another task right now — type !stop first if you want to cancel it.")
            return
        self._is_busy = True
        try:
            count = max(1, min(count, 24))
            self.bot.say(f"On it, {player}! Gathering {count}x {label}...")
            mined = self.bot.mine(blocks, count=count, max_distance=48)
            if mined == 0:
                self.bot.say(f"I couldn't reach any {label} within 48 blocks.")
                return
            self.bot.say(f"Collected {mined}x {label}! Bringing it over to {player}...")
            try:
                self.bot.come_to(player, distance=2)
                dropped = self.bot.drop_all()
                self.bot.say(f"Delivered {dropped} items to {player}!")
            except BridgeError as exc:
                self.bot.say(f"Mined {mined}x {label}, but couldn't walk back: {exc}")
        except BridgeError as exc:
            self.bot.say(f"Gathering ran into a snag: {exc}")
        finally:
            self._is_busy = False
            self._busy_lock.release()

    # ------------------------------------------------------------------
    # Pure Survival Walking Escort (!guide <name>)
    # ------------------------------------------------------------------

    def guide_player_to(self, player: str, wp_name: str) -> None:
        waypoints = self.store.load_waypoints()
        target = waypoints.get(wp_name.lower())
        if not target:
            known = ", ".join(sorted(waypoints.keys())) or "none yet"
            self.bot.say(f"No waypoint named '{wp_name}'. Saved places: {known} (use !sethome first!).")
            return

        if not self._busy_lock.acquire(blocking=False):
            self.bot.say("I'm already busy — type !stop first if you want me to guide you instead.")
            return

        self._is_busy = True
        self._escort_cancel.clear()
        try:
            tx, ty, tz = target["x"], target["y"], target["z"]
            self.bot.say(f"Follow me to '{wp_name}' ({tx:.0f}, {ty:.0f}, {tz:.0f})! Say !stop anytime.")

            for _ in range(40):
                if self._escort_cancel.is_set():
                    return

                cur = self.bot.pos()
                rem_dx = tx - cur.x
                rem_dz = tz - cur.z
                rem_dist = math.hypot(rem_dx, rem_dz)
                if rem_dist <= 4.0:
                    self.bot.say(f"We arrived at '{wp_name}', {player}!")
                    return

                # Wait if the player fell more than 10 blocks behind
                p_pos = self.find_player_pos(player)
                if p_pos and horizontal_distance(cur, p_pos) > 10.0:
                    try:
                        self.bot.look_at_player(player)
                    except BridgeError:
                        pass
                    direction = compass_direction(rem_dx, rem_dz)
                    self.bot.say(f"Waiting for you, {player}! Walk toward me ({rem_dist:.0f}m {direction} to {wp_name}).")
                    waited = 0.0
                    while waited < 25.0 and not self._escort_cancel.is_set():
                        time.sleep(1.5)
                        waited += 1.5
                        p_pos = self.find_player_pos(player)
                        if not p_pos or horizontal_distance(self.bot.pos(), p_pos) <= 7.0:
                            break
                    if self._escort_cancel.is_set():
                        return

                # Take a ~10-block hop toward the waypoint
                step = min(10.0, rem_dist)
                nx = cur.x + (rem_dx / rem_dist) * step
                nz = cur.z + (rem_dz / rem_dist) * step
                ny = ty if rem_dist <= 12.0 else cur.y
                try:
                    self.bot.goto(nx, ny, nz, range=2.5)
                except BridgeError:
                    # Try going directly if the intermediate height differed
                    try:
                        self.bot.goto(tx, ty, tz, range=4.0)
                    except BridgeError as exc:
                        self.bot.say(f"Terrain is tricky here ({exc}). Head {rem_dist:.0f}m {compass_direction(rem_dx, rem_dz)}!")
                        return
        finally:
            self._is_busy = False
            self._busy_lock.release()


def run_self_test() -> int:
    """Offline self-test verifying recipes, mob tips, compass math, and waypoint persistence."""
    assert "Pickaxe" in lookup_recipe("pickaxe")
    assert "Pickaxe" in lookup_recipe("pikaxe")  # fuzzy typo handling
    assert "Torch" in lookup_recipe("torch")
    assert "EXPLODES" in lookup_mob("creeper")
    assert compass_direction(0, -10) == "North"
    assert compass_direction(10, -10) == "North-East"
    assert compass_direction(10, 0) == "East"
    assert compass_direction(0, 10) == "South"
    assert compass_direction(-10, 0) == "West"

    tmp_wp = SCRIPT_DIR / ".tmp_test_waypoints.json"
    tmp_pr = SCRIPT_DIR / ".tmp_test_progress.json"
    try:
        store = StateStore(tmp_wp, tmp_pr)
        store.save_waypoint("home", Position(-12.5, 64.0, -110.2))
        loaded = store.load_waypoints()
        assert loaded["home"]["x"] == -12.5
        assert store.get_milestone_index() == 0
        assert store.advance_milestone() == 1
        assert store.get_milestone_index() == 1
    finally:
        tmp_wp.unlink(missing_ok=True)
        tmp_pr.unlink(missing_ok=True)

    print(f"[self-test] OK — Oracle knowledge ({len(MILESTONES)} milestones), compass & StateStore verified!")
    return 0


def build_bot() -> Bot:
    bot = Bot("XiaodongOracle", viewer=True)
    store = StateStore(WAYPOINTS_FILE, PROGRESS_FILE)
    oracle = OracleController(bot, store)

    @bot.on_spawn
    def on_spawn():
        if not oracle.try_follow_owner(announce=True):
            bot.say("Greetings! I am Xiaodong's Oracle (Pacifist Scout & Guide). Type !help to see what I can do!")

    @bot.on_player_joined
    def on_join(player: str):
        if player.lower() == OWNER_NAME.lower():
            bot.say(f"Welcome back, {player}! Xiaodong's Oracle is heading your way.")
            bot.wait(1.0)
            oracle.try_follow_owner(announce=False)
        else:
            bot.say(f"Welcome, {player}! I'm Xiaodong's Oracle — type !help if you need recipes, wood, or a guide!")

    @bot.on_interval(5)
    def watch_time():
        oracle.check_time_and_torches()

    @bot.on_interval(4)
    def watch_mobs():
        oracle.check_nearby_dangers()

    # ---- Companionship ----
    @bot.on_command("!come")
    def cmd_come(player: str, args: list[str]):
        oracle.cancel_all()
        target = args[0] if args else player
        bot.say(f"Coming to {target}!")
        try:
            bot.come_to(target, distance=2)
        except BridgeError as exc:
            bot.say(f"Couldn't reach {target}: {exc}")

    @bot.on_command("!follow")
    def cmd_follow(player: str, args: list[str]):
        oracle.cancel_all()
        target = args[0] if args else player
        try:
            bot.follow(target, distance=3)
            bot.say(f"Following {target}! I'll keep watch for sunset and nearby monsters.")
        except BridgeError as exc:
            bot.say(f"Can't see {target} nearby: {exc}")

    @bot.on_command("!stop")
    def cmd_stop(player: str, args: list[str]):
        oracle.cancel_all()
        bot.say("Stopped! Waiting right here.")

    # ---- Pacifist SOS & Lighting ----
    @bot.on_command("!sos")
    def cmd_sos(player: str, args: list[str]):
        oracle.cancel_all()
        bot.say(f"Hold on, {player}! Checking dangers & escape routes...")
        try:
            bot.come_to(player, distance=3)
        except BridgeError:
            pass
        p_pos = oracle.find_player_pos(player) or bot.pos()
        mobs = bot.nearby_mobs(radius=18, hostile_only=True)
        if mobs:
            summary = ", ".join(
                f"{m.name} ({int(round(horizontal_distance(p_pos, m.position)))}m "
                f"{compass_direction(m.position.x - p_pos.x, m.position.z - p_pos.z)})"
                for m in mobs[:3]
            )
            bot.say(f"Nearby threats: {summary} — run the opposite way!")
        else:
            bot.say("Good news: no hostile mobs within 18 blocks right now!")

        home = store.load_waypoints().get("home")
        if home:
            dist = int(round(horizontal_distance(p_pos, home)))
            direction = compass_direction(home["x"] - p_pos.x, home["z"] - p_pos.z)
            bot.say(f"Home is {dist}m {direction}! Type `!guide home` to follow me back, or `!shelter` for a quick roof.")
        else:
            bot.say("Tip: Eat food with Right-Click, type `!shelter` if I have blocks, or `/time set day` if needed.")

    @bot.on_command("!helpme")
    def cmd_helpme(player: str, args: list[str]):
        cmd_sos(player, args)

    @bot.on_command("!torch")
    def cmd_torch(player: str, args: list[str]):
        res = bot.place_torch()
        if res.get("placed"):
            bot.say("Placed a torch to light up this area!")
        else:
            bot.say(f"Couldn't place a torch: {res.get('reason', 'toss me torches with Q!')}")

    @bot.on_command("!autotorch")
    def cmd_autotorch(player: str, args: list[str]):
        val = args[0].lower() if args else ("off" if oracle.auto_torch else "on")
        oracle.auto_torch = val in ("on", "true", "1", "yes")
        status = "ON (give me torches with Q!)" if oracle.auto_torch else "OFF"
        bot.say(f"Auto-torch lighting is now {status}.")

    # ---- Waypoints & Pure Survival Escort ----
    @bot.on_command("!sethome")
    def cmd_sethome(player: str, args: list[str]):
        pos = oracle.find_player_pos(player) or bot.pos()
        store.save_waypoint("home", pos)
        bot.say(f"Saved 'home' at {pos}! Anytime you get lost, type `!where` or `!guide home`.")

    @bot.on_command("!save")
    def cmd_save(player: str, args: list[str]):
        if not args:
            bot.say("Usage: `!save <name>` (e.g. `!save mine` or `!save farm`)")
            return
        name = args[0].strip().lower()
        pos = oracle.find_player_pos(player) or bot.pos()
        store.save_waypoint(name, pos)
        bot.say(f"Saved waypoint '{name}' at {pos}!")

    @bot.on_command("!places")
    def cmd_places(player: str, args: list[str]):
        wps = store.load_waypoints()
        if not wps:
            bot.say("No saved places yet! Stand at your base and type `!sethome`.")
            return
        cur = oracle.find_player_pos(player) or bot.pos()
        parts = []
        for name, wp in sorted(wps.items()):
            d = int(round(horizontal_distance(cur, wp)))
            c = compass_direction(wp["x"] - cur.x, wp["z"] - cur.z)
            parts.append(f"{name} ({d}m {c})")
        bot.say("Saved places: " + ", ".join(parts[:6]))

    @bot.on_command("!where")
    def cmd_where(player: str, args: list[str]):
        cur = oracle.find_player_pos(player) or bot.pos()
        name = args[0].lower() if args else "home"
        wp = store.load_waypoints().get(name)
        if wp:
            dist = int(round(horizontal_distance(cur, wp)))
            direction = compass_direction(wp["x"] - cur.x, wp["z"] - cur.z)
            bot.say(f"You're at {cur}. '{name}' is {dist} blocks {direction} ({wp['x']:.0f}, {wp['y']:.0f}, {wp['z']:.0f}).")
        else:
            bot.say(f"You're at {cur}. (No '{name}' saved yet — type `!sethome` at your base!)")

    @bot.on_command("!guide")
    def cmd_guide(player: str, args: list[str]):
        name = args[0].lower() if args else "home"
        oracle.guide_player_to(player, name)

    # ---- Auto-Biome Resource Helper & Builder ----
    @bot.on_command("!wood")
    def cmd_wood(player: str, args: list[str]):
        count = int(args[0]) if args and args[0].isdigit() else 6
        oracle.gather_and_deliver(player, "wood logs", ALL_LOG_BLOCKS, count)

    @bot.on_command("!stone")
    def cmd_stone(player: str, args: list[str]):
        count = int(args[0]) if args and args[0].isdigit() else 8
        oracle.gather_and_deliver(player, "stone", ["stone", "cobblestone"], count)

    @bot.on_command("!coal")
    def cmd_coal(player: str, args: list[str]):
        count = int(args[0]) if args and args[0].isdigit() else 6
        oracle.gather_and_deliver(player, "coal ore", ["coal_ore", "deepslate_coal_ore"], count)

    @bot.on_command("!dirt")
    def cmd_dirt(player: str, args: list[str]):
        count = int(args[0]) if args and args[0].isdigit() else 8
        oracle.gather_and_deliver(player, "dirt", ["dirt", "grass_block"], count)

    @bot.on_command("!shelter")
    def cmd_shelter(player: str, args: list[str]):
        oracle.cancel_all()
        bot.say("Building a 5x5 starter shelter! (Toss me dirt or cobblestone with Q if I run short.)")
        try:
            res = bot.build("shelter", size=5)
            placed = res.get("placed", 0)
            attempted = res.get("attempted", 0)
            note = res.get("note")
            msg = f"Shelter update: placed {placed}/{attempted} blocks."
            if note:
                msg += f" ({note})"
            bot.say(msg)
        except BridgeError as exc:
            bot.say(f"Shelter error: {exc}")

    @bot.on_command("!inv")
    def cmd_inv(player: str, args: list[str]):
        items = bot.inventory()
        if not items:
            bot.say("My backpack is empty!")
            return
        bot.say("Backpack: " + ", ".join(str(i) for i in items[:8]))

    @bot.on_command("!drop")
    def cmd_drop(player: str, args: list[str]):
        dropped = bot.drop_all()
        bot.say(f"Dropped {dropped} items at my feet.")

    # ---- Beginner Oracle Knowledge & Optional AI Q&A ----
    @bot.on_command("!recipe")
    def cmd_recipe(player: str, args: list[str]):
        bot.say(lookup_recipe(" ".join(args)))

    @bot.on_command("!mob")
    def cmd_mob(player: str, args: list[str]):
        bot.say(lookup_mob(" ".join(args)))

    @bot.on_command("!next")
    def cmd_next(player: str, args: list[str]):
        idx = store.get_milestone_index()
        if idx >= len(MILESTONES):
            bot.say("You finished all 10 Beginner Milestones! You're a real Minecrafter now!")
            return
        title, tip = MILESTONES[idx]
        bot.say(f"Step {idx + 1}/{len(MILESTONES)} [{title}]: {tip} (Type !done when finished!)")

    @bot.on_command("!done")
    def cmd_done(player: str, args: list[str]):
        new_idx = store.advance_milestone()
        if new_idx >= len(MILESTONES):
            bot.say("Awesome job — all 10 Beginner Milestones complete!")
            return
        title, tip = MILESTONES[new_idx]
        bot.say(f"Nice! Next up — Step {new_idx + 1}/{len(MILESTONES)} [{title}]: {tip}")

    @bot.on_command("!controls")
    def cmd_controls(player: str, args: list[str]):
        bot.say(CONTROLS_SUMMARY)

    @bot.on_command("!time")
    def cmd_time(player: str, args: list[str]):
        st = bot.state()
        tod = st.time_of_day
        status = "Daytime" if st.is_day else "Nighttime"
        if 11000 <= tod < 12600:
            status = "Sunset soon"
        bot.say(f"World time: {tod}/24000 ({status}) | Light here: {st.block_light}/15")

    @bot.on_command("!ask")
    def cmd_ask(player: str, args: list[str]):
        question = " ".join(args).strip()
        if not question:
            bot.say("Ask me anything! Example: `!ask how do I make iron armor?`")
            return
        bot.say(ask_optional_ai(question))

    @bot.on_chat
    def on_natural_oracle(player: str, message: str):
        lower = message.lower().strip()
        if lower.startswith("oracle,") or lower.startswith("oracle "):
            question = message.split(" ", 1)[1].strip() if " " in message else ""
            if question:
                bot.say(ask_optional_ai(question))

    @bot.on_command("!help")
    def cmd_help(player: str, args: list[str]):
        bot.say(
            "Xiaodong's Oracle: !follow !come !stop | !wood !stone !coal !shelter | "
            "!sethome !where !guide !sos | !next !recipe !mob !controls !time !ask"
        )

    @bot.on_command("!oracle")
    def cmd_oracle(player: str, args: list[str]):
        cmd_help(player, args)

    return bot


def main() -> None:
    if "--self-test" in sys.argv:
        raise SystemExit(run_self_test())
    build_bot().run()


if __name__ == "__main__":
    main()
