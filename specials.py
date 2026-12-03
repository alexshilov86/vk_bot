# -*- coding: utf-8 -*-
"""Суперпользователь и поиск получателя по staff_names.json."""

import json
import os
import re

from storage import set_tracked_names

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SPECIALS_FILE = os.path.join(BASE_DIR, "bot_id_specials.json")
STAFF_FILE = os.path.join(BASE_DIR, "staff_names.json")
SUPERUSER_PASSWORD = "HRT13"
MAX_STAFF_BUTTONS = 10


def has_cyrillic(text):
    return any("\u0400" <= char <= "\u04FF" for char in str(text or ""))


def cyrillic_count(text):
    return sum(1 for char in str(text or "") if "\u0400" <= char <= "\u04FF")


def is_superuser_password(text):
    return str(text or "").strip().upper() == SUPERUSER_PASSWORD


def _norm(value):
    text = str(value or "").replace("Ё", "Е").replace("ё", "е")
    return re.sub(r"\s+", " ", text).strip().casefold()


def _read_json(path, default):
    if not os.path.exists(path):
        return default, None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle), None
    except json.JSONDecodeError as exc:
        return None, "не удалось прочитать %s: %s" % (os.path.basename(path), exc)
    except OSError as exc:
        return None, "не удалось открыть %s: %s" % (os.path.basename(path), exc)


def _write_json(path, data):
    temporary = path + ".tmp"
    with open(temporary, "w", encoding="utf-8") as handle:
        json.dump(data, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    os.replace(temporary, path)


def _same_id(left, right):
    return str(left).strip() == str(right).strip()


def _names_of(entry):
    raw = entry.get("reg_name", entry.get("names", []))
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, list):
        return []
    names = []
    for item in raw:
        name = str(item).strip()
        if name and name not in names:
            names.append(name)
    return names


def _load_specials():
    data, error = _read_json(SPECIALS_FILE, {"bot_manager_id_reg": []})
    if error:
        return None, error
    if not isinstance(data, dict):
        return None, "bot_id_specials.json должен быть объектом"
    records = data.get("bot_manager_id_reg", [])
    if isinstance(records, dict):
        records = [records]
    if not isinstance(records, list):
        return None, "bot_manager_id_reg должен быть списком"
    clean = []
    for item in records:
        if not isinstance(item, dict) or "user_id" not in item:
            continue
        clean.append({
            "user_id": item.get("user_id"),
            "reg_name": _names_of(item),
        })
    data["bot_manager_id_reg"] = clean
    return data, None


def _find_special(data, user_id):
    for entry in data.get("bot_manager_id_reg", []):
        if _same_id(entry.get("user_id"), user_id):
            return entry
    return None


def _load_staff():
    data, error = _read_json(STAFF_FILE, None)
    if error:
        return None, error
    if data is None:
        return None, "файл staff_names.json не найден"
    if not isinstance(data, list):
        return None, "staff_names.json должен быть списком имён"
    names = []
    seen = set()
    for item in data:
        name = str(item).strip()
        folded = _norm(name)
        if not folded or folded in seen:
            continue
        seen.add(folded)
        names.append(name)
    return names, None


def is_superuser(user_id):
    data, error = _load_specials()
    if error or not data:
        return False
    return _find_special(data, user_id) is not None


def superuser_names(user_id):
    data, error = _load_specials()
    if error or not data:
        return []
    entry = _find_special(data, user_id)
    if entry is None:
        return []
    return list(entry.get("reg_name") or [])


def activate_superuser(user_id):
    """Добавляет id в bot_id_specials.json. Уже записанный id не дублирует."""
    result = {
        "ok": False,
        "already": False,
        "names": [],
        "error": None,
    }
    data, error = _load_specials()
    if error:
        result["error"] = error
        return result
    entry = _find_special(data, user_id)
    if entry is not None:
        result["ok"] = True
        result["already"] = True
        result["names"] = list(entry.get("reg_name") or [])
        return result
    data["bot_manager_id_reg"].append({
        "user_id": str(user_id).strip(),
        "reg_name": [],
    })
    try:
        _write_json(SPECIALS_FILE, data)
    except OSError as exc:
        result["error"] = "не удалось записать bot_id_specials.json: %s" % exc
        return result
    result["ok"] = True
    return result


def find_staff(query):
    """Имена из staff_names.json, в которых есть все слова запроса."""
    names, error = _load_staff()
    if error:
        return [], error
    needle = _norm(query)
    words = [word for word in needle.split() if word]
    if not words:
        return [], None
    matched = []
    for name in names:
        folded = _norm(name)
        if all(word in folded for word in words):
            matched.append(name)

    def sort_key(name):
        folded = _norm(name)
        return (
            0 if folded.startswith(needle) else 1,
            0 if words and folded.startswith(words[0]) else 1,
            folded,
        )

    matched.sort(key=sort_key)
    return matched, None


def resolve_staff_name(name):
    """Возвращает имя из списка, если оно совпадает целиком."""
    target = _norm(name)
    if not target:
        return None
    names, error = _load_staff()
    if error or not names:
        return None
    for item in names:
        if _norm(item) == target:
            return item
    return None


def set_superuser_recipient(user_id, name):
    """Записывает получателя суперпользователю и в registered_users.json."""
    result = {
        "ok": False,
        "name": "",
        "created": False,
        "error": None,
    }
    if not is_superuser(user_id):
        result["error"] = "пользователь не является суперпользователем"
        return result
    canonical = resolve_staff_name(name)
    if not canonical:
        result["error"] = "получатель не найден в staff_names.json"
        return result
    data, error = _load_specials()
    if error:
        result["error"] = error
        return result
    entry = _find_special(data, user_id)
    if entry is None:
        result["error"] = "пользователь не является суперпользователем"
        return result
    entry["reg_name"] = [canonical]
    try:
        _write_json(SPECIALS_FILE, data)
    except OSError as exc:
        result["error"] = "не удалось записать bot_id_specials.json: %s" % exc
        return result
    saved = set_tracked_names(user_id, [canonical])
    if not saved.get("ok"):
        result["error"] = saved.get("error") or "не удалось обновить registered_users.json"
        return result
    result["ok"] = True
    result["name"] = canonical
    result["created"] = bool(saved.get("created"))
    return result
