"""
precios.py — búsqueda EN VIVO de precios de supermercados uruguayos.

  GET  /precios/buscar-vivo        — búsqueda sincrónica (no SSE)
  GET  /precios/buscar-vivo-stream — búsqueda SSE cadena por cadena
  POST /precios/ia/consultar       — Valentina responde preguntas o filtra resultados por lenguaje natural
  POST /precios/ia/reporte         — Valentina escribe un reporte del gráfico
  GET  /precios/cotizacion-dolar   — cotización BROU del día, para convertir el gráfico entre UYU/USD
  POST /precios/mismo-producto     — «Solo este producto»: el elegido en todas las cadenas elegidas
  POST /precios/equivalente-ti     — «Comparar con Tienda Inglesa»: el mismo producto en nuestro catálogo
  GET  /precios/ia/conversaciones  — el historial del chat con Valentina de quien entra
  GET  /precios/ia/conversaciones/{id} — una conversación, para volver a ella
  POST /precios/valentina/hablar   — Valentina en Listas de monitoreo y en Productos Tienda Inglesa

Valentina como soporte (Ivan, 03/12/2026): cada cadena dice cómo le fue
(trajo productos, no lo tiene, o no respondió y por qué); las que no
respondieron se anotan para el Escuadrón (Bruno las arregla) y, cuando
vuelven a andar, la campanita lleva a la persona de vuelta a su
conversación, donde Valentina completa lo que faltaba
(app/services/soporte_cadenas.py).
"""

import logging
from contextvars import ContextVar
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.deps import get_current_user, require_permission, client_ip as _client_ip
from app.core.externos import puede_tener
from app.core.rate_limit import limiter
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services.ai_usage_service import resumir_usage

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/precios", tags=["precios"])


@router.get("/buscar-vivo")
@limiter.limit("20/minute")
async def buscar_vivo(
    request: Request,
    q: str = Query(..., min_length=2, description="Término de búsqueda"),
    current_user: User = Depends(require_permission("precios.search")),
    db: AsyncSession = Depends(get_db),
):
    """Búsqueda EN VIVO de un producto — no usa la base de datos, golpea las
    APIs de Ta-Ta, El Dorado, GDU, FarmaShop y Botiga en paralelo.

    Con la base viva (02/01/2027, buscar_con_la_base.empezar y terminar_sin_ia):
    además, lo que la base tiene para lo que se busca y no vino en vivo, con su
    precio puesto al día yendo directo a cada producto mientras se busca; cada
    producto con lo de la base (origen, precio_visto, precio_desde, id_base) y
    `sirve` (su veredicto guardado: True, False o None). Sigue sin filtro: nada
    se saca, pero lo que sirve va primero y lo que no, al final. Lo nuevo se
    suma a la base. `base`: lo que hizo (None con BASE_VIVA=0: la de antes)."""
    db.add(AuditLog(
        user_id=current_user.id, action="precios.search",
        details={"query": q}, ip_address=_client_ip(request),
    ))
    import asyncio
    from app.services import base_viva, buscar_con_la_base

    loop = asyncio.get_running_loop()
    try:
        from app.services.scraper.live_search import buscar_todas_cached_con_fallas
        # La búsqueda en vivo sale primero; lo de la base (que espera poco) se pide mientras tanto.
        vivo = loop.run_in_executor(None, buscar_todas_cached_con_fallas, q)
        busqueda = await buscar_con_la_base.empezar(q) if base_viva.encendida() else None
        resultados, fallas = await asyncio.wait_for(vivo, timeout=90.0)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="La búsqueda tardó demasiado. Probá con menos palabras.")
    except Exception as exc:
        logger.error("buscar_vivo: error para '%s': %s", q, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Error interno en búsqueda en vivo")

    items = [_record_a_dict(r) for records in resultados.values() for r in records]
    resumen_base = None
    if busqueda is not None:
        items, resumen_base = await buscar_con_la_base.terminar_sin_ia(busqueda, items)

    await _anotar_fallas(db, fallas, list(resultados), user_id=current_user.id, termino=q)
    return {"query": q, "total": len(items), "items": items, "no_respondieron": _no_respondieron(fallas),
            "base": resumen_base}


def _no_respondieron(fallas: dict) -> list[dict]:
    """Las cadenas que no contestaron, como las ve el frontend: el porqué en
    palabras simples y si es algo de afuera (no lo arregla el equipo técnico).
    `frase`, lo que dice la pantalla: «Electrohogar no deja entrar al servidor de
    la plataforma» (live_search.frase_de_falla)."""
    from app.services.soporte_cadenas import nombre_de

    return [{**f.como_dict(), "cadena": c, "nombre": nombre_de(c), "frase": f.frase(nombre_de(c))}
            for c, f in fallas.items()]


async def _anotar_fallas(db, fallas: dict, contestaron: list[str], *, user_id: int, termino: str) -> None:
    """Las que no contestaron quedan anotadas para el Escuadrón (y para
    avisarle a la persona cuando anden); las que contestaron cierran las suyas.
    Nunca rompe la búsqueda: si algo de esto falla, se sigue."""
    from app.services import soporte_cadenas

    if not fallas and not contestaron:
        return
    try:
        await soporte_cadenas.registrar_las_que_andan(db, contestaron)
        await soporte_cadenas.registrar_fallas(db, fallas, user_id=user_id, termino=termino)
        await db.commit()
    except Exception as exc:
        await db.rollback()
        logger.error("precios: no se pudieron anotar las cadenas que no contestaron — %s", exc, exc_info=True)


def _record_a_dict(r) -> dict:
    """Un ProductRecord de la búsqueda en vivo, como lo recibe el frontend (el mismo que usan los chats:
    buscar_con_la_base.item_del_record)."""
    from app.services.buscar_con_la_base import item_del_record

    return item_del_record(r)


def _resolver_barcode(barcode: str) -> str | None:
    """Consulta Open Food Facts para obtener el nombre de un producto por EAN."""
    import requests as _req
    try:
        r = _req.get(
            f"https://world.openfoodfacts.org/api/v0/product/{barcode}.json",
            headers={"User-Agent": "ComparadorDePrecios/1.0"},  # sin el nombre de la plataforma
            timeout=5,
        )
        if r.status_code == 200:
            data = r.json()
            if data.get("status") == 1:
                product = data.get("product", {})
                return (
                    product.get("product_name_es")
                    or product.get("product_name")
                    or product.get("generic_name_es")
                    or product.get("generic_name")
                )
    except Exception:
        pass
    return None


@router.get("/buscar-vivo-stream")
@limiter.limit("20/minute")
async def buscar_vivo_stream(
    request: Request,
    q: str = Query(..., min_length=2, description="Término de búsqueda"),
    cadenas: Optional[str] = Query(
        None,
        description="Cadenas a consultar, separadas por coma. Si se omite, se usan las cadenas por defecto (LOi queda afuera salvo que se la seleccione a propósito).",
    ),
    conversacion: Optional[int] = Query(
        None,
        description="La conversación con Valentina desde la que se repite la búsqueda (al volver por el aviso de la campanita): lo que estaba pendiente se completa ahí.",
    ),
    current_user: User = Depends(require_permission("precios.search")),
    db: AsyncSession = Depends(get_db),
):
    """Búsqueda EN VIVO con SSE — devuelve resultados cadena por cadena en cuanto
    cada una termina. Evita que la conexión se corte por esperar (un proxy en el medio
    puede cortarla si no le llega nada) porque los headers HTTP (incluyendo CORS) se
    envían con el primer byte, antes de que cualquier cadena termine.

    Al margen de esa transmisión progresiva por cadena, el resultado FINAL que se
    marca como relevante para el frontend pasa por dos pasadas de Valentina una vez
    que terminaron TODAS las cadenas con el término original:
      1) generar_sinonimos_busqueda + un reintento SOLO en las cadenas que no
         encontraron nada -- score_match no puede arreglar que "perfume" no
         encuentre perfumes reales si sus nombres dicen "EDT"/"EDP"/"PARFUM" (ver
         docstring de esa función); es un problema de vocabulario de búsqueda, no
         de relevancia de resultados ya traídos.
      2) filtrar_relevancia_automatica sobre el conjunto ya ensanchado -- acá sí es
         relevancia real: que "Refrigerador JAMES" no pase para una búsqueda de
         lavarropas, aunque la marca coincida.
    Ambas fail-open: si Claude falla en cualquiera de las dos, se sigue con lo que
    ya se tenía en vez de romper la búsqueda entera.

    Cada cadena dice cómo le fue: con productos, sin productos (no lo tiene) o
    con `falla` (no respondió, y por qué). El evento final trae las que no
    respondieron, la conversación con Valentina donde quedó anotado y lo que
    ella dice (ver soporte_cadenas.al_terminar_la_busqueda)."""
    # Se loguea la intención de búsqueda ACA, antes de cualquier ramificación
    # (barcode/stream normal/corte de conexión) -- viaja en el commit
    # implícito de get_db() o en el explícito que ya tiene esta función más
    # abajo, lo que ocurra primero, así que no hace falta un commit propio.
    db.add(AuditLog(
        user_id=current_user.id, action="precios.search",
        details={"query": q, "cadenas": cadenas}, ip_address=_client_ip(request),
    ))
    import asyncio, json, threading
    from app.services.scraper.live_search import buscar_todas_streaming_cached, _DATA_DIR, _CADENAS_DEFAULT, _CADENAS_TODAS
    from app.services.precios_ia import filtrar_relevancia_automatica, generar_sinonimos_busqueda
    from app.services import base_viva, buscar_con_la_base

    # Filtramos contra la lista real de cadenas soportadas — así un valor
    # desconocido o vacío nunca rompe la búsqueda, simplemente se ignora.
    cadenas_seleccionadas: Optional[list[str]] = None
    if cadenas:
        pedidas = {c.strip() for c in cadenas.split(",") if c.strip()}
        validas = [c for c in _CADENAS_TODAS if c in pedidas]
        if validas:
            cadenas_seleccionadas = validas

    # Si el término es puramente numérico, resolver barcode → nombre via Open Food Facts
    search_term = q.strip()
    if search_term.isdigit():
        nombre = await asyncio.get_event_loop().run_in_executor(
            None, _resolver_barcode, search_term
        )
        if nombre:
            search_term = nombre
        else:
            async def _not_found():
                payload = json.dumps({
                    "done": True,
                    "error": f"Código {search_term} no encontrado. Probá buscar por nombre del producto.",
                })
                yield f"data: {payload}\n\n"
            return StreamingResponse(_not_found(), media_type="text/event-stream")

    # "GDU" es una fuente paraguas (Disco/Devoto/Géant) -- cada producto vuelve
    # etiquetado con su tienda real, "GDU" como string nunca aparece en un item
    # (mismo caso especial que ya maneja el frontend en cadenasSinResultado).
    _GDU_MIEMBROS = {"Disco", "Devoto", "Geant"}

    def _cadena_sin_resultados(cadena: str, items_totales: list[dict]) -> bool:
        if cadena == "GDU":
            return not any(it["tienda"] in _GDU_MIEMBROS for it in items_totales)
        return not any(it["tienda"] == cadena for it in items_totales)

    loop = asyncio.get_event_loop()
    queue: asyncio.Queue = asyncio.Queue()

    from app.services.soporte_cadenas import nombre_de

    def _run_search():
        try:
            for cadena, records, falla in buscar_todas_streaming_cached(search_term, _DATA_DIR, cadenas_seleccionadas):
                try:
                    items = [_record_a_dict(r) for r in records if r.nombre and r.precio]
                    payload: dict = {"cadena": cadena, "items": items}
                    if falla is not None:
                        # «Electrohogar no deja entrar al servidor de la plataforma» o
                        # «FarmaShop no respondió: no contestó a tiempo» en vez de «0».
                        payload["falla"] = falla.como_dict()
                        payload["error"] = falla.frase(nombre_de(cadena))
                        payload["_falla"] = falla  # para generate(); no viaja
                    # Se manda el dict crudo (no pre-serializado) -- generate() necesita
                    # los items en Python para acumularlos y correr el filtro final de
                    # Valentina antes de mandar el evento "done".
                    loop.call_soon_threadsafe(queue.put_nowait, payload)
                    if falla is None:
                        logger.info("buscar_vivo_stream: %s OK — %d items para '%s'", cadena, len(items), q)
                    else:
                        # Hasta el 29/12/2026 decía «OK — 0 items» también acá: Electrohogar
                        # bloqueaba al servidor y el registro parecía que no tenía nada.
                        logger.warning("buscar_vivo_stream: %s no respondió (%s: %s) para '%s'",
                                       cadena, falla.tipo, falla.detalle or falla.motivo, q)
                except Exception as chain_exc:
                    logger.error("buscar_vivo_stream: error serializando %s — %s", cadena, chain_exc, exc_info=True)
                    from app.services.scraper.live_search import falla_de

                    falla_interna = falla_de(chain_exc)
                    fallback = {"cadena": cadena, "items": [], "falla": falla_interna.como_dict(),
                                "error": falla_interna.frase(nombre_de(cadena)),
                                "_falla": falla_interna}
                    loop.call_soon_threadsafe(queue.put_nowait, fallback)
        except Exception as exc:
            logger.error("buscar_vivo_stream: error iterando cadenas para '%s' — %s", q, exc, exc_info=True)
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)  # sentinel

    threading.Thread(target=_run_search, daemon=True).start()

    async def generate():
        # Heartbeat every 5s — prevents Render/proxy from closing the connection
        # during the 20-30s gap while El Dorado / Ta-Ta are resolving timeouts.
        deadline = loop.time() + 120.0
        items_totales: list[dict] = []
        # Cómo le fue a cada cadena (para Valentina y el Escuadrón).
        fallas: dict = {}
        contestaron: list[str] = []
        items_por_cadena: dict[str, int] = {}
        # La base viva (Ivan, 31/12/2026): lo que ya se sabe que sirve sale enseguida, antes que cualquier
        # cadena, y su precio se pone al día yendo directo a cada producto mientras se busca en vivo
        # (app/services/buscar_con_la_base.py). Si la base no contesta, la búsqueda sigue como siempre. Con
        # BASE_VIVA=0 (el interruptor, base_viva.encendida) ni se la pregunta: la búsqueda de antes de la base.
        con_la_base = base_viva.encendida()
        lo_de_la_base = (await buscar_con_la_base.al_empezar(search_term, cadenas_seleccionadas or _CADENAS_DEFAULT)
                         if con_la_base else buscar_con_la_base.LoDeLaBase())
        hasta_al_dia = loop.time() + buscar_con_la_base.PRESUPUESTO_S
        tarea_al_dia = None
        if lo_de_la_base.conocidos:
            yield "data: " + json.dumps(buscar_con_la_base.evento_de_la_base(lo_de_la_base, search_term)) + "\n\n"
        if lo_de_la_base.todos:
            tarea_al_dia = asyncio.create_task(buscar_con_la_base.poner_al_dia(lo_de_la_base.todos))
            tarea_al_dia.add_done_callback(lambda _t: queue.put_nowait({"_al_dia": True}))
        while True:
            remaining = deadline - loop.time()
            if remaining <= 0:
                logger.error("buscar_vivo_stream: timeout total para '%s'", q)
                yield 'data: {"done":true,"error":"timeout"}\n\n'
                break
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=min(5.0, remaining))
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"  # SSE comment — browsers ignore, proxies see data
                continue
            if msg is None:
                # Todas las cadenas terminaron con el término original -- antes de
                # revisar relevancia, se detectan las cadenas que no encontraron NADA
                # y se les da una segunda chance con sinónimos (ver
                # generar_sinonimos_busqueda: "perfume" no encuentra perfumes reales
                # si el catálogo los nombra "EDT"/"EDP"). Solo se ensanchan esas
                # cadenas puntuales, nunca las 15 de nuevo -- no tiene sentido
                # repetir una búsqueda que ya encontró algo con el término tal cual.
                cadenas_pedidas = cadenas_seleccionadas or _CADENAS_DEFAULT
                # Las que no respondieron no se ensanchan: volverían a fallar.
                cadenas_pobres = [c for c in cadenas_pedidas
                                  if c not in fallas and _cadena_sin_resultados(c, items_totales)]
                if cadenas_pobres:
                    try:
                        sinonimos = await generar_sinonimos_busqueda(search_term, db, current_user.id)
                    except Exception as exc:
                        logger.warning("buscar_vivo_stream: fallo generando sinónimos para '%s' — %s", q, exc)
                        sinonimos = []
                    if sinonimos:
                        logger.info(
                            "buscar_vivo_stream: ensanchando %s con sinónimos %s para '%s'",
                            cadenas_pobres, sinonimos, q,
                        )

                        async def _buscar_sinonimo(termino_alt: str) -> list[dict]:
                            try:
                                resultado = await asyncio.to_thread(
                                    lambda: list(buscar_todas_streaming_cached(termino_alt, _DATA_DIR, cadenas_pobres))
                                )
                            except Exception as exc:
                                logger.warning("buscar_vivo_stream: fallo ensanchando con '%s' — %s", termino_alt, exc)
                                return []
                            return [
                                _record_a_dict(r)
                                for _, records, _ in resultado
                                for r in records
                                if r.nombre and r.precio
                            ]

                        # En paralelo -- ensanchar con 3 sinónimos no debería tardar
                        # 3 veces más que ensanchar con uno solo.
                        for extra in await asyncio.gather(*(_buscar_sinonimo(s) for s in sinonimos)):
                            items_totales.extend(extra)

                # Lo de la base que se puso al día (lo que no llegó a tiempo sigue con su precio guardado).
                al_dia = await buscar_con_la_base.esperar_al_dia(tarea_al_dia, hasta_al_dia, al_terminar=True)

                # Con el conjunto ya ensanchado, Valentina revisa la relevancia real
                # (no cadena por cadena: la decisión de si "Refrigerador JAMES"
                # corresponde a una búsqueda de lavarropas es la misma sin importar
                # de qué sitio vino). Fail-open: si la IA falla, se manda todo sin
                # filtrar antes que romper la búsqueda entera. Con la base viva, la lista
                # suma lo de la base que no vino en vivo, y Valentina revisa solo lo que no
                # tiene veredicto guardado (buscar_con_la_base.al_terminar).
                resumen_base = None
                try:
                    if con_la_base:
                        items_totales, filtro = await buscar_con_la_base.al_terminar(
                            search_term, items_totales, lo_de_la_base, al_dia, db, current_user.id)
                        resumen_base = filtro.get("base")
                    else:
                        filtro = await filtrar_relevancia_automatica(search_term, items_totales, db, current_user.id)
                    await db.commit()  # persiste el ai_usage_log acumulado
                    indices = set(filtro["indices_mantener"])
                    items_filtrados = [it for i, it in enumerate(items_totales) if i in indices]
                    conteo_por_marca = filtro["conteo_por_marca"]
                    fallo_parcial = filtro["fallo_parcial"]
                    sin_revisar = filtro.get("sin_revisar", 0)
                except Exception as exc:
                    logger.error("buscar_vivo_stream: fallo el filtro de Valentina para '%s' — %s", q, exc, exc_info=True)
                    items_filtrados = items_totales
                    conteo_por_marca = {}
                    fallo_parcial = True
                    sin_revisar = len(items_totales)  # nada pasó por el filtro: la pantalla lo dice
                # Valentina como soporte: anota las que no respondieron, cierra las
                # que volvieron a andar y, si hace falta, lo dice en su chat.
                # Nunca rompe la búsqueda.
                soporte = {"conversacion_id": conversacion, "mensaje": None}
                try:
                    from app.services.soporte_cadenas import al_terminar_la_busqueda

                    soporte = await al_terminar_la_busqueda(
                        db, user_id=current_user.id, termino=search_term, cadenas=cadenas_seleccionadas,
                        encontradas=[c for c, n in items_por_cadena.items() if n],
                        contestaron=contestaron, fallas=fallas, conversacion_id=conversacion,
                        items_por_cadena=items_por_cadena,
                    )
                except Exception as exc:
                    await db.rollback()
                    logger.error("buscar_vivo_stream: no se pudo anotar cómo le fue a cada cadena — %s", exc,
                                 exc_info=True)
                yield "data: " + json.dumps({
                    "done": True,
                    "items_filtrados": items_filtrados,
                    "conteo_por_marca": conteo_por_marca,
                    "fallo_parcial": fallo_parcial,
                    # Cuántos precios (contando cada sucursal) se muestran sin revisar.
                    "sin_revisar": sin_revisar,
                    "no_respondieron": _no_respondieron(fallas),
                    "conversacion_id": soporte.get("conversacion_id"),
                    # «mensaje_tina»: el nombre de antes de Valentina (lo lee el front).
                    "mensaje_tina": soporte.get("mensaje"),
                    # Lo que hizo la base viva: conocidos, nuevos, puestos al día, links muertos y lo que
                    # se resolvió sin preguntarle a la IA (buscar_con_la_base.al_terminar).
                    "base": resumen_base,
                }) + "\n\n"
                break
            if msg.get("_al_dia"):
                # Terminó la puesta al día directa: los precios nuevos y lo que ya no está.
                al_dia = await buscar_con_la_base.esperar_al_dia(tarea_al_dia, hasta_al_dia)
                if al_dia.productos or al_dia.muertos:
                    yield "data: " + json.dumps(buscar_con_la_base.evento_al_dia(al_dia, search_term)) + "\n\n"
                continue
            falla = msg.pop("_falla", None)
            if falla is not None:
                fallas[msg["cadena"]] = falla
            else:
                contestaron.append(msg["cadena"])
            items_por_cadena[msg["cadena"]] = len(msg.get("items") or [])
            items_totales.extend(msg.get("items") or [])
            yield f"data: {json.dumps(msg)}\n\n"

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------------------
# Valentina + IA sobre los resultados — stateless, no persiste nada ni dispara
# scraping. Opera sobre los items que el frontend ya trajo con la búsqueda en
# vivo de ese momento.
# ---------------------------------------------------------------------------

class _ItemConPrecio(BaseModel):
    tienda: str
    nombre: str
    precio: float
    moneda: str


class ConsultarRequest(BaseModel):
    termino: str
    items: list[_ItemConPrecio]
    mensaje: str
    # La conversación en la que se sigue (queda guardada, solo texto). Sin
    # ella se abre una nueva. Las cadenas, para repetir la búsqueda al volver.
    conversacion_id: Optional[int] = None
    cadenas: list[str] = Field(default_factory=list, max_length=30)


class ReporteRequest(BaseModel):
    items: list[_ItemConPrecio]
    nuestro_precio: Optional[float] = None
    nuestra_moneda: Optional[str] = None


@router.post("/ia/consultar")
@limiter.limit("15/minute")
async def ia_consultar(
    request: Request,
    payload: ConsultarRequest,
    current_user: User = Depends(require_permission("ai.precios")),
    db: AsyncSession = Depends(get_db),
):
    """Lo que la persona le escribe a Valentina. Queda guardado en su
    conversación (la que venía o una nueva). Si en esa conversación quedaron
    cadenas sin responder y ya andan, Valentina las vuelve a buscar ahí mismo y
    devuelve lo que encontró (`items_nuevos`) antes de contestar."""
    from app.services import soporte_cadenas
    from app.services.precios_ia import responder_consulta

    conv = await soporte_cadenas.conversacion_de(db, current_user.id, payload.conversacion_id)
    if conv is None:
        conv = await soporte_cadenas.nueva_conversacion(db, current_user.id, payload.termino, payload.cadenas)
    anteriores = list(conv.mensajes or [])  # lo de antes de este mensaje (para entender un «sí, pedilo»)
    soporte_cadenas.sumar_mensaje(conv, soporte_cadenas.ROL_PERSONA, payload.mensaje)

    completado, items_nuevos, completadas = await _completar_lo_pendiente(db, conv, current_user.id)

    if not payload.items and not items_nuevos:
        respuesta = completado or "No hay productos para analizar todavía."
        soporte_cadenas.sumar_mensaje(conv, soporte_cadenas.ROL_VALENTINA, respuesta)
        await db.commit()
        return {"tipo": "respuesta", "mantener": None, "respuesta": respuesta,
                "conversacion_id": conv.id, "items_nuevos": [], "completadas": completadas,
                "usage": resumir_usage([])}

    items = [it.model_dump() for it in payload.items] + [
        {"tienda": it["tienda"], "nombre": it["nombre"], "precio": it["precio"], "moneda": it["moneda"]}
        for it in items_nuevos
    ]
    try:
        # Con quien escribe: si puede pedirle cambios al Escuadrón, Valentina se los anota acá (21/12/2026).
        resultado = await responder_consulta(
            payload.termino, items, payload.mensaje, db, current_user.id,
            contexto=await soporte_cadenas.contexto_para_valentina(db, conv), conversacion_id=conv.id,
            usuario=current_user, anteriores=anteriores,
        )
    except Exception as exc:
        logger.error("ia_consultar: error para '%s' — %s", payload.termino, exc, exc_info=True)
        await db.commit()  # lo que escribió la persona (y lo completado) no se pierde
        raise HTTPException(status_code=502, detail="No pude procesar el pedido en este momento")

    if completado:
        resultado["respuesta"] = f"{completado}\n\n{resultado['respuesta']}"
    soporte_cadenas.sumar_mensaje(conv, soporte_cadenas.ROL_VALENTINA, resultado["respuesta"])
    await db.commit()
    usage_items = resultado.pop("usage_items", [])
    resultado["usage"] = resumir_usage(usage_items)
    resultado["conversacion_id"] = conv.id
    resultado["items_nuevos"] = items_nuevos
    resultado["completadas"] = completadas
    return resultado


async def _completar_lo_pendiente(db, conv, user_id: int) -> tuple[str, list[dict], list[str]]:
    """Si la conversación tiene cadenas pendientes que ya no están caídas, las
    vuelve a buscar con lo que se buscaba y devuelve (lo que dice Valentina,
    los productos nuevos, las cadenas que se completaron). Lo que siga sin
    andar queda pendiente."""
    import asyncio
    from app.services import soporte_cadenas
    from app.services.scraper.live_search import buscar_todas_con_fallas, _DATA_DIR

    pendientes = list(conv.pendientes or [])
    if not pendientes:
        return "", [], []
    caidas = await soporte_cadenas.abiertas(db, pendientes)
    listas = [c for c in pendientes if c not in caidas]
    if not listas:
        return "", [], []
    try:
        resultados, fallas = await asyncio.wait_for(
            asyncio.to_thread(buscar_todas_con_fallas, conv.termino, _DATA_DIR, listas), timeout=60.0)
    except Exception as exc:
        logger.warning("ia_consultar: no se pudo completar %s — %s", listas, exc)
        return "", [], []
    items = {c: [_record_a_dict(r) for r in records if r.nombre and r.precio] for c, records in resultados.items()}
    await soporte_cadenas.registrar_fallas(db, fallas, user_id=user_id, termino=conv.termino,
                                           conversacion_id=conv.id)
    siguen = await soporte_cadenas.abiertas(db, list(fallas))
    conv.pendientes = [c for c in pendientes if c not in resultados]
    # El mismo filtro de relevancia que el resto de la lista (fail-open). Con la base viva (02/01/2027):
    # Valentina revisa solo lo que nunca juzgó, lo nuevo y sus veredictos se guardan, y cada producto lleva
    # su id_base (la pantalla cambia lo que mostraba de la base por lo de ahora: buscar_con_la_base.completar).
    try:
        from app.services import base_viva, buscar_con_la_base
        from app.services.precios_ia import filtrar_relevancia_automatica

        todos = [(c, it) for c, v in items.items() for it in v]
        if todos:
            if base_viva.encendida():
                marcados, filtro = await buscar_con_la_base.completar(conv.termino, [it for _, it in todos], db,
                                                                      user_id)
                todos = [(c, it) for (c, _viejo), it in zip(todos, marcados)]   # mismo orden (completar)
            else:
                filtro = await filtrar_relevancia_automatica(conv.termino, [it for _, it in todos], db, user_id)
            quedan = set(filtro["indices_mantener"])
            items = {c: [] for c in items}
            for i, (c, it) in enumerate(todos):
                if i in quedan:
                    items[c].append(it)
    except Exception as exc:
        logger.warning("ia_consultar: falló el filtro de lo completado — %s", exc)
    texto = soporte_cadenas.frase_de_lo_completado(
        {c: len(v) for c, v in items.items()}, {c: siguen.get(c) for c in fallas})
    return texto, [it for v in items.values() for it in v], list(items)


@router.get("/ia/conversaciones")
async def ia_conversaciones(
    current_user: User = Depends(require_permission("precios.search")),
    db: AsyncSession = Depends(get_db),
):
    """El historial del chat con Valentina de quien entra (solo lo suyo), lo más nuevo primero."""
    from app.services import soporte_cadenas

    return {"conversaciones": [soporte_cadenas.como_json(c, completa=False)
                               for c in await soporte_cadenas.conversaciones_de(db, current_user.id)]}


@router.get("/ia/conversaciones/{conversacion_id}")
async def ia_conversacion(
    conversacion_id: int,
    current_user: User = Depends(require_permission("precios.search")),
    db: AsyncSession = Depends(get_db),
):
    """Una conversación con Valentina, para volver a ella (la de otra persona da 404)."""
    from app.services import soporte_cadenas

    conv = await soporte_cadenas.conversacion_de(db, current_user.id, conversacion_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="No encontré esa conversación.")
    return soporte_cadenas.como_json(conv, completa=True)


@router.post("/ia/reporte")
@limiter.limit("15/minute")
async def ia_reporte(
    request: Request,
    payload: ReporteRequest,
    current_user: User = Depends(require_permission("ai.precios")),
    db: AsyncSession = Depends(get_db),
):
    if not payload.items:
        raise HTTPException(status_code=400, detail="No hay productos seleccionados para el reporte")

    from app.services.precios_ia import generar_reporte

    try:
        reporte, usage_items = await generar_reporte(
            [it.model_dump() for it in payload.items],
            payload.nuestro_precio,
            payload.nuestra_moneda,
            db, current_user.id,
        )
        return {"reporte": reporte, "usage": resumir_usage(usage_items)}
    except Exception as exc:
        logger.error("ia_reporte: error generando reporte — %s", exc, exc_info=True)
        raise HTTPException(status_code=502, detail="No pude generar el reporte en este momento")


@router.get("/cotizacion-dolar")
async def cotizacion_dolar(
    _: User = Depends(require_permission("precios.search")),
):
    """Cotización BROU del día — usada para convertir el gráfico comparativo entre UYU y USD."""
    from app.services.cotizacion_service import get_cotizacion_actual

    registro = await get_cotizacion_actual()
    if not registro:
        raise HTTPException(status_code=503, detail="No se pudo obtener la cotización del dólar")

    return {
        "fecha": registro.fecha.isoformat(),
        "compra": registro.compra,
        "venta": registro.venta,
        "fuente": registro.fuente,
    }


# ---------------------------------------------------------------------------
# «Solo este producto» y «Comparar con Tienda Inglesa» (Ivan, 03/12/2026).
# Ver app/services/mismo_producto.py. «Solo este producto» pide poder buscar
# precios; «Comparar con Tienda» además el de los productos de Tienda.
# Valentina (la IA) se usa solo si la persona además tiene ai.precios. Sin ese
# permiso igual anda, por código de barras y por código de modelo.
# ---------------------------------------------------------------------------

class _Publicacion(BaseModel):
    tienda: str = Field(min_length=1, max_length=60)
    nombre: str = Field(min_length=1, max_length=400)
    marca: Optional[str] = Field(None, max_length=120)
    barcode: Optional[str] = Field(None, max_length=40)


class MismoProductoRequest(BaseModel):
    producto: _Publicacion
    # Lo que trajo la búsqueda, uno por tienda y nombre (no hace falta cada sucursal).
    candidatos: list[_Publicacion] = Field(default_factory=list, max_length=3000)
    # Las cadenas elegidas en «Fuentes» en ese momento; vacío = las de siempre.
    cadenas: list[str] = Field(default_factory=list, max_length=30)


class EquivalenteTiRequest(BaseModel):
    nombre: str = Field(min_length=1, max_length=400)
    marca: Optional[str] = Field(None, max_length=120)
    # Los códigos de barras de las publicaciones que son el mismo producto.
    codigos: list[str] = Field(default_factory=list, max_length=50)


# Cómo le fue a cada cadena en las búsquedas de un pedido de «Solo este
# producto»: (fallas, contestaron). Lo pone la ruta; _buscar_en_cadenas lo llena.
_COMO_LE_FUE: ContextVar[Optional[tuple[dict, set]]] = ContextVar("precios_como_le_fue", default=None)


async def _buscar_en_cadenas(termino: str, cadenas: list[str]) -> list[dict]:
    """El buscador de «Solo este producto». Además de los productos, anota qué
    cadenas no respondieron (y cuáles sí, en alguna de las búsquedas) en el
    pedido en curso (_COMO_LE_FUE). Con la base viva, lo que trae se suma a la
    base (buscar_con_la_base.sumar_lo_vivo, 02/01/2027)."""
    import asyncio
    from app.services import base_viva, buscar_con_la_base
    from app.services.scraper.live_search import buscar_todas_cached_con_fallas, _DATA_DIR

    resultado, nuevas = await asyncio.to_thread(buscar_todas_cached_con_fallas, termino, _DATA_DIR, cadenas)
    como_le_fue = _COMO_LE_FUE.get()
    if como_le_fue is not None:
        fallas, contestaron = como_le_fue
        contestaron.update(resultado)
        fallas.update(nuevas)
    items = [_record_a_dict(r) for records in resultado.values() for r in records if r.nombre and r.precio]
    if items and base_viva.encendida():
        await buscar_con_la_base.sumar_lo_vivo(items)
    return items


@router.post("/mismo-producto")
@limiter.limit("10/minute")
async def mismo_producto(
    request: Request,
    payload: MismoProductoRequest,
    current_user: User = Depends(require_permission("precios.search")),
    db: AsyncSession = Depends(get_db),
):
    from app.services.mismo_producto import buscar_mismo_producto
    from app.services.scraper.live_search import _CADENAS_DEFAULT, _CADENAS_TODAS

    pedidas = set(payload.cadenas)
    cadenas = [c for c in _CADENAS_TODAS if c in pedidas] or list(_CADENAS_DEFAULT)
    db.add(AuditLog(
        user_id=current_user.id, action="precios.search",
        details={"solo_este_producto": payload.producto.nombre, "tienda": payload.producto.tienda, "cadenas": cadenas},
        ip_address=_client_ip(request),
    ))
    fallas: dict = {}
    contestaron: set[str] = set()
    marca = _COMO_LE_FUE.set((fallas, contestaron))
    try:
        resultado = await buscar_mismo_producto(
            payload.producto.model_dump(),
            [c.model_dump() for c in payload.candidatos],
            cadenas,
            usar_ia=puede_tener(current_user, "ai.precios"),
            buscar=_buscar_en_cadenas,
            db=db, user_id=current_user.id,
        )
    except Exception as exc:
        logger.error("mismo_producto: error con '%s' — %s", payload.producto.nombre, exc, exc_info=True)
        raise HTTPException(status_code=502, detail="No pude buscar ese producto en este momento.")
    finally:
        _COMO_LE_FUE.reset(marca)
    await db.commit()  # el registro de la búsqueda y lo que gastó la IA
    # Una cadena que no respondió no es «no está»: va aparte, con el porqué.
    no_respondieron = {c: f for c, f in fallas.items() if c not in contestaron}
    resultado["sin_encontrar"] = [c for c in resultado["sin_encontrar"] if c not in no_respondieron]
    resultado["sin_tiempo"] = [c for c in resultado["sin_tiempo"] if c not in no_respondieron]
    resultado["no_respondieron"] = _no_respondieron(no_respondieron)
    await _anotar_fallas(db, no_respondieron, sorted(contestaron), user_id=current_user.id,
                         termino=payload.producto.nombre)
    resultado["usage"] = resumir_usage(resultado.pop("usage_items"))
    return resultado


@router.post("/equivalente-ti")
@limiter.limit("15/minute")
async def equivalente_ti(
    request: Request,
    payload: EquivalenteTiRequest,
    # El producto de Tienda con su precio: con el permiso de los productos de Tienda (LO_DE_TIENDA).
    current_user: User = Depends(require_permission("precios.productos_ti")),
    db: AsyncSession = Depends(get_db),
):
    from app.services import productos_ti
    from app.services.mismo_producto import equivalente_ti as buscar_equivalente

    try:
        cat = await productos_ti.catalogo()
    except productos_ti.ErrorDeCatalogo as exc:
        raise HTTPException(status_code=503, detail=productos_ti.aviso_sin_catalogo(exc))
    try:
        resultado = await buscar_equivalente(
            cat, payload.nombre, payload.marca, payload.codigos,
            usar_ia=puede_tener(current_user, "ai.precios"),
            db=db, user_id=current_user.id,
        )
    except Exception as exc:
        logger.error("equivalente_ti: error con '%s' — %s", payload.nombre, exc, exc_info=True)
        raise HTTPException(status_code=502, detail="No pude compararlo con Tienda Inglesa en este momento.")
    await db.commit()  # lo que gastó la IA, si se usó
    producto = resultado["producto"]
    return {
        "producto": productos_ti.como_json(producto) if producto else None,
        "como": resultado["como"],
        "ia": resultado["ia"],
        # Cuando la IA falla, la clase del error («cortada», «formato» o «llamada») para que la prueba de
        # la mañana y soporte sepan qué pasó sin leer el log. Nunca el texto del modelo ni del proveedor.
        "ia_motivo": resultado.get("ia_motivo"),
        "usage": resumir_usage(resultado["usage_items"]),
        # De dónde salió el precio de Tienda y de cuándo (01/01/2027): el feed o su copia en el Drive.
        "origen": cat.origen,
        "actualizado": cat.actualizado.isoformat(),
    }


# ---------------------------------------------------------------------------
# Valentina en Listas de monitoreo y en Productos Tienda Inglesa (Ivan, 15/12/2026: «el asistente de cada
# uno debe ser el que tiene la tarea»). Ver app/services/valentina_listas_y_tienda.py.
# ---------------------------------------------------------------------------

# Lo que puede hablar cada persona por día en cada una de las dos pantallas (la API se paga por uso), como
# Ramiro en RRSS y Valentina en Clientes VIP: cuenta los pedidos a la IA (una pregunta usa de 1 a 4).
VALENTINA_POR_DIA = 80


class TurnoConValentina(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=4000)


class LoQueSeVe(BaseModel):
    """Lo que tiene la persona a la vista (lo manda la pantalla con cada pregunta). En Listas de monitoreo:
    la pestaña, las listas abiertas, lo buscado en Relacionadas y el día del link de los cambios. En
    Productos Tienda Inglesa: lo buscado y los SKUs que se ven. Los nombres y los precios los lee Valentina."""
    pestana: Literal["mias", "compartidas", "relacionadas", "finalizadas"] | None = None
    abiertas: list[int] = Field(default_factory=list, max_length=50)
    buscando: str = Field("", max_length=500)
    # Como viene en el link del mail (AAAA-MM-DD). Uno roto no corta la pregunta: Valentina no lo nombra.
    cambios_desde: Optional[str] = Field(None, max_length=20)
    buscado: str = Field("", max_length=20_000)
    skus: list[str] = Field(default_factory=list, max_length=50)


class PedidoAValentina(BaseModel):
    pantalla: Literal["listas", "productos_ti"]
    mensaje: str = Field(..., min_length=2, max_length=2000)
    historial: list[TurnoConValentina] = Field(default_factory=list, max_length=20)
    contexto: LoQueSeVe = Field(default_factory=LoQueSeVe)


@router.post("/valentina/hablar")
@limiter.limit("15/minute")
async def hablar_con_valentina(
    request: Request,
    body: PedidoAValentina,
    # El de la Valentina de Precios, y además el de la pantalla (abajo): el mismo criterio que la herramienta.
    usuario: User = Depends(require_permission("ai.precios")),
    db: AsyncSession = Depends(get_db),
):
    """Valentina contesta sobre las listas de quien escribe o sobre el catálogo de Tienda Inglesa."""
    from datetime import datetime, time as hora

    from app.core.alcance import URUGUAY, hoy_en_uruguay
    from app.core.config import settings
    from app.services import valentina_listas_y_tienda as vlt
    from app.services.ai_usage_service import usos_de_hoy

    pantalla = vlt.PANTALLAS[body.pantalla]
    if not puede_tener(usuario, pantalla.permiso):
        raise HTTPException(status_code=403, detail=f"Permiso requerido: {pantalla.permiso}")
    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(status_code=503, detail="Valentina no está disponible ahora (falta la configuración de la IA).")
    desde = datetime.combine(hoy_en_uruguay(), hora.min, tzinfo=URUGUAY)
    if await usos_de_hoy(db, usuario.id, pantalla.feature, desde) >= VALENTINA_POR_DIA:
        raise HTTPException(status_code=429, detail="Por hoy ya hablamos un montón. Mañana seguimos.")
    try:
        r = await vlt.hablar(body.pantalla, body.mensaje.strip(), [t.model_dump() for t in body.historial],
                             db, usuario, body.contexto.model_dump())
    except Exception as exc:  # noqa: BLE001
        logger.warning("precios: Valentina no pudo contestar en %s (%s)", body.pantalla, type(exc).__name__)
        await db.rollback()
        raise HTTPException(status_code=502, detail="Valentina no pudo contestar ahora. Probá de nuevo en un rato.") from exc
    await db.commit()
    return {"respuesta": r["respuesta"], "usage": resumir_usage(r["usage_items"])}
