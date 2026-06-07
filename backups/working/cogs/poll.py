import discord
from discord.ext import commands


class Poll(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="poll", help="Create a poll.")
    async def poll(self, ctx, question: str, *options: str):
        if len(options) < 2:
            await ctx.send("You need at least two options.")
            return

        if len(options) > 10:
            await ctx.send("Maximum 10 options.")
            return

        emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]

        description = "\n".join(
            f"{emojis[i]} {option}" for i, option in enumerate(options)
        )

        embed = discord.Embed(
            title=question,
            description=description,
            color=discord.Color.blurple()
        )

        message = await ctx.send(embed=embed)

        for i in range(len(options)):
            await message.add_reaction(emojis[i])

    @commands.command(name="tally", help="Tally poll results.")
    async def tally(self, ctx, message_id: int):
        message = await ctx.channel.fetch_message(message_id)

        if not message.embeds:
            await ctx.send("That message has no poll embed.")
            return

        embed = message.embeds[0]
        results = []

        for line in embed.description.splitlines():
            emoji, option = line.split(" ", 1)
            count = 0

            for reaction in message.reactions:
                if str(reaction.emoji) == emoji:
                    count = max(reaction.count - 1, 0)

            results.append(f"{emoji} {option}: {count}")

        await ctx.send(f"Results for **{embed.title}**:\n" + "\n".join(results))


async def setup(bot):
    await bot.add_cog(Poll(bot))
