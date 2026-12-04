# -*- coding: utf-8 -*-
"""Обработчики команд бота."""

from specials import (
    MAX_STAFF_BUTTONS,
    activate_superuser,
    cyrillic_count,
    find_staff,
    resolve_staff_name,
    set_superuser_recipient,
    superuser_names,
)
from storage import is_registered, user_names
from vk_utils import require_registration, send, send_inline, staff_keyboard, waybill_keyboard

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



def refresh_cache_if_needed():
    """Перед чтением кэша скачивает таблицы, если need_update() это разрешает."""
    try:
        from update_base_to_cache import need_update, upload_bases
    except ImportError as exc:
        print("обновление базы недоступно:", exc)
        return
    try:
        if not need_update():
            return
        print("кэш устарел, обновляю базу")
        upload_bases()
    except Exception as exc:
        print("обновление базы:", type(exc).__name__, exc)


def _send_each(vk, peer_id, parts, empty_text):
    if not parts:
        send(vk, peer_id, empty_text)
        return
    for part in parts:
        send(vk, peer_id, part)


def _process_cargos(vk, user_id, peer_id, cmd_name, fetch_func, empty_prefix, empty_total):
    if not require_registration(vk, user_id, peer_id):
        return
    refresh_cache_if_needed()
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


def nakl_search(vk, user_id, peer_id, digits):
    """Ищет накладные по окончанию номера и показывает их inline-кнопками."""
    if not require_registration(vk, user_id, peer_id):
        return
    refresh_cache_if_needed()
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
    refresh_cache_if_needed()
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


def superuser_handling(vk, user_id, peer_id):
    """Пароль HRT13 добавляет id в bot_id_specials.json."""
    result = activate_superuser(user_id)
    print("суперпользователь:", user_id, result)
    if not result.get("ok"):
        send(vk, peer_id, "Не удалось сохранить суперпользователя. Попробуйте позже.")
        return
    names = ", ".join(result.get("names") or [])
    if result.get("already"):
        if names:
            send(
                vk,
                peer_id,
                "Вы уже суперпользователь. Сейчас отслеживаете: %s\n"
                "Напишите часть имени, чтобы сменить получателя." % names,
            )
        else:
            send(vk, peer_id, "Вы уже суперпользователь. Напишите часть имени получателя.")
        return
    send(vk, peer_id, "Пароль принят. Вы суперпользователь. Напишите часть имени получателя.")


def staff_search(vk, user_id, peer_id, text):
    """Подходящие получатели из staff_names.json — inline-кнопками."""
    query = str(text or "").strip()
    if cyrillic_count(query) < 2:
        send(vk, peer_id, "Введите хотя бы 2 буквы имени получателя.")
        return
    exact = resolve_staff_name(query)
    if exact:
        staff_select(vk, user_id, peer_id, exact)
        return
    try:
        names, error = find_staff(query)
    except OSError as exc:
        print("поиск получателя:", type(exc).__name__, exc)
        send(vk, peer_id, "Не удалось прочитать список получателей.")
        return
    if error:
        print("поиск получателя:", error)
        send(vk, peer_id, "Не удалось прочитать список получателей.")
        return
    if not names:
        send(vk, peer_id, "Получатели по запросу «%s» не найдены." % query)
        return
    shown = names[:MAX_STAFF_BUTTONS]
    lines = ["Найдено получателей: %s." % len(names)]
    if len(names) > len(shown):
        lines.append("Показаны первые %s. Уточните запрос." % len(shown))
    lines.append("Нажмите получателя:")
    send_inline(vk, peer_id, "\n".join(lines), staff_keyboard(shown))
    send(vk, peer_id, "Получатель выбирается кнопкой в сообщении выше.")


def staff_select(vk, user_id, peer_id, name):
    """Сохраняет выбранного получателя и сообщает, кого теперь отслеживать."""
    result = set_superuser_recipient(user_id, name)
    print("выбор получателя:", user_id, result)
    if not result.get("ok"):
        if result.get("error") == "пользователь не является суперпользователем":
            send(vk, peer_id, "Сначала отправьте пароль суперпользователя.")
            return
        send(vk, peer_id, "Не удалось сохранить получателя. Выберите его кнопкой ещё раз.")
        return
    current = ", ".join(superuser_names(user_id)) or result.get("name")
    if result.get("created"):
        send(vk, peer_id, "Теперь вы отслеживаете: %s" % current)
        return
    send(vk, peer_id, "Теперь вы отслеживаете: %s\nПрежний список заменён." % current)


def other_handling(vk, user_id, peer_id, text):
    send(
        vk,
        peer_id,
        "Команда не распознана. Отправьте код доступа, номер накладной или выберите кнопку.",
    )
