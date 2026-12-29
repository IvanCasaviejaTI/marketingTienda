#!/usr/bin/env python3
"""La corrida de las campañas de la competencia en el servidor de la plataforma (Render).

De lunes a viernes a las 7:30 (hora de Montevideo), o cuando un admin la pide, la lanza
app/services/campanas_competencia.py en un proceso aparte: si se pasa de memoria o de los 30
minutos de tope, se corta este proceso y no la API. Una sola por vez.

    python corrida_en_la_plataforma.py --fecha 2026-12-07 [--salida /tmp/x]

1. Baja del Storage los JSON de los últimos 10 días (el último es «el anterior», para «Nuevas hoy»).
2. Corre las 22 cadenas y los bancos (campanas_del_dia.py, --camino plataforma). Sin OCR: en el
   servidor (512 MB hasta el 14/12/2026) no entraba; el texto de los banners lo lee Valentina (lecturas_valentina.py).
   Las que no dejan entrar al servidor (cd.DESDE_LA_OFICINA: Electrohogar, desde el 29/12/2026) no se
   intentan: van en «desde_la_oficina» y no en «no_se_pudo_leer» (no prenden el cartel de la oficina).
3. Arma el resumen del mail (resumen_del_dia.py).
4. Guarda los banners del día (por su huella), achicados a 1280 px: los que Valentina todavía no leyó
   y, desde el 15/12/2026, también los ya leídos (Mi competencia y la presentación de GDU de los lunes).
5. Guarda el día, su Excel, el resumen y el estado de la corrida, y borra lo viejo.

Sin la clave del Storage (PRECIOS_S3_*) hace lo mismo en una carpeta temporal del servidor y lo
dice («sin historial»): lo de hoy se puede bajar igual, sin comparar con días anteriores.
"""
from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import almacen_campanas as alm  # noqa: E402
import campanas_del_dia as cd  # noqa: E402
import resumen_del_dia as rd  # noqa: E402

UY = cd.UY
DIAS_HISTORIAL = 10
ANCHO = 1280
SIN_HISTORIAL = ("Sin historial: el servidor no tiene la clave del Storage (PRECIOS_S3_*). Lo de hoy se puede "
                 "bajar igual, pero «Nuevas hoy» no compara con días anteriores y se pierde al reiniciar.")


def ahora_uy() -> dt.datetime:
    return dt.datetime.now(UY)


def achicar(datos: bytes, ancho: int = ANCHO) -> bytes:
    """La imagen en JPEG, de a lo sumo `ancho` píxeles: alcanza para leerla y ocupa la quinta parte."""
    from PIL import Image

    img = Image.open(io.BytesIO(datos))
    img.seek(0)  # un GIF animado: el primer cuadro
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        fondo = Image.new("RGB", img.size, "white")
        fondo.paste(img, mask=img.split()[-1])
        img = fondo
    else:
        img = img.convert("RGB")
    if img.width > ancho:
        img = img.resize((ancho, max(1, round(img.height * ancho / img.width))))
    out = io.BytesIO()
    img.save(out, "JPEG", quality=80, optimize=True)
    return out.getvalue()


def banners_para_guardar(promos: list[dict], guardados: set[str]) -> list[tuple[str, str]]:
    """(huella, archivo) de cada banner de hoy que no está guardado. Pura.

    Todos, también los que Valentina ya leyó (15/12/2026): «Mi competencia» muestra el banner de
    cada campaña que sigue. Valentina baja solo los que no leyó (plataforma_campanas.bajar)."""
    out, vistos = [], set()
    for f in promos:
        h, ruta = f.get("imagen_hash") or "", f.get("imagen_local") or ""
        if not h or not ruta or h in vistos or alm.clave_banner(h) in guardados:
            continue
        vistos.add(h)
        out.append((h, ruta))
    return out


def _historial(almacen: alm.Almacen, fecha: str, carpeta: Path) -> tuple[list[dict], Path | None]:
    if not almacen.hay_historial:
        return [], None
    carpeta.mkdir(parents=True, exist_ok=True)
    historial, ultimo = [], None
    for d in [x for x in alm.dias_guardados(almacen) if x < fecha][-DIAS_HISTORIAL:]:
        datos = almacen.leer(alm.clave_dia(d))
        if datos is None:
            continue
        ruta = carpeta / f"{d}.json"
        ruta.write_bytes(datos)
        try:
            historial.append(json.loads(datos.decode("utf-8")))
            ultimo = ruta
        except ValueError:
            continue
    return historial, ultimo


def correr(fecha: str, salida: Path, almacen: alm.Almacen, scrapeo=None, intento: int = 1) -> dict:
    """Toda la corrida; devuelve el estado que queda guardado. `scrapeo` es campanas_del_dia.main
    (en las pruebas, uno falso). `intento` es 2 cuando la anterior se cortó por un reinicio del
    servidor: si esta también se corta, hoy no vuelve a correr."""
    inicio = ahora_uy()
    t0 = time.time()
    almacen.guardar_json(alm.clave_dia(fecha, "estado"),
                         {"fecha": fecha, "estado": "corriendo", "intento": intento,
                          "inicio": inicio.isoformat(timespec="seconds")})
    salida.mkdir(parents=True, exist_ok=True)
    historial, anterior = _historial(almacen, fecha, salida / "historial")
    argv = ["--salida", str(salida), "--fecha", fecha, "--sin-ocr", "--camino", "plataforma"]
    if anterior:
        argv += ["--anterior", str(anterior)]
    (scrapeo or cd.main)(argv)
    ruta_json = salida / f"campanas_{fecha}.json"
    datos = json.loads(ruta_json.read_text(encoding="utf-8"))
    datos["historial"] = "ok" if almacen.hay_historial else "sin historial"
    if not almacen.hay_historial:
        datos.setdefault("avisos", []).append(SIN_HISTORIAL)

    # Los banners de hoy que no estaban guardados, achicados; y a los que Valentina ya leyó, se les
    # anota que hoy se vieron (las lecturas se guardan un año desde la última vez que se vio el banner).
    lecturas = almacen.leer_json(alm.LECTURAS, {}) or {}
    guardados = {k for k, _ in almacen.listar(alm.PREFIJO + "banners/")}
    nuevos = 0
    for h, ruta in banners_para_guardar(datos.get("promos") or [], guardados):
        try:
            almacen.guardar(alm.clave_banner(h), achicar(Path(ruta).read_bytes()))
            nuevos += 1
        except Exception as e:  # noqa: BLE001  (una imagen rara no corta la corrida)
            datos.setdefault("avisos", []).append(f"No se pudo guardar el banner {h[:10]}: {type(e).__name__}")
    vistas = {f.get("imagen_hash") for f in datos.get("promos") or []} & set(lecturas)
    if any(lecturas[h].get("vista") != fecha for h in vistas):
        for h in vistas:
            lecturas[h]["vista"] = fecha
        almacen.guardar_json(alm.LECTURAS, lecturas)
    for f in datos.get("promos") or []:
        f["imagen_local"] = ""  # una ruta del servidor no le sirve a nadie

    ruta_json.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    ruta_excel = salida / f"campanas_{fecha}.xlsx"
    cd.excel_desde_datos(datos, ruta_excel)
    resumen = rd.resumen(datos, historial)
    almacen.guardar(alm.clave_dia(fecha), ruta_json.read_bytes())
    almacen.guardar(alm.clave_dia(fecha, "excel"), ruta_excel.read_bytes())
    almacen.guardar_json(alm.clave_dia(fecha, "resumen"), resumen)
    en_portada = {f.get("imagen_hash") for f in datos.get("promos") or [] if f.get("imagen_hash")}
    borrados = alm.limpiar(almacen, dt.date.fromisoformat(fecha), en_portada)

    cadenas = datos.get("cadenas") or {}
    estado = {
        "fecha": fecha, "estado": "terminada", "intento": intento, "inicio": inicio.isoformat(timespec="seconds"),
        "fin": ahora_uy().isoformat(timespec="seconds"), "duracion_s": round(time.time() - t0, 1),
        "filas": len(datos.get("promos") or []), "nuevas": len(datos.get("nuevas_hoy") or []),
        "cadenas": len(cadenas), "cadenas_con_filas": sum(1 for x in cadenas.values() if x.get("filas")),
        "no_se_pudo_leer": [f"{c} ({x.get('detalle')})" if x.get("detalle") else c
                            for c, x in cadenas.items() if x.get("estado") not in ("ok", cd.DESDE_OFICINA)],
        "desde_la_oficina": [c for c, x in cadenas.items() if x.get("estado") == cd.DESDE_OFICINA],
        "banners_nuevos": nuevos, "borrados_por_viejos": borrados, "historial": datos["historial"],
        "comparado_con": datos.get("comparado_con"), "ocr": datos.get("ocr", ""),
    }
    almacen.guardar_json(alm.clave_dia(fecha, "estado"), estado)
    return estado


def error_sin_secretos(e: BaseException) -> str:
    """El tipo de error y dónde pasó (archivo y línea). Nunca el texto: uno del Storage puede traer su
    dirección."""
    tb = traceback.extract_tb(e.__traceback__)
    donde = f" en {Path(tb[-1].filename).name}:{tb[-1].lineno}" if tb else ""
    return f"{type(e).__name__}{donde}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fecha", help="AAAA-MM-DD (por defecto, hoy en Uruguay)")
    ap.add_argument("--salida", help="carpeta de trabajo (por defecto, una temporal que se borra al terminar)")
    ap.add_argument("--intento", type=int, default=1, help="2 si la anterior se cortó por un reinicio")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    fecha = a.fecha or ahora_uy().date().isoformat()
    almacen = alm.abrir()
    print(f"=== Campañas del {fecha} en la plataforma ({'con' if almacen.hay_historial else 'sin'} historial)", flush=True)
    try:
        if a.salida:
            estado = correr(fecha, Path(a.salida), almacen, intento=a.intento)
        else:
            with tempfile.TemporaryDirectory(prefix="campanas-") as tmp:
                estado = correr(fecha, Path(tmp), almacen, intento=a.intento)
    except Exception as e:  # noqa: BLE001
        error = error_sin_secretos(e)
        print(f"!!! La corrida falló: {error}", flush=True)
        try:
            almacen.guardar_json(alm.clave_dia(fecha, "estado"), {
                "fecha": fecha, "estado": "fallo", "intento": a.intento, "error": error,
                "fin": ahora_uy().isoformat(timespec="seconds")})
        except Exception as e2:  # noqa: BLE001
            print(f"!!! Tampoco se pudo guardar el estado: {type(e2).__name__}", flush=True)
        return 1
    print(f"=== Listo: {estado['filas']} filas de {estado['cadenas_con_filas']} cadenas, "
          f"{estado['banners_nuevos']} banners nuevos, en {estado['duracion_s']} s", flush=True)
    return 0


if __name__ == "__main__":
    if hasattr(os, "nice"):
        os.nice(10)  # en el servidor la API va primero: /health y los pedidos no esperan al scrapeo
    sys.exit(main())
