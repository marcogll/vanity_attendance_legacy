"""
watcher.py
──────────
Monitorea la carpeta WATCH_FOLDER.
Al detectar un XLS nuevo:
  1. Espera 2s para asegurar que la copia terminó
  2. Calcula hash MD5 y verifica dedup (SQLite)
  3. Detecta formato y parsea con doble auditoría
  4. Inserta registros en SQLite
  5. Envía cada registro al webhook
  6. Notifica a cada empleada por Telegram
  7. Genera y envía HTML de reporte completo por email via webhook
"""

import asyncio
import hashlib
import logging
import time
from pathlib import Path

from watchdog.events import FileSystemEventHandler
from watchdog.observers import Observer

import db
import webhook
from auditor import audit, AuditError
from config import WATCH_FOLDER, FORCE_ON_AUDIT_MISMATCH
from parser.detector import get_parser
from bot.notifier import notify_empleada, notify_admin
from email_render import render_email

log = logging.getLogger(__name__)


# ── Dedup ─────────────────────────────────────────────────────────

def _file_hash(path: str) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


# ── Procesamiento principal ───────────────────────────────────────

async def process_file(path: str, bot=None):
    """
    Pipeline completo para un archivo XLS/XLSX.
    bot: instancia de telegram.Bot (puede ser None en modo sin bot).
    """
    path = str(path)
    filename = Path(path).name
    log.info(f"▶ Procesando: {filename}")

    # 1. Dedup via SQLite
    fhash = _file_hash(path)
    if db.ya_procesado(fhash):
        log.info(f"  ⏭ Ya procesado anteriormente. Omitiendo.")
        return

    # 2. Detectar formato
    try:
        parse_fn = get_parser(path)
    except ValueError as exc:
        log.error(f"  ✗ Formato no soportado: {exc}")
        if bot:
            await notify_admin(bot, f"❌ Archivo no reconocido: `{filename}`\n{exc}")
        return

    # 3. Doble auditoría
    try:
        records = audit(path, parse_fn)
    except AuditError as exc:
        log.error(f"  ✗ Falló la auditoría doble: {exc}")
        if bot:
            await notify_admin(
                bot,
                f"🚨 *Error de auditoría* en `{filename}`\n"
                f"Las dos pasadas de parseo dieron resultados distintos.\n"
                f"El archivo NO fue enviado al webhook.\n\n"
                f"Detalle:\n```\n{str(exc)[:600]}\n```"
            )
        return

    if not records:
        log.warning(f"  ⚠ Sin registros válidos en {filename}")
        return

    log.info(f"  → {len(records)} registros auditados y validados")

    # 4. Insertar en SQLite + enviar webhook por registro + notificar Telegram
    sent_ok   = 0
    sent_fail = 0
    notified  = 0
    sin_chat  = []

    for rec in records:
        # 4a. Guardar en DB
        reg_id = db.upsert_registro(rec)

        # 4b. Enviar al webhook (evento por registro)
        if not webhook.send_registro(rec):
            sent_fail += 1
            log.error(f"  ✗ Webhook falló para {rec['empleada_id']} {rec['fecha']}")
            continue
        sent_ok += 1

        # 4c. Notificar por Telegram (si hay bot y registro nuevo)
        if bot and reg_id:
            ok = await notify_empleada(bot, reg_id, rec)
            if ok:
                notified += 1
            else:
                nombre = rec.get("nombre", rec["empleada_id"])
                if nombre not in sin_chat:
                    sin_chat.append(nombre)

        await asyncio.sleep(0.3)   # cortesía al webhook y a Telegram

    # 5. Reporte de email (una sola llamada al webhook con el HTML completo)
    await _send_email_report(records, filename, bot)

    # 6. Marcar archivo como procesado en la DB (solo si no hubo fallos)
    if sent_fail == 0:
        db.marcar_procesado(fhash, filename, records[0].get("formato_origen", "?"), len(records))
        log.info(
            f"  ✓ {sent_ok} registros enviados al webhook. "
            f"{notified} empleadas notificadas por Telegram."
        )
    else:
        log.warning(
            f"  ⚠ {sent_fail} registros fallaron — archivo NO marcado como procesado "
            f"(se reintentará en el siguiente ciclo)."
        )

    # 7. Alertar al admin sobre empleadas sin chat_id
    if bot and sin_chat:
        nombres = ", ".join(sin_chat)
        await notify_admin(
            bot,
            f"ℹ️ Las siguientes empleadas no tienen Telegram registrado:\n"
            f"*{nombres}*\n\n"
            f"Usa `/mapear <empleada_id> <chat_id>` para vincularlas."
        )


async def _send_email_report(records: list[dict], filename: str, bot=None):
    """
    Genera el HTML de reporte y lo envía al webhook como evento 'reporte_email'.
    Make/n8n tomará el campo 'html' y lo enviará como cuerpo del correo.
    """
    if not records:
        return

    periodo = records[0].get("periodo", "")

    # Recoger destinatarios únicos (email de empleadas en la DB)
    empleadas_vistas = set()
    destinatarios = []
    for rec in records:
        eid = rec.get("empleada_id")
        if eid and eid not in empleadas_vistas:
            empleadas_vistas.add(eid)
            emp = db.get_empleada_by_id(eid)
            if emp and emp["email"]:
                destinatarios.append(emp["email"])

    try:
        html = render_email(records, filename)
    except Exception as exc:
        log.error(f"  ✗ Error generando HTML de email: {exc}")
        if bot:
            await notify_admin(bot, f"⚠️ No se pudo generar el reporte email para `{filename}`\n{exc}")
        return

    payload = {
        "evento":        "reporte_email",
        "asunto":        f"Reporte de Asistencia — {periodo}" if periodo else f"Reporte de Asistencia — {filename}",
        "archivo":       filename,
        "periodo":       periodo,
        "total_registros": len(records),
        "total_empleadas": len(empleadas_vistas),
        "destinatarios": destinatarios,  # lista de emails; Make envía a cada uno
        "html":          html,
    }

    ok = webhook.send(payload)
    if ok:
        log.info(f"  ✉ Reporte email enviado al webhook ({len(destinatarios)} destinatarios).")
    else:
        log.error(f"  ✗ Falló el envío del reporte email al webhook.")
        if bot:
            await notify_admin(bot, f"⚠️ No se pudo enviar el reporte email de `{filename}` al webhook.")


# ── File Watcher ──────────────────────────────────────────────────

class AttendanceHandler(FileSystemEventHandler):
    def __init__(self, bot=None, loop=None):
        self._bot  = bot
        self._loop = loop

    def _dispatch_async(self, path: str):
        """Envía la tarea al event loop de asyncio."""
        if self._loop and self._loop.is_running():
            asyncio.run_coroutine_threadsafe(
                process_file(path, self._bot),
                self._loop
            )
        else:
            import asyncio as _asyncio
            _asyncio.run(process_file(path, self._bot))

    def on_created(self, event):
        if event.is_directory:
            return
        p = Path(event.src_path)
        if p.suffix.lower() in (".xls", ".xlsx"):
            log.info(f"📂 Nuevo archivo detectado: {p.name}")
            time.sleep(2)
            self._dispatch_async(str(p))

    def on_moved(self, event):
        if event.is_directory:
            return
        p = Path(event.dest_path)
        if p.suffix.lower() in (".xls", ".xlsx"):
            log.info(f"📂 Archivo movido a carpeta: {p.name}")
            time.sleep(2)
            self._dispatch_async(str(p))


def start_watcher(bot=None, loop=None) -> Observer:
    """Inicia el observer. Devuelve el objeto Observer para poder detenerlo."""
    folder = Path(WATCH_FOLDER)
    folder.mkdir(parents=True, exist_ok=True)

    log.info(f"👁  Monitoreando carpeta: {folder.resolve()}")

    handler  = AttendanceHandler(bot=bot, loop=loop)
    observer = Observer()
    observer.schedule(handler, str(folder), recursive=False)
    observer.start()

    # Procesar XLS que ya existen en la carpeta al arrancar
    for existing in sorted(folder.glob("*.xls*")):
        log.info(f"  Archivo existente: {existing.name}")
        if loop and loop.is_running():
            asyncio.run_coroutine_threadsafe(
                process_file(str(existing), bot), loop
            )

    return observer
