"""
Хранилище схем (пока — папка schemas/ с JSON-файлами в корне проекта).

Позже переедет в SQLite. Тогда нужно будет переписать только
тела функций (list_schemas, get_schema, schema_exists) —
сигнатуры и формат ответа останутся прежними, поэтому
server.py и фронтенд менять не придётся.

Публичный API модуля:
    list_schemas()            -> list[dict]   — краткие метаданные всех схем
    get_schema(slug)          -> dict | None  — полная схема по идентификатору
    schema_exists(slug)       -> bool
    make_slug(name)           -> str          — «Совы под дубом» -> «sovy-pod-dubom»
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

BASE_DIR    = Path(__file__).resolve().parent.parent   # корень проекта (.../project)
SCHEMAS_DIR = BASE_DIR / "schemas"                     # .../project/schemas


# ------------------------- Транслитерация -------------------------
# Нужна, чтобы из «Совы под дубом» получить безопасный slug.
# Если потом захочется положить в БД с UNIQUE-полем slug — пригодится.

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e",
    "ж": "zh", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
    "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u",
    "ф": "f", "х": "h", "ц": "ts", "ч": "ch", "ш": "sh", "щ": "sch",
    "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu", "я": "ya",
}


def _translit(text: str) -> str:
    out = []
    for ch in text.lower():
        out.append(_TRANSLIT.get(ch, ch))
    return "".join(out)


def make_slug(name: str) -> str:
    """'Совы под дубом' -> 'sovy-pod-dubom'."""
    if not name:
        return ""
    s = _translit(name)
    s = unicodedata.normalize("NFKD", s)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return s.strip("-")


# --------------------------- Утилиты ---------------------------

def _ensure_dir() -> None:
    SCHEMAS_DIR.mkdir(exist_ok=True)


def _safe_path(slug_or_filename: str) -> Path | None:
    """Защита от path traversal. Принимает slug или имя файла с .json."""
    if not slug_or_filename:
        return None
    name = slug_or_filename.strip()
    if not name.endswith(".json"):
        name += ".json"
    # никаких .., /, \
    if "/" in name or "\\" in name or ".." in name:
        return None
    return SCHEMAS_DIR / name


def _iter_files() -> list[Path]:
    _ensure_dir()
    return sorted(SCHEMAS_DIR.glob("*.json"))


def _read_json(path: Path) -> dict | None:
    try:
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"[schemas] не удалось прочитать {path.name}: {e}")
        return None


# --------------------------- Публичный API ---------------------------

def list_schemas() -> list[dict]:
    """
    Краткие метаданные всех схем — без blocks/lines,
    чтобы список грузился быстро даже при сотнях файлов.

    Возвращает список словарей вида:
        {
            "slug":   "sovy-pod-dubom",
            "file":   "Совы под дубом.json",
            "name":   "Совы под дубом",
            "createdAt": "...",
            "canvas": {"sizeX":44,"sizeY":48,...},
            "stats":  {"blocks":475,"lines":0,"colors":4}
        }
    """
    result: list[dict] = []
    for path in _iter_files():
        data = _read_json(path)
        if not data:
            continue
        meta   = data.get("meta", {}) or {}
        canvas = data.get("canvas", {}) or {}
        stats  = data.get("stats", {}) or {}

        display_name = meta.get("name") or path.stem
        result.append({
            "slug":      make_slug(display_name) or path.stem,
            "file":      path.name,
            "name":      display_name,
            "createdAt": meta.get("createdAt"),
            "generator": meta.get("generator"),
            "canvas":    canvas,
            "stats":     stats,
        })
    return result


def get_schema(slug_or_filename: str) -> dict | None:
    """
    Полная схема (включая blocks и lines).
    Принимает slug ('sovy-pod-dubom') или имя файла ('Совы под дубом.json').
    """
    # 1) точное имя файла
    path = _safe_path(slug_or_filename)
    if path and path.exists():
        return _read_json(path)

    # 2) поиск по slug, вычисленному из meta.name
    target_slug = make_slug(slug_or_filename)
    if not target_slug:
        return None
    for p in _iter_files():
        data = _read_json(p)
        if not data:
            continue
        name = (data.get("meta", {}) or {}).get("name") or p.stem
        if make_slug(name) == target_slug:
            return data
    return None


def schema_exists(slug_or_filename: str) -> bool:
    return get_schema(slug_or_filename) is not None