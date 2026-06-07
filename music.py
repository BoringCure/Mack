import os
import asyncio
import random

import wavelink
from discord.ext import commands


class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.looping = {}
        self.idle_tasks = {}

    @commands.Cog.listener()
    async def on_ready(self):
        if wavelink.Pool.nodes:
            return

        node = wavelink.Node(
            uri=f"http://{os.getenv('LAVALINK_HOST', 'lavalink')}:{os.getenv('LAVALINK_PORT', '2333')}",
            password=os.getenv("LAVALINK_PASSWORD", "youshallnotpass"),
        )

        await wavelink.Pool.connect(nodes=[node], client=self.bot)
        print("Connected to Lavalink")

    def cancel_idle(self, guild_id):
        task = self.idle_tasks.pop(guild_id, None)
        if task and not task.done():
            task.cancel()

    async def idle_disconnect(self, player):
        await asyncio.sleep(300)
        if player and player.connected and not player.playing:
            await player.disconnect()

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if member.bot:
            return

        vc = member.guild.voice_client
        if not vc or not vc.channel:
            return

        humans = [m for m in vc.channel.members if not m.bot]

        if len(humans) == 0:
            self.cancel_idle(member.guild.id)
            await vc.disconnect()

    @commands.Cog.listener()
    async def on_wavelink_track_end(self, payload):
        player = payload.player
        guild_id = player.guild.id

        if self.looping.get(guild_id) and payload.track:
            await player.play(payload.track)
            return

        if not player.queue.is_empty:
            next_track = player.queue.get()
            await player.play(next_track)
            return

        self.cancel_idle(guild_id)
        self.idle_tasks[guild_id] = asyncio.create_task(self.idle_disconnect(player))

    @commands.command()
    async def join(self, ctx):
        if not ctx.author.voice:
            return await ctx.send("Join a voice channel first.")

        if ctx.voice_client:
            await ctx.voice_client.move_to(ctx.author.voice.channel)
            return await ctx.send(f"Moved to **{ctx.author.voice.channel.name}**")

        await ctx.author.voice.channel.connect(cls=wavelink.Player)
        await ctx.send(f"Joined **{ctx.author.voice.channel.name}**")

    @commands.command()
    async def leave(self, ctx):
        if not ctx.voice_client:
            return await ctx.send("I'm not connected.")

        self.cancel_idle(ctx.guild.id)
        await ctx.voice_client.disconnect()
        await ctx.send("Disconnected.")

    @commands.command()
    async def play(self, ctx, *, query: str):
        if not ctx.author.voice:
            return await ctx.send("Join a voice channel first.")

        if not ctx.voice_client:
            await ctx.author.voice.channel.connect(cls=wavelink.Player)

        player: wavelink.Player = ctx.voice_client
        self.cancel_idle(ctx.guild.id)

        if "youtube.com" in query or "youtu.be" in query:
            return await ctx.send("YouTube is disabled for now. Use SoundCloud links/search or Spotify/Apple links if configured.")

        if query.startswith("http://") or query.startswith("https://"):
            tracks = await wavelink.Playable.search(query)
            if not tracks:
                return await ctx.send("No results found.")
            track = tracks[0]
        else:
            tracks = await wavelink.Playable.search(query, source=wavelink.TrackSource.SoundCloud)

            if not tracks:
                return await ctx.send("No results found.")

            results = tracks[:5]
            choices = "\n".join(
                f"{i}. **{t.title}** — {getattr(t, 'author', 'Unknown')}"
                for i, t in enumerate(results, start=1)
            )

            await ctx.send(f"Choose a track by typing 1-{len(results)}:\n{choices}")

            def check(m):
                return (
                    m.author == ctx.author
                    and m.channel == ctx.channel
                    and m.content.isdigit()
                    and 1 <= int(m.content) <= len(results)
                )

            try:
                choice = await self.bot.wait_for("message", timeout=20, check=check)
                track = results[int(choice.content) - 1]
            except asyncio.TimeoutError:
                track = results[0]
                await ctx.send("No selection made, using first result.")

        if player.playing:
            player.queue.put(track)
            return await ctx.send(f"Queued: **{track.title}**")

        await player.play(track)
        await ctx.send(f"Now playing: **{track.title}**")

    @commands.command()
    async def pause(self, ctx):
        player = ctx.voice_client
        if not player:
            return await ctx.send("Nothing is playing.")
        await player.pause(True)
        await ctx.send("Paused.")

    @commands.command()
    async def resume(self, ctx):
        player = ctx.voice_client
        if not player:
            return await ctx.send("Nothing is playing.")
        await player.pause(False)
        await ctx.send("Resumed.")

    @commands.command()
    async def skip(self, ctx):
        player = ctx.voice_client
        if not player:
            return await ctx.send("Nothing is playing.")
        await player.skip(force=True)
        await ctx.send("Skipped.")

    @commands.command()
    async def stop(self, ctx):
        player = ctx.voice_client
        if not player:
            return await ctx.send("Nothing is playing.")
        player.queue.clear()
        await player.stop()
        await ctx.send("Stopped.")

    @commands.command()
    async def clear(self, ctx):
        player = ctx.voice_client
        if not player:
            return await ctx.send("Nothing is playing.")
        player.queue.clear()
        await ctx.send("Queue cleared.")

    @commands.command()
    async def queue(self, ctx):
        player = ctx.voice_client
        if not player or player.queue.is_empty:
            return await ctx.send("Queue is empty.")

        tracks = list(player.queue)[:10]
        msg = "\n".join(f"{i}. **{t.title}**" for i, t in enumerate(tracks, start=1))
        await ctx.send(f"Queue:\n{msg}")

    @commands.command()
    async def shuffle(self, ctx):
        player = ctx.voice_client
        if not player or player.queue.is_empty:
            return await ctx.send("Queue is empty.")

        tracks = list(player.queue)
        random.shuffle(tracks)

        player.queue.clear()
        for track in tracks:
            player.queue.put(track)

        await ctx.send("Queue shuffled.")

    @commands.command()
    async def loop(self, ctx):
        current = self.looping.get(ctx.guild.id, False)
        self.looping[ctx.guild.id] = not current
        await ctx.send(f"Loop {'enabled' if not current else 'disabled'}.")

    @commands.command(aliases=["np"])
    async def nowplaying(self, ctx):
        player = ctx.voice_client
        if not player or not player.current:
            return await ctx.send("Nothing is playing.")

        await ctx.send(f"Now playing: **{player.current.title}**")


async def setup(bot):
    await bot.add_cog(Music(bot))
