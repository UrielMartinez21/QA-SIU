"""
Captura de evidencia y escritura del reporte de una prueba.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import shutil
import time
from pathlib import Path

from slugify import slugify

from .config import PROJECT_ROOT, RUN
from .contenido import secciones
from .corrida import dir_corrida, grupo_de
from .formato import fecha_legible
from .recorder import Recorder
from .render_html import render_html
from .render_md import render_md


def estado_de(report) -> str:
    """Traduce el reporte de pytest a: passed, failed, error o skipped."""
    if report.when == "setup" and report.failed:
        return "error"
    if report.passed:
        return "passed"
    if report.skipped:
        return "skipped"
    return "failed"


def capturar_evidencia(item, rec: Recorder) -> dict:
    """Toma la captura y el tiempo de carga mientras la pagina sigue abierta."""
    page = item.funcargs.get("page") if hasattr(item, "funcargs") else None
    carpeta = dir_corrida(grupo_de(item))
    carpeta.mkdir(parents=True, exist_ok=True)
    captura = {"screenshot": None, "tiempo_carga": "N/D"}
    if page is None:
        return captura

    nombre = f"{item.name}.png"
    try:
        if page.is_closed():
            raise RuntimeError("la página ya estaba cerrada")
        page.screenshot(path=str(carpeta / nombre), full_page=True)
        captura["screenshot"] = nombre
    except Exception as exc:
        rec.pasos.append(f"(No se pudo tomar captura: {exc})")
    try:
        rec.final_url = page.url
    except Exception:
        pass
    try:
        # Tiempo de carga de la pagina via Navigation Timing API.
        nav_ms = page.evaluate(
            "() => { const n = performance.getEntriesByType('navigation')[0];"
            " return n ? Math.round(n.duration) : null; }"
        )
        if nav_ms is not None:
            captura["tiempo_carga"] = f"{nav_ms / 1000:.2f} s"
    except Exception:
        pass
    return captura


def _mover_trace(item, carpeta: Path) -> str | None:
    """Mueve el trace.zip del plugin a la carpeta de evidencia de la prueba.

    Devuelve el nombre del trace dentro de esa carpeta, o None.
    """
    origen = RUN.pw_dir / slugify(item.nodeid) / "trace.zip"
    if not origen.exists():
        return None
    nombre = f"{item.name}_trace.zip"
    destino = carpeta / nombre
    try:
        shutil.move(str(origen), str(destino))
    except Exception:
        # Si no se puede mover (p. ej. en uso), al menos intentar copiar.
        try:
            shutil.copy2(str(origen), str(destino))
        except Exception:
            return None
    return nombre


def _navegador(item) -> str:
    try:
        browser = item.funcargs.get("page").context.browser
        return f"{browser.browser_type.name} {browser.version}"
    except Exception:
        return "N/D"


def _mensaje_corto(report) -> str:
    """Primera linea del mensaje de error (el detalle completo va aparte)."""
    crash = getattr(report.longrepr, "reprcrash", None)
    mensaje = (getattr(crash, "message", None) or str(report.longrepr)).strip()
    primera = mensaje.splitlines()[0] if mensaje else ""
    return primera if len(primera) <= 400 else primera[:400] + "…"


def escribir_reporte(item, report, rec: Recorder, captura: dict) -> None:
    """Escribe el .md, el .html y el JSON de resumen de una prueba."""
    estado = estado_de(report)
    grupo = grupo_de(item)
    carpeta = dir_corrida(grupo)
    carpeta.mkdir(parents=True, exist_ok=True)
    trace_rel = _mover_trace(item, carpeta) if estado in ("failed", "error") else None

    doc = (item.function.__doc__ or "").strip() if hasattr(item, "function") else ""
    que_se_probo = doc if doc else "(sin descripción)"
    ruta = getattr(item, "path", None) or item.fspath
    # IDs de la matriz de pruebas declarados con @pytest.mark.caso("TC-001", ...)
    casos = [str(a) for m in item.iter_markers("caso") for a in m.args]

    datos = {
        "nombre": item.name,
        "grupo": grupo,
        "estado": estado,
        "fecha": fecha_legible(_dt.datetime.now()),
        "ambiente": str(item.funcargs.get("base_url", "N/D")),
        "navegador": _navegador(item),
        "commit": RUN.commit,
        "archivo": os.path.relpath(str(ruta), str(PROJECT_ROOT)),
        "casos": casos,
        "que_se_probo": que_se_probo,
        "duracion": report.duration,
        "tiempo_carga": captura["tiempo_carga"],
        "screenshot": captura["screenshot"],
        "trace": trace_rel,
        "error_corto": _mensaje_corto(report) if estado in ("failed", "error") else "",
        "error_detalle": str(report.longrepr) if estado in ("failed", "error") else "",
    }
    secciones = secciones(datos, rec)

    (carpeta / f"{item.name}.md").write_text(render_md(datos, secciones), encoding="utf-8")
    (carpeta / f"{item.name}.html").write_text(render_html(datos, secciones), encoding="utf-8")

    propios = sum(1 for c in rec.consola if c["tipo"] == "propio")
    resumen = {
        "name": item.name,
        "grupo": grupo,
        "casos": casos,
        "estado": estado,
        "duration": report.duration,
        "ambiente": datos["ambiente"],
        "navegador": datos["navegador"],
        "html": f"{item.name}.html",
        "md": f"{item.name}.md",
        "png": captura["screenshot"],
        "trace": trace_rel,
        "errores_consola_propios": propios,
        "peticiones_con_error": rec.response_errors,
        "orden": time.time(),
    }
    RUN.res_dir.mkdir(parents=True, exist_ok=True)
    (RUN.res_dir / f"{slugify(item.nodeid)}.json").write_text(
        json.dumps(resumen, ensure_ascii=False), encoding="utf-8"
    )
