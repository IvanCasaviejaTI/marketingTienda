"""Valentina en Listas de monitoreo y en Productos Tienda Inglesa (Ivan, 15/12/2026: «te dije que revises
todas las herramientas, el asistente de cada uno debe ser el que tiene la tarea»). Ver
app/services/valentina_listas_y_tienda.py.

- Es la Valentina de Precios, con lo que sabe de cada pantalla y lo que la persona tiene a la vista.
- Lo de Tienda, solo con su permiso: las listas con precios.listas, el catálogo con precios.productos_ti.
- La ruta pide ai.precios y el permiso de la pantalla (no hay botón que conteste 403), con tope por día.
Sin base ni red: la base es de mentira y el modelo, simulado.
"""
import asyncio
import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.services import agentes
from app.services import valentina_listas_y_tienda as vlt


def _usuario(*permisos, uid=7, superusuario=False):
    return SimpleNamespace(id=uid, full_name="Pepe", permissions=list(permisos), is_superuser=superusuario,
                           es_externo=False, mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)


DE_LISTAS = _usuario("precios.listas", "ai.precios")
DE_TIENDA = _usuario("precios.productos_ti", "ai.precios")
ADMIN = _usuario("precios.listas", "precios.productos_ti", "ai.precios", "platform.admin")


def _nombres(herramientas):
    return [h["name"] for h in herramientas]


def _item(**extra):
    base = dict(id=1, watchlist_id=12, tienda="Ta-Ta", nombre="Leche entera Conaprole 1 L", precio_actual=52.0,
                moneda="UYU", sucursal_nombre="Ta-Ta Pocitos", ultimo_chequeo=datetime(2026, 12, 15, 7, 5),
                coincidencia=None, como=None, relacion_id=None)
    return SimpleNamespace(**{**base, **extra})


LISTAS = [
    {"id": 12, "nombre": "Lácteos", "tipo": "monitoreo", "estado": "activa", "propia": True, "compartida_por": None,
     "hasta": "2026-12-31", "productos": 14, "de_tienda": 0},
    {"id": 15, "nombre": "Piloto relacionados", "tipo": "relacionada", "estado": "activa", "propia": False,
     "compartida_por": "Ana", "hasta": None, "productos": 32740, "de_tienda": 11722},
]


# ── Quién es y qué sabe ───────────────────────────────────────────────────────

def test_es_la_valentina_de_precios_con_lo_de_cada_pantalla():
    s = vlt.sistema("listas", "LO QUE APRENDISTE:\n- Gemelos: ojo con el tamaño.", DE_LISTAS, LISTAS,
                    "LO QUE TIENE A LA VISTA AHORA: la pestaña «Mis listas».")
    assert s.startswith("Sos Valentina, economista y estadística del Escuadrón Lechuza")
    assert "Acá, en Precios, trabajás al instante" in s          # su tarea, la de agentes.TAREAS
    assert "Ahora estás en Listas de monitoreo" in s and vlt.COMO_SON_LAS_LISTAS in s
    assert vlt.COMO_ES_EL_CATALOGO not in s
    assert "- Gemelos: ojo con el tamaño." in s                  # su memoria de Precios
    assert "- #12 «Lácteos» (de monitoreo, activa, tuya, hasta 2026-12-31): 14 productos" in s
    assert "- #15 «Piloto relacionados» (relacionada, activa, compartida por Ana): 11722 productos de Tienda" in s
    assert "LO QUE TIENE A LA VISTA AHORA: la pestaña «Mis listas»." in s
    assert "nunca inventes un precio" in s and agentes.INSTRUCCION_NO_PUEDE_PEDIR in s
    assert agentes.INSTRUCCION_PUEDE_PEDIR in vlt.sistema("listas", "", ADMIN, LISTAS, "")
    t = vlt.sistema("productos_ti", "", DE_TIENDA, [], "")
    assert "Ahora estás en Productos Tienda Inglesa" in t and vlt.COMO_ES_EL_CATALOGO in t
    assert "LAS LISTAS DE QUIEN TE ESCRIBE" not in t
    for viejo in ("Doña Tina", "Tinín", "DogTi", "CatTi", "Don Tino"):
        assert viejo not in s and viejo not in t, viejo


def test_sin_listas_le_dice_como_se_arman():
    assert "estrellita de Buscar precios" in vlt.sistema("listas", "", DE_LISTAS, [], "")


def test_lo_de_tienda_solo_con_su_permiso():
    assert _nombres(vlt.herramientas_de(DE_LISTAS)) == ["ver_lista", "cambios_de_precio", "ficha_de_cadenas",
                                                         "buscar_precios"]
    assert _nombres(vlt.herramientas_de(DE_TIENDA)) == ["buscar_en_tienda", "ficha_de_cadenas", "buscar_precios"]
    assert _nombres(vlt.herramientas_de(ADMIN))[-1] == agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]
    # Sin ninguno de los dos, ni la ficha: solo lo de Buscar precios.
    assert _nombres(vlt.herramientas_de(_usuario("ai.precios"))) == ["buscar_precios"]
    # Una cuenta de la agencia no usa lo de Tienda aunque lo tenga en la lista.
    externo = SimpleNamespace(**{**vars(DE_LISTAS), "es_externo": True})
    assert "ver_lista" not in _nombres(vlt.herramientas_de(externo))


# ── Lo que lee ────────────────────────────────────────────────────────────────

def test_un_producto_de_una_lista():
    antes = {"precio": 55.0, "moneda": "UYU", "desde": "2026-12-14T07:03:00-03:00"}
    assert vlt.item_resumido(_item(), antes) == {
        "cadena": "Ta-Ta", "nombre": "Leche entera Conaprole 1 L", "precio": 52.0, "moneda": "UYU",
        "sucursal": "Ta-Ta Pocitos", "antes": {"precio": 55.0, "moneda": "UYU", "cambio_el": "2026-12-14"},
        "ultimo_chequeo": "2026-12-15"}
    # Sin precio: no está cargado en su sucursal. Un gemelo dice qué tan parecido es y cómo se decidió.
    r = vlt.item_resumido(_item(precio_actual=None, coincidencia=92, como="ia"))
    assert r["sin_precio"] == "no está cargado en esa sucursal" and "antes" not in r
    assert r["coincidencia"] == 92 and r["como"] == "vos, con las fotos"


def test_un_producto_de_tienda_con_sus_gemelos():
    rel = {"id": 3, "codigo": "R-000003", "ti_sku": "370", "ti_nombre": "Leche entera Conaprole 1 L",
           "ti_marca": "Conaprole", "ti_precio": 54.0, "ti_oferta": 49.0, "ti_moneda": "UYU"}
    gemelos = [vlt.item_resumido(_item(id=i)) for i in range(9)]
    r = vlt.relacion_resumida(rel, gemelos)
    assert (r["codigo"], r["sku"], r["precio_tienda"], r["oferta_tienda"]) == ("R-000003", "370", 54.0, 49.0)
    assert len(r["gemelos"]) == vlt.MAX_GEMELOS and r["gemelos_que_no_se_muestran"] == 9 - vlt.MAX_GEMELOS


def test_una_lista_sin_sus_productos():
    lista = SimpleNamespace(id=15, nombre="Piloto", tipo="relacionada", estado="activa", fecha_fin=date(2026, 12, 31))
    r = vlt.lista_resumida(lista, "Ana", False, {"cantidad_items": 40, "cantidad_relaciones": 9})
    assert r == {"id": 15, "nombre": "Piloto", "tipo": "relacionada", "estado": "activa", "propia": False,
                 "compartida_por": "Ana", "hasta": "2026-12-31", "productos": 40, "de_tienda": 9}


def test_lo_que_tiene_a_la_vista_en_las_listas():
    texto = vlt.a_la_vista_en_listas(
        {"pestana": "relacionadas", "abiertas": [15, 99, 15], "buscando": "  leche   conaprole ",
         "cambios_desde": date(2026, 12, 14)}, LISTAS)
    assert texto.startswith("LO QUE TIENE A LA VISTA AHORA: la pestaña «Relacionadas»")
    # Solo nombra las suyas (la 99 no es de quien escribe) y una sola vez.
    assert "abiertas: #15 «Piloto relacionados»;" in texto and "#99" not in texto
    assert "buscando «leche conaprole»" in texto and "desde el 2026-12-14" in texto
    assert "ninguna lista abierta" in vlt.a_la_vista_en_listas({"pestana": "mias"}, LISTAS)
    assert vlt.a_la_vista_en_listas({}, LISTAS) == ""
    # Un link roto (pasa el formato de la pantalla, pero no es un día) no se nombra.
    assert vlt.a_la_vista_en_listas({"cambios_desde": "2026-13-45"}, LISTAS) == ""
    assert "desde el 2026-12-07" in vlt.a_la_vista_en_listas({"cambios_desde": "2026-12-07"}, LISTAS)


def test_lo_que_tiene_a_la_vista_en_el_catalogo():
    productos = [{"sku": "370", "nombre": "Leche entera Conaprole 1 L", "precio": 54.0, "oferta": 49.0, "moneda": "UYU"}]
    texto = vlt.a_la_vista_en_el_catalogo("leche conaprole", productos)
    assert "buscó «leche conaprole»." in texto and "- SKU 370 «Leche entera Conaprole 1 L»: UYU 54.0, oferta 49.0" in texto
    assert "todavía no buscó nada" in vlt.a_la_vista_en_el_catalogo("", [])
    assert "No pude leer el catálogo" in vlt.a_la_vista_en_el_catalogo("370", [], sin_catalogo=True)


def test_desde_cuando_y_cada_cambio():
    hoy = date(2026, 12, 15)
    assert vlt.desde_cuando("2026-12-01", hoy) == date(2026, 12, 1)
    assert vlt.desde_cuando("2027-01-01", hoy) == hoy               # nunca después de hoy
    assert vlt.desde_cuando(None, hoy) == date(2026, 12, 8)          # los últimos 7 días
    assert vlt.desde_cuando("la semana pasada", hoy) == date(2026, 12, 8)
    rige = datetime(2026, 12, 14, 7, 3, tzinfo=timezone.utc)
    bajo = vlt.un_cambio(_item(), (55.0, "UYU", rige), "Lácteos")
    assert (bajo["sentido"], bajo["antes"], bajo["ahora"], bajo["el"], bajo["lista"]) == ("bajó", 55.0, 52.0,
                                                                                        "2026-12-14", "Lácteos")
    assert vlt.un_cambio(_item(precio_actual=60.0), (55.0, "UYU", rige), None)["sentido"] == "subió"
    assert vlt.un_cambio(_item(moneda="USD", precio_actual=2.0), (80.0, "UYU", rige), None)["sentido"] == "cambió de moneda"


class _BaseVacia:
    """Una base sin nada: ninguna lista es de nadie."""

    async def execute(self, _consulta):
        return SimpleNamespace(scalar_one_or_none=lambda: None, scalars=lambda: SimpleNamespace(all=lambda: []),
                               all=lambda: [])


def test_una_lista_que_no_es_suya_no_se_lee():
    r = asyncio.run(vlt.ver_lista(_BaseVacia(), 7, 99))
    assert "no está entre las de quien te escribe" in r["error"]


def test_una_herramienta_que_no_le_dieron_no_se_usa():
    r = asyncio.run(vlt._herramienta(_BaseVacia(), "buscar_en_tienda", {"texto": "leche"}, DE_LISTAS, "listas",
                                     {h["name"] for h in vlt.herramientas_de(DE_LISTAS)}))
    assert "desconocida" in r


# ── Nunca la fila entera de un producto (16/12/2026) ─────────────────────────
#
# Con la «Piloto relacionados» (32.740 productos), «¿qué bajó esta semana?» leía todos con select(WatchlistItem):
# ~32 mil objetos, 62 MB y 1,5 s de CPU; en Render (512 MB, CPU chica) el servidor dejaba de contestar unos 15 s.

class _Filas(list):
    """Lo que devuelve execute: filas con nombre, como las Row de SQLAlchemy."""

    def all(self):
        return list(self)

    def scalars(self):
        return SimpleNamespace(all=lambda: [f[0] for f in self])

    def scalar_one_or_none(self):
        return self[0][0] if self else None


class _BaseDeLaPiloto:
    """Las listas y sus productos, de mentira. Anota lo que se pide de los productos: si se pidió la fila entera
    (select(WatchlistItem)), qué columnas y de cuántos productos se leyó el nombre. Contesta con esas columnas;
    si la consulta trae una lista de números (los ids, o los productos de Tienda de una relacionada), solo de
    esos."""

    def __init__(self, productos, listas, abierta=None):
        from collections import namedtuple

        self.productos, self.listas, self.abierta = productos, listas, abierta
        self.enteras = 0
        self.listas_enteras = 0
        self.columnas: list[set[str]] = []
        self.leidos: list[int] = []
        self.con_nombre = 0
        self._fila = lambda nombres: namedtuple("Fila", nombres)

    async def scalar(self, _consulta):
        return len(self.productos)

    async def execute(self, consulta):
        from sqlalchemy.dialects import postgresql

        from app.models.watchlist import Watchlist
        from app.models.watchlist_item import WatchlistItem

        desc = consulta.column_descriptions
        if any(d["expr"] is Watchlist for d in desc):
            if len(desc) == 1:                                  # la lista que se abre: _lista (una sola fila)
                return _Filas([(self.abierta,)])
            self.listas_enteras += len(self.listas)             # cada lista entera, con su dueño
            return _Filas([(l, "Ana") for l in self.listas])
        if desc[0].get("entity") is Watchlist:                  # columnas de las listas: _listas, _activas
            Fila = self._fila([d["name"] for d in desc])
            return _Filas([Fila(*[getattr(l, d["name"], "Ana") for d in desc]) for l in self.listas])
        if any(d["expr"] is WatchlistItem for d in desc):      # la fila entera de cada producto
            self.enteras += len(self.productos)
            return _Filas([(SimpleNamespace(**p),) for p in self.productos])
        if any(d.get("entity") is not WatchlistItem for d in desc):     # los conteos del encabezado
            return _Filas([])
        nombres = [d["name"] for d in desc]
        pedidos = {k: v for k, v in consulta.compile(dialect=postgresql.dialect()).params.items() if isinstance(v, list)}
        elegidos = self.productos
        for clave, valores in pedidos.items():
            campo = "relacion_id" if clave.startswith("relacion_id") else "id"
            elegidos = [p for p in elegidos if p[campo] in valores]
        self.columnas.append(set(nombres))
        self.leidos.append(len(elegidos))
        if "nombre" in nombres:
            self.con_nombre += len(elegidos)
        Fila = self._fila(nombres)
        return _Filas([Fila(*[p[n] for n in nombres]) for p in elegidos])


_UTC = timezone.utc
_PILOTO = SimpleNamespace(id=15, user_id=99, nombre="Piloto relacionados", tipo="relacionada", estado="activa",
                          fecha_fin=None)
_LACTEOS = SimpleNamespace(id=12, user_id=7, nombre="Lácteos", tipo="monitoreo", estado="activa",
                           fecha_fin=date(2026, 12, 31))


def _producto(i, **extra):
    return {"id": i, "watchlist_id": 15, "relacion_id": i // 3, "tienda": "Disco", "sku": f"{1000 + i}",
            "nombre": f"Leche entera Conaprole 1 L ({i})", "sucursal_id": "103", "sucursal_nombre": "Disco Pocitos",
            "termino_busqueda": "leche", "url": f"https://www.disco.com.uy/{i}/p", "precio_actual": 100.0,
            "moneda": "UYU", "ultimo_chequeo": datetime(2026, 12, 15, 10, 0, tzinfo=_UTC), "precio_lista": None,
            "barcode": None, "coincidencia": 92, "como": "ia", "imagen": None, "foto_distinta": None,
            "corregir_sin_aviso": False, "created_at": datetime(2026, 12, 7, tzinfo=_UTC), **extra}


def _anteriores():
    """Lo que devuelve ultimos_dos_precios de la Piloto: (precio y moneda de antes, desde cuándo rige el de hoy).
    Hoy todos están a $ 100 (el 200, sin precio en su sucursal)."""
    a = {}
    for i in range(1, 61):       # bajaron el miércoles
        a[i] = (120.0, "UYU", datetime(2026, 12, 9, 10, 0, tzinfo=_UTC) + timedelta(minutes=i))
    for i in range(61, 91):      # subieron el jueves
        a[i] = (80.0, "UYU", datetime(2026, 12, 10, 10, 0, tzinfo=_UTC) + timedelta(minutes=i - 60))
    for i in range(91, 101):     # volvieron al precio de antes: no cambiaron
        a[i] = (100.0, "UYU", datetime(2026, 12, 11, 10, 0, tzinfo=_UTC))
    a[101] = (3.0, "USD", datetime(2026, 12, 14, 10, 0, tzinfo=_UTC))      # pasó de dólares a pesos el lunes
    for i in range(102, 151):    # cambiaron hace un mes: no es de esta semana
        a[i] = (120.0, "UYU", datetime(2026, 11, 15, 10, 0, tzinfo=_UTC))
    a[200] = (100.0, "UYU", datetime(2026, 12, 12, 10, 0, tzinfo=_UTC))    # hoy sin precio
    return a                     # del 151 al 199, un solo precio: no tienen «antes»


def test_que_bajo_esta_semana_no_lee_los_productos_enteros(monkeypatch):
    from app.services import relacionados

    async def ultimos_dos_precios(_db, *_condiciones):
        return _anteriores()

    armados = []
    un_cambio = vlt.un_cambio
    monkeypatch.setattr(relacionados, "ultimos_dos_precios", ultimos_dos_precios)
    monkeypatch.setattr(vlt, "un_cambio", lambda *a: armados.append(a[0].id) or un_cambio(*a))
    productos = [_producto(i) for i in range(1, 200)] + [_producto(200, precio_actual=None)]
    db = _BaseDeLaPiloto(productos, [_LACTEOS, _PILOTO])
    r = asyncio.run(vlt.cambios_de_precio(db, 7, date(2026, 12, 8)))

    # Nunca la fila entera: solo las columnas que se usan, y el nombre (lo más pesado) solo de lo que se muestra.
    assert db.enteras == 0
    assert set().union(*db.columnas) <= {"id", "watchlist_id", "tienda", "nombre", "sucursal_nombre",
                                         "precio_actual", "moneda"}
    assert db.con_nombre == vlt.MAX_CAMBIOS and armados == [x for x in armados][:vlt.MAX_CAMBIOS]
    assert len(armados) == vlt.MAX_CAMBIOS
    # Lo que no pudo cambiar esta semana (el cambio de hace un mes, los que tienen un solo precio) ni se lee.
    assert db.leidos[0] == 102
    # Lo mismo que contaba antes: 60 bajaron, 30 subieron y uno cambió de moneda; lo más nuevo primero.
    assert (r["desde"], r["total"], r["bajaron"], r["subieron"]) == ("2026-12-08", 91, 60, 30)
    assert len(r["cambios"]) == vlt.MAX_CAMBIOS
    primero = r["cambios"][0]
    assert primero == {"lista": "Piloto relacionados", "cadena": "Disco", "nombre": "Leche entera Conaprole 1 L (101)",
                       "antes": 3.0, "moneda_antes": "USD", "ahora": 100.0, "moneda": "UYU", "el": "2026-12-14",
                       "sentido": "cambió de moneda", "sucursal": "Disco Pocitos"}
    assert [c["nombre"] for c in r["cambios"][1:3]] == ["Leche entera Conaprole 1 L (90)",
                                                        "Leche entera Conaprole 1 L (89)"]
    assert {c["sentido"] for c in r["cambios"][1:]} == {"subió"} and r["cambios"][1]["antes"] == 80.0


def test_sin_cambios_en_la_semana_no_lee_ningun_producto(monkeypatch):
    from app.services import relacionados

    async def nada(_db, *_condiciones):
        return {7: (120.0, "UYU", datetime(2026, 11, 15, tzinfo=_UTC))}      # solo uno de hace un mes

    monkeypatch.setattr(relacionados, "ultimos_dos_precios", nada)
    db = _BaseDeLaPiloto([_producto(7)], [_PILOTO])
    r = asyncio.run(vlt.cambios_de_precio(db, 7, date(2026, 12, 8)))
    assert r == {"desde": "2026-12-08", "total": 0, "bajaron": 0, "subieron": 0, "cambios": []}
    assert db.columnas == [] and db.enteras == 0
    # Una lista que no es de las activas de quien escribe.
    assert "no está entre las activas" in asyncio.run(vlt.cambios_de_precio(_BaseVacia(), 7, date(2026, 12, 8), 99))["error"]


def test_ver_una_lista_tampoco_lee_los_productos_enteros(monkeypatch):
    from app.services import lista_por_paginas, relacionados

    async def sin_antes(_db, _ids):
        return {}

    async def la_pagina(_db, _lista_id, _user_id, _vista, _pagina, _por_pagina):
        return [33], 1, None

    async def las_relaciones(_db, ids):
        return [{"id": 33, "codigo": "R-000033", "ti_sku": "370", "ti_nombre": "Leche entera Conaprole 1 L",
                 "ti_precio": 54.0, "ti_moneda": "UYU"}]

    monkeypatch.setattr(relacionados, "precios_anteriores", sin_antes)
    monkeypatch.setattr(lista_por_paginas, "ids_de_la_pagina", la_pagina)
    monkeypatch.setattr(lista_por_paginas, "relaciones_por_id", las_relaciones)
    productos = [_producto(i) for i in range(90, 120)]
    usadas = {"id", "relacion_id", "tienda", "nombre", "sucursal_nombre", "precio_actual", "moneda",
              "ultimo_chequeo", "coincidencia", "como"}
    # Una relacionada: los gemelos de los productos de Tienda de la página.
    db = _BaseDeLaPiloto(productos, [_PILOTO], abierta=_PILOTO)
    r = asyncio.run(vlt.ver_lista(db, 7, 15))
    assert db.enteras == 0 and set().union(*db.columnas) <= usadas
    assert r["productos_de_tienda"] == 1 and len(r["productos"][0]["gemelos"]) == 3        # el 99, el 100 y el 101
    assert r["productos"][0]["gemelos"][0] == {"cadena": "Disco", "nombre": "Leche entera Conaprole 1 L (99)",
                                               "precio": 100.0, "moneda": "UYU", "sucursal": "Disco Pocitos",
                                               "ultimo_chequeo": "2026-12-15", "coincidencia": 92,
                                               "como": "vos, con las fotos"}
    # Una de monitoreo.
    db = _BaseDeLaPiloto(productos, [_LACTEOS], abierta=_LACTEOS)
    r = asyncio.run(vlt.ver_lista(db, 7, 12))
    assert db.enteras == 0 and set().union(*db.columnas) <= usadas
    assert r["productos_total"] == 30 and r["productos"][0]["nombre"] == "Leche entera Conaprole 1 L (90)"


def test_las_listas_de_quien_escribe_sin_la_fila_entera(monkeypatch):
    from app.services import listas_livianas

    async def resumen(_db, ids):
        assert ids == [12, 15]
        return {12: {"cantidad_items": 14}, 15: {"cantidad_items": 32740, "cantidad_relaciones": 11722}}

    monkeypatch.setattr(listas_livianas, "resumen", resumen)
    db = _BaseDeLaPiloto([], [_LACTEOS, _PILOTO])
    listas = asyncio.run(vlt._listas(db, 7))
    assert db.listas_enteras == 0
    assert listas == [
        {"id": 12, "nombre": "Lácteos", "tipo": "monitoreo", "estado": "activa", "propia": True,
         "compartida_por": None, "hasta": "2026-12-31", "productos": 14, "de_tienda": 0},
        {"id": 15, "nombre": "Piloto relacionados", "tipo": "relacionada", "estado": "activa", "propia": False,
         "compartida_por": "Ana", "hasta": None, "productos": 32740, "de_tienda": 11722},
    ]


# ── El catálogo, simulado ─────────────────────────────────────────────────────

def _catalogo():
    from app.services import productos_ti as ti

    def p(sku, nombre, precio, oferta=None, marca=None):
        return ti.Producto(sku=sku, nombre=nombre, moneda="UYU", precio=precio, oferta=oferta, foto=None,
                           clave=ti.normalizar(nombre), marca=marca, seccion="Frescos > Lácteos")

    productos = [p("370", "Leche entera Conaprole 1 L", 54.0, 49.0, "Conaprole"),
                 p("371", "Leche descremada Conaprole 1 L", 54.0, None, "Conaprole")]
    return ti.Catalogo(productos=productos, por_sku={x.sku: x for x in productos},
                       actualizado=datetime(2026, 12, 15, 6, 0), cargado_en=0.0)


@pytest.fixture
def catalogo(monkeypatch):
    from app.services import productos_ti as ti

    cat = _catalogo()

    async def traer():
        return cat

    monkeypatch.setattr(ti, "catalogo", traer)
    monkeypatch.setattr(ti, "catalogo_si_esta", lambda: cat)
    return cat


def test_busca_en_el_catalogo(catalogo):
    r = asyncio.run(vlt.buscar_en_tienda("leche conaprole"))
    assert r["total"] == 2 and r["catalogo_del"] == "2026-12-15"
    por_sku = {p["sku"]: p for p in r["productos"]}
    assert por_sku["370"]["oferta"] == 49.0 and por_sku["370"]["marca"] == "Conaprole" and por_sku["371"]["oferta"] is None
    r = asyncio.run(vlt.buscar_en_tienda("370 999"))
    assert [p["sku"] for p in r["productos"]] == ["370"] and r["skus_que_no_estan"] == ["999"]
    assert "2 letras" in asyncio.run(vlt.buscar_en_tienda("a"))["error"]


def test_lo_que_se_ve_en_el_catalogo_lo_lee_del_catalogo(catalogo):
    texto = asyncio.run(vlt._a_la_vista(None, "productos_ti", {"buscado": "leche", "skus": ["0370", "999", "x"]}, []))
    # El precio sale del catálogo, no de lo que manda la pantalla; lo que no está, no se nombra.
    assert "- SKU 370 «Leche entera Conaprole 1 L»: UYU 54.0, oferta 49.0" in texto and "999" not in texto


def test_la_ficha_de_un_sku(catalogo, monkeypatch):
    from app.services import fichas

    async def de_skus(_db, skus):
        assert skus == ["370"]
        return {"370": [SimpleNamespace(grupo="GDU", codigo="123", nombre="Leche Conaprole entera 1L", como="persona"),
                        SimpleNamespace(grupo="ElDorado", codigo="9", nombre="Leche Conaprole", como="parecido")]}

    monkeypatch.setattr(fichas, "de_skus", de_skus)
    r = asyncio.run(vlt.ficha_de_cadenas(None, "0370"))
    assert r["producto"]["nombre"] == "Leche entera Conaprole 1 L"
    assert r["cadenas"][0] == {"cadena": "GDU (Disco, Devoto, Géant)", "codigo": "123", "nombre": "Leche Conaprole entera 1L",
                               "como": "Lo confirmó una persona", "confirmada": True}
    assert r["cadenas"][1]["confirmada"] is False and r["cadenas"][1]["cadena"] == "El Dorado"
    assert "solo números" in asyncio.run(vlt.ficha_de_cadenas(None, "leche"))["error"]


# ── La conversación, con el modelo simulado ───────────────────────────────────

class _Bloque(SimpleNamespace):
    pass


def _cliente_simulado(respuestas, pedidos):
    class Cliente:
        def __init__(self, *a, **k):
            self.messages = self

        async def create(self, **pedido):
            # Los mensajes como estaban al pedir (después se les suma la respuesta).
            pedidos.append({**pedido, "messages": list(pedido["messages"])})
            return respuestas.pop(0)

    return Cliente


def _respuesta(*bloques, parar="end_turn"):
    return SimpleNamespace(stop_reason=parar, usage=SimpleNamespace(input_tokens=100, output_tokens=20),
                           content=list(bloques))


def test_en_el_catalogo_busca_y_contesta(monkeypatch, catalogo):
    pedidos, usos = [], []
    respuestas = [
        _respuesta(_Bloque(type="tool_use", id="t1", name="buscar_en_tienda", input={"texto": "leche descremada"}),
                   parar="tool_use"),
        _respuesta(_Bloque(type="text", text="La descremada está a $ 54, sin oferta.")),
    ]

    async def registrar(_db, user_id, feature, *_a):
        usos.append((user_id, feature))

    async def memoria(_db, ambito):
        assert ambito == "precios"
        return ""

    monkeypatch.setattr(vlt.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(vlt.anthropic, "AsyncAnthropic", _cliente_simulado(respuestas, pedidos))
    monkeypatch.setattr(vlt, "log_ai_usage", registrar)
    monkeypatch.setattr(vlt.agentes, "memoria", memoria)
    r = asyncio.run(vlt.hablar("productos_ti", "¿a cuánto está la descremada?", [], None, DE_TIENDA,
                               {"buscado": "leche", "skus": ["370"]}))
    assert r["respuesta"] == "La descremada está a $ 54, sin oferta." and len(r["usage_items"]) == 2
    assert usos == [(7, "precios_valentina_productos_ti")] * 2
    primero = pedidos[0]
    assert primero["system"].startswith("Sos Valentina") and "SKU 370" in primero["system"]
    assert _nombres(primero["tools"]) == ["buscar_en_tienda", "ficha_de_cadenas", "buscar_precios"]
    devuelto = json.loads(pedidos[1]["messages"][-1]["content"][0]["content"])
    assert devuelto["total"] == 1 and devuelto["productos"][0]["sku"] == "371"


def test_en_las_listas_anota_lo_que_gasta_en_las_listas(monkeypatch):
    pedidos, usos = [], []

    async def registrar(_db, user_id, feature, *_a):
        usos.append(feature)

    async def memoria(_db, _ambito):
        return ""

    async def listas(_db, user_id):
        assert user_id == 7
        return LISTAS

    monkeypatch.setattr(vlt.settings, "ANTHROPIC_API_KEY", "x")
    monkeypatch.setattr(vlt.anthropic, "AsyncAnthropic",
                        _cliente_simulado([_respuesta(_Bloque(type="text", text="Tenés dos listas."))], pedidos))
    monkeypatch.setattr(vlt, "log_ai_usage", registrar)
    monkeypatch.setattr(vlt.agentes, "memoria", memoria)
    monkeypatch.setattr(vlt, "_listas", listas)
    r = asyncio.run(vlt.hablar("listas", "¿cuántas listas tengo?", [{"role": "user", "content": "hola"},
                                                                    {"role": "assistant", "content": "¡Hola!"}],
                               None, DE_LISTAS, {"pestana": "mias", "abiertas": [12]}))
    assert r["respuesta"] == "Tenés dos listas." and usos == ["precios_valentina_listas"]
    assert "abiertas: #12 «Lácteos»" in pedidos[0]["system"]
    assert [m["role"] for m in pedidos[0]["messages"]] == ["user", "assistant", "user"]


# ── La ruta ───────────────────────────────────────────────────────────────────

@pytest.fixture
def cliente(monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from slowapi import _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded

    from app.api.routes import precios as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    estado = {"usuario": DE_LISTAS, "usados": 0, "hablo": []}

    class Base:
        async def scalar(self, _q):
            return estado["usados"]

        async def commit(self):
            pass

        async def rollback(self):
            pass

    async def base():
        yield Base()

    async def hablar(pantalla, mensaje, historial, _db, usuario, contexto):
        estado["hablo"].append((pantalla, contexto))
        return {"respuesta": f"eco: {mensaje}", "usage_items": [
            {"provider": "anthropic", "model": vlt.settings.MODELO_IA, "input_tokens": 10, "output_tokens": 5}]}

    monkeypatch.setattr(vlt, "hablar", hablar)
    monkeypatch.setattr("app.core.config.settings.ANTHROPIC_API_KEY", "x")
    app = FastAPI()
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    limiter.reset()
    return TestClient(app), estado


def test_contesta_con_lo_que_se_ve(cliente):
    c, estado = cliente
    r = c.post("/precios/valentina/hablar", json={
        "pantalla": "listas", "mensaje": "¿qué bajó esta semana?", "historial": [],
        "contexto": {"pestana": "mias", "abiertas": [12], "cambios_desde": "2026-12-14"}})
    assert r.status_code == 200
    assert r.json()["respuesta"] == "eco: ¿qué bajó esta semana?" and r.json()["usage"]["total_tokens"] == 15
    pantalla, contexto = estado["hablo"][0]
    assert pantalla == "listas" and contexto["abiertas"] == [12] and contexto["cambios_desde"] == "2026-12-14"
    # Con un link roto también contesta (el día no se nombra: ver a_la_vista_en_listas).
    r = c.post("/precios/valentina/hablar", json={"pantalla": "listas", "mensaje": "hola",
                                                  "contexto": {"cambios_desde": "2026-13-45"}})
    assert r.status_code == 200


def test_pide_el_permiso_de_ia_y_el_de_la_pantalla(cliente):
    c, estado = cliente
    pregunta = {"pantalla": "listas", "mensaje": "hola"}
    estado["usuario"] = _usuario("precios.listas")                       # la pantalla, sin Valentina
    assert c.post("/precios/valentina/hablar", json=pregunta).status_code == 403
    estado["usuario"] = _usuario("ai.precios", "precios.productos_ti")   # Valentina, pero no las listas
    r = c.post("/precios/valentina/hablar", json=pregunta)
    assert r.status_code == 403 and "precios.listas" in r.json()["detail"]
    assert c.post("/precios/valentina/hablar", json={**pregunta, "pantalla": "productos_ti"}).status_code == 200
    assert c.post("/precios/valentina/hablar", json={**pregunta, "pantalla": "buscar"}).status_code == 422
    estado["usuario"] = _usuario(superusuario=True)
    assert c.post("/precios/valentina/hablar", json=pregunta).status_code == 200


def test_tiene_tope_por_dia(cliente):
    from app.api.routes import precios as rutas

    c, estado = cliente
    estado["usados"] = rutas.VALENTINA_POR_DIA
    r = c.post("/precios/valentina/hablar", json={"pantalla": "listas", "mensaje": "hola"})
    assert r.status_code == 429 and "Mañana seguimos" in r.json()["detail"]
    assert estado["hablo"] == []
