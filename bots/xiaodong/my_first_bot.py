"""Xiaodong's personal bot sandbox!

Run this bot:
  .venv/bin/python bots/xiaodong/my_first_bot.py

Try adding new commands, combining mining + building, or teaming up with WilliamBot!
"""

from mcbot import Bot, BridgeError

bot = Bot("XiaodongBot")


@bot.on_spawn
def on_spawn():
    bot.say("XiaodongBot online! Try !status, !follow, !mine oak_log 3, or !stop")


@bot.on_command("!status")
def status_cmd(player: str, args: list[str]):
    st = bot.state()
    bot.say(f"Pos: {st.position} | HP: {st.health}/20 | Food: {st.food}/20 | Task: {st.task}")


@bot.on_command("!follow")
def follow_cmd(player: str, args: list[str]):
    target = args[0] if args else player
    try:
        bot.follow(target)
        bot.say(f"Following {target}!")
    except BridgeError as exc:
        bot.say(f"Could not follow {target}: {exc}")


@bot.on_command("!mine")
def mine_cmd(player: str, args: list[str]):
    block = args[0] if args else "oak_log"
    count = int(args[1]) if len(args) > 1 and args[1].isdigit() else 3
    bot.say(f"Mining {count}x {block}...")
    try:
        got = bot.mine(block, count=count)
        bot.say(f"Collected {got}x {block}!")
    except BridgeError as exc:
        bot.say(f"Mining error: {exc}")


@bot.on_command("!stop")
def stop_cmd(player: str, args: list[str]):
    bot.stop()
    bot.say("Stopped.")


if __name__ == "__main__":
    bot.run()
