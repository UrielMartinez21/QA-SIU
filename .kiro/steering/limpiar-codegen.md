---
inclusion: manual
---

# Convertir el código del editor de Playwright (codegen) en una prueba del proyecto

Úsalo cuando el usuario pegue código generado por `playwright codegen` (una función `run(playwright)` con `browser`, `context` y `page`) y diga en qué archivo de pruebas va. Se invoca con `#limpiar-codegen` en el chat.

## Entradas

- **El código de codegen**, pegado en el mensaje.
- **El archivo de destino**, indicado por el usuario en el mismo mensaje (por ejemplo, `src/tests/finance/test_pago_unico.py`). Si no lo dice, pregúntalo antes de escribir.
- Opcionales, si el usuario los da: el **ID del caso** (`TC-004`), el **perfil** (operador, estudiante MX…) y **qué se debe validar**.

## Reglas de limpieza

1. **Quita lo que sobra del codegen**: la función `run`, `sync_playwright`, `playwright.chromium.launch`, `browser.new_context`, `context.new_page`, `context.close()` y `browser.close()`. La prueba recibe `page` como fixture.
2. **Imports**: `from playwright.sync_api import Page, expect`, `from helpers.core.auth import login` si hay login, `import re` y `import pytest` solo si se usan.
3. **Nunca dejes datos sensibles en el código.** Si el codegen trae matrícula o contraseña literal (`.fill("ana")`), no las copies. Usa las fixtures de `conftest.py`: `operator_credentials` para el operador o `student_credentials("<CAMPUS>")` para un estudiante (`MX`, `LATAM`, `GLOBAL`, `UTL`…). Si no queda claro qué perfil es, pregúntalo. Si el usuario pegó una contraseña real en el chat, avísale que conviene cambiarla.
4. **URLs**: sustituye cualquier host (`https://...`) por `base_url`. Conserva solo la ruta y guárdala en una constante (`DESTINO = "/finanzas/..."`).
5. **Login**: si el codegen hace `goto(.../login/?next=X)`, llena usuario y contraseña y pulsa "Entrar", reemplaza todo ese bloque por `login(page, base_url, X, credenciales, reporte)`. Elimina el `page.goto(...)` que el codegen agrega justo después, porque el login ya deja abierta esa pantalla y un segundo `goto` provoca `net::ERR_ABORTED`. Si el login es de otra pantalla distinta a la de SIU, conserva sus pasos pero con credenciales de las fixtures.
6. **Acciones redundantes**: borra el `.click()` previo a un `.fill()` sobre el mismo elemento. Guarda en una variable los localizadores que se repiten.
7. **Selectores**, en este orden: `get_by_role` / `get_by_label` / `get_by_text`, luego `#id` estable. Si el codegen genera algo frágil (`nth(...)`, XPath, clases dinámicas, `get_by_role("row", name="texto muy largo con fecha y nombre")`), busca una alternativa más estable. Puedes consultar las plantillas de siu en `../siu` (solo lectura) para encontrar el id o el texto real. Si el selector depende de datos concretos del ambiente (un alumno, una fecha), déjalo, pero anótalo en el docstring como precondición.
8. **Esperas**: elimina `wait_for_timeout` y `time.sleep`. Espera con `expect(...)`. Conserva los bloques `expect_popup`, `expect_download` y `once("dialog")`.
9. **Aserciones**: el codegen no genera ninguna. Añade `expect(...)` para lo que el usuario pidió validar. Si no dijo nada, agrega solo comprobaciones mínimas y evidentes (la URL final, que el elemento clave sea visible) y repórtalas como **supuestos**. No inventes reglas de negocio.
10. **Evidencia**: antes de cada acción lógica agrega `reporte.paso("...")` en español y en lenguaje de QA ("Consultar el mes 2026-09"), no en lenguaje técnico.
11. **Seguridad de los datos**: si el codegen incluye acciones que modifican o borran información (pagar, enviar, eliminar, guardar), no las automatices sin confirmación del usuario, y solo contra `seed` o `migr`, nunca producción.

## Dónde y cómo escribirlo

- **Si el archivo existe**: léelo primero. Agrega la prueba al final, une los imports y las constantes sin duplicarlos y respeta su estilo. No toques las pruebas que ya tiene.
- **Si no existe**: créalo en `src/tests/<modulo>/test_<funcionalidad>.py` con un docstring de módulo como el de los demás archivos (qué cubre y qué fixtures usa).
- Nombre de la función: `test_<descripcion_en_snake_case>`, con anotaciones de tipo (`page: Page, base_url: str, ...`).
- La primera línea del docstring es el nombre de la prueba y aparece en el reporte. Si el usuario dio un ID de caso, agrega `@pytest.mark.caso("TC-xxx")`.

## Verificación

Ejecuta `python -m pytest <archivo> --collect-only` para confirmar que importa y que las fixtures existen. Ejecutar la prueba contra un ambiente real requiere confirmación del usuario y las credenciales en `.env`.

## Qué entregar

1. La prueba ya escrita en su archivo.
2. Un resumen corto: **qué quité**, **qué cambié** (por ejemplo, "el login ahora usa el helper") y **qué agregué** (aserciones, pasos).
3. Los **supuestos** (perfil, datos del ambiente, aserciones mínimas) y las **dudas** que necesiten respuesta del usuario.

## Ejemplo

Codegen:

```python
def run(playwright: Playwright) -> None:
    browser = playwright.chromium.launch(headless=False)
    context = browser.new_context()
    page = context.new_page()
    page.goto("https://host/usuarios/login/?next=/finanzas/pantalla/")
    page.get_by_role("textbox", name="Matrícula").click()
    page.get_by_role("textbox", name="Matrícula").fill("ana")
    page.get_by_role("textbox", name="Contraseña").fill("secreto")
    page.get_by_role("button", name="Entrar").click()
    page.goto("https://host/finanzas/pantalla/")
    page.get_by_role("button", name="Consultar").click()
    context.close()
    browser.close()
```

Resultado en el proyecto:

```python
PANTALLA = "/finanzas/pantalla/"


def test_consultar_pantalla(page: Page, base_url: str, operator_credentials: dict, reporte) -> None:
    """Consultar la pantalla de finanzas."""
    login(page, base_url, PANTALLA, operator_credentials, reporte)

    reporte.paso("Pulsar Consultar")
    page.get_by_role("button", name="Consultar").click()
    # Supuesto: sin una validación indicada por el usuario, se comprueba lo mínimo.
    expect(page).to_have_url(re.compile(rf".*{re.escape(PANTALLA)}$"))
```
