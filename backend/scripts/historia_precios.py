"""«Precio sin cambios desde»: desde cuándo cada producto tiene el mismo precio, donde la cadena no publica el stock.

Pricing (Santiago, 30/12/2026): «si tomo de referencia algo que hace tiempo ya no se vende y su precio quedó
congelado, me guío mal». Ivan (31/12/2026): primero manda «Disponible» (sí o no, lo que la cadena publica del stock:
scrapeo_total.py); donde la cadena no lo publica, «Precio sin cambios desde <fecha>» dice hace cuánto el precio no se
mueve. Qué fecha hay en cada cadena (mirado el 31/12/2026 en lo que ya se baja, sin pedidos de más):

  GDU (Disco, Devoto, Géant)  de la cadena: el lastUpdatedDate de su API de precios, por producto y sucursal
                              (gdu_rest.precio_desde). Sin historia propia.
  LOi                         de nuestros scrapeos: su índice (Algolia) trae product_modify_date, que cambia con
                              cualquier cambio del producto (no del precio), y el período de la oferta por tiempo
                              (datosHotSale), nada del precio de siempre. Lista solo lo habilitado: «Disponible» es
                              un «sí» implícito, que no dice si se vende.
  Sodimac                     de nuestros scrapeos: la API de categoría no trae ninguna fecha.
  Super en Casa               de nuestros scrapeos: el listado de cada local trae fechaHastaOferta (cuándo termina
                              la oferta), no desde cuándo está el precio. Se baja desde la PC de la oficina: tiene
                              historia si esa corrida tiene el permiso del Drive (--historia drive).
  Las demás                   publican el stock: «Disponible» alcanza, no llevan fecha (y el lunes no hace nada de más).

La historia es un archivo por cadena en el Drive del Escuadrón, «Core Tienda/Precios/Historia/<cadena>.json.gz», con
el almacén (app/services/almacen.py, sus archivos fijos: el barrido de huérfanos no los toca); nunca en la base
(Supabase se va). Por cada sucursal (las de precio único, "") y producto, el último precio que vimos, en qué moneda,
desde cuándo, cuándo lo vimos por última vez y si el «desde» es exacto:

    {"version": 1, "cadena": "LOi", "inicio": 20270104, "ultima": 20270111,
     "filas": {"": {"017257": [2790.0, "USD", 20270111, 20270111, 1], ...}}}

En cada corrida de la cadena (scrapeo_total.Salida, a medida que escribe cada fila):
- Producto que no estaba (o la primera vez): «antes del <hoy>». No sabemos desde cuándo tiene ese precio, sabemos
  que hoy ya lo tenía.
- Mismo precio y moneda que la vez anterior: lo que ya decía.
- Otro precio: «<hoy>», exacto. Cambió entre el scrapeo anterior y este (en los lunes, en esa semana).
Recién al terminar bien se guarda (lo que no se vio en OLVIDAR_DIAS se olvida). Si no se pudo leer (el Drive no
contestó), la corrida sigue sin la fecha y no se guarda nada: nunca se pisa la historia con una que empieza de cero.
Una corrida con tope de páginas (para probar) la lee y no la guarda.

En el JSONL, «precio_desde» es «AAAA-MM-DD» (exacto) o «<AAAA-MM-DD» («antes del»); los Excel lo escriben como fecha
o como «antes del DD/MM/AAAA» (texto_excel).
"""
from __future__ import annotations

import gzip
import json
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

log = logging.getLogger("scrapeo.historia")

VERSION = 1
# Las cadenas de scrapeo_total (su clave) que llevan historia propia: las que no publican el stock y no dicen desde
# cuándo tienen cada precio. GDU no: su API lo dice.
CON_HISTORIA = {"LOi": "LOi", "Sodimac": "Sodimac", "SuperEnCasa": "Super en Casa"}
CARPETA = "Precios/Historia"
OLVIDAR_DIAS = 400  # lo que no se vio en más de un año se olvida (si vuelve, es «antes del» de ese día)
_UY = timezone(timedelta(hours=-3))  # Montevideo, sin horario de verano desde 2015
ANTES = "<"


def hoy_uy() -> date:
    return datetime.now(_UY).date()


def _numero(d: date) -> int:
    return d.year * 10000 + d.month * 100 + d.day


def _iso(n: int) -> str:
    return f"{n // 10000:04d}-{n // 100 % 100:02d}-{n % 100:02d}"


def _de_numero(n: int) -> date:
    return date(n // 10000, n // 100 % 100, n % 100)


def clave(cadena: str) -> str:
    """La clave del archivo en el almacén: «Precios/Historia/LOi.json.gz». Pura."""
    return f"{CARPETA}/{cadena}.json.gz"


def es_antes(valor) -> bool:
    return isinstance(valor, str) and valor.startswith(ANTES)


def fecha_de(valor) -> date | None:
    """La fecha de un precio_desde del JSONL («2026-03-28» o «<2027-01-04»), o None. Pura."""
    if not isinstance(valor, str) or not valor:
        return None
    try:
        return date.fromisoformat(valor[1:] if valor.startswith(ANTES) else valor)
    except ValueError:
        return None


def texto_excel(valor) -> date | str | None:
    """Lo que va en la celda «Precio sin cambios desde»: la fecha (exacta) o «antes del 04/01/2027». Pura."""
    d = fecha_de(valor)
    if d is None:
        return None
    return f"antes del {d:%d/%m/%Y}" if es_antes(valor) else d


def el_mas_nuevo(valores) -> str | None:
    """De los precio_desde de un producto en varias sucursales, el que dice hasta cuándo se movió en alguna: el más
    nuevo. Si empatan, el exacto (si en una sucursal cambió el 07/12 y en otra no cambió desde antes del 07/12, el
    último cambio fue el 07/12). Compara los textos (AAAA-MM-DD se ordena como las fechas): el liviano lo llama
    por cada fila de GDU. Pura."""
    mejor, clave_mejor = None, None
    for v in valores:
        if not isinstance(v, str):
            continue
        antes = v.startswith(ANTES)
        dia = v[1:] if antes else v
        if len(dia) != 10:
            continue
        k = (dia, not antes)
        if clave_mejor is None or k > clave_mejor:
            mejor, clave_mejor = v, k
    return mejor


class Historia:
    """La historia de una cadena durante una corrida: ver() por cada fila y a_bytes() al terminar."""

    def __init__(self, cadena: str, hoy: date | None = None, inicio: int | None = None, filas: dict | None = None):
        self.cadena = cadena
        self.hoy = _numero(hoy or hoy_uy())
        self.inicio = inicio or self.hoy
        self.filas: dict[str, dict[str, list]] = filas if filas is not None else {}
        self.vistos = self.cambiaron = self.nuevos = 0
        self.donde = None  # dónde se lee y se guarda (EnDrive o EnCarpeta)

    @classmethod
    def de_bytes(cls, datos: bytes, cadena: str, hoy: date | None = None) -> "Historia":
        """La historia guardada. ValueError si no es una historia de esa cadena."""
        try:
            d = json.loads(gzip.decompress(datos).decode("utf-8"))
        except (OSError, ValueError, UnicodeDecodeError) as exc:
            raise ValueError("la historia no es un JSON comprimido") from exc
        if not isinstance(d, dict) or d.get("version") != VERSION or d.get("cadena") != cadena:
            raise ValueError("la historia no es de esta versión o de esta cadena")
        filas = d.get("filas")
        if not isinstance(filas, dict):
            raise ValueError("la historia no tiene filas")
        return cls(cadena, hoy, int(d.get("inicio") or 0) or None, filas)

    def ver(self, sucursal, sku, precio, moneda) -> str | None:
        """El precio_desde de esta fila, y la historia al día con ella. None si no tiene código o precio."""
        if sku in (None, "") or precio in (None, ""):
            return None
        try:
            p = round(float(precio), 2)
        except (TypeError, ValueError):
            return None
        m = moneda or "UYU"
        de_la_sucursal = self.filas.setdefault(str(sucursal or ""), {})
        sku = str(sku)
        fila = de_la_sucursal.get(sku)
        if fila is None:
            de_la_sucursal[sku] = fila = [p, m, self.hoy, self.hoy, 0]
            self.nuevos += 1
        elif fila[0] != p or fila[1] != m:
            fila[0], fila[1], fila[2], fila[4] = p, m, self.hoy, 1
            self.cambiaron += 1
        fila[3] = self.hoy
        self.vistos += 1
        return _iso(fila[2]) if fila[4] else ANTES + _iso(fila[2])

    def a_bytes(self) -> bytes:
        """Lo que se guarda, sin lo que no se vio en OLVIDAR_DIAS."""
        corte = _numero(_de_numero(self.hoy) - timedelta(days=OLVIDAR_DIAS))
        filas = {}
        for suc, productos in self.filas.items():
            quedan = {sku: f for sku, f in productos.items() if f[3] >= corte}
            if quedan:
                filas[suc] = quedan
        cuerpo = {"version": VERSION, "cadena": self.cadena, "inicio": self.inicio, "ultima": self.hoy, "filas": filas}
        return gzip.compress(json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                             compresslevel=6, mtime=0)

    def resumen(self) -> dict:
        """Lo que va a resumen.json: desde cuándo hay historia y qué pasó en esta corrida."""
        return {"desde": _iso(self.inicio), "vistos": self.vistos, "cambiaron": self.cambiaron, "nuevos": self.nuevos,
                "donde": str(self.donde) if self.donde is not None else None}


# ── Dónde se guarda ───────────────────────────────────────────────────────────

class EnDrive:
    """En el Drive del Escuadrón, con el almacén (archivos fijos)."""

    def __init__(self, alm):
        self.alm = alm

    def leer(self, cadena: str) -> bytes | None:
        return self.alm.leer_fijo(clave(cadena))

    def guardar(self, cadena: str, datos: bytes) -> None:
        self.alm.reemplazar_fijo(clave(cadena), datos, "application/gzip")

    def __str__(self) -> str:
        return "Drive"


class EnCarpeta:
    """En una carpeta (una prueba, o una PC que no quiere tocar el Drive)."""

    def __init__(self, carpeta: Path):
        self.carpeta = Path(carpeta)

    def _ruta(self, cadena: str) -> Path:
        return self.carpeta / f"{cadena}.json.gz"

    def leer(self, cadena: str) -> bytes | None:
        ruta = self._ruta(cadena)
        return ruta.read_bytes() if ruta.is_file() else None

    def guardar(self, cadena: str, datos: bytes) -> None:
        self.carpeta.mkdir(parents=True, exist_ok=True)
        tmp = self._ruta(cadena).with_suffix(".tmp")
        tmp.write_bytes(datos)
        tmp.replace(self._ruta(cadena))

    def __str__(self) -> str:
        return f"carpeta {self.carpeta}"


def _almacen():
    backend = str(Path(__file__).resolve().parent.parent)
    if backend not in sys.path:
        sys.path.insert(0, backend)
    from app.services import almacen  # noqa: PLC0415  (solo biblioteca estándar al importarse)

    return almacen


def donde(modo: str):
    """Dónde va la historia según --historia: «auto» (lo de siempre), el Drive si el proceso tiene el permiso en las
    variables de entorno (el servidor de la plataforma) y si no, ningún lado; «drive», también con el archivo que deja
    autorizar_drive.py (una PC: la de la oficina, que baja Super en Casa); «no», ningún lado; otra cosa, esa carpeta."""
    if not modo or modo == "no":
        return None
    if modo in ("auto", "drive"):
        try:
            almacen = _almacen()
            alm = almacen.almacen() if modo == "auto" else almacen.preparar_para_un_script()
        except Exception as exc:  # noqa: BLE001  (sin el módulo del Drive, sin historia)
            log.warning("historia de precios: no se pudo abrir el Drive (%s)", type(exc).__name__)
            return None
        return EnDrive(alm) if alm is not None else None
    return EnCarpeta(Path(modo))


def abrir(cadena: str, modo: str = "auto", hoy: date | None = None, lugar=None) -> Historia | None:
    """La historia de la cadena (su clave de scrapeo_total) para esta corrida, o None: no lleva historia, no hay dónde
    guardarla, o no se pudo leer (entonces la corrida sigue sin la fecha y no se guarda nada). `lugar`, uno ya armado
    (las pruebas)."""
    if cadena not in CON_HISTORIA:
        return None
    lugar = lugar if lugar is not None else donde(modo)
    if lugar is None:
        log.info("%s: sin historia de precios (--historia %s, sin dónde guardarla): «Precio sin cambios desde» vacío",
                 cadena, modo)
        return None
    try:
        datos = lugar.leer(cadena)
    except Exception as exc:  # noqa: BLE001  (nunca el texto: puede traer una dirección)
        log.warning("%s: no se pudo leer la historia de precios (%s, %s): esta corrida va sin la fecha y no la toca",
                    cadena, lugar, type(exc).__name__)
        return None
    if datos:
        try:
            h = Historia.de_bytes(datos, cadena, hoy)
        except ValueError as exc:
            log.warning("%s: la historia de precios (%s) no se entiende (%s): esta corrida va sin la fecha y no la "
                        "toca", cadena, lugar, exc)
            return None
        log.info("%s: historia de precios (%s) desde el %s, %s productos", cadena, lugar, _iso(h.inicio),
                 f"{sum(len(p) for p in h.filas.values()):,}")
    else:
        h = Historia(cadena, hoy)
        log.info("%s: la historia de precios (%s) empieza hoy, %s", cadena, lugar, _iso(h.hoy))
    h.donde = lugar
    return h


def guardar(h: Historia) -> bool:
    """Guarda la historia donde se leyó. False (con un aviso en el log) si no se pudo."""
    try:
        datos = h.a_bytes()
        h.donde.guardar(h.cadena, datos)
    except Exception as exc:  # noqa: BLE001
        log.warning("%s: no se pudo guardar la historia de precios (%s, %s)", h.cadena, h.donde, type(exc).__name__)
        return False
    log.info("%s: historia de precios guardada (%s, %.0f KB): %s vistos, %s cambiaron, %s nuevos", h.cadena,
             h.donde, len(datos) / 1024, f"{h.vistos:,}", f"{h.cambiaron:,}", f"{h.nuevos:,}")
    return True
