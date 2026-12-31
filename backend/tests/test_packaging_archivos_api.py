"""Packaging de punta a punta con la API y una base de verdad (0132, 29/12/2026): la marca aparte del producto,
«Ajustar legales» que arranca en Legales, los archivos del pedido (troquel y legales) y las entregas de cada área,
que hasta que quien coordina las aprueba ven solo quien las subió y quien coordina. Y lo que manda quien coordina,
que es un comentario y no una entrega (31/12/2026): sin «Aprobada» y con aviso a los del pedido.

El Storage es uno de mentira (S3Falso): guarda en memoria y firma links que no salen a ningún lado. Necesitan
TEST_DATABASE_URL; corren en una transacción que se deshace al final. Lo puro está en test_packaging.py.
"""
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="Sin TEST_DATABASE_URL: estas pruebas necesitan una base Postgres")

if URL:
    from datetime import datetime, timezone

    from sqlalchemy import func, select

    from app.api.routes.packaging import PERMISO_CREAR, PERMISO_GESTIONAR, PERMISO_VER_PEDIDO, PERMISO_VER_TABLERO
    from app.core.config import settings
    from app.models.audit_log import AuditLog
    from app.models.notificacion import Notificacion
    from app.models.packaging import PackagingArchivo, PackagingEntrega, PackagingSolicitud
    from app.services import packaging_archivos as pa
    from app.services import packaging_comentarios as pc
    from test_tablero_agencia_api import Cliente, _persona, correr

PDF = b"%PDF-1.7\n" + b"0" * 2000
AI = b"%PDF-1.5\n%Illustrator\n" + b"0" * 2000
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 500


class S3Falso:
    """Lo mínimo del cliente S3 que usa packaging_archivos.Almacen, en memoria."""

    def __init__(self):
        self.buckets: set[str] = set()
        self.objetos: dict[str, tuple[bytes, str]] = {}

    def head_bucket(self, Bucket):
        if Bucket not in self.buckets:
            raise RuntimeError("NoSuchBucket")

    def create_bucket(self, Bucket):
        self.buckets.add(Bucket)

    def upload_fileobj(self, archivo, bucket, clave, ExtraArgs=None):
        self.objetos[clave] = (archivo.read(), (ExtraArgs or {}).get("ContentType", ""))

    def generate_presigned_url(self, _op, Params, ExpiresIn):
        return f"https://storage.prueba/{Params['Bucket']}/{Params['Key']}?X-Amz-Signature=firma&X-Amz-Expires={ExpiresIn}"

    def delete_object(self, Bucket, Key):
        self.objetos.pop(Key, None)

    def list_objects_v2(self, Bucket, Prefix=""):
        return {"Contents": [{"Key": k, "Size": len(v[0])} for k, v in self.objetos.items() if k.startswith(Prefix)]}


@pytest.fixture
def s3(monkeypatch):
    falso = S3Falso()
    alm = pa.Almacen(falso)
    monkeypatch.setattr(pa, "almacen", lambda: alm)
    return falso


def _pedido(**cambios):
    datos = {"marca": "VDS", "producto": "Galletitas 200 g", "tipo_trabajo": "hacer_de_cero", "manual": "basico"}
    datos.update(cambios)
    return datos


def _archivo(nombre, datos, tipo="application/octet-stream"):
    return ("archivos", (nombre, datos, tipo))


async def _gente(d):
    g = type("Gente", (), {})()
    g.comercial = await _persona(d, "Comercial Pkg", permisos=(PERMISO_VER_PEDIDO, PERMISO_CREAR))
    g.otro_comercial = await _persona(d, "Otro Comercial Pkg", permisos=(PERMISO_VER_PEDIDO, PERMISO_CREAR))
    g.disenio = await _persona(d, "Diseno Pkg", permisos=(PERMISO_VER_TABLERO,))
    g.legales = await _persona(d, "Legales Pkg", permisos=(PERMISO_VER_TABLERO,))
    g.coordina = await _persona(d, "Coordina Pkg", permisos=(PERMISO_VER_TABLERO, PERMISO_GESTIONAR))
    return g


def test_la_marca_va_aparte_y_ajustar_legales_arranca_en_legales(s3):
    async def prueba(d):
        g = await _gente(d)
        c = Cliente(d.http, g.comercial)

        r = await c.post("/packaging/solicitudes", json=_pedido(tipo_trabajo="ajustar_legales"))
        assert r.status_code == 201, r.text
        assert r.json()["estado"] == "legales" and r.json()["marca"] == "VDS" and r.json()["producto"] == "Galletitas 200 g"
        for tipo in ("ajustar_diseno", "hacer_de_cero"):
            r = await c.post("/packaging/solicitudes", json=_pedido(tipo_trabajo=tipo))
            assert r.status_code == 201 and r.json()["estado"] == "diseno", (tipo, r.text)
        r = await c.post("/packaging/solicitudes", json=_pedido(tipo_trabajo="otros", detalle_trabajo="Etiqueta"))
        assert r.status_code == 201 and r.json()["estado"] == "diseno"

        # La marca es obligatoria y el premium, solo de Tienda Inglesa.
        sin_marca = _pedido()
        sin_marca.pop("marca")
        assert (await c.post("/packaging/solicitudes", json=sin_marca)).status_code == 422
        r = await c.post("/packaging/solicitudes", json=_pedido(manual="premium"))
        assert r.status_code == 422 and "solo de Tienda Inglesa" in r.text
        r = await c.post("/packaging/solicitudes", json=_pedido(marca="Tienda Inglesa", manual="premium"))
        assert r.status_code == 201 and r.json()["manual"] == "premium"

        # Quien coordina le cambia el tipo a un pedido que ya está: no se mueve solo de etapa.
        pedido_id = r.json()["id"]
        coordina = Cliente(d.http, g.coordina)
        r = await coordina.patch(f"/packaging/solicitudes/{pedido_id}", json={"tipo_trabajo": "ajustar_legales"})
        assert r.status_code == 200 and r.json()["estado"] == "diseno" and r.json()["tipo_trabajo"] == "ajustar_legales"
        # Si le cambia la marca a otra, el premium ya no va.
        r = await coordina.patch(f"/packaging/solicitudes/{pedido_id}", json={"marca": "VDS"})
        assert r.status_code == 422 and "solo de Tienda Inglesa" in r.json()["detail"]
        r = await coordina.patch(f"/packaging/solicitudes/{pedido_id}", json={"producto": "   "})
        assert r.status_code == 422 and r.json()["detail"] == "Escribí el producto."
        r = await coordina.patch(f"/packaging/solicitudes/{pedido_id}", json={"marca": "VDS", "manual": "basico"})
        assert r.status_code == 200 and r.json()["marca"] == "VDS" and r.json()["manual"] == "basico"
    correr(prueba)


def test_crear_un_pedido_con_archivos_en_el_troquel_y_en_los_legales(s3):
    async def prueba(d):
        g = await _gente(d)
        c = Cliente(d.http, g.comercial)
        r = await c.post("/packaging/solicitudes", json=_pedido(troquel="https://drive.example/troquel"))
        assert r.status_code == 201, r.text
        pedido = r.json()

        # Quien lo pidió adjunta al troquel (además del enlace) y a los legales.
        r = await c.post(f"/packaging/solicitudes/{pedido['id']}/archivos", data={"campo": "troquel"},
                         files=[_archivo("Troquel galletitas.pdf", PDF, "application/pdf"), _archivo("Envase.ai", AI)])
        assert r.status_code == 201, r.text
        r = await c.post(f"/packaging/solicitudes/{pedido['id']}/archivos", data={"campo": "legales"},
                         files=[_archivo("Rótulo nutricional.png", PNG, "image/png")])
        assert r.status_code == 201, r.text
        archivos = r.json()["archivos"]
        assert [(a["campo"], a["nombre"]) for a in archivos] == [
            ("troquel", "Troquel galletitas.pdf"), ("troquel", "Envase.ai"), ("legales", "Rótulo nutricional.png")]
        assert all(a["puedo_sacar"] and a["subido_por"] == "Comercial Pkg" for a in archivos)
        # Los bytes están en el Storage (no en la base), con una clave sin tildes que termina en el nombre.
        assert sorted(k.rsplit("/", 1)[1] for k in s3.objetos) == ["Envase.ai", "Rotulo nutricional.png", "Troquel galletitas.pdf"]
        assert all(k.startswith(f"pedidos/{pedido['id']}/pa-") for k in s3.objetos)
        assert s3.objetos[next(k for k in s3.objetos if k.endswith(".pdf"))] == (PDF, "application/pdf")

        # Otra persona que también pide no adjunta a un pedido ajeno; quien solo mira el tablero, tampoco.
        r = await Cliente(d.http, g.otro_comercial).post(
            f"/packaging/solicitudes/{pedido['id']}/archivos", data={"campo": "troquel"}, files=[_archivo("x.pdf", PDF)])
        assert r.status_code == 403
        r = await Cliente(d.http, g.disenio).post(
            f"/packaging/solicitudes/{pedido['id']}/archivos", data={"campo": "troquel"}, files=[_archivo("x.pdf", PDF)])
        assert r.status_code == 403
        r = await c.post(f"/packaging/solicitudes/{pedido['id']}/archivos", data={"campo": "otro"}, files=[_archivo("x.pdf", PDF)])
        assert r.status_code == 422

        # Todo el que entra al tablero los ve desde el principio y los baja con un link firmado.
        disenio = Cliente(d.http, g.disenio)
        r = await disenio.get(f"/packaging/solicitudes/{pedido['id']}/ficha")
        assert r.status_code == 200, r.text
        ficha = r.json()
        assert len(ficha["archivos"]) == 3 and ficha["entregas"] == []
        assert ficha["puedo_adjuntar"] is False and ficha["puedo_revisar"] is False
        assert not any(a["puedo_sacar"] for a in ficha["archivos"])
        r = await disenio.get(f"/packaging/archivos/{ficha['archivos'][0]['id']}/enlace")
        assert r.status_code == 200, r.text
        assert "X-Amz-Signature" in r.json()["url"] and r.json()["nombre"] == "Troquel galletitas.pdf"
        assert r.json()["vence_en"] == pa.ENLACE_SEGUNDOS
        # Quien no entra al tablero no ve la ficha ni baja (el que pidió sin tablero, tampoco).
        assert (await c.get(f"/packaging/solicitudes/{pedido['id']}/ficha")).status_code == 403
        assert (await c.get(f"/packaging/archivos/{ficha['archivos'][0]['id']}/enlace")).status_code == 403
        sin_nada = Cliente(d.http, d.lucia)
        assert (await sin_nada.get(f"/packaging/archivos/{ficha['archivos'][0]['id']}/enlace")).status_code == 403

        # Sacar: quien solo mira, no; quien coordina, sí (y se va del Storage).
        assert (await disenio.delete(f"/packaging/archivos/{ficha['archivos'][0]['id']}")).status_code == 403
        r = await Cliente(d.http, g.coordina).delete(f"/packaging/archivos/{ficha['archivos'][0]['id']}")
        assert r.status_code == 200 and r.json()["sacado"] is True
        assert not any(k.endswith("Troquel galletitas.pdf") for k in s3.objetos)
        assert (await disenio.get(f"/packaging/archivos/{ficha['archivos'][0]['id']}/enlace")).status_code == 404
    correr(prueba)


def test_el_tope_de_tamano_el_tipo_y_sin_storage(s3, monkeypatch):
    async def prueba(d):
        g = await _gente(d)
        c = Cliente(d.http, g.comercial)
        pedido = (await c.post("/packaging/solicitudes", json=_pedido())).json()
        url = f"/packaging/solicitudes/{pedido['id']}/archivos"

        # Más que el tope por archivo: no se guarda ninguno de los que venían juntos.
        monkeypatch.setattr(pa, "MAX_BYTES", 1000)
        r = await c.post(url, data={"campo": "troquel"}, files=[_archivo("chico.png", PNG), _archivo("grande.pdf", PDF)])
        assert r.status_code == 422 and "lo máximo por archivo" in r.json()["detail"]
        assert s3.objetos == {}
        monkeypatch.setattr(pa, "MAX_BYTES", 25 * 1024 * 1024)

        # Un .exe con otro nombre, o un tipo que no va.
        r = await c.post(url, data={"campo": "troquel"}, files=[_archivo("troquel.pdf", b"MZ\x90\x00" + b"0" * 100)])
        assert r.status_code == 422 and "adentro es otra cosa" in r.json()["detail"]
        r = await c.post(url, data={"campo": "troquel"}, files=[_archivo("script.svg", b"<svg onload=alert(1)>")])
        assert r.status_code == 422 and "no se puede subir" in r.json()["detail"]

        # El tope de todos los archivos de Packaging: no se guarda y se dice qué hacer.
        monkeypatch.setattr(settings, "PACKAGING_ARCHIVOS_TOPE_MB", 1)
        r = await c.post(url, data={"campo": "troquel"}, files=[_archivo("pesado.pdf", PDF + b"0" * (1024 * 1024))])
        assert r.status_code == 507 and "Dejá el enlace" in r.json()["detail"]
        assert s3.objetos == {}

        # Sin la clave del Storage: no se rompe, dice qué pasa.
        monkeypatch.setattr(pa, "almacen", lambda: None)
        r = await c.post(url, data={"campo": "troquel"}, files=[_archivo("troquel.pdf", PDF)])
        assert r.status_code == 503 and "Storage" in r.json()["detail"]
    correr(prueba)


def test_las_entregas_las_ven_quien_las_subio_y_quien_coordina_hasta_que_se_aprueban(s3):
    async def prueba(d):
        g = await _gente(d)
        pedido = (await Cliente(d.http, g.comercial).post("/packaging/solicitudes", json=_pedido())).json()
        ficha_url = f"/packaging/solicitudes/{pedido['id']}/ficha"
        disenio, legales, coordina = Cliente(d.http, g.disenio), Cliente(d.http, g.legales), Cliente(d.http, g.coordina)

        # Diseño entrega su archivo con un comentario, en la etapa en la que está el pedido.
        r = await disenio.post(f"/packaging/solicitudes/{pedido['id']}/entregas",
                               data={"comentario": "Primera versión del frente"},
                               files=[_archivo("Frente v1.pdf", PDF, "application/pdf")])
        assert r.status_code == 201, r.text
        entrega = r.json()
        assert entrega["estado"] == "pendiente" and entrega["etapa"] == "diseno"
        assert entrega["subido_por"] == "Diseno Pkg" and entrega["comentario"] == "Primera versión del frente"
        assert [a["nombre"] for a in entrega["archivos"]] == ["Frente v1.pdf"]
        archivo_id = entrega["archivos"][0]["id"]

        # Pendiente: Legales (otra área del tablero) no la ve ni puede bajar su archivo.
        assert (await legales.get(ficha_url)).json()["entregas"] == []
        assert (await legales.get(f"/packaging/archivos/{archivo_id}/enlace")).status_code == 404
        # Quien la subió y quien coordina, sí.
        assert [e["id"] for e in (await disenio.get(ficha_url)).json()["entregas"]] == [entrega["id"]]
        assert (await disenio.get(f"/packaging/archivos/{archivo_id}/enlace")).status_code == 200
        assert [e["id"] for e in (await coordina.get(ficha_url)).json()["entregas"]] == [entrega["id"]]
        # En el tablero, quien coordina ve que tiene una para aprobar; los demás no.
        tablero = (await coordina.get("/packaging/solicitudes")).json()
        assert next(p for p in tablero if p["id"] == pedido["id"])["entregas_pendientes"] == 1
        tablero = (await legales.get("/packaging/solicitudes")).json()
        assert next(p for p in tablero if p["id"] == pedido["id"])["entregas_pendientes"] == 0

        # Solo quien coordina la revisa; rechazar pide motivo.
        revision = f"/packaging/entregas/{entrega['id']}/revision"
        assert (await legales.post(revision, json={"estado": "aprobada"})).status_code == 403
        assert (await disenio.post(revision, json={"estado": "aprobada"})).status_code == 403
        assert (await coordina.post(revision, json={"estado": "rechazada"})).status_code == 422
        r = await coordina.post(revision, json={"estado": "rechazada", "motivo": "Falta el octógono"})
        assert r.status_code == 200 and r.json()["estado"] == "rechazada" and r.json()["revisado_por"] == "Coordina Pkg"
        # Rechazada: sigue oculta para los demás; quien la subió ve por qué.
        assert (await legales.get(ficha_url)).json()["entregas"] == []
        mia = (await disenio.get(ficha_url)).json()["entregas"][0]
        assert mia["estado"] == "rechazada" and mia["motivo"] == "Falta el octógono"

        # Aprobada: la ven todos los que entran al tablero, y bajan su archivo.
        r = await coordina.post(revision, json={"estado": "aprobada", "motivo": "queda de antes"})
        assert r.status_code == 200 and r.json()["estado"] == "aprobada" and r.json()["motivo"] is None
        vista = (await legales.get(ficha_url)).json()["entregas"]
        assert [e["id"] for e in vista] == [entrega["id"]] and vista[0]["archivos"][0]["id"] == archivo_id
        assert (await legales.get(f"/packaging/archivos/{archivo_id}/enlace")).status_code == 200
        tablero = (await coordina.get("/packaging/solicitudes")).json()
        assert next(p for p in tablero if p["id"] == pedido["id"])["entregas_pendientes"] == 0

        # Los archivos de una entrega no se sacan: quedan en el historial.
        assert (await coordina.delete(f"/packaging/archivos/{archivo_id}")).status_code == 400

        # Legales entrega solo un comentario, para su etapa.
        r = await legales.post(f"/packaging/solicitudes/{pedido['id']}/entregas",
                               data={"comentario": "Revisado el rótulo", "etapa": "legales"})
        assert r.status_code == 201 and r.json()["etapa"] == "legales" and r.json()["archivos"] == []
        # Lo que manda quien coordina es un comentario: no espera aprobación y lo ven todos.
        r = await coordina.post(f"/packaging/solicitudes/{pedido['id']}/entregas", data={"comentario": "Va a Mia"})
        assert r.status_code == 201 and r.json()["estado"] == "comentario" and r.json()["revisado_por"] is None
        de_disenio = (await disenio.get(ficha_url)).json()["entregas"]
        assert [e["comentario"] for e in de_disenio] == ["Va a Mia", "Primera versión del frente"]  # la de Legales, pendiente

        # Sin nada, o con una etapa que no existe: no.
        assert (await disenio.post(f"/packaging/solicitudes/{pedido['id']}/entregas", data={"comentario": "  "})).status_code == 422
        assert (await disenio.post(f"/packaging/solicitudes/{pedido['id']}/entregas",
                                   data={"comentario": "x", "etapa": "inventada"})).status_code == 422
        # Quien no entra al tablero no entrega.
        assert (await Cliente(d.http, g.comercial).post(
            f"/packaging/solicitudes/{pedido['id']}/entregas", data={"comentario": "x"})).status_code == 403
    correr(prueba)


async def _avisos_del_comentario(d, ref) -> list:
    async with d.Sesion() as s:
        return list((await s.execute(
            select(Notificacion).where(Notificacion.origen_tipo == pc.ORIGEN, Notificacion.origen_ref == ref)
            .order_by(Notificacion.user_id)
        )).scalars())


def test_lo_de_quien_coordina_es_un_comentario_sin_aprobada_y_avisa_a_los_del_pedido(s3):
    """Ivan (31/12/2026): «en vez de entregar sería comentar», «si le doy al botón, ¿por qué me sale notificación de
    aprobado?» y «si yo en el comentario pido cambios, ¿por qué me aparece como aprobado?»."""
    async def prueba(d):
        g = await _gente(d)
        pedido = (await Cliente(d.http, g.comercial).post("/packaging/solicitudes", json=_pedido())).json()
        ficha_url = f"/packaging/solicitudes/{pedido['id']}/ficha"
        disenio, legales, coordina = Cliente(d.http, g.disenio), Cliente(d.http, g.legales), Cliente(d.http, g.coordina)
        # Lo tiene Diseño; Legales ya entregó algo (pendiente).
        assert (await coordina.patch(f"/packaging/solicitudes/{pedido['id']}",
                                     json={"asignado_a_id": g.disenio.id})).status_code == 200
        r = await legales.post(f"/packaging/solicitudes/{pedido['id']}/entregas", data={"comentario": "Rótulo listo"})
        assert r.status_code == 201 and r.json()["estado"] == "pendiente" and r.json()["avisados"] == 0
        entrega_de_legales = r.json()["id"]

        # Quien coordina comenta (pidiendo cambios) con un archivo.
        r = await coordina.post(f"/packaging/solicitudes/{pedido['id']}/entregas",
                                data={"comentario": "Cambiar el verde por el del manual"},
                                files=[_archivo("Referencia.png", PNG, "image/png")])
        assert r.status_code == 201, r.text
        comentario = r.json()
        assert comentario["estado"] == "comentario"
        assert comentario["revisado_por"] is None and comentario["revisado_at"] is None and comentario["motivo"] is None
        # Le avisa a quien lo tiene (Diseño) y a quien ya entregó (Legales). A quien lo pidió no: no entra al
        # tablero, el aviso lo llevaría a una ficha que no puede abrir. A quien comentó, nunca.
        assert comentario["avisados"] == 2
        avisos = await _avisos_del_comentario(d, pc.referencia(pedido["id"], comentario["id"]))
        assert sorted(a.user_id for a in avisos) == sorted([g.disenio.id, g.legales.id])
        for aviso in avisos:
            assert aviso.mensaje == (
                "Coordina Pkg comentó en el pedido «VDS · Galletitas 200 g»: Cambiar el verde por el del manual"
            )
            assert aviso.mail_pendiente is False  # solo campanita, como los comentarios de las tarjetas
        # Y Diseño lo ve en su campanita.
        campanita = (await disenio.get("/notificaciones")).json()
        assert any(n["origen_tipo"] == pc.ORIGEN and "comentó en el pedido" in n["mensaje"] for n in campanita)

        # Lo ven todos los del tablero, sin «Aprobada», y bajan su archivo.
        vista = (await legales.get(ficha_url)).json()["entregas"]
        de_coordina = next(e for e in vista if e["id"] == comentario["id"])
        assert de_coordina["estado"] == "comentario" and de_coordina["revisado_por"] is None
        assert (await legales.get(f"/packaging/archivos/{de_coordina['archivos'][0]['id']}/enlace")).status_code == 200
        # No se aprueba ni se rechaza.
        revision = f"/packaging/entregas/{comentario['id']}/revision"
        assert (await coordina.post(revision, json={"estado": "aprobada"})).status_code == 400
        assert (await coordina.post(revision, json={"estado": "rechazada", "motivo": "x"})).status_code == 400
        # En el tablero, quien coordina sigue viendo solo la entrega de Legales para aprobar.
        tablero = (await coordina.get("/packaging/solicitudes")).json()
        assert next(p for p in tablero if p["id"] == pedido["id"])["entregas_pendientes"] == 1
        # La entrega de un área se sigue aprobando como siempre.
        r = await coordina.post(f"/packaging/entregas/{entrega_de_legales}/revision", json={"estado": "aprobada"})
        assert r.status_code == 200 and r.json()["estado"] == "aprobada" and r.json()["revisado_por"] == "Coordina Pkg"

        # Un comentario de antes del 31/12, que quedó «aprobado» por quien coordina: se ve como comentario.
        async with d.Sesion() as s:
            viejo = PackagingEntrega(
                solicitud_id=pedido["id"], etapa="diseno", comentario="De antes", estado="aprobada",
                subido_por_id=g.coordina.id, revisado_por_id=g.coordina.id, revisado_at=datetime.now(timezone.utc),
            )
            s.add(viejo)
            await s.commit()
            viejo_id = viejo.id
        vista = (await legales.get(ficha_url)).json()["entregas"]
        de_antes = next(e for e in vista if e["id"] == viejo_id)
        assert de_antes["estado"] == "comentario" and de_antes["revisado_por"] is None and de_antes["revisado_at"] is None
        assert (await coordina.post(f"/packaging/entregas/{viejo_id}/revision",
                                    json={"estado": "rechazada", "motivo": "x"})).status_code == 400
        # Solo archivos: el aviso dice cuáles.
        r = await coordina.post(f"/packaging/solicitudes/{pedido['id']}/entregas",
                                files=[_archivo("Frente v2.pdf", PDF, "application/pdf")])
        assert r.status_code == 201 and r.json()["estado"] == "comentario"
        avisos = await _avisos_del_comentario(d, pc.referencia(pedido["id"], r.json()["id"]))
        assert {a.mensaje for a in avisos} == {
            "Coordina Pkg comentó en el pedido «VDS · Galletitas 200 g»: Adjuntó «Frente v2.pdf»."
        }
    correr(prueba)


# --------------------------------------------------------------------------- borrar un pedido (29/12/2026)

async def _cuantos(d, modelo, solicitud_id) -> int:
    async with d.Sesion() as s:
        return (await s.execute(
            select(func.count()).select_from(modelo).where(modelo.solicitud_id == solicitud_id)
        )).scalar_one()


async def _registros_de_borrado(d, solicitud_id) -> list:
    async with d.Sesion() as s:
        return list((await s.execute(
            select(AuditLog).where(AuditLog.action == "packaging.borrar", AuditLog.resource_id == str(solicitud_id))
        )).scalars())


def test_borrar_un_pedido_se_lleva_sus_archivos_y_sus_entregas_y_queda_en_la_auditoria(s3):
    async def prueba(d):
        g = await _gente(d)
        comercial, disenio, coordina = Cliente(d.http, g.comercial), Cliente(d.http, g.disenio), Cliente(d.http, g.coordina)
        pedido = (await comercial.post("/packaging/solicitudes", json=_pedido())).json()
        otro = (await comercial.post("/packaging/solicitudes", json=_pedido(producto="Yerba 1 kg"))).json()

        # El pedido tiene un archivo en el troquel, una entrega de Diseño con su archivo y un comentario de quien
        # coordina; el otro pedido, un archivo en los legales, que no se toca.
        r = await comercial.post(f"/packaging/solicitudes/{pedido['id']}/archivos", data={"campo": "troquel"},
                                 files=[_archivo("Troquel.pdf", PDF, "application/pdf")])
        assert r.status_code == 201, r.text
        r = await disenio.post(f"/packaging/solicitudes/{pedido['id']}/entregas", data={"comentario": "Frente v1"},
                               files=[_archivo("Frente v1.pdf", PDF, "application/pdf")])
        assert r.status_code == 201, r.text
        r = await coordina.post(f"/packaging/solicitudes/{pedido['id']}/entregas", data={"comentario": "Va a Mia"})
        assert r.status_code == 201, r.text
        r = await comercial.post(f"/packaging/solicitudes/{otro['id']}/archivos", data={"campo": "legales"},
                                 files=[_archivo("Rotulo.png", PNG, "image/png")])
        assert r.status_code == 201, r.text
        del_pedido = {k for k in s3.objetos if k.startswith(f"pedidos/{pedido['id']}/")}
        assert len(del_pedido) == 2

        url = f"/packaging/solicitudes/{pedido['id']}"
        # Sin el permiso de coordinar, no: ni quien lo pidió ni quien solo mira el tablero. No se borra nada.
        assert (await comercial.delete(url)).status_code == 403
        assert (await disenio.delete(url)).status_code == 403
        assert del_pedido <= set(s3.objetos)
        assert await _cuantos(d, PackagingArchivo, pedido["id"]) == 2
        assert await _registros_de_borrado(d, pedido["id"]) == []

        # Quien coordina lo borra.
        r = await coordina.delete(url)
        assert r.status_code == 200, r.text
        assert r.json() == {"id": pedido["id"], "borrado": True, "archivos": 2, "entregas": 2}

        # Se fue del tablero, del Storage y de la base (el pedido, sus archivos y sus entregas). El otro sigue entero.
        ids = [p["id"] for p in (await coordina.get("/packaging/solicitudes")).json()]
        assert pedido["id"] not in ids and otro["id"] in ids
        assert not any(k.startswith(f"pedidos/{pedido['id']}/") for k in s3.objetos)
        assert any(k.startswith(f"pedidos/{otro['id']}/") for k in s3.objetos)
        assert await _cuantos(d, PackagingArchivo, pedido["id"]) == 0
        assert await _cuantos(d, PackagingEntrega, pedido["id"]) == 0
        async with d.Sesion() as s:
            assert await s.get(PackagingSolicitud, pedido["id"]) is None
        assert await _cuantos(d, PackagingArchivo, otro["id"]) == 1
        assert (await coordina.get(f"{url}/ficha")).status_code == 404

        # Queda en la auditoría quién lo borró y qué era.
        [registro] = await _registros_de_borrado(d, pedido["id"])
        assert registro.user_id == g.coordina.id and registro.resource == "packaging_solicitud"
        assert registro.details["marca"] == "VDS" and registro.details["producto"] == "Galletitas 200 g"
        assert registro.details["archivos"] == 2 and registro.details["entregas"] == 2
        assert registro.details["bytes"] == 2 * len(PDF)

        # Otra vez, o uno que nunca existió: 404.
        assert (await coordina.delete(url)).status_code == 404
        assert (await coordina.delete("/packaging/solicitudes/987654321")).status_code == 404
    correr(prueba)


def test_si_el_storage_falla_el_pedido_no_se_borra_y_el_segundo_intento_termina(s3, monkeypatch):
    async def prueba(d):
        g = await _gente(d)
        comercial, coordina = Cliente(d.http, g.comercial), Cliente(d.http, g.coordina)
        pedido = (await comercial.post("/packaging/solicitudes", json=_pedido())).json()
        r = await comercial.post(f"/packaging/solicitudes/{pedido['id']}/archivos", data={"campo": "troquel"},
                                 files=[_archivo("Troquel.pdf", PDF, "application/pdf"), _archivo("Envase.ai", AI)])
        assert r.status_code == 201, r.text
        url = f"/packaging/solicitudes/{pedido['id']}"

        def del_pedido():
            return [k for k in s3.objetos if k.startswith(f"pedidos/{pedido['id']}/")]

        # El Storage saca el primer archivo y se cae con el segundo.
        estado = {"caido": True, "sacados": 0}

        def borrar(Bucket, Key):
            if estado["caido"] and estado["sacados"] >= 1:
                raise RuntimeError("https://storage.interno/... no responde")
            estado["sacados"] += 1
            s3.objetos.pop(Key, None)

        monkeypatch.setattr(s3, "delete_object", borrar)
        r = await coordina.delete(url)
        assert r.status_code == 502 and "el pedido no se borró" in r.json()["detail"]
        assert "storage.interno" not in r.text
        # La base no se tocó: el pedido sigue en el tablero con sus dos archivos y no hay registro de borrado.
        assert pedido["id"] in [p["id"] for p in (await coordina.get("/packaging/solicitudes")).json()]
        assert await _cuantos(d, PackagingArchivo, pedido["id"]) == 2
        assert await _registros_de_borrado(d, pedido["id"]) == []
        assert len(del_pedido()) == 1

        # Sin la clave del Storage tampoco se borra un pedido con archivos (no se podrían sacar)...
        monkeypatch.setattr(pa, "almacen", lambda: None)
        r = await coordina.delete(url)
        assert r.status_code == 503 and "No se borró nada" in r.json()["detail"]
        assert await _cuantos(d, PackagingArchivo, pedido["id"]) == 2
        # ...pero uno sin archivos, sí.
        sin_archivos = (await comercial.post("/packaging/solicitudes", json=_pedido(producto="Sin archivos"))).json()
        r = await coordina.delete(f"/packaging/solicitudes/{sin_archivos['id']}")
        assert r.status_code == 200 and r.json()["archivos"] == 0

        # Con el Storage de vuelta, el segundo intento termina (sacar lo que ya no está no da error).
        alm = pa.Almacen(s3)
        monkeypatch.setattr(pa, "almacen", lambda: alm)
        estado["caido"] = False
        r = await coordina.delete(url)
        assert r.status_code == 200, r.text
        assert r.json()["archivos"] == 2
        assert del_pedido() == []
        assert await _cuantos(d, PackagingArchivo, pedido["id"]) == 0
        assert len(await _registros_de_borrado(d, pedido["id"])) == 1
    correr(prueba)


# --------------------------------------------------------------------------- los manuales de marca (30/12/2026)

PREMIUM = "manuales/premium/Manual de marca premium.pdf"


async def _cambios_de_manual(d) -> list:
    async with d.Sesion() as s:
        return list((await s.execute(
            select(AuditLog).where(AuditLog.action == "packaging.manual").order_by(AuditLog.id)
        )).scalars())


def _manual(nombre, datos):
    return {"archivo": (nombre, datos, "application/pdf")}


def test_los_manuales_de_marca_los_sube_quien_coordina_y_los_abre_todo_packaging(s3, monkeypatch):
    async def prueba(d):
        g = await _gente(d)
        comercial, disenio, coordina = Cliente(d.http, g.comercial), Cliente(d.http, g.disenio), Cliente(d.http, g.coordina)
        sin_nada = Cliente(d.http, d.lucia)

        # Todavía no hay ninguno. Lo ve todo el que entra a Packaging (también quien solo pide, sin tablero).
        r = await comercial.get("/packaging/manuales")
        assert r.status_code == 200, r.text
        assert [(m["tipo"], m["cargado"]) for m in r.json()["manuales"]] == [("premium", False), ("basico", False)]
        assert r.json()["puedo_subir"] is False
        assert (await coordina.get("/packaging/manuales")).json()["puedo_subir"] is True
        assert (await sin_nada.get("/packaging/manuales")).status_code == 403
        r = await comercial.get("/packaging/manuales/premium/enlace")
        assert r.status_code == 404 and r.json()["detail"] == "Todavía no se cargó el manual de marca premium."

        # Solo quien coordina sube; solo PDF y con el mismo control de lo que hay adentro.
        url = "/packaging/manuales/premium"
        assert (await comercial.put(url, files=_manual("Manual.pdf", PDF))).status_code == 403
        assert (await disenio.put(url, files=_manual("Manual.pdf", PDF))).status_code == 403
        r = await coordina.put(url, files=_manual("Manual.ai", AI))
        assert r.status_code == 422 and "va en PDF" in r.json()["detail"]
        r = await coordina.put(url, files=_manual("Manual.pdf", b"MZ\x90\x00" + b"0" * 100))
        assert r.status_code == 422 and "adentro es otra cosa" in r.json()["detail"]
        assert (await coordina.put("/packaging/manuales/otro", files=_manual("Manual.pdf", PDF))).status_code == 422
        monkeypatch.setattr(pa, "MAX_BYTES", 1000)
        r = await coordina.put(url, files=_manual("Manual.pdf", PDF))
        assert r.status_code == 422 and "lo máximo por archivo" in r.json()["detail"]
        monkeypatch.setattr(pa, "MAX_BYTES", 25 * 1024 * 1024)
        assert s3.objetos == {} and await _cambios_de_manual(d) == []

        # Quien coordina sube el premium: va a su clave fija del bucket privado, no a la base.
        r = await coordina.put(url, files=_manual("Manual TI Premium-1.pdf", PDF))
        assert r.status_code == 200, r.text
        assert r.json()["cargado"] is True and r.json()["reemplazo"] is False and r.json()["tamano"] == len(PDF)
        assert s3.objetos == {PREMIUM: (PDF, "application/pdf")}
        async with d.Sesion() as s:
            assert (await s.execute(select(func.count()).select_from(PackagingArchivo))).scalar_one() == 0

        # Ya se ve cargado (sin esperar a que venza lo recordado) y lo abren todos los de Packaging.
        r = await comercial.get("/packaging/manuales")
        assert [(m["tipo"], m["cargado"], m["tamano"]) for m in r.json()["manuales"]] == [
            ("premium", True, len(PDF)), ("basico", False, None)]
        for quien in (comercial, disenio, coordina):
            r = await quien.get("/packaging/manuales/premium/enlace")
            assert r.status_code == 200, r.text
            assert "X-Amz-Signature" in r.json()["url"] and PREMIUM in r.json()["url"]
            assert r.json()["nombre"] == "Manual de marca premium.pdf" and r.json()["vence_en"] == pa.ENLACE_SEGUNDOS
        assert (await sin_nada.get("/packaging/manuales/premium/enlace")).status_code == 403
        assert (await comercial.get("/packaging/manuales/basico/enlace")).status_code == 404
        assert (await comercial.get("/packaging/manuales/otro/enlace")).status_code == 422

        # Reemplazarlo pisa el mismo archivo: no quedan versiones viejas en el Storage.
        nuevo = PDF + b"version 2"
        r = await coordina.put(url, files=_manual("Manual premium 2027.pdf", nuevo))
        assert r.status_code == 200 and r.json()["reemplazo"] is True
        assert s3.objetos == {PREMIUM: (nuevo, "application/pdf")}

        # Queda en la auditoría quién lo cambió.
        cambios = await _cambios_de_manual(d)
        assert [(c.user_id, c.resource_id, c.details["reemplazo"]) for c in cambios] == [
            (g.coordina.id, "premium", False), (g.coordina.id, "premium", True)]
        assert cambios[0].details["nombre"] == "Manual TI Premium-1.pdf" and cambios[1].details["bytes"] == len(nuevo)

        # Uno que aparece en el Storage por otro lado se encuentra aunque la lista estuviera recordada.
        s3.objetos["manuales/basico/Manual de marca basico.pdf"] = (PDF, "application/pdf")
        assert (await comercial.get("/packaging/manuales/basico/enlace")).status_code == 200

        # Borrar un pedido (con su archivo) no se lleva los manuales.
        pedido = (await comercial.post("/packaging/solicitudes", json=_pedido(marca="TI", manual="premium"))).json()
        r = await comercial.post(f"/packaging/solicitudes/{pedido['id']}/archivos", data={"campo": "troquel"},
                                 files=[_archivo("Troquel.pdf", PDF, "application/pdf")])
        assert r.status_code == 201, r.text
        r = await coordina.delete(f"/packaging/solicitudes/{pedido['id']}")
        assert r.status_code == 200 and r.json()["archivos"] == 1
        assert set(s3.objetos) == {PREMIUM, "manuales/basico/Manual de marca basico.pdf"}

        # Si el Storage no contesta, se dice sin mostrar su dirección; sin su clave, también.
        def caido(**_):
            raise RuntimeError("https://storage.interno/... no responde")

        monkeypatch.setattr(s3, "list_objects_v2", caido)
        pa.olvidar_manuales(pa.almacen())
        r = await comercial.get("/packaging/manuales")
        assert r.status_code == 502 and "storage.interno" not in r.text
        monkeypatch.setattr(pa, "almacen", lambda: None)
        assert (await comercial.get("/packaging/manuales")).status_code == 503
        assert (await coordina.put(url, files=_manual("Manual.pdf", PDF))).status_code == 503
    correr(prueba)
