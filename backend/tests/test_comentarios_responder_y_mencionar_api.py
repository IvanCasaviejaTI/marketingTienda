"""Responder, mencionar con @ y adjuntar en los comentarios de las tarjetas,
de punta a punta con la API y una base de verdad (01/12/2026).

Ivan: «la parte de las tarjetas le falta la opción de poder responder a los
comentarios y eso arrobe a la persona respondida, y la opción de poder arrobar
también debe de estar». Y del cuadro de comentarios: «acá tendrías que poner
adjunto también» (POST .../comentarios/con-archivos, con el sistema de
adjuntos del pedido).

- GET /calendario/tareas/{id}/mencionables: a quiénes se puede mencionar: las
  personas que ven la tarjeta. A una agencia, además, solo las que ya ve con
  nombre. Nunca a otra agencia (Publicis, Another Monday y «Diseñadores» —que
  es una agencia externa— se tratan igual).
- POST /calendario/tareas/{id}/comentarios con `respuestaA` y `menciones`: el
  servidor controla cada mención (no confía en la pantalla) y avisa una sola
  vez a cada persona.

Las reglas puras están en test_comentarios_responder_y_mencionar.py.
Necesitan TEST_DATABASE_URL; corren en una transacción que se deshace al final.
"""
import json
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import select

    from app.models.entregas import CalendarioComentario
    from app.models.notificacion import Notificacion
    from test_tablero_agencia_api import MUNDO, Cliente, _avisos, _persona, correr


async def _tarjeta_de_publicis(d):
    """Lucía le pide un banner a Publicis (lo aprueba ella, que lo pidió) y
    Marca Aprobadora lo lleva por Tienda."""
    pieza = f"ta-men-{d.sufijo}"
    r = await Cliente(d.http, d.lucia).post(f"/calendario/barras/{d.ciber.id}/tareas", json={
        "id": pieza, "tipo": "banners", "opciones": ["Header"],
        "para": "agencia", "agencia": "Publicis", "responsable": d.aprob2.id})
    assert r.status_code == 201, r.text
    return pieza


async def _de_este_comentario(d, usuario, comentario_id) -> list:
    return [n for n in await _avisos(d, usuario) if f":{comentario_id}:" in (n.origen_ref or "")]


def test_la_lista_de_arroba_ofrece_solo_a_quienes_ven_la_tarjeta():
    async def prueba(d):
        pieza = await _tarjeta_de_publicis(d)
        p1 = await _persona(d, "Pedro Publicis", externo=True, empresa="Publicis")
        p2 = await _persona(d, "Paula Publicis", externo=True, empresa="PUBLICIS")
        dz = await _persona(d, "Dana Disenadores", externo=True, empresa="Diseñadores")
        am = await _persona(d, "Andres Monday", externo=True, empresa="Another Monday")

        # Alguien del equipo: el equipo que ve la tarjeta y las cuentas de
        # Publicis (con su empresa). Ni otra agencia, ni quien no ve esa parte
        # del calendario, ni ella misma.
        r = await Cliente(d.http, d.lucia).get(f"/calendario/tareas/{pieza}/mencionables")
        assert r.status_code == 200, r.text
        lista = r.json()
        ids = {p["id"] for p in lista}
        assert {p1.id, p2.id, d.aprob2.id, d.lider.id, d.promo.id} <= ids
        assert not ids & {dz.id, am.id, d.a1.id, d.a2.id, d.b1.id}
        assert d.lucia.id not in ids
        assert d.sin_cal.id not in ids and d.limitado.id not in ids     # la campaña queda fuera de lo que ven
        assert next(p for p in lista if p["id"] == p1.id) == {"id": p1.id, "nombre": "Pedro Publicis", "empresa": "Publicis"}
        assert all(set(p) <= {"id", "nombre", "empresa"} for p in lista)
        assert [p["nombre"].casefold() for p in lista] == sorted(p["nombre"].casefold() for p in lista)

        # Publicis: los suyos y quien aprueba sus entregas (Lucía), sin mail
        # ni empresa. A los demás del equipo no los ve con nombre.
        r = await Cliente(d.http, p1).get(f"/calendario/tareas/{pieza}/mencionables")
        assert r.status_code == 200, r.text
        assert {p["id"] for p in r.json()} == {p2.id, d.lucia.id}
        assert all("@" not in p["nombre"] and "empresa" not in p for p in r.json())

        # Otra agencia (Diseñadores, Another Monday): la tarjeta no existe para ella.
        for ajena in (dz, am, d.a1):
            assert (await Cliente(d.http, ajena).get(f"/calendario/tareas/{pieza}/mencionables")).status_code == 404
    correr(prueba)


def test_mencionar_avisa_una_vez_y_el_servidor_controla_cada_mencion():
    async def prueba(d):
        pieza = await _tarjeta_de_publicis(d)
        p1 = await _persona(d, "Pedro Publicis", externo=True, empresa="Publicis")
        p2 = await _persona(d, "Paula Publicis", externo=True, empresa="Publicis")
        dz = await _persona(d, "Dana Disenadores", externo=True, empresa="Diseñadores")
        lucia = Cliente(d.http, d.lucia)

        # Lucía menciona a Pedro. La pantalla manda además ids que no ven la
        # tarjeta (otra agencia, una que no existe) y uno que no está en el
        # texto: el servidor se queda solo con Pedro.
        co1 = f"co-m1-{d.sufijo}"
        r = await lucia.post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": co1, "texto": "@Pedro Publicis ¿el header lleva precio?",
            "menciones": [p1.id, dz.id, d.a1.id, 99999999, p2.id]})
        assert r.status_code == 201, r.text
        assert r.json()["comentario"]["menciones"] == [p1.id] and r.json()["comentario"]["respuestaA"] is None
        async with d.Sesion() as s:
            assert (await s.get(CalendarioComentario, co1)).menciones == [p1.id]

        # A Pedro, uno solo: «te mencionó», que lleva a la tarjeta y sale
        # también por mail. No el «comentó en» de siempre.
        de_pedro = await _de_este_comentario(d, p1, co1)
        assert [n.mensaje for n in de_pedro] == [
            f"Lucia Equipo te mencionó en «{(await _titulo(d, pieza))}»: @Pedro Publicis ¿el header lleva precio?"]
        assert de_pedro[0].origen_ref == f"{d.ciber.id}:{pieza}:{co1}:mencion-{p1.id}"
        assert de_pedro[0].origen_tipo == "calendario_entrega" and de_pedro[0].mail_pendiente is True
        # A Paula (del mismo tablero) y a quien la lleva, el «comentó en» de
        # siempre, solo en la campanita.
        for quien in (p2, d.aprob2):
            avisos = await _de_este_comentario(d, quien, co1)
            assert len(avisos) == 1 and "comentó en" in avisos[0].mensaje and avisos[0].mail_pendiente is False
        # A la otra agencia, nada.
        assert await _de_este_comentario(d, dz, co1) == []
        assert await _de_este_comentario(d, d.a1, co1) == []

        # Pedro responde. Menciona a Lucía (la ve: aprueba sus entregas) y
        # trata de mencionar a quien no puede nombrar: alguien del equipo que
        # no ve con nombre y otra agencia. Quedan afuera.
        co2 = f"co-m2-{d.sufijo}"
        r = await Cliente(d.http, p1).post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": co2, "texto": "@Lucia Equipo sí, 2x1. @Lider Tareas @Dana Disenadores",
            "respuestaA": co1, "menciones": [d.lucia.id, d.lider.id, dz.id]})
        assert r.status_code == 201, r.text
        assert r.json()["comentario"]["menciones"] == [d.lucia.id]
        assert r.json()["comentario"]["respuestaA"] == co1
        # A Lucía, uno solo: «te respondió» (aunque además la mencionó).
        de_lucia = await _de_este_comentario(d, d.lucia, co2)
        assert len(de_lucia) == 1 and de_lucia[0].mensaje.startswith("Pedro Publicis te respondió en «")
        assert de_lucia[0].origen_ref.endswith(f":mencion-{d.lucia.id}")
        assert await _de_este_comentario(d, d.lider, co2) == []
        assert await _de_este_comentario(d, dz, co2) == []
        avisos = await _de_este_comentario(d, d.aprob2, co2)
        assert len(avisos) == 1 and "comentó en" in avisos[0].mensaje

        # La agencia le responde a alguien que no ve con nombre (aparece como
        # «Alguien del equipo»): igual le llega que le respondieron.
        co3 = f"co-m3-{d.sufijo}"
        r = await Cliente(d.http, d.aprob2).post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": co3, "texto": "Ojo con el legal"})
        assert r.status_code == 201, r.text
        det = (await Cliente(d.http, p1).get(f"/calendario/tareas/{pieza}/entregas")).json()
        assert next(c for c in det["comentarios"] if c["id"] == co3)["autorNombre"] is None
        co4 = f"co-m4-{d.sufijo}"
        r = await Cliente(d.http, p1).post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": co4, "texto": "Dale, lo sumo", "respuestaA": co3})
        assert r.status_code == 201, r.text
        avisos = await _de_este_comentario(d, d.aprob2, co4)
        assert len(avisos) == 1 and avisos[0].mensaje.startswith("Pedro Publicis te respondió en «")

        # El detalle trae a qué responde cada uno y a quién menciona, con los
        # nombres de los mencionados para resaltarlos.
        det = (await lucia.get(f"/calendario/tareas/{pieza}/entregas")).json()
        por_id = {c["id"]: c for c in det["comentarios"]}
        assert por_id[co1]["menciones"] == [p1.id] and por_id[co2]["respuestaA"] == co1
        assert por_id[co3]["menciones"] == [] and por_id[co3]["respuestaA"] is None
        assert det["personas"][str(p1.id)] == "Pedro Publicis"
    correr(prueba)


async def _titulo(d, tarea_id) -> str:
    from app.models.calendario import CalendarioTarea

    async with d.Sesion() as s:
        return (await s.get(CalendarioTarea, tarea_id)).titulo


def test_responder_a_un_comentario_de_otra_tarjeta_no_se_puede():
    async def prueba(d):
        pieza = await _tarjeta_de_publicis(d)
        otra = f"ta-men-otra-{d.sufijo}"
        r = await Cliente(d.http, d.lucia).post(f"/calendario/barras/{d.ciber.id}/tareas", json={
            "id": otra, "tipo": "banners", "opciones": ["Header"], "para": "agencia", "agencia": "Diseñadores"})
        assert r.status_code == 201, r.text
        lucia = Cliente(d.http, d.lucia)
        r = await lucia.post(f"/calendario/tareas/{otra}/comentarios", json={"id": f"co-o1-{d.sufijo}", "texto": "Hola"})
        assert r.status_code == 201, r.text
        for respuesta in (f"co-o1-{d.sufijo}", f"co-no-existe-{d.sufijo}"):
            r = await lucia.post(f"/calendario/tareas/{pieza}/comentarios", json={
                "id": f"co-o2-{d.sufijo}", "texto": "Respuesta", "respuestaA": respuesta})
            assert r.status_code == 422 and "ya no está en esta tarjeta" in r.json()["detail"], r.text
        # Más menciones que el tope: es un error de la pantalla.
        r = await lucia.post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": f"co-o3-{d.sufijo}", "texto": "@todos", "menciones": list(range(1, 30))})
        assert r.status_code == 422
        async with d.Sesion() as s:
            assert (await s.execute(select(CalendarioComentario).where(
                CalendarioComentario.tarea_id == pieza))).scalars().all() == []
    correr(prueba)


JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 200
PDF = b"%PDF-1.4\n" + b"x" * 200
EXE = b"MZ\x90\x00" + b"\x00" * 200


async def _con_archivos(cliente, tarea_id, datos: dict, *archivos):
    return await cliente.post(
        f"/calendario/tareas/{tarea_id}/comentarios/con-archivos",
        data={"datos": json.dumps(datos)},
        files=[("archivos", (nombre, contenido, "application/octet-stream")) for nombre, contenido in archivos],
    )


def test_adjuntar_al_comentario_con_el_sistema_de_adjuntos_del_pedido(monkeypatch):
    """Ivan (01/12/2026), mostrando «Comentarios y actividad»: «acá tendrías
    que poner adjunto también». Es el mismo sistema de los archivos del
    pedido (0089): los mismos tipos, el mismo control de lo que tienen
    adentro, el mismo tope; los ve y los baja quien ve la tarjeta."""
    from app.core.config import settings
    from app.models.adjuntos import CalendarioAdjunto

    async def prueba(d):
        pieza = await _tarjeta_de_publicis(d)
        p1 = await _persona(d, "Pedro Publicis", externo=True, empresa="Publicis")
        dz = await _persona(d, "Dana Disenadores", externo=True, empresa="Diseñadores")
        lucia, pedro = Cliente(d.http, d.lucia), Cliente(d.http, p1)

        # Lucía comenta con una foto y un CSV.
        co1 = f"co-adj-1-{d.sufijo}"
        r = await _con_archivos(lucia, pieza, {"id": co1, "texto": "  Te paso el listado  "},
                                ("foto.jpg", JPEG), ("Listado.csv", b"a;b\n"))
        assert r.status_code == 201, r.text
        comentario = r.json()["comentario"]
        assert comentario["texto"] == "Te paso el listado"
        assert [(a["nombre"], a["tipo"]) for a in comentario["adjuntos"]] == [
            ("foto.jpg", "image/jpeg"), ("Listado.csv", "text/csv")]
        foto = comentario["adjuntos"][0]["id"]

        # Pedro (Publicis) los ve en el comentario y los baja. No se mezclan
        # con los archivos del pedido.
        det = (await pedro.get(f"/calendario/tareas/{pieza}/entregas")).json()
        assert [a["nombre"] for a in next(c for c in det["comentarios"] if c["id"] == co1)["adjuntos"]] == [
            "foto.jpg", "Listado.csv"]
        assert det["adjuntos"] == []
        r = await pedro.get(f"/calendario/adjuntos/{foto}")
        assert r.status_code == 200 and r.content == JPEG
        # Otra agencia (Diseñadores es una agencia externa): ni sabe que existe.
        assert (await Cliente(d.http, dz).get(f"/calendario/adjuntos/{foto}")).status_code == 404
        assert (await _con_archivos(Cliente(d.http, dz), pieza, {"id": f"co-adj-x-{d.sufijo}", "texto": "hola"},
                                    ("a.csv", b"a\n"))).status_code == 404
        # No se sacan desde el pedido: quedan con su comentario.
        assert (await Cliente(d.http, d.lider).delete(f"/calendario/adjuntos/{foto}")).status_code == 409
        # No ocupan lugar entre los 5 del pedido.
        r = await lucia.post(f"/calendario/tareas/{pieza}/adjuntos", files=[
            ("archivos", (f"pedido {i}.csv", f"a;{i}\n".encode(), "text/csv")) for i in range(5)])
        assert r.status_code == 201, r.text

        # Solo un archivo, sin texto: vale, y el aviso dice qué adjuntó.
        co2 = f"co-adj-2-{d.sufijo}"
        r = await _con_archivos(pedro, pieza, {"id": co2, "texto": ""}, ("Referencia.pdf", PDF))
        assert r.status_code == 201, r.text
        avisos = [n.mensaje for n in await _de_este_comentario(d, d.lucia, co2)]
        assert len(avisos) == 1 and avisos[0].endswith("comentó en «" + await _titulo(d, pieza) + "»: Adjuntó «Referencia.pdf».")
        # Repetir el mismo id (un reintento) no vuelve a guardar los archivos.
        r = await _con_archivos(pedro, pieza, {"id": co2, "texto": ""}, ("Referencia.pdf", PDF))
        assert r.status_code == 201 and r.json()["avisados"] == 0
        assert [a["nombre"] for a in r.json()["comentario"]["adjuntos"]] == ["Referencia.pdf"]

        # Lo que no va no deja nada: ni el comentario ni los otros archivos.
        co3 = f"co-adj-3-{d.sufijo}"
        r = await _con_archivos(lucia, pieza, {"id": co3, "texto": "va"}, ("bien.csv", b"a\n"), ("listado.xlsx", EXE))
        assert r.status_code == 422 and "dice ser un Excel" in r.json()["detail"]
        r = await _con_archivos(lucia, pieza, {"id": co3, "texto": "va"}, *[(f"{i}.csv", b"a\n") for i in range(6)])
        assert r.status_code == 422 and "Hasta 5 archivos por comentario" in r.json()["detail"]
        r = await _con_archivos(lucia, pieza, {"id": co3, "texto": "", "respuestaA": "co-no-existe"}, ("a.csv", b"a\n"))
        assert r.status_code == 422
        r = await _con_archivos(lucia, pieza, {"id": "con espacios", "texto": "x"}, ("a.csv", b"a\n"))
        assert r.status_code == 422
        # Entre todos los adjuntos, el tope: no se guarda y se dice qué hacer.
        monkeypatch.setattr(settings, "ADJUNTOS_TOPE_MB", 1)
        r = await _con_archivos(lucia, pieza, {"id": co3, "texto": "grande"}, ("grande.csv", b"a;b\n" * 300_000))
        assert r.status_code == 507 and "avisale a quien administra" in r.json()["detail"]
        async with d.Sesion() as s:
            assert await s.get(CalendarioComentario, co3) is None
            de_comentarios = (await s.execute(select(CalendarioAdjunto.nombre).where(
                CalendarioAdjunto.tarea_id == pieza, CalendarioAdjunto.comentario_id.isnot(None)))).scalars().all()
            assert sorted(de_comentarios) == ["Listado.csv", "Referencia.pdf", "foto.jpg"]
    correr(prueba)


def test_la_mencion_sale_por_mail_y_el_comentario_comun_no(monkeypatch):
    from app.services import avisos_por_mail as apm
    from app.services import email_service

    monkeypatch.setattr(apm, "_PAUSA_ENTRE_MAILS", 0)
    monkeypatch.setattr(email_service, "email_configurado", lambda: True)
    enviados: list[tuple[str, str]] = []

    async def enviar(to, subject, html, plain):
        enviados.append((to, subject))

    async def prueba(d):
        pieza = await _tarjeta_de_publicis(d)
        p1 = await _persona(d, "Pedro Publicis", externo=True, empresa="Publicis")
        p2 = await _persona(d, "Paula Publicis", externo=True, empresa="Publicis")
        r = await Cliente(d.http, d.lucia).post(f"/calendario/tareas/{pieza}/comentarios", json={
            "id": f"co-mail-{d.sufijo}", "texto": "@Pedro Publicis mirá el legal", "menciones": [p1.id]})
        assert r.status_code == 201, r.text
        async with d.Sesion() as s:
            await apm.mandar_pendientes(s, enviar=enviar)
        a_pedro = [asunto for to, asunto in enviados if to == p1.email]
        assert len(a_pedro) == 1 and a_pedro[0].startswith("Lucia Equipo te mencionó en «")
        # Paula recibió el «comentó en» en la campanita, pero no por mail.
        assert p2.email not in [to for to, _ in enviados]
        assert not any("comentó en" in asunto for _, asunto in enviados)
        async with d.Sesion() as s:
            n = (await s.execute(select(Notificacion).where(
                Notificacion.user_id == p1.id, Notificacion.origen_ref.endswith(f":mencion-{p1.id}")))).scalar_one()
            assert n.mail_enviado_at is not None
    correr(prueba)
