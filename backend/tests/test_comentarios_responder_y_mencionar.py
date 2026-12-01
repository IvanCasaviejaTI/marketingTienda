"""Responder, mencionar con @ y adjuntar en los comentarios de las tarjetas:
lo puro.

Ivan (01/12/2026): «la parte de las tarjetas le falta la opción de poder
responder a los comentarios y eso arrobe a la persona respondida, y la opción
de poder arrobar también debe de estar». Y el mismo día, del cuadro de
comentarios: «acá tendrías que poner adjunto también».

Lo que se fija acá, sin base: quién puede ver una tarjeta (y por eso ser
mencionado: una agencia nunca ve ni menciona a otra), qué menciones de las
que manda la pantalla valen, a quién le llega qué aviso (uno solo por
persona) y que del tablero sale por mail solo la mención. De punta a punta,
con la API y una base: test_comentarios_responder_y_mencionar_api.py.
"""
from datetime import date, datetime, timezone
from types import SimpleNamespace

from app.services import avisos_por_mail as apm
from app.services.adjuntos import MAX_ADJUNTOS_POR_COMENTARIO, resumen_de_adjuntos
from app.services.entregas import (
    MAX_MENCIONES, ORIGEN, avisos_del_comentario, es_aviso_de_mencion, esta_mencionado, evento_de_mencion,
    mensaje_de_mencion, menciones_validas, puede_ver_la_tarjeta, referencia,
)

MUNDO = "tienda_inglesa"
# Un mediodía de diciembre en Montevideo: la ventana de «1 mes» es diciembre
# (más los últimos días de noviembre).
AHORA = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc)
ESTE_MES = (date(2026, 12, 10), date(2026, 12, 12))
EN_MARZO = (date(2027, 3, 10), date(2027, 3, 12))


def _persona(uid, *, externo=False, empresa=None, permisos=("calendario.view",), alcance=None, activa=True,
             super_=False, mundos=(MUNDO,)):
    return SimpleNamespace(
        id=uid, full_name=f"Persona {uid}", email=f"p{uid}@x.uy", permissions=list(permisos), is_active=activa,
        is_superuser=super_, es_externo=externo, empresa=empresa, mundos=list(mundos),
        calendario_alcance=alcance or ("nada" if externo else "todo"),
    )


def _tarjeta(*, para="agencia", agencia="Diseñadores", asignado=None, creado_por=1, responsable=None):
    return SimpleNamespace(
        id="ta-1", para=para, agencia=agencia, asignado_a_id=asignado, creado_por_id=creado_por,
        responsable_id=responsable, estado="pendiente",
    )


def _entrega(aprobadores=(), creado_por=None):
    return SimpleNamespace(aprobadores=list(aprobadores), creado_por_id=creado_por)


def _ve(usuario, tarea, entrega=None, fechas=ESTE_MES):
    return puede_ver_la_tarjeta(usuario, tarea, entrega or _entrega(), MUNDO, *fechas, ahora=AHORA)


# ---------------------------------------------------------------------------
# Quién ve la tarjeta (y por eso se puede mencionar)
# ---------------------------------------------------------------------------

def test_una_agencia_ve_solo_las_tarjetas_de_su_agencia():
    """«Diseñadores» es una agencia externa, como Publicis y Another Monday:
    sus cuentas ven solo su tablero, aunque la campaña quede fuera de lo que
    ven del calendario («No lo ve»)."""
    tarea = _tarjeta(agencia="Diseñadores")
    disenadores = _persona(10, externo=True, empresa="Diseñadores")
    sin_tilde = _persona(11, externo=True, empresa="disenadores ")
    publicis = _persona(12, externo=True, empresa="Publicis")
    another = _persona(13, externo=True, empresa="Another Monday")
    assert _ve(disenadores, tarea) and _ve(sin_tilde, tarea)
    assert _ve(disenadores, tarea, fechas=EN_MARZO)
    assert not _ve(publicis, tarea) and not _ve(another, tarea)
    # Aunque una cuenta de otra agencia fuera la que la pidió: no es su tablero.
    assert not _ve(publicis, _tarjeta(agencia="Diseñadores", creado_por=12))
    # La que tiene asignada (una de afuera que la carga), sí.
    assert _ve(publicis, _tarjeta(para="fuera", agencia="Otra", asignado=12))


def test_alguien_del_equipo_la_ve_si_toca_su_alcance_o_si_es_suya():
    tarea = _tarjeta(creado_por=1, responsable=2)
    todo = _persona(20)
    un_mes = _persona(21, alcance="1m")
    no_lo_ve = _persona(22, alcance="nada")
    assert _ve(todo, tarea, fechas=EN_MARZO)
    assert _ve(un_mes, tarea) and not _ve(un_mes, tarea, fechas=EN_MARZO)
    assert not _ve(no_lo_ve, tarea)
    # Si la aprueba, la pidió o la lleva por Tienda, la ve siempre (0070).
    assert _ve(no_lo_ve, tarea, _entrega(aprobadores=[22]), fechas=EN_MARZO)
    assert _ve(_persona(2, alcance="nada"), tarea, fechas=EN_MARZO)
    assert _ve(_persona(1, alcance="1m"), tarea, fechas=EN_MARZO)


def test_sin_el_calendario_el_mundo_o_la_cuenta_activa_no_la_ve():
    tarea = _tarjeta()
    assert not _ve(_persona(30, permisos=()), tarea)
    assert not _ve(_persona(31, activa=False), tarea)
    assert not _ve(_persona(32, mundos=("redexpres",)), tarea)
    assert not _ve(None, tarea)
    # Superadmin, siempre (dentro de las reglas: todos los mundos, todo el calendario).
    assert _ve(_persona(33, permisos=(), super_=True, mundos=()), tarea, fechas=EN_MARZO)
    # Una cuenta externa con un permiso de más no gana nada; sin el
    # calendario, no la ve aunque sea de su agencia.
    assert not _ve(_persona(34, externo=True, empresa="Diseñadores", permisos=()), tarea)


# ---------------------------------------------------------------------------
# Qué menciones valen
# ---------------------------------------------------------------------------

def test_esta_mencionado_como_lo_escribe_la_lista():
    assert esta_mencionado("@Lucía Pérez ¿lo ves?", "Lucía Pérez")
    assert esta_mencionado("Fijate (@Lucía Pérez), dale", "Lucía Pérez")
    assert esta_mencionado("hola\n@lucía pérez", "Lucía Pérez")                   # sin mirar mayúsculas
    assert esta_mencionado("¿@Ana?", "Ana")
    assert not esta_mencionado("@Anabel mirá esto", "Ana")                         # otra persona
    assert not esta_mencionado("escribile a ana@tienda.com.uy", "tienda")          # un mail no es una mención
    assert not esta_mencionado("Lucía Pérez lo ve", "Lucía Pérez")                 # sin @
    assert not esta_mencionado("@Lucía", "")
    # La segunda aparición vale aunque la primera no.
    assert esta_mencionado("ana@x.com y @Ana", "Ana")


def test_menciones_validas_solo_quienes_ven_la_tarjeta_y_estan_en_el_texto():
    mencionables = {1: "Lucía Pérez", 2: "Pedro Publicis", 3: "Ana"}
    texto = "@Lucía Pérez y @Pedro Publicis: ¿lo ven? (@Ana)"
    # 99 no ve la tarjeta (o es de otra agencia): se ignora sin error.
    assert menciones_validas([2, 99, 1, 2], texto, mencionables, autor_id=7) == [2, 1]
    # Uno de la lista que no está en el texto (lo borró antes de mandar): no.
    assert menciones_validas([1, 3], "@Lucía Pérez", mencionables, autor_id=7) == [1]
    # Quien escribe no se menciona a sí mismo; nada raro pasa por un id.
    assert menciones_validas([1, True, "2", None, 3.0], texto, mencionables, autor_id=1) == []
    muchos = {i: f"P{i}" for i in range(1, 40)}
    assert len(menciones_validas(list(muchos), " ".join(f"@P{i}" for i in muchos), muchos, None)) == MAX_MENCIONES


# ---------------------------------------------------------------------------
# A quién le llega qué
# ---------------------------------------------------------------------------

def test_un_solo_aviso_por_persona_y_nunca_a_quien_escribio():
    siguen = [5, 6, 7, None, 6, 8]
    personales, comunes = avisos_del_comentario(7, siguen, mencionados=[6, 9, 7], respondido=5)
    # 5 escribió el comentario al que responden; 6 la sigue y está mencionada;
    # 9 no la sigue pero está mencionada. Uno solo para cada una.
    assert personales == {5: "respuesta", 6: "mencion", 9: "mencion"}
    assert comunes == [8]
    # Si además lo mencionan, a quien le responden le llega «te respondió».
    assert avisos_del_comentario(7, [], [5], 5)[0] == {5: "respuesta"}
    # Responderse a uno mismo no avisa a nadie de más.
    assert avisos_del_comentario(7, [5], [], 7) == ({}, [5])
    # Sin responder ni mencionar, como siempre.
    assert avisos_del_comentario(7, [5, 6], [], None) == ({}, [5, 6])


def test_el_texto_del_aviso_y_su_referencia():
    assert mensaje_de_mencion("Lucía", "Ciberlunes - Banners: Header", "  @Pedro ¿lo  ves?") == (
        "Lucía te mencionó en «Ciberlunes - Banners: Header»: @Pedro ¿lo ves?")
    assert mensaje_de_mencion(None, "Navidad", "Dale", respuesta=True) == "Alguien te respondió en «Navidad»: Dale"
    largo = mensaje_de_mencion("Lucía", "T", "x" * 500)
    assert largo.endswith("…") and len(largo) < 200
    ref = referencia("br-1", "ta-2", "co-3", evento_de_mencion(12))
    assert ref == "br-1:ta-2:co-3:mencion-12" and es_aviso_de_mencion(ref)
    assert not es_aviso_de_mencion("br-1:ta-2:co-3:comentario")
    assert not es_aviso_de_mencion("br-1:ta-2:ve-3:mencion")
    assert not es_aviso_de_mencion(None)


def test_del_tablero_por_mail_sale_solo_la_mencion():
    """Lo del tablero queda en la campanita (Ivan, 19/11/2026: el tope de
    3.000 mails por mes). La mención o la respuesta es para una persona y son
    pocas: sale también por mail a quien los tenga prendidos."""
    assert apm.va_por_mail(ORIGEN, "br-1:ta-2:co-3:mencion-12")
    assert not apm.va_por_mail(ORIGEN, "br-1:ta-2:co-3:comentario")
    assert not apm.va_por_mail(ORIGEN)
    # La referencia de otro origen no cambia nada.
    assert apm.va_por_mail("calendario_tarea", "br-1:ta-2:co-3:comentario")
    # El botón del mail abre la tarjeta.
    aviso = SimpleNamespace(origen_tipo=ORIGEN, origen_ref="br-1:ta-2:co-3:mencion-12", watchlist_item_id=None)
    assert apm.destino(aviso) == "/entregas?tarea=ta-2"


def test_un_comentario_que_es_solo_archivos_dice_que_adjunto():
    """Ivan (01/12/2026): «acá tendrías que poner adjunto también». Un
    comentario puede ser solo la foto: el aviso dice qué se adjuntó."""
    assert resumen_de_adjuntos(["Listado ciberlunes.xlsx"]) == "Adjuntó «Listado ciberlunes.xlsx»."
    assert resumen_de_adjuntos(["a.jpg", "b.pdf", "c.csv"]) == "Adjuntó 3 archivos."
    assert MAX_ADJUNTOS_POR_COMENTARIO == 5
