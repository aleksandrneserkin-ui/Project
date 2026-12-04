"""ЕДИНЫЙ слой подключения проекта к внешнему MySQL (база shop_db).

Через этот модуль работают ВСЕ запросы приложения — старая SQLite
(data/app.db) больше не используется нигде:

    server.py  ->  api.py  ->  database.py  ->  внешний MySQL
        |
        +------->  database.py  (лента, сессии, профиль)

Настройки подключения задаются ЗДЕСЬ (единая точка) и переопределяются
переменными окружения:
  DB_HOST     (по умолчанию 127.0.0.1)
  DB_PORT     (3306)
  DB_USER     (root)
  DB_PASSWORD (********)
  DB_NAME     (shop_db)

Подготовка внешней базы — ОДНА команда (создаст базу, таблицы и данные):
    python seed_data.py

Использование:
    from database import init_db, find_user_by_email, create_user, ...
    init_db()   # вызывается один раз при старте server.py
"""

import os
from contextlib import contextmanager

import pymysql
import pymysql.err

# ------------------------- Настройки подключения ---------------------------
# Пароль MySQL вшит по умолчанию; при необходимости его можно
# переопределить переменной окружения DB_PASSWORD, не трогая код.

DB_HOST     = os.environ.get("DB_HOST", "127.0.0.1")
DB_PORT     = int(os.environ.get("DB_PORT", "3306"))
DB_USER     = os.environ.get("DB_USER", "root")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "fZa*g*uG3R")
DB_NAME     = os.environ.get("DB_NAME", "shop_db")


# ------------------------- Подключение -------------------------

def get_connection():
    """Соединение именно с базой shop_db (используется всем приложением)."""
    try:
        return pymysql.connect(
            host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD,
            database=DB_NAME, charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=False,
        )
    except pymysql.err.OperationalError as exc:
        raise RuntimeError(
            f"Нет соединения с внешним MySQL {DB_HOST}:{DB_PORT} "
            f"(пользователь {DB_USER!r}, база {DB_NAME!r}). Проверьте, что "
            "сервер MySQL запущен и что в pyscripts/database.py заданы верные "
            "DB_HOST, DB_PORT, DB_USER, DB_PASSWORD."
        ) from exc


def get_server_connection():
    """Соединение с сервером MySQL БЕЗ выбранной базы (для CREATE DATABASE
    в seed_data.py)."""
    try:
        return pymysql.connect(
            host=DB_HOST, port=DB_PORT, user=DB_USER, password=DB_PASSWORD,
            charset="utf8mb4",
            cursorclass=pymysql.cursors.DictCursor,
            autocommit=True,
        )
    except pymysql.err.OperationalError as exc:
        raise RuntimeError(
            f"Нет соединения с сервером MySQL {DB_HOST}:{DB_PORT} "
            f"(пользователь {DB_USER!r}). Проверьте запуск MySQL и пароль "
            "в pyscripts/database.py."
        ) from exc


@contextmanager
def db():
    """Контекстный менеджер: коммит при успехе, откат при ошибке."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


# ----------------------------- Схема -----------------------------
# Таблицы создаёт seed_data.py (запустить один раз). init_db() при старте
# server.py проверяет связь, досоздаёт справочники и добирает колонки,
# которых может не быть в ранее развёрнутой базе (безопасно повторять).

def init_db() -> None:
    try:
        with db() as conn:
            cur = conn.cursor()
            cur.execute("INSERT IGNORE INTO role (name_role) VALUES ('admin'), ('user')")
            cur.execute(
                "INSERT IGNORE INTO language (languages) VALUES ('Русский'), ('English')")
            # досоздаём колонки для баз, развёрнутых по старой схеме
            for sql in (
                "ALTER TABLE `user` ADD COLUMN `about` text NULL AFTER `job`",
                "ALTER TABLE products ADD COLUMN `description` text NULL AFTER `title`",
            ):
                try:
                    cur.execute(sql)
                except pymysql.err.MySQLError as exc:
                    if exc.args and exc.args[0] == 1060:   # колонка уже есть
                        continue
                    raise
    except pymysql.err.ProgrammingError as exc:
        raise RuntimeError(
            f"В базе {DB_NAME} нет таблиц — запустите seed_data.py: он сам "
            "создаст схему и наполнит базу данными."
        ) from exc


# -------------------------- Пользователи --------------------------
# Роль хранится нормализованно (FK role_id -> справочник role), поэтому в
# ответах она подставляется строкой name_role — как и раньше на сайте.

USER_SELECT = """
SELECT u.id_user, u.email, u.password, u.name, u.about, u.city, u.job,
       u.created_at, r.name_role AS role, l.languages AS language
FROM `user` u
LEFT JOIN role     r ON r.id_role     = u.role_id
LEFT JOIN language l ON l.id_language = u.language_id
"""


def _row_to_user(row: dict) -> dict:
    return {
        "id":       row["id_user"],
        "email":    row["email"],
        "password": row["password"],
        "name":     row["name"] or "",
        "role":     row["role"] or "user",
        "about":    row.get("about") or "",
        "city":     row["city"] or "",
        "job":      row["job"] or "",
    }


def find_user_by_email(email: str) -> dict | None:
    email = (email or "").strip().lower()
    if not email:
        return None
    with db() as conn:
        cur = conn.cursor()
        # email уникален и сравнивается без учёта регистра (utf8mb4_unicode_ci)
        cur.execute(USER_SELECT + " WHERE u.email = %s LIMIT 1", (email,))
        row = cur.fetchone()
    return _row_to_user(row) if row else None


def create_user(email: str, password_hash: str, name: str = "", role: str = "user") -> dict:
    email = email.strip().lower()
    with db() as conn:
        cur = conn.cursor()
        # роль строкой -> id справочника (INSERT (email, password, name, role))
        cur.execute("INSERT IGNORE INTO role (name_role) VALUES (%s)", (role,))
        cur.execute("SELECT id_role FROM role WHERE name_role = %s", (role,))
        role_id = cur.fetchone()["id_role"]
        cur.execute(
            "INSERT INTO `user` (email, password, name, role_id) VALUES (%s, %s, %s, %s)",
            (email, password_hash, name, role_id),
        )
        cur.execute(USER_SELECT + " WHERE u.id_user = %s", (cur.lastrowid,))
        row = cur.fetchone()
    return _row_to_user(row)


def update_user(email: str, fields: dict) -> dict | None:
    allowed = {"name", "about", "city", "job"}
    updates = {k: ("" if v is None else str(v)).strip()
               for k, v in fields.items() if k in allowed}
    email = (email or "").strip().lower()

    with db() as conn:
        cur = conn.cursor()
        if updates:
            set_clause = ", ".join(f"{k} = %s" for k in updates)
            cur.execute(
                f"UPDATE `user` SET {set_clause} WHERE email = %s",
                (*updates.values(), email),
            )
        cur.execute(USER_SELECT + " WHERE u.email = %s LIMIT 1", (email,))
        row = cur.fetchone()
    return _row_to_user(row) if row else None


def list_users() -> list[dict]:
    with db() as conn:
        cur = conn.cursor()
        cur.execute(USER_SELECT + " ORDER BY u.id_user")
        rows = cur.fetchall()
    return [_row_to_user(r) for r in rows]


def count_users() -> int:
    with db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS n FROM `user`")
        return cur.fetchone()["n"]


# ---------------------------- Товары ----------------------------
# Товар связан с тегом (tag) и автором (author -> user): в выдачу
# подставляются названия — name_tag и имя автора, как ждёт фронтенд.

PRODUCT_SELECT = """
SELECT p.id_products AS id, p.title, p.description, p.popularity,
       COALESCE(t.name_tag, 'материал') AS tag,
       COALESCE(u2.name, '')            AS author
FROM products p
LEFT JOIN tag    t  ON t.id_tag    = p.tag_id
LEFT JOIN author a  ON a.id_author = p.author_id
LEFT JOIN `user` u2 ON u2.id_user  = a.user_id
"""

PRODUCT_COLUMNS = ("id", "title", "description", "tag", "author", "popularity")


def _row_to_product(row: dict) -> dict:
    return {key: row[key] for key in PRODUCT_COLUMNS}


def list_products(offset: int = 0, limit: int = 8) -> list[dict]:
    with db() as conn:
        cur = conn.cursor()
        cur.execute(
            PRODUCT_SELECT + " ORDER BY p.id_products LIMIT %s OFFSET %s",
            (limit, offset),
        )
        rows = cur.fetchall()
    return [_row_to_product(r) for r in rows]


def count_products() -> int:
    with db() as conn:
        cur = conn.cursor()
        cur.execute("SELECT COUNT(*) AS n FROM products")
        return cur.fetchone()["n"]


def popular_products(limit: int = 4) -> list[dict]:
    """Случайная выборка — для блока «Популярное» (в MySQL — RAND())."""
    with db() as conn:
        cur = conn.cursor()
        cur.execute(PRODUCT_SELECT + " ORDER BY RAND() LIMIT %s", (limit,))
        rows = cur.fetchall()
    return [_row_to_product(r) for r in rows]
