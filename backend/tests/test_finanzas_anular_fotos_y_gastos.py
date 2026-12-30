"""Finanzas: anular un movimiento, facturas en foto y gastos sin factura (lo que aprobó Ivan el 30/12/2026).

1. Anular: quien administra Finanzas (facturacion.manage) anula un movimiento confirmado con un motivo
   obligatorio. No se borra: sigue en la lista («Anulado por X el día Y: motivo»), deja de sumar al presupuesto y
   queda en audit_logs. Se puede deshacer.
2. Facturas en foto: JPG, PNG o WEBP (HEIC no: Pillow no lo abre sin instalar nada), con el mismo control de tipo y
   contenido que los adjuntos, hasta 15 MB. Valentina la lee con el mismo flujo que el PDF (una lectura por
   factura), mandando la imagen: enderezada y achicada si hace falta.
3. Cargar un gasto sin factura: cuenta, monto, moneda, fecha, proveedor y concepto, con las mismas validaciones
   que al confirmar una factura; queda «sin comprobante».

Lo puro, la IA simulada (tests/ia_simulada.py) y las rutas con una base de mentira van siempre; las de punta a
punta contra Postgres (TEST_DATABASE_URL), al final, se saltean sin esa variable.
"""
from __future__ import annotations

import asyncio
import base64
import importlib.util
import io
import os
import struct
import zlib
from datetime import date, datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from starlette.requests import Request

import ia_simulada as sim
from app.api.routes import facturacion as rutas
from app.core.config import settings
from app.models.facturacion_movimiento import FacturacionMovimiento
from app.services.facturacion import documentos, extraccion

RAIZ = Path(__file__).resolve().parents[2]
URL = os.environ.get("TEST_DATABASE_URL")


def _foto(ancho=800, alto=1100, formato="JPEG", modo="RGB", orientacion=None) -> bytes:
    from PIL import Image

    img = Image.new(modo, (ancho, alto), "white" if modo == "RGB" else (255, 255, 255, 0))
    buffer = io.BytesIO()
    if orientacion:
        exif = Image.Exif()
        exif[0x0112] = orientacion
        img.save(buffer, formato, exif=exif.tobytes())
    else:
        img.save(buffer, formato)
    return buffer.getvalue()


def _png_que_dice_medir(ancho: int, alto: int) -> bytes:
    """Un PNG chico cuyo encabezado dice medir ancho x alto (como una «bomba»): sin armar la imagen entera."""
    def bloque(tipo: bytes, datos: bytes) -> bytes:
        return struct.pack(">I", len(datos)) + tipo + datos + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", ancho, alto, 8, 2, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + bloque(b"IHDR", ihdr) + bloque(b"IDAT", zlib.compress(b"\x00")) + bloque(b"IEND", b"")


def _llamar(corrutina):
    try:
        return asyncio.run(corrutina)
    except HTTPException as e:
        return e


# ── 2. Qué se puede subir como factura (puro) ─────────────────────────────────

@pytest.mark.parametrize("nombre, datos, tipo", [
    ("Factura 12.PDF", b"%PDF-1.7\n...", "application/pdf"),
    ("IMG_2041.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * 50, "image/jpeg"),
    ("scan.jpeg", b"\xff\xd8\xff\xe1" + b"\x00" * 50, "image/jpeg"),
    ("captura.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * 50, "image/png"),
    ("foto.webp", b"RIFF\x00\x00\x00\x00WEBPVP8 " + b"\x00" * 50, "image/webp"),
])
def test_se_acepta_un_pdf_o_una_foto(nombre, datos, tipo):
    assert documentos.archivo_de_factura(nombre, datos) == (nombre, tipo)


@pytest.mark.parametrize("nombre, datos, dice", [
    ("IMG_0001.HEIC", b"\x00\x00\x00\x18ftypheic", "es una foto HEIC (la del iPhone) y todavía no se puede leer"),
    ("gastos.xlsx", b"PK\x03\x04", "no es un PDF o una foto (JPG, PNG o WEBP)"),
    ("factura", b"%PDF-1.7", "no es un PDF o una foto"),
    ("virus.jpg", b"MZ\x90\x00" + b"\x00" * 50, "dice ser una imagen JPG pero adentro es otra cosa"),
    ("pagina.pdf", b"<html><script>", "no es un PDF: adentro es otra cosa"),
    ("vacia.png", b"", "está vacío"),
])
def test_lo_que_no_es_una_factura_dice_por_que(nombre, datos, dice):
    with pytest.raises(ValueError) as e:
        documentos.archivo_de_factura(nombre, datos)
    assert dice in str(e.value)


def test_una_foto_de_hasta_15_mb_pasa_y_una_mas_pesada_no():
    tope = documentos.MAX_BYTES_FOTO
    assert tope == 15 * 1024 * 1024
    justa = b"\xff\xd8\xff\xe0" + b"\x00" * (tope - 4)
    assert documentos.archivo_de_factura("foto.jpg", justa)[1] == "image/jpeg"
    with pytest.raises(ValueError) as e:
        documentos.archivo_de_factura("foto.jpg", justa + b"\x00")
    assert "pesa más de 15 MB, que es lo máximo por foto" in str(e.value)


def test_el_nombre_queda_sin_carpeta():
    assert documentos.archivo_de_factura("C:\\fotos\\factura.jpg", b"\xff\xd8\xff\xe0")[0] == "factura.jpg"


def test_el_archivo_se_sirve_con_el_tipo_guardado_y_nada_raro():
    def doc(tipo):
        return SimpleNamespace(content_type=tipo)
    assert documentos.tipo_para_servir(doc("image/jpeg")) == "image/jpeg"
    assert documentos.tipo_para_servir(doc("application/pdf")) == "application/pdf"
    assert documentos.tipo_para_servir(doc(None)) == "application/pdf"
    assert documentos.tipo_para_servir(doc("text/html")) == "application/octet-stream"


# ── 2. La foto como va a Valentina (puro, con Pillow) ─────────────────────────

def test_una_foto_que_ya_sirve_va_tal_cual():
    jpg = _foto()
    assert extraccion.preparar_foto(jpg) == (jpg, "image/jpeg")
    png = _foto(formato="PNG", modo="RGBA")
    assert extraccion.preparar_foto(png) == (png, "image/png")


def test_una_foto_grande_se_achica_a_lo_que_ve_el_modelo():
    from PIL import Image

    datos, tipo = extraccion.preparar_foto(_foto(4000, 3000))
    assert tipo == "image/jpeg"
    assert Image.open(io.BytesIO(datos)).size == (2576, 1932)
    assert len(datos) <= extraccion.MAX_BYTES_FOTO_IA


def test_una_foto_girada_llega_derecha():
    from PIL import Image

    # Orientación 6: el teléfono la guardó acostada (1100 x 800) y la muestra parada.
    datos, tipo = extraccion.preparar_foto(_foto(1100, 800, orientacion=6))
    assert tipo == "image/jpeg" and Image.open(io.BytesIO(datos)).size == (800, 1100)


def test_lo_que_no_se_puede_abrir_o_es_enorme_no_va():
    with pytest.raises(ValueError, match="no se pudo abrir la foto"):
        extraccion.preparar_foto(b"\xff\xd8\xff\xe0 no es un jpeg de verdad")
    with pytest.raises(ValueError, match="demasiado grande"):
        extraccion.preparar_foto(_png_que_dice_medir(9000, 9000))


def test_el_bloque_es_document_para_el_pdf_e_image_para_la_foto():
    pdf = extraccion.bloque_del_archivo(b"%PDF-1", "application/pdf")
    assert pdf["type"] == "document" and pdf["source"]["media_type"] == "application/pdf"
    foto = extraccion.bloque_del_archivo(b"\xff\xd8\xff", "image/jpeg")
    assert foto == {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                "data": base64.standard_b64encode(b"\xff\xd8\xff").decode()}}


# ── 2. Valentina lee la foto (la API simulada, con la forma real) ─────────────

LEIDO = {"tipo_sugerido": "movimiento", "proveedor_marca": "Imprenta Sur", "concepto": "Volantes de Navidad",
         "monto": 4500, "moneda": "$", "fecha": "2026-12-28", "numero_factura": "A 1203", "confianza": "media",
         "notas": "La foto viene un poco torcida"}


def _respuesta_leida(leido=None) -> dict:
    return sim.mensaje([sim.herramienta("registrar_extraccion_factura", leido or LEIDO)], "tool_use",
                       entrada=2_100, salida=160)


@pytest.fixture
def api(monkeypatch):
    grabada = sim.ApiGrabada([_respuesta_leida()])
    monkeypatch.setattr(settings, "ANTHROPIC_API_KEY", "sk-ant-simulada-no-es-una-clave")
    monkeypatch.setattr(extraccion, "_cliente", grabada.cliente)
    return grabada


def test_valentina_lee_la_foto_con_el_mismo_pedido_que_el_pdf(api):
    jpg = _foto()
    leido, entrada, salida = asyncio.run(extraccion.extraer_factura_raw(jpg, ["Marketing"], "image/jpeg"))
    assert leido == LEIDO and (entrada, salida) == (2_100, 160)
    assert len(api.pedidos) == 1  # una sola lectura por factura, como el PDF
    pedido = api.pedidos[0]
    assert pedido["model"] == settings.MODELO_IA
    assert pedido["tool_choice"] == {"type": "tool", "name": "registrar_extraccion_factura"}
    contenido = pedido["messages"][0]["content"]
    assert contenido[0]["type"] == "image" and contenido[0]["source"]["media_type"] == "image/jpeg"
    assert base64.standard_b64decode(contenido[0]["source"]["data"]) == jpg
    assert "foto" in contenido[1]["text"]
    assert "en PDF o en una foto" in pedido["system"]


def test_el_pdf_sigue_yendo_como_document(api):
    asyncio.run(extraccion.extraer_factura_raw(b"%PDF-1.7 factura", []))
    contenido = api.pedidos[0]["messages"][0]["content"]
    assert contenido[0]["type"] == "document" and contenido[0]["source"]["media_type"] == "application/pdf"


def test_una_foto_grande_va_achicada_y_en_jpeg(api):
    asyncio.run(extraccion.extraer_factura_raw(_foto(5000, 3000, formato="PNG"), [], "image/png"))
    fuente = api.pedidos[0]["messages"][0]["content"][0]["source"]
    assert fuente["media_type"] == "image/jpeg"


def test_una_foto_que_no_se_abre_no_gasta_una_lectura(api):
    with pytest.raises(RuntimeError, match="Valentina no pudo leer la foto"):
        asyncio.run(extraccion.extraer_factura_raw(b"\xff\xd8\xff\xe0 rota", [], "image/jpeg"))
    assert api.pedidos == []


class _BaseDeLaCarga:
    """Lo justo para crear_documentos_y_extraer: las cuentas (execute), guardar (add) y el uso de IA."""

    def __init__(self):
        self.agregados = []

    async def execute(self, _stmt):
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: []), all=lambda: [])

    def add(self, objeto):
        self.agregados.append(objeto)


def test_la_carga_guarda_la_foto_tal_cual_con_su_tipo_y_lo_que_leyo(api):
    jpg = _foto()
    db = _BaseDeLaCarga()
    [doc] = asyncio.run(documentos.crear_documentos_y_extraer(db, [("factura.jpg", "image/jpeg", jpg)], 7))
    assert (doc.filename, doc.content_type, doc.file_bytes, doc.file_size_bytes) == \
        ("factura.jpg", "image/jpeg", jpg, len(jpg))
    assert doc.extraction_raw["proveedor_marca"] == "Imprenta Sur" and doc.extraction_error is None
    usos = [o for o in db.agregados if type(o).__name__ == "AIUsageLog"]
    assert len(usos) == 1 and usos[0].feature == "facturacion_extraccion" and usos[0].input_tokens == 2_100


def test_si_la_foto_no_se_lee_queda_para_completar_a_mano(api):
    db = _BaseDeLaCarga()
    [doc] = asyncio.run(documentos.crear_documentos_y_extraer(db, [("rota.jpg", "image/jpeg", b"\xff\xd8\xff\xe0")], 7))
    assert doc.extraction_raw is None and "Valentina no pudo leer la foto" in doc.extraction_error
    assert api.pedidos == []


# ── 1. Anular y deshacer (puro) ───────────────────────────────────────────────

def _movimiento(**cambios) -> FacturacionMovimiento:
    datos = dict(id=5, tipo="salida", monto=1500, moneda="UYU", concepto="Pauta", proveedor_marca="Diario",
                 numero_factura=None, fecha=date(2026, 12, 20), cuenta_id=1, documento_id=9, created_at=None,
                 sin_comprobante=False, anulado_en=None, anulado_por_id=None, anulado_motivo=None)
    datos.update(cambios)
    return FacturacionMovimiento(**datos)


@pytest.mark.parametrize("motivo, frase", [
    ("", "Escribí el motivo"), ("   \n ", "Escribí el motivo"), (None, "Escribí el motivo"),
    ("x" * 301, "El motivo admite hasta 300 caracteres."),
    ("Duplicada\x00", "tiene un carácter que no se puede guardar"),
])
def test_sin_motivo_no_se_anula(motivo, frase):
    with pytest.raises(ValueError) as e:
        documentos.motivo_valido(motivo)
    assert frase in str(e.value)


def test_el_motivo_queda_sin_espacios_de_mas():
    assert documentos.motivo_valido("  Factura   duplicada \n") == "Factura duplicada"
    assert documentos.motivo_valido("x" * 300) == "x" * 300


def test_anular_y_deshacer_cambian_solo_lo_de_la_anulacion():
    m = _movimiento()
    ahora = datetime(2026, 12, 30, 15, 0, tzinfo=timezone.utc)
    documentos.anular_movimiento(m, "Factura duplicada", 3, ahora)
    assert (m.anulado_en, m.anulado_por_id, m.anulado_motivo) == (ahora, 3, "Factura duplicada")
    assert (m.monto, m.tipo, m.cuenta_id) == (1500, "salida", 1)  # lo demás, como estaba
    with pytest.raises(ValueError, match="ya está anulado"):
        documentos.anular_movimiento(m, "otra vez", 4)
    antes = documentos.deshacer_anulacion(m)
    assert antes == {"anulado_en": ahora.isoformat(), "anulado_por_id": 3, "motivo": "Factura duplicada"}
    assert (m.anulado_en, m.anulado_por_id, m.anulado_motivo) == (None, None, None)
    with pytest.raises(ValueError, match="no está anulado"):
        documentos.deshacer_anulacion(m)


def test_la_fila_dice_quien_lo_anulo_y_por_que():
    ahora = datetime(2026, 12, 30, 15, 0, tzinfo=timezone.utc)
    m = _movimiento(anulado_en=ahora, anulado_por_id=3, anulado_motivo="Duplicada")
    fila = documentos.movimiento_a_dict(m, {3: "Emi Perdomo"})
    assert (fila["anulado"], fila["anulado_por"], fila["anulado_motivo"]) == (True, "Emi Perdomo", "Duplicada")
    assert fila["anulado_en"] == ahora.isoformat() and fila["sin_comprobante"] is False
    vigente = documentos.movimiento_a_dict(_movimiento())
    assert (vigente["anulado"], vigente["anulado_por"], vigente["anulado_en"]) == (False, None, None)


# ── 1 y 3. Las rutas, con una base de mentira ─────────────────────────────────

ADMIN = SimpleNamespace(id=3, full_name="Emi Perdomo", email="emi@prueba.uy", is_superuser=False,
                        permissions=["facturacion.manage"])
CARGA = SimpleNamespace(id=7, full_name="", email="carga@prueba.uy", is_superuser=False,
                        permissions=["facturacion.upload"])


def _request() -> Request:
    return Request({"type": "http", "method": "POST", "path": "/", "headers": [], "client": ("10.0.0.1", 1234)})


class _Base:
    def __init__(self, movimiento=None, cuentas=()):
        self.movimiento = movimiento
        self.cuentas = {c.id: c for c in cuentas}
        self.agregados = []
        self.commits = 0
        self.gets = []

    async def get(self, modelo, id_, **kw):
        self.gets.append((modelo.__name__, id_, kw))
        if modelo is FacturacionMovimiento:
            return self.movimiento if self.movimiento is not None and self.movimiento.id == id_ else None
        return self.cuentas.get(id_)

    def add(self, objeto):
        self.agregados.append(objeto)

    async def flush(self):
        for o in self.agregados:
            if isinstance(o, FacturacionMovimiento) and o.id is None:
                o.id = 77

    async def commit(self):
        self.commits += 1

    async def refresh(self, _o):
        pass


def _auditoria(db):
    return [o for o in db.agregados if type(o).__name__ == "AuditLog"]


def test_anular_por_la_ruta_traba_la_fila_y_queda_en_la_auditoria():
    m = _movimiento()
    db = _Base(m)
    r = _llamar(rutas.anular_movimiento(_request(), 5, rutas.AnularMovimientoRequest(motivo=" Duplicada "),
                                        current_user=ADMIN, db=db))
    assert r["anulado"] is True and r["anulado_por"] == "Emi Perdomo" and r["anulado_motivo"] == "Duplicada"
    assert db.gets == [("FacturacionMovimiento", 5, {"with_for_update": True})] and db.commits == 1
    [log] = _auditoria(db)
    assert (log.action, log.resource, log.resource_id, log.user_id, log.ip_address) == \
        ("facturacion.anular", "facturacion_movimiento", "5", 3, "10.0.0.1")
    assert log.details["motivo"] == "Duplicada" and log.details["monto"] == 1500.0

    # Otra vez: 409 y no se guarda nada más.
    r = _llamar(rutas.anular_movimiento(_request(), 5, rutas.AnularMovimientoRequest(motivo="otra"),
                                        current_user=ADMIN, db=db))
    assert r.status_code == 409 and r.detail == "Ese movimiento ya está anulado." and db.commits == 1


def test_sin_motivo_la_ruta_no_toca_nada():
    m = _movimiento()
    db = _Base(m)
    r = _llamar(rutas.anular_movimiento(_request(), 5, rutas.AnularMovimientoRequest(motivo="  "),
                                        current_user=ADMIN, db=db))
    assert r.status_code == 422 and r.detail.startswith("Escribí el motivo")
    assert m.anulado_en is None and db.commits == 0 and db.agregados == []


def test_deshacer_por_la_ruta_y_un_id_que_no_existe():
    ahora = datetime(2026, 12, 30, 15, 0, tzinfo=timezone.utc)
    m = _movimiento(anulado_en=ahora, anulado_por_id=3, anulado_motivo="Duplicada")
    db = _Base(m)
    r = _llamar(rutas.deshacer_anulacion(_request(), 5, current_user=ADMIN, db=db))
    assert r["anulado"] is False and m.anulado_en is None and db.commits == 1
    [log] = _auditoria(db)
    assert log.action == "facturacion.deshacer_anulacion" and log.details["motivo"] == "Duplicada"
    assert log.details["anulado_por_id"] == 3
    r = _llamar(rutas.deshacer_anulacion(_request(), 5, current_user=ADMIN, db=db))
    assert r.status_code == 409 and r.detail == "Ese movimiento no está anulado."
    assert _llamar(rutas.deshacer_anulacion(_request(), 6, current_user=ADMIN, db=db)).status_code == 404
    # Un id más grande que un integer de Postgres: 404 sin preguntarle a la base (H-190).
    antes = len(db.gets)
    assert _llamar(rutas.anular_movimiento(_request(), 2**31, rutas.AnularMovimientoRequest(motivo="x"),
                                           current_user=ADMIN, db=db)).status_code == 404
    assert len(db.gets) == antes


GASTO = {"cuenta_id": 1, "monto": 1234.5, "moneda": "UYU", "fecha": date(2026, 12, 30),
         "proveedor_marca": "  Imprenta   Sur ", "concepto": " Volantes "}


def _cargar(db, **cambios):
    pedido = rutas.GastoSinFacturaRequest(**{**GASTO, **cambios})
    # La ruta tiene el límite de pedidos (slowapi): se llama a la función de adentro.
    return _llamar(rutas.cargar_gasto_sin_factura.__wrapped__(_request(), pedido, current_user=CARGA, db=db))


def test_un_gasto_sin_factura_queda_sin_comprobante_y_en_la_auditoria():
    db = _Base(cuentas=[SimpleNamespace(id=1, nombre="Marketing", activa=True)])
    r = _cargar(db, moneda="U$S")
    assert (r["id"], r["tipo"], r["monto"], r["moneda"], r["sin_comprobante"], r["documento_id"]) == \
        (77, "salida", 1234.5, "USD", True, None)
    assert (r["proveedor_marca"], r["concepto"], r["numero_factura"]) == ("Imprenta Sur", "Volantes", None)
    assert db.commits == 1
    [log] = _auditoria(db)
    assert (log.action, log.resource_id, log.user_id) == ("facturacion.gasto_sin_factura", "77", 7)
    assert log.details["monto"] == 1234.5 and log.details["fecha"] == "2026-12-30"


@pytest.mark.parametrize("cambios, codigo, frase", [
    ({"monto": 0}, 422, "El monto tiene que ser mayor a 0"),
    ({"monto": -50}, 422, "El monto tiene que ser mayor a 0"),
    ({"monto": 10**12}, 422, "Ese monto es demasiado grande"),
    ({"moneda": "EUR"}, 422, "La moneda tiene que ser UYU (pesos) o USD (dólares)"),
    ({"concepto": "   "}, 422, "Falta el concepto."),
    ({"proveedor_marca": "x" * 201}, 422, "«Proveedor / marca» admite hasta 200 caracteres."),
    ({"cuenta_id": 2}, 422, "Esa cuenta está desactivada: elegí una cuenta activa"),
    ({"cuenta_id": 9}, 404, "No se encontró esa cuenta"),
])
def test_el_gasto_tiene_las_mismas_validaciones_que_una_factura(cambios, codigo, frase):
    db = _Base(cuentas=[SimpleNamespace(id=1, nombre="Marketing", activa=True),
                        SimpleNamespace(id=2, nombre="Vieja", activa=False)])
    r = _cargar(db, **cambios)
    assert isinstance(r, HTTPException) and r.status_code == codigo and r.detail.startswith(frase)
    assert db.agregados == [] and db.commits == 0


def test_los_permisos_de_cada_cosa():
    from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES

    def permiso_de(ruta, metodo="POST"):
        for r in rutas.router.routes:
            if r.path == ruta and metodo in r.methods:
                return [d.call.__closure__ for d in r.dependant.dependencies]
        raise AssertionError(ruta)

    textos = {
        "/facturacion/movimientos/{movimiento_id}/anular": "facturacion.manage",
        "/facturacion/movimientos/{movimiento_id}/deshacer-anulacion": "facturacion.manage",
        "/facturacion/movimientos": "facturacion.upload",
    }
    for ruta, permiso in textos.items():
        celdas = [c.cell_contents for clausura in permiso_de(ruta) if clausura for c in clausura]
        assert permiso in celdas, (ruta, celdas)
    # Anular es del que ya administra Finanzas (Cuentas): sin permiso nuevo, y el rol Admin lo trae.
    assert "anular un movimiento" in ALL_PERMISSIONS["facturacion.manage"]
    assert "foto" in ALL_PERMISSIONS["facturacion.upload"] and "gasto sin factura" in ALL_PERMISSIONS["facturacion.upload"]
    admin = next(r for r in DEFAULT_ROLES if r["name"] == "Admin")
    assert "facturacion.manage" in admin["permissions"]


# ── La migración 0136 ─────────────────────────────────────────────────────────

def test_la_migracion_0136_suma_las_cuatro_columnas_y_las_saca():
    ruta = RAIZ / "backend" / "migrations" / "versions" / "0136_finanzas_anular_y_sin_comprobante.py"
    spec = importlib.util.spec_from_file_location("migracion_0136", ruta)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    assert (m.revision, m.down_revision) == ("0136", "0135")
    fuente = ruta.read_text(encoding="utf-8")
    abajo = fuente.split("def downgrade")[1]
    for c in ("anulado_en", "anulado_por_id", "anulado_motivo", "sin_comprobante"):
        assert f'"facturacion_movimientos", sa.Column(' in fuente and f'"{c}"' in fuente, c
        assert f'op.drop_column("facturacion_movimientos", "{c}")' in abajo, c
    columnas = FacturacionMovimiento.__table__.columns
    assert columnas["anulado_motivo"].type.length == 300 and columnas["anulado_en"].nullable
    assert not columnas["sin_comprobante"].nullable


# ── De punta a punta, con una base de verdad ──────────────────────────────────

def _escenario(d):
    """Una cuenta propia de la prueba (con sufijo: la base puede tener otras)."""
    from app.models.facturacion_cuenta import FacturacionCuenta

    async def crear(nombre, activa=True):
        async with d.Sesion() as s:
            c = FacturacionCuenta(nombre=f"{nombre} {d.sufijo}", activa=activa)
            s.add(c)
            await s.commit()
            return c
    return crear


async def _dashboard(cliente, cuenta_id) -> dict:
    r = await cliente.get("/facturacion/dashboard", params={"presupuesto_cuenta_id": cuenta_id})
    assert r.status_code == 200, r.text
    return r.json()


def _de_la_cuenta(tablero, cuenta_id):
    return next((c["monto"] for c in tablero["general"]["por_cuenta"] if c["cuenta_id"] == cuenta_id), None)


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_con_la_base_anular_con_y_sin_permiso_deja_de_sumar_y_se_deshace():
    from sqlalchemy import select
    from test_tablero_agencia_api import Cliente, _persona, correr

    from app.models.audit_log import AuditLog

    async def prueba(d):
        cuenta = await _escenario(d)("Cuenta anular")
        async with d.Sesion() as s:
            movs = [FacturacionMovimiento(tipo=t, monto=m, moneda="UYU", concepto=c, fecha=date(2026, 12, 20),
                                          cuenta_id=cuenta.id)
                    for t, m, c in (("entrada", 10000, "Presupuesto"), ("salida", 1500, "Pauta"),
                                    ("salida", 500, "Volantes"))]
            s.add_all(movs)
            await s.commit()
        pauta = movs[1]
        admin = await _persona(d, "Admin Finanzas", permisos=("facturacion.view", "facturacion.upload",
                                                               "facturacion.manage"))
        carga = await _persona(d, "Carga Finanzas", permisos=("facturacion.view", "facturacion.upload"))
        a, c = Cliente(d.http, admin), Cliente(d.http, carga)

        antes = await _dashboard(c, cuenta.id)
        assert (antes["presupuesto"]["salidas_total"], antes["presupuesto"]["saldo"]) == (2000, 8000)
        assert _de_la_cuenta(antes, cuenta.id) == 8000

        # Sin el permiso de gestión, no.
        r = await c.post(f"/facturacion/movimientos/{pauta.id}/anular", json={"motivo": "Duplicada"})
        assert r.status_code == 403 and "facturacion.manage" in r.json()["detail"]
        # Sin motivo, tampoco.
        r = await a.post(f"/facturacion/movimientos/{pauta.id}/anular", json={"motivo": "   "})
        assert r.status_code == 422 and r.json()["detail"].startswith("Escribí el motivo")

        r = await a.post(f"/facturacion/movimientos/{pauta.id}/anular", json={"motivo": "  Factura   duplicada "})
        assert r.status_code == 200, r.text
        assert (r.json()["anulado"], r.json()["anulado_por"], r.json()["anulado_motivo"]) == \
            (True, "Admin Finanzas", "Factura duplicada")

        # Deja de sumar, pero sigue en la lista (tachado en la pantalla) con quién y por qué.
        tablero = await _dashboard(c, cuenta.id)
        assert (tablero["presupuesto"]["salidas_total"], tablero["presupuesto"]["saldo"]) == (500, 9500)
        assert tablero["presupuesto"]["movimientos_total"] == 3
        fila = next(m for m in tablero["presupuesto"]["movimientos"] if m["id"] == pauta.id)
        assert (fila["anulado"], fila["anulado_por"], fila["anulado_motivo"]) == \
            (True, "Admin Finanzas", "Factura duplicada")
        assert _de_la_cuenta(tablero, cuenta.id) == 9500

        async with d.Sesion() as s:
            fila_db = await s.get(FacturacionMovimiento, pauta.id)
            assert fila_db is not None and fila_db.anulado_por_id == admin.id and fila_db.monto == 1500
            logs = (await s.execute(select(AuditLog).where(
                AuditLog.resource == "facturacion_movimiento", AuditLog.resource_id == str(pauta.id))
                .order_by(AuditLog.id))).scalars().all()
            assert [(log.action, log.user_id, log.details["motivo"]) for log in logs] == \
                [("facturacion.anular", admin.id, "Factura duplicada")]

        # Dos veces, no.
        r = await a.post(f"/facturacion/movimientos/{pauta.id}/anular", json={"motivo": "otra"})
        assert r.status_code == 409

        # Deshacer: sin permiso no; con permiso vuelve a sumar y también queda en la auditoría.
        assert (await c.post(f"/facturacion/movimientos/{pauta.id}/deshacer-anulacion")).status_code == 403
        r = await a.post(f"/facturacion/movimientos/{pauta.id}/deshacer-anulacion")
        assert r.status_code == 200 and r.json()["anulado"] is False and r.json()["anulado_motivo"] is None
        tablero = await _dashboard(c, cuenta.id)
        assert (tablero["presupuesto"]["salidas_total"], tablero["presupuesto"]["saldo"]) == (2000, 8000)
        async with d.Sesion() as s:
            acciones = (await s.execute(select(AuditLog.action, AuditLog.details).where(
                AuditLog.resource == "facturacion_movimiento", AuditLog.resource_id == str(pauta.id))
                .order_by(AuditLog.id))).all()
            assert [a_ for a_, _ in acciones] == ["facturacion.anular", "facturacion.deshacer_anulacion"]
            assert acciones[1][1]["motivo"] == "Factura duplicada"
        assert (await a.post(f"/facturacion/movimientos/{pauta.id}/deshacer-anulacion")).status_code == 409
        assert (await a.post("/facturacion/movimientos/2147483647/anular", json={"motivo": "x"})).status_code == 404
    correr(prueba)


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_con_la_base_subir_una_foto_valentina_la_lee_y_se_confirma(api, monkeypatch):
    from sqlalchemy import func, select
    from test_tablero_agencia_api import Cliente, _persona, correr

    from app.models.ai_usage_log import AIUsageLog
    from app.models.facturacion_documento import FacturacionDocumento
    from app.services import agentes

    senales = []

    async def senal(*a, **_k):
        senales.append(a)
    monkeypatch.setattr(agentes, "senal", senal)
    jpg = _foto()

    async def prueba(d):
        cuenta = await _escenario(d)("Cuenta foto")
        carga = await _persona(d, "Carga Foto", permisos=("facturacion.view", "facturacion.upload"))
        c = Cliente(d.http, carga)

        r = await c.post("/facturacion/documentos/upload", files=[("files", ("factura.jpg", jpg, "image/jpeg"))])
        assert r.status_code == 200, r.text
        [doc] = r.json()
        assert doc["content_type"] == "image/jpeg" and doc["filename"] == "factura.jpg"
        assert doc["extraccion"]["proveedor_marca"] == "Imprenta Sur" and doc["extraction_error"] is None
        # Valentina recibió la imagen (una sola lectura) y quedó anotado lo que gastó.
        assert len(api.pedidos) == 1
        bloque = api.pedidos[0]["messages"][0]["content"][0]
        assert bloque["type"] == "image" and base64.standard_b64decode(bloque["source"]["data"]) == jpg
        async with d.Sesion() as s:
            usos = (await s.execute(select(func.count()).select_from(AIUsageLog).where(
                AIUsageLog.user_id == carga.id, AIUsageLog.feature == "facturacion_extraccion"))).scalar_one()
            assert usos == 1
            guardado = await s.get(FacturacionDocumento, doc["id"])
            assert guardado.file_bytes == jpg and guardado.content_type == "image/jpeg"

        # La vista previa: la foto tal cual, con su tipo (y por el nombre de antes también).
        for ruta in ("archivo", "pdf"):
            r = await c.get(f"/facturacion/documentos/{doc['id']}/{ruta}")
            assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content == jpg
            assert r.headers["x-content-type-options"] == "nosniff"

        # Se confirma igual que un PDF.
        r = await c.post(f"/facturacion/documentos/{doc['id']}/confirmar", json={
            "tipo": "movimiento", "tipo_movimiento": "salida", "monto": 4500, "moneda": "UYU",
            "concepto": "Volantes de Navidad", "proveedor_marca": "Imprenta Sur", "numero_factura": "A 1203",
            "fecha": "2026-12-28", "cuenta_id": cuenta.id})
        assert r.status_code == 200, r.text
        tablero = await _dashboard(c, cuenta.id)
        assert tablero["presupuesto"]["salidas_total"] == 4500
        [fila] = tablero["presupuesto"]["movimientos"]
        assert fila["documento_id"] == doc["id"] and fila["sin_comprobante"] is False

        # Lo que no es una foto que se pueda leer frena la carga antes de gastar una lectura.
        for nombre, datos, dice in (
            ("IMG_0001.heic", b"\x00\x00\x00\x18ftypheic", "HEIC"),
            ("virus.jpg", b"MZ\x90\x00" + b"\x00" * 64, "adentro es otra cosa"),
            ("enorme.jpg", b"\xff\xd8\xff\xe0" + b"\x00" * (15 * 1024 * 1024), "pesa más de 15 MB"),
        ):
            r = await c.post("/facturacion/documentos/upload", files=[("files", (nombre, datos, "image/jpeg"))])
            assert r.status_code == 400 and dice in r.json()["detail"], (nombre, r.text)
        assert len(api.pedidos) == 1
    correr(prueba)


@pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: esta prueba necesita una base Postgres")
def test_con_la_base_un_gasto_sin_factura_suma_queda_sin_comprobante_y_se_puede_anular():
    from sqlalchemy import select
    from test_tablero_agencia_api import Cliente, _persona, correr

    from app.models.audit_log import AuditLog

    async def prueba(d):
        crear = _escenario(d)
        cuenta = await crear("Cuenta gasto")
        vieja = await crear("Cuenta vieja", activa=False)
        carga = await _persona(d, "Carga Gasto", permisos=("facturacion.view", "facturacion.upload"))
        mira = await _persona(d, "Mira Gasto", permisos=("facturacion.view",))
        admin = await _persona(d, "Admin Gasto", permisos=("facturacion.view", "facturacion.manage"))
        c = Cliente(d.http, carga)
        gasto = {"cuenta_id": cuenta.id, "monto": 1234.5, "moneda": "U$S", "fecha": "2026-12-30",
                 "proveedor_marca": " Imprenta  Sur ", "concepto": "Volantes"}

        # Solo ver Finanzas no alcanza.
        r = await Cliente(d.http, mira).post("/facturacion/movimientos", json=gasto)
        assert r.status_code == 403 and "facturacion.upload" in r.json()["detail"]

        for cambios, codigo, frase in (
            ({"monto": 0}, 422, "El monto tiene que ser mayor a 0"),
            ({"moneda": "EUR"}, 422, "La moneda tiene que ser UYU"),
            ({"cuenta_id": vieja.id}, 422, "Esa cuenta está desactivada"),
            ({"cuenta_id": 2147483647}, 404, "No se encontró esa cuenta"),
            ({"concepto": "   "}, 422, "Falta el concepto."),
        ):
            r = await c.post("/facturacion/movimientos", json={**gasto, **cambios})
            assert r.status_code == codigo and r.json()["detail"].startswith(frase), (cambios, r.text)

        r = await c.post("/facturacion/movimientos", json=gasto)
        assert r.status_code == 200, r.text
        nuevo = r.json()
        assert (nuevo["tipo"], nuevo["moneda"], nuevo["sin_comprobante"], nuevo["documento_id"]) == \
            ("salida", "USD", True, None)
        assert nuevo["proveedor_marca"] == "Imprenta Sur" and nuevo["created_at"]

        tablero = await _dashboard(c, cuenta.id)
        assert tablero["presupuesto"]["salidas_total"] == 1234.5
        [fila] = tablero["presupuesto"]["movimientos"]
        assert fila["id"] == nuevo["id"] and fila["sin_comprobante"] is True
        async with d.Sesion() as s:
            log = (await s.execute(select(AuditLog).where(
                AuditLog.action == "facturacion.gasto_sin_factura", AuditLog.resource_id == str(nuevo["id"])))
            ).scalar_one()
            assert log.user_id == carga.id and log.details["concepto"] == "Volantes"

        # Un gasto a mano también se anula como cualquier movimiento.
        r = await Cliente(d.http, admin).post(f"/facturacion/movimientos/{nuevo['id']}/anular",
                                              json={"motivo": "Cargado dos veces"})
        assert r.status_code == 200, r.text
        assert (await _dashboard(c, cuenta.id))["presupuesto"]["salidas_total"] == 0
    correr(prueba)
