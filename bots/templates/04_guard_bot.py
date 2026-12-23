"""04 Guard / Bodyguard Bot — Patrols your base or defends you from hostile mobs!

Give GuardBot a sword (drop one near it!) and try these chat commands:
  !guard [radius]  -> Guards the bot's current spot (default radius 12)
  !defend          -> Follows you and fights nearby zombies, skeletons, spiders, etc.
  !mobs            -> Scans for nearby hostile mobs
  !stop            -> Stands down
"""

from mcbot import Bot, BridgeError

bot = Bot("GuardBot")


@bot.on_spawn
def on_spawn():
    bot.say("GuardBot on duty! Say !guard, !defend, !mobs, or !stop.")


@bot.on_command("!guard")
def guard_cmd(player: str, args: list[str]):
    radius = int(args[0]) if args and args[0].isdigit() else 12
    radius = max(4, min(radius, 24))
    res = bot.guard(radius=radius)
    bot.say(f"Guarding this area (radius {radius} blocks) around {res.get('post')}!")


@bot.on_command("!defend")
def defend_cmd(player: str, args: list[str]):
    target = args[0] if args else player
    try:
        bot.defend(target, radius=12)
        bot.say(f"I've got your back, {target}! Hostile mobs beware.")
    except BridgeError as exc:
        bot.say(f"Cannot defend {target}: {exc}")


@bot.on_command("!mobs")
def mobs_cmd(player: str, args: list[str]):
    mobs = bot.nearby_mobs(radius=24, hostile_only=True)
    if not mobs:
        bot.say("All clear! No hostile mobs within 24 blocks.")
        return
    names = ", ".join(f"{m.name} ({m.distance:.0f}m)" for m in mobs[:6])
    bot.say(f"Hostile mobs spotted: {names}")


@bot.on_command("!stop")
def stop_cmd(player: str, args: list[str]):
    bot.stop()
    bot.say("Standing down.")


if __name__ == "__main__":
    bot.run()
