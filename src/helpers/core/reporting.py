"""
Generacion automatica de evidencia por prueba y por corrida.

Cada prueba produce (pase o falle) un .md, un .html y un .png dentro de
`reportes/<archivo>/<corrida>/`, donde <archivo> es el nombre del archivo de
pruebas sin el prefijo `test_` (test_accounting_dashboard.py ->
`accounting_dashboard`) y <corrida> es la fecha y hora de la ejecucion. Al
terminar la sesion se genera:
- `reportes/<archivo>/<corrida>/index.html`: resumen de ese archivo en la
  corrida y cambios contra su corrida anterior (regresiones y correcciones).
- `reportes/<archivo>/<corrida>/resumen.json`: datos para los historiales.
- `reportes/<archivo>/index.html`: historial de corridas de ese archivo.
- `reportes/index.html`: lista de todos los archivos con su ultimo resultado.

Diseno:
- El contenido de un reporte se describe UNA sola vez como una lista de
  secciones (`_secciones`). El .md y el .html son dos renderizados de esa misma
  lista, asi no hay que mantener dos copias del contenido.
- Cada prueba guarda un JSON con su resumen en `reportes/_tmp_<corrida>/`. El indice se
  arma leyendo esos JSON al final de la sesion, de modo que funciona aunque las
  pruebas corran en procesos distintos (pytest-xdist).

`conftest.py` solo conecta los hooks de pytest con las funciones de este modulo.
"""
from __future__ import annotations

import base64
import datetime as _dt
import html as _html
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, urlparse

from slugify import slugify

# Raiz del proyecto QA (carpeta que contiene pytest.ini).
PROJECT_ROOT = Path(__file__).resolve().parents[3]
REPORTES_DIR = PROJECT_ROOT / "reportes"

# Cuantas corridas se conservan POR ARCHIVO de pruebas. Configurable con la
# variable de entorno QA_REPORTES_MAX_CORRIDAS (0 o negativo = no borrar nada).
_MAX_CORRIDAS_DEFAULT = 20
_RUN_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{6}$")

# Maximo de peticiones con error que se guardan por prueba (el contador sigue
# contando todas).
_MAX_PETICIONES_LISTADAS = 50

# Mensajes de consola que genera el propio navegador y no indican un problema
# de la aplicacion.
_RUIDO_NAVEGADOR = (
    "requestStorageAccess",
    "Blocked script execution in 'about:blank'",
)

# Estado de una prueba -> (texto, clase CSS, emoji para el .md)
_ESTADOS = {
    "passed": ("PASÓ", "ok", "✅"),
    "failed": ("FALLÓ", "fail", "❌"),
    "error": ("ERROR EN PREPARACIÓN", "fail", "❌"),
    "skipped": ("OMITIDA", "skip", "⏭️"),
}

# Estado de la corrida actual. Se llena en `init_run`.
RUN = SimpleNamespace(stamp="", tmp_dir=None, pw_dir=None, res_dir=None, commit="N/D")


# ===========================================================================
# CORRIDA
# ===========================================================================


def init_run(stamp: str | None = None) -> str:
    """Define el identificador de la corrida actual y devuelve su valor.

    Todos los archivos de pruebas de una misma ejecucion comparten el mismo
    `stamp`, asi se pueden relacionar sus carpetas. Con pytest-xdist el proceso
    principal lo genera y se lo pasa a los workers.
    """
    RUN.stamp = stamp or _dt.datetime.now().strftime("%Y-%m-%d_%H%M%S")
    # Carpeta temporal de la corrida (se borra al terminar la sesion):
    #   playwright/  lo que deja pytest-playwright (trace/video/png), en ruta
    #                ABSOLUTA para no depender del CWD. El trace.zip de las
    #                pruebas fallidas se mueve de aqui junto al .md.
    #   resultados/  un JSON por prueba, con el que se arman los indices.
    RUN.tmp_dir = REPORTES_DIR / f"_tmp_{RUN.stamp}"
    RUN.pw_dir = RUN.tmp_dir / "playwright"
    RUN.res_dir = RUN.tmp_dir / "resultados"
    RUN.commit = _git_commit()
    return RUN.stamp


def grupo_de(item) -> str:
    """Nombre de la carpeta de un test: el archivo sin el prefijo `test_`."""
    ruta = getattr(item, "path", None) or item.fspath
    # IDs de la matriz de pruebas declarados con @pytest.mark.caso("TC-001", ...)
    casos = [str(a) for m in item.iter_markers("caso") for a in m.args]
    nombre = Path(str(ruta)).stem
    return nombre[len("test_"):] if nombre.startswith("test_") and len(nombre) > 5 else nombre


def dir_corrida(grupo: str) -> Path:
    """Carpeta de evidencia de un archivo de pruebas en la corrida actual."""
    return REPORTES_DIR / grupo / RUN.stamp


_MESES = (
    "enero", "febrero", "marzo", "abril", "mayo", "junio",
    "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre",
)


def fecha_legible(valor) -> str:
    """Formatea una fecha para mostrarla: '12 de diciembre de 2026, 9:57:14 p. m.'

    Acepta un datetime o un texto en alguno de los formatos que guarda el
    proyecto ('2026-12-12 21:57:14' o '2026-12-12_215714', el nombre de la
    carpeta de la corrida). Si no puede interpretarlo, devuelve el texto tal cual.
    No depende del idioma configurado en el sistema.
    """
    if isinstance(valor, str):
        for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d_%H%M%S"):
            try:
                valor = _dt.datetime.strptime(valor, formato)
                break
            except ValueError:
                continue
        else:
            return valor
    hora12 = valor.hour % 12 or 12
    sufijo = "a. m." if valor.hour < 12 else "p. m."
    return (
        f"{valor.day} de {_MESES[valor.month - 1]} de {valor.year}, "
        f"{hora12}:{valor.minute:02d}:{valor.second:02d} {sufijo}"
    )

def _git_commit() -> str:
    """Commit actual del proyecto (y si hay cambios sin commit), o 'N/D'."""
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=5,
        )
        if sha.returncode != 0:
            return "N/D"
        sucio = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=5,
        ).stdout.strip()
        return sha.stdout.strip() + (" (con cambios sin commit)" if sucio else "")
    except Exception:
        return "N/D"


# ===========================================================================
# GRABADOR DE EVIDENCIA (lo que ocurre mientras corre una prueba)
# ===========================================================================


class Recorder:
    """Acumula los datos de una prueba para construir su documento de evidencia.

    Se expone a los tests mediante la fixture `reporte` (opcional):
        def test_x(page, reporte):
            reporte.insumo("Archivo subido", "excel_sin_hoja.xlsx")
            reporte.dato("Pais", "Mexico")
            reporte.paso("Consultar el mes 2026-09")

    Las navegaciones, descargas, errores de consola y peticiones fallidas se
    capturan AUTOMATICAMENTE desde los eventos de Playwright.
    """

    def __init__(self) -> None:
        self.insumos: list[tuple[str, str]] = []
        self.datos: list[tuple[str, str]] = []
        self.pasos: list[str] = []
        self.descargas: list[str] = []
        # {"texto", "url", "tipo"}; tipo: propio | tercero | ruido del navegador
        self.consola: list[dict] = []
        # {"metodo", "url", "estado", "origen"}
        self.peticiones_fallidas: list[dict] = []
        self.request_count: int = 0
        self.response_errors: int = 0
        self.main_status: str = "N/D"
        self.final_url: str = "N/D"

    def insumo(self, nombre: str, valor: str) -> None:
        """Registra un insumo usado por la prueba (ej. un archivo subido)."""
        self.insumos.append((nombre, str(valor)))

    def dato(self, nombre: str, valor: str) -> None:
        """Registra un dato extra de contexto (ej. pais, mes, matricula)."""
        self.datos.append((nombre, str(valor)))

    def paso(self, descripcion: str) -> None:
        """Agrega un paso en lenguaje natural (ej. "Consultar el mes 2026-09")."""
        self.pasos.append(str(descripcion))


def _clasificar_consola(texto: str, url: str, host_base: str) -> str:
    """Clasifica un mensaje de consola: propio, tercero o ruido del navegador."""
    if any(patron in texto for patron in _RUIDO_NAVEGADOR):
        return "ruido del navegador"
    host = urlparse(url).netloc if url else ""
    if host and host_base and host != host_base:
        return "tercero"
    return "propio"


def _origen(url: str, host_base: str) -> str:
    host = urlparse(url).netloc
    return "tercero" if host and host_base and host != host_base else "propio"


def instrument_page(page, rec: Recorder, base_url: str = "") -> None:
    """Conecta listeners de Playwright para capturar pasos y metricas solos."""
    host_base = urlparse(str(base_url)).netloc

    def _on_framenavigated(frame):
        # Solo el frame principal (la navegacion de la pagina, no iframes).
        if frame == page.main_frame:
            rec.pasos.append(f"Navegación a {frame.url}")

    def _on_request(_request):
        rec.request_count += 1

    def _on_response(response):
        try:
            status = response.status
            request = response.request
            if status >= 400:
                rec.response_errors += 1
                if len(rec.peticiones_fallidas) < _MAX_PETICIONES_LISTADAS:
                    rec.peticiones_fallidas.append({
                        "metodo": request.method,
                        "url": response.url,
                        "estado": str(status),
                        "origen": _origen(response.url, host_base),
                    })
            # Estado HTTP "principal": el ultimo documento del frame principal
            # que no sea una redireccion (3xx). Asi, tras un login con
            # redireccion, se informa el de la pantalla final.
            if (
                request.is_navigation_request()
                and request.frame == page.main_frame
                and not 300 <= status < 400
            ):
                rec.main_status = str(status)
        except Exception:
            return

    def _on_request_failed(request):
        # Peticiones que no llegaron a tener respuesta (red, abortadas, etc.).
        try:
            if len(rec.peticiones_fallidas) < _MAX_PETICIONES_LISTADAS:
                rec.peticiones_fallidas.append({
                    "metodo": request.method,
                    "url": request.url,
                    "estado": request.failure or "sin respuesta",
                    "origen": _origen(request.url, host_base),
                })
        except Exception:
            return

    def _on_console(msg):
        if msg.type != "error":
            return
        try:
            url = (msg.location or {}).get("url", "") or ""
        except Exception:
            url = ""
        rec.consola.append({
            "texto": msg.text,
            "url": url,
            "tipo": _clasificar_consola(msg.text, url, host_base),
        })

    def _on_page_error(exc):
        # Excepcion JS no capturada: siempre se considera un problema real.
        rec.consola.append({
            "texto": f"Excepción no capturada: {exc}",
            "url": page.url,
            "tipo": "propio",
        })

    def _on_download(download):
        name = download.suggested_filename
        rec.descargas.append(name)
        rec.pasos.append(f"Descarga de archivo: {name}")

    page.on("framenavigated", _on_framenavigated)
    page.on("request", _on_request)
    page.on("response", _on_response)
    page.on("requestfailed", _on_request_failed)
    page.on("console", _on_console)
    page.on("pageerror", _on_page_error)
    page.on("download", _on_download)


# ===========================================================================
# CAPTURA Y ESCRITURA DEL REPORTE DE UNA PRUEBA
# ===========================================================================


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
    secciones = _secciones(datos, rec)

    (carpeta / f"{item.name}.md").write_text(_render_md(datos, secciones), encoding="utf-8")
    (carpeta / f"{item.name}.html").write_text(_render_html(datos, secciones), encoding="utf-8")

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


# ===========================================================================
# CONTENIDO DEL REPORTE (un solo modelo, dos renderizados)
# ===========================================================================


def _secciones(d: dict, rec: Recorder) -> list[dict]:
    """Describe el contenido del reporte de una prueba como lista de secciones.

    Tipos de seccion: kv, texto, lista, ordenada, tabla, codigo, imagen.
    """
    texto_estado, _, emoji = _ESTADOS[d["estado"]]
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
        if len(rec.peticiones_fallidas) >= _MAX_PETICIONES_LISTADAS:
            titulo += f" (primeras {_MAX_PETICIONES_LISTADAS})"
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


# ===========================================================================
# RENDER: MARKDOWN
# ===========================================================================


def _md(valor) -> str:
    """Escapa un valor para una celda de tabla Markdown."""
    return str(valor).replace("|", "\\|").replace("\r", "").replace("\n", " ")


def _href(nombre: str) -> str:
    return quote(str(nombre))


def _render_md(d: dict, secciones: list[dict]) -> str:
    out = [f"# Caso de prueba: {d['nombre']}", ""]
    for s in secciones:
        out.append(f"## {s['titulo']}")
        t = s["tipo"]
        if t == "kv":
            out += ["| Campo | Valor |", "|-------|-------|"]
            out += [f"| {_md(k)} | {_md(v)} |" for k, v in s["filas"]]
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
            out += ["| " + " | ".join(_md(c) for c in fila) + " |" for fila in s["filas"]]
        elif t == "codigo":
            out += ["```", s["texto"], "```"]
        elif t == "imagen":
            out.append(f"![{s['alt']}]({_href(s['src'])})")
        out.append("")
    return "\n".join(out)


# ===========================================================================
# RENDER: HTML
# ===========================================================================

_CSS = (Path(__file__).with_name("reporting.css")).read_text(encoding="utf-8")


def _esc(valor) -> str:
    """Escapa texto para insertarlo de forma segura en el HTML generado."""
    return _html.escape(str(valor), quote=True)


def _cargar_logo() -> str:
    """HTML del logo de UTEL incrustado (SVG en base64), o una version en texto si falta.

    El archivo vive en helpers/core/assets/logo_utel.svg (copia del logo que usa
    siu). Se incrusta dentro de cada HTML para que el reporte siga siendo un
    solo archivo que se puede enviar o abrir desde cualquier carpeta.
    """
    ruta = Path(__file__).with_name("assets") / "logo_utel.svg"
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

def _html_page(title: str, body: str) -> str:
    """Envuelve un cuerpo HTML en un documento completo con el CSS compartido."""
    # El logo se agrega aqui para que todas las paginas lo lleven en el encabezado.
    body = body.replace(_INICIO_ENCABEZADO, _INICIO_ENCABEZADO + _LOGO_HTML, 1)
    return (
        "<!DOCTYPE html>\n"
        '<html lang="es">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{_esc(title)}</title>\n"
        f"<style>{_CSS}</style>\n"
        "</head>\n<body>\n"
        f"{body}\n{_PIE}\n"
        "</body>\n</html>\n"
    )


def _nombre_html(nombre: str) -> str:
    """Nombre de prueba escapado, con puntos de corte en '_' y '[' para que, si es
    largo, se parta entre palabras y no a la mitad de una."""
    return _esc(nombre).replace("_", "_<wbr>").replace("[", "<wbr>[")

def _html_seccion(s: dict) -> str:
    t = s["tipo"]
    h = [f'<div class="panel"><h2>{_esc(s["titulo"])}</h2>']
    if t == "kv":
        h.append('<table class="kv"><tbody>')
        h += [f"<tr><td>{_esc(k)}</td><td>{_esc(v)}</td></tr>" for k, v in s["filas"]]
        h.append("</tbody></table>")
    elif t == "texto":
        h.append(f"<p>{_esc(s['texto']).replace(chr(10), '<br>')}</p>")
    elif t in ("lista", "ordenada"):
        if s["items"]:
            tag = "ul" if t == "lista" else "ol"
            h.append(f"<{tag}>" + "".join(f"<li>{_esc(i)}</li>" for i in s["items"]) + f"</{tag}>")
        else:
            h.append(f'<p class="empty">{_esc(s.get("vacio", "Sin datos."))}</p>')
    elif t == "tabla":
        clases = s.get("clases") or [None] * len(s["columnas"])
        h.append("<table><thead><tr>" + "".join(f"<th>{_esc(c)}</th>" for c in s["columnas"]) + "</tr></thead><tbody>")
        for fila in s["filas"]:
            celdas = []
            for valor, clase in zip(fila, clases):
                if clase == "tag":
                    css = str(valor).split()[0]
                    celdas.append(f'<td><span class="tag {_esc(css)}">{_esc(valor)}</span></td>')
                elif clase:
                    celdas.append(f'<td class="{clase}">{_esc(valor)}</td>')
                else:
                    celdas.append(f"<td>{_esc(valor)}</td>")
            h.append("<tr>" + "".join(celdas) + "</tr>")
        h.append("</tbody></table>")
    elif t == "codigo":
        h.append(f"<pre>{_esc(s['texto'])}</pre>")
    elif t == "imagen":
        h.append(f'<img class="shot" src="{_esc(_href(s["src"]))}" alt="{_esc(s["alt"])}">')
    h.append("</div>")
    return "".join(h)


def _render_html(d: dict, secciones: list[dict]) -> str:
    texto, clase, _ = _ESTADOS[d["estado"]]
    b = [
        '<header class="hero"><div class="wrap">',
        '<span class="eyebrow">Reporte de prueba E2E</span>',
        f"<h1>{_esc(d['nombre'])}</h1>",
        f'<div class="meta"><span class="badge {clase}">{texto}</span>'
        f" &nbsp; <b>{_esc(d['fecha'])}</b> · {_esc(d['archivo'])}</div>",
        "</div></header>",
        '<div class="wrap">',
    ]
    b += [_html_seccion(s) for s in secciones]
    b.append('<a class="back" href="index.html">← Volver al índice de la corrida</a>')
    b.append("</div>")
    return _html_page(f"Reporte · {d['nombre']}", "\n".join(b))


# ===========================================================================
# CIERRE DE LA CORRIDA: INDICES, HISTORIALES Y LIMPIEZA
# ===========================================================================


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
        if p.is_dir() and not p.name.startswith("_") and not _RUN_DIR_RE.match(p.name)
    )


def _corridas(grupo: str) -> list[Path]:
    """Carpetas de corridas de un archivo, de la mas antigua a la mas reciente."""
    base = REPORTES_DIR / grupo
    if not base.exists():
        return []
    return sorted(p for p in base.iterdir() if p.is_dir() and _RUN_DIR_RE.match(p.name))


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
    texto, clase, _ = _ESTADOS.get(estado, (estado, "skip", ""))
    return f'<span class="badge {clase}">{texto}</span>'


def _escribir_index_corrida(resumen: dict) -> None:
    """Genera `reportes/<archivo>/<corrida>/index.html` con el resumen de la corrida."""
    grupo = resumen["grupo"]
    total, pasaron, fallaron = resumen["total"], resumen["pasaron"], resumen["fallaron"]
    tasa = f"{pasaron / total * 100:.0f}%" if total else "—"

    filas = []
    sep = '<span class="sep">·</span>'
    for r in resumen["pruebas"]:
        enlaces = [f'<a href="{_esc(_href(r["html"]))}">Ver reporte</a>', f'<a href="{_esc(_href(r["md"]))}">MD</a>']
        if r["png"]:
            enlaces.append(f'<a href="{_esc(_href(r["png"]))}">Captura</a>')
        if r["trace"]:
            enlaces.append(f'<a href="{_esc(_href(r["trace"]))}">Trace</a>')
        alertas = []
        if r.get("errores_consola_propios"):
            alertas.append(f'{r["errores_consola_propios"]} error(es) de consola propios')
        if r.get("peticiones_con_error"):
            alertas.append(f'{r["peticiones_con_error"]} petición(es) con error HTTP')
        casos_txt = ", ".join(r.get("casos") or []) or "—"
        filas.append(
            "<tr>"
            f"<td>{_badge(r['estado'])}</td>"
            f'<td class="name">{_nombre_html(r["name"])}</td>'
            f"<td>{_esc(casos_txt)}</td>"
            f"<td>{r['duration']:.2f} s</td>"
            f"<td>{_esc(r['navegador'])}</td>"
            f"<td>{_esc(', '.join(alertas)) or '—'}</td>"
            f'<td class="links">{sep.join(enlaces)}</td>'
            "</tr>"
        )

    # --- Comparacion con la corrida anterior de este mismo archivo ---
    comparacion = ""
    anterior = _corrida_anterior(grupo)
    if anterior:
        cambios = _cambios(resumen, anterior)
        titulo = f"Cambios contra la corrida anterior <span class='h2-fecha'>({_esc(fecha_legible(anterior['corrida']))})</span>"
        if cambios:
            etiquetas = {"regresion": "Regresión", "correccion": "Corregida", "nueva": "Nueva", "cambio": "Cambió"}
            clase_fila = {"regresion": "delta-reg", "correccion": "delta-fix"}
            filas_c = "".join(
                f'<tr class="{clase_fila.get(tipo, "")}"><td class="name">{_nombre_html(n)}</td>'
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
    <span class="eyebrow">Resumen de corrida E2E · {_esc(grupo)}</span>
    <h1>Reporte de pruebas: {_esc(grupo)}</h1>
    <div class="meta">Corrida <b>{_esc(fecha_legible(resumen['corrida']))}</b> · Ambiente <b>{_esc(resumen['ambiente'])}</b> · Commit <b>{_esc(resumen['commit'])}</b> · Generado {_esc(fecha_legible(resumen['generado']))}</div>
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
    <a class="back" href="../index.html">← Historial de {_esc(grupo)}</a>
  </div>"""
    (dir_corrida(grupo) / "index.html").write_text(
        _html_page(f"{grupo} · corrida {fecha_legible(resumen['corrida'])}", body), encoding="utf-8"
    )


def _aplicar_retencion(grupo: str) -> None:
    """Borra las corridas mas antiguas de un archivo si superan el maximo."""
    try:
        maximo = int(os.environ.get("QA_REPORTES_MAX_CORRIDAS", _MAX_CORRIDAS_DEFAULT))
    except ValueError:
        maximo = _MAX_CORRIDAS_DEFAULT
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
            f'<td class="name"><a href="{_esc(_href(carpeta.name))}/index.html">{_esc(fecha_legible(r["corrida"]))}</a></td>'
            f"<td>{_esc(r['ambiente'])}</td>"
            f"<td>{_esc(r['commit'])}</td>"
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
    <h1>{_esc(grupo)}</h1>
    <div class="meta">{len(filas)} corrida(s) · Generado {_esc(fecha_legible(_dt.datetime.now()))}</div>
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
    (REPORTES_DIR / grupo / "index.html").write_text(_html_page(f"Historial · {grupo}", body), encoding="utf-8")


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
            f'<td class="name"><a href="{_esc(_href(carpeta.name))}/index.html">{_esc(carpeta.name)}</a></td>'
            f'<td><a href="{_esc(_href(carpeta.name))}/{_esc(_href(ultimo["corrida"]))}/index.html">{_esc(fecha_legible(ultimo["corrida"]))}</a></td>'
            f"<td>{_esc(ultimo['ambiente'])}</td>"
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
    <div class="meta">{len(filas)} archivo(s) de pruebas · Generado {_esc(fecha_legible(_dt.datetime.now()))}</div>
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
    (REPORTES_DIR / "index.html").write_text(_html_page("Pruebas E2E", body), encoding="utf-8")