"""
tools.py — инструменты для Claude Agent SDK поверх реальных функций db.py.
Обратите внимание: place_order здесь НЕТ — оформление заказа сознательно
не является tool-ом, доступным модели напрямую (см. orchestrator.py и
telegram_bot.py: запуск оформления идёт только из callback-хендлера
после нажатия кнопки человеком).
"""
import json
from typing import Any

from claude_agent_sdk import tool, create_sdk_mcp_server

import db


@tool("get_inventory", "Показать текущие остатки продуктов на кухне", {})
async def get_inventory(_args: dict[str, Any]) -> dict[str, Any]:
    items = db.get_inventory()
    return {"content": [{"type": "text", "text": json.dumps(items, ensure_ascii=False)}]}


@tool("get_low_stock", "Список продуктов, которые заканчиваются (ниже порога)", {})
async def get_low_stock(_args: dict[str, Any]) -> dict[str, Any]:
    items = db.get_low_stock()
    return {"content": [{"type": "text", "text": json.dumps(items, ensure_ascii=False)}]}


@tool("list_recipes", "Показать список доступных рецептов с ингредиентами", {})
async def list_recipes(_args: dict[str, Any]) -> dict[str, Any]:
    recipes = db.list_recipes()
    return {"content": [{"type": "text", "text": json.dumps(recipes, ensure_ascii=False)}]}


@tool(
    "log_meal",
    "Зафиксировать, что блюдо приготовлено, и списать ингредиенты из запасов",
    {"recipe_name": str, "servings": int},
)
async def log_meal(args: dict[str, Any]) -> dict[str, Any]:
    recipe = db.find_recipe_by_name(args["recipe_name"])
    if not recipe:
        return {
            "content": [{"type": "text", "text": f"Рецепт '{args['recipe_name']}' не найден"}],
            "isError": True,
        }
    servings = args.get("servings") or recipe["servings"]
    result = db.log_meal(recipe["id"], servings)
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}


@tool(
    "adjust_item_qty",
    "Скорректировать остаток конкретного продукта вручную (когда пользователь уточнил фактическое количество)",
    {"name": str, "qty": float},
)
async def adjust_item_qty(args: dict[str, Any]) -> dict[str, Any]:
    try:
        result = db.adjust_item_qty(args["name"], args["qty"])
    except ValueError as e:
        return {"content": [{"type": "text", "text": str(e)}], "isError": True}
    return {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}


@tool(
    "prepare_order_draft",
    "Подготовить черновик заказа для подтверждения человеком (НЕ оформляет заказ, только создаёт draft-запись)",
    {"items_json": str, "store": str, "total": float},
)
async def prepare_order_draft(args: dict[str, Any]) -> dict[str, Any]:
    items = json.loads(args["items_json"])
    order_id = db.create_order(items, store=args.get("store"), total=args.get("total"))
    return {
        "content": [
            {
                "type": "text",
                "text": f"Черновик заказа #{order_id} создан со статусом pending_confirmation. "
                        f"Дальше требуется подтверждение человека в Telegram.",
            }
        ]
    }


grocery_server = create_sdk_mcp_server(
    name="grocery-tools",
    version="1.0.0",
    tools=[
        get_inventory,
        get_low_stock,
        list_recipes,
        log_meal,
        adjust_item_qty,
        prepare_order_draft,
    ],
)
