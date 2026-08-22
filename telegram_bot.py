"""
telegram_bot.py — интерфейс. Требует переменную окружения TELEGRAM_BOT_TOKEN
(получить у @BotFather) и ANTHROPIC_API_KEY.

Запуск: python3 telegram_bot.py

Ключевой момент подтверждения заказа: place_order_stub() вызывается ТОЛЬКО
из on_order_callback(), то есть только в ответ на нажатие кнопки в Telegram.
Модель (orchestrator.ask_agent) не имеет доступа к этому пути.
"""
import asyncio
import logging
import os

from dotenv import load_dotenv

load_dotenv()

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

import db
from orchestrator import ask_agent
from price_check import search_prices

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("grocery-bot")

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
DELIVERY_ADDRESS = os.environ.get("DELIVERY_ADDRESS")
STORE_NAME = "Яндекс.Лавка"


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Привет! Пиши мне, что приготовил(а) — спишу продукты. "
        "Команда /stock — что заканчивается. /order — собрать заказ."
    )


async def cmd_stock(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    low = db.get_low_stock()
    if not low:
        await update.message.reply_text("Всё в достатке, докупать пока нечего.")
        return
    lines = [f"• {i['name']}: {i['qty']}{i['unit']} (порог {i['min_threshold']})" for i in low]
    await update.message.reply_text("Заканчивается:\n" + "\n".join(lines))


async def cmd_order(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Собрать черновик заказа из низких остатков, подобрать цены в Яндекс.Лавке и отправить на подтверждение."""
    low = db.get_low_stock()
    if not low:
        await update.message.reply_text("Заказывать пока нечего — всё в достатке.")
        return

    await update.message.reply_text("Ищу цены в Яндекс.Лавке…")
    found = await asyncio.gather(
        *(search_prices(i["name"], address=DELIVERY_ADDRESS) for i in low)
    )

    items = []
    total = 0.0
    any_price_found = False
    for low_item, matches in zip(low, found):
        cheapest = next((r for r in matches if r.price is not None), None)
        item = {"item": low_item["name"], "qty": low_item["min_threshold"] * 2, "unit": low_item["unit"]}
        if cheapest:
            item["price"] = cheapest.price
            item["matched_name"] = cheapest.item
            total += cheapest.price
            any_price_found = True
        items.append(item)

    order_id = db.create_order(items, store=STORE_NAME, total=total if any_price_found else None)
    await send_order_for_confirmation(update.effective_chat.id, order_id, context)


def _format_order_line(item: dict) -> str:
    base = f"{item['item']} — {item['qty']}{item['unit']}"
    if item.get("price") is not None:
        matched = item.get("matched_name", item["item"])
        return f"{base} → {matched} — {item['price']}₽"
    return f"{base} (цена не найдена)"


async def send_order_for_confirmation(chat_id: int, order_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    order = db.get_order(order_id)
    lines = [_format_order_line(it) for it in order["items"]]
    total_line = f"\nИтого: {order['total']}₽" if order["total"] else ""
    store_line = f" в {order['store']}" if order["store"] else ""
    text = f"Заказ #{order_id}{store_line}:\n" + "\n".join(lines) + total_line

    keyboard = InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Оформить", callback_data=f"confirm:{order_id}"),
                InlineKeyboardButton("❌ Отмена", callback_data=f"reject:{order_id}"),
            ]
        ]
    )
    await context.bot.send_message(chat_id, text, reply_markup=keyboard)


async def on_order_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()  # снимает "часики" на кнопке сразу, независимо от результата
    action, order_id_str = query.data.split(":")
    order_id = int(order_id_str)
    order = db.get_order(order_id)

    if not order:
        await query.edit_message_text("Заказ не найден (возможно, уже обработан).")
        return

    if order["status"] != "pending_confirmation":
        # защита от повторного нажатия / гонки
        await query.edit_message_text(f"Заказ #{order_id} уже в статусе «{order['status']}», повторно не выполняю.")
        return

    if action == "reject":
        db.update_order_status(order_id, "rejected")
        await query.edit_message_text(f"Заказ #{order_id} отменён.")
        return

    if action == "confirm":
        db.update_order_status(order_id, "confirmed")
        await query.edit_message_text(f"Заказ #{order_id} подтверждён, оформляю…")
        await place_order_stub(order_id, context, query.message.chat_id)


async def place_order_stub(order_id: int, context: ContextTypes.DEFAULT_TYPE, chat_id: int) -> None:
    """
    ЗАГЛУШКА реального оформления. Здесь должен быть вызов реального API
    магазина или управляемого браузер-агента (см. price_check.py) — оба
    варианта требуют отдельной проработки авторизации и оплаты, поэтому
    сознательно не подключены "из коробки". Подтверждение человеком уже
    отработано корректно — это финальный шаг, который вы дозаполняете сами.
    """
    db.update_order_status(order_id, "placed")
    await context.bot.send_message(chat_id, f"Заказ #{order_id} отмечен как оформленный (заглушка — подключите реальный API/браузер-агента).")


async def on_text_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Всё остальное уходит агенту (Claude Agent SDK), который сам решает, какой tool вызвать."""
    reply = await ask_agent(update.message.text)
    await update.message.reply_text(reply)


def main() -> None:
    if not TOKEN:
        raise RuntimeError("Задайте переменную окружения TELEGRAM_BOT_TOKEN")
    db.init_db()

    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("stock", cmd_stock))
    app.add_handler(CommandHandler("order", cmd_order))
    app.add_handler(CallbackQueryHandler(on_order_callback))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text_message))

    log.info("Бот запущен, жду сообщений…")
    app.run_polling()


if __name__ == "__main__":
    main()
