"""
config.py — Toda la configuración del sistema en un solo lugar.
Edita este archivo antes de correr main.py.
"""

import os
from pathlib import Path

# ─────────────────────────────────────────────
#  PATHS
# ─────────────────────────────────────────────
BASE_DIR          = Path(__file__).parent
# En Docker, DB y logs van en /app/data (volumen montado).
# En desarrollo local, caen junto al código.
_DATA_DIR         = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data")))
_DATA_DIR.mkdir(parents=True, exist_ok=True)

WATCH_FOLDER      = Path(os.getenv("WATCH_FOLDER", str(BASE_DIR / "incoming")))
DB_PATH           = _DATA_DIR / "asistencia.db"
PROCESSED_LOG     = _DATA_DIR / "processed_files.json"   # legacy, ya no se usa activamente
EMPLEADAS_FILE    = _DATA_DIR / "empleadas.json"
LOG_FILE          = _DATA_DIR / "asistencia.log"

# ─────────────────────────────────────────────
#  WEBHOOK (Make / n8n / Zapier)
# ─────────────────────────────────────────────
WEBHOOK_URL       = os.getenv("WEBHOOK_URL", "https://hook.make.com/TU_WEBHOOK_AQUI")
WEBHOOK_TIMEOUT   = 15           # segundos
WEBHOOK_RETRIES   = 3            # reintentos en caso de fallo
WEBHOOK_BACKOFF   = [2, 4, 8]   # segundos de espera entre reintentos

# ─────────────────────────────────────────────
#  TELEGRAM
# ─────────────────────────────────────────────
TELEGRAM_TOKEN    = os.getenv("TELEGRAM_TOKEN", "TU_TOKEN_AQUI")
ADMIN_CHAT_ID     = int(os.getenv("ADMIN_CHAT_ID", "0"))  # chat_id del administrador

# Timeouts de confirmación
REMINDER_HOURS    = 24   # recordatorio si no confirma en N horas
TIMEOUT_HOURS     = 48   # marcar sin_confirmar si no responde en N horas

# ─────────────────────────────────────────────
#  AUDITORÍA DOBLE
# ─────────────────────────────────────────────
# El sistema parsea cada archivo DOS veces y compara los resultados.
# Si los resultados difieren, se loguea la discrepancia y NO se envía
# hasta que se resuelva (o se fuerza con FORCE_ON_AUDIT_MISMATCH=True).
FORCE_ON_AUDIT_MISMATCH = False   # True: envía igual aunque haya diferencia

# ─────────────────────────────────────────────
#  JORNADA LABORAL
# ─────────────────────────────────────────────
JORNADA_MIN = int(os.getenv("JORNADA_MIN", "480"))  # 8 horas por defecto
