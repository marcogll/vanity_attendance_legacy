<p align="center">
  <a href="https://soul23.mx">
    <picture>
      <source
        media="(prefers-color-scheme: dark)"
        srcset="https://raw.githubusercontent.com/marcogll/mg_data_storage/refs/heads/main/soul23/logo/soul23_logo_wh.png">
      <source
        media="(prefers-color-scheme: light)"
        srcset="https://raw.githubusercontent.com/marcogll/mg_data_storage/refs/heads/main/soul23/logo/soul23_logo_blk.png">
      <img
        src="https://raw.githubusercontent.com/marcogll/mg_data_storage/refs/heads/main/soul23/logo/soul23_logo_blk.png"
        width="110"
        alt="Soul:23">
    </picture>
  </a>
</p>

<h1 align="center">Vanity Attendance</h1>


[![License: MITNC-1.0](https://img.shields.io/badge/License-MITNC--1.0-red.svg)](https://github.com/the-shop/mitnc/blob/main/LICENSE)

<p align="center">
  Certificación biométrica de asistencia automatizada — parsing XLS, confirmación por Telegram y reporting por webhook.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3a3a3a?style=flat-square&logo=python&logoColor=white">
  <img src="https://img.shields.io/badge/Telegram-3a3a3a?style=flat-square&logo=telegram&logoColor=white">
  <img src="https://img.shields.io/badge/SQLite-3a3a3a?style=flat-square&logo=sqlite&logoColor=white">
  <img src="https://img.shields.io/badge/Docker-3a3a3a?style=flat-square&logo=docker&logoColor=white">
</p>

---

## Description

Certificación de asistencia biométrica automatizada: vigila una carpeta por exports XLS de un terminal biométrico ZKTeco, los parsea con doble auditoría, guarda registros en SQLite, envía cada entrada a un webhook de Make/n8n, notifica a cada empleado registrado vía Telegram para confirmación y envía un reporte HTML completo de asistencia al final de cada lote.

## Overview

Watches a folder for XLS exports from a ZKTeco biometric terminal, parses them with a double-audit pass, stores records in SQLite, sends each attendance entry to a Make/n8n webhook, notifies every registered employee via Telegram for confirmation, and emails a full HTML attendance report at the end of each batch.

## Architecture

```
incoming/          ← Drop XLS exports here (watchdog picks them up)
  └─ file.xls
        │
        ▼
  Format detection (informe / todos)
        │
        ▼
  Double-audit parse  ─── mismatch? ──→ admin alert, file held
        │
        ▼
  SQLite upsert  ──── preserves confirmed records on re-import
        │
        ├──→ Webhook POST  (per-record: evento=registro_asistencia)
        ├──→ Telegram bot  (inline confirm/dispute buttons per employee)
        └──→ Webhook POST  (per-file:  evento=reporte_email + full HTML)
```

## Supported Formats

| Format | Sheet names | Source |
|--------|-------------|--------|
| `informe` | Estadísticas de anormalías, Registros de asistencia | Informe de asistencia.xls |
| `todos`   | Anormal, Detalle de formulario | Todos los informes.xls |

## Setup

**1. Configure environment**

```bash
cp .env.example .env
# Fill in TELEGRAM_TOKEN, ADMIN_CHAT_ID, WEBHOOK_URL
```

**2. Run with Docker**

```bash
docker compose up -d
```

**3. Drop XLS files**

```bash
cp "Informe de asistencia.xls" ./incoming/
```

The bot processes the file automatically, notifies employees, and sends the email report to your webhook.

## Telegram Commands

| Command | Access | Description |
|---------|--------|-------------|
| `/start` | Employee | Register and link Telegram to employee ID |
| `/misregistros` | Employee | Show last 5 attendance records |
| `/status` | Admin | Global pending/confirmed/disputed summary |
| `/mapear <id> <chat_id>` | Admin | Link an employee to a Telegram account |
| `/resolver <id> <fecha> <nota>` | Admin | Manually resolve a disputed record |

## Webhook Events

| `evento` | Trigger | Key fields |
|----------|---------|------------|
| `registro_asistencia` | Per record, on file import | empleada_id, fecha, hora_entrada, hora_salida, confirmacion |
| `confirmacion_telegram` | Employee confirms or disputes | empleada_id, fecha, confirmacion, comentario_disputa |
| `reporte_email` | Once per file, after all records | asunto, html, destinatarios[ ] |

## Environment Variables

| Variable | Description |
|----------|-------------|
| `TELEGRAM_TOKEN` | Bot token from @BotFather |
| `ADMIN_CHAT_ID` | Your personal Telegram chat_id |
| `WEBHOOK_URL` | Make / n8n / Zapier webhook endpoint |
| `JORNADA_MIN` | Standard workday in minutes (default: 480) |
| `DATA_DIR` | Path for SQLite and logs (default: `./data`) |
| `WATCH_FOLDER` | Path to watch for incoming XLS (default: `./incoming`) |

## Sample Files

Reference XLS exports from the biometric terminal are in `samples/`. Use them to test parsing without access to the physical device.

---

<p align="center">
  <sub>Vanity V Carranza · Internal tooling · Not for public distribution</sub>
</p>
