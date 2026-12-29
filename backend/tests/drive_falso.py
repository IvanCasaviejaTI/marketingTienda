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
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import drive_escuadron as de  # noqa: E402

SUBIDAS = "https://subida.falsa/"


class Respuesta:
    def __init__(self, status_code: int, cuerpo=None, headers: dict | None = None):
        self.status_code = status_code
        self._cuerpo = cuerpo
        self.headers = headers or {}

    def json(self):
        if self._cuerpo is None:
            raise ValueError("sin cuerpo")
        return self._cuerpo


def _error(codigo: int, motivo: str) -> Respuesta:
    return Respuesta(codigo, {"error": {"code": codigo, "errors": [{"reason": motivo}], "message": "x"}})


def _sin_escape(texto: str) -> str:
    return re.sub(r"\\(.)", r"\1", texto)


class DriveFalso:
    def __init__(self, cortes: dict | None = None, lleno_en: str | None = None, pagina: int = 1000):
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
        self.tokens = 0
        self._n = 0
        self._puts = 0

    # ---- lo de adentro, para mirar en las pruebas

    def nuevo_id(self) -> str:
        self._n += 1
        return f"id{self._n}"

    def crear(self, nombre: str, padre: str = "root", carpeta: bool = False, datos: bytes = b"") -> str:
        id_ = self.nuevo_id()
        self.archivos[id_] = {"id": id_, "name": nombre, "parents": [padre], "permisos": [], "orden": self._n,
                              "mimeType": de.CARPETA if carpeta else de.XLSX, "datos": datos}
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
        cuerpo = {"files": [{"id": f["id"], "name": f["name"], "mimeType": f["mimeType"]} for f in pagina]}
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
            s["id"] = self.crear(s["meta"]["name"], s["meta"]["parents"][0], datos=bytes(s["datos"]))
        return Respuesta(200, {"id": s["id"], "name": s["meta"]["name"], "size": str(s["total"])})


def drive_de_prueba(api: DriveFalso | None = None, tramo: int = 4, **kw) -> tuple[de.Drive, DriveFalso, list]:
    """Un Drive con la API falsa, tramos chicos y sin pausas de verdad (las anota)."""
    api = api or DriveFalso(**kw)
    pausas: list[float] = []
    return de.Drive("cliente", "secreto", "permiso", sesion=api, dormir=pausas.append, tramo=tramo), api, pausas
