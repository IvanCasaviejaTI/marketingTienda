#!/usr/bin/env python3
"""Lo que Valentina lee en los banners de la competencia, y cómo entra al Excel del día.

Muchos headers son pautas pagas de una marca o un proveedor (Coca-Cola, Samsung) que no están en
ninguna bases y condiciones: el texto está solo en la imagen. Valentina (multimodal) mira cada
banner que todavía no leyó y escribe qué dice. Lo que lee queda guardado por la huella de la imagen
(sha1 de sus bytes) en la plataforma: un banner que sigue varios días en la portada se lee una vez.

    # qué banners leer hoy (los que no leyó, primero el carrusel principal; hasta --tope)
    python lecturas_valentina.py pendientes --dia $S/campanas_2026-12-07.json --lecturas $S/lecturas.json \
        --banners $S/banners_para_leer [--tope 150] > $S/pendientes.json

    # sumar lo que leyó ($S/mis_lecturas.json) al día y rehacer el Excel
    python lecturas_valentina.py aplicar --dia $S/campanas_2026-12-07.json --lecturas $S/lecturas.json \
        --nuevas $S/mis_lecturas.json

mis_lecturas.json, por huella (todo es opcional menos promo):

    {"<huella>": {"promo": "Coca-Cola 2,25 L a $129", "anunciante": "Coca-Cola", "tipo": "marca",
                  "porcentaje": "", "dias": "", "medio_condicion": "", "desde": "2026-12-07",
                  "hasta": "2026-12-14", "nota": ""}}

tipo: «cadena» (campaña de la cadena), «marca» (pauta de una marca o proveedor: decí cuál en
anunciante) o «banco» (banco o medio de pago). secciones (opcional): las de Tienda, separadas por coma
(SECCIONES_TI), solo en un banner sin productos: «Mi competencia» la usa en vez de la que calcula. Lo que salió de bases y condiciones no se pisa
nunca: la lectura solo completa lo que falta y suma «La imagen dice: …» en las notas. Cada fila
leída lleva en «Origen del dato» «+ imagen, leída por Valentina».
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
if str(AQUI) not in sys.path:
    sys.path.insert(0, str(AQUI))

import campanas_del_dia as cd  # noqa: E402

TOPE = 150
HUELLA = re.compile(r"^[0-9a-f]{40}$")
CAMPOS = ("promo", "anunciante", "tipo", "porcentaje", "dias", "medio_condicion", "desde", "hasta", "nota",
          "secciones")
# Las secciones de Tienda (app/services/secciones_ti.py, una prueba mira que sean las mismas) y
# «General» (toda la tienda): en `secciones`, separadas por coma, la sección de un banner sin
# productos cuando Valentina la ve clara. Con productos, la sección sale de los productos.
SECCIONES_TI = ("Almacén", "Bebidas", "Frescos", "Congelados", "Limpieza", "Perfumería", "Bebés",
                "Electro y Tecnología", "Hogar y Tiempo Libre", "Ferretería", "Textiles", "Juguetería",
                "Papelería", "Deportes y Fitness", "General")
LARGO_MAXIMO = 500
TIPOS = {"cadena": cd.TIPO_CADENA, "marca": cd.TIPO_MARCA, "banco": cd.TIPO_BANCO}
MARCA = "imagen, leída por Valentina"
DE_BASES = ("Bases", "Página del banco")


# --------------------------------------------------------------------------- validar

def validar(nuevas) -> dict:
    """Las lecturas, limpias. Un error claro si algo no cierra (huella, tipo, fecha o campo de más)."""
    if not isinstance(nuevas, dict):
        raise ValueError("las lecturas van en un objeto {huella: lectura}")
    out, errores = {}, []
    for h, lec in nuevas.items():
        if not HUELLA.match(str(h)):
            errores.append(f"{str(h)[:20]}: no es una huella (40 letras y números en minúscula)")
            continue
        if not isinstance(lec, dict):
            errores.append(f"{h[:10]}: la lectura tiene que ser un objeto")
            continue
        de_mas = sorted(set(lec) - set(CAMPOS) - {"leida", "vista"})
        if de_mas:
            errores.append(f"{h[:10]}: campos que no van: {', '.join(de_mas)}")
            continue
        limpia = {k: cd.limpio(str(lec.get(k) or ""))[:LARGO_MAXIMO] for k in CAMPOS}
        if not limpia["promo"]:
            errores.append(f"{h[:10]}: falta promo (qué dice el banner)")
            continue
        if limpia["tipo"] and limpia["tipo"] not in TIPOS:
            errores.append(f"{h[:10]}: tipo es cadena, marca o banco (no {limpia['tipo']!r})")
            continue
        for k in ("desde", "hasta"):
            if limpia[k]:
                try:
                    dt.date.fromisoformat(limpia[k])
                except ValueError:
                    errores.append(f"{h[:10]}: {k} va como AAAA-MM-DD (no {limpia[k]!r})")
        if limpia["secciones"]:
            secciones = [x.strip() for x in limpia["secciones"].split(",") if x.strip()]
            raras = [x for x in secciones if x not in SECCIONES_TI]
            if raras:
                errores.append(f"{h[:10]}: secciones van como las de Tienda ({', '.join(SECCIONES_TI)}), "
                               f"separadas por coma (no {', '.join(raras)!r})")
            limpia["secciones"] = ", ".join(dict.fromkeys(secciones))
        for k in ("leida", "vista"):
            if lec.get(k):
                limpia[k] = str(lec[k])[:10]
        out[h] = {k: v for k, v in limpia.items() if v}
    if errores:
        raise ValueError("; ".join(errores))
    return out


def sumar(cache: dict, nuevas: dict, hoy: str) -> dict:
    """El caché de lecturas con las nuevas (una nueva pisa la vieja del mismo banner). Pura."""
    out = dict(cache or {})
    for h, lec in nuevas.items():
        out[h] = {**lec, "leida": lec.get("leida") or hoy, "vista": hoy}
    return out


# --------------------------------------------------------------------------- qué leer hoy

def pendientes(datos: dict, lecturas: dict, carpeta: Path | None, tope: int = TOPE) -> dict:
    """Los banners de hoy que Valentina no leyó, sin repetir: primero los lugares fuertes (carrusel
    principal, después cintas y banners de portada), hasta `tope`. La imagen sale de la carpeta que
    bajó de la plataforma (<huella>.jpg) o, en lo que se completó desde la nube, de su archivo."""
    por_huella: dict[str, dict] = {}
    for f in datos.get("promos") or []:
        h = f.get("imagen_hash") or ""
        if not h or h in (lecturas or {}):
            continue
        x = por_huella.setdefault(h, {"huella": h, "cadena": f.get("cadena"), "posicion": f.get("posicion") or "",
                                      "orden": f.get("orden", 999), "promo_hoy": f.get("promo") or "",
                                      "tipo_hoy": f.get("tipo") or "", "filas": [], "archivo": ""})
        x["filas"].append(f.get("clave"))
        x["orden"] = min(x["orden"], f.get("orden", 999))
        if not x["archivo"]:
            for candidato in ([carpeta / f"{h}.jpg"] if carpeta else []) + [Path(f.get("imagen_local") or "")]:
                if str(candidato) not in ("", ".") and candidato.is_file():
                    x["archivo"] = str(candidato)
                    break
    orden = cd.orden_cadenas({x["cadena"] for x in por_huella.values()})
    lista = sorted(por_huella.values(), key=lambda x: (x["orden"], orden.index(x["cadena"])))
    con_imagen = [x for x in lista if x["archivo"]]
    return {"para_leer": con_imagen[:tope], "quedan_por_el_tope": max(0, len(con_imagen) - tope),
            "sin_imagen": [{k: x[k] for k in ("huella", "cadena", "posicion")} for x in lista if not x["archivo"]],
            "ya_leidos": sum(1 for f in datos.get("promos") or [] if f.get("imagen_hash") in (lecturas or {}))}


# --------------------------------------------------------------------------- aplicar

def tipo_de(lec: dict) -> str:
    t = TIPOS.get(lec.get("tipo") or "", "")
    if t == cd.TIPO_MARCA and lec.get("anunciante"):
        return f"{t}: {lec['anunciante']}"
    return t


def texto_de(lec: dict) -> str:
    promo = cd.limpio(lec.get("promo"))
    pct = cd.limpio(lec.get("porcentaje"))
    if pct and pct not in promo:
        promo = f"{promo} ({pct})"
    marca = cd.limpio(lec.get("anunciante"))
    if marca and marca.lower() not in promo.lower():
        promo = f"{marca}: {promo}"
    return promo


def _sumar_nota(nota: str, texto: str) -> str:
    nota = nota or ""
    return nota if texto in nota else (f"{nota} · {texto}" if nota else texto)


def aplicar_a_fila(f: dict, lec: dict) -> None:
    """Lo que dice la imagen, en la fila. Lo que salió de bases y condiciones (o de la página de un
    banco) no se pisa: solo se completa lo vacío y se suma la lectura en las notas."""
    de_bases = (f.get("origen") or "").startswith(DE_BASES)
    texto = texto_de(lec)
    if de_bases:
        f["nota"] = _sumar_nota(f.get("nota"), f"La imagen dice: {texto}")
    else:
        f["promo"] = ("[Banner] " if (f.get("origen") or "").startswith("Banner") else "") + texto
    for campo in ("dias", "medio_condicion"):
        valor = cd.limpio(lec.get(campo))
        if valor and (not de_bases or not f.get(campo)):
            f[campo] = valor
    desde = dt.date.fromisoformat(lec["desde"]) if lec.get("desde") else None
    hasta = dt.date.fromisoformat(lec["hasta"]) if lec.get("hasta") else None
    if (desde or hasta) and (not de_bases or not (f.get("desde") or f.get("hasta"))):
        f["desde"], f["hasta"] = (desde.isoformat() if desde else None), (hasta.isoformat() if hasta else None)
        f["vigencia"] = cd.texto_vigencia(desde, hasta) + " (según la imagen, leída por Valentina)"
    tipo = tipo_de(lec)
    if tipo and (not de_bases or not f.get("tipo")):
        f["tipo"] = tipo
    if lec.get("nota"):
        f["nota"] = _sumar_nota(f.get("nota"), lec["nota"])
    if MARCA not in (f.get("origen") or ""):
        f["origen"] = f"{f.get('origen') or 'Banner de portada'} + {MARCA}"
    f["leida_por_valentina"] = True


def aplicar(datos: dict, lecturas: dict) -> int:
    """Pone en cada fila del día lo que Valentina leyó en su banner. Devuelve cuántas filas cambió."""
    n = 0
    for f in datos.get("promos") or []:
        lec = (lecturas or {}).get(f.get("imagen_hash") or "")
        if lec and lec.get("promo"):
            aplicar_a_fila(f, lec)
            n += 1
    return n


# --------------------------------------------------------------------------- programa

def _leer_json(ruta: Path, defecto):
    if not ruta or not Path(ruta).is_file():
        return defecto
    return json.loads(Path(ruta).read_text(encoding="utf-8"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pendientes", help="los banners que faltan leer hoy")
    p.add_argument("--dia", required=True)
    p.add_argument("--lecturas", required=True, help="lo ya leído (lo baja plataforma_campanas.py)")
    p.add_argument("--banners", help="la carpeta con las imágenes <huella>.jpg bajadas de la plataforma")
    p.add_argument("--tope", type=int, default=TOPE)
    a_ = sub.add_parser("aplicar", help="sumar lo leído al día y rehacer el Excel")
    a_.add_argument("--dia", required=True)
    a_.add_argument("--lecturas", required=True, help="el caché de lecturas: se le suman las nuevas")
    a_.add_argument("--nuevas", help="lo que leyó hoy (mis_lecturas.json)")
    a = ap.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    datos = _leer_json(Path(a.dia), None)
    if datos is None:
        print(f"No existe {a.dia}", file=sys.stderr)
        return 2
    cache = _leer_json(Path(a.lecturas), {}) or {}
    if a.cmd == "pendientes":
        print(json.dumps(pendientes(datos, cache, Path(a.banners) if a.banners else None, a.tope),
                         ensure_ascii=False, indent=1))
        return 0
    try:
        nuevas = validar(_leer_json(Path(a.nuevas), {}) if a.nuevas else {})
    except ValueError as e:
        print(f"!!! Las lecturas no se pueden usar: {e}", file=sys.stderr)
        return 2
    cache = sumar(cache, nuevas, datos.get("fecha") or dt.date.today().isoformat())
    n = aplicar(datos, cache)
    Path(a.lecturas).write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    Path(a.dia).write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    cd.excel_desde_datos(datos, Path(a.dia).with_suffix(".xlsx"))
    print(f"{len(nuevas)} lecturas nuevas; {n} filas con lo que dice la imagen. Excel rehecho.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
