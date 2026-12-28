"""Clientes VIP, etapa 6, parte 3 (tarjeta #16): la cédula de cada cliente VIP, solo para cruzar con Salesforce.

Nuestro número de cliente no coincide con ningún id de Salesforce; Ivan: «con la cédula se construye el id de contacto y
todo contacto tiene documento en Salesforce». Así que el cruce va por documento. Pero la cédula es un dato personal:
se guarda lo mínimo necesario para cruzar.

Por qué un HMAC con una clave fuera de la base, y no la cédula ni un hash común: en Uruguay hay unos 10 millones de
cédulas posibles. Un hash común (aunque tenga una sal guardada en la base) se revierte probándolas todas en segundos:
sería como guardar la cédula. Con HMAC-SHA256 y una clave que vive SOLO en el entorno del servidor (VIP_CEDULA_SAL, en
Render; nunca en el repo ni en la base), si se filtra la base no se filtran las cédulas. Si se filtra la clave, se
pueden recuperar probando todas: por eso no va a ningún otro lado. Cambiar la clave obliga a volver a subir las
cédulas (se guarda una huella de la clave, 8 hexadecimales de un HMAC de un texto fijo, y la API avisa si no coincide).

Normalización (la misma de los dos lados, el nuestro y el de Salesforce): solo los dígitos, sin ceros a la izquierda.
- Con 8 dígitos: si el dígito verificador uruguayo (pesos 2, 9, 8, 7, 6, 3, 4) cuadra, es base + DV; si no cuadra, se
  usa tal cual y se cuenta («DV que no cuadra»).
- Con 7 dígitos o menos: es la base y se le calcula el DV. Si son 7 y pueden ser una base vieja de 6 más su DV, se
  guardan las dos formas (y un cruce que no es 1 a 1 se descarta y se cuenta).
- Lo extranjero (con letras, un país que no es Uruguay o más de 8 cifras): en mayúsculas alfanuméricas con «X:»
  adelante (los números, sin ceros a la izquierda).
El hash: HMAC-SHA256(VIP_CEDULA_SAL, "uy-ci:" + forma).

La cédula nunca va a un registro, a un error ni a una respuesta: los errores dicen el número de fila y el motivo.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import unicodedata

PESOS = (2, 9, 8, 7, 6, 3, 4)
PREFIJO = "uy-ci:"
TEXTO_HUELLA = "core-tienda/clientes-vip/huella-de-la-clave-de-las-cedulas"
PAISES_UY = {"", "UY", "URY", "URUGUAY", "858", "ORIENTAL", "ROU"}
SIN_CLAVE = ("Falta configurar la clave de las cédulas en el servidor (VIP_CEDULA_SAL): sin ella no se guarda ninguna "
             "cédula. La configura Ivan en Render.")
# El «Acá va» de lo mismo (Otros datos › Cédulas y Salesforce): la pantalla lo traduce (vip_textos.py).
ACA_VA_SIN_CLAVE = "Acá va: " + SIN_CLAVE


class DocumentoInvalido(ValueError):
    """Un documento que no se puede leer. El mensaje nunca trae el valor."""


def digito_verificador(base: str) -> int:
    """El dígito verificador de una cédula uruguaya (la base de hasta 7 dígitos)."""
    b = base.zfill(7)
    if len(b) != 7 or not b.isdecimal():
        raise DocumentoInvalido("la base de la cédula no tiene 7 dígitos")
    s = sum(int(d) * p for d, p in zip(b, PESOS))
    return (10 - s % 10) % 10


def _pais(p) -> str:
    t = unicodedata.normalize("NFKD", str(p or "")).encode("ascii", "ignore").decode().upper()
    return re.sub(r"[^A-Z0-9]", "", t)


def formas(texto, pais=None) -> tuple[list[str], str | None]:
    """Las formas normalizadas de un documento y una nota (None, «dv_no_cuadra», «ambigua» o «extranjera»).
    DocumentoInvalido (sin el valor) si no se puede leer."""
    if texto is None:
        raise DocumentoInvalido("la cédula está vacía")
    if isinstance(texto, bool) or not isinstance(texto, (str, int, float)):
        raise DocumentoInvalido("la cédula no es un texto ni un número")
    if isinstance(texto, float):
        # NaN o infinito: int() tiraría un ValueError u OverflowError común (sin el número de fila).
        if texto != texto or texto in (float("inf"), float("-inf")) or texto != int(texto):
            raise DocumentoInvalido("la cédula no es un número")
        texto = str(int(texto))
    t = str(texto).strip()
    if not t:
        raise DocumentoInvalido("la cédula está vacía")
    extranjera = _pais(pais) not in PAISES_UY or re.search(r"[A-Za-z]", t) is not None
    if extranjera:
        limpio = re.sub(r"[^A-Z0-9]", "", unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().upper())
        if len(limpio) < 4 or len(limpio) > 20:
            raise DocumentoInvalido("el documento extranjero tiene que tener de 4 a 20 letras o números")
        return [f"X:{limpio}"], "extranjera"
    d = re.sub(r"\D", "", t).lstrip("0")
    if not d:
        raise DocumentoInvalido("la cédula no tiene números")
    if len(d) > 8:
        # Más de 8 cifras no es una cédula uruguaya (28/12/2026: en la tabla de Fidelidad son documentos de otro país,
        # con otro prefijo en el External Id). Va como extranjera, igual al cargar que al buscar: antes frenaba la carga
        # entera y el buscador no lo encontraba. Lo que pasa de 20 cifras sí es un error.
        if len(d) > 20:
            raise DocumentoInvalido("el documento tiene más de 20 dígitos")
        return [f"X:{d}"], "extranjera"
    if len(d) == 8:
        return [d], (None if digito_verificador(d[:7]) == int(d[7]) else "dv_no_cuadra")
    con_dv = d + str(digito_verificador(d))
    if len(d) == 7 and digito_verificador(d[:6]) == int(d[6]):
        return [con_dv, d], "ambigua"
    return [con_dv], None


def hash_de(forma: str, clave: str) -> str:
    """HMAC-SHA256(clave, "uy-ci:" + forma), en hexadecimal (64)."""
    return hmac.new(clave.encode("utf-8"), (PREFIJO + forma).encode("utf-8"), hashlib.sha256).hexdigest()


def hashes(texto, clave: str, pais=None) -> tuple[list[str], str | None]:
    """Los hash de las formas de un documento (hasta 2) y su nota."""
    fs, nota = formas(texto, pais)
    return [hash_de(f, clave) for f in fs], nota


def huella_de_la_clave(clave: str) -> str:
    """8 hexadecimales que cambian si cambia la clave (sin revelarla)."""
    return hmac.new(clave.encode("utf-8"), TEXTO_HUELLA.encode("utf-8"), hashlib.sha256).hexdigest()[:8]


def clave_del_servidor() -> str:
    from app.core.config import settings  # noqa: PLC0415

    return (getattr(settings, "VIP_CEDULA_SAL", "") or "").strip()


def contar(contadores: dict, nota: str | None) -> None:
    if nota:
        contadores[nota] = contadores.get(nota, 0) + 1


_BORRAR = "DELETE FROM vip_cliente_documento WHERE id_cliente = ANY(CAST(:ids AS bigint[]))"
_INSERTAR = """
INSERT INTO vip_cliente_documento (id_cliente, doc_hash, fuente, carga_id) VALUES (:id, :h, :f, :c)
ON CONFLICT (id_cliente, doc_hash) DO UPDATE SET fuente = EXCLUDED.fuente, carga_id = EXCLUDED.carga_id
"""


async def guardar(db, pares: list[tuple[int, list[str]]], fuente: str, carga_id: int | None) -> int:
    """Reemplaza los hash de esos clientes (si la cédula cambió, la vieja se va). Devuelve cuántas filas guardó."""
    from sqlalchemy import text  # noqa: PLC0415

    por = {}
    for i, hs in pares:
        por[int(i)] = hs[:2]
    if not por:
        return 0
    await db.execute(text(_BORRAR), {"ids": list(por)})
    filas = [{"id": i, "h": h, "f": fuente, "c": carga_id} for i, hs in por.items() for h in hs]
    await db.execute(text(_INSERTAR), filas)
    return len(filas)
