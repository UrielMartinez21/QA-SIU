"""
Contenido del reporte de una prueba: un solo modelo que renderizan el .md y el .html.
"""
from __future__ import annotations

from .config import ESTADOS, MAX_PETICIONES_LISTADAS, RUN
from .recorder import Recorder


def secciones(d: dict, rec: Recorder) -> list[dict]:
    """Describe el contenido del reporte de una prueba como lista de secciones.

    Tipos de seccion: kv, texto, lista, ordenada, tabla, codigo, imagen.
    """
    texto_estado, _, emoji = ESTADOS[d["estado"]]
    s: list[dict] = []

    s.append({"tipo": "kv", "titulo": "Datos de la prueba", "filas": [
        ("Resultado", f"{emoji} {texto_estado}"),
        ("Fecha/hora", d["fecha"]),
        ("Ambiente", d["ambiente"]),
        ("Navegador", d["navegador"]),
        ("Commit", d["commit"]),
        ("Archivo de prueba", d["archivo"]),
        ("URL final", rec.final_url),
    ] + ([("Caso(s) de la matriz", ", ".join(d["casos"]))] if d["casos"] else [])})

    s.append({"tipo": "texto", "titulo": "Qué se probó", "texto": d["que_se_probo"]})

    insumos = [f"{n}: {v}" for n, v in rec.insumos + rec.datos]
    insumos += [f"Archivo descargado: {n}" for n in rec.descargas]
    if insumos:
        s.append({"tipo": "lista", "titulo": "Insumos utilizados", "items": insumos})

    s.append({
        "tipo": "ordenada", "titulo": "Pasos ejecutados", "items": rec.pasos,
        "vacio": "No se registraron pasos.",
    })

    propios = sum(1 for c in rec.consola if c["tipo"] == "propio")
    otros = len(rec.consola) - propios
    s.append({"tipo": "kv", "titulo": "Métricas", "filas": [
        ("Duración total", f"{d['duracion']:.2f} s"),
        ("Tiempo de carga de página", d["tiempo_carga"]),
        ("Código HTTP principal", rec.main_status),
        ("Peticiones de red", f"{rec.request_count} ({rec.response_errors} con error HTTP)"),
        ("Errores de consola JS", f"{len(rec.consola)} ({propios} propios, {otros} de terceros o del navegador)"),
    ]})

    # --- Resultado ---
    if d["estado"] == "passed":
        resultado = "La prueba terminó correctamente."
    elif d["estado"] == "skipped":
        resultado = "La prueba se omitió."
    elif d["estado"] == "error":
        resultado = f"La prueba no pudo iniciar: falló su preparación. {d['error_corto']}"
    else:
        resultado = f"La prueba falló. {d['error_corto']}"
    s.append({"tipo": "texto", "titulo": "Resultado obtenido", "texto": resultado})
    if d["error_detalle"]:
        s.append({"tipo": "codigo", "titulo": "Detalle técnico del error", "texto": d["error_detalle"]})

    # --- Consola: primero los errores propios, que son los que importan ---
    if rec.consola:
        orden = {"propio": 0, "tercero": 1, "ruido del navegador": 2}
        filas = [
            (c["tipo"], c["texto"], c["url"] or "—")
            for c in sorted(rec.consola, key=lambda c: orden.get(c["tipo"], 9))
        ]
        s.append({
            "tipo": "tabla", "titulo": "Errores de consola detectados",
            "columnas": ["Origen", "Mensaje", "Recurso"], "filas": filas,
            "clases": ["tag", None, "url"],
        })

    # --- Peticiones con error ---
    if rec.peticiones_fallidas:
        filas = [
            (p["origen"], p["metodo"], p["estado"], p["url"])
            for p in rec.peticiones_fallidas
        ]
        titulo = "Peticiones con error"
        if len(rec.peticiones_fallidas) >= MAX_PETICIONES_LISTADAS:
            titulo += f" (primeras {MAX_PETICIONES_LISTADAS})"
        s.append({
            "tipo": "tabla", "titulo": titulo,
            "columnas": ["Origen", "Método", "Estado", "URL"], "filas": filas,
            "clases": ["tag", None, None, "url"],
        })

    # --- Evidencia ---
    if d["screenshot"]:
        s.append({"tipo": "imagen", "titulo": "Evidencia", "src": d["screenshot"], "alt": "captura de la prueba"})
    else:
        s.append({"tipo": "texto", "titulo": "Evidencia", "texto": "No se pudo capturar screenshot."})
    if d["trace"]:
        s.append({"tipo": "kv", "titulo": "Trace de Playwright", "filas": [
            ("Archivo", d["trace"]),
            ("Para abrirlo", f"playwright show-trace reportes/{d['grupo']}/{RUN.stamp}/{d['trace']}"),
        ]})
    return s
