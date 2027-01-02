/**
 * «Buscar pares de una lista de SKUs» (Ivan, 09/12/2026): lo que no es
 * pantalla (components/precios/BuscarPares.tsx). El servidor:
 * backend/app/services/pares_de_skus.py y POST /relacionados/pares.
 *
 * - Se pegan SKUs de Tienda Inglesa (uno por línea, o separados por coma o
 *   espacio) o se suman con el buscador de productos de Tienda: hasta
 *   TOPE_SKUS.
 * - La pantalla los manda de a UNO por pedido («Buscar gemelos» de un solo
 *   SKU ya le pide mucho al servidor): cada uno es su propia transacción.
 *   Se ve «Buscando 30 de 150…», con Cancelar y, si uno falla, Retomar desde
 *   ese (volver a mandar uno que ya quedó no duplica nada).
 * - Al final, el resumen: «N pares confirmados, M para revisar, K sin par».
 * - Debajo de cada producto, lo que la base viva conoce y la búsqueda no
 *   sumó (02/01/2027), con «Es el mismo» y «No es»: nunca entra solo.
 *
 * Pruebas: lib/precios/pares.test.ts (npm run test:precios).
 */

import type { SugerenciaDeLaBase } from './sugerencias'

/** Lo mismo que TOPE_SKUS en backend/app/services/pares_de_skus.py. */
export const TOPE_SKUS = 500

export interface SkusLeidos {
  /** Los nuevos, en el orden en que vinieron. */
  skus: string[]
  /** Lo que no es un SKU (solo números), para avisar. */
  noSonSkus: string[]
  /** Los que no entraron por el tope. */
  sobran: number
}

/** El SKU como lo guarda el catálogo: «034888» es el 34888. */
export function normalizarSku(texto: string): string {
  const limpio = texto.trim()
  return /^\d+$/.test(limpio) ? limpio.replace(/^0+(?=\d)/, '') : limpio
}

/**
 * Los SKUs de lo pegado (uno por línea, o separados por coma, punto y coma,
 * tabulación o espacio): solo números, sin repetir y sin los que ya están
 * (`yaEstan`), hasta completar `tope` con los que ya estaban.
 */
export function leerSkus(texto: string, yaEstan: string[] = [], tope = TOPE_SKUS): SkusLeidos {
  const vistos = new Set(yaEstan)
  const skus: string[] = []
  const noSonSkus: string[] = []
  let sobran = 0
  for (const pedazo of texto.split(/[\s,;]+/)) {
    if (!pedazo) continue
    const sku = normalizarSku(pedazo)
    if (!/^\d+$/.test(sku)) {
      if (!noSonSkus.includes(pedazo)) noSonSkus.push(pedazo)
      continue
    }
    if (vistos.has(sku)) continue
    vistos.add(sku)
    if (yaEstan.length + skus.length >= tope) sobran++
    else skus.push(sku)
  }
  return { skus, noSonSkus, sobran }
}

/** «Pares 09/12»: el nombre de la lista por defecto, con el día de hoy en Montevideo. */
export function nombrePorDefecto(ahora: Date = new Date()): string {
  const partes = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'America/Montevideo', day: '2-digit', month: '2-digit',
  }).formatToParts(ahora)
  const de = (tipo: string) => partes.find(p => p.type === tipo)?.value ?? ''
  return `Pares ${de('day')}/${de('month')}`
}

export type EstadoDelSku = 'copiado' | 'buscado' | 'ya_estaba' | 'no_esta'

/** Lo que contesta el servidor por cada SKU (POST /relacionados/pares). */
export interface ResultadoDelSku {
  sku: string
  /** null mientras la lista no exista (el primer SKU que se guarda la crea). */
  watchlist_id: number | null
  lista_nombre: string
  estado: EstadoDelSku
  relacion_id: number | null
  confirmados: number
  revisar: number
  sin_par: boolean
  /** Las cadenas que no contestaron a tiempo (solo si se buscó en vivo). */
  sin_tiempo: string[]
  /** Lo que la base viva conoce de ese producto y la relación no tiene (02/01/2027): para confirmarlo acá con «Es
   *  el mismo» o «No es»; nunca entra solo. */
  de_la_base?: SugerenciaDeLaBase[]
  /** (De la pantalla, no del servidor.) Cuántos de la base confirmó la persona después de la búsqueda. */
  sumadas?: number
}

/** Cómo quedó un SKU, con lo que la persona confirmó de la base: los pares confirmados, para revisar y si quedó sin
 *  par. */
export function comoQuedo(x: ResultadoDelSku): { confirmados: number; revisar: number; sinPar: boolean } {
  const sumadas = x.sumadas ?? 0
  return { confirmados: x.confirmados + sumadas, revisar: x.revisar, sinPar: x.sin_par && sumadas === 0 }
}

/** El SKU sin esa propuesta de la base (la persona dijo que es, `confirmada`, o que no es). */
export function sinUnaDeLaBase(x: ResultadoDelSku, id: string, confirmada: boolean): ResultadoDelSku {
  return {
    ...x,
    de_la_base: (x.de_la_base ?? []).filter((s) => s.id !== id),
    sumadas: (x.sumadas ?? 0) + (confirmada ? 1 : 0),
  }
}

/** El resumen de la corrida con lo que la persona hizo con la base en cada SKU (`filas`, lo último de cada uno):
 *  lo confirmado suma a los pares confirmados (y el que estaba sin par deja de estarlo) y `deLaBase` es lo que
 *  queda por mirar. Va aparte de la corrida, que sigue su cuenta mientras busca. */
export function conLoDeLaBase(r: Resumen, filas: ResultadoDelSku[]): Resumen & { deLaBase: number } {
  let confirmados = r.confirmados
  let sinPar = r.sinPar
  let deLaBase = 0
  for (const x of filas) {
    const sumadas = x.sumadas ?? 0
    confirmados += sumadas
    if (x.sin_par && sumadas > 0) sinPar -= 1
    deLaBase += x.de_la_base?.length ?? 0
  }
  return { ...r, confirmados, sinPar, deLaBase }
}

export interface Resumen {
  confirmados: number
  revisar: number
  /** Productos que quedaron en la lista sin ningún par. */
  sinPar: number
  /** Productos que ya tenían pares confirmados: se copiaron sin buscar. */
  copiados: number
  /** Productos que se buscaron en vivo. */
  buscados: number
  /** Productos que la lista ya tenía con pares: no se tocaron. */
  yaEstaban: number
  /** SKUs que no están en el catálogo de Tienda. */
  noEstan: number
  /** Las cadenas que alguna vez no contestaron, sin repetir. */
  noContestaron: string[]
}

export const RESUMEN_VACIO: Resumen = {
  confirmados: 0, revisar: 0, sinPar: 0, copiados: 0, buscados: 0, yaEstaban: 0, noEstan: 0, noContestaron: [],
}

/** El resumen con un SKU más. */
export function sumar(r: Resumen, x: ResultadoDelSku): Resumen {
  return {
    confirmados: r.confirmados + x.confirmados,
    revisar: r.revisar + x.revisar,
    sinPar: r.sinPar + (x.sin_par ? 1 : 0),
    copiados: r.copiados + (x.estado === 'copiado' ? 1 : 0),
    buscados: r.buscados + (x.estado === 'buscado' ? 1 : 0),
    yaEstaban: r.yaEstaban + (x.estado === 'ya_estaba' ? 1 : 0),
    noEstan: r.noEstan + (x.estado === 'no_esta' ? 1 : 0),
    noContestaron: Array.from(new Set([...r.noContestaron, ...x.sin_tiempo])),
  }
}

/** Una búsqueda en marcha, cortada o cancelada: los SKUs, cuántos ya
 *  quedaron, a qué lista (la primera respuesta da su número) y lo que llevan. */
export interface Corrida {
  skus: string[]
  hechos: number
  lista: string
  listaId: number | null
  resumen: Resumen
}

export function empezar(skus: string[], lista: string, noEstan = 0): Corrida {
  return { skus, hechos: 0, lista: lista.trim(), listaId: null, resumen: { ...RESUMEN_VACIO, noEstan } }
}

/** El próximo SKU a mandar, o null si ya están todos. */
export function siguiente(c: Corrida): string | null {
  return c.hechos < c.skus.length ? c.skus[c.hechos] : null
}

/** Lo que se le manda al servidor por el próximo: a la lista por su número
 *  si ya existe; si no, por su nombre. */
export function pedido(c: Corrida, sku: string): { sku: string; watchlist_id: number | null; lista: string } {
  return { sku, watchlist_id: c.listaId, lista: c.lista }
}

/** La corrida con la respuesta del SKU que se mandó. */
export function conRespuesta(c: Corrida, x: ResultadoDelSku): Corrida {
  return {
    ...c,
    hechos: c.hechos + 1,
    listaId: x.watchlist_id ?? c.listaId,
    lista: x.watchlist_id ? x.lista_nombre : c.lista,
    resumen: sumar(c.resumen, x),
  }
}

/** Si la búsqueda terminó: todos los SKUs mandados. */
export function terminada(c: Corrida): boolean {
  return c.hechos >= c.skus.length
}

/** Cuánto esperar antes de volver a mandar el mismo SKU si el servidor pidió
 *  esperar (429): lo que dice Retry-After, entre 2 y 30 segundos; si no
 *  dice, 5 segundos por cada intento. */
export function esperaTras429(retryAfter: string | null | undefined, intento: number): number {
  const segundos = Number(retryAfter)
  if (Number.isFinite(segundos) && segundos > 0) return Math.min(30, Math.max(2, segundos)) * 1000
  return Math.min(30, 5 * intento) * 1000
}
