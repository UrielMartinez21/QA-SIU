"""
Grabador de evidencia: lo que ocurre mientras corre una prueba.
"""
from __future__ import annotations

from urllib.parse import urlparse

from .config import MAX_PETICIONES_LISTADAS

# Mensajes de consola que genera el propio navegador y no indican un problema
# de la aplicacion.
_RUIDO_NAVEGADOR = (
    "requestStorageAccess",
    "Blocked script execution in 'about:blank'",
)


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
                if len(rec.peticiones_fallidas) < MAX_PETICIONES_LISTADAS:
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
            if len(rec.peticiones_fallidas) < MAX_PETICIONES_LISTADAS:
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
