"""El Drive del Escuadrón: los Excel de precios de cada lunes, con 12 semanas de historia.

Ivan (29/12/2026): «tenemos el Drive de las lechuzas: la casilla de Gmail del Escuadrón tiene 15 GB; toda la
parte de precios podría alojarse ahí (nada de VIP)». Hasta ese día los Excel iban solo al Storage de Supabase
(plan gratis: 1 GB y 5 GB de transferencia por mes, compartidos con la base), y desde el PR #289 son el scrapeo
total: 160 a 200 MB por semana, así que ahí entraba una sola semana.

En el Drive de la casilla del Escuadrón queda así:

    Precios de la competencia/                    privada: la ve solo la casilla
        2026-12-28/                               cualquiera con el link puede verla
            Precios Devoto 2026-12-28 (parte 1 de 4).xlsx
            ...
            Precios competencia 2026-12-28 (resumen).xlsx      el liviano, el adjunto del mail
        2026-12-21/
        ...                                       las últimas 12 semanas; las más viejas se borran

Solo los precios de la competencia, que son públicos. NUNCA nada de Clientes VIP ni de clientes: el permiso es
`drive.file` (la plataforma ve y toca solo lo que subió ella), cada carpeta de semana queda abierta a cualquiera
con el link y `subir_semana` no sube un archivo cuyo nombre suene a clientes (NOMBRE_PROHIBIDO).

Por la API REST de Drive v3 con requests (sin dependencias nuevas; se importa recién al conectarse, así este
módulo se puede importar con la biblioteca estándar sola). Cada archivo se sube con la subida reanudable de Drive,
leyendo de a TRAMO del disco: nunca un archivo entero en memoria, y si la red se corta sigue desde donde quedó.

Desde el 31/12/2026 la biblioteca del Escuadrón (lo que estudia cada uno) vive acá también, en «Biblioteca del
Escuadrón/» (app/services/biblioteca.py). Son archivos chicos (una lección, el índice): se crean y se reescriben de
un saque, con los datos y lo de afuera (el nombre, las propiedades) en el mismo pedido (crear_archivo, reescribir), y
se leen enteros (leer). Con `drive.file` la plataforma lee y reescribe lo que subió ella.

El permiso se da una vez, con la cuenta del Escuadrón (backend/scripts/autorizar_drive.py). En el servidor
viene de las variables de entorno de Render (nunca del repo):

    DRIVE_ESCUADRON_REFRESH_TOKEN   el permiso duradero que deja autorizar_drive.py
    DRIVE_ESCUADRON_CLIENT_ID       y DRIVE_ESCUADRON_CLIENT_SECRET: el cliente OAuth de Google con el que se
                                    autorizó; si faltan, GOOGLE_CLIENT_ID y GOOGLE_CLIENT_SECRET (los de GA4)
    PRECIOS_DRIVE_SEMANAS           cuántas semanas quedan en el Drive (SEMANAS, 12)

En una PC, sin esas variables, lo lee del archivo que deja autorizar_drive.py (CREDENCIALES, fuera del repo).
Ningún error dice una clave, un token ni la dirección de una subida (error_sin_secretos).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import time
from datetime import date, timedelta
from pathlib import Path

SCOPE = "https://www.googleapis.com/auth/drive.file"
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/drive/v3"
SUBIDA = "https://www.googleapis.com/upload/drive/v3/files"
CARPETA = "application/vnd.google-apps.folder"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
# Lo que se pide de cada archivo al listar (listar(campos=...)).
CAMPOS = "id,name,mimeType,size,createdTime"
RAIZ = "Precios de la competencia"
SEMANAS = 12
# Lo que se manda por pedido en la subida reanudable: Drive pide múltiplos de 256 KiB (salvo el último tramo).
# 8 MiB: una parte de 32 MB va en 4 pedidos y en memoria hay uno solo por vez.
TRAMO = 32 * 256 * 1024
INTENTOS = 5          # cada pedido, si la red se corta o Drive está ocupado (con 1, 2, 4 y 8 segundos de pausa)
REINTENTAR = {429, 500, 502, 503, 504}
OCUPADO = {"rateLimitExceeded", "userRateLimitExceeded"}   # un 403 que es «esperá un poco», no «no podés»
CREDENCIALES = Path.home() / ".core-tienda" / "drive_escuadron.json"
SEMANA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
# Lo que nunca va al Drive (es público con el link): nada que suene a clientes.
NOMBRE_PROHIBIDO = re.compile(r"vip|client|ticket|c[eé]dula|fidelidad", re.I)


# --------------------------------------------------------------------------- el permiso

def _leer_archivo(ruta: Path | None) -> dict:
    try:
        d = json.loads(Path(ruta).read_text(encoding="utf-8")) if ruta else {}
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def credenciales(archivo: Path | None = None, env=None) -> dict | None:
    """El cliente OAuth y el permiso: de las variables de entorno (Render) o, si no están, del archivo que deja
    autorizar_drive.py. Nunca se mezclan (un permiso solo sirve con el cliente que lo pidió). None si falta algo."""
    env = os.environ if env is None else env
    if env.get("DRIVE_ESCUADRON_REFRESH_TOKEN"):
        c = {"client_id": env.get("DRIVE_ESCUADRON_CLIENT_ID") or env.get("GOOGLE_CLIENT_ID"),
             "client_secret": env.get("DRIVE_ESCUADRON_CLIENT_SECRET") or env.get("GOOGLE_CLIENT_SECRET"),
             "refresh_token": env.get("DRIVE_ESCUADRON_REFRESH_TOKEN")}
    elif archivo:
        guardado = _leer_archivo(archivo)
        c = {k: guardado.get(k) for k in ("client_id", "client_secret", "refresh_token")}
    else:
        return None
    return c if all(c.values()) else None


def hay_drive(env=None) -> bool:
    """Si el servidor tiene el permiso del Drive del Escuadrón (las variables de entorno)."""
    return credenciales(env=env) is not None


def semanas_a_guardar(env=None) -> int:
    env = os.environ if env is None else env
    try:
        return max(1, int(env.get("PRECIOS_DRIVE_SEMANAS") or SEMANAS))
    except ValueError:
        return SEMANAS


# --------------------------------------------------------------------------- puras

def es_semana(nombre: str) -> bool:
    """«2026-12-28» sí; «2026-13-01», «Copia de 2026-12-28» o «otra cosa», no. Pura."""
    if not SEMANA.match(nombre or ""):
        return False
    try:
        date.fromisoformat(nombre)
    except ValueError:
        return False
    return True


def comillas(texto: str) -> str:
    """Un nombre adentro de una búsqueda de Drive: la barra y la comilla, escapadas. Pura."""
    return texto.replace("\\", "\\\\").replace("'", "\\'")


def consulta(nombre: str | None = None, padre: str = "root", carpeta: bool | None = None) -> str:
    """La búsqueda de Drive: lo que está adentro de `padre` y no está en la papelera; con `nombre`, solo eso; con
    `carpeta`, solo carpetas (True) o solo archivos (False). Pura."""
    partes = [f"'{comillas(padre)}' in parents", "trashed = false"]
    if nombre is not None:
        partes.insert(0, f"name = '{comillas(nombre)}'")
    if carpeta is True:
        partes.append(f"mimeType = '{CARPETA}'")
    elif carpeta is False:
        partes.append(f"mimeType != '{CARPETA}'")
    return " and ".join(partes)


def semanas_a_borrar(carpetas: list[dict], nueva: str, guardar: int = SEMANAS) -> list[dict]:
    """De las carpetas de «Precios de la competencia», las que se borran: quedan las `guardar` semanas más nuevas y
    siempre la que se acaba de subir (aunque sea vieja: una subida a mano de una semana de antes). Lo que no tiene
    nombre de fecha no se toca nunca. Pura."""
    fechas = sorted({c["name"] for c in carpetas if es_semana(c.get("name", ""))}, reverse=True)
    quedan = set(fechas[:max(1, guardar)]) | {nueva}
    return [c for c in carpetas if es_semana(c.get("name", "")) and c["name"] not in quedan]


def siguiente_byte(rango: str | None) -> int:
    """Desde dónde sigue una subida reanudable: Drive dice lo que ya tiene («bytes=0-8388607» → 8388608). Sin
    rango, no tiene nada. Pura."""
    m = re.match(r"^bytes=0-(\d+)$", (rango or "").strip())
    return int(m.group(1)) + 1 if m else 0


def hasta_cuando(semana: str, guardar: int = SEMANAS) -> date:
    """Hasta qué lunes queda una semana en el Drive: se borra cuando llega la que está `guardar` semanas después.
    Pura."""
    return date.fromisoformat(semana) + timedelta(weeks=guardar)


def link_carpeta(id_: str) -> str:
    return f"https://drive.google.com/drive/folders/{id_}"


def link_descarga(id_: str) -> str:
    """Baja el archivo directo, sin cuenta de Google (la carpeta de la semana está abierta con el link)."""
    return f"https://drive.google.com/uc?export=download&id={id_}"


def prohibidos(nombres: list[str]) -> list[str]:
    """Los nombres que no pueden ir al Drive (suenan a clientes). Pura."""
    return [n for n in nombres if NOMBRE_PROHIBIDO.search(n)]


def multipart(metadatos: dict, datos: bytes, tipo: str, separador: str | None = None) -> tuple[bytes, str]:
    """El cuerpo de una subida «multipart» de Drive (lo de afuera en JSON y los datos, en un solo pedido) y su
    Content-Type. El separador es al azar y nunca aparece en los datos. Pura (salvo el azar)."""
    separador = separador or secrets.token_hex(16)
    while separador.encode() in datos:
        separador = secrets.token_hex(16)
    cuerpo = b"".join([
        f"--{separador}\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n".encode(),
        json.dumps(metadatos, ensure_ascii=False).encode("utf-8"),
        f"\r\n--{separador}\r\nContent-Type: {tipo}\r\n\r\n".encode(),
        datos,
        f"\r\n--{separador}--\r\n".encode(),
    ])
    return cuerpo, f"multipart/related; boundary={separador}"


# --------------------------------------------------------------------------- errores

class ErrorDeDrive(Exception):
    """Lo que contestó Google: el código y el motivo («storageQuotaExceeded», «accessNotConfigured»…). Nunca un
    link, un token ni el texto entero de la respuesta."""

    def __init__(self, estado: int, motivo: str = ""):
        self.estado = estado
        self.motivo = motivo
        super().__init__(f"Drive contestó {estado}" + (f" ({motivo})" if motivo else ""))


class SinPermiso(ErrorDeDrive):
    """El permiso venció, lo sacaron o el cliente no es el que lo pidió: hay que volver a autorizar
    (backend/scripts/autorizar_drive.py)."""


class SinConectar(Exception):
    """No hay permiso del Drive (ni las variables de entorno ni el archivo de autorizar_drive.py)."""


def _motivo(r) -> str:
    """El motivo que da Google, solo letras: de la API de Drive (error.errors[0].reason o error.status) o del
    permiso (error: «invalid_grant»)."""
    try:
        d = r.json()
    except ValueError:
        return ""
    e = d.get("error") if isinstance(d, dict) else None
    if isinstance(e, dict):
        errores = e.get("errors") or []
        motivo = (errores[0].get("reason") if errores and isinstance(errores[0], dict) else None) or e.get("status")
    else:
        motivo = e
    return re.sub(r"[^A-Za-z0-9_.-]", "", str(motivo or ""))[:60]


def error_sin_secretos(e: BaseException) -> str:
    """Para el log y el mail: el tipo y, si es de Google, el código y el motivo. Nunca el texto de otro error: el
    de requests puede traer la dirección de una subida, que sirve para seguir subiendo."""
    if isinstance(e, ErrorDeDrive):
        return f"{type(e).__name__}: {e}"
    return type(e).__name__


# --------------------------------------------------------------------------- la API

class Drive:
    """Lo mínimo de la API de Drive v3 para los precios (carpetas, subir, compartir con el link, listar y borrar) y
    para la biblioteca (leer, crear y reescribir archivos chicos).
    `sesion` es una requests.Session (en las pruebas, una de mentira); `dormir`, la pausa entre reintentos."""

    def __init__(self, client_id: str, client_secret: str, refresh_token: str, sesion=None, dormir=time.sleep,
                 reloj=time.monotonic, tramo: int = TRAMO):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self._sesion = sesion
        self.dormir = dormir
        self.reloj = reloj
        self.tramo = tramo
        self._token: str | None = None
        self._vence = 0.0

    @classmethod
    def conectar(cls, archivo: Path | None = None, **kw) -> Drive:
        c = credenciales(archivo)
        if not c:
            raise SinConectar("No hay permiso del Drive del Escuadrón: falta autorizarlo (backend/scripts/"
                              "autorizar_drive.py) o cargar DRIVE_ESCUADRON_REFRESH_TOKEN.")
        return cls(c["client_id"], c["client_secret"], c["refresh_token"], **kw)

    @property
    def sesion(self):
        if self._sesion is None:
            import requests  # noqa: PLC0415  (en el servidor está: requirements.txt)
            self._sesion = requests.Session()
        return self._sesion

    # ---- pedidos

    def _enviar(self, metodo: str, url: str, timeout=(15, 120), **kw):
        """Un pedido, con reintentos si la red se corta o Google está ocupado (429, 5xx o un 403 de cuota)."""
        r = None
        for intento in range(INTENTOS):
            try:
                r = self.sesion.request(metodo, url, timeout=timeout, **kw)
            except OSError:  # la red (los errores de requests también son OSError)
                if intento == INTENTOS - 1:
                    raise
                self.dormir(2 ** intento)
                continue
            ocupado = r.status_code in REINTENTAR or (r.status_code == 403 and _motivo(r) in OCUPADO)
            if not ocupado or intento == INTENTOS - 1:
                return r
            self.dormir(2 ** intento)
        return r

    def token(self) -> str:
        """El permiso de una hora, a partir del duradero (se pide de nuevo un par de minutos antes de que venza)."""
        if self._token and self.reloj() < self._vence:
            return self._token
        r = self._enviar("POST", TOKEN_URL, data={"client_id": self.client_id, "client_secret": self.client_secret,
                                                  "refresh_token": self.refresh_token, "grant_type": "refresh_token"})
        if r.status_code in (400, 401):
            raise SinPermiso(r.status_code, _motivo(r))
        if r.status_code != 200:
            raise ErrorDeDrive(r.status_code, _motivo(r))
        d = r.json()
        self._token = d["access_token"]
        self._vence = self.reloj() + max(60, int(d.get("expires_in") or 3600) - 120)
        return self._token

    def api(self, metodo: str, ruta: str, ok=(200,), headers: dict | None = None, **kw):
        """Un pedido a la API con el permiso. Si Google dice que el permiso de una hora venció (401), se pide otro
        y se prueba una vez más."""
        url = ruta if ruta.startswith("https://") else f"{API}/{ruta}"
        r = None
        for vuelta in range(2):
            r = self._enviar(metodo, url, headers={**(headers or {}), "Authorization": f"Bearer {self.token()}"}, **kw)
            if r.status_code == 401 and vuelta == 0:
                self._token = None
                continue
            break
        if r.status_code not in ok:
            raise ErrorDeDrive(r.status_code, _motivo(r))
        return r

    # ---- carpetas y archivos

    def listar(self, q: str, campos: str = CAMPOS) -> list[dict]:
        """Lo que encuentra la búsqueda, del más viejo al más nuevo (todas las páginas). `campos`: lo que se pide de
        cada archivo (la biblioteca pide también appProperties y modifiedTime)."""
        out: list[dict] = []
        pagina = None
        while True:
            params = {"q": q, "fields": f"nextPageToken,files({campos})", "pageSize": 1000,
                      "spaces": "drive", "orderBy": "createdTime"}
            if pagina:
                params["pageToken"] = pagina
            d = self.api("GET", "files", params=params).json()
            out += d.get("files") or []
            pagina = d.get("nextPageToken")
            if not pagina:
                return out

    def carpeta(self, nombre: str, padre: str = "root") -> tuple[str, bool]:
        """La carpeta con ese nombre adentro de `padre` (la más vieja, si hubiera dos) o una nueva. Devuelve su id
        y si es nueva."""
        hay = self.listar(consulta(nombre, padre, carpeta=True))
        if hay:
            return hay[0]["id"], False
        r = self.api("POST", "files", params={"fields": "id"},
                     json={"name": nombre, "mimeType": CARPETA, "parents": [padre]})
        return r.json()["id"], True

    def compartir_con_link(self, id_: str) -> None:
        """Cualquiera con el link puede ver (y bajar). Lo de adentro hereda el permiso. Sin buscarla en Drive."""
        self.api("POST", f"files/{id_}/permissions", params={"fields": "id"},
                 json={"role": "reader", "type": "anyone", "allowFileDiscovery": False})

    def borrar(self, id_: str) -> None:
        """Borra del todo (sin pasar por la papelera, que ocupa lugar 30 días); una carpeta, con lo de adentro.
        404: ya no estaba."""
        self.api("DELETE", f"files/{id_}", ok=(200, 204, 404))

    # ---- archivos chicos (la biblioteca del Escuadrón: una lección, su índice)

    def leer(self, id_: str, timeout=(10, 60)) -> bytes:
        """Lo que tiene un archivo, entero (solo para los chicos). Si no está, ErrorDeDrive con 404."""
        return self.api("GET", f"files/{id_}", params={"alt": "media"}, timeout=timeout).content

    def crear_archivo(self, nombre: str, padre: str, datos: bytes, tipo: str,
                      propiedades: dict | None = None) -> str:
        """Un archivo chico nuevo con sus datos, en un solo pedido (nunca queda vacío a medias). `propiedades` van en
        appProperties: no se ven al abrirlo y las lee solo la plataforma. Devuelve su id."""
        meta = {"name": nombre, "parents": [padre], "mimeType": tipo}
        if propiedades:
            meta["appProperties"] = propiedades
        cuerpo, contenido = multipart(meta, datos, tipo)
        r = self.api("POST", SUBIDA, params={"uploadType": "multipart", "fields": "id"}, data=cuerpo,
                     headers={"Content-Type": contenido})
        return r.json()["id"]

    def reescribir(self, id_: str, datos: bytes, tipo: str, nombre: str | None = None,
                   propiedades: dict | None = None) -> None:
        """Le cambia los datos a un archivo (y, si se dicen, el nombre y las propiedades), en un solo pedido: el id y
        el link siguen siendo los mismos. Si no está, ErrorDeDrive con 404."""
        meta: dict = {}
        if nombre:
            meta["name"] = nombre
        if propiedades:
            meta["appProperties"] = propiedades
        if not meta:   # solo los datos (el índice): la subida simple
            self.api("PATCH", f"{SUBIDA}/{id_}", params={"uploadType": "media", "fields": "id"}, data=datos,
                     headers={"Content-Type": tipo})
            return
        cuerpo, contenido = multipart(meta, datos, tipo)
        self.api("PATCH", f"{SUBIDA}/{id_}", params={"uploadType": "multipart", "fields": "id"}, data=cuerpo,
                 headers={"Content-Type": contenido})

    def espacio(self, estricto: bool = False) -> dict | None:
        """Cuánto ocupa la casilla (Drive, Gmail y Fotos juntos), de cuánto y de qué cuenta es. None si Google no lo
        dice (con `estricto`, el error: lo usa autorizar_drive.py para probar que el permiso anda)."""
        try:
            d = self.api("GET", "about", params={"fields": "storageQuota(limit,usage),user(emailAddress)"}).json()
        except ErrorDeDrive:
            if estricto:
                raise
            return None
        q = d.get("storageQuota") or {}
        gb = 1024 ** 3
        try:
            return {"usado_gb": round(int(q.get("usage") or 0) / gb, 2),
                    "total_gb": round(int(q["limit"]) / gb, 2) if q.get("limit") else None,
                    "cuenta": (d.get("user") or {}).get("emailAddress")}
        except (TypeError, ValueError):
            return None

    # ---- la subida reanudable

    def _abrir_subida(self, nombre: str, padre: str, tipo: str, total: int) -> str:
        r = self.api("POST", SUBIDA, params={"uploadType": "resumable", "fields": "id,name,size"},
                     json={"name": nombre, "parents": [padre], "mimeType": tipo},
                     headers={"X-Upload-Content-Type": tipo, "X-Upload-Content-Length": str(total)})
        url = r.headers.get("Location")
        if not url:
            raise ErrorDeDrive(r.status_code, "sin direccion de subida")
        return url

    def _tramo(self, url: str, datos: bytes, rango: str):
        """Un tramo (o, sin datos, la pregunta «¿hasta dónde llegó?»). None si se cortó la red."""
        try:
            return self.sesion.request("PUT", url, data=datos, timeout=(15, 300),
                                       headers={"Authorization": f"Bearer {self.token()}", "Content-Range": rango})
        except OSError:
            return None

    def subir(self, ruta: Path, padre: str, nombre: str | None = None, tipo: str = XLSX) -> dict:
        """Sube un archivo en tramos de `tramo` bytes, leyendo de a uno del disco. Si un tramo no llega, pregunta
        hasta dónde llegó y sigue desde ahí (INTENTOS veces sin avanzar, y se rinde). Devuelve lo que dice Drive del
        archivo (id, name, size)."""
        ruta = Path(ruta)
        total = ruta.stat().st_size
        url = self._abrir_subida(nombre or ruta.name, padre, tipo, total)
        enviado, fallas, preguntar = 0, 0, False
        with ruta.open("rb") as f:
            while True:
                if preguntar:
                    r = self._tramo(url, b"", f"bytes */{total}")
                else:
                    f.seek(enviado)
                    datos = f.read(min(self.tramo, total - enviado))
                    rango = f"bytes {enviado}-{enviado + len(datos) - 1}/{total}" if datos else f"bytes */{total}"
                    r = self._tramo(url, datos, rango)
                if r is not None and r.status_code in (200, 201):
                    return r.json()
                if r is not None and r.status_code == 308:
                    llego = siguiente_byte(r.headers.get("Range"))
                    if llego > enviado:
                        fallas = 0
                    elif not preguntar:  # mandó un tramo y Drive no tomó nada
                        fallas += 1
                        if fallas >= INTENTOS:
                            raise ErrorDeDrive(308, "la subida no avanza")
                    enviado, preguntar = llego, False
                    continue
                codigo = r.status_code if r is not None else 0
                if r is not None and codigo not in REINTENTAR and codigo != 401:
                    raise ErrorDeDrive(codigo, _motivo(r))
                fallas += 1
                if fallas >= INTENTOS:
                    raise ErrorDeDrive(codigo, "la subida se corto")
                if codigo == 401:
                    self._token = None
                self.dormir(2 ** (fallas - 1))
                preguntar = True


# --------------------------------------------------------------------------- una semana

def subir_semana(drive: Drive, archivos: list[Path], semana: str, guardar: int = SEMANAS, avisar=print) -> dict:
    """Sube los archivos a «Precios de la competencia/<semana>», con la carpeta abierta a cualquiera con el link.
    Recién con todo subido borra lo que esa carpeta tenía de antes (si se vuelve a correr la misma semana: el link
    de la carpeta sigue siendo el mismo) y las semanas de más (quedan `guardar`). Si algo falla en el medio, saca
    lo que llegó a subir (y la carpeta, si era nueva) y vuelve a lanzar el error: nunca queda una semana a medias.
    """
    if not es_semana(semana):
        raise ValueError("La semana va como AAAA-MM-DD")
    archivos = [Path(a) for a in archivos]
    if not archivos:
        raise ValueError("No hay archivos para subir")
    faltan = [a.name for a in archivos if not a.is_file()]
    if faltan:
        raise FileNotFoundError(f"Faltan {', '.join(faltan)}: no se sube nada")
    malos = prohibidos([a.name for a in archivos])
    if malos:
        raise ValueError(f"{', '.join(malos)}: al Drive van solo los precios de la competencia, nunca nada de "
                         "clientes. No se sube nada.")
    raiz, _ = drive.carpeta(RAIZ)
    id_semana, nueva = drive.carpeta(semana, raiz)
    antes = [] if nueva else drive.listar(consulta(padre=id_semana, carpeta=False))
    subidos: list[dict] = []
    try:
        drive.compartir_con_link(id_semana)
        for ruta in archivos:
            d = drive.subir(ruta, id_semana)
            mb = round(ruta.stat().st_size / 1_048_576, 1)
            subidos.append({"archivo": ruta.name, "id": d["id"], "url": link_descarga(d["id"]), "mb": mb})
            avisar(f"Subido al Drive: {ruta.name} ({mb} MB)")
    except BaseException:
        for x in ([{"id": id_semana}] if nueva else subidos):
            try:
                drive.borrar(x["id"])
            except Exception:  # noqa: BLE001  (lo que importa es el error de la subida)
                pass
        raise
    # Todo subido: lo de antes de esta semana y las semanas de más. Si un borrado falla, la semana nueva ya está.
    no_borrados = 0
    for viejo in antes:
        try:
            drive.borrar(viejo["id"])
        except Exception:  # noqa: BLE001
            no_borrados += 1
    borradas = semanas_a_borrar(drive.listar(consulta(padre=raiz, carpeta=True)), semana, guardar)
    for c in borradas:
        try:
            drive.borrar(c["id"])
        except Exception:  # noqa: BLE001
            no_borrados += 1
    if borradas:
        avisar(f"Borradas del Drive las semanas {', '.join(sorted(c['name'] for c in borradas))} (quedan {guardar})")
    return {"semana": semana, "carpeta_id": id_semana, "carpeta": link_carpeta(id_semana), "archivos": subidos,
            "mb": round(sum(a["mb"] for a in subidos), 1), "reemplazados": len(antes),
            "borradas": sorted(c["name"] for c in borradas), "no_borrados": no_borrados, "semanas": guardar,
            "hasta": hasta_cuando(semana, guardar).isoformat(), "espacio": drive.espacio()}
