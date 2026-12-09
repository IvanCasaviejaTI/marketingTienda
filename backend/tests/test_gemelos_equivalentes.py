"""«Buscar gemelos» con indicaciones para Doña Tina (Ivan, 09/12/2026, por non
food): además del mismo producto, un «Equivalente de otra marca» (los aires
acondicionados), con lo que Doña Tina tiene que tener en cuenta.

- Sin el permiso de Doña Tina, las indicaciones son las frases de búsqueda y
  nadie juzga: no viene nada sugerido.
- Con el permiso, Doña Tina arma las frases y dice de cada candidato si sirve
  y por qué. Si no contesta, se busca con las indicaciones.
- Lo que se elige se guarda como un «parecido»: a mano y sin ir a la ficha.

Doña Tina y las cadenas son de mentira: nada sale a internet. La API, con
una base Postgres (TEST_DATABASE_URL; sin eso se saltea).
"""
import asyncio
import io
import json
import os
import uuid
from datetime import datetime, timezone

import pytest

from app.services import productos_ti as ti
from app.services import relacionados as r

NOMBRE = "Aire Acondicionado MIDEA Split 12000 BTU Inverter Frío/Calor"
FEED = (
    "id;title;price;sale_price;image_link;gtin;brand\r\n"
    f'625999;"{NOMBRE}";"UYU 25990";;"https://prod-resize.tiendainglesa.com.uy/images/large/P625999-1.jpg?1";'
    '7891234567895;"Midea"\r\n'
)
INDICACIONES = "Split 12.000 BTU inverter frío/calor, cualquier marca"
FRASES_SIN_IA = ["split 12000 btu inverter frio", "aire acondicionado split"]


def _aire(tienda: str, sku: str, nombre: str, precio: float) -> dict:
    return {"tienda": tienda, "nombre": nombre, "precio": precio, "precio_lista": None, "sku": sku, "barcode": None,
            "marca": None, "moneda": "UYU", "url": f"https://{tienda.lower()}.prueba/{sku}", "sucursal_id": None,
            "sucursal_nombre": None, "tienda_real": None}


SAMSUNG = _aire("Fama", "1", "Aire Acondicionado Split Samsung 12000 BTU Inverter Frío Calor", 23990)
PHILCO = _aire("Fama", "2", "Aire Acondicionado Split Philco 9000 BTU", 14990)
JAMES = _aire("Estación Hogar", "3", "Aire acondicionado split inverter 12000 BTU James", 21990)


def _catalogo() -> ti.Catalogo:
    return ti.leer_catalogo(io.StringIO(FEED, newline=""), datetime(2026, 12, 9, tzinfo=timezone.utc))


def _buscador(frases_que_traen: set[str], llamadas: list | None = None):
    async def buscar(frase, cadena):
        if llamadas is not None:
            llamadas.append((frase, cadena))
        if frase not in frases_que_traen:
            return []
        return [dict(x) for x in (SAMSUNG, PHILCO, JAMES) if x["tienda"] == cadena]
    return buscar


@pytest.fixture
def sin_internet(monkeypatch):
    """Las fotos, de mentira."""
    async def foto(url, sku=None, nombre=None):
        return f"https://fotos.prueba/{sku}.jpg"

    async def miniatura(url, agente=None):
        return b"jpeg" if url else None

    monkeypatch.setattr(r, "foto_de_publicacion", foto)
    monkeypatch.setattr(r, "miniatura_de", miniatura)
    monkeypatch.setattr(r, "_cache_miniaturas", r.OrderedDict())
    monkeypatch.setattr(r, "_lado_a_lado", lambda izquierda, derecha: b"junta")


def _dona_tina(monkeypatch, frases=None, falla=False):
    """Doña Tina de mentira: arma `frases` y dice que no sirve lo de 9000 BTU."""
    preguntas = []

    async def preguntar(bloques, max_tokens):
        preguntas.append(bloques)
        if falla:
            raise RuntimeError("sin red")
        texto = " ".join(b["text"] for b in bloques if b["type"] == "text")
        if '{"frases"' in texto:
            return json.dumps({"frases": frases}), 300, 40
        resultados = []
        for b in bloques:
            if b["type"] == "text" and b["text"][:3].rstrip(". ").isdigit():
                no = "9000" in b["text"]
                resultados.append({"n": int(b["text"].split(".")[0]), "equivalente": not no,
                                   "por_que": "es de 9000 BTU" if no else "12000 BTU inverter, frío y calor"})
        return json.dumps({"resultados": resultados}), 1500, 120

    monkeypatch.setattr(r, "_preguntar_a_dona_tina", preguntar)
    return preguntas


# ── Las frases ───────────────────────────────────────────────────────────────

def test_las_frases_sin_dona_tina_salen_de_las_indicaciones():
    assert r.frases_de_indicaciones(INDICACIONES, NOMBRE, "Midea") == FRASES_SIN_IA
    # El relleno no se busca; lo que habla de la marca, tampoco.
    assert r.frases_de_indicaciones("tiene que ser inverter; de 12.000 BTU\nno importa la marca", NOMBRE, "Midea") == [
        "inverter", "12000 btu", "aire acondicionado split"]
    # Sin indicaciones, lo que es el producto.
    assert r.frases_de_indicaciones(None, "Fábrica de Hielo MIDEA MDICE12FZG30", "Midea") == ["fabrica hielo"]
    # Hasta FRASES_EQUIVALENTES, y lo que es el producto nunca queda afuera.
    muchas = r.frases_de_indicaciones("uno dos, tres cuatro, cinco seis, siete ocho, nueve diez", NOMBRE, "Midea")
    assert len(muchas) == r.FRASES_EQUIVALENTES and muchas[-1] == "aire acondicionado split"


# ── Buscar equivalentes ──────────────────────────────────────────────────────

def test_equivalentes_sin_dona_tina(sin_internet):
    cat = _catalogo()
    llamadas = []
    res = asyncio.run(r.buscar_equivalentes(
        cat.por_sku["625999"], ["Fama", "Estación Hogar", "GDU"], indicaciones=INDICACIONES, usar_ia=False,
        buscar=_buscador({FRASES_SIN_IA[0]}, llamadas),
    ))
    assert res["modo"] == "equivalente" and res["ia"] == "sin_permiso" and res["usage_items"] == []
    assert res["frases"] == res["consultas"] == FRASES_SIN_IA
    assert {f for f, _ in llamadas} == set(FRASES_SIN_IA)
    assert {c["sku"] for c in res["candidatos"]} == {"1", "2", "3"}
    # Sin juicio no hay sugeridos: elige la persona. Y se guardan a mano.
    assert not any(c["sugerido"] for c in res["candidatos"])
    assert all(c["como"] == "a_mano" and c["ia"] is None and c["imagen"] for c in res["candidatos"])
    fama = [c for c in res["candidatos"] if c["tienda"] == "Fama"]
    assert fama[0]["sku"] == "1"  # el más parecido a lo que se buscó, primero
    assert res["sin_encontrar"] == ["GDU"] and res["sin_tiempo"] == []


def test_equivalentes_con_dona_tina(monkeypatch, sin_internet):
    preguntas = _dona_tina(monkeypatch, frases=["Aire acondicionado 12.000 BTU inverter", "split inverter 12000", "x"])
    cat = _catalogo()
    res = asyncio.run(r.buscar_equivalentes(
        cat.por_sku["625999"], ["Fama", "Estación Hogar"], indicaciones=INDICACIONES, usar_ia=True,
        buscar=_buscador({"aire acondicionado 12000 btu inverter"}),
    ))
    # Sus frases, prolijas (sin las que no dicen nada).
    assert res["frases"] == ["aire acondicionado 12000 btu inverter", "split inverter 12000"]
    assert res["ia"] == "usada" and len(res["usage_items"]) == 2
    por_sku = {c["sku"]: c for c in res["candidatos"]}
    assert por_sku["1"]["ia"] is True and por_sku["1"]["sugerido"] and por_sku["3"]["sugerido"]
    assert por_sku["2"]["ia"] is False and por_sku["2"]["por_que"] == "es de 9000 BTU" and not por_sku["2"]["sugerido"]
    # A las dos preguntas les llegan las indicaciones; la segunda pide equivalentes, no el mismo.
    assert INDICACIONES in preguntas[0][0]["text"]
    juicio = " ".join(b["text"] for b in preguntas[1] if b["type"] == "text")
    assert "EQUIVALENTE" in juicio and INDICACIONES in juicio and "EXACTAMENTE" not in juicio


def test_si_dona_tina_no_contesta_se_busca_con_las_indicaciones(monkeypatch, sin_internet):
    _dona_tina(monkeypatch, falla=True)
    cat = _catalogo()
    res = asyncio.run(r.buscar_equivalentes(
        cat.por_sku["625999"], ["Fama"], indicaciones=INDICACIONES, usar_ia=True,
        buscar=_buscador({FRASES_SIN_IA[0]}),
    ))
    assert res["frases"] == FRASES_SIN_IA and res["ia"] == "fallo"
    assert res["candidatos"] and not any(c["sugerido"] for c in res["candidatos"])


def test_el_mismo_producto_sigue_igual(monkeypatch, sin_internet):
    """Mirar con Doña Tina sin `equivalente` pregunta lo de siempre."""
    preguntas = []

    async def preguntar(bloques, max_tokens):
        preguntas.append(bloques)
        return json.dumps({"resultados": [{"n": 1, "mismo": True, "foto": "igual"}]}), 10, 10

    monkeypatch.setattr(r, "_preguntar_a_dona_tina", preguntar)
    veredictos, _ = asyncio.run(r.mirar_con_dona_tina({"nombre": NOMBRE}, None, [SAMSUNG], [None]))
    assert veredictos == {0: {"mismo": True, "foto": "igual", "por_que": None}}
    texto = " ".join(b["text"] for b in preguntas[0] if b["type"] == "text")
    assert "EXACTAMENTE el mismo producto" in texto and "EQUIVALENTE" not in texto


# ── La API ───────────────────────────────────────────────────────────────────

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


@con_base
def test_buscar_y_guardar_equivalentes_sin_tocar_la_ficha(monkeypatch, sin_internet):
    import httpx
    from sqlalchemy import func, select
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.core.security import create_access_token, hash_password
    from app.main import app
    from app.models.ficha_cadena import FichaCadena
    from app.models.user import User

    llamadas = []
    monkeypatch.setattr(r, "buscar_en_una", _buscador({FRASES_SIN_IA[0]}, llamadas))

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
        ti._catalogo = _catalogo()
        ti._catalogo.cargado_en = ti._reloj()
        try:
            async with Sesion() as s:
                ahora = datetime.now(timezone.utc)
                ivan = User(email=f"ivan.{uuid.uuid4().hex[:8]}@prueba-equivalentes.test", full_name="ivan",
                            hashed_password=hash_password("Clave-de-prueba-1"), permissions=["precios.listas"],
                            mundos=["tienda_inglesa"], is_active=True, is_superuser=False,
                            must_change_password=False, password_changed_at=ahora)
                s.add(ivan)
                await s.commit()
                fichas_antes = (await s.execute(select(func.count()).select_from(FichaCadena))).scalar_one()
            como = {"Authorization": f"Bearer {create_access_token(ivan.id)}"}
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
                res = await http.post("/api/v1/relacionados/gemelos", headers=como, json={
                    "ti_sku": "625999", "cadenas": ["Fama", "Estación Hogar"], "modo": "equivalente",
                    "indicaciones": INDICACIONES,
                })
                assert res.status_code == 200, res.text
                datos = res.json()
                # Sin el permiso de Doña Tina: con las indicaciones y sin juicio.
                assert datos["modo"] == "equivalente" and datos["ia"] == "sin_permiso" and datos["frases"] == FRASES_SIN_IA
                assert {c["sku"] for c in datos["candidatos"]} == {"1", "2", "3"}
                assert {f for f, _ in llamadas} == set(FRASES_SIN_IA)

                # Se guardan como un parecido, en una lista nueva.
                elegidos = [c for c in datos["candidatos"] if c["sku"] in ("1", "3")]
                g = await http.post("/api/v1/relacionados", headers=como, json={
                    "ti_sku": "625999", "nueva_lista": "Aires acondicionados", "parecido": True,
                    "productos": [{k: v for k, v in c.items() if k in (
                        "tienda", "nombre", "precio", "moneda", "sku", "url", "termino", "imagen")} | {"como": "a_mano"}
                        for c in elegidos],
                })
                assert g.status_code == 201, g.text
                assert g.json()["lista_nombre"] == "Aires acondicionados"
                assert {it["como"] for it in g.json()["items"]} == {"a_mano"}

                # Más de 300 letras de indicaciones, no.
                largo = await http.post("/api/v1/relacionados/gemelos", headers=como, json={
                    "ti_sku": "625999", "modo": "equivalente", "indicaciones": "x" * 301})
                assert largo.status_code == 422

                # Buscar en Tienda con una sola letra: un aviso, no un error del servidor.
                una = await http.get("/api/v1/relacionados/ti-buscar", headers=como, params={"q": "a"})
                assert una.status_code == 400 and "2 letras" in una.json()["detail"]
            async with Sesion() as s:
                # Un equivalente no es el mismo producto: la ficha de cadenas no se toca.
                assert (await s.execute(select(func.count()).select_from(FichaCadena))).scalar_one() == fichas_antes
        finally:
            ti._catalogo = catalogo_antes
            limiter.enabled = limite_antes
            app.dependency_overrides.pop(get_db, None)
            await trans.rollback()
            await conn.close()
            await engine.dispose()

    asyncio.run(correr())
