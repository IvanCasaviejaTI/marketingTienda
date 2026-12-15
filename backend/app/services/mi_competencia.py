"""Mi competencia: la página de los comerciales (Ivan, 15/12/2026).

«Cada comercial tiene su perfil… sus intereses, su algoritmo»: ve las
campañas de la competencia de lo que sigue (secciones de Tienda, cadenas y
marcas), con su banner, qué tan fuerte es y hasta cuándo va; le cuenta al
Escuadrón quién es y qué hace; sube su planificación («60 % en carnes la
semana que viene») y eso se vuelve un foco: todo lo de carnes de todas las
cadenas, primero. El mail de campañas de Valentina sigue igual.

De dónde sale cada cosa:

- Las campañas: el JSON del día de la corrida de las 7:30 (Storage,
  campanas/AAAA-MM-DD.json), con lo que Valentina leyó en los banners.
- La sección de cada campaña: secciones_ti.de_campana, por sus productos (no
  por el banner), guardada por día en campanas/secciones/AAAA-MM-DD.json con
  la versión del clasificador (la de otra versión se vuelve a calcular). Si
  Valentina la corrigió en su lectura del banner (`secciones`), manda la de
  ella.
- La fuerza: la misma cuenta del resumen de Valentina (resumen_del_dia.fuerza:
  lugar 1 o 2 del carrusel, día de banco, descuento grande).
- El banner: el que guarda la corrida (campanas/banners/<huella>.jpg).

`armar` es pura: con el día, las secciones, las lecturas, los banners
guardados y el perfil, lo que ve la persona. Lo demás lee y guarda.
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time
import unicodedata
from datetime import date, timedelta

from app.services import campanas_competencia as cc
from app.services import secciones_ti as st

logger = logging.getLogger(__name__)

PERMISO = "mi_competencia.view"
FEATURE_IA = "mi_competencia"

# Las 22 cadenas de la corrida de campañas: las cinco grandes y las de
# scripts/campanas/cadenas/ (una prueba mira que sean estas).
CADENAS = (
    "Disco", "Devoto", "Géant", "Ta-Ta", "El Dorado",
    "AMV", "Botiga", "Cover Company", "DIMM", "Divino", "El Clon", "Electrohogar", "Estación Hogar", "Fama",
    "Farmacity", "FarmaShop", "LOi", "Mosca", "Pigalle", "San Roque", "Stienda", "Zona Tecno",
)

MAX_EN_LISTA = 30
MAX_LARGO_ITEM = 80
MAX_QUIEN_SOY = 4000
MAX_PLANIFICACION = 8000
MAX_FOCOS = 8
MAX_REACCIONES = 300
MUESTRA_PRODUCTOS = 6
MAX_FUERA = 80
_VIGENCIA_CACHE = 10 * 60

# Qué tan fuerte, con los puntos de resumen_del_dia.fuerza (0 a 7).
FUERTE, MEDIA = 4, 2


# ── El ejemplo ────────────────────────────────────────────────────────────────

def ejemplo(hoy: date) -> dict:
    """Un comercial de ejemplo (Ivan: «déjame el ejemplo… para que yo pueda
    ver cómo sería que lo vería el comercial»). No es una cuenta: es un perfil
    armado, con las campañas de verdad del día."""
    return {
        "nombre": "Comercial de Almacén y Bebidas (ejemplo)",
        "quien_soy": (
            "Soy comercial de Almacén y Bebidas en Tienda Inglesa. Negocio con los proveedores de refrescos, "
            "aguas, cervezas, vinos, galletitas, yerba y copetín. Quiero saber qué promociones hacen las "
            "cinco grandes en mis secciones, sobre todo las de Coca-Cola, Pepsi, Salus, Canarias y Nestlé, "
            "qué tan fuertes son y cuándo terminan."
        ),
        "secciones": ["Almacén", "Bebidas"],
        "cadenas": ["Disco", "Devoto", "Géant", "Ta-Ta", "El Dorado"],
        "marcas": ["Coca-Cola", "Pepsi", "Salus", "Canarias", "Nestlé"],
        "planificacion": "Para las fiestas: espumantes, sidras y copetín con descuento fuerte.",
        "foco": [
            {"seccion": "Bebidas > Bebidas con alcohol", "desde": hoy.isoformat(),
             "hasta": (hoy + timedelta(days=14)).isoformat(), "detalle": "Fiestas: espumantes y sidras"},
            {"seccion": "Almacén > Copetín", "desde": hoy.isoformat(),
             "hasta": (hoy + timedelta(days=14)).isoformat(), "detalle": "Fiestas: copetín"},
        ],
        "reacciones": {},
    }


def perfil_vacio() -> dict:
    return {"quien_soy": "", "secciones": [], "cadenas": [], "marcas": [], "planificacion": "", "foco": [],
            "reacciones": {}}


def perfil_de(fila) -> dict:
    """El perfil guardado (models.PerfilComercial) como dict, o vacío."""
    if fila is None:
        return perfil_vacio()
    return {"quien_soy": fila.quien_soy or "", "secciones": list(fila.secciones or []),
            "cadenas": list(fila.cadenas or []), "marcas": list(fila.marcas or []),
            "planificacion": fila.planificacion or "", "foco": list(fila.foco or []),
            "reacciones": dict(fila.reacciones or {})}


# ── Validar lo que manda la persona ───────────────────────────────────────────

def es_seccion(texto: str, subsecciones: set[str] | None = None) -> bool:
    """«Almacén» o «Almacén > Galletas» (si hay lista de subsecciones, una de ellas). Pura."""
    if texto in st.SECCIONES:
        return True
    partes = texto.split(" > ")
    if len(partes) != 2 or partes[0] not in st.SECCIONES or not partes[1].strip():
        return False
    return subsecciones is None or not subsecciones or texto in subsecciones


def limpiar_lista(valores, valida=None, maximo: int = MAX_EN_LISTA) -> list[str]:
    """Una lista de textos sin repetir, recortados; con `valida`, solo los que pasan. Pura."""
    out: list[str] = []
    for v in valores or []:
        t = " ".join(str(v or "").split())[:MAX_LARGO_ITEM]
        if t and t not in out and (valida is None or valida(t)):
            out.append(t)
    return out[:maximo]


def limpiar_foco(focos, subsecciones: set[str] | None = None) -> list[dict]:
    """Los focos de la planificación, con sección de Tienda y fechas de verdad. Pura."""
    out = []
    for f in focos or []:
        if not isinstance(f, dict):
            continue
        seccion = " ".join(str(f.get("seccion") or "").split())
        try:
            desde = date.fromisoformat(str(f.get("desde") or "")[:10])
            hasta = date.fromisoformat(str(f.get("hasta") or "")[:10])
        except ValueError:
            continue
        if not es_seccion(seccion, subsecciones) or hasta < desde or (hasta - desde).days > 120:
            continue
        foco = {"seccion": seccion, "desde": desde.isoformat(), "hasta": hasta.isoformat(),
                "detalle": " ".join(str(f.get("detalle") or "").split())[:160]}
        # La acción del calendario con la que va (Ivan, 15/12/2026: «las acciones de los comerciales se
        # deberían de poder relacionar directamente con las acciones de los calendarios»).
        accion = str(f.get("accion_id") or "").strip()
        if accion and re.fullmatch(r"[0-9A-Za-z_.:-]{1,64}", accion):
            foco["accion_id"] = accion
        out.append(foco)
    return out[:MAX_FOCOS]


def alinear_con_calendario(focos: list[dict], acciones: dict[str, dict]) -> list[dict]:
    """Los focos que van con una acción del calendario toman sus fechas de ahí: si la acción se
    mueve en el calendario, el foco se mueve con ella (hasta 120 días). `acciones`: id → {"desde",
    "hasta", "nombre"} (fechas AAAA-MM-DD). Una acción que ya no está deja el foco como estaba. Pura."""
    out = []
    for f in focos:
        a = acciones.get(f.get("accion_id") or "")
        if a:
            desde = date.fromisoformat(a["desde"])
            hasta = min(date.fromisoformat(a["hasta"]), desde + timedelta(days=120))
            f = {**f, "desde": desde.isoformat(), "hasta": hasta.isoformat(),
                 "detalle": f.get("detalle") or " ".join(str(a.get("nombre") or "").split())[:160]}
        out.append(f)
    return out


# ── Lo que ve la persona (pura) ───────────────────────────────────────────────

def _norm(texto: str) -> str:
    t = unicodedata.normalize("NFKD", (texto or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return " ".join(re.split(r"[^a-z0-9]+", t)).strip()


def nivel(puntos: int) -> str:
    return "fuerte" if puntos >= FUERTE else "media" if puntos >= MEDIA else "suave"


def _claves_nuevas(dia: dict) -> set[str]:
    out = set()
    for x in dia.get("nuevas_hoy") or []:
        out.add(x.get("clave") if isinstance(x, dict) else str(x))
    return out


def _seccion_de_la_fila(fila: dict, secciones: dict, lecturas: dict) -> dict:
    """La sección de una campaña: la que corrigió Valentina en el banner, si
    la corrigió; si no, la de secciones_ti."""
    lectura = lecturas.get(fila.get("imagen_hash") or "") or {}
    corregida = [s.strip() for s in str(lectura.get("secciones") or "").split(",") if s.strip()]
    corregida = [s for s in corregida if s in st.SECCIONES or s == st.GENERAL]
    if corregida:
        return {"secciones": corregida, "subsecciones": [], "fuente": "Valentina"}
    return secciones.get(fila.get("clave") or "") or {"secciones": [], "subsecciones": [], "fuente": "sin datos"}


def _foco_activo(foco: dict, hoy: date) -> bool:
    try:
        return date.fromisoformat(foco["hasta"]) >= hoy
    except (KeyError, ValueError):
        return False


def _toca(seguida: str, secciones: list[str], subsecciones: list[str]) -> int:
    """Cuánto le toca a una campaña una sección que sigue la persona: 3 si es
    su subsección, 2 si es su sección, 0 si nada. Pura."""
    if " > " in seguida:
        if seguida in subsecciones:
            return 3
        # Sigue «Almacén > Galletas» y la campaña es de Almacén sin saber la subsección.
        return 1 if st.seccion_de(seguida) in secciones and not subsecciones else 0
    return 2 if seguida in secciones else 0


def a_donde_lleva(fila: dict) -> str:
    """A dónde lleva la campaña al tocarla en la página de la cadena (Ivan, 15/12/2026: «que tenga link
    del banner a donde redirige… para poder apretar e ir al listado»). La corrida lo guarda en `link`
    desde el 16/12/2026; en las de antes, el link del banner es el último de `otras_fuentes` y, si no,
    la colección de sus productos. Nunca la portada de la cadena (eso es `fuente`). Solo https."""
    portada = str(fila.get("fuente") or "").rstrip("/")
    candidatos = [fila.get("link")] + list(reversed(fila.get("otras_fuentes") or [])) + list(fila.get("productos_de") or [])
    for url in candidatos:
        if isinstance(url, str) and url.startswith("https://") and url.rstrip("/") != portada:
            return url
    return ""


def armar(dia: dict, secciones: dict, lecturas: dict, guardados: set[str], perfil: dict,
          fuerza, hoy: date) -> dict:
    """Las campañas del día que le importan a la persona, la más importante
    primero, con el porqué de cada una; y lo que quedó fuera de su filtro.
    `fuerza` es resumen_del_dia.fuerza. Pura."""
    seguidas = list(perfil.get("secciones") or [])
    cadenas = set(perfil.get("cadenas") or [])
    marcas = [(m, _norm(m)) for m in perfil.get("marcas") or [] if _norm(m)]
    focos = [f for f in perfil.get("foco") or [] if _foco_activo(f, hoy)]
    reacciones = perfil.get("reacciones") or {}
    nuevas = _claves_nuevas(dia)
    sin_filtro = not seguidas and not marcas and not focos

    mostradas, fuera, ocultas = [], [], 0
    vistas: set[str] = set()
    mas_de: set[tuple[str, str]] = set()
    filas = [f for f in dia.get("promos") or [] if isinstance(f, dict)]
    for fila in filas:
        if reacciones.get(fila.get("clave")) == "mas":
            sec = _seccion_de_la_fila(fila, secciones, lecturas)
            mas_de |= {(fila.get("cadena") or "", s) for s in sec["secciones"]}

    for fila in filas:
        clave = str(fila.get("clave") or "")
        if not clave or clave in vistas:
            continue
        vistas.add(clave)
        sec = _seccion_de_la_fila(fila, secciones, lecturas)
        puntos, por_que_fuerza = fuerza(fila)
        productos = [p for p in fila.get("productos") or [] if isinstance(p, dict)]
        cadena = str(fila.get("cadena") or "")
        texto = _norm(" ".join(str(fila.get(k) or "") for k in ("promo", "tipo", "nota")) + " "
                      + str((lecturas.get(fila.get("imagen_hash") or "") or {}).get("anunciante") or ""))
        marcas_de_productos = {_norm(p.get("marca") or "") for p in productos}
        es_general = sec["secciones"] == [st.GENERAL]

        razones: list[dict] = []
        valor = 0
        for s in seguidas:
            if (k := _toca(s, sec["secciones"], sec.get("subsecciones") or [])):
                razones.append({"tipo": "seccion", "valor": s})
                valor += k
        for nombre, clave_marca in marcas:
            if clave_marca in marcas_de_productos or re.search(rf"\b{re.escape(clave_marca)}\b", texto):
                razones.append({"tipo": "marca", "valor": nombre})
                valor += 2
        for f in focos:
            if _toca(f["seccion"], sec["secciones"], sec.get("subsecciones") or []):
                razones.append({"tipo": "foco", "valor": f.get("detalle") or f["seccion"], "seccion": f["seccion"],
                                "desde": f["desde"], "hasta": f["hasta"]})
                valor += 3
        if es_general and not razones:
            razones.append({"tipo": "general", "valor": ""})
            valor += 1
        reaccion = reacciones.get(clave)
        if reaccion == "mas":
            razones.append({"tipo": "mas", "valor": ""})
            valor += 2
        elif razones and any((cadena, s) in mas_de for s in sec["secciones"]):
            valor += 1   # de la misma cadena y sección que una que marcó «más de esto»

        tarjeta = {
            "clave": clave, "cadena": cadena, "promo": fila.get("promo") or "", "tipo": fila.get("tipo") or "",
            "dias": fila.get("dias") or "", "medio_condicion": fila.get("medio_condicion") or "",
            "desde": fila.get("desde") or "", "hasta": fila.get("hasta") or "", "vigencia": fila.get("vigencia") or "",
            "posicion": fila.get("posicion") or "", "fuente": fila.get("fuente") or "",
            "link": a_donde_lleva(fila),
            "secciones": sec["secciones"], "subsecciones": sec.get("subsecciones") or [],
            "seccion_por": sec.get("fuente") or "sin datos",
            "fuerza": {"nivel": nivel(puntos), "puntos": puntos, "por_que": ", ".join(por_que_fuerza)},
            "banner": fila.get("imagen_hash") if fila.get("imagen_hash") in guardados else None,
            "nueva": clave in nuevas,
            "productos_total": int(fila.get("productos_total") or len(productos)),
            "productos": [{k: p.get(k) for k in ("nombre", "marca", "moneda", "precio", "precio_antes", "link")}
                          for p in productos[:MUESTRA_PRODUCTOS]],
            "por_que": razones, "reaccion": reaccion, "puntaje": valor * 10 + puntos,
        }
        if reaccion == "no":
            ocultas += 1
            continue
        de_su_cadena = not cadenas or cadena in cadenas
        if de_su_cadena and (razones or sin_filtro):
            mostradas.append(tarjeta)
        else:
            fuera.append(tarjeta)

    orden = {c: i for i, c in enumerate(CADENAS)}
    mostradas.sort(key=lambda t: (-t["puntaje"], -t["fuerza"]["puntos"], orden.get(t["cadena"], 99), t["promo"]))
    fuera.sort(key=lambda t: (-t["fuerza"]["puntos"], orden.get(t["cadena"], 99), t["promo"]))
    por_seccion: dict[str, int] = {}
    for t in fuera:
        for s in t["secciones"] or ["Sin sección"]:
            por_seccion[s] = por_seccion.get(s, 0) + 1
    return {
        "campanas": mostradas,
        "fuera_de_tu_filtro": {
            "total": len(fuera),
            "por_seccion": [{"seccion": s, "n": n} for s, n in sorted(por_seccion.items(), key=lambda x: -x[1])],
            "campanas": [{k: t[k] for k in ("clave", "cadena", "promo", "secciones", "fuerza", "hasta", "banner")}
                         for t in fuera[:MAX_FUERA]],
        },
        "ocultas": ocultas,
    }


# ── Leer y guardar en el Storage ──────────────────────────────────────────────

_cache: dict[str, tuple[float, object]] = {}
_candado = asyncio.Lock()


def _de_cache(clave: str):
    x = _cache.get(clave)
    return x[1] if x and time.monotonic() - x[0] < _VIGENCIA_CACHE else None


def _a_cache(clave: str, valor) -> None:
    _cache[clave] = (time.monotonic(), valor)


def olvidar() -> None:
    _cache.clear()


def _leer_json(almacen, clave: str, defecto=None):
    datos = almacen.leer(clave)
    if datos is None:
        return defecto
    try:
        return json.loads(datos.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return defecto


def _leer_todo(fecha: str | None) -> tuple[str | None, dict | None, dict, set[str], dict | None]:
    """(fecha, el día, las lecturas de Valentina, las huellas de los banners
    guardados, las secciones guardadas de ese día). Bloqueante."""
    alm, _, _ = cc.modulos()
    almacen = cc.almacen()
    if fecha is None:
        dias = alm.dias_guardados(almacen)
        fecha = dias[-1] if dias else None
    if fecha is None:
        return None, None, {}, set(), None
    dia = _leer_json(almacen, alm.clave_dia(fecha))
    lecturas = _leer_json(almacen, alm.LECTURAS, {}) or {}
    guardados = {m.group(1) for k, _ in almacen.listar(alm.PREFIJO + "banners/") if (m := alm.BANNER.match(k))}
    secciones = _leer_json(almacen, alm.clave_dia(fecha, "secciones"))
    return fecha, dia, lecturas, guardados, secciones


def _al_dia(sec) -> bool:
    """Si la sección guardada de una campaña es de las reglas de hoy (secciones_ti.VERSION)."""
    return isinstance(sec, dict) and sec.get("version") == st.VERSION


def _clasificar(dia: dict, ya: dict, catalogo) -> dict:
    """Las secciones de las campañas del día que todavía no la tienen o que la tienen de otra versión
    del clasificador (esas, solo con catálogo: sin él queda la guardada). Bloqueante (arma el clasificador)."""
    faltan = [f for f in dia.get("promos") or [] if isinstance(f, dict) and f.get("clave")
              and (f["clave"] not in ya or (catalogo is not None and not _al_dia(ya[f["clave"]])))]
    if not faltan:
        return ya
    clasificador = st.clasificador_del_catalogo(catalogo) if catalogo is not None else None
    por_gtin = getattr(catalogo, "por_gtin", None)
    out = dict(ya)
    for f in faltan:
        out[f["clave"]] = {**st.de_campana(f, clasificador, por_gtin), "version": st.VERSION}
    return out


def _guardar_secciones(fecha: str, secciones: dict) -> None:
    alm, _, _ = cc.modulos()
    cc.almacen().guardar(alm.clave_dia(fecha, "secciones"),
                        json.dumps(secciones, ensure_ascii=False).encode("utf-8"))


async def _catalogo():
    from app.services import productos_ti  # noqa: PLC0415

    try:
        return await productos_ti.catalogo()
    except Exception as exc:  # noqa: BLE001
        logger.warning("mi_competencia: sin el catálogo de Tienda para las secciones — %s", exc)
        return None


async def secciones_del_dia(fecha: str, dia: dict, guardadas: dict | None) -> dict:
    """Las secciones de cada campaña del día (por su clave): las guardadas y,
    las que falten o se guardaron con otra versión del clasificador
    (secciones_ti.VERSION), calculadas y guardadas. Si no hay catálogo, sin las
    de productos (no se guardan: se prueba la próxima vez)."""
    ya = dict(guardadas or {})
    faltan = any(isinstance(f, dict) and f.get("clave") and not _al_dia(ya.get(f["clave"]))
                 for f in dia.get("promos") or [])
    if not faltan:
        return ya
    async with _candado:
        catalogo = await _catalogo()
        secciones = await asyncio.to_thread(_clasificar, dia, ya, catalogo)
        if catalogo is not None:
            try:
                await asyncio.to_thread(_guardar_secciones, fecha, secciones)
            except Exception as exc:  # noqa: BLE001
                logger.warning("mi_competencia: no se pudieron guardar las secciones del %s — %s", fecha, exc)
    return secciones


async def clasificar_dia(fecha: str) -> int:
    """Después de la corrida de las 7:30: la sección de cada campaña del día,
    guardada. Devuelve cuántas tiene. Nunca corta la corrida."""
    try:
        _f, dia, _l, _g, guardadas = await asyncio.to_thread(_leer_todo, fecha)
        if not dia:
            return 0
        secciones = await secciones_del_dia(fecha, dia, guardadas)
        olvidar()
        return len(secciones)
    except Exception as exc:  # noqa: BLE001
        logger.warning("mi_competencia: no se pudieron clasificar las campañas del %s — %s", fecha, exc)
        return 0


async def el_dia(fecha: str | None) -> tuple[str | None, dict | None, dict, set[str], dict]:
    """(fecha, día, lecturas, banners guardados, secciones), con caché de 10 minutos."""
    clave = f"dia:{fecha or 'ultimo'}"
    if (en_cache := _de_cache(clave)) is not None:
        return en_cache
    fecha_real, dia, lecturas, guardados, guardadas = await asyncio.to_thread(_leer_todo, fecha)
    secciones = await secciones_del_dia(fecha_real, dia, guardadas) if dia else {}
    valor = (fecha_real, dia, lecturas, guardados, secciones)
    if dia:
        _cache.clear()   # un solo día en memoria
        _a_cache(clave, valor)
    return valor


def fuerza_de_valentina():
    """resumen_del_dia.fuerza (scripts/campanas): la misma cuenta del mail."""
    cc.modulos()
    import resumen_del_dia  # noqa: PLC0415

    return resumen_del_dia.fuerza


async def ver(perfil: dict, fecha: str | None, hoy: date) -> dict:
    fecha_real, dia, lecturas, guardados, secciones = await el_dia(fecha)
    if not dia:
        return {"fecha": fecha_real, "sin_corrida": True, "campanas": [], "ocultas": 0,
                "fuera_de_tu_filtro": {"total": 0, "por_seccion": [], "campanas": []}}
    vista = armar(dia, secciones, lecturas, guardados, perfil, fuerza_de_valentina(), hoy)
    return {"fecha": fecha_real, "sin_corrida": False, "generado": dia.get("generado"), **vista}


async def banner_del_dia(huella: str) -> bytes | None:
    """La imagen de un banner que está en las campañas del último día (no
    cualquiera del Storage)."""
    _f, dia, _l, guardados, _s = await el_dia(None)
    if not dia or huella not in guardados or not any(
            isinstance(f, dict) and f.get("imagen_hash") == huella for f in dia.get("promos") or []):
        return None
    alm, _, _ = cc.modulos()
    return await asyncio.to_thread(lambda: cc.almacen().leer(alm.clave_banner(huella)))


# ── Con IA: el perfil y la planificación ─────────────────────────────────────

_SISTEMA = (
    "Ayudás a armar el perfil de un comercial de Tienda Inglesa (supermercado de Uruguay) para seguir las "
    "campañas de la competencia. Contestás solo con un objeto JSON, sin texto antes ni después."
)


def _json_de(texto: str) -> dict:
    t = (texto or "").strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j < i:
        raise ValueError("sin JSON")
    return json.loads(t[i:j + 1])


async def _preguntar(prompt: str, db, user_id: int | None) -> dict:
    from app.services.ai_usage_service import log_ai_usage  # noqa: PLC0415
    from app.services.debate_service import _ASK_CLAUDE_META, _ask_claude  # noqa: PLC0415

    texto, entrada, salida = await _ask_claude(_SISTEMA, prompt, max_tokens=1200, effort="low")
    if db is not None:
        await log_ai_usage(db, user_id, FEATURE_IA, _ASK_CLAUDE_META[0], _ASK_CLAUDE_META[1], entrada, salida)
    return _json_de(texto)


def _cadenas_del_texto(texto: str) -> list[str]:
    t = f" {_norm(texto)} "
    return [c for c in CADENAS if f" {_norm(c)} " in t]


async def sugerir(quien_soy: str, subsecciones: list[str], db, user_id: int | None) -> dict:
    """Lo que contó la persona, vuelto secciones, cadenas y marcas para que
    las corrija. Sin IA (o si falla): las palabras claras del texto."""
    validas = set(subsecciones)
    try:
        r = await _preguntar(
            "Secciones de Tienda: " + "; ".join(st.SECCIONES) + "\n"
            "Subsecciones (sección > subsección): " + "; ".join(subsecciones) + "\n"
            "Cadenas de la competencia: " + "; ".join(CADENAS) + "\n\n"
            "Lo que contó de sí:\n<<<\n" + quien_soy[:MAX_QUIEN_SOY] + "\n>>>\n\n"
            'Devolvé {"secciones": [...], "cadenas": [...], "marcas": [...]}: las secciones o subsecciones '
            "que sigue (tal cual están en las listas; una sección entera si habla de toda), las cadenas que "
            "nombra (tal cual están; [] si no nombra ninguna) y las marcas que nombra (hasta 8).",
            db, user_id,
        )
        return {
            "secciones": limpiar_lista(r.get("secciones"), lambda s: es_seccion(s, validas)),
            "cadenas": limpiar_lista(r.get("cadenas"), lambda c: c in CADENAS),
            "marcas": limpiar_lista(r.get("marcas"), maximo=8),
            "con_ia": True,
        }
    except Exception as exc:  # noqa: BLE001
        logger.info("mi_competencia: sugerir sin IA — %s", type(exc).__name__)
        return {"secciones": st.secciones_del_texto(quien_soy), "cadenas": _cadenas_del_texto(quien_soy),
                "marcas": [], "con_ia": False}


async def leer_planificacion(texto: str, subsecciones: list[str], hoy: date, db, user_id: int | None) -> dict:
    """La planificación vuelta focos: qué sección, desde y hasta cuándo. Sin
    IA (o si falla): las secciones que nombra, las próximas dos semanas."""
    validas = set(subsecciones)
    try:
        r = await _preguntar(
            f"Hoy es {hoy.isoformat()} ({['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo'][hoy.weekday()]}).\n"
            "Secciones de Tienda: " + "; ".join(st.SECCIONES) + "\n"
            "Subsecciones (sección > subsección): " + "; ".join(subsecciones) + "\n\n"
            "La planificación del comercial:\n<<<\n" + texto[:MAX_PLANIFICACION] + "\n>>>\n\n"
            'Devolvé {"foco": [{"seccion": "...", "desde": "AAAA-MM-DD", "hasta": "AAAA-MM-DD", '
            '"detalle": "..."}]}: cada acción que planea, con la sección o subsección (tal cual está en las '
            "listas), las fechas (si no las dice, las próximas dos semanas; «la semana que viene» es de lunes "
            "a domingo) y un detalle corto en sus palabras. Hasta 8.",
            db, user_id,
        )
        return {"foco": limpiar_foco(r.get("foco"), validas), "con_ia": True}
    except Exception as exc:  # noqa: BLE001
        logger.info("mi_competencia: planificación sin IA — %s", type(exc).__name__)
        hasta = (hoy + timedelta(days=14)).isoformat()
        return {"foco": [{"seccion": s, "desde": hoy.isoformat(), "hasta": hasta, "detalle": ""}
                         for s in st.secciones_del_texto(texto)][:MAX_FOCOS], "con_ia": False}
