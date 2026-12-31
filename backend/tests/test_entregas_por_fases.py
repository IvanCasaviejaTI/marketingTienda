"""Entregas por fases con rondas de corrección (pedido de Ivan, 15/11/2026).

"Una tarea tiene fase 1, fase 2, fase 3…; se entrega, se aprueba o vuelve con
correcciones, la agencia devuelve con las correcciones aplicadas, puede volver
otra vez, hasta que se aprueba." Más la aprobación en cadena y la medición del
retrabajo. El "aprobado con cambios" se sacó el 19/11/2026: acá se fija que ya
no se acepta y que las decisiones viejas guardadas así se siguen leyendo como
aprobadas.

Lo que se fija acá es lo que no depende de la base: a quién le toca decidir,
cuándo una versión queda aprobada o vuelve, qué pasa con las fases y con la
tarea, cómo se cuenta el retrabajo y qué se acepta como imagen, link o brief.
El recorrido completo (con la base y el navegador) se probó a mano: ver el
informe del 15/11/2026.
"""
import re
from datetime import date
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from app.api.routes.entregas import DecisionNueva, EntregaConfig, MarcaNueva
from app.api.routes.watchlist import _notif_visible
from app.services.entregas import (
    BYTES_PARA_MEDIR, CAMPOS_DEL_BRIEF, DECISION_VIEJA, DECISIONES, FALTAN_BYTES, FASES_POR_DEFECTO, MAX_BYTES_IMAGEN,
    MAX_BYTES_MINIATURA, MAX_IMAGENES, ORIGEN, TIPOS_DE_PIEZA,
    FaseExistente, NoPuedeDecidir, a_quien_le_toca, achicada, aprobadores_validos, estado_de_tarea,
    medidas_de_la_suelta, medidas_del_original,
    estados_de_fases, limpiar_brief, link_valido, lugar_para_decidir, medidas_de_imagen, mensaje_de_aprobacion,
    mensaje_de_cambios, mensaje_para_revisar, metricas_de_retrabajo, momento_de, nombres_de_fases, plan_de_fases,
    referencia, resultado_de_version, tipo_de_imagen, validar_decision, validar_imagen,
)
from app.services.espacio import MENSAJE_SIN_LUGAR, entra

PROMO, MARCA, COMERCIAL, AGENCIA, LIDER = 1, 2, 3, 4, 5
CADENA = [PROMO, MARCA, COMERCIAL]

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
WEBP = b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 100


# --- La cadena de aprobación -----------------------------------------------

def test_una_version_nueva_la_revisa_el_primero_de_la_cadena():
    assert a_quien_le_toca(CADENA, []) == PROMO
    assert resultado_de_version(CADENA, []) == "revision"


def test_cuando_aprueba_uno_pasa_al_siguiente():
    assert a_quien_le_toca(CADENA, [(PROMO, "aprobada")]) == MARCA
    assert a_quien_le_toca(CADENA, [(PROMO, "aprobada"), (MARCA, "aprobada")]) == COMERCIAL


def test_aprobada_cuando_aprueban_todos():
    decisiones = [(PROMO, "aprobada"), (MARCA, "aprobada"), (COMERCIAL, "aprobada")]
    assert resultado_de_version(CADENA, decisiones) == "aprobada"
    assert a_quien_le_toca(CADENA, decisiones) is None


def test_una_decision_vieja_aprobada_con_cambios_se_sigue_leyendo_como_aprobada():
    """«Aprobado con cambios» se sacó el 19/11/2026, pero en producción hay
    decisiones de esa semana guardadas así: la cadena las tiene que seguir
    contando como aprobadas (si no, una versión quedaría trabada o volvería a
    pedirle la decisión a quien ya decidió)."""
    assert DECISION_VIEJA == "aprobada-con-cambios" and DECISION_VIEJA not in DECISIONES
    assert a_quien_le_toca(CADENA, [(PROMO, DECISION_VIEJA)]) == MARCA
    decisiones = [(PROMO, "aprobada"), (MARCA, "aprobada"), (COMERCIAL, DECISION_VIEJA)]
    assert resultado_de_version(CADENA, decisiones) == "aprobada"
    assert a_quien_le_toca(CADENA, decisiones) is None
    # Quien ya decidió así no vuelve a decidir: le toca al siguiente.
    assert lugar_para_decidir(MARCA, False, CADENA, [(PROMO, DECISION_VIEJA)], AGENCIA) == (MARCA, 1, False)
    with pytest.raises(NoPuedeDecidir) as e:
        lugar_para_decidir(COMERCIAL, False, CADENA, decisiones, AGENCIA)
    assert e.value.codigo == 409  # ya se decidió


def test_aprobado_con_cambios_ya_no_se_acepta():
    """Ivan (19/11/2026): "me resulta raro ese botón. No creo que sume nada".
    Quedan 'aprobada' y 'cambios' (y, desde el 25/11/2026, 'avanzar': el OK a
    una ronda sin aprobar la fase); la decisión vieja se rechaza con un
    mensaje que dice qué elegir en su lugar."""
    assert DECISIONES == ("aprobada", "cambios", "avanzar")
    assert validar_decision("aprobada") == "aprobada"
    assert validar_decision(" cambios ") == "cambios"
    with pytest.raises(ValueError, match="ya no existe"):
        validar_decision("aprobada-con-cambios")
    with pytest.raises(ValueError, match="no existe"):
        validar_decision("rechazada")
    with pytest.raises(ValueError):
        validar_decision("")


def test_si_cualquiera_pide_cambios_vuelve_a_la_agencia():
    assert resultado_de_version(CADENA, [(PROMO, "cambios")]) == "cambios"
    assert resultado_de_version(CADENA, [(PROMO, "aprobada"), (MARCA, "cambios")]) == "cambios"
    assert a_quien_le_toca(CADENA, [(PROMO, "aprobada"), (MARCA, "cambios")]) is None


def test_sin_cadena_decide_el_respaldo_y_con_una_alcanza():
    """Si le sacaron todos los aprobadores a mitad de camino, la versión no
    puede quedar trabada."""
    assert resultado_de_version([], []) == "revision"
    assert a_quien_le_toca([], []) is None
    assert resultado_de_version([], [(None, "aprobada")]) == "aprobada"


def test_si_se_saca_de_la_cadena_al_que_faltaba_queda_aprobada():
    assert resultado_de_version([PROMO], [(PROMO, "aprobada")]) == "aprobada"


# --- Quién puede decidir ---------------------------------------------------

def test_decide_el_aprobador_de_turno():
    assert lugar_para_decidir(PROMO, False, CADENA, [], AGENCIA) == (PROMO, 0, False)
    assert lugar_para_decidir(MARCA, False, CADENA, [(PROMO, "aprobada")], AGENCIA) == (MARCA, 1, False)


def test_el_que_sigue_no_puede_adelantarse():
    with pytest.raises(NoPuedeDecidir) as e:
        lugar_para_decidir(MARCA, False, CADENA, [], AGENCIA)
    assert e.value.codigo == 403
    assert "Todavía no te toca" in str(e.value)


def test_quien_no_esta_en_la_cadena_no_decide():
    with pytest.raises(NoPuedeDecidir) as e:
        lugar_para_decidir(99, False, CADENA, [], AGENCIA)
    assert e.value.codigo == 403


def test_quien_lidera_decide_como_respaldo_en_nombre_del_de_turno():
    assert lugar_para_decidir(LIDER, True, CADENA, [(PROMO, "aprobada")], AGENCIA) == (MARCA, 1, True)


def test_nadie_decide_sobre_lo_que_subio_ni_siquiera_quien_lidera():
    with pytest.raises(NoPuedeDecidir):
        lugar_para_decidir(AGENCIA, True, CADENA, [], AGENCIA)


def test_una_version_ya_decidida_es_409():
    """Dos personas decidiendo a la vez: la segunda se entera de que ya está."""
    with pytest.raises(NoPuedeDecidir) as e:
        lugar_para_decidir(MARCA, False, CADENA, [(PROMO, "cambios")], AGENCIA)
    assert e.value.codigo == 409


def test_el_mismo_aprobador_no_decide_dos_veces():
    with pytest.raises(NoPuedeDecidir):
        lugar_para_decidir(PROMO, False, CADENA, [(PROMO, "aprobada")], AGENCIA)


# --- Fases, momento y tarea ------------------------------------------------

def test_se_trabaja_una_fase_por_vez():
    assert estados_de_fases(["pendiente", "pendiente", "pendiente"]) == ["en-curso", "pendiente", "pendiente"]
    assert estados_de_fases(["aprobada", "en-curso", "pendiente"]) == ["aprobada", "en-curso", "pendiente"]
    assert estados_de_fases(["aprobada", "pendiente", "pendiente"]) == ["aprobada", "en-curso", "pendiente"]
    assert estados_de_fases(["aprobada", "aprobada"]) == ["aprobada", "aprobada"]


def test_las_columnas_del_tablero():
    assert momento_de(True, None) == "produccion"
    assert momento_de(True, "revision") == "revision"
    assert momento_de(True, "cambios") == "cambios"
    assert momento_de(False, "aprobada") == "aprobada"


def test_la_tarea_cambia_sola_de_estado():
    assert estado_de_tarea("produccion", False, "pendiente") == "pendiente"
    assert estado_de_tarea("revision", True, "pendiente") == "en-proceso"
    assert estado_de_tarea("cambios", True, "en-proceso") == "en-proceso"
    assert estado_de_tarea("produccion", True, "en-proceso") == "en-proceso"
    assert estado_de_tarea("aprobada", True, "en-proceso") == "hecha"


def test_una_fase_nueva_despues_de_aprobada_la_reabre():
    assert estado_de_tarea("produccion", True, "hecha") == "en-proceso"
    assert estado_de_tarea("produccion", False, "hecha") == "pendiente"


def test_recorrido_entero_de_dos_fases():
    """El recorrido que se probó en el navegador, regla por regla: fase 1 con
    cambios y después aprobada por los dos, fase 2 aprobada a la primera."""
    cadena = [PROMO, MARCA]
    # Fase 1, ronda 1: PROMO pide cambios.
    assert resultado_de_version(cadena, [(PROMO, "cambios")]) == "cambios"
    assert momento_de(True, "cambios") == "cambios"
    # Ronda 2: PROMO aprueba, MARCA aprueba -> la fase se aprueba.
    r2 = [(PROMO, "aprobada"), (MARCA, "aprobada")]
    assert resultado_de_version(cadena, r2) == "aprobada"
    assert estados_de_fases(["aprobada", "pendiente"]) == ["aprobada", "en-curso"]
    assert momento_de(True, None) == "produccion"
    # Fase 2, ronda 1: aprobada por los dos -> la tarea queda hecha.
    assert resultado_de_version(cadena, [(PROMO, "aprobada"), (MARCA, "aprobada")]) == "aprobada"
    assert estado_de_tarea(momento_de(False, "aprobada"), True, "en-proceso") == "hecha"
    # Retrabajo: fase 1 en 2 rondas, fase 2 en 1.
    m = metricas_de_retrabajo([("cenefa", AGENCIA, "tienda_inglesa", 2), ("cenefa", AGENCIA, "tienda_inglesa", 1)])
    assert m["rondasPromedio"] == 1.5 and m["aLaPrimera"] == 50


# --- Cambiar las fases -----------------------------------------------------

def _fases(*estados_y_versiones):
    return [FaseExistente(f"fa-{i}", e, v) for i, (e, v) in enumerate(estados_y_versiones)]


def test_se_puede_agregar_una_fase_al_final_y_renombrar():
    existentes = _fases(("aprobada", True), ("en-curso", False))
    plan = plan_de_fases(existentes, [("fa-0", "Boceto"), ("fa-1", "Arte final v2"), (None, "Adaptaciones")])
    assert plan == [("fa-0", "Boceto"), ("fa-1", "Arte final v2"), (None, "Adaptaciones")]


def test_no_se_saca_una_fase_con_versiones():
    existentes = _fases(("en-curso", True), ("pendiente", False))
    # Sin «versiones» (26/11/2026): la gente ve lo que le mandaron, no versiones.
    with pytest.raises(ValueError, match="^No se puede sacar una fase a la que ya le mandaron algo$"):
        plan_de_fases(existentes, [("fa-1", "Arte final")])


def test_lo_trabajado_va_primero_y_en_el_mismo_orden():
    existentes = _fases(("aprobada", True), ("en-curso", True), ("pendiente", False))
    with pytest.raises(ValueError, match="primero"):
        plan_de_fases(existentes, [("fa-1", "B"), ("fa-0", "A"), ("fa-2", "C")])
    with pytest.raises(ValueError, match="primero"):
        plan_de_fases(existentes, [(None, "Nueva"), ("fa-0", "A"), ("fa-1", "B")])


def test_lo_no_trabajado_se_saca_o_se_mueve():
    existentes = _fases(("en-curso", False), ("pendiente", False), ("pendiente", False))
    assert plan_de_fases(existentes, [("fa-2", "C"), ("fa-0", "A")]) == [("fa-2", "C"), ("fa-0", "A")]


def test_una_fase_de_otra_tarea_no_se_acepta():
    with pytest.raises(ValueError, match="ya no existe"):
        plan_de_fases(_fases(("en-curso", False)), [("fa-de-otra", "X")])


def test_los_nombres_de_las_fases():
    assert nombres_de_fases(["  Boceto ", "Arte final"]) == ["Boceto", "Arte final"]
    with pytest.raises(ValueError):
        nombres_de_fases([])
    with pytest.raises(ValueError):
        nombres_de_fases(["Boceto", "  "])
    # Sin tope de trabajo desde el 17/11/2026: 9, 10 o más fases valen; solo
    # se frena un pedido mal armado.
    assert len(nombres_de_fases(["x"] * 9)) == 9
    with pytest.raises(ValueError):
        nombres_de_fases(["x"] * 101)


def test_reabrir_una_aprobada_abre_una_fase_con_la_fecha_y_sin_numero():
    """Ivan (25-26/11/2026): "eliminar «entrega 1, entrega 2, entrega 3…»".
    Reabrir ya no abre «Entrega 2»: la fase nueva se llama con la fecha y
    queda por dentro; lo que hay que cambiar va en su motivo."""
    from app.services.entregas import mensaje_de_reapertura, nombre_de_reapertura, puede_devolver
    assert nombre_de_reapertura(date(2026, 11, 26)) == "Reabierta el 26/11"
    assert nombre_de_reapertura(date(2026, 1, 3)) == "Reabierta el 03/01"
    # La devuelve quien aprueba o quien lidera, y solo ya aprobada.
    assert puede_devolver(5, False, [5, 6], "aprobada")
    assert puede_devolver(9, True, [5], "aprobada")
    assert not puede_devolver(9, False, [5], "aprobada")
    for momento in ("produccion", "revision", "cambios"):
        assert not puede_devolver(5, True, [5], momento)
    texto = mensaje_de_reapertura("Lucía", "Ciber - Banners", "Ciberlunes", "  El precio  cambió ")
    assert texto == ("Lucía reabrió «Ciber - Banners» (Ciberlunes) para otro cambio: El precio cambió. "
                     "Te toca hacerlo y mandarlo a aprobar.")


@pytest.mark.parametrize("nombre, automatica", [
    # Las que arma la plataforma: la de nacer, la de reabrir y las de antes del 26/11/2026.
    ("Pedido", True), ("Reabierta el 26/11", True), ("Reabierta el 3/1", True),
    ("Entrega", True), ("Entrega 2", True), ("entrega  10", True),
    # Las que alguien armó a mano nombran el trabajo: esas sí se muestran.
    ("Boceto", False), ("Arte final", False), ("Adaptaciones", False), ("Entrega final", False),
    ("Pedido especial", False), ("", False), (None, False),
])
def test_cuales_fases_son_automaticas(nombre, automatica):
    from app.services.entregas import es_fase_automatica
    assert es_fase_automatica(nombre) is automatica


def test_cada_tipo_de_pieza_tiene_fases_por_defecto_y_formulario():
    assert set(FASES_POR_DEFECTO) == set(TIPOS_DE_PIEZA) == set(CAMPOS_DEL_BRIEF)
    assert FASES_POR_DEFECTO["cenefa"] == ["Boceto", "Arte final"]
    # El texto libre (para dictar por voz) está en todos.
    assert all("detalle" in campos for campos in CAMPOS_DEL_BRIEF.values())


# --- Aprobadores -----------------------------------------------------------

def test_los_aprobadores():
    assert aprobadores_validos([3, 1, 2]) == [3, 1, 2]
    with pytest.raises(ValueError, match="al menos"):
        aprobadores_validos([])
    with pytest.raises(ValueError, match="dos veces"):
        aprobadores_validos([1, 1])
    with pytest.raises(ValueError):
        aprobadores_validos(list(range(1, 8)))


# --- El pedido a la agencia (brief) ----------------------------------------

def test_el_brief_de_una_cenefa():
    brief = limpiar_brief("cenefa", {
        "medidas": " A4 ", "cantidad": "120", "precio": "$ 199", "vigenciaDesde": "2026-12-01",
        "vigenciaHasta": "2026-12-24", "legales": "Válido hasta agotar stock", "detalle": "Navidad",
        "asunto": "esto es de un mailing", "vacio": "",
    })
    assert brief == {
        "medidas": "A4", "cantidad": 120, "precio": "$ 199", "vigenciaDesde": "2026-12-01",
        "vigenciaHasta": "2026-12-24", "legales": "Válido hasta agotar stock", "detalle": "Navidad",
    }


def test_el_brief_valida_cada_campo():
    with pytest.raises(ValueError, match="número"):
        limpiar_brief("cenefa", {"cantidad": "muchas"})
    with pytest.raises(ValueError, match="año"):
        limpiar_brief("mailing", {"fechaEnvio": "0202-12-01"})
    with pytest.raises(ValueError, match="anterior"):
        limpiar_brief("banner", {"desde": "2026-12-10", "hasta": "2026-12-01"})
    with pytest.raises(ValueError, match="http"):
        limpiar_brief("banner", {"link": "javascript:alert(1)"})
    with pytest.raises(ValueError, match="opción"):
        limpiar_brief("redes", {"formato": "Afiche"})
    with pytest.raises(ValueError, match="no existe"):
        limpiar_brief("afiche", {})
    assert limpiar_brief("redes", {"formato": "Reel", "copy": "¡Llegó!"}) == {"formato": "Reel", "copy": "¡Llegó!"}
    assert limpiar_brief("otro", None) == {}


def test_un_brief_demasiado_largo_no_entra():
    with pytest.raises(ValueError, match="largo"):
        limpiar_brief("mailing", {"asunto": "x" * 301})


# --- Links e imágenes ------------------------------------------------------

def test_el_link_al_original_solo_web():
    assert link_valido("  https://drive.google.com/x  ") == "https://drive.google.com/x"
    assert link_valido("") is None and link_valido(None) is None
    for malo in ("javascript:alert(1)", "data:text/html,hola", "ftp://x", "//x.com"):
        with pytest.raises(ValueError):
            link_valido(malo)


def test_las_imagenes_se_reconocen_por_sus_primeros_bytes():
    assert tipo_de_imagen(JPEG) == "image/jpeg"
    assert tipo_de_imagen(PNG) == "image/png"
    assert tipo_de_imagen(WEBP) == "image/webp"
    assert tipo_de_imagen(b"GIF89a" + b"\x00" * 10) is None
    assert tipo_de_imagen(b"<svg xmlns=...>") is None
    assert tipo_de_imagen(b"%PDF-1.4") is None


def _imagen_de(formato: str, medidas: tuple[int, int], **opciones) -> bytes:
    import io

    from PIL import Image

    modo = "RGBA" if opciones.pop("transparente", False) else "RGB"
    b = io.BytesIO()
    Image.new(modo, medidas, "navy").save(b, formato, **opciones)
    return b.getvalue()


@pytest.mark.parametrize("formato, medidas, opciones", [
    ("JPEG", (390, 240), {}),                              # un triple, como lo achica el navegador
    ("JPEG", (590, 240), {"progressive": True}),           # un doble, JPG progresivo (SOF2)
    ("PNG", (1200, 179), {}),                              # un slider
    ("WEBP", (640, 260), {"quality": 80}),                 # con pérdida (VP8)
    ("WEBP", (412, 157), {"lossless": True}),              # sin pérdida (VP8L)
    ("WEBP", (313, 450), {"quality": 80, "transparente": True}),  # extendido (VP8X)
])
def test_cuanto_mide_una_imagen_sale_del_principio_de_sus_bytes(formato, medidas, opciones):
    """26/11/2026: la revisión compara cada pieza con la anterior de su misma
    medida (Ivan: «un triple de una categoría se compara con un genérico»).
    El detalle de la tarjeta manda cuánto mide cada imagen guardada, leído de
    los primeros BYTES_PARA_MEDIR, sin traer la imagen entera."""
    assert medidas_de_imagen(_imagen_de(formato, medidas, **opciones)[:BYTES_PARA_MEDIR]) == medidas


def test_alcanza_con_el_principio_aunque_la_imagen_traiga_un_perfil_de_color():
    # Un perfil de color de 3 KB (los de las cámaras y los del diseño) va antes del tamaño.
    con_perfil = _imagen_de("JPEG", (1600, 347), icc_profile=b"\x00" * 3200)
    assert medidas_de_imagen(con_perfil[:BYTES_PARA_MEDIR]) == (1600, 347)
    # Cortada antes de llegar al tamaño: no se inventa.
    assert medidas_de_imagen(con_perfil[:600]) is None


def test_lo_que_no_es_una_imagen_o_no_dice_su_tamano_no_tiene_medida():
    assert medidas_de_imagen(None) is None
    assert medidas_de_imagen(b"") is None
    assert medidas_de_imagen(b"<html><script>alert(1)</script></html>") is None
    assert medidas_de_imagen(b"%PDF-1.4" + b"\x00" * 100) is None
    # Los de prueba de arriba: la firma sin el resto.
    assert medidas_de_imagen(JPEG) is None
    assert medidas_de_imagen(PNG) is None
    assert medidas_de_imagen(WEBP) is None


# --- El tamaño ORIGINAL, para nombrar los archivos (02/12/2026) -------------

def _jpeg_armado(ancho: int, alto: int, *, orientacion: int | None = None, orden: str = "II",
                 relleno: int = 0) -> bytes:
    """Un JPG armado a mano como `jpegArmado` de la pantalla
    (frontend/lib/calendario/imagenes-de-prueba.ts): SOI, el EXIF si va, el
    relleno (como el perfil de color de Photoshop), el SOF y el principio de
    los datos. Alcanza para el tamaño: no se puede dibujar."""
    import struct

    b = bytearray(b"\xff\xd8")
    if orientacion:
        e = "<" if orden == "II" else ">"
        tiff = orden.encode() + struct.pack(f"{e}HIH", 42, 8, 1) + struct.pack(f"{e}HHIH", 0x0112, 3, 1, orientacion)
        tiff += b"\x00\x00" + struct.pack(f"{e}I", 0)
        app1 = b"Exif\x00\x00" + tiff
        b += b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1
    while relleno > 0:
        n = min(relleno, 65000)
        b += b"\xff\xe2" + struct.pack(">H", n + 2) + b"\x5a" * n
        relleno -= n
    b += b"\xff\xc0" + struct.pack(">HBHH", 17, 8, alto, ancho) + bytes([3, 1, 0x22, 0, 2, 0x11, 1, 3, 0x11, 1])
    b += b"\xff\xda" + struct.pack(">H", 12) + bytes([3, 1, 0, 2, 0x11, 3, 0x11, 0, 0x3F, 0, 0x12, 0x34]) + b"\xff\xd9"
    return bytes(b)


def test_el_tamano_del_original_con_la_orientacion_del_exif():
    """El navegador muestra derecha una foto del teléfono que va de costado
    (EXIF 5 a 8): el tamaño original es el que se ve, como en piezas.ts."""
    assert medidas_del_original(_jpeg_armado(1350, 1080, orientacion=6)) == (1080, 1350)
    assert medidas_del_original(_jpeg_armado(1350, 1080, orientacion=8, orden="MM")) == (1080, 1350)
    assert medidas_del_original(_jpeg_armado(1350, 1080, orientacion=1)) == (1350, 1080)
    assert medidas_del_original(_jpeg_armado(1350, 1080, orientacion=3, orden="MM")) == (1350, 1080)
    assert medidas_del_original(_jpeg_armado(1920, 416)) == (1920, 416)
    # PNG y WebP, como medidas_de_imagen.
    assert medidas_del_original(_imagen_de("PNG", (1080, 1350))) == (1080, 1350)
    assert medidas_del_original(_imagen_de("WEBP", (412, 157), lossless=True)) == (412, 157)


def test_faltan_bytes_no_es_lo_mismo_que_no_es_una_imagen():
    """Para leer de a partes: si lo que hay se corta antes del tamaño, hay
    que leer más; si no es una imagen, no se sigue."""
    con_perfil = _jpeg_armado(1200, 900, relleno=200_000)
    assert medidas_del_original(con_perfil[:100_000]) == FALTAN_BYTES
    assert medidas_del_original(con_perfil) == (1200, 900)
    assert medidas_del_original(b"\xff") == FALTAN_BYTES
    assert medidas_del_original(_imagen_de("PNG", (10, 10))[:20]) == FALTAN_BYTES
    assert medidas_del_original(b"RIFF\x00\x00\x00\x00WEBP") == FALTAN_BYTES
    assert medidas_del_original(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n1 0 obj") is None
    assert medidas_del_original(b"RIFF" + b"\x00" * 4 + b"WAVEfmt " + b"\x00" * 20) is None
    assert medidas_del_original(bytes([0xFF, 0xD8, 0xFF, 0xDA, 0, 4, 0, 0, 0xFF, 0xD9])) is None


def test_se_achica_como_el_navegador():
    """El redondeo de Math.round (piso de x + 0,5), no el de Python."""
    assert achicada(1920, 416) == (1600, 347)
    assert achicada(640, 260) == (640, 260)          # más chica: no se agranda
    assert achicada(1080, 1920) == (900, 1600)
    assert achicada(3840, 832) == (1600, 347)
    # 2,5 sube (el round de Python daría 2): 1600 × 5/3200 = 2,5.
    assert achicada(3200, 5) == (1600, 3)
    assert achicada(100_000, 1) == (1600, 1)          # nunca menos de 1 px


def test_el_tamano_de_una_imagen_suelta_en_sus_cuatro_caminos(caplog):
    guardada = (1600, 347)
    # 1. La cabecera, coherente con la guardada.
    assert medidas_de_la_suelta(_jpeg_armado(1920, 416), None, guardada) == (1920, 416)
    assert medidas_de_la_suelta(_jpeg_armado(3840, 832), (1, 1), guardada) == (3840, 832)
    # 2. Sin cabecera, una guardada de menos de 1600: no se achicó, es el original.
    assert medidas_de_la_suelta(None, None, (640, 260)) == (640, 260)
    # 3. Lo que midió el navegador, si es coherente (un HEIC: sin cabecera).
    assert medidas_de_la_suelta(None, (1920, 416), guardada) == (1920, 416)
    assert medidas_de_la_suelta(None, (1921, 417), guardada) == (1921, 417)   # ±1 px
    # 4. Nada: ni cabecera, ni chica, ni declarada coherente.
    assert medidas_de_la_suelta(None, None, guardada) is None
    assert medidas_de_la_suelta(None, (1080, 1080), guardada) is None
    assert medidas_de_la_suelta(_jpeg_armado(10, 10), None, None) is None
    # Una cabecera de otra imagen se ignora (con un aviso en el log) y vale lo declarado.
    with caplog.at_level("WARNING"):
        assert medidas_de_la_suelta(_jpeg_armado(1080, 1080), (1920, 416), guardada) == (1920, 416)
    assert "no es la suya" in caplog.text
    # Una cabecera que no se entiende tampoco frena.
    assert medidas_de_la_suelta(b"no es una imagen", None, (500, 500)) == (500, 500)


def test_una_imagen_que_no_es_imagen_no_entra_aunque_diga_jpg():
    with pytest.raises(ValueError, match="JPG, PNG ni WebP"):
        validar_imagen(b"<html><script>alert(1)</script></html>")


def test_el_tope_de_peso():
    """La base es de 500 MB para toda la plataforma: 2 MB por imagen como
    mucho (comprimida en el navegador pesa 50-250 KB), hasta 10 por ronda
    (31/12/2026, eran 4: con más de 10, un ZIP)."""
    assert MAX_BYTES_IMAGEN == 2 * 1024 * 1024 and MAX_IMAGENES == 10
    assert validar_imagen(JPEG) == "image/jpeg"
    with pytest.raises(ValueError, match="2 MB"):
        validar_imagen(b"\xff\xd8\xff" + b"\x00" * MAX_BYTES_IMAGEN)
    with pytest.raises(ValueError, match="vacía"):
        validar_imagen(b"")
    with pytest.raises(ValueError, match="256 KB"):
        validar_imagen(b"\xff\xd8\xff" + b"\x00" * 300_000, maximo=MAX_BYTES_MINIATURA, que="La miniatura")


# --- Las imágenes no se borran, y el freno de espacio -----------------------

def test_las_imagenes_de_las_entregas_no_se_borran_solas():
    """Ivan, 19/11/2026: son el histórico de piezas (el de las carpetas por año
    de SharePoint). La pasada diaria archiva tarjetas y nada más: ninguna
    purga de imágenes arranca con la plataforma."""
    import inspect

    from app import main
    from app.services import entregas

    assert not hasattr(entregas, "DIAS_DE_RETENCION") and not hasattr(entregas, "vencio")
    assert "purgar_imagenes_viejas" not in inspect.getsource(entregas.run_pasada_diaria_entregas)
    assert "purgar_imagenes_viejas" not in inspect.getsource(main)
    assert "run_pasada_diaria_entregas" in inspect.getsource(main)


def test_el_freno_de_espacio():
    mb = 1024 * 1024
    assert entra(300 * mb, 2 * mb, 400)
    assert entra(398 * mb, 2 * mb, 400)
    assert not entra(399 * mb, 2 * mb, 400)
    assert not entra(401 * mb, 0, 400)
    # Sin tope configurado, no frena.
    assert entra(10_000 * mb, mb, 0)


def test_los_zip_tienen_su_propio_tope():
    """Revisión del 19/11/2026: el ZIP de una ronda (hasta 40 MB) se guarda
    solo si, con los ZIP ya guardados, no pasan entre todos de ZIP_TOPE_MB
    (100). Antes era una reserva debajo del tope de la base, que dejaba a los
    ZIP llegar a 350 de los 400 MB: no protegía a las imágenes, que son las
    que se miran y se marcan. La cuenta es la misma que la de la base."""
    from app.core.config import Settings

    mb = 1024 * 1024
    assert Settings().ZIP_TOPE_MB == 100
    assert not hasattr(Settings(), "ZIP_RESERVA_MB")
    assert entra(60 * mb, 40 * mb, 100)            # 100 de 100: entra
    assert not entra(60 * mb + 1, 40 * mb, 100)    # un byte más: no
    assert entra(10_000 * mb, 40 * mb, 0)          # 0: sin tope propio (queda el de la base)


def test_bajar_el_zip_tiene_su_propio_limite_por_minuto():
    """Un ZIP pesa hasta 40 MB y cada bajada sale de la base: una pantalla que
    reintentara sola no puede gastar la transferencia del mes."""
    from app.core.rate_limit import limiter
    assert "app.api.routes.entregas.bajar_zip" in limiter._route_limits


def test_el_mensaje_de_base_llena_dice_que_hacer():
    assert "avisale a quien administra Core Tienda" in MENSAJE_SIN_LUGAR


# --- Lo que llega del front ------------------------------------------------

def test_una_marca_va_sobre_la_imagen():
    MarcaNueva(imagenId="im-1", x=0, y=1, texto=" Subir el logo ")
    for x, y in ((-0.1, 0.5), (0.5, 1.2)):
        with pytest.raises(ValidationError):
            MarcaNueva(imagenId="im-1", x=x, y=y, texto="x")
    with pytest.raises(ValidationError):
        MarcaNueva(imagenId="im-1", x=0.5, y=0.5, texto="   ")
    assert MarcaNueva(imagenId="im-1", x=0.5, y=0.5, texto=" Subir el logo ").texto == "Subir el logo"


def test_las_decisiones_posibles():
    for d in ("aprobada", "cambios"):
        assert DecisionNueva(decision=d).decision == d
    # El cuerpo acepta cualquier texto corto: la ruta lo controla con
    # validar_decision para contestar con un mensaje claro (ver
    # test_aprobado_con_cambios_ya_no_se_acepta).
    DecisionNueva(decision="aprobada-con-cambios")
    with pytest.raises(ValidationError):
        DecisionNueva(decision="x" * 41)


def test_la_configuracion_pide_un_tipo_conocido():
    EntregaConfig(tipoPieza="cenefa", aprobadores=[1], fases=[{"nombre": "Boceto"}])
    with pytest.raises(ValidationError):
        EntregaConfig(tipoPieza="afiche", aprobadores=[1], fases=[{"nombre": "Boceto"}])


def test_pide_sku_en_la_configuracion_es_opcional():
    """Una pantalla de antes no lo manda: queda en None y no cambia nada (no
    apaga el SKU de una tarjeta que lo pide)."""
    assert EntregaConfig(tipoPieza="banner", aprobadores=[1], fases=[{"nombre": "Boceto"}]).pideSku is None
    assert EntregaConfig(tipoPieza="banner", aprobadores=[1], fases=[{"nombre": "B"}], pideSku=True).pideSku is True


# --- Retrabajo -------------------------------------------------------------

def test_las_metricas_de_retrabajo():
    filas = [
        ("cenefa", AGENCIA, "tienda_inglesa", 1),
        ("cenefa", AGENCIA, "tienda_inglesa", 3),
        ("mailing", 9, "tienda_inglesa", 1),
        ("banner", AGENCIA, "redexpres", 2),
    ]
    m = metricas_de_retrabajo(filas)
    assert m["fases"] == 4
    assert m["rondasPromedio"] == 1.75
    assert m["aLaPrimera"] == 50
    por_tipo = {g["clave"]: g for g in m["porTipo"]}
    assert por_tipo["cenefa"]["rondasPromedio"] == 2 and por_tipo["cenefa"]["aLaPrimera"] == 50
    assert por_tipo["mailing"]["aLaPrimera"] == 100
    assert [g["clave"] for g in m["porTipo"]] == ["cenefa", "mailing", "banner"]
    por_responsable = {g["clave"]: g for g in m["porResponsable"]}
    assert por_responsable[AGENCIA]["fases"] == 3 and por_responsable[AGENCIA]["rondasPromedio"] == 2
    assert {g["clave"]: g["fases"] for g in m["porMundo"]} == {"tienda_inglesa": 3, "redexpres": 1}


def test_sin_fases_aprobadas_no_hay_promedio():
    m = metricas_de_retrabajo([])
    assert m["fases"] == 0 and m["rondasPromedio"] is None and m["aLaPrimera"] is None


# --- Los avisos ------------------------------------------------------------

def test_la_referencia_lleva_a_la_tarea():
    ref = referencia("br-1", "ta-2", "ve-3", "revisar-7")
    assert ref.split(":")[:2] == ["br-1", "ta-2"]
    assert len(referencia("b" * 64, "t" * 64, "v" * 64, "revisar-123456")) <= 255


def test_los_textos_de_los_avisos():
    # Sin números (Ivan, 25-26/11/2026): nombran la tarjeta, no la versión ni la fase.
    assert mensaje_para_revisar("Publicis", "Ciberlunes - Banners", "Ciberlunes") == (
        "Publicis mandó a aprobar «Ciberlunes - Banners» (Ciberlunes). Te toca revisarlo."
    )
    assert mensaje_para_revisar("Publicis", "X", "Y", reemplaza=True) == (
        "Publicis reemplazó lo que había mandado a aprobar en «X» (Y). Te toca revisarlo."
    )
    assert mensaje_para_revisar("Publicis", "X", "Y", nota="Va el header").endswith("Dice: «Va el header»")
    assert mensaje_para_revisar("Publicis", "X", "Y", aprobo_antes="Marca") == (
        "Marca aprobó lo que mandó Publicis en «X» (Y). Ahora te toca revisarlo a vos."
    )
    assert mensaje_para_revisar("", "X", "Y", aprobo_antes="Marca").startswith("Marca aprobó lo que se mandó en «X»")
    assert mensaje_de_cambios("Promo", "X", 2) == (
        "Promo pidió cambios en «X» (2 marcas). Te toca corregirlo y volver a mandarlo a aprobar.")
    assert mensaje_de_cambios("Promo", "X", 0) == (
        "Promo pidió cambios en «X». Te toca corregirlo y volver a mandarlo a aprobar.")
    # Una fase armada a mano se nombra; la que arma la plataforma, no.
    aprobada = mensaje_de_aprobacion(
        "Comercial", "Boceto", "X", siguiente_fase="Arte final", sigue_revisando=None, terminada=False,
    )
    assert aprobada == "Comercial aprobó «X» (Boceto). Te toca seguir con Arte final."
    assert "con cambios" not in aprobada and "justes" not in aprobada
    assert mensaje_de_aprobacion(
        "Marca", "Pedido", "X", siguiente_fase=None, sigue_revisando=None, terminada=True,
    ) == "Marca aprobó «X». La tarea quedó hecha."
    assert mensaje_de_aprobacion(
        "Marca", "Entrega 2", "X", siguiente_fase="Reabierta el 26/11", sigue_revisando=None, terminada=False,
    ) == "Marca aprobó «X». Te toca seguir con lo que falta."
    assert mensaje_de_aprobacion(
        "Marca", "Boceto", "X", siguiente_fase=None, sigue_revisando="Comercial", terminada=False,
    ).endswith("Ahora la revisa Comercial.")
    largo = mensaje_de_aprobacion(
        "M" * 400, "F" * 400, "T", siguiente_fase=None, sigue_revisando=None, terminada=False,
    )
    assert len(largo) <= 700


def test_ningun_aviso_numera_versiones_ni_entregas():
    """Lo que Ivan pidió sacar (25-26/11/2026): «versión N», «ronda N» y
    «Entrega N», en cualquiera de los avisos de la tarjeta."""
    from datetime import datetime, timezone

    from app.services import entregas as r
    textos = [
        r.mensaje_para_revisar("Publicis", "X", "Y"), r.mensaje_para_revisar("Publicis", "X", "Y", reemplaza=True),
        r.mensaje_para_revisar("Publicis", "X", "Y", aprobo_antes="Marca"),
        r.mensaje_de_archivos_sumados("Publicis", 2, "X"), r.mensaje_de_reapertura("Lucía", "X", "Y", "Otro precio"),
        r.mensaje_de_cambios("Lucía", "X", 1), r.mensaje_de_avanzar("Lucía", "X"),
        r.mensaje_de_aprobacion("Lucía", "Entrega 3", "X", siguiente_fase="Entrega 4", sigue_revisando=None,
                                terminada=False),
        r.mensaje_de_aprobada_por_la_cadena("X"),
        r.texto_de_archivos_sumados(1, datetime(2026, 11, 26, 15, tzinfo=timezone.utc)),
    ]
    for texto in textos:
        assert not re.search(r"\b(versi[oó]n|ronda|entrega) \d", texto, re.I), texto
        assert "versión" not in texto and "Entrega" not in texto, texto


def test_el_comentario_de_archivos_sumados_nombra_el_envio_por_su_fecha():
    from datetime import datetime, timezone

    from app.services.entregas import texto_de_archivos_sumados
    # 26/11 a las 01:30 en UTC es 25/11 en Uruguay.
    assert texto_de_archivos_sumados(1, datetime(2026, 11, 26, 1, 30, tzinfo=timezone.utc), " Faltaba  la historia ") == (
        "Sumé 1 archivo al envío del 25/11: Faltaba la historia")
    assert texto_de_archivos_sumados(3, datetime(2026, 11, 26, 15, tzinfo=timezone.utc)) == (
        "Sumé 3 archivos al envío del 26/11.")
    assert texto_de_archivos_sumados(2, None) == "Sumé 2 archivos a lo que estaba para revisar."


def test_la_campanita_muestra_los_avisos_de_entregas_a_quien_ve_el_calendario():
    def usuario(*permisos):
        return SimpleNamespace(is_superuser=False, permissions=list(permisos))

    aviso = SimpleNamespace(origen_tipo=ORIGEN)
    assert ORIGEN == "calendario_entrega"
    assert _notif_visible(usuario("calendario.view"), aviso)
    assert not _notif_visible(usuario("precios.search"), aviso)
