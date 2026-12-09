// Una lista relacionada se mira por páginas (Ivan, 09/12/2026). Abrir
// «Piloto relacionados» (11.722 productos de Tienda y 32.740 de las cadenas)
// la bajaba entera y tiró la API: el servidor la armaba toda en memoria. Ahora
// la pantalla le pide al servidor solo lo que muestra (GET
// /watchlist/{id}/pagina): el servidor busca, filtra y ordena en la base
// (backend/app/services/lista_por_paginas.py) igual que relacionesALaVista
// (./relacionados.ts), que es lo que hacía acá con la lista entera; la prueba
// de los dos lados es el mismo archivo, paginas.contrato.json.
//
// La pantalla sigue mostrando de a POR_PAGINA productos de Tienda y le pide
// al servidor de a POR_PEDIDO (cinco páginas): pasar a la de al lado casi
// nunca espera. «Bajar relaciones (Excel)» pide de a POR_PARTE_DEL_EXCEL y lo
// arma acá, en el navegador, como siempre.

import type { VistaRelaciones } from './relacionados'

/** Productos de Tienda por página de la pantalla (Ivan, 03/12/2026: «mostrame de a 10 y si son más, paginación»). */
export const POR_PAGINA = 10
/** Los que se le piden al servidor de una vez: cinco páginas de la pantalla. */
export const POR_PEDIDO = 50
/** «Bajar relaciones (Excel)» se pide de a tantos productos de Tienda. */
export const POR_PARTE_DEL_EXCEL = 500
/** «Mi surtido» se pide entera (para «¿Dónde conviene comprar?») hasta esta cantidad de productos. */
export const TOPE_SURTIDO_ENTERO = 500

/** Lo que se le manda al servidor (los rangos y las cadenas, separados por comas). */
export interface PedidoDePagina {
  pagina: number
  por_pagina: number
  q?: string
  rangos?: string
  orden?: string
  cadenas?: string
  cambios?: string
  para?: 'pantalla' | 'excel'
}

/** Una cadena de la lista: cuántos productos de Tienda tienen par ahí y cuántos productos tiene la lista ahí. */
export interface CadenaDeLaLista {
  tienda: string
  productos: number
  items: number
}

/** Lo que contesta el servidor. */
export interface PaginaDeRelaciones<R, I> {
  watchlist_id: number
  /** La página que mandó (la última, si la pedida ya no existe). */
  pagina: number
  por_pagina: number
  paginas: number
  /** Cuántos productos de Tienda se ven con esa búsqueda y esos filtros. */
  total: number
  relaciones: R[]
  /** Los productos de las cadenas de esas relaciones. */
  items: I[]
  // Para la pantalla (no en el Excel):
  cadenas?: CadenaDeLaLista[]
  /** Los productos sin producto de Tienda (los primeros: ver items_sin_relacion). */
  sueltos?: I[]
  cantidad_items?: number
  cantidad_relaciones?: number
  items_sin_relacion?: number
}

/** Lo que se le pide al servidor para ver la lista así (sin la página): lo
 *  vacío no se manda. */
export function pedidoDeLaVista(
  filtro: string, vista: VistaRelaciones, cambiosDesde: string | null,
): Omit<PedidoDePagina, 'pagina' | 'por_pagina'> {
  const pedido: Omit<PedidoDePagina, 'pagina' | 'por_pagina'> = {}
  if (filtro.trim()) pedido.q = filtro.trim()
  if (vista.rangos.length) pedido.rangos = vista.rangos.join(',')
  if (vista.orden !== 'como_siempre') pedido.orden = vista.orden
  if (vista.cadenas?.length) pedido.cadenas = vista.cadenas.join(',')
  if (cambiosDesde) pedido.cambios = cambiosDesde
  return pedido
}

/** Una clave por cada forma de ver la lista: si cambia, se vuelve a la primera página. */
export function claveDeLaVista(filtro: string, vista: VistaRelaciones, cambiosDesde: string | null): string {
  return JSON.stringify([filtro.trim(), vista.rangos, vista.orden, vista.cadenas ?? [], cambiosDesde ?? ''])
}

/** Las páginas de la pantalla para tantos productos de Tienda (al menos una). */
export function paginasDe(total: number, porPagina = POR_PAGINA): number {
  return Math.max(1, Math.ceil(total / porPagina))
}

/** En qué pedido al servidor está una página de la pantalla (desde 1) y desde
 *  qué lugar de ese pedido empieza. */
export function pedidoDe(pagina: number): { pedido: number; desde: number } {
  const antes = (Math.max(1, pagina) - 1) * POR_PAGINA
  return { pedido: Math.floor(antes / POR_PEDIDO) + 1, desde: antes % POR_PEDIDO }
}

/** Las cadenas como las muestra la barra de «Cadenas» (cadenasDeLaLista de
 *  ./relacionados.ts): las que tienen algún producto de Tienda con par, de
 *  más a menos y, a igual cantidad, por nombre. */
export function cadenasDeLaBarra(cadenas: CadenaDeLaLista[]): { tienda: string; productos: number }[] {
  return cadenas
    .filter((c) => c.productos > 0)
    .map(({ tienda, productos }) => ({ tienda, productos }))
    .sort((a, b) => b.productos - a.productos || a.tienda.localeCompare(b.tienda))
}

/**
 * Todas las páginas de una forma de ver la lista, en orden (para el Excel):
 * una detrás de otra, avisando cuántas van. Si la lista cambia mientras
 * tanto, un producto de Tienda que se corrió de página no sale dos veces.
 */
export async function todasLasPaginas<R extends { id: number }, I extends { id: number }>(
  pedir: (pagina: number) => Promise<{ paginas: number; relaciones: R[]; items: I[] }>,
  alAvanzar?: (hechas: number, total: number) => void,
): Promise<{ relaciones: R[]; items: I[] }> {
  const relaciones: R[] = []
  const items: I[] = []
  const vistas = new Set<number>()
  const itemsVistos = new Set<number>()
  let paginas = 1
  for (let pagina = 1; pagina <= paginas; pagina++) {
    const parte = await pedir(pagina)
    paginas = parte.paginas
    for (const r of parte.relaciones) {
      if (vistas.has(r.id)) continue
      vistas.add(r.id)
      relaciones.push(r)
    }
    for (const it of parte.items) {
      if (itemsVistos.has(it.id)) continue
      itemsVistos.add(it.id)
      items.push(it)
    }
    alAvanzar?.(pagina, paginas)
  }
  return { relaciones, items }
}
