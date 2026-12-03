# -*- coding: utf-8 -*-
"""Поиск накладных в ontheway_data и сборка одного отправления."""

import json
import re
from pathlib import Path

from ontheway_cargos import (
    CACHE_FILE,
    _carrier,
    _cell,
    _column_indexes,
    _is_header_row,
    _join_unique,
    _latest_date,
    _looks_like_header,
    _materials_from_row,
    _merge_materials,
    _norm,
    _planned_raw,
    _text,
    serial_to_date,
)

MAX_BUTTONS = 10


def _digits(value):
    return re.sub(r"\D", "", _text(value))


def _load_rows(cache_file=CACHE_FILE):
    path = Path(cache_file)
    if not path.is_file():
        raise FileNotFoundError("файл cached_data.json не найден")
    with path.open("r", encoding="utf-8") as handle:
        cache = json.load(handle)
    rows = cache.get("ontheway_data") or []
    if not isinstance(rows, list):
        return [], _column_indexes([])
    header = next((row for row in rows if _looks_like_header(row)), None)
    columns = _column_indexes(header or [])
    data = []
    for row in rows:
        if not row or row is header or _is_header_row(row, columns):
            continue
        data.append(row)
    return data, columns


def _waybill(row, columns):
    return _text(_cell(row, columns["waybill"]))


def find_waybills(suffix, cache_file=CACHE_FILE):
    """Уникальные номера из «№ эксп. поруч.», цифры которых оканчиваются на suffix."""
    tail = _digits(suffix)
    if len(tail) < 4:
        return []
    rows, columns = _load_rows(cache_file)
    found = []
    seen = set()
    for row in rows:
        number = _waybill(row, columns)
        if not number or not _digits(number).endswith(tail):
            continue
        key = _norm(number)
        if key in seen:
            continue
        seen.add(key)
        found.append(number)
    return found


def cargo_for_waybill(number, cache_file=CACHE_FILE):
    """Все строки одной накладной склеивает в одно отправление."""
    query = _norm(number)
    if not query:
        return None
    rows, columns = _load_rows(cache_file)
    matched = [row for row in rows if _norm(_waybill(row, columns)) == query]
    if not matched:
        return None

    from_cities = []
    cities = []
    addresses = []
    recipients = []
    carriers = []
    ship_dates = []
    planned = []
    statuses = []
    volumes = []
    waybills = []
    materials = []
    for row in matched:
        from_cities.append(_cell(row, columns["from_city"]))
        cities.append(_cell(row, columns["to_city"]))
        addresses.append(_cell(row, columns["address"]))
        recipients.append(_cell(row, columns["recipient"]))
        carriers.append(_carrier(row, columns))
        ship_dates.append(_cell(row, columns["ship_date"]))
        planned.append(_planned_raw(row, columns))
        statuses.append(_cell(row, columns["status"]))
        volumes.append(_cell(row, columns["volume"]))
        waybills.append(_waybill(row, columns))
        materials.extend(_materials_from_row(row))

    first_city = next((_text(item) for item in cities if _text(item)), "")
    return {
        "город_отправления": _join_unique(from_cities, ", "),
        "город_назначения": _join_unique(cities, ", "),
        "адрес": _join_unique(addresses, "; "),
        "получатель": _join_unique(recipients, ", "),
        "перевозчик": _join_unique(carriers, ", "),
        "дата_отгрузки": _latest_date(ship_dates) or serial_to_date(ship_dates[0]),
        "плановая_дата_доставки": _latest_date(planned),
        "статус": _join_unique(statuses, ", "),
        "объем": _join_unique(volumes, " + "),
        "номер_накладной": _join_unique(waybills, ", ") or _text(number),
        "материалы": _merge_materials(materials, first_city),
    }
