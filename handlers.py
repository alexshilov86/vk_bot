# -*- coding: utf-8 -*-
"""Обработчики команд бота."""

from storage import is_registered, user_names
from vk_utils import require_registration, send

try:
    from ontheway_cargos import ontheway_cargos_for_name
    from planned_cargos import planned_cargos_for_name
    from cargos_to_message import cargos_to_message
    CARGOS_AVAILABLE = True
except ImportError:
    CARGOS_AVAILABLE = False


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
    send(vk, peer_id, "\n\n".join(parts) or empty_total)


def ontheway_handling(vk, user_id, peer_id, text):
    _process_cargos(
        vk,
        user_id,
        peer_id,
        cmd_name="ontheway",
        fetch_func=ontheway_cargos_for_name if CARGOS_AVAILABLE else None,
        empty_prefix="В пути",
        empty_total="В пути ничего нет.",
    )


def planned_handling(vk, user_id, peer_id, text):
    _process_cargos(
        vk,
        user_id,
        peer_id,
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


def nakl_info(vk, user_id, peer_id, number):
    """Заготовка: пользователь прислал только цифры — номер накладной."""
    send(vk, peer_id, "Накладная %s принята." % number)


def other_handling(vk, user_id, peer_id, text):
    send(
        vk,
        peer_id,
        "Команда не распознана. Отправьте код доступа, номер накладной или выберите кнопку.",
    )
