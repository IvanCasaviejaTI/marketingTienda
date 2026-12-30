"""Clientes VIP en inglés y portugués: los textos fijos que arma el servidor, con un código (pedido #43, 23/12/2026).

Las reglas («cómo se calcula») y los «Acá va» fijos se escriben en castellano en cada servicio y así los leen
Valentina, el trabajo aparte y los mails: eso no se toca. Para que la pantalla los muestre en el idioma de quien mira,
las rutas GET de Clientes VIP le agregan a cada uno su código (`regla_clave`, `aca_va_clave`, ...) comparando el texto
con CLAVES; la pantalla lo traduce con `clientesVip.servidor.*` de los locales y, si no conoce el código, muestra el
castellano (frontend/lib/clientes-vip/textos.ts). Se compara en la ruta y no en el servicio para que también lo
reciban los resúmenes ya guardados, sin migración. Los textos con meses o números armados en el momento no están: no
son iguales a ninguno de acá y siguen en castellano.

Los textos se importan de su servicio (no se copian): si alguien cambia uno, la prueba de los locales
(tests/test_vip_textos.py) avisa que es.json ya no dice lo mismo.
"""
from __future__ import annotations

from typing import Any

from app.services import clientes_vip_acciones as acciones
from app.services import clientes_vip_alertas as alertas
from app.services import clientes_vip_alertas_reglas as reglas_alertas
from app.services import clientes_vip_documento as documento
from app.services import clientes_vip_efecto as efecto
from app.services import clientes_vip_escenarios as escenarios
from app.services import clientes_vip_etapa5 as etapa5
from app.services import clientes_vip_eventos as eventos
from app.services import clientes_vip_filtro as filtro
from app.services import clientes_vip_otras_cargas as otras
from app.services import clientes_vip_persona as persona
from app.services import clientes_vip_promo as promo
from app.services import clientes_vip_salesforce as salesforce
from app.services import clientes_vip_tienda as tienda
from app.services.vip_etapa6 import loyalty, seleccion
from app.services.vip_resumenes import calculo, dias
from app.services.vip_resumenes import etapa5 as etapa5_resumen

PREFIJO = "clientesVip.servidor."

# Las piezas de la etapa 6 con su nombre en camelCase (el de Salesforce es SIN_CONFIGURAR: va con ese).
_PIEZA = {"persona": "persona", "documentos": "documentos", "tienda": "tienda", "todos": "todos", "regla": "regla",
          "loyalty": "loyalty", "marca_propia": "marcaPropia"}

_TEXTOS: dict[str, str] = {
    # Reglas («cómo se calcula»)
    "reglaSow": etapa5.REGLA_SOW,
    "reglaSowDeAntes": etapa5.REGLA_SOW_DE_ANTES,
    "reglaSinOferta": etapa5.REGLA_SIN_OFERTA,
    "reglaVenta": eventos.REGLA_VENTA,
    "reglaCategoria": eventos.REGLA_CATEGORIA,
    "reglaEfecto": efecto.REGLA,
    "reglaEdad": persona.REGLA_EDAD,
    "reglaTickets": salesforce.REGLA_TICKETS,
    "reglaMarca": salesforce.REGLA_MARCA,
    "reglaPeso": tienda.REGLA_PESO,
    # tienda.peso() manda las dos juntas cuando la venta de la tienda vino con IVA.
    "reglaPesoConIva": tienda.REGLA_PESO + " " + tienda.REGLA_IVA,
    "reglaCaida": seleccion.REGLA_CAIDA,
    "reglaLoyalty": loyalty.REGLA,
    "reglaEstados": etapa5_resumen.REGLA_ESTADOS,
    "reglaMargen": calculo.REGLA_MARGEN,
    # Ecosistema, etapa 4: si cada cliente compró con promoción (la ficha y el resumen).
    "reglaPromo": promo.REGLA,
    "supuestoCaida": seleccion.SUPUESTO,
    # Los dicts `reglas` (Días y canal, Oportunidades, Cierre del año): con_claves les suma `reglas_clave`.
    **{f"alertas.{tipo}": texto for tipo, texto in reglas_alertas.REGLAS.items()},
    "dias.semana": dias.REGLAS["semana"],
    "dias.diaDelMes": dias.REGLAS["dia_del_mes"],
    "dias.canal": dias.REGLAS["canal"],
    "dias.diaria": dias.REGLAS["diaria"],
    "oportunidades.compraDeMenos": etapa5_resumen.REGLAS_OPORTUNIDAD["compra_de_menos"],
    "oportunidades.techo": etapa5_resumen.REGLAS_OPORTUNIDAD["techo"],
    "oportunidades.primeraCompra": etapa5_resumen.REGLAS_OPORTUNIDAD["primera_compra"],
    "oportunidades.puentes": etapa5_resumen.REGLAS_OPORTUNIDAD["puentes"],
    # La de las ofertas viaja como `regla` de /ofertas.
    "oportunidades.ofertas": etapa5_resumen.REGLAS_OPORTUNIDAD["ofertas"],
    "cierre.sinAcciones": escenarios.REGLAS["sin_acciones"],
    "cierre.conAcciones": escenarios.REGLAS["con_acciones"],
    # Avisos fijos
    "aviso.sinFiltrar": dias.SIN_FILTRAR,
    "aviso.sinAcciones": escenarios.SIN_ACCIONES,
    "aviso.noSeComparaIva": tienda.NO_SE_COMPARA_IVA,
    "aviso.pocos": etapa5.POCOS_TEXTO,
    # Textos fijos que antes estaban escritos en línea (tercera vuelta del pedido #43).
    "aviso.grupoVacio": acciones.AVISO_GRUPO_VACIO,
    "aviso.accionesSinMedir": escenarios.AVISO_ACCIONES_SIN_MEDIR,
    "aviso.pocasAcciones": escenarios.AVISO_POCAS_ACCIONES,
    "aviso.cascadaDeLaCategoria": etapa5.AVISO_CASCADA_DE_LA_CATEGORIA,
    "aviso.celdasChicas": etapa5.AVISO_CELDAS_CHICAS,
    "aviso.segmentoMasDe100": etapa5.AVISO_SEGMENTO_MAS_DE_100,
    "aviso.oportunidadesSinArmar": etapa5.AVISO_OPORTUNIDADES_SIN_ARMAR,
    "aviso.clienteMasDe100": etapa5.AVISO_CLIENTE_MAS_DE_100,
    "aviso.entroALaLista": etapa5.AVISO_ENTRO_A_LA_LISTA,
    "aviso.matrizDeTodos": etapa5.AVISO_MATRIZ_DE_TODOS,
    "aviso.cambioLaClave": otras.AVISO_CAMBIO_LA_CLAVE,
    "acaVa.alertasSinCalcular": alertas.SIN_CALCULAR,
    "acaVa.sinSincronizar": otras.ACA_VA_SIN_SINCRONIZAR,
    "reglaMarcaPropia": otras.REGLA_MARCA_PROPIA,
    "aviso.cambioLaClaveSalesforce": salesforce.AVISO_CAMBIO_LA_CLAVE,
    "acaVa.sinMesesEnComun": tienda.ACA_VA_SIN_MESES_EN_COMUN,
    "acaVa.sinCuatroTrimestres": seleccion.ACA_VA_SIN_CUATRO_TRIMESTRES,
    "acaVa.masDeCuatroTrimestres": seleccion.ACA_VA_MAS_DE_CUATRO_TRIMESTRES,
    "acaVa.trimestreIncompleto": seleccion.ACA_VA_TRIMESTRE_INCOMPLETO,
    "acaVa.noEligeANadie": seleccion.ACA_VA_NO_ELIGE_A_NADIE,
    "acaVa.sinVentaEnLaEleccion": seleccion.ACA_VA_SIN_VENTA_EN_LA_ELECCION,
    "acaVa.sinVentaEnElPlacebo": seleccion.ACA_VA_SIN_VENTA_EN_EL_PLACEBO,
    "reglaHoy": seleccion.REGLA_HOY,
    "reglaPanel": calculo.REGLA_PANEL,
    "aviso.margenSinCliente": calculo.AVISO_MARGEN_SIN_CLIENTE,
    # Los avisos de «grupo chico» (cuarta vuelta del pedido #43): llevan GRUPO_CHICO, pero es una constante.
    "aviso.grupoChicoFiltro": filtro.AVISO_GRUPO_CHICO,
    "aviso.grupoChicoLoyalty": otras.AVISO_GRUPO_CHICO,
    "aviso.grupoChicoSalesforce": salesforce.AVISO_GRUPO_CHICO,
    "aviso.grupoChicoMontos": etapa5.GRUPO_CHICO_TEXTO,
    "aviso.grupoChicoPromo": promo.AVISO_GRUPO_CHICO,
    # «Acá va» fijos
    "acaVa.sinSalesforce": salesforce.SIN_CONFIGURAR,
    "acaVa.sinCedula": salesforce.SIN_CEDULA,
    # Otros datos › Cédulas y Salesforce, mientras falta la clave de las cédulas en el servidor.
    "acaVa.sinClaveDeCedulas": documento.ACA_VA_SIN_CLAVE,
    "acaVa.canal": filtro.ACA_VA_CANAL,
    "acaVa.sexoYEdad": filtro.ACA_VA_SEXO_Y_EDAD,
    "acaVa.rearmandoPersona": filtro.REARMANDO_PERSONA,
    "acaVa.tienda": tienda.ACA_VA_TIENDA,
    "acaVa.regla": seleccion.ACA_VA_REGLA,
    "acaVa.sinVip": seleccion.SIN_VIP,
    "acaVa.sinComprasEnLaBase": loyalty.SIN_COMPRAS_EN_LA_BASE,
    "acaVa.loyaltySinVip": loyalty.SIN_VIP_EN_LA_CARGA,
    "acaVa.promo": promo.ACA_VA,
    **{f"acaVa.pieza.{nombre}": otras.aca_va(pieza) for pieza, nombre in _PIEZA.items()},
}

# Texto en castellano → código.
CLAVES: dict[str, str] = {texto: PREFIJO + codigo for codigo, texto in _TEXTOS.items()}

# Los campos que pueden traer uno de esos textos: `regla`, `aca_va`, `aviso`, `supuesto`, los `regla_*` (regla_valor,
# regla_marca, regla_tickets, regla_categoria) y los `aviso_*` (aviso_pocos). Un dict `reglas` ({"semana": texto, ...}) suma `reglas_clave` con el
# código de cada entrada que se conoce ({"semana": código}).
_CAMPOS = ("regla", "aca_va", "aviso", "supuesto")


def _es_campo(campo: Any) -> bool:
    return isinstance(campo, str) and not campo.endswith("_clave") and (
        campo in _CAMPOS or campo.startswith(("regla_", "aviso_")))


def con_claves(obj: Any) -> Any:
    """Le agrega `<campo>_clave` a cada `regla`, `aca_va`, `aviso`, `supuesto`, `regla_*` o `aviso_*` que sea un texto
    de CLAVES, y `reglas_clave` a un dict `reglas`, en dicts y listas anidados. Lo demás queda igual. Devuelve una copia (no cambia
    lo que vino, que puede estar en un caché)."""
    if isinstance(obj, dict):
        salida = {k: con_claves(v) for k, v in obj.items()}
        for k, v in obj.items():
            if _es_campo(k) and isinstance(v, str) and v in CLAVES:
                salida[f"{k}_clave"] = CLAVES[v]
            elif k == "reglas" and isinstance(v, dict):
                codigos = {n: CLAVES[x] for n, x in v.items() if isinstance(x, str) and x in CLAVES}
                if codigos:
                    salida["reglas_clave"] = codigos
        return salida
    if isinstance(obj, list):
        return [con_claves(x) for x in obj]
    return obj
