# bot.py
import asyncio
import logging
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage
from config import BOT_TOKEN
from database import init_db
import handlers

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("robux_bot")

async def main():
    # init DB
    await init_db()
    # setup bot
    bot = Bot(token=BOT_TOKEN)
    storage = MemoryStorage()
    dp = Dispatcher(storage=storage)
    dp.include_router(handlers.router)
    # get bot username once to avoid repeated calls (handlers can call bot.get_me as needed)
    me = await bot.get_me()
    log.info(f"Bot @{me.username} starting")
    try:
        await dp.start_polling(bot)
    finally:
        await bot.session.close()

if name == "main":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Bot stopped by user")