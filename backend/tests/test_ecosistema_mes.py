"""Ecosistema conectado, etapa 1: «El mes» (app/services/ecosistema_mes.py y GET /ecosistema/mes).

Las de arriba son puras (las fechas, las categorías normalizadas, cada fuente vuelta eventos, quién ve qué y la lectura
de las campañas del Storage); las de abajo, con la API y una base de verdad (TEST_DATABASE_URL; sin eso se saltean),
adentro de una transacción que se deshace: un mes de 2031 con eventos de cada fuente y los permisos por fuente. Todos
los datos son INVENTADOS (acciones, campañas, precios y grupos que no existen).
"""
from __future__ import annotations

import json
import os
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import campanas_competencia as cc
from app.services import ecosistema_mes as em

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from app.models.calendario import CalendarioBarra, CalendarioPieza
    from app.models.clientes_vip import VipAccion, VipAccionResultado
    from app.models.relacion import Relacion
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem
    from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
    from test_tablero_agencia_api import Cliente, _persona, correr

MARZO = date(2031, 3, 1)


@pytest.fixture(autouse=True)
def _sin_lo_guardado():
    em.olvidar()
    yield
    em.olvidar()


def _usuario(permisos=(), **extra):
    base = {"permissions": list(permisos), "is_superuser": False, "es_externo": False, "mundos": ["tienda_inglesa"],
            "calendario_alcance": "todo", "id": 1}
    return SimpleNamespace(**{**base, **extra})


# ---------------------------------------------------------------------------
# Las fechas y las categorías
# ---------------------------------------------------------------------------

def test_el_mes_va_como_anio_y_mes():
    assert em.leer_mes("2026-11") == date(2026, 11, 1)
    assert em.leer_mes(" 2031-03 ") == MARZO
    for malo in ("", None, "2026-13", "2026-1", "11-2026", "2026/11", "1999-12", "2026-11-01"):
        with pytest.raises(em.MesInvalido):
            em.leer_mes(malo)


def test_el_recorte_al_mes_y_si_empieza_antes_o_sigue_despues():
    assert em.recorte(date(2031, 2, 20), date(2031, 3, 5), MARZO) == (MARZO, date(2031, 3, 5))
    assert em.recorte(date(2031, 3, 28), date(2031, 4, 2), MARZO) == (date(2031, 3, 28), date(2031, 3, 31))
    assert em.recorte(date(2031, 4, 1), date(2031, 4, 2), MARZO) is None
    # Las fechas al revés: de un solo día.
    assert em.recorte(date(2031, 3, 9), date(2031, 3, 2), MARZO) == (date(2031, 3, 9), date(2031, 3, 9))
    e = em.evento(fuente="calendario", id_="x", mes=MARZO, desde=date(2031, 2, 20), hasta=date(2031, 4, 2),
                  titulo="  Mega   evento ", tipo="MEGA EVENTO")
    assert (e["desde"], e["hasta"], e["empieza_antes"], e["sigue_despues"]) == ("2031-03-01", "2031-03-31", True, True)
    assert (e["inicio"], e["fin"], e["titulo"]) == ("2031-02-20", "2031-04-02", "Mega evento")
    # Sin productos: la lista vacía (la pantalla dice «sin productos»), nada inventado.
    assert e["productos"] == [] and e["productos_total"] == 0 and e["categorias"] == [] and e["categorias_por"] is None


def test_las_categorias_quedan_normalizadas_para_cruzar_con_clientes_vip():
    legibles, claves = em.categorias_de(["Almacén", "Bebidas"], ["Almacén > Galletas", "Bebidas > Vinos"])
    assert legibles == ["Almacén", "Bebidas", "Almacén > Galletas", "Bebidas > Vinos"]
    # La clave es la de Clientes VIP (clientes_vip_eventos.normal): mayúsculas, sin tildes; la subsección suma su sección.
    assert claves == ["ALMACEN", "BEBIDAS", "ALMACEN > GALLETAS", "BEBIDAS > VINOS"]
    assert em.categorias_de([], []) == ([], [])
    assert em.categorias_de(["Perfumería", "Perfumería", ""], []) == (["Perfumería"], ["PERFUMERIA"])


def test_la_seccion_que_nombra_una_accion():
    assert em.secciones_del_nombre("FyV 30%") == (["Frescos"], "el nombre")
    assert em.secciones_del_nombre("F y V 25% + 10% CCC") == (["Frescos"], "el nombre")
    assert em.secciones_del_nombre("ROMPE PRECIOS LIMPIEZA +15% SCOTIA") == (["Limpieza"], "el nombre")
    assert em.secciones_del_nombre("Vinos y espumantes hasta 25%") == (["Bebidas"], "el nombre")
    assert em.secciones_del_nombre("Día del niño: juguetes 2x1") == (["Juguetería"], "el nombre")
    assert em.secciones_del_nombre("20% en toda la tienda") == (["General"], "toda la tienda")
    # Lo amplio (un mailing, un catálogo, el rompe precios del finde) no es de una sección aunque la nombre.
    assert em.secciones_del_nombre("Mailing bebidas 16 páginas") == ([], None)
    assert em.secciones_del_nombre("RPFDS carnes") == ([], None)
    # Sin palabras claras, o con más de dos secciones: ninguna (no se adivina).
    assert em.secciones_del_nombre("MEGA EVENTO NAVIDAD hasta 40%") == ([], None)
    assert em.secciones_del_nombre("Carnes, vinos, limpieza y perfumería") == ([], None)
    assert em.secciones_del_nombre("") == ([], None)


# ---------------------------------------------------------------------------
# Cada fuente, vuelta eventos
# ---------------------------------------------------------------------------

def _barra(**x):
    base = {"id": "br-1", "seccion": "comercial", "banda": "MEGA EVENTO", "nombre": "Aniversario FyV 30% + 10% CCC",
            "desde": date(2031, 3, 2), "hasta": date(2031, 3, 8), "formato": None, "hora": None}
    return {**base, **x}


def test_una_accion_del_calendario_con_el_canal_de_sus_piezas():
    e = em.evento_del_calendario(_barra(), ["email", "web-home", "email", "fisico"], MARZO)
    assert e["id"] == "calendario:br-1" and e["fuente"] == "calendario" and e["tipo"] == "MEGA EVENTO"
    assert e["canales"] == ["web-home", "fisico", "email"]          # en el orden fijo, sin repetir
    assert e["descuento"] == "30% +10% CCC" and e["categorias"] == ["Frescos"] and e["claves_categoria"] == ["FRESCOS"]
    assert e["numeros"] == {"seccion": "comercial", "piezas": 4} and e["productos"] == []
    # Sin piezas: sin canal (no se inventa).
    assert em.evento_del_calendario(_barra(), [], MARZO)["canales"] == []
    # Retail Media, el header y un envío suelto llevan el suyo.
    rm = em.evento_del_calendario(_barra(seccion="retail", banda="CARRUSEL", nombre="Coca-Cola"), [], MARZO)
    assert rm["tipo"] == "Retail Media · CARRUSEL" and rm["canales"] == ["retail-media"]
    assert em.evento_del_calendario(_barra(seccion="header", banda="pos-3"), [], MARZO)["canales"] == ["web-home"]
    envio = em.evento_del_calendario(_barra(seccion="envio", banda="whatsapp", formato="Recordatorio", hora="10:30",
                                            desde=date(2031, 3, 5), hasta=date(2031, 3, 5)), [], MARZO)
    assert envio["tipo"] == "Envío suelto · Recordatorio" and envio["canales"] == ["whatsapp"]
    assert envio["detalle"] == "Sale a las 10:30"
    # Fuera del mes, nada.
    assert em.evento_del_calendario(_barra(desde=date(2031, 4, 1), hasta=date(2031, 4, 3)), [], MARZO) is None


def _promo(clave, **x):
    base = {"clave": clave, "cadena": "Disco", "promo": "[Banner] Bebidas 2x1", "origen": "Banner de portada",
            "tipo": "", "desde": None, "hasta": None, "posicion": "Carrusel principal 1/6", "medio_condicion": "",
            "dias": "", "fuente": "https://www.disco.com.uy", "link": "https://www.disco.com.uy/bebidas",
            "imagen_hash": "", "productos": [], "productos_total": 0}
    return {**base, **x}


def test_una_campana_de_la_competencia_queda_compacta_con_su_seccion_y_su_fuerza():
    productos = [{"nombre": f"Refresco {i} 2 L", "marca": "Cola", "moneda": "$", "precio": 99 + i, "precio_antes": 150}
                 for i in range(5)]
    f = em.fila_compacta(_promo("a1", productos=productos, productos_total=40, promo="[Banner] " + "x" * 400),
                         {"a1": {"secciones": ["Bebidas"], "subsecciones": ["Bebidas > Refrescos"], "fuente": "productos"}},
                         {}, lambda fila: (3, ["carrusel principal, lugar 1"]))
    assert f["clave"] == "a1" and f["cadena"] == "Disco" and len(f["promo"]) == em.LARGO_PROMO
    assert not f["promo"].startswith("[Banner]")
    assert f["productos"] == [{"nombre": "Refresco 0 2 L", "nota": "$ 150 → $ 99"}, {"nombre": "Refresco 1 2 L", "nota": "$ 150 → $ 100"},
                              {"nombre": "Refresco 2 2 L", "nota": "$ 150 → $ 101"}]
    assert f["productos_total"] == 40 and f["link"] == "https://www.disco.com.uy/bebidas"
    assert (f["secciones"], f["subsecciones"], f["seccion_por"]) == (["Bebidas"], ["Bebidas > Refrescos"], "productos")
    assert f["fuerza"] == {"nivel": "media", "puntos": 3, "por_que": "carrusel principal, lugar 1"}
    # La sección que corrigió Valentina en el banner manda sobre la guardada; sin nada, sin sección.
    h = "b" * 40
    corregida = em.fila_compacta(_promo("a2", imagen_hash=h), {"a2": {"secciones": ["Bebidas"], "fuente": "productos"}},
                                 {h: {"secciones": "Limpieza"}})
    assert (corregida["secciones"], corregida["seccion_por"]) == (["Limpieza"], "Valentina")
    assert em.fila_compacta(_promo("a3"), {}, {})["seccion_por"] is None
    assert em.fila_compacta(_promo(""), {}, {}) is None
    # Una cuenta de la fuerza que falla no tira la fila.
    assert em.fila_compacta(_promo("a4"), {}, {}, lambda fila: 1 / 0)["fuerza"]["puntos"] == 0


def test_las_campanas_del_mes_van_una_vez_aunque_se_vean_muchos_dias():
    a = em.fila_compacta(_promo("a1"), {"a1": {"secciones": ["Bebidas"], "fuente": "productos"}}, {})
    a_despues = {**a, "promo": "Bebidas 2x1 (último día)", "secciones": []}
    b = em.fila_compacta(_promo("b1", cadena="Géant", promo="Limpieza 30% con OCA", desde="2031-02-20",
                                hasta="2031-03-10", medio_condicion="OCA", dias="Martes"), {}, {})
    c = em.fila_compacta(_promo("c1", desde="2030-12-01", hasta="2030-12-31"), {}, {})   # lo declarado no toca el mes
    dias = [("2031-03-04", [a, c]), ("2031-03-03", [a, b]), ("2031-03-12", [a_despues])]
    eventos = {e["id"]: e for e in em.campanas_del_mes(dias, MARZO)}
    assert set(eventos) == {"competencia:a1", "competencia:b1", "competencia:c1"}
    ea = eventos["competencia:a1"]
    # Del primer al último día en que se vio, con lo último que se leyó (la sección vacía no borra la de antes).
    assert (ea["desde"], ea["hasta"]) == ("2031-03-03", "2031-03-12")
    assert ea["titulo"] == "Bebidas 2x1 (último día)" and ea["categorias"] == ["Bebidas"]
    assert ea["numeros"]["dias_visto"] == 3 and ea["numeros"]["visto"] == ["2031-03-03", "2031-03-12"]
    assert ea["quien"] == "Disco" and ea["canales"] == ["web-cadena"] and ea["tipo"] == "Banner de portada"
    assert ea["productos"] == [] and ea["productos_total"] == 0
    eb = eventos["competencia:b1"]
    # Lo que declara (las bases) manda, recortado al mes.
    assert (eb["desde"], eb["hasta"], eb["empieza_antes"]) == ("2031-03-01", "2031-03-10", True)
    assert eb["detalle"] == "OCA · Martes" and eb["categorias"] == []
    assert (eventos["competencia:c1"]["desde"], eventos["competencia:c1"]["hasta"]) == ("2031-03-04", "2031-03-04")


def test_leer_las_campanas_del_mes_del_storage(monkeypatch, tmp_path):
    alm, _, _ = cc.modulos()
    almacen = alm.AlmacenLocal(tmp_path, hay_historial=True)
    monkeypatch.setattr(cc, "almacen", lambda: almacen)
    for fecha, promos in (("2031-03-03", [_promo("a1"), _promo("a1")]), ("2031-03-04", [_promo("b1")]),
                          ("2031-04-01", [_promo("z9")])):
        almacen.guardar(alm.clave_dia(fecha), json.dumps({"fecha": fecha, "promos": promos}).encode())
    almacen.guardar(alm.clave_dia("2031-03-03", "secciones"),
                    json.dumps({"a1": {"secciones": ["Bebidas"], "fuente": "productos"}}).encode())
    almacen.guardar(alm.clave_dia("2031-03-05"), b"no es json")
    dias, info = em.leer_campanas_del_mes(MARZO)
    assert info == {"dias_leidos": 3, "historial": True}
    por_dia = {f: [x["clave"] for x in filas] for f, filas in dias}
    assert por_dia == {"2031-03-03": ["a1"], "2031-03-04": ["b1"], "2031-03-05": []}   # sin repetir; el roto, vacío
    assert dias[0][1][0]["secciones"] == ["Bebidas"]
    assert em.leer_campanas_del_mes(date(2031, 5, 1)) == ([], {"dias_leidos": 0, "historial": True})


def test_los_cambios_de_precio_un_evento_por_dia():
    d1, d2 = date(2031, 3, 3), date(2031, 3, 4)
    # (día, lista, cadena, SKU de Tienda, nombre, suben, bajan, la que más sube, la que más baja)
    filas = [
        (d1, 15, "Disco", "101", "Refresco cola 2 L", 1, 0, 0.12, None),
        (d1, 15, "Géant", "101", "Refresco cola 2 L", 0, 1, None, -0.30),
        (d1, 15, "Disco", "202", "Detergente 750 ml", 2, 0, 0.05, None),
        (d1, 16, "Ta-Ta", None, "Algo sin relación", 0, 1, None, -0.01),
        (d2, 15, "Disco", "303", "Galletitas 120 g", 0, 1, None, -0.02),
        (d2, 15, "Disco", "404", "Sin cambio", 0, 0, None, None),
    ]
    secciones = {"101": "Bebidas > Refrescos", "202": "Limpieza > Detergentes", "303": "Almacén > Galletas"}
    eventos = em.cambios_por_dia(filas, MARZO, {15: "Relacionada", 16: "Mis vinos"}, secciones.get)
    assert [e["id"] for e in eventos] == ["precios:2031-03-03", "precios:2031-03-04"]
    e = eventos[0]
    n = e["numeros"]
    assert (n["cambios"], n["suben"], n["bajan"], n["productos"], n["cadenas"]) == (5, 3, 2, 4, 3)
    assert n["por_cadena"][0] == {"cadena": "Disco", "suben": 3, "bajan": 0}
    assert n["por_lista"] == [{"lista": "Relacionada", "cambios": 4}, {"lista": "Mis vinos", "cambios": 1}]
    assert n["por_seccion"] == [
        {"seccion": "Bebidas", "clave": "BEBIDAS", "suben": 1, "bajan": 1},
        {"seccion": "Limpieza", "clave": "LIMPIEZA", "suben": 2, "bajan": 0},
    ]
    assert n["sin_seccion"] == 1 and n["con_catalogo"] is True
    # Se nombran las secciones que juntan al menos el 10 % de los cambios con sección; las claves, listas para cruzar.
    assert e["categorias"] == ["Bebidas", "Limpieza"] and e["claves_categoria"] == ["BEBIDAS", "LIMPIEZA"]
    assert e["categorias_por"] == "el catálogo de Tienda"
    # Los que más cambiaron, el más grande primero, con la cadena y el porcentaje.
    assert e["productos"][:2] == [{"nombre": "Refresco cola 2 L", "nota": "Géant: −30 %"},
                                  {"nombre": "Refresco cola 2 L", "nota": "Disco: +12 %"}]
    assert e["productos"][-1] == {"nombre": "Algo sin relación", "nota": "Ta-Ta: −1,0 %"}
    assert e["titulo"] == "5 cambios de precio: 3 suben y 2 bajan" and e["detalle"].startswith("Más cambios en Disco (3)")
    assert eventos[1]["numeros"]["cambios"] == 1                    # la fila sin cambios no cuenta
    # Sin catálogo: sin secciones (no se inventan).
    sin = em.cambios_por_dia(filas, MARZO, {15: "Relacionada"})[0]
    assert sin["categorias"] == [] and sin["numeros"]["por_seccion"] == [] and sin["numeros"]["con_catalogo"] is False
    assert sin["numeros"]["por_lista"][1] == {"lista": "Lista 16", "cambios": 1}


def test_una_accion_de_clientes_vip_solo_con_totales():
    a = {"id": 7, "nombre": "Cupón de vinos", "que": "15% en vinos con la tarjeta", "canal": "cupon",
         "desde": date(2031, 3, 10), "hasta": date(2031, 3, 20), "grupo_nombre": "Alto riesgo (Ecommerce)",
         "recibieron": 480, "control": 120, "medida": False}
    e = em.evento_vip(a, MARZO)
    assert e["id"] == "vip:7" and e["fuente"] == "vip" and e["canales"] == ["cupon"] and e["quien"] == "Alto riesgo (Ecommerce)"
    assert e["numeros"] == {"recibieron": 480, "control": 120, "estado": "esperando"}
    assert e["categorias"] == ["Bebidas"] and e["descuento"] == "15%" and e["detalle"] == "15% en vinos con la tarjeta"
    assert em.evento_vip({**a, "canal": "paloma", "medida": True}, MARZO)["canales"] == ["otro"]
    assert em.evento_vip({**a, "medida": True}, MARZO)["numeros"]["estado"] == "medida"
    # Nada que identifique a un cliente.
    assert not any("id_cliente" in k or k == "lista" for k in e)


# ---------------------------------------------------------------------------
# Quién ve qué
# ---------------------------------------------------------------------------

def test_cada_fuente_solo_con_su_permiso():
    assert em.fuentes_que_ve(_usuario(["calendario.view"])) == ["calendario"]
    assert em.fuentes_que_ve(_usuario(["mi_competencia.view"])) == ["competencia"]
    assert em.fuentes_que_ve(_usuario(["campanas_competencia.leer"])) == ["competencia"]
    assert em.fuentes_que_ve(_usuario(["precios.listas"])) == ["precios"]
    # Clientes VIP es confidencial: solo con su permiso.
    assert em.fuentes_que_ve(_usuario(["clientes_vip.view"])) == ["vip"]
    assert "vip" not in em.fuentes_que_ve(_usuario(["calendario.view", "precios.listas", "mi_competencia.view"]))
    assert em.fuentes_que_ve(_usuario(["calendario.view", "clientes_vip.view", "precios.listas"])) == ["calendario", "precios", "vip"]
    assert em.fuentes_que_ve(_usuario(is_superuser=True)) == list(em.FUENTES)
    # El Calendario, además, con su alcance y el mundo de Tienda Inglesa.
    assert em.fuentes_que_ve(_usuario(["calendario.view"], calendario_alcance="nada")) == []
    assert em.fuentes_que_ve(_usuario(["calendario.view"], calendario_alcance="1m")) == ["calendario"]
    assert em.fuentes_que_ve(_usuario(["calendario.view"], mundos=["redexpres"])) == []
    # Una cuenta externa no ve nada de esto (ni con el permiso en su lista).
    assert em.fuentes_que_ve(_usuario(["calendario.view", "clientes_vip.view"], es_externo=True)) == []
    assert em.fuentes_que_ve(_usuario(["cenefas.view"])) == []
    # La ruta deja entrar con el permiso de alguna fuente (cada una se mira después).
    assert set(em.PERMISOS) == {"calendario.view", "mi_competencia.view", "campanas_competencia.leer", "precios.listas",
                                "clientes_vip.view"}


def test_lo_guardado_dura_mas_en_un_mes_cerrado():
    hoy = date(2031, 3, 15)
    assert em._vigencia(MARZO, hoy) == em.CACHE_MES_EN_CURSO_S
    assert em._vigencia(date(2031, 2, 1), date(2031, 3, 1)) == em.CACHE_MES_EN_CURSO_S    # recién terminado
    assert em._vigencia(date(2031, 1, 1), hoy) == em.CACHE_MES_CERRADO_S
    for k in range(em.CACHE_MAXIMO + 3):
        em._a_cache(("x", k), k, date(2020, 1, 1))
    assert len(em._cache) == em.CACHE_MAXIMO and em._de_cache(("x", em.CACHE_MAXIMO + 2)) == em.CACHE_MAXIMO + 2
    assert em._de_cache(("x", 0)) is None


def test_la_ruta_pide_el_permiso_de_alguna_fuente():
    from fastapi.routing import APIRoute

    from app.main import app

    encontradas = []

    def recorrer(rs):
        for r in rs:
            if isinstance(r, APIRoute):
                if r.path.endswith("/ecosistema/mes"):
                    encontradas.append(r)
            elif getattr(r, "original_router", None) is not None:   # FastAPI incluye los routers sin aplanarlos
                recorrer(r.original_router.routes)
            elif getattr(r, "routes", None):
                recorrer(r.routes)

    recorrer(app.routes)
    assert len(encontradas) == 1 and encontradas[0].methods == {"GET"}
    # Los permisos que pide (los de require_any_permission, leídos de su closure): uno de cada fuente.
    pedidos = set()
    for dep in encontradas[0].dependant.dependencies:
        for celda in getattr(dep.call, "__closure__", None) or ():
            if isinstance(celda.cell_contents, tuple):
                pedidos.update(celda.cell_contents)
    assert pedidos == set(em.PERMISOS)


# ---------------------------------------------------------------------------
# Con la API y una base de verdad
# ---------------------------------------------------------------------------

def _storage(monkeypatch, tmp_path):
    alm, _, _ = cc.modulos()
    almacen = alm.AlmacenLocal(tmp_path, hay_historial=True)
    monkeypatch.setattr(cc, "almacen", lambda: almacen)
    h = "c" * 40
    dias = {
        "2031-03-03": [_promo("disco-bebidas", productos=[{"nombre": "Refresco cola 2 L", "moneda": "$", "precio": 99,
                                                           "precio_antes": 129}], productos_total=12),
                       _promo("geant-limpieza", cadena="Géant", promo="Limpieza 30% con OCA", imagen_hash=h,
                              desde="2031-02-25", hasta="2031-03-09")],
        "2031-03-04": [_promo("disco-bebidas")],
    }
    for fecha, promos in dias.items():
        almacen.guardar(alm.clave_dia(fecha), json.dumps({"fecha": fecha, "promos": promos}).encode())
    almacen.guardar(alm.clave_dia("2031-03-03", "secciones"), json.dumps(
        {"disco-bebidas": {"secciones": ["Bebidas"], "subsecciones": ["Bebidas > Refrescos"], "fuente": "productos"}}).encode())
    almacen.guardar(alm.LECTURAS, json.dumps({h: {"secciones": "Limpieza"}}).encode())


async def _sembrar_el_mes(d, sufijo):
    """Un marzo de 2031 con algo de cada fuente: dos acciones del Calendario (una con piezas) y una de otro mes, una
    lista con dos productos que cambian de precio, y dos acciones de Clientes VIP (una anulada)."""
    async with d.Sesion() as s:
        s.add_all([
            CalendarioBarra(id=f"br-eco-1-{sufijo}", mundo="tienda_inglesa", seccion="comercial", banda="MEGA EVENTO",
                            nombre=f"Aniversario FyV 30% {sufijo}", desde=date(2031, 2, 26), hasta=date(2031, 3, 6)),
            CalendarioBarra(id=f"br-eco-2-{sufijo}", mundo="tienda_inglesa", seccion="envio", banda="email",
                            nombre=f"Mailing de vinos {sufijo}", desde=date(2031, 3, 12), hasta=date(2031, 3, 12),
                            formato="Mailing digital", hora="09:00"),
            CalendarioBarra(id=f"br-eco-3-{sufijo}", mundo="tienda_inglesa", seccion="comercial", banda="ESPECIALES",
                            nombre=f"De abril {sufijo}", desde=date(2031, 4, 2), hasta=date(2031, 4, 5)),
            CalendarioBarra(id=f"br-eco-4-{sufijo}", mundo="redexpres", seccion="comercial", banda="BOMBAS",
                            nombre=f"De Redexpres {sufijo}", desde=date(2031, 3, 2), hasta=date(2031, 3, 5)),
        ])
        await s.flush()
        s.add(CalendarioPieza(id=f"pz-eco-1-{sufijo}", barra_id=f"br-eco-1-{sufijo}", area="web-home", formato="Header"))
        s.add(CalendarioPieza(id=f"pz-eco-2-{sufijo}", barra_id=f"br-eco-1-{sufijo}", area="email", formato="Mailing"))

        lista = Watchlist(user_id=d.dueno.id, nombre=f"Relacionada {sufijo}", tipo="relacionada", estado="activa")
        s.add(lista)
        await s.flush()
        rel = Relacion(watchlist_id=lista.id, ti_sku="101", ti_nombre="Refresco cola 2 L (Tienda)")
        s.add(rel)
        await s.flush()
        disco = WatchlistItem(watchlist_id=lista.id, tienda="Disco", sku="d-1", nombre="Refresco cola 2L Disco",
                              termino_busqueda="refresco", url="https://disco.example/1", precio_actual=110, moneda="$",
                              relacion_id=rel.id)
        geant = WatchlistItem(watchlist_id=lista.id, tienda="Géant", sku="g-1", nombre="Refresco cola 2L Géant",
                              termino_busqueda="refresco", url="https://geant.example/1", precio_actual=90, moneda="$",
                              relacion_id=rel.id)
        s.add_all([disco, geant])
        await s.flush()

        def precio(item, valor, cuando, moneda="$"):
            s.add(WatchlistPrecioHistorial(watchlist_item_id=item.id, precio=valor, moneda=moneda, checked_at=cuando))

        uy = timezone(timedelta(hours=-3))
        precio(disco, 100, datetime(2031, 2, 20, 10, tzinfo=uy))       # el de antes es de febrero
        precio(disco, 110, datetime(2031, 3, 3, 10, tzinfo=uy))        # sube
        precio(geant, 100, datetime(2031, 3, 1, 9, tzinfo=uy))         # el primero: no es un cambio
        precio(geant, 90, datetime(2031, 3, 3, 23, 30, tzinfo=uy))     # baja (el 3 en Montevideo, el 4 en UTC)
        precio(geant, 90, datetime(2031, 3, 5, 9, tzinfo=uy), "U$S")   # otra moneda: no es un cambio

        def accion(nombre, **x):
            a = VipAccion(nombre=nombre, que="15% en vinos", canal="mail", desde=date(2031, 3, 10), hasta=date(2031, 3, 20),
                          grupo_clave="riesgo", filtro="", grupo_nombre="Alto riesgo", usado={}, control_clave="riesgo",
                          lista=b"\x1f\x8b-inventada", huella_lista="0" * 16, recibieron=400, control=100, **x)
            s.add(a)
            return a

        hecha = accion(f"Vinos para los de riesgo {sufijo}")
        accion(f"Anulada {sufijo}", anulada_at=datetime(2031, 3, 11, tzinfo=timezone.utc))
        await s.flush()
        s.add(VipAccionResultado(accion_id=hecha.id, mes=date(2031, 4, 1), datos={}, huella="x"))
        await s.commit()
        return hecha.id


@_con_base
def test_el_mes_con_algo_de_cada_fuente_y_los_permisos_por_fuente(monkeypatch, tmp_path):
    _storage(monkeypatch, tmp_path)

    async def catalogo():
        return {"101": "Bebidas > Refrescos"}.get
    monkeypatch.setattr(em, "_seccion_de_sku", catalogo)

    async def prueba(d):
        sufijo = d.sufijo
        d.dueno = await _persona(d, "Dueno De Todo", permisos=("calendario.view", "mi_competencia.view", "precios.listas",
                                                               "clientes_vip.view"))
        accion_id = await _sembrar_el_mes(d, sufijo)
        todo = Cliente(d.http, d.dueno)
        r = await todo.get("/ecosistema/mes", params={"mes": "2031-03"})
        assert r.status_code == 200, r.text
        mes = r.json()
        assert (mes["mes"], mes["desde"], mes["hasta"], mes["dias"]) == ("2031-03", "2031-03-01", "2031-03-31", 31)
        assert list(mes["fuentes"]) == ["calendario", "competencia", "precios", "vip"]
        assert all(f["estado"] == "ok" for f in mes["fuentes"].values()), mes["fuentes"]
        eventos = {e["id"]: e for e in mes["eventos"]}
        # El Calendario: las dos de marzo de Tienda Inglesa (ni la de abril ni la de Redexpres), con sus canales.
        cal = {k: e for k, e in eventos.items() if e["fuente"] == "calendario"}
        assert set(cal) == {f"calendario:br-eco-1-{sufijo}", f"calendario:br-eco-2-{sufijo}"}
        aniversario = cal[f"calendario:br-eco-1-{sufijo}"]
        assert (aniversario["desde"], aniversario["hasta"], aniversario["empieza_antes"]) == ("2031-03-01", "2031-03-06", True)
        assert aniversario["canales"] == ["web-home", "email"] and aniversario["categorias"] == ["Frescos"]
        assert aniversario["descuento"] == "30%" and aniversario["productos"] == []
        assert cal[f"calendario:br-eco-2-{sufijo}"]["canales"] == ["email"]
        # La competencia: una por campaña, con su sección (la de Valentina manda).
        bebidas, limpieza = eventos["competencia:disco-bebidas"], eventos["competencia:geant-limpieza"]
        assert (bebidas["desde"], bebidas["hasta"], bebidas["numeros"]["dias_visto"]) == ("2031-03-03", "2031-03-04", 2)
        assert bebidas["claves_categoria"] == ["BEBIDAS", "BEBIDAS > REFRESCOS"]
        assert bebidas["productos"] == [{"nombre": "Refresco cola 2 L", "nota": "$ 129 → $ 99"}] and bebidas["productos_total"] == 12
        assert (limpieza["desde"], limpieza["hasta"], limpieza["categorias"]) == ("2031-03-01", "2031-03-09", ["Limpieza"])
        assert mes["fuentes"]["competencia"]["dias_leidos"] == 2
        # Los precios: el 3 de marzo (de Montevideo), uno sube y otro baja; el primero y el de otra moneda no cuentan.
        precios = [e for e in mes["eventos"] if e["fuente"] == "precios"]
        assert [e["id"] for e in precios] == ["precios:2031-03-03"]
        n = precios[0]["numeros"]
        assert (n["cambios"], n["suben"], n["bajan"]) == (2, 1, 1)
        assert {x["cadena"] for x in n["por_cadena"]} == {"Disco", "Géant"} and precios[0]["categorias"] == ["Bebidas"]
        # Clientes VIP: la registrada (medida), no la anulada; solo totales.
        vip = [e for e in mes["eventos"] if e["fuente"] == "vip"]
        assert [e["id"] for e in vip] == [f"vip:{accion_id}"]
        assert vip[0]["numeros"] == {"recibieron": 400, "control": 100, "estado": "medida"} and vip[0]["canales"] == ["mail"]
        assert not {"lista", "huella_lista", "control_clave", "grupo_clave"} & set(vip[0]) and "inventada" not in r.text
        # En orden de fecha.
        assert [e["desde"] for e in mes["eventos"]] == sorted(e["desde"] for e in mes["eventos"])

        # Cada fuente solo con su permiso: lo de Clientes VIP, solo con el suyo.
        solo_cal = Cliente(d.http, await _persona(d, "Solo Calendario", permisos=("calendario.view",)))
        r = await solo_cal.get("/ecosistema/mes", params={"mes": "2031-03"})
        assert r.status_code == 200 and list(r.json()["fuentes"]) == ["calendario"]
        assert {e["fuente"] for e in r.json()["eventos"]} == {"calendario"}
        solo_vip = Cliente(d.http, await _persona(d, "Solo Fidelidad", permisos=("clientes_vip.view",)))
        r = await solo_vip.get("/ecosistema/mes", params={"mes": "2031-03"})
        assert list(r.json()["fuentes"]) == ["vip"] and [e["id"] for e in r.json()["eventos"]] == [f"vip:{accion_id}"]
        sin_vip = Cliente(d.http, await _persona(d, "Comercial Sin Vip", permisos=("mi_competencia.view", "precios.listas")))
        r = await sin_vip.get("/ecosistema/mes", params={"mes": "2031-03"})
        assert list(r.json()["fuentes"]) == ["competencia", "precios"]
        assert not any(e["fuente"] == "vip" for e in r.json()["eventos"])
        # Los precios, solo de las listas que ve: esta persona no tiene ninguna.
        assert r.json()["fuentes"]["precios"]["listas"] == 0
        assert not any(e["fuente"] == "precios" for e in r.json()["eventos"])
        # El Calendario con el alcance limitado: la fuente está, pero marzo de 2031 queda fuera de lo que ve.
        limitado = Cliente(d.http, await _persona(d, "Calendario Un Mes", permisos=("calendario.view",), alc="1m"))
        r = await limitado.get("/ecosistema/mes", params={"mes": "2031-03"})
        assert r.json()["fuentes"]["calendario"] == {"eventos": 0, "estado": "ok", "limitado": True}
        # Sin ninguna fuente: 403 (sin el permiso, o con el Calendario en «No lo ve»).
        nada = Cliente(d.http, await _persona(d, "Sin Nada Del Mes", permisos=("cenefas.view",)))
        assert (await nada.get("/ecosistema/mes", params={"mes": "2031-03"})).status_code == 403
        no_lo_ve = Cliente(d.http, await _persona(d, "No Ve El Calendario", permisos=("calendario.view",), alc="nada"))
        assert (await no_lo_ve.get("/ecosistema/mes", params={"mes": "2031-03"})).status_code == 403
        # Una cuenta externa no llega.
        agencia = Cliente(d.http, await _persona(d, "Ana Agencia Eco", externo=True, empresa=f"Agencia Eco {sufijo}"))
        assert (await agencia.get("/ecosistema/mes", params={"mes": "2031-03"})).status_code == 403
        # Un mes que no es un mes.
        assert (await todo.get("/ecosistema/mes", params={"mes": "2031-13"})).status_code == 422
        assert (await todo.get("/ecosistema/mes")).status_code == 422
    correr(prueba)


@_con_base
def test_si_una_fuente_falla_las_demas_llegan_igual(monkeypatch, tmp_path):
    _storage(monkeypatch, tmp_path)

    def roto():
        raise RuntimeError("el Storage no contesta")
    monkeypatch.setattr(cc, "almacen", roto)

    async def prueba(d):
        quien = Cliente(d.http, await _persona(d, "Mira Todo Eco", permisos=("calendario.view", "mi_competencia.view")))
        r = await quien.get("/ecosistema/mes", params={"mes": "2031-03"})
        assert r.status_code == 200, r.text
        assert r.json()["fuentes"]["competencia"]["estado"] == "error"
        assert r.json()["fuentes"]["calendario"]["estado"] == "ok"
    correr(prueba)
