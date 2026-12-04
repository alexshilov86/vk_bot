# -*- coding: utf-8 -*-
"""Точка входа и маршрутизация сообщений бота ВК."""

import json
import time
import traceback
from datetime import datetime

import vk_api
from vk_api.bot_longpoll import VkBotEventType, VkBotLongPoll

from update_base_to_cache import upload_bases
from handlers import (
    nakl_info,
    nakl_search,
    ontheway_handling,
    other_handling,
    planned_handling,
    registration_handling,
    staff_search,
    staff_select,
    superuser_handling,
)
from specials import has_cyrillic, is_superuser, is_superuser_password
from storage import registrate_user, registration_reply
from vk_utils import send, set_waybill_button_mode

LOG_FILE = "log_bot"
_USER_NAMES = {}


def _request_text(text, payload):
    payload = payload or {}
    if payload.get("cmd"):
        number = payload.get("n")
        if number:
            return "кнопка %s: %s" % (payload.get("cmd"), number)
        return "кнопка %s" % payload.get("cmd")
    return text or ""


def _user_name(vk, user_id):
    if user_id in _USER_NAMES:
        return _USER_NAMES[user_id]
    name = ""
    try:
        people = vk.users.get(user_ids=user_id)
        if people:
            person = people[0]
            name = " ".join(
                part
                for part in (person.get("first_name"), person.get("last_name"))
                if part
            ).strip()
    except Exception as exc:
        print("имя пользователя:", type(exc).__name__, exc)
    if name:
        _USER_NAMES[user_id] = name
    return name or "-"


def _one_line(value):
    return str(value or "").replace("\t", " ").replace("\r", " ").replace("\n", " ").strip()


def log_request(vk, user_id, text):
    """Одна строка: время, имя, id, текст запроса. Ошибка записи бота не останавливает."""
    try:
        moment = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = "%s\t%s\t%s\t%s\n" % (
            moment,
            _one_line(_user_name(vk, user_id)),
            user_id,
            _one_line(text),
        )
        with open(LOG_FILE, "a", encoding="utf-8") as handle:
            handle.write(line)
    except Exception as exc:
        print("лог:", type(exc).__name__, exc)


COMMANDS = {
    "ontheway": ontheway_handling,
    "planned": planned_handling,
    "registration": registration_handling,
}

try:
    reault = upload_bases()
except Exception as exc:
    print("базы при старте не обновились:", type(exc).__name__, exc)
    reault = None


def command_name(text):
    value = str(text or "").strip()
    if value.startswith(("\\", "/")):
        value = value[1:].strip()
    lowered = value.lower()
    return lowered if lowered in COMMANDS else ""


def _field(obj, name):
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


def _payload(value):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            return {}
    return value if isinstance(value, dict) else {}


def _version_at_least(value, major=5, minor=103):
    parts = []
    for item in str(value or "").split("."):
        digits = "".join(char for char in item if char.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    while len(parts) < 2:
        parts.append(0)
    return (parts[0], parts[1]) >= (major, minor)


def _callbacks_ready(settings):
    events = (settings or {}).get("events") or {}
    return bool(events.get("message_event")) and _version_at_least(
        settings.get("api_version")
    )


def ensure_callback_events(vk, group_id):
    """Включает событие нажатия callback-кнопки. Иначе клик до бота не доходит."""
    try:
        current = vk.groups.getLongPollSettings(group_id=group_id)
    except Exception as exc:
        print("Long Poll прочитать не удалось:", type(exc).__name__, exc)
        current = {}
    events = current.get("events") or {}
    print(
        "Long Poll сейчас: message_event=%s, версия=%s"
        % (events.get("message_event"), current.get("api_version") or "не указана")
    )
    if _callbacks_ready(current):
        return True
    try:
        vk.groups.setLongPollSettings(
            group_id=group_id,
            enabled=1,
            api_version="5.199",
            message_new=1,
            message_allow=1,
            message_event=1,
        )
        current = vk.groups.getLongPollSettings(group_id=group_id)
    except Exception as exc:
        print("message_event включить не удалось:", type(exc).__name__, exc)
        return False
    return _callbacks_ready(current)


def handle_message(vk, user_id, peer_id, message):
    if isinstance(message, dict):
        text = str(message.get("text") or "").strip()
        payload = _payload(message.get("payload"))
    else:
        text = str(message or "").strip()
        payload = {}
    print("входящее:", repr(text), "payload:", payload, "от", user_id)
    log_request(vk, user_id, _request_text(text, payload))
    if payload.get("cmd") == "nakl":
        nakl_info(vk, user_id, peer_id, payload.get("n"))
        return
    if payload.get("cmd") == "staff":
        staff_select(vk, user_id, peer_id, payload.get("n"))
        return
    if len(text) == 5 and text.startswith("w"):
        result = registrate_user(user_id, text)
        print("регистрация:", result)
        send(vk, peer_id, registration_reply(result))
        return
    if is_superuser_password(text):
        superuser_handling(vk, user_id, peer_id)
        return
    command = command_name(text)
    if command:
        COMMANDS[command](vk, user_id, peer_id, text)
        return
    if text.isdigit():
        if len(text) < 4:
            send(vk, peer_id, "Введите не меньше 4 цифр номера накладной.")
            return
        nakl_search(vk, user_id, peer_id, text)
        return
    if has_cyrillic(text) and is_superuser(user_id):
        staff_search(vk, user_id, peer_id, text)
        return
    other_handling(vk, user_id, peer_id, text)


def handle_callback(vk, event):
    obj = event.object
    user_id = _field(obj, "user_id")
    peer_id = _field(obj, "peer_id")
    event_id = _field(obj, "event_id")
    payload = _payload(_field(obj, "payload"))
    print("кнопка:", payload, "от", user_id, "raw:", getattr(event, "raw", None))
    log_request(vk, user_id, _request_text("", payload))
    try:
        answer = {
            "event_id": event_id,
            "user_id": user_id,
            "peer_id": peer_id,
        }
        if payload.get("cmd") == "nakl":
            answer["event_data"] = json.dumps(
                {"type": "show_snackbar", "text": "Открываю накладную"},
                ensure_ascii=False,
            )
        elif payload.get("cmd") == "staff":
            answer["event_data"] = json.dumps(
                {"type": "show_snackbar", "text": "Сохраняю получателя"},
                ensure_ascii=False,
            )
        vk.messages.sendMessageEventAnswer(**answer)
    except Exception as exc:
        print("ответ на кнопку:", type(exc).__name__, exc)
    try:
        if payload.get("cmd") == "nakl":
            nakl_info(vk, user_id, peer_id, payload.get("n"))
        elif payload.get("cmd") == "staff":
            staff_select(vk, user_id, peer_id, payload.get("n"))
        elif peer_id:
            send(vk, peer_id, "Кнопка нажата, но команда не распознана.")
    except Exception as exc:
        print("ошибка кнопки:", type(exc).__name__, exc)
        if peer_id and payload.get("cmd") == "staff":
            send(vk, peer_id, "Не удалось сохранить получателя.")
        elif peer_id:
            send(vk, peer_id, "Не удалось открыть накладную.")


def main():
    try:
        import config
    except ImportError:
        print("Создайте config.py с vk_token и vk_group_id.")
        return
    session = vk_api.VkApi(token=config.vk_token)
    vk = session.get_api()
    if ensure_callback_events(vk, config.vk_group_id):
        set_waybill_button_mode("callback")
        print("Кнопки накладных: callback. Нажатие не пишет номер в чат.")
    else:
        set_waybill_button_mode("text")
        print("Кнопки накладных: обычные. Нажатие пришлёт номер сообщением.")
        print(
            "Чтобы клик не писал номер в чат: Управление → Настройки → "
            "Работа с API → Long Poll API → версия 5.199 и событие message_event."
        )
    longpoll = VkBotLongPoll(session, config.vk_group_id)
    print("Бот запущен. Остановите старую копию, если она ещё работает.")
    for event in longpoll.listen():
        try:
            if event.type == VkBotEventType.MESSAGE_ALLOW:
                send(vk, event.object["user_id"], "Выберите команду")
                continue
            if event.type == VkBotEventType.MESSAGE_EVENT:
                handle_callback(vk, event)
                continue
            if event.type != VkBotEventType.MESSAGE_NEW:
                continue
            message = event.object.message
            if not isinstance(message, dict):
                message = {}
            handle_message(
                vk,
                message.get("from_id"),
                message.get("peer_id"),
                message,
            )
        except Exception as exc:
            print("ошибка обработки:", type(exc).__name__, exc)


def run():
    delay = 5
    max_delay = 60
    while True:
        started = time.monotonic()
        try:
            main()
            return
        except KeyboardInterrupt:
            print("Остановка")
            return
        except Exception as exc:
            if time.monotonic() - started > 60:
                delay = 5
            print("бот остановился:", type(exc).__name__, exc)
            traceback.print_exc()
            print("перезапуск через", delay, "с")
            time.sleep(delay)
            delay = min(delay * 2, max_delay)


if __name__ == "__main__":
    run()
