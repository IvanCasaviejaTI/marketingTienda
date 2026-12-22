"""El cliente de la API de Core Tienda para la prueba de la mañana. Solo biblioteca estándar.

- Entra una sola vez y corta en el primer 401 del login: nunca reintenta la clave (al quinto error la cuenta se
  bloquea 15 minutos y las rutinas quedarían afuera). Y no solo en este proceso: un login que falló deja una marca en
  la carpeta temporal (sin la clave) y, con la misma cuenta y la misma clave, ni humo.py (en ninguna de sus fases) ni
  salud.py vuelven a intentar por 20 horas (15 minutos si fue un 429).
- Una conexión cortada, un tope de tiempo pasado o Render reiniciando no son una excepción: vuelven como una
  respuesta con status 0 y el motivo («no contestó en 120 s»), para que el paso diga «no anda» con lo que pasó.
- Cada paso tiene su tope (registro.py): con `limite` puesto, ningún pedido espera más de lo que le queda al paso.
- Si la cuenta pide cambiar la clave (403 PASSWORD_CHANGE_REQUIRED o must_change_password), avisa que no es una
  «Cuenta automática» y corta.
- Manda siempre el pase en Authorization (el control anti-CSRF no acepta la cookie para escribir) y lo renueva si
  vence (una vez por pedido).
- Lee el stream SSE de Buscar precios.
- Nunca imprime el pase, la clave ni un mail: `tapar` los saca de cualquier texto de error.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import http.client
import json
import mimetypes
import os
import re
import socket
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field

AGENTE = "escuadron-lechuza-prueba-de-punta-a-punta"

_MAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_JWT = re.compile(r"eyJ[\w-]{8,}\.[\w-]{8,}\.[\w-]{8,}")
_BEARER = re.compile(r"(?i)bearer\s+[\w.\-]+")
_CLAVE_EN_JSON = re.compile(r'(?i)("(?:password|clave|refresh_token|access_token)"\s*:\s*")[^"]*(")')


def tapar(texto, secretos: tuple[str, ...] = ()) -> str:
    """El texto sin pases, claves ni mails (para el informe y el panel, que ven más personas). Pura."""
    t = str(texto or "")
    for s in secretos:
        if s and len(s) >= 4:
            t = t.replace(s, "«secreto»")
    t = _CLAVE_EN_JSON.sub(r"\1«secreto»\2", t)
    t = _JWT.sub("«pase»", t)
    t = _BEARER.sub("Bearer «pase»", t)
    t = _MAIL.sub("«mail»", t)
    return t


class SinCuenta(Exception):
    """No están las variables de la cuenta de pruebas."""


class EntradaFallida(Exception):
    """El login no anduvo: se corta todo sin reintentar (para no bloquear la cuenta)."""


class CuentaNoAutomatica(Exception):
    """La cuenta pide cambiar la clave: no la crearon como «Cuenta automática»."""


# Lo que puede pasar con la red en vez de una respuesta: se vuelve una respuesta con status 0.
ERRORES_DE_RED = (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError, http.client.HTTPException,
                  OSError)
# Cuántas horas no se vuelve a intentar entrar con la misma cuenta y clave después de un login que falló.
NO_REINTENTAR_H = {401: 20, 403: 20, 429: 0.25}


def que_paso_con_la_red(e: BaseException, timeout: float) -> str:
    """El motivo en palabras de un error de red (sin datos de la cuenta). Pura."""
    texto = str(getattr(e, "reason", "") or e)
    if isinstance(e, (socket.timeout, TimeoutError)) or "timed out" in texto.lower():
        return f"no contestó en {timeout:.0f} s"
    if isinstance(e, (ConnectionError, http.client.HTTPException)) or "reset" in texto.lower():
        return f"se cortó la conexión ({type(e).__name__})"
    return f"no se pudo conectar ({type(e).__name__}: {texto[:120]})"


@dataclass
class Respuesta:
    status: int
    datos: object = None
    crudo: bytes = b""
    headers: dict = field(default_factory=dict)
    ms: int = 0
    # Con status 0: qué pasó con la red («no contestó en 120 s», «se cortó la conexión»).
    error_de_red: str | None = None

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    def que_paso(self) -> str:
        """Lo que pasó, para el error: «no contestó en 120 s» o «502: …»."""
        if self.status == 0:
            return self.error_de_red or "no contestó"
        return f"{self.status}: {self.detalle()[:300]}"

    def detalle(self) -> str:
        if self.status == 0:
            return self.error_de_red or "no contestó"
        if isinstance(self.datos, dict) and "detail" in self.datos:
            d = self.datos["detail"]
            return d if isinstance(d, str) else json.dumps(d, ensure_ascii=False)[:400]
        return (self.crudo[:300].decode("utf-8", "replace") if self.crudo else "")


def multipart(campos: dict[str, str] | None = None,
              archivos: list[tuple[str, str, bytes, str | None]] | None = None) -> tuple[bytes, str]:
    """El cuerpo multipart/form-data: `archivos` = [(campo, nombre, bytes, tipo)]. Pura."""
    limite = f"----escuadron{uuid.uuid4().hex}"
    partes: list[bytes] = []
    for nombre, valor in (campos or {}).items():
        partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n'.encode())
        partes.append(str(valor).encode("utf-8") + b"\r\n")
    for campo, archivo, datos, tipo in archivos or []:
        tipo = tipo or mimetypes.guess_type(archivo)[0] or "application/octet-stream"
        nombre_seguro = archivo.replace('"', "").replace("\r", "").replace("\n", "")
        partes.append((f'--{limite}\r\nContent-Disposition: form-data; name="{campo}"; filename="{nombre_seguro}"\r\n'
                       f"Content-Type: {tipo}\r\n\r\n").encode("utf-8"))
        partes.append(datos + b"\r\n")
    partes.append(f"--{limite}--\r\n".encode())
    return b"".join(partes), f"multipart/form-data; boundary={limite}"


def eventos_sse(lineas) -> list[dict]:
    """Los eventos `data: {json}` de un stream SSE (los comentarios «: keep-alive» se ignoran). Pura."""
    out = []
    for linea in lineas:
        linea = linea.strip()
        if linea.startswith("data:"):
            try:
                out.append(json.loads(linea[5:].strip()))
            except ValueError:
                continue
    return out


class Plataforma:
    def __init__(self, api: str, email: str | None, clave: str | None, timeout: int = 90):
        self.api = api.rstrip("/")
        self.base = self.api[: -len("/api/v1")] if self.api.endswith("/api/v1") else self.api
        self.email = email or ""
        self.clave = clave or ""
        self.timeout = timeout
        self.pase: str | None = None
        self.renovacion: str | None = None
        self.yo: dict | None = None
        # El tope del paso en curso (time.monotonic()): lo pone humo.py antes de cada paso.
        self.limite: float | None = None
        # Dónde queda la marca de un login que falló (la carpeta temporal; las pruebas usan otra).
        self.marcas = os.environ.get("ESCUADRON_MARCAS_DIR") or tempfile.gettempdir()

    # ------------------------------------------------------------------ lo de abajo

    def secretos(self) -> tuple[str, ...]:
        return tuple(s for s in (self.clave, self.pase, self.renovacion, self.email) if s)

    def _url(self, ruta: str, params: dict | None = None) -> str:
        url = ruta if ruta.startswith("http") else self.api + ruta
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        return url

    def queda(self) -> float | None:
        """Los segundos que le quedan al paso en curso (None si no hay tope)."""
        return None if self.limite is None else self.limite - time.monotonic()

    def _tope(self, timeout: float) -> float:
        queda = self.queda()
        return timeout if queda is None else max(1.0, min(timeout, queda))

    def _hacer(self, metodo: str, url: str, cuerpo: bytes | None, tipo: str | None, timeout: int,
               con_pase: bool = True) -> Respuesta:
        queda = self.queda()
        if queda is not None and queda <= 0:
            return Respuesta(status=0, error_de_red="no se pidió: el paso ya pasó su tope de tiempo")
        timeout = self._tope(timeout)
        req = urllib.request.Request(url, data=cuerpo, method=metodo)
        req.add_header("User-Agent", AGENTE)
        req.add_header("Accept", "application/json, */*")
        if tipo:
            req.add_header("Content-Type", tipo)
        if con_pase and self.pase:
            req.add_header("Authorization", f"Bearer {self.pase}")
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                crudo = r.read()
                status, headers = r.status, dict(r.headers)
        except urllib.error.HTTPError as e:
            try:
                crudo = e.read()
            except ERRORES_DE_RED:
                crudo = b""
            status, headers = e.code, dict(e.headers or {})
        except ERRORES_DE_RED as e:
            return Respuesta(status=0, ms=round((time.monotonic() - t0) * 1000),
                             error_de_red=que_paso_con_la_red(e, timeout))
        ms = round((time.monotonic() - t0) * 1000)
        datos = None
        if crudo and "json" in (headers.get("Content-Type") or headers.get("content-type") or ""):
            try:
                datos = json.loads(crudo)
            except ValueError:
                datos = None
        return Respuesta(status=status, datos=datos, crudo=crudo, headers=headers, ms=ms)

    # ------------------------------------------------------------------ entrar

    # ------------------------------------------------------------------ la marca de un login que falló

    def _marca(self) -> str:
        # Solo un resumen corto de la cuenta y la clave: ni la una ni la otra quedan escritas.
        huella = hashlib.sha256("\0".join((self.api, self.email, self.clave)).encode()).hexdigest()[:12]
        return os.path.join(self.marcas, f"escuadron-entrada-{huella}.json")

    def ya_fallo(self, ahora: dt.datetime | None = None) -> str | None:
        """Si con esta misma cuenta y clave el login ya falló hace poco: el motivo (y no se intenta de nuevo)."""
        try:
            with open(self._marca(), encoding="utf-8") as f:
                marca = json.load(f)
            cuando = dt.datetime.fromisoformat(marca["cuando"])
        except (OSError, ValueError, KeyError, TypeError):
            return None
        ahora = ahora or dt.datetime.now(dt.timezone.utc)
        horas = NO_REINTENTAR_H.get(int(marca.get("status") or 0), 20)
        if ahora - cuando > dt.timedelta(hours=horas):
            return None
        hora = cuando.astimezone(dt.timezone(dt.timedelta(hours=-3)))
        return (f"el login ya falló a las {hora:%H:%M} ({marca.get('status')}) con esta misma cuenta y clave: no se "
                "vuelve a intentar todavía (al quinto error la cuenta se bloquea)")

    def _anotar_falla(self, status: int) -> None:
        try:
            with open(self._marca(), "w", encoding="utf-8") as f:
                json.dump({"cuando": dt.datetime.now(dt.timezone.utc).isoformat(), "status": status}, f)
        except OSError:
            pass

    def _borrar_marca(self) -> None:
        try:
            os.remove(self._marca())
        except OSError:
            pass

    def entrar(self) -> dict:
        """Entra UNA vez. 401, 403 o 429 → EntradaFallida, y no se reintenta (tampoco desde otra fase ni desde
        salud.py) hasta que pase el tiempo de la marca o cambie la clave."""
        if not (self.email and self.clave):
            raise SinCuenta("Faltan ESCUADRON_PRUEBAS_EMAIL y ESCUADRON_PRUEBAS_CLAVE")
        motivo = self.ya_fallo()
        if motivo:
            raise EntradaFallida(motivo[0].upper() + motivo[1:] + ".")
        cuerpo = json.dumps({"email": self.email, "password": self.clave}).encode()
        r = self._hacer("POST", self._url("/auth/login"), cuerpo, "application/json", self.timeout, con_pase=False)
        if r.status in (401, 403, 429):
            self._anotar_falla(r.status)
        if r.status in (401, 403, 429) or not r.ok or not isinstance(r.datos, dict):
            raise EntradaFallida("El login contestó " + tapar(r.que_paso(), self.secretos()))
        self._borrar_marca()
        self.pase = r.datos.get("access_token")
        self.renovacion = r.datos.get("refresh_token")
        me = self._hacer("GET", self._url("/auth/me"), None, None, self.timeout)
        if not me.ok or not isinstance(me.datos, dict):
            raise EntradaFallida(f"/auth/me contestó {me.que_paso()}")
        self.yo = me.datos
        if self.yo.get("must_change_password"):
            raise CuentaNoAutomatica("La cuenta pide cambiar la contraseña: hay que crearla como «Cuenta automática».")
        return self.yo

    def renovar(self) -> bool:
        if not self.renovacion:
            return False
        cuerpo = json.dumps({"refresh_token": self.renovacion}).encode()
        r = self._hacer("POST", self._url("/auth/refresh"), cuerpo, "application/json", self.timeout, con_pase=False)
        if r.ok and isinstance(r.datos, dict) and r.datos.get("access_token"):
            self.pase = r.datos["access_token"]
            self.renovacion = r.datos.get("refresh_token") or self.renovacion
            return True
        return False

    # ------------------------------------------------------------------ pedir

    def pedir(self, metodo: str, ruta: str, *, json_=None, form: dict | None = None,
              archivos: list[tuple[str, str, bytes, str | None]] | None = None, params: dict | None = None,
              timeout: int | None = None) -> Respuesta:
        cuerpo, tipo = None, None
        if archivos or form is not None and metodo != "GET":
            cuerpo, tipo = multipart(form, archivos)
        elif json_ is not None:
            cuerpo, tipo = json.dumps(json_, ensure_ascii=False).encode("utf-8"), "application/json"
        url = self._url(ruta, params)
        r = self._hacer(metodo, url, cuerpo, tipo, timeout or self.timeout)
        if r.status == 401 and self.renovar():
            r = self._hacer(metodo, url, cuerpo, tipo, timeout or self.timeout)
        if r.status == 403 and "PASSWORD_CHANGE_REQUIRED" in r.detalle():
            raise CuentaNoAutomatica("La plataforma pide cambiar la contraseña de la cuenta de pruebas "
                                     "(no es «Cuenta automática» o pasaron 60 días).")
        return r

    def get(self, ruta: str, **kw) -> Respuesta:
        return self.pedir("GET", ruta, **kw)

    def post(self, ruta: str, **kw) -> Respuesta:
        return self.pedir("POST", ruta, **kw)

    def delete(self, ruta: str, **kw) -> Respuesta:
        return self.pedir("DELETE", ruta, **kw)

    def health(self, timeout: int = 30) -> Respuesta:
        return self._hacer("GET", self.base + "/health", None, None, timeout, con_pase=False)

    def stream(self, ruta: str, params: dict, timeout: int = 150) -> tuple[list[dict], int, int, str | None]:
        """Un GET con SSE: los eventos (los que llegaron, aunque se corte), el status (0 si se cortó la red o pasó el
        tope), los ms hasta el final y qué pasó con la red."""
        queda = self.queda()
        if queda is not None and queda <= 0:
            return [], 0, 0, "no se pidió: el paso ya pasó su tope de tiempo"
        timeout = self._tope(timeout)
        req = urllib.request.Request(self._url(ruta, params), method="GET")
        req.add_header("User-Agent", AGENTE)
        req.add_header("Accept", "text/event-stream")
        if self.pase:
            req.add_header("Authorization", f"Bearer {self.pase}")
        t0 = time.monotonic()
        lineas: list[str] = []
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                status = r.status
                for crudo in r:
                    lineas.append(crudo.decode("utf-8", "replace"))
                    if '"done"' in lineas[-1]:
                        break
                    if time.monotonic() - t0 > timeout:
                        raise socket.timeout("timed out")
        except urllib.error.HTTPError as e:
            return [], e.code, round((time.monotonic() - t0) * 1000), None
        except ERRORES_DE_RED as e:
            return eventos_sse(lineas), 0, round((time.monotonic() - t0) * 1000), que_paso_con_la_red(e, timeout)
        return eventos_sse(lineas), status, round((time.monotonic() - t0) * 1000), None
