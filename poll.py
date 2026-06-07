import discord
from discord.ext import commands


class Poll(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command(name="poll", help="Create a poll.")
    async def poll(self, ctx, question: str, *options: str):
        if len(options) < 2:
            await ctx.send("You need at least two options to make a poll.")
            return

        if len(options) > 10:
            await ctx.send("You cannot make a poll with more than 10 options.")
            return

        number_emojis = ["1️⃣", "2️⃣", "3️⃣", "4️⃣", "5️⃣", "6️⃣", "7️⃣", "8️⃣", "9️⃣", "🔟"]

        description = ""
        for index, option in enumerate(options):
            description += f"{number_emojis[index]} {option}\n"

        embed = discord.Embed(
            title=question,
            description=description,
            color=discord.Color.blurple()
        )

        message = await ctx.send(embed=embed)

        for index in range(len(options)):
            await message.add_reaction(number_emojis[index])

    @commands.command(name="tally", help="Tally the results of a poll.")
    async def tally(self, ctx, message_id: int):
        try:
            poll_message = await ctx.channel.fetch_message(message_id)
        except discord.NotFound:
            await ctx.send("I couldn't find that poll message.")
            return

        if not poll_message.embeds:
            await ctx.send("That message does not contain a poll embed.")
            return

        embed = poll_message.embeds[0]

        results = []

        for line in embed.description.splitlines():
            emoji = line.split(" ", 1)[0]
            option = line.split(" ", 1)[1]

            count = 0
            for reaction in poll_message.reactions:
                if str(reaction.emoji) == emoji:
                    count = max(reaction.count - 1, 0)
                    break

            results.append(f"{emoji} {option}: {count}")

        await ctx.send(
            f"Results for **{embed.title}**:\n" + "\n".join(results)
        )


async def setup(bot):
    await bot.add_cog(Poll(bot))
