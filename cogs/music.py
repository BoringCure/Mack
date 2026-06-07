import os
import json
import math
import random
import asyncio
import traceback
from pathlib import Path

import aiohttp
import discord
import wavelink
from discord.ext import commands


PLAYLIST_DIR = Path("./data/playlists")


def format_ms(ms):
    if not ms:
        return "0:00"
    seconds = int(ms // 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    if hours:
        return f"{hours}:{minutes:02}:{seconds:02}"
    return f"{minutes}:{seconds:02}"


def parse_time(value):
    value = value.strip()
    if value.startswith("+") or value.startswith("-"):
        sign = 1 if value[0] == "+" else -1
        return sign * int(value[1:]) * 1000, True

    parts = [int(p) for p in value.split(":")]
    if len(parts) == 1:
        seconds = parts[0]
    elif len(parts) == 2:
        seconds = parts[0] * 60 + parts[1]
    elif len(parts) == 3:
        seconds = parts[0] * 3600 + parts[1] * 60 + parts[2]
    else:
        raise ValueError

    return seconds * 1000, False


def normalize_tracks(result):
    if result is None:
        return []
    if isinstance(result, list):
        return result
    if isinstance(result, tuple):
        return list(result)
    tracks = getattr(result, "tracks", None)
    if tracks is not None:
        return list(tracks)
    try:
        return list(result)
    except Exception:
        return []


def youtube_thumbnail(track):
    thumb = getattr(track, "artwork", None) or getattr(track, "thumbnail", None)
    if thumb:
        return thumb

    identifier = getattr(track, "identifier", None)
    if identifier:
        return f"https://img.youtube.com/vi/{identifier}/hqdefault.jpg"

    uri = getattr(track, "uri", "") or ""
    if "youtube.com/watch?v=" in uri:
        video_id = uri.split("v=")[1].split("&")[0]
        return f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg"

    if "youtu.be/" in uri:
        video_id = uri.split("youtu.be/")[1].split("?")[0]
        return f"https://img.youtube.com/vi/{video_id}/hqdefault.jpg"

    return None


class Music(commands.Cog):
    def __init__(self, bot):
        self.bot = bot
        self.looping = {}
        self.autoplay = {}
        self.idle_tasks = {}
        self.votes = {}
        self.history_tracks = {}

    async def cog_load(self):
        PLAYLIST_DIR.mkdir(parents=True, exist_ok=True)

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

    async def search_youtube(self, query):
        result = await wavelink.Playable.search(
            query,
            source=wavelink.TrackSource.YouTubeMusic,
        )
        tracks = normalize_tracks(result)

        print(f"[MUSIC] Search query: {query}")
        print(f"[MUSIC] Result count: {len(tracks)}")
        for i, track in enumerate(tracks[:5], start=1):
            print(
                f"[MUSIC] Result {i}: "
                f"title='{getattr(track, 'title', 'UNKNOWN')}' "
                f"author='{getattr(track, 'author', 'UNKNOWN')}' "
                f"identifier='{getattr(track, 'identifier', None)}' "
                f"uri='{getattr(track, 'uri', None)}' "
                f"thumb='{youtube_thumbnail(track)}'"
            )

        return tracks

    async def pick_track(self, ctx, tracks):
        results = list(tracks)[:5]

        embeds = []
        for i, track in enumerate(results, start=1):
            artist = getattr(track, "author", "Unknown")
            uri = getattr(track, "uri", None)
            thumb = youtube_thumbnail(track)

            description = f"**{track.title}**\n{artist}"
            if uri:
                description += f"\n{uri}"

            embed = discord.Embed(
                title=f"Option {i}",
                description=description,
            )

            if thumb:
                embed.set_thumbnail(url=thumb)

            embeds.append(embed)
            print(f"[MUSIC] Picker option {i} thumbnail: {thumb}")

        await ctx.send(
            content=f"Choose a track by typing a number from 1 to {len(results)} within 20 seconds.",
            embeds=embeds,
        )

        def check(message):
            return (
                message.author == ctx.author
                and message.channel == ctx.channel
                and message.content.isdigit()
                and 1 <= int(message.content) <= len(results)
            )

        try:
            msg = await self.bot.wait_for("message", timeout=20, check=check)
            return results[int(msg.content) - 1]
        except asyncio.TimeoutError:
            await ctx.send("No selection received. Using first result.")
            return results[0]

    @commands.Cog.listener()
    async def on_voice_state_update(self, member, before, after):
        if member.bot:
            return

        vc = member.guild.voice_client
        if not vc or not vc.channel:
            return

        humans = [m for m in vc.channel.members if not m.bot]
        if not humans:
            self.cancel_idle(member.guild.id)
            await vc.disconnect()

    @commands.Cog.listener()
    async def on_wavelink_track_end(self, payload):
        player = payload.player
        guild_id = player.guild.id
        self.votes[guild_id] = set()

        if payload.track:
            self.history_tracks.setdefault(guild_id, []).append(payload.track)
            self.history_tracks[guild_id] = self.history_tracks[guild_id][-10:]

        if self.looping.get(guild_id) and payload.track:
            await player.play(payload.track)
            return

        if not player.queue.is_empty:
            await player.play(player.queue.get())
            return

        if self.autoplay.get(guild_id) and payload.track:
            try:
                query = f"{payload.track.title} {getattr(payload.track, 'author', '')}"
                tracks = await self.search_youtube(query)
                if tracks:
                    await player.play(random.choice(tracks[:5]))
                    return
            except Exception as e:
                print(f"[MUSIC] Autoplay failed: {e}")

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
        player = ctx.voice_client
        if not player:
            return await ctx.send("I'm not connected.")
        self.cancel_idle(ctx.guild.id)
        await player.disconnect()
        await ctx.send("Disconnected.")

    @commands.command()
    async def play(self, ctx, *, query: str):
        if not ctx.author.voice:
            return await ctx.send("Join a voice channel first.")

        if not ctx.voice_client:
            await ctx.author.voice.channel.connect(cls=wavelink.Player)

        player = ctx.voice_client
        self.cancel_idle(ctx.guild.id)

        try:
            if query.startswith("http://") or query.startswith("https://"):
                result = await wavelink.Playable.search(query)
                tracks = normalize_tracks(result)
                if not tracks:
                    return await ctx.send("No results found.")
                track = tracks[0]
            else:
                tracks = await self.search_youtube(query)
                if not tracks:
                    return await ctx.send("No results found.")
                track = await self.pick_track(ctx, tracks)

        except Exception as e:
            print("[MUSIC] Lavalink search/load failed:")
            print(repr(e))
            traceback.print_exc()
            return await ctx.send("YouTube failed to load this track. The plugin may need an update.")

        if player.playing:
            player.queue.put(track)
            return await ctx.send(f"Queued: **{track.title}**")

        await player.play(track)
        await ctx.send(f"Now playing: **{track.title}**")



    @commands.command()
    async def playlisturl(self, ctx, *, url: str):
        if not ctx.author.voice:
            return await ctx.send("Join a voice channel first.")

        if not ctx.voice_client:
            await ctx.author.voice.channel.connect(cls=wavelink.Player)

        player = ctx.voice_client
        self.cancel_idle(ctx.guild.id)

        try:
            result = await wavelink.Playable.search(url)

            tracks = normalize_tracks(result)

            print(f"[MUSIC] Playlist URL returned {len(tracks)} tracks")

            if not tracks:
                return await ctx.send("No playlist tracks found.")

            added = 0

            for track in tracks:
                player.queue.put(track)
                added += 1

            if not player.playing and not player.queue.is_empty:
                first = player.queue.get()
                await player.play(first)

                return await ctx.send(
                    f"Loaded playlist with **{added}** tracks. "
                    f"Now playing: **{first.title}**"
                )

            await ctx.send(
                f"Added **{added}** playlist tracks to the queue."
            )

        except Exception as e:
            print(f"[MUSIC] playlisturl failed: {e}")
            return await ctx.send(
                "Could not load that YouTube playlist."
            )


    @commands.command()
    async def playnext(self, ctx, *, query: str):
        if not ctx.author.voice:
            return await ctx.send("Join a voice channel first.")

        if not ctx.voice_client:
            await ctx.author.voice.channel.connect(cls=wavelink.Player)

        player = ctx.voice_client

        try:
            if query.startswith("http://") or query.startswith("https://"):
                tracks = normalize_tracks(await wavelink.Playable.search(query))
                if not tracks:
                    return await ctx.send("No results found.")
                track = tracks[0]
            else:
                tracks = await self.search_youtube(query)
                if not tracks:
                    return await ctx.send("No results found.")
                track = await self.pick_track(ctx, tracks)

            old_queue = list(player.queue)
            player.queue.clear()
            player.queue.put(track)
            for item in old_queue:
                player.queue.put(item)

            if not player.playing:
                await player.play(player.queue.get())
                return await ctx.send(f"Now playing: **{track.title}**")

            await ctx.send(f"Added next: **{track.title}**")

        except Exception as e:
            print(f"[MUSIC] playnext failed: {e}")
            return await ctx.send("Could not add that track next.")

    @commands.command()
    async def removecurrent(self, ctx):
        player = ctx.voice_client
        if not player or not player.current:
            return await ctx.send("Nothing is playing.")

        title = player.current.title
        await player.skip(force=True)
        await ctx.send(f"Removed current track: **{title}**")


    @commands.command()
    async def jump(self, ctx, position: int):
        player = ctx.voice_client

        if not player or player.queue.is_empty:
            return await ctx.send("Queue is empty.")

        tracks = list(player.queue)

        if position < 1 or position > len(tracks):
            return await ctx.send("Invalid queue position.")

        selected = tracks.pop(position - 1)

        player.queue.clear()

        player.queue.put(selected)

        for track in tracks:
            player.queue.put(track)

        await player.skip(force=True)

        await ctx.send(
            f"Jumped to: **{selected.title}**"
        )


    @commands.command()
    async def history(self, ctx):
        tracks = self.history_tracks.get(ctx.guild.id, [])
        if not tracks:
            return await ctx.send("No recently played tracks.")

        msg = "\n".join(
            f"{i}. **{track.title}** — {getattr(track, 'author', 'Unknown')}"
            for i, track in enumerate(reversed(tracks[-10:]), start=1)
        )

        await ctx.send(f"Recently played:\n{msg}")

    @commands.command()
    async def replay(self, ctx):
        player = ctx.voice_client
        tracks = self.history_tracks.get(ctx.guild.id, [])

        if not tracks:
            return await ctx.send("No previous track to replay.")

        if not ctx.author.voice:
            return await ctx.send("Join a voice channel first.")

        if not ctx.voice_client:
            await ctx.author.voice.channel.connect(cls=wavelink.Player)
            player = ctx.voice_client

        track = tracks[-1]

        if player.playing:
            old_queue = list(player.queue)
            player.queue.clear()
            player.queue.put(track)
            for item in old_queue:
                player.queue.put(item)
            await player.skip(force=True)
            return await ctx.send(f"Replaying: **{track.title}**")

        await player.play(track)
        await ctx.send(f"Replaying: **{track.title}**")


    @commands.command()
    async def pause(self, ctx):
        player = ctx.voice_client
        if not player or not player.playing:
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
    async def voteskip(self, ctx):
        player = ctx.voice_client
        if not player or not player.playing:
            return await ctx.send("Nothing is playing.")

        if not ctx.author.voice or ctx.author.voice.channel != player.channel:
            return await ctx.send("You must be in my voice channel to vote skip.")

        humans = [m for m in player.channel.members if not m.bot]
        needed = max(1, math.ceil(len(humans) / 2))

        votes = self.votes.setdefault(ctx.guild.id, set())
        votes.add(ctx.author.id)

        if len(votes) >= needed:
            self.votes[ctx.guild.id] = set()
            await player.skip(force=True)
            return await ctx.send("Vote passed. Skipped.")

        await ctx.send(f"Vote skip: {len(votes)}/{needed}")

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
    async def queue(self, ctx, page: int = 1):
        player = ctx.voice_client
        if not player or player.queue.is_empty:
            return await ctx.send("Queue is empty.")

        tracks = list(player.queue)
        per_page = 10
        pages = max(1, math.ceil(len(tracks) / per_page))
        page = max(1, min(page, pages))

        start = (page - 1) * per_page
        chunk = tracks[start:start + per_page]

        msg = "\n".join(
            f"{start + i}. **{track.title}**"
            for i, track in enumerate(chunk, start=1)
        )

        await ctx.send(f"Queue page {page}/{pages}:\n{msg}")

    @commands.command()
    async def remove(self, ctx, position: int):
        player = ctx.voice_client
        if not player or player.queue.is_empty:
            return await ctx.send("Queue is empty.")

        tracks = list(player.queue)
        if position < 1 or position > len(tracks):
            return await ctx.send("Invalid queue position.")

        removed = tracks.pop(position - 1)
        player.queue.clear()
        for track in tracks:
            player.queue.put(track)

        await ctx.send(f"Removed: **{removed.title}**")

    @commands.command()
    async def move(self, ctx, old: int, new: int):
        player = ctx.voice_client
        if not player or player.queue.is_empty:
            return await ctx.send("Queue is empty.")

        tracks = list(player.queue)
        if old < 1 or old > len(tracks) or new < 1 or new > len(tracks):
            return await ctx.send("Invalid queue position.")

        track = tracks.pop(old - 1)
        tracks.insert(new - 1, track)

        player.queue.clear()
        for item in tracks:
            player.queue.put(item)

        await ctx.send(f"Moved **{track.title}** to position {new}.")

    @commands.command()
    async def swap(self, ctx, first: int, second: int):
        player = ctx.voice_client
        if not player or player.queue.is_empty:
            return await ctx.send("Queue is empty.")

        tracks = list(player.queue)
        if first < 1 or first > len(tracks) or second < 1 or second > len(tracks):
            return await ctx.send("Invalid queue position.")

        tracks[first - 1], tracks[second - 1] = tracks[second - 1], tracks[first - 1]
        player.queue.clear()
        for track in tracks:
            player.queue.put(track)

        await ctx.send(f"Swapped positions {first} and {second}.")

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

    @commands.command()
    async def autoplay(self, ctx):
        current = self.autoplay.get(ctx.guild.id, False)
        self.autoplay[ctx.guild.id] = not current
        await ctx.send(f"Autoplay {'enabled' if not current else 'disabled'}.")

    @commands.command()
    async def volume(self, ctx, level: int):
        player = ctx.voice_client
        if not player:
            return await ctx.send("Nothing is playing.")
        level = max(0, min(level, 200))
        await player.set_volume(level)
        await ctx.send(f"Volume set to {level}%.")

    @commands.command()
    async def seek(self, ctx, *, time_value: str):
        player = ctx.voice_client
        if not player or not player.current:
            return await ctx.send("Nothing is playing.")

        try:
            ms, relative = parse_time(time_value)
            target = player.position + ms if relative else ms
            target = max(0, target)
            await player.seek(target)
            await ctx.send(f"Seeked to {format_ms(target)}.")
        except Exception:
            await ctx.send("Use `!seek 1:30`, `!seek +15`, or `!seek -10`.")

    @commands.command(aliases=["np"])
    async def nowplaying(self, ctx):
        player = ctx.voice_client
        if not player or not player.current:
            return await ctx.send("Nothing is playing.")

        current = player.current
        pos = format_ms(player.position)
        length = format_ms(getattr(current, "length", 0))

        embed = discord.Embed(
            title="Now Playing",
            description=f"**{current.title}**",
        )

        if getattr(current, "author", None):
            embed.add_field(name="Artist", value=current.author, inline=True)

        embed.add_field(name="Progress", value=f"{pos} / {length}", inline=True)
        embed.add_field(
            name="Modes",
            value=(
                f"Loop: {'On' if self.looping.get(ctx.guild.id) else 'Off'}\n"
                f"Autoplay: {'On' if self.autoplay.get(ctx.guild.id) else 'Off'}"
            ),
            inline=False,
        )

        url = getattr(current, "uri", None)
        if url:
            embed.add_field(name="Link", value=url, inline=False)

        thumb = youtube_thumbnail(current)
        if thumb:
            embed.set_thumbnail(url=thumb)

        await ctx.send(embed=embed)

    @commands.command()
    async def saveplaylist(self, ctx, name: str):
        player = ctx.voice_client
        if not player:
            return await ctx.send("Nothing to save.")

        tracks = []
        if player.current:
            tracks.append(player.current)
        if not player.queue.is_empty:
            tracks.extend(list(player.queue))

        if not tracks:
            return await ctx.send("Nothing to save.")

        data = [
            {
                "title": track.title,
                "author": getattr(track, "author", ""),
                "uri": getattr(track, "uri", ""),
            }
            for track in tracks
        ]

        path = PLAYLIST_DIR / f"{ctx.guild.id}_{name}.json"
        path.write_text(json.dumps(data, indent=2))
        await ctx.send(f"Saved playlist **{name}** with {len(data)} tracks.")

    @commands.command()
    async def loadplaylist(self, ctx, name: str):
        path = PLAYLIST_DIR / f"{ctx.guild.id}_{name}.json"
        if not path.exists():
            return await ctx.send("Playlist not found.")

        if not ctx.author.voice:
            return await ctx.send("Join a voice channel first.")

        if not ctx.voice_client:
            await ctx.author.voice.channel.connect(cls=wavelink.Player)

        player = ctx.voice_client
        data = json.loads(path.read_text())

        loaded = 0
        for item in data:
            query = item.get("uri") or f"{item.get('title', '')} {item.get('author', '')}"
            try:
                result = await wavelink.Playable.search(query)
                tracks = normalize_tracks(result)
                if tracks:
                    player.queue.put(tracks[0])
                    loaded += 1
            except Exception as e:
                print(f"[MUSIC] Could not load playlist track: {e}")

        if not player.playing and not player.queue.is_empty:
            await player.play(player.queue.get())

        await ctx.send(f"Loaded {loaded} tracks from **{name}**.")

    @commands.command()
    async def playlists(self, ctx):
        files = sorted(PLAYLIST_DIR.glob(f"{ctx.guild.id}_*.json"))
        if not files:
            return await ctx.send("No saved playlists.")

        names = [file.stem.replace(f"{ctx.guild.id}_", "", 1) for file in files]
        await ctx.send("Saved playlists:\n" + "\n".join(f"- {name}" for name in names))

    @commands.command()
    async def deleteplaylist(self, ctx, name: str):
        path = PLAYLIST_DIR / f"{ctx.guild.id}_{name}.json"
        if not path.exists():
            return await ctx.send("Playlist not found.")
        path.unlink()
        await ctx.send(f"Deleted playlist **{name}**.")

    @commands.command()
    async def lyrics(self, ctx, *, query: str = None):
        player = ctx.voice_client

        if not query:
            if not player or not player.current:
                return await ctx.send("Give me a song name or play something first.")
            query = player.current.title

        url = "https://lrclib.net/api/search"

        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params={"q": query}, timeout=10) as resp:
                    if resp.status != 200:
                        return await ctx.send("Lyrics lookup failed.")
                    data = await resp.json()

            if not data:
                return await ctx.send("No lyrics found.")

            lyrics = data[0].get("plainLyrics") or data[0].get("syncedLyrics")
            if not lyrics:
                return await ctx.send("No lyrics found.")

            await ctx.send(lyrics[:1900])

        except Exception as e:
            print(f"[MUSIC] Lyrics failed: {e}")
            await ctx.send("Lyrics lookup failed.")


async def setup(bot):
    await bot.add_cog(Music(bot))
