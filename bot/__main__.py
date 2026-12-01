"""Ishga tushirish: `python -m bot`.

Hostingda (Railway / Fly.io) webhook rejimida ishlaydi — shunda bot bo'sh
turganida uxlab, xabar kelganda uyg'onadi va bepul limit tejaladi.
O'z kompyuteringizda esa polling rejimida ishlaydi.
"""

import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramAPIError
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand
from aiogram.webhook.aiohttp_server import SimpleRequestHandler, setup_application
from aiohttp import web

from .access import AccessMiddleware
from .config import ALLOWED_USERS, BOT_TOKEN, PORT, WEBHOOK_BASE, WEBHOOK_PATH, WEBHOOK_SECRET
from .handlers import routers
from .logs import log_environment, setup_logging
from .monitor import run_monitor
from .trace import TraceMiddleware

log = logging.getLogger("bot")

COMMANDS = [
    BotCommand(command="start", description="Botni ishga tushirish"),
    BotCommand(command="help", description="Yo'riqnoma"),
    BotCommand(command="cancel", description="Joriy amalni bekor qilish"),
]


async def set_commands(bot: Bot) -> None:
    try:
        await bot.set_my_commands(COMMANDS)
    except TelegramAPIError as exc:  # muhim emas, bot busiz ham ishlaydi
        log.warning("Buyruqlar ro'yxatini o'rnatib bo'lmadi: %s", exc)


async def run_polling(bot: Bot, dp: Dispatcher) -> None:
    await bot.delete_webhook()
    await set_commands(bot)
    log.info("Polling rejimi")
    await dp.start_polling(bot)


def run_webhook(bot: Bot, dp: Dispatcher) -> None:
    url = f"{WEBHOOK_BASE}{WEBHOOK_PATH}"

    async def on_startup() -> None:
        try:
            await bot.set_webhook(
                url,
                secret_token=WEBHOOK_SECRET,
                allowed_updates=dp.resolve_used_update_types(),
            )
        except TelegramAPIError as exc:
            # Uyqudan uyg'onganda webhook allaqachon o'rnatilgan bo'ladi, shuning uchun davom etamiz.
            log.warning("Webhook o'rnatib bo'lmadi: %s", exc)
        await set_commands(bot)
        log.info("Webhook rejimi: %s", url)

    async def health(_: web.Request) -> web.Response:
        return web.Response(text="ok")

    dp.startup.register(on_startup)
    app = web.Application()
    app.router.add_get("/", health)
    SimpleRequestHandler(dp, bot, secret_token=WEBHOOK_SECRET).register(app, path=WEBHOOK_PATH)
    setup_application(app, dp, bot=bot)
    web.run_app(app, host="0.0.0.0", port=PORT, print=None)


def main() -> None:
    setup_logging()
    log_environment()
    if not BOT_TOKEN:
        sys.exit("BOT_TOKEN o'rnatilmagan. Uni @BotFather dan oling va .env fayliga yozing.")

    bot = Bot(
        BOT_TOKEN,
        # Katta fayllarni yuborish uzoq davom etishi mumkin.
        session=AiohttpSession(timeout=300),
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_routers(*routers)

    # Avval log (ruxsatsiz urinishlar ham yozilsin), keyin ruxsat tekshiruvi.
    trace = TraceMiddleware()
    dp.message.outer_middleware(trace)
    dp.callback_query.outer_middleware(trace)

    monitor_task: asyncio.Task | None = None

    async def start_monitor() -> None:
        nonlocal monitor_task
        monitor_task = asyncio.create_task(run_monitor(), name="resurs-monitori")

    async def stop_monitor() -> None:
        if monitor_task:
            monitor_task.cancel()
        log.info("Bot to'xtadi")

    dp.startup.register(start_monitor)
    dp.shutdown.register(stop_monitor)

    if ALLOWED_USERS:
        access = AccessMiddleware()
        dp.message.outer_middleware(access)
        dp.callback_query.outer_middleware(access)
        log.info("Bot yopiq rejimda: %d ta foydalanuvchiga ruxsat berilgan", len(ALLOWED_USERS))
    else:
        log.warning("ALLOWED_USERS bo'sh — bot hamma uchun ochiq")

    if WEBHOOK_BASE:
        run_webhook(bot, dp)
    else:
        asyncio.run(run_polling(bot, dp))


if __name__ == "__main__":
    main()
