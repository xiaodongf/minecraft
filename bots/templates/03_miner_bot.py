"""03 Miner / Gatherer Bot — Chops trees, mines blocks, and delivers loot!

Try these in Minecraft chat:
  !mine oak_log 5   -> Finds and harvests 5 oak logs
  !mine stone 8     -> Finds and mines 8 stone blocks
  !inv              -> Reports what's in the bot's backpack
  !deliver          -> Walks to you and drops all collected items
  !drop             -> Drops everything right where the bot stands
  !stop             -> Cancels current mining job
"""

from mcbot import Bot, BridgeError

bot = Bot("MinerBot")


@bot.on_spawn
def on_spawn():
    bot.say("MinerBot ready! Try: !mine oak_log 5, !inv, !deliver, or !stop")


@bot.on_command("!mine")
def mine_cmd(player: str, args: list[str]):
    block = args[0] if args else "oak_log"
    count = int(args[1]) if len(args) > 1 and args[1].isdigit() else 5
    count = max(1, min(count, 32))
    bot.say(f"Searching for {count}x {block}...")
    try:
        mined = bot.mine(block, count=count)
        if mined == 0:
            bot.say(f"I couldn't find any {block} nearby.")
        else:
            bot.say(f"Done! Mined {mined}x {block}. Say !deliver when you want it!")
    except BridgeError as exc:
        bot.say(f"Mining failed: {exc}")


@bot.on_command("!inv")
def inv_cmd(player: str, args: list[str]):
    items = bot.inventory()
    if not items:
        bot.say("My inventory is empty!")
        return
    summary = ", ".join(str(i) for i in items[:8])
    bot.say(f"Inventory: {summary}")


@bot.on_command("!deliver")
def deliver_cmd(player: str, args: list[str]):
    bot.say(f"Bringing my loot to {player}!")
    try:
        bot.come_to(player, distance=2)
        dropped = bot.drop_all()
        bot.say(f"Delivered {dropped} items to {player}!")
    except BridgeError as exc:
        bot.say(f"Delivery failed: {exc}")


@bot.on_command("!drop")
def drop_cmd(player: str, args: list[str]):
    dropped = bot.drop_all()
    bot.say(f"Dropped {dropped} items.")


@bot.on_command("!stop")
def stop_cmd(player: str, args: list[str]):
    bot.stop()
    bot.say("Stopped mining.")


if __name__ == "__main__":
    bot.run()
