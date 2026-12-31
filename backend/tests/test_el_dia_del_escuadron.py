"""El día del Escuadrón como equipo (22/12/2026; Ivan: «quiero agentes pensantes… un equipo proactivo»).

- equipo.py (skill el-dia-del-escuadron): qué hay para cada vuelta del día, la reunión (una sola por día, con su
  candado), el candado de construir (de una vuelta, no de un nombre, con su latido), el plan del día (sin las filas de
  ejemplo de la plantilla, y el de ayer), el buzón entre ellos, el presupuesto con la reserva de lo nuestro de verdad,
  quién es dueño de qué, que al cuaderno público no suba nada privado y el archivo del diario. Con git de verdad (un
  remoto en una carpeta): dos que suben a la vez no se pisan y dos vueltas no tienen el mismo candado.
- Lo que el equipo le propone a Ivan lo decide solo él, con un toque (escuadron_pizarra.puede_responder).
- Lo que la gente hace en la plataforma, para que cada dueño la conozca: sin nombres, sin Clientes VIP y sin lo que
  usan menos de 3 personas (escuadron_uso.resumir); para escribirle a alguien, solo gente de Tienda
  (escuadron_uso.contactos); y qué es una cuenta del Escuadrón (no una persona con un permiso). El circuito con la
  base, si hay TEST_DATABASE_URL.

Todo lo que dice «la revisión» es la revisión del PR #252 (22/12/2026).
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import escuadron_pizarra as ep
from app.services import escuadron_uso as uso

RAIZ = Path(__file__).resolve().parents[2]
EQUIPO = RAIZ / ".claude" / "skills" / "el-dia-del-escuadron" / "scripts" / "equipo.py"
PLANTILLA_DEL_ACTA = RAIZ / ".claude" / "skills" / "el-dia-del-escuadron" / "plantillas" / "acta.md"
URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="module")
def eq():
    spec = importlib.util.spec_from_file_location("equipo_del_dia", EQUIPO)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


# El martes 22/12/2026 a las 10:00 de Montevideo (13:00 UTC).
AHORA = datetime(2026, 12, 22, 13, 0, tzinfo=timezone.utc)

ACTA = """# Martes 22/12 · el acta del día
reunion: hecha 2026-12-22T11:05Z

## Lo que hacemos hoy
| # | Qué | Dueño | Con | Tipo | Tamaño | Por qué |
|---|---|---|---|---|---|---|
| 1 | La Validación de RRSS no sube placas | ramiro | bruno | urgente | chico | La usa redes todos los días |
| 2 | Contestar por el filtro de Entregas | sofia | | gente | chico | Espera desde el viernes |
| 3 | Los botones de Cenefas, parejos | lucia | bruno | nuestro | mediano | Su compromiso de la semana |

## Para la noche
- Lo profundo: el rendimiento de Listas.
"""

LIBRE = {"quien": ""}


def _presupuesto(eq, estado="normal"):
    return {"estado": estado, "se_puede": list({"normal": eq.TIPOS, "ajustado": ("urgente", "gente"),
                                                "parado": ()}[estado])}


def _decidir(eq, **cambios):
    base = dict(hora=10, dia=2, acta=ACTA, estados={}, candado=LIBRE, mails=0, pedidos=0, consultas=0,
                presupuesto=_presupuesto(eq), ahora=AHORA)
    base.update(cambios)
    return eq.decidir(**base)


# ---------------------------------------------------------------------------
# Qué hay para cada vuelta del día
# ---------------------------------------------------------------------------

def test_sin_nada_para_hacer_la_vuelta_queda_atenta_al_correo(eq):
    plan_hecho = {n: {"cuando": AHORA, "estado": "hecho", "quien": "x", "detalle": ""} for n in (1, 2, 3)}
    d = _decidir(eq, estados=plan_hecho)
    assert d["seguir"] is False and d["hacer"] == []


def test_la_gente_va_primero_y_despues_el_plan_del_dia(eq):
    d = _decidir(eq, mails=2, pedidos=1, consultas=1)
    assert d["hacer"] == ["correo", "consultas", "pizarra", "plan_del_dia"]
    assert d["primera_del_plan"]["n"] == 1


def test_si_no_pudo_mirar_el_correo_o_la_pizarra_sigue_igual(eq):
    assert _decidir(eq, mails=None, pedidos=None)["hacer"][:2] == ["correo", "pizarra"]


def test_sin_reunion_hoy_la_hace_la_primera_vuelta_y_no_inventa_un_plan(eq):
    d = _decidir(eq, hora=8, acta=None)
    assert d["hacer"] == ["reunion"]
    # Una reunión cuya vuelta se cortó (su candado sin latido hace más de 70 minutos) se vuelve a hacer.
    sin_hacer = ACTA.replace("reunion: hecha 2026-12-22T11:05Z", "")
    colgada = {"quien": "manana", "vuelta": "v1", "desde": "2026-12-22T10:16Z", "latido": "2026-12-22T11:40Z"}
    assert _decidir(eq, hora=10, acta=sin_hacer, reunion=colgada)["hacer"] == ["reunion"]
    # De tarde ya no: se hace lo de la gente.
    assert _decidir(eq, hora=15, acta=None, mails=1)["hacer"] == ["correo"]


def test_con_la_reunion_en_curso_no_se_construye_y_la_plantilla_no_es_un_plan(eq):
    """La revisión: la mañana sube el acta con la plantilla y, a las 8, con la reunión todavía en curso, la vuelta del
    día salía a construir la fila de ejemplo («<qué>», dueño «<clave>»)."""
    plantilla = PLANTILLA_DEL_ACTA.read_text(encoding="utf-8")
    assert eq.plan_del_acta(plantilla) == []
    con_ejemplos = ACTA.replace("| 3 | Los botones", "| 4 | <qué> | <clave> | <claves> | urgente | chico | <…> |\n"
                                "| 3 | Los botones")
    assert [c["n"] for c in eq.plan_del_acta(con_ejemplos)] == [1, 2, 3]
    # La vuelta de las 8: la mañana tiene el candado de la reunión, con su latido de hace 10 minutos.
    en_curso = {"quien": "manana", "vuelta": "m1", "desde": "2026-12-22T10:16Z", "latido": "2026-12-22T10:50Z"}
    a_las_8 = datetime(2026, 12, 22, 11, 0, tzinfo=timezone.utc)
    sin_hacer = ACTA.replace("reunion: hecha 2026-12-22T11:05Z", "reunion: hecha <AAAA-MM-DDTHH:MMZ>")
    d = _decidir(eq, hora=8, acta=sin_hacer, reunion=en_curso, ahora=a_las_8, mails=1)
    assert d["hacer"] == ["correo"] and d["reunion"] == "en_curso"
    assert d["primera_del_plan"] is None and "plan_del_dia" not in d["hacer"]
    # La plantilla tal cual, también.
    d = _decidir(eq, hora=8, acta=plantilla, reunion=en_curso, ahora=a_las_8)
    assert d["hacer"] == [] and d["primera_del_plan"] is None
    # Recién con «reunion: hecha <UTC>» se construye.
    assert "plan_del_dia" in _decidir(eq, hora=9, acta=ACTA, reunion=en_curso)["hacer"]


def test_los_viernes_la_retro_va_a_las_16_y_a_las_17_lo_del_dia_y_esas_vueltas_no_construyen(eq):
    """La revisión: con la retro a las 17, la vuelta de las 18 arrancaba con la retro todavía corriendo y «La semana»
    salía sin sus números."""
    assert _decidir(eq, hora=17, dia=2)["hacer"] == ["lo_del_dia"]
    viernes_16 = _decidir(eq, hora=16, dia=5, mails=1, pedidos=2)
    assert viernes_16["hacer"] == ["retro", "correo"]
    assert _decidir(eq, hora=16, dia=4)["hacer"] == ["plan_del_dia"]                  # los jueves, un día más
    d = _decidir(eq, hora=17, dia=5, mails=1)
    assert d["hacer"] == ["lo_del_dia", "correo"] and "plan_del_dia" not in d["hacer"]


def test_a_las_17_y_a_las_18_no_se_construye_tampoco_un_pedido(eq):
    """La revisión: con pedidos aprobados, la vuelta de las 18 sumaba «pizarra» y podía construir hasta las 20:30."""
    d = _decidir(eq, hora=18, pedidos=2)
    assert d["hacer"] == ["para_la_noche", "cierre"]
    assert any("vuelta siguiente" in p for p in d["por"])
    assert "pizarra" not in _decidir(eq, hora=17, pedidos=1)["hacer"]
    assert "pizarra" in _decidir(eq, hora=16, dia=3, pedidos=1)["hacer"]


def test_con_el_candado_tomado_no_se_construye_y_con_el_latido_viejo_se_libera(eq):
    tomado = {"quien": "bruno", "vuelta": "v10", "que": "lo 1", "desde": "2026-12-22T12:30Z",
              "latido": "2026-12-22T12:40Z"}
    d = _decidir(eq, candado=tomado, mails=1)
    assert d["hacer"] == ["correo"] and not d["candado_libre"]
    assert any("candado lo tiene bruno" in p for p in d["por"])
    viejo = {**tomado, "latido": "2026-12-22T11:40Z"}           # 80 minutos sin latido: esa vuelta se cortó
    assert "plan_del_dia" in _decidir(eq, candado=viejo)["hacer"]


def test_lo_tomado_por_una_vuelta_que_se_corto_vuelve_a_estar_disponible(eq):
    estados = eq.ultimos_estados(
        "utc\tn\testado\tquien\tdetalle\n"
        "2026-12-22T11:10Z\t1\ttomado\tramiro\tla de las 8\n"
        "2026-12-22T12:50Z\t2\ttomado\tsofia\tla de las 9\n"
        "2026-12-22T12:55Z\t3\thecho\tlucia\t\n")
    libres = eq.disponibles(eq.plan_del_acta(ACTA), estados, AHORA)
    assert [(c["n"], c.get("a_medias", False)) for c in libres] == [(1, True)]


def test_el_presupuesto_ajustado_deja_lo_urgente_y_la_gente_y_parado_solo_el_correo(eq):
    ajustado = _decidir(eq, presupuesto=_presupuesto(eq, "ajustado"),
                        estados={1: {"cuando": AHORA, "estado": "hecho", "quien": "", "detalle": ""}})
    assert ajustado["primera_del_plan"]["n"] == 2          # la 3 es de lo nuestro y ya no queda reserva
    parado = _decidir(eq, presupuesto=_presupuesto(eq, "parado"), mails=1, pedidos=3, consultas=2)
    assert parado["hacer"] == ["correo"]


def _semana(eq, rutina=0, afuera=0, nuestro=0, fija=0):
    return {"minutos": rutina + afuera + nuestro, "subagentes": 0, "opus": 0,
            "por_bolsa": {"rutina": rutina, "afuera": afuera, "nuestro": nuestro, "fija": fija}}


def test_las_cuentas_del_presupuesto(eq):
    tsv = "\n".join([
        eq.CABECERA_PRESUPUESTO,
        "2026-12-18\tnoche\tafuera\tbruno\tlo del viernes\t500\t9\t3",   # la semana pasada: no cuenta
        "2026-12-21\tmanana\trutina\tramiro\tla prueba\t25\t1\t0",
        "2026-12-21\tdia\tafuera\tbruno\tun pedido\t600\t6\t2",
        "2026-12-21\tdia\tnuestro\tlucia\tsu compromiso\t250\t4\t1",
        "2026-12-21\tcampanas\tfija\tvalentina\tlas campañas\t40\t2\t0",  # lo fijo de Valentina no cuenta
    ])
    t = eq.sumar_presupuesto(tsv, date(2026, 12, 21))
    assert t["minutos"] == 875 and t["subagentes"] == 11 and t["opus"] == 3 and t["por_bolsa"]["fija"] == 40
    va = eq.como_va(t)
    # Las otras (rutina y afuera) van 625 de su tope de 810: menos del 80 %. De lo nuestro quedan 20 minutos.
    assert va["estado"] == "normal" and va["otras_min"] == 625 and va["reserva_nuestro_queda_min"] == 20
    assert va["se_puede"] == ["urgente", "gente", "atrasado", "nuestro"]


def test_la_reserva_de_lo_nuestro_se_puede_usar_entera(eq):
    """La revisión: con el corte del 80 % del total, de las 4 h 30 reservadas quedaban 54 minutos sin poder usarse y,
    con la guía de cada día, todas las semanas el viernes quedaba en «ajustado» y casi «parado»."""
    assert eq.TOPE_OTRAS_MIN == 810 and eq.RESERVA_NUESTRO_MIN == 270
    # Las otras se comieron su tope (13 h 30): queda solo lo nuestro, y entera.
    va = eq.como_va(_semana(eq, rutina=400, afuera=410))
    assert va["estado"] == "solo_lo_nuestro" and va["se_puede"] == ["nuestro"]
    assert va["reserva_nuestro_queda_min"] == 270
    # Usada la reserva entera, recién ahí se para (18 h justas).
    va = eq.como_va(_semana(eq, rutina=400, afuera=410, nuestro=270))
    assert va["estado"] == "parado" and va["usado_min"] == eq.TOPE_MIN
    # Antes del tope de las otras, «ajustado» (80 % de 810 = 648) deja lo urgente, la gente y lo nuestro.
    va = eq.como_va(_semana(eq, rutina=385, afuera=300, nuestro=100))
    assert va["estado"] == "ajustado" and va["se_puede"] == ["urgente", "gente", "nuestro"]
    # La guía de EQUIPO.md (rutina 6 h 25, de día 30 min y de noche 1 h 15, con la reserva entera): una semana
    # normal termina «normal», con las otras por debajo del 80 % de su tope.
    rutina = 5 * 25 + 4 * 15 + 30 + 5 * 15 + 5 * 10 + 45
    construir = 5 * 30 + 5 * 75
    guia = _semana(eq, rutina=rutina, afuera=construir - 270, nuestro=270)
    va = eq.como_va(guia)
    assert rutina == 385 and guia["minutos"] == 910 and va["estado"] == "normal"


def test_el_buzon_entre_ellos(eq):
    tsv = "\n".join([
        eq.CABECERA_BUZON,
        "1-ramiro\t2026-12-22T12:00Z\tramiro\tlucia\tconsulta\t¿Con borde?\t",
        "2-sofia\t2026-12-22T12:05Z\tsofia\tlucia\tnota\tAlguien de marketing preguntó por las cenefas\t",
        "3-lucia\t2026-12-22T12:10Z\tlucia\t\trespuesta\tSin borde\t1-ramiro",
        "4-tomas\t2026-12-22T12:20Z\ttomas\tbruno\tconsulta\t¿Migración?\t",
    ])
    assert [b["id"] for b in eq.buzon_abierto(tsv)] == ["2-sofia", "4-tomas"]
    assert [b["id"] for b in eq.buzon_abierto(tsv, "lucia")] == ["2-sofia"]


def test_el_plan_de_ayer_es_el_del_ultimo_dia_habil(eq):
    """La revisión: la mesa pedía «equipo.py plan de ayer» y `plan` leía siempre el de hoy (la plantilla)."""
    assert eq.dia_habil_anterior(date(2026, 12, 22)) == date(2026, 12, 21)     # el martes, el lunes
    assert eq.dia_habil_anterior(date(2026, 12, 21)) == date(2026, 12, 18)     # el lunes, el viernes
    assert eq._fecha("ayer", datetime(2026, 12, 21, 13, 0, tzinfo=timezone.utc)) == date(2026, 12, 18)
    assert eq._fecha("2026-12-01", AHORA) == date(2026, 12, 1) and eq._fecha("hoy", AHORA) == date(2026, 12, 22)
    with pytest.raises(SystemExit):
        eq._fecha("anteayer", AHORA)


# ---------------------------------------------------------------------------
# Quién es dueño de qué
# ---------------------------------------------------------------------------

def test_cada_uno_tiene_lo_suyo_y_lo_que_no_tiene_dueno_es_de_sofia(eq):
    duenos = eq.cargar_duenos()
    assert set(duenos["areas"].values()) == set(eq.AGENTES)
    assert set(duenos["rutas"].values()) | set(duenos["acciones"].values()) | set(duenos["ia"].values()) <= set(eq.AGENTES)
    casos = {"rrss": "ramiro", "/colocacion": "bruno", "/colocacion?x=1": "bruno", "/home": "martina",
             "calendario.copiar": "sofia", "cenefas.job.create": "lucia", "rrss_ramiro": "ramiro",
             "tinin_cenefas": "lucia", "algo.que.no.existe": "sofia", "/ruta-nueva": "sofia", "otras": "sofia"}
    assert {c: eq.dueno_de(c, duenos) for c in casos} == casos


def test_clientes_vip_no_va_a_la_mesa(eq):
    """La revisión: duenos.json mandaba lo de Clientes VIP a la parte de Valentina en la mesa (y de ahí al acta)."""
    duenos = eq.cargar_duenos()
    assert "clientes-vip" not in duenos["areas"] and duenos["confidenciales"] == {"clientes-vip": "valentina"}
    assert not [k for k in (*duenos["acciones"], *duenos["ia"]) if k.startswith("clientes_vip")]
    assert eq.lo_que_anota_el_registro("clientes-vip", duenos) is None
    assert eq.lo_que_anota_el_registro("clientes_vip.datos", duenos) is None


def test_cada_area_del_mapa_de_pruebas_tiene_dueno(eq):
    """El mapa de pruebas (skill prueba-de-punta-a-punta) y esta tabla dicen las mismas áreas."""
    mapa = RAIZ / "backend" / "app" / "data" / "mapa_de_pruebas.json"
    if not mapa.exists():
        pytest.skip("El mapa de pruebas todavía no está en esta rama.")
    duenos = eq.cargar_duenos()
    areas = {a["clave"] for a in json.loads(mapa.read_text(encoding="utf-8"))["areas"]}
    assert areas <= set(duenos["areas"]) | set(duenos["confidenciales"])


def test_contactos_busca_con_lo_que_anota_el_registro_de_cada_area(eq):
    """La revisión: `contactos rrss`, `medios` o `tablero` daban siempre [] (el registro no anota esos prefijos) y
    `contactos productos-ti`, 422 por el guion."""
    duenos = eq.cargar_duenos()
    assert eq.lo_que_anota_el_registro("medios", duenos) == ["connection"]
    assert eq.lo_que_anota_el_registro("productos-ti", duenos) == ["fichas"]
    assert eq.lo_que_anota_el_registro("convertidor", duenos)[0] == "cenefas.diccionario"
    assert eq.lo_que_anota_el_registro("calendario", duenos) == ["calendario"]
    # Un área que todavía no deja rastro lo dice (no un [] que parece «nadie la usa»).
    assert eq.lo_que_anota_el_registro("redexpres", duenos) is None and eq.lo_que_anota_el_registro("tablero", duenos) is None
    # Validación de RRSS y Mis tareas anotan desde #299 (rrss.*, tareas.*).
    assert eq.lo_que_anota_el_registro("rrss", duenos) == ["rrss"]
    assert eq.lo_que_anota_el_registro("tareas", duenos) == ["tareas"]
    # Una acción del registro tal cual, también.
    assert eq.lo_que_anota_el_registro("watchlist", duenos) == ["watchlist"]
    for prefijos in [v for k, v in duenos["registro"].items() if not k.startswith("_")]:
        for prefijo in prefijos:
            assert uso.normalizar_area(prefijo) == prefijo.replace("-", "_")


def test_el_uso_se_reparte_por_dueno(eq):
    resumen = {"areas": [{"area": "cenefas", "veces": 30, "personas": 4}, {"area": "user", "veces": 12, "personas": 9},
                         {"area": "otras", "veces": 5, "personas": 2}],
               "ia": {"funciones": [{"funcion": "rrss_ramiro", "veces": 8, "usd": 1.2, "personas": 3}]}}
    por = eq.uso_por_dueno(resumen, eq.cargar_duenos())
    assert por["lucia"]["areas"][0]["area"] == "cenefas" and por["martina"]["areas"][0]["area"] == "user"
    assert por["ramiro"]["ia"][0]["funcion"] == "rrss_ramiro" and por["tomas"] == {"areas": [], "ia": []}
    assert por["sofia"]["areas"][0]["area"] == "otras"


def test_pedidos_para_mover_no_cuenta_lo_de_claude_con_ivan(eq):
    lista = {"anotado": [{"plan": ""}, {"plan": "1. algo", "respuesta": "Que filtre por local"}, {"plan": "1. listo"},
                         {"plan": "lo_construye: Claude con Ivan\n\nEtapa 5"}],
             "aprobado": [{"plan": "1."}, {"plan": "lo_construye: Claude con Ivan"}],
             "para_ivan": [{"plan": "1."}]}
    assert eq.pedidos_para_mover(lista) == 3


# ---------------------------------------------------------------------------
# Lo privado no va al cuaderno público
# ---------------------------------------------------------------------------

def test_lo_privado_se_encuentra_en_lo_que_se_va_a_subir(eq):
    lineas = [("cuaderno/equipo/lucia.md", 12, "- 22/12 · le pregunté a Ana Pérez (ana.perez@tiendainglesa.com.uy)"),
              ("cuaderno/CEREBRO.md", 40, "- 22/12 · Lucía arregló los botones de Cenefas"),
              ("cuaderno/CEREBRO.md", 41, "- la cuenta de la copia es equipo-nocturno@example.com"),
              ("cuaderno/equipo/bruno.md", 3, "- hablé con ANA PEREZ sobre el filtro")]
    hallado = eq.privado_en(lineas, ["Ana Pérez", "Lucía"])
    assert [(h["archivo"], h["linea"], h["que"]) for h in hallado] == [
        ("cuaderno/equipo/lucia.md", 12, "una dirección de mail"),
        ("cuaderno/equipo/lucia.md", 12, "el nombre de alguien de `contactos`"),
        ("cuaderno/equipo/bruno.md", 3, "el nombre de alguien de `contactos`")]
    assert "@" not in json.dumps(hallado)
    diff = ("diff --git a/cuaderno/x.md b/cuaderno/x.md\n+++ b/cuaderno/x.md\n@@ -3,0 +4,2 @@\n+uno\n+dos\n"
            "+++ b/cuaderno/y.tsv\n@@ -0,0 +1 @@\n+tres\n")
    assert eq._lineas_agregadas(diff) == [("cuaderno/x.md", 4, "uno"), ("cuaderno/x.md", 5, "dos"),
                                          ("cuaderno/y.tsv", 1, "tres")]


def test_el_presupuesto_de_clientes_vip_no_dice_que_se_hizo(eq, dos_copias, monkeypatch):
    """La revisión: la vuelta de Clientes VIP anotaba en el presupuesto público el texto que quisiera (`--que`)."""
    a, _ = dos_copias
    monkeypatch.setattr(eq, "VISTOS", a.parent / "vistos.json")
    assert eq.main(["--cuaderno", str(a), "anotar", "--rutina", "vip", "--bolsa", "fija", "--quien", "valentina",
                    "--que", "Informe del mes: 14 clientes en riesgo, contesté a alguien", "--minutos", "30"]) == 0
    with pytest.raises(SystemExit):
        eq.main(["--cuaderno", str(a), "anotar", "--rutina", "dia", "--bolsa", "afuera", "--quien", "bruno",
                 "--que", "Le contesté a ana@tiendainglesa.com.uy", "--minutos", "10"])
    with pytest.raises(SystemExit):
        eq.main(["--cuaderno", str(a), "buzon", "dejar", "--de", "lucia", "--para", "bruno", "--texto",
                 "escribile a ana@tiendainglesa.com.uy"])
    presupuesto = (a / "cuaderno" / "presupuesto.tsv").read_text(encoding="utf-8")
    assert "\tvip\tfija\tvalentina\tClientes VIP\t30\t" in presupuesto and "riesgo" not in presupuesto
    assert "ana@" not in presupuesto and not (a / "cuaderno" / "equipo" / "buzon.tsv").exists()


def test_subir_no_publica_una_direccion_ni_un_nombre_de_contactos(eq, dos_copias, monkeypatch):
    """La revisión: todo lo del cuaderno se subía con `git add -A` y push, sin mirar, y la sesión tiene en contexto
    nombres y mails reales (los de `contactos` y los del correo)."""
    a, b = dos_copias
    monkeypatch.setattr(eq, "VISTOS", a.parent / "vistos.json")
    eq._recordar_vistos([{"nombre": "Ana Pérez", "correo": "x"}])
    libreta = a / "cuaderno" / "equipo" / "lucia.md"
    libreta.parent.mkdir(parents=True, exist_ok=True)
    libreta.write_text("# La libreta de Lucía\n\n- 22/12 · le pregunté a Ana Pérez por el filtro\n", encoding="utf-8")
    assert eq.subir(a, "la libreta") == 6
    # No quedó en ningún commit: lo de la copia sigue ahí, sin subir, para corregirlo.
    _g("fetch", "-q", "origin", cwd=b)
    assert "lucia.md" not in _g("ls-tree", "-r", "--name-only", "origin/equipo-nocturno/cuaderno", cwd=b).stdout
    assert "Ana Pérez" in libreta.read_text(encoding="utf-8")
    assert _g("log", "--oneline", "origin/equipo-nocturno/cuaderno..HEAD", cwd=a).stdout.strip() == ""
    # Una dirección de mail en un commit que no se subió tampoco pasa, y no queda en la historia.
    libreta.write_text("# La libreta de Lucía\n\n- 22/12 · le pregunté a alguien de cenefas\n", encoding="utf-8")
    with (a / "cuaderno" / "CEREBRO.md").open("a", encoding="utf-8") as f:
        f.write("- 22/12 · nos escribió x@tiendainglesa.com.uy\n")
    _g("add", "-A", cwd=a)
    _g("commit", "-q", "-m", "a mano", cwd=a)
    assert eq.subir(a, "el diario") == 6
    assert _g("log", "--oneline", "origin/equipo-nocturno/cuaderno..HEAD", cwd=a).stdout.strip() == ""
    # Sin lo privado, sube.
    (a / "cuaderno" / "CEREBRO.md").write_text("# 🧠 El cerebro\n\n## El diario\n- 21/12: empezamos\n- 22/12 · nos "
                                               "escribió alguien de cenefas\n", encoding="utf-8")
    assert eq.subir(a, "sin lo privado") == 0


# ---------------------------------------------------------------------------
# El archivo del diario (la retro de los viernes)
# ---------------------------------------------------------------------------

def test_el_diario_viejo_pasa_al_archivo_sin_tocar_las_ultimas_lineas(eq):
    """La revisión: CEREBRO.md se junta con merge=union y la retro le sacaba el diario viejo: si el recorte quedaba
    pegado a lo que otra vuelta agregaba al final, la mezcla lo revivía. Se saca solo un tramo del principio y quedan
    siempre las últimas líneas."""
    cerebro = "\n".join([
        "# 🧠 El cerebro del Escuadrón", "",
        "- Presentación del equipo enviada (26/11/2026), firmada por Sofía.",
        "- 26/11/2026 · Ivan preguntó por las imágenes.",
        "- 27/11/2026 · **Noche de varias mejoras**:", "  - Sofía (recorrido): …", "",
        "## 27/11/2026 · Ivan, por mail", "", "- Dijo «Ok a todos los cambios».",
        "- 30/11 · la primera noche corta.",
        "- 01/12/2026 · Ivan pidió las palabras clave.", "- 21/12: empezamos",
        "- 22/12 · Ramiro probó RRSS", ""]) + "\n"
    nuevo, por_mes = eq.archivar_diario(cerebro, "2026-12", dejar=2)
    assert list(por_mes) == ["2026-11"]
    assert por_mes["2026-11"][0].startswith("- Presentación") and por_mes["2026-11"][-1] == "- 30/11 · la primera noche corta."
    assert nuevo.splitlines()[:3] == ["# 🧠 El cerebro del Escuadrón", "", "## El diario"]
    assert "- 01/12/2026 · Ivan pidió las palabras clave." in nuevo and "Presentación" not in nuevo
    # Las últimas líneas quedan aunque sean de un mes pasado, y una entrada no se corta por la mitad.
    nuevo, por_mes = eq.archivar_diario(cerebro, "2027-01", dejar=6)
    assert "- 01/12/2026 · Ivan pidió las palabras clave." in nuevo and "- 22/12 · Ramiro probó RRSS" in nuevo
    assert "  - Sofía (recorrido): …" in por_mes["2026-11"]
    # Con «Lo que sabemos» arriba, eso no se toca; y una segunda pasada no saca nada más.
    con_lo_que_sabemos = cerebro.replace("\n\n- Presentación", "\n\n## Lo que sabemos\n\n- Una lección (20/12/2026)\n\n"
                                         "## El diario\n\n- Presentación", 1)
    nuevo, _ = eq.archivar_diario(con_lo_que_sabemos, "2026-12", dejar=2)
    assert "## Lo que sabemos\n\n- Una lección (20/12/2026)" in nuevo
    assert eq.archivar_diario(nuevo, "2026-12", dejar=2)[1] == {}


# ---------------------------------------------------------------------------
# El cuaderno con git de verdad: nadie pisa a nadie
# ---------------------------------------------------------------------------

def _g(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, encoding="utf-8")


@pytest.fixture()
def dos_copias(tmp_path, monkeypatch):
    if not shutil.which("git"):
        pytest.skip("Sin git")
    for k, v in {"GIT_AUTHOR_NAME": "Escuadrón", "GIT_AUTHOR_EMAIL": "escuadron@prueba.test",
                 "GIT_COMMITTER_NAME": "Escuadrón", "GIT_COMMITTER_EMAIL": "escuadron@prueba.test"}.items():
        monkeypatch.setenv(k, v)
    remoto = tmp_path / "remoto.git"
    _g("init", "-q", "--bare", str(remoto), cwd=tmp_path)
    semilla = tmp_path / "semilla"
    _g("init", "-q", "-b", "equipo-nocturno/cuaderno", str(semilla), cwd=tmp_path)
    (semilla / "cuaderno").mkdir()
    (semilla / "cuaderno" / "CEREBRO.md").write_text("# 🧠 El cerebro\n\n## El diario\n- 21/12: empezamos\n",
                                                     encoding="utf-8")
    _g("add", "-A", cwd=semilla)
    _g("commit", "-q", "-m", "semilla", cwd=semilla)
    _g("remote", "add", "origin", str(remoto), cwd=semilla)
    _g("push", "-q", "origin", "equipo-nocturno/cuaderno", cwd=semilla)
    copias = []
    for nombre in ("a", "b"):
        destino = tmp_path / nombre
        _g("clone", "-q", "-b", "equipo-nocturno/cuaderno", str(remoto), str(destino), cwd=tmp_path)
        copias.append(destino)
    return copias


def test_dos_que_escriben_el_diario_a_la_vez_se_juntan_sin_chocar(eq, dos_copias):
    a, b = dos_copias
    with (a / "cuaderno" / "CEREBRO.md").open("a", encoding="utf-8") as f:
        f.write("- 22/12 (la mañana): Ramiro probó RRSS\n")
    with (b / "cuaderno" / "CEREBRO.md").open("a", encoding="utf-8") as f:
        f.write("- 22/12 (el día): Lucía arregló los botones\n")
    eq._agregar(a / "cuaderno" / "presupuesto.tsv", eq.CABECERA_PRESUPUESTO, "2026-12-22\tmanana\trutina\tramiro\tla prueba\t25\t1\t0")
    eq._agregar(b / "cuaderno" / "presupuesto.tsv", eq.CABECERA_PRESUPUESTO, "2026-12-22\tdia\tnuestro\tlucia\tbotones\t40\t2\t1")
    assert eq.subir(a, "la mañana") == 0
    assert eq.subir(b, "el día") == 0                        # GitHub ya tenía lo de A: se juntan, no chocan
    _g("pull", "-q", "--rebase", cwd=a)
    cerebro = (a / "cuaderno" / "CEREBRO.md").read_text(encoding="utf-8")
    assert "Ramiro probó RRSS" in cerebro and "Lucía arregló los botones" in cerebro
    presupuesto = (a / "cuaderno" / "presupuesto.tsv").read_text(encoding="utf-8")
    assert "la prueba" in presupuesto and "botones" in presupuesto


def test_el_candado_es_de_una_vuelta_y_vence_sin_latido(eq, dos_copias):
    a, b = dos_copias
    assert eq.candado(a, "tomar", "bruno", "El filtro (plan del día, 2)", AHORA) == 0
    assert eq.candado(b, "tomar", "lucia", "Los botones (3)", AHORA + timedelta(minutes=5)) == 3   # ocupado
    assert eq.candado(a, "latido", None, None, AHORA + timedelta(minutes=50)) == 0
    assert eq.candado(b, "tomar", "lucia", "Los botones (3)", AHORA + timedelta(minutes=100)) == 3  # latido de hace 50
    # Sin latido por más de 70 minutos, la vuelta de Bruno se cortó: Lucía lo puede tomar.
    assert eq.candado(b, "tomar", "lucia", "Los botones (3)", AHORA + timedelta(minutes=125)) == 0
    assert eq.candado(a, "latido", None, None, AHORA + timedelta(minutes=126)) == 4                # ya no es suyo
    assert eq.candado(b, "soltar", None, None, AHORA + timedelta(minutes=140)) == 0
    assert eq.candado(a, "tomar", "bruno", "El filtro, de nuevo", AHORA + timedelta(minutes=141)) == 0


def test_dos_vueltas_con_el_mismo_nombre_no_tienen_el_candado_a_la_vez(eq, dos_copias):
    """La revisión: con --quien bruno (todo pedido se construye así), la vuelta de las 11 tomaba el candado de la de las
    10 y, cuando la de las 10 soltaba, le sacaba el candado a la de las 11 mientras construía."""
    a, b = dos_copias                                    # a: la vuelta de las 10; b: la de las 11
    assert eq.candado(a, "tomar", "bruno", "Pedido #12", AHORA) == 0
    assert eq.candado(b, "tomar", "bruno", "Pedido #13", AHORA + timedelta(minutes=60)) == 3
    assert eq.candado(b, "soltar", None, None, AHORA + timedelta(minutes=61)) == 4             # no es de la de las 11
    assert eq.candado(b, "latido", None, None, AHORA + timedelta(minutes=62)) == 4
    assert eq.candado(a, "latido", None, None, AHORA + timedelta(minutes=63)) == 0             # la de las 10 lo sigue
    assert eq.candado(a, "soltar", None, None, AHORA + timedelta(minutes=70)) == 0
    assert eq.candado(b, "tomar", "bruno", "Pedido #13", AHORA + timedelta(minutes=71)) == 0
    # La copia de cada vuelta no se tocó: el candado vive en una copia aparte.
    assert _g("status", "--porcelain", cwd=a).stdout.strip() == ""


def test_sostener_hace_el_latido_mientras_la_vuelta_vive_y_para_al_soltar(eq):
    """La revisión: un paso de un solo subagente (Bruno programando, las cinco capas de Ramiro) pasa los 70 minutos sin
    latido y el candado vencía con la vuelta trabajando. `sostener` corre en segundo plano."""
    reloj = {"t": 0.0}
    latidos = []

    def dormir(segundos):
        reloj["t"] += segundos

    def latido():
        latidos.append(reloj["t"])
        return 4 if len(latidos) == 5 else 0               # al quinto, la vuelta ya lo soltó

    assert eq.sostener(latido, 180, dormir=dormir, reloj=lambda: reloj["t"]) == 0
    assert latidos == [1200.0, 2400.0, 3600.0, 4800.0, 6000.0]
    # Con un tope: no sigue para siempre.
    latidos.clear()
    reloj["t"] = 0.0
    eq.sostener(lambda: latidos.append(1) or 0, 60, dormir=dormir, reloj=lambda: reloj["t"])
    assert len(latidos) == 3


def test_la_reunion_la_hace_una_sola_vuelta(eq, dos_copias):
    """La revisión: la mañana marcaba «en curso» en el acta sin latido, con 90 minutos de vigencia, y la vuelta del día
    que hacía la reunión no la marcaba: podían salir dos reuniones y dos actas."""
    a, b = dos_copias                                    # a: la mañana (7:15); b: la vuelta de las 8
    manana = datetime(2026, 12, 22, 10, 16, tzinfo=timezone.utc)
    assert eq.reunion(a, "tomar", "manana", manana) == 0
    assert eq.reunion(b, "tomar", "dia", manana + timedelta(minutes=44)) == 3
    # La mañana sigue a las 8:46 (más de 90 minutos desde que empezó), con su latido: la de las 9 no arranca otra.
    assert eq.reunion(a, "latido", "manana", manana + timedelta(minutes=80)) == 0
    assert eq.reunion(b, "tomar", "dia", manana + timedelta(minutes=105)) == 3
    acta = a / "cuaderno" / "dias" / "2026-12-22.md"
    _g("pull", "-q", "--rebase", cwd=a)
    acta.parent.mkdir(parents=True, exist_ok=True)
    acta.write_text("# El día · 22/12/2026\n\nreunion: hecha 2026-12-22T11:50Z\n", encoding="utf-8")
    assert eq.subir(a, "Acta del 22/12") == 0
    assert eq.reunion(a, "soltar", "manana", manana + timedelta(minutes=95)) == 0
    # Ya hecha: nadie la vuelve a hacer.
    assert eq.reunion(b, "tomar", "dia", manana + timedelta(minutes=110)) == 5
    # Si la vuelta que la tenía se cortó (sin latido por 70 minutos y sin acta), la toma otra.
    otro_dia = datetime(2026, 12, 23, 10, 16, tzinfo=timezone.utc)
    assert eq.reunion(a, "tomar", "manana", otro_dia) == 0
    assert eq.reunion(b, "tomar", "dia", otro_dia + timedelta(minutes=75)) == 0


# ---------------------------------------------------------------------------
# Lo que el equipo le propone a Ivan, lo decide él
# ---------------------------------------------------------------------------

def _usuario(uid, *permisos, super_=False):
    return SimpleNamespace(id=uid, full_name=f"Persona {uid}", permissions=list(permisos), is_superuser=super_)


def _propuesta(estado="plan_listo"):
    return SimpleNamespace(id=31, lado="plan", titulo="Un filtro por local", detalle="", estado=estado,
                           quien="Bruno, del Escuadrón", creado_at=None, actualizado_at=None, pedido_por_id=None,
                           agente=None, pantalla=None, plan="Qué proponemos: …", pr="", respuesta="")


def test_una_propuesta_del_escuadron_la_decide_solo_ivan_en_su_te_toca_a_vos(monkeypatch):
    monkeypatch.setattr(ep.settings, "QUIEN_PUBLICA_ID", 1)
    ivan, otro_super, admin = _usuario(1, super_=True), _usuario(2, super_=True), _usuario(7, "platform.admin")
    assert ep.puede_responder(_propuesta(), ivan)
    assert not ep.puede_responder(_propuesta(), otro_super) and not ep.puede_responder(_propuesta(), admin)
    assert not ep.puede_responder(_propuesta("anotado"), ivan)
    para_ivan = ep.como_json(_propuesta(), True, ivan)
    assert para_ivan["puede_responder"] and para_ivan["es_tuyo"] and not para_ivan["es_pedido_de_cambio"]
    assert para_ivan["iniciativa_del_escuadron"] and not para_ivan["aprobado_por_ivan"]
    para_otro = ep.como_json(_propuesta(), True, admin)
    assert not para_otro["puede_responder"] and not para_otro["es_tuyo"]


# ---------------------------------------------------------------------------
# Lo que la gente hace en la plataforma
# ---------------------------------------------------------------------------

def test_el_uso_va_contado_y_sin_nombres_y_lo_del_escuadron_aparte():
    acciones = [("calendario.copiar", 10, 3), ("calendario.copiar", 12, 2), ("calendario.copiar", 13, 1),
                ("calendario.borrar", 11, 1), ("calendario.copiar", None, 1),
                ("cenefas.job.create", 10, 5), ("user.login", 99, 40),
                ("clientes_vip.datos.bajar", 10, 4), ("clientes_vip.cliente.ver", 11, 1)]
    ia = [("rrss_ramiro", 10, 4, 0.8), ("rrss_ramiro", 12, 1, 0.1), ("rrss_ramiro", 13, 1, 0.1),
          ("rrss_ramiro", 99, 20, 2.5), ("cenefas", 11, 1, 0.1), ("clientes_vip_valentina", 10, 3, 1.0)]
    r = uso.resumir(acciones, ia, {99}, 7)
    assert r["personas"] == 4
    assert [(a["area"], a["veces"], a["personas"]) for a in r["areas"]] == [("calendario", 8, 4), ("otras", 5, 1)]
    # De calendario sale lo que hacen 3 o más; lo de menos, junto.
    assert r["areas"][0]["acciones"] == [{"accion": "calendario.copiar", "veces": 7, "personas": 3},
                                         {"accion": "calendario.otras", "veces": 1, "personas": 1}]
    assert r["areas"][1]["acciones"] == []
    assert r["ia"]["funciones"] == [{"funcion": "rrss_ramiro", "veces": 6, "usd": 1.0, "personas": 3},
                                    {"funcion": "otras", "veces": 1, "usd": 0.1, "personas": 1}]
    assert r["ia"]["usd"] == 1.1 and r["ia"]["del_escuadron_usd"] == 2.5
    assert r["ia"]["del_escuadron"] == [{"funcion": "rrss_ramiro", "veces": 20, "usd": 2.5}]
    texto = json.dumps(r)
    assert "@" not in texto and "user_id" not in texto and "clientes_vip" not in texto and "vip" not in texto.lower()


def _cuenta(uid=50, *permisos, clave_fija=False, super_=False, externo=False, correo="x@tiendainglesa.com.uy"):
    return SimpleNamespace(id=uid, email=correo, is_active=True, es_externo=externo, clave_fija=clave_fija,
                           is_superuser=super_, permissions=list(permisos))


def test_quien_cuenta_como_del_escuadron(monkeypatch):
    """La revisión: cualquiera con escuadron.contar (dos personas admin, y todo superadmin) contaba como del Escuadrón,
    y la cuenta de pruebas dependía de un permiso (escuadron.probar) que no existe en main ni tiene la cuenta."""
    monkeypatch.setattr(uso.settings, "ESCUADRON_PRUEBAS_ID", 0)
    monkeypatch.setattr(uso.settings, "QUIEN_PUBLICA_ID", 1)
    agente = _cuenta(160, "escuadron.contar", clave_fija=True)
    pruebas = _cuenta(4321, "rrss.view", "rrss.validate", "cenefas.view", clave_fija=True)   # «Cuenta automática»
    assert uso.es_del_escuadron(agente) and uso.es_del_escuadron(pruebas)
    # Personas: un superadmin (trae todos los permisos), un admin con contar y alguien con el permiso de pruebas.
    superadmin = _cuenta(1, "escuadron.contar", "escuadron.probar", super_=True)
    admin_con_contar = _cuenta(7, "platform.admin", "escuadron.contar")
    con_probar = _cuenta(9, "rrss.view", "escuadron.probar")
    assert not any(uso.es_del_escuadron(u) for u in (superadmin, admin_con_contar, con_probar))
    # Una cuenta automática que es admin es una herramienta, pero no la del Escuadrón: cuenta como gente.
    assert not uso.es_del_escuadron(_cuenta(8, "platform.admin", "escuadron.contar", clave_fija=True))
    # Si la de pruebas no quedó como «Cuenta automática», se la reconoce por su id (ESCUADRON_PRUEBAS_ID en Render).
    sin_clave_fija = _cuenta(4321, "rrss.view")
    assert not uso.es_del_escuadron(sin_clave_fija)
    monkeypatch.setattr(uso.settings, "ESCUADRON_PRUEBAS_ID", 4321)
    assert uso.es_del_escuadron(sin_clave_fija) and not uso.puede_ser_contacto(sin_clave_fija)


def test_a_quien_se_le_puede_escribir(monkeypatch):
    monkeypatch.setattr(uso.settings, "QUIEN_PUBLICA_ID", 1)
    assert uso.puede_ser_contacto(_cuenta(50, "calendario.view", correo="Persona.Prueba@TiendaInglesa.com.uy"))
    assert not uso.puede_ser_contacto(_cuenta(51, "calendario.view", correo="alguien@agencia.com"))
    assert not uso.puede_ser_contacto(_cuenta(52, "calendario.view", externo=True))
    assert not uso.puede_ser_contacto(SimpleNamespace(**{**vars(_cuenta(53)), "is_active": False}))
    assert not uso.puede_ser_contacto(_cuenta(1, super_=True))                          # Ivan: lo cuenta el cierre
    assert uso.puede_ser_contacto(_cuenta(7, "platform.admin", "escuadron.contar"))      # una persona admin, sí
    assert uso.area_de("calendario.copiar") == "calendario" and uso.area_de("") == "otra"
    assert uso.normalizar_area("Productos-TI") == "productos_ti"
    assert uso.normalizar_area("cenefas.diccionario") == "cenefas.diccionario"
    for malo in ("x%", "clientes_vip", "clientes-vip", "clientes_vip.datos"):
        with pytest.raises(ValueError):
            uso.normalizar_area(malo)


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_el_uso_y_los_contactos_con_la_base(monkeypatch):
    from test_tablero_agencia_api import Cliente, _persona, correr  # noqa: PLC0415

    from app.models.ai_usage_log import AIUsageLog  # noqa: PLC0415
    from app.models.audit_log import AuditLog  # noqa: PLC0415
    from app.models.user import User  # noqa: PLC0415

    monkeypatch.setattr(uso.settings, "ESCUADRON_PRUEBAS_ID", 0)

    async def prueba(d):
        area = f"zona{d.sufijo}"
        promo = await _persona(d, "Promo Uso", permisos=("calendario.view",))
        promo2 = await _persona(d, "Promo Dos", permisos=("calendario.view",))
        externo = await _persona(d, "Ana Agencia", permisos=("calendario.view",), externo=True, empresa="Agencia")
        agente = await _persona(d, "Valentina Agente", permisos=("escuadron.oficina", "escuadron.contar"))
        pruebas = await _persona(d, "Escuadron Pruebas", permisos=("calendario.view",))
        jefa = await _persona(d, "Jefa Admin", permisos=("platform.admin", "escuadron.contar", "calendario.view"))
        comun = await _persona(d, "Pepe Comun", permisos=("calendario.view",))
        async with d.Sesion() as s:
            for u, correo in ((promo, "promo"), (promo2, "promo2"), (externo, "ana"), (jefa, "jefa")):
                (await s.get(User, u.id)).email = f"{correo}.{d.sufijo}@tiendainglesa.com.uy"
            (await s.get(User, agente.id)).clave_fija = True
            (await s.get(User, pruebas.id)).clave_fija = True        # la de pruebas: «Cuenta automática»
            for uid, veces in ((promo.id, 3), (promo2.id, 2), (externo.id, 5), (jefa.id, 4), (agente.id, 9),
                               (pruebas.id, 6)):
                for _ in range(veces):
                    s.add(AuditLog(user_id=uid, action=f"{area}.copiar", resource="prueba"))
            # Lo de Clientes VIP: accesos de una persona, y su IA.
            for _ in range(4):
                s.add(AuditLog(user_id=promo.id, action="clientes_vip.datos.bajar", resource="clientes_vip"))
            s.add(AIUsageLog(user_id=agente.id, feature=f"{area}_ia", provider="anthropic", model="x",
                             input_tokens=1, output_tokens=1, estimated_cost_usd=0.5))
            s.add(AIUsageLog(user_id=pruebas.id, feature=f"{area}_ia", provider="anthropic", model="x",
                             input_tokens=1, output_tokens=1, estimated_cost_usd=0.25))
            s.add(AIUsageLog(user_id=jefa.id, feature=f"{area}_jefa_ia", provider="anthropic", model="x",
                             input_tokens=1, output_tokens=1, estimated_cost_usd=0.7))
            s.add(AIUsageLog(user_id=promo.id, feature="clientes_vip_valentina", provider="anthropic", model="x",
                             input_tokens=1, output_tokens=1, estimated_cost_usd=1.5))
            await s.commit()
        r = await Cliente(d.http, agente).get("/escuadron/uso", params={"dias": 7})
        assert r.status_code == 200, r.text
        mia = next(a for a in r.json()["areas"] if a["area"] == area)
        # La persona admin con escuadron.contar es gente; las cuentas del Escuadrón (agente y pruebas), no.
        assert (mia["veces"], mia["personas"]) == (14, 4)
        assert "@" not in r.text and "clientes_vip" not in r.text
        del_escuadron = {f["funcion"]: f["usd"] for f in r.json()["ia"]["del_escuadron"]}
        assert del_escuadron.get(f"{area}_ia") == 0.75 and f"{area}_jefa_ia" not in del_escuadron
        r = await Cliente(d.http, agente).get("/escuadron/uso/contactos", params={"area": area})
        assert r.status_code == 200, r.text
        # Ni la agencia ni el Escuadrón; la persona admin, sí.
        assert [c["nombre"] for c in r.json()] == ["Jefa Admin", "Promo Uso", "Promo Dos"]
        assert (await Cliente(d.http, comun).get("/escuadron/uso")).status_code == 403
        for malo in ("x%", "clientes_vip", "clientes-vip"):
            r = await Cliente(d.http, agente).get("/escuadron/uso/contactos", params={"area": malo})
            assert r.status_code == 422, (malo, r.text)

    correr(prueba)
