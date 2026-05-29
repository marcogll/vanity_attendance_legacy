"""
parser/detector.py
──────────────────
Detecta cuál de los dos formatos XLS es el archivo recibido
y devuelve el parser apropiado.

Formatos soportados:
  FORMAT_INFORME  → "Informe de asistencia.xls"
                    hoja principal: "Estadísticas de anormalías"
  FORMAT_TODOS    → "Todos los informes.xls"
                    hojas principales: "Anormal", "Detalle de formulario"
"""

import xlrd
import logging

log = logging.getLogger(__name__)

FORMAT_INFORME = "informe"
FORMAT_TODOS   = "todos"
FORMAT_UNKNOWN = "unknown"

# Hojas que identifican cada formato
_SIGNATURES = {
    FORMAT_INFORME: {"Estadísticas de anormalías", "Registros de asistencia"},
    FORMAT_TODOS:   {"Anormal", "Detalle de formulario"},
}


def detect_format(path: str) -> str:
    """
    Devuelve FORMAT_INFORME, FORMAT_TODOS o FORMAT_UNKNOWN.
    Lanza ValueError si el archivo no se puede abrir.
    """
    try:
        wb = xlrd.open_workbook(path)
        sheet_names = set(wb.sheet_names())
    except Exception as exc:
        raise ValueError(f"No se pudo abrir el archivo XLS: {exc}") from exc

    for fmt, required in _SIGNATURES.items():
        if required & sheet_names:          # intersección no vacía
            log.info(f"Formato detectado: {fmt}  (hojas: {sheet_names})")
            return fmt

    log.warning(f"Formato desconocido. Hojas encontradas: {sheet_names}")
    return FORMAT_UNKNOWN


def get_parser(path: str):
    """
    Devuelve la función parse(path) apropiada para el archivo.
    Lanza ValueError si el formato no es soportado.
    """
    fmt = detect_format(path)

    if fmt == FORMAT_INFORME:
        from parser.informe_parser import parse
        return parse

    if fmt == FORMAT_TODOS:
        from parser.todos_parser import parse
        return parse

    raise ValueError(
        f"Formato de archivo no soportado. "
        f"Se esperan hojas de 'Informe de asistencia' o 'Todos los informes'. "
        f"Archivo: {path}"
    )
