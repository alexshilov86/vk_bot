# -*- coding: utf-8 -*-
"""Клавиатура и отправка сообщений ВКонтакте."""

import random
from vk_api.keyboard import VkKeyboard, VkKeyboardColor
from storage import is_registered


def bottom_keyboard():
    keyboard = VkKeyboard(one_time=False, inline=False)
    keyboard.add_button("ontheway", color=VkKeyboardColor.PRIMARY)
    keyboard.add_button("planned", color=VkKeyboardColor.PRIMARY)
    keyboard.add_line()
    keyboard.add_button("registration", color=VkKeyboardColor.SECONDARY)
    return keyboard.get_keyboard()


def send(vk, peer_id, text):
    """Отправляет ответ с нижней клавиатурой и обрезает текст по лимиту ВК."""
    message = str(text or "").strip() or "Пустой ответ."
    if len(message) > 4000:
        message = message[:3990] + "\n…"
    vk.messages.send(
        peer_id=peer_id,
        message=message,
        keyboard=bottom_keyboard(),
        random_id=random.randint(1, 2 ** 31 - 1),
    )


def require_registration(vk, user_id, peer_id):
    if is_registered(user_id):
        return True
    send(vk, peer_id, "Сначала отправьте код доступа.")
    return False
