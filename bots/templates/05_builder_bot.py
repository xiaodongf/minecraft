"""05 Builder Bot — Constructs simple structures from blocks in its inventory!

Drop some cobblestone, dirt, or oak_planks near BuilderBot, then try:
  !build tower 5              -> Builds a 5-block tall tower in front of the bot
  !build bridge 8             -> Builds an 8-block horizontal bridge forward
  !build wall 6               -> Builds a protective wall
  !build shelter              -> Builds a 5x5 starter shelter with a doorway + roof
  !build tower 6 oak_planks   -> Builds using a specific block name
  !come                       -> Calls BuilderBot to your build site first
  !stop                       -> Cancels building
"""

from mcbot import Bot, BridgeError

bot = Bot("BuilderBot")


@bot.on_spawn
def on_spawn():
    bot.say("BuilderBot ready! Drop me blocks and try: !build tower 5, !build bridge 8, !build shelter")


@bot.on_command("!come")
def come_cmd(player: str, args: list[str]):
    try:
        bot.come_to(player, distance=2)
        bot.say(f"Ready to build here, {player}!")
    except BridgeError as exc:
        bot.say(f"Couldn't reach you: {exc}")


@bot.on_command("!build")
def build_cmd(player: str, args: list[str]):
    shape = args[0].lower() if args else "tower"
    size = int(args[1]) if len(args) > 1 and args[1].isdigit() else 5
    block_name = args[2] if len(args) > 2 else None
    if len(args) == 2 and not args[1].isdigit():
        block_name = args[1]

    bot.say(f"Starting build: {shape} (size {size})...")
    try:
        res = bot.build(shape=shape, size=size, block_name=block_name)
        placed = res.get("placed", 0)
        attempted = res.get("attempted", 0)
        note = res.get("note")
        msg = f"Finished {shape}! Placed {placed}/{attempted} blocks."
        if note:
            msg += f" ({note})"
        bot.say(msg)
    except BridgeError as exc:
        bot.say(f"Build error: {exc}")


@bot.on_command("!stop")
def stop_cmd(player: str, args: list[str]):
    bot.stop()
    bot.say("Stopped building.")


if __name__ == "__main__":
    bot.run()
