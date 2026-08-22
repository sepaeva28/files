"""
scheduler.py — ежедневный проактивный пуш. Запускать отдельным процессом
рядом с telegram_bot.py: python3 scheduler.py

Требует TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID (свой chat_id узнать просто:
написать боту /start и посмотреть update.effective_chat.id в логах бота).
"""
import asyncio
import os

from dotenv import load_dotenv

load_dotenv()

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from telegram import Bot

import db
from orchestrator import daily_check

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")


async def run_daily_check() -> None:
    low = db.get_low_stock()
    if not low:
        return  # не спамим, если докупать нечего
    message = await daily_check()
    bot = Bot(TOKEN)
    await bot.send_message(chat_id=CHAT_ID, text=message)


def main() -> None:
    if not TOKEN or not CHAT_ID:
        raise RuntimeError("Задайте TELEGRAM_BOT_TOKEN и TELEGRAM_CHAT_ID")
    db.init_db()

    scheduler = AsyncIOScheduler()
    # Каждый день в 18:00 — время, когда обычно понятно, что готовили и что осталось
    scheduler.add_job(run_daily_check, "cron", hour=18, minute=0)
    scheduler.start()

    print("Планировщик запущен (проверка ежедневно в 18:00). Ctrl+C для выхода.")
    try:
        asyncio.get_event_loop().run_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
