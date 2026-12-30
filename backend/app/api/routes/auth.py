import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import case, select, delete, func, or_, update
from sqlalchemy.orm import selectinload
from app.core.database import get_db

from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.security import (
    create_access_token, create_refresh_token, decode_token, hash_password, hash_password_async,
    necesita_actualizar, verify_password_async,
)
from app.core.deps import get_current_user, _needs_password_change, client_ip as _client_ip
from app.models.user import User
from app.core import alcance
from app.core.mundos import mundos_de
from app.services import agencias
from app.models.audit_log import AuditLog
from app.models.local_asignacion import LocalAsignacion
from app.schemas.auth import (
    CambiarNombreRequest,
    UserLogin,
    TokenResponse,
    RefreshRequest,
    UserResponse,
    ForgotPasswordRequest,
    ResetPasswordRequest,
    ChangePasswordRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])

_logger = logging.getLogger(__name__)

# El mismo para contraseña equivocada, email inexistente y cuenta bloqueada.
_CREDENCIALES_INVALIDAS = (
    "Email o contraseña incorrectos. A los 5 intentos fallidos la cuenta se bloquea "
    "15 minutos; para entrar igual, usá «¿Olvidaste tu contraseña?»."
)
_RESETS_POR_HORA = 3


def hash_de_token(token: str) -> str:
    """Lo que se guarda de un link de recuperación: su sha256 (64 caracteres)."""
    return hashlib.sha256(token.encode()).hexdigest()
_RESET_TOKEN_TTL = 3600  # 1 hora

_COOKIE_MAX_AGE_ACCESS  = settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
_COOKIE_MAX_AGE_REFRESH = settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400


def _set_auth_cookies(response: Response, access_token: str, refresh_token: str) -> None:
    is_prod = settings.APP_ENV == "production"
    common = dict(httponly=True, secure=is_prod, samesite="none" if is_prod else "lax")
    response.set_cookie("access_token",  access_token,  max_age=_COOKIE_MAX_AGE_ACCESS,  **common)
    response.set_cookie("refresh_token", refresh_token, max_age=_COOKIE_MAX_AGE_REFRESH, **common)


def _clear_auth_cookies(response: Response) -> None:
    # Must pass the same path/secure/samesite that were used when setting the
    # cookie — otherwise the browser won't match and the cookie stays alive.
    is_prod = settings.APP_ENV == "production"
    response.delete_cookie("access_token",  path="/", secure=is_prod, samesite="none" if is_prod else "lax")
    response.delete_cookie("refresh_token", path="/", secure=is_prod, samesite="none" if is_prod else "lax")


def _user_response(
    user: User, assigned_locales: list[str] | None = None, must_change_password: bool = False,
    mundos: list[str] | None = None,
) -> UserResponse:
    role = user.role
    # Qué fechas del calendario ve hoy (0070): el menú y el aviso de arriba
    # del calendario lo usan. Lo que de verdad recorta es cada ruta.
    v = alcance.ventana_de(user)
    ventana = {"desde": v[0].isoformat(), "hasta": v[1].isoformat()} if v and v != alcance.VACIA else None
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_superuser=user.is_superuser,
        role_id=role.id if role else None,
        role_name=role.name if role else None,
        permissions=user.permissions or [],
        assigned_locales=assigned_locales or [],
        # Una cuenta externa no tiene mundos propios: los de su trabajo
        # (agencias.mundos_con_trabajo, 25/11/2026), calculados por quien llama.
        mundos=mundos if mundos is not None else mundos_de(user),
        must_change_password=must_change_password,
        es_externo=bool(user.es_externo),
        empresa=user.empresa,
        es_comercial=bool(getattr(user, "es_comercial", False)),
        calendario_alcance=alcance.alcance_de(user),
        ventana=ventana,
        avisos_por_mail=bool(getattr(user, "avisos_por_mail", True)),
    )


# Solo a quien puso la clave correcta (H-049, 18/12/2026): antes una cuenta
# desactivada leía «Email o contraseña incorrectos… se bloquea 15 minutos» y
# la persona probaba claves y pedía otra sin entender. Con la clave mala, o
# bloqueada, lee lo mismo que un mail que no existe: no delata la cuenta.
_CUENTA_DESACTIVADA = "Tu cuenta está desactivada: hablá con quien administra Core Tienda."

_LOGIN_FAIL_LIMIT = 5
_LOGIN_LOCKOUT_MINUTES = 15
# Contra esta se compara cuando el mail no existe, para tardar lo mismo.
_HASH_DE_RELLENO = hash_password(secrets.token_urlsafe(16))


async def cuenta_por_email(db: AsyncSession, escrito: str) -> User | None:
    """La cuenta de ese mail (o del nombre del local, en una sucursal), como lo
    escribe la persona (H-012, 26/11/2026: «Ana@…» o un espacio de más al final
    rebotaban como «contraseña incorrecta» y sumaban intentos hasta el bloqueo).

    Primero tal cual; si no hay, sin espacios en los bordes y sin mirar
    mayúsculas. Si sin mayúsculas coinciden dos cuentas (de antes, cuando el
    alta no lo frenaba), ninguna: no se elige por la persona."""
    texto = (escrito or "").strip()
    if not texto:
        return None
    exacta = (await db.execute(select(User).where(User.email == texto))).scalar_one_or_none()
    if exacta is not None:
        return exacta
    parecidas = (await db.execute(
        select(User).where(func.lower(User.email) == texto.lower()).limit(2)
    )).scalars().all()
    return parecidas[0] if len(parecidas) == 1 else None


@router.post("/login", response_model=TokenResponse)
@limiter.limit("10/minute")
async def login(payload: UserLogin, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    """Bloqueo por intentos fallidos, persistido en la propia fila del
    usuario (no en Redis) — además del límite por IP de arriba, que un
    atacante puede esquivar mandando un X-Forwarded-For distinto en cada
    request (uvicorn confía en ese header por default). Esto no depende de
    la IP en absoluto ni de que Redis esté arriba: a la cuenta objetivo se la
    protege igual, y queda visible/reseteable desde el panel de admin."""
    # También las desactivadas: pasan por el mismo conteo, bloqueo y
    # comparación que las activas (mismo tiempo, mismas respuestas), y recién
    # con la clave correcta se les dice que están desactivadas (H-049).
    user = await cuenta_por_email(db, payload.email)

    now = datetime.now(timezone.utc)

    if not user:
        # Sin cuenta, igual se compara contra una clave de relleno: si no, la
        # respuesta salía más rápido y delataba qué mails existen (revisión de
        # seguridad, 03/12/2026).
        await verify_password_async(payload.password, _HASH_DE_RELLENO)
        raise HTTPException(status_code=401, detail=_CREDENCIALES_INVALIDAS)

    # El intento se cuenta ANTES de mirar la contraseña, en un solo UPDATE en
    # la base: antes se leía, se sumaba en Python y se guardaba, y 50 intentos
    # en paralelo sumaban 1 (revisión de seguridad, 03/12/2026). Así cada
    # intento recibe su número y pasado el tope ni se prueba la contraseña.
    # Una cuenta bloqueada no devuelve fila. Mismo mensaje que una contraseña
    # equivocada: decir "cuenta bloqueada" confirmaba que el email existe
    # (auditoría 15/11/2026).
    intento = (await db.execute(
        update(User)
        .where(User.id == user.id, or_(User.locked_until.is_(None), User.locked_until <= now))
        # Si venía de un bloqueo ya vencido, la cuenta empieza de nuevo.
        .values(
            failed_login_attempts=case((User.locked_until.is_not(None), 1), else_=User.failed_login_attempts + 1),
            locked_until=None,
        )
        .returning(User.failed_login_attempts)
        .execution_options(synchronize_session=False)
    )).scalar_one_or_none()
    # get_db() solo hace commit si el endpoint termina sin excepción: el
    # conteo se guarda ya, para que lo vean los intentos que corren a la par.
    await db.commit()
    if intento is None:
        raise HTTPException(status_code=401, detail=_CREDENCIALES_INVALIDAS)
    if intento > _LOGIN_FAIL_LIMIT or not await verify_password_async(payload.password, user.hashed_password):
        if intento >= _LOGIN_FAIL_LIMIT:
            await db.execute(
                update(User).where(User.id == user.id)
                .values(locked_until=now + timedelta(minutes=_LOGIN_LOCKOUT_MINUTES))
                .execution_options(synchronize_session=False)
            )
            await db.commit()
        raise HTTPException(status_code=401, detail=_CREDENCIALES_INVALIDAS)
    if not user.is_active:
        # Sin pase, sin cookies y sin «user.login»: no entró. El contador
        # vuelve a 0, como con cualquier clave correcta.
        await db.execute(
            update(User).where(User.id == user.id)
            .values(failed_login_attempts=0, locked_until=None)
            .execution_options(synchronize_session=False)
        )
        await db.commit()
        raise HTTPException(status_code=403, detail=_CUENTA_DESACTIVADA)
    await db.refresh(user)

    user.failed_login_attempts = 0
    user.locked_until = None
    # La contraseña guardada con el cifrado de antes (más pesado) se pasa al
    # de hoy, ya que la tenemos en la mano: el próximo ingreso es más rápido.
    if necesita_actualizar(user.hashed_password):
        user.hashed_password = await hash_password_async(payload.password)
    db.add(user)
    db.add(AuditLog(user_id=user.id, action="user.login", ip_address=_client_ip(request)))

    access_token  = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    _set_auth_cookies(response, access_token, refresh_token)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    # Accept token from cookie (primary) or request body (legacy clients)
    token = request.cookies.get("refresh_token")
    if not token:
        try:
            body = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
            token = body.get("refresh_token") if isinstance(body, dict) else None
        except Exception:
            token = None
    if not token:
        raise HTTPException(status_code=401, detail="No refresh token")

    data = decode_token(token)
    if not data or data.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    try:
        sub_id = int(data["sub"])
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    result = await db.execute(select(User).where(User.id == sub_id, User.is_active == True))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    if user.tokens_invalidated_at is not None:
        iat = data.get("iat")
        issued_at = datetime.fromtimestamp(iat, tz=timezone.utc) if iat else None
        # Mismo margen de 2s que en get_current_user — ver comentario ahí.
        if not issued_at or issued_at < user.tokens_invalidated_at - timedelta(seconds=2):
            raise HTTPException(status_code=401, detail="Token invalidado — volvé a iniciar sesión")

    # La sesión dura como mucho JWT_REFRESH_TOKEN_EXPIRE_DAYS desde que la
    # persona entró con su contraseña (`ini`); renovar no la estira. Los pases
    # de antes de este cambio no traen `ini`: cuenta el día en que se dieron.
    inicio = datetime.fromtimestamp(data.get("ini") or data.get("iat") or 0, tz=timezone.utc)
    if datetime.now(timezone.utc) - inicio > timedelta(days=settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS):
        raise HTTPException(status_code=401, detail="La sesión venció — volvé a iniciar sesión")

    access_token  = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id, inicio)
    _set_auth_cookies(response, access_token, refresh_token)
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    """Cierra la sesión de verdad, en todos los dispositivos de la persona.

    Antes solo borraba las cookies: el pase que quedaba en el navegador (o el
    que se hubiera llevado alguien) seguía sirviendo hasta 7 días y se podía
    renovar para siempre (revisión de seguridad, 03/12/2026). Ahora marca la
    cuenta: todo pase emitido hasta este momento deja de valer. Contesta 204
    igual aunque no venga ningún pase, como antes."""
    _clear_auth_cookies(response)
    candidatos: list[tuple[str, str]] = []
    auth = request.headers.get("Authorization") or ""
    if auth[:7].lower() == "bearer ":
        candidatos.append((auth[7:].strip(), "access"))
    for nombre, tipo in (("access_token", "access"), ("refresh_token", "refresh")):
        if request.cookies.get(nombre):
            candidatos.append((request.cookies[nombre], tipo))
    if request.headers.get("content-type", "").startswith("application/json"):
        try:
            body = await request.json()
        except Exception:
            body = None
        if isinstance(body, dict) and isinstance(body.get("refresh_token"), str):
            candidatos.append((body["refresh_token"], "refresh"))
    for token, tipo in candidatos:
        data = decode_token(token)
        if not data or data.get("type") != tipo:
            continue
        try:
            user = await db.get(User, int(data["sub"]))
        except (KeyError, TypeError, ValueError):
            continue
        if user:
            user.tokens_invalidated_at = datetime.now(timezone.utc)
            db.add(user)
            db.add(AuditLog(user_id=user.id, action="user.logout", ip_address=_client_ip(request)))
            break


@router.get("/me", response_model=UserResponse)
async def me(current_user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(User)
        .options(selectinload(User.role))
        .where(User.id == current_user.id)
    )
    locales_result = await db.execute(
        select(LocalAsignacion.local_nombre).where(LocalAsignacion.user_id == current_user.id)
    )
    assigned_locales = list(locales_result.scalars().all())
    must_change = await _needs_password_change(current_user, db)
    usuario = result.scalar_one()
    # La agencia: los mundos donde tiene trabajo (para el calendario, si se lo
    # habilitan); su tablero los junta todos.
    mundos = await agencias.mundos_con_trabajo(db, usuario) if usuario.es_externo else None
    respuesta = _user_response(usuario, assigned_locales, must_change, mundos)
    # Mini Fer (0138): el menú, la burbuja, Inicio y su perfil la llevan a /mini-fer en vez de Don Tino.
    from app.services import mini_fer
    respuesta.mini_fer = await mini_fer.es_duena(db, usuario)
    return respuesta


class Preferencias(BaseModel):
    # Si los avisos de la campanita le llegan también por mail (0079).
    avisosPorMail: bool


@router.patch("/me/preferencias")
async def cambiar_preferencias(
    payload: Preferencias,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Lo que cada persona elige para sí misma. Hoy, si quiere los avisos por
    mail (Ivan, 18/11/2026: prendidos por defecto, se apagan en Mi perfil)."""
    usuario = await db.get(User, current_user.id)
    usuario.avisos_por_mail = payload.avisosPorMail
    await db.commit()
    return {"avisosPorMail": usuario.avisos_por_mail}


@router.patch("/me/nombre")
@limiter.limit("10/minute")
async def cambiar_mi_nombre(
    request: Request,
    payload: CambiarNombreRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Cada uno corrige cómo se llama (H-104, 26/11/2026: quien quedaba mal
    escrito al darlo de alta dependía de un admin). Una sucursal no: su nombre
    es el del local y lo comparte todo el personal (como la contraseña)."""
    es_sucursal = (await db.execute(
        select(LocalAsignacion.id).where(LocalAsignacion.user_id == current_user.id).limit(1)
    )).scalar_one_or_none()
    if es_sucursal is not None:
        raise HTTPException(
            status_code=403,
            detail="El nombre de una sucursal es el del local: lo cambia quien administra Core Tienda",
        )
    usuario = await db.get(User, current_user.id)
    antes = usuario.full_name
    usuario.full_name = payload.full_name
    db.add(AuditLog(
        user_id=usuario.id, action="user.update_name", resource="user", resource_id=str(usuario.id),
        details={"antes": antes, "despues": usuario.full_name}, ip_address=_client_ip(request),
    ))
    await db.commit()
    return {"full_name": usuario.full_name}


@router.post("/forgot-password", status_code=200)
@limiter.limit("5/minute")
async def forgot_password(
    request: Request,
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    from app.services.email_service import ASUNTO_RECUPERACION, build_reset_email, email_configurado, send_email

    if not email_configurado():
        # El front muestra este caso con su propio texto (pedirle a quien
        # administra una contraseña nueva): no es un error de la persona.
        raise HTTPException(
            status_code=503,
            detail="La recuperación por mail todavía no está activada. Pedile a quien administra la plataforma que te genere una contraseña nueva.",
        )

    # Con el mismo criterio que el login (H-012): «Ana@…» encuentra a «ana@…».
    user = await cuenta_por_email(db, payload.email)
    if user is not None and not user.is_active:
        user = None

    if user:
        from app.models.password_reset_token import PasswordResetToken

        now = datetime.now(timezone.utc)
        # Sin TTL nativo como tenía Redis — barremos vencidos acá en vez de
        # un cron aparte, alcanza de sobra para el volumen de este endpoint.
        await db.execute(delete(PasswordResetToken).where(PasswordResetToken.expires_at < now))

        # Tope por persona: sin esto se le podían mandar mails de recuperación
        # sin límite a cualquiera (y gastar la cuota de envío). Por encima del
        # tope, la respuesta es la misma pero no sale ningún mail.
        pedidos_recientes = (await db.execute(
            select(func.count()).select_from(PasswordResetToken)
            .where(PasswordResetToken.user_id == user.id, PasswordResetToken.expires_at > now)
        )).scalar_one()
        if pedidos_recientes >= _RESETS_POR_HORA:
            _logger.warning("Recuperación de contraseña: tope por hora alcanzado para el usuario %s", user.id)
            return {"message": "Si el email está registrado, vas a recibir el link en los próximos minutos."}

        token = secrets.token_urlsafe(32)
        db.add(PasswordResetToken(
            # En la base va el hash, no el link: quien lea la tabla no puede
            # usarlo para cambiar contraseñas.
            token=hash_de_token(token),
            user_id=user.id,
            expires_at=now + timedelta(seconds=_RESET_TOKEN_TTL),
        ))

        reset_url = f"{settings.FRONTEND_URL}/reset-password?token={token}"
        html, plain = build_reset_email(reset_url, user.full_name, minutos=_RESET_TOKEN_TTL // 60)
        try:
            await send_email(user.email, ASUNTO_RECUPERACION, html, plain)
        except Exception as exc:
            _logger.error("Failed to send password reset email to %s: %s", user.email, exc)
            raise HTTPException(status_code=502, detail="Error al enviar el email. Intentá de nuevo.")

    # Respuesta idéntica exista o no el email — evita enumeración
    return {"message": "Si el email está registrado, vas a recibir el link en los próximos minutos."}


@router.post("/reset-password", status_code=200)
@limiter.limit("5/minute")
async def reset_password(
    request: Request,
    payload: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
):
    from app.models.password_reset_token import PasswordResetToken

    now = datetime.now(timezone.utc)
    result = await db.execute(
        select(PasswordResetToken, User)
        .join(User, User.id == PasswordResetToken.user_id)
        .where(
            PasswordResetToken.token == hash_de_token(payload.token),
            PasswordResetToken.expires_at > now,
            User.is_active == True,
        )
    )
    row = result.first()
    if not row:
        raise HTTPException(status_code=400, detail="Token inválido o expirado")
    reset_token, user = row

    user.hashed_password = await hash_password_async(payload.new_password)
    user.tokens_invalidated_at = now
    user.password_changed_at = now
    user.must_change_password = False  # la eligió el propio dueño de la cuenta
    user.failed_login_attempts = 0
    user.locked_until = None
    # Un solo uso, y con la contraseña nueva mueren también los otros links
    # que la persona haya pedido (revisión de seguridad, 03/12/2026).
    await db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == user.id))
    db.add(AuditLog(user_id=user.id, action="user.password_reset"))

    return {"message": "Contraseña actualizada correctamente."}


@router.post("/change-password", status_code=200)
@limiter.limit("10/minute")
async def change_password(
    request: Request,
    response: Response,
    payload: ChangePasswordRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Un usuario logueado cambia su propia contraseña sabiendo la actual —
    distinto del flujo de /reset-password, que es para cuando no tenés acceso.

    Los logins de sucursal (usuario = contraseña = nombre del local, sin dueño
    individual — ver create_sucursal_users.py) quedan afuera de este flujo:
    la contraseña es pública a propósito dentro del local, así que cualquiera
    que la supiera podría entrar una vez y cambiarla, dejando afuera para
    siempre al resto del personal real. Cambiarla es una decisión de un
    superadmin (vía /admin/users/{id}/reset-password), no autoservicio."""
    has_local = await db.execute(
        select(LocalAsignacion).where(LocalAsignacion.user_id == current_user.id).limit(1)
    )
    if has_local.scalar_one_or_none():
        raise HTTPException(
            status_code=403,
            detail="Los usuarios de sucursal no pueden cambiar su propia contraseña — pedile a un administrador que la resetee",
        )

    if not await verify_password_async(payload.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="La contraseña actual no es correcta")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=400, detail="La nueva contraseña tiene que ser distinta de la actual")

    now = datetime.now(timezone.utc)
    current_user.hashed_password = await hash_password_async(payload.new_password)
    current_user.tokens_invalidated_at = now
    current_user.password_changed_at = now
    current_user.must_change_password = False
    db.add(current_user)
    db.add(AuditLog(user_id=current_user.id, action="user.password_change"))
    # Los links de recuperación pedidos antes ya no sirven para nada bueno.
    from app.models.password_reset_token import PasswordResetToken
    await db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == current_user.id))

    # tokens_invalidated_at recién puesto mata cualquier token viejo — incluido
    # el que se está usando en este mismo request. Sin emitir uno nuevo acá, la
    # siguiente llamada del frontend (incluso /auth/me) rebota con 401, el
    # intento de refresh también falla (el refresh token quedó invalidado
    # igual) y el interceptor manda a la persona de vuelta a /login — quedaba
    # forzada a loguearse de nuevo justo después de cambiar la contraseña.
    access_token = create_access_token(current_user.id)
    refresh_token = create_refresh_token(current_user.id)
    _set_auth_cookies(response, access_token, refresh_token)

    return {
        "message": "Contraseña actualizada correctamente.",
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }


