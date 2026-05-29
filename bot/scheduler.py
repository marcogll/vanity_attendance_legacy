"""
bot/scheduler.py
────────────────
Tareas programadas para recordatorios y timeouts de confirmación.
Corre como tarea asyncio en segundo plano.
"""

import asyncio
import logging

import db
import webhook
from bot.notifier import notify_admin, send_reminder
from config import REMINDER_HOURS, TIMEOUT_HOURS

log = logging.getLogger(__name__)

CHECK_INTERVAL = 3600   # revisar cada hora (en segundos)


async def _check_pendientes(bot):
    """
    Revisa registros pendientes:
    - 24h sin respuesta → envía recordatorio (una sola vez)
    - 48h sin respuesta → marca como sin_confirmar + alerta admin
    """
    # Recordatorios (24h)
    for_reminder = [
        r for r in db.get_pendientes(REMINDER_HOURS)
        if not r["reminder_enviado"]
    ]
    for reg in for_reminder:
        await send_reminder(bot, reg["id"], reg)
        await asyncio.sleep(0.5)

    # Timeouts (48h)
    timed_out = db.get_pendientes(TIMEOUT_HOURS)
    for reg in timed_out:
        db.set_confirmacion(reg["empleada_id"], reg["fecha"], "sin_confirmar")
        webhook.send_confirmacion(
            empleada_id=reg["empleada_id"],
            nombre=reg["nombre"] or "",
            fecha=reg["fecha"],
            estado="sin_confirmar",
        )
        await notify_admin(
            bot,
            f"❌ *Sin confirmación* tras {TIMEOUT_HOURS}h\n"
            f"Empleada: *{reg['nombre']}* (ID {reg['empleada_id']})\n"
            f"Fecha: *{reg['fecha']}*"
        )
        log.info(f"[scheduler] Timeout: {reg['nombre']} {reg['fecha']}")
        await asyncio.sleep(0.5)


async def run_scheduler(bot):
    """Loop infinito que corre la revisión cada hora."""
    log.info(f"[scheduler] Iniciado — revisión cada {CHECK_INTERVAL//3600}h")
    while True:
        try:
            await _check_pendientes(bot)
        except Exception as exc:
            log.error(f"[scheduler] Error en ciclo: {exc}")
        await asyncio.sleep(CHECK_INTERVAL)
