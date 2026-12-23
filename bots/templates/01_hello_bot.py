"""01 Hello Bot — A friendly greeter bot to verify your setup.

Try these in Minecraft chat:
  !ping   -> Bot says Pong and jumps
  !pos    -> Bot shares its (x, y, z) coordinates
  !jump 3 -> Bot jumps 3 times
  !help   -> Lists commands
"""

from mcbot import Bot

bot = Bot("HelloBot", viewer=True)


@bot.on_spawn
def on_spawn():
    bot.say("Hello! I am HelloBot. Type !help to see what I can do!")


@bot.on_player_joined
def welcome_player(player: str):
    bot.say(f"Welcome to the world, {player}!")


@bot.on_command("!ping")
def ping(player: str, args: list[str]):
    try:
        bot.look_at_player(player)
    except Exception:
        pass
    bot.say(f"Pong, {player}!")
    bot.jump(1)


@bot.on_command("!pos")
def report_pos(player: str, args: list[str]):
    p = bot.pos()
    bot.say(f"I am at {p} (HP: {bot.health()}/20, Food: {bot.food()}/20)")


@bot.on_command("!jump")
def jump_cmd(player: str, args: list[str]):
    times = int(args[0]) if args and args[0].isdigit() else 2
    times = max(1, min(times, 5))
    bot.say(f"Jumping {times} times!")
    bot.jump(times)


@bot.on_command("!help")
def help_cmd(player: str, args: list[str]):
    bot.say("HelloBot commands: !ping, !pos, !jump [count], !help")


if __name__ == "__main__":
    bot.run()
