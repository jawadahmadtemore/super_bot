# Telegram Super Bot — All-in-One (210+ Free Tools)

A professional, **100% non-AI**, free and open-source Telegram utility bot.
Python 3 + aiogram 3 + SQLite. Runs on an **Android phone with Termux** —
no computer or laptop needed. No paid APIs, libraries or subscriptions.
Local processing wherever possible.

> Honest limits: Telegram Bot API files are limited to **20 MB** per
> download/upload. Some tools need internet (IP lookup, WHOIS, speed test,
> website checks) and use only free public services; they will say so when
> they run. Video work on a phone is slow and uses battery — keep videos
> short. OCR needs the `tesseract` package (installed below).

---

## 1. Get a bot token from BotFather (2 minutes)

1. In Telegram, open **@BotFather**.
2. Send `/newbot`, follow the questions (name, then a username ending in `bot`).
3. BotFather gives you a token like `123456:ABC...` — copy it, never share it.
4. To find your own Telegram user ID (needed for admin): open **@userinfobot**
   and send any message; it replies with your ID number.

## 2. Install Termux

Install **Termux** from F-Droid (not the old Play Store version).
Open Termux and run these commands **exactly, one block at a time**:

```bash
pkg update && pkg upgrade -y
```

```bash
pkg install python ffmpeg libjpeg-turbo tesseract clang git -y
```

What each one is for: `python` runs the bot, `ffmpeg` handles video/audio,
`libjpeg-turbo` handles images, `tesseract` is OCR (text from images),
`clang` builds a few Python packages, `git` downloads the project.

## 3. Get the project and install Python packages

```bash
cd ~
git clone <your-repo-url> super_bot
cd super_bot
pip install -r requirements.txt
```

If you received the project as a folder instead of a git link, copy/move
that folder to `~/super_bot` and just run `cd ~/super_bot` instead of
the `git clone` line.

## 4. Configure the bot

```bash
cp .env.example .env
nano .env
```

In the editor, fill in:

```
BOT_TOKEN=123456:ABC...        <- paste your token from @BotFather
ADMIN_ID=123456789             <- your own Telegram user ID
```

Save in nano: `Ctrl+O`, `Enter`, then `Ctrl+X`.
(`Ctrl` in Termux is the `Volume Down` key, or use the on-screen Ctrl key.)

## 5. Start the bot

```bash
cd ~/super_bot
python main.py
```

If it works you will see `Bot started as @YourBotName`. Open Telegram,
send `/start` to your bot, and the main menu appears.

Stop it with `Ctrl+C`.

## 6. Keep it running while Termux is active

Termux stops background work when Android puts it to sleep. Use:

```bash
termux-wake-lock
nohup python main.py > logs/bot.log 2>&1 &
```

To see if it is still running: `ps aux | grep main.py`
To stop the background bot: `pkill -f "python main.py"`

Tips: keep Termux open or in recent apps, disable battery optimisation
for Termux in Android Settings → Apps → Termux → Battery → Unrestricted,
and turn off the wake lock when you are done (`termux-wake-lock` again
toggles it off — actually run `termux-wake-unlock`).

## 7. Restarting the bot

```bash
cd ~/super_bot
pkill -f "python main.py"
python main.py
```

Your data is safe: users, settings, notes, to-dos and reminders live in
`bot.db` (SQLite) and survive restarts.

## 8. Backup and restore

Backup (copies the database with a date in the name):

```bash
cd ~/super_bot
cp bot.db backups/bot-$(date +%Y-%m-%d).db
```

The admin panel also has a **Backup Database** button that does this.

Restore:

```bash
cd ~/super_bot
pkill -f "python main.py"
cp backups/bot-YYYY-MM-DD.db bot.db
python main.py
```

Never restore while the bot is running — stop it first.

## 9. Project layout

```
super_bot/
├── main.py            Entry point (Bot + Dispatcher + middlewares)
├── config.py          Settings from .env, paths, size limits
├── database.py        SQLite: users, stats, notes, todos, reminders,
│                      groups, bans, error logs, settings
├── tools.py           Registry of all 210 tools (id, category, handler)
├── requirements.txt
├── .env.example       Copy to .env and fill in BOT_TOKEN / ADMIN_ID
├── README.md          This file
├── handlers/          Telegram handlers (start, menu, tools, admin,
│                      groups, daily)
├── keyboards/         Reply + inline keyboards
├── services/          Image / video / audio / PDF / file / text work
├── utils/             Logging, helpers, validators, translations
├── locales/           en.json / ps.json / fa.json (Pashto, Dari, English)
├── temp/              Temporary files (auto-cleaned)
├── backups/           Database backups
└── logs/              logs/bot.log
```

## 10. Troubleshooting

| Problem | Fix |
|---|---|
| `ERROR: BOT_TOKEN is missing` | You did not create `.env`, or the token line is empty. Redo step 4. |
| `TelegramUnauthorizedError` / 401 | Token is wrong or has a space. Copy it again from @BotFather. |
| `pip install` fails on a package | Run `pkg install clang libjpeg-turbo -y` then retry `pip install -r requirements.txt`. |
| `ffmpeg: command not found` | `pkg install ffmpeg -y` |
| `tesseract: command not found` | `pkg install tesseract -y` (only needed for OCR) |
| Bot replies slowly / video is slow | Normal on a phone. Send smaller files; video tools are the heaviest. |
| Bot stops when I close Termux | Use `termux-wake-lock` + `nohup` from step 6, and disable battery optimisation for Termux. |
| `database is locked` | Only one bot process may run. `pkill -f "python main.py"` then start once. |
| `File too large` | Telegram limit is 20 MB. Send a smaller file. |
| Something crashes | Check `logs/bot.log` and the admin panel → **View Error Logs**. |

## 11. Testing (quick checklist)

1. `python3 -m py_compile main.py config.py database.py` — no output = OK.
2. `python main.py` — bot starts, no error.
3. Telegram: `/start` → language choice → main menu appears.
4. Try a no-file tool first (e.g. Calculator → BMI, or Text → Word Counter).
5. Try a file tool (e.g. Image → Compress) with a small photo.
6. Admin: open Admin Panel with your admin account; a normal user must see "admins only".

## 12. Security notes

- Never share `.env` or your token. `.env` is not committed to git.
- Uploaded files are never executed, only read as data. Size and type
  are checked, filenames are sanitised, and temp files are auto-cleaned.
- Only the `ADMIN_ID` in `.env` can open the Admin Panel.
