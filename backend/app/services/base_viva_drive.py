"""Dónde vive la base viva de productos (app/services/base_viva.py): en memoria en el servidor y en el Drive.

Por ahora (primer paso), una base vacía que contesta sin romper: buscar y conocidos devuelven [] y lo que se agrega
no se guarda. La de verdad (la semilla de la última extracción, la memoria compacta y el Drive) viene en el paso
siguiente detrás de la misma interfaz.
"""
from __future__ import annotations

from typing import Iterable

from app.services.base_viva import ProductoBase, Veredicto


class BaseVacia:
    async def buscar(self, consulta: str, cadenas: list[str] | None, limite: int) -> list[ProductoBase]:
        return []

    async def obtener(self, ids: Iterable[str]) -> dict[str, ProductoBase]:
        return {}

    async def agregar_o_actualizar(self, productos: Iterable[ProductoBase]) -> int:
        return 0

    async def veredictos(self, clase: str, ids: Iterable[str] | None, sku_ti: str | None) -> dict[str, Veredicto]:
        return {}

    async def conocidos(self, clase: str, cadenas: list[str] | None,
                        sku_ti: str | None) -> list[tuple[ProductoBase, Veredicto]]:
        return []

    async def guardar_veredictos(self, vs: Iterable[Veredicto]) -> int:
        return 0

    async def marcar_link_muerto(self, id_: str) -> bool:
        return False

    async def confirmados_para(self, sku_ti: str) -> list[tuple[ProductoBase, Veredicto]]:
        return []

    async def estado(self) -> dict:
        return {"lista": False, "productos": 0, "por_cadena": {}, "veredictos": 0, "semilla": None,
                "bytes_en_drive": 0}


def base_del_proceso():
    return BaseVacia()
