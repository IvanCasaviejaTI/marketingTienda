"""clientes_vip_etapa6.py — Clientes VIP, etapa 6 (tarjetas #14, #15 y #16 de la pizarra; Carolina Andreani y Emilia
Perdomo, Fidelidad, 22/12/2026). Mismo prefijo que clientes_vip.py, otro router.

Generales
  GET  /clientes-vip/etapa6/estado            — «qué falta»: de cada pieza, si está, qué falta y quién lo pasa
  GET  /clientes-vip/otras-cargas             — las cargas de la etapa 6, sin datos
  POST /clientes-vip/otras-cargas             — empezar una carga {tipo, archivo, filas_archivo, filas, opciones}
  POST /clientes-vip/otras-cargas/{id}/filas  — una tanda {desde, filas} (cuerpo crudo: los errores dicen el número
                                                de fila, nunca el valor)
  POST /clientes-vip/otras-cargas/{id}/terminar — cerrarla (y lanzar lo que sigue)
Parte 1 (#14), sexo y edad
  GET  /clientes-vip/gestion/grupo/composicion?clave=…&filtro — cómo se reparte un grupo para accionar (sexo, edad,
                                                quintil, canal y tipo): solo porcentajes y sobre cuántos
  El filtro general suma sexo y edad (clientes_vip_filtro.py); la ficha, «persona» (clientes_vip.py).
Parte 2 (#15), el peso en la venta de la tienda y quiénes serían VIP hoy
  GET  /clientes-vip/tienda/peso?mes=          — el peso de los VIP en la venta de la tienda (24 meses; por categoría y
                                                sucursal del mes), con rango si la tienda vino con IVA
  GET  /clientes-vip/tienda/seleccion          — la regla (cargada o deducida), quiénes serían VIP hoy y el control de
                                                la caída (A, B y C con su rango), la calidad y el estado del cálculo
  PUT  /clientes-vip/tienda/regla              — la regla con que se eligió a los VIP (la carga Fidelidad)
  GET  /clientes-vip/tienda/seleccion/lista?quien=entran|salen — la lista para Salesforce (CSV, queda anotada)
  «no_calificarian» (los VIP que hoy no calificarían) es un grupo para accionar en /gestion/grupo y /acciones.
Parte 3 (#16), Loyalty, marca propia y Salesforce (solo lectura)
  GET  /clientes-vip/loyalty/resumen?mes=&filtro — totales por mes, canje y permanencia (con su rango) y cobertura;
                                                con el filtro general, lo de 12 meses del grupo
  GET  /clientes-vip/marca-propia/estado      — el catálogo y su cobertura de la venta VIP por artículo
  GET  /clientes-vip/salesforce/estado        — si está configurada (sin mostrar ningún valor), la última
                                                sincronización, los conteos del cruce y si fue parcial
  POST /clientes-vip/salesforce/sincronizar   — 202; 409 con el «Acá va» si falta configurar
  POST /clientes-vip/etapa6/recalcular?que=seleccion|loyalty|alertas — 202: vuelve a lanzar un cálculo que falló (quien carga)
  GET  /clientes-vip/etapa6/resumen           — todo lo de arriba, solo agregados (lo baja vip_api.py: etapa6.json)
  La ficha (/clientes/{id}) suma Loyalty de 12 meses y Salesforce (socio y marca VIP). Nunca el documento.

Ver: `clientes_vip.view`. Cargar: `clientes_vip.cargar` (y ver). Cada respuesta que depende de un dato que falta lleva
{"aca_va": "...falta X; lo pasa Y"} y no un número inventado. Ver app/services/clientes_vip_otras_cargas.py.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.clientes_vip import _anotar_acceso, _filtro, _mes_pedido, _sin_perfil, puede_cargar
from app.core.database import get_db
from app.core.deps import require_permission
from app.models.user import User
from app.services import clientes_vip as vip
from app.services import clientes_vip_filtro as filtro_vip
from app.services import clientes_vip_gestion as gestion_vip
from app.services import clientes_vip_otras_cargas as otras
from app.services import clientes_vip_tienda as tienda
from app.services.vip_etapa6 import servicio as etapa6
from app.services.vip_textos import con_claves

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/clientes-vip", tags=["clientes-vip"])


def _http(exc: Exception) -> HTTPException:
    """Los errores de las cargas, en HTTP (los mensajes nunca traen un valor de un cliente)."""
    if isinstance(exc, otras.Preparando):
        return HTTPException(503, str(exc))
    if isinstance(exc, otras.SinLugar):
        return HTTPException(507, str(exc))
    if isinstance(exc, otras.Conflicto):
        return HTTPException(409, str(exc))
    if isinstance(exc, LookupError):
        return HTTPException(404, str(exc))
    return HTTPException(400, str(exc))


_ERRORES = (otras.Preparando, otras.SinLugar, otras.Conflicto, otras.CargaInvalida, otras.FilaInvalida, LookupError)


# ---------------------------------------------------------------------------
# Generales
# ---------------------------------------------------------------------------

@router.get("/etapa6/estado")
async def estado_etapa6(db: AsyncSession = Depends(get_db),
                        _: User = Depends(require_permission(vip.PERMISO_VER))):
    """De cada pieza de la etapa 6 (sexo y edad, cédulas, venta de la tienda, venta de todos los clientes, regla de
    selección, Loyalty, marca propia y la conexión a Salesforce): el estado (falta, cargado, parcial o calculando), qué
    falta y quién lo pasa, y la última carga (fecha, filas y cobertura)."""
    try:
        return con_claves(await otras.estado(db))
    except _ERRORES as exc:
        raise _http(exc) from exc


@router.get("/otras-cargas")
async def lista_de_cargas(db: AsyncSession = Depends(get_db), _: User = Depends(require_permission(vip.PERMISO_VER))):
    try:
        return con_claves({"cargas": await otras.listar(db), "tipos": {k: {"nombre": v["nombre"], "quien": v["quien"],
                                                                 "columnas": v["columnas"], "tarjeta": v["tarjeta"]}
                                                             for k, v in otras.PIEZAS.items()
                                                             if k in otras.TIPOS_DE_ARCHIVO}})
    except _ERRORES as exc:
        raise _http(exc) from exc


@router.post("/otras-cargas")
async def empezar_otra_carga(request: Request, db: AsyncSession = Depends(get_db), user: User = Depends(puede_cargar)):
    """Empieza una carga de la etapa 6: {tipo, archivo, filas_archivo, filas, opciones}. 507 si no entra en la base."""
    try:
        cuerpo = otras.leer_cuerpo(await request.body(), con_filas=False)
        opciones = cuerpo.get("opciones") or {}
        if not isinstance(opciones, dict):
            raise otras.CargaInvalida("«opciones» tiene que ser un objeto")
        carga = await otras.empezar(db, str(cuerpo.get("tipo") or ""), str(cuerpo.get("archivo") or ""),
                                    cuerpo.get("filas_archivo") or 0, cuerpo.get("filas"), opciones, user.id)
    except _ERRORES as exc:
        raise _http(exc) from exc
    return {"id": carga.id, "tipo": carga.tipo, "filas_por_tanda": otras.FILAS_POR_TANDA}


@router.post("/otras-cargas/{carga_id}/filas")
async def tanda_de_otra_carga(carga_id: int, request: Request, db: AsyncSession = Depends(get_db),
                              _: User = Depends(puede_cargar)):
    """Una tanda de hasta 5.000 filas: {desde (el número de la primera fila, para los errores), filas}. Se lee el
    cuerpo crudo: si una fila no se puede leer, el error dice el número de fila y el motivo, nunca el valor."""
    try:
        carga = await otras.carga_abierta(db, carga_id)
        cuerpo = otras.leer_cuerpo(await request.body())
        return await otras.tanda(db, carga, cuerpo)
    except _ERRORES as exc:
        await db.rollback()
        raise _http(exc) from exc


@router.post("/otras-cargas/{carga_id}/terminar")
async def terminar_otra_carga(carga_id: int, request: Request, tareas: BackgroundTasks,
                              db: AsyncSession = Depends(get_db), _: User = Depends(puede_cargar)):
    """La cierra: lo propio de cada tipo (sexo y edad: se borra lo de archivos anteriores y se rearman los meses; la
    tienda: se calcula el peso; todos los clientes y Loyalty: se lanza el cálculo aparte)."""
    try:
        carga = await otras.carga_abierta(db, carga_id)
        cierre = otras.leer_cuerpo(await request.body(), con_filas=False)
        salida, despues = await otras.terminar(db, carga, cierre)
    except _ERRORES as exc:
        await db.rollback()
        raise _http(exc) from exc
    for tarea in despues:
        tareas.add_task(tarea)
    return salida


# ---------------------------------------------------------------------------
# Parte 2 (#15): el peso en la venta de la tienda y quiénes serían VIP hoy
# ---------------------------------------------------------------------------

@router.get("/tienda/peso")
async def peso_en_la_tienda(mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                            _: User = Depends(require_permission(vip.PERMISO_VER))):
    """El peso de los VIP en la venta de la tienda: por mes (24 meses, con la variación en puntos contra el mismo mes del
    año anterior y la frase «la tienda creció X% y los VIP Y%»), y por categoría y sucursal del mes pedido (o el último),
    con lo que no cruzó. Si la tienda vino con IVA, rango y «Estimación». Sin la venta de la tienda, el «Acá va»."""
    if mes:
        _mes_pedido(mes)
    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    return con_claves(await tienda.peso(db, mes))


@router.get("/tienda/seleccion")
async def seleccion(db: AsyncSession = Depends(get_db), _: User = Depends(require_permission(vip.PERMISO_VER))):
    """La regla de selección (cargada o deducida, con su coincidencia), quiénes serían VIP hoy (conteos, venta y
    umbrales), el control de la caída (A, B y C con su rango, el supuesto al pie), la calidad y el estado del cálculo.
    Solo totales: las listas se bajan aparte. Sin la venta de todos los clientes, el «Acá va»."""
    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    return con_claves(await tienda.seleccion_guardada(db))


@router.put("/tienda/regla")
async def guardar_regla(request: Request, tareas: BackgroundTasks, db: AsyncSession = Depends(get_db),
                        user: User = Depends(puede_cargar)):
    """La regla con que se eligió a los VIP: {desde, hasta (AAAA-MM), criterio: top | monto, n | monto_min,
    meses_min}. La guarda y vuelve a lanzar el cálculo de quiénes serían VIP hoy."""
    try:
        cuerpo = otras.leer_cuerpo(await request.body(), con_filas=False)
        regla = tienda.validar_regla(cuerpo)
    except (otras.CargaInvalida, ValueError) as exc:
        raise HTTPException(400, str(exc)) from exc
    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    datos = await tienda.guardar_regla(db, regla, user.id)
    tareas.add_task(etapa6.despues_de_una_carga, "seleccion", "regla de selección")
    return {"regla": datos, "calculando": True}


@router.post("/etapa6/recalcular", status_code=202)
async def recalcular(que: str = Query(..., pattern="^(seleccion|loyalty|alertas)$"), db: AsyncSession = Depends(get_db),
                     _: User = Depends(puede_cargar)):
    """Vuelve a lanzar el cálculo de Selección, de Loyalty o de las alertas (el botón «Volver a calcular» de un cálculo que falló: la
    revisión de cada hora no relanza uno que falló con los mismos datos). Contesta enseguida; si ya está corriendo, al
    terminar se lanza otra vez. 409 con el «Acá va» si falta la carga."""
    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    if que in etapa6.TIPO_DE and etapa6.TIPO_DE[que] not in await otras.ultimas_listas(db):
        raise HTTPException(409, otras.aca_va(etapa6.TIPO_DE[que]))
    await etapa6.despues_de_una_carga(que, "a mano (volver a calcular)")
    return {"estado": "lanzada", "calculando": True}


@router.get("/tienda/seleccion/lista")
async def bajar_lista_de_seleccion(request: Request, quien: str = Query(..., pattern="^(entran|salen)$"),
                                   db: AsyncSession = Depends(get_db),
                                   usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """La lista para Salesforce: «entran» (no son VIP y hoy entrarían) o «salen» (son VIP y hoy no calificarían). Queda
    anotado quién la bajó, con la huella de la lista (sin copiar los números)."""
    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    ids, huella_calc, aviso = await tienda.lista(db, quien)
    if ids is None:
        # Si el cálculo no se pudo hacer, el «Acá va» (409): una lista vacía parecería «nadie».
        if aviso:
            raise HTTPException(409, aviso)
        raise HTTPException(404, "Todavía no está calculado quiénes serían VIP hoy")
    await _anotar_acceso(db, usuario, request, "clientes_vip.seleccion.bajar", quien,
                         {"clientes": len(ids), "huella": gestion_vip.huella(ids), "calculo": huella_calc,
                          **({"desactualizada": True} if aviso else {})})
    nombre = "Entrarían hoy (no son VIP)" if quien == "entran" else "No calificarían hoy (son VIP)"
    archivo = f"vip_seleccion_{quien}.csv"

    def filas():
        texto = vip._texto_csv(nombre)
        yield "id_cliente;grupo\n"
        for i in range(0, len(ids), 5000):
            yield "".join(f"{x};{texto}\n" for x in ids[i:i + 5000])
    # X-Lista-Desactualizada: 1 si cambiaron los datos desde el cálculo (la pantalla avisa antes de llevarla a
    # Salesforce; el CSV va igual, sin líneas de más que rompan la importación).
    return StreamingResponse(filas(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{archivo}"',
                                      "Access-Control-Expose-Headers": "Content-Disposition, X-Lista-Desactualizada",
                                      "X-Lista-Desactualizada": "1" if aviso else "0",
                                      "Cache-Control": "no-store"})


# ---------------------------------------------------------------------------
# Parte 3 (#16): Loyalty, marca propia y Salesforce
# ---------------------------------------------------------------------------

@router.get("/loyalty/resumen")
async def resumen_de_loyalty(request: Request, mes: str | None = Query(None, max_length=7),
                             db: AsyncSession = Depends(get_db),
                             usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Totales por mes (puntos ganados y canjeados, canjes, socios con canje y qué parte de los VIP activos canjeó),
    canje y permanencia («asociación, no efecto», con su rango) y la cobertura. Con el filtro general, lo de 12 meses del
    grupo (solo totales; con menos de 10, solo cuántos son). Sin Loyalty cargado, el «Acá va»."""
    if mes:
        _mes_pedido(mes)
    filtro = _filtro(request)
    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    try:
        datos = await otras.resumen_de_loyalty(db, mes, filtro)
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.SinPerfil as exc:
        raise _sin_perfil(exc) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if not filtro.vacio():
        await _anotar_acceso(db, usuario, request, "clientes_vip.loyalty.filtrar", filtro.clave()[:60],
                             {"filtro": filtro.clave()})
    return con_claves(datos)


@router.get("/marca-propia/estado")
async def estado_de_marca_propia(db: AsyncSession = Depends(get_db),
                                 _: User = Depends(require_permission(vip.PERMISO_VER))):
    """El catálogo de marca propia (cuántos artículos, cuántos de marca propia) y qué parte de la venta VIP por artículo
    tiene el dato, antes y después del catálogo (del último armado de la etapa 2)."""
    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    return con_claves(await otras.estado_marca_propia(db))


@router.get("/salesforce/estado")
async def estado_de_salesforce(db: AsyncSession = Depends(get_db),
                               _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Si la conexión de solo lectura está configurada (sin mostrar ningún valor), la última sincronización, los conteos
    del cruce (por qué campo cruzó, ambiguos, sin documento, la marca VIP, la parte de la venta en los tickets) y si fue
    parcial."""
    from app.services import clientes_vip_salesforce as salesforce  # noqa: PLC0415

    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    return con_claves(await salesforce.estado(db))


@router.post("/salesforce/sincronizar", status_code=202)
async def sincronizar_salesforce(request: Request, db: AsyncSession = Depends(get_db),
                                 usuario: User = Depends(puede_cargar)):
    """Lanza la lectura de Salesforce en segundo plano (con su propio candado) y contesta enseguida. 409 con el «Acá
    va» si falta configurar la conexión o la clave de las cédulas."""
    from app.connectors import sfmc_lectura  # noqa: PLC0415
    from app.services import clientes_vip_documento as documento  # noqa: PLC0415
    from app.services import clientes_vip_salesforce as salesforce  # noqa: PLC0415

    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    if not sfmc_lectura.configurada():
        raise HTTPException(409, salesforce.SIN_CONFIGURAR)
    if not documento.clave_del_servidor():
        raise HTTPException(409, "Acá va: " + documento.SIN_CLAVE)
    if salesforce.corriendo():
        return {"estado": "ya_corre"}
    await _anotar_acceso(db, usuario, request, "clientes_vip.salesforce.sincronizar", "salesforce")
    await salesforce.en_segundo_plano(f"a mano ({usuario.id})")
    return {"estado": "lanzada"}


@router.get("/etapa6/resumen")
async def resumen_etapa6(db: AsyncSession = Depends(get_db), _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Todo lo de la etapa 6, solo agregados (nunca un id): el «qué falta», el peso en la tienda, quiénes serían VIP hoy,
    Loyalty, marca propia, Salesforce y las alertas de los clientes, mes a mes (30/12/2026: Valentina hace el mes cerrado
    con el mismo método). Lo baja Valentina (vip_api.py, etapa6.json)."""
    from app.services import clientes_vip_alertas as alertas_vip  # noqa: PLC0415
    from app.services import valentina_vip  # noqa: PLC0415

    if not await otras.hay_tablas(db):
        raise HTTPException(503, otras.PREPARANDO)
    return {"estado": await otras.estado(db), **(await valentina_vip.tienda_y_seleccion(db)),
            **(await valentina_vip.loyalty_y_salesforce(db)), "alertas": await alertas_vip.resumen(db)}


# ---------------------------------------------------------------------------
# Parte 1 (#14): cómo se reparte un grupo para accionar
# ---------------------------------------------------------------------------

# Las dimensiones que se muestran de un grupo (solo porcentajes y sobre cuántos: nada de montos).
_COMPOSICION = ("sexo", "edad", "quintil", "canal", "tipo")


@router.get("/gestion/grupo/composicion")
async def composicion_del_grupo(request: Request, clave: str = Query(..., min_length=3, max_length=140),
                                mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                                usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Cómo se reparte un grupo para accionar (los mismos parámetros que /gestion/grupo): sexo, edad, quintil, canal
    y tipo, como estaban sus clientes en el mes (el pedido o el último). Solo porcentajes y «sobre cuántos»: nunca un
    número de cliente ni un monto."""
    filtro = _filtro(request)
    elegido = _mes_pedido(mes)
    try:
        nombre, ids, _usado = await gestion_vip.ids_del_grupo(db, clave, elegido, filtro)
        ultimo, m, cargado, perfil = await filtro_vip.del_mes(db, elegido)
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.SinPerfil as exc:
        raise _sin_perfil(exc) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if ultimo is None or not cargado:
        raise HTTPException(404, "No hay datos de ese mes")
    if perfil is None:
        raise _sin_perfil(await filtro_vip.sin_perfil(db, m, False, False))
    pos = sorted(i for i in (perfil.posicion(x) for x in ids) if i is not None)
    await _anotar_acceso(db, usuario, request, "clientes_vip.grupo.composicion", clave,
                         {"clientes": len(ids), "filtro": filtro.clave(), "mes": perfil.mes})
    base = {"grupo": nombre, "clave": clave, "mes": perfil.mes, "clientes_del_grupo": len(ids), "en_el_perfil": len(pos),
            "sobre": (f"Sobre {len(pos):,} de {len(ids):,} clientes del grupo (los que están en el perfil de "
                      f"{vip.nombre_mes(m)})").replace(",", ".")}
    if len(pos) < otras.GRUPO_CHICO:
        # Con pocos, cualquier porcentaje describe a esos clientes («Femenino 100%» de uno solo): solo cuántos son.
        return con_claves({**base, "composicion": None,
                           "aviso": f"El grupo tiene menos de {otras.GRUPO_CHICO} clientes en el perfil: solo cuántos son."})
    reparto = await filtro_vip.con_la_persona_al_dia(db, perfil, filtro_vip.perfil_del_grupo(perfil, pos))
    salida = {}
    for d in _COMPOSICION:
        x = reparto[d]
        if "valores" not in x:
            salida[d] = x
            continue
        de = x["de"]
        # Todo sobre los clientes del grupo (los valores y el «sin dato» suman 100%); de cada valor, también sobre los
        # que tienen el dato.
        salida[d] = {"con_dato": x["con_dato"], "de": de,
                     "sin_dato": {"etiqueta": x["sin_dato"]["etiqueta"],
                                  "pct": round(100 * x["sin_dato"]["clientes"] / de, 1) if de else None},
                     "valores": [{"valor": v["valor"], "pct": round(100 * v["clientes"] / de, 1) if de else None,
                                  "pct_de_los_con_dato": v["pct"]} for v in x["valores"]],
                     "base": "pct: sobre todos los del grupo (con «sin dato», suman 100%); pct_de_los_con_dato: sobre "
                             "los que tienen el dato.",
                     **({"regla": x["regla"]} if "regla" in x else {})}
    return con_claves({**base, "composicion": salida})
