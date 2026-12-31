"""La historia de Core Tienda en el Drive del Escuadrón (etapa 2a de «los archivos al Drive», 31/12/2026).

Ivan (31/12/2026): «Supabase va a desaparecer. Todo lo que no sea Clientes VIP puede pasar al Drive». Las tablas que
solo crecen (los avisos de precio de la campanita, el historial de precios de las listas, el uso de IA, la auditoría y
las corridas de la salud) se quedan en Postgres solo con lo que las pantallas y las rutinas leen de verdad (su
VENTANA, HISTORIAS); lo más viejo va a un archivo por tabla y por mes en el Drive, JSON Lines comprimido:

    Core Tienda/Historia/Notificaciones/2026-12/v3-notificaciones-2026-12.jsonl.gz

Cada línea es una fila entera (row_to_json de Postgres: las mismas columnas, con sus nombres), así se puede volver a
cargar en Azure tal cual. **El índice son las propiedades de cada archivo** (appProperties: tabla, mes, cuántas
filas, la primera y la última fecha, el primer y el último número, la versión y la huella): un solo pedido al Drive
dice qué meses hay y cuál archivo leer, sin tabla nueva en la base (sin migración). Queda en memoria 10 minutos. Son
archivos fijos del almacén (ORIGEN_FIJO, como la historia de los precios de cada cadena): el barrido de huérfanos de
scripts/archivos_al_drive.py no los ve.

**Mover** (cada noche, `run_historia_loop`, y la primera vez con scripts/historia_al_drive.py), por tabla y por mes:

1. las filas de ese mes que ya pasaron la ventana se escriben, de a LOTE, en un archivo nuevo; si el mes ya tenía
   archivo, se le suman sus filas (sin repetir: si una corrida se cortó después de subir y antes de borrar, la fila
   está en los dos lados y vale la de la base);
2. se sube como una VERSIÓN nueva (v1, v2…), se baja de nuevo y se comprueba (tamaño, huella y que estén todas las
   filas); recién ahí se marca `ok` (los lectores solo miran archivos ok: uno a medio subir no existe);
3. se borran de la base solo las filas escritas, de a LOTE, y después las versiones viejas de ese mes.

Se puede cortar en cualquier paso y volver a correr: lo ya subido y no borrado se vuelve a juntar; una versión sin
`ok` se ignora y se borra en la pasada siguiente. Nunca se borra una fila que no esté en un archivo comprobado.

**Leer** (`leer`): las pantallas que necesitan lo viejo (la lista de un aviso de precios viejo, el uso de IA de un
período largo, la auditoría más allá de lo de la base, el mes de «El mes» de hace un año, el Excel de una lista
finalizada) piden los meses que les tocan; los archivos se bajan una vez y lo que se sacó de cada uno queda en memoria
(CACHE_FILAS). Si el Drive no contesta, la lectura devuelve lo que pudo y el AVISO («lo anterior no está disponible
ahora»): la pantalla muestra lo de la base y lo dice, nunca falla por el Drive.

Nunca nada de Clientes VIP: lo que suena a clientes se queda en la base (PROHIBIDA, la misma regla del almacén).
`HISTORIA_EN_DRIVE=0` en Render apaga las mudanzas (lo que ya está en el Drive se sigue leyendo); la ventana de cada
tabla se puede cambiar con HISTORIA_DIAS_<TABLA> (por ejemplo HISTORIA_DIAS_NOTIFICACIONES=21). Plan y números:
docs/ARCHIVOS_AL_DRIVE.md.
"""
from __future__ import annotations

import asyncio
import gzip
import io
import json
import logging
import os
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime, time as hora, timedelta, timezone
from typing import Callable, Iterable, NamedTuple
from zoneinfo import ZoneInfo

from app.services import almacen

logger = logging.getLogger(__name__)

ZONA = "America/Montevideo"
URUGUAY = ZoneInfo(ZONA)
TIPO = "application/gzip"
LOTE = 5_000                      # filas por pedido a la base (al leer y al borrar)
INDICE_S = 600.0                  # el índice de cada tabla, en memoria
PLAZO_S = 20.0                    # lo que espera una pantalla al Drive antes de mostrar solo lo de la base
CACHE_FILAS = 400_000             # filas sacadas de los archivos que quedan en memoria, en total
HORA_DE_MOVER = (3, 30)           # cada noche, a esta hora de Montevideo (después de las rutinas de la noche no:
                                  # antes del chequeo de precios de la mañana, que suma filas)
CANDADO = "historia:mover"
CANDADO_S = 3 * 3600

# Lo de Clientes VIP nunca va al Drive (Ivan: «Clientes VIP será de Salesforce»): la misma regla del almacén, en SQL.
PROHIBIDA = "vip|client|ticket|c[eé]dula|fidelidad"
assert almacen.AREA_PROHIBIDA.pattern == PROHIBIDA, "la regla de Clientes VIP es una sola"


def aviso(desde: datetime | date | None = None) -> str:
    """Lo que dice la pantalla cuando lo viejo está en el Drive y el Drive no contestó. Pura."""
    if desde is None:
        return "Lo anterior no está disponible ahora (está en el Drive y no contestó): se muestra lo que hay en la base."
    d = desde.astimezone(URUGUAY).date() if isinstance(desde, datetime) else desde
    return (f"Lo anterior al {d:%d/%m/%Y} no está disponible ahora (está en el Drive y no contestó): se muestra lo "
            f"que hay en la base.")


# --------------------------------------------------------------------------- las tablas

@dataclass(frozen=True)
class Historia:
    corto: str           # el nombre en el Drive, en el script y en HISTORIA_DIAS_<CORTO>
    tabla: str
    pk: str
    fecha: str           # la columna que decide el mes y la ventana
    area: str            # la carpeta en el Drive (almacen.HISTORIA_*)
    dias: int            # la ventana: lo que se queda en la base
    se_mueve: str        # SQL (la tabla es «t»): qué más tiene que cumplir una fila vieja para irse
    pk_numero: bool = True
    quien_lee: str = ""  # por qué esa ventana (lo muestra el script)

    @property
    def variable(self) -> str:
        return f"HISTORIA_DIAS_{self.corto.upper()}"


# Por nombre fijo, nunca algo que venga de afuera (van tal cual en el SQL).
HISTORIAS: tuple[Historia, ...] = (
    Historia(
        "notificaciones", "notificaciones", "id", "created_at", almacen.HISTORIA_NOTIFICACIONES, 14,
        # Solo los avisos de precio (el 99,9 %: uno por producto y por persona en cada cambio). Los demás (tareas,
        # entregas, pedidos, sugerencias: unos cientos) se quedan: se buscan sin fecha para no avisar dos veces
        # (entregas.avisar, calendario_avisos) y algunos son trabajo pendiente. Lo que todavía tiene que salir por
        # mail, tampoco.
        "t.tipo IN ('precio_sube', 'precio_baja', 'precio_cambio') AND t.mail_pendiente IS FALSE",
        quien_lee="la campanita: lo sin leer en un aviso y lo leído, uno por día; la lista de cada aviso; el mail "
                  "sale al minuto",
    ),
    Historia(
        "precios", "watchlist_precio_historial", "id", "checked_at", almacen.HISTORIA_PRECIOS, 84,
        # Siempre quedan los dos últimos precios de cada producto y sucursal anteriores a la ventana: son «el precio
        # de antes» del último cambio (relacionados.ultimos_dos_precios, el aviso de precios, «cambió desde»).
        "t.id NOT IN (SELECT x.id FROM (SELECT h.id, row_number() OVER (PARTITION BY h.watchlist_item_id, "
        "h.sucursal_id ORDER BY h.checked_at DESC, h.id DESC) AS n FROM watchlist_precio_historial h "
        "WHERE h.checked_at < :corte) x WHERE x.n <= 2)",
        quien_lee="«cambió desde» del mail y las listas, el precio de antes, «El mes»; lo más viejo, «El mes» de "
                  "meses viejos y el Excel de una lista finalizada (los dos leen el Drive)",
    ),
    Historia(
        "uso_de_ia", "ai_usage_logs", "id", "created_at", almacen.HISTORIA_USO_DE_IA, 100,
        f"t.feature !~* '{PROHIBIDA}'",
        quien_lee="los topes por día, el gasto de 30 días de cada persona, el resumen del Escuadrón (hasta 90 días); "
                  "Administración → Uso de IA de un período largo lee el Drive",
    ),
    Historia(
        "auditoria", "audit_logs", "id", "created_at", almacen.HISTORIA_AUDITORIA, 180,
        # Se quedan las que se buscan sin fecha: los ingresos (cuántas veces entró y desde dónde, en Usuarios), los
        # mails del Escuadrón y sus decisiones (para no procesar dos veces el mismo) y los PR reemplazados de la
        # pizarra. Y lo de Clientes VIP.
        f"t.action !~* '{PROHIBIDA}' AND t.action NOT IN ('user.login', 'escuadron.correo.enviado', "
        "'escuadron.decision.por_correo', 'escuadron.pizarra.pr_reemplazado')",
        quien_lee="el uso de la gente para el Escuadrón (hasta 90 días); Administración → Auditoría sigue con el "
                  "Drive al pasar de página",
    ),
    Historia(
        "salud", "salud_corridas", "id", "created_at", almacen.HISTORIA_SALUD, 120,
        # El panel de la salud lee solo la última corrida de cada origen y entorno: esa se queda siempre.
        "t.id NOT IN (SELECT DISTINCT ON (c.origen, c.entorno) c.id FROM salud_corridas c "
        "ORDER BY c.origen, c.entorno, c.empezo_at DESC)",
        pk_numero=False,
        quien_lee="el panel «Salud de la plataforma» (la última corrida de cada origen y entorno, que no se va); "
                  "salud_plataforma es el estado de cada función, no historia: se queda",
    ),
)
POR_NOMBRE = {h.corto: h for h in HISTORIAS}
assert not any(almacen.AREA_PROHIBIDA.search(h.area) for h in HISTORIAS)


def encendida(env=None) -> bool:
    """HISTORIA_EN_DRIVE: «0» apaga las mudanzas (lo que ya está se sigue leyendo)."""
    env = os.environ if env is None else env
    return (env.get("HISTORIA_EN_DRIVE") or "1").strip().lower() not in ("0", "false", "no", "off")


def dias(h: Historia, env=None) -> int:
    """La ventana de la tabla: HISTORIA_DIAS_<CORTO> o la de siempre. 0 apaga esa tabla; nunca menos de 1 día de
    ventana si está prendida."""
    env = os.environ if env is None else env
    try:
        n = int((env.get(h.variable) or "").strip() or h.dias)
    except ValueError:
        n = h.dias
    return max(0, n)


def hoy_uy(ahora: datetime | None = None) -> date:
    return (ahora or datetime.now(timezone.utc)).astimezone(URUGUAY).date()


def inicio_del_dia(d: date) -> datetime:
    """La medianoche de Montevideo de ese día, en UTC. Pura."""
    return datetime.combine(d, hora(), tzinfo=URUGUAY).astimezone(timezone.utc)


def corte(h: Historia, ahora: datetime | None = None, env=None) -> datetime | None:
    """Desde cuándo se queda en la base: la medianoche de Montevideo de hace `dias` días (así un día queda entero de un
    lado). None si la tabla está apagada. Pura."""
    n = dias(h, env)
    if n <= 0:
        return None
    return inicio_del_dia(hoy_uy(ahora) - timedelta(days=n))


def mes_de(momento: datetime) -> str:
    """«2026-12», en hora de Montevideo (como lo agrupa el SQL). Pura."""
    return momento.astimezone(URUGUAY).strftime("%Y-%m")


def limites_del_mes(mes: str) -> tuple[datetime, datetime]:
    """[inicio, fin) del mes en Montevideo, en UTC. Pura."""
    a, m = int(mes[:4]), int(mes[5:7])
    sig = date(a + (m == 12), m % 12 + 1, 1)
    return inicio_del_dia(date(a, m, 1)), inicio_del_dia(sig)


def meses_entre(desde: datetime, hasta: datetime) -> list[str]:
    """Los meses (de Montevideo) que toca [desde, hasta). Pura."""
    if hasta <= desde:
        return []
    out, mes = [], mes_de(desde)
    while True:
        out.append(mes)
        inicio_sig = limites_del_mes(mes)[1]
        if inicio_sig >= hasta:
            return out
        mes = mes_de(inicio_sig)


# --------------------------------------------------------------------------- el índice (las propiedades del Drive)

class Archivo(NamedTuple):
    id: str
    clave: str
    mes: str
    version: int
    filas: int
    n: int
    sha256: str
    desde: datetime | None
    hasta: datetime | None
    id_min: int | None
    id_max: int | None
    ok: bool
    creado: str

    def referencia(self) -> almacen.Referencia:
        return almacen.Referencia(self.id, self.clave, self.n, self.sha256)


def _fecha(texto) -> datetime | None:
    try:
        return datetime.fromisoformat(str(texto).replace("Z", "+00:00")) if texto else None
    except ValueError:
        return None


def _entero(texto) -> int | None:
    try:
        return int(texto)
    except (TypeError, ValueError):
        return None


def archivo_de(f: dict) -> Archivo | None:
    """Lo que dice el Drive de un archivo de la historia, o None si no es uno. Pura."""
    p = f.get("props") or {}
    if not p.get("mes") or not p.get("sha256"):
        return None
    return Archivo(id=f["id"], clave=p.get("clave") or "", mes=p["mes"], version=_entero(p.get("version")) or 0,
                   filas=_entero(p.get("filas")) or 0, n=int(f.get("n") or 0), sha256=p["sha256"],
                   desde=_fecha(p.get("desde")), hasta=_fecha(p.get("hasta")), id_min=_entero(p.get("id_min")),
                   id_max=_entero(p.get("id_max")), ok=p.get("ok") == "1", creado=str(f.get("creado") or ""))


def _vigentes(archivos: Iterable[Archivo]) -> dict[str, Archivo]:
    out: dict[str, Archivo] = {}
    for a in archivos:
        if a.ok and (a.mes not in out or (a.version, a.creado) > (out[a.mes].version, out[a.mes].creado)):
            out[a.mes] = a
    return out


def indice_de(archivos: Iterable[dict]) -> dict[str, Archivo]:
    """Por mes, la última versión comprobada (ok). Pura."""
    return _vigentes(filter(None, map(archivo_de, archivos)))


def sobrantes(archivos: Iterable[dict], ahora: datetime, margen: timedelta = timedelta(hours=1)) -> list[Archivo]:
    """Lo que se puede borrar del Drive: las versiones viejas de cada mes y las que nunca se comprobaron (de más de
    `margen`: una de recién puede estar comprobándose). Pura."""
    todos = [a for a in map(archivo_de, archivos) if a]
    vigentes = {a.id for a in _vigentes(todos).values()}
    out = []
    for a in todos:
        if a.id in vigentes:
            continue
        if not a.ok:
            creado = _fecha(a.creado)
            if creado is not None and ahora - creado < margen:
                continue
        out.append(a)
    return out


_indices: dict[str, tuple[float, dict[str, Archivo]]] = {}
_lock = threading.Lock()


def olvidar(corto: str | None = None) -> None:
    """Se olvida el índice (y, sin corto, también lo leído): las pruebas y quien acaba de mover."""
    with _lock:
        if corto is None:
            _indices.clear()
            _leido.clear()
            _leido_cuenta[0] = 0
        else:
            _indices.pop(corto, None)


def _listar(alm: almacen.Almacen, corto: str) -> list[dict]:
    return alm.listar_por("historia", corto)


def indice_sincronico(alm: almacen.Almacen, corto: str, fresco: bool = False) -> dict[str, Archivo]:
    with _lock:
        x = _indices.get(corto)
    if x and not fresco and time.monotonic() - x[0] < INDICE_S:
        return x[1]
    ind = indice_de(_listar(alm, corto))
    with _lock:
        _indices[corto] = (time.monotonic(), ind)
    return ind


# --------------------------------------------------------------------------- leer

class Lectura(NamedTuple):
    filas: list
    aviso: str | None      # None: está todo lo que se pidió

    @property
    def completa(self) -> bool:
        return self.aviso is None


_leido: OrderedDict[tuple, list] = OrderedDict()
_leido_cuenta = [0]


def _de_lo_leido(clave: tuple) -> list | None:
    with _lock:
        filas = _leido.get(clave)
        if filas is not None:
            _leido.move_to_end(clave)
        return filas


def _a_lo_leido(clave: tuple, filas: list) -> None:
    if len(filas) > CACHE_FILAS:
        return
    with _lock:
        viejo = _leido.pop(clave, None)
        if viejo is not None:
            _leido_cuenta[0] -= len(viejo)
        _leido[clave] = filas
        _leido_cuenta[0] += len(filas)
        while _leido_cuenta[0] > CACHE_FILAS and _leido:
            _, sale = _leido.popitem(last=False)
            _leido_cuenta[0] -= len(sale)


def lineas(datos: bytes) -> Iterable[bytes]:
    """Las líneas de un archivo de la historia (gzip), de a una, sin descomprimirlo entero en memoria. Pura."""
    with gzip.GzipFile(fileobj=io.BytesIO(datos)) as gz:
        for linea in gz:
            linea = linea.rstrip(b"\n")
            if linea:
                yield linea


def sacar(datos: bytes, filtro: bytes | None = None, elegir: Callable[[dict], bool] | None = None,
          convertir: Callable[[dict], object] | None = None) -> list:
    """Las filas de un archivo: `filtro` (unos bytes que la línea tiene que tener, antes de leerla: rápido),
    `elegir` (sobre la fila leída) y `convertir` (lo que se guarda de cada una). Pura."""
    out = []
    for linea in lineas(datos):
        if filtro is not None and filtro not in linea:
            continue
        fila = json.loads(linea)
        if elegir is not None and not elegir(fila):
            continue
        out.append(convertir(fila) if convertir else fila)
    return out


def _bajar_y_sacar(alm: almacen.Almacen, h: Historia, a: Archivo, clave: str, filtro, elegir, convertir) -> list:
    llave = (a.id, clave)
    hay = _de_lo_leido(llave)
    if hay is not None:
        return hay
    try:
        datos = alm.leer(a.referencia())
    except almacen.ArchivoNoDisponible as exc:
        if str(exc) != almacen.YA_NO_ESTA:
            raise
        # Otro proceso escribió una versión nueva y borró esta: el índice estaba viejo.
        nuevo = indice_sincronico(alm, h.corto, fresco=True).get(a.mes)
        if nuevo is None or nuevo.id == a.id:
            raise
        a, llave = nuevo, (nuevo.id, clave)
        datos = alm.leer(a.referencia())
    filas = sacar(datos, filtro, elegir, convertir)
    _a_lo_leido(llave, filas)
    return filas


def elegir_archivos(indice: dict[str, Archivo], meses: Iterable[str] | None = None,
                    desde: datetime | None = None, hasta: datetime | None = None,
                    ids: tuple[int, int] | None = None) -> list[Archivo]:
    """Los archivos que pueden tener lo pedido: de esos meses, o que se tocan con [desde, hasta), o con los números
    [ids]. Del más viejo al más nuevo. Pura."""
    out = []
    quiero = set(meses) if meses is not None else None
    for mes in sorted(indice):
        a = indice[mes]
        if quiero is not None and mes not in quiero:
            continue
        if desde is not None or hasta is not None:
            ini, fin = limites_del_mes(mes)
            if (hasta is not None and ini >= hasta) or (desde is not None and fin <= desde):
                continue
        if ids is not None and a.id_min is not None and a.id_max is not None:
            if a.id_max < ids[0] or a.id_min > ids[1]:
                continue
        out.append(a)
    return out


async def leer(corto: str, *, meses: Iterable[str] | None = None, desde: datetime | None = None,
               hasta: datetime | None = None, ids: tuple[int, int] | None = None, clave: str = "todo",
               filtro: bytes | None = None, elegir: Callable[[dict], bool] | None = None,
               convertir: Callable[[dict], object] | None = None, aviso_desde: datetime | None = None) -> Lectura:
    """Las filas de la historia en el Drive de esa tabla que tocan lo pedido (ver elegir_archivos), filtradas
    (`filtro`, `elegir`) y convertidas (`convertir`). `clave` nombra el filtro para lo que queda en memoria: la misma
    clave con otro filtro devolvería otras filas. Nunca tira por el Drive: si no contesta, Lectura con lo que se pudo
    y el aviso para la pantalla."""
    h = POR_NOMBRE[corto]
    alm = almacen.almacen()
    if alm is None:
        return Lectura([], aviso(aviso_desde))

    def trabajo() -> list:
        ind = indice_sincronico(alm, corto)
        out: list = []
        for a in elegir_archivos(ind, meses, desde, hasta, ids):
            out.extend(_bajar_y_sacar(alm, h, a, clave, filtro, elegir, convertir))
        return out

    try:
        filas = await asyncio.wait_for(asyncio.to_thread(trabajo), PLAZO_S)
    except Exception as exc:  # noqa: BLE001  (la pantalla muestra lo de la base y lo dice)
        logger.warning("historia: no se pudo leer %s del Drive (%s)", corto, almacen._motivo(exc))
        return Lectura([], aviso(aviso_desde))
    return Lectura(filas, None)


async def indice(corto: str) -> dict[str, Archivo] | None:
    """El índice de la tabla (de la memoria o del Drive), o None si no hay Drive o no contestó."""
    alm = almacen.almacen()
    if alm is None:
        return None
    try:
        return await asyncio.wait_for(asyncio.to_thread(indice_sincronico, alm, corto), PLAZO_S)
    except Exception as exc:  # noqa: BLE001
        logger.warning("historia: no se pudo leer el índice de %s (%s)", corto, almacen._motivo(exc))
        return None


# --------------------------------------------------------------------------- mover

def _sql(h: Historia, que: str, extra: str = "") -> str:
    return (f"SELECT {que} FROM {h.tabla} t WHERE t.{h.fecha} < :corte AND ({h.se_mueve}){extra}")


def _expr_mes(h: Historia) -> str:
    return f"to_char(t.{h.fecha} AT TIME ZONE '{ZONA}', 'YYYY-MM')"


async def plan(db, h: Historia, c: datetime) -> list[dict]:
    """Por mes: cuántas filas se irían y cuánto ocupan (sin leerlas)."""
    from sqlalchemy import text  # noqa: PLC0415

    filas = (await db.execute(text(
        _sql(h, f"{_expr_mes(h)} AS mes, count(*), coalesce(sum(pg_column_size(t.*)), 0)")
        + " GROUP BY 1 ORDER BY 1"), {"corte": c})).all()
    return [{"mes": m, "filas": int(n), "bytes": int(b)} for m, n, b in filas]


class Escrito(NamedTuple):
    datos: bytes
    filas: int
    ids: list
    desde: datetime | None
    hasta: datetime | None
    id_min: int | None
    id_max: int | None


class Armador:
    """Arma el archivo de un mes de a pedazos: las filas nuevas (de la base) y, al final, las del archivo anterior
    que no se repiten. Lo comprimido queda en memoria (un mes de avisos de precio: unos MB)."""

    def __init__(self, h: Historia):
        self.h = h
        self._buf = io.BytesIO()
        self._gz = gzip.GzipFile(fileobj=self._buf, mode="wb", compresslevel=6, mtime=0)
        self.ids: list = []
        self._nuevos: set | None = None
        self.filas = 0
        self.desde: datetime | None = None
        self.hasta: datetime | None = None
        self.id_min = self.id_max = None

    def _anotar(self, pk, cuando) -> None:
        self.filas += 1
        if isinstance(cuando, str):
            cuando = _fecha(cuando)
        if cuando is not None:
            self.desde = cuando if self.desde is None or cuando < self.desde else self.desde
            self.hasta = cuando if self.hasta is None or cuando > self.hasta else self.hasta
        if self.h.pk_numero and pk is not None:
            pk = int(pk)
            self.id_min = pk if self.id_min is None or pk < self.id_min else self.id_min
            self.id_max = pk if self.id_max is None or pk > self.id_max else self.id_max

    def nuevas(self, filas: list[tuple]) -> None:
        """(pk, fecha, json de la fila) de la base."""
        pedazo = bytearray()
        for pk, cuando, texto in filas:
            pedazo += texto.encode("utf-8") + b"\n"
            self.ids.append(pk)
            self._anotar(pk, cuando)
        self._gz.write(bytes(pedazo))

    def anteriores(self, datos: bytes) -> int:
        """Las filas del archivo anterior del mes que no vinieron de nuevo de la base. Devuelve cuántas."""
        self._nuevos = set(self.ids)
        cuantas = 0
        pedazo = bytearray()
        for linea in lineas(datos):
            fila = json.loads(linea)
            pk = fila.get(self.h.pk)
            if pk in self._nuevos:
                continue
            pedazo += linea + b"\n"
            self._anotar(pk, fila.get(self.h.fecha))
            cuantas += 1
            if len(pedazo) > 1024 * 1024:
                self._gz.write(bytes(pedazo))
                pedazo.clear()
        self._gz.write(bytes(pedazo))
        return cuantas

    def cerrar(self) -> Escrito:
        self._gz.close()
        return Escrito(self._buf.getvalue(), self.filas, self.ids, self.desde, self.hasta, self.id_min, self.id_max)


def comprobar(datos: bytes, h: Historia, filas: int, ids: Iterable) -> None:
    """Lo que bajó del Drive tiene todas las filas: cuántas son y que estén las que se van a borrar. ValueError si
    no. Pura."""
    vistos = set()
    n = 0
    for linea in lineas(datos):
        vistos.add(json.loads(linea).get(h.pk))
        n += 1
    if n != filas:
        raise ValueError(f"el archivo tiene {n} filas y tenían que ser {filas}")
    faltan = [i for i in ids if i not in vistos]
    if faltan:
        raise ValueError(f"al archivo le faltan {len(faltan)} filas")


def propiedades(h: Historia, mes: str, version: int, e: Escrito) -> dict[str, str]:
    """Las appProperties del archivo: su índice. Pura."""
    p = {"historia": h.corto, "tabla": h.tabla, "mes": mes,
         "version": str(version), "filas": str(e.filas), "sha256": almacen.huella(e.datos)}
    if e.desde is not None:
        p["desde"] = e.desde.astimezone(timezone.utc).isoformat()
    if e.hasta is not None:
        p["hasta"] = e.hasta.astimezone(timezone.utc).isoformat()
    if e.id_min is not None:
        p["id_min"], p["id_max"] = str(e.id_min), str(e.id_max)
    return p


def clave_del_archivo(h: Historia, mes: str, version: int) -> str:
    a, m = int(mes[:4]), int(mes[5:7])
    return almacen.armar_clave(h.area, f"v{version}", f"{h.corto}-{mes}.jsonl.gz",
                               cuando=datetime(a, m, 15, tzinfo=timezone.utc))


async def _filas_del_mes(sesiones, h: Historia, c: datetime, mes: str, tope: int | None):
    """De a LOTE, las filas del mes que se van: (pk, fecha, json). En el orden del pk, siguiendo desde el último."""
    from sqlalchemy import text  # noqa: PLC0415

    ultimo = None
    dadas = 0
    while tope is None or dadas < tope:
        cuantas = LOTE if tope is None else min(LOTE, tope - dadas)
        extra = f" AND {_expr_mes(h)} = :mes" + (f" AND t.{h.pk} > :ultimo" if ultimo is not None else "")
        consulta = text(_sql(h, f"t.{h.pk}, t.{h.fecha}, row_to_json(t)::text", extra)
                        + f" ORDER BY t.{h.pk} LIMIT :lote")
        valores = {"corte": c, "mes": mes, "lote": cuantas}
        if ultimo is not None:
            valores["ultimo"] = ultimo
        async with sesiones() as db:
            filas = (await db.execute(consulta, valores)).all()
        if not filas:
            return
        yield [tuple(f) for f in filas]
        dadas += len(filas)
        ultimo = filas[-1][0]
        if len(filas) < cuantas:
            return


async def _borrar_filas(sesiones, h: Historia, ids: list) -> int:
    from sqlalchemy import text  # noqa: PLC0415

    borradas = 0
    for i in range(0, len(ids), LOTE):
        async with sesiones() as db:
            r = await db.execute(text(f"DELETE FROM {h.tabla} WHERE {h.pk} = ANY(:ids)"), {"ids": ids[i:i + LOTE]})
            await db.commit()
        borradas += r.rowcount or 0
    return borradas


async def mover_mes(alm: almacen.Almacen, h: Historia, mes: str, c: datetime, sesiones=None,
                    tope: int | None = None, avisar=logger.info) -> dict:
    """Lleva al Drive las filas viejas de ese mes (ver el docstring del módulo). Devuelve qué hizo."""
    if sesiones is None:
        from app.core.database import AsyncSessionLocal as sesiones  # noqa: PLC0415
    hecho = {"mes": mes, "filas": 0, "en_el_archivo": 0, "borradas": 0, "bytes": 0, "version": None}
    todos = await asyncio.to_thread(_listar, alm, h.corto)
    del_mes = [a for a in map(archivo_de, todos) if a and a.mes == mes]
    previo = indice_de([f for f in todos if (f.get("props") or {}).get("mes") == mes]).get(mes)
    armador = Armador(h)
    async for filas in _filas_del_mes(sesiones, h, c, mes, tope):
        await asyncio.to_thread(armador.nuevas, filas)
    if not armador.ids:
        return hecho
    if previo is not None:
        datos_previos = await asyncio.to_thread(alm.bajar, previo.referencia())
        await asyncio.to_thread(armador.anteriores, datos_previos)
        del datos_previos
    escrito = await asyncio.to_thread(armador.cerrar)
    version = max([a.version for a in del_mes] + [0]) + 1
    props = propiedades(h, mes, version, escrito)
    ref = await asyncio.to_thread(alm.subir_con_propiedades, clave_del_archivo(h, mes, version), escrito.datos,
                                  TIPO, props)
    try:
        # De verdad del Drive (sin la memoria): bajar compara tamaño y huella; después, las filas.
        alm.memoria.olvidar(ref.id)
        bajado = await asyncio.to_thread(alm.bajar, ref)
        await asyncio.to_thread(comprobar, bajado, h, escrito.filas, escrito.ids)
        del bajado
        await asyncio.to_thread(alm.marcar, ref.id, {"ok": "1"})
    except Exception:
        try:
            await asyncio.to_thread(alm.borrar, ref)
        except Exception:  # noqa: BLE001  (sin ok no cuenta: la pasada que viene lo borra)
            pass
        raise
    olvidar(h.corto)
    hecho.update(filas=len(escrito.ids), en_el_archivo=escrito.filas, bytes=len(escrito.datos), version=version)
    hecho["borradas"] = await _borrar_filas(sesiones, h, escrito.ids)
    # Recién ahora, las versiones viejas del mes (si algo falla acá, las borra la pasada que viene).
    for viejo in del_mes:
        try:
            await asyncio.to_thread(alm.borrar, viejo.referencia())
        except Exception as exc:  # noqa: BLE001
            logger.info("historia: no se pudo borrar la versión %s de %s %s (%s)", viejo.version, h.corto, mes,
                        almacen._motivo(exc))
    avisar(f"  {h.tabla} {mes}: {hecho['filas']} filas al Drive (el archivo tiene {escrito.filas}, "
           f"{len(escrito.datos) / 1024:.0f} KB, v{version}); {hecho['borradas']} borradas de la base")
    return hecho


async def limpiar(alm: almacen.Almacen, h: Historia, ahora: datetime | None = None) -> int:
    """Borra del Drive las versiones viejas y las que nunca se comprobaron. Devuelve cuántas."""
    todos = await asyncio.to_thread(_listar, alm, h.corto)
    borrados = 0
    for a in sobrantes(todos, ahora or datetime.now(timezone.utc)):
        try:
            await asyncio.to_thread(alm.borrar, a.referencia())
            borrados += 1
        except Exception as exc:  # noqa: BLE001
            logger.info("historia: no se pudo borrar %s (%s)", a.clave, almacen._motivo(exc))
    if borrados:
        olvidar(h.corto)
    return borrados


async def mover_tabla(alm: almacen.Almacen | None, h: Historia, aplicar: bool, sesiones=None,
                      tope: int | None = None, ahora: datetime | None = None, avisar=logger.info) -> dict:
    """Una tabla: qué se iría (sin `aplicar`) o lo lleva, mes por mes. Un mes que falla no frena a los demás."""
    if sesiones is None:
        from app.core.database import AsyncSessionLocal as sesiones  # noqa: PLC0415
    c = corte(h, ahora)
    hecho = {"tabla": h.tabla, "corto": h.corto, "corte": c.isoformat() if c else None, "meses": [], "filas": 0,
             "mb": 0.0, "borradas": 0, "fallaron": 0}
    if c is None:
        avisar(f"{h.tabla}: apagada ({h.variable}=0)")
        return hecho
    async with sesiones() as db:
        p = await plan(db, h, c)
    hecho["filas"] = sum(m["filas"] for m in p)
    hecho["mb"] = round(sum(m["bytes"] for m in p) / 1024 / 1024, 2)
    avisar(f"{h.tabla}: queda en la base desde el {c.astimezone(URUGUAY):%d/%m/%Y} ({dias(h)} días); se irían "
           f"{hecho['filas']} filas ({hecho['mb']:.2f} MB de filas) en {len(p)} mes(es)"
           + ("" if aplicar else " — sin --aplicar no se mueve nada"))
    hecho["meses"] = p
    if not aplicar or alm is None:
        return hecho
    resto = tope
    for m in p:
        if resto is not None and resto <= 0:
            break
        try:
            r = await mover_mes(alm, h, m["mes"], c, sesiones, resto, avisar)
            hecho["borradas"] += r["borradas"]
            if resto is not None:
                resto -= r["filas"]
        except Exception as exc:  # noqa: BLE001  (la pasada que viene lo vuelve a intentar)
            hecho["fallaron"] += 1
            avisar(f"  {h.tabla} {m['mes']}: no se movió ({almacen._motivo(exc)})")
            logger.warning("historia: %s %s no se movió (%s)", h.tabla, m["mes"], almacen._motivo(exc))
    try:
        await limpiar(alm, h, ahora)
    except Exception as exc:  # noqa: BLE001
        logger.info("historia: no se pudo limpiar %s (%s)", h.corto, almacen._motivo(exc))
    return hecho


async def mover_todo(alm: almacen.Almacen | None = None, solo: Iterable[str] | None = None, aplicar: bool = True,
                     tope: int | None = None, avisar=logger.info) -> list[dict]:
    alm = alm if alm is not None else almacen.almacen()
    elegidas = [POR_NOMBRE[s] for s in solo] if solo else list(HISTORIAS)
    return [await mover_tabla(alm, h, aplicar, tope=tope, avisar=avisar) for h in elegidas]


# --------------------------------------------------------------------------- cada noche

def proxima_vez(ahora: datetime, hecho_hoy: bool) -> datetime:
    """La próxima pasada: hoy a HORA_DE_MOVER de Montevideo si todavía no pasó (o no se hizo), si no mañana. Pura."""
    local = ahora.astimezone(URUGUAY)
    turno = datetime.combine(local.date(), hora(*HORA_DE_MOVER), tzinfo=URUGUAY)
    if local < turno:
        return turno.astimezone(timezone.utc)
    if not hecho_hoy:
        return ahora
    return (turno + timedelta(days=1)).astimezone(timezone.utc)


async def _con_candado(trabajo):
    """Una sola pasada a la vez entre procesos (Redis, como el chequeo de precios); sin Redis, corre igual."""
    redis = None
    try:
        from app.core.redis_client import get_redis  # noqa: PLC0415

        redis = get_redis()
        if not await redis.set(CANDADO, "1", nx=True, ex=CANDADO_S):
            logger.info("historia: otra pasada está corriendo")
            return None
    except Exception:  # noqa: BLE001
        redis = None
    try:
        return await trabajo()
    finally:
        if redis is not None:
            try:
                await redis.delete(CANDADO)
            except Exception:  # noqa: BLE001
                pass


async def una_pasada() -> list[dict] | None:
    """Lo de cada noche: si hay Drive y está prendida, mueve lo que pasó la ventana en cada tabla."""
    if not encendida():
        logger.info("historia: HISTORIA_EN_DRIVE=0, no se mueve nada")
        return None
    alm = almacen.almacen()
    if alm is None:
        return None
    empezo = time.monotonic()
    hecho = await _con_candado(lambda: mover_todo(alm))
    if hecho:
        logger.info("historia: pasada en %.1f s — %s", time.monotonic() - empezo,
                    ", ".join(f"{h['corto']} {h['borradas']}" for h in hecho))
    return hecho


async def run_historia_loop() -> None:
    """Loop perpetuo (lo arranca main.py con la base migrada): una pasada por noche a HORA_DE_MOVER. Si el servidor
    se reinicia (cada publicación), espera a la noche que viene: la primera mudanza grande la corre una persona con
    scripts/historia_al_drive.py, no un despliegue. Nunca se cae."""
    hecho_el: date | None = hoy_uy()
    while True:
        ahora = datetime.now(timezone.utc)
        cuando = proxima_vez(ahora, hecho_el == hoy_uy(ahora))
        espera = (cuando - ahora).total_seconds()
        if espera > 0:
            await asyncio.sleep(min(espera, 3600))
            continue
        try:
            await una_pasada()
        except Exception as exc:  # noqa: BLE001
            logger.error("historia: falló la pasada -- %s", almacen._motivo(exc), exc_info=True)
        hecho_el = hoy_uy()
