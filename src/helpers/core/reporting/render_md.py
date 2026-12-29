"""
Renderizado de un reporte de prueba a Markdown.
"""
from __future__ import annotations

from .formato import href


def md_celda(valor) -> str:
    """Escapa un valor para una celda de tabla Markdown."""
    return str(valor).replace("|", "\\|").replace("\r", "").replace("\n", " ")


def render_md(d: dict, secciones: list[dict]) -> str:
    out = [f"# Caso de prueba: {d['nombre']}", ""]
    for s in secciones:
        out.append(f"## {s['titulo']}")
        t = s["tipo"]
        if t == "kv":
            out += ["| Campo | Valor |", "|-------|-------|"]
            out += [f"| {md_celda(k)} | {md_celda(v)} |" for k, v in s["filas"]]
        elif t == "texto":
            out.append(s["texto"])
        elif t == "lista":
            out += [f"- {i}" for i in s["items"]]
        elif t == "ordenada":
            if s["items"]:
                out += [f"{n}. {i}" for n, i in enumerate(s["items"], start=1)]
            else:
                out.append(f"({s.get('vacio', 'sin datos')})")
        elif t == "tabla":
            out.append("| " + " | ".join(s["columnas"]) + " |")
            out.append("|" + "|".join("---" for _ in s["columnas"]) + "|")
            out += ["| " + " | ".join(md_celda(c) for c in fila) + " |" for fila in s["filas"]]
        elif t == "codigo":
            out += ["```", s["texto"], "```"]
        elif t == "imagen":
            out.append(f"![{s['alt']}]({href(s['src'])})")
        out.append("")
    return "\n".join(out)
