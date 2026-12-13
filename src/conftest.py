"""
Configuracion compartida de pytest para las pruebas E2E.

Aqui viven las fixtures que usan todos los tests:
- Carga de variables de entorno desde .env
- Credenciales por perfil: estudiante por campus (student_credentials) y operador (operator_credentials)
- URL base del ambiente (local o migr)
- (Opcional) reutilizacion de sesion con storage_state para no loguear cada vez

Ademas conecta los hooks de pytest con `helpers.core.reporting`, que genera
AUTOMATICAMENTE la evidencia de cada prueba (pase o falle) en `reportes/`.
Toda la logica de los reportes vive en ese modulo.
"""
import os

import pytest
from dotenv import load_dotenv

from helpers.core import reporting

# Carga las variables definidas en .env (si el archivo existe).
load_dotenv()


def pytest_configure(config):
    """Define la carpeta de la corrida y fija la salida de pytest-playwright.

    Asi el trace/video siempre quedan dentro de `reportes/<corrida>/` y no en un
    `test-results/` relativo al directorio desde donde se ejecute pytest.
    Con pytest-xdist, los workers reutilizan el identificador de corrida del
    proceso principal para escribir todos en la misma carpeta.
    """
    worker_input = getattr(config, "workerinput", None)
    reporting.init_run(worker_input["qa_run_stamp"] if worker_input else None)
    config.option.output = str(reporting.RUN.pw_dir)


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node):
    """(pytest-xdist) Pasa el identificador de corrida a cada worker."""
    node.workerinput["qa_run_stamp"] = reporting.RUN.stamp


def pytest_sessionfinish(session, exitstatus):
    """Cierra la corrida: indices, limpieza de temporales y retencion."""
    if hasattr(session.config, "workerinput"):
        return  # solo el proceso principal cierra la corrida
    reporting.finalizar_corrida()


@pytest.fixture(scope="session")
def base_url(request) -> str:
    """URL base del ambiente donde corren las pruebas.

    Prioridad (de mayor a menor):
      1. Flag de linea de comandos --base-url (lo registra pytest-playwright).
      2. Variable de entorno E2E_BASE_URL (archivo .env).
      3. Valor por defecto local (http://localhost:8000).

    Asi el flag de consola SIEMPRE gana sobre el .env, que es lo que documenta
    el README. Ejemplo:
        python -m pytest --base-url https://siu-migr.scalahed.com:8023
    """
    # pytest-playwright registra la opcion --base-url; si no se paso, es None.
    cli_base_url = request.config.getoption("--base-url", default=None)
    if cli_base_url:
        return cli_base_url
    return os.environ.get("E2E_BASE_URL", "http://localhost:8000")


@pytest.fixture(scope="session")
def credentials_for():
    """Fabrica de credenciales por perfil (MX, LATAM, GLOBAL, ASESOR, ...).

    Lee `E2E_USER_<PERFIL>` y `E2E_PASSWORD_<PERFIL>` de las variables de entorno
    (archivo .env). Uso en un test:
        credenciales = credentials_for("MX")
    Si faltan, el test falla con un mensaje que indica cuales definir.
    """

    def _credenciales(perfil: str) -> dict:
        sufijo = perfil.upper()
        user = os.environ.get(f"E2E_USER_{sufijo}")
        password = os.environ.get(f"E2E_PASSWORD_{sufijo}")
        if not user or not password:
            pytest.fail(
                f"Faltan credenciales del perfil {perfil}. Define E2E_USER_{sufijo} y "
                f"E2E_PASSWORD_{sufijo} en .env. Ver .env.example."
            )
        return {"user": user, "password": password}

    return _credenciales


@pytest.fixture(scope="session")
def student_credentials(credentials_for):
    """Credenciales de un estudiante por campus o grupo.

    Lee `E2E_USER_ESTUDIANTE_<CAMPUS>` y `E2E_PASSWORD_ESTUDIANTE_<CAMPUS>`.
    <CAMPUS> es un codigo de campus de siu (UTL, UDD, ...) o un grupo (MX, LATAM).
        credenciales = student_credentials("MX")
    """
    return lambda campus: credentials_for(f"ESTUDIANTE_{campus}")


@pytest.fixture(scope="session")
def operator_credentials(credentials_for) -> dict:
    """Credenciales del usuario operador (E2E_USER_OPERADOR / E2E_PASSWORD_OPERADOR)."""
    return credentials_for("OPERADOR")


# ---------------------------------------------------------------------------
# OPCIONAL: reutilizar la sesion del login para no autenticarse en cada test.
#
# 1. Graba la sesion una vez:
#      playwright codegen http://localhost:8000/usuarios/login/ --save-storage=auth.json
# 2. Descomenta la fixture de abajo. Playwright abrira cada test ya logueado.
# ---------------------------------------------------------------------------
# @pytest.fixture(scope="session")
# def browser_context_args(browser_context_args):
#     return {**browser_context_args, "storage_state": "auth.json"}


# ===========================================================================
# EVIDENCIA AUTOMATICA POR PRUEBA (la logica esta en helpers/core/reporting.py)
# ===========================================================================


@pytest.fixture
def reporte(request) -> reporting.Recorder:
    """Fixture OPCIONAL: expone el grabador de evidencia a un test.

    Los tests que no la usen igual generan su documento (sin las secciones de
    insumos/datos). Si un test la pide, puede registrar pasos, insumos y datos:
        reporte.paso("Consultar el mes 2026-09")
        reporte.insumo("Archivo subido", "excel.xlsx")
        reporte.dato("Pais", "Mexico")
    """
    return request.node._qa_recorder


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_setup(item):
    """Crea el grabador antes de cada test y lo cuelga del nodo."""
    item._qa_recorder = reporting.Recorder()
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item):
    """Instrumenta la `page` (si el test la usa) justo antes de ejecutarlo."""
    rec = getattr(item, "_qa_recorder", None)
    funcargs = getattr(item, "funcargs", {})
    page = funcargs.get("page")
    if rec is not None and page is not None:
        reporting.instrument_page(page, rec, funcargs.get("base_url", ""))
    yield


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """Genera el documento de evidencia de la prueba.

    - Fase `call` (o `setup` si fallo): toma la captura y las metricas mientras
      la `page` sigue viva. Incluir el fallo en `setup` permite dejar evidencia
      cuando la prueba ni siquiera pudo iniciar (ej. faltan credenciales).
    - Fase `teardown`: ya existe el `trace.zip` (lo escribe el plugin al cerrar
      el contexto), asi que se mueve junto al .md y se escribe el reporte.
    """
    outcome = yield
    report = outcome.get_result()
    rec = getattr(item, "_qa_recorder", None)
    if rec is None:
        return

    if report.when == "call" or (report.when == "setup" and report.failed):
        item._qa_main_report = report
        item._qa_captura = reporting.capturar_evidencia(item, rec)
        return

    if report.when == "teardown":
        main_report = getattr(item, "_qa_main_report", None)
        if main_report is None:
            return  # la prueba ni siquiera llego a ejecutarse (omitida en setup)
        reporting.escribir_reporte(item, main_report, rec, item._qa_captura)
