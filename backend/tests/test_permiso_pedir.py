"""Pedirle cambios al Escuadrón es un permiso (0119). Ivan (20/12/2026): «Ahora es Emi, o Carolina, o Lucía,
o Santiago los que hablan con el team; mañana serán otras personas. Esas personas deberán estar registradas,
con algún permiso… en los permisos de la oficina, agregar el listado de personas habilitadas».

- La regla, una sola (escuadron_pizarra.puede_pedir_cambios): el superadmin, un admin o quien tiene
  escuadron.pedir y entra a la oficina (escuadron.oficina: ahí ve y aprueba el plan). Ni las cuentas externas ni
  las automáticas (las de agente) por el permiso.
- El chat de cada agente le ofrece la herramienta a quien tiene el permiso; lo que llega por mail, igual.
- La oficina muestra quiénes pueden (GET /escuadron/pueden-pedir): los nombres, solo el equipo de Tienda.
- La 0119: el permiso viene con Admin y se lo dio a los admins que ya estaban, así lo pueden dar.

Las reglas van sin base; el circuito con alguien que tiene el permiso y no es admin, con una base Postgres
(TEST_DATABASE_URL). Los nombres y las direcciones son inventados.
"""
import asyncio
import importlib.util
import os
import pathlib
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services import agentes, escuadron, escuadron_pizarra as ep

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

PERMISO = "escuadron.pedir"


def _cuenta(*permisos, uid=7, nombre="Carolina Prueba", super_=False, clave_fija=False, externo=False,
            email="carolina@ejemplo.test"):
    return SimpleNamespace(id=uid, full_name=nombre, email=email, permissions=list(permisos), is_superuser=super_,
                           clave_fija=clave_fija, es_externo=externo, empresa="Publicis" if externo else None,
                           mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)


CAROLINA = _cuenta("calendario.view", "escuadron.oficina", PERMISO)
# Con el permiso de pedir y sin el de entrar a la oficina (la revisión del 21/12/2026: pedía en el chat y después
# no podía ver ni aprobar su plan, que se aprueba en la oficina).
SOLE = _cuenta("calendario.view", "ai.cenefas", PERMISO, uid=13, nombre="Sole Sinoficina", email="sole@ejemplo.test")
ADMIN = _cuenta("platform.admin", "platform.users.manage", uid=8, nombre="Emi Admin")
JEFE = _cuenta(uid=9, nombre="Ivan Jefe", super_=True)
COMUN = _cuenta("calendario.view", "escuadron.oficina", uid=10, nombre="Pepe Comun")
# La cuenta de agente de las rutinas: automática (clave fija) y escuadron.contar.
AGENTE = _cuenta("escuadron.contar", "clientes_vip.cargar", uid=11, nombre="Valentina", clave_fija=True)


# ---------------------------------------------------------------------------
# El permiso en el catálogo y los roles
# ---------------------------------------------------------------------------

def test_el_permiso_viene_con_admin_y_no_es_confidencial():
    from app.core import externos
    from app.core.mundos import es_del_equipo_de_tienda_inglesa, mundos_iniciales
    from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES, LO_DE_TIENDA, SOLO_A_MANO

    assert ALL_PERMISSIONS[PERMISO].startswith("Pedirle cambios al Escuadrón Lechuza")
    assert "lo que se publica lo decide Ivan" in ALL_PERMISSIONS[PERMISO]
    # No es confidencial: si fuera SOLO_A_MANO, a quien lo tiene solo lo podría tocar el superadmin.
    assert PERMISO not in SOLO_A_MANO and PERMISO not in LO_DE_TIENDA
    roles = {r["name"]: r["permissions"] for r in DEFAULT_ROLES}
    assert PERMISO in roles["Admin"] and PERMISO in roles["Superadmin"]
    assert PERMISO not in roles["Usuario"] and PERMISO not in roles["Viewer"]
    assert PERMISO not in externos.PERMISOS_DE_EXTERNOS
    # Va al lado de la oficina en la lista (así sale en Administración).
    claves = list(ALL_PERMISSIONS)
    assert claves.index(PERMISO) == claves.index("escuadron.oficina") + 1
    # Como la oficina, no hace a nadie del equipo de Tienda: un local con el permiso sigue siendo un local.
    assert not es_del_equipo_de_tienda_inglesa(["escuadron.oficina", PERMISO, "ai.don_tino"])
    assert mundos_iniciales(["ai.don_tino", PERMISO], es_sucursal_de_redexpres=True) == ["redexpres"]


# ---------------------------------------------------------------------------
# La regla
# ---------------------------------------------------------------------------

def test_pueden_el_superadmin_un_admin_y_quien_tiene_el_permiso():
    for quien in (CAROLINA, ADMIN, JEFE, _cuenta("escuadron.oficina", PERMISO)):
        assert ep.puede_pedir_cambios(quien), quien.full_name
        assert agentes.puede_pedir_cambios(quien), quien.full_name  # el chat usa la misma regla
    for quien in (COMUN, AGENTE, None, _cuenta("calendario.view", "escuadron.contar")):
        assert not ep.puede_pedir_cambios(quien)
        assert not agentes.puede_pedir_cambios(quien)
    # Tener el permiso no hace admin: aprobar el plan de otro sigue siendo de quien lo pidió o de un admin.
    assert not ep.es_admin(CAROLINA)


def test_ni_las_cuentas_automaticas_ni_las_externas_piden_por_el_permiso():
    # La cuenta de agente, aunque le tilden el permiso (y la oficina).
    assert not ep.puede_pedir_cambios(_cuenta("escuadron.contar", "escuadron.oficina", PERMISO, clave_fija=True))
    assert not ep.puede_pedir_cambios(_cuenta("escuadron.oficina", PERMISO, clave_fija=True))
    # Una externa nunca (la base y el panel no la dejan tenerlo; y si lo tuviera, no le sirve).
    assert not ep.puede_pedir_cambios(_cuenta("escuadron.oficina", PERMISO, externo=True))
    # Lo de los admins no cambia: una herramienta admin con clave fija pedía y sigue pidiendo.
    assert ep.puede_pedir_cambios(_cuenta("platform.admin", "escuadron.contar", clave_fija=True))


def test_quien_puede_sumar_a_alguien():
    con_todo = _cuenta("platform.admin", "platform.users.manage", "escuadron.oficina", PERMISO, uid=12)
    assert ep.puede_sumar_a_quien_pide(JEFE) and ep.puede_sumar_a_quien_pide(con_todo)
    # Nadie da un permiso que no tiene; sin el panel o sin gestionar usuarios, tampoco.
    assert not ep.puede_sumar_a_quien_pide(ADMIN)
    assert not ep.puede_sumar_a_quien_pide(_cuenta("platform.users.manage", "escuadron.oficina", PERMISO))
    assert not ep.puede_sumar_a_quien_pide(_cuenta("platform.admin", "escuadron.oficina", PERMISO))
    # Se suman los dos (pedir y entrar a la oficina): sin la oficina no la puede dar.
    assert not ep.puede_sumar_a_quien_pide(_cuenta("platform.admin", "platform.users.manage", PERMISO))
    for quien in (CAROLINA, COMUN, AGENTE, None, _cuenta("platform.admin", "platform.users.manage",
                                                          "escuadron.oficina", PERMISO, externo=True)):
        assert not ep.puede_sumar_a_quien_pide(quien)


def test_los_mensajes_dicen_que_hace_falta_el_permiso_y_quien_lo_da():
    nombre = "«Pedirle cambios al Escuadrón Lechuza»"
    for texto in (ep.NO_PUEDE_PEDIR, ep.NO_PUEDE_PEDIR_POR_CORREO, agentes.INSTRUCCION_NO_PUEDE_PEDIR):
        assert nombre in texto and "Ivan" in texto and "Administración" in texto, texto
        assert "solo un admin" not in texto.lower() and "pide un admin" not in texto
    assert "no lo anotes en la pizarra" in ep.NO_PUEDE_PEDIR_POR_CORREO
    assert "ES ADMIN" not in agentes.INSTRUCCION_PUEDE_PEDIR
    assert "es admin o tiene el permiso" in agentes.INSTRUCCION_PUEDE_PEDIR
    assert "es admin o tiene el permiso" in agentes.HERRAMIENTA_PEDIR_CAMBIO["description"]


def test_si_no_puede_el_pedido_no_se_anota():
    with pytest.raises(PermissionError, match="los da Ivan en Administración"):
        asyncio.run(ep.pedir_cambio(None, "valentina", COMUN, "Un filtro", "Por marca"))
    with pytest.raises(PermissionError):
        asyncio.run(ep.pedir_cambio(None, "valentina", AGENTE, "Un filtro", "Por marca"))


def test_con_el_permiso_de_pedir_y_sin_la_oficina_no_pide(monkeypatch):
    """La revisión del 21/12/2026: con «Pedirle cambios…» y sin «Entrar a la oficina…» pedía en el chat, pero
    el plan se ve y se aprueba en la oficina (GET /escuadron/pizarra, POST /pizarra/{id}/respuesta): le daban
    403 y el pedido quedaba trabado en plan_listo. Ahora los dos van juntos: sin la oficina no pide, ni en el
    chat ni por mail, no sale en la lista, y lo que se le dice nombra los dos permisos."""
    from app.services.cenefas import chat_cenefas
    from app.services.rrss import ramiro_chat

    assert not ep.puede_pedir_cambios(SOLE) and not agentes.puede_pedir_cambios(SOLE)
    # El chat no le ofrece la herramienta y el agente sabe que no se lo puede anotar.
    assert agentes.HERRAMIENTA_PEDIR_CAMBIO["name"] not in _nombres(chat_cenefas.herramientas_para(SOLE))
    assert agentes.INSTRUCCION_NO_PUEDE_PEDIR in ramiro_chat.sistema("", SOLE)
    # Y si igual llegara a la herramienta, no se anota.
    with pytest.raises(PermissionError, match="Entrar a la oficina"):
        asyncio.run(ep.pedir_cambio(None, "lucia", SOLE, "Un filtro", "Por marca"))
    # La oficina tampoco lo cuenta entre quienes pueden.
    sofia = escuadron.POR_CLAVE["sofia"]
    estados = {i.clave: escuadron.estado_de(i, None, AHORA) for i in escuadron.INTEGRANTES}
    assert "No está habilitado para pedirle cambios" in escuadron.contexto(sofia, SOLE, AHORA, None, True, estados)
    assert ep.nombres_de_quienes_piden([SOLE, CAROLINA]) == ["Carolina Prueba"]
    # Los mensajes dicen los dos permisos que hacen falta.
    for texto in (ep.NO_PUEDE_PEDIR, ep.NO_PUEDE_PEDIR_POR_CORREO, agentes.INSTRUCCION_NO_PUEDE_PEDIR):
        assert "«Entrar a la oficina del Escuadrón Lechuza»" in texto, texto
        assert "«Pedirle cambios al Escuadrón Lechuza»" in texto, texto
    # Por mail, igual: se rechaza con el mensaje que dice qué hace falta.

    async def por_correo(_db, correo):
        return {"sole@ejemplo.test": SOLE}.get(correo)

    async def ninguno(_db, _correo_id):
        return None

    monkeypatch.setattr(ep, "usuario_por_correo", por_correo)
    monkeypatch.setattr(ep, "_pedido_de_correo", ninguno)
    with pytest.raises(PermissionError) as err:
        asyncio.run(ep.pedir_cambio_por_correo(None, "lucia", "sole@ejemplo.test", "Un filtro", "Por marca",
                                               correo_id="mail-s1", casilla="lucia@buzon.test"))
    assert str(err.value) == ep.NO_PUEDE_PEDIR_POR_CORREO
    # Quien entra a la oficina y tiene el permiso, sí (el que lo pide también ve y aprueba su plan).
    assert ep.puede_pedir_cambios(_cuenta("calendario.view", "ai.cenefas", "escuadron.oficina", PERMISO))


# ---------------------------------------------------------------------------
# El chat de cada agente le ofrece la herramienta a quien tiene el permiso
# ---------------------------------------------------------------------------

def _nombres(herramientas):
    return [h["name"] for h in herramientas]


def test_cada_chat_le_ofrece_la_herramienta_a_quien_tiene_el_permiso():
    from app.services import valentina_listas_y_tienda as vlt
    from app.services.cenefas import chat_cenefas
    from app.services.facturacion import chat_finanzas
    from app.services.rrss import ramiro_chat

    pedir = agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]
    carolina = _cuenta("ai.cenefas", "ai.finanzas", "ai.precios", "rrss.view", "precios.listas", "escuadron.oficina",
                       PERMISO)
    comun = _cuenta("ai.cenefas", "ai.finanzas", "ai.precios", "rrss.view", "precios.listas")
    for armar in (chat_cenefas.herramientas_para, chat_finanzas.herramientas_para, vlt.herramientas_de):
        assert pedir in _nombres(armar(carolina)), armar.__module__
        assert pedir not in _nombres(armar(comun)), armar.__module__
    # Y lo que sabe de entrada: cómo se pide, o que a esta persona no se lo puede anotar.
    assert agentes.INSTRUCCION_PUEDE_PEDIR in ramiro_chat.sistema("", carolina)
    assert agentes.INSTRUCCION_NO_PUEDE_PEDIR in ramiro_chat.sistema("", comun)
    assert agentes.INSTRUCCION_PUEDE_PEDIR in chat_finanzas.sistema(None, None, None, "", carolina)
    assert agentes.INSTRUCCION_PUEDE_PEDIR in vlt.sistema("listas", "", carolina, [], "")


def test_el_chat_lo_anota_a_nombre_de_quien_tiene_el_permiso(monkeypatch):
    anotados = []

    async def anotar(db, lado, titulo, detalle="", quien=None, estado="anotado"):
        fila = SimpleNamespace(id=31, lado=lado, titulo=titulo, detalle=detalle, quien=quien, estado=estado)
        anotados.append(fila)
        return fila

    avisos = []

    async def avisar(_db, mensaje, fila_id, salvo=None):
        avisos.append((mensaje, fila_id, salvo))

    class _Base:
        async def flush(self):
            pass

    monkeypatch.setattr(ep, "anotar", anotar)
    monkeypatch.setattr(ep, "_avisar_a_los_superadmin", avisar)
    r = asyncio.run(agentes.pedir_cambio(_Base(), "lucia", CAROLINA, {"titulo": "Un filtro por marca",
                                                                     "que_pide": "Filtrar las cenefas por marca"},
                                         "/materiales/cenefas"))
    assert r.startswith("Anotado en la pizarra como pedido #31")
    (fila,) = anotados
    assert fila.quien == "Carolina Prueba" and fila.pedido_por_id == CAROLINA.id and fila.agente == "lucia"
    assert avisos == [("Carolina Prueba le pidió un cambio a Lucia: «Un filtro por marca». El Escuadrón arma el plan.",
                       31, CAROLINA.id)]


# ---------------------------------------------------------------------------
# Lo que sabe el chat de la oficina y la guía
# ---------------------------------------------------------------------------

AHORA = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)


def test_la_oficina_sabe_quien_puede_pedir_y_como():
    sofia = escuadron.POR_CLAVE["sofia"]
    estados = {i.clave: escuadron.estado_de(i, None, AHORA) for i in escuadron.INTEGRANTES}
    puede = escuadron.contexto(sofia, CAROLINA, AHORA, None, True, estados)
    no_puede = escuadron.contexto(sofia, COMUN, AHORA, None, True, estados)
    assert "Puede pedirle cambios al Escuadrón" in puede and "No está habilitado" not in puede
    assert "No está habilitado para pedirle cambios al Escuadrón" in no_puede and "Ivan" in no_puede
    for prompt in escuadron.SYSTEM_PROMPTS.values():
        assert "Un admin también puede pedir un cambio" not in prompt and "pide un admin por mail" not in prompt
        assert "las personas que Ivan habilita en Administración" in prompt


def test_la_guia_ya_no_dice_que_solo_un_admin():
    from app.services import guia

    texto = guia.como_texto(base_url="https://core.example.test")
    assert "si sos admin" not in texto
    assert "las personas que Ivan habilita en Administración" in texto
    assert "**Quiénes le pueden pedir cambios**" in texto


# ---------------------------------------------------------------------------
# La lista de la oficina
# ---------------------------------------------------------------------------

def test_la_lista_tiene_a_quienes_pueden_sin_agentes_ni_cuentas_de_prueba_y_en_orden():
    from app.services.cuentas_de_prueba import CUENTAS

    cuentas = [
        _cuenta("platform.admin", nombre="Zoe Admin", email="zoe@ejemplo.test"),
        _cuenta(nombre="Ivan Jefe", super_=True, email="ivan@ejemplo.test"),
        _cuenta(nombre="  Ivan   Jefe ", super_=True, email="ivan.otra@ejemplo.test"),  # otra cuenta suya
        _cuenta("escuadron.oficina", PERMISO, nombre="Álvaro Pide", email="alvaro@ejemplo.test"),
        _cuenta(PERMISO, "calendario.view", "escuadron.oficina", nombre="carolina prueba",
                email="carolina@ejemplo.test"),
        _cuenta(PERMISO, "calendario.view", nombre="Sole Sinoficina", email="sole@ejemplo.test"),  # sin la oficina
        _cuenta("calendario.view", nombre="Pepe Comun", email="pepe@ejemplo.test"),
        _cuenta("escuadron.contar", PERMISO, nombre="Valentina", clave_fija=True, email="v@ejemplo.test"),
        _cuenta("platform.admin", nombre="Herramienta", clave_fija=True, email="h@ejemplo.test"),
        _cuenta(nombre="Equipo nocturno", super_=True, email=CUENTAS[0].email.upper()),
        _cuenta(PERMISO, nombre="   ", email="sin.nombre@ejemplo.test"),
    ]
    assert ep.nombres_de_quienes_piden(cuentas) == ["Álvaro Pide", "carolina prueba", "Ivan Jefe", "Zoe Admin"]
    assert ep.nombres_de_quienes_piden([]) == []


class _Filas:
    def __init__(self, filas):
        self.filas = filas

    def all(self):
        return self.filas


class _Sesion:
    """Lo justo de una sesión para la lista: devuelve las cuentas activas del equipo, como la consulta."""

    def __init__(self, cuentas):
        self.cuentas = cuentas

    async def execute(self, _consulta):
        return _Filas([(c.full_name, c.email, c.permissions, c.is_superuser, c.clave_fija) for c in self.cuentas])


def _app(monkeypatch, estado, cuentas):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    async def base():
        yield _Sesion(cuentas)

    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    return TestClient(app), rutas.router.prefix


def test_la_ruta_de_la_lista_y_quien_ve_los_nombres(monkeypatch):
    cuentas = [ADMIN, CAROLINA, COMUN, AGENTE]
    estado = {"usuario": None}
    c, pre = _app(monkeypatch, estado, cuentas)
    # El equipo de Tienda ve los nombres.
    estado["usuario"] = COMUN
    r = c.get(f"{pre}/pueden-pedir")
    assert r.status_code == 200, r.text
    assert r.json() == {"total": 2, "nombres": ["Carolina Prueba", "Emi Admin"], "puede_pedir": False,
                        "puede_sumar": False}
    estado["usuario"] = CAROLINA
    assert c.get(f"{pre}/pueden-pedir").json()["puede_pedir"] is True
    estado["usuario"] = JEFE
    j = c.get(f"{pre}/pueden-pedir").json()
    assert j["puede_pedir"] and j["puede_sumar"] and j["nombres"] == ["Carolina Prueba", "Emi Admin"]
    # Un local de Redexpres con la oficina no es del equipo: ve cuántos son, sin los nombres.
    estado["usuario"] = _cuenta("escuadron.oficina", "ai.don_tino", uid=20, nombre="Local Centro")
    assert c.get(f"{pre}/pueden-pedir").json() == {"total": 2, "nombres": None, "puede_pedir": False,
                                                    "puede_sumar": False}
    # La cuenta de agente lee la pizarra: también la lista (es del equipo).
    estado["usuario"] = AGENTE
    r = c.get(f"{pre}/pueden-pedir")
    assert r.status_code == 200 and r.json()["nombres"] == ["Carolina Prueba", "Emi Admin"]
    assert r.json()["puede_pedir"] is False
    # Con el mismo permiso que la pizarra: sin la oficina (ni contar, ni admin), no; una externa, tampoco.
    estado["usuario"] = _cuenta("calendario.view", PERMISO, uid=21)
    assert c.get(f"{pre}/pueden-pedir").status_code == 403
    estado["usuario"] = _cuenta("calendario.view", "escuadron.oficina", uid=22, externo=True)
    assert c.get(f"{pre}/pueden-pedir").status_code == 403


def test_la_ruta_de_lo_que_llega_por_mail_acepta_a_quien_tiene_el_permiso(monkeypatch):
    """pedir_cambio_por_correo con la regla nueva: alguien con el permiso que no es admin, sí; sin el permiso,
    no (y el detalle dice qué hacer). Con una base en memoria: la cuenta se busca por el mail."""
    anotados = []

    async def por_correo(_db, correo):
        return {"carolina@ejemplo.test": CAROLINA, "pepe@ejemplo.test": COMUN}.get(correo)

    async def ninguno(_db, _correo_id):
        return None

    async def pedir(_db, agente, usuario, titulo, que_pide, por_que="", pantalla=None):
        anotados.append((agente, usuario.id, titulo))
        return SimpleNamespace(id=40, correo_id=None, correo_casilla=None)

    class _Base:
        async def flush(self):
            pass

        async def refresh(self, _x):
            pass

    monkeypatch.setattr(ep, "usuario_por_correo", por_correo)
    monkeypatch.setattr(ep, "_pedido_de_correo", ninguno)
    monkeypatch.setattr(ep, "pedir_cambio", pedir)
    fila, nuevo = asyncio.run(ep.pedir_cambio_por_correo(_Base(), "lucia", "carolina@ejemplo.test", "Un filtro",
                                                         "Por marca", correo_id="mail-1", casilla="lucia@buzon.test"))
    assert nuevo and fila.correo_id == "mail-1" and anotados == [("lucia", CAROLINA.id, "Un filtro")]
    with pytest.raises(PermissionError) as err:
        asyncio.run(ep.pedir_cambio_por_correo(_Base(), "lucia", "pepe@ejemplo.test", "Un filtro", "Por marca",
                                               correo_id="mail-2", casilla="lucia@buzon.test"))
    assert str(err.value) == ep.NO_PUEDE_PEDIR_POR_CORREO and len(anotados) == 1


# ---------------------------------------------------------------------------
# La 0119
# ---------------------------------------------------------------------------

def _migracion():
    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0119_permiso_pedir_cambios.py"
    spec = importlib.util.spec_from_file_location("m0119", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_la_0119_se_lo_da_a_los_admins_y_a_los_roles_al_lado_de_la_oficina():
    m = _migracion()
    assert (m.revision, m.down_revision) == ("0119", "0118") and m.PERMISO == PERMISO == ep.PERMISO_PEDIR
    assert m.ROLES == ("Superadmin", "Admin")
    assert m.con_permiso(["a", "escuadron.oficina", "b"]) == ["a", "escuadron.oficina", PERMISO, "b"]
    assert m.con_permiso(["a"]) == ["a", PERMISO]
    assert m.con_permiso([PERMISO, "a"]) == [PERMISO, "a"]  # ya estaba: no se repite
    assert m.con_permiso(None) == [PERMISO]
    # A las personas: solo a quien ya podía pedir (admin o superadmin), y no a las externas ni automáticas.
    assert m.para_la_cuenta(["platform.admin"], False) == ["platform.admin", PERMISO]
    assert m.para_la_cuenta([], True) == [PERMISO]
    assert m.para_la_cuenta(["calendario.view"], False) == ["calendario.view"]
    assert m.para_la_cuenta(["platform.admin"], False, externo=True) == ["platform.admin"]
    assert m.para_la_cuenta(["platform.admin", "escuadron.contar"], False, clave_fija=True) == [
        "platform.admin", "escuadron.contar"]
    assert m.para_la_cuenta(None, False) == []
    # Y de vuelta, en la bajada: se le saca a todos.
    assert m.sin_permiso(["a", PERMISO, "b"]) == ["a", "b"] and m.sin_permiso(None) == []


# ---------------------------------------------------------------------------
# Con la base: alguien con el permiso, que no es admin, pide por mail
# ---------------------------------------------------------------------------

if URL:
    from sqlalchemy import select, text

    from app.models.notificacion import Notificacion
    from app.models.pizarra_escuadron import PizarraEscuadron
    from app.models.user import User
    from test_tablero_agencia_api import Cliente, _persona, correr


@_con_base
def test_el_circuito_de_alguien_con_el_permiso_que_no_es_admin(monkeypatch):
    async def prueba(d):
        ivan_u = await _persona(d, "Ivan Decide", permisos=("escuadron.oficina",))
        agente_u = await _persona(d, "Valentina Agente", permisos=("escuadron.contar",))
        # Los admins, como quedan con la 0119 (con el permiso) y uno al que se lo destildaron.
        admin_u = await _persona(d, "Emi Admin", permisos=("calendario.view", "escuadron.oficina", "platform.admin",
                                                           "platform.users.view", "platform.users.manage", PERMISO))
        admin_sin_u = await _persona(d, "Otro Admin", permisos=("calendario.view", "escuadron.oficina", "platform.admin",
                                                                "platform.users.view", "platform.users.manage"))
        carolina_u = await _persona(d, "Carolina Pide", permisos=("calendario.view", "escuadron.oficina"))
        comun_u = await _persona(d, "Pepe Comun", permisos=("calendario.view", "escuadron.oficina"))
        local_u = await _persona(d, "Local Centro", permisos=("escuadron.oficina", "ai.don_tino"))
        async with d.Sesion() as s:
            (await s.get(User, ivan_u.id)).is_superuser = True
            (await s.get(User, agente_u.id)).clave_fija = True  # la cuenta de agente de las rutinas
            await s.commit()
        monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", ivan_u.id)
        agente, carolina = Cliente(d.http, agente_u), Cliente(d.http, carolina_u)
        casilla = "lucia@buzon.test"
        pedido = {"agente": "lucia", "de": carolina_u.email, "titulo": "Un filtro por marca en Cenefas",
                  "que_pide": "Filtrar las cenefas por marca", "pantalla": "/materiales/cenefas",
                  "correo_id": "mail-c1", "casilla": casilla}

        # Todavía no tiene el permiso: por mail no se anota, y el detalle dice qué hacer.
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json=pedido)
        assert r.status_code == 403 and r.json()["detail"] == ep.NO_PUEDE_PEDIR_POR_CORREO

        # Se lo da un admin en Administración (nadie da lo que no tiene: un admin sin el permiso, no).
        r = await Cliente(d.http, admin_sin_u).patch(f"/admin/users/{carolina_u.id}/permissions", json={
            "permissions": ["calendario.view", "escuadron.oficina", PERMISO]})
        assert r.status_code == 403
        r = await Cliente(d.http, admin_u).patch(f"/admin/users/{carolina_u.id}/permissions", json={
            "permissions": ["calendario.view", "escuadron.oficina", PERMISO]})
        assert r.status_code == 200, r.text

        # Ahora sí: queda en la pizarra a su nombre y a Ivan le llega a la campanita.
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json=pedido)
        assert r.status_code == 201, r.text
        assert r.json()["nuevo"] is True and r.json()["estado"] == "anotado"
        n = r.json()["id"]
        async with d.Sesion() as s:
            f = await s.get(PizarraEscuadron, n)
            assert f.pedido_por_id == carolina_u.id and f.quien == "Carolina Pide" and f.agente == "lucia"
            assert f.correo_id == "mail-c1" and f.correo_casilla == casilla
            avisos = (await s.execute(select(Notificacion.user_id).where(Notificacion.origen_ref == str(n)))).scalars().all()
            assert ivan_u.id in avisos
        # Quien no tiene el permiso, no (403 con qué hacer).
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json={**pedido, "de": comun_u.email,
                                                                               "correo_id": "mail-c2"})
        assert r.status_code == 403 and "no tiene el permiso" in r.json()["detail"]

        # El plan: lo aprueba ella, por mail (no es admin, pero lo pidió).
        await agente.patch(f"/escuadron/pizarra/{n}", json={"plan": "1. Un filtro por marca", "estado": "plan_listo"})
        assert (await agente.post(f"/escuadron/pizarra/{n}/respuesta-por-correo",
                                  json={"de": comun_u.email, "ok": True})).status_code == 403
        r = await agente.post(f"/escuadron/pizarra/{n}/respuesta-por-correo", json={"de": carolina_u.email, "ok": True})
        assert r.status_code == 200 and r.json()["estado"] == "aprobado"

        # En el chat de un agente también puede pedir (la misma regla).
        async with d.Sesion() as s:
            otro = await ep.pedir_cambio(s, "valentina", await s.get(User, carolina_u.id), "Otro filtro", "Por sucursal")
            await s.commit()
            assert otro.pedido_por_id == carolina_u.id

        # La lista de la oficina: ella y los admins; ni Pepe, ni la cuenta de agente, ni el local.
        j = (await carolina.get("/escuadron/pueden-pedir")).json()
        assert j["puede_pedir"] is True and j["puede_sumar"] is False
        for nombre in ("Carolina Pide", "Emi Admin", "Otro Admin", "Ivan Decide"):
            assert nombre in j["nombres"], nombre
        for nombre in ("Pepe Comun", "Valentina Agente", "Local Centro"):
            assert nombre not in j["nombres"], nombre
        assert j["total"] == len(j["nombres"]) and j["nombres"] == sorted(j["nombres"], key=ep._para_ordenar)
        assert (await Cliente(d.http, admin_u).get("/escuadron/pueden-pedir")).json()["puede_sumar"] is True
        # El local ve cuántos son, sin los nombres.
        k = (await Cliente(d.http, local_u).get("/escuadron/pueden-pedir")).json()
        assert k["nombres"] is None and k["total"] == j["total"]

        # La 0119 dejó el permiso en el rol Admin (la plantilla de las cuentas nuevas).
        async with d.Sesion() as s:
            admin_rol = (await s.execute(text("SELECT permissions FROM roles WHERE name = 'Admin'"))).scalar()
            if admin_rol is not None:
                assert PERMISO in admin_rol

        # Si se lo sacan, deja de poder.
        r = await Cliente(d.http, admin_u).patch(f"/admin/users/{carolina_u.id}/permissions", json={
            "permissions": ["calendario.view", "escuadron.oficina"]})
        assert r.status_code == 200
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json={**pedido, "correo_id": "mail-c3"})
        assert r.status_code == 403
    correr(prueba)


@_con_base
def test_quien_pide_en_el_chat_ve_su_plan_y_lo_aprueba_en_la_oficina(monkeypatch):
    """La revisión del 21/12/2026: alguien con «Pedirle cambios…» y sin «Entrar a la oficina…» pedía en el chat
    de Lucía, le llegaba «Miralo en la pizarra de la oficina y decí si te parece bien» y la oficina le daba 403:
    el pedido quedaba trabado en plan_listo. Ahora sin la oficina no se anota (ni en el chat ni por mail); con
    los dos permisos, el circuito entero: pide en el chat, ve la pizarra y aprueba su plan."""
    async def prueba(d):
        agente_u = await _persona(d, "Valentina Agente", permisos=("escuadron.contar",))
        admin_u = await _persona(d, "Emi Admin", permisos=("calendario.view", "ai.cenefas", "escuadron.oficina",
                                                           "platform.admin", "platform.users.view",
                                                           "platform.users.manage", PERMISO))
        sole_u = await _persona(d, "Sole Sinoficina", permisos=("calendario.view", "ai.cenefas", PERMISO))
        async with d.Sesion() as s:
            (await s.get(User, agente_u.id)).clave_fija = True  # la cuenta de agente de las rutinas
            await s.commit()
        agente, sole, admin = Cliente(d.http, agente_u), Cliente(d.http, sole_u), Cliente(d.http, admin_u)
        pedido = {"agente": "lucia", "de": sole_u.email, "titulo": "Un filtro por marca en Cenefas",
                  "que_pide": "Filtrar las cenefas por marca", "pantalla": "/materiales/cenefas",
                  "correo_id": "mail-s1", "casilla": "lucia@buzon.test"}

        # Sin la oficina: el chat no lo anota, ni lo que llega por mail; no sale en la lista.
        async with d.Sesion() as s:
            r = await agentes.pedir_cambio(s, "lucia", await s.get(User, sole_u.id),
                                           {"titulo": "Un filtro por marca", "que_pide": "Filtrar por marca"})
            assert r == ep.NO_PUEDE_PEDIR
            assert (await s.execute(select(PizarraEscuadron.id).where(
                PizarraEscuadron.pedido_por_id == sole_u.id))).first() is None
        r = await agente.post("/escuadron/pizarra/pedidos-por-correo", json=pedido)
        assert r.status_code == 403 and r.json()["detail"] == ep.NO_PUEDE_PEDIR_POR_CORREO
        assert "Sole Sinoficina" not in (await admin.get("/escuadron/pueden-pedir")).json()["nombres"]

        # Con los dos permisos (como los tilda Administración), pide en el chat de Lucía.
        r = await admin.patch(f"/admin/users/{sole_u.id}/permissions", json={
            "permissions": ["calendario.view", "ai.cenefas", "escuadron.oficina", PERMISO]})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            r = await agentes.pedir_cambio(s, "lucia", await s.get(User, sole_u.id),
                                           {"titulo": "Un filtro por marca", "que_pide": "Filtrar por marca"},
                                           "/materiales/cenefas")
            await s.commit()
        assert r.startswith("Anotado en la pizarra como pedido #"), r
        n = int(r.split("#", 1)[1].split(":", 1)[0])
        assert "Sole Sinoficina" in (await admin.get("/escuadron/pueden-pedir")).json()["nombres"]

        # El Escuadrón deja el plan listo y a ella le llega a la campanita, con el link a la oficina.
        r = await agente.patch(f"/escuadron/pizarra/{n}", json={"plan": "1. Un filtro por marca",
                                                                 "estado": "plan_listo"})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            avisos = (await s.execute(select(Notificacion.mensaje).where(
                Notificacion.user_id == sole_u.id, Notificacion.origen_ref == str(n)))).scalars().all()
        assert any("Miralo en la pizarra de la oficina" in a for a in avisos), avisos

        # Ve la pizarra y la lista, y aprueba su plan en la oficina.
        r = await sole.get("/escuadron/pizarra")
        assert r.status_code == 200, r.text
        assert n in [f["id"] for f in r.json()["pedido"]]
        r = await sole.get("/escuadron/pueden-pedir")
        assert r.status_code == 200 and r.json()["puede_pedir"] is True
        r = await sole.post(f"/escuadron/pizarra/{n}/respuesta", json={"ok": True})
        assert r.status_code == 200, r.text
        assert r.json()["estado"] == "aprobado"
    correr(prueba)
