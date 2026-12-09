"""La ficha: el número propio de cada cadena para cada SKU de Tienda Inglesa
(Ivan, 07/12/2026; ver app/models/ficha_cadena.py).

«Cada cadena tiene su propia forma de encontrar sus productos, entonces
relacionar eso después con el número de listado de referencia». Con la ficha:

- Buscar gemelos busca primero, en cada cadena, por su número (relacionados.
  buscar_gemelos) y Relacionar con Tienda va directo al SKU (ti_para,
  relacionar_lista).
- Productos Tienda Inglesa muestra, de cada producto, su número en cada
  cadena, y se baja entera en Excel (como la planilla de pricing).

La llenan la corrida masiva (propuestas.jsonl, cargado desde la pestaña
Relacionadas) y lo que guarda la gente (relacionados.guardar_relacion). Lo que
confirmó una persona no lo pisa una corrida; lo «para revisar» no pisa nada
confirmado.
"""
from __future__ import annotations

import io
from collections import defaultdict

from sqlalchemy import Float, String, bindparam, case, func, select
from sqlalchemy.dialects.postgresql import ARRAY, insert

from app.models.ficha_cadena import FichaCadena

MIEMBROS_DE_GDU = ("Disco", "Devoto", "Geant")
# Las columnas de la ficha, en el orden de la planilla de pricing; las demás
# cadenas van después, si alguna vez aparecen.
GRUPOS = ["GDU", "Ta-Ta", "ElDorado", "FarmaShop", "Pigalle", "LOi", "Electrohogar", "CoverCompany",
          "Farmacity", "SanRoque", "ElClon", "Mosca", "Divino"]
TITULO_GRUPO = {"GDU": "GDU (Disco, Devoto, Géant)", "ElDorado": "El Dorado",
                "SanRoque": "San Roque", "ElClon": "El Clon"}

# Cómo se confirmó, de más a menos firme. Una fila nueva reemplaza a la que
# había si es igual o más firme (así una corrida nueva corrige a la vieja,
# pero no a una persona).
RANGO = {"persona": 3, "ia": 2, "foto": 2, "codigo": 2, "revisar": 1, "parecido": 1}
CONFIRMADA_DESDE = 2   # desde acá se usa para buscar y relacionar sin preguntar
COMO_SE_CONFIRMO = {
    "persona": "Lo confirmó una persona", "ia": "Doña Tina con las fotos",
    "foto": "Mismo código y misma foto", "codigo": "Mismo código de barras",
    "revisar": "Para revisar", "parecido": "Por parecido (sin confirmar)",
}
LOTE = 1000   # filas por INSERT
_COLUMNAS = ("ti_sku", "grupo", "codigo", "nombre", "url", "barcode", "como", "coincidencia")


def grupo_de(tienda: str) -> str:
    """GDU es un solo catálogo (y un solo número) para Disco, Devoto y Géant."""
    return "GDU" if tienda in MIEMBROS_DE_GDU else tienda


def tiendas_de(grupo: str) -> tuple[str, ...]:
    return MIEMBROS_DE_GDU if grupo == "GDU" else (grupo,)


def _corto(texto, largo: int) -> str | None:
    texto = str(texto).strip() if texto is not None else ""
    return texto[:largo] or None


def fila_de(ti_sku: str, p: dict, como: str | None) -> dict | None:
    """La fila de la ficha para un producto de otra cadena (como lo guarda
    una lista: tienda, sku, nombre, url, barcode). None si no tiene número
    o no se sabe cómo se confirmó."""
    codigo = _corto(p.get("sku"), 120)
    if not codigo or not p.get("tienda") or como not in RANGO:
        return None
    return {
        "ti_sku": str(ti_sku).strip()[:40], "grupo": grupo_de(str(p["tienda"]))[:50], "codigo": codigo,
        "nombre": _corto(p.get("nombre"), 300) or codigo, "url": _corto(p.get("url"), 500),
        "barcode": _corto(p.get("barcode"), 40), "como": como,
        "coincidencia": p.get("coincidencia") if isinstance(p.get("coincidencia"), (int, float)) else None,
    }


def _rango(columna):
    return case(RANGO, value=columna, else_=0)


async def anotar(db, filas: list[dict]) -> int:
    """Guarda las filas (fila_de) en la ficha: una por SKU y cadena. Si ya
    había una, la reemplaza solo si la nueva es igual o más firme (RANGO).
    Devuelve cuántas filas se mandaron."""
    unicas: dict[tuple[str, str], dict] = {}
    for f in filas:
        if not f:
            continue
        clave = (f["ti_sku"], f["grupo"])
        if clave not in unicas or RANGO[f["como"]] > RANGO[unicas[clave]["como"]]:
            unicas[clave] = f
    valores = list(unicas.values())
    for desde in range(0, len(valores), LOTE):
        # Columna por columna (unnest): armar un VALUES de mil filas le
        # llevaba a Python 0,5 s por cada 1.500 filas; así, casi nada (la
        # carga del archivo de relaciones, 09/12/2026).
        tanda = valores[desde:desde + LOTE]
        origen = func.unnest(*(
            bindparam(None, [f[c] for f in tanda], type_=ARRAY(Float if c == "coincidencia" else String))
            for c in _COLUMNAS
        )).table_valued(*_COLUMNAS).render_derived()
        sentencia = insert(FichaCadena).from_select(_COLUMNAS, select(*(origen.c[c] for c in _COLUMNAS)))
        nuevo = sentencia.excluded
        await db.execute(sentencia.on_conflict_do_update(
            constraint="uq_fichas_cadenas_sku_grupo",
            set_={"codigo": nuevo.codigo, "nombre": nuevo.nombre, "url": nuevo.url, "barcode": nuevo.barcode,
                  "como": nuevo.como, "coincidencia": nuevo.coincidencia, "actualizado_at": func.now()},
            where=_rango(nuevo.como) >= _rango(FichaCadena.como),
        ))
    return len(valores)


def filas_de_propuestas(por_sku: dict[str, list[dict]]) -> list[dict]:
    """Las filas de la ficha de las propuestas de la corrida masiva
    (relacionados.propuestas_por_producto)."""
    return [f for sku, productos in por_sku.items() for p in productos if (f := fila_de(sku, p, p.get("como")))]


def como_json(f: FichaCadena) -> dict:
    return {
        "grupo": f.grupo, "tiendas": list(tiendas_de(f.grupo)), "codigo": f.codigo, "nombre": f.nombre,
        "url": f.url, "barcode": f.barcode, "como": f.como, "confirmada": RANGO.get(f.como, 0) >= CONFIRMADA_DESDE,
        "coincidencia": f.coincidencia,
        "actualizado_at": f.actualizado_at.isoformat() if f.actualizado_at else None,
    }


def _orden(grupo: str) -> tuple[int, str]:
    return (GRUPOS.index(grupo) if grupo in GRUPOS else len(GRUPOS), grupo)


async def de_skus(db, skus: list[str]) -> dict[str, list[FichaCadena]]:
    """La ficha de cada SKU de Tienda, por cadena en el orden de GRUPOS."""
    if not skus:
        return {}
    filas = (await db.execute(select(FichaCadena).where(FichaCadena.ti_sku.in_(list(set(skus)))))).scalars().all()
    salida: dict[str, list[FichaCadena]] = defaultdict(list)
    for f in sorted(filas, key=lambda f: _orden(f.grupo)):
        salida[f.ti_sku].append(f)
    return dict(salida)


def _la_que_vale(filas: list[FichaCadena]) -> FichaCadena | None:
    """De las filas con el mismo número de una cadena, la confirmada. Si dos
    SKU de Tienda dicen ser ese producto (pasa con los packs), solo vale si
    una es más firme que la otra."""
    confirmadas = sorted((f for f in filas if RANGO.get(f.como, 0) >= CONFIRMADA_DESDE),
                         key=lambda f: -RANGO[f.como])
    if not confirmadas or (len(confirmadas) > 1 and RANGO[confirmadas[0].como] == RANGO[confirmadas[1].como]):
        return None
    return confirmadas[0]


async def skus_de(db, productos: list[tuple[str, str | None]]) -> dict[tuple[str, str], FichaCadena]:
    """{(tienda, número en la cadena): fila confirmada} de los productos de
    otras cadenas que están en la ficha: con ella se sabe directo cuál es el
    de Tienda Inglesa."""
    pares = {(t, c) for t, codigo in productos if t and (c := _corto(codigo, 120))}
    if not pares:
        return {}
    filas = (await db.execute(select(FichaCadena).where(
        FichaCadena.grupo.in_({grupo_de(t) for t, _ in pares}), FichaCadena.codigo.in_({c for _, c in pares}),
    ))).scalars().all()
    por_codigo: dict[tuple[str, str], list[FichaCadena]] = defaultdict(list)
    for f in filas:
        por_codigo[(f.grupo, f.codigo)].append(f)
    salida = {}
    for t, c in pares:
        f = _la_que_vale(por_codigo.get((grupo_de(t), c), []))
        if f:
            salida[(t, c)] = f
    return salida


async def sku_de(db, tienda: str, codigo: str | None) -> FichaCadena | None:
    """La fila confirmada del producto `codigo` de `tienda`, si está en la ficha."""
    return (await skus_de(db, [(tienda, codigo)])).get((tienda, _corto(codigo, 120) or ""))


async def resumen(db) -> dict:
    """Cuántos SKU tienen ficha y cuántos por cadena y por cómo se confirmó."""
    por = (await db.execute(
        select(FichaCadena.grupo, FichaCadena.como, func.count()).group_by(FichaCadena.grupo, FichaCadena.como)
    )).all()
    skus = (await db.execute(select(func.count(func.distinct(FichaCadena.ti_sku))))).scalar_one()
    por_grupo: dict[str, dict] = {}
    for grupo, como, n in por:
        g = por_grupo.setdefault(grupo, {"grupo": grupo, "total": 0, "por_como": {}})
        g["total"] += n
        g["por_como"][como] = n
    return {"skus": skus, "cadenas": sorted(por_grupo.values(), key=lambda g: _orden(g["grupo"]))}


async def excel(db, nombres: dict[str, tuple[str, str | None]]) -> bytes:
    """La ficha entera en Excel, como la planilla de pricing: «Ficha» (SKU,
    producto, código de barras y el número de cada cadena) y «Detalle» (una
    fila por SKU y cadena, con el nombre en la cadena, cómo se confirmó y el
    link). `nombres`: {sku: (nombre, código de barras)} del catálogo de
    Tienda. Se escribe de a una fila (openpyxl en modo solo escritura): la
    ficha entera puede tener cien mil."""
    from openpyxl import Workbook
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.styles import Font

    grupos = {g for (g,) in (await db.execute(select(FichaCadena.grupo).distinct())).all()}
    columnas = sorted(grupos, key=_orden)
    libro = Workbook(write_only=True)
    hoja = libro.create_sheet("Ficha")
    detalle = libro.create_sheet("Detalle")

    def titulo(h, textos):
        celdas = []
        for t in textos:
            c = WriteOnlyCell(h, value=t)
            c.font = Font(bold=True)
            celdas.append(c)
        h.append(celdas)

    for h in (hoja, detalle):
        h.freeze_panes = "A2"
    titulo(hoja, ["SKU Tienda Inglesa", "Producto", "Código de barras"] + [TITULO_GRUPO.get(g, g) for g in columnas])
    titulo(detalle, ["SKU Tienda Inglesa", "Producto", "Cadena", "Número en la cadena", "Nombre en la cadena",
                     "Código de barras", "Cómo se confirmó", "Coincidencia", "Link"])
    consulta = (select(FichaCadena.ti_sku, FichaCadena.grupo, FichaCadena.codigo, FichaCadena.nombre,
                       FichaCadena.barcode, FichaCadena.como, FichaCadena.coincidencia, FichaCadena.url)
                .order_by(func.length(FichaCadena.ti_sku), FichaCadena.ti_sku))
    actual, de_actual = None, {}

    def cerrar():
        if actual is None:
            return
        nombre, gtin = nombres.get(actual, ("", None))
        hoja.append([actual, nombre, gtin or ""] + [de_actual.get(g, "") for g in columnas])

    for sku, grupo, codigo, nombre_cadena, barcode, como, coincidencia, url in (await db.execute(consulta)).all():
        if sku != actual:
            cerrar()
            actual, de_actual = sku, {}
        de_actual[grupo] = codigo
        detalle.append([sku, nombres.get(sku, ("", None))[0], TITULO_GRUPO.get(grupo, grupo), codigo, nombre_cadena,
                        barcode or "", COMO_SE_CONFIRMO.get(como, como), coincidencia, url or ""])
    cerrar()
    salida = io.BytesIO()
    libro.save(salida)
    return salida.getvalue()
