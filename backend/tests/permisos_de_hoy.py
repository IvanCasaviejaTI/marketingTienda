"""Los permisos de una cuenta de prueba como quedan después de la 0097
(permisos por pantalla, 03/12/2026): quien tiene el permiso de antes tiene
también los de las pantallas que se separaron de él, como le pasó a todos el
día del cambio. Una cuenta externa recibe solo los que puede tener (su
tablero y Mis tareas). No es una prueba: lo usan las que arman personas."""
from app.core.externos import PERMISOS_DE_EXTERNOS
from app.models.role import PERMISOS_QUE_SE_SEPARARON


def como_hoy(permisos, externo: bool = False) -> list[str]:
    salida = list(permisos or [])
    for viejo, nuevos in PERMISOS_QUE_SE_SEPARARON.items():
        if viejo in salida:
            for nuevo in nuevos:
                if nuevo not in salida and (not externo or nuevo in PERMISOS_DE_EXTERNOS):
                    salida.append(nuevo)
    return salida
