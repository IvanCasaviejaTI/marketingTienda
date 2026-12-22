"""Ramiro aprende de lo que la gente marca en la Validación de RRSS (tarjeta #20, prometida el 15/12/2026).

Quien hizo la validación puede marcar cada placa «Está bien» o «Está mal» y, si está mal, decir qué estaba
mal (un texto corto y opcional). Puede cambiar la marca: vale la última. Cuando la marca no es lo que dijo
Ramiro, o cuando dice qué estaba mal, queda una señal `validacion_corregida` en agente_senales (la misma
tabla que Precios, Finanzas y Cenefas), que Valentina le pasa a Ramiro en su rutina
(skill aprender-de-la-plataforma). Las validaciones se borran solas a las 24 horas; la señal no, y guarda
lo justo para aprender: sin la imagen ni los recortes.

Lo que encontró la revisión (22/12/2026), cada cosa con su prueba:
- La regla del lote (faltan o sobran adaptaciones) cambia el estado de una placa al cerrar. Lo que «dijo
  Ramiro» es lo que leyó en la placa, sin esa regla; el cierre devuelve cómo quedó cada placa para que la
  pantalla en vivo la muestre; y se marca recién con el lote terminado.
- Si la persona cambia de idea después de que Ramiro revisó la marca, le llega el cambio, aunque vaya y
  vuelva; y `antes_dijo` aparece solo en ese caso.
- Una señal no se cambia en el lugar: si la persona la cambia mientras la rutina la lee, la nueva no queda
  revisada sin que nadie la vea, y la rutina se entera de cuál ya no está.

Las primeras pruebas son puras. Las de la ruta necesitan una base Postgres en la última migración
(TEST_DATABASE_URL); sin ella se saltean. Corren adentro de una transacción que se deshace al final.
"""
import asyncio
import json
import os
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.services import agentes
from app.services.rrss import marcas, ramiro_chat

URL = os.environ.get("TEST_DATABASE_URL")
con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")
API = "/api/v1"
RECORTE = "data:image/jpeg;base64," + "A" * 2000

MAILING = {"productos": [{"descripcion": "Leche CONAPROLE entera. 1 L", "recorte": RECORTE}]}


def _fila(etiqueta, placa, mailing, estado="ok", severidad=None, nota=""):
    return {"campo": etiqueta.lower(), "etiqueta": etiqueta, "grupo": "producto", "placa": placa, "mailing": mailing,
            "estado": estado, "severidad": severidad, "nota": nota, "caja": None,
            "recorte_placa": RECORTE if estado != "ok" else None, "recorte_mailing": RECORTE if estado != "ok" else None}


def _fila_del_lote(texto, severidad="error"):
    """Como la escribe comparador.aplicar_avisos_del_lote al cerrar."""
    return {"campo": "adaptaciones", "etiqueta": "Adaptaciones del producto", "grupo": "lote", "placa": texto,
            "mailing": None, "estado": "distinto" if severidad == "error" else "revisar", "severidad": severidad,
            "nota": "Regla fija: cada producto destacado sale en las adaptaciones que marca app/data/rrss_reglas.json.",
            "caja": None}


def _resultado(*filas, indice=0, duda=False):
    return {"match": {"indice": indice, "puntaje": 97.0, "duda": duda} if indice is not None else None,
            "candidatos": [], "recorte_fuente": RECORTE, "sin_pareja": None, "filas": list(filas),
            "lectura": {"producto": {"descripcion": "Leche CONAPROLE entera 1 L"}, "cta": ""}, "error": None,
            "tiempos_ms": {"total": 900}}


BIEN = _resultado(_fila("Descripción", "Leche CONAPROLE entera. 1 L", "Leche CONAPROLE entera. 1 L"),
                  _fila("Precio", "$ 55", "$ 55"))
MAL = _resultado(_fila("Descripción", "Leche CONAPROLE entera. 1 L", "Leche CONAPROLE entera. 1 L"),
                 _fila("Precio", "$ 59", "$ 55", "diferente", "error", "El precio no coincide"))
FALTAN_2 = "Tiene 1 adaptación y tienen que ser 3: faltan 2"
# Una placa que Ramiro leyó bien, pero de un producto con una sola adaptación: al cerrar quedó «diferencias».
BIEN_CON_EL_LOTE = {**BIEN, "filas": BIEN["filas"] + [_fila_del_lote(FALTAN_2)]}


# ---------------------------------------------------------------------------
# Cuándo enseña algo una marca
# ---------------------------------------------------------------------------

def test_enseña_cuando_no_coincide_con_ramiro_o_dice_que_estaba_mal():
    # Ramiro la dio por buena.
    assert not marcas.ensena("ok", True, "")                      # lo mismo: solo ruido
    assert marcas.ensena("ok", False, "")                         # se le pasó algo
    assert marcas.ensena("ok", False, "La fecha está vencida")
    # Ramiro encontró diferencias (o no le encontró pareja).
    assert marcas.ensena("diferencias", True, "")                 # vio algo que no estaba
    assert not marcas.ensena("diferencias", False, "")            # lo mismo, sin decir nada
    assert marcas.ensena("diferencias", False, "Era el precio tachado, no el de oferta")
    assert marcas.ensena("sin_match", True, "")
    # Con avisos tenía una duda: lo que diga la persona la resuelve.
    assert marcas.ensena("avisos", True, "") and marcas.ensena("avisos", False, "")


def test_una_placa_con_error_no_se_marca():
    assert not marcas.se_puede_marcar("error")
    assert all(marcas.se_puede_marcar(e) for e in ("ok", "avisos", "diferencias", "sin_match"))


def test_lo_que_dijo_ramiro_es_lo_que_leyó_sin_la_regla_del_lote():
    """La fila de las adaptaciones la escribe una regla fija al cerrar el lote (la decidió Ivan): no es algo
    que Ramiro haya leído. Un «Está bien» en esa placa coincide con él y no le enseña nada."""
    assert marcas.lo_que_leyo("diferencias", BIEN_CON_EL_LOTE) == "ok"
    sobran = {**BIEN, "filas": BIEN["filas"] + [_fila_del_lote("Tiene 4 adaptaciones", "aviso")]}
    assert marcas.lo_que_leyo("avisos", sobran) == "ok"
    # Lo que sí leyó cuenta, con o sin el lote.
    con_lote = {**MAL, "filas": MAL["filas"] + [_fila_del_lote(FALTAN_2)]}
    assert marcas.lo_que_leyo("diferencias", con_lote) == "diferencias"
    con_duda = _resultado(_fila("Con qué fila la emparejé", "Leche", "Leche", "revisar", "aviso"))
    con_duda_y_lote = {**con_duda, "filas": con_duda["filas"] + [_fila_del_lote(FALTAN_2)]}
    assert marcas.lo_que_leyo("diferencias", con_duda_y_lote) == "avisos"
    # Sin pareja y error no dependen del lote.
    assert marcas.lo_que_leyo("sin_match", _resultado(indice=None)) == "sin_match"
    assert marcas.lo_que_leyo("error", {}) == "error"

    leyo = marcas.lo_que_leyo("diferencias", BIEN_CON_EL_LOTE)
    assert not marcas.hace_falta_senal(leyo, True, "", None), "«Está bien» coincide con lo que leyó: no enseña"
    d = marcas.detalle(mailing=MAILING, nombre_mailing="m.pdf", nombre_archivo="p.png", formato="1080x1080",
                       estado="diferencias", resultado=BIEN_CON_EL_LOTE, correcta=False, que_estaba_mal="La fecha",
                       sabe=None)
    assert (d["dijo_ramiro"], d["coincide"]) == ("ok", False)
    assert all(f["que"] != "Adaptaciones del producto" for f in d["lo_que_leyo_y_marco"]), \
        "la regla del lote no es algo que él leyó"
    assert d["regla_del_lote"] == [FALTAN_2], "va aparte, para que entienda la pantalla sin aprenderla"
    sin_lote = marcas.detalle(mailing=MAILING, nombre_mailing="m.pdf", nombre_archivo="p.png", formato="",
                              estado="ok", resultado=BIEN, correcta=False, que_estaba_mal="", sabe=None)
    assert "regla_del_lote" not in sin_lote


def test_la_señal_guarda_lo_justo_para_aprender_y_nada_de_la_imagen():
    d = marcas.detalle(mailing={**MAILING, "origen": "planilla"}, nombre_mailing="LISTADO navidad.xlsx",
                       nombre_archivo="leche_1080x1920.png", formato="1080x1920", estado="diferencias",
                       resultado=MAL, correcta=True, que_estaba_mal="",
                       sabe={"correcta": False, "que_estaba_mal": "El precio"})
    assert "data:" not in json.dumps(d), "ni la placa ni los recortes: se borran a las 24 horas a propósito"
    assert d["producto"] == "Leche CONAPROLE entera. 1 L" and d["con"] == "planilla"
    assert (d["dijo_ramiro"], d["dijo_la_persona"], d["coincide"]) == ("diferencias", "bien", False)
    assert (d["antes_dijo"], d["antes_que_estaba_mal"]) == ("mal", "El precio")
    # Primero lo que marcó Ramiro, después lo que leyó y le coincidió.
    assert d["lo_que_leyo_y_marco"][0] == {"que": "Precio", "como_salio": "diferente", "dice_la_placa": "$ 59",
                                           "dice_la_fuente": "$ 55", "nota": "El precio no coincide"}
    assert d["lo_que_leyo_y_marco"][1]["como_salio"] == "ok"
    sin_cambio = marcas.detalle(mailing=MAILING, nombre_mailing="m.pdf", nombre_archivo="p.png", formato="",
                                estado="ok", resultado=BIEN, correcta=False, que_estaba_mal="La fecha", sabe=None)
    assert "antes_dijo" not in sin_cambio and "antes_que_estaba_mal" not in sin_cambio
    assert sin_cambio["con"] == "mailing"
    # Muchas filas o textos larguísimos no la inflan.
    largo = _resultado(*[_fila(f"Campo {k}", "x" * 900, "y" * 900) for k in range(30)])
    d = marcas.detalle(mailing=MAILING, nombre_mailing="m.pdf", nombre_archivo="p.png", formato="", estado="ok",
                       resultado=largo, correcta=False, que_estaba_mal="", sabe=None)
    assert len(d["lo_que_leyo_y_marco"]) == marcas.MAX_FILAS
    assert len(d["lo_que_leyo_y_marco"][0]["dice_la_placa"]) == marcas.MAX_TEXTO_FILA


def test_lo_que_sabe_ramiro_y_cuándo_le_llega_un_cambio():
    mal = marcas.nueva(False, "La fecha", 7, 31)
    # Nunca revisó nada de esta placa.
    assert marcas.lo_que_sabe_ramiro(None, None) is None
    assert marcas.lo_que_sabe_ramiro(mal, False) is None, "la señal está pendiente: todavía no la vio"
    assert marcas.lo_que_sabe_ramiro(marcas.nueva(True, "", 7, None), None) is None
    # Revisó la señal de la marca anterior: sabe lo que decía.
    assert marcas.lo_que_sabe_ramiro(mal, True) == {"correcta": False, "que_estaba_mal": "La fecha"}
    # Si la de la marca anterior está pendiente (o no dejó), sabe lo que ya sabía antes.
    sabe = {"correcta": False, "que_estaba_mal": "La fecha"}
    bien = marcas.nueva(True, "", 7, 32, sabe)
    assert marcas.lo_que_sabe_ramiro(bien, False) == sabe
    assert marcas.lo_que_sabe_ramiro(marcas.nueva(True, "", 7, None, sabe), None) == sabe

    # Sin nada revisado, le llega solo si enseña (ni siquiera si cambió una marca que no dejó nada).
    assert not marcas.hace_falta_senal("ok", True, "", None)
    assert marcas.hace_falta_senal("ok", False, "La fecha", None)
    # Con algo revisado, le llega si ahora dice otra cosa, aunque coincida con él…
    assert marcas.hace_falta_senal("ok", True, "", sabe)
    assert marcas.hace_falta_senal("ok", False, "El precio", sabe)
    # …y no si vuelve a lo que ya revisó.
    assert not marcas.hace_falta_senal("ok", False, "La fecha", sabe)


def test_la_marca_de_la_pantalla_no_dice_quien_ni_la_señal():
    m = marcas.nueva(False, "La fecha", user_id=7, senal_id=31, sabe={"correcta": True, "que_estaba_mal": ""})
    assert m["user_id"] == 7 and m["senal_id"] == 31 and m["ramiro_sabe"] == {"correcta": True, "que_estaba_mal": ""}
    assert set(marcas.publica(m)) == {"correcta", "que_estaba_mal", "cuando"}
    assert marcas.publica(None) is None
    # «Está bien» no lleva qué estaba mal.
    assert marcas.nueva(True, "algo", 7, None)["que_estaba_mal"] == ""
    assert marcas.limpiar("  la   fecha \n vencida ") == "la fecha vencida"
    assert len(marcas.limpiar("x" * 900)) == marcas.MAX_QUE_ESTABA_MAL


def test_ramiro_ve_en_su_chat_lo_que_marcó_la_persona():
    placa = SimpleNamespace(nombre_archivo="leche.png", estado="diferencias",
                            resultado={**MAL, "marca": marcas.nueva(False, "El precio tachado", 7, 3)})
    r = ramiro_chat.placa_resumida(placa)
    assert (r["la_persona_dijo"], r["que_estaba_mal"]) == ("está mal", "El precio tachado")
    assert "user_id" not in json.dumps(r) and "senal_id" not in json.dumps(r)
    assert "la_persona_dijo" not in ramiro_chat.placa_resumida(SimpleNamespace(nombre_archivo="x", estado="ok",
                                                                               resultado=BIEN))
    assert "«Está bien» o «Está mal»" in ramiro_chat.COMO_VALIDA


# ---------------------------------------------------------------------------
# La señal que se puede cambiar (agentes.senal_que_cambia y senal_revisada)
# ---------------------------------------------------------------------------

class _Base:
    """Una sesión de mentira con las señales en un dict."""

    def __init__(self):
        self.filas = {}
        self.borradas = []
        self.proximo = 0

    async def get(self, _modelo, sid, **_):
        return self.filas.get(sid)

    def add(self, fila):
        self.proximo += 1
        fila.id = self.proximo
        fila.revisada = False
        self.filas[fila.id] = fila

    async def flush(self):
        pass

    async def delete(self, fila):
        self.borradas.append(fila.id)
        self.filas.pop(fila.id)


def _cambiar(db, pendiente, detalle, tipo="validacion_corregida", ambito="rrss"):
    return asyncio.run(agentes.senal_que_cambia(db, pendiente, ambito, tipo, detalle, 7))


def test_una_señal_no_se_cambia_en_el_lugar():
    db = _Base()
    assert _cambiar(db, None, None) is None and db.filas == {}
    sid = _cambiar(db, None, {"dijo_la_persona": "mal", "que_estaba_mal": "  la   fecha "})
    s = db.filas[sid]
    assert (s.agente, s.ambito, s.tipo, s.user_id) == ("ramiro", "rrss", "validacion_corregida", 7)
    assert s.detalle["que_estaba_mal"] == "la fecha"
    # Cambió lo que escribió: la pendiente se borra y se anota otra, con otro id. Si la rutina la había
    # bajado, al marcarla revisada ya no está, y la nueva le llega la próxima vuelta.
    otra = _cambiar(db, sid, {"dijo_la_persona": "mal", "que_estaba_mal": "el precio"})
    assert otra != sid and set(db.filas) == {otra} and db.borradas == [sid]
    assert db.filas[otra].detalle["que_estaba_mal"] == "el precio"
    # Ya no hace falta: se va y no queda ninguna.
    assert _cambiar(db, otra, None) is None
    assert db.filas == {} and db.borradas == [sid, otra]


def test_una_señal_revisada_no_se_toca():
    db = _Base()
    sid = _cambiar(db, None, {"dijo_la_persona": "bien"})
    db.filas[sid].revisada = True
    assert asyncio.run(agentes.senal_revisada(db, sid)) is True
    otra = _cambiar(db, sid, {"dijo_la_persona": "mal", "antes_dijo": "bien"})
    assert otra != sid and set(db.filas) == {sid, otra}
    assert db.filas[sid].detalle == {"dijo_la_persona": "bien"}, "la revisada no se toca"
    assert asyncio.run(agentes.senal_revisada(db, otra)) is False
    assert asyncio.run(agentes.senal_revisada(db, None)) is None
    assert asyncio.run(agentes.senal_revisada(db, 999)) is None


def test_un_tipo_o_un_ambito_que_no_es_no_se_anota():
    db = _Base()
    assert _cambiar(db, None, {}, tipo="inventado") is None
    assert _cambiar(db, None, {}, ambito="clientes_vip") is None
    assert db.filas == {}


# ---------------------------------------------------------------------------
# La ruta, con la base
# ---------------------------------------------------------------------------

async def _correr(prueba):
    import httpx
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
    from sqlalchemy.pool import NullPool

    from app.core.database import get_db
    from app.core.rate_limit import limiter
    from app.main import app

    engine = create_async_engine(URL, poolclass=NullPool, connect_args={"statement_cache_size": 0})
    conn = await engine.connect()
    trans = await conn.begin()
    Sesion = async_sessionmaker(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")

    async def get_db_de_prueba():
        async with Sesion() as s:
            try:
                yield s
                await s.commit()
            except Exception:
                await s.rollback()
                raise

    app.dependency_overrides[get_db] = get_db_de_prueba
    limite_antes = limiter.enabled
    limiter.enabled = False
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://prueba") as http:
            await prueba(http, Sesion)
    finally:
        limiter.enabled = limite_antes
        app.dependency_overrides.pop(get_db, None)
        await trans.rollback()
        await conn.close()
        await engine.dispose()


async def _personas(s, *nombres_y_permisos):
    from app.core.security import hash_password
    from app.models.user import User

    sufijo = uuid.uuid4().hex[:8]
    ahora = datetime.now(timezone.utc)
    clave = hash_password("Clave-de-prueba-1")
    salida = []
    for nombre, permisos in nombres_y_permisos:
        u = User(email=f"{nombre}.{sufijo}@prueba-rrss.test", full_name=nombre.capitalize(),
                 hashed_password=clave, permissions=list(permisos), mundos=["tienda_inglesa"],
                 is_active=True, is_superuser=False, es_externo=False,
                 must_change_password=False, password_changed_at=ahora)
        s.add(u)
        salida.append(u)
    await s.flush()
    return salida


def _cab(u):
    from app.core.security import create_access_token
    return {"Authorization": f"Bearer {create_access_token(u.id)}"}


async def _senales_de(Sesion, user_id):
    from sqlalchemy import select

    from app.models.agente_senal import AgenteSenal

    async with Sesion() as s:
        filas = (await s.execute(select(AgenteSenal).where(AgenteSenal.user_id == user_id)
                                 .order_by(AgenteSenal.id))).scalars().all()
        return [(x.id, x.detalle, x.revisada) for x in filas]


@con_base
def test_marcar_las_placas_deja_la_señal_para_ramiro_y_sobrevive_al_borrado():
    from sqlalchemy import delete, select

    from app.models.agente_senal import AgenteSenal
    from app.models.rrss_validacion import RrssValidacion, RrssValidacionImagen

    async def prueba(http, Sesion):
        sufijo = uuid.uuid4().hex[:8]
        async with Sesion() as s:
            ana, beto, mira, rutina = await _personas(
                s, ("ana", ("rrss.view", "rrss.validate")), ("beto", ("rrss.view", "rrss.validate")),
                ("mira", ("rrss.view",)), ("rutina", ("escuadron.contar",)))
            v = RrssValidacion(nombre_mailing=f"mailing-{sufijo}.pdf", estado="completada", config={},
                               mailing=MAILING, creado_por_id=ana.id)
            otra = RrssValidacion(nombre_mailing=f"otra-{sufijo}.pdf", estado="completada", config={},
                                  mailing=MAILING, creado_por_id=ana.id)
            s.add_all([v, otra])
            await s.flush()
            placas = {
                "bien": RrssValidacionImagen(validacion_id=v.id, orden=0, nombre_archivo="leche_1080.png",
                                             formato="1080x1080", estado="ok", resultado=BIEN, vista=b"jpg"),
                "mal": RrssValidacionImagen(validacion_id=v.id, orden=1, nombre_archivo="leche_story.png",
                                            formato="1080x1920", estado="diferencias", resultado=MAL, vista=b"jpg"),
                "rota": RrssValidacionImagen(validacion_id=v.id, orden=2, nombre_archivo="rota.png", estado="error",
                                             resultado={"filas": [], "error": "No se pudo leer"}),
            }
            s.add_all(placas.values())
            await s.commit()
        ids = {k: p.id for k, p in placas.items()}

        def marcar(u, placa, correcta, texto="", validacion=None):
            return http.put(f"{API}/rrss/validaciones/{validacion or v.id}/imagenes/{ids[placa]}/marca",
                            json={"correcta": correcta, "que_estaba_mal": texto}, headers=_cab(u))

        async def senales():
            async with Sesion() as s:
                filas = (await s.execute(select(AgenteSenal).where(AgenteSenal.user_id == ana.id)
                                         .order_by(AgenteSenal.id))).scalars().all()
                return [(x.id, x.agente, x.ambito, x.tipo, x.detalle, x.revisada) for x in filas]

        async def detalle(u):
            r = await http.get(f"{API}/rrss/validaciones/{v.id}", headers=_cab(u))
            assert r.status_code == 200, r.text
            return r.json()

        # Quién marca: la que la hizo. Los demás la miran.
        d = await detalle(ana)
        assert d["puede_marcar"] is True and all(i["marca"] is None for i in d["imagenes"])
        assert (await detalle(beto))["puede_marcar"] is False
        assert (await detalle(mira))["puede_marcar"] is False
        assert (await marcar(beto, "bien", False)).status_code == 403
        assert (await marcar(mira, "bien", False)).status_code == 403
        assert (await marcar(ana, "rota", True)).status_code == 400
        assert (await marcar(ana, "bien", True, validacion=otra.id)).status_code == 404

        # Está bien una que Ramiro dio por buena: queda la marca, pero no enseña nada.
        r = await marcar(ana, "bien", True)
        assert r.status_code == 200, r.text
        assert r.json()["marca"]["correcta"] is True and set(r.json()["marca"]) == {"correcta", "que_estaba_mal",
                                                                                   "cuando"}
        assert await senales() == []

        # Ahora dice que está mal y qué: a Ramiro se le pasó algo.
        r = await marcar(ana, "bien", False, "  La fecha   está vencida ")
        assert (r.json()["marca"]["correcta"], r.json()["marca"]["que_estaba_mal"]) == (False, "La fecha está vencida")
        [(sid, agente, ambito, tipo, det, revisada)] = await senales()
        assert (agente, ambito, tipo, revisada) == ("ramiro", "rrss", "validacion_corregida", False)
        assert (det["dijo_ramiro"], det["dijo_la_persona"], det["que_estaba_mal"]) == ("ok", "mal",
                                                                                      "La fecha está vencida")
        assert "antes_dijo" not in det, "la marca anterior no la había visto Ramiro: no es un cambio para él"
        assert det["producto"] == "Leche CONAPROLE entera. 1 L" and det["placa"] == "leche_1080.png"
        assert "data:" not in json.dumps(det)
        # La misma marca otra vez no suma nada.
        await marcar(ana, "bien", False, "La fecha está vencida")
        assert [x[0] for x in await senales()] == [sid]
        # Se arrepintió: vale la última, y como coincide con Ramiro la señal se va.
        await marcar(ana, "bien", True)
        assert await senales() == []

        # Está bien una en la que Ramiro vio diferencias: le enseña.
        await marcar(ana, "mal", True)
        [(sid, *_resto, det, _)] = await senales()
        assert (det["dijo_ramiro"], det["dijo_la_persona"], det["coincide"]) == ("diferencias", "bien", False)
        assert det["lo_que_leyo_y_marco"][0]["dice_la_placa"] == "$ 59"

        # La rutina la ve y la da por revisada (skill aprender-de-la-plataforma).
        r = await http.get(f"{API}/agentes/ramiro/senales", params={"ambito": "rrss"}, headers=_cab(rutina))
        assert r.status_code == 200 and sid in [x["id"] for x in r.json()]
        r = await http.post(f"{API}/agentes/ramiro/senales/revisadas", json={"ids": [sid]}, headers=_cab(rutina))
        assert r.json() == {"revisadas": 1, "ya_no_estan": []}
        # Si después cambia de idea, la revisada queda y se le avisa con otra.
        await marcar(ana, "mal", False)
        [(primera, *_r1, revisada), (nueva, *_r2, det, pendiente)] = await senales()
        assert (primera, revisada, pendiente) == (sid, True, False)
        assert (det["dijo_la_persona"], det["antes_dijo"], det["coincide"]) == ("mal", "bien", True)

        d = await detalle(ana)
        marcadas = {i["id"]: i["marca"] for i in d["imagenes"]}
        assert marcadas[ids["bien"]]["correcta"] is True
        assert (marcadas[ids["mal"]]["correcta"], marcadas[ids["mal"]]["que_estaba_mal"]) == (False, "")
        assert marcadas[ids["rota"]] is None
        texto = json.dumps(d)
        assert "senal_id" not in texto and "user_id" not in texto and "ramiro_sabe" not in texto

        # A las 24 horas la validación se borra entera (retencion.py: un DELETE de la validación). Las señales no.
        async with Sesion() as s:
            await s.execute(delete(RrssValidacion).where(RrssValidacion.id == v.id))
            await s.commit()
        assert [x[0] for x in await senales()] == [sid, nueva]
        r = await http.get(f"{API}/agentes/ramiro/senales", params={"ambito": "rrss"}, headers=_cab(rutina))
        assert nueva in [x["id"] for x in r.json()]

    asyncio.run(_correr(prueba))


@con_base
def test_la_regla_del_lote_no_es_lo_que_leyó_ramiro_y_se_marca_con_el_lote_terminado():
    """Lo que encontró la revisión: al cerrar, una placa que Ramiro leyó bien pasa a «diferencias» porque a su
    producto le faltan adaptaciones. La pantalla en vivo la seguía viendo «Bien», y un «Está bien» le dejaba
    a Ramiro «fuiste demasiado estricto» con la fila de las adaptaciones como si la hubiera leído él."""
    from sqlalchemy import update

    from app.models.rrss_validacion import RrssValidacion, RrssValidacionImagen

    async def prueba(http, Sesion):
        async with Sesion() as s:
            [ana] = await _personas(s, ("ana", ("rrss.view", "rrss.validate")))
            v = RrssValidacion(nombre_mailing="mailing.pdf", estado="en_proceso", config={}, mailing=MAILING,
                               creado_por_id=ana.id)
            s.add(v)
            await s.flush()
            # Dos adaptaciones leídas bien y una tercera que falló: al producto le falta una.
            p0 = RrssValidacionImagen(validacion_id=v.id, orden=0, nombre_archivo="leche_1x1.png",
                                      formato="1080x1080", estado="ok", resultado=BIEN, vista=b"jpg")
            p1 = RrssValidacionImagen(validacion_id=v.id, orden=1, nombre_archivo="leche_4x5.png",
                                      formato="1080x1350", estado="ok", resultado=BIEN, vista=b"jpg")
            p2 = RrssValidacionImagen(validacion_id=v.id, orden=2, nombre_archivo="leche_9x16.png",
                                      formato="1080x1920", estado="error",
                                      resultado={"filas": [], "error": "No se pudo leer"})
            s.add_all([p0, p1, p2])
            await s.commit()

        def marcar(placa, correcta, texto=""):
            return http.put(f"{API}/rrss/validaciones/{v.id}/imagenes/{placa.id}/marca",
                            json={"correcta": correcta, "que_estaba_mal": texto}, headers=_cab(ana))

        async def placas():
            r = await http.get(f"{API}/rrss/validaciones/{v.id}", headers=_cab(ana))
            return {i["id"]: i for i in r.json()["imagenes"]}

        # Con el lote sin terminar no se marca: al cerrar, el estado puede cambiar.
        r = await marcar(p0, True)
        assert r.status_code == 400 and "no terminó" in r.json()["detail"]

        # El cierre dice cómo quedó cada placa: la pantalla en vivo la actualiza sin volver a pedir todo.
        r = await http.post(f"{API}/rrss/validaciones/{v.id}/cerrar", headers=_cab(ana))
        assert r.status_code == 200, r.text
        cerradas = {p["id"]: p for p in r.json()["placas"]}
        assert set(cerradas) == {p0.id, p1.id}, "la que dio error no cambia al cerrar"
        assert cerradas[p0.id]["estado"] == "diferencias"
        [fila] = cerradas[p0.id]["filas_del_lote"]
        assert (fila["grupo"], fila["severidad"]) == ("lote", "error") and "falta 1" in fila["placa"]
        assert "data:" not in json.dumps(r.json()["placas"]), "sin recortes: pesan y acá no cambian"
        assert (await placas())[p0.id]["estado"] == "diferencias"

        # «Está bien»: coincide con lo que leyó Ramiro. No le deja nada.
        assert (await marcar(p0, True)).status_code == 200
        assert await _senales_de(Sesion, ana.id) == []
        # «Está mal» y qué: le llega lo que leyó, y la regla del lote aparte.
        assert (await marcar(p1, False, "La fecha")).status_code == 200
        [(sid, det, _)] = await _senales_de(Sesion, ana.id)
        assert (det["dijo_ramiro"], det["coincide"]) == ("ok", False)
        assert all(f["que"] != "Adaptaciones del producto" for f in det["lo_que_leyo_y_marco"])
        assert len(det["regla_del_lote"]) == 1 and "falta 1" in det["regla_del_lote"][0]

        # «Reintentar las que fallaron»: la tercera sale bien y, al volver a cerrar, a las otras dos ya no les
        # falta nada (antes les quedaba el aviso del cierre anterior). Las marcas siguen ahí.
        async with Sesion() as s:
            await s.execute(update(RrssValidacionImagen).where(RrssValidacionImagen.id == p2.id)
                            .values(estado="ok", resultado=BIEN))
            await s.commit()
        r = await http.post(f"{API}/rrss/validaciones/{v.id}/cerrar", headers=_cab(ana))
        assert r.status_code == 200, r.text
        assert {p["id"]: (p["estado"], p["filas_del_lote"]) for p in r.json()["placas"]} == {
            p0.id: ("ok", []), p1.id: ("ok", []), p2.id: ("ok", [])}
        ahora = await placas()
        assert [ahora[p.id]["estado"] for p in (p0, p1, p2)] == ["ok", "ok", "ok"]
        assert all(f["grupo"] != "lote" for p in ahora.values() for f in p["filas"])
        assert (ahora[p0.id]["marca"]["correcta"], ahora[p1.id]["marca"]["que_estaba_mal"]) == (True, "La fecha")
        assert [x[0] for x in await _senales_de(Sesion, ana.id)] == [sid], "cerrar no cambia lo que se le dijo"

    asyncio.run(_correr(prueba))


@con_base
def test_si_cambia_de_idea_despues_de_que_ramiro_la_revisó_le_llega():
    """Lo que encontró la revisión: «mal» (Ramiro la revisa) → «bien» → «mal» → «bien» terminaba con una sola
    señal, la revisada que decía «mal», y nada pendiente que dijera «bien». Y `antes_dijo` aparecía aunque
    Ramiro no hubiera visto la marca anterior."""
    from app.models.rrss_validacion import RrssValidacion, RrssValidacionImagen

    async def prueba(http, Sesion):
        async with Sesion() as s:
            ana, rutina = await _personas(s, ("ana", ("rrss.view", "rrss.validate")),
                                          ("rutina", ("escuadron.contar",)))
            v = RrssValidacion(nombre_mailing="mailing.pdf", estado="completada", config={}, mailing=MAILING,
                               creado_por_id=ana.id)
            s.add(v)
            await s.flush()
            idas = RrssValidacionImagen(validacion_id=v.id, orden=0, nombre_archivo="idas.png", formato="1080x1080",
                                        estado="ok", resultado=BIEN, vista=b"jpg")
            una = RrssValidacionImagen(validacion_id=v.id, orden=1, nombre_archivo="una.png", formato="1080x1350",
                                       estado="ok", resultado=BIEN, vista=b"jpg")
            s.add_all([idas, una])
            await s.commit()

        def marcar(placa, correcta, texto=""):
            return http.put(f"{API}/rrss/validaciones/{v.id}/imagenes/{placa.id}/marca",
                            json={"correcta": correcta, "que_estaba_mal": texto}, headers=_cab(ana))

        async def resumen():
            return [(sid, det["placa"], det["dijo_la_persona"], det.get("antes_dijo"), revisada)
                    for sid, det, revisada in await _senales_de(Sesion, ana.id)]

        await marcar(idas, False)
        [(a, *_)] = await resumen()
        r = await http.post(f"{API}/agentes/ramiro/senales/revisadas", json={"ids": [a]}, headers=_cab(rutina))
        assert r.json()["revisadas"] == 1
        await marcar(idas, True)
        [_, (b, _p, dijo, antes, revisada)] = await resumen()
        assert (dijo, antes, revisada) == ("bien", "mal", False)
        # Vuelve a lo que Ramiro ya revisó: no hay nada nuevo para él.
        await marcar(idas, False)
        assert await resumen() == [(a, "idas.png", "mal", None, True)]
        # Y otra vez «bien»: le tiene que llegar, para que retire lo que sacó de la primera.
        await marcar(idas, True)
        [primera, (c, _p, dijo, antes, revisada)] = await resumen()
        assert primera == (a, "idas.png", "mal", None, True)
        assert (dijo, antes, revisada) == ("bien", "mal", False) and c not in (a, b)

        # «Está bien» (no deja nada) y enseguida «Está mal»: Ramiro no había visto nada, así que no es un cambio.
        await marcar(una, True)
        await marcar(una, False, "La fecha")
        [ultima] = [x for x in await _senales_de(Sesion, ana.id) if x[1]["placa"] == "una.png"]
        assert (ultima[1]["dijo_la_persona"], ultima[1]["que_estaba_mal"]) == ("mal", "La fecha")
        assert "antes_dijo" not in ultima[1]

    asyncio.run(_correr(prueba))


@con_base
def test_si_la_cambia_mientras_la_rutina_la_lee_no_queda_revisada_sin_verla():
    """Lo que encontró la revisión: la señal pendiente se reemplazaba en el lugar, con el mismo id. Si la
    persona cambiaba la marca entre que la rutina las bajó y las marcó revisadas, lo nuevo quedaba revisado sin
    que Ramiro lo viera."""
    from app.models.rrss_validacion import RrssValidacion, RrssValidacionImagen

    async def prueba(http, Sesion):
        async with Sesion() as s:
            ana, rutina = await _personas(s, ("ana", ("rrss.view", "rrss.validate")),
                                          ("rutina", ("escuadron.contar",)))
            v = RrssValidacion(nombre_mailing="mailing.pdf", estado="completada", config={}, mailing=MAILING,
                               creado_por_id=ana.id)
            s.add(v)
            await s.flush()
            p = RrssValidacionImagen(validacion_id=v.id, orden=0, nombre_archivo="p.png", formato="1080x1080",
                                     estado="ok", resultado=BIEN, vista=b"jpg")
            s.add(p)
            await s.commit()

        def marcar(texto):
            return http.put(f"{API}/rrss/validaciones/{v.id}/imagenes/{p.id}/marca",
                            json={"correcta": False, "que_estaba_mal": texto}, headers=_cab(ana))

        await marcar("La fecha")
        r = await http.get(f"{API}/agentes/ramiro/senales", params={"ambito": "rrss"}, headers=_cab(rutina))
        vio = {x["id"]: x["detalle"]["que_estaba_mal"] for x in r.json() if x["persona"] == ana.id}
        [x] = vio
        assert vio[x] == "La fecha"
        # Mientras Ramiro la lee, la persona la cambia.
        await marcar("El precio tachado")
        r = await http.post(f"{API}/agentes/ramiro/senales/revisadas", json={"ids": [x]}, headers=_cab(rutina))
        assert r.json() == {"revisadas": 0, "ya_no_estan": [x]}, "la rutina se entera de que cambió"
        [(y, det, revisada)] = await _senales_de(Sesion, ana.id)
        assert (y != x, det["que_estaba_mal"], revisada) == (True, "El precio tachado", False), \
            "lo último que dijo la persona le llega en la próxima vuelta"

    asyncio.run(_correr(prueba))
