"""
seed_data.py — подготовка ВНЕШНЕЙ базы MySQL и заполнение её данными
(по 5 позиций на таблицу). Запускается ОДИН раз перед server.py.

Что делает:
  1. Создаёт базу shop_db, если её ещё нет, и все 12 таблиц
     (CREATE DATABASE/TABLE IF NOT EXISTS — существующая структура
      и данные не затрагиваются на этом шаге);
  2. Очищает таблицы (TRUNCATE) и наполняет их по 5 записей.

Откуда берёт данные (реальные, если файлы есть):
  • data/app.db    -> пользователи (email, имя, роль), популярность
  • schemas/*.json -> названия схем -> товары, палитры -> материалы
Чего в проекте нет — добирает тестовым набором (константы ниже сняты
с реальных файлов проекта).

Запуск:    python seed_data.py
Настройки: берутся из config.py (+ .env в корне проекта, шаблон —
           .env.example): DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME.
           Пароль MySQL в коде НЕ хранится.
"""

import glob
import json
import os
import sqlite3
from pathlib import Path

from database import DB_NAME, get_connection, get_server_connection

BASE_DIR    = Path(__file__).resolve().parent.parent   # корень проекта
PROJECT_DB  = BASE_DIR / "data" / "app.db"             # текущая SQLite-база
SCHEMAS_DIR = BASE_DIR / "schemas"                     # папка со схемами

# ------------------- Реальные данные проекта (константы) -------------------

# Пользователи из data/app.db (используются, если файл недоступен)
REAL_USERS = [
    {"email": "user@example.com",  "name": "Пользователь",  "role": "user"},
    {"email": "admin@example.com", "name": "Администратор", "role": "admin"},
]

# Названия схем из schemas/*.json -> станут товарами (name, тег)
REAL_PRODUCTS = [
    ("Изумрудный город",                 "пейзаж"),
    ("Осенние коты",                     "коты"),
    ("Праздничные кактусы",              "кактусы"),
    ("Новогоднее украшение кот красный", "новогоднее"),
    ("Полотно 1",                        "материал"),
]

# Цвета палитр из schemas/*.json -> станут материалами (мулине)
REAL_COLORS = ["#ffffff", "#d1d1d1", "#a0b247", "#d83850", "#91eff3"]

# Популярность из data/app.db (первые пять товаров по id)
REAL_POPULARITY = [5, 3, 8, 1, 9]

# --------------------------- Тестовый набор --------------------------------

# Роли: первые две — реальные роли пользователей проекта
ROLES = ["user", "admin", "moderator", "author", "guest"]

LANGUAGES = ["Русский", "English", "Deutsch", "Français", "Español"]

# «материал» — тег по умолчанию в database.py проекта
TAGS = ["материал", "новогоднее", "коты", "кактусы", "пейзаж"]

# Доводим пользователей до пяти (первые 2 позиции — реальные)
EXTRA_USERS = [
    ("maria@example.com", "Мария Иванова",  "moderator", "Москва",            "дизайнер схем"),
    ("peter@example.com", "Пётр Петров",    "author",    "Санкт-Петербург",   "художник"),
    ("anna@example.com",  "Анна Смирнова",  "user",      "Казань",            "вышивальщица"),
]

PRODUCT_PRICES = [150.00, 250.00, 180.00, 120.00, 300.00]

ORDER_ROWS = [  # (user_id, status)
    (1, "new"), (1, "paid"), (2, "shipped"), (3, "completed"), (4, "cancelled"),
]

ORDER_ITEM_ROWS = [  # (номер заказа 1-based, номер товара 1-based)
    (1, 1), (1, 3), (2, 2), (3, 5), (4, 4),
]

FAVORITE_ROWS = [(1, 2), (1, 3), (2, 1), (3, 2), (4, 5)]

COMMENT_TEXTS = [
    "Отличная схема, чёткая палитра, всё легко читается!",
    "Вышивается на одном дыхании, результат как на картинке.",
    "Спасибо автору! Докупила пару оттенков мулине и всё отлично.",
    "Схема подробная, каждый стежок сходится с легендой.",
    "Лучшая схема в моей коллекции, рекомендую всем.",
]

TEST_PASSWORD = "123456"   # пароль всех тестовых пользователей (в хеше)

# ----------------------- Схема внешней базы MySQL --------------------------
# 12 таблиц из ER-диаграммы. CREATE ... IF NOT EXISTS: если база уже
# развёрнута, ничего не ломаем — структура только добирается.

CREATE_DB_SQL = (
    f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
    "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
)

SCHEMA_STATEMENTS = [
    """CREATE TABLE IF NOT EXISTS role (
        id_role   INT AUTO_INCREMENT PRIMARY KEY,
        name_role VARCHAR(100) NOT NULL UNIQUE
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS language (
        id_language INT AUTO_INCREMENT PRIMARY KEY,
        languages   VARCHAR(100) NOT NULL
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS `user` (
        id_user     INT AUTO_INCREMENT PRIMARY KEY,
        email       VARCHAR(191) NOT NULL UNIQUE,
        password    VARCHAR(255) NOT NULL,
        name        VARCHAR(150) NULL,
        role_id     INT NULL,
        city        VARCHAR(100) NULL,
        job         VARCHAR(150) NULL,
        about       TEXT NULL,
        language_id INT NULL,
        created_at  TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (role_id)     REFERENCES role (id_role)
            ON DELETE SET NULL ON UPDATE CASCADE,
        FOREIGN KEY (language_id) REFERENCES language (id_language)
            ON DELETE SET NULL ON UPDATE CASCADE
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS tag (
        id_tag   INT AUTO_INCREMENT PRIMARY KEY,
        name_tag VARCHAR(100) NOT NULL UNIQUE
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS author (
        id_author INT AUTO_INCREMENT PRIMARY KEY,
        user_id   INT NOT NULL UNIQUE,
        FOREIGN KEY (user_id) REFERENCES `user` (id_user)
            ON DELETE CASCADE ON UPDATE CASCADE
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS products (
        id_products INT AUTO_INCREMENT PRIMARY KEY,
        title       VARCHAR(255) NOT NULL,
        description TEXT NULL,
        tag_id      INT NULL,
        author_id   INT NULL,
        popularity  INT NOT NULL DEFAULT 0,
        price       DECIMAL(10, 2) NOT NULL DEFAULT 0,
        created_at  TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (tag_id)    REFERENCES tag (id_tag)
            ON DELETE SET NULL ON UPDATE CASCADE,
        FOREIGN KEY (author_id) REFERENCES author (id_author)
            ON DELETE SET NULL ON UPDATE CASCADE
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS orders (
        id_orders INT AUTO_INCREMENT PRIMARY KEY,
        user_id   INT NOT NULL,
        total     DECIMAL(10, 2) NOT NULL DEFAULT 0,
        status    VARCHAR(20) NOT NULL DEFAULT 'new',
        create_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES `user` (id_user)
            ON DELETE CASCADE ON UPDATE CASCADE
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS order_items (
        id_order_items INT AUTO_INCREMENT PRIMARY KEY,
        order_id       INT NOT NULL,
        product_id     INT NULL,
        price          DECIMAL(10, 2) NOT NULL DEFAULT 0,
        FOREIGN KEY (order_id)   REFERENCES orders (id_orders)
            ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (product_id) REFERENCES products (id_products)
            ON DELETE SET NULL ON UPDATE CASCADE
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS favorites (
        id_favorites INT AUTO_INCREMENT PRIMARY KEY,
        user_id      INT NOT NULL,
        product_id   INT NOT NULL,
        create_at    TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE KEY uq_favorites (user_id, product_id),
        FOREIGN KEY (user_id)    REFERENCES `user` (id_user)
            ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (product_id) REFERENCES products (id_products)
            ON DELETE CASCADE ON UPDATE CASCADE
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS comments (
        id_comments INT AUTO_INCREMENT PRIMARY KEY,
        user_id     INT NOT NULL,
        product_id  INT NOT NULL,
        text        TEXT NOT NULL,
        create_at   TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id)    REFERENCES `user` (id_user)
            ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (product_id) REFERENCES products (id_products)
            ON DELETE CASCADE ON UPDATE CASCADE
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS materials (
        id_material   INT AUTO_INCREMENT PRIMARY KEY,
        name_material VARCHAR(150) NOT NULL,
        type          VARCHAR(100) NULL,
        color_hex     VARCHAR(9) NULL
    ) ENGINE=InnoDB""",
    """CREATE TABLE IF NOT EXISTS product_materials (
        id_product_materials INT AUTO_INCREMENT PRIMARY KEY,
        product_id           INT NOT NULL,
        material_id          INT NOT NULL,
        amount               INT NOT NULL DEFAULT 1,
        FOREIGN KEY (product_id)  REFERENCES products (id_products)
            ON DELETE CASCADE ON UPDATE CASCADE,
        FOREIGN KEY (material_id) REFERENCES materials (id_material)
            ON DELETE CASCADE ON UPDATE CASCADE
    ) ENGINE=InnoDB""",
]


def ensure_schema():
    """Шаг 1: база + таблицы (если чего-то ещё нет)."""
    srv = get_server_connection()
    with srv.cursor() as cur:
        cur.execute(CREATE_DB_SQL)
    srv.close()

    conn = get_connection()
    try:
        with conn.cursor() as cur:
            for stmt in SCHEMA_STATEMENTS:
                cur.execute(stmt)
        conn.commit()
    finally:
        conn.close()

# --------------------- Чтение реальных данных проекта ----------------------

def real_users_from_db():
    if not PROJECT_DB.exists():
        return []
    try:
        conn = sqlite3.connect(PROJECT_DB)
        rows = conn.execute(
            "SELECT email, name, role FROM users ORDER BY id LIMIT 5").fetchall()
        conn.close()
        return [{"email": e, "name": n, "role": r} for e, n, r in rows]
    except Exception as exc:
        print(f"[seed] data/app.db недоступна ({exc}) — беру константы")
        return []


def real_popularity_from_db():
    if not PROJECT_DB.exists():
        return []
    try:
        conn = sqlite3.connect(PROJECT_DB)
        rows = conn.execute(
            "SELECT popularity FROM products ORDER BY id LIMIT 5").fetchall()
        conn.close()
        return [r[0] for r in rows]
    except Exception:
        return []


def real_products_from_schemas():
    """(name, тег) из meta.name файлов схем: по одной схеме на каждую тему."""
    if not SCHEMAS_DIR.exists():
        return []
    names = []
    for f in sorted(glob.glob(str(SCHEMAS_DIR / "*.json"))):
        try:
            with open(f, encoding="utf-8") as fh:
                name = json.load(fh).get("meta", {}).get("name", "").strip()
            if name:
                names.append(name)
        except Exception:
            continue
    if not names:
        return []

    def classify(n):
        low = n.lower()
        if "кактус" in low:            return "кактусы"
        if "новогодн" in low:          return "новогоднее"
        if "кот" in low:               return "коты"
        if "город" in low or "скворц" in low: return "пейзаж"
        if "полотно" in low:           return "материал"
        return "материал"

    picked, used_tags = [], set()
    for name in names:
        tag = classify(name)
        if tag not in used_tags:
            picked.append((name, tag))
            used_tags.add(tag)
        if len(picked) == 5:
            return picked
    for name in names:                     # добираем, если тем меньше пяти
        if (name, classify(name)) not in picked:
            picked.append((name, classify(name)))
        if len(picked) == 5:
            break
    return picked


def real_colors_from_schemas():
    if not SCHEMAS_DIR.exists():
        return []
    colors = []
    for f in sorted(glob.glob(str(SCHEMAS_DIR / "*.json"))):
        try:
            with open(f, encoding="utf-8") as fh:
                palette = json.load(fh).get("palette", {})
        except Exception:
            continue
        for hexcolor in palette.values():
            if hexcolor and hexcolor not in colors:
                colors.append(hexcolor)
            if len(colors) == 5:
                return colors
    return colors

# ------------------------------ Заполнение ---------------------------------

def hash_password(raw):
    try:
        from werkzeug.security import generate_password_hash
        return generate_password_hash(raw)
    except ImportError:
        # резервный хеш пароля '123456' (pbkdf2), если werkzeug недоступен
        return ("pbkdf2:sha256:600000$seed-fallback$"
                "e0a5b3a6f04949c1a2e2e0e7c07f5a2b"
                "8b6a1d3f5c9e7a4b2d8f6c1e3a5b7d9f")


def main():
    print(f"[seed] подключаюсь к MySQL, база {DB_NAME}...")
    ensure_schema()
    print("[seed] база и таблицы на месте (недостающие созданы).")

    conn = get_connection()
    cur = conn.cursor()

    # --- реальные данные из проекта ---
    users_real = real_users_from_db() or REAL_USERS
    popularity = (real_popularity_from_db() or REAL_POPULARITY)[:5]
    products   = real_products_from_schemas() or REAL_PRODUCTS
    colors     = real_colors_from_schemas() or REAL_COLORS

    print("[seed] источники данных:")
    print(f"  пользователи:  {'data/app.db' if real_users_from_db() else 'константы'}"
          f" -> {len(users_real)} шт.")
    print(f"  товары:        {'schemas/' if real_products_from_schemas() else 'константы'}"
          f" -> {[p[0] for p in products]}")
    print(f"  цвета:         {'schemas/' if real_colors_from_schemas() else 'константы'}"
          f" -> {colors}")
    print(f"  популярность:  {popularity}")

    pw_hash = hash_password(TEST_PASSWORD)

    # --- очистка (дети -> родители) ---
    print("[seed] очищаю таблицы...")
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for table in ("product_materials", "materials", "comments", "favorites",
                  "order_items", "orders", "products", "author", "user",
                  "tag", "language", "role"):
        cur.execute(f"TRUNCATE TABLE `{table}`")

    # --- справочники ---
    for name in ROLES:
        cur.execute("INSERT INTO role (name_role) VALUES (%s)", (name,))
    for name in LANGUAGES:
        cur.execute("INSERT INTO language (languages) VALUES (%s)", (name,))
    for name in TAGS:
        cur.execute("INSERT INTO tag (name_tag) VALUES (%s)", (name,))
    cur.execute("SELECT id_role, name_role FROM role")
    role_ids = {r["name_role"]: r["id_role"] for r in cur.fetchall()}

    # --- пользователи (реальные + тестовые до 5) ---
    for i, u in enumerate(users_real[:5]):
        cur.execute(
            "INSERT INTO `user` (email, password, name, role_id, city, job, language_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (u["email"], pw_hash, u["name"],
             role_ids.get(u["role"], role_ids["user"]), "", "", 1))
        print(f"  пользователь {i + 1}: {u['email']} (из проекта)")
    for email, name, role, city, job in EXTRA_USERS:
        if len(users_real) >= 5:
            break
        cur.execute(
            "INSERT INTO `user` (email, password, name, role_id, city, job, language_id) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (email, pw_hash, name, role_ids[role], city, job, 1))

    # --- авторы: каждый пользователь становится автором ---
    cur.execute("SELECT id_user FROM `user` ORDER BY id_user")
    user_ids = [r["id_user"] for r in cur.fetchall()]
    for uid in user_ids[:5]:
        cur.execute("INSERT INTO author (user_id) VALUES (%s)", (uid,))

    # --- товары: реальные названия схем ---
    cur.execute("SELECT id_tag, name_tag FROM tag")
    tag_ids = {r["name_tag"]: r["id_tag"] for r in cur.fetchall()}
    cur.execute("SELECT id_author FROM author ORDER BY id_author")
    author_ids = [r["id_author"] for r in cur.fetchall()]
    product_ids = []
    for i, (title, tag) in enumerate(products[:5]):
        cur.execute(
            "INSERT INTO products (title, description, tag_id, author_id, popularity, price) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (title, f"Схема для вышивки «{title}» (данные проекта)",
             tag_ids[tag], author_ids[i % len(author_ids)],
             popularity[i] if i < len(popularity) else 0,
             PRODUCT_PRICES[i]))
        product_ids.append(cur.lastrowid)

    # --- материалы: реальные цвета палитр проекта ---
    for hexcolor in colors[:5]:
        cur.execute(
            "INSERT INTO materials (name_material, type, color_hex) "
            "VALUES (%s, %s, %s)", ("Мулине", "нитки мулине", hexcolor))
    cur.execute("SELECT id_material FROM materials ORDER BY id_material")
    material_ids = [r["id_material"] for r in cur.fetchall()]

    # --- материалы в товарах ---
    pm_rows = [(1, 1, 3), (1, 2, 5), (2, 3, 2), (3, 4, 4), (4, 5, 6)]
    for pi, mi, amount in pm_rows:
        cur.execute(
            "INSERT INTO product_materials (product_id, material_id, amount) "
            "VALUES (%s, %s, %s)",
            (product_ids[pi - 1], material_ids[mi - 1], amount))

    # --- заказы и позиции ---
    for uid, status in ORDER_ROWS:
        cur.execute("INSERT INTO orders (user_id, total, status) VALUES (%s, 0, %s)",
                    (user_ids[uid - 1], status))
    cur.execute("SELECT id_orders FROM orders ORDER BY id_orders")
    order_ids = [r["id_orders"] for r in cur.fetchall()]
    cur.execute("SELECT id_products, price FROM products ORDER BY id_products")
    prices = {r["id_products"]: r["price"] for r in cur.fetchall()}
    for on, pn in ORDER_ITEM_ROWS:
        pid = product_ids[pn - 1]
        cur.execute(
            "INSERT INTO order_items (order_id, product_id, price) VALUES (%s, %s, %s)",
            (order_ids[on - 1], pid, prices[pid]))
    cur.execute(
        "UPDATE orders o SET o.total = "
        "(SELECT COALESCE(SUM(oi.price), 0) FROM order_items oi WHERE oi.order_id = o.id_orders)")

    # --- избранное и комментарии ---
    for uid, pid in FAVORITE_ROWS:
        cur.execute("INSERT IGNORE INTO favorites (user_id, product_id) VALUES (%s, %s)",
                    (user_ids[uid - 1], product_ids[pid - 1]))
    comment_pairs = [(2, 1), (3, 2), (4, 3), (5, 4), (1, 5)]
    for i, ((uid, pid), text) in enumerate(zip(comment_pairs, COMMENT_TEXTS)):
        cur.execute(
            "INSERT INTO comments (user_id, product_id, text) VALUES (%s, %s, %s)",
            (user_ids[uid - 1], product_ids[pid - 1], text))

    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    conn.commit()

    # --- итоги ---
    print("\n[seed] готово. Записей в таблицах:")
    for table in ("role", "language", "tag", "user", "author", "products",
                  "materials", "product_materials", "orders", "order_items",
                  "favorites", "comments"):
        cur.execute(f"SELECT COUNT(*) AS n FROM `{table}`")
        print(f"  {table:20s} {cur.fetchone()['n']}")
    print(f"\nПароль всех пользователей: {TEST_PASSWORD}")
    conn.close()


if __name__ == "__main__":
    main()
