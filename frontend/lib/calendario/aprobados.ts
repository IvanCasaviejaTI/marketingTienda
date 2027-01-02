/**
 * Lo aprobado, al Drive (0143, 01/01/2027). Ivan: «Cuando nosotros aprobamos
 * una imagen, que se guarde automáticamente en el Drive. Se debe crear la
 * carpeta con el nombre de la acción si no está creada ya (…) Adentro de esa
 * carpeta ordenaríamos con subcarpetas: Banners, RRSS, etc.»
 *
 * Dos cosas de la pantalla, puras (sin React ni la red):
 *
 * 1. Qué originales viajan al entregar (y al sumar archivos). El servidor
 *    recibía de cada imagen suelta solo la vista previa de 1600 px; lo que se
 *    guarda en el Drive es el ORIGINAL, así que viaja también, hasta 25 MB
 *    cada uno y mientras el envío entero quede por debajo de unos 90 MB (lo
 *    que pasa por el camino hasta el servidor). Lo que no entra va sin el
 *    original y se dice antes de mandar: si se aprueba, Tienda se lo pide a
 *    la agencia. El servidor controla lo mismo (MAX_BYTES_ORIGINAL y
 *    MAX_BYTES_ORIGINALES en app/services/entregas.py).
 * 2. Lo que dice «Ver lo aprobado en el Drive» en la ficha de la acción y en
 *    la tarjeta (solo el equipo: la agencia no ve el link).
 *
 *     npm run test:calendario   (aprobados.test.ts)
 */

/** Hasta cuánto pesa el original de una imagen suelta que viaja. */
export const MAX_BYTES_ORIGINAL = 25 * 1024 * 1024
/** Lo más que pesa un envío entero con sus originales. */
export const MAX_BYTES_DEL_ENVIO = 90 * 1024 * 1024

export type ConOriginal = { original?: Blob | null; deZip?: number | null }

/** Qué originales viajan, en el orden de las imágenes. Los de las sueltas (lo
 *  que salió de un ZIP no: el ZIP es su original), de hasta 25 MB, mientras
 *  el envío entero quede por debajo de MAX_BYTES_DEL_ENVIO. `resto`: lo que
 *  pesa el envío sin ellos (las vistas previas, el ZIP, el texto). Pura. */
export function originalesQueViajan(imagenes: readonly ConOriginal[], resto: number): boolean[] {
  let lugar = MAX_BYTES_DEL_ENVIO - Math.max(0, resto)
  return imagenes.map(im => {
    const o = im.deZip == null ? im.original : null
    if (!o || o.size <= 0 || o.size > MAX_BYTES_ORIGINAL || o.size > lugar) return false
    lugar -= o.size
    return true
  })
}

/** Lo que se le dice a quien manda si alguna suelta va sin el original, o
 *  null si van todos. Pura. */
export function avisoDeOriginales(imagenes: readonly ConOriginal[], viajan: readonly boolean[]): string | null {
  const sin = imagenes.filter((im, i) => im.deZip == null && !viajan[i]).length
  if (sin === 0) return null
  return sin === 1
    ? 'Una imagen va sin el original (pesa más de 25 MB o no entra en el envío): si se aprueba, Tienda te la va a pedir.'
    : `${sin} imágenes van sin el original (pesan más de 25 MB o no entran en el envío): si se aprueban, Tienda te las va a pedir.`
}

// ---------------------------------------------------------------------------
// «Ver lo aprobado en el Drive»
// ---------------------------------------------------------------------------

export type CuentaDeLoAprobado = {
  archivados: number
  pendientes: number
  fallidos: number
  /** Los que no tienen el original (una imagen de antes, una de más de 25 MB): sus nombres. */
  sinOriginal: string[]
}

/** Lo que contesta el servidor (GET /calendario/barras/{id}/aprobados o
 *  /calendario/tareas/{id}/aprobados). `link` en null mientras no se guardó
 *  nada: la carpeta se crea con el primer archivo aprobado. `tarea`: lo de la
 *  tarjeta (solo desde la tarjeta). */
export type EstadoDeLoAprobado = CuentaDeLoAprobado & {
  link: string | null
  carpeta: string | null
  tarea?: CuentaDeLoAprobado
}

export type BotonDeLoAprobado = {
  /** Lo que abre el botón (en otra pestaña), o null si todavía no hay nada guardado. */
  link: string | null
  /** «Ciberlunes 2026»: la carpeta, para el título del link. */
  carpeta: string | null
  /** Las líneas de abajo: «12 archivos», «Guardando 2 en el Drive…»… */
  detalle: string[]
  /** Si alguna línea pide hacer algo (sin el original, no se pudo guardar). */
  atencion: boolean
}

const archivos = (n: number) => (n === 1 ? '1 archivo' : `${n} archivos`)

/** Lo que muestra el botón, o null si no hay nada que mostrar. En la ficha de
 *  la acción, lo de toda la acción; en la tarjeta (`deLaTarjeta`), lo de esa
 *  tarjeta (el link es el de la carpeta de la acción). Pura. */
export function botonDeLoAprobado(e: EstadoDeLoAprobado | null | undefined, deLaTarjeta = false): BotonDeLoAprobado | null {
  if (!e) return null
  const c: CuentaDeLoAprobado = deLaTarjeta ? (e.tarea ?? { archivados: 0, pendientes: 0, fallidos: 0, sinOriginal: [] }) : e
  const sin = c.sinOriginal.length
  if (c.archivados + c.pendientes + c.fallidos + sin === 0) return null
  const detalle: string[] = []
  if (c.archivados > 0) detalle.push(deLaTarjeta ? `${archivos(c.archivados)} de esta tarjeta` : archivos(c.archivados))
  if (c.pendientes > 0) detalle.push(`Guardando ${c.pendientes} en el Drive…`)
  if (c.fallidos > 0) {
    detalle.push(c.fallidos === 1
      ? '1 no se pudo guardar: avisale a quien administra'
      : `${c.fallidos} no se pudieron guardar: avisale a quien administra`)
  }
  if (sin > 0) detalle.push(`${sin} sin el original: pedíselo a la agencia`)
  return { link: e.link, carpeta: e.carpeta, detalle, atencion: c.fallidos > 0 || sin > 0 }
}

/** Si conviene volver a preguntar en un rato: hay algo guardándose. Pura. */
export function sigueGuardando(e: EstadoDeLoAprobado | null | undefined, deLaTarjeta = false): boolean {
  if (!e) return false
  return ((deLaTarjeta ? e.tarea?.pendientes : e.pendientes) ?? 0) > 0
}
