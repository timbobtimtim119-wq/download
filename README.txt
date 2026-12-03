LICENSED KICK TOOL + DISCORD KEY BOT
====================================

TOOL (tool/)
  kick_views.py      main app
  shared_license.py  key check (keep SECRET in sync with bot)
  run.bat / build.bat
  After first valid key → license.key saved next to the .exe

  Key format: 16 chars  (shown as XXXX-XXXX-XXXX-XXXX)
  Offline validation via HMAC checksum — no server needed at runtime.

BOT (bot/)
  license_bot.py     Discord bot
  bot_config.json    put bot token + your Discord user id in owner_ids
  licenses.json      auto-created (user → key map)

  Commands:
    /key or !key     one key per Discord user (DM preferred)
    /mykey           resend your key
    /check <key>     admin validate
    /revoke @user    admin revoke (db only)
    /stats           admin counts

SETUP
  1. Edit shared_license.py SECRET in BOTH tool/ and bot/ (same string)
  2. Bot: put token + owner id in bot_config.json
     pip install -r requirements.txt
     python license_bot.py
  3. Tool: pip install requests
     python kick_views.py   or build.bat for .exe
  4. User runs /key on Discord, pastes key into tool once

NOTE
  Revoke flags are tracked by the bot DB. The tool only checks
  cryptographic format unless you later add online revoke checks.

RUNTIME (exe)
  - PyInstaller onefile embeds requests + deps inside the .exe
  - On first launch a HIDDEN folder is created under %LOCALAPPDATA%
    (name is a short hash, attribute HIDDEN) for:
      · license.key
      · any fallback packages if something is missing
  - Nothing is written next to the .exe except the exe itself
  - Users cannot easily copy license / packages from the tool folder

