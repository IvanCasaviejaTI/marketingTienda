"""Lucía mira el Diccionario (Ivan, 15/12/2026: «el asistente de cada uno debe ser el que tiene la tarea»).

En /materiales/diccionario el botón de abajo a la derecha es Lucía (la de Cenefas y el Convertidor: el mismo
chat, con el contexto «diccionario», ver chat_cenefas.py). Para contestar qué hay y qué falta sin inventar,
busca en el catálogo con esta herramienta: las descripciones por código (Singulares, sku_descripciones) y los
grupos de varios códigos con un mismo cartel (Plurales, cenefa_grupos_unificados). Solo lee.

Se le ofrece a quien puede ver el Diccionario, con los mismos permisos que sus rutas GET (el Convertidor o el
Diccionario, ver routes/cenefas_convertidor.py): lo que ella encuentra es lo mismo que esa persona ve en la
pantalla.
"""
from __future__ import annotations

import re

from sqlalchemy import and_, func, or_, select

from app.core.alcance import URUGUAY
from app.core.externos import puede_alguno
from app.models.cenefa_grupo_unificado import CenefaGrupoUnificado
from app.models.sku_descripcion import SkuDescripcion
from app.models.user import User
from app.services.cenefas.convertidor import normalize_sku

# Los mismos de GET /descripciones y GET /grupos-unificados.
PERMISOS = ("cenefas.convertidor.view", "cenefas.diccionario")
MAX_ENTRADAS = 30   # las que se le muestran por búsqueda: contesta en prosa, no necesita la lista entera
MAX_GRUPOS = 15
MAX_CODIGOS = 50    # los que puede revisar de una vez («¿cuáles de estos faltan?»)
MAX_TEXTO = 100

HERRAMIENTA = {
    "name": "buscar_en_el_diccionario",
    "description": (
        "Busca en el Diccionario, el catálogo compartido de descripciones de cenefa: las de cada código "
        "(Singulares) y los grupos de varios códigos con un mismo cartel (Plurales). Usala para ver si un código ya "
        "tiene descripción y cómo está escrita, cuáles de una lista de códigos faltan, cómo se escribió un producto "
        "parecido, qué grupos tocan un código, o qué entradas siguen como vienen de gestión (todo en mayúscula). "
        "Sin nada, da los totales. Nunca digas que algo está o falta sin buscarlo. Solo lee: no guarda nada."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "buscar": {"type": "string",
                       "description": "Un código, o parte de una descripción o del nombre de un grupo"},
            "codigos": {"type": "array", "items": {"type": "string"},
                        "description": f"Varios códigos, para ver cuáles están y cuáles faltan (hasta {MAX_CODIGOS})"},
            "solo_en_mayuscula": {"type": "boolean",
                                  "description": "true para traer solo las que siguen escritas como vienen de gestión, "
                                                 "todo en mayúscula: las que hay que reescribir"},
        },
    },
}


def puede_verlo(usuario) -> bool:
    return usuario is not None and puede_alguno(usuario, PERMISOS)


def codigos_pedidos(crudos) -> list[str]:
    """Los códigos como los guarda el catálogo (normalize_sku), sin repetir y en el orden en que vinieron. Una
    lista pegada como texto («608094, 12345 77») se separa por comas, punto y coma o espacios. Pura."""
    if isinstance(crudos, (str, int, float)):
        crudos = [crudos]
    vistos: list[str] = []
    for crudo in crudos or []:
        partes = re.split(r"[\s,;]+", crudo) if isinstance(crudo, str) else [crudo]
        for parte in partes:
            codigo = normalize_sku(parte)
            if codigo and codigo not in vistos:
                vistos.append(codigo)
    return vistos[:MAX_CODIGOS]


def en_mayuscula(columna):
    """La descripción sigue como viene de gestión: tiene letras y ninguna en minúscula («AURICULAR PHILIPS
    INALAM. UPBEAT NEGRO»). Una de la casa siempre lleva alguna («Vino TIENDA INGLESA. Blanco. 500 ml»)."""
    return and_(func.upper(columna) == columna, func.lower(columna) != columna)


def filtros_singulares(texto: str, codigos: list[str], solo_en_mayuscula: bool) -> list:
    s = SkuDescripcion
    filtros = []
    if texto:
        like = f"%{texto}%"
        filtros.append(or_(s.sku.ilike(like), s.descripcion.ilike(like)))
    if codigos:
        filtros.append(s.sku.in_(codigos))
    if solo_en_mayuscula:
        filtros.append(en_mayuscula(s.descripcion))
    return filtros


def filtros_plurales(texto: str, codigos: list[str], solo_en_mayuscula: bool) -> list:
    g = CenefaGrupoUnificado
    filtros = []
    if texto:
        like = f"%{texto}%"
        filtros.append(or_(g.nombre.ilike(like), g.descripcion.ilike(like),
                           func.array_to_string(g.skus, " ").ilike(like)))
    if codigos:
        filtros.append(g.skus.overlap(codigos))
    if solo_en_mayuscula:
        filtros.append(en_mayuscula(g.descripcion))
    return filtros


def entrada(fila, quien: str | None) -> dict:
    """Una descripción singular como la lee Lucía: el código, el texto, cuándo se tocó (en Montevideo) y quién. Pura."""
    cuando = fila.updated_at.astimezone(URUGUAY).date().isoformat() if fila.updated_at else None
    return {"codigo": fila.sku, "descripcion": fila.descripcion, "actualizada": cuando, "quien": quien}


def grupo(fila) -> dict:
    return {"nombre": fila.nombre, "descripcion": fila.descripcion, "codigos": list(fila.skus or [])}


def mostrando(vistos: int, total: int) -> str:
    return "todas" if vistos >= total else f"las primeras {vistos} de {total}"


async def buscar(db, buscar: str | None = None, codigos=None, solo_en_mayuscula: bool = False) -> dict:
    """Lo que hay en el Diccionario para eso. Sin nada para buscar, los totales (y cuántas siguen en mayúscula)."""
    texto = " ".join(str(buscar or "").split())[:MAX_TEXTO]
    pedidos = codigos_pedidos(codigos)
    solo_en_mayuscula = bool(solo_en_mayuscula)
    s, g = SkuDescripcion, CenefaGrupoUnificado

    if not (texto or pedidos or solo_en_mayuscula):
        return {
            "singulares": (await db.execute(select(func.count()).select_from(s))).scalar_one(),
            "plurales": (await db.execute(select(func.count()).select_from(g))).scalar_one(),
            "singulares_en_mayuscula": (await db.execute(
                select(func.count()).select_from(s).where(en_mayuscula(s.descripcion)))).scalar_one(),
            "nota": "Son los totales. Para ver entradas, buscá un código, un texto o pedí las que siguen en mayúscula.",
        }

    fs = filtros_singulares(texto, pedidos, solo_en_mayuscula)
    total = (await db.execute(select(func.count()).select_from(s).where(*fs))).scalar_one()
    tope = max(MAX_ENTRADAS, len(pedidos))
    filas = (await db.execute(
        select(s, User.full_name).outerjoin(User, User.id == s.updated_by_id).where(*fs)
        .order_by(s.descripcion).limit(tope)
    )).all()
    resultado: dict = {
        "buscado": texto or None,
        "singulares": {"encontradas": total, "mostrando": mostrando(len(filas), total),
                       "entradas": [entrada(f, quien) for f, quien in filas]},
    }

    fg = filtros_plurales(texto, pedidos, solo_en_mayuscula)
    total_g = (await db.execute(select(func.count()).select_from(g).where(*fg))).scalar_one()
    grupos = (await db.execute(select(g).where(*fg).order_by(g.nombre).limit(MAX_GRUPOS))).scalars().all()
    resultado["plurales"] = {"encontrados": total_g, "mostrando": mostrando(len(grupos), total_g),
                             "grupos": [grupo(x) for x in grupos]}

    if pedidos:
        # Contra TODOS los que están, no solo los que se listan.
        estan = set((await db.execute(select(s.sku).where(s.sku.in_(pedidos)))).scalars().all())
        resultado["codigos_sin_descripcion"] = [c for c in pedidos if c not in estan]
    return resultado
