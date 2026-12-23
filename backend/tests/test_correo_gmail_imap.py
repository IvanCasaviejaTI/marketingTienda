"""La lectura de la casilla de Gmail del Escuadrón por IMAP, contra un Gmail de mentira (22/12/2026).

El servidor de tests/imap_de_mentira.py corre en un hilo y habla con el imaplib.IMAP4 de verdad (por socket, sin
TLS), a través de la fábrica inyectable de app/services/correo_gmail.py: las tuplas, los literales y los cierres son
los reales. Se fija:

- que encuentra la carpeta \\All aunque tenga el nombre en castellano («[Gmail]/Todos»), la abre con EXAMINE y nunca
  pide nada que no sea PEEK ni cambia nada;
- la lista: SINCE con un día de aire y el corte exacto por INTERNALDATE, sin lo propio ni los borradores (salvo
  `propios`, y entonces solo lo enviado), los más nuevos primero, el límite y `hay_mas`;
- que un mail se baja hasta TOPE_MAIL_BYTES (un adjunto de 5 MB no viaja entero);
- los errores: sin SMTP_USER o con la clave rechazada, sin «Todos» o sin las extensiones de Gmail (503); la conexión
  cortada o un Gmail lento (502); el semáforo lleno (503);
- que el event loop sigue andando mientras IMAP espera (todo va en un hilo);
- leer_para_decidir: el mail y los de Ivan más nuevos, en una sola sesión.

Las direcciones son inventadas.
"""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from app.services import correo_gmail as cg

from imap_de_mentira import CASILLA, CLAVE, Gmail, mail_de_gmail

AHORA = datetime.now(timezone.utc)


@pytest.fixture
def gmail(monkeypatch):
    g = Gmail()
    monkeypatch.setattr(cg, "_fabrica", g.fabrica)
    monkeypatch.setattr(cg, "_carpeta_conocida", None)
    monkeypatch.setattr(cg, "_carpeta_spam", None, raising=False)
    for clave, valor in {"SMTP_USER": CASILLA, "SMTP_PASSWORD": CLAVE, "EMAIL_FROM": "Core Tienda <onboarding@example.com>",
                         "ESCUADRON_CORREO_DOMINIOS": "ejemplo.test", "QUIEN_PUBLICA_CORREOS": "ivan@ejemplo.test",
                         "IMAP_HOST": "imap.gmail.test", "IMAP_PORT": 993}.items():
        monkeypatch.setattr(cg.settings, clave, valor)
    yield g
    g.cerrar()


def _correr(co):
    return asyncio.run(co)


def _error(co) -> cg.ErrorDeLaCasilla:
    with pytest.raises(cg.ErrorDeLaCasilla) as e:
        _correr(co)
    return e.value


def _sembrar(g: Gmail) -> None:
    g.agregar(mail_de_gmail(asunto="Re: Informe", message_id="<a@ejemplo.test>"), msgid=101,
              llego=AHORA - timedelta(hours=1))
    g.agregar(mail_de_gmail(de="Emi <emi@ejemplo.test>", asunto="Pedido", message_id="<b@ejemplo.test>"), msgid=102,
              llego=AHORA - timedelta(hours=2))
    # De anteayer: SINCE (con un día de aire) lo trae, pero el corte exacto por INTERNALDATE lo deja afuera.
    g.agregar(mail_de_gmail(asunto="Viejo", message_id="<c@ejemplo.test>"), msgid=103,
              llego=AHORA - timedelta(days=2, hours=1))
    # Lo propio: un informe del Escuadrón (enviado), un «Recuperá tu contraseña» (enviado) y un borrador.
    g.agregar(mail_de_gmail(de=f"Clara · Escuadrón Lechuza <{CASILLA}>", para="ivan@ejemplo.test", asunto="🌙 Informe",
                            message_id="<informe@gmail.test>", reply_to=None), msgid=104,
              llego=AHORA - timedelta(hours=3), etiquetas=["\\Sent"])
    g.agregar(mail_de_gmail(de=f"Core Tienda <{CASILLA}>", para="emi@ejemplo.test",
                            asunto="Recuperá tu contraseña de Core Tienda",
                            texto="https://core.test/reset-password?token=SECRETO123\n",
                            message_id="<reset@gmail.test>"), msgid=105,
              llego=AHORA - timedelta(hours=4), etiquetas=["\\Sent"])
    g.agregar(mail_de_gmail(de=f"Clara <{CASILLA}>", asunto="Borrador", message_id="<borrador@gmail.test>"),
              msgid=106, llego=AHORA - timedelta(minutes=30), etiquetas=["\\Draft"])


def test_la_lista_trae_lo_recibido_desde_una_fecha_sin_cambiar_nada(gmail):
    _sembrar(gmail)
    r = _correr(cg.listar(AHORA - timedelta(days=1)))
    assert r["casilla"] == CASILLA and r["hay_mas"] is False
    assert [m["id"] for m in r["mails"]] == ["gm-101", "gm-102"]  # los más nuevos primero; sin lo propio ni lo viejo
    m = r["mails"][0]
    assert m["tipo"] == "recibido" and m["de"] == "ivan@ejemplo.test" and m["verificado"] and m["de_confianza"]
    assert "texto" not in m and m["message_id"] == "<a@ejemplo.test>" and m["recibido_en"] == [CASILLA]
    # La carpeta \All en castellano, en solo lectura; SINCE con un día de aire, sin lo propio; solo PEEK.
    assert 'LIST "" *' in gmail.comandos and 'EXAMINE "[Gmail]/Todos"' in gmail.comandos
    assert not any(c.startswith("SELECT") or c.startswith("STORE") or c.startswith("UID STORE")
                   or c.startswith("EXPUNGE") for c in gmail.comandos)
    busqueda = next(c for c in gmail.comandos if c.startswith("UID SEARCH"))
    dia = (AHORA - timedelta(days=2)).date()
    assert busqueda.startswith(f"UID SEARCH SINCE {dia.day}-") and f'NOT FROM "{CASILLA}"' in busqueda
    assert all("BODY.PEEK[" in c for c in gmail.comandos if c.startswith("UID FETCH") and "BODY" in c)
    assert gmail.comandos[-1] == "LOGOUT"
    # La carpeta queda conocida: la próxima vez no hace LIST.
    gmail.comandos.clear()
    _correr(cg.listar(AHORA - timedelta(days=1)))
    assert 'LIST "" *' not in gmail.comandos


def test_con_propios_vuelve_solo_lo_enviado_y_nunca_un_borrador(gmail):
    _sembrar(gmail)
    r = _correr(cg.listar(AHORA - timedelta(days=1), propios=True))
    tipos = {m["id"]: m["tipo"] for m in r["mails"]}
    # La ruta deja después solo lo que salió por /correo/enviar (el AuditLog): acá todavía están los dos enviados.
    assert tipos == {"gm-101": "recibido", "gm-102": "recibido", "gm-104": "mandado", "gm-105": "mandado"}
    informe = next(m for m in r["mails"] if m["id"] == "gm-104")
    assert informe["de_nombre"] == "Clara · Escuadrón Lechuza" and informe["responder_a"] == []
    assert not informe["de_confianza"]


def test_el_limite_y_hay_mas(gmail):
    for i in range(7):
        gmail.agregar(mail_de_gmail(asunto=f"N{i}", message_id=f"<n{i}@ejemplo.test>"), msgid=200 + i,
                      llego=AHORA - timedelta(minutes=60 - i))
    r = _correr(cg.listar(AHORA - timedelta(hours=2), limite=3))
    assert [m["asunto"] for m in r["mails"]] == ["N6", "N5", "N4"] and r["hay_mas"] is True
    r = _correr(cg.listar(AHORA - timedelta(hours=2), limite=7))
    assert len(r["mails"]) == 7 and r["hay_mas"] is False


def test_un_mail_se_baja_hasta_el_tope_y_lo_de_afuera_va_sin_texto(gmail):
    gmail.agregar(mail_de_gmail(texto="Va el Excel\n", adjunto=("Precios.xlsx", b"\x07" * 5_000_000)), msgid=301,
                  llego=AHORA - timedelta(hours=1))
    gmail.agregar(mail_de_gmail(de="Promo <promo@afuera.test>", texto="Ganaste: https://malo.test\n"), msgid=302,
                  llego=AHORA - timedelta(hours=1))
    mails, faltan = _correr(cg.abrir(["gm-301", "gm-302", "gm-999"]))
    assert faltan == ["gm-999"]
    grande, afuera = mails
    assert grande["texto"] == "Va el Excel\n" and grande["adjuntos"] == ["Precios.xlsx"] and grande["recortado"]
    assert max(gmail.literales) <= cg.TOPE_MAIL_BYTES  # el adjunto de 5 MB no viajó entero
    assert afuera["texto"] == "" and afuera["retenido"] == "de afuera" and afuera["asunto"]
    # Un solo login para los tres.
    assert sum(1 for c in gmail.comandos if c.startswith("LOGIN")) == 1


def test_abrir_lo_propio_y_los_borradores(gmail):
    _sembrar(gmail)
    mails, faltan = _correr(cg.abrir(["gm-104", "gm-105", "gm-106"]))
    assert mails == [] and faltan == ["gm-104", "gm-105", "gm-106"]
    mails, faltan = _correr(cg.abrir(["gm-104", "gm-105", "gm-106"], propios=True))
    assert [m["id"] for m in mails] == ["gm-104", "gm-105"] and faltan == ["gm-106"]
    # El token de la contraseña nunca viaja, ni en lo propio.
    assert "SECRETO123" not in repr(mails) and "[token oculto]" in mails[1]["texto"]


def test_la_carpeta_en_ingles_o_que_no_se_ve(gmail):
    gmail.carpeta = "[Gmail]/All Mail"
    _sembrar(gmail)
    assert len(_correr(cg.listar(AHORA - timedelta(days=1)))["mails"]) == 2
    assert cg._carpeta_conocida == "[Gmail]/All Mail"
    # La etiqueta «Todos» oculta en IMAP: 503 con qué tocar en Gmail.
    gmail.carpeta = ""
    cg._carpeta_conocida = None
    e = _error(cg.listar(AHORA - timedelta(days=1)))
    assert e.codigo == 503 and "Mostrar en IMAP" in e.motivo
    # Si la carpeta conocida cambió de nombre, se busca de nuevo.
    gmail.carpeta = "[Gmail]/Todos"
    cg._carpeta_conocida = "[Gmail]/All Mail"
    assert len(_correr(cg.listar(AHORA - timedelta(days=1)))["mails"]) == 2
    assert cg._carpeta_conocida == "[Gmail]/Todos"


def test_lo_que_falta_configurar_da_503(gmail, monkeypatch):
    monkeypatch.setattr(cg.settings, "SMTP_USER", "")
    e = _error(cg.listar(AHORA))
    assert e.codigo == 503 and e.motivo == cg.SIN_CONFIGURAR and gmail.conexiones == 0
    monkeypatch.setattr(cg.settings, "SMTP_USER", CASILLA)
    monkeypatch.setattr(cg.settings, "SMTP_PASSWORD", "otra-clave")
    e = _error(cg.listar(AHORA))
    assert e.codigo == 503 and "IMAP" in e.motivo and "otra-clave" not in e.motivo
    monkeypatch.setattr(cg.settings, "SMTP_PASSWORD", CLAVE)
    gmail.capacidades = "IMAP4rev1"
    e = _error(cg.listar(AHORA))
    assert e.codigo == 503 and e.motivo == cg.NO_ES_GMAIL


def test_si_gmail_no_contesta_da_502(gmail, monkeypatch):
    _sembrar(gmail)
    gmail.cortar_en = "FETCH"
    e = _error(cg.listar(AHORA - timedelta(days=1)))
    assert e.codigo == 502 and "Gmail no contestó" in e.motivo
    gmail.cortar_en = None
    monkeypatch.setattr(cg, "PLAZO_COMANDO_S", 0.3)
    gmail.demora = 1.0
    e = _error(cg.listar(AHORA - timedelta(days=1)))
    assert e.codigo == 502
    # Sin servidor del otro lado.
    gmail.cerrar()
    monkeypatch.setattr(cg, "_fabrica", lambda h, p, t: __import__("imaplib").IMAP4("127.0.0.1", 1, timeout=t))
    assert _error(cg.listar(AHORA)).codigo == 502
    # El semáforo quedó libre después de cada error.
    assert cg._SEMAFORO._value == cg.SESIONES_A_LA_VEZ


def test_el_plazo_total_corta_aunque_cada_comando_conteste(gmail, monkeypatch):
    _sembrar(gmail)
    monkeypatch.setattr(cg, "PLAZO_TOTAL_S", 0.4)
    gmail.demora = 0.25
    # Cada FETCH tarda menos que el plazo de un comando, pero el pedido entero se pasa.
    e = _error(cg.abrir(["gm-101", "gm-102", "gm-104"]))
    assert e.codigo == 502


def test_con_el_semaforo_lleno_da_503(gmail, monkeypatch):
    monkeypatch.setattr(cg, "ESPERA_TURNO_S", 0.2)
    tomados = [cg._SEMAFORO.acquire(timeout=1) for _ in range(cg.SESIONES_A_LA_VEZ)]
    try:
        e = _error(cg.listar(AHORA))
        assert e.codigo == 503 and e.motivo == cg.OCUPADA and gmail.conexiones == 0
    finally:
        for t in tomados:
            if t:
                cg._SEMAFORO.release()
    _sembrar(gmail)
    assert len(_correr(cg.listar(AHORA - timedelta(days=1)))["mails"]) == 2


def test_el_event_loop_sigue_andando_mientras_imap_espera(gmail):
    _sembrar(gmail)
    gmail.demora = 0.6

    async def prueba():
        vueltas = 0
        tarea = asyncio.create_task(cg.listar(AHORA - timedelta(days=1)))
        while not tarea.done():
            await asyncio.sleep(0.05)
            vueltas += 1
        return vueltas, await tarea

    vueltas, r = _correr(prueba())
    assert vueltas >= 8 and len(r["mails"]) == 2


def test_dos_lecturas_a_la_vez_usan_dos_sesiones(gmail):
    _sembrar(gmail)
    gmail.demora = 0.3

    async def dos():
        return await asyncio.gather(cg.listar(AHORA - timedelta(days=1)), cg.abrir(["gm-101"]))

    lista, (abiertos, _) = _correr(dos())
    assert len(lista["mails"]) == 2 and abiertos[0]["id"] == "gm-101"
    assert gmail.max_a_la_vez <= cg.SESIONES_A_LA_VEZ and gmail.conexiones == 2


def test_leer_para_decidir_trae_el_mail_y_los_de_ivan_mas_nuevos(gmail):
    gmail.agregar(mail_de_gmail(texto="A PRODUCCIÓN\n", message_id="<m9@ejemplo.test>"), msgid=401,
                  llego=AHORA - timedelta(minutes=60))
    gmail.agregar(mail_de_gmail(texto="NO\n", message_id="<m930@ejemplo.test>"), msgid=402,
                  llego=AHORA - timedelta(minutes=30))
    gmail.agregar(mail_de_gmail(de="Emi <emi@ejemplo.test>", texto="NO\n", message_id="<emi@ejemplo.test>"),
                  msgid=403, llego=AHORA - timedelta(minutes=20))
    gmail.agregar(mail_de_gmail(texto="A PRUEBAS\n", message_id="<antes@ejemplo.test>"), msgid=404,
                  llego=AHORA - timedelta(minutes=90))
    mail, nuevos = _correr(cg.leer_para_decidir("gm-401", {"ivan@ejemplo.test", 'malo"@x.test'}))
    assert mail.id == "gm-401" and mail.texto == "A PRODUCCIÓN\n" and mail.sello.verificado
    assert [m.id for m in nuevos] == ["gm-402"]  # solo de Ivan, solo los más nuevos
    busqueda = [c for c in gmail.comandos if c.startswith("UID SEARCH SINCE")][-1]
    assert 'FROM "ivan@ejemplo.test"' in busqueda and "malo" not in busqueda
    # Uno que no es de Ivan no busca nada más.
    gmail.comandos.clear()
    mail, nuevos = _correr(cg.leer_para_decidir("gm-403", {"ivan@ejemplo.test"}))
    assert nuevos == [] and not any(c.startswith("UID SEARCH SINCE") for c in gmail.comandos)
    # Uno que no está: 422.
    e = _error(cg.leer_para_decidir("gm-999", {"ivan@ejemplo.test"}))
    assert e.codigo == 422 and e.motivo == cg.NO_ESTA
    e = _error(cg.leer_para_decidir("4ef2a1c0-9b7d-4c1e-8a2b-1234567890ab", {"ivan@ejemplo.test"}))
    assert e.codigo == 422 and "Resend" in e.motivo


# ---------------------------------------------------------------------------
# La revisión del 22/12/2026
# ---------------------------------------------------------------------------

def test_los_mails_de_afuera_no_tapan_la_palabra_mas_nueva_de_ivan(gmail):
    """SEARCH FROM encuentra la dirección de Ivan también en el nombre visible. Con ocho mails de afuera así (o con
    su dirección exacta pero sin pasar DMARC) después de su «NO», ese «NO» quedaba fuera de los ocho que se abren."""
    from imap_de_mentira import sello_de_google

    gmail.agregar(mail_de_gmail(texto="A PRODUCCIÓN\n", message_id="<m9@ejemplo.test>"), msgid=401,
                  llego=AHORA - timedelta(minutes=60))
    gmail.agregar(mail_de_gmail(texto="NO\n", message_id="<m930@ejemplo.test>"), msgid=402,
                  llego=AHORA - timedelta(minutes=30))
    for i in range(cg.TOPE_MAS_NUEVOS):
        gmail.agregar(mail_de_gmail(de='"ivan@ejemplo.test" <promo@afuera.test>', texto="reset-password?" * 50,
                                    message_id=f"<x{i}@afuera.test>"), msgid=500 + i,
                      llego=AHORA - timedelta(minutes=20 - i))
        gmail.agregar(mail_de_gmail(de="Ivan <ivan@ejemplo.test>", texto="A PRODUCCIÓN\n",
                                    sello=sello_de_google(dmarc="fail"), message_id=f"<falso{i}@malo.test>"),
                      msgid=600 + i, llego=AHORA - timedelta(minutes=10 - i))
    mail, nuevos = _correr(cg.leer_para_decidir("gm-401", {"ivan@ejemplo.test"}))
    assert [m.id for m in nuevos] == ["gm-402"]
    # Ninguno de los de afuera se abrió entero (solo sus encabezados).
    abiertos = [c for c in gmail.comandos if c.startswith("UID SEARCH X-GM-MSGID")]
    assert abiertos == ["UID SEARCH X-GM-MSGID 401", "UID SEARCH X-GM-MSGID 402"]


def test_lo_propio_no_le_saca_lugar_a_lo_recibido(gmail):
    """`buscar` pide la lista con lo propio y un tope de 500: de la casilla salen también los avisos de la campanita y
    el resumen de precios, cientos por semana. Con el tope antes del filtro, lo recibido hace más de unos días
    quedaba afuera sin que nadie lo notara."""
    gmail.agregar(mail_de_gmail(de="Lucía <lucia@ejemplo.test>", asunto="Re: Pedido", message_id="<lu@ejemplo.test>"),
                  msgid=700, llego=AHORA - timedelta(days=10))
    for i in range(520):
        gmail.agregar(mail_de_gmail(de=f"Core Tienda <{CASILLA}>", para="emi@ejemplo.test", asunto=f"Aviso {i}",
                                    message_id=f"<aviso{i}@gmail.test>"), msgid=1000 + i,
                      llego=AHORA - timedelta(hours=100 - i / 10), etiquetas=["\\Sent"])
    gmail.agregar(mail_de_gmail(de=f"Clara · Escuadrón Lechuza <{CASILLA}>", para="emi@ejemplo.test",
                                asunto="🌙 Informe", message_id="<informe@gmail.test>"), msgid=2000,
                  llego=AHORA - timedelta(days=20), etiquetas=["\\Sent"])
    r = _correr(cg.listar(AHORA - timedelta(days=60), propios=True, limite=500,
                          es_del_escuadron=lambda mid: mid == "<informe@gmail.test>"))
    assert [(m["id"], m["tipo"]) for m in r["mails"]] == [("gm-700", "recibido"), ("gm-2000", "mandado")]
    assert r["hay_mas"] is False
    # Lo propio se miró primero solo con su Message-ID; los encabezados enteros, solo del que salió por la plataforma.
    uid = {m.msgid: m.uid for m in gmail.mails}
    enteros = {c.split(" ")[2] for c in gmail.comandos if c.startswith("UID FETCH") and "AUTHENTICATION-RESULTS" in c}
    assert enteros == {str(uid[700]), str(uid[2000])}


def test_la_lista_cuenta_lo_de_confianza_que_cayo_en_spam(gmail):
    """Gmail no pone Spam en «Todos»: una respuesta de alguien de Tienda que cae ahí no la veía nadie."""
    gmail.agregar(mail_de_gmail(asunto="Re: Informe", message_id="<a@ejemplo.test>"), msgid=101,
                  llego=AHORA - timedelta(hours=1))
    gmail.agregar(mail_de_gmail(de="Emi <emi@ejemplo.test>", message_id="<s1@ejemplo.test>"), msgid=801,
                  llego=AHORA - timedelta(hours=2), spam=True)
    gmail.agregar(mail_de_gmail(de="Promo <promo@afuera.test>", message_id="<s2@afuera.test>"), msgid=802,
                  llego=AHORA - timedelta(hours=2), spam=True)
    gmail.agregar(mail_de_gmail(de="Emi <emi@ejemplo.test>", message_id="<s3@ejemplo.test>"), msgid=803,
                  llego=AHORA - timedelta(days=5), spam=True)
    r = _correr(cg.listar(AHORA - timedelta(days=1)))
    assert [m["id"] for m in r["mails"]] == ["gm-101"] and r["spam_de_confianza"] == 1
    assert 'EXAMINE "[Gmail]/Spam"' in gmail.comandos and gmail.comandos[-1] == "LOGOUT"
    # Sin Spam visible por IMAP, la lista sale igual (sin el número).
    gmail.carpeta_spam = ""
    cg._carpeta_conocida = None
    cg._carpeta_spam = None
    r = _correr(cg.listar(AHORA - timedelta(days=1)))
    assert [m["id"] for m in r["mails"]] == ["gm-101"] and r["spam_de_confianza"] is None


def test_la_clave_rechazada_dice_lo_que_contesto_gmail(gmail, monkeypatch):
    """Gmail rechaza el LOGIN por la contraseña, pero también por «Too many simultaneous connections» o «Please log
    in via your web browser»: el detalle dice cuál (sin direcciones), y ya no manda a buscar un interruptor de IMAP
    que en Gmail no existe."""
    monkeypatch.setattr(cg.settings, "SMTP_PASSWORD", "otra-clave")
    e = _error(cg.listar(AHORA))
    assert e.codigo == 503 and "Invalid credentials" in e.motivo and "otra-clave" not in e.motivo
    assert "POP/IMAP" not in e.motivo
    gmail.rechazo_del_login = f"[ALERT] Too many simultaneous connections for {CASILLA}. (Failure)"
    e = _error(cg.listar(AHORA))
    assert "Too many simultaneous connections" in e.motivo and CASILLA not in e.motivo
