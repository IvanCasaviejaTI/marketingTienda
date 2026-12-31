"""Packaging sin base ni red: lo que pide un pedido, la marca y el manual premium, la etapa en la que arranca, los
archivos que se aceptan y quién ve las entregas de cada área (0103 y 0132, 29/12/2026), y los comentarios de quien
coordina, que no se aprueban (31/12/2026). Las rutas con una base de verdad están en test_packaging_archivos_api.py."""
import io

import pytest
from pydantic import ValidationError

from app.api.routes.packaging import (
    PERMISO_CREAR, PERMISO_GESTIONAR, PERMISO_VER_PEDIDO, PERMISO_VER_TABLERO, RevisionDeEntrega, SolicitudNueva,
)
from app.models.role import ALL_PERMISSIONS, DEFAULT_ROLES, SOLO_A_MANO
from app.services import packaging_archivos as pa
from app.services import packaging_comentarios as pc

PDF = b"%PDF-1.7\n" + b"0" * 200
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 200


def _solicitud(**cambios):
    datos = {
        "marca": "VDS",
        "producto": "Producto de prueba",
        "tipo_trabajo": "hacer_de_cero",
        "manual": "basico",
    }
    datos.update(cambios)
    return SolicitudNueva(**datos)


def test_campos_no_disponibles_al_inicio_pueden_quedar_vacios():
    solicitud = _solicitud()
    assert solicitud.troquel is None
    assert solicitud.legales is None
    assert solicitud.codigo_ean is None


def test_producto_y_marca_se_limpian_y_no_aceptan_espacios_solos():
    assert _solicitud(producto="  Producto  ").producto == "Producto"
    assert _solicitud(marca="  TI ").marca == "TI"
    with pytest.raises(ValidationError, match="Escribí el producto"):
        _solicitud(producto="   ")
    with pytest.raises(ValidationError, match="Escribí la marca"):
        _solicitud(marca="   ")
    # Un pedido de antes de la 0132 no tiene marca: al editarlo se pide.
    with pytest.raises(ValidationError, match="Escribí la marca"):
        _solicitud(marca=None)


def test_otros_requiere_descripcion():
    with pytest.raises(ValidationError, match="otro tipo de trabajo"):
        _solicitud(tipo_trabajo="otros")
    assert _solicitud(tipo_trabajo="otros", detalle_trabajo="Ajustar etiqueta").detalle_trabajo


def test_cantidad_de_octogonos_es_obligatoria_solo_si_tiene_octogonos():
    with pytest.raises(ValidationError, match="cuántos octógonos"):
        _solicitud(tiene_octogonos=True)
    assert _solicitud(tiene_octogonos=True, cantidad_octogonos=2).cantidad_octogonos == 2
    with pytest.raises(ValidationError, match="No indiques octógonos"):
        _solicitud(cantidad_octogonos=1)


def test_permisos_de_packaging_son_asignables_a_mano():
    permisos = {PERMISO_VER_PEDIDO, PERMISO_CREAR, PERMISO_VER_TABLERO, PERMISO_GESTIONAR}
    assert permisos <= set(ALL_PERMISSIONS)
    assert permisos <= SOLO_A_MANO
    for rol in DEFAULT_ROLES:
        if rol["name"] != "Superadmin":
            assert permisos.isdisjoint(rol["permissions"])


# ── La marca y el manual premium ─────────────────────────────────────────────

@pytest.mark.parametrize("marca", ["TI", "ti", " T I ", "T.I.", "Tienda Inglesa", "tienda inglesa", "TIENDA  INGLESA",
                                   "Tiénda Inglésa", "tiendainglesa"])
def test_tienda_inglesa_se_reconoce_como_se_escriba(marca):
    assert pa.es_tienda_inglesa(marca)


@pytest.mark.parametrize("marca", ["VDS", "", None, "TIX", "Tienda", "Inglesa", "La Tienda Inglesa", "Otra TI"])
def test_otras_marcas_no_son_tienda_inglesa(marca):
    assert not pa.es_tienda_inglesa(marca)


def test_el_manual_premium_es_solo_de_tienda_inglesa():
    assert _solicitud(marca="TI", manual="premium").manual == "premium"
    assert _solicitud(marca="Tienda Inglesa", manual="premium").manual == "premium"
    with pytest.raises(ValidationError, match="solo de Tienda Inglesa"):
        _solicitud(marca="VDS", manual="premium")
    assert _solicitud(marca="VDS", manual="basico").manual == "basico"


# ── La etapa en la que arranca ───────────────────────────────────────────────

def test_ajustar_legales_arranca_en_legales_y_lo_demas_en_diseno():
    assert pa.etapa_inicial("ajustar_legales") == "legales"
    assert pa.etapa_inicial("ajustar_diseno") == "diseno"
    assert pa.etapa_inicial("hacer_de_cero") == "diseno"
    assert pa.etapa_inicial("otros") == "diseno"
    assert pa.etapa_inicial("inventado") == "diseno"


# ── Quién ve y quién sube ────────────────────────────────────────────────────

def test_una_entrega_pendiente_la_ven_solo_quien_la_subio_y_quien_coordina():
    for estado in ("pendiente", "rechazada"):
        assert pa.ve_la_entrega(estado, 7, 7, coordina=False)       # quien la subió
        assert pa.ve_la_entrega(estado, 7, 9, coordina=True)        # quien coordina
        assert not pa.ve_la_entrega(estado, 7, 9, coordina=False)   # otra persona del tablero
        assert not pa.ve_la_entrega(estado, None, 9, coordina=False)
    assert pa.ve_la_entrega("aprobada", 7, 9, coordina=False)      # aprobada, todos
    assert pa.ve_la_entrega("comentario", 7, 9, coordina=False)    # un comentario de quien coordina, todos


def test_los_archivos_del_pedido_los_suben_quien_lo_pidio_y_quien_coordina():
    assert pa.puede_adjuntar_al_pedido(3, 3, coordina=False, crea=True)
    assert pa.puede_adjuntar_al_pedido(4, 3, coordina=True, crea=False)
    assert not pa.puede_adjuntar_al_pedido(4, 3, coordina=False, crea=True)   # otro que también pide
    assert not pa.puede_adjuntar_al_pedido(3, 3, coordina=False, crea=False)  # le sacaron el permiso de pedir
    assert not pa.puede_adjuntar_al_pedido(3, None, coordina=False, crea=True)


def test_lo_que_falta_al_editar_se_dice_en_palabras_y_se_puede_mandar_como_json():
    import json

    from app.api.routes.packaging import _mensaje_de

    with pytest.raises(ValidationError) as exc:
        _solicitud(marca="VDS", manual="premium")
    assert _mensaje_de(exc.value) == "El manual premium es solo de Tienda Inglesa (TI). Elegí el manual básico."
    json.dumps({"detail": _mensaje_de(exc.value)})  # la lista de pydantic traía un ValueError: era un 500


def test_rechazar_pide_un_motivo_y_aprobar_lo_borra():
    with pytest.raises(ValidationError, match="por qué la rechazás"):
        RevisionDeEntrega(estado="rechazada", motivo="   ")
    assert RevisionDeEntrega(estado="rechazada", motivo=" Falta el octógono ").motivo == "Falta el octógono"
    assert RevisionDeEntrega(estado="aprobada", motivo="quedó de antes").motivo is None


# ── Los archivos que se aceptan ──────────────────────────────────────────────

def test_se_aceptan_los_tipos_de_packaging_mirando_lo_que_tienen_adentro():
    casos = {
        "Troquel.pdf": (PDF, "application/pdf"),
        "Envase.ai": (PDF, "application/postscript"),
        "Viejo.ai": (b"%!PS-Adobe-3.0\n" + b"0" * 50, "application/postscript"),
        "Logo.eps": (b"%!PS-Adobe-3.0 EPSF-3.0\n", "application/postscript"),
        "Arte.psd": (b"8BPS" + b"0" * 50, "image/vnd.adobe.photoshop"),
        "Foto.png": (PNG, "image/png"),
        "Foto.JPG": (b"\xff\xd8\xff\xe0" + b"0" * 50, "image/jpeg"),
        "Plancha.tif": (b"II*\x00" + b"0" * 50, "image/tiff"),
        "Todo.rar": (b"Rar!\x1a\x07\x01\x00" + b"0" * 50, "application/vnd.rar"),
        "Todo.7z": (b"7z\xbc\xaf\x27\x1c" + b"0" * 50, "application/x-7z-compressed"),
    }
    for nombre, (datos, tipo) in casos.items():
        assert pa.validar(nombre, io.BytesIO(datos)) == (nombre, tipo, len(datos)), nombre


def test_un_zip_se_reconoce_sin_cargarlo_entero():
    import zipfile

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("troquel.pdf", PDF)
    datos = buf.getvalue()
    assert pa.validar("Todo junto.zip", io.BytesIO(datos))[1] == "application/zip"
    with pytest.raises(ValueError, match="dice ser un Excel"):
        pa.validar("Legales.xlsx", io.BytesIO(datos))  # un ZIP sin xl/ no es un Excel


def test_un_archivo_con_la_extension_cambiada_no_pasa():
    with pytest.raises(ValueError, match="adentro es otra cosa"):
        pa.validar("troquel.pdf", io.BytesIO(b"MZ\x90\x00" + b"0" * 100))  # un .exe renombrado
    with pytest.raises(ValueError, match="ese tipo de archivo no se puede subir"):
        pa.validar("programa.exe", io.BytesIO(b"MZ\x90\x00"))
    with pytest.raises(ValueError, match="está vacío"):
        pa.validar("vacio.pdf", io.BytesIO(b""))


def test_el_tope_por_archivo_es_de_25_mb():
    assert pa.MAX_BYTES == 25 * 1024 * 1024
    justo = io.BytesIO(PDF + b"0" * (pa.MAX_BYTES - len(PDF)))
    assert pa.validar("justo.pdf", justo)[2] == pa.MAX_BYTES
    pasado = io.BytesIO(PDF + b"0" * (pa.MAX_BYTES - len(PDF) + 1))
    with pytest.raises(ValueError, match="pesa más de 25 MB"):
        pa.validar("grande.pdf", pasado)


def test_la_clave_del_storage_no_lleva_tildes_ni_simbolos_y_termina_en_el_nombre():
    assert pa.clave_de(12, "pa-1", "Troquel Géant ñandú.ai") == "pedidos/12/pa-1/Troquel Geant nandu.ai"
    assert pa.clave_de(12, "pa-1", "a#b%c[1].pdf") == "pedidos/12/pa-1/a_b_c_1_.pdf"
    assert pa.clave_de(12, "pa-1", "ñ.pdf") == "pedidos/12/pa-1/n.pdf"
    assert pa.clave_de(12, "pa-1", "…….pdf") == "pedidos/12/pa-1/archivo.pdf"
    largo = pa.clave_de(1, "pa-1", "x" * 300 + ".psd")
    assert largo.endswith(".psd") and len(largo.rsplit("/", 1)[1]) == 120


# ── Los manuales de marca (30/12/2026) ───────────────────────────────────────

def test_cada_manual_tiene_una_clave_fija_sin_tildes_que_termina_en_su_nombre():
    assert pa.clave_del_manual("premium") == "manuales/premium/Manual de marca premium.pdf"
    assert pa.clave_del_manual("basico") == "manuales/basico/Manual de marca basico.pdf"
    assert set(pa.MANUALES) == set(pa.NOMBRE_DEL_MANUAL) == {"premium", "basico"}
    # Fuera de la carpeta de los pedidos: borrar un pedido nunca se lleva un manual.
    assert not pa.clave_del_manual("premium").startswith("pedidos/")
    with pytest.raises(ValueError):
        pa.clave_del_manual("../pedidos/1")


def test_el_manual_va_en_pdf_y_se_mira_lo_que_tiene_adentro():
    assert pa.validar_manual("Manual TI Premium-1.pdf", io.BytesIO(PDF)) == ("Manual TI Premium-1.pdf", "application/pdf", len(PDF))
    # Un .ai es un PDF por dentro, pero el manual tiene que ser un .pdf.
    with pytest.raises(ValueError, match="va en PDF"):
        pa.validar_manual("Manual.ai", io.BytesIO(PDF))
    with pytest.raises(ValueError, match="va en PDF"):
        pa.validar_manual("Manual.png", io.BytesIO(PNG))
    with pytest.raises(ValueError, match="adentro es otra cosa"):
        pa.validar_manual("Manual.pdf", io.BytesIO(b"MZ\x90\x00" + b"0" * 100))
    with pytest.raises(ValueError, match="está vacío"):
        pa.validar_manual("Manual.pdf", io.BytesIO(b""))
    pasado = io.BytesIO(PDF + b"0" * (pa.MAX_BYTES - len(PDF) + 1))
    with pytest.raises(ValueError, match="pesa más de 25 MB"):
        pa.validar_manual("Manual.pdf", pasado)


def test_los_manuales_que_hay_salen_de_lo_que_lista_el_storage():
    from datetime import datetime, timezone

    cuando = datetime(2026, 12, 30, 12, 0, tzinfo=timezone.utc)
    objetos = [
        {"Key": "manuales/premium/Manual de marca premium.pdf", "Size": 3_355_443, "LastModified": cuando},
        {"Key": "manuales/basico/otro nombre.pdf", "Size": 10},  # no es su clave: no cuenta
        {"Key": "manuales/basico/Manual de marca basico.pdf", "Size": 0},  # vacío: no cuenta
    ]
    assert pa.manuales_de(objetos) == {"premium": {"tamano": 3_355_443, "fecha": cuando.isoformat()}}
    assert pa.manuales_de([]) == {}


# ── Los comentarios de quien coordina (31/12/2026) ───────────────────────────
# Ivan: «si yo en el comentario pido cambios, ¿por qué me aparece como aprobado?».

def test_lo_de_quien_coordina_es_un_comentario_y_lo_de_un_area_una_entrega():
    assert pc.estado_al_subir(coordina=True) == "comentario"
    assert pc.estado_al_subir(coordina=False) == "pendiente"


def test_un_comentario_se_reconoce_tambien_si_es_de_antes():
    assert pc.es_comentario("comentario", 4, None)
    # Antes del 31/12 lo de quien coordina quedaba «aprobado» por ella misma: es un comentario.
    assert pc.es_comentario("aprobada", 4, 4)
    # Una entrega de un área que aprobó quien coordina sigue siendo una entrega aprobada.
    assert not pc.es_comentario("aprobada", 7, 4)
    for estado in ("pendiente", "rechazada"):
        assert not pc.es_comentario(estado, 7, None)
        assert not pc.es_comentario(estado, 7, 7)
    # Sin quién la subió (le borraron la cuenta) no se adivina.
    assert not pc.es_comentario("aprobada", None, None)


def test_el_aviso_va_a_los_del_pedido_sin_repetir_y_nunca_a_quien_comento():
    # quien lo pidió (3), quien lo tiene (5) y los que ya comentaron o entregaron (7, 4 y 5 otra vez)
    assert pc.a_quien_avisar(4, 3, 5, [7, 4, None, 5]) == [3, 5, 7]
    assert pc.a_quien_avisar(4, None, None, [4]) == []
    assert pc.a_quien_avisar(4, 4, 4, []) == []


def test_el_aviso_dice_quien_comento_en_que_pedido_y_el_principio_del_texto():
    assert pc.mensaje_del_aviso("Ivan", "VDS", "Galletitas 200 g", "Cambiar  el verde\npor el del manual", []) == (
        "Ivan comentó en el pedido «VDS · Galletitas 200 g»: Cambiar el verde por el del manual"
    )
    largo = pc.mensaje_del_aviso("Ivan", None, "Galletitas", "a" * 400, [])
    assert largo.startswith("Ivan comentó en el pedido «Galletitas»: ") and largo.endswith("…")
    assert len(largo.split(": ", 1)[1]) == pc.LARGO_EN_EL_AVISO
    # Solo archivos: cuáles.
    assert pc.mensaje_del_aviso("Ivan", "TI", "Yerba", None, ["Frente v2.pdf"]) == (
        "Ivan comentó en el pedido «TI · Yerba»: Adjuntó «Frente v2.pdf»."
    )
    assert pc.mensaje_del_aviso(None, "TI", "Yerba", "", ["a.pdf", "b.pdf"]).endswith(": Adjuntó 2 archivos.")
    assert pc.mensaje_del_aviso(None, "TI", "Yerba", "ok", []).startswith("Alguien comentó")
    # Nunca dice «aprob».
    assert "aprob" not in pc.mensaje_del_aviso("Ivan", "TI", "Yerba", "ok", []).lower()


def test_el_aviso_abre_la_ficha_del_pedido_y_sale_solo_en_la_campanita():
    from types import SimpleNamespace

    from app.services import avisos_por_mail

    assert pc.referencia(12, 40) == "12:40"
    assert pc.destino_del_aviso("12:40") == "/packaging/tablero?pedido=12"
    assert pc.destino_del_aviso("../admin") == "/packaging/tablero"
    assert pc.destino_del_aviso(None) == "/packaging/tablero"
    assert not avisos_por_mail.va_por_mail(pc.ORIGEN, "12:40")
    aviso = SimpleNamespace(origen_tipo=pc.ORIGEN, origen_ref="12:40", watchlist_item_id=None, created_at=None)
    assert avisos_por_mail.destino(aviso) == "/packaging/tablero?pedido=12"
