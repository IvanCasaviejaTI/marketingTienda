"""Lo que la gente le corrige a Valentina en Precios y en Finanzas le llega como señal.

Ivan (15/12/2026): «quiero conexión, aprendizaje». Valentina propone en la
plataforma (qué producto de otra cadena es el mismo, qué dice una factura) y
una persona decide. Cuando la persona la corrige o confirma lo que ella había
dudado, se anota en agente_senales y ella lo revisa en su rutina:

- Precios, al guardar los gemelos: guardó uno que ella dijo que no es
  («es_el_mismo») o destildó el que ella propuso («no_es_el_mismo»).
- Precios, en una relación: sacó un gemelo que ella había dado por el mismo.
- Finanzas, al confirmar una factura: cambió un campo de lo que ella leyó
  («factura_corregida»).

Lo que se acepta tal cual no enseña nada y no se anota. Las rutas se llaman
directo, con una base de mentira y `agentes.senal` simulada: no hace falta Postgres.
"""
import asyncio
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.routes import facturacion as rutas_facturacion
from app.api.routes import relacionados as rutas_relacionados
from app.api.routes import watchlist as rutas_watchlist
from app.services import agentes
from app.services import relacionados as rel_svc
from app.services.facturacion import documentos

PERSONA = SimpleNamespace(id=7, is_superuser=False, permissions=["precios.listas", "facturacion.upload"])


@pytest.fixture
def senales(monkeypatch):
    anotadas = []

    async def senal(ambito, tipo, detalle=None, user_id=None):
        anotadas.append((ambito, tipo, detalle, user_id))

    monkeypatch.setattr(agentes, "senal", senal)
    return anotadas


class BaseDeMentira:
    def __init__(self, item=None, relacion=None):
        self.item, self.relacion = item, relacion
        self.commits = 0
        self.borrados = []

    async def execute(self, _stmt):
        return SimpleNamespace(scalar_one_or_none=lambda: self.item)

    async def get(self, _modelo, _id):
        return self.relacion

    async def delete(self, objeto):
        self.borrados.append(objeto)

    async def commit(self):
        self.commits += 1

    async def refresh(self, _objeto):
        pass

    async def flush(self):
        pass

    def add(self, _objeto):
        pass


# ---------------------------------------------------------------------------
# Precios: guardar los gemelos (POST /relacionados)
# ---------------------------------------------------------------------------

TATA = {"tienda": "Ta-Ta", "nombre": "Coca-Cola Original 2 L Retornable", "precio": 142.0,
        "url": "https://www.tata.com.uy/coca-2l/p", "sku": "123"}
DORADO = {"tienda": "ElDorado", "nombre": "Refresco Coca Cola 2 Lts Retornable", "precio": 139.0,
          "url": "https://www.eldorado.com.uy/coca/p", "sku": "456"}
DORADO_OTRO = {"tienda": "ElDorado", "nombre": "Coca-Cola Zero 2 L Retornable", "sku": "789"}
TI = SimpleNamespace(sku="306915", nombre="COCA-COLA Original Retornable 2 L")


@pytest.fixture
def guardar(monkeypatch):
    """La ruta de guardar, con todo lo de la base y las cadenas de mentira."""
    async def catalogo():
        return None

    async def lista_propia(db, watchlist_id, user_id):
        return SimpleNamespace(id=watchlist_id, estado="activa", sucursales_referencia=None, nombre="Gaseosas")

    async def tal_cual(productos, referencias):
        return productos

    async def guardar_relacion(db, lista, p, **_k):
        return SimpleNamespace(id=1, codigo="R-000001")

    async def respuesta(db, rel):
        return {"relacion": {"codigo": rel.codigo}, "items": []}

    monkeypatch.setattr(rutas_relacionados, "_catalogo", catalogo)
    monkeypatch.setattr(rutas_relacionados, "_producto_ti", lambda cat, sku: TI)
    monkeypatch.setattr(rutas_relacionados, "_lista_propia", lista_propia)
    monkeypatch.setattr(rutas_relacionados, "_auditar", lambda *a, **k: None)
    monkeypatch.setattr(rutas_relacionados, "_respuesta", respuesta)
    monkeypatch.setattr(rel_svc, "ajustar_a_referencia", tal_cual)
    monkeypatch.setattr(rel_svc, "guardar_relacion", guardar_relacion)

    def correr(**pedido):
        payload = rutas_relacionados.GuardarRequest(ti_sku=TI.sku, watchlist_id=3, **pedido)
        db = BaseDeMentira()
        res = asyncio.run(rutas_relacionados.guardar(request=None, payload=payload, current_user=PERSONA, db=db))
        return res, db

    return correr


def test_guardar_uno_que_valentina_dijo_que_no_es_le_ensena_que_si(guardar, senales):
    res, db = guardar(productos=[{**TATA, "como": "ia", "ia": True},
                                 {**DORADO, "como": "parecido", "ia": False, "por_que": "otro tamaño"}])
    assert res["relacion"]["codigo"] == "R-000001" and db.commits == 1
    assert senales == [("precios", "es_el_mismo", {
        "ti": TI.nombre, "tienda": "ElDorado", "producto": DORADO["nombre"],
        "valentina_dijo": "no es el mismo: otro tamaño"}, PERSONA.id)]


def test_destildar_el_que_propuso_valentina_le_ensena_que_no_es(guardar, senales):
    guardar(productos=[{**TATA, "ia": True}, {**DORADO_OTRO, "url": "https://x.uy/zero/p", "ia": None}],
            descartados=[{**DORADO, "por_que": "misma foto y tamaño"}])
    assert senales == [("precios", "no_es_el_mismo", {
        "ti": TI.nombre, "tienda": "ElDorado", "producto": DORADO["nombre"],
        "valentina_dijo": "es el mismo: misma foto y tamaño", "eligio_en_cambio": DORADO_OTRO["nombre"]},
        PERSONA.id)]


def test_guardar_lo_que_propuso_valentina_tal_cual_no_anota_nada(guardar, senales):
    guardar(productos=[{**TATA, "como": "ia", "ia": True}, {**DORADO, "como": "codigo", "ia": None}])
    assert senales == []


def test_un_parecido_no_le_ensena_nada_de_gemelos(guardar, senales):
    # «Equivalente de otra marca» / «Buscar parecido»: ahí no se juzga si es el mismo.
    guardar(productos=[{**DORADO, "ia": False}], descartados=[TATA], parecido=True)
    assert senales == []


def test_las_senales_de_lo_guardado_son_puras():
    assert rel_svc.senales_al_guardar("X", [], []) == []
    assert rel_svc.senales_al_guardar("X", [{"tienda": "Ta-Ta", "nombre": "A", "ia": None}], []) == []
    [(tipo, detalle)] = rel_svc.senales_al_guardar("X", [], [{"tienda": "Disco", "nombre": "B"}])
    assert tipo == "no_es_el_mismo" and detalle == {"ti": "X", "tienda": "Disco", "producto": "B",
                                                    "valentina_dijo": "es el mismo"}


# ---------------------------------------------------------------------------
# Precios: sacar un gemelo de una relación (DELETE /watchlist/items/{id})
# ---------------------------------------------------------------------------

def _item(como, relacion_id=5):
    return SimpleNamespace(id=11, relacion_id=relacion_id, como=como, tienda="Ta-Ta",
                           nombre="Coca-Cola Original 2 L Retornable")


def _sacar(item):
    db = BaseDeMentira(item=item, relacion=SimpleNamespace(id=5, ti_nombre=TI.nombre))
    asyncio.run(rutas_watchlist.eliminar_item(item_id=item.id, current_user=PERSONA, db=db))
    assert db.borrados == [item] and db.commits == 1
    return db


def test_sacar_un_gemelo_que_valentina_dio_por_el_mismo_le_ensena_que_no_es(senales):
    _sacar(_item("ia"))
    _sacar(_item("revisar"))
    assert [(a, t) for a, t, _d, _u in senales] == [("precios", "no_es_el_mismo")] * 2
    assert senales[0][2] == {"ti": TI.nombre, "tienda": "Ta-Ta", "producto": "Coca-Cola Original 2 L Retornable",
                             "valentina_dijo": "es el mismo", "accion": "lo sacó de la relación"}
    assert senales[1][2]["valentina_dijo"] == "es el mismo (sin ver las dos fotos)"
    assert senales[0][3] == PERSONA.id


def test_sacar_lo_que_no_dijo_valentina_no_anota_nada(senales):
    for como in ("codigo", "parecido", "a_mano", "ficha", "foto", None):
        _sacar(_item(como))
    _sacar(_item("ia", relacion_id=None))  # de una lista de monitoreo, sin relación
    assert senales == []


# ---------------------------------------------------------------------------
# Finanzas: confirmar una factura (POST /facturacion/documentos/{id}/confirmar)
# ---------------------------------------------------------------------------

LEIDO = {"tipo_sugerido": "movimiento", "proveedor_marca": "Lácteos del Sur S.A.", "concepto": "Pauta",
         "monto": 85000.0, "moneda": "$", "fecha": "2026-11-03", "numero_factura": "A 001234",
         "confianza": "alta", "notas": ""}


def _llamar_confirmar(monkeypatch, leido, cuenta_activa=True, **cambios):
    """Llama a la ruta de confirmar con una base de mentira. Devuelve la
    respuesta (o la HTTPException), la base y lo que le llegó al servicio."""
    documento = SimpleNamespace(id=21, extraction_raw=leido, status="pendiente_revision")
    al_servicio = []

    async def doc(db, documento_id):
        return documento

    async def cuenta(db, cuenta_id):
        return SimpleNamespace(id=cuenta_id, activa=cuenta_activa)

    def confirmar(db, d, tipo, datos, uid):
        al_servicio.append(datos)
        return SimpleNamespace(id=99)

    monkeypatch.setattr(rutas_facturacion, "_get_documento_or_404", doc)
    monkeypatch.setattr(rutas_facturacion, "_get_cuenta_or_404", cuenta)
    monkeypatch.setattr(documentos, "confirmar_documento", confirmar)
    pedido = {"tipo": "movimiento", "monto": 85000, "moneda": "UYU", "concepto": "Pauta en góndola",
              "proveedor_marca": "LÁCTEOS DEL SUR S.A.", "numero_factura": "A 001234",
              "fecha": date(2026, 11, 3), "cuenta_id": 1, **cambios}
    payload = rutas_facturacion.ConfirmarDocumentoRequest(**pedido)
    db = BaseDeMentira()
    try:
        res = asyncio.run(rutas_facturacion.confirmar_documento(21, payload, current_user=PERSONA, db=db))
    except HTTPException as e:
        res = e
    return res, db, al_servicio


def _confirmar(monkeypatch, leido, **cambios):
    res, db, al_servicio = _llamar_confirmar(monkeypatch, leido, **cambios)
    assert res == {"tipo": cambios.get("tipo", "movimiento"), "id": 99} and db.commits == 1
    return al_servicio[0]


def test_confirmar_una_factura_corregida_le_dice_que_campos_cambio(monkeypatch, senales):
    _confirmar(monkeypatch, LEIDO, monto=58000, fecha=date(2026, 11, 30), moneda="USD")
    assert senales == [("finanzas", "factura_corregida", {
        "documento_id": 21, "confianza": "alta",
        "campos": {"monto": {"leyo": 85000.0, "quedo": 58000.0},
                   "moneda": {"leyo": "$", "quedo": "USD"},
                   "fecha": {"leyo": "2026-11-03", "quedo": "2026-11-30"}},
    }, PERSONA.id)]


def test_confirmar_lo_que_leyo_valentina_tal_cual_no_anota_nada(monkeypatch, senales):
    # «$» es UYU, mayúsculas y espacios no cuentan, el concepto es libre: nada se corrigió.
    _confirmar(monkeypatch, LEIDO)
    assert senales == []


def test_completar_lo_que_valentina_no_leyo_no_es_corregirla(monkeypatch, senales):
    _confirmar(monkeypatch, {**LEIDO, "numero_factura": None}, numero_factura="A 999")
    _confirmar(monkeypatch, None)  # no pudo leer el PDF: la persona lo cargó a mano
    assert senales == []


def test_el_tipo_y_la_vigencia_tambien_cuentan():
    leido = {**LEIDO, "tipo_sugerido": "canje", "vigencia_hasta": "2027-01-31"}
    cambios = documentos.campos_corregidos(leido, {"tipo": "movimiento", "proveedor_marca": "Lácteos del Sur S.A.",
                                                   "monto": 85000, "moneda": "UYU", "fecha": "2026-11-03",
                                                   "numero_factura": "A 001234", "vigencia_hasta": None})
    assert cambios == {"tipo": {"leyo": "canje", "quedo": "movimiento"},
                       "vigencia_hasta": {"leyo": "2027-01-31", "quedo": None}}
    assert documentos.campos_corregidos({**LEIDO, "moneda": "U$S"}, {**LEIDO, "tipo": "movimiento",
                                                                     "moneda": "USD"}) == {}


# ---------------------------------------------------------------------------
# Finanzas: lo que no se puede confirmar (H-187). Una factura en una cuenta
# desactivada o en una moneda que no es UYU ni USD sumaba mal en el tablero.
# ---------------------------------------------------------------------------

def test_una_moneda_que_no_es_uyu_ni_usd_no_se_guarda(monkeypatch, senales):
    res, db, al_servicio = _llamar_confirmar(monkeypatch, LEIDO, moneda="XXX")
    assert isinstance(res, HTTPException) and res.status_code == 422
    assert res.detail == "La moneda tiene que ser UYU (pesos) o USD (dólares)"
    assert db.commits == 0 and al_servicio == [] and senales == []


def test_una_cuenta_desactivada_no_recibe_facturas(monkeypatch, senales):
    res, db, al_servicio = _llamar_confirmar(monkeypatch, LEIDO, cuenta_activa=False)
    assert isinstance(res, HTTPException) and res.status_code == 422
    assert res.detail == "Esa cuenta está desactivada: elegí una cuenta activa"
    assert db.commits == 0 and al_servicio == [] and senales == []


@pytest.mark.parametrize("escrita, guardada", [("U$S", "USD"), ("$", "UYU"), (" dólares ", "USD"),
                                               ("usd", "USD"), ("", "UYU")])
def test_la_moneda_se_guarda_por_su_codigo(monkeypatch, senales, escrita, guardada):
    assert _confirmar(monkeypatch, LEIDO, moneda=escrita)["moneda"] == guardada


def test_sin_moneda_es_uyu(monkeypatch, senales):
    pedido = {"tipo": "movimiento", "monto": 1, "concepto": "Pauta", "fecha": date(2026, 11, 3), "cuenta_id": 1}
    assert rutas_facturacion.ConfirmarDocumentoRequest(**pedido).moneda == "UYU"
    assert _confirmar(monkeypatch, LEIDO)["moneda"] == "UYU"


def test_moneda_valida_es_pura():
    assert documentos.moneda_valida(None) == "UYU"
    assert documentos.moneda_valida("  ") == "UYU"
    assert documentos.moneda_valida("$U") == "UYU"
    assert documentos.moneda_valida("Dolares") == "USD"
    for mala in ("EUR", "XXX", "€"):
        with pytest.raises(ValueError):
            documentos.moneda_valida(mala)


@pytest.mark.parametrize("tipo", ["movimiento", "canje"])
def test_el_servicio_guarda_el_codigo_y_no_lo_escrito(tipo):
    agregados = []
    db = SimpleNamespace(add=agregados.append)
    documento = SimpleNamespace(id=21, status="pendiente_revision")
    payload = {"tipo_movimiento": "salida", "monto": 10, "moneda": "U$S", "concepto": "Pauta",
               "fecha": date(2026, 11, 3), "cuenta_id": 1}
    registro = documentos.confirmar_documento(db, documento, tipo, payload, 7)
    assert registro.moneda == "USD" and agregados == [registro]
    with pytest.raises(ValueError):
        documentos.confirmar_documento(db, SimpleNamespace(id=22, status="pendiente_revision"), tipo,
                                       {**payload, "moneda": "EUR"}, 7)
