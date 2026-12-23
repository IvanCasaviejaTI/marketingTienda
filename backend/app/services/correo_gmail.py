"""La casilla de Gmail del Escuadrón, leída por IMAP (22/12/2026).

Ivan (22/12/2026): «¿no podemos hacer todo por Gmail? Prescindir de Resend». Hasta ese día Gmail mandaba (SMTP, por
POST /escuadron/correo/enviar) y Resend recibía (cada mail salía con «responder a» una dirección de Resend). Desde
ahora hay una sola casilla, la de Gmail del Escuadrón: los mails salen sin «responder a», las respuestas llegan a
Gmail y la plataforma las lee por IMAP (imap.gmail.com:993, SSL) con la misma cuenta y la misma contraseña de
aplicación con las que ya manda (SMTP_USER y SMTP_PASSWORD). Las rutinas corren en una nube que solo sale por HTTPS:
leen por la plataforma (las rutas /escuadron/correo/recibidos, solo la cuenta de agente) y la palabra clave de Ivan
la verifica el servidor leyendo él mismo el mail (app/services/decision_por_correo.py).

Cómo se lee, sin cambiar nada de la casilla:

- La carpeta es la que Gmail marca con el atributo \\All («[Gmail]/Todos» en una cuenta en castellano, «[Gmail]/All
  Mail» en inglés): trae lo de la bandeja y lo archivado, y no trae Spam ni Papelera. Se abre con EXAMINE (solo
  lectura) y todo FETCH es BODY.PEEK: ni siquiera se marca como leído. Enviados y Borradores se reconocen por sus
  etiquetas (X-GM-LABELS \\Sent y \\Draft).
- Una sesión por pedido (login, el trabajo y logout), entera en un hilo (asyncio.to_thread): imaplib y el parseo
  bloquean y no pueden trabar el event loop. Un semáforo de 2 se toma adentro del hilo (si no se consigue en
  ESPERA_TURNO_S, 503 «ocupada»), cada comando tiene PLAZO_COMANDO_S y el pedido entero PLAZO_TOTAL_S (502).
- Se baja solo lo necesario (Render: 1 CPU y 2 GB): la lista, con algunos encabezados y en tandas de TANDA_LISTA;
  un mail, hasta TOPE_MAIL_BYTES (el texto y el HTML van primero, así que un adjunto grande queda cortado y no se
  baja entero), de a uno.
- Nada que venga de afuera entra a un comando IMAP: los ids son «gm-» y dígitos, las fechas las arma el código y
  las direcciones (SMTP_USER, QUIEN_PUBLICA_CORREOS) pasan por _DIRECCION_SEGURA, sin comillas ni barras.

El id estable es «gm-» + X-GM-MSGID: lo pone Gmail (el remitente no lo controla), es único e inmutable en la cuenta,
es el mismo en todas las etiquetas y se busca directo (UID SEARCH X-GM-MSGID). Son solo dígitos, así que entra en
PATRON_CORREO_ID (la pizarra, pedidos.py, procesados.txt). El prefijo lo separa a primera vista de un id de Resend
(un UUID). El Message-ID no sirve de id: lo escribe el remitente (puede repetir el de un mail de Ivan) y trae «<»,
«@» y hasta cientos de caracteres; sigue saliendo en `message_id`, para el hilo y para juntar duplicados.

Quién escribió (verificado): solo cuenta el PRIMER Authentication-Results del mail, el de más arriba, que es el que
Gmail agrega al recibir (pone sus encabezados arriba de todo; uno que haya escrito el remitente queda abajo y no se
mira), y su authserv-id tiene que ser exactamente mx.google.com. Se lee con un tokenizador de RFC 8601 (comentarios
anidados, cadenas entre comillas): un «; dmarc=pass header.from=…» escrito adentro de smtp.mailfrom="…" o de un
comentario no cuenta. El sello tiene que estar bien formado (forma_rara: sin comillas adentro de un comentario, sin
comentarios ni comillas sin cerrar y sin un «)» suelto), porque Gmail copia ahí el remitente de sobre, que elige
quien manda. Tiene que haber un solo resultado dmarc, en pass, con header.from igual al dominio del From; el From,
uno solo (también contado en los renglones crudos: un «From :» que el parser de Python descarta cuenta igual), con
una sola dirección y sin disfraz (decodificado y sin decodificar dan la misma), y un Sender, si viene, con la misma
dirección. ARC-Authentication-Results no se mira.

Las respuestas automáticas («Fuera de la oficina», rebotes) salen marcadas (`automatico`: es_automatico) y la lista
dice cuántos mails de gente de confianza cayeron en Spam (`spam_de_confianza`), que no está en «Todos».

Lo que nunca se devuelve: lo que mandó la propia casilla (por ahí salen también «Recuperá tu contraseña», con su
link, y los avisos de la campanita), salvo que se pida con `propios` (y aun así la ruta deja solo lo que está en el
AuditLog de /escuadron/correo/enviar); los borradores; el texto de lo que no es de confianza (va `retenido`); los
encabezados crudos. En todo texto que vuelve se tacha el token de recuperación. En el log, solo cantidades y tipos
de error, nunca direcciones, asuntos ni claves.
"""
from __future__ import annotations

import asyncio
import imaplib
import logging
import re
import ssl
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email import errors, policy
from email.errors import HeaderParseError
from email.header import decode_header, make_header
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime

from app.core.config import settings
from app.services import email_service

logger = logging.getLogger(__name__)

# Los plazos: cada comando IMAP (el timeout del socket), el pedido entero y la espera por un lugar en el semáforo.
PLAZO_COMANDO_S = 20.0
PLAZO_TOTAL_S = 60.0
ESPERA_TURNO_S = 20.0
# Cuántas sesiones a la vez (Gmail deja 15 por cuenta; Render corre un solo proceso de uvicorn).
SESIONES_A_LA_VEZ = 2
_SEMAFORO = threading.BoundedSemaphore(SESIONES_A_LA_VEZ)
# La lista: de a cuántos se piden los encabezados y cuántos como mucho.
TANDA_LISTA = 100
TOPE_LISTA = 500
# Un mail: hasta cuánto se baja (lo que sigue de un adjunto grande queda afuera) y cuánto texto y HTML vuelve.
TOPE_MAIL_BYTES = 1_000_000
TOPE_TEXTO = 200_000
TOPE_HTML = 300_000
TOPE_ADJUNTOS = 50
TOPE_DESTINATARIOS = 100
TOPE_CABECERA_HILO = 8_000
TOPE_ASUNTO = 1_000
# Cuántos mails se abren con un solo login (POST /escuadron/correo/recibidos/leer).
TOPE_ABRIR = 10
# Cuántos mails de Ivan más nuevos se abren para ver si escribió otra palabra clave (decision_por_correo). Se
# eligen entre los suyos de verdad (su dirección exacta en el From y el sello de Google): la revisión del 22/12/2026
# mostró que SEARCH FROM también encuentra su dirección en el nombre visible de un mail de afuera, y con 8 de esos
# su «NO» más nuevo quedaba fuera de la mirada.
TOPE_MAS_NUEVOS = 8
# El sello de Google: el authserv-id del Authentication-Results que agrega Gmail al recibir.
SELLO_DE_GOOGLE = "mx.google.com"
# La carpeta que se prueba si ninguna aparece con \All en LIST.
CARPETA_DE_RESPALDO = "[Gmail]/All Mail"
# Los encabezados de la lista. AUTO-SUBMITTED, X-AUTOREPLY, X-AUTORESPOND, PRECEDENCE y CONTENT-TYPE dicen si es una
# respuesta automática («Fuera de la oficina», un rebote): `automatico` (la revisión del 22/12/2026).
CAMPOS_DE_LA_LISTA = ("FROM SENDER TO CC REPLY-TO SUBJECT DATE MESSAGE-ID IN-REPLY-TO REFERENCES "
                      "AUTHENTICATION-RESULTS AUTO-SUBMITTED X-AUTOREPLY X-AUTORESPOND PRECEDENCE CONTENT-TYPE")
_ITEMS_DE_LA_LISTA = ("(UID X-GM-MSGID X-GM-LABELS INTERNALDATE RFC822.SIZE BODY.PEEK[HEADER.FIELDS ("
                      + CAMPOS_DE_LA_LISTA + ")])")
# Lo propio se mira primero solo con su Message-ID (unos 100 bytes por mail), de a TANDA_PROPIOS: de la casilla salen
# también los avisos de la campanita, el resumen de precios y «Recuperá tu contraseña», cientos por semana, y de esos
# no vuelve ninguno. Recién lo que salió por /escuadron/correo/enviar se baja con los encabezados de la lista.
TANDA_PROPIOS = 500
_ITEMS_DE_LO_PROPIO = "(UID X-GM-MSGID X-GM-LABELS INTERNALDATE BODY.PEEK[HEADER.FIELDS (FROM MESSAGE-ID)])"
# Spam: Gmail no lo pone en «Todos», y la casilla es nueva (recibe links y adjuntos). La lista cuenta cuántos mails de
# gente de confianza hay en Spam desde la misma fecha (mirando como mucho TOPE_SPAM, los más nuevos): así alguien se
# entera y los marca como «No es spam» (la revisión del 22/12/2026).
TOPE_SPAM = 200
_ITEMS_DEL_SPAM = ("(UID X-GM-MSGID INTERNALDATE BODY.PEEK[HEADER.FIELDS (FROM SENDER AUTHENTICATION-RESULTS)])")

# Las pruebas cambian esto por una fábrica de conexiones a un servidor IMAP de mentira (sin TLS ni red):
# _fabrica(host, puerto, timeout) -> imaplib.IMAP4.
_fabrica = None
# El nombre de la carpeta \All, una vez encontrado (vive lo que vive el proceso).
_carpeta_conocida: str | None = None
# El de la carpeta \Junk (Spam): None si todavía no se buscó; "" si no se ve por IMAP.
_carpeta_spam: str | None = None

_MESES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_DIRECCION_SEGURA = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,6}")
_ID_DE_GMAIL = re.compile(r"gm-([0-9]{1,20})")
_ID_DE_RESEND = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")
_MESSAGE_ID = re.compile(r"<[^<>\s]{1,300}>")
# El link de «Recuperá tu contraseña» (app/api/routes/auth.py): el token se tacha en todo lo que vuelve. Se busca
# «token=» (también codificado, «token%3D», como lo deja Outlook con Safe Links: …?url=…%2Freset-password%3Ftoken%3D…)
# y se mira para atrás, hasta MIRADA_ATRAS caracteres y sin cortar el link (un espacio, comillas o «<>»), si es el de
# reset-password. Así es lineal: la regex de antes recorría, por cada «reset-password?», todo lo que seguía sin
# espacios, y un mail de 120 KB armado para eso frenaba la plataforma ocho segundos (la revisión del 22/12/2026).
_TOKEN_EN_UN_LINK = re.compile(r"token(?:=|%3D|%253D)([A-Za-z0-9_\-.~%]+)", re.I)
_RESET = "reset-password"
_CORTE_DEL_LINK = re.compile(r"[\s\"'<>]")
MIRADA_ATRAS = 300
TOKEN_OCULTO = "[token oculto]"
# Las respuestas automáticas por el asunto, al principio («Respuesta automática: …», un rebote): Exchange las manda
# también con Auto-Submitted, pero el asunto queda como segunda señal.
_ASUNTO_AUTOMATICO = re.compile(
    r"^\s*(?:respuesta autom[aá]tica|automatic reply|auto[- ]?reply|autoreply|out of office|fuera de (?:la )?oficina|"
    r"undeliverable|no se puede entregar|no se pudo entregar|delivery status notification|mail delivery failed|"
    r"returned mail)\b", re.I)
_REMITENTES_AUTOMATICOS = ("mailer-daemon", "postmaster")


# ---------------------------------------------------------------------------
# Lo que puede salir mal (con el código HTTP de la ruta)
# ---------------------------------------------------------------------------

class ErrorDeLaCasilla(Exception):
    """No se pudo leer la casilla: el motivo, en castellano y sin direcciones, y el código HTTP (503 lo que falta
    configurar, 502 si Gmail no contesta, 404/422 si el mail no está o el id no sirve)."""

    def __init__(self, motivo: str, codigo: int):
        super().__init__(motivo)
        self.motivo = motivo
        self.codigo = codigo


SIN_CONFIGURAR = ("La plataforma no tiene los datos de la casilla de Gmail del Escuadrón (SMTP_USER y SMTP_PASSWORD "
                  "en Render): no se puede leer el correo. Avisale a Ivan.")
# Lo que dijo Gmail va en el detalle (sin direcciones): «Invalid credentials» es la contraseña de aplicación (cambió
# o se revocó); «Please log in via your web browser» o «Too many simultaneous connections» es Google frenando el
# acceso, no la contraseña. En las cuentas de Gmail IMAP está siempre prendido (desde 2025 ya no hay interruptor): lo
# que se mira en la casilla es la etiqueta «Todos» con «Mostrar en IMAP» (la revisión del 22/12/2026).
CLAVE_RECHAZADA = ("Gmail no dejó entrar por IMAP a la casilla del Escuadrón con la contraseña de aplicación de Render "
                   "(SMTP_PASSWORD). Gmail dijo: «{}». Si dice «Invalid credentials», la contraseña de aplicación "
                   "cambió o se revocó (hay que generar otra en la cuenta de Google y cargarla en Render); si dice "
                   "«web browser» o «Too many», Google está frenando el acceso desde Render: probá en un rato. Avisale "
                   "a Ivan.")
NO_ES_GMAIL = ("El servidor de IMAP_HOST no es Gmail (no tiene sus extensiones, X-GM-EXT-1): la plataforma lee solo la "
               "casilla de Gmail del Escuadrón. Avisale a Ivan.")
SIN_TODOS = ("En la casilla del Escuadrón no se ve la carpeta «Todos» por IMAP (en Gmail: Configuración → Etiquetas → "
             "«Todos», con «Mostrar en IMAP»). Avisale a Ivan.")
OCUPADA = "La casilla del Escuadrón está ocupada con otras lecturas: probá en un minuto."
NO_CONTESTA = "Gmail no contestó ({}): probá en la próxima vuelta."
RESPUESTA_RARA = "Gmail contestó algo que no se entiende: probá en la próxima vuelta."
NO_ESTA = "Ese mail no está en la casilla del Escuadrón (o no se puede mostrar)."
ID_DE_RESEND = ("Ese mail llegó por Resend, la casilla de antes; la plataforma ahora lee el Gmail del Escuadrón. "
                "Contestá el mail nuevo (el que salió desde el Gmail del Escuadrón).")
ID_RARO = "El id del mail es «gm-» y números: el que da `correo.py leer`."


class _RespuestaRara(Exception):
    """Gmail contestó algo que no es OK, o que no se entiende."""


# ---------------------------------------------------------------------------
# Lo puro: ids, direcciones, el sello de Google y el parseo de un mail
# ---------------------------------------------------------------------------

def id_de(msgid: int) -> str:
    """El id estable de un mail: «gm-» + X-GM-MSGID. Pura."""
    return f"gm-{int(msgid)}"


def msgid_de(id_: str | None) -> int | None:
    """El X-GM-MSGID de un id «gm-…», o None si no es uno. Pura."""
    m = _ID_DE_GMAIL.fullmatch(str(id_ or "").strip())
    return int(m.group(1)) if m else None


def es_id_de_resend(id_: str | None) -> bool:
    """Si es un id de Resend (un UUID): un mail viejo, que llegó a la casilla de antes. Pura."""
    return bool(_ID_DE_RESEND.fullmatch(str(id_ or "").strip()))


def validar_id(id_: str | None) -> int:
    """El X-GM-MSGID de un id de Gmail; si no lo es, ErrorDeLaCasilla 422 (con el texto de Resend si es uno). Pura."""
    msgid = msgid_de(id_)
    if msgid is not None:
        return msgid
    raise ErrorDeLaCasilla(ID_DE_RESEND if es_id_de_resend(id_) else ID_RARO, 422)


def direccion(valor: str | None) -> str:
    """La dirección de «Nombre <a@b>» o «a@b», en minúsculas. Vacía si no hay exactamente una, o si el nombre
    visible trae otra dirección o «<» «>» (así se disfraza un remitente: «"<ivan@…>" <otro@…>»). Es la misma regla
    que `_direccion` de correo.py (y que decision_por_correo.direccion). Pura."""
    pares = getaddresses([valor or ""])
    con_arroba = [(n, a) for n, a in pares if "@" in a]
    if len(con_arroba) != 1:
        return ""
    dir_ = con_arroba[0][1].strip().lower()
    nombres = [n.strip().strip('"').strip().lower() for n, _ in pares if n.strip()]
    resto = " ".join(n for n in nombres if n != dir_) + " " + " ".join(a for _, a in pares if "@" not in a)
    if any(c in resto for c in "@<>"):
        return ""
    return dir_


def _limpio(texto: str | None) -> str:
    """Un texto que vino de un mail, sin los caracteres que no son UTF-8 válido (el parser los deja como surrogates
    y no se pueden pasar a JSON). Pura."""
    t = str(texto or "")
    try:
        t.encode("utf-8")
        return t
    except UnicodeEncodeError:
        return t.encode("utf-8", "surrogateescape").decode("utf-8", "replace")


def _desplegar(valor: str | None) -> str:
    """Un encabezado en un solo renglón (RFC 5322: se sacan los saltos de los renglones de continuación). Pura."""
    return re.sub(r"\r?\n(?=[ \t])", "", _limpio(valor)).replace("\r", "").replace("\n", " ")


def decodificar(valor: str | None) -> str | None:
    """Un encabezado con palabras codificadas («=?utf-8?b?…?=») ya decodificado; None si no se puede. Pura."""
    try:
        return _limpio(str(make_header(decode_header(_desplegar(valor)))))
    except (HeaderParseError, LookupError, UnicodeError, ValueError, TypeError, AssertionError):
        return None


def tachar_tokens(texto: str | None) -> str:
    """El texto con el token de «Recuperá tu contraseña» tachado (reset-password?token=… → [token oculto]), también
    codificado dentro de otro link (Safe Links de Outlook: …reset-password%3Ftoken%3D…). Lineal en el largo del texto
    (ver _TOKEN_EN_UN_LINK). Pura."""
    t = texto or ""
    if "token" not in t.lower():
        return t
    partes: list[str] = []
    hasta = 0
    for m in _TOKEN_EN_UN_LINK.finditer(t):
        antes = t[max(0, m.start() - MIRADA_ATRAS):m.start()]
        pos = antes.lower().rfind(_RESET)
        if pos < 0 or _CORTE_DEL_LINK.search(antes, pos):
            continue
        partes.append(t[hasta:m.start(1)])
        partes.append(TOKEN_OCULTO)
        hasta = m.end(1)
    if not partes:
        return t
    partes.append(t[hasta:])
    return "".join(partes)


def _quitar_comillas(texto: str) -> str:
    return re.sub(r"\\(.)", r"\1", texto)


def tokens_rfc8601(valor: str) -> list[tuple[str, str]]:
    """Los tokens de un Authentication-Results (RFC 8601): ("atomo", t), ("comillas", t), ("igual", "=") y
    ("punto_y_coma", ";"). Los comentarios (con paréntesis anidados y escapes) no son tokens: separan, nada más. Un
    «;» o un «=» adentro de unas comillas o de un comentario no separa nada. Pura."""
    salida: list[tuple[str, str]] = []
    actual: list[str] = []
    i, n = 0, len(valor)

    def cerrar() -> None:
        if actual:
            salida.append(("atomo", "".join(actual)))
            actual.clear()

    while i < n:
        c = valor[i]
        if c == "(":
            cerrar()
            nivel = 1
            i += 1
            while i < n and nivel:
                if valor[i] == "\\":
                    i += 2
                    continue
                if valor[i] == "(":
                    nivel += 1
                elif valor[i] == ")":
                    nivel -= 1
                i += 1
            continue
        if c == '"':
            cerrar()
            i += 1
            partes: list[str] = []
            while i < n and valor[i] != '"':
                if valor[i] == "\\" and i + 1 < n:
                    partes.append(valor[i + 1])
                    i += 2
                    continue
                partes.append(valor[i])
                i += 1
            i += 1
            salida.append(("comillas", "".join(partes)))
            continue
        if c in " \t\r\n":
            cerrar()
        elif c == ";":
            cerrar()
            salida.append(("punto_y_coma", ";"))
        elif c == "=":
            cerrar()
            salida.append(("igual", "="))
        else:
            actual.append(c)
        i += 1
    cerrar()
    return salida


def forma_rara(valor: str | None) -> str:
    """Por qué un Authentication-Results no se puede leer con seguridad, o "" si está bien formado. Pura.

    Gmail copia en su sello el remitente de sobre (MAIL FROM), que elige quien manda: en el comentario de SPF
    («(google.com: domain of X designates …)») y en smtp.mailfrom=X. Adentro de un comentario las comillas no
    protegen nada (RFC 5322), así que una parte local entre comillas con un «)» cierra el comentario y lo que sigue
    («;dmarc=pass header.from=<dominio de Ivan>») pasaba a contar como un resultado; con un «(((» sin cerrar, además,
    se comía el «dmarc=fail» de verdad (la revisión del 22/12/2026). Lo que arma eso deja siempre una marca: unas
    comillas adentro de un comentario (una parte local sin comillas no puede traer «(», «)» ni «;»), un comentario o
    unas comillas que no se cierran, o un «)» suelto. Con cualquiera de esas, el sello no vale. El sello de verdad de
    Gmail no trae ninguna."""
    t = _desplegar(valor)
    nivel = 0
    en_comillas = False
    i, n = 0, len(t)
    while i < n:
        c = t[i]
        if en_comillas:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                en_comillas = False
        elif nivel:
            if c == "\\":
                i += 2
                continue
            if c == '"':
                return "trae comillas adentro de un comentario"
            if c == "(":
                nivel += 1
            elif c == ")":
                nivel -= 1
        elif c == '"':
            en_comillas = True
        elif c == "(":
            nivel = 1
        elif c == ")":
            return "trae un «)» suelto"
        i += 1
    if nivel or en_comillas:
        return "trae un comentario o unas comillas sin cerrar"
    return ""


@dataclass(frozen=True)
class Resultado:
    """Un resultado de un Authentication-Results: el método (dmarc, dkim, spf…), qué dio y sus propiedades
    (header.from, header.d, header.s, smtp.mailfrom…), todo en minúsculas salvo los valores."""
    metodo: str
    resultado: str
    propiedades: dict


def leer_authentication_results(valor: str | None) -> tuple[str, list[Resultado]]:
    """El authserv-id (en minúsculas) y los resultados de un Authentication-Results. Pura."""
    segmentos: list[list[tuple[str, str]]] = [[]]
    for t in tokens_rfc8601(_desplegar(valor)):
        if t[0] == "punto_y_coma":
            segmentos.append([])
        else:
            segmentos[-1].append(t)
    primero = segmentos[0]
    authserv = primero[0][1].strip().lower() if primero and primero[0][0] in ("atomo", "comillas") else ""
    resultados: list[Resultado] = []
    for seg in segmentos[1:]:
        pares: list[tuple[str, str]] = []
        j = 0
        while j < len(seg):
            if (seg[j][0] == "atomo" and j + 2 < len(seg)
                    and seg[j + 1][0] == "igual" and seg[j + 2][0] in ("atomo", "comillas")):
                pares.append((seg[j][1].lower(), seg[j + 2][1]))
                j += 3
                continue
            j += 1
        if not pares:
            continue
        metodo, resultado = pares[0]
        if "." in metodo:
            continue  # empieza con una propiedad suelta: no es un resultado
        props = {}
        for k, v in pares[1:]:
            if "." in k and k not in props:
                props[k] = v
        resultados.append(Resultado(metodo=metodo, resultado=resultado.lower(), propiedades=props))
    return authserv, resultados


@dataclass(frozen=True)
class Sello:
    """Lo que dice el sello de Google de un mail: si el remitente está verificado y, si no, por qué."""
    verificado: bool
    por_que: str = ""
    # El resultado de DMARC del sello de Google («pass», «fail»…; vacío si no hay sello o no trae DMARC).
    dmarc: str = ""
    header_from: str = ""
    # Las firmas DKIM que Google dio por buenas: (dominio, selector), en minúsculas.
    dkim: tuple[tuple[str, str], ...] = ()
    spf: str = ""


def _dominio(direccion_: str) -> str:
    return direccion_.rsplit("@", 1)[-1].strip().lower().rstrip(".") if "@" in direccion_ else ""


def _dkim_aprobados(resultados: list[Resultado]) -> tuple[tuple[str, str], ...]:
    salida: list[tuple[str, str]] = []
    for r in resultados:
        if r.metodo != "dkim" or r.resultado != "pass":
            continue
        dominio = str(r.propiedades.get("header.d") or "").strip().lower().rstrip(".")
        if not dominio:
            dominio = _dominio(str(r.propiedades.get("header.i") or ""))
        selector = str(r.propiedades.get("header.s") or "").strip().lower()
        if dominio and (dominio, selector) not in salida:
            salida.append((dominio, selector))
    return tuple(salida)


def remitente_y_sello(cabeceras: list[tuple[str, str]], *, renglones_raros: str = "") -> tuple[str, str, str, Sello]:
    """De los encabezados crudos de un mail, en su orden (el de arriba primero): (dirección del remitente, nombre
    visible, From decodificado, sello). La dirección queda vacía si no hay un From que se entienda. `renglones_raros`:
    por qué el bloque crudo de encabezados no coincide con lo que entendió el parser (ver _renglones_raros); con eso,
    no se verifica. Pura."""
    froms = [v for k, v in cabeceras if k.lower() == "from"]
    crudo = _desplegar(froms[0]) if froms else ""
    decodificado = decodificar(crudo) if froms else ""
    de = direccion(decodificado) if decodificado is not None else ""
    nombre = ""
    if decodificado:
        pares = getaddresses([decodificado])
        nombre = pares[0][0].strip() if len(pares) == 1 else ""

    def no(por_que: str, **kw) -> tuple[str, str, str, Sello]:
        return de, nombre, decodificado or "", Sello(verificado=False, por_que=por_que, **kw)

    if len(froms) != 1:
        return no("el mail trae " + ("ningún remitente (From)" if not froms else f"{len(froms)} remitentes (From)"))
    if renglones_raros:
        return no(renglones_raros)
    if not de or direccion(crudo) != de:
        return no("el remitente (From) no es una sola dirección clara: viene disfrazado o no se entiende")
    senders = [v for k, v in cabeceras if k.lower() == "sender"]
    if len(senders) > 1:
        return no("el mail trae más de un Sender")
    if senders:
        s_dec = decodificar(senders[0])
        if s_dec is None or direccion(s_dec) != de or direccion(_desplegar(senders[0])) != de:
            return no("se mandó «en nombre de» otra dirección (Sender)")
    ars = [v for k, v in cabeceras if k.lower() == "authentication-results"]
    if not ars:
        return no("no tiene el sello de Google (Authentication-Results)")
    authserv, resultados = leer_authentication_results(ars[0])
    if authserv != SELLO_DE_GOOGLE:
        return no("no tiene el sello de Google: el Authentication-Results de arriba no es de mx.google.com")
    rara = forma_rara(ars[0])
    if rara:
        return no(f"el sello de Google {rara}: el remitente de sobre viene armado para confundir y no se puede leer "
                  "con seguridad")
    dkim = _dkim_aprobados(resultados)
    spf = next((r.resultado for r in resultados if r.metodo == "spf"), "")
    dmarcs = [r for r in resultados if r.metodo == "dmarc"]
    if len(dmarcs) != 1:
        return no("el sello de Google " + ("no trae DMARC" if not dmarcs else "trae más de un resultado de DMARC"),
                  dkim=dkim, spf=spf)
    d = dmarcs[0]
    header_from = str(d.propiedades.get("header.from") or "").strip().lower().rstrip(".")
    if d.resultado != "pass":
        return no(f"DMARC {d.resultado}", dmarc=d.resultado, header_from=header_from, dkim=dkim, spf=spf)
    if header_from != _dominio(de):
        return no("el DMARC aprobado es de otro dominio que el del remitente", dmarc=d.resultado,
                  header_from=header_from, dkim=dkim, spf=spf)
    return de, nombre, decodificado or "", Sello(verificado=True, dmarc="pass", header_from=header_from, dkim=dkim,
                                                 spf=spf)


def _direcciones(valor: str | None) -> list[str]:
    dec = decodificar(valor) if valor else ""
    if dec is None:
        dec = _desplegar(valor)
    salida: list[str] = []
    for _, a in getaddresses([dec or ""]):
        a = a.strip()
        if "@" in a and len(a) <= 254 and a not in salida:
            salida.append(a)
        if len(salida) >= TOPE_DESTINATARIOS:
            break
    return salida


def _contenido(parte) -> str:
    try:
        c = parte.get_content()
    except Exception:  # noqa: BLE001  (un charset raro o un cuerpo roto: se decodifica a mano)
        try:
            crudo = parte.get_payload(decode=True) or b""
            c = crudo.decode(parte.get_content_charset() or "utf-8", "replace")
        except Exception:  # noqa: BLE001
            return ""
    return _limpio(c) if isinstance(c, str) else ""


def _cuerpo_y_adjuntos(msg) -> tuple[str, str, list[str]]:
    """El texto, el HTML (solo si no hay texto) y los nombres de los adjuntos (nunca su contenido). Pura."""
    cuerpos = []
    texto = html = ""
    for preferencia in (("plain",), ("html",)):
        try:
            parte = msg.get_body(preferencelist=preferencia)
        except Exception:  # noqa: BLE001
            parte = None
        if parte is None:
            continue
        cuerpos.append(parte)
        if preferencia == ("plain",):
            texto = _contenido(parte)
        else:
            html = _contenido(parte)
    if texto.strip():
        html = ""
    nombres: list[str] = []
    for parte in msg.walk():
        if parte.is_multipart() or any(parte is c for c in cuerpos):
            continue
        try:
            nombre = parte.get_filename()
        except Exception:  # noqa: BLE001
            nombre = None
        try:
            disposicion = parte.get_content_disposition()
        except Exception:  # noqa: BLE001
            disposicion = None
        if nombre or disposicion == "attachment":
            nombres.append(_limpio(" ".join(str(nombre or "(sin nombre)").split()))[:200])
            if len(nombres) >= TOPE_ADJUNTOS:
                break
    return texto, html, nombres


def _fecha_de_cabecera(valor: str | None) -> datetime | None:
    try:
        m = parsedate_to_datetime(_desplegar(valor).strip())
    except (TypeError, ValueError, IndexError):
        return None
    if m is None:
        return None
    return m if m.tzinfo else m.replace(tzinfo=timezone.utc)


@dataclass
class Mail:
    """Un mail de la casilla, ya parseado. `completo` si se bajó entero (con texto y adjuntos)."""
    id: str
    uid: int
    msgid: int
    etiquetas: frozenset
    llego: datetime  # INTERNALDATE: cuándo lo recibió Gmail
    bytes: int
    de: str
    de_nombre: str
    de_cabecera: str  # el From decodificado (el de la cabecera)
    sender: str
    para: list
    cc: list
    responder_a: list
    asunto: str
    fecha_cabecera: datetime | None
    fecha_cabecera_cruda: str
    message_id: str
    en_respuesta_a: str
    referencias: str
    sello: Sello
    # Una respuesta automática («Fuera de la oficina», un rebote): no se contesta (es_automatico).
    automatico: bool = False
    completo: bool = False
    texto: str = ""
    html: str = ""
    adjuntos: list = field(default_factory=list)
    recortado: bool = False

    @property
    def borrador(self) -> bool:
        return "\\draft" in self.etiquetas

    @property
    def enviado(self) -> bool:
        return "\\sent" in self.etiquetas


_DEFECTOS_DE_ENCABEZADOS = (errors.MisplacedEnvelopeHeaderDefect, errors.MissingHeaderBodySeparatorDefect)
_RENGLON_FROM = re.compile(rb"(?im)^from[ \t]*:")
_RENGLON_SENDER = re.compile(rb"(?im)^sender[ \t]*:")


def _bloque_de_encabezados(crudo: bytes) -> bytes:
    """Los encabezados crudos: hasta el primer renglón vacío. Pura."""
    corte = re.search(rb"\r?\n\r?\n", crudo or b"")
    return (crudo or b"")[:corte.start()] if corte else (crudo or b"")


def _renglones_raros(crudo: bytes, msg, froms: int, senders: int) -> str:
    """Por qué los encabezados crudos no coinciden con lo que entendió el parser de Python, o "" si coinciden. Pura.

    El parser descarta en silencio un «From : x» (con un espacio antes de los dos puntos: MisplacedEnvelopeHeaderDefect)
    y deja de leer encabezados en un renglón como «X-Algo : y» (MissingHeaderBodySeparatorDefect): lo que sigue,
    otro From incluido, pasa a ser cuerpo. Para la norma, «From :» sigue siendo un From, y si Gmail o Exchange lo
    leen así el mail tiene dos remitentes y acá se veía uno (la revisión del 22/12/2026). Se cuentan en el bloque crudo
    los renglones que empiezan con «from» o «sender», espacios y «:», y se miran esos defectos."""
    bloque = _bloque_de_encabezados(crudo)
    if any(isinstance(d, _DEFECTOS_DE_ENCABEZADOS) for d in getattr(msg, "defects", ())):
        return "los encabezados traen renglones que no se leen bien (un remitente escondido, quizás)"
    if len(_RENGLON_FROM.findall(bloque)) != froms or len(_RENGLON_SENDER.findall(bloque)) != senders:
        return "los encabezados traen más renglones de remitente (From o Sender) de los que se leen"
    return ""


def es_automatico(cabeceras: list[tuple[str, str]], de: str, asunto: str) -> bool:
    """Si es una respuesta automática («Fuera de la oficina», un rebote, un aviso de entrega): Auto-Submitted que no
    es «no» (RFC 3834; Exchange lo pone en las respuestas automáticas), X-Autoreply o X-Autorespond, Precedence bulk,
    junk o auto_reply, un multipart/report (los rebotes), de mailer-daemon o postmaster, o el asunto de una
    respuesta automática. Hasta el 22/12/2026 estas no le llegaban a ninguna rutina: iban a la casilla de Gmail y nadie
    la leía (la revisión del 22/12/2026). Pura."""
    for k, v in cabeceras:
        k, v = k.lower(), _desplegar(v).strip().lower()
        if k == "auto-submitted" and v and not v.startswith("no"):
            return True
        if k in ("x-autoreply", "x-autorespond") and v not in ("", "no", "false", "0"):
            return True
        if k == "precedence" and v in ("bulk", "junk", "auto_reply"):
            return True
        if k == "content-type" and v.startswith("multipart/report"):
            return True
    if (de or "").split("@", 1)[0].lower() in _REMITENTES_AUTOMATICOS:
        return True
    return bool(_ASUNTO_AUTOMATICO.match(asunto or ""))


def parsear(crudo: bytes, *, uid: int, msgid: int, etiquetas: frozenset, llego: datetime, tamano: int,
            completo: bool) -> Mail:
    """Un mail (los encabezados, o el mail entero hasta TOPE_MAIL_BYTES) como Mail. Pura."""
    msg = BytesParser(policy=policy.default).parsebytes(crudo or b"", headersonly=not completo)
    cabeceras = [(str(k), _limpio(str(v))) for k, v in msg.raw_items()]

    def una(nombre: str) -> str:
        return next((v for k, v in cabeceras if k.lower() == nombre), "")

    raros = _renglones_raros(crudo, msg, sum(1 for k, _ in cabeceras if k.lower() == "from"),
                             sum(1 for k, _ in cabeceras if k.lower() == "sender"))
    de, nombre, de_cabecera, sello = remitente_y_sello(cabeceras, renglones_raros=raros)
    asunto_crudo = una("subject")
    asunto = decodificar(asunto_crudo)
    if asunto is None:
        asunto = _desplegar(asunto_crudo)
    mid = _MESSAGE_ID.search(_desplegar(una("message-id")))
    sender = decodificar(una("sender")) or ""
    fecha_cruda = _desplegar(una("date")).strip()[:200]
    m = Mail(
        id=id_de(msgid), uid=uid, msgid=msgid, etiquetas=etiquetas, llego=llego, bytes=tamano, de=de,
        de_nombre=nombre[:200], de_cabecera=de_cabecera[:1000], sender=sender[:1000],
        para=_direcciones(una("to")), cc=_direcciones(una("cc")), responder_a=_direcciones(una("reply-to")),
        asunto=" ".join(asunto.split())[:TOPE_ASUNTO], fecha_cabecera=_fecha_de_cabecera(fecha_cruda),
        fecha_cabecera_cruda=fecha_cruda, message_id=mid.group(0) if mid else "",
        en_respuesta_a=_desplegar(una("in-reply-to")).strip()[:TOPE_CABECERA_HILO],
        referencias=" ".join(_desplegar(una("references")).split())[:TOPE_CABECERA_HILO], sello=sello,
        automatico=es_automatico(cabeceras, de, asunto),
    )
    if completo:
        texto, html, adjuntos = _cuerpo_y_adjuntos(msg)
        texto, html = texto.replace("\r\n", "\n"), html.replace("\r\n", "\n")
        m.completo = True
        m.texto = tachar_tokens(texto[:TOPE_TEXTO])
        m.html = tachar_tokens(html[:TOPE_HTML])
        m.adjuntos = adjuntos
        m.recortado = tamano > len(crudo or b"") or len(texto) > TOPE_TEXTO or len(html) > TOPE_HTML
    return m


# ---------------------------------------------------------------------------
# De qué casilla y de quién se confía (de settings)
# ---------------------------------------------------------------------------

def casilla() -> str:
    """La casilla del Escuadrón (email_service.casilla_del_escuadron: SMTP_USER, en minúsculas). Vacía si no es una
    dirección simple."""
    c = email_service.casilla_del_escuadron()
    return c if _DIRECCION_SEGURA.fullmatch(c) else ""


def propias() -> set[str]:
    """Las direcciones de las que sale lo propio: la casilla y la del remitente configurado (EMAIL_FROM), si es
    otra. Lo que tiene uno de estos en el From no se devuelve, salvo con `propios`."""
    salida = {casilla()}
    try:
        salida.add(email_service._direccion_del_remitente().lower())
    except RuntimeError:
        pass
    return {d for d in salida if d and _DIRECCION_SEGURA.fullmatch(d)}


def dominios_de_confianza() -> set[str]:
    return {d.strip().lower() for d in (settings.ESCUADRON_CORREO_DOMINIOS or "").split(",") if d.strip()}


def correos_de_quien_publica() -> set[str]:
    return {"".join(x.split()).lower() for x in (settings.QUIEN_PUBLICA_CORREOS or "").split(",")
            if x.strip().count("@") == 1}


def es_de_confianza(m: Mail) -> bool:
    """Verificado por el sello de Google y de un dominio de ESCUADRON_CORREO_DOMINIOS o de QUIEN_PUBLICA_CORREOS."""
    return bool(m.sello.verificado and m.de and (_dominio(m.de) in dominios_de_confianza()
                                                 or m.de in correos_de_quien_publica()))


def es_propio(m: Mail) -> bool:
    return bool(m.de) and m.de in propias()


def como_liviano(m: Mail) -> dict:
    """Lo que ve la rutina en la lista: sin texto ni encabezados crudos. `tipo`: recibido o mandado (lo propio)."""
    propio = es_propio(m)
    d = {
        "id": m.id, "fuente": "gmail", "tipo": "mandado" if propio else "recibido", "message_id": m.message_id,
        "de": m.de, "de_nombre": m.de_nombre if propio else "", "para": m.para, "cc": m.cc,
        "recibido_en": [casilla()], "asunto": m.asunto,
        "fecha": m.llego.astimezone(timezone.utc).isoformat(),
        "fecha_cabecera": m.fecha_cabecera.isoformat() if m.fecha_cabecera else None,
        "en_respuesta_a": m.en_respuesta_a, "referencias": m.referencias,
        "verificado": m.sello.verificado, "de_confianza": False if propio else es_de_confianza(m), "bytes": m.bytes,
        "automatico": m.automatico,
    }
    if propio:
        d["responder_a"] = m.responder_a
    return d


def como_completo(m: Mail) -> dict:
    """El mail entero para la rutina: el texto y el HTML solo si es de confianza (o propio); si no, `retenido`."""
    d = como_liviano(m)
    confiable = d["tipo"] == "mandado" or d["de_confianza"]
    retenido = None
    if not confiable:
        retenido = "sin verificar" if not m.sello.verificado else "de afuera"
    d.update({
        "texto": m.texto if confiable else "",
        "html": m.html if confiable and not m.texto.strip() else "",
        "adjuntos": m.adjuntos, "recortado": m.recortado, "retenido": retenido,
        "autenticacion": {"dmarc": m.sello.dmarc, "header_from": m.sello.header_from,
                          "dkim": [{"dominio": a, "selector": b} for a, b in m.sello.dkim],
                          "por_que": m.sello.por_que},
    })
    return d


# ---------------------------------------------------------------------------
# La sesión IMAP (en un hilo)
# ---------------------------------------------------------------------------

def _fecha_imap(momento: datetime) -> str:
    """Una fecha para SEARCH SINCE («21-Dec-2026»), armada acá (nunca viene de afuera). Pura."""
    d = momento.astimezone(timezone.utc).date()
    return f"{d.day}-{_MESES[d.month - 1]}-{d.year}"


def _entre_comillas(direccion_: str) -> str:
    if not _DIRECCION_SEGURA.fullmatch(direccion_):
        raise ValueError("dirección insegura para un comando IMAP")
    return '"' + direccion_ + '"'


_INTERNALDATE = re.compile(r'INTERNALDATE "\s*(\d{1,2})-([A-Za-z]{3})-(\d{4}) (\d{2}):(\d{2}):(\d{2}) ([+-])(\d{2})(\d{2})"')


def _internaldate(meta: str) -> datetime | None:
    m = _INTERNALDATE.search(meta)
    if not m or m.group(2).title() not in _MESES:
        return None
    zona = timedelta(hours=int(m.group(8)), minutes=int(m.group(9)))
    if m.group(7) == "-":
        zona = -zona
    try:
        local = datetime(int(m.group(3)), _MESES.index(m.group(2).title()) + 1, int(m.group(1)), int(m.group(4)),
                         int(m.group(5)), int(m.group(6)), tzinfo=timezone(zona))
    except ValueError:
        return None
    return local.astimezone(timezone.utc)


def _lista_entre_parentesis(texto: str, desde: int) -> list[str]:
    """Los elementos de una lista IMAP «(\\Inbox "\\\\Sent" "Mi etiqueta")» que empieza en `desde` (el «(»). Pura."""
    salida: list[str] = []
    i, n = desde + 1, len(texto)
    actual: list[str] = []
    while i < n:
        c = texto[i]
        if c == '"':
            i += 1
            partes: list[str] = []
            while i < n and texto[i] != '"':
                if texto[i] == "\\" and i + 1 < n:
                    partes.append(texto[i + 1])
                    i += 2
                    continue
                partes.append(texto[i])
                i += 1
            salida.append("".join(partes))
            i += 1
            continue
        if c == ")":
            break
        if c in " \t":
            if actual:
                salida.append("".join(actual))
                actual = []
        else:
            actual.append(c)
        i += 1
    if actual:
        salida.append("".join(actual))
    return salida


@dataclass
class _Respuesta:
    """Un mail de una respuesta de FETCH: los atributos y el literal (los encabezados o el mail)."""
    uid: int
    msgid: int
    etiquetas: frozenset
    llego: datetime | None
    tamano: int
    literal: bytes


def respuestas_del_fetch(datos: list) -> list[_Respuesta]:
    """Lo que devuelve imaplib en un UID FETCH (tuplas «(prefijo, literal)» y los cierres «)»), como _Respuesta. Lo
    que no se entiende (sin UID o sin X-GM-MSGID) queda afuera. Pura."""
    crudas: list[list] = []
    abierta = None
    for parte in datos or []:
        if isinstance(parte, tuple) and len(parte) >= 2:
            abierta = [bytes(parte[0] or b""), bytes(parte[1] or b"")]
            crudas.append(abierta)
        elif isinstance(parte, (bytes, bytearray)):
            if re.match(rb"^\d+ \(", bytes(parte)):
                crudas.append([bytes(parte), b""])  # una respuesta sin literal (solo atributos)
            elif abierta is not None:
                abierta[0] += b" " + bytes(parte)  # lo que sigue al literal: «)» o más atributos
            abierta = None
        else:
            abierta = None
    salida: list[_Respuesta] = []
    for meta_b, literal in crudas:
        meta = meta_b.decode("latin-1")
        uid = re.search(r"\bUID (\d+)", meta)
        msgid = re.search(r"\bX-GM-MSGID (\d+)", meta)
        if not uid or not msgid:
            continue
        tam = re.search(r"\bRFC822\.SIZE (\d+)", meta)
        etiquetas: frozenset = frozenset()
        pos = meta.find("X-GM-LABELS (")
        if pos >= 0:
            etiquetas = frozenset(e.lower() for e in _lista_entre_parentesis(meta, pos + len("X-GM-LABELS ")))
        salida.append(_Respuesta(uid=int(uid.group(1)), msgid=int(msgid.group(1)), etiquetas=etiquetas,
                                 llego=_internaldate(meta), tamano=int(tam.group(1)) if tam else len(literal),
                                 literal=literal))
    return salida


_LINEA_DE_LIST = re.compile(r'^\((?P<atributos>[^)]*)\)\s+(?:"(?:[^"\\]|\\.)*"|NIL)\s+(?P<nombre>.*)$', re.I)


def carpeta_de_todos(lineas: list) -> str | None:
    """De lo que devuelve LIST, la carpeta con el atributo \\All («[Gmail]/Todos»). Pura."""
    return _carpeta_con(lineas, "\\all")


def carpeta_de_spam(lineas: list) -> str | None:
    """De lo que devuelve LIST, la carpeta con el atributo \\Junk («[Gmail]/Spam»). Pura."""
    return _carpeta_con(lineas, "\\junk")


def _carpeta_con(lineas: list, atributo: str) -> str | None:
    for linea in lineas or []:
        nombre_literal = None
        if isinstance(linea, tuple) and len(linea) >= 2:
            nombre_literal = bytes(linea[1]).decode("utf-8", "replace")
            linea = linea[0]
        if not isinstance(linea, (bytes, bytearray)):
            continue
        m = _LINEA_DE_LIST.match(bytes(linea).decode("utf-8", "replace").strip())
        if not m or atributo not in m.group("atributos").lower().split():
            continue
        if nombre_literal is not None:
            return nombre_literal
        nombre = m.group("nombre").strip()
        if nombre.startswith('"') and nombre.endswith('"') and len(nombre) >= 2:
            return _quitar_comillas(nombre[1:-1])
        return nombre or None
    return None


def _nombre_para_el_comando(nombre: str) -> str:
    return '"' + nombre.replace("\\", "\\\\").replace('"', '\\"') + '"'


class _Sesion:
    """Una sesión IMAP de un pedido, con el reloj del pedido: antes de cada comando se mira que no se pasó."""

    def __init__(self, imap, fin: float):
        self.imap = imap
        self.fin = fin

    def _a_tiempo(self) -> None:
        if time.monotonic() > self.fin:
            raise TimeoutError("se pasó el plazo del pedido")

    def comando(self, metodo, *args) -> list:
        self._a_tiempo()
        tipo, datos = metodo(*args)
        if tipo != "OK":
            raise _RespuestaRara(str(tipo))
        return datos or []

    def examinar_todos(self) -> None:
        """Abre la carpeta \\All en solo lectura (EXAMINE)."""
        global _carpeta_conocida, _carpeta_spam
        for intento in range(2):
            nombre = _carpeta_conocida
            if nombre is None:
                lineas = self.comando(self.imap.list, '""', "*")
                nombre = carpeta_de_todos(lineas) or CARPETA_DE_RESPALDO
                _carpeta_spam = carpeta_de_spam(lineas) or ""
            self._a_tiempo()
            tipo, _ = self.imap.select(_nombre_para_el_comando(nombre), readonly=True)
            if tipo == "OK":
                _carpeta_conocida = nombre
                return
            if _carpeta_conocida is None or intento:
                break
            _carpeta_conocida = None  # cambió de nombre: se busca de nuevo
        raise ErrorDeLaCasilla(SIN_TODOS, 503)

    def buscar(self, *criterios: str) -> list[int]:
        datos = self.comando(self.imap.uid, "SEARCH", *criterios)
        uids: list[int] = []
        for d in datos:
            if isinstance(d, (bytes, bytearray)):
                uids += [int(x) for x in bytes(d).split() if x.isdigit()]
        return sorted(set(uids))

    def traer(self, uids: list[int], items: str) -> list[_Respuesta]:
        if not uids:
            return []
        return respuestas_del_fetch(self.comando(self.imap.uid, "FETCH", ",".join(str(u) for u in uids), items))

    def abrir_mail(self, msgid: int) -> Mail | None:
        """El mail entero (hasta TOPE_MAIL_BYTES) por su X-GM-MSGID; None si no está."""
        uids = self.buscar("X-GM-MSGID", str(int(msgid)))
        if not uids:
            return None
        items = f"(UID X-GM-MSGID X-GM-LABELS INTERNALDATE RFC822.SIZE BODY.PEEK[]<0.{TOPE_MAIL_BYTES}>)"
        for r in self.traer([uids[-1]], items):
            if r.msgid == msgid and r.llego is not None:
                return _parsear_o_nada(r, completo=True)
        return None


def _parsear_o_nada(r: _Respuesta, completo: bool) -> Mail | None:
    """parsear, sin que un mail roto tire abajo la lista entera: si no se entiende, queda afuera (y en el log, solo
    que pasó)."""
    try:
        return parsear(r.literal, uid=r.uid, msgid=r.msgid, etiquetas=r.etiquetas, llego=r.llego, tamano=r.tamano,
                       completo=completo)
    except Exception as exc:  # noqa: BLE001
        logger.warning("correo gmail: un mail que no se entiende quedó afuera (%s)", type(exc).__name__)
        return None


def _conectar():
    host = (settings.IMAP_HOST or "imap.gmail.com").strip()
    puerto = int(settings.IMAP_PORT or 993)
    if _fabrica is not None:
        return _fabrica(host, puerto, PLAZO_COMANDO_S)
    return imaplib.IMAP4_SSL(host, puerto, ssl_context=ssl.create_default_context(), timeout=PLAZO_COMANDO_S)


_UNA_DIRECCION_SUELTA = re.compile(r"\S+@\S+")


def lo_que_dijo_gmail(exc: BaseException, clave: str = "") -> str:
    """El texto con el que Gmail rechazó el LOGIN («[AUTHENTICATIONFAILED] Invalid credentials (Failure)»), para el
    detalle: sin direcciones, sin la clave, solo caracteres que se imprimen y hasta 200. Pura."""
    t = exc.args[0] if exc.args else ""
    if isinstance(t, (bytes, bytearray)):
        t = bytes(t).decode("utf-8", "replace")
    t = _UNA_DIRECCION_SUELTA.sub("[dirección]", str(t))
    if clave and clave.strip():
        t = t.replace(clave, "[clave]")
    t = " ".join("".join(c for c in t if c.isprintable()).split())[:200]
    return t or "sin detalle"


def _tiene_gmail(imap, sesion: _Sesion) -> bool:
    capacidades = {str(c).upper() for c in (getattr(imap, "capabilities", None) or ())}
    if "X-GM-EXT-1" in capacidades:
        return True
    datos = sesion.comando(imap.capability)
    return any(b"X-GM-EXT-1" in bytes(d).upper() for d in datos if isinstance(d, (bytes, bytearray)))


def _con_la_casilla(trabajo):
    """Corre trabajo(sesion) en una sesión propia, en el hilo que llama (va siempre adentro de asyncio.to_thread):
    toma un lugar del semáforo, entra, abre «Todos» en solo lectura, hace el trabajo y sale. Los errores salen como
    ErrorDeLaCasilla (503 lo que falta configurar, 502 si Gmail no contesta)."""
    inicio = time.monotonic()
    usuario, clave = casilla(), settings.SMTP_PASSWORD or ""
    if not usuario or not clave.strip():
        raise ErrorDeLaCasilla(SIN_CONFIGURAR, 503)
    if not _SEMAFORO.acquire(timeout=max(0.0, min(ESPERA_TURNO_S, PLAZO_TOTAL_S - 1))):
        raise ErrorDeLaCasilla(OCUPADA, 503)
    imap = None
    salio_bien = False
    try:
        fin = inicio + PLAZO_TOTAL_S
        imap = _conectar()
        sesion = _Sesion(imap, fin)
        try:
            imap.login(usuario, clave)
        except imaplib.IMAP4.abort:
            raise
        except imaplib.IMAP4.error as exc:
            raise ErrorDeLaCasilla(CLAVE_RECHAZADA.format(lo_que_dijo_gmail(exc, clave)), 503) from None
        if not _tiene_gmail(imap, sesion):
            raise ErrorDeLaCasilla(NO_ES_GMAIL, 503)
        sesion.examinar_todos()
        resultado = trabajo(sesion)
        salio_bien = True
        return resultado
    except ErrorDeLaCasilla:
        raise
    except (TimeoutError, OSError, EOFError, imaplib.IMAP4.abort) as exc:
        logger.warning("correo gmail: no contestó (%s)", type(exc).__name__)
        raise ErrorDeLaCasilla(NO_CONTESTA.format(type(exc).__name__), 502) from None
    except (imaplib.IMAP4.error, _RespuestaRara, ValueError) as exc:
        logger.warning("correo gmail: respuesta rara (%s)", type(exc).__name__)
        raise ErrorDeLaCasilla(RESPUESTA_RARA, 502) from None
    finally:
        if imap is not None:
            try:
                if salio_bien:
                    imap.logout()
                else:
                    imap.shutdown()
            except Exception:  # noqa: BLE001
                pass
        _SEMAFORO.release()


async def _en_un_hilo(trabajo):
    try:
        return await asyncio.wait_for(asyncio.to_thread(_con_la_casilla, trabajo), PLAZO_TOTAL_S)
    except asyncio.TimeoutError:
        logger.warning("correo gmail: se pasó el plazo total")
        raise ErrorDeLaCasilla(NO_CONTESTA.format("tardó demasiado"), 502) from None


# ---------------------------------------------------------------------------
# Lo que usan las rutas y decision_por_correo
# ---------------------------------------------------------------------------

def _recibidos(sesion: _Sesion, desde: datetime, limite: int) -> tuple[list[Mail], bool]:
    """Lo que llegó desde `desde` (sin lo propio ni los borradores), los más nuevos primero, hasta `limite`."""
    criterios = ["SINCE", _fecha_imap(desde - timedelta(days=1))]
    for p in sorted(propias()):
        criterios += ["NOT", "FROM", _entre_comillas(p)]
    uids = sesion.buscar(*criterios)
    juntados: list[Mail] = []
    hay_mas = False
    pendientes = list(reversed(uids))  # los más nuevos primero
    mirados = 0
    while pendientes and not hay_mas:
        tanda, pendientes = pendientes[:TANDA_LISTA], pendientes[TANDA_LISTA:]
        mirados += len(tanda)
        for r in sorted(sesion.traer(sorted(tanda), _ITEMS_DE_LA_LISTA), key=lambda x: x.uid, reverse=True):
            if r.llego is None or r.llego < desde:
                continue
            m = _parsear_o_nada(r, completo=False)
            if m is None or m.borrador or es_propio(m):
                continue
            if len(juntados) >= limite:
                hay_mas = True
                break
            juntados.append(m)
        if mirados >= limite + 2 * TANDA_LISTA and pendientes:
            hay_mas = True
    return juntados, hay_mas


def _propios(sesion: _Sesion, desde: datetime, limite: int, es_del_escuadron) -> tuple[list[Mail], bool]:
    """Lo que mandó la casilla desde `desde` (enviado, no borrador) y, con `es_del_escuadron` (el Message-ID → si
    salió por /escuadron/correo/enviar, según el AuditLog), solo eso, los más nuevos primero, hasta `limite`. El
    filtro va ANTES del tope (la revisión del 22/12/2026: con el tope primero, los avisos de la campanita y el resumen
    de precios llenaban los 500 lugares y `buscar` no veía nada de más de unos días)."""
    quienes = sorted(propias())
    if not quienes:
        return [], False
    uids = sesion.buscar("SINCE", _fecha_imap(desde - timedelta(days=1)), *_criterio_de_quienes(quienes))
    elegidos: list[int] = []
    hay_mas = False
    pendientes = list(reversed(uids))
    while pendientes and not hay_mas:
        tanda, pendientes = pendientes[:TANDA_PROPIOS], pendientes[TANDA_PROPIOS:]
        for r in sorted(sesion.traer(sorted(tanda), _ITEMS_DE_LO_PROPIO), key=lambda x: x.uid, reverse=True):
            if r.llego is None or r.llego < desde or "\\sent" not in r.etiquetas or "\\draft" in r.etiquetas:
                continue
            m = _parsear_o_nada(r, completo=False)
            if m is None or not es_propio(m):
                continue
            if es_del_escuadron is not None and not es_del_escuadron(m.message_id):
                continue
            if len(elegidos) >= limite:
                hay_mas = True
                break
            elegidos.append(r.uid)
    mails: list[Mail] = []
    for i in range(0, len(elegidos), TANDA_LISTA):
        for r in sesion.traer(sorted(elegidos[i:i + TANDA_LISTA]), _ITEMS_DE_LA_LISTA):
            m = _parsear_o_nada(r, completo=False) if r.llego is not None else None
            if m is not None and es_propio(m) and m.enviado and not m.borrador:
                mails.append(m)
    return mails, hay_mas


# Para mirar Spam tiene que quedar al menos esto del plazo del pedido: si no, se saltea (la lista ya está).
AIRE_PARA_EL_SPAM_S = 15.0


def _spam_de_confianza(sesion: _Sesion, desde: datetime) -> int | None:
    """Cuántos mails de gente de confianza (es_de_confianza) hay en Spam desde `desde`, mirando los TOPE_SPAM más
    nuevos. None si no se pudo mirar (sin Spam visible por IMAP, sin tiempo o una respuesta rara): nunca tira abajo la
    lista. Va al final de la sesión, porque cambia la carpeta abierta."""
    global _carpeta_spam
    if sesion.fin - time.monotonic() < AIRE_PARA_EL_SPAM_S:
        return None
    try:
        if _carpeta_spam is None:
            _carpeta_spam = carpeta_de_spam(sesion.comando(sesion.imap.list, '""', "*")) or ""
        if not _carpeta_spam:
            return None
        sesion._a_tiempo()
        tipo, _ = sesion.imap.select(_nombre_para_el_comando(_carpeta_spam), readonly=True)
        if tipo != "OK":
            _carpeta_spam = None
            return None
        uids = sesion.buscar("SINCE", _fecha_imap(desde - timedelta(days=1)))[-TOPE_SPAM:]
        n = 0
        for i in range(0, len(uids), TANDA_LISTA):
            for r in sesion.traer(uids[i:i + TANDA_LISTA], _ITEMS_DEL_SPAM):
                if r.llego is None or r.llego < desde:
                    continue
                m = _parsear_o_nada(r, completo=False)
                if m is not None and es_de_confianza(m):
                    n += 1
        return n
    except (_RespuestaRara, imaplib.IMAP4.error, ValueError) as exc:
        logger.warning("correo gmail: no se pudo mirar Spam (%s)", type(exc).__name__)
        return None


def _lista(sesion: _Sesion, desde: datetime, propios: bool, limite: int, es_del_escuadron=None,
           con_spam: bool = True) -> tuple[list[Mail], bool, int | None]:
    """Lo recibido (hasta `limite`) y, con `propios`, lo que mandó el Escuadrón (otros `limite`, aparte: lo propio no
    le saca lugar a lo recibido), los más nuevos primero; si quedó algo afuera; y cuántos de confianza hay en Spam."""
    juntados, hay_mas = _recibidos(sesion, desde, limite)
    if propios:
        suyos, mas = _propios(sesion, desde, limite, es_del_escuadron)
        juntados += suyos
        hay_mas = hay_mas or mas
    spam = _spam_de_confianza(sesion, desde) if con_spam else None
    return sorted(juntados, key=lambda m: m.llego, reverse=True), hay_mas, spam


async def listar(desde: datetime, propios: bool = False, limite: int = 200, es_del_escuadron=None) -> dict:
    """Lo que llegó a la casilla desde `desde` (por INTERNALDATE), los más nuevos primero, hasta `limite`, como lo
    ve la rutina (como_liviano). Con `propios`, también lo que mandó la casilla (tipo «mandado», hasta otros
    `limite`); con `es_del_escuadron` (Message-ID → bool: la ruta lo arma con el AuditLog), de lo propio solo lo que
    salió por /escuadron/correo/enviar. `hay_mas` si quedaron afuera; `spam_de_confianza`, cuántos mails de gente
    de confianza hay en Spam desde `desde` (None si no se pudo mirar)."""
    limite = max(1, min(int(limite), TOPE_LISTA))
    if desde.tzinfo is None:
        desde = desde.replace(tzinfo=timezone.utc)
    mails, hay_mas, spam = await _en_un_hilo(lambda s: _lista(s, desde, propios, limite, es_del_escuadron))
    logger.info("correo gmail: lista con %s mails (hay_mas=%s, spam de confianza=%s)", len(mails), hay_mas, spam)
    return {"casilla": casilla(), "desde": desde.astimezone(timezone.utc).isoformat(), "hay_mas": hay_mas,
            "spam_de_confianza": spam, "mails": [como_liviano(m) for m in mails]}


def _se_puede_mostrar(m: Mail, propios: bool) -> bool:
    if m.borrador:
        return False
    if es_propio(m):
        return propios and m.enviado
    return True


async def abrir(ids: list[str], propios: bool = False) -> tuple[list[dict], list[str]]:
    """Los mails enteros de esos ids (hasta TOPE_ABRIR, con un solo login), como los ve la rutina (como_completo), y
    los ids que no están o no se pueden mostrar. Los ids ya validados (validar_id)."""
    msgids = [(i, validar_id(i)) for i in ids[:TOPE_ABRIR]]

    def trabajo(s: _Sesion):
        encontrados, faltan = [], []
        for id_, msgid in msgids:
            m = s.abrir_mail(msgid)
            if m is None or not _se_puede_mostrar(m, propios):
                faltan.append(id_)
            else:
                encontrados.append(m)
        return encontrados, faltan

    mails, faltan = await _en_un_hilo(trabajo)
    logger.info("correo gmail: abiertos %s mails (%s no están)", len(mails), len(faltan))
    return [como_completo(m) for m in mails], faltan


def _criterio_de_quienes(direcciones: list[str]) -> list[str]:
    """«FROM "a"», o «OR FROM "a" OR FROM "b" FROM "c"» para varias. Pura."""
    if not direcciones:
        return []
    criterio = ["FROM", _entre_comillas(direcciones[-1])]
    for d in reversed(direcciones[:-1]):
        criterio = ["OR", "FROM", _entre_comillas(d)] + criterio
    return criterio


async def leer_para_decidir(correo_id: str, correos_de_ivan: set[str]) -> tuple[Mail, list[Mail]]:
    """El mail de la palabra clave de Ivan y, si es de una de sus direcciones, sus mails más nuevos que ese (hasta
    TOPE_MAS_NUEVOS, del más nuevo al más viejo), en una sola sesión. ErrorDeLaCasilla 422 si el id no sirve o el
    mail no está; 503/502 como siempre."""
    msgid = validar_id(correo_id)
    suyas = sorted(d for d in correos_de_ivan if d and _DIRECCION_SEGURA.fullmatch(d))

    def trabajo(s: _Sesion):
        mail = s.abrir_mail(msgid)
        if mail is None or mail.borrador:
            raise ErrorDeLaCasilla(NO_ESTA, 422)
        nuevos: list[Mail] = []
        if mail.de and mail.de in suyas:
            uids = [u for u in s.buscar("SINCE", _fecha_imap(mail.llego - timedelta(days=1)),
                                        *_criterio_de_quienes(suyas)) if u != mail.uid]
            # SEARCH FROM busca la dirección como subcadena, también en el nombre visible: primero se miran los
            # encabezados y quedan solo los de su dirección exacta, verificados por el sello de Google; recién ahí se
            # corta en TOPE_MAS_NUEVOS (la revisión del 22/12/2026: ocho mails de afuera con «"ivan@…" <otro@…>»
            # dejaban afuera su «NO» más nuevo, y además obligaban a abrir enteros ocho mails de un desconocido).
            suyos: list[Mail] = []
            for i in range(0, len(uids), TANDA_LISTA):
                for r in s.traer(uids[i:i + TANDA_LISTA], _ITEMS_DE_LA_LISTA):
                    if r.llego is None or r.llego <= mail.llego or r.msgid == mail.msgid:
                        continue
                    m = _parsear_o_nada(r, completo=False)
                    if m is not None and not m.borrador and m.de in suyas and m.sello.verificado:
                        suyos.append(m)
            for m in sorted(suyos, key=lambda x: x.llego, reverse=True)[:TOPE_MAS_NUEVOS]:
                otro = s.abrir_mail(m.msgid)
                if otro is not None and not otro.borrador:
                    nuevos.append(otro)
        return mail, nuevos

    return await _en_un_hilo(trabajo)
