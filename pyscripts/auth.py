"""auth.py — аутентификация и авторизация сайта.

Как работает:
  • Вход кладёт в сессию email пользователя (server.py: POST /api/login,
    api.py: POST /api/register). Больше в сессии ничего не хранится.
  • current_user() восстанавливает пользователя из сессии запросом в БД —
    роль/права всегда актуальны (смена роли применяется сразу).
  • Декораторы login_required и admin_required защищают маршруты api.py
    и admin.py. Декоратор передаёт пользователя первым аргументом:

        @admin_bp.post("/api/products")
        @admin_required
        def products_create(user, ...): ...

    Неавторизованным — 401 {"error": ...}, вошедшим без прав admin — 403.

Роль хранится нормализованно (FK role_id -> справочник role), поэтому
current_user() работает со строкой name_role ("admin" / "user" / ...),
как её отдаёт database.find_user_by_email().
"""

from functools import wraps

from flask import jsonify, session

from database import find_user_by_email

# ------------------------- Текущий пользователь -------------------------

def current_user() -> dict | None:
    """Пользователь из сессии (или None). Роль — строкой name_role."""
    email = session.get("user_email")
    if not email:
        return None
    user = find_user_by_email(email)
    if not user:
        # сессия указывает на удалённого пользователя — чистим её
        session.pop("user_email", None)
        return None
    return user


def is_admin(user: dict | None) -> bool:
    return bool(user) and user.get("role") == "admin"


def _deny_admin():
    return jsonify(error="Нужны права администратора"), 403


# ---------------------------- Декораторы ----------------------------

def login_required(fn):
    """Маршрут только для вошедших. Декоратор подставляет user 1-м аргументом."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify(error="Требуется вход (нет сессии)"), 401
        return fn(user, *args, **kwargs)
    return wrapper


def admin_required(fn):
    """Маршрут только для роли admin. user подставляется 1-м аргументом."""
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            return jsonify(error="Требуется вход (нет сессии)"), 401
        if not is_admin(user):
            return _deny_admin()
        return fn(user, *args, **kwargs)
    return wrapper


# ------------------------- Проверки владельца -------------------------

def is_owner_or_admin(user: dict | None, owner_id) -> bool:
    """Владелец записи (user_id) или admin — для избранного, комментариев,
    заказов. owner_id может быть строкой/Decimal из MySQL — сравниваем
    приведением к int, если возможно."""
    if not user:
        return False
    if is_admin(user):
        return True
    try:
        return user.get("id") is not None and int(user["id"]) == int(owner_id)
    except (TypeError, ValueError):
        return False
