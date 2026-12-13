<div align="center">

# 🛡️ QA-SIU

### Aseguramiento de calidad automatizado · Pruebas de extremo a extremo

**Framework de automatización de pruebas E2E en navegadores para el sistema SIU, desarrollado con Python, Playwright y Pytest.**

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Playwright](https://img.shields.io/badge/Playwright-E2E-2EAD33?style=for-the-badge&logo=playwright&logoColor=white)](https://playwright.dev/python/)
[![Pytest](https://img.shields.io/badge/Pytest-Pruebas-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)](https://docs.pytest.org/)
[![GitHub](https://img.shields.io/badge/Código-GitHub-0D1525?style=for-the-badge&logo=github&logoColor=white)](https://github.com/UrielMartinez21/QA-SIU)

**Flujos de navegación** · **Evidencia automatizada** · **Diagnósticos de red** · **Trazas de fallos**

[Descripción](#descripción-general) · [Arquitectura](#arquitectura) · [Inicio rápido](#inicio-rápido) · [Ejecución](#ejecución-de-pruebas) · [Reportes](#reportes-y-evidencias) · [Seguridad](#seguridad-de-los-datos)

</div>

---

## Descripción general

**QA-SIU** es un proyecto independiente de pruebas de **extremo a extremo (End-to-End, E2E)** para la aplicación web **SIU**. Reproduce flujos de trabajo en el navegador que normalmente validaría una persona de QA, comenzando por la **carga de archivos de hojas de cálculo del módulo de Finanzas/Contabilidad**.

La automatización se ejecuta **fuera del código fuente de la aplicación SIU**. Interactúa con su interfaz web de la misma manera que un usuario, lo que permite validar un entorno local o desplegado al que se tenga acceso sin modificar la implementación del sistema.

> [!NOTE]
> Las pruebas E2E en navegador complementan, pero no sustituyen, las pruebas unitarias del backend, las pruebas de integración ni las verificaciones directas de la base de datos.

## Características principales

| Funcionalidad | Descripción |
| :--- | :--- |
| 🌐 **Pruebas E2E en navegador** | Automatiza la navegación, las interacciones y las verificaciones de comportamiento con Playwright. |
| 🧪 **Ejecución con Pytest** | Organiza y ejecuta pruebas por módulo, archivo, función o filtro de nombre. |
| 🔐 **Configuración por entorno** | Obtiene la URL de destino y las credenciales de prueba desde un archivo `.env` no versionado. |
| 📷 **Capturas de pantalla** | Captura evidencia visual de las pruebas que llegan a su fase de ejecución, tanto exitosas como fallidas. |
| 📝 **Evidencia en Markdown** | Genera reportes `.md` individuales, agrupados por la fecha y hora de ejecución. |
| 📡 **Diagnósticos del navegador** | Registra solicitudes, errores HTTP, errores de la consola JavaScript, tiempos de navegación y descargas. |
| 🔎 **Investigación de fallos** | Conserva trazas de Playwright en ejecuciones fallidas para analizarlas en Trace Viewer. |
| 🧩 **Fixtures reutilizables** | Comparte la configuración del navegador, la URL, las credenciales y metadatos opcionales para los reportes. |

## Tecnologías utilizadas

| Tecnología | Función |
| :--- | :--- |
| **Python 3.13** | Versión de Python indicada en la documentación del repositorio. |
| **Playwright para Python** | Automatización de navegadores y recopilación de trazas. |
| **pytest-playwright `0.9.0`** | Complemento de Pytest que proporciona fixtures para navegadores. |
| **Pytest** | Descubrimiento, ejecución y aserciones de las pruebas (instalado mediante el complemento). |
| **python-dotenv `1.2.3`** | Lectura de las variables locales del archivo `.env`. |

> [!IMPORTANT]
> `src/conftest.py` importa `slugify`, pero el archivo `requirements.txt` revisado **no declara explícitamente** el paquete que proporciona ese módulo. Si una instalación limpia produce el error `ModuleNotFoundError: No module named 'slugify'`, instala `python-slugify` (`python -m pip install python-slugify`). Para hacer las instalaciones reproducibles, también debe agregarse a las dependencias del proyecto. Este README no modifica `requirements.txt`.

## Arquitectura

```mermaid
flowchart TD
    A[Responsable de QA / Desarrollo] --> B[Consola de Pytest]
    B --> C[Fixtures y hooks compartidos\nsrc/conftest.py]
    C --> D[Navegador controlado por Playwright]
    D --> E[Aplicación web SIU]
    E --> D
    D --> F[Aserciones y eventos de prueba]
    F --> G[Reportes Markdown y capturas]
    F --> H[Trazas de fallos]
    C --> I[Configuración del entorno\n.env]
```

**Flujo de ejecución:** Pytest descubre las pruebas de `src/tests/`, las fixtures compartidas proporcionan la configuración del navegador y del entorno, Playwright interactúa con SIU y los hooks personalizados guardan las evidencias en `reportes/`.

## Estructura del repositorio

```text
QA-SIU/
├── README.md
├── requirements.txt
├── pytest.ini
├── .env.example
├── .gitignore
├── docs/
│   ├── guia_playwright_e2e.md
│   └── notas_qa_testing.md
└── src/
    ├── conftest.py              # Fixtures compartidas y hooks de evidencia (delegan en helpers/core/reporting.py)
    ├── helpers/                # Funciones auxiliares reutilizables
    ├── tests/                  # Pruebas E2E organizadas por módulo
    │   └── finanzas/
    │       └── test_carga_contable.py
    └── fixtures/               # Insumos de prueba organizados por módulo
        └── finance/
            └── README.md
```

Las evidencias generadas se almacenan por separado:

```text
reportes/
└── YYYY-MM-DD_HHMMSS/
    ├── test_example.md
    ├── test_example.png
    └── test_example_trace.zip   # Cuando se conserva una traza de fallo
```

> El árbol anterior representa la estructura documentada del proyecto. Los archivos generados son ejemplos; sus nombres dependen de las pruebas ejecutadas.

## Inicio rápido

### 1. Clonar el repositorio

```bash
git clone https://github.com/UrielMartinez21/QA-SIU.git
cd QA-SIU
```

### 2. Crear y activar un entorno virtual

**Windows — PowerShell**

```powershell
py -3.13 -m venv venv
.\venv\Scripts\Activate.ps1
```

**macOS / Linux**

```bash
python3.13 -m venv venv
source venv/bin/activate
```

Si ya existe un entorno virtual funcional en tu equipo, puedes activarlo en lugar de crear otro. Los entornos virtuales son específicos de cada equipo y no deben considerarse archivos del repositorio que deban versionarse.

### 3. Instalar dependencias y navegadores

```bash
python -m pip install -r requirements.txt
python -m playwright install
```

En una instalación limpia, resuelve también la dependencia de `slugify` mencionada en [Tecnologías utilizadas](#tecnologías-utilizadas), si es necesario.

### 4. Configurar las credenciales y la URL de destino

**Windows — PowerShell**

```powershell
Copy-Item .env.example .env
```

**macOS / Linux**

```bash
cp .env.example .env
```

Abre el archivo `.env` y establece los valores de tus **cuentas de pruebas**:

```dotenv
E2E_BASE_URL=http://localhost:8000
E2E_USER_OPERADOR=your_operator_username
E2E_PASSWORD_OPERADOR=your_operator_password
E2E_USER_ESTUDIANTE_MX=your_student_username
E2E_PASSWORD_ESTUDIANTE_MX=your_student_password
```

| Variable | Descripción |
| :--- | :--- |
| `E2E_USER_ESTUDIANTE_<CAMPUS>` / `E2E_PASSWORD_ESTUDIANTE_<CAMPUS>` | Estudiante de prueba por campus o grupo (`MX`, `LATAM`, `UTL`, `UDD`…). Se obtiene en un test con `student_credentials("MX")`. |
| `E2E_USER_OPERADOR` / `E2E_PASSWORD_OPERADOR` | Usuario operador (matrícula y contraseña). Se obtiene con la fixture `operator_credentials`. Lo usan las pruebas de carga contable y dashboard contable. |
| `E2E_BASE_URL` | URL raíz del entorno SIU que se probará; si no se establece, el valor predeterminado es `http://localhost:8000`. |

Los escenarios de carga contable requieren que el usuario **operador** tenga el permiso **`finanzas.can_upload_accounting_excel`** de la aplicación.

> [!CAUTION]
> Nunca incluyas en los commits el archivo `.env`, archivos de almacenamiento de sesión, credenciales personales, datos de producción ni evidencias sensibles generadas por las pruebas. El `.gitignore` del repositorio está diseñado para excluir datos sensibles y archivos generados, pero debes revisarlo antes de realizar un commit.

### 5. Realizar una comprobación inicial

Inicia el entorno SIU de destino o verifica que sea accesible. Después, ejecuta los comandos desde la raíz del repositorio, donde se encuentra `pytest.ini`:

```bash
python -m pytest --collect-only
python -m pytest --headed
```

**Importante:** `--collect-only` enumera las pruebas sin ejecutar sus flujos de navegador. Una ejecución completa puede modificar datos; consulta [Seguridad de los datos](#seguridad-de-los-datos) antes de ejecutar pruebas que carguen archivos válidos.

## Entornos de ejecución

El archivo `.env.example` del repositorio establece por defecto la aplicación local:

| Entorno | Configuración | Consideraciones |
| :--- | :--- | :--- |
| **Local** | `E2E_BASE_URL=http://localhost:8000` | Requiere que un servidor SIU local esté disponible. |
| **Pruebas / despliegue autorizado** | Cambiar `E2E_BASE_URL` por su URL aprobada. | La conectividad o el acceso por VPN dependen del entorno. |

Puedes seleccionar otro destino modificando `.env`. El README original también documentaba la opción de línea de comandos `--base-url`; sin embargo, `src/conftest.py` actualmente define su propia fixture `base_url` a partir de `E2E_BASE_URL`, por lo que **no está garantizado que la opción de consola tenga prioridad**. Hasta ajustar esa fixture, conviene configurar `E2E_BASE_URL` directamente.

## Ejecución de pruebas

Ejecuta los comandos desde la **carpeta raíz de QA-SIU**.

### Ejecución general

```bash
python -m pytest                          # Todas las pruebas, sin mostrar navegador
python -m pytest --headed                 # Muestra el navegador
python -m pytest --headed --slowmo 500    # Interacciones más lentas para depuración
```

### Ejecución selectiva

```bash
python -m pytest src/tests/finanzas/
python -m pytest src/tests/finanzas/test_carga_contable.py
python -m pytest src/tests/finanzas/test_carga_contable.py::test_pantalla_carga_contable_carga_bien
python -m pytest -k "sin_hoja"
```

### Selección del navegador

```bash
python -m pytest --browser firefox
```

Chromium es el navegador predeterminado del complemento de Playwright para Pytest. Instala previamente los archivos binarios del navegador que utilizarás mediante `python -m playwright install`.

### Configuración actual de Pytest

El archivo `pytest.ini` del repositorio contiene:

```ini
[pytest]
addopts =
    --screenshot=off
    --video=off
    --tracing=retain-on-failure

testpaths = src/tests
python_files = test_*.py
python_functions = test_*
```

El sistema de reportes personalizado se encarga de las capturas de pantalla. Las capturas automáticas y la grabación de video del complemento se encuentran desactivadas intencionalmente. Las trazas de pruebas fallidas sí están habilitadas.

## Reportes y evidencias

Los hooks de `src/conftest.py` llaman a `src/helpers/core/reporting.py`, que organiza la evidencia dentro de **`reportes/`** por archivo de pruebas y, dentro de cada uno, por fecha y hora de ejecución. El nombre de la carpeta es el del archivo sin el prefijo `test_`:

```
reportes/
├── index.html                      # último resultado de cada archivo de pruebas
└── accounting_dashboard/           # de test_accounting_dashboard.py
    ├── index.html                  # historial de corridas de este archivo
    └── 2026-12-12_191146/          # una carpeta por ejecución
        ├── index.html              # resumen + cambios contra la corrida anterior
        ├── resumen.json
        └── test_load_history[chromium].md / .html / .png / _trace.zip
```

Si una ejecución incluye varios archivos de pruebas, todos usan la misma fecha y hora, cada uno en su carpeta. Por cada prueba se genera un `.md`, un `.html` y un `.png` (el contenido se define una sola vez y se renderiza en ambos formatos). Registra:

- **Resultado y contexto**: fecha, ambiente, navegador con versión, commit del proyecto, archivo de prueba y URL final. Si la prueba falla en su preparación (por ejemplo, faltan credenciales), también deja reporte con el estado `ERROR EN PREPARACIÓN`. Las pruebas omitidas aparecen como `OMITIDA`.
- **Capturas de pantalla** tomadas en el momento en que termina la prueba (o falla), siempre que la página siga accesible.
- **Métricas**: duración, tiempo de carga, código HTTP de la pantalla final (la última respuesta no redirigida), conteo de peticiones y errores.
- **Errores de consola clasificados** como `propio`, `tercero` o `ruido del navegador`, con el recurso que los originó. Las excepciones JS no capturadas se registran como `propio`.
- **Peticiones con error** (método, estado y URL), incluidas las que no recibieron respuesta.
- **Pasos**: navegaciones y descargas automáticas, más los que anotes con `reporte.paso(...)`. `login(..., reporte)` registra el inicio de sesión como paso.
- **Trazas de Playwright** para pruebas fallidas.

Al terminar la corrida se generan además:

- `reportes/<archivo>/<corrida>/index.html`: resumen de ese archivo en la corrida y tabla de **cambios contra su corrida anterior** (regresiones, correcciones y pruebas nuevas).
- `reportes/<archivo>/index.html`: **historial** de corridas de ese archivo.
- `reportes/index.html`: lista de todos los archivos con su última corrida.

Las carpetas del formato anterior (`reportes/<fecha>/`) no se migran ni se borran, y no aparecen en los índices.

**Diseño:** los HTML usan la identidad de UTEL Universidad (verde `#06B706` / `#008E00` y texto negro, tomados de siu) y llevan el logo incrustado, así que cada reporte sigue siendo un solo archivo. El logo es `src/helpers/core/assets/logo_utel.svg`, copia de `logo-UTEL.svg` de siu; para cambiarlo, reemplaza ese archivo. Los estilos están en `src/helpers/core/reporting.css`. Los reportes ya generados conservan el diseño con el que se crearon.

**Retención:** se conservan las últimas 20 corridas **de cada archivo** y las más antiguas se borran. Cambia el límite con `QA_REPORTES_MAX_CORRIDAS` en `.env` (`0` desactiva el borrado).

El registrador de eventos **no reconstruye automáticamente cada clic, pulsación de teclado o aserción**. Para obtener evidencia detallada paso a paso, escribe docstrings significativos en las pruebas y utiliza `reporte.paso(...)`.

### Inspeccionar una traza de fallo

```bash
python -m playwright show-trace reportes/<archivo>/YYYY-MM-DD_HHMMSS/test_name_trace.zip
```

Sustituye la carpeta y el nombre del archivo de ejemplo por los generados durante la ejecución real.

### Metadatos opcionales en el reporte

```python
def test_example(page, reporte):
    """Ejemplo de registro de evidencia adicional de QA."""
    reporte.insumo("Archivo de entrada", "ejemplo.xlsx")
    reporte.dato("Escenario", "Validación de libro de cálculo inválido")
    reporte.paso("Verificar el mensaje de validación esperado")
    # Aquí deben agregarse las acciones y aserciones reales de Playwright.
```

Este fragmento ilustra la interfaz de la fixture para reportes; no es un caso de prueba ejecutable completo.

## Cómo usar los steering de Kiro

Un *steering* es un archivo de instrucciones (`.kiro/steering/`) que le dice a Kiro cómo trabajar en este proyecto. Estos dos son **manuales**: solo se aplican cuando los incluyes en el mensaje. Para incluirlos, escribe `#` al inicio del mensaje y elige el archivo (o escribe su nombre completo), luego agrega tus datos debajo.

| Steering | Cuándo usarlo | Qué debes pegar |
| :--- | :--- | :--- |
| `#generar-test-desde-caso` | Tienes un caso de la matriz y quieres el test que lo valide, tomando en cuenta la rama de siu. | La fila del caso (ID, data, paso a paso y resultado esperado). |
| `#limpiar-codegen` | Grabaste un flujo con `playwright codegen` y quieres dejarlo como prueba del proyecto. | El código de codegen, el archivo de destino y, si aplica, el ID del caso y el perfil. |

### Ejemplo: generar una prueba desde un caso

```text
#generar-test-desde-caso

TC-001	Validar acceso a la opción pago único con perfil Estudiante MX
Precondiciones: 1. Estudiante matriculado con estatus "MA" y activo en Banner.
2. Campus asignado en la lista autorizada MX.
Paso a paso: 1. Iniciar sesión en el portal SIU con credenciales de estudiante.
2. Navegar a la sección Sección Financiera. 3. Desplazarse por debajo de
"Recurrencias Certificaciones". 4. Observar la presencia, color y etiqueta del botón.
Resultado esperado: 1. El botón amarillo "Adelantar pagos" está visible y habilitado.
2. Al hacer clic, el usuario llega a la Calculadora de Pago Único.

La rama que tengo activa en siu es la de este caso.
```

Kiro revisa los cambios web de la rama (`tools/contexto_rama.py`), confirma los selectores en las plantillas de siu y escribe el test con `@pytest.mark.caso("TC-001")`. Al final te entrega los **supuestos** (perfil, datos del ambiente), lo que **no se pudo automatizar** y las **diferencias entre el caso y la pantalla** (por ejemplo, un texto distinto en el botón). Si en `.env` faltan credenciales del perfil, te dirá qué variables definir.

### Ejemplo: limpiar código de codegen

```text
#limpiar-codegen

Va en src/tests/finance/test_pago_unico.py, caso TC-004, perfil operador

from playwright.sync_api import Playwright, sync_playwright

def run(playwright: Playwright) -> None:
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("https://.../usuarios/login/?next=/finanzas/pantalla/")
    page.get_by_role("textbox", name="Matrícula").fill("ana")
    page.get_by_role("button", name="Entrar").click()
    page.goto("https://.../finanzas/pantalla/")
    page.get_by_role("button", name="Consultar").click()
    context.close()
    browser.close()

with sync_playwright() as playwright:
    run(playwright)
```

La primera línea de datos indica **dónde guardarlo**. Kiro quita el código de arranque del navegador, reemplaza el login por el helper `login` con las credenciales del `.env` (nunca las escritas a mano), cambia la URL por `base_url`, agrega `reporte.paso(...)` y aserciones, y lo agrega al archivo que indicaste sin tocar las pruebas que ya tiene. Si no indicas el archivo, te lo pregunta.

> [!TIP]
> Pon siempre `#nombre-del-steering` en la primera línea y tus datos debajo. Si algo no queda claro (perfil, archivo, qué validar), Kiro te lo preguntará antes de escribir código.

## Generar una prueba desde un caso de la matriz

El flujo une el caso de prueba (fila de la hoja "MATRIZ DE PRUEBAS") con los cambios de la rama de siu. Solo cubre flujos de páginas web, no endpoints.

1. Ejecuta `python tools/contexto_rama.py`. Lee el repositorio `../siu` (o `SIU_PATH`) en modo solo lectura y lista las plantillas, el JavaScript y las rutas web que cambió la rama, con sus ids, textos y condiciones. Opciones: `--siu`, `--base` (por defecto `origin/develop`) y `--rama`.
2. En el chat de Kiro, incluye `#generar-test-desde-caso`, pega la fila del caso (ID, data, paso a paso y resultado esperado) y pide el test. Las instrucciones están en `.kiro/steering/generar-test-desde-caso.md`.
3. Cada test declara el caso que cubre con `@pytest.mark.caso("TC-001")`. El ID aparece en el reporte de la prueba y en el índice de la corrida.

## Convertir código del editor de Playwright (codegen) en una prueba

Si grabas un flujo con `playwright codegen`, pega el código en el chat de Kiro con `#limpiar-codegen` e indica en el mismo mensaje el archivo de pruebas donde debe quedar (y, si aplica, el ID del caso y el perfil). Kiro lo limpia según las reglas del proyecto: quita el código de arranque del navegador, usa el helper `login` y las credenciales del `.env` en lugar de datos escritos a mano, sustituye las URLs por `base_url`, agrega `reporte.paso(...)` y aserciones, y lo guarda en ese archivo. Las instrucciones están en `.kiro/steering/limpiar-codegen.md`.

## Cómo agregar una nueva prueba

1. Crea un archivo llamado `test_<funcionalidad>.py` en `src/tests/<modulo>/`.
2. Utiliza la fixture `page` de Playwright y las fixtures compartidas del proyecto (`base_url`, `operator_credentials`, `student_credentials` y, opcionalmente, `reporte`).
3. Almacena los archivos de entrada no sensibles en `src/fixtures/<modulo>/`.
4. Verifica explícitamente el resultado esperado: una navegación exitosa, por sí sola, no demuestra que el flujo funcione.
5. Ejecuta el caso individualmente y revisa las evidencias generadas en `reportes/`.

Para generar una primera versión de las interacciones del navegador, consulta [`docs/guia_playwright_e2e.md`](docs/guia_playwright_e2e.md) y la [guía de generación de código de Playwright](https://playwright.dev/python/docs/codegen).

## Seguridad de los datos

> [!CAUTION]
> **Algunas pruebas pueden modificar datos persistentes de la aplicación.** En particular, una **carga correcta de archivos contables escribe información en la base de datos Oracle**. Ejecuta los casos de carga exitosa **únicamente en entornos de prueba aislados, desechables o expresamente autorizados**, utilizando registros de prueba seguros.
>
> La documentación del repositorio describe los escenarios de carga rechazada o inválida como casos que no persisten información. Aun así, confirma siempre el entorno seleccionado, los permisos y los datos de entrada. **No supongas que ejecutar toda la suite de Pytest es una operación de solo lectura.**

Precauciones recomendadas:

- Utiliza cuentas exclusivas para pruebas y un entorno claramente identificado.
- Evita bases de datos de producción y archivos contables reales.
- Revisa los datos de entrada y las escrituras esperadas antes de ejecutar pruebas de carga.
- No publiques secretos en Git, capturas de terminal ni reportes.
- Considera que las capturas, las trazas y los archivos descargados pueden contener información sensible.

## Documentación

- 📘 [Guía de Playwright E2E: de lo básico a lo avanzado](docs/guia_playwright_e2e.md)
- 🧭 [Estrategia de QA y notas sobre pruebas](docs/notas_qa_testing.md)
- 🔗 [Documentación oficial de Playwright para Python](https://playwright.dev/python/)
- 🔗 [Documentación oficial de Pytest](https://docs.pytest.org/)

## Posibles mejoras

Estas son **propuestas, no funcionalidades ya implementadas**:

- [ ] Declarar todos los paquetes importados directamente como dependencias (`python-slugify`).
- [ ] Unificar la prioridad entre `--base-url` y las variables de entorno.
- [ ] Integrar la ejecución continua (CI) contra un entorno de QA aislado.
- [ ] Mejorar la evidencia de errores en configuración y finalización, así como los nombres de archivos para ejecuciones paralelas.
- [ ] Agregar un panel HTML o un índice navegable de reportes.
- [ ] Ampliar la cobertura de pruebas confiables a otros módulos de SIU.

---

<div align="center">

**QA-SIU** · Automatización de navegadores con evidencias útiles para el análisis de calidad

[⬆ Volver al inicio](#️-qa-siu)

</div>
