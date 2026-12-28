"""Clientes VIP, etapa 3: el filtro general (Carolina y Emilia, Fidelidad, 21/12/2026).

Un filtro que aplica a todo el tablero a la vez: por sucursal principal, canal principal (Salón o Ecommerce),
estado (Creciendo, Estable, Nuevo, Bajando, En riesgo, Perdido), quintil de gasto (Q5: el 20% que más gasta; Q0,
los que no compraron en 12 meses) y tipo de cliente (el de la etapa 2). Etapa 6 (22/12/2026, tarjeta #14): también por
sexo (femenino, masculino, otro) y tramo de edad (18_24 … 75_o_mas), que sube Fidelidad (clientes_vip_persona.py):
mientras no estén, el filtro contesta 400 con el «Acá va»; con un perfil de antes (sin esas columnas), 409 «se está
rearmando». Las categorías de un grupo de sexo y edad salen de la tajada por persona del cubo; con otro corte a la vez
no se puede (PERSONA_Y_OTRO, como SUCURSAL_Y_OTRO).

Quiénes entran: todos los clientes VIP cargados hasta el mes (con alguna fila en vip_cliente_mes de ese mes o de
antes), menos las cuentas excluidas: los mismos de la lista de clientes (`clientes_vip.recalcular`; ver
vip_resumenes/calculo.panel_del_perfil). Desde el 28/12/2026 (Ivan: «no los dejes fuera, dejalos adentro») también
quien compró por última vez hace más de 15 meses: está «Perdido» (nunca «Sin datos»), en el quintil 0 y con tipo «Sin
compras». Cada uno tiene un valor elegible en el estado, el quintil y el tipo, así esos cortes suman el total. Quien
no compró en 12 meses tiene el canal y la sucursal de lo que compró en los 15 meses hasta el mes (como siempre) y, si
tampoco compró ahí, de lo que compró en los 24 (los que lee el informe); quien tampoco compró en esos 24 queda sin
canal y sin sucursal («Sin compras en 24 meses» en el Perfil: Salón + Ecommerce y las sucursales no lo cuentan), pero
su venta del mes, del anterior y de hace un año es 0, así que la venta de los grupos de un corte sigue sumando el
total, también contra el año anterior.

Las cuentas excluidas (`clientes_vip_reglas.EXCLUIDOS`, hoy ninguna): el perfil y el filtro las dejan fuera; la lista
de clientes (vip_clientes) no. Mientras no haya ninguna, los dos totales son el mismo; cuando Emilia las nombre hay
que decidir si también salen de la lista o si «Sobre N de M» las cuenta (la prueba del mismo total lo recuerda:
test_vip_resumenes_rutas.test_el_mismo_total_de_clientes_en_toda_la_pantalla).

Cómo se lee: el grupo se arma con cómo estaba cada cliente en el mes que se mira (el perfil de ese mes, que arma el
trabajo de la etapa 2: app/services/vip_resumenes/perfil.py). La comparación contra el año anterior es con esos
mismos clientes. Lo que se calcula acá es liviano (Python puro sobre el perfil del mes, unos milisegundos con 10.000
clientes); lo de la base va en una consulta, con la lista de clientes como parámetro (nunca pegada al SQL).

- `leer_filtro`: de los parámetros del pedido (`sucursal`, `canal`, `estado`, `quintil`, `tipo`; con `vs_` adelante,
  el grupo B de «Comparar») a un Filtro, con listas cerradas (400 si un valor no existe).
- `Filtro.clave`: la clave canónica (ordenada), la que va en vip_gestion_guardada y en el link.
- `elegir`: los clientes del grupo, del perfil del mes.
- `perfil_del_grupo`, `comparar` y `como_viene`: el Perfil, «Comparar dos grupos» y lo que contesta Valentina.
Nunca un id en una respuesta de un grupo: totales y porcentajes.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from dataclasses import dataclass, replace
from datetime import date
from operator import itemgetter

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.services import clientes_vip_persona as persona_vip
from app.services.clientes_vip_reglas import SEGMENTOS, clave_de_nombre, dias_del_mes, nombre_mes, sumar_meses
from app.services.vip_resumenes import perfil as pf
from app.services.vip_resumenes import reglas as reglas2

logger = logging.getLogger(__name__)

DIMENSIONES = ("sucursal", "canal", "estado", "quintil", "tipo", "sexo", "edad")
# Las de la persona (etapa 6): vienen de vip_cliente_persona, no del archivo de compras.
PERSONA = ("sexo", "edad")
# Lo que no está en ningún archivo (desde la etapa 6, nada: sexo y edad ya se filtran si Fidelidad los cargó).
FALTAN: tuple[str, ...] = ()
ACA_VA_SEXO_Y_EDAD = persona_vip.ACA_VA
REARMANDO_PERSONA = ("El sexo y la edad de ese mes se están rearmando (unos minutos después de cargarlos o de publicar "
                     "la plataforma): probá de nuevo en un rato. Sin esos dos cortes, el filtro ya anda.")
PERSONA_Y_OTRO = ("Con el sexo o la edad y otro corte juntos, las categorías del grupo no se pueden filtrar: sacá uno de "
                  "los dos (sexo y edad solos, o los otros cortes sin ellos). Lo demás del grupo sí está filtrado.")
SEXOS = dict(persona_vip.SEXO_SLUG)                         # femenino → 1
EDADES = dict(persona_vip.TRAMO_SLUG)                       # 35_44 → 3
ACA_VA_CANAL = ("Acá va: el archivo de esos meses no trae la venta online de cada cliente, así que no se sabe su "
                "canal principal; lo pasa Fidelidad con el archivo.")
SUCURSAL_Y_OTRO = ("Con la sucursal y otro corte juntos, esto no se puede filtrar: sacá uno de los dos (la sucursal "
                   "sola o los otros cortes sin la sucursal).")
# Si el grupo tiene menos clientes que esto, Valentina no da montos (sin señalar a nadie).
GRUPO_CHICO = 10
# El aviso del grupo chico (con código en vip_textos: la pantalla lo traduce).
AVISO_GRUPO_CHICO = (f"El grupo tiene menos de {GRUPO_CHICO} clientes: no doy ningún número más que cuántos son "
                     "(sería describir a esos clientes). Probá con un grupo más grande.")
# Riesgo de un grupo: la parte que está En riesgo o Perdido.
EN_RIESGO = ("En riesgo", "Perdido")
MAX_SUCURSAL = 80


def _slug(texto: str) -> str:
    sin = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", sin).strip("_")


CANALES = {"salon": pf.SALON, "ecommerce": pf.ECOMMERCE}
NOMBRE_CANAL = {"salon": "Salón", "ecommerce": "Ecommerce"}
ESTADOS = {_slug(s): s for s in SEGMENTOS}                 # en_riesgo → En riesgo
TIPOS = {_slug(t): t for t in reglas2.TIPOS}               # almacen_y_limpieza → Almacén y limpieza
# 1 a 5 (5: el 20% que más gasta) y 0: los que no compraron en los 12 meses («Sin compras en 12 meses»).
QUINTILES = tuple(range(0, reglas2.QUINTILES + 1))
SIN_COMPRAS_12M = "Sin compras en 12 meses"
# Lo que se lee raro de un grupo armado por estado (el estado sale de cómo viene comprando, así que su venta del mes
# va por definición): se dice en la fila del filtro, junto a «sobre cuántos».
AVISO_DE_ESTADO = {
    "perdido": ("«Perdido» es no comprar hace 3 meses o más: la venta del grupo en el mes es 0 por cómo se define "
                "(contra el año anterior da −100%)."),
    "en_riesgo": ("«En riesgo» es no haber comprado el último mes (o los dos últimos) o caer más de 40%: el grupo "
                  "casi no compra en el mes por cómo se define, así que contra el año anterior cae."),
    "nuevo": ("«Nuevo» es la primera compra en los últimos 3 meses: un año antes el grupo no compraba, así que no hay "
              "variación contra el año anterior."),
    "creciendo": "«Creciendo» crece por cómo se define (sus últimos 3 meses contra los 3 de antes).",
    "bajando": "«Bajando» baja por cómo se define (sus últimos 3 meses contra los 3 de antes).",
}


class FiltroInvalido(ValueError):
    """Un valor del filtro que no existe (400)."""


class FaltaPersona(FiltroInvalido):
    """Piden sexo o edad y el perfil (o el cubo) no los tiene. Puede ser que Fidelidad todavía no los cargó (400, el
    «Acá va») o que los cargó y el mes se está rearmando: eso lo mira la base (`persona_o_rearmando`)."""


class SinPerfil(Exception):
    """No hay perfil de ese mes: el filtro no se puede aplicar (409). `estado` y `mensaje` dicen por qué."""

    def __init__(self, estado: str, mensaje: str):
        super().__init__(mensaje)
        self.estado, self.mensaje = estado, mensaje


@dataclass(frozen=True)
class Filtro:
    """El filtro general, con los valores ya validados: la sucursal en su clave (`clave_de_nombre`), el canal, el
    estado y el tipo en su forma corta (ecommerce, en_riesgo, almacen_y_limpieza) y el quintil de 1 a 5."""
    sucursal: str | None = None
    canal: str | None = None
    estado: str | None = None
    quintil: int | None = None      # 1 a 5, o 0: sin compras en 12 meses (ojo: 0 es falso; mirar «is None»)
    tipo: str | None = None
    sexo: str | None = None         # femenino | masculino | otro (etapa 6)
    edad: str | None = None         # el tramo: 18_24 … 75_o_mas (etapa 6)

    def vacio(self) -> bool:
        return all(getattr(self, d) is None for d in DIMENSIONES)

    def clave(self) -> str:
        """La clave canónica: «canal=ecommerce;quintil=5», en orden de dimensión. Vacía sin filtro."""
        return ";".join(f"{d}={getattr(self, d)}" for d in sorted(DIMENSIONES) if getattr(self, d) is not None)

    def solo_sucursal(self) -> bool:
        return self.sucursal is not None and all(getattr(self, d) is None for d in DIMENSIONES if d != "sucursal")

    def sucursal_y_otro(self) -> bool:
        return self.sucursal is not None and not self.solo_sucursal()

    def sin_sucursal(self) -> "Filtro":
        return replace(self, sucursal=None)

    def con_persona(self) -> bool:
        return self.sexo is not None or self.edad is not None

    def persona_y_otro(self) -> bool:
        """Sexo o edad con otro corte que no es la sucursal (con la sucursal, manda SUCURSAL_Y_OTRO)."""
        return self.con_persona() and any(getattr(self, d) is not None for d in DIMENSIONES
                                          if d not in PERSONA and d != "sucursal")

    def motivo_sin_categorias(self) -> str | None:
        """Por qué las categorías del grupo no se pueden sacar del cubo (o None si se puede)."""
        if self.sucursal_y_otro():
            return SUCURSAL_Y_OTRO
        if self.persona_y_otro():
            return PERSONA_Y_OTRO
        return None

    def parametros(self, prefijo: str = "") -> dict[str, str]:
        """Para el link (la pantalla lo pone en la URL): la sucursal va por su clave."""
        return {prefijo + d: str(getattr(self, d)) for d in DIMENSIONES if getattr(self, d) is not None}


def leer_filtro(params, prefijo: str = "") -> Filtro:
    """El filtro de los parámetros del pedido (o de lo que pide Valentina). Vacíos, no filtran. FiltroInvalido si
    un valor no existe. La sucursal se valida contra el perfil del mes (`elegir`): acá solo se limpia; si hay sexo y
    edad cargados, también (`codigos`)."""
    def valor(nombre):
        x = params.get(prefijo + nombre)
        if x is None:
            return None
        x = str(x).strip()
        return x or None

    sucursal = valor("sucursal")
    if sucursal is not None:
        if len(sucursal) > MAX_SUCURSAL:
            raise FiltroInvalido("Esa sucursal no existe")
        sucursal = clave_de_nombre(sucursal)
    canal = valor("canal")
    if canal is not None:
        canal = _slug(canal)
        if canal not in CANALES:
            raise FiltroInvalido("El canal va salon o ecommerce")
    estado = valor("estado")
    if estado is not None:
        estado = _slug(estado)
        if estado not in ESTADOS:
            raise FiltroInvalido("Ese estado no existe (va " + ", ".join(ESTADOS) + ")")
    quintil = valor("quintil")
    if quintil is not None:
        q = quintil.upper().removeprefix("Q")
        # isdecimal y no isdigit: «²» pasa isdigit pero int() no lo lee (sería un 500 en vez de este 400).
        if not q.isdecimal() or int(q) not in QUINTILES:
            raise FiltroInvalido("El quintil va de 1 a 5 (5: el 20% que más gasta; 0: los que no compraron en 12 meses)")
        quintil = int(q)
    tipo = valor("tipo")
    if tipo is not None:
        tipo = _slug(tipo)
        if tipo not in TIPOS:
            raise FiltroInvalido("Ese tipo de cliente no existe (va " + ", ".join(TIPOS) + ")")
    sexo = valor("sexo")
    if sexo is not None:
        # femenino, masculino u otro (también F, M, X, Mujer, Hombre: como en el archivo).
        codigo, _ok = persona_vip.leer_sexo(sexo)
        if codigo is None:
            raise FiltroInvalido("El sexo va femenino, masculino u otro")
        sexo = persona_vip.SLUG_DE_SEXO[codigo]
    edad = valor("edad")
    if edad is not None:
        edad = _slug(edad)
        if edad not in EDADES:
            raise FiltroInvalido("La edad va por tramo: " + ", ".join(EDADES))
    return Filtro(sucursal=sucursal, canal=canal, estado=estado, quintil=quintil, tipo=tipo, sexo=sexo, edad=edad)


# ---------------------------------------------------------------------------
# Del filtro a los clientes, con el perfil del mes (puro)
# ---------------------------------------------------------------------------

def codigo_de_sucursal(perfil_o_nombres, clave: str) -> int | None:
    nombres = perfil_o_nombres.sucursales if hasattr(perfil_o_nombres, "sucursales") else perfil_o_nombres
    return next((i for i, n in enumerate(nombres) if clave_de_nombre(n) == clave), None)


def codigos(f: Filtro, sucursales: list[str], hay_canal: bool = True, hay_persona: bool = True) -> dict:
    """Los códigos de cada dimensión del filtro (los del perfil y del cubo). FiltroInvalido si la sucursal no es
    principal de nadie ese mes; FiltroInvalido con el «Acá va» si piden el canal y el archivo no lo trae, o el sexo o
    la edad y Fidelidad todavía no los cargó."""
    salida: dict = {}
    if f.sucursal is not None:
        s = codigo_de_sucursal(sucursales, f.sucursal)
        if s is None:
            raise FiltroInvalido("Esa sucursal no es la principal de ningún cliente VIP ese mes")
        salida["sucursal"] = s
    if f.canal is not None:
        if not hay_canal:
            raise FiltroInvalido(ACA_VA_CANAL)
        salida["canal"] = CANALES[f.canal]
    if f.estado is not None:
        salida["estado"] = reglas2.ESTADOS.index(ESTADOS[f.estado])
    if f.quintil is not None:
        salida["quintil"] = f.quintil
    if f.tipo is not None:
        salida["tipo"] = reglas2.TIPOS.index(TIPOS[f.tipo])
    if f.con_persona() and not hay_persona:
        raise FaltaPersona(ACA_VA_SEXO_Y_EDAD)
    if f.sexo is not None:
        salida["sexo"] = SEXOS[f.sexo]
    if f.edad is not None:
        salida["edad"] = EDADES[f.edad]
    return salida


def posiciones(perfil: pf.Perfil, f: Filtro) -> list[int]:
    """Dónde están, en el perfil, los clientes del grupo (en orden de número de cliente). Con sexo o edad y un perfil
    de antes de la etapa 6 (sin esas columnas), SinPerfil «rearmando» (409)."""
    if f.con_persona() and not perfil.tiene_persona:
        raise SinPerfil("rearmando", REARMANDO_PERSONA)
    cod = codigos(f, perfil.sucursales, perfil.hay_canal, perfil.hay_persona)
    cols = [(getattr(perfil, d), cod[d]) for d in DIMENSIONES if d in cod]
    if not cols:
        return list(range(len(perfil)))
    if len(cols) == 1:
        (a, v), = cols
        return [i for i, x in enumerate(a) if x == v]
    return [i for i in range(len(perfil)) if all(a[i] == v for a, v in cols)]


async def hay_persona_cargada(db: AsyncSession) -> bool:
    """Si Fidelidad ya cargó el sexo o la fecha de nacimiento de alguien (vip_cliente_persona tiene filas). False si la
    tabla todavía no está."""
    try:
        async with db.begin_nested():
            return (await db.execute(text("SELECT EXISTS (SELECT 1 FROM vip_cliente_persona)"))).scalar() is True
    except SQLAlchemyError:
        return False


async def con_la_persona_al_dia(db: AsyncSession, perfil: pf.Perfil, reparto: dict) -> dict:
    """Si el perfil del mes todavía no trae el sexo y la edad pero Fidelidad ya los cargó, el mes se está rearmando: lo
    dice con «rearmando» (la pantalla vuelve a mirar sola cada 20 s) en vez del «Acá va» que pide cargarlos. Antes, justo
    después de subir «Sexo y edad», el Perfil seguía diciendo que faltaban y que los tenía que subir Fidelidad. Una
    consulta chica, solo cuando el perfil no los trae."""
    if perfil.tiene_persona and not perfil.hay_persona and await hay_persona_cargada(db):
        for k in PERSONA:
            if k in reparto:
                reparto[k] = {"aca_va": REARMANDO_PERSONA, "rearmando": True}
    return reparto


async def persona_o_rearmando(db: AsyncSession, exc: FaltaPersona) -> Exception:
    """Piden sexo o edad y el perfil del mes no los tiene: si Fidelidad ya los cargó, el mes se está rearmando (409,
    «probá en un rato»); si no, el «Acá va» de siempre (400). Devuelve la excepción a tirar."""
    if await hay_persona_cargada(db):
        return SinPerfil("rearmando", REARMANDO_PERSONA)
    return exc


async def posiciones_en_la_base(db: AsyncSession, perfil: pf.Perfil, f: Filtro) -> list[int]:
    """`posiciones`, pero si falta el sexo o la edad en el perfil mira la base: recién cargados, «se está rearmando»."""
    try:
        return posiciones(perfil, f)
    except FaltaPersona as exc:
        raise await persona_o_rearmando(db, exc) from None


def elegir(perfil: pf.Perfil, f: Filtro) -> list[int]:
    """Los clientes del grupo (ordenados por número)."""
    ids = perfil.ids
    return [ids[i] for i in posiciones(perfil, f)]


def _miles(n: int) -> str:
    return f"{int(n):,}".replace(",", ".")


def _coma(x: float, decimales: int = 1) -> str:
    return f"{x:,.{decimales}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def quintil_en_palabras(q: int) -> str:
    """«Q5 (el 20% que más gasta)», «Q1 (el 20% que menos gasta)», «Q3» o «Sin compras en 12 meses» (el 0)."""
    if q == 0:
        return SIN_COMPRAS_12M
    return f"Q{q}" + (" (el 20% que más gasta)" if q == reglas2.QUINTILES else " (el 20% que menos gasta)" if q == 1 else "")


def texto(f: Filtro, sucursales: list[str] | None = None) -> str:
    """El filtro en palabras: «Ecommerce · Q5 (el 20% que más gasta) · En riesgo · Carrasco · Frescos»."""
    partes = []
    if f.canal:
        partes.append(NOMBRE_CANAL[f.canal])
    if f.quintil is not None:
        partes.append(quintil_en_palabras(f.quintil))
    if f.estado:
        partes.append(ESTADOS[f.estado])
    if f.sucursal:
        s = codigo_de_sucursal(sucursales or [], f.sucursal)
        partes.append(sucursales[s] if s is not None else f.sucursal)
    if f.tipo:
        partes.append(TIPOS[f.tipo])
    if f.sexo:
        partes.append(persona_vip.SEXOS[SEXOS[f.sexo]])
    if f.edad:
        partes.append(persona_vip.NOMBRES_TRAMO[EDADES[f.edad]] + " años")
    return " · ".join(partes) or "Todos los clientes VIP"


def sobre_cuantos(n: int, total: int, mes: date | None, filtrado: bool = True) -> str:
    """«Sobre N de M clientes VIP (x%), como estaban en <mes>». Sin filtro: «Sobre los M clientes VIP»."""
    if not filtrado:
        return f"Sobre los {_miles(total)} clientes VIP"
    pct = _coma(100 * n / total) if total else "0"
    como = f", como estaban en {nombre_mes(mes)}" if mes else ""
    return f"Sobre {_miles(n)} de {_miles(total)} clientes VIP ({pct}%){como}"


def avisos(f: Filtro, mes: date, ultimo: date | None = None) -> list[str]:
    """Lo que hay que saber para leer el grupo: con un estado, lo que ese estado ya dice de su venta (por cómo se
    define); en un mes viejo, que el estado de la lista es el de hoy."""
    salida = []
    if f.estado in AVISO_DE_ESTADO:
        salida.append("Ojo: " + AVISO_DE_ESTADO[f.estado])
    if ultimo is not None and mes != ultimo:
        salida.append(f"El grupo es de cómo estaban los clientes en {nombre_mes(mes)}; el estado de la lista y de la "
                      "ficha es el de hoy.")
    return salida


def describir(f: Filtro, perfil: pf.Perfil, n: int, mes: date, ultimo: date | None = None) -> dict:
    """Lo que va en `filtro` de cada respuesta filtrada: el texto, sobre cuántos y desde qué perfil. Los números van
    aparte (`clientes`, `de`, `mes_del_perfil`, `parametros`): con eso la pantalla arma «sobre cuántos» en otro
    idioma."""
    lista = avisos(f, mes, ultimo)
    return {"clave": f.clave(), "parametros": f.parametros(), "texto": texto(f, perfil.sucursales),
            "mes_del_perfil": perfil.mes, "clientes": n, "de": len(perfil),
            "sobre": sobre_cuantos(n, len(perfil), mes), "aviso": " ".join(lista) or None,
            "mes_viejo": ultimo is not None and mes != ultimo}


# ---------------------------------------------------------------------------
# El perfil del grupo (cómo se reparten), puro
# ---------------------------------------------------------------------------

def perfil_del_grupo(perfil: pf.Perfil, pos: list[int]) -> dict:
    """Cómo se reparten los clientes del grupo (o todos) por sucursal principal, canal principal, quintil de gasto,
    tipo, estado y (etapa 6) sexo y tramo de edad: clientes, % y venta de 12 meses de cada valor, y sobre cuántos hay
    dato. Sexo y edad sin cargar, «Acá va»; con un perfil de antes, que se está rearmando. No es mensual: es la foto de
    ese mes."""
    n = len(pos)
    # Los valores del grupo, de una vez (itemgetter es C: con 10.000 clientes, milisegundos).
    if n == len(perfil):
        def tomar(col):
            return col
    elif n == 1:
        def tomar(col):
            return (col[pos[0]],)
    elif n == 0:
        def tomar(col):
            return ()
    else:
        tomar = itemgetter(*pos)
    venta = tomar(perfil.venta_12m)

    def repartir(col, nombre_de, sin: int | None, etiqueta_sin: str, orden=None) -> dict:
        cuenta: dict[int, list[int]] = {}
        for x, v in zip(tomar(col), venta):
            c = cuenta.get(x)
            if c is None:
                cuenta[x] = [1, v]
            else:
                c[0] += 1
                c[1] += v
        sin_dato = cuenta.pop(sin, [0, 0])[0] if sin is not None else 0
        con = n - sin_dato
        claves = sorted(cuenta, key=orden or (lambda x: (-cuenta[x][1], x)))
        return {"con_dato": con, "de": n, "sin_dato": {"etiqueta": etiqueta_sin, "clientes": sin_dato},
                "valores": [{"valor": nombre_de(x), "clientes": cuenta[x][0],
                             "pct": round(100 * cuenta[x][0] / con, 1) if con else None, "venta_12m": cuenta[x][1]}
                            for x in claves]}

    # Sin canal: no compró en los 24 meses hasta el mes (desde el 28/12/2026 sigue en la lista; quien compró por última
    # vez hace 16 a 24 meses tiene el canal de eso que compró). La pantalla traduce la etiqueta por este texto exacto
    # (frontend/lib/clientes-vip/filtro.ts, DEL_SERVIDOR).
    canal = (repartir(perfil.canal, lambda x: pf.CANALES[x], pf.SIN_CANAL, "Sin compras en 24 meses",
                      orden=lambda x: x) if perfil.hay_canal else {"aca_va": ACA_VA_CANAL})
    return {
        "clientes": n,
        "sucursal": repartir(perfil.sucursal, lambda x: perfil.sucursales[x], pf.SIN_SUCURSAL, "Sin sucursal"),
        "canal": canal,
        # El 0 («Sin compras en 12 meses») se puede elegir en el filtro: va como un valor más, al final.
        "quintil": repartir(perfil.quintil, lambda x: f"Q{x}" if x else SIN_COMPRAS_12M, None, SIN_COMPRAS_12M,
                            orden=lambda x: -x if x else 1),
        "tipo": repartir(perfil.tipo, lambda x: reglas2.TIPOS[x], reglas2.TIPOS.index(reglas2.SIN_COMPRAS),
                         "Sin compras en 12 meses", orden=lambda x: x),
        # «Sin datos» ya no le toca a nadie de un perfil nuevo (quien dejó de comprar está «Perdido»): queda para leer
        # un perfil guardado de antes del 28/12/2026, mientras se rearma.
        "estado": repartir(perfil.estado, lambda x: reglas2.ESTADOS[x], reglas2.ESTADOS.index(reglas2.SIN_DATOS),
                           "Sin datos en los últimos 15 meses", orden=lambda x: x),
        **_persona_del_grupo(perfil, repartir),
    }


def _persona_del_grupo(perfil: pf.Perfil, repartir) -> dict:
    """El sexo y la edad del grupo: el reparto real si están cargados; si no, el «Acá va» (o que se está rearmando)."""
    if not perfil.tiene_persona:
        return {"sexo": {"aca_va": REARMANDO_PERSONA, "rearmando": True},
                "edad": {"aca_va": REARMANDO_PERSONA, "rearmando": True}}
    if not perfil.hay_persona:
        return {"sexo": {"aca_va": ACA_VA_SEXO_Y_EDAD}, "edad": {"aca_va": ACA_VA_SEXO_Y_EDAD}}
    edad = repartir(perfil.edad, lambda x: persona_vip.NOMBRES_TRAMO[x], 0, "Sin dato", orden=lambda x: x)
    edad["regla"] = persona_vip.REGLA_EDAD
    return {"sexo": repartir(perfil.sexo, lambda x: persona_vip.SEXOS[x], 0, "Sin dato", orden=lambda x: x),
            "edad": edad}


# ---------------------------------------------------------------------------
# Lo de la base
# ---------------------------------------------------------------------------

_PERFILES = "SELECT mes, datos FROM vip_cliente_perfil WHERE mes = ANY(CAST(:meses AS date[]))"
# El último mes cargado, si el mes pedido (o el último) está cargado y su perfil, en una consulta.
_DEL_MES = """
SELECT u.ultimo, COALESCE(CAST(:mes AS date), u.ultimo),
       EXISTS (SELECT 1 FROM vip_cliente_mes WHERE mes = COALESCE(CAST(:mes AS date), u.ultimo)),
       (SELECT datos FROM vip_cliente_perfil WHERE mes = COALESCE(CAST(:mes AS date), u.ultimo))
FROM (SELECT max(mes) AS ultimo FROM vip_cliente_mes) u
"""
_SIN_PERFIL = """
SELECT u.ultimo, COALESCE(CAST(:mes AS date), u.ultimo),
       EXISTS (SELECT 1 FROM vip_cliente_mes WHERE mes = COALESCE(CAST(:mes AS date), u.ultimo)), NULL
FROM (SELECT max(mes) AS ultimo FROM vip_cliente_mes) u
"""
# La tabla del perfil la crea la 0123, que en Render corre con el servidor ya atendiendo: hasta verla, cada consulta
# va en un punto de guardado (si falla, sigue sin el filtro); después, directo (cada punto de guardado son dos
# viajes más a Supabase).
_HAY_TABLA = {"vista": False}


async def _con_la_tabla(db: AsyncSession, sql: str, params: dict):
    if _HAY_TABLA["vista"]:
        return (await db.execute(text(sql), params)).all()
    try:
        async with db.begin_nested():
            filas = (await db.execute(text(sql), params)).all()
    except SQLAlchemyError as exc:
        logger.warning("clientes_vip: todavía no está el perfil de los clientes (%s)", type(exc).__name__)
        return None
    _HAY_TABLA["vista"] = True
    return filas


def hay_tabla_de_perfiles() -> bool:
    """Si ya se vio la tabla del perfil (así se la puede consultar adentro de otra consulta, sin punto de guardado)."""
    return _HAY_TABLA["vista"]


async def perfiles(db: AsyncSession, meses: list[date]) -> dict[date, pf.Perfil]:
    """Los perfiles de esos meses, en una consulta. Sin la tabla (la 0123 corriendo), ninguno."""
    filas = await _con_la_tabla(db, _PERFILES, {"meses": list(meses)})
    return {m: pf.leer_perfil(bytes(d)) for m, d in filas or []}


async def del_mes(db: AsyncSession, mes: date | None = None) -> tuple[date | None, date | None, bool, pf.Perfil | None]:
    """(último mes cargado, el mes pedido o el último, si está cargado, su perfil o None), en una consulta."""
    filas = await _con_la_tabla(db, _DEL_MES, {"mes": mes})
    if filas is None:
        filas = (await db.execute(text(_SIN_PERFIL), {"mes": mes})).all()
    ultimo, m, cargado, datos = filas[0]
    return ultimo, m, bool(cargado), pf.leer_perfil(bytes(datos)) if datos is not None else None


async def ultimo_mes(db: AsyncSession) -> date | None:
    return (await db.execute(text("SELECT max(mes) FROM vip_cliente_mes"))).scalar()


# {que}: «El filtro» (con filtro) o «El perfil de los clientes» (sin filtro: el Perfil y «Comparar» también lo usan,
# y ahí no hay ningún filtro puesto). {y}: lo que sí anda mientras tanto.
_MENSAJES = {
    "armandose": "{que} de {mes} se está armando (unos minutos). {y}",
    "esperando_turno": "{que} de {mes} espera su turno (corre otro trabajo pesado): unos minutos. {y}",
    "pendiente": "{que} de {mes} todavía no está armado: se arma solo en unos minutos (o en la revisión de cada "
                 "hora). {y}",
    "esperando_memoria": "{que} de {mes} espera a que baje la memoria del servidor: se vuelve a probar en la "
                         "revisión de cada hora. {y}",
    "fallo": "No se pudo armar {que_min} de {mes}. Ya quedó anotado: {rearmar}. {y}",
    "sin_detalle": "{Mes} se cargó sin el detalle de productos: {que_min} sale de ahí, así que hay que volver a cargar "
                   "el archivo del mes para tenerlo. {y}",
    "fuera": "{que} se arma para los últimos {n} meses cargados: {mes} quedó afuera. {y}",
}
_QUE = {True: ("El filtro", "el filtro", "Sin filtro, el informe ya está."),
        False: ("El perfil de los clientes", "el perfil de los clientes",
                "El informe del mes ya está: lo que falta es el Perfil, «Comparar» y el filtro.")}
_REARMAR = {True: "se vuelve a armar con la próxima carga, o podés apretar «Rearmar los bloques» en Calidad de los datos",
            False: "se vuelve a armar con la próxima carga, o cuando alguien que carga los archivos apriete «Rearmar»"}


async def sin_perfil(db: AsyncSession, mes: date, puede_cargar: bool = False, filtrado: bool = True) -> SinPerfil:
    """Por qué no hay perfil de ese mes, con los estados de la etapa 2 (se está armando, espera su turno, falló, se
    cargó sin detalle o está fuera de los 24 meses). Sin filtro (`filtrado` falso: el Perfil, «Comparar»), habla del
    perfil y no del filtro."""
    from app.services.vip_resumenes import servicio  # noqa: PLC0415

    texto_mes = mes.strftime("%Y-%m")
    est = await servicio.estado(db)
    if texto_mes in est["sin_detalle"]:
        cual = "sin_detalle"
    elif texto_mes in est["pendientes"] or texto_mes in est["desactualizados"] or texto_mes in est["listos"]:
        cual = est["estado"] if est["estado"] != "al_dia" else "pendiente"
    else:
        cual = "fuera"
    nombre = nombre_mes(mes)
    que, que_min, y = _QUE[filtrado]
    return SinPerfil(cual, _MENSAJES[cual].format(mes=nombre, Mes=nombre.capitalize(), n=est["meses_con_informe"],
                                                  rearmar=_REARMAR[puede_cargar], que=que, que_min=que_min, y=y))


async def grupo(db: AsyncSession, mes: date | None, f: Filtro, puede_cargar: bool = False,
                filtrado: bool | None = None):
    """(mes, perfil del mes, posiciones del grupo). ValueError si no hay datos o el mes no está cargado; SinPerfil si
    falta el perfil (su motivo habla del filtro si hay uno: `filtrado`, por defecto si `f` no está vacío);
    FiltroInvalido si un valor no existe ese mes."""
    ultimo, mes, cargado, p = await del_mes(db, mes)
    if ultimo is None:
        raise ValueError("Todavía no hay datos cargados")
    if not cargado:
        raise ValueError(f"No hay datos de {nombre_mes(mes)}")
    if p is None:
        raise await sin_perfil(db, mes, puede_cargar, not f.vacio() if filtrado is None else filtrado)
    return mes, ultimo, p, await posiciones_en_la_base(db, p, f)


# ---------------------------------------------------------------------------
# Comparar dos grupos
# ---------------------------------------------------------------------------

_COMPARAR = """
WITH lados AS (
    SELECT 'A' AS lado, x AS id_cliente FROM unnest(CAST(:a AS bigint[])) AS x
    UNION ALL
    SELECT 'B', x FROM unnest(CAST(:b AS bigint[])) AS x
)
SELECT json_build_object(
  'meses', (SELECT json_agg(y.x) FROM (
        SELECT json_build_array(l.lado, m.mes, coalesce(sum(m.venta), 0), count(*) FILTER (WHERE m.venta > 0),
                                coalesce(sum(m.tickets), 0)) AS x
        FROM lados l JOIN vip_cliente_mes m ON m.id_cliente = l.id_cliente AND m.mes IN (:mes, :anterior)
        GROUP BY l.lado, m.mes) y),
  'valentina', (SELECT json_agg(y.x) FROM (
        SELECT json_build_array(l.lado, count(v.riesgo_abandono), avg(v.riesgo_abandono),
                                count(*) FILTER (WHERE v.riesgo_abandono >= :alto)) AS x
        FROM lados l JOIN vip_cliente_valentina v ON v.id_cliente = l.id_cliente
        WHERE v.mes = (SELECT max(mes) FROM vip_cliente_valentina)
        GROUP BY l.lado) y),
  'esperada', (SELECT json_agg(y.x) FROM (
        SELECT json_build_array(l.lado, coalesce(sum(c.venta_esperada), 0), count(c.id_cliente)) AS x
        FROM lados l JOIN vip_clientes c ON c.id_cliente = l.id_cliente GROUP BY l.lado) y)
)
"""


# La venta esperada de un grupo y la «Predicción» de todos se arman distinto: por eso los grupos no la suman.
DEFINICION_ESPERADA = ("La venta esperada de un grupo es la suma de lo que se espera de cada uno de sus clientes. La "
                       "«Predicción» de la venta total (sin filtro) se arma de otra forma (la de Valentina o, si no "
                       "está, con el mismo mes del año pasado y la tendencia): por eso la suma de los grupos no da "
                       "esa predicción.")


def _var(ahora, antes) -> float | None:
    if ahora is None or antes is None or antes <= 0:
        return None
    return round(100 * (ahora / antes - 1), 1)


def _medidas(n: int, venta: int, clientes: int, compras: int, factor: float = 1.0) -> dict:
    """Venta, clientes que compraron, frecuencia (compras por cliente) y ticket (gasto por compra). Lo de antes se
    lleva a los días de ahora con `factor` (la venta y las compras; el ticket no cambia)."""
    return {"venta": round(venta * factor), "clientes": clientes,
            "frecuencia": round(compras * factor / clientes, 2) if clientes else None,
            "ticket": round(venta / compras) if compras else None}


def riesgo_del_grupo(perfil: pf.Perfil, ids: list[int]) -> dict | None:
    """La parte del grupo que estaba En riesgo o Perdido en el mes del perfil, sobre los del grupo que están en ese
    perfil. None si no está ninguno."""
    en = [reglas2.ESTADOS.index(x) for x in EN_RIESGO]
    con = riesgo = 0
    for x in ids:
        i = perfil.posicion(x)
        if i is None:
            continue
        con += 1
        riesgo += perfil.estado[i] in en
    return {"pct": round(100 * riesgo / con, 1), "clientes": riesgo, "de": con} if con else None


async def medir_grupos(db: AsyncSession, mes: date, lados: dict[str, list[int]], perfiles_: dict[date, pf.Perfil]) -> dict:
    """Venta, clientes, frecuencia, ticket y riesgo de cada lado, contra los mismos clientes un año antes, con la
    variación de cada uno. El riesgo: la parte en En riesgo o Perdido (del perfil del mes y del de hace un año) y la
    probabilidad promedio de Valentina («Estimación», sin variación). Una consulta."""
    from app.services.clientes_vip_gestion import RIESGO_ALTO  # noqa: PLC0415

    anterior = sumar_meses(mes, -12)
    factor = dias_del_mes(mes) / dias_del_mes(anterior)
    fila = (await db.execute(text(_COMPARAR), {"a": lados.get("A", []), "b": lados.get("B", []), "mes": mes,
                                               "anterior": anterior, "alto": RIESGO_ALTO})).scalar_one()
    if isinstance(fila, (str, bytes)):
        import json  # noqa: PLC0415

        fila = json.loads(fila)
    por: dict[tuple[str, str], tuple[int, int, int]] = {}
    for lado, m, v, n, t in fila.get("meses") or []:
        por[(lado, str(m)[:7])] = (int(v or 0), int(n or 0), int(t or 0))
    val = {lado: (int(n or 0), float(p) if p is not None else None, int(alto or 0))
           for lado, n, p, alto in fila.get("valentina") or []}
    esp = {lado: (int(s or 0), int(n or 0)) for lado, s, n in fila.get("esperada") or []}
    salida = {}
    for lado, ids in lados.items():
        a = por.get((lado, mes.strftime("%Y-%m")), (0, 0, 0))
        b = por.get((lado, anterior.strftime("%Y-%m")), (0, 0, 0))
        ahora, antes = _medidas(len(ids), *a), _medidas(len(ids), *b, factor=factor)
        r1 = riesgo_del_grupo(perfiles_[mes], ids) if mes in perfiles_ else None
        r0 = riesgo_del_grupo(perfiles_[anterior], ids) if anterior in perfiles_ else None
        n_val, prob, alto = val.get(lado, (0, None, 0))
        salida[lado] = {
            "clientes_del_grupo": len(ids),
            "venta": {"ahora": ahora["venta"], "antes": antes["venta"], "variacion": _var(ahora["venta"], antes["venta"])},
            "clientes": {"ahora": ahora["clientes"], "antes": antes["clientes"],
                         "variacion": _var(ahora["clientes"], antes["clientes"])},
            "frecuencia": {"ahora": ahora["frecuencia"], "antes": antes["frecuencia"],
                           "variacion": _var(ahora["frecuencia"], antes["frecuencia"])},
            "ticket": {"ahora": ahora["ticket"], "antes": antes["ticket"], "variacion": _var(ahora["ticket"], antes["ticket"])},
            "riesgo": {"ahora": r1, "antes": r0,
                       "puntos": round(r1["pct"] - r0["pct"], 1) if r1 and r0 else None,
                       "valentina": {"probabilidad_promedio": round(prob, 3) if prob is not None else None,
                                     "alto_riesgo": alto, "con_analisis": n_val, "es_estimacion": True}},
            "venta_esperada": {"total": esp.get(lado, (0, 0))[0], "clientes": esp.get(lado, (0, 0))[1],
                               "es_estimacion": True},
        }
    return {"mes": mes.strftime("%Y-%m"), "anterior": anterior.strftime("%Y-%m"), "factor_dias": round(factor, 4),
            "lados": salida}


async def comparar(db: AsyncSession, mes: date | None, fa: Filtro, fb: Filtro, puede_cargar: bool = False) -> dict:
    """«Comparar dos grupos» lado a lado (por ejemplo Ecommerce contra Salón): venta, clientes, frecuencia, ticket y
    riesgo de cada uno, con su variación contra un año antes (los mismos clientes), y cuántos comparten si se pisan.
    No se guarda (una consulta, unos 50 a 100 ms)."""
    # Sin perfil, el motivo habla del filtro si alguno de los dos grupos tiene uno.
    mes, ultimo, p, pos_a = await grupo(db, mes, fa, puede_cargar, filtrado=not (fa.vacio() and fb.vacio()))
    pos_b = await posiciones_en_la_base(db, p, fb)
    ids_a, ids_b = [p.ids[i] for i in pos_a], [p.ids[i] for i in pos_b]
    anterior = sumar_meses(mes, -12)
    pfs = {mes: p, **(await perfiles(db, [anterior]))}
    medido = await medir_grupos(db, mes, {"A": ids_a, "B": ids_b}, pfs)
    if mes != ultimo:  # la venta esperada es la del mes que viene: solo con el último mes cargado
        for lado in medido["lados"].values():
            lado["venta_esperada"] = None
    comparten = len(set(pos_a) & set(pos_b))
    return {
        **medido,
        "a": describir(fa, p, len(ids_a), mes, ultimo), "b": describir(fb, p, len(ids_b), mes, ultimo),
        "comparten": comparten,
        "aviso_comparten": (f"Los dos grupos comparten {_miles(comparten)} clientes: lo de esos clientes está en los dos "
                            "lados." if comparten else None),
        "riesgo_antes_disponible": anterior in pfs,
        "definiciones": {
            "frecuencia": "Compras por cliente que compró en el mes (lo de hace un año, llevado a los días de ahora).",
            "ticket": "Gasto por compra.",
            "riesgo": "La parte del grupo que está En riesgo o Perdido ese mes (y la de los mismos clientes hace un "
                      "año). La probabilidad de Valentina es una estimación: va sin variación.",
            "mismos_clientes": "El grupo se arma con cómo estaban en el mes; lo de hace un año es de esos mismos "
                               "clientes.",
            "esperada": DEFINICION_ESPERADA,
        },
    }


async def como_viene(db: AsyncSession, mes: date | None, f: Filtro) -> dict:
    """Para Valentina: cómo viene un grupo contra un año antes, su perfil y sus predicciones. Solo totales y
    porcentajes: nunca un id ni datos de un cliente; con menos de GRUPO_CHICO clientes, sin montos."""
    mes, ultimo, p, pos = await grupo(db, mes, f)
    ids = [p.ids[i] for i in pos]
    anterior = sumar_meses(mes, -12)
    base = {"grupo": texto(f, p.sucursales), "mes": mes.strftime("%Y-%m"), "anterior": anterior.strftime("%Y-%m"),
            "sobre": sobre_cuantos(len(ids), len(p), mes, not f.vacio()), "clientes_del_grupo": len(ids),
            "avisos": avisos(f, mes, ultimo)}
    if len(ids) < GRUPO_CHICO:
        # Con pocos clientes, cualquier número del grupo (la variación, la frecuencia, el riesgo, la probabilidad, el
        # reparto al 100%) es el de esos clientes: solo cuántos son. Ni siquiera se consulta la base.
        return {**base, "grupo_chico": True,
                "aviso": AVISO_GRUPO_CHICO}
    pfs = {mes: p, **(await perfiles(db, [anterior]))}
    lado = (await medir_grupos(db, mes, {"A": ids}, pfs))["lados"]["A"]
    reparto = perfil_del_grupo(p, pos)
    return {
        **base, "grupo_chico": False,
        "venta": lado["venta"], "clientes_que_compraron": lado["clientes"], "frecuencia": lado["frecuencia"],
        "ticket": lado["ticket"], "riesgo": lado["riesgo"],
        "venta_esperada_del_mes_que_viene": lado["venta_esperada"] if mes == ultimo else None,
        "perfil": {d: ({"con_dato": x["con_dato"], "valores": [{"valor": v["valor"], "pct": v["pct"]}
                                                               for v in x["valores"][:8]]}
                       if "valores" in x else x)
                   for d, x in reparto.items() if d != "clientes"},
    }
