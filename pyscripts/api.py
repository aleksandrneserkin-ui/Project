"""
api.py — REST-интерфейс ко ВСЕМ таблицам внешней базы shop_db (MySQL).

Схема БД (12 таблиц, база shop_db):
  role, language, user, tag, author, products, orders, order_items,
  favorites, comments, materials, product_materials

СОЕДИНЕНИЕ С server.py (два отдельных файла, работают вместе):
    server.py сам подключает этот файл одной строкой

        from api import api_bp
        app.register_blueprint(api_bp)

    после этого все маршруты ниже отвечают на том же адресе и порте,
    что и сайт (http://127.0.0.1:3000), отдельный сервер запускать
    не нужно. Настройки подключения к MySQL берутся из database.py
    (единая точка: хост, порт, логин, пароль, имя базы).

Автономный режим (не обязателен):   python api.py -> http://127.0.0.1:5000

Регистрация — составляющая самого сайта: форма «Регистрация» открывается
в модальном окне на страницах index/feed/placeholder и в гостевой карточке
на profile.html (обработчики — scripts/script.js и scripts/profile.js).
После 201 фронтенд сам переводит пользователя к форме входа с уведомлением.
Бэкенд сценария: POST /api/register (раздел «РЕГИСТРАЦИЯ» ниже).

Наполнение базы данными:  python seed_data.py

ПРАВА ДОСТУПА (декораторы из auth.py — отдельного файла прав):
  гость            — чтение каталога/ленты/комментариев, /api/register,
                     /api/users/login; на защищённых маршрутах — 401
  авторизованный   — + создание товаров/материалов/авторов, свои избранное,
                     комментарии и заказы (user_id ТОЛЬКО из сессии — иначе IDOR);
                     чужие личные данные — 403
  админ (роль admin из справочника role)
                   — + создание role/language/tag, управление /api/users,
                     смена статуса и удаление заказов
"""

import os
import re

import pymysql
import pymysql.err
from flask import Blueprint, g, jsonify, request, session

# ------------------- Настройки подключения (из database.py) ----------------
# Хост/порт/логин/пароль/имя базы заданы ОДИН раз в database.py —
# этот файл всегда подключается через него.

from auth import admin_required, current_user, is_owner_or_admin, login_required
from database import DB_NAME, get_connection

API_PORT = int(os.environ.get("API_PORT", "5000"))

api_bp = Blueprint("api", __name__)

# Статусы заказа (см. комментарий к колонке orders.status)
ORDER_STATUSES = {"new", "paid", "shipped", "completed", "cancelled"}

EMAIL_RE = re.compile(
    r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?)+$"
)

# ------------------------------ Подключение --------------------------------

def get_db():
    """Соединение с MySQL на время запроса.
    Само подключение (хост, порт, логин, пароль, база) берётся из
    database.py — единый источник настроек для всего проекта."""
    if "db" not in g:
        g.db = get_connection()
    return g.db


# CORS-заголовки «Access-Control-Allow-Origin: *» убраны: API и сайт работают
# на одном адресе (Blueprint подключён в server.py), поэтому заголовки не нужны,
# а «*» позволял любому стороннему сайту слать запросы к API от имени посетителя.


@api_bp.teardown_request
def _close_db(exc):
    """Коммит при успехе, откат при ошибке — по аналогии с database.py."""
    db = g.pop("db", None)
    if db is not None:
        try:
            if exc is None:
                db.commit()
            else:
                db.rollback()
        finally:
            db.close()

# ------------------------------- Хелперы -----------------------------------

def q_all(sql, args=()):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def q_one(sql, args=()):
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchone()


def q_exec(sql, args=()):
    """INSERT/UPDATE/DELETE: возвращает lastrowid или количество строк."""
    with get_db().cursor() as cur:
        cur.execute(sql, args)
        return cur.lastrowid if cur.lastrowid else cur.rowcount


def bad(msg, code=400):
    return jsonify(error=msg), code


class BadReq(Exception):
    """Некорректный параметр — прерывает обработку с 400."""
    def __init__(self, msg):
        self.msg = msg


@api_bp.errorhandler(BadReq)
def _badreq(e):
    return jsonify(error=e.msg), 400


def as_int(value, field):
    try:
        return int(value)
    except (TypeError, ValueError):
        raise BadReq(f"Поле '{field}' должно быть числом")


def body():
    return request.get_json(silent=True) or {}


def hash_password(raw):
    from werkzeug.security import generate_password_hash
    return generate_password_hash(raw)


def check_password(raw, hashed):
    try:
        from werkzeug.security import check_password_hash
        return check_password_hash(hashed, raw)
    except Exception:
        return False


def public_user(row):
    """Пользователь без пароля + названия роли/языка.

    Ключи на два клиента сразу:
      id_user / role_id / name_role — «сырые» поля таблиц (для API);
      id / role / about            — формат сайта (script.js, profile.js).
    """
    if not row:
        return None
    role = row.get("name_role")
    return {
        "id_user": row["id_user"], "id": row["id_user"],
        "email": row["email"],
        "name": row["name"], "role_id": row["role_id"],
        "name_role": role, "role": role or "user",
        "about": row.get("about") or "",
        "city": row.get("city") or "", "job": row.get("job") or "",
        "language_id": row.get("language_id"),
        "language": row.get("language"),
        "created_at": str(row.get("created_at") or ""),
    }


USER_SELECT = """
SELECT u.*, r.name_role, l.languages AS language
FROM `user` u
LEFT JOIN role     r ON r.id_role     = u.role_id
LEFT JOIN language l ON l.id_language = u.language_id
"""

PRODUCT_SELECT = """
SELECT p.id_products, p.title, p.description, p.price, p.popularity,
       p.created_at, p.tag_id, p.author_id,
       t.name_tag, u.name AS author_name
FROM products p
LEFT JOIN tag    t ON t.id_tag    = p.tag_id
LEFT JOIN author a ON a.id_author = p.author_id
LEFT JOIN `user` u ON u.id_user    = a.user_id
"""

def recalc_order_total(order_id):
    """Сумма заказа = сумма цен позиций (вызывается после изменений)."""
    q_exec(
        "UPDATE orders SET total = "
        "  (SELECT COALESCE(SUM(price), 0) FROM order_items WHERE order_id = %s) "
        "WHERE id_orders = %s",
        (order_id, order_id),
    )

# ---------------------- Ошибки целостности БД ------------------------------

@api_bp.errorhandler(pymysql.err.IntegrityError)
def _integrity_error(e):
    code = e.args[0] if e.args else 0
    if code == 1062:
        return bad("Такая запись уже существует (нарушение уникальности)", 409)
    if code in (1451, 1452):
        return bad("Нарушение связи: связанная запись отсутствует или "
                   "используется в других таблицах", 400)
    return bad(f"Ошибка целостности БД: {e}", 400)

# ============================ СПРАВОЧНИКИ ==================================

# ------------------------------- role --------------------------------------

@api_bp.get("/api/roles")
def roles_list():
    return jsonify(items=q_all("SELECT * FROM role ORDER BY id_role"))


@api_bp.post("/api/roles")
@admin_required
def roles_create():
    name = (body().get("name_role") or "").strip()
    if not name:
        return bad("Заполните name_role")
    new_id = q_exec("INSERT INTO role (name_role) VALUES (%s)", (name,))
    return jsonify(id_role=new_id, name_role=name), 201

# ----------------------------- language ------------------------------------

@api_bp.get("/api/languages")
def languages_list():
    return jsonify(items=q_all("SELECT * FROM language ORDER BY id_language"))


@api_bp.post("/api/languages")
@admin_required
def languages_create():
    name = (body().get("languages") or "").strip()
    if not name:
        return bad("Заполните languages")
    new_id = q_exec("INSERT INTO language (languages) VALUES (%s)", (name,))
    return jsonify(id_language=new_id, languages=name), 201

# ------------------------------- tag ---------------------------------------

@api_bp.get("/api/tags")
def tags_list():
    return jsonify(items=q_all("SELECT * FROM tag ORDER BY id_tag"))


@api_bp.post("/api/tags")
@admin_required
def tags_create():
    name = (body().get("name_tag") or "").strip()
    if not name:
        return bad("Заполните name_tag")
    new_id = q_exec("INSERT INTO tag (name_tag) VALUES (%s)", (name,))
    return jsonify(id_tag=new_id, name_tag=name), 201

# ============================ ПОЛЬЗОВАТЕЛИ =================================

@api_bp.get("/api/users")
@admin_required
def users_list():
    rows = q_all(USER_SELECT + " ORDER BY u.id_user")
    return jsonify(items=[public_user(r) for r in rows])


@api_bp.get("/api/users/<int:uid>")
@login_required
def users_get(uid):
    row = q_one(USER_SELECT + " WHERE u.id_user = %s", (uid,))
    if not row:
        return bad("Пользователь не найден", 404)
    return jsonify(public_user(row))


@api_bp.post("/api/users")
@admin_required
def users_create():
    data = body()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return bad("Нужны email и password")
    if not EMAIL_RE.match(email):
        return bad("Некорректный email")
    if find_user_by_email(email):
        return bad("Пользователь с таким email уже существует", 409)

    # роль по умолчанию — 'user' из справочника
    if data.get("role_id"):
        role_id = data["role_id"]
    else:
        r = q_one("SELECT id_role FROM role WHERE name_role = 'user' LIMIT 1")
        if not r:
            return bad("Справочник ролей пуст — сначала запустите seed_data.py")
        role_id = r["id_role"]
    lang_id = data.get("language_id")
    new_id = q_exec(
        "INSERT INTO `user` (email, password, name, role_id, city, job, language_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (email, hash_password(password), (data.get("name") or "").strip(),
         role_id, (data.get("city") or "").strip(), (data.get("job") or "").strip(),
         lang_id),
    )
    row = q_one(USER_SELECT + " WHERE u.id_user = %s", (new_id,))
    return jsonify(public_user(row)), 201


def find_user_by_email(email):
    return q_one(USER_SELECT + " WHERE u.email = %s LIMIT 1",
                 ((email or "").strip().lower(),))


@api_bp.post("/api/users/login")
def users_login():
    data = body()
    row = find_user_by_email(data.get("email"))
    if not row or not check_password(data.get("password") or "", row["password"]):
        return bad("Неверный email или пароль", 401)
    return jsonify(user=public_user(row))


# ===================== РЕГИСТРАЦИЯ (сценарий из задания) ====================
#
# Шаг 1.1  Пользователь заполняет Имя/Email/Пароль и жмёт «Создать аккаунт»
#          (форма «Регистрация» в модальном окне сайта и на profile.html —
#          scripts/script.js и scripts/profile.js)
# Шаг 2.1  Фронтенд собирает данные в JSON-строку
# Шаг 3.1  POST /api/register, Content-Type: application/json  -> этот обработчик
# Шаг 4.1  Разбираем JSON, валидируем email, проверяем почту запросом
#              SELECT 1 FROM `user` WHERE email = %s LIMIT 1
#          и, если пользователя нет, создаём его INSERT-ом
#          (в схеме роль нормализована: вместо колонки role — FK role_id,
#           поэтому name роли 'user' переводится в id по справочнику role)
# Шаг 5.1  Ответ 201 Created + JSON с данными созданного пользователя
# Шаг 6.1  Фронтенд парсит JSON и переводит форму на вкладку «Вход»
#          с уведомлением (scripts/script.js / scripts/profile.js —
#          switchTab('login') / showLoginMode() + showNotice(...))

@api_bp.post("/api/register")
def register():
    data = body()
    email = (data.get("email") or "").strip().lower()
    name = (data.get("name") or "").strip()
    password = data.get("password") or ""

    # --- 4.1: валидация email ---
    if not EMAIL_RE.match(email):
        return bad("Некорректный email")
    if not name:
        return bad("Заполните имя")
    if len(password) < 6:
        return bad("Пароль должен быть не короче 6 символов")

    # --- 4.1: SELECT 1 FROM `user` WHERE email = ? LIMIT 1 ---
    exists = q_one("SELECT 1 AS one FROM `user` WHERE email = %s LIMIT 1", (email,))
    if exists:
        return bad("Пользователь с таким email уже зарегистрирован", 409)

    # В INSERT из задания роль передаётся строкой: (email, password, name, role).
    # В нормализованной схеме это FK role_id — берём id роли 'user' из справочника.
    role = q_one("SELECT id_role FROM role WHERE name_role = 'user' LIMIT 1")
    if not role:
        return bad("Справочник role пуст — сначала запустите seed_data.py", 500)

    # --- 4.1: INSERT нового пользователя (пароль сразу хешируем) ---
    new_id = q_exec(
        "INSERT INTO `user` (email, password, name, role_id) "
        "VALUES (%s, %s, %s, %s)",
        (email, hash_password(password), name, role["id_role"]),
    )

    # --- 5.1: 201 Created + JSON созданного пользователя (без пароля) ---
    # и сразу авторизуем его в сессии сайта, чтобы /api/me работал
    row = q_one(USER_SELECT + " WHERE u.id_user = %s", (new_id,))
    try:
        session["user_email"] = email          # сессия сайта (server.py)
    except RuntimeError:
        pass                                   # автономный api.py без секретного ключа
    return jsonify(message="Пользователь создан", user=public_user(row)), 201


ALLOWED_USER_FIELDS = {"name", "city", "job", "role_id", "language_id"}


@api_bp.put("/api/users/<int:uid>")
@admin_required
def users_update(uid):
    if not q_one("SELECT id_user FROM `user` WHERE id_user = %s", (uid,)):
        return bad("Пользователь не найден", 404)
    data = {k: v for k, v in body().items() if k in ALLOWED_USER_FIELDS}
    if data:
        sets = ", ".join(f"{k} = %s" for k in data)
        q_exec(f"UPDATE `user` SET {sets} WHERE id_user = %s",
               (*data.values(), uid))
    row = q_one(USER_SELECT + " WHERE u.id_user = %s", (uid,))
    return jsonify(public_user(row))


@api_bp.delete("/api/users/<int:uid>")
@admin_required
def users_delete(uid):
    n = q_exec("DELETE FROM `user` WHERE id_user = %s", (uid,))
    if not n:
        return bad("Пользователь не найден", 404)
    return jsonify(ok=True, deleted=uid)

# ================================ АВТОРЫ ===================================

@api_bp.get("/api/authors")
def authors_list():
    return jsonify(items=q_all(
        "SELECT a.id_author, a.user_id, u.name, u.email "
        "FROM author a JOIN `user` u ON u.id_user = a.user_id "
        "ORDER BY a.id_author"))


@api_bp.post("/api/authors")
@login_required
def authors_create():
    uid = as_int(body().get("user_id"), "user_id")
    # зарегистрировать автором можно себя или (админом) другого пользователя
    if not is_owner_or_admin(current_user(), uid):
        return bad("Можно зарегистрировать автором только себя", 403)
    if not q_one("SELECT id_user FROM `user` WHERE id_user = %s", (uid,)):
        return bad("Пользователь не найден", 404)
    new_id = q_exec("INSERT INTO author (user_id) VALUES (%s)", (uid,))
    return jsonify(id_author=new_id, user_id=uid), 201

# ================================ ТОВАРЫ ===================================

@api_bp.get("/api/products")
def products_list():
    """Лента товаров: ?q=поиск&tag_id=&limit=&offset= — с пагинацией."""
    args = request.args
    where, params = [], []
    if args.get("q"):
        where.append("p.title LIKE %s")
        params.append(f"%{args['q']}%")
    if args.get("tag_id"):
        where.append("p.tag_id = %s")
        params.append(args["tag_id"])
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    try:
        limit  = min(max(1, int(args.get("limit", 10) or 10)), 50)
        offset = max(0, int(args.get("offset", 0) or 0))
    except (TypeError, ValueError):
        return bad("Некорректные параметры limit/offset")

    total = q_one(f"SELECT COUNT(*) AS n FROM products p {where_sql}", params)["n"]
    rows = q_all(PRODUCT_SELECT + f" {where_sql} ORDER BY p.id_products "
                 "LIMIT %s OFFSET %s", (*params, limit, offset))
    return jsonify(items=rows, total=total, offset=offset, limit=limit,
                   has_more=offset + limit < total)


@api_bp.get("/api/products/<int:pid>")
def products_get(pid):
    row = q_one(PRODUCT_SELECT + " WHERE p.id_products = %s", (pid,))
    if not row:
        return bad("Товар не найден", 404)
    return jsonify(row)


@api_bp.post("/api/products")
@login_required
def products_create():
    data = body()
    title = (data.get("title") or "").strip()
    author_id = as_int(data.get("author_id"), "author_id")
    if not title:
        return bad("Заполните title")
    if not q_one("SELECT id_author FROM author WHERE id_author = %s", (author_id,)):
        return bad("Автор не найден (author_id)", 404)
    new_id = q_exec(
        "INSERT INTO products (title, description, tag_id, author_id, popularity, price) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (title, data.get("description") or "", data.get("tag_id"),
         author_id, int(data.get("popularity") or 0), data.get("price") or 0),
    )
    return jsonify(q_one(PRODUCT_SELECT + " WHERE p.id_products = %s", (new_id,))), 201


ALLOWED_PRODUCT_FIELDS = {"title", "description", "tag_id", "price", "popularity"}


@api_bp.put("/api/products/<int:pid>")
@login_required
def products_update(pid):
    if not q_one("SELECT id_products FROM products WHERE id_products = %s", (pid,)):
        return bad("Товар не найден", 404)
    data = {k: v for k, v in body().items() if k in ALLOWED_PRODUCT_FIELDS}
    if data:
        sets = ", ".join(f"{k} = %s" for k in data)
        q_exec(f"UPDATE products SET {sets} WHERE id_products = %s",
               (*data.values(), pid))
    return jsonify(q_one(PRODUCT_SELECT + " WHERE p.id_products = %s", (pid,)))


@api_bp.delete("/api/products/<int:pid>")
@login_required
def products_delete(pid):
    n = q_exec("DELETE FROM products WHERE id_products = %s", (pid,))
    if not n:
        return bad("Товар не найден", 404)
    return jsonify(ok=True, deleted=pid)


@api_bp.post("/api/products/<int:pid>/popularity")
def products_popularity(pid):
    """Просмотр товара: popularity + 1.

    Без авторизации сознательно: счётчик должен считать и гостей сайта,
    маршрут только увеличивает число и ничего не возвращает из базы.
    """
    n = q_exec("UPDATE products SET popularity = popularity + 1 "
               "WHERE id_products = %s", (pid,))
    if not n:
        return bad("Товар не найден", 404)
    return jsonify(id_products=pid,
                   popularity=q_one("SELECT popularity FROM products "
                                    "WHERE id_products = %s", (pid,))["popularity"])

# ============================== МАТЕРИАЛЫ ==================================

@api_bp.get("/api/materials")
def materials_list():
    return jsonify(items=q_all("SELECT * FROM materials ORDER BY id_material"))


@api_bp.post("/api/materials")
@login_required
def materials_create():
    data = body()
    name = (data.get("name_material") or "").strip()
    if not name:
        return bad("Заполните name_material")
    new_id = q_exec(
        "INSERT INTO materials (name_material, type, color_hex) VALUES (%s, %s, %s)",
        (name, (data.get("type") or "").strip() or None,
         (data.get("color_hex") or "").strip() or None),
    )
    return jsonify(id_material=new_id), 201

# ----------------------- материалы в составе товара ------------------------

@api_bp.get("/api/products/<int:pid>/materials")
def product_materials_list(pid):
    return jsonify(items=q_all(
        "SELECT pm.id_product_materials, pm.product_id, pm.material_id, pm.amount, "
        "       m.name_material, m.type, m.color_hex "
        "FROM product_materials pm "
        "JOIN materials m ON m.id_material = pm.material_id "
        "WHERE pm.product_id = %s ORDER BY m.color_hex", (pid,)))


@api_bp.post("/api/product-materials")
@login_required
def product_materials_create():
    data = body()
    pid = as_int(data.get("product_id"), "product_id")
    mid = as_int(data.get("material_id"), "material_id")
    amount = max(1, int(data.get("amount") or 1))
    new_id = q_exec(
        "INSERT INTO product_materials (product_id, material_id, amount) "
        "VALUES (%s, %s, %s)", (pid, mid, amount))
    return jsonify(id_product_materials=new_id, product_id=pid,
                   material_id=mid, amount=amount), 201


@api_bp.delete("/api/product-materials/<int:pmid>")
@login_required
def product_materials_delete(pmid):
    n = q_exec("DELETE FROM product_materials WHERE id_product_materials = %s", (pmid,))
    if not n:
        return bad("Связка не найдена", 404)
    return jsonify(ok=True, deleted=pmid)

# ============================== ИЗБРАННОЕ ==================================

@api_bp.get("/api/users/<int:uid>/favorites")
@login_required
def favorites_list(uid):
    # избранное — личные данные: только владелец или админ (IDOR)
    if not is_owner_or_admin(current_user(), uid):
        return bad("Можно просматривать только своё избранное", 403)
    return jsonify(items=q_all(
        "SELECT f.id_favorites, f.user_id, f.product_id, f.create_at, "
        "       p.title, p.price, p.popularity "
        "FROM favorites f "
        "JOIN products p ON p.id_products = f.product_id "
        "WHERE f.user_id = %s ORDER BY f.create_at DESC", (uid,)))


@api_bp.post("/api/favorites")
@login_required
def favorites_create():
    data = body()
    # user_id берём ТОЛЬКО из сессии: из тела запроса любой мог бы добавить
    # товар в чужое избранное (IDOR)
    uid = current_user()["id"]
    pid = as_int(data.get("product_id"), "product_id")
    n = q_exec("INSERT IGNORE INTO favorites (user_id, product_id) VALUES (%s, %s)",
               (uid, pid))
    if not n:
        return bad("Товар уже в избранном", 409)
    return jsonify(ok=True, user_id=uid, product_id=pid), 201


@api_bp.delete("/api/favorites/<int:uid>/<int:pid>")
@login_required
def favorites_delete(uid, pid):
    # удалять запись можно только из своего избранного (или админом)
    if not is_owner_or_admin(current_user(), uid):
        return bad("Можно удалять только из своего избранного", 403)
    n = q_exec("DELETE FROM favorites WHERE user_id = %s AND product_id = %s",
               (uid, pid))
    if not n:
        return bad("Запись не найдена", 404)
    return jsonify(ok=True)

# ============================= КОММЕНТАРИИ =================================

@api_bp.get("/api/products/<int:pid>/comments")
def comments_list(pid):
    return jsonify(items=q_all(
        "SELECT c.id_comments, c.product_id, c.user_id, c.text, c.create_at, "
        "       u.name AS user_name "
        "FROM comments c JOIN `user` u ON u.id_user = c.user_id "
        "WHERE c.product_id = %s ORDER BY c.create_at DESC", (pid,)))


@api_bp.post("/api/comments")
@login_required
def comments_create():
    data = body()
    # автор комментария — только текущий пользователь сессии (IDOR)
    uid = current_user()["id"]
    pid = as_int(data.get("product_id"), "product_id")
    text = (data.get("text") or "").strip()
    if not text:
        return bad("Заполните text")
    new_id = q_exec(
        "INSERT INTO comments (user_id, product_id, text) VALUES (%s, %s, %s)",
        (uid, pid, text))
    return jsonify(id_comments=new_id, user_id=uid, product_id=pid, text=text), 201


@api_bp.delete("/api/comments/<int:cid>")
@login_required
def comments_delete(cid):
    # удалять комментарий может его автор или админ
    row = q_one("SELECT user_id FROM comments WHERE id_comments = %s", (cid,))
    if not row:
        return bad("Комментарий не найден", 404)
    if not is_owner_or_admin(current_user(), row["user_id"]):
        return bad("Удалять можно только свои комментарии", 403)
    n = q_exec("DELETE FROM comments WHERE id_comments = %s", (cid,))
    if not n:
        return bad("Комментарий не найден", 404)
    return jsonify(ok=True, deleted=cid)

# ================================ ЗАКАЗЫ ===================================

ORDER_SELECT = """
SELECT o.id_orders, o.user_id, o.total, o.status, o.create_at,
       u.name AS user_name,
       COUNT(oi.id_order_items) AS items_count
FROM orders o
JOIN `user` u ON u.id_user = o.user_id
LEFT JOIN order_items oi ON oi.order_id = o.id_orders
"""


def order_owner_id(oid):
    """user_id владельца заказа (для проверки «свой заказ или админ»)."""
    row = q_one("SELECT user_id FROM orders WHERE id_orders = %s", (oid,))
    return row["user_id"] if row else None


@api_bp.get("/api/users/<int:uid>/orders")
@login_required
def orders_list(uid):
    # заказы — личные данные: только владелец или админ (IDOR)
    if not is_owner_or_admin(current_user(), uid):
        return bad("Можно просматривать только свои заказы", 403)
    return jsonify(items=q_all(
        ORDER_SELECT + " WHERE o.user_id = %s "
        "GROUP BY o.id_orders, o.user_id, o.total, o.status, o.create_at, u.name "
        "ORDER BY o.create_at DESC", (uid,)))


@api_bp.get("/api/orders/<int:oid>")
@login_required
def orders_get(oid):
    owner = order_owner_id(oid)
    if owner is None:
        return bad("Заказ не найден", 404)
    if not is_owner_or_admin(current_user(), owner):
        return bad("Можно просматривать только свои заказы", 403)
    head = q_one(ORDER_SELECT + " WHERE o.id_orders = %s "
                 "GROUP BY o.id_orders, o.user_id, o.total, o.status, o.create_at, u.name",
                 (oid,))
    if not head:
        return bad("Заказ не найден", 404)
    head["items"] = q_all(
        "SELECT oi.id_order_items, oi.product_id, oi.price, p.title "
        "FROM order_items oi JOIN products p ON p.id_products = oi.product_id "
        "WHERE oi.order_id = %s", (oid,))
    return jsonify(head)


@api_bp.post("/api/orders")
@login_required
def orders_create():
    """Создание заказа: {"items": [1, 3]} — цена фиксируется.

    Покупатель — только текущий пользователь сессии: user_id из тела
    запроса позволял создать заказ от имени другого человека (IDOR).
    """
    data = body()
    uid = current_user()["id"]
    items = data.get("items") or []
    if not isinstance(items, list):
        return bad("items должен быть списком id товаров")
    # все проверки товаров ДО вставок, чтобы заказ не создался «наполовину»
    prices = {}
    for pid in items:
        row = q_one("SELECT id_products, price FROM products WHERE id_products = %s",
                    (pid,))
        if not row:
            return bad(f"Товар {pid} не найден", 404)
        prices[pid] = row["price"]

    oid = q_exec("INSERT INTO orders (user_id) VALUES (%s)", (uid,))
    for pid in items:
        q_exec("INSERT INTO order_items (order_id, product_id, price) "
               "VALUES (%s, %s, %s)", (oid, pid, prices[pid]))
    recalc_order_total(oid)

    head = q_one(ORDER_SELECT + " WHERE o.id_orders = %s "
                 "GROUP BY o.id_orders, o.user_id, o.total, o.status, o.create_at, u.name",
                 (oid,))
    head["items"] = q_all(
        "SELECT oi.id_order_items, oi.product_id, oi.price, p.title "
        "FROM order_items oi JOIN products p ON p.id_products = oi.product_id "
        "WHERE oi.order_id = %s", (oid,))
    return jsonify(head), 201


@api_bp.put("/api/orders/<int:oid>/status")
@admin_required
def orders_status(oid):
    status = (body().get("status") or "").strip()
    if status not in ORDER_STATUSES:
        return bad(f"status должен быть одним из: {', '.join(sorted(ORDER_STATUSES))}")
    if not q_one("SELECT id_orders FROM orders WHERE id_orders = %s", (oid,)):
        return bad("Заказ не найден", 404)
    q_exec("UPDATE orders SET status = %s WHERE id_orders = %s", (status, oid))
    return jsonify(id_orders=oid, status=status)


@api_bp.delete("/api/orders/<int:oid>")
@admin_required
def orders_delete(oid):
    n = q_exec("DELETE FROM orders WHERE id_orders = %s", (oid,))
    if not n:
        return bad("Заказ не найден", 404)
    return jsonify(ok=True, deleted=oid)

# ----------------------------- позиции заказа ------------------------------

@api_bp.get("/api/orders/<int:oid>/items")
@login_required
def order_items_list(oid):
    owner = order_owner_id(oid)
    if owner is None:
        return bad("Заказ не найден", 404)
    if not is_owner_or_admin(current_user(), owner):
        return bad("Можно просматривать только свои заказы", 403)
    return jsonify(items=q_all(
        "SELECT oi.id_order_items, oi.order_id, oi.product_id, oi.price, p.title "
        "FROM order_items oi JOIN products p ON p.id_products = oi.product_id "
        "WHERE oi.order_id = %s ORDER BY oi.id_order_items", (oid,)))


@api_bp.post("/api/orders/<int:oid>/items")
@login_required
def order_items_create(oid):
    # пополнять состав чужого заказа нельзя — только свой или админ
    owner = order_owner_id(oid)
    if owner is None:
        return bad("Заказ не найден", 404)
    if not is_owner_or_admin(current_user(), owner):
        return bad("Можно пополнять только свой заказ", 403)
    pid = as_int(body().get("product_id"), "product_id")
    row = q_one("SELECT id_products, price FROM products WHERE id_products = %s", (pid,))
    if not row:
        return bad("Товар не найден", 404)
    new_id = q_exec(
        "INSERT INTO order_items (order_id, product_id, price) VALUES (%s, %s, %s)",
        (oid, pid, row["price"]))
    recalc_order_total(oid)
    return jsonify(id_order_items=new_id, order_id=oid,
                   product_id=pid, price=str(row["price"])), 201


@api_bp.delete("/api/orders/<int:oid>/items/<int:iid>")
@login_required
def order_items_delete(oid, iid):
    # убирать позиции можно из своего заказа (или админом)
    owner = order_owner_id(oid)
    if owner is None:
        return bad("Заказ не найден", 404)
    if not is_owner_or_admin(current_user(), owner):
        return bad("Можно менять только свой заказ", 403)
    n = q_exec("DELETE FROM order_items WHERE id_order_items = %s AND order_id = %s",
               (iid, oid))
    if not n:
        return bad("Позиция не найдена", 404)
    recalc_order_total(oid)
    return jsonify(ok=True, deleted=iid)

# ========================= Автономный запуск ===============================

if __name__ == "__main__":
    from flask import Flask
    app = Flask(__name__)
    app.register_blueprint(api_bp)
    print(f"API ко всем таблицам базы {DB_NAME} -> http://127.0.0.1:{API_PORT}")
    print("Примеры:")
    print("  curl http://127.0.0.1:5000/api/products?limit=3")
    print('  curl -X POST http://127.0.0.1:5000/api/register '
          '-H "Content-Type: application/json" '
          "-d '{\"name\": \"Иван\", \"email\": \"ivan@mail.ru\", \"password\": \"123456\"}'")
    print("Регистрация: POST /api/register — форма на страницах сайта")
    app.run(host="127.0.0.1", port=API_PORT, debug=True)
