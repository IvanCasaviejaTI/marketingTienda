"""La copia de cada mail del Escuadrón en su archivo (correo.py, 14/12/2026).

Ivan: «se guardan los correos». Lo que se fija acá, sin red:

- la firma AWS (SigV4) da lo mismo que los ejemplos públicos de AWS;
- la copia lleva id, fecha, firma, asunto, texto y PR, sin ninguna
  dirección, en escuadron/correos/AAAA-MM-DD/<id>.json (día de Montevideo);
- nunca Clientes VIP (--privado, un asunto con «VIP», un texto que nombra
  «Clientes VIP»);
- si la copia falla, el mail sale igual y queda una línea en stderr sin
  direcciones ni claves;
- `archivar-historial` sube los de la casilla del equipo y, si Resend no deja
  listarlos, lo dice claro.
"""
import datetime as dt
import hashlib
import importlib
import io
import json
import sys
import urllib.error
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts"))

# El par de los ejemplos públicos de la documentación de AWS (no es de nadie). Partido en dos para
# que ningún escáner de claves lo confunda con una de verdad.
ID_AWS = "AKIA" + "IOSFODNN7EXAMPLE"
SECRETO_AWS = "wJalrXUtnFEMI/K7MDENG/" + "bPxRfiCYEXAMPLEKEY"
STORAGE = {"PRECIOS_S3_ENDPOINT": "https://proyecto.storage.test/storage/v1/s3", "PRECIOS_S3_REGION": "us-east-1",
           "PRECIOS_S3_KEY_ID": "id-de-prueba", "PRECIOS_S3_SECRET": "secreto-de-prueba"}


@pytest.fixture
def correo(monkeypatch):
    monkeypatch.setenv("CORREO_RESPONDER_A", "respuestas@ejemplo.test")
    monkeypatch.setenv("CORREO_DOMINIOS", "ejemplo.test")
    monkeypatch.setenv("CORREO_COPIA_SIEMPRE", "ivan@ejemplo.test")
    monkeypatch.setenv("CORREO_CASILLA", "agentes@equipo.test")
    for v in (*STORAGE, "PRECIOS_PLATAFORMA_S3_BUCKET"):
        monkeypatch.delenv(v, raising=False)
    import correo as modulo
    return importlib.reload(modulo)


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


def _con_resend(correo, monkeypatch, id_="abc-1"):
    mandados = []
    monkeypatch.setattr(correo, "pedir", lambda metodo, ruta, cuerpo=None: mandados.append(cuerpo) or {"id": id_})
    return mandados


def test_enviar_deja_la_copia_solo_si_se_pide_y_nunca_lo_privado(correo, con_storage, monkeypatch):
    _con_resend(correo, monkeypatch)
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
    _con_resend(correo, monkeypatch)
    monkeypatch.setattr(correo, "subir_al_storage", lambda *a, **k: pytest.fail("no tenía que subir"))
    assert correo.enviar(["a@ejemplo.test"], [], "🌙 Algo", "Hola", archivar=True) == "abc-1"
    assert correo.guardar_copia("abc-1", "🌙 Algo", "Hola", "Clara", None) is False


def test_si_la_copia_falla_el_mail_sale_igual_y_lo_dice_sin_datos(correo, con_storage, monkeypatch, capsys):
    _con_resend(correo, monkeypatch)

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
    mandados = _con_resend(correo, monkeypatch)
    copias = []
    monkeypatch.setattr(correo, "subir_al_storage", lambda clave, datos, **_k: copias.append(json.loads(datos)))
    excel, ppt = tmp_path / "campanas_2026-12-21.xlsx", tmp_path / "campanas_gdu_2026-12-21.pptx"
    excel.write_bytes(b"PK excel")
    ppt.write_bytes(b"PK presentacion")
    assert ".pptx" in correo.ADJUNTOS_PERMITIDOS
    assert correo.adjunto(ppt) == {"filename": ppt.name, "content": "UEsgcHJlc2VudGFjaW9u"}
    assert correo.enviar(["a@ejemplo.test"], [], "🏷️ Campañas de la competencia · 21/12", "Hola",
                         adjuntos=[str(excel), str(ppt)], archivar=True) == "abc-1"
    assert [a["filename"] for a in mandados[0]["attachments"]] == [excel.name, ppt.name]
    assert set(copias[0]) == {"id", "fecha", "firma", "asunto", "texto", "pr"}
    # Otra cosa no se adjunta, ni lo que no existe.
    for nombre in ("presentacion.ppt", "macro.pptm", "doc.docx", "programa.exe"):
        (tmp_path / nombre).write_bytes(b"x")
        with pytest.raises(SystemExit):
            correo.adjunto(tmp_path / nombre)
    with pytest.raises(SystemExit):
        correo.adjunto(tmp_path / "no_esta.pptx")


def test_entre_todos_los_adjuntos_no_pasan_el_tope_del_mail(correo, monkeypatch, tmp_path):
    # Resend acepta 40 MB por mail con los adjuntos en base64 (un tercio más): el tope de todos juntos entra.
    assert correo.ADJUNTOS_TOPE_TOTAL_MB * 4 / 3 < 40
    mandados = _con_resend(correo, monkeypatch)
    excel, ppt = tmp_path / "a.xlsx", tmp_path / "b.pptx"
    excel.write_bytes(b"x" * 600)
    ppt.write_bytes(b"x" * 600)
    monkeypatch.setattr(correo, "ADJUNTOS_TOPE_TOTAL_MB", 0.001)  # 1000 bytes: cada uno entra, los dos no
    with pytest.raises(SystemExit, match="entre todos"):
        correo.enviar(["a@ejemplo.test"], [], "🏷️ Campañas", "Hola", adjuntos=[str(excel), str(ppt)])
    assert mandados == []
    assert correo.enviar(["a@ejemplo.test"], [], "🏷️ Campañas", "Hola", adjuntos=[str(excel)]) == "abc-1"


def test_responder_guarda_la_copia_con_el_pr_del_hilo(correo, con_storage, monkeypatch):
    _con_resend(correo, monkeypatch, id_="resp-1")
    monkeypatch.setattr(correo, "detalle", lambda _id: {
        "de": "ana@ejemplo.test", "para": ["respuestas@ejemplo.test"], "cc": [], "asunto": "🌙 Algo · 14/12",
        "message_id": "<m@x>",
        "references": "", "pr_citado": 190})
    copias = []
    monkeypatch.setattr(correo, "subir_al_storage", lambda clave, datos, **_k: copias.append(json.loads(datos)))
    correo.responder("abc", "Lo anotamos.", nombre="Sofía", archivar=True)
    assert [(c["id"], c["asunto"], c["pr"], c["firma"]) for c in copias] == [
        ("resp-1", "Re: 🌙 Algo · 14/12", 190, "Sofía")]
    correo.responder("abc", "Lo anotamos.", nombre="Sofía")  # sin archivar (como librería)
    assert len(copias) == 1


def test_la_linea_de_comandos_tiene_privado_y_archivar_historial(correo):
    fuente = (RAIZ / ".claude" / "skills" / "correo-del-equipo" / "scripts" / "correo.py").read_text(encoding="utf-8")
    assert fuente.count('add_argument("--privado"') == 2
    assert "archivar=not a.privado" in fuente and 'sub.add_parser("archivar-historial")' in fuente
    skill = (RAIZ / ".claude" / "skills" / "correo-del-equipo" / "SKILL.md").read_text(encoding="utf-8")
    assert "--privado" in skill and "archivar-historial" in skill


def test_archivar_historial_sube_los_de_la_casilla_del_equipo(correo, con_storage, monkeypatch):
    ahora = dt.datetime.now(dt.timezone.utc)
    hace = lambda dias: (ahora - dt.timedelta(days=dias)).isoformat()  # noqa: E731
    paginas = {
        "/emails?limit=100": {"has_more": True, "data": [
            {"id": "m1", "from": "Clara · Escuadrón Lechuza <agentes@equipo.test>", "subject": "🌙 Algo", "created_at": hace(1)},
            {"id": "m2", "from": "Plataforma <avisos@otra.test>", "subject": "Tu clave", "created_at": hace(1)},
            {"id": "m3", "from": "Valentina · Escuadrón Lechuza <agentes@equipo.test>",
             "subject": "📈 Clientes VIP · noviembre", "created_at": hace(2)},
        ]},
        "/emails?limit=100&after=m3": {"has_more": True, "data": [
            {"id": "m4", "from": "Valentina · Escuadrón Lechuza <agentes@equipo.test>",
             "subject": "🏷️ Campañas · 10/12", "created_at": hace(3)},
            {"id": "m5", "from": "Clara · Escuadrón Lechuza <agentes@equipo.test>", "subject": "🌙 Viejo",
             "created_at": hace(40)},
        ]},
    }
    detalles = {
        "/emails/m1": {"id": "m1", "from": "Clara · Escuadrón Lechuza <agentes@equipo.test>", "subject": "🌙 Algo",
                       "text": "Hola Ivan.\n\nPR #190"},
        "/emails/m4": {"id": "m4", "from": "Valentina · Escuadrón Lechuza <agentes@equipo.test>",
                       "subject": "🏷️ Campañas · 10/12", "text": "Arrancó Ta-Ta."},
    }
    pedidos = []

    def pedir(metodo, ruta, cuerpo=None):
        pedidos.append(ruta)
        return paginas.get(ruta) or detalles[ruta]

    copias = []
    monkeypatch.setattr(correo, "pedir", pedir)
    monkeypatch.setattr(correo, "subir_al_storage", lambda clave, datos, **_k: copias.append((clave, json.loads(datos))))
    assert correo.archivar_historial(30, pausa_s=0) == (2, 2)
    assert [(c["id"], c["firma"], c["pr"]) for _, c in copias] == [("m1", "Clara", 190), ("m4", "Valentina", None)]
    assert "/emails/m2" not in pedidos and "/emails/m3" not in pedidos and "/emails/m5" not in pedidos


def test_archivar_historial_dice_claro_si_no_puede(correo, monkeypatch, con_storage):
    def sin_permiso(metodo, ruta, cuerpo=None):
        raise SystemExit("Resend respondió 401: restricted_api_key")

    monkeypatch.setattr(correo, "pedir", sin_permiso)
    with pytest.raises(SystemExit, match="no deja listar los mails mandados"):
        correo.archivar_historial(7, pausa_s=0)


def test_archivar_historial_sin_storage_no_empieza(correo, monkeypatch):
    monkeypatch.setattr(correo, "pedir", lambda *a, **k: pytest.fail("no tenía que llamar a Resend"))
    with pytest.raises(SystemExit, match="Falta la clave del Storage"):
        correo.archivar_historial(7)


def test_archivar_historial_con_la_casilla_de_gmail_sube_los_de_la_vieja(correo, con_storage, monkeypatch):
    """Revisión del 21/12/2026: desde ese día la rutina pone en CORREO_CASILLA la de Gmail (sale por la
    plataforma), pero lo de antes salió de la vieja y sigue siendo del equipo. Otro remitente de la cuenta de Resend,
    no (aunque la casilla aparezca en su nombre)."""
    monkeypatch.setenv("CORREO_CASILLA", "escuadron@gmail.test")
    import correo as modulo
    correo = importlib.reload(modulo)
    hace = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)).isoformat()
    vieja = "Clara · Escuadrón Lechuza <agentes.tienda@tenovastudio.com>"
    disfrazado = '"agentes.tienda@tenovastudio.com" <otro@afuera.test>'
    paginas = {"/emails?limit=100": {"has_more": False, "data": [
        {"id": "m1", "from": vieja, "subject": "🌙 Informe", "created_at": hace},
        {"id": "m2", "from": disfrazado, "subject": "🌙 Otro", "created_at": hace},
    ]}}
    detalles = {"/emails/m1": {"id": "m1", "from": vieja, "subject": "🌙 Informe", "text": "Hola Ivan."}}
    copias = []
    monkeypatch.setattr(correo, "pedir", lambda metodo, ruta, cuerpo=None: paginas.get(ruta) or detalles[ruta])
    monkeypatch.setattr(correo, "subir_al_storage", lambda clave, datos, **_k: copias.append(json.loads(datos)))
    assert correo.archivar_historial(30, pausa_s=0) == (1, 1)
    assert [(c["id"], c["firma"]) for c in copias] == [("m1", "Clara")]
