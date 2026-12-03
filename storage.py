# -*- coding: utf-8 -*-
"""Работа с файлами passwords.json и registered_users.json."""

import json
import os
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PASSWORDS_FILE = os.path.join(BASE_DIR, "passwords.json")
REGISTERED_USERS_FILE = os.path.join(BASE_DIR, "registered_users.json")


def _read_json(path, default):
    if not os.path.exists(path):
        if default is None:
            return None, "файл passwords.json не найден"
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


def _as_user_id(value):
    text = str(value).strip()
    if text.lstrip("-").isdigit():
        return int(text)
    return value


def _names_from_entry(entry):
    raw = entry.get("name", entry.get("names", []))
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


def _load_registered():
    data, error = _read_json(REGISTERED_USERS_FILE, [])
    if error:
        return None, error
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        return None, "registered_users.json должен быть списком"
    records = []
    for item in data:
        if isinstance(item, int):
            records.append({
                "vk_user_id": item,
                "names": [],
                "registration_date": "",
            })
            continue
        if not isinstance(item, dict) or "vk_user_id" not in item:
            continue
        raw_names = item.get("names", item.get("name", []))
        if isinstance(raw_names, str):
            raw_names = [raw_names]
        if not isinstance(raw_names, list):
            raw_names = []
        records.append({
            "vk_user_id": _as_user_id(item.get("vk_user_id")),
            "names": [str(name).strip() for name in raw_names if str(name).strip()],
            "registration_date": item.get("registration_date") or "",
        })
    return records, None


def _find_user(records, user_id):
    user_id = _as_user_id(user_id)
    for record in records:
        if record.get("vk_user_id") == user_id:
            return record
    return None


def user_names(user_id):
    records, error = _load_registered()
    if error or not records:
        return []
    record = _find_user(records, user_id)
    if record is None:
        return []
    return list(record.get("names") or [])


def is_registered(user_id):
    records, error = _load_registered()
    if error or not records:
        return False
    return _find_user(records, user_id) is not None


def set_tracked_names(user_id, names):
    """Заменяет список отслеживания. Если пользователя нет — добавляет запись."""
    user_id = _as_user_id(user_id)
    clean = []
    for item in names or []:
        name = str(item).strip()
        if name and name not in clean:
            clean.append(name)
    result = {
        "ok": False,
        "created": False,
        "names": clean,
        "error": None,
    }
    records, error = _load_registered()
    if error:
        result["error"] = error
        return result
    existing = _find_user(records, user_id)
    now = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    if existing is None:
        records.append({
            "vk_user_id": user_id,
            "names": clean,
            "registration_date": now,
        })
        result["created"] = True
    else:
        existing["names"] = clean
        if not existing.get("registration_date"):
            existing["registration_date"] = now
    try:
        _write_json(REGISTERED_USERS_FILE, records)
    except OSError as exc:
        result["error"] = "не удалось записать registered_users.json: %s" % exc
        return result
    result["ok"] = True
    return result


def registrate_user(user_id, password):
    """Ищет код в passwords.json и записывает пользователя в registered_users.json."""
    user_id = _as_user_id(user_id)
    password = str(password or "").strip()
    result = {
        "status": "пароль не найден",
        "names": [],
        "vk_user_id": user_id,
        "registration_date": None,
        "already_registered": False,
        "registered": False,
        "names_updated": False,
        "error": None,
    }
    passwords, error = _read_json(PASSWORDS_FILE, None)
    if error or passwords is None:
        result["status"] = "ошибка"
        result["error"] = error or "файл passwords.json не найден"
        return result
    if isinstance(passwords, dict):
        passwords = [passwords]
    if not isinstance(passwords, list):
        result["status"] = "ошибка"
        result["error"] = "passwords.json должен быть списком"
        return result
    entry = None
    for item in passwords:
        if isinstance(item, dict) and str(item.get("password", "")).strip() == password:
            entry = item
            break
    records, error = _load_registered()
    if error:
        result["status"] = "ошибка"
        result["error"] = error
        return result
    existing = _find_user(records, user_id)
    if existing is not None:
        result["already_registered"] = True
        result["registered"] = True
        result["names"] = list(existing.get("names") or [])
        result["registration_date"] = existing.get("registration_date") or None
    if entry is None:
        return result
    names = _names_from_entry(entry)
    now = datetime.now().strftime("%d.%m.%Y %H:%M:%S")
    if existing is None:
        records.append({
            "vk_user_id": user_id,
            "names": names,
            "registration_date": now,
        })
        result["registration_date"] = now
    else:
        if list(existing.get("names") or []) != names:
            existing["names"] = names
            result["names_updated"] = True
        if not existing.get("registration_date"):
            existing["registration_date"] = now
        result["registration_date"] = existing.get("registration_date") or now
    try:
        _write_json(REGISTERED_USERS_FILE, records)
    except OSError as exc:
        result["status"] = "ошибка"
        result["error"] = "не удалось записать registered_users.json: %s" % exc
        result["registered"] = existing is not None
        return result
    result["status"] = "пароль найден"
    result["names"] = names
    result["registered"] = True
    return result


def registration_reply(result):
    if result.get("status") == "ошибка":
        return "Не удалось проверить пароль. Попробуйте позже."
    names = ", ".join(result.get("names") or [])
    if result.get("status") == "пароль не найден":
        if result.get("already_registered"):
            return "Пароль не найден. Прежняя регистрация сохранена."
        return "Пароль не найден."
    if not names:
        names = "список пуст"
    if result.get("names_updated"):
        return "Пароль найден. Список отслеживания обновлён: %s" % names
    if result.get("already_registered"):
        return "Вы уже зарегистрированы. Отслеживание: %s" % names
    return "Пароль найден. Вы зарегистрированы. Отслеживание: %s" % names
