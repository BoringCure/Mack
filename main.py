import os
import json
import requests
import discord
from discord.ext import commands, tasks
from random import choice

status = ["Back from the dead"]

intents = discord.Intents.default()
intents.message_content = True
intents.voice_states = True

bot = commands.Bot(command_prefix="!", intents=intents)


@tasks.loop(seconds=60)
async def change_status():
    await bot.change_presence(activity=discord.Game(choice(status)))


@bot.command(name="ping", help="How is our connection?")
async def ping(ctx):
    await ctx.send(f"**Pong** : {round(bot.latency * 1000)}ms")


async def join(ctx, voice):
    channel = ctx.author.voice.channel

    if voice and voice.is_connected():
        await voice.move_to(channel)
    else:
        voice = await channel.connect()

    return voice


@bot.event
async def on_ready():
    if not change_status.is_running():
        change_status.start()

    print(f"{bot.user} is online.")


async def setup_hook():
    await bot.load_extension("cogs.music")
    await bot.load_extension("cogs.poll")
    await bot.load_extension("cogs.random")
    await bot.load_extension("cogs.general")

bot.setup_hook = setup_hook


r = requests.head(url="https://discord.com/api/v1")
try:
    print(f"Rate limit {int(r.headers['Retry-After']) / 60} minutes left")
except Exception:
    print("No rate limit")


token = os.environ.get("TOKEN")
if not token:
    raise RuntimeError("TOKEN environment variable is missing")

bot.run(token)
