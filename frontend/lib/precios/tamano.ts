// El tamaño de un producto, leído de su nombre, para comparar por kilo o por
// litro cuando el envase es distinto (Ivan, 09/12/2026). En «Mi surtido» la
// cantidad va en la unidad del producto de Tienda Inglesa («Suprema de Pollo
// GRANJA TRES ARROYOS (kg)», 1,2 kg por semana), y Ta-Ta vende «Suprema De
// Pollo En Bandeja 690 g» a $ 440,91 la bandeja: $ 639 el kilo. La cuenta no
// es 1,2 × 440,91 sino 1,2 kg × $ 639 = $ 767 (ver lib/precios/canasta.ts).
//
// Lo que se lee: g, kg, ml, cc, l, lt y un («15 un.»), con «x 6», «pack 6» y
// «6 x 500 ml» (seis de 500 ml: 3 L). Si no se lee, queda como antes:
// cantidad × precio.
//
// Lo que se vende pesado tiene el precio por kilo, aunque el nombre diga el
// peso de una pieza (mirado en las cadenas el 09/12/2026):
// - «(kg)», «x kg», «por kg» o «Kg» sin número antes: por kilo. En El Dorado
//   el número que va después es un código («Zapallo Kabutia Kg 0877»,
//   «Banana Boliviana Kg (3430)»), no un peso.
// - «aprox»: GDU vende así lo que se pesa y cobra por kilo («Banana Brasil
//   apro x 150 g» $ 69, «Zuchini aprox. 400 g» $ 79 y «aprox. 800 g» $ 99:
//   son por kilo). «Suprema 1 kg aprox» es 1 kg.
// - Ta-Ta muestra el precio de la pieza si pesa menos de un kilo (la bandeja
//   de 690 g) y el del kilo si pesa uno o más («Lomo De Cerdo 1.4 Kg» $ 199
//   es el kilo). Como no dice si se pesa, se toma así solo cuando el de Tienda
//   se vende por kilo (lo fresco); «Arroz 2 Kg» contra «Arroz 1 kg» es un
//   paquete de 2 kg.

export type Dimension = 'g' | 'ml' | 'un'

/** Lo que dice el nombre: gramos, mililitros o unidades (con los packs ya multiplicados). */
export interface Tamano {
  g?: number
  ml?: number
  un?: number
  /** Se vende por kilo: el precio es el de 1 kg. */
  porKilo?: boolean
}

/** Cómo se compara el producto de una cadena con el de Tienda. */
export interface Equivalencia {
  /** Tamaño de Tienda / tamaño de la cadena: cuántos de la cadena hacen uno de Tienda. */
  factor: number
  dimension: Dimension
  /** El tamaño del de la cadena, en gramos, mililitros o unidades. */
  cadena: number
}

const UNIDADES: Record<string, [Dimension, number]> = {
  g: ['g', 1], gr: ['g', 1], grs: ['g', 1], gramo: ['g', 1], gramos: ['g', 1],
  kg: ['g', 1000], kgs: ['g', 1000], kilo: ['g', 1000], kilos: ['g', 1000],
  ml: ['ml', 1], cc: ['ml', 1], cl: ['ml', 10],
  l: ['ml', 1000], lt: ['ml', 1000], lts: ['ml', 1000], ltr: ['ml', 1000], litro: ['ml', 1000], litros: ['ml', 1000],
  un: ['un', 1], u: ['un', 1], und: ['un', 1], unid: ['un', 1], unidad: ['un', 1], unidades: ['un', 1],
  ud: ['un', 1], uds: ['un', 1],
}
const KILO = new Set(['kg', 'kgs', 'kilo', 'kilos'])
const APROX = new Set(['aprox', 'apro', 'aproximado', 'aproximada', 'aproximadamente'])
const ES_NUMERO = /^\d+(\.\d+)?$/
const TOPE_PACK = 200

/** Minúsculas, sin tildes y en pedazos: «570Gr» → ["570", "gr"], «1,4 Kg» → ["1.4", "kg"], «x6» → ["x", "6"]. */
function pedazos(nombre: string): string[] {
  const texto = (nombre ?? '')
    .normalize('NFD').replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/(\d),(\d)/g, '$1.$2')
  return texto.match(/\d+(?:\.\d+)?|[a-zñ]+/g) ?? []
}

/** El número de una medida. En gramos y mililitros, «1.650Cc» o «0.750 ml»
 *  (tres decimales) son miles: 1.650 cc y 750 ml. */
function numero(texto: string, dimension: Dimension, factor: number): number {
  if (factor === 1 && dimension !== 'un' && /^\d{1,3}\.\d{3}$/.test(texto)) return Number(texto.replace('.', ''))
  return Number(texto)
}

/** El tamaño que dice el nombre de un producto de `tienda` («Tienda Inglesa»
 *  o la cadena como viene en sus productos). `tiPorKilo`: el de Tienda con el
 *  que se compara se vende por kilo (ver la regla de Ta-Ta arriba). */
export function leerTamano(nombre: string, tienda: string, tiPorKilo = false): Tamano {
  const p = pedazos(nombre)
  const medidas: Tamano = {}
  let pack: number | null = null
  let porKilo = false
  for (let i = 0; i < p.length; i++) {
    const w = p[i]
    if (APROX.has(w)) porKilo = true
    if (KILO.has(w) && !ES_NUMERO.test(p[i - 1] ?? '')) porKilo = true
    if (w === 'pack') {
      // «pack 6», «pack x 6», «pack de 6» (sin unidad atrás: si no, es la medida).
      let j = i + 1
      if (p[j] === 'x' || p[j] === 'de') j++
      if (ES_NUMERO.test(p[j] ?? '') && !UNIDADES[p[j + 1] ?? ''] && pack === null) pack = Number(p[j])
      continue
    }
    if (w === 'x' && ES_NUMERO.test(p[i + 1] ?? '') && !UNIDADES[p[i + 2] ?? ''] && pack === null) {
      pack = Number(p[i + 1])   // «Huevos x 12»; «x 1 kg» es la medida
      continue
    }
    if (!ES_NUMERO.test(w)) continue
    const unidad = UNIDADES[p[i + 1] ?? '']
    if (unidad) {
      const [dimension, factor] = unidad
      if (medidas[dimension] === undefined) medidas[dimension] = numero(w, dimension, factor) * factor
      // «6 x 500 ml»: el número de antes, con su «x», es cuántos vienen.
      if (p[i - 1] === 'x' && ES_NUMERO.test(p[i - 2] ?? '') && pack === null) pack = Number(p[i - 2])
    }
  }
  if (tienda === 'Ta-Ta' && tiPorKilo && (medidas.g ?? 0) >= 1000) porKilo = true
  if (porKilo) return { g: 1000, porKilo: true }
  if (pack !== null && pack > 1 && pack <= TOPE_PACK) {
    if (medidas.g !== undefined) medidas.g *= pack
    if (medidas.ml !== undefined) medidas.ml *= pack
    if (medidas.un === undefined) medidas.un = pack
  }
  for (const d of ['g', 'ml', 'un'] as const) {
    const v = medidas[d]
    if (v !== undefined && !(Number.isFinite(v) && v > 0)) delete medidas[d]
  }
  return medidas
}

/** Si los dos tamaños se leen y son de la misma clase (peso, volumen o
 *  unidades): cuánto del de la cadena equivale a uno de Tienda. null si no
 *  se pueden comparar: entonces queda como antes (cantidad × precio). */
export function equivalencia(tiNombre: string, nombre: string, tienda: string): Equivalencia | null {
  const ti = leerTamano(tiNombre, 'Tienda Inglesa')
  const otro = leerTamano(nombre, tienda, !!ti.porKilo)
  for (const d of ['g', 'ml', 'un'] as const) {
    const a = ti[d]
    const b = otro[d]
    if (a !== undefined && b !== undefined) return { factor: a / b, dimension: d, cadena: b }
  }
  return null
}

/** Si la comparación cambia algo (los dos tamaños no son el mismo). */
export function cambiaLaCuenta(e: Equivalencia | null): e is Equivalencia {
  return e !== null && Math.abs(e.factor - 1) > 1e-6
}

/** Lo que sale un kilo, un litro o una unidad del de la cadena. */
export function precioPorMedida(precio: number, e: Equivalencia): number {
  const base = e.dimension === 'un' ? 1 : 1000
  return (precio * base) / e.cadena
}
