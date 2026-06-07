import json
import requests
from random import choice
from discord.ext import commands


class Random(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="dadjoke", help="Get a random dad joke.")
    async def dadjoke(self, ctx):
        response = requests.get(
            "https://icanhazdadjoke.com/",
            headers={"Accept": "application/json"},
            timeout=10
        )
        data = response.json()
        await ctx.send(data.get("joke", "No joke found."))

    @commands.command(name="choice", help="Choose one option.")
    async def choose(self, ctx, *options):
        if len(options) < 2:
            await ctx.send("Give me at least two choices.")
            return

        await ctx.send(choice(options))


async def setup(bot):
    await bot.add_cog(Random(bot))
