"""La API de Drive v3 en memoria: lo que usa scripts/drive_escuadron.py, sin red.

Se pasa como `sesion` de drive_escuadron.Drive. Guarda carpetas y archivos (con su contenido), los permisos, las
subidas reanudables tramo por tramo y cada pedido. Para probar lo que sale mal:

    cortes      {n: "antes" | "despues"}: el tramo n (contando todos los PUT con datos, desde 0) se corta;
                «antes», sin que Drive lo reciba; «despues», recibido pero sin respuesta
    lleno_en    el nombre del archivo cuya subida Drive rechaza por falta de lugar (403 storageQuotaExceeded)
    ocupado     cuántos de los próximos pedidos a la API contestan 503
    vencer      cuántos de los próximos pedidos a la API contestan 401 (el permiso de una hora venció)
    sin_permiso el permiso duradero no anda (invalid_grant)
    pagina      cuántos archivos devuelve cada página de una búsqueda
    caido       la red no llega a Google (cada pedido a la API se corta)
    latencia    cuántos segundos tarda cada pedido (para medir la biblioteca con un Drive lento)

La biblioteca del Escuadrón (31/12/2026) usa además los archivos chicos: crear y reescribir con «multipart» (lo de
afuera y los datos en un pedido, con sus appProperties), reescribir solo los datos con «media» y leer con alt=media.
"""
from __future__ import annotations

import hashlib
import json as jsonlib
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import drive_escuadron as de  # noqa: E402

SUBIDAS = "https://subida.falsa/"


class Respuesta:
    def __init__(self, status_code: int, cuerpo=None, headers: dict | None = None, content: bytes = b""):
        self.status_code = status_code
        self._cuerpo = cuerpo
        self.headers = headers or {}
        self.content = content

    def json(self):
        if self._cuerpo is None:
            raise ValueError("sin cuerpo")
        return self._cuerpo


def _error(codigo: int, motivo: str) -> Respuesta:
    return Respuesta(codigo, {"error": {"code": codigo, "errors": [{"reason": motivo}], "message": "x"}})


def _sin_escape(texto: str) -> str:
    return re.sub(r"\\(.)", r"\1", texto)


def partes_multipart(cuerpo: bytes, contenido: str) -> tuple[dict, bytes, str]:
    """Lo de afuera, los datos y su tipo de una subida «multipart» (como la arma drive_escuadron.multipart)."""
    separador = re.search(r"boundary=(\S+)", contenido)[1].encode()
    trozos = cuerpo.split(b"--" + separador)
    assert trozos[0] == b"" and trozos[-1] == b"--\r\n" and len(trozos) == 4, "multipart mal armado"
    partes = []
    for t in trozos[1:3]:
        assert t.startswith(b"\r\n") and t.endswith(b"\r\n")
        cabeza, _, datos = t[2:-2].partition(b"\r\n\r\n")
        partes.append((cabeza.decode(), datos))
    assert partes[0][0].startswith("Content-Type: application/json")
    return jsonlib.loads(partes[0][1]), partes[1][1], partes[1][0].removeprefix("Content-Type: ")


class DriveFalso:
    def __init__(self, cortes: dict | None = None, lleno_en: str | None = None, pagina: int = 1000,
                 latencia: float = 0.0):
        self.archivos: dict[str, dict] = {}
        self.subidas: dict[str, dict] = {}
        self.pedidos: list[tuple[str, str]] = []
        self.tramos: list[int] = []          # el tamaño de cada PUT con datos
        self.cortes = dict(cortes or {})
        self.lleno_en = lleno_en
        self.pagina = pagina
        self.ocupado = 0
        self.vencer = 0
        self.sin_permiso = False
        self.caido = False
        self.latencia = latencia
        self.tokens = 0
        self._n = 0
        self._puts = 0

    # ---- lo de adentro, para mirar en las pruebas

    def nuevo_id(self) -> str:
        self._n += 1
        return f"id{self._n}"

    def crear(self, nombre: str, padre: str = "root", carpeta: bool = False, datos: bytes = b"",
              tipo: str | None = None, propiedades: dict | None = None, descripcion: str | None = None) -> str:
        id_ = self.nuevo_id()
        self.archivos[id_] = {"id": id_, "name": nombre, "parents": [padre], "permisos": [], "orden": self._n,
                              "mimeType": de.CARPETA if carpeta else (tipo or de.XLSX), "datos": datos,
                              "appProperties": dict(propiedades or {}), "version": 1, "description": descripcion}
        return id_

    def hijos(self, padre: str, carpeta: bool | None = None) -> list[dict]:
        return [f for f in self.archivos.values() if padre in f["parents"]
                and (carpeta is None or (f["mimeType"] == de.CARPETA) == carpeta)]

    def buscar(self, nombre: str, padre: str = "root") -> dict | None:
        return next((f for f in self.archivos.values() if f["name"] == nombre and padre in f["parents"]), None)

    # ---- la API

    def request(self, method, url, params=None, json=None, data=None, headers=None, timeout=None):
        params = params or {}
        self.pedidos.append((method, url.split("?")[0]))
        if self.latencia:
            time.sleep(self.latencia)
        if self.caido and url != de.TOKEN_URL:
            raise ConnectionError("no hay red")
        if url == de.TOKEN_URL:
            if self.sin_permiso:
                return Respuesta(400, {"error": "invalid_grant", "error_description": "Token has been expired"})
            self.tokens += 1
            return Respuesta(200, {"access_token": f"tok{self.tokens}", "expires_in": 3600})
        if url.startswith(SUBIDAS):
            return self._tramo(url, data or b"", (headers or {}).get("Content-Range", ""))
        assert (headers or {}).get("Authorization", "").startswith("Bearer tok"), "sin permiso en el pedido"
        if self.vencer:
            self.vencer -= 1
            return Respuesta(401, {"error": {"code": 401, "status": "UNAUTHENTICATED"}})
        if self.ocupado:
            self.ocupado -= 1
            return _error(503, "backendError")
        if url == de.SUBIDA and method == "POST" and params.get("uploadType") == "multipart":
            meta, datos, tipo = partes_multipart(data, headers["Content-Type"])
            assert meta["mimeType"] == tipo
            id_ = self.crear(meta["name"], meta["parents"][0], datos=datos, tipo=tipo,
                             propiedades=meta.get("appProperties"), descripcion=meta.get("description"))
            return Respuesta(200, {"id": id_})
        m = re.fullmatch(re.escape(de.SUBIDA) + r"/([^/?]+)", url)
        if m and method == "PATCH":
            assert params.get("uploadType") in ("multipart", "media")
            if m[1] not in self.archivos:
                return _error(404, "notFound")
            if params["uploadType"] == "media":   # solo los datos
                meta, datos, tipo = {}, bytes(data), headers["Content-Type"]
                assert not tipo.startswith("multipart/")
            else:
                meta, datos, tipo = partes_multipart(data, headers["Content-Type"])
                assert meta, "un multipart sin nada afuera va como media"
            f = self.archivos[m[1]]
            f.update(datos=datos, mimeType=tipo, version=f["version"] + 1)
            if meta.get("name"):
                f["name"] = meta["name"]
            f["appProperties"].update(meta.get("appProperties") or {})
            return Respuesta(200, {"id": m[1]})
        if url == de.SUBIDA and method == "POST":
            assert params.get("uploadType") == "resumable"
            if json["name"] == self.lleno_en:
                return _error(403, "storageQuotaExceeded")
            total = int(headers["X-Upload-Content-Length"])
            sesion = f"{SUBIDAS}{len(self.subidas) + 1}?upload_id=secreto"
            self.subidas[sesion] = {"meta": json, "total": total, "datos": bytearray()}
            return Respuesta(200, {}, {"Location": sesion})
        ruta = url.removeprefix(de.API + "/")
        if ruta == "files" and method == "GET":
            return self._listar(params)
        if ruta == "files" and method == "POST":
            id_ = self.crear(json["name"], json["parents"][0], carpeta=json.get("mimeType") == de.CARPETA)
            return Respuesta(200, {"id": id_})
        if ruta == "about" and method == "GET":
            usado = sum(len(f["datos"]) for f in self.archivos.values())
            return Respuesta(200, {"storageQuota": {"limit": str(15 * 1024 ** 3), "usage": str(usado)},
                                   "user": {"emailAddress": "escuadron@prueba.uy"}})
        m = re.fullmatch(r"files/([^/]+)/permissions", ruta)
        if m and method == "POST":
            self.archivos[m[1]]["permisos"].append(dict(json))
            return Respuesta(200, {"id": "anyoneWithLink"})
        m = re.fullmatch(r"files/([^/]+)", ruta)
        if m and method == "GET" and params.get("alt") == "media":
            if m[1] not in self.archivos:
                return _error(404, "notFound")
            return Respuesta(200, None, content=self.archivos[m[1]]["datos"])
        if m and method == "DELETE":
            if m[1] not in self.archivos:
                return _error(404, "notFound")
            self._borrar(m[1])
            return Respuesta(204)
        raise AssertionError(f"pedido inesperado: {method} {url}")

    def _listar(self, params) -> Respuesta:
        q = params["q"]
        padre = _sin_escape(re.search(r"'((?:[^'\\]|\\.)*)' in parents", q)[1])
        nombre = re.search(r"name = '((?:[^'\\]|\\.)*)'", q)
        tipo = re.search(r"mimeType (=|!=) '([^']+)'", q)
        assert "trashed = false" in q
        hallados = sorted((f for f in self.archivos.values() if padre in f["parents"]
                           and (not nombre or f["name"] == _sin_escape(nombre[1]))
                           and (not tipo or (f["mimeType"] == tipo[2]) == (tipo[1] == "="))),
                          key=lambda f: f["orden"])
        desde = int(params.get("pageToken") or 0)
        pagina = hallados[desde:desde + self.pagina]
        campos = re.search(r"files\(([^)]*)\)", params.get("fields", ""))[1].split(",")
        cuerpo = {"files": [{"id": f["id"], "name": f["name"], "mimeType": f["mimeType"],
                             **({"appProperties": f["appProperties"]} if "appProperties" in campos
                                and f["appProperties"] else {}),
                             **({"modifiedTime": f"2026-12-31T12:00:{f['version']:02d}Z"} if "modifiedTime" in campos
                                else {}),
                             # Lo que piden los baldes del Storage en el Drive (scripts/almacen_drive.py, 31/12/2026).
                             **({"size": str(len(f["datos"]))} if "size" in campos and f["mimeType"] != de.CARPETA
                                else {}),
                             **({"md5Checksum": hashlib.md5(f["datos"]).hexdigest()} if "md5Checksum" in campos
                                and f["mimeType"] != de.CARPETA else {}),
                             **({"createdTime": f"2026-12-31T12:{f['orden'] // 60:02d}:{f['orden'] % 60:02d}Z"}
                                if "createdTime" in campos else {}),
                             **({"description": f["description"]} if "description" in campos
                                and f.get("description") else {})}
                            for f in pagina]}
        if desde + self.pagina < len(hallados):
            cuerpo["nextPageToken"] = str(desde + self.pagina)
        return Respuesta(200, cuerpo)

    def _borrar(self, id_: str) -> None:
        for hijo in [f["id"] for f in self.archivos.values() if id_ in f["parents"]]:
            self._borrar(hijo)
        self.archivos.pop(id_, None)

    def _tramo(self, url: str, datos: bytes, rango: str) -> Respuesta:
        s = self.subidas[url]
        if datos:
            n = self._puts
            self._puts += 1
            self.tramos.append(len(datos))
            corte = self.cortes.get(n)
            if corte == "antes":
                raise ConnectionError(f"se cortó la red ({url})")
            m = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", rango)
            assert m and int(m[1]) == len(s["datos"]), f"tramo fuera de orden: {rango} con {len(s['datos'])}"
            assert int(m[2]) - int(m[1]) + 1 == len(datos) and int(m[3]) == s["total"]
            s["datos"] += datos
            if corte == "despues":
                raise ConnectionError(f"se cortó la red ({url})")
        else:
            assert rango == f"bytes */{s['total']}", rango
        if len(s["datos"]) < s["total"]:
            headers = {"Range": f"bytes=0-{len(s['datos']) - 1}"} if s["datos"] else {}
            return Respuesta(308, None, headers)
        if "id" not in s:
            # Con lo de afuera del primer pedido (el tipo, las appProperties y la descripción, si vinieron).
            s["id"] = self.crear(s["meta"]["name"], s["meta"]["parents"][0], datos=bytes(s["datos"]),
                                 tipo=s["meta"].get("mimeType"), propiedades=s["meta"].get("appProperties"),
                                 descripcion=s["meta"].get("description"))
        return Respuesta(200, {"id": s["id"], "name": s["meta"]["name"], "size": str(s["total"])})


def drive_de_prueba(api: DriveFalso | None = None, tramo: int = 4, **kw) -> tuple[de.Drive, DriveFalso, list]:
    """Un Drive con la API falsa, tramos chicos y sin pausas de verdad (las anota)."""
    api = api or DriveFalso(**kw)
    pausas: list[float] = []
    return de.Drive("cliente", "secreto", "permiso", sesion=api, dormir=pausas.append, tramo=tramo), api, pausas
