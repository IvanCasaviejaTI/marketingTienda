"""Lo citado en un mail (correo.py, 21/12/2026). Ivan: «poder sumarlos literal como personas nuevas pero que
tengan contexto». Cuando copian al Escuadrón en un hilo que ya venía, lo que se habló antes viene citado abajo:
texto_nuevo lo descarta y texto_citado lo devuelve limpio (sin «>», sin los pies del celular ni el del Escuadrón),
con las cabeceras de cada mail citado y un tope (lo más nuevo primero). También si el mail vino solo en HTML.
Sin red: se reemplaza la plataforma (correo_gmail_falso.py)."""
import pytest

from correo_gmail_falso import armar


@pytest.fixture
def todo(monkeypatch):
    return armar(monkeypatch, CORREO_CASILLA="respuestas@ejemplo.test")


@pytest.fixture
def correo(todo):
    return todo[0]


GMAIL = (
    "Chicos, ¿cómo están? Manden un resumen de estos correos.\n\n"
    # Gmail parte la cabecera en dos renglones cuando es larga.
    "El lun, 21 dic 2026 a las 9:12, Valentina · Escuadrón Lechuza <\n"
    "agentes@ejemplo.test> escribió:\n\n"
    "> Emilia, contesto tus dos mails juntos.\n"
    "> El tablero ya separa las tres preguntas.\n"
    ">\n"
    ">\n"
    "> ---\n"
    "> 📎 El Escuadrón Lechuza copia siempre a Ivan en sus mails y respuestas.\n"
    "> 🔑 Palabras clave, solo de Ivan (en la primera línea de su respuesta): A PRUEBAS sube el cambio\n"
    ">\n"
    "> El dom, 20 dic 2026 a las 11:46, Emilia <emilia@ejemplo.test> escribió:\n"
    ">> Quiero que el tablero muestre la venta por categoría.\n"
    ">> Enviado desde mi iPhone\n"
)


def test_gmail_trae_lo_que_se_hablo_antes(correo):
    assert correo.texto_nuevo(GMAIL) == "Chicos, ¿cómo están? Manden un resumen de estos correos."
    assert correo.texto_citado(GMAIL) == (
        "El lun, 21 dic 2026 a las 9:12, Valentina · Escuadrón Lechuza <\n"
        "agentes@ejemplo.test> escribió:\n\n"
        "Emilia, contesto tus dos mails juntos.\n"
        "El tablero ya separa las tres preguntas.\n\n"
        "---\n\n"
        "El dom, 20 dic 2026 a las 11:46, Emilia <emilia@ejemplo.test> escribió:\n"
        "Quiero que el tablero muestre la venta por categoría."
    )


def test_outlook_trae_las_cabeceras_y_el_mail_de_antes(correo):
    texto = (
        "Perfecto, gracias.\n\n"
        "Obtener Outlook para iOS\n"
        "________________________________\n"
        "De: Valentina · Escuadrón Lechuza <agentes@ejemplo.test>\n"
        "Enviado: lunes, 21 de diciembre de 2026 9:12\n"
        "Para: Emilia <emilia@ejemplo.test>\n"
        "CC: Ivan <ivan@ejemplo.test>\n"
        "Asunto: Re: Pedido de cambio - Tablero de Clientes VIP\n\n"
        "Emilia, contesto tus dos mails juntos.\n"
    )
    assert correo.texto_nuevo(texto) == "Perfecto, gracias."
    citado = correo.texto_citado(texto)
    assert citado.startswith("De: Valentina · Escuadrón Lechuza <agentes@ejemplo.test>\nEnviado: lunes")
    assert "Asunto: Re: Pedido de cambio - Tablero de Clientes VIP\n\nEmilia, contesto tus dos mails juntos." in citado
    assert "Obtener Outlook" not in citado and "____" not in citado


def test_un_mail_solo_en_html_de_gmail(correo):
    html_ = (
        '<div dir="ltr">Chicos, manden un resumen.</div><br>\n'
        '<div class="gmail_quote"><div dir="ltr" class="gmail_attr">El lun, 21 dic 2026 a las 9:12, Valentina · '
        'Escuadrón Lechuza &lt;<a href="mailto:agentes@ejemplo.test">agentes@ejemplo.test</a>&gt; escribió:<br>'
        '</div>\n<blockquote class="gmail_quote" style="margin:0px 0px 0px 0.8ex"><div>'
        "<p>Emilia, contesto tus\n   dos mails juntos.</p><p>El tablero &amp; la ficha.</p>"
        '<p style="font-size:12px">🦉 Escuadrón Lechuza, el equipo de agentes de Core Tienda. Respondé este mail '
        "(a todos) para hablar con nosotros.</p></div></blockquote></div>"
    )
    assert correo.texto_citado("", html_) == (
        "El lun, 21 dic 2026 a las 9:12, Valentina · Escuadrón Lechuza <agentes@ejemplo.test> escribió:\n\n"
        "Emilia, contesto tus dos mails juntos.\n"
        "El tablero & la ficha."
    )


def test_un_mail_solo_en_html_de_outlook(correo):
    html_ = (
        '<html><head><meta http-equiv="Content-Type" content="text/html; charset=utf-8">'
        "<style>p{margin:0}</style></head><body>\n"
        "<div>Gracias Valentina, lo vemos con Ivan.</div>\n"
        '<div id="appendonsend"></div>\n<hr style="display:inline-block;width:98%" tabindex="-1">\n'
        '<div id="divRplyFwdMsg" dir="ltr"><font face="Calibri, sans-serif"><b>De:</b> Valentina · Escuadrón '
        "Lechuza &lt;agentes@ejemplo.test&gt;<br><b>Enviado:</b> lunes, 21 de diciembre de 2026 9:12<br>"
        "<b>Asunto:</b> Re: Informe de noviembre</font><div>&nbsp;</div></div>\n"
        "<div><p>Emilia, contesto tus dos mails juntos.</p></div>\n"
        '<!--[if gte mso 9]><xml><o:shapedefaults v:ext="edit" spidmax="1026" /></xml><![endif]-->\n'
        "</body></html>"
    )
    assert correo.texto_citado("   ", html_) == (
        "De: Valentina · Escuadrón Lechuza <agentes@ejemplo.test>\n"
        "Enviado: lunes, 21 de diciembre de 2026 9:12\n"
        "Asunto: Re: Informe de noviembre\n\n"
        "Emilia, contesto tus dos mails juntos."
    )


def test_una_cita_en_html_sin_cabecera_y_un_mail_sin_nada_citado(correo):
    assert correo.texto_citado("", "<p>Ok</p><blockquote><p>Lo de antes</p></blockquote>") == "Lo de antes"
    assert correo.texto_citado("Hola\nChau", "<p>Hola</p>") == ""
    assert correo.texto_citado("", "") == ""
    # Con texto, manda el texto (el HTML es el mismo mail).
    assert correo.texto_citado("Hola", "<p>Hola</p><blockquote>Otra cosa</blockquote>") == ""


def test_con_un_hilo_largo_se_recorta_lo_mas_viejo(correo):
    renglones = [f"> Mensaje {i:03d}: " + "x" * 80 for i in range(200)]
    texto = "Resumen, por favor.\n\nEl lun, Emilia <emilia@ejemplo.test> escribió:\n" + "\n".join(renglones)
    citado = correo.texto_citado(texto, tope=2_000)
    cuerpo, aviso = citado.rsplit("\n\n", 1)
    assert len(cuerpo) <= 2_000
    assert cuerpo.startswith("El lun, Emilia <emilia@ejemplo.test> escribió:\nMensaje 000: ")  # lo más nuevo, arriba
    assert "Mensaje 199" not in citado  # lo más viejo, afuera
    assert cuerpo.endswith("x")  # se corta en un fin de renglón
    assert aviso.startswith("[… recortado: lo más viejo del hilo (") and aviso.endswith("no entra]")
    # El tope de siempre: 15.000. Los 200 renglones (unos 18.800 caracteres) no entran; 150 (unos 14.100), sí.
    assert correo.TOPE_CITADO == 15_000
    assert len(correo.texto_citado(texto).rsplit("\n\n", 1)[0]) <= 15_000
    cabecera = "El lun, Emilia <emilia@ejemplo.test> escribió:"
    texto = f"Resumen.\n\n{cabecera}\n" + "\n".join(renglones[:150])
    assert correo.texto_citado(texto) == "\n".join([cabecera] + [r[2:] for r in renglones[:150]])


def test_detalle_y_leer_traen_lo_citado_y_si_es_privado(todo, monkeypatch):
    correo, plataforma = todo
    plataforma.casilla = "respuestas@ejemplo.test"
    texto = ("Chicos, manden un resumen.\n\nEl dom, Emilia <emilia@ejemplo.test> escribió:\n"
             "> Lo del tablero de Clientes VIP: que muestre la venta.")
    plataforma.agregar("gm-1", "Ivan <ivan@ejemplo.test>", "Re: Un pedido", texto)
    d = correo.detalle("gm-1")
    assert d["texto_nuevo"] == "Chicos, manden un resumen."
    # El asunto no dice VIP, pero lo citado sí: es privado, y lo citado lo ve solo la rutina de Valentina.
    assert d["privado"] is True and d["texto_citado"] == ""
    monkeypatch.setattr(correo, "VE_PRIVADO", True)  # la rutina de Valentina (CORREO_VE_PRIVADO=1)
    d = correo.detalle("gm-1")
    assert d["texto_citado"] == ("El dom, Emilia <emilia@ejemplo.test> escribió:\n"
                                 "Lo del tablero de Clientes VIP: que muestre la venta.")
    (leido,) = correo.leer("no-existe.txt", 14)
    assert leido["texto_citado"] == d["texto_citado"]
    monkeypatch.setattr(correo, "VE_PRIVADO", False)
    # Un mail que no nombra Clientes VIP no es privado; uno solo en HTML también se lee.
    plataforma.mails["gm-1"].update(texto="", html="<p>Hola</p><blockquote><p>Lo de las campañas</p></blockquote>")
    d = correo.detalle("gm-1")
    assert (d["privado"], d["texto_citado"]) == (False, "Lo de las campañas")
    plataforma.mails["gm-1"].update(html="<p>Hola</p><blockquote><p>Clientes   VIP</p></blockquote>")
    assert correo.detalle("gm-1")["privado"] is True


def test_leer_trae_lo_que_llego_con_la_casilla_en_copia(todo, tmp_path):
    """Ivan suma al equipo a un hilo copiándolo: la casilla viene en `cc` y no en `para`, y el mail es de la
    rutina (se lee y se contesta)."""
    correo, plataforma = todo
    plataforma.casilla = "respuestas@ejemplo.test"
    plataforma.agregar("gm-2", "Ivan <ivan@ejemplo.test>", "Re: Un hilo", "Hola", para=["otra@ejemplo.test"],
                       cc=["Respuestas <respuestas@ejemplo.test>"])
    (m,) = correo.leer(str(tmp_path / "p.txt"), 14)
    assert m["id"] == "gm-2" and m["cc"] == ["Respuestas <respuestas@ejemplo.test>"]
    correo.responder("gm-2", "Lo vemos.", "Clara")
    assert plataforma.enviados[-1]["para"] == ["ivan@ejemplo.test"] and plataforma.enviados[-1]["cc"] == [
        "otra@ejemplo.test"]
