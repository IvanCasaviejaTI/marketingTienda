/**
 * Lo que el calendario guarda en el navegador cambia de versión (ver el
 * `persist` de store.ts). Sin una migración, zustand tira lo guardado de una
 * versión vieja, y la persona perdería su mundo, su vista y su filtro.
 */

/** La versión de lo que se guarda hoy. */
export const VERSION_GUARDADA = 2

/**
 * De la versión 1 a la 2 (H-177, 21/12/2026): el zoom elegido pasa a mandar
 * en los tres calendarios y corta los nombres con «…». Quien lo había tocado
 * antes no eligió eso, así que vuelve al automático (el ancho por nombres que
 * pidió Ivan el 06/12/2026). Todo lo demás queda como estaba.
 */
export function migrarLoGuardado(guardado: unknown, version: number): unknown {
  if (guardado == null || typeof guardado !== 'object') return guardado
  if (version < 2) return { ...(guardado as Record<string, unknown>), zoomElegido: false }
  return guardado
}
