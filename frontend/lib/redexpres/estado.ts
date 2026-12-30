/**
 * En qué situación está el pedido del mes que se está mirando (H-009, H-020).
 * Sin imports de fuera de lib/redexpres: lo compila test:redexpres con tsc sin
 * los alias de Next.
 */

export interface MesPedido { year: number; month: number }

/**
 * - sinMeses: marketing todavía no abrió ningún mes.
 * - mesNoAbierto: hay meses, pero el que se mira (o ninguno elegido) no está abierto.
 * - confirmado: el pedido del local ya se confirmó y no se puede cambiar.
 * - abierto: se puede cargar.
 */
export type EstadoPedido = 'sinMeses' | 'mesNoAbierto' | 'confirmado' | 'abierto'

/** El mes está abierto (diciembre 2026 no es diciembre 2027). */
export function mesExiste(meses: MesPedido[], m: MesPedido): boolean {
  return meses.some((x) => x.year === m.year && x.month === m.month)
}

export function estadoDelPedido(
  meses: MesPedido[],
  seleccionado: MesPedido | null,
  fila?: { confirmado: boolean } | null,
): EstadoPedido {
  if (meses.length === 0) return 'sinMeses'
  if (!seleccionado || !mesExiste(meses, seleccionado)) return 'mesNoAbierto'
  if (fila?.confirmado) return 'confirmado'
  return 'abierto'
}

/**
 * El mes que pide el link de un aviso («?mes=2026-12»): ese, si está abierto;
 * si no (o no viene), el último abierto, como siempre (H-099, 01/12/2026).
 */
export function mesParaAbrir(meses: MesPedido[], pedido: string | null | undefined): MesPedido | null {
  const m = /^(\d{4})-(\d{2})$/.exec(pedido ?? '')
  if (m) {
    const elegido = { year: Number(m[1]), month: Number(m[2]) }
    if (mesExiste(meses, elegido)) return elegido
  }
  return meses.length ? meses[meses.length - 1] : null
}

/**
 * Un mes que ya pasó (antes del mes en curso). Sin abrir, al local no se le
 * dice «Marketing todavía no abrió…» sino que ese mes no hubo pedido.
 */
export function esMesPasado(m: MesPedido, hoy: MesPedido): boolean {
  return m.year * 12 + m.month < hoy.year * 12 + hoy.month
}

/**
 * Qué mes se está mirando respecto del mes en curso (H-191): «Mi pedido» abre
 * en el último mes abierto (H-099), que puede no ser el de hoy, y hay que
 * decirlo con palabras para que el local sepa qué pedido está cargando.
 */
export type CuandoEsElMes = 'pasado' | 'actual' | 'proximo'

export function cuandoEsElMes(m: MesPedido, hoy: MesPedido): CuandoEsElMes {
  const dif = m.year * 12 + m.month - (hoy.year * 12 + hoy.month)
  return dif < 0 ? 'pasado' : dif === 0 ? 'actual' : 'proximo'
}
