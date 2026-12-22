"""La palabra clave de Ivan por mail decide, igual que el botón de la pizarra (22/12/2026).

Ivan (22/12/2026), enojado: «NO ENTIENDO POR QUÉ no pueden publicar desde el mail, me parece cualquiera». Su
regla: A PRODUCCIÓN, A PRUEBAS o NO en la primera línea de su respuesta publica, sube a pruebas o descarta, igual
que los botones de la tarjeta. Vale para todo: los informes de la noche, los pedidos que nacieron por mail y los
que nacieron en la plataforma.

Las rutinas corren en la nube con GitHub en solo lectura (un `gh pr merge` da 403): no pueden publicar. Lo único
que publica es el publicador (.github/scripts/publicar_decisiones.py, cada 5 minutos), que hace lo que dice la
pizarra. Así que la rutina del correo, cuando Ivan contesta una palabra clave, se la pasa a la plataforma
(`pedidos.py decidir-por-mail`, POST /escuadron/pizarra/decision-por-mail) y la plataforma la pone en la tarjeta
del PR, a nombre de Ivan, como si hubiera tocado el botón (escuadron_pizarra.decidir_por_correo). Si el PR no
tiene tarjeta (los de la noche), se le arma una, solo si el Escuadrón mandó ese PR por mail.

**El servidor no le cree a la rutina** (lo único que pasa es el id del mail, la decisión y el PR): lee el mail de
Resend él mismo (GET /emails/receiving/{id}, con la clave del servidor) y mira que

- lo mandó Ivan: una de las direcciones de settings.QUIEN_PUBLICA_CORREOS (Render; no la de su cuenta en la base,
  que un superadmin puede cambiar), verificada (DMARC pass, como `de_confianza` de correo.py) y sin remitente
  disfrazado (un nombre visible con otra dirección adentro, o mandado «en nombre de» otro);
- es reciente y no es un reenvío de uno viejo: de los últimos MAX_DIAS días según lo más viejo entre la fecha que
  firmó Gmail (la cabecera Date, que va en el DKIM) y la de Resend, y con un Message-ID que nunca decidió nada
  (alguien que tiene el mail crudo de Ivan lo puede volver a entregar tal cual: Resend le da otro id y la fecha de
  hoy, y el DKIM sigue valiendo; la revisión del 22/12/2026);
- la primera línea no vacía de lo que escribió (sin lo citado) es la palabra clave, sola, sin importar mayúsculas,
  tildes ni signos («No, todavía no» o «A pruebas y vemos» no cuentan), y es la que dice la rutina;
- es sobre ese PR (pr_del_mail): responde a un mail del Escuadrón con ese PR (por In-Reply-To o References, con el
  Message-ID entero, dominio incluido), o lo nombra y no nombra otro. «NO» cierra el PR: vale solo contestando un
  mail del Escuadrón. La respuesta al plan de un pedido (que todavía no está construido) no publica nada;
- Ivan no escribió después, sobre ese PR, otra palabra clave (palabra_mas_nueva): la rutina elige qué mail pasa, y
  no puede pasar el «A PRODUCCIÓN» de las 9 y guardarse el «NO» de las 9:30.

Lo que Ivan vio es el mail del Escuadrón al que contestó, no el PR a la hora de su respuesta: el publicador no
publica lo que llegó al PR después de que salió ese mail (`corte`, con MARGEN_CORTE de aire).

Un mail se aplica una sola vez (por su id y por su Message-ID, en el AuditLog, con la fecha, el remitente y el
DMARC): si la rutina lo vuelve a leer, la plataforma contesta lo mismo que la primera vez y no lo vuelve a poner. Si
no cierra, 422 con el motivo en castellano (la rutina se lo cuenta a Ivan) y queda en el AuditLog
(ACCION_RECHAZADA); si Resend no contesta o falta configurar algo en Render, 502 o 503.
"""
from __future__ import annotations

import asyncio
import hashlib
import html as _html
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import getaddresses, parsedate_to_datetime

import httpx
from sqlalchemy import select, text

from app.core.config import settings
from app.models.audit_log import AuditLog
from app.services import email_service, escuadron_pizarra
from app.services.calendario_consultas import URUGUAY
# El repo de los PR (público): el de la biblioteca de la oficina, que es el que publica el publicador.
from app.services.escuadron_archivo import REPO

logger = logging.getLogger(__name__)

API_RESEND = "https://api.resend.com"
MAX_DIAS = 3
# Lo que puede ir adelantado el reloj de Resend (o el nuestro) sin que el mail parezca del futuro.
TOLERANCIA_RELOJ = timedelta(minutes=10)
PLAZO_RESEND_S = 15.0
# Resend deja 2 pedidos por segundo (como la pausa de correo.py): entre un mail y otro de palabra_mas_nueva.
PAUSA_RESEND_S = 0.55
# Cuántos mails de Ivan más nuevos se abren, y cuántas páginas de recibidos (de a 100) se miran, para ver si
# escribió otra palabra clave después.
TOPE_MAS_NUEVOS = 8
PAGINAS_RECIBIDOS = 3
# El aire del corte: la rutina sube el PR y en seguida manda el informe, y GitHub anota el commit unos segundos
# después (lo que mira llego_despues del publicador). Lo que llega al PR más de esto después del informe, no se
# publica con la palabra de Ivan.
MARGEN_CORTE = timedelta(minutes=5)
# Hasta cuántos días antes del mail de Ivan se busca el mail del Escuadrón que propuso el PR (sin hilo).
DIAS_PROPUESTA = 30
# Lo que queda en el AuditLog: cada mail aplicado (por su id, con su Message-ID), cada uno que no se aplicó (con el
# motivo) y cada mail del Escuadrón que salió por la plataforma (la ruta /escuadron/correo/enviar; con el PR de su
# pie y su Message-ID, si los tiene).
ACCION = "escuadron.decision.por_correo"
ACCION_RECHAZADA = "escuadron.decision.por_correo.rechazada"
CORREO_ENVIADO = "escuadron.correo.enviado"
# El candado de aplicar (pg_advisory_xact_lock): dos vueltas con el mismo mail no lo ponen dos veces.
_CANDADO = 22_12_2026_01
# Las pruebas cambian esto por un transporte de httpx que hace de Resend (sin red).
_transporte: httpx.AsyncBaseTransport | None = None


class NoSeAplica(Exception):
    """El mail no decide nada (o no se pudo mirar): el motivo, en castellano, y el código HTTP de la ruta."""

    def __init__(self, motivo: str, codigo: int = 422):
        super().__init__(motivo)
        self.motivo = motivo
        self.codigo = codigo


# ---------------------------------------------------------------------------
# Lo puro: el remitente, lo que escribió y de qué PR habla (las mismas reglas que correo.py)
# ---------------------------------------------------------------------------

def _correo(texto: str | None) -> str:
    return "".join(str(texto or "").split()).lower()


def direccion(valor: str | None) -> str:
    """La dirección de «Nombre <a@b>» o «a@b», en minúsculas. Vacía si no hay exactamente una, o si el nombre
    visible trae otra dirección o «<» «>» (así se disfraza un remitente: «"<ivan@…>" <otro@…>»). Como
    `_direccion` de correo.py. Pura."""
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


_CITA = re.compile(
    r"^\s*(.*(escribió|wrote):|-{2,}\s*(Mensaje original|Original Message)\s*-{2,}|_{8,}|De:\s.+|From:\s.+)\s*$",
    re.IGNORECASE,
)
_PIE_CELULAR = re.compile(r"^\s*(Obtener Outlook para|Get Outlook for|Enviado desde mi|Sent from my)", re.IGNORECASE)
_PARTIDA = re.compile(r"^\s*(El|On)\s")


def texto_nuevo(texto: str | None) -> str:
    """Lo que escribió la persona, sin lo citado de mails anteriores (como correo.py). Pura."""
    salida: list[str] = []
    for linea in (texto or "").replace("\r", "").splitlines():
        if _CITA.match(linea) or linea.lstrip().startswith(">"):
            # Gmail a veces parte «El jue, ... <x@y> escribió:» en dos líneas.
            if salida and _PARTIDA.match(salida[-1]) and re.search(r"(escribió|wrote):\s*$", linea):
                salida.pop()
            break
        if not _PIE_CELULAR.match(linea):
            salida.append(linea)
    return "\n".join(salida).strip()


_UNA_DIRECCION = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


def autor_citado(texto: str | None) -> str:
    """La dirección de quien escribió el mail que viene citado: la de la cabecera de la cita («El lun, …, Clara
    <x@y> escribió:», o «De: …» de Outlook), en minúsculas. Vacía si no hay cabecera o no trae una dirección. Pura."""
    lineas = (texto or "").replace("\r", "").splitlines()
    for i, linea in enumerate(lineas):
        if linea.lstrip().startswith(">"):
            return ""
        if not _CITA.match(linea):
            continue
        cabecera = [linea]
        if i and _PARTIDA.match(lineas[i - 1]):
            cabecera.insert(0, lineas[i - 1])
        # «-----Mensaje original-----» o la raya de Outlook: el «De:» viene en los renglones de abajo.
        cabecera += [x for x in lineas[i + 1:i + 3] if re.match(r"^\s*(De|From):\s", x, re.IGNORECASE)]
        hallada = _UNA_DIRECCION.search(" ".join(cabecera))
        return hallada.group(0).lower() if hallada else ""
    return ""


def sin_etiquetas(html_: str | None) -> str:
    """El texto de un mail que llegó solo en HTML: sin etiquetas, un renglón por bloque. Pura."""
    t = re.sub(r"(?is)<(script|style|head)\b.*?</\1>|<!--.*?-->", " ", html_ or "")
    t = re.sub(r"\s+", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|tr|h[1-6]|blockquote)>", "\n", t)
    return _html.unescape(re.sub(r"<[^>]+>", "", t))


def _cita_en_html(html_: str | None) -> str:
    """Un mail que vino solo en HTML, como texto: la primera cita (<blockquote>) arranca con «>», así texto_nuevo
    la corta aunque no traiga la cabecera «… escribió:». Pura."""
    return sin_etiquetas(re.sub(r"(?i)<blockquote\b", "<br>&gt; <blockquote", html_ or "", count=1))


# Las palabras clave, como ok-por-mail.yml: la primera línea sin tildes, mayúsculas, comillas ni signos.
PALABRAS = {"a pruebas": "a_pruebas", "a produccion": "a_produccion", "no": "no"}
_SIGNOS = re.compile(r"[«»\"'“”‘’`*_.!¡?¿:,;]")


def _normal(linea: str) -> str:
    sin_tildes = "".join(c for c in unicodedata.normalize("NFD", linea) if not unicodedata.combining(c))
    return " ".join(_SIGNOS.sub(" ", sin_tildes.lower()).split())


def primera_linea(texto: str | None) -> str:
    """La primera línea que no está vacía. Pura."""
    return next((x.strip() for x in (texto or "").splitlines() if x.strip()), "")


def palabra_clave(nuevo: str | None) -> str | None:
    """La decisión («a_pruebas», «a_produccion» o «no») si la primera línea no vacía de lo que escribió es SOLO la
    palabra clave; si no, None. Pura."""
    return PALABRAS.get(_normal(primera_linea(nuevo)))


_PR = re.compile(r"(?:PR #|/pull/)(\d+)")
# El pie del informe de cada noche y del mail de un pedido construido (skill correo-del-equipo, «El informe de cada
# noche»): «[Ver el detalle (PR #N)](https://github.com/…/pull/N)».
_PIE_DEL_INFORME = re.compile(r"Ver el detalle \(PR #(\d+)\)", re.IGNORECASE)
_PIE_CON_LINK = re.compile(r"\[\s*Ver el detalle \(PR #(\d+)\)\s*\]\(\s*([^)\s]*)\s*\)", re.IGNORECASE)
_LINK_HTML = re.compile(r"(?is)<a\b[^>]*?\bhref\s*=\s*([\"'])(.*?)\1[^>]*>(.*?)</a\s*>")
_PULL = re.compile(r"/pull/(\d+)(?:[/?#]|$)")
# El mail del plan de un pedido de cambio: su asunto y su primera línea son «Plan del pedido #N · …».
_PLAN_DEL_PEDIDO = re.compile(r"^[^\w\n]*plan del pedido #(\d+)\s*·", re.IGNORECASE | re.MULTILINE)
_PREFIJO_RESPUESTA = re.compile(r"^\s*(?:(?:re|rv|fw|fwd)\s*:\s*|\[[^\]\n]{1,40}\]\s*)+", re.IGNORECASE)


def _de_corrido(texto: str | None) -> str:
    """El mail en un solo renglón, sin las marcas de cita: así un pie que el programa de correo partió en dos
    («Ver el\\n> detalle (PR #12)») se encuentra igual. Pura."""
    return " ".join(re.sub(r"^\s*(?:>\s?)+", "", x) for x in (texto or "").replace("\r", "").splitlines()).strip()


def prs_citados(asunto: str | None, texto: str | None) -> list[int]:
    """Todos los PR que se nombran en el asunto y en el mail (lo citado también), sin repetir, en orden. Pura."""
    vistos: list[int] = []
    for m in _PR.finditer(f"{asunto or ''}\n{texto or ''}\n{_de_corrido(texto)}"):
        if (n := int(m.group(1))) not in vistos:
            vistos.append(n)
    return vistos


def prs_de_los_pies(texto: str | None) -> set[int]:
    """Los PR de los pies de informe que vienen en el mail («Ver el detalle (PR #N)»). Pura."""
    return {int(m.group(1)) for m in _PIE_DEL_INFORME.finditer(_de_corrido(texto))}


def pr_del_pie(texto: str | None) -> int | None:
    """El PR del pie de un mail del Escuadrón, si tiene uno solo. Pura."""
    prs = prs_de_los_pies(texto)
    return prs.pop() if len(prs) == 1 else None


def _pr_del_link(url: str | None) -> int | None:
    m = _PULL.search(_html.unescape(url or "").strip())
    return int(m.group(1)) if m else None


def pr_del_mail_que_sale(texto: str | None, html_: str | None = None) -> int | None:
    """El PR del pie de un mail del Escuadrón que sale por la plataforma (el informe de la noche, el de un pedido
    construido): lo guarda la ruta que manda los mails, así una respuesta de Ivan se reconoce por In-Reply-To. Solo
    si todo dice lo mismo (la revisión del 22/12/2026: la plataforma miraba el texto e Ivan lee el HTML, así que un
    mail con un PR en cada parte hacía que su «A PRODUCCIÓN» publicara otro): un solo PR en los pies del texto, el
    mismo en los del HTML (si lo tiene) y los links de esos pies a ese mismo PR. Si no, None (no se guarda). Pura."""
    pr = pr_del_pie(texto)
    if pr is None:
        return None
    for m in _PIE_CON_LINK.finditer(_de_corrido(texto)):
        if int(m.group(1)) != pr or _pr_del_link(m.group(2)) != pr:
            return None
    if html_ and html_.strip():
        if prs_de_los_pies(sin_etiquetas(html_)) != {pr}:
            return None
        for m in _LINK_HTML.finditer(html_):
            pies = prs_de_los_pies(sin_etiquetas(m.group(3)))
            if pies and (pies != {pr} or _pr_del_link(m.group(2)) != pr):
                return None
    return pr


def es_respuesta_a_un_plan(asunto: str | None, texto: str | None) -> bool:
    """Si contesta el mail del plan de un pedido («Plan del pedido #N · …», en el asunto o citado). Pura."""
    return bool(_PLAN_DEL_PEDIDO.search(f"{_PREFIJO_RESPUESTA.sub('', asunto or '')}\n{texto or ''}"))


def _lista(prs) -> str:
    return ", ".join(f"#{p}" for p in sorted(prs))


NO_SOLO_AL_INFORME = ("«NO» cierra el PR: por mail vale solo si Ivan contesta directamente un mail del Escuadrón "
                      "sobre ese PR (el informe, el «☀️ Pedido #N» o una respuesta del Escuadrón en ese hilo). Un «no» "
                      "suelto puede ser la respuesta a cualquier otra pregunta. Preguntale con palabras, o que toque "
                      "«No» en la pizarra.")


def pr_del_mail(numero: int, asunto: str | None, texto: str | None, pr_del_padre: int | None = None,
                prs_de_referencias: set[int] | frozenset[int] = frozenset(), *, decision: str,
                contesta_al_escuadron: bool = False) -> None:
    """Que el mail sea sobre el PR `numero`; si no, NoSeAplica con el porqué. Pura.

    Los mails del Escuadrón los dice el AuditLog de /escuadron/correo/enviar, con el Message-ID entero (hilo_del_mail):
    `pr_del_padre` es el PR del mail del Escuadrón al que contesta (In-Reply-To), `prs_de_referencias` los de todos
    los del hilo (References) y `contesta_al_escuadron` si contesta directamente un mail del Escuadrón (tenga PR o no).
    Un pie «Ver el detalle (PR #N)» citado lo puede escribir cualquiera del hilo: no dice de qué PR habla, solo puede
    contradecir (la revisión del 22/12/2026).

    1. Si contesta un mail del Escuadrón con PR, es ese PR, y lo citado no trae el pie de otro.
    2. Si no, pero el hilo tiene mails del Escuadrón con PR, tiene que ser uno solo, ese, y lo citado no puede traer
       el pie de un PR que el Escuadrón no mandó en ese hilo.
    3. «NO» cierra el PR: solo contestando un mail del Escuadrón (1, o 2 si el padre es del Escuadrón).
    4. Si no hay mails del Escuadrón y contesta el plan de un pedido, no: el plan no está construido (skill
       correo-del-equipo, punto 0) y un PR que nombre el plan (en Riesgos, por ejemplo) no es el del pedido.
    5. Si no, el PR tiene que ser el único que nombra el hilo (como `pr_citado` de correo.py): una palabra clave no
       se aplica a un PR adivinado.
    """
    pies = prs_de_los_pies(texto)
    if pr_del_padre:
        if pies and pies != {pr_del_padre}:
            raise NoSeAplica(f"Ese mail responde al informe del PR #{pr_del_padre}, pero lo que trae citado es el pie "
                             f"de {_lista(pies)}: no cierra. Preguntale a Ivan con palabras de cuál habla.")
        if pr_del_padre != numero:
            raise NoSeAplica(f"Ese mail responde al informe del PR #{pr_del_padre}, no al #{numero}.")
        return
    informes = set(prs_de_referencias)
    if informes:
        if pies - informes:
            raise NoSeAplica(f"Lo citado trae el pie de {_lista(pies - informes)}, que el Escuadrón no mandó en este "
                             "hilo: no se sabe de qué PR habla. Preguntale a Ivan con palabras.")
        if decision == "no" and not contesta_al_escuadron:
            raise NoSeAplica(NO_SOLO_AL_INFORME)
        if informes == {numero}:
            return
        if numero in informes:
            raise NoSeAplica(f"El hilo trae los informes de varios PR ({_lista(informes)}): no se sabe a cuál le "
                             "contesta Ivan. Preguntale con palabras.")
        raise NoSeAplica(f"Ese mail es del hilo del informe del PR {_lista(informes)}, no del #{numero}.")
    if decision == "no":
        raise NoSeAplica(NO_SOLO_AL_INFORME)
    if es_respuesta_a_un_plan(asunto, texto):
        raise NoSeAplica("Ese mail contesta el plan de un pedido, que todavía no está construido: las palabras clave "
                         "son para cuando está hecho (el mail «☀️ Pedido #N» o el informe de la noche). Al plan se le "
                         "contesta con palabras.")
    citados = prs_citados(asunto, texto)
    if citados == [numero]:
        return
    if numero in citados:
        raise NoSeAplica(f"En el hilo se nombran varios PR ({_lista(citados)}) y no hay un informe que diga cuál: no "
                         "se aplica a un PR adivinado. Preguntale a Ivan con palabras de cuál habla.")
    raise NoSeAplica(f"El mail no nombra el PR #{numero} ni responde a su informe: no se sabe que hable de ese.")


def _momento(valor) -> datetime | None:
    """La fecha de Resend («2026-12-22T13:05:11.123Z», «2026-12-22 13:05:11.123+00»), con su zona. Pura."""
    if isinstance(valor, datetime):
        return valor if valor.tzinfo else valor.replace(tzinfo=timezone.utc)
    t = str(valor or "").strip().replace("Z", "+00:00")
    if re.search(r"[+-]\d{2}$", t):
        t += ":00"
    try:
        m = datetime.fromisoformat(t)
    except ValueError:
        return None
    return m if m.tzinfo else m.replace(tzinfo=timezone.utc)


def fecha_de_la_cabecera(valor: str | None) -> datetime | None:
    """La cabecera Date del mail («Tue, 22 Dec 2026 06:00:00 -0300»), con su zona; None si no se entiende. Pura."""
    try:
        m = parsedate_to_datetime(str(valor or "").strip())
    except (TypeError, ValueError, IndexError):
        return None
    if m is None:
        return None
    return m if m.tzinfo else m.replace(tzinfo=timezone.utc)


def _cabecera(d: dict, nombre: str) -> str:
    """Una cabecera del mail como la da Resend (`headers`, sin importar mayúsculas), como texto. Pura."""
    h = d.get("headers")
    if not isinstance(h, dict):
        return ""
    for clave, valor in h.items():
        if str(clave).lower() != nombre:
            continue
        if isinstance(valor, list):
            return " ".join(str(x) for x in valor)
        return valor if isinstance(valor, str) else ""
    return ""


_MESSAGE_ID = re.compile(r"<[^<>\s]{1,300}>")


def message_id_de(d: dict) -> str:
    """El Message-ID del mail («<…>»), el de Resend o el de la cabecera; vacío si no tiene uno que se entienda. Pura."""
    for valor in (d.get("message_id"), _cabecera(d, "message-id")):
        hallado = _MESSAGE_ID.search(str(valor or ""))
        if hallado:
            return hallado.group(0)
    return ""


@dataclass(frozen=True)
class MailDeIvan:
    """Un mail que Ivan mandó de verdad, reciente, con una palabra clave sola en la primera línea."""
    id: str
    decision: str
    # Cuándo lo escribió: lo más viejo entre la fecha firmada (Date) y la de Resend. Con esto se mira el plazo y
    # cuál de sus decisiones es la más nueva.
    cuando: datetime
    # Cuándo llegó a Resend (created_at).
    llego: datetime
    asunto: str
    # Todo el mail como texto (lo citado también): para ver de qué PR habla.
    texto: str
    en_respuesta_a: str
    referencias: str
    message_id: str = ""
    # Lo que queda en el AuditLog, para investigar después (la revisión del 22/12/2026).
    fecha_firmada: datetime | None = None
    remitente: str = ""
    dmarc: str = ""


def leer_mail_de_ivan(d: dict, correos_de_ivan: set[str], ahora: datetime) -> MailDeIvan:
    """Lo que dijo Resend de un mail recibido, mirado como lo mira correo.py (de_confianza y la primera línea): que
    sea de Ivan, verificado, reciente, con un Message-ID y con una palabra clave sola en la primera línea. Si no,
    NoSeAplica. Pura."""
    de = direccion(d.get("from"))
    if not de or de not in {c for c in correos_de_ivan if c}:
        raise NoSeAplica("Ese mail no es de Ivan: las palabras clave valen solo si las escribe él (las de cualquier "
                         "otra persona no mueven nada). Contestale que eso lo decide Ivan.")
    sender = _cabecera(d, "sender").strip()
    if sender and direccion(sender) != de:
        raise NoSeAplica("Ese mail se mandó «en nombre de» otra dirección: no se sabe que sea de Ivan.")
    auth = d.get("authentication") if isinstance(d.get("authentication"), dict) else {}
    dmarc = str(auth.get("dmarc", "")).lower()
    if dmarc != "pass":
        raise NoSeAplica("Resend no pudo comprobar que el mail venga de verdad de la casilla de Ivan (DMARC): no "
                         "cuenta. Que lo conteste de nuevo desde su casilla.")
    llego = _momento(d.get("created_at"))
    if llego is None:
        raise NoSeAplica("No se sabe cuándo llegó ese mail (Resend no dio la fecha): no se aplica.")
    if llego - ahora > TOLERANCIA_RELOJ:
        raise NoSeAplica("Ese mail tiene una fecha del futuro: no se aplica.")
    mid = message_id_de(d)
    if not mid:
        raise NoSeAplica("Resend no dio el Message-ID de ese mail: no se puede saber si es un reenvío de uno que ya "
                         "decidió. No se aplica.")
    # La fecha que firmó Gmail (Date va en el DKIM): un mail viejo que alguien vuelve a entregar llega con la fecha de
    # hoy en Resend, pero con su Date de siempre.
    firmada = fecha_de_la_cabecera(_cabecera(d, "date"))
    cuando = min(llego, firmada) if firmada is not None else llego
    if ahora - cuando > timedelta(days=MAX_DIAS):
        raise NoSeAplica(f"Ese mail es del {cuando.astimezone(URUGUAY):%d/%m}: tiene más de {MAX_DIAS} días. Si "
                         "todavía vale, que Ivan lo conteste de nuevo.")
    crudo = d.get("text") if isinstance(d.get("text"), str) else ""
    html_ = d.get("html") if isinstance(d.get("html"), str) else ""
    nuevo = texto_nuevo(crudo if crudo.strip() else _cita_en_html(html_))
    clave = palabra_clave(nuevo)
    if clave is None:
        raise NoSeAplica("La primera línea de lo que escribió Ivan no es una palabra clave sola (A PRUEBAS, A "
                         "PRODUCCIÓN o NO): no se aplica nada. Preguntale qué quiere hacer, con palabras.")
    return MailDeIvan(id=str(d.get("id") or ""), decision=clave, cuando=cuando, llego=llego,
                      asunto=str(d.get("subject") or ""), texto=crudo if crudo.strip() else sin_etiquetas(html_),
                      en_respuesta_a=_cabecera(d, "in-reply-to"), referencias=_cabecera(d, "references"),
                      message_id=mid, fecha_firmada=firmada, remitente=de, dmarc=dmarc)


def verificar(d: dict, correos_de_ivan: set[str], decision: str, ahora: datetime) -> MailDeIvan:
    """leer_mail_de_ivan, y que la palabra clave sea la que dice la rutina. Pura."""
    mail = leer_mail_de_ivan(d, correos_de_ivan, ahora)
    if mail.decision != decision:
        dicho = escuadron_pizarra.DICHO
        raise NoSeAplica(f"Ivan escribió «{dicho[mail.decision]}», no «{dicho.get(decision, decision)}».")
    return mail


def huella(message_id: str | None) -> str:
    """La huella del Message-ID entero (en minúsculas), como la guarda el AuditLog de los mails que salen: así se
    compara entero, dominio incluido, sin guardar nada con «@» (el AuditLog de /escuadron/correo/enviar va sin
    direcciones). Vacía si no hay Message-ID. Pura."""
    t = (message_id or "").strip().lower()
    return hashlib.sha256(t.encode("utf-8")).hexdigest()[:40] if t else ""


def ids_de_cabecera(valor: str | None, tope: int = 50) -> list[str]:
    """Los Message-ID enteros («<uuid@dominio>», en minúsculas) de una cabecera In-Reply-To o References, sin
    repetir. Enteros: un tercero del hilo podía mandar un mail con el uuid de un informe y otro dominio, y la
    respuesta de Ivan a ese mail se tomaba como respuesta al informe (la revisión del 22/12/2026). Pura."""
    ids: list[str] = []
    for m in _MESSAGE_ID.findall(valor or "")[:tope]:
        i = m.strip().lower()
        if i not in ids:
            ids.append(i)
    return ids


# ---------------------------------------------------------------------------
# Lo que toca la red y la base
# ---------------------------------------------------------------------------

SIN_CLAVE = ("El servidor no tiene una clave de Resend para leer los mails recibidos (RESEND_RECIBIDOS_API_KEY o "
             "RESEND_API_KEY en Render): no se puede comprobar el mail de Ivan. Avisale a Ivan.")
CLAVE_SIN_PERMISO = ("La clave de Resend del servidor no deja leer los mails recibidos (hace falta una con acceso "
                     "completo en RESEND_RECIBIDOS_API_KEY, en Render). Avisale a Ivan.")
# Un 404 del servidor por un id que la rutina acaba de leer con su clave: casi siempre, la clave de Render es de otra
# cuenta de Resend (la revisión del 22/12/2026). Es 503: la rutina no lo marca y lo reintenta cuando se arregle.
NO_LO_ENCUENTRA = ("Resend no encuentra ese mail con la clave del servidor. Si el id es el que dio `correo.py leer`, "
                   "la clave de Render (RESEND_RECIBIDOS_API_KEY o RESEND_API_KEY) es de otra cuenta de Resend que la "
                   "que recibe los mails del Escuadrón: avisale a Ivan que la cambie. No lo marques como procesado.")
SIN_CORREOS_DE_IVAN = ("Falta QUIEN_PUBLICA_CORREOS en Render (las direcciones desde las que escribe Ivan, separadas "
                       "por coma): sin eso el servidor no sabe qué mail es suyo. Avisale a Ivan.")


def _clave_de_resend() -> str:
    return (settings.RESEND_RECIBIDOS_API_KEY or "").strip() or (settings.RESEND_API_KEY or "").strip()


async def _pedir_a_resend(ruta: str) -> httpx.Response:
    clave = _clave_de_resend()
    if not clave:
        raise NoSeAplica(SIN_CLAVE, 503)
    try:
        async with httpx.AsyncClient(timeout=PLAZO_RESEND_S, transport=_transporte) as cliente:
            r = await cliente.get(f"{API_RESEND}{ruta}",
                                  headers={"Authorization": f"Bearer {clave}", "User-Agent": "core-tienda"})
    except httpx.HTTPError as exc:
        logger.warning("decision por mail: Resend no contestó (%s)", type(exc).__name__)
        raise NoSeAplica(f"Resend no contestó ({type(exc).__name__}): probá en la próxima vuelta.", 502) from None
    if r.status_code in (401, 403):
        raise NoSeAplica(CLAVE_SIN_PERMISO, 503)
    return r


async def leer_de_resend(correo_id: str) -> dict:
    """El mail recibido, tal cual lo da Resend (GET /emails/receiving/{id}). El id ya viene validado (letras,
    números y guiones)."""
    r = await _pedir_a_resend(f"/emails/receiving/{correo_id}")
    if r.status_code == 404:
        raise NoSeAplica(NO_LO_ENCUENTRA, 503)
    if r.status_code >= 400:
        raise NoSeAplica(f"Resend respondió {r.status_code}: probá en la próxima vuelta.", 502)
    try:
        d = r.json()
    except ValueError:
        d = None
    if not isinstance(d, dict) or (d.get("id") and str(d.get("id")) != correo_id):
        raise NoSeAplica("Resend contestó algo que no es ese mail: probá en la próxima vuelta.", 502)
    return d


_ID_DE_RESEND = re.compile(escuadron_pizarra.PATRON_CORREO_ID)


async def listar_recibidos(desde: datetime) -> list[dict]:
    """Los mails recibidos (GET /emails/receiving, de a 100, del más nuevo al más viejo) que llegaron desde `desde`,
    hasta PAGINAS_RECIBIDOS páginas: lo que da la lista (id, from, subject, created_at), sin el texto."""
    salida: list[dict] = []
    despues = ""
    for _ in range(PAGINAS_RECIBIDOS):
        r = await _pedir_a_resend("/emails/receiving?limit=100" + (f"&after={despues}" if despues else ""))
        if r.status_code >= 400:
            raise NoSeAplica(f"Resend respondió {r.status_code} al listar los mails: probá en la próxima vuelta.", 502)
        try:
            lote = r.json()
        except ValueError:
            lote = None
        if not isinstance(lote, dict):
            raise NoSeAplica("Resend contestó algo que no es la lista de mails: probá en la próxima vuelta.", 502)
        datos = [m for m in (lote.get("data") or []) if isinstance(m, dict)]
        viejo = False
        for m in datos:
            c = _momento(m.get("created_at"))
            if c is not None and c < desde:
                viejo = True
                continue
            salida.append(m)
        ultimo = str(datos[-1].get("id") or "") if datos else ""
        if viejo or not lote.get("has_more") or not _ID_DE_RESEND.fullmatch(ultimo):
            break
        despues = ultimo
    return salida


async def quien_publica(db):
    """La cuenta de Ivan (settings.QUIEN_PUBLICA_ID: superadmin y activa) y las direcciones desde las que escribe:
    solo las de settings.QUIEN_PUBLICA_CORREOS (Render). La de su cuenta en la base no: un superadmin la puede
    cambiar sin cerrarle la sesión, y con eso decidiría a su nombre (la revisión del 22/12/2026)."""
    from app.models.user import User  # noqa: PLC0415

    ivan = await db.get(User, settings.QUIEN_PUBLICA_ID)
    if ivan is None or not ivan.is_active or not escuadron_pizarra.es_quien_publica(ivan):
        raise NoSeAplica("La cuenta de quien publica (QUIEN_PUBLICA_ID) no está activa: no se puede decidir a su "
                         "nombre. Avisale a Ivan.", 503)
    correos = {c for c in (_correo(x) for x in (settings.QUIEN_PUBLICA_CORREOS or "").split(",")) if c.count("@") == 1}
    if not correos:
        raise NoSeAplica(SIN_CORREOS_DE_IVAN, 503)
    return ivan, correos


def _pr_de(details) -> int | None:
    try:
        pr = (details or {}).get("pr")
    except AttributeError:
        return None
    return pr if isinstance(pr, int) and not isinstance(pr, bool) and pr > 0 else None


@dataclass(frozen=True)
class MailDelEscuadron:
    """Un mail del Escuadrón que salió por la plataforma (el AuditLog de /escuadron/correo/enviar)."""
    id: str
    pr: int | None
    cuando: datetime | None
    asunto: str


@dataclass(frozen=True)
class Hilo:
    """Los mails del Escuadrón del hilo de un mail de Ivan, reconocidos por el Message-ID entero."""
    # El que contesta directamente (In-Reply-To), si es del Escuadrón.
    padre: MailDelEscuadron | None = None
    # Todos los del Escuadrón del hilo (References y el padre).
    mails: tuple[MailDelEscuadron, ...] = field(default_factory=tuple)

    @property
    def prs(self) -> set[int]:
        return {m.pr for m in self.mails if m.pr is not None}


def _como_mail_del_escuadron(resource_id, details, creado) -> MailDelEscuadron:
    d = details if isinstance(details, dict) else {}
    return MailDelEscuadron(id=str(resource_id or ""), pr=_pr_de(d), cuando=_momento(creado) if creado else None,
                            asunto=str(d.get("asunto") or ""))


async def hilo_del_mail(db, en_respuesta_a: str, referencias: str) -> Hilo:
    """De los mails del Escuadrón que salieron por la plataforma (el AuditLog de /escuadron/correo/enviar, con la
    huella de su Message-ID y el PR de su pie): el que contesta este (In-Reply-To) y los de todo el hilo
    (References). Se compara el Message-ID entero, dominio incluido (por su huella)."""
    padre = ids_de_cabecera(en_respuesta_a, tope=1)
    todos = list(dict.fromkeys(padre + ids_de_cabecera(referencias)))
    if not todos:
        return Hilo()
    cortos = list(dict.fromkeys(email_service.id_para_el_archivo(i)[:255] for i in todos))
    filas = (await db.execute(
        select(AuditLog.resource_id, AuditLog.details, AuditLog.created_at)
        .where(AuditLog.action == CORREO_ENVIADO, AuditLog.resource_id.in_(cortos))
    )).all()
    por_huella = {huella(i): i for i in todos}
    por_id: dict[str, MailDelEscuadron] = {}
    for rid, details, creado in filas:
        mid = por_huella.get(str(details.get("mid") or "")) if isinstance(details, dict) else None
        if mid is not None:
            por_id[mid] = _como_mail_del_escuadron(rid, details, creado)
    return Hilo(padre=por_id.get(padre[0]) if padre else None,
                mails=tuple(por_id[i] for i in todos if i in por_id))


async def propuesta_del_pr(db, numero: int, mail: MailDeIvan, hilo: Hilo) -> MailDelEscuadron | None:
    """El mail del Escuadrón con ese PR que vio Ivan: al que contesta; si no, el más nuevo de ese PR en el hilo; si
    no, el más nuevo de ese PR que salió antes de su mail (DIAS_PROPUESTA). None si el Escuadrón nunca lo mandó."""
    if hilo.padre is not None and hilo.padre.pr == numero:
        return hilo.padre
    del_hilo = [m for m in hilo.mails if m.pr == numero]
    if del_hilo:
        return max(del_hilo, key=lambda m: m.cuando or datetime.min.replace(tzinfo=timezone.utc))
    fila = (await db.execute(
        select(AuditLog.resource_id, AuditLog.details, AuditLog.created_at)
        .where(AuditLog.action == CORREO_ENVIADO, AuditLog.details["pr"].as_string() == str(int(numero)),
               AuditLog.created_at <= mail.llego + TOLERANCIA_RELOJ,
               AuditLog.created_at >= mail.cuando - timedelta(days=DIAS_PROPUESTA))
        .order_by(AuditLog.created_at.desc()).limit(1)
    )).first()
    return _como_mail_del_escuadron(*fila) if fila is not None else None


def corte_de(mail: MailDeIvan, propuesta: MailDelEscuadron | None) -> datetime:
    """Hasta dónde vio Ivan el PR: cuando salió el mail del Escuadrón que contestó (con MARGEN_CORTE de aire), nunca
    después de su propio mail. Sin ese mail, la hora del suyo. Pura."""
    if propuesta is None or propuesta.cuando is None:
        return mail.cuando
    return min(mail.cuando, propuesta.cuando + MARGEN_CORTE)


def _nuestra_direccion() -> str:
    """La dirección de la que salen los mails del Escuadrón (la de la plataforma); vacía si no está configurada."""
    try:
        return email_service._direccion_del_remitente().lower()
    except RuntimeError:
        return ""


def contesta_a_otra_persona(mail: MailDeIvan, correos_de_ivan: set[str]) -> bool:
    """Si lo citado es el mail de otra persona (ni del Escuadrón ni de Ivan): un tercero del hilo puede ponerle a su
    mail el Message-ID de un informe, y la respuesta de Ivan a ese mail parecería la del informe (la revisión del
    22/12/2026). Sin cabecera de cita, o sin saber nuestra dirección, no se sabe: False."""
    autor = autor_citado(mail.texto)
    nuestra = _nuestra_direccion()
    return bool(autor and nuestra) and autor not in correos_de_ivan | {nuestra}


async def _message_id_usado(db, message_id: str):
    return (await db.execute(
        select(AuditLog.resource_id).where(AuditLog.action == ACCION,
                                           AuditLog.details["message_id"].as_string() == message_id)
        .limit(1)
    )).first()


async def _ya_aplicado(db, correo_id: str):
    return (await db.execute(
        select(AuditLog.details).where(AuditLog.action == ACCION, AuditLog.resource_id == correo_id)
        .order_by(AuditLog.id).limit(1)
    )).first()


YA_DECIDIO = ("Ese mail de Ivan ya decidió una vez (llegó de nuevo, con otro id de Resend pero el mismo Message-ID): "
              "un mail decide una sola vez. Si Ivan quiere decidir de nuevo, que conteste otra vez.")


async def _lo_de_la_primera_vez(db, fila_audit, decision: str, numero: int):
    from app.models.pizarra_escuadron import PizarraEscuadron  # noqa: PLC0415

    d = fila_audit[0] or {}
    if d.get("pr") != numero or d.get("decision") != decision:
        dicho = escuadron_pizarra.DICHO.get(d.get("decision"), d.get("decision"))
        raise NoSeAplica(f"Ese mail ya se usó para el PR #{d.get('pr')} («{dicho}»): un mail decide una sola vez.")
    fila = await db.get(PizarraEscuadron, d.get("fila")) if isinstance(d.get("fila"), int) else None
    if fila is None:
        raise NoSeAplica("Ese mail ya se aplicó, pero su tarjeta ya no está en la pizarra.")
    return fila


async def _titulo_del_pr(db, numero: int) -> str:
    """El título del PR, de la biblioteca de la oficina (la tabla del archivo, si ya lo trajo de GitHub)."""
    from app.models.escuadron_archivo import EscuadronArchivo  # noqa: PLC0415

    titulo = (await db.execute(
        select(EscuadronArchivo.titulo).where(EscuadronArchivo.clave == f"pr:{numero}").limit(1)
    )).scalar()
    return " ".join(str(titulo or "").split())


def _sin_prefijo(asunto: str | None) -> str:
    return " ".join(_PREFIJO_RESPUESTA.sub("", asunto or "").split())


async def _habla_del_pr(db, otro: MailDeIvan, numero: int, mail: MailDeIvan) -> bool:
    """Si otro mail de Ivan es sobre el mismo PR: del mismo hilo (mismo asunto), de un mail del Escuadrón con ese PR,
    o lo nombra."""
    if _sin_prefijo(otro.asunto).lower() == _sin_prefijo(mail.asunto).lower():
        return True
    hilo = await hilo_del_mail(db, otro.en_respuesta_a, otro.referencias)
    return numero in hilo.prs or numero in prs_citados(otro.asunto, otro.texto)


async def palabra_mas_nueva(db, mail: MailDeIvan, correos_de_ivan: set[str], numero: int,
                            ahora: datetime) -> MailDeIvan | None:
    """El mail de Ivan más nuevo que este con una palabra clave sobre ese PR, si dice otra cosa (None si no hay, o si
    dice lo mismo). La rutina elige qué mail pasa: así no puede pasar el «A PRODUCCIÓN» de las 9 y guardarse el «NO»
    de las 9:30 (la revisión del 22/12/2026). Mira los recibidos desde este mail y abre hasta TOPE_MAS_NUEVOS de
    Ivan, del más nuevo al más viejo."""
    candidatos: list[tuple[datetime, str]] = []
    for m in await listar_recibidos(mail.llego):
        id_ = str(m.get("id") or "")
        c = _momento(m.get("created_at"))
        if (id_ == mail.id or c is None or c <= mail.llego or not _ID_DE_RESEND.fullmatch(id_)
                or direccion(m.get("from")) not in correos_de_ivan):
            continue
        candidatos.append((c, id_))
    for _, id_ in sorted(candidatos, reverse=True)[:TOPE_MAS_NUEVOS]:
        await asyncio.sleep(PAUSA_RESEND_S)
        try:
            otro = leer_mail_de_ivan(await leer_de_resend(id_), correos_de_ivan, ahora)
        except NoSeAplica as exc:
            if exc.codigo != 422:
                raise
            continue
        # Un reenvío de uno viejo trae su fecha firmada: no es más nuevo.
        if otro.cuando <= mail.cuando or otro.message_id == mail.message_id:
            continue
        if await _habla_del_pr(db, otro, numero, mail):
            return otro if otro.decision != mail.decision else None
    return None


ESCRIBIO_DESPUES = ("Ivan escribió después «{d}» sobre ese PR (el {cuando}, el mail {id}): vale ese, el más nuevo. "
                    "Pasá ese mail con su palabra.")


@dataclass
class Aplicada:
    fila: object
    # Si este mail se aplicó ahora (False: ya se había aplicado, la rutina lo volvió a leer).
    nueva: bool
    # Si se armó la tarjeta (el PR no tenía: los de la noche).
    tarjeta_nueva: bool = False


def _iso(m: datetime | None) -> str | None:
    return m.isoformat() if m is not None else None


async def aplicar(db, agente, correo_id: str, decision: str, numero: int, pedido_id: int | None = None,
                  ahora: datetime | None = None) -> Aplicada:
    """La palabra clave de Ivan del mail `correo_id`, como decisión en la tarjeta del PR `numero` (ver el docstring
    del módulo). NoSeAplica si no cierra."""
    try:
        correo_id = escuadron_pizarra.validar_correo_id(correo_id)
    except ValueError as exc:
        raise NoSeAplica(str(exc)) from None
    if decision not in escuadron_pizarra.DICHO:
        raise NoSeAplica("La decisión es a_pruebas, a_produccion o no.")
    if (ya := await _ya_aplicado(db, correo_id)) is not None:
        return Aplicada(await _lo_de_la_primera_vez(db, ya, decision, numero), nueva=False)
    ivan, correos = await quien_publica(db)
    ahora = ahora or datetime.now(timezone.utc)
    # Se suelta la conexión mientras se lee Resend. Commit y no rollback: el rollback vencería las cuentas.
    await db.commit()
    mail = verificar(await leer_de_resend(correo_id), correos, decision, ahora)
    if await _message_id_usado(db, mail.message_id) is not None:
        raise NoSeAplica(YA_DECIDIO)
    hilo = await hilo_del_mail(db, mail.en_respuesta_a, mail.referencias)
    if hilo.mails and contesta_a_otra_persona(mail, correos):
        raise NoSeAplica("Lo que Ivan contesta es el mail de otra persona, no uno del Escuadrón: no se sabe que hable "
                         "del PR. Preguntale con palabras.")
    pr_del_mail(numero, mail.asunto, mail.texto, hilo.padre.pr if hilo.padre else None, hilo.prs,
                decision=decision, contesta_al_escuadron=hilo.padre is not None)
    propuesta = await propuesta_del_pr(db, numero, mail, hilo)
    # Otra vez se suelta la conexión: palabra_mas_nueva lee Resend.
    await db.commit()
    if (otro := await palabra_mas_nueva(db, mail, correos, numero, ahora)) is not None:
        raise NoSeAplica(ESCRIBIO_DESPUES.format(d=escuadron_pizarra.DICHO[otro.decision], id=otro.id,
                                                 cuando=f"{otro.cuando.astimezone(URUGUAY):%d/%m %H:%M}"))

    await db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _CANDADO})
    if (ya := await _ya_aplicado(db, correo_id)) is not None:
        return Aplicada(await _lo_de_la_primera_vez(db, ya, decision, numero), nueva=False)
    if await _message_id_usado(db, mail.message_id) is not None:
        raise NoSeAplica(YA_DECIDIO)
    titulo = (await _titulo_del_pr(db, numero) or (_sin_prefijo(propuesta.asunto) if propuesta else "")
              or _sin_prefijo(mail.asunto) or f"PR #{numero}")
    nota = f"{escuadron_pizarra.PREFIJO_POR_MAIL} ({mail.cuando.astimezone(URUGUAY):%d/%m %H:%M})"
    corte = corte_de(mail, propuesta)
    try:
        fila, tarjeta_nueva = await escuadron_pizarra.decidir_por_correo(
            db, ivan, decision, numero, REPO, mail.cuando, nota, llego=datetime.now(timezone.utc), corte=corte,
            pedido_id=pedido_id, titulo=titulo, propuesta=propuesta.asunto if propuesta else None)
    except ValueError as exc:
        raise NoSeAplica(str(exc)) from None
    db.add(AuditLog(user_id=agente.id, action=ACCION, resource="pizarra", resource_id=correo_id, details={
        "fila": fila.id, "pr": numero, "decision": decision, "tarjeta_nueva": tarjeta_nueva,
        # Para investigar después si fue un reenvío (la revisión del 22/12/2026).
        "message_id": mail.message_id, "fecha_firmada": _iso(mail.fecha_firmada), "llego": _iso(mail.llego),
        "cuando": _iso(mail.cuando), "remitente": mail.remitente, "dmarc": mail.dmarc, "corte": _iso(corte),
        "propuesta": propuesta.id if propuesta else None,
    }))
    await db.flush()
    return Aplicada(fila, nueva=True, tarjeta_nueva=tarjeta_nueva)


async def anotar_rechazo(db, agente, correo_id: str, decision: str, numero: int, exc: NoSeAplica) -> None:
    """Lo que no se aplicó también queda (el AuditLog y el log): una cuenta de agente que prueba ids o PR deja rastro
    (la revisión del 22/12/2026). Va después del rollback, en su propia transacción; si falla, solo el log."""
    logger.info("decision por mail: no se aplicó (correo=%s pr=%s decision=%s codigo=%s): %s",
                str(correo_id)[:100], numero, decision, exc.codigo, exc.motivo[:200])
    try:
        db.add(AuditLog(user_id=getattr(agente, "id", None), action=ACCION_RECHAZADA, resource="pizarra",
                        resource_id=str(correo_id)[:255], details={
                            "pr": numero, "decision": decision, "codigo": exc.codigo, "motivo": exc.motivo[:500]}))
        await db.commit()
    except Exception as e:  # noqa: BLE001
        logger.warning("decision por mail: no quedó en el AuditLog lo que no se aplicó (%s)", type(e).__name__)
