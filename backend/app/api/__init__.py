from fastapi import APIRouter
from app.api.routes import escuadron_proyectos
from app.api.routes import ecosistema
from app.api.routes import sugerencias
from app.api.routes import mini_fer
from app.api.routes import auth, connections, metrics, analytics, sfmc, tools, chat, cenefas_v2, cenefas_mias, cenefas_convertidor, admin, precios, redexpres, watchlist, facturacion, rrss, calendario, calendario_productos, mi_agenda, colocacion, ia_brief, entregas, revision_ia, adjuntos, guia, clientes_vip, clientes_vip_etapa5, clientes_vip_etapa6, escuadron, productos_ti, relacionados, soporte, packaging, fichas, campanas, precios_semana, mi_competencia, agentes, salud_plataforma

router = APIRouter()
router.include_router(auth.router)
router.include_router(connections.router)
router.include_router(metrics.router)
router.include_router(analytics.router)
router.include_router(sfmc.router)
router.include_router(tools.router)
router.include_router(chat.router)
router.include_router(cenefas_v2.router)
# «Mis cenefas de las últimas 24 horas» (/tools/cenefas/v2/mias): ruta fija, sin parámetro, no choca con
# ninguna de cenefas_v2 (todas las que llevan {id} van detrás de /jobs, /lotes, /templates…).
router.include_router(cenefas_mias.router)
router.include_router(cenefas_convertidor.router)
router.include_router(admin.router)
router.include_router(precios.router)
router.include_router(productos_ti.router)
router.include_router(relacionados.router)
router.include_router(fichas.router)
router.include_router(redexpres.router)
router.include_router(watchlist.router)
router.include_router(facturacion.router)
router.include_router(rrss.router)
router.include_router(calendario.router)
router.include_router(calendario_productos.router)
router.include_router(mi_agenda.router)
router.include_router(colocacion.router)
router.include_router(ia_brief.router)
router.include_router(entregas.router)
router.include_router(revision_ia.router)
router.include_router(adjuntos.router)
router.include_router(guia.router)
router.include_router(clientes_vip.router)
router.include_router(clientes_vip_etapa5.router)
router.include_router(clientes_vip_etapa6.router)
# El ecosistema conectado (28/12/2026): lo que pasó en el mes, de todas las partes (etapa 1, «El mes»).
router.include_router(ecosistema.router)
# La salud de la plataforma (/escuadron/salud) va antes que la oficina: así ninguna ruta de la oficina con un
# parámetro (/escuadron/{agente}/…) la tapa.
router.include_router(salud_plataforma.router)
router.include_router(escuadron.router)
router.include_router(escuadron_proyectos.router)
router.include_router(soporte.router)
router.include_router(packaging.router)
router.include_router(campanas.router)
router.include_router(precios_semana.router)
router.include_router(mi_competencia.router)
router.include_router(agentes.router)
# Las sugerencias (0137, H-082): las agencias y el equipo proponen y ven en qué quedó.
router.include_router(sugerencias.router)
router.include_router(mini_fer.router)
