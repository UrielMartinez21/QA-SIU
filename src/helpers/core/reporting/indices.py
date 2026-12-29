"""
Cierre de la corrida: resumenes, indices, historiales y retencion.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
from pathlib import Path

from .config import ESTADOS, MAX_CORRIDAS_DEFAULT, REPORTES_DIR, RUN, RUN_DIR_RE
from .corrida import dir_corrida
from .formato import fecha_legible, href
from .render_html import esc, html_page, nombre_html


def finalizar_corrida() -> None:
    """Cierra la corrida: escribe indices, aplica retencion y limpia temporales.

    Cada paso es independiente: si uno falla no debe tumbar la corrida.
    """
    if RUN.tmp_dir is None:
        return
    por_grupo: dict[str, list[dict]] = {}
    for r in _leer_resultados():
        por_grupo.setdefault(r["grupo"], []).append(r)

    for grupo, resultados in por_grupo.items():
        try:
            _escribir_index_corrida(_guardar_resumen(grupo, resultados))
        except Exception:
            pass
        try:
            _aplicar_retencion(grupo)
        except Exception:
            pass
        try:
            _escribir_historial_grupo(grupo)
        except Exception:
            pass

    if RUN.tmp_dir.exists():
        shutil.rmtree(RUN.tmp_dir, ignore_errors=True)
    try:
        _escribir_historial_global()
    except Exception:
        pass


def _leer_resultados() -> list[dict]:
    if RUN.res_dir is None or not RUN.res_dir.exists():
        return []
    resultados = []
    for archivo in RUN.res_dir.glob("*.json"):
        try:
            resultados.append(json.loads(archivo.read_text(encoding="utf-8")))
        except Exception:
            continue
    return sorted(resultados, key=lambda r: r.get("orden", 0))


def _guardar_resumen(grupo: str, resultados: list[dict]) -> dict:
    """Escribe `resumen.json` de un archivo de pruebas en la corrida actual."""
    ambiente = next((r["ambiente"] for r in resultados if r["ambiente"] not in ("", "N/D")), "N/D")
    pasaron = sum(1 for r in resultados if r["estado"] == "passed")
    omitidas = sum(1 for r in resultados if r["estado"] == "skipped")
    resumen = {
        "corrida": RUN.stamp,
        "grupo": grupo,
        "ambiente": ambiente,
        "commit": RUN.commit,
        "total": len(resultados),
        "pasaron": pasaron,
        "omitidas": omitidas,
        "fallaron": len(resultados) - pasaron - omitidas,
        "duracion": sum(r["duration"] for r in resultados),
        "generado": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "pruebas": resultados,
    }
    carpeta = dir_corrida(grupo)
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "resumen.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    return resumen


def _grupos() -> list[Path]:
    """Carpetas de archivos de pruebas dentro de `reportes/`, por nombre.

    Se ignoran las temporales (`_tmp_*`) y las carpetas de corridas del formato
    anterior (`reportes/<fecha>/`), que no se tocan.
    """
    if not REPORTES_DIR.exists():
        return []
    return sorted(
        p for p in REPORTES_DIR.iterdir()
        if p.is_dir() and not p.name.startswith("_") and not RUN_DIR_RE.match(p.name)
    )


def _corridas(grupo: str) -> list[Path]:
    """Carpetas de corridas de un archivo, de la mas antigua a la mas reciente."""
    base = REPORTES_DIR / grupo
    if not base.exists():
        return []
    return sorted(p for p in base.iterdir() if p.is_dir() and RUN_DIR_RE.match(p.name))


def _leer_resumen(carpeta: Path) -> dict | None:
    archivo = carpeta / "resumen.json"
    if not archivo.exists():
        return None
    try:
        return json.loads(archivo.read_text(encoding="utf-8"))
    except Exception:
        return None


def _corrida_anterior(grupo: str) -> dict | None:
    """Resumen de la ultima corrida de este archivo previa a la actual."""
    for carpeta in reversed([c for c in _corridas(grupo) if c.name < RUN.stamp]):
        resumen = _leer_resumen(carpeta)
        if resumen:
            return resumen
    return None


def _cambios(actual: dict, anterior: dict) -> list[tuple[str, str, str, str]]:
    """Pruebas cuyo resultado cambio: (nombre, antes, ahora, tipo).

    tipo: regresion (paso -> no paso), correccion (no paso -> paso), nueva o cambio.
    """
    antes = {p["name"]: p["estado"] for p in anterior.get("pruebas", [])}
    filas = []
    for p in actual["pruebas"]:
        previo = antes.get(p["name"])
        if previo is None:
            filas.append((p["name"], "—", p["estado"], "nueva"))
        elif previo != p["estado"]:
            if previo == "passed":
                tipo = "regresion"
            elif p["estado"] == "passed":
                tipo = "correccion"
            else:
                tipo = "cambio"
            filas.append((p["name"], previo, p["estado"], tipo))
    return filas


def _badge(estado: str) -> str:
    texto, clase, _ = ESTADOS.get(estado, (estado, "skip", ""))
    return f'<span class="badge {clase}">{texto}</span>'


def _escribir_index_corrida(resumen: dict) -> None:
    """Genera `reportes/<archivo>/<corrida>/index.html` con el resumen de la corrida."""
    grupo = resumen["grupo"]
    total, pasaron, fallaron = resumen["total"], resumen["pasaron"], resumen["fallaron"]
    tasa = f"{pasaron / total * 100:.0f}%" if total else "—"

    filas = []
    sep = '<span class="sep">·</span>'
    for r in resumen["pruebas"]:
        enlaces = [f'<a href="{esc(href(r["html"]))}">Ver reporte</a>', f'<a href="{esc(href(r["md"]))}">MD</a>']
        if r["png"]:
            enlaces.append(f'<a href="{esc(href(r["png"]))}">Captura</a>')
        if r["trace"]:
            enlaces.append(f'<a href="{esc(href(r["trace"]))}">Trace</a>')
        alertas = []
        if r.get("errores_consola_propios"):
            alertas.append(f'{r["errores_consola_propios"]} error(es) de consola propios')
        if r.get("peticiones_con_error"):
            alertas.append(f'{r["peticiones_con_error"]} petición(es) con error HTTP')
        casos_txt = ", ".join(r.get("casos") or []) or "—"
        filas.append(
            "<tr>"
            f"<td>{_badge(r['estado'])}</td>"
            f'<td class="name">{nombre_html(r["name"])}</td>'
            f"<td>{esc(casos_txt)}</td>"
            f"<td>{r['duration']:.2f} s</td>"
            f"<td>{esc(r['navegador'])}</td>"
            f"<td>{esc(', '.join(alertas)) or '—'}</td>"
            f'<td class="links">{sep.join(enlaces)}</td>'
            "</tr>"
        )

    # --- Comparacion con la corrida anterior de este mismo archivo ---
    comparacion = ""
    anterior = _corrida_anterior(grupo)
    if anterior:
        cambios = _cambios(resumen, anterior)
        titulo = f"Cambios contra la corrida anterior <span class='h2-fecha'>({esc(fecha_legible(anterior['corrida']))})</span>"
        if cambios:
            etiquetas = {"regresion": "Regresión", "correccion": "Corregida", "nueva": "Nueva", "cambio": "Cambió"}
            clase_fila = {"regresion": "delta-reg", "correccion": "delta-fix"}
            filas_c = "".join(
                f'<tr class="{clase_fila.get(tipo, "")}"><td class="name">{nombre_html(n)}</td>'
                f"<td>{_badge(a) if a != '—' else '—'}</td><td>{_badge(h)}</td><td>{etiquetas[tipo]}</td></tr>"
                for n, a, h, tipo in cambios
            )
            cuerpo = (
                "<table><thead><tr><th>Prueba</th><th>Antes</th><th>Ahora</th><th>Tipo</th></tr></thead>"
                f"<tbody>{filas_c}</tbody></table>"
            )
        else:
            cuerpo = '<p class="empty">Ninguna prueba cambió de resultado.</p>'
        comparacion = f'<div class="panel"><h2>{titulo}</h2>{cuerpo}</div>'

    body = f"""<header class="hero"><div class="wrap">
    <span class="eyebrow">Resumen de corrida E2E · {esc(grupo)}</span>
    <h1>Reporte de pruebas: {esc(grupo)}</h1>
    <div class="meta">Corrida <b>{esc(fecha_legible(resumen['corrida']))}</b> · Ambiente <b>{esc(resumen['ambiente'])}</b> · Commit <b>{esc(resumen['commit'])}</b> · Generado {esc(fecha_legible(resumen['generado']))}</div>
  </div></header>
  <div class="wrap">
    <div class="cards">
      <div class="card brand"><div class="n">{total}</div><div class="l">Pruebas</div></div>
      <div class="card ok"><div class="n">{pasaron}</div><div class="l">Pasaron</div></div>
      <div class="card fail"><div class="n">{fallaron}</div><div class="l">Fallaron</div></div>
      <div class="card"><div class="n">{tasa}</div><div class="l">Tasa de éxito</div></div>
      <div class="card"><div class="n">{resumen['duracion']:.1f} s</div><div class="l">Duración</div></div>
    </div>
    {comparacion}
    <div class="panel">
      <h2>Detalle de pruebas</h2>
      <table>
        <thead>
          <tr><th>Resultado</th><th>Prueba</th><th>Caso</th><th>Duración</th><th>Navegador</th><th>Alertas</th><th>Evidencia</th></tr>
        </thead>
        <tbody>
          {"".join(filas)}
        </tbody>
      </table>
    </div>
    <a class="back" href="../index.html">← Historial de {esc(grupo)}</a>
  </div>"""
    (dir_corrida(grupo) / "index.html").write_text(
        html_page(f"{grupo} · corrida {fecha_legible(resumen['corrida'])}", body), encoding="utf-8"
    )


def _aplicar_retencion(grupo: str) -> None:
    """Borra las corridas mas antiguas de un archivo si superan el maximo."""
    try:
        maximo = int(os.environ.get("QA_REPORTES_MAX_CORRIDAS", MAX_CORRIDAS_DEFAULT))
    except ValueError:
        maximo = MAX_CORRIDAS_DEFAULT
    if maximo <= 0:
        return
    corridas = _corridas(grupo)
    for carpeta in corridas[: max(0, len(corridas) - maximo)]:
        if carpeta.name != RUN.stamp:
            shutil.rmtree(carpeta, ignore_errors=True)


def _escribir_historial_grupo(grupo: str) -> None:
    """Genera `reportes/<archivo>/index.html` con las corridas de ese archivo."""
    filas = []
    for carpeta in reversed(_corridas(grupo)):
        r = _leer_resumen(carpeta)
        if not r:
            continue
        clase = "fail" if r["fallaron"] else "ok"
        filas.append(
            "<tr>"
            f'<td class="name"><a href="{esc(href(carpeta.name))}/index.html">{esc(fecha_legible(r["corrida"]))}</a></td>'
            f"<td>{esc(r['ambiente'])}</td>"
            f"<td>{esc(r['commit'])}</td>"
            f"<td>{r['total']}</td>"
            f'<td><span class="badge ok">{r["pasaron"]}</span></td>'
            f'<td><span class="badge {clase}">{r["fallaron"]}</span></td>'
            f"<td>{r['duracion']:.1f} s</td>"
            "</tr>"
        )
    if not filas:
        return
    body = f"""<header class="hero"><div class="wrap">
    <span class="eyebrow">Historial</span>
    <h1>{esc(grupo)}</h1>
    <div class="meta">{len(filas)} corrida(s) · Generado {esc(fecha_legible(_dt.datetime.now()))}</div>
  </div></header>
  <div class="wrap">
    <div class="panel">
      <table>
        <thead><tr><th>Corrida</th><th>Ambiente</th><th>Commit</th><th>Pruebas</th><th>Pasaron</th><th>Fallaron</th><th>Duración</th></tr></thead>
        <tbody>{"".join(filas)}</tbody>
      </table>
    </div>
    <a class="back" href="../index.html">← Todas las pruebas</a>
  </div>"""
    (REPORTES_DIR / grupo / "index.html").write_text(html_page(f"Historial · {grupo}", body), encoding="utf-8")


def _escribir_historial_global() -> None:
    """Genera `reportes/index.html`: una fila por archivo de pruebas, con su ultima corrida."""
    filas = []
    for carpeta in _grupos():
        corridas = _corridas(carpeta.name)
        ultimo = next((r for r in (_leer_resumen(c) for c in reversed(corridas)) if r), None)
        if not ultimo:
            continue
        clase = "fail" if ultimo["fallaron"] else "ok"
        filas.append(
            "<tr>"
            f'<td class="name"><a href="{esc(href(carpeta.name))}/index.html">{esc(carpeta.name)}</a></td>'
            f'<td><a href="{esc(href(carpeta.name))}/{esc(href(ultimo["corrida"]))}/index.html">{esc(fecha_legible(ultimo["corrida"]))}</a></td>'
            f"<td>{esc(ultimo['ambiente'])}</td>"
            f"<td>{ultimo['total']}</td>"
            f'<td><span class="badge ok">{ultimo["pasaron"]}</span></td>'
            f'<td><span class="badge {clase}">{ultimo["fallaron"]}</span></td>'
            f"<td>{len(corridas)}</td>"
            "</tr>"
        )
    if not filas:
        return
    body = f"""<header class="hero"><div class="wrap">
    <span class="eyebrow">Resumen</span>
    <h1>Pruebas E2E</h1>
    <div class="meta">{len(filas)} archivo(s) de pruebas · Generado {esc(fecha_legible(_dt.datetime.now()))}</div>
  </div></header>
  <div class="wrap">
    <div class="panel">
      <h2>Última corrida de cada archivo</h2>
      <table>
        <thead><tr><th>Archivo</th><th>Última corrida</th><th>Ambiente</th><th>Pruebas</th><th>Pasaron</th><th>Fallaron</th><th>Corridas guardadas</th></tr></thead>
        <tbody>{"".join(filas)}</tbody>
      </table>
    </div>
  </div>"""
    REPORTES_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTES_DIR / "index.html").write_text(html_page("Pruebas E2E", body), encoding="utf-8")
