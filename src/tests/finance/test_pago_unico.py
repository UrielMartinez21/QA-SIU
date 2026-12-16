"""
Pruebas E2E del acceso a la opcion de pago unico (calculadora) desde el
dashboard del estudiante (usuarios/dashboard -> finanzas/payment-calculator).

Casos de la matriz que cubre este archivo:
- TC-001: acceso con perfil Estudiante MX (mismo flujo que TC-002)
- TC-002: acceso con perfil Estudiante Latam (mismo flujo que TC-001)
- TC-004: acceso con perfil colaborador/asesor: el operador busca al alumno y
  entra en modo alumno (buscador de solicitudes -> dashboard del alumno)

Usa las fixtures definidas en conftest.py:
- student_credentials: estudiante por campus (E2E_USER_ESTUDIANTE_<CAMPUS>)
- operator_credentials: usuario operador (E2E_USER_OPERADOR / E2E_PASSWORD_OPERADOR)
- base_url: ambiente (local, seed o migr)
- reporte: pasos, insumos y datos para la evidencia
"""
import re

import pytest
from playwright.sync_api import Page, expect

from helpers.core.auth import login

# Dashboard del estudiante, donde vive la "Seccion Financiera".
DASHBOARD = "/usuarios/dashboard/"
# Pantalla de la calculadora de pago unico (urls: finanzas/payment-calculator/).
CALCULADORA = "/finanzas/payment-calculator/"
# Buscador de solicitudes del operador (menu Solicitud > Buscar solicitud;
# urls: inscripcion/buscador/).
BUSCADOR = "/inscripcion/buscador/"
# Alumno que busca el operador en TC-004. Es un dato del ambiente: debe existir
# en seed y su campus debe estar en la lista autorizada (PAIS_PAGO_UNI).
MATRICULA_ALUMNO = "010702066"
# Color primario del tema (--color-primary-default: #FFB937) tal como lo
# devuelve el navegador en `background-color`.
AMARILLO = "rgb(255, 185, 55)"

# (perfil, caso de la matriz). El perfil es el sufijo de las variables
# E2E_USER_ESTUDIANTE_<PERFIL> / E2E_PASSWORD_ESTUDIANTE_<PERFIL> del .env.
PERFILES = [
    pytest.param("MX", marks=pytest.mark.caso("TC-001"), id="mx"),
    pytest.param("LATAM", marks=pytest.mark.caso("TC-002"), id="latam"),
]


@pytest.mark.parametrize("perfil", PERFILES)
def test_acceso_pago_unico_estudiante(
    page: Page, base_url: str, student_credentials, reporte, perfil: str
) -> None:
    """Validar acceso a la opción pago único con perfil Estudiante (MX / Latam).

    Precondiciones (datos del ambiente, no las crea la prueba):
    1. Estudiante matriculado con estatus "MA" y activo en Banner (TVAAREV).
    2. Campus del alumno en la lista autorizada del perfil (parametro
       PAIS_PAGO_UNI) y distinto de UDD (campus 53), donde el dashboard no
       muestra este bloque de botones.
    3. Credenciales en .env: E2E_USER_ESTUDIANTE_<PERFIL> y
       E2E_PASSWORD_ESTUDIANTE_<PERFIL>.

    Resultado esperado: el boton amarillo de pago unico esta visible y
    habilitado, y al hacer clic lleva a la calculadora de pago unico.
    """
    credenciales = student_credentials(perfil)
    reporte.dato("Perfil", f"Estudiante {perfil}")
    reporte.dato("Matrícula", credenciales["user"])

    # Paso 1: iniciar sesion como estudiante (el login deja abierto el dashboard).
    login(page, base_url, DASHBOARD, credenciales, reporte)

    # Paso 2: ubicar la "Sección Financiera".
    reporte.paso("Ubicar la Sección Financiera del dashboard")
    seccion = page.locator(".card").filter(
        has=page.get_by_role("heading", name="Sección Financiera")
    )
    expect(seccion).to_be_visible()

    # Paso 3: desplazarse por debajo de "Recurrencias Certificaciones".
    reporte.paso('Desplazarse por debajo de "Recurrencias Certificaciones"')
    recurrencias = seccion.get_by_role("button", name="Recurrencias Certificaciones")
    # TODO(TC-001, TC-002): el caso dice "Adelantar pagos" (plural) pero la
    # plantilla de siu dice "Adelantar pago" (singular). Se usa el texto real de
    # la UI con exact=True para que el test avise si cambia. Confirmar cual es
    # el correcto. Ademas, en la UI es un enlace (<a>), no un <button>.
    boton = seccion.get_by_role("link", name="Adelantar pago", exact=True)
    expect(recurrencias).to_be_visible()
    expect(boton).to_be_visible()
    boton.scroll_into_view_if_needed()
    assert recurrencias.bounding_box()["y"] < boton.bounding_box()["y"], (
        'El botón "Adelantar pago" debería estar por debajo de "Recurrencias Certificaciones"'
    )

    # Paso 4: observar presencia, color (amarillo) y etiqueta del boton.
    reporte.paso("Observar presencia, color (amarillo) y etiqueta del botón")
    expect(boton).to_be_enabled()
    expect(boton).not_to_have_class(re.compile(r"\bdisabled\b"))
    expect(boton).to_have_css("background-color", AMARILLO)

    # Resultado esperado 2: al hacer clic, redirige a la calculadora de pago unico.
    reporte.paso("Hacer clic en el botón y verificar la calculadora de pago único")
    boton.click()
    expect(page).to_have_url(re.compile(rf".*{re.escape(CALCULADORA)}$"))
    expect(
        page.get_by_role("heading", name="Calculadora de pago único")
    ).to_be_visible()


@pytest.mark.caso("TC-004")
def test_acceso_pago_unico_colaborador(
    page: Page, base_url: str, operator_credentials: dict, reporte
) -> None:
    """Validar acceso a la opción pago único con perfil colaborador.

    Precondiciones (datos del ambiente, no las crea la prueba):
    1. Usuario operador (rol Asesor/Colaborador) con acceso al buscador de
       solicitudes. Credenciales en .env: E2E_USER_OPERADOR y
       E2E_PASSWORD_OPERADOR.
    2. El alumno con la matrícula MATRICULA_ALUMNO existe en el ambiente, tiene
       un resultado con el enlace "ALUMNO" (entrar en modo usuario) y su campus
       está en la lista autorizada (parametro PAIS_PAGO_UNI).

    Resultado esperado: desde el modo alumno, el enlace de pago único lleva a
    la calculadora de pago único.
    """
    reporte.dato("Perfil", "Operador (asesor/colaborador)")
    reporte.dato("Matrícula del alumno", MATRICULA_ALUMNO)

    # Paso 1: iniciar sesion como operador (el login deja abierto el buscador).
    login(page, base_url, BUSCADOR, operator_credentials, reporte)
    expect(
        page.get_by_role("heading", name="Buscador de solicitudes")
    ).to_be_visible()

    # Paso 2: buscar al alumno por matricula.
    reporte.paso(f"Buscar al alumno con matrícula {MATRICULA_ALUMNO}")
    page.locator("#id_matricula").fill(MATRICULA_ALUMNO)
    page.get_by_role("button", name="Buscar", exact=True).click()

    # Paso 3: entrar en modo alumno desde la fila del resultado.
    reporte.paso('Entrar en modo alumno (enlace "ALUMNO")')
    enlace_alumno = (
        page.get_by_role("row")
        .filter(has_text=MATRICULA_ALUMNO)
        .get_by_role("link", name="ALUMNO")
    )
    expect(enlace_alumno).to_be_visible()
    enlace_alumno.click()

    # Paso 4: abrir la calculadora de pago unico.
    # TODO(TC-004): igual que en TC-001/TC-002, el texto real de la UI es
    # "Adelantar pago" (singular); se usa exact=True para que el test avise si cambia.
    reporte.paso('Pulsar "Adelantar pago"')
    page.get_by_role("link", name="Adelantar pago", exact=True).click()

    # Resultado esperado: se muestra la calculadora de pago unico.
    reporte.paso("Verificar que se muestra la calculadora de pago único")
    expect(page).to_have_url(re.compile(rf".*{re.escape(CALCULADORA)}$"))
    expect(
        page.get_by_role("heading", name="Calculadora de pago único")
    ).to_be_visible()