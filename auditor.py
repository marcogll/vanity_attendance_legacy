"""
auditor.py
──────────
Doble auditoría de cada archivo XLS.

El sistema parsea el archivo DOS veces de forma independiente
y compara los resultados campo a campo. Si hay cualquier
discrepancia se loguea un reporte detallado.

Política de discrepancias (configurable en config.py):
  FORCE_ON_AUDIT_MISMATCH = False  → NO envía si hay diferencias
  FORCE_ON_AUDIT_MISMATCH = True   → Envía igualmente, log de advertencia
"""

import json
import logging
from typing import Callable

from config import FORCE_ON_AUDIT_MISMATCH

log = logging.getLogger(__name__)

# Campos clave que deben coincidir exactamente entre las dos pasadas
CRITICAL_FIELDS = [
    "empleada_id",
    "nombre",
    "fecha",
    "hora_entrada",
    "hora_salida",
    "tardanza_min",
    "salida_temp_min",
    "anomalia",
]


def _record_key(rec: dict) -> str:
    """Clave única por registro: empleada_id + fecha."""
    return f"{rec.get('empleada_id', '?')}::{rec.get('fecha', '?')}"


def _diff_records(r1: dict, r2: dict) -> list[str]:
    """Devuelve lista de diferencias en campos críticos entre dos registros."""
    diffs = []
    for field in CRITICAL_FIELDS:
        v1 = r1.get(field)
        v2 = r2.get(field)
        if v1 != v2:
            diffs.append(f"  campo '{field}': pasada1={v1!r}  pasada2={v2!r}")
    return diffs


def audit(path: str, parse_fn: Callable[[str], list[dict]]) -> list[dict]:
    """
    Ejecuta parse_fn(path) dos veces y valida que los resultados son idénticos.

    Retorna:
        list[dict]  — registros validados si no hay diferencias (o si FORCE=True)

    Lanza:
        AuditError  — si hay discrepancias y FORCE_ON_AUDIT_MISMATCH es False
    """
    log.info(f"[auditor] Pasada 1 de {path}")
    pass1 = parse_fn(path)

    log.info(f"[auditor] Pasada 2 de {path}")
    pass2 = parse_fn(path)

    # ── Comparar longitud ─────────────────────────────────────────
    if len(pass1) != len(pass2):
        msg = (
            f"[auditor] ⚠ DISCREPANCIA: pasada1={len(pass1)} registros, "
            f"pasada2={len(pass2)} registros — archivo: {path}"
        )
        log.error(msg)
        if not FORCE_ON_AUDIT_MISMATCH:
            raise AuditError(msg)
        log.warning("[auditor] FORCE_ON_AUDIT_MISMATCH=True — continuando con pasada1")
        return pass1

    # ── Comparar campo a campo ────────────────────────────────────
    index1 = {_record_key(r): r for r in pass1}
    index2 = {_record_key(r): r for r in pass2}

    all_keys = set(index1) | set(index2)
    errors   = []

    for key in sorted(all_keys):
        if key not in index1:
            errors.append(f"  clave '{key}' presente en pasada2 pero no en pasada1")
            continue
        if key not in index2:
            errors.append(f"  clave '{key}' presente en pasada1 pero no en pasada2")
            continue
        diffs = _diff_records(index1[key], index2[key])
        if diffs:
            errors.append(f"  registro {key}:")
            errors.extend(diffs)

    if errors:
        report = "\n".join(errors)
        msg = f"[auditor] ⚠ DISCREPANCIAS en {path}:\n{report}"
        log.error(msg)
        if not FORCE_ON_AUDIT_MISMATCH:
            raise AuditError(msg)
        log.warning("[auditor] FORCE_ON_AUDIT_MISMATCH=True — usando pasada1")
    else:
        log.info(f"[auditor] ✓ Doble auditoría OK — {len(pass1)} registros validados")

    return pass1


class AuditError(Exception):
    """Se lanza cuando las dos pasadas de parseo difieren y FORCE=False."""
    pass
