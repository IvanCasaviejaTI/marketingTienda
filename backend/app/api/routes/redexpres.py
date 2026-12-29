from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from typing import Annotated, Optional, Union
from datetime import datetime, timezone
from pydantic import BaseModel

from app.core.deps import get_current_user, require_permission
from app.core.database import get_db
from app.core.mundos import es_del_equipo_de_tienda_inglesa
from app.models.user import User
from app.models.planilla_pedido import PlanillaPedido, RedexpresEstructura
from app.services import redexpres_estructura as est
from app.services import redexpres_avisos
from app.models.local_asignacion import LocalAsignacion

router = APIRouter(prefix="/redexpres", tags=["redexpres"])

LOCALES: list[str] = [
    "Nativo Florida",
    "Abast. Nativo B. Blancos (1000)",
    "Abast. Almenara (800)",
    "Abast. Ecomarket 3 (680)",
    "Abast. Del sol (780)",
    "Gatti (600)",
    "El Tio 1 (500)",
    "Frigo Yaro (400)",
    "Super 2 Hermanos (476)",
    "ALTOSUR 4 (545)",
    "SUPER 18 -1 (560)",
    "CARNETEL (500)",
    "Costa Verde (600)",
    "EXPRES 1 (480)",
    "El Morro (480)",
    "Fuentes (500)",
    "Nativo Suarez (400)",
    "MAROÑAS (366)",
    "Abast. San Ramón (393)",
    "Super Uno 1 (503)",
    "ABAST. SUPERMERCADO DONATO (380)",
    "Super Rodi (400)",
    "AVENIDA NORTE - SAN JOSE (600)",
    "ALTOSUR 1 (425)",
    "Frigo Centro (300)",
    "CARROUSELL (310)",
    "FLORESTA",
    "ARIEL 2 - MILLAN Y RAFFO (297)",
    "El Tio 2 (270)",
    "PINAMAR (290)",
    "Abast. La Cueva (300)",
    "El Tano (300)",
    "EXPRES 8 (330)",
    "Jardines (130)",
    "Abast. Hiperprecios (300)",
    "EXPRES 7 (295)",
    "Kampante (300)",
    "EXPRES 3 (250)",
    "EXPRES 6 (340)",
    "Comva (300)",
    "Abast. Santa Rosa (330)",
    "Super Uno 2 (270)",
    "AVENIDA MOLINO - SAN JOSE (200)",
    "AVENIDA SUR - SAN JOSE (300)",
    "SANTA CECILIA - SAN JOSE (225)",
    "SUPER 18 -2 (320)",
    "PAZ PLAZA - LA PAZ (300)",
    "L.A. DE HERRERA Y RAÑA (189)",
    "Prisma (228)",
    "DONATO EXPRESS (250)",
    "RED EXPRES NUEVO PARIS (245)",
    "AVENIDA CENTRO - SAN JOSE (200)",
    "ALTOSUR 6 (200)",
    "ALTOSUR 5 (230)",
    "OCHOA24 - SAN JOSE (100)",
    "ALTOSUR 2 (68)",
    "ALTOSUR 3 (90)",
    "PANDO",
    "JOY PANDO",
    "La Familia",
]

LOCALES_SET = set(LOCALES)

# Año y mes de la dirección: integer de Postgres. Un año de 20 cifras no se puede ni buscar (la base contestaba
# 500, H-190); uno de cuatro que no tiene planilla devuelve vacío, como siempre.
Anio = Annotated[int, Path(ge=1, le=9999)]
Mes = Annotated[int, Path(ge=1, le=12)]
ID_MAXIMO = 2_147_483_647
ANIO_DESDE, ANIO_HASTA = 2024, 2100
MES_INVALIDO = f"Ese mes no es válido: el mes va del 1 al 12 y el año, de {ANIO_DESDE} a {ANIO_HASTA}"
# «Notas libres» (otros) es Text en la base, pero aceptaba 1 MB por la API (H-190). Más que esto no es una nota.
LARGO_NOTAS = 1000


def _entero(valor) -> int | None:
    """Un número entero tal cual llega en el JSON (5 o «5»), o None si no lo es («abc», 2.5, true, nada). Pura."""
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor
    if isinstance(valor, str) and valor.strip().isdecimal() and len(valor.strip()) <= 9:
        return int(valor.strip())
    return None


def _sin_caracter_nulo(texto: str, etiqueta: str) -> None:
    """Postgres no guarda el carácter nulo: «otros» o una nota con uno daba 500 (H-190). Pura."""
    if "\x00" in texto:
        raise HTTPException(status_code=422,
                            detail=f"«{etiqueta}» tiene un carácter que no se puede guardar: escribilo de nuevo")


def _periodo(year, month) -> tuple[int, int]:
    """El año y el mes de un mes que se abre o se edita, o 400 con el motivo: antes «abc» daba 500 y un año de 20
    cifras pasaba el control y reventaba en la base (H-190). Pura."""
    anio, mes = _entero(year), _entero(month)
    if anio is None or mes is None or not (1 <= mes <= 12) or not (ANIO_DESDE <= anio <= ANIO_HASTA):
        raise HTTPException(status_code=400, detail=MES_INVALIDO)
    return anio, mes


# Las cantidades llegan tal cual (sin que pydantic convierta) y las revisa _chequear con el nombre de la columna:
# antes «1.000» por la API se guardaba como 1 y true como 1 (H-190). La pantalla manda siempre enteros.
Cantidad = Optional[Union[int, float, str, bool]]


class PlanillaRowUpdate(BaseModel):
    # Topes por sucursal (no es un pool compartido entre locales) según la
    # lista de máximos por ítem que definió el negocio. Rechaza con 422 si
    # se supera — el frontend además clampea antes de llegar a guardar.
    a4_oferta_vertical: Cantidad = None
    cenefa_oferta_x3: Cantidad = None
    pinchos: Cantidad = None
    afiche_54x74: Cantidad = None
    cenefa_valle_del_sol: Cantidad = None
    cenefa_supremo_hogar: Cantidad = None
    bombas_3xa4: Cantidad = None
    bombas_a4: Cantidad = None
    bombas_74x54: Cantidad = None
    pinchos_bombas: Cantidad = None
    sticker_valle_del_sol: Cantidad = None
    sticker_carne: Cantidad = None
    cenefas_preciazos: Cantidad = None        # Cenefas 3xA4 Preciazos
    cenefas_a4_preciazos: Cantidad = None
    afiche_super_ahorro: Cantidad = None       # Afiche A4 Super Ahorro
    afiche_grande_preciazos: Cantidad = None
    pinchos_dias_expres: Cantidad = None
    hojas_amarillas: Optional[str] = None
    otros: Optional[str] = None
    # Columnas que agregó quien arma la planilla del mes (clave -> valor).
    extras: Optional[dict[str, Cantidad]] = None


def _row_to_dict(row: PlanillaPedido, can_edit: bool) -> dict:
    return {
        "id": row.id,
        "local_nombre": row.local_nombre,
        "year": row.year,
        "month": row.month,
        "a4_oferta_vertical": row.a4_oferta_vertical,
        "cenefa_oferta_x3": row.cenefa_oferta_x3,
        "pinchos": row.pinchos,
        "afiche_54x74": row.afiche_54x74,
        "cenefa_valle_del_sol": row.cenefa_valle_del_sol,
        "cenefa_supremo_hogar": row.cenefa_supremo_hogar,
        "bombas_3xa4": row.bombas_3xa4,
        "bombas_a4": row.bombas_a4,
        "bombas_74x54": row.bombas_74x54,
        "pinchos_bombas": row.pinchos_bombas,
        "sticker_valle_del_sol": row.sticker_valle_del_sol,
        "sticker_carne": row.sticker_carne,
        "cenefas_preciazos": row.cenefas_preciazos,
        "cenefas_a4_preciazos": row.cenefas_a4_preciazos,
        "afiche_super_ahorro": row.afiche_super_ahorro,
        "afiche_grande_preciazos": row.afiche_grande_preciazos,
        "pinchos_dias_expres": row.pinchos_dias_expres,
        "hojas_amarillas": row.hojas_amarillas,
        "otros": row.otros,
        "extras": row.extras or {},
        "confirmado": row.confirmado,
        "confirmed_at": row.confirmed_at.isoformat() if row.confirmed_at else None,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "can_edit": can_edit,
    }


async def _estructura_de(db: AsyncSession, year: int, month: int) -> dict:
    fila = (await db.execute(
        select(RedexpresEstructura).where(RedexpresEstructura.year == year, RedexpresEstructura.month == month)
    )).scalar_one_or_none()
    return fila.estructura if fila else est.por_defecto()


def _es_gestor(user: User) -> bool:
    """Perfil completo de Redexpres (Ivan, 08/10/2026): ver y editar el pedido
    de CUALQUIER sucursal. Lo tienen los superusuarios y quien tenga el permiso
    redexpres.manage (Lucía y Valentina). Antes solo los superusuarios, y ellas
    dos, que no lo son, no podían tocar el pedido de ninguna sucursal."""
    return bool(user.is_superuser) or "redexpres.manage" in (user.permissions or [])


async def _get_user_locals(db: AsyncSession, user_id: int) -> set[str]:
    result = await db.execute(
        select(LocalAsignacion.local_nombre).where(LocalAsignacion.user_id == user_id)
    )
    return set(result.scalars().all())


# ── Public endpoints ──────────────────────────────────────────────────────────

@router.get("/locales")
async def get_locales(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("redexpres.view")),
):
    result = await db.execute(select(LocalAsignacion))
    asigs = result.scalars().all()
    asig_map: dict[str, list[int]] = {}
    for a in asigs:
        asig_map.setdefault(a.local_nombre, []).append(a.user_id)
    return [{"local_nombre": loc, "user_ids": asig_map.get(loc, [])} for loc in LOCALES]


@router.get("/meses")
async def get_meses(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    result = await db.execute(
        select(PlanillaPedido.year, PlanillaPedido.month)
        .distinct()
        .order_by(PlanillaPedido.year, PlanillaPedido.month)
    )
    return [{"year": r.year, "month": r.month} for r in result.all()]


@router.post("/meses")
async def crear_mes(
    data: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("redexpres.manage")),
):
    year, month = _periodo(data.get("year"), data.get("month"))

    existing = await db.execute(
        select(PlanillaPedido).where(
            PlanillaPedido.year == year, PlanillaPedido.month == month
        ).limit(1)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Este mes ya existe")

    for local in LOCALES:
        db.add(PlanillaPedido(local_nombre=local, year=year, month=month))

    # La planilla nueva arranca igual a la del mes anterior más cercano (Ivan,
    # 08/10/2026: "es la misma planilla todos los meses"); después se edita.
    tiene = (await db.execute(
        select(RedexpresEstructura.id).where(RedexpresEstructura.year == year, RedexpresEstructura.month == month)
    )).first()
    if not tiene:
        previa = (await db.execute(
            select(RedexpresEstructura)
            .where((RedexpresEstructura.year * 12 + RedexpresEstructura.month) < (year * 12 + month))
            .order_by((RedexpresEstructura.year * 12 + RedexpresEstructura.month).desc())
            .limit(1)
        )).scalar_one_or_none()
        if previa:
            db.add(RedexpresEstructura(year=year, month=month, estructura=previa.estructura, updated_by_id=current_user.id))

    # A cada local le llega el aviso de que ya puede pedir (H-099, Ivan
    # 01/12/2026): antes tenía que entrar a mirar cada tanto. En el mismo
    # commit que el mes: si no se abre, no se avisa.
    avisados = redexpres_avisos.avisar(db, await redexpres_avisos.destinatarios(db, LOCALES), year, month)

    await db.commit()
    return {"ok": True, "locales_created": len(LOCALES), "avisados": avisados}


@router.get("/estructura/{year}/{month}")
async def get_estructura(
    year: Anio,
    month: Mes,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Grupos y columnas de la planilla de ese mes. Los ven todos (las
    sucursales la necesitan para dibujar su pedido); solo la edita un gestor."""
    return {"estructura": await _estructura_de(db, year, month), "puede_editar": _es_gestor(current_user)}


@router.put("/estructura/{year}/{month}")
async def put_estructura(
    year: Anio,
    month: Mes,
    data: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("redexpres.manage")),
):
    """Guarda la planilla del mes: agregar, renombrar, mover o sacar grupos y
    columnas, y cambiar los topes. Sacar una columna NO borra lo que las
    sucursales ya cargaron en ella: solo deja de mostrarse."""
    year, month = _periodo(year, month)
    try:
        nueva = est.validar(data.get("estructura") if "estructura" in data else data)
    except est.EstructuraInvalida as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    fila = (await db.execute(
        select(RedexpresEstructura).where(RedexpresEstructura.year == year, RedexpresEstructura.month == month)
    )).scalar_one_or_none()
    if fila:
        fila.estructura = nueva
        fila.updated_by_id = current_user.id
    else:
        db.add(RedexpresEstructura(year=year, month=month, estructura=nueva, updated_by_id=current_user.id))
    await db.commit()
    return {"estructura": nueva}


@router.get("/planilla/{year}/{month}")
async def get_planilla(
    year: Anio,
    month: Mes,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("redexpres.view")),
):
    result = await db.execute(
        select(PlanillaPedido).where(
            PlanillaPedido.year == year,
            PlanillaPedido.month == month,
        )
    )
    rows = result.scalars().all()

    assigned = set() if _es_gestor(current_user) else await _get_user_locals(db, current_user.id)

    row_map = {r.local_nombre: r for r in rows}
    return [
        _row_to_dict(row_map[loc], _es_gestor(current_user) or loc in assigned)
        for loc in LOCALES
        if loc in row_map
    ]


@router.get("/mi-planilla/{year}/{month}")
async def get_mi_planilla(
    year: Anio,
    month: Mes,
    local: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Versión angosta de get_planilla para usuarios de sucursal — a diferencia
    de /planilla/{year}/{month} (que trae las filas de TODOS los locales y solo
    oculta el botón de editar), acá solo viajan por red la(s) fila(s) del/de
    los local(es) asignados al usuario logueado. Sin permiso redexpres.view:
    el acceso lo da directamente estar en LocalAsignacion.

    Los superadmins no tienen LocalAsignacion propia: pueden pasar ?local=X
    para inspeccionar cualquier sucursal (misma pantalla "Mi pedido", con un
    selector). Sin ese query param, ven la pantalla vacía por defecto."""
    if _es_gestor(current_user):
        if not local:
            return []
        if local not in LOCALES_SET:
            raise HTTPException(status_code=400, detail="Local no válido")
        target_locales = {local}
    else:
        assigned = await _get_user_locals(db, current_user.id)
        if not assigned:
            return []
        target_locales = assigned

    result = await db.execute(
        select(PlanillaPedido).where(
            PlanillaPedido.year == year,
            PlanillaPedido.month == month,
            PlanillaPedido.local_nombre.in_(target_locales),
        )
    )
    rows = result.scalars().all()
    return [_row_to_dict(r, True) for r in rows]


@router.patch("/planilla/{year}/{month}/{local_nombre:path}")
async def update_row(
    year: Anio,
    month: Mes,
    local_nombre: str,
    update: PlanillaRowUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not _es_gestor(current_user):
        assigned = await _get_user_locals(db, current_user.id)
        if local_nombre not in assigned:
            raise HTTPException(status_code=403, detail="Sin permiso para editar este local")

    result = await db.execute(
        select(PlanillaPedido).where(
            PlanillaPedido.year == year,
            PlanillaPedido.month == month,
            PlanillaPedido.local_nombre == local_nombre,
        )
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Fila no encontrada")
    # Un pedido confirmado ya no se toca, tampoco desde la API directa (la
    # pantalla bloquea los campos, pero esconder no es seguridad). Vale para
    # todos, gestor incluido: para corregirlo primero se vuelve a abrir.
    if row.confirmado:
        raise HTTPException(
            status_code=409,
            detail="Este pedido ya está confirmado: no se puede cambiar. Para corregirlo, primero hay que volver a abrirlo desde la Planilla de pedidos.",
        )

    cambios = update.model_dump(exclude_unset=True)
    extras_nuevos = cambios.pop("extras", None) or {}
    cols = est.columnas(await _estructura_de(db, year, month))

    def _chequear(key: str, value):
        """El tope y el tipo salen de la planilla del mes, no de código fijo."""
        col = cols.get(key)
        if col is None:
            raise HTTPException(status_code=422, detail=f"La columna {key!r} no está en la planilla de este mes")
        if value is None:
            return None
        # Si es texto lo dice el campo de la tabla (Hojas Amarillas siempre lo es), no solo la planilla guardada:
        # una planilla vieja sin la marca «texto» la tomaba por cantidad y rechazaba la nota.
        if est.BUILTIN.get(key, col.get("texto")):
            texto = str(value)
            _sin_caracter_nulo(texto, col["label"])
            # Hojas Amarillas es la única columna de texto con tope en la base
            # (String(50)): si se pasa, Postgres revienta con 500 y el local
            # pierde lo escrito (H-186). Se frena antes con un 422 que se lee.
            if key == "hojas_amarillas":
                tope = PlanillaPedido.__table__.c.hojas_amarillas.type.length
                if len(texto) > tope:
                    raise HTTPException(status_code=422, detail=f"«{col['label']}» admite hasta {tope} caracteres")
            return texto[:200]
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise HTTPException(status_code=422, detail=f"«{col['label']}» tiene que ser un número entero desde 0")
        # Sin tope en la planilla, el más alto que deja poner el editor: más que eso la base no lo guarda (H-190).
        tope = col.get("max") if col.get("max") is not None else est.TOPE_MAXIMO
        if value > tope:
            raise HTTPException(status_code=422, detail=f"«{col['label']}» no puede pasar de {tope}")
        return value

    for field, value in cambios.items():
        if field in est.BUILTIN and value is not None:
            value = _chequear(field, value)
        elif field == "otros" and value is not None:
            _sin_caracter_nulo(value, "Notas libres")
            if len(value) > LARGO_NOTAS:
                raise HTTPException(status_code=422, detail=f"«Notas libres» admite hasta {LARGO_NOTAS} caracteres")
        setattr(row, field, value)
    if extras_nuevos:
        actuales = dict(row.extras or {})
        for key, value in extras_nuevos.items():
            if key in est.BUILTIN:
                raise HTTPException(status_code=422, detail=f"{key!r} es una columna fija, no va en extras")
            actuales[key] = _chequear(key, value)
        row.extras = actuales  # reasignado: el JSONB no detecta cambios internos
    row.updated_by_id = current_user.id

    await db.commit()
    await db.refresh(row)
    return _row_to_dict(row, True)


@router.post("/planilla/{year}/{month}/{local_nombre:path}/confirmar")
async def confirmar_pedido(
    year: Anio,
    month: Mes,
    local_nombre: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not _es_gestor(current_user):
        assigned = await _get_user_locals(db, current_user.id)
        if local_nombre not in assigned:
            raise HTTPException(status_code=403, detail="Sin permiso para confirmar este pedido")

    result = await db.execute(
        select(PlanillaPedido).where(
            PlanillaPedido.year == year,
            PlanillaPedido.month == month,
            PlanillaPedido.local_nombre == local_nombre,
        )
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Fila no encontrada")

    row.confirmado = True
    row.confirmed_at = datetime.now(timezone.utc)
    row.updated_by_id = current_user.id

    await db.commit()
    return {"ok": True, "confirmed_at": row.confirmed_at.isoformat()}


@router.post("/planilla/{year}/{month}/{local_nombre:path}/desconfirmar")
async def desconfirmar_pedido(
    year: Anio,
    month: Mes,
    local_nombre: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("redexpres.manage")),
):
    result = await db.execute(
        select(PlanillaPedido).where(
            PlanillaPedido.year == year,
            PlanillaPedido.month == month,
            PlanillaPedido.local_nombre == local_nombre,
        )
    )
    row = result.scalar_one_or_none()
    if not row:
        raise HTTPException(status_code=404, detail="Fila no encontrada")

    # Al local le llega que se lo volvieron a abrir (H-086, Ivan 01/12/2026):
    # si no, seguía viendo «Ya confirmaste» hasta volver a entrar. Solo si
    # estaba confirmado: desconfirmar dos veces no avisa dos veces.
    if row.confirmado:
        redexpres_avisos.avisar_reabierto(
            db, await redexpres_avisos.destinatarios(db, [local_nombre]), year, month, local_nombre)
    row.confirmado = False
    row.confirmed_at = None
    await db.commit()
    return {"ok": True}


# ── Admin: asignaciones ───────────────────────────────────────────────────────

@router.get("/asignaciones")
async def get_asignaciones(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("redexpres.manage")),
):
    result = await db.execute(
        select(LocalAsignacion, User).join(User, LocalAsignacion.user_id == User.id)
    )
    return [
        {
            "id": a.id,
            "user_id": a.user_id,
            "user_email": u.email,
            "user_name": u.full_name,
            "local_nombre": a.local_nombre,
        }
        for a, u in result.all()
    ]


@router.post("/asignaciones")
async def create_asignacion(
    data: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("redexpres.manage")),
):
    user_id = _entero(data.get("user_id"))
    local_nombre = data.get("local_nombre")
    if not user_id or not local_nombre:
        raise HTTPException(status_code=400, detail="Falta elegir la persona y el local")
    if not isinstance(local_nombre, str) or local_nombre not in LOCALES_SET:
        raise HTTPException(status_code=400, detail="Local no válido")
    # Una persona que no existe: antes la base rechazaba la asignación con un 500 (H-190).
    asignado = await db.get(User, user_id) if 1 <= user_id <= ID_MAXIMO else None
    if asignado is None:
        raise HTTPException(status_code=404, detail="No existe esa persona")

    existing = await db.execute(
        select(LocalAsignacion).where(
            LocalAsignacion.user_id == user_id,
            LocalAsignacion.local_nombre == local_nombre,
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Ya existe esta asignación")

    asig = LocalAsignacion(user_id=user_id, local_nombre=local_nombre)
    db.add(asig)
    # "Mi pedido" vive en el mundo Redexpres: quien recibe un local tiene que
    # poder entrar. Un login de sucursal (sin permisos, o solo de Redexpres)
    # queda solo en Redexpres, aunque al crearlo haya nacido en Tienda Inglesa;
    # a una persona del equipo se le suma Redexpres a lo que ya tenía.
    if not es_del_equipo_de_tienda_inglesa(asignado.permissions):
        asignado.mundos = ["redexpres"]
    elif "redexpres" not in (asignado.mundos or []):
        asignado.mundos = [*(asignado.mundos or []), "redexpres"]
    await db.commit()
    await db.refresh(asig)
    return {"id": asig.id, "user_id": asig.user_id, "local_nombre": asig.local_nombre}


@router.delete("/asignaciones/{asig_id}")
async def delete_asignacion(
    asig_id: Annotated[int, Path(ge=1, le=ID_MAXIMO)],
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_permission("redexpres.manage")),
):
    result = await db.execute(select(LocalAsignacion).where(LocalAsignacion.id == asig_id))
    asig = result.scalar_one_or_none()
    if not asig:
        raise HTTPException(status_code=404, detail="No encontrada")

    await db.delete(asig)
    await db.commit()
    return {"ok": True}
