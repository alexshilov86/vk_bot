import json
import os
from datetime import datetime, timedelta

import gspread
from config import gc, base_id

INFO_FILE = "base_update_info.json"
CACHE_FILE = "cached_data.json"


def need_update() -> bool:
    # Если файла с кэшем данных вообще нет — качаем обязательно
    if not os.path.exists(CACHE_FILE):
        return True

    now = datetime.now()
    with open(INFO_FILE, "r", encoding="utf-8") as file:
        update_info = json.load(file)

    if now.date().strftime("%Y-%m-%d") in update_info["holidays"]:
        return False

    if now.weekday() >= 5:  # Суббота и воскресенье
        return False

    last_update_time = datetime.strptime(update_info["last_update_time"], "%Y-%m-%d %H:%M:%S")
    work_time_from = datetime.strptime(update_info["work_time_from"], "%H:%M:%S").time()
    work_time_to = datetime.strptime(update_info["work_time_to"], "%H:%M:%S").time()
    time_now = now.time()

    # До начала рабочего дня не обновляем
    if time_now < work_time_from:
        return False

    # Если наступил новый рабочий день и сегодня еще не обновляли — обновляем
    if now.date() > last_update_time.date():
        return True

    # В рабочее время обновляем раз в 3 часа
    if time_now <= work_time_to and (now - last_update_time).total_seconds() > 3600 * 3:
        return True

    # Если рабочий день уже закончился, но последнее обновление было ДО его конца — делаем контрольное
    if time_now > work_time_to and last_update_time.time() < work_time_to:
        return True

    return False


def _save_info(base_info: dict) -> None:
    with open(INFO_FILE, "w", encoding="utf-8") as file:
        json.dump(base_info, file, ensure_ascii=False, indent=4)


def upload_bases() -> dict:
    """Скачивает таблицы и возвращает данные вместе со статусом обновления.

    Прежние ключи ontheway_data и planned_data сохранены.
    Сведения об обновлении лежат и в корне ответа, и в ключе update.
    """
    started_at = datetime.now()
    previous_update_time = None
    base_info = None
    if not need_update():
        return {
                    **update,
                    "need_update": "No",
                }
    try:
        with open(INFO_FILE, "r", encoding="utf-8") as file:
            base_info = json.load(file)
        previous_update_time = base_info.get("last_update_time")

        spreadsheet = gc.open_by_key(base_id)
        ws_names_ontheway = ["Отгружено", "Контрольный диапазон", "Готовится к отгрузке"]

        all_data = []
        sheet_rows = {}
        for name in ws_names_ontheway:
            ws = spreadsheet.worksheet(name)
            sheet_data = ws.get_all_values(
                value_render_option=gspread.utils.ValueRenderOption.unformatted
            )
            sheet_rows[name] = len(sheet_data)
            all_data.extend(sheet_data)

        ws_planned = spreadsheet.worksheet("Заявки")
        all_data_planned = ws_planned.get_all_values(
            value_render_option=gspread.utils.ValueRenderOption.unformatted
        )
        sheet_rows["Заявки"] = len(all_data_planned)

        finished_at = datetime.now()
        update_time_str = finished_at.strftime("%Y-%m-%d %H:%M:%S")
        duration_seconds = round((finished_at - started_at).total_seconds(), 2)
        warning = ""
        if not all_data and not all_data_planned:
            warning = "Таблицы открылись, но все листы пустые"

        update = {
            "status": "ok",
            "error": False,
            "error_msg": "",
            "warning": warning,
            "update_time": update_time_str,
            "previous_update_time": previous_update_time,
            "started_at": started_at.strftime("%Y-%m-%d %H:%M:%S"),
            "finished_at": update_time_str,
            "duration_seconds": duration_seconds,
            "source": "google_sheets",
            "spreadsheet_title": spreadsheet.title,
            "values": "unformatted",
            "sheets": sheet_rows,
            "ontheway_rows": len(all_data),
            "planned_rows": len(all_data_planned),
            "cache_file": CACHE_FILE,
            "cache_saved": True,
        }

        result_data = {
            **update,
            "update": update,
            "ontheway_data": all_data,
            "planned_data": all_data_planned,
        }

        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(result_data, f, ensure_ascii=False, indent=2)

        base_info["last_update_time"] = update_time_str
        base_info["last_status"] = "ok"
        base_info["last_error"] = ""
        base_info["last_warning"] = warning
        base_info["last_attempt_time"] = update_time_str
        base_info["last_duration_seconds"] = duration_seconds
        base_info["last_ontheway_rows"] = len(all_data)
        base_info["last_planned_rows"] = len(all_data_planned)
        _save_info(base_info)

        return result_data

    except Exception as e:
        finished_at = datetime.now()
        attempt_time = finished_at.strftime("%Y-%m-%d %H:%M:%S")
        duration_seconds = round((finished_at - started_at).total_seconds(), 2)
        error_msg = f"Не удалось обновить базу\n{e}"
        print(error_msg)

        update = {
            "status": "error",
            "error": True,
            "error_msg": error_msg,
            "warning": "",
            "update_time": None,
            "previous_update_time": previous_update_time,
            "attempt_time": attempt_time,
            "started_at": started_at.strftime("%Y-%m-%d %H:%M:%S"),
            "finished_at": attempt_time,
            "duration_seconds": duration_seconds,
            "source": "google_sheets",
            "spreadsheet_title": "",
            "values": "unformatted",
            "sheets": {},
            "ontheway_rows": 0,
            "planned_rows": 0,
            "cache_file": CACHE_FILE,
            "cache_saved": False,
            "cache_exists": os.path.exists(CACHE_FILE),
        }

        if base_info is not None:
            base_info["last_status"] = "error"
            base_info["last_error"] = error_msg
            base_info["last_attempt_time"] = attempt_time
            base_info["last_duration_seconds"] = duration_seconds
            try:
                _save_info(base_info)
            except Exception as save_error:
                update["error_msg"] += f"\nНе удалось записать {INFO_FILE}: {save_error}"

        return {
            **update,
            "update": update,
            "ontheway_data": [],
            "planned_data": [],
        }


def serial_to_date(serial_value, include_time: bool = False) -> str:
    """
    Преобразует серийное число даты из Google Таблиц (например, 46093)
    в строку формата 'ДД.ММ.ГГГГ' или 'ДД.ММ.ГГГГ ЧЧ:ММ'.
    Если передана пустая строка или текст — возвращает значение без изменений.
    """
    if serial_value is None or serial_value == "":
        return ""

    # Если ячейка уже является строкой (например, кто-то ввел дату вручную текстом)
    if isinstance(serial_value, str):
        # Пробуем перевести в число, если оно записано в виде строки "46093"
        try:
            serial_value = float(serial_value.replace(",", "."))
        except ValueError:
            return serial_value  # Возвращаем как есть, если это обычный текст

    # Проверяем, что значение — число и похоже на адекватную дату (между 1950 и 2100 гг.)
    if isinstance(serial_value, (int, float)) and 18000 <= serial_value <= 73050:
        base_date = datetime(1899, 12, 30)
        result_dt = base_date + timedelta(days=float(serial_value))

        if include_time:
            return result_dt.strftime("%d.%m.%Y %H:%M")
        return result_dt.strftime("%d.%m.%Y")

    # Если это просто обычное число (например, количество штук), возвращаем как есть
    return str(serial_value)
