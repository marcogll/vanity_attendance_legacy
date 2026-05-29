"""
bot/notifier.py
───────────────
Envía mensajes de asistencia a cada empleada vía Telegram
con botones inline de Confirmar / Disputar.
"""

import logging
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import TelegramError

import db
from config import ADMIN_CHAT_ID
from tiempo import calcular_tiempo, fmt_hm

log = logging.getLogger(__name__)


def _build_keyboard(empleada_id: str, fecha: str) -> InlineKeyboardMarkup:
    """Botones inline: Confirmar / Disputar."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Confirmar",
                callback_data=f"confirmar:{empleada_id}:{fecha}"
            ),
            InlineKeyboardButton(
                "⚠️ Disputar",
                callback_data=f"disputar:{empleada_id}:{fecha}"
            ),
        ]
    ])


def _format_message(rec: dict) -> str:
    """
    Construye el mensaje de notificación para una empleada.
    Incluye resumen KPI si está disponible (formato 'todos').
    """
    nombre   = rec.get("nombre", "empleada")
    fecha    = rec.get("fecha", "")
    periodo  = rec.get("periodo", "")
    entrada  = rec.get("hora_entrada") or "—"
    salida   = rec.get("hora_salida")  or "—"
    tardanza = rec.get("tardanza_min", 0)
    temp     = rec.get("salida_temp_min", 0)
    anomalia = rec.get("anomalia", False)

    # Calcular tiempos
    t = calcular_tiempo(entrada if entrada != "—" else "", salida if salida != "—" else "")

    lines = [
        f"Hola *{nombre}* 👋",
        "",
        f"Tu registro del *{fecha}* está listo.",
        "",
        "📋 *Detalle del día:*",
        f"  • Entrada:  `{entrada}`",
        f"  • Salida:   `{salida}`",
        "",
        "⏱ *Tiempo:*",
        f"  • Trabajado:  `{t['trabajados_fmt']}`",
    ]

    if t["extra_min"] > 0:
        lines.append(f"  • Extra:      `+{t['extra_fmt']}` 🌟")
    if t["faltantes_min"] > 0:
        lines.append(f"  • Faltante:   `-{t['faltantes_fmt']}` ⚠️")
    if t["completo"] and not t["extra_min"]:
        lines.append(f"  • Jornada completa ✅")

    if tardanza:
        lines.append(f"\n  ⏰ Tardanza registrada: `{tardanza} min`")
    if temp:
        lines.append(f"  🚪 Salida temprana: `{temp} min`")
    if not tardanza and not temp and not anomalia:
        lines.append("\n  Sin anomalías ✅")

    # Resumen del período si existe
    resumen = rec.get("resumen_empleada")
    if resumen:
        lines += [
            "",
            f"📊 *Resumen del período* ({periodo}):",
            f"  • Días trabajados:  {resumen.get('dias_trabajo', '—')}",
            f"  • Días presentes:   {resumen.get('dias_asistencia', '—')}",
            f"  • Ausencias:        {resumen.get('dias_ausente', '—')}",
            f"  • Llegadas tardías: {resumen.get('dias_tarde', '—')}",
            f"  • Salidas tempranas:{resumen.get('dias_salida_temp', '—')}",
        ]

    lines += [
        "",
        "Por favor confirma que estos datos son correctos:",
    ]

    return "\n".join(lines)


async def notify_empleada(bot: Bot, registro_id: int, rec: dict) -> bool:
    """
    Envía el mensaje de notificación a la empleada.
    Devuelve True si se envió correctamente.
    """
    empleada_id = rec.get("empleada_id")
    fecha       = rec.get("fecha")

    # Buscar chat_id en la DB
    emp = db.get_empleada_by_id(empleada_id)
    if not emp or not emp["chat_id"]:
        log.warning(
            f"[notifier] Empleada {empleada_id} ({rec.get('nombre')}) "
            f"no tiene chat_id registrado — no se puede notificar."
        )
        return False

    chat_id  = emp["chat_id"]
    text     = _format_message(rec)
    keyboard = _build_keyboard(empleada_id, fecha)

    try:
        await bot.send_message(
            chat_id=chat_id,
            text=text,
            parse_mode="Markdown",
            reply_markup=keyboard,
        )
        db.set_notificado(registro_id)
        log.info(f"[notifier] ✓ Mensaje enviado a {rec.get('nombre')} (chat_id={chat_id}) — {fecha}")
        return True

    except TelegramError as exc:
        log.error(f"[notifier] Error al enviar a chat_id={chat_id}: {exc}")
        return False


async def notify_admin(bot: Bot, message: str):
    """Envía un mensaje de alerta al administrador."""
    if not ADMIN_CHAT_ID:
        log.warning("[notifier] ADMIN_CHAT_ID no configurado — alerta no enviada")
        return
    try:
        await bot.send_message(
            chat_id=ADMIN_CHAT_ID,
            text=message,
            parse_mode="Markdown",
        )
    except TelegramError as exc:
        log.error(f"[notifier] Error al notificar al admin: {exc}")


async def send_reminder(bot: Bot, registro_id: int, rec: dict) -> bool:
    """Reenvía el recordatorio a las 24h sin respuesta."""
    empleada_id = rec["empleada_id"] if isinstance(rec, dict) else rec[1]
    fecha       = rec["fecha"]       if isinstance(rec, dict) else rec[4]
    nombre      = rec["nombre"]      if isinstance(rec, dict) else rec[2]

    emp = db.get_empleada_by_id(str(empleada_id))
    if not emp or not emp["chat_id"]:
        return False

    text = (
        f"👋 *{nombre}*, recordatorio:\n\n"
        f"Tu registro del *{fecha}* todavía está pendiente de confirmación.\n"
        f"Por favor responde para certificarlo."
    )
    keyboard = _build_keyboard(str(empleada_id), str(fecha))

    try:
        await bot.send_message(
            chat_id=emp["chat_id"],
            text=text,
            parse_mode="Markdown",
            reply_markup=keyboard,
        )
        db.set_reminder_enviado(registro_id)
        log.info(f"[notifier] Recordatorio enviado a {nombre} — {fecha}")
        return True
    except TelegramError as exc:
        log.error(f"[notifier] Error en recordatorio: {exc}")
        return False
