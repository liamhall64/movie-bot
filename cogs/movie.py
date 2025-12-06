"""Movie-list Cog (replaces previous weather cog).

Provides simple slash commands to add/remove movies and list movies by genres
and named lists. Data is persisted to `other/movies.json` in the repository root.
"""

from discord.ext import commands
import discord
from discord import app_commands
import json
import os
import asyncio
from typing import Optional, List


class MovieBot(commands.Cog):
    """Cog to manage movie lists grouped by genres and named lists.

    Commands:
      /movies-add title genres [list_name]
      /movies-remove title [genres] [list_name]
      /movie-list [list_name]
      /movie-archive title [genres] [list_name]
    """

    def __init__(self, bot):
        self.bot = bot
        # movies.json is stored under the repo's other/ folder
        repo_root = os.path.dirname(os.path.dirname(__file__))
        self.file_path = os.path.join(repo_root, "other", "movies.json")
        self.lock = asyncio.Lock()

        # Ensure data file exists
        os.makedirs(os.path.dirname(self.file_path), exist_ok=True)
        if not os.path.exists(self.file_path):
            with open(self.file_path, "w", encoding="utf-8") as fh:
                json.dump({"lists": {}}, fh)

    async def _load(self) -> dict:
        async with self.lock:
            with open(self.file_path, "r", encoding="utf-8") as fh:
                return json.load(fh)

    async def _save(self, data: dict):
        async with self.lock:
            with open(self.file_path, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2, ensure_ascii=False)

    def _normalize_genres(self, genres_raw: str) -> List[str]:
        return [g.strip().title() for g in genres_raw.split(",") if g.strip()]

    @app_commands.command(name="movies-add", description="Add a movie to a list with comma-separated genres.")
    @app_commands.describe(title="Movie title", genres="Comma-separated genres (e.g. Action, Comedy)", list_name="Optional list name (default: main)")
    async def movies_add(self, interaction: discord.Interaction, title: str, genres: str, list_name: Optional[str] = "main"):
        title = title.strip()
        if not title:
            await interaction.response.send_message("Title cannot be empty.", ephemeral=True)
            return

        genre_list = self._normalize_genres(genres)
        if not genre_list:
            await interaction.response.send_message("Please provide at least one genre.", ephemeral=True)
            return

        data = await self._load()
        lists = data.setdefault("lists", {})
        target = lists.setdefault(list_name, {})

        added = []
        for g in genre_list:
            bucket = target.setdefault(g, [])
            if title not in bucket:
                bucket.append(title)
                added.append(g)

        await self._save(data)

        if added:
            await interaction.response.send_message(f"Added **{title}** to genres: {', '.join(added)} in list **{list_name}**.", ephemeral=True)
        else:
            await interaction.response.send_message(f"**{title}** was already present in the specified genres in list **{list_name}**.", ephemeral=True)

    @app_commands.command(name="movies-remove", description="Remove a movie from genres or from a whole list.")
    @app_commands.describe(title="Movie title", genres="Comma-separated genres to remove from (optional)", list_name="Optional list name (default: main)")
    async def movies_remove(self, interaction: discord.Interaction, title: str, genres: Optional[str] = None, list_name: Optional[str] = "main"):
        title = title.strip()
        data = await self._load()
        lists = data.get("lists", {})
        target = lists.get(list_name)
        if not target:
            await interaction.response.send_message(f"List **{list_name}** not found.", ephemeral=True)
            return

        removed = []
        if genres:
            genre_list = self._normalize_genres(genres)
            for g in genre_list:
                bucket = target.get(g, [])
                if title in bucket:
                    bucket.remove(title)
                    removed.append(g)
                    if not bucket:
                        # remove empty genre
                        target.pop(g, None)
        else:
            # remove movie from all genres in this list
            for g in list(target.keys()):
                bucket = target.get(g, [])
                if title in bucket:
                    bucket.remove(title)
                    removed.append(g)
                    if not bucket:
                        target.pop(g, None)

        await self._save(data)

        if removed:
            await interaction.response.send_message(f"Removed **{title}** from genres: {', '.join(removed)} in list **{list_name}**.", ephemeral=True)
        else:
            await interaction.response.send_message(f"**{title}** was not found in the given scope.", ephemeral=True)

    @app_commands.command(name="movie-list", description="Show all genres and movies in a list.")
    @app_commands.describe(list_name="Optional list name (default: main)")
    async def movie_list(self, interaction: discord.Interaction, list_name: Optional[str] = "main"):
        data = await self._load()
        lists = data.get("lists", {})
        target = lists.get(list_name)
        if not target:
            await interaction.response.send_message(f"List **{list_name}** is empty or does not exist.", ephemeral=True)
            return

        embed = discord.Embed(title=f"Movie Lists — {list_name}", color=discord.Color.blue())
        for genre, movies in sorted(target.items()):
            if movies:
                embed.add_field(name=genre, value="\n".join(f"• {m}" for m in movies), inline=False)

        await interaction.response.send_message(embed=embed)

    @app_commands.command(name="movie-archive", description="Archive a movie from a list.")
    @app_commands.describe(title="Movie title", genres="Comma-separated genres to archive from (optional)", list_name="Optional list name (default: main)")
    async def movie_archive(self, interaction: discord.Interaction, title: str, genres: Optional[str] = None, list_name: Optional[str] = "main"):
        title = title.strip()
        data = await self._load()
        lists = data.get("lists", {})
        target = lists.get(list_name)
        if not target:
            await interaction.response.send_message(f"List **{list_name}** not found.", ephemeral=True)
            return

        # Initialize archive section if it doesn't exist
        archive = data.setdefault("archive", {})
        archive_list = archive.setdefault(list_name, {})

        archived = []
        if genres:
            genre_list = self._normalize_genres(genres)
            for g in genre_list:
                bucket = target.get(g, [])
                if title in bucket:
                    bucket.remove(title)
                    archived.append(g)
                    # Move to archive
                    archive_bucket = archive_list.setdefault(g, [])
                    if title not in archive_bucket:
                        archive_bucket.append(title)
                    if not bucket:
                        # remove empty genre from active list
                        target.pop(g, None)
        else:
            # archive movie from all genres in this list
            for g in list(target.keys()):
                bucket = target.get(g, [])
                if title in bucket:
                    bucket.remove(title)
                    archived.append(g)
                    # Move to archive
                    archive_bucket = archive_list.setdefault(g, [])
                    if title not in archive_bucket:
                        archive_bucket.append(title)
                    if not bucket:
                        target.pop(g, None)

        await self._save(data)

        if archived:
            await interaction.response.send_message(f"Archived **{title}** from genres: {', '.join(archived)} in list **{list_name}**.", ephemeral=True)
        else:
            await interaction.response.send_message(f"**{title}** was not found in the given scope.", ephemeral=True)

async def setup(bot):
    await bot.add_cog(MovieBot(bot))
