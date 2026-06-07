import discord
from discord.ext import commands


class General(commands.Cog):
    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    async def hello(self, ctx):
        await ctx.send("Hello.")

    @commands.command()
    async def serverinfo(self, ctx):
        guild = ctx.guild
        await ctx.send(
            f"Server name: {guild.name}\n"
            f"Total members: {guild.member_count}"
        )

    @commands.command()
    async def userinfo(self, ctx, member: discord.Member = None):
        member = member or ctx.author
        await ctx.send(
            f"Your tag: {member}\n"
            f"Your id: {member.id}"
        )

    @commands.command()
    async def credits(self, ctx):
        await ctx.send(
            "After much coffee and research, I was programmed by Matthew Hirmiz. "
            "My creator and I share a birthday, as I was put into service effective May 24, 2021."
        )

    @commands.command()
    async def info(self, ctx):
        player = ctx.voice_client

        if not player or not player.current:
            return await ctx.send("There are no songs currently playing.")

        track = player.current

        embed = discord.Embed(
            title="Currently Playing",
            description=f"**{track.title}**"
        )

        if getattr(track, "author", None):
            embed.add_field(name="Artist", value=track.author, inline=True)

        if getattr(track, "uri", None):
            embed.add_field(name="Link", value=track.uri, inline=False)

        await ctx.send(embed=embed)


async def setup(bot):
    await bot.add_cog(General(bot))
