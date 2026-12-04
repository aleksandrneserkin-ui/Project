"""ЕДИНАЯ точка конфигурации проекта (секреты живут в .env, не в коде).

Модуль читает файл .env из корня проекта и отдаёт настройки остальным
частям приложения (database.py, server.py, api.py, seed_data.py).
Порядок приоритетов: переменная окружения -> .env -> значение по умолчанию.

Файл .env в git НЕ попадает (см. .gitignore). Шаблон с описанием всех
переменных — в .env.example в корне проекта:

    cp .env.example .env    # затем заполнить пароль и ключ сессий
"""

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent   # корень проекта

# .env лежит в корне проекта; load_dotenv не перезаписывает переменные,
# уже заданные в окружении — их приоритет выше.
load_dotenv(BASE_DIR / ".env")


# ------------------------- Подключение к MySQL -------------------------

DB_HOST     = os.environ.get("DB_HOST", "127.0.0.1")
DB_PORT     = int(os.environ.get("DB_PORT", "3306"))
DB_USER     = os.environ.get("DB_USER", "root")
DB_PASSWORD = os.environ.get("DB_PASSWORD", "")   # НЕ хранится в коде
DB_NAME     = os.environ.get("DB_NAME", "shop_db")

# ----------------------------- Сервер сайта -----------------------------

HOST        = os.environ.get("HOST", "127.0.0.1")
PORT        = int(os.environ.get("PORT", "3000"))

# Секретный ключ сессий: задать в .env (см. .env.example). Для разработки
# без .env server.py сгенерирует временный ключ и напечатает предупреждение.
SECRET_KEY  = os.environ.get("SECRET_KEY", "")

# Отладка: FLASK_DEBUG=1 включает debug-режим Werkzeug (только для разработки!)
FLASK_DEBUG = os.environ.get("FLASK_DEBUG", "0").lower() in ("1", "true", "yes")

# Автономный запуск api.py (без сайта)
API_PORT    = int(os.environ.get("API_PORT", "5000"))
