// «Solo este producto» y «Comparar con Tienda Inglesa» en Buscar precios
// (Ivan, 03/12/2026): lo que no es pantalla. El backend decide qué es el mismo
// producto (backend/app/services/mismo_producto.py); acá se arma lo que se le
// manda y se aplica lo que contesta.

/** Lo mínimo de una fila de resultados que hace falta acá. */
export interface FilaPrecio {
  tienda: string
  nombre: string | null
  precio: number | null
  moneda: string | null
  marca: string | null
  barcode: string | null
  sucursal_id: string | null
  url: string
}

export interface Publicacion {
  tienda: string
  nombre: string
  marca: string | null
  barcode: string | null
}

/** La clave de un producto en una cadena (el mismo en todas sus sucursales). */
export function claveDe(f: { tienda: string; nombre: string | null }): string {
  return `${f.tienda}::${f.nombre ?? ''}`
}

/** Lo que trajo la búsqueda, uno por cadena y nombre: no hace falta mandar
 *  cada sucursal (GDU trae miles de filas para «coca cola»). */
export function candidatosDe(filas: FilaPrecio[]): Publicacion[] {
  const vistos = new Map<string, Publicacion>()
  for (const f of filas) {
    if (!f.nombre) continue
    const clave = claveDe(f)
    const ya = vistos.get(clave)
    if (!ya) vistos.set(clave, { tienda: f.tienda, nombre: f.nombre, marca: f.marca, barcode: f.barcode })
    else if (!ya.barcode && f.barcode) ya.barcode = f.barcode
  }
  return Array.from(vistos.values())
}

/** La lista de «Solo este producto»: las filas de la búsqueda que son ese
 *  producto, más lo nuevo que encontró buscando en las cadenas que faltaban
 *  (sin repetir una sucursal que ya estaba). */
export function soloLasCoincidencias<T extends FilaPrecio>(
  filas: T[],
  coincidencias: { tienda: string; nombre: string }[],
  nuevos: T[],
): T[] {
  const claves = new Set(coincidencias.map(claveDe))
  const lista = filas.filter((f) => claves.has(claveDe(f)))
  const yaEstan = new Set(lista.map((f) => `${claveDe(f)}::${f.sucursal_id ?? ''}::${f.url}`))
  for (const n of nuevos) {
    const k = `${claveDe(n)}::${n.sucursal_id ?? ''}::${n.url}`
    if (!yaEstan.has(k)) {
      yaEstan.add(k)
      lista.push(n)
    }
  }
  return lista
}

/** Los códigos de barras de lo que es el mismo producto, sin repetir. */
export function codigosDe(filas: FilaPrecio[]): string[] {
  return Array.from(new Set(filas.map((f) => (f.barcode ?? '').trim()).filter(Boolean))).slice(0, 50)
}

/** El precio de Tienda Inglesa que cuenta: la oferta si hay, si no el regular. */
export function precioActualTi(p: { precio: number | null; oferta: number | null }): number | null {
  return p.oferta ?? p.precio
}

export interface Cotizacion {
  compra: number
  venta: number
}

/** Un precio en otra moneda, con la cotización del BROU: de dólares a pesos
 *  con la venta, de pesos a dólares con la compra (igual que el gráfico). */
export function convertir(precio: number, de: string, a: string, cot: Cotizacion | null): number | null {
  if (de === a) return precio
  if (!cot) return null
  if (de === 'USD' && a === 'UYU') return precio * cot.venta
  if (de === 'UYU' && a === 'USD') return precio / cot.compra
  return null
}

/** Cuánto más cara (+) o más barata (−) está la cadena que Tienda Inglesa, en
 *  %. null si no se puede comparar (sin precio, o monedas distintas sin
 *  cotización). */
export function diferenciaConTi(
  precio: number | null,
  moneda: string | null,
  precioTi: number | null,
  monedaTi: string,
  cot: Cotizacion | null,
): number | null {
  if (precio === null || precioTi === null || precioTi <= 0) return null
  const enMonedaTi = convertir(precio, moneda ?? 'UYU', monedaTi, cot)
  if (enMonedaTi === null) return null
  return ((enMonedaTi - precioTi) / precioTi) * 100
}

/** «+8 %», «−3 %» (con el signo menos de verdad) o «0 %». */
export function textoDiferencia(pct: number): string {
  const redondo = Math.round(pct)
  if (redondo === 0) return '0 %'
  return redondo > 0 ? `+${redondo} %` : `−${Math.abs(redondo)} %`
}

/** Si en la lista hay precios en otra moneda que la de Tienda Inglesa (para
 *  pedir la cotización solo cuando hace falta). */
export function hayOtraMoneda(filas: FilaPrecio[], monedaTi: string): boolean {
  return filas.some((f) => f.precio !== null && (f.moneda ?? 'UYU') !== monedaTi)
}

/** Si hay precios en más de una moneda (pesos y dólares): para ordenarlos
 *  hace falta la cotización. */
export function hayVariasMonedas(filas: { precio: number | null; moneda: string | null }[]): boolean {
  return new Set(filas.filter((f) => f.precio !== null).map((f) => f.moneda ?? 'UYU')).size > 1
}

/** Dónde va un precio al ordenar: en pesos (los dólares, con la cotización
 *  del BROU, como el gráfico); sin cotización, los dólares en un grupo
 *  aparte, después de los pesos. null: sin precio. */
function lugarDelPrecio(f: { precio: number | null; moneda: string | null }, cot: Cotizacion | null) {
  if (f.precio === null) return null
  const moneda = f.moneda ?? 'UYU'
  const enPesos = convertir(f.precio, moneda, 'UYU', cot)
  if (enPesos !== null) return { grupo: 0, moneda: '', valor: enPesos }
  return { grupo: moneda === 'USD' ? 1 : 2, moneda, valor: f.precio }
}

/** Para ordenar por precio sin mezclar pesos con dólares: U$S 539 no va antes
 *  que $ 600 por ser «539». Con cotización, todo en pesos; sin ella, primero
 *  los pesos y después los dólares, cada grupo por su precio. Los que no
 *  tienen precio, al final. */
export function compararPorPrecio(
  a: { precio: number | null; moneda: string | null },
  b: { precio: number | null; moneda: string | null },
  sentido: 'asc' | 'desc',
  cot: Cotizacion | null,
): number {
  const la = lugarDelPrecio(a, cot)
  const lb = lugarDelPrecio(b, cot)
  if (la === null || lb === null) return (la === null ? 1 : 0) - (lb === null ? 1 : 0)
  if (la.grupo !== lb.grupo) return la.grupo - lb.grupo
  if (la.moneda !== lb.moneda) return la.moneda < lb.moneda ? -1 : 1
  return sentido === 'asc' ? la.valor - lb.valor : lb.valor - la.valor
}

/** Cuántos productos (cadena y nombre) se encontraron de cada forma, sin
 *  contar el elegido. «nuevos» son los que no estaban en la lista. */
export function resumenSolo(r: {
  coincidencias: { tienda: string; nombre: string; como: string }[]
  nuevos: { tienda: string; nombre: string | null; como: string }[]
}): { codigo: number; ia: number; modelo: number; nuevos: number } {
  const como = new Map<string, string>()
  for (const c of r.coincidencias) como.set(claveDe(c), c.como)
  const nuevos = new Set<string>()
  for (const n of r.nuevos) {
    como.set(claveDe(n), n.como)
    nuevos.add(claveDe(n))
  }
  const cuenta = { codigo: 0, ia: 0, modelo: 0, nuevos: nuevos.size }
  for (const forma of como.values()) {
    if (forma === 'codigo' || forma === 'ia' || forma === 'modelo') cuenta[forma]++
  }
  return cuenta
}

/** Una lista larga de cadenas, cortada: las primeras `max` y cuántas más. */
export function listaCorta(nombres: string[], max = 4): { visibles: string[]; resto: number } {
  if (nombres.length <= max + 1) return { visibles: nombres, resto: 0 }
  return { visibles: nombres.slice(0, max), resto: nombres.length - max }
}
