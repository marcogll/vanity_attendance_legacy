"""
tiempo.py
─────────
Cálculo de horas/minutos trabajados, faltantes y extra por registro.

Jornada estándar configurable (en minutos). El valor por defecto
es 8 horas (480 min). Se puede ajustar en config.py con JORNADA_MIN.
"""

from config import JORNADA_MIN  # 480 por defecto


def fmt_hm(minutos: int) -> str:
    """Convierte minutos a string legible: '7h 32m' o '0h 00m'."""
    minutos = max(0, int(minutos))
    h, m = divmod(minutos, 60)
    return f"{h}h {m:02d}m"


def calcular_tiempo(hora_entrada: str, hora_salida: str) -> dict:
    """
    Calcula tiempos a partir de entrada y salida en formato "HH:MM".

    Retorna dict con:
        trabajados_min  → minutos realmente trabajados
        trabajados_fmt  → "7h 32m"
        faltantes_min   → minutos debajo de la jornada (0 si >= jornada)
        faltantes_fmt   → "0h 28m"
        extra_min       → minutos sobre la jornada (0 si <= jornada)
        extra_fmt       → "1h 05m"
        completo        → bool (True si trabajados >= jornada)
    """
    resultado = {
        "trabajados_min": 0,
        "trabajados_fmt": "—",
        "faltantes_min":  0,
        "faltantes_fmt":  "—",
        "extra_min":      0,
        "extra_fmt":      "—",
        "completo":       False,
    }

    if not hora_entrada or not hora_salida:
        resultado["faltantes_min"] = JORNADA_MIN
        resultado["faltantes_fmt"] = fmt_hm(JORNADA_MIN)
        return resultado

    try:
        h1, m1 = map(int, hora_entrada.split(":"))
        h2, m2 = map(int, hora_salida.split(":"))
    except (ValueError, AttributeError):
        resultado["faltantes_min"] = JORNADA_MIN
        resultado["faltantes_fmt"] = fmt_hm(JORNADA_MIN)
        return resultado

    trabajados = (h2 * 60 + m2) - (h1 * 60 + m1)

    # Si la salida es antes de la entrada, asumir cruce de medianoche
    if trabajados < 0:
        trabajados += 24 * 60

    faltantes = max(0, JORNADA_MIN - trabajados)
    extra     = max(0, trabajados - JORNADA_MIN)

    resultado.update({
        "trabajados_min": trabajados,
        "trabajados_fmt": fmt_hm(trabajados),
        "faltantes_min":  faltantes,
        "faltantes_fmt":  fmt_hm(faltantes),
        "extra_min":      extra,
        "extra_fmt":      fmt_hm(extra),
        "completo":       faltantes == 0,
    })
    return resultado


def calcular_resumen_periodo(registros: list[dict]) -> dict:
    """
    Agrega los tiempos de una lista de registros del mismo período.
    Cada dict debe tener hora_entrada y hora_salida.
    """
    total_trab  = 0
    total_falt  = 0
    total_extra = 0
    dias_completos = 0
    dias_ausente   = 0

    for rec in registros:
        entrada = rec.get("hora_entrada", "")
        salida  = rec.get("hora_salida", "")

        if not entrada and not salida:
            dias_ausente += 1
            total_falt   += JORNADA_MIN
            continue

        t = calcular_tiempo(entrada, salida)
        total_trab  += t["trabajados_min"]
        total_falt  += t["faltantes_min"]
        total_extra += t["extra_min"]
        if t["completo"]:
            dias_completos += 1

    return {
        "total_trabajados_min": total_trab,
        "total_trabajados_fmt": fmt_hm(total_trab),
        "total_faltantes_min":  total_falt,
        "total_faltantes_fmt":  fmt_hm(total_falt),
        "total_extra_min":      total_extra,
        "total_extra_fmt":      fmt_hm(total_extra),
        "dias_completos":       dias_completos,
        "dias_ausente":         dias_ausente,
    }
