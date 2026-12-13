---
inclusion: manual
---

# Generar una prueba E2E a partir de un caso de la matriz y la rama de siu

Úsalo cuando el usuario pase un caso de prueba (una fila de la hoja "MATRIZ DE PRUEBAS") y pida el código que lo valide. Se invoca con `#generar-test-desde-caso` en el chat.

## Entradas

- **El caso**: ID (`TC-001`), nombre del caso, data/campus/nivel/estatus (precondiciones), paso a paso y resultado esperado. Si falta alguno de esos campos, pídelo antes de escribir código.
- **La rama de siu**: repositorio hermano `../siu` (o la variable `SIU_PATH`), normalmente con la rama del usuario ya activa.

## Alcance

- **Solo flujos de páginas web** con Playwright. Si el caso exige llamar o validar endpoints de la API (`src/api/`), no lo generes: dilo y deja el caso fuera.
- **siu es de solo lectura.** No lo modifiques.
- No escribas en la hoja de Google ni en ningún archivo de casos.

## Proceso

1. **Contexto de la rama.** Ejecuta `python tools/contexto_rama.py` (agrega `--rama` o `--base` si hace falta). Muestra las plantillas, JS y rutas web que cambió la rama, con ids, textos y condiciones `{% if %}`.
2. **Confirma en el código real.** Abre las plantillas y el JS relevantes para verificar selectores, textos exactos y qué hace visible o habilitado cada elemento. Si la visibilidad depende de datos (un permiso, un parámetro de campus, el tipo de usuario), eso es una precondición que debe aparecer en el test o en sus supuestos.
3. **Traduce el caso.**
   - Precondiciones → usuario y datos necesarios. No inventes credenciales ni matrículas. Si el caso exige un perfil (MX, Latam, Global, asesor), usa variables de entorno por perfil (`E2E_USER_<PERFIL>`, `E2E_PASSWORD_<PERFIL>`) y avisa al usuario cuáles debe definir en `.env`. Si el caso depende de un dato concreto del ambiente, déjalo anotado.
   - Cada paso del caso → una acción de Playwright precedida de `reporte.paso("...")`, con el texto del paso en lenguaje del caso.
   - Resultado esperado → uno o más `expect(...)`.
4. **Convenciones del proyecto.**
   - Archivo en `src/tests/<modulo>/test_<funcionalidad>.py`; si ya existe uno de esa pantalla, agrega ahí.
   - Login con `helpers.core.auth.login(page, base_url, destino, credentials, reporte)`.
   - Marca la prueba con `@pytest.mark.caso("TC-xxx")` (varios IDs si el mismo test cubre varios casos o perfiles; usa `parametrize` cuando solo cambia el perfil).
   - La primera línea del docstring es el nombre del caso. El docstring aparece en el reporte.
   - Selectores en este orden: `get_by_role` / `get_by_label` / `get_by_text`, luego `#id` estable. Nada de XPath frágil ni de `time.sleep`; espera con `expect`.
   - Pruebas de solo lectura. Si el caso hace un pago o modifica datos, no lo automatices sin confirmación del usuario y solo contra `seed` o `migr`, nunca producción.
5. **Diferencias entre el caso y la UI.** Si el texto del caso no coincide con la pantalla (por ejemplo, el caso dice "Adelantar pagos" y la plantilla dice "Adelantar pago"), no lo corrijas en silencio. Repórtalo al usuario como hallazgo, deja el selector con el texto real de la UI y un comentario `TODO` con la discrepancia.
6. **Verificación.** Corre `python -m pytest <archivo> --collect-only` para confirmar que importa. Ejecutar la prueba contra un ambiente real requiere confirmación del usuario y que `.env` esté configurado.

## Qué entregar

- El test (o la modificación) con el marcador `caso`.
- Una lista corta de **supuestos** (datos, perfiles, ambiente) y de **lo que no se pudo automatizar** (por ejemplo, validar un color o una regla que solo existe en el backend), con el motivo.
- Los hallazgos de discrepancias entre el caso y la UI.
