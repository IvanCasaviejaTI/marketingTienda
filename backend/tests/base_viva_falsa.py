"""La base viva de mentira, para probar lo que la usa (Buscar precios, Productos relacionados) sin Drive.

    from base_viva_falsa import BaseVivaFalsa      # (tests/ está en el camino de pytest)
    from app.services import base_viva

    falsa = base_viva.usar(BaseVivaFalsa())
    falsa.sembrar([ProductoBase(id="Ta-Ta:123", cadena="Ta-Ta", codigo="123", nombre="Aceite Girasol Optimo 900 ml")])
    ...
    base_viva.usar(None)   # al terminar

Hace lo mismo que la de verdad, con los mismos criterios puros de app/services/base_viva.py (coincide, parecido,
fusionar, le_gana), guardando en dicts. `llamadas` anota cada pedido (nombre, argumentos) para mirar qué se usó.
"""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Iterable

from app.services import base_viva as bv
from app.services.base_viva import ProductoBase, Veredicto


class BaseVivaFalsa:
    def __init__(self, productos: Iterable[ProductoBase] = (), veredictos: Iterable[Veredicto] = ()):
        self.productos: dict[str, ProductoBase] = {}
        self.vs: dict[tuple[str, str, str], Veredicto] = {}
        self.llamadas: list[tuple[str, tuple]] = []
        self.sembrar(productos)
        for v in veredictos:
            self.vs[v.clave] = v

    # ---- para armar la prueba

    def sembrar(self, productos: Iterable[ProductoBase]) -> None:
        for p in productos:
            self.productos[p.id] = bv.fusionar(self.productos.get(p.id), p)

    # ---- la interfaz (base_viva.Base)

    async def buscar(self, consulta: str, cadenas: list[str] | None = None,
                     limite: int = bv.LIMITE) -> list[ProductoBase]:
        self.llamadas.append(("buscar", (consulta, cadenas, limite)))
        palabras = bv.palabras_de_busqueda(consulta)
        quienes = bv.cadenas_de(cadenas)
        hay = [p for p in self.productos.values()
               if not p.link_muerto and (quienes is None or p.cadena in quienes)
               and bv.coincide(palabras, bv.texto_de(p))]
        hay.sort(key=lambda p: (-bv.parecido(palabras, p), p.id))
        return hay[:limite]

    async def obtener(self, ids: Iterable[str]) -> dict[str, ProductoBase]:
        ids = list(ids)
        self.llamadas.append(("obtener", (ids,)))
        return {i: self.productos[i] for i in ids if i in self.productos}

    async def agregar_o_actualizar(self, productos: Iterable[ProductoBase]) -> int:
        productos = list(productos)
        self.llamadas.append(("agregar_o_actualizar", (productos,)))
        cambiaron = 0
        for p in productos:
            antes = self.productos.get(p.id)
            despues = bv.fusionar(antes, p)
            if despues != antes:
                self.productos[p.id] = despues
                cambiaron += 1
        return cambiaron

    async def veredictos(self, clase: str, ids: Iterable[str] | None = None,
                         sku_ti: str | None = None) -> dict[str, Veredicto]:
        ids = None if ids is None else set(ids)
        self.llamadas.append(("veredictos", (clase, ids, sku_ti)))
        return {v.producto_id: v for v in self.vs.values()
                if v.clase == clase and (v.sku_ti or "") == (sku_ti or "") and (ids is None or v.producto_id in ids)}

    async def conocidos(self, clase: str, cadenas: list[str] | None = None,
                        sku_ti: str | None = None) -> list[tuple[ProductoBase, Veredicto]]:
        self.llamadas.append(("conocidos", (clase, cadenas, sku_ti)))
        quienes = bv.cadenas_de(cadenas)
        salida = []
        for v in self.vs.values():
            p = self.productos.get(v.producto_id)
            if (v.sirve and v.clase == clase and (v.sku_ti or "") == (sku_ti or "") and p is not None
                    and not p.link_muerto and (quienes is None or p.cadena in quienes)):
                salida.append((p, v))
        minimo = datetime.min.replace(tzinfo=timezone.utc)
        salida.sort(key=lambda pv: (pv[0].visto_en or minimo), reverse=True)
        return salida

    async def guardar_veredictos(self, vs: Iterable[Veredicto]) -> int:
        vs = list(vs)
        self.llamadas.append(("guardar_veredictos", (vs,)))
        guardados = 0
        for v in vs:
            if bv.le_gana(v, self.vs.get(v.clave)):
                self.vs[v.clave] = v
                guardados += 1
        return guardados

    async def marcar_link_muerto(self, id_: str) -> bool:
        self.llamadas.append(("marcar_link_muerto", (id_,)))
        p = self.productos.get(id_)
        if p is None:
            return False
        self.productos[id_] = replace(p, link_muerto=True)
        return True

    async def confirmados_para(self, sku_ti: str) -> list[tuple[ProductoBase, Veredicto]]:
        self.llamadas.append(("confirmados_para", (sku_ti,)))
        salida = [(self.productos[v.producto_id], v) for v in self.vs.values()
                  if v.sirve and v.sku_ti == sku_ti and v.producto_id in self.productos]
        salida.sort(key=lambda pv: pv[1].fecha, reverse=True)
        return salida

    async def estado(self) -> dict:
        por_cadena: dict[str, int] = {}
        for p in self.productos.values():
            por_cadena[p.cadena] = por_cadena.get(p.cadena, 0) + 1
        return {"lista": True, "productos": len(self.productos), "por_cadena": por_cadena,
                "veredictos": len(self.vs), "semilla": None, "bytes_en_drive": 0}
