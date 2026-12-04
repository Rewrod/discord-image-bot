"""Opt-in, guild-scoped Unified Bot membership check-in. No kicking or DMs."""
import csv
import io
import logging
import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

import discord
from discord import app_commands

log = logging.getLogger(__name__)


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS campaigns(
                    message TEXT PRIMARY KEY, guild TEXT NOT NULL,
                    opened INTEGER NOT NULL, closes INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS answers(
                    message TEXT NOT NULL, member TEXT NOT NULL,
                    choice TEXT NOT NULL CHECK(choice IN ('stay','leave')),
                    updated INTEGER NOT NULL, PRIMARY KEY(message,member)
                );
            """)

    @contextmanager
    def db(self):
        connection = sqlite3.connect(self.path)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def start(self, message, guild, opened, closes):
        with self.db() as db:
            db.execute("INSERT INTO campaigns VALUES (?,?,?,?)",
                       (str(message), str(guild), opened, closes))

    def discard(self, message):
        with self.db() as db:
            db.execute("DELETE FROM answers WHERE message=?", (str(message),))
            db.execute("DELETE FROM campaigns WHERE message=?", (str(message),))

    def active(self, message, guild, now):
        with self.db() as db:
            return bool(db.execute(
                "SELECT 1 FROM campaigns WHERE message=? AND guild=? AND closes>?",
                (str(message), str(guild), now)).fetchone())

    def latest(self, guild):
        with self.db() as db:
            return db.execute(
                "SELECT message,opened,closes FROM campaigns WHERE guild=? "
                "ORDER BY opened DESC,rowid DESC LIMIT 1", (str(guild),)).fetchone()

    def answer(self, message, guild, member, choice, now):
        with self.db() as db:
            cur = db.execute("""
                INSERT INTO answers SELECT message,?,?,? FROM campaigns
                WHERE message=? AND guild=? AND closes>?
                ON CONFLICT(message,member) DO UPDATE
                SET choice=excluded.choice,updated=excluded.updated
            """, (str(member), choice, now, str(message), str(guild), now))
            return cur.rowcount == 1

    def answers(self, message):
        with self.db() as db:
            return dict(db.execute("SELECT member,choice FROM answers WHERE message=?",
                                   (str(message),)))


class ConfirmLeave(discord.ui.View):
    def __init__(self, store, message, member):
        super().__init__(timeout=120)
        self.store, self.message, self.member = store, message, member

    async def interaction_check(self, interaction):
        return interaction.user.id == self.member

    @discord.ui.button(label="Confirm removal request", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        saved = self.store.answer(self.message, interaction.guild_id, self.member,
                                  "leave", int(time.time()))
        await interaction.response.edit_message(
            content=("Request recorded privately for the mod team. You can change your "
                     "choice before the deadline." if saved else "This check-in is closed."),
            view=None)
        self.stop()


class CheckIn(discord.ui.View):
    def __init__(self, store):
        super().__init__(timeout=None)
        self.store = store

    @discord.ui.button(label="Keep me in", style=discord.ButtonStyle.success,
                       custom_id="unified:membership:stay:v1")
    async def stay(self, interaction, button):
        saved = self.store.answer(interaction.message.id, interaction.guild_id,
                                  interaction.user.id, "stay", int(time.time()))
        await interaction.response.send_message(
            "You’re checked in. Your choice is private to the mod team."
            if saved else "This check-in is closed.", ephemeral=True)

    @discord.ui.button(label="Remove me", style=discord.ButtonStyle.secondary,
                       custom_id="unified:membership:leave:v1")
    async def leave(self, interaction, button):
        message = interaction.message.id
        if not self.store.active(message, interaction.guild_id, int(time.time())):
            return await interaction.response.send_message("This check-in is closed.",
                                                           ephemeral=True)
        await interaction.response.send_message(
            "Ask the Unified Gaming mod team to remove you? Nothing happens unless you confirm.",
            view=ConfirmLeave(self.store, message, interaction.user.id), ephemeral=True)


def configure(client, tree):
    """Return a reconnect-safe registrar, or None if not configured."""
    target = os.getenv("MEMBERSHIP_GUILD_ID")
    if not target:
        return None
    if not target.isascii() or not target.isdecimal() or int(target) <= 0:
        raise ValueError("MEMBERSHIP_GUILD_ID must be the Discord server ID")
    guild = discord.Object(id=int(target))
    store = Store(os.environ["MEMBERSHIP_DB_PATH"])
    view = None
    group = app_commands.Group(name="membership", description="Unified Gaming membership check-in",
                               default_permissions=discord.Permissions(manage_guild=True))
    running = False
    synced = False

    async def staff(interaction):
        if interaction.guild_id != guild.id or not interaction.permissions.manage_guild:
            await interaction.response.send_message("Manage Server permission is required.",
                                                    ephemeral=True)
            return False
        return True

    @group.command(description="Post the membership check-in in this channel")
    @app_commands.describe(days="Days members have to respond (default: 14)")
    async def start(interaction: discord.Interaction, days: app_commands.Range[int, 1, 30] = 14):
        nonlocal running
        if not await staff(interaction):
            return
        if not isinstance(interaction.channel, discord.TextChannel):
            return await interaction.response.send_message(
                "Use this in the designated text channel.", ephemeral=True)
        opened = int(time.time())
        previous = store.latest(guild.id)
        if running or (previous is not None and previous[2] > opened):
            return await interaction.response.send_message(
                "There’s already a check-in running.", ephemeral=True)
        running = True
        try:
            await interaction.response.defer(ephemeral=True, thinking=True)
            closes = opened + days * 86400
            post = await interaction.channel.send(
                "**Unified Gaming membership check-in**\n\n"
                f"Want to stay in Unified Gaming? Choose below by <t:{closes}:F>. "
                "Your choice is private to the mod team. Missing this post does not "
                "automatically remove you. If the buttons don’t work, contact a mod.\n\n"
                "**Unified Gaming Team**", allowed_mentions=discord.AllowedMentions.none())
            # Make the campaign durable before exposing the buttons.
            store.start(post.id, guild.id, opened, closes)
            try:
                await post.edit(view=view)
            except discord.HTTPException:
                store.discard(post.id)
                raise
            await interaction.followup.send(f"Check-in posted: {post.jump_url}", ephemeral=True)
        except (discord.HTTPException, sqlite3.Error):
            log.exception("Unable to post membership check-in")
            await interaction.followup.send(
                "The check-in couldn’t be set up completely. Check the channel and bot logs.",
                ephemeral=True)
        finally:
            running = False

    @group.command(description="Download private check-in results for moderators")
    async def review(interaction: discord.Interaction):
        if not await staff(interaction):
            return
        record = store.latest(guild.id)
        if record is None:
            return await interaction.response.send_message("No check-in has been posted yet.",
                                                           ephemeral=True)
        await interaction.response.defer(ephemeral=True, thinking=True)
        message, opened, closes = record
        rows = store.answers(message)
        include_unanswered = client.intents.members and int(time.time()) >= closes
        if include_unanswered:
            try:
                extras = {}
                async for member in interaction.guild.fetch_members(limit=None):
                    if (not member.bot and not member.guild_permissions.manage_guild
                            and not member.guild_permissions.kick_members
                            and member.joined_at is not None
                            and member.joined_at.timestamp() <= opened - 30 * 86400):
                        extras[str(member.id)] = "no_response_activity_unverified"
                extras.update(rows)
                rows = extras
            except (discord.DiscordException, TimeoutError):
                log.exception("Unable to fetch the membership roster")
                include_unanswered = False
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["discord_member_id", "response"])
        writer.writerows(sorted(rows.items()))
        output = discord.File(io.BytesIO(buffer.getvalue().encode("utf-8")),
                              filename="unified-membership-review.csv")
        summary = ("Includes eligible nonresponders. No response is not evidence of inactivity."
                   if include_unanswered else "Includes responses only. The deadline must pass "
                   "and roster access must be enabled to list nonresponders.")
        await interaction.followup.send(summary, file=output, ephemeral=True)

    tree.add_command(group, guild=guild)

    async def register():
        nonlocal synced, view
        if view is None:
            view = CheckIn(store)
            client.add_view(view)
        if synced:
            return
        # The discord.py sync operation replaces a scope. Never sync over a
        # different guild command or an unknown existing membership definition.
        current = await tree.fetch_commands(guild=guild)
        managed = (
            len(current) == 1 and current[0].name == group.name
            and current[0].type == discord.AppCommandType.chat_input
            and current[0].description == group.description
            and {o.name for o in current[0].options} == {"start", "review"}
        )
        if current and not managed:
            log.error("Membership setup skipped: test guild has existing scoped commands.")
            return
        await tree.sync(guild=guild)
        synced = True

    return register
