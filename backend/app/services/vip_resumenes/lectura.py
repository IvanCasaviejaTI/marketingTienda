"""Lo que la API sirve de la etapa 2 de Clientes VIP: lo que dejó guardado el trabajo (vip_resumen). Solo la
biblioteca estándar (gzip, json, array): la API no importa numpy y no calcula.

- El informe del mes se sirve tal cual se guardó (ya en gzip).
- Bajar a artículo (`articulos`) y «Dónde compraron» por producto (`donde`) se arman a pedido con los cortes de
  cada mes: de cada corte se leen solo las ranuras (subcategorías) pedidas. Milisegundos.

El corte de un mes (int32, little-endian, en gzip): [FORMATO=1, ranuras, n, banderas], [comienzos: ranuras+1] y
después n de cada uno: [diferencia del código], [venta], [compras], [unidades × 100] y, si el bit 0 de las
banderas lo dice, [clientes] (−1 = sin dato). La ranura de cada artículo es su subcategoría de ESE mes (la del
diccionario; la última es «sin catálogo»). Dentro de cada ranura los códigos van ordenados y se guarda la
diferencia con el anterior (el primero de cada ranura va entero).
"""
from __future__ import annotations

import calendar
import gzip
import json
import sys
from array import array
from datetime import date
from itertools import accumulate

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.services.clientes_vip_reglas import nombre_mes, sumar_meses
from app.services.vip_resumenes import reglas

TOP = reglas.TOP_ARTICULOS


class NoEsta(Exception):
    """La clave pedida (categoría o subcategoría) no existe: 404."""


def _mes(d: date) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _dias(d: date) -> int:
    return calendar.monthrange(d.year, d.month)[1]


def leer_corte(blob: bytes, ranuras: list[int] | None = None) -> dict[int, tuple[int, int, float, int]]:
    """código de artículo → (venta, compras, unidades, ranura) de un mes, de las `ranuras` pedidas (todas si
    None)."""
    a = array("i")
    a.frombytes(gzip.decompress(blob))
    if sys.byteorder != "little":  # pragma: no cover
        a.byteswap()
    formato, n_ranuras, n, banderas = a[0], a[1], a[2], a[3]
    if formato != 1:
        raise ValueError(f"formato de corte desconocido: {formato}")
    comienzos = a[4:4 + n_ranuras + 1]
    base = 4 + n_ranuras + 1
    salida = {}
    for s in (range(n_ranuras) if ranuras is None else ranuras):
        if s < 0 or s >= n_ranuras:
            continue
        i0, i1 = comienzos[s], comienzos[s + 1]
        if i0 == i1:
            continue
        cods = accumulate(a[base + i0:base + i1])
        ven = a[base + n + i0:base + n + i1]
        com = a[base + 2 * n + i0:base + 2 * n + i1]
        uni = a[base + 3 * n + i0:base + 3 * n + i1]
        for c, v, t, u in zip(cods, ven, com, uni):
            salida[c] = (v, t, u / 100, s)
    del banderas
    return salida


async def informe_guardado(db: AsyncSession, mes: date):
    """(datos gzip, huella, versión) del informe del mes, o None."""
    fila = (await db.execute(text("SELECT datos, huella, version FROM vip_resumen WHERE clave = :c"),
                             {"c": f"informe:{_mes(mes)}"})).first()
    return None if fila is None else (bytes(fila[0]), fila[1], int(fila[2]))


async def _traer(db: AsyncSession, claves: list[str]) -> dict[str, bytes]:
    """Varias filas en UNA consulta: así se ve todo de la misma corrida."""
    filas = (await db.execute(text("SELECT clave, datos FROM vip_resumen WHERE clave = ANY(:c)"), {"c": claves})).all()
    return {c: bytes(d) for c, d in filas}


def _json(blob: bytes | None):
    return None if blob is None else json.loads(gzip.decompress(blob))


def _claves(dic: dict, categoria: str, subcategoria: str | None) -> tuple[int, dict, list[int], dict | None]:
    cats = {c[0]: i for i, c in enumerate(dic["categorias"])}
    if categoria not in cats:
        raise NoEsta("Esa categoría no está en los datos")
    k = cats[categoria]
    subs = [i for i, s in enumerate(dic["subcategorias"]) if s[0] == k]
    sub = None
    if subcategoria is not None:
        elegida = [i for i in subs if dic["subcategorias"][i][1] == subcategoria]
        if not elegida:
            raise NoEsta("Esa subcategoría no está en los datos")
        subs = elegida
        s = dic["subcategorias"][elegida[0]]
        sub = {"clave": s[1], "nombre": s[2]}
    cat = {"clave": categoria, "nombre": dic["categorias"][k][1]}
    return k, cat, subs, sub


async def articulos(db: AsyncSession, mes: date, contra: str, categoria: str, subcategoria: str | None,
                    cuantos: int = TOP) -> dict:
    """Los artículos de una subcategoría (o de toda una categoría) que más sumaron y más restaron contra el mes
    anterior o el mismo mes del año anterior, y el resto junto. La suma da exacto el aporte de la subcategoría
    del informe (la «estimada»: la venta de producto_mes, de todos los VIP del archivo)."""
    comp = sumar_meses(mes, -1 if contra == "mes_anterior" else -12)
    datos = await _traer(db, ["diccionario", f"articulos:{_mes(mes)}", f"articulos:{_mes(comp)}",
                              f"catalogo:{categoria}"])
    dic = _json(datos.get("diccionario"))
    if dic is None:
        return {"disponible": False, "motivo": "Los productos todavía se están armando."}
    k, cat, subs, sub = _claves(dic, categoria, subcategoria)
    t, c = datos.get(f"articulos:{_mes(mes)}"), datos.get(f"articulos:{_mes(comp)}")
    if not t or not c:
        falta = mes if not t else comp
        return {"disponible": False, "motivo": f"No hay artículos de {nombre_mes(falta)}: ese mes se cargó sin código "
                                               f"de artículo o es de hace más de {reglas.RETENCION_CORTES} meses."}
    catalogo = {f[0]: f for f in (_json(datos.get(f"catalogo:{categoria}")) or [])}
    # Los cortes enteros (unos milisegundos): para saber si un artículo estaba en otra subcategoría el otro mes.
    todo_t, todo_c = leer_corte(t), leer_corte(c)
    pedidas = set(subs)
    vt = {cod: x for cod, x in todo_t.items() if x[3] in pedidas}
    vc = {cod: x for cod, x in todo_c.items() if x[3] in pedidas}
    f = _dias(mes) / _dias(comp)
    meses = dic.get("meses", {})
    vt_total = (meses.get(_mes(comp)) or {}).get("venta_total")
    base = round(f * vt_total) if vt_total else None
    nombre_sub = {i: dic["subcategorias"][i][2] for i in subs}
    filas = []
    for cod in set(vt) | set(vc):
        a, b = vt.get(cod, (0, 0, 0.0, None)), vc.get(cod, (0, 0, 0.0, None))
        b_aj = round(f * b[0])
        aporte = a[0] - b_aj
        x = catalogo.get(cod) or [cod, "", "", "", "Sin dato"]
        s_t = todo_t[cod][3] if cod in todo_t else None
        s_c = todo_c[cod][3] if cod in todo_c else None
        filas.append([x[1], x[2], x[3], x[4], nombre_sub.get(a[3] if a[3] is not None else b[3], ""), a[0], b[0],
                      b_aj, aporte, round(100 * aporte / base, 3) if base else None, a[1], b[1],
                      bool(s_t is not None and s_c is not None and s_t != s_c)])
    filas.sort(key=lambda r: (r[8], r[0]))
    restan = [r for r in filas[:cuantos] if r[8] < 0]
    suman = [r for r in sorted(filas, key=lambda r: (-r[8], r[0]))[:cuantos] if r[8] > 0]
    usados = {r[0] for r in suman + restan}
    resto = [r for r in filas if r[0] not in usados]

    def total(rs):
        return {"articulos": len(rs), "venta": sum(r[5] for r in rs), "venta_comp_por_dia": sum(r[7] for r in rs),
                "aporte": sum(r[8] for r in rs)}
    return {"disponible": True, "mes": _mes(mes), "comparacion": _mes(comp), "factor_dias": round(f, 4),
            "fuente": "Todos los VIP del archivo (por artículo no hay cliente).",
            "categoria": cat, "subcategoria": sub, "base_puntos": base,
            "columnas": ["sku", "producto", "marca", "marca_propia", "subcategoria", "venta", "venta_comp",
                         "venta_comp_por_dia", "aporte", "puntos", "compras", "compras_comp", "reclasificado"],
            "suman": suman, "restan": restan, "resto": total(resto), "total": total(filas)}


async def donde(db: AsyncSession, mes: date, categoria: str, subcategoria: str) -> dict:
    """«Dónde compraron» por producto: los artículos de una subcategoría con la venta del mes, su parte en la
    subcategoría, las compras y las unidades del mes, la venta de los 3 meses hasta este y la de los 3 de antes
    (solo con las ventanas enteras) y la variación por día."""
    meses = [sumar_meses(mes, -j) for j in range(6)]
    datos = await _traer(db, ["diccionario", f"catalogo:{categoria}"] + [f"articulos:{_mes(m)}" for m in meses])
    dic = _json(datos.get("diccionario"))
    if dic is None:
        return {"disponible": False, "motivo": "Los productos todavía se están armando."}
    _k, cat, subs, sub = _claves(dic, categoria, subcategoria)
    t = datos.get(f"articulos:{_mes(mes)}")
    if not t:
        return {"disponible": False, "motivo": f"No hay artículos de {nombre_mes(mes)}."}
    cortes = {m: leer_corte(datos[f"articulos:{_mes(m)}"], subs) if f"articulos:{_mes(m)}" in datos else None
              for m in meses}
    hay3 = all(cortes[m] is not None for m in meses[:3])
    hay3a = all(cortes[m] is not None for m in meses[3:])
    dias3 = sum(_dias(m) for m in meses[:3])
    dias3a = sum(_dias(m) for m in meses[3:])
    catalogo = {f[0]: f for f in (_json(datos.get(f"catalogo:{categoria}")) or [])}
    cods = set(cortes[mes])
    if hay3:
        cods |= {c for m in meses[:3] for c in cortes[m]}
    venta_sub = sum(x[0] for x in cortes[mes].values())
    filas = []
    for cod in cods:
        v, tk, u, _s = cortes[mes].get(cod, (0, 0, 0.0, None))
        v3 = sum(cortes[m].get(cod, (0,))[0] for m in meses[:3]) if hay3 else None
        v3a = sum(cortes[m].get(cod, (0,))[0] for m in meses[3:]) if hay3a else None
        # Solo con base positiva (como la subcategoría en el informe y la etapa 1, `variacion_por_dia`): con las
        # devoluciones, los 3 meses de antes pueden dar 0 o menos, y ahí un porcentaje no dice nada.
        contra = round(100 * ((v3 / dias3) / (v3a / dias3a) - 1), 1) if v3 is not None and v3a is not None and v3a > 0 \
            else None
        x = catalogo.get(cod) or [cod, "", "", "", "Sin dato"]
        filas.append([x[1], x[2], x[3], x[4], v, round(100 * v / venta_sub, 1) if venta_sub > 0 else None, tk,
                      round(u, 2), v3, v3a, contra])
    filas.sort(key=lambda r: (-r[4], -(r[8] or 0), r[0]))
    resto = filas[reglas.TOP_DONDE:]
    motivo = None
    if not (hay3 and hay3a):
        motivo = "Sin los 3 meses enteros con código de artículo, la ventana no se suma (no se muestra una ventana a medias)."
    return {"disponible": True, "mes": _mes(mes), "categoria": cat, "subcategoria": sub,
            "ventanas": {"3m": hay3, "3m_antes": hay3a}, "motivo_ventanas": motivo,
            "columnas": ["sku", "producto", "marca", "marca_propia", "venta_mes", "parte", "compras_mes", "unidades_mes",
                         "venta_3m", "venta_3m_antes", "contra_3m_antes"],
            "filas": filas[:reglas.TOP_DONDE],
            "resto": {"articulos": len(resto), "venta_mes": sum(r[4] for r in resto)}}
