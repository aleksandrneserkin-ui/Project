# -*- coding: utf-8 -*-
"""Проверка матрицы доступа нового API проекта (этап 1).

MySQL в песочнице нет, поэтому слой БД замокан: проверяется ЛОГИКА
доступа (401/403/200/201 и user_id из сессии), а не SQL.
Запуск:  python3 tests/test_access_matrix.py   (из корня проекта)
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pyscripts"))

from flask import Flask, session as flask_session  # noqa: E402

import admin  # noqa: E402
import api  # noqa: E402
import auth  # noqa: E402

# ------------------------- Моки пользователей -------------------------

USERS = {
    "admin@example.com": {
        "id": 1, "id_user": 1, "email": "admin@example.com", "password": "x",
        "name": "Админ", "role": "admin", "role_id": 2, "name_role": "admin",
        "about": "", "city": "", "job": "", "language_id": 1,
        "language": "Русский", "created_at": "2026-01-01",
    },
    "user@example.com": {
        "id": 2, "id_user": 2, "email": "user@example.com", "password": "x",
        "name": "Юзер", "role": "user", "role_id": 1, "name_role": "user",
        "about": "", "city": "", "job": "", "language_id": 1,
        "language": "Русский", "created_at": "2026-01-01",
    },
}

# чем отвечать на тот или иной SQL (по ключевым подстрокам)
Q_ONE_MAP = {
    "SELECT 1 AS one": None,
    "FROM role WHERE name_role = 'user'": {"id_role": 1},
    "FROM role WHERE id_role": {"id_role": 1},
    "SELECT id_role, name_role FROM role": {"id_role": 1, "name_role": "user"},
    "FROM author WHERE id_author": {"id_author": 1},
    "SELECT id_user FROM `user` WHERE id_user": {"id_user": 2},
    "SELECT id_products, price FROM products": {"id_products": 1, "price": 10},
    "SELECT id_products FROM products": {"id_products": 1},
    "SELECT user_id FROM orders": {"user_id": 7, "id_orders": 5},   # чужой заказ (user_id=7)
    "SELECT id_orders FROM orders": {"id_orders": 1},
    "WHERE o.id_orders": {"id_orders": 5, "user_id": 7, "total": 10, "status": "new",
                          "create_at": "2026-01-01", "user_name": "Юзер", "items_count": 1},
    "SELECT id_comments, user_id FROM comments": {"id_comments": 10, "user_id": 2},
    "SELECT popularity FROM products": {"popularity": 1},
    "SELECT COUNT(*) AS n FROM products": {"n": 5},
    "WHERE p.id_products": {"id_products": 1, "title": "Схема", "price": 10,
                            "description": "", "popularity": 1, "created_at": "2026-01-01",
                            "tag_id": 1, "author_id": 1, "name_tag": "материал",
                            "author_name": "Юзер"},
    "WHERE u.id_user": dict(USERS["user@example.com"]),
}

Q_EXEC_LOG = []


def make_q_one():
    def q_one(sql, args=()):
        for key, val in Q_ONE_MAP.items():
            if key in sql:
                return val
        raise AssertionError(f"q_one: нет мока для SQL: {sql[:120]!r}")
    return q_one


def make_q_all():
    def q_all(sql, args=()):
        if "u.id_user" in sql:            # список пользователей
            return [dict(USERS["user@example.com"])]
        return [{"ok": True}]
    return q_all


def make_q_exec(name):
    def q_exec(sql, args=()):
        Q_EXEC_LOG.append((name, sql, args))
        return 1
    return q_exec


api.q_one, api.q_all, api.q_exec = make_q_one(), make_q_all(), make_q_exec("api")
admin.q_one, admin.q_all, admin.q_exec = make_q_one(), make_q_all(), make_q_exec("admin")
auth.find_user_by_email = lambda email: USERS.get((email or "").lower())

# ------------------------- Приложение -------------------------

app = Flask(__name__)
app.secret_key = "test-key"
app.register_blueprint(api.api_bp)
app.register_blueprint(admin.admin_bp)

PASS, FAIL = [], []


def check(name, status, expected):
    ok = status in expected if isinstance(expected, (tuple, list)) else status == expected
    (PASS if ok else FAIL).append((name, status, expected))
    print(f"  [{'OK ' if ok else 'FAIL'}] {name}: {status} (ожидалось {expected})")


def login_as(client, email):
    with client.session_transaction() as s:
        s["user_email"] = email


anon = app.test_client()
user_c = app.test_client()
admin_c = app.test_client()
login_as(user_c, "user@example.com")
login_as(admin_c, "admin@example.com")

print("== Аноним: всё закрытое -> 401 ==")
check("GET /api/users", anon.get("/api/users").status_code, 401)
check("POST /api/roles", anon.post("/api/roles", json={"name_role": "x"}).status_code, 401)
check("POST /api/languages", anon.post("/api/languages", json={"languages": "x"}).status_code, 401)
check("POST /api/tags", anon.post("/api/tags", json={"name_tag": "x"}).status_code, 401)
check("POST /api/users", anon.post("/api/users", json={}).status_code, 401)
check("GET /api/users/2", anon.get("/api/users/2").status_code, 401)
check("PUT /api/users/2 (смена role_id)", anon.put("/api/users/2", json={"role_id": 2}).status_code, 401)
check("DELETE /api/users/2", anon.delete("/api/users/2").status_code, 401)
check("POST /api/authors", anon.post("/api/authors", json={"user_id": 2}).status_code, 401)
check("POST /api/products", anon.post("/api/products", json={}).status_code, 401)
check("PUT /api/products/1", anon.put("/api/products/1", json={}).status_code, 401)
check("DELETE /api/products/1", anon.delete("/api/products/1").status_code, 401)
check("POST /api/materials", anon.post("/api/materials", json={}).status_code, 401)
check("POST /api/product-materials", anon.post("/api/product-materials", json={}).status_code, 401)
check("PUT /api/orders/1/status", anon.put("/api/orders/1/status", json={"status": "paid"}).status_code, 401)
check("DELETE /api/orders/1", anon.delete("/api/orders/1").status_code, 401)
check("GET /api/users/2/favorites", anon.get("/api/users/2/favorites").status_code, 401)
check("POST /api/favorites", anon.post("/api/favorites", json={"user_id": 2, "product_id": 1}).status_code, 401)
check("POST /api/comments", anon.post("/api/comments", json={"user_id": 2, "product_id": 1, "text": "t"}).status_code, 401)
check("POST /api/orders", anon.post("/api/orders", json={"user_id": 2, "items": [1]}).status_code, 401)
check("GET /api/orders/5", anon.get("/api/orders/5").status_code, 401)

print("== Аноним: открытое доступно ==")
check("GET /api/roles (открыт)", anon.get("/api/roles").status_code, 200)
check("GET /api/products", anon.get("/api/products").status_code, 200)
check("GET /api/products/1", anon.get("/api/products/1").status_code, 200)
check("GET /api/products/1/comments", anon.get("/api/products/1/comments").status_code, 200)
check("POST /api/products/1/popularity", anon.post("/api/products/1/popularity").status_code, 200)

print("== Аноним: регистрация (шаги 1–6) ==")
r = anon.post("/api/register", json={"name": "Иван", "email": "ivan@mail.ru", "password": "123456"})
check("POST /api/register -> 201", r.status_code, 201)

print("== user: админ-маршруты -> 403 ==")
check("GET /api/users (список с email)", user_c.get("/api/users").status_code, 403)
check("POST /api/roles", user_c.post("/api/roles", json={"name_role": "x"}).status_code, 403)
check("POST /api/users", user_c.post("/api/users", json={}).status_code, 403)
check("GET /api/users/2 (сам себе)", user_c.get("/api/users/2").status_code, 200)
check("GET /api/users/1 (чужой)", user_c.get("/api/users/1").status_code, 403)
check("PUT /api/users/1 (попытка стать админом)", user_c.put("/api/users/1", json={"role_id": 2}).status_code, 403)
check("DELETE /api/users/1", user_c.delete("/api/users/1").status_code, 403)
check("POST /api/products", user_c.post("/api/products", json={"title": "x", "author_id": 1}).status_code, 403)
check("DELETE /api/products/1", user_c.delete("/api/products/1").status_code, 403)
check("PUT /api/orders/1/status", user_c.put("/api/orders/1/status", json={"status": "paid"}).status_code, 403)
check("DELETE /api/orders/1", user_c.delete("/api/orders/1").status_code, 403)
check("POST /api/authors", user_c.post("/api/authors", json={"user_id": 2}).status_code, 403)
check("GET /api/users/1/favorites (чужое избранное)", user_c.get("/api/users/1/favorites").status_code, 403)
check("DELETE /api/favorites/1/3 (чужое избранное)", user_c.delete("/api/favorites/1/3").status_code, 403)

print("== user: свои данные доступны, user_id берётся из сессии ==")
Q_ONE_MAP["SELECT user_id FROM orders"] = {"user_id": 2, "id_orders": 5}  # свой заказ
Q_ONE_MAP["WHERE o.id_orders"] = {"id_orders": 5, "user_id": 2, "total": 10, "status": "new",
                                  "create_at": "2026-01-01", "user_name": "Юзер", "items_count": 1}
check("GET /api/users/2/favorites (свои)", user_c.get("/api/users/2/favorites").status_code, 200)
check("GET /api/users/2/orders (свои)", user_c.get("/api/users/2/orders").status_code, 200)
check("GET /api/orders/5 (свой заказ)", user_c.get("/api/orders/5").status_code, 200)
check("GET /api/orders/5/items (свой заказ)", user_c.get("/api/orders/5/items").status_code, 200)

Q_EXEC_LOG.clear()
r = user_c.post("/api/favorites", json={"user_id": 99, "product_id": 3})
used = next((a for n, s, a in Q_EXEC_LOG if "favorites" in s), None)
check("POST /api/favorites -> 201", r.status_code, 201)
check("favorites: user_id из сессии (2), а не 99 из тела", used[0], 2)

Q_EXEC_LOG.clear()
r = user_c.post("/api/comments", json={"user_id": 99, "product_id": 1, "text": "привет"})
used = next((a for n, s, a in Q_EXEC_LOG if "comments" in s), None)
check("POST /api/comments -> 201", r.status_code, 201)
check("comments: user_id из сессии (2), а не 99 из тела", used[0], 2)

Q_EXEC_LOG.clear()
r = user_c.post("/api/orders", json={"user_id": 99, "items": [1]})
used = next((a for n, s, a in Q_EXEC_LOG if "INSERT INTO orders" in s), None)
check("POST /api/orders -> 201", r.status_code, 201)
check("orders: user_id из сессии (2), а не 99 из тела", used[0], 2)

Q_ONE_MAP["SELECT id_comments, user_id FROM comments"] = {"id_comments": 10, "user_id": 2}
check("DELETE /api/comments/10 (свой комментарий)", user_c.delete("/api/comments/10").status_code, 200)
Q_ONE_MAP["SELECT id_comments, user_id FROM comments"] = {"id_comments": 11, "user_id": 7}
check("DELETE /api/comments/11 (чужой комментарий)", user_c.delete("/api/comments/11").status_code, 403)

print("== admin: всё доступно ==")
check("GET /api/users", admin_c.get("/api/users").status_code, 200)
check("POST /api/roles", admin_c.post("/api/roles", json={"name_role": "новая"}).status_code, 201)
check("POST /api/languages", admin_c.post("/api/languages", json={"languages": "Latin"}).status_code, 201)
check("POST /api/tags", admin_c.post("/api/tags", json={"name_tag": "новый"}).status_code, 201)
check("POST /api/users (создание)", admin_c.post("/api/users", json={"email": "new@x.ru", "password": "123456"}).status_code, 201)
check("PUT /api/users/2 (смена role_id)", admin_c.put("/api/users/2", json={"role_id": 1}).status_code, 200)
check("DELETE /api/users/2", admin_c.delete("/api/users/2").status_code, 200)
check("POST /api/authors", admin_c.post("/api/authors", json={"user_id": 5}).status_code, 201)
check("POST /api/products", admin_c.post("/api/products", json={"title": "Новая схема", "author_id": 1}).status_code, 201)
check("PUT /api/products/1", admin_c.put("/api/products/1", json={"price": 200}).status_code, 200)
check("DELETE /api/products/1", admin_c.delete("/api/products/1").status_code, 200)
check("POST /api/materials", admin_c.post("/api/materials", json={"name_material": "Мулине"}).status_code, 201)
check("POST /api/product-materials", admin_c.post("/api/product-materials", json={"product_id": 1, "material_id": 1}).status_code, 201)
check("PUT /api/orders/1/status", admin_c.put("/api/orders/1/status", json={"status": "paid"}).status_code, 200)
check("DELETE /api/orders/1", admin_c.delete("/api/orders/1").status_code, 200)
check("GET /api/users/1/favorites (чужое — admin можно)", admin_c.get("/api/users/1/favorites").status_code, 200)

Q_ONE_MAP["SELECT user_id FROM orders"] = {"user_id": 7, "id_orders": 5}
Q_ONE_MAP["WHERE o.id_orders"] = {"id_orders": 5, "user_id": 7, "total": 10, "status": "new",
                                  "create_at": "2026-01-01", "user_name": "Юзер", "items_count": 1}
check("GET /api/orders/5 (чужой заказ — admin можно)", admin_c.get("/api/orders/5").status_code, 200)
check("GET /api/orders/5/items (чужой заказ — admin можно)", admin_c.get("/api/orders/5/items").status_code, 200)
check("POST /api/orders/5/items (чужой заказ — admin можно)", admin_c.post("/api/orders/5/items", json={"product_id": 1}).status_code, 201)

Q_EXEC_LOG.clear()
admin_c.post("/api/favorites", json={"user_id": 5, "product_id": 1})
used = next((a for n, s, a in Q_EXEC_LOG if "favorites" in s), None)
check("POST /api/favorites: admin указал user_id=5 — используется 5", used[0], 5)

print("== config.py: секреты из .env ==")
import config
check("config: DB_PASSWORD из .env (не пуст)", bool(config.DB_PASSWORD), True)
check("config: SECRET_KEY из .env (не пуст)", bool(config.SECRET_KEY), True)
check("config: FLASK_DEBUG=False", config.FLASK_DEBUG, False)

print()
print(f"ИТОГО: passed={len(PASS)}, failed={len(FAIL)}")
if FAIL:
    print("ПРОВАЛЕННЫЕ:")
    for name, got, exp in FAIL:
        print(f"  - {name}: получено {got}, ожидалось {exp}")
    sys.exit(1)
print("МАТРИЦА ДОСТУПА: ВСЕ ПРОВЕРКИ ПРОЙДЕНЫ")
