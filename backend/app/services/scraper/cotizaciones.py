"""
cotizaciones.py — la cotización con la que cada sitio pasa a dólares sus precios.

Ivan (07/12/2026): «prefiero que tomes la conversión del e-commerce mismo o que
la calcules directamente con ejemplos de productos». Ta-Ta, El Dorado y
CoverCompany guardan en pesos el precio de lo que muestran en dólares, y la
página lo divide por SU cotización al mostrarlo. Con cualquier otra (la del
BROU, por ejemplo) el precio no es el que ve la gente. Lo que pide cada página
(visto en el navegador, 07/12/2026):

- Ta-Ta: `/api/getUsdRates` → {"value": "41"}. Una heladera de $ 22.099 es
  U$S 539 (Math.round(100 × pesos / cotización) centavos).
- El Dorado: el archivo de su tema `productPriceCustomCurrencyConfig`, con el
  «dollarQuote» en centésimos (4123 = 41,23). Un frigobar de $ 8.039,85 es
  US$ 195,00.
- CoverCompany: `usdExchangeRate` de su tema, en la página (41.0). Muestra
  todo en dólares de entrada (USD 29,00 una funda de $ 1.189).

GDU (Disco, Devoto y Géant) no la publica: la saca gdu_rest.tasas_gdu de
productos de muestra (los pesos de la API contra el precio de la página).

Cada cotización se pide como mucho una vez por hora y queda guardada en un
archivo. Si el sitio no contesta, sirve la última que dio (y queda en el log).
Si nunca se pudo leer, no hay cotización (None) y el precio queda en pesos, tal
cual lo da la API: nunca se inventa una conversión.
"""

import json
import logging
import os
import re
import threading
import time
from pathlib import Path

import requests

log = logging.getLogger(__name__)

_DIR = Path(os.environ.get("SCRAPER_DATA_DIR", "/tmp/scraper"))
_ARCHIVO = "cotizaciones_de_los_sitios.json"
_VIGENCIA = 3600            # segundos: una cotización leída sirve una hora
_REINTENTO_SI_FALLA = 300   # si un sitio no contesta, no se le vuelve a pedir en 5 minutos
# Una cotización fuera de esto es un error de lectura, no un dólar.
MINIMA, MAXIMA = 20.0, 100.0

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                     "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}


def _leer_tata() -> float:
    r = requests.get("https://www.tata.com.uy/api/getUsdRates", headers=_UA, timeout=8)
    r.raise_for_status()
    return float(r.json()["value"])


def _leer_eldorado() -> float:
    r = requests.get("https://www.eldorado.com.uy/files/productPriceCustomCurrencyConfig-master.json",
                     headers=_UA, timeout=8)
    r.raise_for_status()
    return float(r.json()["master"]["dollarQuote"]) / 100


_RE_COVER = re.compile(r"usdExchangeRate\W{1,4}([0-9]+(?:[.,][0-9]+)?)")


def _leer_covercompany() -> float:
    r = requests.get("https://covercompany.com.uy/", headers=_UA, timeout=10)
    r.raise_for_status()
    m = _RE_COVER.search(r.text)
    if not m:
        raise ValueError("la página no trae usdExchangeRate")
    return float(m.group(1).replace(",", "."))


LECTORES = {"Ta-Ta": _leer_tata, "ElDorado": _leer_eldorado, "CoverCompany": _leer_covercompany}

_lock = threading.Lock()
_memoria: dict[str, tuple[float | None, float]] = {}   # sitio → (cotización, cuándo se pidió)


def _archivo() -> Path:
    return _DIR / _ARCHIVO


def leer_guardadas() -> dict:
    try:
        return json.loads(_archivo().read_text(encoding="utf-8"))
    except Exception:
        return {}


def guardar(clave: str, valor) -> None:
    """Deja `valor` en el archivo, bajo `clave` (con la hora). Sin archivo no se
    rompe nada: solo no habrá a qué volver si el sitio deja de contestar."""
    try:
        _DIR.mkdir(parents=True, exist_ok=True)
        guardadas = leer_guardadas()
        guardadas[clave] = {"valor": valor, "leida": time.time()}
        _archivo().write_text(json.dumps(guardadas, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as exc:
        log.warning("cotizaciones: no se pudo guardar la de %s — %s", clave, exc)


def es_valida(valor) -> bool:
    return isinstance(valor, (int, float)) and MINIMA <= valor <= MAXIMA


def tasa(sitio: str) -> float | None:
    """La cotización con la que `sitio` muestra sus precios en dólares, o None."""
    ahora = time.time()
    with _lock:
        en_memoria = _memoria.get(sitio)
        if en_memoria and (ahora - en_memoria[1] < _VIGENCIA if en_memoria[0] is not None
                           else ahora - en_memoria[1] < _REINTENTO_SI_FALLA):
            return en_memoria[0]
        try:
            valor = LECTORES[sitio]()
            if not es_valida(valor):
                raise ValueError(f"cotización fuera de rango: {valor}")
        except Exception as exc:
            anterior = en_memoria[0] if en_memoria and en_memoria[0] is not None else None
            if anterior is None:
                guardada = (leer_guardadas().get(sitio) or {}).get("valor")
                anterior = guardada if es_valida(guardada) else None
            log.warning("cotizaciones: %s no dio su cotización (%s); %s", sitio, exc,
                        f"sigue la última que dio ({anterior})" if anterior else "sus precios en dólares quedan en pesos")
            # La anterior sirve otra hora; sin ninguna, se reintenta en 5 minutos.
            _memoria[sitio] = (anterior, ahora) if anterior else (None, ahora)
            return anterior
        _memoria[sitio] = (valor, ahora)
    guardar(sitio, valor)
    return valor


def a_dolares(pesos: float | None, cotizacion: float) -> float | None:
    """Pesos a dólares como lo hacen las páginas: redondeado al centésimo."""
    return round(pesos / cotizacion, 2) if pesos else pesos


def olvidar() -> None:
    """Para las pruebas: que la próxima vez se pida de nuevo."""
    with _lock:
        _memoria.clear()
