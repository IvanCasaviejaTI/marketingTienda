"""Finanzas: lo que no se puede guardar se dice en una frase, y no llega a la base.

- H-187: confirmar una factura con un monto negativo (o en cero) se guardaba y el tablero lo mostraba como «$500»
  positivo. El monto va siempre en positivo: si entra o sale plata lo da el tipo. La moneda inventada y la cuenta
  desactivada ya las frenaba la ruta (ver test_valentina_aprende_de_las_correcciones.py).
- H-188: por la API se creaba una cuenta en blanco («   »), que quedaba primera y elegida en el tablero, y se
  repetían nombres cambiando mayúsculas o tildes («Cuenta ñandú» y «CUENTA ÑANDÚ»).
- H-190: un carácter nulo en el nombre de una cuenta, un texto más largo que su columna o un id más grande que un
  integer de Postgres daban 500.

Las rutas se llaman directo, con una base de mentira: no hace falta Postgres.
"""
import asyncio
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.routes import facturacion as rutas
from app.services.facturacion import cuentas, documentos

PERSONA = SimpleNamespace(id=7, is_superuser=True, permissions=[])


def _cuenta(id_, nombre, activa=True):
    return SimpleNamespace(id=id_, nombre=nombre, activa=activa)


class _Scalars:
    def __init__(self, filas):
        self.filas = filas

    def scalars(self):
        return self

    def all(self):
        return self.filas


class BaseDeMentira:
    """Lo justo para las rutas de cuentas: listar (execute), buscar por id (get) y guardar."""

    def __init__(self, cuentas_existentes=()):
        self.cuentas = list(cuentas_existentes)
        self.agregadas = []
        self.commits = 0
        self.gets = []

    async def execute(self, _stmt):
        return _Scalars(self.cuentas)

    async def get(self, _modelo, id_):
        self.gets.append(id_)
        return next((c for c in self.cuentas if c.id == id_), None)

    def add(self, objeto):
        self.agregadas.append(objeto)

    async def flush(self):
        for objeto in self.agregadas:
            objeto.id = objeto.id or 100

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass

    async def refresh(self, _objeto):
        pass


def _llamar(corrutina):
    try:
        return asyncio.run(corrutina)
    except HTTPException as e:
        return e


# ---------------------------------------------------------------------------
# H-187: confirmar una factura
# ---------------------------------------------------------------------------

PEDIDO = {"tipo": "movimiento", "tipo_movimiento": "salida", "monto": 500.0, "moneda": "UYU",
          "concepto": "Pauta en góndola", "proveedor_marca": "Lácteos del Sur", "numero_factura": "A 1",
          "fecha": date(2026, 12, 23), "cuenta_id": 1, "estado": None, "vigencia_desde": None, "vigencia_hasta": None}


def _confirmar(monkeypatch, **cambios):
    """La ruta de confirmar con una base de mentira: devuelve la respuesta (o la HTTPException), los commits y lo
    que le llegó al servicio que guarda."""
    documento = SimpleNamespace(id=21, extraction_raw=None, status="pendiente_revision")
    al_servicio = []

    async def doc(db, documento_id):
        return documento

    async def cuenta(db, cuenta_id):
        return _cuenta(cuenta_id, "Marketing")

    def guardar(db, d, tipo, datos, uid):
        al_servicio.append(datos)
        return SimpleNamespace(id=99)

    monkeypatch.setattr(rutas, "_get_documento_or_404", doc)
    monkeypatch.setattr(rutas, "_get_cuenta_or_404", cuenta)
    monkeypatch.setattr(documentos, "confirmar_documento", guardar)
    payload = rutas.ConfirmarDocumentoRequest(**{**PEDIDO, **cambios})
    db = BaseDeMentira()
    res = _llamar(rutas.confirmar_documento(21, payload, current_user=PERSONA, db=db))
    return res, db.commits, al_servicio


@pytest.mark.parametrize("monto", [-500, 0, 0.001])
def test_un_monto_negativo_o_en_cero_no_se_guarda(monkeypatch, monto):
    res, commits, al_servicio = _confirmar(monkeypatch, monto=monto)
    assert isinstance(res, HTTPException) and res.status_code == 422
    assert res.detail == "El monto tiene que ser mayor a 0. Va sin signo: si entra o sale plata se elige en «Tipo»."
    assert commits == 0 and al_servicio == []


def test_un_canje_en_negativo_tampoco(monkeypatch):
    res, commits, _ = _confirmar(monkeypatch, tipo="canje", monto=-10, estado="activo")
    assert res.status_code == 422 and res.detail == "El valor del canje tiene que ser mayor a 0."
    assert commits == 0


def test_un_monto_positivo_se_guarda(monkeypatch):
    res, commits, al_servicio = _confirmar(monkeypatch, monto=500)
    assert res == {"tipo": "movimiento", "id": 99} and commits == 1
    assert al_servicio[0]["monto"] == 500


@pytest.mark.parametrize("cambios, frase", [
    ({"monto": float("nan")}, "El monto tiene que ser mayor a 0"),
    ({"monto": float("inf")}, "El monto tiene que ser mayor a 0"),
    ({"monto": 10**12}, "Ese monto es demasiado grande: revisá los ceros."),
    ({"concepto": "   "}, "Falta el concepto."),
    ({"proveedor_marca": "x" * 201}, "«Proveedor / marca» admite hasta 200 caracteres."),
    ({"numero_factura": "1" * 101}, "«N° de factura» admite hasta 100 caracteres."),
    ({"concepto": "Pauta\x00"}, "«Concepto» tiene un carácter que no se puede guardar"),
    ({"tipo": "canje", "estado": "inventado"}, "El estado del canje tiene que ser pendiente, activo o cerrado."),
    ({"tipo": "canje", "vigencia_desde": date(2027, 1, 31), "vigencia_hasta": date(2027, 1, 1)},
     "La vigencia termina antes de empezar: revisá las fechas."),
])
def test_lo_que_la_base_no_aguanta_se_dice_en_vez_de_un_500(monkeypatch, cambios, frase):
    res, commits, al_servicio = _confirmar(monkeypatch, **cambios)
    assert isinstance(res, HTTPException) and res.status_code == 422
    assert res.detail.startswith(frase)
    assert commits == 0 and al_servicio == []


def test_problema_para_confirmar_es_pura():
    datos = {k: v for k, v in PEDIDO.items() if k != "tipo"}
    assert documentos.problema_para_confirmar("movimiento", datos) is None
    assert documentos.problema_para_confirmar("canje", {**datos, "estado": "pendiente",
                                                        "vigencia_desde": date(2027, 1, 1),
                                                        "vigencia_hasta": date(2027, 1, 1)}) is None


def test_un_canje_sin_proveedor_con_concepto_largo_no_revienta_la_marca():
    documento = SimpleNamespace(id=3, status="pendiente_revision")
    db = SimpleNamespace(add=lambda _o: None)
    canje = documentos.confirmar_documento(db, documento, "canje", {
        "monto": 10, "moneda": "UYU", "concepto": "c" * 300, "proveedor_marca": None, "cuenta_id": 1,
    }, user_id=7)
    assert len(canje.marca_proveedor) == 200 and canje.descripcion == "c" * 300


# ---------------------------------------------------------------------------
# H-188 y H-190: el nombre de una cuenta
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("nombre", ["   ", "\t\n", ""])
def test_una_cuenta_en_blanco_no_se_crea(nombre):
    db = BaseDeMentira()
    res = _llamar(rutas.crear_cuenta(SimpleNamespace(nombre=nombre), _=PERSONA, db=db))
    assert isinstance(res, HTTPException) and res.status_code == 422
    assert res.detail == "La cuenta necesita un nombre"
    assert db.agregadas == [] and db.commits == 0


def test_un_caracter_nulo_en_el_nombre_da_422_y_no_500():
    db = BaseDeMentira()
    res = _llamar(rutas.crear_cuenta(SimpleNamespace(nombre="Cuenta\x00 rara"), _=PERSONA, db=db))
    assert res.status_code == 422
    assert res.detail == "El nombre tiene un carácter que no se puede guardar: escribilo de nuevo"
    assert db.commits == 0


@pytest.mark.parametrize("nombre", ["CUENTA ÑANDÚ", "cuenta ñandu", "  Cuenta   Ñandú "])
def test_el_mismo_nombre_con_otras_mayusculas_o_tildes_ya_existe(nombre):
    db = BaseDeMentira([_cuenta(1, "Cuenta ñandú")])
    res = _llamar(rutas.crear_cuenta(SimpleNamespace(nombre=nombre), _=PERSONA, db=db))
    assert isinstance(res, HTTPException) and res.status_code == 400
    assert res.detail == "Ya existe una cuenta con ese nombre: «Cuenta ñandú»"
    assert db.agregadas == []


def test_si_la_que_existe_esta_desactivada_lo_dice():
    db = BaseDeMentira([_cuenta(1, "Supremo", activa=False)])
    res = _llamar(rutas.crear_cuenta(SimpleNamespace(nombre="supremo"), _=PERSONA, db=db))
    assert res.detail == "Ya existe una cuenta con ese nombre: «Supremo», desactivada (podés reactivarla)"


def test_la_ene_no_es_la_ene_sin_tilde():
    db = BaseDeMentira([_cuenta(1, "Pena")])
    res = _llamar(rutas.crear_cuenta(SimpleNamespace(nombre="Peña"), _=PERSONA, db=db))
    assert res == {"id": 100, "nombre": "Peña", "activa": True}


def test_una_cuenta_nueva_se_guarda_sin_espacios_de_mas():
    db = BaseDeMentira([_cuenta(1, "Marketing")])
    res = _llamar(rutas.crear_cuenta(SimpleNamespace(nombre="  Valle   del Sol "), _=PERSONA, db=db))
    assert res == {"id": 100, "nombre": "Valle del Sol", "activa": True} and db.commits == 1


def test_renombrar_choca_con_otra_pero_no_consigo_misma():
    marketing, supremo = _cuenta(1, "Marketing"), _cuenta(2, "Supremo")
    db = BaseDeMentira([marketing, supremo])
    res = _llamar(rutas.editar_cuenta(2, SimpleNamespace(nombre="MARKETING", activa=None), _=PERSONA, db=db))
    assert res.status_code == 400 and supremo.nombre == "Supremo"
    res = _llamar(rutas.editar_cuenta(2, SimpleNamespace(nombre="SUPREMO", activa=None), _=PERSONA, db=db))
    assert res == {"id": 2, "nombre": "SUPREMO", "activa": True}
    res = _llamar(rutas.editar_cuenta(2, SimpleNamespace(nombre="   ", activa=None), _=PERSONA, db=db))
    assert res.status_code == 422 and supremo.nombre == "SUPREMO"


def test_clave_de_nombre_es_pura():
    assert cuentas.clave_de_nombre("  Cuenta   ÑANDÚ ") == cuentas.clave_de_nombre("cuenta ñandu")
    assert cuentas.clave_de_nombre("Peña") != cuentas.clave_de_nombre("Pena")
    assert cuentas.clave_de_nombre("Crédito") == cuentas.clave_de_nombre("CREDITO")


@pytest.mark.parametrize("id_", [0, -1, 2**31, 10**20])
def test_un_id_fuera_de_rango_es_404_sin_preguntarle_a_la_base(id_):
    db = BaseDeMentira([_cuenta(1, "Marketing")])
    res = _llamar(rutas._get_cuenta_or_404(db, id_))
    assert res.status_code == 404 and res.detail == "No se encontró esa cuenta"
    res = _llamar(rutas._get_documento_or_404(db, id_))
    assert res.status_code == 404 and res.detail == "No se encontró ese documento"
    assert db.gets == []
