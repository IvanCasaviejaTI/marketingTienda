"""A qué plan responde un mail, y el mail del plan (20/12/2026). El mail del plan de un pedido de cambio va
con asunto «Plan del pedido #N · …», empieza con esa línea y viene citado en la respuesta; con eso la rutina
aprueba (o rehace) ese plan y no otro. Va solo a quien pidió (más Ivan), con el asunto tomado del cuerpo (el
título no pasa por la consola). Sin red: se reemplaza la plataforma (correo_gmail_falso.py)."""
import pytest

from correo_gmail_falso import armar


@pytest.fixture
def todo(monkeypatch):
    return armar(monkeypatch, CORREO_CASILLA="respuestas@ejemplo.test")


@pytest.fixture
def correo(todo):
    return todo[0]


@pytest.mark.parametrize("texto, asunto, esperado", [
    # Gmail cita con «>»; Outlook, sin nada adelante; con Markdown o un emoji adelante; en mayúsculas.
    ("Me parece bien.\n\nEl lun, Clara escribió:\n> Plan del pedido #12 · Rearmar\n> 1. …", "Re: algo", 12),
    ("Dale\n\nDe: Clara\nEnviado: lunes\nPlan del pedido #12 · Rearmar\n1. …", "RE: algo", 12),
    ("ok\n> **Plan del pedido #12 · Rearmar**", "", 12),
    ("ok\n>> ### PLAN DEL PEDIDO #12 · REARMAR", "", 12),
    ("ok\n> 🦉 Plan del pedido #12 · Rearmar", "", 12),
    # El asunto del plan (con «Re:», «RV:» o una etiqueta adelante) también lo dice.
    ("Me parece bien", "Re: Plan del pedido #7 · Un filtro", 7),
    ("Me parece bien", "RE: RV: Plan del pedido #7 · Un filtro", 7),
    ("Me parece bien", "[EXTERNO] RE: Plan del pedido #7 · Un filtro", 7),
    # El mismo pedido nombrado dos veces es uno.
    ("> Plan del pedido #12 · a\n>> Plan del pedido #12 · a", "", 12),
])
def test_el_plan_citado_dice_de_que_pedido_es(correo, texto, asunto, esperado):
    assert correo._pedido_citado(texto, asunto) == esperado


@pytest.mark.parametrize("texto, asunto", [
    ("Dale, me gusta", "Re: algo"),
    # Dos pedidos distintos: ninguno (no se adivina).
    ("> Plan del pedido #12 · a\n>> Plan del pedido #13 · b", ""),
    # Un acuse o un informe que lo nombran en el medio de una frase no son el plan.
    ("> Entendí: rehacemos el plan del pedido #12 y te lo mando acá.", "Re: algo"),
    ("Construimos lo que decía el plan del pedido #12.", "Fotos panorámicas · 22/12"),
    # Sin el « · » del encabezado del plan, tampoco (un renglón cortado, una viñeta sin título).
    ("> plan del pedido #12\n> y lo construimos", ""),
    # «PR #12» no es un plan; y el asunto del acuse ya no dice «Plan del».
    ("> PR #12", ""),
    ("dale, gracias", "Re: Pedido #12 · Un filtro"),
])
def test_no_hay_plan_citado(correo, texto, asunto):
    assert correo._pedido_citado(texto, asunto) is None


def test_si_el_mail_vino_solo_en_html_se_busca_en_el_html(correo):
    html_ = ("<div>Me parece bien</div><blockquote><p><b>Plan del pedido #9 · Un filtro</b></p>"
             "<p>1. &hellip;</p></blockquote>")
    assert correo._pedido_citado("", "Re: algo", html_) == 9
    # Un renglón partido en el fuente del HTML sigue siendo un renglón.
    assert correo._pedido_citado("", "", "<p>Plan del\n   pedido #9 · Un filtro</p>") == 9
    assert correo._pedido_citado("   ", "", "<p>Construimos el plan del pedido #9 · x</p>") is None


def test_leer_trae_el_pedido_citado(todo, tmp_path):
    correo, plataforma = todo
    plataforma.casilla = "respuestas@ejemplo.test"
    plataforma.agregar("gm-1", "Ana <ana@ejemplo.test>", "Re: Plan del pedido #7 · Rearmar",
                       "Me parece bien\n\n> Plan del pedido #7 · Rearmar")
    d = correo.detalle("gm-1")
    assert d["pedido_citado"] == 7 and d["de_confianza"] is True
    (m,) = correo.leer(str(tmp_path / "p.txt"), 14)
    assert m["pedido_citado"] == 7


def _hilo(correo, monkeypatch, **mas):
    original = {"id": "m1", "de": "ana@ejemplo.test", "para": ["respuestas@ejemplo.test", "Ivan <ivan@ejemplo.test>"],
                "cc": ["jefe@ejemplo.test"], "asunto": "Informe · 22/12", "message_id": "<abc@mail>",
                "references": "<raiz@mail>", "pr_citado": 230, "recibido_en": ["respuestas@ejemplo.test"], **mas}
    mandados = []
    monkeypatch.setattr(correo, "detalle", lambda _id: original)
    monkeypatch.setattr(correo, "enviar", lambda para, cc, asunto, md, cabeceras=None, nombre=None, **kw:
                        mandados.append({"para": para, "cc": cc, "asunto": asunto, "cabeceras": cabeceras,
                                         "nombre": nombre, "pr": kw.get("pr")}) or "id-nuevo")
    return original, mandados


def test_el_plan_va_solo_a_quien_pidio_con_el_asunto_del_cuerpo(correo, monkeypatch):
    """--solo-remitente y --asunto-del-cuerpo: solo a quien escribió (lo que queda para un plan en un hilo de
    Clientes VIP fuera de la rutina de Valentina; si no, el plan va a todos los del hilo), con su propio asunto (una palabra clave de Ivan en la
    respuesta no se confunde con la del informe del hilo) y el título no pasa por la consola."""
    _original, mandados = _hilo(correo, monkeypatch)
    md = "**Plan del pedido #12 · Que el botón diga 'Ver detalle' $(no se ejecuta)**\n\n1. …"
    correo.responder("m1", md, "Clara", solo_remitente=True, asunto_del_cuerpo=True)
    m = mandados[-1]
    assert m["para"] == ["ana@ejemplo.test"] and m["cc"] == []  # Ivan lo suma enviar(), como siempre
    assert m["asunto"] == "Plan del pedido #12 · Que el botón diga 'Ver detalle' $(no se ejecuta)"
    assert m["nombre"] == "Clara"
    assert m["cabeceras"] == {"In-Reply-To": "<abc@mail>", "References": "<raiz@mail> <abc@mail>"}
    assert m["pr"] is None  # la copia no se cuelga del PR del informe del hilo
    # Sin las opciones, como siempre: a todo el hilo, con «Re:» y el PR del hilo.
    correo.responder("m1", "Hola", "Sofía")
    m = mandados[-1]
    assert m["para"] == ["ana@ejemplo.test"] and "jefe@ejemplo.test" in m["cc"] and m["asunto"] == "Re: Informe · 22/12"
    assert m["pr"] == 230
    # Si quien escribió es una casilla nuestra, no hay a quién mandarle el plan; un cuerpo vacío, tampoco.
    monkeypatch.setattr(correo, "detalle", lambda _id: {**_original, "de": "respuestas@ejemplo.test"})
    with pytest.raises(SystemExit):
        correo.responder("m1", "x", "Clara", solo_remitente=True)


def test_el_acuse_a_una_respuesta_del_plan_no_dice_plan(correo, monkeypatch):
    """Contestarle a un plan no es mandar otro: el acuse va con «Re: Pedido #N · …», así un «dale, gracias» al
    acuse no se lee como un OK al plan (revisión del 20/12/2026)."""
    _hilo(correo, monkeypatch, asunto="RE: Plan del pedido #12 · Un filtro")
    mandados = []
    monkeypatch.setattr(correo, "enviar", lambda para, cc, asunto, md, cabeceras=None, nombre=None, **kw:
                        mandados.append(asunto) or "id")
    correo.responder("m1", "Listo, quedó aprobado.", "Valentina")
    assert mandados[-1] == "Re: Pedido #12 · Un filtro"
    assert correo._pedido_citado("dale, gracias", mandados[-1]) is None


def test_ver_trae_un_solo_mail_y_solo_de_tu_casilla(correo, monkeypatch):
    original, _ = _hilo(correo, monkeypatch)
    assert correo.ver("m1")["de"] == "ana@ejemplo.test"
    monkeypatch.setattr(correo, "detalle", lambda _id: {**original, "recibido_en": ["otra@ejemplo.test"],
                                                        "para": ["otra@ejemplo.test"], "cc": []})
    with pytest.raises(SystemExit, match="no llegó a tu casilla"):
        correo.ver("m1")
    with pytest.raises(SystemExit, match="letras, números y guiones"):
        correo.ver("m1; rm -rf /")
