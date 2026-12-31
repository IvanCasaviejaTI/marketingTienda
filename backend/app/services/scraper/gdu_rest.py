"""
gdu_rest.py — Scraper REST de GDU (Disco / Devoto / Géant).

Reemplaza el scraper Playwright de GDU. Sin navegador, sin sesión Blazor.
Usa los microservicios Azure de GDU directamente via JWT público.

Una fila por (producto × sucursal) — sin agrupar sucursales con mismo precio,
porque cada sucursal tiene su propia URL con el parámetro ?sc=<branch_id>.

URL resultante: https://www.disco.com.uy/product/p/<product_id>?sc=<branch_id>
Blazor ignora el segmento slug/categoria cuando el formato es /product/p/{id}.
El mismo product_id es válido en las tres cadenas (catálogo unificado GDU).

APIs:
  oauth.disco.com.uy                              → JWT (~15 días, sin secret)
  gdu-products.azurewebsites.net                  → catálogo paginado (100/pág)
  gdu-productsprices.azurewebsites.net            → precios (100 IDs/call)
  gdu-branchoffices.azurewebsites.net             → sucursales (sin auth)
"""

import json
import logging
import re
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import requests

from . import cotizaciones
from .adapters import ProductRecord

log = logging.getLogger(__name__)

# ── Endpoints ─────────────────────────────────────────────────────────────────

_UA          = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0.0.0"
_TOKEN_URL   = "https://oauth.disco.com.uy/connect/token"
_BASE_PRODS  = "https://gdu-products.azurewebsites.net"
_BASE_PRICES = "https://gdu-productsprices.azurewebsites.net"
_ACCOUNT     = "gdu"
_PAGE_SIZE   = 100   # cap real de la API (ignorada si se pasa más)
_PRICE_BATCH = 100   # cap real de la API de precios

# ── Rangos de ID por cadena ───────────────────────────────────────────────────
# [P3] Clasificar por ID numérico, no por nombre: Express/Fresh Market de Devoto
# (3102–3140) no tienen "Devoto" en el nombre y se clasificarían mal.

_RANGO_DISCO  = range(100, 200)
_RANGO_DEVOTO = range(3000, 4000)
_RANGO_GEANT  = {1501, 5201}

_BRANCH_IDS_EXCLUIR = {"CDPerimetral", "Marketplace", "SUC-01", "string", " 3026 "}

_DOMINIOS = {
    "Disco":  "https://www.disco.com.uy",
    "Devoto": "https://www.devoto.com.uy",
    "Geant":  "https://www.geant.com.uy",
}

_PKG_DIR = Path(__file__).parent

# ── Helpers ───────────────────────────────────────────────────────────────────

def _clasificar_cadena(branch_id: str) -> str:
    if not branch_id.isdigit():
        return "excluir"
    n = int(branch_id)
    if n in _RANGO_DISCO:
        return "Disco"
    if n in _RANGO_DEVOTO:
        return "Devoto"
    if n in _RANGO_GEANT:
        return "Geant"
    return "excluir"


# La API de sucursales no dice a qué cadena pertenece cada tienda: hay que
# deducirlo. El rango del ID manda, porque las Express y Fresh Market de Devoto
# no dicen "Devoto" en el nombre; si el rango no la reconoce, se mira cómo
# empieza el nombre (así entran "Disco Fresh Market La Cabaña" y "Devoto
# Lagomar", cuyos IDs caen fuera de todos los rangos).
_SUCURSALES_URL = "https://gdu-branchoffices.azurewebsites.net/api/accounts/gdu/branch-offices"

# IDs que existen en la API pero no son una tienda: depósito, marketplace, pruebas.
_IDS_QUE_NO_SON_TIENDA = {"CDPerimetral", "Marketplace", "SUC-01", "string", "{{branchId}}", "2606"}


def clasificar_sucursal(branch_id: str, nombre: str) -> str:
    """'Disco' | 'Devoto' | 'Geant' | 'excluir'."""
    bid = (branch_id or "").strip()
    if bid in _IDS_QUE_NO_SON_TIENDA or not bid.isdigit():
        return "excluir"
    cadena = _clasificar_cadena(bid)
    if cadena != "excluir":
        return cadena
    n = (nombre or "").lower()
    if n.startswith("disco"):
        return "Disco"
    if n.startswith("devoto"):
        return "Devoto"
    if n.startswith(("géant", "geant")):
        return "Geant"
    return "excluir"


def descargar_sucursales() -> list[dict]:
    """Las sucursales activas, de la API de GDU, ya clasificadas por cadena.

    No la usa la búsqueda en vivo (leería la red en cada consulta): sirve para
    regenerar sucursales_gdu.json con scripts/actualizar_sucursales_gdu.py."""
    r = requests.get(_SUCURSALES_URL, params={"Page": 1, "ItemsPerPage": 500},
                     headers={"User-Agent": _UA, "Accept": "application/json"}, timeout=25)
    r.raise_for_status()
    salida = []
    for item in (r.json().get("items") or []):
        if not item.get("isActive"):
            continue
        bid = str(item.get("id") or "").strip()
        desc = item.get("description")
        nombre = (desc.get("name") if isinstance(desc, dict) else desc) or bid
        cadena = clasificar_sucursal(bid, nombre)
        if cadena == "excluir":
            continue
        salida.append({
            "id": bid, "nombre": nombre, "cadena": cadena, "activa": True,
            "lat": item.get("latitude") or 0.0, "lon": item.get("longitude") or 0.0,
            "zoneId": item.get("zoneId") or "",
        })
    return salida


def _construir_url(cadena: str, product_id: str, branch_id: str) -> str:
    """URL con parámetro de sucursal. /product/p/{id} funciona sin slug ni categoría."""
    base = _DOMINIOS.get(cadena, "https://www.disco.com.uy")
    return f"{base}/product/p/{product_id}?sc={branch_id}"


# ── JWT con cache en disco ────────────────────────────────────────────────────

def _get_jwt(cache_dir: Path, force_refresh: bool = False) -> str:
    """
    JWT con cache en archivo. Dura ~15 días; se renueva si faltan < 24h.
    Para integración futura: reemplazar cache_file por Redis.
    """
    cache_file = cache_dir / "gdu_jwt_cache.json"
    cache_dir.mkdir(parents=True, exist_ok=True)

    if not force_refresh and cache_file.exists():
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            if time.time() < cached.get("expires_at", 0) - 86400:
                return cached["access_token"]
        except Exception:
            pass

    log.info("GDU REST: obteniendo JWT de oauth.disco.com.uy ...")
    r = requests.post(
        _TOKEN_URL,
        data={
            "grant_type": "client_credentials",
            "client_id":  "gdu-blazor",
            "scope":      "ecom_products_api ecom_products_prices_api",
        },
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": _UA},
        timeout=8,
    )
    r.raise_for_status()
    payload     = r.json()
    token       = payload["access_token"]
    expires_in  = payload.get("expires_in", 1_296_000)  # default 15 días
    cache_file.write_text(
        json.dumps({"access_token": token, "expires_at": time.time() + expires_in}, indent=2),
        encoding="utf-8",
    )
    log.info("GDU REST: JWT obtenido (expira en %.0f días)", expires_in / 86400)
    return token


def _build_session(jwt: str) -> requests.Session:
    s = requests.Session()
    s.headers.update({
        "Authorization": f"Bearer {jwt}",
        "User-Agent":    _UA,
        "Accept":        "application/json",
    })
    return s


def _llamar(session: requests.Session, method: str, url: str, **kwargs) -> requests.Response:
    """HTTP con retry/backoff exponencial."""
    for attempt in range(1, 4):
        try:
            resp = session.request(method, url, timeout=8, **kwargs)
            if resp.status_code == 200:
                return resp
            if resp.status_code == 429:
                wait = int(resp.headers.get("Retry-After", 30))
                log.warning("GDU REST: rate limit — esperando %ds", wait)
                time.sleep(wait)
                continue
            if resp.status_code >= 500:
                log.warning("GDU REST: HTTP %d intento %d/3 — %s", resp.status_code, attempt, url)
            else:
                resp.raise_for_status()
        except requests.exceptions.Timeout:
            log.warning("GDU REST: timeout intento %d/3 — %s", attempt, url)
        except requests.exceptions.ConnectionError as e:
            log.warning("GDU REST: conexión intento %d/3 — %s", attempt, e)

        if attempt < 3:
            time.sleep(2 ** attempt)

    raise RuntimeError(f"GDU REST: fallo definitivo tras 3 intentos — {url}")


# ── Metadatos de sucursales ───────────────────────────────────────────────────

# Hasta el 21/09/2026 había además una clave "GDU" que se descartaba: eran las
# Devoto Express y Fresh Market, 27 tiendas ACTIVAS y CON PRECIO PROPIO que
# quedaban afuera de toda búsqueda (Devoto aparecía con 39 de sus 66). El motivo
# era que devoto.com.uy ignora el ?sc= de esas sucursales y muestra el precio de
# la tienda por defecto -- un problema del LINK, no del precio. Se decidió
# incluirlas: el precio es correcto y es lo que se compara.
_CHAIN_MAP = {
    "Disco":  "Disco",
    "Devoto": "Devoto",
    "Geant":  "Geant",
}


def _load_branch_meta() -> dict[str, dict]:
    """
    Carga {branch_id: {nombre, cadena}} desde el JSON empaquetado, que se
    regenera con scripts/actualizar_sucursales_gdu.py cuando GDU abre o cierra
    tiendas (el archivo se quedó viejo una vez y costó 27 sucursales).
    'Devoto' incluye Devoto clásico, Devoto Express y Fresh Market.
    """
    json_path = _PKG_DIR / "sucursales_gdu.json"
    if not json_path.exists():
        log.warning("GDU REST: sucursales_gdu.json no encontrado en %s", _PKG_DIR)
        return {}

    with open(json_path, encoding="utf-8") as f:
        data = json.load(f)

    result: dict[str, dict] = {}
    for chain_key, branches in data.items():
        cadena = _CHAIN_MAP.get(chain_key, "excluir")
        if cadena == "excluir":
            continue
        for b in branches:
            bid = b["id"]
            if bid in _BRANCH_IDS_EXCLUIR:
                continue
            result[bid] = {"nombre": b.get("nombre", bid), "cadena": cadena}
    return result


# ── Consulta de precios ───────────────────────────────────────────────────────

def _get_prices_batch(session: requests.Session, product_ids: list[str]) -> list[dict]:
    """
    Precios de hasta 100 productos para TODAS las sucursales a la vez.

    [P1] Filtrar por priceListId.isdigit(): solo IDs base de sucursal.
         Descartar _YA (tarjeta fidelización), _NORMAL (lista), discouy* (web).
    [P5] Cap: 100 IDs por llamada — la API trunca silenciosamente si se pasan más.
    """
    params = [("ProductsIds", pid) for pid in product_ids[:_PRICE_BATCH]]
    r = _llamar(
        session, "GET",
        f"{_BASE_PRICES}/api/accounts/{_ACCOUNT}/products-prices/active",
        params=params,
    )
    return r.json()


# ── La cotización de cada lista de precios (productos en dólares) ────────────
# La API de precios da en pesos todos los productos, también los que el sitio
# muestra en dólares (dynamicFields["FRONT_BACKEND|precioDolar"]="true"): esos
# pesos son el precio en dólares por la cotización de ESA lista de precios, y
# la página los divide por la misma. No la publica en ningún lado y no es la
# del BROU: cambia según la lista (el 07/12/2026, 39,95 en Disco y casi todo
# Devoto, actualizadas el 04/12; 41,73 en Géant y Devoto Sayago, el 05/12).
# Con la del BROU (38,36) un monitor que las tres páginas muestran a U$S 729
# salía U$S 759,29 (Ivan, 07/12/2026: errores de 10 a 15 dólares).
#
# Ivan: «calculémoslo con el sitio». tasas_gdu toma productos en dólares de
# muestra, el precio que muestra su página (U$S, sin navegador: viene escrito
# en el HTML) y los pesos de cada lista: en cada lista, la cotización es la
# que da exacto en la mayoría (pesos / dólares de la página). Probado con 80
# productos: 80 de 80 en Disco, 79-80 en Devoto, todos en Géant.
#
# Hay listas con los precios viejos (11 Devoto Express, de enero): sus pesos
# no dan el precio de la página con ninguna cotización (18 de 42 con la que
# más se repite). Son «dudosas»: ahí los productos en dólares no se muestran,
# porque cualquier conversión sería inventada.

_MUESTRA_TERMINOS = ("televisor", "heladera", "lavarropas", "aire acondicionado")
_MUESTRA_MAX = 24            # productos en dólares de muestra
_MUESTRA_MIN_POR_LISTA = 3   # con menos, la lista toma la de su cadena
_ACUERDO_MINIMO = 0.5        # la cotización tiene que dar exacto en la mitad o más
_TASAS_VIGENCIA = 3 * 3600
_RE_DOLARES = re.compile(r'<span class="mon">\s*U\$S\s*</span>\s*<span class="val">([^<]+)</span>')


@dataclass(frozen=True)
class TasasGdu:
    """La cotización de cada lista de precios, sacada del sitio."""
    por_lista: dict[str, float]
    por_cadena: dict[str, float]           # para una lista sin muestra («*»: la de todas)
    dudosas: frozenset[str] = frozenset()  # sus dólares no coinciden con el sitio

    def de(self, lista: str, cadena: str) -> float | None:
        """La cotización de esa lista, o None si sus precios en dólares no son
        los del sitio (no se muestran)."""
        if lista in self.dudosas:
            return None
        return self.por_lista.get(lista) or self.por_cadena.get(cadena) or self.por_cadena.get("*")

    def como_dict(self) -> dict:
        return {"por_lista": self.por_lista, "por_cadena": self.por_cadena, "dudosas": sorted(self.dudosas)}

    @classmethod
    def de_dict(cls, d: dict) -> "TasasGdu":
        return cls(dict(d["por_lista"]), dict(d["por_cadena"]), frozenset(d.get("dudosas") or ()))


def _dolares_de_la_pagina(html_pagina: str) -> set[float]:
    """Los precios en U$S que muestra la página de un producto (el de hoy y,
    si está de oferta, el de antes)."""
    salida = set()
    for crudo in _RE_DOLARES.findall(html_pagina):
        try:
            salida.add(float(crudo.strip().replace(".", "").replace(",", ".")))
        except ValueError:
            pass
    return {v for v in salida if v > 0}


def calcular_tasas(precios: list[dict], dolares: dict[str, set[float]],
                   branch_meta: dict[str, dict]) -> TasasGdu | None:
    """La cotización de cada lista: la que, con los pesos de la API, da
    exacto el precio que muestra la página en más productos de la muestra.

    precios: los registros de la API de precios de los productos de muestra.
    dolares: producto → los U$S que muestra su página."""
    candidatas: dict[str, list[set[float]]] = defaultdict(list)
    for rec in precios:
        lista, pid = rec.get("priceListId", ""), rec.get("productId")
        if lista not in branch_meta or pid not in dolares:
            continue
        pesos = {v for v in (rec["price"].get("currentPrice"), rec["price"].get("normalPrice")) if v}
        candidatas[lista].append({round(p / d, 2) for p in pesos for d in dolares[pid]})
    por_lista, dudosas = {}, set()
    for lista, por_producto in candidatas.items():
        if len(por_producto) < _MUESTRA_MIN_POR_LISTA:
            continue
        cuenta = Counter(t for tasas in por_producto for t in tasas)
        tasa, coinciden = cuenta.most_common(1)[0]
        if coinciden / len(por_producto) >= _ACUERDO_MINIMO and cotizaciones.es_valida(tasa):
            por_lista[lista] = tasa
        else:
            dudosas.add(lista)
    if not por_lista:
        return None
    por_cadena = {}
    for cadena in {m["cadena"] for m in branch_meta.values()}:
        de_la_cadena = Counter(t for l, t in por_lista.items() if branch_meta[l]["cadena"] == cadena)
        if de_la_cadena:
            por_cadena[cadena] = de_la_cadena.most_common(1)[0][0]
    por_cadena["*"] = Counter(por_lista.values()).most_common(1)[0][0]
    return TasasGdu(por_lista, por_cadena, frozenset(dudosas))


def _leer_tasas_del_sitio(cache_dir: Path) -> TasasGdu | None:
    session = _build_session(_get_jwt(cache_dir))
    ids: list[str] = []
    for termino in _MUESTRA_TERMINOS:
        r = _llamar(session, "GET", f"{_BASE_PRODS}/api/accounts/{_ACCOUNT}/products",
                    params={"Page": 1, "ItemsPerPage": 50, "IsActive": True, "Name": termino})
        for item in r.json().get("items") or []:
            if any(df.get("fieldName") == "FRONT_BACKEND|precioDolar" and str(df.get("fieldValue")).lower() == "true"
                   for df in item.get("dynamicFields") or []):
                ids.append(item["id"])
        if len(set(ids)) >= _MUESTRA_MAX:
            break
    ids = list(dict.fromkeys(ids))[:_MUESTRA_MAX]
    if not ids:
        return None

    errores: list[str] = []

    def pagina(pid: str) -> tuple[str, set[float]]:
        try:
            r = requests.get(f"{_DOMINIOS['Disco']}/product/p/{pid}", headers={"User-Agent": _UA}, timeout=15)
            r.raise_for_status()
            return pid, _dolares_de_la_pagina(r.text)
        except Exception as exc:
            errores.append(str(exc))
            return pid, set()

    with ThreadPoolExecutor(max_workers=8) as ex:
        dolares = {pid: d for pid, d in ex.map(pagina, ids) if d}
    if not dolares:
        # Con el error (y el dominio): el veredicto de los lunes distingue la red del entorno.
        raise RuntimeError("ninguna página de muestra dio su precio en dólares"
                           + (f" (último error: {errores[-1]})" if errores else ""))
    return calcular_tasas(_get_prices_batch(session, list(dolares)), dolares, _load_branch_meta())


_tasas_lock = threading.Lock()
_tasas_memoria: dict[str, tuple[TasasGdu | None, float, str]] = {}


def tasas_gdu_y_fuente(cache_dir: Path) -> tuple[TasasGdu | None, str]:
    """Las cotizaciones de las listas, y de dónde salieron: «sitio» (recién
    calculadas), «cache» (las de hace menos de 3 horas), «cache vencida» (el
    sitio no contestó: las últimas que se calcularon) o «sin cotización» (ni
    eso: los productos en dólares quedan en pesos, como los da la API)."""
    clave = str(cache_dir)
    ahora = time.time()
    with _tasas_lock:
        guardada = _tasas_memoria.get(clave)
        # Las calculadas sirven 3 horas; si el sitio no contestó, se reintenta a los 5 minutos.
        if guardada and ahora - guardada[1] < (_TASAS_VIGENCIA if guardada[2] in ("sitio", "cache")
                                               else cotizaciones._REINTENTO_SI_FALLA):
            return guardada[0], "cache" if guardada[2] in ("sitio", "cache") else guardada[2]
        archivo = cache_dir / "gdu_tasas_cache.json"
        try:
            en_archivo = json.loads(archivo.read_text(encoding="utf-8"))
            if ahora < en_archivo.get("expires_at", 0):
                tasas = TasasGdu.de_dict(en_archivo["tasas"])
                _tasas_memoria[clave] = (tasas, en_archivo["expires_at"] - _TASAS_VIGENCIA, "cache")
                return tasas, "cache"
        except Exception:
            en_archivo = None
        try:
            tasas = _leer_tasas_del_sitio(cache_dir)
            if tasas is None:
                raise RuntimeError("ningún producto de muestra dio su precio en dólares")
        except Exception as exc:
            vieja = TasasGdu.de_dict(en_archivo["tasas"]) if en_archivo else (guardada[0] if guardada else None)
            log.warning("GDU: no se pudo calcular la cotización del sitio (%s); %s", exc,
                        "sigue la última que se calculó" if vieja else "los productos en dólares quedan en pesos")
            _tasas_memoria[clave] = (vieja, ahora, "cache vencida" if vieja else "sin cotización")
            return vieja, "cache vencida" if vieja else "sin cotización"
        _tasas_memoria[clave] = (tasas, ahora, "sitio")
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
        archivo.write_text(json.dumps({"tasas": tasas.como_dict(), "expires_at": ahora + _TASAS_VIGENCIA},
                                      indent=1), encoding="utf-8")
    except Exception as exc:
        log.warning("GDU: no se pudo guardar la cotización — %s", exc)
    log.info("GDU: cotización del sitio por cadena %s (%d listas, %d dudosas)",
             tasas.por_cadena, len(tasas.por_lista), len(tasas.dudosas))
    return tasas, "sitio"


def tasas_gdu(cache_dir: Path) -> TasasGdu | None:
    return tasas_gdu_y_fuente(cache_dir)[0]


# ── Desde cuándo tiene ese precio ─────────────────────────────────────────────
# Cada precio de la API trae, por producto y lista (sucursal), cuándo se dio de alta (dateCreated) y cuándo
# se tocó por última vez (lastUpdatedDate). GDU no dice el stock de cada sucursal, y el 31/12/2026 se vio
# que la mitad de lo que tiene precio en cada sucursal no aparece en su web, y que el 55 % de eso tiene el
# precio de la carga masiva de fines de marzo de 2026 (lastUpdatedDate del 27 y 28/03). Ivan: «Precio sin
# cambios desde <fecha>» en cada fila, donde no se sabe el stock. Va la fecha de Montevideo (la API da UTC).

_UY = timedelta(hours=-3)  # Uruguay no tiene horario de verano desde 2015
_INSTANTE = re.compile(r"^(\d{4}-\d{2}-\d{2})T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})?$")
_FECHAS_UY: dict[str, str] = {}  # (fecha, hora y huso) → fecha de Montevideo: son ~5 millones de precios


def fecha_uy(valor) -> str | None:
    """«AAAA-MM-DD» de Montevideo de un instante de la API («2026-03-28T01:49:48.0042113+00:00» →
    «2026-03-27»), o None si no es una fecha (o es una de relleno, de antes de 2000). Pura."""
    if not isinstance(valor, str):
        return None
    if valor.endswith("+00:00") and len(valor) >= 22:  # lo de siempre, sin la expresión regular (~5 millones)
        hecho = _FECHAS_UY.get(valor[:13] + "+00:00")
        if hecho is not None:
            return hecho
    m = _INSTANTE.match(valor.strip())
    if not m:
        return None
    dia, hora, minuto, huso = m.groups()
    huso = "+00:00" if huso in (None, "Z") else huso
    # Con un huso de horas enteras (el de la API: UTC), la fecha de Montevideo depende solo del día y la hora.
    clave = f"{dia}T{hora}{huso}" if huso.endswith(":00") else None
    if clave is not None and (hecho := _FECHAS_UY.get(clave)) is not None:
        return hecho
    try:
        t = datetime.fromisoformat(f"{dia}T{hora}:{minuto}")
    except ValueError:
        return None
    if t.year < 2000:  # de relleno («0001-01-01»): ni se hace la cuenta (se pasaría del rango de las fechas)
        return None
    signo = 1 if huso[0] == "+" else -1
    t = t - signo * timedelta(hours=int(huso[1:3]), minutes=int(huso[4:6])) + _UY
    fecha = t.date().isoformat()
    if clave is not None and fecha is not None and len(_FECHAS_UY) < 200_000:
        _FECHAS_UY[clave] = fecha
    return fecha


def precio_desde(rec: dict) -> str | None:
    """Desde cuándo tiene ese precio una lista (sucursal): la última vez que GDU lo tocó o, si nunca, cuando
    lo dio de alta. Ojo: GDU puede tocar un precio sin cambiarlo (una carga que lo vuelve a mandar igual):
    entonces la fecha es más nueva que el último cambio de verdad, nunca más vieja."""
    return fecha_uy(rec.get("lastUpdatedDate")) or fecha_uy(rec.get("dateCreated"))


def _parse_prices(
    price_records:     list[dict],
    names:             dict[str, str],
    barcodes:          dict[str, str | None],
    categorias:        dict[str, str | None],
    branch_meta:       dict[str, dict],
    out:               list[ProductRecord],
    precio_dolar_ids:  set[str] | None = None,
    tasas:             TasasGdu | None = None,
) -> None:
    """
    Convierte raw price records en ProductRecord (1 por producto × sucursal).
    Modifica `out` in-place.

    precio_dolar_ids: product IDs cuyo dynamicFields trae
    "FRONT_BACKEND|precioDolar"="true" (ver buscar_gdu) — la API de precios
    siempre devuelve currentPrice/normalPrice en pesos para TODOS los
    productos, incluidos estos, así que hay que pasarlos a dólares acá con la
    cotización de su lista (tasas_gdu) para que sean los que muestra el sitio.
    En una lista dudosa (precios viejos) no se muestran. Sin `tasas` (el sitio
    no contestó nunca) quedan en pesos, como los da la API.
    """
    for rec in price_records:
        pl_id = rec.get("priceListId", "")

        # [P1] Solo IDs puramente numéricos = precio base de sucursal
        if not pl_id.isdigit():
            continue
        # [P2] Excluir IDs no comerciales
        if pl_id in _BRANCH_IDS_EXCLUIR:
            continue

        meta = branch_meta.get(pl_id)
        if not meta:
            continue

        cadena        = meta["cadena"]
        pid           = rec["productId"]
        name          = names.get(pid, pid)
        current       = rec["price"]["currentPrice"]
        normal        = rec["price"]["normalPrice"]

        # normalPrice = precio de mostrador (lo que paga cualquiera)
        # currentPrice = precio con tarjeta Hiper+ / promoción activa
        # Si normalPrice=0 y currentPrice=0 → sin precio, saltear
        # Si currentPrice < normalPrice → mostrar currentPrice con normalPrice tachado
        # Si currentPrice = 0 (sin promo) → mostrar normalPrice sin descuento
        precio_base = normal or current
        if not precio_base:
            continue

        precio_final = current if (current and current < precio_base) else precio_base
        precio_lista_val = precio_base if (current and current < precio_base) else None

        moneda = "UYU"
        if precio_dolar_ids and pid in precio_dolar_ids and tasas is not None:
            tasa = tasas.de(pl_id, cadena)
            if tasa is None:
                continue  # lista con precios viejos: el sitio no muestra esto
            moneda = "USD"
            precio_final = cotizaciones.a_dolares(precio_final, tasa)
            precio_lista_val = cotizaciones.a_dolares(precio_lista_val, tasa)

        out.append(ProductRecord(
            tienda          = cadena,
            url             = _construir_url(cadena, pid, pl_id),
            nombre          = name,
            precio          = precio_final,
            precio_lista    = precio_lista_val,
            moneda          = moneda,
            sku             = pid,
            barcode         = barcodes.get(pid),
            categoria       = categorias.get(pid),
            sucursal_id     = pl_id,
            sucursal_nombre = meta["nombre"],
            precio_desde    = precio_desde(rec),
        ))
