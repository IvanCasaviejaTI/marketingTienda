#!/usr/bin/env python3
"""Cuánta memoria ocupa de verdad la base viva de productos (app/services/base_viva.py) en el servidor, sin escribir
nada en el Drive.

Arma la base con la última extracción completa (los Excel de «Precios de la competencia/<semana>» en el Drive del
Escuadrón, SOLO LEYENDO) en un almacén en memoria (base_viva_drive.FijosEnMemoria), y después la carga en un proceso
nuevo como la carga el servidor (BaseEnDrive, en un hilo, como precalentar) y mide:

- la memoria residente (RSS) antes y después de cargarla, y el pico;
- cuánto tarda en cargar;
- lo que tardan unas búsquedas (buscar, obtener, conocidos y veredictos) y guardar la cadena más grande.

Pensado para correr como trabajo de una vez en Render (la misma máquina y la misma imagen que el servidor, en su
propia instancia: no le saca memoria al que atiende):

    python -m scripts.base_viva_medir --rapido      # unos 7 min (en una PC, 3,5): los mismos productos
    python -m scripts.base_viva_medir               # la extracción entera: unos 45 min (en una PC, 22,5)

`--rapido`: de las cadenas que vienen en partes (Disco en 2, Devoto en 4) lee solo la última parte. Cada parte trae
casi todos los productos, con otras sucursales (29/12/2026: la última de Disco, 58.453 de 58.486; la de Devoto, 57.208
de 57.233), así que la base queda casi igual (400.172 productos de 400.230; solo cambia de qué sucursal es el precio)
y se leen 1,6 millones de filas de Excel en vez de 5,6. Otras opciones:

    --cadenas Disco Devoto Geant Ta-Ta ElDorado      # solo esas (los nombres de las filas; «GDU» son las tres)
    --semana 2026-12-29                              # esa semana (sin, la última del Drive)
    --secciones                                      # con la sección de Tienda de cada producto (baja el feed)
    --excel-carpeta D                                # los Excel de una carpeta de la PC, en vez del Drive
    --base-carpeta X                                 # una base ya armada (base_viva_semilla.py --salida X): solo
                                                     # la carga y las búsquedas

**Nunca escribe en el Drive**: al Drive solo le pide listar y bajar (GET; cualquier otro pedido se corta antes de
salir), la base se arma en memoria y, para cargarla en un proceso nuevo, pasa por una carpeta temporal del disco de la
máquina que se borra al terminar. Todo lo que dice va con print(..., flush=True): se ve en los registros del trabajo.
Al final, una línea «=== RESUMEN {json}».
"""
from __future__ import annotations

import argparse
import asyncio
import gc
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AQUI = Path(__file__).resolve().parent
for _ruta in (str(AQUI.parent), str(AQUI)):
    if _ruta not in sys.path:
        sys.path.insert(0, _ruta)

# Lo que dio la semilla entera del 29/12/2026 (24 cadenas): para estimar si se mide solo una parte.
PRODUCTOS_SEMILLA_COMPLETA = 400_230
GDU = ("Disco", "Devoto", "Geant")
CONSULTAS = ("aceite de girasol", "yerba 1 kg", "televisor 50", "leche descremada", "arroz", "coca cola 1.5 l",
             "detergente", "heladera", "pañales", "cafe")


def decir(texto: str) -> None:
    print(texto, flush=True)


def mb(n_bytes: float | None) -> float | None:
    return None if n_bytes is None else round(n_bytes / (1 << 20), 1)


def n(numero: int) -> str:
    """«400.230». Pura."""
    return f"{numero:,}".replace(",", ".")


# --------------------------------------------------------------------------- la memoria del proceso

def memoria() -> dict:
    """{"rss": MB residentes ahora, "pico": el máximo del proceso} en Linux (Render), Windows o macOS."""
    if sys.platform.startswith("linux"):
        datos = {}
        try:
            for linea in Path("/proc/self/status").read_text().splitlines():
                clave, _, valor = linea.partition(":")
                if clave in ("VmRSS", "VmHWM"):
                    datos[clave] = int(valor.split()[0]) * 1024
        except OSError:
            pass
        return {"rss": mb(datos.get("VmRSS")), "pico": mb(datos.get("VmHWM"))}
    if sys.platform == "win32":
        import ctypes  # noqa: PLC0415
        from ctypes import wintypes  # noqa: PLC0415

        class Contadores(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                        ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                        ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]

        c = Contadores()
        c.cb = ctypes.sizeof(c)
        actual = ctypes.windll.kernel32.GetCurrentProcess
        actual.restype = wintypes.HANDLE
        info = ctypes.windll.psapi.GetProcessMemoryInfo
        info.argtypes = [wintypes.HANDLE, ctypes.POINTER(Contadores), wintypes.DWORD]
        if info(actual(), ctypes.byref(c), c.cb):
            return {"rss": mb(c.WorkingSetSize), "pico": mb(c.PeakWorkingSetSize)}
        return {"rss": None, "pico": None}
    import resource  # noqa: PLC0415

    return {"rss": None, "pico": mb(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)}


def limite_del_contenedor() -> float | None:
    """El tope de memoria del contenedor (cgroup), en MB, si se puede leer."""
    for ruta in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            valor = Path(ruta).read_text().strip()
        except OSError:
            continue
        if valor.isdigit() and int(valor) < 1 << 50:
            return mb(int(valor))
    return None


# --------------------------------------------------------------------------- solo lectura

class DriveSoloLectura:
    """El Drive del Escuadrón con lo único que hace falta para bajar los Excel: listar y pedir con GET. Cualquier
    otro pedido (subir, cambiar, borrar) se corta acá, antes de salir."""

    def __init__(self, drive):
        self._drive = drive

    def listar(self, q: str, campos: str | None = None) -> list[dict]:
        return self._drive.listar(q, campos) if campos else self._drive.listar(q)

    def api(self, metodo: str, ruta: str, **kw):
        if str(metodo).upper() != "GET":
            raise PermissionError(f"base_viva_medir no escribe en el Drive ({metodo})")
        return self._drive.api(metodo, ruta, **kw)

    def __getattr__(self, nombre: str):
        raise PermissionError(f"base_viva_medir no escribe en el Drive ({nombre})")


def sin_drive_para_la_base(bvd) -> None:
    """Que la base que se mide no pueda llegar al Drive por ningún camino: ni la del proceso ni FijosEnDrive. Y que
    guardar escriba siempre (en la memoria), aunque ARCHIVOS_EN_DRIVE=0 apague las subidas del servidor."""
    def prohibido(*_a, **_k):
        raise PermissionError("base_viva_medir no escribe en el Drive")

    bvd.FijosEnDrive = prohibido
    bvd.fijos_del_proceso = lambda: None
    bvd.subidas_encendidas = lambda: True


# --------------------------------------------------------------------------- 1. armar la base (solo leyendo)

def elegir_archivos(por_cadena: dict[str, list[str]], cadenas: set[str] | None, rapido: bool) -> dict[str, list[str]]:
    """Las cadenas pedidas (None: todas) y, con `rapido`, solo la última parte de las que vienen en partes. Pura."""
    salida = {}
    for cadena, nombres in sorted(por_cadena.items()):
        if cadenas is not None and cadena not in cadenas:
            continue
        salida[cadena] = nombres[-1:] if rapido else nombres
    return salida


def fuente(leer_filas, archivos: dict[str, list[str]], visto, secciones):
    """(cadena, productos) de cada cadena, como base_viva_semilla (una fila por producto: la sucursal preferida o la
    primera). `leer_filas(nombre)` da las filas de un Excel."""
    import base_viva_semilla as semilla  # noqa: PLC0415

    for cadena, nombres in archivos.items():
        t0 = time.monotonic()
        filas_leidas = [0]

        def filas():
            for n in nombres:
                for f in leer_filas(n):
                    filas_leidas[0] += 1
                    yield f
        elegidas = semilla.elegir(filas(), cadena)
        productos = [semilla.producto_de_fila(cadena, c, f, visto, secciones.de(cadena, c, f))
                     for c, f in elegidas.items()]
        decir(f"    {cadena}: {len(nombres)} Excel, {n(filas_leidas[0])} filas, {n(len(productos))} productos en "
              f"{time.monotonic() - t0:.0f} s · memoria {memoria()['rss']} MB")
        yield cadena, productos


def de_carpeta(carpeta: Path, cadenas, rapido: bool, secciones):
    import base_viva_semilla as semilla  # noqa: PLC0415

    nombres = [p.name for p in carpeta.glob("*.xlsx")]
    fecha = semilla.fecha_de(nombres)
    archivos = elegir_archivos(semilla.archivos_por_cadena(nombres), cadenas, rapido)
    decir(f"=== Excel de {carpeta} ({fecha}): {sum(map(len, archivos.values()))} archivos de {len(archivos)} cadenas")
    return fecha, fuente(lambda n: semilla.filas_de_excel(carpeta / n), archivos, semilla.cuando_de(fecha), secciones)


def de_drive(semana: str | None, cadenas, rapido: bool, secciones, tmp: Path):
    """Lo mismo, bajando de a un Excel de «Precios de la competencia/<semana>» (solo lectura) a la carpeta temporal y
    borrándolo apenas se leyó."""
    import base_viva_semilla as semilla  # noqa: PLC0415
    import drive_escuadron as de  # noqa: PLC0415

    d = DriveSoloLectura(de.Drive.conectar(**({} if de.hay_drive() else {"archivo": de.CREDENCIALES})))
    raiz = d.listar(de.consulta(de.RAIZ, "root", carpeta=True))
    if not raiz:
        raise SystemExit("No está la carpeta «Precios de la competencia» en el Drive")
    semanas = [s for s in d.listar(de.consulta(None, raiz[0]["id"], carpeta=True)) if de.es_semana(s["name"])]
    elegida = next((s for s in semanas if s["name"] == semana), None) if semana else (semanas[-1] if semanas else None)
    if elegida is None:
        raise SystemExit(f"No está la semana {semana or '(ninguna)'} en el Drive")
    en_el_drive = {f["name"]: f for f in d.listar(de.consulta(None, elegida["id"]))}
    fecha = semilla.fecha_de(list(en_el_drive)) or elegida["name"]
    archivos = elegir_archivos(semilla.archivos_por_cadena(list(en_el_drive)), cadenas, rapido)
    pesan = sum(int(en_el_drive[n].get("size") or 0) for ns in archivos.values() for n in ns)
    decir(f"=== Drive: «{de.RAIZ}/{elegida['name']}», {sum(map(len, archivos.values()))} Excel de {len(archivos)} "
          f"cadenas ({mb(pesan)} MB), solo leyendo")

    def leer_filas(nombre: str):
        ruta = tmp / "excel.xlsx"
        t0 = time.monotonic()
        r = d.api("GET", f"files/{en_el_drive[nombre]['id']}", params={"alt": "media"}, timeout=(15, 600),
                  stream=True)
        with open(ruta, "wb") as out:
            for parte in r.iter_content(1 << 20):
                out.write(parte)
        decir(f"      bajado {nombre} ({mb(ruta.stat().st_size)} MB en {time.monotonic() - t0:.0f} s)")
        try:
            yield from semilla.filas_de_excel(ruta)
        finally:
            ruta.unlink(missing_ok=True)

    return fecha, fuente(leer_filas, archivos, semilla.cuando_de(fecha), secciones)


def armar(a, tmp: Path) -> Path:
    """La base armada en memoria (FijosEnMemoria) y copiada a una carpeta temporal para cargarla en otro proceso.
    Devuelve esa carpeta."""
    import base_viva_semilla as semilla  # noqa: PLC0415

    from app.services import base_viva_drive as bvd  # noqa: PLC0415

    sin_drive_para_la_base(bvd)
    cadenas = None
    if a.cadenas:
        cadenas = set()
        for c in a.cadenas:
            cadenas.update(GDU if c == "GDU" else (c,))
    secciones = semilla.Secciones(a.secciones)
    if a.excel_carpeta:
        fecha, origen = de_carpeta(Path(a.excel_carpeta), cadenas, a.rapido, secciones)
    else:
        fecha, origen = de_drive(a.semana, cadenas, a.rapido, secciones, tmp)
    fijos = bvd.FijosEnMemoria()
    t0 = time.monotonic()
    r = semilla.correr(origen, fijos, {"fuente": "base_viva_medir", "fecha": fecha})
    m = memoria()
    decir(f"=== Base armada en memoria: {n(r['productos'])} productos de {len(r['cadenas'])} cadenas, "
          f"{len(fijos.archivos)} archivos ({mb(sum(len(x['datos']) for x in fijos.archivos.values()))} MB "
          f"comprimidos) en {time.monotonic() - t0:.0f} s · armarla: pico {m['pico']} MB")
    carpeta = tmp / "base"
    for clave, archivo in fijos.archivos.items():
        ruta = carpeta / clave
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_bytes(archivo["datos"])
    return carpeta


# --------------------------------------------------------------------------- 2. cargarla como el servidor

async def _medir_busquedas(bv, base) -> dict:
    tiempos: dict = {}

    async def cronometrar(nombre, corutina_fn, veces=3):
        mejores = []
        resultado = None
        for _ in range(veces):
            t0 = time.perf_counter()
            resultado = await corutina_fn()
            mejores.append((time.perf_counter() - t0) * 1000)
        tiempos[nombre] = {"primera_ms": round(mejores[0], 1), "mejor_ms": round(min(mejores), 1),
                           "resultados": len(resultado)}
        return resultado

    hallados = {}
    for q in CONSULTAS:
        hallados[q] = await cronometrar(f"buscar «{q}»", lambda q=q: bv.buscar(q))
    # Como si Valentina hubiera juzgado lo que trajo cada búsqueda: así conocidos y veredictos tienen qué contestar.
    todos = []
    for q, ps in hallados.items():
        clase = bv.clase_de(q)
        todos += [bv.Veredicto(p.id, clase, i % 3 != 0, "medición") for i, p in enumerate(ps)]
    await bv.guardar_veredictos(todos)
    for q in CONSULTAS[:3]:
        clase = bv.clase_de(q)
        await cronometrar(f"conocidos «{clase}»", lambda clase=clase: bv.conocidos(clase))
        ids = [p.id for p in hallados[q]]
        await cronometrar(f"veredictos de {len(ids)} «{clase}»", lambda clase=clase, ids=ids: bv.veredictos(clase, ids))
    ids = [p.id for ps in hallados.values() for p in ps][:300]
    await cronometrar(f"obtener {len(ids)}", lambda: bv.obtener(ids))
    # Lo que hace una búsqueda al terminar: sumar productos nuevos; y lo que hace el servidor cada minuto: guardar
    # (acá, en la memoria) las cadenas que cambiaron. Con la más grande.
    grande = max(base.tablas.values(), key=len) if base.tablas else None
    if grande is not None:
        nuevos = [bv.ProductoBase(id=bv.id_de(grande.cadena, f"medir-{i}"), cadena=grande.cadena, codigo=f"medir-{i}",
                                  nombre=f"Producto de la medición {i}", precio=100.0 + i) for i in range(20)]
        t0 = time.perf_counter()
        await bv.agregar_o_actualizar(nuevos)
        tiempos["sumar 20 productos"] = {"mejor_ms": round((time.perf_counter() - t0) * 1000, 1)}
        t0 = time.perf_counter()
        escritos = await asyncio.to_thread(base.guardar)
        tiempos[f"guardar {grande.cadena} ({n(len(grande))} productos) y los veredictos"] = {
            "mejor_ms": round((time.perf_counter() - t0) * 1000, 1), "archivos": escritos}
    return tiempos


def cargar(carpeta: Path) -> dict:
    """En un proceso nuevo: carga la base de la carpeta como el servidor y mide. Devuelve lo medido."""
    from app.services import base_viva as bv  # noqa: PLC0415
    from app.services import base_viva_drive as bvd  # noqa: PLC0415

    sin_drive_para_la_base(bvd)
    gc.collect()
    m_importado = memoria()
    fijos = bvd.FijosEnMemoria()
    for ruta in sorted(carpeta.rglob("*")):
        if ruta.is_file():
            fijos.escribir(ruta.relative_to(carpeta).as_posix(), ruta.read_bytes(), "application/gzip")
    comprimido = sum(len(x["datos"]) for x in fijos.archivos.values())
    gc.collect()
    m_antes = memoria()
    decir(f"=== Proceso nuevo: {m_antes['rss']} MB antes de cargar (con los {mb(comprimido)} MB comprimidos que baja "
          f"del Drive; {m_importado['rss']} MB sin ellos)")

    # Como el servidor: BaseEnDrive con lo de siempre (guarda cada minuto, revisa cada 15 min) y la carga en un hilo,
    # que es lo que hace precalentar al arrancar.
    base = bvd.BaseEnDrive(fijos)
    bv.usar(base)
    t0 = time.monotonic()
    base.asegurar()
    while not base.lista and base.error is None and time.monotonic() - t0 < 900:
        time.sleep(0.02)
    pared = time.monotonic() - t0
    if not base.lista:
        raise SystemExit(f"La base no se pudo cargar ({base.error or 'más de 15 min'})")
    m_cargada = memoria()
    gc.collect()
    m_despues = memoria()
    por_cadena = {c: len(t) for c, t in sorted(base.tablas.items())}   # antes de sumar los de la medición
    productos = sum(por_cadena.values())
    decir(f"=== Cargada en {base.cargada_en_s} s ({pared:.1f} s de reloj): {n(productos)} productos de "
          f"{len(base.tablas)} cadenas")
    decir(f"    memoria: {m_cargada['rss']} MB al terminar de cargar, {m_despues['rss']} MB después de limpiar; "
          f"pico del proceso {m_despues['pico']} MB")

    tiempos = asyncio.run(_medir_busquedas(bv, base))
    for nombre, t in tiempos.items():
        extra = f", {t['resultados']} resultados" if "resultados" in t else ""
        primera = f" (la primera {t['primera_ms']} ms)" if "primera_ms" in t else ""
        decir(f"    {nombre}: {t['mejor_ms']} ms{primera}{extra}")
    gc.collect()
    m_final = memoria()
    suma = None if m_despues["rss"] is None or m_antes["rss"] is None else round(m_despues["rss"] - m_antes["rss"], 1)
    return {
        "productos": productos, "cadenas": len(base.tablas),
        "por_cadena": por_cadena,
        "comprimido_mb": mb(comprimido), "carga_s": base.cargada_en_s, "carga_reloj_s": round(pared, 2),
        "rss_importado_mb": m_importado["rss"], "rss_antes_mb": m_antes["rss"], "rss_cargada_mb": m_cargada["rss"],
        "rss_despues_mb": m_despues["rss"], "rss_con_busquedas_mb": m_final["rss"], "pico_mb": m_final["pico"],
        "suma_la_base_mb": suma,
        "pico_sobre_antes_mb": None if m_final["pico"] is None or m_antes["rss"] is None
        else round(m_final["pico"] - m_antes["rss"], 1),
        "tiempos": tiempos,
    }


# --------------------------------------------------------------------------- correr

def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rapido", action="store_true", help="de las cadenas en partes, solo la última parte")
    ap.add_argument("--cadenas", nargs="*", help="solo esas (los nombres de las filas; GDU = Disco, Devoto y Geant)")
    ap.add_argument("--semana", help="la carpeta de la semana en el Drive (AAAA-MM-DD); sin, la última")
    ap.add_argument("--secciones", action="store_true", help="con la sección de Tienda (baja el feed de Tienda)")
    ap.add_argument("--excel-carpeta", help="los Excel de una carpeta, en vez del Drive")
    ap.add_argument("--base-carpeta", help="una base ya armada en una carpeta: solo cargarla y medir")
    ap.add_argument("--cargar", help=argparse.SUPPRESS)   # el proceso nuevo (lo llama el mismo script)
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    if a.cargar:   # el proceso nuevo: solo cargar y medir; lo medido, en una línea para el de arriba
        r = cargar(Path(a.cargar))
        decir("=== MEDIDO " + json.dumps(r, ensure_ascii=False))
        return 0

    t0 = time.monotonic()
    decir(f"=== Base viva: medir la memoria · Python {platform.python_version()} en {platform.system()} · "
          f"{os.cpu_count()} CPU · tope del contenedor {limite_del_contenedor() or 'sin dato'} MB · "
          f"{'rápido' if a.rapido else 'la extracción entera'}")
    tmp = Path(tempfile.mkdtemp(prefix="base_viva_medir_"))
    try:
        armado = {}
        if a.base_carpeta:
            carpeta = Path(a.base_carpeta)
        else:
            carpeta = armar(a, tmp)
            armado = {"armar_s": round(time.monotonic() - t0), "armar_pico_mb": memoria()["pico"]}
        # Un proceso nuevo, para que lo que ocupó armarla (openpyxl, las filas) no se cuente. Lo que dice se ve a
        # medida que lo dice.
        hijo = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--cargar", str(carpeta)],
                                cwd=str(AQUI.parent), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        medido = None
        for linea in hijo.stdout:
            linea = linea.rstrip("\r\n")
            if linea.startswith("=== MEDIDO "):
                medido = json.loads(linea[len("=== MEDIDO "):])
            else:
                decir(linea)
        if hijo.wait() != 0 or medido is None:
            decir(f"!!! La carga no se pudo medir (código {hijo.returncode})")
            return 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    resumen = {**armado, **medido, "total_s": round(time.monotonic() - t0)}
    suma = medido.get("suma_la_base_mb")
    if suma is not None and medido["productos"]:
        cada_100k = round(suma * 100_000 / medido["productos"], 1)
        resumen["mb_cada_100_000"] = cada_100k
        # Con pocas cadenas, lo fijo de cada una pesa de más: se estima recién desde 50.000 productos.
        if 50_000 <= medido["productos"] < 0.95 * PRODUCTOS_SEMILLA_COMPLETA:
            resumen["estimado_semilla_completa_mb"] = round(cada_100k * PRODUCTOS_SEMILLA_COMPLETA / 100_000)
    decir("")
    decir(f"=== La base suma {suma} MB residentes al servidor ({n(medido['productos'])} productos: "
          f"{resumen.get('mb_cada_100_000')} MB cada 100.000); pico al cargar, {medido['pico_sobre_antes_mb']} MB "
          f"sobre lo de antes; carga en {medido['carga_s']} s")
    if "estimado_semilla_completa_mb" in resumen:
        decir(f"    Con los {n(PRODUCTOS_SEMILLA_COMPLETA)} productos de la semilla completa, unos "
              f"{resumen['estimado_semilla_completa_mb']} MB")
    decir("=== RESUMEN " + json.dumps(resumen, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
