"""
webhook.py
──────────
Envía registros al webhook de Make / n8n / Zapier.
Soporta reintentos con backoff exponencial.
"""

import json
import time
import logging
from datetime import datetime

import requests

from config import WEBHOOK_URL, WEBHOOK_TIMEOUT, WEBHOOK_RETRIES, WEBHOOK_BACKOFF

log = logging.getLogger(__name__)


def _post(payload: dict) -> bool:
    """Un intento de POST. Devuelve True si HTTP 2xx."""
    try:
        resp = requests.post(
            WEBHOOK_URL,
            json=payload,
            timeout=WEBHOOK_TIMEOUT,
            headers={"Content-Type": "application/json"},
        )
        resp.raise_for_status()
        log.debug(f"[webhook] OK {resp.status_code}  {payload.get('evento', '?')}")
        return True
    except requests.exceptions.Timeout:
        log.error("[webhook] Timeout al conectar con el webhook")
    except requests.exceptions.HTTPError as exc:
        log.error(f"[webhook] HTTP {exc.response.status_code}: {exc.response.text[:300]}")
    except requests.exceptions.RequestException as exc:
        log.error(f"[webhook] Error de red: {exc}")
    return False


def send(payload: dict) -> bool:
    """POST con reintentos. Devuelve True si alguno tuvo éxito."""
    for attempt in range(WEBHOOK_RETRIES):
        if _post(payload):
            return True
        if attempt < WEBHOOK_RETRIES - 1:
            wait = WEBHOOK_BACKOFF[attempt]
            log.warning(f"[webhook] Reintento {attempt+1}/{WEBHOOK_RETRIES-1} en {wait}s…")
            time.sleep(wait)
    log.error(f"[webhook] Fallaron todos los reintentos para: {json.dumps(payload)[:200]}")
    return False


def send_registro(rec: dict) -> bool:
    """Envía un registro de asistencia con estado 'pendiente'."""
    payload = {
        "evento":           "registro_asistencia",
        "empleada_id":      rec.get("empleada_id"),
        "nombre":           rec.get("nombre"),
        "departamento":     rec.get("departamento"),
        "fecha":            rec.get("fecha"),
        "hora_entrada":     rec.get("hora_entrada", ""),
        "hora_salida":      rec.get("hora_salida", ""),
        "periodo1_entrada": rec.get("periodo1_entrada", ""),
        "periodo1_salida":  rec.get("periodo1_salida", ""),
        "periodo2_entrada": rec.get("periodo2_entrada", ""),
        "periodo2_salida":  rec.get("periodo2_salida", ""),
        "tardanza_min":     rec.get("tardanza_min", 0),
        "salida_temp_min":  rec.get("salida_temp_min", 0),
        "anomalia":         rec.get("anomalia", False),
        "notas":            rec.get("notas", ""),
        "periodo":          rec.get("periodo", ""),
        "resumen_empleada": rec.get("resumen_empleada"),   # solo en formato 'todos'
        "confirmacion":     "pendiente",
        "archivo_fuente":   rec.get("archivo_fuente"),
        "formato_origen":   rec.get("formato_origen"),
        "procesado_en":     datetime.now().isoformat(),
    }
    return send(payload)


def send_confirmacion(empleada_id: str, nombre: str, fecha: str,
                       estado: str, comentario: str = "",
                       chat_id: int = 0) -> bool:
    """
    Envía el resultado de la confirmación/disputa Telegram al webhook.
    estado: "confirmado" | "disputado" | "sin_confirmar"
    """
    payload = {
        "evento":              "confirmacion_telegram",
        "empleada_id":         empleada_id,
        "nombre":              nombre,
        "fecha":               fecha,
        "confirmacion":        estado,
        "comentario_disputa":  comentario or None,
        "telegram_chat_id":    chat_id,
        "respondido_en":       datetime.now().isoformat(),
    }
    return send(payload)
