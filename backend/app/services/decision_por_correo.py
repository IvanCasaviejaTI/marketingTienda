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

**El servidor no le cree a la rutina** (lo único que pasa es el id del mail, la decisión y el PR): lee el mail él
mismo en la casilla de Gmail del Escuadrón, por IMAP (app/services/correo_gmail.py, con SMTP_USER y su contraseña de
aplicación; hasta el 22/12/2026 lo leía en Resend, que ya no se usa: un id de Resend da 422 «contestá el mail
nuevo»), y mira que

- lo mandó Ivan: una de las direcciones de settings.QUIEN_PUBLICA_CORREOS (Render; no la de su cuenta en la base,
  que un superadmin puede cambiar), verificada (DMARC pass en el sello que pone Google al recibir: el primer
  Authentication-Results, de mx.google.com, nunca uno que venga más abajo puesto por el remitente) y sin remitente
  disfrazado (un nombre visible con otra dirección adentro, o mandado «en nombre de» otro). Con QUIEN_PUBLICA_DKIM,
  además, firmado (DKIM, en el mismo sello) por el buzón de Ivan;
- es reciente y no es un reenvío de uno viejo: de los últimos MAX_DIAS días según lo más viejo entre la fecha que
  firmó Gmail (la cabecera Date, que va en el DKIM) y la que puso Gmail al recibirlo (INTERNALDATE), y con un
  Message-ID que nunca decidió nada (alguien que tiene el mail crudo de Ivan lo puede volver a entregar tal cual:
  llega con otro id y la fecha de hoy, y el DKIM sigue valiendo; la revisión del 22/12/2026);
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
(ACCION_RECHAZADA); si Gmail no contesta o falta configurar algo en Render, 502 o 503.
"""
from __future__ import annotations

import hashlib
import html as _html
import logging
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from sqlalchemy import select, text

from app.core.config import settings
from app.models.audit_log import AuditLog
from app.services import correo_gmail, email_service, escuadron_pizarra
from app.services.calendario_consultas import URUGUAY
# El repo de los PR (público): el de la biblioteca de la oficina, que es el que publica el publicador.
from app.services.escuadron_archivo import REPO

logger = logging.getLogger(__name__)

MAX_DIAS = 3
# Lo que puede ir adelantado el reloj de Gmail (o el nuestro) sin que el mail parezca del futuro.
TOLERANCIA_RELOJ = timedelta(minutes=10)
# Cuántos mails de Ivan más nuevos se abren para ver si escribió otra palabra clave después (en la misma sesión
# IMAP que el mail: correo_gmail.leer_para_decidir).
TOPE_MAS_NUEVOS = correo_gmail.TOPE_MAS_NUEVOS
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


# La dirección de «Nombre <a@b>» o «a@b», en minúsculas; vacía si no hay exactamente una o si el nombre visible trae
# otra dirección o «<» «>» (un remitente disfrazado). Es la misma regla que `_direccion` de correo.py y la que usa
# el lector de la casilla para el sello de Google.
direccion = correo_gmail.direccion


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
    """Una fecha (un datetime, como el INTERNALDATE de Gmail, o un texto ISO: «2026-12-22T13:05:11.123Z»,
    «2026-12-22 13:05:11.123+00»), con su zona. Pura."""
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
    """Una cabecera del mail (`headers` del dict de como_dict, sin importar mayúsculas), como texto. Pura."""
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
    """El Message-ID del mail («<…>»), el del dict o el de la cabecera; vacío si no tiene uno que se entienda. Pura."""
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
    # Cuándo lo escribió: lo más viejo entre la fecha firmada (Date) y la de Gmail. Con esto se mira el plazo y
    # cuál de sus decisiones es la más nueva.
    cuando: datetime
    # Cuándo llegó a la casilla (el INTERNALDATE de Gmail; `created_at` del dict).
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
    # Las firmas DKIM que dio por buenas el sello de Google: «dominio:selector».
    dkim: tuple[str, ...] = ()


def dkim_exigido(valor: str | None) -> set[tuple[str, str]]:
    """Las firmas DKIM del buzón de Ivan de QUIEN_PUBLICA_DKIM («dominio:selector», separadas por coma), en
    minúsculas. Vacío si no viene (no se exige). Pura."""
    salida: set[tuple[str, str]] = set()
    for parte in (valor or "").split(","):
        dominio, _, selector = parte.strip().lower().partition(":")
        if dominio.strip() and selector.strip():
            salida.add((dominio.strip().rstrip("."), selector.strip()))
    return salida


def _dkim_del_mail(d: dict) -> list[tuple[str, str]]:
    auth = d.get("authentication") if isinstance(d.get("authentication"), dict) else {}
    salida = []
    for f in auth.get("dkim") or []:
        if isinstance(f, dict):
            salida.append((str(f.get("dominio") or "").lower(), str(f.get("selector") or "").lower()))
        elif isinstance(f, (list, tuple)) and len(f) == 2:
            salida.append((str(f[0]).lower(), str(f[1]).lower()))
    return salida


def leer_mail_de_ivan(d: dict, correos_de_ivan: set[str], ahora: datetime,
                      dkim: set[tuple[str, str]] | frozenset = frozenset()) -> MailDeIvan:
    """Un mail recibido (como lo arma como_dict), mirado como lo mira correo.py (de_confianza y la primera línea):
    que sea de Ivan, verificado, reciente, con un Message-ID y con una palabra clave sola en la primera línea. Con
    `dkim` (QUIEN_PUBLICA_DKIM), además firmado por una de esas firmas. Si no, NoSeAplica. Pura."""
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
        por_que = str(auth.get("motivo") or "").strip()
        raise NoSeAplica("Gmail no pudo comprobar que el mail venga de verdad de la casilla de Ivan (DMARC, en el sello "
                         "de Google" + (f": {por_que}" if por_que else "") + "): no cuenta. Que lo conteste de nuevo "
                         "desde su casilla.")
    firmas = _dkim_del_mail(d)
    if dkim and not any(f in dkim for f in firmas):
        raise NoSeAplica("Ese mail no viene firmado por el buzón de Ivan (DKIM, QUIEN_PUBLICA_DKIM): pasa DMARC, pero "
                         "lo pudo mandar otro servicio con el dominio de Tienda. No cuenta: que lo conteste desde su "
                         "casilla.")
    llego = _momento(d.get("created_at"))
    if llego is None:
        raise NoSeAplica("No se sabe cuándo llegó ese mail (Gmail no dio la fecha): no se aplica.")
    if llego - ahora > TOLERANCIA_RELOJ:
        raise NoSeAplica("Ese mail tiene una fecha del futuro: no se aplica.")
    mid = message_id_de(d)
    if not mid:
        raise NoSeAplica("Ese mail no tiene Message-ID: no se puede saber si es un reenvío de uno que ya decidió. No "
                         "se aplica.")
    # La fecha que firmó Gmail (Date va en el DKIM): un mail viejo que alguien vuelve a entregar llega con la fecha de
    # hoy a la casilla, pero con su Date de siempre.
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
                      message_id=mid, fecha_firmada=firmada, remitente=de, dmarc=dmarc,
                      dkim=tuple(f"{a}:{b}" for a, b in firmas))


def verificar(d: dict, correos_de_ivan: set[str], decision: str, ahora: datetime,
              dkim: set[tuple[str, str]] | frozenset = frozenset()) -> MailDeIvan:
    """leer_mail_de_ivan, y que la palabra clave sea la que dice la rutina. Pura."""
    mail = leer_mail_de_ivan(d, correos_de_ivan, ahora, dkim)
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

SIN_CORREOS_DE_IVAN = ("Falta QUIEN_PUBLICA_CORREOS en Render (las direcciones desde las que escribe Ivan, separadas "
                       "por coma): sin eso el servidor no sabe qué mail es suyo. Avisale a Ivan.")
# Un id de Resend (un UUID): un mail que llegó a la casilla de antes, que la plataforma ya no lee (22/12/2026).
ID_DE_RESEND = ("Ese mail llegó a la casilla de Resend de antes y la plataforma ya no la lee: no se puede comprobar. "
                "Que Ivan conteste el mail nuevo (el que le llegó desde el Gmail del Escuadrón) con su palabra.")
NO_ESTA_EN_LA_CASILLA = ("Ese mail no está en la casilla de Gmail del Escuadrón: no se aplica. Pasá el id que dio "
                         "`correo.py leer`.")


def como_dict(m: correo_gmail.Mail) -> dict:
    """Un mail de la casilla (correo_gmail.Mail) con la forma que miran leer_mail_de_ivan, verificar, pr_del_mail y
    los demás (la de antes, cuando se leía en Resend): from, subject, created_at (el INTERNALDATE), text, html,
    message_id, headers y authentication (dmarc «pass» solo si el sello de Google lo verificó). Pura."""
    sello = m.sello
    # «pass» solo si el sello lo verificó todo. Un DMARC en pass que no alcanza (de otro dominio que el del From, o
    # con el sello o los encabezados armados para confundir) no puede llegar como «pass»: leer_mail_de_ivan mira solo
    # este campo (la revisión del 22/12/2026: «el DMARC aprobado es de otro dominio» llegaba como pass).
    if sello.verificado:
        dmarc = "pass"
    elif sello.dmarc and sello.dmarc != "pass":
        dmarc = sello.dmarc
    else:
        dmarc = "sin verificar" if sello.dmarc else "sin sello"
    return {
        "id": m.id, "from": m.de_cabecera, "subject": m.asunto, "created_at": m.llego, "text": m.texto,
        "html": m.html, "message_id": m.message_id,
        "headers": {"date": m.fecha_cabecera_cruda, "sender": m.sender, "in-reply-to": m.en_respuesta_a,
                    "references": m.referencias, "message-id": m.message_id},
        "authentication": {"dmarc": dmarc, "motivo": sello.por_que,
                           "dkim": [{"dominio": a, "selector": b} for a, b in sello.dkim] if sello.verificado else []},
    }


class _BuzonDeGmail:
    """De dónde se lee el mail de Ivan: la casilla de Gmail del Escuadrón, por IMAP. Las pruebas lo cambian por un
    buzón de mentira (`_buzon`)."""

    async def leer(self, correo_id: str, correos_de_ivan: set[str]) -> tuple[dict, list[dict]]:
        """El mail y los de Ivan más nuevos que ese (hasta TOPE_MAS_NUEVOS), como dicts (como_dict)."""
        try:
            mail, nuevos = await correo_gmail.leer_para_decidir(correo_id, correos_de_ivan)
        except correo_gmail.ErrorDeLaCasilla as exc:
            motivo = NO_ESTA_EN_LA_CASILLA if exc.motivo == correo_gmail.NO_ESTA else exc.motivo
            raise NoSeAplica(motivo, exc.codigo) from None
        return como_dict(mail), [como_dict(x) for x in nuevos]


_buzon = _BuzonDeGmail()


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


async def salieron_por_la_plataforma(db, message_ids: list[str]) -> set[str]:
    """De esos Message-ID («<…>»), los de mails del Escuadrón que salieron por /escuadron/correo/enviar (el AuditLog,
    con la huella del Message-ID entero), en minúsculas. Así la casilla devuelve de lo propio solo eso: nunca un
    «Recuperá tu contraseña» ni un aviso, que salen de la misma casilla."""
    ids = list(dict.fromkeys(i.strip().lower() for i in message_ids if _MESSAGE_ID.fullmatch((i or "").strip())))
    if not ids:
        return set()
    cortos = list(dict.fromkeys(email_service.id_para_el_archivo(i)[:255] for i in ids))
    filas = (await db.execute(
        select(AuditLog.details).where(AuditLog.action == CORREO_ENVIADO, AuditLog.resource_id.in_(cortos))
    )).scalars().all()
    huellas = {str(d.get("mid") or "") for d in filas if isinstance(d, dict)}
    return {i for i in ids if huella(i) in huellas}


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


YA_DECIDIO = ("Ese mail de Ivan ya decidió una vez (llegó de nuevo, con otro id pero el mismo Message-ID): un mail "
              "decide una sola vez. Si Ivan quiere decidir de nuevo, que conteste otra vez.")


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


async def palabra_mas_nueva(db, mail: MailDeIvan, correos_de_ivan: set[str], numero: int, ahora: datetime,
                            mas_nuevos: list[dict], dkim: set[tuple[str, str]] | frozenset = frozenset(),
                            ) -> MailDeIvan | None:
    """El mail de Ivan más nuevo que este con una palabra clave sobre ese PR, si dice otra cosa (None si no hay, o si
    dice lo mismo). La rutina elige qué mail pasa: así no puede pasar el «A PRODUCCIÓN» de las 9 y guardarse el «NO»
    de las 9:30 (la revisión del 22/12/2026). `mas_nuevos`: los mails de Ivan que llegaron después de este (hasta
    TOPE_MAS_NUEVOS, los trae el buzón en la misma sesión que el mail), mirados del más nuevo al más viejo."""
    candidatos: list[tuple[datetime, int, dict]] = []
    for i, d in enumerate(mas_nuevos[:TOPE_MAS_NUEVOS]):
        c = _momento(d.get("created_at"))
        if (str(d.get("id") or "") == mail.id or c is None or c <= mail.llego
                or direccion(d.get("from")) not in correos_de_ivan):
            continue
        candidatos.append((c, -i, d))
    for _, _, d in sorted(candidatos, key=lambda x: (x[0], x[1]), reverse=True):
        try:
            otro = leer_mail_de_ivan(d, correos_de_ivan, ahora, dkim)
        except NoSeAplica:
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
    # Antes que nada: si la rutina lo vuelve a pasar, contesta lo mismo que la primera vez (sin leer la casilla).
    if (ya := await _ya_aplicado(db, correo_id)) is not None:
        return Aplicada(await _lo_de_la_primera_vez(db, ya, decision, numero), nueva=False)
    if correo_gmail.es_id_de_resend(correo_id):
        raise NoSeAplica(ID_DE_RESEND)
    if correo_gmail.msgid_de(correo_id) is None:
        raise NoSeAplica(correo_gmail.ID_RARO)
    ivan, correos = await quien_publica(db)
    ahora = ahora or datetime.now(timezone.utc)
    firmas = dkim_exigido(settings.QUIEN_PUBLICA_DKIM)
    # Se suelta la conexión mientras se lee la casilla. Commit y no rollback: el rollback vencería las cuentas.
    await db.commit()
    d, mas_nuevos = await _buzon.leer(correo_id, correos)
    mail = verificar(d, correos, decision, ahora, firmas)
    if await _message_id_usado(db, mail.message_id) is not None:
        raise NoSeAplica(YA_DECIDIO)
    hilo = await hilo_del_mail(db, mail.en_respuesta_a, mail.referencias)
    if hilo.mails and contesta_a_otra_persona(mail, correos):
        raise NoSeAplica("Lo que Ivan contesta es el mail de otra persona, no uno del Escuadrón: no se sabe que hable "
                         "del PR. Preguntale con palabras.")
    pr_del_mail(numero, mail.asunto, mail.texto, hilo.padre.pr if hilo.padre else None, hilo.prs,
                decision=decision, contesta_al_escuadron=hilo.padre is not None)
    propuesta = await propuesta_del_pr(db, numero, mail, hilo)
    if (otro := await palabra_mas_nueva(db, mail, correos, numero, ahora, mas_nuevos, firmas)) is not None:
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
        # De dónde se leyó y con qué firmas (la casilla de Gmail: «llego» es su INTERNALDATE).
        "fuente": "gmail", "internaldate": _iso(mail.llego), "dkim": list(mail.dkim),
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
