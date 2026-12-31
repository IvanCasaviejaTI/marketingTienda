"""Revisar imagen por imagen (app/services/veredictos.py, 0142): las reglas puras.

Ivan (31/12/2026), con el ejemplo de Tienda Checks: cuatro imágenes, la 1 y la
2 con cambios, la 3 y la 4 aprobadas; «Avanzar»; a la agencia le llega «de los
4 que mandaste, 2 quedaron aprobados y 2 necesitan cambios»; no toca los
aprobados, cambia los otros 2, y cada imagen guarda su historia.
"""
import pytest

from app.services import veredictos as v

A, B, C, D = "ar-1", "ar-2", "ar-3", "ar-4"
TIENDA_CHECKS = [A, B, C, D]


def _controlar(decision, veredictos, marcas=None, comentario=False, conjunto=TIENDA_CHECKS):
    v.controlar(decision, veredictos, conjunto, marcas or {}, comentario, {A: "Check 1", B: "Check 2"})


def test_tienda_checks_dos_con_cambios_y_dos_aprobadas():
    veredictos = {A: ("cambios", None), B: ("cambios", "El precio va en rojo"), C: ("aprobada", None),
                  D: ("aprobada", None)}
    # La 1 tiene una marca; la 2, su comentario: las dos dicen qué cambiar.
    _controlar("cambios", veredictos, marcas={A: 1})
    assert v.decision_de([x for x, _ in veredictos.values()], vino_todo=True) == "cambios"


def test_ninguna_queda_sin_decir():
    with pytest.raises(ValueError, match="Te falta decir qué pasa con 1 imagen"):
        _controlar("cambios", {A: ("cambios", "x"), B: ("aprobada", None), C: ("aprobada", None)})
    with pytest.raises(ValueError, match="con 2 imágenes"):
        _controlar("avanzar", {A: ("aprobada", None), B: ("aprobada", None)})


def test_nada_de_otro_envio_ni_veredictos_raros():
    with pytest.raises(ValueError, match="no es de este envío"):
        _controlar("aprobada", {x: ("aprobada", None) for x in TIENDA_CHECKS + ["ar-otro"]})
    with pytest.raises(ValueError, match="«Aprobada» o «Con cambios»"):
        _controlar("aprobada", {**{x: ("aprobada", None) for x in TIENDA_CHECKS}, A: ("aprobada-con-cambios", None)})


def test_las_marcas_van_solo_en_las_que_tienen_cambios():
    todas = {x: ("aprobada", None) for x in TIENDA_CHECKS}
    with pytest.raises(ValueError, match="«Check 1», que está aprobada"):
        _controlar("cambios", {**todas, B: ("cambios", "x")}, marcas={A: 1})
    with pytest.raises(ValueError, match="no es de este envío"):
        _controlar("cambios", {**todas, B: ("cambios", "x")}, marcas={None: 1})


def test_cada_una_con_cambios_dice_que_cambiar():
    todas = {x: ("aprobada", None) for x in TIENDA_CHECKS}
    with pytest.raises(ValueError, match="Decí qué hay que cambiar en «Check 2»"):
        _controlar("cambios", {**todas, A: ("cambios", None), B: ("cambios", "  ")}, marcas={A: 2})
    # El comentario general alcanza para todas (como «Pedir cambios» de siempre).
    _controlar("cambios", {**todas, A: ("cambios", None), B: ("cambios", None)}, comentario=True)


def test_la_decision_sale_de_los_veredictos():
    todas = {x: ("aprobada", None) for x in TIENDA_CHECKS}
    with pytest.raises(ValueError, match="Ninguna imagen tiene cambios"):
        _controlar("cambios", todas, comentario=True)
    with pytest.raises(ValueError, match="Hay imágenes con cambios"):
        _controlar("aprobada", {**todas, A: ("cambios", "x")})
    with pytest.raises(ValueError, match="Hay imágenes con cambios"):
        _controlar("avanzar", {**todas, A: ("cambios", "x")})
    _controlar("aprobada", todas)
    _controlar("avanzar", todas)
    assert v.decision_de(["aprobada", "aprobada"], vino_todo=True) == "aprobada"
    assert v.decision_de(["aprobada"], vino_todo=False) == "avanzar"


def test_la_clave_de_una_pieza():
    assert v.clave("Header (web)", None, 1920, 416, "imagen") == ("pieza", "header (web)", "")
    assert v.clave("  Header  (web) ", None, 1920, 400, "imagen") == v.clave("header (web)", "", None, None, "imagen")
    # En Destacados, el SKU distingue una de otra.
    assert v.clave("Destacado", "580735", 600, 600, "imagen") != v.clave("Destacado", "580736", 600, 600, "imagen")
    assert v.clave(None, None, 1080, 1080, "imagen") == ("medida", 1080, 1080, "imagen")
    # Sin pieza ni medida (un PDF suelto) no se empareja solo.
    assert v.clave(None, None, None, None, "pdf") is None


def _antes(*filas):
    return [v.DeAntes(i, ("pieza", p, ""), ver) for i, p, ver in filas]


def test_lo_nuevo_reemplaza_lo_que_tenia_cambios_y_lo_aprobado_se_arrastra():
    base = _antes((A, "check 1", "cambios"), (B, "check 2", "cambios"), (C, "check 3", "aprobada"),
                  (D, "check 4", "aprobada"))
    nuevos = [("pieza", "check 2", ""), ("pieza", "check 1", "")]
    pares = v.emparejar(nuevos, base)
    assert pares == {0: B, 1: A}
    assert v.para_arrastrar(base, pares.values()) == [C, D]
    assert v.esperan_reemplazo(base, pares.values()) == []
    # Mandó solo uno: el otro sigue esperando su reemplazo y no se arrastra.
    pares = v.emparejar([("pieza", "check 1", "")], base)
    assert v.para_arrastrar(base, pares.values()) == [C, D]
    assert v.esperan_reemplazo(base, pares.values()) == [B]


def test_si_vuelve_a_mandar_una_aprobada_es_la_siguiente_de_esa_pieza():
    base = _antes((A, "check 1", "cambios"), (C, "check 3", "aprobada"))
    pares = v.emparejar([("pieza", "check 3", ""), ("pieza", "check 1", "")], base)
    assert pares == {0: C, 1: A}
    assert v.para_arrastrar(base, pares.values()) == []


def test_primero_lo_que_eligio_la_agencia_y_con_varias_iguales_por_orden():
    base = _antes((A, "cenefa a4", "cambios"), (B, "cenefa a4", "cambios"), (C, "cenefa a4", "aprobada"))
    # Eligió que la primera nueva reemplaza a la B; la otra va a la A (la que queda con cambios).
    assert v.emparejar([("pieza", "cenefa a4", ""), ("pieza", "cenefa a4", "")], base, {0: B}) == {0: B, 1: A}
    # Lo elegido que no es de antes se ignora; y cada una de antes se reemplaza una vez.
    assert v.emparejar([("pieza", "cenefa a4", "")], base, {0: "ar-otro"}) == {0: A}
    assert v.emparejar([None, ("pieza", "otra", "")], base) == {}
    # Dijo que la nueva no reemplaza a ninguna: no se empareja sola.
    assert v.emparejar([("pieza", "cenefa a4", ""), ("pieza", "cenefa a4", "")], base, {0: v.NINGUNO}) == {1: A}
    tres = [("pieza", "cenefa a4", "")] * 4
    assert v.emparejar(tres, base) == {0: A, 1: B, 2: C}


def test_lo_que_quedo_sin_decir_va_antes_que_lo_aprobado():
    base = _antes((A, "check 1", "aprobada"), (B, "check 1", None))
    assert v.emparejar([("pieza", "check 1", "")], base) == {0: B}


def test_el_origen_y_la_historia_de_una_pieza():
    # Ronda 1: A (con cambios) y C (aprobada). Ronda 2: A2 reemplaza a A, C2
    # es C arrastrada. La agencia mandó otra ronda 2 antes de que la
    # revisaran (A2b, también desde A). Ronda 3: C3 sigue arrastrada.
    anterior = {"A": None, "C": None, "A2": "A", "C2": "C", "A2b": "A", "C3": "C2", "X": None}
    arrastrado = {"C2": True, "C3": True}
    assert v.origen("C3", anterior, arrastrado) == "C"
    assert v.origen("A2", anterior, arrastrado) == "A2"
    assert v.linaje("A2", anterior) == ["A", "A2", "A2b"]
    assert v.linaje("C", anterior) == ["C", "C2", "C3"]
    assert v.linaje("X", anterior) == ["X"]
    # Un ciclo en la base no cuelga nada.
    assert set(v.linaje("P", {"P": "Q", "Q": "P"})) == {"P", "Q"}
    assert v.origen("P", {"P": "Q", "Q": "P"}, {"P": True, "Q": True}) in {"P", "Q"}


def test_el_ultimo_veredicto_de_cada_archivo():
    assert v.ultimo_veredicto([(A, "aprobada"), (B, "aprobada"), (A, "cambios")]) == {A: "cambios", B: "aprobada"}


def test_lo_que_le_llega_a_la_agencia():
    r = v.resumen([(A, False), (B, False), (C, False), (D, False)],
                  {A: "cambios", B: "cambios", C: "aprobada", D: "aprobada"})
    assert r == v.Resumen(mandados=4, aprobados=2, cambios=2, reabiertos=0, aprobados_en_total=2, total=4)
    assert v.frase_del_resumen(r) == (
        "De los 4 que mandaste, 2 quedaron aprobados y 2 necesitan cambios. "
        "Solo hace falta volver a mandar esos 2: lo aprobado queda como está."
    )
    assert v.mensaje_de_veredictos("Lucía", "Tienda Checks", r) == (
        "Lucía revisó «Tienda Checks»: de los 4 que mandaste, 2 quedaron aprobados y 2 necesitan cambios. "
        "Solo hace falta volver a mandar esos 2: lo aprobado queda como está."
    )


def test_la_segunda_vuelta_dice_cuantos_van():
    # Mandó los 2 reemplazos; los otros 2 venían aprobados.
    r = v.resumen([("A2", False), ("B2", False), ("C2", True), ("D2", True)],
                  {"A2": "aprobada", "B2": "cambios", "C2": "aprobada", "D2": "aprobada"})
    assert v.frase_del_resumen(r) == (
        "De los 2 que mandaste, 1 quedó aprobado y 1 necesita cambios. "
        "Solo hace falta volver a mandar ese: lo aprobado queda como está. Ya van 3 de 4 aprobados."
    )
    r = v.resumen([("A3", False), ("B3", True)], {"A3": "aprobada", "B3": "aprobada"})
    assert v.frase_del_resumen(r) == "Lo que mandaste quedó aprobado. Ya van 2 de 2 aprobados."


def test_todo_aprobado_todo_con_cambios_y_lo_reabierto():
    todo_bien = v.resumen([(A, False), (B, False)], {A: "aprobada", B: "aprobada"})
    assert v.frase_del_resumen(todo_bien) == "Los 2 que mandaste quedaron aprobados."
    assert v.mensaje_de_veredictos("Lucía", "Ciberlunes", todo_bien, sigue="Seguí con lo que falta.") == (
        "Lucía revisó «Ciberlunes»: los 2 que mandaste quedaron aprobados. Seguí con lo que falta.")
    todo_mal = v.resumen([(A, False), (B, False)], {A: "cambios", B: "cambios"})
    assert v.frase_del_resumen(todo_mal) == (
        "Los 2 que mandaste necesitan cambios. Te toca corregirlos y volver a mandarlos.")
    uno_mal = v.resumen([(A, False)], {A: "cambios"})
    assert v.frase_del_resumen(uno_mal) == "Lo que mandaste necesita cambios. Te toca corregirlo y volver a mandarlo."
    # Quien revisa reabrió una que venía aprobada y le pidió cambios.
    reabierta = v.resumen([(A, False), (C, True)], {A: "aprobada", C: "cambios"})
    assert v.frase_del_resumen(reabierta) == (
        "Lo que mandaste quedó aprobado. De lo que ya estaba aprobado, 1 necesita cambios. "
        "Solo hace falta volver a mandar ese: lo aprobado queda como está. Por ahora hay 1 aprobado de 2."
    )
