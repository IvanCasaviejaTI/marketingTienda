"""La copia de cada mail del Escuadrón en su archivo (correo.py, 14/12/2026).

Ivan: «se guardan los correos». Lo que se fija acá, sin red:

- la firma AWS (SigV4) da lo mismo que los ejemplos públicos de AWS;
- la copia lleva id, fecha, firma, asunto, texto y PR, sin ninguna
  dirección, en escuadron/correos/AAAA-MM-DD/<id>.json (día de Montevideo);
- nunca Clientes VIP (--privado, un asunto con «VIP», un texto que nombra
  «Clientes VIP»);
- si la copia falla, el mail sale igual y queda una línea en stderr sin
  direcciones ni claves;
- los adjuntos (el Excel y, los lunes, la presentación de GDU) van a la
  plataforma con su tope, que es el de Gmail.

Desde el 30/12/2026 el mail sale solo por la plataforma (Resend está apagado):
acá se reemplaza `enviar_por_la_plataforma`.
"""
import datetime as dt
import hashlib
import io
import json
import urllib.error

import pytest

from correo_gmail_falso import CASILLA, RAIZ, cargar

# El par de los ejemplos públicos de la documentación de AWS (no es de nadie). Partido en dos para
# que ningún escáner de claves lo confunda con una de verdad.
ID_AWS = "AKIA" + "IOSFODNN7EXAMPLE"
SECRETO_AWS = "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY"
STORAGE = {"PRECIOS_S3_ENDPOINT": "https://proyecto.storage.test/storage/v1/s3", "PRECIOS_S3_REGION": "us-east-1",
           "PRECIOS_S3_KEY_ID": "id-de-prueba", "PRECIOS_S3_SECRET": "secreto-de-prueba"}


@pytest.fixture
def correo(monkeypatch):
    monkeypatch.delenv("PRECIOS_PLATAFORMA_S3_BUCKET", raising=False)
    modulo = cargar(monkeypatch)

    # Desde el 31/12/2026 la copia va primero por la plataforma (POST /escuadron/correo/copia). Acá, por defecto, un
    # servidor de antes, que no la toma: así lo de abajo prueba el camino del Storage. Las de la plataforma la pisan.
    def servidor_de_antes(_copia):
        raise SystemExit("La plataforma respondió 404 en /escuadron/correo/copia: Not Found No se guardó la copia.")

    monkeypatch.setattr(modulo, "copia_a_la_plataforma", servidor_de_antes)
    return modulo


@pytest.fixture
def con_storage(monkeypatch):
    for k, v in STORAGE.items():
        monkeypatch.setenv(k, v)


def test_la_firma_da_lo_mismo_que_los_ejemplos_de_aws(correo):
    """Los dos ejemplos de la documentación pública de AWS (Signature Version
    4 para S3): un GET con Range y un PUT con cuerpo."""
    vacio = hashlib.sha256(b"").hexdigest()
    get = correo.firma_s3("GET", "/test.txt", "", {
        "Host": "examplebucket.s3.amazonaws.com", "Range": "bytes=0-9", "x-amz-content-sha256": vacio,
        "x-amz-date": "20130524T000000Z"}, vacio, "us-east-1", ID_AWS, SECRETO_AWS, "20130524T000000Z")
    assert get == (f"AWS4-HMAC-SHA256 Credential={ID_AWS}/20130524/us-east-1/s3/aws4_request, "
                   "SignedHeaders=host;range;x-amz-content-sha256;x-amz-date, "
                   "Signature=f0e8bdb87c964420e857bd35b5d6ed310bd44f0170aba48dd91039c6036bdb41")
    cuerpo = hashlib.sha256(b"Welcome to Amazon S3.").hexdigest()
    put = correo.firma_s3("PUT", "/test%24file.text", "", {
        "Host": "examplebucket.s3.amazonaws.com", "Date": "Fri, 24 May 2013 00:00:00 GMT",
        "x-amz-content-sha256": cuerpo, "x-amz-date": "20130524T000000Z",
        "x-amz-storage-class": "REDUCED_REDUNDANCY"}, cuerpo, "us-east-1", ID_AWS, SECRETO_AWS, "20130524T000000Z")
    assert put.endswith("Signature=98ad721746da40c64f1a55b78f14c238d841ea1380cd77a1b5971af0ece108bd")


def test_la_copia_no_lleva_ninguna_direccion(correo):
    ahora = dt.datetime(2026, 12, 15, 2, 30, tzinfo=dt.timezone.utc)  # el 14 a las 23:30 en Montevideo
    clave, copia = correo.copia_del_mail("abc-1", "🌙 Algo · 14/12", "Escribile a ana@tienda.test o a\nbeto@x.com.uy",
                                         "Clara", 190, ahora)
    assert clave == "escuadron/correos/2026-12-14/abc-1.json"
    assert copia == {"id": "abc-1", "fecha": "2026-12-15T02:30:00Z", "firma": "Clara", "asunto": "🌙 Algo · 14/12",
                     "texto": "Escribile a [dirección] o a\n[dirección]", "pr": 190}
    assert correo.copia_del_mail("x", "a", "b", None, 0, ahora)[1]["pr"] is None
    assert "@" not in json.dumps(correo.copia_del_mail("x", "de a@b.test", "c", "d <e@f.test>", None, ahora)[1])


def test_lo_de_clientes_vip_nunca_se_guarda(correo):
    assert correo.es_privado("📈 Clientes VIP · noviembre")
    assert correo.es_privado("Re: los vip")
    assert correo.es_privado("Una consulta", "Sobre los\nclientes   VIP de octubre")
    assert not correo.es_privado("🏷️ Campañas de la competencia · 14/12", "Itaú sale con su tarjeta")


def _abrir_que_anota(pedidos, falla=None):
    class _R(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def abrir(req, timeout=None):
        pedidos.append(req)
        if falla:
            raise falla
        return _R(b"")
    return abrir


def test_sube_al_bucket_privado_con_la_ruta_y_la_firma(correo, con_storage, monkeypatch):
    pedidos = []
    ahora = dt.datetime(2026, 12, 14, 11, 0, tzinfo=dt.timezone.utc)
    correo.subir_al_storage("escuadron/correos/2026-12-14/abc-1.json", b'{"id": "abc-1"}', ahora=ahora,
                            abrir=_abrir_que_anota(pedidos))
    (req,) = pedidos
    assert req.get_method() == "PUT"
    assert req.full_url == ("https://proyecto.storage.test/storage/v1/s3/precios-plataforma/"
                            "escuadron/correos/2026-12-14/abc-1.json")
    cabeceras = {k.lower(): v for k, v in req.header_items()}
    assert cabeceras["x-amz-date"] == "20261214T110000Z"
    assert cabeceras["x-amz-content-sha256"] == hashlib.sha256(b'{"id": "abc-1"}').hexdigest()
    assert cabeceras["authorization"].startswith(
        "AWS4-HMAC-SHA256 Credential=id-de-prueba/20261214/us-east-1/s3/aws4_request, "
        "SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date, Signature=")
    assert "secreto-de-prueba" not in json.dumps(cabeceras)
    # Otro bucket, si la plataforma lo usa.
    monkeypatch.setenv("PRECIOS_PLATAFORMA_S3_BUCKET", "otro-bucket")
    correo.subir_al_storage("escuadron/correos/x/y.json", b"{}", abrir=_abrir_que_anota(pedidos))
    assert "/storage/v1/s3/otro-bucket/escuadron/" in pedidos[-1].full_url


def _con_plataforma(correo, monkeypatch, id_="abc-1"):
    """El buzón de salida de la plataforma, de mentira: anota cada mail y devuelve `id_`."""
    mandados = []
    monkeypatch.setattr(correo, "enviar_por_la_plataforma", lambda cuerpo: mandados.append(cuerpo) or id_)
    return mandados


def test_enviar_deja_la_copia_solo_si_se_pide_y_nunca_lo_privado(correo, con_storage, monkeypatch):
    _con_plataforma(correo, monkeypatch)
    copias = []
    monkeypatch.setattr(correo, "subir_al_storage", lambda clave, datos, **_k: copias.append((clave, json.loads(datos))))
    # Como librería (las pruebas, otros scripts), no guarda nada.
    correo.enviar(["a@ejemplo.test"], [], "🌙 Algo · 14/12", "Hola")
    assert copias == []
    # Desde la línea de comandos (archivar=True), sí: con el texto tal como salió y el PR del pie.
    assert correo.enviar(["a@ejemplo.test"], [], "🌙 Algo · 14/12", "Hola.\n\nPR #190", nombre="Clara",
                         archivar=True) == "abc-1"
    ((clave, copia),) = copias
    assert clave.startswith("escuadron/correos/") and clave.endswith("/abc-1.json")
    assert (copia["firma"], copia["pr"], copia["asunto"]) == ("Clara", 190, "🌙 Algo · 14/12")
    assert copia["texto"].startswith("Hola.\n\nPR #190") and correo.PIE_SIEMPRE.strip() in copia["texto"]
    # Lo de Clientes VIP, nunca.
    correo.enviar(["a@ejemplo.test"], [], "📈 Clientes VIP · noviembre", "Datos", archivar=True)
    assert len(copias) == 1
    # Ni nada que vaya solo a una lista de permitidos (datos confidenciales), aunque falte --privado.
    correo.enviar(["a@ejemplo.test"], [], "📈 El informe del mes", "Datos", archivar=True,
                  permitidos=["a@ejemplo.test", *correo.copia_siempre()])
    assert len(copias) == 1


def test_sin_la_clave_del_storage_no_hace_nada(correo, monkeypatch):
    _con_plataforma(correo, monkeypatch)
    monkeypatch.setattr(correo, "subir_al_storage", lambda *a, **k: pytest.fail("no tenía que subir"))
    assert correo.enviar(["a@ejemplo.test"], [], "🌙 Algo", "Hola", archivar=True) == "abc-1"
    assert correo.guardar_copia("abc-1", "🌙 Algo", "Hola", "Clara", None) is False


def test_si_la_copia_falla_el_mail_sale_igual_y_lo_dice_sin_datos(correo, con_storage, monkeypatch, capsys):
    _con_plataforma(correo, monkeypatch)

    def falla(*_a, **_k):
        raise urllib.error.HTTPError("https://proyecto.storage.test/x", 403, "secreto-de-prueba", {}, None)

    monkeypatch.setattr(correo, "subir_al_storage", falla)
    assert correo.enviar(["a@ejemplo.test"], [], "🌙 Algo", "Hola", archivar=True) == "abc-1"
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and "HTTPError 403" in err
    for nada in ("secreto", "proyecto.storage", "@"):
        assert nada not in err
    # Un id raro no se guarda.
    assert correo.guardar_copia("../x", "a", "b", None, None) is False


def test_los_lunes_va_la_presentacion_de_gdu_junto_al_excel(correo, con_storage, monkeypatch, tmp_path):
    """El mail de campañas de los lunes lleva el Excel y la presentación de GDU (.pptx; Ivan,
    15/12/2026). La copia del archivo es la de siempre: no nombra los adjuntos."""
    mandados = _con_plataforma(correo, monkeypatch)
    copias = []
    monkeypatch.setattr(correo, "subir_al_storage", lambda clave, datos, **_k: copias.append(json.loads(datos)))
    excel, ppt = tmp_path / "campanas_2026-12-21.xlsx", tmp_path / "campanas_gdu_2026-12-21.pptx"
    excel.write_bytes(b"PK excel")
    ppt.write_bytes(b"PK presentacion")
    assert ".pptx" in correo.ADJUNTOS_PERMITIDOS
    assert correo.adjunto(ppt) == {"nombre": ppt.name, "contenido": "UEsgcHJlc2VudGFjaW9u"}
    assert correo.enviar(["a@ejemplo.test"], [], "🏷️ Campañas de la competencia · 21/12", "Hola",
                         adjuntos=[str(excel), str(ppt)], archivar=True) == "abc-1"
    assert [a["nombre"] for a in mandados[0]["adjuntos"]] == [excel.name, ppt.name]
    assert set(copias[0]) == {"id", "fecha", "firma", "asunto", "texto", "pr"}
    # Otra cosa no se adjunta, ni lo que no existe.
    for nombre in ("presentacion.ppt", "macro.pptm", "doc.docx", "programa.exe"):
        (tmp_path / nombre).write_bytes(b"x")
        with pytest.raises(SystemExit):
            correo.adjunto(tmp_path / nombre)
    with pytest.raises(SystemExit):
        correo.adjunto(tmp_path / "no_esta.pptx")


def test_entre_todos_los_adjuntos_no_pasan_el_tope_del_mail(correo, monkeypatch, tmp_path):
    # Sale por Gmail, que corta en 25 MB: la plataforma acepta hasta 24 entre todos (y cada uno, hasta ese tope).
    assert correo.ADJUNTOS_TOPE_TOTAL_MB == 24
    mandados = _con_plataforma(correo, monkeypatch)
    excel, ppt = tmp_path / "a.xlsx", tmp_path / "b.pptx"
    excel.write_bytes(b"x" * 600)
    ppt.write_bytes(b"x" * 600)
    monkeypatch.setattr(correo, "ADJUNTOS_TOPE_TOTAL_MB", 0.001)  # 1000 bytes: cada uno entra, los dos no
    with pytest.raises(SystemExit, match="entre todos"):
        correo.enviar(["a@ejemplo.test"], [], "🏷️ Campañas", "Hola", adjuntos=[str(excel), str(ppt)])
    assert mandados == []
    assert correo.enviar(["a@ejemplo.test"], [], "🏷️ Campañas", "Hola", adjuntos=[str(excel)]) == "abc-1"
    # Uno solo que pasa el tope tampoco sale.
    monkeypatch.setattr(correo, "ADJUNTOS_TOPE_TOTAL_MB", 0.0005)  # 500 bytes
    with pytest.raises(SystemExit, match="pesa"):
        correo.enviar(["a@ejemplo.test"], [], "🏷️ Campañas", "Hola", adjuntos=[str(excel)])
    assert len(mandados) == 1


def test_responder_guarda_la_copia_con_el_pr_del_hilo(correo, con_storage, monkeypatch):
    _con_plataforma(correo, monkeypatch, id_="resp-1")
    monkeypatch.setattr(correo, "detalle", lambda _id: {
        "de": "ana@ejemplo.test", "para": [CASILLA], "cc": [], "asunto": "🌙 Algo · 14/12",
        "message_id": "<m@x>",
        "references": "", "pr_citado": 190})
    copias = []
    monkeypatch.setattr(correo, "subir_al_storage", lambda clave, datos, **_k: copias.append(json.loads(datos)))
    correo.responder("abc", "Lo anotamos.", nombre="Sofía", archivar=True)
    assert [(c["id"], c["asunto"], c["pr"], c["firma"]) for c in copias] == [
        ("resp-1", "Re: 🌙 Algo · 14/12", 190, "Sofía")]
    correo.responder("abc", "Lo anotamos.", nombre="Sofía")  # sin archivar (como librería)
    assert len(copias) == 1


def test_la_linea_de_comandos_tiene_privado(correo):
    fuente = (RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts" / "correo.py").read_text(encoding="utf-8")
    assert fuente.count('add_argument("--privado"') == 2
    assert "archivar=not a.privado" in fuente
    # Lo mandado antes del 21/12/2026 por Resend ya no se puede listar: el comando que lo subía al archivo no está.
    assert 'sub.add_parser("archivar-historial")' not in fuente and "def archivar_historial" not in fuente
    skill = (RAIZ / ".claude" / "skills" / "correo-del-equipo" / "SKILL.md").read_text(encoding="utf-8")
    assert "--privado" in skill
