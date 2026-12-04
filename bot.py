"""Run Unified Bot's membership check-in without any image-generation service."""
import getpass
import logging
import os

import discord
from discord import app_commands

from membership import configure

UNIFIED_APPLICATION_ID = 1496131229437792287


class UnifiedBot(discord.Client):
    def __init__(self):
        intents = discord.Intents.default()
        intents.members = os.getenv("MEMBERSHIP_LIST_NONRESPONDERS") == "1"
        super().__init__(intents=intents)
        self.tree = app_commands.CommandTree(self)
        self.register_membership = configure(self, self.tree)
        if self.register_membership is None:
            raise ValueError("Set MEMBERSHIP_GUILD_ID to your Discord server ID.")

    async def setup_hook(self):
        if self.application_id != UNIFIED_APPLICATION_ID:
            raise ValueError("This token belongs to a different Discord application.")
        await self.register_membership()

    async def on_ready(self):
        logging.getLogger(__name__).info("Connected as %s", self.user)


def get_token():
    token = os.getenv("DISCORD_TOKEN") or getpass.getpass("Unified Bot token (hidden): ").strip()
    if not token:
        raise ValueError("A Discord bot token is required.")
    return token


if __name__ == "__main__":
    UnifiedBot().run(get_token())
