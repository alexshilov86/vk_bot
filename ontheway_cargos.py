import calendar
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path


CACHE_FILE = "cached_data.json"

COLUMN_NAMES = {
    "from_city": ("Город отправления",),
    "to_city": ("Город назначения",),
    "address": ("Адрес грузополучателя",),
    "recipient": ("Грузополучатель",),
    "status": ("Статус доставки",),
    "ship_date": ("Фактическая дата отгрузки",),
    "calc_date": ("Расчетная дата доставки",),
    "plan_date_1": ("Плановая дата доставки 1",),
    "plan_date_2": ("Плановая дата доставки 2",),
    "carrier_1": ("Перевозчик 1",),
    "carrier_2": ("Перевозчик 2",),
    "volume": ("Объем", "Объём"),
    "waybill": ("№ эксп. поруч.",),
}

FALLBACK_INDEX = {
    "from_city": 4,
    "to_city": 8,
    "address": 9,
    "recipient": 10,
    "status": 21,
    "ship_date": 24,
    "calc_date": 25,
    "plan_date_1": 32,
    "plan_date_2": 36,
    "carrier_1": 29,
    "carrier_2": 33,
    "volume": 37,
    "waybill": 20,
}


def _text(value):
    if value is None:
        return ""
    return str(value).strip()


def _norm(value):
    text = _text(value).replace("ё", "е").replace("Ё", "е")
    return re.sub(r"\s+", " ", text).casefold()


def _cell(row, index):
    if index is None or index < 0 or index >= len(row):
        return ""
    value = row[index]
    return "" if value is None else value


def _column_indexes(header):
    found = {}
    for index, name in enumerate(header):
        key = _norm(name)
        if key and key not in found:
            found[key] = index

    columns = {}
    for field, names in COLUMN_NAMES.items():
        columns[field] = FALLBACK_INDEX[field]
        for name in names:
            key = _norm(name)
            if key in found:
                columns[field] = found[key]
                break
    return columns


def _looks_like_header(row):
    if not row:
        return False
    joined = " ".join(_norm(item) for item in row[:12])
    return "грузополучатель" in joined and "город назначения" in joined


def _is_header_row(row, columns):
    recipient = _norm(_cell(row, columns["recipient"]))
    status = _norm(_cell(row, columns["status"]))
    return recipient == "грузополучатель" or status == "статус доставки"


def serial_to_date(value):
    """Серийное число Google Таблиц переводит в ДД.ММ.ГГГГ. Текст возвращает как есть."""
    if value is None or value == "":
        return ""

    number = value
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return ""
        try:
            number = float(raw.replace(",", "."))
        except ValueError:
            return raw

    if isinstance(number, (int, float)) and 18000 <= float(number) <= 73050:
        result = datetime(1899, 12, 30) + timedelta(days=float(number))
        return result.strftime("%d.%m.%Y")

    if isinstance(number, float) and number.is_integer():
        return str(int(number))
    return _text(number)


def _date_key(value):
    if isinstance(value, (int, float)):
        return float(value)
    raw = _text(value).replace(",", ".")
    try:
        return float(raw)
    except ValueError:
        return _norm(value)


def _as_bool(value):
    if isinstance(value, bool):
        return value
    return _norm(value) in {"true", "1", "да", "yes"}


def _to_count(value):
    if value is None or value == "":
        return 0
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return float(value)
    try:
        return float(_text(value).replace(",", "."))
    except ValueError:
        return 0


def _clean_count(value):
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _iter_json_objects(value):
    if isinstance(value, dict):
        yield value
        return
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                yield item
        return

    text = _text(value)
    if not text or ("all_cargos" not in text and not text.startswith("{")):
        return

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        parsed = None
    if isinstance(parsed, dict):
        yield parsed
        return
    if isinstance(parsed, list):
        for item in parsed:
            if isinstance(item, dict):
                yield item
        return

    index = 0
    length = len(text)
    while index < length:
        if text[index] != "{":
            index += 1
            continue

        depth = 0
        in_string = False
        escape = False
        start = index
        found_end = False
        for end in range(index, length):
            char = text[end]
            if in_string:
                if escape:
                    escape = False
                elif char == "\\":
                    escape = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:end + 1])
                    except json.JSONDecodeError:
                        obj = None
                    if isinstance(obj, dict):
                        yield obj
                    index = end + 1
                    found_end = True
                    break
        if not found_end:
            break


def _materials_from_row(row):
    objects = []
    for value in row:
        if isinstance(value, str) and "all_cargos" not in value:
            continue
        objects.extend(_iter_json_objects(value))
    return objects


def _merge_materials(objects, city):
    project_order = []
    by_project = {}
    is_dosylka = False
    has_dosylka = False

    for obj in objects:
        if "is_dosylka" in obj:
            has_dosylka = True
            is_dosylka = is_dosylka or _as_bool(obj.get("is_dosylka"))
        for cargo in obj.get("all_cargos") or []:
            if not isinstance(cargo, dict):
                continue
            project = _text(cargo.get("project"))
            if project not in by_project:
                by_project[project] = {}
                project_order.append(project)
            for item in cargo.get("project_cargos") or []:
                if not isinstance(item, dict):
                    continue
                art = _text(item.get("art"))
                if not art:
                    continue
                by_project[project][art] = by_project[project].get(art, 0) + _to_count(item.get("count"))

    result = {
        "reciver_city": city,
        "all_cargos": [
            {
                "project": project,
                "project_cargos": [
                    {"art": art, "count": _clean_count(count)}
                    for art, count in by_project[project].items()
                ],
            }
            for project in project_order
        ],
    }
    if has_dosylka:
        result = {"is_dosylka": is_dosylka, **result}
    return result


def _carrier(row, columns):
    first = _cell(row, columns["carrier_1"])
    if _text(first):
        return first
    return _cell(row, columns["carrier_2"])


def _planned_raw(row, columns):
    for field in ("plan_date_1", "plan_date_2", "calc_date"):
        value = _cell(row, columns[field])
        if _text(value):
            return value
    return ""


def _join_unique(values, separator):
    result = []
    seen = set()
    for value in values:
        if isinstance(value, float) and value.is_integer():
            shown = str(int(value))
        elif isinstance(value, int):
            shown = str(value)
        else:
            shown = _text(value)
        if not shown:
            continue
        key = _norm(shown)
        if key in seen:
            continue
        seen.add(key)
        result.append(shown)
    return separator.join(result)


def _latest_date(values):
    chosen = None
    chosen_key = None
    for value in values:
        if not _text(value):
            continue
        key = _date_key(value)
        if not isinstance(key, float):
            if chosen is None:
                chosen = value
            continue
        if chosen_key is None or key > chosen_key:
            chosen = value
            chosen_key = key
    if chosen is None:
        return ""
    return serial_to_date(chosen)



def _subtract_months(moment, months):
    """Календарные месяцы назад. 31 марта минус 1 месяц — последний день февраля."""
    month = moment.month - months
    year = moment.year
    while month <= 0:
        month += 12
        year -= 1
    last_day = calendar.monthrange(year, month)[1]
    return moment.replace(year=year, month=month, day=min(moment.day, last_day))


def _as_datetime(value):
    """Дата отгрузки: серийное число таблицы или текст ДД.ММ.ГГГГ."""
    if isinstance(value, datetime):
        return value
    if value is None or value == "":
        return None
    number = value
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        for fmt in (
            "%d.%m.%Y",
            "%d.%m.%Y %H:%M",
            "%d.%m.%Y %H:%M:%S",
            "%Y-%m-%d",
            "%Y-%m-%d %H:%M:%S",
        ):
            try:
                return datetime.strptime(raw, fmt)
            except ValueError:
                pass
        try:
            number = float(raw.replace(",", "."))
        except ValueError:
            return None
    if isinstance(number, (int, float)) and not isinstance(number, bool):
        if 18000 <= float(number) <= 73050:
            return datetime(1899, 12, 30) + timedelta(days=float(number))
    return None


def _older_than_months(value, months, now=None):
    """True, если дата раньше, чем сейчас минус months календарных месяцев."""
    parsed = _as_datetime(value)
    if parsed is None:
        return False
    moment = now or datetime.now()
    cutoff = _subtract_months(moment, months)
    return parsed.date() < cutoff.date()


def ontheway_cargos_for_name(name, cache_file=CACHE_FILE):
    """Недоставленные отправления получателя name из локальной копии таблицы.

    Строки со статусом «доставлен» пропускаются. Также пропускаются
    отправления, у которых фактическая дата отгрузки старше двух
    календарных месяцев. Строка без распознанной даты остаётся.
    Одно отправление — строки
    с одинаковыми городом отправления, городом назначения, адресом
    грузополучателя, получателем, фактической датой отгрузки и перевозчиком.
    """
    query = _norm(name)
    if not query:
        return []

    with Path(cache_file).open("r", encoding="utf-8") as file:
        cache = json.load(file)

    rows = cache.get("ontheway_data") or []
    if not rows:
        return []

    header = next((row for row in rows if _looks_like_header(row)), None)
    columns = _column_indexes(header or [])
    grouped = {}
    order = []

    for row in rows:
        if not row or (header and row is header) or _is_header_row(row, columns):
            continue

        recipient = _cell(row, columns["recipient"])
        if query not in _norm(recipient):
            continue
        if _norm(_cell(row, columns["status"])) == "доставлен":
            continue
        if _older_than_months(_cell(row, columns["ship_date"]), 2):
            continue

        from_city = _cell(row, columns["from_city"])
        to_city = _cell(row, columns["to_city"])
        address = _cell(row, columns["address"])
        ship_date = _cell(row, columns["ship_date"])
        carrier = _carrier(row, columns)
        key = (
            _norm(from_city),
            _norm(to_city),
            _norm(address),
            _norm(recipient),
            _date_key(ship_date),
            _norm(carrier),
        )
        if key not in grouped:
            grouped[key] = {
                "город_отправления": _text(from_city),
                "город_назначения": _text(to_city),
                "адрес": re.sub(r"\s+", " ", _text(address)),
                "получатель": _text(recipient),
                "перевозчик": _text(carrier),
                "дата_отгрузки": ship_date,
                "плановые": [],
                "статусы": [],
                "объемы": [],
                "накладные": [],
                "json_objects": [],
            }
            order.append(key)

        item = grouped[key]
        item["плановые"].append(_planned_raw(row, columns))
        item["статусы"].append(_cell(row, columns["status"]))
        item["объемы"].append(_cell(row, columns["volume"]))
        item["накладные"].append(_cell(row, columns["waybill"]))
        item["json_objects"].extend(_materials_from_row(row))

    result = []
    for key in order:
        item = grouped[key]
        city = item["город_назначения"]
        result.append(
            {
                "город_отправления": item["город_отправления"],
                "город_назначения": city,
                "адрес": item["адрес"],
                "получатель": item["получатель"],
                "перевозчик": item["перевозчик"],
                "дата_отгрузки": serial_to_date(item["дата_отгрузки"]),
                "плановая_дата_доставки": _latest_date(item["плановые"]),
                "статус": _join_unique(item["статусы"], ", "),
                "объем": _join_unique(item["объемы"], " + "),
                "номер_накладной": _join_unique(item["накладные"], ", "),
                "материалы": _merge_materials(item["json_objects"], city),
            }
        )
    return result


def main():
    if len(sys.argv) < 2:
        print('Укажите получателя: python ontheway_cargos.py "Имя"')
        return
    cargos = ontheway_cargos_for_name(" ".join(sys.argv[1:]))
    print(json.dumps(cargos, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
