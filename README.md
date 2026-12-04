# Хранилище схем — проект с внешней базой MySQL

Все запросы к данным идут **только во внешний MySQL** (база `shop_db`).
Старая SQLite (`data/app.db`) из проекта убрана.

## Как связаны файлы

```
server.py  ──>  api.py      REST ко ВСЕМ 12 таблицам БД
    │                        (включая POST /api/register)
    └─────>  database.py    лента, сессии, профиль +
                             ЕДИНОЕ подключение к MySQL
```

`server.py` и `api.py` — два отдельных файла. Соединение — через импорт:
`server.py` подключает `api.py` как Blueprint (`app.register_blueprint(api_bp)`),
поэтому весь REST-API отвечает на том же адресе и порте, что и сайт.
`api.py` и `seed_data.py` берут подключение из `database.py` — хост, порт,
логин, пароль и имя базы заданы ОДИН раз там.

## Запуск

```bash
pip install -r requirements.txt      # зависимости
python pyscripts/seed_data.py        # ОДИН раз: создаст базу shop_db,
                                     # 12 таблиц и наполнит данными (по 5)
python pyscripts/server.py           # сайт + API: http://127.0.0.1:3000
```

Сервер проверит связь с MySQL при старте: если база пуста, он подскажет
запустить `seed_data.py`.

## Подключение к MySQL

Задано в `pyscripts/database.py` (при желании переопределяется переменными
окружения `DB_HOST`, `DB_PORT`, `DB_USER`, `DB_PASSWORD`, `DB_NAME`):

| Параметр   | Значение по умолчанию |
|------------|-----------------------|
| DB_HOST    | 127.0.0.1             |
| DB_PORT    | 3306                  |
| DB_USER    | root                  |
| DB_PASSWORD| `fZa*g*uG3R`          |
| DB_NAME    | shop_db               |

## Страницы сайта

| Адрес            | Что там |
|------------------|---------|
| `/`              | главная |
| `/feed.html`     | лента схем (бесконечный скролл по `/api/feed`) |
| `/profile.html`  | профиль (вход/регистрация, редактирование полей) |
| `/register.html` | сценарий регистрации, шаги 1.1–6.1 |
| `/login.html`    | страница входа с уведомлением после регистрации |

Тестовый пользователь после сидирования: `user@example.com` / пароль `123456`.

## Сценарий регистрации (шаги 1–6)

| Шаг | Где реализован |
|-----|----------------|
| 1.1 заполнение формы, кнопка «Создать аккаунт» | `register.html` |
| 2.1 сбор Имя/Email/Пароль в JSON | `register.html`, блок ШАГ 2.1 |
| 3.1 `POST /api/register`, `Content-Type: application/json` | `register.html` → `api.py` |
| 4.1 валидация email, `SELECT 1 FROM user WHERE email = %s LIMIT 1`, INSERT | `api.py`, раздел «РЕГИСТРАЦИЯ» |
| 5.1 ответ `201 Created` + JSON созданного пользователя | `api.py` |
| 6.1 фронтенд парсит JSON и переводит на страницу входа с уведомлением | `register.html` → `login.html?notice=...` |

## API (все таблицы базы)

Справочники: `GET/POST /api/roles`, `/api/languages`, `/api/tags` •
Пользователи: `/api/users`, `/api/users/<id>`, `POST /api/users/login`,
`POST /api/register` • Авторы: `/api/authors` •
Товары: `/api/products` (+ `/<id>`, `/<id>/popularity`, `/<id>/materials`,
`/<id>/comments`) • Материалы: `/api/materials`, `/api/product-materials` •
Избранное: `/api/favorites`, `/api/users/<id>/favorites` •
Заказы: `/api/orders` (+ `/<id>`, `/<id>/status`, `/<id>/items`),
`/api/users/<id>/orders` • Комментарии: `/api/comments`.

Сайт пользуется сессиями: `/api/login`, `/api/logout`, `/api/me`,
`/api/profile`, `/api/feed`, `/api/feed/popular` (эти маршруты — в `server.py`).

## Что убрано из проекта

- `data/app.db` (старая SQLite) — запросы идут только в MySQL;
- `sql/` — схема БД теперь создаётся самим `seed_data.py`;
- `pyscripts/create_db.py`, `pyscripts/migrate.py` — утилиты старой SQLite;
- `.venv` — зависимости ставятся через `requirements.txt`.
