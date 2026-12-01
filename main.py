"""Entry point: aiogram 3 Bot + Dispatcher, SQLite, middlewares.

Run:  python main.py   (from the super_bot/ directory, after .env is set)
"""
import asyncio
import importlib
import logging
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from aiogram import BaseMiddleware, Bot, Dispatcher, types
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import ADMIN_ID, BOT_TOKEN
from database import get_language, init_db, is_banned, log_error, upsert_user
from utils.helpers import allow
from utils.i18n import get_text
from utils.logger import setup_logging

logger = setup_logging()

# Handler modules (owned by other parts of the build). Each must expose
# a ``router`` object. Missing modules are logged and skipped so the bot
# can still start while the project is being assembled.
ROUTER_MODULES = [
    "handlers.start",
    "handlers.tools_handler",
    "handlers.admin",
    "handlers.ads",
    "handlers.groups",
    "handlers.daily",
    "handlers.games",
    "handlers.security",
    # handlers.menu LAST on purpose: it has a catch-all F.text handler
    # for the ReplyKeyboard category buttons. If it ran first it would
    # swallow every plain-text message, so FSM wizards (ad wizard,
    # admin tools, group/daily tools, tool inputs) would never reply.
    # State-filtered handlers above match first when a wizard is active;
    # menu only sees the message when no wizard claimed it.
    "handlers.menu",
]


class UserMiddleware(BaseMiddleware):
    """Register the user, enforce bans and rate limits, attach language."""

    async def __call__(self, handler, event, data):
        user = getattr(event, "from_user", None)
        if user is None:
            return await handler(event, data)

        # Register / update the user (in a thread: database is sync).
        await asyncio.to_thread(upsert_user, user.id, user.username, user.full_name)

        if await asyncio.to_thread(is_banned, user.id):
            text = get_text(await asyncio.to_thread(get_language, user.id), "banned")
            try:
                if isinstance(event, types.CallbackQuery):
                    await event.answer(text, show_alert=True)
                else:
                    await event.answer(text)
            except Exception:
                pass
            return None

        if not allow(user.id):
            text = "⏳ Too many requests. Please wait a minute and try again."
            try:
                if isinstance(event, types.CallbackQuery):
                    await event.answer(text, show_alert=True)
                else:
                    await event.answer(text)
            except Exception:
                pass
            return None

        data["lang"] = await asyncio.to_thread(get_language, user.id)
        data["is_admin"] = (user.id == ADMIN_ID)
        return await handler(event, data)


async def on_startup(bot: Bot) -> None:
    await asyncio.to_thread(init_db)
    me = await bot.get_me()
    logger.info("Bot started as @%s (id=%s). Admin id=%s", me.username, me.id, ADMIN_ID)
    await bot.set_my_commands([
        types.BotCommand(command="start", description="Start / main menu"),
        types.BotCommand(command="menu", description="Show the main menu"),
        types.BotCommand(command="language", description="Change language"),
        types.BotCommand(command="help", description="Help"),
    ])


async def on_shutdown(bot: Bot) -> None:
    logger.info("Bot shutting down...")
    await bot.session.close()


def start_health_server() -> None:
    """Tiny HTTP server so Render's port scan succeeds.

    Render Web Services must bind at least one port, otherwise the
    deploy times out after ~15 minutes even though the bot itself
    is running fine. This server only answers "OK" on / and uses
    only the Python standard library. It runs in a daemon thread
    and does not affect polling. On Termux (no PORT set) it binds
    port 10000 locally and is harmless.
    """
    port = int(os.environ.get("PORT", "10000"))

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"OK - super_bot is running")

        def log_message(self, *args):
            pass

    def _serve():
        try:
            server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
            logger.info("Health server listening on port %s", port)
            server.serve_forever()
        except Exception as exc:
            logger.warning("Health server could not start on port %s: %s", port, exc)

    threading.Thread(target=_serve, daemon=True).start()


def _load_routers(dp: Dispatcher) -> None:
    for module_name in ROUTER_MODULES:
        try:
            module = importlib.import_module(module_name)
            router = getattr(module, "router")
            dp.include_router(router)
            logger.info("Loaded router: %s", module_name)
        except Exception as exc:  # module not written yet, or router missing
            logger.warning("Router %s not loaded: %s", module_name, exc)


async def main() -> None:
    if not BOT_TOKEN:
        print(
            "ERROR: BOT_TOKEN is missing.\n"
            "1) Copy .env.example to .env\n"
            "2) Put your token from @BotFather into BOT_TOKEN=\n"
            "3) Run: python main.py",
            file=sys.stderr,
        )
        sys.exit(1)

    await asyncio.to_thread(init_db)

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.message.middleware(UserMiddleware())
    dp.callback_query.middleware(UserMiddleware())
    dp.startup.register(on_startup)
    dp.shutdown.register(on_shutdown)

    _load_routers(dp)
    start_health_server()

    logger.info("Starting polling...")
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    except Exception as exc:
        logger.exception("Polling crashed: %s", exc)
        try:
            await asyncio.to_thread(log_error, f"polling: {exc}")
        except Exception:
            pass
        raise
    finally:
        await bot.session.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logging.getLogger("super_bot").info("Stopped by user (Ctrl+C).")
