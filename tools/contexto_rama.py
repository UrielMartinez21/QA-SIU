"""
Resume los cambios WEB de una rama de siu para escribir pruebas E2E.

Lee el repositorio de siu en modo SOLO LECTURA (solo ejecuta `git diff`,
`git show` y `git grep`) y muestra, en Markdown:
- Plantillas (templates) nuevas o modificadas: ids, textos de botones y enlaces,
  titulos, etiquetas, condiciones `{% if %}` y nombres de URL que usan.
- JS nuevo o modificado: ids que manipula y textos de alertas/modales.
- Rutas (urls.py) agregadas y a que archivo pertenece cada nombre de URL.
- Vistas web modificadas (solo la lista; el detalle se lee con `git diff`).

Se ignora todo lo que este bajo `src/api/` (endpoints): este flujo cubre solo
paginas web.

Uso:
    python tools/contexto_rama.py
    python tools/contexto_rama.py --siu "C:/ruta/a/siu" --base origin/develop
    python tools/contexto_rama.py --rama feature/mi-rama > contexto.md

Por defecto busca siu en ../siu (hermano de este proyecto) o en la variable de
entorno SIU_PATH, compara HEAD contra origin/develop y escribe en la consola.

Es una extraccion por patrones (regex), no un analisis completo: sirve para
orientarse y obtener selectores, pero hay que confirmar lo importante en la
plantilla real.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

DEFAULT_BASE = "origin/develop"
# Maximo de elementos que se listan por categoria y archivo, para que el
# resumen siga siendo legible.
MAX_ITEMS = 60


def git(repo: Path, *args: str) -> str:
    """Ejecuta un comando git de solo lectura y devuelve su salida."""
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if res.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} fallo:\n{res.stderr.strip()}")
    return res.stdout


def clasificar(ruta: str) -> str | None:
    """Devuelve la categoria web de un archivo o None si no aplica."""
    if ruta.startswith("src/api/"):
        return None  # endpoints: fuera de alcance
    nombre = ruta.rsplit("/", 1)[-1]
    if ruta.startswith("src/templates/") and ruta.endswith(".html"):
        return "template"
    if "/static" in ruta and ruta.endswith(".js"):
        return "js"
    if nombre == "urls.py":
        return "urls"
    if ruta.endswith(".py") and ("/views" in ruta or nombre.startswith("views")):
        return "vista"
    return None


def texto_cambiado(repo: Path, base: str, rama: str, ruta: str, estado: str) -> str:
    """Archivo completo si es nuevo; solo las lineas agregadas si fue modificado."""
    if estado.startswith("A"):
        return git(repo, "show", f"{rama}:{ruta}")
    diff = git(repo, "diff", f"{base}...{rama}", "--", ruta)
    return "\n".join(l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))


def _limpiar(html: str) -> str:
    """Quita etiquetas HTML y de plantilla Django y normaliza espacios."""
    sin_tags = re.sub(r"<[^>]+>", " ", html)
    sin_tags = re.sub(r"\{%.*?%\}|\{\{.*?\}\}", " ", sin_tags, flags=re.S)
    return re.sub(r"\s+", " ", sin_tags).strip()


def _unicos(items) -> list[str]:
    vistos, salida = set(), []
    for i in items:
        if i and i not in vistos:
            vistos.add(i)
            salida.append(i)
    return salida[:MAX_ITEMS]


def extraer_template(texto: str) -> dict[str, list[str]]:
    flags = re.S | re.I
    return {
        "ids": _unicos(re.findall(r"""\bid=["']([^"'{}]+)["']""", texto)),
        "botones y enlaces": _unicos(
            _limpiar(m.group(2)) for m in re.finditer(r"<(a|button)\b[^>]*>(.*?)</\1>", texto, flags)
        ),
        "titulos": _unicos(_limpiar(m.group(1)) for m in re.finditer(r"<h[1-6]\b[^>]*>(.*?)</h[1-6]>", texto, flags)),
        "etiquetas (label)": _unicos(_limpiar(m.group(1)) for m in re.finditer(r"<label\b[^>]*>(.*?)</label>", texto, flags)),
        "condiciones {% if %}": _unicos(
            " ".join(m.group(1).split()) for m in re.finditer(r"\{%\s*if\s+(.*?)\s*%\}", texto, flags)
        ),
        "nombres de URL": _unicos(re.findall(r"""\{%\s*url\s+['"]([^'"]+)['"]""", texto)),
    }


def extraer_js(texto: str) -> dict[str, list[str]]:
    ids = re.findall(r"""getElementById\(\s*['"]([^'"]+)['"]""", texto)
    ids += re.findall(r"""(?:\$|jQuery)\(\s*['"]#([\w-]+)['"]""", texto)
    ids += re.findall(r"""querySelector\(\s*['"]#([\w-]+)['"]""", texto)
    mensajes = re.findall(r"""\b(?:title|text|html|confirmButtonText)\s*:\s*['"`]([^'"`\n]{3,120})""", texto)
    mensajes = [m for m in mensajes if "<" not in m]  # descarta fragmentos de HTML
    return {"ids que manipula": _unicos(ids), "textos de alertas/modales": _unicos(mensajes)}


def rutas_agregadas(texto: str) -> list[str]:
    return _unicos(
        l.strip() for l in texto.splitlines() if re.match(r"\s*(re_path|path|url)\(", l)
    )


def buscar_url(repo: Path, rama: str, nombre: str) -> list[str]:
    """Donde se define un nombre de URL (git grep sobre `urls.py`)."""
    res = subprocess.run(
        ["git", "-C", str(repo), "grep", "-n", "-E", rf"name\s*=\s*['\"]{re.escape(nombre)}['\"]", rama, "--", "*urls.py"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return [l.split(":", 1)[1] if ":" in l else l for l in res.stdout.splitlines()]


def imprimir(titulo: str, datos: dict[str, list[str]]) -> None:
    for categoria, items in datos.items():
        if not items:
            continue
        print(f"- **{categoria}**")
        for i in items:
            print(f"  - `{i}`" if categoria in ("ids", "ids que manipula", "nombres de URL") else f"  - {i}")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Resumen de cambios web de una rama de siu.")
    ap.add_argument("--siu", default=os.environ.get("SIU_PATH") or str(Path(__file__).resolve().parents[2] / "siu"),
                    help="ruta del repositorio siu (por defecto ../siu o SIU_PATH)")
    ap.add_argument("--base", default=DEFAULT_BASE, help=f"rama base (por defecto {DEFAULT_BASE})")
    ap.add_argument("--rama", default="HEAD", help="rama a analizar (por defecto HEAD)")
    args = ap.parse_args()

    repo = Path(args.siu)
    if not (repo / ".git").exists():
        raise SystemExit(f"No es un repositorio git: {repo}. Usa --siu o SIU_PATH.")

    nombre_rama = git(repo, "rev-parse", "--abbrev-ref", args.rama).strip()
    cambios = []
    for linea in git(repo, "diff", "--name-status", f"{args.base}...{args.rama}").splitlines():
        estado, _, ruta = linea.partition("\t")
        if "\t" in ruta:  # renombrados: tomar el destino
            ruta = ruta.split("\t")[-1]
        categoria = clasificar(ruta)
        if categoria:
            cambios.append((estado, ruta, categoria))

    print(f"# Cambios web de `{nombre_rama}` contra `{args.base}`\n")
    if not cambios:
        print("No hay cambios en plantillas, JS, rutas ni vistas web.")
        return

    nombres_url: list[str] = []

    print("## Plantillas (HTML)\n")
    for estado, ruta, cat in cambios:
        if cat != "template" or estado.startswith("D"):
            continue
        etiqueta = "NUEVA" if estado.startswith("A") else "modificada (solo lineas agregadas)"
        print(f"### `{ruta}` ({etiqueta})")
        datos = extraer_template(texto_cambiado(repo, args.base, args.rama, ruta, estado))
        nombres_url += datos["nombres de URL"]
        imprimir(ruta, datos)
        print()

    print("## JavaScript\n")
    for estado, ruta, cat in cambios:
        if cat != "js" or estado.startswith("D"):
            continue
        etiqueta = "NUEVO" if estado.startswith("A") else "modificado (solo lineas agregadas)"
        print(f"### `{ruta}` ({etiqueta})")
        imprimir(ruta, extraer_js(texto_cambiado(repo, args.base, args.rama, ruta, estado)))
        print()

    print("## Rutas\n")
    hay_rutas = False
    for estado, ruta, cat in cambios:
        if cat != "urls" or estado.startswith("D"):
            continue
        agregadas = rutas_agregadas(texto_cambiado(repo, args.base, args.rama, ruta, "M"))
        if agregadas:
            hay_rutas = True
            print(f"### `{ruta}` (rutas agregadas)")
            for r in agregadas:
                print(f"- `{r}`")
            print()
    if not hay_rutas:
        print("(ninguna ruta web agregada)\n")

    print("## Donde se definen los nombres de URL usados por las plantillas\n")
    nombres = _unicos(nombres_url)
    if not nombres:
        print("(las plantillas cambiadas no usan `{% url %}`)\n")
    for nombre in nombres:
        definiciones = buscar_url(repo, args.rama, nombre)
        print(f"- `{nombre}`: " + (" | ".join(f"`{d.strip()}`" for d in definiciones) if definiciones else "no se encontro en un urls.py (puede ser un endpoint de la API, fuera de alcance)"))
    print("\nNota: la ruta final depende de los `include()` de los urls.py padres.\n")

    print("## Vistas web modificadas (solo lista)\n")
    vistas = [r for _, r, c in cambios if c == "vista"]
    for r in vistas or ["(ninguna)"]:
        print(f"- `{r}`")
    if vistas:
        print(f"\nPara ver el detalle: `git -C \"{repo}\" diff {args.base}...{args.rama} -- <archivo>`")


if __name__ == "__main__":
    main()
