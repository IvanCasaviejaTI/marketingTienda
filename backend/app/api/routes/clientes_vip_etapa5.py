"""clientes_vip_etapa5.py — la etapa 5 de Clientes VIP (Carolina Andreani y Emilia Perdomo, tarjeta #19). Sin promociones.

  GET  /clientes-vip/dias?mes=AAAA-MM          — día de la semana, día del mes y tramos, canal y la venta diaria con su
                                                 base y los eventos del Calendario (sin filtrar: la venta por día viene
                                                 sin clientes)
  GET  /clientes-vip/margen?mes=&contra=anio_anterior|mes_anterior[&categoria=] — precio, costo, volumen y mezcla del
                                                 margen por artículo; sin margen por artículo, lo de categoría y «Acá va»
  GET  /clientes-vip/oportunidades?mes=&filtro… — billetera (SOW con su fuente o «Acá va» con el techo), compran de
                                                 menos, techo, primera compra y puentes
  GET  /clientes-vip/oportunidades/categoria?mes=&categoria= — el detalle de una categoría
  GET  /clientes-vip/ofertas?mes=&filtro…      — la próxima mejor oferta del grupo (qué, a cuántos, por qué, confianza,
                                                 $ esperado con rango)
  GET  /clientes-vip/ofertas/lista?mes=&filtro… — el CSV para accionar (queda registrado con la huella de la lista)
  GET  /clientes-vip/clientes/{id}/etapa5      — lo de un cliente (queda registrado)
  GET  /clientes-vip/escenarios[?alcance=N]    — el cierre del año sin y con acciones
  GET  /clientes-vip/estados?mes=&filtro…      — la matriz de transición, lo esperado del mes siguiente, la prueba
                                                 hacia atrás y la venta en juego
  GET  /clientes-vip/etapa5/resumen?mes=&filtro… — lo mismo en totales, para Valentina (nunca un id)
  POST /clientes-vip/externos                  — empezar una carga de costos o de billetera (con su fuente)
  POST /clientes-vip/externos/{id}/filas       — una tanda (hasta 5.000 filas)
  POST /clientes-vip/externos/{id}/terminar    — escribirla (los costos rearman los meses afectados)
  GET  /clientes-vip/externos                  — las cargas externas, sin datos
  POST /clientes-vip/externos/{id}/anular      — anularla, con el motivo

Ver: `clientes_vip.view`. Las cargas: `clientes_vip.cargar` y ver. El filtro general es el de la etapa 3 (sucursal,
canal, estado, quintil, tipo): 400 si un valor no existe; 409 con el motivo si falta el perfil o el bloque del mes; 503
mientras corre la 0130. Ver app/services/clientes_vip_etapa5.py y clientes_vip_externos.py.
"""
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.clientes_vip import _anotar_acceso, _filtro, _mes_pedido, puede_cargar
from app.core.alcance import hoy_en_uruguay
from app.core.database import get_db
from app.core.deps import require_permission
from app.core.externos import puede_tener
from app.models.user import User
from app.services import clientes_vip as vip
from app.services import clientes_vip_etapa5 as e5
from app.services import clientes_vip_externos as externos
from app.services import clientes_vip_filtro as filtro_vip
from app.services.espacio import hay_lugar
from app.services.vip_resumenes import servicio as resumenes_vip
from app.services.vip_textos import con_claves

router = APIRouter(prefix="/clientes-vip", tags=["clientes-vip"])
CONTRAS = ("anio_anterior", "mes_anterior")


async def _hacer(db: AsyncSession, coro):
    """Corre lo de la etapa 5 y pasa cada problema a su código: 400 un filtro que no existe, 404 sin datos o sin ese mes
    (o esa categoría), 409 si falta el perfil o el bloque del mes (se está armando, falló…), 503 mientras corre la 0130."""
    try:
        await e5.con_tablas(db)
        return await coro
    except e5.Preparando as exc:
        coro.close()
        raise HTTPException(503, str(exc)) from exc
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.SinPerfil as exc:
        raise HTTPException(409, exc.mensaje) from exc
    except e5.SinBloque as exc:
        raise HTTPException(409, exc.mensaje) from exc
    except (ValueError, LookupError) as exc:
        raise HTTPException(404, str(exc)) from exc


async def _anotar_filtro(db, usuario, request, accion: str, filtro: filtro_vip.Filtro, mes: str | None) -> None:
    if not filtro.vacio():
        await _anotar_acceso(db, usuario, request, accion, filtro.clave()[:60], {"filtro": filtro.clave(), "mes": mes})


def _puede(usuario: User) -> bool:
    return puede_tener(usuario, vip.PERMISO_CARGAR)


@router.get("/dias")
async def dias(mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
               _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Día de la semana, día del mes y tramos, canal y la venta de cada día con su base y los eventos del Calendario.
    Sin filtrar (la venta por día viene sin clientes): la respuesta lo dice (`sin_filtrar`, `aviso`)."""
    return con_claves(await _hacer(db, e5.dias(db, _mes_pedido(mes))))


@router.get("/margen")
async def margen(mes: str | None = Query(None, max_length=7), contra: str = Query("anio_anterior", max_length=14),
                 categoria: str | None = Query(None, max_length=120), db: AsyncSession = Depends(get_db),
                 _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Cuánto de la variación del margen es precio, costo, volumen y mezcla (más nuevos, dejados y sin unidades), por
    categoría y los artículos que más pesaron. Sin margen por artículo, lo de categoría y «Acá va»."""
    if contra not in CONTRAS:
        raise HTTPException(400, "contra va anio_anterior o mes_anterior")
    return con_claves(await _hacer(db, e5.margen(db, _mes_pedido(mes), contra, categoria)))


@router.get("/oportunidades")
async def oportunidades(request: Request, mes: str | None = Query(None, max_length=7),
                        db: AsyncSession = Depends(get_db),
                        usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """La billetera (SOW con su fuente, o «Acá va» con el techo estimado), lo que compran de menos por categoría, el
    techo y, por categoría, la primera compra y los puentes. Con el filtro general, lo del grupo."""
    filtro = _filtro(request)
    datos = await _hacer(db, e5.oportunidades(db, _mes_pedido(mes), filtro, _puede(usuario)))
    await _anotar_filtro(db, usuario, request, "clientes_vip.oportunidades.filtrar", filtro, mes)
    return con_claves(datos)


@router.get("/oportunidades/categoria")
async def oportunidad_categoria(categoria: str = Query(..., min_length=1, max_length=120),
                                mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                                _: User = Depends(require_permission(vip.PERMISO_VER))):
    """El detalle de una categoría: entradas, retención, los 5 puentes con su lift, su rango y el producto
    representativo, lo que compran de menos y las ofertas."""
    return con_claves(await _hacer(db, e5.oportunidad_categoria(db, _mes_pedido(mes), categoria)))


@router.get("/ofertas")
async def ofertas(request: Request, mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                  usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """La próxima mejor oferta del grupo: qué categoría, subcategoría y producto, a cuántos, por qué, la confianza y el
    $ esperado con su rango. No es una promoción: es qué ofrecer."""
    filtro = _filtro(request)
    datos = await _hacer(db, e5.ofertas(db, _mes_pedido(mes), filtro, _puede(usuario)))
    await _anotar_filtro(db, usuario, request, "clientes_vip.ofertas.filtrar", filtro, mes)
    return con_claves(datos)


@router.get("/ofertas/lista")
async def ofertas_lista(request: Request, mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                        usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """El CSV para accionar: id_cliente; ofrecer; subcategoría; producto; por qué; confianza. Queda registrado quién lo
    bajó, con el filtro y la huella de la lista (sin copiar los números de cliente). No es para Valentina."""
    filtro = _filtro(request)
    nombre, n, huella, lineas, describir = await _hacer(db, e5.ofertas_lista(db, _mes_pedido(mes), filtro,
                                                                               _puede(usuario)))
    await _anotar_acceso(db, usuario, request, "clientes_vip.ofertas.bajar", (filtro.clave() or "todos")[:60],
                         {"filtro": filtro.clave() or None, "mes": mes, "clientes": n, "huella": huella})

    def contenido():
        for i in range(0, len(lineas), 2000):
            yield "".join(lineas[i:i + 2000])
    return StreamingResponse(contenido(), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{nombre}"',
                                      "Access-Control-Expose-Headers": "Content-Disposition",
                                      "Cache-Control": "no-store"})


@router.get("/clientes/{id_cliente}/etapa5")
async def cliente(id_cliente: int, request: Request, db: AsyncSession = Depends(get_db),
                  usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Lo de un cliente: sus 2 ofertas con el porqué, la brecha, el techo, la parte de su billetera si hay dato, su
    estado mes a mes y la próxima categoría de Valentina al lado. Queda registrado."""
    datos = await _hacer(db, e5.cliente(db, id_cliente))
    await _anotar_acceso(db, usuario, request, "clientes_vip.cliente.etapa5", str(id_cliente))
    return con_claves(datos)


@router.get("/escenarios")
async def escenarios(alcance: int | None = Query(None, ge=0, le=1_000_000), db: AsyncSession = Depends(get_db),
                     _: User = Depends(require_permission(vip.PERMISO_VER))):
    """El cierre del año del mes siguiente al último cargado, sin y con acciones, mes a mes, con rango, por tipo de
    acción y con las reglas. Si no hay acciones medidas, lo dice. `alcance`: los clientes por mes que reciben una
    acción (sin él, el promedio de los últimos 6 meses)."""
    return con_claves(await _hacer(db, e5.escenarios(db, alcance)))


@router.get("/estados")
async def estados(request: Request, mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                  usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """De qué estado a qué estado pasan los clientes: la matriz de transición (clientes y Δventa), lo esperado del mes
    siguiente con su rango, la prueba hacia atrás y la venta en juego. Con filtro, la matriz del grupo."""
    filtro = _filtro(request)
    datos = await _hacer(db, e5.estados(db, _mes_pedido(mes), filtro, _puede(usuario)))
    await _anotar_filtro(db, usuario, request, "clientes_vip.estados.filtrar", filtro, mes)
    return con_claves(datos)


@router.get("/etapa5/resumen")
async def resumen(request: Request, mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                  _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Para Valentina (su cuenta de agente, vip_api.py etapa5): las 6 partes en totales, sin ids y sin montos de un
    grupo de menos de 10."""
    filtro = _filtro(request)
    return await _hacer(db, e5.resumen_para_valentina(db, _mes_pedido(mes), filtro))


# ---------------------------------------------------------------------------
# Las cargas externas: costos por artículo y billetera
# ---------------------------------------------------------------------------

class ExternaNueva(BaseModel):
    tipo: str = Field(..., max_length=12)          # costos | billetera
    alcance: str = Field(..., max_length=12)       # articulo | cliente | segmento
    archivo: str = Field(..., min_length=1, max_length=255)
    fuente: str = Field(..., min_length=3, max_length=160)
    meses: list[str] = Field(..., min_length=1, max_length=externos.MAX_MESES)
    filas: int = Field(..., ge=1, le=3_000_000)


class TandaExterna(BaseModel):
    filas: list[list[int | float | str | None]] = Field(..., min_length=1, max_length=externos.FILAS_POR_TANDA)


class AnulacionExterna(BaseModel):
    motivo: str = Field(..., min_length=3, max_length=300)


async def _externa(db: AsyncSession, coro):
    try:
        await e5.con_tablas(db)
        return await coro
    except e5.Preparando as exc:
        coro.close()
        raise HTTPException(503, str(exc)) from exc
    except externos.NoSePuede as exc:
        raise HTTPException(400, str(exc)) from exc
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.post("/externos")
async def empezar_externa(body: ExternaNueva, request: Request, db: AsyncSession = Depends(get_db),
                          usuario: User = Depends(puede_cargar)):
    """Empieza una carga de costos por artículo y mes o de billetera (por cliente o por segmento), con su fuente. Pasa
    el freno de espacio de la base."""
    if not await hay_lugar(db, body.filas * externos.BYTES_POR_FILA.get(body.tipo, 80)):
        raise HTTPException(507, "La base está casi llena y este archivo no entra: avisale a quien administra Core Tienda. "
                                 "No se cargó nada.")
    carga = await _externa(db, externos.empezar(db, usuario.id, body.tipo, body.alcance, body.archivo, body.fuente,
                                                body.meses, hoy_en_uruguay()))
    await db.commit()
    await _anotar_acceso(db, usuario, request, "clientes_vip.externo.empezar", str(carga.id),
                         {"tipo": carga.tipo, "alcance": carga.alcance, "archivo": carga.archivo, "meses": carga.meses})
    return {"id": carga.id, "tipo": carga.tipo, "alcance": carga.alcance, "meses": carga.meses}


@router.post("/externos/{carga_id}/filas")
async def tanda_externa(carga_id: int, body: TandaExterna, db: AsyncSession = Depends(get_db),
                        _: User = Depends(puede_cargar)):
    """Una tanda de hasta 5.000 filas, validada (400 con la fila y el motivo). Va guardada hasta terminar."""
    async def hacer():
        try:
            carga = await externos.abierta(db, carga_id)
        except externos.NoSePuede as exc:
            raise HTTPException(409, str(exc)) from exc
        return await externos.subir_tanda(db, carga, body.filas)
    filas = await _externa(db, hacer())
    await db.commit()
    return {"filas": filas}


@router.post("/externos/{carga_id}/terminar")
async def terminar_externa(carga_id: int, request: Request, tareas: BackgroundTasks, db: AsyncSession = Depends(get_db),
                           usuario: User = Depends(puede_cargar)):
    """Escribe lo que se subió: los costos de cada mes (y se rearman los meses afectados) o la billetera de cada
    período (reemplaza ese período). Queda registrado (quién, archivo, filas y huella; sin ids)."""
    async def hacer():
        try:
            carga = await externos.abierta(db, carga_id)
        except externos.NoSePuede as exc:
            raise HTTPException(409, str(exc)) from exc
        return carga, await externos.terminar(db, carga, vip.ahora())
    carga, resumen_ = await _externa(db, hacer())
    await db.commit()
    await _anotar_acceso(db, usuario, request, "clientes_vip.externo.terminar", str(carga.id),
                         {"tipo": carga.tipo, "alcance": carga.alcance, "archivo": carga.archivo, **resumen_})
    if carga.tipo == "costos":
        tareas.add_task(resumenes_vip.despues_de_una_carga, f"costos {carga.id}")
    return {"id": carga.id, "estado": carga.estado, **resumen_,
            "rearma": carga.tipo == "costos",
            "aviso": ("Los meses con este costo se rearman en unos minutos." if carga.tipo == "costos" else None)}


@router.get("/externos")
async def listar_externas(db: AsyncSession = Depends(get_db), _: User = Depends(puede_cargar)):
    """Las cargas externas (tipo, alcance, meses o período, filas, fuente, quién y cuándo), sin datos."""
    return await _externa(db, externos.listar(db))


@router.post("/externos/{carga_id}/anular")
async def anular_externa(carga_id: int, body: AnulacionExterna, request: Request, tareas: BackgroundTasks,
                         db: AsyncSession = Depends(get_db), usuario: User = Depends(puede_cargar)):
    """Anula una carga, con el motivo. En costos vuelve a mandar la carga anterior de cada mes y se rearman esos meses;
    en la billetera, ese período queda sin dato hasta otra carga."""
    async def hacer():
        try:
            return await externos.anular(db, carga_id, usuario.id, body.motivo, vip.ahora())
        except externos.NoSePuede as exc:
            raise HTTPException(409, str(exc)) from exc
    carga = await _externa(db, hacer())
    await db.commit()
    await _anotar_acceso(db, usuario, request, "clientes_vip.externo.anular", str(carga.id),
                         {"tipo": carga.tipo, "alcance": carga.alcance})
    if carga.tipo == "costos":
        tareas.add_task(resumenes_vip.despues_de_una_carga, f"costos anulados {carga.id}")
    return {"id": carga.id, "estado": "anulada",
            "aviso": ("Vuelve a mandar la carga de costos anterior de esos meses (si la hay): se rearman en unos minutos."
                      if carga.tipo == "costos" else "Ese período de la billetera queda sin dato hasta otra carga.")}
