"""
Flask-сервер сайта: страницы, сессии, лента схем.

ВСЕ запросы к данным идут во ВНЕШНИЙ MySQL (база shop_db), старая
SQLite (data/app.db) больше не используется:

    server.py ──> api.py       (REST ко ВСЕМ таблицам БД,
        │    │                  включая POST /api/register)
        │    └─> admin.py     (админ-маршруты, только роль admin)
        │    └─> auth.py      (сессии, роли, декораторы доступа)
        └─────> database.py   (лента, сессии, профиль +
                                единое подключение к MySQL)

СОЕДИНЕНИЕ ДВУХ ФАЙЛОВ: server.py подключает api.py и admin.py как
Blueprint-ы (см. app.register_blueprint ниже) — маршруты из api.py
и admin.py отвечают на том же адресе и порте, что и сайт. Отдельный
сервер для API запускать не нужно.

НАСТРОЙКИ И СЕКРЕТЫ: config.py читает .env из корня проекта (шаблон —
.env.example). Секретный ключ сессий SECRET_KEY обязателен: без него
в debug-режиме ключ генерируется временно (сессии слетают при рестарте),
а без debug сервер откажется стартовать.
"""

import secrets as _secrets

from flask import Flask, request, jsonify, session, send_from_directory, abort
from werkzeug.security import check_password_hash
from pathlib import Path

from config import FLASK_DEBUG, HOST, PORT, SECRET_KEY
from database import (
    init_db,
    find_user_by_email,
    update_user,
    list_products,
    count_products,
    popular_products,
)

BASE_DIR = Path(__file__).resolve().parent.parent

app = Flask(__name__, static_folder=None)

# ------- Секретный ключ сессий: только из .env / окружения -------
if SECRET_KEY:
    app.secret_key = SECRET_KEY
elif FLASK_DEBUG:
    # Разработка без .env: временный ключ (сессии слетают при рестарте).
    app.secret_key = _secrets.token_hex(32)
    print("[server] ВНИМАНИЕ: SECRET_KEY не задан — использую временный ключ "
          "(сессии будут слетать при перезапуске). Задайте SECRET_KEY в .env.")
else:
    raise RuntimeError(
        "SECRET_KEY не задан. Скопируйте .env.example в .env, задайте "
        "SECRET_KEY (python -c \"import secrets; print(secrets.token_hex(32))\") "
        "и пароль MySQL, затем запустите сервер снова."
    )

app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_HTTPONLY"] = True

# ------- СОЕДИНЕНИЕ с api.py и admin.py (остальные файлы проекта) -------
# Публичные и пользовательские маршруты REST-API ко всем 12 таблицам БД
# определены в api.py, админ-маршруты (роль admin) — в admin.py;
# оба подключаются сюда Blueprint-ами:
from api import api_bp
from admin import admin_bp

app.register_blueprint(api_bp)
app.register_blueprint(admin_bp)

# Связь с внешним MySQL и справочники — проверяется до первого запроса.
init_db()


# ---------------------- Хелперы ----------------------

def public_user(user: dict) -> dict:
    return {
        "id":    user.get("id"),
        "email": user["email"],
        "name":  user.get("name", ""),
        "role":  user.get("role", "user"),
        "about": user.get("about", ""),
        "city":  user.get("city", ""),
        "job":   user.get("job", ""),
    }

# ------------------------------ API ------------------------------
# Регистрация (POST /api/register) — в api.py (шаги сценария 1–6):
# после ответа 201 фронтенд сам переводит форму на вкладку «Вход»
# с уведомлением (scripts/script.js и scripts/profile.js).
# Вход/выход/профиль — здесь, на сессиях сайта.


@app.post("/api/login")
def api_login():
    data = request.get_json(silent=True) or {}
    email    = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""

    if not email or not password:
        return jsonify(error="Заполните все поля"), 400

    user = find_user_by_email(email)
    if not user or not check_password_hash(user.get("password", ""), password):
        return jsonify(error="Неверный email или пароль"), 401

    session["user_email"] = user["email"]
    return jsonify(user=public_user(user))


@app.post("/api/logout")
def api_logout():
    session.pop("user_email", None)
    return jsonify(ok=True)


@app.get("/api/me")
def api_me():
    email = session.get("user_email")
    if not email:
        return jsonify(error="Не авторизован"), 401

    user = find_user_by_email(email)
    if not user:
        session.pop("user_email", None)
        return jsonify(error="Не авторизован"), 401

    return jsonify(user=public_user(user))


ALLOWED_PROFILE_FIELDS = {"name", "about", "city", "job"}


@app.put("/api/profile")
def api_update_profile():
    email = session.get("user_email")
    if not email:
        return jsonify(error="Не авторизован"), 401

    data = request.get_json(silent=True) or {}
    payload = {k: v for k, v in data.items() if k in ALLOWED_PROFILE_FIELDS}

    user = update_user(email, payload)
    if not user:
        session.pop("user_email", None)
        return jsonify(error="Не авторизован"), 401

    return jsonify(user=public_user(user))


# --------------------------- Лента ---------------------------

@app.get("/api/feed")
def api_feed():
    """Постраничная выдача ленты. ?offset=0&limit=8"""
    try:
        offset = max(0, int(request.args.get("offset", 0)))
        limit  = max(1, min(50, int(request.args.get("limit", 8))))
    except (TypeError, ValueError):
        return jsonify(error="Некорректные параметры"), 400

    items = list_products(offset=offset, limit=limit)
    total = count_products()

    return jsonify(
        items=items,
        total=total,
        offset=offset,
        limit=limit,
        has_more=(offset + limit) < total,
    )


@app.get("/api/feed/popular")
def api_feed_popular():
    """Случайные ячейки ленты. ?limit=4"""
    try:
        limit = max(1, min(20, int(request.args.get("limit", 4))))
    except (TypeError, ValueError):
        return jsonify(error="Некорректные параметры"), 400

    return jsonify(items=popular_products(limit))


# ------------------------------ Статика ------------------------------

@app.get("/")
def index():
    return send_from_directory(BASE_DIR, "index.html")


# Каталоги и файлы, разрешённые к отдаче как статика.
# Всё остальное (pyscripts/ с исходниками, .venv и пр.) наружу не отдаётся.
# Вход/регистрация — НЕ отдельные страницы, а модальное окно на самих
# страницах сайта и гостевая карточка на profile.html (см. script.js/profile.js).
PUBLIC_DIRS       = {"styles", "scripts", "imgs", "schemas"}
PUBLIC_ROOT_FILES = {"index.html", "feed.html", "profile.html", "placeholder.html"}


@app.get("/<path:filename>")
def static_files(filename):
    parts = Path(filename).parts

    # HTML-страницы в корне проекта
    if len(parts) == 1 and parts[0] in PUBLIC_ROOT_FILES:
        return send_from_directory(BASE_DIR, parts[0])

    # Файлы внутри публичных каталогов: styles/, scripts/, imgs/, schemas/
    if parts and parts[0] in PUBLIC_DIRS and len(parts) >= 2:
        if any(p.startswith(".") for p in parts[1:]):
            abort(404)  # скрытые файлы не отдаём
        return send_from_directory(BASE_DIR / parts[0], Path(*parts[1:]))

    abort(404)


if __name__ == "__main__":
    # debug управляется переменной FLASK_DEBUG в .env (по умолчанию выключен):
    # отладчик Werkzeug при доступе извне даёт выполнение кода, поэтому в
    # «боевом» запуске он всегда отключён.
    app.run(host=HOST, port=PORT, debug=FLASK_DEBUG)