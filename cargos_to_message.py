import json


def _is_missing(value):
    if value is None:
        return True
    text = str(value).strip()
    return text == "" or text.lower() in {"none", "null", "nan"}


def _text(value):
    if _is_missing(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def _project_number(item):
    if not isinstance(item, dict):
        return ""
    for key in ("project", "project_number", "проект"):
        value = _text(item.get(key))
        if value:
            return value
    return ""


def _article(item):
    if not isinstance(item, dict):
        return ""
    for key in ("art", "article", "артикул"):
        value = _text(item.get(key))
        if value:
            return value
    return ""


def _count(item):
    if not isinstance(item, dict):
        return ""
    value = item.get("count", item.get("количество"))
    if _is_missing(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, int):
        return str(value)
    text = str(value).strip().replace(",", ".")
    try:
        number = float(text)
    except ValueError:
        return str(value).strip()
    if number.is_integer():
        return str(int(number))
    return str(number).replace(".", ",")


def _materials(cargo):
    materials = cargo.get("материалы")
    if isinstance(materials, dict):
        return materials
    return {}


def _project_numbers(materials):
    numbers = []
    for item in materials.get("all_cargos") or []:
        number = _project_number(item)
        if number and number not in numbers:
            numbers.append(number)
    return numbers


def _is_reshipment(materials):
    value = materials.get("is_dosylka")
    if isinstance(value, bool):
        return value
    return _text(value).casefold() in {"true", "1", "да", "yes"}


def _flat_items(materials):
    totals = {}
    order = []
    for project in materials.get("all_cargos") or []:
        if not isinstance(project, dict):
            continue
        for item in project.get("project_cargos") or []:
            article = _article(item)
            if not article:
                continue
            count = _count(item)
            if article not in totals:
                totals[article] = 0
                order.append(article)
            try:
                totals[article] += int(count) if count else 0
            except ValueError:
                totals[article] = count
    lines = []
    for article in order:
        count = totals[article]
        suffix = f" — {count}" if count != "" else ""
        lines.append(f"• {article}{suffix}")
    return lines


def _project_blocks(materials):
    blocks = []
    for project in materials.get("all_cargos") or []:
        if not isinstance(project, dict):
            continue
        number = _project_number(project)
        title = f"Проект {number}" if number else "Проект"
        lines = [title]
        for item in project.get("project_cargos") or []:
            article = _article(item)
            if not article:
                continue
            count = _count(item)
            suffix = f" — {count}" if count else ""
            lines.append(f"• {article}{suffix}")
        if len(lines) > 1:
            blocks.append("\n\n".join(lines))
    return blocks


def _header_lines(cargo):
    materials = _materials(cargo)
    projects = ", ".join(_project_numbers(materials))
    fields = [
        ("Получатель", cargo.get("получатель")),
        ("Город назначения", cargo.get("город_назначения")),
        ("Дата отгрузки", cargo.get("дата_отгрузки")),
        ("Плановая дата доставки", cargo.get("плановая_дата_доставки")),
        ("Статус", cargo.get("статус")),
        ("Объем", cargo.get("объем")),
        ("Номер накладной", cargo.get("номер_накладной")),
        ("Проекты", projects),
        ("Перевозчик", cargo.get("перевозчик")),
    ]
    lines = []
    for title, value in fields:
        text = _text(value)
        if text:
            lines.append(f"{title}: {text}")
    if _is_reshipment(materials):
        lines.append("Досылка: да")
    return lines


def cargos_to_message(cargos, by_projects=False):
    """Формирует сообщения для чата по списку отправлений.

    by_projects=False — материалы одним списком.
    by_projects=True — материалы сгруппированы по проектам.
    """
    if isinstance(cargos, str):
        cargos = json.loads(cargos)
    if not isinstance(cargos, list):
        raise TypeError("Ожидается список отправлений")

    messages = []
    for cargo in cargos:
        if not isinstance(cargo, dict):
            continue
        lines = _header_lines(cargo)
        materials = _materials(cargo)
        if by_projects:
            material_text = "\n\n".join(_project_blocks(materials))
        else:
            material_text = "\n\n".join(_flat_items(materials))
        if material_text:
            if lines:
                lines.append("")
            lines.append("Материалы:")
            lines.append(material_text)
        text = "\n".join(lines).strip()
        if text:
            messages.append(text)
    return messages
