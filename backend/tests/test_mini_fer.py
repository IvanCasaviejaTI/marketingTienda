"""Mini Fer, el asistente personal (Ivan, 30/12/2026): las reglas puras, sin base ni red.

Lo que se fija acá:
- Mini Fer no llama a ninguna IA desde la plataforma (sin clave API): ni el servicio ni sus rutas importan el SDK de
  Anthropic ni el cliente de la plataforma.
- Las direcciones de un borrador se validan, las fuentes de una respuesta son solo links http(s) y los recuerdos se
  comparan sin tildes ni mayúsculas.
- La memoria no crece sin fin: se va lo más viejo, y lo que ella corrigió es lo último en irse.
- El horario de la rutina (de lunes a viernes, de 8 a 18) y la guía de quien tiene Mini Fer.
Las de permisos, la bandeja y la memoria con una base de verdad están en test_mini_fer_api.py.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import guia
from app.services import mini_fer as mf

BACKEND = Path(__file__).resolve().parent.parent


def test_mini_fer_no_llama_a_ninguna_ia_desde_la_plataforma():
    for archivo in ("app/services/mini_fer.py", "app/api/routes/mini_fer.py", "app/models/mini_fer.py"):
        texto = (BACKEND / archivo).read_text(encoding="utf-8")
        assert "import anthropic" not in texto and "ia_cliente" not in texto, archivo
        assert "ANTHROPIC_API_KEY" not in texto and "messages.create" not in texto, archivo


def test_las_direcciones_se_validan_y_no_se_repiten():
    assert mf.correos(["ana@ejemplo.test", "ANA@ejemplo.test", " beto@otro.test "]) == ["ana@ejemplo.test", "beto@otro.test"]
    assert mf.correos("ana@ejemplo.test; beto@otro.test, ") == ["ana@ejemplo.test", "beto@otro.test"]
    assert mf.correos(None) == [] and mf.correos([]) == []
    for mala in ("ana", "ana@", "@ejemplo.test", "Ana <ana@ejemplo.test>", "ana@ejemplo"):
        with pytest.raises(ValueError):
            mf.correos([mala])
    with pytest.raises(ValueError):
        mf.correos([f"p{i}@ejemplo.test" for i in range(mf.MAX_DESTINATARIOS + 1)])


def test_las_fuentes_son_solo_links_de_internet():
    salida = mf.fuentes([
        {"titulo": "Feriados 2027", "url": "https://www.ejemplo.test/feriados"},
        {"titulo": "otra vez", "url": "https://www.ejemplo.test/feriados"},
        {"titulo": "truco", "url": "javascript:alert(1)"},
        {"titulo": "", "url": "http://sitio.test/a"},
        "no es un dict",
    ])
    assert salida == [{"titulo": "Feriados 2027", "url": "https://www.ejemplo.test/feriados"},
                      {"titulo": "sitio.test", "url": "http://sitio.test/a"}]


def test_el_texto_pierde_los_caracteres_de_control_pero_no_los_renglones():
    assert mf.texto_limpio("Hola\x00 Ana\n\nchau\x07", 100) == "Hola Ana\n\nchau"
    assert mf.una_linea("  muchos\n espacios  ", 100) == "muchos espacios"
    assert mf.texto_limpio("x" * 50, 10) == "x" * 10


def test_los_recuerdos_se_comparan_sin_tildes_ni_mayusculas():
    assert mf.normalizar("Le gusta que le escriban «corto»!") == mf.normalizar("le gusta que le escriban corto")
    assert mf.normalizar("Ánimo") == "animo"
    assert mf.tipo_de_recuerdo("Correccion") == "correccion"
    assert mf.tipo_de_recuerdo("cualquier cosa") == "dato"


def _r(i: int, tipo: str = "dato", dias: int = 0):
    return SimpleNamespace(id=i, tipo=tipo, created_at=datetime(2026, 12, 1, tzinfo=timezone.utc) + timedelta(days=dias),
                           updated_at=None)


def test_la_memoria_no_crece_sin_fin_y_lo_corregido_se_va_ultimo():
    recuerdos = [_r(1, "correccion", 0), _r(2, "dato", 1), _r(3, "estilo", 2), _r(4, "dato", 3)]
    assert mf.a_recortar(recuerdos, tope=4) == []
    assert [r.id for r in mf.a_recortar(recuerdos, tope=2)] == [2, 3]
    # Si no alcanza con lo demás, recién ahí las correcciones más viejas.
    assert [r.id for r in mf.a_recortar(recuerdos, tope=0)] == [2, 3, 4, 1]


def test_el_horario_de_la_rutina_es_de_lunes_a_viernes_de_8_a_18():
    lunes = datetime(2026, 12, 28, 8, 0)
    assert mf.en_horario(lunes) and mf.en_horario(lunes.replace(hour=17, minute=59))
    assert not mf.en_horario(lunes.replace(hour=7, minute=59)) and not mf.en_horario(lunes.replace(hour=18))
    assert not mf.en_horario(datetime(2027, 1, 2, 10, 0))  # sábado


def test_admin_entra_para_probar_y_una_externa_nunca():
    assert mf.es_admin(SimpleNamespace(is_superuser=True, permissions=[]))
    assert mf.es_admin(SimpleNamespace(is_superuser=False, permissions=["platform.admin"]))
    assert not mf.es_admin(SimpleNamespace(is_superuser=False, permissions=["ai.don_tino", "escuadron.contar"]))


def test_la_guia_de_quien_tiene_mini_fer_la_nombra_donde_iba_don_tino():
    usuario = SimpleNamespace(is_superuser=False, permissions=["ai.don_tino", "calendario.view"], mundos=["tienda_inglesa"],
                              es_externo=False, calendario_alcance="todo")
    secciones = guia.secciones_para(usuario, False)
    claves = [s.clave for s in secciones]
    assert "don-tino" in claves
    con = [s.clave for s in guia.con_mini_fer(secciones)]
    assert "mini-fer" in con and "don-tino" not in con and con.index("mini-fer") == claves.index("don-tino")
    # Sin Don Tino, va al final.
    sin = [s for s in secciones if s.clave != "don-tino"]
    assert [s.clave for s in guia.con_mini_fer(sin)][-1] == "mini-fer"
    # Y no es parte de lo que sabe Don Tino.
    assert "Mini Fer" not in guia.como_texto()
    assert guia.SECCION_MINI_FER.ruta == "/mini-fer"


def test_un_item_de_la_bandeja_como_lo_ven_ella_y_la_rutina():
    fila = SimpleNamespace(
        id=7, tipo="borrador", estado="propuesto", texto="Hola Ana, dale.", responde_a_id=3, correo_id="AAMk-1",
        de="Ana <ana@ejemplo.test>", asunto="RE: Presupuesto", importancia="", recibido_at=None,
        para=["ana@ejemplo.test"], cc=[], a_todos=True, adjuntos="", como="", fuentes=[], decidido_at=None,
        resuelto_at=None, nota="", created_at=datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc),
    )
    d = mf.item(fila)
    assert d["id"] == 7 and d["aTodos"] is True and d["respondeA"] == 3 and d["para"] == ["ana@ejemplo.test"]
    assert d["creado"].startswith("2026-12-30T12:00")
