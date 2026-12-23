"""La marca propia de Clientes VIP con el catálogo de comercial (etapa 6, tarjeta #16): lo que una carga dice «Sin
dato» se completa con el catálogo (vip_articulo_marca); lo que la carga sí dice, manda. La calidad dice la cobertura de la
venta VIP por artículo antes y después, y el catálogo entra en la huella de los meses. Datos INVENTADOS. Sin base.
"""
from __future__ import annotations

import asyncio
import gzip
import json

import vip_detalle_inventado as vi
from app.services.vip_resumenes import calculo
from app.services.vip_resumenes import plan as pl


def _correr(catalogo: dict[str, bool]):
    cargas = vi.cargas_de_prueba(vi.verdad())
    f = vi.FuenteEnMemoria(cargas, sin_dato_mp=(4,))
    f.catalogo_mp = catalogo
    p = pl.armar_plan(pl.cargas_de(f.filas_cargas()), f.indice(), {})
    r = asyncio.run(calculo.calcular(p, f, corrida=1, calculado="2026-12-22T10:00:00-03:00"))
    calidad = next(json.loads(gzip.decompress(d)) for c, _m, b, d, _h in r["filas"] if b == "calidad")
    informes = {c.split(":")[1]: json.loads(gzip.decompress(d)) for c, _m, b, d, _h in r["filas"] if b == "informe"}
    return calidad, informes


def _mp_de(inf, sku):
    """La marca propia de un artículo en «Los 15 y 15» del mes contra el año anterior (si aparece)."""
    for comp in (inf.get("comparaciones") or {}).values():
        arts = comp.get("articulos") or {}
        for fila in (arts.get("suman") or []) + (arts.get("restan") or []):
            x = dict(zip(arts["columnas"], fila))
            if x["sku"] == sku:
                return x["marca_propia"]
    return None


def test_el_catalogo_completa_lo_que_dice_sin_dato_y_no_pisa_lo_que_la_carga_dice():
    sin, inf_sin = _correr({})
    # El asado (555) y el pollo (556) vienen «Sin dato» en todas las cargas; el arroz (000123) es de marca propia en la
    # carga. El catálogo dice lo contrario del arroz: no lo pisa.
    con, inf_con = _correr({"555": True, "556": False, "000123": False})
    a, b = sin["marca_propia"], con["marca_propia"]
    assert a["mes"] == b["mes"] == "2026-03" and a["articulos_del_catalogo"] == 0 and b["articulos_del_catalogo"] == 3
    assert a["antes_pct"] == a["despues_pct"] == b["antes_pct"] < b["despues_pct"]
    assert b["completados"] >= 1 and a["completados"] == 0
    vistos = 0
    for mes, inf in inf_con.items():
        if _mp_de(inf, "000123") is not None:
            assert _mp_de(inf, "000123") == "Marca propia", mes
        if _mp_de(inf, "555") is not None:
            assert _mp_de(inf, "555") == "Marca propia" and _mp_de(inf_sin[mes], "555") == "Sin dato", mes
            vistos += 1
    assert vistos >= 1


def test_el_catalogo_entra_en_la_huella_de_los_meses():
    cargas = vi.cargas_de_prueba(vi.verdad())
    f = vi.FuenteEnMemoria(cargas)
    args = (pl.cargas_de(f.filas_cargas()), f.indice(), {})
    persona = pl.armar_plan(*args, extra=[["persona", "p"]])["huellas"]
    con = pl.armar_plan(*args, extra=[["persona", "p"], ["marca_propia", "m"]])["huellas"]
    otra = pl.armar_plan(*args, extra=[["persona", "p"], ["marca_propia", "n"]])["huellas"]
    assert all(persona[m] != con[m] != otra[m] for m in con)
