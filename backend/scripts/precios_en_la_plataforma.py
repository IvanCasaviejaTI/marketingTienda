#!/usr/bin/env python3
"""Los precios de la competencia de la semana, corridos en el servidor de la plataforma (Render).

Hasta el 08/12/2026 los corría la rutina «📊 precios de la semana» desde la nube de Claude
(precios_de_la_semana.sh), y FarmaShop y Botiga le contestan 403 a esas IP. Desde el servidor
contestan bien (Ivan, 08/12/2026: «si hoy scrapeamos desde la plataforma y podemos, significa que
podemos usar lo mismo»). Los lunes a las 0 (hora de Montevideo), o cuando un admin la pide, la
lanza app/services/precios_semana.py en un **proceso aparte**, con prioridad baja: si algo se pasa
de memoria o del tope de tiempo, se corta este proceso y no la API. Una corrida por vez.

    python precios_en_la_plataforma.py --fecha 2026-12-14 [--trabajo /tmp/x] [--cadenas GDU Ta-Ta]
                                       [--limite-paginas N] [--tope-min 170]

Hace lo mismo que precios_de_la_semana.sh, con los mismos scripts y en el mismo orden, cada uno en
su propio proceso (la memoria de uno se devuelve antes de arrancar el siguiente):

1. Cada cadena con scrapeo_total.py, con su tope (TOPES_MIN) y sin pasarse del tope de la corrida
   menos lo que se guarda para el final (RESERVA). Las que esperan al sitio (EN_PARALELO) van en una
   segunda fila, al mismo tiempo. Deja corrida.log (el log de cada cadena entero, debajo de su
   cabecera) y cadenas.tsv igual que el .sh: el veredicto los lee sin cambios. Desde el 29/12/2026,
   el scrapeo total (veredicto_scrapeo.DEL_LUNES: todas las que se bajan desde el servidor, con todas
   sus sucursales; Super en Casa y Electrohogar no dejan entrar al servidor: NO_DESDE_EL_SERVIDOR).
   LOi y Sodimac leen y ponen al día su historia de precios en el Drive del Escuadrón («Precio sin cambios
   desde», historia_precios.py: --historia auto, con el permiso del Drive de las variables de entorno).
2. El Excel liviano (scrapeo_liviano.py, el adjunto del mail: solo lo de pricing, DEL_ADJUNTO y de
   GDU sus sucursales de SUCURSALES_GDU_DEL_ADJUNTO) y resumen_semana.json.
3. El control de precios (verificar_precios.py, Ivan, 09/12/2026: «que los precios correspondan
   realmente a los precios que se muestran en la web»): 15 productos de cada cadena, en vivo, con el
   código del chequeo diario → verificacion_precios.json, que lee el veredicto. Con su propio tope
   (TOPE_CONTROL_MIN): casi todo es esperar a los sitios, y la muestra ya la dejó el scrapeo.
4. Los Excel por cadena, una fila por producto y sucursal (scrapeo_por_sucursal.py): el total, lo
   que va en los links del mail.
5. La subida de esos Excel al Storage con sus links de 7 días (subir_precios.py → links.json), solo
   con la corrida completa y la clave: sube la semana nueva y recién después borra la anterior.
   Desde el 29/12/2026, si el servidor tiene el permiso del Drive del Escuadrón (DRIVE_ESCUADRON_*),
   van primero ahí, con el liviano y 12 semanas de historia, y el Storage queda de respaldo o de
   plan B si el Drive falla (subir_precios.py y drive_escuadron.py). Subidos, se borran del disco.
6. El veredicto por cadena (veredicto_scrapeo.py --json).
7. El bloque «📥 Los archivos» del mail (archivos_del_mail.py).
8. Guarda el resumen, el veredicto, los links, el bloque y el Excel liviano en el Storage
   (almacen_precios.py).
9. El catálogo de la competencia (catalogo_competencia.py, pizarra del Escuadrón, tarjeta 3): cada
   producto con su código y su link, por sección de Tienda, para que Mi competencia muestre los precios
   de cada sección por cadena, semana a semana, y se pueda poner al día una sección a mitad de semana.
   Después de lo del mail (si no llega, el mail sale igual) y con su propio tope (TOPE_CATALOGO_MIN).
   No en una corrida de algunas cadenas ni con tope de páginas (como la subida: no reemplazan lo de
   la semana). Después, la base viva de productos (base_viva_semilla.py --jsonl, si hay permiso del Drive y no
   está apagada con BASE_VIVA=0): lo de la semana se fusiona con la base de Buscar precios. Hecho, se borran los
   JSONL; al final, el estado de la corrida, y se borra la carpeta de trabajo.

Para que entrara en Render (512 MB compartidos con la API hasta el 14/12/2026; poco disco), los JSONL se escriben
comprimidos (SCRAPEO_JSONL_GZ=1; GDU son ~5 millones de filas: ~1,8 GB sin comprimir). Nada junta todo en
memoria: cada cadena va en su proceso y escribe a medida que llega, y cada paso de después lee una cadena
(o una sucursal) por vez. Medido con GDU entero (08/12/2026, PR #163): ningún paso pasó de ~180 MB, y
el disco, de ~900 MB (lo de cada paso se borra al terminar).

Sin la clave del Storage (PRECIOS_S3_*), no sube los Excel por cadena y guarda lo demás en una
carpeta temporal del servidor (se pierde al reiniciar). Nunca escribe el texto de un error: solo
su tipo y dónde pasó (el de un error del Storage puede traer su dirección).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import almacen_precios as alm  # noqa: E402
import drive_escuadron as de  # noqa: E402  (solo biblioteca estándar al importarse)
from veredicto_scrapeo import DEL_LUNES  # noqa: E402  (solo biblioteca estándar)

UY = dt.timezone(dt.timedelta(hours=-3))  # Montevideo: UTC-3 todo el año
# Los topes de cada cadena, en minutos: los de precios_de_la_semana.sh (tope()), salvo GDU, que en
# el servidor (0,1 CPU hasta el 14/12/2026) tardaba más que en la nube: además de esperar la red, espera el procesador
# (medido el 08/12/2026 en una PC: 24 minutos y 2,4 minutos de procesador para ~4,85 millones de
# filas; con 0,1 CPU son ~24 minutos más).
# tests/test_precios_en_la_plataforma.py controla que estén todas las del .sh.
TOPES_MIN = {"GDU": 100, "Ta-Ta": 30, "ElDorado": 45, "LOi": 20, "FarmaShop": 90, "Pigalle": 20,
             "Electrohogar": 20, "CoverCompany": 20, "Farmacity": 20, "SanRoque": 30, "ElClon": 40,
             "Mosca": 30, "Divino": 20, "Botiga": 20, "DIMM": 20, "Stienda": 20, "ZonaTecno": 20, "AMV": 20,
             "Fama": 30, "EstacionHogar": 30, "SuperEnCasa": 40, "Sodimac": 30}
# Las que casi todo el tiempo esperan al sitio (FarmaShop tiene páginas de 10 a 25 s; El Clon y San
# Roque van de a una página de 12, en un sitio lento): van en una segunda fila, al mismo tiempo que
# las demás. Casi no usan el procesador, así que no le sacan nada a GDU, y la corrida termina hasta
# una hora antes (con 0,1 CPU, en una sola fila no entraban todas en el tope). Las siete del
# 09/12/2026 también: Botiga es el Magento de FarmaShop (después de FarmaShop, nunca a la vez); DIMM,
# Stienda, Zona Tecno y AMV, el listado de Fenicio como El Clon; Fama y Estación Hogar, una página
# por producto (~1,5 ms de procesador cada una, medido en una PC). En esta fila suman ~20 minutos
# desde una PC (el 09/12/2026). Super en Casa y Sodimac (del mismo día) también esperan al sitio:
# páginas de 200 y de 40, de a dos, con una pausa entre una y otra (~17 minutos más).
EN_PARALELO = ("FarmaShop", "ElClon", "SanRoque", "Botiga", "DIMM", "Stienda", "ZonaTecno", "AMV", "Fama",
               "EstacionHogar", "SuperEnCasa", "Sodimac")
TOPE_MIN = 170  # la corrida entera; la API le pasa el suyo (PRECIOS_SEMANA_TOPE_MIN, menos 10)
# Lo que se guarda para después de bajar (el liviano, los Excel por sucursal, la subida y el
# veredicto), como parte del tope: con 0,1 CPU, armar ~5 millones de filas en Excel llevaba casi tanto
# como bajarlas (medido el 08/12/2026, ver el PR). Las cadenas que no arrancan antes, no corren.
RESERVA = 0.45
# El control de precios: unos 225 productos, casi todos en lote; en una PC, con la red lenta del
# 09/12/2026 (~4 s por pedido), tardó pocos minutos. Si se pasa, se corta y el veredicto dice «falló».
# Desde el 29/12/2026, con el total, son 20 cadenas (~300 productos; Electrohogar salió ese día, como
# Super en Casa): 20 minutos, como el .sh.
TOPE_CONTROL_MIN = 20
# El catálogo de la competencia: leer los JSONL otra vez (GDU, ~5 millones de filas: un par de minutos),
# bajar el feed de Tienda para las secciones y guardar unos cientos de archivos chicos.
TOPE_CATALOGO_MIN = 20
TOPE_BASE_VIVA_MIN = 15   # la base viva de productos (base_viva_semilla.py --jsonl)
# Lo mínimo que tiene que quedarle a la corrida para armar el catálogo (va último y sin apuro: lo del mail
# ya quedó guardado; si no entra, esa semana Mi competencia sigue con el catálogo de la anterior).
MINIMO_CATALOGO_S = 4 * 60
SIN_STORAGE = ("Sin Storage: el servidor no tiene la clave (PRECIOS_S3_*). Los Excel por cadena no se "
               "subieron y lo demás quedó en una carpeta temporal del servidor, que se pierde al reiniciar.")
SIN_STORAGE_CON_DRIVE = ("Sin Storage: el servidor no tiene la clave (PRECIOS_S3_*). Los Excel por cadena están en "
                         "el Drive del Escuadrón, pero lo demás quedó en una carpeta temporal del servidor, que se "
                         "pierde al reiniciar.")


def base_viva_encendida(env) -> bool:
    """BASE_VIVA=0 apaga la base viva del todo (app/services/base_viva.encendida): los lunes no se siembra. Pura."""
    return (env.get("BASE_VIVA") or "1").strip().lower() not in ("0", "false", "no", "off")


def como_le_fue_al_drive(links: dict, hay_drive: bool) -> str:
    """Lo que dice el estado de la corrida del Drive del Escuadrón. Pura."""
    if links.get("destino") == "drive":
        return "ok"
    if links.get("drive_error"):
        return f"falló ({links['drive_error']}): los links fueron al Storage"
    return "sin conectar" if not hay_drive else "no se subió"


def ahora_uy() -> dt.datetime:
    return dt.datetime.now(UY)


def error_sin_secretos(e: BaseException) -> str:
    """El tipo de error y dónde pasó (archivo y línea). Nunca el texto."""
    tb = traceback.extract_tb(e.__traceback__)
    donde = f" en {Path(tb[-1].filename).name}:{tb[-1].lineno}" if tb else ""
    return f"{type(e).__name__}{donde}"


def entorno(trabajo: Path) -> dict:
    """El entorno de cada paso: sin búfer (una cadena cortada por su tope deja su log), los JSONL
    comprimidos, lo temporal adentro de la carpeta de trabajo (así se mide y se borra todo junto) y la
    hora de Montevideo (el liviano pone la fecha de hoy; el servidor está en UTC)."""
    tmp = trabajo / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env.update({"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8", "SCRAPEO_JSONL_GZ": "1",
                "TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp)})
    if os.name == "posix":
        env["TZ"] = "<-03>3"  # sin depender de la base de husos del sistema (python:3.11-slim no la trae)
    # Los módulos de la app piden estas variables al importarse (GDU lee la cotización del dólar con el
    # servicio de la app). En el servidor están; si no, valores de relleno, como el .sh: no se conecta a
    # ninguna base.
    env.setdefault("DATABASE_URL", "postgresql+asyncpg://relleno:relleno@localhost:5432/relleno")
    env.setdefault("APP_SECRET_KEY", "relleno")
    env.setdefault("ENCRYPTION_KEY", "Y2q_vIGd2FgQ4CqY3Fh3du3ZehOWmx4pVHPfpJC44bA=")
    return env


class Corrida:
    """La carpeta de trabajo, su corrida.log y el reloj de la corrida."""

    def __init__(self, trabajo: Path, tope_min: float, reloj=time.monotonic):
        self.trabajo = trabajo
        self.reloj = reloj
        self.inicio = reloj()
        self.hasta = self.inicio + tope_min * 60
        self.env = entorno(trabajo)
        self.log = (trabajo / "corrida.log").open("ab")
        self.candado = threading.RLock()  # las dos filas de cadenas escriben en el mismo corrida.log

    def restan_s(self) -> float:
        return self.hasta - self.reloj()

    def anotar(self, texto: str) -> None:
        with self.candado:
            self.log.write((texto + "\n").encode("utf-8"))
            self.log.flush()
            print(texto, flush=True)

    def anotar_tramo(self, cabecera: str, log: Path, avisos: list[str]) -> None:
        """La cabecera de una cadena, todo su log y sus avisos, juntos: el veredicto parte corrida.log por
        cabeceras, y con dos filas a la vez los logs no se pueden mezclar."""
        with self.candado:
            self.anotar(cabecera)
            if log.is_file():
                with log.open("rb") as f:
                    shutil.copyfileobj(f, self.log)
                self.log.flush()
            for aviso in avisos:
                self.anotar(aviso)

    def correr(self, args: list[str], tope_s: float, salida: Path | None = None) -> int:
        """Un paso en su propio proceso. 124 si pasó su tope (como `timeout` en el .sh)."""
        destino = salida.open("ab") if salida else self.log
        try:
            # En el mismo grupo que esta corrida: si la API la corta por el tope, los corta con ella.
            proc = subprocess.Popen([sys.executable, *args], cwd=str(AQUI.parent), env=self.env, stdout=destino,
                                    stderr=subprocess.STDOUT)
            try:
                return proc.wait(timeout=max(1.0, tope_s))
            except subprocess.TimeoutExpired:
                proc.kill()  # cada paso es un proceso solo (scrapeo_total usa hilos, no procesos)
                proc.wait()
                return 124
        finally:
            if salida:
                destino.close()

    def cerrar(self) -> None:
        self.log.close()


def _hora() -> str:
    return ahora_uy().strftime("%H:%M:%S")


def una_cadena(c: Corrida, cadena: str, limite_paginas: int | None, reserva_min: float) -> int | None:
    """Una cadena con scrapeo_total.py, con su tope sin pasarse del de la corrida. None si ya no quedaba
    tiempo (no va a cadenas.tsv: el veredicto dice NO CORRIÓ)."""
    disponible_min = (c.restan_s() / 60) - reserva_min
    if disponible_min < 1:
        # Empieza con «=== » para que el veredicto no lo cuente en el log de la cadena de antes.
        c.anotar(f"=== {cadena}: no corrió, se acabó el tiempo de la corrida")
        return None
    tope_min = max(1, int(min(TOPES_MIN.get(cadena, 20), disponible_min)))
    cabecera = f"=== {cadena} {_hora()} (tope {tope_min}m)"
    print(cabecera, flush=True)
    inicio = int(time.time())
    args = ["scripts/scrapeo_total.py", "--dir", str(c.trabajo), "--cadenas", cadena, "--sin-excel"]
    if limite_paginas:
        args += ["--limite-paginas", str(limite_paginas)]
    log = c.trabajo / "logs" / f"{cadena}.log"
    log.parent.mkdir(exist_ok=True)
    rc = c.correr(args, tope_min * 60, log)
    avisos = ([f"!!! {cadena} pasó su tope ({tope_min}m)"] if rc == 124 else
              [f"!!! {cadena} terminó con error (código {rc})"] if rc != 0 else [])
    with c.candado:
        with (c.trabajo / "cadenas.tsv").open("a", encoding="utf-8") as f:
            f.write(f"{cadena}\t{rc}\t{inicio}\t{int(time.time())}\n")
        c.anotar_tramo(cabecera, log, avisos)
    return rc


def bajar(c: Corrida, cadenas: list[str], limite_paginas: int | None, reserva_min: float,
          en_paralelo=EN_PARALELO) -> dict:
    """Cada cadena con scrapeo_total.py, en dos filas: las que esperan al sitio (en_paralelo) y las
    demás, en el orden de siempre. Lo que anota (corrida.log y cadenas.tsv) es lo del .sh."""
    (c.trabajo / "cadenas.tsv").touch()
    if limite_paginas:
        c.anotar(f"=== Con LIMITE_PAGINAS={limite_paginas}: para probar (el veredicto no juzga la cobertura)")
    filas = [x for x in ([k for k in cadenas if k not in en_paralelo], [k for k in cadenas if k in en_paralelo]) if x]

    def fila(lista: list[str]) -> dict:
        return {k: una_cadena(c, k, limite_paginas, reserva_min) for k in lista}
    with ThreadPoolExecutor(max_workers=len(filas) or 1) as hilos:
        hechas = [h.result() for h in [hilos.submit(fila, x) for x in filas]]
    codigos = {k: v for h in hechas for k, v in h.items()}
    return {k: codigos[k] for k in cadenas if k in codigos}


def _tope_paso(c: Corrida) -> float:
    """Cada paso de después de bajar, con lo que le queda a la corrida (y 5 minutos como mínimo)."""
    return max(300.0, c.restan_s())


def entregar(c: Corrida, fecha: str, parcial: bool, almacen: alm.Almacen, cadenas: list[str] | None = None,
             limitada: bool = False) -> dict:
    """El liviano, los Excel por cadena, la subida, el veredicto, el bloque del mail y el catálogo de la
    competencia. Lo que dice corrida.log es lo del .sh (el veredicto lo lee para «Entrega»)."""
    t = c.trabajo
    pasos: dict[str, dict] = {}

    def paso(nombre: str, args: list[str], log: str, aviso: str, tope_s: float | None = None) -> int:
        t0 = time.time()
        rc = c.correr(args, min(_tope_paso(c), tope_s) if tope_s else _tope_paso(c), t / log)
        pasos[nombre] = {"rc": rc, "segundos": round(time.time() - t0)}
        if rc != 0:
            c.anotar(f"!!! {aviso} (ver {log})")
        return rc

    liviano = t / f"Precios competencia {fecha} (resumen).xlsx"
    c.anotar(f"=== Excel liviano {_hora()}")
    paso("liviano", ["scripts/scrapeo_liviano.py", "--dir", str(t), "--excel", str(liviano)], "liviano.log",
         "no se pudo armar el Excel liviano")
    # Lo esencial para el mail, ya: si lo que sigue no llega (el tope, un reinicio), el resumen y el
    # adjunto quedan guardados igual.
    guardados = guardar(almacen, fecha, t, liviano, ("resumen", "liviano"))
    # Antes de los Excel por cadena (lo que más tarda): así el veredicto lo tiene aunque el tiempo apriete.
    c.anotar(f"=== Control de precios {_hora()}")
    # Las de esta corrida (una a mano puede pedir otras); sin nada, las de los lunes.
    pedidas = ["--cadenas", *cadenas] if cadenas else []
    paso("control", ["scripts/verificar_precios.py", "--dir", str(t), *pedidas], "control_de_precios.log",
         "no se pudo hacer el control de precios", tope_s=TOPE_CONTROL_MIN * 60)
    c.anotar(f"=== Excel por sucursal {_hora()}")
    paso("por_sucursal", ["scripts/scrapeo_por_sucursal.py", "--dir", str(t), "--fecha", fecha], "por_sucursal.log",
         "no se pudo armar el Excel por sucursal")
    hay_drive = de.hay_drive(c.env)
    if parcial:
        c.anotar("=== Sin subida: corrida parcial (la subida reemplaza los archivos de toda la semana)")
    elif not almacen.hay_storage and not hay_drive:
        c.anotar("=== Sin subida: no hay clave del Storage")
    else:
        # Con el permiso del Drive del Escuadrón, primero ahí (y el liviano también); si falla, al Storage.
        c.anotar(f"=== Subida al {'Drive del Escuadrón' if hay_drive else 'Storage'} {_hora()}")
        args = ["scripts/subir_precios.py", "--destino", str(t / "excel")]
        if liviano.is_file():
            args += ["--liviano", str(liviano)]
        paso("subida", args, "subir.log", "no se pudieron subir los Excel")
    # Subidos (o no), los Excel por cadena ya no hacen falta: el disco del servidor es poco.
    for x in (t / "excel").glob("*.xlsx"):
        x.unlink(missing_ok=True)
    c.anotar(f"=== Listo {_hora()}")

    # El veredicto lee corrida.log, cadenas.tsv, resumen.json, los JSONL y lo de la entrega.
    t0 = time.time()
    rc = c.correr(["scripts/veredicto_scrapeo.py", "--dir", str(t), "--json", str(t / "veredicto.json"),
                   "--fecha", fecha, *pedidas], _tope_paso(c), t / "veredicto.log")
    pasos["veredicto"] = {"rc": rc, "segundos": round(time.time() - t0)}
    rc = c.correr(["scripts/archivos_del_mail.py", "--dir", str(t), "--salida", str(t / "archivos.md")],
                  _tope_paso(c), t / "archivos.log")
    pasos["archivos"] = {"rc": rc}
    guardados += guardar(almacen, fecha, t, liviano, ("veredicto", "links", "archivos"))
    # El catálogo de la competencia, con los JSONL todavía en disco (lo del mail ya quedó guardado).
    if limitada or parcial:
        # Como la subida: una corrida de algunas cadenas (o para probar) no reemplaza el catálogo de la semana.
        c.anotar("=== Sin catálogo de la competencia: corrida parcial o con tope de páginas")
    elif c.restan_s() < MINIMO_CATALOGO_S:
        # Nunca a costa de la corrida: si se pasara de su tope, la API la daría por fallada entera.
        c.anotar("=== Sin catálogo de la competencia: no quedaba tiempo en la corrida")
    else:
        c.anotar(f"=== Catálogo de la competencia {_hora()}")
        args = ["scripts/catalogo_competencia.py", "--dir", str(t), "--fecha", fecha, "--salida", str(t / "catalogo.json")]
        if isinstance(almacen, alm.AlmacenLocal):
            args += ["--carpeta-local", str(almacen.carpeta)]  # el mismo lugar que el resto, sin la clave
        paso("catalogo", args, "catalogo.log", "no se pudo armar el catálogo de la competencia",
             tope_s=min(TOPE_CATALOGO_MIN * 60, c.restan_s() - 60))
        # La base viva de productos (base_viva_semilla.py): lo de la semana, con «Disponible» y «Precio sin cambios
        # desde», se fusiona con la base del Drive (la que usa Buscar precios). Con los JSONL todavía en disco.
        if de.hay_drive(c.env) and base_viva_encendida(c.env) and c.restan_s() > MINIMO_CATALOGO_S:
            c.anotar(f"=== Base viva de productos {_hora()}")
            paso("base_viva", ["scripts/base_viva_semilla.py", "--jsonl", str(t), "--fecha", fecha, "--secciones",
                               "--subir", "--informe", str(t / "base_viva.json")], "base_viva.log",
                 "no se pudo poner al día la base viva de productos",
                 tope_s=min(TOPE_BASE_VIVA_MIN * 60, c.restan_s() - 60))
    for j in list(t.glob("*.jsonl")) + list(t.glob("*.jsonl.gz")):
        j.unlink(missing_ok=True)
    return {"pasos": pasos, "guardados": guardados}


def como_quedo_el_catalogo(salida: dict | None, paso: dict | None) -> dict:
    """Lo del catálogo de la competencia que va al estado de la corrida. Pura."""
    if not paso:
        return {"estado": "no se armó"}
    if paso.get("rc") != 0 or not salida or salida.get("error"):
        motivo = (salida or {}).get("error") or ("pasó su tope" if paso.get("rc") == 124 else f"código {paso.get('rc')}")
        return {"estado": "falló", "motivo": motivo}
    return {"estado": "ok", "cadenas": len(salida.get("cadenas") or {}), "archivos": salida.get("archivos"),
            "mb": salida.get("mb"), "con_tienda": salida.get("con_tienda"), "anterior": salida.get("anterior")}


def _leer_json(ruta: Path):
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def guardar(almacen: alm.Almacen, fecha: str, t: Path, liviano: Path, cuales: tuple[str, ...]) -> list[str]:
    """Lo que baja la rutina (los que estén de `cuales`). Devuelve qué se guardó."""
    rutas = {"resumen": t / "resumen_semana.json", "veredicto": t / "veredicto.json",
             "links": t / "excel" / "links.json", "archivos": t / "archivos.md", "liviano": liviano}
    guardados = []
    for que in cuales:
        ruta = rutas[que]
        if ruta.is_file():
            almacen.guardar(alm.clave(fecha, que), ruta.read_bytes())
            guardados.append(que)
    return guardados


def correr(fecha: str, trabajo: Path, almacen: alm.Almacen, cadenas: list[str] | None = None,
           limite_paginas: int | None = None, tope_min: float = TOPE_MIN, intento: int = 1,
           reserva_min: float | None = None, reloj=time.monotonic, en_paralelo=EN_PARALELO) -> dict:
    """Toda la corrida; devuelve el estado que queda guardado. `intento` es 2 cuando la anterior se
    cortó por un reinicio del servidor: si esta también se corta, hoy no vuelve a correr."""
    inicio = ahora_uy()
    t0 = time.time()
    clave_estado = alm.clave(fecha, "estado")
    almacen.guardar_json(clave_estado, {"fecha": fecha, "estado": "corriendo", "intento": intento,
                                        "inicio": inicio.isoformat(timespec="seconds")})
    trabajo.mkdir(parents=True, exist_ok=True)
    elegidas = list(cadenas or DEL_LUNES)
    c = Corrida(trabajo, tope_min, reloj)
    reserva_min = tope_min * RESERVA if reserva_min is None else reserva_min
    try:
        codigos = bajar(c, elegidas, limite_paginas, reserva_min, en_paralelo)
        hecho = entregar(c, fecha, parcial=bool(cadenas), almacen=almacen, cadenas=cadenas,
                         limitada=bool(limite_paginas))
    finally:
        c.cerrar()
    guardados = sorted(hecho["guardados"], key=list(alm.ARCHIVOS).index)
    borrados = alm.limpiar(almacen, dt.date.fromisoformat(fecha))

    veredicto = _leer_json(trabajo / "veredicto.json") or {}
    resumen = _leer_json(trabajo / "resumen_semana.json") or {}
    links = _leer_json(trabajo / "excel" / "links.json") or {}
    indice = _leer_json(trabajo / "excel" / "indice.json") or {}
    avisos = [] if almacen.hay_storage else [SIN_STORAGE_CON_DRIVE if links.get("destino") == "drive" else SIN_STORAGE]
    hay_drive = de.hay_drive(c.env)
    drive = como_le_fue_al_drive(links, hay_drive)
    if links.get("drive_error"):
        avisos.append(f"El Drive del Escuadrón {drive} (como antes del Drive).")
    if links.get("aviso_tope"):
        avisos.append(links["aviso_tope"])
    estado = {
        "fecha": fecha, "estado": "terminada", "intento": intento,
        "inicio": inicio.isoformat(timespec="seconds"), "fin": ahora_uy().isoformat(timespec="seconds"),
        "duracion_s": round(time.time() - t0, 1),
        "cadenas": {k: ("no corrió" if v is None else "pasó su tope" if v == 124 else "ok" if v == 0 else f"código {v}")
                    for k, v in codigos.items()},
        "resultados": {r.get("cadena"): r.get("resultado") for r in veredicto.get("cadenas") or []},
        "veredicto": {"codigo": veredicto.get("codigo"), "lineas": veredicto.get("lineas") or []},
        # total_productos y fallaron son del adjunto (lo de pricing); filas_links y mb_links, del total.
        "total_productos": resumen.get("total_productos"), "fallaron": resumen.get("fallaron") or [],
        "filas_links": sum((c or {}).get("filas") or 0 for c in (indice.get("cadenas") or {}).values()),
        "mb_links": links.get("mb_total"),
        "links": len(links.get("archivos") or []), "pasos": hecho["pasos"], "guardados": guardados,
        "storage": "ok" if almacen.hay_storage else "sin storage", "borrados_por_viejos": borrados,
        "drive": drive, "carpeta_drive": (links.get("drive") or {}).get("carpeta"),
        "catalogo": como_quedo_el_catalogo(_leer_json(trabajo / "catalogo.json"), hecho["pasos"].get("catalogo")),
        "parcial": bool(cadenas), "limitada": bool(limite_paginas), "avisos": avisos,
    }
    almacen.guardar_json(clave_estado, estado)
    return estado


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fecha", help="AAAA-MM-DD (por defecto, hoy en Montevideo)")
    ap.add_argument("--trabajo", help="carpeta de trabajo (por defecto, una temporal que se borra al terminar)")
    ap.add_argument("--cadenas", nargs="*", help="solo esas (para probar: no sube los Excel por cadena)")
    ap.add_argument("--limite-paginas", type=int, help="para probar rápido (el veredicto dice LIMITADA)")
    ap.add_argument("--tope-min", type=float, default=TOPE_MIN, help="la corrida entera, en minutos")
    ap.add_argument("--intento", type=int, default=1, help="2 si la anterior se cortó por un reinicio")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    fecha = a.fecha or ahora_uy().date().isoformat()
    dt.date.fromisoformat(fecha)
    almacen = alm.abrir()
    print(f"=== Precios de la semana del {fecha} en la plataforma ({'con' if almacen.hay_storage else 'sin'} "
          "Storage)", flush=True)
    try:
        if a.trabajo:
            estado = correr(fecha, Path(a.trabajo), almacen, a.cadenas, a.limite_paginas, a.tope_min, a.intento)
        else:
            trabajo = Path(tempfile.mkdtemp(prefix="precios-"))
            try:
                estado = correr(fecha, trabajo, almacen, a.cadenas, a.limite_paginas, a.tope_min, a.intento)
            finally:
                shutil.rmtree(trabajo, ignore_errors=True)
    except Exception as e:  # noqa: BLE001
        error = error_sin_secretos(e)
        print(f"!!! La corrida falló: {error}", flush=True)
        try:
            almacen.guardar_json(alm.clave(fecha, "estado"), {
                "fecha": fecha, "estado": "fallo", "intento": a.intento, "error": error,
                "fin": ahora_uy().isoformat(timespec="seconds")})
        except Exception as e2:  # noqa: BLE001
            print(f"!!! Tampoco se pudo guardar el estado: {type(e2).__name__}", flush=True)
        return 1
    print(f"=== Listo en {estado['duracion_s']} s: " + "; ".join(estado["veredicto"]["lineas"]), flush=True)
    return 0


def _prioridad_baja() -> None:
    """En el servidor (1 CPU y 2 GB compartidos con la API desde el 14/12/2026): la API va primero, y si falta memoria
    el sistema corta primero esta corrida (y sus pasos, que lo heredan), no la API."""
    if hasattr(os, "nice"):
        os.nice(10)
    try:
        Path("/proc/self/oom_score_adj").write_text("1000")
    except OSError:
        pass


if __name__ == "__main__":
    _prioridad_baja()
    sys.exit(main())
