// Las listas livianas (Ivan, 09/12/2026: se va a cargar una relacionada con
// más de 10.000 productos de Tienda y unos 25.000 de otras cadenas, y la regla
// es «velocidad primero»). La pantalla baja cada lista sin sus productos
// (GET /watchlist?livianas=true) y los de una lista recién al abrirla
// (GET /watchlist/{id}): quedan en memoria mientras dure la página (una
// relacionada, de a páginas: ./paginas.ts). Lo que el
// encabezado de una lista cerrada necesita (cuántos productos, cuántos
// cambiaron desde el día del link) lo cuenta el servidor; si la lista ya se
// bajó, se cuenta acá con sus productos, así queda al día después de sacar
// uno. El buscador de Relacionadas le pregunta al servidor en qué listas está
// lo buscado (backend/app/services/listas_livianas.py).

import { avisaLaLista, cambioAvisado, distintosDeLaLista, type ConAvisos } from './avisos'
import type { ConPrecioAnterior } from './cambios'
import { coincideLaLista, normalizar, type ItemParaFiltrar, type RelacionParaFiltrar } from './relacionados'

/** Lo que cuenta el servidor de cada lista sin bajar sus productos. */
export interface Resumen {
  cantidad_items: number
  cantidad_relaciones: number
  items_sin_relacion: number
}

/** Los productos de una lista ya bajada. */
export interface Bajados<I, R> {
  items: I[]
  relaciones: R[]
}

/**
 * Lo que mandó GET /watchlist?livianas=true, separado en cada lista (sin sus
 * productos) y los productos de las que ya vinieron enteras. Un servidor de
 * antes de este cambio (mientras se actualiza) no conoce `livianas` y manda
 * todas enteras: así la pantalla anda igual, con todas ya bajadas.
 */
export function separarListas<L extends { id: number }, I extends { relacion_id?: number | null }, R>(
  delServidor: (L & Partial<Resumen> & { items?: I[]; relaciones?: R[] })[],
): { listas: (Omit<L, 'items' | 'relaciones'> & Resumen)[]; productos: Record<number, Bajados<I, R>> } {
  const productos: Record<number, Bajados<I, R>> = {}
  const listas = delServidor.map((entera) => {
    const { items, relaciones, ...lista } = entera
    if (!items) return lista as Omit<L, 'items' | 'relaciones'> & Resumen
    productos[entera.id] = { items, relaciones: relaciones ?? [] }
    return {
      ...lista,
      cantidad_items: items.length,
      cantidad_relaciones: (relaciones ?? []).length,
      items_sin_relacion: items.filter((it) => !it.relacion_id).length,
    } as Omit<L, 'items' | 'relaciones'> & Resumen
  })
  return { listas, productos }
}

/** Cuántos productos tiene: los bajados, si se bajó; si no, lo que contó el servidor. */
export function cantidadDeProductos(lista: Resumen, bajados?: { items: unknown[] } | null): number {
  return bajados ? bajados.items.length : lista.cantidad_items
}

/** Cuántos productos de Tienda (relaciones) tiene. */
export function cantidadDeRelaciones(lista: Resumen, bajados?: { relaciones: unknown[] } | null): number {
  return bajados ? bajados.relaciones.length : lista.cantidad_relaciones
}

/** Si tiene productos sin producto de Tienda («Relacionar con Tienda»). */
export function tieneSinRelacion(lista: Resumen, bajados?: { items: { relacion_id?: number | null }[] } | null): boolean {
  return bajados ? bajados.items.some((it) => !it.relacion_id) : lista.items_sin_relacion > 0
}

/** Cuántos productos de la lista cambiaron de precio desde el día del link y
 *  se avisaron (cambioAvisado). Sin bajar la lista, lo que contó el servidor
 *  (GET /watchlist/cambios). Una finalizada no se chequea: ninguno. */
export function cuantosCambiaron(
  lista: ConAvisos & { id: number; estado: string },
  bajados: { items: (ConPrecioAnterior & { relacion_id?: number | null })[] } | null | undefined,
  dia: string | null,
  delServidor: Record<string, number> | null | undefined,
): number {
  if (!dia || lista.estado !== 'activa') return 0
  if (bajados) return bajados.items.filter((it) => cambioAvisado(lista, it, dia)).length
  return delServidor?.[String(lista.id)] ?? 0
}

/** Cuántos productos de Tienda eligieron distinto que la campanita de la lista.
 *  Sin bajarla alcanza con lo que eligió la persona: lo de una relación que ya
 *  no está se borra con ella (backend: preferencias_de_avisos, en cascada). */
export function cuantosDistintos(lista: ConAvisos, bajados?: { relaciones: { id: number }[] } | null): number {
  if (bajados) return distintosDeLaLista(lista, bajados.relaciones)
  const deLaLista = avisaLaLista(lista)
  return Object.values(lista.avisos_relaciones ?? {}).filter((v) => v !== deLaLista).length
}

/** Lo que contestó el servidor al buscar (GET /watchlist/buscar). */
export interface ResultadoDeBusqueda {
  q: string
  listas: { id: number; relaciones: number[]; items: number[] }[]
}

/**
 * Las listas relacionadas que tienen lo buscado (se abren solas): de las ya
 * bajadas, las que lo tienen ahora mismo (se abren mientras se escribe); de
 * las otras, las que dijo el servidor. Sin buscar nada, ninguna.
 */
export function listasConLoBuscado(
  filtro: string,
  delServidor: ResultadoDeBusqueda | null,
  listas: { id: number; bajados: { relaciones: RelacionParaFiltrar[]; items: ItemParaFiltrar[] } | null }[],
): Set<number> {
  const ids = new Set<number>()
  if (!normalizar(filtro)) return ids
  const segunElServidor = new Set((delServidor?.listas ?? []).map((l) => l.id))
  for (const l of listas) {
    if (l.bajados ? coincideLaLista(filtro, l.bajados.relaciones, l.bajados.items) : segunElServidor.has(l.id)) ids.add(l.id)
  }
  return ids
}

/** Cuántas relaciones de una lista sin bajar tienen lo buscado, según el servidor. */
export function relacionesQueCoinciden(id: number, delServidor: ResultadoDeBusqueda | null): number {
  return delServidor?.listas.find((l) => l.id === id)?.relaciones.length ?? 0
}

// La estrellita de Buscar precios («ya seguís este producto»): lo que sigue
// la persona en sus listas propias y activas (GET /watchlist/seguidos), con un
// índice para no recorrer los 25.000 productos por cada fila de la búsqueda.
// Mismo criterio que watchlist_service.py: la misma cadena y sucursal y, si el
// producto tiene código, el mismo código; si no (DIMM y Stienda), el mismo
// nombre sin importar mayúsculas.

export interface Seguido {
  watchlist_id: number
  tienda: string
  sku: string | null
  nombre: string
  sucursal_id?: string | null
}

export interface ProductoParaMatch {
  tienda: string
  sku: string | null
  nombre: string
  sucursal_id?: string | null
}

export interface IndiceDeSeguidos {
  porCodigo: Map<string, Set<number>>
  porNombre: Map<string, Set<number>>
}

const clave = (tienda: string, sucursal: string | null | undefined, valor: string) =>
  JSON.stringify([tienda, sucursal ?? null, valor])

const nombreComparable = (nombre: string) => nombre.trim().toLowerCase()

function sumar(m: Map<string, Set<number>>, k: string, id: number) {
  const ids = m.get(k)
  if (ids) ids.add(id)
  else m.set(k, new Set([id]))
}

export function indiceDeSeguidos(seguidos: Seguido[]): IndiceDeSeguidos {
  const indice: IndiceDeSeguidos = { porCodigo: new Map(), porNombre: new Map() }
  for (const it of seguidos) {
    if (it.sku) sumar(indice.porCodigo, clave(it.tienda, it.sucursal_id, it.sku), it.watchlist_id)
    sumar(indice.porNombre, clave(it.tienda, it.sucursal_id, nombreComparable(it.nombre)), it.watchlist_id)
  }
  return indice
}

/** En qué listas ya está el producto. */
export function listasQueLoSiguen(indice: IndiceDeSeguidos, producto: ProductoParaMatch): Set<number> {
  const ids = producto.sku
    ? indice.porCodigo.get(clave(producto.tienda, producto.sucursal_id, producto.sku))
    : indice.porNombre.get(clave(producto.tienda, producto.sucursal_id, nombreComparable(producto.nombre)))
  return new Set(ids ?? [])
}
