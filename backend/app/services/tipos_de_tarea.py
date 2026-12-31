"""Los tipos de tarea, con las opciones que se tildan al pedirlas (0070).

Pedido de Ivan (16/11/2026): al crear la tarea en la acción se elige el tipo y
se despliegan opciones para tildar, cada una con su medida al lado ("Header ·
web 1920×416 · mobile 640×260"), así la agencia la ve sin buscarla; la
descripción a mano es opcional. La tarjeta se llama sola "<Nombre de la
acción> - <Tipo>" ("Ciberlunes - Banners"), así se encuentra escribiendo el
nombre de la acción.

ESTE ES EL ÚNICO LUGAR DONDE SE EDITA EL CATÁLOGO. La pantalla lo pide al
servidor (GET /calendario/tipos-de-tarea) y no tiene una copia: agregar una
medida es agregar UNA línea acá y desplegar el backend. Las medidas son las
que mandó Ivan el 16/11/2026 (su planilla "Medidas banners", "Medidas EMM",
"Envío WhatsApp" y las de cenefas en hoja A4).

Cada tipo:
- `clave`: lo que se guarda en `calendario_tareas.tipo`. No se cambia nunca
  (las tareas viejas lo tienen guardado); el nombre sí se puede cambiar.
- `nombre`: lo que va en el nombre de la tarjeta ("Ciberlunes - Banners").
- `opciones`: lo que se tilda, cada una con su `medida` (o None).
- `otras`: si se pueden agregar opciones escritas a mano ("Otro…").
- `medida`: la medida del tipo entero, cuando no hay opciones (WhatsApp).
- `campos`: datos de más para elegir (el CTA de un banner, cuántos bloques
  lleva un mailing). Cada uno con `clave`, `nombre` y `opciones` (se elige
  una) o `minimo`/`maximo` (un número), o con `tipo` (17/11/2026): "texto"
  (con `largo`), "link" (http o https) o "fechaHora" (AAAA-MM-DDTHH:MM).
- `bajada`: una ayuda corta debajo del tipo.
- `pieza`: el tipo de pieza de las entregas (TIPOS_DE_PIEZA en
  app/services/entregas.py) con el que nace: decide qué campos trae
  "Más opciones".
- `px` (del tipo entero, WhatsApp), `web`/`mobile` (de un banner) y
  `proporcion` (de redes): la medida en números, para saber sola, sin la
  IA, si en una entrega falta alguna pieza (21/11/2026, ver
  `piezas_del_pedido`). No viajan a la pantalla con el catálogo.
- `sku` (02/12/2026): cada archivo que se entrega lleva el SKU del producto,
  y sin él no se manda (ver `pide_sku` y `requiere_sku` en
  app/services/entregas.py). Hoy, Destacados.
- `codigo` (31/12/2026), del tipo y de cada opción: la nomenclatura de lo
  que se entrega (app/services/nomenclatura.py). Ivan: «el nombre de cada
  banner tendría que ser slider / la acción / 2026 octubre (…) así la
  plataforma puede medir si están bien los tamaños, los pesos, los
  formatos». El archivo se llama «BANNER-HEADER-WEB_Ciberlunes_2026-11.jpg»:
  el código del tipo, el de la opción y, si tiene las dos medidas, WEB o
  MOBILE. Como la `clave`, un código no se cambia una vez que se usa (los
  archivos ya nombrados lo llevan). `alias`: otras formas de escribir el del
  tipo que también se entienden (BAN, REDES).
- `formatos` (31/12/2026): las extensiones en que va lo que se entrega, si
  el tipo lo dice (los banners, en JPG, PNG o WebP; las cenefas, en PDF).
  Sin `formatos`, cualquiera. `regla` de una opción: la medida que no es un
  ancho×alto fijo (el EMM: 600 de ancho y el alto entre tanto y tanto; las
  pantallas: horizontal o vertical).
- `aviso_de_peso` (31/12/2026), del tipo o de una opción: desde cuánto pesa
  de más el original (`kb`) y para qué es («un banner web»); en los banners
  con versión mobile, `mobile_kb` y `mobile_para`. Ivan: no hay tope, pero se
  avisa cuando un archivo pesa mucho (nunca frena). Lo impreso (cenefas, POP,
  escribana) no lleva aviso.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import datetime


def _px(ancho: int, alto: int) -> str:
    return f"{ancho}×{alto}"


def banner(nombre: str, web: tuple[int, int], mobile: tuple[int, int] | None = None, *, codigo: str) -> dict:
    """Una medida de banner: web ancho×alto y, si hay, mobile ancho×alto.
    `codigo`: el de la nomenclatura («HEADER»)."""
    medida = f"web {_px(*web)}" + (f" · mobile {_px(*mobile)}" if mobile else "")
    return {"nombre": nombre, "medida": medida, "web": web, "mobile": mobile, "codigo": codigo}


def opcion(nombre: str, medida: str | None = None, *, codigo: str, proporcion: tuple[int, int] | None = None,
           regla: dict | None = None, aviso_de_peso: dict | None = None) -> dict:
    o = {"nombre": nombre, "medida": medida, "codigo": codigo}
    if proporcion:
        o["proporcion"] = proporcion
    if regla:
        o["regla"] = regla
    if aviso_de_peso:
        o["aviso_de_peso"] = aviso_de_peso
    return o


# Los formatos de lo que se entrega (31/12/2026, ver `formatos` arriba).
IMAGENES_WEB = ("jpg", "png", "webp")
SOLO_PDF = ("pdf",)


TIPOS_DE_TAREA: list[dict] = [
    {
        "clave": "banners", "nombre": "Banners", "pieza": "banner", "otras": True,
        "codigo": "BANNER", "alias": ["BAN"], "formatos": IMAGENES_WEB,
        "aviso_de_peso": {"kb": 500, "para": "un banner web", "mobile_kb": 300, "mobile_para": "un banner mobile"},
        "bajada": "Medidas en px.",
        "opciones": [
            banner("Header", (1920, 416), (640, 260), codigo="HEADER"),
            banner("Slider fila (normal)", (1200, 179), (640, 260), codigo="SLIDER"),
            banner("Slider fila fino", (1200, 62), (640, 202), codigo="SLIDER-FINO"),
            banner("Carrito", (368, 140), codigo="CARRITO"),
            banner("Checkout", (412, 157), codigo="CHECKOUT"),
            banner("Menú principal", (625, 450), codigo="MENU-PRINCIPAL"),
            banner("Menú secundario", (313, 450), codigo="MENU-SECUNDARIO"),
            banner("Búsqueda/Categoría", (1390, 207), codigo="BUSQUEDA"),
            banner("Cocardas", (112, 70), codigo="COCARDA"),
            banner("Bases y condiciones", (1200, 100), (640, 260), codigo="BASES"),
            banner("Foto receta", (1200, 900), codigo="FOTO-RECETA"),
            banner("Foto producto", (1200, 900), codigo="FOTO-PRODUCTO"),
            banner("Dobles", (590, 240), (315, 405), codigo="DOBLE"),
            banner("Triples", (390, 240), (206, 265), codigo="TRIPLE"),
            banner("Cuádruples", (290, 240), (155, 200), codigo="CUADRUPLE"),
            banner("Quíntuples", (230, 230), codigo="QUINTUPLE"),
            banner("Séxtuples", (190, 182), codigo="SEXTUPLE"),
            banner("Séptuples", (162, 158), codigo="SEPTUPLE"),
            banner("Óctuples", (140, 140), codigo="OCTUPLE"),
            banner("Cuenta regresiva", (1200, 400), codigo="CUENTA-REGRESIVA"),
        ],
        # A veces piden cambiar el CTA: estos son los permitidos.
        "campos": [
            {"clave": "cta", "nombre": "CTA", "opciones": ["Ver ofertas", "Ver más", "Ver mailing", "Ver mis cupones", "Participar"]},
        ],
    },
    {
        # Ivan (02/12/2026): «si son una tarea de destacados, OBLIGADAMENTE DEBEN
        # PONER EL SKU del producto: si no ponen el SKU no pueden avanzar ni hacer
        # el envío». Cada archivo es un producto y lleva su SKU (ver pide_sku).
        "clave": "destacados", "nombre": "Destacados", "pieza": "banner", "otras": True, "sku": True,
        "codigo": "DESTACADO", "alias": ["DEST"], "aviso_de_peso": {"kb": 500, "para": "un destacado"},
        "bajada": "Cada archivo es un producto: la agencia pone el SKU de cada uno.",
        "opciones": [],  # las medidas, cuando Ivan las pase: una línea cada una, como en Banners
    },
    {
        # La hoja "Medidas EMM" de Ivan: el email marketing (lo que llega por mail).
        "clave": "emm", "nombre": "Email marketing (EMM)", "pieza": "mailing", "otras": False,
        "codigo": "EMM", "alias": ["EMAIL", "EMAILING"], "formatos": IMAGENES_WEB,
        "aviso_de_peso": {"kb": 1024, "para": "una imagen de mail"},
        "opciones": [
            opcion("Una sola imagen", "600 px de ancho fijo · alto máx. 1600 px", codigo="UNICA",
                   regla={"ancho": 600, "alto_max": 1600}),
            opcion("En bloques",
                   "bloques de 600 × 227–283 px · banner interno 570 px · entran 5 bloques altos o 7 bajos",
                   codigo="BLOQUE", regla={"ancho": 600, "alto_min": 227, "alto_max": 283}),
        ],
        "campos": [
            {"clave": "bloques", "nombre": "Cantidad de bloques", "minimo": 1, "maximo": 7, "para": "En bloques"},
        ],
    },
    {
        # Redes sociales (Ivan, 17/11/2026): se pide por proporción, "1:1,
        # 4:5, 9:16, 16:9". Sin medida en px: lo que se pide es la proporción.
        "clave": "redes", "nombre": "Redes sociales", "pieza": "redes", "otras": False,
        "codigo": "RRSS", "alias": ["REDES", "RS"], "aviso_de_peso": {"kb": 5 * 1024, "para": "una pieza de redes"},
        # Cómo se nombra cada pieza que se pide ("Redes 4:5", ver piezas_del_pedido).
        "corto": "Redes",
        "opciones": [opcion("1:1", codigo="1X1", proporcion=(1, 1)), opcion("4:5", codigo="4X5", proporcion=(4, 5)),
                     opcion("9:16", codigo="9X16", proporcion=(9, 16)),
                     opcion("16:9", codigo="16X9", proporcion=(16, 9))],
    },
    {
        # El folleto o catálogo de ofertas ("DECO NAVIDAD 16 PAG", "CATÁLOGO
        # CANASTAS 44 pag"). El formato es la hoja "Medidas Mailings" de Ivan
        # (impresos): depende del medio que lo reparte.
        "clave": "mailing", "nombre": "Mailing", "pieza": "otro", "otras": False, "codigo": "MAILING",
        "alias": ["FOLLETO"],
        "opciones": [opcion("Digital", codigo="DIGITAL", aviso_de_peso={"kb": 1024, "para": "un mailing digital"}),
                     opcion("Físico (impreso)", codigo="IMPRESO")],
        "bajada": "Antes de armar la pieza, confirmar medio y formato con quien la pide: "
                  "el tamaño depende de cada pedido.",
        "campos": [
            {"clave": "formato", "nombre": "Formato", "opciones": [
                "El País grande · 28 × 34 cm",
                "El País chico · 22,5 × 29,5 cm",
                "CM grande · 27,5 × 34 cm",
                "CM chico · 21 × 29,7 cm (A4)",
                "A4 · 21 × 29,7 cm (mailing, volantes, dípticos)",
                "A5 · 14,8 × 21 cm (volantes y similares)",
            ]},
            {"clave": "paginas", "nombre": "Cantidad de páginas", "minimo": 1, "maximo": 200},
        ],
    },
    {
        "clave": "whatsapp", "nombre": "Envío WhatsApp", "pieza": "otro", "otras": False,
        "codigo": "WHATSAPP", "alias": ["WPP", "WSP"], "formatos": IMAGENES_WEB,
        "aviso_de_peso": {"kb": 5 * 1024, "para": "una imagen de WhatsApp"},
        "opciones": [], "medida": "imagen de 1080×1350 px · 4:5 vertical", "px": (1080, 1350),
    },
    {
        # Push (17/11/2026): faltaba entre las piezas que pide el equipo. Sin
        # opciones para tildar; lleva título, link de destino y cuándo sale
        # (Ivan: "descripción y título de la push... link de destino, y la
        # fecha y hora"). El texto de la push va en la descripción.
        "clave": "push", "nombre": "Push", "pieza": "otro", "otras": False, "codigo": "PUSH",
        "opciones": [],
        "bajada": "El texto de la push va en la descripción.",
        "campos": [
            {"clave": "titulo", "nombre": "Título de la push", "tipo": "texto", "largo": 120},
            {"clave": "link", "nombre": "Link de destino", "tipo": "link"},
            {"clave": "envio", "nombre": "Fecha y hora de envío", "tipo": "fechaHora"},
        ],
    },
    {
        "clave": "cenefas", "nombre": "Cenefas", "pieza": "cenefa", "otras": True,
        # En PDF: es lo que va a imprenta (ver piezas_del_pedido).
        "codigo": "CENEFA", "formatos": SOLO_PDF,
        "bajada": "En hoja A4.",
        "opciones": [
            opcion("A4", "1 por hoja · 210×297 mm", codigo="A4"),
            opcion("A5", "2 por hoja · 210×148,5 mm", codigo="A5"),
            opcion("3xA4", "3 por hoja · 210×99 mm", codigo="3XA4"),
            opcion("A6", "6 por hoja A4 horizontal · 115×70 mm", codigo="A6"),
        ],
    },
    {
        "clave": "pantallas", "nombre": "Pantallas", "pieza": "otro", "otras": False, "codigo": "PANTALLA",
        "opciones": [opcion("Horizontal", codigo="HORIZONTAL", regla={"orientacion": "horizontal"}),
                     opcion("Vertical", codigo="VERTICAL", regla={"orientacion": "vertical"})],
    },
    {
        # "Cartelería" desde el 17/11/2026: así la llama el equipo ("banners,
        # rrss, cartelería, mailing..."). La clave sigue siendo "material".
        "clave": "material", "nombre": "Cartelería", "pieza": "otro", "otras": True,
        # POP: el material del punto de venta (así lo nombra Ivan).
        "codigo": "POP",
        "opciones": [opcion("Stopper", codigo="STOPPER"), opcion("Clip strip", codigo="CLIP-STRIP"),
                     opcion("Afiche", codigo="AFICHE")],
    },
    {
        "clave": "totem", "nombre": "Tótem", "pieza": "otro", "otras": False, "codigo": "TOTEM",
        "opciones": [],
        "bajada": "Adaptar el key visual. Normalmente no hace falta descripción.",
    },
    # Las de Redexpres (18/11/2026): las tareas de Valentina en cada acción
    # (hoja "Valen" del Excel), como piezas que se suman si hacen falta.
    # Lanzar no va acá: lo trae cada acción sola (0077). Cierre lo crea Valentina a mano.
    {
        "clave": "imprenta", "nombre": "Imprenta", "pieza": "otro", "otras": False, "mundos": ["redexpres"],
        "codigo": "IMPRENTA",
        "opciones": [],
        "bajada": "Mandar a imprenta: unos 10 días antes de que arranque.",
    },
    {
        "clave": "video_monitores", "nombre": "Video monitores", "pieza": "otro", "otras": False,
        "mundos": ["redexpres"], "opciones": [], "codigo": "VIDEO",
        "bajada": "El video de los monitores de los locales: 1 o 2 semanas antes.",
    },
    {
        "clave": "bases_escribana", "nombre": "Bases escribana", "pieza": "otro", "otras": False,
        "mundos": ["redexpres"], "opciones": [], "codigo": "ESCRIBANA",
        "bajada": "Las bases del sorteo para la escribana: un mes antes.",
    },
    {
        "clave": "afiche_bombas", "nombre": "Afiche bombas", "pieza": "otro", "otras": False,
        "mundos": ["redexpres"], "codigo": "BOMBAS",
        "opciones": [opcion("Carne", codigo="CARNE"), opcion("No carne", codigo="NO-CARNE")],
        "bajada": "El afiche de las bombas de la semana.",
    },
    {
        "clave": "otro", "nombre": "Otro", "pieza": "otro", "otras": False, "codigo": "OTRO",
        "opciones": [],
        "bajada": "Contá qué hace falta en la descripción.",
    },
]

_POR_CLAVE = {t["clave"]: t for t in TIPOS_DE_TAREA}
MAX_OPCIONES = 30
LARGO_OPCION = 80


def tipo_de(clave: str | None) -> dict | None:
    return _POR_CLAVE.get(clave or "")


def vale_en(clave: str | None, mundo: str | None) -> bool:
    """Si ese tipo se ofrece en ese mundo: los de Redexpres (Imprenta, Video
    monitores...) solo ahí; el resto, en todos. Un tipo que no existe, no."""
    t = tipo_de(clave)
    if t is None:
        return False
    mundos = t.get("mundos")
    return not mundos or mundo in mundos


def para_la_pantalla() -> list[dict]:
    """El catálogo como lo pide la pantalla. Lleva `pieza` (a qué tipo de
    pieza de las entregas corresponde) para que "Más opciones" arranque con
    el mismo que pondría el servidor."""
    return [
        {
            "clave": t["clave"], "nombre": t["nombre"], "otras": t["otras"],
            # Cada opción con su nombre y su medida para leer, como siempre:
            # los números (`web`, `proporcion`...) son para piezas_del_pedido.
            "opciones": [{"nombre": o["nombre"], "medida": o.get("medida")} for o in t["opciones"]],
            "medida": t.get("medida"), "campos": t.get("campos", []), "bajada": t.get("bajada"),
            "pieza": t.get("pieza"),
            # Solo en esos mundos (los de Redexpres); sin esto, en todos.
            "mundos": t.get("mundos"),
            # Si cada archivo lleva el SKU del producto (02/12/2026: Destacados).
            "sku": pide_sku(t["clave"]),
        }
        for t in TIPOS_DE_TAREA
    ]


def pide_sku(clave: str | None) -> bool:
    """Si en ese tipo de tarea cada archivo que se entrega lleva el SKU del
    producto (Destacados). Cualquier otra tarjeta se puede marcar a mano desde
    «Editar» (`calendario_entregas.pide_sku`): la regla entera está en
    `requiere_sku` (app/services/entregas.py). Pura."""
    t = tipo_de(clave)
    return bool(t and t.get("sku"))


# Hasta cuántas letras el título de una tarjeta sin tipo como base de un nombre.
LARGO_TITULO_BASE = 60

# «Otro»: el tipo que no dice nada de la pieza. Es el que guarda el servidor
# para una tarjeta sin acción hecha con «Otra cosa» (sin_accion.TIPO_POR_DEFECTO).
# Para los nombres de los archivos cuenta como sin tipo: la tarjeta «Placa
# redes Año Nuevo» no puede dar «Otro 1080x1080.png» (H-182, 22/12/2026).
GENERICO = "otro"


def base_generica(clave: str | None, opciones: list[str] | None, titulo: str | None, accion: str | None) -> str:
    """La base del nombre de un archivo que no es de ninguna pieza del pedido
    (o de un pedido sin piezas con medida): «el nombre del tipo de banner»
    (Ivan, 02/12/2026). La limpieza (sin tildes ni caracteres raros) la hace
    nombres_de_archivos al armar el nombre.

    - Con tipo y UNA sola opción tildada, sin medida: «<Tipo> <opción>»
      («Cartelería Stopper», «Cenefas A4», «Pantallas Vertical»).
    - Con tipo: el nombre del tipo («Banners», «Destacados»).
    - Sin tipo («Otra cosa») o con «Otro» (GENERICO): el título sin
      «<acción> - » adelante, hasta 60 letras; si queda vacío, «Pieza». Pura."""
    t = tipo_de(clave) if clave != GENERICO else None
    if t is not None:
        elegidas = [" ".join(str(o).split()) for o in (opciones or []) if str(o).strip()]
        if len(elegidas) == 1 and not piezas_del_pedido(clave, elegidas):
            return f"{t['nombre']} {elegidas[0]}"
        return t["nombre"]
    titulo = " ".join((titulo or "").split())
    accion = " ".join((accion or "").split())
    if accion and titulo.startswith(f"{accion} -"):
        titulo = titulo[len(accion) + 2:].strip()
    return titulo[:LARGO_TITULO_BASE].strip() or "Pieza"


def base_del_zip(clave: str | None, titulo: str | None, accion: str | None) -> str:
    """La base del nombre del ZIP de una entrega: con un tipo del catálogo,
    «<Acción> - <Tipo>» («Navidad - Banners»); sin tipo o con «Otro»
    (GENERICO), el título de la tarjeta («Placa redes Año Nuevo»). Pura."""
    if clave != GENERICO and tipo_de(clave) is not None:
        return nombre_de_tarjeta(accion or "", clave)
    return titulo or ""


def resumen_de_opciones(opciones) -> str:
    """Lo tildado, corto para ir en un nombre: "Cocardas", "Cocardas y
    Dobles", "Header, Carrito y 3 más". Vacío si no se tildó nada."""
    vistas = [" ".join(str(o).split()) for o in (opciones or []) if str(o).strip()]
    if len(vistas) <= 1:
        return vistas[0] if vistas else ""
    if len(vistas) == 2:
        return f"{vistas[0]} y {vistas[1]}"
    return f"{vistas[0]}, {vistas[1]} y {len(vistas) - 2} más"


def nombre_de_tarjeta(accion: str, tipo: str, opciones=None) -> str:
    """"Ciberlunes - Banners" y, con lo tildado, "Ciberlunes - Banners:
    Cocardas y Dobles". Sin el nombre de la acción, solo el tipo.

    H-131 del Escuadrón (01/12/2026): dos pedidos de banners de la misma
    acción salían con el mismo nombre ("Navidad semana 1 - Banners") y la
    agencia no sabía en cuál entregar. Con las piezas en el nombre se
    distinguen en el tablero, en los avisos y en Mis tareas."""
    t = tipo_de(tipo)
    nombre = t["nombre"] if t else (tipo or "").strip()
    accion = " ".join((accion or "").split())
    base = f"{accion} - {nombre}" if accion else nombre
    piezas = resumen_de_opciones(opciones)
    return f"{base}: {piezas}" if piezas else base


def nombre_con_la_accion_nueva(titulo, anterior: str, nueva: str, tipo: str, opciones=None):
    """El nombre automático de una tarjeta con el nombre nuevo de su acción,
    o None si el nombre se escribió a mano (ese se respeta). Reconoce los dos
    automáticos: con lo tildado (desde el 01/12/2026) y sin (los de antes)."""
    if opciones and titulo == nombre_de_tarjeta(anterior, tipo, opciones):
        return nombre_de_tarjeta(nueva, tipo, opciones)
    if titulo == nombre_de_tarjeta(anterior, tipo):
        return nombre_de_tarjeta(nueva, tipo)
    return None


def nombre_con_las_opciones_nuevas(titulo, accion: str, tipo: str, antes, nuevas) -> str | None:
    """El nombre automático de una tarjeta con lo tildado nuevo (H-054,
    30/12/2026: «Cambiar el pedido» deja cambiar las piezas): «Navidad -
    Banners: Header» pasa a «Navidad - Banners: Header y Carrito». None si el
    nombre se escribió a mano (ese se respeta) o si no cambia. Pura."""
    if titulo != nombre_de_tarjeta(accion, tipo, antes):
        return None
    nuevo = nombre_de_tarjeta(accion, tipo, nuevas)
    return nuevo if nuevo != titulo else None


def opciones_validas(clave: str, opciones) -> list[str]:
    """Lo tildado, limpio: sin repetidos (sin mirar mayúsculas), en el orden
    del catálogo y después las escritas a mano. Una opción que no es del
    catálogo solo vale si el tipo deja agregar otras. ValueError con el
    mensaje para la persona."""
    t = tipo_de(clave)
    if t is None:
        raise ValueError("Ese tipo de tarea no existe")
    if opciones is None:
        return []
    if not isinstance(opciones, list):
        raise ValueError("Las opciones no tienen la forma esperada")
    del_catalogo = {o["nombre"].casefold(): o["nombre"] for o in t["opciones"]}
    elegidas: list[str] = []
    vistas: set[str] = set()
    extra: list[str] = []
    for o in opciones:
        if not isinstance(o, str):
            raise ValueError("Las opciones no tienen la forma esperada")
        o = " ".join(o.split())
        if not o or o.casefold() in vistas:
            continue
        if len(o) > LARGO_OPCION:
            raise ValueError(f"«{o[:30]}…» es demasiado largo para una opción")
        vistas.add(o.casefold())
        if o.casefold() in del_catalogo:
            elegidas.append(del_catalogo[o.casefold()])
        elif t["otras"]:
            extra.append(o)
        else:
            raise ValueError(f"«{o}» no es una opción de {t['nombre']}")
    if len(elegidas) + len(extra) > MAX_OPCIONES:
        raise ValueError(f"Son demasiadas opciones (máximo {MAX_OPCIONES})")
    orden = {o["nombre"]: i for i, o in enumerate(t["opciones"])}
    return sorted(elegidas, key=lambda o: orden[o]) + extra


def detalles_validos(clave: str, detalles, opciones: list[str]) -> dict:
    """Los datos de más (el CTA, la cantidad de bloques), limpios. Uno que no
    corresponde a lo tildado (bloques sin "en bloques") no se guarda."""
    t = tipo_de(clave)
    if t is None:
        raise ValueError("Ese tipo de tarea no existe")
    if not detalles:
        return {}
    if not isinstance(detalles, dict):
        raise ValueError("Los datos del pedido no tienen la forma esperada")
    campos = {c["clave"]: c for c in t.get("campos", [])}
    out: dict = {}
    for clave_campo, valor in detalles.items():
        campo = campos.get(clave_campo)
        if campo is None or valor in (None, ""):
            continue
        if campo.get("para") and campo["para"] not in opciones:
            continue
        if "opciones" in campo:
            if valor not in campo["opciones"]:
                raise ValueError(f"«{valor}» no es un {campo['nombre']} permitido")
            out[clave_campo] = valor
        elif campo.get("tipo") == "texto":
            texto = " ".join(valor.split()) if isinstance(valor, str) else None
            if texto is None:
                raise ValueError(f"«{campo['nombre']}» tiene que ser un texto")
            if len(texto) > campo.get("largo", 300):
                raise ValueError(f"«{campo['nombre']}» es demasiado largo (hasta {campo.get('largo', 300)} letras)")
            if texto:
                out[clave_campo] = texto
        elif campo.get("tipo") == "link":
            link = valor.strip() if isinstance(valor, str) else ""
            if not _LINK.match(link) or len(link) > 1000:
                raise ValueError(f"«{campo['nombre']}» tiene que ser un link que empiece con http:// o https://")
            out[clave_campo] = link
        elif campo.get("tipo") == "fechaHora":
            out[clave_campo] = fecha_y_hora_valida(valor, campo["nombre"])
        else:
            try:
                n = int(valor)
            except (TypeError, ValueError, OverflowError):
                # OverflowError: un 1e400 en el JSON llega como infinito, e
                # int(infinito) no es un ValueError: contestaba 500 (16/11/2026).
                raise ValueError(f"«{campo['nombre']}» tiene que ser un número")
            if not (campo.get("minimo", 0) <= n <= campo.get("maximo", 1000)):
                raise ValueError(f"«{campo['nombre']}» va de {campo.get('minimo', 0)} a {campo.get('maximo', 1000)}")
            out[clave_campo] = n
    return out


_LINK = re.compile(r"^https?://[^\s]+$", re.IGNORECASE)


def fecha_y_hora_valida(valor, nombre: str) -> str:
    """'2026-11-20T18:30' (lo que manda un <input type="datetime-local">),
    sin segundos. ValueError con el mensaje para la persona. Pura."""
    texto = valor.strip()[:16] if isinstance(valor, str) else ""
    try:
        cuando = datetime.strptime(texto, "%Y-%m-%dT%H:%M")
    except ValueError:
        raise ValueError(f"«{nombre}» tiene que ser una fecha con hora")
    if not 2000 <= cuando.year <= 2100:
        raise ValueError(f"«{nombre}» tiene un año que no parece real")
    return cuando.strftime("%Y-%m-%dT%H:%M")


def valor_para_leer(campo: dict, valor) -> str:
    """Cómo se lee un dato en la descripción: la fecha y hora como
    "20/11/2026 18:30"; lo demás, tal cual. Pura."""
    if campo.get("tipo") == "fechaHora" and isinstance(valor, str):
        try:
            return datetime.strptime(valor[:16], "%Y-%m-%dT%H:%M").strftime("%d/%m/%Y %H:%M")
        except ValueError:
            return valor
    return str(valor)


def descripcion_del_pedido(clave: str | None, opciones: list[str] | None, detalles: dict | None) -> str | None:
    """Lo que se pidió, con las medidas, para la descripción de la tarjeta y
    el pedido a la agencia (así la ve sin buscarla):

        Banners: Header (web 1920×416 · mobile 640×260), Checkout (web 412×157)
        CTA: Ver ofertas
    """
    t = tipo_de(clave)
    if t is None:
        return None
    medidas = {o["nombre"]: o.get("medida") for o in t["opciones"]}
    lineas = []
    if opciones:
        partes = [f"{o} ({medidas[o]})" if medidas.get(o) else o for o in opciones]
        lineas.append(f"{t['nombre']}: {', '.join(partes)}")
    elif t.get("medida"):
        lineas.append(f"{t['nombre']}: {t['medida']}")
    for campo in t.get("campos", []):
        valor = (detalles or {}).get(campo["clave"])
        if valor not in (None, ""):
            lineas.append(f"{campo['nombre']}: {valor_para_leer(campo, valor)}")
    return "\n".join(lineas) or None


def piezas_del_pedido(clave: str | None, opciones: list[str] | None) -> list[dict]:
    """Las piezas que se pidieron, una por medida, para que la plataforma diga
    sola (sin la IA, y siempre igual) si en una entrega falta alguna. Ivan,
    21/11/2026: "si yo pido 4 banners y me pasan uno, puede ser que lo
    primero que estén haciendo sea pasarme un KV (...) pero cuando son todos
    los banners ahí es donde tiene que analizar y decir 'che, pará, acá
    faltan también los banners X o Y'". La pantalla la compara con las
    medidas de lo que se entrega (frontend/lib/calendario/piezas.ts).

    Cada una es {nombre, ancho, alto, proporcion}: "Header (web)" 1920×416 y
    "Header (mobile)" 640×260 (un banner con mobile da dos piezas; uno sin
    mobile, una sola y sin "(web)": "Checkout"), "Redes 4:5" (de redes
    importa solo la proporción: `proporcion` en True) y el envío de WhatsApp
    1080×1350. Lo que no tiene medida en px ni proporción no entra: las
    opciones escritas a mano, el EMM (600 de ancho y el alto libre), el
    mailing impreso y las cenefas (en milímetros, y se entregan en PDF).
    En el orden de lo tildado. Pura."""
    t = tipo_de(clave)
    if t is None:
        return []

    def pieza(nombre: str, medida: tuple[int, int], proporcion: bool = False) -> dict:
        return {"nombre": nombre, "ancho": medida[0], "alto": medida[1], "proporcion": proporcion}

    piezas: list[dict] = []
    if t.get("px"):
        piezas.append(pieza(t["nombre"], t["px"]))
    del_catalogo = {o["nombre"].casefold(): o for o in t["opciones"]}
    for elegida in opciones or []:
        o = del_catalogo.get(" ".join(str(elegida).split()).casefold())
        if o is None:
            continue
        if o.get("web") and o.get("mobile"):
            piezas += [pieza(f"{o['nombre']} (web)", o["web"]), pieza(f"{o['nombre']} (mobile)", o["mobile"])]
        elif o.get("web"):
            piezas.append(pieza(o["nombre"], o["web"]))
        elif o.get("proporcion"):
            piezas.append(pieza(f"{t.get('corto', t['nombre'])} {o['nombre']}", o["proporcion"], proporcion=True))
    return piezas


def sin_tildes(texto: str | None) -> str:
    """Para buscar: "Ciberlunes - Banners" y "ciberlunes banners" son lo
    mismo. En minúscula, sin tildes ni diéresis."""
    base = unicodedata.normalize("NFKD", (texto or "").casefold())
    return "".join(c for c in base if not unicodedata.combining(c))


def palabras_de_busqueda(texto: str | None) -> list[str]:
    """Lo que escribió la persona, partido en palabras (el guión, la coma y
    los espacios separan). Sin repetidas y hasta 8, para que una búsqueda
    rara no arme una consulta gigante."""
    limpio = "".join(c if c.isalnum() else " " for c in sin_tildes(texto))
    out: list[str] = []
    for p in limpio.split():
        if p not in out:
            out.append(p)
    return out[:8]
