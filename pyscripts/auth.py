"""
auth.py — проверка прав доступа к API (отдельный файл «для работы админа»).

Здесь живёт ВСЯ логика «кто есть кто» в проекте:

    сессия сайта (cookie, ставится /api/login и /api/register)
        -> current_user()      — текущий пользователь или None (гость)
        -> is_admin()          — роль 'admin' из справочника role
        -> is_owner_or_admin() — владелец записи ИЛИ администратор
        -> @login_required     — маршрут только для авторизованных
        -> @admin_required     — маршрут только для администраторов

Как это работает: server.py подключает api.py как Blueprint, а маршруты
api.py помечаются декораторами из этого файла:

    @api_bp.post("/api/roles")
    @admin_required                 # <-- создавать роли может только админ
    def roles_create():
        ...

Коды ответов:
    401 Unauthorized — гость на защищённом маршруте (нужно войти);
    403 Forbidden    — вошёл, но прав не хватает (например, не админ).

Важно про user_id: он ВСЕГДА берётся из сессии (current_user), а не из
тела запроса. Иначе любой посетитель мог бы действовать от имени другого
пользователя — добавлять товары в чужое избранное, создавать чужие
заказы и комментарии (уязвимость IDOR, Insecure Direct Object Reference).
"""

from functools import wraps

from flask import g, jsonify, session

from database import find_user_by_email


def current_user():
    """Пользователь текущей сессии сайта (или None для гостя).

    Результат кешируется на время запроса (flask.g), поэтому сколько бы
    раз за запрос ни вызывался current_user(), к базе будет ровно одно
    обращение.
    """
    if "user" in g:
        return g.user

    email = session.get("user_email")
    user = find_user_by_email(email) if email else None
    g.user = user
    return user


def is_admin(user) -> bool:
    """Администратор — пользователь с ролью 'admin' из справочника role."""
    return bool(user) and user.get("role") == "admin"


def is_owner_or_admin(user, owner_id) -> bool:
    """Владелец записи (owner_id) или администратор.

    Используется для личных данных — избранное, заказы, комментарии:
    читать и менять их может тот, кому они принадлежат, либо админ.
    """
    if not user:
        return False
    return user["id"] == owner_id or is_admin(user)


def login_required(view):
    """Декоратор: маршрут доступен только авторизованному пользователю.

    Гость получает 401 с JSON-ошибкой (фронтенд по 401 открывает форму
    входа), авторизованный — попадает в обычный обработчик.
    """
    @wraps(view)
    def wrapper(*args, **kwargs):
        if current_user() is None:
            return jsonify(error="Требуется авторизация"), 401
        return view(*args, **kwargs)

    wrapper.__access__ = "login"   # пометка для инвентаризации/тестов маршрутов
    return wrapper


def admin_required(view):
    """Декоратор: маршрут доступен только администратору (роль 'admin').

    Гость получает 401 (сначала войти), авторизованный не-админ — 403.
    """
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if user is None:
            return jsonify(error="Требуется авторизация"), 401
        if not is_admin(user):
            return jsonify(error="Нужны права администратора"), 403
        return view(*args, **kwargs)

    wrapper.__access__ = "admin"   # пометка для инвентаризации/тестов маршрутов
    return wrapper
