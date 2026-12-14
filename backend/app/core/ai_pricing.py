"""Precios de referencia por modelo, en USD por millón de tokens — mantenidos
a mano, no se consultan en vivo. Actualizar acá cuando cambien las tarifas
públicas de cada proveedor. Un modelo desconocido no rompe nada: estimate_cost
devuelve 0 y se loguea igual (mejor tener tokens sin costo que perder el
registro de la llamada)."""
import logging
from decimal import Decimal

logger = logging.getLogger(__name__)

# (provider, model) -> {"input": $/millón tokens input, "output": $/millón tokens output}
_PRICING: dict[tuple[str, str], dict[str, Decimal]] = {
    ("anthropic", "claude-sonnet-5"):   {"input": Decimal("2.00"), "output": Decimal("10.00")},
    # Los que se pueden poner en MODELO_IA por env var sin desplegar código: si
    # no están acá, el uso se registra con costo 0 (tarifas públicas al 11/2026).
    ("anthropic", "claude-sonnet-5-5"): {"input": Decimal("2.00"), "output": Decimal("10.00")},
    ("anthropic", "claude-opus-5-5"):   {"input": Decimal("4.00"), "output": Decimal("20.00")},
    # Queda el anterior para que las llamadas ya registradas conserven su costo
    # real: el histórico del informe de consumo se calculó con esta tarifa.
    ("anthropic", "claude-sonnet-4-6"): {"input": Decimal("3.00"), "output": Decimal("15.00")},
    ("openai", "gpt-4o"): {"input": Decimal("2.50"), "output": Decimal("10.00")},
    ("openai", "gpt-4o-search-preview"): {"input": Decimal("2.50"), "output": Decimal("10.00")},
    ("openai", "gpt-5.4"): {"input": Decimal("2.00"), "output": Decimal("10.00")},
    ("groq", "llama-3.3-70b-versatile"): {"input": Decimal("0.59"), "output": Decimal("0.79")},
    # La búsqueda web de la API de Claude (el Escuadrón; antes Clara). No son
    # tokens: cada fila guarda en la entrada cuántas búsquedas fueron, y el
    # precio va por millón: US$10 cada mil búsquedas. (La voz de Azure que
    # tuvo Clara hasta el 14/12/2026 ya no se usa: sus filas guardan su costo.)
    ("anthropic", "web_search"): {"input": Decimal("10000.00"), "output": Decimal("0")},
}


def estimate_cost(provider: str, model: str, input_tokens: int, output_tokens: int) -> Decimal:
    pricing = _PRICING.get((provider, model))
    if not pricing:
        logger.warning("ai_pricing: sin precio de referencia para (%s, %s)", provider, model)
        return Decimal("0")
    cost = (Decimal(input_tokens) * pricing["input"] + Decimal(output_tokens) * pricing["output"]) / Decimal(1_000_000)
    return cost.quantize(Decimal("0.000001"))
