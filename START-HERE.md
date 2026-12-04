# Unified Bot: membership only

Reuse the existing Discord application (1496131229437792287). No reinstall is
needed in a server the bot already belongs to. The code does not use Replicate,
generate images, send mass DMs or automatically remove anyone.

## 1. Pick the machine for the bot

Use a Windows PC that's normally on, or an always-on Python worker with a
persistent disk. If using a remote host, keep the token in that host's secret
settings. Keep the SQLite file on persistent storage so responses survive
restarts. Don't use two workers for this feature. This does not require AMP or
Tailscale; Discord traffic is outbound from the worker.

## 2. Get the target server ID and prepare the files

Enable Developer Mode in Discord. Copy the target server's ID from its server
menu; for the first run use a private test server that Unified Bot belongs to.
This ID is different from the application ID. Extract the ZIP. On Windows,
open PowerShell in the extracted folder and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:MEMBERSHIP_GUILD_ID = 'PASTE_THE_TEST_SERVER_ID'
$env:MEMBERSHIP_DB_PATH = Join-Path $PWD 'unified-membership.sqlite3'
.\.venv\Scripts\python.exe bot.py
```

On a managed worker, use Python 3.12, install requirements.txt, run
`python bot.py`, and set the same variables with the database path on the
persistent disk. Use an existing bot token only if you can stop the old worker
and have the token securely stored. If you cannot access the old worker or
token, wait until your new worker is ready, then use Developer Portal →
Unified Bot → Bot → Reset Token. This invalidates the old token and disconnects
the old worker, affecting any other code that uses that same token. Paste the
replacement directly at the local hidden prompt or into the managed host secret
named DISCORD_TOKEN. Do not send the token in chat or commit it to Git.
Do not set or replace Interactions Endpoint URL.

## 3. Test the membership commands before retiring /imagine

Run /membership start in a private test channel as a member with Manage Server.
Try the buttons, confirm one removal request and verify that no one is kicked.
Check /membership review and restart the worker to verify records persist.
The bot needs View Channel and Send Messages for the check-in, not Administrator
or Kick Members. If the startup logs say existing scoped commands prevented
registration, use a clean test-server scope rather than clearing commands.

Nonresponders are an optional report, not proof of inactivity. For that report
only: turn on Server Members Intent in the Developer Portal, then set
MEMBERSHIP_LIST_NONRESPONDERS=1 on the worker and restart. Nonresponders appear
only after the deadline. This version does not yet track messages, reactions
or voice participation. Handle confirmed removal requests and any
inactivity decisions manually. The review is private to the staff member
running it.

## 4. Retire the old Discord command

After the old worker is stopped or its token is invalidated, set
MEMBERSHIP_GUILD_ID to the live Unified Gaming server ID for the retirement
utility. From a separate terminal with the same environment (or the local
hidden prompt for the new token), preview `python retire_imagine.py`, then
run `python retire_imagine.py --apply` to remove only the /imagine slash
command from the app's global scope and the specified server scope. No cleanup
is needed if the utility reports it absent. This doesn't disable your separate
Replicate account, cancel its billing, or change the old repo.

Start the bot worker with the live server ID when satisfied with the test.
This project never bulk-overwrites global commands. The existing bot app may
keep the test-guild command after moving hosts or changing server ID; it has
no active handler outside the configured guild. Do not use a bulk clear.
