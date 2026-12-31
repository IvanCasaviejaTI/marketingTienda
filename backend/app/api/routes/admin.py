"""Endpoints de administración — Super Admin y Admin (con restricciones entre sí).

Las cuentas externas (la agencia, 0069) se crean y se editan acá, con el
mismo panel: `es_externo` y el nombre de la empresa. Un externo nunca recibe
permisos de gestión ni de admin, ni un rol: el servidor lo rechaza aunque se
pida (`_ensure_externo_puede_tener`), y la base también (ver la 0069).

La empresa se elige de las agencias que ya existen (GET /agencias) o se
agrega una nueva, y se guarda como ya está escrita si es la misma
(19/11/2026, ver app/services/agencias.py).
"""
import secrets
import string
from datetime import date, datetime, timedelta, timezone

from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, EmailStr, Field, field_validator
from app.schemas.auth import _validate_password_strength, nombre_de_cuenta
from sqlalchemy import case, delete, or_, select, desc, func, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import get_current_user, client_ip as _client_ip
from app.core.security import hash_password
from app.core.rate_limit import limiter
from app.models.ai_usage_log import AIUsageLog
from app.models.audit_log import AuditLog
from app.models.cenefa_job import CenefaJob
from app.models.calendario import CalendarioTarea
from app.models.local_asignacion import LocalAsignacion
from app.models.role import Role, ALL_PERMISSIONS, SOLO_A_MANO, is_view_permission
from app.core import alcance, externos
from app.core.mundos import MUNDOS, mundos_de, mundos_iniciales, mundos_que_no_puede_dar
from app.core.tableros import tablero_de
from app.models.user import User
from app.services import agencias, historia_lectores
from app.services.espacio import MB, tamano_de_la_base

router = APIRouter(prefix="/admin", tags=["admin"])



def _require_admin_panel(current_user: User = Depends(get_current_user)) -> User:
    """Puede ver el panel (listar usuarios/roles/permisos)."""
    if current_user.is_superuser or "platform.admin" in (current_user.permissions or []):
        return current_user
    raise HTTPException(status_code=403, detail="Acceso denegado — solo administradores")


def _require_user_management(current_user: User = Depends(get_current_user)) -> User:
    """Puede mutar: crear/editar usuarios, asignar roles y permisos, CRUD de roles."""
    if current_user.is_superuser or "platform.users.manage" in (current_user.permissions or []):
        return current_user
    raise HTTPException(status_code=403, detail="Acceso denegado — permiso de gestión de usuarios requerido")


_ADMIN_TIER_PERMISSIONS = {"platform.super", "platform.admin", "platform.users.manage"}


async def _check_not_protected_admin(current_user: User, target_user: User, db: AsyncSession) -> None:
    """Un Admin (no super) no puede modificar a otro Admin ni al Super Admin —
    solo el Super Admin puede tocar esas cuentas.

    Protege por rol Y por permiso individual: los permisos viven en
    User.permissions y pueden divergir del rol después de asignados, así que
    alcanzar con mirar el nombre del rol dejaba a un usuario "Usuario" con
    platform.users.manage tildado a mano sin ninguna protección entre pares."""
    if current_user.is_superuser:
        return
    if target_user.is_superuser:
        raise HTTPException(status_code=403, detail="Solo el Super Admin puede modificar esta cuenta")
    if _ADMIN_TIER_PERMISSIONS & set(target_user.permissions or []):
        raise HTTPException(status_code=403, detail="No podés modificar a otro administrador")
    # Quien ve Clientes VIP, y las cuentas de agente (clave fija, como la de
    # Valentina), solo las toca el Super Admin (revisión de seguridad,
    # 03/12/2026): un admin que les cambiara la contraseña o el mail se
    # quedaba con su acceso a los datos confidenciales.
    if SOLO_A_MANO & set(target_user.permissions or []) or getattr(target_user, "clave_fija", False):
        raise HTTPException(status_code=403, detail="Solo el Super Admin puede modificar esta cuenta")
    if target_user.role_id is not None:
        role = await db.get(Role, target_user.role_id)
        if role and role.name == "Admin":
            raise HTTPException(status_code=403, detail="No podés modificar a otro Admin")


def _ensure_can_grant(current_user: User, permissions: list[str]) -> None:
    """Nadie puede otorgar (a un rol o a un usuario) un permiso que no tiene
    él mismo — sin esto, cualquier cuenta con platform.users.manage podía
    crearse un rol con TODOS los permisos y asignárselo, sin ser Superadmin."""
    if current_user.is_superuser:
        return
    missing = [p for p in permissions if p not in (current_user.permissions or [])]
    if missing:
        raise HTTPException(
            status_code=403,
            detail=f"No podés otorgar permisos que vos mismo no tenés: {missing}",
        )


def _ensure_externo_puede_tener(target: User, permissions: list[str]) -> None:
    """Una cuenta externa (la agencia) tiene como mucho los permisos de
    PERMISOS_DE_EXTERNOS: nada de gestión (tareas, edición del calendario,
    Retail Media) ni de admin. Lo pida quien lo pida, superadmin incluido."""
    if not externos.es_externo(target):
        return
    de_mas = externos.permisos_no_permitidos(permissions)
    if de_mas:
        raise HTTPException(
            status_code=422,
            detail=f"Una cuenta externa solo puede ver el calendario: no se le pueden dar {de_mas}",
        )


def _ensure_not_self(current_user: User, user_id: int) -> None:
    """Un Admin (no super) no puede tocar su propio rol/permisos — si pudiera,
    la restricción de 'no otorgar lo que no tenés' se podría esquivar
    escalando de a poco entre varias cuentas con este mismo permiso."""
    if current_user.is_superuser:
        return
    if user_id == current_user.id:
        raise HTTPException(status_code=403, detail="No podés modificar tu propio rol o permisos")


def _temp_password(length: int = 16) -> str:
    chars = string.ascii_letters + string.digits + "!@#$"
    pwd = (
        secrets.choice(string.ascii_uppercase)
        + secrets.choice(string.digits)
        + secrets.choice("!@#$")
        + "".join(secrets.choice(chars) for _ in range(length - 3))
    )
    return pwd


# ---------------------------------------------------------------------------
# Permisos disponibles
# ---------------------------------------------------------------------------

@router.get("/permissions")
async def list_permissions(_: User = Depends(_require_admin_panel)):
    return [
        {"key": key, "description": desc}
        for key, desc in ALL_PERMISSIONS.items()
    ]


# ---------------------------------------------------------------------------
# Roles
# ---------------------------------------------------------------------------

class CreateRoleRequest(BaseModel):
    name: str
    description: str = ""
    permissions: list[str] = []


class UpdateRoleRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    permissions: list[str] | None = None


@router.get("/roles")
async def list_roles(
    _: User = Depends(_require_admin_panel),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Role).order_by(Role.id))
    roles = result.scalars().all()
    return [
        {
            "id":          r.id,
            "name":        r.name,
            "description": r.description,
            "permissions": r.permissions or [],
            "is_system":   r.is_system,
            "view_only":   r.view_only,
        }
        for r in roles
    ]


@router.post("/roles", status_code=201)
@limiter.limit("20/minute")
async def create_role(
    payload: CreateRoleRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    unknown = [p for p in payload.permissions if p not in ALL_PERMISSIONS]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Permisos desconocidos: {unknown}")
    _ensure_can_grant(current_user, payload.permissions)

    existing = await db.execute(select(Role).where(Role.name == payload.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Ya existe un rol con ese nombre")

    role = Role(
        name=payload.name,
        description=payload.description,
        permissions=payload.permissions,
        is_system=False,
    )
    db.add(role)
    await db.flush()
    db.add(AuditLog(
        user_id=current_user.id, action="admin.role.create", resource="role", resource_id=str(role.id),
        details={"name": role.name, "permissions": role.permissions}, ip_address=_client_ip(request),
    ))
    return {"id": role.id, "name": role.name, "description": role.description, "permissions": role.permissions, "is_system": False, "view_only": False}


@router.patch("/roles/{role_id}")
@limiter.limit("20/minute")
async def update_role(
    role_id: int,
    payload: UpdateRoleRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    role = await db.get(Role, role_id)
    if not role:
        raise HTTPException(status_code=404, detail="Rol no encontrado")

    if payload.permissions is not None:
        unknown = [p for p in payload.permissions if p not in ALL_PERMISSIONS]
        if unknown:
            raise HTTPException(status_code=422, detail=f"Permisos desconocidos: {unknown}")
        if role.is_system and not current_user.is_superuser:
            raise HTTPException(
                status_code=403,
                detail="Solo el Super Admin puede cambiar los permisos de un rol del sistema",
            )
        _ensure_can_grant(current_user, payload.permissions)
        role.permissions = payload.permissions

    if payload.name is not None:
        if role.is_system:
            raise HTTPException(status_code=400, detail="No se puede renombrar un rol del sistema")
        role.name = payload.name

    if payload.description is not None:
        role.description = payload.description

    db.add(role)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.role.update", resource="role", resource_id=str(role.id),
        details={"name": role.name, "permissions": role.permissions}, ip_address=_client_ip(request),
    ))
    return {"id": role.id, "name": role.name, "description": role.description, "permissions": role.permissions, "is_system": role.is_system, "view_only": role.view_only}


@router.delete("/roles/{role_id}", status_code=204)
@limiter.limit("20/minute")
async def delete_role(
    role_id: int,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    role = await db.get(Role, role_id)
    if not role:
        raise HTTPException(status_code=404, detail="Rol no encontrado")
    if role.is_system:
        raise HTTPException(status_code=400, detail="No se pueden eliminar roles del sistema")
    db.add(AuditLog(
        user_id=current_user.id, action="admin.role.delete", resource="role", resource_id=str(role.id),
        details={"name": role.name}, ip_address=_client_ip(request),
    ))
    await db.delete(role)
    return None


# ---------------------------------------------------------------------------
# Usuarios
# ---------------------------------------------------------------------------

class CreateUserRequest(BaseModel):
    email: EmailStr
    full_name: str
    password: str
    role_id: int | None = None
    # Cuenta externa (la agencia): sin rol, solo ve el calendario, con la
    # vista limitada de app/core/externos.py. La empresa es obligatoria.
    es_externo: bool = False
    empresa: str | None = Field(None, max_length=120)
    # Ya no se usa (25/11/2026, Ivan: elegirle mundos a una agencia "sería al
    # pedo, porque tienen acceso a su tablero"): una cuenta externa ve su
    # trabajo de cualquier mundo (app/core/mundos.py, `mundos_de`). Queda para
    # no romper un panel abierto desde antes; si viene, no se mira. A una
    # interna se le dan según su rol, como siempre.
    mundos: list[str] | None = None
    # Hasta dónde ve el calendario (0070). Sin decirlo: una externa, "No lo
    # ve"; una del equipo, "Todo" (ver app/core/alcance.py).
    calendario_alcance: str | None = None
    # Cuenta de agente (0092): no se le pide cambiar la contraseña. Solo el
    # superadmin, y nunca para una cuenta externa.
    clave_fija: bool = False
    # Cuenta de un comercial (0114): del equipo, sin rol, arranca con «Mi
    # competencia» (ver _crear_comercial).
    es_comercial: bool = False

    # Sin vacío ni de más de 255 letras (H-148): antes uno largo daba un 500.
    @field_validator("full_name")
    @classmethod
    def nombre_valido(cls, v: str) -> str:
        return nombre_de_cuenta(v)


class UpdateAlcanceRequest(BaseModel):
    calendario_alcance: str


class UpdateClaveFijaRequest(BaseModel):
    clave_fija: bool


class UpdateComercialRequest(BaseModel):
    es_comercial: bool


class UpdateExternoRequest(BaseModel):
    es_externo: bool
    empresa: str | None = Field(None, max_length=120)
    # Si es la única cuenta de una agencia que no es un tablero y se la pasa
    # a otra: llevarse también las tarjetas y las plantillas de la vieja. Solo
    # si se pide (21/11/2026): el panel pregunta antes, con lo que contesta
    # GET /admin/users/{id}/pase-de-agencia. Ver update_externo.
    pasar_tarjetas: bool = False


class AssignRoleRequest(BaseModel):
    role_id: int | None


class UpdatePermissionsRequest(BaseModel):
    permissions: list[str]


class UpdateMundosRequest(BaseModel):
    mundos: list[str]


class UpdateUserRequest(BaseModel):
    full_name: str | None = None
    email: EmailStr | None = None

    @field_validator("full_name")
    @classmethod
    def nombre_valido(cls, v: str | None) -> str | None:
        return None if v is None else nombre_de_cuenta(v)


# Lo que lee quien da de alta (o le cambia el mail a) una cuenta con un mail
# que ya tiene otra, también si cambian solo las mayúsculas (H-148).
_MAIL_CON_CUENTA = "Ese mail ya tiene una cuenta."


async def _mail_con_cuenta(db: AsyncSession, email: str, menos: int | None = None) -> bool:
    """Si ya hay una cuenta con ese mail, sin mirar mayúsculas (el login
    tampoco las mira: auth.cuenta_por_email). `menos`: la cuenta que se edita."""
    consulta = select(User.id).where(func.lower(User.email) == email.strip().lower())
    if menos is not None:
        consulta = consulta.where(User.id != menos)
    return (await db.execute(consulta.limit(1))).scalar_one_or_none() is not None


async def _guardar_sin_mail_repetido(db: AsyncSession) -> None:
    """Escribe en la base lo pendiente. Si dos altas con el mismo mail llegan
    a la vez, las dos pasan la pregunta de arriba y la segunda choca con el
    índice único de la base: antes era un «Internal server error» (H-148);
    ahora, el mismo 409 que si hubiera llegado después."""
    try:
        await db.flush()
    except IntegrityError as exc:
        await db.rollback()
        if "email" in str(getattr(exc, "orig", exc)).lower():
            raise HTTPException(status_code=409, detail=_MAIL_CON_CUENTA) from exc
        raise


def _seed_permissions_for_role(role: Role | None) -> list[str]:
    if role is None:
        return []
    perms = list(role.permissions or [])
    if role.view_only:
        perms = [p for p in perms if is_view_permission(p)]
    return perms


@router.get("/users")
async def list_users(
    _: User = Depends(_require_admin_panel),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).order_by(User.id))
    users = result.scalars().all()

    role_ids = {u.role_id for u in users if u.role_id}
    roles_map: dict[int, Role] = {}
    if role_ids:
        roles_result = await db.execute(select(Role).where(Role.id.in_(role_ids)))
        for r in roles_result.scalars().all():
            roles_map[r.id] = r

    # Una sola query agregada para todos los usuarios (no N+1) -- ix_audit_logs_user_id_action
    # (migración 0039) la cubre.
    login_stats_result = await db.execute(
        select(AuditLog.user_id, func.count(AuditLog.id), func.max(AuditLog.created_at))
        .where(AuditLog.action == "user.login")
        .group_by(AuditLog.user_id)
    )
    login_stats = {
        user_id: {"login_count": count, "last_login_at": last_login}
        for user_id, count, last_login in login_stats_result.all()
    }

    # Los logins de sucursal conviven en la misma tabla que las personas, pero
    # el panel los muestra en pestañas aparte: sin esto no hay forma de
    # distinguirlos, porque un login de sucursal es un User igual que los demás.
    sucursales: dict[int, list[str]] = {}
    tipo_sucursal: dict[int, str] = {}
    for user_id, nombre, tipo in (await db.execute(
        select(LocalAsignacion.user_id, LocalAsignacion.local_nombre, LocalAsignacion.tipo)
    )).all():
        sucursales.setdefault(user_id, []).append(nombre)
        tipo_sucursal[user_id] = tipo

    return [
        {
            "id":           u.id,
            "email":        u.email,
            "full_name":    u.full_name,
            "role_id":      u.role_id,
            "role_name":    roles_map[u.role_id].name if u.role_id and u.role_id in roles_map else None,
            "permissions":  u.permissions or [],
            "mundos":       mundos_de(u),
            "is_active":    u.is_active,
            "is_superuser": u.is_superuser,
            "es_externo":   bool(u.es_externo),
            "es_comercial": bool(getattr(u, "es_comercial", False)),
            "empresa":      u.empresa,
            "calendario_alcance": alcance.alcance_de(u),
            "clave_fija":   bool(getattr(u, "clave_fija", False)),
            "created_at":   u.created_at.isoformat() if u.created_at else None,
            "sucursales":   sorted(sucursales.get(u.id, [])),
            "sucursal_tipo": tipo_sucursal.get(u.id),
            "login_count":  login_stats.get(u.id, {}).get("login_count", 0),
            "last_login_at": (
                login_stats[u.id]["last_login_at"].isoformat()
                if u.id in login_stats and login_stats[u.id]["last_login_at"] else None
            ),
        }
        for u in users
    ]


@router.post("/users", status_code=201)
@limiter.limit("20/minute")
async def create_user(
    payload: CreateUserRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    if await _mail_con_cuenta(db, payload.email):
        raise HTTPException(status_code=409, detail=_MAIL_CON_CUENTA)

    if payload.clave_fija and not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Solo el superadmin puede crear una cuenta de agente")
    if payload.clave_fija and payload.es_externo:
        raise HTTPException(status_code=422, detail="Una cuenta externa no puede ser cuenta de agente")
    if payload.es_externo and payload.es_comercial:
        raise HTTPException(status_code=422, detail="Una cuenta es externa o de un comercial, no las dos cosas")
    if payload.es_externo:
        return await _crear_externo(payload, request, current_user, db)
    if payload.es_comercial:
        return await _crear_comercial(payload, request, current_user, db)

    role: Role | None = None
    if payload.role_id is not None:
        role = await db.get(Role, payload.role_id)
        if not role:
            raise HTTPException(status_code=404, detail="Rol no encontrado")
        if role.name == "Superadmin" and not current_user.is_superuser:
            raise HTTPException(status_code=403, detail="Solo el Super Admin puede asignar ese rol")
    # Igual que assign_role: nadie crea una cuenta con permisos que no tiene.
    # Sin esto, un gestor de usuarios se creaba una cuenta "títere" con el rol
    # Admin y entraba con más permisos que los propios (auditoría 15/11/2026).
    _ensure_can_grant(current_user, _seed_permissions_for_role(role))
    try:
        _validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    user = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role_id=payload.role_id,
        permissions=_seed_permissions_for_role(role),
        # Arranca en Tienda Inglesa (y en Redexpres, si el rol trae permisos de
        # Redexpres); los demás mundos se tildan después, uno por uno.
        mundos=mundos_iniciales(_seed_permissions_for_role(role)),
        is_superuser=False,
        calendario_alcance=_alcance_pedido(current_user, payload.calendario_alcance, es_externo=False),
        # La contraseña la eligió quien está creando la cuenta, no su dueño —
        # se lo obliga a poner una propia en el primer login. Salvo una cuenta
        # de agente (0092), que entra sola y nadie la cambiaría a mano.
        must_change_password=not payload.clave_fija,
        clave_fija=payload.clave_fija,
        password_changed_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await _guardar_sin_mail_repetido(db)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.create", resource="user", resource_id=str(user.id),
        details={"email": user.email, "role_id": user.role_id, "clave_fija": user.clave_fija}, ip_address=_client_ip(request),
    ))
    return {"id": user.id, "email": user.email, "full_name": user.full_name}


# Con lo que arranca la cuenta de un comercial (Ivan, 15/12/2026): «Mi
# competencia». Lo demás se le tilda después, como a cualquiera del equipo.
PERMISOS_DE_COMERCIAL = ("mi_competencia.view",)


async def _crear_comercial(
    payload: CreateUserRequest, request: Request, current_user: User, db: AsyncSession,
) -> dict:
    """La cuenta de un comercial: del equipo de Tienda, sin rol, con «Mi
    competencia» y sin ver el calendario (se le da después si hace falta).
    Tiene que elegir su contraseña al entrar la primera vez."""
    if payload.role_id is not None:
        raise HTTPException(status_code=422, detail="Una cuenta de comercial no lleva rol: arranca con Mi competencia")
    if payload.clave_fija:
        raise HTTPException(status_code=422, detail="Una cuenta de comercial no puede ser cuenta de agente")
    permisos = list(PERMISOS_DE_COMERCIAL)
    _ensure_can_grant(current_user, permisos)
    try:
        _validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    user = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role_id=None,
        permissions=permisos,
        mundos=mundos_iniciales(permisos),
        is_superuser=False,
        es_comercial=True,
        calendario_alcance=_alcance_pedido(current_user, payload.calendario_alcance or "nada", es_externo=False),
        must_change_password=True,
        password_changed_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await _guardar_sin_mail_repetido(db)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.create", resource="user", resource_id=str(user.id),
        details={"email": user.email, "comercial": True}, ip_address=_client_ip(request),
    ))
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "es_comercial": True}


async def _crear_externo(
    payload: CreateUserRequest, request: Request, current_user: User, db: AsyncSession,
) -> dict:
    """Una cuenta externa: sin rol, con solo ver el calendario (la vista
    limitada la ponen las rutas) y sin mundos propios: ve las tarjetas de su
    agencia de cualquier mundo (25/11/2026). Como cualquier cuenta nueva,
    tiene que elegir su contraseña al entrar la primera vez."""
    if payload.role_id is not None:
        raise HTTPException(
            status_code=422,
            detail="Una cuenta externa no lleva rol: solo ve el calendario de su mes y sus tareas",
        )
    # Si es una agencia que ya existe, con el nombre que ya tiene: «diseñadores »
    # es Diseñadores (19/11/2026).
    empresa = await agencias.como_ya_esta(db, payload.empresa)
    if not empresa:
        raise HTTPException(status_code=422, detail="Elegí de qué agencia es")
    permisos = sorted(externos.PERMISOS_DE_EXTERNOS)
    # Igual que con cualquier cuenta: nadie da lo que no tiene.
    _ensure_can_grant(current_user, permisos)
    # Sin mundos: su trabajo le llega de cualquiera (ver mundos.mundos_de).
    mundos: list[str] = []
    try:
        _validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    user = User(
        email=payload.email,
        full_name=payload.full_name,
        hashed_password=hash_password(payload.password),
        role_id=None,
        permissions=permisos,
        mundos=mundos,
        is_superuser=False,
        es_externo=True,
        empresa=empresa,
        calendario_alcance=_alcance_pedido(current_user, payload.calendario_alcance, es_externo=True),
        must_change_password=True,
        password_changed_at=datetime.now(timezone.utc),
    )
    db.add(user)
    await _guardar_sin_mail_repetido(db)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.create", resource="user", resource_id=str(user.id),
        details={"email": user.email, "externo": True, "empresa": empresa, "mundos": mundos},
        ip_address=_client_ip(request),
    ))
    return {"id": user.id, "email": user.email, "full_name": user.full_name, "es_externo": True, "empresa": empresa}


@router.patch("/users/{user_id}")
@limiter.limit("20/minute")
async def update_user(
    user_id: int,
    payload: UpdateUserRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    await _check_not_protected_admin(current_user, user, db)

    if payload.email is not None and payload.email != user.email:
        # Un login de sucursal no tiene mail: entra con el nombre del local.
        es_sucursal = (await db.execute(
            select(LocalAsignacion.id).where(LocalAsignacion.user_id == user.id).limit(1)
        )).scalar_one_or_none()
        if es_sucursal is not None:
            raise HTTPException(
                status_code=422,
                detail="Una sucursal entra con el nombre del local, no con un mail: ese usuario no se cambia desde acá",
            )
        if await _mail_con_cuenta(db, payload.email, menos=user.id):
            raise HTTPException(status_code=409, detail=_MAIL_CON_CUENTA)
        user.email = payload.email

    if payload.full_name is not None:
        user.full_name = payload.full_name

    db.add(user)
    await _guardar_sin_mail_repetido(db)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.update", resource="user", resource_id=str(user.id),
        details={"email": user.email, "full_name": user.full_name}, ip_address=_client_ip(request),
    ))
    return {"id": user.id, "email": user.email, "full_name": user.full_name}


@router.post("/users/{user_id}/reset-password")
@limiter.limit("20/minute")
async def reset_password(
    user_id: int,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    await _check_not_protected_admin(current_user, user, db)

    temp_pwd = _temp_password()
    now = datetime.now(timezone.utc)
    user.hashed_password = hash_password(temp_pwd)
    user.tokens_invalidated_at = now
    user.failed_login_attempts = 0
    user.locked_until = None
    # Los logins de sucursal (LocalAsignacion) quedan afuera de la política de
    # renovación — comparten contraseña a propósito y ya no pueden cambiarla
    # ellos mismos, así que "obligarlos" a hacerlo los dejaría trabados.
    is_sucursal = (await db.execute(
        select(LocalAsignacion).where(LocalAsignacion.user_id == user.id).limit(1)
    )).scalar_one_or_none() is not None
    if not is_sucursal:
        user.must_change_password = True
    user.password_changed_at = now
    db.add(user)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.reset_password", resource="user", resource_id=str(user.id),
        ip_address=_client_ip(request),
    ))
    return {"temp_password": temp_pwd, "message": "Contraseña reseteada — compartila de forma segura"}


@router.patch("/users/{user_id}/role")
@limiter.limit("20/minute")
async def assign_role(
    user_id: int,
    payload: AssignRoleRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    await _check_not_protected_admin(current_user, user, db)
    _ensure_not_self(current_user, user_id)
    if externos.es_externo(user) and payload.role_id is not None:
        # Un rol siembra permisos de gestión (Admin, Usuario...): a una cuenta
        # externa no. Para darle más, primero deja de ser externa.
        raise HTTPException(
            status_code=422,
            detail="Una cuenta externa no lleva rol: solo ve el calendario de su mes y sus tareas",
        )
    if externos.es_externo(user):
        # "Sin rol" a una externa: ya no tiene. No se le tocan los permisos
        # (sembrar los de "ningún rol" le sacaría ver el calendario).
        return {"ok": True}

    role: Role | None = None
    if payload.role_id is not None:
        role = await db.get(Role, payload.role_id)
        if not role:
            raise HTTPException(status_code=404, detail="Rol no encontrado")
        if role.name == "Superadmin" and not current_user.is_superuser:
            raise HTTPException(status_code=403, detail="Solo el Super Admin puede asignar ese rol")
        _ensure_can_grant(current_user, _seed_permissions_for_role(role))
    # Nadie se deja afuera a sí mismo (H-011): el Super Admin que se ponía
    # otro rol (o ninguno) perdía de una el panel y lo que solo él puede. La
    # pantalla no le ofrece el selector en su fila; acá se frena igual.
    if user.id == current_user.id and current_user.is_superuser and (role is None or role.name != "Superadmin"):
        raise HTTPException(status_code=403, detail="No podés sacarte a vos mismo el rol de Super Admin")
    # Sync is_superuser with Superadmin role
    user.is_superuser = role is not None and role.name == "Superadmin"

    role_id_anterior = user.role_id
    user.role_id = payload.role_id
    # Asignar un rol siembra el combo de permisos de ese rol — se puede
    # afinar después por usuario vía /users/{id}/permissions.
    user.permissions = _seed_permissions_for_role(role)
    db.add(user)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.update_role", resource="user", resource_id=str(user.id),
        details={"role_id_antes": role_id_anterior, "role_id_despues": payload.role_id}, ip_address=_client_ip(request),
    ))
    return {"ok": True}


@router.patch("/users/{user_id}/permissions")
@limiter.limit("20/minute")
async def update_permissions(
    user_id: int,
    payload: UpdatePermissionsRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    await _check_not_protected_admin(current_user, user, db)
    _ensure_not_self(current_user, user_id)

    unknown = [p for p in payload.permissions if p not in ALL_PERMISSIONS]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Permisos desconocidos: {unknown}")
    _ensure_externo_puede_tener(user, payload.permissions)
    _ensure_can_grant(current_user, payload.permissions)

    if user.role_id is not None:
        role = await db.get(Role, user.role_id)
        if role and role.view_only:
            no_view = [p for p in payload.permissions if not is_view_permission(p)]
            if no_view:
                raise HTTPException(
                    status_code=422,
                    detail=f"Este usuario tiene un rol de solo lectura — no se le pueden dar estos permisos: {no_view}",
                )

    permisos_antes = user.permissions or []
    user.permissions = payload.permissions
    db.add(user)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.update_permissions", resource="user", resource_id=str(user.id),
        details={"permissions_antes": permisos_antes, "permissions_despues": payload.permissions}, ip_address=_client_ip(request),
    ))
    return {"permissions": user.permissions}


@router.patch("/users/{user_id}/comercial")
@limiter.limit("20/minute")
async def update_comercial(
    user_id: int,
    payload: UpdateComercialRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    """Marcar (o desmarcar) una cuenta del equipo como de un comercial. Al
    marcarla se le suma «Mi competencia» (no se le saca nada); desmarcarla no
    le saca nada: los permisos se sacan uno por uno. No a una cuenta externa,
    ni a uno mismo, ni a un admin protegido."""
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    await _check_not_protected_admin(current_user, user, db)
    _ensure_not_self(current_user, user_id)
    antes = {"es_comercial": bool(getattr(user, "es_comercial", False)), "permissions": list(user.permissions or [])}
    if payload.es_comercial:
        if user.es_externo:
            raise HTTPException(status_code=422, detail="Una cuenta externa no puede ser de un comercial")
        nuevos = [p for p in PERMISOS_DE_COMERCIAL if p not in (user.permissions or [])]
        _ensure_can_grant(current_user, nuevos)
        user.permissions = list(user.permissions or []) + nuevos
    user.es_comercial = payload.es_comercial
    db.add(user)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.update_comercial", resource="user", resource_id=str(user.id),
        details={"antes": antes, "despues": {"es_comercial": user.es_comercial,
                                             "permissions": list(user.permissions or [])}},
        ip_address=_client_ip(request),
    ))
    await db.commit()
    return {"id": user.id, "es_comercial": user.es_comercial, "permissions": list(user.permissions or [])}


@router.patch("/users/{user_id}/externo")
@limiter.limit("20/minute")
async def update_externo(
    user_id: int,
    payload: UpdateExternoRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    """Marcar (o desmarcar) una cuenta como externa, o cambiarle la empresa.

    Al pasar a externa pierde el rol y todo permiso que no sea de los suyos
    (queda viendo el calendario, con la vista limitada): es la forma de que
    alguien que pasó a trabajar desde la agencia no siga viendo lo interno.
    No aplica a uno mismo, a un admin protegido ni a un login de sucursal.
    Desmarcarla no le da nada: los permisos se dan después, uno por uno."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    await _check_not_protected_admin(current_user, user, db)
    _ensure_not_self(current_user, user_id)

    antes = {"es_externo": bool(user.es_externo), "empresa": user.empresa, "permissions": list(user.permissions or [])}
    ya_era_externa = bool(user.es_externo)
    tarjetas_pasadas = 0
    plantillas_pasadas = 0
    if payload.es_externo:
        # Como ya está escrita si es una agencia que existe (19/11/2026). Sin
        # contar esta misma cuenta: si es la única de su agencia, se le puede
        # corregir cómo se escribe.
        empresa = await agencias.como_ya_esta(db, payload.empresa, menos=user.id)
        if not empresa:
            raise HTTPException(status_code=422, detail="Elegí de qué agencia es")
        if user.is_superuser:
            raise HTTPException(status_code=422, detail="El superadmin no puede ser una cuenta externa")
        es_sucursal = (await db.execute(
            select(LocalAsignacion.id).where(LocalAsignacion.user_id == user.id).limit(1)
        )).scalar_one_or_none()
        if es_sucursal is not None:
            raise HTTPException(status_code=422, detail="Un login de sucursal no puede ser una cuenta externa")
        # Era la única cuenta de su agencia y se la pasa a otra: lo de la
        # vieja (sus tarjetas y plantillas) pasa a la nueva solo si se pidió
        # (`pasar_tarjetas`, 21/11/2026). Antes pasaba solo, tomándolo como
        # una corrección del nombre («Publisis» -> «Publicis»): con «Estudio
        # Sur» -> Publicis elegida por error en la lista, Publicis se llevaba
        # todo lo de Estudio Sur y el panel avisaba después (revisión del
        # 19/11/2026). Ahora el panel pregunta antes de guardar.
        vieja = await _agencia_que_queda_sola(db, user, empresa)
        if vieja and payload.pasar_tarjetas:
            tarjetas_pasadas = (await db.execute(
                update(CalendarioTarea)
                .where(
                    CalendarioTarea.para == "agencia",
                    externos.empresa_en_sql(CalendarioTarea.agencia) == externos.clave_de_empresa(vieja),
                )
                .values(agencia=empresa)
                .execution_options(synchronize_session=False)
            )).rowcount or 0
            plantillas_pasadas = await _pasar_plantillas_de_agencia(db, vieja, empresa)
        user.es_externo = True
        user.es_comercial = False   # una cosa o la otra (la base no deja las dos)
        user.empresa = empresa
        user.role_id = None
        if not ya_era_externa:
            # Una cuenta externa arranca sin ver el calendario (0070): si
            # después tiene que verlo, se le da a ella puntualmente. A una
            # que ya era externa no se le toca lo que ya le habilitaron:
            # corregirle la empresa le cerraba el calendario sin aviso.
            user.calendario_alcance = alcance.POR_DEFECTO_EXTERNO
        user.permissions = [p for p in (user.permissions or []) if p in externos.PERMISOS_DE_EXTERNOS]
    else:
        user.es_externo = False
        user.empresa = None
    db.add(user)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.update_externo", resource="user", resource_id=str(user.id),
        details={"antes": antes, "es_externo": user.es_externo, "empresa": user.empresa,
                 "permissions": list(user.permissions or []), "pasar_tarjetas": payload.pasar_tarjetas,
                 "tarjetas_pasadas": tarjetas_pasadas, "plantillas_pasadas": plantillas_pasadas},
        ip_address=_client_ip(request),
    ))
    return {
        "es_externo": user.es_externo, "empresa": user.empresa, "permissions": user.permissions or [],
        # Cuántas tarjetas y plantillas pasaron a la agencia nueva (0 si no
        # se pidió, o si no había nada que pasar): el panel lo avisa.
        "tarjetas_pasadas": tarjetas_pasadas, "plantillas_pasadas": plantillas_pasadas,
    }


@router.get("/users/{user_id}/pase-de-agencia")
async def pase_de_agencia(
    user_id: int,
    empresa: str = Query(..., max_length=120),
    _: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    """Qué se llevaría la cuenta si se la pasa a la agencia `empresa`, para
    que el panel pregunte ANTES de guardar (21/11/2026): «Fer es la única
    cuenta de «Estudio Sur», que tiene 3 tarjetas y 1 plantilla. ¿Pasarlas
    también a «Publicis»?». Contesta {de, a, tarjetas, plantillas}: `a`
    escrita como la guardaría update_externo; tarjetas y plantillas en 0 si
    no hay nada que preguntar (quedan otras cuentas en la vieja, la vieja es
    uno de los tres tableros, es la misma agencia escrita de otra forma, o
    la cuenta no era externa). No cambia nada."""
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    nueva = await agencias.como_ya_esta(db, empresa, menos=user.id)
    vieja = await _agencia_que_queda_sola(db, user, nueva) if nueva else None
    tarjetas, plantillas = await _lo_de_la_agencia(db, vieja) if vieja else (0, 0)
    return {"de": user.empresa, "a": nueva, "tarjetas": tarjetas, "plantillas": plantillas}


async def _agencia_que_queda_sola(db: AsyncSession, user: User, empresa: str) -> str | None:
    """Si pasar a `user` (que ya es externa) a la agencia `empresa` deja sin
    cuentas a la suya, que no es un tablero: el nombre de esa agencia (como
    lo tiene la cuenta). Es cuando sus tarjetas y plantillas se pueden pasar
    a la nueva (si se pide): las tarjetas son de la AGENCIA, por nombre, y sin
    ninguna cuenta nadie las vería ni las podría entregar.

    None si no: si quedan otras cuentas con el nombre viejo, lo de la agencia
    sigue siendo de ellas (esta cuenta es la que cambió). Si la vieja es uno
    de los tres tableros (Publicis, Another Monday, Diseñadores: agencias
    externas), no es un nombre mal escrito y lo de ese tablero se queda ahí,
    aunque se quede sin cuentas (revisión del 19/11/2026: pasar a la única
    cuenta de Diseñadores a Publicis se llevaba todo lo de Diseñadores)."""
    vieja = externos.limpiar_empresa(user.empresa)
    if (not user.es_externo or not vieja or externos.misma_empresa(vieja, empresa)
            or tablero_de(vieja)):
        return None
    quedan = (await db.execute(
        select(func.count()).select_from(User).where(
            User.id != user.id, User.es_externo.is_(True),
            externos.empresa_en_sql(User.empresa) == externos.clave_de_empresa(vieja),
        )
    )).scalar_one()
    return None if quedan else vieja


async def _lo_de_la_agencia(db: AsyncSession, empresa: str) -> tuple[int, int]:
    """Cuántas tarjetas (tareas para la agencia) y cuántas plantillas nombran
    a la agencia `empresa`: lo que se pasaría con `pasar_tarjetas`."""
    from app.models.calendario import CalendarioPlantilla

    tarjetas = (await db.execute(
        select(func.count()).select_from(CalendarioTarea).where(
            CalendarioTarea.para == "agencia",
            externos.empresa_en_sql(CalendarioTarea.agencia) == externos.clave_de_empresa(empresa),
        )
    )).scalar_one()
    plantillas = sum(
        1 for tareas in (await db.execute(select(CalendarioPlantilla.tareas))).scalars()
        if any(_nombra_a_la_agencia(t, empresa) for t in (tareas or []))
    )
    return tarjetas, plantillas


def _nombra_a_la_agencia(tarea: dict, empresa: str) -> bool:
    """Si una tarea de plantilla es para la agencia `empresa`."""
    return tarea.get("para") == "agencia" and externos.misma_empresa(tarea.get("agencia"), empresa)


@router.get("/mundos")
async def list_mundos(_: User = Depends(_require_admin_panel)):
    """El catálogo de mundos, para tildarlos por usuario."""
    return [{"key": clave, "nombre": nombre} for clave, nombre in MUNDOS.items()]


@router.get("/agencias")
async def list_agencias(
    menos: int | None = None,
    _: User = Depends(_require_admin_panel),
    db: AsyncSession = Depends(get_db),
):
    """Las agencias que ya existen, para elegir la de una cuenta externa
    (19/11/2026, Ivan: "¿no debería ser una selección?"): los tres tableros
    (Publicis, Another Monday, Diseñadores) y las empresas de las cuentas
    externas, cada una una sola vez. Una nueva se agrega escribiéndola en el
    panel, que solo usa quien administra.

    `menos`: la cuenta que se está editando, que no cuenta, como al guardarla
    (update_externo usa como_ya_esta con menos=<id>). Si es la única de una
    agencia que no es un tablero, esa agencia no viene: al corregirle cómo se
    escribe, el panel decía «Ya existe: se guarda como…» con el nombre viejo,
    y el servidor guardaba el nuevo (revisión del 19/11/2026)."""
    return await agencias.existentes(db, menos=menos)


async def _pasar_plantillas_de_agencia(db: AsyncSession, vieja: str, nueva: str) -> int:
    """Al corregirle el nombre a una agencia ("Publisis" -> "Publicis"), las
    plantillas que la nombran pasan al nombre nuevo, como sus tarjetas. Si
    no, cada vez que se aplicaba la plantilla nacía una tarjeta para el
    nombre viejo, que la agencia no veía ni le avisaba (revisión del
    16/11/2026). Desde el 21/11/2026, solo si se pidió (`pasar_tarjetas`).
    Devuelve cuántas plantillas cambió.

    Las tareas de una plantilla son una lista en JSONB: se asigna una lista
    nueva (si no, SQLAlchemy no ve el cambio y no lo guarda)."""
    from app.api.routes.calendario import _nueva_revision
    from app.models.calendario import CalendarioPlantilla

    mundos: set[str] = set()
    n = 0
    for p in (await db.execute(select(CalendarioPlantilla).with_for_update())).scalars():
        tareas = [dict(t) for t in (p.tareas or [])]
        cambio = False
        for t in tareas:
            if _nombra_a_la_agencia(t, vieja):
                t["agencia"] = nueva
                cambio = True
        if cambio:
            p.tareas = tareas
            mundos.add(p.mundo)
            n += 1
    # Quien tiene el calendario abierto ve la plantilla con el nombre nuevo.
    for mundo in sorted(mundos):
        await _nueva_revision(db, mundo)
    return n


def _alcance_pedido(quien_da: User, pedido: str | None, *, es_externo: bool) -> str:
    """El alcance con el que se crea (o al que se cambia) una cuenta: el
    pedido, o el de su tipo si no se pidió ninguno. Nadie da más calendario
    del que ve: como con los permisos y los mundos.

    Sin pedido, la cuenta nace con lo menos entre el de su tipo y lo que ve
    quien la crea: el panel no manda el alcance al crear una cuenta del
    equipo, y un Admin con el calendario limitado recibía «No podés dar más
    calendario del que ves vos» y no podía crear ninguna (revisión del
    16/11/2026). El 403 queda para un alcance pedido a propósito."""
    valor = pedido or alcance.por_defecto(es_externo)
    if valor not in alcance.ALCANCES:
        raise HTTPException(status_code=422, detail="Ese alcance del calendario no existe")
    if not pedido and not quien_da.is_superuser:
        valor = min(valor, alcance.alcance_de(quien_da), key=alcance.ALCANCES.index)
    if not quien_da.is_superuser and alcance.ALCANCES.index(valor) > alcance.ALCANCES.index(alcance.alcance_de(quien_da)):
        raise HTTPException(status_code=403, detail="No podés dar más calendario del que ves vos")
    return valor


@router.patch("/users/{user_id}/alcance")
@limiter.limit("20/minute")
async def update_alcance(
    user_id: int,
    payload: UpdateAlcanceRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    """Hasta dónde ve el calendario una persona (0070): No lo ve / 1 mes /
    2 meses / 12 meses / Todo. Pedido de Ivan (16/11/2026): el calendario lo
    ve mucha gente y lo quiere empezar a cerrar; y a la agencia, darle de a
    poco (al dueño, por ejemplo). El tablero de tarjetas lo ve siempre: es su
    trabajo. Uno no se lo cambia a sí mismo."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    _ensure_not_self(current_user, user_id)
    await _check_not_protected_admin(current_user, user, db)
    antes = alcance.alcance_de(user)
    user.calendario_alcance = _alcance_pedido(current_user, payload.calendario_alcance, es_externo=bool(user.es_externo))
    db.add(user)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.update_alcance", resource="user", resource_id=str(user.id),
        details={"antes": antes, "despues": user.calendario_alcance}, ip_address=_client_ip(request),
    ))
    return {"calendario_alcance": user.calendario_alcance}


@router.patch("/users/{user_id}/clave-fija")
@limiter.limit("20/minute")
async def update_clave_fija(
    user_id: int,
    payload: UpdateClaveFijaRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    """Poner o sacar «Cuenta automática» (0092) a una cuenta ya creada (H-147).

    Una persona dada de alta como automática por un toque de más quedaba así
    para siempre: nunca se le pedía cambiar la contraseña, ni a los 60 días, y
    el panel no tenía cómo sacarlo. Como al crearla: solo el superadmin, y
    nunca para una externa, un login de sucursal ni un superadmin. Al sacarla,
    la próxima vez que entre se le pide una contraseña propia."""
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Solo el superadmin puede cambiar si una cuenta es automática")
    _ensure_not_self(current_user, user_id)
    user = (await db.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    # El superadmin es siempre una persona (y así queda afuera uno mismo).
    if user.is_superuser:
        raise HTTPException(status_code=422, detail="El superadmin no puede ser una cuenta automática")
    if user.es_externo:
        raise HTTPException(status_code=422, detail="Una cuenta externa no puede ser automática")
    # La sucursal ya entra sin cambiar la contraseña (ver reset_password).
    es_sucursal = (await db.execute(
        select(LocalAsignacion.id).where(LocalAsignacion.user_id == user.id).limit(1)
    )).scalar_one_or_none()
    if es_sucursal is not None:
        raise HTTPException(status_code=422, detail="Un login de sucursal no puede ser una cuenta automática")
    antes = bool(user.clave_fija)
    user.clave_fija = payload.clave_fija
    user.must_change_password = not payload.clave_fija
    db.add(user)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.clave_fija", resource="user", resource_id=str(user.id),
        details={"antes": antes, "despues": user.clave_fija}, ip_address=_client_ip(request),
    ))
    return {"id": user.id, "clave_fija": user.clave_fija}


@router.patch("/users/{user_id}/mundos")
@limiter.limit("20/minute")
async def update_mundos(
    user_id: int,
    payload: UpdateMundosRequest,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    """A qué mundos entra una persona. A diferencia de los permisos, uno se
    los puede cambiar a sí mismo, pero igual que con los permisos nadie da
    acceso a un mundo al que él mismo no entra: el mundo es lo único que
    separa los datos de un negocio de los de otro. Tiene que quedar al menos
    uno: sin mundo no se puede entrar a la plataforma (para eso se desactiva
    la cuenta).

    Una cuenta externa (la agencia) no tiene mundos: ve las tarjetas de su
    agencia de cualquier mundo (25/11/2026)."""
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    if user.id != current_user.id:
        await _check_not_protected_admin(current_user, user, db)
    if user.es_externo:
        raise HTTPException(
            status_code=422,
            detail="Una cuenta de agencia no elige mundos: ve en su tablero lo que le piden de cualquier mundo.",
        )

    desconocidos = [m for m in payload.mundos if m not in MUNDOS]
    if desconocidos:
        raise HTTPException(status_code=422, detail=f"Mundos desconocidos: {desconocidos}")
    if not payload.mundos:
        raise HTTPException(
            status_code=422,
            detail="Tiene que quedar al menos un mundo. Para sacarle el acceso a alguien, desactivá su cuenta.",
        )

    antes = list(user.mundos or [])
    ajenos = mundos_que_no_puede_dar(current_user, antes, payload.mundos)
    if ajenos:
        raise HTTPException(
            status_code=403,
            detail="No podés dar acceso a un mundo al que vos no entrás: " + ", ".join(MUNDOS[m] for m in ajenos),
        )
    user.mundos = [m for m in MUNDOS if m in set(payload.mundos)]
    db.add(user)
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.update_mundos", resource="user", resource_id=str(user.id),
        details={"mundos_antes": antes, "mundos_despues": user.mundos}, ip_address=_client_ip(request),
    ))
    return {"mundos": user.mundos}


@router.patch("/users/{user_id}/activate")
@limiter.limit("20/minute")
async def toggle_active(
    user_id: int,
    payload: dict,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    activar = bool(payload.get("is_active", True))
    # Nadie se deja afuera a sí mismo (H-049, 18/12/2026): la pantalla no
    # ofrece el botón en la fila propia, y acá se frena igual (antes que la
    # regla entre administradores, para que el mensaje diga lo que pasa).
    if not activar and user.id == current_user.id:
        raise HTTPException(status_code=403, detail="No podés desactivar tu propia cuenta")
    await _check_not_protected_admin(current_user, user, db)

    user.is_active = activar
    db.add(user)
    db.add(AuditLog(
        user_id=current_user.id,
        action="admin.user.activate" if user.is_active else "admin.user.deactivate",
        resource="user", resource_id=str(user.id), ip_address=_client_ip(request),
    ))
    return {"is_active": user.is_active}


def aprueba_en_curso(aprobadores_por_entrega: list[list], user_id: int) -> int:
    """En cuántas entregas sin terminar está esta persona en la cadena de
    aprobación. Pura."""
    return sum(1 for cadena in aprobadores_por_entrega if user_id in _ids_de(cadena))


def _ids_de(valores) -> set[int]:
    out: set[int] = set()
    for v in valores or []:
        try:
            out.add(int(v))
        except (TypeError, ValueError):
            continue
    return out


async def _cadenas_en_curso(db: AsyncSession) -> list[list]:
    """Las cadenas de aprobación de las entregas sin terminar."""
    from app.models.entregas import CalendarioEntrega
    return list((await db.execute(
        select(CalendarioEntrega.aprobadores).where(
            CalendarioEntrega.momento != "aprobada", CalendarioEntrega.archivada_at.is_(None),
        )
    )).scalars().all())


async def _por_que_no_se_elimina(
    db: AsyncSession, current_user: User, user: User, cadenas: list[list],
) -> tuple[int, str] | None:
    """(código, motivo) si esta cuenta no se puede eliminar; None si se puede."""
    if user.id == current_user.id:
        return 403, "No podés eliminar tu propia cuenta"
    if user.is_superuser:
        return 403, "Una cuenta de Super Admin no se elimina desde acá"
    try:
        await _check_not_protected_admin(current_user, user, db)
    except HTTPException as exc:
        return exc.status_code, str(exc.detail)
    n = aprueba_en_curso(cadenas, user.id)
    if n:
        return 409, (
            f"{user.full_name or 'Esta persona'} aprueba {n} "
            f"{'entrega' if n == 1 else 'entregas'} en curso: si se elimina, "
            f"{'quedaría trabada' if n == 1 else 'quedarían trabadas'}. Cambiá quién aprueba "
            "o, si solo querés que no entre más, desactivala."
        )
    return None


async def _eliminar(db: AsyncSession, current_user: User, user: User, ip: str | None) -> None:
    """Borra la cuenta (sin commit): la saca de los avisos, deja el registro en
    la auditoría y borra la fila."""
    from app.models.calendario import CalendarioAviso
    for aviso in (await db.execute(
        select(CalendarioAviso).where(CalendarioAviso.destinatarios.contains([user.id]))
    )).scalars().all():
        quedan = [u for u in (aviso.destinatarios or []) if _ids_de([u]) != {user.id}]
        if not quedan and not aviso.control:
            await db.delete(aviso)
        else:
            aviso.destinatarios = quedan
    db.add(AuditLog(
        user_id=current_user.id, action="admin.user.delete", resource="user", resource_id=str(user.id),
        details={"email": user.email, "nombre": user.full_name, "empresa": user.empresa},
        ip_address=ip,
    ))
    # Un DELETE directo: lo que cuelga lo resuelve la base (CASCADE o SET
    # NULL). Con db.delete(user) el ORM intentaría vaciar él las relaciones.
    await db.execute(delete(User).where(User.id == user.id))


@router.delete("/users/{user_id}", status_code=204)
@limiter.limit("20/minute")
async def eliminar_usuario(
    user_id: int,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    """Eliminar una cuenta (Ivan, 20/11/2026: "necesito que podamos eliminar
    un usuario creado"). No se puede deshacer.

    - Lo suyo se va con la cuenta: sus avisos de la campanita, su agenda, sus
      listas de precios, sus locales asignados. Lo que hizo queda (tareas,
      entregas, comentarios, el historial), sin su nombre: la base ya lo
      resuelve así (las claves que apuntan a `users` son CASCADE o SET NULL).
    - Se la saca de los avisos del calendario que la tenían como destinataria;
      un aviso que se queda sin nadie se borra (no le llegaría a nadie).
    - No se puede si está en la cadena de aprobación de una entrega sin
      terminar: esa entrega quedaría esperando a alguien que no existe.
    - Ni a uno mismo ni a un Super Admin, y las mismas protecciones que para
      editar (un Admin no borra a otro Admin)."""
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")
    no = await _por_que_no_se_elimina(db, current_user, user, await _cadenas_en_curso(db))
    if no:
        raise HTTPException(status_code=no[0], detail=no[1])
    await _eliminar(db, current_user, user, _client_ip(request))
    await db.commit()


class EliminarVarios(BaseModel):
    ids: list[int] = Field(..., min_length=1, max_length=500)


@router.post("/users/eliminar")
@limiter.limit("10/minute")
async def eliminar_usuarios(
    payload: EliminarVarios,
    request: Request,
    current_user: User = Depends(_require_user_management),
    db: AsyncSession = Depends(get_db),
):
    """Eliminar varias cuentas de una vez (Ivan, 20/11/2026: "seleccionar y
    seleccionar todo en usuarios, para poder agarrar a más de uno y volarlos").
    Cada una con las mismas reglas que de a una (`eliminar_usuario`). Las que
    no se pueden quedan, con su motivo; las demás se eliminan igual."""
    cadenas = await _cadenas_en_curso(db)
    ip = _client_ip(request)
    eliminados: list[int] = []
    no: list[dict] = []
    for user_id in dict.fromkeys(payload.ids):
        user = await db.get(User, user_id)
        if user is None:
            continue  # ya no estaba: lo que se pedía, ya pasó
        motivo = await _por_que_no_se_elimina(db, current_user, user, cadenas)
        if motivo:
            no.append({"id": user_id, "nombre": user.full_name or user.email, "motivo": motivo[1]})
            continue
        await _eliminar(db, current_user, user, ip)
        eliminados.append(user_id)
    await db.commit()
    return {"eliminados": eliminados, "noSePudieron": no}


@router.get("/users/{user_id}/stats")
async def user_stats(
    user_id: int,
    _: User = Depends(_require_admin_panel),
    db: AsyncSession = Depends(get_db),
):
    """Resumen compacto de actividad de un usuario -- alimenta el header del
    modal de actividad en el frontend. El historial completo (línea por
    línea) se pide aparte a /audit-log y /ai-usage/summary, ambos ya
    filtrables por user_id."""
    user = await db.get(User, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    login_count, last_login_at = (await db.execute(
        select(func.count(AuditLog.id), func.max(AuditLog.created_at))
        .where(AuditLog.user_id == user_id, AuditLog.action == "user.login")
    )).one()

    last_login_ip = (await db.execute(
        select(AuditLog.ip_address)
        .where(AuditLog.user_id == user_id, AuditLog.action == "user.login")
        .order_by(desc(AuditLog.created_at)).limit(1)
    )).scalar_one_or_none()

    cenefas_generated_count = (await db.execute(
        select(func.count(CenefaJob.id)).where(CenefaJob.created_by == user_id)
    )).scalar_one()

    thirty_days_ago = date.today() - timedelta(days=30)
    ai_cost_last_30d = (await db.execute(
        select(func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0))
        .where(AIUsageLog.user_id == user_id, func.date(AIUsageLog.created_at) >= thirty_days_ago)
    )).scalar_one()

    return {
        "login_count": login_count,
        "last_login_at": last_login_at.isoformat() if last_login_at else None,
        "last_login_ip": last_login_ip,
        "cenefas_generated_count": cenefas_generated_count,
        "ai_cost_last_30d_usd": float(ai_cost_last_30d),
        "account_created_at": user.created_at.isoformat() if user.created_at else None,
    }


# ---------------------------------------------------------------------------
# Auditoría
# ---------------------------------------------------------------------------

# Lo que dice la pantalla si lo viejo está en el Drive y el Drive no contestó (app/services/historia.py): va en un
# encabezado porque la respuesta es una lista. URL-encoded (el texto tiene tildes); main.py lo deja leer a la web.
ENCABEZADO_HISTORIA = "X-Historia-Aviso"


@router.get("/audit-log")
async def list_audit_log(
    response: Response,
    limit: int = 50,
    offset: int = 0,
    user_id: int | None = None,
    _: User = Depends(_require_admin_panel),
    db: AsyncSession = Depends(get_db),
):
    """De la base; al pasar de página más allá de lo que hay en la base, sigue con lo que se fue al Drive (más de
    180 días, historia.py) en el mismo orden."""
    limit = max(1, min(limit, 200))
    offset = max(0, offset)
    entries, aviso = await historia_lectores.auditoria(db, limit, offset, user_id)
    if aviso:
        response.headers[ENCABEZADO_HISTORIA] = quote(aviso)

    user_ids = {e["user_id"] for e in entries if e["user_id"]}
    users_map: dict[int, User] = {}
    if user_ids:
        users_result = await db.execute(select(User).where(User.id.in_(user_ids)))
        for u in users_result.scalars().all():
            users_map[u.id] = u

    return [
        {
            "id": e["id"],
            "user_id": e["user_id"],
            "user_email": users_map[e["user_id"]].email if e["user_id"] and e["user_id"] in users_map else None,
            "action": e["action"],
            "resource": e["resource"],
            "resource_id": e["resource_id"],
            "details": e["details"],
            "ip_address": e["ip_address"],
            "created_at": e["created_at"].isoformat() if e["created_at"] else None,
        }
        for e in entries
    ]


# ---------------------------------------------------------------------------
# Uso/costo de IA
# ---------------------------------------------------------------------------

# Las filas que no guardan tokens en la entrada: la voz y el oído que tuvo
# Clara hasta el 14/12/2026 (Azure: caracteres y segundos de audio) y las
# búsquedas web del Escuadrón (cuántas). Su
# costo sí suma; en «Tokens de entrada» no van (revisión del 03/12/2026: hasta
# 20.000 caracteres de voz por persona por día contaban como tokens).
_NO_SON_TOKENS = or_(AIUsageLog.provider == "azure", AIUsageLog.model == "web_search")

@router.get("/ai-usage/summary")
async def ai_usage_summary(
    date_from: date | None = None,
    date_to: date | None = None,
    user_id: int | None = None,
    _: User = Depends(_require_admin_panel),
    db: AsyncSession = Depends(get_db),
):
    date_to = date_to or date.today()
    date_from = date_from or (date_to - timedelta(days=30))
    day_col = func.date(AIUsageLog.created_at)
    filters = (day_col >= date_from, day_col <= date_to)
    if user_id is not None:
        # by_user de por sí da como mucho una fila (la de este usuario) cuando
        # se filtra acá -- no hace falta ninguna rama especial, el resto de
        # las subqueries (totales, by_provider, by_feature, daily) ya comparten
        # este mismo tuple `filters`.
        filters = (*filters, AIUsageLog.user_id == user_id)

    total_cost, total_input, total_output = (await db.execute(
        select(
            func.coalesce(func.sum(AIUsageLog.estimated_cost_usd), 0),
            func.coalesce(func.sum(case((_NO_SON_TOKENS, 0), else_=AIUsageLog.input_tokens)), 0),
            func.coalesce(func.sum(case((_NO_SON_TOKENS, 0), else_=AIUsageLog.output_tokens)), 0),
        ).where(*filters)
    )).one()

    by_provider = [
        {"provider": provider, "cost_usd": float(cost)}
        for provider, cost in (await db.execute(
            select(AIUsageLog.provider, func.sum(AIUsageLog.estimated_cost_usd))
            .where(*filters).group_by(AIUsageLog.provider)
        )).all()
    ]

    by_feature = [
        {"feature": feature, "cost_usd": float(cost)}
        for feature, cost in (await db.execute(
            select(AIUsageLog.feature, func.sum(AIUsageLog.estimated_cost_usd))
            .where(*filters).group_by(AIUsageLog.feature)
        )).all()
    ]

    # Todas las personas (son pocas): los 10 que más gastaron se eligen al final, con lo del Drive sumado.
    user_rows = (await db.execute(
        select(AIUsageLog.user_id, func.sum(AIUsageLog.estimated_cost_usd))
        .where(*filters).group_by(AIUsageLog.user_id)
        .order_by(desc(func.sum(AIUsageLog.estimated_cost_usd)))
    )).all()
    user_ids = {uid for uid, _ in user_rows if uid is not None}
    users_map: dict[int, User] = {}
    if user_ids:
        users_result = await db.execute(select(User).where(User.id.in_(user_ids)))
        for u in users_result.scalars().all():
            users_map[u.id] = u
    by_user = [
        {"user_id": uid, "user_email": users_map[uid].email if uid in users_map else None, "cost_usd": float(cost)}
        for uid, cost in user_rows
    ]

    daily = [
        {"date": str(d), "cost_usd": float(cost)}
        for d, cost in (await db.execute(
            select(day_col, func.sum(AIUsageLog.estimated_cost_usd))
            .where(*filters).group_by(day_col).order_by(day_col)
        )).all()
    ]

    # Un período que empieza antes de los 100 días suma lo que se fue al Drive (historia.py).
    del_drive, aviso = await historia_lectores.uso_del_drive(db, date_from, date_to, user_id)
    resumen = historia_lectores.mezclar_uso({
        "date_from": str(date_from),
        "date_to": str(date_to),
        "total_cost_usd": float(total_cost),
        "total_input_tokens": int(total_input),
        "total_output_tokens": int(total_output),
        "by_provider": by_provider,
        "by_feature": by_feature,
        "by_user": by_user,
        "daily": daily,
    }, del_drive)
    if del_drive and del_drive["persona"]:
        faltan = {u["user_id"] for u in resumen["by_user"] if u["user_id"] is not None and u["user_id"] not in users_map}
        if faltan:
            for u in (await db.execute(select(User).where(User.id.in_(faltan)))).scalars().all():
                users_map[u.id] = u
        for u in resumen["by_user"]:
            u["user_email"] = users_map[u["user_id"]].email if u["user_id"] in users_map else None
    # Si lo viejo está en el Drive y el Drive no contestó (si no, null).
    resumen["aviso_historia"] = aviso
    return resumen


# ---------------------------------------------------------------------------
# El espacio de la base
# ---------------------------------------------------------------------------

@router.get("/espacio")
async def espacio_de_la_base(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Cuánto ocupa la base y qué la llena. 26/11/2026: la carga de Clientes
    VIP rebotó con «La base está casi llena» y hacía falta saber qué ocupa el
    lugar antes de decidir qué hacer. Solo el superadmin, y solo lee el
    catálogo de Postgres (tamaños y conteos), nunca los datos.

    `muertas` son filas borradas o reemplazadas que todavía ocupan lugar hasta
    que Postgres las limpia: si son muchas, el tamaño engaña."""
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Solo el superadmin ve el espacio de la base")
    total = await tamano_de_la_base(db)
    filas = (await db.execute(text(
        "SELECT c.relname AS tabla, pg_total_relation_size(c.oid) AS bytes,"
        " COALESCE(s.n_live_tup, 0) AS vivas, COALESCE(s.n_dead_tup, 0) AS muertas"
        " FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
        " LEFT JOIN pg_stat_user_tables s ON s.relid = c.oid"
        " WHERE c.relkind = 'r' AND n.nspname = 'public'"
        " ORDER BY pg_total_relation_size(c.oid) DESC LIMIT 25"
    ))).mappings().all()
    # Lo que pesan de verdad los archivos guardados (columnas bytea). Si una
    # tabla ocupa mucho más que esto, el resto es lugar ya liberado (por
    # ejemplo, por la purga de cenefas) que Postgres todavía no devolvió.
    # pg_column_size mide lo guardado sin leer el contenido.
    columnas = (await db.execute(text(
        "SELECT table_name, column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' AND data_type = 'bytea'"
    ))).all()
    archivos = []
    for tabla, columna in columnas:
        con, bytes_ = (await db.execute(text(
            f'SELECT count("{columna}"), COALESCE(sum(pg_column_size("{columna}")), 0) FROM "{tabla}"'
        ))).one()
        if con:
            archivos.append({"tabla": tabla, "columna": columna, "con_dato": int(con), "mb": round(int(bytes_) / MB, 1)})
    archivos.sort(key=lambda a: -a["mb"])
    cenefas = (await db.execute(text(
        "SELECT count(*) FILTER (WHERE result_bytes IS NOT NULL),"
        " count(*) FILTER (WHERE result_bytes IS NOT NULL AND verificado),"
        " COALESCE(sum(pg_column_size(result_bytes)) FILTER (WHERE verificado), 0),"
        " min(created_at) FILTER (WHERE result_bytes IS NOT NULL)"
        " FROM cenefa_jobs"
    ))).one()
    return {
        "base_mb": round(total / MB, 1),
        "tope_mb": settings.BASE_TOPE_MB,
        "libre_mb": round(settings.BASE_TOPE_MB - total / MB, 1),
        "tablas": [
            {"tabla": f["tabla"], "mb": round(f["bytes"] / MB, 1), "filas": int(f["vivas"]), "muertas": int(f["muertas"])}
            for f in filas
        ],
        "archivos": archivos,
        "cenefas": {
            "con_archivo": int(cenefas[0]),
            "verificadas_con_archivo": int(cenefas[1]),
            "verificadas_mb": round(int(cenefas[2]) / MB, 1),
            "archivo_mas_viejo": cenefas[3].isoformat() if cenefas[3] else None,
        },
    }
