"""Preview or remove only Unified Bot's /imagine command in the chosen scopes."""
import argparse
import asyncio
import os

import discord
from discord import app_commands

from bot import UNIFIED_APPLICATION_ID, get_token


async def retire(client, tree, guild_id, apply=False):
    if client.application_id != UNIFIED_APPLICATION_ID:
        raise ValueError("This token belongs to a different Discord application.")
    scopes = [("global", None), ("target server", discord.Object(id=guild_id))]
    found = []
    for label, guild in scopes:
        candidates = await tree.fetch_commands(guild=guild)
        for cmd in candidates:
            if cmd.name == "imagine" and cmd.type is discord.AppCommandType.chat_input:
                found.append((label, guild, cmd))
    if not found:
        print("No /imagine slash command found in the two checked scopes.")
        return
    for label, guild, cmd in found:
        if not apply:
            print(f"Would remove /imagine in the {label} scope. No changes made.")
            continue
        await cmd.delete()
        remaining = await tree.fetch_commands(guild=guild)
        if any(other.name == "imagine" and other.type is discord.AppCommandType.chat_input
               for other in remaining):
            raise RuntimeError(f"/imagine is still registered in the {label} scope.")
        print(f"Removed /imagine from the {label} scope.")


async def main(apply):
    guild_id = int(os.environ["MEMBERSHIP_GUILD_ID"])
    if guild_id <= 0:
        raise ValueError("A valid Discord server ID is required.")
    client = discord.Client(intents=discord.Intents.none())
    tree = app_commands.CommandTree(client)
    async with client:
        await client.login(get_token())
        await retire(client, tree, guild_id, apply)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Remove /imagine; default is preview")
    asyncio.run(main(parser.parse_args().apply))
