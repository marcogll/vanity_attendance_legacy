"""
email_render.py
───────────────
Genera el HTML del reporte de asistencia para enviar por correo.
El HTML es self-contained (inline CSS) para máxima compatibilidad
con clientes de email (Gmail, Outlook, Apple Mail).
"""

from tiempo import calcular_tiempo, fmt_hm, JORNADA_MIN
from datetime import datetime


# ── Colores ──────────────────────────────────────────────────────
C_BLUE   = "#1F3864"
C_ACCENT = "#2E75B6"
C_GREEN  = "#E2EFDA"
C_YELLOW = "#FFF2CC"
C_RED    = "#FCE4D6"
C_GRAY   = "#F5F5F5"
C_DKGRAY = "#595959"


def _estado_badge(estado: str) -> str:
    colors = {
        "confirmado":   ("#E2EFDA", "#2D6A2D", "✅ Confirmado"),
        "disputado":    ("#FCE4D6", "#8B0000", "⚠️ Disputado"),
        "sin_confirmar":("#FFF2CC", "#7D5F00", "❌ Sin confirmar"),
        "pendiente":    ("#D5E8F0", "#1F3864", "🕐 Pendiente"),
        "resuelto":     ("#E8E8E8", "#333",    "🔧 Resuelto"),
    }
    bg, color, label = colors.get(estado, ("#eee", "#333", estado))
    return (
        f'<span style="background:{bg};color:{color};padding:2px 8px;'
        f'border-radius:10px;font-size:11px;font-weight:700">{label}</span>'
    )


def _anomalia_row(rec: dict) -> str:
    """Fila de la tabla de registros diarios."""
    fecha    = rec.get("fecha", "")
    entrada  = rec.get("hora_entrada") or "—"
    salida   = rec.get("hora_salida")  or "—"
    tardanza = rec.get("tardanza_min", 0)
    temp     = rec.get("salida_temp_min", 0)
    estado   = rec.get("confirmacion", "pendiente")
    notas    = rec.get("notas") or ""

    t = calcular_tiempo(
        entrada if entrada != "—" else "",
        salida  if salida  != "—" else ""
    )

    # Color de fila
    if tardanza or temp:
        row_bg = C_YELLOW
    elif not entrada or entrada == "—":
        row_bg = C_RED
    elif t["completo"]:
        row_bg = "#FFFFFF"
    else:
        row_bg = "#FAFAFA"

    # Tiempo trabajado
    trab_color = "#8B0000" if t["faltantes_min"] > 30 else (
        "#2D6A2D" if t["extra_min"] > 0 else C_DKGRAY
    )

    extra_str = f'<br><small style="color:#2D6A2D">+{t["extra_fmt"]} extra</small>' if t["extra_min"] > 0 else ""
    falt_str  = f'<br><small style="color:#8B0000">−{t["faltantes_fmt"]} faltante</small>' if t["faltantes_min"] > 0 else ""

    return f"""
    <tr style="background:{row_bg}">
      <td style="padding:6px 10px;border-bottom:1px solid #e0e0e0;font-size:12px;white-space:nowrap">{fecha}</td>
      <td style="padding:6px 10px;border-bottom:1px solid #e0e0e0;font-size:12px;text-align:center;font-family:monospace">{entrada}</td>
      <td style="padding:6px 10px;border-bottom:1px solid #e0e0e0;font-size:12px;text-align:center;font-family:monospace">{salida}</td>
      <td style="padding:6px 10px;border-bottom:1px solid #e0e0e0;font-size:12px;text-align:center;color:{trab_color}">
        <strong>{t['trabajados_fmt']}</strong>{extra_str}{falt_str}
      </td>
      <td style="padding:6px 10px;border-bottom:1px solid #e0e0e0;font-size:11px;text-align:center">
        {'⏰ '+str(tardanza)+'m' if tardanza else ('🚪 '+str(temp)+'m' if temp else ('—' if entrada != '—' else '<span style="color:#c00">Ausente</span>'))}
      </td>
      <td style="padding:6px 10px;border-bottom:1px solid #e0e0e0;font-size:11px">{_estado_badge(estado)}</td>
      <td style="padding:6px 10px;border-bottom:1px solid #e0e0e0;font-size:11px;color:{C_DKGRAY}">{notas}</td>
    </tr>"""


def _empleada_section(nombre: str, empleada_id: str, registros: list[dict], resumen: dict | None) -> str:
    """Sección HTML completa por empleada."""

    # KPIs del período
    total_trab = sum(
        calcular_tiempo(r.get("hora_entrada",""), r.get("hora_salida",""))["trabajados_min"]
        for r in registros
    )
    total_falt = sum(
        calcular_tiempo(r.get("hora_entrada",""), r.get("hora_salida",""))["faltantes_min"]
        for r in registros
    )
    total_extra = sum(
        calcular_tiempo(r.get("hora_entrada",""), r.get("hora_salida",""))["extra_min"]
        for r in registros
    )
    dias_ausente   = sum(1 for r in registros if not r.get("hora_entrada"))
    dias_con_datos = len(registros) - dias_ausente
    conf_count     = sum(1 for r in registros if r.get("confirmacion") == "confirmado")
    disp_count     = sum(1 for r in registros if r.get("confirmacion") == "disputado")
    pend_count     = sum(1 for r in registros if r.get("confirmacion") == "pendiente")

    # KPIs del resumen (si viene del formato "Todos los informes")
    extra_kpis = ""
    if resumen:
        extra_kpis = f"""
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:{C_BLUE}">{resumen.get('dias_trabajo','—')}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Días trabajo</div>
        </td>
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:{C_BLUE}">{resumen.get('dias_asistencia','—')}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Presentes</div>
        </td>
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:#8B0000">{resumen.get('dias_ausente','—')}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Ausencias</div>
        </td>
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:#7D5F00">{resumen.get('dias_tarde','—')}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Tardanzas</div>
        </td>"""

    rows = "".join(_anomalia_row(r) for r in sorted(registros, key=lambda x: x.get("fecha","")))

    return f"""
  <div style="margin-bottom:32px;border:1px solid #ddd;border-radius:8px;overflow:hidden">
    <!-- Header empleada -->
    <div style="background:{C_BLUE};padding:12px 20px;display:flex;align-items:center">
      <span style="font-size:16px;font-weight:700;color:#fff">👤 {nombre}</span>
      <span style="margin-left:12px;font-size:11px;color:#A8C4E0">ID: {empleada_id}</span>
    </div>

    <!-- KPIs -->
    <table style="width:100%;border-collapse:collapse;border-bottom:2px solid #ddd">
      <tr>
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:{C_ACCENT}">{fmt_hm(total_trab)}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Total trabajado</div>
        </td>
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:#2D6A2D">+{fmt_hm(total_extra)}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Horas extra</div>
        </td>
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:#8B0000">−{fmt_hm(total_falt)}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Horas faltantes</div>
        </td>
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:#8B0000">{dias_ausente}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Días ausente</div>
        </td>
        {extra_kpis}
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:#2D6A2D">{conf_count}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Confirmados</div>
        </td>
        <td style="padding:10px 16px;text-align:center;border-right:1px solid #ddd">
          <div style="font-size:22px;font-weight:700;color:#8B0000">{disp_count}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Disputados</div>
        </td>
        <td style="padding:10px 16px;text-align:center">
          <div style="font-size:22px;font-weight:700;color:#7D5F00">{pend_count}</div>
          <div style="font-size:10px;color:{C_DKGRAY};text-transform:uppercase">Pendientes</div>
        </td>
      </tr>
    </table>

    <!-- Tabla de registros -->
    <table style="width:100%;border-collapse:collapse;font-family:Arial,sans-serif">
      <thead>
        <tr style="background:{C_ACCENT}">
          <th style="padding:7px 10px;color:#fff;font-size:11px;text-align:left">Fecha</th>
          <th style="padding:7px 10px;color:#fff;font-size:11px;text-align:center">Entrada</th>
          <th style="padding:7px 10px;color:#fff;font-size:11px;text-align:center">Salida</th>
          <th style="padding:7px 10px;color:#fff;font-size:11px;text-align:center">Trabajado</th>
          <th style="padding:7px 10px;color:#fff;font-size:11px;text-align:center">Anomalía</th>
          <th style="padding:7px 10px;color:#fff;font-size:11px;text-align:center">Estado</th>
          <th style="padding:7px 10px;color:#fff;font-size:11px;text-align:left">Notas</th>
        </tr>
      </thead>
      <tbody>{rows}</tbody>
    </table>
  </div>"""


def render_email(records: list[dict], archivo: str, empresa: str = "Vanity (V Carranza)") -> str:
    """
    Genera el HTML completo del reporte de asistencia.
    `records` es la lista completa de registros del archivo procesado.
    Retorna un string HTML listo para incrustar en el campo 'html' del webhook.
    """
    now      = datetime.now().strftime("%d/%m/%Y %H:%M")
    periodo  = records[0].get("periodo", "") if records else ""

    # Agrupar por empleada
    from collections import defaultdict
    grupos: dict[str, list] = defaultdict(list)
    resumenes: dict[str, dict] = {}
    for r in records:
        eid = r.get("empleada_id", "?")
        grupos[eid].append(r)
        if r.get("resumen_empleada"):
            resumenes[eid] = r["resumen_empleada"]

    secciones = "".join(
        _empleada_section(
            nombre    = recs[0].get("nombre", eid),
            empleada_id = eid,
            registros = recs,
            resumen   = resumenes.get(eid),
        )
        for eid, recs in sorted(grupos.items())
    )

    total_empleadas = len(grupos)
    total_registros = len(records)

    return f"""<!DOCTYPE html>
<html lang="es">
<head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="margin:0;padding:0;background:#f0f2f5;font-family:Arial,sans-serif">
<table width="100%" cellpadding="0" cellspacing="0" style="background:#f0f2f5;padding:24px 0">
<tr><td align="center">
<table width="700" cellpadding="0" cellspacing="0" style="background:#fff;border-radius:8px;overflow:hidden;box-shadow:0 2px 8px rgba(0,0,0,.12)">

  <!-- HEADER -->
  <tr><td style="background:{C_BLUE};padding:28px 32px">
    <div style="font-size:11px;color:#A8C4E0;letter-spacing:2px;text-transform:uppercase;margin-bottom:6px">Reporte de Asistencia</div>
    <div style="font-size:26px;font-weight:700;color:#fff;margin-bottom:4px">{empresa}</div>
    <div style="font-size:13px;color:#A8C4E0">Período: {periodo} &nbsp;·&nbsp; Generado: {now}</div>
  </td></tr>

  <!-- RESUMEN GLOBAL -->
  <tr><td style="background:{C_ACCENT};padding:10px 32px">
    <span style="color:#fff;font-size:13px">
      📋 <strong>{total_registros}</strong> registros &nbsp;·&nbsp;
      👥 <strong>{total_empleadas}</strong> empleada{'s' if total_empleadas != 1 else ''} &nbsp;·&nbsp;
      📁 Archivo: <em>{archivo}</em>
    </span>
  </td></tr>

  <!-- LEYENDA -->
  <tr><td style="padding:10px 32px 4px;background:#fafafa;border-bottom:1px solid #eee">
    <span style="font-size:11px;color:{C_DKGRAY}">
      Leyenda: &nbsp;
      <span style="background:{C_GREEN};padding:2px 7px;border-radius:4px">Jornada completa</span> &nbsp;
      <span style="background:{C_YELLOW};padding:2px 7px;border-radius:4px">Anomalía (tarde/temp)</span> &nbsp;
      <span style="background:{C_RED};padding:2px 7px;border-radius:4px">Ausencia / falta</span> &nbsp;
      Jornada estándar: <strong>{fmt_hm(JORNADA_MIN)}</strong>
    </span>
  </td></tr>

  <!-- CONTENIDO POR EMPLEADA -->
  <tr><td style="padding:24px 32px">
    {secciones}
  </td></tr>

  <!-- FOOTER -->
  <tr><td style="background:{C_BLUE};padding:16px 32px;text-align:center">
    <div style="color:#A8C4E0;font-size:11px">
      Sistema de Certificación de Asistencia &nbsp;·&nbsp; {empresa} &nbsp;·&nbsp; {now}
    </div>
  </td></tr>

</table>
</td></tr>
</table>
</body>
</html>"""
