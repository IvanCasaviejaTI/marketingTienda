"""El almacén de archivos en el Drive del Escuadrón (app/services/almacen.py, 31/12/2026).

Ivan: «Supabase va a desaparecer. Todo lo que no sea Clientes VIP puede pasar al Drive». Lo nuevo sube al Drive y la
columna de siempre guarda una referencia; lo de antes se sigue leyendo de la base. Todo sin red: el Drive de mentira
del almacén (EnMemoria) y la API de Drive en memoria (drive_falso.DriveFalso) para el cliente de verdad.
"""
from __future__ import annotations

import asyncio
import io
import json
import re
import time
import uuid
import zipfile
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import almacen
from drive_falso import DriveFalso, Respuesta, _error, drive_de_prueba

PDF = b"%PDF-1.4\n" + b"x" * 300
JPG = b"\xff\xd8\xff\xe0" + b"\x01" * 300
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 300


def _zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("a.txt", "hola")
    return buf.getvalue()


@pytest.fixture
def drive():
    """El Drive de mentira, puesto como el almacén del proceso."""
    donde = almacen.EnMemoria()
    almacen.usar(donde)
    return donde


# ---------------------------------------------------------------------------
# La referencia (pura)
# ---------------------------------------------------------------------------

def test_la_referencia_va_y_vuelve_y_es_corta():
    ref = almacen.armar_referencia("1AbC-id", "Facturación/2026-12/ab12cd34-Factura.pdf", PDF)
    assert len(ref) < 300
    r = almacen.referencia_de(ref)
    assert r == almacen.Referencia("1AbC-id", "Facturación/2026-12/ab12cd34-Factura.pdf", len(PDF), almacen.huella(PDF))
    assert almacen.referencia_de(memoryview(ref)) == r
    assert almacen.tamano_real(ref) == len(PDF)
    assert almacen.tamano_real(PDF) == len(PDF)
    assert almacen.tamano_real(None) == 0


@pytest.mark.parametrize("datos", [
    PDF, JPG, PNG, _zip(), b"codigo;descripcion\n97051;Bizcochos\n", b"", None,
    almacen.MAGICO + b"no es json", almacen.MAGICO + b'{"id": "x"}',
    almacen.MAGICO + json.dumps({"id": "x", "clave": "c", "n": 1, "sha256": "corta"}).encode(),
    almacen.MAGICO + b" " * 2000,
])
def test_un_archivo_de_verdad_o_algo_roto_nunca_es_una_referencia(datos):
    assert almacen.referencia_de(datos) is None
    assert not almacen.es_referencia(datos)


def test_la_clave_entra_en_el_drive_y_conserva_lo_que_la_hace_unica():
    cuando = datetime(2026, 12, 31, tzinfo=timezone.utc)
    clave = almacen.armar_clave(almacen.FACTURACION, "facturacion-12", "Factura Conaprole.pdf", cuando)
    assert clave == "Facturación/2026-12/facturacion-12-Factura Conaprole.pdf"
    larga = almacen.armar_clave(almacen.CALENDARIO_ADJUNTOS, "ab12cd34", "ñ" * 300 + ".xlsx", cuando)
    assert len(larga.encode("utf-8")) <= almacen.TOPE_CLAVE
    assert larga.startswith("Calendario/Adjuntos/2026-12/ab12cd34-ñ") and larga.endswith(".xlsx")
    # Sin carpetas ni caracteres raros en el nombre.
    assert almacen.separar(almacen.armar_clave(almacen.COLOCACION, "x", "../../etc/pass:wd", cuando)) == (
        "Colocación/2026-12", "x-etc pass wd")
    assert almacen.clave_nueva(almacen.FACTURACION, "a.pdf") != almacen.clave_nueva(almacen.FACTURACION, "a.pdf")


def test_nada_de_clientes_va_al_drive():
    with pytest.raises(ValueError):
        almacen.armar_clave("Clientes VIP", "x", "lista.csv")
    with pytest.raises(ValueError):
        almacen.armar_clave("Otra cosa", "x", "a.pdf")
    a = almacen.Almacen(almacen.EnMemoria())
    with pytest.raises(ValueError):
        a.guardar(almacen.FACTURACION, None, PDF, clave="vip_detalle/2026-12/x-a.csv")


# ---------------------------------------------------------------------------
# La memoria (LRU por bytes)
# ---------------------------------------------------------------------------

def test_la_memoria_suelta_lo_mas_viejo_y_no_guarda_lo_gigante():
    m = almacen.Memoria(tope=100, por_archivo=60)
    m.guardar("a", b"a" * 40)
    m.guardar("b", b"b" * 40)
    assert m.traer("a") == b"a" * 40          # «a» pasa a ser la más nueva
    m.guardar("c", b"c" * 40)                 # no entran las tres: se va «b»
    assert m.traer("b") is None and m.traer("a") and m.traer("c")
    m.guardar("d", b"d" * 61)                 # más grande que lo que se guarda por archivo
    assert m.traer("d") is None
    assert m.ocupa == 80
    m.olvidar("a")
    assert m.ocupa == 40 and m.traer("a") is None


# ---------------------------------------------------------------------------
# guardar / leer / borrar
# ---------------------------------------------------------------------------

def test_sin_drive_todo_queda_en_la_base_como_siempre():
    assert almacen.almacen() is None          # el fixture de conftest: ninguna prueba sale al Drive
    assert asyncio.run(almacen.guardar(almacen.FACTURACION, "a.pdf", PDF, "application/pdf")) == PDF
    assert asyncio.run(almacen.leer(PDF)) == PDF
    assert asyncio.run(almacen.leer(None)) is None
    assert asyncio.run(almacen.borrar(PDF, None)) == 0


def test_con_drive_la_columna_guarda_la_referencia_y_se_lee_el_archivo(drive):
    guardado = asyncio.run(almacen.guardar(almacen.FACTURACION, "Factura.pdf", PDF, "application/pdf"))
    ref = almacen.referencia_de(guardado)
    assert ref is not None and ref.n == len(PDF)
    assert re.fullmatch(r"Facturación/\d{4}-\d{2}/[0-9a-f]{8}-Factura\.pdf", ref.clave)
    [archivo] = drive.archivos.values()
    assert archivo["datos"] == PDF and archivo["tipo"] == "application/pdf"
    # Lo que se acaba de subir sale de la memoria, sin pedirle nada al Drive.
    pedidos = len(drive.pedidos)
    assert asyncio.run(almacen.leer(guardado)) == PDF
    assert len(drive.pedidos) == pedidos
    # En otro proceso (memoria vacía) se baja del Drive una vez y después sale de la memoria.
    almacen.almacen().memoria.olvidar()
    assert asyncio.run(almacen.leer(guardado)) == PDF
    assert asyncio.run(almacen.leer(guardado)) == PDF
    assert drive.pedidos.count("bajar") == 1
    # Lo de antes (bytes en la columna) se sigue leyendo igual, sin el Drive.
    assert asyncio.run(almacen.leer(JPG)) == JPG


def test_apagado_con_la_variable_lo_nuevo_queda_en_la_base_y_lo_del_drive_se_sigue_leyendo(drive, monkeypatch):
    guardado = asyncio.run(almacen.guardar(almacen.FACTURACION, "a.pdf", PDF))
    monkeypatch.setenv("ARCHIVOS_EN_DRIVE", "0")
    assert asyncio.run(almacen.guardar(almacen.FACTURACION, "b.pdf", PDF)) == PDF
    almacen.almacen().memoria.olvidar()
    assert asyncio.run(almacen.leer(guardado)) == PDF


def test_si_el_drive_falla_al_subir_queda_en_la_base_y_no_se_pierde_nada(drive, caplog):
    drive.falla = ConnectionError("https://www.googleapis.com/upload?upload_id=secreto")
    assert asyncio.run(almacen.guardar(almacen.CALENDARIO_ADJUNTOS, "a.xlsx", PDF)) == PDF
    assert "secreto" not in caplog.text       # ningún log dice la dirección de una subida


def test_si_el_drive_no_contesta_al_leer_se_dice_que_hacer(drive):
    guardado = asyncio.run(almacen.guardar(almacen.FACTURACION, "a.pdf", PDF))
    almacen.almacen().memoria.olvidar()
    drive.falla = ConnectionError("se cortó")
    with pytest.raises(almacen.ArchivoNoDisponible, match="probá de nuevo"):
        asyncio.run(almacen.leer(guardado))
    drive.falla = ConnectionError("se cortó")
    with pytest.raises(HTTPException) as e:
        asyncio.run(almacen.leer_para_servir(guardado))
    assert e.value.status_code == 503
    # Si ya no está en el Drive: 404, no «probá de nuevo».
    drive.archivos.clear()
    with pytest.raises(HTTPException) as e:
        asyncio.run(almacen.leer_para_servir(guardado))
    assert e.value.status_code == 404


def test_un_archivo_que_llega_distinto_no_se_sirve(drive):
    guardado = asyncio.run(almacen.guardar(almacen.FACTURACION, "a.pdf", PDF))
    almacen.almacen().memoria.olvidar()
    next(iter(drive.archivos.values()))["datos"] = PDF[:-1] + b"y"
    with pytest.raises(almacen.ArchivoNoDisponible, match="no es el que se guardó"):
        asyncio.run(almacen.leer(guardado))


def test_una_referencia_sin_permiso_del_drive_dice_por_que(drive):
    guardado = asyncio.run(almacen.guardar(almacen.FACTURACION, "a.pdf", PDF))
    almacen.usar(None)
    with pytest.raises(almacen.ArchivoNoDisponible, match="permiso del Drive"):
        asyncio.run(almacen.leer(guardado))


def test_borrar_saca_solo_lo_del_drive_y_nunca_tira(drive):
    a = asyncio.run(almacen.guardar(almacen.FACTURACION, "a.pdf", PDF))
    b = asyncio.run(almacen.guardar(almacen.FACTURACION, "b.pdf", PDF))
    assert asyncio.run(almacen.borrar(a, PDF, None)) == 1
    assert len(drive.archivos) == 1
    drive.falla = ConnectionError("se cortó")
    assert asyncio.run(almacen.borrar(b)) == 0  # queda para el barrido de huérfanos


def test_guardar_varios_sube_a_la_vez_y_en_orden():
    donde = almacen.EnMemoria(demora=0.05)
    almacen.usar(donde)
    inicio = time.perf_counter()
    refs = asyncio.run(almacen.guardar_varios(almacen.CALENDARIO_ADJUNTOS,
                                              [(f"{i}.pdf", PDF + bytes([i]), "application/pdf") for i in range(5)]))
    assert time.perf_counter() - inicio < 0.2   # cinco de 50 ms a la vez, no 250 ms
    assert [asyncio.run(almacen.leer(r))[-1] for r in refs] == list(range(5))


def test_la_copia_no_sube_dos_veces_lo_mismo():
    donde = almacen.EnMemoria()
    a = almacen.Almacen(donde)
    clave = "Facturación/2026-11/facturacion-12-Factura.pdf"
    ref1, subio1 = a.copiar(clave, PDF, "application/pdf")
    ref2, subio2 = a.copiar(clave, PDF, "application/pdf")   # una corrida que se cortó antes de anotar
    assert subio1 and not subio2
    assert almacen.referencia_de(ref1).id == almacen.referencia_de(ref2).id
    assert len(donde.archivos) == 1


# ---------------------------------------------------------------------------
# El cliente de verdad (EnDrive) contra la API de Drive en memoria
# ---------------------------------------------------------------------------

class RespuestaConBytes(Respuesta):
    def __init__(self, status_code, cuerpo=None, headers=None, content=b""):
        super().__init__(status_code, cuerpo, headers)
        self.content = content


class DriveConAlmacen(DriveFalso):
    """Lo que DriveFalso no tiene y usa el almacén: la subida multipart, appProperties, bajar (alt=media) y PATCH."""

    def __init__(self, **kw):
        super().__init__(**kw)
        self.propiedades: dict[str, dict] = {}

    def request(self, method, url, params=None, json=None, data=None, headers=None, timeout=None):
        params = params or {}
        de = almacen.drive_modulo()
        propio = (url == de.SUBIDA and params.get("uploadType") == "multipart") or params.get("alt") == "media"             or method == "PATCH" or "appProperties has" in params.get("q", "")
        if propio and self.ocupado:
            self.ocupado -= 1
            self.pedidos.append((method, url))
            return _error(503, "backendError")
        if url == de.SUBIDA and method == "POST" and params.get("uploadType") == "multipart":
            self.pedidos.append((method, url))
            limite = re.search(r"boundary=(\S+)", headers["Content-Type"])[1].encode()
            partes = data.split(b"--" + limite)
            meta = __import__("json").loads(partes[1].split(b"\r\n\r\n", 1)[1].rstrip(b"\r\n"))
            contenido = partes[2].split(b"\r\n\r\n", 1)[1][:-2]
            id_ = self.crear(meta["name"], meta["parents"][0], datos=contenido)
            self.archivos[id_]["mimeType"] = meta["mimeType"]
            self.propiedades[id_] = meta.get("appProperties") or {}
            return Respuesta(200, {"id": id_, "size": str(len(contenido))})
        ruta = url.removeprefix(de.API + "/")
        m = re.fullmatch(r"files/([^/]+)", ruta)
        if m and method == "GET" and params.get("alt") == "media":
            self.pedidos.append((method, url))
            if m[1] not in self.archivos:
                return _error(404, "notFound")
            return RespuestaConBytes(200, {}, content=self.archivos[m[1]]["datos"])
        if m and method == "PATCH":
            self.pedidos.append((method, url))
            self.propiedades[m[1]] = json["appProperties"]
            return Respuesta(200, {"id": m[1]})
        if ruta == "files" and method == "GET" and "appProperties has" in params.get("q", ""):
            self.pedidos.append((method, url))
            k, v = re.search(r"key='(\w+)' and value='((?:[^'\\]|\\.)*)'", params["q"]).groups()
            v = re.sub(r"\\(.)", r"\1", v)
            hallados = [f for i, f in self.archivos.items() if self.propiedades.get(i, {}).get(k) == v]
            return Respuesta(200, {"files": [{"id": f["id"], "name": f["name"], "size": str(len(f["datos"])),
                                              "createdTime": "2026-12-01T00:00:00Z"} for f in hallados]})
        return super().request(method, url, params=params, json=json, data=data, headers=headers, timeout=timeout)


def _en_drive(api: DriveFalso) -> almacen.Almacen:
    return almacen.Almacen(almacen.EnDrive(conectar=lambda: drive_de_prueba(api, tramo=256 * 1024)[0]))


def test_en_drive_arma_las_carpetas_sube_en_un_pedido_y_baja():
    api = DriveConAlmacen()
    a = _en_drive(api)
    ref = almacen.referencia_de(a.guardar(almacen.FACTURACION, "Factura.pdf", PDF, "application/pdf"))
    raiz = api.buscar("Core Tienda")
    area = api.buscar("Facturación", raiz["id"])
    mes = api.hijos(area["id"], carpeta=True)[0]
    [archivo] = api.hijos(mes["id"], carpeta=False)
    assert archivo["id"] == ref.id and archivo["datos"] == PDF and archivo["mimeType"] == "application/pdf"
    assert api.propiedades[ref.id] == {"clave": ref.clave, "origen": "core-tienda"}
    assert raiz["permisos"] == [] and archivo["permisos"] == []   # privado: nunca abierto con el link
    subidas = sum(1 for m, u in api.pedidos if m == "POST" and "upload" in u)
    assert subidas == 1                                           # un solo pedido hasta 5 MB
    # La segunda subida del mismo mes no vuelve a buscar las carpetas.
    antes = len(api.pedidos)
    a.guardar(almacen.FACTURACION, "Otra.pdf", PDF, "application/pdf")
    assert [m for m, u in api.pedidos[antes:]] == ["POST"]
    a.memoria.olvidar()
    assert a.leer(ref) == PDF
    assert a.donde.buscar(ref.clave)["id"] == ref.id
    assert {f["id"] for f in a.donde.todos()} == {ref.id, *[i for i in api.propiedades if i != ref.id]}
    a.borrar(ref)
    with pytest.raises(almacen.ArchivoNoDisponible, match="ya no está"):
        a.leer(ref)


def test_en_drive_lo_grande_va_por_la_subida_reanudable_y_lleva_su_clave(monkeypatch):
    monkeypatch.setattr(almacen, "UN_PEDIDO_HASTA", 100)
    api = DriveConAlmacen()
    a = _en_drive(api)
    grande = b"PK" + bytes(range(256)) * 2000          # 512 KB: dos tramos de 256 KiB
    ref = almacen.referencia_de(a.guardar(almacen.CENEFAS_RESULTADOS, "lote.pptx", grande))
    assert len(api.tramos) >= 2
    assert api.archivos[ref.id]["datos"] == grande
    assert api.propiedades[ref.id]["clave"] == ref.clave
    a.memoria.olvidar()
    assert a.leer(ref) == grande


def test_en_drive_si_google_esta_ocupado_reintenta_sin_esperar_de_mas():
    api = DriveConAlmacen()
    drive_, _, pausas = drive_de_prueba(api, tramo=256 * 1024)
    a = almacen.Almacen(almacen.EnDrive(conectar=lambda: drive_))
    ref = almacen.referencia_de(a.guardar(almacen.FACTURACION, "a.pdf", PDF))
    a.memoria.olvidar()
    api.ocupado = 2
    assert a.leer(ref) == PDF
    assert len(pausas) == 2


# ---------------------------------------------------------------------------
# Las áreas que se mudan: facturación, fotos de cadenas, cenefas
# ---------------------------------------------------------------------------

class BaseDeMentira:
    def __init__(self):
        self.agregados = []

    def add(self, x):
        self.agregados.append(x)


def test_facturacion_sube_el_pdf_mientras_valentina_lee(drive, monkeypatch):
    from app.services.facturacion import documentos

    async def extraer(datos, cuentas, tipo):
        await asyncio.sleep(0.05)
        return {"proveedor_marca": None}, 10, 5

    async def sin_cuentas(db):
        return []

    async def nada(*a, **k):
        return None

    monkeypatch.setattr(documentos, "extraer_factura_raw", extraer)
    monkeypatch.setattr(documentos, "listar_cuentas", sin_cuentas)
    monkeypatch.setattr(documentos, "cuenta_recomendada", nada)
    monkeypatch.setattr(documentos, "registrar_uso_extraccion", nada)
    db = BaseDeMentira()
    [doc] = asyncio.run(documentos.crear_documentos_y_extraer(db, [("Factura.pdf", "application/pdf", PDF)], 1))
    assert almacen.es_referencia(doc.file_bytes) and doc.file_size_bytes == len(PDF)
    assert asyncio.run(almacen.leer(doc.file_bytes)) == PDF


def test_facturacion_sin_drive_guarda_el_pdf_como_siempre(monkeypatch):
    from app.services.facturacion import documentos

    async def extraer(datos, cuentas, tipo):
        raise RuntimeError("no se pudo leer")

    async def sin_cuentas(db):
        return []

    monkeypatch.setattr(documentos, "extraer_factura_raw", extraer)
    monkeypatch.setattr(documentos, "listar_cuentas", sin_cuentas)
    [doc] = asyncio.run(documentos.crear_documentos_y_extraer(BaseDeMentira(), [("F.pdf", "application/pdf", PDF)], 1))
    assert doc.file_bytes == PDF and doc.extraction_error


class SesionDeFotos:
    """Lo que usan guardar_foto y foto_para_pantalla de la sesión."""

    def __init__(self, fila=None, en_lista=True):
        self.fila = fila
        self.en_lista = en_lista
        self.insertado = None
        self.commits = 0

    async def get(self, modelo, clave):
        return self.fila

    async def execute(self, consulta):
        if consulta.__class__.__name__ == "Insert":
            from sqlalchemy.dialects import postgresql

            self.insertado = consulta.compile(dialect=postgresql.dialect()).params
            return None
        return SimpleNamespace(first=lambda: (1,) if self.en_lista else None)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        pass


def test_la_foto_de_una_cadena_va_al_drive_con_su_tamano_de_verdad(drive, monkeypatch):
    from app.services import espacio, relacionados

    async def hay(db, n):
        return True

    monkeypatch.setattr(espacio, "hay_lugar", hay)
    db = SesionDeFotos()
    assert asyncio.run(relacionados.guardar_foto(db, "https://cadena.uy/foto.jpg", JPG))
    assert almacen.es_referencia(db.insertado["jpeg"]) and db.insertado["tamano"] == len(JPG)
    [archivo] = drive.archivos.values()
    assert archivo["clave"].startswith("Fotos de cadenas/") and archivo["tipo"] == "image/jpeg"


def test_la_foto_guardada_sale_del_drive_y_si_no_se_vuelve_a_bajar_de_la_cadena(drive, monkeypatch):
    from app.services import relacionados

    url = f"https://cadena.uy/{uuid.uuid4()}.jpg"
    guardada = asyncio.run(almacen.guardar(almacen.FOTOS_DE_CADENAS, "x.jpg", JPG, "image/jpeg"))
    almacen.almacen().memoria.olvidar()
    db = SesionDeFotos(fila=SimpleNamespace(jpeg=guardada))
    assert asyncio.run(relacionados.foto_para_pantalla(url, db)) == JPG

    otra = f"https://cadena.uy/{uuid.uuid4()}.jpg"
    almacen.almacen().memoria.olvidar()
    drive.falla = ConnectionError("se cortó")

    async def de_la_cadena(u):
        return JPG

    monkeypatch.setattr(relacionados, "miniatura_para_ver", de_la_cadena)
    monkeypatch.setattr(relacionados, "_achicar_para_pantalla", lambda b: b"chica")

    async def no_guardar(db, u, j):
        return False

    monkeypatch.setattr(relacionados, "guardar_foto", no_guardar)
    assert asyncio.run(relacionados.foto_para_pantalla(otra, SesionDeFotos(fila=SimpleNamespace(jpeg=guardada)))) == b"chica"


class SesionDeJobs:
    """Una sesión con un solo job, para store/get_job_result."""

    def __init__(self, job):
        self.job = job

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def commit(self):
        pass


def test_el_resultado_de_una_cenefa_va_al_drive_y_se_baja_de_la_memoria(drive, monkeypatch):
    from app.services.cenefas import jobs

    job = SimpleNamespace(id=uuid.uuid4(), result_bytes=None)

    async def el_job(db, job_id):
        return job

    monkeypatch.setattr(jobs, "AsyncSessionLocal", lambda: SesionDeJobs(job))
    monkeypatch.setattr(jobs, "_get_job", el_job)
    pptx = b"PK\x03\x04" + b"z" * 500
    asyncio.run(jobs.store_job_result(job.id, pptx))
    assert almacen.es_referencia(job.result_bytes)
    [archivo] = drive.archivos.values()
    assert archivo["clave"].startswith("Cenefas/Resultados/") and archivo["clave"].endswith(f"{job.id}.pptx")
    pedidos = len(drive.pedidos)
    assert asyncio.run(jobs.get_job_result(job.id)) == pptx
    assert len(drive.pedidos) == pedidos      # de la memoria: la descarga que sigue a la generación no espera
    # Un PDF se guarda como PDF.
    asyncio.run(jobs.store_job_result(job.id, PDF))
    assert any(f["clave"].endswith(".pdf") and f["tipo"] == "application/pdf" for f in drive.archivos.values())


def test_la_plantilla_de_cenefa_se_lee_del_drive_para_el_render(drive):
    from app.services.cenefas import jobs

    guardado = asyncio.run(almacen.guardar(almacen.CENEFAS_PLANTILLAS, "A4.pptx", b"PK" + b"p" * 100))
    tmpl = SimpleNamespace(definition={"components": []}, category="redexpres", source_pptx=guardado)

    class Sesion:
        async def execute(self, q):
            return SimpleNamespace(scalar_one_or_none=lambda: tmpl)

    definicion, pptx = asyncio.run(jobs._resolve_template_v2(Sesion(), uuid.uuid4()))
    assert pptx == b"PK" + b"p" * 100 and definicion["category"] == "redexpres"


def test_abrir_una_plantilla_que_ya_tiene_la_hoja_no_baja_el_pptx():
    from app.api.routes.cenefas_v2 import _tiene_hoja

    assert _tiene_hoja({"hoja": {"ancho_cm": 21, "alto_cm": 29.7}})
    assert not _tiene_hoja({"hoja": {"ancho_cm": 21}})
    assert not _tiene_hoja({})
    assert not _tiene_hoja(None)


# ---------------------------------------------------------------------------
# El script de la copia (lo puro)
# ---------------------------------------------------------------------------

def test_la_copia_usa_siempre_la_misma_clave_para_la_misma_fila():
    from scripts import archivos_al_drive as s

    t = s.POR_NOMBRE["fotos"]
    cuando = datetime(2026, 12, 3, tzinfo=timezone.utc)
    hash_ = "a" * 64
    c1 = s.clave_fija(t, hash_, f"{hash_}.jpg", cuando)
    assert c1 == s.clave_fija(t, hash_, f"{hash_}.jpg", cuando)
    assert c1.startswith(f"Fotos de cadenas/2026-12/fotos-{hash_}-") and c1.endswith(".jpg")
    assert len(c1.encode("utf-8")) <= almacen.TOPE_CLAVE
    assert {t.corto for t in s.TABLAS} == {"facturacion", "fotos", "plantillas", "adjuntos", "colocacion"}
    assert not any(almacen.AREA_PROHIBIDA.search(t.tabla) for t in s.TABLAS)  # nada de VIP
    with pytest.raises(SystemExit):
        s.elegir("vip_detalle")


def test_huerfanos_son_los_que_nadie_nombra_y_no_son_de_recien():
    from scripts import archivos_al_drive as s

    ahora = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
    viejo = (ahora - timedelta(days=2)).isoformat()
    recien = (ahora - timedelta(minutes=5)).isoformat()
    en_el_drive = [{"id": "a", "creado": viejo}, {"id": "b", "creado": viejo}, {"id": "c", "creado": recien},
                   {"id": "d", "creado": None}]
    assert [f["id"] for f in s.huerfanos(en_el_drive, {"a"}, ahora)] == ["b", "d"]
