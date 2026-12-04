import asyncio
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, AsyncMock

import discord
from discord import app_commands
from membership import CheckIn, Store, configure


class MembershipTest(unittest.TestCase):
    def test_scope_and_persistence(self):
        with tempfile.TemporaryDirectory() as t:
            db = Path(t) / 'activity.db'
            store = Store(db)
            store.start(1, 2, 100, 500)
            self.assertFalse(store.answer(1, 3, 99, 'stay', 110))
            self.assertFalse(store.answer(9, 2, 99, 'stay', 110))
            self.assertTrue(store.answer(1, 2, 99, 'stay', 110))
            reopened = Store(db)
            self.assertEqual(reopened.answers(1), {'99': 'stay'})
            self.assertTrue(reopened.answer(1, 2, 99, 'leave', 499))
            self.assertFalse(reopened.answer(1, 2, 99, 'stay', 500))
            self.assertEqual(reopened.answers(1), {'99': 'leave'})

    def test_registration_is_opt_in_and_guild_only(self):
        with tempfile.TemporaryDirectory() as t:
            client = discord.Client(intents=discord.Intents.default())
            tree = app_commands.CommandTree(client)

            @tree.command()
            async def imagine(interaction: discord.Interaction):
                pass

            with patch.dict(os.environ, {}, clear=True):
                self.assertIsNone(configure(client, tree))
            with patch.dict(os.environ, {'MEMBERSHIP_GUILD_ID': '123',
                                         'MEMBERSHIP_DB_PATH': str(Path(t)/'db')}):
                register = configure(client, tree)
            self.assertEqual([x.name for x in tree.get_commands()], ['imagine'])
            group = tree.get_command('membership', guild=discord.Object(id=123))
            self.assertEqual({x.name for x in group.commands}, {'start', 'review'})
            self.assertTrue(group.default_permissions.manage_guild)

            async def verify():
                with patch.object(tree, 'fetch_commands', AsyncMock(return_value=[])), \
                     patch.object(tree, 'sync', AsyncMock(return_value=[])) as sync:
                    await register()
                    await register()
                    sync.assert_awaited_once_with(guild=discord.Object(id=123))
            asyncio.run(verify())

    def test_button_ids_can_survive_restart(self):
        async def verify():
            with tempfile.TemporaryDirectory() as t:
                view = CheckIn(Store(Path(t)/'db'))
                self.assertTrue(view.is_persistent())
                self.assertEqual(len({item.custom_id for item in view.children}), 2)
        asyncio.run(verify())


if __name__ == '__main__':
    unittest.main()
