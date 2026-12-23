"""02 Follower Bot — Pathfinds over hills and water to follow you!

Try these in Minecraft chat:
  !come             -> Walks over to you once
  !follow           -> Follows you everywhere
  !follow <player>  -> Follows a specific player
  !stop             -> Stops following
"""

from mcbot import Bot, BridgeError

bot = Bot("FollowerBot")


@bot.on_spawn
def on_spawn():
    bot.say("FollowerBot reporting in! Say !follow, !come, or !stop.")


@bot.on_command("!come")
def come(player: str, args: list[str]):
    target = args[0] if args else player
    bot.say(f"On my way to {target}!")
    try:
        pos = bot.come_to(target, distance=2)
        bot.say(f"Made it to {target}! ({pos})")
    except BridgeError as exc:
        bot.say(f"Couldn't reach {target}: {exc}")


@bot.on_command("!follow")
def follow(player: str, args: list[str]):
    target = args[0] if args else player
    try:
        bot.follow(target, distance=3)
        bot.say(f"Now following {target}! Say !stop to make me stay.")
    except BridgeError as exc:
        bot.say(f"Can't follow {target}: {exc}")


@bot.on_command("!stop")
def stop(player: str, args: list[str]):
    bot.stop()
    bot.say("Okay, stopping right here.")


if __name__ == "__main__":
    bot.run()
