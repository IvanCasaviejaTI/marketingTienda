// Los productos que cambiaron de precio (Ivan, 07/12/2026: «todos los
// productos que cambiaron de precio los voy a mostrar arriba»). El mail del
// resumen de precios y los avisos de la campanita abren
// /precios/listas?cambios=2026-12-07; la pantalla pone primero y marca lo
// que cambió desde ese día (de Uruguay). El día lo arma el backend en
// app/services/avisos_por_mail.py (destino_de_precios).

const ZONA = 'America/Montevideo'

/** El día de Uruguay de un momento, «2026-12-07» (null si no es una fecha). */
export function diaUy(momento: string | Date): string | null {
  const d = typeof momento === 'string' ? new Date(momento) : momento
  if (Number.isNaN(d.getTime())) return null
  const partes = new Intl.DateTimeFormat('en-US', { timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit' })
    .formatToParts(d)
  const parte = (tipo: string) => partes.find((p) => p.type === tipo)?.value ?? ''
  return `${parte('year')}-${parte('month')}-${parte('day')}`
}

/** El día que vino en el link, si es un día («2026-12-07»); si no, null. */
export function diaDelLink(valor: string | null | undefined): string | null {
  return valor && /^\d{4}-\d{2}-\d{2}$/.test(valor) ? valor : null
}

/** El aviso único de la campanita (Ivan, 28/12/2026: «una notificación única
 *  que me lleva a una lista de productos formada por esa notificación»): su
 *  referencia es «de-hasta», la primera y la última fila que junta
 *  (backend/app/services/aviso_de_precios.py). null si no es una. */
export function rangoDelAviso(ref: string | null | undefined): { de: number; hasta: number } | null {
  const m = /^(\d{1,10})-(\d{1,10})$/.exec(ref ?? '')
  if (!m) return null
  const [de, hasta] = [Number(m[1]), Number(m[2])]
  return de > 0 && hasta >= de ? { de, hasta } : null
}

/** A dónde lleva ese aviso: la lista con sus productos y nada más. */
export function destinoDelAviso(ref: string | null | undefined): string {
  const r = rangoDelAviso(ref)
  return r ? `/precios/listas/cambios?aviso=${r.de}-${r.hasta}` : '/precios/listas'
}

/** «07/12», para mostrarlo. */
export function diaCorto(dia: string): string {
  const [, mes, d] = dia.split('-')
  return `${d}/${mes}`
}

export interface ConPrecioAnterior {
  precio_actual: number | null
  moneda?: string
  /** El precio de antes del último cambio y desde cuándo rige el nuevo. */
  antes?: { precio: number; moneda?: string; desde: string | null } | null
}

/** Si el precio pasó de pesos a dólares o al revés. Sin el dato de alguna de
 *  las dos, la misma. */
export function cambioDeMoneda(antes: string | null | undefined, ahora: string | null | undefined): boolean {
  return !!antes && !!ahora && antes !== ahora
}

/** Si el precio del producto cambió desde ese día (de Uruguay). */
export function cambioDesde(it: ConPrecioAnterior, dia: string): boolean {
  const antes = it.antes
  if (!antes?.desde || it.precio_actual === null) return false
  if (antes.precio === it.precio_actual && (antes.moneda ?? it.moneda) === it.moneda) return false
  const cuando = diaUy(antes.desde)
  return cuando !== null && cuando >= dia
}

/**
 * Lo que se le manda al servidor para reactivar una lista finalizada (Ivan,
 * 08/12/2026: la finalizó sin querer). Si su fecha de fin ya pasó, queda sin
 * límite: si no, el chequeo diario la volvería a finalizar esa misma noche.
 */
export function alReactivar(
  fechaFin: string | null,
  ahora: Date = new Date(),
): { estado: 'activa'; fecha_fin?: null } {
  const hoy = diaUy(ahora)
  return fechaFin && hoy && fechaFin.slice(0, 10) < hoy ? { estado: 'activa', fecha_fin: null } : { estado: 'activa' }
}

/** Primero los que cumplen, cada grupo en el orden que tenía. */
export function primero<T>(xs: T[], va: (x: T) => boolean): T[] {
  return [...xs.filter(va), ...xs.filter((x) => !va(x))]
}
