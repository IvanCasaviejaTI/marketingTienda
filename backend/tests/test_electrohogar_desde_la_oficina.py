"""Electrohogar bloquea al servidor: las pantallas lo dicen y se baja desde la oficina (29/12/2026).

Desde por lo menos el 21/12/2026 electrohogar.uy le contesta al servidor de la plataforma (Render,
Estados Unidos) un 202 con su verificación anti-robots en vez de los productos; desde una PC en
Uruguay anda. Ivan, ese día, con su OK:

1. Las pantallas dicen la verdad: una cadena que bloquea al servidor (cualquiera) dice «X no deja
   entrar al servidor de la plataforma», nunca «0 resultados» ni «OK».
2. Electrohogar, como Super en Casa: sale de la búsqueda en vivo y del chequeo diario de las listas
   (sus productos quedan, con el aviso), es excepción del scrapeo de los lunes en el servidor (con su
   porqué en el mail) y las campañas de Valentina la informan «se baja desde la oficina», sin
   alerta ni cartel en la oficina. Su búsqueda queda para probarla el día que deje entrar.

Sitios de mentira: ninguna prueba sale a internet.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from sqlalchemy.dialects import postgresql

from app.models.soporte import CadenaConFalla
from app.services import campanas_competencia as cc
from app.services import soporte_cadenas as sc
from app.services import watchlist_service as ws
from app.services.scraper import live_search as ls

RAIZ = Path(__file__).resolve().parents[2]
SCRIPTS = RAIZ / "backend" / "scripts"
CAMPANAS = SCRIPTS / "campanas"
for _carpeta in (SCRIPTS, CAMPANAS):
    if str(_carpeta) not in sys.path:
        sys.path.insert(0, str(_carpeta))
import campanas_del_dia as cd  # noqa: E402
import chequeo_antes_de_mandar as ch  # noqa: E402
import completar_desde_la_nube as cn  # noqa: E402
import corrida_en_la_plataforma as cp  # noqa: E402
import resumen_del_dia as rd  # noqa: E402
import veredicto_scrapeo as vs  # noqa: E402

FECHA = "2026-12-29"
BLOQUEO_TEXTO = "no deja entrar al servidor de la plataforma"


# ── 1. Las pantallas dicen la verdad ─────────────────────────────────────────

def test_el_bloqueo_se_dice_asi_y_lo_demas_como_siempre():
    assert ls.MOTIVOS["bloqueo"] == BLOQUEO_TEXTO
    assert ls.FallaDeCadena("bloqueo", "HTTP 202").frase("Electrohogar") == f"Electrohogar {BLOQUEO_TEXTO}"
    assert ls.FallaDeCadena("pais").frase("Super en Casa") == (
        "Super en Casa no deja entrar a servidores de fuera de Uruguay, como el de la plataforma")
    assert ls.FallaDeCadena("tiempo").frase("FarmaShop") == "FarmaShop no respondió: no contestó a tiempo"
    assert ls.frase_de_falla("Pigalle", "rarisimo") == "Pigalle no respondió: dio un error"


def test_la_lista_de_las_que_no_respondieron_lleva_la_frase():
    from app.api.routes.precios import _no_respondieron

    salida = _no_respondieron({"ElDorado": ls.FallaDeCadena("bloqueo", "HTTP 403")})
    assert salida == [{"tipo": "bloqueo", "motivo": BLOQUEO_TEXTO, "de_afuera": False, "detalle": "HTTP 403",
                       "cadena": "ElDorado", "nombre": "El Dorado", "frase": f"El Dorado {BLOQUEO_TEXTO}"}]


def test_el_stream_no_dice_ok_de_una_cadena_que_no_respondio():
    """Hasta el 29/12/2026 el registro decía «Electrohogar OK — 0 items» con la cadena bloqueada."""
    fuente = (RAIZ / "backend" / "app" / "api" / "routes" / "precios.py").read_text(encoding="utf-8")
    bloque = fuente[fuente.index("def _run_search"):fuente.index("threading.Thread(target=_run_search")]
    assert "if falla is None:\n" in bloque and bloque.index("if falla is None:") < bloque.index("OK —")
    assert 'f"{nombre_de(cadena)} no respondió' not in bloque  # la frase sale de la falla


def test_valentina_lo_dice_y_al_volver_tambien():
    frase = sc.frase_de_la_busqueda(["Ta-Ta"], {"Pigalle": ls.FallaDeCadena("bloqueo").como_dict()})
    assert f"Pigalle {BLOQUEO_TEXTO}." in frase and "no respondió" not in frase
    from datetime import datetime, timedelta, timezone

    desde = datetime.now(timezone.utc) - timedelta(hours=2)
    falla = CadenaConFalla(cadena="Pigalle", estado=sc.ABIERTA, tipo="bloqueo", detalle="HTTP 202",
                           desde=desde, ultima=desde, veces=1)
    otra = sc.frase_de_lo_completado({}, {"Pigalle": falla})
    assert otra.startswith("Pigalle sigue sin dejar entrar al servidor de la plataforma desde el ")
    assert "sin responder" not in otra


# ── 2. Electrohogar, como Super en Casa ──────────────────────────────────────

def test_sale_de_la_busqueda_en_vivo_pero_su_busqueda_queda(monkeypatch):
    assert set(ls.DESDE_LA_OFICINA) == {ls.SUPERENCASA, "Electrohogar"} and ls._DESDE_LA_OFICINA == list(ls.DESDE_LA_OFICINA)
    assert "Electrohogar" not in ls._CADENAS_DEFAULT and "Electrohogar" not in ls._CADENAS_TODAS
    assert "Electrohogar" in ls._tareas_disponibles("x", Path(".")) and "Electrohogar" in ws._BUSCAR_POR_CADENA
    llamadas = []
    monkeypatch.setattr(ls, "_tareas_disponibles", lambda term, cache_dir: {
        c: ((lambda *a, c=c: llamadas.append(c) or []), (term,)) for c in ls._CADENAS_TODAS + ls._DESDE_LA_OFICINA})
    ls._cache.clear()
    ls.buscar_todas_con_fallas("heladera", Path("."))
    list(ls.buscar_todas_streaming("heladera", Path(".")))
    assert "Electrohogar" not in llamadas and "Fama" in llamadas
    ls._cache.clear()


def test_la_plataforma_no_la_prueba_sola_ni_va_al_escuadron():
    from datetime import datetime, timedelta, timezone

    desde = datetime.now(timezone.utc) - timedelta(hours=3)
    falla = CadenaConFalla(cadena="Electrohogar", estado=sc.ABIERTA, tipo="bloqueo", detalle="HTTP 202",
                           desde=desde, ultima=desde, veces=5)
    assert sc._se_busca("Electrohogar") is False and sc.para_el_escuadron(falla) is False


def test_se_puede_probar_a_mano(monkeypatch):
    import probar_cadena_en_vivo as pcv

    probadas = []
    monkeypatch.setattr(pcv, "probar", lambda cadenas, termino: probadas.extend(cadenas) or [
        {"cadena": c, "anda": True, "productos": 1, "termino": "televisor", "segundos": 0.1} for c in cadenas])
    assert pcv.main(["Electrohogar"]) == 0 and probadas == ["Electrohogar"]


def test_el_front_busca_las_mismas_y_sabe_cuales_se_bajan_desde_la_oficina():
    pagina = (RAIZ / "frontend" / "app" / "(dashboard)" / "precios" / "page.tsx").read_text(encoding="utf-8")
    del_front = json.loads(re.search(r"^const CADENAS_DEFAULT = (\[[^\]]*\]);", pagina, re.M).group(1))
    assert del_front == ["Ta-Ta", "ElDorado", "GDU", "FarmaShop", "Botiga", "Pigalle", "Fama", "Stienda",
                         "CoverCompany", "DIMM", "Zona Tecno", "AMV", "Estación Hogar", "Farmacity", "SanRoque",
                         "ElClon", "Mosca", "Divino", "Sodimac"]
    assert set(del_front) == set(ls._CADENAS_DEFAULT)
    config = (RAIZ / "frontend" / "components" / "precios" / "cadenaConfig.tsx").read_text(encoding="utf-8")
    oficina = json.loads(re.search(r"^export const CADENAS_DESDE_LA_OFICINA = (\[[^\]]*\]);", config, re.M).group(1))
    assert oficina == list(ls.DESDE_LA_OFICINA)
    for idioma, numero in (("es", "19 cadenas"), ("en", "19 chains"), ("pt", "19 redes")):
        textos = json.loads((RAIZ / "frontend" / "lib" / "locales" / f"{idioma}.json").read_text(encoding="utf-8"))
        assert textos["precios"]["chainsCoverage"].startswith(numero), idioma
        assert "{{cadena}}" in textos["precios"]["listas"]["desdeLaOficina"], idioma


def test_el_chequeo_diario_de_las_listas_no_la_mira():
    sql = str(ws._activos().compile(dialect=postgresql.dialect(), compile_kwargs={"literal_binds": True}))
    assert "NOT IN" in sql and "'Electrohogar'" in sql and "'Super en Casa'" in sql


def test_actualizar_ahora_la_saltea():
    fuente = (RAIZ / "backend" / "app" / "api" / "routes" / "relacionados.py").read_text(encoding="utf-8")
    bloque = fuente[fuente.index("async def actualizar("):fuente.index("@router.post(\"/{relacion_id}/fotos\")")]
    assert "if it.tienda not in DESDE_LA_OFICINA" in bloque


def test_los_lunes_es_excepcion_del_servidor_con_su_porque():
    assert "Electrohogar" in vs.CADENAS and "Electrohogar" not in vs.DEL_LUNES
    assert {vs.NOMBRES.get(c, c) for c in vs.NO_DESDE_EL_SERVIDOR} == set(ls.DESDE_LA_OFICINA)
    por_que = vs.NO_DESDE_EL_SERVIDOR["Electrohogar"]
    assert "no deja entrar al servidor" in por_que and por_que.endswith("se baja desde la PC de la oficina")
    sh = (SCRIPTS / "precios_de_la_semana.sh").read_text(encoding="utf-8")
    lunes = re.search(r'^LUNES="([^"]+)"', sh, re.M).group(1).split()
    assert "Electrohogar" not in lunes and len(lunes) == len(vs.DEL_LUNES) == 20


def test_el_mail_de_los_lunes_dice_por_que_no_esta():
    import archivos_del_mail as am

    links = {"archivos": [{"cadena": "Ta-Ta", "archivo": "Ta-Ta.xlsx", "url": "https://x.test/a", "filas": 10,
                           "sucursales": ["Montevideo"], "parte": 1, "partes": 1}],
             "cadenas": {"Ta-Ta": {"filas": 10, "sucursales": 1}}}
    texto, _ = am.armar(links)
    assert "Electrohogar (no deja entrar al servidor de la plataforma" in texto
    assert "Super en Casa (no deja entrar a servidores de fuera de Uruguay" in texto


# ── Las campañas de Valentina ────────────────────────────────────────────────

def test_las_campanas_dicen_se_baja_desde_la_oficina_con_el_mismo_texto_en_todos_lados():
    assert cd.DESDE_LA_OFICINA == {"Electrohogar": BLOQUEO_TEXTO}
    assert rd.DESDE_OFICINA == cd.DESDE_OFICINA == "se baja desde la oficina"
    assert "Electrohogar" in cn.cadenas_esperadas()  # sigue siendo una de las 22


def test_la_corrida_de_la_plataforma_no_la_intenta(monkeypatch, tmp_path):
    """Con --camino plataforma el lector de Electrohogar no corre (ni sale a internet)."""
    import requests

    def sin_red(*_a, **_k):
        raise AssertionError("la corrida de la plataforma no tiene que pedirle nada a Electrohogar")
    monkeypatch.setattr(requests, "get", sin_red)
    monkeypatch.setattr(requests.Session, "request", sin_red)
    cd.main(["--salida", str(tmp_path), "--fecha", FECHA, "--sin-ocr", "--solo-modulos",
             "--solo-cadenas", "Electrohogar", "--camino", "plataforma"])
    datos = json.loads((tmp_path / f"campanas_{FECHA}.json").read_text(encoding="utf-8"))
    assert datos["cadenas"]["Electrohogar"]["estado"] == cd.DESDE_OFICINA
    assert datos["cadenas"]["Electrohogar"]["detalle"] == BLOQUEO_TEXTO
    assert any("Se bajan desde la oficina" in x and "Electrohogar" in x for x in datos["info"])
    assert not any(x.startswith("No se pudo leer hoy") for x in datos["info"])
    aviso = cd.filas_para_excel([], datos["cadenas"])
    assert aviso[0]["promo"].startswith("Se baja desde la oficina") and "⚠️" not in aviso[0]["promo"]


def test_desde_la_nube_si_se_intenta(monkeypatch, tmp_path):
    """Lo de la oficina es por el servidor: desde la nube (completar_desde_la_nube) se prueba. Un
    lector de mentira con el mismo CADENA, que trae una promo."""
    lector = tmp_path / "lector" / "electrohogar.py"
    lector.parent.mkdir()
    lector.write_text('CADENA = "Electrohogar"\nBASE = "https://electrohogar.uy"\n\n\n'
                      'def recolectar(web, hoy):\n'
                      '    from campanas_del_dia import item\n'
                      '    return [item("Electrohogar", "banner", "Promo de prueba")]\n', encoding="utf-8")
    monkeypatch.setattr(cd, "modulos_de_cadenas", lambda: [lector])
    salida = tmp_path / "salida"
    cd.main(["--salida", str(salida), "--fecha", FECHA, "--sin-ocr", "--solo-modulos",
             "--solo-cadenas", "Electrohogar", "--camino", cn.CAMINO_NUBE])
    datos = json.loads((salida / f"campanas_{FECHA}.json").read_text(encoding="utf-8"))
    assert [f["cadena"] for f in datos["promos"]] == ["Electrohogar"]
    assert datos["cadenas"]["Electrohogar"]["estado"] != cd.DESDE_OFICINA


def _dia_con_electrohogar_desde_la_oficina(**kw):
    cadenas = {"Disco": {"filas": 1, "nuevas": 0, "estado": "ok", "detalle": "", "sitio": "", "camino": "plataforma"},
               "Electrohogar": {"filas": 0, "nuevas": 0, "estado": cd.DESDE_OFICINA, "detalle": BLOQUEO_TEXTO,
                                "sitio": "electrohogar.uy", "camino": "plataforma"}}
    promos = [{"cadena": "Disco", "clave": "d1", "promo": "promo", "dias": "", "medio_condicion": "",
               "vigencia": "No indicada", "desde": None, "hasta": None, "posicion": "Carrusel principal 1/2",
               # Con su imagen: un carrusel de GDU sin imágenes no da «listo» (chequeo_antes_de_mandar).
               "orden": 1, "fuente": "", "otras_fuentes": [], "imagen": "https://www.disco.com.uy/b1.jpg",
               "imagen_local": "", "imagen_hash": "",
               "tipo": "", "origen": "Banner de portada", "nota": "", "ocr": ""}]
    return {"fecha": FECHA, "promos": promos, "cadenas": cadenas, "nuevas_hoy": [], "avisos": [], "info": ["Cómo"],
            **kw}


def test_la_corrida_la_anota_aparte_y_no_prende_el_cartel(tmp_path):
    import almacen_campanas as alm

    def scrapeo(argv):
        salida = Path(argv[argv.index("--salida") + 1])
        datos = _dia_con_electrohogar_desde_la_oficina(ocr="OCR desactivado (--sin-ocr)")
        (salida / f"campanas_{FECHA}.json").write_text(json.dumps(datos), encoding="utf-8")
        return 0
    estado = cp.correr(FECHA, tmp_path / "trabajo", alm.AlmacenLocal(tmp_path / "storage"), scrapeo)
    assert estado["no_se_pudo_leer"] == [] and estado["desde_la_oficina"] == ["Electrohogar"]
    oficina = cc.oficina_al_terminar(estado)
    assert oficina["alerta"] == ""  # sin cartel rojo
    assert oficina["entrega"].endswith("(Electrohogar se baja desde la oficina)")
    # Si además falta otra, el cartel es solo por esa.
    otra = cc.oficina_al_terminar({**estado, "no_se_pudo_leer": ["Botiga (HTTP 403)"]})
    assert otra["alerta"] == "No se pudo leer: Botiga"


def test_el_resumen_la_pone_aparte():
    r = rd.resumen(_dia_con_electrohogar_desde_la_oficina(), [])
    assert r["no_se_pudo_leer"] == [] and r["desde_la_oficina"] == [f"Electrohogar ({BLOQUEO_TEXTO})"]


def test_antes_de_mandar_no_falta_ni_avisa_a_ivan_y_el_mail_lo_dice():
    r = ch.chequear(_dia_con_electrohogar_desde_la_oficina(), "ok", {}, ["Disco", "Electrohogar"])
    assert r["listo"] is True and r["faltan"] == [] and r["alerta_a_ivan"] is None
    assert r["desde_la_oficina"] == [{"cadena": "Electrohogar", "motivo": BLOQUEO_TEXTO}]
    assert r["para_el_mail"] == [f"Electrohogar: se baja desde la oficina ({BLOQUEO_TEXTO})"]


def test_si_la_nube_tampoco_puede_sigue_desde_la_oficina():
    plataforma = _dia_con_electrohogar_desde_la_oficina()
    assert "Electrohogar" in cn.faltan(plataforma, ["Disco", "Electrohogar"])["correr"]
    nube = {"fecha": FECHA, "promos": [], "nuevas_hoy": [], "avisos": [], "hosts": [],
            "cadenas": {"Electrohogar": {"filas": 0, "nuevas": 0, "estado": cd.NO_SE_PUDO, "detalle": "HTTP 202",
                                         "sitio": "electrohogar.uy", "camino": cn.CAMINO_NUBE}}}
    unido = cn.unir(plataforma, nube, ["Electrohogar"])
    assert unido["cadenas"]["Electrohogar"]["estado"] == cd.DESDE_OFICINA
    r = ch.chequear(unido, "ok", {}, ["Disco", "Electrohogar"])
    assert r["listo"] is True and r["alerta_a_ivan"] is None
