"""
Renderizado HTML: documento completo, secciones y reporte de una prueba.
"""
from __future__ import annotations

import base64
import html as _html
from pathlib import Path

from .config import ESTADOS
from .formato import href

# El CSS y los assets viven junto al paquete (helpers/core/).
_CORE_DIR = Path(__file__).resolve().parents[1]
_CSS = (_CORE_DIR / "reporting.css").read_text(encoding="utf-8")


def esc(valor) -> str:
    """Escapa texto para insertarlo de forma segura en el HTML generado."""
    return _html.escape(str(valor), quote=True)


def _cargar_logo() -> str:
    """HTML del logo de UTEL incrustado (SVG en base64), o una version en texto si falta.

    El archivo vive en helpers/core/assets/logo_utel.svg (copia del logo que usa
    siu). Se incrusta dentro de cada HTML para que el reporte siga siendo un
    solo archivo que se puede enviar o abrir desde cualquier carpeta.
    """
    ruta = _CORE_DIR / "assets" / "logo_utel.svg"
    try:
        datos = base64.b64encode(ruta.read_bytes()).decode("ascii")
        return (
            '<div class="brand"><img class="logo" alt="UTEL Universidad" '
            f'src="data:image/svg+xml;base64,{datos}"></div>'
        )
    except OSError:
        return '<div class="brand"><div class="logo-texto">Utel<small>UNIVERSIDAD</small></div></div>'


_LOGO_HTML = _cargar_logo()
_PIE = '<footer class="pie">UTEL Universidad · Pruebas E2E del sistema SIU</footer>'
_INICIO_ENCABEZADO = '<header class="hero"><div class="wrap">'


def html_page(title: str, body: str) -> str:
    """Envuelve un cuerpo HTML en un documento completo con el CSS compartido."""
    # El logo se agrega aqui para que todas las paginas lo lleven en el encabezado.
    body = body.replace(_INICIO_ENCABEZADO, _INICIO_ENCABEZADO + _LOGO_HTML, 1)
    return (
        "<!DOCTYPE html>\n"
        '<html lang="es">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{esc(title)}</title>\n"
        f"<style>{_CSS}</style>\n"
        "</head>\n<body>\n"
        f"{body}\n{_PIE}\n"
        "</body>\n</html>\n"
    )


def nombre_html(nombre: str) -> str:
    """Nombre de prueba escapado, con puntos de corte en '_' y '[' para que, si es
    largo, se parta entre palabras y no a la mitad de una."""
    return esc(nombre).replace("_", "_<wbr>").replace("[", "<wbr>[")


def _html_seccion(s: dict) -> str:
    t = s["tipo"]
    h = [f'<div class="panel"><h2>{esc(s["titulo"])}</h2>']
    if t == "kv":
        h.append('<table class="kv"><tbody>')
        h += [f"<tr><td>{esc(k)}</td><td>{esc(v)}</td></tr>" for k, v in s["filas"]]
        h.append("</tbody></table>")
    elif t == "texto":
        h.append(f"<p>{esc(s['texto']).replace(chr(10), '<br>')}</p>")
    elif t in ("lista", "ordenada"):
        if s["items"]:
            tag = "ul" if t == "lista" else "ol"
            h.append(f"<{tag}>" + "".join(f"<li>{esc(i)}</li>" for i in s["items"]) + f"</{tag}>")
        else:
            h.append(f'<p class="empty">{esc(s.get("vacio", "Sin datos."))}</p>')
    elif t == "tabla":
        clases = s.get("clases") or [None] * len(s["columnas"])
        h.append("<table><thead><tr>" + "".join(f"<th>{esc(c)}</th>" for c in s["columnas"]) + "</tr></thead><tbody>")
        for fila in s["filas"]:
            celdas = []
            for valor, clase in zip(fila, clases):
                if clase == "tag":
                    css = str(valor).split()[0]
                    celdas.append(f'<td><span class="tag {esc(css)}">{esc(valor)}</span></td>')
                elif clase:
                    celdas.append(f'<td class="{clase}">{esc(valor)}</td>')
                else:
                    celdas.append(f"<td>{esc(valor)}</td>")
            h.append("<tr>" + "".join(celdas) + "</tr>")
        h.append("</tbody></table>")
    elif t == "codigo":
        h.append(f"<pre>{esc(s['texto'])}</pre>")
    elif t == "imagen":
        h.append(f'<img class="shot" src="{esc(href(s["src"]))}" alt="{esc(s["alt"])}">')
    h.append("</div>")
    return "".join(h)


def render_html(d: dict, secciones: list[dict]) -> str:
    texto, clase, _ = ESTADOS[d["estado"]]
    b = [
        '<header class="hero"><div class="wrap">',
        '<span class="eyebrow">Reporte de prueba E2E</span>',
        f"<h1>{esc(d['nombre'])}</h1>",
        f'<div class="meta"><span class="badge {clase}">{texto}</span>'
        f" &nbsp; <b>{esc(d['fecha'])}</b> · {esc(d['archivo'])}</div>",
        "</div></header>",
        '<div class="wrap">',
    ]
    b += [_html_seccion(s) for s in secciones]
    b.append('<a class="back" href="index.html">← Volver al índice de la corrida</a>')
    b.append("</div>")
    return html_page(f"Reporte · {d['nombre']}", "\n".join(b))
