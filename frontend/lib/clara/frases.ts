/**
 * Clara habla frase por frase (02/12/2026): a medida que llega el texto de la
 * IA, se corta en frases y cada una se dice en voz alta apenas está completa.
 * Así empieza a hablar antes de que termine de llegar la respuesta, y las
 * locuciones cortas evitan además que Chrome corte las largas (~15 s) con sus
 * voces de red.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */

/** Lo que termina una frase. */
const SIGNOS_DE_FIN = '.!?…'
/** Lo que puede cerrar una frase después del signo: comillas, paréntesis. */
const CIERRES = '"”’)»\''
/** Lo que puede empezar la frase siguiente. */
const EMPIEZA_FRASE = /[A-ZÁÉÍÓÚÑÜ0-9¿¡«"“(]/
/** Una frase más larga que esto se corta en la última coma o espacio. */
export const MAX_FRASE = 180
/** La primera frase de una respuesta se corta ya en la primera coma después de esto: así empieza a hablar antes. */
export const PRIMERA_COMA_DESDE = 60

/** Después de estas palabras, un punto no termina la frase (en minúscula, sin tildes). */
const ABREVIATURAS = new Set([
  'sr', 'sra', 'srta', 'dr', 'dra', 'lic', 'ing', 'arq', 'prof', 'etc', 'aprox', 'nro', 'num', 'pag', 'tel',
  'av', 'ej', 'vs', 'gral', 'cnel', 'esc', 'cra', 'dpto', 'depto', 'max', 'min', 'hs', 'hrs',
])

function sinTildes(s: string): string {
  return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '')
}

/** La palabra que termina justo antes de la posición `i`. */
function palabraAntes(t: string, i: number): string {
  let j = i
  while (j > 0 && /\p{L}/u.test(t[j - 1])) j--
  return t.slice(j, i)
}

/** Si el punto en `i` es de una abreviatura («Sr.», «etc.») o de una inicial («J. Pérez», «p. ej.»). */
function esAbreviatura(t: string, i: number): boolean {
  const palabra = palabraAntes(t, i)
  if (!palabra) return false
  if (palabra.length === 1) return true
  return ABREVIATURAS.has(sinTildes(palabra.toLowerCase()))
}

/**
 * Dónde termina la primera frase de `t` (la posición de después del corte),
 * o null si todavía no se sabe (hay que esperar el próximo trozo).
 */
function buscarCorte(t: string, primera: boolean): number | null {
  const hasta = Math.min(t.length, MAX_FRASE)
  for (let i = 0; i < hasta; i++) {
    const c = t[i]
    // Un renglón nuevo siempre corta.
    if (c === '\n') return i + 1
    // La primera frase: en la primera coma después de PRIMERA_COMA_DESDE,
    // si sigue un espacio («3,5» no es una coma de frase).
    if (primera && c === ',' && i >= PRIMERA_COMA_DESDE) {
      if (i + 1 >= t.length) return null
      if (/\s/.test(t[i + 1])) return i + 1
      continue
    }
    if (!SIGNOS_DE_FIN.includes(c)) continue
    // Un punto de una abreviatura o una inicial no termina nada (sí los «...»).
    if (c === '.' && t[i + 1] !== '.' && t[i - 1] !== '.' && esAbreviatura(t, i)) continue
    let fin = i + 1
    while (fin < t.length && (SIGNOS_DE_FIN.includes(t[fin]) || CIERRES.includes(t[fin]))) fin++
    if (fin >= t.length) return null // termina justo en el signo: puede seguir
    if (!/\s/.test(t[fin])) { i = fin - 1; continue } // «3.5», «1.500», «U$S»
    let sigue = fin
    while (sigue < t.length && /\s/.test(t[sigue])) {
      if (t[sigue] === '\n') return fin
      sigue++
    }
    if (sigue >= t.length) return null // el signo y espacios: hay que ver qué viene
    if (EMPIEZA_FRASE.test(t[sigue])) return fin
    i = fin - 1
  }
  if (t.length <= MAX_FRASE) return null
  // Demasiado larga sin un final: en la última coma (seguida de espacio) o el último espacio.
  const tramo = t.slice(0, MAX_FRASE + 1)
  const coma = tramo.lastIndexOf(', ')
  if (coma > 0) return coma + 1
  const espacio = tramo.lastIndexOf(' ')
  if (espacio > 0) return espacio
  // Sin ningún espacio: a los 180, pero sin partir un emoji (sus dos mitades
  // van juntas; una suelta no se puede decir y el servidor la rechazaba).
  const antes = t.charCodeAt(MAX_FRASE - 1)
  return antes >= 0xd800 && antes <= 0xdbff ? MAX_FRASE - 1 : MAX_FRASE
}

/**
 * Corta en frases lo que llegó hasta ahora. Devuelve las frases completas y
 * el resto, que se junta con el próximo trozo: `partirEnFrases(resto + trozo)`.
 * Da lo mismo de a pedazos que con el texto entero.
 *
 * - Corta después de `.`, `!`, `?` o `…` cuando sigue un espacio y después una
 *   mayúscula, `¿`, `¡` o un número. Si el texto termina justo ahí, espera.
 * - No corta en abreviaturas (Sr., Dra., etc., aprox., nro., p. ej.), en
 *   decimales (3.5, 1.500) ni en iniciales.
 * - Una frase de más de 180 caracteres se corta en la última coma o espacio.
 * - `esLaPrimera`: todavía no se dijo ninguna frase de esta respuesta; la
 *   primera se corta en la primera coma después de 60 caracteres.
 * - Con `final`, lo que queda sale como última frase.
 */
export function partirEnFrases(acumulado: string, final = false, esLaPrimera = false): { frases: string[]; resto: string } {
  const frases: string[] = []
  let resto = acumulado
  let primera = esLaPrimera
  for (;;) {
    const corte = buscarCorte(resto, primera)
    if (corte === null) break
    const frase = resto.slice(0, corte).trim()
    resto = resto.slice(corte).replace(/^\s+/, '')
    if (frase) {
      frases.push(frase)
      primera = false
    }
  }
  if (final) {
    const ultima = resto.trim()
    if (ultima) frases.push(ultima)
    resto = ''
  }
  return { frases, resto }
}

// ---------------------------------------------------------------------------
// Lo que se copia (03/12/2026): una fórmula, un mail armado, una traducción
// larga. Clara lo pone en un bloque entre tres comillas invertidas (```): la
// pantalla lo muestra aparte, con «Copiar», y no lo lee en voz alta.
// ---------------------------------------------------------------------------

const CERCO = '```'

export type BloqueDeTexto = { tipo: 'texto' | 'codigo'; texto: string }

/**
 * Las partes de un mensaje: texto y bloques para copiar. Un bloque sin
 * cerrar (todavía está llegando) es para copiar hasta el final. Del bloque
 * se saca la primera palabra si va sola en el renglón del cerco («```excel»).
 */
export function bloquesDeTexto(texto: string): BloqueDeTexto[] {
  const partes = (texto ?? '').split(CERCO)
  const bloques: BloqueDeTexto[] = []
  partes.forEach((parte, i) => {
    if (i % 2 === 0) {
      if (parte.trim()) bloques.push({ tipo: 'texto', texto: parte.replace(/^\s*\n|\n\s*$/g, '') })
      return
    }
    const sinLenguaje = parte.replace(/^[\w+-]*[ \t]*\n/, '')
    const codigo = sinLenguaje.replace(/^\n+|\s+$/g, '')
    if (codigo) bloques.push({ tipo: 'codigo', texto: codigo })
  })
  return bloques
}

/**
 * Lo que se dice de una frase que puede traer bloques para copiar: solo lo
 * de afuera. `enCodigo`: si la frase empieza adentro de un bloque (lo dice
 * la frase anterior); devuelve cómo termina.
 */
export function fueraDelCodigo(frase: string, enCodigo: boolean): { hablar: string; enCodigo: boolean } {
  const partes = (frase ?? '').split(CERCO)
  let adentro = enCodigo
  const afuera: string[] = []
  partes.forEach((parte, i) => {
    if (i > 0) adentro = !adentro
    if (!adentro) afuera.push(parte)
  })
  return { hablar: afuera.join(' ').replace(/\s+/g, ' ').trim(), enCodigo: adentro }
}

/**
 * Lo que se muestra: el texto tal cual, sin las marcas de markdown que el
 * modelo pudiera poner igual (negritas, títulos, viñetas, links).
 */
export function sinMarkdown(texto: string): string {
  return texto
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1') // [texto](link) → texto
    .replace(/(\*\*|__)(.+?)\1/g, '$2') // **negrita**
    .replace(/(^|[\s(])[*_]([^*_\n]+)[*_](?=[\s.,;:!?)]|$)/g, '$1$2') // *cursiva*
    .replace(/^\s{0,3}#{1,6}\s+/gm, '') // # Título
    .replace(/^\s*(?:[-*•]|\d+[.)])\s+/gm, '') // viñetas y listas numeradas
    .replace(/`([^`]*)`/g, '$1')
}

/**
 * Lo que se dice en voz alta: sin markdown, sin links ni rutas, sin emojis,
 * «U$S 120» como «120 dólares» y sin espacios de más.
 */
export function limpiarParaHablar(texto: string): string {
  return sinMarkdown(texto)
    .replace(/\bhttps?:\/\/\S+/gi, '')
    .replace(/\bwww\.\S+/gi, '')
    .replace(/(^|\s)\/[\w\-/?=&#.%]+/g, '$1') // rutas: /calendario, /redexpres/mi-pedido
    // Emojis, banderas y lo que los une (variante de emoji y el «unidor»).
    .replace(/[\p{Extended_Pictographic}\u{1F1E6}-\u{1F1FF}\uFE0F\u200D]/gu, '')
    .replace(/\b(?:U\$S|US\$|USD)\s?(\d[\d.,]*)/gi, '$1 dólares')
    .replace(/[ \t]+([.,;:!?])/g, '$1')
    .replace(/\s+/g, ' ')
    .trim()
}
