/**
 * Qué se le muestra al local debajo de la casilla que está escribiendo en Mi
 * pedido (H-057): antes escribía y no veía ningún «Guardado», y si el guardado
 * fallaba por la red nada lo decía ni lo reintentaba.
 * Sin imports de fuera de lib/redexpres: lo compila test:redexpres con tsc sin
 * los alias de Next.
 */

export type EstadoGuardado = 'guardando' | 'guardado' | 'error' | null

export interface SituacionDelGuardado {
  /** Hay algo escrito que todavía no llegó al servidor. */
  pendiente: boolean
  /** Hay un guardado en camino. */
  guardando: boolean
  /** El último guardado falló (y no volvió a escribir desde entonces). */
  fallo: boolean
  /** En esta visita ya se guardó algo bien. */
  guardoAlgo: boolean
}

export function estadoDelGuardado({ pendiente, guardando, fallo, guardoAlgo }: SituacionDelGuardado): EstadoGuardado {
  // El error le gana a todo: lo que no se guardó no puede quedar tapado por
  // un «Guardando…» que nunca termina.
  if (fallo) return 'error'
  if (pendiente || guardando) return 'guardando'
  if (guardoAlgo) return 'guardado'
  return null
}
