/**
 * Lo que el local escribió en Mi pedido y todavía no estaba guardado cuando
 * recargó la pestaña o se fue (H-208, 31/12/2026).
 *
 * Al irse, la pantalla lo manda con keepalive (el navegador termina de
 * mandarlo aunque la página ya no esté), pero nadie se entera si ese envío
 * falla (sin red, la sesión vencida) o si llega después de que la página
 * nueva ya leyó el pedido: el local veía el 6 de antes en vez del 18 que
 * escribió. Por eso también queda anotado en la pestaña (sessionStorage) y,
 * al volver a abrir ese pedido, lo que el servidor todavía no tiene se
 * vuelve a poner en la casilla y se guarda como siempre.
 *
 * Va sin imports a propósito: así se prueba sola.
 */

export interface Pendiente {
  year: number
  month: number
  local: string
  /** Columna → lo escrito, como en las ediciones de la pantalla. */
  ediciones: Record<string, string>
  /** Cuándo se fue (milisegundos). */
  cuando: number
}

/** Dónde se anota en la pestaña. */
export const CLAVE_PENDIENTE = 'redexpres-mi-pedido-pendiente'

/**
 * Pasado este tiempo, lo anotado ya no se repone: lo pudo haber cambiado
 * otra persona (marketing en la Planilla) y pisarlo sería peor.
 */
export const VIGENCIA_PENDIENTE_MS = 5 * 60 * 1000

/** Lo anotado en la pestaña, o null si no hay o no se entiende. Pura. */
export function leerPendiente(texto: string | null): Pendiente | null {
  if (!texto) return null
  let p: unknown
  try {
    p = JSON.parse(texto)
  } catch {
    return null
  }
  if (!p || typeof p !== 'object') return null
  const { year, month, local, ediciones, cuando } = p as Record<string, unknown>
  if (typeof year !== 'number' || typeof month !== 'number' || typeof local !== 'string' || typeof cuando !== 'number') return null
  if (!ediciones || typeof ediciones !== 'object' || Array.isArray(ediciones)) return null
  const limpias: Record<string, string> = {}
  for (const [col, valor] of Object.entries(ediciones as Record<string, unknown>)) {
    if (typeof valor === 'string') limpias[col] = valor
  }
  return { year, month, local, ediciones: limpias, cuando }
}

/**
 * Qué volver a poner al abrir un pedido. `reponer`: las columnas cuyo valor
 * en el servidor no es lo que se escribió (null si no hay ninguna). `borrar`:
 * si lo anotado ya se puede tirar (era de este pedido, o está vencido). Lo de
 * otro pedido todavía vigente se deja, por si vuelve a ese mes. Pura.
 */
export function queReponer(
  p: Pendiente | null,
  pedido: { year: number; month: number; local: string },
  ahora: number,
  enServidor: (columna: string) => string,
): { reponer: Record<string, string> | null; borrar: boolean } {
  if (!p) return { reponer: null, borrar: false }
  // Uno «del futuro» (el reloj de la compu cambió) tampoco se repone.
  if (ahora - p.cuando > VIGENCIA_PENDIENTE_MS || p.cuando - ahora > VIGENCIA_PENDIENTE_MS) {
    return { reponer: null, borrar: true }
  }
  if (p.year !== pedido.year || p.month !== pedido.month || p.local !== pedido.local) {
    return { reponer: null, borrar: false }
  }
  const reponer: Record<string, string> = {}
  for (const [col, valor] of Object.entries(p.ediciones)) {
    if (enServidor(col) !== valor) reponer[col] = valor
  }
  return { reponer: Object.keys(reponer).length > 0 ? reponer : null, borrar: true }
}
