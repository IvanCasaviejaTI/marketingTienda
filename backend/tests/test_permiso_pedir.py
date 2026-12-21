"""Pedirle cambios al Escuadrón es un permiso (0119). Ivan (20/12/2026): «Ahora es Emi, o Carolina, o Lucía,
o Santiago los que hablan con el team; mañana serán otras personas. Esas personas deberán estar registradas,
con algún permiso… en los permisos de la oficina, agregar el listado de personas habilitadas».

- La regla, una sola (escuadron_pizarra.puede_pedir_cambios): el superadmin, un admin o quien tiene
  escuadron.pedir. Desde el 21/12/2026 el permiso alcanza solo (Ivan: «cualquier usuario que tenga el permiso
  habilitado para poder pedir cambios dentro de la plataforma»): sin la oficina, ve y aprueba su plan en «Tus
  pedidos» (solo los suyos). Ni las cuentas externas ni las automáticas (las de agente) por el permiso.
- Cada chat de un agente (el de cada herramienta y el de la oficina) le ofrece la herramienta a quien tiene el
  permiso; lo que llega por mail, igual. Sin el permiso, el agente no lo anota ni lo manda al mail.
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
# Con el permiso de pedir y sin el de entrar a la oficina: desde el 21/12/2026 alcanza (ve y aprueba su plan en
# «Tus pedidos», solo los suyos).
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
    # Dice para qué es y que no hace falta la oficina (21/12/2026).
    for frase in ("cualquier chat de un agente", "se anota en la pizarra", "lo evalúa, lo planifica y le presenta "
                  "el plan", "sin necesitar la oficina"):
        assert frase in ALL_PERMISSIONS[PERMISO], frase
    assert "va con entrar a la oficina" not in ALL_PERMISSIONS[PERMISO]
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
    for quien in (CAROLINA, ADMIN, JEFE, SOLE, _cuenta("escuadron.oficina", PERMISO), _cuenta(PERMISO)):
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
    # Con el permiso solo (sin la oficina), tampoco.
    assert not ep.puede_pedir_cambios(_cuenta(PERMISO, clave_fija=True))
    assert not ep.puede_pedir_cambios(_cuenta(PERMISO, externo=True))
    assert not agentes.puede_pedir_cambios(_cuenta(PERMISO, externo=True))
    # Lo de los admins no cambia: una herramienta admin con clave fija pedía y sigue pidiendo.
    assert ep.puede_pedir_cambios(_cuenta("platform.admin", "escuadron.contar", clave_fija=True))


def test_quien_puede_sumar_a_alguien():
    con_todo = _cuenta("platform.admin", "platform.users.manage", "escuadron.oficina", PERMISO, uid=12)
    assert ep.puede_sumar_a_quien_pide(JEFE) and ep.puede_sumar_a_quien_pide(con_todo)
    # Nadie da un permiso que no tiene; sin el panel o sin gestionar usuarios, tampoco.
    assert not ep.puede_sumar_a_quien_pide(ADMIN)
    assert not ep.puede_sumar_a_quien_pide(_cuenta("platform.users.manage", "escuadron.oficina", PERMISO))
    assert not ep.puede_sumar_a_quien_pide(_cuenta("platform.admin", "escuadron.oficina", PERMISO))
    # El permiso alcanza solo (21/12/2026): sin la oficina también lo puede dar.
    assert ep.puede_sumar_a_quien_pide(_cuenta("platform.admin", "platform.users.manage", PERMISO))
    for quien in (CAROLINA, COMUN, AGENTE, None, _cuenta("platform.admin", "platform.users.manage",
                                                          "escuadron.oficina", PERMISO, externo=True)):
        assert not ep.puede_sumar_a_quien_pide(quien)


def test_los_mensajes_dicen_que_hace_falta_el_permiso_y_quien_lo_da():
    nombre = "«Pedirle cambios al Escuadrón Lechuza»"
    for texto in (ep.NO_PUEDE_PEDIR, ep.NO_PUEDE_PEDIR_POR_CORREO, agentes.INSTRUCCION_NO_PUEDE_PEDIR):
        assert nombre in texto and "un admin en Administración" in texto, texto
        assert "solo un admin" not in texto.lower() and "pide un admin" not in texto
        # Ya no hace falta la oficina, y que conteste lo que se puede hacer hoy.
        assert "Entrar a la oficina" not in texto and "se puede hacer hoy" in texto, texto
    # Sin el permiso, el agente no manda a nadie al mail (Ivan, 21/12/2026: «no "mandalo por mail"»).
    for texto in (ep.NO_PUEDE_PEDIR, agentes.INSTRUCCION_NO_PUEDE_PEDIR):
        assert "mail" not in texto.lower() and "correo" not in texto.lower(), texto
    assert "no lo anotes en la pizarra" in ep.NO_PUEDE_PEDIR_POR_CORREO
    assert "ES ADMIN" not in agentes.INSTRUCCION_PUEDE_PEDIR
    assert "es admin o tiene el permiso" in agentes.INSTRUCCION_PUEDE_PEDIR
    assert "es admin o tiene el permiso" in agentes.HERRAMIENTA_PEDIR_CAMBIO["description"]


def test_si_no_puede_el_pedido_no_se_anota():
    with pytest.raises(PermissionError, match="lo da un admin en Administración"):
        asyncio.run(ep.pedir_cambio(None, "valentina", COMUN, "Un filtro", "Por marca"))
    with pytest.raises(PermissionError):
        asyncio.run(ep.pedir_cambio(None, "valentina", AGENTE, "Un filtro", "Por marca"))


def test_con_el_permiso_de_pedir_alcanza_sin_la_oficina(monkeypatch):
    """Desde el 21/12/2026 el permiso alcanza solo (Ivan: «cualquier usuario que tenga el permiso habilitado para
    poder pedir cambios dentro de la plataforma»): con «Pedirle cambios…» y sin «Entrar a la oficina…» pide en el
    chat de cada herramienta y por mail, sale en la lista y ve y aprueba su plan en «Tus pedidos» (la ruta, abajo
    y con la base). Antes (la revisión de la mañana) sin la oficina no pedía, porque el plan solo se veía ahí."""
    from app.services.cenefas import chat_cenefas
    from app.services.rrss import ramiro_chat

    assert ep.puede_pedir_cambios(SOLE) and agentes.puede_pedir_cambios(SOLE)
    # El chat le ofrece la herramienta y el agente sabe que se lo puede anotar.
    assert agentes.HERRAMIENTA_PEDIR_CAMBIO["name"] in _nombres(chat_cenefas.herramientas_para(SOLE))
    assert agentes.INSTRUCCION_PUEDE_PEDIR in ramiro_chat.sistema("", SOLE)
    # La oficina también la cuenta entre quienes pueden.
    assert ep.nombres_de_quienes_piden([SOLE, CAROLINA]) == ["Carolina Prueba", "Sole Sinoficina"]
    # Por mail, igual: se anota a su nombre.
    anotados = []

    async def por_correo(_db, correo):
        return {"sole@ejemplo.test": SOLE}.get(correo)

    async def ninguno(_db, _correo_id):
        return None

    async def pedir(_db, agente, usuario, titulo, que_pide, por_que="", pantalla=None):
        anotados.append((agente, usuario.id, titulo))
        return SimpleNamespace(id=41, correo_id=None, correo_casilla=None)

    class _Base:
        async def flush(self):
            pass

        async def refresh(self, _x):
            pass

    monkeypatch.setattr(ep, "usuario_por_correo", por_correo)
    monkeypatch.setattr(ep, "_pedido_de_correo", ninguno)
    monkeypatch.setattr(ep, "pedir_cambio", pedir)
    fila, nuevo = asyncio.run(ep.pedir_cambio_por_correo(_Base(), "lucia", "sole@ejemplo.test", "Un filtro",
                                                         "Por marca", correo_id="mail-s1", casilla="lucia@buzon.test"))
    assert nuevo and anotados == [("lucia", SOLE.id, "Un filtro")]


# ---------------------------------------------------------------------------
# El chat de cada agente le ofrece la herramienta a quien tiene el permiso
# ---------------------------------------------------------------------------

def _nombres(herramientas):
    return [h["name"] for h in herramientas]


def test_cada_chat_le_ofrece_la_herramienta_a_quien_tiene_el_permiso():
    from app.services import precios_ia
    from app.services import valentina_listas_y_tienda as vlt
    from app.services.cenefas import chat_cenefas
    from app.services.facturacion import chat_finanzas
    from app.services.rrss import ramiro_chat

    pedir = agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]
    carolina = _cuenta("ai.cenefas", "ai.finanzas", "ai.precios", "rrss.view", "precios.listas", "escuadron.oficina",
                       PERMISO)
    comun = _cuenta("ai.cenefas", "ai.finanzas", "ai.precios", "rrss.view", "precios.listas")
    # También Buscar precios (desde el 21/12/2026).
    for armar in (chat_cenefas.herramientas_para, chat_finanzas.herramientas_para, vlt.herramientas_de,
                  precios_ia.herramientas_de_consulta):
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
    # Con su nombre de verdad, con tilde (la revisión del 21/12/2026: con capitalize() salía «Lucia»).
    assert avisos == [("Carolina Prueba le pidió un cambio a Lucía: «Un filtro por marca». El Escuadrón arma el plan.",
                       31, CAROLINA.id)]


# ---------------------------------------------------------------------------
# Lo que sabe el chat de la oficina y la guía
# ---------------------------------------------------------------------------

AHORA = datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc)


def test_la_oficina_sabe_quien_puede_pedir_y_como():
    """El chat de la oficina anota pedidos (Ivan, 21/12/2026: «cualquier agente, una Clara, lo que sea»): a quien
    puede, con la herramienta; a quien no, le dice qué permiso hace falta, sin mandarlo al mail."""
    sofia = escuadron.POR_CLAVE["sofia"]
    estados = {i.clave: escuadron.estado_de(i, None, AHORA) for i in escuadron.INTEGRANTES}
    for quien in (CAROLINA, SOLE):
        puede = escuadron.contexto(sofia, quien, AHORA, None, True, estados)
        assert agentes.INSTRUCCION_PUEDE_PEDIR in puede and escuadron.EN_LA_OFICINA_SE_ANOTA in puede
        assert agentes.INSTRUCCION_NO_PUEDE_PEDIR not in puede
        assert escuadron.herramientas_de_cambios(quien) == [agentes.HERRAMIENTA_PEDIR_CAMBIO_EN_LA_OFICINA]
    no_puede = escuadron.contexto(sofia, COMUN, AHORA, None, True, estados)
    assert agentes.INSTRUCCION_NO_PUEDE_PEDIR in no_puede and escuadron.EN_LA_OFICINA_SE_ANOTA not in no_puede
    assert escuadron.herramientas_de_cambios(COMUN) == [] and escuadron.herramientas_de_cambios(AGENTE) == []
    # La instrucción va antes de la búsqueda (si la API la rechaza, el contexto se corta desde ahí).
    con_busqueda = escuadron.contexto(sofia, CAROLINA, AHORA, None, True, estados, busca=True)
    assert con_busqueda.index(agentes.INSTRUCCION_PUEDE_PEDIR) < con_busqueda.index("Podés buscar en internet")
    for clave, prompt in escuadron.SYSTEM_PROMPTS.items():
        assert "Un admin también puede pedir un cambio" not in prompt and "pide un admin por mail" not in prompt
        assert "«Pedirle cambios al Escuadrón Lechuza», que da un admin en Administración" in prompt, clave
        assert "EL ESCUADRÓN ES EL SOPORTE DE LA PLATAFORMA" in prompt, clave
        # Ninguna frase que mande un pedido al mail.
        for vieja in ("Acá, en la oficina, no lo podés anotar", "van por mail al equipo", "Las correcciones se "
                      "cuentan por mail", "que le responda a un mail tuyo", "contale cómo le llega al equipo: "
                      "respondiendo a cualquier mail"):
            assert vieja not in prompt, (clave, vieja)


def test_la_guia_ya_no_dice_que_solo_un_admin():
    from app.services import guia

    texto = guia.como_texto(base_url="https://core.example.test")
    assert "si sos admin" not in texto
    assert "«Pedirle cambios al Escuadrón Lechuza», que da un admin en Administración" in texto
    assert "**Quiénes le pueden pedir cambios**" in texto
    # Cualquier agente, también en la oficina; nada al mail; el plan se aprueba sin la oficina.
    assert "los pedidos van por mail" not in texto and "acá no toman pedidos" not in texto
    assert "alcanza solo, sin la oficina" in texto and "**Tus pedidos**" in texto
    # Quien no entra a la oficina pide en «Tus pedidos», a Clara, use la pantalla que use (la revisión del 21/12/2026:
    # con el permiso solo y sin un ayudante en sus pantallas, la guía, que lee Don Tino, lo mandaba al mail).
    (oficina,) = [s for s in guia.SECCIONES if s.clave == "escuadron"]
    (pedir,) = [p for p in oficina.partes if p.titulo == "Pedirles un cambio"]
    dicho = " ".join(pedir.puntos)
    assert not pedir.permisos  # la lee también quien tiene solo el permiso de pedir
    assert ("Si no entrás a la oficina, en **Herramientas → Escuadrón Lechuza → Tus pedidos**, con **Hablar con "
            "Clara**, uses la pantalla que uses") in dicho
    assert "Si entrás, a cualquiera de los ocho" in dicho
    assert "en todas menos en" not in dicho and "o por mail" not in dicho
    # El mail queda como una forma más, después de la plataforma.
    assert dicho.index("Tus pedidos") < dicho.index("mail")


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
        _cuenta(PERMISO, "calendario.view", nombre="Sole Sinoficina", email="sole@ejemplo.test"),  # sin la oficina: sí
        _cuenta("calendario.view", nombre="Pepe Comun", email="pepe@ejemplo.test"),
        _cuenta("escuadron.contar", PERMISO, nombre="Valentina", clave_fija=True, email="v@ejemplo.test"),
        _cuenta("platform.admin", nombre="Herramienta", clave_fija=True, email="h@ejemplo.test"),
        _cuenta(nombre="Equipo nocturno", super_=True, email=CUENTAS[0].email.upper()),
        _cuenta(PERMISO, nombre="   ", email="sin.nombre@ejemplo.test"),
    ]
    assert ep.nombres_de_quienes_piden(cuentas) == ["Álvaro Pide", "carolina prueba", "Ivan Jefe", "Sole Sinoficina",
                                                    "Zoe Admin"]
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
    # La lista es de la oficina: sin la oficina (ni contar, ni admin), no, aunque pueda pedir (ve «Tus pedidos»);
    # una externa, tampoco.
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
# «Tus pedidos»: sin la oficina, solo lo suyo (21/12/2026)
# ---------------------------------------------------------------------------

def _app_de_la_pizarra(monkeypatch, estado):
    """Las rutas de la pizarra, con leer y responder_plan de mentira (se anota con qué se los llamó)."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    llamadas = {"leer": [], "responder": []}

    async def leer(_db, _ve, usuario, solo_de=None):
        llamadas["leer"].append((usuario.id, solo_de))
        return {"pedido": [], "plan": []}

    async def responder(_db, fila_id, usuario, ok, comentario="", solo_suyos=False):
        llamadas["responder"].append((fila_id, usuario.id, solo_suyos))
        return None  # como si no estuviera (o no fuera suyo): 404

    async def base():
        yield SimpleNamespace()

    monkeypatch.setattr(rutas.escuadron_pizarra, "leer", leer)
    monkeypatch.setattr(rutas.escuadron_pizarra, "responder_plan", responder)
    monkeypatch.setattr(rutas.escuadron_archivo, "ve_correos", lambda _u: False)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    return TestClient(app), rutas.router.prefix, llamadas


def test_sin_la_oficina_la_pizarra_trae_y_responde_solo_lo_suyo(monkeypatch):
    estado = {"usuario": None}
    c, pre, llamadas = _app_de_la_pizarra(monkeypatch, estado)
    # Quien puede pedir y no entra a la oficina: solo lo suyo, al leer y al responder.
    estado["usuario"] = SOLE
    assert c.get(f"{pre}/pizarra").status_code == 200
    assert c.post(f"{pre}/pizarra/5/respuesta", json={"ok": True}).status_code == 404
    assert llamadas["leer"][-1] == (SOLE.id, SOLE.id) and llamadas["responder"][-1] == (5, SOLE.id, True)
    # La oficina, la cuenta de agente y un admin ven todo; con «mios», solo lo suyo.
    for quien in (CAROLINA, COMUN, AGENTE, ADMIN):
        estado["usuario"] = quien
        assert c.get(f"{pre}/pizarra").status_code == 200
        assert llamadas["leer"][-1] == (quien.id, None), quien.full_name
        c.post(f"{pre}/pizarra/5/respuesta", json={"ok": True})
        assert llamadas["responder"][-1] == (5, quien.id, False), quien.full_name
    estado["usuario"] = CAROLINA
    assert c.get(f"{pre}/pizarra", params={"mios": "true"}).status_code == 200
    assert llamadas["leer"][-1] == (CAROLINA.id, CAROLINA.id)
    # Sin poder pedir ni la oficina, una externa con el permiso o una automática con el permiso: 403, sin leer nada.
    antes = (len(llamadas["leer"]), len(llamadas["responder"]))
    for quien in (_cuenta("calendario.view", uid=40), _cuenta(PERMISO, uid=41, externo=True),
                  _cuenta(PERMISO, uid=42, clave_fija=True), _cuenta("escuadron.oficina", PERMISO, uid=43, externo=True)):
        estado["usuario"] = quien
        assert c.get(f"{pre}/pizarra").status_code == 403
        assert c.post(f"{pre}/pizarra/5/respuesta", json={"ok": True}).status_code == 403
    assert (len(llamadas["leer"]), len(llamadas["responder"])) == antes
    # Decidir sigue siendo de la oficina (y adentro, solo de Ivan): sin la oficina, 403.
    estado["usuario"] = SOLE
    assert c.post(f"{pre}/pizarra/5/decision", json={"decision": "a_produccion"}).status_code == 403
    assert c.get(f"{pre}").status_code == 403


def test_responder_un_pedido_ajeno_sin_la_oficina_es_como_si_no_estuviera():
    fila = SimpleNamespace(id=5, pedido_por_id=CAROLINA.id, estado="plan_listo", titulo="Lo de Carolina")

    class _Base:
        async def get(self, _modelo, _id):
            return fila

    # De otra persona: None (la ruta dice 404), sin tocarlo.
    assert asyncio.run(ep.responder_plan(_Base(), 5, SOLE, True, solo_suyos=True)) is None
    assert fila.estado == "plan_listo"
    # Sin «solo_suyos» (la oficina), lo de siempre: no es suyo ni es admin, no espera su respuesta.
    with pytest.raises(PermissionError):
        asyncio.run(ep.responder_plan(_Base(), 5, SOLE, True))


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
def test_quien_pide_sin_la_oficina_ve_y_aprueba_solo_sus_pedidos(monkeypatch):
    """Ivan (21/12/2026): «cualquier usuario que tenga el permiso habilitado para poder pedir cambios dentro de la
    plataforma». Con «Pedirle cambios…» y sin «Entrar a la oficina…»: pide en el chat de una herramienta y en el de
    la oficina (lo que hace ahí la herramienta) y queda en la pizarra; en «Tus pedidos» ve solo los suyos, con el
    plan, y lo aprueba; no ve ni responde los de los demás; lo que se publica lo decide solo Ivan."""
    async def prueba(d):
        ivan_u = await _persona(d, "Ivan Decide", permisos=("escuadron.oficina",))
        agente_u = await _persona(d, "Valentina Agente", permisos=("escuadron.contar",))
        admin_u = await _persona(d, "Emi Admin", permisos=("calendario.view", "ai.cenefas", "escuadron.oficina",
                                                           "platform.admin", "platform.users.view",
                                                           "platform.users.manage", PERMISO))
        sole_u = await _persona(d, "Sole Sinoficina", permisos=("calendario.view", "ai.cenefas"))
        comun_u = await _persona(d, "Pepe Comun", permisos=("calendario.view", "ai.cenefas"))
        async with d.Sesion() as s:
            (await s.get(User, ivan_u.id)).is_superuser = True
            (await s.get(User, agente_u.id)).clave_fija = True  # la cuenta de agente de las rutinas
            await s.commit()
        monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", ivan_u.id)
        agente, sole, admin = Cliente(d.http, agente_u), Cliente(d.http, sole_u), Cliente(d.http, admin_u)
        ivan, comun = Cliente(d.http, ivan_u), Cliente(d.http, comun_u)
        pedido = {"titulo": "Un filtro por marca", "que_pide": "Filtrar las cenefas por marca"}

        # Sin el permiso: el chat no lo anota, no la manda al mail y no ve la pizarra.
        async with d.Sesion() as s:
            r = await agentes.pedir_cambio(s, "lucia", await s.get(User, sole_u.id), pedido, "/materiales/cenefas")
            assert r == ep.NO_PUEDE_PEDIR and "mail" not in r
            assert (await s.execute(select(PizarraEscuadron.id).where(
                PizarraEscuadron.pedido_por_id == sole_u.id))).first() is None
        assert (await sole.get("/escuadron/pizarra")).status_code == 403

        # Un admin le da solo «Pedirle cambios…», sin la oficina.
        r = await admin.patch(f"/admin/users/{sole_u.id}/permissions", json={
            "permissions": ["calendario.view", "ai.cenefas", PERMISO]})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            sole_cuenta = await s.get(User, sole_u.id)
            assert PERMISO in sole_cuenta.permissions and "escuadron.oficina" not in sole_cuenta.permissions

        # Pide en el chat de Lucía, en Cenefas.
        async with d.Sesion() as s:
            r = await agentes.pedir_cambio(s, "lucia", await s.get(User, sole_u.id), pedido, "/materiales/cenefas")
            await s.commit()
        assert r.startswith(agentes.ANOTADO), r
        n = int(r[len(agentes.ANOTADO):].split(":", 1)[0])
        # Y en el chat de la oficina, a Clara (lo que hace ahí pedir_cambio_al_escuadron), con la pantalla que toca.
        monkeypatch.setattr(escuadron, "_abrir_sesion", d.Sesion)
        texto = await escuadron.anotar_pedido(escuadron.POR_CLAVE["clara"], sole_cuenta, {
            "titulo": "Un aviso cuando cambia un precio", "que_pide": "Que avise en la campanita",
            "pantalla": "Listas de monitoreo"})
        assert texto.startswith(agentes.ANOTADO), texto
        m = int(texto[len(agentes.ANOTADO):].split(":", 1)[0])
        async with d.Sesion() as s:
            f = await s.get(PizarraEscuadron, m)
            assert (f.pedido_por_id, f.agente, f.pantalla, f.estado) == (sole_u.id, "clara", "Listas de monitoreo",
                                                                         "anotado")
            # Otro pedido, de Emi, y algo del plan grande: no son de Sole.
            ajeno = (await ep.pedir_cambio(s, "valentina", await s.get(User, admin_u.id), "Lo de Emi", "Algo")).id
            grande = (await ep.anotar(s, "plan", "El plan grande")).id
            await s.commit()
        # La oficina la cuenta entre quienes pueden.
        assert "Sole Sinoficina" in (await admin.get("/escuadron/pueden-pedir")).json()["nombres"]

        # El Escuadrón deja los planes listos; a ella le llega a la campanita, que la lleva a sus pedidos.
        plan = "1. Un filtro por marca\n\nLo pensaron: Sofía (producto), Tomás (técnico), Lucía (diseño)"
        for x in (n, ajeno):
            r = await agente.patch(f"/escuadron/pizarra/{x}", json={"plan": plan, "estado": "plan_listo"})
            assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            avisos = (await s.execute(select(Notificacion.mensaje).where(
                Notificacion.user_id == sole_u.id, Notificacion.origen_ref == str(n)))).scalars().all()
        assert any("miralo (tocando este aviso)" in a for a in avisos), avisos
        assert not any("pizarra de la oficina" in a for a in avisos), avisos

        # «Tus pedidos»: los suyos, sin el plan grande ni lo de los demás.
        r = await sole.get("/escuadron/pizarra")
        assert r.status_code == 200, r.text
        assert {f["id"] for f in r.json()["pedido"]} == {n, m} and r.json()["plan"] == []
        suyo = next(f for f in r.json()["pedido"] if f["id"] == n)
        assert suyo["puede_responder"] and suyo["plan"] == plan and not suyo["puede_decidir"]
        # Con la vista de la pantalla (la pizarra abierta), también solo lo suyo; la biblioteca es de la oficina.
        r = await sole.get("/escuadron/pizarra", params={"vista": "abierta"})
        assert r.status_code == 200, r.text
        assert {f["id"] for f in r.json()["pedido"]} == {n, m} and r.json()["plan"] == []
        assert r.json()["terminados"] == 0 and r.json()["recien_terminados"] == []
        assert (await sole.get("/escuadron/pizarra/terminados")).status_code == 403
        # Lo de los demás ni lo responde (ni se sabe que existe); a la oficina y a su lista no entra.
        assert (await sole.post(f"/escuadron/pizarra/{ajeno}/respuesta", json={"ok": True})).status_code == 404
        assert (await sole.get("/escuadron")).status_code == 403
        assert (await sole.get("/escuadron/pueden-pedir")).status_code == 403
        # Aprueba su plan (y ya no espera su respuesta).
        r = await sole.post(f"/escuadron/pizarra/{n}/respuesta", json={"ok": True})
        assert r.status_code == 200 and r.json()["estado"] == "aprobado", r.text
        assert (await sole.post(f"/escuadron/pizarra/{n}/respuesta", json={"ok": True})).status_code == 403
        async with d.Sesion() as s:
            assert (await s.get(PizarraEscuadron, ajeno)).estado == "plan_listo"  # el de Emi, intacto

        # Lo construyen y lo decide solo Ivan: ni ella ni un admin.
        r = await agente.patch(f"/escuadron/pizarra/{n}", json={
            "pr": "https://github.com/IvanCasaviejaTI/marketingTienda/pull/998", "estado": "para_ivan"})
        assert r.status_code == 200, r.text
        url = f"/escuadron/pizarra/{n}/decision"
        assert (await sole.post(url, json={"decision": "a_produccion"})).status_code == 403
        assert (await admin.post(url, json={"decision": "a_produccion"})).status_code == 403
        assert (await ivan.post(url, json={"decision": "a_produccion"})).status_code == 200
        mio = next(f for f in (await sole.get("/escuadron/pizarra")).json()["pedido"] if f["id"] == n)
        assert mio["decision"] == "a_produccion" and mio["decision_pendiente"] and not mio["puede_decidir"]

        # Uno de los suyos termina (lo descartan): sale de la vista abierta, contado entre sus terminados, y en «Tus
        # pedidos» (sin `vista`) lo sigue viendo, porque no tiene la biblioteca. Lo terminado de otros no se cuenta.
        r = await agente.patch(f"/escuadron/pizarra/{m}", json={"estado": "descartado"})
        assert r.status_code == 200, r.text
        abierta = (await sole.get("/escuadron/pizarra", params={"vista": "abierta"})).json()
        assert [f["id"] for f in abierta["pedido"]] == [n] and abierta["terminados"] == 1
        assert abierta["recien_terminados"] == [{"id": m, "estado": "descartado"}]
        assert {f["id"] for f in (await sole.get("/escuadron/pizarra")).json()["pedido"]} == {n, m}

        # Quien no puede pedir ni entra a la oficina: nada.
        assert (await comun.get("/escuadron/pizarra")).status_code == 403
        assert (await comun.post(f"/escuadron/pizarra/{ajeno}/respuesta", json={"ok": True})).status_code == 403
        # La oficina sigue viendo todo; con «mios», cada uno lo suyo.
        j = (await admin.get("/escuadron/pizarra")).json()
        assert {n, m, ajeno} <= {f["id"] for f in j["pedido"]} and grande in {f["id"] for f in j["plan"]}
        j = (await admin.get("/escuadron/pizarra", params={"mios": "true"})).json()
        assert [f["id"] for f in j["pedido"]] == [ajeno] and j["plan"] == []
    correr(prueba)


@_con_base
def test_con_solo_el_calendario_y_el_permiso_pide_en_tus_pedidos_y_lo_ve_ahi(monkeypatch):
    """La revisión del 21/12/2026: un admin le da solo «Pedirle cambios…» a alguien que usa el Calendario (o
    Packaging, Medios, Redexpres, el Tablero: pantallas sin un ayudante abajo a la derecha). Antes la oficina le
    daba 403 y no tenía dónde pedir. Ahora, en «Tus pedidos», le habla a Clara, ella lo anota y el pedido aparece
    ahí mismo, con su estado; con los demás del Escuadrón no habla y la oficina sigue cerrada."""
    import ia_simulada as sim

    from app.services import ia_cliente

    async def prueba(d):
        sole_u = await _persona(d, "Sole Calendario", permisos=("calendario.view", PERMISO))
        sole = Cliente(d.http, sole_u)
        api = sim.ApiGrabada([
            sim.mensaje([sim.texto("Eso hoy no se puede: te lo anoto."), sim.herramienta(
                "pedir_cambio_al_escuadron", {"titulo": "Un filtro por agencia en el calendario",
                                              "que_pide": "Filtrar las tareas del calendario por agencia",
                                              "por_que": "Para ver lo de cada agencia de un vistazo"})],
                        "tool_use"),
            sim.mensaje([sim.texto("Listo: lo vas a ver acá, en «Tus pedidos».")]),
        ])

        async def sin_registrar(*_a, **_k):
            return None

        monkeypatch.setattr(escuadron.settings, "ANTHROPIC_API_KEY", "sk-ant-simulada")
        monkeypatch.setattr(escuadron.settings, "ESCUADRON_CHAT_ACTIVO", True)
        monkeypatch.setattr(escuadron.settings, "ESCUADRON_BUSQUEDA_WEB", False)
        monkeypatch.setattr(ia_cliente, "cliente_anthropic", api.cliente)
        monkeypatch.setattr(escuadron, "registrar_uso", sin_registrar)
        # Lo anota con una sesión propia: la de esta base de prueba.
        monkeypatch.setattr(escuadron, "_abrir_sesion", d.Sesion)

        # Sin la oficina y sin pedidos todavía.
        assert (await sole.get("/escuadron")).status_code == 403
        r = await sole.get("/escuadron/pizarra")
        assert r.status_code == 200 and r.json()["pedido"] == [], r.text
        # Con quién pide: Clara.
        r = await sole.get("/escuadron/para-pedir")
        assert r.status_code == 200, r.text
        assert r.json()["integrante"]["clave"] == "clara" and r.json()["chat"]["activo"] is True
        # Con los demás no habla (y no se llama a la IA).
        assert (await sole.post("/escuadron/sofia/hablar", json={"mensaje": "Hola", "historial": []})).status_code == 403
        assert api.pedidos == []

        # Le cuenta a Clara lo que necesita: lo anota.
        r = await sole.post("/escuadron/clara/hablar", json={"mensaje": "Quiero filtrar el calendario por agencia",
                                                             "historial": []})
        assert r.status_code == 200, r.text
        from test_escuadron import _dicho, _eventos
        assert _dicho(_eventos(r)) == "Eso hoy no se puede: te lo anoto.\n\nListo: lo vas a ver acá, en «Tus pedidos»."
        assert [t["name"] for t in api.pedidos[0]["tools"]] == ["pedir_cambio_al_escuadron"]

        # Y lo ve ahí: a su nombre, pedido a Clara, desde «Tus pedidos», esperando el plan.
        r = await sole.get("/escuadron/pizarra")
        assert r.status_code == 200, r.text
        (suyo,) = r.json()["pedido"]
        assert (suyo["titulo"], suyo["agente"], suyo["pantalla"], suyo["estado"], suyo["es_pedido_de_cambio"]) == (
            "Un filtro por agencia en el calendario", "clara", escuadron.PANTALLA_DE_TUS_PEDIDOS, "anotado", True)
        async with d.Sesion() as s:
            fila = await s.get(PizarraEscuadron, suyo["id"])
            assert fila.pedido_por_id == sole_u.id and fila.quien == "Sole Calendario"
    correr(prueba)
