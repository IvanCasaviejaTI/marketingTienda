"""La memoria de los agentes en el Drive de las lechuzas (01/01/2027). Sin base y sin red (con la API de Drive falsa):

- la nota: su número (las nuevas desde 10.000; las de la base conservan el suyo), que la misma no se duplique al
  reintentar y que nada de Clientes VIP entre (ni su ámbito ni algo que hable de eso);
- el archivo: se lee, se ordena como la base y, roto, no se lee ni se pisa;
- en el Drive: una carpeta privada con un solo archivo que se reescribe en el lugar, anotar y retirar, se lee una vez
  y después de memoria, lo que se escribe queda en memoria, y si el Drive no contesta se dice (nunca un 500);
- rápido: medido con el Drive falso a 150 ms por pedido;
- la copia de lo que había en la base (scripts/memoria_al_drive.py) y lo que la usa: las tareas con la API
  (agentes.memoria), lo que sabe cada uno y las rutas de las rutinas.

Lo que necesita Postgres (la copia de verdad, desde la base) está en test_memoria_agentes_db.py.
"""
from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.services import agentes, biblioteca, escuadron
from app.services import memoria_agentes as m

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from drive_falso import drive_de_prueba  # noqa: E402

AHORA = datetime(2027, 1, 1, 15, 0, tzinfo=timezone.utc)


def _nota(id_, agente="ramiro", ambito="oficio", tema="Foco", texto="Probar el foco.", activo=True,
          actualizada=None, fuente=""):
    return {"id": id_, "agente": agente, "ambito": ambito, "tema": tema, "texto": texto, "fuente": fuente,
            "activo": activo, "creada": "2026-12-30T12:00:00+00:00", "actualizada": actualizada}


# ---------------------------------------------------------------------------
# Lo puro
# ---------------------------------------------------------------------------

def test_la_nota_nueva_su_numero_y_la_misma_no_se_duplica():
    n, nueva = m.nota_nueva([], "ramiro", "oficio", "  Foco:\n lo que tapa ", " Probar el foco.\n", " mail de  Ivan ",
                            AHORA)
    assert nueva and n == {"id": m.ID_DESDE, "agente": "ramiro", "ambito": "oficio", "tema": "Foco: lo que tapa",
                           "texto": "Probar el foco.", "fuente": "mail de Ivan", "activo": True,
                           "creada": "2027-01-01T15:00:00+00:00", "actualizada": None}
    # Las de la base conservan su número (hasta la 35); las nuevas siguen después de la más alta o desde ID_DESDE.
    assert m.proximo_id([_nota(35)]) == m.ID_DESDE and m.proximo_id([_nota(35), _nota(10_004)]) == 10_005
    # La misma activa (aunque venga con otros espacios) vuelve tal cual: reintentar no duplica.
    misma, nueva = m.nota_nueva([n], "ramiro", "oficio", "Foco: lo que tapa", "Probar  el foco.", "", AHORA)
    assert misma is n and not nueva
    # Otro ámbito, otro agente, otro texto o la misma retirada: nueva.
    assert m.nota_nueva([n], "ramiro", "para_estudiar", "Foco: lo que tapa", "Probar el foco.")[1]
    assert m.nota_nueva([n], "clara", "oficio", "Foco: lo que tapa", "Probar el foco.")[1]
    assert m.nota_nueva([{**n, "activo": False}], "ramiro", "oficio", "Foco: lo que tapa", "Probar el foco.")[1]
    # Los topes de siempre (los de la ruta): 120 de tema, 2.000 de texto, 240 de fuente.
    largo, _ = m.nota_nueva([], "ramiro", "oficio", "t" * 300, "x" * 3000, "f" * 400)
    assert (len(largo["tema"]), len(largo["texto"]), len(largo["fuente"])) == (120, 2000, 240)
    with pytest.raises(ValueError, match="tema y texto"):
        m.nota_nueva([], "ramiro", "oficio", "  ", "algo")


@pytest.mark.parametrize("ambito, tema, texto", [
    ("clientes_vip", "Recencia", "Los que no vuelven en 60 días."),
    ("oficio", "Clientes VIP: el informe", "Sin edades."),
    ("oficio", "Informe", "En el informe VIP del mes, nada de cédulas."),
])
def test_nada_de_clientes_vip_entra(ambito, tema, texto):
    with pytest.raises(ValueError, match="Clientes VIP"):
        m.nota_nueva([], "valentina", ambito, tema, texto)
    # «Vipera» o «servicio» no son VIP.
    assert m.nota_nueva([], "valentina", "oficio", "Servicio", "Las víboras (vipera) y el servicio al cliente.")[1]


def test_el_archivo_se_lee_y_roto_no():
    assert m.leer_archivo(None) == m.leer_archivo(b"") == m.vacia()
    for roto in (b"{no es json", b"[]", b'{"notas": 3}'):
        with pytest.raises(ValueError):
            m.leer_archivo(roto)
    # Lo que no es una nota y lo de Clientes VIP (si alguien lo puso a mano) quedan afuera.
    crudo = {"version": 1, "notas": [_nota(1), {"id": "2", "agente": "x", "ambito": "oficio"}, {"id": True},
                                     _nota(3, ambito="clientes_vip"), {**_nota(4), "activo": None}]}
    assert [n["id"] for n in m.leer_archivo(json.dumps(crudo))["notas"]] == [1, 4]
    doc = {"version": 1, "actualizado": None, "notas": [_nota(1, tema="Ñandú «acá»")]}
    assert m.leer_archivo(m.en_bytes(doc)) == doc


def test_se_ordenan_como_las_leia_la_base():
    notas = [_nota(3, tema="b"), _nota(1, tema="B"), _nota(2, tema="a", activo=False),
             _nota(10_001, ambito="rrss", tema="Placas"), _nota(4, agente="clara"),
             _nota(5, actualizada="2027-01-01T10:00:00+00:00"), _nota(6, ambito="para_estudiar")]
    # Por tema y número (sin mirar mayúsculas); las retiradas, solo con `todas`.
    assert [n["id"] for n in m.del_ambito(notas, "ramiro", "oficio")] == [1, 3, 5]
    assert [n["id"] for n in m.del_ambito(notas, "ramiro", "oficio", todas=True)] == [2, 1, 3, 5]
    # Lo que lee antes de trabajar: la que se tocó último primero y, si no, la de número más alto.
    assert [n["id"] for n in m.recientes(notas, "ramiro", ("oficio", "rrss"))] == [5, 10_001, 3, 1]
    assert [n["id"] for n in m.recientes(notas, "ramiro", ("oficio",), limite=2)] == [5, 3]
    assert m.recientes(notas, "ramiro", ()) == []
    assert (m.cuantas(notas, "ramiro", "oficio"), m.cuantas(notas, "ramiro", "para_estudiar")) == (3, 1)
    assert [n["id"] for n in m.de_todos(notas + [_nota(0, agente="clara", ambito="para_estudiar")],
                                        "para_estudiar")] == [0, 6]


def test_lo_que_devuelven_las_rutas_es_lo_de_siempre():
    assert list(m.como_nota(_nota(7))) == ["id", "agente", "ambito", "tema", "texto", "fuente", "activo", "creada"]


def test_una_fila_de_la_base_conserva_su_numero():
    fila = {"id": 31, "agente": "bruno", "ambito": "oficio", "tema": " Build ", "texto": "Correr el build. ",
            "fuente": "mail de Ivan", "activo": True, "created_at": datetime(2026, 12, 30, 21, 5, 7, 123456),
            "updated_at": None}
    assert m.nota_de_fila(fila) == {"id": 31, "agente": "bruno", "ambito": "oficio", "tema": "Build",
                                    "texto": "Correr el build.", "fuente": "mail de Ivan", "activo": True,
                                    "creada": "2026-12-30T21:05:07+00:00", "actualizada": None}
    retirada = m.nota_de_fila(SimpleNamespace(**{**fila, "activo": False,
                                                 "updated_at": datetime(2026, 12, 31, tzinfo=timezone.utc)}))
    assert not retirada["activo"] and retirada["actualizada"] == "2026-12-31T00:00:00+00:00"
    with pytest.raises(ValueError, match="Clientes VIP"):
        m.nota_de_fila({**fila, "ambito": "clientes_vip"})
    with pytest.raises(ValueError, match="Clientes VIP"):
        m.nota_de_fila({**fila, "texto": "Lo del informe VIP."})
    with pytest.raises(ValueError, match="no es del Escuadrón"):
        m.nota_de_fila({**fila, "agente": "dona_tina"})


# ---------------------------------------------------------------------------
# En el Drive de las lechuzas (la API falsa)
# ---------------------------------------------------------------------------

@pytest.fixture
def drive(monkeypatch):
    """La memoria con la API de Drive falsa: el servidor tiene el permiso y se conecta a ella."""
    de = biblioteca.drive_modulo()
    m.olvidar()
    biblioteca.olvidar_estante()
    agentes.olvidar()
    d, api, _ = drive_de_prueba(tramo=256 * 1024)
    monkeypatch.setattr(de, "hay_drive", lambda env=None: True)
    monkeypatch.setattr(de.Drive, "conectar", classmethod(lambda cls, *a, **k: d))
    yield d, api
    m.olvidar()
    biblioteca.olvidar_estante()
    agentes.olvidar()


def _archivo(api) -> dict:
    return api.buscar(m.ARCHIVO, api.buscar(m.RAIZ_DRIVE)["id"])


def _en_el_drive(api) -> list[dict]:
    return json.loads(_archivo(api)["datos"])["notas"]


def test_anotar_y_retirar_en_un_solo_archivo_privado(drive):
    d, api = drive
    n = asyncio.run(m.anotar("ramiro", "oficio", "Foco", "Probar que el foco no quede tapado.", "mail de Ivan", AHORA))
    assert n["id"] == m.ID_DESDE and n["creada"] == "2027-01-01T15:00:00+00:00"
    raiz = api.buscar(m.RAIZ_DRIVE)
    archivo = _archivo(api)
    # Privado (nunca con link) y fuera del almacén: sin «origen», el barrido de huérfanos no lo ve.
    assert not raiz["permisos"] and not archivo["permisos"] and not archivo["appProperties"]
    assert archivo["mimeType"] == m.JSON and [x["id"] for x in _en_el_drive(api)] == [m.ID_DESDE]
    # La segunda: el mismo archivo (reescrito en el lugar), con dos pedidos (leerlo recién y reescribirlo).
    antes = len(api.pedidos)
    otra = asyncio.run(m.anotar("ramiro", "rrss", "Placas", "Leer los centavos aparte.", ahora=AHORA))
    assert api.pedidos[antes:] == [("GET", f"{biblioteca.drive_modulo().API}/files/{archivo['id']}"),
                                   ("PATCH", f"{biblioteca.drive_modulo().SUBIDA}/{archivo['id']}")]
    assert otra["id"] == m.ID_DESDE + 1 and archivo["version"] == 2 and len(api.hijos(raiz["id"])) == 1
    # Reintentar la misma no la duplica (ni reescribe nada).
    antes = len(api.pedidos)
    assert asyncio.run(m.anotar("ramiro", "oficio", "Foco", "Probar que el foco no quede tapado."))["id"] == n["id"]
    assert [p[0] for p in api.pedidos[antes:]] == ["GET"] and len(_en_el_drive(api)) == 2
    # Retirar: queda, sin leerse; retirarla otra vez la devuelve igual; la de otro o una que no existe, None.
    r = asyncio.run(m.retirar("ramiro", n["id"], AHORA + timedelta(hours=1)))
    assert not r["activo"] and r["actualizada"] == "2027-01-01T16:00:00+00:00"
    assert asyncio.run(m.retirar("ramiro", n["id"]))["activo"] is False
    assert asyncio.run(m.retirar("clara", otra["id"])) is None and asyncio.run(m.retirar("ramiro", 5)) is None
    assert [(x["id"], x["activo"]) for x in _en_el_drive(api)] == [(n["id"], False), (otra["id"], True)]
    # Lo de Clientes VIP no llega ni a ir al Drive.
    antes = len(api.pedidos)
    with pytest.raises(ValueError, match="Clientes VIP"):
        asyncio.run(m.anotar("valentina", "oficio", "Informe VIP", "Algo del informe."))
    assert len(api.pedidos) == antes


def test_se_lee_una_vez_y_despues_de_memoria(drive):
    d, api = drive
    asyncio.run(m.anotar("ramiro", "oficio", "Foco", "Probar el foco."))
    m.olvidar()                  # como un servidor recién prendido
    d._token = None
    antes = len(api.pedidos)

    async def prueba():
        # Diez pedidos juntos: el Drive se lee una sola vez.
        listas = await asyncio.gather(*(m.leer() for _ in range(10)))
        assert all(len(x) == 1 for x in listas)
        pedidos = len(api.pedidos) - antes
        for _ in range(50):
            await m.leer()
        assert len(api.pedidos) - antes == pedidos
        # Pasado CACHE_S: la de memoria al toque y, de fondo, se lee de nuevo.
        m._estado["leido"] -= m.CACHE_S + 1
        assert len(await m.leer()) == 1
        await m._estado["tarea"]
        return pedidos

    # El permiso, la carpeta, el archivo y lo que tiene: 4 pedidos la primera vez.
    assert asyncio.run(prueba()) == 4
    # Lo que se escribe queda en memoria sin volver a leer.
    asyncio.run(m.anotar("clara", "oficio", "Plazos", "Decir la fecha."))
    antes = len(api.pedidos)
    assert len(asyncio.run(m.leer())) == 2 and len(api.pedidos) == antes


def test_una_lectura_vieja_no_pisa_lo_que_se_acaba_de_escribir(drive, monkeypatch):
    d, api = drive
    asyncio.run(m.anotar("ramiro", "oficio", "Foco", "Probar el foco."))
    original, vueltas = m._bajar, []

    def bajar_y_mientras_tanto_anotar(drv, crear=False):
        sale = original(drv, crear)
        if not vueltas and not crear:
            vueltas.append(1)
            m.escribir_en(d, lambda notas: (notas.append(_nota(m.ID_DESDE + 5)), True))
        return sale

    monkeypatch.setattr(m, "_bajar", bajar_y_mientras_tanto_anotar)
    assert len(m._leer_del_drive()["notas"]) == 1      # lo que bajó esa lectura
    assert len(m._estado["doc"]["notas"]) == 2         # pero en memoria queda lo escrito


def test_si_el_drive_no_contesta_se_dice_y_nunca_un_500(drive, monkeypatch):
    d, api = drive
    asyncio.run(m.anotar("ramiro", "oficio", "Foco", "Probar el foco."))
    m.olvidar()
    api.caido = True
    with pytest.raises(m.SinMemoria) as e:
        asyncio.run(m.leer())
    assert str(e.value).startswith(m.NO_CONTESTA)
    # Escribir tampoco; el motivo nunca dice un secreto.
    with pytest.raises(m.SinMemoria) as e:
        asyncio.run(m.anotar("ramiro", "oficio", "Otra", "Algo nuevo."))
    assert e.value.motivo == "ConnectionError" and "secreto" not in str(e.value)
    # Acaba de no contestar: el siguiente no lo espera (se dice al toque) y se prueba de nuevo de fondo.
    de_fondo, original = [], m._leer_de_fondo
    monkeypatch.setattr(m, "_leer_de_fondo", lambda: de_fondo.append(1))
    pedidos = len(api.pedidos)
    with pytest.raises(m.SinMemoria, match="hace un rato"):
        asyncio.run(m.leer())
    assert len(api.pedidos) == pedidos and de_fondo == [1]
    monkeypatch.setattr(m, "_leer_de_fondo", original)
    # Cuando vuelve, se lee. Si después no contesta, se usa la de antes.
    api.caido = False
    m._leer_del_drive()
    assert len(asyncio.run(m.leer())) == 1
    api.caido = True
    m._estado["leido"] -= m.VIEJO_S + 1
    assert len(asyncio.run(m.leer())) == 1
    # Sin el permiso del Drive en el servidor.
    m.olvidar()
    monkeypatch.setattr(biblioteca.drive_modulo(), "hay_drive", lambda env=None: False)
    with pytest.raises(m.SinMemoria, match="permiso del Drive"):
        asyncio.run(m.leer())
    with pytest.raises(m.SinMemoria, match="permiso del Drive"):
        asyncio.run(m.anotar("ramiro", "oficio", "Otra", "Algo nuevo."))


def test_si_el_drive_tarda_no_hace_esperar_de_mas(drive, monkeypatch):
    d, api = drive
    api.latencia = 0.3
    with pytest.raises(m.SinMemoria, match="tardó"):
        asyncio.run(m.leer(plazo=0.05))
    monkeypatch.setattr(m, "PLAZO_ESCRITURA_S", 0.05)
    with pytest.raises(m.SinMemoria, match="tardó"):
        asyncio.run(m.anotar("ramiro", "oficio", "Foco", "Probar el foco."))


def test_rota_no_se_lee_ni_se_pisa_y_borrada_empieza_de_nuevo(drive):
    d, api = drive
    asyncio.run(m.anotar("ramiro", "oficio", "Foco", "Probar el foco."))
    archivo = _archivo(api)
    archivo["datos"] = b"{esto no es json"
    m.olvidar()
    with pytest.raises(m.SinMemoria, match="rota"):
        asyncio.run(m.leer())
    # Escribir no la pisa con una memoria vacía: se vuelve a una versión anterior en el Drive.
    with pytest.raises(m.SinMemoria, match="rota"):
        asyncio.run(m.anotar("clara", "oficio", "Plazos", "Decir la fecha."))
    assert archivo["datos"] == b"{esto no es json"
    # Si alguien borró el archivo: se busca de nuevo y la próxima nota empieza uno nuevo.
    api._borrar(archivo["id"])
    assert asyncio.run(m.anotar("clara", "oficio", "Plazos", "Decir la fecha."))["id"] == m.ID_DESDE
    assert [x["agente"] for x in _en_el_drive(api)] == ["clara"]


def test_rapido_con_el_drive_a_150_ms(drive):
    """Lo que tarda con 150 ms por pedido (lo que se espera de Render a Google): en frío, una vez por arranque; después,
    de memoria. Los números del plan (docs/ARCHIVOS_AL_DRIVE.md) salen de acá."""
    d, api = drive
    for i in range(40):
        m.copiar_en(d, [_nota(i + 1, agente=list(escuadron.POR_CLAVE)[i % 8], tema=f"Tema {i}", texto="x" * 300)])
    m.olvidar()
    d._token = None
    api.latencia = 0.15

    async def medir() -> tuple[float, float]:
        t = time.perf_counter()
        assert len(await m.leer()) == 40
        frio = time.perf_counter() - t
        t = time.perf_counter()
        for _ in range(1000):
            await m.leer()
        return frio, (time.perf_counter() - t) / 1000

    frio, caliente = asyncio.run(medir())
    t = time.perf_counter()
    asyncio.run(m.anotar("ramiro", "oficio", "Foco", "Probar el foco."))
    escribir = time.perf_counter() - t
    print(f"\nmemoria a 150 ms: en frío {frio * 1000:.0f} ms, de memoria {caliente * 1000:.3f} ms, "
          f"anotar {escribir * 1000:.0f} ms")
    assert 0.55 <= frio < 1.2            # 4 pedidos
    assert caliente < 0.005              # ni un pedido
    assert 0.25 <= escribir < 0.7        # 2 pedidos (leerla recién y reescribirla)


def test_la_copia_conserva_los_numeros_y_no_pisa_lo_del_drive(drive):
    d, api = drive
    nueva = asyncio.run(m.anotar("clara", "oficio", "Plazos", "Decir la fecha."))   # antes de correr la copia
    de_la_base = [_nota(31, agente="bruno"), _nota(30, ambito="rrss", activo=False)]
    r = m.copiar_en(d, de_la_base)
    assert (r["copiadas"], r["ya_estaban"], r["total"]) == (2, 0, 3)
    assert [x["id"] for x in _en_el_drive(api)] == [30, 31, nueva["id"]]
    # Lo retirado después en el Drive no vuelve al correrla de nuevo.
    asyncio.run(m.retirar("bruno", 31))
    assert m.copiar_en(d, de_la_base)["copiadas"] == 0
    assert {x["id"]: x["activo"] for x in _en_el_drive(api)} == {30: False, 31: False, nueva["id"]: True}


def _script():
    spec = importlib.util.spec_from_file_location("memoria_al_drive", RAIZ / "backend" / "scripts" / "memoria_al_drive.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_el_script_separa_y_mide_sin_escribir(drive, capsys):
    script = _script()
    d, api = drive
    filas = [{"id": 31, "agente": "bruno", "ambito": "oficio", "tema": "Build", "texto": "Correr el build.",
              "fuente": "", "activo": True, "created_at": None, "updated_at": None},
             {"id": 40, "agente": "valentina", "ambito": "oficio", "tema": "Informe VIP", "texto": "Sin edades.",
              "fuente": "", "activo": True, "created_at": None, "updated_at": None},
             {"id": 41, "agente": "dona_tina", "ambito": "precios", "tema": "x", "texto": "y", "fuente": "",
              "activo": True, "created_at": None, "updated_at": None}]
    buenas, malas = script.separar(filas, m)
    assert [n["id"] for n in buenas] == [31] and len(malas) == 2 and "#40" in malas[0] and "#41" in malas[1]
    assert script.medir(d, m) == 0 and "Todavía no hay memoria" in capsys.readouterr().out
    m.copiar_en(d, buenas)
    pedidos = len(api.pedidos)
    assert script.medir(d, m, veces=2) == 0
    assert "La memoria: 1 notas (1 activas)" in capsys.readouterr().out
    assert all(metodo == "GET" or url == biblioteca.drive_modulo().TOKEN_URL for metodo, url in api.pedidos[pedidos:])


# ---------------------------------------------------------------------------
# Lo que la usa: las tareas con la API y lo que sabe cada uno
# ---------------------------------------------------------------------------

def test_las_tareas_con_la_api_leen_su_memoria_del_drive(drive):
    d, api = drive
    asyncio.run(m.anotar("valentina", "campanas", "Banners de Ta-Ta", "El primero del carrusel es el más fuerte."))
    asyncio.run(m.anotar("valentina", "precios", "Gemelos", "Si difiere el tamaño, no es el mismo."))
    asyncio.run(m.anotar("lucia", "campanas", "No es de ella", "No tiene que aparecer."))
    m.olvidar()
    texto = asyncio.run(agentes.memoria(None, "campanas"))
    assert "- Banners de Ta-Ta: El primero del carrusel es el más fuerte." in texto
    assert "Gemelos" not in texto and "No es de ella" not in texto
    # Diez minutos sin ir al Drive (ni a la memoria de memoria_agentes).
    antes = len(api.pedidos)
    assert asyncio.run(agentes.memoria(None, "campanas")) == texto and len(api.pedidos) == antes


def test_si_el_drive_no_contesta_la_tarea_sigue(drive, monkeypatch):
    d, api = drive
    asyncio.run(m.anotar("lucia", "cenefas", "Descripciones", "Sin mayúsculas sostenidas."))
    m.olvidar()
    agentes.olvidar()
    api.caido = True
    assert asyncio.run(agentes.memoria(None, "cenefas")) == ""
    # Se prueba de nuevo en REINTENTAR_S (no en 10 minutos), y con lo de antes si había.
    assert agentes.CACHE_S - (time.monotonic() - agentes._cache["cenefas"][0]) <= agentes.REINTENTAR_S + 1
    api.caido = False
    agentes._cache["cenefas"] = (agentes._cache["cenefas"][0] - agentes.REINTENTAR_S - 1, "")
    m._estado["fallo"] = -1e9
    texto = asyncio.run(agentes.memoria(None, "cenefas"))
    assert "Sin mayúsculas sostenidas" in texto
    api.caido = True
    m.olvidar()
    agentes._cache["cenefas"] = (agentes._cache["cenefas"][0] - agentes.CACHE_S - 1, texto)
    assert asyncio.run(agentes.memoria(None, "cenefas")) == texto


def _leccion(tema):
    return {"tema": tema, "resumen": f"Lo que aprendió sobre {tema}, con sus palabras y con números de la fuente.",
            "como_se_aplica": f"En Core Tienda sirve para {tema}.", "fuentes": [
                {"titulo": "Guía", "url": "https://www.w3.org/WAI/"}], "origen": "estudio", "motivo": "", "tema_id": None}


def test_lo_que_sabe_sale_del_drive_y_si_falta_algo_lo_dice(drive):
    d, api = drive
    asyncio.run(m.anotar("ramiro", "oficio", "Foco", "Probar que el foco no quede tapado.", "mail de Ivan"))
    viejo = asyncio.run(m.anotar("ramiro", "oficio", "Vieja", "Ya no vale."))
    asyncio.run(m.retirar("ramiro", viejo["id"]))
    asyncio.run(m.anotar("ramiro", "rrss", "Placas", "Leer los centavos aparte."))
    asyncio.run(m.anotar("ramiro", "para_estudiar", "Contraste", "No supe medirlo."))
    asyncio.run(biblioteca.guardar_leccion("ramiro", _leccion("foco visible")))
    m.olvidar()
    biblioteca.olvidar_estante()
    api.latencia = 0.2
    antes, t = len(api.pedidos), time.perf_counter()
    sabe = asyncio.run(biblioteca.lo_que_sabe("ramiro"))
    tardo = time.perf_counter() - t
    api.latencia = 0
    assert "Foco: Probar que el foco no quede tapado. (mail de Ivan)" in sabe["texto"]
    assert "Placas: Leer los centavos aparte." in sabe["texto"] and "foco visible" in sabe["texto"]
    assert "Vieja" not in sabe["texto"] and sabe["aviso"] is None
    assert (sabe["notas_activas"], sabe["para_estudiar"]) == (1, 1) and sabe["notas"][0]["tema"] == "Foco"
    assert list(sabe["notas"][0]) == ["id", "ambito", "tema", "texto", "fuente"]
    # La memoria y la biblioteca se leen a la vez: 3 pedidos cada una (la carpeta, el archivo y lo que tiene), en el
    # tiempo de 3 (0,6 s) y no de 6 (1,2 s).
    assert len(api.pedidos) - antes == 6 and tardo < 1.0
    # La semana: lo que dejó para estudiar, del Drive.
    lunes = biblioteca.lunes_de(biblioteca.hoy_en_montevideo())
    semana = {a["agente"]: a for a in asyncio.run(biblioteca.semana(lunes))}
    assert [p["tema"] for p in semana["ramiro"]["para_estudiar"]] == ["Contraste"]
    # Sin la memoria (la biblioteca sí): sigue, y lo dice; la semana, no (sin eso no sabe qué dejó para estudiar).
    m.olvidar()
    m._estado["fallo"] = time.monotonic()
    sin = asyncio.run(biblioteca.lo_que_sabe("ramiro"))
    assert sin["aviso"] == m.NO_CONTESTA and "La memoria del Drive no contesta ahora" in sin["texto"]
    assert "foco visible" in sin["texto"] and "Todavía no tiene nada anotado" not in sin["texto"]
    m.olvidar()
    m._estado["fallo"] = time.monotonic()
    with pytest.raises(m.SinMemoria):
        asyncio.run(biblioteca.semana(lunes))
    # Sin nada del Drive.
    m.olvidar()
    biblioteca.olvidar_estante()
    api.caido = True
    nada = asyncio.run(biblioteca.lo_que_sabe("ramiro"))
    assert nada["aviso"] == biblioteca.SIN_MEMORIA_NI_BIBLIOTECA
    assert "La memoria del Drive no contesta" in nada["texto"] and "La biblioteca del Drive no contesta" in nada["texto"]


# ---------------------------------------------------------------------------
# Las rutas de las rutinas (el mismo contrato de siempre)
# ---------------------------------------------------------------------------

def _usuario(*permisos):
    return SimpleNamespace(id=7, full_name="X", permissions=list(permisos), is_superuser=False, es_externo=False,
                           mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True)


@pytest.fixture
def cliente(drive):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import agentes as rutas
    from app.core.deps import get_current_user

    estado = {"usuario": _usuario("escuadron.contar")}
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_current_user] = lambda: estado["usuario"]
    return TestClient(app), estado, drive[1]


def test_la_rutina_anota_lee_y_retira_como_siempre(cliente):
    c, _, api = cliente
    r = c.post("/agentes/ramiro/memoria", json={"ambito": "oficio", "tema": "Foco", "texto": "Probar el foco.",
                                                "fuente": "mail de Ivan del 31/12"})
    assert r.status_code == 201, r.text
    nota = r.json()
    assert list(nota) == ["id", "agente", "ambito", "tema", "texto", "fuente", "activo", "creada"]
    assert (nota["id"], nota["agente"], nota["activo"]) == (m.ID_DESDE, "ramiro", True)
    # La rutina no recibió la respuesta y la vuelve a mandar: la misma.
    assert c.post("/agentes/ramiro/memoria", json={"ambito": "oficio", "tema": "Foco", "texto": "Probar el foco."}
                  ).json()["id"] == nota["id"]
    assert [n["id"] for n in c.get("/agentes/ramiro/memoria", params={"ambito": "oficio"}).json()] == [nota["id"]]
    assert c.post(f"/agentes/clara/memoria/{nota['id']}/retirar").status_code == 404
    assert c.post("/agentes/ramiro/memoria/999/retirar").status_code == 404
    assert c.post(f"/agentes/ramiro/memoria/{nota['id']}/retirar").json()["activo"] is False
    assert c.get("/agentes/ramiro/memoria", params={"ambito": "oficio"}).json() == []
    assert len(c.get("/agentes/ramiro/memoria", params={"ambito": "oficio", "todas": True}).json()) == 1
    # Los ámbitos de cada uno, como siempre; Clientes VIP, ni el ámbito (404) ni lo que hable de eso (422).
    assert c.get("/agentes/lucia/memoria", params={"ambito": "precios"}).status_code == 404
    assert c.post("/agentes/valentina/memoria", json={"ambito": "clientes_vip", "tema": "x", "texto": "y"}
                  ).status_code == 404
    r = c.post("/agentes/valentina/memoria", json={"ambito": "oficio", "tema": "Informe VIP", "texto": "Sin edades."})
    assert r.status_code == 422 and "/clientes-vip/memoria" in r.json()["detail"]
    assert c.post("/agentes/ramiro/memoria", json={"ambito": "oficio", "tema": "x", "texto": "y" * 2001}
                  ).status_code == 422
    # Lo que sabe: de la memoria del Drive.
    c.post("/agentes/ramiro/memoria", json={"ambito": "oficio", "tema": "Teclado", "texto": "Probar con Tab."})
    assert "Teclado: Probar con Tab." in c.get("/agentes/ramiro/lo-que-sabe").json()["texto"]


def test_si_el_drive_no_contesta_las_rutas_de_la_memoria_dicen_503(cliente):
    c, _, api = cliente
    api.caido = True
    for metodo, ruta, cuerpo in (
            ("get", "/agentes/ramiro/memoria?ambito=oficio", None),
            ("post", "/agentes/ramiro/memoria", {"ambito": "oficio", "tema": "Foco", "texto": "Probar el foco."}),
            ("post", "/agentes/ramiro/memoria/10000/retirar", None)):
        r = getattr(c, metodo)(ruta, **({"json": cuerpo} if cuerpo else {}))
        assert r.status_code == 503, ruta
        assert r.json()["detail"].startswith("La memoria del Drive no contesta ahora"), ruta
    # Anotar dice que se puede volver a mandar sin duplicarla.
    r = c.post("/agentes/ramiro/memoria", json={"ambito": "oficio", "tema": "Foco", "texto": "Probar el foco."})
    assert "la misma no se duplica" in r.json()["detail"]
    # Lo que sabe nunca frena a la rutina.
    sabe = c.get("/agentes/ramiro/lo-que-sabe")
    assert sabe.status_code == 200 and sabe.json()["aviso"]


def test_sin_ser_agente_ni_admin_no_se_entra_a_la_memoria(cliente):
    c, estado, api = cliente
    estado["usuario"] = _usuario("calendario.view", "ai.precios")
    antes = len(api.pedidos)
    assert c.get("/agentes/ramiro/memoria", params={"ambito": "oficio"}).status_code == 403
    assert c.post("/agentes/ramiro/memoria", json={"ambito": "oficio", "tema": "x", "texto": "y"}).status_code == 403
    assert c.post("/agentes/ramiro/memoria/1/retirar").status_code == 403
    assert len(api.pedidos) == antes
