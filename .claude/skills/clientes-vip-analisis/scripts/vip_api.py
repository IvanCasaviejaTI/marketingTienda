#!/usr/bin/env python3
"""Valentina y la plataforma: bajar los datos de Clientes VIP, publicar, y su memoria.

Valentina (Escuadrón Lechuza) trabaja desde la nube con su propia cuenta de Core
Tienda (permisos `clientes_vip.view` y `clientes_vip.cargar`). Las credenciales
las pone la rutina en variables de entorno; no van en el repo (es público).

    export VIP_API=https://core-tienda-api.onrender.com/api/v1
    export VIP_EMAIL=...  VIP_CLAVE=...

    python3 vip_api.py estado                          # último mes cargado, último informe, cargas
    python3 vip_api.py bajar $S/vip                    # todo para analizar (CSV, detalle .gz, números, memoria)
    python3 vip_api.py memoria                         # lo que aprendió (JSON)
    python3 vip_api.py acciones [--buscar "cupón"]     # las acciones de Fidelidad y cómo rindieron (solo totales)
    python3 vip_api.py etapa5 [--mes 2026-11]           # días, margen, oportunidades, ofertas, escenarios y estados (totales)
    python3 vip_api.py etapa6                          # sexo y edad, la tienda, Loyalty y Salesforce (solo agregados)
    python3 vip_api.py cruce [--mes 2026-11]           # las acciones del mes cruzadas con la venta VIP, en frases
    python3 vip_api.py anotar --tema "..." --texto "..." --fuente "mail de Ivan del 26/11"
    python3 vip_api.py retirar 12                      # una nota que dejó de valer (queda en el historial)
    python3 vip_api.py publicar --mes 2026-10 --informe informe.md --prediccion prediccion.json
    python3 vip_api.py clientes --mes 2026-10 --csv clientes.csv
    python3 vip_api.py procesados $S/procesados.txt     # bajar los ids de mails ya contestados
    python3 vip_api.py guardar-procesados $S/procesados.txt  # guardarlos de vuelta

`clientes.csv` (separado por ;): id_cliente;riesgo_abandono;proxima_categoria;
probabilidad_proxima;potencial_mensual;descubrio;dejo;frecuencia;mix;accion
(riesgo y probabilidad de 0 a 1; potencial en pesos por mes; lo demás, texto corto).

«procesados», «bajar» y «publicar» además le cuentan a la oficina del Escuadrón Lechuza qué está
haciendo (EN_LA_OFICINA), para que la vean trabajando. Si la plataforma no lo acepta, sigue igual.
Cuando «publicar» sale bien, deja en su escritorio «El informe de Clientes VIP», con el enlace a esa
pantalla (ENTREGA; 14/12/2026). Sin ningún dato de los clientes.

Sin dependencias: solo la biblioteca estándar.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import csv
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

API = os.environ.get("VIP_API", "https://core-tienda-api.onrender.com/api/v1").rstrip("/")
# Uruguay no tiene horario de verano desde 2015.
MONTEVIDEO = dt.timezone(dt.timedelta(hours=-3))
TANDA = 2000
_token: str | None = None
# Lo que la oficina del Escuadrón muestra de Valentina en cada paso, y por cuántos minutos (después,
# vuelve a descansar sola). Sin ningún dato de los clientes: la oficina la ve más gente.
EN_LA_OFICINA = {
    "procesados": ("Leyendo y contestando sus mails", 30),
    "bajar": ("Analizando Clientes VIP", 180),
    "publicar": ("Publicando el informe de Clientes VIP", 30),
}
# Lo que deja en su escritorio cuando publica el informe (solo el título y la pantalla: nada de clientes).
ENTREGA = ("El informe de Clientes VIP", "/clientes-vip")


def _pedir(metodo: str, ruta: str, cuerpo=None, crudo: bool = False, timeout: int = 300, intentos: int = 3):
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(API + ruta, data=datos, method=metodo)
    req.add_header("User-Agent", "escuadron-lechuza-valentina")
    if datos is not None:
        req.add_header("Content-Type", "application/json")
    if _token:
        req.add_header("Authorization", f"Bearer {_token}")
    for intento in range(intentos):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                contenido = r.read()
                return contenido if crudo else (json.loads(contenido) if contenido else {})
        except urllib.error.HTTPError as e:
            texto = e.read().decode(errors="replace")[:400]
            if e.code >= 500 and intento < intentos - 1:
                continue
            raise SystemExit(f"La plataforma respondió {e.code} en {ruta}: {texto}")
        except urllib.error.URLError as e:
            if intento < intentos - 1:
                continue
            raise SystemExit(f"No se pudo llegar a la plataforma ({API}): {e.reason}. "
                             "¿La red del entorno deja entrar a ese dominio?")


def entrar() -> None:
    global _token
    email, clave = os.environ.get("VIP_EMAIL"), os.environ.get("VIP_CLAVE")
    if not email or not clave:
        raise SystemExit("Faltan VIP_EMAIL y VIP_CLAVE (están en las instrucciones de la rutina).")
    r = _pedir("POST", "/auth/login", {"email": email, "password": clave}, timeout=120)
    _token = r.get("access_token")
    if not _token:
        raise SystemExit(f"No se pudo entrar a Core Tienda: {str(r)[:200]}")


def contar(que_hace: str, minutos: int, estado: str = "trabajando", *, entrega: str | None = None,
           enlace: str | None = None) -> bool:
    """Le cuenta a la oficina del Escuadrón qué está haciendo y, si se pasa, lo que entregó (con el
    enlace a su pantalla). Es para que la vean: nunca frena el trabajo (una sola vez, con poco plazo,
    y si falla, sigue)."""
    cuerpo = {"estado": estado, "que_hace": que_hace, "minutos": minutos}
    cuerpo.update({k: v for k, v in (("entrega", entrega), ("enlace", enlace)) if v is not None})
    try:
        _pedir("PUT", "/escuadron/estado/valentina", cuerpo, timeout=15, intentos=1)
        return True
    except (SystemExit, Exception):
        return False


def estado() -> dict:
    t = _pedir("GET", "/clientes-vip/tablero")
    inf = t.get("informe") or {}
    ultimo = t.get("ultimo_mes")
    hecho = inf.get("mes") == ultimo and inf.get("autor") == "Valentina"
    # El informe sale el día después de la carga (Ivan, 25/11/2026: «al
    # siguiente día… entrar a la plataforma y verificar»): cuenta el día, en
    # Montevideo, de la carga lista más nueva que trae el último mes.
    fechas = [c["fecha"] for c in t.get("cargas", [])
              if c.get("estado") == "lista" and c.get("fecha") and ultimo in (c.get("meses") or [])]
    dia = None
    if fechas:
        f = dt.datetime.fromisoformat(max(fechas))
        dia = (f if f.tzinfo else f.replace(tzinfo=dt.timezone.utc)).astimezone(MONTEVIDEO).date()
    return {
        "ultimo_mes": ultimo,
        "clientes": t.get("clientes"),
        "ultimo_informe": {"mes": inf.get("mes"), "autor": inf.get("autor"), "fecha": inf.get("fecha")} if inf else None,
        "cargado_el": dia.isoformat() if dia else None,
        "falta_analizar": bool(ultimo) and not hecho and dia is not None
                          and dia < dt.datetime.now(MONTEVIDEO).date(),
        "cargas": [{k: c.get(k) for k in ("id", "archivo", "meses", "estado", "fecha")} for c in t.get("cargas", [])],
        "memoria": t.get("memoria"),
    }


def bajar(destino: str) -> None:
    d = Path(destino)
    (d / "detalle").mkdir(parents=True, exist_ok=True)
    for tabla in ("clientes_mes", "dimensiones", "clientes"):
        (d / f"{tabla}.csv").write_bytes(_pedir("GET", f"/clientes-vip/datos?tabla={tabla}", crudo=True, timeout=600))
    (d / "numeros.json").write_text(json.dumps(_pedir("GET", "/clientes-vip/numeros"), ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "tablero.json").write_text(json.dumps(_pedir("GET", "/clientes-vip/tablero"), ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "memoria.json").write_text(json.dumps(_pedir("GET", "/clientes-vip/memoria"), ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "acciones.json").write_text(json.dumps(acciones(), ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "etapa5.json").write_text(json.dumps(etapa5(), ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "etapa6.json").write_text(json.dumps(etapa6(), ensure_ascii=False, indent=1), encoding="utf-8")
    (d / "cruce.json").write_text(json.dumps(cruce(), ensure_ascii=False, indent=1), encoding="utf-8")
    indice = _pedir("GET", "/clientes-vip/detalle")
    (d / "detalle" / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=1), encoding="utf-8")
    for x in indice:
        nombre = f"{x['nombre']}_carga{x['carga_id']}.csv.gz"
        (d / "detalle" / nombre).write_bytes(
            _pedir("GET", f"/clientes-vip/detalle/{x['carga_id']}/{x['nombre']}", crudo=True, timeout=600))
    print(f"Listo en {d}: clientes_mes.csv, dimensiones.csv, clientes.csv, numeros.json, tablero.json, "
          f"memoria.json, acciones.json, etapa5.json, etapa6.json, cruce.json y {len(indice)} archivos de detalle (ver detalle/indice.json: qué meses trae "
          "cada carga).")


def etapa6() -> dict:
    """La etapa 6 (sexo y edad, el peso en la tienda, quiénes serían VIP hoy, Loyalty, marca propia y Salesforce): solo
    agregados, con el «Acá va» de lo que falta. Si la plataforma todavía no la tiene, lo dice y sigue."""
    try:
        return _pedir("GET", "/clientes-vip/etapa6/resumen")
    except SystemExit as e:
        return {"nota": f"No se pudo traer la etapa 6: {e}"}


def cruce(mes: str | None = None) -> dict:
    """Las acciones del mes (Calendario, Clientes VIP y competencia, lo que ve tu cuenta) cruzadas con la venta VIP:
    `frases`, cada una con su número y de dónde sale (las de «¿Qué lo explica?»), y el cruce entero. Sin mes, el último
    cargado. Solo totales. Si la plataforma todavía no lo tiene, lo dice y sigue."""
    if not mes:
        mes = _pedir("GET", "/clientes-vip/tablero").get("ultimo_mes")
        if not mes:
            return {"frases": [], "nota": "Todavía no hay meses cargados."}
    try:
        return _pedir("GET", "/ecosistema/cruce?" + urllib.parse.urlencode({"mes": mes}))
    except SystemExit as e:
        return {"frases": [], "nota": f"No se pudo traer el cruce de {mes}: {e}"}


def acciones(buscar: str | None = None) -> dict:
    """Las acciones de Fidelidad con su grupo de control y cómo rindió cada una (etapa 4): solo totales, hasta 10 de
    las vigentes (primero las medidas; las anuladas solo se cuentan) y sin montos si un lado tiene menos de 10
    clientes. Si hay más, `nota` lo dice: se busca por nombre. Si la plataforma todavía no la tiene, lo dice y sigue."""
    ruta = "/clientes-vip/acciones/resumen"
    if buscar:
        ruta += "?" + urllib.parse.urlencode({"buscar": buscar})
    try:
        return _pedir("GET", ruta)
    except SystemExit as e:
        return {"acciones": [], "nota": f"No se pudieron traer las acciones: {e}"}


def etapa5(mes: str | None = None) -> dict:
    """La etapa 5 en totales (días, margen, oportunidades, ofertas, escenarios y estados): nunca un cliente. Si la
    plataforma todavía no la tiene, lo dice y sigue."""
    ruta = "/clientes-vip/etapa5/resumen"
    if mes:
        ruta += "?" + urllib.parse.urlencode({"mes": mes})
    try:
        return _pedir("GET", ruta)
    except SystemExit as e:
        return {"secciones": {}, "nota": f"No se pudo traer la etapa 5: {e}"}


def publicar(mes: str, informe: str, prediccion: str | None, autor: str) -> dict:
    cuerpo = {"mes": mes, "analisis": Path(informe).read_text(encoding="utf-8"), "autor": autor,
              "prediccion": json.loads(Path(prediccion).read_text(encoding="utf-8")) if prediccion else {}}
    return _pedir("POST", "/clientes-vip/informes", cuerpo)


def _num(v: str, tipo):
    v = (v or "").strip()
    return tipo(float(v)) if v else None


def clientes(mes: str, ruta: str) -> int:
    filas = []
    with open(ruta, encoding="utf-8") as f:
        for r in csv.DictReader(f, delimiter=";"):
            filas.append({
                "id_cliente": int(r["id_cliente"]),
                "riesgo_abandono": _num(r.get("riesgo_abandono"), float),
                "proxima_categoria": (r.get("proxima_categoria") or None),
                "probabilidad_proxima": _num(r.get("probabilidad_proxima"), float),
                "potencial_mensual": _num(r.get("potencial_mensual"), int),
                **{k: ((r.get(k) or "").strip()[:400] or None) for k in ("descubrio", "dejo", "frecuencia", "mix", "accion")},
            })
    for i in range(0, len(filas), TANDA):
        _pedir("POST", "/clientes-vip/valentina/clientes", {"mes": mes, "filas": filas[i:i + TANDA]})
    return len(filas)


TEMA_PROCESADOS = "_correo_procesado"
# La lista de mails ya contestados vive en notas de memoria de hasta 4000 caracteres (la ruta /clientes-vip/memoria).
# Hasta el 22/12/2026 se guardaban «los últimos 300» en orden alfabético en una sola nota: 300 ids de Gmail («gm-» y
# 19 números) son unos 6900 caracteres, el PATCH daba 422, la lista guardada quedaba congelada y en la vuelta
# siguiente `leer` le volvía a traer los mismos mails (la revisión del 22/12/2026). Ahora: los más nuevos primero
# (el orden del archivo, que `marcar` va sumando al final), comprimidos (un id de Gmail, «.g» y el número en base 36;
# uno de Resend, «.r» y el UUID en base64) y repartidos en hasta NOTAS_PROCESADOS notas de TOPE_NOTA caracteres
# (unos 1000 ids, varias semanas de correo). Lo que no entra son los más viejos, que `leer --dias 14` ya no trae.
TOPE_NOTA = 3990
NOTAS_PROCESADOS = 4
CABECERA_PROCESADOS = "#mails"
_CIFRAS_36 = "0123456789abcdefghijklmnopqrstuvwxyz"


def comprimir_id(id_: str) -> str:
    """Un id de mail, más corto: «gm-<número>» → «.g<base 36>»; un UUID de Resend → «.r<base64url>»; otro, igual.
    Pura."""
    if id_.startswith("gm-") and id_[3:].isdigit() and len(id_) <= 23:
        n, salida = int(id_[3:]), ""
        while True:
            n, r = divmod(n, 36)
            salida = _CIFRAS_36[r] + salida
            if not n:
                break
        return ".g" + salida
    try:
        u = uuid.UUID(id_)
    except ValueError:
        return id_
    if str(u) != id_.lower():
        return id_
    return ".r" + base64.urlsafe_b64encode(u.bytes).decode().rstrip("=")


def descomprimir_id(t: str) -> str:
    """Lo contrario de comprimir_id (un id que no viene comprimido, igual). Pura."""
    try:
        if t.startswith(".g"):
            return f"gm-{int(t[2:], 36)}"
        if t.startswith(".r"):
            return str(uuid.UUID(bytes=base64.urlsafe_b64decode(t[2:] + "==")))
    except (ValueError, binascii.Error):
        return t
    return t


def _notas_procesados() -> list[dict]:
    """Las notas de la lista, en el orden en que se crearon (la primera tiene los más nuevos)."""
    return sorted((m for m in _pedir("GET", "/clientes-vip/memoria") if m.get("tema") == TEMA_PROCESADOS),
                  key=lambda m: m.get("id") or 0)


def repartir_procesados(ids: list[str]) -> list[str]:
    """Los textos de las notas: los ids del archivo (el más nuevo al final), sin repetir, los más nuevos primero,
    comprimidos y repartidos en hasta NOTAS_PROCESADOS textos de hasta TOPE_NOTA caracteres (el primero con los más
    nuevos; adentro de cada uno, del más viejo al más nuevo). Pura."""
    nuevos_primero = [comprimir_id(i) for i in dict.fromkeys(reversed(ids))]
    trozos: list[list[str]] = []
    actual: list[str] = []
    largo = len(CABECERA_PROCESADOS)
    for c in nuevos_primero:
        if largo + 1 + len(c) > TOPE_NOTA:
            trozos.append(actual)
            actual, largo = [], len(CABECERA_PROCESADOS)
            if len(trozos) == NOTAS_PROCESADOS:
                break
        actual.append(c)
        largo += 1 + len(c)
    if actual and len(trozos) < NOTAS_PROCESADOS:
        trozos.append(actual)
    return [" ".join([CABECERA_PROCESADOS] + list(reversed(t))) for t in trozos]


def ids_de_las_notas(textos: list[str]) -> list[str]:
    """Los ids de los textos de las notas (el primero con los más nuevos), en el orden del archivo: el más nuevo al
    final. Una nota de antes (ids sueltos, sin cabecera) se lee igual. Pura."""
    salida: list[str] = []
    for texto in reversed(textos):
        salida += [descomprimir_id(t) for t in texto.split() if not t.startswith("#")]
    return list(reversed(list(dict.fromkeys(reversed(salida)))))


def procesados(ruta: str) -> int:
    ids = ids_de_las_notas([str(n.get("texto") or "") for n in _notas_procesados()])
    Path(ruta).write_text("\n".join(ids) + ("\n" if ids else ""), encoding="utf-8")
    return len(ids)


def guardar_procesados(ruta: str) -> int:
    ids = Path(ruta).read_text(encoding="utf-8").split() if Path(ruta).exists() else []
    if not ids:
        return 0
    textos = repartir_procesados(ids)
    notas = _notas_procesados()
    for i, texto in enumerate(textos):
        if i < len(notas):
            _pedir("PATCH", f"/clientes-vip/memoria/{notas[i]['id']}", {"texto": texto})
        else:
            _pedir("POST", "/clientes-vip/memoria", {"tema": TEMA_PROCESADOS, "texto": texto,
                                                     "fuente": "lista técnica: mails ya contestados"})
    for sobra in notas[len(textos):]:
        _pedir("PATCH", f"/clientes-vip/memoria/{sobra['id']}", {"activo": False})
    return len(ids_de_las_notas(textos))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("estado")
    b = sub.add_parser("bajar"); b.add_argument("destino")
    sub.add_parser("memoria")
    ac = sub.add_parser("acciones"); ac.add_argument("--buscar")
    e5 = sub.add_parser("etapa5"); e5.add_argument("--mes")
    sub.add_parser("etapa6")
    cr = sub.add_parser("cruce"); cr.add_argument("--mes")
    a = sub.add_parser("anotar"); a.add_argument("--tema", required=True); a.add_argument("--texto", required=True)
    a.add_argument("--fuente", default="")
    r = sub.add_parser("retirar"); r.add_argument("id", type=int)
    p = sub.add_parser("publicar"); p.add_argument("--mes", required=True); p.add_argument("--informe", required=True)
    p.add_argument("--prediccion"); p.add_argument("--autor", default="Valentina")
    c = sub.add_parser("clientes"); c.add_argument("--mes", required=True); c.add_argument("--csv", required=True)
    pr = sub.add_parser("procesados"); pr.add_argument("archivo")
    gp = sub.add_parser("guardar-procesados"); gp.add_argument("archivo")
    args = ap.parse_args()

    entrar()
    if args.cmd in EN_LA_OFICINA:
        contar(*EN_LA_OFICINA[args.cmd])
    if args.cmd == "estado":
        print(json.dumps(estado(), ensure_ascii=False, indent=1))
    elif args.cmd == "bajar":
        bajar(args.destino)
    elif args.cmd == "memoria":
        print(json.dumps(_pedir("GET", "/clientes-vip/memoria"), ensure_ascii=False, indent=1))
    elif args.cmd == "etapa6":
        print(json.dumps(etapa6(), ensure_ascii=False, indent=1))
    elif args.cmd == "cruce":
        print(json.dumps(cruce(args.mes), ensure_ascii=False, indent=1))
    elif args.cmd == "acciones":
        print(json.dumps(acciones(args.buscar), ensure_ascii=False, indent=1))
    elif args.cmd == "etapa5":
        print(json.dumps(etapa5(args.mes), ensure_ascii=False, indent=1))
    elif args.cmd == "anotar":
        print(json.dumps(_pedir("POST", "/clientes-vip/memoria", {"tema": args.tema, "texto": args.texto,
                                                                   "fuente": args.fuente}), ensure_ascii=False))
    elif args.cmd == "retirar":
        print(json.dumps(_pedir("PATCH", f"/clientes-vip/memoria/{args.id}", {"activo": False}), ensure_ascii=False))
    elif args.cmd == "publicar":
        print(json.dumps(publicar(args.mes, args.informe, args.prediccion, args.autor), ensure_ascii=False)[:300])
        contar("", 1, "descansando", entrega=ENTREGA[0], enlace=ENTREGA[1])
    elif args.cmd == "clientes":
        print(f"{clientes(args.mes, args.csv)} clientes publicados")
    elif args.cmd == "procesados":
        print(f"{procesados(args.archivo)} mails ya contestados")
    elif args.cmd == "guardar-procesados":
        print(f"{guardar_procesados(args.archivo)} guardados")


if __name__ == "__main__":
    sys.exit(main())
