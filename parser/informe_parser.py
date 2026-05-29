"""
parser/informe_parser.py
────────────────────────
Parser para "Informe de asistencia.xls".
Lee la hoja "Estadísticas de anormalías".

Estructura de la hoja (fila → contenido):
  r00  título
  r01  Fecha: <rango>
  r02  encabezados: ID | Nombre | Depart. | Fecha | Per.1 Ini | Per.1 Fin |
                    Per.2 Ini | Per.2 Fin | Hora llegada tardía |
                    Hora salida temprana | Total | Notas
  r03  sub-encabezados de período (Inicio / Fin)
  r04+ datos
"""

import xlrd
import logging
from pathlib import Path
from parser.utils import cell_to_str, parse_time, parse_date, minutes_between

log = logging.getLogger(__name__)

SHEET = "Estadísticas de anormalías"

# Índices de columna (confirmados con el inspector)
COL_ID       = 0
COL_NOMBRE   = 1
COL_DEPTO    = 2
COL_FECHA    = 3
COL_P1_INI   = 4
COL_P1_FIN   = 5
COL_P2_INI   = 6
COL_P2_FIN   = 7
COL_TARDE    = 8   # "Hora de llegada tardía"
COL_TEMP     = 9   # "Hora de salida temprana"
COL_TOTAL    = 10
COL_NOTAS    = 11
DATA_START   = 4   # primera fila de datos reales


def parse(path: str) -> list[dict]:
    """
    Devuelve lista de registros normalizados.
    Cada registro es un dict con schema común a ambos parsers.
    """
    path = str(path)
    records = []

    try:
        wb = xlrd.open_workbook(path)
    except Exception as exc:
        raise ValueError(f"[informe_parser] No se pudo abrir {path}: {exc}") from exc

    if SHEET not in wb.sheet_names():
        raise ValueError(f"[informe_parser] Hoja '{SHEET}' no encontrada en {path}")

    ws = wb.sheet_by_name(SHEET)
    dm = wb.datemode
    filename = Path(path).name

    # Leer rango de fechas del encabezado (r01, c1)
    periodo = cell_to_str(ws.cell(1, 1), dm) if ws.nrows > 1 else ""

    for row in range(DATA_START, ws.nrows):
        try:
            raw_id     = cell_to_str(ws.cell(row, COL_ID),     dm)
            raw_nombre = cell_to_str(ws.cell(row, COL_NOMBRE), dm)
            raw_fecha  = cell_to_str(ws.cell(row, COL_FECHA),  dm)
            raw_depto  = cell_to_str(ws.cell(row, COL_DEPTO),  dm)
            raw_p1_ini = cell_to_str(ws.cell(row, COL_P1_INI), dm)
            raw_p1_fin = cell_to_str(ws.cell(row, COL_P1_FIN), dm)
            raw_p2_ini = cell_to_str(ws.cell(row, COL_P2_INI), dm)
            raw_p2_fin = cell_to_str(ws.cell(row, COL_P2_FIN), dm)
            raw_tarde  = cell_to_str(ws.cell(row, COL_TARDE),  dm)
            raw_temp   = cell_to_str(ws.cell(row, COL_TEMP),   dm)
            raw_total  = cell_to_str(ws.cell(row, COL_TOTAL),  dm)
            raw_notas  = cell_to_str(ws.cell(row, COL_NOTAS),  dm) if ws.ncols > COL_NOTAS else ""

            # Ignorar filas sin ID o fecha
            if not raw_id or not raw_fecha:
                continue

            # Ignorar filas de totales/resumen (id no numérico ni entero)
            try:
                float(raw_id)
            except ValueError:
                continue

            # Normalizar entrada y salida:
            # Período 1 tiene prioridad; si está "Falta" usamos período 2
            hora_entrada = ""
            hora_salida  = ""

            p1_ini = parse_time(raw_p1_ini)
            p1_fin = parse_time(raw_p1_fin)
            p2_ini = parse_time(raw_p2_ini)
            p2_fin = parse_time(raw_p2_fin)

            hora_entrada = p1_ini or p2_ini or ""
            hora_salida  = p1_fin or p2_fin or ""

            # Minutos de tardanza (desde el campo o calculado)
            tardanza_min = 0
            if raw_tarde and raw_tarde not in ("Falta", ""):
                t = parse_time(raw_tarde)
                if t:
                    tardanza_min = int(raw_total) if raw_total.isdigit() else 0

            salida_temp_min = 0
            if raw_temp and raw_temp not in ("Falta", ""):
                t = parse_time(raw_temp)
                if t:
                    salida_temp_min = int(raw_total) if raw_total.isdigit() else 0

            anomalia = bool(tardanza_min or salida_temp_min or
                            raw_tarde not in ("", "Falta") or
                            raw_temp  not in ("", "Falta"))

            record = {
                "empleada_id":      str(int(float(raw_id))),
                "nombre":           raw_nombre,
                "departamento":     raw_depto,
                "fecha":            parse_date(raw_fecha),
                "hora_entrada":     hora_entrada,
                "hora_salida":      hora_salida,
                "periodo1_entrada": p1_ini,
                "periodo1_salida":  p1_fin,
                "periodo2_entrada": p2_ini,
                "periodo2_salida":  p2_fin,
                "tardanza_min":     tardanza_min,
                "salida_temp_min":  salida_temp_min,
                "anomalia":         anomalia,
                "notas":            raw_notas,
                "periodo":          periodo,
                "archivo_fuente":   filename,
                "formato_origen":   "informe",
            }
            records.append(record)

        except Exception as exc:
            log.warning(f"[informe_parser] Error en fila {row}: {exc}")
            continue

    log.info(f"[informe_parser] {len(records)} registros extraídos de '{filename}'")
    return records
