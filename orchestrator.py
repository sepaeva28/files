"""
orchestrator.py — точка входа в агента. Дергается из telegram_bot.py (когда пишет
пользователь) и из scheduler.py (по расписанию).

Модель НЕ вызывает place_order — этого tool-а нет в наборе (см. tools.py).
Максимум, что она может — prepare_order_draft, который создаёт запись со
статусом pending_confirmation. Реальное оформление запускает только
telegram_bot.py в ответ на нажатие кнопки человеком.
"""
import asyncio

from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient

from tools import grocery_server

SYSTEM_PROMPT = """\
Ты — домашний ассистент по продуктам и готовке для пары, ведущей ЗОЖ.
Твои задачи:
1. Когда пользователь пишет, что приготовил(а) блюдо — вызови log_meal.
2. Периодически (и по запросу) проверяй get_low_stock и предупреждай,
   что заканчивается.
3. Перед тем как предупредить о низком остатке, если данные могли устареть
   (давно не проверялись руками) — спроси у пользователя точное количество,
   а не полагайся слепо на расчёт по рецептам.
4. Если пользователь просит собрать заказ — сформируй список позиций и вызови
   prepare_order_draft. НИКОГДА не утверждай, что заказ оформлен — оформление
   происходит только после подтверждения человеком в Telegram, вне твоего
   контроля.
5. Отвечай кратко и по-русски.
"""


def build_options() -> ClaudeAgentOptions:
    return ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        mcp_servers={"grocery": grocery_server},
        allowed_tools=[
            "mcp__grocery__get_inventory",
            "mcp__grocery__get_low_stock",
            "mcp__grocery__list_recipes",
            "mcp__grocery__log_meal",
            "mcp__grocery__adjust_item_qty",
            "mcp__grocery__prepare_order_draft",
        ],
        # 'default' — безопасный режим по умолчанию, place_order всё равно
        # не входит в allowed_tools, так что модель физически не может его вызвать.
        permission_mode="default",
    )


async def ask_agent(user_message: str) -> str:
    """Отправить одно сообщение агенту и получить текстовый ответ (для Telegram-хендлера)."""
    options = build_options()
    reply_parts: list[str] = []
    async with ClaudeSDKClient(options=options) as client:
        await client.query(user_message)
        async for msg in client.receive_response():
            for block in getattr(msg, "content", []) or []:
                text = getattr(block, "text", None)
                if text:
                    reply_parts.append(text)
    return "\n".join(reply_parts) if reply_parts else "(агент не вернул текстовый ответ)"


async def daily_check() -> str:
    """Вызывается планировщиком: попросить агента проверить остатки и сформулировать сообщение."""
    return await ask_agent(
        "Проверь остатки продуктов через get_low_stock. Если что-то заканчивается, "
        "сформулируй короткое сообщение для Telegram с тем, что нужно докупить."
    )


if __name__ == "__main__":
    # Быстрая ручная проверка без Telegram: python3 orchestrator.py
    print(asyncio.run(daily_check()))
