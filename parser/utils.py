"""
parser/utils.py
───────────────
Funciones de conversión de celdas Excel compartidas entre parsers.
"""

import re
import xlrd
from xlrd import xldate_as_datetime


def cell_to_str(cell, datemode: int = 0) -> str:
    """Convierte cualquier tipo de celda Excel a string limpio."""
    ctype = cell.ctype
    val   = cell.value

    if ctype == xlrd.XL_CELL_EMPTY or val == "" or val is None:
        return ""

    # Fecha/hora
    if ctype == xlrd.XL_CELL_DATE:
        try:
            dt = xldate_as_datetime(val, datemode)
            if val < 1:                         # fracción = sólo hora
                return dt.strftime("%H:%M")
            if dt.hour == 0 and dt.minute == 0:
                return dt.strftime("%Y-%m-%d")
            return dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            return str(val)

    # Número
    if ctype == xlrd.XL_CELL_NUMBER:
        if 0 < val < 1:                         # fracción = hora
            try:
                dt = xldate_as_datetime(val, datemode)
                return dt.strftime("%H:%M")
            except Exception:
                pass
        return str(int(val)) if val == int(val) else str(val)

    return str(val).strip()


def parse_time(raw: str) -> str:
    """
    Normaliza una hora a HH:MM.
    Acepta: "12:07", "12:07*", "09:48*", "Falta", "".
    Devuelve "" si no es una hora válida.
    """
    if not raw:
        return ""
    cleaned = raw.strip().rstrip("*").strip()
    if re.match(r"^\d{1,2}:\d{2}$", cleaned):
        h, m = cleaned.split(":")
        return f"{int(h):02d}:{int(m):02d}"
    return ""


def is_late(raw: str) -> bool:
    """True si la hora tiene asterisco (llegada tardía en formato 'Todos los informes')."""
    return isinstance(raw, str) and raw.strip().endswith("*")


def parse_date(raw: str) -> str:
    """
    Normaliza una fecha a YYYY-MM-DD.
    Acepta: "2026-05-01", "27/04/2026", "05-01", "27/Lun".
    Devuelve el string limpio o el original si no se reconoce.
    """
    raw = str(raw).strip()

    # Ya en formato ISO
    if re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
        return raw

    # DD/MM/YYYY
    m = re.match(r"^(\d{1,2})/(\d{2})/(\d{4})$", raw)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}"

    # DD/Día (e.g. "27/Lun") — sin año, no convertible
    return raw


def minutes_between(t_in: str, t_out: str) -> int:
    """
    Calcula minutos entre dos horas "HH:MM".
    Devuelve 0 si alguno está vacío o hay error.
    """
    if not t_in or not t_out:
        return 0
    try:
        h1, m1 = map(int, t_in.split(":"))
        h2, m2 = map(int, t_out.split(":"))
        return max(0, (h2 * 60 + m2) - (h1 * 60 + m1))
    except Exception:
        return 0
