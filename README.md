# Проект с внешней базой MySQL

Сайт-галерея схем для вышивки: лента товаров, профиль, вход/регистрация
и REST-API ко всем таблицам базы `shop_db` (MySQL).

Все запросы к данным идут **только во внешний MySQL** (база `shop_db`).

## Как связаны файлы

```
server.py ──> api.py      REST-маршруты ко всем 12 таблицам БД
    │    │                (чтение, регистрация, избранное,
    │    │                комментарии, заказы пользователя)
    │    └─> admin.py     АДМИН-маршруты (только роль admin):
    │    │                пользователи, товары, справочники, заказы
    │    └─> auth.py      Сессии и роли: current_user(),
    │                      login_required, admin_required
    │    └─> config.py    Единая точка конфигурации: читает .env
    │                      (пароль БД, SECRET_KEY — не хранятся в коде)
    └─────>  database.py  лента, сессии, профиль +
                           ЕДИНОЕ подключение к MySQL
```

`server.py` — точка входа: он подключает `api.py` и `admin.py` как
Blueprint (`app.register_blueprint(...)`), поэтому весь REST-API отвечает
на том же адресе и порте, что и сайт. Отдельный сервер для API запускать
не нужно. `api.py` и `seed_data.py` берут подключение из `database.py`,
а настройки (хост, порт, логин, пароль, имя базы) заданы ОДИН раз в
`config.py` через файл `.env`.

## Быстрый старт

```bash
pip install -r requirements.txt       # зависимости

cp .env.example .env                  # локальные настройки
#   в .env заполнить DB_PASSWORD (пароль вашего MySQL) и SECRET_KEY:
#   python -c "import secrets; print(secrets.token_hex(32))"

python pyscripts/seed_data.py         # ОДИН раз: создаст базу shop_db,
                                      # 12 таблиц и наполнит данными (по 5)
python pyscripts/server.py            # сайт + API: http://127.0.0.1:3000
```

Сервер проверит связь с MySQL при старте: если база пуста, он подскажет
запустить `seed_data.py`. Без заданного `SECRET_KEY` сервер не стартует
(в режиме `FLASK_DEBUG=1` — сгенерирует временный ключ с предупреждением).

## Подключение к MySQL (файл .env)

Секреты хранятся в `.env` в корне проекта — этот файл не попадает в git
(см. `.gitignore`). Шаблон со описанием всех переменных: `.env.example`.

| Переменная | Значение по умолчанию |
|------------|-----------------------|
| DB_HOST    | 127.0.0.1             |
| DB_PORT    | 3306                  |
| DB_USER    | root                  |
| DB_PASSWORD| *(пароль вашего MySQL)* |
| DB_NAME    | shop_db               |
| SECRET_KEY | *(секретный ключ сессий, обязателен)* |
| FLASK_DEBUG| 0 (1 — только для разработки) |

**Важно:** пароль MySQL раньше был вшит в `pyscripts/database.py` и остался
в истории git — смените его на стороне MySQL и обновите в `.env`.

## Тестовые пользователи (после seed_data.py)

| Логин | Пароль | Роль | Что умеет |
|-------|--------|------|-----------|
| `user@example.com`  | `123456` | user | избранное, комментарии, заказы на себя |
| `admin@example.com` | `123456` | admin | + управление пользователями, товарами, справочниками, статусами заказов |

Пароль всех тестовых пользователей — `123456` (задан в `seed_data.py`).

## Страницы сайта

| Адрес            | Что там |
|------------------|---------|
| `/`              | главная (кнопка «Войти» открывает модальное окно вход/регистрация) |
| `/feed.html`     | лента схем (бесконечный скролл по `/api/feed`) |
| `/profile.html`  | профиль: гостевая карточка входа/регистрации, редактирование полей |
| `/placeholder.html` | заглушка (то же модальное окно) |

## Права доступа к API

| Уровень | Кто | Маршруты |
|---------|-----|----------|
| Открыто | все | `GET` каталогов и товаров, `/api/feed*`, `POST /api/register`, `POST /api/login`, `POST /api/users/login`, счётчик просмотров `POST /api/products/<id>/popularity` |
| Авторизован | любой вошедший | избранное, комментарии, заказы: `user_id` всегда берётся **из сессии**, чужие записи недоступны (401/403/404) |
| Админ | роль `admin` | `POST/PUT/DELETE` товаров, материалов, справочников; список/создание/правка/удаление пользователей (в т.ч. смена `role_id`); статусы и удаление заказов; `POST /api/authors` |

Маршруты для авторизованных и админ-маршруты отвечают:
- `401` — не выполнен вход;
- `403` — вход выполнен, но прав не хватает;
- `404` — чужая запись, существование которой не должно раскрываться.

## Сценарий регистрации (шаги 1–6)

| Шаг | Где реализован |
|-----|----------------|
| 1.1 заполнение формы, кнопка «Создать аккаунт» | форма «Регистрация» в модальном окне (`index.html`, `feed.html`, `placeholder.html`) и на `profile.html` |
| 2.1 сбор Имя/Email/Пароль в JSON | `scripts/script.js` (`formRegister`) / `scripts/profile.js` (`profileRegisterForm`) |
| 3.1 `POST /api/register`, `Content-Type: application/json` | `script.js` / `profile.js` → `api.py` |
| 4.1 валидация email, `SELECT 1 FROM user WHERE email = %s LIMIT 1`, INSERT | `api.py`, раздел «РЕГИСТРАЦИЯ» |
| 5.1 ответ `201 Created` + JSON созданного пользователя | `api.py` |
| 6.1 фронтенд переводит форму на вкладку «Вход» с уведомлением (без перезагрузки) | `script.js`: `switchTab('login')` + `showNotice(...)`; `profile.js`: `showLoginMode()` + `showNotice(...)` |

## API (все таблицы базы)

Справочники (чтение всем, создание — admin):
`GET /api/roles`, `/api/languages`, `/api/tags` + `POST` (admin).

Пользователи: `GET /api/users`, `POST /api/users`, `GET/PUT/DELETE /api/users/<id>` — admin •
`POST /api/users/login`, `POST /api/register` — открыто.

Авторы: `GET /api/authors` — всем, `POST /api/authors` — admin.

Товары: `GET /api/products` (+ `/<id>`, `/<id>/materials`, `/<id>/comments`) — всем •
`POST /api/products/<id>/popularity` — всем (счётчик просмотров) •
`POST/PUT/DELETE /api/products*` — admin.

Материалы: `GET /api/materials` — всем • `POST /api/materials`,
`POST /api/product-materials`, `DELETE /api/product-materials/<id>` — admin.

Избранное: `GET /api/users/<id>/favorites`, `POST /api/favorites`,
`DELETE /api/favorites/<uid>/<pid>` — вход; свои записи (admin — любые).

Заказы: `POST /api/orders`, `GET /api/users/<id>/orders`,
`GET /api/orders/<id>`, `GET/POST/DELETE /api/orders/<id>/items` — вход;
свои заказы (admin — любые) • `PUT /api/orders/<id>/status`,
`DELETE /api/orders/<id>` — admin.

Комментарии: `GET /api/products/<id>/comments` — всем •
`POST /api/comments` — вход (от своего имени) •
`DELETE /api/comments/<id>` — автор комментария или admin.

Сайт пользуется сессиями: `/api/login`, `/api/logout`, `/api/me`,
`/api/profile`, `/api/feed`, `/api/feed/popular` (эти маршруты — в `server.py`).
