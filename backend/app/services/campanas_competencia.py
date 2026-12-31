"""Las campañas de la competencia: el scrapeo de cada día corre en el servidor.

Hasta el 07/12/2026 lo corría la rutina de Valentina desde la nube de Claude, y FarmaShop, Botiga y
BBVA bloquean las IP de la nube. Ahora:

- De lunes a viernes a las 7:30 (hora de Montevideo), o cuando un admin la pide, corre
  backend/scripts/campanas/corrida_en_la_plataforma.py en un **proceso aparte**: en Render (2 GB
  desde el 14/12/2026; antes, 512 MB) si algo se pasa de memoria o de los 30 minutos de tope, se
  corta ese proceso y no la API. Una corrida por vez. Sin OCR (no entraba en los 512 MB de antes):
  los banners los lee Valentina.
- Lo que deja (el día, su Excel, el resumen, el estado, los banners nuevos) va al Drive del
  Escuadrón desde el 31/12/2026 («Core Tienda/Campañas de la competencia/»,
  scripts/campanas/almacen_campanas.py; antes, al Storage con la clave PRECIOS_S3_*); sin ninguno, a
  una carpeta temporal, «sin historial». La base no se toca: está casi llena.
- Valentina lo baja con su cuenta (permiso `campanas_competencia.leer`, rutas en
  app/api/routes/campanas.py), lee los banners y sube el día enriquecido.

Nunca junto con la de los precios de los lunes (app/services/precios_semana.py): las dos son
pesadas y juntas no entraban en la memoria del servidor (512 MB hasta el 14/12/2026). Si a las
7:30 está corriendo esa, espera a que termine.

En la oficina del Escuadrón se ve (14/12/2026): mientras corre, Valentina está trabajando; al
terminar, deja en su escritorio lo que bajó y, si alguna cadena no se pudo leer, un cartel
(oficina_al_terminar). Contarlo nunca frena ni rompe la corrida.

Si a las 7:30 el servidor no estaba, corre apenas vuelve. Si se reinició en medio de la corrida (un
deploy), vuelve a correr una vez; si se corta de nuevo, no insiste (no sea que la corrida sea la que
lo tira). Si la corrida falla, no se repite sola: la rutina completa desde la nube y un admin puede
pedirla.
"""
from __future__ import annotations

import asyncio
import logging
import sys
import tempfile
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

logger = logging.getLogger(__name__)

PERMISO = "campanas_competencia.leer"
CAMPANAS = Path(__file__).resolve().parents[2] / "scripts" / "campanas"
SCRIPT = CAMPANAS / "corrida_en_la_plataforma.py"
TOPE_S = 30 * 60
HORA, MINUTO = 7, 30
# Si a las 7:30 el servidor no estaba (o se reinició en el medio), corre apenas puede, pero solo hasta
# el mediodía: nunca a la tarde ni a la noche (Ivan, 15/12/2026: «no puede arrancar a las 10:30 de la
# noche a hacer un trámite de estos»). Lo que falte lo completa Valentina desde la nube a las 8.
HASTA = 12
_UY = ZoneInfo("America/Montevideo")
FINALES = ("terminada", "fallo")
MAX_INTENTOS = 2  # una cortada por un reinicio vuelve a correr una vez
CORTADA = "se cortó: el servidor se reinició durante la corrida"

# La corrida en curso en este proceso (Render corre un solo proceso de la API): {"fecha", "inicio", "por"}.
_en_curso: dict = {}
_tareas: set[asyncio.Task] = set()
_automatica = {"activa": False}  # si corre el loop de las 7:30 en este proceso


class YaHayUnaCorrida(Exception):
    pass


def modulos():
    """Los módulos de backend/scripts/campanas (van en la imagen del servidor: el Dockerfile copia
    todo backend/ y .dockerignore no los saca)."""
    if str(CAMPANAS) not in sys.path:
        sys.path.append(str(CAMPANAS))
    import almacen_campanas  # noqa: PLC0415
    import campanas_del_dia  # noqa: PLC0415
    import lecturas_valentina  # noqa: PLC0415
    return almacen_campanas, campanas_del_dia, lecturas_valentina


def almacen():
    alm, _, _ = modulos()
    return alm.abrir()


def hoy_uy(ahora: datetime | None = None) -> str:
    return (ahora or datetime.now(timezone.utc)).astimezone(_UY).date().isoformat()


# --------------------------------------------------------------------------- cuándo

def es_habil(d: date) -> bool:
    return d.weekday() < 5


def turno_de(ahora: datetime) -> datetime:
    return ahora.astimezone(_UY).replace(hour=HORA, minute=MINUTO, second=0, microsecond=0)


def que_toca(ahora: datetime, guardado: dict, en_curso: bool) -> tuple[datetime, int]:
    """Cuándo corre la de hoy y con qué intento. Una que quedó «corriendo» sin proceso (el servidor
    se reinició en el medio) vuelve a correr con el intento siguiente; pasado MAX_INTENTOS, hoy ya
    no corre. Pura."""
    cortada = guardado.get("estado") == "corriendo" and not en_curso
    intento = int(guardado.get("intento") or 1) + 1 if cortada else 1
    hecho = guardado.get("estado") in FINALES or (cortada and intento > MAX_INTENTOS)
    return cuando_correr(ahora, hecho), intento


def en_su_turno(ahora: datetime) -> bool:
    """Si es un día hábil y todavía no pasó su turno (de las 7:30 a las 12, o antes). Pura."""
    turno = turno_de(ahora)
    return es_habil(turno.date()) and ahora < turno.replace(hour=HASTA, minute=0)


def cuando_correr(ahora: datetime, hecho_hoy: bool) -> datetime:
    """La próxima corrida: un día hábil a las 7:30 de Uruguay. Si la de hoy no corrió (el servidor
    estaba caído o se reinició), ya, pero solo dentro de su turno (hasta las 12): pasado, el día
    hábil siguiente. Pura."""
    turno = turno_de(ahora)
    if es_habil(turno.date()):
        if ahora < turno:
            return turno
        if not hecho_hoy and en_su_turno(ahora):
            return ahora
    siguiente = turno + timedelta(days=1)
    while not es_habil(siguiente.date()):
        siguiente += timedelta(days=1)
    return siguiente


# --------------------------------------------------------------------------- estado

def estado_guardado(fecha: str) -> dict | None:
    alm, _, _ = modulos()
    return almacen().leer_json(alm.clave_dia(fecha, "estado"))


def guardar_estado(fecha: str, estado: dict) -> None:
    alm, _, _ = modulos()
    almacen().guardar_json(alm.clave_dia(fecha, "estado"), estado)


def estado(fecha: str, ahora: datetime | None = None) -> dict:
    """Cómo está la corrida de ese día: «corriendo», «terminada», «fallo», «esperando» (todavía no
    es la hora) o «sin corrida». Lo que dice el Storage, corregido con lo que pasa en este proceso."""
    ahora = ahora or datetime.now(timezone.utc)
    guardado = estado_guardado(fecha) or {}
    hay_historial = almacen().hay_historial
    if _en_curso.get("fecha") == fecha:
        return {**guardado, "fecha": fecha, "estado": "corriendo", "inicio": _en_curso.get("inicio"),
                "historial": "ok" if hay_historial else "sin historial"}
    historial = "ok" if hay_historial else "sin historial"
    hoy_toca = (_automatica["activa"] and hoy_uy(ahora) == fecha and es_habil(date.fromisoformat(fecha))
                and en_su_turno(ahora))
    if guardado.get("estado") == "corriendo":
        # Quedó «corriendo» de un proceso que ya no está (el servidor se reinició en el medio).
        if hoy_toca and int(guardado.get("intento") or 1) < MAX_INTENTOS:
            return {"fecha": fecha, "estado": "esperando", "historial": historial,
                    "aviso": f"{CORTADA}: vuelve a correr sola",
                    "proxima": ahora.astimezone(_UY).isoformat(timespec="minutes")}
        guardado = {**guardado, "estado": "fallo", "error": CORTADA}
    if guardado.get("estado") in FINALES:
        return {"historial": historial, **guardado}
    if hoy_toca:
        # Hoy toca: a las 7:30 o, si ya pasó la hora, apenas se pueda.
        proxima = cuando_correr(ahora, False)
        return {"fecha": fecha, "estado": "esperando", "historial": historial,
                "proxima": proxima.astimezone(_UY).isoformat(timespec="minutes")}
    return {"fecha": fecha, "estado": "sin corrida", "historial": historial}


def corriendo() -> dict | None:
    return dict(_en_curso) if _en_curso else None


# --------------------------------------------------------------------------- correr

async def _proceso(fecha: str, intento: int = 1):
    """El proceso de la corrida (aparte en las pruebas)."""
    log = Path(tempfile.gettempdir()) / f"campanas-{fecha}.log"
    salida = open(log, "wb")  # noqa: SIM115  (lo cierra correr_proceso)
    proc = await asyncio.create_subprocess_exec(
        sys.executable, str(SCRIPT), "--fecha", fecha, "--intento", str(intento), cwd=str(CAMPANAS),
        stdout=salida, stderr=asyncio.subprocess.STDOUT)
    return proc, salida


async def correr_proceso(fecha: str, tope_s: float = TOPE_S, intento: int = 1) -> dict:
    """Corre la del día y devuelve cómo terminó. Si se pasa del tope, se corta."""
    proc, salida = await _proceso(fecha, intento)
    try:
        try:
            codigo = await asyncio.wait_for(proc.wait(), timeout=tope_s)
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            codigo = None
    finally:
        salida.close()
    final = await asyncio.to_thread(estado_guardado, fecha) or {}
    if codigo is None:
        final = {"fecha": fecha, "estado": "fallo",
                 "error": f"se pasó del tope de {int(tope_s // 60)} minutos y se cortó"}
    elif codigo != 0 or final.get("estado") != "terminada":
        if final.get("estado") != "fallo":
            final = {"fecha": fecha, "estado": "fallo", "error": f"el proceso terminó con código {codigo}"}
    else:
        return final
    final["fin"] = datetime.now(_UY).isoformat(timespec="seconds")
    await asyncio.to_thread(guardar_estado, fecha, final)
    return final


# --------------------------------------------------------------------------- en la oficina

AL_EMPEZAR = {"estado": "trabajando", "que_hace": "Bajando las campañas de la competencia de hoy",
              "minutos": TOPE_S // 60}


def oficina_al_terminar(final: dict) -> dict:
    """Lo que Valentina deja en su escritorio cuando termina la corrida: lo que bajó (no hay una
    pantalla de las campañas: el enlace va vacío) y, si alguna cadena no se pudo leer, el cartel
    con cuáles (sin el detalle técnico). Si falló, solo el cartel. Pura.

    Las que no dejan entrar al servidor (Electrohogar, Ivan 29/12/2026) no prenden el cartel:
    se dicen en la entrega, «se baja desde la oficina» (la corrida no las intenta)."""
    if final.get("estado") != "terminada":
        error = str(final.get("error") or "no terminó")
        return {"estado": "descansando", "que_hace": "", "minutos": 1,
                "alerta": f"Las campañas de hoy no se pudieron bajar: {error}"}
    filas, nuevas = final.get("filas"), final.get("nuevas")
    cuanto = f": {filas} promos, {nuevas} nuevas" if isinstance(filas, int) and isinstance(nuevas, int) else ""
    de_la_oficina = [str(c) for c in final.get("desde_la_oficina") or []]
    faltan = [c for c in (str(x).split(" (")[0] for x in final.get("no_se_pudo_leer") or []) if c not in de_la_oficina]
    if de_la_oficina:
        cuanto += f" ({', '.join(de_la_oficina)} se baja desde la oficina)" if len(de_la_oficina) == 1 \
            else f" ({', '.join(de_la_oficina)} se bajan desde la oficina)"
    return {"estado": "descansando", "que_hace": "", "minutos": 1,
            "entrega": f"Bajé las campañas de la competencia de hoy{cuanto}", "enlace": "",
            "alerta": f"No se pudo leer: {', '.join(faltan)}" if faltan else ""}


async def _a_la_oficina(datos: dict) -> None:
    """Lo cuenta en la oficina del Escuadrón, como Valentina. Nunca frena la corrida."""
    try:
        from app.services import escuadron  # noqa: PLC0415

        await escuadron.contar_desde_el_servidor("valentina", **datos)
    except Exception as e:  # noqa: BLE001
        logger.info("campanas: no se pudo contar en la oficina (%s)", type(e).__name__)


async def correr(fecha: str, por: str, intento: int = 1) -> dict:
    """Una corrida (una por vez en este proceso)."""
    if _en_curso:
        raise YaHayUnaCorrida(_en_curso.get("fecha"))
    _en_curso.update({"fecha": fecha, "inicio": datetime.now(_UY).isoformat(timespec="seconds"), "por": por})
    try:
        logger.info("campanas: corrida del %s (%s)", fecha, por)
        await _a_la_oficina(AL_EMPEZAR)
        # De a un trabajo pesado por vez en el servidor (app/core/aparte.py): si
        # justo corre una tanda del chequeo diario, espera a que termine.
        from app.core import aparte  # noqa: PLC0415

        async with aparte.turno("las campañas de la competencia"):
            final = await correr_proceso(fecha, intento=intento)
        logger.info("campanas: corrida del %s %s %s", fecha, final.get("estado"), final.get("error") or "")
        if final.get("estado") == "terminada":
            # La sección de Tienda de cada campaña, para «Mi competencia» (nunca corta la corrida).
            from app.services import mi_competencia  # noqa: PLC0415

            await mi_competencia.clasificar_dia(fecha)
        await _a_la_oficina(oficina_al_terminar(final))
        return final
    except Exception as e:  # noqa: BLE001
        logger.error("campanas: la corrida del %s no se pudo lanzar: %s", fecha, type(e).__name__)
        final = {"fecha": fecha, "estado": "fallo", "error": f"no se pudo lanzar: {type(e).__name__}"}
        try:
            await asyncio.to_thread(guardar_estado, fecha, final)
        except Exception:  # noqa: BLE001
            pass
        await _a_la_oficina(oficina_al_terminar(final))
        return final
    finally:
        _en_curso.clear()


def precios_corriendo() -> bool:
    """Si está corriendo la de los precios de los lunes (las dos juntas no entran en la memoria)."""
    from app.services import precios_semana  # noqa: PLC0415

    return bool(precios_semana.corriendo())


def iniciar(fecha: str, por: str) -> None:
    """La corrida en segundo plano (para «correr ahora»). YaHayUnaCorrida si hay una en curso (de las
    campañas o de los precios)."""
    if _en_curso:
        raise YaHayUnaCorrida(_en_curso.get("fecha"))
    if precios_corriendo():
        raise YaHayUnaCorrida("los precios de la semana")
    tarea = asyncio.create_task(correr(fecha, por))
    _tareas.add(tarea)
    tarea.add_done_callback(_tareas.discard)


async def run_campanas_loop() -> None:
    """Loop perpetuo: arranca con la API (si corre el mantenimiento) y corre la de cada día hábil."""
    _automatica["activa"] = True
    try:
        await asyncio.sleep(120)  # que el servidor termine de arrancar
        while True:
            try:
                await _una_vuelta()
            except YaHayUnaCorrida:
                await asyncio.sleep(300)
            except Exception as exc:  # noqa: BLE001
                logger.error("campanas: error en el loop: %s", type(exc).__name__)
                await asyncio.sleep(300)
    finally:
        _automatica["activa"] = False


async def _una_vuelta(ahora: datetime | None = None, dormir=asyncio.sleep) -> None:
    """Mira el estado de hoy y espera (una hora como mucho), corre, o deja como fallo la que se
    cortó dos veces."""
    ahora = ahora or datetime.now(timezone.utc)
    hoy = hoy_uy(ahora)
    guardado = await asyncio.to_thread(estado_guardado, hoy) or {}
    cuando, intento = que_toca(ahora, guardado, bool(_en_curso))
    if intento > MAX_INTENTOS:
        await asyncio.to_thread(guardar_estado, hoy, {
            **guardado, "estado": "fallo", "error": f"{CORTADA}, dos veces: hoy no vuelve a correr",
            "fin": datetime.now(_UY).isoformat(timespec="seconds")})
        return
    espera = (cuando - ahora).total_seconds()
    if espera > 0:
        logger.info("campanas: próxima corrida el %s (en %.1f h)",
                    cuando.astimezone(_UY).strftime("%d/%m %H:%M"), espera / 3600)
        await dormir(min(espera, 3600))  # se vuelve a mirar cada hora como mucho
        return
    if precios_corriendo():
        logger.info("campanas: espera a que termine la de los precios de la semana")
        await dormir(300)
        return
    await correr(hoy, "la corrida de las 7:30" if intento == 1 else "otra vez: la anterior se cortó", intento)
