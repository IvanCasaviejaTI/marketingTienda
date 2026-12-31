"""Los comentarios de Packaging (31/12/2026): lo que escribe quien coordina en la ficha de un pedido.

Ivan, mirando la ficha de un pedido: «En vez de entregar sería comentar», «si le doy al botón, ¿por qué me sale
notificación de aprobado?» y «si yo en el comentario pido cambios, ¿por qué me aparece como aprobado? Simplemente hay
que borrar esa palabra de aprobada de los comentarios».

En «Comentarios y archivos» de la ficha conviven dos cosas, guardadas en la misma tabla (packaging_entregas):

- **La entrega de un área**: la sube quien entra al tablero sin packaging.tablero.manage (Diseño, Legales, Mia…). Es
  lo que pidió quien coordina Packaging el 29/12/2026 («que solo vean lo que yo apruebo»): queda «pendiente» hasta
  que ella la aprueba o la rechaza con un motivo, y mientras tanto la ven solo quien la subió y quien coordina. Eso
  no cambia.
- **El comentario de quien coordina** (packaging.tablero.manage). No espera la aprobación de nadie ni aprueba nada:
  lo ven todos los del tablero apenas se manda y no lleva «Aprobada». Se guarda con estado «comentario», sin quién lo
  revisó. A los del pedido les llega a la campanita «Fulano comentó en el pedido «…»: el principio del texto», como
  los comentarios de las tarjetas: solo la campanita, nunca un mail (avisos_por_mail.SOLO_CAMPANITA).

Hasta el 31/12/2026 lo que mandaba quien coordina se guardaba como una entrega «aprobada» por ella misma
(revisado_por_id igual a subido_por_id), y por eso la ficha decía «Aprobada · por Ivan». Esas filas no se reescriben:
`es_comentario` las reconoce y la ficha las muestra como comentarios, sin «Aprobada».

Todo esto es puro (se prueba en tests/test_packaging.py); las rutas están en app/api/routes/packaging.py.
"""
from __future__ import annotations

from collections.abc import Iterable

from app.services.adjuntos import resumen_de_adjuntos

PENDIENTE = "pendiente"
APROBADA = "aprobada"
RECHAZADA = "rechazada"
COMENTARIO = "comentario"
# Lo que ven todos los que entran al tablero: las entregas aprobadas y los comentarios.
A_LA_VISTA = (APROBADA, COMENTARIO)

# El aviso de la campanita (y su destino: la ficha del pedido en el tablero).
ORIGEN = "packaging_comentario"
# Cuánto del comentario va en el aviso (lo mismo que los comentarios de las tarjetas).
LARGO_EN_EL_AVISO = 160
_TOPE_DEL_AVISO = 1000


def estado_al_subir(*, coordina: bool) -> str:
    """Con qué estado nace lo que se manda desde la ficha: lo de quien coordina es un comentario; lo de un área, una
    entrega que espera su aprobación. Pura."""
    return COMENTARIO if coordina else PENDIENTE


def es_comentario(estado: str | None, subido_por_id: int | None, revisado_por_id: int | None) -> bool:
    """Si una fila de packaging_entregas es un comentario de quien coordina y no una entrega de un área: las nuevas
    (estado «comentario») y las de antes del 31/12/2026, que quedaban «aprobadas» por quien las había subido. Una
    entrega que aprobó otra persona sigue siendo una entrega aprobada. Pura."""
    if estado == COMENTARIO:
        return True
    return estado == APROBADA and subido_por_id is not None and revisado_por_id == subido_por_id


def a_quien_avisar(
    autor_id: int | None, creado_por_id: int | None, asignado_a_id: int | None, participantes: Iterable[int | None],
) -> list[int]:
    """Los del pedido: quien lo pidió, quien lo tiene y quienes ya comentaron o entregaron en él. Sin repetir, en ese
    orden y nunca a quien comentó. La ruta después deja solo a los que siguen activos y entran al tablero (si no,
    el aviso los llevaría a una ficha que no pueden abrir). Pura."""
    ids: list[int] = []
    for uid in (creado_por_id, asignado_a_id, *participantes):
        if uid is not None and uid != autor_id and uid not in ids:
            ids.append(uid)
    return ids


def nombre_del_pedido(marca: str | None, producto: str | None) -> str:
    """«VDS · Galletitas 200 g»; los pedidos de antes de la 0132 no tienen marca: solo el producto. Pura."""
    marca = (marca or "").strip()
    producto = (producto or "").strip() or "sin nombre"
    return f"{marca} · {producto}" if marca else producto


def mensaje_del_aviso(
    quien: str | None, marca: str | None, producto: str | None, texto: str | None, archivos: list[str],
) -> str:
    """«Ivan comentó en el pedido «VDS · Galletitas 200 g»: Cambiar el verde por el del manual.» Con el principio del
    texto (hasta LARGO_EN_EL_AVISO letras); si es solo archivos, cuáles. Pura."""
    plano = " ".join((texto or "").split())
    if plano:
        dice = plano if len(plano) <= LARGO_EN_EL_AVISO else plano[: LARGO_EN_EL_AVISO - 1].rstrip() + "…"
    elif archivos:
        dice = resumen_de_adjuntos(archivos)
    else:
        dice = ""
    cabeza = f"{(quien or '').strip() or 'Alguien'} comentó en el pedido «{nombre_del_pedido(marca, producto)}»"
    mensaje = f"{cabeza}: {dice}" if dice else f"{cabeza}."
    return mensaje if len(mensaje) <= _TOPE_DEL_AVISO else mensaje[: _TOPE_DEL_AVISO - 1].rstrip() + "…"


def referencia(solicitud_id: int, entrega_id: int) -> str:
    """La referencia del aviso: «{pedido}:{comentario}». Pura."""
    return f"{solicitud_id}:{entrega_id}"


def destino_del_aviso(ref: str | None) -> str:
    """A dónde lleva el aviso (y el botón del mail, si algún día saliera): la ficha del pedido en el tablero, como
    «Copiar link del pedido». Lo mismo que destinoDelAvisoDePackaging en frontend/lib/packaging-avisos.ts.
    Pura."""
    pedido = (ref or "").split(":")[0]
    return f"/packaging/tablero?pedido={pedido}" if pedido.isascii() and pedido.isdigit() else "/packaging/tablero"
