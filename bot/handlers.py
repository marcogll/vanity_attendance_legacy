"""
bot/handlers.py
───────────────
Comandos y callbacks del bot de Telegram.

Comandos disponibles:
  /start           → empleada se registra (guarda chat_id)
  /misregistros    → muestra últimos 5 registros con estado
  /disputar <msg>  → abre disputa con texto libre
  /status          → admin: resumen de confirmaciones (solo ADMIN_CHAT_ID)
  /resolver <eid> <fecha> <nota> → admin: resuelve una disputa
"""

import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes

import db
import webhook
from config import ADMIN_CHAT_ID
from bot.notifier import notify_admin

log = logging.getLogger(__name__)

# Estados de conversación para disputa
_DISPUTING: dict[int, dict] = {}   # chat_id → {"empleada_id": ..., "fecha": ...}


# ── /start ────────────────────────────────────────────────────────

async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    name    = update.effective_user.first_name or "empleada"

    # Verificar si ya está registrada
    existing = db.get_empleada_by_chat(chat_id)
    if existing:
        await update.message.reply_text(
            f"¡Ya estás registrada, *{existing['nombre'] or name}* ✅\n"
            f"Recibirás notificaciones de asistencia aquí.",
            parse_mode="Markdown"
        )
        return

    # Buscar si ya existe la empleada en registros sin chat_id
    # (match por nombre aproximado — el admin puede completar manualmente)
    db.register_empleada(
        empleada_id=str(chat_id),   # ID provisional hasta que el admin la mapee
        nombre=name,
        chat_id=chat_id,
    )

    await update.message.reply_text(
        f"¡Hola *{name}*! 👋\n\n"
        f"Quedaste registrada en el sistema de asistencia de *Vanity*.\n\n"
        f"Comparte tu ID de empleada con tu administrador para que "
        f"tus notificaciones queden correctamente vinculadas.\n\n"
        f"Tu chat ID es: `{chat_id}`",
        parse_mode="Markdown"
    )
    log.info(f"[handlers] Nueva empleada registrada: {name} chat_id={chat_id}")

    # Notificar al admin
    await notify_admin(
        ctx.bot,
        f"👤 Nueva empleada registrada:\n"
        f"Nombre: *{name}*\n"
        f"chat\\_id: `{chat_id}`\n\n"
        f"Usa `/mapear <empleada_id> {chat_id}` para vincularla."
    )


# ── /misregistros ─────────────────────────────────────────────────

async def cmd_misregistros(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    emp = db.get_empleada_by_chat(chat_id)

    if not emp:
        await update.message.reply_text(
            "No estás registrada. Escribe /start para registrarte."
        )
        return

    registros = db.get_ultimos_registros(emp["empleada_id"], n=5)
    if not registros:
        await update.message.reply_text("No tienes registros aún.")
        return

    _ICONS = {
        "pendiente":    "🕐",
        "confirmado":   "✅",
        "disputado":    "⚠️",
        "sin_confirmar":"❌",
        "resuelto":     "🔧",
    }

    lines = [f"📋 *Tus últimos registros, {emp['nombre']}:*\n"]
    for r in registros:
        icon   = _ICONS.get(r["confirmacion"], "?")
        estado = r["confirmacion"]
        entrada = r["hora_entrada"] or "—"
        salida  = r["hora_salida"]  or "—"
        lines.append(
            f"{icon} *{r['fecha']}*  {entrada} → {salida}  `{estado}`"
        )
        if r["tardanza_min"]:
            lines.append(f"   ⏰ Tardanza: {r['tardanza_min']} min")
        if r["comentario_disputa"]:
            lines.append(f"   💬 _{r['comentario_disputa']}_")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


# ── Callbacks de botones inline (Confirmar / Disputar) ────────────

async def callback_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    query   = update.callback_query
    chat_id = query.from_user.id
    data    = query.data   # "confirmar:1:2026-05-01" o "disputar:1:2026-05-01"

    await query.answer()

    emp = db.get_empleada_by_chat(chat_id)
    if not emp:
        await query.edit_message_text(
            "⚠️ No estás registrada. Escribe /start primero."
        )
        return

    parts = data.split(":")
    if len(parts) != 3:
        return

    action, empleada_id, fecha = parts

    # Verificar que sea la misma empleada
    if emp["empleada_id"] != empleada_id:
        await query.answer("Este mensaje no es para ti.", show_alert=True)
        return

    if action == "confirmar":
        db.set_confirmacion(empleada_id, fecha, "confirmado")
        webhook.send_confirmacion(
            empleada_id=empleada_id,
            nombre=emp["nombre"],
            fecha=fecha,
            estado="confirmado",
            chat_id=chat_id,
        )
        await query.edit_message_text(
            f"✅ ¡Gracias, *{emp['nombre']}*!\n"
            f"Tu registro del *{fecha}* quedó certificado.",
            parse_mode="Markdown"
        )
        log.info(f"[handlers] CONFIRMADO: {emp['nombre']} {fecha}")

    elif action == "disputar":
        # Guardar estado en memoria para esperar el texto de disputa
        _DISPUTING[chat_id] = {"empleada_id": empleada_id, "fecha": fecha}
        await query.edit_message_text(
            f"⚠️ Entendido, *{emp['nombre']}*.\n\n"
            f"Describe brevemente el error en tu registro del *{fecha}*\n"
            f"(escribe tu mensaje a continuación):",
            parse_mode="Markdown"
        )
        log.info(f"[handlers] DISPUTA iniciada: {emp['nombre']} {fecha}")


async def message_handler(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Captura el texto de disputa si la empleada está en modo disputa."""
    chat_id = update.effective_chat.id

    if chat_id not in _DISPUTING:
        return   # mensaje normal, no es una disputa activa

    disputa = _DISPUTING.pop(chat_id)
    comentario   = update.message.text.strip()
    empleada_id  = disputa["empleada_id"]
    fecha        = disputa["fecha"]

    emp = db.get_empleada_by_chat(chat_id)
    nombre = emp["nombre"] if emp else "?"

    db.set_confirmacion(empleada_id, fecha, "disputado", comentario)
    webhook.send_confirmacion(
        empleada_id=empleada_id,
        nombre=nombre,
        fecha=fecha,
        estado="disputado",
        comentario=comentario,
        chat_id=chat_id,
    )

    await update.message.reply_text(
        f"📩 Recibimos tu disputa para el *{fecha}*.\n"
        f"El equipo la revisará y te contactará pronto.",
        parse_mode="Markdown"
    )

    # Alertar al admin
    await notify_admin(
        ctx.bot,
        f"🚨 *Disputa recibida*\n"
        f"Empleada: *{nombre}* (ID: {empleada_id})\n"
        f"Fecha: *{fecha}*\n"
        f"Motivo: _{comentario}_"
    )
    log.info(f"[handlers] DISPUTA registrada: {nombre} {fecha} — {comentario[:80]}")


# ── Comandos de admin ─────────────────────────────────────────────

async def cmd_status(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if update.effective_chat.id != ADMIN_CHAT_ID:
        await update.message.reply_text("⛔ Comando solo para administradores.")
        return

    rows = db.get_pendientes_resumen()
    if not rows:
        await update.message.reply_text("No hay registros en la base de datos.")
        return

    lines = ["📊 *Estado de confirmaciones:*\n"]
    for r in rows:
        lines.append(
            f"👤 *{r['nombre']}* (ID {r['empleada_id']})\n"
            f"   Total: {r['total']}  ·  "
            f"✅ {r['confirmados']}  ·  "
            f"⚠️ {r['disputados']}  ·  "
            f"🕐 {r['pendientes']}  ·  "
            f"❌ {r['sin_confirmar']}"
        )

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")


async def cmd_mapear(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    /mapear <empleada_id_del_sistema> <chat_id_telegram>
    Vincula el ID del sistema biométrico con el chat_id de Telegram.
    """
    if update.effective_chat.id != ADMIN_CHAT_ID:
        await update.message.reply_text("⛔ Comando solo para administradores.")
        return

    args = ctx.args
    if len(args) != 2:
        await update.message.reply_text("Uso: /mapear <empleada_id> <chat_id>")
        return

    empleada_id, chat_id_str = args
    try:
        chat_id = int(chat_id_str)
    except ValueError:
        await update.message.reply_text("chat_id debe ser un número entero.")
        return

    # Buscar nombre en registros
    registros = db.get_ultimos_registros(empleada_id, n=1)
    nombre = registros[0]["nombre"] if registros else "?"

    db.register_empleada(empleada_id, nombre, chat_id)
    await update.message.reply_text(
        f"✅ Empleada *{nombre}* (ID {empleada_id}) vinculada a chat\\_id `{chat_id}`.",
        parse_mode="Markdown"
    )
    log.info(f"[handlers] Mapeo: empleada_id={empleada_id} → chat_id={chat_id}")


async def cmd_resolver(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    /resolver <empleada_id> <fecha> <nota>
    Marca una disputa como resuelta.
    """
    if update.effective_chat.id != ADMIN_CHAT_ID:
        await update.message.reply_text("⛔ Comando solo para administradores.")
        return

    if len(ctx.args) < 3:
        await update.message.reply_text("Uso: /resolver <empleada_id> <fecha YYYY-MM-DD> <nota>")
        return

    empleada_id = ctx.args[0]
    fecha       = ctx.args[1]
    nota        = " ".join(ctx.args[2:])

    db.set_confirmacion(empleada_id, fecha, "resuelto", nota)
    webhook.send_confirmacion(
        empleada_id=empleada_id,
        nombre="",
        fecha=fecha,
        estado="resuelto",
        comentario=nota,
    )
    await update.message.reply_text(
        f"🔧 Disputa de empleada {empleada_id} del {fecha} marcada como *resuelta*.\nNota: _{nota}_",
        parse_mode="Markdown"
    )
