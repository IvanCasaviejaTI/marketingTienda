"""El Drive del Escuadrón (Ivan, 29/12/2026: «la casilla de Gmail del Escuadrón tiene 15 GB; toda la parte de
precios podría alojarse ahí, nada de VIP»): las carpetas, la subida en tramos, el link abierto solo en la carpeta
de la semana, las 12 semanas y que nunca quede una semana a medias. Con la API de Drive falsa (drive_falso.py)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import drive_escuadron as de  # noqa: E402
from drive_falso import DriveFalso, drive_de_prueba  # noqa: E402

SEMANA = "2026-12-28"


def _excel(carpeta: Path, nombre: str, datos: bytes) -> Path:
    ruta = carpeta / nombre
    ruta.write_bytes(datos)
    return ruta


def _semana(tmp_path: Path) -> list[Path]:
    return [_excel(tmp_path, f"Precios Devoto {SEMANA} (parte 1 de 2).xlsx", b"devoto-uno-" * 3),
            _excel(tmp_path, f"Precios Devoto {SEMANA} (parte 2 de 2).xlsx", b"devoto-dos"),
            _excel(tmp_path, f"Precios Géant {SEMANA}.xlsx", b"geant"),
            _excel(tmp_path, f"Precios competencia {SEMANA} (resumen).xlsx", b"liviano")]


# ── el permiso ────────────────────────────────────────────────────────────────

def test_el_permiso_sale_de_render_o_del_archivo_de_la_pc_y_nunca_se_mezcla(tmp_path):
    env = {"DRIVE_ESCUADRON_REFRESH_TOKEN": "r", "DRIVE_ESCUADRON_CLIENT_ID": "c", "DRIVE_ESCUADRON_CLIENT_SECRET": "s"}
    assert de.credenciales(env=env) == {"client_id": "c", "client_secret": "s", "refresh_token": "r"}
    # Sin cliente propio, el de GA4.
    assert de.credenciales(env={"DRIVE_ESCUADRON_REFRESH_TOKEN": "r", "GOOGLE_CLIENT_ID": "g",
                                "GOOGLE_CLIENT_SECRET": "gs"}) == {"client_id": "g", "client_secret": "gs",
                                                                   "refresh_token": "r"}
    assert de.credenciales(env={"DRIVE_ESCUADRON_REFRESH_TOKEN": "r"}) is None   # sin cliente no anda
    assert de.credenciales(env={}) is None and not de.hay_drive(env={})
    assert de.hay_drive(env=env)
    archivo = tmp_path / "drive.json"
    archivo.write_text('{"client_id": "pc", "client_secret": "ps", "refresh_token": "pr", "cuenta": "x"}')
    assert de.credenciales(archivo, env={}) == {"client_id": "pc", "client_secret": "ps", "refresh_token": "pr"}
    # Con el permiso en el entorno, el archivo no se usa (un permiso solo anda con su cliente).
    assert de.credenciales(archivo, env=env)["client_id"] == "c"
    assert de.credenciales(tmp_path / "no-esta.json", env={}) is None


def test_cuantas_semanas_quedan():
    assert de.semanas_a_guardar(env={}) == 12
    assert de.semanas_a_guardar(env={"PRECIOS_DRIVE_SEMANAS": "8"}) == 8
    assert de.semanas_a_guardar(env={"PRECIOS_DRIVE_SEMANAS": "0"}) == 1
    assert de.semanas_a_guardar(env={"PRECIOS_DRIVE_SEMANAS": "muchas"}) == 12


# ── las puras ────────────────────────────────────────────────────────────────

def test_se_borran_las_semanas_de_mas_y_nunca_lo_que_no_es_una_semana():
    semanas = [{"id": f"s{i}", "name": f"2026-{m:02d}-{d:02d}"}
               for i, (m, d) in enumerate([(9, 21), (9, 28), (10, 5), (10, 12), (10, 19), (10, 26), (11, 2), (11, 9),
                                           (11, 16), (11, 23), (11, 30), (12, 7), (12, 14), (12, 21)])]
    otras = [{"id": "x", "name": "Copia de 2026-09-21"}, {"id": "y", "name": "notas"}, {"id": "z", "name": "2026-13-01"}]
    borrar = de.semanas_a_borrar(semanas + otras + [{"id": "n", "name": SEMANA}], SEMANA, 12)
    assert [c["name"] for c in borrar] == ["2026-09-21", "2026-09-28", "2026-10-05"]
    # Una semana vieja subida a mano se queda (aunque no sea de las 12 más nuevas).
    assert "2026-09-21" not in [c["name"] for c in de.semanas_a_borrar(semanas, "2026-09-21", 12)]
    assert de.semanas_a_borrar(semanas[:3], SEMANA, 12) == []


def test_las_puras():
    assert de.siguiente_byte("bytes=0-8388607") == 8388608 and de.siguiente_byte(None) == 0
    assert de.siguiente_byte("bytes=5-9") == 0
    assert de.es_semana("2026-12-28") and not de.es_semana("2026-02-30") and not de.es_semana("28/12/2026")
    assert de.hasta_cuando("2026-12-28").isoformat() == "2027-03-22"
    assert de.consulta("O'Neill \\ x", "p", carpeta=True) == (
        "name = 'O\\'Neill \\\\ x' and 'p' in parents and trashed = false and "
        "mimeType = 'application/vnd.google-apps.folder'")
    assert de.consulta(padre="p", carpeta=False).endswith("mimeType != 'application/vnd.google-apps.folder'")
    assert de.link_carpeta("abc") == "https://drive.google.com/drive/folders/abc"
    assert de.link_descarga("abc") == "https://drive.google.com/uc?export=download&id=abc"
    assert de.prohibidos(["Precios Disco.xlsx", "Clientes VIP 2026.xlsx", "tickets.xlsx", "Cédulas.xlsx"]) == [
        "Clientes VIP 2026.xlsx", "tickets.xlsx", "Cédulas.xlsx"]
    assert de.TRAMO % (256 * 1024) == 0   # Drive pide tramos múltiplos de 256 KiB


def test_los_errores_nunca_dicen_la_direccion_de_la_subida():
    assert de.error_sin_secretos(ConnectionError("https://subida.falsa/1?upload_id=secreto")) == "ConnectionError"
    assert de.error_sin_secretos(de.ErrorDeDrive(403, "storageQuotaExceeded")) == \
        "ErrorDeDrive: Drive contestó 403 (storageQuotaExceeded)"


# ── una semana ───────────────────────────────────────────────────────────────

def test_arma_las_carpetas_abre_solo_la_de_la_semana_y_sube_en_tramos(tmp_path):
    drive, api, _ = drive_de_prueba(tramo=4)
    archivos = _semana(tmp_path)
    r = de.subir_semana(drive, archivos, SEMANA, avisar=lambda _: None)

    raiz = api.buscar(de.RAIZ, "root")
    semana = api.buscar(SEMANA, raiz["id"])
    assert raiz["mimeType"] == semana["mimeType"] == de.CARPETA
    # Cualquiera con el link ve la carpeta de la semana (y lo de adentro, que hereda); la de arriba, no.
    assert semana["permisos"] == [{"role": "reader", "type": "anyone", "allowFileDiscovery": False}]
    assert raiz["permisos"] == []
    adentro = {f["name"]: f for f in api.hijos(semana["id"])}
    assert sorted(adentro) == sorted(a.name for a in archivos)
    for a in archivos:
        assert adentro[a.name]["datos"] == a.read_bytes() and adentro[a.name]["permisos"] == []
        assert adentro[a.name]["mimeType"] == de.XLSX
    # De a 4 bytes: nunca un archivo entero de una vez (en el servidor, de a 8 MiB).
    assert max(api.tramos) == 4 and sum(api.tramos) == sum(a.stat().st_size for a in archivos)
    assert r["carpeta"] == de.link_carpeta(semana["id"]) and r["carpeta_id"] == semana["id"]
    assert [x["url"] for x in r["archivos"]] == [de.link_descarga(adentro[a.name]["id"]) for a in archivos]
    assert r["semanas"] == 12 and r["hasta"] == "2027-03-22" and r["borradas"] == [] and r["reemplazados"] == 0
    assert r["espacio"]["total_gb"] == 15.0 and r["espacio"]["cuenta"] == "escuadron@prueba.uy"
    assert api.tokens == 1   # el permiso de una hora se pide una vez


def test_si_un_tramo_se_corta_pregunta_hasta_donde_llego_y_sigue(tmp_path):
    drive, api, pausas = drive_de_prueba(tramo=4, cortes={1: "antes", 3: "despues", 4: "antes"})
    archivos = _semana(tmp_path)
    de.subir_semana(drive, archivos, SEMANA, avisar=lambda _: None)
    semana = api.buscar(SEMANA, api.buscar(de.RAIZ)["id"])
    for a in archivos:
        assert api.buscar(a.name, semana["id"])["datos"] == a.read_bytes()
    assert pausas == [1, 1, 1]   # una pausa corta por corte: después de cada uno avanzó


def test_si_drive_esta_ocupado_espera_y_reintenta(tmp_path):
    drive, api, pausas = drive_de_prueba()
    api.ocupado = 2
    de.subir_semana(drive, _semana(tmp_path)[:1], SEMANA, avisar=lambda _: None)
    assert pausas == [1, 2]


def test_si_el_permiso_de_una_hora_vence_pide_otro(tmp_path):
    drive, api, _ = drive_de_prueba()
    api.vencer = 1
    de.subir_semana(drive, _semana(tmp_path)[:1], SEMANA, avisar=lambda _: None)
    assert api.tokens == 2


def test_si_sacaron_el_permiso_lo_dice_sin_subir_nada(tmp_path):
    drive, api, _ = drive_de_prueba()
    api.sin_permiso = True
    with pytest.raises(de.SinPermiso, match="invalid_grant"):
        de.subir_semana(drive, _semana(tmp_path), SEMANA, avisar=lambda _: None)
    assert api.archivos == {}


def test_si_falla_en_el_medio_no_queda_una_semana_a_medias_ni_se_borran_las_viejas(tmp_path):
    api = DriveFalso(lleno_en=f"Precios Géant {SEMANA}.xlsx")
    raiz = api.crear(de.RAIZ, carpeta=True)
    vieja = api.crear("2026-09-01", raiz, carpeta=True)
    for i in range(12):
        api.crear(f"2026-10-{i + 1:02d}", raiz, carpeta=True)
    drive, _, _ = drive_de_prueba(api)
    with pytest.raises(de.ErrorDeDrive, match="storageQuotaExceeded"):
        de.subir_semana(drive, _semana(tmp_path), SEMANA, avisar=lambda _: None)
    assert api.buscar(SEMANA, raiz) is None            # la carpeta nueva se sacó, con lo que llegó a subir
    assert vieja in api.archivos and len(api.hijos(raiz)) == 13   # no se borró ninguna semana vieja
    assert all(f["mimeType"] == de.CARPETA for f in api.archivos.values())


def test_si_se_vuelve_a_subir_la_misma_semana_el_link_es_el_mismo_y_queda_solo_lo_nuevo(tmp_path):
    drive, api, _ = drive_de_prueba()
    primera = de.subir_semana(drive, _semana(tmp_path), SEMANA, avisar=lambda _: None)
    otra = tmp_path / "otra"
    otra.mkdir()
    nuevos = [_excel(otra, f"Precios Devoto {SEMANA}.xlsx", b"devoto-entero"),
              _excel(otra, f"Precios Géant {SEMANA}.xlsx", b"geant-nuevo")]
    segunda = de.subir_semana(drive, nuevos, SEMANA, avisar=lambda _: None)
    assert segunda["carpeta"] == primera["carpeta"] and segunda["reemplazados"] == 4
    adentro = {f["name"]: f["datos"] for f in api.hijos(primera["carpeta_id"])}
    assert adentro == {f"Precios Devoto {SEMANA}.xlsx": b"devoto-entero", f"Precios Géant {SEMANA}.xlsx": b"geant-nuevo"}


def test_quedan_las_ultimas_12_semanas_y_lo_demas_no_se_toca(tmp_path):
    api = DriveFalso(pagina=5)   # con páginas chicas: la búsqueda las recorre todas
    raiz = api.crear(de.RAIZ, carpeta=True)
    viejas = [f"2026-{m:02d}-{d:02d}" for m, d in [(9, 28), (10, 5), (10, 12), (10, 19), (10, 26), (11, 2), (11, 9),
                                                   (11, 16), (11, 23), (11, 30), (12, 7), (12, 14), (12, 21)]]
    for nombre in viejas:
        semana = api.crear(nombre, raiz, carpeta=True)
        api.crear(f"Precios Disco {nombre}.xlsx", semana, datos=b"x")
    api.crear("Notas de Ivan", raiz, carpeta=True)
    otra_raiz = api.crear("2026-01-05", "root", carpeta=True)   # afuera de «Precios de la competencia»
    drive, _, _ = drive_de_prueba(api)
    r = de.subir_semana(drive, _semana(tmp_path), SEMANA, avisar=lambda _: None)
    assert r["borradas"] == ["2026-09-28", "2026-10-05"]
    nombres = sorted(f["name"] for f in api.hijos(raiz))
    assert nombres == sorted(viejas[2:] + [SEMANA, "Notas de Ivan"])
    assert not any(f["name"] == "Precios Disco 2026-09-28.xlsx" for f in api.archivos.values())   # con lo de adentro
    assert otra_raiz in api.archivos


def test_nunca_sube_nada_que_suene_a_clientes(tmp_path):
    drive, api, _ = drive_de_prueba()
    archivos = _semana(tmp_path) + [_excel(tmp_path, "Clientes VIP diciembre.xlsx", b"no")]
    with pytest.raises(ValueError, match="nunca nada de clientes"):
        de.subir_semana(drive, archivos, SEMANA, avisar=lambda _: None)
    assert api.pedidos == []


def test_sin_permiso_no_se_conecta(tmp_path, monkeypatch):
    for v in ("DRIVE_ESCUADRON_REFRESH_TOKEN", "DRIVE_ESCUADRON_CLIENT_ID", "DRIVE_ESCUADRON_CLIENT_SECRET"):
        monkeypatch.delenv(v, raising=False)
    with pytest.raises(de.SinConectar, match="autorizar_drive.py"):
        de.Drive.conectar(tmp_path / "no-esta.json")


# ── los archivos chicos (la biblioteca del Escuadrón, 31/12/2026) ─────────────

def test_el_cuerpo_multipart_lleva_lo_de_afuera_y_los_datos_y_un_separador_que_no_esta_en_los_datos():
    from drive_falso import partes_multipart

    cuerpo, contenido = de.multipart({"name": "Lección ñ.md"}, b"--abc\r\n# hola", "text/markdown", separador="abc")
    assert contenido.startswith("multipart/related; boundary=") and not contenido.endswith("=abc")   # estaba en los datos
    meta, datos, tipo = partes_multipart(cuerpo, contenido)
    assert (meta, datos, tipo) == ({"name": "Lección ñ.md"}, b"--abc\r\n# hola", "text/markdown")


def test_crear_leer_y_reescribir_un_archivo_chico():
    drive, api, _ = drive_de_prueba()
    carpeta, _ = drive.carpeta("Biblioteca del Escuadrón")
    id_ = drive.crear_archivo("indice.json", carpeta, b'{"lecciones": []}', "application/json",
                              {"biblioteca": "indice"})
    assert drive.leer(id_) == b'{"lecciones": []}'
    assert api.archivos[id_]["appProperties"] == {"biblioteca": "indice"}
    # Reescribir: el mismo id (el mismo link), otros datos y, si se dice, otro nombre.
    drive.reescribir(id_, b'{"lecciones": [1]}', "application/json", nombre="indice.json")
    assert drive.leer(id_) == b'{"lecciones": [1]}' and len(api.hijos(carpeta)) == 1
    # Solo los datos (el índice): la subida simple, y las propiedades quedan.
    drive.reescribir(id_, b'{"lecciones": [1, 2]}', "application/json")
    assert drive.leer(id_) == b'{"lecciones": [1, 2]}' and api.archivos[id_]["appProperties"] == {"biblioteca": "indice"}
    # Lo que se pide al listar: las propiedades, solo si se piden.
    assert "appProperties" not in drive.listar(de.consulta(padre=carpeta))[0]
    assert drive.listar(de.consulta(padre=carpeta), campos="id,name,appProperties")[0]["appProperties"] == {
        "biblioteca": "indice"}
    # Si no está: ErrorDeDrive con 404 (la biblioteca lo vuelve a buscar).
    api._borrar(id_)
    for hacer in (lambda: drive.leer(id_), lambda: drive.reescribir(id_, b"x", "text/markdown")):
        with pytest.raises(de.ErrorDeDrive) as e:
            hacer()
        assert e.value.estado == 404
