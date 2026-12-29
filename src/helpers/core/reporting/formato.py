"""
Utilidades de formato compartidas por los renderizados.
"""
from __future__ import annotations

import datetime as _dt
from urllib.parse import quote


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


def href(nombre: str) -> str:
    """Nombre de archivo codificado para usarlo en un enlace."""
    return quote(str(nombre))
