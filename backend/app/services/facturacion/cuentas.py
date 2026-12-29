"""CRUD de cuentas de Facturación. "Eliminar" siempre es soft-delete
(activa=False) -- nunca se borra una fila, para no perder el nombre de
cuenta de movimientos/canjes históricos que la referencian (ver
FacturacionCuenta)."""
import unicodedata

from sqlalchemy import func, select

from app.models.facturacion_canje import FacturacionCanje
from app.models.facturacion_cuenta import FacturacionCuenta
from app.models.facturacion_movimiento import FacturacionMovimiento
from app.models.facturacion_proveedor_cuenta import FacturacionProveedorCuenta


def cuenta_to_dict(c: FacturacionCuenta) -> dict:
    return {"id": c.id, "nombre": c.nombre, "activa": c.activa}


def limpiar_nombre(nombre: str) -> str:
    """El nombre de una cuenta como se guarda: sin espacios de más. ValueError, con la frase para la persona, si
    queda vacío o trae un carácter de control (H-188: por la API se creaba una cuenta en blanco, que quedaba primera
    y elegida en el tablero; H-190: un carácter nulo daba 500). Pura."""
    limpio = " ".join(nombre.split())
    if not limpio:
        raise ValueError("La cuenta necesita un nombre")
    if any(unicodedata.category(c) == "Cc" for c in limpio):
        raise ValueError("El nombre tiene un carácter que no se puede guardar: escribilo de nuevo")
    return limpio


def clave_de_nombre(nombre: str) -> str:
    """Con qué se compara un nombre para saber si ya existe: sin mayúsculas, tildes ni espacios de más
    («Cuenta ñandú» y «CUENTA ÑANDU» son la misma, H-188). La eñe sigue siendo eñe: «Peña» no es «Pena». Pura."""
    descompuesto = unicodedata.normalize("NFD", " ".join(nombre.split()).casefold())
    sin_tildes = "".join(c for c in descompuesto if not unicodedata.combining(c) or c == "̃")
    return unicodedata.normalize("NFC", sin_tildes)


async def cuenta_con_el_mismo_nombre(db, nombre: str, excepto_id: int | None = None) -> FacturacionCuenta | None:
    """La cuenta (activa o no) que ya se llama así, salvo la que se está renombrando. Las cuentas son pocas: se
    comparan todas acá y no con un índice (la base solo frena el nombre idéntico)."""
    clave = clave_de_nombre(nombre)
    for cuenta in await listar_cuentas(db, incluir_inactivas=True):
        if cuenta.id != excepto_id and clave_de_nombre(cuenta.nombre) == clave:
            return cuenta
    return None


def ya_existe(cuenta: FacturacionCuenta) -> str:
    """Lo que se le dice a quien quiere crear (o renombrar) una cuenta con un nombre que ya está. Pura."""
    if cuenta.activa:
        return f"Ya existe una cuenta con ese nombre: «{cuenta.nombre}»"
    return f"Ya existe una cuenta con ese nombre: «{cuenta.nombre}», desactivada (podés reactivarla)"


async def listar_cuentas(db, incluir_inactivas: bool = False) -> list[FacturacionCuenta]:
    stmt = select(FacturacionCuenta).order_by(FacturacionCuenta.nombre)
    if not incluir_inactivas:
        stmt = stmt.where(FacturacionCuenta.activa.is_(True))
    return (await db.execute(stmt)).scalars().all()


async def crear_cuenta(db, nombre: str) -> FacturacionCuenta:
    """El nombre ya viene limpio y sin repetir (lo revisa la ruta con limpiar_nombre y cuenta_con_el_mismo_nombre)."""
    cuenta = FacturacionCuenta(nombre=limpiar_nombre(nombre), activa=True)
    db.add(cuenta)
    await db.flush()
    return cuenta


def editar_cuenta(cuenta: FacturacionCuenta, nombre: str | None, activa: bool | None) -> FacturacionCuenta:
    """activa=False es el "eliminar" de la UI -- ver docstring del módulo."""
    if nombre is not None:
        cuenta.nombre = limpiar_nombre(nombre)
    if activa is not None:
        cuenta.activa = activa
    return cuenta


# ---------------------------------------------------------------------------
# Lo que Valentina mira en la pantalla de Cuentas (15/12/2026)
# ---------------------------------------------------------------------------

def armar_cuentas_con_uso(cuentas, movimientos: dict, canjes: dict, proveedores: dict) -> dict:
    """Cada cuenta (activas e inactivas) con lo que tiene cargado: cuántos movimientos y canjes, y cuántos
    proveedores se le recomiendan solos al subir una factura (los que dejan de recomendarse si se desactiva).
    Los contadores van por cuenta_id; los movimientos y canjes viejos sin cuenta (cuenta_id vacío), aparte. Pura."""
    salida: dict = {"cuentas": [
        {"id": c.id, "nombre": c.nombre, "activa": bool(c.activa),
         "movimientos": int(movimientos.get(c.id, 0)), "canjes": int(canjes.get(c.id, 0)),
         "proveedores_que_se_le_recomiendan": int(proveedores.get(c.id, 0))}
        for c in cuentas
    ]}
    if movimientos.get(None):
        salida["movimientos_sin_cuenta"] = int(movimientos[None])
    if canjes.get(None):
        salida["canjes_sin_cuenta"] = int(canjes[None])
    return salida


async def _contar_por_cuenta(db, columna) -> dict:
    return {cid: n for cid, n in (await db.execute(select(columna, func.count()).group_by(columna))).all()}


async def cuentas_con_uso(db) -> dict:
    """Solo lectura: lo de armar_cuentas_con_uso, leído de la base (cuatro consultas cortas)."""
    return armar_cuentas_con_uso(
        await listar_cuentas(db, incluir_inactivas=True),
        await _contar_por_cuenta(db, FacturacionMovimiento.cuenta_id),
        await _contar_por_cuenta(db, FacturacionCanje.cuenta_id),
        await _contar_por_cuenta(db, FacturacionProveedorCuenta.cuenta_id),
    )
