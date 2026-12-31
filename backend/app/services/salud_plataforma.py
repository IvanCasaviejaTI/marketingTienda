"""La salud de la plataforma (0129): el mapa de pruebas, los resultados y el panel de la oficina.

Ivan (22/12/2026): «tienen que probar toda la app, como usuarios, como testers, romperla de todas las maneras,
probar cada rincón de la aplicación y tener la seguridad de qué anda y qué no anda».

- El mapa (app/data/mapa_de_pruebas.json) dice qué hay que probar: cada función con su clave, su área y qué tan
  crítica es. Una clave que no está en el mapa no se anota (422).
- Cada resultado es «anda», «no_anda» o «no_se_pudo» (siempre con su motivo: no se pudo probar nunca cuenta como
  que anda). Se guarda el último por (clave, entorno) con desde cuándo está así, las fallas seguidas y los últimos 20.
  Un «no se pudo probar» no borra un «no anda»: sigue en rojo, con desde cuándo y sus fallas seguidas, y un aviso de
  que esa vez no se pudo volver a probar.
- Lo que muestra el panel de cada función es su resultado «actual»: el de producción si no anda o si está al día; si
  no, el más nuevo entre producción y la copia (la sesión de cada noche). Así cuenta también lo que solo se prueba en
  la copia. Está vencido si hace demasiado que no se prueba: más de un día hábil lo que la prueba de la mañana prueba
  todos los días; más de 8 días lo que se prueba una vez por semana (la IA del día, la noche de su área); 14 si se usa
  poco.
- `anotar` devuelve qué cambió (lo que empezó a fallar, lo que sigue fallando y lo que volvió a andar): la rutina
  avisa solo de eso, una vez.
- La captura de una falla va al Drive del Escuadrón (privado, «Core Tienda/Salud de la plataforma/», desde el
  31/12/2026; antes, al Storage privado, bucket «salud-plataforma», con la clave de los precios PRECIOS_S3_*), nunca a
  la base ni al repo (tiene datos reales); las de Clientes VIP, nunca al Drive. Se guardan las últimas 3 por clave y nada de más de 30 días. Sin
  la clave del Storage, en el servidor desplegado no se guardan («sin_storage»); en una PC, en una carpeta temporal.
  Cuando una función vuelve a andar se borran sus capturas, y al terminar cada corrida se borra todo lo de más de 30
  días (aunque nadie haya vuelto a guardar una captura de esa función).
- El gasto de IA de una corrida sale de ai_usage_logs: lo que gastó quien publica entre que empezó y que terminó.

Las fechas que se muestran («probado hace X», «hoy», si hoy es día hábil) son de Montevideo.
"""
from __future__ import annotations

import base64
import binascii
import io
import json
import logging
import os
import tempfile
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.ai_usage_log import AIUsageLog
from app.models.salud_plataforma import SaludCorrida, SaludPlataforma

logger = logging.getLogger(__name__)

MAPA = Path(__file__).resolve().parents[1] / "data" / "mapa_de_pruebas.json"
MONTEVIDEO = ZoneInfo("America/Montevideo")

PERMISO = "escuadron.probar"
ESTADOS = ("anda", "no_anda", "no_se_pudo")
ENTORNOS = ("produccion", "copia")
ORIGENES = ("humo", "exploratoria", "noche", "manual")

# La cuenta de pruebas del Escuadrón: lo que Ivan le tilda en Administración (y lo que tiene la de la copia, ver
# cuentas_de_prueba.py). La prueba de la mañana se niega a correr si la cuenta tiene uno solo que no esté acá: nada de
# admin, de Clientes VIP, de la oficina, de pedir cambios, de editar o borrar, ni el Diccionario compartido de cenefas
# (es una cuenta con la clave en las rutinas).
PERMISOS_DE_LA_CUENTA_DE_PRUEBAS = (
    "rrss.view", "rrss.validate",
    "cenefas.view", "cenefas.convertidor.view", "cenefas.generate", "ai.cenefas",
    "precios.search", "ai.precios", "precios.listas", "precios.productos_ti",
    "mi_competencia.view", "ai.don_tino",
    "calendario.view", "tareas.view", "tablero.view", "colocacion.view",
    "redexpres.view", "packaging.pedido.view", "packaging.tablero.view", "facturacion.view",
    "analytics.view", "analytics.ga4.view", "analytics.campanas.view", "connections.view",
    "escuadron.probar",
)

HISTORIAL_MAX = 20
ERROR_MAX = 1000
DETALLE_MAX = 2000
AVISOS_MAX = 10
EVIDENCIA_MAX_BYTES = 400_000
EVIDENCIAS_POR_PEDIDO = 10
EVIDENCIAS_POR_CLAVE = 3
EVIDENCIA_DIAS = 30
EVIDENCIA_ANCHO_MAX = 1600
BUCKET = "salud-plataforma"
# La prueba de la mañana corre de lunes a viernes a las 6:40 de Montevideo: si en un día hábil pasaron más de 26 horas
# desde la última y ya son más de las 7:30, no corrió.
SIN_LA_DE_LA_MANANA_HORAS = 26
HORA_DE_LA_MANANA = (7, 30)


# --------------------------------------------------------------------------- el mapa

@lru_cache(maxsize=1)
def mapa() -> dict:
    return json.loads(MAPA.read_text(encoding="utf-8"))


def funciones() -> dict[str, dict]:
    return {f["clave"]: f for f in mapa()["funciones"]}


def claves_desconocidas(claves) -> list[str]:
    conocidas = funciones()
    return sorted({c for c in claves if c not in conocidas})


# --------------------------------------------------------------------------- lo puro

def a_montevideo(momento: datetime) -> datetime:
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(MONTEVIDEO)


def es_dia_habil(dia: date) -> bool:
    return dia.weekday() < 5


def dias_habiles_entre(desde: date, hasta: date) -> int:
    """Cuántos días hábiles hay después de `desde` hasta `hasta` inclusive (0 si es el mismo día). Pura."""
    if hasta <= desde:
        return 0
    n, d = 0, desde
    while d < hasta:
        d += timedelta(days=1)
        if es_dia_habil(d):
            n += 1
    return n


def frecuencia(funcion: dict) -> str:
    """Cada cuánto se prueba en producción: «diaria» si la cubre un paso de todos los días de la prueba de la mañana
    (su `humo`, sin día de IA), «semanal» si no (la IA del día o la noche de su área, en la copia). Pura."""
    return "diaria" if funcion.get("humo") and not funcion.get("ia_rotacion") else "semanal"


def vencida(critica: str, probado_at: datetime | None, ahora: datetime, frecuencia: str = "diaria") -> bool:
    """Si hace demasiado que no se prueba: lo de todos los días, más de 1 día hábil; lo de una vez por semana, más de
    8 días (14 si se usa poco). Nunca probada también está vencida. Pura."""
    if probado_at is None:
        return True
    if frecuencia == "diaria":
        return dias_habiles_entre(a_montevideo(probado_at).date(), a_montevideo(ahora).date()) > 1
    return ahora - probado_at > timedelta(days=14 if critica == "baja" else 8)


def actual(produccion: dict | None, copia: dict | None) -> tuple[dict | None, str | None]:
    """El resultado que cuenta de una función, y de qué entorno. Producción manda si no anda o si está al día; si no,
    el mejor de los dos: al día antes que vencido, probado antes que «no se pudo», y el más nuevo. Pura."""
    if produccion and (produccion["estado"] == "no_anda" or (produccion["estado"] == "anda" and not produccion["vencida"])):
        return produccion, "produccion"
    candidatos = [(r, e) for r, e in ((produccion, "produccion"), (copia, "copia")) if r]
    if not candidatos:
        return None, None
    return max(candidatos, key=lambda x: (not x[0]["vencida"], x[0]["estado"] != "no_se_pudo",
                                          x[0].get("probado_at") or ""))


def falta_la_de_la_manana(ultima: datetime | None, ahora: datetime) -> bool:
    """Si la prueba de la mañana en producción no corrió: en un día hábil, después de las 7:30 de Montevideo y con la
    última de hace más de 26 horas (o ninguna). Pura."""
    local = a_montevideo(ahora)
    if not es_dia_habil(local.date()) or (local.hour, local.minute) < HORA_DE_LA_MANANA:
        return False
    return ultima is None or ahora - ultima > timedelta(hours=SIN_LA_DE_LA_MANANA_HORAS)


def recortar(texto: str | None, tope: int) -> str | None:
    if texto is None:
        return None
    texto = str(texto).strip()
    if not texto:
        return None
    return texto if len(texto) <= tope else texto[: tope - 1] + "…"


@dataclass
class Resultado:
    clave: str
    estado: str
    probado_at: datetime
    ms: int | None = None
    error: str | None = None
    detalle: str | None = None
    avisos: list[str] = field(default_factory=list)
    url: str | None = None


def aplicar(fila: dict | None, r: Resultado) -> tuple[dict, str | None]:
    """El estado nuevo de una función después de un resultado, y qué cambió: «nueva_falla» (empezó a no andar),
    «sigue» (seguía sin andar), «volvio» (no andaba y ahora anda) o None. `fila` es lo que había (o None). Pura."""
    antes = (fila or {}).get("estado")
    nueva = dict(fila or {})
    if r.estado == "no_se_pudo" and antes == "no_anda":
        # No se pudo volver a probar algo que no andaba: sigue en rojo (con desde cuándo y sus fallas seguidas), con un
        # aviso de por qué esta vez no se probó. Solo se suma al historial.
        motivo = recortar(f"{r.probado_at.astimezone(MONTEVIDEO):%d/%m %H:%M}: no se pudo volver a probar"
                          + (f" ({r.error})" if r.error else ""), 200)
        nueva["avisos"] = [motivo] + [a for a in ((fila or {}).get("avisos") or [])
                                      if "no se pudo volver a probar" not in str(a)][: AVISOS_MAX - 1]
        historial = list((fila or {}).get("historial") or [])
        historial.append({"at": r.probado_at.isoformat(), "estado": r.estado, "ms": r.ms})
        nueva["historial"] = historial[-HISTORIAL_MAX:]
        return nueva, None
    nueva.update(
        estado=r.estado, probado_at=r.probado_at, ms=r.ms, error=recortar(r.error, ERROR_MAX),
        detalle=recortar(r.detalle, DETALLE_MAX), avisos=[recortar(a, 200) for a in (r.avisos or [])[:AVISOS_MAX] if a],
        url=recortar(r.url, 500),
    )
    if antes != r.estado or not nueva.get("desde_at"):
        nueva["desde_at"] = r.probado_at
    nueva["fallas_seguidas"] = (int((fila or {}).get("fallas_seguidas") or 0) + 1) if r.estado == "no_anda" else 0
    if r.estado == "anda":
        nueva["ultima_vez_anduvo_at"] = r.probado_at
    historial = list((fila or {}).get("historial") or [])
    historial.append({"at": r.probado_at.isoformat(), "estado": r.estado, "ms": r.ms})
    nueva["historial"] = historial[-HISTORIAL_MAX:]
    if r.estado == "no_anda":
        cambio = "sigue" if antes == "no_anda" else "nueva_falla"
    elif r.estado == "anda" and antes == "no_anda":
        cambio = "volvio"
    else:
        cambio = None
    return nueva, cambio


MOSTRADOS = ("no_anda", "no_se_pudo", "nunca", "vencida", "anda")


def mostrado(act: dict | None) -> str:
    """Cómo se muestra una función: su estado actual, «vencida» si anduvo pero hace mucho, o «nunca». Pura."""
    if act is None:
        return "nunca"
    return "vencida" if act["estado"] == "anda" and act["vencida"] else act["estado"]


def peor(estados) -> str:
    """El peor estado de un área: no anda, no se pudo, nunca probada, vencida y por último anda. Pura."""
    estados = set(estados)
    for e in MOSTRADOS:
        if e in estados:
            return e
    return "nunca"


# --------------------------------------------------------------------------- la evidencia

class EvidenciaInvalida(ValueError):
    pass


def preparar_evidencia(texto_b64: str) -> bytes:
    """La captura que mandó el script, vuelta a guardar como JPEG chico (sin EXIF ni nada de lo que traía). Solo
    imágenes de verdad (JPEG, PNG o WebP) de hasta 400 KB."""
    try:
        crudo = base64.b64decode(texto_b64, validate=True)
    except (binascii.Error, ValueError) as e:
        raise EvidenciaInvalida("La captura no es base64.") from e
    if len(crudo) > EVIDENCIA_MAX_BYTES:
        raise EvidenciaInvalida(f"La captura pesa más de {EVIDENCIA_MAX_BYTES // 1000} KB.")
    from PIL import Image, UnidentifiedImageError  # noqa: PLC0415

    try:
        with Image.open(io.BytesIO(crudo)) as im:
            if im.format not in ("JPEG", "PNG", "WEBP"):
                raise EvidenciaInvalida("La captura tiene que ser JPEG, PNG o WebP.")
            im.load()
            im = im.convert("RGB")
            im.thumbnail((EVIDENCIA_ANCHO_MAX, EVIDENCIA_ANCHO_MAX * 4))
            salida = io.BytesIO()
            im.save(salida, format="JPEG", quality=70, optimize=True)
            return salida.getvalue()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise EvidenciaInvalida("La captura no es una imagen.") from e


class _Carpeta:
    """El Storage en una PC sin la clave: una carpeta temporal (se pierde al reiniciar)."""
    hay_storage = False

    def __init__(self, carpeta: Path):
        self.carpeta = carpeta

    def _ruta(self, clave: str) -> Path:
        if ".." in clave or clave.startswith("/"):
            raise ValueError("clave inválida")
        return self.carpeta / clave

    def guardar(self, clave: str, datos: bytes) -> None:
        r = self._ruta(clave)
        r.parent.mkdir(parents=True, exist_ok=True)
        r.write_bytes(datos)

    def leer(self, clave: str) -> bytes | None:
        r = self._ruta(clave)
        return r.read_bytes() if r.is_file() else None

    def listar(self, prefijo: str) -> list[str]:
        base = self._ruta(prefijo)
        if not base.is_dir():
            return []
        return sorted(p.relative_to(self.carpeta).as_posix() for p in base.rglob("*.jpg"))

    def borrar(self, clave: str) -> None:
        self._ruta(clave).unlink(missing_ok=True)


class _EnDrive:
    """Desde el 31/12/2026, las capturas en el Drive del Escuadrón («Core Tienda/Salud de la plataforma/», privado;
    scripts/almacen_drive.py), con el Storage de respaldo para leer lo que todavía no se copió. Las de las pantallas
    de Clientes VIP no van al Drive: con el Storage quedan allá; sin él, no se guardan (el resultado vale igual)."""
    hay_storage = True

    def __init__(self, balde):
        self.balde = balde

    def guardar(self, clave: str, datos: bytes) -> None:
        self.balde.guardar(clave, datos, "image/jpeg")

    def leer(self, clave: str) -> bytes | None:
        return self.balde.leer(clave)

    def listar(self, prefijo: str) -> list[str]:
        return [o.clave for o in self.balde.listar(prefijo)]

    def borrar(self, clave: str) -> None:
        self.balde.borrar(clave)


def almacen():
    """Dónde van las capturas: el Drive del Escuadrón si el servidor tiene su permiso; si no, el Storage privado; o
    None si no se puede guardar (servidor desplegado sin ninguno)."""
    from app.core.config import settings  # noqa: PLC0415
    from app.services import precios_semana  # noqa: PLC0415

    modulo = precios_semana.almacen_modulo()
    import almacen_drive  # noqa: PLC0415  (scripts/, al lado de almacen_precios)

    if almacen_drive.hay_drive():
        return _EnDrive(almacen_drive.abrir_balde(BUCKET))
    if modulo.hay_clave():
        return modulo.AlmacenS3(bucket=os.environ.get("SALUD_S3_BUCKET") or BUCKET)
    if settings.es_servidor_desplegado:
        return None
    return _Carpeta(Path(tempfile.gettempdir()) / BUCKET)


def clave_de_evidencia(entorno: str, clave: str, cuando: datetime) -> str:
    return f"{entorno}/{clave}/{cuando.astimezone(timezone.utc):%Y%m%dT%H%M%S}.jpg"


def evidencias_a_borrar(claves: list[str], ahora: datetime) -> list[str]:
    """De las capturas de una función (ordenadas por fecha en el nombre), las que sobran: más de 3 o de más de 30
    días. Pura."""
    ordenadas = sorted(claves)
    sobran = set(ordenadas[:-EVIDENCIAS_POR_CLAVE]) if len(ordenadas) > EVIDENCIAS_POR_CLAVE else set()
    limite = ahora - timedelta(days=EVIDENCIA_DIAS)
    for c in ordenadas:
        try:
            cuando = datetime.strptime(c.rsplit("/", 1)[-1][:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if cuando < limite:
            sobran.add(c)
    return sorted(sobran)


def borrar_evidencias(alm, entorno: str, clave: str) -> int:
    """Sincrónico: todas las capturas de una función (volvió a andar: ya no se muestran). Devuelve cuántas."""
    n = 0
    for c in alm.listar(f"{entorno}/{clave}/"):
        alm.borrar(c)
        n += 1
    return n


def purgar_evidencias(alm, ahora: datetime) -> int:
    """Sincrónico: todo lo de más de 30 días del bucket, de cualquier función. Devuelve cuántas borró."""
    n = 0
    for entorno in ENTORNOS:
        claves = alm.listar(f"{entorno}/")
        limite = ahora - timedelta(days=EVIDENCIA_DIAS)
        for c in claves:
            try:
                cuando = datetime.strptime(c.rsplit("/", 1)[-1][:15], "%Y%m%dT%H%M%S").replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if cuando < limite:
                alm.borrar(c)
                n += 1
    return n


def guardar_evidencia(alm, entorno: str, clave: str, datos: bytes, cuando: datetime) -> str:
    """Sincrónico (boto3): va en un hilo. Guarda la captura y borra las que sobran de esa función."""
    nombre = clave_de_evidencia(entorno, clave, cuando)
    alm.guardar(nombre, datos)
    try:
        for viejo in evidencias_a_borrar(alm.listar(f"{entorno}/{clave}/"), cuando):
            alm.borrar(viejo)
    except Exception:  # noqa: BLE001  (limpiar lo viejo no puede hacer perder la captura nueva)
        logger.warning("salud: no se pudieron borrar capturas viejas de %s", clave)
    return nombre


# --------------------------------------------------------------------------- la base

def _a_dict(f: SaludPlataforma | None) -> dict | None:
    if f is None:
        return None
    return {c: getattr(f, c) for c in (
        "estado", "desde_at", "probado_at", "ms", "avisos", "error", "detalle", "evidencia", "url", "origen", "quien",
        "corrida", "ultima_vez_anduvo_at", "fallas_seguidas", "historial",
    )}


async def costo_ia(db: AsyncSession, user_id: int, desde: datetime, hasta: datetime) -> Decimal:
    total = await db.scalar(
        select(func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0)).where(
            AIUsageLog.user_id == user_id,
            AIUsageLog.created_at >= desde - timedelta(minutes=1),
            AIUsageLog.created_at <= hasta + timedelta(minutes=1),
        )
    )
    return Decimal(str(total or 0)).quantize(Decimal("0.0001"))


async def anotar(db: AsyncSession, usuario_id: int, corrida: dict, resultados: list[Resultado],
                 evidencias: dict[str, bytes], alm=None, alm_para_limpiar=None) -> dict:
    """Guarda una corrida y sus resultados. `evidencias` = {clave: JPEG ya preparado}. `alm_para_limpiar`: el
    Storage, para borrar las capturas de lo que volvió a andar y, al terminar la corrida, lo de más de 30 días (si es
    None, no se limpia nada). No hace commit."""
    import anyio  # noqa: PLC0415

    ahora = datetime.now(timezone.utc)
    entorno, origen = corrida["entorno"], corrida["origen"]
    fila_corrida = await db.get(SaludCorrida, corrida["id"])
    if fila_corrida is None:
        fila_corrida = SaludCorrida(id=corrida["id"], origen=origen, entorno=entorno, empezo_at=corrida["empezo_at"],
                                    probado_por_id=usuario_id)
        db.add(fila_corrida)
    for campo in ("termino_at", "commit", "notas", "quien"):
        if corrida.get(campo) is not None:
            setattr(fila_corrida, campo, corrida[campo])

    claves = [r.clave for r in resultados]
    existentes = {
        f.clave: f for f in (await db.execute(
            select(SaludPlataforma).where(SaludPlataforma.entorno == entorno, SaludPlataforma.clave.in_(claves))
        )).scalars()
    } if claves else {}

    cambios: dict[str, list[str]] = {"nuevas_fallas": [], "siguen": [], "volvieron": []}
    guardadas, sin_storage = 0, False
    a_borrar: list[str] = []
    for r in resultados:
        fila = existentes.get(r.clave)
        nueva, cambio = aplicar(_a_dict(fila), r)
        if fila is None:
            fila = SaludPlataforma(clave=r.clave, entorno=entorno)
            db.add(fila)
            existentes[r.clave] = fila
        for campo in ("estado", "desde_at", "probado_at", "ms", "avisos", "error", "detalle", "url",
                      "ultima_vez_anduvo_at", "fallas_seguidas", "historial"):
            setattr(fila, campo, nueva.get(campo))
        fila.origen = origen
        fila.quien = recortar(corrida.get("quien"), 30)
        fila.corrida = corrida["id"]
        fila.probado_por_id = usuario_id
        if r.estado == "anda":
            if fila.evidencia:
                a_borrar.append(r.clave)
            fila.evidencia = None
        if r.clave in evidencias:
            if alm is None:
                sin_storage = True
            else:
                try:
                    fila.evidencia = await anyio.to_thread.run_sync(
                        guardar_evidencia, alm, entorno, r.clave, evidencias[r.clave], r.probado_at)
                    guardadas += 1
                except Exception:  # noqa: BLE001  (sin la captura, el resultado igual vale)
                    logger.warning("salud: no se pudo guardar la captura de %s", r.clave)
        if cambio:
            cambios[{"nueva_falla": "nuevas_fallas", "sigue": "siguen", "volvio": "volvieron"}[cambio]].append(r.clave)
    await db.flush()

    cuentas = dict((await db.execute(
        select(SaludPlataforma.estado, func.count()).where(SaludPlataforma.corrida == corrida["id"])
        .group_by(SaludPlataforma.estado)
    )).all())
    fila_corrida.andan = int(cuentas.get("anda", 0))
    fila_corrida.no_andan = int(cuentas.get("no_anda", 0))
    fila_corrida.no_se_pudo = int(cuentas.get("no_se_pudo", 0))
    costo = None
    if fila_corrida.termino_at is not None:
        costo = await costo_ia(db, usuario_id, fila_corrida.empezo_at, fila_corrida.termino_at)
        fila_corrida.costo_ia_usd = costo
    await db.flush()
    borradas = 0
    if alm_para_limpiar is not None:
        # Lo de producción tiene datos reales: no se guarda más de lo que hace falta.
        try:
            for clave in a_borrar:
                borradas += await anyio.to_thread.run_sync(borrar_evidencias, alm_para_limpiar, entorno, clave)
            if corrida.get("termino_at") is not None:
                borradas += await anyio.to_thread.run_sync(purgar_evidencias, alm_para_limpiar, ahora)
        except Exception:  # noqa: BLE001  (limpiar no puede hacer perder lo anotado)
            logger.warning("salud: no se pudieron borrar capturas viejas")
    return {
        "corrida": corrida_a_json(fila_corrida),
        "anotadas": len(resultados),
        **cambios,
        "evidencias": {"guardadas": guardadas, "sin_storage": sin_storage, "borradas": borradas},
        "costo_ia_usd": float(costo) if costo is not None else None,
        "ahora": ahora.isoformat(),
    }


def _iso(x: datetime | None) -> str | None:
    return x.isoformat() if x else None


def corrida_a_json(c: SaludCorrida | None) -> dict | None:
    if c is None:
        return None
    return {
        "id": c.id, "origen": c.origen, "entorno": c.entorno, "empezo_at": _iso(c.empezo_at),
        "termino_at": _iso(c.termino_at), "commit": c.commit, "andan": c.andan, "no_andan": c.no_andan,
        "no_se_pudo": c.no_se_pudo, "costo_ia_usd": float(c.costo_ia_usd) if c.costo_ia_usd is not None else None,
        "notas": c.notas, "quien": c.quien,
    }


def _resultado_a_json(f: SaludPlataforma | None, critica: str, ahora: datetime, frec: str = "diaria") -> dict | None:
    if f is None:
        return None
    return {
        "estado": f.estado, "desde_at": _iso(f.desde_at), "probado_at": _iso(f.probado_at), "ms": f.ms,
        "avisos": f.avisos or [], "error": f.error, "detalle": f.detalle, "evidencia": bool(f.evidencia),
        "url": f.url, "origen": f.origen, "quien": f.quien, "fallas_seguidas": f.fallas_seguidas,
        "ultima_vez_anduvo_at": _iso(f.ultima_vez_anduvo_at), "vencida": vencida(critica, f.probado_at, ahora, frec),
        "historial": (f.historial or [])[-HISTORIAL_MAX:],
    }


async def resumen(db: AsyncSession, ahora: datetime | None = None) -> dict:
    """Todo lo que muestra el panel: las últimas corridas, las cuentas, cada área con su peor estado y cada función
    con su resultado en producción y en la copia."""
    ahora = ahora or datetime.now(timezone.utc)
    m = mapa()
    filas = (await db.execute(select(SaludPlataforma))).scalars().all()
    por = {(f.clave, f.entorno): f for f in filas}

    corridas: dict[str, dict | None] = {}
    for origen in ORIGENES:
        for entorno in ENTORNOS:
            ultima = (await db.execute(
                select(SaludCorrida).where(SaludCorrida.origen == origen, SaludCorrida.entorno == entorno)
                .order_by(SaludCorrida.empezo_at.desc()).limit(1)
            )).scalar_one_or_none()
            if ultima is not None:
                corridas[f"{origen}-{entorno}"] = corrida_a_json(ultima)
    manana = corridas.get("humo-produccion")
    empezo_manana = datetime.fromisoformat(manana["empezo_at"]) if manana else None

    # Cada estado mostrado («vencidas» son las que anduvieron hace mucho: no cuentan como que andan). Suman el total.
    funciones_json, cuentas = [], {"anda": 0, "no_anda": 0, "no_se_pudo": 0, "nunca": 0, "vencidas": 0}
    probadas_7 = 0
    # Cuántas se probaron en producción en las últimas 26 horas (sin eso, «todo anda» no dice nada).
    hoy_en_produccion = 0
    por_area: dict[str, list[str]] = {}
    for f in m["funciones"]:
        frec = frecuencia(f)
        prod = _resultado_a_json(por.get((f["clave"], "produccion")), f["critica"], ahora, frec)
        # La copia se prueba de noche, un área por noche: una vez por semana.
        copia = _resultado_a_json(por.get((f["clave"], "copia")), f["critica"], ahora, "semanal")
        act, entorno_actual = actual(prod, copia)
        estado = mostrado(act)
        cuentas["vencidas" if estado == "vencida" else estado] += 1
        fechas = [x.probado_at for x in (por.get((f["clave"], e)) for e in ENTORNOS) if x is not None]
        if fechas and ahora - max(fechas) <= timedelta(days=7):
            probadas_7 += 1
        fila_prod = por.get((f["clave"], "produccion"))
        if fila_prod is not None and ahora - fila_prod.probado_at <= timedelta(hours=SIN_LA_DE_LA_MANANA_HORAS):
            hoy_en_produccion += 1
        por_area.setdefault(f["area"], []).append(estado)
        funciones_json.append({
            "clave": f["clave"], "area": f["area"], "nombre": f["pantalla"], "ruta": f.get("ruta"),
            "tipo": f["tipo"], "critica": f["critica"], "usa_ia": f["usa_ia"], "donde": f["donde"],
            "frecuencia": frec, "produccion": prod, "copia": copia,
            "actual": None if act is None else {
                "entorno": entorno_actual, "estado": act["estado"], "vencida": act["vencida"],
                "probado_at": act["probado_at"],
            },
        })
    areas = []
    for a in m["areas"]:
        estados = por_area.get(a["clave"], [])
        areas.append({
            "clave": a["clave"], "nombre": a["nombre"], "noche": a["noche"], "peor": peor(estados),
            **{e: estados.count(e) for e in MOSTRADOS},
        })
    return {
        "ahora": ahora.isoformat(),
        "corridas": corridas,
        "falta_la_de_la_manana": falta_la_de_la_manana(empezo_manana, ahora),
        "resumen": {**cuentas, "total": len(m["funciones"]), "probadas_en_produccion_hoy": hoy_en_produccion,
                    "cobertura_7_dias": {"probadas": probadas_7, "total": len(m["funciones"])}},
        "areas": areas,
        "funciones": funciones_json,
    }


async def evidencia(db: AsyncSession, clave: str, entorno: str) -> bytes | None:
    import anyio  # noqa: PLC0415

    fila = (await db.execute(
        select(SaludPlataforma).where(SaludPlataforma.clave == clave, SaludPlataforma.entorno == entorno)
    )).scalar_one_or_none()
    if fila is None or not fila.evidencia:
        return None
    alm = almacen()
    if alm is None:
        return None
    try:
        return await anyio.to_thread.run_sync(alm.leer, fila.evidencia)
    except Exception:  # noqa: BLE001
        logger.warning("salud: no se pudo leer la captura de %s", clave)
        return None
