from app.models.user import User
from app.models.role import Role
from app.models.platform_connection import PlatformConnection, Platform
from app.models.campaign_metric import CampaignMetric
from app.models.audit_log import AuditLog
from app.models.ai_analysis import AIAnalysis
from app.models.cenefa_destino import CenefaDestino, CenefaDestinoBorrado
from app.models.cenefa_template import CenefaTemplate
from app.models.cenefa_template_v2 import CenefaTemplateV2
from app.models.cenefa_job import CenefaJob
from app.models.cenefa_conocimiento import CenefaConocimiento
from app.models.planilla_pedido import PlanillaPedido, RedexpresEstructura
from app.models.local_asignacion import LocalAsignacion
from app.models.watchlist import Watchlist
from app.models.watchlist_item import WatchlistItem
from app.models.watchlist_precio_historial import WatchlistPrecioHistorial
from app.models.watchlist_share import WatchlistShare
from app.models.relacion import Relacion
from app.models.preferencia_de_aviso import PreferenciaDeAviso
from app.models.foto_de_cadena import FotoDeCadena
from app.models.notificacion import Notificacion
from app.models.soporte import CadenaConFalla, CadenaConFallaPersona, ConversacionDePrecios
from app.models.cotizacion_dolar import CotizacionDolar
from app.models.ai_usage_log import AIUsageLog
from app.models.sku_descripcion import SkuDescripcion
from app.models.meridian_channel_summary import MeridianChannelSummary
from app.models.password_reset_token import PasswordResetToken
from app.models.convertidor_header_alias import ConvertidorHeaderAlias
from app.models.convertidor_mapeo import ConvertidorMapeo
from app.models.convertidor_banco_preset import ConvertidorBancoPreset
from app.models.facturacion_documento import FacturacionDocumento
from app.models.facturacion_cuenta import FacturacionCuenta
from app.models.facturacion_movimiento import FacturacionMovimiento
from app.models.facturacion_canje import FacturacionCanje
from app.models.facturacion_proveedor_cuenta import FacturacionProveedorCuenta
from app.models.rrss_validacion import RrssValidacion, RrssValidacionPagina, RrssValidacionImagen
from app.models.calendario_mes import CalendarioMes
from app.models.calendario import (
    CalendarioAviso, CalendarioBarra, CalendarioPieza, CalendarioPosicionesRM, CalendarioRevision, CalendarioRevisionMundo,
)
from app.models.calendario_productos import CalendarioProductos
from app.models.aprobados_drive import CalendarioAprobadoDrive, CalendarioCarpetaDrive
from app.models.colocacion import ColocacionFoto, ColocacionLocal, ColocacionPedido
from app.models.entregas import (
    CalendarioComentario, CalendarioDecision, CalendarioEntrega, CalendarioFase, CalendarioMarca, CalendarioVersion,
    CalendarioVersionArchivo, CalendarioVersionImagen, CalendarioVersionZip, CalendarioVeredicto,
)
from app.models.revision_ia import CalendarioRevisionIA
from app.models.adjuntos import CalendarioAdjunto
from app.models.agenda import AgendaExterna
from app.models.ficha_cadena import FichaCadena
from app.models.clientes_vip import (
    VipCarga, VipCliente, VipClienteMes, VipClienteValentina, VipDetalle, VipDia, VipDiaCategoria, VipGestionGuardada,
    VipInforme, VipMesDimension,
)
from app.models.agente_memoria import AgenteMemoria
from app.models.agente_senal import AgenteSenal
from app.models.escuadron_estado import EscuadronEstado
from app.models.escuadron_archivo import EscuadronArchivo
from app.models.pizarra_escuadron import PizarraEscuadron
from app.models.proyecto_escuadron import Proyecto, ProyectoEtapa, ProyectoEtapaTarjeta, ProyectoHistorial
from app.models.perfil_comercial import PerfilComercial
from app.models.packaging import PackagingArchivo, PackagingEntrega, PackagingSolicitud
from app.models.salud_plataforma import SaludCorrida, SaludPlataforma
from app.models.sugerencia import Sugerencia
from app.models.mini_fer import MiniFerBandeja, MiniFerDuena, MiniFerRecuerdo

__all__ = [
    "User", "Role", "PlatformConnection", "Platform",
    "CampaignMetric", "AuditLog", "AIAnalysis",
    "CenefaTemplate", "CenefaTemplateV2", "CenefaJob",
    "CenefaConocimiento", "CenefaDestino", "CenefaDestinoBorrado",
    "PlanillaPedido", "RedexpresEstructura", "LocalAsignacion",
    "Watchlist", "WatchlistItem", "WatchlistPrecioHistorial", "WatchlistShare", "Notificacion",
    "CotizacionDolar", "AIUsageLog", "SkuDescripcion", "MeridianChannelSummary", "PasswordResetToken",
    "ConvertidorHeaderAlias", "ConvertidorMapeo", "ConvertidorBancoPreset",
    "FacturacionDocumento", "FacturacionCuenta", "FacturacionMovimiento", "FacturacionCanje",
    "FacturacionProveedorCuenta",
    "RrssValidacion", "RrssValidacionPagina", "RrssValidacionImagen",
    "CalendarioMes",
    "CadenaConFalla", "CadenaConFallaPersona", "ConversacionDePrecios", "FotoDeCadena",
    "CalendarioBarra", "CalendarioPieza", "CalendarioAviso", "CalendarioPosicionesRM", "CalendarioRevision", "CalendarioRevisionMundo",
    "CalendarioTarea",
    "ColocacionPedido", "ColocacionLocal", "ColocacionFoto",
    "CalendarioEntrega", "CalendarioFase", "CalendarioVersion", "CalendarioVersionImagen", "CalendarioVersionZip", "CalendarioMarca",
    "CalendarioVersionArchivo", "CalendarioVeredicto", "CalendarioAprobadoDrive", "CalendarioCarpetaDrive",
    "CalendarioDecision", "CalendarioRevisionIA", "CalendarioComentario", "CalendarioAdjunto",
    "AgendaExterna",
    "VipCarga", "VipCliente", "VipClienteMes", "VipInforme", "VipMesDimension", "AgenteMemoria", "AgenteSenal", "EscuadronEstado", "EscuadronArchivo", "PizarraEscuadron", "PerfilComercial", "VipDetalle", "VipClienteValentina", "VipGestionGuardada", "VipDia", "VipDiaCategoria",
    "PackagingSolicitud", "PackagingEntrega", "PackagingArchivo",
    "Proyecto", "ProyectoEtapa", "ProyectoEtapaTarjeta", "ProyectoHistorial",
    "FichaCadena", "PreferenciaDeAviso",
    "SaludPlataforma", "SaludCorrida",
    "Sugerencia",
    "MiniFerDuena", "MiniFerRecuerdo", "MiniFerBandeja",
]
