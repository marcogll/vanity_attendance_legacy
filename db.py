"""
db.py
─────
Base de datos SQLite local.
Almacena registros de asistencia y su estado de confirmación Telegram.
Siempre mantiene el estado MÁS RECIENTE por empleada+fecha.
"""

import sqlite3
import logging
from datetime import datetime
from pathlib import Path
from config import DB_PATH

log = logging.getLogger(__name__)


def _conn() -> sqlite3.Connection:
    con = sqlite3.connect(str(DB_PATH))
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def init_db():
    """Crea tablas e índices si no existen. Idempotente."""
    with _conn() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS registros (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            empleada_id         TEXT    NOT NULL,
            nombre              TEXT,
            departamento        TEXT,
            fecha               TEXT    NOT NULL,
            hora_entrada        TEXT,
            hora_salida         TEXT,
            periodo1_entrada    TEXT,
            periodo1_salida     TEXT,
            periodo2_entrada    TEXT,
            periodo2_salida     TEXT,
            tardanza_min        INTEGER DEFAULT 0,
            salida_temp_min     INTEGER DEFAULT 0,
            anomalia            INTEGER DEFAULT 0,
            notas               TEXT,
            periodo             TEXT,
            archivo_fuente      TEXT,
            formato_origen      TEXT,
            confirmacion        TEXT    DEFAULT 'pendiente',
            comentario_disputa  TEXT,
            notificado_en       TEXT,
            respondido_en       TEXT,
            reminder_enviado    INTEGER DEFAULT 0,
            actualizado_en      TEXT    DEFAULT (datetime('now')),
            creado_en           TEXT    DEFAULT (datetime('now')),
            UNIQUE(empleada_id, fecha)
        );

        CREATE TABLE IF NOT EXISTS empleadas (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            empleada_id     TEXT    UNIQUE NOT NULL,
            nombre          TEXT,
            chat_id         INTEGER,
            email           TEXT,
            activa          INTEGER DEFAULT 1,
            registrada_en   TEXT    DEFAULT (datetime('now')),
            actualizada_en  TEXT    DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS archivos_procesados (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            hash_md5    TEXT UNIQUE NOT NULL,
            archivo     TEXT,
            formato     TEXT,
            registros   INTEGER DEFAULT 0,
            procesado_en TEXT   DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_reg_empleada ON registros(empleada_id);
        CREATE INDEX IF NOT EXISTS idx_reg_fecha    ON registros(fecha);
        CREATE INDEX IF NOT EXISTS idx_reg_conf     ON registros(confirmacion);
        """)
    log.info("[db] Base de datos lista")


# ── Registros ─────────────────────────────────────────────────────

def upsert_registro(rec: dict) -> int | None:
    """
    Inserta o actualiza un registro.
    Si ya existe la clave (empleada_id, fecha):
      - Si confirmación es 'pendiente': actualiza todos los campos
      - Si ya fue confirmado/disputado: actualiza solo campos técnicos,
        preserva el estado de confirmación
    Devuelve el id del registro.
    """
    with _conn() as con:
        existing = con.execute(
            "SELECT id, confirmacion FROM registros WHERE empleada_id=? AND fecha=?",
            (rec["empleada_id"], rec["fecha"])
        ).fetchone()

        now = datetime.now().isoformat()

        if existing:
            confirmacion_actual = existing["confirmacion"]
            # Si ya fue confirmado, solo actualizamos datos técnicos
            if confirmacion_actual in ("confirmado", "disputado", "resuelto"):
                con.execute("""
                    UPDATE registros SET
                        hora_entrada=?, hora_salida=?,
                        periodo1_entrada=?, periodo1_salida=?,
                        periodo2_entrada=?, periodo2_salida=?,
                        tardanza_min=?, salida_temp_min=?,
                        anomalia=?, notas=?, archivo_fuente=?,
                        formato_origen=?, actualizado_en=?
                    WHERE id=?
                """, (
                    rec.get("hora_entrada"), rec.get("hora_salida"),
                    rec.get("periodo1_entrada"), rec.get("periodo1_salida"),
                    rec.get("periodo2_entrada"), rec.get("periodo2_salida"),
                    rec.get("tardanza_min", 0), rec.get("salida_temp_min", 0),
                    int(rec.get("anomalia", False)), rec.get("notas"),
                    rec.get("archivo_fuente"), rec.get("formato_origen"),
                    now, existing["id"]
                ))
            else:
                # pendiente o sin_confirmar: actualizar todo
                con.execute("""
                    UPDATE registros SET
                        nombre=?, departamento=?,
                        hora_entrada=?, hora_salida=?,
                        periodo1_entrada=?, periodo1_salida=?,
                        periodo2_entrada=?, periodo2_salida=?,
                        tardanza_min=?, salida_temp_min=?,
                        anomalia=?, notas=?, periodo=?,
                        archivo_fuente=?, formato_origen=?, actualizado_en=?
                    WHERE id=?
                """, (
                    rec.get("nombre"), rec.get("departamento"),
                    rec.get("hora_entrada"), rec.get("hora_salida"),
                    rec.get("periodo1_entrada"), rec.get("periodo1_salida"),
                    rec.get("periodo2_entrada"), rec.get("periodo2_salida"),
                    rec.get("tardanza_min", 0), rec.get("salida_temp_min", 0),
                    int(rec.get("anomalia", False)), rec.get("notas"),
                    rec.get("periodo"), rec.get("archivo_fuente"),
                    rec.get("formato_origen"), now,
                    existing["id"]
                ))
            return existing["id"]

        cur = con.execute("""
            INSERT INTO registros
              (empleada_id, nombre, departamento, fecha,
               hora_entrada, hora_salida,
               periodo1_entrada, periodo1_salida,
               periodo2_entrada, periodo2_salida,
               tardanza_min, salida_temp_min, anomalia,
               notas, periodo, archivo_fuente, formato_origen)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            rec["empleada_id"], rec.get("nombre"), rec.get("departamento"),
            rec["fecha"], rec.get("hora_entrada"), rec.get("hora_salida"),
            rec.get("periodo1_entrada"), rec.get("periodo1_salida"),
            rec.get("periodo2_entrada"), rec.get("periodo2_salida"),
            rec.get("tardanza_min", 0), rec.get("salida_temp_min", 0),
            int(rec.get("anomalia", False)),
            rec.get("notas"), rec.get("periodo"),
            rec["archivo_fuente"], rec.get("formato_origen"),
        ))
        return cur.lastrowid


def set_notificado(registro_id: int):
    with _conn() as con:
        con.execute(
            "UPDATE registros SET notificado_en=?, actualizado_en=? WHERE id=?",
            (datetime.now().isoformat(), datetime.now().isoformat(), registro_id)
        )


def set_confirmacion(empleada_id: str, fecha: str, estado: str, comentario: str = ""):
    now = datetime.now().isoformat()
    with _conn() as con:
        con.execute("""
            UPDATE registros
            SET confirmacion=?, comentario_disputa=?, respondido_en=?, actualizado_en=?
            WHERE empleada_id=? AND fecha=?
              AND confirmacion IN ('pendiente', 'sin_confirmar')
        """, (estado, comentario, now, now, empleada_id, fecha))


def set_reminder_enviado(registro_id: int):
    with _conn() as con:
        con.execute(
            "UPDATE registros SET reminder_enviado=1, actualizado_en=? WHERE id=?",
            (datetime.now().isoformat(), registro_id)
        )


def get_pendientes(horas: int) -> list[sqlite3.Row]:
    """Registros pendientes notificados hace más de `horas` horas."""
    with _conn() as con:
        return con.execute("""
            SELECT * FROM registros
            WHERE confirmacion='pendiente'
              AND notificado_en IS NOT NULL
              AND datetime(notificado_en, ?) < datetime('now')
        """, (f"+{horas} hours",)).fetchall()


def get_registro(empleada_id: str, fecha: str) -> sqlite3.Row | None:
    with _conn() as con:
        return con.execute(
            "SELECT * FROM registros WHERE empleada_id=? AND fecha=? ORDER BY id DESC LIMIT 1",
            (empleada_id, fecha)
        ).fetchone()


def get_ultimos_registros(empleada_id: str, n: int = 5) -> list[sqlite3.Row]:
    with _conn() as con:
        return con.execute(
            "SELECT * FROM registros WHERE empleada_id=? ORDER BY fecha DESC LIMIT ?",
            (empleada_id, n)
        ).fetchall()


def get_registros_por_archivo(archivo: str) -> list[sqlite3.Row]:
    """Todos los registros del archivo más reciente de una fuente."""
    with _conn() as con:
        return con.execute(
            "SELECT * FROM registros WHERE archivo_fuente=? ORDER BY empleada_id, fecha",
            (archivo,)
        ).fetchall()


def get_pendientes_resumen() -> list[sqlite3.Row]:
    with _conn() as con:
        return con.execute("""
            SELECT empleada_id, nombre,
                   COUNT(*) as total,
                   SUM(CASE WHEN confirmacion='pendiente'    THEN 1 ELSE 0 END) as pendientes,
                   SUM(CASE WHEN confirmacion='confirmado'   THEN 1 ELSE 0 END) as confirmados,
                   SUM(CASE WHEN confirmacion='disputado'    THEN 1 ELSE 0 END) as disputados,
                   SUM(CASE WHEN confirmacion='sin_confirmar'THEN 1 ELSE 0 END) as sin_confirmar
            FROM registros
            GROUP BY empleada_id
            ORDER BY empleada_id
        """).fetchall()


def get_estado_actual() -> list[sqlite3.Row]:
    """Estado más reciente de cada empleada (para el reporte general)."""
    with _conn() as con:
        return con.execute("""
            SELECT r.*, e.email, e.chat_id
            FROM registros r
            LEFT JOIN empleadas e ON r.empleada_id = e.empleada_id
            WHERE r.fecha = (
                SELECT MAX(r2.fecha) FROM registros r2 WHERE r2.empleada_id = r.empleada_id
            )
            ORDER BY r.empleada_id
        """).fetchall()


# ── Archivos procesados ───────────────────────────────────────────

def marcar_procesado(hash_md5: str, archivo: str, formato: str, n_registros: int):
    with _conn() as con:
        con.execute("""
            INSERT OR REPLACE INTO archivos_procesados (hash_md5, archivo, formato, registros)
            VALUES (?,?,?,?)
        """, (hash_md5, archivo, formato, n_registros))


def ya_procesado(hash_md5: str) -> bool:
    with _conn() as con:
        row = con.execute(
            "SELECT id FROM archivos_procesados WHERE hash_md5=?", (hash_md5,)
        ).fetchone()
        return row is not None


# ── Empleadas ─────────────────────────────────────────────────────

def get_empleada_by_chat(chat_id: int) -> sqlite3.Row | None:
    with _conn() as con:
        return con.execute(
            "SELECT * FROM empleadas WHERE chat_id=?", (chat_id,)
        ).fetchone()


def get_empleada_by_id(empleada_id: str) -> sqlite3.Row | None:
    with _conn() as con:
        return con.execute(
            "SELECT * FROM empleadas WHERE empleada_id=?", (empleada_id,)
        ).fetchone()


def register_empleada(empleada_id: str, nombre: str, chat_id: int, email: str = ""):
    now = datetime.now().isoformat()
    with _conn() as con:
        con.execute("""
            INSERT INTO empleadas (empleada_id, nombre, chat_id, email)
            VALUES (?,?,?,?)
            ON CONFLICT(empleada_id) DO UPDATE SET
                chat_id=excluded.chat_id,
                nombre=excluded.nombre,
                email=CASE WHEN excluded.email != '' THEN excluded.email ELSE email END,
                actualizada_en=?
        """, (empleada_id, nombre, chat_id, email, now))


def all_empleadas() -> list[sqlite3.Row]:
    with _conn() as con:
        return con.execute("SELECT * FROM empleadas WHERE activa=1").fetchall()
