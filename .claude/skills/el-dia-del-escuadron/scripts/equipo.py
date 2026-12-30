#!/usr/bin/env python3
"""Las herramientas del día del Escuadrón (skill el-dia-del-escuadron, 22/12/2026).

Ivan: «quiero agentes pensantes, no una maquinita… quiero un equipo proactivo». Esto no decide nada por el equipo:
le ahorra a cada vuelta leer de más, evita que dos se pisen el cuaderno y deja a la vista el presupuesto.

    python3 equipo.py rapido
        # ¿hay algo para esta vuelta del día? Un JSON con «hacer», en orden. Sale 0 si hay algo y 10 si no (a esperar
        # el correo). Con las variables del correo y de la cuenta de agente en el mismo comando.
    python3 equipo.py subir --mensaje "Acta del 22/12: la reunión"
        # sube el cuaderno sin pisar a nadie: lo que se escribe de a muchos (el diario del cerebro, los .tsv) se
        # junta solo; si choca otra cosa, no fuerza nada y dice qué archivo (sale 2). Si lo nuevo trae una dirección
        # de mail o el nombre de alguien que dio `contactos`, no sube nada y dice en qué línea (sale 6).
    python3 equipo.py reunion tomar --rutina manana      # la reunión de hoy es de esta vuelta (3: la tiene otra
                                                         # vuelta; 5: ya se hizo)
    python3 equipo.py reunion sostener &                 # en segundo plano: el latido cada 20 minutos
    python3 equipo.py reunion soltar                     # al guardar el acta con `reunion: hecha <UTC>`
    python3 equipo.py candado ver
    python3 equipo.py candado tomar --quien bruno --que "El filtro de Entregas (plan del día, 2)"
        # el candado es de ESTA vuelta (un id que se guarda en la copia), no del nombre: otra vuelta con el mismo
        # --quien no lo puede tomar ni soltar
    python3 equipo.py candado sostener &                 # en segundo plano: el latido cada 20 minutos mientras
                                                         # la vuelta vive; si se corta, vence a los 70 minutos
    python3 equipo.py candado latido                     # a mano, si no hay `sostener`
    python3 equipo.py candado soltar
    python3 equipo.py plan [--fecha ayer|AAAA-MM-DD]     # el plan de hoy (o de otro día), con el estado de cada cosa
    python3 equipo.py ayer                               # la fecha del último día hábil (el acta de la noche)
    python3 equipo.py estado 2 tomado --quien bruno --detalle "la vuelta de las 10"
        # pendiente, tomado, hecho, para_manana, descartado o a_ivan: una línea en dias/<hoy>.estado.tsv, y sube
    python3 equipo.py buzon ver [--para lucia]
    python3 equipo.py buzon dejar --de ramiro --para lucia --tipo consulta --texto "¿El botón nuevo va con borde?"
    python3 equipo.py buzon contestar <id> --de lucia --texto "Sin borde, como en Calendario."
    python3 equipo.py buzon leida <id> --de lucia      # una nota que ya leyó
    python3 equipo.py presupuesto                       # cómo va la semana, por bolsa, y qué se puede hacer
    python3 equipo.py anotar --rutina dia --bolsa afuera --quien bruno --que "El filtro de Entregas" \\
        --minutos 40 --subagentes 3 --opus 1
    python3 equipo.py uso [--dias 7]                    # lo que hizo la gente, por dueño y sin nombres
    python3 equipo.py contactos <area>                  # a quién de Tienda le puede escribir el dueño: SOLO EN PANTALLA
    python3 equipo.py dueno <área, ruta, acción o función de IA>
    python3 equipo.py archivar-diario                   # la retro: el diario de los meses pasados a cerebro/AAAA-MM.md

El cuaderno es la carpeta de la rama equipo-nocturno/cuaderno (skill cuaderno-de-hallazgos): `--cuaderno`, o
$S/cuaderno. Las fechas son de Montevideo y las horas que se guardan, en UTC. Sin dependencias.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[4]
DUENOS = Path(__file__).resolve().parents[1] / "duenos.json"
RAMA = "equipo-nocturno/cuaderno"
# Montevideo no tiene horario de verano desde 2015: UTC−3 fijo (y así no hace falta tzdata).
MVD = timezone(timedelta(hours=-3))
AGENTES = ("sofia", "martina", "lucia", "tomas", "bruno", "ramiro", "clara", "valentina")

# El presupuesto (EQUIPO.md, «El presupuesto»): 18 horas de trabajo del equipo por semana. Un cuarto queda reservado
# para lo que se propone el equipo: las otras bolsas (la rutina y lo de afuera) tienen su propio tope, el resto, así
# la reserva se puede usar entera aunque la semana venga cargada (la revisión del 22/12/2026: con el corte del 80 %
# del total, de las 4 h 30 «reservadas» quedaban 54 minutos). Lo fijo de Valentina (precios, campañas, Clientes VIP)
# se anota en la bolsa «fija» y no cuenta para el tope.
TOPE_MIN = 18 * 60
RESERVA_NUESTRO_MIN = TOPE_MIN // 4
TOPE_OTRAS_MIN = TOPE_MIN - RESERVA_NUESTRO_MIN
AJUSTADO = 0.8
BOLSAS = ("rutina", "afuera", "nuestro", "fija")
RUTINAS = ("manana", "dia", "noche", "campanas", "precios", "vip", "estudio")
# Lo de Clientes VIP es confidencial y el presupuesto es público: de esa rutina se anota solo esto.
QUE_DE_VIP = "Clientes VIP"
# Lo del plan del día: el tipo dice su lugar en el orden y su bolsa (lo nuestro va a la reserva).
TIPOS = ("urgente", "gente", "atrasado", "nuestro")
ESTADOS = ("pendiente", "tomado", "hecho", "para_manana", "descartado", "a_ivan")
CERRADOS = ("hecho", "para_manana", "descartado", "a_ivan")
VENCE = timedelta(minutes=70)
# El latido de `sostener`: bastante menos que VENCE, para que un push que tarda no deje vencer el candado.
CADA_LATIDO = timedelta(minutes=20)

# Lo que escriben varios a la vez: git lo junta solo (se quedan las dos líneas) en vez de chocar.
UNION = ("cuaderno/CEREBRO.md", "cuaderno/correo/procesados.txt", "cuaderno/correo/informes.tsv",
         "cuaderno/presupuesto.tsv", "cuaderno/dias/*.estado.tsv", "cuaderno/equipo/buzon.tsv")
CABECERA_PRESUPUESTO = "fecha\trutina\tbolsa\tquien\tque\tminutos\tsubagentes\topus"
CABECERA_BUZON = "id\tutc\tde\tpara\ttipo\ttexto\tre"
CABECERA_ESTADO = "utc\tn\testado\tquien\tdetalle"
CANDADO = "cuaderno/candado.txt"
# El diario del cerebro que queda en CEREBRO.md al archivar: lo que se lee antes de trabajar. Así el recorte de la
# retro nunca queda pegado a lo que otra vuelta agrega al final (git junta los dos sin revivir lo que se archivó).
DEJAR_EN_EL_DIARIO = 60


# ---------------------------------------------------------------------------
# Lo puro: fechas, el candado, el plan, el buzón, el presupuesto, los dueños
# ---------------------------------------------------------------------------

def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def hoy_mvd(ahora: datetime) -> date:
    return ahora.astimezone(MVD).date()


def lunes_de(dia: date) -> date:
    return dia - timedelta(days=dia.weekday())


def dia_habil_anterior(dia: date) -> date:
    """El último día hábil antes de `dia` (el lunes, el viernes): el acta que dejó «Para la noche». Pura."""
    antes = dia - timedelta(days=1)
    while antes.weekday() >= 5:
        antes -= timedelta(days=1)
    return antes


def utc(ahora: datetime) -> str:
    return ahora.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%MZ")


def leer_utc(texto: str | None) -> datetime | None:
    try:
        return datetime.strptime(str(texto or "").strip(), "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _tabla(texto: str) -> list[list[str]]:
    filas = []
    for linea in (texto or "").splitlines():
        if linea.strip() and not linea.startswith("#"):
            filas.append([c.strip() for c in linea.split("\t")])
    return filas


def _limpio(texto: str) -> str:
    """Sin tabuladores ni saltos: una línea de .tsv."""
    return " ".join(str(texto or "").split())


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "")) if unicodedata.category(c) != "Mn")


def leer_candado(texto: str | None) -> dict:
    """Un candado (cuaderno/candado.txt, o el de la reunión): quien, vuelta, que, desde, latido. Pura."""
    d = {}
    for linea in (texto or "").splitlines():
        if "=" in linea:
            k, v = linea.split("=", 1)
            d[k.strip()] = v.strip()
    return d


def escribir_candado(d: dict) -> str:
    return "".join(f"{k}={d.get(k, '')}\n" for k in ("quien", "vuelta", "que", "desde", "latido", "solto"))


def candado_libre(c: dict, ahora: datetime) -> bool:
    """Libre si nadie lo tiene o si su latido tiene más de 70 minutos (esa vuelta se cortó). Pura."""
    if not c.get("quien"):
        return True
    latido = leer_utc(c.get("latido")) or leer_utc(c.get("desde"))
    return latido is None or ahora - latido > VENCE


def es_de_esta_vuelta(c: dict, vuelta: str | None) -> bool:
    """Si el candado lo tiene esta vuelta: por su id, no por el nombre (la revisión del 22/12/2026: con --quien bruno,
    la vuelta de las 11 tomaba el candado de la de las 10, y la de las 10 se lo soltaba). Pura."""
    return bool(vuelta) and bool(c.get("quien")) and c.get("vuelta") == vuelta


def reunion_del_acta(acta: str | None) -> tuple[str | None, datetime | None]:
    """«reunion: hecha <UTC>» del acta. Sin una hora de verdad no cuenta: la plantilla dice «hecha <…>» y una acta a
    medio guardar no es una reunión hecha. Pura."""
    m = re.search(r"^reunion:\s*(hecha|en curso)\s*(\S*)", acta or "", re.M)
    if not m:
        return None, None
    cuando = leer_utc(m.group(2))
    if cuando is None:
        return None, None
    return m.group(1), cuando


def estado_de_la_reunion(acta: str | None, candado_de_la_reunion: dict | None, ahora: datetime) -> str:
    """«hecha» (el acta dice `reunion: hecha <UTC>`), «en_curso» (una vuelta tiene el candado de la reunión, con su
    latido de hace menos de 70 minutos) o «falta». Pura."""
    reunion, _ = reunion_del_acta(acta)
    if reunion == "hecha":
        return "hecha"
    c = candado_de_la_reunion or {}
    if c.get("quien") and not candado_libre(c, ahora):
        return "en_curso"
    return "falta"


# «<qué>», «<clave>»: una fila de ejemplo de la plantilla, no una cosa del plan.
_DE_LA_PLANTILLA = re.compile(r"<[^<>\n]*>")


def plan_del_acta(acta: str | None) -> list[dict]:
    """Las cosas de «Lo que hacemos hoy»: | # | Qué | Dueño | Con | Tipo | Tamaño | Por qué |. Las filas de ejemplo de
    la plantilla (con «<…>») no son cosas del plan. Pura."""
    cosas, adentro = [], False
    for linea in (acta or "").splitlines():
        if linea.startswith("## "):
            adentro = linea.strip().lower().startswith("## lo que hacemos hoy")
            continue
        m = re.match(r"^\|\s*(\d+)\s*\|(.*)\|\s*$", linea)
        if not (adentro and m):
            continue
        celdas = [c.strip() for c in m.group(2).split("|")]
        celdas += [""] * (6 - len(celdas))
        if _DE_LA_PLANTILLA.search(celdas[0]) or _DE_LA_PLANTILLA.search(celdas[1]):
            continue
        tipo = _sin_tildes(celdas[3]).lower()
        cosas.append({"n": int(m.group(1)), "que": celdas[0], "dueno": _sin_tildes(celdas[1]).lower(),
                      "con": celdas[2], "tipo": tipo if tipo in TIPOS else "nuestro", "tamano": celdas[4],
                      "por_que": celdas[5]})
    return cosas


def ultimos_estados(tsv: str | None) -> dict[int, dict]:
    """El último estado de cada cosa del plan (dias/<hoy>.estado.tsv; la línea más nueva gana). Pura."""
    ultimos: dict[int, dict] = {}
    for fila in _tabla(tsv):
        if len(fila) < 3 or not fila[1].isdigit() or fila[0] == "utc":
            continue
        cuando = leer_utc(fila[0])
        n = int(fila[1])
        if n not in ultimos or (cuando and (ultimos[n]["cuando"] is None or cuando >= ultimos[n]["cuando"])):
            ultimos[n] = {"cuando": cuando, "estado": fila[2], "quien": fila[3] if len(fila) > 3 else "",
                          "detalle": fila[4] if len(fila) > 4 else ""}
    return ultimos


def disponibles(plan: list[dict], estados: dict[int, dict], ahora: datetime) -> list[dict]:
    """Lo que se puede tomar: sin estado, «pendiente», o «tomado» hace más de 70 minutos (esa vuelta se cortó). Pura."""
    salida = []
    for cosa in plan:
        e = estados.get(cosa["n"])
        if e is None or e["estado"] == "pendiente":
            salida.append(cosa)
        elif e["estado"] == "tomado" and (e["cuando"] is None or ahora - e["cuando"] > VENCE):
            salida.append({**cosa, "a_medias": True})
    return salida


def buzon_abierto(tsv: str | None, para: str | None = None) -> list[dict]:
    """Las consultas sin contestar y las notas sin leer (cuaderno/equipo/buzon.tsv). Pura."""
    filas = [f + [""] * (7 - len(f)) for f in _tabla(tsv) if f and f[0] != "id"]
    cerradas = {f[6] for f in filas if f[4] in ("respuesta", "leida") and f[6]}
    abiertas = []
    for f in filas:
        if f[4] in ("consulta", "nota") and f[0] not in cerradas and (para is None or f[3] == para):
            abiertas.append({"id": f[0], "utc": f[1], "de": f[2], "para": f[3], "tipo": f[4], "texto": f[5]})
    return abiertas


def sumar_presupuesto(tsv: str | None, desde: date) -> dict:
    """Lo usado desde el lunes, por bolsa, con los subagentes. Pura."""
    t = {"minutos": 0, "por_bolsa": {b: 0 for b in BOLSAS}, "subagentes": 0, "opus": 0}
    for f in _tabla(tsv):
        if len(f) < 6 or f[0] == "fecha":
            continue
        try:
            dia = date.fromisoformat(f[0])
            minutos = int(f[5])
        except ValueError:
            continue
        if dia < desde:
            continue
        bolsa = f[2] if f[2] in BOLSAS else "afuera"
        t["por_bolsa"][bolsa] += minutos
        if bolsa != "fija":
            t["minutos"] += minutos
            t["subagentes"] += int(f[6]) if len(f) > 6 and f[6].isdigit() else 0
            t["opus"] += int(f[7]) if len(f) > 7 and f[7].isdigit() else 0
    return t


def como_va(t: dict) -> dict:
    """Qué se puede hacer con lo que queda de la semana (EQUIPO.md, «El presupuesto»). Pura.

    La rutina y lo de afuera («las otras») tienen su tope: 18 h menos la reserva de lo nuestro (13 h 30). Lo nuestro
    tiene la reserva entera (4 h 30), aunque las otras se hayan comido su parte.

    - normal: todo (lo nuestro, mientras quede reserva).
    - ajustado (las otras pasaron el 80 % de su tope): lo urgente, lo de la gente y lo nuestro mientras quede reserva.
    - solo_lo_nuestro (las otras llegaron a su tope): lo nuestro, hasta terminar la reserva. Lo urgente que no entra
      va a Ivan (gastar más lo decide él).
    - parado (18 h, o las otras en su tope y la reserva terminada): solo el correo y el cierre, hasta el lunes."""
    usado = t["minutos"]
    nuestro = t["por_bolsa"]["nuestro"]
    otras = usado - nuestro
    queda_reserva = max(0, RESERVA_NUESTRO_MIN - nuestro)
    con_reserva = ("nuestro",) if queda_reserva > 0 else ()
    if usado >= TOPE_MIN or (otras >= TOPE_OTRAS_MIN and not queda_reserva):
        estado, tipos = "parado", ()
    elif otras >= TOPE_OTRAS_MIN:
        estado, tipos = "solo_lo_nuestro", con_reserva
    elif otras >= TOPE_OTRAS_MIN * AJUSTADO:
        estado, tipos = "ajustado", ("urgente", "gente") + con_reserva
    else:
        estado, tipos = "normal", ("urgente", "gente", "atrasado") + con_reserva
    return {"estado": estado, "usado_min": usado, "tope_min": TOPE_MIN, "porcentaje": round(100 * usado / TOPE_MIN),
            "otras_min": otras, "tope_otras_min": TOPE_OTRAS_MIN,
            "reserva_nuestro_queda_min": queda_reserva, "se_puede": list(tipos),
            "subagentes": t["subagentes"], "opus": t["opus"], "fija_min": t["por_bolsa"]["fija"]}


def decidir(*, hora: int, dia: int, acta: str | None, estados: dict[int, dict], candado: dict, mails: int | None,
            pedidos: int | None, consultas: int, presupuesto: dict, ahora: datetime,
            reunion: dict | None = None) -> dict:
    """Qué hay para esta vuelta del día, en orden. `hora` y `dia` (1 = lunes) son de Montevideo; `reunion` es el
    candado de la reunión de hoy (dias/<hoy>.reunion.txt). Pura.

    Primero lo de hora fija (la reunión si no hubo, la retro los viernes a las 16, lo del día a las 17, la noche y el
    cierre a las 18), después la gente (el correo, lo que se preguntan entre ellos, la pizarra) y al final el plan del
    día: solo con la reunión hecha, el candado libre y lo que deja el presupuesto. Las vueltas de hora fija no
    construyen: ni el plan ni los pedidos de la pizarra."""
    hacer, por = [], []
    como_esta = estado_de_la_reunion(acta, reunion, ahora)
    if como_esta == "falta" and hora <= 12:
        hacer.append("reunion")
        por.append("hoy no hubo reunión: la hace esta vuelta (sin la prueba)")
    elif como_esta == "en_curso":
        por.append("la reunión de hoy la está haciendo otra vuelta: el plan del día espera su acta")
    fija = False
    if hora == 16 and dia == 5:
        fija = True
        hacer.append("retro")        # a las 16: a las 18, «La semana» lleva sus números
    elif hora == 17:
        fija = True
        hacer.append("lo_del_dia")
    elif hora == 18:
        fija = True
        hacer += ["para_la_noche", "cierre"]
    parado = presupuesto.get("estado") == "parado"
    if mails is None or mails > 0:
        hacer.append("correo")
        por.append("no pude mirar el correo" if mails is None else f"{mails} mail(s)")
    if consultas and not parado:
        hacer.append("consultas")
        por.append(f"{consultas} consulta(s) entre ustedes")
    if (pedidos is None or pedidos > 0) and not parado and not fija:
        hacer.append("pizarra")
        por.append("no pude mirar la pizarra" if pedidos is None else f"{pedidos} pedido(s) para mover")
    elif pedidos and fija:
        por.append(f"{pedidos} pedido(s) en la pizarra: los mueve la vuelta siguiente (esta es de hora fija)")
    libre = candado_libre(candado, ahora)
    tipos = set(presupuesto.get("se_puede", TIPOS))
    para_tomar = [c for c in disponibles(plan_del_acta(acta), estados, ahora) if c["tipo"] in tipos]
    if para_tomar and libre and not fija and not parado and como_esta == "hecha":
        hacer.append("plan_del_dia")
        por.append(f"{len(para_tomar)} cosa(s) del plan, la primera: {para_tomar[0]['n']}")
    elif para_tomar and como_esta == "hecha" and not libre:
        por.append(f"el candado lo tiene {candado.get('quien')}: esta vuelta no construye (15 minutos de lo que no es "
                   "código, como mucho)")
    return {"seguir": bool(hacer), "hacer": hacer, "por": por, "candado_libre": libre, "reunion": como_esta,
            "presupuesto": presupuesto.get("estado"),
            "primera_del_plan": para_tomar[0] if (para_tomar and como_esta == "hecha") else None}


def cargar_duenos(ruta: Path = DUENOS) -> dict:
    return json.loads(ruta.read_text(encoding="utf-8"))


def dueno_de(cosa: str, duenos: dict) -> str:
    """De quién es: una ruta («/colocacion»), un área del mapa («rrss»), una acción del registro
    («calendario.copiar») o una función de la IA («rrss_ramiro»). Lo que no tiene dueño es de Sofía. Pura."""
    c = str(cosa or "").strip().lower()
    if c.startswith("/"):
        rutas = sorted(duenos.get("rutas", {}).items(), key=lambda kv: -len(kv[0]))
        for ruta, quien in rutas:
            if c == ruta or c.startswith(ruta.rstrip("/") + "/") or c.startswith(ruta + "?"):
                return quien
        return duenos.get("sin_dueno", "sofia")
    if c in duenos.get("areas", {}):
        return duenos["areas"][c]
    if c in duenos.get("confidenciales", {}):
        return duenos["confidenciales"][c]
    prefijo = c.split(".", 1)[0]
    if prefijo in duenos.get("acciones", {}):
        return duenos["acciones"][prefijo]
    for inicio, quien in sorted(duenos.get("ia", {}).items(), key=lambda kv: -len(kv[0])):
        if c.startswith(inicio):
            return quien
    return duenos.get("sin_dueno", "sofia")


def uso_por_dueno(resumen: dict, duenos: dict) -> dict[str, dict]:
    """El resumen de GET /escuadron/uso repartido por dueño: sus áreas y la IA de sus pantallas. Lo que usan menos de
    3 personas viene junto en «otras» (sin dueño: lo mira Sofía). Pura."""
    por: dict[str, dict] = {a: {"areas": [], "ia": []} for a in AGENTES}
    for area in resumen.get("areas", []):
        por.setdefault(dueno_de(area["area"], duenos), {"areas": [], "ia": []})["areas"].append(area)
    for f in resumen.get("ia", {}).get("funciones", []):
        por.setdefault(dueno_de(f["funcion"], duenos), {"areas": [], "ia": []})["ia"].append(f)
    return por


def lo_que_anota_el_registro(area: str, duenos: dict) -> list[str] | None:
    """Con qué principios de acción del registro se busca a la gente de un área (duenos.json, «registro»): un área
    del mapa («medios» → «connection»), o una acción del registro tal cual («calendario», «cenefas.diccionario»).
    None si el registro todavía no anota nada de esa área, o si es confidencial (Clientes VIP). Pura."""
    a = str(area or "").strip().lower()
    if a in duenos.get("confidenciales", {}) or a.replace("-", "_").startswith("clientes_vip"):
        return None
    registro = {k: v for k, v in duenos.get("registro", {}).items() if not k.startswith("_")}
    if a in registro:
        return list(registro[a]) or None
    if a in duenos.get("areas", {}):
        return None
    return [a] if re.fullmatch(r"[a-z][a-z0-9_]{1,39}(\.[a-z0-9_]{1,40}){0,2}", a) else None


# Lo privado no va al cuaderno, que es público (la revisión del 22/12/2026): ninguna dirección de mail, salvo las que
# no son de nadie, ni el nombre de alguien que dio `contactos` en esta copia.
_UN_CORREO = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_CORREOS_DE_NADIE = re.compile(r"@(?:example\.(?:com|org|net)|[\w.-]+\.(?:test|invalid|example)|"
                               r"users\.noreply\.github\.com)$|^noreply@anthropic\.com$", re.I)


def _palabras(texto: str) -> str:
    return " " + " ".join(re.findall(r"[a-z0-9]+", _sin_tildes(texto).lower())) + " "


def privado_en(lineas, nombres=()) -> list[dict]:
    """Lo privado en lo que se va a subir: `lineas` son (archivo, número, texto); `nombres`, los que dio `contactos`.
    Devuelve una entrada por cosa encontrada, sin repetir el dato (dice qué es y dónde). Pura."""
    buscados = []
    for nombre in nombres or ():
        partes = re.findall(r"[a-z0-9]+", _sin_tildes(nombre).lower())
        # Un nombre suelto que es el de un integrante («Lucía») frenaría todo lo del equipo: ese no se busca.
        if len(partes) == 1 and partes[0] in AGENTES:
            continue
        if len(" ".join(partes)) >= 4:
            buscados.append(" " + " ".join(partes) + " ")
            if len(partes) > 2:
                buscados.append(f" {partes[0]} {partes[-1]} ")
    hallado = []
    for archivo, numero, texto in lineas:
        for correo in _UN_CORREO.findall(texto or ""):
            if not _CORREOS_DE_NADIE.search(correo):
                hallado.append({"archivo": archivo, "linea": numero, "que": "una dirección de mail"})
                break
        if buscados:
            limpio = _palabras(texto or "")
            if any(b in limpio for b in buscados):
                hallado.append({"archivo": archivo, "linea": numero, "que": "el nombre de alguien de `contactos`"})
    return hallado


def _lineas_agregadas(diff: str) -> list[tuple[str, int, str]]:
    """Las líneas que agrega un `git diff -U0`: (archivo, número, texto). Pura."""
    salida, archivo, numero = [], "", 0
    for linea in (diff or "").splitlines():
        if linea.startswith("+++ "):
            archivo = linea[4:].removeprefix("b/")
        elif linea.startswith("@@"):
            m = re.search(r"\+(\d+)", linea)
            numero = int(m.group(1)) if m else 0
        elif linea.startswith("+") and not linea.startswith("+++"):
            salida.append((archivo, numero, linea[1:]))
            numero += 1
    return salida


_FECHA_DEL_DIARIO = re.compile(r"^(?:[-*]\s+|#{2,4}\s+)\**(\d{1,2})/(\d{1,2})(?:/(\d{4}))?\b")


def archivar_diario(texto: str, mes_actual: str, dejar: int = DEJAR_EN_EL_DIARIO) -> tuple[str, dict[str, list[str]]]:
    """La retro de los viernes: el diario de los meses pasados sale de CEREBRO.md a cerebro/AAAA-MM.md. Queda «Lo que
    sabemos» (arriba), el título «## El diario» y, del diario, lo del mes actual y siempre las últimas `dejar` líneas.
    Solo se saca un tramo del principio del diario: así lo que otra vuelta agrega al final nunca queda pegado a lo que
    se saca, y git los junta sin revivir nada (CEREBRO.md se junta con merge=union). Devuelve el CEREBRO.md nuevo y
    las líneas de cada mes. Pura."""
    lineas = (texto or "").splitlines()
    inicio = next((i + 1 for i, l in enumerate(lineas) if l.strip().lower().startswith("## el diario")), None)
    if inicio is None:
        # Sin «## El diario» todavía: el diario empieza después del título y de «Lo que sabemos».
        i = 1 if lineas and lineas[0].startswith("# ") else 0
        while i < len(lineas) and not lineas[i].strip():
            i += 1
        if i < len(lineas) and lineas[i].strip().lower().startswith("## lo que sabemos"):
            i += 1
            while i < len(lineas) and not lineas[i].startswith("## "):
                i += 1
        cabecera, diario = lineas[:i] + ["## El diario", ""], lineas[i:]
    else:
        cabecera, diario = lineas[:inicio], lineas[inicio:]
    anio_actual = int(mes_actual[:4])
    meses: list[str | None] = []
    mes, anio = None, anio_actual
    for linea in diario:
        m = _FECHA_DEL_DIARIO.match(linea.strip())
        if m:
            dd, mm, aaaa = int(m.group(1)), int(m.group(2)), m.group(3)
            if 1 <= mm <= 12 and 1 <= dd <= 31:
                anio = int(aaaa) if aaaa else anio
                # «30/12» sin año, leído en enero: es del año pasado.
                if not aaaa and f"{anio:04d}-{mm:02d}" > mes_actual:
                    anio -= 1
                mes = f"{anio:04d}-{mm:02d}"
        meses.append(mes)
    hasta = 0
    tope = max(0, len(diario) - max(0, dejar))
    while hasta < tope and (meses[hasta] is None or meses[hasta] < mes_actual):
        hasta += 1
    # Sin cortar a la mitad una entrada con sus continuaciones: lo que queda empieza en un renglón con fecha.
    while 0 < hasta < len(diario) and not _FECHA_DEL_DIARIO.match(diario[hasta].strip()):
        hasta -= 1
    # Lo que va antes de la primera fecha (renglones sueltos del principio) va con el primer mes que aparece.
    primero = next((m for m in meses[:hasta] if m), mes_actual)
    por_mes: dict[str, list[str]] = {}
    for linea, m in zip(diario[:hasta], meses[:hasta]):
        if m is None and not linea.strip():
            continue
        por_mes.setdefault(m or primero, []).append(linea)
    nuevo = "\n".join(cabecera + diario[hasta:]).rstrip("\n") + "\n"
    return nuevo, por_mes


# ---------------------------------------------------------------------------
# Lo que toca git, la plataforma y los otros scripts
# ---------------------------------------------------------------------------

def _git(*args: str, cwd: Path | str | None = None, check: bool = True) -> subprocess.CompletedProcess:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"git {' '.join(args[:2])}: {r.stderr.strip()[:300]}")
    return r


def _mostrar(ruta: str, cwd: Path | str | None = None) -> str | None:
    """Un archivo del cuaderno como está en GitHub (sin traer el cuaderno entero)."""
    r = _git("show", f"origin/{RAMA}:{ruta}", cwd=cwd, check=False)
    return r.stdout if r.returncode == 0 else None


def _cuaderno(arg: str | None) -> Path:
    if arg:
        return Path(arg)
    if os.environ.get("S"):
        return Path(os.environ["S"]) / "cuaderno"
    raise SystemExit("¿Dónde está el cuaderno? Pasá --cuaderno o exportá S (skill cuaderno-de-hallazgos).")


def _union(cuaderno: Path) -> None:
    """Que git junte solo lo que escriben varios a la vez (sin tocar la rama: va en el .git de esta copia)."""
    ruta = Path(_git("rev-parse", "--git-path", "info/attributes", cwd=cuaderno).stdout.strip())
    if not ruta.is_absolute():
        ruta = cuaderno / ruta
    ruta.parent.mkdir(parents=True, exist_ok=True)
    antes = ruta.read_text(encoding="utf-8") if ruta.exists() else ""
    faltan = [f"{patron} merge=union" for patron in UNION if f"{patron} merge=union" not in antes]
    if faltan:
        ruta.write_text(antes + ("" if antes.endswith("\n") or not antes else "\n") + "\n".join(faltan) + "\n",
                        encoding="utf-8")


# Los nombres y las direcciones que dio `contactos` en esta máquina: afuera del cuaderno y del repo (una carpeta
# temporal de la sesión), solo para que `subir`, `buzon` y `anotar` no los dejen pasar al cuaderno público.
VISTOS = Path(tempfile.gettempdir()) / "escuadron-contactos-vistos.json"


def _vistos() -> list[str]:
    try:
        return [str(x) for x in json.loads(VISTOS.read_text(encoding="utf-8")) if str(x).strip()]
    except (OSError, ValueError, TypeError):
        return []


def _recordar_vistos(gente: list[dict]) -> None:
    nombres = set(_vistos()) | {str(g.get("nombre") or "").strip() for g in gente or [] if isinstance(g, dict)}
    try:
        VISTOS.write_text(json.dumps(sorted(n for n in nombres if n), ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def _sin_privado(texto: str, donde: str) -> None:
    """Corta antes de escribir en el cuaderno un texto con una dirección de mail o un nombre de `contactos`."""
    hallado = privado_en([(donde, 1, texto)], _vistos())
    if hallado:
        raise SystemExit(f"No se anotó: {donde} trae {hallado[0]['que']}, y el cuaderno es público. Escribilo sin eso "
                         "(«alguien de <área>»).")


def _privado_por_subir(cuaderno: Path) -> list[dict]:
    """Lo privado en lo que esta copia tiene sin subir (lo que está listo para el commit y los commits sin push)."""
    base = f"origin/{RAMA}"
    tiene_base = _git("rev-parse", "--verify", "-q", base, cwd=cuaderno, check=False).returncode == 0
    diff = _git("diff", "--cached", "-U0", "--no-color", "--no-ext-diff", *([base] if tiene_base else []), "--",
                "cuaderno", cwd=cuaderno, check=False).stdout
    return privado_en(_lineas_agregadas(diff), _vistos())


def subir(cuaderno: Path, mensaje: str, intentos: int = 3) -> int:
    """Commit de lo que haya y push. Si GitHub tiene algo más nuevo, se pone encima (lo de varios se junta solo). Si
    choca otra cosa, no fuerza nada: deja todo como estaba y dice qué archivo (2). Si lo nuevo trae algo privado, no
    sube nada, deja lo sin subir como cambios de la copia (así no queda en la historia) y dice dónde (6)."""
    _union(cuaderno)
    _git("add", "-A", "cuaderno", cwd=cuaderno)
    privado = _privado_por_subir(cuaderno)
    if privado:
        base = f"origin/{RAMA}"
        if _git("merge-base", "--is-ancestor", base, "HEAD", cwd=cuaderno, check=False).returncode == 0:
            _git("reset", "-q", "--mixed", base, cwd=cuaderno, check=False)
        else:
            _git("reset", "-q", cwd=cuaderno, check=False)
        print(json.dumps({"subido": False, "privado": privado[:20], "que_hacer": "el cuaderno es público: sacá eso de "
                          "esas líneas («alguien de <área>») y volvé a subir"}, ensure_ascii=False))
        return 6
    if _git("diff", "--cached", "--quiet", cwd=cuaderno, check=False).returncode != 0:
        _git("commit", "-q", "-m", mensaje, cwd=cuaderno)
    for _ in range(intentos):
        if _git("push", "-q", "origin", f"HEAD:{RAMA}", cwd=cuaderno, check=False).returncode == 0:
            return 0
        _git("fetch", "-q", "origin", RAMA, cwd=cuaderno, check=False)
        if _git("rebase", "-q", f"origin/{RAMA}", cwd=cuaderno, check=False).returncode != 0:
            choques = _git("diff", "--name-only", "--diff-filter=U", cwd=cuaderno, check=False).stdout.split()
            _git("rebase", "--abort", cwd=cuaderno, check=False)
            print(json.dumps({"subido": False, "choca": choques, "que_hacer": "traé lo nuevo, rehacé tu cambio "
                              "encima de lo que escribió el otro y volvé a subir"}, ensure_ascii=False))
            return 2
    print(json.dumps({"subido": False, "que_hacer": "GitHub no deja subir: reintentá en un rato"}, ensure_ascii=False))
    return 1


def _traer(cuaderno: Path) -> None:
    _union(cuaderno)
    _git("fetch", "-q", "origin", RAMA, cwd=cuaderno)
    _git("rebase", "-q", f"origin/{RAMA}", cwd=cuaderno)


def _vuelta_de(cuaderno: Path, crear: bool = False) -> str | None:
    """El id de esta vuelta (una sesión de una rutina, con su propia copia del cuaderno): se guarda en el .git de la
    copia, no en el cuaderno. Lo crea `tomar`; `latido`, `sostener` y `soltar` usan el mismo."""
    archivo = Path(_git("rev-parse", "--absolute-git-dir", cwd=cuaderno).stdout.strip()) / "escuadron-vuelta"
    if archivo.exists():
        guardado = archivo.read_text(encoding="utf-8").strip()
        if guardado:
            return guardado
    if not crear:
        return None
    nuevo = secrets.token_hex(4)
    archivo.write_text(nuevo, encoding="utf-8")
    return nuevo


def _aparte(cuaderno: Path) -> Path:
    """Una segunda copia del cuaderno (un worktree al lado de esta) solo para los candados: así tomarlos, el latido
    en segundo plano y soltarlos nunca tocan lo que la vuelta está escribiendo en su copia."""
    aparte = cuaderno.parent / f".{cuaderno.name}-candados"
    if not (aparte / ".git").exists():
        _git("fetch", "-q", "origin", RAMA, cwd=cuaderno, check=False)
        _git("worktree", "prune", cwd=cuaderno, check=False)
        _git("worktree", "add", "-q", "--detach", str(aparte), f"origin/{RAMA}", cwd=cuaderno)
    return aparte


def _cambiar_aparte(cuaderno: Path, ruta: str, cambio, mensaje: str, intentos: int = 3) -> tuple[int, dict]:
    """Lee `ruta` como está en GitHub, le aplica `cambio(texto) -> (código, texto nuevo o None, salida)` y lo sube
    desde la copia aparte. Si otro subió algo en el medio, vuelve a leer y a decidir."""
    aparte = _aparte(cuaderno)
    for _ in range(intentos):
        _git("fetch", "-q", "origin", RAMA, cwd=aparte, check=False)
        _git("reset", "-q", "--hard", f"origin/{RAMA}", cwd=aparte)
        archivo = aparte / ruta
        codigo, nuevo, salida = cambio(archivo.read_text(encoding="utf-8") if archivo.exists() else "")
        if nuevo is None:
            return codigo, salida
        archivo.parent.mkdir(parents=True, exist_ok=True)
        archivo.write_text(nuevo, encoding="utf-8")
        _git("add", ruta, cwd=aparte)
        _git("commit", "-q", "-m", mensaje, cwd=aparte)
        if _git("push", "-q", "origin", f"HEAD:{RAMA}", cwd=aparte, check=False).returncode == 0:
            _git("fetch", "-q", "origin", RAMA, cwd=cuaderno, check=False)
            return codigo, salida
    return 1, {"que_hacer": "no se pudo subir: probá en la próxima vuelta"}


def un_candado(cuaderno: Path, ruta: str, orden: str, quien: str | None, que: str | None, ahora: datetime,
               vuelta: str | None = None, ya_hecho=None) -> int:
    """tomar, latido o soltar el candado de `ruta` (el de construir o el de la reunión de un día), como esta vuelta.
    tomar: 0 (es de esta vuelta), 3 (lo tiene otra vuelta, con latido); latido y soltar: 4 si no es de esta vuelta.
    Con `ya_hecho() -> bool` (la reunión), tomar da 5 si ya está hecho."""
    if orden == "tomar" and ya_hecho is not None and ya_hecho():
        print(json.dumps({"tomado": False, "ya_hecho": True}, ensure_ascii=False))
        return 5
    vuelta = vuelta or _vuelta_de(cuaderno, crear=(orden == "tomar"))

    def cambio(texto: str):
        c = leer_candado(texto)
        suyo = es_de_esta_vuelta(c, vuelta)
        if orden == "tomar":
            if not candado_libre(c, ahora) and not suyo:
                return 3, None, {"tomado": False, "lo_tiene": c.get("quien"), "que": c.get("que")}
            nuevo = {"quien": quien, "vuelta": vuelta, "que": _limpio(que or ""),
                     "desde": c.get("desde") if suyo else utc(ahora), "latido": utc(ahora)}
            return 0, escribir_candado(nuevo), {"tomar": True, **nuevo}
        if orden == "latido":
            if not suyo:
                return 4, None, {"latido": False, "lo_tiene": c.get("quien") or None}
            nuevo = {**c, "latido": utc(ahora)}
            return 0, escribir_candado(nuevo), {"latido": True, **nuevo}
        # soltar
        if not suyo:
            return (0 if not c.get("quien") else 4), None, {"soltado": False, "lo_tiene": c.get("quien") or None}
        nuevo = {"quien": "", "vuelta": "", "que": "", "desde": "", "latido": "",
                 "solto": f"{c.get('quien')} {utc(ahora)}"}
        return 0, escribir_candado(nuevo), {"soltado": True}

    codigo, salida = _cambiar_aparte(cuaderno, ruta, cambio, f"Candado: {orden} ({quien or 'esta vuelta'})")
    print(json.dumps({"vuelta": vuelta, **salida}, ensure_ascii=False))
    return codigo


def candado(cuaderno: Path, orden: str, quien: str | None, que: str | None, ahora: datetime,
            vuelta: str | None = None) -> int:
    """ver, tomar, latido o soltar el candado de construir (cuaderno/candado.txt)."""
    if orden == "ver":
        _git("fetch", "-q", "origin", RAMA, cwd=cuaderno, check=False)
        c = leer_candado(_mostrar(CANDADO, cwd=cuaderno))
        print(json.dumps({**c, "libre": candado_libre(c, ahora),
                          "es_de_esta_vuelta": es_de_esta_vuelta(c, vuelta or _vuelta_de(cuaderno))},
                         ensure_ascii=False))
        return 0
    if orden == "tomar" and quien not in AGENTES:
        raise SystemExit(f"--quien es uno de {', '.join(AGENTES)}.")
    return un_candado(cuaderno, CANDADO, orden, quien, que, ahora, vuelta)


def ruta_de_la_reunion(dia: date) -> str:
    return f"cuaderno/dias/{dia.isoformat()}.reunion.txt"


def reunion(cuaderno: Path, orden: str, rutina: str | None, ahora: datetime, vuelta: str | None = None) -> int:
    """tomar, latido o soltar la reunión de hoy: así dos vueltas no hacen dos reuniones (la mañana y la primera del
    día, o la del día que se pasa de la hora). tomar da 5 si el acta de hoy ya dice `reunion: hecha <UTC>`."""
    hoy = hoy_mvd(ahora)

    def ya_hecha() -> bool:
        _git("fetch", "-q", "origin", RAMA, cwd=cuaderno, check=False)
        return reunion_del_acta(_mostrar(f"cuaderno/dias/{hoy.isoformat()}.md", cwd=cuaderno))[0] == "hecha"

    return un_candado(cuaderno, ruta_de_la_reunion(hoy), orden, rutina or "reunion", "La reunión del día", ahora,
                      vuelta, ya_hecho=ya_hecha if orden == "tomar" else None)


def sostener(hacer_latido, minutos: int, dormir=time.sleep, reloj=time.monotonic) -> int:
    """El latido cada 20 minutos, en segundo plano, mientras la vuelta vive: termina cuando el candado ya no es suyo
    (lo soltó o lo perdió) o a los `minutos`. Si la sesión se corta, este proceso se corta con ella y el candado vence
    a los 70 minutos. `hacer_latido()` devuelve el código de `latido`."""
    empezo = reloj()
    while reloj() - empezo < minutos * 60:
        dormir(CADA_LATIDO.total_seconds())
        if hacer_latido() == 4:
            return 0
    return 0


def _agregar(archivo: Path, cabecera: str, linea: str) -> None:
    archivo.parent.mkdir(parents=True, exist_ok=True)
    nuevo = not archivo.exists() or not archivo.read_text(encoding="utf-8").strip()
    with archivo.open("a", encoding="utf-8", newline="\n") as f:
        if nuevo:
            f.write(cabecera + "\n")
        f.write(linea + "\n")


def _pedidos_py():
    """pedidos.py (de pedidos-de-cambios), para usar su _pedir y su _entrar con la cuenta de agente."""
    ruta = RAIZ / ".claude" / "skills" / "pedidos-de-cambios" / "scripts" / "pedidos.py"
    spec = importlib.util.spec_from_file_location("pedidos_del_dia", ruta)
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def _contar_mails(procesados: str | None) -> int | None:
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write(procesados or "")
    r = subprocess.run([sys.executable, str(RAIZ / ".claude/skills/correo-del-equipo/scripts/correo.py"), "leer",
                        "--procesados", f.name, "--dias", "3"], capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    try:
        return len(json.loads(r.stdout)) if r.returncode == 0 else None
    except ValueError:
        return None


def pedidos_para_mover(por_estado: dict) -> int:
    """Lo que la pizarra le pide a esta vuelta: planes para armar o rehacer y lo aprobado para construir. Lo de
    `lo_construye: Claude con Ivan` no cuenta. Pura."""
    n = 0
    for estado, lista in (por_estado or {}).items():
        for p in lista:
            if "lo_construye: claude con ivan" in str(p.get("plan") or "").lower():
                continue
            if estado == "aprobado" or (estado == "anotado" and (not str(p.get("plan") or "").strip()
                                                                 or str(p.get("respuesta") or "").strip())):
                n += 1
    return n


def _contar_pedidos() -> int | None:
    r = subprocess.run([sys.executable, str(RAIZ / ".claude/skills/pedidos-de-cambios/scripts/pedidos.py"), "lista"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return pedidos_para_mover(json.loads(r.stdout)) if r.returncode == 0 else None
    except ValueError:
        return None


def rapido(ahora: datetime) -> int:
    local = ahora.astimezone(MVD)
    hoy = local.date()
    _git("fetch", "-q", "origin", RAMA, check=False)
    acta = _mostrar(f"cuaderno/dias/{hoy.isoformat()}.md")
    estados = ultimos_estados(_mostrar(f"cuaderno/dias/{hoy.isoformat()}.estado.tsv"))
    presupuesto = como_va(sumar_presupuesto(_mostrar("cuaderno/presupuesto.tsv"), lunes_de(hoy)))
    d = decidir(hora=local.hour, dia=local.isoweekday(), acta=acta, estados=estados,
                candado=leer_candado(_mostrar(CANDADO)),
                reunion=leer_candado(_mostrar(ruta_de_la_reunion(hoy))),
                mails=_contar_mails(_mostrar("cuaderno/correo/procesados.txt")), pedidos=_contar_pedidos(),
                consultas=len([b for b in buzon_abierto(_mostrar("cuaderno/equipo/buzon.tsv"))
                               if b["tipo"] == "consulta"]),
                presupuesto=presupuesto, ahora=ahora)
    print(json.dumps(d, ensure_ascii=False, indent=1))
    return 0 if d["seguir"] else 10


def _texto_del_cuaderno(cuaderno: Path | None, ruta: str) -> str | None:
    if cuaderno is not None and (cuaderno / ruta).exists():
        return (cuaderno / ruta).read_text(encoding="utf-8")
    return _mostrar(ruta)


def _fecha(valor: str | None, ahora: datetime) -> date:
    """--fecha: «ayer» (el último día hábil), «hoy» o AAAA-MM-DD."""
    hoy = hoy_mvd(ahora)
    v = str(valor or "hoy").strip().lower()
    if v == "hoy":
        return hoy
    if v == "ayer":
        return dia_habil_anterior(hoy)
    try:
        return date.fromisoformat(v)
    except ValueError:
        raise SystemExit("--fecha es «ayer» (el último día hábil), «hoy» o AAAA-MM-DD.") from None


def contactos(area: str) -> int:
    pedidos = _pedidos_py()
    duenos = cargar_duenos()
    a = str(area or "").strip().lower()
    if a in duenos.get("confidenciales", {}) or a.replace("-", "_").startswith("clientes_vip"):
        print(json.dumps({"area": area, "gente": [], "por_que": "es confidencial: a quién escribirle lo decide "
                          "Valentina en su rutina, no la mesa"}, ensure_ascii=False, indent=1))
        return 0
    prefijos = lo_que_anota_el_registro(area, duenos)
    if not prefijos:
        print(json.dumps({"area": area, "gente": [], "por_que": "el registro de la plataforma todavía no anota lo que "
                          "se hace en esta área (es el compromiso de Tomás): no hay a quién buscar por acá. Si querés "
                          "saber cómo se usa, contalo en la mesa."}, ensure_ascii=False, indent=1))
        return 0
    pedidos._entrar()
    juntos: dict[str, dict] = {}
    for prefijo in prefijos:
        for g in pedidos._pedir("GET", f"/escuadron/uso/contactos?area={prefijo}") or []:
            ya = juntos.setdefault(g["correo"], {**g, "veces": 0})
            ya["veces"] += int(g.get("veces") or 0)
    gente = sorted(juntos.values(), key=lambda g: -g["veces"])[:3]
    _recordar_vistos(gente)
    print("SOLO PARA ESTA SESIÓN: no lo anotes en el cuaderno, el acta, un PR ni el repo (`subir` lo frena).")
    print(json.dumps(gente, ensure_ascii=False, indent=1))
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cuaderno", help="la carpeta de la rama del cuaderno (si no, $S/cuaderno)")
    sub = p.add_subparsers(dest="orden", required=True)
    sub.add_parser("rapido")
    su = sub.add_parser("subir"); su.add_argument("--mensaje", required=True)
    ca = sub.add_parser("candado")
    ca.add_argument("que_hago", choices=("ver", "tomar", "latido", "soltar", "sostener"))
    ca.add_argument("--quien", choices=AGENTES); ca.add_argument("--que")
    ca.add_argument("--vuelta", help="el id de la vuelta (si no, el que se guardó en esta copia al tomarlo)")
    ca.add_argument("--minutos", type=int, default=180, help="sostener: hasta cuánto como mucho")
    re_ = sub.add_parser("reunion")
    re_.add_argument("que_hago", choices=("tomar", "latido", "soltar", "sostener"))
    re_.add_argument("--rutina", choices=("manana", "dia"), default="dia")
    re_.add_argument("--vuelta"); re_.add_argument("--minutos", type=int, default=120)
    pl = sub.add_parser("plan"); pl.add_argument("--fecha", default="hoy", help="ayer (el último día hábil), hoy o "
                                                                               "AAAA-MM-DD")
    sub.add_parser("ayer")
    es = sub.add_parser("estado"); es.add_argument("n", type=int); es.add_argument("estado", choices=ESTADOS)
    es.add_argument("--quien", required=True, choices=AGENTES); es.add_argument("--detalle", default="")
    es.add_argument("--sin-subir", action="store_true")
    bz = sub.add_parser("buzon"); bz.add_argument("que_hago", choices=("ver", "dejar", "contestar", "leida"))
    bz.add_argument("id", nargs="?"); bz.add_argument("--de", choices=AGENTES); bz.add_argument("--para")
    bz.add_argument("--tipo", choices=("nota", "consulta"), default="nota"); bz.add_argument("--texto", default="")
    sub.add_parser("presupuesto")
    an = sub.add_parser("anotar"); an.add_argument("--rutina", required=True, choices=RUTINAS)
    an.add_argument("--bolsa", required=True, choices=BOLSAS); an.add_argument("--quien", required=True)
    an.add_argument("--que", default=""); an.add_argument("--minutos", type=int, required=True)
    an.add_argument("--subagentes", type=int, default=0); an.add_argument("--opus", type=int, default=0)
    us = sub.add_parser("uso"); us.add_argument("--dias", type=int, default=7)
    co = sub.add_parser("contactos"); co.add_argument("area")
    du = sub.add_parser("dueno"); du.add_argument("cosa")
    ad = sub.add_parser("archivar-diario"); ad.add_argument("--dejar", type=int, default=DEJAR_EN_EL_DIARIO)
    a = p.parse_args(argv)
    ahora = ahora_utc()
    hoy = hoy_mvd(ahora).isoformat()

    if a.orden == "rapido":
        return rapido(ahora)
    if a.orden == "dueno":
        print(dueno_de(a.cosa, cargar_duenos()))
        return 0
    if a.orden == "ayer":
        print(dia_habil_anterior(hoy_mvd(ahora)).isoformat())
        return 0
    if a.orden == "presupuesto":
        cuaderno = _cuaderno(a.cuaderno) if (a.cuaderno or os.environ.get("S")) else None
        tsv = _texto_del_cuaderno(cuaderno, "cuaderno/presupuesto.tsv")
        print(json.dumps(como_va(sumar_presupuesto(tsv, lunes_de(hoy_mvd(ahora)))), ensure_ascii=False, indent=1))
        return 0
    if a.orden == "contactos":
        return contactos(a.area)
    if a.orden == "uso":
        pedidos = _pedidos_py()
        pedidos._entrar()
        resumen = pedidos._pedir("GET", f"/escuadron/uso?dias={max(1, min(a.dias, 90))}")
        print(json.dumps({"dias": resumen.get("dias"), "personas": resumen.get("personas"),
                          "ia_usd": resumen.get("ia", {}).get("usd"),
                          "ia_del_escuadron_usd": resumen.get("ia", {}).get("del_escuadron_usd"),
                          "por_dueno": uso_por_dueno(resumen, cargar_duenos())}, ensure_ascii=False, indent=1))
        return 0
    if a.orden == "plan":
        cuaderno = _cuaderno(a.cuaderno) if (a.cuaderno or os.environ.get("S")) else None
        dia = _fecha(a.fecha, ahora).isoformat()
        plan = plan_del_acta(_texto_del_cuaderno(cuaderno, f"cuaderno/dias/{dia}.md"))
        estados = ultimos_estados(_texto_del_cuaderno(cuaderno, f"cuaderno/dias/{dia}.estado.tsv"))
        for cosa in plan:
            e = estados.get(cosa["n"])
            cosa["estado"] = e["estado"] if e else "pendiente"
            if e:
                cosa["desde"] = utc(e["cuando"]) if e["cuando"] else ""
        print(json.dumps({"fecha": dia, "plan": plan}, ensure_ascii=False, indent=1))
        return 0

    cuaderno = _cuaderno(a.cuaderno)
    if a.orden == "subir":
        return subir(cuaderno, a.mensaje)
    if a.orden == "candado":
        if a.que_hago == "sostener":
            vuelta = a.vuelta or _vuelta_de(cuaderno)
            if not vuelta:
                raise SystemExit("Primero `candado tomar`: sostener es para el candado de esta vuelta.")
            return sostener(lambda: candado(cuaderno, "latido", a.quien, None, ahora_utc(), vuelta), a.minutos)
        return candado(cuaderno, a.que_hago, a.quien, a.que, ahora, a.vuelta)
    if a.orden == "reunion":
        if a.que_hago == "sostener":
            vuelta = a.vuelta or _vuelta_de(cuaderno)
            if not vuelta:
                raise SystemExit("Primero `reunion tomar`: sostener es para la reunión de esta vuelta.")
            return sostener(lambda: reunion(cuaderno, "latido", a.rutina, ahora_utc(), vuelta), a.minutos)
        return reunion(cuaderno, a.que_hago, a.rutina, ahora, a.vuelta)
    if a.orden == "archivar-diario":
        cerebro = cuaderno / "cuaderno" / "CEREBRO.md"
        nuevo, por_mes = archivar_diario(cerebro.read_text(encoding="utf-8") if cerebro.exists() else "",
                                         hoy[:7], a.dejar)
        for mes, lineas in sorted(por_mes.items()):
            archivo = cuaderno / "cuaderno" / "cerebro" / f"{mes}.md"
            archivo.parent.mkdir(parents=True, exist_ok=True)
            antes = archivo.read_text(encoding="utf-8") if archivo.exists() else f"# 🧠 El diario de {mes}\n\n"
            archivo.write_text(antes.rstrip("\n") + "\n" + "\n".join(lineas) + "\n", encoding="utf-8")
        if por_mes:
            cerebro.write_text(nuevo, encoding="utf-8")
        print(json.dumps({"archivado": {m: len(l) for m, l in sorted(por_mes.items())},
                          "que_sigue": "equipo.py subir --mensaje \"La retro: el diario archivado\""},
                         ensure_ascii=False))
        return 0
    if a.orden == "estado":
        _sin_privado(a.detalle, "el detalle")
        _agregar(cuaderno / "cuaderno" / "dias" / f"{hoy}.estado.tsv", CABECERA_ESTADO,
                 "\t".join((utc(ahora), str(a.n), a.estado, a.quien, _limpio(a.detalle))))
        return 0 if a.sin_subir else subir(cuaderno, f"Plan del día: la {a.n}, {a.estado} ({a.quien})")
    if a.orden == "anotar":
        # Clientes VIP es confidencial y el presupuesto es público: de esa rutina queda solo «Clientes VIP».
        que = QUE_DE_VIP if a.rutina == "vip" else a.que
        if not str(que).strip():
            raise SystemExit("Falta --que.")
        _sin_privado(que, "--que")
        _agregar(cuaderno / "cuaderno" / "presupuesto.tsv", CABECERA_PRESUPUESTO,
                 "\t".join((hoy, a.rutina, a.bolsa, _limpio(a.quien), _limpio(que), str(max(0, a.minutos)),
                            str(max(0, a.subagentes)), str(max(0, a.opus)))))
        return 0
    if a.orden == "buzon":
        archivo = cuaderno / "cuaderno" / "equipo" / "buzon.tsv"
        if a.que_hago == "ver":
            texto = archivo.read_text(encoding="utf-8") if archivo.exists() else _mostrar("cuaderno/equipo/buzon.tsv")
            print(json.dumps(buzon_abierto(texto, a.para), ensure_ascii=False, indent=1))
            return 0
        if not a.de:
            raise SystemExit("Falta --de.")
        _sin_privado(a.texto, "el texto")
        if a.que_hago == "dejar":
            if a.para not in AGENTES or not a.texto.strip():
                raise SystemExit(f"--para es uno de {', '.join(AGENTES)}, y va --texto.")
            nuevo_id = f"{ahora.strftime('%Y%m%d%H%M%S')}-{a.de}"
            _agregar(archivo, CABECERA_BUZON, "\t".join((nuevo_id, utc(ahora), a.de, a.para, a.tipo,
                                                         _limpio(a.texto)[:500], "")))
            print(nuevo_id)
        else:
            if not a.id:
                raise SystemExit("Falta el id de la consulta o de la nota.")
            tipo = "respuesta" if a.que_hago == "contestar" else "leida"
            _agregar(archivo, CABECERA_BUZON, "\t".join((f"{ahora.strftime('%Y%m%d%H%M%S')}-{a.de}", utc(ahora), a.de,
                                                         "", tipo, _limpio(a.texto)[:500], a.id)))
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
