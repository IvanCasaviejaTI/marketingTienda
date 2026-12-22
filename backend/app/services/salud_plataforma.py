"""La salud de la plataforma (0126): el mapa de pruebas, los resultados y el panel de la oficina.

Ivan (22/12/2026): «tienen que probar toda la app, como usuarios, como testers, romperla de todas las maneras,
probar cada rincón de la aplicación y tener la seguridad de qué anda y qué no anda».

- El mapa (app/data/mapa_de_pruebas.json) dice qué hay que probar: cada función con su clave, su área y qué tan
  crítica es. Una clave que no está en el mapa no se anota (422).
- Cada resultado es «anda», «no_anda» o «no_se_pudo» (siempre con su motivo: no se pudo probar nunca cuenta como
  que anda). Se guarda el último por (clave, entorno) con desde cuándo está así, las fallas seguidas y los últimos 20.
- `anotar` devuelve qué cambió (lo que empezó a fallar, lo que sigue fallando y lo que volvió a andar): la rutina
  avisa solo de eso, una vez.
- La captura de una falla va al Storage privado (bucket «salud-plataforma», con la clave de los precios PRECIOS_S3_*),
  nunca a la base ni al repo (tiene datos reales). Se guardan las últimas 3 por clave y nada de más de 30 días. Sin
  la clave del Storage, en el servidor desplegado no se guardan («sin_storage»); en una PC, en una carpeta temporal.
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
# cuentas_de_prueba.py). La prueba de la mañana se niega a correr si la cuenta tiene más: nada de admin, de Clientes
# VIP, de la oficina, de pedir cambios ni de editar o borrar (es una cuenta con la clave en las rutinas).
PERMISOS_DE_LA_CUENTA_DE_PRUEBAS = (
    "rrss.view", "rrss.validate",
    "cenefas.view", "cenefas.convertidor.view", "cenefas.generate", "cenefas.diccionario", "ai.cenefas",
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


def vencida(critica: str, probado_at: datetime | None, ahora: datetime) -> bool:
    """Si hace demasiado que no se prueba: más de 1 día hábil una crítica, 7 días una media y 14 una baja. Nunca
    probada también está vencida. Pura."""
    if probado_at is None:
        return True
    if critica == "alta":
        return dias_habiles_entre(a_montevideo(probado_at).date(), a_montevideo(ahora).date()) > 1
    tope = {"media": 7, "baja": 14}.get(critica, 14)
    return ahora - probado_at > timedelta(days=tope)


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


def peor(estados) -> str:
    """El peor estado de un área: no anda, después no se pudo, después nunca probada y por último anda. Pura."""
    estados = set(estados)
    for e in ("no_anda", "no_se_pudo", "nunca", "anda"):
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


def almacen():
    """El Storage privado de las capturas, o None si no se puede guardar (servidor desplegado sin la clave)."""
    from app.core.config import settings  # noqa: PLC0415
    from app.services import precios_semana  # noqa: PLC0415

    modulo = precios_semana.almacen_modulo()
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
                 evidencias: dict[str, bytes], alm=None) -> dict:
    """Guarda una corrida y sus resultados. `evidencias` = {clave: JPEG ya preparado}. No hace commit."""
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
    return {
        "corrida": corrida_a_json(fila_corrida),
        "anotadas": len(resultados),
        **cambios,
        "evidencias": {"guardadas": guardadas, "sin_storage": sin_storage},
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


def _resultado_a_json(f: SaludPlataforma | None, critica: str, ahora: datetime) -> dict | None:
    if f is None:
        return None
    return {
        "estado": f.estado, "desde_at": _iso(f.desde_at), "probado_at": _iso(f.probado_at), "ms": f.ms,
        "avisos": f.avisos or [], "error": f.error, "detalle": f.detalle, "evidencia": bool(f.evidencia),
        "url": f.url, "origen": f.origen, "quien": f.quien, "fallas_seguidas": f.fallas_seguidas,
        "ultima_vez_anduvo_at": _iso(f.ultima_vez_anduvo_at), "vencida": vencida(critica, f.probado_at, ahora),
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

    funciones_json, cuentas = [], {"anda": 0, "no_anda": 0, "no_se_pudo": 0, "nunca": 0, "vencidas": 0}
    probadas_7 = 0
    por_area: dict[str, list[str]] = {}
    for f in m["funciones"]:
        prod = _resultado_a_json(por.get((f["clave"], "produccion")), f["critica"], ahora)
        copia = _resultado_a_json(por.get((f["clave"], "copia")), f["critica"], ahora)
        estado = prod["estado"] if prod else "nunca"
        cuentas[estado] += 1
        if prod is None or prod["vencida"]:
            cuentas["vencidas"] += 1
        fechas = [x.probado_at for x in (por.get((f["clave"], e)) for e in ENTORNOS) if x is not None]
        if fechas and ahora - max(fechas) <= timedelta(days=7):
            probadas_7 += 1
        por_area.setdefault(f["area"], []).append(estado)
        funciones_json.append({
            "clave": f["clave"], "area": f["area"], "nombre": f["pantalla"], "ruta": f.get("ruta"),
            "tipo": f["tipo"], "critica": f["critica"], "usa_ia": f["usa_ia"], "donde": f["donde"],
            "produccion": prod, "copia": copia,
        })
    areas = []
    for a in m["areas"]:
        estados = por_area.get(a["clave"], [])
        areas.append({
            "clave": a["clave"], "nombre": a["nombre"], "noche": a["noche"], "peor": peor(estados),
            **{e: estados.count(e) for e in ("anda", "no_anda", "no_se_pudo", "nunca")},
        })
    return {
        "ahora": ahora.isoformat(),
        "corridas": corridas,
        "falta_la_de_la_manana": falta_la_de_la_manana(empezo_manana, ahora),
        "resumen": {**cuentas, "total": len(m["funciones"]),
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
