"""La memoria de los agentes del Escuadrón, en el Drive de las lechuzas (desde el 01/01/2027).

Ivan (31/12/2026): «Supabase va a desaparecer; todo lo que no sea Clientes VIP puede pasar al Drive». La biblioteca
ya estaba ahí (app/services/biblioteca.py); ahora también la memoria de cada uno, que hasta ese día eran filas de
agente_memoria.

Cada nota es algo que un integrante aprendió (una corrección de Ivan, algo que pasó en la plataforma, lo que estudió,
lo que la gente le corrigió en sus tareas con la API), con de dónde salió. Cuando deja de valer no se borra: se
retira (activo=False) y queda la nueva. Los ámbitos: «oficio» y «para_estudiar» (los ocho) y los de las tareas con la
API («precios», «finanzas», «campanas», «cenefas», «rrss»: app/services/agentes.py). Las rutas son las de siempre
(routes/agentes.py: GET y POST /agentes/{agente}/memoria, /retirar y lo-que-sabe), con el mismo contrato.

**Clientes VIP no.** La memoria de Clientes VIP (ámbito «clientes_vip», de Valentina) sigue en la base, en
agente_memoria, con sus rutas (routes/clientes_vip.py: POST y PATCH /clientes-vip/memoria), hasta que pase a
Salesforce. Acá no entra ni ese ámbito ni una nota que hable de Clientes VIP (biblioteca.es_confidencial, la misma
regla que la biblioteca): la ruta dice 422 y a dónde va.

En el Drive queda así:

    Memoria del Escuadrón/         privada: la ve solo la casilla del Escuadrón, nunca con link
        memoria.json               todas las notas (activas y retiradas) de los ocho

- **Un solo archivo**, que se reescribe en el lugar: el mismo id siempre, así leerlo es un pedido (nada de buscarlo
  cada vez, que en Drive puede tardar en aparecer) y Drive guarda sus versiones anteriores para volver atrás a mano.
  Con unas decenas de notas pesa unos KB.
- **El número de cada nota** (el que usan las rutinas para retirarla) no cambia: las que vinieron de la base
  (scripts/memoria_al_drive.py) conservan el suyo y las nuevas empiezan en ID_DESDE, así nunca chocan con una de la
  base aunque la copia se corra después de publicar.
- **Escribir** (anotar, retirar) lee el archivo recién del Drive (no el de memoria: lo puede haber cambiado la copia)
  y lo reescribe: dos pedidos, de a una escritura por vez (un candado: el servidor corre en un solo proceso). La
  misma nota activa (mismo agente, ámbito, tema y texto) no se duplica: si la rutina la manda de nuevo porque no le
  llegó la respuesta, vuelve la que ya estaba.
- **Leer:** lo leído queda en memoria; por CACHE_S se usa sin preguntarle al Drive y, hasta VIEJO_S, se usa mientras
  se lee de nuevo de fondo. Lo que se escribe queda en memoria al toque. Sin nada en memoria se espera al Drive como
  mucho PLAZO_LECTURA_S. Si no contesta, SinMemoria (NO_CONTESTA, con el motivo sin secretos), nunca un 500; y por
  RESPIRO_S no se lo vuelve a esperar (se dice al toque y se prueba de fondo).
- **Roto** (memoria.json no es la memoria): no se lee ni se escribe encima, así nunca queda una memoria vacía por un
  error. SinMemoria con «la memoria está rota»; se arregla volviendo a una versión anterior del archivo en el Drive.

Una nota (en el archivo y en lo que devuelven las rutas, sin «actualizada»):

    id, agente, ambito, tema, texto, fuente, activo, creada (ISO, UTC), actualizada (cuándo se retiró, o null)

Lo de armar, leer y ordenar es puro, para probarlo sin red (y lo del Drive, con su API falsa: tests/drive_falso.py).
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Iterable

from app.services import biblioteca

logger = logging.getLogger(__name__)

RAIZ_DRIVE = "Memoria del Escuadrón"
ARCHIVO = "memoria.json"
VERSION = 1
JSON = "application/json"
AMBITO_VIP = "clientes_vip"
# Las notas nuevas empiezan acá; las de la base (hasta el 01/01/2027, la más alta era la 35) conservan su número.
ID_DESDE = 10_000
MAX_TEMA = 120
MAX_TEXTO = 2000
MAX_FUENTE = 240

CACHE_S = 60.0
VIEJO_S = 30 * 60.0
PLAZO_LECTURA_S = 8.0
PLAZO_ESCRITURA_S = 30.0
RESPIRO_S = 30.0

NO_CONTESTA = "La memoria del Drive no contesta ahora. Probá de nuevo en un rato."
NO_SE_GUARDO = "La nota puede no haber quedado: volvé a mandarla (la misma no se duplica)."
ES_DE_CLIENTES_VIP = ("Lo de Clientes VIP no va a esta memoria, que está en el Drive: anotalo en la de Clientes VIP "
                      "(POST /clientes-vip/memoria), que sigue en la base.")
SIN_PERMISO = "el servidor no tiene el permiso del Drive del Escuadrón"
ROTA = "la memoria está rota"


# ---------------------------------------------------------------------------
# Lo puro
# ---------------------------------------------------------------------------

def _una_linea(texto: str | None) -> str:
    return " ".join((texto or "").split())


def iso(valor: Any) -> str | None:
    """Una fecha como va en el archivo: ISO en UTC, al segundo (así se ordenan como texto). Pura."""
    m = biblioteca.momento(valor) if valor else None
    return m.astimezone(timezone.utc).isoformat(timespec="seconds") if m else None


def validar(ambito: str, *textos: str | None) -> None:
    """ValueError (en castellano, para la rutina) si es de Clientes VIP: ni su ámbito ni algo que hable de eso. Pura."""
    if ambito == AMBITO_VIP or biblioteca.es_confidencial(*textos):
        raise ValueError(ES_DE_CLIENTES_VIP)


def vacia() -> dict:
    return {"version": VERSION, "actualizado": None, "notas": []}


def _es_nota(n: Any) -> bool:
    return (isinstance(n, dict) and isinstance(n.get("id"), int) and not isinstance(n.get("id"), bool)
            and bool(n.get("agente")) and bool(n.get("ambito")) and n.get("ambito") != AMBITO_VIP)


def leer_archivo(datos: bytes | str | None) -> dict:
    """La memoria, de lo que tiene memoria.json (vacía si no tiene nada). Lo que no es una nota se deja afuera (y
    Clientes VIP, por si alguien lo puso a mano). ValueError si no se entiende: está rota. Pura."""
    if not datos:
        return vacia()
    d = json.loads(datos)
    if not isinstance(d, dict) or not isinstance(d.get("notas"), list):
        raise ValueError("memoria.json no es la memoria de los agentes")
    notas = [{**n, "activo": n.get("activo", True) is not False} for n in d["notas"] if _es_nota(n)]
    return {"version": d.get("version") or VERSION, "actualizado": d.get("actualizado"), "notas": notas}


def en_bytes(doc: dict) -> bytes:
    """Legible si alguien lo abre en el Drive (una nota por bloque). Pura."""
    return json.dumps(doc, ensure_ascii=False, indent=1).encode("utf-8")


def proximo_id(notas: Iterable[dict]) -> int:
    return max([ID_DESDE - 1, *(n["id"] for n in notas)]) + 1


def nota_nueva(notas: list[dict], agente: str, ambito: str, tema: str, texto: str, fuente: str = "",
               ahora: datetime | None = None) -> tuple[dict, bool]:
    """(la nota, si es nueva). La misma activa (mismo agente, ámbito, tema y texto) vuelve tal cual: así reintentar
    no la duplica. ValueError si es de Clientes VIP o le falta algo. Pura."""
    tema, texto, fuente = _una_linea(tema)[:MAX_TEMA], (texto or "").strip()[:MAX_TEXTO], _una_linea(fuente)[:MAX_FUENTE]
    if not agente or not ambito or not tema or not texto:
        raise ValueError("Cada nota tiene agente, ámbito, tema y texto.")
    validar(ambito, tema, texto, fuente)
    for n in notas:
        if (n["activo"] and (n["agente"], n["ambito"]) == (agente, ambito) and _una_linea(n.get("tema")) == tema
                and _una_linea(n.get("texto")) == _una_linea(texto)):
            return n, False
    return {"id": proximo_id(notas), "agente": agente, "ambito": ambito, "tema": tema, "texto": texto,
            "fuente": fuente, "activo": True, "creada": iso(ahora or datetime.now(timezone.utc)),
            "actualizada": None}, True


def nota_de_fila(fila: Any) -> dict:
    """Una fila de agente_memoria como nota del Drive, con su número (para la copia). ValueError si no va: Clientes
    VIP o alguien que no es del Escuadrón. Pura."""
    from app.services import escuadron

    def valor(campo: str):
        return fila.get(campo) if isinstance(fila, dict) else getattr(fila, campo, None)

    agente, ambito = valor("agente") or "", valor("ambito") or ""
    validar(ambito, valor("tema"), valor("texto"), valor("fuente"))
    if agente not in escuadron.POR_CLAVE:
        raise ValueError(f"«{agente}» no es del Escuadrón")
    return {"id": int(valor("id")), "agente": agente, "ambito": ambito, "tema": _una_linea(valor("tema"))[:MAX_TEMA],
            "texto": (valor("texto") or "").strip(), "fuente": _una_linea(valor("fuente"))[:MAX_FUENTE],
            "activo": valor("activo") is not False, "creada": iso(valor("created_at")),
            "actualizada": iso(valor("updated_at"))}


def como_nota(n: dict) -> dict:
    """Lo que devuelven las rutas (el mismo contrato que cuando era una fila de la base). Pura."""
    return {"id": n["id"], "agente": n["agente"], "ambito": n["ambito"], "tema": n.get("tema") or "",
            "texto": n.get("texto") or "", "fuente": n.get("fuente") or "", "activo": bool(n.get("activo")),
            "creada": n.get("creada")}


def del_ambito(notas: list[dict], agente: str, ambito: str, todas: bool = False) -> list[dict]:
    """Las de un agente y un ámbito (las activas, o con `todas` también las retiradas), por tema y número. Pura."""
    sus = [n for n in notas if n["agente"] == agente and n["ambito"] == ambito and (todas or n["activo"])]
    return sorted(sus, key=lambda n: ((n.get("tema") or "").casefold(), n["id"]))


def recientes(notas: list[dict], agente: str, ambitos: Iterable[str], limite: int | None = None) -> list[dict]:
    """Las activas de un agente en esos ámbitos, de la más nueva a la más vieja (como las leía la base: la que se
    tocó último primero y, si no, la de número más alto). Pura."""
    ambitos = set(ambitos)
    sus = [n for n in notas if n["agente"] == agente and n["ambito"] in ambitos and n["activo"]]
    sus.sort(key=lambda n: (n.get("actualizada") is not None, n.get("actualizada") or "", n["id"]), reverse=True)
    return sus[:limite] if limite else sus


def cuantas(notas: list[dict], agente: str, ambito: str) -> int:
    return sum(1 for n in notas if n["agente"] == agente and n["ambito"] == ambito and n["activo"])


def de_todos(notas: list[dict], ambito: str) -> list[dict]:
    """Las activas de ese ámbito, de todos (la semana de estudio: lo que dejó cada uno para estudiar). Pura."""
    return sorted((n for n in notas if n["ambito"] == ambito and n["activo"]), key=lambda n: n["id"])


# ---------------------------------------------------------------------------
# En el Drive (con la API de scripts/drive_escuadron.py, como la biblioteca)
# ---------------------------------------------------------------------------

class SinMemoria(Exception):
    """El Drive no contestó, tardó de más, el archivo está roto o el servidor no tiene su permiso. `motivo`, sin
    secretos (drive_escuadron.error_sin_secretos)."""

    def __init__(self, motivo: str = ""):
        self.motivo = motivo
        super().__init__(NO_CONTESTA + (f" ({motivo})" if motivo else ""))


# Lo que se sabe del Drive: la memoria leída (y cuándo), los ids de la carpeta y del archivo, la conexión (guarda el
# permiso de una hora) y la lectura en curso. `gen` cambia con cada escritura: una lectura que empezó antes no pisa lo
# que dejó la escritura.
_estado: dict = {}
_escribiendo = threading.Lock()
_candado = threading.Lock()


def olvidar() -> None:
    """Para las pruebas (y un servidor recién prendido): se olvida lo leído, los ids y la conexión."""
    _estado.clear()
    _estado.update(doc=None, leido=-math.inf, raiz=None, archivo=None, drive=None, tarea=None, gen=0,
                   fallo=-math.inf)


olvidar()


def _de():
    return biblioteca.drive_modulo()


def _conexion():
    de = _de()
    if not de.hay_drive():
        raise SinMemoria(SIN_PERMISO)
    if _estado["drive"] is None:
        _estado["drive"] = de.Drive.conectar()
    return _estado["drive"]


def _ubicar(drive, crear: bool) -> tuple[str | None, str | None]:
    """(la carpeta «Memoria del Escuadrón», memoria.json), de memoria o buscándolos una vez. Sin `crear`, si no
    existen, None (leer no crea nada)."""
    de = _de()
    raiz = _estado["raiz"]
    if not raiz:
        if crear:
            raiz, _ = drive.carpeta(RAIZ_DRIVE)
        else:
            hay = drive.listar(de.consulta(RAIZ_DRIVE, "root", carpeta=True))
            raiz = hay[0]["id"] if hay else None
        if not raiz:
            return None, None
        _estado["raiz"] = raiz
    archivo = _estado["archivo"]
    if not archivo:
        hay = drive.listar(de.consulta(ARCHIVO, raiz, carpeta=False))
        archivo = hay[0]["id"] if hay else None
        _estado["archivo"] = archivo
    return raiz, archivo


def _olvidar_ids() -> None:
    _estado.update(raiz=None, archivo=None)


def _bajar(drive, crear: bool = False) -> tuple[str | None, str | None, bytes | None]:
    """(carpeta, archivo, lo que tiene). Si el archivo que se tenía anotado ya no está (lo borraron), se busca de
    nuevo una vez."""
    de = _de()
    for vuelta in range(2):
        raiz, archivo = _ubicar(drive, crear)
        if not archivo:
            return raiz, None, None
        try:
            return raiz, archivo, drive.leer(archivo)
        except de.ErrorDeDrive as e:
            if e.estado != 404 or vuelta:
                raise
            _olvidar_ids()
    return None, None, None


def _motivo(exc: BaseException) -> str:
    return _de().error_sin_secretos(exc)


def _leer_del_drive() -> dict:
    """Lee la memoria del Drive y la deja en memoria (si nadie escribió mientras tanto). Corre en un hilo."""
    gen = _estado["gen"]
    t0 = time.monotonic()
    try:
        _, _, datos = _bajar(_conexion())
        doc = leer_archivo(datos)
    except SinMemoria:
        _estado["fallo"] = time.monotonic()
        raise
    except ValueError as exc:
        _estado["fallo"] = time.monotonic()
        logger.error("memoria de los agentes: memoria.json está roto (%s); hay que volver a una versión anterior "
                     "en el Drive", type(exc).__name__)
        raise SinMemoria(ROTA) from None
    except Exception as exc:  # noqa: BLE001  (requests, Google: nunca el texto, que puede traer secretos)
        _estado["fallo"] = time.monotonic()
        motivo = _motivo(exc)
        logger.warning("memoria de los agentes: el Drive no contestó al leer (%s)", motivo)
        raise SinMemoria(motivo) from None
    with _candado:
        if _estado["gen"] == gen:
            _estado.update(doc=doc, leido=time.monotonic(), fallo=-math.inf)
    logger.info("memoria de los agentes: leída del Drive en %d ms (%d notas)", (time.monotonic() - t0) * 1000,
                len(doc["notas"]))
    return doc


def _lectura() -> asyncio.Task:
    """La lectura en curso, o una nueva: si llegan diez pedidos juntos, el Drive se lee una vez."""
    bucle = asyncio.get_running_loop()
    tarea = _estado["tarea"]
    if tarea is None or tarea.done() or tarea.get_loop() is not bucle:
        tarea = bucle.create_task(asyncio.to_thread(_leer_del_drive))
        tarea.add_done_callback(lambda t: t.cancelled() or t.exception())   # la de fondo no deja errores sueltos
        _estado["tarea"] = tarea
    return tarea


def _leer_de_fondo() -> None:
    if _de().hay_drive():
        _lectura()


async def leer(plazo: float | None = None) -> list[dict]:
    """Todas las notas (sin Clientes VIP). De memoria si se leyeron hace menos de CACHE_S; hasta VIEJO_S, también de
    memoria, y se leen de nuevo de fondo. Si no hay nada que sirva, se espera al Drive como mucho `plazo`
    (PLAZO_LECTURA_S) y SinMemoria si no contesta. Nunca devuelve una lista para cambiar: son las de memoria."""
    doc = _estado["doc"]
    edad = time.monotonic() - _estado["leido"]
    if doc is not None and edad < CACHE_S:
        return doc["notas"]
    if doc is not None and edad < VIEJO_S:
        _leer_de_fondo()
        return doc["notas"]
    if not _de().hay_drive():
        raise SinMemoria(SIN_PERMISO)
    if doc is None and time.monotonic() - _estado["fallo"] < RESPIRO_S:
        _leer_de_fondo()
        raise SinMemoria("no contestó hace un rato")
    try:
        return (await asyncio.wait_for(asyncio.shield(_lectura()), timeout=plazo or PLAZO_LECTURA_S))["notas"]
    except (SinMemoria, asyncio.TimeoutError) as exc:
        _estado["fallo"] = time.monotonic()
        if doc is not None:   # algo viejo es mejor que nada
            logger.warning("memoria de los agentes: se usa la de hace %d min (el Drive no contestó)", edad // 60)
            return doc["notas"]
        if isinstance(exc, SinMemoria):
            raise
        raise SinMemoria("el Drive tardó más de lo normal") from None


def _marcar_escritura() -> None:
    with _candado:
        _estado["gen"] += 1


def escribir_en(drive, cambio: Callable[[list[dict]], tuple[Any, bool]], ahora: datetime | None = None) -> Any:
    """Lee la memoria recién del Drive, le aplica `cambio` (que recibe las notas, las puede cambiar y devuelve
    (lo que vuelve, si cambió algo)) y, si cambió algo, la reescribe. Una escritura por vez. Si el archivo está roto
    no escribe nada (SinMemoria): nunca se pisa la memoria con una vacía. Lo usan el servidor y memoria_al_drive.py."""
    de = _de()
    with _escribiendo:
        _marcar_escritura()
        try:
            raiz, archivo, datos = _bajar(drive, crear=True)
            try:
                doc = leer_archivo(datos)
            except ValueError:
                logger.error("memoria de los agentes: memoria.json está roto; no se escribe encima")
                raise SinMemoria(ROTA) from None
            notas = [dict(n) for n in doc["notas"]]
            resultado, cambio_algo = cambio(notas)
            if cambio_algo:
                doc = {"version": VERSION, "actualizado": iso(ahora or datetime.now(timezone.utc)),
                       "notas": sorted(notas, key=lambda n: n["id"])}
                if archivo:
                    drive.reescribir(archivo, en_bytes(doc), JSON)
                else:
                    _estado["archivo"] = drive.crear_archivo(ARCHIVO, raiz, en_bytes(doc), JSON)
            with _candado:
                _estado.update(doc=doc, leido=time.monotonic(), gen=_estado["gen"] + 1, fallo=-math.inf)
        except de.ErrorDeDrive as e:
            if e.estado == 404:   # la carpeta o el archivo anotados ya no están: la próxima vez se buscan
                _olvidar_ids()
            raise
        finally:
            _marcar_escritura()
    return resultado


async def _en_el_drive(trabajo: Callable[[], Any], plazo: float) -> Any:
    """Corre `trabajo` (con el Drive) en un hilo, con tope de tiempo. Lo que salga mal es SinMemoria, sin secretos."""
    try:
        return await asyncio.wait_for(asyncio.to_thread(trabajo), timeout=plazo)
    except (SinMemoria, ValueError):
        raise
    except asyncio.TimeoutError:
        raise SinMemoria("el Drive tardó más de lo normal") from None
    except Exception as exc:  # noqa: BLE001
        motivo = _motivo(exc)
        logger.warning("memoria de los agentes: el Drive no contestó al escribir (%s)", motivo)
        raise SinMemoria(motivo) from None


# ---------------------------------------------------------------------------
# Lo que usan las rutas, la biblioteca y las tareas con la API
# ---------------------------------------------------------------------------

async def anotar(agente: str, ambito: str, tema: str, texto: str, fuente: str = "",
                 ahora: datetime | None = None) -> dict:
    """Anota una nota (o devuelve la misma, si ya estaba activa). ValueError si no va (Clientes VIP) antes de ir al
    Drive; SinMemoria si el Drive no contesta."""
    nota_nueva([], agente, ambito, tema, texto, fuente, ahora)   # lo que no sirve, antes de ir al Drive

    def cambio(notas: list[dict]) -> tuple[dict, bool]:
        nota, nueva = nota_nueva(notas, agente, ambito, tema, texto, fuente, ahora)
        if nueva:
            notas.append(nota)
        return dict(nota), nueva

    t0 = time.monotonic()
    nota = await _en_el_drive(lambda: escribir_en(_conexion(), cambio, ahora), PLAZO_ESCRITURA_S)
    logger.info("memoria de los agentes: nota %s de %s en el Drive en %d ms", nota["id"], agente,
                (time.monotonic() - t0) * 1000)
    return nota


async def retirar(agente: str, nota_id: int, ahora: datetime | None = None) -> dict | None:
    """La retira (activo=False): deja de leerse pero queda. None si no es de ese agente o no existe. Retirar una ya
    retirada la devuelve igual (se puede reintentar)."""
    ahora = ahora or datetime.now(timezone.utc)

    def cambio(notas: list[dict]) -> tuple[dict | None, bool]:
        n = next((n for n in notas if n["id"] == nota_id and n["agente"] == agente), None)
        if n is None or not n["activo"]:
            return (dict(n) if n else None), False
        n.update(activo=False, actualizada=iso(ahora))
        return dict(n), True

    return await _en_el_drive(lambda: escribir_en(_conexion(), cambio, ahora), PLAZO_ESCRITURA_S)


def copiar_en(drive, notas_de_la_base: list[dict], ahora: datetime | None = None) -> dict:
    """Suma las notas que vinieron de la base y todavía no están (por número: lo que ya está en el Drive manda, así
    una nota retirada después no vuelve). Lo usa scripts/memoria_al_drive.py."""
    def cambio(notas: list[dict]) -> tuple[dict, bool]:
        hay = {n["id"] for n in notas}
        nuevas = [dict(n) for n in notas_de_la_base if n["id"] not in hay]
        notas.extend(nuevas)
        return {"copiadas": len(nuevas), "ya_estaban": len(notas_de_la_base) - len(nuevas), "total": len(notas)}, \
            bool(nuevas)

    return escribir_en(drive, cambio, ahora)
