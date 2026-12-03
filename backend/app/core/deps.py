from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import exists, select
from typing import Optional
from app.core.config import settings
from app.core.database import get_db
from app.core.externos import SIN_ACCESO, es_externo, puede_tener, ruta_permitida
from app.core.security import decode_token
from app.models.user import User
from app.models.local_asignacion import LocalAsignacion

bearer_scheme = HTTPBearer(auto_error=False)


def client_ip(request: Request) -> str:
    """IP real del cliente para AuditLog -- detrás del proxy de Render,
    request.client.host es la IP del proxy, no la del usuario. X-Forwarded-For
    trae la real primero en la cadena."""
    from app.core.rate_limit import ip_de_la_cadena  # la misma regla que el límite de pedidos
    ip = ip_de_la_cadena(request.headers.get("X-Forwarded-For"), settings.PROXY_SALTOS_DE_CONFIANZA)
    if ip:
        return ip
    return request.client.host if request.client else "unknown"


_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

# Cada cuánto hay que cambiar la contraseña. Ivan (24/11/2026): "que sea de
# 60 días el cambio" (antes, 20).
_PASSWORD_MAX_AGE_DAYS = 60

# Rutas que siguen accesibles aunque el usuario tenga la renovación de
# contraseña pendiente — sin esto, no habría forma de llegar a la pantalla
# que le permite justamente cambiarla.
_PASSWORD_CHANGE_EXEMPT_PATHS = {
    "/api/v1/auth/me",
    "/api/v1/auth/change-password",
    "/api/v1/auth/logout",
    "/api/v1/auth/refresh",
}


async def _needs_password_change(user: User, db: AsyncSession, es_sucursal: bool | None = None) -> bool:
    """Los logins de sucursal (LocalAsignacion) quedan afuera de esta política
    a propósito: comparten contraseña por diseño y ya no pueden cambiarla
    ellos mismos (ver /auth/change-password), así que exigírselo los dejaría
    trabados sin salida.

    `es_sucursal` lo trae get_current_user en la misma consulta que el
    usuario; sin él (otros llamadores) se pregunta aparte."""
    if es_sucursal is None:
        es_sucursal = (await db.execute(
            select(LocalAsignacion).where(LocalAsignacion.user_id == user.id).limit(1)
        )).scalar_one_or_none() is not None
    if es_sucursal:
        return False
    # Cuenta de agente (0092): entra sola desde la nube; nadie le cambiaría la
    # contraseña a mano. Solo el superadmin la crea así.
    if getattr(user, "clave_fija", False):
        return False

    if user.must_change_password:
        return True

    if user.password_changed_at:
        age = datetime.now(timezone.utc) - user.password_changed_at
        if age > timedelta(days=_PASSWORD_MAX_AGE_DAYS):
            return True

    return False


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    cookie_token = request.cookies.get("access_token")
    header_token = credentials.credentials if credentials else None

    if request.method in _UNSAFE_METHODS:
        # La cookie de sesión viaja sola en un request cross-site (por eso es
        # SameSite=None en producción — frontend y backend son dominios
        # distintos), así que un sitio malicioso podría hacer que el navegador
        # de un usuario logueado dispare un POST/PATCH/DELETE con la cookie
        # puesta, sin que el usuario se entere (CSRF). El header Authorization
        # no viaja solo — el navegador nunca lo agrega automáticamente, hay
        # que leerlo del localStorage de nuestro propio origen — así que exigirlo
        # para cualquier método que escribe/borra neutraliza ese ataque sin
        # afectar el uso normal (nuestro frontend ya lo manda siempre).
        token = header_token
    else:
        token = cookie_token or header_token

    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")

    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")

    user_id = payload.get("sub")
    try:
        user_id_int = int(user_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    # El usuario y si es un login de sucursal, en UN viaje a la base: esto
    # corre en cada pedido de la plataforma.
    es_sucursal = exists().where(LocalAsignacion.user_id == User.id).label("es_sucursal")
    fila = (await db.execute(
        select(User, es_sucursal).where(User.id == user_id_int, User.is_active == True)
    )).first()
    user = fila[0] if fila else None

    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    # JWT es sin estado — sin esto, un token robado seguía sirviendo después
    # de "cerrar sesión" o de cambiar la contraseña, hasta que expirara solo
    # (hasta 7 días para el refresh token). Cualquier token emitido antes de
    # esta marca queda invalidado, sin tocar la firma ni una lista de baneados.
    #
    # El margen de 2s es porque JWT codifica "iat" en segundos enteros (le
    # trunca los microsegundos), mientras que tokens_invalidated_at en la base
    # los conserva — sin este margen, un token emitido el mismo segundo en que
    # se invalida (ej. el que devuelve /change-password para no cortar la
    # sesión) podía quedar del lado "anterior" solo por el redondeo, y la
    # persona terminaba desconectada justo después de cambiar la contraseña.
    if user.tokens_invalidated_at is not None:
        iat = payload.get("iat")
        issued_at = datetime.fromtimestamp(iat, tz=timezone.utc) if iat else None
        if not issued_at or issued_at < user.tokens_invalidated_at - timedelta(seconds=2):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token invalidado — volvé a iniciar sesión")

    if request.url.path not in _PASSWORD_CHANGE_EXEMPT_PATHS and await _needs_password_change(user, db, bool(fila[1])):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="PASSWORD_CHANGE_REQUIRED",
        )

    # Una cuenta externa (la agencia) llega solo a su sesión, al calendario
    # (que cada ruta filtra) y a su campanita: ver app/core/externos.py. Va
    # acá, en la puerta de TODAS las rutas con sesión, para que una ruta nueva
    # que se olvide de mirar el flag no le muestre nada interno.
    if es_externo(user) and not ruta_permitida(request.url.path):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=SIN_ACCESO)

    return user


def require_permission(permission: str):
    """Dependencia de FastAPI que verifica que el usuario tenga un permiso específico.

    Los permisos viven en User.permissions (no en el rol) — el rol solo sirve
    para sembrar ese valor al asignarlo; de ahí en más cada usuario tiene su
    propia lista, editable desde su perfil."""
    async def _check(user: User = Depends(get_current_user)) -> User:
        # Con el freno de las cuentas externas: aunque un externo tuviera el
        # permiso en su lista (no debería: lo impiden el panel y la base), si
        # no es de los suyos no le sirve.
        if not puede_tener(user, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permiso requerido: {permission}",
            )
        return user
    return _check


def require_any_permission(*permissions: str):
    """Como require_permission, pero alcanza con tener UNO de los permisos.

    Existe para los endpoints que comparten dos pantallas con permisos
    distintos: el PATCH de descripciones, por ejemplo, lo usan el Convertidor
    (cenefas.view) y el Diccionario (cenefas.diccionario), que desde el
    2026-09-23 se pueden dar por separado."""
    async def _check(user: User = Depends(get_current_user)) -> User:
        if not any(puede_tener(user, p) for p in permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Permiso requerido: {' o '.join(permissions)}",
            )
        return user
    return _check


def require_nucleo():
    """Una de las tres pantallas desde las que se abre una tarjeta: el
    Calendario, Mis tareas o el Tablero (`PERMISOS_DEL_NUCLEO`). Lo de adentro
    de una tarjeta pide esto; lo propio de cada pantalla, su permiso."""
    from app.models.role import PERMISOS_DEL_NUCLEO
    return require_any_permission(*PERMISOS_DEL_NUCLEO)
