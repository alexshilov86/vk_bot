# -*- coding: utf-8 -*-
"""Клавиатура и отправка сообщений ВКонтакте."""

import json
import random

from vk_api.keyboard import VkKeyboard, VkKeyboardColor

from storage import is_registered

MAX_INLINE_BUTTONS = 10
# callback — клик не пишет текст в чат, но ВК должен присылать message_event.
# text — клик приходит обычным сообщением и работает без этой настройки.
WAYBILL_BUTTON_MODE = "text"


def set_waybill_button_mode(mode):
    global WAYBILL_BUTTON_MODE
    WAYBILL_BUTTON_MODE = "callback" if mode == "callback" else "text"


def bottom_keyboard():
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button("ontheway", color=VkKeyboardColor.PRIMARY)
    keyboard.add_button("planned", color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button("registration", color=VkKeyboardColor.SECONDARY)
    return keyboard.get_keyboard()


def _choice_keyboard(items, cmd, color):
    """Inline-кнопки. В payload остаётся полное значение, даже если подпись обрезана."""
    buttons = []
    for item in list(items)[:MAX_INLINE_BUTTONS]:
        full = str(item).replace("\n", " ").strip() or "выбор"
        label = full if len(full) <= 40 else full[:37] + "..."
        payload = json.dumps({"cmd": cmd, "n": full}, ensure_ascii=False)
        if len(payload.encode("utf-8")) > 255:
            continue
        buttons.append(
            [
                {
                    "action": {
                        "type": WAYBILL_BUTTON_MODE,
                        "label": label,
                        "payload": payload,
                    },
                    "color": color,
                }
            ]
        )
    return json.dumps({"inline": True, "buttons": buttons}, ensure_ascii=False)


def waybill_keyboard(numbers):
    """Inline-кнопки найденных накладных."""
    return _choice_keyboard(numbers, "nakl", "primary")


def staff_keyboard(names):
    """Inline-кнопки найденных получателей."""
    return _choice_keyboard(names, "staff", "positive")


def _clip(text):
    message = str(text or "").strip() or "Пустой ответ."
    if len(message) > 4000:
        message = message[:3990] + "\n…"
    return message


def send(vk, peer_id, text):
    """Отправляет ответ с нижней клавиатурой и обрезает текст по лимиту ВК."""
    vk.messages.send(
        peer_id=peer_id,
        message=_clip(text),
        keyboard=bottom_keyboard(),
        random_id=random.randint(1, 2 ** 31 - 1),
    )


def send_inline(vk, peer_id, text, keyboard):
    """Сообщение с inline-кнопками. Нижнюю клавиатуру это сообщение не ставит."""
    vk.messages.send(
        peer_id=peer_id,
        message=_clip(text),
        keyboard=keyboard,
        random_id=random.randint(1, 2 ** 31 - 1),
    )


def require_registration(vk, user_id, peer_id):
    if is_registered(user_id):
        return True
    send(vk, peer_id, "Сначала отправьте код доступа.")
    return False
