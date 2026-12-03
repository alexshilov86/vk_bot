import json
from datetime import datetime, timedelta


CACHE_FILE = "cached_data.json"

DELIVERED = {"доставлен", "доставлено"}


def planned_cargos_for_name(name, cache_file=CACHE_FILE):
    """Строки planned_data для получателя name.

    Каждая строка — отдельное отправление. Объекты такие же,
    как у ontheway_cargos_for_name. Статус «доставлен» пропускается.
    """
    wanted = _norm(name)
    if not wanted:
        return []

    with open(cache_file, "r", encoding="utf-8") as file:
        cache = json.load(file)

    rows = cache.get("planned_data") or []
    if not rows:
        return []

    header = rows[0]
    columns = _columns(header)
    cargos = []
    for row in rows[1:]:
        if _is_header(row):
            continue
        recipient = _text(row, columns.get("получатель"))
        if wanted not in _norm(recipient):
            continue
        status = _text(row, columns.get("статус"))
        if _norm(status).rstrip(".") in DELIVERED:
            continue
        cargos.append(_cargo(row, columns, recipient, status))
    return cargos


def _cargo(row, columns, recipient, status):
    carrier = _text(row, columns.get("перевозчик1")) or _text(row, columns.get("перевозчик2"))
    materials = _materials(_raw(row, columns.get("материалы")), _text(row, columns.get("город_назначения")))
    return {
        "город_отправления": _text(row, columns.get("город_отправления")),
        "город_назначения": _text(row, columns.get("город_назначения")),
        "адрес": _text(row, columns.get("адрес")),
        "получатель": recipient,
        "дата_отгрузки": _date(_raw(row, columns.get("дата_отгрузки"))),
        "плановая_дата_доставки": _plan_date(row, columns),
        "статус": status,
        "объем": _plain(_raw(row, columns.get("объем"))),
        "номер_накладной": _plain(_raw(row, columns.get("накладная"))),
        "перевозчик": carrier,
        "материалы": materials,
    }


def _plan_date(row, columns):
    for key in ("план1", "план2", "расчетная"):
        value = _date(_raw(row, columns.get(key)))
        if value:
            return value
    return ""


def _columns(header):
    names = {
        "город отправления": "город_отправления",
        "город назначения": "город_назначения",
        "адрес грузополучателя": "адрес",
        "грузополучатель": "получатель",
        "№ эксп. поруч.": "накладная",
        "статус доставки": "статус",
        "фактическая дата отгрузки": "дата_отгрузки",
        "расчетная дата доставки": "расчетная",
        "перевозчик 1": "перевозчик1",
        "плановая дата доставки 1": "план1",
        "перевозчик 2": "перевозчик2",
        "плановая дата доставки 2": "план2",
        "объем": "объем",
    }
    found = {}
    for index, title in enumerate(header):
        key = names.get(_norm(title))
        if key and key not in found:
            found[key] = index
    if "материалы" not in found:
        volume = found.get("объем")
        if volume is not None and volume + 1 < len(header):
            found["материалы"] = volume + 1
    return found


def _materials(raw, city):
    projects = []
    by_project = {}
    is_extra = False
    receiver_city = city
    for item in _json_objects(raw):
        if _as_bool(item.get("is_dosylka")):
            is_extra = True
        if item.get("reciver_city"):
            receiver_city = str(item.get("reciver_city")).strip()
        for project in item.get("all_cargos") or []:
            number = str(project.get("project") or "").strip()
            if number not in by_project:
                bucket = {"project": number, "project_cargos": []}
                by_project[number] = bucket
                projects.append(bucket)
            arts = {cargo["art"]: cargo for cargo in by_project[number]["project_cargos"]}
            for cargo in project.get("project_cargos") or []:
                art = str(cargo.get("art") or "").strip()
                if not art:
                    continue
                count = _count(cargo.get("count"))
                if art in arts:
                    arts[art]["count"] += count
                else:
                    item_cargo = {"art": art, "count": count}
                    by_project[number]["project_cargos"].append(item_cargo)
                    arts[art] = item_cargo
    return {
        "is_dosylka": is_extra,
        "reciver_city": receiver_city,
        "all_cargos": projects,
    }


def _json_objects(raw):
    text = "" if raw is None else str(raw).strip()
    if not text:
        return []
    decoder = json.JSONDecoder()
    objects = []
    index = 0
    while index < len(text):
        if text[index] != "{":
            index += 1
            continue
        try:
            obj, end = decoder.raw_decode(text, index)
        except json.JSONDecodeError:
            index += 1
            continue
        if isinstance(obj, dict):
            objects.append(obj)
        index = end
    return objects


def _date(value):
    if value is None or value == "":
        return ""
    number = value
    if isinstance(value, str):
        try:
            number = float(value.replace(",", ".").strip())
        except ValueError:
            return value.strip()
    if isinstance(number, (int, float)) and 18000 <= float(number) <= 73050:
        result = datetime(1899, 12, 30) + timedelta(days=float(number))
        return result.strftime("%d.%m.%Y")
    return _plain(value)


def _count(value):
    if value is None or value == "":
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value) if float(value).is_integer() else value
    try:
        number = float(str(value).replace(",", ".").strip())
    except ValueError:
        return 0
    return int(number) if number.is_integer() else number


def _as_bool(value):
    if isinstance(value, bool):
        return value
    return str(value or "").strip().casefold() in {"true", "1", "да", "yes"}


def _plain(value):
    if value is None:
        return ""
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return f"{value:.10f}".rstrip("0").rstrip(".").replace(".", ",")
    if isinstance(value, int) and not isinstance(value, bool):
        return str(value)
    return str(value).strip()


def _text(row, index):
    return _plain(_raw(row, index))


def _raw(row, index):
    if index is None or index >= len(row):
        return ""
    return row[index]


def _is_header(row):
    return any(_norm(cell) == "грузополучатель" for cell in row[:15])


def _norm(value):
    text = str(value or "").replace("ё", "е").replace("Ё", "Е")
    return " ".join(text.split()).casefold()
