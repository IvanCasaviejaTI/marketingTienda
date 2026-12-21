"""Quién del Escuadrón atiende cada pantalla de la plataforma: el botón de abajo a la derecha de cada herramienta
(Ivan, 15/12/2026: «te dije que revises todas las herramientas, el asistente de cada uno debe ser el que tiene la
tarea»). Don Tino no va en las herramientas: es la guía de la plataforma.

Es la misma lista que PANTALLAS_CON_AYUDANTE del front (frontend/lib/chat/conversacion.ts):
test_ayudantes_de_cada_pantalla.py controla que sean las mismas rutas. La leen la oficina (escuadron.py: lo que
sabe cada integrante) y la guía (guia.py), para que digan quién atiende cada pantalla hoy. Sin imports de la
plataforma: la usan escuadron.py y guia.py, que se importan al arrancar.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EnPantalla:
    """Una pantalla (o un grupo de pantallas que se nombran juntas) con su ayudante."""
    agente: str               # la clave del Escuadrón: «valentina»
    nombre: str               # como se dice: «Listas de monitoreo»
    rutas: tuple[str, ...]    # las del front, exactas
    # Si ahí quien puede pedirle cambios al Escuadrón (un admin o escuadron.pedir) se los puede pedir
    # (agentes.HERRAMIENTA_PEDIR_CAMBIO). En Buscar precios no: ese chat es el de siempre (precios_ia.responder_consulta) y no tiene la herramienta.
    pide_cambios: bool = True


NOMBRES = {"lucia": "Lucía", "valentina": "Valentina", "ramiro": "Ramiro"}

PANTALLAS: tuple[EnPantalla, ...] = (
    EnPantalla("lucia", "Cenefas", ("/materiales/cenefas",)),
    EnPantalla("lucia", "el motor v2 de cenefas (el editor, generar, el informe, las corridas y lo que aprendió)",
               ("/materiales/cenefas/v2", "/materiales/cenefas/v2/generar", "/materiales/cenefas/v2/informe",
                "/materiales/cenefas/v2/jobs", "/materiales/cenefas/v2/conocimiento")),
    EnPantalla("lucia", "el Convertidor", ("/materiales/convertidor",)),
    EnPantalla("lucia", "el Diccionario", ("/materiales/diccionario",)),
    EnPantalla("valentina", "Buscar precios", ("/precios",), pide_cambios=False),
    EnPantalla("valentina", "Listas de monitoreo", ("/precios/listas",)),
    EnPantalla("valentina", "Productos Tienda Inglesa", ("/precios/tienda-inglesa",)),
    EnPantalla("valentina", "Mi competencia", ("/mi-competencia",)),
    EnPantalla("valentina", "Finanzas", ("/facturacion",)),
    EnPantalla("valentina", "Cuentas de Finanzas", ("/facturacion/cuentas",)),
    EnPantalla("valentina", "Clientes VIP", ("/clientes-vip",)),
    EnPantalla("ramiro", "la Validación de Redes Sociales", ("/redes-sociales/validacion",)),
)

RUTAS: tuple[str, ...] = tuple(r for p in PANTALLAS for r in p.rutas)


def _enumerar(cosas: list[str]) -> str:
    """«a, b y c». Pura."""
    return cosas[0] if len(cosas) == 1 else ", ".join(cosas[:-1]) + " y " + cosas[-1]


def de(agente: str) -> str:
    """Las pantallas de uno, en una frase: «Buscar precios, Listas de monitoreo… y Clientes VIP». Pura."""
    return _enumerar([p.nombre for p in PANTALLAS if p.agente == agente])


def sin_pedidos_de_cambios() -> str:
    """Las pantallas donde el ayudante no anota pedidos de cambios: «Buscar precios». Pura."""
    return _enumerar([p.nombre for p in PANTALLAS if not p.pide_cambios])


def en_una_linea() -> str:
    """Quién atiende cada pantalla: «Lucía en Cenefas, …; Valentina en …; y Ramiro en …». Pura."""
    partes = [f"{nombre} en {de(clave)}" for clave, nombre in NOMBRES.items()]
    return "; ".join(partes[:-1]) + "; y " + partes[-1]
