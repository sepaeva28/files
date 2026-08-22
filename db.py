"""
db.py — слой данных: запасы, рецепты, приёмы пищи, заказы.
SQLite, только стандартная библиотека — работает без установки зависимостей.
"""
import sqlite3
import json
import datetime
from pathlib import Path

DB_PATH = Path(__file__).parent / "grocery.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    name TEXT PRIMARY KEY,
    qty REAL NOT NULL DEFAULT 0,
    unit TEXT NOT NULL,           -- г, мл, шт
    min_threshold REAL NOT NULL   -- ниже этого значения — сигнал "закончилось"
);

CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    servings INTEGER NOT NULL DEFAULT 2,
    ingredients_json TEXT NOT NULL  -- [{"item": "куриная грудка", "qty": 400, "unit": "г"}, ...]
);

CREATE TABLE IF NOT EXISTS meal_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id),
    cooked_at TEXT NOT NULL,
    servings INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    items_json TEXT NOT NULL,     -- [{"item": "...", "qty": .., "unit": "..", "store": "..", "price": ..}]
    store TEXT,
    total REAL,
    status TEXT NOT NULL DEFAULT 'draft',  -- draft/pending_confirmation/confirmed/rejected/expired/placed
    created_at TEXT NOT NULL,
    decided_at TEXT
);
"""

# Реальные рецепты ЗОЖ-рациона на 2 порции (вы + партнёр, рационы почти идентичны)
SEED_RECIPES = [
    {
        "name": "Куриная грудка гриль с гречкой и брокколи",
        "servings": 2,
        "ingredients": [
            {"item": "куриная грудка", "qty": 400, "unit": "г"},
            {"item": "гречка", "qty": 160, "unit": "г"},
            {"item": "брокколи", "qty": 300, "unit": "г"},
            {"item": "оливковое масло", "qty": 20, "unit": "мл"},
        ],
    },
    {
        "name": "Лосось с рисом и шпинатом",
        "servings": 2,
        "ingredients": [
            {"item": "лосось", "qty": 350, "unit": "г"},
            {"item": "рис", "qty": 160, "unit": "г"},
            {"item": "шпинат", "qty": 150, "unit": "г"},
            {"item": "лимон", "qty": 1, "unit": "шт"},
        ],
    },
    {
        "name": "Омлет с овощами и творогом",
        "servings": 2,
        "ingredients": [
            {"item": "яйца", "qty": 6, "unit": "шт"},
            {"item": "творог", "qty": 200, "unit": "г"},
            {"item": "помидоры", "qty": 200, "unit": "г"},
            {"item": "шпинат", "qty": 100, "unit": "г"},
        ],
    },
    {
        "name": "Говяжий фарш с булгуром и овощами",
        "servings": 2,
        "ingredients": [
            {"item": "говяжий фарш", "qty": 400, "unit": "г"},
            {"item": "булгур", "qty": 160, "unit": "г"},
            {"item": "цукини", "qty": 250, "unit": "г"},
            {"item": "лук", "qty": 100, "unit": "г"},
        ],
    },
]

# Стартовые остатки в холодильнике/кладовой
SEED_ITEMS = [
    {"name": "куриная грудка", "qty": 400, "unit": "г", "min_threshold": 300},
    {"name": "гречка", "qty": 500, "unit": "г", "min_threshold": 150},
    {"name": "брокколи", "qty": 300, "unit": "г", "min_threshold": 200},
    {"name": "оливковое масло", "qty": 250, "unit": "мл", "min_threshold": 50},
    {"name": "лосось", "qty": 0, "unit": "г", "min_threshold": 300},
    {"name": "рис", "qty": 400, "unit": "г", "min_threshold": 150},
    {"name": "шпинат", "qty": 100, "unit": "г", "min_threshold": 150},
    {"name": "лимон", "qty": 3, "unit": "шт", "min_threshold": 1},
    {"name": "яйца", "qty": 10, "unit": "шт", "min_threshold": 6},
    {"name": "творог", "qty": 200, "unit": "г", "min_threshold": 150},
    {"name": "помидоры", "qty": 150, "unit": "г", "min_threshold": 150},
    {"name": "говяжий фарш", "qty": 0, "unit": "г", "min_threshold": 300},
    {"name": "булгур", "qty": 300, "unit": "г", "min_threshold": 150},
    {"name": "цукини", "qty": 0, "unit": "г", "min_threshold": 200},
    {"name": "лук", "qty": 400, "unit": "г", "min_threshold": 100},
]


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(seed: bool = True) -> None:
    conn = get_conn()
    conn.executescript(SCHEMA)
    if seed:
        cur = conn.execute("SELECT COUNT(*) FROM recipes")
        if cur.fetchone()[0] == 0:
            for r in SEED_RECIPES:
                conn.execute(
                    "INSERT INTO recipes (name, servings, ingredients_json) VALUES (?, ?, ?)",
                    (r["name"], r["servings"], json.dumps(r["ingredients"], ensure_ascii=False)),
                )
        cur = conn.execute("SELECT COUNT(*) FROM items")
        if cur.fetchone()[0] == 0:
            for it in SEED_ITEMS:
                conn.execute(
                    "INSERT INTO items (name, qty, unit, min_threshold) VALUES (?, ?, ?, ?)",
                    (it["name"], it["qty"], it["unit"], it["min_threshold"]),
                )
    conn.commit()
    conn.close()


def get_inventory() -> list[dict]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM items ORDER BY name").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_low_stock() -> list[dict]:
    conn = get_conn()
    rows = conn.execute(
        "SELECT * FROM items WHERE qty <= min_threshold ORDER BY name"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_recipes() -> list[dict]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM recipes ORDER BY name").fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        d["ingredients"] = json.loads(d.pop("ingredients_json"))
        out.append(d)
    return out


def find_recipe_by_name(name: str) -> dict | None:
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM recipes WHERE name LIKE ?", (f"%{name}%",)
    ).fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    d["ingredients"] = json.loads(d.pop("ingredients_json"))
    return d


def log_meal(recipe_id: int, servings: int | None = None) -> dict:
    """Списывает ингредиенты рецепта из запасов (масштабируя под servings) и пишет в журнал."""
    conn = get_conn()
    row = conn.execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    if not row:
        conn.close()
        raise ValueError(f"Рецепт id={recipe_id} не найден")
    recipe = dict(row)
    ingredients = json.loads(recipe["ingredients_json"])
    servings = servings or recipe["servings"]
    scale = servings / recipe["servings"]

    deducted = []
    for ing in ingredients:
        amount = ing["qty"] * scale
        conn.execute(
            "UPDATE items SET qty = MAX(0, qty - ?) WHERE name = ?",
            (amount, ing["item"]),
        )
        deducted.append({"item": ing["item"], "deducted": round(amount, 1), "unit": ing["unit"]})

    conn.execute(
        "INSERT INTO meal_log (recipe_id, cooked_at, servings) VALUES (?, ?, ?)",
        (recipe_id, datetime.datetime.now().isoformat(timespec="seconds"), servings),
    )
    conn.commit()
    conn.close()
    return {"recipe": recipe["name"], "servings": servings, "deducted": deducted}


def adjust_item_qty(name: str, qty: float) -> dict:
    """Ручная корректировка остатка — ответ пользователя на вопрос 'сколько реально осталось'."""
    conn = get_conn()
    conn.execute("UPDATE items SET qty = ? WHERE name = ?", (qty, name))
    conn.commit()
    row = conn.execute("SELECT * FROM items WHERE name = ?", (name,)).fetchone()
    conn.close()
    if not row:
        raise ValueError(f"Товар '{name}' не найден в базе")
    return dict(row)


def create_order(items: list[dict], store: str | None = None, total: float | None = None) -> int:
    conn = get_conn()
    cur = conn.execute(
        "INSERT INTO orders (items_json, store, total, status, created_at) VALUES (?, ?, ?, 'pending_confirmation', ?)",
        (json.dumps(items, ensure_ascii=False), store, total, datetime.datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()
    order_id = cur.lastrowid
    conn.close()
    return order_id


def get_order(order_id: int) -> dict | None:
    conn = get_conn()
    row = conn.execute("SELECT * FROM orders WHERE id = ?", (order_id,)).fetchone()
    conn.close()
    if not row:
        return None
    d = dict(row)
    d["items"] = json.loads(d.pop("items_json"))
    return d


def update_order_status(order_id: int, status: str) -> None:
    conn = get_conn()
    conn.execute(
        "UPDATE orders SET status = ?, decided_at = ? WHERE id = ?",
        (status, datetime.datetime.now().isoformat(timespec="seconds"), order_id),
    )
    conn.commit()
    conn.close()


if __name__ == "__main__":
    init_db()
    print("Запасы ниже порога:")
    for it in get_low_stock():
        print(f"  - {it['name']}: {it['qty']}{it['unit']} (порог {it['min_threshold']})")
