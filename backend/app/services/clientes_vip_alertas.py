"""Clientes VIP: las alertas del lado de la API (30/12/2026). Lee lo que dejó el trabajo aparte y lo sirve; sin numpy.

El trabajo (app/jobs/vip_etapa6.py, que="alertas") calcula a todos los clientes contra su propia historia después de cada
carga y guarda, en vip_calculo («alertas»), los totales sin números de cliente, y en vip_por_cliente, lo de cada uno:
«alertas:AAAA-MM» (cómo estaba en cada mes) y «alertas:categorias» (sus categorías, para la ficha). Acá solo se lee, se
suma y se ordena: los totales, las listas y la ficha salen del mismo lugar y no pueden decir cosas distintas.

Los blobs quedan en memoria del proceso mientras no cambien (se compara la fecha en que se guardaron): abrir fichas no
vuelve a bajar nada de la base.
"""
from __future__ import annotations

from datetime import date

from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.clientes_vip import VipCliente, VipClienteMes
from app.services import clientes_vip_alertas_reglas as r
from app.services.clientes_vip_filtro import GRUPO_CHICO
from app.services.vip_resumenes import perfil as pf

CLAVE = "alertas"
CATEGORIAS = "alertas:categorias"
CACHE_MAX = 6               # el último mes, el anterior, las categorías y alguno que se esté mirando
SUBE, BAJA = 1.25, 0.75     # una categoría «sube» o «baja»: 25% más o menos que lo que compraba por mes
MINIMO_CATEGORIA = 100      # por debajo de $ 100 por mes, un cambio de categoría no dice nada
# Los grupos que no son una alerta sino un movimiento: contra el mes anterior.
MOVIMIENTOS = ("entraron", "siguen", "salieron", "recuperados")
ESTADO = "est:"             # «est:su_pausa», «est:crece»…: los clientes en ese estado
SIN_CALCULAR = ("Acá va: quiénes están en alerta y por qué. Se está calculando con lo cargado; aparece solo cuando termina.")

_cache: dict[str, tuple] = {}


class NoHay(ValueError):
    """No hay alertas calculadas (o de ese mes)."""


class Mes:
    """Las alertas de todos los clientes en un mes."""

    def __init__(self, blob: bytes):
        self.meta, self.c = pf.desempaquetar(blob)
        self.mes: str = self.meta["mes"]
        self.abs = int(self.mes[:4]) * 12 + int(self.mes[5:7]) - 1
        self.categorias: list[str] = self.meta["categorias"]
        self._donde: dict[int, int] | None = None

    def __len__(self) -> int:
        return len(self.c["ids"])

    def posicion(self, id_cliente: int) -> int | None:
        if self._donde is None:
            self._donde = {x: i for i, x in enumerate(self.c["ids"])}
        return self._donde.get(id_cliente)

    def numeros(self, i: int) -> dict:
        """Los números del cliente en la posición i, con el nombre que esperan las frases."""
        c = self.c
        k = c["cat"][i]
        return {"mes": self.abs, "categoria": self.categorias[k] if k >= 0 else None,
                **{n: c[n][i] for n in ("pausa", "pausa_antes", "promedio", "ahora", "anio_antes", "dias_ahora", "dias_antes",
                                        "cat_antes", "cat_ahora")}}

    def corta(self, i: int) -> dict:
        """Lo de una fila de la lista: el estado, la alerta que manda con su motivo y la plata."""
        tipos = r.tipos_de(self.c["tipos"][i])
        salida = {"estado": r.ESTADOS[self.c["estado"][i]], "tipos": tipos, "mes": self.mes}
        if tipos:
            n = self.numeros(i)
            salida |= {"plata": self.c["plata"][i], "desde": r.mes_de_abs(self.c["desde"][i]),
                       "motivo": r.frase(tipos[0], n), "datos": _datos(tipos[0], n)}
        return salida


def _datos(tipo: str, n: dict) -> dict:
    """Los números de una frase, para que la pantalla la arme en su idioma."""
    if tipo == "pausa":
        return {k: n[k] for k in ("pausa", "pausa_antes", "promedio")}
    if tipo == "mes":
        return {"mes": r.mes_de_abs(n["mes"]), "mes_antes": r.mes_de_abs(n["mes"] - 12), "ahora": n["ahora"],
                "anio_antes": n["anio_antes"]}
    if tipo == "dias":
        return {"dias_ahora": n["dias_ahora"] / 10, "dias_antes": n["dias_antes"] / 10}
    return {k: n[k] for k in ("categoria", "cat_antes", "cat_ahora")}


def _plata(tipo: str, n: dict) -> int | None:
    """Lo que falta por mes por esa alerta (la de los días no tiene plata propia: es la del cliente)."""
    if tipo == "pausa":
        return n["promedio"]
    if tipo == "mes":
        return max(0, n["promedio"] - n["ahora"])
    if tipo == "categoria":
        return max(0, n["cat_antes"] - n["cat_ahora"])
    return None


async def _blob(db: AsyncSession, clave: str, armar):
    """Un blob de vip_por_cliente ya leído, del caché si es el mismo que está guardado."""
    try:
        async with db.begin_nested():
            sello = (await db.execute(text("SELECT created_at, huella, bytes FROM vip_por_cliente WHERE clave = :c"),
                                      {"c": clave})).first()
            if sello is None:
                return None
            sello = tuple(sello)
            guardado = _cache.get(clave)
            if guardado is not None and guardado[0] == sello:
                return guardado[1]
            datos = await db.scalar(text("SELECT datos FROM vip_por_cliente WHERE clave = :c"), {"c": clave})
    except SQLAlchemyError:
        return None                 # la tabla todavía no está
    if datos is None:
        return None
    x = armar(bytes(datos))
    _cache.pop(clave, None)
    while len(_cache) >= CACHE_MAX:
        _cache.pop(next(iter(_cache)))
    _cache[clave] = (sello, x)
    return x


async def calculado(db: AsyncSession) -> dict | None:
    """Los totales guardados (sin ids), o None si nunca se calculó."""
    from app.services.clientes_vip_tienda import leer_calculo  # noqa: PLC0415

    calc = await leer_calculo(db, CLAVE)
    return (calc or {}).get("datos")


async def del_mes(db: AsyncSession, mes: str | None = None) -> Mes | None:
    """Las alertas de un mes (AAAA-MM) o del último calculado. None si no hay."""
    if mes is None:
        mes = ((await calculado(db)) or {}).get("mes")
        if mes is None:
            return None
    return await _blob(db, f"alertas:{mes}", Mes)


async def del_mes_o_el_ultimo(db: AsyncSession, mes: str | None) -> Mes | None:
    x = await del_mes(db, mes) if mes else None
    return x if x is not None else await del_mes(db)


def _mes_anterior(x: Mes) -> str:
    return r.mes_de_abs(x.abs - 1)


# ---------------------------------------------------------------------------
# Los totales
# ---------------------------------------------------------------------------

def _suma(x: Mes, pos) -> dict:
    p = x.c["plata"]
    return {"clientes": len(pos), "plata": sum(p[i] for i in pos)}


def _movimiento(x: Mes, antes: Mes | None, pos) -> dict[str, tuple[Mes, list[int]]] | None:
    """Quiénes entraron, siguen, salieron y volvieron a comprar como siempre, contra el mes anterior. Las posiciones de
    los que salieron son las del mes anterior (la plata que se había perdido)."""
    if antes is None:
        return None
    t, t0 = x.c["tipos"], antes.c["tipos"]
    salida: dict[str, tuple[Mes, list[int]]] = {m: (x if m in ("entraron", "siguen") else antes, []) for m in MOVIMIENTOS}
    ids = x.c["ids"]
    for i in pos:
        j = antes.posicion(ids[i])
        era = j is not None and t0[j] > 0
        if t[i]:
            salida["siguen" if era else "entraron"][1].append(i)
        elif era:
            salida["salieron"][1].append(j)
            if max(x.c["ahora"][i], x.c["hoy"][i]) >= r.BAJA * antes.c["promedio"][j]:
                salida["recuperados"][1].append(j)
    return salida


def totales(x: Mes, antes: Mes | None, pos: list[int] | None = None) -> dict:
    """Los mismos totales que guarda el trabajo, de un grupo de clientes (el filtro general). Pura."""
    pos = range(len(x)) if pos is None else pos
    t, e = x.c["tipos"], x.c["estado"]
    sin = r.ESTADO["sin_compras"]
    en = [i for i in pos if t[i]]
    mov = _movimiento(x, antes, pos)
    return {
        "mes": x.mes, "clientes": sum(1 for i in pos if e[i] != sin), "alerta": _suma(x, en),
        "tipos": {n: _suma(x, [i for i in en if t[i] & b]) for n, b in r.BIT.items()},
        "principal": {n: _suma(x, [i for i in en if r.tipos_de(t[i])[0] == n]) for n in r.TIPOS},
        "estados": {n: sum(1 for i in pos if e[i] == k) for k, n in enumerate(r.ESTADOS)},
        **({"movimiento": {m: _suma(de, ps) for m, (de, ps) in mov.items()}} if mov is not None else {}),
    }


def _sin_plata(x):
    """Los totales de un grupo de menos de 10 clientes: cuántos son y nada de montos (la regla de todo el informe). Pura."""
    if isinstance(x, dict):
        return {k: None if k == "plata" else _sin_plata(v) for k, v in x.items()}
    return x


def _sin_plata_de_pocos(x):
    """Lo mismo, fila por fila: un número de 1 a 9 clientes va sin montos aunque el grupo sea grande. Pura."""
    if isinstance(x, list):
        return [_sin_plata_de_pocos(v) for v in x]
    if not isinstance(x, dict):
        return x
    pocos = "plata" in x and 0 < (x.get("clientes") or 0) < GRUPO_CHICO
    return {k: None if pocos and k == "plata" else _sin_plata_de_pocos(v) for k, v in x.items()}


def _grupos(tot: dict) -> list[dict]:
    """Los grupos para accionar, con la forma de los del informe (clientes_vip_gestion.gestion)."""
    todos = [(r.TODAS, tot["alerta"]), *((t, tot["tipos"][t]) for t in r.TIPOS)]
    return [{"clave": r.GRUPO + t, "nombre": r.nombre_del_grupo(t), "clientes": s["clientes"], "venta_en_juego": s["plata"],
             "accion": que_hacer_con_el_grupo(t), "regla": regla_del_grupo(t), "falta": None} for t, s in todos]


def que_hacer_con_el_grupo(tipo: str) -> str:
    if tipo == r.TODAS:
        return "Empezar por los que más plata dejan de gastar: cada ficha dice el motivo y qué ofrecerle."
    if tipo == "categoria":
        return "Un cupón de la categoría que dejó cada uno (está en su ficha)."
    return r.QUE_HACER[tipo].format(categoria="", nombre="")


def regla_del_grupo(tipo: str) -> str:
    cuando = r.QUE_ES_LA_PLATA
    if tipo == r.TODAS:
        return "Tienen por lo menos una de las cuatro alertas en el último mes cerrado. En juego, por mes. " + cuando
    return r.REGLAS[tipo] + " En juego, por mes. " + cuando


async def resumen(db: AsyncSession, mes: str | None = None, ids: list[int] | None = None) -> dict:
    """Todo lo de las alertas para la pantalla, sin números de cliente. Con `ids` (el filtro general), lo de ese grupo:
    las categorías y las sucursales que más pierden van solo sin filtro."""
    from app.services.vip_etapa6 import servicio  # noqa: PLC0415

    calculo = await servicio.estado(db, CLAVE)
    datos = await calculado(db)
    base = {"calculo": calculo, "nombres": r.NOMBRES, "reglas_de_alerta": r.REGLAS, "que_es_la_plata": r.QUE_ES_LA_PLATA,
            "no_es_dejar_de_ser_vip": r.NO_ES_DEJAR_DE_SER_VIP}
    if datos is None:
        return {**base, "aca_va": SIN_CALCULAR}
    if datos.get("aca_va"):
        return {**base, "aca_va": datos["aca_va"], "meses": datos.get("meses") or []}
    por_mes = {m["mes"]: m for m in datos["meses"]}
    x = None
    elegido = mes if mes in por_mes else datos["mes"]
    if ids is None:
        tot = por_mes[elegido]
    else:
        x = await del_mes(db, elegido)
        if x is None:
            return {**base, "aca_va": SIN_CALCULAR}
        antes = await del_mes(db, _mes_anterior(x))
        tot = totales(x, antes, sorted(p for p in (x.posicion(i) for i in ids) if p is not None))
        if len(ids) < GRUPO_CHICO:
            tot = _sin_plata(tot)
    tot = _sin_plata_de_pocos(tot)
    solo_del_ultimo = ids is None and elegido == datos["mes"]
    return {
        **base, "mes": elegido, "ultimo": datos["mes"], "mes_abierto": datos.get("mes_abierto"),
        "primer_mes": datos.get("primer_mes"), "filtrado": ids is not None, "totales": tot, "grupos": _grupos(tot),
        "historia": _sin_plata_de_pocos([{"mes": m["mes"], "alerta": m["alerta"], "tipos": m["tipos"],
                                          "movimiento": m.get("movimiento")} for m in datos["meses"]]) if ids is None else None,
        "categorias": _sin_plata_de_pocos(datos["categorias"]) if solo_del_ultimo else None,
        "sucursales": _sin_plata_de_pocos(datos["sucursales"]) if solo_del_ultimo else None,
        "no_vinieron": datos.get("no_vinieron") or [], "prueba": datos.get("prueba"), "calculado": datos.get("calculado"),
    }


# ---------------------------------------------------------------------------
# Las listas
# ---------------------------------------------------------------------------

def _leer_categorias(blob: bytes) -> tuple[dict, dict]:
    return pf.desempaquetar(blob)


async def ids_de(db: AsyncSession, que: str, mes: str | None = None) -> tuple[Mes, list[int]]:
    """Los clientes de un número de la pantalla, los de más plata primero, y el mes de donde salen. `que`: «todas», una
    alerta (pausa, mes, dias, categoria), un movimiento (entraron, siguen, salieron, recuperados), un estado
    («est:su_pausa»), «cat:<categoría>» o «suc:<sucursal>». NoHay si no existe o no está calculado."""
    x = await del_mes_o_el_ultimo(db, mes)
    if x is None:
        raise NoHay(SIN_CALCULAR)
    ids, t, plata = x.c["ids"], x.c["tipos"], x.c["plata"]
    if que in MOVIMIENTOS:
        mov = _movimiento(x, await del_mes(db, _mes_anterior(x)), range(len(x)))
        if mov is None:
            raise NoHay("Ese movimiento se compara con el mes anterior, y ese mes no está calculado")
        de, pos = mov[que]
        ids, plata = de.c["ids"], de.c["plata"]
    elif que == r.TODAS or que in r.BIT:
        bit = r.BIT.get(que, 255)
        pos = [i for i in range(len(x)) if t[i] & bit]
    elif que.startswith(ESTADO) and que[len(ESTADO):] in r.ESTADO:
        k = r.ESTADO[que[len(ESTADO):]]
        plata = x.c["promedio"]
        pos = [i for i in range(len(x)) if x.c["estado"][i] == k]
    elif que.startswith("suc:"):
        de_la_sucursal = set((await db.execute(select(VipCliente.id_cliente).where(VipCliente.sucursal == que[4:]))).scalars())
        pos = [i for i in range(len(x)) if t[i] and ids[i] in de_la_sucursal]
    elif que.startswith("cat:"):
        guardado = await _blob(db, CATEGORIAS, _leer_categorias)
        if guardado is None or guardado[0]["mes"] != x.mes or que[4:] not in guardado[0]["categorias"]:
            raise NoHay("Esa categoría no tiene clientes en alerta en ese mes")
        meta, c = guardado
        k = meta["categorias"].index(que[4:])
        falta = {}
        for i in range(len(c["ids"])):
            for j in range(c["corte"][i], c["corte"][i + 1]):
                if c["cat"][j] == k and c["es"][j]:
                    falta[c["ids"][i]] = c["antes"][j] - c["ahora"][j]
        return x, sorted(falta, key=lambda i: (-falta[i], i))
    else:
        raise NoHay("Ese grupo de alertas no existe")
    pos.sort(key=lambda i: (-plata[i], ids[i]))
    return x, [ids[i] for i in pos]


# ---------------------------------------------------------------------------
# Un cliente
# ---------------------------------------------------------------------------

def _que_paso(antes: int, ahora: int, meses: int) -> str:
    """Qué pasó con una categoría: la dejó, bajó, igual, subió o es nueva. Pura."""
    if ahora <= 0:
        return "dejo"
    if meses == 0:
        return "nueva"
    if max(antes, ahora) < MINIMO_CATEGORIA:
        return "igual"
    if ahora >= SUBE * antes:
        return "subio"
    return "bajo" if ahora <= BAJA * antes else "igual"


async def de_un_cliente(db: AsyncSession, id_cliente: int) -> dict:
    """Lo de la ficha: su estado con el motivo, sus categorías, su puesto entre los VIP y cómo compran los parecidos."""
    datos = await calculado(db)
    x = await del_mes(db, datos["mes"]) if datos and datos.get("mes") else None
    i = x.posicion(id_cliente) if x is not None else None
    if i is None:
        return {"aca_va": (datos or {}).get("aca_va") or SIN_CALCULAR}
    n = x.numeros(i)
    tipos = r.tipos_de(x.c["tipos"][i])
    guardado = await _blob(db, CATEGORIAS, _leer_categorias)
    categorias, dejo, historia, meta = [], [], [], {}
    if guardado is not None and guardado[0]["mes"] == x.mes:
        meta, c = guardado
        for j in range(c["corte"][i], c["corte"][i + 1]):
            k = c["cat"][j]
            categorias.append({
                "nombre": meta["categorias"][k], "antes": c["antes"][j], "ahora": c["ahora"][j],
                "anio": c["anio"][j] if meta["hay_anio"][k] else None, "meses": c["meses"][j],
                "que": _que_paso(c["antes"][j], c["ahora"][j], c["meses"][j]), "alerta": bool(c["es"][j])})
        categorias.sort(key=lambda y: (-max(y["antes"], y["ahora"]), y["nombre"]))
        for j in range(c["s_corte"][i], c["s_corte"][i + 1]):
            nombre, k = meta["subcategorias"][c["s_id"][j]]
            dejo.append({"nombre": nombre, "categoria": meta["categorias"][k], "por_mes": c["s_venta"][j],
                         "meses": c["s_meses"][j], "ultimo": r.mes_de_abs(c["s_ultimo"][j])})
        historia = [{"mes": m, "tipos": r.tipos_de(c[f"h{h}"][i])} for h, m in enumerate(meta["historia"])]
    # Lo que más compraba: la categoría que nombra el cupón.
    mas = max(categorias, key=lambda y: y["antes"], default=None)
    principal = mas["nombre"] if mas and mas["antes"] > 0 else None
    alertas = [{"tipo": t, "nombre": r.NOMBRES[t], "motivo": r.frase(t, n), "datos": _datos(t, n), "plata": _plata(t, n),
                "que_hacer": r.que_hacer(t, n, principal), "regla": r.REGLAS[t]} for t in tipos]
    return {
        "mes": x.mes, "mes_abierto": datos.get("mes_abierto"), "estado": r.ESTADOS[x.c["estado"][i]],
        "nombre_estado": r.NOMBRES_ESTADO[r.ESTADOS[x.c["estado"][i]]], "alertas": alertas,
        "desde": r.mes_de_abs(x.c["desde"][i]) if tipos else None, "plata": x.c["plata"][i] if tipos else 0,
        "promedio": n["promedio"], "ahora": n["ahora"], "pausa": n["pausa"], "pausa_antes": n["pausa_antes"],
        "categoria_principal": principal, "categorias": categorias, "meses_de_antes": meta.get("meses_de_antes"),
        "no_vinieron": meta.get("no_vinieron") or [], "dejo_de_comprar": dejo, "historia": historia,
        **(await _contra_los_demas(db, id_cliente, x.mes, datos.get("parecidos") or {})),
        "que_es_la_plata": r.QUE_ES_LA_PLATA, "no_es_dejar_de_ser_vip": r.NO_ES_DEJAR_DE_SER_VIP,
    }


async def _contra_los_demas(db: AsyncSession, id_cliente: int, mes: str, parecidos: dict) -> dict:
    """Su puesto por lo que gastó en los 12 meses hasta `mes`, y la mediana de los que gastan parecido."""
    fin = date(int(mes[:4]), int(mes[5:7]), 1)
    desde = date(fin.year - 1 + fin.month // 12, fin.month % 12 + 1, 1)
    m = VipClienteMes
    gasto = (select(m.id_cliente, func.sum(m.venta).label("v")).where(m.mes >= desde, m.mes <= fin)
             .group_by(m.id_cliente).subquery())
    suyo = await db.scalar(select(gasto.c.v).where(gasto.c.id_cliente == id_cliente)) or 0
    total, mas = (await db.execute(select(func.count(), func.count().filter(gasto.c.v > suyo)).select_from(gasto)
                                   .where(gasto.c.v > 0))).one()
    salida: dict = {"puesto": mas + 1 if suyo > 0 else None, "de": total, "gasto_12m": int(suyo), "parecidos": None}
    if suyo > 0 and parecidos.get("cortes"):
        q = sum(1 for c in parecidos["cortes"] if suyo >= c)
        salida["parecidos"] = {"quinto": q + 1, **parecidos["quintos"][q]}
    return salida
