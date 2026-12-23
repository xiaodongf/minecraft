"""06 AI Companion Bot — Understands natural-language English requests in Minecraft chat!

Supports BOTH Google Gemini API (google-genai Interactions API) and local Ollama.
Configure in your `.env` file:
  AI_PROVIDER=gemini            # or "ollama"
  GEMINI_API_KEY=...            # for Gemini (default model: gemini-4-hydrogen)
  OLLAMA_URL=http://127.0.0.1:11434
  OLLAMA_MODEL=llama3.2

How to talk to BuddyAI in Minecraft chat:
  !ai come over here and chop 3 oak logs
  Buddy, follow William and protect him from zombies!
  !reset                        -> Clears AI conversation memory
"""

from __future__ import annotations

import json
import os
import sys
import threading
from typing import Any

from mcbot import Bot, BridgeError

SYSTEM_PROMPT = """You are BuddyAI, a helpful, cheerful Minecraft bot playing with Xiaodong and his son William.
You can control your Minecraft character by calling the provided tools.
Rules:
- Keep chat replies short (1-2 friendly sentences, under 180 characters) so they read nicely in Minecraft chat.
- Always use a tool when asked to move, follow, mine, build, guard, defend, check inventory, or stop.
- Never mine more than 16 blocks or build larger than size 12 in a single request.
- If a tool reports an error (like missing blocks in inventory), explain it kindly and suggest how the player can help.
"""

TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "get_status",
        "description": "Check the bot's current position, health, food, task, inventory, and nearby players/mobs.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "come_to_player",
        "description": "Walk over to a player in Minecraft.",
        "parameters": {
            "type": "object",
            "properties": {
                "player": {"type": "string", "description": "Exact Minecraft username to walk to."},
            },
            "required": ["player"],
        },
    },
    {
        "name": "follow_player",
        "description": "Continuously follow a player around the world.",
        "parameters": {
            "type": "object",
            "properties": {
                "player": {"type": "string", "description": "Minecraft username to follow."},
                "distance": {"type": "integer", "description": "Follow distance in blocks (2 to 6)."},
            },
            "required": ["player"],
        },
    },
    {
        "name": "mine_blocks",
        "description": "Find and mine/chop nearby blocks such as oak_log, birch_log, stone, dirt, or coal_ore.",
        "parameters": {
            "type": "object",
            "properties": {
                "block": {"type": "string", "description": "Minecraft block ID (e.g., oak_log, stone, dirt)."},
                "count": {"type": "integer", "description": "How many blocks to mine (1 to 16)."},
            },
            "required": ["block"],
        },
    },
    {
        "name": "build_structure",
        "description": "Build a simple structure (tower, bridge, wall, or shelter) using blocks in inventory.",
        "parameters": {
            "type": "object",
            "properties": {
                "shape": {"type": "string", "enum": ["tower", "bridge", "wall", "shelter"]},
                "size": {"type": "integer", "description": "Height or length (1 to 12)."},
                "block": {"type": "string", "description": "Optional Minecraft block ID to build with."},
            },
            "required": ["shape"],
        },
    },
    {
        "name": "guard_area",
        "description": "Guard the bot's current location against hostile mobs.",
        "parameters": {
            "type": "object",
            "properties": {
                "radius": {"type": "integer", "description": "Guard radius in blocks (4 to 20)."},
            },
            "required": [],
        },
    },
    {
        "name": "defend_player",
        "description": "Follow a player and defend them against hostile mobs.",
        "parameters": {
            "type": "object",
            "properties": {
                "player": {"type": "string", "description": "Minecraft username to protect."},
            },
            "required": ["player"],
        },
    },
    {
        "name": "drop_all_items",
        "description": "Drop all items currently in the bot's inventory onto the ground.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "jump",
        "description": "Jump happily in place.",
        "parameters": {
            "type": "object",
            "properties": {
                "times": {"type": "integer", "description": "Number of jumps (1 to 5)."},
            },
            "required": [],
        },
    },
    {
        "name": "stop_actions",
        "description": "Stop walking, following, mining, building, or guarding immediately.",
        "parameters": {"type": "object", "properties": {}, "required": []},
    },
]


def execute_bot_tool(bot: Any, name: str, args: dict[str, Any], default_player: str) -> tuple[str, bool]:
    """Run a bounded Bot SDK action and return (result_json_str, is_error)."""
    try:
        if name == "get_status":
            st = bot.state()
            data = {
                "position": str(st.position),
                "health": st.health,
                "food": st.food,
                "task": st.task,
                "inventory": [str(i) for i in st.inventory[:12]],
                "nearby_players": [p.name for p in bot.nearby_players(32)],
                "nearby_hostile_mobs": [m.name for m in bot.nearby_mobs(24, hostile_only=True)[:8]],
            }
            return json.dumps(data), False

        if name == "come_to_player":
            player = str(args.get("player") or default_player)
            pos = bot.come_to(player)
            return json.dumps({"arrived": True, "player": player, "position": str(pos)}), False

        if name == "follow_player":
            player = str(args.get("player") or default_player)
            dist = max(2, min(int(args.get("distance", 3)), 6))
            bot.follow(player, distance=dist)
            return json.dumps({"following": player, "distance": dist}), False

        if name == "mine_blocks":
            block = str(args.get("block", "oak_log")).strip().lower()
            count = max(1, min(int(args.get("count", 3)), 16))
            mined = bot.mine(block, count=count)
            return json.dumps({"block": block, "requested": count, "mined": mined}), False

        if name == "build_structure":
            shape = str(args.get("shape", "tower")).strip().lower()
            size = max(1, min(int(args.get("size", 5)), 12))
            block = args.get("block")
            res = bot.build(shape=shape, size=size, block_name=block)
            return json.dumps(res), False

        if name == "guard_area":
            radius = max(4, min(int(args.get("radius", 12)), 20))
            res = bot.guard(radius=radius)
            return json.dumps(res), False

        if name == "defend_player":
            player = str(args.get("player") or default_player)
            res = bot.defend(player, radius=12)
            return json.dumps(res), False

        if name == "drop_all_items":
            dropped = bot.drop_all()
            return json.dumps({"dropped_items": dropped}), False

        if name == "jump":
            times = max(1, min(int(args.get("times", 2)), 5))
            jumped = bot.jump(times)
            return json.dumps({"jumped": jumped}), False

        if name == "stop_actions":
            bot.stop()
            return json.dumps({"stopped": True}), False

        return json.dumps({"error": f"Unknown tool: {name}"}), True
    except (BridgeError, Exception) as exc:  # noqa: BLE001
        return json.dumps({"error": str(exc)}), True


class AIBrain:
    """Unified tool-calling brain supporting Google Gemini API and local Ollama."""

    def __init__(self) -> None:
        self.provider = os.environ.get("AI_PROVIDER", "gemini").strip().lower()
        self.gemini_model = os.environ.get("GEMINI_MODEL", "gemini-4-hydrogen").strip()
        self.ollama_url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
        self.ollama_model = os.environ.get("OLLAMA_MODEL", "llama3.2").strip()
        self._lock = threading.Lock()
        self._prev_interaction_id: str | None = None
        self._ollama_messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        self._gemini_client: Any = None

    def reset(self) -> None:
        with self._lock:
            self._prev_interaction_id = None
            self._ollama_messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    def gemini_tools(self) -> list[dict[str, Any]]:
        return [{"type": "function", **spec} for spec in TOOL_SPECS]

    def ollama_tools(self) -> list[dict[str, Any]]:
        return [{"type": "function", "function": spec} for spec in TOOL_SPECS]

    def handle_request(self, bot: Any, player: str, prompt: str) -> str:
        with self._lock:
            user_text = f"Player '{player}' says: {prompt}"
            if self.provider == "ollama":
                return self._run_ollama(bot, player, user_text)
            return self._run_gemini(bot, player, user_text)

    def _run_gemini(self, bot: Any, player: str, user_text: str) -> str:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            return "GEMINI_API_KEY is not set in .env yet (or set AI_PROVIDER=ollama)."

        from google import genai

        if self._gemini_client is None:
            self._gemini_client = genai.Client(api_key=api_key)

        tools = self.gemini_tools()
        kwargs: dict[str, Any] = {
            "model": self.gemini_model,
            "system_instruction": SYSTEM_PROMPT,
            "input": user_text,
            "tools": tools,
        }
        if self._prev_interaction_id:
            kwargs["previous_interaction_id"] = self._prev_interaction_id

        interaction = self._gemini_client.interactions.create(**kwargs)

        for _ in range(5):
            steps = getattr(interaction, "steps", None) or []
            calls = [s for s in steps if getattr(s, "type", None) == "function_call"]
            if not calls:
                break

            results = []
            for call in calls:
                res_str, is_err = execute_bot_tool(bot, call.name, call.arguments or {}, player)
                results.append({
                    "type": "function_result",
                    "call_id": call.id,
                    "name": call.name,
                    "result": res_str,
                    "is_error": is_err,
                })

            interaction = self._gemini_client.interactions.create(
                model=self.gemini_model,
                system_instruction=SYSTEM_PROMPT,
                input=results,
                tools=tools,
                previous_interaction_id=interaction.id,
            )

        self._prev_interaction_id = getattr(interaction, "id", None)
        return (getattr(interaction, "output_text", None) or "Done!").strip()

    def _run_ollama(self, bot: Any, player: str, user_text: str) -> str:
        import requests

        self._ollama_messages.append({"role": "user", "content": user_text})
        # Keep conversation window concise
        if len(self._ollama_messages) > 25:
            self._ollama_messages = [self._ollama_messages[0], *self._ollama_messages[-20:]]

        tools = self.ollama_tools()
        for _ in range(5):
            resp = requests.post(
                f"{self.ollama_url}/api/chat",
                json={
                    "model": self.ollama_model,
                    "messages": self._ollama_messages,
                    "tools": tools,
                    "stream": False,
                },
                timeout=90,
            )
            resp.raise_for_status()
            msg = resp.json().get("message", {})
            self._ollama_messages.append(msg)

            tool_calls = msg.get("tool_calls") or []
            if not tool_calls:
                return (msg.get("content") or "Done!").strip()

            for tc in tool_calls:
                fn = tc.get("function", {})
                name = fn.get("name", "")
                raw_args = fn.get("arguments") or {}
                if isinstance(raw_args, str):
                    try:
                        raw_args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        raw_args = {}
                res_str, _ = execute_bot_tool(bot, name, raw_args, player)
                self._ollama_messages.append({
                    "role": "tool",
                    "content": res_str,
                })

        return "Done!"


def run_self_test() -> int:
    """Offline self-test verifying tool schemas & bounded execution for Gemini + Ollama."""
    class DummyBot:
        def jump(self, times: int = 1) -> int:
            return times
        def mine(self, block_name: str, count: int = 1) -> int:
            return count
        def stop(self) -> None:
            pass

    brain = AIBrain()
    assert len(brain.gemini_tools()) == len(TOOL_SPECS)
    assert len(brain.ollama_tools()) == len(TOOL_SPECS)
    assert all(t["type"] == "function" for t in brain.gemini_tools())
    assert all(t["type"] == "function" and "function" in t for t in brain.ollama_tools())

    # Verify safety cap on mine_blocks (requesting 999 gets capped to 16)
    res_json, is_err = execute_bot_tool(DummyBot(), "mine_blocks", {"block": "oak_log", "count": 999}, "William")
    assert not is_err
    parsed = json.loads(res_json)
    assert parsed["requested"] == 16 and parsed["mined"] == 16
    print(f"[self-test] OK — {len(TOOL_SPECS)} tools validated for Gemini ({brain.gemini_model}) & Ollama ({brain.ollama_model})")
    return 0


def main() -> None:
    if "--self-test" in sys.argv:
        raise SystemExit(run_self_test())

    bot = Bot("BuddyAI")
    brain = AIBrain()

    @bot.on_spawn
    def on_spawn():
        bot.say(f"Hi! I'm BuddyAI ({brain.provider}). Say '!ai <task>' or mention 'buddy'!")

    @bot.on_command("!reset")
    def reset_cmd(player: str, args: list[str]):
        brain.reset()
        bot.say("Memory cleared! Ready for a fresh start.")

    @bot.on_chat
    def on_chat(player: str, message: str):
        lower = message.lower().strip()
        if lower.startswith("!ai "):
            prompt = message[4:].strip()
        elif "buddy" in lower and not lower.startswith("!"):
            prompt = message.strip()
        else:
            return

        if not prompt:
            return

        print(f"[BuddyAI] Handling request from {player}: {prompt}")
        try:
            reply = brain.handle_request(bot, player, prompt)
            if reply:
                bot.say(reply)
        except Exception as exc:  # noqa: BLE001
            print(f"[BuddyAI] AI error: {exc}")
            bot.say(f"Oops, my AI brain hit a snag: {str(exc)[:100]}")

    bot.run()


if __name__ == "__main__":
    main()
