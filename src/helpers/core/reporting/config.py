"""
Rutas, constantes y estado compartido de la corrida actual.
"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace


# Raiz del proyecto QA (carpeta que contiene pytest.ini).
PROJECT_ROOT = Path(__file__).resolve().parents[4]
REPORTES_DIR = PROJECT_ROOT / "reportes"

# Cuantas corridas se conservan POR ARCHIVO de pruebas. Configurable con la
# variable de entorno QA_REPORTES_MAX_CORRIDAS (0 o negativo = no borrar nada).
MAX_CORRIDAS_DEFAULT = 20
RUN_DIR_RE = re.compile(r"^\d{4}-\d{2}-\d{2}_\d{6}$")

# Maximo de peticiones con error que se guardan por prueba (el contador sigue
# contando todas).
MAX_PETICIONES_LISTADAS = 50

# Estado de una prueba -> (texto, clase CSS, emoji para el .md)
ESTADOS = {
    "passed": ("PASÓ", "ok", "✅"),
    "failed": ("FALLÓ", "fail", "❌"),
    "error": ("ERROR EN PREPARACIÓN", "fail", "❌"),
    "skipped": ("OMITIDA", "skip", "⏭️"),
}

# Estado de la corrida actual. Se llena en `corrida.init_run`.
RUN = SimpleNamespace(stamp="", tmp_dir=None, pw_dir=None, res_dir=None, commit="N/D")
