"""El chequeo diario de precios, una tanda por proceso (app/core/aparte.py).

Lo lanza watchlist_service._execute_check, de a una tanda por vez; al
terminar, el proceso le devuelve al sistema toda la memoria que usó.

    python -m app.jobs.chequeo_de_precios   (por la entrada estándar, un JSON)

    {"tanda": [ids], "desde": "<iso>" | null}   una tanda (watchlist_service.chequear_tanda)
        + "base": {"pistas": {...}}             con la base viva: lo que sabe de sus productos
                                                (listas_con_la_base.pistas_a_json); sin «base»,
                                                BASE_VIVA=0: como antes
    {"tienda_inglesa": true}                    el precio de Tienda de los relacionados

Termina con 0 y deja en la última línea de la salida cómo le fue (cuántos
miró, cambiaron y fallaron; o cuántas relaciones puso al día) y su pico de
memoria; con la base viva, también lo que leyó para ella (la API lo guarda:
este proceso no carga la base). Si algo se rompe, termina con 1 y lo anota.
"""
from __future__ import annotations

import asyncio
import logging
import sys
from datetime import datetime

from app.core import aparte

log = logging.getLogger("chequeo_de_precios")


async def _hacer(entrada: dict) -> dict:
    from app.core.database import engine  # noqa: PLC0415
    from app.services import listas_con_la_base as lcb  # noqa: PLC0415
    from app.services import watchlist_service as ws  # noqa: PLC0415

    try:
        if entrada.get("tienda_inglesa"):
            return {"relaciones": await ws.poner_al_dia_tienda()}
        ids = [int(i) for i in entrada.get("tanda") or []]
        desde = datetime.fromisoformat(entrada["desde"]) if entrada.get("desde") else None
        base = entrada.get("base")
        pistas = lcb.pistas_de_json(base.get("pistas")) if isinstance(base, dict) else None
        return await ws.chequear_tanda(ids, desde, pistas)
    finally:
        await engine.dispose()


def main() -> int:
    aparte.preparar_registro("chequeo de precios")
    try:
        entrada = aparte.leer_entrada()
        resultado = asyncio.run(_hacer(entrada))
    except Exception:  # noqa: BLE001
        log.exception("el trabajo no terminó")
        return 1
    aparte.responder({"ok": True, **resultado})
    return 0


if __name__ == "__main__":
    sys.exit(main())
