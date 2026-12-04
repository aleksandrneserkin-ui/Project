# project 2026 — хранилище схем

Документ описывает работу с папкой `schemas/` и модулем `schemas.py`.
Читать перед тем, как добавлять новые схемы, менять формат JSON
или переезжать на настоящую БД.

---

## 1. Что такое «схема»

**Схема** — это JSON-файл, описывающий цветную пиксельную картинку:
палитру, набор закрашенных ячеек и (опционально) линии между ними.

Пример структуры (сокращённо):

```json
{
  "format": "color-schema",
  "version": "1.0",
  "meta": {
    "name": "Совы под дубом",
    "createdAt": "2026-10-02T09:40:08.738Z",
    "generator": "Визуализатор схем с цветами",
    "paletteSource": "file"
  },
  "canvas": {
    "sizeX": 44, "sizeY": 48,
    "cellSize": 10,
    "widthPx": 440, "heightPx": 480
  },
  "palette": {
    "0": "#c2ac40",
    "1": "#cda98b",
    "2": "#8f9365",
    "3": "#7a8c43"
  },
  "blocks": [
    { "x": 19, "y": 8, "colorUID": 0, "color": "#c2ac40" },
    { "x": 21, "y": 8, "colorUID": 0, "color": "#c2ac40" }
  ],
  "lines": [],
  "stats": { "blocks": 475, "lines": 0, "colors": 4 }
}
```

### Обязательные поля

| Поле       | Тип    | Смысл |
|------------|--------|-------|
| `meta.name`| string | Отображаемое имя. Из него считается **slug** (см. §3) |
| `canvas`   | object | Размер поля: `sizeX`, `sizeY`, `cellSize`, `widthPx`, `heightPx` |
| `palette`  | object | Соответствие `colorUID → #hex` |
| `blocks`   | array  | Закрашенные ячейки |
| `lines`    | array  | Отрезки между ячейками (может быть пустым) |
| `stats`    | object | Сводка: сколько блоков, линий, цветов |

### Элемент `blocks[]`

```json
{ "x": 19, "y": 8, "colorUID": 0, "color": "#c2ac40" }
```

- `x`, `y` — координаты ячейки в сетке `canvas.sizeX × canvas.sizeY`;
- `colorUID` — ключ из `palette`;
- `color` — тот же цвет в hex (дублируется для автономности).

---

## 2. Где лежат схемы

Все JSON-файлы схем — в папке **`schemas/`** в корне проекта:

```
project/
├── schemas/
│   ├── Совы под дубом.json
│   ├── Ёжик в тумане.json
│   └── ...
├── pyscripts/
│   ├── schemas.py
│   ├── server.py
│   └── ...
└── ...
```

**Имя файла не является идентификатором.** Идентификатор — это `meta.name`.
Переименование файла не сломает поиск: `schemas.py` найдёт схему по slug,
вычисленному из `meta.name`.

Кириллица, пробелы и любые символы в имени файла допустимы.

---

## 3. Slug — что это и зачем

Slug — это URL-безопасный идентификатор, полученный из `meta.name`.

| `meta.name`        | slug               |
|--------------------|--------------------|
| `Совы под дубом`   | `sovy-pod-dubom`   |
| `Ёжик в тумане`    | `ezhik-v-tumane`   |
| `Test Schema 01`   | `test-schema-01`   |

Правила:

1. Всё приводится к нижнему регистру.
2. Кириллица транслитерируется в латиницу (см. таблицу в `schemas.py`).
3. Всё, что не буква/цифра, заменяется на `-`.
4. Крайние `-` обрезаются.

Slug нужен, чтобы:
- строить URL вида `/api/schemas/sovy-pod-dubom`;
- иметь уникальное поле в будущей таблице SQLite (`UNIQUE(slug)`).

---

## 4. `schemas.py` — что делает

Модуль-обёртка над папкой `schemas/`. **Никакого Flask, никаких HTTP-запросов.**
Только чтение файлов и подготовка данных для отдачи наружу.

### Публичный API

| Функция | Возвращает | Назначение |
|---|---|---|
| `list_schemas()` | `list[dict]` | Краткие метаданные всех схем (без `blocks`/`lines`) |
| `get_schema(slug_or_filename)` | `dict \| None` | Полная схема по slug или имени файла |
| `schema_exists(slug_or_filename)` | `bool` | Есть ли такая схема |
| `make_slug(name)` | `str` | «Совы под дубом» → `sovy-pod-dubom` |

### Что возвращает `list_schemas()`

```python
[
    {
        "slug":      "sovy-pod-dubom",
        "file":      "Совы под дубом.json",
        "name":      "Совы под дубом",
        "createdAt": "2026-10-02T09:40:08.738Z",
        "generator": "Визуализатор схем с цветами",
        "canvas":    { "sizeX": 44, "sizeY": 48, ... },
        "stats":     { "blocks": 475, "lines": 0, "colors": 4 }
    }
]
```

**Важно:** `list_schemas()` **не** возвращает `blocks` и `palette`.
Это сделано специально: список грузится быстро даже при сотнях схем.
Полную схему нужно запрашивать отдельно — `get_schema(...)`.

### Что возвращает `get_schema(...)`

Полный JSON схемы (то, что лежит в файле) или `None`, если не найдено.

Поиск идёт в два прохода:

1. Прямое совпадение имени файла (`schemas/Совы под дубом.json`).
2. Перебор файлов с вычислением slug из `meta.name`.

### Внутренние детали

- `_TRANSLIT` — таблица русских букв → латиница.
- `_safe_path()` — защита от path traversal: не пропустит `..`, `/`, `\`.
- `_read_json()` — молча логирует битые файлы и возвращает `None`.
- `_ensure_dir()` — создаёт папку `schemas/`, если её нет.

---

## 5. Как добавить новую схему

1. Получи JSON от генератора (или напиши вручную по шаблону из §1).
2. Положи файл в `schemas/`. Имя может быть любым, но осмысленным —
   обычно совпадает с `meta.name`.
3. Проверь, что `meta.name` заполнено и уникально.
4. Перезапусти сервер, если он уже запущен (кэша нет, но файл читается
   при каждом запросе, так что часто перезапуск не нужен).

### Проверка

```powershell
cd pyscripts
python -c "import schemas; print(schemas.list_schemas())"
```

Если в выводе появилась новая схема — всё ок.

---

## 6. Как подключить схемы к API

В `server.py` добавь импорт и два роута:

```python
from schemas import list_schemas, get_schema

@app.get("/api/schemas")
def api_schemas():
    """Список всех схем (краткие метаданные)."""
    return jsonify(items=list_schemas())

@app.get("/api/schemas/<path:slug>")
def api_schema(slug: str):
    """Полная схема по slug или имени файла."""
    schema = get_schema(slug)
    if not schema:
        return jsonify(error="Схема не найдена"), 404
    return jsonify(schema)
```

Примеры запросов:

```
GET /api/schemas
GET /api/schemas/sovy-pod-dubom
GET /api/schemas/Совы под дубом            (имя файла без .json)
GET /api/schemas/Совы под дубом.json       (полное имя)
```

---

## 7. Переезд на настоящую БД (план)

Сейчас схемы — это файлы. Потом они переедут в SQLite.
Благодаря тому, что `schemas.py` изолирует всё чтение, менять придётся
**только этот модуль**. Сервер и фронтенд останутся прежними.

Порядок:

1. **Добавить таблицу** `schemas` в `database.py` (SCHEMA):

   ```sql
   CREATE TABLE IF NOT EXISTS schemas (
       id          INTEGER PRIMARY KEY AUTOINCREMENT,
       slug        TEXT    NOT NULL UNIQUE,
       name        TEXT    NOT NULL,
       meta        TEXT    NOT NULL DEFAULT '{}',  -- JSON
       canvas      TEXT    NOT NULL DEFAULT '{}',  -- JSON
       palette     TEXT    NOT NULL DEFAULT '{}',  -- JSON
       blocks      TEXT    NOT NULL DEFAULT '[]',  -- JSON
       lines       TEXT    NOT NULL DEFAULT '[]',  -- JSON
       stats       TEXT    NOT NULL DEFAULT '{}',  -- JSON
       created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
   );
   ```

2. **Написать `migrate_schemas.py`** — по аналогии с `migrate.py`:

   - обходит `schemas/*.json`;
   - парсит, считает slug из `meta.name`;
   - делает `INSERT OR IGNORE`.

3. **Переписать три функции в `schemas.py`**:

   ```python
   def list_schemas():
       # SELECT slug, name, meta, canvas, stats FROM schemas ORDER BY name
       ...

   def get_schema(slug):
       # SELECT * FROM schemas WHERE slug = ?
       ...

   def schema_exists(slug):
       # SELECT 1 FROM schemas WHERE slug = ?
       ...
   ```

   Сигнатуры, имена полей в ответах и slug-логика **не меняются**.
   Поэтому `server.py` и фронтенд работать не перестанут.

4. **Папку `schemas/`** можно оставить как «сырьё» для импорта
   (аналогично тому, как `users.json` и `feed.json` остаются на месте
   после `migrate.py`).

### Что важно не сломать при переезде

- **Формат ответа `list_schemas()`** — те же ключи: `slug`, `name`,
  `createdAt`, `canvas`, `stats`. Фронтенд рассчитывает именно на них.
- **Поведение `get_schema()` при отсутствии схемы** — возвращать `None`,
  а не бросать исключение. Сервер сам решает, отдавать ли 404.
- **Slug уникален** — при импорте двух схем с одинаковым `meta.name`
  вторая должна получить суффикс (`sovy-pod-dubom-2`) или быть пропущена.
  Сейчас в файловой версии такой проблемы нет по определению,
  но в БД `UNIQUE(slug)` её создаст.

---

## 8. Частые вопросы

**Q: Я переименовал файл — схема перестала находиться по старому slug.**
Нет, не перестала. Slug берётся из `meta.name`, а не из имени файла.
Переименование файла вообще ни на что не влияет, кроме поля `file`
в `list_schemas()`.

**Q: Схема не появляется в `list_schemas()`.**
Проверь:
1. файл лежит именно в `schemas/`, а не рядом с проектом;
2. расширение `.json`;
3. JSON валиден (`python -m json.tool schemas/имя.json`);
4. в `meta.name` есть непустая строка.

Битые файлы молча пропускаются — в консоли будет строка
`[schemas] не удалось прочитать ...`.

**Q: Как получить полную схему, а не краткие метаданные?**
`get_schema(slug)` — она возвращает весь JSON целиком, включая `blocks`.

**Q: Можно ли редактировать схемы вручную?**
Да. Формат простой, любые правки валидного JSON подхватятся сразу.
Только не забудь пересчитать `stats` (это не критично, но полезно для UI).

**Q: Зачем нужен `_safe_path`, если это локальный проект?**
Привычка. Если однажды `slug` придёт из URL (`/api/schemas/<slug>`),
без защиты можно случайно открыть `../../etc/passwd`. Пусть лучше будет.