"""Lo aprobado, al Drive (0143): lo puro y lo que se hace en el Drive, con el Drive de mentira.

Ver app/services/aprobados_drive.py y docs/APROBADOS_AL_DRIVE.md. Sin base: lo que lee y anota la base va en las
pruebas de API (pendientes, ver «Qué falta»)."""
import io
import zipfile
from datetime import date, timedelta
from pathlib import Path

from app.services import aprobados_drive as ap


def test_la_subcarpeta_sale_del_nombre_y_si_no_de_la_tarjeta():
    assert ap.subcarpeta("BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg", None) == "Banners"
    # Un KV en una tarjeta de banners va a KV: manda lo que dice el nombre.
    assert ap.subcarpeta("KV_Ciberlunes_2026-11.png", "BANNER") == "KV"
    # Un nombre de antes de la nomenclatura: el material de la tarjeta.
    assert ap.subcarpeta("Header (web) 1920x416.png", "RRSS") == "RRSS"
    assert ap.subcarpeta("algo.png", None) == ap.OTROS
    assert ap.material_de_la_tarjeta("banners") == "BANNER"
    assert ap.material_de_la_tarjeta("otro") is None and ap.material_de_la_tarjeta(None) is None


def test_la_carpeta_lleva_la_accion_y_el_anio_sin_repetirlo():
    assert ap.nombre_de_carpeta("Ciberlunes", None, 2026, "tienda_inglesa") == "Ciberlunes 2026"
    assert ap.nombre_de_carpeta("Navidad 2026", None, 2026, "tienda_inglesa") == "Navidad 2026"
    assert ap.nombre_de_carpeta("Navidad", None, 2026, "redexpres") == "Navidad 2026 (Redexpres)"
    assert ap.nombre_de_carpeta(None, "Folleto de verano", 2027, "tienda_inglesa") == "Sin acción - Folleto de verano 2027"
    # Lo que el Drive no acepta en un nombre se va.
    assert "/" not in ap.nombre_de_carpeta("Día 1/2", None, 2026, None)


def test_la_clave_de_una_tarjeta_sin_accion_es_suya():
    assert ap.clave_de_carpeta("br-1", "ta-1") == "br-1"
    assert ap.clave_de_carpeta("sin-accion-tienda_inglesa", "ta-1") == "tarea:ta-1"


def test_nombres_libres_anteriores_y_vistas_previas():
    assert ap.nombre_libre("A.jpg", []) == "A.jpg"
    assert ap.nombre_libre("A.jpg", ["a.JPG"]) == "A (2).jpg"
    assert ap.nombre_libre("A.jpg", ["a.jpg", "A (2).jpg"]) == "A (3).jpg"
    assert ap.nombre_de_anterior("BANNER_X_2026-11.jpg", date(2026, 11, 20)) == "BANNER_X_2026-11 (aprobada el 20-11-2026).jpg"
    assert ap.nombre_de_vista_previa("BANNER_X_2026-11.png") == "BANNER_X_2026-11 (vista previa).jpg"
    assert ap.nombre_en_el_drive("carpeta/BANNER_X.jpg") == "BANNER_X.jpg"


def test_las_esperas_crecen_hasta_seis_horas():
    assert ap.espera(1) == timedelta(minutes=5)
    assert ap.espera(2) == timedelta(minutes=10)
    assert ap.espera(30) == timedelta(hours=6)


def test_que_se_archiva_con_cada_decision():
    conjunto = [("a", "a"), ("b", "b"), ("c", "orig-c")]   # c es arrastrado: su archivo de verdad es orig-c
    # Pasa al siguiente de la cadena: nada todavía.
    assert ap.a_archivar(conjunto, None, "revision") == []
    # De la forma de antes: todo, solo si se aprobó.
    assert ap.a_archivar(conjunto, None, "aprobada") == ["a", "b", "orig-c"]
    assert ap.a_archivar(conjunto, None, "cambios") == []
    assert ap.a_archivar(conjunto, None, "avanzar") == []
    # Imagen por imagen: lo aprobado, aunque el envío vuelva con cambios.
    veredictos = {"a": "aprobada", "b": "cambios", "c": "aprobada"}
    assert ap.a_archivar(conjunto, veredictos, "cambios") == ["a", "orig-c"]
    # Sin repetir.
    assert ap.a_archivar([("x", "o"), ("y", "o")], None, "aprobada") == ["o"]


def _archivado(fila, archivo, tarea, nombre, sub="Banners"):
    return ap.Archivado(fila, archivo, tarea, sub, nombre, nombre, f"d{fila}", date(2026, 11, 20))


def test_pasa_a_anteriores_lo_que_reemplaza_y_lo_del_mismo_nombre_de_la_misma_tarjeta():
    archivados = [
        _archivado(1, "viejo", "t1", "BANNER-HEADER-WEB_X_2026-11.jpg"),
        _archivado(2, "otra-fase", "t1", "BANNER-CHECKOUT_X_2026-11.jpg"),
        _archivado(3, "de-otra-tarjeta", "t2", "BANNER-CHECKOUT_X_2026-11.jpg"),
    ]
    anterior_de = {"nuevo": "medio", "medio": "viejo", "viejo": None}
    se_van = ap.pasan_a_anteriores("nuevo", "BANNER-CHECKOUT_X_2026-11.jpg", "t1", archivados, anterior_de)
    # El de su historia (aunque se llame distinto) y el del mismo nombre en su tarjeta; el de otra tarjeta, nunca.
    assert {a.fila_id for a in se_van} == {1, 2}
    # El nombre: el de otra tarjeta sigue, así que el nuevo lleva « (2)».
    assert ap.nombre_para_guardar("BANNER-CHECKOUT_X_2026-11.jpg", "Banners", archivados, se_van) == \
        "BANNER-CHECKOUT_X_2026-11 (2).jpg"


def _plan(**kw):
    base = dict(nombre_carpeta="Ciberlunes 2026", carpeta_id=None, sub="Banners", nombre="A.jpg", copiar_de="orig-1",
                ruta=None, tipo="image/jpeg", ya_copiado=None, anteriores=())
    base.update(kw)
    return ap.Plan(**base)


def test_en_el_drive_crea_la_carpeta_la_comparte_copia_y_despues_la_reusa():
    d = ap.AprobadosEnMemoria()
    hecho = ap._en_el_drive(d, _plan())
    assert d.ruta(hecho.drive_id) == "Materiales aprobados/Ciberlunes 2026/Banners/A.jpg"
    assert d.archivos[hecho.drive_id]["copia_de"] == "orig-1"
    # Se comparte la carpeta de la acción, no «Materiales aprobados».
    assert d.compartidas == {hecho.carpeta_id}
    otro = ap._en_el_drive(d, _plan(nombre="B.jpg", copiar_de="orig-2", carpeta_id=hecho.carpeta_id))
    assert otro.carpeta_id == hecho.carpeta_id and len(d.carpetas) == 3


def test_en_el_drive_pasa_lo_de_antes_a_versiones_anteriores(tmp_path):
    d = ap.AprobadosEnMemoria()
    primero = ap._en_el_drive(d, _plan())
    ruta = tmp_path / "nuevo.jpg"
    ruta.write_bytes(b"\xff\xd8nuevo")
    viejo = ap.Archivado(7, "ar-viejo", "t1", "Banners", "A.jpg", "A.jpg", primero.drive_id, date(2026, 11, 20))
    hecho = ap._en_el_drive(d, _plan(carpeta_id=primero.carpeta_id, copiar_de=None, ruta=ruta, anteriores=(viejo,)))
    assert hecho.movidos == ((7, "A (aprobada el 20-11-2026).jpg"),) and hecho.falta_mover is None
    assert d.rutas() == [
        "Materiales aprobados/Ciberlunes 2026/Banners/A.jpg",
        "Materiales aprobados/Ciberlunes 2026/Versiones anteriores/Banners/A (aprobada el 20-11-2026).jpg",
    ]
    assert d.archivos[hecho.drive_id]["datos"] == b"\xff\xd8nuevo"


def test_si_no_se_puede_mover_lo_nuevo_queda_y_se_dice():
    d = ap.AprobadosEnMemoria()
    primero = ap._en_el_drive(d, _plan())
    d.falla, d.fallar_en = RuntimeError("Google ocupado"), "mover"
    viejo = ap.Archivado(7, "ar-viejo", "t1", "Banners", "A.jpg", "A.jpg", primero.drive_id, date(2026, 11, 20))
    hecho = ap._en_el_drive(d, _plan(carpeta_id=primero.carpeta_id, copiar_de="orig-2", anteriores=(viejo,)))
    assert hecho.drive_id in d.archivos and hecho.movidos == () and hecho.falta_mover
    # La próxima vuelta sigue desde ahí: no vuelve a copiar.
    otra = ap._en_el_drive(d, _plan(carpeta_id=primero.carpeta_id, ya_copiado=hecho.drive_id, anteriores=(viejo,)))
    assert otra.drive_id == hecho.drive_id and otra.movidos and d.pedidos.count("copiar") == 2


def test_si_borraron_la_carpeta_de_la_accion_se_vuelve_a_crear():
    d = ap.AprobadosEnMemoria()
    hecho = ap._en_el_drive(d, _plan(carpeta_id="c-que-ya-no-esta"))
    assert hecho.carpeta_id != "c-que-ya-no-esta"
    assert d.ruta(hecho.drive_id) == "Materiales aprobados/Ciberlunes 2026/Banners/A.jpg"
    assert hecho.carpeta_id in d.compartidas


def test_saca_del_zip_por_su_lugar_en_el_indice():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("carpeta/", b"")
        zf.writestr("carpeta/BANNER-HEADER-WEB_X_2026-11.jpg", b"\xff\xd8original")
    datos = buf.getvalue()
    ruta = ap.sacar_del_zip(datos, 1)
    try:
        assert ruta is not None and Path(ruta).read_bytes() == b"\xff\xd8original"
    finally:
        if ruta:
            ruta.unlink()
    assert ap.sacar_del_zip(datos, 0) is None       # una carpeta
    assert ap.sacar_del_zip(datos, 9) is None       # no está
    assert ap.sacar_del_zip(b"no es un zip", 0) is None
    assert ap.sacar_del_zip(datos, 1, tope=3) is None


def test_lo_que_ve_el_boton():
    r = ap.resumen_de([("archivado", "a/B.jpg"), ("pendiente", "C.jpg"), ("sin-original", "x/D.png"),
                       ("anterior", "E.jpg"), ("fallido", "F.jpg")])
    assert r == {"archivados": 1, "pendientes": 1, "fallidos": 1, "sinOriginal": ["D.png"]}
