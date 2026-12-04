"""admin.py — АДМИН-маршруты REST-API (только роль admin).

Отдельный файл для работы администратора: всё управление данными, которое
нельзя отдавать обычному пользователю. Подключается в server.py одной
строкой:

    from admin import admin_bp
    app.register_blueprint(admin_bp)

Пользовательские и открытые маршруты остаются в api.py. Здесь — только:

  СПРАВОЧНИКИ   POST /api/roles, /api/languages, /api/tags
  ПОЛЬЗОВАТЕЛИ  GET /api/users, POST /api/users,
                GET/PUT/DELETE /api/users/<id>
                  (GET — admin или сам пользователь: свои данные можно
                   смотреть; PUT — смена role_id только у admin;
                   DELETE — только admin)
  АВТОРЫ        POST /api/authors
  ТОВАРЫ        POST /api/products, PUT/DELETE /api/products/<id>
  МАТЕРИАЛЫ     POST /api/materials,
                POST /api/product-materials, DELETE /api/product-materials/<id>
  ЗАКАЗЫ        PUT /api/orders/<id>/status, DELETE /api/orders/<id>

Ответы об ошибках доступа:
  401 — не выполнен вход (auth.admin_required),
  403 — вход выполнен, но роль не admin.
"""

from flask import Blueprint, jsonify

from api import (
    EMAIL_RE,
    ORDER_STATUSES,
    PRODUCT_SELECT,
    USER_SELECT,
    as_int,
    bad,
    body,
    hash_password,
    public_user,
    q_all,
    q_exec,
    q_one,
)
from auth import admin_required, current_user, is_owner_or_admin

api_bp_admin = Blueprint("admin", __name__)

# Синоним имени, чтобы в README/логах фигурировал понятный id
admin_bp = api_bp_admin

# ============================ СПРАВОЧНИКИ ==================================
# Чтение справочников (GET) — открыто в api.py; создание — только admin.

@api_bp_admin.post("/api/roles")
@admin_required
def roles_create(user):
    name = (body().get("name_role") or "").strip()
    if not name:
        return bad("Заполните name_role")
    new_id = q_exec("INSERT INTO role (name_role) VALUES (%s)", (name,))
    return jsonify(id_role=new_id, name_role=name), 201


@api_bp_admin.post("/api/languages")
@admin_required
def languages_create(user):
    name = (body().get("languages") or "").strip()
    if not name:
        return bad("Заполните languages")
    new_id = q_exec("INSERT INTO language (languages) VALUES (%s)", (name,))
    return jsonify(id_language=new_id, languages=name), 201


@api_bp_admin.post("/api/tags")
@admin_required
def tags_create(user):
    name = (body().get("name_tag") or "").strip()
    if not name:
        return bad("Заполните name_tag")
    new_id = q_exec("INSERT INTO tag (name_tag) VALUES (%s)", (name,))
    return jsonify(id_tag=new_id, name_tag=name), 201

# ============================ ПОЛЬЗОВАТЕЛИ =================================

@api_bp_admin.get("/api/users")
@admin_required
def users_list(user):
    """Список всех пользователей с email — только admin (персональные
    данные не раскрываются анонимам)."""
    rows = q_all(USER_SELECT + " ORDER BY u.id_user")
    return jsonify(items=[public_user(r) for r in rows])


@api_bp_admin.post("/api/users")
@admin_required
def users_create(user):
    """Создание пользователя admin-ом: можно задать роль (role_id) сразу."""
    data = body()
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return bad("Нужны email и password")
    if not EMAIL_RE.match(email):
        return bad("Некорректный email")
    if q_one("SELECT 1 AS one FROM `user` WHERE email = %s LIMIT 1", (email,)):
        return bad("Пользователь с таким email уже существует", 409)

    if data.get("role_id"):
        role_id = as_int(data["role_id"], "role_id")
        if not q_one("SELECT id_role FROM role WHERE id_role = %s", (role_id,)):
            return bad("Роль (role_id) не найдена", 404)
    else:
        r = q_one("SELECT id_role FROM role WHERE name_role = 'user' LIMIT 1")
        if not r:
            return bad("Справочник ролей пуст — сначала запустите seed_data.py")
        role_id = r["id_role"]

    new_id = q_exec(
        "INSERT INTO `user` (email, password, name, role_id, city, job, language_id) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (email, hash_password(password), (data.get("name") or "").strip(),
         role_id, (data.get("city") or "").strip(), (data.get("job") or "").strip(),
         data.get("language_id")),
    )
    row = q_one(USER_SELECT + " WHERE u.id_user = %s", (new_id,))
    return jsonify(public_user(row)), 201


@api_bp_admin.get("/api/users/<int:uid>")
def users_get(uid):
    """Один пользователь: admin — любой, вошедший — только себя.
    Анонимам и «чужим» — 401/403, чтобы не раскрывать email."""
    me = current_user()
    if not me:
        return bad("Требуется вход (нет сессии)", 401)
    if not is_owner_or_admin(me, uid):
        return bad("Нужны права администратора", 403)
    row = q_one(USER_SELECT + " WHERE u.id_user = %s", (uid,))
    if not row:
        return bad("Пользователь не найден", 404)
    return jsonify(public_user(row))


ALLOWED_USER_FIELDS = {"name", "city", "job", "role_id", "language_id"}


@api_bp_admin.put("/api/users/<int:uid>")
@admin_required
def users_update(user, uid):
    """Правка пользователя, ВКЛЮЧАЯ role_id (повышение/понижение) — admin."""
    if not q_one("SELECT id_user FROM `user` WHERE id_user = %s", (uid,)):
        return bad("Пользователь не найден", 404)
    data = {k: v for k, v in body().items() if k in ALLOWED_USER_FIELDS}
    if "role_id" in data and data["role_id"] is not None:
        as_int(data["role_id"], "role_id")   # роль — число
    if data:
        sets = ", ".join(f"{k} = %s" for k in data)
        q_exec(f"UPDATE `user` SET {sets} WHERE id_user = %s",
               (*data.values(), uid))
    row = q_one(USER_SELECT + " WHERE u.id_user = %s", (uid,))
    return jsonify(public_user(row))


@api_bp_admin.delete("/api/users/<int:uid>")
@admin_required
def users_delete(user, uid):
    n = q_exec("DELETE FROM `user` WHERE id_user = %s", (uid,))
    if not n:
        return bad("Пользователь не найден", 404)
    return jsonify(ok=True, deleted=uid)

# ================================ АВТОРЫ ===================================

@api_bp_admin.post("/api/authors")
@admin_required
def authors_create(user):
    uid = as_int(body().get("user_id"), "user_id")
    if not q_one("SELECT id_user FROM `user` WHERE id_user = %s", (uid,)):
        return bad("Пользователь не найден", 404)
    new_id = q_exec("INSERT INTO author (user_id) VALUES (%s)", (uid,))
    return jsonify(id_author=new_id, user_id=uid), 201

# ================================ ТОВАРЫ ===================================

@api_bp_admin.post("/api/products")
@admin_required
def products_create(user):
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


@api_bp_admin.put("/api/products/<int:pid>")
@admin_required
def products_update(user, pid):
    if not q_one("SELECT id_products FROM products WHERE id_products = %s", (pid,)):
        return bad("Товар не найден", 404)
    data = {k: v for k, v in body().items() if k in ALLOWED_PRODUCT_FIELDS}
    if data:
        sets = ", ".join(f"{k} = %s" for k in data)
        q_exec(f"UPDATE products SET {sets} WHERE id_products = %s",
               (*data.values(), pid))
    return jsonify(q_one(PRODUCT_SELECT + " WHERE p.id_products = %s", (pid,)))


@api_bp_admin.delete("/api/products/<int:pid>")
@admin_required
def products_delete(user, pid):
    n = q_exec("DELETE FROM products WHERE id_products = %s", (pid,))
    if not n:
        return bad("Товар не найден", 404)
    return jsonify(ok=True, deleted=pid)

# ============================== МАТЕРИАЛЫ ==================================

@api_bp_admin.post("/api/materials")
@admin_required
def materials_create(user):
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

@api_bp_admin.post("/api/product-materials")
@admin_required
def product_materials_create(user):
    data = body()
    pid = as_int(data.get("product_id"), "product_id")
    mid = as_int(data.get("material_id"), "material_id")
    amount = max(1, int(data.get("amount") or 1))
    new_id = q_exec(
        "INSERT INTO product_materials (product_id, material_id, amount) "
        "VALUES (%s, %s, %s)", (pid, mid, amount))
    return jsonify(id_product_materials=new_id, product_id=pid,
                   material_id=mid, amount=amount), 201


@api_bp_admin.delete("/api/product-materials/<int:pmid>")
@admin_required
def product_materials_delete(user, pmid):
    n = q_exec("DELETE FROM product_materials WHERE id_product_materials = %s", (pmid,))
    if not n:
        return bad("Связка не найдена", 404)
    return jsonify(ok=True, deleted=pmid)

# ================================ ЗАКАЗЫ ===================================
# Создание и просмотр заказов пользователем — в api.py; смена статуса и
# удаление — только admin.

@api_bp_admin.put("/api/orders/<int:oid>/status")
@admin_required
def orders_status(user, oid):
    status = (body().get("status") or "").strip()
    if status not in ORDER_STATUSES:
        return bad(f"status должен быть одним из: {', '.join(sorted(ORDER_STATUSES))}")
    if not q_one("SELECT id_orders FROM orders WHERE id_orders = %s", (oid,)):
        return bad("Заказ не найден", 404)
    q_exec("UPDATE orders SET status = %s WHERE id_orders = %s", (status, oid))
    return jsonify(id_orders=oid, status=status)


@api_bp_admin.delete("/api/orders/<int:oid>")
@admin_required
def orders_delete(user, oid):
    n = q_exec("DELETE FROM orders WHERE id_orders = %s", (oid,))
    if not n:
        return bad("Заказ не найден", 404)
    return jsonify(ok=True, deleted=oid)
