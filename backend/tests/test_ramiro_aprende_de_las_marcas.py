"""Ramiro aprende de lo que la gente marca en la Validación de RRSS (tarjeta #20, prometida el 15/12/2026).

Quien hizo la validación puede marcar cada placa «Está bien» o «Está mal» y, si está mal, decir qué estaba
mal (un texto corto y opcional). Puede cambiar la marca: vale la última. Cuando la marca no es lo que dijo
Ramiro, o cuando dice qué estaba mal, queda una señal `validacion_corregida` en agente_senales (la misma
tabla que Precios, Finanzas y Cenefas), que Valentina le pasa a Ramiro en su rutina
(skill aprender-de-la-plataforma). Las validaciones se borran solas a las 24 horas; la señal no, y guarda
lo justo para aprender: sin la imagen ni los recortes.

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


def _resultado(*filas, indice=0, duda=False):
    return {"match": {"indice": indice, "puntaje": 97.0, "duda": duda} if indice is not None else None,
            "candidatos": [], "recorte_fuente": RECORTE, "sin_pareja": None, "filas": list(filas),
            "lectura": {"producto": {"descripcion": "Leche CONAPROLE entera 1 L"}}, "error": None,
            "tiempos_ms": {"total": 900}}


BIEN = _resultado(_fila("Descripción", "Leche CONAPROLE entera. 1 L", "Leche CONAPROLE entera. 1 L"),
                  _fila("Precio", "$ 55", "$ 55"))
MAL = _resultado(_fila("Descripción", "Leche CONAPROLE entera. 1 L", "Leche CONAPROLE entera. 1 L"),
                 _fila("Precio", "$ 59", "$ 55", "diferente", "error", "El precio no coincide"))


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


def test_la_señal_guarda_lo_justo_para_aprender_y_nada_de_la_imagen():
    d = marcas.detalle(mailing={**MAILING, "origen": "planilla"}, nombre_mailing="LISTADO navidad.xlsx",
                       nombre_archivo="leche_1080x1920.png", formato="1080x1920", estado="diferencias",
                       resultado=MAL, correcta=True, que_estaba_mal="", antes={"correcta": False})
    assert "data:" not in json.dumps(d), "ni la placa ni los recortes: se borran a las 24 horas a propósito"
    assert d["producto"] == "Leche CONAPROLE entera. 1 L" and d["con"] == "planilla"
    assert (d["dijo_ramiro"], d["dijo_la_persona"], d["coincide"], d["antes_dijo"]) == ("diferencias", "bien", False,
                                                                                        "mal")
    # Primero lo que marcó Ramiro, después lo que leyó y le coincidió.
    assert d["lo_que_leyo_y_marco"][0] == {"que": "Precio", "como_salio": "diferente", "dice_la_placa": "$ 59",
                                           "dice_la_fuente": "$ 55", "nota": "El precio no coincide"}
    assert d["lo_que_leyo_y_marco"][1]["como_salio"] == "ok"
    sin_cambio = marcas.detalle(mailing=MAILING, nombre_mailing="m.pdf", nombre_archivo="p.png", formato="",
                                estado="ok", resultado=BIEN, correcta=False, que_estaba_mal="La fecha", antes=None)
    assert "antes_dijo" not in sin_cambio and sin_cambio["con"] == "mailing"
    # Muchas filas o textos larguísimos no la inflan.
    largo = _resultado(*[_fila(f"Campo {k}", "x" * 900, "y" * 900) for k in range(30)])
    d = marcas.detalle(mailing=MAILING, nombre_mailing="m.pdf", nombre_archivo="p.png", formato="", estado="ok",
                       resultado=largo, correcta=False, que_estaba_mal="", antes=None)
    assert len(d["lo_que_leyo_y_marco"]) == marcas.MAX_FILAS
    assert len(d["lo_que_leyo_y_marco"][0]["dice_la_placa"]) == marcas.MAX_TEXTO_FILA


def test_la_marca_de_la_pantalla_no_dice_quien_ni_la_señal():
    m = marcas.nueva(False, "La fecha", user_id=7, senal_id=31)
    assert m["user_id"] == 7 and m["senal_id"] == 31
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
# La señal que se puede cambiar (agentes.senal_que_cambia)
# ---------------------------------------------------------------------------

class _Base:
    """Una sesión de mentira con las señales en un dict."""

    def __init__(self):
        self.filas = {}
        self.borradas = []

    async def get(self, _modelo, sid):
        return self.filas.get(sid)

    def add(self, fila):
        fila.id = max(self.filas, default=0) + 1
        fila.revisada = False
        self.filas[fila.id] = fila

    async def flush(self):
        pass

    async def delete(self, fila):
        self.borradas.append(fila.id)
        self.filas.pop(fila.id)


def _cambiar(db, anterior, detalle, ensena, tipo="validacion_corregida", ambito="rrss"):
    return asyncio.run(agentes.senal_que_cambia(db, anterior, ambito, tipo, detalle, 7, ensena))


def test_vale_la_última_marca_mientras_ramiro_no_la_revisó():
    db = _Base()
    assert _cambiar(db, None, {"dijo_la_persona": "bien"}, ensena=False) is None and db.filas == {}
    sid = _cambiar(db, None, {"dijo_la_persona": "mal", "que_estaba_mal": "  la   fecha "}, ensena=True)
    s = db.filas[sid]
    assert (s.agente, s.ambito, s.tipo, s.user_id) == ("ramiro", "rrss", "validacion_corregida", 7)
    assert s.detalle["que_estaba_mal"] == "la fecha"
    # Cambió lo que escribió: se reemplaza, no se suma.
    assert _cambiar(db, sid, {"dijo_la_persona": "mal", "que_estaba_mal": "el precio"}, ensena=True) == sid
    assert len(db.filas) == 1 and db.filas[sid].detalle["que_estaba_mal"] == "el precio"
    # Se arrepintió y ahora coincide con Ramiro: la señal se va.
    assert _cambiar(db, sid, {"dijo_la_persona": "bien"}, ensena=False) is None
    assert db.filas == {} and db.borradas == [sid]


def test_si_ramiro_ya_la_revisó_queda_y_se_anota_el_cambio():
    db = _Base()
    sid = _cambiar(db, None, {"dijo_la_persona": "bien"}, ensena=True)
    db.filas[sid].revisada = True
    # Ahora coincide con Ramiro, pero lo que aprendió de la anterior puede no valer más: se le avisa.
    otra = _cambiar(db, sid, {"dijo_la_persona": "mal", "antes_dijo": "bien"}, ensena=False)
    assert otra != sid and set(db.filas) == {sid, otra}
    assert db.filas[sid].detalle == {"dijo_la_persona": "bien"}, "la revisada no se toca"
    assert db.filas[otra].detalle["antes_dijo"] == "bien"


def test_un_tipo_o_un_ambito_que_no_es_no_se_anota():
    db = _Base()
    assert _cambiar(db, None, {}, ensena=True, tipo="inventado") is None
    assert _cambiar(db, None, {}, ensena=True, ambito="clientes_vip") is None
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


@con_base
def test_marcar_las_placas_deja_la_señal_para_ramiro_y_sobrevive_al_borrado():
    from sqlalchemy import delete, select

    from app.core.security import create_access_token, hash_password
    from app.models.agente_senal import AgenteSenal
    from app.models.rrss_validacion import RrssValidacion, RrssValidacionImagen
    from app.models.user import User

    async def prueba(http, Sesion):
        sufijo = uuid.uuid4().hex[:8]
        ahora = datetime.now(timezone.utc)
        clave = hash_password("Clave-de-prueba-1")
        async with Sesion() as s:
            def persona(nombre, permisos):
                u = User(email=f"{nombre}.{sufijo}@prueba-rrss.test", full_name=nombre.capitalize(),
                         hashed_password=clave, permissions=list(permisos), mundos=["tienda_inglesa"],
                         is_active=True, is_superuser=False, es_externo=False,
                         must_change_password=False, password_changed_at=ahora)
                s.add(u)
                return u

            ana = persona("ana", ("rrss.view", "rrss.validate"))
            beto = persona("beto", ("rrss.view", "rrss.validate"))
            mira = persona("mira", ("rrss.view",))
            rutina = persona("rutina", ("escuadron.contar",))
            await s.flush()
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

        def cab(u):
            return {"Authorization": f"Bearer {create_access_token(u.id)}"}

        def marcar(u, placa, correcta, texto="", validacion=None):
            return http.put(f"{API}/rrss/validaciones/{validacion or v.id}/imagenes/{ids[placa]}/marca",
                            json={"correcta": correcta, "que_estaba_mal": texto}, headers=cab(u))

        async def senales():
            async with Sesion() as s:
                filas = (await s.execute(select(AgenteSenal).where(AgenteSenal.user_id == ana.id)
                                         .order_by(AgenteSenal.id))).scalars().all()
                return [(x.id, x.agente, x.ambito, x.tipo, x.detalle, x.revisada) for x in filas]

        async def detalle(u):
            r = await http.get(f"{API}/rrss/validaciones/{v.id}", headers=cab(u))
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
        r = await http.get(f"{API}/agentes/ramiro/senales", params={"ambito": "rrss"}, headers=cab(rutina))
        assert r.status_code == 200 and sid in [x["id"] for x in r.json()]
        r = await http.post(f"{API}/agentes/ramiro/senales/revisadas", json={"ids": [sid]}, headers=cab(rutina))
        assert r.json() == {"revisadas": 1}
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
        assert "senal_id" not in json.dumps(d) and "user_id" not in json.dumps(d)

        # A las 24 horas la validación se borra entera (retencion.py: un DELETE de la validación). Las señales no.
        async with Sesion() as s:
            await s.execute(delete(RrssValidacion).where(RrssValidacion.id == v.id))
            await s.commit()
        assert [x[0] for x in await senales()] == [sid, nueva]
        r = await http.get(f"{API}/agentes/ramiro/senales", params={"ambito": "rrss"}, headers=cab(rutina))
        assert nueva in [x["id"] for x in r.json()]

    asyncio.run(_correr(prueba))
