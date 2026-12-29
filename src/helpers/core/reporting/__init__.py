"""
Generacion automatica de evidencia por prueba y por corrida.

Cada prueba produce (pase o falle) un .md, un .html y un .png dentro de
`reportes/<archivo>/<corrida>/`, donde <archivo> es el nombre del archivo de
pruebas sin el prefijo `test_` (test_pago_unico.py -> `pago_unico`) y <corrida>
es la fecha y hora de la ejecucion. Al terminar la sesion se genera:
- `reportes/<archivo>/<corrida>/index.html`: resumen de ese archivo en la
  corrida y cambios contra su corrida anterior (regresiones y correcciones).
- `reportes/<archivo>/<corrida>/resumen.json`: datos para los historiales.
- `reportes/<archivo>/index.html`: historial de corridas de ese archivo.
- `reportes/index.html`: lista de todos los archivos con su ultimo resultado.

Diseno:
- El contenido de un reporte se describe UNA sola vez como una lista de
  secciones (`contenido.secciones`). El .md y el .html son dos renderizados de
  esa misma lista, asi no hay que mantener dos copias del contenido.
- Cada prueba guarda un JSON con su resumen en `reportes/_tmp_<corrida>/`. El
  indice se arma leyendo esos JSON al final de la sesion, de modo que funciona
  aunque las pruebas corran en procesos distintos (pytest-xdist).

Modulos:
- `config`       rutas, constantes y el estado compartido `RUN`.
- `formato`      fechas legibles y enlaces.
- `corrida`      identificador de la corrida, carpetas y commit.
- `recorder`     `Recorder` e `instrument_page` (listeners de Playwright).
- `contenido`    secciones del reporte de una prueba.
- `render_md`    renderizado a Markdown.
- `render_html`  renderizado a HTML (documento, estilos y logo).
- `prueba`       captura de evidencia y escritura del reporte de una prueba.
- `indices`      cierre de la corrida: indices, historiales y retencion.

`conftest.py` solo conecta los hooks de pytest con las funciones exportadas
aqui: `from helpers.core import reporting`.
"""
from .config import PROJECT_ROOT, REPORTES_DIR, RUN
from .corrida import dir_corrida, grupo_de, init_run
from .formato import fecha_legible
from .indices import finalizar_corrida
from .prueba import capturar_evidencia, escribir_reporte, estado_de
from .recorder import Recorder, instrument_page

__all__ = [
    "PROJECT_ROOT",
    "REPORTES_DIR",
    "RUN",
    "Recorder",
    "capturar_evidencia",
    "dir_corrida",
    "escribir_reporte",
    "estado_de",
    "fecha_legible",
    "finalizar_corrida",
    "grupo_de",
    "init_run",
    "instrument_page",
]
