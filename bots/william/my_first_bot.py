"""William's personal bot sandbox!

Run this bot:
  Linux/Mac:  .venv/bin/python bots/william/my_first_bot.py
  Windows:    .venv\\Scripts\\python bots\\william\\my_first_bot.py

Try editing the commands below or adding your own!
Remember: if you rename `WilliamBot` to a brand-new bot name, whitelist it on the server PC:
  ./scripts/whitelist.sh add MyNewBotName
"""

from mcbot import Bot

bot = Bot("WilliamBot", viewer=True)


@bot.on_spawn
def on_spawn():
    bot.say("WilliamBot is online! Try !hi, !come, or !dance")


@bot.on_command("!hi")
def say_hi(player: str, args: list[str]):
    bot.say(f"Hey {player}! Ready to build something awesome?")
    bot.jump(2)


@bot.on_command("!come")
def come_here(player: str, args: list[str]):
    bot.say(f"Running over to {player}!")
    bot.come_to(player)


@bot.on_command("!dance")
def dance(player: str, args: list[str]):
    bot.say("Party time!")
    bot.jump(4)


@bot.on_command("!stop")
def stop_cmd(player: str, args: list[str]):
    bot.stop()
    bot.say("Stopped!")


if __name__ == "__main__":
    bot.run()
