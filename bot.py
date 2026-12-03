# -*- coding: utf-8 -*-
"""Точка входа и маршрутизация сообщений бота ВК."""

import json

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
)
from storage import registrate_user, registration_reply
from vk_utils import send

COMMANDS = {
    "ontheway": ontheway_handling,
    "planned": planned_handling,
    "registration": registration_handling,
}

reault = upload_bases()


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


def handle_message(vk, user_id, peer_id, text):
    text = str(text or "").strip()
    print("входящее:", repr(text), "от", user_id)
    if len(text) == 5 and text.startswith("w"):
        result = registrate_user(user_id, text)
        print("регистрация:", result)
        send(vk, peer_id, registration_reply(result))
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
    other_handling(vk, user_id, peer_id, text)


def handle_callback(vk, event):
    obj = event.object
    user_id = _field(obj, "user_id")
    peer_id = _field(obj, "peer_id")
    event_id = _field(obj, "event_id")
    payload = _payload(_field(obj, "payload"))
    print("кнопка:", payload, "от", user_id)
    try:
        vk.messages.sendMessageEventAnswer(
            event_id=event_id,
            user_id=user_id,
            peer_id=peer_id,
        )
    except Exception as exc:
        print("ответ на кнопку:", type(exc).__name__, exc)
    if payload.get("cmd") == "nakl":
        nakl_info(vk, user_id, peer_id, payload.get("n"))


def main():
    try:
        import config
    except ImportError:
        print("Создайте config.py с vk_token и vk_group_id.")
        return
    session = vk_api.VkApi(token=config.vk_token)
    vk = session.get_api()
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
            handle_message(
                vk,
                message.get("from_id"),
                message.get("peer_id"),
                message.get("text"),
            )
        except Exception as exc:
            print("ошибка обработки:", type(exc).__name__, exc)


if __name__ == "__main__":
    main()
