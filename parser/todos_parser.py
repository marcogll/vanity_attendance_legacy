"""
parser/todos_parser.py
──────────────────────
Parser para "Todos los informes.xls".
Lee dos hojas y combina la información:
  • "Anormal"            → registros diarios con IN/OUT y minutos de anomalía
  • "Detalle de formulario" → resumen por empleada (días trabajados, ausencias, etc.)

Estructura de "Anormal":
  r00  título
  r01  Date: <rango>
  r02  observaciones
  r03  encabezados: ID | Nombre | Dept. | Fecha | Per1 IN | Per1 OUT |
                    Per2 IN | Per2 OUT | Hora retr. | Hora sali. | Total | Observ.
  r04  sub-encabezados de período
  r05+ datos

Estructura de "Detalle de formulario":
  Bloques por empleada. Cada bloque empieza con fila "ID:N  Nombre:X ...".
  Luego encabezados Fecha/Semana/IN/OUT y filas de datos diarios.
"""

import re
import xlrd
import logging
from pathlib import Path
from parser.utils import cell_to_str, parse_time, parse_date, is_late, minutes_between

log = logging.getLogger(__name__)

SHEET_ANORMAL = "Anormal"
SHEET_DETALLE = "Detalle de formulario"

# Columnas de "Anormal"
COL_ID      = 0
COL_NOMBRE  = 1
COL_DEPTO   = 2
COL_FECHA   = 3
COL_P1_IN   = 4
COL_P1_OUT  = 5
COL_P2_IN   = 6
COL_P2_OUT  = 7
COL_TARDE   = 8
COL_TEMP    = 9
COL_TOTAL   = 10
COL_NOTAS   = 11
DATA_START  = 5


def _parse_anormal(ws, dm: int, filename: str) -> list[dict]:
    """Lee la hoja 'Anormal' y devuelve lista de registros."""
    records = []
    periodo = ""
    if ws.nrows > 1:
        periodo = cell_to_str(ws.cell(1, 1), dm)

    for row in range(DATA_START, ws.nrows):
        try:
            raw_id    = cell_to_str(ws.cell(row, COL_ID),    dm)
            raw_nom   = cell_to_str(ws.cell(row, COL_NOMBRE),dm)
            raw_dpto  = cell_to_str(ws.cell(row, COL_DEPTO), dm)
            raw_fecha = cell_to_str(ws.cell(row, COL_FECHA), dm)
            raw_p1_in = cell_to_str(ws.cell(row, COL_P1_IN), dm)
            raw_p1_out= cell_to_str(ws.cell(row, COL_P1_OUT),dm)
            raw_p2_in = cell_to_str(ws.cell(row, COL_P2_IN), dm)
            raw_p2_out= cell_to_str(ws.cell(row, COL_P2_OUT),dm)
            raw_tarde = cell_to_str(ws.cell(row, COL_TARDE), dm)
            raw_temp  = cell_to_str(ws.cell(row, COL_TEMP),  dm)
            raw_total = cell_to_str(ws.cell(row, COL_TOTAL), dm)
            raw_notas = cell_to_str(ws.cell(row, COL_NOTAS), dm) if ws.ncols > COL_NOTAS else ""

            if not raw_id or not raw_fecha:
                continue
            # Filtrar encabezados repetidos
            if raw_id in ("ID", ""):
                continue

            p1_in  = parse_time(raw_p1_in)
            p1_out = parse_time(raw_p1_out)
            p2_in  = parse_time(raw_p2_in)
            p2_out = parse_time(raw_p2_out)

            # En este sistema el biométrico guarda el primer fichaje
            # como "P1 OUT" (llegada) y el último como "P2 OUT" (salida).
            # P1_IN y P2_IN casi siempre son "Falta".
            # Regla: si P1_IN == Falta → llegada = P1_OUT; salida = P2_OUT
            if p1_in:
                hora_entrada = p1_in
                hora_salida  = p1_out or p2_out or ""
            else:
                hora_entrada = p1_out  or p2_in  or ""
                hora_salida  = p2_out  or ""

            try:
                tardanza_min    = int(float(raw_tarde)) if raw_tarde not in ("", "Falta") else 0
            except ValueError:
                tardanza_min = 0
            try:
                salida_temp_min = int(float(raw_temp))  if raw_temp  not in ("", "Falta") else 0
            except ValueError:
                salida_temp_min = 0
            try:
                total_min       = int(float(raw_total)) if raw_total else 0
            except ValueError:
                total_min = 0

            anomalia = bool(tardanza_min or salida_temp_min or total_min)

            records.append({
                "empleada_id":      raw_id.strip(),
                "nombre":           raw_nom,
                "departamento":     raw_dpto,
                "fecha":            parse_date(raw_fecha),
                "hora_entrada":     hora_entrada,
                "hora_salida":      hora_salida,
                "periodo1_entrada": p1_in,
                "periodo1_salida":  p1_out,
                "periodo2_entrada": p2_in,
                "periodo2_salida":  p2_out,
                "tardanza_min":     tardanza_min,
                "salida_temp_min":  salida_temp_min,
                "total_anomalia_min": total_min,
                "anomalia":         anomalia,
                "notas":            raw_notas,
                "periodo":          periodo,
                "archivo_fuente":   filename,
                "formato_origen":   "todos",
            })
        except Exception as exc:
            log.warning(f"[todos_parser/anormal] Error en fila {row}: {exc}")
            continue

    return records


def _parse_detalle(ws, dm: int) -> dict[str, dict]:
    """
    Lee la hoja 'Detalle de formulario' y devuelve un dict
    {empleada_id → resumen_dict} con KPIs por empleada.
    """
    summaries = {}
    current_id = None

    for row in range(ws.nrows):
        try:
            c0 = str(ws.cell_value(row, 0)).strip()

            # Detectar inicio de bloque de empleada: "ID:N"
            if c0.startswith("ID:") and not c0.startswith("ID: "):
                m = re.match(r"ID:(\w+)", c0)
                if m:
                    current_id = m.group(1)
                    # Extraer nombre de la misma fila
                    nombre = ""
                    for c in range(1, ws.ncols):
                        v = str(ws.cell_value(row, c)).strip()
                        if v.startswith("Nombre:"):
                            nombre = v.replace("Nombre:", "").strip()
                            break
                    summaries[current_id] = {"empleada_id": current_id, "nombre": nombre}
                continue

            # Línea de KPIs (justo después de la línea de ID)
            if current_id and "Día de trabajo:" in c0:
                s = summaries[current_id]
                for c in range(ws.ncols):
                    v = str(ws.cell_value(row, c)).strip()
                    for key, field in [
                        ("Día de trabajo:",    "dias_trabajo"),
                        ("Día de asistencia:", "dias_asistencia"),
                        ("Día de llegar tarde:","dias_tarde"),
                        ("Día de salir antes:", "dias_salida_temp"),
                        ("Día ausente:",        "dias_ausente"),
                        ("trabajo extra:",      "horas_extra"),
                        ("Licencia(dias):",     "licencia_dias"),
                        ("Viajes(días):",       "viajes_dias"),
                    ]:
                        if v.startswith(key):
                            val = v.replace(key, "").strip()
                            s[field] = val
                continue

        except Exception as exc:
            log.warning(f"[todos_parser/detalle] Error en fila {row}: {exc}")
            continue

    return summaries


def parse(path: str) -> list[dict]:
    """
    Combina 'Anormal' + 'Detalle de formulario' y devuelve
    lista de registros con campos completos.
    """
    path = str(path)
    filename = Path(path).name

    try:
        wb = xlrd.open_workbook(path)
    except Exception as exc:
        raise ValueError(f"[todos_parser] No se pudo abrir {path}: {exc}") from exc

    sheets = wb.sheet_names()

    if SHEET_ANORMAL not in sheets:
        raise ValueError(f"[todos_parser] Hoja '{SHEET_ANORMAL}' no encontrada en {path}")

    dm = wb.datemode
    ws_anormal = wb.sheet_by_name(SHEET_ANORMAL)
    records    = _parse_anormal(ws_anormal, dm, filename)

    # Enriquecer con KPIs de detalle si la hoja existe
    summaries = {}
    if SHEET_DETALLE in sheets:
        ws_detalle = wb.sheet_by_name(SHEET_DETALLE)
        summaries  = _parse_detalle(ws_detalle, dm)
    else:
        log.warning(f"[todos_parser] Hoja '{SHEET_DETALLE}' no disponible — sin resumen por empleada")

    for rec in records:
        eid = rec["empleada_id"]
        if eid in summaries:
            rec["resumen_empleada"] = summaries[eid]
        else:
            rec["resumen_empleada"] = None

    log.info(f"[todos_parser] {len(records)} registros extraídos de '{filename}'")
    return records
