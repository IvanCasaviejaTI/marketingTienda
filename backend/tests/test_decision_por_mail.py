"""La palabra clave de Ivan por mail decide, igual que el botón de la pizarra (22/12/2026).

Ivan: «NO ENTIENDO POR QUÉ no pueden publicar desde el mail, me parece cualquiera». Las rutinas no pueden publicar
(su GitHub es de solo lectura): la del correo pasa la palabra clave a la pizarra (POST
/escuadron/pizarra/decision-por-mail, `pedidos.py decidir-por-mail`) y la hace el publicador. El servidor lee el mail
de Resend y mira él mismo que sea de Ivan, reciente, no un reenvío, con la palabra sola en la primera línea, sobre ese
PR y sin otra palabra suya más nueva (app/services/decision_por_correo.py).

Las reglas van sin base; el circuito entero, con una base Postgres (TEST_DATABASE_URL) y un Resend simulado (un
transporte de httpx: sin red). Las direcciones y los nombres son inventados.
"""
import asyncio
import importlib.util
import os
import re
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from app.services import decision_por_correo as dpc
from app.services import escuadron_pizarra as ep

URL = os.environ.get("TEST_DATABASE_URL")
_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")
RAIZ = Path(__file__).resolve().parents[2]
REPO = "IvanCasaviejaTI/marketingTienda"
IVAN = "ivan.prueba@ejemplo.test"
# De donde salen los mails del Escuadrón (la casilla de la plataforma) y el dominio de sus Message-ID.
EQUIPO = "equipo@buzon.test"
DOMINIO = "buzon.test"
AHORA = datetime(2026, 12, 22, 14, 0, tzinfo=timezone.utc)


def _informe(pr: int, primera: str = "A PRODUCCIÓN") -> str:
    """La respuesta de Ivan al informe de la noche: la palabra clave arriba y el informe citado abajo, con su pie."""
    return (f"{primera}\n\n"
            f"El lun, 21 dic 2026 a las 23:10, Clara · Escuadrón Lechuza <{EQUIPO}> escribió:\n"
            "> 🌙 Esta noche: Redexpres sin trabas\n"
            "> El local ya no se traba al cargar el pedido.\n"
            "> ---\n"
            "> **¿Qué hacemos?** Respondé **A PRODUCCIÓN** para publicarlo, **A PRUEBAS** si querés verlo antes, o "
            f"**NO** para descartarlo. [Ver el detalle (PR #{pr})](https://github.com/{REPO}/pull/{pr})\n")


def _mail(id_="m-1", de=IVAN, texto="", *, asunto="Re: 🌙 Redexpres sin trabas · 21/12", hace=timedelta(minutes=10),
          dmarc="pass", html="", cabeceras=None, desde=AHORA, nombre="Ivan", message_id=None, fecha=None):
    """Un mail recibido, como lo da Resend (GET /emails/receiving/{id}). `fecha`: la cabecera Date (la que firma
    Gmail); sin ella, no va."""
    h = dict(cabeceras or {})
    if fecha is not None:
        h["date"] = format_datetime(fecha)
    return {"id": id_, "from": f"{nombre} <{de}>", "to": ["escuadron@buzon.test"], "subject": asunto, "text": texto,
            "html": html, "created_at": (desde - hace).isoformat().replace("+00:00", "Z"),
            "message_id": message_id if message_id is not None else f"<{id_}@mail.ivan.test>",
            "headers": h, "authentication": {"dmarc": dmarc, "spf": "pass", "dkim": "pass"}}


def _no_se_aplica(fn, *a, **k) -> str:
    with pytest.raises(dpc.NoSeAplica) as e:
        fn(*a, **k)
    return e.value.motivo


# ---------------------------------------------------------------------------
# Que sea de Ivan, reciente y con la palabra clave sola en la primera línea
# ---------------------------------------------------------------------------

def test_el_mail_de_ivan_con_la_palabra_en_la_primera_linea_cuenta():
    m = dpc.verificar(_mail(texto=_informe(301)), {IVAN}, "a_produccion", AHORA)
    assert m.decision == "a_produccion" and m.cuando == AHORA - timedelta(minutes=10) == m.llego
    assert m.message_id == "<m-1@mail.ivan.test>" and m.remitente == IVAN and m.dmarc == "pass"
    assert "Ver el detalle (PR #301)" in m.texto
    # Sin importar mayúsculas, tildes, negrita ni signos; con renglones vacíos arriba y el pie del celular.
    for primera, decision in (("a producción", "a_produccion"), ("**A PRODUCCION**", "a_produccion"),
                              ("  A pruebas.", "a_pruebas"), ("«No»", "no"), ("NO!", "no"), ("¡A Pruebas!", "a_pruebas")):
        texto = f"\n\n{primera}\nEnviado desde mi celular\n" + _informe(301, "")
        assert dpc.verificar(_mail(texto=texto), {IVAN}, decision, AHORA).decision == decision, primera


def test_el_mail_de_otra_persona_no_decide_nada():
    for de in ("emi.admin@ejemplo.test", "ivan.prueba@otro.test", "ivan.prueba@ejemplo.test.otro.test"):
        assert "no es de Ivan" in _no_se_aplica(dpc.verificar, _mail(de=de, texto=_informe(301)), {IVAN},
                                                 "a_produccion", AHORA)
    # Un remitente disfrazado: el nombre visible con la dirección de Ivan y otra de verdad.
    disfrazado = _mail(texto=_informe(301))
    disfrazado["from"] = f'"{IVAN}" <otro@ejemplo.test>'
    assert "no es de Ivan" in _no_se_aplica(dpc.verificar, disfrazado, {IVAN}, "a_produccion", AHORA)
    disfrazado["from"] = f'"<{IVAN}>" <{IVAN}>'
    assert "no es de Ivan" in _no_se_aplica(dpc.verificar, disfrazado, {IVAN}, "a_produccion", AHORA)
    # Mandado «en nombre de» otro.
    en_nombre = _mail(texto=_informe(301), cabeceras={"Sender": "otro@ejemplo.test"})
    assert "en nombre de" in _no_se_aplica(dpc.verificar, en_nombre, {IVAN}, "a_produccion", AHORA)
    # Sin verificar (DMARC): cualquiera puede poner la dirección de Ivan en el From.
    for dmarc in ("fail", "none", ""):
        assert "DMARC" in _no_se_aplica(dpc.verificar, _mail(texto=_informe(301), dmarc=dmarc), {IVAN},
                                        "a_produccion", AHORA)
    sin_auth = _mail(texto=_informe(301))
    del sin_auth["authentication"]
    assert "DMARC" in _no_se_aplica(dpc.verificar, sin_auth, {IVAN}, "a_produccion", AHORA)
    # Sin direcciones de Ivan configuradas, nadie.
    assert "no es de Ivan" in _no_se_aplica(dpc.verificar, _mail(texto=_informe(301)), {""}, "a_produccion", AHORA)


def test_la_palabra_clave_tiene_que_ser_toda_la_primera_linea():
    for texto in ("Hola, va esto:\nA PRODUCCIÓN", "No, todavía no", "A pruebas y vemos", "ok", "dale, publicalo",
                  "Publicalo nomás", ""):
        motivo = _no_se_aplica(dpc.verificar, _mail(texto=texto + "\n\n" + _informe(301, "")), {IVAN},
                               "a_produccion", AHORA)
        assert "no es una palabra clave sola" in motivo, texto
    # La que está solo en lo citado (el pie del informe la nombra, o alguien escribió «Ivan escribió: A PRODUCCIÓN»)
    # no es de Ivan.
    citado = "Gracias\n\n> A PRODUCCIÓN\n" + _informe(301, "")
    assert "no es una palabra clave sola" in _no_se_aplica(dpc.verificar, _mail(texto=citado), {IVAN},
                                                           "a_produccion", AHORA)
    # La que escribió no es la que dice la rutina.
    assert "escribió «A pruebas», no «A producción»" in _no_se_aplica(
        dpc.verificar, _mail(texto=_informe(301, "A PRUEBAS")), {IVAN}, "a_produccion", AHORA)


def test_un_mail_viejo_o_del_futuro_no_cuenta():
    assert "más de 3 días" in _no_se_aplica(dpc.verificar, _mail(texto=_informe(301), hace=timedelta(days=3, minutes=1)),
                                             {IVAN}, "a_produccion", AHORA)
    assert dpc.verificar(_mail(texto=_informe(301), hace=timedelta(days=2, hours=23)), {IVAN}, "a_produccion", AHORA)
    assert "futuro" in _no_se_aplica(dpc.verificar, _mail(texto=_informe(301), hace=-timedelta(hours=1)), {IVAN},
                                     "a_produccion", AHORA)
    sin_fecha = _mail(texto=_informe(301))
    sin_fecha["created_at"] = "ayer"
    assert "cuándo llegó" in _no_se_aplica(dpc.verificar, sin_fecha, {IVAN}, "a_produccion", AHORA)
    # Las fechas como las da Resend (con Z, con espacio y «+00»).
    assert dpc._momento("2026-12-22 13:05:11.123+00") == datetime(2026, 12, 22, 13, 5, 11, 123000, tzinfo=timezone.utc)
    assert dpc._momento("2026-12-22T13:05:11Z") == datetime(2026, 12, 22, 13, 5, 11, tzinfo=timezone.utc)


def test_un_mail_viejo_reentregado_hoy_no_cuenta():
    """La revisión del 22/12/2026: alguien que tiene el mail crudo de Ivan (iba en copia) lo vuelve a entregar tal
    cual. Resend le da otro id y la fecha de hoy, y el DKIM sigue valiendo: manda la fecha que firmó Gmail (Date)."""
    octubre = datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc)
    viejo = _mail("replay-1", texto=_informe(301), fecha=octubre, message_id="<CAOriginal123@mail.gmail.test>")
    assert "es del 19/10: tiene más de 3 días" in _no_se_aplica(dpc.verificar, viejo, {IVAN}, "a_produccion", AHORA)
    # Con la Date de hace una hora y Resend de hace diez minutos, vale la más vieja (la de Ivan).
    m = dpc.verificar(_mail(texto=_informe(301), fecha=AHORA - timedelta(hours=1)), {IVAN}, "a_produccion", AHORA)
    assert m.cuando == AHORA - timedelta(hours=1) and m.llego == AHORA - timedelta(minutes=10)
    assert m.fecha_firmada == AHORA - timedelta(hours=1)
    # Una Date adelantada no corre nada para adelante: vale la de Resend.
    adelantada = dpc.verificar(_mail(texto=_informe(301), fecha=AHORA + timedelta(days=2)), {IVAN}, "a_produccion", AHORA)
    assert adelantada.cuando == AHORA - timedelta(minutes=10)
    # Sin Message-ID no se puede saber si ya decidió: no cuenta. El de la cabecera también vale.
    assert "Message-ID" in _no_se_aplica(dpc.verificar, _mail(texto=_informe(301), message_id=""), {IVAN},
                                         "a_produccion", AHORA)
    con_cabecera = _mail(texto=_informe(301), message_id="", cabeceras={"Message-ID": "<abc@x.test>"})
    assert dpc.verificar(con_cabecera, {IVAN}, "a_produccion", AHORA).message_id == "<abc@x.test>"
    assert dpc.fecha_de_la_cabecera("no es una fecha") is None and dpc.fecha_de_la_cabecera("") is None


def test_un_mail_que_llego_solo_en_html_tambien_cuenta():
    html = ("<div>A PRODUCCIÓN</div><div><br></div><div>El lun, 21 dic 2026, Clara escribió:</div>"
            "<blockquote><p>Redexpres sin trabas</p><p><a href='https://github.com/x/pull/301'>Ver el detalle "
            "(PR #301)</a></p></blockquote>")
    m = dpc.verificar(_mail(texto="", html=html), {IVAN}, "a_produccion", AHORA)
    assert m.decision == "a_produccion" and dpc.prs_de_los_pies(m.texto) == {301}
    # Y si lo citado viene sin cabecera, igual se corta en la cita: la palabra del informe no cuenta.
    solo_cita = "<div>Gracias</div><blockquote><p>A PRODUCCIÓN</p></blockquote>"
    assert "no es una palabra clave sola" in _no_se_aplica(dpc.verificar, _mail(texto="", html=solo_cita), {IVAN},
                                                           "a_produccion", AHORA)


# ---------------------------------------------------------------------------
# Que sea sobre ese PR
# ---------------------------------------------------------------------------

def _pr(numero, asunto, texto, padre=None, hilo=frozenset(), decision="a_produccion", al_escuadron=None):
    return dpc.pr_del_mail(numero, asunto, texto, padre, hilo, decision=decision,
                           contesta_al_escuadron=bool(padre) if al_escuadron is None else al_escuadron)


def test_sin_mail_del_escuadron_el_pr_tiene_que_ser_el_unico_que_nombra():
    _pr(301, "Re: 🌙 Redexpres", _informe(301))
    _pr(301, "Re: Listo (PR #301)", "A PRODUCCIÓN")
    _pr(301, "Re: Listo", "A PRODUCCIÓN\n\n> Ya está: https://github.com/x/pull/301")
    # Un pie partido en dos renglones por el programa de correo, también.
    _pr(301, "Re: x", "A PRODUCCIÓN\n\n> Respondé A PRODUCCIÓN. [Ver el\n> detalle (PR #301)](https://github.com/x/pull/301)")
    assert "varios PR (#301, #302)" in _no_se_aplica(_pr, 301, "Re: Listo", "> PR #301 y PR #302")
    assert "no nombra el PR #301" in _no_se_aplica(_pr, 301, "Re: Listo", "A PRODUCCIÓN\n\n> Listo.")
    assert "no nombra el PR #999" in _no_se_aplica(_pr, 999, "Re: x", _informe(301))


def test_un_pie_citado_no_manda_sobre_lo_demas():
    """La revisión del 22/12/2026: un pie «Ver el detalle (PR #N)» citado lo puede escribir cualquiera del hilo. Sin
    saber a qué mail del Escuadrón contesta Ivan, un pie es un PR nombrado más: con dos, no se adivina."""
    de_otro = ("A PRODUCCIÓN\n\nEl lun, 21 dic 2026 a las 10:00, Alguien <alguien@otro.test> escribió:\n"
               "> Te paso lo que hablamos. Ver el detalle (PR #310)\n")
    for numero in (305, 310):
        assert "varios PR (#305, #310)" in _no_se_aplica(_pr, numero, "Re: lo del PR #305", de_otro)
    # El informe que nombra otro PR («choca con el PR #290»), tampoco: sin el In-Reply-To no se sabe cuál.
    con_otro = _informe(301).replace("> El local ya no", "> Ojo con el PR #290. El local ya no")
    assert "varios PR (#290, #301)" in _no_se_aplica(_pr, 301, "Re: 🌙 Redexpres", con_otro)
    # Con el mail del Escuadrón al que contesta, manda ese (y el otro PR nombrado no molesta).
    _pr(301, "Re: 🌙 Redexpres", con_otro, padre=301)
    assert "responde al informe del PR #301, no al #290" in _no_se_aplica(_pr, 290, "Re: x", con_otro, padre=301)


def test_con_dos_informes_en_el_hilo_no_se_adivina():
    dos = _informe(301) + "\n> El mar, … escribió:\n" + _informe(302, "> Otro").replace("\n", "\n> ")
    motivo = _no_se_aplica(_pr, 301, "Re: x", dos)
    assert "varios PR (#301, #302)" in motivo and "Preguntale" in motivo
    assert "varios PR (#301, #302)" in _no_se_aplica(_pr, 301, "Re: x", "A PRODUCCIÓN", hilo={301, 302})


def test_el_mail_del_escuadron_al_que_contesta_manda():
    """In-Reply-To dice a qué mail del Escuadrón contesta (el AuditLog de /escuadron/correo/enviar guarda el PR de su
    pie): eso manda, y lo citado no lo puede contradecir."""
    _pr(303, "Re: ☀️ Pedido #7", "A PRODUCCIÓN\n\nGracias", padre=303)
    assert "no al #301" in _no_se_aplica(_pr, 301, "Re: x", "A PRODUCCIÓN", padre=303)
    # El mail tiene un PR y lo citado el pie de otro (la revisión del 22/12/2026: una rutina manda «#210» en el HTML
    # y «#666» en el texto): no cierra, para ninguno de los dos.
    for numero in (303, 301):
        assert "lo que trae citado es el pie de #301: no cierra" in _no_se_aplica(_pr, numero, "Re: x", _informe(301),
                                                                                    padre=303)
    # Sin el padre, los mails del Escuadrón del hilo (References).
    _pr(303, "Re: x", "A PRODUCCIÓN", hilo={303})
    assert "no del #301" in _no_se_aplica(_pr, 301, "Re: x", "A PRODUCCIÓN", hilo={303})
    # Un pie citado que el Escuadrón no mandó en ese hilo: no se sabe de cuál habla.
    assert "que el Escuadrón no mandó en este hilo" in _no_se_aplica(_pr, 303, "Re: x", _informe(301), hilo={303})


def test_no_vale_solo_contestando_un_mail_del_escuadron():
    """La revisión del 22/12/2026: «No» es una respuesta común. Un «No» a cualquier pregunta de un hilo que nombra un
    solo PR cerraba ese PR (el publicador hace gh pr close)."""
    pregunta = ("No\n\nEl lun, 21 dic 2026 a las 10:00, Clara <alguien@otro.test> escribió:\n"
                "> ¿Querés que el PR #305 espere hasta el lunes para no chocar con la #223?\n")
    assert "«NO» cierra el PR" in _no_se_aplica(_pr, 305, "Re: Una pregunta", pregunta, decision="no")
    # Del hilo de un informe, pero contestando otro mail (uno de Ivan, uno de otra persona): tampoco.
    assert "«NO» cierra el PR" in _no_se_aplica(_pr, 305, "Re: x", "No", hilo={305}, decision="no")
    # Contestando el informe (o una respuesta del Escuadrón en su hilo, aunque no tenga el pie), sí.
    _pr(305, "Re: x", "No", padre=305, decision="no")
    _pr(305, "Re: x", "No", hilo={305}, decision="no", al_escuadron=True)
    # Las otras dos palabras, nombrando el PR, sí (no cierran nada).
    _pr(305, "Re: Una pregunta", pregunta.replace("No\n", "A PRUEBAS\n", 1), decision="a_pruebas")


def test_la_respuesta_al_plan_de_un_pedido_no_publica():
    """El plan todavía no está construido (skill correo-del-equipo, punto 0): un PR que nombre el plan (en Riesgos)
    no es el del pedido."""
    plan = ("A PRODUCCIÓN\n\n> Plan del pedido #12 · Un filtro por local\n> Riesgos: el PR #290 toca la misma "
            "pantalla.")
    assert "contesta el plan de un pedido" in _no_se_aplica(_pr, 290, "Re: Plan del pedido #12 · Un filtro", plan)
    assert "contesta el plan" in _no_se_aplica(_pr, 290, "Re: Pedido #12 · Un filtro", plan)


def test_el_pr_del_pie_de_un_mail_que_sale():
    pie = "Hola\n\n---\n**¿Qué hacemos?** … [Ver el detalle (PR #301)](https://github.com/x/y/pull/301)"
    assert dpc.pr_del_mail_que_sale(pie) == 301 == dpc.pr_del_pie(pie)
    assert dpc.pr_del_mail_que_sale("Hola, el PR #301 ya está.") is None   # nombrarlo no es el pie del informe
    assert dpc.pr_del_mail_que_sale("Ver el detalle (PR #1) y Ver el detalle (PR #2)") is None
    assert dpc.pr_del_mail_que_sale("") is None
    # Con el HTML (lo que lee Ivan): tiene que decir el mismo PR, y su link llevar a ese PR.
    html = '<p>Hola</p><p><a href="https://github.com/x/y/pull/301">Ver el detalle (PR #301)</a></p>'
    assert dpc.pr_del_mail_que_sale(pie, html) == 301
    # La revisión del 22/12/2026: «(PR #210)» en el HTML y «(PR #666)» en el texto. No se guarda nada.
    assert dpc.pr_del_mail_que_sale(pie.replace("301", "666"), html.replace("301", "210")) is None
    assert dpc.pr_del_mail_que_sale(pie, "<p>Sin pie</p>") is None
    # El texto del link dice un PR y el link lleva a otro (en el HTML o en el texto).
    assert dpc.pr_del_mail_que_sale(pie, html.replace("pull/301", "pull/666")) is None
    assert dpc.pr_del_mail_que_sale(pie.replace("pull/301", "pull/666")) is None
    assert dpc.pr_del_mail_que_sale(pie, html.replace('"https', "'https").replace('301"', "301'")) == 301


def test_los_ids_de_las_cabeceras_van_enteros():
    """La revisión del 22/12/2026: un tercero del hilo copiaba el uuid de un informe con otro dominio."""
    assert dpc.ids_de_cabecera("<4ef2a1c0-9b7d@Gmail.test>") == ["<4ef2a1c0-9b7d@gmail.test>"]
    assert dpc.ids_de_cabecera("<a-1@gmail.test> <b-2@x.test>\r\n <a-1@gmail.test>") == ["<a-1@gmail.test>", "<b-2@x.test>"]
    assert dpc.ids_de_cabecera("") == [] and dpc.ids_de_cabecera(None) == []
    assert dpc.huella("<a-1@gmail.test>") == dpc.huella(" <A-1@Gmail.test> ") != dpc.huella("<a-1@otro.test>")
    assert dpc.huella("") == "" and "@" not in dpc.huella("<a-1@gmail.test>")


def test_quien_escribio_lo_citado():
    assert dpc.autor_citado(_informe(301)) == EQUIPO
    # Gmail parte la cabecera en dos renglones.
    assert dpc.autor_citado(f"A PRODUCCIÓN\n\nEl lun, 21 dic 2026 a las 23:10, Clara\n<{EQUIPO}> escribió:\n> x") == EQUIPO
    assert dpc.autor_citado("No\n\nOn Mon, Dec 21, 2026, Tercero <Tercero@Otro.test> wrote:\n> ¿Nos vemos?") == "tercero@otro.test"
    # Outlook: la raya y abajo «De:».
    assert dpc.autor_citado(f"No\n\n________________________________\nDe: Clara <{EQUIPO}>\nEnviado: lunes") == EQUIPO
    # Sin cabecera, o con la cita directa, no se sabe.
    assert dpc.autor_citado("A PRODUCCIÓN\n\n> lo citado") == "" and dpc.autor_citado("A PRODUCCIÓN") == ""


def test_el_corte_es_cuando_salio_el_mail_que_contesto():
    mail = dpc.verificar(_mail(texto=_informe(301)), {IVAN}, "a_produccion", AHORA)
    informe = dpc.MailDelEscuadron(id="x", pr=301, cuando=AHORA - timedelta(hours=8), asunto="🌙 Algo")
    assert dpc.corte_de(mail, informe) == AHORA - timedelta(hours=8) + dpc.MARGEN_CORTE
    assert dpc.corte_de(mail, None) == mail.cuando
    # Nunca después del mail de Ivan.
    recien = dpc.MailDelEscuadron(id="x", pr=301, cuando=mail.cuando - timedelta(minutes=1), asunto="")
    assert dpc.corte_de(mail, recien) == mail.cuando


def test_la_nota_del_mail_sigue_cuando_el_publicador_la_hace():
    """La revisión del 22/12/2026: «Ivan, por mail (fecha)» se pisaba con lo que contaba el publicador."""
    assert ep.con_el_origen("Publicado: ya está en la plataforma.", "Ivan, por mail (22/12 10:05)") == (
        "Publicado: ya está en la plataforma. · Ivan, por mail (22/12 10:05)")
    assert ep.con_el_origen("Publicado.", "") == "Publicado." == ep.con_el_origen("Publicado.", "otra nota")
    largo = ep.con_el_origen("x" * 400, "Ivan, por mail (22/12 10:05)")
    assert len(largo) <= ep.MAX_NOTA and largo.endswith("· Ivan, por mail (22/12 10:05)")


def test_la_tarjeta_se_traba_mientras_se_decide(monkeypatch):
    """La revisión del 22/12/2026: el botón, lo que cuenta el publicador y el mail tocaban la tarjeta sin trabarla, y
    un mail podía pisar con su hora vieja el botón que Ivan acababa de tocar."""
    monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", 1)
    fila = SimpleNamespace(id=7, lado="pedido", estado="para_ivan", pr=f"https://github.com/{REPO}/pull/301",
                           titulo="Un filtro", pedido_por_id=1, decision=None, decision_at=None, decision_hecha_at=None,
                           decision_nota="", decision_por_id=None, decision_llego_at=None, decision_corte_at=None)

    class _Base:
        def __init__(self):
            self.pedidos, self.consultas = [], []

        async def get(self, _modelo, _id, **opciones):
            self.pedidos.append(opciones)
            return fila

        async def execute(self, consulta):
            self.consultas.append(consulta)
            return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: []))

        def add(self, _x):
            pass

        async def flush(self):
            pass

        async def refresh(self, _x):
            pass

    db = _Base()
    ivan = SimpleNamespace(id=1, is_superuser=True)
    asyncio.run(ep.decidir(db, 7, ivan, "a_produccion"))
    # Con el botón: llegó al decidir, y el corte vacío (vale decision_at).
    assert fila.decision_llego_at == fila.decision_at and fila.decision_corte_at is None
    asyncio.run(ep.cambiar(db, 7, titulo="Un filtro por local"))
    trabada = {"with_for_update": True, "populate_existing": True}
    assert db.pedidos == [trabada, trabada]
    assert asyncio.run(ep._tarjeta_del_pr(db, 301, REPO, None)) is None
    assert db.consultas[-1]._for_update_arg is not None
    # «No se pudo» borra también cuándo llegó y el corte.
    asyncio.run(ep.cambiar(db, 7, decision_resultado="no_se_pudo", decision_nota="En rojo",
                           decision_at=fila.decision_at))
    assert (fila.decision, fila.decision_llego_at, fila.decision_corte_at) == (None, None, None)


# ---------------------------------------------------------------------------
# La ruta: solo la cuenta de agente (sin base)
# ---------------------------------------------------------------------------

def _cuenta(*permisos, clave_fija=False, super_=False, uid=165):
    return SimpleNamespace(id=uid, full_name="Cuenta", permissions=list(permisos), is_superuser=super_,
                           clave_fija=clave_fija, es_externo=False, mundos=["tienda_inglesa"],
                           calendario_alcance="todo", is_active=True)


AGENTE = _cuenta("escuadron.contar", "clientes_vip.view", clave_fija=True)


def test_solo_la_cuenta_de_agente_pasa_la_decision_de_un_mail(monkeypatch):
    """Actúa a nombre de Ivan: lo hace solo la cuenta de agente de las rutinas (que lee el correo). Ni una persona
    admin con escuadron.contar, ni otra herramienta admin con clave fija, ni el superadmin."""
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.database import get_db
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    monkeypatch.setattr(limiter, "enabled", False)
    estado = {"usuario": None}
    llamadas = []
    anotados = []

    class _Sesion(SimpleNamespace):
        async def commit(self):
            llamadas.append("commit")

        async def rollback(self):
            llamadas.append("rollback")

        def add(self, x):
            anotados.append(x)

    async def base():
        yield _Sesion()

    async def aplicar(_db, agente, correo_id, decision, pr, pedido_id):
        llamadas.append((agente.id, correo_id, decision, pr, pedido_id))
        if correo_id == "de-otro":
            raise dpc.NoSeAplica("Ese mail no es de Ivan: …")
        if correo_id == "sin-clave":
            raise dpc.NoSeAplica(dpc.SIN_CLAVE, 503)
        fila = SimpleNamespace(id=7, lado="pedido", titulo="Un filtro", detalle="", estado="para_ivan", quien=None,
                               creado_at=None, actualizado_at=None, pedido_por_id=1, agente=None, pantalla=None,
                               plan="", pr=f"https://github.com/{REPO}/pull/{pr}", respuesta="", decision=decision,
                               decision_at=AHORA, decision_hecha_at=None, decision_nota="Ivan, por mail (22/12 10:50)",
                               decision_llego_at=AHORA + timedelta(minutes=50), decision_corte_at=AHORA,
                               correo_id=None, correo_casilla=None)
        return dpc.Aplicada(fila, nueva=True, tarjeta_nueva=pedido_id is None)

    monkeypatch.setattr(rutas.decision_por_correo, "aplicar", aplicar)
    monkeypatch.setattr(rutas.escuadron_archivo, "ve_correos", lambda _u: False)
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_db] = base
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    c = TestClient(app)
    url = f"{rutas.router.prefix}/pizarra/decision-por-mail"
    cuerpo = {"correo_id": "abc-123", "decision": "a_produccion", "pr": 301}
    for u in (_cuenta("escuadron.oficina"), _cuenta("platform.admin", "escuadron.oficina", "escuadron.contar"),
              _cuenta("platform.admin", "escuadron.contar", clave_fija=True), _cuenta("escuadron.oficina", super_=True)):
        estado["usuario"] = u
        assert c.post(url, json=cuerpo).status_code == 403, u.permissions
    assert llamadas == []

    estado["usuario"] = AGENTE
    r = c.post(url, json=cuerpo)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["decision"] == "a_produccion" and j["decision_pendiente"] and j["nueva"] and j["tarjeta_nueva"]
    # Cuándo llegó a la pizarra y hasta dónde vio el PR (lo que lee el publicador).
    assert j["decision_llego"] == (AHORA + timedelta(minutes=50)).isoformat() and j["decision_corte"] == AHORA.isoformat()
    assert llamadas == [(165, "abc-123", "a_produccion", 301, None), "commit"]
    r = c.post(url, json={**cuerpo, "pedido_id": 7, "decision": "no"})
    assert r.status_code == 200 and not r.json()["tarjeta_nueva"] and llamadas[-2][-1] == 7
    # Lo que no cierra: 422 con el porqué, nada queda de lo que se iba a hacer (rollback) y sí queda que no se aplicó
    # (la revisión del 22/12/2026: una cuenta de agente que prueba ids o PR no dejaba rastro); sin la clave, 503.
    r = c.post(url, json={**cuerpo, "correo_id": "de-otro"})
    assert r.status_code == 422 and "no es de Ivan" in r.json()["detail"] and llamadas[-2:] == ["rollback", "commit"]
    rechazo = anotados[-1]
    assert (rechazo.action, rechazo.resource_id, rechazo.user_id) == (dpc.ACCION_RECHAZADA, "de-otro", AGENTE.id)
    assert rechazo.details == {"pr": 301, "decision": "a_produccion", "codigo": 422, "motivo": "Ese mail no es de Ivan: …"}
    r = c.post(url, json={**cuerpo, "correo_id": "sin-clave"})
    assert r.status_code == 503 and "RESEND" in r.json()["detail"] and anotados[-1].details["codigo"] == 503
    # Nada que una consola interprete, ni una decisión o un PR que no existen: 422 antes de llegar al servicio.
    antes = len(llamadas)
    for malo in ({"correo_id": "a;b"}, {"correo_id": "$(id)"}, {"correo_id": ""}, {"decision": "ok"},
                 {"decision": "A PRODUCCIÓN"}, {"pr": 0}, {"pr": "301; rm"}, {"pedido_id": 0}):
        assert c.post(url, json={**cuerpo, **malo}).status_code == 422, malo
    assert len(llamadas) == antes


# ---------------------------------------------------------------------------
# pedidos.py decidir-por-mail (lo que corre la rutina)
# ---------------------------------------------------------------------------

def _cargar_pedidos():
    ruta = RAIZ / ".claude" / "skills" / "pedidos-de-cambios" / "scripts" / "pedidos.py"
    spec = importlib.util.spec_from_file_location("pedidos_decidir_por_mail", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def test_pedidos_py_le_pasa_a_la_plataforma_solo_el_id_la_decision_y_el_pr(monkeypatch, capsys):
    modulo = _cargar_pedidos()
    pedidos = []

    def pedir(metodo, ruta, cuerpo=None, timeout=120):
        pedidos.append((metodo, ruta, cuerpo))
        return {"id": 7, "decision": cuerpo["decision"], "decision_pendiente": True, "estado": "para_ivan",
                "nueva": True, "tarjeta_nueva": False}

    monkeypatch.setattr(modulo, "_pedir", pedir)
    monkeypatch.setattr(modulo, "_entrar", lambda: None)
    modulo.main(["decidir-por-mail", "--correo", "4ef2a1c0-9b7d", "--pr", "301", "--decision", "a_produccion"])
    modulo.main(["decidir-por-mail", "--correo", "m-2", "--pr", f"https://github.com/{REPO}/pull/302/files",
                 "--decision", "no", "--pedido", "7"])
    modulo.main(["decidir-por-mail", "--correo", "m-3", "--pr", "#303", "--decision", "a_pruebas"])
    assert pedidos == [
        ("POST", "/escuadron/pizarra/decision-por-mail", {"correo_id": "4ef2a1c0-9b7d", "pr": 301,
                                                          "decision": "a_produccion"}),
        ("POST", "/escuadron/pizarra/decision-por-mail", {"correo_id": "m-2", "pr": 302, "decision": "no",
                                                          "pedido_id": 7}),
        ("POST", "/escuadron/pizarra/decision-por-mail", {"correo_id": "m-3", "pr": 303, "decision": "a_pruebas"}),
    ]
    assert '"pedido": 7' in capsys.readouterr().out
    # Lo que no es un id de mail, un PR de otro repo o una decisión que no existe frena antes de llamar.
    for malos in (["--correo", "a;b", "--pr", "1", "--decision", "no"],
                  ["--correo", "m-1", "--pr", "https://github.com/otro/repo/pull/5", "--decision", "no"],
                  ["--correo", "m-1", "--pr", "cero", "--decision", "no"],
                  ["--correo", "m-1", "--pr", "1", "--decision", "ok"]):
        with pytest.raises(SystemExit):
            modulo.main(["decidir-por-mail", *malos])
    assert len(pedidos) == 3


def test_las_decisiones_pendientes_traen_cuando_llegaron_y_hasta_donde_vio():
    modulo = _cargar_pedidos()
    modulo._pedir = lambda *a, **k: {"pedido": [
        {"id": 7, "titulo": "Un filtro", "pr": "https://github.com/x/y/pull/1", "decision": "a_produccion",
         "decision_at": "2026-12-22T10:00:00+00:00", "decision_llego": "2026-12-22T11:00:00+00:00",
         "decision_corte": "2026-12-22T02:05:00+00:00", "actualizado": "2026-12-22T11:30:00+00:00",
         "es_pedido_de_cambio": True, "estado": "para_ivan", "decision_pendiente": True}]}
    assert modulo.decisiones_pendientes() == [{"id": 7, "titulo": "Un filtro", "pr": "https://github.com/x/y/pull/1",
                                               "decision": "a_produccion", "decision_at": "2026-12-22T10:00:00+00:00",
                                               "decision_llego": "2026-12-22T11:00:00+00:00",
                                               "decision_corte": "2026-12-22T02:05:00+00:00"}]


# ---------------------------------------------------------------------------
# Resend (simulado)
# ---------------------------------------------------------------------------

CLAVE_RESEND = "re_prueba_123"


class ResendFalso:
    """Hace de Resend: los mails recibidos por id y la lista (del más nuevo al más viejo). Mira que llegue la clave
    del servidor."""

    def __init__(self):
        self.mails: dict[str, dict] = {}
        self.pedidos: list[str] = []
        self.codigo: int | None = None

    def agregar(self, mail: dict) -> "ResendFalso":
        self.mails[mail["id"]] = mail
        return self

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.pedidos.append(request.url.path)
        assert request.url.host == "api.resend.com"
        if request.headers.get("Authorization") != f"Bearer {CLAVE_RESEND}":
            return httpx.Response(401, json={"message": "API key is invalid"})
        if self.codigo:
            return httpx.Response(self.codigo, json={"message": "algo"})
        if request.url.path == "/emails/receiving":
            lista = sorted(self.mails.values(), key=lambda m: m["created_at"], reverse=True)
            return httpx.Response(200, json={"object": "list", "has_more": False, "data": [
                {k: m[k] for k in ("id", "from", "to", "subject", "created_at")} for m in lista]})
        m = re.fullmatch(r"/emails/receiving/([A-Za-z0-9-]+)", request.url.path)
        mail = self.mails.get(m.group(1)) if m else None
        return httpx.Response(200, json=mail) if mail else httpx.Response(404, json={"message": "Email not found"})


@pytest.fixture
def resend(monkeypatch):
    falso = ResendFalso()
    monkeypatch.setattr(dpc, "_transporte", httpx.MockTransport(falso))
    monkeypatch.setattr(dpc, "PAUSA_RESEND_S", 0)
    monkeypatch.setattr(dpc.settings, "RESEND_API_KEY", CLAVE_RESEND)
    monkeypatch.setattr(dpc.settings, "RESEND_RECIBIDOS_API_KEY", "")
    # La casilla de la que salen los mails del Escuadrón (la de la cita de un informe).
    monkeypatch.setattr(dpc.settings, "EMAIL_FROM", f"Core Tienda <{EQUIPO}>")
    return falso


def test_lo_que_contesta_resend(resend, monkeypatch):
    resend.agregar(_mail("m-1", texto=_informe(301)))
    assert asyncio.run(dpc.leer_de_resend("m-1"))["subject"].startswith("Re:")
    # Un id que la rutina acaba de leer y el servidor no encuentra: casi siempre, la clave de Render es de otra cuenta
    # de Resend. 503 (la rutina no lo marca) y qué cambiar (la revisión del 22/12/2026: era un 422 definitivo).
    with pytest.raises(dpc.NoSeAplica) as e:
        asyncio.run(dpc.leer_de_resend("no-esta"))
    assert e.value.codigo == 503 and "otra cuenta de Resend" in e.value.motivo and "RESEND_RECIBIDOS_API_KEY" in e.value.motivo
    resend.codigo = 500
    with pytest.raises(dpc.NoSeAplica) as e:
        asyncio.run(dpc.leer_de_resend("m-1"))
    assert e.value.codigo == 502
    with pytest.raises(dpc.NoSeAplica) as e:
        asyncio.run(dpc.listar_recibidos(AHORA))
    assert e.value.codigo == 502
    resend.codigo = None
    assert [m["id"] for m in asyncio.run(dpc.listar_recibidos(AHORA - timedelta(hours=1)))] == ["m-1"]
    assert asyncio.run(dpc.listar_recibidos(AHORA)) == []
    # Una clave que no deja leer lo recibido (una «sending access»), o ninguna: 503 y qué cargar en Render.
    monkeypatch.setattr(dpc.settings, "RESEND_RECIBIDOS_API_KEY", "re_solo_manda")
    with pytest.raises(dpc.NoSeAplica) as e:
        asyncio.run(dpc.leer_de_resend("m-1"))
    assert e.value.codigo == 503 and "RESEND_RECIBIDOS_API_KEY" in e.value.motivo
    monkeypatch.setattr(dpc.settings, "RESEND_RECIBIDOS_API_KEY", "")
    monkeypatch.setattr(dpc.settings, "RESEND_API_KEY", "  ")
    with pytest.raises(dpc.NoSeAplica) as e:
        asyncio.run(dpc.leer_de_resend("m-1"))
    assert e.value.codigo == 503 and e.value.motivo == dpc.SIN_CLAVE


# ---------------------------------------------------------------------------
# El circuito, con base
# ---------------------------------------------------------------------------

if URL:
    from sqlalchemy import func, select

    from app.models.audit_log import AuditLog
    from app.models.escuadron_archivo import EscuadronArchivo
    from app.models.notificacion import Notificacion
    from app.models.pizarra_escuadron import PizarraEscuadron
    from app.models.user import User
    from test_tablero_agencia_api import Cliente, _persona, correr

URL_DECIDIR = "/escuadron/pizarra/decision-por-mail"


def _desde_ahora(**kw):
    return {"desde": datetime.now(timezone.utc), **kw}


async def _equipo(d, monkeypatch, correos=None):
    """Ivan (superadmin, el de QUIEN_PUBLICA_ID), la cuenta de agente de las rutinas y Emi (admin). Las direcciones de
    Ivan son las de QUIEN_PUBLICA_CORREOS; por defecto, la de su cuenta."""
    ivan_u = await _persona(d, "Ivan Decide", permisos=("escuadron.oficina",))
    agente_u = await _persona(d, "Valentina Agente", permisos=("escuadron.contar",))
    emi_u = await _persona(d, "Emi Admin", permisos=("escuadron.oficina", "platform.admin"))
    async with d.Sesion() as s:
        (await s.get(User, ivan_u.id)).is_superuser = True
        (await s.get(User, agente_u.id)).clave_fija = True  # la cuenta de agente de las rutinas
        await s.commit()
    monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", ivan_u.id)
    monkeypatch.setattr(dpc.settings, "QUIEN_PUBLICA_CORREOS", ivan_u.email if correos is None else correos)
    return ivan_u, agente_u, emi_u


async def _mail_que_salio(d, agente_u, uuid_, pr=None, asunto="🌙 Redexpres sin trabas · 21/12",
                          hace=timedelta(hours=6), dominio=DOMINIO) -> str:
    """Un mail del Escuadrón que salió por la plataforma (/escuadron/correo/enviar): su AuditLog, con la huella de su
    Message-ID y el PR de su pie. Devuelve el Message-ID."""
    mid = f"<{uuid_}@{dominio}>"
    detalles = {"destinatarios": 2, "asunto": asunto, "adjuntos": 0, "proveedor": "smtp", "mid": dpc.huella(mid)}
    if pr is not None:
        detalles["pr"] = pr
    async with d.Sesion() as s:
        s.add(AuditLog(user_id=agente_u.id, action=dpc.CORREO_ENVIADO, resource="correo", resource_id=uuid_,
                       details=detalles, created_at=datetime.now(timezone.utc) - hace))
        await s.commit()
    return mid


async def _pedido_para_ivan(d, emi_u, pr, estado="para_ivan", titulo="Un filtro por local") -> int:
    async with d.Sesion() as s:
        f = await ep.pedir_cambio(s, "valentina", await s.get(User, emi_u.id), titulo, "Por local")
        f.estado, f.pr = estado, f"https://github.com/{REPO}/pull/{pr}"
        await s.commit()
        return f.id


@_con_base
def test_el_circuito_de_la_palabra_clave_de_ivan_por_mail(monkeypatch, resend):
    async def prueba(d):
        ivan_u, agente_u, emi_u = await _equipo(d, monkeypatch)
        ivan_mail = ivan_u.email
        agente = Cliente(d.http, agente_u)
        ivan = Cliente(d.http, ivan_u)
        pr_url = f"https://github.com/{REPO}/pull/301"
        pedido = await _pedido_para_ivan(d, emi_u, 301)

        # 1. Con tarjeta: Ivan contesta el mail «☀️ Pedido #N» con A PRODUCCIÓN (sin el mail en el AuditLog: lo nombra).
        resend.agregar(_mail("m-con-tarjeta", ivan_mail, _informe(301), asunto="Re: ☀️ Pedido · Un filtro",
                             **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-con-tarjeta", "decision": "a_produccion", "pr": 301})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["id"] == pedido and j["nueva"] and not j["tarjeta_nueva"]
        assert j["decision"] == "a_produccion" and j["decision_pendiente"] and j["estado"] == "para_ivan"
        assert j["decision_nota"].startswith("Ivan, por mail (")
        async with d.Sesion() as s:
            f = await s.get(PizarraEscuadron, pedido)
            # A nombre de Ivan, con la hora del mail; llegó recién; sin el mail del Escuadrón, el corte es su mail.
            assert f.decision_por_id == ivan_u.id and f.decision_hecha_at is None
            hace_10 = datetime.now(timezone.utc) - timedelta(minutes=10)
            assert abs((f.decision_at - hace_10).total_seconds()) < 60 and f.decision_corte_at == f.decision_at
            assert abs((f.decision_llego_at - datetime.now(timezone.utc)).total_seconds()) < 60
            # A quien lo pidió le llega a la campanita, como con el botón.
            avisos = (await s.execute(select(Notificacion.mensaje).where(
                Notificacion.user_id == emi_u.id, Notificacion.origen_ref == str(pedido)))).scalars().all()
            assert any("Ivan decidió «A producción»" in a and "por mail" in a for a in avisos)
            # Lo que queda para investigar (la revisión del 22/12/2026).
            detalles = (await s.execute(select(AuditLog.details).where(
                AuditLog.action == dpc.ACCION, AuditLog.resource_id == "m-con-tarjeta"))).scalar_one()
            assert detalles["message_id"] == "<m-con-tarjeta@mail.ivan.test>" and detalles["dmarc"] == "pass"
            assert detalles["remitente"] == ivan_mail and detalles["llego"] and detalles["cuando"]

        # El publicador la ve, como la del botón (pedidos.py decisiones_pendientes, con lo que lee la rutina).
        modulo = _cargar_pedidos()
        todo = (await agente.get("/escuadron/pizarra")).json()
        modulo._pedir = lambda *a, **k: todo
        suya = next(x for x in modulo.decisiones_pendientes() if x["id"] == pedido)
        assert suya["decision"] == "a_produccion" and suya["pr"] == pr_url and suya["decision_at"] == j["decision_at"]
        assert suya["decision_llego"] and suya["decision_corte"] == j["decision_at"]

        # 2. El mismo mail otra vez (la rutina lo volvió a leer): no se aplica de nuevo.
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-con-tarjeta", "decision": "a_produccion", "pr": 301})
        assert r.status_code == 200 and r.json()["nueva"] is False and r.json()["id"] == pedido
        assert r.json()["decision_at"] == j["decision_at"]
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-con-tarjeta", "decision": "no", "pr": 301})
        assert r.status_code == 422 and "ya se usó" in r.json()["detail"]
        async with d.Sesion() as s:
            veces = await s.scalar(select(func.count(AuditLog.id)).where(
                AuditLog.action == dpc.ACCION, AuditLog.resource_id == "m-con-tarjeta"))
            assert veces == 1
        assert resend.pedidos.count("/emails/receiving/m-con-tarjeta") == 1  # la segunda vez, ni lo lee

        # 3. Sin tarjeta (el informe de la noche, que salió por la plataforma): se arma una, ya decidida.
        async with d.Sesion() as s:
            s.add(EscuadronArchivo(clave="pr:302", tipo="pr", titulo="🌙 Redexpres sin trabas",
                                   url=f"https://github.com/{REPO}/pull/302", estado="abierto"))
            await s.commit()
        mid_302 = await _mail_que_salio(d, agente_u, "informe-302", 302)
        resend.agregar(_mail("m-noche", ivan_mail, _informe(302, "A pruebas"), cabeceras={"in-reply-to": mid_302},
                             **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-noche", "decision": "a_pruebas", "pr": 302})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["tarjeta_nueva"] and j["nueva"] and j["titulo"] == "🌙 Redexpres sin trabas"
        assert j["estado"] == "para_ivan" and j["decision"] == "a_pruebas" and j["decision_pendiente"]
        assert j["pr"] == f"https://github.com/{REPO}/pull/302" and j["es_pedido_de_cambio"]
        assert j["plan"] == ep.PLAN_DE_LA_NOCHE and "informe de la noche" in j["detalle"]
        async with d.Sesion() as s:
            nueva = await s.get(PizarraEscuadron, j["id"])
            assert nueva.lado == "pedido" and nueva.pedido_por_id == ivan_u.id and nueva.decision_por_id == ivan_u.id
        todo = (await agente.get("/escuadron/pizarra")).json()
        modulo._pedir = lambda *a, **k: todo
        assert j["id"] in {x["id"] for x in modulo.decisiones_pendientes()}
        # Sin título en la biblioteca, el del asunto del informe (sin «Re:»).
        mid_304 = await _mail_que_salio(d, agente_u, "informe-304", 304, asunto="🌙 Cenefas más claras")
        resend.agregar(_mail("m-noche-2", ivan_mail, _informe(304, "NO"), asunto="Re: RV: 🌙 Cenefas más claras",
                             cabeceras={"in-reply-to": mid_304}, **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-noche-2", "decision": "no", "pr": 304})
        assert r.status_code == 200 and r.json()["titulo"] == "🌙 Cenefas más claras", r.text

        # 4. Lo que no cierra: 422 con el porqué, y nada cambia (pero queda que no se aplicó).
        malos = [
            (_mail("m-de-emi", emi_u.email, _informe(301), **_desde_ahora()), 301, "a_produccion", "no es de Ivan"),
            (_mail("m-segunda-linea", ivan_mail, "Hola equipo\nA PRODUCCIÓN\n" + _informe(301, ""), **_desde_ahora()),
             301, "a_produccion", "no es una palabra clave sola"),
            (_mail("m-viejo", ivan_mail, _informe(301), hace=timedelta(days=4), **_desde_ahora()), 301, "a_produccion",
             "más de 3 días"),
            (_mail("m-otro-pr", ivan_mail, _informe(301), **_desde_ahora()), 999, "a_produccion",
             "no nombra el PR #999"),
            (_mail("m-sin-dmarc", ivan_mail, _informe(301), dmarc="fail", **_desde_ahora()), 301, "a_produccion",
             "DMARC"),
        ]
        for mail, pr, decision, motivo in malos:
            resend.agregar(mail)
            r = await agente.post(URL_DECIDIR, json={"correo_id": mail["id"], "decision": decision, "pr": pr})
            assert r.status_code == 422 and motivo in r.json()["detail"], (mail["id"], r.text)
        r = await agente.post(URL_DECIDIR, json={"correo_id": "no-esta-en-resend", "decision": "no", "pr": 301})
        assert r.status_code == 503 and "otra cuenta de Resend" in r.json()["detail"]
        async with d.Sesion() as s:
            f = await s.get(PizarraEscuadron, pedido)
            assert f.decision == "a_produccion" and f.decision_hecha_at is None
            # Los que no cerraron no quedan como aplicados: si Ivan lo arregla, no hay nada que destrabar.
            ids = [m["id"] for m, *_ in malos]
            assert not await s.scalar(select(func.count(AuditLog.id)).where(
                AuditLog.action == dpc.ACCION, AuditLog.resource_id.in_(ids)))
            # Pero queda que se intentó, con el motivo.
            rechazos = dict((await s.execute(select(AuditLog.resource_id, AuditLog.details).where(
                AuditLog.action == dpc.ACCION_RECHAZADA))).all())
            assert set(ids + ["no-esta-en-resend"]) <= set(rechazos)
            assert "no es de Ivan" in rechazos["m-de-emi"]["motivo"] and rechazos["m-otro-pr"]["pr"] == 999
            # Ni ninguna tarjeta del PR #999.
            assert not await s.scalar(select(func.count(PizarraEscuadron.id)).where(
                PizarraEscuadron.pr.like("%/pull/999")))

        # 5. Con el pedido: tiene que ser el de ese PR.
        resend.agregar(_mail("m-con-pedido", ivan_mail, _informe(302, "A PRUEBAS"), **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-con-pedido", "decision": "a_pruebas", "pr": 302,
                                                 "pedido_id": pedido})
        assert r.status_code == 422 and f"El pedido #{pedido} no es del PR #302" in r.json()["detail"]

        # 6. Ivan decidió después en la pizarra: vale lo del botón, no un mail de antes.
        r = await ivan.post(f"/escuadron/pizarra/{pedido}/decision", json={"decision": "no"})
        assert r.status_code == 200, r.text
        resend.mails.clear()
        resend.agregar(_mail("m-de-antes", ivan_mail, _informe(301, "A PRUEBAS"), hace=timedelta(minutes=30),
                             **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-de-antes", "decision": "a_pruebas", "pr": 301})
        assert r.status_code == 422 and "después de ese mail" in r.json()["detail"]
        async with d.Sesion() as s:
            assert (await s.get(PizarraEscuadron, pedido)).decision == "no"

        # 7. Un pedido que ya se publicó no se vuelve a decidir.
        async with d.Sesion() as s:
            (await s.get(PizarraEscuadron, pedido)).estado = "hecho"
            await s.commit()
        resend.agregar(_mail("m-tarde", ivan_mail, _informe(301), **_desde_ahora(hace=timedelta(minutes=1))))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-tarde", "decision": "a_produccion", "pr": 301})
        assert r.status_code == 422 and "ya está publicado" in r.json()["detail"]
    correr(prueba)


@_con_base
def test_la_respuesta_al_mail_del_escuadron_se_reconoce_por_in_reply_to(monkeypatch, resend):
    """El informe salió por la plataforma (/escuadron/correo/enviar): su AuditLog guarda la huella de su Message-ID y
    el PR de su pie. Ivan le contesta solo «A PRODUCCIÓN» (Gmail no siempre cita): el In-Reply-To dice de qué informe
    es. Y lo que vio es ese informe: el corte es cuando salió."""
    async def prueba(d):
        # Ivan escribe desde otra dirección (la de su trabajo): la que está en QUIEN_PUBLICA_CORREOS.
        ivan_u, agente_u, _ = await _equipo(d, monkeypatch, correos=" otra.de.ivan@ejemplo.test , ")
        mid = await _mail_que_salio(d, agente_u, "informe-303", 303, asunto="🌙 Algo", hace=timedelta(hours=8))
        sin_pr = await _mail_que_salio(d, agente_u, "informe-sin-pr", None, asunto="Hola")
        agente = Cliente(d.http, agente_u)
        cabeceras = {"in-reply-to": mid, "references": mid}
        resend.agregar(_mail("m-1", "Otra.De.Ivan@Ejemplo.Test", "A PRODUCCIÓN\n", cabeceras=cabeceras,
                             asunto="Re: 🌙 Algo", **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-1", "decision": "a_produccion", "pr": 304})
        assert r.status_code == 422 and "responde al informe del PR #303, no al #304" in r.json()["detail"]
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-1", "decision": "a_produccion", "pr": 303})
        assert r.status_code == 200 and r.json()["tarjeta_nueva"] and r.json()["titulo"] == "🌙 Algo", r.text
        # El corte: cuando salió el informe (hace 8 horas), con su margen; no la hora de la respuesta.
        corte = datetime.fromisoformat(r.json()["decision_corte"])
        esperado = datetime.now(timezone.utc) - timedelta(hours=8) + dpc.MARGEN_CORTE
        assert abs((corte - esperado).total_seconds()) < 60
        assert datetime.fromisoformat(r.json()["decision_at"]) > corte
        # Lo de la dirección de su cuenta en la base ya no alcanza (la revisión del 22/12/2026: un superadmin la puede
        # cambiar): solo las de QUIEN_PUBLICA_CORREOS.
        resend.agregar(_mail("m-cuenta", ivan_u.email, "A PRODUCCIÓN\n", cabeceras=cabeceras, **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-cuenta", "decision": "a_produccion", "pr": 303})
        assert r.status_code == 422 and "no es de Ivan" in r.json()["detail"]
        # Si responde a un mail del Escuadrón sin PR en el pie y no nombra ninguno, no se sabe de cuál habla.
        resend.agregar(_mail("m-2", "otra.de.ivan@ejemplo.test", "A PRODUCCIÓN\n", cabeceras={"in-reply-to": sin_pr},
                             **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-2", "decision": "a_produccion", "pr": 303})
        assert r.status_code == 422 and "no nombra el PR #303" in r.json()["detail"], r.text
        # Sin QUIEN_PUBLICA_CORREOS, ningún mail decide: 503 y qué cargar.
        monkeypatch.setattr(dpc.settings, "QUIEN_PUBLICA_CORREOS", "")
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-2", "decision": "a_produccion", "pr": 303})
        assert r.status_code == 503 and "QUIEN_PUBLICA_CORREOS" in r.json()["detail"]
        # La cuenta de quien publica tiene que estar activa: si no, no se decide a su nombre.
        monkeypatch.setattr(dpc.settings, "QUIEN_PUBLICA_CORREOS", "otra.de.ivan@ejemplo.test")
        async with d.Sesion() as s:
            (await s.get(User, ivan_u.id)).is_active = False
            await s.commit()
        resend.agregar(_mail("m-3", "otra.de.ivan@ejemplo.test", "A PRODUCCIÓN\n", cabeceras=cabeceras,
                             **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-3", "decision": "a_produccion", "pr": 303})
        assert r.status_code == 503 and "QUIEN_PUBLICA_ID" in r.json()["detail"]
    correr(prueba)


@_con_base
def test_un_mail_de_ivan_reentregado_no_vuelve_a_decidir(monkeypatch, resend):
    """La revisión del 22/12/2026: Ivan manda «A PRODUCCIÓN»; el publicador no lo publica porque el PR cambió; Ivan
    toca «No». Alguien que tiene el mail crudo lo vuelve a entregar tal cual (otro id de Resend, la fecha de hoy, el
    mismo Message-ID y la misma Date, el DKIM bien): antes pisaba el «No» con una hora posterior al commit nuevo."""
    async def prueba(d):
        ivan_u, agente_u, emi_u = await _equipo(d, monkeypatch)
        agente = Cliente(d.http, agente_u)
        ivan = Cliente(d.http, ivan_u)
        pedido = await _pedido_para_ivan(d, emi_u, 301)
        ahora = datetime.now(timezone.utc)
        original = _mail("m-original", ivan_u.email, _informe(301), desde=ahora, hace=timedelta(hours=6),
                         fecha=ahora - timedelta(hours=6, minutes=1), message_id="<CAOriginal123@mail.gmail.test>")
        resend.agregar(original)
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-original", "decision": "a_produccion", "pr": 301})
        assert r.status_code == 200, r.text
        primera = r.json()["decision_at"]
        async with d.Sesion() as s:
            await ep.cambiar(s, pedido, decision_resultado="no_se_pudo", decision_nota="cambió", decision_at=primera)
            await s.commit()
        r = await ivan.post(f"/escuadron/pizarra/{pedido}/decision", json={"decision": "no"})
        assert r.status_code == 200, r.text
        replay = dict(original, id="m-replay", created_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
        resend.mails.clear()
        resend.agregar(replay)
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-replay", "decision": "a_produccion", "pr": 301})
        assert r.status_code == 422 and "mismo Message-ID" in r.json()["detail"], r.text
        async with d.Sesion() as s:
            f = await s.get(PizarraEscuadron, pedido)
            assert f.decision == "no" and f.decision_por_id == ivan_u.id
            assert await s.scalar(select(func.count(AuditLog.id)).where(AuditLog.action == dpc.ACCION)) == 1
        # Uno que nunca decidió pero es viejo (Date de octubre), tampoco, aunque Resend diga que llegó hoy.
        viejo = _mail("m-octubre", ivan_u.email, _informe(301), **_desde_ahora(),
                      fecha=datetime(2026, 10, 19, 12, 0, tzinfo=timezone.utc), message_id="<CAOctubre@mail.gmail.test>")
        resend.agregar(viejo)
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-octubre", "decision": "a_produccion", "pr": 301})
        assert r.status_code == 422 and "es del 19/10" in r.json()["detail"]
    correr(prueba)


@_con_base
def test_la_respuesta_a_otra_persona_no_es_la_del_informe(monkeypatch, resend):
    """La revisión del 22/12/2026: un tercero del hilo manda un mail con el uuid del informe en su Message-ID (con otro
    dominio, o el mismo) e Ivan le contesta «No» a otra pregunta."""
    async def prueba(d):
        ivan_u, agente_u, _ = await _equipo(d, monkeypatch)
        mid = await _mail_que_salio(d, agente_u, "1b2c3d4e-informe", 303, asunto="🌙 Algo")
        agente = Cliente(d.http, agente_u)
        texto = ("No\n\nEl lun, 21 dic 2026 a las 10:00, Tercero <tercero@otro.test> escribió:\n"
                 "> ¿Nos vemos mañana a las 9? Lo del PR #303 lo vemos ahí.\n")
        # Con otro dominio: no es el informe, y un «No» suelto no cierra nada.
        resend.agregar(_mail("m-tercero", ivan_u.email, texto, asunto="Re: reunión",
                             cabeceras={"in-reply-to": "<1b2c3d4e-informe@otro.test>"}, **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-tercero", "decision": "no", "pr": 303})
        assert r.status_code == 422 and "«NO» cierra el PR" in r.json()["detail"], r.text
        # Con el Message-ID entero copiado: lo citado es de otra persona, no del Escuadrón.
        resend.agregar(_mail("m-tercero-2", ivan_u.email, texto, asunto="Re: reunión", cabeceras={"in-reply-to": mid},
                             **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-tercero-2", "decision": "no", "pr": 303})
        assert r.status_code == 422 and "el mail de otra persona" in r.json()["detail"], r.text
        # Contestando el informe de verdad (lo citado es del Escuadrón), sí.
        resend.agregar(_mail("m-informe", ivan_u.email, _informe(303, "NO"), cabeceras={"in-reply-to": mid},
                             **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-informe", "decision": "no", "pr": 303})
        assert r.status_code == 200 and r.json()["decision"] == "no" and r.json()["tarjeta_nueva"], r.text
    correr(prueba)


@_con_base
def test_un_pr_que_el_escuadron_no_mando_o_que_se_reemplazo_no_arma_tarjeta(monkeypatch, resend):
    """La revisión del 22/12/2026: si la tarjeta de un pedido pasa a otro PR (#400 → #401), la decisión queda sin
    efecto; un mail de antes sobre el #400 no encontraba tarjeta y armaba una nueva, y el publicador publicaba el PR
    viejo. Tampoco se arma una para un PR que el Escuadrón nunca mandó por mail."""
    async def prueba(d):
        ivan_u, agente_u, emi_u = await _equipo(d, monkeypatch)
        agente = Cliente(d.http, agente_u)
        pedido = await _pedido_para_ivan(d, emi_u, 400, estado="en_curso")
        mid = await _mail_que_salio(d, agente_u, "pedido-400", 400, asunto=f"☀️ Pedido #{pedido} · Un filtro",
                                    hace=timedelta(hours=2))
        resend.agregar(_mail("m-400", ivan_u.email, _informe(400), cabeceras={"in-reply-to": mid},
                             **_desde_ahora(hace=timedelta(hours=1))))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-400", "decision": "a_produccion", "pr": 400})
        assert r.status_code == 422 and "construyendo" in r.json()["detail"], r.text
        # El Escuadrón lo rehace en otro PR (#401): la tarjeta pasa al #401 y el #400 queda anotado.
        async with d.Sesion() as s:
            await ep.cambiar(s, pedido, pr=f"https://github.com/{REPO}/pull/401", estado="para_ivan")
            await s.commit()
            assert await s.scalar(select(func.count(AuditLog.id)).where(
                AuditLog.action == ep.PR_REEMPLAZADO,
                AuditLog.resource_id == f"https://github.com/{REPO}/pull/400".lower()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-400", "decision": "a_produccion", "pr": 400})
        assert r.status_code == 422 and "pasó a otro PR" in r.json()["detail"], r.text
        # Aunque no hubiera quedado anotado (una tarjeta de antes de este cambio), el asunto dice de qué pedido era.
        async with d.Sesion() as s:
            for fila in (await s.execute(select(AuditLog).where(AuditLog.action == ep.PR_REEMPLAZADO))).scalars():
                await s.delete(fila)
            await s.commit()
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-400", "decision": "a_produccion", "pr": 400})
        assert r.status_code == 422 and f"pedido #{pedido}, que ahora es el PR #401" in r.json()["detail"], r.text
        # Un PR que el Escuadrón nunca mandó por mail, sin tarjeta: no se arma.
        resend.agregar(_mail("m-500", ivan_u.email, "A PRODUCCIÓN\n\n> Mirá el PR #500", **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-500", "decision": "a_produccion", "pr": 500})
        assert r.status_code == 422 and "no lo mandó por mail" in r.json()["detail"], r.text
        async with d.Sesion() as s:
            assert not await s.scalar(select(func.count(PizarraEscuadron.id)).where(
                PizarraEscuadron.pr.like("%/pull/400") | PizarraEscuadron.pr.like("%/pull/500")))
    correr(prueba)


@_con_base
def test_un_pr_que_no_es_de_la_noche_no_dice_que_lo_hizo_la_noche(monkeypatch, resend):
    """La revisión del 22/12/2026: el soporte del scrapeo manda sus PR con el mismo pie."""
    async def prueba(d):
        ivan_u, agente_u, _ = await _equipo(d, monkeypatch)
        agente = Cliente(d.http, agente_u)
        mid = await _mail_que_salio(d, agente_u, "soporte-410", 410, asunto="🔧 Disco vuelve a salir completa")
        resend.agregar(_mail("m-410", ivan_u.email, _informe(410, "A PRUEBAS"),
                             asunto="Re: 🔧 Disco vuelve a salir completa", cabeceras={"in-reply-to": mid},
                             **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-410", "decision": "a_pruebas", "pr": 410})
        assert r.status_code == 200, r.text
        j = r.json()
        assert j["plan"] == ep.PLAN_DEL_ESCUADRON and "noche" not in j["plan"] + j["detalle"]
        assert "«🔧 Disco vuelve a salir completa»" in j["detalle"]
    correr(prueba)


@_con_base
def test_si_ivan_escribio_otra_palabra_despues_vale_la_mas_nueva(monkeypatch, resend):
    """La revisión del 22/12/2026: la rutina elige qué mail pasa. Podía pasar el «A PRODUCCIÓN» de las 9 y no el «NO»
    de las 9:30 del mismo hilo."""
    async def prueba(d):
        ivan_u, agente_u, _ = await _equipo(d, monkeypatch)
        agente = Cliente(d.http, agente_u)
        mid = await _mail_que_salio(d, agente_u, "informe-320", 320, hace=timedelta(hours=10))
        ahora = datetime.now(timezone.utc)
        resend.agregar(_mail("m-9", ivan_u.email, _informe(320), cabeceras={"in-reply-to": mid}, desde=ahora,
                             hace=timedelta(minutes=60)))
        resend.agregar(_mail("m-930", ivan_u.email, _informe(320, "NO"), cabeceras={"in-reply-to": mid}, desde=ahora,
                             hace=timedelta(minutes=30)))
        # Otro mail suyo más nuevo, de otra cosa (otro asunto, sin PR): no cuenta.
        resend.agregar(_mail("m-otra-cosa", ivan_u.email, "A PRUEBAS\n\nlo de las cenefas", asunto="Cenefas",
                             desde=ahora, hace=timedelta(minutes=5)))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-9", "decision": "a_produccion", "pr": 320})
        assert r.status_code == 422 and "escribió después «No»" in r.json()["detail"] and "m-930" in r.json()["detail"]
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-930", "decision": "no", "pr": 320})
        assert r.status_code == 200 and r.json()["decision"] == "no", r.text
        # Si lo más nuevo dice lo mismo, no molesta.
        resend.agregar(_mail("m-940", ivan_u.email, _informe(320, "No"), cabeceras={"in-reply-to": mid}, desde=ahora,
                             hace=timedelta(minutes=20)))
        resend.agregar(_mail("m-935", ivan_u.email, _informe(320, "NO"), cabeceras={"in-reply-to": mid}, desde=ahora,
                             hace=timedelta(minutes=25)))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-935", "decision": "no", "pr": 320})
        assert r.status_code == 200, r.text
    correr(prueba)


@_con_base
def test_lo_que_cuenta_el_publicador_dice_que_vino_del_mail(monkeypatch, resend):
    """La revisión del 22/12/2026: «Ivan, por mail (fecha)» se pisaba con la nota del publicador y no se veía nunca."""
    async def prueba(d):
        ivan_u, agente_u, emi_u = await _equipo(d, monkeypatch)
        agente = Cliente(d.http, agente_u)
        pedido = await _pedido_para_ivan(d, emi_u, 330)
        resend.agregar(_mail("m-330", ivan_u.email, _informe(330), **_desde_ahora()))
        r = await agente.post(URL_DECIDIR, json={"correo_id": "m-330", "decision": "a_produccion", "pr": 330})
        assert r.status_code == 200, r.text
        async with d.Sesion() as s:
            await ep.cambiar(s, pedido, decision_resultado="hecha", decision_nota="Publicado: ya está en la plataforma.",
                             estado="hecho", decision_at=r.json()["decision_at"])
            await s.commit()
            f = await s.get(PizarraEscuadron, pedido)
            assert f.decision_nota.startswith("Publicado: ya está en la plataforma. · Ivan, por mail (")
            avisos = (await s.execute(select(Notificacion.mensaje).where(
                Notificacion.user_id == ivan_u.id, Notificacion.origen_ref == str(pedido)))).scalars().all()
            assert any("Publicado" in a and "Ivan, por mail (" in a for a in avisos)
    correr(prueba)
