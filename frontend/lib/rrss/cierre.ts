// Lo que cambia en la pantalla en vivo al cerrar el lote de la Validación de RRSS.
// Al cerrar, el servidor mira el conjunto y escribe en cada placa la regla de las adaptaciones (faltan o
// sobran): eso puede cambiar su estado, por ejemplo de «Bien» a «Con diferencias». Antes la pantalla solo
// guardaba el resumen, y la placa se seguía viendo como antes de cerrar (22/12/2026). El servidor devuelve
// cómo quedó cada placa: el estado y las filas del lote, sin vistas ni recortes, que no cambian y pesan.
// Desde el 28/12/2026 también las filas del logo y del isotipo (`filas_revisadas`): si la mayoría de las
// placas de la campaña tiene el logo, la que salió «falta» pasa a revisar al cerrar.
//
// Sin imports de la app a propósito: las pruebas se compilan solas con tsc, sin el resto del proyecto.

type Imagen = { id: number; estado: string; filas: { grupo?: string; campo?: string }[] }
type Validacion = { estado: string; resumen: unknown; imagenes: Imagen[] }

/** Cómo quedó una placa al cerrar (lo que devuelve POST /rrss/validaciones/{id}/cerrar). */
export type PlacaCerrada<V extends Validacion> = {
  id: number
  estado: V['imagenes'][number]['estado']
  filas_del_lote: V['imagenes'][number]['filas']
  /** Las filas de la placa que el cierre puede reescribir (el logo y el isotipo), como quedaron.
   *  Opcional: un servidor anterior no las manda. */
  filas_revisadas?: V['imagenes'][number]['filas']
}

/** La validación como quedó al cerrar: el resumen, «completada» y, en cada placa que nombra el servidor,
 *  su estado, las filas del lote en lugar de las que tenía (un cierre anterior pudo haber dejado otras) y
 *  las filas revisadas en lugar de las del mismo campo. Las demás no se tocan. Si el servidor no manda las
 *  placas (uno anterior), quedan como estaban. */
export function conElCierre<V extends Validacion>(
  v: V,
  cierre: { resumen: V['resumen']; placas?: PlacaCerrada<V>[] },
): V {
  const porId = new Map((cierre.placas ?? []).map((p) => [p.id, p]))
  return {
    ...v,
    resumen: cierre.resumen,
    estado: 'completada',
    imagenes: v.imagenes.map((i) => {
      const p = porId.get(i.id)
      if (!p) return i
      const revisadas = p.filas_revisadas ?? []
      const propias = i.filas.filter((f) => f.grupo !== 'lote')
        .map((f) => revisadas.find((r) => r.campo === f.campo) ?? f)
      return { ...i, estado: p.estado, filas: [...propias, ...p.filas_del_lote] }
    }),
  }
}
