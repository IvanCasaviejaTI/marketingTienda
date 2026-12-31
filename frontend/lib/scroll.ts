/**
 * Traer algo a la vista moviendo solo la caja que se desliza (H-149,
 * 07/12/2026).
 *
 * Por qué no `scrollIntoView`: mueve TODAS las cajas de arriba que se pueden
 * correr, también las de `overflow: hidden` (con el dedo no se deslizan, por
 * código sí). En el teléfono la tarjeta es una hoja fija de pantalla entera
 * con `overflow-hidden`: tocar «1 marca en la imagen» la dejaba corrida 223 px
 * (lo midió Sofía y lo confirmó Bruno) y sin forma de volverla a 0: se perdían
 * el encabezado, «Volver a mandar» y la ✕, y abajo quedaba un hueco en blanco.
 *
 * Acá se busca la caja más cercana que de verdad se desliza (`overflow-y`
 * `auto` o `scroll`) y se mueve solo esa. Si no hay ninguna, la página.
 */

import { corrimientoParaVer } from '@/lib/calendario/celular'

export type Bloque = 'start' | 'center'

/** Aire arriba al llevar algo al principio, para que no quede pegado al borde. */
const AIRE = 16

/** La caja más cercana (de los padres de `el`) que se desliza. */
function cajaQueSeDesliza(el: HTMLElement): HTMLElement | null {
  for (let c = el.parentElement; c; c = c.parentElement) {
    const { overflowY } = getComputedStyle(c)
    if ((overflowY === 'auto' || overflowY === 'scroll') && c.scrollHeight > c.clientHeight) return c
  }
  return null
}

export function llevarALaVista(el: HTMLElement | null | undefined, { bloque = 'start' }: { bloque?: Bloque } = {}): void {
  if (!el) return
  const caja = cajaQueSeDesliza(el) ?? (document.scrollingElement as HTMLElement | null)
  if (!caja) return
  const r = el.getBoundingClientRect()
  // La página entera: su borde de arriba es el de la ventana.
  const arriba = caja === document.scrollingElement ? 0 : caja.getBoundingClientRect().top
  const desde = r.top - arriba
  const corrimiento = bloque === 'center'
    ? desde - (caja.clientHeight - r.height) / 2
    : desde - AIRE
  caja.scrollTo({ top: Math.max(0, caja.scrollTop + corrimiento), behavior: 'smooth' })
}

/**
 * Que algo que acaba de aparecer abajo de todo (el «Escribiste 502 y el
 * máximo es 100» de Mi pedido) no quede tapado por la barra de abajo del
 * teléfono ni por el teclado (QA del 31/12/2026, a 390 px). Si ya se ve, no se
 * mueve nada; si no, la caja que se desliza baja lo justo. En la notebook la
 * barra no está y casi nunca hace falta.
 */
export function llevarSobreLaBarra(el: HTMLElement | null | undefined): void {
  if (!el) return
  const caja = cajaQueSeDesliza(el) ?? (document.scrollingElement as HTMLElement | null)
  if (!caja) return
  const r = el.getBoundingClientRect()
  let borde = window.innerHeight
  // Con el teclado abierto, lo que se ve termina donde empieza el teclado.
  const vv = window.visualViewport
  if (vv) borde = Math.min(borde, vv.offsetTop + vv.height)
  const barra = document.querySelector<HTMLElement>('[data-barra-de-abajo]')
  const rb = barra?.getBoundingClientRect()
  if (rb && rb.height > 0) borde = Math.min(borde, rb.top)
  const arriba = caja === document.scrollingElement ? 0 : caja.getBoundingClientRect().top
  const bajar = corrimientoParaVer(r.top, r.bottom, arriba, borde)
  if (bajar > 0) caja.scrollTo({ top: caja.scrollTop + bajar, behavior: 'smooth' })
}
