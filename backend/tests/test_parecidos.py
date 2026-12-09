"""«Buscar parecido» en «Mi surtido» (Ivan, 09/12/2026): cuando a una cadena
le falta un producto del surtido, hasta 6 de esa cadena que sirven igual
(otra marca u otro envase). Ver app/services/parecidos.py.

Las cadenas y las fotos se reemplazan con respuestas armadas como las de
verdad (Disco y Ta-Ta, 09/12/2026): nada sale a internet. Al final, la API
con una base Postgres (TEST_DATABASE_URL; sin eso se saltea): buscar y
guardar el elegido, que entra «a mano» a la lista y NO a la ficha de cadenas.
"""
import asyncio
import io
import os
import uuid
from datetime import datetime, timezone

import pytest

from app.services import parecidos
from app.services import productos_ti as ti
from app.services import relacionados as rel_svc

SUPREMA = "Suprema de Pollo GRANJA TRES ARROYOS (kg)"


def test_el_nombre_generico_no_lleva_la_marca_ni_el_tamano():
    casos = {
        SUPREMA: "suprema de pollo",
        "Arroz MEDIO GRANO 1 kg": "arroz",
        "Huevos Colorados DOÑA CLARA (15 un.)": "huevos colorados",
        "Aceite de Girasol VALLE DEL SOL 900 ml": "aceite de girasol",
        "Queso Magro sin Sal TIENDA INGLESA (kg)": "queso magro sin sal",
        "Zanahoria DE LA CHACRA 1 kg": "zanahoria",
        "Yogur Bebible Light de Durazno BIOTOP 1.2 L": "yogur bebible light",
    }
    assert {n: parecidos.nombre_generico(n) for n in casos} == casos
    # La marca de Tienda también sale aunque no esté en mayúsculas.
    assert parecidos.nombre_generico("Banana Dole Ecuador (kg)", "Dole") == "banana ecuador"


def test_si_dice_mucho_tambien_con_menos_palabras():
    assert parecidos.consultas_de("Leche CONAPROLE Ultrapasteurizada Descremada Sachet 1 L", "Conaprole") == [
        "leche ultrapasteurizada descremada", "leche ultrapasteurizada"]
    assert parecidos.consultas_de(SUPREMA, None) == ["suprema de pollo"]


def _fila(tienda, nombre, precio, sku, sucursal):
    return {"tienda": tienda, "nombre": nombre, "precio": precio, "precio_lista": None, "moneda": "UYU", "sku": sku,
            "barcode": None, "marca": None, "url": f"https://www.disco.com.uy/product/p/{sku}?sc={sucursal}",
            "sucursal_id": sucursal, "sucursal_nombre": f"Sucursal {sucursal}"}


def _buscador(respuestas, pedidos):
    async def buscar(termino, cadena):
        pedidos.append((termino, cadena))
        if isinstance(respuestas, Exception):
            raise respuestas
        return respuestas.get(termino, [])
    return buscar


async def _foto(url, sku=None, nombre=None):
    return f"https://fotos.prueba/{sku}.jpg"


# Lo que trae Disco para «suprema de pollo» (09/12/2026), en la de referencia (101) y en otra.
DISCO = [
    _fila("Disco", "Suprema de pollo congelada 500 g", 379, "301", "101"),
    _fila("Disco", "Suprema", 659, "302", "101"),
    _fila("Disco", "Filet de Suprema", 675, "303", "101"),
    _fila("Disco", "Suprema pollo al limón x 300g", 509, "304", "101"),
    _fila("Disco", "Supreme de Pollo SADIA 960 g", 436, "305", "101"),
    _fila("Disco", "Suprema de pollo marinada", 520, "306", "117"),   # no está en la de referencia: sin precio
    _fila("Disco", "Pollo entero", 189, "307", "101"),
    _fila("Devoto", "Suprema de pollo congelada 500 g", 379, "301", "3001"),   # otra cadena: no
    _fila("Disco", "Suprema de pollo Tres Arroyos", 690, "399", "101"),        # ya está en la lista
]


def test_hasta_seis_de_esa_cadena_primero_los_que_tienen_precio_y_sin_repetir():
    pedidos = []
    r = asyncio.run(parecidos.buscar_parecidos(
        ti_nombre=SUPREMA, ti_marca=None, tienda="Disco", referencias=None, ya_estan={"399"},
        buscar=_buscador({"suprema de pollo": DISCO}, pedidos), foto=_foto,
    ))
    assert r["termino"] == "suprema de pollo"
    assert pedidos == [("suprema de pollo", "GDU")]   # Disco se busca en GDU (las tres juntas)
    nombres = [o["nombre"] for o in r["opciones"]]
    assert len(nombres) == parecidos.TOPE_OPCIONES and "Suprema de pollo Tres Arroyos" not in nombres
    assert all(o["tienda"] == "Disco" for o in r["opciones"])
    assert nombres[0] == "Suprema de pollo congelada 500 g"   # el más parecido, con precio
    # Hay seis con precio en la sucursal de la lista: la que no tiene precio ahí queda afuera.
    assert "Suprema de pollo marinada" not in nombres and all(o["precio"] for o in r["opciones"])
    # Con el precio y la sucursal de referencia de la lista, y su foto.
    primera = r["opciones"][0]
    assert (primera["precio"], primera["sucursal_id"], primera["imagen"]) == (379, "101", "https://fotos.prueba/301.jpg")


def test_la_que_no_tiene_precio_en_la_sucursal_de_la_lista_va_al_final():
    r = asyncio.run(parecidos.buscar_parecidos(
        ti_nombre=SUPREMA, ti_marca=None, tienda="Disco", referencias=None, ya_estan=set(),
        buscar=_buscador({"suprema de pollo": [DISCO[5], DISCO[0], DISCO[6]]}, []), foto=_foto,
    ))
    assert [(o["nombre"], o["precio"]) for o in r["opciones"]] == [
        ("Suprema de pollo congelada 500 g", 379), ("Pollo entero", 189), ("Suprema de pollo marinada", None)]


def test_si_trae_poco_prueba_con_menos_palabras():
    pedidos = []
    leche = "Leche CONAPROLE Ultrapasteurizada Descremada Sachet 1 L"
    r = asyncio.run(parecidos.buscar_parecidos(
        ti_nombre=leche, ti_marca="Conaprole", tienda="Ta-Ta", referencias=None, ya_estan=set(),
        buscar=_buscador({"leche ultrapasteurizada": [
            _fila("Ta-Ta", "Leche Ultra Descremada Conaprole 1 L", 52, "1", "tatauymontevideo")]}, pedidos),
        foto=_foto,
    ))
    assert [t for t, _ in pedidos] == ["leche ultrapasteurizada descremada", "leche ultrapasteurizada"]
    assert [o["nombre"] for o in r["opciones"]] == ["Leche Ultra Descremada Conaprole 1 L"]


def test_si_la_cadena_no_contesta_no_es_que_no_haya():
    with pytest.raises(RuntimeError):
        asyncio.run(parecidos.buscar_parecidos(
            ti_nombre=SUPREMA, ti_marca=None, tienda="Ta-Ta", referencias=None, ya_estan=set(),
            buscar=_buscador(RuntimeError("Ta-Ta no contestó"), []), foto=_foto,
        ))


def test_una_foto_que_no_llega_no_frena_las_opciones():
    async def sin_foto(url, sku=None, nombre=None):
        raise TimeoutError

    r = asyncio.run(parecidos.buscar_parecidos(
        ti_nombre=SUPREMA, ti_marca=None, tienda="Disco", referencias=None, ya_estan=set(),
        buscar=_buscador({"suprema de pollo": DISCO[:2]}, []), foto=sin_foto,
    ))
    assert [o["imagen"] for o in r["opciones"]] == [None, None]


# ── La API ───────────────────────────────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")
FEED = "id;title;price;sale_price;image_link;gtin;brand\r\n" f'67702;"{SUPREMA}";"UYU 699";;;;"Tres Arroyos"\r\n'


@con_base
def test_buscar_y_guardar_un_parecido_sin_tocar_la_ficha(monkeypatch):
    import httpx
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.ficha_cadena import FichaCadena
    from app.models.relacion import Relacion
    from app.models.user import User
    from app.models.watchlist import Watchlist
    from app.models.watchlist_item import WatchlistItem

    pedidos = []
    monkeypatch.setattr(rel_svc, "buscar_en_una", _buscador({"suprema de pollo": DISCO}, pedidos))
    monkeypatch.setattr(rel_svc, "foto_de_publicacion", _foto)

    async def correr():
        engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
        conn = await engine.connect()
        trans = await conn.begin()
        Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")

        async def get_db_de_prueba():
            async with Sesion() as s:
                yield s
                await s.commit()

        app.dependency_overrides[get_db] = get_db_de_prueba
        limite_antes, limiter.enabled = limiter.enabled, False
        catalogo_antes = ti._catalogo
        ti._catalogo = ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 9, tzinfo=timezone.utc))
        ti._catalogo.cargado_en = ti._reloj()
        try:
            async with Sesion() as s:
                sufijo, ahora = uuid.uuid4().hex[:8], datetime.now(timezone.utc)

                def persona(nombre):
                    u = User(email=f"{nombre}.{sufijo}@prueba-parecidos.test", full_name=nombre,
                             hashed_password=hash_password("Clave-de-prueba-1"), permissions=["precios.listas"],
                             mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                             must_change_password=False, password_changed_at=ahora)
                    s.add(u)
                    return u

                ivan, otra = persona("ivan"), persona("otra")
                await s.flush()
                lista = Watchlist(user_id=ivan.id, nombre="Mi surtido", fecha_inicio=ahora.date(), tipo="relacionada")
                s.add(lista)
                await s.flush()
                rel = Relacion(watchlist_id=lista.id, ti_sku="67702", ti_nombre=SUPREMA, creado_por_id=ivan.id, cantidad=1.2)
                s.add(rel)
                await s.flush()
                s.add(WatchlistItem(watchlist_id=lista.id, tienda="Disco", sku="399", nombre="Suprema de pollo Tres Arroyos",
                                    termino_busqueda="399", url="https://www.disco.com.uy/product/p/399?sc=101",
                                    precio_actual=690, moneda="UYU", sucursal_id="101", relacion_id=rel.id, como="a_mano"))
                await s.commit()
                fichas_antes = (await s.execute(select(func.count()).select_from(FichaCadena))).scalar_one()
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
                def como(u):
                    return {"Authorization": f"Bearer {create_access_token(u.id)}"}

                r = await http.post(f"/api/v1/relacionados/{rel.id}/parecidos", json={"tienda": "Disco"}, headers=como(ivan))
                assert r.status_code == 200, r.text
                cuerpo = r.json()
                assert cuerpo["termino"] == "suprema de pollo" and len(cuerpo["opciones"]) == 6
                assert "399" not in {o["sku"] for o in cuerpo["opciones"]}   # el que ya tiene, no
                # De otra persona no se puede (ni buscar ni ver que existe).
                ajena = await http.post(f"/api/v1/relacionados/{rel.id}/parecidos", json={"tienda": "Disco"}, headers=como(otra))
                assert ajena.status_code == 404

                elegido = cuerpo["opciones"][0]
                g = await http.post("/api/v1/relacionados", headers=como(ivan), json={
                    "ti_sku": "67702", "watchlist_id": lista.id, "parecido": True,
                    "productos": [{k: v for k, v in elegido.items() if v is not None}],
                })
                assert g.status_code == 201, g.text
                nuevo = next(it for it in g.json()["items"] if it["sku"] == elegido["sku"])
                assert (nuevo["como"], nuevo["precio_actual"], nuevo["sucursal_id"]) == ("a_mano", 379, "101")
                # También a una lista nueva (09/12/2026: los «Equivalente de otra
                # marca» de «Buscar gemelos» se guardan así), y tampoco a la ficha.
                nueva = await http.post("/api/v1/relacionados", headers=como(ivan), json={
                    "ti_sku": "67702", "nueva_lista": "Otra", "parecido": True, "productos": [elegido]})
                assert nueva.status_code == 201, nueva.text
                assert nueva.json()["lista_nombre"] == "Otra" and nueva.json()["items"][0]["como"] == "a_mano"
            async with Sesion() as s:
                # Un parecido no es el mismo producto: la ficha de cadenas no se toca.
                assert (await s.execute(select(func.count()).select_from(FichaCadena))).scalar_one() == fichas_antes
        finally:
            ti._catalogo = catalogo_antes
            limiter.enabled = limite_antes
            app.dependency_overrides.pop(get_db, None)
            await trans.rollback()
            await conn.close()
            await engine.dispose()

    asyncio.run(correr())
