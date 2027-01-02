"""Entregas por fases: la lógica, separada de las rutas.

Pedido de Ivan (15/11/2026): una tarea "tiene fase 1, fase 2, fase 3…; se
entrega, se aprueba o vuelve con correcciones, la agencia devuelve con las
correcciones aplicadas, puede volver otra vez, hasta que se aprueba". Más lo
que aprobó encima: marcar la corrección sobre la pieza, el pedido según el
tipo de pieza, la aprobación en cadena y medir el retrabajo. Las tablas están
en app/models/entregas.py; las rutas, en app/api/routes/entregas.py.

Hubo un "aprobado con cambios" (aprobar y dejar anotados ajustes chicos sin
otra ronda) y se sacó el 19/11/2026 (Ivan: "me resulta raro ese botón. No
creo que sume nada"). Quedan dos decisiones: aprobar o pedir cambios. Las
decisiones viejas guardadas así se siguen leyendo como aprobadas (ver
APRUEBAN).

Lo de arriba de este archivo es puro (sin base) a propósito: las reglas del
flujo —a quién le toca, cuándo una versión queda aprobada, qué pasa con la
tarea— se prueban en tests/test_entregas_por_fases.py sin levantar nada.

El flujo, en corto:

1. Quien lidera marca que la tarea lleva entregas: tipo de pieza, brief,
   fases y la cadena de aprobadores. La primera fase queda en curso.
2. El responsable de la tarea entrega: una versión (ronda 1) con imágenes.
3. La revisa el primer aprobador de la cadena. Si aprueba, pasa al
   siguiente; cuando aprueba el último, la versión queda
   aprobada, la fase también y arranca la siguiente. Si cualquiera pide
   cambios, la versión vuelve: el responsable entrega la ronda 2, tildando
   qué marcas corrigió, y la cadena arranca de nuevo desde el primero (lo
   que cambió lo tienen que ver todos).
4. Aprobada la última fase, la tarea queda hecha sola.
"""
from __future__ import annotations

import asyncio
import json
import logging
import math
import re
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, NamedTuple

from sqlalchemy import and_, func, not_, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models.calendario import CalendarioBarra, CalendarioTarea
from app.models.entregas import (
    CalendarioDecision, CalendarioEntrega, CalendarioFase, CalendarioVersion, CalendarioVersionImagen,
    CalendarioVersionZip,
)
from app.models.notificacion import Notificacion
from app.models.role import PERMISOS_DEL_NUCLEO
from app.services import nombres_de_archivos, tipos_de_tarea

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# El catálogo
# ---------------------------------------------------------------------------

TIPOS_DE_PIEZA: dict[str, str] = {
    "cenefa": "Cenefa",
    "mailing": "Email marketing (EMM)",
    "banner": "Banner web",
    "redes": "Redes",
    "otro": "Otro",
}

# El formulario del pedido a la agencia, según el tipo de pieza: campo -> qué
# es. Una tupla es una lista cerrada de opciones. "detalle" es el texto libre,
# que está en todos (y que se va a poder dictar por voz). Es el mismo que arma
# el formulario del front (frontend/lib/calendario/entregas.ts): si cambia,
# cambia en los dos.
CAMPOS_DEL_BRIEF: dict[str, dict[str, object]] = {
    "cenefa": {
        "medidas": "texto", "cantidad": "numero", "precio": "texto",
        "vigenciaDesde": "fecha", "vigenciaHasta": "fecha", "legales": "largo", "detalle": "largo",
    },
    "mailing": {
        "asunto": "texto", "segmento": "texto", "fechaEnvio": "fecha", "llamado": "texto", "detalle": "largo",
    },
    "banner": {"medidas": "texto", "link": "url", "desde": "fecha", "hasta": "fecha", "detalle": "largo"},
    "redes": {"formato": ("Post", "Story", "Reel", "Carrusel"), "copy": "largo", "fecha": "fecha", "detalle": "largo"},
    "otro": {"detalle": "largo"},
}

# Las fases con las que arranca cada tipo. Se pueden cambiar al crear la tarea.
FASES_POR_DEFECTO: dict[str, list[str]] = {
    "cenefa": ["Boceto", "Arte final"],
    "mailing": ["Boceto", "Arte final"],
    "banner": ["Boceto", "Arte final", "Adaptaciones"],
    "redes": ["Boceto", "Arte final", "Adaptaciones"],
    "otro": ["Boceto", "Arte final"],
}

# No es un tope de trabajo: devolver una entrega aprobada abre otra fase, sin
# límite (Ivan, 17/11/2026: "la idea sería que eso sea infinito"). Es solo el
# freno de un pedido mal armado al configurar las fases a mano.
MAX_FASES = 100
MAX_APROBADORES = 6
# Las imágenes sueltas de un envío (31/12/2026, eran 4). Ivan: «hasta 10
# imágenes está bueno que puedan subir. Más de 10, una carpeta comprimida (…)
# se abre en la plataforma y no hay que descargar nada». Son también los
# lugares de imagen de la ronda: lo que no entra queda en el ZIP, que se guarda
# entero (materiales.MAX_BYTES_ZIP, MAX_ARCHIVOS_ZIP).
MAX_IMAGENES = 10
DEMASIADAS_SUELTAS = (
    f"Son demasiadas imágenes sueltas: entran hasta {MAX_IMAGENES} por envío. Con más de {MAX_IMAGENES}, juntalas en "
    "una carpeta comprimida (ZIP) y subí el ZIP: se abre acá y nadie tiene que bajar nada."
)
# La grande llega comprimida del navegador (1600 px, JPEG 0,75: 50-250 KB).
# Una de 2 MB ya es algo que no pasó por el navegador. La miniatura (320 px)
# pesa 6-20 KB.
MAX_BYTES_IMAGEN = 2 * 1024 * 1024
MAX_BYTES_MINIATURA = 256 * 1024
# Cómo achica el navegador las imágenes de la ronda (frontend/lib/calendario/
# entregas.ts: LADO_MAYOR, LADO_MINIATURA y CALIDAD, que es 0,75). Desde el
# 19/11/2026 el servidor achica igual lo que saca de un ZIP para la ronda (las
# páginas de un PDF, ver app/services/materiales.py): si cambia allá, cambia acá.
LADO_MAYOR = 1600
LADO_MINIATURA = 320
CALIDAD_JPEG = 75
MAX_MARCAS = 40
# Las imágenes de las entregas NO se borran nunca (Ivan, 19/11/2026): son el
# histórico de piezas, el mismo que hoy vive en carpetas por año en SharePoint
# (2023, 2024…), y más adelante van a ir a parar ahí. Mientras estén en la
# base, el único freno es el general de espacio (app/services/espacio.py,
# BASE_TOPE_MB): si se llena, se deja de guardar y se avisa, pero no se
# borra nada. Hasta el 19/11 había una purga (a los 30 días de terminada la
# acción, 120 la versión final): se sacó. La columna `purgada_at` queda por
# las imágenes que esa purga alcanzó a vaciar antes.

ORIGEN = "calendario_entrega"
# Lo que se puede decidir sobre una versión. «Aprobado con cambios» se sacó
# el 19/11/2026 (Ivan: "Sacá la funcionalidad 'aprobado con cambios'").
#
# 'avanzar' es del 25/11/2026 (Ivan: "lo que me pasaron está ok, pero no
# significa que haya terminado la tarea... yo acá le mando que la pieza está
# ok, que pueden avanzar con el resto de los pedidos"): la agencia manda
# primero una pieza para ver si va bien encaminada y después el resto. Es un
# OK a esa ronda que NO aprueba la fase: la ronda vuelve a la agencia, que
# entrega lo que falta en la siguiente, y la fase y la tarea siguen abiertas.
# La versión queda en estado 'avanzar' («OK para avanzar»).
DECISIONES = ("aprobada", "cambios", "avanzar")
AVANZAR = "avanzar"
# Una versión que la agencia reemplazó por otra antes de que la decidieran
# (25/11/2026, Ivan: "que la agencia pueda ir y venir... enviar entregas sin
# esperar nuestra respuesta, mientras la tarjeta no esté aprobada"). Queda en
# el historial (se puede comparar con ella), nadie la decide y no es
# retrabajo: el aprobador ve siempre la última.
REEMPLAZADA = "reemplazada"
# La decisión vieja: no se acepta más, pero en la base hay decisiones de esta
# semana guardadas así y se tienen que seguir leyendo como aprobadas (la
# cadena, el retrabajo y la pantalla no se pueden romper por ellas).
DECISION_VIEJA = "aprobada-con-cambios"
APRUEBAN = ("aprobada", DECISION_VIEJA)
MOMENTOS = ("produccion", "revision", "cambios", "aprobada")

_LARGO_TEXTO = 300
_LARGO_LARGO = 5000
_ANIO_MINIMO, _ANIO_MAXIMO = 2000, 2100


def nuevo_id(prefijo: str) -> str:
    return f"{prefijo}-{secrets.token_hex(8)}"


# ---------------------------------------------------------------------------
# Validaciones (puras)
# ---------------------------------------------------------------------------

def link_valido(v: str | None) -> str | None:
    """El link al original: solo web. Un "javascript:..." en una tarea que ve
    todo el equipo se ejecutaría al tocarlo (lo mismo que se cerró en las
    listas de precios en la auditoría del 15/11/2026)."""
    v = (v or "").strip()
    if not v:
        return None
    if not v.lower().startswith(("http://", "https://")):
        raise ValueError("El link tiene que empezar con http:// o https://")
    if len(v) > 1000:
        raise ValueError("El link es demasiado largo")
    if any(ord(c) < 32 for c in v):
        raise ValueError("El link tiene caracteres que no van")
    return v


# Las piezas del pedido que no venían en una ronda (0087, 21/11/2026): las
# calcula la pantalla por las medidas (frontend/lib/calendario/piezas.ts) y
# viajan con la entrega, con lo que escribió quien entrega en «¿Por qué no va
# todo?». Un pedido de banners tiene hasta 40 piezas (20 opciones, web y
# mobile): 40 nombres alcanzan.
MAX_FALTAN = 40
LARGO_PIEZA = 120
LARGO_POR_QUE = 500


def faltan_validas(texto: str | None) -> list[str] | None:
    """La lista de piezas que faltan, como llega en el formulario (JSON): los
    nombres limpios, sin repetidos, en su orden. La lista vacía es que la
    pantalla midió y no falta ninguna; None (no vino), que no se pudo medir y
    no se sabe. Hasta el 26/11/2026 las dos cosas se guardaban igual y al
    revisar se leía «Ya están todas las piezas del pedido» con el carrito sin
    venir (H-035 de la auditoría del 25/11/2026). ValueError con el mensaje
    para la persona. Pura."""
    if texto is None or not texto.strip():
        return None
    try:
        lista = json.loads(texto)
    except ValueError:
        lista = None
    if not isinstance(lista, list) or not all(isinstance(x, str) for x in lista):
        raise ValueError("La lista de piezas que faltan no tiene la forma esperada")
    if len(lista) > MAX_FALTAN:
        raise ValueError(f"Son demasiadas piezas que faltan (hasta {MAX_FALTAN})")
    limpias: list[str] = []
    for nombre in lista:
        nombre = " ".join(nombre.split())
        if len(nombre) > LARGO_PIEZA:
            raise ValueError(f"«{nombre[:30]}…» es demasiado largo para el nombre de una pieza")
        if nombre and nombre not in limpias:
            limpias.append(nombre)
    return limpias


def por_que_faltan_valido(texto: str | None, faltan: list[str] | None) -> str | None:
    """Lo que escribió quien entrega en «¿Por qué no va todo?», en una línea
    (se lee arriba al revisar, en una línea discreta). Solo si falta algo:
    sin piezas que falten, no hay por qué. ValueError si se pasa. Pura."""
    limpio = " ".join((texto or "").split())
    if len(limpio) > LARGO_POR_QUE:
        raise ValueError(f"«¿Por qué no va todo?» es demasiado largo (hasta {LARGO_POR_QUE} letras)")
    if not faltan:
        return None
    return limpio or None


def _fecha(v: object, nombre: str) -> str:
    try:
        d = date.fromisoformat(str(v))
    except ValueError:
        raise ValueError(f"La fecha de «{nombre}» no es válida")
    if not (_ANIO_MINIMO <= d.year <= _ANIO_MAXIMO):
        raise ValueError(f"La fecha de «{nombre}» no parece real: revisá el año")
    return d.isoformat()


def limpiar_brief(tipo: str, brief: object) -> dict:
    """El pedido a la agencia, con solo los campos de su tipo y cada uno con
    la forma que tiene que tener. Lo vacío no se guarda. Un campo de OTRO tipo
    (quedó de cuando se eligió otro tipo en el formulario) se ignora."""
    if tipo not in CAMPOS_DEL_BRIEF:
        raise ValueError("Ese tipo de pieza no existe")
    if brief is None:
        return {}
    if not isinstance(brief, dict):
        raise ValueError("El pedido a la agencia no tiene la forma esperada")
    campos = CAMPOS_DEL_BRIEF[tipo]
    limpio: dict = {}
    for clave, valor in brief.items():
        if clave not in campos or valor is None:
            continue
        if isinstance(valor, str):
            valor = valor.strip()
            if not valor:
                continue
        clase = campos[clave]
        if isinstance(clase, tuple):
            if valor not in clase:
                raise ValueError(f"«{valor}» no es una opción de {clave}")
        elif clase == "numero":
            try:
                valor = int(valor)
            except (TypeError, ValueError):
                raise ValueError(f"«{clave}» tiene que ser un número")
            if not (0 <= valor <= 1_000_000):
                raise ValueError(f"«{clave}» está fuera de rango")
        elif clase == "fecha":
            valor = _fecha(valor, clave)
        elif clase == "url":
            valor = link_valido(str(valor))
        else:
            valor = str(valor)
            tope = _LARGO_TEXTO if clase == "texto" else _LARGO_LARGO
            if len(valor) > tope:
                raise ValueError(f"«{clave}» es demasiado largo (máximo {tope} caracteres)")
        limpio[clave] = valor
    for desde, hasta in (("vigenciaDesde", "vigenciaHasta"), ("desde", "hasta")):
        if desde in limpio and hasta in limpio and limpio[hasta] < limpio[desde]:
            raise ValueError("La fecha de fin no puede ser anterior a la de inicio")
    return limpio


def nombres_de_fases(nombres: Iterable[str]) -> list[str]:
    limpios = [(n or "").strip() for n in nombres]
    if not limpios:
        raise ValueError("Tiene que haber al menos una fase")
    if len(limpios) > MAX_FASES:
        raise ValueError(f"Son demasiadas fases (máximo {MAX_FASES})")
    for n in limpios:
        if not n:
            raise ValueError("Cada fase necesita un nombre")
        if len(n) > 80:
            raise ValueError("El nombre de una fase es demasiado largo")
    return limpios


def aprobadores_validos(ids: Iterable[int]) -> list[int]:
    lista = list(ids)
    if not lista:
        raise ValueError("Elegí al menos una persona que apruebe")
    if len(lista) > MAX_APROBADORES:
        raise ValueError(f"Son demasiados aprobadores (máximo {MAX_APROBADORES})")
    if len(set(lista)) != len(lista):
        raise ValueError("Una persona no puede estar dos veces en la cadena de aprobación")
    return lista


@dataclass
class FaseExistente:
    id: str
    estado: str
    tiene_versiones: bool

    @property
    def trabajada(self) -> bool:
        return self.estado == "aprobada" or self.tiene_versiones


def plan_de_fases(existentes: list[FaseExistente], pedidas: list[tuple[str | None, str]]) -> list[tuple[str | None, str]]:
    """Valida un cambio de fases y devuelve la lista final (id o None si es
    nueva, nombre), en orden.

    Lo que ya se trabajó (aprobada, o con alguna versión entregada) no se
    puede sacar ni cambiar de orden, y va antes que lo nuevo: si no, la
    historia de rondas quedaría colgando de una fase que no existe, o la
    agencia tendría que entregar una fase "anterior" a una ya aprobada. Lo que
    no se tocó todavía se renombra, se mueve o se saca libremente."""
    nombres = nombres_de_fases(n for _, n in pedidas)
    por_id = {f.id: f for f in existentes}
    ids = [i for i, _ in pedidas if i is not None]
    if len(set(ids)) != len(ids):
        raise ValueError("Una fase está dos veces")
    for i in ids:
        if i not in por_id:
            raise ValueError("Una de las fases ya no existe: recargá la tarea")
    trabajadas = [f.id for f in existentes if f.trabajada]
    for i in trabajadas:
        if i not in ids:
            raise ValueError("No se puede sacar una fase a la que ya le mandaron algo")
    if [i for i, _ in pedidas[:len(trabajadas)]] != trabajadas:
        raise ValueError("Las fases a las que ya les mandaron algo van primero y en el mismo orden")
    return [(i, n) for (i, _), n in zip(pedidas, nombres)]


def tipo_de_imagen(datos: bytes) -> str | None:
    """El tipo real, por los primeros bytes: el nombre del archivo y lo que
    dice el navegador se pueden falsear."""
    if datos[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if datos[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(datos) >= 12 and datos[:4] == b"RIFF" and datos[8:12] == b"WEBP":
        return "image/webp"
    return None


# Cuánto se lee del principio de una imagen guardada para saber cuánto mide
# (26/11/2026, para comparar cada pieza con la anterior de su misma medida):
# el tamaño está en el encabezado. En las que achica el navegador y en las que
# saca el servidor de un ZIP está en los primeros cientos de bytes; con un
# perfil de color, en los primeros 3 KB. La base lee solo ese pedazo (las
# imágenes se guardan sin comprimir): es cerca de 1 ms cada 40 imágenes.
BYTES_PARA_MEDIR = 4096


def medidas_de_imagen(cabecera: bytes | None) -> tuple[int, int] | None:
    """El ancho y el alto de una imagen JPG, PNG o WebP, leyendo solo su
    encabezado (los primeros BYTES_PARA_MEDIR). None si no es una imagen que
    se entienda o si lo que hay se corta antes de decir el tamaño.

    Es la misma lectura que hace la pantalla con las imágenes de un ZIP
    (frontend/lib/calendario/piezas.ts, medidasDeImagen), sin la orientación
    del EXIF: lo que se guarda ya está derecho y sin EXIF (lo dibuja el
    navegador, o lo rehace el servidor con exif_transpose). Pura."""
    b = cabecera or b""
    if b[:2] == b"\xff\xd8":
        return _medidas_de_jpeg(b)
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        if len(b) < 24 or b[12:16] != b"IHDR":
            return None
        return _medidas_validas(int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big"))
    if len(b) >= 30 and b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        trozo = b[12:16]
        if trozo == b"VP8 ":
            # Con pérdida: después de la marca 9d 01 2a, 14 bits de ancho y 14 de alto.
            if b[23:26] != b"\x9d\x01\x2a":
                return None
            return _medidas_validas(int.from_bytes(b[26:28], "little") & 0x3FFF,
                                    int.from_bytes(b[28:30], "little") & 0x3FFF)
        if trozo == b"VP8L":
            # Sin pérdida: la firma 0x2f y, en 28 bits, ancho-1 y alto-1.
            if b[20] != 0x2F:
                return None
            bits = int.from_bytes(b[21:25], "little")
            return _medidas_validas((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
        if trozo == b"VP8X":
            # Extendido (transparencia o animación): el lienzo, ancho-1 y alto-1 en 24 bits.
            return _medidas_validas(int.from_bytes(b[24:27], "little") + 1, int.from_bytes(b[27:30], "little") + 1)
    return None


def _medidas_validas(ancho: int, alto: int) -> tuple[int, int] | None:
    return (ancho, alto) if ancho > 0 and alto > 0 else None


def _medidas_de_jpeg(b: bytes) -> tuple[int, int] | None:
    """Recorre las marcas del JPG hasta el SOF, donde están el alto y el ancho."""
    i = 2
    while i + 4 <= len(b):
        if b[i] != 0xFF:
            return None
        marca = b[i + 1]
        # Bytes de relleno (0xFF de más) y marcas sin largo.
        if marca == 0xFF:
            i += 1
            continue
        if 0xD0 <= marca <= 0xD7 or marca == 0x01:
            i += 2
            continue
        # Fin de la imagen, o empiezan los datos, sin haber dicho el tamaño.
        if marca in (0xD9, 0xDA):
            return None
        largo = int.from_bytes(b[i + 2:i + 4], "big")
        if largo < 2:
            return None
        # Los SOF: C0 a CF, menos C4 (DHT), C8 y CC (DAC).
        if 0xC0 <= marca <= 0xCF and marca not in (0xC4, 0xC8, 0xCC):
            if i + 9 > len(b):
                return None
            return _medidas_validas(int.from_bytes(b[i + 7:i + 9], "big"), int.from_bytes(b[i + 5:i + 7], "big"))
        i += 2 + largo
    return None


# ---------------------------------------------------------------------------
# El tamaño ORIGINAL de lo que se entrega (02/12/2026)
# ---------------------------------------------------------------------------
# Para nombrar cada archivo con su medida (app/services/nombres_de_archivos.py)
# hace falta el tamaño de antes de achicarla. Del ZIP lo lee el servidor
# (materiales.medidas_del_zip). De una imagen suelta el servidor no tiene el
# original (se sube achicada: la base es de 500 MB para todo): recibe el
# principio del archivo (la «cabecera», hasta MAX_BYTES_CABECERA) y lo que
# midió el navegador, y lo controla contra la imagen guardada
# (`medidas_de_la_suelta`).

MAX_BYTES_CABECERA = 4 * 1024 * 1024
# Lo aprobado al Drive (0143, 01/01/2027): de cada suelta viaja además el
# ORIGINAL (`originales`), hasta 25 MB cada uno y hasta 90 MB todos los de un
# pedido (lo mismo que mira el navegador, lib/calendario/entregas.ts). Lo que
# pasa de eso va sin original: si se aprueba, se le pide a la agencia. Va al
# Drive del almacén (no a la base) y se guarda en «Materiales aprobados» al
# aprobarlo: ver app/services/aprobados_drive.py.
MAX_BYTES_ORIGINAL = 25 * 1024 * 1024
MAX_BYTES_ORIGINALES = 90 * 1024 * 1024
# Lo que se corta antes de llegar al tamaño: hay que leer más.
FALTAN_BYTES = "faltan-bytes"
_FIRMA_PNG = b"\x89PNG\r\n\x1a\n"


def _empieza_con(b: bytes, firma: bytes) -> bool:
    """Si los primeros bytes son los de `firma` (lo que hay alcanza para comparar)."""
    return all(i >= len(b) or b[i] == x for i, x in enumerate(firma))


def medidas_del_original(cabecera: bytes | None) -> tuple[int, int] | str | None:
    """El ancho y el alto de una imagen JPG, PNG o WebP, leyendo solo su
    principio: como `medidas_de_imagen`, pero con la orientación del EXIF (de
    5 a 8 va de costado: ancho y alto se dan vuelta, como la muestra el
    navegador) y diciendo FALTAN_BYTES si lo que hay se corta antes del tamaño
    (para leer de a partes). None si no es una imagen que se entienda. Es la
    misma lectura que `medidasDeImagen` de frontend/lib/calendario/piezas.ts.
    Pura."""
    b = cabecera or b""
    if len(b) < 2:
        return FALTAN_BYTES
    if b[0] == 0xFF and b[1] == 0xD8:
        return _medidas_de_jpeg_original(b)
    if _empieza_con(b, _FIRMA_PNG):
        if len(b) < 24:
            return FALTAN_BYTES
        if b[12:16] != b"IHDR":
            return None
        return _medidas_validas(int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big"))
    if _empieza_con(b, b"RIFF"):
        if len(b) < 30:
            return FALTAN_BYTES
        if b[8:12] != b"WEBP":
            return None
        return medidas_de_imagen(b)
    return None


def _medidas_de_jpeg_original(b: bytes) -> tuple[int, int] | str | None:
    """Las marcas del JPG hasta el SOF, mirando en el camino si el EXIF dice
    que la foto va de costado."""
    girada = False
    i = 2
    while True:
        if i + 4 > len(b):
            return FALTAN_BYTES
        if b[i] != 0xFF:
            return None
        marca = b[i + 1]
        if marca == 0xFF:
            i += 1
            continue
        if 0xD0 <= marca <= 0xD7 or marca == 0x01:
            i += 2
            continue
        if marca in (0xD9, 0xDA):
            return None
        largo = int.from_bytes(b[i + 2:i + 4], "big")
        if largo < 2:
            return None
        if 0xC0 <= marca <= 0xCF and marca not in (0xC4, 0xC8, 0xCC):
            if i + 9 > len(b):
                return FALTAN_BYTES
            alto, ancho = int.from_bytes(b[i + 5:i + 7], "big"), int.from_bytes(b[i + 7:i + 9], "big")
            return _medidas_validas(alto, ancho) if girada else _medidas_validas(ancho, alto)
        if marca == 0xE1:
            if i + 2 + largo > len(b):
                return FALTAN_BYTES
            girada = _va_de_costado(b[i + 4:i + 2 + largo]) or girada
        i += 2 + largo


def _va_de_costado(app1: bytes) -> bool:
    """Si el EXIF de un JPG dice que la foto va de costado (orientación 5 a 8:
    el navegador la muestra con el ancho y el alto dados vuelta)."""
    if len(app1) < 14 or app1[:6] != b"Exif\x00\x00":
        return False
    t = app1[6:]
    if t[:2] not in (b"II", b"MM"):
        return False
    orden = "little" if t[:2] == b"II" else "big"

    def u16(i: int) -> int:
        return int.from_bytes(t[i:i + 2], orden)

    if u16(2) != 42:
        return False
    ifd = int.from_bytes(t[4:8], orden)
    if ifd + 2 > len(t):
        return False
    for k in range(u16(ifd)):
        e = ifd + 2 + k * 12
        if e + 12 > len(t):
            return False
        # 0x0112: la orientación (un SHORT, en los primeros dos bytes del valor).
        if u16(e) == 0x0112:
            return 5 <= u16(e + 8) <= 8
    return False


def achicada(ancho: int, alto: int) -> tuple[int, int]:
    """Cuánto mide una imagen después de achicarla como el navegador (`aJpeg`
    en frontend/lib/calendario/entregas.ts): lado mayor LADO_MAYOR, nunca se
    agranda, y el redondeo de `Math.round` (piso de x + 0,5; no el `round` de
    Python, que redondea al par). 1920×416 → 1600×347. Pura."""
    escala = min(1.0, LADO_MAYOR / max(ancho, alto, 1))
    return max(1, math.floor(ancho * escala + 0.5)), max(1, math.floor(alto * escala + 0.5))


def _coherente(original: tuple[int, int], guardada: tuple[int, int]) -> bool:
    """Si achicando `original` como el navegador da la guardada (±1 px)."""
    ancho, alto = achicada(*original)
    return abs(ancho - guardada[0]) <= 1 and abs(alto - guardada[1]) <= 1


def medidas_de_la_suelta(
    cabecera: bytes | None, declaradas: tuple[int, int] | None, guardada: tuple[int, int] | None,
) -> tuple[int, int] | None:
    """El tamaño ORIGINAL de una imagen suelta (la que se sube achicada), en
    este orden:

    1. lo que dice su cabecera (el principio del archivo original), si es
       coherente con la imagen guardada;
    2. la guardada, si su lado mayor es menor que LADO_MAYOR: no se achicó,
       es el original;
    3. lo que midió el navegador (`declaradas`), si es coherente;
    4. nada: se nombra como una que no se pudo medir.

    Una cabecera que no es de esa imagen se ignora (con un aviso en el log):
    no frena. Pura (salvo el log)."""
    if guardada is None:
        return None
    if cabecera:
        leidas = medidas_del_original(cabecera)
        if isinstance(leidas, tuple):
            if _coherente(leidas, guardada):
                return leidas
            logger.warning(
                "entregas: la cabecera de una imagen dice %dx%d y la guardada mide %dx%d: no es la suya, se ignora",
                leidas[0], leidas[1], guardada[0], guardada[1],
            )
    if max(guardada) < LADO_MAYOR:
        return guardada
    if declaradas and _coherente(declaradas, guardada):
        return declaradas
    return None


# ---------------------------------------------------------------------------
# El SKU de cada archivo y la lista de archivos de un envío (02/12/2026)
# ---------------------------------------------------------------------------

SKU_RECARGAR = "Esta tarjeta pide el SKU de cada archivo: recargá la página para que aparezcan los campos."
SKU_SOLO_LINK = (
    "En esta tarjeta cada archivo lleva el SKU del producto: subí las imágenes o el ZIP (el link puede ir además)."
)
ARCHIVOS_MAL = "La lista de archivos no tiene la forma esperada: recargá la página."
# Los topes de cada renglón de `archivos` (ver archivos_validos).
LARGO_ARCHIVOS = 50_000
MAX_FILAS_DE_ARCHIVOS = 100
LARGO_NOMBRE_DE_ARCHIVO = 255
LARGO_SKU_CRUDO = 32
MAX_LADO = 100_000
# Lo que puede pesar el original de una suelta según el navegador (31/12/2026,
# la ficha de cada archivo): mucho más que cualquier pieza; es para que no
# entre cualquier número.
MAX_PESO_ORIGINAL = 64 * 1024 ** 3
LARGO_TIPO_MIME = 100
_TIPO_MIME = re.compile(r"[a-z0-9][a-z0-9.+_-]*/[a-z0-9][a-z0-9.+_-]*")
# El tipo por la extensión, cuando no se puede leer el real (31/12/2026): un
# SVG, un PDF o un video del ZIP. Una tabla propia y no `mimetypes`, que en
# cada máquina da algo distinto.
_TIPO_POR_EXTENSION = {
    "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif",
    "svg": "image/svg+xml", "avif": "image/avif", "heic": "image/heic", "heif": "image/heif", "bmp": "image/bmp",
    "tif": "image/tiff", "tiff": "image/tiff", "pdf": "application/pdf", "mp4": "video/mp4",
    "mov": "video/quicktime", "m4v": "video/x-m4v", "webm": "video/webm",
}


def tipo_mime_valido(texto: object) -> str | None:
    """El tipo de un archivo tal cual lo dice el navegador («image/svg+xml»),
    en minúsculas; None si no vino o no tiene la forma de un tipo (un
    navegador que no lo sabe manda «»). Pura."""
    if not isinstance(texto, str):
        return None
    tipo = texto.strip().lower()
    return tipo if len(tipo) <= LARGO_TIPO_MIME and _TIPO_MIME.fullmatch(tipo) else None


def tipo_por_extension(nombre: str | None) -> str | None:
    """El tipo que corresponde a la extensión del nombre («folleto.pdf» →
    «application/pdf»); None si no es una conocida. Pura."""
    return _TIPO_POR_EXTENSION.get(nombres_de_archivos.extension_de(nombre) or "")


def sin_caracteres_de_control(texto: str) -> str:
    """El texto sin caracteres de control (Unicode Cc: el NUL, que Postgres
    no acepta en un `text` y el envío daba 500 en vez de 422, los saltos de
    línea…), de formato (Cf: los que dan vuelta la dirección del texto, como
    U+202E, que en un nombre esconden la extensión a quien revisa) ni
    sustitutos sueltos (Cs: un «\\ud800» del JSON no se puede guardar en
    UTF-8). Se sacan en vez de rechazar el envío: una pantalla de verdad casi
    nunca los manda, y un nombre con un emoji compuesto (lleva U+200D) tiene
    que poder llegar. Pura."""
    return "".join(c for c in texto if unicodedata.category(c) not in ("Cc", "Cf", "Cs"))


def requiere_sku(tarea, entrega) -> bool:
    """Si cada archivo que se entrega en esta tarjeta lleva el SKU del
    producto: siempre en las de Destacados (lo dice el tipo), y en cualquier
    otra que el equipo marcó desde «Editar» (`pide_sku`). La regla, en un
    solo lugar: la usan `entregar`, `sumar_archivos` y el detalle. Pura."""
    return tipos_de_tarea.pide_sku(getattr(tarea, "tipo", None)) or bool(getattr(entrega, "pide_sku", False))


def _lista_corta(nombres: list[str]) -> str:
    """«A», «B» y «C»; con más, «A», «B» y 3 más."""
    entre = [f"«{n}»" for n in nombres]
    if len(entre) <= 1:
        return "".join(entre)
    if len(entre) <= 3:
        return f"{', '.join(entre[:-1])} y {entre[-1]}"
    return f"{entre[0]}, {entre[1]} y {len(entre) - 2} más"


def falta_el_sku(nombres: list[str]) -> str:
    """«Falta el SKU de «A», «B» y 3 más: en esta tarjeta cada archivo lleva
    el SKU del producto.» Pura."""
    return f"Falta el SKU de {_lista_corta(nombres)}: en esta tarjeta cada archivo lleva el SKU del producto."


def mensaje_de_sku(archivos: Iterable[tuple[str, str | None]]) -> str | None:
    """Lo que frena un envío de una tarjeta que pide el SKU: el primero mal
    escrito («58O735» no es un SKU…) o los que no lo tienen (por el nombre
    con el que llegaron, sin la carpeta). None si están todos. `archivos`:
    (nombre, SKU tal cual se escribió) de cada imagen, PDF o video. Pura."""
    faltan: list[str] = []
    for nombre, sku in archivos:
        try:
            if nombres_de_archivos.sku_valido(sku) is None:
                faltan.append((nombre or "").replace("\\", "/").rsplit("/", 1)[-1] or "un archivo")
        except ValueError as exc:
            return str(exc)
    return falta_el_sku(faltan) if faltan else None


# El id de un archivo de un envío («ar-…»), como los demás ids de la plataforma.
_ID_DE_ARCHIVO = re.compile(r"[A-Za-z0-9_-]{1,64}")


def archivos_validos(texto: str | None, partes: int, indices: Iterable[int] = ()) -> list[dict] | None:
    """La lista `archivos` del formulario de envío (JSON), controlada: un
    renglón por cada imagen que viaja (`parte`: su lugar en `imagenes`) y por
    cada imagen, PDF o video del ZIP que vio el navegador (`indice`: su lugar
    en el índice del ZIP), con lo que midió (`ancho` y `alto`, de las
    sueltas), el nombre con el que llegó, el SKU tal cual se escribió y la
    pieza elegida en «¿Qué pieza es?». Al nombre y a la pieza se les sacan
    los caracteres de control (`sin_caracteres_de_control`); si no queda
    nada, van en None. Desde el 31/12/2026 (la ficha de cada archivo), de las
    sueltas también lo que pesa el original (`peso`, en bytes) y su tipo
    (`tipo`, «image/svg+xml»): un tipo que no tiene esa forma va en None (un
    navegador que no lo sabe manda «»), no frena el envío. Y desde el mismo
    día (0142, imagen por imagen), `reemplaza`: el id del archivo del envío
    anterior que este viene a reemplazar, si la agencia lo eligió (la ruta lo
    controla contra lo de antes: uno que no es de ahí se ignora).

    `partes`: cuántas imágenes viajan. `indices`: los lugares del ZIP que son
    imagen, PDF o video. None si no vino (una pantalla de antes). ValueError
    (ARCHIVOS_MAL) si no tiene la forma esperada. Pura."""
    if texto is None or not texto.strip():
        return None
    try:
        lista = json.loads(texto)
    except ValueError:
        lista = None
    if not isinstance(lista, list) or len(lista) > MAX_FILAS_DE_ARCHIVOS:
        raise ValueError(ARCHIVOS_MAL)
    validos = set(indices)
    vistas_partes: set[int] = set()
    vistos_indices: set[int] = set()

    def entero(v, minimo: int, maximo: int) -> bool:
        return type(v) is int and minimo <= v <= maximo

    def texto_hasta(v, largo: int) -> bool:
        return v is None or (isinstance(v, str) and len(v) <= largo)

    def limpio(v: str | None) -> str | None:
        return (sin_caracteres_de_control(v) or None) if v is not None else None

    salida: list[dict] = []
    for fila in lista:
        if not isinstance(fila, dict):
            raise ValueError(ARCHIVOS_MAL)
        parte, indice = fila.get("parte"), fila.get("indice")
        ancho, alto = fila.get("ancho"), fila.get("alto")
        if parte is None and indice is None:
            raise ValueError(ARCHIVOS_MAL)
        if parte is not None and (not entero(parte, 0, partes - 1) or parte in vistas_partes):
            raise ValueError(ARCHIVOS_MAL)
        if indice is not None and (type(indice) is not int or indice not in validos or indice in vistos_indices):
            raise ValueError(ARCHIVOS_MAL)
        if (ancho is None) != (alto is None) or (ancho is not None and not (
                entero(ancho, 1, MAX_LADO) and entero(alto, 1, MAX_LADO))):
            raise ValueError(ARCHIVOS_MAL)
        if not (texto_hasta(fila.get("nombre"), LARGO_NOMBRE_DE_ARCHIVO) and texto_hasta(fila.get("sku"), LARGO_SKU_CRUDO)
                and texto_hasta(fila.get("pieza"), LARGO_PIEZA) and texto_hasta(fila.get("tipo"), LARGO_TIPO_MIME)):
            raise ValueError(ARCHIVOS_MAL)
        peso = fila.get("peso")
        if peso is not None and not entero(peso, 0, MAX_PESO_ORIGINAL):
            raise ValueError(ARCHIVOS_MAL)
        reemplaza = fila.get("reemplaza")
        if reemplaza is not None and not (isinstance(reemplaza, str) and _ID_DE_ARCHIVO.fullmatch(reemplaza)):
            raise ValueError(ARCHIVOS_MAL)
        if parte is not None:
            vistas_partes.add(parte)
        if indice is not None:
            vistos_indices.add(indice)
        salida.append({
            "parte": parte, "indice": indice, "nombre": limpio(fila.get("nombre")),
            "medidas": (ancho, alto) if ancho is not None else None,
            "sku": fila.get("sku"), "pieza": limpio(fila.get("pieza")),
            "peso": peso, "tipo": tipo_mime_valido(fila.get("tipo")), "reemplaza": reemplaza,
        })
    return salida


def _peso(n: int) -> str:
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f}".replace(".", ",").replace(",0", "") + " MB"
    return f"{max(1, round(n / 1024))} KB"


def validar_imagen(datos: bytes, *, maximo: int = MAX_BYTES_IMAGEN, que: str = "La imagen") -> str:
    """El tipo de la imagen, o ValueError con el mensaje para la persona."""
    if not datos:
        raise ValueError(f"{que} llegó vacía")
    if len(datos) > maximo:
        raise ValueError(f"{que} pesa {_peso(len(datos))}: el máximo es {_peso(maximo)}")
    tipo = tipo_de_imagen(datos)
    if tipo is None:
        raise ValueError(f"{que} no es una imagen JPG, PNG ni WebP")
    return tipo


def validar_decision(decision: str) -> str:
    """La decisión sobre una versión: 'aprobada', 'cambios' o 'avanzar'; si no, ValueError
    con el mensaje para la persona. Una pantalla vieja (o una pestaña abierta
    desde antes) que todavía mande «aprobado con cambios» recibe el porqué y
    qué elegir en su lugar, no un 422 mudo (19/11/2026)."""
    d = (decision or "").strip()
    if d == DECISION_VIEJA:
        raise ValueError(
            "«Aprobado con cambios» ya no existe: si hay algo para corregir, elegí «Pedir cambios»; "
            "si está bien así, «Aprobar». Recargá la página."
        )
    if d not in DECISIONES:
        raise ValueError("Esa decisión no existe: elegí «Avanzar», «Aprobar y terminar» o «Pedir cambios»")
    return d


# ---------------------------------------------------------------------------
# La cadena de aprobación (pura)
# ---------------------------------------------------------------------------

Decisiones = list[tuple[int | None, str]]


def _aprobaron(decisiones: Decisiones) -> set[int | None]:
    return {a for a, d in decisiones if d in APRUEBAN}


def resultado_de_version(aprobadores: list[int], decisiones: Decisiones) -> str:
    """'cambios' si alguien los pidió; 'avanzar' si alguien le dio el OK para
    avanzar (25/11/2026: la ronda vuelve a la agencia y la cadena no sigue,
    porque no hay nada que aprobar todavía); 'aprobada' si aprobaron todos los
    de la cadena; si no, sigue en 'revision'.

    Sin cadena (le sacaron todos los aprobadores a mitad de camino) decide el
    respaldo, y con una aprobación alcanza: si no, la versión quedaría
    trabada para siempre."""
    if any(d == "cambios" for _, d in decisiones):
        return "cambios"
    if any(d == AVANZAR for _, d in decisiones):
        return AVANZAR
    ya = _aprobaron(decisiones)
    if aprobadores:
        return "aprobada" if all(a in ya for a in aprobadores) else "revision"
    return "aprobada" if ya else "revision"


def a_quien_le_toca(aprobadores: list[int], decisiones: Decisiones) -> int | None:
    """El primero de la cadena que todavía no aprobó esta versión. None si ya
    se decidió (o si no hay cadena: entonces decide el respaldo)."""
    if resultado_de_version(aprobadores, decisiones) != "revision":
        return None
    ya = _aprobaron(decisiones)
    return next((a for a in aprobadores if a not in ya), None)


class NoPuedeDecidir(Exception):
    """El mensaje es para la persona. `codigo`: 409 si la versión ya se
    decidió (otro llegó primero), 403 si no le toca."""

    def __init__(self, mensaje: str, codigo: int = 403):
        super().__init__(mensaje)
        self.codigo = codigo


def lugar_para_decidir(
    usuario_id: int, es_gestor: bool, aprobadores: list[int], decisiones: Decisiones,
    subida_por_id: int | None,
) -> tuple[int | None, int, bool]:
    """En nombre de quién decide `usuario_id` sobre una versión en revisión:
    (aprobador de turno, su lugar en la cadena, si decide como respaldo).

    Decide el aprobador al que le toca. Quien tiene `calendario.tareas` puede
    decidir por él (está de licencia, se trabó la cadena) y queda anotado que
    fue como respaldo. Nadie decide sobre una versión que subió."""
    if resultado_de_version(aprobadores, decisiones) != "revision":
        raise NoPuedeDecidir("Esto ya se decidió: recargá para ver cómo quedó", 409)
    if subida_por_id is not None and usuario_id == subida_por_id:
        raise NoPuedeDecidir("No podés aprobar ni pedir cambios sobre algo que mandaste vos")
    turno = a_quien_le_toca(aprobadores, decisiones)
    orden = aprobadores.index(turno) if turno in aprobadores else len(aprobadores)
    if turno is not None and turno == usuario_id:
        return turno, orden, False
    if es_gestor:
        return turno, orden, True
    if usuario_id in aprobadores:
        raise NoPuedeDecidir("Todavía no te toca: primero la tiene que aprobar quien está antes en la cadena")
    raise NoPuedeDecidir("No estás en la cadena de aprobación de esta tarea")


# ---------------------------------------------------------------------------
# Fases, momento y tarea (puras)
# ---------------------------------------------------------------------------

def estados_de_fases(estados: list[str]) -> list[str]:
    """Las aprobadas quedan aprobadas; la primera que no lo está queda en
    curso, y las demás, pendientes. Se trabaja una fase por vez."""
    out: list[str] = []
    hay_actual = False
    for e in estados:
        if e == "aprobada":
            out.append("aprobada")
        elif not hay_actual:
            out.append("en-curso")
            hay_actual = True
        else:
            out.append("pendiente")
    return out


def momento_de(hay_fase_actual: bool, estado_ultima_version: str | None) -> str:
    """En qué está la tarea: 'produccion' (le toca a la agencia), 'revision'
    (le toca a un aprobador), 'cambios' (volvió: le toca a la agencia) o
    'aprobada' (todas las fases). Son las columnas del tablero.

    Una ronda con el OK para avanzar (25/11/2026) deja la tarea en
    'produccion': le toca a la agencia entregar lo que falta. Se distingue de
    la primera entrega porque la fase ya tiene rondas (ver `con_ok`)."""
    if not hay_fase_actual:
        return "aprobada"
    if estado_ultima_version == "revision":
        return "revision"
    if estado_ultima_version == "cambios":
        return "cambios"
    return "produccion"


def con_ok(momento: str, ronda: int) -> bool:
    """Si a la agencia le dieron el OK para avanzar con lo que falta: le toca
    entregar y la fase en curso ya tiene rondas. Solo pasa después de un
    'avanzar': con cambios el momento es 'cambios', y una fase nueva arranca
    sin rondas. Pura."""
    return momento == "produccion" and (ronda or 0) > 0


def vinieron_todas(piezas_pedidas: int, imagenes: int, faltan: list[str] | None, tope: int = MAX_IMAGENES) -> bool:
    """Si en una versión ya vinieron todas las piezas del pedido: el pedido
    tiene piezas, la versión trae una imagen por pieza (hasta el tope de
    imágenes: lo demás viene en el ZIP) y la pantalla midió al entregar que
    no falta ninguna (`faltan` vacía; None es que no se pudo medir). Ahí,
    «Avanzar» (seguir con lo que falta) va solo diciendo qué falta (H-036).
    Lo mismo que botonGrandeAlRevisar en frontend/lib/calendario/entregas.ts.
    Pura."""
    alcanzan = imagenes > 0 and imagenes >= min(piezas_pedidas, tope)
    return piezas_pedidas > 0 and alcanzan and faltan is not None and not faltan


# Las fases que arma la plataforma sola, sin números (Ivan, 25-26/11/2026:
# "eliminar «entrega 1, entrega 2, entrega 3…»"). Una tarjeta nace con una
# fase interna, "Pedido", y reabrirla abre otra con la fecha ("Reabierta el
# 26/11") y el motivo. Hasta el 26/11/2026 eran "Entrega", "Entrega 2",
# "Entrega 3"...: esas quedan en la base como historia. Ninguna se le muestra
# a nadie (la pantalla usa `automatica`, ver `es_fase_automatica`); las que
# alguien armó a mano (Boceto, Arte final) sí, porque nombran el trabajo.
FASE_AL_NACER = "Pedido"
_FASE_AUTOMATICA = re.compile(r"^(?:entrega(?: \d+)?|pedido|reabierta el \d{1,2}/\d{1,2})$")


def nombre_de_reapertura(dia: date) -> str:
    """El nombre de la fase que abre «Reabrir para otro cambio»: la fecha, en
    días de Uruguay («Reabierta el 26/11»). Lo que hay que cambiar queda en
    el motivo de la fase. Si se reabre dos veces el mismo día, las dos se
    llaman igual: las ordena `orden` y las distingue su motivo. Pura."""
    return f"Reabierta el {dia:%d/%m}"


def es_fase_automatica(nombre: str | None) -> bool:
    """Si la fase la armó la plataforma (la de nacer, la de reabrir, o las
    viejas "Entrega N") y no alguien a mano: esas no se nombran en los avisos
    ni las muestra la pantalla. Pura."""
    return bool(_FASE_AUTOMATICA.match(" ".join((nombre or "").split()).casefold()))


def puede_devolver(usuario_id: int, es_gestor: bool, aprobadores: list[int], momento: str) -> bool:
    """Quién devuelve una pieza ya aprobada: quien está en la cadena de
    aprobación, o quien lidera (`calendario.tareas`). Solo cuando todas sus
    fases están aprobadas: antes, los cambios se piden al revisar la entrega.
    Pura (el freno de las cuentas externas va en la ruta)."""
    return momento == "aprobada" and (es_gestor or usuario_id in (aprobadores or []))


def estado_de_tarea(momento: str, hay_versiones: bool, actual: str) -> str:
    """La tarea cambia sola: hecha cuando se aprueba la última fase; en
    proceso mientras hay rondas. Antes de la primera entrega queda como
    estaba (pendiente, o en proceso si alguien ya la había movido)."""
    if momento == "aprobada":
        return "hecha"
    if hay_versiones:
        return "en-proceso"
    return actual if actual in ("pendiente", "en-proceso") else "pendiente"


_LO_ENTREGADO_SE_QUEDA = "y lo entregado no se borra nunca porque es el histórico de las piezas"


def por_que_no_se_borra(tareas_con_entregas: int, archivos: int, *, accion: bool) -> str | None:
    """Por qué no se puede borrar una tarea (o una acción entera) en la que ya
    se entregó algo, dicho para quien la quiere borrar; None si no se entregó
    nada y se puede. Pura.

    Las imágenes y los ZIP de las entregas no se borran nunca (Ivan,
    19/11/2026: son el histórico de piezas, ver arriba), pero borrar la
    tarea o su acción se los llevaba en cascada sin avisar (H-001,
    26/11/2026). Alcanza con una versión entregada, aunque sea solo un link:
    con ella se iría la historia de rondas (lo mismo que cuida
    `quitar_entregas`). Dice cuántos archivos hay y qué hacer en su lugar:
    darla por hecha la cancela, y su tarjeta pasa a Archivado con todo lo
    entregado."""
    if tareas_con_entregas <= 0:
        return None
    if not accion:
        tiene = (
            "ya tiene 1 archivo entregado" if archivos == 1
            else f"ya tiene {archivos} archivos entregados" if archivos
            else "ya tiene entregas"
        )
        return (
            f"Esta tarea no se puede borrar: {tiene}, {_LO_ENTREGADO_SE_QUEDA}. "
            "Si ya no va, dala por hecha: su tarjeta pasa a Archivado con todo lo entregado."
        )
    cuantos = "" if not archivos else " (1 archivo)" if archivos == 1 else f" ({archivos} archivos)"
    if tareas_con_entregas == 1:
        cuales = f"una de sus tareas ya tiene entregas{cuantos}"
        que_hacer = "la puede dar por hecha: su tarjeta pasa"
    else:
        cuales = f"{tareas_con_entregas} de sus tareas ya tienen entregas{cuantos}"
        que_hacer = "las puede dar por hechas: sus tarjetas pasan"
    return (
        f"Esta acción no se puede eliminar: {cuales}, {_LO_ENTREGADO_SE_QUEDA}. "
        f"Si ya no va, quien gestiona las tareas {que_hacer} a Archivado con todo lo entregado."
    )


# ---------------------------------------------------------------------------
# El tablero de tarjetas (puro)
# ---------------------------------------------------------------------------
# Pedido de Ivan (16/11/2026): "una vista estilo Trello, que es a lo que están
# acostumbrados: Ingresado, En proceso, Esperando feedback, Finalizado,
# Archivado. Podemos ir arrastrando las tarjetas de un lado a otro".
#
# La columna NO se guarda: sale del momento de la entrega (que ya se
# recalcula con cada cambio) y de las fechas que el momento no dice:
#
#   Ingresado          produccion, y nadie la arrancó ni entregó nada
#   En proceso         produccion arrancada, o cambios ("Volvió con cambios")
#   Esperando feedback revision: hay una versión esperando al equipo
#   Finalizado         aprobada
#   Archivado          archivada a mano (con cualquier momento: también una
#                      pieza que se canceló sin terminar), o aprobada y
#                      finalizada hace ARCHIVAR_TARJETAS_DIAS o más (la
#                      archiva sola)
#
# Así no hay dos verdades que se puedan separar: si alguien aprueba desde el
# detalle (sin arrastrar), la tarjeta ya está en Finalizado.
#
# Una pieza cancelada (revisión del 16/11/2026): antes solo se archivaba una
# finalizada, y una que se dejaba de hacer quedaba para siempre en Ingresado o
# En proceso, en rojo por vencida, para la agencia y para el equipo. Ahora el
# equipo la archiva desde Ingresado o En proceso, y cerrar la tarea a mano
# («hecha», desde la ficha) también la archiva. Archivada sin terminar es
# "cancelada": la tarea queda cerrada y nadie entrega ni decide hasta que el
# equipo la saque del archivo (vuelve a su columna y la tarea se reabre).

COLUMNAS = ("ingresado", "en-proceso", "esperando", "finalizado", "archivado")
# Las que se guardan en `columna_manual` (0075). Finalizado a mano es darla por
# aprobada y Archivado tiene su fecha: ninguna de las dos va ahí.
COLUMNAS_A_MANO = ("ingresado", "en-proceso", "esperando")
NOMBRES_DE_COLUMNA = {
    "ingresado": "Ingresado",
    "en-proceso": "En proceso",
    "esperando": "Esperando feedback",
    "finalizado": "Finalizado",
    "archivado": "Archivado",
}


def _dia_en_uruguay(momento: datetime) -> date:
    from app.core.alcance import URUGUAY
    if momento.tzinfo is None:
        momento = momento.replace(tzinfo=timezone.utc)
    return momento.astimezone(URUGUAY).date()


def se_archiva_sola(
    finalizada_at: datetime | None, desarchivada_at: datetime | None, hoy: date, dias: int,
) -> bool:
    """Si una tarjeta finalizada ya cumplió sus días en Finalizado. Se cuenta
    desde que se finalizó o, si alguien la sacó del archivo a mano, desde
    ese momento (si no, se volvería a archivar en el acto). Finalizada el
    1/11 con 10 días: el 11/11 ya está archivada. En días de Uruguay."""
    referencias = [f for f in (finalizada_at, desarchivada_at) if f is not None]
    if not referencias:
        return False
    return _dia_en_uruguay(max(referencias)) + timedelta(days=max(0, dias)) <= hoy


def dia_de_archivo(
    finalizada_at: datetime | None, archivada_at: datetime | None, desarchivada_at: datetime | None, dias: int,
) -> date | None:
    """El día en que una tarjeta aprobada pasó (o pasa) a Archivado: el que
    quedó anotado, o el que le toca sola. None si no hay con qué contar."""
    if archivada_at is not None:
        return _dia_en_uruguay(archivada_at)
    referencias = [f for f in (finalizada_at, desarchivada_at) if f is not None]
    if not referencias:
        return None
    return _dia_en_uruguay(max(referencias)) + timedelta(days=max(0, dias))


def oculta(
    finalizada_at: datetime | None, archivada_at: datetime | None, desarchivada_at: datetime | None,
    hoy: date, dias_para_archivar: int, dias_para_ocultar: int,
) -> bool:
    """Si una tarjeta aprobada ya se archivó "de verdad": lleva
    OCULTAR_ARCHIVADAS_DIAS o más en Archivado. No se carga en el tablero
    (queda en la base y la encuentra el buscador)."""
    dia = dia_de_archivo(finalizada_at, archivada_at, desarchivada_at, dias_para_archivar)
    return dia is not None and dia + timedelta(days=max(0, dias_para_ocultar)) <= hoy


def columna_de(
    momento: str, *, iniciada: bool, finalizada_at: datetime | None = None,
    archivada_at: datetime | None = None, desarchivada_at: datetime | None = None,
    hoy: date, dias_para_archivar: int, manual: str | None = None,
) -> str:
    """En qué columna del tablero va una tarjeta. `iniciada`: si quien entrega
    ya la arrancó o ya entregó algo alguna vez. `manual`: la columna a la que
    la llevó alguien del equipo a mano (0075), que manda sobre el momento."""
    if archivada_at is not None:
        # Archivada a mano manda sobre el momento: también la que se canceló
        # sin terminar (16/11/2026).
        return "archivado"
    if manual in COLUMNAS_A_MANO:
        return manual
    if momento == "revision":
        return "esperando"
    if momento == "cambios":
        return "en-proceso"
    if momento == "aprobada":
        if se_archiva_sola(finalizada_at, desarchivada_at, hoy, dias_para_archivar):
            return "archivado"
        return "finalizado"
    return "en-proceso" if iniciada else "ingresado"


class MovimientoInvalido(Exception):
    """El mensaje es para la persona. `codigo`: 403 si no le toca a ella, 422
    si ese movimiento no existe, 409 si para hacerlo falta otra cosa antes
    (entregar los materiales)."""

    def __init__(self, mensaje: str, codigo: int = 422):
        super().__init__(mensaje)
        self.codigo = codigo


@dataclass
class QuienMueve:
    """Lo que puede hacer, con esta tarjeta, quien la arrastra."""
    es_externo: bool
    # Es quien entrega: la agencia de la tarjeta, o la persona asignada.
    entrega: bool
    # Puede aprobar o pedir cambios sobre la versión que espera: le toca en
    # la cadena, o tiene `calendario.tareas` y decide como respaldo.
    decide: bool
    # Lleva la tarjeta del lado del equipo: gestiona las tareas, la creó o
    # está entre quienes la aprueban.
    del_equipo_de_la_tarjeta: bool
    # Es del equipo de Tienda (no una agencia): mueve la tarjeta a cualquier
    # columna, como en Trello (Ivan, 18/11/2026). Lo que tiene un sentido
    # (arrancar, aprobar si le toca, archivar) se sigue haciendo así; lo
    # demás es "a mano" (ver movimiento).
    libre: bool = False


_MOVIMIENTOS = {
    ("ingresado", "en-proceso"): "arrancar",
    ("en-proceso", "ingresado"): "volver",
    ("ingresado", "esperando"): "entregar",
    ("en-proceso", "esperando"): "entregar",
    ("esperando", "en-proceso"): "pedir-cambios",
    ("esperando", "finalizado"): "aprobar",
    ("finalizado", "archivado"): "archivar",
    # Una pieza que se canceló, sin terminar (16/11/2026). Desde Esperando
    # feedback no: hay una entrega que primero se decide.
    ("ingresado", "archivado"): "archivar",
    ("en-proceso", "archivado"): "archivar",
    ("archivado", "finalizado"): "desarchivar",
}


def movimiento(
    desde: str, a: str, quien: QuienMueve, *, hay_versiones: bool, vuelve_a: str = "finalizado",
) -> str:
    """Qué significa arrastrar una tarjeta de `desde` a `a`, si esta persona
    lo puede hacer; si no, MovimientoInvalido con el porqué.

    Desde el 18/11/2026 el equipo de Tienda la mueve a cualquier columna
    ("libre, como Trello"): si con las reglas de siempre no se puede, para
    alguien del equipo es "a-mano" (la ruta la deja en esa columna sin
    entregar ni decidir nada). Dos excepciones: quien la entrega y la lleva a
    Esperando feedback sigue entregando los materiales (409: se abre
    "Entregar"), y una columna que no existe no existe para nadie."""
    try:
        return _movimiento_con_reglas(desde, a, quien, hay_versiones=hay_versiones, vuelve_a=vuelve_a)
    except MovimientoInvalido as exc:
        if not quien.libre or quien.es_externo or desde not in COLUMNAS or a not in COLUMNAS:
            raise
        if exc.codigo == 409 and quien.entrega:
            raise
        return "a-mano"


def _movimiento_con_reglas(
    desde: str, a: str, quien: QuienMueve, *, hay_versiones: bool, vuelve_a: str = "finalizado",
) -> str:
    """Las reglas de siempre (las de una agencia, y las del equipo cuando
    hacen algo con sentido: arrancar, aprobar, pedir cambios, archivar). Es la
    regla del servidor: la pantalla solo la refleja.

    - Quien entrega (la agencia) arranca (Ingresado → En proceso) y entrega
      (→ Esperando feedback, siempre con los materiales: el arrastre abre
      "Entregar"). No aprueba, no finaliza ni archiva.
    - El equipo pide cambios (Esperando → En proceso) o aprueba (Esperando →
      Finalizado) si le toca en la cadena, y archiva o saca del archivo. Archiva
      también una que se canceló, desde Ingresado o En proceso.

    `vuelve_a`: si la tarjeta está en Archivado, la columna a la que vuelve al
    sacarla del archivo (ver columna_al_desarchivar): Finalizado si estaba
    aprobada; si se archivó sin terminar, la suya (Ingresado, En proceso...).
    """
    if desde not in COLUMNAS or a not in COLUMNAS:
        raise MovimientoInvalido("Esa columna no existe")
    if desde == a:
        return "nada"
    if quien.es_externo and a == "finalizado":
        raise MovimientoInvalido("La agencia no puede finalizar una tarjeta: la aprueba el equipo", 403)
    if desde == "archivado" and vuelve_a != "finalizado":
        # Archivada sin terminar: sale del archivo a donde estaba, no a otra.
        if a != vuelve_a:
            raise MovimientoInvalido(
                f"Esta tarjeta se archivó sin terminar: sale del archivo a {NOMBRES_DE_COLUMNA.get(vuelve_a, vuelve_a)}"
            )
        accion = "desarchivar"
    else:
        accion = _MOVIMIENTOS.get((desde, a))
    if accion is None:
        if a == "finalizado":
            raise MovimientoInvalido("Para finalizarla, primero tiene que haber una entrega esperando feedback")
        if a == "archivado":
            raise MovimientoInvalido("Está esperando feedback: hay que aprobarla o pedir cambios antes de archivarla")
        if desde in ("finalizado", "archivado"):
            raise MovimientoInvalido("Esta tarjeta ya está aprobada: no vuelve atrás")
        if desde == "esperando":
            raise MovimientoInvalido("Está esperando feedback: hay que aprobarla o pedir cambios")
        raise MovimientoInvalido(f"No se puede pasar de {NOMBRES_DE_COLUMNA[desde]} a {NOMBRES_DE_COLUMNA[a]}")

    if accion in ("arrancar", "volver"):
        if quien.es_externo and not quien.entrega:
            raise MovimientoInvalido("La arranca quien la entrega", 403)
        if not (quien.entrega or quien.del_equipo_de_la_tarjeta):
            raise MovimientoInvalido("La arranca quien la entrega", 403)
        if accion == "volver" and hay_versiones:
            raise MovimientoInvalido("Ya se entregó algo: no vuelve a Ingresado")
        return accion
    if accion == "entregar":
        if not quien.entrega:
            raise MovimientoInvalido("La manda a Esperando feedback quien la entrega, con los materiales", 403)
        # Arrastrar no alcanza: hacen falta los materiales. La pantalla abre
        # "Entregar" y la tarjeta pasa recién cuando se mandan.
        raise MovimientoInvalido("Para mandarla a Esperando feedback, entregá los materiales", 409)
    if accion in ("pedir-cambios", "aprobar"):
        if quien.es_externo:
            raise MovimientoInvalido("La agencia no aprueba ni pide cambios: lo hace el equipo", 403)
        if not quien.decide:
            raise MovimientoInvalido("No te toca decidir esta entrega: la decide quien está en la cadena de aprobación", 403)
        return accion
    # archivar / desarchivar
    if quien.es_externo or not quien.del_equipo_de_la_tarjeta:
        raise MovimientoInvalido("La archiva el equipo que lleva la tarjeta", 403)
    return accion


def destinos_posibles(
    desde: str, quien: QuienMueve, *, hay_versiones: bool, vuelve_a: str = "finalizado",
) -> list[str]:
    """A qué columnas puede llevar esta persona la tarjeta: lo que ofrece
    "Mover a…" y dónde se ilumina al arrastrar. Incluye Esperando feedback
    para quien entrega: ahí se abre "Entregar"."""
    out = []
    for a in COLUMNAS:
        if a == desde:
            continue
        try:
            movimiento(desde, a, quien, hay_versiones=hay_versiones, vuelve_a=vuelve_a)
            out.append(a)
        except MovimientoInvalido as exc:
            if exc.codigo == 409:
                out.append(a)
    return out


def config_por_defecto(
    creador_id: int, descripcion: str | None, tipo: str | None = None, opciones: list[str] | None = None,
    detalles: dict | None = None,
) -> dict:
    """Las entregas con las que nace una tarjeta, sin llenar el formulario
    largo: una sola fase, interna (FASE_AL_NACER: no se le muestra a nadie),
    la aprueba quien la creó, el tipo de pieza que corresponde a su tipo de
    tarea ("otro" si no tiene) y, como pedido, lo tildado con sus medidas más
    la descripción escrita. Lo demás se cambia después en "Más opciones"."""
    from app.services.tipos_de_tarea import descripcion_del_pedido, tipo_de

    t = tipo_de(tipo)
    partes = [descripcion_del_pedido(tipo, opciones, detalles), (descripcion or "").strip()]
    texto = "\n".join(p for p in partes if p)[:_LARGO_LARGO]
    pieza = t["pieza"] if t and t["pieza"] in TIPOS_DE_PIEZA else "otro"
    return {
        "tipo_pieza": pieza, "brief": {"detalle": texto} if texto else {},
        "fases": [FASE_AL_NACER], "aprobadores": [creador_id],
    }


def detalle_sin_pedido(detalle: object, pedido: str | None) -> str:
    """Lo escrito a mano, sin el pedido que `config_por_defecto` le pone
    adelante («Banners: Header (…)» y abajo lo escrito). Si no empieza con el
    pedido (lo cambió el formulario de antes), entero: no se adivina. Como
    detalleSinPedido en frontend/lib/calendario/tipos-de-tarea.ts. Pura."""
    texto = str(detalle or "").strip()
    antes = (pedido or "").strip()
    if antes and texto.startswith(antes):
        return texto[len(antes):].strip()
    return texto


def brief_con_el_pedido(brief: dict | None, pedido_antes: str | None, pedido_nuevo: str | None,
                        escrito: str | None = None) -> dict:
    """El brief con su «detalle» armado de nuevo como al nacer la tarjeta: lo
    pedido con sus medidas y, abajo, lo escrito (H-054, 30/12/2026: «Cambiar
    el pedido» cambia lo tildado y el detalle con los mismos campos con que se
    pidió). `escrito` en None: queda lo que ya estaba escrito, sin el pedido
    de antes. Lo demás del brief (las medidas o las fechas que cargó el
    formulario de antes) queda tal cual: nunca se pierde. Pura."""
    brief = dict(brief or {})
    if escrito is None:
        escrito = detalle_sin_pedido(brief.get("detalle"), pedido_antes)
    texto = "\n".join(p for p in ((pedido_nuevo or "").strip(), escrito.strip()) if p)[:_LARGO_LARGO]
    brief.pop("detalle", None)
    if texto:
        brief["detalle"] = texto
    return brief


# ---------------------------------------------------------------------------
# Retrabajo (pura)
# ---------------------------------------------------------------------------

def _bloque(rondas: list[int]) -> dict:
    n = len(rondas)
    if n == 0:
        return {"fases": 0, "rondasPromedio": None, "aLaPrimera": None}
    return {
        "fases": n,
        "rondasPromedio": round(sum(rondas) / n, 2),
        "aLaPrimera": round(100 * sum(1 for r in rondas if r == 1) / n),
    }


def metricas_de_retrabajo(filas: Iterable[tuple[str, int | None, str, int]]) -> dict:
    """Cuánto retrabajo hubo, sobre las fases aprobadas.

    Cada fila es una fase aprobada: (tipo de pieza, quién entregó la versión
    aprobada, mundo, en qué ronda se aprobó). Una versión que se aprobó con la
    decisión vieja («aprobado con cambios», hasta el 19/11/2026) es una
    versión aprobada como cualquiera: cuenta en su ronda.

    Devuelve el total y el desglose por tipo de pieza, por responsable y por
    mundo, cada uno con cuántas fases, las rondas promedio hasta aprobar y el
    % que se aprobó a la primera."""
    lista = list(filas)

    def agrupar(i: int) -> list[dict]:
        grupos: dict = {}
        for fila in lista:
            grupos.setdefault(fila[i], []).append(fila[3])
        return [{"clave": k, **_bloque(v)} for k, v in grupos.items()]

    por_tipo = sorted(agrupar(0), key=lambda g: list(TIPOS_DE_PIEZA).index(g["clave"]) if g["clave"] in TIPOS_DE_PIEZA else 99)
    # El responsable es un id de usuario o, en una agencia de afuera, su nombre
    # (un texto: ver _metricas en las rutas). Para ordenar no se comparan
    # números con textos: primero las personas, después las agencias.
    por_responsable = sorted(
        agrupar(1),
        key=lambda g: (-g["fases"], 1, g["clave"]) if isinstance(g["clave"], str) else (-g["fases"], 0, g["clave"] or 0),
    )
    por_mundo = sorted(agrupar(2), key=lambda g: (-g["fases"], g["clave"]))
    return {**_bloque([f[3] for f in lista]), "porTipo": por_tipo, "porResponsable": por_responsable, "porMundo": por_mundo}


# ---------------------------------------------------------------------------
# El análisis por agencia: cuánto tarda y cuántas se pasan de fecha (puro)
# ---------------------------------------------------------------------------
#
# Pedido de Ivan (20/11/2026): el retrabajo pasa a llamarse «Análisis de
# entregas» ("el retrabajo sí sirve, pero sería más un análisis") y suma
# "cuánto tarda cada agencia y cuántas piezas se pasan de fecha". Las rondas
# (metricas_de_retrabajo) siguen igual; esto va al lado.

EQUIPO_PROPIO = "equipo"
NOMBRE_DEL_EQUIPO_PROPIO = "El equipo (sin agencia)"


class PiezaDelAnalisis(NamedTuple):
    """Una pieza (una tarjeta del tablero), con lo que mira el análisis."""
    tarea_id: str
    # Quién la hace (calendario_tareas.para y .agencia): 'agencia', 'fuera' o 'tienda'.
    para: str | None
    agencia: str | None
    # Cuándo se le pidió: cuándo se creó la tarjeta (calendario_entregas.created_at).
    pedida_at: datetime
    # La primera versión que se subió, de cualquier fase y ronda.
    primera_entrega_at: datetime | None
    # Cuándo quedó aprobada entera (finalizada_at: todas sus fases).
    aprobada_at: datetime | None
    # Para cuándo se la pidió (calendario_tareas.vence), en días de Uruguay.
    vence: date | None
    # Si HOY le toca a quien la hace: sin entregar o con cambios pedidos,
    # y abierta (ni archivada ni cerrada a mano).
    le_toca_a_quien_la_hace: bool


def quien_la_hace(para: str | None, agencia: str | None) -> tuple[str, str]:
    """El grupo de una pieza en el análisis, (clave, nombre): su agencia, sea
    de la plataforma o de afuera, o el equipo si la hace la gente de la casa.
    La agencia se compara sin tildes, mayúsculas ni espacios de más
    («Disenadores» es Diseñadores) y uno de los tres tableros se escribe como
    en app/core/tableros.py. Pura."""
    from app.core import externos
    from app.core.tableros import tablero_de
    limpia = externos.limpiar_empresa(agencia) if para in ("agencia", "fuera") else None
    if not limpia:
        return EQUIPO_PROPIO, NOMBRE_DEL_EQUIPO_PROPIO
    return f"agencia:{externos.clave_de_empresa(limpia)}", tablero_de(limpia) or limpia


def _dias_entre(desde: datetime, hasta: datetime) -> float:
    return max(0.0, (hasta - desde).total_seconds() / 86400)


def _promedio_de_dias(valores: list[float]) -> float | None:
    return round(sum(valores) / len(valores), 1) if valores else None


def _bloque_de_tiempos(piezas: list[PiezaDelAnalisis], desde: datetime, hoy: date) -> dict:
    from app.core.alcance import hoy_en_uruguay
    entregadas = [p for p in piezas if p.primera_entrega_at is not None and p.primera_entrega_at >= desde]
    aprobadas = [p for p in piezas if p.aprobada_at is not None and p.aprobada_at >= desde]
    con_fecha = [p for p in entregadas if p.vence is not None]
    tarde = {p.tarea_id for p in con_fecha if hoy_en_uruguay(p.primera_entrega_at) > p.vence}
    vencidas = {p.tarea_id for p in piezas if p.le_toca_a_quien_la_hace and p.vence is not None and p.vence < hoy}
    return {
        "entregadas": len(entregadas),
        "diasHastaEntregar": _promedio_de_dias([_dias_entre(p.pedida_at, p.primera_entrega_at) for p in entregadas]),
        "aprobadas": len(aprobadas),
        "diasHastaAprobar": _promedio_de_dias([_dias_entre(p.pedida_at, p.aprobada_at) for p in aprobadas]),
        "aTiempo": round(100 * (len(con_fecha) - len(tarde)) / len(con_fecha)) if con_fecha else None,
        "entregaronTarde": len(tarde),
        "vencidas": len(vencidas),
        "sePasaron": len(tarde | vencidas),
    }


def analisis_por_agencia(piezas: Iterable[PiezaDelAnalisis], desde: datetime, hoy: date) -> dict:
    """Cuánto tarda cada agencia y cuántas piezas se pasan de fecha, en el
    período que empieza en `desde` (los días que se eligen en la pantalla).

    - **Entregadas**: las piezas cuya PRIMERA entrega cayó en el período.
    - **Cuánto tarda en entregar**: el promedio, en días, desde que se le
      pidió la pieza (se creó la tarjeta) hasta esa primera entrega.
    - **Cuánto tarda en aprobarse**: el promedio desde que se pidió hasta que
      quedó aprobada entera, de las que se aprobaron en el período. Ese
      tiempo también incluye lo que tardan en revisar quienes aprueban.
    - **Se pasaron de fecha**: las que entregaron por primera vez después
      de su vencimiento (de las entregadas en el período) más las que HOY
      están vencidas y le toca a quien la hace (sin entregar o con cambios
      pedidos). Cuenta cada pieza una vez. Lo que se pasó esperando la
      revisión del equipo no se le cuenta a la agencia.
    - **A tiempo**: el % de las entregadas con vencimiento cuya primera
      entrega llegó a tiempo (ese mismo día o antes).

    Devuelve el total y una fila por agencia: primero los tres tableros, en
    su orden, después las demás agencias por nombre y al final el equipo."""
    from app.core.tableros import TABLEROS
    lista = list(piezas)
    grupos: dict[str, list[PiezaDelAnalisis]] = {}
    nombres: dict[str, str] = {}
    for p in lista:
        clave, nombre = quien_la_hace(p.para, p.agencia)
        grupos.setdefault(clave, []).append(p)
        nombres.setdefault(clave, nombre)

    def orden(clave: str) -> tuple:
        nombre = nombres[clave]
        if clave == EQUIPO_PROPIO:
            return (2, 0, "")
        if nombre in TABLEROS:
            return (0, TABLEROS.index(nombre), "")
        return (1, 0, nombre.lower())

    por_agencia = []
    for clave in sorted(grupos, key=orden):
        bloque = _bloque_de_tiempos(grupos[clave], desde, hoy)
        if bloque["entregadas"] or bloque["aprobadas"] or bloque["vencidas"]:
            por_agencia.append({"clave": clave, "nombre": nombres[clave], **bloque})
    return {"total": _bloque_de_tiempos(lista, desde, hoy), "porAgencia": por_agencia}


# ---------------------------------------------------------------------------
# Los avisos (puros: el texto y la referencia)
# ---------------------------------------------------------------------------

def referencia(barra_id: str, tarea_id: str, version_id: str, evento: str) -> str:
    """Empieza por la acción y la tarea, como las de las tareas: la campanita
    lleva a la tarea con su segundo pedazo. Una por versión y por evento, así
    un reintento no manda el mismo aviso dos veces."""
    return f"{barra_id}:{tarea_id}:{version_id}:{evento}"[:255]


def _corto(texto: str, tope: int = 700) -> str:
    return texto if len(texto) <= tope else texto[: tope - 1].rstrip() + "…"


def _con_nota(texto: str, nota: str | None) -> str:
    """El texto con la nota del envío al final, entre comillas (25/11/2026:
    "cada envío lleva una nota corta... así los cambios acordados por fuera
    quedan registrados")."""
    nota = " ".join((nota or "").split())
    if not nota:
        return texto
    corta = nota if len(nota) <= 160 else nota[:159].rstrip() + "…"
    return f"{texto} Dice: «{corta}»"


# Los avisos no numeran nada (Ivan, 25-26/11/2026: "eliminar «entrega 1,
# entrega 2, entrega 3…»"): nombran la tarjeta y lo que pasó. La ronda y la
# fase siguen por dentro (el orden, comparar, el análisis, el reuso del
# control previo), pero no se le muestran a nadie. Los avisos que ya salieron
# quedan con su texto: no se repiten, porque se evitan por la referencia.

def mensaje_para_revisar(
    entrego: str, tarea: str, accion: str, *, aprobo_antes: str | None = None, nota: str | None = None,
    reemplaza: bool = False,
) -> str:
    """A quien le toca revisar: «Publicis mandó a aprobar «Ciberlunes -
    Banners» (Ciberlunes). Te toca revisarlo.». `reemplaza`: lo nuevo va en
    lugar de lo que esperaba revisión (25/11/2026, «ir y venir»).
    `aprobo_antes`: lo aprobó el anterior de la cadena y sigue esta persona."""
    if aprobo_antes:
        que = f"lo que mandó {entrego}" if entrego else "lo que se mandó"
        return _corto(f"{aprobo_antes} aprobó {que} en «{tarea}» ({accion}). Ahora te toca revisarlo a vos.")
    if reemplaza:
        texto = f"{entrego} reemplazó lo que había mandado a aprobar en «{tarea}» ({accion}). Te toca revisarlo."
    else:
        texto = f"{entrego} mandó a aprobar «{tarea}» ({accion}). Te toca revisarlo."
    return _corto(_con_nota(texto, nota))


def mensaje_de_archivos_sumados(quien: str, cantidad: int, tarea: str, nota: str | None = None) -> str:
    """A quien revisa, cuando la agencia suma archivos a lo que está
    esperando revisión (25/11/2026: "si solo les faltó algo, pueden sumarlo a
    la versión actual sin generar una nueva")."""
    cuantos = "1 archivo" if cantidad == 1 else f"{cantidad} archivos"
    return _corto(_con_nota(f"{quien} sumó {cuantos} a lo que está para revisar en «{tarea}».", nota))


def texto_de_archivos_sumados(cantidad: int, enviado_at: datetime | None, nota: str | None = None) -> str:
    """El comentario que queda solo en la conversación de la tarjeta al sumar
    archivos: «Sumé 1 archivo al envío del 26/11: Faltaba el formato
    historia». Nombra el envío por su fecha (en Uruguay), no por un número.
    Pura."""
    cuantos = "1 archivo" if cantidad == 1 else f"{cantidad} archivos"
    a_que = f"al envío del {_dia_en_uruguay(enviado_at):%d/%m}" if enviado_at else "a lo que estaba para revisar"
    nota = " ".join((nota or "").split())
    return f"Sumé {cuantos} {a_que}" + (f": {nota}" if nota else ".")


def mensaje_de_reapertura(quien: str, tarea: str, accion: str, motivo: str) -> str:
    """A quien la hace, cuando reabren una tarjeta que ya estaba aprobada."""
    motivo = " ".join((motivo or "").split())
    if motivo and motivo[-1] not in ".!?…":
        motivo += "."
    return _corto(f"{quien} reabrió «{tarea}» ({accion}) para otro cambio: {motivo} "
                  "Te toca hacerlo y mandarlo a aprobar.")


def mensaje_de_cambios(quien: str, tarea: str, marcas: int) -> str:
    cuantas = "1 marca" if marcas == 1 else f"{marcas} marcas"
    detalle = f" ({cuantas})" if marcas else ""
    return f"{quien} pidió cambios en «{tarea}»{detalle}. Te toca corregirlo y volver a mandarlo a aprobar."


def mensaje_de_avanzar(quien: str, tarea: str, comentario: str | None = None) -> str:
    """A quien la hace, cuando le dieron el OK para avanzar (25/11/2026)."""
    texto = f"{quien} dio el OK a lo que mandaron en «{tarea}»: avanzá con lo que falta."
    if comentario:
        texto += f" Dice: «{comentario}»"
    return _corto(texto)


def mensaje_de_aprobacion(
    quien: str, fase: str | None, tarea: str, *,
    siguiente_fase: str | None, sigue_revisando: str | None, terminada: bool,
) -> str:
    """A quien la hace, cuando se aprobó la fase (o cuando la aprobó el último
    y sigue otra persona): dice qué sigue. Uno solo por decisión. Hasta el
    19/11/2026 llevaba también los "ajustes" del aprobado con cambios.

    La fase se nombra solo si alguien la armó a mano (Boceto, Arte final):
    las automáticas (`es_fase_automatica`) no se le muestran a nadie."""
    de_fase = f" ({fase})" if fase and not es_fase_automatica(fase) else ""
    texto = f"{quien} aprobó «{tarea}»{de_fase}."
    if sigue_revisando:
        texto += f" Ahora la revisa {sigue_revisando}."
    elif siguiente_fase:
        sigue = "lo que falta" if es_fase_automatica(siguiente_fase) else siguiente_fase
        texto += f" Te toca seguir con {sigue}."
    elif terminada:
        texto += " La tarea quedó hecha."
    return _corto(texto)


def mensaje_de_aprobada_por_la_cadena(tarea: str) -> str:
    """A quienes la hacen, cuando sacaron de la cadena al único que faltaba
    aprobar: lo que esperaba ya lo habían aprobado todos los que quedan."""
    return _corto(f"Se aprobó «{tarea}»: ya lo habían aprobado todos los que quedan en la cadena.")


def fecha_del_aviso(d: date, hoy: date | None = None) -> str:
    """'22/12', o '22/12/2027' si no es de este año (hora de Uruguay). La misma
    regla que fechaCorta(iso, hoy) de la pantalla (H-150): sin el año, copiar
    al año que viene le avisaba a la agencia «Es para el 22/12» y lo leía como
    para mañana (H-178, 21/12/2026)."""
    if hoy is None:
        # calendario_consultas importa este módulo: se trae acá para no armar un ciclo.
        from app.services.calendario_consultas import hoy_en_uruguay
        hoy = hoy_en_uruguay()
    return f"{d:%d/%m}" if d.year == hoy.year else f"{d:%d/%m/%Y}"


def mensaje_de_tarjeta_nueva(
    quien: str, tarea: str, opciones: list[str] | None, vence: date | None, *, hoy: date | None = None,
) -> str:
    """A quien la hace, cuando le nace una tarjeta: "Iván te pidió: Ciberlunes
    - Banners (Header, Slider, Checkout). Es para el 25/11." (16/11/2026).

    Desde el 01/12/2026 el nombre automático ya lleva lo tildado («Ciberlunes
    - Banners: Header y Slider», H-131): si ya dice todas las piezas, no se
    repiten entre paréntesis. Si el nombre las corta («y 3 más»), van todas."""
    from app.services.tipos_de_tarea import resumen_de_opciones
    ya_en_el_nombre = bool(opciones) and len(opciones) <= 2 and tarea.endswith(f": {resumen_de_opciones(opciones)}")
    detalle = f" ({', '.join(opciones)})" if opciones and not ya_en_el_nombre else ""
    cuando = f" Es para el {fecha_del_aviso(vence, hoy)}." if vence else ""
    return _corto(f"{quien or 'El equipo'} te pidió: {tarea}{detalle}.{cuando}")


def mensaje_de_tarjetas_nuevas(
    quien: str, tareas: list[tuple[str, list[str] | None, date | None]], *, hoy: date | None = None,
) -> str:
    """Varias tarjetas juntas (las de una plantilla): UN aviso por persona,
    no uno por tarjeta."""
    if len(tareas) == 1:
        return mensaje_de_tarjeta_nueva(quien, *tareas[0], hoy=hoy)
    titulos = [t for t, _, _ in tareas]
    lista = (f"{', '.join(titulos[:3])} y {len(titulos) - 3} más" if len(titulos) > 3
             else f"{', '.join(titulos[:-1])} y {titulos[-1]}")
    vences = [v for _, _, v in tareas if v]
    cuando = f" La primera es para el {fecha_del_aviso(min(vences), hoy)}." if vences else ""
    return _corto(f"{quien or 'El equipo'} te pidió {len(tareas)} tarjetas: {lista}.{cuando}")


def mensaje_de_comentario(quien: str, tarea: str, texto: str) -> str:
    """A los que siguen la tarjeta, cuando alguien comenta (17/11/2026)."""
    texto = " ".join((texto or "").split())
    corto = texto if len(texto) <= 160 else texto[:159].rstrip() + "…"
    return _corto(f"{quien or 'Alguien'} comentó en «{tarea}»: {corto}")


# ---------------------------------------------------------------------------
# Responder y mencionar con @ (puro)
# ---------------------------------------------------------------------------
# Ivan (01/12/2026): «la parte de las tarjetas le falta la opción de poder
# responder a los comentarios y eso arrobe a la persona respondida, y la
# opción de poder arrobar también debe de estar». El texto queda como se
# escribió («@Lucía Pérez ¿lo ves?»); aparte se guardan a quién menciona y a
# qué responde (0095). La pantalla no decide a quién se avisa: manda los ids
# y acá se controla cada uno (ver `menciones_validas`).

# Más que esto en un comentario es un error (o alguien llamando a todos).
MAX_MENCIONES = 20
# El evento de la referencia del aviso personal (te mencionaron o te
# respondieron): lleva además la persona, «mencion-12», para que un reintento
# no lo repita y para que sea el único aviso del tablero que sale por mail
# (ver avisos_por_mail.va_por_mail).
EVENTO_MENCION = "mencion"

# Lo que puede ir justo antes de la @ de una mención: el principio, un
# espacio o una apertura. Así «ivan@tienda.com» no menciona a nadie.
_ANTES_DE_LA_ARROBA = re.compile(r"[\s(\[{¿¡\"'«]")
# Lo que no puede seguir al nombre: otra letra o un número («@Ana» no está
# en «@Anabel»).
_LETRA = re.compile(r"[0-9A-Za-zÀ-ÖØ-öø-ÿ]")


def esta_mencionado(texto: str, nombre: str | None) -> bool:
    """Si en el texto está «@nombre», como lo inserta la lista de la pantalla
    (sin mirar mayúsculas): después del principio, de un espacio o de una
    apertura, y sin que siga otra letra. Pura."""
    nombre = (nombre or "").strip()
    if not nombre or not texto:
        return False
    buscado = f"@{nombre}".casefold()
    plano = texto.casefold()
    # casefold puede cambiar el largo (la ß): si pasa, se compara tal cual.
    if len(plano) != len(texto) or len(buscado) != len(nombre) + 1:
        plano, buscado = texto, f"@{nombre}"
    desde = 0
    while (i := plano.find(buscado, desde)) != -1:
        fin = i + len(buscado)
        antes_ok = i == 0 or bool(_ANTES_DE_LA_ARROBA.match(texto[i - 1]))
        despues_ok = fin >= len(texto) or not _LETRA.match(texto[fin])
        if antes_ok and despues_ok:
            return True
        desde = i + 1
    return False


def menciones_validas(pedidas, texto: str, mencionables: dict[int, str], autor_id: int | None) -> list[int]:
    """De los ids que mandó la pantalla, los que de verdad se mencionan: sin
    repetir y en el orden en que vinieron, hasta MAX_MENCIONES. Cada uno
    tiene que estar en `mencionables` (id -> nombre: quienes ven la tarjeta y
    quien escribe puede nombrar, ver `puede_ver_la_tarjeta`) y su «@nombre»
    tiene que estar en el texto; quien escribe no se menciona a sí mismo. Lo
    demás se ignora sin error: alguien que perdió el acceso entre que se
    abrió la lista y se mandó el comentario no traba el comentario. Pura."""
    out: list[int] = []
    for uid in pedidas or []:
        if not isinstance(uid, int) or isinstance(uid, bool) or uid in out or uid == autor_id:
            continue
        if uid in mencionables and esta_mencionado(texto, mencionables[uid]):
            out.append(uid)
            if len(out) >= MAX_MENCIONES:
                break
    return out


def avisos_del_comentario(
    autor_id: int | None, siguen, mencionados: list[int], respondido: int | None,
) -> tuple[dict[int, str], list[int]]:
    """A quién le llega qué por un comentario: (personales, comunes).

    - `personales`: id -> 'respuesta' (le respondieron un comentario suyo) o
      'mencion' (lo mencionaron con @). Uno por persona: a quien le
      responden y además lo mencionan le llega «te respondió».
    - `comunes`: los que siguen la tarjeta y no tienen uno personal: el
      «comentó en» de siempre. Así a nadie le llegan dos por lo mismo.

    Nunca a quien escribió. `respondido` y `mencionados` ya vienen
    controlados (ven la tarjeta). Pura."""
    personales: dict[int, str] = {}
    if respondido is not None and respondido != autor_id:
        personales[respondido] = "respuesta"
    for uid in mencionados or []:
        if uid is not None and uid != autor_id and uid not in personales:
            personales[uid] = "mencion"
    comunes = [u for u in dict.fromkeys(siguen or []) if u is not None and u != autor_id and u not in personales]
    return personales, comunes


def mensaje_de_mencion(quien: str | None, tarea: str, texto: str, *, respuesta: bool = False) -> str:
    """A quien mencionaron o le respondieron: «Lucía te mencionó en
    «Ciberlunes - Banners: Header»: ¿lo ves?» (01/12/2026)."""
    texto = " ".join((texto or "").split())
    corto = texto if len(texto) <= 160 else texto[:159].rstrip() + "…"
    que = "te respondió" if respuesta else "te mencionó"
    return _corto(f"{quien or 'Alguien'} {que} en «{tarea}»: {corto}")


def evento_de_mencion(user_id: int) -> str:
    return f"{EVENTO_MENCION}-{user_id}"


def es_aviso_de_mencion(ref: str | None) -> bool:
    """Si la referencia de un aviso del tablero es la de una mención o una
    respuesta («{barra}:{tarea}:{comentario}:mencion-12»). Pura."""
    ultimo = (ref or "").rsplit(":", 1)[-1]
    return bool(re.fullmatch(rf"{EVENTO_MENCION}-\d+", ultimo))


def puede_ver_la_tarjeta(usuario, tarea, entrega, mundo: str, desde: date, hasta: date,
                         ahora: datetime | None = None) -> bool:
    """Si esta persona puede abrir la tarjeta: la misma regla que las rutas
    (`require_nucleo()`, `_tarea_y_barra` y `_puede_ver`
    en app/api/routes/entregas.py), para una persona cualquiera y no solo
    para quien pregunta. Es la que decide a quién se puede mencionar o
    responder (01/12/2026). Pura.

    - Activa, con una de las pantallas que abren tarjetas (el Calendario,
      Mis tareas o el Tablero; para una cuenta externa, con el freno de
      `puede_tener`) y que entre al mundo.
    - Una cuenta externa (Publicis, Another Monday, Diseñadores u otra
      agencia), solo las tarjetas de su agencia o las que tiene asignadas:
      nunca las de otra agencia.
    - Alguien del equipo, si la acción toca su alcance del calendario (0070)
      o si la tarjeta es suya (`es_tarjeta_propia`)."""
    from app.core import alcance, externos
    from app.core.mundos import puede_abrir

    if usuario is None or not getattr(usuario, "is_active", False):
        return False
    if not externos.puede_alguno(usuario, PERMISOS_DEL_NUCLEO) or not puede_abrir(usuario, mundo):
        return False
    if externos.es_externo(usuario):
        return externos.es_tarea_propia(usuario, tarea)
    if alcance.toca(desde, hasta, alcance.ventana_de(usuario, ahora)):
        return True
    return entrega is not None and es_tarjeta_propia(usuario, tarea, entrega)


def mensaje_de_tarjeta_finalizada(tarea: str, accion: str) -> str:
    """A quien creó la tarjeta, cuando se aprueba la última entrega."""
    return f"«{tarea}» ({accion}) quedó finalizada: se aprobó la entrega."


# ---------------------------------------------------------------------------
# Con la base
# ---------------------------------------------------------------------------

async def avisar(db: AsyncSession, user_id: int | None, mensaje: str, ref: str, *, por_mail: bool = False) -> bool:
    """Un aviso a la campanita, si no salió ya el mismo (misma persona y misma
    referencia). Usa el índice de la 0061.

    `por_mail`: solo el de una mención o una respuesta (01/12/2026): va
    dirigido a esa persona y son pocos, así que sale también por mail a quien
    tenga los avisos por mail prendidos (ver avisos_por_mail.va_por_mail). El
    resto del tablero sigue solo en la campanita."""
    if user_id is None:
        return False
    ya = (await db.execute(
        select(Notificacion.id).where(
            Notificacion.user_id == user_id,
            Notificacion.origen_tipo == ORIGEN,
            Notificacion.origen_ref == ref,
        ).limit(1)
    )).scalar_one_or_none()
    if ya is not None:
        return False
    # Solo campanita, nunca mail (Ivan, 19/11/2026: el tope es de 3.000 mails
    # por mes y el tablero se lo comería). Ver avisos_por_mail.SOLO_CAMPANITA.
    # La excepción es la mención (arriba): `por_mail` con su referencia.
    db.add(Notificacion(
        user_id=user_id, tipo=ORIGEN, mensaje=mensaje, origen_tipo=ORIGEN, origen_ref=ref,
        mail_pendiente=bool(por_mail and es_aviso_de_mencion(ref)),
    ))
    return True


async def dar_por_leidos(db: AsyncSession, user_id: int, barra_id: str, tarea_id: str) -> int:
    """Los avisos de la campanita de UNA tarjeta, de UNA persona, quedan leídos
    (H-111, 26/11/2026): al abrir la tarjeta, decidir o entregar ya hizo lo que
    el aviso pedía, y el número de la campanita no tiene por qué seguir
    contándolo. Toda referencia de estos avisos empieza por
    "{barra}:{tarea}:" (ver `referencia`); con los dos puntos al final, otra
    tarjeta cuyo id empiece igual no entra. No hace commit: va en la
    transacción de quien llama. Devuelve cuántos marcó."""
    resultado = await db.execute(
        update(Notificacion)
        .where(
            Notificacion.user_id == user_id,
            Notificacion.origen_tipo == ORIGEN,
            Notificacion.leida == False,  # noqa: E712
            Notificacion.origen_ref.startswith(f"{barra_id}:{tarea_id}:", autoescape=True),
        )
        .values(leida=True)
        .execution_options(synchronize_session=False)
    )
    return resultado.rowcount or 0


async def decisiones_de(db: AsyncSession, version_id: str) -> Decisiones:
    return [
        (a, d) for a, d in (await db.execute(
            select(CalendarioDecision.aprobador_id, CalendarioDecision.decision)
            .where(CalendarioDecision.version_id == version_id)
            .order_by(CalendarioDecision.id)
        )).all()
    ]


async def recalcular(db: AsyncSession, entrega: CalendarioEntrega, tarea: CalendarioTarea) -> None:
    """Pone al día las fases, el resumen y el estado de la tarea después de
    cualquier cambio. Va en la misma transacción que el cambio."""
    fases = (await db.execute(
        select(CalendarioFase).where(CalendarioFase.tarea_id == tarea.id).order_by(CalendarioFase.orden)
    )).scalars().all()
    for fase, estado in zip(fases, estados_de_fases([f.estado for f in fases])):
        if fase.estado != estado:
            fase.estado = estado
    actual = next((f for f in fases if f.estado == "en-curso"), None)
    ultima = None
    if actual is not None:
        ultima = (await db.execute(
            select(CalendarioVersion).where(CalendarioVersion.fase_id == actual.id)
            .order_by(CalendarioVersion.ronda.desc()).limit(1)
        )).scalar_one_or_none()
    turno = None
    if ultima is not None and ultima.estado == "revision":
        turno = a_quien_le_toca(list(entrega.aprobadores or []), await decisiones_de(db, ultima.id))
    hay_versiones = (await db.execute(
        select(func.count()).select_from(CalendarioVersion).where(CalendarioVersion.tarea_id == tarea.id)
    )).scalar_one() > 0

    antes = (entrega.momento, entrega.fase_actual_id, entrega.ronda or 0)
    entrega.momento = momento_de(actual is not None, ultima.estado if ultima else None)
    entrega.fase_actual_id = actual.id if actual else None
    entrega.ronda = ultima.ronda if ultima else 0
    entrega.aprobador_de_turno_id = turno
    # Pasó algo de verdad (una entrega, una decisión, otra fase): la columna
    # vuelve a salir de las entregas, aunque alguien la hubiera movido a mano
    # (0075). Cambiar quién aprueba o el pedido no la mueve.
    if (entrega.momento, entrega.fase_actual_id, entrega.ronda) != antes:
        entrega.columna_manual = None
    nuevo = estado_de_tarea(entrega.momento, hay_versiones, tarea.estado)
    if nuevo != tarea.estado:
        tarea.estado = nuevo

    # Las fechas del tablero (0070). Entregar algo es haberla arrancado. Se
    # finaliza cuando se aprueba todo; si vuelve a haber algo para entregar
    # (le agregaron una fase), deja de estar finalizada y archivada.
    ahora = datetime.now(timezone.utc)
    if hay_versiones and entrega.iniciada_at is None:
        entrega.iniciada_at = ahora
    if entrega.momento == "aprobada":
        if entrega.finalizada_at is None:
            entrega.finalizada_at = ahora
    elif entrega.finalizada_at is not None or entrega.archivada_at is not None:
        entrega.finalizada_at = None
        entrega.archivada_at = None
        entrega.archivada_por_id = None
        entrega.desarchivada_at = None


def columna_de_entrega(entrega: CalendarioEntrega, hoy: date | None = None) -> str:
    """La columna del tablero de una entrega guardada (ver columna_de)."""
    from app.core.alcance import hoy_en_uruguay
    from app.core.config import settings
    return columna_de(
        entrega.momento,
        iniciada=entrega.iniciada_at is not None or (entrega.ronda or 0) > 0,
        finalizada_at=entrega.finalizada_at, archivada_at=entrega.archivada_at,
        desarchivada_at=entrega.desarchivada_at,
        hoy=hoy or hoy_en_uruguay(), dias_para_archivar=settings.ARCHIVAR_TARJETAS_DIAS,
        manual=getattr(entrega, "columna_manual", None),
    )


def columna_al_desarchivar(entrega) -> str:
    """A qué columna vuelve una tarjeta si se la saca del archivo: una
    aprobada, a Finalizado (sus días vuelven a contar desde ese momento); una
    que se archivó sin terminar (cancelada), a la que le toca por su momento:
    Ingresado, En proceso o Esperando feedback. Pura."""
    manual = getattr(entrega, "columna_manual", None)
    if manual in COLUMNAS_A_MANO:
        # La habían llevado a mano a una columna (0075): vuelve a esa.
        return manual
    if entrega.momento == "aprobada":
        return "finalizado"
    return columna_de(
        entrega.momento, iniciada=entrega.iniciada_at is not None or (entrega.ronda or 0) > 0,
        hoy=date.today(), dias_para_archivar=0,
    )


def archivada_sin_terminar(entrega) -> bool:
    """Si la tarjeta se archivó (canceló) sin que se aprobara: no se entrega
    ni se decide hasta que el equipo la saque del archivo. Pura."""
    return entrega.archivada_at is not None and entrega.momento != "aprobada"


def resumen_json(entrega: CalendarioEntrega, fases: list[CalendarioFase], rondas: dict[str, int]) -> dict:
    """Lo que viaja con la tarea en /calendario/datos y en "Mis tareas": en qué
    fase va, a quién le toca y en qué columna del tablero está. Sin imágenes
    ni historia (eso se pide al abrir)."""
    return {
        "tipoPieza": entrega.tipo_pieza,
        "momento": entrega.momento,
        "columna": columna_de_entrega(entrega),
        "ronda": entrega.ronda,
        "faseActual": entrega.fase_actual_id,
        "aprobadorDeTurno": entrega.aprobador_de_turno_id,
        "aprobadores": list(entrega.aprobadores or []),
        "fases": [
            {"id": f.id, "nombre": f.nombre, "estado": f.estado, "rondas": rondas.get(f.id, 0),
             # Lo que hay que cambiar, si la fase la abrió una devolución (0072).
             "motivo": f.motivo,
             # La armó la plataforma (la de nacer, la de reabrir o las viejas
             # «Entrega N», 26/11/2026): la pantalla no la nombra.
             "automatica": es_fase_automatica(f.nombre)}
            for f in fases
        ],
    }


def es_tarjeta_propia(usuario, tarea, entrega) -> bool:
    """Si una tarjeta es "de" esta persona: se ve siempre en su tablero,
    aunque la campaña quede fuera de su alcance del calendario (0070), porque
    la tiene que trabajar con anticipación. Pura.

    - Una cuenta externa: la tiene asignada o es de su agencia.
    - Alguien del equipo: la hace, la pidió, la lleva por Tienda (su
      responsable, 0090) o está entre quienes la aprueban."""
    from app.core import externos

    if externos.es_externo(usuario):
        return externos.es_tarea_propia(usuario, tarea)
    if usuario.id in (
        tarea.asignado_a_id, tarea.creado_por_id, getattr(tarea, "responsable_id", None),
        getattr(entrega, "creado_por_id", None),
    ):
        return True
    return usuario.id in list(getattr(entrega, "aprobadores", None) or [])


def condicion_tarjeta_propia(usuario):
    """La misma regla que `es_tarjeta_propia`, para el WHERE de una consulta
    que junta tareas con sus entregas."""
    from app.core import externos

    if externos.es_externo(usuario):
        return externos.condicion_tarea_propia(CalendarioTarea, usuario)
    return or_(
        CalendarioTarea.asignado_a_id == usuario.id,
        CalendarioTarea.creado_por_id == usuario.id,
        CalendarioTarea.responsable_id == usuario.id,
        CalendarioEntrega.creado_por_id == usuario.id,
        CalendarioEntrega.aprobadores.contains([usuario.id]),
    )


async def tarjetas_propias(db: AsyncSession, usuario, tarea_ids) -> set[str]:
    """De esas tareas, las que son tarjetas propias de esta persona."""
    ids = [i for i in set(tarea_ids or []) if i]
    if not ids:
        return set()
    filas = (await db.execute(
        select(CalendarioTarea, CalendarioEntrega)
        .join(CalendarioEntrega, CalendarioEntrega.tarea_id == CalendarioTarea.id)
        .where(CalendarioTarea.id.in_(ids))
    )).all()
    return {t.id for t, e in filas if es_tarjeta_propia(usuario, t, e)}


async def destinatarios_de_la_tarjeta(db: AsyncSession, tarea: CalendarioTarea, mundo: str) -> list[int]:
    """A quiénes les llega lo que es "para quien entrega": la persona
    asignada y, si la tarea es para una agencia, todas las cuentas activas de
    esa agencia que entran al mundo (la tarjeta es de la agencia: la puede
    estar mirando cualquiera de ellas). Sin repetidos."""
    from app.core import externos
    from app.core.mundos import puede_abrir
    from app.models.user import User

    ids: list[int] = []
    if tarea.asignado_a_id is not None:
        ids.append(tarea.asignado_a_id)
    # La agencia se compara sin tildes ni mayúsculas (19/11/2026): a una
    # cuenta guardada con «Disenadores» le llega lo de Diseñadores.
    clave = externos.clave_de_empresa(tarea.agencia) if tarea.para == "agencia" else None
    if clave:
        for u in (await db.execute(
            select(User).where(
                User.es_externo.is_(True), User.is_active.is_(True),
                externos.empresa_en_sql(User.empresa) == clave,
            ).order_by(User.id)
        )).scalars():
            if u.id not in ids and puede_abrir(u, mundo) and externos.puede_alguno(u, PERMISOS_DEL_NUCLEO):
                ids.append(u.id)
    return ids


async def quienes_ven_la_tarjeta(db: AsyncSession, tarea: CalendarioTarea, barra: CalendarioBarra,
                                 entrega: CalendarioEntrega | None, ids=None) -> list:
    """Las cuentas activas que pueden abrir esta tarjeta (`puede_ver_la_tarjeta`),
    por nombre. `ids`: solo entre esas (para controlar unas menciones sin
    recorrer a todos). Es la lista de a quién se puede mencionar (01/12/2026)."""
    from app.models.user import User

    consulta = select(User).where(User.is_active.is_(True))
    if ids is not None:
        ids = [i for i in set(ids) if isinstance(i, int)]
        if not ids:
            return []
        consulta = consulta.where(User.id.in_(ids))
    return [
        u for u in (await db.execute(consulta.order_by(User.full_name, User.id))).scalars()
        if puede_ver_la_tarjeta(u, tarea, entrega, barra.mundo, barra.desde, barra.hasta)
    ]


async def gestores_del_mundo(db: AsyncSession, mundo: str, menos: int | None = None) -> list[int]:
    """Quiénes pueden decidir como respaldo en ese mundo: las cuentas activas
    del equipo con `calendario.tareas` (o superadmin) que entran al mundo. Es a
    quienes hay que avisarles cuando una entrega no tiene a nadie más que la
    pueda aprobar. `menos`: a quién no (quien acaba de entregar)."""
    from app.core import externos
    from app.core.mundos import puede_abrir
    from app.models.user import User

    ids: list[int] = []
    for u in (await db.execute(
        select(User).where(User.is_active.is_(True), User.es_externo.is_(False)).order_by(User.id)
    )).scalars():
        if u.id != menos and puede_abrir(u, mundo) and externos.puede_tener(u, "calendario.tareas"):
            ids.append(u.id)
    return ids


async def crear_entregas_por_defecto(
    db: AsyncSession, tarea: CalendarioTarea, creador_id: int, aprobadores: list[int] | None = None,
) -> CalendarioEntrega:
    """Las entregas con las que nace una tarea para la agencia (ver
    config_por_defecto). Va en la misma transacción que el alta de la tarea,
    después de que la tarea existe (FK).

    `aprobadores`: para cuando quien la crea no puede ser quien la aprueba
    (la va a hacer esa misma persona). Vacía = decide quien tiene
    `calendario.tareas`, como respaldo."""
    conf = config_por_defecto(
        creador_id, tarea.descripcion, tarea.tipo, list(tarea.opciones or []), dict(tarea.detalles or {}),
    )
    if aprobadores is not None:
        conf["aprobadores"] = list(aprobadores)
    entrega = CalendarioEntrega(
        tarea_id=tarea.id, tipo_pieza=conf["tipo_pieza"], brief=conf["brief"], aprobadores=conf["aprobadores"],
        momento="produccion", ronda=0, creado_por_id=creador_id,
    )
    db.add(entrega)
    for orden, nombre in enumerate(conf["fases"]):
        db.add(CalendarioFase(
            id=nuevo_id("fa"), tarea_id=tarea.id, orden=orden, nombre=nombre,
            estado="en-curso" if orden == 0 else "pendiente",
        ))
    await db.flush()
    entrega.fase_actual_id = (await db.execute(
        select(CalendarioFase.id).where(CalendarioFase.tarea_id == tarea.id).order_by(CalendarioFase.orden).limit(1)
    )).scalar_one()
    return entrega


async def resumenes_de_entregas(db: AsyncSession, tareas, entregas: list | None = None) -> dict[str, dict]:
    """El resumen de cada tarea que lleva entregas, de entre `tareas` (una
    lista de ids o una subconsulta). Dos consultas, y una sola si no hay
    ninguna (lo común en la mayoría de los mundos). Si quien llama ya tiene
    las entregas (el tablero), las pasa y se ahorra una.

    Cada ida y vuelta a la base cuesta, con la base lejos, más que la consulta
    misma: por eso las rondas de cada fase vienen en la misma consulta que las
    fases (16/11/2026, medido en el tablero con 3.100 tarjetas)."""
    if entregas is None:
        entregas = (await db.execute(
            select(CalendarioEntrega).where(CalendarioEntrega.tarea_id.in_(tareas))
        )).scalars().all()
    if not entregas:
        return {}
    ids = [e.tarea_id for e in entregas]
    ultima_ronda = (
        select(func.max(CalendarioVersion.ronda)).where(CalendarioVersion.fase_id == CalendarioFase.id)
        .correlate(CalendarioFase).scalar_subquery()
    )
    fases: dict[str, list[CalendarioFase]] = {}
    rondas: dict[str, int] = {}
    for f, n in (await db.execute(
        select(CalendarioFase, ultima_ronda).where(CalendarioFase.tarea_id.in_(ids)).order_by(CalendarioFase.orden)
    )).all():
        fases.setdefault(f.tarea_id, []).append(f)
        if n is not None:
            rondas[f.id] = n
    return {e.tarea_id: resumen_json(e, fases.get(e.tarea_id, []), rondas) for e in entregas}


async def lo_entregado(db: AsyncSession, tareas) -> tuple[int, int]:
    """De entre `tareas` (una lista de ids o una subconsulta), en cuántas ya
    se entregó algo (alguna versión, aunque sea solo un link) y cuántos
    archivos guardados suman sus versiones: las imágenes y los ZIP originales
    (no cuentan los que nunca se guardaron por falta de lugar, ni los que
    vació la purga de antes del 19/11/2026). Es lo que dice
    `por_que_no_se_borra`. Una sola ida a la base."""
    de_esas = CalendarioVersion.tarea_id.in_(tareas)
    con_entregas = select(func.count(func.distinct(CalendarioVersion.tarea_id))).where(de_esas)
    imagenes = (
        select(func.count()).select_from(CalendarioVersionImagen)
        .join(CalendarioVersion, CalendarioVersion.id == CalendarioVersionImagen.version_id)
        .where(de_esas, CalendarioVersionImagen.datos.isnot(None))
    )
    zips = (
        select(func.count()).select_from(CalendarioVersionZip)
        .join(CalendarioVersion, CalendarioVersion.id == CalendarioVersionZip.version_id)
        .where(de_esas, CalendarioVersionZip.datos.isnot(None))
    )
    n_tareas, n_imagenes, n_zips = (await db.execute(
        select(con_entregas.scalar_subquery(), imagenes.scalar_subquery(), zips.scalar_subquery())
    )).one()
    return n_tareas or 0, (n_imagenes or 0) + (n_zips or 0)


# ---------------------------------------------------------------------------
# La pasada diaria
# ---------------------------------------------------------------------------

async def purgar_imagenes_viejas(
    db: AsyncSession, hoy: date | None = None, *, dias: int = 30, dias_final: int = 120,
) -> int:
    """NO SE USA desde el 19/11/2026: las imágenes no se borran (ver arriba).
    Queda solo por si algún día hay que liberar espacio A MANO, con los días
    que se pasen; nadie la llama sola. Vacía los bytes (la grande y la
    miniatura) de las versiones cuya acción terminó hace más de `dias`
    (`dias_final` para la versión aprobada de la última fase); las versiones,
    decisiones y marcas quedan."""
    hoy = hoy or date.today()
    otra_fase = aliased(CalendarioFase)
    ultima_fase = (
        select(func.max(otra_fase.orden)).where(otra_fase.tarea_id == CalendarioVersion.tarea_id)
        .correlate(CalendarioVersion).scalar_subquery()
    )
    es_final = and_(CalendarioVersion.estado == "aprobada", CalendarioFase.orden == ultima_fase)
    vencidas = (
        select(CalendarioVersion.id)
        .join(CalendarioFase, CalendarioFase.id == CalendarioVersion.fase_id)
        .join(CalendarioTarea, CalendarioTarea.id == CalendarioVersion.tarea_id)
        .join(CalendarioBarra, CalendarioBarra.id == CalendarioTarea.barra_id)
        .where(or_(
            and_(not_(es_final), CalendarioBarra.hasta < hoy - timedelta(days=dias)),
            and_(es_final, CalendarioBarra.hasta < hoy - timedelta(days=dias_final)),
        ))
    )
    r = await db.execute(
        update(CalendarioVersionImagen)
        .where(
            CalendarioVersionImagen.version_id.in_(vencidas),
            or_(CalendarioVersionImagen.datos.isnot(None), CalendarioVersionImagen.miniatura.isnot(None)),
        )
        .values(datos=None, miniatura=None, purgada_at=datetime.now(timezone.utc))
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return r.rowcount or 0


async def archivar_finalizadas(db: AsyncSession, hoy: date | None = None) -> int:
    """Deja guardado en Archivado lo que ya se archivó solo (ver
    se_archiva_sola): las finalizadas hace ARCHIVAR_TARJETAS_DIAS o más que
    nadie archivó a mano. El tablero ya las muestra en Archivado al leer;
    esto lo deja anotado (con `archivada_por_id` en null: se archivó sola) y
    sube la revisión de cada mundo tocado, así quien tiene el tablero abierto
    lo ve moverse sin recargar. También archiva las que quedaron sin terminar
    con la tarea cerrada a mano (ver abajo). Devuelve cuántas archivó."""
    from app.api.routes.calendario import _nueva_revision
    from app.core.alcance import hoy_en_uruguay
    from app.core.config import settings

    hoy = hoy or hoy_en_uruguay()
    dias = max(0, settings.ARCHIVAR_TARJETAS_DIAS)
    candidatas = (await db.execute(
        select(CalendarioEntrega, CalendarioBarra.mundo)
        .join(CalendarioTarea, CalendarioTarea.id == CalendarioEntrega.tarea_id)
        .join(CalendarioBarra, CalendarioBarra.id == CalendarioTarea.barra_id)
        .where(
            CalendarioEntrega.momento == "aprobada",
            CalendarioEntrega.archivada_at.is_(None),
            CalendarioEntrega.finalizada_at.isnot(None),
            # Aprobada, pero alguien la volvió a una columna a mano (0075):
            # no está en Finalizado, no se archiva sola.
            CalendarioEntrega.columna_manual.is_(None),
        )
        .with_for_update(of=CalendarioEntrega)
    )).all()
    ahora = datetime.now(timezone.utc)
    mundos: set[str] = set()
    n = 0
    for entrega, mundo in candidatas:
        if se_archiva_sola(entrega.finalizada_at, entrega.desarchivada_at, hoy, dias):
            entrega.archivada_at = ahora
            entrega.archivada_por_id = None
            mundos.add(mundo)
            n += 1
    # Las que se cerraron a mano («hecha» desde la ficha) sin terminar antes
    # de que cerrarlas las archivara (16/11/2026): quedaban para siempre en
    # Ingresado o En proceso. Desde ahora cerrar la tarea ya la archiva; esto
    # acomoda las de antes y cualquier camino que cierre la tarea sin pasar
    # por ahí. Una tarea con entregas solo queda «hecha» sola al aprobarse.
    for entrega, mundo in (await db.execute(
        select(CalendarioEntrega, CalendarioBarra.mundo)
        .join(CalendarioTarea, CalendarioTarea.id == CalendarioEntrega.tarea_id)
        .join(CalendarioBarra, CalendarioBarra.id == CalendarioTarea.barra_id)
        .where(
            CalendarioEntrega.momento != "aprobada",
            CalendarioEntrega.archivada_at.is_(None),
            CalendarioTarea.estado == "hecha",
        )
        .with_for_update(of=CalendarioEntrega)
    )).all():
        entrega.archivada_at = ahora
        entrega.archivada_por_id = None
        mundos.add(mundo)
        n += 1
    for mundo in sorted(mundos):
        await _nueva_revision(db, mundo)
    await db.commit()
    return n


async def run_pasada_diaria_entregas() -> None:
    """Loop perpetuo: una pasada al arrancar y después una por día. Pasa a
    Archivado las tarjetas finalizadas hace ARCHIVAR_TARJETAS_DIAS. Hasta el
    19/11/2026 también borraba las imágenes viejas: ya no (ver arriba).

    PENDIENTE (Ivan, 16/11/2026; no se hace hasta que se conecte Outlook):
    acá va también el mail a toda la empresa 1 o 2 días antes de que arranque
    una acción grande, con su entrega final (por ejemplo, el mailing de Black
    Friday ya aprobado). La pasada diaria es el lugar: ya sabe qué acciones
    arrancan y qué tarjetas quedaron finalizadas."""
    from app.core.database import AsyncSessionLocal

    while True:
        try:
            async with AsyncSessionLocal() as db:
                n = await archivar_finalizadas(db)
            if n:
                logger.info("tablero: %d tarjeta(s) finalizada(s) pasaron solas a Archivado", n)
        except Exception as exc:
            logger.error("tablero: falló el archivado diario -- %s", exc, exc_info=True)
        await asyncio.sleep(24 * 3600)
