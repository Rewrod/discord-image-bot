import asyncio
import io
import unittest
from contextlib import redirect_stdout
from types import SimpleNamespace
from unittest.mock import AsyncMock

from discord import AppCommandType
from bot import UNIFIED_APPLICATION_ID
from retire_imagine import retire


class RetireTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_named_slash_command_is_deleted(self):
        imagine = SimpleNamespace(name="imagine", type=AppCommandType.chat_input, delete=AsyncMock())
        ping = SimpleNamespace(name="ping", type=AppCommandType.chat_input, delete=AsyncMock())
        context = SimpleNamespace(name="imagine", type=AppCommandType.user, delete=AsyncMock())
        client = SimpleNamespace(application_id=UNIFIED_APPLICATION_ID)
        for apply in (False, True):
            sets = [[imagine, ping, context], []]
            if apply:
                sets.append([ping, context])
            tree = SimpleNamespace(fetch_commands=AsyncMock(side_effect=sets))
            with redirect_stdout(io.StringIO()):
                await retire(client, tree, 123, apply)
            self.assertEqual(imagine.delete.await_count, int(apply))
            self.assertEqual(ping.delete.await_count, 0)
            self.assertEqual(context.delete.await_count, 0)

    async def test_wrong_app_id_refused(self):
        with self.assertRaises(ValueError):
            await retire(SimpleNamespace(application_id=2), None, 123, True)


if __name__ == '__main__':
    unittest.main()
