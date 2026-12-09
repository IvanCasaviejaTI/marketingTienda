/**
 * «Cargar relaciones (archivo)» en partes (Ivan, 09/12/2026): el archivo con
 * todas las relaciones de la corrida masiva (más de 8.000 productos de
 * Tienda, 14 MB) no entraba en un pedido, y el servidor tiene muy poco
 * procesador y memoria.
 * La pantalla lo parte acá y manda las partes una detrás de otra
 * (relacionadosApi.cargarArchivo), con el avance en pantalla; si una falla,
 * se retoma desde esa (cargar dos veces lo mismo no duplica nada).
 *
 * - Cada producto de Tienda (ti_sku) queda entero en una parte: sus líneas
 *   van juntas y en el orden del archivo (la cantidad y el tope de productos
 *   por relación se cuentan por producto).
 * - Las líneas «quitar» y las que no son de ningún producto van en la
 *   última: como con el archivo de una vez, lo que dice la revisión se aplica
 *   después de cargar todo, y el servidor cuenta las malas igual.
 * - Los topes son los de siempre, para el archivo entero: 15 MB y 20.000
 *   productos de Tienda (backend/app/api/routes/relacionados.py).
 *
 * Pruebas: lib/precios/cargaEnPartes.test.ts (npm run test:precios).
 */

/** Productos de Tienda por parte. Medido el 09/12/2026 con el archivo de
 *  verdad: de 0,5 a 1,7 s de procesador por parte (en el servidor de
 *  producción, con 0,1 de procesador, unos 5 a 17 s) y 30 MB de memoria. */
export const PRODUCTOS_POR_PARTE = 1000
/** Y no más que esto de texto por parte (por si un producto trae muchísimas líneas). */
export const LARGO_POR_PARTE = 4 * 1024 * 1024
export const TOPE_BYTES = 15 * 1024 * 1024
export const TOPE_PRODUCTOS = 20_000

export type ArchivoPartido =
  | { ok: true; partes: string[]; productos: number }
  | { ok: false; motivo: 'muchos' }

/** El producto de Tienda de una línea, como lo agrupa el servidor
 *  (str(ti_sku).strip()); null si la línea no es de un producto: las
 *  «quitar», las que no se pueden leer y las que no traen ti_sku. */
export function skuDeLaLinea(linea: string): string | null {
  let fila: unknown
  try {
    fila = JSON.parse(linea)
  } catch {
    return null
  }
  if (!fila || typeof fila !== 'object' || Array.isArray(fila)) return null
  const { ti_sku: sku, quitar } = fila as { ti_sku?: unknown; quitar?: unknown }
  if (quitar === true) return null
  return (sku ? String(sku).trim() : '') || null
}

/** El archivo en partes de hasta `porParte` productos de Tienda (cada uno
 *  entero), con las líneas que no son de ningún producto en la última. Sin
 *  productos, una sola parte con lo que haya: el servidor dice qué pasa. */
export function partirArchivo(texto: string, porParte = PRODUCTOS_POR_PARTE,
                              largoPorParte = LARGO_POR_PARTE): ArchivoPartido {
  const porSku = new Map<string, string[]>()
  const alFinal: string[] = []
  for (const linea of texto.replace(/^\uFEFF/, '').split(/\r\n|\n|\r/)) {
    if (!linea.trim()) continue
    const sku = skuDeLaLinea(linea)
    if (sku === null) alFinal.push(linea)
    else if (porSku.has(sku)) porSku.get(sku)!.push(linea)
    else porSku.set(sku, [linea])
  }
  if (porSku.size > TOPE_PRODUCTOS) return { ok: false, motivo: 'muchos' }
  const partes: string[][] = []
  let actual: string[] = []
  let productos = 0
  let largo = 0
  for (const lineas of porSku.values()) {
    const suyo = lineas.reduce((n, l) => n + l.length + 1, 0)
    if (productos > 0 && (productos >= porParte || largo + suyo > largoPorParte)) {
      partes.push(actual)
      actual = []
      productos = 0
      largo = 0
    }
    for (const l of lineas) actual.push(l)
    productos++
    largo += suyo
  }
  for (const l of alFinal) actual.push(l)
  partes.push(actual)
  return { ok: true, partes: partes.map((p) => p.join('\n') + '\n'), productos: porSku.size }
}

/** Lo que contesta el servidor por cada parte (CargaDeArchivo en lib/api.ts). */
export interface ResultadoDeCarga {
  watchlist_id: number
  lista_nombre: string
  relaciones: number
  productos: number
  para_revisar: number
  invalidas: number
  no_estan: string[]
  cantidad_no_estan: number
  quitados?: number
}

/** Una carga en marcha o que se cortó: las partes (un archivo chico va tal
 *  cual, en una), a qué lista, cuántas ya entraron y lo que llevan. */
export interface CargaEnPartes<T extends ResultadoDeCarga = ResultadoDeCarga> {
  partes: Blob[]
  lista: string
  hechas: number
  acumulado: T | null
}

/** Lo de todas las partes junto, como si fuera un solo archivo: los números
 *  se suman y de los que no están en el catálogo se muestran hasta 50. */
export function sumarCargas<T extends ResultadoDeCarga>(antes: T | null, parte: T): T {
  if (!antes) return parte
  return {
    ...parte,
    relaciones: antes.relaciones + parte.relaciones,
    productos: antes.productos + parte.productos,
    para_revisar: antes.para_revisar + parte.para_revisar,
    invalidas: antes.invalidas + parte.invalidas,
    no_estan: [...antes.no_estan, ...parte.no_estan].slice(0, 50),
    cantidad_no_estan: antes.cantidad_no_estan + parte.cantidad_no_estan,
    quitados: (antes.quitados ?? 0) + (parte.quitados ?? 0),
  }
}
