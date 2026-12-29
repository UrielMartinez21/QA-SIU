"""
Identificacion de la corrida actual y de los archivos de prueba.
"""
from __future__ import annotations

import datetime as _dt
import subprocess
from pathlib import Path

from .config import PROJECT_ROOT, REPORTES_DIR, RUN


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
