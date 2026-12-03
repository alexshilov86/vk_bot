# -*- coding: utf-8 -*-
"""Обработчики команд бота."""

from storage import is_registered, user_names
from vk_utils import require_registration, send, send_inline, waybill_keyboard

try:
    from ontheway_cargos import ontheway_cargos_for_name
    from planned_cargos import planned_cargos_for_name
    from cargos_to_message import cargos_to_message
    CARGOS_AVAILABLE = True
except ImportError:
    CARGOS_AVAILABLE = False

try:
    from nakl_cargos import cargo_for_waybill, find_waybills
    NAKL_AVAILABLE = True
except ImportError:
    NAKL_AVAILABLE = False


def _send_each(vk, peer_id, parts, empty_text):
    if not parts:
        send(vk, peer_id, empty_text)
        return
    for part in parts:
        send(vk, peer_id, part)


def _process_cargos(vk, user_id, peer_id, cmd_name, fetch_func, empty_prefix, empty_total):
    if not require_registration(vk, user_id, peer_id):
        return
    names = user_names(user_id)
    if not CARGOS_AVAILABLE:
        send(vk, peer_id, "Команда %s принята. Отслеживание: %s" % (cmd_name, ", ".join(names)))
        return
    parts = []
    for name in names:
        cargos = fetch_func(name)
        messages = cargos_to_message(cargos, by_projects=True)
        if not messages:
            parts.append("%s для %s ничего нет." % (empty_prefix, name))
        else:
            parts.extend(messages)
    _send_each(vk, peer_id, parts, empty_total)


def ontheway_handling(vk, user_id, peer_id, text):
    _process_cargos(
        vk, user_id, peer_id,
        cmd_name="ontheway",
        fetch_func=ontheway_cargos_for_name if CARGOS_AVAILABLE else None,
        empty_prefix="В пути",
        empty_total="В пути ничего нет.",
    )


def planned_handling(vk, user_id, peer_id, text):
    _process_cargos(
        vk, user_id, peer_id,
        cmd_name="planned",
        fetch_func=planned_cargos_for_name if CARGOS_AVAILABLE else None,
        empty_prefix="В заявках",
        empty_total="В заявках ничего нет.",
    )


def registration_handling(vk, user_id, peer_id, text):
    if not is_registered(user_id):
        send(vk, peer_id, "Вы не зарегистрированы. Отправьте код доступа из 5 символов.")
        return
    names = ", ".join(user_names(user_id)) or "список пуст"
    send(vk, peer_id, "Отслеживание: %s\nЧтобы сменить список, отправьте новый код." % names)


def nakl_search(vk, user_id, peer_id, digits):
    """Ищет накладные по окончанию номера и показывает их inline-кнопками."""
    if not require_registration(vk, user_id, peer_id):
        return
    if not NAKL_AVAILABLE:
        send(vk, peer_id, "Поиск накладных недоступен: нет файла nakl_cargos.py.")
        return
    try:
        numbers = find_waybills(digits)
    except FileNotFoundError:
        send(vk, peer_id, "База ещё не загружена.")
        return
    except (OSError, ValueError) as exc:
        print("поиск накладной:", type(exc).__name__, exc)
        send(vk, peer_id, "Не удалось прочитать базу.")
        return
    if not numbers:
        send(vk, peer_id, "Накладные, оканчивающиеся на %s, не найдены." % digits)
        return
    shown = numbers[:10]
    lines = ["Найдено накладных: %s." % len(numbers)]
    if len(numbers) > len(shown):
        lines.append("Показаны первые %s. Введите больше цифр." % len(shown))
    lines.append("Нажмите номер:")
    send_inline(vk, peer_id, "\n".join(lines), waybill_keyboard(shown))
    send(vk, peer_id, "Номер выбирается кнопкой в сообщении выше.")


def nakl_info(vk, user_id, peer_id, number):
    """Строки выбранной накладной склеивает и отправляет отдельным сообщением."""
    if not require_registration(vk, user_id, peer_id):
        return
    number = str(number or "").strip()
    if not number or not NAKL_AVAILABLE:
        send(vk, peer_id, "Накладная не выбрана.")
        return
    try:
        cargo = cargo_for_waybill(number)
    except FileNotFoundError:
        send(vk, peer_id, "База ещё не загружена.")
        return
    except (OSError, ValueError) as exc:
        print("накладная:", type(exc).__name__, exc)
        send(vk, peer_id, "Не удалось прочитать базу.")
        return
    if not cargo:
        send(vk, peer_id, "Накладная %s не найдена." % number)
        return
    if not CARGOS_AVAILABLE:
        send(vk, peer_id, "Накладная %s найдена, но нет cargos_to_message.py." % number)
        return
    messages = cargos_to_message([cargo], by_projects=True)
    _send_each(vk, peer_id, messages, "По накладной %s нет данных." % number)


def other_handling(vk, user_id, peer_id, text):
    send(
        vk, peer_id,
        "Команда не распознана. Отправьте код доступа, номер накладной или выберите кнопку.",
    )
