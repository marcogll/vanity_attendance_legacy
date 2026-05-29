"""
main.py
───────
Punto de entrada del sistema.

Arranca en paralelo:
  • Bot de Telegram (polling)
  • File Watcher (watchdog en hilo separado)
  • Scheduler de recordatorios/timeouts (tarea asyncio)

Uso:
    # 1. Crear .env con TELEGRAM_TOKEN, WEBHOOK_URL y ADMIN_CHAT_ID
    # 2. pip install -r requirements.txt
    # 3. python main.py
"""

import asyncio
import logging
import sys
from pathlib import Path

# Configurar logging antes de cualquier import interno
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(
            Path(__file__).parent / "asistencia.log",
            encoding="utf-8"
        ),
    ],
)
log = logging.getLogger("main")

# Cargar .env si existe
try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).parent / ".env")
    log.info("Variables de entorno cargadas desde .env")
except ImportError:
    log.info("python-dotenv no instalado — usando variables de entorno del sistema")

from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

import db
from config import TELEGRAM_TOKEN, WATCH_FOLDER
from bot.handlers import (
    cmd_start, cmd_misregistros, cmd_status,
    cmd_mapear, cmd_resolver,
    callback_handler, message_handler,
)
from bot.scheduler import run_scheduler
from watcher import start_watcher


def _validate_config():
    errors = []
    if TELEGRAM_TOKEN in ("TU_TOKEN_AQUI", "", None):
        errors.append("TELEGRAM_TOKEN no configurado (variable de entorno o .env)")
    if errors:
        for e in errors:
            log.error(f"Config error: {e}")
        sys.exit(1)


async def main():
    _validate_config()
    db.init_db()

    # Crear carpeta de entrada si no existe
    Path(WATCH_FOLDER).mkdir(parents=True, exist_ok=True)

    # ── Telegram Application ──────────────────────────────────────
    app = (
        Application.builder()
        .token(TELEGRAM_TOKEN)
        .build()
    )

    # Registrar handlers
    app.add_handler(CommandHandler("start",        cmd_start))
    app.add_handler(CommandHandler("misregistros", cmd_misregistros))
    app.add_handler(CommandHandler("status",       cmd_status))
    app.add_handler(CommandHandler("mapear",       cmd_mapear))
    app.add_handler(CommandHandler("resolver",     cmd_resolver))
    app.add_handler(CallbackQueryHandler(callback_handler))
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        message_handler
    ))

    bot = app.bot

    # ── Inicializar el bot ────────────────────────────────────────
    await app.initialize()
    await app.start()

    # ── Loop de asyncio ───────────────────────────────────────────
    loop = asyncio.get_event_loop()

    # Scheduler (recordatorios + timeouts) en segundo plano
    asyncio.create_task(run_scheduler(bot))

    # File Watcher en hilo separado (watchdog usa threading)
    observer = start_watcher(bot=bot, loop=loop)

    log.info("✅ Sistema de asistencia iniciado. Ctrl+C para detener.")

    try:
        # Iniciar polling del bot (bloqueante hasta Ctrl+C)
        await app.updater.start_polling(
            allowed_updates=["message", "callback_query"],
            drop_pending_updates=True,
        )
        # Mantener el loop vivo
        await asyncio.Event().wait()

    except (KeyboardInterrupt, SystemExit):
        log.info("Deteniendo sistema…")

    finally:
        observer.stop()
        observer.join()
        await app.updater.stop()
        await app.stop()
        await app.shutdown()
        log.info("Sistema detenido correctamente.")


if __name__ == "__main__":
    asyncio.run(main())
