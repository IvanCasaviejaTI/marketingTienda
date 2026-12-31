"""Los baldes del Storage de Supabase, en el Drive del Escuadrón (etapa 3 de docs/ARCHIVOS_AL_DRIVE.md, 31/12/2026).

Ivan: «Supabase va a desaparecer. Todo lo que no sea Clientes VIP puede pasar al Drive». Lo que se fija acá, sin red
(el Drive de mentira de almacen_drive, la API de Drive en memoria de drive_falso y un S3 de mentira):

- lo puro: qué clave no puede ir al Drive, en qué carpeta va cada una, la huella de las claves largas, el md5 del ETag;
- un balde en el Drive: guardar, leer, reemplazar (el mismo archivo, un pedido), listar con la fecha, borrar; la
  memoria (leer de nuevo no vuelve al Drive) y lo anotado (leer lo que se acaba de listar es un pedido);
- el Drive de verdad (por la API en memoria): un archivo chico y uno grande (subida reanudable) con sus propiedades;
- con el Storage de respaldo: se lee del Storage lo que no se copió, se escribe solo en el Drive, se listan los dos, se
  borra de los dos, lo de Clientes VIP queda en el Storage, y un Drive caído no se confunde con «no está»;
- almacen_precios, almacen_campanas, la salud, Packaging y el archivo del Escuadrón van al Drive cuando hay permiso;
- la copia (scripts/storage_al_drive.py): qué copiaría, copia con la fecha de allá, se puede volver a correr, se
  frena si lo que quedó no es lo que se subió;
- el link de bajada de Packaging (firmado, vence) y la copia de los mails por la plataforma.
"""
from __future__ import annotations

import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "campanas"))

import almacen_drive as ad  # noqa: E402
import storage_al_drive as sad  # noqa: E402
from drive_falso import DriveFalso  # noqa: E402

AYER = datetime(2026, 12, 30, 10, 0, tzinfo=timezone.utc)


class S3Falso:
    """Lo del cliente S3 que usa almacen_drive.BaldeS3, en memoria. `caido`: cada pedido falla."""

    def __init__(self):
        self.baldes: set[str] = set()
        self.objetos: dict[tuple[str, str], tuple[bytes, datetime]] = {}
        self.caido = False
        self.pedidos: list[str] = []

    def _pedido(self, que):
        self.pedidos.append(que)
        if self.caido:
            raise ConnectionError("el Storage no contesta")

    def poner(self, balde, clave, datos, cuando=AYER):
        self.baldes.add(balde)
        self.objetos[(balde, clave)] = (datos, cuando)

    def head_bucket(self, Bucket):
        self._pedido("head_bucket")
        if Bucket not in self.baldes:
            raise _NoExiste("NoSuchBucket")

    def create_bucket(self, Bucket):
        self.baldes.add(Bucket)

    def get_object(self, Bucket, Key):
        self._pedido("get")
        if (Bucket, Key) not in self.objetos:
            raise _NoExiste("NoSuchKey")
        return {"Body": io.BytesIO(self.objetos[(Bucket, Key)][0])}

    def head_object(self, Bucket, Key):
        self._pedido("head")
        if (Bucket, Key) not in self.objetos:
            raise _NoExiste("404")
        datos, cuando = self.objetos[(Bucket, Key)]
        return {"ContentLength": len(datos), "LastModified": cuando, "ETag": f'"{ad.md5(datos)}"'}

    def put_object(self, Bucket, Key, Body, ContentType=None):
        self._pedido("put")
        self.objetos[(Bucket, Key)] = (bytes(Body), datetime.now(timezone.utc))

    def delete_object(self, Bucket, Key):
        self._pedido("delete")
        self.objetos.pop((Bucket, Key), None)

    def generate_presigned_url(self, _op, Params, ExpiresIn):
        return f"https://storage.prueba/{Params['Bucket']}/{Params['Key']}?X-Amz-Expires={ExpiresIn}"

    def get_paginator(self, _):
        s3 = self

        class Paginador:
            def paginate(self, Bucket, Prefix=""):
                s3._pedido("list")
                yield {"Contents": [{"Key": k, "Size": len(d), "LastModified": c, "ETag": f'"{ad.md5(d)}"'}
                                    for (b, k), (d, c) in sorted(s3.objetos.items()) if b == Bucket
                                    and k.startswith(Prefix)]}
        return Paginador()


class _NoExiste(Exception):
    def __init__(self, codigo):
        super().__init__(codigo)
        self.response = {"Error": {"Code": codigo}}


class Reloj:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def _balde(nombre="campanas-competencia", reloj=None):
    donde = ad.EnMemoria()
    return ad.Balde(nombre, donde, reloj=reloj or Reloj()), donde


@pytest.fixture
def con_drive(monkeypatch):
    """Como en el servidor con el permiso del Drive (sin red: cada prueba pone su balde con ad.usar)."""
    ad.sin_drive(False)
    monkeypatch.setattr(ad.de, "hay_drive", lambda env=None: True)
    yield
    ad.sin_drive(True)


# --------------------------------------------------------------------------- lo puro

def test_lo_de_clientes_vip_nunca_va_al_drive_pero_el_nombre_del_archivo_no_cuenta():
    assert ad.prohibida("salud-plataforma", "copia/clientes-vip.pantalla/20261230T100000.jpg")
    assert ad.prohibida("salud-plataforma", "produccion/fidelidad/x.jpg")
    assert not ad.prohibida("salud-plataforma", "produccion/precios.buscar/20261230T100000.jpg")
    # Un troquel que se llama «cliente» es de Packaging, no de Clientes VIP.
    assert not ad.prohibida("packaging-archivos", "pedidos/12/pa-1/Troquel para clientes.ai")
    assert not ad.prohibida("campanas-competencia", "campanas/banners/" + "a" * 40 + ".jpg")


def test_la_carpeta_el_nombre_y_las_claves_largas():
    assert ad.grupo_de("campanas/banners/x.jpg") == "campanas"
    assert ad.grupo_de("suelto.txt") == ad.SUELTOS
    assert ad.nombre_en_drive("catalogo/2026-12-28/almacen/disco.json.gz") == "2026-12-28 · almacen · disco.json.gz"
    corta = "semana/2026-12-28/estado.json"
    assert ad.propiedad_clave(corta) == corta
    larga = "pedidos/12/pa-0123456789abcdef0123456789/" + "Troquel de galletitas con nombre muy largo " * 3 + ".ai"
    huella = ad.propiedad_clave(larga)
    assert huella.startswith("#") and len(huella.encode()) <= ad.TOPE_PROPIEDAD
    props = ad.propiedades("packaging-archivos", larga, AYER)
    f = {"appProperties": props, "description": larga}
    assert ad.clave_de_archivo(f, "packaging-archivos") == larga
    assert ad.clave_de_archivo({**f, "description": "otra"}, "packaging-archivos") is None   # la huella no cuadra
    assert ad.clave_de_archivo(f, "salud-plataforma") is None                                # otro balde
    assert ad.clave_de_archivo({"appProperties": {**props, "origen": "core-tienda"}}) is None  # la etapa 1
    assert props["modificado"] == "2026-12-30T10:00:00Z" and props["grupo"] == "pedidos"


def test_el_md5_del_etag_solo_si_se_subio_de_una_vez():
    assert ad.md5_de_etag('"d41d8cd98f00b204e9800998ecf8427e"') == "d41d8cd98f00b204e9800998ecf8427e"
    assert ad.md5_de_etag('"d41d8cd98f00b204e9800998ecf8427e-3"') is None
    assert ad.md5_de_etag(None) is None


def test_el_interruptor_es_el_de_la_etapa_1():
    assert ad.drive_primero({}) and ad.drive_primero({"ARCHIVOS_EN_DRIVE": "1"})
    assert not ad.drive_primero({"ARCHIVOS_EN_DRIVE": "0"})


# --------------------------------------------------------------------------- un balde en el Drive

def test_guardar_leer_reemplazar_listar_y_borrar():
    b, donde = _balde()
    b.guardar("campanas/2026-12-30.json", b'{"a": 1}', modificado=AYER)
    b.guardar("campanas/banners/" + "b" * 40 + ".jpg", b"\xff\xd8\xffJPG")
    assert b.leer("campanas/2026-12-30.json") == b'{"a": 1}'
    assert b.leer("campanas/no-esta.json") is None
    # Reemplazar: el mismo archivo (el mismo id) y un solo pedido.
    (antes,) = [f["id"] for f in donde.archivos.values() if f["appProperties"]["clave"] == "campanas/2026-12-30.json"]
    donde.pedidos.clear()
    b.guardar("campanas/2026-12-30.json", b'{"a": 2}')
    assert donde.pedidos == ["reescribir"]
    assert [f["id"] for f in donde.archivos.values() if f["appProperties"]["clave"] == "campanas/2026-12-30.json"] == [antes]
    assert b.leer("campanas/2026-12-30.json") == b'{"a": 2}'
    lista = b.listar("campanas/")
    assert [o.clave for o in lista] == ["campanas/2026-12-30.json", "campanas/banners/" + "b" * 40 + ".jpg"]
    assert all(o.modificado and o.modificado.tzinfo for o in lista)
    assert [o.clave for o in b.listar("campanas/banners/")] == ["campanas/banners/" + "b" * 40 + ".jpg"]
    b.borrar("campanas/2026-12-30.json")
    assert b.leer("campanas/2026-12-30.json") is None
    assert [o.clave for o in b.listar("campanas/")] == ["campanas/banners/" + "b" * 40 + ".jpg"]
    # Todo en «Core Tienda/Campañas de la competencia/campanas».
    assert ("Campañas de la competencia", "campanas") in donde.carpetas


def test_la_fecha_que_se_le_deja_es_la_que_lista():
    b, _ = _balde()
    b.guardar("campanas/banners/" + "c" * 40 + ".jpg", b"jpg", modificado=AYER - timedelta(days=9))
    (o,) = b.listar("campanas/banners/")
    assert o.modificado == AYER - timedelta(days=9)


def test_leer_de_nuevo_sale_de_la_memoria_y_lo_listado_queda_anotado():
    reloj = Reloj()
    b, donde = _balde(reloj=reloj)
    for d in ("2026-12-29", "2026-12-30"):
        b.guardar(f"campanas/{d}.json", d.encode())
    b2 = ad.Balde("campanas-competencia", donde, reloj=reloj)   # otro proceso: sin nada en memoria
    b2.listar("campanas/")
    donde.pedidos.clear()
    assert b2.leer("campanas/2026-12-29.json") == b"2026-12-29"
    assert donde.pedidos == ["bajar"]                      # dónde está ya se sabía: un solo pedido
    assert b2.leer("campanas/2026-12-29.json") == b"2026-12-29"
    assert donde.pedidos == ["bajar"]                      # la segunda, de la memoria
    # Lo que otro proceso cambió se ve cuando vence lo anotado.
    b.guardar("campanas/2026-12-29.json", b"nuevo")
    assert b2.leer("campanas/2026-12-29.json") == b"2026-12-29"
    reloj.t += ad.VIGENCIA_S + 1
    assert b2.leer("campanas/2026-12-29.json") == b"nuevo"


def test_un_archivo_roto_no_se_sirve_y_uno_que_otro_borro_se_busca_de_nuevo():
    b, donde = _balde()
    b.guardar("campanas/2026-12-30.json", b"bien")
    b.memoria = ad.Memoria()
    (f,) = donde.archivos.values()
    f["datos"] = b"mal!"
    with pytest.raises(ad.ArchivoRoto):
        b.leer("campanas/2026-12-30.json")
    # Otro proceso lo borró: no está (no tira).
    donde.archivos.clear()
    b.memoria = ad.Memoria()
    assert b.leer("campanas/2026-12-30.json") is None


def test_si_un_reemplazo_dejo_dos_se_lee_el_nuevo_y_el_proximo_guardar_limpia():
    b, donde = _balde()
    padre = donde.carpeta(("Campañas de la competencia", "campanas"), True)
    props = ad.propiedades("campanas-competencia", "campanas/lecturas.json", AYER)
    donde.crear(padre, "lecturas.json", b"viejo", "application/json", props, "campanas/lecturas.json")
    donde.crear(padre, "lecturas.json", b"nuevo", "application/json", props, "campanas/lecturas.json")
    assert b.leer("campanas/lecturas.json") == b"nuevo"
    reloj = b.reloj
    reloj.t += ad.VIGENCIA_S + 1
    b.guardar("campanas/lecturas.json", b"otro")
    assert [f["datos"] for f in donde.archivos.values()] == [b"otro"]


def test_nada_de_clientes_vip_en_el_drive():
    b, donde = _balde("salud-plataforma")
    with pytest.raises(ValueError, match="Clientes VIP"):
        b.guardar("copia/clientes-vip.pantalla/20261230T100000.jpg", b"jpg")
    assert donde.archivos == {}


# --------------------------------------------------------------------------- el Drive de verdad, por la API en memoria

def _drive_real(api: DriveFalso):
    pausas = []
    d = ad.DriveConPropiedades("cliente", "secreto", "permiso", sesion=api, dormir=pausas.append, tramo=4)
    return ad.EnDrive(conectar=lambda: d)


def test_con_la_api_de_drive_chico_y_grande_con_sus_propiedades(monkeypatch):
    api = DriveFalso()
    monkeypatch.setattr(ad, "UN_PEDIDO_HASTA", 10)        # más de 10 bytes: subida reanudable de a 4
    b = ad.Balde("precios-plataforma", _drive_real(api))
    b.guardar("semana/2026-12-28/estado.json", b'{"ok":1}')
    b.guardar("semana/2026-12-28/liviano.xlsx", b"PK" + b"x" * 30)
    assert api.tramos and set(api.tramos[:-1]) == {4}       # el grande fue de a tramos
    otro = ad.Balde("precios-plataforma", _drive_real(api))  # otro proceso: lo encuentra por sus propiedades
    assert otro.leer("semana/2026-12-28/estado.json") == b'{"ok":1}'
    assert otro.leer("semana/2026-12-28/liviano.xlsx") == b"PK" + b"x" * 30
    assert [o.clave for o in otro.listar("semana/")] == ["semana/2026-12-28/estado.json",
                                                         "semana/2026-12-28/liviano.xlsx"]
    # Reemplazar el chico: el mismo archivo. Reemplazar el grande: uno nuevo y el de antes se borra.
    ids = set(api.archivos)
    otro.guardar("semana/2026-12-28/estado.json", b'{"ok":2}')
    otro.guardar("semana/2026-12-28/liviano.xlsx", b"PK" + b"y" * 30)
    tercero = ad.Balde("precios-plataforma", _drive_real(api))
    assert tercero.leer("semana/2026-12-28/liviano.xlsx") == b"PK" + b"y" * 30
    assert tercero.leer("semana/2026-12-28/estado.json") == b'{"ok":2}'
    archivos = [f for f in api.archivos.values() if f["mimeType"] != ad.de.CARPETA]
    assert len(archivos) == 2 and len(set(api.archivos) - ids) == 1
    # Las carpetas: «Core Tienda/Precios de la semana/semana», privadas (sin permisos para nadie).
    nombres = {f["name"] for f in api.archivos.values() if f["mimeType"] == ad.de.CARPETA}
    assert nombres == {"Core Tienda", "Precios de la semana", "semana"}
    assert all(not f["permisos"] for f in api.archivos.values())
    assert all(f["appProperties"]["origen"] == ad.ORIGEN for f in archivos)


def test_leer_un_balde_que_no_tiene_nada_no_crea_carpetas():
    api = DriveFalso()
    b = ad.Balde("salud-plataforma", _drive_real(api))
    assert b.leer("produccion/x/20261230T100000.jpg") is None and b.listar("produccion/") == []
    assert api.archivos == {}


# --------------------------------------------------------------------------- con el Storage de respaldo

def _con_respaldo(nombre="campanas-competencia"):
    b, donde = _balde(nombre)
    s3 = S3Falso()
    return ad.ConRespaldo(b, ad.BaldeS3(nombre, s3=s3)), b, donde, s3


def test_lo_que_no_se_copio_se_lee_del_storage_y_lo_nuevo_va_solo_al_drive():
    x, b, donde, s3 = _con_respaldo()
    s3.poner("campanas-competencia", "campanas/2026-12-29.json", b"del storage")
    s3.poner("campanas-competencia", "campanas/lecturas.json", b"viejo")
    assert x.leer("campanas/2026-12-29.json") == b"del storage"
    x.guardar("campanas/lecturas.json", b"nuevo")
    assert x.leer("campanas/lecturas.json") == b"nuevo"                       # gana el Drive
    assert s3.objetos[("campanas-competencia", "campanas/lecturas.json")][0] == b"viejo"  # no se escribió allá
    assert [o.clave for o in x.listar("campanas/")] == ["campanas/2026-12-29.json", "campanas/lecturas.json"]
    x.borrar("campanas/2026-12-29.json")
    assert ("campanas-competencia", "campanas/2026-12-29.json") not in s3.objetos
    assert x.leer("campanas/2026-12-29.json") is None


def test_un_drive_caido_no_es_no_esta():
    x, b, donde, s3 = _con_respaldo()
    b.guardar("campanas/2026-12-30.json", b"en el drive")
    b.memoria = ad.Memoria()
    b.reloj.t += ad.VIGENCIA_S + 1
    donde.falla = ConnectionError("Google no contesta")
    with pytest.raises(ConnectionError):          # no está en el Storage: el error del Drive, no «no hay»
        x.leer("campanas/2026-12-30.json")
    s3.poner("campanas-competencia", "campanas/2026-12-29.json", b"del storage")
    donde.falla = ConnectionError("Google no contesta")
    assert x.leer("campanas/2026-12-29.json") == b"del storage"   # lo que está allá, sale igual


def test_si_el_storage_no_contesta_se_lista_lo_del_drive():
    x, b, donde, s3 = _con_respaldo()
    b.guardar("campanas/2026-12-30.json", b"x")
    s3.caido = True
    assert [o.clave for o in x.listar("campanas/")] == ["campanas/2026-12-30.json"]


def test_la_captura_de_clientes_vip_queda_en_el_storage():
    x, b, donde, s3 = _con_respaldo("salud-plataforma")
    x.guardar("copia/clientes-vip.pantalla/20261230T100000.jpg", b"jpg")
    assert donde.archivos == {} and ("salud-plataforma", "copia/clientes-vip.pantalla/20261230T100000.jpg") in s3.objetos


def test_abrir_balde_elige_segun_lo_que_tiene_el_servidor(monkeypatch):
    sin = {}
    con_s3 = {"PRECIOS_S3_ENDPOINT": "https://x.test", "PRECIOS_S3_REGION": "us-east-1", "PRECIOS_S3_KEY_ID": "k",
              "PRECIOS_S3_SECRET": "s"}
    ad.sin_drive(False)
    try:
        monkeypatch.setattr(ad.de, "hay_drive", lambda env=None: bool((env or {}).get("DRIVE")))
        assert ad.abrir_balde("salud-plataforma", env=sin) is None
        ad.olvidar()
        assert isinstance(ad.abrir_balde("salud-plataforma", env=con_s3), ad.BaldeS3)
        ad.olvidar()
        assert isinstance(ad.abrir_balde("salud-plataforma", env={"DRIVE": "1"}), ad.Balde)
        ad.olvidar()
        x = ad.abrir_balde("salud-plataforma", env={"DRIVE": "1", **con_s3})
        assert isinstance(x, ad.ConRespaldo) and x.primero.hay_drive
        assert ad.abrir_balde("salud-plataforma", env={}) is x            # uno por proceso
        ad.olvidar()
        x = ad.abrir_balde("salud-plataforma", env={"DRIVE": "1", "ARCHIVOS_EN_DRIVE": "0", **con_s3})
        assert not x.primero.hay_drive and x.respaldo.hay_drive           # el interruptor: el Storage primero
    finally:
        ad.sin_drive(True)


# --------------------------------------------------------------------------- quienes lo usan

def test_los_precios_y_las_campanas_van_al_drive_con_permiso(con_drive):
    import almacen_campanas
    import almacen_precios

    bp, _ = _balde("precios-plataforma")
    bc, _ = _balde("campanas-competencia")
    ad.usar("precios-plataforma", bp)
    ad.usar("campanas-competencia", bc)
    p = almacen_precios.abrir()
    assert isinstance(p, almacen_precios.AlmacenDrive) and p.hay_storage
    p.guardar_json(almacen_precios.clave("2026-12-28", "estado"), {"estado": "corriendo"})
    assert p.leer_json(almacen_precios.clave("2026-12-28", "estado")) == {"estado": "corriendo"}
    assert almacen_precios.semanas(p) == ["2026-12-28"]
    c = almacen_campanas.abrir()
    assert isinstance(c, almacen_campanas.AlmacenDrive) and c.hay_historial
    c.guardar_json(almacen_campanas.clave_dia("2026-12-30"), {"promos": []})
    c.guardar(almacen_campanas.clave_banner("d" * 40), b"jpg")
    assert almacen_campanas.dias_guardados(c) == ["2026-12-30"] and c.existe(almacen_campanas.clave_banner("d" * 40))
    # Lo viejo se sigue borrando por la fecha: un banner de hace 9 días se va.
    bc.guardar(almacen_campanas.clave_banner("e" * 40), b"jpg", modificado=AYER - timedelta(days=9))
    assert almacen_campanas.limpiar(c, AYER.date()) == 1
    assert not c.existe(almacen_campanas.clave_banner("e" * 40))


def test_sin_permiso_del_drive_todo_sigue_como_antes(monkeypatch):
    import almacen_campanas
    import almacen_precios

    for v in ad.VARIABLES_S3:
        monkeypatch.delenv(v, raising=False)
    assert isinstance(almacen_precios.abrir(), almacen_precios.AlmacenLocal)
    assert isinstance(almacen_campanas.abrir(), almacen_campanas.AlmacenLocal)


def test_la_salud_y_el_archivo_del_escuadron_leen_del_drive(con_drive):
    from app.services import escuadron_archivo, salud_plataforma

    bs, _ = _balde("salud-plataforma")
    ad.usar("salud-plataforma", bs)
    alm = salud_plataforma.almacen()
    salud_plataforma.guardar_evidencia(alm, "produccion", "precios.buscar", b"jpg", AYER)
    assert alm.listar("produccion/precios.buscar/") == ["produccion/precios.buscar/20261230T100000.jpg"]
    assert alm.leer("produccion/precios.buscar/20261230T100000.jpg") == b"jpg"

    bp, _ = _balde("precios-plataforma")
    ad.usar("precios-plataforma", bp)
    clave, datos = escuadron_archivo.copia_para_guardar("01a2-x", "🌙 La noche · 30/12", "Hola a@b.uy", "Clara", 336,
                                                        AYER)
    assert clave == "escuadron/correos/2026-12-30/01a2-x.json" and b"a@b.uy" not in datos
    bp.guardar(clave, datos)
    (fila,) = escuadron_archivo._bajar_copias(set())
    assert fila["clave"] == "correo:01a2-x" and fila["pr"] == 336 and "[dirección]" in fila["texto"]
    assert escuadron_archivo._bajar_copias({"correo:01a2-x"}) == []
    with pytest.raises(ValueError, match="Clientes VIP"):
        escuadron_archivo.copia_para_guardar("01a2-y", "📈 Clientes VIP · diciembre", "x", None, None, AYER)
    with pytest.raises(ValueError):
        escuadron_archivo.copia_para_guardar("../x", "Algo", "x", None, None, AYER)


# --------------------------------------------------------------------------- Packaging: el link de bajada

def test_el_permiso_de_bajada_esta_firmado_y_vence():
    from app.services import packaging_archivos as pa

    p = pa.firmar_bajada("manuales/premium/Manual de marca premium.pdf", "Manual de marca premium.pdf", 600,
                         ahora=1000, secreto="s")
    assert pa.leer_bajada(p, ahora=1500, secreto="s") == ("manuales/premium/Manual de marca premium.pdf",
                                                          "Manual de marca premium.pdf")
    assert pa.leer_bajada(p, ahora=1601, secreto="s") is None          # venció
    assert pa.leer_bajada(p, ahora=1500, secreto="otra") is None       # otra clave del servidor
    cuerpo, firma = p.split(".")
    assert pa.leer_bajada(cuerpo[:-2] + "xx." + firma, ahora=1500, secreto="s") is None   # tocado
    assert pa.leer_bajada("basura", ahora=1500, secreto="s") is None


def test_packaging_en_el_drive_baja_por_la_api_y_lo_de_antes_por_el_storage(monkeypatch):
    from fastapi.testclient import TestClient

    from app.core.rate_limit import limiter
    from app.main import app
    from app.services import packaging_archivos as pa

    monkeypatch.setattr(limiter, "enabled", False)
    x, b, donde, s3 = _con_respaldo("packaging-archivos")
    alm = pa.AlmacenEnDrive(x, base="https://api.prueba")
    monkeypatch.setattr(pa, "almacen", lambda: alm)
    pdf = b"%PDF-1.7\n" + b"0" * 200
    alm.subir("pedidos/12/pa-1/Troquel.pdf", io.BytesIO(pdf), "application/pdf")
    assert donde.archivos and not s3.objetos                              # al Drive, no al Storage
    s3.poner("packaging-archivos", "manuales/basico/Manual de marca basico.pdf", b"%PDF viejo")
    # Lo del Storage que no se copió: el link firmado de allá.
    assert alm.enlace("manuales/basico/Manual de marca basico.pdf").startswith("https://storage.prueba/")
    assert [m["Key"] for m in alm.listar("manuales/")] == ["manuales/basico/Manual de marca basico.pdf"]
    # Lo del Drive: un link de la API, firmado.
    url = alm.enlace("pedidos/12/pa-1/Troquel.pdf")
    assert url.startswith("https://api.prueba/api/v1/packaging/descarga?t=")
    cliente = TestClient(app)
    r = cliente.get(url.removeprefix("https://api.prueba"))
    assert r.status_code == 200 and r.content == pdf and r.headers["content-type"] == "application/pdf"
    assert r.headers["content-disposition"] == "attachment; filename*=UTF-8''Troquel.pdf"
    # Un link tocado o vencido no baja nada; uno de un archivo que ya no está, 404.
    assert cliente.get("/api/v1/packaging/descarga", params={"t": "x.y"}).status_code == 404
    alm.borrar("pedidos/12/pa-1/Troquel.pdf")
    assert cliente.get(url.removeprefix("https://api.prueba")).status_code == 404


# --------------------------------------------------------------------------- la copia

def _para_copiar():
    s3 = S3Falso()
    for clave, datos in [("campanas/2026-12-29.json", b'{"d": 1}'), ("campanas/lecturas.json", b"{}"),
                         ("campanas/banners/" + "f" * 40 + ".jpg", b"\xff\xd8\xff" + b"0" * 50)]:
        s3.poner("campanas-competencia", clave, datos, AYER - timedelta(days=3))
    s3.poner("salud-plataforma", "copia/clientes-vip.pantalla/20261229T100000.jpg", b"vip")
    s3.poner("salud-plataforma", "copia/precios.buscar/20261229T100000.jpg", b"jpg")
    return s3, ad.EnMemoria()


def test_la_copia_dice_que_copiaria_y_no_cambia_nada():
    s3, donde = _para_copiar()
    salida = []
    assert sad.main(["--baldes", "campanas-competencia,salud-plataforma"], donde=donde, s3=s3,
                    avisar=salida.append, dormir=lambda s: None) == 0
    assert donde.archivos == {}
    resumen = json.loads(salida[-1])
    assert resumen["aplicar"] is False
    assert [(b["balde"], b["a_copiar"], b["clientes_vip"]) for b in resumen["baldes"]] == [
        ("campanas-competencia", 3, 0), ("salud-plataforma", 1, 1)]


def test_la_copia_copia_con_la_fecha_de_alla_y_se_puede_volver_a_correr():
    s3, donde = _para_copiar()
    pausas, salida = [], []
    assert sad.main(["--aplicar"], donde=donde, s3=s3, avisar=salida.append, dormir=pausas.append) == 0
    assert len(pausas) == 4                                          # una pausa por archivo copiado
    b = ad.Balde("campanas-competencia", donde)
    assert b.leer("campanas/2026-12-29.json") == b'{"d": 1}'
    (banner,) = b.listar("campanas/banners/")
    assert banner.modificado == AYER - timedelta(days=3)             # la fecha del Storage
    assert ad.Balde("salud-plataforma", donde).listar("copia/") == [
        ad.Balde("salud-plataforma", donde).listar("copia/precios.buscar/")[0]]   # lo de Clientes VIP, no
    # Otra vez: no sube nada.
    subidos = len(donde.archivos)
    salida.clear()
    assert sad.main(["--aplicar"], donde=donde, s3=s3, avisar=salida.append, dormir=pausas.append) == 0
    assert len(donde.archivos) == subidos
    assert all(b["copiados"] == 0 and b["fallas"] == 0 for b in json.loads(salida[-1])["baldes"])
    # Si algo cambió en el Storage (otro tamaño), se vuelve a copiar encima.
    s3.poner("campanas-competencia", "campanas/lecturas.json", b'{"x": 1}')
    salida.clear()
    assert sad.main(["--aplicar", "--baldes", "campanas-competencia"], donde=donde, s3=s3, avisar=salida.append,
                    dormir=pausas.append) == 0
    assert json.loads(salida[-1])["baldes"][0]["copiados"] == 1
    assert ad.Balde("campanas-competencia", donde).leer("campanas/lecturas.json") == b'{"x": 1}'


def test_la_copia_nunca_pisa_lo_que_el_servidor_ya_escribio_en_el_drive():
    s3, donde = _para_copiar()
    b = ad.Balde("campanas-competencia", donde)
    b.guardar("campanas/lecturas.json", b'{"nuevas": true}')          # Valentina, después de publicar
    salida = []
    assert sad.main(["--aplicar", "--baldes", "campanas-competencia"], donde=donde, s3=s3, avisar=salida.append,
                    dormir=lambda s: None) == 0
    assert ad.Balde("campanas-competencia", donde).leer("campanas/lecturas.json") == b'{"nuevas": true}'
    assert json.loads(salida[-1])["baldes"][0]["copiados"] == 2
    # Y si el servidor la escribe mientras corre la copia (después de listar), tampoco.
    s3b, donde2 = _para_copiar()
    destino = ad.Balde("campanas-competencia", donde2)
    origen = ad.BaldeS3("campanas-competencia", s3=s3b)
    (lecturas,) = [o for o in origen.listar("") if o.clave.endswith("lecturas.json")]
    ad.Balde("campanas-competencia", donde2).guardar("campanas/lecturas.json", b"del servidor")
    assert sad.copiar_uno(origen, destino, lecturas) is None
    assert ad.Balde("campanas-competencia", donde2).leer("campanas/lecturas.json") == b"del servidor"


def test_la_copia_frena_si_lo_que_quedo_no_es_lo_que_se_subio(monkeypatch):
    s3, donde = _para_copiar()
    original = donde.bajar
    monkeypatch.setattr(donde, "bajar", lambda id_: original(id_) + b"!")
    salida = []
    assert sad.main(["--aplicar", "--baldes", "campanas-competencia"], donde=donde, s3=s3, avisar=salida.append,
                    dormir=lambda s: None) == 1
    assert json.loads(salida[-1])["baldes"][0]["fallas"] == 3
    assert any("no es lo que se subió" in s for s in salida)


def test_la_copia_con_tope_y_lo_que_no_se_copia():
    s3, donde = _para_copiar()
    salida = []
    assert sad.main(["--aplicar", "--tope", "1", "--baldes", "campanas-competencia,precios-semana"], donde=donde,
                    s3=s3, avisar=salida.append, dormir=lambda s: None) == 0
    assert json.loads(salida[-1])["baldes"][0]["copiados"] == 1
    assert any("precios-semana: no se copia" in s for s in salida)
    assert sad.main(["--baldes", "otro"], donde=donde, s3=s3, avisar=salida.append) == 2


def test_la_copia_sin_clave_o_sin_drive_no_arranca(monkeypatch):
    for v in ad.VARIABLES_S3:
        monkeypatch.delenv(v, raising=False)
    salida = []
    assert sad.main([], donde=ad.EnMemoria(), avisar=salida.append) == 2
    assert "PRECIOS_S3" in salida[-1]
    monkeypatch.setattr(sad, "_drive_para_el_script", lambda: None)
    assert sad.main([], s3=S3Falso(), avisar=salida.append) == 2
    assert "permiso del Drive" in salida[-1]


# --------------------------------------------------------------------------- la copia de los mails, por la plataforma

def test_correo_manda_la_copia_por_la_plataforma_y_no_toca_el_storage(monkeypatch):
    from correo_gmail_falso import cargar

    correo = cargar(monkeypatch)
    for k, v in {"PRECIOS_S3_ENDPOINT": "https://x.test/storage/v1/s3", "PRECIOS_S3_REGION": "us-east-1",
                 "PRECIOS_S3_KEY_ID": "k", "PRECIOS_S3_SECRET": "s"}.items():
        monkeypatch.setenv(k, v)
    pedidos = []
    monkeypatch.setattr(correo, "_token_de_la_plataforma", lambda *_a, **_k: "tok")
    monkeypatch.setattr(correo, "pedir_a_la_plataforma",
                        lambda metodo, ruta, cuerpo=None, **k: pedidos.append((metodo, ruta, cuerpo)) or {})
    monkeypatch.setattr(correo, "subir_al_storage", lambda *a, **k: pytest.fail("ya no va al Storage"))
    assert correo.guardar_copia("01a2-x", "🌙 La noche", "Hola", "Clara", 336) is True
    ((metodo, ruta, cuerpo),) = pedidos
    assert (metodo, ruta) == ("POST", "/escuadron/correo/copia")
    assert set(cuerpo) == {"id", "asunto", "texto", "firma", "pr"} and cuerpo["pr"] == 336
    # Lo de Clientes VIP, ni a la plataforma.
    assert correo.guardar_copia("01a2-y", "📈 Clientes VIP", "x", None, None) is False and len(pedidos) == 1


def test_la_ruta_de_la_copia_es_solo_de_las_rutinas_y_guarda_en_el_drive(monkeypatch, con_drive):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from app.api.routes import escuadron as rutas
    from app.core.deps import get_current_user
    from app.core.rate_limit import limiter

    monkeypatch.setattr(limiter, "enabled", False)
    bp, _ = _balde("precios-plataforma")
    ad.usar("precios-plataforma", bp)
    estado = SimpleNamespace(usuario=SimpleNamespace(
        id=165, full_name="Cuenta", permissions=["escuadron.contar"], is_superuser=False, clave_fija=True,
        es_externo=False, mundos=["tienda_inglesa"], calendario_alcance="todo", is_active=True))
    app = FastAPI()
    app.include_router(rutas.router)
    app.dependency_overrides[get_current_user] = lambda: estado.usuario
    c = TestClient(app)
    cuerpo = {"id": "01a2-x", "asunto": "🌙 La noche", "texto": "Hola", "firma": "Clara", "pr": 336}
    r = c.post("/escuadron/correo/copia", json=cuerpo)
    assert r.status_code == 201, r.text
    (o,) = bp.listar("escuadron/")
    assert o.clave.startswith("escuadron/correos/") and o.clave.endswith("/01a2-x.json")
    assert c.post("/escuadron/correo/copia", json={**cuerpo, "asunto": "Clientes VIP"}).status_code == 422
    estado.usuario = SimpleNamespace(**{**vars(estado.usuario), "permissions": ["escuadron.oficina"],
                                        "clave_fija": False})
    assert c.post("/escuadron/correo/copia", json=cuerpo).status_code == 403
