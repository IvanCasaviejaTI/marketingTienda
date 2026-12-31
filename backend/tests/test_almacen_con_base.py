"""El almacén en el Drive, de punta a punta con una base de verdad (TEST_DATABASE_URL; sin ella se saltean, el CI
las corre): un adjunto del pedido va al Drive y se baja igual, y el script de la copia lleva lo de antes una sola
vez. El Drive es el de mentira del almacén (EnMemoria): ninguna prueba sale a Google."""
import os

import pytest

from app.services import almacen

URL = os.environ.get("TEST_DATABASE_URL")
PDF = b"%PDF-1.4\n" + b"x" * 200

if URL:
    from sqlalchemy import select

    import app.core.database as base
    from app.models.adjuntos import CalendarioAdjunto
    from app.models.facturacion_documento import FacturacionDocumento
    from scripts import archivos_al_drive as copia
    from test_tablero_agencia_api import Cliente, _pedir_banners, correr

_con_base = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")


@_con_base
def test_el_adjunto_del_pedido_va_al_drive_la_agencia_lo_baja_y_al_sacarlo_se_va_del_drive():
    async def prueba(d):
        donde = almacen.EnMemoria()
        almacen.usar(donde)
        lucia, ana, lider = Cliente(d.http, d.lucia), Cliente(d.http, d.a1), Cliente(d.http, d.lider)
        tarea_id, _ = await _pedir_banners(d, d.lucia)
        r = await lucia.post(f"/calendario/tareas/{tarea_id}/adjuntos",
                             files=[("archivos", ("Referencias.pdf", PDF, "application/octet-stream"))])
        assert r.status_code == 201, r.text
        [adj] = r.json()["adjuntos"]
        assert adj["tamano"] == len(PDF)
        async with d.Sesion() as s:
            datos = (await s.execute(
                select(CalendarioAdjunto.datos).where(CalendarioAdjunto.id == adj["id"])
            )).scalar_one()
        assert almacen.es_referencia(datos), "la base guarda solo dónde está"
        assert [f["datos"] for f in donde.archivos.values()] == [PDF]

        almacen.almacen().memoria.olvidar()   # como otro proceso: sale del Drive
        r = await ana.get(f"/calendario/adjuntos/{adj['id']}")
        assert r.status_code == 200, r.text
        assert r.content == PDF

        r = await lider.delete(f"/calendario/adjuntos/{adj['id']}")
        assert r.status_code == 200, r.text
        assert donde.archivos == {}
    correr(prueba)


@_con_base
def test_la_copia_lleva_lo_de_la_base_al_drive_una_sola_vez_y_sabe_que_es_suyo():
    async def prueba(d):
        donde = almacen.EnMemoria()
        alm = almacen.usar(donde)
        async with d.Sesion() as s:
            doc = FacturacionDocumento(filename="Factura vieja.pdf", content_type="application/pdf",
                                       file_size_bytes=len(PDF), file_bytes=PDF, status="pendiente_revision")
            s.add(doc)
            await s.commit()
            doc_id = doc.id
        antes = base.AsyncSessionLocal
        base.AsyncSessionLocal = d.Sesion
        callado = lambda *_: None  # noqa: E731
        try:
            sin_aplicar = await copia.copiar_tabla(alm, copia.POR_NOMBRE["facturacion"], False, None, 0, callado)
            assert sin_aplicar["copiadas"] == 0 and donde.archivos == {}, "sin --aplicar no cambia nada"
            primera = await copia.copiar_tabla(alm, copia.POR_NOMBRE["facturacion"], True, None, 0, callado)
            segunda = await copia.copiar_tabla(alm, copia.POR_NOMBRE["facturacion"], True, None, 0, callado)
            nombrados = await copia.ids_nombrados()
        finally:
            base.AsyncSessionLocal = antes
        assert primera["copiadas"] >= 1 and primera["fallaron"] == 0
        assert segunda["copiadas"] == 0, "lo ya copiado no se vuelve a tocar"
        async with d.Sesion() as s:
            guardado = (await s.execute(
                select(FacturacionDocumento.file_bytes).where(FacturacionDocumento.id == doc_id)
            )).scalar_one()
        ref = almacen.referencia_de(guardado)
        assert ref is not None and ref.clave.startswith("Facturación/") and f"facturacion-{doc_id}-" in ref.clave
        alm.memoria.olvidar()
        assert await almacen.leer(guardado) == PDF
        assert ref.id in nombrados
    correr(prueba)
