"""Los mails que manda la plataforma: el de recuperar la contraseña, los
avisos (app/services/avisos_por_mail.py) y, desde el 21/12/2026, los del
Escuadrón Lechuza (`enviar_mail`, por POST /escuadron/correo/enviar).

Dos formas de mandarlos, según lo que esté configurado:

- **SMTP** (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`,
  `SMTP_SEGURIDAD`). Desde el 21/12/2026, Gmail (smtp.gmail.com, 587 con
  "starttls", y una contraseña de aplicación de la cuenta). Sirve también una
  casilla de Zoho Mail o Azure Communication Services Email (docs/AZURE.md,
  "Mails"). El servicio de Render es de un plan pago, que deja salir SMTP (el
  15/11/2026 se colgaba porque el plan era el gratis; ya no lo es).
- **SendGrid** (`SENDGRID_API_KEY`), lo que se usaba antes.

`EMAIL_PROVIDER` fuerza uno ("smtp" o "sendgrid"); vacío, se usa SMTP si hay
`SMTP_HOST`, y si no SendGrid. Sin ninguno, no hay mails: la
pantalla de "Olvidé mi contraseña" lo dice y hay que pedirle a quien
administra que genere una contraseña nueva.

Resend (su API web) se usó hasta el 21/12/2026, cuando venció el dominio del
remitente (tenovastudio.com), y el 30/12/2026 se sacó del todo (Ivan: «Que lo
apague ahora. Si ya no lo usamos»): `EMAIL_PROVIDER=resend` ya no manda nada.

La dirección del remitente es siempre la configurada (`EMAIL_FROM`, o la
casilla de `SMTP_USER` si EMAIL_FROM no se configuró: `remitente`). Quien
pide un mail (el Escuadrón) elige solo el nombre que se ve.

Desde el 22/12/2026 el correo del Escuadrón va todo por Gmail (Ivan: «¿no
podemos hacer todo por Gmail? Prescindir de Resend»): Gmail manda (SMTP, acá)
y recibe. Los mails del Escuadrón salen sin «responder a», así las
respuestas llegan a la misma casilla, y la plataforma
la lee por IMAP con la misma cuenta y la misma contraseña de aplicación
(`casilla_del_escuadron`; app/services/correo_gmail.py).
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import html as _html
import re
import smtplib
import ssl
import uuid
from dataclasses import dataclass
from email.headerregistry import Address
from email.message import EmailMessage
from email.utils import formatdate

import httpx

from app.core.config import settings

_FROM_EMAIL_RE = re.compile(r"<(.+?)>")

NOMBRE_DE_LA_PLATAFORMA = "Core Tienda"
ASUNTO_RECUPERACION = "Recuperá tu contraseña de Core Tienda"


def proveedor() -> str | None:
    """Con qué se mandan los mails: "smtp", "sendgrid" o None si no hay nada configurado (o se pidió uno que no
    tiene sus datos, o uno que ya no está, como "resend")."""
    pedido = (settings.EMAIL_PROVIDER or "").strip().lower()
    hay_smtp = bool(settings.SMTP_HOST.strip())
    hay_sendgrid = bool(settings.SENDGRID_API_KEY.strip())
    if pedido == "smtp":
        return "smtp" if hay_smtp else None
    if pedido == "sendgrid":
        return "sendgrid" if hay_sendgrid else None
    if pedido:
        return None
    if hay_smtp:
        return "smtp"
    if hay_sendgrid:
        return "sendgrid"
    return None


def email_configurado() -> bool:
    return proveedor() is not None


def _from_email() -> str:
    """EMAIL_FROM admite 'Nombre <email>' o el email solo. SendGrid quiere el
    email separado del nombre."""
    match = _FROM_EMAIL_RE.search(settings.EMAIL_FROM)
    return match.group(1) if match else settings.EMAIL_FROM


_REMITENTE_DE_EJEMPLO = "onboarding@example.com"


def remitente() -> str:
    """Quién manda el mail. Si EMAIL_FROM no se configuró y se entra al SMTP
    con una casilla, sale de esa casilla: Zoho, Microsoft 365 y la mayoría de
    los SMTP rechazan un remitente distinto de la cuenta con la que se entra."""
    configurado = (settings.EMAIL_FROM or "").strip()
    usuario = (settings.SMTP_USER or "").strip()
    if (not configurado or _REMITENTE_DE_EJEMPLO in configurado) and "@" in usuario:
        return f"{NOMBRE_DE_LA_PLATAFORMA} <{usuario}>"
    return configurado


def casilla_del_escuadron() -> str:
    """La casilla de Gmail del Escuadrón: la cuenta con la que se entra al SMTP (SMTP_USER), en minúsculas. Con la
    misma cuenta y la misma contraseña de aplicación se la lee por IMAP (app/services/correo_gmail.py). Vacía si
    no está configurada."""
    return (settings.SMTP_USER or "").strip().lower()


def remitente_con_nombre(nombre: str) -> str:
    """La misma casilla, con el nombre de quien escribe: «Sofía y Valentina ·
    Core Tienda <...>» (el informe de Clientes VIP)."""
    actual = remitente()
    match = _FROM_EMAIL_RE.search(actual)
    direccion = match.group(1) if match else actual
    return f"{nombre} · {NOMBRE_DE_LA_PLATAFORMA} <{direccion}>"


def armar_mensaje(to: str, subject: str, html: str, plain: str) -> EmailMessage:
    """El mail con las dos versiones: texto para los clientes que no muestran
    HTML y HTML para el resto.

    Son mails automáticos (los avisos de la campanita, el resumen de precios,
    «Recuperá tu contraseña») y salen de la casilla del Escuadrón, que desde el
    22/12/2026 las rutinas leen: van marcados como automáticos (Auto-Submitted,
    RFC 3834, y X-Auto-Response-Suppress, el de Exchange) para que el «Fuera de
    la oficina» de quien los recibe no conteste (la revisión del 22/12/2026)."""
    msg = EmailMessage()
    msg["From"] = remitente()
    msg["To"] = to
    msg["Subject"] = subject
    msg["Auto-Submitted"] = "auto-generated"
    msg["X-Auto-Response-Suppress"] = "OOF, AutoReply"
    msg.set_content(plain)
    msg.add_alternative(html, subtype="html")
    return msg


def _enviar_por_smtp(msg: EmailMessage, timeout: float = 15) -> None:
    seguridad = (settings.SMTP_SEGURIDAD or "starttls").strip().lower()
    puerto = settings.SMTP_PORT
    if seguridad == "ssl":
        servidor: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.SMTP_HOST, puerto, timeout=timeout, context=ssl.create_default_context(),
        )
    else:
        servidor = smtplib.SMTP(settings.SMTP_HOST, puerto, timeout=timeout)
    with servidor:
        if seguridad == "starttls":
            servidor.starttls(context=ssl.create_default_context())
        if settings.SMTP_USER:
            servidor.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        servidor.send_message(msg)


async def _enviar_por_sendgrid(to: str, subject: str, html: str, plain: str) -> None:
    payload = {
        "personalizations": [{"to": [{"email": to}]}],
        "from": {"email": _from_email(), "name": NOMBRE_DE_LA_PLATAFORMA},
        "subject": subject,
        "content": [
            {"type": "text/plain", "value": plain},
            {"type": "text/html", "value": html},
        ],
    }
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(
            "https://api.sendgrid.com/v3/mail/send",
            json=payload,
            headers={"Authorization": f"Bearer {settings.SENDGRID_API_KEY}"},
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"SendGrid error {resp.status_code}: {resp.text}")


async def send_email(to: str, subject: str, html: str, plain: str) -> None:
    cual = proveedor()
    if cual == "smtp":
        # smtplib bloquea: va en un hilo para no frenar al resto del backend.
        await asyncio.to_thread(_enviar_por_smtp, armar_mensaje(to, subject, html, plain))
    elif cual == "sendgrid":
        await _enviar_por_sendgrid(to, subject, html, plain)
    else:
        raise RuntimeError("No hay un servicio de mail configurado")


# ---------------------------------------------------------------------------
# Un mail cualquiera, ya armado (21/12/2026): el «buzón de salida» del Escuadrón
# ---------------------------------------------------------------------------
# El dominio de envío del Escuadrón venció y su nube no llega a smtp.gmail.com (solo sale HTTPS), pero sí a la API:
# las rutinas le pasan el mail ya armado a POST /escuadron/correo/enviar y sale con el proveedor de la plataforma.

SIN_PROVEEDOR = "No hay un servicio de mail configurado"
# Lo que se puede adjuntar: lo mismo que el script del Escuadrón (el Excel de precios y de campañas, la presentación
# de GDU, un PDF). Gmail corta los mails de más de 25 MB: entre todos los adjuntos, 24 (unos 33 MB en base64).
ADJUNTOS_PERMITIDOS = {
    ".xlsx": ("application", "vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ".csv": ("text", "csv"),
    ".pdf": ("application", "pdf"),
    ".pptx": ("application", "vnd.openxmlformats-officedocument.presentationml.presentation"),
}
TOPE_ADJUNTOS_BYTES = 24 * 1_000_000
# Entre «para» y «cc», Ivan incluido: lo que de verdad usan las rutinas. Gmail cuenta los destinatarios del día y,
# si se pasa, deja la casilla sin mandar hasta 24 horas (también la contraseña y los avisos): un hilo con 39 en copia
# no sale (revisión del 21/12/2026). El tope del día está en la ruta (ESCUADRON_CORREO_TOPE_DIARIO).
MAX_DESTINATARIOS = 15
MAX_RESPONDER_A = 5
MAX_ASUNTO = 300
MAX_TEXTO_BYTES = 200 * 1024
MAX_HTML_BYTES = 1_000_000
MAX_NOMBRE = 120
MAX_NOMBRE_ADJUNTO = 200
MAX_CABECERA = 8_000
# Cada id de las cabeceras del hilo va entero en un renglón, y SMTP corta los renglones en 998 caracteres.
MAX_ID_DEL_HILO = 900
# Las únicas cabeceras que se aceptan: las del hilo, para que la respuesta quede en la misma conversación.
CABECERAS_DEL_HILO = {"in-reply-to": "In-Reply-To", "references": "References"}
_ASCII_VISIBLE = re.compile(r"[\x21-\x7e]+")

_DIRECCION_SIMPLE = re.compile(r"[^@\s<>,;\"'()\[\]\\\x00-\x1f\x7f]+@[^@\s<>,;\"'()\[\]\\\x00-\x1f\x7f]+"
                               r"\.[^@\s<>,;\"'()\[\]\\\x00-\x1f\x7f]+")
_CONTROL = re.compile(r"[\x00-\x08\x0a-\x1f\x7f]")  # todo carácter de control menos el tabulador
_NO_VA_EN_EL_NOMBRE = re.compile(r"[\x00-\x1f\x7f<>@\"\\]")
_NOMBRE_DE_ARCHIVO_MALO = re.compile(r"[\x00-\x1f\x7f/\\]")
_ID_CORTO = re.compile(r"[A-Za-z0-9-]{1,80}")
_MESSAGE_ID_PROPIO = re.compile(r"<([A-Za-z0-9-]{1,80})@[^<>\s]+>")


class MailInvalido(ValueError):
    """El mail pedido no se puede mandar así (una dirección, el asunto, una cabecera, un adjunto). El texto dice
    por qué, sin direcciones de nadie."""


class AdjuntosMuyPesados(MailInvalido):
    """Entre todos los adjuntos pasan TOPE_ADJUNTOS_BYTES."""


@dataclass(frozen=True)
class Adjunto:
    nombre: str
    contenido: bytes


def _direcciones(valores, que: str) -> list[str]:
    """Las direcciones limpias, sin repetir (sin importar mayúsculas). Corta si alguna no es simple."""
    salida, vistas = [], set()
    for v in valores or []:
        d = str(v or "").strip()
        if len(d) > 254 or not _DIRECCION_SIMPLE.fullmatch(d):
            raise MailInvalido(f"Una dirección de «{que}» no es una dirección simple (nombre@dominio).")
        if d.lower() not in vistas:
            vistas.add(d.lower())
            salida.append(d)
    return salida


def _nombre_visible(nombre: str | None) -> str | None:
    nombre = (nombre or "").strip()
    if not nombre:
        return None
    if len(nombre) > MAX_NOMBRE or _NO_VA_EN_EL_NOMBRE.search(nombre):
        raise MailInvalido(f"El nombre del remitente no puede tener más de {MAX_NOMBRE} caracteres ni "
                           "«<», «>», «@», comillas o saltos de línea.")
    return nombre


def _cabeceras_del_hilo(cabeceras: dict | None) -> dict[str, str]:
    salida = {}
    for clave, valor in (cabeceras or {}).items():
        nombre = CABECERAS_DEL_HILO.get(str(clave).strip().lower())
        if nombre is None:
            raise MailInvalido("Solo se aceptan las cabeceras In-Reply-To y References.")
        partes = str(valor or "").split()
        valor = " ".join(partes)
        # Un Message-ID es ASCII (RFC 5322): así se dobla entre un id y otro, sin palabras codificadas
        # (_CabeceraDelHilo). Lo demás no se manda.
        if (_CONTROL.search(valor) or len(valor) > MAX_CABECERA
                or not all(_ASCII_VISIBLE.fullmatch(p) and len(p) <= MAX_ID_DEL_HILO for p in partes)):
            raise MailInvalido(f"La cabecera {nombre} no sirve: van ids en ASCII, de hasta {MAX_ID_DEL_HILO} "
                               f"caracteres cada uno y {MAX_CABECERA} entre todos, sin caracteres de control.")
        if valor:
            salida[nombre] = valor
    return salida


class _CabeceraDelHilo(str):
    """In-Reply-To o References ya lista para el mail: ids «<…>» separados por un espacio.

    Con la política por defecto, esas cabeceras son texto libre y un id de más de 77 caracteres (los de Outlook/M365
    y los de Amazon SES: «<0100019b…@email.amazonses.com>») salía como palabra codificada
    («=?utf-8?q?=3C…=3E?=»). Python la vuelve a leer bien, pero Gmail, Outlook, Apple Mail y Thunderbird buscan el
    «<…>» literal y la respuesta quedaba en una conversación aparte (revisión del 21/12/2026). Esta se dobla solo
    en los espacios entre un id y otro (RFC 5322, 3.6.4), sin codificar nada: un id largo queda entero en su
    renglón. Va ya validada (_cabeceras_del_hilo: ASCII, sin controles, cada id hasta MAX_ID_DEL_HILO).

    EmailMessage la guarda tal cual porque tiene `name` (policy.header_store_parse) y, al armar el mail, usa su
    `fold` (policy._fold)."""

    name: str

    def __new__(cls, nombre: str, valor: str) -> "_CabeceraDelHilo":
        cabecera = super().__new__(cls, valor)
        cabecera.name = nombre
        return cabecera

    def fold(self, *, policy) -> str:
        tope = policy.max_line_length or 998
        partes = self.split()
        renglones = [f"{self.name}: {partes[0]}" if partes else f"{self.name}:"]
        for parte in partes[1:]:
            if len(renglones[-1]) + 1 + len(parte) > tope:
                renglones.append(" " + parte)
            else:
                renglones[-1] += " " + parte
        return policy.linesep.join(renglones) + policy.linesep


def _adjuntos_validos(adjuntos: list[Adjunto] | None) -> list[Adjunto]:
    total = 0
    for a in adjuntos or []:
        nombre = (a.nombre or "").strip()
        extension = ("." + nombre.rsplit(".", 1)[-1].lower()) if "." in nombre else ""
        if (not nombre or len(nombre) > MAX_NOMBRE_ADJUNTO or _NOMBRE_DE_ARCHIVO_MALO.search(nombre)
                or extension not in ADJUNTOS_PERMITIDOS):
            raise MailInvalido(f"No se adjunta «{nombre[:80]}»: solo {', '.join(sorted(ADJUNTOS_PERMITIDOS))}, "
                               f"con un nombre de hasta {MAX_NOMBRE_ADJUNTO} caracteres y sin carpetas.")
        total += len(a.contenido)
    if total > TOPE_ADJUNTOS_BYTES:
        raise AdjuntosMuyPesados(f"Los adjuntos pesan {total / 1e6:.1f} MB entre todos: el tope es "
                                 f"{TOPE_ADJUNTOS_BYTES // 1_000_000} MB (Gmail corta en 25).")
    return [Adjunto((a.nombre or "").strip(), a.contenido) for a in adjuntos or []]


def _direccion_del_remitente() -> str:
    actual = remitente()
    match = _FROM_EMAIL_RE.search(actual)
    direccion = (match.group(1) if match else actual).strip()
    if not _DIRECCION_SIMPLE.fullmatch(direccion):
        raise RuntimeError("No hay una dirección de remitente configurada (EMAIL_FROM o la casilla de SMTP_USER)")
    return direccion


def id_para_el_archivo(id_: str | None) -> str:
    """El id del mail como lo guarda el archivo del Escuadrón (letras, números y guiones; ver correo.py,
    guardar_copia): uno corto, tal cual; de un Message-ID propio («<uuid@dominio>»), el uuid; de otro, un resumen.
    Pura."""
    id_ = (id_ or "").strip()
    if _ID_CORTO.fullmatch(id_):
        return id_
    propio = _MESSAGE_ID_PROPIO.fullmatch(id_)
    if propio:
        return propio.group(1)
    return hashlib.sha256(id_.encode("utf-8")).hexdigest()[:40] if id_ else ""


@dataclass(frozen=True)
class _Mail:
    de: Address
    para: list[str]
    cc: list[str]
    asunto: str
    texto: str
    html: str | None
    responder_a: list[str]
    cabeceras: dict[str, str]
    adjuntos: list[Adjunto]
    imagenes: tuple = ()


# Las imágenes adentro del mail (31/12/2026; app/services/imagenes_del_correo.py): solo estas, y con estos topes.
SUBTIPOS_DE_IMAGEN = {"png", "jpeg", "gif"}
MAX_IMAGENES_EN_LINEA = 8
TOPE_IMAGENES_BYTES = 6 * 1_000_000
_CID = re.compile(r"[A-Za-z0-9._-]{1,120}@[A-Za-z0-9.-]{1,120}")


def _imagenes_validas(imagenes, html: str | None) -> tuple:
    """Las imágenes que van adentro del mail, ya armadas (imagenes_del_correo.ImagenEnLinea): solo con HTML, hasta
    MAX_IMAGENES_EN_LINEA y TOPE_IMAGENES_BYTES entre todas, PNG, JPG o GIF, con un Content-ID simple que el HTML
    nombra («cid:…»)."""
    imagenes = tuple(imagenes or ())
    if not imagenes:
        return ()
    if not html:
        raise MailInvalido("Las imágenes adentro del mail van solo con HTML.")
    if len(imagenes) > MAX_IMAGENES_EN_LINEA:
        raise MailInvalido(f"Van hasta {MAX_IMAGENES_EN_LINEA} imágenes adentro del mail.")
    if sum(len(i.contenido) for i in imagenes) > TOPE_IMAGENES_BYTES:
        raise MailInvalido(f"Las imágenes adentro del mail pasan los {TOPE_IMAGENES_BYTES // 1_000_000} MB.")
    for i in imagenes:
        if (i.subtipo not in SUBTIPOS_DE_IMAGEN or not _CID.fullmatch(i.cid) or f"cid:{i.cid}" not in html
                or not i.contenido or not i.nombre or _NOMBRE_DE_ARCHIVO_MALO.search(i.nombre)):
            raise MailInvalido("Una imagen adentro del mail no sirve así (PNG, JPG o GIF, nombrada en el HTML).")
    return imagenes


def _armar_mail_general(m: _Mail, message_id: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = m.de
    msg["To"] = ", ".join(m.para)
    if m.cc:
        msg["Cc"] = ", ".join(m.cc)
    if m.responder_a:
        msg["Reply-To"] = ", ".join(m.responder_a)
    msg["Subject"] = m.asunto
    msg["Date"] = formatdate(usegmt=True)
    msg["Message-ID"] = message_id
    for nombre, valor in m.cabeceras.items():
        msg[nombre] = _CabeceraDelHilo(nombre, valor)
    msg.set_content(m.texto)
    if m.html:
        msg.add_alternative(m.html, subtype="html")
        # Las imágenes van con el HTML (multipart/related): Outlook de escritorio muestra lo que viene adentro del
        # mail sin pedir permiso, y las de afuera las bloquea (Ivan, 31/12/2026).
        parte_html = msg.get_payload()[1]
        for i in m.imagenes:
            parte_html.add_related(i.contenido, maintype="image", subtype=i.subtipo, cid=f"<{i.cid}>",
                                   disposition="inline", filename=i.nombre)
    for a in m.adjuntos:
        tipo, subtipo = ADJUNTOS_PERMITIDOS["." + a.nombre.rsplit(".", 1)[-1].lower()]
        msg.add_attachment(a.contenido, maintype=tipo, subtype=subtipo, filename=a.nombre)
    return msg


async def _general_por_sendgrid(m: _Mail) -> str:
    personalizacion: dict = {"to": [{"email": d} for d in m.para]}
    if m.cc:
        personalizacion["cc"] = [{"email": d} for d in m.cc]
    contenido = [{"type": "text/plain", "value": m.texto}]
    if m.html:
        contenido.append({"type": "text/html", "value": m.html})
    payload: dict = {
        "personalizations": [personalizacion],
        "from": {"email": m.de.addr_spec, "name": m.de.display_name or NOMBRE_DE_LA_PLATAFORMA},
        "subject": m.asunto,
        "content": contenido,
    }
    if m.responder_a:
        payload["reply_to_list"] = [{"email": d} for d in m.responder_a]
    if m.cabeceras:
        payload["headers"] = m.cabeceras
    if m.adjuntos or m.imagenes:
        payload["attachments"] = [
            {"content": base64.b64encode(a.contenido).decode(), "filename": a.nombre, "disposition": "attachment",
             "type": "/".join(ADJUNTOS_PERMITIDOS["." + a.nombre.rsplit(".", 1)[-1].lower()])}
            for a in m.adjuntos] + [
            {"content": base64.b64encode(i.contenido).decode(), "filename": i.nombre, "disposition": "inline",
             "type": f"image/{i.subtipo}", "content_id": i.cid}
            for i in m.imagenes]
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://api.sendgrid.com/v3/mail/send",
            json=payload,
            headers={"Authorization": f"Bearer {settings.SENDGRID_API_KEY}"},
        )
    if resp.status_code >= 400:
        raise RuntimeError(f"SendGrid error {resp.status_code}: {resp.text[:300]}")
    return str((getattr(resp, "headers", None) or {}).get("X-Message-Id") or "")


async def enviar_mail(para: list[str], asunto: str, texto: str, html: str | None = None, *,
                      nombre: str | None = None, cc: list[str] | None = None, reply_to: list[str] | None = None,
                      cabeceras: dict[str, str] | None = None, adjuntos: list[Adjunto] | None = None,
                      imagenes: list | None = None) -> str:
    """Manda un mail ya armado con el proveedor configurado y devuelve su id: el Message-ID que se le puso (SMTP:
    «<uuid@dominio del remitente>») o el de SendGrid.

    Sale SIEMPRE de la dirección configurada (`remitente`): de quien pide, solo `nombre`, el nombre que se ve
    («Clara · Escuadrón Lechuza»). `cabeceras`: solo In-Reply-To y References. `adjuntos`: solo
    ADJUNTOS_PERMITIDOS, hasta TOPE_ADJUNTOS_BYTES entre todos. `imagenes`: las que van adentro del mail, junto
    al HTML que las nombra con «cid:» (imagenes_del_correo.incrustar; ver _imagenes_validas).

    MailInvalido (ValueError) si el mail no sirve así (AdjuntosMuyPesados si pesa de más); RuntimeError si no
    hay proveedor (SIN_PROVEEDOR) o el proveedor no lo aceptó."""
    para = _direcciones(para, "para")
    if not para:
        raise MailInvalido("Falta a quién mandarlo («para»).")
    ya = {d.lower() for d in para}
    cc = [d for d in _direcciones(cc, "cc") if d.lower() not in ya]
    if len(para) + len(cc) > MAX_DESTINATARIOS:
        raise MailInvalido(f"Son {len(para) + len(cc)} destinatarios: el tope es {MAX_DESTINATARIOS} "
                           "entre «para» y «cc».")
    responder_a = _direcciones(reply_to, "responder a")
    if len(responder_a) > MAX_RESPONDER_A:
        raise MailInvalido(f"«Responder a» admite hasta {MAX_RESPONDER_A} direcciones.")
    asunto = (asunto or "").strip()
    if not asunto or len(asunto) > MAX_ASUNTO or _CONTROL.search(asunto):
        raise MailInvalido(f"El asunto tiene que tener entre 1 y {MAX_ASUNTO} caracteres, sin saltos de línea.")
    texto = texto or ""
    if not texto.strip() or len(texto.encode("utf-8")) > MAX_TEXTO_BYTES:
        raise MailInvalido(f"El texto no puede estar vacío ni pasar de {MAX_TEXTO_BYTES // 1024} KB.")
    if html is not None and len(html.encode("utf-8")) > MAX_HTML_BYTES:
        raise MailInvalido(f"El HTML no puede pasar de {MAX_HTML_BYTES // 1_000_000} MB.")
    visible = _nombre_visible(nombre)
    hilo = _cabeceras_del_hilo(cabeceras)
    archivos = _adjuntos_validos(adjuntos)
    en_linea = _imagenes_validas(imagenes, html)

    cual = proveedor()
    if cual is None:
        raise RuntimeError(SIN_PROVEEDOR)
    direccion = _direccion_del_remitente()
    if visible is None:
        configurado = remitente()
        visible = (configurado.split("<", 1)[0].strip().strip('"').strip() if "<" in configurado else "") \
            or NOMBRE_DE_LA_PLATAFORMA
    usuario, dominio = direccion.rsplit("@", 1)
    m = _Mail(de=Address(display_name=visible, username=usuario, domain=dominio), para=para, cc=cc, asunto=asunto,
              texto=texto, html=html or None, responder_a=responder_a, cabeceras=hilo, adjuntos=archivos,
              imagenes=en_linea)
    if cual == "sendgrid":
        return await _general_por_sendgrid(m)
    message_id = f"<{uuid.uuid4()}@{dominio}>"
    msg = _armar_mail_general(m, message_id)
    # Con adjuntos grandes, el envío entero (sendall) tiene que entrar en el tiempo de espera: unos 4 s por MB.
    pesado = (sum(len(a.contenido) for a in archivos) + sum(len(i.contenido) for i in en_linea) + len(texto)
              + len(html or ""))
    # smtplib bloquea: va en un hilo para no frenar al resto del backend.
    await asyncio.to_thread(_enviar_por_smtp, msg, 15 + pesado / 250_000)
    return message_id


def _primer_nombre(nombre: str | None) -> str:
    return (nombre or "").strip().split(" ")[0] if (nombre or "").strip() else ""


def build_reset_email(reset_url: str, nombre: str | None = None, minutos: int = 60) -> tuple[str, str]:
    """El mail de recuperar la contraseña: (html, texto). El HTML va con tablas
    y estilos en línea, que es lo que respetan Outlook y Gmail."""
    quien = _primer_nombre(nombre)
    saludo = f"Hola, {quien}" if quien else "Hola"
    vence = "1 hora" if minutos == 60 else f"{minutos} minutos"
    url = _html.escape(reset_url, quote=True)
    saludo_html = _html.escape(saludo)

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1.0">
  <meta name="color-scheme" content="light">
  <title>{ASUNTO_RECUPERACION}</title>
</head>
<body style="margin:0;padding:0;background:#f1f5f9;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;-webkit-font-smoothing:antialiased;">
  <div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent;">Elegí una contraseña nueva. El link vale por {vence} y se usa una sola vez.</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f1f5f9;">
    <tr>
      <td align="center" style="padding:40px 16px;">
        <table role="presentation" width="560" cellpadding="0" cellspacing="0" style="width:100%;max-width:560px;background:#ffffff;border-radius:20px;overflow:hidden;box-shadow:0 1px 3px rgba(15,23,42,0.08);">
          <tr>
            <td style="background:#4f46e5;background-image:linear-gradient(135deg,#6366f1 0%,#4338ca 100%);padding:26px 36px;">
              <table role="presentation" cellpadding="0" cellspacing="0">
                <tr>
                  <td style="width:40px;height:40px;background:#ffffff;border-radius:12px;text-align:center;vertical-align:middle;font-size:15px;font-weight:800;color:#4f46e5;letter-spacing:-0.5px;">CT</td>
                  <td style="padding-left:12px;">
                    <div style="font-size:17px;font-weight:700;color:#ffffff;letter-spacing:-0.3px;line-height:1.2;">Core Tienda</div>
                    <div style="font-size:12px;color:#c7d2fe;line-height:1.4;">Calendario y tareas</div>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:36px 36px 8px;">
              <h1 style="margin:0 0 12px;font-size:23px;font-weight:700;color:#0f172a;letter-spacing:-0.4px;line-height:1.3;">{saludo_html}</h1>
              <p style="margin:0 0 28px;font-size:15px;color:#475569;line-height:1.65;">
                Pediste cambiar la contraseña de tu cuenta de Core Tienda. Tocá el botón para elegir una nueva.
              </p>
              <table role="presentation" cellpadding="0" cellspacing="0" style="margin:0 0 28px;">
                <tr>
                  <td style="background:#4f46e5;border-radius:12px;">
                    <a href="{url}" target="_blank"
                       style="display:inline-block;padding:14px 28px;color:#ffffff;font-size:15px;font-weight:600;text-decoration:none;letter-spacing:-0.2px;border-radius:12px;">
                      Elegir una contraseña nueva
                    </a>
                  </td>
                </tr>
              </table>
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin:0 0 24px;background:#f8fafc;border:1px solid #e2e8f0;border-radius:12px;">
                <tr>
                  <td style="padding:14px 16px;font-size:13px;color:#475569;line-height:1.6;">
                    El link vale por <strong style="color:#0f172a;">{vence}</strong> y se puede usar una sola vez.<br>
                    Si no fuiste vos, ignorá este mail: tu contraseña sigue igual.
                  </td>
                </tr>
              </table>
              <p style="margin:0 0 28px;font-size:12px;color:#94a3b8;line-height:1.55;word-break:break-all;">
                ¿El botón no anda? Copiá este link en el navegador:<br>
                <a href="{url}" target="_blank" style="color:#4f46e5;text-decoration:underline;">{url}</a>
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding:18px 36px 22px;border-top:1px solid #f1f5f9;">
              <p style="margin:0;font-size:12px;color:#94a3b8;text-align:center;line-height:1.5;">
                Core Tienda &middot; Marketing de Tienda Inglesa<br>
                Es un mail automático: no hace falta responderlo.
              </p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

    plain = (
        f"{saludo}:\n\n"
        "Pediste cambiar la contraseña de tu cuenta de Core Tienda.\n"
        "Entrá a este link para elegir una nueva:\n\n"
        f"{reset_url}\n\n"
        f"El link vale por {vence} y se puede usar una sola vez.\n"
        "Si no fuiste vos, ignorá este mail: tu contraseña sigue igual.\n\n"
        "Core Tienda · Marketing de Tienda Inglesa"
    )
    return html, plain
