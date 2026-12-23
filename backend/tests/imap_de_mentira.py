"""Un Gmail de mentira para las pruebas del correo por IMAP (22/12/2026): un servidor IMAP en un hilo, por socket y
sin TLS, que habla con el imaplib.IMAP4 de verdad (así las tuplas, los literales y los cierres son los reales), y
mails armados a mano que imitan los que entrega Gmail (Delivered-To, Received, ARC, el Authentication-Results de
mx.google.com arriba de todo, la firma DKIM del remitente, el hilo, adjuntos, HTML).

No es un archivo de pruebas (no empieza con test_): lo importan test_correo_gmail_imap.py,
test_escuadron_correo_recibidos.py y test_decision_por_mail.py. Las direcciones y los dominios son inventados
(ejemplo.test, recibe.test, gmail.test).
"""
from __future__ import annotations

import imaplib
import re
import socketserver
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email import policy
from email.message import EmailMessage
from email.utils import format_datetime

CASILLA = "escuadron.prueba@gmail.test"
CLAVE = "clave-de-aplicacion"
MESES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def sello_de_google(dominio: str = "ejemplo.test", remitente: str = "ivan@ejemplo.test", dmarc: str = "pass",
                    header_from: str | None = None, selector: str = "sel1", dkim: str = "pass") -> str:
    """El Authentication-Results que agrega Gmail al recibir (con sus comentarios, como el de verdad)."""
    return ("mx.google.com;\r\n"
            f"       dkim={dkim} header.i=@{dominio} header.s={selector} header.b=AbC12+/=;\r\n"
            f"       spf=pass (google.com: domain of {remitente} designates 203.0.113.5 as permitted sender) "
            f"smtp.mailfrom={remitente};\r\n"
            f"       dmarc={dmarc} (p=QUARANTINE sp=QUARANTINE dis=NONE) header.from={header_from or dominio}")


def mail_de_gmail(*, de: str = "Ivan Prueba <ivan@ejemplo.test>", para: str = CASILLA, cc: str | None = None,
                  asunto: str = "Re: 🌙 Redexpres sin trabas · 21/12", texto: str | None = "A PRODUCCIÓN\n",
                  html: str | None = None, message_id: str = "<CAm1@mail.ejemplo.test>",
                  fecha: datetime | None = None, en_respuesta_a: str | None = None, referencias: str | None = None,
                  sender: str | None = None, adjunto: tuple[str, bytes] | None = None,
                  sello: str | None = "", abajo: list[tuple[str, str]] | None = None,
                  arriba: list[tuple[str, str]] | None = None, reply_to: str | None = None,
                  cabeceras_crudas: list[str] | None = None) -> bytes:
    """Un mail como lo deja Gmail en la casilla. `sello`: el Authentication-Results de mx.google.com ("" arma uno
    que da pass para el dominio del remitente; None, sin sello). `abajo`: encabezados del remitente (un sello falso,
    por ejemplo), debajo del de Google; `arriba`, encima de todo. `cabeceras_crudas`: renglones tal cual (dos From,
    palabras codificadas armadas a mano)."""
    m = EmailMessage(policy=policy.SMTP)
    if cabeceras_crudas is None:
        m["From"] = de
    m["To"] = para
    if cc:
        m["Cc"] = cc
    if reply_to:
        m["Reply-To"] = reply_to
    if sender:
        m["Sender"] = sender
    m["Subject"] = asunto
    m["Date"] = format_datetime(fecha or datetime(2026, 12, 22, 13, 50, tzinfo=timezone.utc))
    m["Message-ID"] = message_id
    # El hilo va tal cual, doblado entre un id y otro (como lo mandan Gmail y Outlook): EmailMessage codificaría un id
    # largo como palabra codificada.
    hilo = []
    if en_respuesta_a:
        hilo.append("In-Reply-To: " + en_respuesta_a)
    if referencias:
        hilo.append("References: " + "\r\n ".join(referencias.split()))
    if texto is not None:
        m.set_content(texto)
        if html is not None:
            m.add_alternative(html, subtype="html")
    elif html is not None:
        m.set_content(html, subtype="html")
    if adjunto is not None:
        m.add_attachment(adjunto[1], maintype="application", subtype="octet-stream", filename=adjunto[0])
    cuerpo = m.as_bytes(policy=policy.SMTP)
    if cabeceras_crudas:
        cuerpo = "".join(c + "\r\n" for c in cabeceras_crudas).encode("utf-8") + cuerpo
    remitente = re.search(r"[\w.+-]+@[\w.-]+", de or "")
    dir_ = remitente.group(0).lower() if remitente else "nadie@ejemplo.test"
    dominio = dir_.rsplit("@", 1)[-1]
    if sello == "":
        sello = sello_de_google(dominio, dir_)
    lineas = [f"{k}: {v}" for k, v in (arriba or [])]
    lineas += [
        f"Delivered-To: {CASILLA}",
        "Received: by 2002:a05:6a10:8f0b:b0:5a1:1234:5678 with SMTP id abc123;\r\n"
        "        Tue, 22 Dec 2026 06:00:01 -0800 (PST)",
        "X-Google-Smtp-Source: AGHT+IFprueba123",
        "ARC-Seal: i=1; a=rsa-sha256; t=1766412001; cv=none; d=google.com; s=arc-20240605; b=AbCdEf",
        f"ARC-Authentication-Results: i=1; mx.google.com; dkim=pass header.i=@{dominio}; dmarc=pass "
        f"(p=QUARANTINE) header.from={dominio}",
        f"Return-Path: <{dir_}>",
        f"Received: from mail.{dominio} (mail.{dominio}. [203.0.113.5])\r\n"
        "        by mx.google.com with ESMTPS id x12si123;\r\n        Tue, 22 Dec 2026 06:00:01 -0800 (PST)",
        f"Received-SPF: pass (google.com: domain of {dir_} designates 203.0.113.5 as permitted sender) "
        "client-ip=203.0.113.5;",
    ]
    if sello is not None:
        lineas.append(f"Authentication-Results: {sello}")
    lineas.append(f"DKIM-Signature: v=1; a=rsa-sha256; c=relaxed/relaxed; d={dominio}; s=sel1;\r\n"
                  "        h=from:to:subject:date:message-id; bh=xyz=; b=AbC12+/=")
    lineas += [f"{k}: {v}" for k, v in (abajo or [])]
    lineas += hilo
    return "".join(x + "\r\n" for x in lineas).encode("utf-8") + cuerpo


@dataclass
class MailGuardado:
    uid: int
    msgid: int
    crudo: bytes
    llego: datetime
    etiquetas: list[str] = field(default_factory=lambda: ["\\Inbox"])


def _internaldate(m: datetime) -> str:
    u = m.astimezone(timezone.utc)
    return f"{u.day:02d}-{MESES[u.month - 1]}-{u.year} {u:%H:%M:%S} +0000"


def _cabeceras_de(crudo: bytes) -> list[bytes]:
    """Los encabezados del mail, cada uno con sus renglones de continuación, en su orden."""
    bloque = crudo.split(b"\r\n\r\n", 1)[0]
    salida: list[bytes] = []
    for r in bloque.split(b"\r\n"):
        if r[:1] in (b" ", b"\t") and salida:
            salida[-1] += b"\r\n" + r
        else:
            salida.append(r)
    return salida


def _tokens(texto: str) -> list[str]:
    return re.findall(r'"(?:[^"\\]|\\.)*"|\(|\)|[^\s()]+', texto)


def _sin_comillas(t: str) -> str:
    return re.sub(r"\\(.)", r"\1", t[1:-1]) if t.startswith('"') else t


def _de_del_mail(crudo: bytes) -> str:
    for c in _cabeceras_de(crudo):
        if c.lower().startswith(b"from:"):
            return c[5:].decode("utf-8", "replace").lower()
    return ""


class Gmail:
    """El servidor. `mails` se pueden cambiar entre pedidos; `comandos` anota todo lo que pidió el cliente y
    `literales` el tamaño de cada literal que se mandó en un FETCH."""

    def __init__(self, *, carpeta: str = "[Gmail]/Todos", capacidades: str = "IMAP4rev1 X-GM-EXT-1 UIDPLUS",
                 clave: str = CLAVE, usuario: str = CASILLA, carpeta_spam: str = "[Gmail]/Spam"):
        self.mails: list[MailGuardado] = []
        # Spam: Gmail no lo pone en «Todos»; cada conexión elige con EXAMINE qué carpeta mira.
        self.spam: list[MailGuardado] = []
        self.carpeta_spam = carpeta_spam
        self.rechazo_del_login = "[AUTHENTICATIONFAILED] Invalid credentials (Failure)"
        self.carpeta = carpeta
        self.capacidades = capacidades
        self.clave = clave
        self.usuario = usuario
        self.comandos: list[str] = []
        self.literales: list[int] = []
        self.demora = 0.0          # segundos antes de contestar un FETCH
        self.cortar_en: str | None = None  # cerrar la conexión al recibir este comando
        self.conexiones = 0
        self.a_la_vez = 0
        self.max_a_la_vez = 0
        self._candado = threading.Lock()
        gmail = self

        class Manejador(socketserver.StreamRequestHandler):
            def handle(self):
                gmail._atender(self)

        class Servidor(socketserver.ThreadingTCPServer):
            daemon_threads = True
            allow_reuse_address = True

        self.servidor = Servidor(("127.0.0.1", 0), Manejador)
        self.puerto = self.servidor.server_address[1]
        self.hilo = threading.Thread(target=self.servidor.serve_forever, daemon=True)
        self.hilo.start()

    def cerrar(self) -> None:
        self.servidor.shutdown()
        self.servidor.server_close()

    def fabrica(self, _host, _puerto, timeout):
        return imaplib.IMAP4("127.0.0.1", self.puerto, timeout=timeout)

    def agregar(self, crudo: bytes, *, msgid: int, llego: datetime, etiquetas: list[str] | None = None,
                spam: bool = False) -> str:
        donde = self.spam if spam else self.mails
        uid = (max((m.uid for m in donde), default=0)) + 1
        donde.append(MailGuardado(uid=uid, msgid=msgid, crudo=crudo, llego=llego,
                                  etiquetas=list(etiquetas or (["\\Spam"] if spam else ["\\Inbox"]))))
        return f"gm-{msgid}"

    # --- el protocolo -------------------------------------------------------------

    def _atender(self, h) -> None:
        with self._candado:
            self.conexiones += 1
            self.a_la_vez += 1
            self.max_a_la_vez = max(self.max_a_la_vez, self.a_la_vez)
        sel = {"mails": self.mails}
        try:
            h.wfile.write(b"* OK Gimap de mentira listo\r\n")
            while True:
                linea = h.rfile.readline()
                if not linea:
                    return
                texto = linea.decode("utf-8", "replace").rstrip("\r\n")
                tag, _, resto = texto.partition(" ")
                comando, _, args = resto.partition(" ")
                comando = comando.upper()
                if comando == "UID":
                    sub, _, args = args.partition(" ")
                    comando = "UID " + sub.upper()
                self.comandos.append(f"{comando} {args}".strip())
                if self.cortar_en and comando.endswith(self.cortar_en):
                    return
                salida = self._responder(tag, comando, args, sel)
                h.wfile.write(salida)
                h.wfile.flush()
                if comando == "LOGOUT":
                    return
        except (ConnectionError, OSError):
            return
        finally:
            with self._candado:
                self.a_la_vez -= 1

    def _responder(self, tag: str, comando: str, args: str, sel: dict | None = None) -> bytes:
        ok = f"{tag} OK listo\r\n".encode()
        sel = sel if sel is not None else {"mails": self.mails}
        if comando == "CAPABILITY":
            return f"* CAPABILITY {self.capacidades}\r\n".encode() + ok
        if comando == "LOGIN":
            partes = _tokens(args)
            if len(partes) == 2 and _sin_comillas(partes[0]) == self.usuario and _sin_comillas(partes[1]) == self.clave:
                return ok
            return f"{tag} NO {self.rechazo_del_login}\r\n".encode()
        if comando == "LIST":
            return ('* LIST (\\HasNoChildren) "/" "INBOX"\r\n'
                    '* LIST (\\HasChildren \\Noselect) "/" "[Gmail]"\r\n'
                    + (f'* LIST (\\All \\HasNoChildren) "/" "{self.carpeta}"\r\n' if self.carpeta else "")
                    + (f'* LIST (\\HasNoChildren \\Junk) "/" "{self.carpeta_spam}"\r\n' if self.carpeta_spam else "")
                    + '* LIST (\\HasNoChildren \\Sent) "/" "[Gmail]/Enviados"\r\n').encode() + ok
        if comando in ("EXAMINE", "SELECT"):
            nombre = _sin_comillas(args.strip())
            if self.carpeta and nombre == self.carpeta:
                sel["mails"] = self.mails
            elif self.carpeta_spam and nombre == self.carpeta_spam:
                sel["mails"] = self.spam
            else:
                return f"{tag} NO [NONEXISTENT] Unknown Mailbox\r\n".encode()
            return (f"* FLAGS (\\Seen)\r\n* {len(sel['mails'])} EXISTS\r\n* OK [UIDVALIDITY 7] UIDs valid.\r\n"
                    f"{tag} OK [READ-ONLY] seleccionada\r\n").encode()
        if comando == "UID SEARCH":
            uids = [m.uid for m in sel["mails"] if self._cumple(m, _tokens(args))]
            return ("* SEARCH" + "".join(f" {u}" for u in uids) + "\r\n").encode() + ok
        if comando == "UID FETCH":
            if self.demora:
                time.sleep(self.demora)
            conjunto, _, items = args.partition(" ")
            return self._fetch(conjunto, items, sel["mails"]) + ok
        if comando == "LOGOUT":
            return b"* BYE hasta luego\r\n" + ok
        if comando == "NOOP":
            return ok
        return f"{tag} BAD no entiendo\r\n".encode()

    def _cumple(self, m: MailGuardado, criterios: list[str]) -> bool:
        def uno(i: int) -> tuple[bool, int]:
            t = criterios[i].upper()
            if t == "ALL":
                return True, i + 1
            if t == "NOT":
                r, j = uno(i + 1)
                return not r, j
            if t == "OR":
                a, j = uno(i + 1)
                b, k = uno(j)
                return a or b, k
            if t == "SINCE":
                d, mes, a = criterios[i + 1].split("-")
                desde = datetime(int(a), MESES.index(mes) + 1, int(d), tzinfo=timezone.utc).date()
                return m.llego.astimezone(timezone.utc).date() >= desde, i + 2
            if t == "FROM":
                return _sin_comillas(criterios[i + 1]).lower() in _de_del_mail(m.crudo), i + 2
            if t == "X-GM-MSGID":
                return str(m.msgid) == criterios[i + 1], i + 2
            raise ValueError(f"criterio que no conozco: {t}")

        i, todo = 0, True
        while i < len(criterios):
            r, i = uno(i)
            todo = todo and r
        return todo

    def _fetch(self, conjunto: str, items: str, mails: list[MailGuardado] | None = None) -> bytes:
        pedidos: set[int] = set()
        for parte in conjunto.split(","):
            if ":" in parte:
                a, b = parte.split(":")
                pedidos.update(range(int(a), int(b) + 1))
            else:
                pedidos.add(int(parte))
        salida = b""
        for seq, m in enumerate(self.mails if mails is None else mails, start=1):
            if m.uid not in pedidos:
                continue
            etiquetas = " ".join('"' + e.replace("\\", "\\\\") + '"' if " " in e or e == "\\Sent" else e
                                 for e in m.etiquetas)
            meta = f"{seq} FETCH (X-GM-MSGID {m.msgid} UID {m.uid}"
            if "X-GM-LABELS" in items:
                meta += f" X-GM-LABELS ({etiquetas})"
            if "INTERNALDATE" in items:
                meta += f' INTERNALDATE "{_internaldate(m.llego)}"'
            if "RFC822.SIZE" in items:
                meta += f" RFC822.SIZE {len(m.crudo)}"
            literal = None
            campos = re.search(r"BODY\.PEEK\[HEADER\.FIELDS \(([^)]*)\)\]", items)
            parcial = re.search(r"BODY\.PEEK\[\]<0\.(\d+)>", items)
            if campos:
                quiero = {c.lower().encode() for c in campos.group(1).split()}
                literal = b"".join(c + b"\r\n" for c in _cabeceras_de(m.crudo)
                                   if c.split(b":", 1)[0].strip().lower() in quiero) + b"\r\n"
                meta += f" BODY[HEADER.FIELDS ({campos.group(1)})] {{{len(literal)}}}"
            elif parcial:
                literal = m.crudo[:int(parcial.group(1))]
                meta += f" BODY[]<0> {{{len(literal)}}}"
            elif "BODY[" in items or "RFC822" in items.replace("RFC822.SIZE", ""):
                literal = m.crudo  # un FETCH que no es PEEK: las pruebas miran que nunca se pida
                meta += f" BODY[] {{{len(literal)}}}"
            if literal is None:
                salida += (f"* {meta})\r\n").encode()
            else:
                self.literales.append(len(literal))
                salida += f"* {meta}\r\n".encode() + literal + b")\r\n"
        return salida
