"""Beginner-friendly synchronous Minecraft Bot SDK."""

from __future__ import annotations

import os
import shlex
import threading
import time
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

from .client import BridgeClient, BridgeError
from .models import BlockInfo, BotState, Entity, Item, Position


def _load_project_env() -> None:
    """Load .env from current directory or nearest parent containing .env."""
    cwd = Path.cwd()
    for parent in [cwd, *cwd.parents]:
        candidate = parent / ".env"
        if candidate.is_file():
            load_dotenv(candidate, override=False)
            return
    load_dotenv(override=False)


class Bot:
    """A friendly Python interface to control a Minecraft bot via the local Bot Bridge.

    Example:
        from mcbot import Bot

        bot = Bot("WilliamBot")

        @bot.on_command("!come")
        def come(player, args):
            bot.say(f"On my way, {player}!")
            bot.come_to(player)

        bot.run()
    """

    def __init__(
        self,
        username: str,
        *,
        bridge_url: str | None = None,
        token: str | None = None,
        viewer: bool = False,
        first_person: bool = True,
        version: str | None = None,
        mc_host: str | None = None,
        mc_port: int | None = None,
    ) -> None:
        _load_project_env()
        self.username = username.strip()
        if not self.username:
            raise ValueError("Bot username cannot be empty")

        self.bridge_url = bridge_url or os.environ.get("BRIDGE_URL", "ws://127.0.0.1:8765")
        self.token = token if token is not None else os.environ.get("BRIDGE_TOKEN", "")
        self.viewer = viewer
        self.first_person = first_person
        self.version = version or os.environ.get("MC_VERSION") or None
        self.mc_host = mc_host
        self.mc_port = mc_port

        self._client = BridgeClient(self.bridge_url, token=self.token, on_event=self._dispatch_event)
        self._spawned_event = threading.Event()
        self._stop_event = threading.Event()
        self._kicked_reason: str | None = None
        self._viewer_port: int | None = None

        self._spawn_handlers: list[Callable[[], Any]] = []
        self._chat_handlers: list[Callable[[str, str], Any]] = []
        self._command_handlers: dict[str, Callable[[str, list[str]], Any]] = {}
        self._death_handlers: list[Callable[[], Any]] = []
        self._join_handlers: list[Callable[[str], Any]] = []
        self._interval_handlers: list[tuple[float, Callable[[], Any]]] = []
        self._interval_threads: list[threading.Thread] = []

    # ------------------------------------------------------------------
    # Event Decorators
    # ------------------------------------------------------------------

    def on_spawn(self, fn: Callable[[], Any]) -> Callable[[], Any]:
        """Run `fn()` right after the bot spawns into the world."""
        self._spawn_handlers.append(fn)
        return fn

    def on_chat(self, fn: Callable[[str, str], Any]) -> Callable[[str, str], Any]:
        """Run `fn(player, message)` whenever another player sends a chat message."""
        self._chat_handlers.append(fn)
        return fn

    def on_command(self, prefix: str) -> Callable[[Callable[[str, list[str]], Any]], Callable[[str, list[str]], Any]]:
        """Run `fn(player, args)` when chat starts with `prefix` (e.g., `!mine oak_log 5`)."""
        key = prefix.strip().lower()

        def decorator(fn: Callable[[str, list[str]], Any]) -> Callable[[str, list[str]], Any]:
            self._command_handlers[key] = fn
            return fn

        return decorator

    def on_death(self, fn: Callable[[], Any]) -> Callable[[], Any]:
        """Run `fn()` if the bot dies."""
        self._death_handlers.append(fn)
        return fn

    def on_player_joined(self, fn: Callable[[str], Any]) -> Callable[[str], Any]:
        """Run `fn(player_name)` when another player joins the server."""
        self._join_handlers.append(fn)
        return fn

    def on_interval(self, seconds: float) -> Callable[[Callable[[], Any]], Callable[[], Any]]:
        """Run `fn()` repeatedly every `seconds` while the bot is running."""
        def decorator(fn: Callable[[], Any]) -> Callable[[], Any]:
            self._interval_handlers.append((max(0.2, float(seconds)), fn))
            return fn

        return decorator

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def connect(self, timeout: float = 20.0) -> BotState:
        """Connect to the Bot Bridge and wait until the bot spawns in Minecraft."""
        self._spawned_event.clear()
        self._stop_event.clear()
        self._kicked_reason = None

        print(f"[{self.username}] Connecting to Bot Bridge at {self.bridge_url}...")
        self._client.connect(timeout=min(timeout, 10.0))

        spawn_params: dict[str, Any] = {
            "username": self.username,
            "viewer": self.viewer,
            "first_person": self.first_person,
        }
        if self.version:
            spawn_params["version"] = self.version
        if self.mc_host:
            spawn_params["mc_host"] = self.mc_host
        if self.mc_port:
            spawn_params["mc_port"] = self.mc_port

        self._client.call("spawn", spawn_params, timeout=15.0)

        if not self._spawned_event.wait(timeout=timeout):
            reason = self._kicked_reason
            self.disconnect()
            if reason:
                hint = ""
                if "whitelist" in reason.lower():
                    hint = f"\nHint: Add this bot to the whitelist on the server PC:\n  ./scripts/whitelist.sh add {self.username}"
                raise BridgeError(f"Bot '{self.username}' was kicked while joining: {reason}{hint}")
            raise BridgeError(
                f"Timed out waiting for '{self.username}' to spawn in Minecraft. "
                "Is the PaperMC server running?"
            )

        state = self.state()
        self._viewer_port = state.viewer_port
        pos_str = str(state.position) if state.position else "(unknown)"
        print(f"[{self.username}] Spawned in Minecraft at {pos_str}!")
        if self._viewer_port:
            host = self.bridge_url.split("://", 1)[-1].split(":", 1)[0].split("/", 1)[0]
            print(f"[{self.username}] 3D First-Person Viewer: http://{host}:{self._viewer_port}")
        self._start_intervals()
        return state

    def _start_intervals(self) -> None:
        for interval_sec, fn in self._interval_handlers:
            def runner(sec: float = interval_sec, callback: Callable[[], Any] = fn) -> None:
                while not self._stop_event.wait(sec):
                    try:
                        callback()
                    except Exception as exc:  # noqa: BLE001
                        print(f"[{self.username}] Interval error: {exc}")

            t = threading.Thread(target=runner, daemon=True)
            t.start()
            self._interval_threads.append(t)

    def run(self) -> None:
        """Connect, spawn, and keep the bot alive handling chat/commands until Ctrl+C."""
        try:
            self.connect()
            print(f"[{self.username}] Running! Press Ctrl+C to disconnect.")
            while not self._stop_event.is_set() and not self._client.is_closed:
                time.sleep(0.25)
        except KeyboardInterrupt:
            print(f"\n[{self.username}] Stopping (Ctrl+C)...")
        finally:
            self.disconnect()

    def disconnect(self) -> None:
        """Cleanly disconnect the bot from Minecraft and the Bridge."""
        self._stop_event.set()
        if not self._client.is_closed:
            try:
                self._client.call("disconnect", {}, timeout=5.0)
            except Exception:  # noqa: BLE001
                pass
        self._client.close()

    def __enter__(self) -> Bot:
        self.connect()
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        self.disconnect()

    def _dispatch_event(self, event_name: str, data: dict[str, Any]) -> None:
        if event_name == "spawn":
            self._viewer_port = data.get("viewerPort")
            self._spawned_event.set()
            for fn in self._spawn_handlers:
                fn()
        elif event_name == "chat":
            player = str(data.get("player", ""))
            message = str(data.get("message", ""))
            if not player or player == self.username:
                return
            # Check !command handlers first
            try:
                parts = shlex.split(message)
            except ValueError:
                parts = message.split()
            if parts:
                cmd = parts[0].lower()
                if cmd in self._command_handlers:
                    self._command_handlers[cmd](player, parts[1:])
            for fn in self._chat_handlers:
                fn(player, message)
        elif event_name == "death":
            for fn in self._death_handlers:
                fn()
        elif event_name == "player_joined":
            player = str(data.get("player", ""))
            for fn in self._join_handlers:
                fn(player)
        elif event_name == "kicked":
            self._kicked_reason = str(data.get("reason", "kicked"))
            print(f"[{self.username}] Kicked from server: {self._kicked_reason}")
            if "whitelist" in self._kicked_reason.lower():
                print(f"[{self.username}] Hint: Run `./scripts/whitelist.sh add {self.username}` on the server PC.")
            self._stop_event.set()
        elif event_name in ("end", "bridge_closed"):
            if not self._stop_event.is_set():
                reason = data.get("reason", event_name)
                print(f"[{self.username}] Disconnected ({reason}).")
            self._stop_event.set()

    # ------------------------------------------------------------------
    # Senses & Status
    # ------------------------------------------------------------------

    def state(self) -> BotState:
        """Return full current status (position, health, food, task, inventory)."""
        return BotState.from_dict(self._client.call("get_state"))

    def pos(self) -> Position:
        """Return the bot's current (x, y, z) Position."""
        st = self.state()
        return st.position or Position(0.0, 0.0, 0.0)

    def health(self) -> float:
        """Return current health (0 to 20)."""
        return self.state().health

    def food(self) -> float:
        """Return current hunger/food level (0 to 20)."""
        return self.state().food

    def time_of_day(self) -> int:
        """Return Minecraft world time of day (0=sunrise, 6000=noon, 12000=sunset, 18000=midnight)."""
        return self.state().time_of_day

    def is_day(self) -> bool:
        """Return True during daytime, False at night."""
        return self.state().is_day

    def block_light(self) -> int:
        """Return the block light level (0 to 15) where the bot is standing."""
        return self.state().block_light

    def inventory(self) -> list[Item]:
        """Return a list of items currently in the bot's inventory."""
        raw = self._client.call("get_inventory")
        return [Item.from_dict(i) for i in raw]

    def nearby_players(self, radius: float = 32) -> list[Entity]:
        """Return nearby human/bot players within `radius` blocks."""
        raw = self._client.call("nearby_players", {"radius": radius})
        return [Entity.from_dict(e) for e in raw]

    def nearby_mobs(self, radius: float = 24, hostile_only: bool = False) -> list[Entity]:
        """Return nearby mobs within `radius` blocks."""
        raw = self._client.call("nearby_mobs", {"radius": radius, "hostile_only": hostile_only})
        return [Entity.from_dict(e) for e in raw]

    def nearby_blocks(self, block_name: str | list[str], radius: float = 32, count: int = 16) -> list[BlockInfo]:
        """Find nearby blocks of type `block_name` (string or list of block names)."""
        raw = self._client.call("nearby_blocks", {"block": block_name, "radius": radius, "count": count})
        return [BlockInfo.from_dict(b) for b in raw]

    # ------------------------------------------------------------------
    # Actions: Chat & Movement
    # ------------------------------------------------------------------

    def say(self, message: str) -> None:
        """Send a chat message in Minecraft."""
        self._client.call("chat", {"message": str(message)})

    def look_at(self, x: float, y: float, z: float) -> None:
        """Turn the bot's head to look at world coordinates (x, y, z)."""
        self._client.call("look_at", {"x": x, "y": y, "z": z})

    def look_at_player(self, player: str) -> None:
        """Turn to look at the named player."""
        self._client.call("look_at_player", {"player": player})

    def jump(self, times: int = 1) -> int:
        """Jump up and down `times` times."""
        res = self._client.call("jump", {"times": times})
        return int(res.get("jumped", times))

    def goto(self, x: float, y: float, z: float, range: float = 1.0) -> Position:
        """Walk using pathfinding to coordinates (x, y, z)."""
        res = self._client.call("goto", {"x": x, "y": y, "z": z, "range": range}, timeout=120.0)
        return Position.from_dict(res.get("position")) or self.pos()

    def come_to(self, player: str, distance: float = 2.0) -> Position:
        """Walk over to `player` and stop within `distance` blocks."""
        res = self._client.call("come_to", {"player": player, "distance": distance}, timeout=120.0)
        return Position.from_dict(res.get("position")) or self.pos()

    def follow(self, player: str, distance: float = 3.0) -> None:
        """Continuously follow `player` until `bot.stop()` is called."""
        self._client.call("follow", {"player": player, "distance": distance})

    def stop(self) -> None:
        """Stop walking, following, mining, building, or guarding immediately."""
        self._client.call("stop")

    def wait(self, seconds: float) -> None:
        """Pause for `seconds` (wakes early if the bot is shutting down)."""
        self._stop_event.wait(max(0.0, float(seconds)))

    # ------------------------------------------------------------------
    # Actions: Mining, Inventory & Building
    # ------------------------------------------------------------------

    def mine(self, block_name: str | list[str], count: int = 1, max_distance: int = 48) -> int:
        """Find and mine up to `count` blocks of `block_name` (string or list of names).

        Returns the number of blocks mined.
        """
        res = self._client.call(
            "mine",
            {"block": block_name, "count": count, "max_distance": max_distance},
            timeout=300.0,
        )
        return int(res.get("mined", 0))

    def equip(self, item_name: str, destination: str = "hand") -> str:
        """Equip an item from inventory (e.g., 'iron_sword', 'oak_planks')."""
        res = self._client.call("equip", {"item": item_name, "destination": destination})
        return str(res.get("equipped", item_name))

    def drop(self, item_name: str, count: int | None = None) -> int:
        """Drop a specific item from inventory."""
        res = self._client.call("drop", {"item": item_name, "count": count})
        return int(res.get("count", 0))

    def drop_all(self) -> int:
        """Drop all items currently in inventory."""
        res = self._client.call("drop_all")
        return int(res.get("dropped_items", 0))

    def place_block(self, x: int, y: int, z: int, block_name: str | None = None) -> bool:
        """Place a block at integer world coordinates (x, y, z)."""
        res = self._client.call("place_block", {"x": x, "y": y, "z": z, "block": block_name})
        return bool(res.get("placed", False))

    def place_torch(self) -> dict[str, Any]:
        """Place a torch on the ground near the bot's feet (requires torches in inventory)."""
        return self._client.call("place_torch")

    def build(self, shape: str, size: int = 5, block_name: str | None = None) -> dict[str, Any]:
        """Build a simple structure in front of the bot.

        Supported shapes: 'tower', 'bridge', 'wall', 'shelter'.
        """
        return self._client.call(
            "build",
            {"shape": shape, "size": size, "block": block_name},
            timeout=180.0,
        )

    # ------------------------------------------------------------------
    # Actions: Combat & Guarding
    # ------------------------------------------------------------------

    def attack_nearest_mob(self, radius: float = 16) -> dict[str, Any]:
        """Attack the nearest hostile mob within `radius` blocks (never attacks players)."""
        return self._client.call("attack_nearest_mob", {"radius": radius})

    def guard(self, radius: float = 12) -> dict[str, Any]:
        """Guard the bot's current spot against hostile mobs until `bot.stop()`."""
        return self._client.call("guard", {"radius": radius})

    def defend(self, player: str, radius: float = 12) -> dict[str, Any]:
        """Follow `player` and defend them against hostile mobs until `bot.stop()`."""
        return self._client.call("defend", {"player": player, "radius": radius})
