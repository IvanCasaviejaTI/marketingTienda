"""Clientes VIP, etapa 6, parte 3 (tarjeta #16): el cruce de solo lectura con Salesforce Marketing Cloud.

Nuestro número de cliente no coincide con ningún id de Salesforce; el cruce va por documento (la cédula pasada a HMAC de
los dos lados, ver clientes_vip_documento.py). La sincronización (`sincronizar`, en segundo plano, con su propio
candado: no ocupa el turno de los trabajos pesados):

1. Lee los socios de Loyalty con la marca VIP (V_VIPClient__c = true).
2. Lee sus contactos de a 400: V_Document__c, V_DocumentCountry__c, _ContactKey, V_ExternalId__c y Birthdate.
3. Pasa cada documento a hash en memoria y cruza con los nuestros. Manda V_Document__c; solo si no cruza por ahí, se
   prueba _ContactKey y después V_ExternalId__c (Ivan dijo que el id de contacto sale de la cédula, pero no se sabe
   cómo), y esos dos solo si son un número (a lo sumo con un prefijo de letras, «UY-»): un Id de Salesforce como
   «0035f00000AbCdEFAB» no es una cédula (sacarle los dígitos daría un número cualquiera). Los campos no se juntan:
   el primero que cruza manda. Un cruce que no es 1 a 1 se descarta y se cuenta como «ambiguo».
   Los documentos se descartan: no se guardan en ningún lado.
4. Guarda, de cada cliente que cruzó, el Id del socio (un seudónimo: hace falta para leer sus tickets) y la marca VIP;
   completa el año de nacimiento solo donde el archivo de Fidelidad no lo trae (el archivo manda; del saludo no se
   deduce el sexo).
5. Con VIP_SFMC_MESES_TICKETS (2 por defecto), suma los tickets de esos socios en los últimos meses CERRADOS (el de hoy
   está a medias), con el mes en hora de Montevideo, y mide qué parte de la venta VIP de esos meses está en Salesforce:
   una «Estimación» con rango (el total de los tickets puede venir con IVA y la venta VIP es sin IVA). Con menos de 10
   clientes en un mes, solo cuántos son. De las líneas lee una muestra de hasta 200 tickets, solo para medir.
6. Lo que queda (vip_calculo, «salesforce:cruce») son conteos: nunca un documento ni un id. De los nuestros se cuenta
   por separado: con la marca (cruzaron), sin cédula cargada (de esos no se sabe nada) y con cédula pero sin cruce
   (como solo se leen los socios con la marca VIP, puede ser un socio sin la marca o un contacto sin el documento).

Hay un tope de páginas (VIP_SFMC_PAGINAS_MAX): si se llega, la corrida dice «parcial». Corre sola una vez por día solo
si VIP_SFMC_AUTO está prendido (apagado por defecto).
"""
from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.connectors import sfmc_lectura as sf
from app.services import clientes_vip_documento as documento
from app.services import clientes_vip_persona as persona

logger = logging.getLogger(__name__)

MUESTRA_LINEAS = 200
GRUPO_CHICO = 10
# El aviso de un mes con pocos clientes (con código en vip_textos: la pantalla lo traduce).
AVISO_GRUPO_CHICO = f"Menos de {GRUPO_CHICO} clientes en el mes: solo cuántos son."
IVA_MIN, IVA_MAX = 1.00, 1.22
# El mismo texto en todas partes (Loyalty, Datos y la ficha): qué falta y quién lo hace, sin nombres del servidor.
SIN_CONFIGURAR = "Acá va: falta conectar Salesforce (Marketing Cloud), solo para leer; lo conecta Ivan."
SIN_CEDULA = ("Acá va: falta la cédula de este cliente para cruzarlo con Salesforce; la pasa Fidelidad («Cédulas», en "
              "Cargar archivo).")
CEDULA_SIN_CRUCE = ("Tiene la cédula cargada, pero no cruzó con ningún socio de Loyalty con la marca VIP: puede ser un "
                    "socio sin la marca o un contacto sin el documento en Salesforce (solo se leen los socios con la "
                    "marca).")
REGLA_TICKETS = ("Estimación: el total de los tickets de Salesforce puede venir con IVA y la venta VIP es sin IVA, así que "
                 "la parte de la venta VIP que está en los tickets va como rango (el total sin IVA entre ÷ 1,22 y ÷ 1,00). "
                 "Solo meses cerrados, en hora de Montevideo, sin los tickets revertidos y de los clientes que cruzaron. "
                 "Con menos de 10 clientes en un mes, solo cuántos son.")
REGLA_MARCA = ("Solo se leen los socios de Loyalty con la marca VIP. De los nuestros: con la marca, los que cruzaron; sin "
               "cédula, no se sabe nada; con cédula y sin cruce, puede ser un socio sin la marca o un contacto sin el "
               "documento en Salesforce.")
CAMPOS = ("documento", "contact_key", "external_id")

_estado: dict = {"corriendo": False}
_tareas: set[asyncio.Task] = set()


# Textos fijos que la pantalla traduce con su código (vip_textos.py, pedido #43).
AVISO_CAMBIO_LA_CLAVE = ("Cambió la clave de las cédulas desde la última sincronización: hay que volver a subir las cédulas y "
                         "a sincronizar.")


def _settings():
    from app.core.config import settings  # noqa: PLC0415

    return settings


def _sesion():
    from app.core.database import AsyncSessionLocal  # noqa: PLC0415

    return AsyncSessionLocal()


def _numero(texto: str | None) -> str | None:
    """Un id que es un número (con puntos, guiones o espacios, como se escribe una cédula; a lo sumo con un prefijo de 1
    a 4 letras adelante, como «UY-» o «CI»), de 6 a 8 dígitos: puede ser una cédula. Un id con letras entreveradas (un
    Id de Salesforce, «0035f00000AbCdEFAB») no: sacarle los dígitos daría un número cualquiera."""
    t = (texto or "").strip()
    if not t or re.fullmatch(r"(?:[A-Za-z]{1,4}[-_ ]?)?[\d.\-\s]+", t) is None:
        return None
    d = re.sub(r"\D", "", t).lstrip("0")
    return d if 6 <= len(d) <= 8 else None


def mes_en_montevideo(texto: str | None) -> str | None:
    """«AAAA-MM» de una fecha y hora de Marketing Cloud, en hora de Montevideo (un ticket del 31 a las 22 de Montevideo
    es la 1 del día siguiente en UTC: con el mes cortado en UTC, caería en el mes que viene). Acepta ISO (con Z o con
    la diferencia horaria) y «M/D/AAAA h:mm:ss AM». Sin zona horaria, se toma como viene."""
    from app.core.alcance import URUGUAY  # noqa: PLC0415

    t = (texto or "").strip()
    if not t:
        return None
    try:
        dt = datetime.fromisoformat(t.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = datetime.strptime(t, "%m/%d/%Y %I:%M:%S %p")
        except ValueError:
            return t[:7] if re.match(r"\d{4}-\d{2}", t) else None
    if dt.tzinfo is not None:
        dt = dt.astimezone(URUGUAY)
    return dt.strftime("%Y-%m")


def _trozos(xs: list, n: int):
    for i in range(0, len(xs), n):
        yield xs[i:i + n]


def cruzar(contactos: list[dict], nuestros: dict[str, set[int]], clave: str) -> tuple[dict[int, dict], dict]:
    """Del lado de Salesforce (cada contacto con su documento y sus ids) al nuestro (hash → ids). Devuelve
    ({id_cliente: {"contacto", "campo"}}, conteos). Solo los cruces 1 a 1; el resto se cuenta como ambiguo. Puro."""
    conteos = {"contactos": len(contactos), "sin_documento": 0, "documento_invalido": 0, "ambiguos": 0,
               "por_campo": {c: 0 for c in CAMPOS}}
    candidatos: dict[str, tuple[set[int], str]] = {}
    for c in contactos:
        ids: set[int] = set()
        campo = None
        doc = (c.get("V_Document__c") or "").strip()
        valores = [("documento", doc, c.get("V_DocumentCountry__c")),
                   ("contact_key", _numero(c.get("_ContactKey")), None),
                   ("external_id", _numero(c.get("V_ExternalId__c")), None)]
        if not doc:
            conteos["sin_documento"] += 1
        # En orden: el documento manda; los otros dos, solo si por el documento no cruzó (nunca se juntan: un número
        # de otro campo que coincide por casualidad con otra cédula no vuelve «ambiguo» un cruce bueno).
        for nombre, valor, pais in valores:
            if not valor:
                continue
            try:
                hs, _nota = documento.hashes(valor, clave, pais)
            except documento.DocumentoInvalido:
                if nombre == "documento":
                    conteos["documento_invalido"] += 1
                continue
            encontrados = set().union(*(nuestros.get(h, set()) for h in hs))
            if encontrados:
                ids, campo = encontrados, nombre
                break
        if ids:
            candidatos[c["Id"]] = (ids, campo)
    por_id: dict[int, set[str]] = {}
    for cid, (ids, _campo) in candidatos.items():
        for i in ids:
            por_id.setdefault(i, set()).add(cid)
    salida: dict[int, dict] = {}
    for cid, (ids, campo) in candidatos.items():
        if len(ids) != 1 or len(por_id[next(iter(ids))]) != 1:
            conteos["ambiguos"] += 1
            continue
        i = next(iter(ids))
        salida[i] = {"contacto": cid, "campo": campo}
        conteos["por_campo"][campo] += 1
    return salida, conteos


async def _nuestros(db) -> dict[str, set[int]]:
    salida: dict[str, set[int]] = {}
    for i, h in (await db.execute(text("SELECT id_cliente, doc_hash FROM vip_cliente_documento"))).all():
        salida.setdefault(h, set()).add(int(i))
    return salida


def _meses_recientes(n: int, hoy: date) -> list[date]:
    """Los últimos n meses CERRADOS (sin el de hoy, que está a medias)."""
    primero = date(hoy.year, hoy.month, 1)
    salida = []
    for k in range(n, 0, -1):
        a = primero.year * 12 + primero.month - 1 - k
        salida.append(date(a // 12, a % 12 + 1, 1))
    return salida


def tickets_por_mes(por_mes: dict[str, dict], nuestra: dict[str, int]) -> list[dict]:
    """Los tickets de cada mes (cerrado) de los socios que cruzaron, al lado de la venta VIP de esos clientes. La parte
    de la venta VIP que está en los tickets es una «Estimación» con rango (el total puede venir con IVA). Con menos de
    10 clientes en el mes, solo cuántos son (sería la compra de una o dos personas). Pura."""
    salida = []
    for m, x in sorted(por_mes.items()):
        clientes = len(x["clientes"] - {None})
        if clientes < GRUPO_CHICO:
            salida.append({"mes": m, "clientes": clientes,
                           "aviso": AVISO_GRUPO_CHICO})
            continue
        v = nuestra.get(m)
        rango = ([round(100 * x["total"] / IVA_MAX / v, 1), round(100 * x["total"] / IVA_MIN / v, 1)] if v else None)
        salida.append({"mes": m, "tickets": x["tickets"], "total": round(x["total"]), "puntos": round(x["puntos"]),
                       "clientes": clientes, "venta_vip_de_esos_clientes": v,
                       "pct_de_la_venta_vip": ({"es_estimacion": True, "rango": rango, "regla": REGLA_TICKETS}
                                               if rango else None)})
    return salida


async def _sincronizar(fabrica, conector, hoy: date) -> dict:
    clave = documento.clave_del_servidor()
    if not clave:
        raise documento.DocumentoInvalido(documento.SIN_CLAVE)
    parcial = False
    socios = await conector.leer("LoyaltyProgramMember_Salesforce", ("Id", "ContactId", "V_VIPClient__c"),
                                 sf.Filtro("V_VIPClient__c", "equals", ("True",)))
    parcial |= socios.parcial
    socio_de = {s["ContactId"]: s["Id"] for s in socios.filas if s.get("ContactId") and s.get("Id")}
    contactos = []
    for trozo in _trozos(sorted(socio_de), sf.MAX_IN):
        l_ = await conector.leer("Contact_Salesforce", None, sf.Filtro("Id", "IN", tuple(trozo)))
        parcial |= l_.parcial
        contactos += l_.filas
    async with fabrica() as db:
        nuestros = await _nuestros(db)
        vip = {int(i) for (i,) in (await db.execute(text("SELECT id_cliente FROM vip_clientes"))).all()}
    con_cedula = {i for ids in nuestros.values() for i in ids}
    cruces, conteos = cruzar(contactos, nuestros, clave)
    # El año de cada cliente que cruzó, con un diccionario armado una vez (buscar cada contacto en la lista era
    # cuadrático: con 20.000 contactos, segundos con el event loop de la API tomado).
    por_id = {c.get("Id"): c for c in contactos}
    anios = {}
    for i, x in cruces.items():
        a, _ok = persona.leer_anio((por_id.get(x["contacto"]) or {}).get("Birthdate"))
        if a:
            anios[i] = a
    del contactos, nuestros, por_id              # los documentos no quedan en ningún lado
    ahora = datetime.now(timezone.utc)
    async with fabrica() as db:
        await db.execute(text("DELETE FROM vip_cliente_salesforce"))
        if cruces:
            await db.execute(text("INSERT INTO vip_cliente_salesforce (id_cliente, socio_id, marca_vip, actualizado) "
                                  "VALUES (:i, :s, true, :a)"),
                             [{"i": i, "s": socio_de[x["contacto"]], "a": ahora} for i, x in cruces.items()])
        # El año de nacimiento solo donde el archivo no lo trae (el archivo manda).
        if anios:
            del_archivo = {int(i) for (i,) in (await db.execute(text(
                "SELECT id_cliente FROM vip_cliente_persona WHERE fuente_anio = 'a' "
                "AND id_cliente = ANY(CAST(:ids AS bigint[]))"), {"ids": list(anios)})).all()}
            anios = {i: a for i, a in anios.items() if i not in del_archivo}
        if anios:
            await db.execute(text(
                "INSERT INTO vip_cliente_persona (id_cliente, anio_nacimiento, fuente_anio, actualizado) "
                "VALUES (:i, :a, 's', :t) ON CONFLICT (id_cliente) DO UPDATE SET "
                "anio_nacimiento = EXCLUDED.anio_nacimiento, fuente_anio = 's', actualizado = EXCLUDED.actualizado "
                "WHERE vip_cliente_persona.fuente_anio IS DISTINCT FROM 'a'"),
                [{"i": i, "a": a, "t": ahora} for i, a in anios.items()])
        await db.commit()
    # Los tickets de los últimos meses cerrados de los socios que cruzaron: totales por mes y qué parte de la venta VIP
    # es. Se pide desde un día antes del primer mes (el filtro va en UTC) y cada ticket va a su mes en Montevideo.
    meses = _meses_recientes(int(getattr(_settings(), "VIP_SFMC_MESES_TICKETS", 2) or 2), hoy)
    de_los_meses = {m.strftime("%Y-%m") for m in meses}
    socio_a_id = {socio_de[x["contacto"]]: i for i, x in cruces.items()}
    por_mes: dict[str, dict] = {}
    tickets_ids: list[str] = []
    desde = (meses[0] - timedelta(days=1)).isoformat()
    for trozo in _trozos(sorted(socio_a_id), sf.MAX_IN):
        filtro = sf.Filtro(y=(sf.Filtro("V_LoyaltyProgramMember__c", "IN", tuple(trozo)),
                              sf.Filtro("V_Fechahora__c", "greaterThanOrEqual", (desde,))))
        l_ = await conector.leer("VN_Receipt__c_Salesforce", None, filtro)
        parcial |= l_.parcial
        for t in l_.filas:
            if (t.get("V_Revertido__c") or "").lower() == "true":
                continue
            mes = mes_en_montevideo(t.get("V_Fechahora__c"))
            if mes not in de_los_meses:          # el mes de hoy (a medias) o el día de más del filtro
                continue
            x = por_mes.setdefault(mes, {"tickets": 0, "total": 0.0, "puntos": 0.0, "clientes": set()})
            x["tickets"] += 1
            x["total"] += float(t.get("V_TotalAmount__c") or 0)
            x["puntos"] += float(t.get("V_Puntos__c") or 0)
            x["clientes"].add(socio_a_id.get(t.get("V_LoyaltyProgramMember__c")))
            if len(tickets_ids) < MUESTRA_LINEAS and t.get("Id"):
                tickets_ids.append(t["Id"])
    async with fabrica() as db:
        nuestra = {m.strftime("%Y-%m"): int(v or 0) for m, v in (await db.execute(text(
            "SELECT mes, sum(venta) FROM vip_cliente_mes WHERE mes = ANY(:m) AND id_cliente = ANY(CAST(:ids AS bigint[])) "
            "GROUP BY mes"), {"m": meses, "ids": list(cruces)})).all()} if cruces else {}
        skus = set()
        try:
            async with db.begin_nested():
                skus = {s for (s,) in (await db.execute(text("SELECT sku FROM vip_articulo_marca"))).all()}
        except SQLAlchemyError:
            pass
    tickets = tickets_por_mes(por_mes, nuestra)
    lineas = {"tickets_de_la_muestra": len(tickets_ids), "lineas": 0, "con_articulo": 0, "en_el_catalogo": 0}
    if tickets_ids:
        l_ = await conector.leer("VN_ReceiptItem__c_Salesforce", None, sf.Filtro("V_Receipt__c", "IN", tuple(tickets_ids)),
                                 paginas_max=5)
        parcial |= l_.parcial
        for it in l_.filas:
            lineas["lineas"] += 1
            art = (it.get("V_Articulo__c") or "").strip()
            if art:
                lineas["con_articulo"] += 1
                lineas["en_el_catalogo"] += art in skus
    # De los nuestros, por separado: los que cruzaron (con la marca), los que no tienen la cédula cargada (de esos no se
    # sabe nada) y los que la tienen y no cruzaron (socio sin la marca o contacto sin el documento: no se sabe cuál).
    nuestros_con = len(set(cruces) & vip)
    sin_cedula = len(vip - con_cedula)
    return {"fecha": datetime.now(timezone.utc).isoformat(timespec="seconds"), "parcial": parcial,
            "socios_vip_en_salesforce": len(socio_de), "contactos_leidos": conteos["contactos"],
            "cruzan": len(cruces), "por_campo": conteos["por_campo"], "ambiguos": conteos["ambiguos"],
            "sin_documento": conteos["sin_documento"], "documento_invalido": conteos["documento_invalido"],
            "nuestros_vip": len(vip), "nuestros_con_la_marca": nuestros_con, "nuestros_sin_cedula": sin_cedula,
            "nuestros_con_cedula_sin_cruce": len(vip) - nuestros_con - sin_cedula, "regla_marca": REGLA_MARCA,
            "anios_completados": len(anios), "tickets": tickets, "regla_tickets": REGLA_TICKETS,
            "muestra_de_lineas": lineas, "meses_de_tickets": [m.strftime("%Y-%m") for m in meses],
            "huella_clave": documento.huella_de_la_clave(clave)}


async def sincronizar(fabrica=None, conector=None, hoy: date | None = None, motivo: str = "") -> dict:
    """Una sincronización (de a una por vez). Guarda los conteos en vip_calculo («salesforce:cruce»)."""
    fabrica = fabrica or _sesion
    if _estado["corriendo"]:
        return {"estado": "ya_corre"}
    _estado["corriendo"] = True
    try:
        conector = conector or sf.LecturaSFMC.desde_la_configuracion()
        from app.core.alcance import hoy_en_uruguay  # noqa: PLC0415

        datos = await _sincronizar(fabrica, conector, hoy or hoy_en_uruguay())
        estado, error = "lista", None
    except (sf.SinConfigurar, documento.DocumentoInvalido) as exc:
        datos, estado, error = None, "fallo", str(exc)[:400]
    except Exception as exc:  # noqa: BLE001  (nunca rompe la API; el error no lleva datos)
        logger.error("vip_salesforce: la sincronización (%s) no terminó: %s", motivo, type(exc).__name__)
        datos, estado, error = None, "fallo", f"no terminó ({type(exc).__name__})"
    finally:
        _estado["corriendo"] = False
    from app.services.clientes_vip_tienda import gz  # noqa: PLC0415

    async with fabrica() as db:
        await db.execute(text(
            "INSERT INTO vip_calculo (clave, datos, estado, error, terminado_at) VALUES ('salesforce:cruce', :d, :e, :err, "
            ":t) ON CONFLICT (clave) DO UPDATE SET datos = coalesce(EXCLUDED.datos, vip_calculo.datos), "
            "estado = EXCLUDED.estado, error = EXCLUDED.error, terminado_at = EXCLUDED.terminado_at"),
            {"d": gz(datos) if datos else None, "e": estado, "err": error, "t": datetime.now(timezone.utc)})
        if datos:
            await db.execute(text("INSERT INTO vip_cargas_extra (tipo, archivo, filas, estado, meta, terminada_at) "
                                  "VALUES ('salesforce', 'Marketing Cloud', :n, 'lista', :m, now())"),
                             {"n": datos["cruzan"], "m": json.dumps({"resultado": {
                                 k: datos[k] for k in ("cruzan", "ambiguos", "parcial", "socios_vip_en_salesforce")}})})
        await db.commit()
    logger.info("vip_salesforce: sincronización %s (%s)", estado, motivo)
    return {"estado": estado, "error": error}


async def en_segundo_plano(motivo: str) -> None:
    tarea = asyncio.get_running_loop().create_task(sincronizar(motivo=motivo))
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)


def corriendo() -> bool:
    return bool(_estado["corriendo"])


async def estado(db) -> dict:
    """Si está configurada (sin mostrar ningún valor), la última sincronización con sus conteos y si fue parcial."""
    from app.services.clientes_vip_tienda import leer_calculo  # noqa: PLC0415

    calc = await leer_calculo(db, "salesforce:cruce")
    clave = documento.clave_del_servidor()
    datos = (calc or {}).get("datos")
    salida = {"configurada": sf.configurada(), "clave_de_cedulas": bool(clave), "corriendo": corriendo(),
              "automatica": bool(getattr(_settings(), "VIP_SFMC_AUTO", False)),
              "ultima": {"estado": calc["estado"], "error": calc["error"], "terminado": calc["terminado"]} if calc else None,
              "cruce": datos}
    if not salida["configurada"]:
        salida["aca_va"] = SIN_CONFIGURAR
    elif not clave:
        salida["aca_va"] = documento.ACA_VA_SIN_CLAVE
    if datos and clave and datos.get("huella_clave") != documento.huella_de_la_clave(clave):
        salida["aviso"] = AVISO_CAMBIO_LA_CLAVE
    return salida


async def revisar_diaria(motivo: str = "revisión") -> bool:
    """Desde la revisión de cada hora: con VIP_SFMC_AUTO prendido y la conexión configurada, una vez por día."""
    s = _settings()
    if not getattr(s, "VIP_SFMC_AUTO", False) or not sf.configurada() or not documento.clave_del_servidor():
        return False
    try:
        async with _sesion() as db:
            ultima = (await db.execute(text("SELECT terminado_at FROM vip_calculo WHERE clave = 'salesforce:cruce'"))).scalar()
    except SQLAlchemyError:
        return False
    if ultima is not None and datetime.now(timezone.utc) - ultima < timedelta(hours=20):
        return False
    await sincronizar(motivo=motivo)
    return True


async def de_un_cliente(db, id_cliente: int) -> dict | None:
    """Para la ficha: si está como socio de Loyalty con la marca VIP en Salesforce. Nunca el documento.

    - Cruzó: socio y marca VIP (solo se leen los socios con la marca).
    - Sin la cédula cargada: socio y marca en None, con el «Acá va» (de este cliente no se sabe nada).
    - Con la cédula y sin cruce: socio y marca en None, con el texto (puede ser un socio sin la marca o un contacto sin
      el documento: no se sabe cuál). Nunca «no es socio» sin saberlo."""
    try:
        async with db.begin_nested():
            fila = (await db.execute(text("SELECT marca_vip, actualizado FROM vip_cliente_salesforce WHERE id_cliente = :i"),
                                     {"i": int(id_cliente)})).first()
            hubo = (await db.execute(text("SELECT 1 FROM vip_calculo WHERE clave = 'salesforce:cruce' AND datos IS NOT NULL"))
                    ).first()
            tiene_cedula = (await db.execute(text("SELECT 1 FROM vip_cliente_documento WHERE id_cliente = :i LIMIT 1"),
                                             {"i": int(id_cliente)})).first() is not None
    except SQLAlchemyError:
        return None
    if not hubo:
        return None
    if fila is None:
        if not tiene_cedula:
            return {"socio": None, "marca_vip": None, "aca_va": SIN_CEDULA}
        return {"socio": None, "marca_vip": None, "texto": CEDULA_SIN_CRUCE}
    return {"socio": True, "marca_vip": bool(fila[0]), "actualizado": fila[1].isoformat() if fila[1] else None}
