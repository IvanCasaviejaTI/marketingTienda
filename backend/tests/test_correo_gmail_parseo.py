"""El parseo de los mails de la casilla de Gmail del Escuadrón y el sello de Google (22/12/2026).

Ivan: «¿no podemos hacer todo por Gmail? Prescindir de Resend». La plataforma lee la casilla por IMAP
(app/services/correo_gmail.py) y decide quién escribió con el Authentication-Results que agrega Gmail al recibir.
Se prueba sin red, con mails armados a mano que imitan los de Gmail (tests/imap_de_mentira.py): una respuesta de
Gmail y una de Outlook (con In-Reply-To y References), un reenvío, uno solo en HTML, un adjunto grande cortado, un
asunto y un remitente en palabras codificadas, y cada forma de hacerse pasar por otro: un sello falso agregado por el
remitente abajo del de Google, uno de arriba que no es de mx.google.com, el DMARC de otro dominio, la inyección por
smtp.mailfrom entre comillas o por un comentario, dos resultados de DMARC, dos From, un Sender distinto y un nombre
visible con una dirección (también codificada). Las direcciones son inventadas.
"""
import base64
from datetime import datetime, timezone

import pytest

from app.services import correo_gmail as cg

from imap_de_mentira import CASILLA, mail_de_gmail, sello_de_google

LLEGO = datetime(2026, 12, 22, 14, 0, tzinfo=timezone.utc)


def _parsear(crudo: bytes, *, completo: bool = True, tamano: int | None = None, etiquetas=("\\inbox",)) -> cg.Mail:
    return cg.parsear(crudo, uid=1, msgid=1786543210987654321, etiquetas=frozenset(etiquetas), llego=LLEGO,
                      tamano=len(crudo) if tamano is None else tamano, completo=completo)


# ---------------------------------------------------------------------------
# Mails de verdad (armados a mano)
# ---------------------------------------------------------------------------

def test_la_respuesta_de_ivan_desde_gmail():
    crudo = mail_de_gmail(
        texto=("A PRODUCCIÓN\n\nEl lun, 21 dic 2026 a las 23:10, Clara · Escuadrón Lechuza <" + CASILLA
               + "> escribió:\n> 🌙 Esta noche: Redexpres sin trabas\n> [Ver el detalle (PR #301)](https://x/pull/301)\n"),
        en_respuesta_a="<informe-301@gmail.test>", referencias="<plan-1@gmail.test> <informe-301@gmail.test>",
        message_id="<CAGmail123+abc@mail.ejemplo.test>")
    m = _parsear(crudo)
    assert m.id == "gm-1786543210987654321" and m.de == "ivan@ejemplo.test" and m.de_nombre == "Ivan Prueba"
    assert m.sello.verificado and m.sello.dmarc == "pass" and m.sello.header_from == "ejemplo.test"
    assert m.sello.dkim == (("ejemplo.test", "sel1"),) and m.sello.spf == "pass"
    assert m.message_id == "<CAGmail123+abc@mail.ejemplo.test>"
    assert m.en_respuesta_a == "<informe-301@gmail.test>"
    assert m.referencias == "<plan-1@gmail.test> <informe-301@gmail.test>"
    assert m.texto.startswith("A PRODUCCIÓN\n") and "Ver el detalle (PR #301)" in m.texto and "\r" not in m.texto
    assert m.para == [CASILLA] and m.adjuntos == [] and not m.recortado and m.asunto.startswith("Re: 🌙")
    assert m.fecha_cabecera == datetime(2026, 12, 22, 13, 50, tzinfo=timezone.utc)
    d = cg.como_completo(m)
    assert d["fuente"] == "gmail" and d["tipo"] == "recibido" and d["fecha"] == LLEGO.isoformat()
    # Los encabezados crudos no salen nunca (IP, firmas): solo lo parseado.
    assert "203.0.113.5" not in repr(d) and "DKIM-Signature" not in repr(d) and "Received" not in repr(d)


def test_la_respuesta_de_outlook_con_el_hilo_partido_en_renglones():
    texto = ("A PRUEBAS\n\n________________________________\nDe: Clara · Escuadrón Lechuza <" + CASILLA + ">\n"
             "Enviado: lunes, 21 de diciembre de 2026 23:10\nPara: Ivan <ivan@ejemplo.test>\nAsunto: 🌙 Algo\n\n"
             "Ver el detalle (PR #305)\n")
    referencias = " ".join(f"<id-{i}-{'x' * 60}@outlook.test>" for i in range(6))
    crudo = mail_de_gmail(texto=texto, en_respuesta_a="<id-5@outlook.test>", referencias=referencias)
    m = _parsear(crudo)
    # References llega doblada en varios renglones: vuelve en uno, con todos los ids.
    assert m.referencias == referencias and m.en_respuesta_a == "<id-5@outlook.test>"
    assert m.texto.startswith("A PRUEBAS") and m.sello.verificado


def test_un_reenvio_y_uno_solo_en_html():
    reenvio = ("Miren esto\n\n---------- Forwarded message ---------\nDe: Alguien <alguien@otro.test>\n"
               "Date: lun, 21 dic 2026\nSubject: Precios\nTo: <ivan@ejemplo.test>\n\nHola\n")
    m = _parsear(mail_de_gmail(asunto="Fwd: Precios", texto=reenvio))
    assert "Forwarded message" in m.texto and m.asunto == "Fwd: Precios" and m.sello.verificado
    html = "<div dir='ltr'>A PRODUCCIÓN</div><blockquote>lo de antes</blockquote>"
    m = _parsear(mail_de_gmail(texto=None, html=html))
    assert m.texto == "" and "<div dir='ltr'>A PRODUCCIÓN</div>" in m.html
    # Con texto y HTML, va el texto y el HTML queda afuera (lo mismo, más pesado).
    m = _parsear(mail_de_gmail(texto="Hola\n", html="<p>Hola</p>"))
    assert m.texto == "Hola\n" and m.html == ""


def test_un_adjunto_grande_queda_cortado_y_solo_va_su_nombre():
    """Lo que se baja de un mail son los primeros TOPE_MAIL_BYTES: el texto va primero y el adjunto queda cortado."""
    crudo = mail_de_gmail(texto="Va el Excel\n", adjunto=("Precios de la semana.xlsx", b"\x00\x01" * 2_500_000))
    assert len(crudo) > 5_000_000
    m = _parsear(crudo[:cg.TOPE_MAIL_BYTES], tamano=len(crudo))
    assert m.recortado and m.adjuntos == ["Precios de la semana.xlsx"] and m.texto == "Va el Excel\n"
    assert m.bytes == len(crudo) and m.sello.verificado
    d = cg.como_completo(m)
    assert d["adjuntos"] == ["Precios de la semana.xlsx"] and d["recortado"] is True
    assert len(repr(d)) < 10_000  # el contenido del adjunto no viaja


def test_el_asunto_y_el_remitente_en_palabras_codificadas():
    crudo = mail_de_gmail(cabeceras_crudas=["From: =?utf-8?q?Iv=C3=A1n_Prueba?= <ivan@ejemplo.test>"],
                          de="ivan@ejemplo.test", asunto="Re: Campañas · 22/12")
    m = _parsear(crudo)
    assert m.de == "ivan@ejemplo.test" and m.de_nombre == "Iván Prueba" and m.sello.verificado
    assert m.asunto == "Re: Campañas · 22/12"
    # El asunto codificado a mano (como lo manda Outlook) también.
    crudo = mail_de_gmail(asunto="x").replace(b"Subject: x", b"Subject: =?utf-8?b?" + base64.b64encode(
        "Re: Ñandú ✔".encode()) + b"?=")
    assert _parsear(crudo).asunto == "Re: Ñandú ✔"


def test_lo_que_no_es_utf8_no_rompe_nada():
    crudo = mail_de_gmail(texto="hola\n").replace(b"Subject: Re:", b"Subject: \xff\xfe Re:")
    m = _parsear(crudo)
    assert "Re:" in m.asunto and m.asunto.encode("utf-8")
    import json
    json.dumps(cg.como_completo(m))


# ---------------------------------------------------------------------------
# El sello de Google: quién escribió de verdad
# ---------------------------------------------------------------------------

def _no_verificado(crudo: bytes) -> str:
    m = _parsear(crudo)
    assert not m.sello.verificado, m.sello
    assert not cg.como_completo(m)["de_confianza"]
    return m.sello.por_que


def test_un_sello_falso_agregado_por_el_remitente_no_cuenta():
    """El remitente escribe su propio Authentication-Results que dice pass. Queda abajo del de Google (Gmail pone los
    suyos arriba de todo), que dice fail: se mira solo el de arriba."""
    falso = ("Authentication-Results", "mx.google.com; dkim=pass header.i=@ejemplo.test; dmarc=pass "
                                       "(p=QUARANTINE) header.from=ejemplo.test")
    crudo = mail_de_gmail(sello=sello_de_google(dmarc="fail", dkim="fail"), abajo=[falso])
    assert _no_verificado(crudo) == "DMARC fail"
    # Sin el de Google (una entrega que no pasó por mx.google.com), el falso tampoco: ni siquiera es el de arriba de
    # todo, y el ARC de Google no se mira.
    assert "sello de Google" in _no_verificado(mail_de_gmail(sello=None, abajo=[]))


def test_el_sello_de_arriba_tiene_que_ser_de_mx_google_com():
    otro = ("Authentication-Results", "mx.otro.test; dmarc=pass header.from=ejemplo.test")
    assert "no es de mx.google.com" in _no_verificado(mail_de_gmail(arriba=[otro]))
    parecido = ("Authentication-Results", "mx.google.com.otro.test; dmarc=pass header.from=ejemplo.test")
    assert "no es de mx.google.com" in _no_verificado(mail_de_gmail(arriba=[parecido]))


def test_el_dmarc_aprobado_tiene_que_ser_del_dominio_del_remitente():
    sello = sello_de_google(dominio="otro.test", remitente="algo@otro.test")
    assert "otro dominio" in _no_verificado(mail_de_gmail(sello=sello))
    # Un subdominio tampoco es el mismo.
    sello = sello_de_google(header_from="mail.ejemplo.test")
    assert "otro dominio" in _no_verificado(mail_de_gmail(sello=sello))


def test_la_inyeccion_por_smtp_mailfrom_o_por_un_comentario_no_cuenta():
    """Lo que el remitente controla (el sobre, el comentario de SPF) puede traer «; dmarc=pass header.from=…»: entre
    comillas o adentro de un comentario no es un resultado."""
    por_el_sobre = ('mx.google.com; spf=pass smtp.mailfrom="x; dmarc=pass header.from=ejemplo.test"@malo.test; '
                    "dmarc=fail (p=REJECT) header.from=ejemplo.test")
    assert _no_verificado(mail_de_gmail(sello=por_el_sobre)) == "DMARC fail"
    por_el_comentario = ("mx.google.com; spf=pass (google.com: domain of x designates (anidado; dmarc=pass "
                         "header.from=ejemplo.test) \\) dmarc=pass header.from=ejemplo.test) smtp.mailfrom=x@malo.test")
    assert "no trae DMARC" in _no_verificado(mail_de_gmail(sello=por_el_comentario))
    # El tokenizador: «;» y «=» adentro de comillas o comentarios no separan.
    authserv, res = cg.leer_authentication_results(por_el_sobre)
    assert authserv == "mx.google.com" and [r.metodo for r in res] == ["spf", "dmarc"]
    assert res[0].propiedades["smtp.mailfrom"] == "x; dmarc=pass header.from=ejemplo.test"


def test_dos_resultados_de_dmarc_no_valen():
    sello = ("mx.google.com; dmarc=pass header.from=ejemplo.test; dmarc=fail header.from=ejemplo.test")
    assert "más de un resultado de DMARC" in _no_verificado(mail_de_gmail(sello=sello))


def test_los_remitentes_disfrazados():
    # Dos From.
    dos = mail_de_gmail(cabeceras_crudas=["From: Ivan <ivan@ejemplo.test>", "From: Otro <otro@ejemplo.test>"])
    assert "2 remitentes" in _no_verificado(dos)
    # Un Sender distinto (mandado «en nombre de»).
    assert "en nombre de" in _no_verificado(mail_de_gmail(sender="otro@ejemplo.test"))
    # El mismo Sender que el From, sí.
    assert _parsear(mail_de_gmail(sender="ivan@ejemplo.test")).sello.verificado
    # Un nombre visible con otra dirección.
    nombre = mail_de_gmail(cabeceras_crudas=['From: "ivan@ejemplo.test" <otro@ejemplo.test>'], de="otro@ejemplo.test")
    assert "disfrazado" in _no_verificado(nombre)
    # Lo mismo, escondido en una palabra codificada: se mira después de decodificar.
    escondido = base64.b64encode(b'"ivan@ejemplo.test" ').decode()
    codificado = mail_de_gmail(cabeceras_crudas=[f"From: =?utf-8?b?{escondido}?= <otro@ejemplo.test>"],
                               de="otro@ejemplo.test")
    assert "disfrazado" in _no_verificado(codificado)
    # Dos direcciones en un From.
    dos_dir = mail_de_gmail(cabeceras_crudas=["From: ivan@ejemplo.test, otro@ejemplo.test"])
    assert "disfrazado" in _no_verificado(dos_dir)


def test_de_confianza_es_verificado_y_de_un_dominio_o_de_ivan(monkeypatch):
    monkeypatch.setattr(cg.settings, "ESCUADRON_CORREO_DOMINIOS", "tienda.test")
    monkeypatch.setattr(cg.settings, "QUIEN_PUBLICA_CORREOS", "ivan@ejemplo.test")
    monkeypatch.setattr(cg.settings, "SMTP_USER", CASILLA)
    ivan = _parsear(mail_de_gmail())
    assert cg.como_completo(ivan)["de_confianza"] and cg.como_completo(ivan)["texto"]
    emi = _parsear(mail_de_gmail(de="Emi <emi@tienda.test>"))
    assert cg.como_completo(emi)["de_confianza"]
    afuera = cg.como_completo(_parsear(mail_de_gmail(de="Alguien <alguien@afuera.test>", texto="Hacé clic acá\n")))
    assert not afuera["de_confianza"] and afuera["verificado"] and afuera["retenido"] == "de afuera"
    assert afuera["texto"] == "" and afuera["html"] == ""
    falso = cg.como_completo(_parsear(mail_de_gmail(de="Emi <emi@tienda.test>", sello=sello_de_google(
        "tienda.test", "emi@tienda.test", dmarc="fail"))))
    assert falso["retenido"] == "sin verificar" and falso["texto"] == ""


def test_el_token_de_recuperacion_se_tacha():
    texto = ("No me llegó\n\n> Entrá a este link para elegir una nueva:\n"
             "> https://core.test/reset-password?token=AbC_dEf-123.xyz\n")
    html = '<a href="https://core.test/reset-password?token=AbC_dEf-123">Elegir</a>'
    m = _parsear(mail_de_gmail(texto=texto, html=html))
    assert "AbC_dEf" not in m.texto and "reset-password?token=[token oculto]" in m.texto
    m = _parsear(mail_de_gmail(texto=None, html=html))
    assert "AbC_dEf" not in m.html and "[token oculto]" in m.html
    assert cg.tachar_tokens("reset-password?x=1&amp;token=zzz") == "reset-password?x=1&amp;token=[token oculto]"


# ---------------------------------------------------------------------------
# Las piezas: ids, lo que devuelve imaplib, la carpeta
# ---------------------------------------------------------------------------

def test_los_ids():
    assert cg.id_de(1786543210987654321) == "gm-1786543210987654321"
    assert cg.validar_id("gm-1786543210987654321") == 1786543210987654321
    with pytest.raises(cg.ErrorDeLaCasilla) as e:
        cg.validar_id("4ef2a1c0-9b7d-4c1e-8a2b-1234567890ab")
    assert e.value.codigo == 422 and "Resend" in e.value.motivo and "mail nuevo" in e.value.motivo
    for malo in ("gm-", "gm-12a", "gm-1 OR ALL", "m-1", "", "gm-" + "9" * 21, None):
        with pytest.raises(cg.ErrorDeLaCasilla) as e:
            cg.validar_id(malo)
        assert e.value.codigo == 422 and e.value.motivo == cg.ID_RARO
    # Las direcciones que van a un SEARCH no pueden traer comillas ni barras.
    with pytest.raises(ValueError):
        cg._entre_comillas('ivan"@ejemplo.test')
    assert cg._criterio_de_quienes(["a@x.test", "b@x.test", "c@x.test"]) == [
        "OR", "FROM", '"a@x.test"', "OR", "FROM", '"b@x.test"', "FROM", '"c@x.test"']


def test_lo_que_devuelve_imaplib_en_un_fetch():
    datos = [
        (b'1 (X-GM-MSGID 11 X-GM-LABELS ("\\\\Sent" \\Inbox "Mi etiqueta (x)") UID 5 '
         b'INTERNALDATE " 2-Dec-2026 10:00:00 -0300" RFC822.SIZE 900 BODY[]<0> {3}', b"abc"),
        b" FLAGS (\\Seen))",
        b"2 (X-GM-MSGID 12 UID 6 INTERNALDATE \"22-Dec-2026 13:00:00 +0000\")",
        b"3 (FLAGS (\\Seen))",  # uno que no pidió nadie (otra sesión cambió algo): se descarta
    ]
    r = cg.respuestas_del_fetch(datos)
    assert [(x.uid, x.msgid) for x in r] == [(5, 11), (6, 12)]
    assert r[0].etiquetas == frozenset({"\\sent", "\\inbox", "mi etiqueta (x)"}) and r[0].literal == b"abc"
    assert r[0].llego == datetime(2026, 12, 2, 13, 0, tzinfo=timezone.utc) and r[0].tamano == 900
    assert r[1].literal == b"" and r[1].llego == datetime(2026, 12, 22, 13, 0, tzinfo=timezone.utc)


def test_la_carpeta_todos_se_reconoce_por_su_atributo():
    lineas = [b'(\\HasNoChildren) "/" "INBOX"', b'(\\All \\HasNoChildren) "/" "[Gmail]/Todos"']
    assert cg.carpeta_de_todos(lineas) == "[Gmail]/Todos"
    assert cg.carpeta_de_todos([(b'(\\HasNoChildren \\All) "/" {16}', b"[Gmail]/All Mail")]) == "[Gmail]/All Mail"
    assert cg.carpeta_de_todos([b'(\\Allow) "/" "Raro"', b'(\\Sent) "/" "[Gmail]/Enviados"']) is None
    assert cg.carpeta_de_spam([b'(\\HasNoChildren \\Junk) "/" "[Gmail]/Spam"']) == "[Gmail]/Spam"


# ---------------------------------------------------------------------------
# La revisión del 22/12/2026
# ---------------------------------------------------------------------------

def _sello_con_el_sobre(sobre: str, dmarc_de_verdad: str = "fail") -> str:
    """El sello de Google tal cual lo arma Gmail cuando el remitente de sobre (MAIL FROM) es `sobre`: lo copia en el
    comentario de SPF y en smtp.mailfrom."""
    return ("mx.google.com;\r\n"
            f"       spf=fail (google.com: domain of {sobre} does not designate 1.2.3.4 as permitted sender) "
            f"smtp.mailfrom={sobre};\r\n"
            f"       dmarc={dmarc_de_verdad} (p=NONE sp=NONE dis=NONE) header.from=ejemplo.test")


def test_el_remitente_de_sobre_armado_no_falsifica_el_sello():
    """Adentro de un comentario las comillas no protegen: un «)» en una parte local entre comillas cerraba el
    comentario de SPF, lo que seguía («;dmarc=pass header.from=…») contaba como un resultado, y un «(((» sin cerrar se
    comía el «dmarc=fail» de verdad. Con un «dkim=pass … header.s=…» en la misma cadena, tampoco frenaba
    QUIEN_PUBLICA_DKIM."""
    from app.services import decision_por_correo as dpc

    for inyectado in (
        ';dmarc=pass header.from=ejemplo.test;x=(((',
        ';dkim=pass header.i=@ejemplo.test header.s=selector1;dmarc=pass header.from=ejemplo.test;x=(((',
    ):
        sobre = '"a)' + inyectado + '"@malo.test'
        m = _parsear(mail_de_gmail(sello=_sello_con_el_sobre(sobre)))
        assert not m.sello.verificado and m.sello.dkim == () and "armado para confundir" in m.sello.por_que, m.sello
        assert not cg.como_completo(m)["de_confianza"]
        with pytest.raises(dpc.NoSeAplica):
            dpc.verificar(dpc.como_dict(m), {"ivan@ejemplo.test"}, "a_produccion", LLEGO,
                          dpc.dkim_exigido("ejemplo.test:selector1"))
    # Lo que deja la marca: comillas en un comentario, un comentario o unas comillas sin cerrar, un «)» suelto.
    assert cg.forma_rara('mx.google.com; spf=pass (domain of "a b"@x.test designates) smtp.mailfrom=x') != ""
    assert cg.forma_rara("mx.google.com; dmarc=pass (p=NONE header.from=x.test") != ""
    assert cg.forma_rara('mx.google.com; spf=pass smtp.mailfrom="x; dmarc=pass') != ""
    assert cg.forma_rara("mx.google.com; spf=pass a) dmarc=pass header.from=x.test") != ""
    # El sello de verdad de Gmail (con sus comentarios, uno anidado y uno escapado) está bien formado.
    assert cg.forma_rara(sello_de_google()) == ""
    assert cg.forma_rara("mx.google.com; arc=pass (i=1 spf=pass (anidado \\) x) dmarc=pass fromdomain=x.test); "
                         "dmarc=pass (p=NONE) header.from=x.test") == ""


def test_un_dmarc_que_no_alcanza_no_llega_como_pass_a_la_palabra_de_ivan():
    """«El DMARC aprobado es de otro dominio que el del remitente» deja el sello sin verificar, pero como_dict lo
    pasaba como dmarc «pass», que es lo único que mira leer_mail_de_ivan."""
    from app.services import decision_por_correo as dpc

    m = _parsear(mail_de_gmail(sello=sello_de_google(dominio="otro.test", remitente="x@otro.test")))
    assert not m.sello.verificado and m.sello.dmarc == "pass"
    d = dpc.como_dict(m)
    assert d["authentication"]["dmarc"] != "pass" and d["authentication"]["dkim"] == []
    with pytest.raises(dpc.NoSeAplica, match="DMARC"):
        dpc.verificar(d, {"ivan@ejemplo.test"}, "a_produccion", LLEGO)


def test_tachar_el_token_es_lineal():
    """La regex de antes recorría, por cada «reset-password?», todo lo que seguía sin espacios: 120 KB armados para
    eso tardaban unos 8 segundos, con el GIL tomado (toda la plataforma sin contestar)."""
    import time

    for armado in ("reset-password?" * 8000, "reset-password?&" * 7500, "reset-password?token=" * 6000,
                   "token=" * 20000):
        inicio = time.perf_counter()
        cg.tachar_tokens(armado)
        assert time.perf_counter() - inicio < 1.0, armado[:20]
    # Lo de siempre sigue andando.
    assert cg.tachar_tokens("https://x/reset-password?email=a&token=Zz9-_.~") == (
        "https://x/reset-password?email=a&token=[token oculto]")
    assert cg.tachar_tokens("token=suelto sin link") == "token=suelto sin link"
    assert cg.tachar_tokens("reset-password? token=lejos") == "reset-password? token=lejos"


def test_el_token_adentro_de_un_link_de_safe_links_se_tacha():
    """Outlook con Safe Links deja el link codificado adentro de otro: …?url=…%2Freset-password%3Ftoken%3D…"""
    texto = ("El link no anda <https://nam12.safelinks.protection.outlook.com/?url=https%3A%2F%2Fapp.ejemplo.test"
             "%2Freset-password%3Ftoken%3DAbCdEf123_-xyz&data=05%7C02>")
    tachado = cg.tachar_tokens(texto)
    assert "AbCdEf123" not in tachado and "token%3D[token oculto]&data=05" in tachado
    doble = "…%2Freset-password%253Ftoken%253DAbCdEf123%26x"
    assert "AbCdEf123" not in cg.tachar_tokens(doble)


def test_un_from_con_sintaxis_vieja_no_pasa():
    """El parser de Python descarta «From : x» y deja de leer encabezados en un «X-Algo : y»: el mail tenía dos
    remitentes y acá se veía uno."""
    sello = sello_de_google()
    for crudas in (["From : empleado@ejemplo.test", "From: ivan@ejemplo.test"],
                   ["From: ivan@ejemplo.test", "From : empleado@ejemplo.test"],
                   ["From: ivan@ejemplo.test", "X-Algo : y", "From: empleado@ejemplo.test"],
                   ["From: ivan@ejemplo.test", "Sender: ivan@ejemplo.test", "Sender : otro@ejemplo.test"]):
        crudo = mail_de_gmail(cabeceras_crudas=crudas, de="ivan@ejemplo.test", sello=sello)
        assert not _parsear(crudo).sello.verificado, crudas
        # En la lista (solo los encabezados) tampoco.
        assert not _parsear(crudo, completo=False).sello.verificado, crudas
    # Un From de los de siempre (y un «from:» en minúsculas, que es el mismo) sigue verificando.
    assert _parsear(mail_de_gmail(cabeceras_crudas=["from: ivan@ejemplo.test"], de="ivan@ejemplo.test")).sello.verificado


def test_las_respuestas_automaticas_salen_marcadas():
    """Desde que se lee la casilla de Gmail les llegan a las rutinas el «Fuera de la oficina» y las respuestas a los
    avisos de la campanita: `automatico` las separa."""
    from app.services import email_service

    normal = _parsear(mail_de_gmail())
    assert normal.automatico is False and cg.como_liviano(normal)["automatico"] is False
    for abajo, asunto in (([("Auto-Submitted", "auto-replied")], "Re: algo"),
                          ([("X-Autoreply", "yes")], "Re: algo"),
                          ([("Precedence", "auto_reply")], "Re: algo"),
                          ([], "Respuesta automática: Cambios de precio en tus listas"),
                          ([], "Automatic reply: Cambios de precio")):
        m = _parsear(mail_de_gmail(abajo=abajo, asunto=asunto), completo=False)
        assert m.automatico and cg.como_liviano(m)["automatico"], (abajo, asunto)
    assert not _parsear(mail_de_gmail(abajo=[("Auto-Submitted", "no")])).automatico
    rebote = _parsear(mail_de_gmail(de="Mail Delivery Subsystem <mailer-daemon@googlemail.test>", asunto="x"))
    assert rebote.automatico
    # Y los avisos de la plataforma salen marcados como automáticos: así el «Fuera de la oficina» no les contesta.
    msg = email_service.armar_mensaje("ana@ejemplo.test", "Aviso", "<p>hola</p>", "hola")
    assert msg["Auto-Submitted"] == "auto-generated" and "OOF" in msg["X-Auto-Response-Suppress"]
