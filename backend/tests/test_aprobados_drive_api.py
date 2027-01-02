"""Lo aprobado, al Drive (0143, 01/01/2027), de punta a punta con la API y la base.

Ivan (31/12/2026): «Cuando nosotros aprobamos una imagen, que se guarde automáticamente en el Drive. Se debe crear
la carpeta con el nombre de la acción si no está creada ya (…) Adentro de esa carpeta ordenaríamos con subcarpetas:
Banners, RRSS, etc.» Y lo decidido el 01/01/2027: la agencia no ve el link, el original se copia (no se mueve), una
pieza reabierta sigue en la carpeta hasta que se apruebe la que la reemplaza, y llevar la tarjeta a Finalizado a mano
también guarda lo aprobado.

Con los dos Drive de mentira: el del almacén (app/services/almacen.py, donde van los originales y los ZIP al
entregar) y el de lo aprobado (app/services/aprobados_drive.py, «Materiales aprobados»). Lo puro está en
test_aprobados_drive.py. Necesita TEST_DATABASE_URL, como test_tablero_agencia_api.py (de donde salen las ayudas).
"""
import hashlib
import io
import json
import os
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from sqlalchemy import delete, select, update

    from app.core import alcance
    from app.models.aprobados_drive import CalendarioAprobadoDrive
    from app.models.entregas import CalendarioVersionArchivo, CalendarioVersionZip
    from app.services import almacen
    from app.services import aprobados_drive as ap
    from test_tablero_agencia_api import (
        Cliente, _configurar, _decidir, _decidir_por_imagen, _detalle, _entregar, _espiar_la_ia, _jpeg_de_verdad,
        _pedir_banners, _png_de_verdad, _por_pieza, _zip_de_las_tres, _zip_de_prueba, correr,
    )
    import scripts.aprobados_al_drive as script


@pytest.fixture
def drives(monkeypatch):
    """Los dos Drive de mentira; al terminar, cada uno vuelve a mirar la configuración."""
    _espiar_la_ia(monkeypatch)
    aprobados = ap.usar(ap.AprobadosEnMemoria())
    del_almacen = almacen.EnMemoria()
    almacen.usar(del_almacen)
    yield aprobados, del_almacen
    ap.olvidar()
    almacen.olvidar()


def _con_la_base_de_prueba(monkeypatch, d):
    # La pasada en segundo plano abre sus propias sesiones: que sean de la base de prueba.
    monkeypatch.setattr(ap, "AsyncSessionLocal", d.Sesion)


def _png(ancho, alto, color) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (ancho, alto), color).save(buf, "PNG")
    return buf.getvalue()


def _carpeta(d) -> str:
    return f"{ap.RAIZ}/Ciberlunes {d.sufijo} {d.ciber.desde.year}"


async def _mandar(cliente, tarea_id, version_id, sueltas, *, archivos, con_originales=True, sumar=False):
    """Un envío como lo arma la pantalla desde el 01/01/2027: cada suelta con la vista previa, su miniatura, la
    cabecera y el ORIGINAL (`sueltas`: [(vista previa, original)]). Con `sumar`, a la versión `version_id`."""
    data = {"archivos": json.dumps(archivos)}
    if not sumar:
        data["versionId"] = version_id
    files = []
    for i, (vista, original) in enumerate(sueltas):
        files += [("imagenes", (f"imagen-{i + 1}.jpg", vista, "image/jpeg")),
                  ("miniaturas", (f"miniatura-{i + 1}.jpg", _jpeg_de_verdad(64, 48), "image/jpeg")),
                  ("cabeceras", (f"cabecera-{i + 1}", original[:4096], "application/octet-stream"))]
        if con_originales:
            files.append(("originales", (f"original-{i + 1}", original, "application/octet-stream")))
    ruta = f"/calendario/versiones/{version_id}/archivos" if sumar else f"/calendario/tareas/{tarea_id}/versiones"
    return await cliente.post(ruta, data=data, files=files)


async def _filas(d, tarea_id) -> list:
    async with d.Sesion() as s:
        return (await s.execute(
            select(CalendarioAprobadoDrive).where(CalendarioAprobadoDrive.tarea_id == tarea_id)
            .order_by(CalendarioAprobadoDrive.id)
        )).scalars().all()


async def _original(d, archivo_id):
    async with d.Sesion() as s:
        return (await s.execute(
            select(CalendarioVersionArchivo.original).where(CalendarioVersionArchivo.id == archivo_id)
        )).scalar_one()


def test_imagen_por_imagen_lo_aprobado_queda_en_la_carpeta_de_la_accion(monkeypatch, drives):
    """El ejemplo de Ivan: tres piezas en un ZIP; se aprueba el Checkout y los dos Header vuelven con cambios. El
    Checkout queda en «Materiales aprobados/Ciberlunes … 2027/Banners» con el nombre de la nomenclatura, sacado del
    ZIP (que al entregar fue al Drive del almacén: en la base queda la referencia y «Bajar el ZIP» lo trae de ahí).
    Con el segundo envío se aprueban los Header; el Checkout, que pasó solo, no se guarda dos veces. El botón da el
    link de la carpeta (la única que se comparte) al equipo; a la agencia, 403."""
    aprobados, del_almacen = drives

    async def prueba(d):
        _con_la_base_de_prueba(monkeypatch, d)
        lucia, a1 = Cliente(d.http, d.lucia), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        v1, v2 = f"ve-ad1-{d.sufijo}", f"ve-ad2-{d.sufijo}"
        tres = _zip_de_las_tres()
        r = await _entregar(a1, tarea_id, v1, zip_=("piezas.zip", tres), ya_subidas="[]")
        assert r.status_code == 201, r.text

        # El ZIP (ya con los nombres nuevos) está en el Drive del almacén: en la base, solo la referencia.
        async with d.Sesion() as s:
            valor = (await s.execute(
                select(CalendarioVersionZip.datos).where(CalendarioVersionZip.version_id == v1))).scalar_one()
        ref = almacen.referencia_de(valor)
        assert ref is not None and ref.clave.startswith(f"{almacen.ENTREGAS_ZIP}/")
        bajado = await lucia.get(f"/calendario/versiones/{v1}/zip")
        assert bajado.status_code == 200 and hashlib.sha256(bajado.content).hexdigest() == ref.sha256
        envio = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][0]
        assert envio["zip"]["guardado"] is True
        piezas = _por_pieza(envio)
        with zipfile.ZipFile(io.BytesIO(bajado.content)) as zf:
            assert sorted(zf.namelist()) == sorted(a["nombre"] for a in envio["archivos"])
            checkout_en_el_zip = zf.read(piezas["Checkout"]["nombre"])

        # Nada aprobado todavía: el botón no tiene link.
        estado = (await lucia.get(f"/calendario/tareas/{tarea_id}/aprobados")).json()
        assert estado["link"] is None and estado["archivados"] == 0 and estado["tarea"]["archivados"] == 0

        web, mobile, checkout = (piezas[p]["id"] for p in ("Header (web)", "Header (mobile)", "Checkout"))
        r = await _decidir_por_imagen(lucia, v1, "cambios", {
            web: ("cambios", "El logo más grande"), mobile: ("cambios", "El precio va en rojo"),
            checkout: ("aprobada", None)})
        assert r.status_code == 200 and r.json()["resultado"] == "cambios", r.text
        carpeta = _carpeta(d)
        assert aprobados.rutas() == [f"{carpeta}/Banners/{piezas['Checkout']['nombre']}"]
        (guardado,) = aprobados.archivos.values()
        assert guardado["datos"] == checkout_en_el_zip and guardado["tipo"] == "image/jpeg"
        # Solo la carpeta de la acción se comparte; «Materiales aprobados» queda privada.
        assert [aprobados.ruta(c) for c in aprobados.compartidas] == [carpeta]

        # El segundo envío: los dos Header. El Checkout pasa solo, ya aprobado.
        zip2 = _zip_de_prueba({"web v2.png": _png_de_verdad(1920, 416), "mobile v2.jpg": _jpeg_de_verdad(640, 260, "red")})
        r = await _entregar(a1, tarea_id, v2, zip_=("v2.zip", zip2), ya_subidas="[]")
        assert r.status_code == 201 and r.json()["arrastrados"] == 1, r.text
        envio2 = (await _detalle(lucia, tarea_id))["fases"][0]["versiones"][1]
        r = await _decidir_por_imagen(lucia, v2, "aprobada", {a["id"]: ("aprobada", None) for a in _por_pieza(envio2).values()})
        assert r.status_code == 200 and r.json()["resultado"] == "aprobada", r.text
        assert aprobados.rutas() == sorted(f"{carpeta}/Banners/{a['nombre']}" for a in _por_pieza(envio2).values())
        assert aprobados.pedidos.count("subir") == 3   # el Checkout no se guardó dos veces
        assert aprobados.pedidos.count("compartir") == 1

        estado = (await lucia.get(f"/calendario/tareas/{tarea_id}/aprobados")).json()
        (id_carpeta,) = aprobados.compartidas
        assert estado == {"link": f"https://drive.google.com/drive/folders/{id_carpeta}", "carpeta": carpeta.split("/")[1],
                          "archivados": 3, "pendientes": 0, "fallidos": 0, "sinOriginal": [],
                          "tarea": {"archivados": 3, "pendientes": 0, "fallidos": 0, "sinOriginal": []}}
        de_la_accion = (await lucia.get(f"/calendario/barras/{d.ciber.id}/aprobados")).json()
        assert de_la_accion["link"] == estado["link"] and de_la_accion["archivados"] == 3 and "tarea" not in de_la_accion
        # La agencia no ve el link (la carpeta junta lo de todas las agencias de la acción).
        for ruta in (f"/calendario/tareas/{tarea_id}/aprobados", f"/calendario/barras/{d.ciber.id}/aprobados"):
            r = await a1.get(ruta)
            assert r.status_code == 403 and r.json()["detail"] == "Lo aprobado en el Drive lo ve el equipo"
        # Otra agencia ni sabe que la tarjeta existe; una acción que no existe, tampoco.
        assert (await Cliente(d.http, d.promo).get("/calendario/tareas/ta-no-existe/aprobados")).status_code == 404
        assert (await lucia.get("/calendario/barras/br-no-existe/aprobados")).status_code == 404
    correr(prueba)


def test_las_sueltas_guardan_su_original_y_lo_reemplazado_pasa_a_versiones_anteriores(monkeypatch, drives):
    """De una suelta viaja el ORIGINAL (un PNG de verdad; la vista previa es un JPG achicado): va al Drive del
    almacén al entregar y, al aprobarla, se COPIA del lado de Google a la carpeta (no se sube de nuevo ni se mueve).
    Reabierta, sigue en la carpeta hasta que se aprueba la que la reemplaza; ahí pasa a «Versiones anteriores», con
    la fecha en que se había aprobado, y la nueva queda en su lugar."""
    aprobados, del_almacen = drives

    async def prueba(d):
        _con_la_base_de_prueba(monkeypatch, d)
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        original = _png_de_verdad(412, 157)
        fila = {"parte": 0, "nombre": "check.png", "ancho": 412, "alto": 157, "peso": len(original),
                "tipo": "image/png", "pieza": "BANNER-CHECKOUT"}
        v1, v2 = f"ve-as1-{d.sufijo}", f"ve-as2-{d.sufijo}"
        r = await _mandar(a1, tarea_id, v1, [(_jpeg_de_verdad(412, 157), original)], archivos=[fila])
        assert r.status_code == 201, r.text
        (archivo,) = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["archivos"]
        ref = almacen.referencia_de(await _original(d, archivo["id"]))
        assert ref is not None and ref.clave.startswith(f"{almacen.ENTREGAS_ORIGINALES}/")
        assert del_almacen.archivos[ref.id]["datos"] == original and ref.n == len(original)

        assert (await _decidir(lider, v1, "aprobada")).status_code == 200
        carpeta = _carpeta(d)
        nombre = archivo["nombre"]
        assert nombre.endswith(".png") and aprobados.rutas() == [f"{carpeta}/Banners/{nombre}"]
        (copia,) = aprobados.archivos.values()
        assert copia["copia_de"] == ref.id and "subir" not in aprobados.pedidos
        # El original sigue en el almacén (se copió, no se movió).
        assert ref.id in del_almacen.archivos

        # Reabierta: la aprobada sigue en la carpeta mientras tanto.
        r = await lider.post(f"/calendario/tareas/{tarea_id}/devolver", json={"comentario": "El precio va en rojo"})
        assert r.status_code == 200, r.text
        assert aprobados.rutas() == [f"{carpeta}/Banners/{nombre}"]
        otro = _png(412, 157, "red")
        r = await _mandar(a1, tarea_id, v2, [(_jpeg_de_verdad(412, 157, "red"), otro)],
                          archivos=[{**fila, "peso": len(otro)}])
        assert r.status_code == 201, r.text
        assert aprobados.rutas() == [f"{carpeta}/Banners/{nombre}"]
        assert (await _decidir(lider, v2, "aprobada")).status_code == 200
        raiz, ext = nombre.rsplit(".", 1)
        fecha = (await _filas(d, tarea_id))[0].archivado_at
        assert aprobados.rutas() == sorted([
            f"{carpeta}/Banners/{nombre}",
            f"{carpeta}/{ap.ANTERIORES}/Banners/{raiz} (aprobada el {alcance.hoy_en_uruguay(fecha):%d-%m-%Y}).{ext}",
        ])
        filas = await _filas(d, tarea_id)
        assert [(f.estado, f.subcarpeta) for f in filas] == [
            (ap.ANTERIOR, f"{ap.ANTERIORES}/Banners"), (ap.ARCHIVADO, "Banners")]
        estado = (await lider.get(f"/calendario/tareas/{tarea_id}/aprobados")).json()
        assert estado["archivados"] == 1 and estado["tarea"]["archivados"] == 1
    correr(prueba)


def test_sin_drive_lo_anotado_espera_y_si_falla_se_reintenta(monkeypatch, drives):
    """Aprobar es instantáneo aunque el Drive no ande: queda anotado y se reintenta (5, 10, 20… minutos). Una suelta
    de una pantalla de antes (sin el original) no se guarda: queda «sin el original» y el botón lo dice, para pedírselo
    a la agencia. Sin el Drive del almacén, el original va a la base (con el tope de los ZIP) y de ahí al Drive al
    aprobarlo."""
    aprobados, _ = drives

    async def prueba(d):
        _con_la_base_de_prueba(monkeypatch, d)
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        v1 = f"ve-sd1-{d.sufijo}"
        original = _png_de_verdad(412, 157)
        fila = {"parte": 0, "nombre": "check.png", "ancho": 412, "alto": 157, "pieza": "BANNER-CHECKOUT"}
        web = _zip_de_prueba({"web.png": _png_de_verdad(1920, 416)})
        # Una pantalla de antes: sin `originales`.
        data = {"versionId": v1, "archivos": json.dumps([fila, {"indice": 0, "pieza": "BANNER-HEADER-WEB"}]),
                "zipYaSubidas": "[]"}
        files = [("imagenes", ("i.jpg", _jpeg_de_verdad(412, 157), "image/jpeg")),
                 ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 48), "image/jpeg")),
                 ("cabeceras", ("c", original, "application/octet-stream")),
                 ("zip", ("web.zip", web, "application/zip"))]
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data=data, files=files)
        assert r.status_code == 201, r.text

        aprobados.falla = RuntimeError("Drive contestó 503")
        antes = datetime.now(timezone.utc)
        assert (await _decidir(lider, v1, "aprobada")).status_code == 200
        suelta, del_zip = await _filas(d, tarea_id)
        assert (suelta.estado, suelta.error) == (ap.SIN_ORIGINAL, ap.SIN_EL_ORIGINAL)
        assert del_zip.estado == ap.PENDIENTE and del_zip.intentos == 1 and "RuntimeError" in del_zip.error
        assert del_zip.proximo_intento_at >= antes + timedelta(minutes=ap.ESPERA_PRIMERA_MIN) - timedelta(seconds=5)
        estado = (await lider.get(f"/calendario/tareas/{tarea_id}/aprobados")).json()
        nombres = [a["nombre"] for a in (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["archivos"]]
        assert estado["link"] is None and estado["pendientes"] == 1 and estado["sinOriginal"] == [nombres[0]]

        # Antes de su hora no se reintenta; después, sí.
        assert await ap.archivar_pendientes(sesiones=d.Sesion, drive=aprobados) == {}
        hecho = await ap.archivar_pendientes(sesiones=d.Sesion, drive=aprobados,
                                             ahora=datetime.now(timezone.utc) + timedelta(minutes=6))
        assert hecho == {ap.ARCHIVADO: 1}
        assert aprobados.rutas() == [f"{_carpeta(d)}/Banners/{nombres[1]}"]
        estado = (await lider.get(f"/calendario/tareas/{tarea_id}/aprobados")).json()
        assert estado["archivados"] == 1 and estado["pendientes"] == 0 and estado["sinOriginal"] == [nombres[0]]

        # Sin el Drive de lo aprobado (una PC), lo anotado espera.
        ap.usar(None)
        assert await ap.archivar_pendientes(sesiones=d.Sesion) == {"sinDrive": True}
        ap.usar(aprobados)

        # Sin el Drive del almacén: el original va a la base y, aprobado, se sube desde ahí.
        almacen.usar(None)
        tarea_2, _ = await _pedir_banners(d, d.lider)
        v2 = f"ve-sd2-{d.sufijo}"
        r = await _mandar(a1, tarea_2, v2, [(_jpeg_de_verdad(412, 157), original)], archivos=[fila])
        assert r.status_code == 201, r.text
        (archivo,) = (await _detalle(lider, tarea_2))["fases"][0]["versiones"][0]["archivos"]
        assert await _original(d, archivo["id"]) == original
        assert (await _decidir(lider, v2, "aprobada")).status_code == 200
        subido = [a for a in aprobados.archivos.values() if a["datos"] == original]
        assert len(subido) == 1 and subido[0]["tipo"] == "image/png"
    correr(prueba)


def test_un_original_que_no_es_el_que_se_midio_o_pasa_del_tope_no_se_guarda(monkeypatch, drives):
    """El original tiene que empezar con la cabecera que se midió (es el archivo que se nombró): si no, no se guarda.
    Y lo que pasa de 25 MB tampoco (la entrega sale igual: si se aprueba, se le pide a la agencia)."""
    _, del_almacen = drives

    async def prueba(d):
        _con_la_base_de_prueba(monkeypatch, d)
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        original = _png_de_verdad(412, 157)
        fila = {"parte": 0, "nombre": "check.png", "ancho": 412, "alto": 157, "pieza": "BANNER-CHECKOUT"}
        files = [("imagenes", ("i.jpg", _jpeg_de_verdad(412, 157), "image/jpeg")),
                 ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 48), "image/jpeg")),
                 ("cabeceras", ("c", original, "application/octet-stream")),
                 ("originales", ("o", _png_de_verdad(500, 157), "application/octet-stream"))]
        r = await a1.post(f"/calendario/tareas/{tarea_id}/versiones",
                          data={"versionId": f"ve-ot1-{d.sufijo}", "archivos": json.dumps([fila])}, files=files)
        assert r.status_code == 201, r.text
        (archivo,) = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["archivos"]
        assert await _original(d, archivo["id"]) is None and del_almacen.archivos == {}

        from app.services import entregas as reglas
        monkeypatch.setattr(reglas, "MAX_BYTES_ORIGINAL", len(original) - 1)
        r = await _mandar(a1, tarea_id, f"ve-ot2-{d.sufijo}", [(_jpeg_de_verdad(412, 157), original)], archivos=[fila])
        assert r.status_code == 201, r.text
        ultima = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][-1]["archivos"][0]
        assert await _original(d, ultima["id"]) is None and del_almacen.archivos == {}
    correr(prueba)


def test_sumar_archivos_tambien_manda_el_original(monkeypatch, drives):
    """Lo que se suma a un envío que espera revisión lleva su original, como al entregar."""
    aprobados, del_almacen = drives

    async def prueba(d):
        _con_la_base_de_prueba(monkeypatch, d)
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        v1 = f"ve-su1-{d.sufijo}"
        web = _png_de_verdad(1920, 416)
        r = await _mandar(a1, tarea_id, v1, [(_jpeg_de_verdad(1600, 347), web)], archivos=[
            {"parte": 0, "nombre": "web.png", "ancho": 1920, "alto": 416, "pieza": "BANNER-HEADER-WEB"}])
        assert r.status_code == 201, r.text
        checkout = _png_de_verdad(412, 157)
        r = await _mandar(a1, tarea_id, v1, [(_jpeg_de_verdad(412, 157), checkout)], sumar=True, archivos=[
            {"parte": 0, "nombre": "check.png", "ancho": 412, "alto": 157, "pieza": "BANNER-CHECKOUT"}])
        assert r.status_code == 201, r.text
        archivos = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["archivos"]
        assert len(archivos) == 2
        refs = [almacen.referencia_de(await _original(d, a["id"])) for a in archivos]
        assert [del_almacen.archivos[r.id]["datos"] for r in refs] == [web, checkout]
        assert (await _decidir(lider, v1, "aprobada")).status_code == 200
        assert sorted(a["copia_de"] for a in aprobados.archivos.values()) == sorted(r.id for r in refs)
    correr(prueba)


def test_llevarla_a_finalizado_a_mano_tambien_guarda_lo_aprobado(monkeypatch, drives):
    """Ivan (01/01/2027): llevar la tarjeta a Finalizado a mano también guarda lo aprobado. Se da por aprobada, así
    que lo que esperaba revisión también va. Lo que volvió con cambios, no."""
    aprobados, _ = drives

    async def prueba(d):
        _con_la_base_de_prueba(monkeypatch, d)
        lider, lucia, a1, aprob2 = (Cliente(d.http, u) for u in (d.lider, d.lucia, d.a1, d.aprob2))
        tarea_id, _ = await _pedir_banners(d, d.lider)
        r = await _configurar(lider, d, tarea_id, aprobadores=[d.aprob2.id])
        assert r.status_code == 200, r.text
        v1 = f"ve-fm1-{d.sufijo}"
        assert (await _entregar(a1, tarea_id, v1, zip_=("piezas.zip", _zip_de_las_tres()), ya_subidas="[]")).status_code == 201
        # Lucía no está en la cadena ni gestiona tareas: moverla es «a mano».
        r = await lucia.post(f"/calendario/tareas/{tarea_id}/mover", json={"desde": "esperando", "a": "finalizado"})
        assert r.status_code == 200 and r.json()["accion"] == "a-mano", r.text
        envio = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]
        assert aprobados.rutas() == sorted(f"{_carpeta(d)}/Banners/{a['nombre']}" for a in envio["archivos"])

        # Otra: vuelve con cambios y solo el Checkout aprobado; a mano a Finalizado no suma los que tienen cambios.
        tarea_2, _ = await _pedir_banners(d, d.lider)
        assert (await _configurar(lider, d, tarea_2, aprobadores=[d.aprob2.id])).status_code == 200
        v2 = f"ve-fm2-{d.sufijo}"
        assert (await _entregar(a1, tarea_2, v2, zip_=("piezas.zip", _zip_de_las_tres("red")), ya_subidas="[]")).status_code == 201
        piezas = _por_pieza((await _detalle(lider, tarea_2))["fases"][0]["versiones"][0])
        r = await _decidir_por_imagen(aprob2, v2, "cambios", {
            piezas["Header (web)"]["id"]: ("cambios", "Más grande"), piezas["Header (mobile)"]["id"]: ("cambios", "Rojo"),
            piezas["Checkout"]["id"]: ("aprobada", None)})
        assert r.status_code == 200, r.text
        antes = len(aprobados.archivos)
        r = await lider.post(f"/calendario/tareas/{tarea_2}/mover", json={"desde": "en-proceso", "a": "finalizado"})
        assert r.status_code == 200 and r.json()["accion"] == "a-mano", r.text
        assert len(aprobados.archivos) == antes
        assert [f.estado for f in await _filas(d, tarea_2)] == [ap.ARCHIVADO]
    correr(prueba)


def test_el_script_de_lo_de_antes(monkeypatch, drives):
    """scripts/aprobados_al_drive.py: por defecto no cambia nada y dice qué haría. Lo del ZIP se guarda; una suelta
    de antes (solo la vista previa) no: se lista y queda «sin el original»; con --con-vistas-previas, se guarda con
    « (vista previa)» en el nombre. --reintentar vuelve a poner en la fila lo fallido."""
    aprobados, _ = drives

    async def prueba(d):
        _con_la_base_de_prueba(monkeypatch, d)
        lider, a1 = Cliente(d.http, d.lider), Cliente(d.http, d.a1)
        tarea_id, _ = await _pedir_banners(d, d.lider)
        v1 = f"ve-sc1-{d.sufijo}"
        fila = {"parte": 0, "nombre": "check.png", "ancho": 412, "alto": 157, "pieza": "BANNER-CHECKOUT"}
        data = {"versionId": v1, "archivos": json.dumps([fila, {"indice": 0, "pieza": "BANNER-HEADER-WEB"}]),
                "zipYaSubidas": "[]"}
        files = [("imagenes", ("i.jpg", _jpeg_de_verdad(412, 157), "image/jpeg")),
                 ("miniaturas", ("m.jpg", _jpeg_de_verdad(64, 48), "image/jpeg")),
                 ("cabeceras", ("c", _png_de_verdad(412, 157), "application/octet-stream")),
                 ("zip", ("web.zip", _zip_de_prueba({"web.png": _png_de_verdad(1920, 416)}), "application/zip"))]
        assert (await a1.post(f"/calendario/tareas/{tarea_id}/versiones", data=data, files=files)).status_code == 201
        # Como si se hubiera aprobado antes de la 0143: sin el Drive, y después sin lo anotado.
        ap.usar(None)
        assert (await _decidir(lider, v1, "aprobada")).status_code == 200
        ap.usar(aprobados)
        async with d.Sesion() as s:
            await s.execute(delete(CalendarioAprobadoDrive).where(CalendarioAprobadoDrive.tarea_id == tarea_id))
            await s.commit()
        suelta, del_zip = (await _detalle(lider, tarea_id))["fases"][0]["versiones"][0]["archivos"]

        dicho: list[str] = []
        r = await script.correr(sesiones=d.Sesion, drive=aprobados, avisar=dicho.append)
        assert r[script.SE_GUARDA] >= 1 and r[script.VISTA_PREVIA] >= 1
        assert await _filas(d, tarea_id) == [] and aprobados.archivos == {}
        assert any(suelta["nombre"] in linea for linea in dicho) and dicho[-1] == "Sin --aplicar no se cambia nada."

        r = await script.correr(aplicar=True, sesiones=d.Sesion, drive=aprobados, avisar=dicho.append)
        filas = {f.archivo_id: f for f in await _filas(d, tarea_id)}
        assert filas[del_zip["id"]].estado == ap.ARCHIVADO and filas[suelta["id"]].estado == ap.SIN_ORIGINAL
        assert f"{_carpeta(d)}/Banners/{del_zip['nombre']}" in aprobados.rutas()
        # Otra vez: no hay nada nuevo para anotar.
        assert (await script.correr(aplicar=True, sesiones=d.Sesion, drive=aprobados, avisar=dicho.append))["anotados"] == 0

        r = await script.correr(aplicar=True, con_vistas_previas=True, sesiones=d.Sesion, drive=aprobados,
                                avisar=dicho.append)
        fila_suelta = next(f for f in await _filas(d, tarea_id) if f.archivo_id == suelta["id"])
        assert fila_suelta.estado == ap.ARCHIVADO and fila_suelta.de_vista_previa is True
        raiz = suelta["nombre"].rsplit(".", 1)[0]
        assert f"{_carpeta(d)}/Banners/{raiz} (vista previa).jpg" in aprobados.rutas()

        # --reintentar: lo fallido vuelve a la fila.
        async with d.Sesion() as s:
            await s.execute(update(CalendarioAprobadoDrive).where(CalendarioAprobadoDrive.id == fila_suelta.id)
                            .values(estado=ap.FALLIDO, intentos=ap.MAX_INTENTOS))
            await s.commit()
        await script.correr(reintentar=True, aplicar=True, sesiones=d.Sesion, drive=aprobados, avisar=dicho.append)
        fila_suelta = next(f for f in await _filas(d, tarea_id) if f.archivo_id == suelta["id"])
        assert fila_suelta.estado == ap.ARCHIVADO and fila_suelta.intentos == 0
    correr(prueba)
