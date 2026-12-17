import asyncio
import logging

import os

from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand, BotCommandScopeAllPrivateChats, BotCommandScopeChat

from config import BOT_TOKEN, GAMES_GROUP_ID
from database.db import init_db
from handlers.start import start_router
from handlers.menu import menu_router
from handlers.calculator import calc_router
from handlers.leads import leads_router, lead_admin_router
from handlers.games import util_router, games_router
from handlers.admin import admin_router

async def healthcheck(request: web.Request) -> web.Response:
    return web.Response(text="OK", status=200)


async def start_web_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", healthcheck)
    app.router.add_get("/health", healthcheck)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(runner, host="0.0.0.0", port=port)
    await site.start()
    logging.info("HTTP healthcheck server started on port %s", port)
    return runner


async def setup_commands(bot: Bot):
    await bot.set_my_commands(
        [
            BotCommand(command="start", description="Asosiy menyu / Главное меню"),
            BotCommand(command="help", description="Yordam / Помощь"),
        ],
        scope=BotCommandScopeAllPrivateChats(),
    )
    try:
        await bot.set_my_commands(
            [
                BotCommand(command="help", description="Barcha buyruqlar va o‘yinlar"),
                BotCommand(command="xo", description="X/O (1 ga 1)"),
                BotCommand(command="roulette", description="Rus ruletkasi"),
                BotCommand(command="truth", description="Haqiqat savoli"),
                BotCommand(command="dare", description="Harakat topshirig‘i"),
                BotCommand(command="top", description="Savdo reytingi"),
                BotCommand(command="today", description="Bugungi statistika"),
                BotCommand(command="orders", description="Barcha buyurtmalar (kutilayotgan/yakunlangan)"),
                BotCommand(command="id", description="Guruh ID’sini ko‘rish"),
            ],
            scope=BotCommandScopeChat(chat_id=GAMES_GROUP_ID),
        )
    except Exception as e:
        logging.warning("Не удалось задать меню команд для группы %s: %s", GAMES_GROUP_ID, e)


async def main():
    logging.basicConfig(level=logging.INFO)
    init_db()

    if not BOT_TOKEN:
        raise RuntimeError("BOT_TOKEN не задан в переменных окружения!")

    bot = Bot(
        token=BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    dp.include_routers(
        admin_router,
        util_router,
        games_router,
        lead_admin_router,
        start_router,
        menu_router,
        calc_router,
        leads_router,
    )

    runner = await start_web_server()
    try:
        await setup_commands(bot)
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())