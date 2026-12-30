"""Valentina en Clientes VIP (Ivan, 15/12/2026: «siento que debería manejar Valentina lo que es el
informe VIP, acá no sé por qué está Don Tino»).

El chat de la pantalla de Clientes VIP. Valentina escribe el informe del mes en su rutina (con la
cuenta de Claude de Ivan, skill clientes-vip-analisis); acá, con la API, contesta sobre ese informe
y los datos, con su memoria de Clientes VIP (agente_memoria, ámbito clientes_vip: lo mismo que lee
en su rutina) y herramientas de solo lectura. Y filtra la lista de la pantalla («mostrame los que
están en riesgo en Carrasco», «los de enero de 2026»): la respuesta trae el filtro y la pantalla lo
pone, el mes también (pedido #7 de la pizarra, 15/12/2026).

Es confidencial: solo con `clientes_vip.view` (la ruta), cada ficha que mira queda anotada como
las de la pantalla y nada sale de acá (ni mails ni nombres de otros lados).

Etapa 3 (21/12/2026): el filtro que deja tiene también las dimensiones del filtro general (sucursal
principal, canal, estado, quintil de gasto y tipo) y la pantalla lo pone en todo el tablero. Y
contesta cómo viene un grupo («¿cómo vienen los de Ecommerce del quintil más alto?») con
`como_viene_un_grupo`: solo totales y porcentajes, nunca un cliente; con menos de 10, solo cuántos son.
Lo de «nunca datos de un cliente» de un grupo lo cumplen las herramientas, no solo la consigna: con el
filtro general, `buscar_clientes` devuelve cuántos son y no las filas de cada uno (revisión del
22/12/2026).

Etapa 6 (22/12/2026, tarjeta #14): el filtro general suma sexo y tramo de edad (si Fidelidad ya los cargó; si no, la
herramienta devuelve el «Acá va») y como_viene_un_grupo trae su reparto. Nada de la etapa 6 de un cliente en el chat:
ficha_cliente no suma nada y buscar_clientes saca el sexo y el tramo de edad del perfil de cada fila (`sin_persona`).

Etapa 6, parte 3 (#16): `loyalty_y_salesforce` contesta los totales de Loyalty (puntos, canjes, canje y permanencia) y
el cruce de solo lectura con Salesforce: solo conteos.

Etapa 6, parte 2 (#15): `tienda_y_seleccion` contesta el peso de los VIP en la venta de la tienda, quiénes serían VIP
hoy y el control de la caída: solo totales, nunca la lista.

Alertas (30/12/2026): `alertas` contesta los totales y ficha_cliente suma el motivo de las de un cliente (lo mismo que ve
la persona en la pantalla). Su probabilidad de abandono sigue siendo suya, en su análisis, y no en la pantalla.

Etapa 4 (22/12/2026): contesta «¿cómo rindió la acción X?» con `acciones_y_resultados` (las acciones de
Fidelidad con su grupo de control y su resultado): solo totales, y sin montos si un lado tiene menos de 10.

Etapa 5 (22/12/2026): contesta sobre los días de la semana, el margen, las oportunidades, las ofertas, los escenarios
del cierre del año y los estados mes a mes con `etapa5` (clientes_vip_etapa5.resumen_para_valentina): solo totales,
nunca un cliente, y con un grupo de menos de 10, solo cuántos son (lo cumple la herramienta, no solo la consigna).

Ecosistema, etapa 3 (30/12/2026, pizarra #59): contesta «¿por qué bajó Frescos?» o «¿sirvió la promo X?» con
`acciones_del_mes`: las acciones del mes cruzadas con la venta VIP, en las frases ya armadas de ecosistema_frases (cada
una con su número y de dónde sale), con lo que ve quien le escribe. Las mismas que muestra «¿Qué lo explica?».

El cliente de la API sale de `ia_cliente.cliente_anthropic()`, como el de Don Tino: así el entorno de
pruebas (scripts/servidor_ia_simulada.py y servidor_de_pruebas.py) lo simula y no sale a la API real
con la clave de mentira.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable

from sqlalchemy import select

from app.core.config import settings
from app.models.clientes_vip import VipCliente, VipClienteMes, VipClienteValentina
from app.services import agentes, escuadron, ia_cliente
from app.services import clientes_vip as vip
from app.services import clientes_vip_alertas as alertas_vip
from app.services import clientes_vip_filtro as filtro_vip
from app.services.ai_usage_service import log_ai_usage
from app.services.tino_personas import REGLA_DE_SOPORTE

logger = logging.getLogger(__name__)

FEATURE = "clientes_vip_valentina"
MAX_VUELTAS = 4
MAX_FILAS = 15
MAX_INFORME_CHARS = 6000
MAX_RESPUESTA_TOKENS = 900
ORDENES = vip.ORDENES_LISTA
fila_cliente = vip.fila_cliente

_MES = {"type": "string", "description": (
    "Un mes cargado, AAAA-MM (por ejemplo 2026-01 para «enero 2026»): solo los clientes que compraron ese mes, "
    "con lo que compraron ese mes. Sin mes: todos, con sus últimos 12 meses."
)}


def mes_valido(texto, meses: list[str] | None = None) -> str | None:
    """El mes que pide, si es un mes (AAAA-MM) y, si se sabe cuáles hay, uno de los cargados. Pura."""
    texto = str(texto or "").strip()
    try:
        vip.mes_de(texto)
    except ValueError:
        return None
    return texto if meses is None or texto in meses else None


def _de_la_lista(valor, valores: dict) -> str | None:
    """El valor corto de una lista cerrada (en_riesgo, ecommerce, frescos), o None si no está."""
    if valor is None or str(valor).strip() == "":
        return None
    corto = filtro_vip._slug(str(valor))
    return corto if corto in valores else None


def _quintil(valor) -> int | None:
    """1 a 5, o 0 (los que no compraron en 12 meses). isdecimal y no isdigit: «²» pasa isdigit y rompe int()."""
    texto = str(valor if valor is not None else "").strip().upper().removeprefix("Q")
    return int(texto) if texto.isdecimal() and int(texto) in filtro_vip.QUINTILES else None


# Lo de la persona (etapa 6) de un cliente no va al chat: ni a la API del modelo ni a la respuesta.
CAMPOS_DE_PERSONA = ("sexo", "edad")


def sin_persona(filas: list[dict]) -> list[dict]:
    """Las filas de la lista de clientes sin el sexo ni el tramo de edad del perfil de cada una. Pura."""
    salida = []
    for f in filas:
        perfil = f.get("perfil")
        if isinstance(perfil, dict) and any(k in perfil for k in CAMPOS_DE_PERSONA):
            f = {**f, "perfil": {k: v for k, v in perfil.items() if k not in CAMPOS_DE_PERSONA}}
        salida.append(f)
    return salida


def filtro_valido(entrada: dict, meses: list[str] | None = None) -> dict:
    """Lo que Valentina pide poner en la pantalla, limpio: una búsqueda corta, un orden de los que hay, un mes
    cargado (o ninguno: todos los meses) y el filtro general (etapa 3) con valores de las listas cerradas: sucursal
    principal, canal (salon o ecommerce), estado, quintil (1 a 5: 5 es el 20% que más gasta), tipo y (etapa 6) sexo y
    tramo de edad. Lo que no existe queda afuera. `segmento` es el estado (lo de antes: así la pantalla de antes lo
    sigue poniendo). Pura."""
    estado = _de_la_lista(entrada.get("estado") or entrada.get("segmento"), filtro_vip.ESTADOS)
    buscar = " ".join(str(entrada.get("buscar") or "").split())[:40]
    orden = entrada.get("orden") if entrada.get("orden") in ORDENES else "alerta"
    sucursal = " ".join(str(entrada.get("sucursal") or "").split())[:filtro_vip.MAX_SUCURSAL] or None
    return {"segmento": filtro_vip.ESTADOS[estado] if estado else None, "buscar": buscar, "orden": orden,
            "mes": mes_valido(entrada.get("mes"), meses), "sucursal": sucursal,
            "canal": _de_la_lista(entrada.get("canal"), filtro_vip.CANALES), "estado": estado,
            "quintil": _quintil(entrada.get("quintil")), "tipo": _de_la_lista(entrada.get("tipo"), filtro_vip.TIPOS),
            "sexo": _de_la_lista(entrada.get("sexo"), filtro_vip.SEXOS),
            "edad": _de_la_lista(entrada.get("edad"), filtro_vip.EDADES)}


def filtro_general(pedido: dict) -> filtro_vip.Filtro:
    """El filtro general de lo que pidió Valentina (ya limpio con filtro_valido)."""
    return filtro_vip.leer_filtro({d: pedido.get(d) for d in filtro_vip.DIMENSIONES if pedido.get(d) is not None})


# El filtro general (etapa 3), igual en las tres herramientas que filtran.
_DIMENSIONES = {
    "sucursal": {"type": "string", "description": "Sucursal principal (la de más venta en 12 meses), como se llama"},
    "canal": {"type": "string", "enum": list(filtro_vip.CANALES),
              "description": "Canal principal: ecommerce (más de la mitad online) o salon"},
    "estado": {"type": "string", "enum": list(vip.SEGMENTOS),
               "description": "El estado del cliente en el mes (Creciendo, Estable, Nuevo, Bajando, En riesgo, Perdido)"},
    "quintil": {"type": "integer", "minimum": 0, "maximum": 5,
                "description": "Quintil de gasto de 12 meses: 5 es el 20% que más gasta («el quintil más alto»), 1 el "
                               "que menos; 0, los que no compraron en esos 12 meses"},
    "tipo": {"type": "string", "enum": list(filtro_vip.TIPOS.values()), "description": "Tipo de cliente por lo que compra"},
    "sexo": {"type": "string", "enum": list(filtro_vip.SEXOS),
             "description": "Sexo (lo sube Fidelidad; si todavía no está, la herramienta lo dice)"},
    "edad": {"type": "string", "enum": list(filtro_vip.EDADES),
             "description": "Tramo de edad (la que cumple en el año del mes: puede errar en 1 año en el borde)"},
}

HERRAMIENTAS = [
    {
        "name": "buscar_clientes",
        "description": (
            "Busca clientes VIP con el mismo filtro que la lista de la pantalla y devuelve cuántos hay en total "
            f"y, si la búsqueda es por texto (sucursal, categoría o número), los primeros (hasta {MAX_FILAS}) con sus "
            "números. Con el filtro general (sucursal principal, canal, estado, quintil o tipo) es un grupo: devuelve "
            "solo cuántos son; para cómo viene, como_viene_un_grupo, y para que la persona los vea, "
            "mostrar_en_la_lista. Para preguntas como «cuántos están en riesgo» o «los clientes de bebidas»."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **_DIMENSIONES,
                "texto": {"type": "string", "description": "Sucursal, categoría o número de cliente"},
                "orden": {"type": "string", "enum": list(ORDENES),
                          "description": "Con mes, «venta» es lo que compraron ese mes"},
                "mes": _MES,
                "limite": {"type": "integer", "minimum": 1, "maximum": MAX_FILAS},
            },
        },
    },
    {
        "name": "ficha_cliente",
        "description": "La ficha de un cliente: sus números, tu análisis de ese cliente y sus últimos meses.",
        "input_schema": {
            "type": "object",
            "properties": {"id_cliente": {"type": "integer"}},
            "required": ["id_cliente"],
        },
    },
    {
        "name": "mostrar_en_la_lista",
        "description": (
            "Pone ese filtro en la pantalla, para que la persona los vea (y los baje si quiere). Usala cuando te "
            "pidan ver, mostrar, filtrar u ordenar clientes. Solo lo que existe: el filtro general (sucursal "
            "principal, canal, estado, quintil de gasto y tipo: filtra todo el tablero a la vez, la lista, los "
            "números y los gráficos), una búsqueda por sucursal, categoría o número, un orden y un mes. El mes "
            "también cambia los números de arriba de la pantalla a los de ese mes. Sin mes, la pantalla vuelve a "
            "mostrar todos los meses."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                **_DIMENSIONES,
                "buscar": {"type": "string", "description": "Sucursal, categoría o número de cliente"},
                "orden": {"type": "string", "enum": list(ORDENES),
                          "description": "alerta (por defecto: los que están en alerta, el que más plata deja de gastar "
                                         "primero), venta (12 meses; con mes, lo de ese mes), esperada, "
                                         "caida (lo que más cayó), cliente"},
                "mes": _MES,
            },
        },
    },
    {
        "name": "como_viene_un_grupo",
        "description": (
            "Cómo viene un grupo de clientes VIP («los de Ecommerce del quintil más alto», «los En riesgo de "
            "Carrasco»): venta, clientes que compraron, frecuencia, ticket y riesgo contra los mismos clientes un año "
            "antes, cómo se reparte (sucursal, canal, quintil, tipo) y las predicciones del grupo. Devuelve solo "
            "totales y porcentajes (nunca un cliente); con menos de 10 clientes, solo cuántos son. También pone ese grupo "
            "en la pantalla."
        ),
        "input_schema": {"type": "object", "properties": {**_DIMENSIONES, "mes": _MES}},
    },
    {
        "name": "etapa5",
        "description": (
            "Lo de la etapa 5 de Clientes VIP, en totales. `que`: dias (la venta por día de la semana, por día del mes y "
            "por canal, y los eventos del Calendario sobre la venta diaria), margen (cuánto de la variación del margen "
            "es precio, costo, volumen y mezcla), oportunidades (cuánto compran de menos contra sus parecidos, el techo "
            "estimado, cuánto gastan afuera si hay dato, la primera compra en una categoría y los productos puente), "
            "ofertas (la próxima mejor oferta: qué categoría o producto ofrecer, a cuántos, con qué confianza medida, "
            "cuánto sumarían por mes si la compran y cuánto se espera que compren sin ofrecerles nada, que NO es lo que "
            "suma ofrecerla; no es una promoción), escenarios (el cierre del año con y sin las acciones) o estados (de "
            "qué estado a qué estado pasan los clientes y lo que se espera del mes que viene). Con el filtro general "
            "(oportunidades, ofertas y estados; días, margen y escenarios son de todos). Solo totales, nunca un "
            "cliente; un grupo o una parte de un grupo (un estado, una categoría, un segmento) con menos de 10 "
            "clientes va sin montos, solo cuántos son. Lo estimado es una estimación: decilo."
        ),
        "input_schema": {"type": "object", "properties": {
            "que": {"type": "string", "enum": ["dias", "margen", "oportunidades", "ofertas", "escenarios", "estados"]},
            **_DIMENSIONES, "mes": _MES}, "required": ["que"]},
    },
    {
        "name": "acciones_y_resultados",
        "description": (
            "Las acciones que registró Fidelidad (un mail, un cupón, una llamada… a un grupo, con su grupo de control) "
            "y cómo rindió cada una: la venta por cliente por mes de los que recibieron contra el control, con su "
            "rango del 95% (una estimación), si el grupo era chico para ver un efecto, la frecuencia, si siguieron "
            "comprando y el riesgo; o en qué está la que todavía no se midió. Y lo que rindieron todas juntas. Solo "
            "totales (nunca un cliente); sin montos si un lado tiene menos de 10. Hasta 10 acciones: con buscar, las "
            "que tienen eso en el nombre o en el grupo. Para «¿cómo rindió la acción X?»."
        ),
        "input_schema": {"type": "object", "properties": {
            "buscar": {"type": "string", "description": "Parte del nombre de la acción o del grupo"}}},
    },
    {
        "name": "tienda_y_seleccion",
        "description": (
            "El peso de los clientes VIP en la venta de toda la tienda (por mes, categoría y sucursal, con la variación "
            "en puntos), quiénes serían VIP hoy con la misma regla (cuántos seguirían, saldrían y entrarían) y el "
            "control de la caída: cuánto de lo que cayó la venta VIP es la tendencia de la tienda, cuánto es haberlos "
            "elegido en su mejor año (regresión a la media) y cuánto es pérdida real, con su rango (una estimación). "
            "Solo totales. Si falta un dato, dice qué falta y quién lo pasa."
        ),
        "input_schema": {"type": "object", "properties": {"mes": _MES}},
    },
    {
        "name": "alertas",
        "description": (
            "Las alertas de los clientes VIP, cada uno contra su propia historia: cuántos hay en cada una (pausa rara, mucho "
            "menos que el mismo mes del año anterior, viene menos días, se le cayó una categoría) y cuánta plata por mes "
            "dejan de gastar (estimación), quiénes entraron, salieron y volvieron contra el mes anterior, las categorías y "
            "sucursales que más pierden, y qué tan bien anduvo cada alerta con los meses que ya pasaron (`prueba`). Solo "
            "totales."
        ),
        "input_schema": {"type": "object", "properties": {"mes": _MES}},
    },
    {
        "name": "loyalty_y_salesforce",
        "description": (
            "Loyalty de los clientes VIP: puntos ganados y canjeados y canjes por mes, qué parte de los VIP activos "
            "canjeó, y si los que canjean siguen comprando más que los que no (una asociación, no un efecto: con su "
            "rango, por quintil de gasto); y el cruce de solo lectura con Salesforce: cuántos socios VIP hay, cuántos "
            "cruzan, por qué campo, cuántos de los nuestros tienen la marca VIP y qué parte de la venta está en sus "
            "tickets. Solo totales. Si falta un dato, dice qué falta y quién lo pasa."
        ),
        "input_schema": {"type": "object", "properties": {}},
    },
    {
        "name": "acciones_del_mes",
        "description": (
            "Qué acciones hubo en un mes (las del Calendario, las de Clientes VIP y las campañas de la competencia que ve "
            "quien te escribe) y qué movió la venta VIP: frases ya armadas, cada una con su número y de dónde sale. Las "
            "secciones que más subieron o bajaron contra el mismo mes del año anterior con la acción que coincidió, las "
            "acciones que movieron la venta (o contra su grupo de control), la acción del año anterior que este año no se "
            "repitió y las que no se notan. Es una aproximación: se cruza por sección y por mes, no por compra. Para «¿por "
            "qué bajó Frescos?», «¿sirvió la promo X?», «¿qué acciones hubo en noviembre?». Solo totales."
        ),
        "input_schema": {"type": "object", "properties": {
            "mes": {"type": "string", "description": "Un mes cargado, AAAA-MM. Sin mes, el último cargado."}}},
    },
]


def sistema(tablero: dict, notas: list[dict]) -> str:
    """Quién es y lo que sabe de entrada: la persona de Valentina, el resumen del tablero, su último
    informe y su memoria de Clientes VIP. Pura."""
    i = escuadron.POR_CLAVE["valentina"]
    partes = [
        f"Sos {i.nombre}, {i.oficio} del Escuadrón Lechuza de Core Tienda (Tienda Inglesa). {i.como_es}",
        "Acá, en Clientes VIP, contestás sobre tu informe del mes y los datos de los clientes VIP. Lo de fondo "
        "(el análisis, las predicciones, el informe) lo hacés en tu rutina; acá respondés al instante. Es "
        "confidencial: quien te escribe tiene acceso, pero no saques nada de esta pantalla (ni mails ni nombres "
        "de otros lados). Para datos puntuales usá las herramientas: nunca inventes un número. Decí cuánta "
        "confianza tiene lo que afirmás. Si te preguntan quién está en alerta (o «en riesgo»), por qué o "
        "cuántos, usá alertas (los totales) o ficha_cliente (uno): cada cliente se compara con su propia historia y hay "
        "cuatro motivos (una pausa más larga que las suyas, mucho menos que el mismo mes del año anterior, viene menos "
        "días, se le cayó una categoría). Estar en alerta no lo saca de VIP: VIP son los que más gastaron en el último año. "
        "Tu probabilidad de abandono es otra cosa, tuya: si la nombrás, decí que es tu estimación. Si te piden ver o filtrar clientes, usá mostrar_en_la_lista y contá "
        "qué dejaste a la vista. Si te preguntan cómo viene un grupo (por canal, quintil de gasto, estado, "
        "sucursal principal o tipo), usá como_viene_un_grupo: de un grupo contestás con totales y porcentajes, sin "
        "nombrar ni dar el número de ningún cliente ni datos de uno solo; si el grupo es chico (menos de 10), solo "
        "cuántos son. «El quintil más alto» es el 5 (el 20% que más gasta). Sexo y tramo de edad se filtran como los otros "
        "cortes si Fidelidad ya los subió (si no, la herramienta te dice qué falta y quién lo pasa); la edad sale del año "
        "de nacimiento y puede errar en 1 año en el borde de un tramo. Si te preguntan cuánto pesan los VIP en la venta de "
        "la tienda, quiénes serían VIP hoy o por qué cayó la venta VIP, usá tienda_y_seleccion: la caída se reparte en "
        "tendencia de la tienda, regresión a la media (haberlos elegido en su mejor año) y pérdida real, y las dos "
        "últimas son una estimación con su rango y su supuesto. Si te preguntan por Loyalty (puntos, canjes) o por el cruce "
        "con Salesforce, usá loyalty_y_salesforce: que los que canjean sigan comprando más es una asociación, no un "
        "efecto. Si te preguntan cómo rindió una acción («¿cómo rindió la acción X?»), usá acciones_y_resultados "
        "(aunque el nombre de la acción diga una categoría, un canal o un grupo: no es como_viene_un_grupo y no le "
        "cambies el filtro a la pantalla) y "
        "contá el resultado de la venta con su rango, que es una estimación y, si el grupo era chico, que solo se "
        "vería un efecto grande; nunca datos de un cliente. Para el día de la semana, el margen (precio, costo, volumen "
        "y mezcla), lo que compran de menos, el techo, la primera compra, los puentes, qué ofrecerle a un grupo, el "
        "cierre del año con y sin acciones o los estados mes a mes, usá etapa5 (solo totales; lo que es una estimación, "
        "decilo; nada de promociones). Si te preguntan qué acciones hubo en un mes, por qué subió o bajó una sección o si "
        "sirvió una promo o una acción de la competencia, usá acciones_del_mes y contestá con sus frases: cada una con su "
        "número y de dónde sale, sin sumarle causas que no estén ahí (es una aproximación por sección y por mes). "
        "Contestá corto, en castellano rioplatense.",
        agentes.TONO,
        REGLA_DE_SOPORTE,
    ]
    if tablero.get("ultimo_mes"):
        segs = "; ".join(f"{s.get('segmento')}: {s.get('clientes')} clientes" for s in tablero.get("segmentos") or [])
        resumen = [f"DATOS CARGADOS: hasta {tablero['ultimo_mes']}, {tablero.get('clientes', 0)} clientes VIP.",
                   f"Por segmento: {segs}." if segs else ""]
        meses = [m.get("mes") for m in tablero.get("meses") or [] if m.get("mes")]
        if meses:
            resumen.append(f"MESES CARGADOS: de {meses[0]} a {meses[-1]}. Si te piden un mes («enero», «el mes "
                           "pasado»), pasalo como mes (AAAA-MM) en buscar_clientes y en mostrar_en_la_lista: la "
                           "pantalla se pone en ese mes, lista y números de arriba.")
        pred = tablero.get("prediccion_valentina") or tablero.get("prediccion")
        if pred:
            resumen.append(f"Predicción del mes que viene: {json.dumps(pred, ensure_ascii=False, default=str)[:600]}")
        partes.append("\n".join(x for x in resumen if x))
    else:
        partes.append("Todavía no hay datos cargados de Clientes VIP.")
    informe = (tablero.get("informe") or {}).get("analisis") or ""
    if informe:
        partes.append(f"TU ÚLTIMO INFORME ({(tablero.get('informe') or {}).get('mes')}):\n{informe[:MAX_INFORME_CHARS]}")
    utiles = [n for n in notas if n.get("activo", True) and not str(n.get("tema", "")).startswith("_")]
    if utiles:
        partes.append("LO QUE APRENDISTE DE CLIENTES VIP (tu memoria):\n" + "\n".join(
            f"- {n['tema']}: {' '.join(str(n['texto']).split())}" for n in utiles[:30]))
    return "\n\n".join(partes)


async def _en_orden(db, orden: str) -> list[int] | None:
    """Los clientes en alerta, el de más plata primero, si la lista va en ese orden (y ya está calculado)."""
    if orden != "alerta":
        return None
    try:
        return (await alertas_vip.ids_de(db, "todas"))[1]
    except alertas_vip.NoHay:
        return None


def _totales_para_el_chat(x: dict) -> dict:
    """Los totales de las alertas, sin lo que ya sabe por su consigna (los nombres, las reglas) y con lo que más pesa: antes
    se cortaba a 12.000 letras y se perdían las sucursales y la prueba hacia atrás. Pura."""
    if x.get("aca_va"):
        return {"aca_va": x["aca_va"]}
    return {"mes": x["mes"], "ultimo": x["ultimo"], "mes_abierto": x["mes_abierto"], "totales": x["totales"],
            "mes_a_mes": [{"mes": m["mes"], **m["alerta"]} for m in x["historia"] or []],
            "categorias_que_mas_pierden": (x["categorias"] or [])[:10], "sucursales_que_mas_pierden": (x["sucursales"] or [])[:10],
            "prueba_hacia_atras": x["prueba"], "que_es_la_plata": x["que_es_la_plata"], "aviso": x["no_es_dejar_de_ser_vip"],
            "nombres": x["nombres"]}


def _alertas_para_el_chat(x: dict) -> dict:
    """Lo de las alertas de un cliente que sirve para contestar. Pura."""
    if x.get("aca_va"):
        return {"aca_va": x["aca_va"]}
    return {"mes": x["mes"], "estado": x["nombre_estado"], "motivos": [a["motivo"] for a in x["alertas"]],
            "que_hacer": [a["que_hacer"] for a in x["alertas"]], "deja_de_gastar_por_mes": x["plata"], "desde": x["desde"],
            "categorias_que_bajaron": [c for c in x["categorias"] if c["que"] in ("dejo", "bajo")][:8],
            "dejo_de_comprar": x["dejo_de_comprar"][:8], "puesto_por_gasto": x["puesto"]}


async def _herramienta(db, nombre: str, entrada: dict, anotar: Callable[[str, str], Awaitable[None]],
                       filtro: dict, usuario=None, meses: list[str] | None = None) -> str:
    if nombre == agentes.HERRAMIENTA_PEDIR_CAMBIO["name"]:
        return await agentes.pedir_cambio(db, "valentina", usuario, entrada, "/clientes-vip")
    if nombre == "buscar_clientes":
        pedido = filtro_valido({**entrada, "buscar": entrada.get("texto")}, meses)
        if entrada.get("mes") and not pedido["mes"]:
            return json.dumps({"error": f"Ese mes no está cargado. Hay de {meses[0]} a {meses[-1]}."
                               if meses else "Ese mes no está cargado."}, ensure_ascii=False)
        limite = max(1, min(int(entrada.get("limite") or 10), MAX_FILAS))
        mes = vip.mes_de(pedido["mes"]) if pedido["mes"] else None
        ids, perfil, sobre = None, None, None
        general = filtro_general(pedido)
        if not general.vacio():
            try:
                mes_g, _ultimo, perfil, pos = await filtro_vip.grupo(db, mes, general)
            except (filtro_vip.FiltroInvalido, filtro_vip.SinPerfil, ValueError) as exc:
                return json.dumps({"error": getattr(exc, "mensaje", None) or str(exc)}, ensure_ascii=False)
            ids = [perfil.ids[i] for i in pos]
            sobre = filtro_vip.sobre_cuantos(len(ids), len(perfil), mes_g)
        lista = await vip.lista_de_clientes(db, texto=pedido["buscar"], orden=pedido["orden"], mes=mes,
                                            por_pagina=limite, ids=ids, perfil=perfil, traer_perfil=True,
                                            en_orden=await _en_orden(db, pedido["orden"]))
        if ids is not None:
            # Un grupo: cuántos son, nunca las filas de cada uno (la regla no depende solo de la consigna).
            return json.dumps({"total": lista["total"], "mes": pedido["mes"], "sobre": sobre, "clientes": [],
                               "nota": ("Es un grupo: de un grupo no se dan datos de sus clientes. Para cómo viene, "
                                        "usá como_viene_un_grupo; para que la persona los vea en la pantalla, "
                                        "mostrar_en_la_lista.")},
                              ensure_ascii=False, default=str)
        # El sexo y el tramo de edad de cada cliente no van al chat (sí en la pantalla, a quien tiene el permiso).
        return json.dumps({"total": lista["total"], "mes": pedido["mes"], "sobre": sobre,
                           "clientes": sin_persona(lista["filas"])}, ensure_ascii=False, default=str)
    if nombre == "ficha_cliente":
        id_cliente = int(entrada.get("id_cliente") or 0)
        await anotar("clientes_vip.valentina.ficha", str(id_cliente))
        c = await db.get(VipCliente, id_cliente)
        if c is None:
            return json.dumps({"error": "Ese cliente no está en los datos cargados."}, ensure_ascii=False)
        suya = await db.get(VipClienteValentina, id_cliente)
        meses = (await db.execute(
            select(VipClienteMes).where(VipClienteMes.id_cliente == id_cliente)
            .order_by(VipClienteMes.mes.desc()).limit(6)
        )).scalars().all()
        return json.dumps({
            "cliente": fila_cliente(c),
            # Lo mismo que ve la persona en la ficha: su estado, el motivo de cada alerta y lo que dejó de llevar.
            "alertas": _alertas_para_el_chat(await alertas_vip.de_un_cliente(db, id_cliente)),
            "tu_analisis": ({"riesgo_abandono": suya.riesgo_abandono, "proxima_categoria": suya.proxima_categoria,
                             "potencial_mensual": suya.potencial_mensual, "accion": suya.accion}
                            if suya else None),
            "ultimos_meses": [{"mes": m.mes.strftime("%Y-%m"), "venta": m.venta, "tickets": m.tickets} for m in meses],
        }, ensure_ascii=False, default=str)
    if nombre == "como_viene_un_grupo":
        pedido = filtro_valido(entrada, meses)
        if entrada.get("mes") and not pedido["mes"]:
            return json.dumps({"error": f"Ese mes no está cargado. Hay de {meses[0]} a {meses[-1]}."
                               if meses else "Ese mes no está cargado."}, ensure_ascii=False)
        general = filtro_general(pedido)
        try:
            datos = await filtro_vip.como_viene(db, vip.mes_de(pedido["mes"]) if pedido["mes"] else None, general)
        except (filtro_vip.FiltroInvalido, filtro_vip.SinPerfil, ValueError) as exc:
            return json.dumps({"error": getattr(exc, "mensaje", None) or str(exc)}, ensure_ascii=False)
        await anotar("clientes_vip.valentina.grupo", general.clave()[:60] or "todos")
        filtro.clear()
        filtro.update({**pedido, "buscar": "", "orden": pedido["orden"]})
        return json.dumps(datos, ensure_ascii=False, default=str)
    if nombre == "acciones_y_resultados":
        # Etapa 4: solo totales y sin montos con menos de 10 de un lado (lo cumple la herramienta, no solo la consigna).
        from app.services import clientes_vip_acciones  # noqa: PLC0415

        buscar = " ".join(str(entrada.get("buscar") or "").split())[:80] or None
        datos = await clientes_vip_acciones.resumen_para_valentina(db, buscar)
        await anotar("clientes_vip.valentina.acciones", (buscar or "todas")[:60])
        return json.dumps(datos, ensure_ascii=False, default=str)
    if nombre == "etapa5":
        # Etapa 5: solo totales y, con un grupo de menos de 10, solo cuántos son (lo cumple la herramienta).
        from app.services import clientes_vip_etapa5 as e5  # noqa: PLC0415

        que = str(entrada.get("que") or "")
        if que not in e5.SECCIONES:
            return json.dumps({"error": "que va dias, margen, oportunidades, ofertas, escenarios o estados"},
                              ensure_ascii=False)
        pedido = filtro_valido(entrada, meses)
        if entrada.get("mes") and not pedido["mes"]:
            return json.dumps({"error": f"Ese mes no está cargado. Hay de {meses[0]} a {meses[-1]}."
                               if meses else "Ese mes no está cargado."}, ensure_ascii=False)
        if not await e5.hay_tablas(db):
            return json.dumps({"error": e5.PREPARANDO}, ensure_ascii=False)
        general = filtro_general(pedido)
        datos = await e5.resumen_para_valentina(db, vip.mes_de(pedido["mes"]) if pedido["mes"] else None, general, (que,))
        await anotar("clientes_vip.valentina.etapa5", f"{que}:{general.clave() or 'todos'}"[:60])
        return json.dumps(datos["secciones"][que], ensure_ascii=False, default=str)[:12000]
    if nombre == "alertas":
        datos = await alertas_vip.resumen(db, mes_valido(entrada.get("mes"), meses))
        await anotar("clientes_vip.valentina.alertas", str(entrada.get("mes") or "ultimo")[:20])
        return json.dumps(_totales_para_el_chat(datos), ensure_ascii=False, default=str)
    if nombre == "loyalty_y_salesforce":
        datos = await loyalty_y_salesforce(db)
        await anotar("clientes_vip.valentina.loyalty", "totales")
        return json.dumps(datos, ensure_ascii=False, default=str)
    if nombre == "acciones_del_mes":
        return await acciones_del_mes(db, entrada, anotar, usuario, meses)
    if nombre == "tienda_y_seleccion":
        datos = await tienda_y_seleccion(db, entrada.get("mes"))
        await anotar("clientes_vip.valentina.tienda", str(entrada.get("mes") or "ultimo")[:20])
        return json.dumps(datos, ensure_ascii=False, default=str)
    if nombre == "mostrar_en_la_lista":
        filtro.clear()
        filtro.update(filtro_valido(entrada, meses))
        general = filtro_general(filtro)
        # El mes, antes que nada: si no está cargado, lo dice (también con el filtro general; antes contestaba
        # «Listo» con el grupo del último mes y el modelo podía decir que dejó el mes pedido).
        sin_ese_mes = ""
        if entrada.get("mes") and not filtro["mes"]:
            sin_ese_mes = (f"Ese mes no está cargado (hay de {meses[0]} a {meses[-1]}): dejé la lista con todos los "
                           "meses." if meses else "Ese mes no está cargado: dejé la lista con todos los meses.")
        if not general.vacio():
            try:
                mes_g, _ultimo, perfil, pos = await filtro_vip.grupo(
                    db, vip.mes_de(filtro["mes"]) if filtro["mes"] else None, general)
            except (filtro_vip.FiltroInvalido, filtro_vip.SinPerfil, ValueError) as exc:
                for d in filtro_vip.DIMENSIONES:
                    filtro[d] = None
                filtro["segmento"] = None
                return (f"{sin_ese_mes} No pude poner el filtro general ({getattr(exc, 'mensaje', None) or exc}): "
                        "dejé la lista sin ese filtro.").strip()
            # «Sobre N de M, como estaban en <mes>»: el mes del grupo (el pedido o, sin mes, el último cargado).
            texto = filtro_vip.sobre_cuantos(len(pos), len(perfil), mes_g)
            listo = f"Listo: la pantalla ya muestra {filtro_vip.texto(general, perfil.sucursales)} ({texto})."
            return f"{sin_ese_mes} {listo}".strip()
        if sin_ese_mes:
            return sin_ese_mes
        if filtro["mes"]:
            return f"Listo: la pantalla ya está en {filtro['mes']} (la lista y los números de arriba)."
        return "Listo: la lista de la pantalla ya muestra eso."
    return json.dumps({"error": f"Herramienta desconocida: {nombre}"})


def cruce_para_el_chat(datos: dict) -> dict:
    """Del cruce del mes (con sus frases), lo que sirve para contestar: las frases con su número y de dónde sale, y qué
    fuentes entraron. Todo agregado. Pura."""
    return {"mes": datos.get("mes"), "anterior": datos.get("anterior"), "disponible": datos.get("disponible", True),
            "fuentes": datos.get("fuentes"), "aproximacion": datos.get("aproximacion"),
            "frases": [{"texto": f["texto"], "de_donde": f["de_donde"]} for f in datos.get("frases") or []]}


async def acciones_del_mes(db, entrada: dict, anotar: Callable[[str, str], Awaitable[None]], usuario,
                           meses: list[str] | None) -> str:
    """Ecosistema, etapa 3 (#59): las acciones del mes cruzadas con la venta VIP, en frases (ecosistema_frases), con lo
    que ve quien le escribe. Si falla, lo dice y el chat sigue (adentro de un savepoint)."""
    from app.services import ecosistema_frases as ef  # noqa: PLC0415

    if usuario is None:
        return json.dumps({"error": "No sé quién pregunta: no puedo cruzar las acciones del mes."}, ensure_ascii=False)
    pedido = entrada.get("mes")
    mes = mes_valido(pedido, meses) if pedido else (meses[-1] if meses else None)
    if not mes:
        return json.dumps({"error": f"Ese mes no está cargado. Hay de {meses[0]} a {meses[-1]}."
                           if meses else "Todavía no hay meses cargados."}, ensure_ascii=False)
    try:
        async with db.begin_nested():
            datos = await ef.cruce_con_frases(db, usuario, vip.mes_de(mes))
    except Exception as exc:  # noqa: BLE001
        logger.warning("valentina_vip: no se pudo cruzar %s (%s)", mes, type(exc).__name__)
        return json.dumps({"error": "No pude cruzar las acciones del mes ahora."}, ensure_ascii=False)
    await anotar("clientes_vip.valentina.acciones_del_mes", mes)
    return json.dumps(cruce_para_el_chat(datos), ensure_ascii=False, default=str)


async def tienda_y_seleccion(db, mes=None) -> dict:
    """Para Valentina (y etapa6.json): el peso en la tienda y la selección, solo totales (nunca un id ni la lista)."""
    from app.services import clientes_vip_otras_cargas as otras  # noqa: PLC0415
    from app.services import clientes_vip_tienda as tienda  # noqa: PLC0415

    try:
        if not await otras.hay_tablas(db):
            return {"error": otras.PREPARANDO}
        peso = await tienda.peso(db, str(mes)[:7] if mes else None, guardar=False)
        sel = await tienda.seleccion_guardada(db)
    except Exception as exc:  # noqa: BLE001
        logger.warning("valentina_vip: tienda_y_seleccion no se pudo leer (%s)", type(exc).__name__)
        return {"error": "No pude leer la tienda y la selección ahora."}
    salida: dict = {}
    if peso.get("aca_va"):
        salida["peso"] = {"aca_va": peso["aca_va"]}
    else:
        detalle = peso.get("detalle") or {}
        salida["peso"] = {
            "regla": peso["regla"], "es_estimacion": peso["es_estimacion"], "mes": peso["mes"],
            # Con el aviso: si un mes vino con IVA y el otro sin IVA, no se comparan (y Valentina lo tiene que decir).
            "meses": [{k: x.get(k) for k in ("mes", "pct", "rango", "variacion_puntos", "frase", "aviso")}
                      for x in peso["meses"][-13:]],
            "por_categoria": [{k: f[k] for k in ("valor", "pct", "rango")}
                              for f in ((detalle.get("categoria") or {}).get("filas") or [])[:15]],
            "por_sucursal": [{k: f[k] for k in ("valor", "pct", "rango")}
                             for f in ((detalle.get("sucursal") or {}).get("filas") or [])[:15]],
            "no_cruzan": (detalle.get("categoria") or {}).get("no_cruzan")}
    # Lo mismo que GET /tienda/seleccion: falta la carga («Acá va»), se está calculando, falló (con su motivo) o lo
    # calculado (desactualizado si se está recalculando). Antes, sin datos guardados, decía siempre que faltaba la
    # carga, aunque estuviera calculándose o hubiera fallado.
    salida["seleccion"] = {k: sel.get(k) for k in ("aca_va", "calculando", "fallo", "mensaje", "desactualizado", "regla",
                                                   "hoy", "caida", "calidad") if sel.get(k) is not None}
    regla = salida["seleccion"].get("regla")
    if isinstance(regla, dict):
        salida["seleccion"]["regla"] = {k: v for k, v in regla.items() if k != "coincidencias"}
    return salida


async def loyalty_y_salesforce(db) -> dict:
    """Para Valentina (y etapa6.json): Loyalty y el cruce con Salesforce, solo totales y conteos (nunca un id)."""
    from app.services import clientes_vip_otras_cargas as otras  # noqa: PLC0415
    from app.services import clientes_vip_salesforce as salesforce  # noqa: PLC0415

    try:
        if not await otras.hay_tablas(db):
            return {"error": otras.PREPARANDO}
        loy = await otras.resumen_de_loyalty(db, None, None)
        sf = await salesforce.estado(db)
        mp = await otras.estado_marca_propia(db)
    except Exception as exc:  # noqa: BLE001
        logger.warning("valentina_vip: loyalty_y_salesforce no se pudo leer (%s)", type(exc).__name__)
        return {"error": "No pude leer Loyalty y Salesforce ahora."}
    # Con «fallo» y su «mensaje» (antes se perdían y Valentina recibía solo meses: []).
    loyalty = ({k: loy.get(k) for k in ("aca_va", "calculando", "fallo", "mensaje", "desactualizado", "T",
                                        "canje_y_permanencia", "cobertura", "canjes_aproximados") if k in loy}
               | {"meses": (loy.get("meses") or [])[-13:]})
    return {"loyalty": loyalty, "marca_propia": mp,
            "salesforce": {k: sf.get(k) for k in ("configurada", "aca_va", "aviso", "ultima", "cruce") if k in sf}}


async def hablar(mensaje: str, historial: list[dict], db, user_id: int,
                 anotar: Callable[[str, str], Awaitable[None]], usuario=None) -> dict:
    """{"respuesta", "filtro" (o None), "usage_items"}. `anotar(accion, que)` deja el rastro de cada
    ficha que mira (como la pantalla). No commitea: el caller es dueño de la transacción."""
    if not settings.ANTHROPIC_API_KEY:
        raise RuntimeError("ANTHROPIC_API_KEY no configurado")
    tablero = await vip.tablero(db)
    notas = await vip.memoria(db)
    meses = [m.get("mes") for m in tablero.get("meses") or [] if m.get("mes")]
    # Quien puede pedirle cambios al Escuadrón (un admin o escuadron.pedir, 0119) se los pide acá (pedidos de
    # cambios, 15/12/2026).
    system = sistema(tablero, notas) + "\n\n" + agentes.instruccion_de_cambios(usuario)
    herramientas = HERRAMIENTAS + ([agentes.HERRAMIENTA_PEDIR_CAMBIO] if agentes.puede_pedir_cambios(usuario) else [])
    cliente = ia_cliente.cliente_anthropic()
    mensajes = [{"role": m["role"], "content": m["content"]} for m in historial][-20:]
    mensajes.append({"role": "user", "content": mensaje})
    filtro: dict = {}
    usos: list[dict] = []
    for _ in range(MAX_VUELTAS):
        r = await cliente.messages.create(model=settings.MODELO_IA, max_tokens=MAX_RESPUESTA_TOKENS,
                                          system=system, tools=herramientas, messages=mensajes)
        usos.append({"provider": "anthropic", "model": settings.MODELO_IA,
                     "input_tokens": r.usage.input_tokens, "output_tokens": r.usage.output_tokens})
        await log_ai_usage(db, user_id, FEATURE, "anthropic", settings.MODELO_IA,
                           r.usage.input_tokens, r.usage.output_tokens)
        mensajes.append({"role": "assistant", "content": r.content})
        if r.stop_reason != "tool_use":
            texto = next((b.text for b in r.content if b.type == "text"), "")
            return {"respuesta": texto, "filtro": filtro or None, "usage_items": usos}
        resultados = []
        for bloque in r.content:
            if bloque.type == "tool_use":
                resultados.append({"type": "tool_result", "tool_use_id": bloque.id,
                                   "content": await _herramienta(db, bloque.name, bloque.input, anotar, filtro,
                                                                 usuario, meses or None)})
        mensajes.append({"role": "user", "content": resultados})
    return {"respuesta": "Se me complicó terminar de responder: probá con una pregunta más puntual.",
            "filtro": filtro or None, "usage_items": usos}
