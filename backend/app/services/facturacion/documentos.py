"""Orquestación del flujo subir -> revisar -> confirmar/descartar. Separado
de extraccion.py (que solo sabe hablar con Claude) para que la lógica de
negocio de Facturación no dependa del detalle de cómo se arma el prompt.

Desde el 30/12/2026 (Ivan): la factura puede ser una foto (archivo_de_factura),
un gasto se carga a mano sin archivo (crear_gasto_sin_factura, queda «sin
comprobante») y quien administra Finanzas anula un movimiento con un motivo
(anular_movimiento / deshacer_anulacion): no se borra, deja de sumar."""
import asyncio
import math
from datetime import datetime, timezone

from sqlalchemy import func, select

from app.core.uploads import MAX_UPLOAD_BYTES
from app.models.facturacion_canje import FacturacionCanje
from app.models.facturacion_cuenta import FacturacionCuenta
from app.models.facturacion_documento import FacturacionDocumento
from app.models.facturacion_movimiento import FacturacionMovimiento
from app.models.user import User
from app.services import adjuntos, almacen
from app.services.facturacion.cuentas import listar_cuentas
from app.services.facturacion.extraccion import TIPOS_DE_FOTO, extraer_factura_raw, registrar_uso_extraccion
from app.services.facturacion.recomendacion import cuenta_recomendada

_ESTADO_PENDIENTE = "pendiente_revision"

# Lo que se sube como factura: un PDF o una foto (30/12/2026). HEIC no: Pillow no lo abre sin otra librería.
EXTENSIONES_DE_FACTURA = {"pdf": "application/pdf", "jpg": "image/jpeg", "jpeg": "image/jpeg",
                          "png": "image/png", "webp": "image/webp"}
# Una foto, hasta 15 MB (Ivan, 30/12/2026); un PDF, el tope de siempre de toda subida (50 MB).
MAX_BYTES_FOTO = 15 * 1024 * 1024
QUE_SE_PUEDE_SUBIR = "un PDF o una foto (JPG, PNG o WEBP)"


def archivo_de_factura(nombre: str | None, datos: bytes) -> tuple[str, str]:
    """(nombre limpio, tipo) de una factura que se puede subir; si no, ValueError con qué hacer, para la persona.

    Mira la extensión y además lo que hay adentro: un PDF empieza con «%PDF» (revisión de seguridad,
    03/12/2026: un «PDF» que era una página web se abría como tal desde la API) y una foto pasa el mismo
    control que los adjuntos de las tareas (adjuntos.validar: un .exe renombrado a .jpg no pasa). El tipo
    con que se guarda y se sirve es el que dice esto, nunca el que manda el navegador. Pura."""
    limpio = adjuntos.nombre_limpio(nombre or "factura.pdf")
    ext = adjuntos.extension(limpio)
    if ext in ("heic", "heif"):
        raise ValueError(
            f"«{limpio}» es una foto HEIC (la del iPhone) y todavía no se puede leer. Elegila desde la "
            "plataforma en el teléfono (se convierte sola a JPG) o mandala como JPG o PNG.")
    tipo = EXTENSIONES_DE_FACTURA.get(ext)
    if tipo is None:
        raise ValueError(f"«{limpio}» no es {QUE_SE_PUEDE_SUBIR}.")
    if not datos:
        raise ValueError(f"«{limpio}» está vacío.")
    if tipo == "application/pdf":
        if len(datos) > MAX_UPLOAD_BYTES:
            raise ValueError(f"«{limpio}» pesa más de 50 MB, que es lo máximo por PDF.")
        if not datos.startswith(b"%PDF"):
            raise ValueError(f"«{limpio}» no es un PDF: adentro es otra cosa (¿le cambiaron la extensión?).")
        return limpio, tipo
    if len(datos) > MAX_BYTES_FOTO:
        raise ValueError(f"«{limpio}» pesa más de 15 MB, que es lo máximo por foto: mandala más liviana.")
    return adjuntos.validar(limpio, datos, MAX_BYTES_FOTO)


async def crear_documentos_y_extraer(
    db, archivos: list[tuple[str, str, bytes]], user_id: int
) -> list[FacturacionDocumento]:
    """archivos: [(filename, content_type, file_bytes), ...] -- procesa un
    lote de facturas de una sola carga (uno o varios PDFs o fotos; el tipo ya
    revisado con archivo_de_factura). Las llamadas a Claude
    corren en paralelo (asyncio.gather) porque son independientes entre sí
    y son la parte lenta; los inserts a la base y el logueo de uso de IA
    quedan secuenciales después, sobre la misma sesión -- AsyncSession no
    soporta uso concurrente desde varias corutinas a la vez, así que la
    parte que sí toca la base nunca se paraleliza, solo la llamada a Claude.

    Un PDF que Valentina no puede leer (borroso, no es una factura, error de
    red) NUNCA tira el resto del lote abajo -- esa fila queda con
    extraction_error seteado, para que el usuario la complete a mano en la
    revisión, igual que si fuera la única factura de la carga."""
    cuentas_activas = [c.nombre for c in await listar_cuentas(db)]

    # Mientras Valentina lee, los archivos suben al Drive (almacen: la columna guarda la referencia; si el Drive no
    # anda, los bytes, como siempre): la subida no suma tiempo a la carga.
    resultados, en_la_columna = await asyncio.gather(
        asyncio.gather(
            *[extraer_factura_raw(file_bytes, cuentas_activas, content_type or "application/pdf")
              for _, content_type, file_bytes in archivos],
            return_exceptions=True,
        ),
        almacen.guardar_varios(almacen.FACTURACION, [(filename, file_bytes, content_type or "application/pdf")
                                                     for filename, content_type, file_bytes in archivos]),
    )

    documentos: list[FacturacionDocumento] = []
    for (filename, content_type, file_bytes), resultado, guardado in zip(archivos, resultados, en_la_columna):
        documento = FacturacionDocumento(
            filename=filename,
            content_type=content_type or "application/pdf",
            file_size_bytes=len(file_bytes),
            file_bytes=guardado,
            status=_ESTADO_PENDIENTE,
            uploaded_by_id=user_id,
        )
        db.add(documento)
        if isinstance(resultado, Exception):
            documento.extraction_error = str(resultado)[:500]
        else:
            data, input_tokens, output_tokens = resultado
            # La recomendacion por recurrencia (proveedor que factura
            # siempre a la misma cuenta) viaja dentro de extraction_raw como
            # un campo mas: llega al frontend por el mismo camino que la
            # extraccion y queda guardada con el documento.
            recomendada = await cuenta_recomendada(
                db, (data or {}).get("proveedor_marca"))
            if recomendada:
                data = {**(data or {}), "cuenta_recomendada": recomendada}
            documento.extraction_raw = data
            await registrar_uso_extraccion(db, user_id, input_tokens, output_tokens)
        documentos.append(documento)

    return documentos


def confirmar_documento(db, documento: FacturacionDocumento, tipo: str, payload: dict, user_id: int):
    """tipo: "movimiento" | "canje". payload trae los campos ya editados por
    el usuario en la revisión (ver ConfirmarDocumentoRequest en la ruta),
    cuenta_id incluido -- siempre requerido para un registro nuevo. No
    commitea -- el caller es dueño de la transacción."""
    if documento.status != _ESTADO_PENDIENTE:
        raise ValueError("Este documento ya fue procesado")

    if tipo == "movimiento":
        registro = FacturacionMovimiento(
            tipo=payload["tipo_movimiento"],
            monto=payload["monto"],
            moneda=moneda_valida(payload.get("moneda")),
            concepto=payload["concepto"],
            proveedor_marca=payload.get("proveedor_marca"),
            numero_factura=payload.get("numero_factura"),
            fecha=payload["fecha"],
            cuenta_id=payload["cuenta_id"],
            documento_id=documento.id,
            created_by_id=user_id,
        )
    elif tipo == "canje":
        registro = FacturacionCanje(
            # Sin proveedor, la marca es el concepto (hasta 300) cortado a lo que entra (200); entero queda en la
            # descripción. Antes un concepto largo sin proveedor daba 500.
            marca_proveedor=payload.get("proveedor_marca") or payload["concepto"][:200],
            valor=payload["monto"],
            moneda=moneda_valida(payload.get("moneda")),
            estado=payload.get("estado") or "pendiente",
            vigencia_desde=payload.get("vigencia_desde"),
            vigencia_hasta=payload.get("vigencia_hasta"),
            descripcion=payload.get("concepto"),
            cuenta_id=payload["cuenta_id"],
            documento_id=documento.id,
            created_by_id=user_id,
        )
    else:
        raise ValueError(f"Tipo inválido: {tipo}")

    db.add(registro)
    documento.status = "confirmado"
    return registro


# Lo que Valentina lee de la factura y la persona puede corregir en la revisión
# antes de confirmar (el tipo, lo leyó como «tipo_sugerido»). El concepto no:
# es una descripción libre y cambiarlo no corrige una lectura.
CAMPOS_LEIDOS = ("tipo", "proveedor_marca", "monto", "moneda", "fecha", "numero_factura",
                 "vigencia_desde", "vigencia_hasta")
_MONEDAS = {"$": "UYU", "$U": "UYU", "UYU": "UYU", "PESOS": "UYU",
            "U$S": "USD", "US$": "USD", "U$D": "USD", "USD": "USD", "DOLARES": "USD", "DÓLARES": "USD"}


def _comparable(campo: str, valor):
    """El valor de un campo, como para comparar lo leído con lo confirmado: sin
    espacios de más ni mayúsculas, la moneda por su código y el monto en número. Pura."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if campo == "monto":
        try:
            return round(float(valor), 2)
        except (TypeError, ValueError):
            return None
    if campo == "moneda":
        texto = " ".join(str(valor).split()).upper()
        return _MONEDAS.get(texto, texto)
    if hasattr(valor, "isoformat"):
        return valor.isoformat()[:10]
    texto = " ".join(str(valor).split()).casefold()
    return texto[:10] if campo in ("fecha", "vigencia_desde", "vigencia_hasta") else texto


def moneda_valida(valor) -> str:
    """El código de la moneda con que se guarda una factura: UYU o USD. Vacío es
    UYU (lo de siempre); «$», «U$S», «dólares» y compañía, su código. Cualquier
    otra (EUR, un typo) es ValueError: no se guarda en pesos en silencio. Pura."""
    codigo = _comparable("moneda", valor)
    if codigo is None:
        return "UYU"
    if codigo not in ("UYU", "USD"):
        raise ValueError(f"Moneda inválida: {valor}")
    return codigo


# Numeric(14, 2): hasta 999.999.999.999,99. Uno más grande la base no lo guarda (daba 500).
_MONTO_MAXIMO = 10**12
_ESTADOS_CANJE = ("pendiente", "activo", "cerrado")
# Los textos de la revisión con el largo de su columna (y cómo se llaman en la pantalla).
_TEXTOS = (("concepto", "Concepto", 300), ("proveedor_marca", "Proveedor / marca", 200),
           ("numero_factura", "N° de factura", 100))


def problema_para_confirmar(tipo: str, datos: dict) -> str | None:
    """Por qué no se puede guardar lo que se confirma, en una frase para la persona, o None si se puede.

    El monto va siempre en positivo: si entra o sale plata lo dice el tipo (FacturacionMovimiento). Uno negativo
    se guardaba y el tablero lo sumaba al revés, como «$500» (H-187). Lo que la base no aguanta (un texto más largo
    que su columna, un carácter nulo, un monto de más de 12 cifras, un estado de canje que no existe) se dice acá en
    vez de un 500 (H-190). La moneda y la cuenta las revisa la ruta antes. Pura."""
    monto = datos.get("monto")
    if not isinstance(monto, (int, float)) or not math.isfinite(monto) or round(monto, 2) <= 0:
        if tipo == "movimiento":
            return "El monto tiene que ser mayor a 0. Va sin signo: si entra o sale plata se elige en «Tipo»."
        return "El valor del canje tiene que ser mayor a 0."
    if monto >= _MONTO_MAXIMO:
        return "Ese monto es demasiado grande: revisá los ceros."
    if not (datos.get("concepto") or "").strip():
        return "Falta el concepto."
    for campo, nombre, largo in _TEXTOS:
        valor = datos.get(campo)
        if not valor:
            continue
        if "\x00" in valor:
            return f"«{nombre}» tiene un carácter que no se puede guardar: escribilo de nuevo."
        if len(valor) > largo:
            return f"«{nombre}» admite hasta {largo} caracteres."
    if tipo == "canje":
        if datos.get("estado") not in (None, *_ESTADOS_CANJE):
            return "El estado del canje tiene que ser pendiente, activo o cerrado."
        desde, hasta = datos.get("vigencia_desde"), datos.get("vigencia_hasta")
        if desde and hasta and hasta < desde:
            return "La vigencia termina antes de empezar: revisá las fechas."
    return None


def _como_dato(valor):
    """Para el detalle de la señal: fechas como texto, montos como número. Pura."""
    if hasattr(valor, "isoformat"):
        return valor.isoformat()
    if isinstance(valor, (int, float)) or valor is None:
        return valor
    return str(valor)


def campos_corregidos(extraccion: dict | None, confirmado: dict) -> dict:
    """Los campos que la persona cambió de lo que leyó Valentina antes de
    confirmar: {campo: {"leyo": ..., "quedo": ...}}. Solo los que ella leyó
    (uno que dejó vacío y la persona completó no es una corrección). Vacío si
    no leyó nada. Para su señal «factura_corregida» (app/services/agentes.py). Pura."""
    if not extraccion:
        return {}
    leido = {**extraccion, "tipo": extraccion.get("tipo_sugerido")}
    cambios: dict = {}
    for campo in CAMPOS_LEIDOS:
        antes = _comparable(campo, leido.get(campo))
        if antes is None:
            continue
        despues = _comparable(campo, confirmado.get(campo))
        if antes != despues:
            cambios[campo] = {"leyo": _como_dato(leido.get(campo)), "quedo": _como_dato(confirmado.get(campo))}
    return cambios


# El motivo de una anulación: el largo de su columna.
MAX_MOTIVO = 300


def motivo_valido(motivo: str | None) -> str:
    """El motivo de una anulación, sin espacios de más; ValueError con la frase para la persona si falta, si es
    más largo que la columna o tiene un carácter que la base no guarda. Pura."""
    limpio = " ".join((motivo or "").split())
    if not limpio:
        raise ValueError("Escribí el motivo: queda en el historial junto a quién lo anuló.")
    if "\x00" in limpio:
        raise ValueError("El motivo tiene un carácter que no se puede guardar: escribilo de nuevo.")
    if len(limpio) > MAX_MOTIVO:
        raise ValueError(f"El motivo admite hasta {MAX_MOTIVO} caracteres.")
    return limpio


def anular_movimiento(movimiento: FacturacionMovimiento, motivo: str, user_id: int,
                      ahora: datetime | None = None) -> None:
    """Lo anula: deja de sumar, pero no se borra (sigue en la lista, tachado). El motivo ya validado
    (motivo_valido). ValueError si ya estaba anulado. No commitea ni anota la auditoría: eso lo hace la ruta."""
    if movimiento.anulado_en is not None:
        raise ValueError("Ese movimiento ya está anulado.")
    movimiento.anulado_en = ahora or datetime.now(timezone.utc)
    movimiento.anulado_por_id = user_id
    movimiento.anulado_motivo = motivo


def deshacer_anulacion(movimiento: FacturacionMovimiento) -> dict:
    """Vuelve a sumar. Devuelve cómo estaba anulado (para la auditoría: ahí queda lo de antes). ValueError si no
    estaba anulado. No commitea."""
    if movimiento.anulado_en is None:
        raise ValueError("Ese movimiento no está anulado.")
    antes = {"anulado_en": movimiento.anulado_en.isoformat(), "anulado_por_id": movimiento.anulado_por_id,
             "motivo": movimiento.anulado_motivo}
    movimiento.anulado_en = None
    movimiento.anulado_por_id = None
    movimiento.anulado_motivo = None
    return antes


def crear_gasto_sin_factura(db, datos: dict, user_id: int) -> FacturacionMovimiento:
    """«Cargar un gasto sin factura» (30/12/2026): una salida sin documento, marcada sin_comprobante. Los datos
    ya validados como al confirmar una factura (la ruta usa problema_para_confirmar, moneda_valida y que la
    cuenta esté activa). No commitea."""
    gasto = FacturacionMovimiento(
        tipo="salida",
        monto=datos["monto"],
        moneda=moneda_valida(datos.get("moneda")),
        concepto=" ".join(datos["concepto"].split()),
        proveedor_marca=" ".join((datos.get("proveedor_marca") or "").split()) or None,
        numero_factura=None,
        fecha=datos["fecha"],
        cuenta_id=datos["cuenta_id"],
        documento_id=None,
        sin_comprobante=True,
        created_by_id=user_id,
    )
    db.add(gasto)
    return gasto


def descartar_documento(documento: FacturacionDocumento) -> None:
    if documento.status != _ESTADO_PENDIENTE:
        raise ValueError("Este documento ya fue procesado")
    documento.status = "descartado"


def documento_to_dict(documento: FacturacionDocumento) -> dict:
    return {
        "id": documento.id,
        "filename": documento.filename,
        "status": documento.status,
        "extraccion": documento.extraction_raw,
        "extraction_error": documento.extraction_error,
        "content_type": documento.content_type or "application/pdf",
        "created_at": documento.created_at.isoformat() if documento.created_at else None,
    }


def tipo_para_servir(documento: FacturacionDocumento) -> str:
    """Con qué tipo se devuelve el archivo de una factura: el que se guardó al subirla, si es uno de los que se
    aceptan (PDF o foto); cualquier otro, como bytes sueltos (el navegador no lo abre como página). Pura."""
    tipo = documento.content_type or "application/pdf"
    return tipo if tipo == "application/pdf" or tipo in TIPOS_DE_FOTO else "application/octet-stream"


def _movimiento_to_dict(m: FacturacionMovimiento, nombres: dict | None = None) -> dict:
    """`nombres`: id de usuario -> nombre, para decir quién lo anuló (ver nombres_de_quienes_anularon)."""
    return {
        "id": m.id,
        "tipo": m.tipo,
        "monto": float(m.monto),
        "moneda": m.moneda,
        "concepto": m.concepto,
        "proveedor_marca": m.proveedor_marca,
        "numero_factura": m.numero_factura,
        "fecha": m.fecha.isoformat(),
        "cuenta_id": m.cuenta_id,
        "documento_id": m.documento_id,
        "created_at": m.created_at.isoformat() if m.created_at else None,
        "sin_comprobante": bool(m.sin_comprobante),
        "anulado": m.anulado_en is not None,
        "anulado_en": m.anulado_en.isoformat() if m.anulado_en else None,
        "anulado_por": (nombres or {}).get(m.anulado_por_id) if m.anulado_en else None,
        "anulado_motivo": m.anulado_motivo if m.anulado_en else None,
    }


def movimiento_a_dict(m: FacturacionMovimiento, nombres: dict | None = None) -> dict:
    return _movimiento_to_dict(m, nombres)


async def nombres_de_quienes_anularon(db, movimientos) -> dict:
    """id -> nombre de quienes anularon alguno de estos movimientos, en una sola consulta (ninguna si no hay
    anulados). Sin nombre, el mail."""
    ids = {m.anulado_por_id for m in movimientos if m.anulado_en is not None and m.anulado_por_id}
    if not ids:
        return {}
    filas = (await db.execute(select(User.id, User.full_name, User.email).where(User.id.in_(ids)))).all()
    return {uid: (nombre or email) for uid, nombre, email in filas}


_SIN_CUENTA_LABEL = "Sin cuenta"
# Lo que suma: los anulados siguen en la lista, pero no cuentan en ninguna torta ni total (0136).
_VIGENTE = FacturacionMovimiento.anulado_en.is_(None)


async def obtener_dashboard(
    db, limit: int = 50, offset: int = 0,
    presupuesto_cuenta_id: int | None = None,
    canjes_cuenta_id: int | None = None,
) -> dict:
    """Presupuesto y canjes se filtran cada uno por SU propia cuenta (dos
    selectores independientes en el dashboard -- ver plan) y default a la
    primera cuenta activa si no se pasa ninguna. La torta general nunca
    filtra: siempre muestra el total de TODAS las cuentas, desglosado una
    por una (incluye cuentas ya desactivadas si tienen historial, para no
    hacer desaparecer plata vieja del total solo porque la cuenta se
    desactivó -- ver FacturacionCuenta). Los movimientos anulados (0136) no
    suman en ningún total, pero siguen en la lista de movimientos, tachados.

    Simplificación conocida: los totales suman `monto`/`valor` de todas las
    filas sin distinguir moneda (UYU/USD mezclados como si fueran el mismo
    número) -- cada movimiento individual sí guarda su moneda real, pero el
    agregado para las tortas asume que la inmensa mayoría es UYU (default de
    la extracción). Separar por moneda o convertir a un tipo de cambio queda
    para cuando haga falta de verdad, no antes."""
    cuentas_activas = await listar_cuentas(db, incluir_inactivas=False)
    cuentas_dict = [{"id": c.id, "nombre": c.nombre} for c in cuentas_activas]

    if presupuesto_cuenta_id is None and cuentas_activas:
        presupuesto_cuenta_id = cuentas_activas[0].id
    if canjes_cuenta_id is None and cuentas_activas:
        canjes_cuenta_id = cuentas_activas[0].id

    # ── Presupuesto (una cuenta a la vez) ───────────────────────────────
    if presupuesto_cuenta_id is not None:
        entradas_total = (await db.execute(
            select(func.coalesce(func.sum(FacturacionMovimiento.monto), 0))
            .where(FacturacionMovimiento.tipo == "entrada", FacturacionMovimiento.cuenta_id == presupuesto_cuenta_id,
                   _VIGENTE)
        )).scalar_one()
        salidas_total = (await db.execute(
            select(func.coalesce(func.sum(FacturacionMovimiento.monto), 0))
            .where(FacturacionMovimiento.tipo == "salida", FacturacionMovimiento.cuenta_id == presupuesto_cuenta_id,
                   _VIGENTE)
        )).scalar_one()
        movimientos_total = (await db.execute(
            select(func.count()).select_from(FacturacionMovimiento)
            .where(FacturacionMovimiento.cuenta_id == presupuesto_cuenta_id)
        )).scalar_one()
        movimientos_rows = (await db.execute(
            select(FacturacionMovimiento)
            .where(FacturacionMovimiento.cuenta_id == presupuesto_cuenta_id)
            .order_by(FacturacionMovimiento.fecha.desc(), FacturacionMovimiento.id.desc())
            .limit(limit).offset(offset)
        )).scalars().all()
    else:
        entradas_total = salidas_total = 0
        movimientos_total = 0
        movimientos_rows = []

    entradas_total = float(entradas_total)
    salidas_total = float(salidas_total)
    nombres = await nombres_de_quienes_anularon(db, movimientos_rows)

    # ── Canjes (una cuenta a la vez, por estado) ────────────────────────
    if canjes_cuenta_id is not None:
        canjes_rows = (await db.execute(
            select(FacturacionCanje.estado, func.coalesce(func.sum(FacturacionCanje.valor), 0))
            .where(FacturacionCanje.cuenta_id == canjes_cuenta_id)
            .group_by(FacturacionCanje.estado)
        )).all()
    else:
        canjes_rows = []
    canjes_por_estado = {estado: float(total) for estado, total in canjes_rows}

    # ── General: todas las cuentas juntas, sin filtrar ──────────────────
    todas_las_cuentas = await listar_cuentas(db, incluir_inactivas=True)
    nombre_por_cuenta = {c.id: c.nombre for c in todas_las_cuentas}

    entradas_por_cuenta_rows = (await db.execute(
        select(FacturacionMovimiento.cuenta_id, func.sum(FacturacionMovimiento.monto))
        .where(FacturacionMovimiento.tipo == "entrada", _VIGENTE)
        .group_by(FacturacionMovimiento.cuenta_id)
    )).all()
    salidas_por_cuenta_rows = (await db.execute(
        select(FacturacionMovimiento.cuenta_id, func.sum(FacturacionMovimiento.monto))
        .where(FacturacionMovimiento.tipo == "salida", _VIGENTE)
        .group_by(FacturacionMovimiento.cuenta_id)
    )).all()
    canjes_valor_por_cuenta_rows = (await db.execute(
        select(FacturacionCanje.cuenta_id, func.sum(FacturacionCanje.valor))
        .group_by(FacturacionCanje.cuenta_id)
    )).all()

    entradas_por_cuenta = {cid: float(m) for cid, m in entradas_por_cuenta_rows}
    salidas_por_cuenta = {cid: float(m) for cid, m in salidas_por_cuenta_rows}
    canjes_valor_por_cuenta = {cid: float(m) for cid, m in canjes_valor_por_cuenta_rows}

    ids_con_movimiento = set(entradas_por_cuenta) | set(salidas_por_cuenta) | set(canjes_valor_por_cuenta)
    por_cuenta = []
    total_general = 0.0
    for cid in ids_con_movimiento:
        monto = (
            entradas_por_cuenta.get(cid, 0.0) - salidas_por_cuenta.get(cid, 0.0)
            + canjes_valor_por_cuenta.get(cid, 0.0)
        )
        total_general += monto
        por_cuenta.append({
            "cuenta_id": cid,
            "cuenta": nombre_por_cuenta.get(cid, _SIN_CUENTA_LABEL) if cid is not None else _SIN_CUENTA_LABEL,
            "monto": monto,
        })
    por_cuenta.sort(key=lambda x: x["monto"], reverse=True)

    return {
        "cuentas": cuentas_dict,
        "presupuesto": {
            "cuenta_id": presupuesto_cuenta_id,
            "entradas_total": entradas_total,
            "salidas_total": salidas_total,
            "saldo": entradas_total - salidas_total,
            # Con los anulados (tachados en la lista); los totales de arriba, sin ellos.
            "movimientos": [_movimiento_to_dict(m, nombres) for m in movimientos_rows],
            "movimientos_total": movimientos_total,
        },
        "canjes": {
            "cuenta_id": canjes_cuenta_id,
            "total_valor": sum(canjes_por_estado.values()),
            "por_estado": canjes_por_estado,
        },
        "general": {
            "total": total_general,
            "por_cuenta": por_cuenta,
        },
    }


_QUERY_LIMIT = 20  # tope de filas devueltas a Valentina por consulta -- el chat responde
# en prosa, no necesita (ni le conviene, por tokens) una lista larga; el total
# agregado sí se calcula sobre TODAS las filas que matchean, no solo las que se listan.


async def buscar_movimientos_filtrados(
    db, proveedor: str | None = None, desde: str | None = None, hasta: str | None = None,
    tipo: str | None = None, cuenta_id: int | None = None,
) -> dict:
    """Consulta de solo lectura para el chat de Finanzas (ver chat_finanzas.py) --
    nunca escribe nada. proveedor: substring, sin distinguir mayúsculas.
    desde/hasta: fechas YYYY-MM-DD, inclusive. tipo: "entrada" | "salida".
    Los anulados no cuentan ni se listan: no suman al presupuesto (0136)."""
    filtros = [_VIGENTE]
    if proveedor:
        filtros.append(FacturacionMovimiento.proveedor_marca.ilike(f"%{proveedor}%"))
    if desde:
        filtros.append(FacturacionMovimiento.fecha >= desde)
    if hasta:
        filtros.append(FacturacionMovimiento.fecha <= hasta)
    if tipo in ("entrada", "salida"):
        filtros.append(FacturacionMovimiento.tipo == tipo)
    if cuenta_id is not None:
        filtros.append(FacturacionMovimiento.cuenta_id == cuenta_id)

    total_row = (await db.execute(
        select(func.count(), func.coalesce(func.sum(FacturacionMovimiento.monto), 0)).where(*filtros)
    )).one()
    cantidad, total_monto = total_row

    rows = (await db.execute(
        select(FacturacionMovimiento).where(*filtros)
        .order_by(FacturacionMovimiento.fecha.desc(), FacturacionMovimiento.id.desc())
        .limit(_QUERY_LIMIT)
    )).scalars().all()

    return {
        "cantidad_total": cantidad,
        "monto_total": float(total_monto),
        "movimientos": [_movimiento_to_dict(m) for m in rows],
        "mostrando": f"los {len(rows)} más recientes de {cantidad}" if cantidad > len(rows) else "todos",
    }


def _canje_to_dict(c: FacturacionCanje) -> dict:
    return {
        "id": c.id,
        "marca_proveedor": c.marca_proveedor,
        "valor": float(c.valor),
        "moneda": c.moneda,
        "estado": c.estado,
        "vigencia_desde": c.vigencia_desde.isoformat() if c.vigencia_desde else None,
        "vigencia_hasta": c.vigencia_hasta.isoformat() if c.vigencia_hasta else None,
        "descripcion": c.descripcion,
        "cuenta_id": c.cuenta_id,
    }


async def buscar_canjes_filtrados(db, estado: str | None = None, cuenta_id: int | None = None) -> dict:
    """Ídem buscar_movimientos_filtrados pero sobre FacturacionCanje -- solo
    lectura, para el chat de Finanzas."""
    filtros = []
    if estado in ("pendiente", "activo", "cerrado"):
        filtros.append(FacturacionCanje.estado == estado)
    if cuenta_id is not None:
        filtros.append(FacturacionCanje.cuenta_id == cuenta_id)

    total_row = (await db.execute(
        select(func.count(), func.coalesce(func.sum(FacturacionCanje.valor), 0)).where(*filtros)
    )).one()
    cantidad, total_valor = total_row

    rows = (await db.execute(
        select(FacturacionCanje).where(*filtros)
        .order_by(FacturacionCanje.created_at.desc())
        .limit(_QUERY_LIMIT)
    )).scalars().all()

    return {
        "cantidad_total": cantidad,
        "valor_total": float(total_valor),
        "canjes": [_canje_to_dict(c) for c in rows],
        "mostrando": f"los {len(rows)} más recientes de {cantidad}" if cantidad > len(rows) else "todos",
    }
