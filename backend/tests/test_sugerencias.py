"""Las sugerencias (0137): las agencias (y cualquiera) proponen y ven en qué quedó.

Ivan (25/11/2026, H-082 del cuaderno; OK el 30/12/2026): «una sección o botón de Sugerencias donde las agencias
puedan dejar comentarios. Cada sugerencia tendría un estado visible (Recibida, En evaluación, Implementada), así
ven que su aporte se tiene en cuenta. Sirve para priorizar con información real de quienes la usan».

- Dejar una lo puede cualquiera, sin permiso (también la agencia, que no puede tener otros que los suyos).
- Cada uno ve las suyas; una cuenta de agencia, también las de su agencia. Nadie más.
- `sugerencias.gestionar` (viene con Admin; el superadmin siempre; una externa nunca): verlas todas, filtrar,
  cambiar el estado y responder. «No por ahora» lleva el motivo.
- A quien la dejó le llega a la campanita cuando cambia el estado o le responden (no a quien la cambia).

Las reglas van sin base; el circuito de punta a punta, con una base Postgres (TEST_DATABASE_URL). Los nombres y
las agencias son inventados.
"""
import asyncio
import importlib.util
import os
import pathlib
from types import SimpleNamespace

import pytest

from app.core import externos
from app.services import sugerencias as svc

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


def _cuenta(*permisos, uid=7, nombre="Carla Prueba", super_=False, externo=False, empresa=None):
    return SimpleNamespace(id=uid, full_name=nombre, permissions=list(permisos), is_superuser=super_,
                           es_externo=externo, empresa=empresa, clave_fija=False, calendario_alcance="todo",
                           mundos=["tienda_inglesa"], is_active=True)


GESTORA = _cuenta("calendario.view", svc.PERMISO, uid=8, nombre="Gestora")
COMUN = _cuenta("calendario.view", "tablero.view", uid=9, nombre="Pepe Comun")
JEFE = _cuenta(uid=10, nombre="Ivan Jefe", super_=True)
AGENCIA = _cuenta("calendario.view", "tareas.view", "tablero.view", uid=50, nombre="Ana Pampa", externo=True,
                  empresa="  Agencia   Pampa ")


# ---------------------------------------------------------------------------
# El permiso
# ---------------------------------------------------------------------------

def test_el_permiso_viene_con_admin_y_una_agencia_no_lo_puede_tener():
    from app.core.mundos import es_del_equipo_de_tienda_inglesa
    from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES, LO_DE_TIENDA, SOLO_A_MANO, is_view_permission

    assert svc.PERMISO == "sugerencias.gestionar" and svc.PERMISO in ALL_PERMISSIONS
    descripcion = ALL_PERMISSIONS[svc.PERMISO]
    for frase in ("Ver todas las sugerencias", "por agencia", "Recibida, En evaluación, Implementada o No por ahora",
                  "a quien la dejó le llega el aviso"):
        assert frase in descripcion, frase
    # No es confidencial: viene con Admin (así un admin lo puede dar) y no con Usuario ni Viewer.
    assert svc.PERMISO not in SOLO_A_MANO and svc.PERMISO not in LO_DE_TIENDA
    roles = {r["name"]: r["permissions"] for r in DEFAULT_ROLES}
    assert svc.PERMISO in roles["Admin"] and svc.PERMISO in roles["Superadmin"]
    assert svc.PERMISO not in roles["Usuario"] and svc.PERMISO not in roles["Viewer"]
    assert not is_view_permission(svc.PERMISO)
    # Una cuenta externa nunca (la base, el panel y require_permission lo frenan).
    assert svc.PERMISO not in externos.PERMISOS_DE_EXTERNOS
    assert externos.permisos_no_permitidos(["tablero.view", svc.PERMISO]) == [svc.PERMISO]
    # Es del equipo: quien lo tiene es de Tienda (lo dan los admins).
    assert es_del_equipo_de_tienda_inglesa([svc.PERMISO])


def test_quien_las_administra():
    assert svc.puede_gestionar(GESTORA) and svc.puede_gestionar(JEFE)
    assert not svc.puede_gestionar(COMUN) and not svc.puede_gestionar(None)
    # Una agencia, aunque se lo tildaran.
    assert not svc.puede_gestionar(_cuenta(svc.PERMISO, externo=True, empresa="Publicis"))
    assert not svc.puede_gestionar(_cuenta(svc.PERMISO, super_=True, externo=True, empresa="Publicis"))


def test_que_agencia_ve_cada_uno():
    assert svc.clave_de_su_agencia(AGENCIA) == "agencia pampa"
    assert svc.empresa_al_dejarla(AGENCIA) == "Agencia Pampa"
    assert svc.clave_de_su_agencia(_cuenta(externo=True, empresa="Diseñadores")) == "disenadores"
    # Del equipo, ninguna (aunque tenga algo escrito en empresa).
    for quien in (COMUN, GESTORA, JEFE, _cuenta(empresa="Publicis")):
        assert svc.clave_de_su_agencia(quien) is None and svc.empresa_al_dejarla(quien) is None
    # Una cuenta externa sin empresa: solo las suyas.
    assert svc.clave_de_su_agencia(_cuenta(externo=True, empresa="  ")) is None


# ---------------------------------------------------------------------------
# Lo que se escribe
# ---------------------------------------------------------------------------

def test_lo_que_se_escribe_al_dejarla():
    assert svc.validar_nueva("  Filtrar   el tablero \n por fecha ", "  Para ver la semana.\nY la otra.  ", " Tablero ") == (
        "Filtrar el tablero por fecha", "Para ver la semana.\nY la otra.", "tablero")
    assert svc.validar_nueva("Algo", "Más", "") == ("Algo", "Más", None)
    assert svc.validar_nueva("Algo", "Más", None) == ("Algo", "Más", None)
    for titulo, detalle, pantalla, mensaje in (
        ("   ", "x", None, svc.NO_TITULO),
        (None, "x", None, svc.NO_TITULO),
        ("x" * (svc.MAX_TITULO + 1), "x", None, svc.TITULO_LARGO),
        ("Algo", " \n ", None, svc.NO_DETALLE),
        ("Algo", "x" * (svc.MAX_DETALLE + 1), None, svc.DETALLE_LARGO),
        ("Algo", "x", "<script>", svc.PANTALLA_MAL),
        ("Algo", "x", "x" * 41, svc.PANTALLA_MAL),
    ):
        with pytest.raises(ValueError) as err:
            svc.validar_nueva(titulo, detalle, pantalla)
        assert str(err.value) == mensaje
    # Justo en el tope, sí (los espacios de más no cuentan).
    assert svc.validar_nueva(f"  {'x' * svc.MAX_TITULO}  ", "x", None)[0] == "x" * svc.MAX_TITULO
    # Los mensajes dicen qué hacer, en castellano.
    assert "título corto" in svc.NO_TITULO and "detalle" in svc.NO_DETALLE


def test_el_cambio_de_estado():
    # Lo que no se manda queda como estaba.
    assert svc.validar_cambio("recibida", None) == ("recibida", None)
    assert svc.validar_cambio("recibida", "Hola", estado="en_evaluacion") == ("en_evaluacion", "Hola")
    # Una respuesta mandada la reemplaza; en blanco la borra.
    assert svc.validar_cambio("recibida", "Hola", respuesta=" Chau ", cambia_respuesta=True) == ("recibida", "Chau")
    assert svc.validar_cambio("recibida", "Hola", respuesta="  ", cambia_respuesta=True) == ("recibida", None)
    # Se puede volver atrás (quien administra se puede equivocar).
    assert svc.validar_cambio("implementada", None, estado="en_evaluacion") == ("en_evaluacion", None)
    # «No por ahora» pide el motivo: el que se manda o el que ya tenía.
    with pytest.raises(ValueError, match="escribí el motivo"):
        svc.validar_cambio("recibida", None, estado="no_por_ahora")
    with pytest.raises(ValueError, match="escribí el motivo"):
        svc.validar_cambio("recibida", "Ya", estado="no_por_ahora", respuesta="", cambia_respuesta=True)
    assert svc.validar_cambio("recibida", "No entra", estado="no_por_ahora") == ("no_por_ahora", "No entra")
    with pytest.raises(ValueError, match="escribí el motivo"):
        svc.validar_cambio("no_por_ahora", "No entra", respuesta=None, cambia_respuesta=True)
    with pytest.raises(ValueError) as err:
        svc.validar_cambio("recibida", None, estado="archivada")
    assert str(err.value) == svc.ESTADO_MAL
    with pytest.raises(ValueError) as err:
        svc.validar_cambio("recibida", None, respuesta="x" * (svc.MAX_RESPUESTA + 1), cambia_respuesta=True)
    assert str(err.value) == svc.RESPUESTA_LARGA
    assert svc.ESTADOS == ("recibida", "en_evaluacion", "implementada", "no_por_ahora")
    assert svc.NOMBRES == {"recibida": "Recibida", "en_evaluacion": "En evaluación", "implementada": "Implementada",
                           "no_por_ahora": "No por ahora"}


def test_lo_que_dice_el_aviso():
    m = svc.mensaje_del_aviso
    assert m("Filtro", "recibida", "en_evaluacion", None, None) == "Tu sugerencia «Filtro» pasó a «En evaluación»."
    assert m("Filtro", "recibida", "en_evaluacion", None, "Lo miramos") == (
        "Tu sugerencia «Filtro» pasó a «En evaluación». El equipo te respondió: Lo miramos")
    # La respuesta que ya tenía no se repite.
    assert m("Filtro", "en_evaluacion", "implementada", "Lo miramos", "Lo miramos") == (
        "Tu sugerencia «Filtro» pasó a «Implementada»: ya está en la plataforma. ¡Gracias por proponerla!")
    assert m("Filtro", "recibida", "no_por_ahora", None, "No entra este mes") == (
        "Tu sugerencia «Filtro» quedó en «No por ahora». El motivo: No entra este mes")
    # Solo una respuesta nueva, sin cambiar el estado.
    assert m("Filtro", "recibida", "recibida", None, "Buena idea") == "El equipo respondió tu sugerencia «Filtro»: Buena idea"
    # Nada que contar: ni estado nuevo ni respuesta nueva (o le borraron la respuesta).
    assert m("Filtro", "recibida", "recibida", "Hola", "Hola") is None
    assert m("Filtro", "recibida", "recibida", "Hola", None) is None
    # Un título o una respuesta largos se cortan.
    largo = m("x" * 200, "recibida", "en_evaluacion", None, "y" * 900)
    assert "«" + "x" * 79 + "…»" in largo and largo.endswith("y" * 299 + "…") and len(largo) < 500


def test_como_se_ve_una_sugerencia():
    from datetime import datetime, timezone

    s = SimpleNamespace(id=3, titulo="Filtro", detalle="Por fecha", pantalla="tablero", estado="recibida",
                        respuesta=None, created_at=datetime(2026, 12, 30, 15, tzinfo=timezone.utc),
                        estado_cambiado_at=None, creada_por_id=50, empresa="Agencia Pampa")
    j = svc.a_json(s, 50)
    assert j == {"id": 3, "titulo": "Filtro", "detalle": "Por fecha", "pantalla": "tablero", "estado": "recibida",
                 "respuesta": None, "creadaEl": "2026-12-30T15:00:00+00:00", "estadoCambiadoEl": None,
                 "propia": True, "quien": None, "empresa": "Agencia Pampa"}
    # Quién la cambió, solo a quien las administra.
    assert "cambiadaPor" not in j
    g = svc.a_json(s, 8, "Ana Pampa", cambiada_por="Gestora", para_quien_gestiona=True)
    assert g["propia"] is False and g["quien"] == "Ana Pampa" and g["cambiadaPor"] == "Gestora"
    # De una cuenta borrada (sin autor): de nadie.
    assert svc.a_json(SimpleNamespace(**{**vars(s), "creada_por_id": None}), 50)["propia"] is False
    assert svc.contar_por_estado(["recibida", "recibida", "implementada", "otra"]) == {
        "recibida": 2, "en_evaluacion": 0, "implementada": 1, "no_por_ahora": 0}


# ---------------------------------------------------------------------------
# La agencia llega, la campanita muestra el aviso y el aviso lleva a su lugar
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("ruta,permitida", [
    ("/api/v1/sugerencias", True),
    ("/api/v1/sugerencias/todas", True),  # llega, pero la ruta pide el permiso (403)
    ("/api/v1/sugerencias/5", True),
    ("/api/v1/sugerenciasx", False),
    ("/api/v1/sugerencia", False),
])
def test_la_agencia_llega_a_sus_sugerencias(ruta, permitida):
    assert externos.ruta_permitida(ruta, "/api/v1") is permitida


def test_la_campanita_muestra_el_aviso_a_cualquiera():
    from app.api.routes.watchlist import _notif_visible

    aviso = SimpleNamespace(origen_tipo=svc.ORIGEN)
    # Sin ningún permiso (un local, alguien con solo el calendario): es de su sugerencia.
    for quien in (_cuenta(), _cuenta("calendario.view"), _cuenta("ai.don_tino"), JEFE):
        assert _notif_visible(quien, aviso)
    # La regla de las Listas sigue igual para lo que no tiene origen.
    assert not _notif_visible(_cuenta("calendario.view"), SimpleNamespace(origen_tipo=None))


def test_a_la_agencia_le_llega_el_aviso_aunque_no_tenga_el_tablero():
    from app.api.routes.watchlist import _recortar_al_alcance

    avisos = [SimpleNamespace(origen_tipo=svc.ORIGEN, origen_ref="3"),
              SimpleNamespace(origen_tipo="calendario_aviso", origen_ref="br-1:av-1"),
              SimpleNamespace(origen_tipo="precio_cambio", origen_ref=None)]
    sin_tablero = _cuenta(uid=51, externo=True, empresa="Publicis")
    sin_tablero.calendario_alcance = "nada"
    vistos = asyncio.run(_recortar_al_alcance(None, sin_tablero, avisos, externo=True))
    assert [n.origen_tipo for n in vistos] == [svc.ORIGEN]
    con_tablero = _cuenta("tablero.view", uid=52, externo=True, empresa="Publicis")
    con_tablero.calendario_alcance = "nada"
    vistos = asyncio.run(_recortar_al_alcance(None, con_tablero, avisos[:1], externo=True))
    assert [n.origen_tipo for n in vistos] == [svc.ORIGEN]


def test_el_aviso_lleva_a_la_sugerencia():
    from app.services import avisos_por_mail as apm

    assert svc.destino_del_aviso("12") == "/sugerencias?id=12"
    for raro in (None, "", "../admin", "12; drop"):
        assert svc.destino_del_aviso(raro) == "/sugerencias"
    # El botón del mail, lo mismo (y el aviso puede salir por mail: no es del tablero).
    assert apm.destino(SimpleNamespace(origen_tipo=svc.ORIGEN, origen_ref="12", watchlist_item_id=None)) == (
        "/sugerencias?id=12")
    assert apm.va_por_mail(svc.ORIGEN, "12")


# ---------------------------------------------------------------------------
# El aviso de una nueva, a quienes las administran
# ---------------------------------------------------------------------------

def test_lo_que_dice_el_aviso_de_una_nueva():
    assert svc.mensaje_de_nueva("Filtrar por fecha", "Ana Pampa", "Agencia Pampa") == (
        "Ana Pampa (Agencia Pampa) dejó una sugerencia: «Filtrar por fecha». Mirala en Sugerencias, en «Todas».")
    assert svc.mensaje_de_nueva("Exportar", "  Lucía   Equipo ", None).startswith("Lucía Equipo dejó una sugerencia")
    assert svc.mensaje_de_nueva("Exportar", None, None).startswith("Alguien dejó una sugerencia")
    assert "«" + "x" * 79 + "…»" in svc.mensaje_de_nueva("x" * 200, "Ana", None)
    assert svc.ORIGEN_NUEVA != svc.ORIGEN


def test_a_quienes_les_llega_el_aviso_de_una_nueva():
    cuentas = [
        (1, [svc.PERMISO], False, False, False),            # quien las administra
        (2, [], True, False, False),                        # el superadmin
        (3, ["calendario.view"], False, False, False),      # del equipo, sin el permiso
        (4, [svc.PERMISO], False, True, False),             # una externa (la base no la deja tenerlo)
        (5, [svc.PERMISO, "escuadron.contar"], False, False, True),  # una cuenta de agente
        (6, [svc.PERMISO], False, False, False),            # quien la dejó
        (7, None, False, False, False),
    ]
    assert svc.quienes_reciben_la_nueva(cuentas, salvo=6) == [1, 2]
    assert svc.quienes_reciben_la_nueva(cuentas, salvo=None) == [1, 2, 6]
    assert svc.quienes_reciben_la_nueva([], salvo=1) == []


def test_el_aviso_de_una_nueva_lo_ve_solo_quien_las_administra():
    from app.api.routes.watchlist import _notif_visible, _recortar_al_alcance

    aviso = SimpleNamespace(origen_tipo=svc.ORIGEN_NUEVA, origen_ref="5")
    assert _notif_visible(GESTORA, aviso) and _notif_visible(JEFE, aviso)
    # Si le sacan el permiso, deja de verlo.
    assert not _notif_visible(COMUN, aviso) and not _notif_visible(_cuenta(), aviso)
    # Una agencia nunca (aunque le hubiera llegado).
    agencia = _cuenta("tablero.view", svc.PERMISO, uid=54, externo=True, empresa="Publicis")
    agencia.calendario_alcance = "nada"
    assert asyncio.run(_recortar_al_alcance(None, agencia, [aviso], externo=True)) == []


def test_el_aviso_de_una_nueva_lleva_a_todas():
    from app.services import avisos_por_mail as apm

    assert svc.destino_del_aviso_de_nueva("12") == "/sugerencias?vista=todas&id=12"
    for raro in (None, "", "../admin", "12; drop"):
        assert svc.destino_del_aviso_de_nueva(raro) == "/sugerencias?vista=todas"
    assert apm.destino(SimpleNamespace(origen_tipo=svc.ORIGEN_NUEVA, origen_ref="12", watchlist_item_id=None)) == (
        "/sugerencias?vista=todas&id=12")
    # Por mail, según lo que cada uno tenga prendido (no es del tablero).
    assert apm.va_por_mail(svc.ORIGEN_NUEVA, "12")


def test_la_guia_lo_cuenta_a_todos():
    from app.services import guia

    (primeros,) = [s for s in guia.SECCIONES if s.clave == "primeros-pasos"]
    (parte,) = [p for p in primeros.partes if p.titulo == "Sugerencias"]
    assert parte.quienes == guia.TODOS and not parte.permisos
    dicho = " ".join(parte.puntos)
    for frase in ("**Sugerencias**", "abajo del menú", "arriba de tu tablero", "**Recibida**", "**En evaluación**",
                  "**Implementada**", "**No por ahora**", "campanita"):
        assert frase in dicho, frase


# ---------------------------------------------------------------------------
# Las rutas: quién llega y lo que se rechaza antes de tocar la base
# ---------------------------------------------------------------------------

class _SinBase:
    """Una «base» que no se puede usar: lo que se prueba acá se resuelve antes."""

    def __getattr__(self, nombre):
        raise AssertionError(f"no tendría que tocar la base ({nombre})")


def _app(estado):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import sugerencias as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user

    async def base():
        yield _SinBase()

    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    return TestClient(app)


def test_ver_todas_y_cambiar_el_estado_piden_el_permiso():
    estado = {"usuario": None}
    c = _app(estado)
    for quien in (COMUN, AGENCIA, _cuenta(svc.PERMISO, uid=53, externo=True, empresa="Publicis")):
        estado["usuario"] = quien
        r = c.get("/sugerencias/todas")
        assert r.status_code == 403 and svc.PERMISO in r.json()["detail"], quien.full_name
        assert c.patch("/sugerencias/1", json={"estado": "implementada"}).status_code == 403, quien.full_name


def test_lo_que_se_rechaza_al_dejarla_no_toca_la_base():
    estado = {"usuario": AGENCIA}
    c = _app(estado)
    for cuerpo, mensaje in (
        ({"titulo": "  ", "detalle": "Algo"}, svc.NO_TITULO),
        ({"titulo": "x" * (svc.MAX_TITULO + 1), "detalle": "Algo"}, svc.TITULO_LARGO),
        ({"titulo": "Algo"}, svc.NO_DETALLE),
        ({"titulo": "Algo", "detalle": "Algo", "pantalla": "../admin"}, svc.PANTALLA_MAL),
    ):
        r = c.post("/sugerencias", json=cuerpo)
        assert r.status_code == 422 and r.json()["detail"] == mensaje, cuerpo
    # Campos que no existen: no.
    assert c.post("/sugerencias", json={"titulo": "Algo", "detalle": "Algo", "estado": "implementada"}).status_code == 422
    # Quien administra tampoco puede mandar un estado inventado (antes de tocar la base).
    estado["usuario"] = GESTORA
    r = c.get("/sugerencias/todas", params={"estado": "x" * 41})
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# La 0137
# ---------------------------------------------------------------------------

def _migracion():
    ruta = pathlib.Path(__file__).resolve().parents[1] / "migrations" / "versions" / "0137_sugerencias.py"
    spec = importlib.util.spec_from_file_location("m0137", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_la_0137_da_el_permiso_a_los_admins_y_crea_la_tabla_con_los_mismos_estados():
    from app.models.sugerencia import Sugerencia

    m = _migracion()
    assert (m.revision, m.down_revision) == ("0137", "0136") and m.PERMISO == svc.PERMISO
    assert m.ROLES == ("Superadmin", "Admin") and m.ESTADOS == svc.ESTADOS
    # Al lado de los de usuarios (así sale en Administración), sin repetir.
    assert m.con_permiso(["platform.admin", "platform.users.manage", "x"]) == [
        "platform.admin", "platform.users.manage", svc.PERMISO, "x"]
    assert m.con_permiso(["a"]) == ["a", svc.PERMISO] and m.con_permiso(None) == [svc.PERMISO]
    assert m.con_permiso([svc.PERMISO, "a"]) == [svc.PERMISO, "a"]
    # A las personas: solo a quien ya es admin o superadmin, ni externas ni automáticas.
    assert m.para_la_cuenta(["platform.admin"], False) == ["platform.admin", svc.PERMISO]
    assert m.para_la_cuenta([], True) == [svc.PERMISO]
    assert m.para_la_cuenta(["calendario.view"], False) == ["calendario.view"]
    assert m.para_la_cuenta(["platform.admin"], False, externo=True) == ["platform.admin"]
    assert m.para_la_cuenta(["platform.admin"], False, clave_fija=True) == ["platform.admin"]
    assert m.para_la_cuenta(None, False) == []
    assert m.sin_permiso(["a", svc.PERMISO, "b"]) == ["a", "b"] and m.sin_permiso(None) == []
    # El modelo dice lo mismo que la migración.
    tabla = Sugerencia.__table__
    assert tabla.name == "sugerencias"
    assert tabla.c.titulo.type.length == svc.MAX_TITULO and tabla.c.pantalla.type.length == 40
    assert tabla.c.empresa.type.length == 120 and tabla.c.estado.server_default.arg == svc.ESTADO_INICIAL
    (ck,) = [c for c in tabla.constraints if getattr(c, "name", None) == "ck_sugerencias_estado"]
    assert all(f"'{e}'" in str(ck.sqltext) for e in svc.ESTADOS)


# ---------------------------------------------------------------------------
# Con la base: de punta a punta
# ---------------------------------------------------------------------------

if URL:
    from app.models.sugerencia import Sugerencia
    from test_tablero_agencia_api import Cliente, _avisos, _persona, correr


def _ids(respuesta) -> list[int]:
    return [x["id"] for x in respuesta.json()["sugerencias"]]


@_con_base
def test_la_agencia_deja_una_y_la_ven_los_de_su_agencia_y_nadie_mas():
    async def prueba(d):
        ana, beto, bruno, lucia = (Cliente(d.http, u) for u in (d.a1, d.a2, d.b1, d.lucia))
        r = await ana.post("/sugerencias", json={"titulo": "  Filtrar   el tablero por fecha ",
                                                 "detalle": "Para ver lo de esta semana", "pantalla": "tablero"})
        assert r.status_code == 201, r.text
        s = r.json()
        assert s["titulo"] == "Filtrar el tablero por fecha" and s["estado"] == "recibida"
        assert s["pantalla"] == "tablero" and s["propia"] is True and s["creadaEl"]
        assert s["empresa"] == f"Agencia Pampa {d.sufijo}" and s["respuesta"] is None

        # Ana la ve, con su estado.
        r = await ana.get("/sugerencias")
        assert r.status_code == 200, r.text
        assert r.json()["puedeGestionar"] is False and r.json()["conLasDeSuAgencia"] is True
        assert _ids(r) == [s["id"]]
        # Beto, de la misma agencia (escrita distinto en su cuenta), también, con el nombre de Ana.
        r = await beto.get("/sugerencias")
        (x,) = [x for x in r.json()["sugerencias"] if x["id"] == s["id"]]
        assert x["propia"] is False and x["quien"] == "Ana Pampa"
        # Bruno (otra agencia) y Lucía (del equipo), no.
        for c in (bruno, lucia):
            r = await c.get("/sugerencias")
            assert r.status_code == 200 and s["id"] not in _ids(r)

        # Lucía deja la suya: la ve solo ella (el equipo no tiene agencia).
        r = await lucia.post("/sugerencias", json={"titulo": "Exportar el calendario", "detalle": "A Excel"})
        assert r.status_code == 201, r.text
        assert r.json()["empresa"] is None and r.json()["pantalla"] is None
        de_lucia = r.json()["id"]
        r = await lucia.get("/sugerencias")
        assert _ids(r) == [de_lucia] and r.json()["conLasDeSuAgencia"] is False
        for c in (ana, beto, bruno):
            assert de_lucia not in _ids(await c.get("/sugerencias"))

        # Ni la agencia ni alguien del equipo sin el permiso ven todas o cambian el estado.
        for c in (ana, lucia):
            assert (await c.get("/sugerencias/todas")).status_code == 403
            assert (await c.patch(f"/sugerencias/{s['id']}", json={"estado": "implementada"})).status_code == 403
        async with d.Sesion() as ses:
            assert (await ses.get(Sugerencia, s["id"])).estado == "recibida"

    correr(prueba)


@_con_base
def test_quien_las_administra_ve_todas_filtra_cambia_el_estado_y_le_llega_el_aviso():
    async def prueba(d):
        gestora_u = await _persona(d, "Gestora Sugerencias", permisos=("calendario.view", svc.PERMISO))
        gestora = Cliente(d.http, gestora_u)
        ana, bruno, lucia = Cliente(d.http, d.a1), Cliente(d.http, d.b1), Cliente(d.http, d.lucia)
        ids = {}
        for nombre, c in (("ana", ana), ("bruno", bruno), ("lucia", lucia)):
            r = await c.post("/sugerencias", json={"titulo": f"Idea de {nombre} {d.sufijo}", "detalle": "Algo"})
            assert r.status_code == 201, r.text
            ids[nombre] = r.json()["id"]
        nuestras = set(ids.values())

        # A quien las administra le llega el aviso de cada una nueva (y al superadmin); a nadie más.
        async def nuevas(usuario):
            return [a for a in await _avisos(d, usuario) if a.origen_tipo == svc.ORIGEN_NUEVA]

        avisos_de_nuevas = await nuevas(gestora_u)
        assert [a.origen_ref for a in avisos_de_nuevas] == [str(ids[n]) for n in ("ana", "bruno", "lucia")]
        assert all(a.tipo == svc.ORIGEN_NUEVA for a in avisos_de_nuevas)
        assert avisos_de_nuevas[0].mensaje.startswith(f"Ana Pampa (Agencia Pampa {d.sufijo}) dejó una sugerencia")
        assert avisos_de_nuevas[2].mensaje.startswith("Lucia Equipo dejó una sugerencia")
        assert len(await nuevas(d.promo)) == 3
        for nadie in (d.a1, d.a2, d.b1, d.lucia, d.lider):
            assert await nuevas(nadie) == []
        # Lo ve en su campanita y lo lleva a «Todas».
        r = await gestora.get("/notificaciones")
        assert r.status_code == 200, r.text
        assert sorted(n["origen_ref"] for n in r.json() if n["origen_tipo"] == svc.ORIGEN_NUEVA) == sorted(
            str(i) for i in nuestras)

        async def todas(**params):
            r = await gestora.get("/sugerencias/todas", params=params)
            assert r.status_code == 200, r.text
            return r.json()

        j = await todas()
        por_id = {x["id"]: x for x in j["sugerencias"] if x["id"] in nuestras}
        assert set(por_id) == nuestras
        assert por_id[ids["ana"]]["quien"] == "Ana Pampa" and por_id[ids["ana"]]["empresa"] == f"Agencia Pampa {d.sufijo}"
        assert por_id[ids["lucia"]]["quien"] == "Lucia Equipo" and por_id[ids["lucia"]]["empresa"] is None
        assert {f"Agencia Pampa {d.sufijo}", f"Estudio Sur {d.sufijo}"} <= set(j["agencias"])
        assert set(j["porEstado"]) == set(svc.ESTADOS) and j["porEstado"]["recibida"] >= 3
        # Por agencia (escrita como sea), las del equipo y por estado.
        j = await todas(agencia=f"  AGENCIA pampa {d.sufijo} ")
        assert {x["id"] for x in j["sugerencias"]} == {ids["ana"]}
        assert j["porEstado"] == {"recibida": 1, "en_evaluacion": 0, "implementada": 0, "no_por_ahora": 0}
        j = await todas(equipo="true")
        assert {x["id"] for x in j["sugerencias"]} & nuestras == {ids["lucia"]}
        assert all(x["empresa"] is None for x in j["sugerencias"])
        assert not {x["id"] for x in (await todas(estado="implementada"))["sugerencias"]} & nuestras
        assert (await gestora.get("/sugerencias/todas", params={"estado": "inventado"})).status_code == 422

        # Pasa la de Ana a «En evaluación» con una respuesta: le llega el aviso.
        r = await gestora.patch(f"/sugerencias/{ids['ana']}",
                                json={"estado": "en_evaluacion", "respuesta": "Lo estamos mirando"})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["estado"] == "en_evaluacion" and j["respuesta"] == "Lo estamos mirando" and j["estadoCambiadoEl"]
        assert j["cambiadaPor"] == "Gestora Sugerencias" and j["quien"] == "Ana Pampa"
        (aviso,) = await _avisos(d, d.a1)
        assert aviso.tipo == aviso.origen_tipo == svc.ORIGEN and aviso.origen_ref == str(ids["ana"])
        assert "«En evaluación»" in aviso.mensaje and "Lo estamos mirando" in aviso.mensaje
        # Ana lo ve en su campanita (una cuenta de agencia) y en su lista, sin saber quién la cambió.
        r = await ana.get("/notificaciones")
        assert r.status_code == 200, r.text
        assert [n["origen_ref"] for n in r.json() if n["origen_tipo"] == svc.ORIGEN] == [str(ids["ana"])]
        assert (await ana.get("/notificaciones/no-leidas/count")).json()["count"] >= 1
        (mia,) = [x for x in (await ana.get("/sugerencias")).json()["sugerencias"] if x["id"] == ids["ana"]]
        assert mia["estado"] == "en_evaluacion" and mia["respuesta"] == "Lo estamos mirando"
        assert "cambiadaPor" not in mia
        # Las otras cuentas de su agencia no reciben el aviso: es de quien la dejó.
        assert await _avisos(d, d.a2) == []

        # Guardar lo mismo no avisa de nuevo.
        r = await gestora.patch(f"/sugerencias/{ids['ana']}",
                                json={"estado": "en_evaluacion", "respuesta": "Lo estamos mirando"})
        assert r.status_code == 200 and len(await _avisos(d, d.a1)) == 1

        # «No por ahora» sin motivo, no; con motivo, sí, y a Bruno le llega con el motivo.
        r = await gestora.patch(f"/sugerencias/{ids['bruno']}", json={"estado": "no_por_ahora"})
        assert r.status_code == 422 and r.json()["detail"] == svc.FALTA_MOTIVO
        r = await gestora.patch(f"/sugerencias/{ids['bruno']}",
                                json={"estado": "no_por_ahora", "respuesta": "No entra este trimestre"})
        assert r.status_code == 200, r.text
        (aviso,) = await _avisos(d, d.b1)
        assert "«No por ahora»" in aviso.mensaje and "No entra este trimestre" in aviso.mensaje

        # A Lucía (del equipo, sin la casilla de las Listas) le llega igual.
        assert (await gestora.patch(f"/sugerencias/{ids['lucia']}", json={"estado": "implementada"})).status_code == 200
        r = await lucia.get("/notificaciones")
        assert [n["origen_ref"] for n in r.json() if n["origen_tipo"] == svc.ORIGEN] == [str(ids["lucia"])]

        # Un estado inventado o una que no existe.
        assert (await gestora.patch(f"/sugerencias/{ids['ana']}", json={"estado": "archivada"})).status_code == 422
        assert (await gestora.patch("/sugerencias/999999999", json={"estado": "recibida"})).status_code == 404

        # La propia: no se avisa a sí misma, ni al dejarla ni al cambiarla (al superadmin sí le llega la nueva).
        r = await gestora.post("/sugerencias", json={"titulo": "Una mía", "detalle": "Algo"})
        assert r.status_code == 201, r.text
        propia = r.json()["id"]
        assert str(propia) not in [a.origen_ref for a in await nuevas(gestora_u)]
        assert str(propia) in [a.origen_ref for a in await nuevas(d.promo)]
        assert (await gestora.patch(f"/sugerencias/{propia}", json={"estado": "implementada"})).status_code == 200
        assert [a for a in await _avisos(d, gestora_u) if a.origen_tipo == svc.ORIGEN] == []

        # El superadmin también las administra; la que se le muestra a la gestora en «Las mías» es la suya.
        assert (await Cliente(d.http, d.promo).get("/sugerencias/todas")).status_code == 200
        assert (await gestora.get("/sugerencias")).json()["puedeGestionar"] is True

    correr(prueba)


@_con_base
def test_hay_un_tope_por_dia(monkeypatch):
    monkeypatch.setattr(svc, "MAX_POR_DIA", 2)

    async def prueba(d):
        ana = Cliente(d.http, d.a1)
        for i in range(2):
            r = await ana.post("/sugerencias", json={"titulo": f"Idea {i}", "detalle": "Algo"})
            assert r.status_code == 201, r.text
        r = await ana.post("/sugerencias", json={"titulo": "Una más", "detalle": "Algo"})
        assert r.status_code == 429 and r.json()["detail"] == svc.DEMASIADAS
        # A otra persona no la frena.
        assert (await Cliente(d.http, d.b1).post("/sugerencias", json={"titulo": "Idea", "detalle": "x"})).status_code == 201

    correr(prueba)
