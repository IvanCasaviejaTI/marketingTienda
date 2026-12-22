"""La guía de uso y lo que sabe Don Tino salen de la misma fuente (25/11/2026).

Ivan: "hay que actualizar la guía de uso y fijarse que Don Tino pueda manejar
toda la app". La guía vive en app/services/guia.py: de ahí la pantalla
(/ayuda, GET /guia) y el prompt de Don Tino. Lo que se fija acá: cada tipo de
cuenta ve lo suyo, no quedan cosas que ya no existen, y Don Tino lleva el
mismo texto.
"""
import asyncio
from types import SimpleNamespace

from app.services import guia
from permisos_de_hoy import como_hoy


def _usuario(*permisos, externo=False, super_=False, mundos=("tienda_inglesa",), alc="todo", uid=1):
    # Con los permisos de después de la 0097: quien ve el calendario tiene
    # también Mis tareas y el Tablero (la agencia, solo su tablero).
    return SimpleNamespace(
        id=uid, is_superuser=super_, es_externo=externo, permissions=como_hoy(permisos, externo), mundos=list(mundos),
        calendario_alcance=alc, empresa="Publicis" if externo else None,
    )


EQUIPO = _usuario("calendario.view", "calendario.edit", "calendario.tareas", "calendario.pedidos", "ai.don_tino",
                  "cenefas.view")
AGENCIA = _usuario("calendario.view", externo=True, alc="nada")
LOCAL = _usuario("ai.don_tino", mundos=("redexpres",))


def _claves(usuario, local=False):
    return [s.clave for s in guia.secciones_para(usuario, local)]


def test_el_equipo_ve_el_nucleo_y_sus_herramientas():
    claves = _claves(EQUIPO)
    for c in ("primeros-pasos", "calendario", "ficha", "crear-tarea", "tablero", "tarjeta", "revisar", "mis-tareas",
              "cenefas", "don-tino"):
        assert c in claves, c
    # Lo que no tiene, no.
    for c in ("agencia", "mi-pedido", "fotos", "planilla", "finanzas", "admin", "precios", "escuadron"):
        assert c not in claves, c


def test_la_oficina_sale_a_quien_la_tiene():
    """La oficina del Escuadrón (14/12/2026; antes Clara): su sección va antes
    de la de Don Tino, solo con `escuadron.oficina`. Y tenerla no hace a un
    local "del equipo" (está en todos los mundos, como Don Tino)."""
    claves = _claves(_usuario(*EQUIPO.permissions, "escuadron.oficina"))
    assert "escuadron" in claves and claves.index("escuadron") == claves.index("don-tino") - 1
    local_con_oficina = _usuario("ai.don_tino", "escuadron.oficina", mundos=("redexpres",))
    assert _claves(local_con_oficina, local=True) == ["primeros-pasos", "mi-pedido", "fotos", "escuadron", "don-tino"]
    assert guia.audiencias_de(local_con_oficina, True) == frozenset({guia.LOCAL})


def test_quien_solo_pide_cambios_ve_como_pedirlos_y_no_lo_de_la_oficina():
    """Desde el 21/12/2026 «Pedirle cambios al Escuadrón» alcanza solo: quien lo tiene sin la oficina ve en la guía
    cómo pedir y aprobar su plan («Tus pedidos»), y no cómo se usa la oficina, donde no entra."""
    def partes(usuario):
        oficina = next(s for s in guia.secciones_para(usuario, False) if s.clave == "escuadron")
        return [p.titulo for p in oficina.partes], " ".join(x for p in oficina.partes for x in p.puntos)

    titulos, texto = partes(_usuario(*EQUIPO.permissions, "escuadron.pedir"))
    assert titulos == ["Pedirles un cambio"]
    assert "**Tus pedidos**" in texto and "alcanza solo, sin la oficina" in texto
    # Con la oficina, todo.
    titulos, _ = partes(_usuario(*EQUIPO.permissions, "escuadron.oficina"))
    assert titulos == ["Cómo se usa", "Qué hace cada uno", "Pedirles un cambio", "Qué no hacen"]
    # Una cuenta externa con el permiso tildado, no (no le sirve).
    assert "escuadron" not in _claves(_usuario("calendario.view", "escuadron.pedir", externo=True, alc="nada"))


def test_la_agencia_ve_solo_lo_suyo():
    claves = _claves(AGENCIA)
    assert claves == ["primeros-pasos", "tarjeta", "agencia"]
    # De lo básico, solo su menú: ni el de Tienda ni el de los locales.
    basico = guia.secciones_para(AGENCIA, False)[0]
    textos = " ".join(p for parte in basico.partes for p in parte.puntos)
    assert "Mi tablero" in textos and "Fotos para subir" not in textos and "Herramientas" not in textos


def test_un_local_ve_su_pedido_y_sus_fotos():
    assert _claves(LOCAL, local=True) == ["primeros-pasos", "mi-pedido", "fotos", "don-tino"]


def test_quien_no_ve_el_calendario_no_tiene_su_guia_pero_si_mis_tareas_y_el_tablero():
    sin_cal = _usuario("calendario.view", "calendario.pedidos", alc="nada")
    claves = _claves(sin_cal)
    assert "calendario" not in claves and "ficha" not in claves
    assert "mis-tareas" in claves and "tablero" in claves


def test_las_partes_se_recortan_por_permiso_y_mundo():
    # Sin calendario.edit: no le explica cómo crear acciones.
    solo_ver = _usuario("calendario.view")
    cal = next(s for s in guia.secciones_para(solo_ver, False) if s.clave == "calendario")
    assert "Crear y cambiar acciones" not in [p.titulo for p in cal.partes]
    # Fuera de Tienda Inglesa no aparece lo de los headers ni el Excel del cronograma.
    redex = _usuario("calendario.view", "calendario.edit", mundos=("redexpres",))
    cal = next(s for s in guia.secciones_para(redex, False) if s.clave == "calendario")
    titulos = [p.titulo for p in cal.partes]
    assert "Envíos, Retail Media y headers" not in titulos and "De dónde salen las fechas" not in titulos


def test_el_superadmin_ve_todo_lo_del_equipo():
    claves = _claves(_usuario(super_=True))
    for c in ("planilla", "colocacion", "finanzas", "admin", "precios", "rrss", "medios", "convertidor", "escuadron"):
        assert c in claves, c


def test_no_quedan_cosas_que_ya_no_existen():
    texto = guia.como_texto()
    # Una tarea = un pedido (0090): ni subtareas ni «Pedir una pieza» como botón.
    assert "Subtarea" not in texto and "**Pedir una pieza**" not in texto
    assert texto.count("subtareas") == 1  # solo el «Ya no hay subtareas»
    # La revisión: Avanzar y Aprobar y terminar, no "Aprobar" a secas.
    assert "**Avanzar**" in texto and "**Aprobar y terminar**" in texto
    assert "**Aprobar**" not in texto
    # La ficha ya no tiene pestañas.
    assert "pestaña Tareas" not in texto
    # La validación de RRSS ya no guarda historial (26/11/2026): cada una se
    # borra sola a las 24 horas, y la pestaña se llama «Las de hoy».
    rrss = next(s for s in guia.SECCIONES if s.clave == "rrss")
    rrss_texto = guia.como_texto((rrss,))
    assert "Historial" not in rrss_texto
    assert "**Las de hoy**" in rrss_texto and "24 horas" in rrss_texto
    # El tablero (H-005, 27/11/2026): mover a Finalizado aprueba la tarjeta;
    # la Guía decía que «no entrega ni aprueba nada». Desde el 15/12/2026
    # soltarla ahí abre la revisión (si está esperando feedback y te toca) o
    # pregunta antes, y la Guía lo cuenta así.
    # Y las pestañas son una por agencia, no los tres tableros fijos de antes.
    tablero = guia.como_texto(tuple(s for s in guia.SECCIONES if s.clave == "tablero"))
    assert "no entrega ni aprueba nada" not in tablero
    assert "y Otras" not in tablero
    assert "Si la soltás en **Finalizado** desde Esperando feedback" in tablero
    assert "se abre la revisión" in tablero and "te pregunta antes" in tablero
    assert "la da por aprobada sin que nadie la revise" in tablero
    assert "Una pestaña por agencia" in tablero


def test_la_tarjeta_no_numera_versiones_ni_entregas():
    """Ivan (25-26/11/2026): "eliminar «entrega 1, entrega 2, entrega 3…»".
    La guía (y con ella Don Tino) habla de lo que se mandó y de envíos, no de
    versiones, rondas ni «Entrega N»; y el pedido va primero en la tarjeta."""
    texto = guia.como_texto()
    tarjeta = " ".join(p for s in guia.SECCIONES if s.clave in ("tablero", "tarjeta", "revisar", "agencia")
                       for parte in s.partes for p in parte.puntos)
    for palabra in ("versión", "versiones", "ronda", "Entrega 2"):
        assert palabra not in tarjeta, palabra
    assert "versión nueva" not in texto and "la última versión" not in texto
    que_tiene = next(s for s in guia.SECCIONES if s.clave == "tarjeta").partes[0].puntos
    assert "**Lo que se pidió" in que_tiene[0]
    # El botón se llama como en la pantalla (26/11/2026): «Mandar a aprobar», y
    # lo que no va en un envío se cuenta en la nota, sin «¿Por qué no va todo?».
    assert "**Mandar a aprobar**" in tarjeta and "**Volver a mandar**" in tarjeta
    assert "**Entregar**" not in texto and "¿Por qué no va todo?" not in texto


def test_mis_tareas_la_tarjeta_y_para_revisar_como_se_ven():
    """Ivan (02/12/2026): Mis tareas, una lista agrupada por a quién le toca;
    la ficha, cada parte en su recuadro; «Para revisar», agrupada por estado.
    La guía (y con ella Don Tino) cuenta lo que se ve, no lo de antes."""
    def texto_de(clave):
        return " ".join(p for s in guia.SECCIONES if s.clave == clave for parte in s.partes for p in parte.puntos)

    mis_tareas = texto_de("mis-tareas")
    assert "**Te toca**" in mis_tareas and "**Esperando a otros**" in mis_tareas and "**Hechas**" in mis_tareas
    assert "lo que espera tu decisión (para revisar)" not in mis_tareas
    assert "en su recuadro" in texto_de("tarjeta")
    # (03/12/2026) El título de cada parte es negro: lo gris es la franja.
    assert "con el título en gris" not in texto_de("tarjeta")
    revisar = texto_de("revisar")
    assert revisar.index("**Falta**") < revisar.index("**Revisar**") < revisar.index("**Bien**")
    assert "una sola lista" not in revisar


def test_don_tino_lleva_la_misma_guia():
    from app.api.routes import chat

    assert guia.como_texto(base_url=chat._BASE_URL) in chat._SYSTEM_PROMPT
    for s in guia.SECCIONES:
        assert s.titulo in chat._SYSTEM_PROMPT


def test_el_chat_le_dice_que_partes_puede_usar():
    from app.api.routes import chat

    texto = chat._contexto_del_dia(EQUIPO, secciones=["El calendario", "Tableros"])
    assert "De la guía, puede usar: El calendario; Tableros." in texto
    assert "De la guía" not in chat._contexto_del_dia(EQUIPO)


def test_el_json_de_la_pantalla():
    secciones = guia.como_json(guia.secciones_para(LOCAL, True))
    pedido = next(s for s in secciones if s["clave"] == "mi-pedido")
    assert pedido["ruta"] == "/redexpres/mi-pedido" and pedido["icono"]
    assert pedido["partes"][0]["titulo"] == "Cargar" and pedido["partes"][0]["puntos"]
    assert set(pedido["partes"][0]) == {"titulo", "puntos", "numerada"}


class _DbSinLocal:
    async def execute(self, *_a, **_k):
        return SimpleNamespace(first=lambda: None)


class _DbConLocal:
    async def execute(self, *_a, **_k):
        return SimpleNamespace(first=lambda: (7,))


def test_la_ruta_manda_lo_de_cada_uno():
    from app.api.routes.guia import ver_guia

    agencia = asyncio.run(ver_guia(current_user=AGENCIA, db=_DbSinLocal()))
    assert [s["clave"] for s in agencia["secciones"]] == ["primeros-pasos", "tarjeta", "agencia"]
    local = asyncio.run(ver_guia(current_user=LOCAL, db=_DbConLocal()))
    assert "mi-pedido" in [s["clave"] for s in local["secciones"]]


def test_la_agencia_llega_a_la_guia_y_a_nada_mas_nuevo():
    from app.core import externos

    assert externos.ruta_permitida("/api/v1/guia", "/api/v1")
    assert not externos.ruta_permitida("/api/v1/guiax", "/api/v1")


def test_administracion_se_explica_solo_a_quien_administra():
    # H-126: Administración está fija abajo del menú. La Guía lo dice con la
    # misma palabra que el menú y la página, y solo a quien la tiene.
    def menu(usuario):
        basico = guia.secciones_para(usuario, False)[0]
        return " ".join(p for parte in basico.partes for p in parte.puntos)

    assert "**Administración**" in menu(_usuario(super_=True))
    assert "**Administración**" in menu(_usuario("calendario.view", "platform.admin"))
    assert "**Administración**" not in menu(EQUIPO)
    assert "**Administración**" not in menu(AGENCIA)
    assert "**Administración**" not in guia.como_json(guia.secciones_para(LOCAL, True)).__str__()
    assert "En Administrador" not in guia.como_texto()


def test_al_local_no_le_dice_que_cambie_la_contrasena():
    # H-084: el usuario del local es compartido y el servidor no le deja
    # cambiar la contraseña. La Guía le dice quién la cambia, no que la cambie él.
    def perfil(usuario, tiene_local):
        basico = guia.secciones_para(usuario, tiene_local)[0]
        return " ".join(p for parte in basico.partes if parte.titulo == "Tu perfil" for p in parte.puntos)

    del_local = perfil(LOCAL, True)
    assert "cambiar la contraseña" not in del_local
    assert "la cambia quien administra Core Tienda" in del_local
    assert "cambiar la contraseña" in perfil(EQUIPO, False)
    assert "cambiar la contraseña" in perfil(AGENCIA, False)


def test_al_local_no_le_dice_que_la_contrasena_vence():
    # H-084: el usuario del local no tiene que cambiar la contraseña cada 60
    # días (core/deps.py lo deja afuera); el equipo y la agencia sí.
    def entrar(usuario, tiene_local):
        basico = guia.secciones_para(usuario, tiene_local)[0]
        return " ".join(p for parte in basico.partes if parte.titulo == "Entrar" for p in parte.puntos)

    assert "60 días" not in entrar(LOCAL, True)
    assert "¿Olvidaste tu contraseña?" in entrar(LOCAL, True)
    assert "60 días" in entrar(EQUIPO, False)
    assert "60 días" in entrar(AGENCIA, False)


def test_cada_pantalla_con_su_casilla_en_la_guia():
    """Desde el 03/12/2026 Mis tareas, el Tablero, Colocación, el Convertidor,
    GA4, Campañas y las Listas tienen su permiso: la guía muestra cada sección
    a quien tiene el de esa pantalla."""
    claves = lambda u: [x.clave for x in guia.secciones_para(u, False)]  # noqa: E731
    solo_tareas = SimpleNamespace(id=1, is_superuser=False, es_externo=False, permissions=["tareas.view"],
                                  mundos=["tienda_inglesa"], calendario_alcance="todo", empresa=None)
    assert "mis-tareas" in claves(solo_tareas)
    assert "tarjeta" in claves(solo_tareas)
    assert "tablero" not in claves(solo_tareas) and "calendario" not in claves(solo_tareas)
    solo_listas = SimpleNamespace(id=1, is_superuser=False, es_externo=False, permissions=["precios.listas"],
                                  mundos=["tienda_inglesa"], calendario_alcance="todo", empresa=None)
    assert "precios" in claves(solo_listas)

