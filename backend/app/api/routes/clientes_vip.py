"""clientes_vip.py — el tablero de Clientes VIP (0091).

  GET  /clientes-vip/tablero               — todo lo de la pantalla de una vez
  GET  /clientes-vip/gestion?mes=AAAA-MM   — el informe del mes para la gerencia (por defecto, el último)
  GET  /clientes-vip/gestion/grupo?clave=… — la lista de un grupo para accionar (CSV, con grupo de control)
  GET  /clientes-vip/gestion/comparar?mes=&…&vs_… — comparar dos grupos del filtro general (etapa 3)
  GET  /clientes-vip/gestion/perfil?mes=&… — cómo se reparten los VIP (o un grupo): sucursal, canal, quintil, tipo
       El filtro general (etapa 3, 21/12/2026) va en /gestion, /gestion/explicacion, /gestion/grupo, /clientes,
       /gestion/comparar y /gestion/perfil: sucursal, canal (salon | ecommerce), estado, quintil (1 a 5) y tipo;
       desde la etapa 6, sexo (femenino | masculino | otro) y edad (18_24 … 75_o_mas). 400 si un valor no existe (o
       sexo y edad todavía no se cargaron: el «Acá va»); 409, con el motivo, si todavía no hay perfil de ese mes.
       Lo nuevo de la etapa 6 (otras cargas, la tienda, Loyalty, Salesforce), en clientes_vip_etapa6.py.
  GET  /clientes-vip/gestion/explicacion?mes=AAAA-MM — la etapa 2 del mes (productos y subcategorías), ya
                                             armada, en gzip; o en qué está si todavía se arma
  GET  /clientes-vip/gestion/explicacion/estado — qué meses están listos y cómo terminó la última corrida
  POST /clientes-vip/gestion/explicacion/rearmar — volver a armar todos los meses (cargar y ver)
  GET  /clientes-vip/gestion/articulos?mes=&contra=&categoria=&subcategoria= — bajar a artículo
  GET  /clientes-vip/gestion/donde?mes=&categoria=&subcategoria= — «Dónde compraron» por producto
  GET  /clientes-vip/clientes              — la lista (segmento, búsqueda, orden, página)
  GET  /clientes-vip/alertas?mes=&filtro   — cuántos en cada alerta (cada cliente contra su propia historia), cuánta
                                             plata, quién entró, salió y se recuperó: totales, sin números de cliente
  GET  /clientes-vip/clientes/{id}         — un cliente, mes a mes (etapa 6: «persona», el sexo y la edad aproximada;
                                             Ecosistema, etapa 4: «promo», si compró con promoción y cuánto descuento)
  GET  /clientes-vip/promo?mes=AAAA-MM     — de todos los VIP del mes, cuántos compraron con promoción, qué parte de la
                                             venta y cuánto descuento (Ecosistema, etapa 4): totales, sin ids
  GET  /clientes-vip/informes              — los informes de Valentina
  POST /clientes-vip/informes              — Valentina publica su informe (con su predicción)
  GET  /clientes-vip/numeros               — el resumen del último mes para arrancar a analizar
  GET  /clientes-vip/datos?tabla=…         — una tabla entera en CSV (clientes_mes, dimensiones, clientes);
                                             con desde/hasta (AAAA-MM, hasta sin incluir), solo esos meses
  GET  /clientes-vip/memoria               — lo que aprendió Valentina
  POST /clientes-vip/memoria               — anotar algo nuevo
  PATCH /clientes-vip/memoria/{id}         — corregir o retirar una nota
  POST /clientes-vip/cargas                — empezar una carga (los meses que trae el archivo)
  POST /clientes-vip/cargas/{id}/filas     — una tanda del resumen (hasta 5.000 filas); desde la etapa 6,
                                             con la cédula como 13.º dato opcional (a HMAC; nunca a
                                             vip_cliente_mes); desde la 0140, con la promoción como 14.º y 15.º
                                             (la venta con promoción y el descuento; el 13.º, null sin cédula)
  POST /clientes-vip/cargas/{id}/terminar  — los totales del mes (y de cada día, desde la 0121, y de cada día y
                                             canal, desde la 0130); rehace la foto de cada cliente (y después
                                             compacta lo que reemplazó)
  POST /clientes-vip/cargas/{id}/detalle   — una parte (gzip) del detalle para Valentina
  GET  /clientes-vip/detalle               — qué detalle hay (por carga y tabla)
  GET  /clientes-vip/detalle/{carga}/{tabla} — bajarlo (gzip)
  POST /clientes-vip/valentina/clientes    — lo que Valentina predice de cada cliente (tandas)
  GET  /clientes-vip/acciones              — las acciones de Fidelidad con su resultado (etapa 4), sin ids
  GET  /clientes-vip/acciones/resumen      — lo mismo para Valentina: solo totales, sin montos con menos de 10
  GET  /clientes-vip/acciones/previa?clave=… — antes de registrar: cuántos reciben, cuántos de control y el efecto
                                             mínimo que se va a poder ver (los mismos parámetros que /gestion/grupo)
  POST /clientes-vip/acciones              — registrar una acción desde un grupo (la lista la rearma el servidor)
  PATCH /clientes-vip/acciones/{id}        — corregirla mientras no tiene resultado
  POST /clientes-vip/acciones/{id}/anular  — anularla, con el motivo
  GET  /clientes-vip/acciones/{id}/lista   — su lista para Salesforce (CSV: recibió y control), anotada

Ver app/services/clientes_vip.py. Ver: `clientes_vip.view`. Cargar, publicar
y escribir la memoria: `clientes_vip.cargar` (y ver). Valentina (la
economista del Escuadrón Lechuza, que corre en la nube) entra con su propia
cuenta con esos dos permisos. Los datos son confidenciales: ninguna ruta
devuelve nada a quien no tiene el permiso, ni a las cuentas externas.
"""
import gzip
import hashlib
import json
import logging
from datetime import date, datetime, time

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.alcance import URUGUAY as _UY, hoy_en_uruguay
from app.core.database import get_db
from app.core.deps import client_ip, require_permission
from app.core.rate_limit import limiter
from app.core.externos import puede_tener
from app.models.clientes_vip import (
    VipAccion, VipAccionResultado, VipCarga, VipCliente, VipClienteMes, VipClienteValentina, VipDetalle, VipDia,
    VipDiaCanal, VipDiaCategoria, VipInforme, VipMesDimension,
)
from app.models.audit_log import AuditLog
from app.models.user import User
from app.services import clientes_vip as vip
from app.services import clientes_vip_acciones as acciones_vip
from app.services import clientes_vip_alertas as alertas_vip
from app.services import clientes_vip_filtro as filtro_vip
from app.services import clientes_vip_gestion as gestion_vip
from app.services import clientes_vip_promo as promo_vip
from app.services.vip_etapa6 import servicio as etapa6_vip
from app.services.vip_resumenes import lectura as lectura_vip
from app.services.vip_resumenes import servicio as resumenes_vip
from app.services.espacio import compactar_en_segundo_plano, hay_lugar, transaccion_actual
from app.services.vip_textos import con_claves

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/clientes-vip", tags=["clientes-vip"])

# Lo que ocupa en la base cada fila por cliente y mes, con su índice (para el
# freno de espacio antes de empezar).
_BYTES_POR_FILA = 200


async def puede_cargar(user: User = Depends(require_permission(vip.PERMISO_CARGAR))) -> User:
    if not puede_tener(user, vip.PERMISO_VER):
        raise HTTPException(403, f"Permiso requerido: {vip.PERMISO_VER}")
    return user


# ---------------------------------------------------------------------------
# Ver
# ---------------------------------------------------------------------------

async def _anotar_acceso(db: AsyncSession, usuario: User, request: Request, accion: str, que: str,
                         detalle: dict | None = None) -> None:
    """Queda anotado quién miró o bajó datos de Clientes VIP, cuándo y desde
    dónde (revisión de seguridad, 03/12/2026: antes una descarga entera no
    dejaba rastro), y con qué filtro. Se guarda ya, porque las descargas
    siguen en streaming. También desde qué navegador (revisión del
    21/12/2026)."""
    db.add(AuditLog(user_id=usuario.id, action=accion, resource="clientes_vip", resource_id=que,
                    details=detalle, ip_address=client_ip(request),
                    user_agent=(request.headers.get("user-agent") or "")[:500] or None))
    await db.commit()


@router.get("/tablero")
async def tablero(db: AsyncSession = Depends(get_db), _: User = Depends(require_permission(vip.PERMISO_VER))):
    return await vip.tablero(db)


_fila_cliente = vip.fila_cliente


def _mes_pedido(mes: str | None):
    """El mes de `?mes=AAAA-MM`, o None. 400 si no es un mes."""
    if not mes:
        return None
    try:
        return vip.mes_de(mes)
    except ValueError:
        raise HTTPException(400, "Ese mes no es válido (va AAAA-MM)") from None


def _filtro(request: Request, prefijo: str = "") -> filtro_vip.Filtro:
    """El filtro general de los parámetros del pedido (etapa 3). 400 si un valor no existe."""
    try:
        return filtro_vip.leer_filtro(request.query_params, prefijo)
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc


def _sin_perfil(exc: filtro_vip.SinPerfil) -> HTTPException:
    """409: todavía no hay perfil de ese mes (se está armando, espera su turno, falló…). Sin filtro, todo anda."""
    return HTTPException(409, exc.mensaje)


@router.get("/gestion")
async def gestion(request: Request, mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                  usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """El informe del mes para la gerencia (Emilia y Carolina, 20/12/2026): ¿cómo
    nos fue?, ¿qué lo explica?, ¿qué podemos hacer? y la calidad de los datos.
    Sin `mes`, el último cargado. Ya armado, queda guardado hasta que cambian
    los datos (21/12/2026: armarlo tarda 1 a 2 segundos; traerlo guardado, una
    consulta). Ver app/services/clientes_vip_gestion.py.

    Con el filtro general (etapa 3), el de ese grupo: lo que no se puede filtrar
    va en `no_se_puede`, con su motivo, y `filtro` dice sobre cuántos clientes se
    calcula. Ver /clientes-vip/gestion/comparar y /gestion/perfil."""
    filtro = _filtro(request)
    try:
        cuerpo = await gestion_vip.informe(db, _mes_pedido(mes), filtro, puede_tener(usuario, vip.PERMISO_CARGAR))
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.SinPerfil as exc:
        raise _sin_perfil(exc) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if cuerpo is None:
        raise HTTPException(404, "Todavía no hay datos cargados")
    if not filtro.vacio():
        await _anotar_acceso(db, usuario, request, "clientes_vip.gestion.filtrar", filtro.clave()[:60],
                             {"filtro": filtro.clave(), "mes": mes})
    return Response(cuerpo, media_type="application/json")


@router.get("/gestion/comparar")
async def comparar_grupos(request: Request, mes: str | None = Query(None, max_length=7),
                          db: AsyncSession = Depends(get_db),
                          usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Comparar dos grupos lado a lado (Emilia: por ejemplo Ecommerce contra Salón): el grupo A con el filtro de
    siempre y el B con `vs_` adelante (vs_canal=salon). Venta, clientes, frecuencia, ticket y riesgo de cada uno, con
    su variación contra un año antes (los mismos clientes), y cuántos comparten. No se guarda (una consulta)."""
    a, b = _filtro(request), _filtro(request, "vs_")
    try:
        datos = await filtro_vip.comparar(db, _mes_pedido(mes), a, b, puede_tener(usuario, vip.PERMISO_CARGAR))
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.SinPerfil as exc:
        raise _sin_perfil(exc) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    await _anotar_acceso(db, usuario, request, "clientes_vip.gestion.comparar", datos["mes"],
                         {"a": a.clave(), "b": b.clave()})
    return con_claves(datos)


@router.get("/gestion/perfil")
async def perfil_de_los_vip(request: Request, mes: str | None = Query(None, max_length=7),
                            db: AsyncSession = Depends(get_db),
                            usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """El Perfil (no es mensual: la foto de un mes): cómo se reparten los VIP, o el grupo del filtro, por sucursal
    principal, canal principal, quintil de gasto, tipo y estado, con sobre cuántos hay dato. Sexo y edad, si Fidelidad
    los cargó (si no, «Acá va»; recién cargados, «rearmando» mientras se rearma el mes)."""
    filtro = _filtro(request)
    try:
        elegido, ultimo, perfil, pos = await filtro_vip.grupo(db, _mes_pedido(mes), filtro,
                                                              puede_tener(usuario, vip.PERMISO_CARGAR))
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.SinPerfil as exc:
        raise _sin_perfil(exc) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    if not filtro.vacio():
        await _anotar_acceso(db, usuario, request, "clientes_vip.gestion.perfil", filtro.clave()[:60],
                             {"filtro": filtro.clave(), "mes": perfil.mes})
    return con_claves({"mes": perfil.mes, "ultimo_mes": ultimo.strftime("%Y-%m"),
            "filtro": filtro_vip.describir(filtro, perfil, len(pos), elegido, ultimo) if not filtro.vacio() else
            {"clave": "", "texto": "Todos los clientes VIP", "clientes": len(perfil), "de": len(perfil),
             "sobre": filtro_vip.sobre_cuantos(len(perfil), len(perfil), elegido, False), "mes_del_perfil": perfil.mes},
            "sucursales": perfil.sucursales, "hay_canal": perfil.hay_canal,
            "perfil": await filtro_vip.con_la_persona_al_dia(db, perfil, filtro_vip.perfil_del_grupo(perfil, pos)),
            "definiciones": gestion_vip.DEFINICIONES_DEL_FILTRO})


@router.get("/gestion/grupo")
async def bajar_grupo(request: Request, clave: str = Query(..., min_length=3, max_length=140),
                      mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                      usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """La lista de un grupo para accionar, para cargar en Salesforce: id de
    cliente, el grupo y si es de control (más o menos la mitad, cada cliente
    siempre del mismo lado; desde la etapa 4, con el sorteo de la próxima
    acción al grupo). Queda anotado quién la bajó, como las otras
    descargas, con lo que se usó para armarla (el mes de la frecuencia o el
    análisis de Valentina) y una huella de la lista: así después se puede
    saber si un cliente estaba en una lista que se llevó a Salesforce, sin
    guardar otra copia de los números de cliente."""
    filtro = _filtro(request)
    try:
        nombre, ids, usado = await gestion_vip.ids_del_grupo(db, clave, _mes_pedido(mes), filtro)
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.SinPerfil as exc:
        raise _sin_perfil(exc) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    # Con el filtro (etapa 3), queda anotado con qué filtro y de qué mes es el grupo (sin copiar los números) y, si
    # no es la del grupo, la clave del sorteo del control. Desde la etapa 4, cada acción nueva a un grupo lleva su
    # propio sorteo (la segunda arrancaba con los lados desparejos): la lista es la que va a quedar guardada al
    # registrar la próxima.
    control = await acciones_vip.sorteo_del_grupo(db, usado.pop("control", None) or clave)
    await _anotar_acceso(db, usuario, request, "clientes_vip.grupo.bajar", clave,
                         {"clientes": len(ids), **usado, **({"control": control} if control != clave else {}),
                          "huella": gestion_vip.huella(ids)})
    # Access-Control-Expose-Headers: la web está en otro dominio y el CORS de main.py no expone nada (si lo hiciera
    # ahí, pisaría el de cenefas): sin esto el navegador no deja leer el nombre y todas las listas bajaban como
    # «vip_grupo.csv» (22/12/2026).
    return StreamingResponse(gestion_vip.csv_del_grupo(nombre, control, ids), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{gestion_vip.nombre_de_archivo(nombre)}"',
                                      "Access-Control-Expose-Headers": "Content-Disposition",
                                      "Cache-Control": "no-store"})


@router.get("/clientes")
async def clientes(
    request: Request,
    segmento: str | None = None,
    q: str | None = Query(None, max_length=40),
    orden: str = "riesgo",
    mes: str | None = Query(None, max_length=7),
    alerta: str | None = Query(None, max_length=140),
    pagina: int = Query(1, ge=1, le=10_000),
    por_pagina: int = Query(50, ge=10, le=200),
    db: AsyncSession = Depends(get_db),
    usuario: User = Depends(require_permission(vip.PERMISO_VER)),
):
    """La lista de clientes. Con `mes` (AAAA-MM), solo los que compraron ese
    mes y lo que compraron (Ivan, 15/12/2026: «ver los datos de enero nomás»).

    Etapa 3: cada fila trae su perfil del mes (o del último): quintil de gasto,
    canal principal, tipo y sucursal principal (Carolina). Con el filtro general,
    solo los del grupo (como estaban en ese mes), y `filtro` dice sobre cuántos.

    Con `alerta` (30/12/2026), solo los de ese número de la pantalla: «todas», una alerta (pausa, mes, dias, categoria),
    un movimiento (entraron, siguen, salieron, recuperados), un estado («est:su_pausa»), «cat:<categoría>» o «suc:<sucursal>».
    Ahí `mes` es el mes de las alertas y no deja afuera a quien no compró. Cada fila trae su `alerta` con el motivo."""
    if segmento and segmento not in vip.SEGMENTOS:
        raise HTTPException(400, "Ese segmento no existe")
    filtro = _filtro(request)
    elegido = _mes_pedido(mes)
    ids = None
    info = None
    if not filtro.vacio():
        try:
            mes_g, ultimo, perfil, pos = await filtro_vip.grupo(db, elegido, filtro,
                                                                puede_tener(usuario, vip.PERMISO_CARGAR))
        except filtro_vip.FiltroInvalido as exc:
            raise HTTPException(400, str(exc)) from exc
        except filtro_vip.SinPerfil as exc:
            raise _sin_perfil(exc) from exc
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc
        ids = [perfil.ids[i] for i in pos]
        info = filtro_vip.describir(filtro, perfil, len(ids), mes_g, ultimo)
    else:
        perfil = None
    de_alertas, en_orden = None, None
    if alerta or orden == "alerta":
        try:
            de_alertas, en_orden = await alertas_vip.ids_de(db, alerta or "todas", mes)
        except alertas_vip.NoHay as exc:
            if alerta:
                raise HTTPException(404, str(exc)) from exc
    if alerta:
        del_filtro = set(ids) if ids is not None else None
        ids = [i for i in en_orden if del_filtro is None or i in del_filtro]
        elegido = None
    datos = await vip.lista_de_clientes(db, segmento=segmento, texto=q, orden=orden, mes=elegido,
                                        pagina=pagina, por_pagina=por_pagina, ids=ids, perfil=perfil,
                                        traer_perfil=True, en_orden=en_orden)
    datos["filtro"] = info
    if de_alertas is None:
        de_alertas = await alertas_vip.del_mes_o_el_ultimo(db, mes)
    for fila in datos["filas"]:
        i = de_alertas.posicion(fila["id_cliente"]) if de_alertas is not None else None
        fila["alerta"] = de_alertas.corta(i) if i is not None else None
    datos["alertas_mes"] = de_alertas.mes if de_alertas is not None else None
    return datos


@router.get("/alertas")
async def alertas(request: Request, mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                  usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Cuántos clientes hay en cada alerta y cuánta plata es, quiénes entraron, salieron y se recuperaron, y qué
    categorías y sucursales pierden más: totales, sin ningún número de cliente. Con el filtro general, lo del grupo."""
    filtro = _filtro(request)
    elegido = _mes_pedido(mes)
    ids = None
    if not filtro.vacio():
        try:
            _m, _u, perfil, pos = await filtro_vip.grupo(db, elegido, filtro, puede_tener(usuario, vip.PERMISO_CARGAR))
        except filtro_vip.FiltroInvalido as exc:
            raise HTTPException(400, str(exc)) from exc
        except filtro_vip.SinPerfil as exc:
            raise _sin_perfil(exc) from exc
        except ValueError as exc:
            raise HTTPException(404, str(exc)) from exc
        ids = [perfil.ids[i] for i in pos]
    return con_claves(await alertas_vip.resumen(db, mes, ids))


@router.get("/periodo")
async def periodo(mes: str = Query(..., max_length=7), db: AsyncSession = Depends(get_db),
                  _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Lo de un mes elegido: por categoría, sucursal, canal y marca propia, como
    si ese fuera el último cargado (el tablero muestra el último)."""
    elegido = _mes_pedido(mes)
    return con_claves({"mes": mes, "dimensiones": await vip.dimensiones(db, elegido)})


@router.get("/promo")
async def promo_del_mes(mes: str | None = Query(None, max_length=7), db: AsyncSession = Depends(get_db),
                        _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Ecosistema, etapa 4 (0140): de todos los VIP de un mes (sin mes, el último cargado), cuántos compraron con
    promoción, qué parte de la venta fue con promoción y cuánto descuento usaron. Sin ningún cliente con el dato, el
    «Acá va»; con menos de 10 clientes con promoción, solo cuántos son. Solo totales: ningún número de cliente."""
    elegido = _mes_pedido(mes) if mes else await filtro_vip.ultimo_mes(db)
    if elegido is None:
        raise HTTPException(404, "Todavía no hay datos cargados")
    return con_claves(await promo_vip.del_mes(db, elegido))


def _fila_valentina(v: VipClienteValentina) -> dict:
    return {
        "mes": v.mes.strftime("%Y-%m"), "riesgo_abandono": v.riesgo_abandono, "proxima_categoria": v.proxima_categoria,
        "probabilidad_proxima": v.probabilidad_proxima, "potencial_mensual": v.potencial_mensual,
        "descubrio": v.descubrio, "dejo": v.dejo, "frecuencia": v.frecuencia, "mix": v.mix, "accion": v.accion,
    }


async def _salesforce_del_cliente(db: AsyncSession, id_cliente: int):
    from app.services import clientes_vip_salesforce  # noqa: PLC0415

    return await clientes_vip_salesforce.de_un_cliente(db, id_cliente)


# Buscar a un cliente por su documento (pedido de Fidelidad, 22/12/2026, punto 4: «un filtro por número de documento que
# permita consultar toda la información de un cliente individual»). Un grupo de un solo cliente no da montos en el
# informe (menos de 10), así que el documento abre la ficha de ese cliente, que tiene todo lo suyo mes a mes.
_TOPE_DOCUMENTO = 40
SIN_CLIENTE_CON_ESE_DOCUMENTO = (
    "Ningún cliente VIP tiene ese documento, o sus cédulas todavía no se cargaron (llegan con «Sexo y edad» o con "
    "«Cédulas», en Cargar archivo).")
DOCUMENTO_QUE_NO_SE_LEE = "Ese número de documento no se puede leer: escribí solo los números."


@router.post("/clientes/por-documento")
@limiter.limit("30/minute")
async def cliente_por_documento(request: Request, db: AsyncSession = Depends(get_db),
                                usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """El número de cliente de un documento: {"documento": "1.234.567-2"} → {"id_cliente": N, "otros": [...]}.

    La cédula viaja en el cuerpo (nunca en la URL), se pasa a HMAC con la clave del servidor (como al cargarla) y se busca
    en vip_cliente_documento: la base nunca tiene la cédula, y la cédula no va a ningún registro, error ni respuesta. El
    cuerpo se lee a mano: el 422 de FastAPI repetiría lo que vino. 404 si ningún VIP la tiene; 409 sin la clave. Queda
    anotado quién buscó (sin el documento) y cuántos encontró. El tope por minuto frena probar documentos de a miles."""
    from app.services import clientes_vip_documento as documento  # noqa: PLC0415

    # Solo JSON (revisión del 28/12/2026): un formulario o un text/plain de otro sitio no necesita permiso del navegador
    # para mandarse con la sesión de quien esté conectado; con application/json, sí.
    if "application/json" not in (request.headers.get("content-type") or "").lower():
        raise HTTPException(415, "Mandá el documento como JSON.")
    try:
        cuerpo = await request.json()
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(422, DOCUMENTO_QUE_NO_SE_LEE) from None
    texto = cuerpo.get("documento") if isinstance(cuerpo, dict) else None
    if isinstance(texto, bool) or not isinstance(texto, (str, int)) or not str(texto).strip() \
            or len(str(texto)) > _TOPE_DOCUMENTO:
        raise HTTPException(422, DOCUMENTO_QUE_NO_SE_LEE)
    pais = cuerpo.get("pais") if isinstance(cuerpo.get("pais"), str) else None
    clave = documento.clave_del_servidor()
    if not clave:
        raise HTTPException(409, documento.SIN_CLAVE)
    try:
        hashes, _nota = documento.hashes(texto, clave, pais)
    except documento.DocumentoInvalido:
        raise HTTPException(422, DOCUMENTO_QUE_NO_SE_LEE) from None
    ids = [int(i) for i in (await db.execute(text(
        "SELECT DISTINCT d.id_cliente FROM vip_cliente_documento d JOIN vip_clientes v USING (id_cliente) "
        "WHERE d.doc_hash = ANY(:h) ORDER BY 1 LIMIT 5"), {"h": hashes})).scalars().all()]
    # Con más de uno (una cédula vieja «ambigua» guarda dos formas), quedan anotados todos los que se mostraron.
    await _anotar_acceso(db, usuario, request, "clientes_vip.cliente.por_documento",
                         ",".join(map(str, ids)), {"encontrados": len(ids)})
    if not ids:
        raise HTTPException(404, SIN_CLIENTE_CON_ESE_DOCUMENTO)
    return {"id_cliente": ids[0], "otros": ids[1:]}


@router.get("/clientes/{id_cliente}")
async def cliente(id_cliente: int, request: Request, db: AsyncSession = Depends(get_db),
                  usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    await _anotar_acceso(db, usuario, request, "clientes_vip.cliente.ver", str(id_cliente))
    c = await db.get(VipCliente, id_cliente)
    meses = (await db.execute(
        select(VipClienteMes).where(VipClienteMes.id_cliente == id_cliente).order_by(VipClienteMes.mes)
    )).scalars().all()
    if not c and not meses:
        raise HTTPException(404, "Ese cliente no está en los datos cargados")
    suya = await db.get(VipClienteValentina, id_cliente)
    # Etapa 3 (Carolina): el quintil de gasto, el canal principal (con la parte online), el tipo y la sucursal
    # principal, del perfil del último mes (como los calculó el trabajo).
    _ultimo, _mes, _cargado, perfil = await filtro_vip.del_mes(db)
    # Etapa 6 (#14): el sexo, el tramo de hoy y la edad aproximada como rango (nunca la fecha), con su fuente.
    from app.services import clientes_vip_otras_cargas as otras  # noqa: PLC0415

    return con_claves({
        "cliente": _fila_cliente(c) if c else None,
        "perfil": perfil.de(id_cliente) if perfil is not None else None,
        "persona": await otras.persona_de(db, id_cliente, hoy_en_uruguay().year),
        # Etapa 6 (#16): Loyalty de 12 meses y si está como socio con la marca VIP en Salesforce. Nunca el documento.
        "loyalty": await otras.loyalty_de(db, id_cliente),
        "salesforce": await _salesforce_del_cliente(db, id_cliente),
        "valentina": _fila_valentina(suya) if suya else None,
        # Su estado contra su propia historia (30/12/2026): las alertas con su motivo, sus categorías y su puesto.
        "alertas": await alertas_vip.de_un_cliente(db, id_cliente),
        # Etapa 4: las acciones (no anuladas) en las que estuvo y de qué lado (recibió o control).
        "acciones": await acciones_vip.acciones_del_cliente(db, id_cliente),
        # Ecosistema, etapa 4 (0140): si compró con promoción y cuánto descuento usó, de los meses que trajeron el dato;
        # sin ninguno, el «Acá va».
        "promo": await promo_vip.del_cliente(db, id_cliente, _ultimo),
        "meses": [
            {"mes": m.mes.strftime("%Y-%m"), "venta": m.venta, "margen": m.margen, "unidades": m.unidades,
             "tickets": m.tickets, "dias": m.dias, "venta_ecommerce": m.venta_ecommerce,
             "venta_smart": m.venta_smart, "venta_marca_propia": m.venta_marca_propia, "sucursal": m.sucursal,
             "categorias": [
                 {"nombre": n, "venta": vip.entero(v)}
                 for n, _, v in (p.rpartition("=") for p in (m.categorias or "").split(";") if p)
             ]}
            for m in meses
        ],
    })


@router.get("/informes")
async def informes(db: AsyncSession = Depends(get_db), _: User = Depends(require_permission(vip.PERMISO_VER))):
    filas = await db.execute(select(VipInforme).order_by(VipInforme.id.desc()).limit(24))
    return [vip.fila_informe(i) for i in filas.scalars()]


class Publicar(BaseModel):
    mes: str  # el último mes que analizó, AAAA-MM
    analisis: str = Field(..., min_length=50, max_length=40_000)  # Markdown
    prediccion: dict = Field(default_factory=dict)  # mes, venta, desde, hasta, margen_error, como…
    autor: str = Field("Valentina", min_length=1, max_length=60)


@router.post("/informes")
async def publicar_informe(body: Publicar, db: AsyncSession = Depends(get_db), _: User = Depends(puede_cargar)):
    """Valentina publica su informe: aparece en el tablero (y su predicción en
    «Lo que viene»). El mail lo manda ella desde la nube."""
    try:
        mes = vip.mes_de(body.mes)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    informe = await vip.publicar_informe(db, mes, body.analisis.strip(), body.prediccion, body.autor.strip())
    return vip.fila_informe(informe)


@router.get("/numeros")
async def numeros(db: AsyncSession = Depends(get_db), _: User = Depends(require_permission(vip.PERMISO_VER))):
    datos = await vip.numeros_del_informe(db)
    if not datos:
        raise HTTPException(404, "Todavía no hay datos cargados")
    return datos


@router.get("/datos")
async def datos(request: Request, tabla: str = Query("clientes_mes"),
                desde: str | None = Query(None, description="AAAA-MM: desde ese mes, incluido"),
                hasta: str | None = Query(None, description="AAAA-MM: hasta ese mes, sin incluirlo"),
                db: AsyncSession = Depends(get_db),
                usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Una tabla entera en CSV, en streaming. Con «desde» y «hasta», solo esos
    meses de clientes_mes y dimensiones (hasta=2026-01 trae hasta diciembre de
    2025); la foto de cada cliente no tiene fecha y va entera. Lo usan
    Valentina y «Descargar Excel» de la pantalla, que arma el Excel en el
    navegador (frontend/lib/clientes-vip/excel.ts)."""
    if tabla not in vip.TABLAS_CSV:
        raise HTTPException(400, f"Tabla desconocida. Hay: {', '.join(vip.TABLAS_CSV)}")
    try:
        mes_desde, mes_hasta = vip.filtro_de_meses(desde, hasta)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    # El filtro queda anotado donde se aplica (la foto va entera igual).
    filtro = {clave: mes.strftime("%Y-%m") for clave, mes in (("desde", mes_desde), ("hasta", mes_hasta))
              if mes and tabla in vip.MES_DE_TABLA}
    await _anotar_acceso(db, usuario, request, "clientes_vip.datos.bajar", tabla, filtro or None)
    return StreamingResponse(vip.csv_de(db, tabla, mes_desde, mes_hasta), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="vip_{tabla}.csv"',
                                      "Cache-Control": "no-store"})


@router.get("/memoria")
async def leer_memoria(retiradas: bool = False, db: AsyncSession = Depends(get_db),
                       _: User = Depends(require_permission(vip.PERMISO_VER))):
    return await vip.memoria(db, incluir_retiradas=retiradas)


class Nota(BaseModel):
    tema: str = Field(..., min_length=2, max_length=120)
    texto: str = Field(..., min_length=5, max_length=4000)
    fuente: str = Field("", max_length=240)


@router.post("/memoria")
async def anotar(body: Nota, db: AsyncSession = Depends(get_db), _: User = Depends(puede_cargar)):
    from app.models.agente_memoria import AgenteMemoria

    m = AgenteMemoria(agente=vip.AGENTE_VIP, ambito=vip.AMBITO_VIP, tema=body.tema.strip(),
                      texto=body.texto.strip(), fuente=body.fuente.strip())
    db.add(m)
    await db.commit()
    await db.refresh(m)
    return vip.fila_memoria(m)


# ---------------------------------------------------------------------------
# El detalle comprimido de cada carga (para Valentina)
# ---------------------------------------------------------------------------

NOMBRES_DETALLE = ("cliente_mes_categoria", "cliente_subcategoria", "producto_mes", "productos")
_MAX_PARTE = 8 * 1024 * 1024
_GZIP = bytes([0x1F, 0x8B])


@router.post("/cargas/{carga_id}/detalle")
async def subir_detalle(carga_id: int, request: Request, nombre: str = Query(...), parte: int = Query(..., ge=0, le=999),
                        filas: int = Query(0, ge=0), db: AsyncSession = Depends(get_db), _: User = Depends(puede_cargar)):
    """Una parte (un gzip completo) de una de las tablas de detalle."""
    if nombre not in NOMBRES_DETALLE:
        raise HTTPException(400, f"Detalle desconocido. Hay: {', '.join(NOMBRES_DETALLE)}")
    carga = await _carga_abierta(db, carga_id)
    datos = await request.body()
    if not datos or len(datos) > _MAX_PARTE:
        raise HTTPException(400, "Cada parte tiene que pesar entre 1 byte y 8 MB")
    if datos[:2] != _GZIP:
        raise HTTPException(400, "La parte tiene que venir comprimida (gzip)")
    if not await hay_lugar(db, len(datos)):
        raise HTTPException(507, "La base está casi llena: el detalle no se guardó. Avisale a quien administra Core Tienda.")
    await db.execute(delete(VipDetalle).where(VipDetalle.carga_id == carga.id, VipDetalle.nombre == nombre,
                                              VipDetalle.parte == parte))
    db.add(VipDetalle(carga_id=carga.id, nombre=nombre, parte=parte, filas=filas, datos=datos))
    await db.commit()
    return {"nombre": nombre, "parte": parte, "bytes": len(datos)}


@router.get("/detalle")
async def indice_detalle(db: AsyncSession = Depends(get_db), _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Qué detalle hay: por carga terminada, cada tabla con sus partes, filas y peso."""
    filas = (await db.execute(
        select(VipDetalle.carga_id, VipDetalle.nombre, func.count(), func.sum(VipDetalle.filas),
               func.sum(func.length(VipDetalle.datos)))
        .group_by(VipDetalle.carga_id, VipDetalle.nombre)
        .order_by(VipDetalle.carga_id, VipDetalle.nombre)
    )).all()
    cargas = {c.id: c for c in (await db.execute(
        select(VipCarga).where(VipCarga.id.in_({f[0] for f in filas}), VipCarga.estado == "lista")
    )).scalars()}
    return [
        {"carga_id": i, "archivo": cargas[i].archivo, "meses": cargas[i].meses,
         "fecha": cargas[i].created_at.isoformat() if cargas[i].created_at else None, "nombre": n,
         "partes": p, "filas": int(fi or 0), "bytes": int(b or 0)}
        for i, n, p, fi, b in filas if i in cargas
    ]


@router.get("/detalle/{carga_id}/{nombre}")
async def bajar_detalle(carga_id: int, nombre: str, request: Request, db: AsyncSession = Depends(get_db),
                        usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """La tabla entera: las partes pegadas en orden (un gzip de varios miembros: se lee normal)."""
    ids = (await db.execute(
        select(VipDetalle.id).where(VipDetalle.carga_id == carga_id, VipDetalle.nombre == nombre)
        .order_by(VipDetalle.parte)
    )).scalars().all()
    if not ids:
        raise HTTPException(404, "No hay ese detalle para esa carga")
    await _anotar_acceso(db, usuario, request, "clientes_vip.detalle.bajar", f"{carga_id}/{nombre}")

    async def partes():
        for i in ids:
            yield (await db.execute(select(VipDetalle.datos).where(VipDetalle.id == i))).scalar_one()

    return StreamingResponse(partes(), media_type="application/gzip",
                             headers={"Content-Disposition": f'attachment; filename="{nombre}_{carga_id}.csv.gz"',
                                      "Cache-Control": "no-store"})


# ---------------------------------------------------------------------------
# Lo que Valentina publica de cada cliente
# ---------------------------------------------------------------------------

class ClienteDeValentina(BaseModel):
    id_cliente: int = Field(..., gt=0)
    riesgo_abandono: float | None = Field(None, ge=0, le=1)
    proxima_categoria: str | None = Field(None, max_length=120)
    probabilidad_proxima: float | None = Field(None, ge=0, le=1)
    potencial_mensual: int | None = Field(None, ge=0, le=2_000_000_000)
    descubrio: str | None = Field(None, max_length=400)
    dejo: str | None = Field(None, max_length=400)
    frecuencia: str | None = Field(None, max_length=240)
    mix: str | None = Field(None, max_length=400)
    accion: str | None = Field(None, max_length=400)


class TandaDeValentina(BaseModel):
    mes: str
    filas: list[ClienteDeValentina] = Field(..., min_length=1, max_length=vip.FILAS_POR_TANDA)


@router.post("/valentina/clientes")
async def publicar_clientes(body: TandaDeValentina, db: AsyncSession = Depends(get_db), _: User = Depends(puede_cargar)):
    try:
        mes = vip.mes_de(body.mes)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    filas = [{**f.model_dump(), "mes": mes, "actualizado": vip.ahora()} for f in body.filas]
    tabla = VipClienteValentina.__table__
    stmt = pg_insert(tabla)
    stmt = stmt.on_conflict_do_update(
        index_elements=[tabla.c.id_cliente],
        set_={c.name: stmt.excluded[c.name] for c in tabla.columns if c.name != "id_cliente"},
    )
    await db.execute(stmt, filas)
    await db.commit()
    return {"clientes": len(filas)}


class Correccion(BaseModel):
    texto: str | None = Field(None, min_length=5, max_length=4000)
    activo: bool | None = None


@router.patch("/memoria/{nota_id}")
async def corregir(nota_id: int, body: Correccion, db: AsyncSession = Depends(get_db),
                   _: User = Depends(puede_cargar)):
    from app.models.agente_memoria import AgenteMemoria

    m = await db.get(AgenteMemoria, nota_id)
    if not m or m.ambito != vip.AMBITO_VIP:
        raise HTTPException(404, "Esa nota no existe")
    if body.texto is not None:
        m.texto = body.texto.strip()
    if body.activo is not None:
        m.activo = body.activo
    await db.commit()
    await db.refresh(m)
    return vip.fila_memoria(m)


# ---------------------------------------------------------------------------
# Cargar
# ---------------------------------------------------------------------------

class CargaNueva(BaseModel):
    archivo: str = Field(..., min_length=1, max_length=255)
    meses: list[str] = Field(..., min_length=1, max_length=36)
    filas_archivo: int = Field(0, ge=0)
    filas: int = Field(..., ge=1, le=2_000_000)


@router.post("/cargas")
async def empezar_carga(body: CargaNueva, db: AsyncSession = Depends(get_db), user: User = Depends(puede_cargar)):
    try:
        meses = vip.meses_de_carga(body.meses, hoy_en_uruguay())
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not await hay_lugar(db, body.filas * _BYTES_POR_FILA):
        raise HTTPException(
            507, "La base está casi llena y este archivo no entra: avisale a quien administra Core Tienda. No se cargó nada.",
        )
    carga = VipCarga(archivo=body.archivo.strip(), meses=[m.strftime("%Y-%m") for m in meses],
                     filas_archivo=body.filas_archivo, subido_por_id=user.id)
    db.add(carga)
    await db.commit()
    return {"id": carga.id, "meses": carga.meses}


# Una tanda: {"filas": [[id_cliente, "AAAA-MM", venta, margen, unidades, tickets, dias, venta_ecommerce, venta_smart,
# venta_marca_propia, sucursal, categorias (, cédula)]]}. Desde la etapa 6 se lee del cuerpo crudo (y no con un modelo
# de pydantic): el 422 de FastAPI repetiría lo que vino, y una cédula no puede volver en una respuesta.


async def _carga_abierta(db: AsyncSession, carga_id: int) -> VipCarga:
    carga = await db.get(VipCarga, carga_id)
    if not carga:
        raise HTTPException(404, "Esa carga no existe")
    if carga.estado != "cargando":
        raise HTTPException(409, "Esa carga ya terminó: empezá una nueva")
    return carga


def _fila(f: list, meses: dict[str, object], carga_id: int) -> dict:
    if not isinstance(f, list) or len(f) not in (12, 13, 15):
        raise ValueError("cada fila tiene 12 datos (13 con la cédula y 15 con la promoción)")
    if any(x is not None and not isinstance(x, (int, float, str)) for x in f):
        raise ValueError("cada dato tiene que ser un número o un texto")
    id_cliente = int(f[0])
    if id_cliente <= 0:
        raise ValueError("número de cliente inválido")
    mes = meses.get(str(f[1]))
    if mes is None:
        raise ValueError(f"el mes {f[1]} no es de esta carga")
    e = vip.entero
    # Ecosistema, etapa 4 (0140): con la promoción, el 14.º dato es la venta de las líneas con promoción y el 15.º su
    # descuento (null: el archivo no trae el monto); el 13.º, la cédula o null. Sin la promoción, las dos en None: ese
    # mes queda en «Acá va» (también si antes otro archivo la traía: lo de esta carga reemplaza lo de antes).
    con_promo = len(f) == 15 and f[13] is not None
    return {
        "id_cliente": id_cliente, "mes": mes, "venta": e(f[2]), "margen": e(f[3]), "unidades": e(f[4]),
        "tickets": e(f[5], 0), "dias": e(f[6], 0, 31), "venta_ecommerce": e(f[7]), "venta_smart": e(f[8]),
        "venta_marca_propia": e(f[9]), "sucursal": (str(f[10])[:80] if f[10] else None),
        "categorias": (str(f[11])[:240] if f[11] else None), "carga_id": carga_id,
        "venta_promo": e(f[13]) if con_promo else None,
        "descuento": e(f[14]) if con_promo and f[14] is not None else None,
    }


# Las columnas de la promoción (0140). Mientras la migración corre al publicar, la tanda va en un punto de guardado y,
# si todavía no están, se guarda sin ellas (como _HAY_DIA_CANAL): la carga no se corta por eso.
_PROMO = ("venta_promo", "descuento")
_HAY_PROMO = {"vista": False}


async def _guardar_filas(db: AsyncSession, filas: list[dict]) -> None:
    """Las filas de la tanda en vip_cliente_mes: la de un cliente y mes que ya estaba (otra carga) se pisa entera."""
    tabla = VipClienteMes.__table__

    async def guardar(con_promo: bool) -> None:
        columnas = [c.name for c in tabla.columns if con_promo or c.name not in _PROMO]
        stmt = pg_insert(tabla)
        stmt = stmt.on_conflict_do_update(
            index_elements=[tabla.c.id_cliente, tabla.c.mes],
            set_={c: stmt.excluded[c] for c in columnas if c not in ("id_cliente", "mes")},
        )
        await db.execute(stmt, filas if con_promo else [{k: v for k, v in f.items() if k not in _PROMO} for f in filas])

    if _HAY_PROMO["vista"]:
        await guardar(True)
        return
    try:
        async with db.begin_nested():
            await guardar(True)
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: todavía no está la promoción por cliente (%s): la tanda va sin ella",
                       type(exc).__name__)
        await guardar(False)
        return
    _HAY_PROMO["vista"] = True


def _cedulas_de_la_tanda(filas: list) -> tuple[list[tuple[int, list[str]]], dict]:
    """Las cédulas que trae la tanda (el 13.º dato), ya en HMAC; los conteos. Sin la clave del servidor, ninguna."""
    from app.services import clientes_vip_documento as documento  # noqa: PLC0415

    con = [(f[0], f[12]) for f in filas if len(f) >= 13 and f[12] not in (None, "")]
    if not con:
        return [], {}
    clave = documento.clave_del_servidor()
    if not clave:
        return [], {"sin_clave": len(con), "aviso": documento.SIN_CLAVE}
    pares, cuenta = [], {"guardadas": 0, "no_se_leyeron": 0}
    for i, c in con:
        try:
            hs, nota = documento.hashes(c, clave)
        except documento.DocumentoInvalido:
            cuenta["no_se_leyeron"] += 1
            continue
        documento.contar(cuenta, nota)
        pares.append((int(i), hs))
        cuenta["guardadas"] += 1
    return pares, cuenta


@router.post("/cargas/{carga_id}/filas")
async def subir_tanda(carga_id: int, request: Request, db: AsyncSession = Depends(get_db),
                      _: User = Depends(puede_cargar)):
    from app.services import clientes_vip_otras_cargas as otras  # noqa: PLC0415

    carga = await _carga_abierta(db, carga_id)
    meses = {m: vip.mes_de(m) for m in carga.meses}
    try:
        cuerpo = otras.leer_cuerpo(await request.body())
    except otras.CargaInvalida as exc:
        raise HTTPException(400, str(exc)) from exc
    try:
        filas = [_fila(f, meses, carga.id) for f in cuerpo["filas"]]
    except (ValueError, TypeError, OverflowError) as exc:
        raise HTTPException(400, f"Una fila no se pudo leer: {exc}") from exc
    # Etapa 6 (#16): la cédula opcional va a vip_cliente_documento como HMAC; nunca a vip_cliente_mes.
    pares, cedulas = _cedulas_de_la_tanda(cuerpo["filas"])
    await _guardar_filas(db, filas)
    if pares:
        from app.services import clientes_vip_documento as documento  # noqa: PLC0415

        try:
            async with db.begin_nested():
                await documento.guardar(db, pares, "v", None)
        except Exception as exc:  # noqa: BLE001  (sin la tabla de la 0131, la tanda sigue; nunca con el valor)
            logger.warning("clientes_vip: las cédulas de la tanda no se guardaron (%s)", type(exc).__name__)
            cedulas = {"no_se_guardaron": len(pares)}
    carga.filas += len(filas)
    await db.commit()
    return {"filas": carga.filas, **({"cedulas": cedulas} if cedulas else {})}


class Dimension(BaseModel):
    mes: str
    dimension: str
    valor: str = Field(..., min_length=1, max_length=120)
    venta: float
    margen: float
    unidades: float
    tickets: int = Field(..., ge=0)
    clientes: int = Field(..., ge=0)


class Cierre(BaseModel):
    dimensiones: list[Dimension] = Field(default_factory=list, max_length=20_000)
    clientes: int = Field(0, ge=0)
    venta: float = 0
    # La venta por día (0121), si el archivo trae el día de cada compra: [fecha, venta, margen, compras, clientes]
    # y [fecha, categoría, venta, margen, compras]. Una pantalla de antes no los manda: esos meses quedan sin días.
    dias: list[list[int | float | str | None]] = Field(default_factory=list, max_length=vip.DIAS_POR_CARGA)
    dias_categoria: list[list[int | float | str | None]] = Field(default_factory=list,
                                                                 max_length=vip.DIAS_CATEGORIA_POR_CARGA)
    # La venta por día y canal (etapa 5, 0130): [fecha, canal, venta, margen, compras]. Una pantalla de antes no la
    # manda: esos meses quedan sin el día de la semana por canal («Acá va»).
    dias_canal: list[list[int | float | str | None]] = Field(default_factory=list, max_length=vip.DIAS_CANAL_POR_CARGA)


@router.post("/cargas/{carga_id}/terminar")
async def terminar_carga(carga_id: int, body: Cierre, tareas: BackgroundTasks, db: AsyncSession = Depends(get_db),
                         user: User = Depends(puede_cargar)):
    carga = await _carga_abierta(db, carga_id)
    meses = {m: vip.mes_de(m) for m in carga.meses}
    dims = []
    for d in body.dimensiones:
        if d.mes not in meses or d.dimension not in vip.DIMENSIONES:
            raise HTTPException(400, f"Un total no es de esta carga: {d.mes} / {d.dimension}")
        dims.append({"mes": meses[d.mes], "dimension": d.dimension, "valor": d.valor.strip()[:120],
                     "venta": round(d.venta), "margen": round(d.margen), "unidades": round(d.unidades),
                     "tickets": d.tickets, "clientes": d.clientes})
    try:
        dias = {f["fecha"]: f for f in (vip.fila_de_dia(x, meses) for x in body.dias)}
        dias_cat = {(f["fecha"], f["categoria"]): f for f in (vip.fila_de_dia_categoria(x, meses) for x in body.dias_categoria)}
        dias_canal = {(f["fecha"], f["canal"]): f for f in (vip.fila_de_dia_canal(x, meses) for x in body.dias_canal)}
    except (ValueError, TypeError) as exc:
        raise HTTPException(400, f"Un total de un día no se pudo leer: {exc}") from exc
    # Las tablas en las que esta carga reemplazó lo que ya había: Postgres
    # guarda para sí el lugar de las filas viejas (el 26/11/2026, recargar 2025
    # y enero-octubre 2026 dejó 22 MB así). Se compactan después de responder.
    reemplazadas: set[str] = set()
    # El detalle de las cargas anteriores cuyos meses están todos en esta se va
    # (ocupa lugar y ya no vale): el de esta carga los reemplaza.
    viejas = (await db.execute(select(VipCarga.id, VipCarga.meses).where(VipCarga.id != carga.id))).all()
    tapadas = [i for i, ms in viejas if ms and set(ms) <= set(carga.meses)]
    if tapadas and (await db.execute(delete(VipDetalle).where(VipDetalle.carga_id.in_(tapadas)))).rowcount:
        reemplazadas.add("vip_detalle")
    # Lo de estos meses que no vino en esta carga (de una carga anterior) se va.
    # Lo que sí vino ya pisó a lo de antes, fila por fila, al subir las tandas.
    pisadas = any(ms and set(ms) & set(carga.meses) for _, ms in viejas)
    sobrantes = await db.execute(delete(VipClienteMes).where(VipClienteMes.mes.in_(list(meses.values())),
                                                             VipClienteMes.carga_id != carga.id))
    if pisadas or sobrantes.rowcount:
        reemplazadas.add("vip_cliente_mes")
    if (await db.execute(delete(VipMesDimension).where(VipMesDimension.mes.in_(list(meses.values()))))).rowcount:
        reemplazadas.add("vip_mes_dimension")
    if dims:
        tabla = VipMesDimension.__table__
        stmt = pg_insert(tabla)
        stmt = stmt.on_conflict_do_update(
            index_elements=[tabla.c.mes, tabla.c.dimension, tabla.c.valor],
            set_={c: stmt.excluded[c] for c in ("venta", "margen", "unidades", "tickets", "clientes")},
        )
        await db.execute(stmt, dims)
    # La venta por día de estos meses también se rehace (tablas chicas: no hace falta compactarlas). Si este archivo
    # no trae el día de cada compra, los meses que trae quedan sin días (no se mezclan con los de otro archivo).
    for tabla, filas in ((VipDia, list(dias.values())), (VipDiaCategoria, list(dias_cat.values()))):
        await db.execute(delete(tabla).where(or_(*(and_(tabla.fecha >= m, tabla.fecha < vip.sumar_meses(m, 1))
                                                   for m in meses.values()))))
        if filas:
            await db.execute(pg_insert(tabla.__table__), filas)
    # Y la de cada día y canal (etapa 5). La tabla es de la 0130: mientras la migración corre con el servidor
    # atendiendo, la carga sigue sin ella (en un punto de guardado hasta verla una vez).
    await _rehacer_dias_canal(db, list(meses.values()), list(dias_canal.values()))
    # La foto de cada cliente se rehace entera: si había una, queda reemplazada.
    if await db.scalar(select(VipCliente.id_cliente).limit(1)) is not None:
        reemplazadas.add("vip_clientes")
    clientes = await vip.recalcular(db)
    carga.estado = "lista"
    carga.clientes = body.clientes or clientes
    carga.venta = round(body.venta)
    carga.terminada_at = vip.ahora()
    # Antes del commit, y no después: una lectura después del commit deja
    # abierta una transacción hasta que termina el pedido, que es después de
    # las tareas de fondo, y no deja compactar vip_clientes.
    segmentos = await vip.segmentos(db)
    xid = await transaccion_actual(db) if reemplazadas else None
    await db.commit()
    if reemplazadas:
        tareas.add_task(compactar_en_segundo_plano, sorted(reemplazadas), xid)
    # Las acciones (etapa 4) que quedaron listas para medir o cuyo mes se recargó: después de compactar, una consulta
    # agregada por acción y en su propia sesión (la respuesta no espera).
    if acciones_vip.automatico():
        tareas.add_task(acciones_vip.medir_pendientes, f"carga {carga.id}")
    # La etapa 2 (productos y subcategorías): se agenda el trabajo aparte y se vuelve enseguida. Va después de
    # compactar, así no se pisan.
    tareas.add_task(resumenes_vip.despues_de_una_carga, f"carga {carga.id}")
    # Las alertas de cada cliente (30/12/2026): con cada carga se vuelve a mirar a todos, también en un trabajo aparte.
    tareas.add_task(etapa6_vip.despues_de_una_carga, "alertas", f"carga {carga.id}")
    # El informe lo escribe Valentina desde la nube: en su próxima vuelta ve la carga nueva.
    return {"id": carga.id, "clientes": clientes, "filas": carga.filas, "segmentos": segmentos}


@router.post("/clientes/recalcular", status_code=202)
@limiter.limit("6/hour")
async def recalcular_clientes(request: Request, tareas: BackgroundTasks, db: AsyncSession = Depends(get_db),
                              usuario: User = Depends(puede_cargar)):
    """Rehace la foto de cada cliente (vip_clientes) con lo que ya está cargado, sin volver a subir un mes, y agenda lo
    mismo que después de una carga (compactar y la etapa 2). Para pedirlo a mano: cuando cambia quiénes entran (28/12/2026:
    los clientes que compraron solo antes de la ventana) la revisión de cada hora ya la rehace sola
    (vip_resumenes/servicio.lista_al_dia); esto sirve si cambia otra regla de la foto con los mismos clientes."""
    clientes = await vip.recalcular(db)
    segmentos = await vip.segmentos(db)
    xid = await transaccion_actual(db)
    db.add(AuditLog(user_id=usuario.id, action="clientes_vip.clientes.recalcular", resource="clientes_vip",
                    resource_id="", details={"clientes": clientes}, ip_address=client_ip(request)))
    await db.commit()
    tareas.add_task(compactar_en_segundo_plano, ["vip_clientes"], xid)
    tareas.add_task(resumenes_vip.despues_de_una_carga, "recalcular clientes")
    tareas.add_task(etapa6_vip.despues_de_una_carga, "alertas", "recalcular clientes")
    return {"clientes": clientes, "segmentos": segmentos}


_HAY_DIA_CANAL = {"vista": False}


async def _rehacer_dias_canal(db: AsyncSession, meses: list[date], filas: list[dict]) -> None:
    """vip_dia_canal de los meses de la carga: se borra lo de esos meses y se pone lo que trae (si no trae, quedan sin
    días por canal: no se mezclan con los de otro archivo)."""
    async def hacer():
        await db.execute(delete(VipDiaCanal).where(or_(*(and_(VipDiaCanal.fecha >= m, VipDiaCanal.fecha < vip.sumar_meses(m, 1))
                                                         for m in meses))))
        if filas:
            await db.execute(pg_insert(VipDiaCanal.__table__), filas)
    if _HAY_DIA_CANAL["vista"]:
        await hacer()
        return
    try:
        async with db.begin_nested():
            await hacer()
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: todavía no está la venta por día y canal (%s): la carga sigue sin ella",
                       type(exc).__name__)
        return
    _HAY_DIA_CANAL["vista"] = True


# ---------------------------------------------------------------------------
# La etapa 2: productos y subcategorías (21/12/2026). Lo arma un trabajo aparte
# (app/services/vip_resumenes/) y la API sirve lo guardado, sin calcular.
# ---------------------------------------------------------------------------

_CONTRAS = ("mes_anterior", "anio_anterior")
_CLAVE_MAX = 160

# En una consulta: si el mes está cargado y su informe guardado (si hay).
_EXPLICACION = """
SELECT EXISTS (SELECT 1 FROM vip_cliente_mes WHERE mes = :mes), r.datos, r.huella, r.version, r.corrida_id
FROM (SELECT 1) x LEFT JOIN vip_resumen r ON r.clave = :clave
"""

_MENSAJES = {
    "armandose": "Los productos y las subcategorías de {mes} se están armando (unos minutos). Lo de arriba ya está.",
    "esperando_turno": "Los productos y las subcategorías de {mes} esperan su turno (corre otro trabajo pesado): "
                       "unos minutos. Lo de arriba ya está.",
    "pendiente": "Los productos y las subcategorías de {mes} todavía no están armados: se arman solos en unos "
                 "minutos (o en la revisión de cada hora).",
    "esperando_memoria": "Los productos y las subcategorías de {mes} esperan a que baje la memoria del servidor: se "
                         "vuelve a probar en la revisión de cada hora. Lo de arriba ya está.",
    "fallo": "No se pudieron armar los productos de {mes}. Ya quedó anotado: {rearmar}.",
    "sin_detalle": "{Mes} se cargó sin el detalle de productos y subcategorías: hay que volver a cargar el archivo "
                   "del mes para tenerlos.",
    "fuera": "Los productos y las subcategorías se arman para los últimos {n} meses cargados.",
}
# «Rearmar los bloques» lo ve solo quien puede cargar: a los demás no se les dice que lo aprieten.
_REARMAR = {True: "se vuelven a armar con la próxima carga, o podés apretar «Rearmar los bloques» en Calidad de los "
                  "datos",
            False: "se vuelven a armar con la próxima carga, o cuando alguien que carga los archivos apriete «Rearmar»"}


async def _mes_cargado(db: AsyncSession, mes) -> bool:
    return await db.scalar(select(VipClienteMes.mes).where(VipClienteMes.mes == mes).limit(1)) is not None


@router.get("/gestion/explicacion")
async def explicacion(request: Request, mes: str = Query(..., max_length=7), db: AsyncSession = Depends(get_db),
                      usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """¿Qué lo explica?, la etapa 2 (Emilia y Carolina, 21/12/2026): la cascada por categoría, subcategoría y
    artículo, los artículos que sumaron y restaron, clientes, visitas y gasto por categoría, nuevos y dejados, la
    alerta temprana, el tipo de cliente y las categorías dejadas y descubiertas. Ya armado y en gzip: se manda
    tal cual (Content-Encoding: gzip), con ETag. Si el mes todavía no está armado, dice en qué está."""
    elegido = _mes_pedido(mes)
    filtro = _filtro(request)
    if not filtro.vacio():
        return await _explicacion_filtrada(request, mes, elegido, filtro, db, usuario)
    fila = (await db.execute(text(_EXPLICACION), {"mes": elegido, "clave": f"informe:{mes}"})).one()
    cargado, datos, huella, version, corrida = fila
    if not cargado:
        raise HTTPException(404, "No hay datos de ese mes")
    if datos is not None:
        # Con la corrida: un «Rearmar» con los mismos datos y la misma versión también cambia la ETag.
        etag = f'"{huella}-{version}-{corrida or 0}"'
        cabeceras = {"ETag": etag, "Cache-Control": "private, no-cache", "Vary": "Accept-Encoding"}
        if request.headers.get("if-none-match") == etag:
            return Response(status_code=304, headers=cabeceras)
        await _anotar_acceso(db, usuario, request, "clientes_vip.explicacion.ver", mes)
        return Response(bytes(datos), media_type="application/json", headers={**cabeceras, "Content-Encoding": "gzip"})
    return await _todavia_no(db, mes, elegido, usuario)


async def _todavia_no(db: AsyncSession, mes: str, elegido, usuario: User) -> dict:
    """En qué está la explicación de un mes que todavía no está armada (o su cubo, con filtro)."""
    est = await resumenes_vip.estado(db)
    if mes in est["sin_detalle"]:
        cual = "sin_detalle"
    elif mes not in est["pendientes"] and mes not in est["desactualizados"]:
        cual = "fuera"
    else:
        cual = est["estado"] if est["estado"] != "al_dia" else "pendiente"
    nombre = vip.nombre_mes(elegido)
    rearmar = _REARMAR[puede_tener(usuario, vip.PERMISO_CARGAR)]
    return {"estado": cual, "mensaje": _MENSAJES[cual].format(mes=nombre, Mes=nombre.capitalize(),
                                                              n=est["meses_con_informe"], rearmar=rearmar),
            "corrida": est["corrida"]}


# Con el filtro general (etapa 3): el informe del mes y su cubo, en una consulta.
_EXPLICACION_FILTRADA = """
SELECT EXISTS (SELECT 1 FROM vip_cliente_mes WHERE mes = :mes), r.datos, r.huella, r.version, r.corrida_id, c.datos
FROM (SELECT 1) x LEFT JOIN vip_resumen r ON r.clave = :clave LEFT JOIN vip_resumen c ON c.clave = :cubo
"""


async def _explicacion_filtrada(request: Request, mes: str, elegido, filtro: filtro_vip.Filtro, db: AsyncSession,
                                usuario: User):
    """La explicación de un grupo del filtro general: se arma con lo guardado (el informe y el cubo del mes),
    sumando las celdas que cumplen, en milisegundos. Lo que no se puede filtrar va con disponible: false y el motivo.
    Con la sucursal y otro corte juntos, no se puede (lo dice: sacá uno). ETag con la huella y el filtro."""
    fila = (await db.execute(text(_EXPLICACION_FILTRADA), {"mes": elegido, "clave": f"informe:{mes}",
                                                           "cubo": f"cubo:{mes}"})).one()
    cargado, datos, huella, version, corrida, cubo = fila
    if not cargado:
        raise HTTPException(404, "No hay datos de ese mes")
    if datos is None or cubo is None:
        return await _todavia_no(db, mes, elegido, usuario)
    if filtro.motivo_sin_categorias():
        return {"estado": "no_se_puede", "mensaje": filtro.motivo_sin_categorias(), "corrida": None}
    marca = hashlib.sha256(f"{filtro.clave()}|{gestion_vip.HUELLA_DEL_CODIGO}".encode()).hexdigest()[:12]
    etag = f'"{huella}-{version}-{corrida or 0}-{marca}"'
    cabeceras = {"ETag": etag, "Cache-Control": "private, no-cache", "Vary": "Accept-Encoding"}
    if request.headers.get("if-none-match") == etag:
        return Response(status_code=304, headers=cabeceras)
    meta, columnas = lectura_vip.pf.leer_cubo(bytes(cubo))
    try:
        cod = filtro_vip.codigos(filtro, meta["sucursales"], meta.get("hay_canal", True),
                                 bool(meta["hay_persona"]) if "hay_persona" in meta else True)
    except filtro_vip.FaltaPersona as exc:
        # Sexo y edad recién cargados y el mes todavía rearmándose: «se está rearmando», no el «Acá va».
        error = await filtro_vip.persona_o_rearmando(db, exc)
        if isinstance(error, filtro_vip.SinPerfil):
            return {"estado": "armandose", "mensaje": error.mensaje, "corrida": None}
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    informe = json.loads(gzip.decompress(bytes(datos)))
    try:
        salida = lectura_vip.explicacion_filtrada(informe, (meta, columnas), cod, {})
    except lectura_vip.SinTajadaPersona:
        # Un cubo de antes de la etapa 6 (sin la tajada por persona): se está rearmando.
        return {"estado": "armandose", "mensaje": filtro_vip.REARMANDO_PERSONA, "corrida": None}
    # «De M»: los del perfil del mes (los mismos clientes que el filtro de arriba y la lista), no el panel de 24
    # meses del informe de la etapa 2.
    n = salida["panel"]["clientes"]
    total = int(meta["clientes"]) if meta.get("clientes") is not None else sum(columnas["c_clientes"])
    salida["filtro"] = {"clave": filtro.clave(), "parametros": filtro.parametros(),
                        "texto": filtro_vip.texto(filtro, meta["sucursales"]), "mes_del_perfil": mes,
                        "clientes": n, "de": total, "sobre": filtro_vip.sobre_cuantos(n, total, elegido)}
    await _anotar_acceso(db, usuario, request, "clientes_vip.explicacion.ver", mes, {"filtro": filtro.clave()})
    return JSONResponse(jsonable_encoder(salida), headers=cabeceras)


@router.get("/gestion/explicacion/estado")
async def explicacion_estado(db: AsyncSession = Depends(get_db),
                             _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Qué meses están listos, cuáles se están armando y cómo terminó la última corrida (sin datos de clientes)."""
    return await resumenes_vip.estado(db)


@router.post("/gestion/explicacion/rearmar", status_code=202)
@limiter.limit("6/hour")
async def explicacion_rearmar(request: Request, db: AsyncSession = Depends(get_db),
                              usuario: User = Depends(puede_cargar)):
    """«Rearmar los bloques»: vuelve a armar todos los meses (y borra el «falló»). 409 si ya hay una corrida."""
    corrida = await resumenes_vip.rearmar(db, usuario.id)
    if corrida is None:
        raise HTTPException(409, "Ya se están armando: esperá a que termine.")
    await _anotar_acceso(db, usuario, request, "clientes_vip.explicacion.rearmar", str(corrida.id))
    return {"corrida": corrida.id, "estado": "pendiente"}


@router.get("/gestion/articulos")
async def bajar_a_articulos(request: Request, mes: str = Query(..., max_length=7),
                            contra: str = Query("anio_anterior", max_length=20),
                            categoria: str = Query(..., min_length=1, max_length=_CLAVE_MAX),
                            subcategoria: str | None = Query(None, min_length=1, max_length=_CLAVE_MAX),
                            db: AsyncSession = Depends(get_db),
                            usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Los 15 artículos que más sumaron y los 15 que más restaron de una subcategoría (o de toda una categoría),
    y el resto junto. Se arma a pedido con los cortes de cada mes (milisegundos). Las claves, no los índices."""
    if contra not in _CONTRAS:
        raise HTTPException(400, "contra va mes_anterior o anio_anterior")
    elegido = _mes_pedido(mes)
    if not await _mes_cargado(db, elegido):
        raise HTTPException(404, "No hay datos de ese mes")
    try:
        datos = await lectura_vip.articulos(db, elegido, contra, categoria, subcategoria)
    except lectura_vip.NoEsta as exc:
        raise HTTPException(404, str(exc)) from exc
    await _anotar_acceso(db, usuario, request, "clientes_vip.articulos.ver", f"{mes}/{categoria}",
                         {"contra": contra, "subcategoria": subcategoria})
    return con_claves(datos)


@router.get("/gestion/donde")
async def donde_por_producto(request: Request, mes: str = Query(..., max_length=7),
                             categoria: str = Query(..., min_length=1, max_length=_CLAVE_MAX),
                             subcategoria: str = Query(..., min_length=1, max_length=_CLAVE_MAX),
                             db: AsyncSession = Depends(get_db),
                             usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """«Dónde compraron», de subcategoría a producto (Carolina): los artículos de una subcategoría, hasta 200."""
    elegido = _mes_pedido(mes)
    if not await _mes_cargado(db, elegido):
        raise HTTPException(404, "No hay datos de ese mes")
    try:
        datos = await lectura_vip.donde(db, elegido, categoria, subcategoria)
    except lectura_vip.NoEsta as exc:
        raise HTTPException(404, str(exc)) from exc
    await _anotar_acceso(db, usuario, request, "clientes_vip.donde.ver", f"{mes}/{categoria}",
                         {"subcategoria": subcategoria})
    return con_claves(datos)


# ---------------------------------------------------------------------------
# Las acciones con su grupo de control (etapa 4, 22/12/2026, Carolina y Emilia: «Registrar cada acción con su grupo de
# control y que la plataforma mida el resultado al mes siguiente»). Se miden solas (después de cada carga, cuando el
# trabajo de la etapa 2 arma el perfil y cada hora): la API sirve lo guardado. Ver app/services/clientes_vip_acciones.py.
# ---------------------------------------------------------------------------

_FILTRO_DEL_CUERPO = frozenset(filtro_vip.DIMENSIONES) | frozenset(filtro_vip.FALTAN)
_PREPARANDO = "La sección de acciones se está preparando: probá de nuevo en unos minutos."


class AccionNueva(BaseModel):
    nombre: str = Field(..., min_length=3, max_length=120)
    que: str = Field(..., min_length=3, max_length=600)       # qué se mandó o qué se ofreció
    canal: str = Field(..., max_length=12)                    # mail | sms | llamada | cupon | otro
    desde: date
    hasta: date
    # El grupo, con los mismos parámetros que «Bajar lista» (/gestion/grupo): el servidor rearma la lista.
    clave: str = Field(..., min_length=3, max_length=140)
    mes: str | None = Field(None, max_length=7)
    filtro: dict[str, str | int | None] = Field(default_factory=dict)


class AccionCorregida(BaseModel):
    nombre: str | None = Field(None, min_length=3, max_length=120)
    que: str | None = Field(None, min_length=3, max_length=600)
    canal: str | None = Field(None, max_length=12)
    desde: date | None = None
    hasta: date | None = None


class Anulacion(BaseModel):
    motivo: str = Field(..., min_length=3, max_length=300)


def _filtro_del_cuerpo(valores: dict) -> filtro_vip.Filtro:
    if len(valores) > len(_FILTRO_DEL_CUERPO) or any(k not in _FILTRO_DEL_CUERPO for k in valores):
        raise HTTPException(400, "El filtro va con sucursal, canal, estado, quintil y tipo")
    if any(v is not None and len(str(v)) > filtro_vip.MAX_SUCURSAL for v in valores.values()):
        raise HTTPException(400, "Un valor del filtro es demasiado largo")
    try:
        return filtro_vip.leer_filtro({k: v for k, v in valores.items() if v is not None})
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc


async def _con_tablas(db: AsyncSession) -> None:
    if not await acciones_vip.hay_tablas(db):
        raise HTTPException(503, _PREPARANDO)


@router.get("/acciones")
async def acciones(tareas: BackgroundTasks, db: AsyncSession = Depends(get_db),
                   usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """La sección «Acciones»: cada acción con lo que se hizo, el grupo, cuántos recibieron y cuántos de control, el
    estado (esperando el mes, medida o anulada) y su resultado («Estimación», con la regla), y lo que rindieron todas
    juntas para el escenario «con acción» de la predicción. Sin ningún id. Si alguna ya se puede medir y todavía no
    tiene resultado, la mide después de responder."""
    datos = await acciones_vip.listar(db, usuario.id, puede_tener(usuario, vip.PERMISO_CARGAR))
    if datos.get("hay_para_medir") and acciones_vip.automatico():
        tareas.add_task(acciones_vip.medir_pendientes, "al mirar las acciones")
    return con_claves(datos)


@router.get("/acciones/resumen")
async def acciones_resumen(buscar: str | None = Query(None, max_length=80), db: AsyncSession = Depends(get_db),
                           _: User = Depends(require_permission(vip.PERMISO_VER))):
    """Lo mismo para Valentina (su cuenta de agente, vip_api.py acciones): hasta 10, solo totales y sin montos si un
    lado tiene menos de 10 clientes."""
    return await acciones_vip.resumen_para_valentina(db, buscar)


@router.get("/acciones/previa")
async def acciones_previa(request: Request, clave: str = Query(..., min_length=3, max_length=140),
                          mes: str | None = Query(None, max_length=7), desde: date | None = None,
                          hasta: date | None = None, db: AsyncSession = Depends(get_db),
                          usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Antes de registrar: cuántos recibirían y cuántos son de control, y el efecto mínimo que se va a poder ver con
    esos grupos (con los últimos meses cargados de esa lista), con el aviso si el grupo es chico. Los mismos parámetros
    que /gestion/grupo, y las fechas de la acción (para saber cuántos meses mide). Sin ids."""
    filtro = _filtro(request)
    try:
        datos = await acciones_vip.previa(db, usuario.id, clave, _mes_pedido(mes), filtro, desde, hasta)
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.SinPerfil as exc:
        raise _sin_perfil(exc) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    await _anotar_acceso(db, usuario, request, "clientes_vip.accion.previa", clave,
                         {"filtro": datos["grupo"]["filtro"] or None, "clientes": datos["recibirian"] + datos["control"]})
    return con_claves(datos)


@router.post("/acciones", status_code=201)
@limiter.limit("30/hour")
async def registrar_accion(request: Request, body: AccionNueva, db: AsyncSession = Depends(get_db),
                           usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Registra una acción: qué se hizo, quién y la lista del grupo con su grupo de control, congelada (el servidor
    la rearma como «Bajar lista»; el navegador nunca manda ids). Si su mes ya está cargado, la mide en el acto."""
    await _con_tablas(db)
    filtro = _filtro_del_cuerpo(body.filtro)
    q = acciones_vip.QueSeHizo(nombre=" ".join(body.nombre.split()), que=body.que.strip(), canal=body.canal,
                               desde=body.desde, hasta=body.hasta)
    try:
        a = await acciones_vip.registrar(db, usuario.id, q, body.clave, _mes_pedido(body.mes), filtro)
    except acciones_vip.NoSePuede as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.FiltroInvalido as exc:
        raise HTTPException(400, str(exc)) from exc
    except filtro_vip.SinPerfil as exc:
        raise _sin_perfil(exc) from exc
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    medida = await acciones_vip.medir_si_se_puede(db, a)
    # Queda anotado con qué grupo, cuántos y la huella de la lista (sin copiar los números de cliente).
    await _anotar_acceso(db, usuario, request, "clientes_vip.accion.registrar", str(a.id),
                         {"grupo": a.grupo_clave, "filtro": a.filtro or None, "clientes": a.recibieron + a.control,
                          "control": a.control, "huella": a.huella_lista, "medida": medida})
    return {"id": a.id, "recibieron": a.recibieron, "control": a.control, "huella": a.huella_lista, "medida": medida}


async def _accion_de(db: AsyncSession, accion_id: int, usuario: User) -> VipAccion:
    """La acción, si la puede tocar: quien la registró o quien carga los archivos."""
    await _con_tablas(db)
    a = await db.get(VipAccion, accion_id)
    if a is None:
        raise HTTPException(404, "Esa acción no existe")
    if a.creada_por_id != usuario.id and not puede_tener(usuario, vip.PERMISO_CARGAR):
        raise HTTPException(403, "Solo la puede cambiar quien la registró o quien carga los archivos")
    if a.anulada_at is not None:
        raise HTTPException(409, "Esa acción está anulada")
    return a


@router.patch("/acciones/{accion_id}")
async def corregir_accion(accion_id: int, body: AccionCorregida, request: Request, db: AsyncSession = Depends(get_db),
                          usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Corregir lo que se hizo (nombre, qué, canal y fechas) mientras no tiene resultado. La lista no cambia. 409 si
    ya está medida (se corrige con /rehacer, que la registra de nuevo con la misma lista)."""
    a = await _accion_de(db, accion_id, usuario)
    if await db.scalar(select(VipAccionResultado.accion_id).where(VipAccionResultado.accion_id == a.id)) is not None:
        raise HTTPException(409, "Esa acción ya está medida: «Corregir» la registra de nuevo con la misma lista")
    cambios = body.model_dump(exclude_none=True)
    q = _lo_corregido(a, cambios)
    try:
        acciones_vip.validar(q)
    except acciones_vip.NoSePuede as exc:
        raise HTTPException(400, str(exc)) from exc
    # Con otras fechas, la lista guardada tiene que seguir siendo de antes del inicio.
    malo = acciones_vip.lista_posterior(a.usado or {}, q.desde)
    if malo is not None:
        raise HTTPException(400, malo["texto"])
    a.nombre, a.que, a.canal, a.desde, a.hasta = q.nombre, q.que, q.canal, q.desde, q.hasta
    a.editada_por_id, a.editada_at = usuario.id, acciones_vip.ahora()
    await db.flush()
    medida = await acciones_vip.medir_si_se_puede(db, a)
    await _anotar_acceso(db, usuario, request, "clientes_vip.accion.corregir", str(a.id),
                         {"campos": sorted(cambios), "medida": medida})
    return {"id": a.id, "medida": medida}


def _lo_corregido(a: VipAccion, cambios: dict) -> acciones_vip.QueSeHizo:
    return acciones_vip.QueSeHizo(nombre=" ".join(cambios.get("nombre", a.nombre).split()),
                                  que=cambios.get("que", a.que).strip(), canal=cambios.get("canal", a.canal),
                                  desde=cambios.get("desde", a.desde), hasta=cambios.get("hasta", a.hasta))


@router.post("/acciones/{accion_id}/rehacer", status_code=201)
@limiter.limit("30/hour")
async def rehacer_accion(accion_id: int, body: AccionCorregida, request: Request, db: AsyncSession = Depends(get_db),
                         usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Corregir una acción ya medida (una fecha mal, por ejemplo): se anula y se registra de nuevo con lo corregido y
    la MISMA lista (los mismos clientes y el mismo sorteo: la que se bajó y se cargó en Salesforce), no con el grupo de
    hoy, y se mide de nuevo si se puede. 409 si todavía no está medida (esa se corrige directamente)."""
    a = await _accion_de(db, accion_id, usuario)
    if await db.scalar(select(VipAccionResultado.accion_id).where(VipAccionResultado.accion_id == a.id)) is None:
        raise HTTPException(409, "Esa acción todavía no está medida: se corrige directamente")
    cambios = body.model_dump(exclude_none=True)
    q = _lo_corregido(a, cambios)
    try:
        nueva = await acciones_vip.registrar_de_nuevo(db, usuario.id, a, q)
    except acciones_vip.NoSePuede as exc:
        raise HTTPException(400, str(exc)) from exc
    a.anulada_at, a.anulada_por_id = acciones_vip.ahora(), usuario.id
    a.motivo_anulacion = f"Corregida: se registró de nuevo como «{q.nombre}», con la misma lista"[:300]
    await db.flush()
    medida = await acciones_vip.medir_si_se_puede(db, nueva)
    await _anotar_acceso(db, usuario, request, "clientes_vip.accion.rehacer", str(nueva.id),
                         {"de": a.id, "campos": sorted(cambios), "huella": a.huella_lista, "medida": medida})
    return {"id": nueva.id, "anulada": a.id, "recibieron": nueva.recibieron, "control": nueva.control,
            "medida": medida}


@router.post("/acciones/{accion_id}/anular")
async def anular_accion(accion_id: int, body: Anulacion, request: Request, db: AsyncSession = Depends(get_db),
                        usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """Anular una acción (medida o no), con el motivo: queda en la lista como anulada y no entra en lo que rindieron
    las acciones."""
    a = await _accion_de(db, accion_id, usuario)
    a.anulada_at, a.anulada_por_id, a.motivo_anulacion = acciones_vip.ahora(), usuario.id, body.motivo.strip()
    await _anotar_acceso(db, usuario, request, "clientes_vip.accion.anular", str(a.id))
    return {"id": a.id, "estado": "anulada"}


@router.get("/acciones/{accion_id}/lista")
async def lista_de_la_accion(accion_id: int, request: Request, db: AsyncSession = Depends(get_db),
                             usuario: User = Depends(require_permission(vip.PERMISO_VER))):
    """La lista de una acción para Salesforce, como la de un grupo: id de cliente, el grupo (el nombre de la acción) y
    la columna «control» (1: no se le manda). Es la que quedó guardada al registrar. Queda anotado quién la bajó, con su
    huella."""
    await _con_tablas(db)
    fila = (await db.execute(select(VipAccion.nombre, VipAccion.lista, VipAccion.huella_lista, VipAccion.anulada_at)
                             .where(VipAccion.id == accion_id))).first()
    if fila is None:
        raise HTTPException(404, "Esa acción no existe")
    nombre, blob, huella, anulada = fila
    if anulada is not None:
        raise HTTPException(409, "Esa acción está anulada: su lista ya no se baja")
    ids, marcas = acciones_vip.leer_lista(blob)
    await _anotar_acceso(db, usuario, request, "clientes_vip.accion.bajar", str(accion_id),
                         {"clientes": len(ids), "control": sum(marcas), "huella": huella})
    archivo = acciones_vip.nombre_de_archivo(accion_id, nombre)
    return StreamingResponse(acciones_vip.csv_de_la_accion(nombre, ids, marcas), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="{archivo}"',
                                      "Access-Control-Expose-Headers": "Content-Disposition",
                                      "Cache-Control": "no-store"})


# ---------------------------------------------------------------------------
# Valentina en la pantalla (15/12/2026): el chat de abajo a la derecha (en vez
# de Don Tino). Ver app/services/valentina_vip.py.
# ---------------------------------------------------------------------------

# Lo que puede hablar cada persona por día (la API se paga por uso).
VALENTINA_POR_DIA = 80


class TurnoConValentina(BaseModel):
    role: str = Field(..., pattern="^(user|assistant)$")
    content: str = Field(..., min_length=1, max_length=4000)


class PedidoAValentina(BaseModel):
    mensaje: str = Field(..., min_length=2, max_length=2000)
    historial: list[TurnoConValentina] = Field(default_factory=list, max_length=20)


@router.post("/valentina/hablar")
@limiter.limit("15/minute")
async def hablar_con_valentina(
    request: Request,
    body: PedidoAValentina,
    db: AsyncSession = Depends(get_db),
    usuario: User = Depends(require_permission(vip.PERMISO_VER)),
):
    """Valentina contesta sobre su informe y los datos, y puede poner un filtro en la lista
    (`filtro`: segmento, buscar, orden). Cada ficha que mira queda anotada como las de la pantalla."""
    from app.core.config import settings  # noqa: PLC0415
    from app.models.ai_usage_log import AIUsageLog  # noqa: PLC0415
    from app.services import valentina_vip  # noqa: PLC0415

    if not settings.ANTHROPIC_API_KEY:
        raise HTTPException(503, "Valentina no está disponible ahora (falta la configuración de la IA).")
    desde = datetime.combine(hoy_en_uruguay(), time.min, tzinfo=_UY)
    usados = await db.scalar(select(func.count()).select_from(AIUsageLog).where(
        AIUsageLog.user_id == usuario.id, AIUsageLog.feature == valentina_vip.FEATURE, AIUsageLog.created_at >= desde))
    if (usados or 0) >= VALENTINA_POR_DIA:
        raise HTTPException(429, "Por hoy ya hablamos un montón. Mañana seguimos.")

    async def anotar(accion: str, que: str) -> None:
        await _anotar_acceso(db, usuario, request, accion, que)

    try:
        r = await valentina_vip.hablar(body.mensaje.strip(), [t.model_dump() for t in body.historial],
                                       db, usuario.id, anotar, usuario=usuario)
    except Exception as exc:  # noqa: BLE001
        logger.warning("clientes_vip: Valentina no pudo contestar (%s)", type(exc).__name__)
        await db.rollback()
        raise HTTPException(502, "Valentina no pudo contestar ahora. Probá de nuevo en un rato.") from exc
    await db.commit()
    usos = r["usage_items"]
    return {
        "respuesta": r["respuesta"],
        "filtro": r["filtro"],
        "usage": {"input_tokens": sum(u["input_tokens"] for u in usos),
                  "output_tokens": sum(u["output_tokens"] for u in usos),
                  "total_tokens": sum(u["input_tokens"] + u["output_tokens"] for u in usos)},
    }
