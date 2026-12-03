/**
 * Las sílabas de una frase en castellano (03/12/2026), para que la boca de
 * Clara abra una vez por sílaba y no una vez por letra.
 *
 * Ivan: «no se ve un carajo cómo mueve los labios». Al hablar de verdad la
 * mandíbula abre y cierra al ritmo de las sílabas (4 a 7 por segundo); la
 * boca de antes iba letra por letra (12 por segundo) y quedaba a medio abrir.
 * Acá se ubica el núcleo de cada sílaba (la vocal que abre la boca), con las
 * reglas de siempre:
 *
 * - Diptongo: una vocal débil (i, u) junto a otra vocal, sin tilde en la
 *   débil («cie-lo», «au-to», «cui-da-do», «hoy»). Hiato: dos fuertes (a, e,
 *   o) o una débil con tilde («te-a-tro», «dí-a», «pa-ís»).
 * - La u de «que», «qui», «gue», «gui» no suena; la y es vocal al final de la
 *   palabra o antes de consonante («hoy», «muy», «y»).
 * - La tónica: la que tiene tilde; si no hay, la penúltima en las palabras
 *   que terminan en vocal, n o s, y la última en las demás. Los monosílabos
 *   átonos (artículos, preposiciones, «que», «te»…) no tienen tónica.
 * - Cada dígito cuenta como una sílaba (la voz dice el número en palabras).
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:clara`.
 */

export type Vocal = 'a' | 'e' | 'i' | 'o' | 'u'

/** Una sílaba: dónde está su núcleo en el texto y cómo suena. */
export type Silaba = {
  /** Índices (en el texto) de las letras que suenan como vocal, en orden. */
  vocales: number[]
  /** Índice de la vocal principal (la que más abre la boca). */
  nucleo: number
  /** La vocal principal. */
  vocal: Vocal
  /** Si la vocal principal va antes o después de una débil: «ue» → u antes, «oy» → i después. */
  antes: Vocal | null
  despues: Vocal | null
  /** La sílaba tónica de su palabra. */
  tonica: boolean
  /** Índice de la palabra (en `palabras`). */
  palabra: number
}

export type Palabra = {
  desde: number
  hasta: number
  /** Una palabra con contenido (no un artículo ni una preposición): la que se acentúa al hablar. */
  conPeso: boolean
  /** Si está dentro de una pregunta (entre ¿ y ?, o en una frase que termina con ?). */
  pregunta: boolean
}

const BASE: Record<string, Vocal> = {
  a: 'a', á: 'a', à: 'a', e: 'e', é: 'e', è: 'e', i: 'i', í: 'i', ì: 'i', o: 'o', ó: 'o', ò: 'o', u: 'u', ú: 'u', ü: 'u', ù: 'u',
}
const CON_TILDE = 'áéíóú'
const FUERTES = 'aeoáéóàèò'

/**
 * Las palabras átonas: no llevan acento al hablar y no se marcan con la
 * cabeza. Artículos, preposiciones, conjunciones, pronombres que van pegados
 * al verbo y los verbos auxiliares más comunes.
 */
export const ATONAS = new Set([
  'el', 'la', 'los', 'las', 'lo', 'un', 'una', 'unos', 'unas', 'al', 'del',
  'a', 'ante', 'con', 'de', 'desde', 'en', 'entre', 'hacia', 'hasta', 'para', 'por', 'sin', 'sobre', 'tras',
  'y', 'e', 'ni', 'o', 'u', 'que', 'pero', 'si', 'como', 'cuando', 'porque', 'pues', 'mas',
  'me', 'te', 'se', 'nos', 'os', 'le', 'les', 'mi', 'tu', 'su', 'mis', 'tus', 'sus',
  'es', 'soy', 'son', 'era', 'fue', 'ha', 'he', 'has', 'han', 'hay', 'va', 'voy',
])

function esLetra(c: string): boolean {
  return /[\p{L}\p{N}]/u.test(c)
}

/**
 * Qué es cada letra de una palabra: vocal (con su tipo), consonante o muda.
 * `p` es la palabra en minúsculas.
 */
function clasificar(p: string): Array<'vocal' | 'consonante' | 'muda' | 'digito'> {
  const out: Array<'vocal' | 'consonante' | 'muda' | 'digito'> = []
  for (let i = 0; i < p.length; i++) {
    const c = p[i]
    const sig = p[i + 1] ?? ''
    const ant = p[i - 1] ?? ''
    if (/\p{N}/u.test(c)) out.push('digito')
    else if (c === 'h') out.push('muda')
    else if (c === 'u' && (ant === 'q' || ant === 'g') && 'eéiíèì'.includes(sig || '_')) out.push('muda')
    else if (c === 'y') out.push(sig && sig in BASE ? 'consonante' : 'vocal')
    else if (c in BASE) out.push('vocal')
    else out.push('consonante')
  }
  return out
}

function vocalDe(c: string): Vocal {
  return c === 'y' ? 'i' : BASE[c] ?? 'e'
}

function fuerte(c: string): boolean {
  return FUERTES.includes(c) || c === 'í' || c === 'ú'
}

/** Las palabras y las sílabas de una frase. */
export function silabear(texto: string): { silabas: Silaba[]; palabras: Palabra[] } {
  const silabas: Silaba[] = []
  const palabras: Palabra[] = []
  const t = texto ?? ''
  // Las preguntas: de ¿ a ?, o la última oración si termina con ? (sin el ¿ de apertura).
  const enPregunta = new Uint8Array(t.length)
  let abre = -1
  let desdeOracion = 0
  for (let i = 0; i < t.length; i++) {
    const c = t[i]
    if (c === '¿') abre = i
    if (c === '?') {
      for (let k = abre >= 0 ? abre : desdeOracion; k <= i; k++) enPregunta[k] = 1
      abre = -1
    }
    if ('.!?…\n'.includes(c)) desdeOracion = i + 1
  }

  let i = 0
  while (i < t.length) {
    if (!esLetra(t[i])) { i++; continue }
    const desde = i
    while (i < t.length && esLetra(t[i])) i++
    const hasta = i
    const p = t.slice(desde, hasta).toLowerCase()
    const tipos = clasificar(p)
    const n = palabras.length
    const deEsta: Silaba[] = []
    let k = 0
    while (k < p.length) {
      if (tipos[k] === 'digito') {
        deEsta.push({ vocales: [desde + k], nucleo: desde + k, vocal: 'e', antes: null, despues: null, tonica: true, palabra: n })
        k++
        continue
      }
      if (tipos[k] !== 'vocal') { k++; continue }
      // Un grupo de vocales seguidas; se corta en cada hiato.
      let grupo: number[] = [k]
      const cerrar = () => {
        const letras = grupo.map(j => p[j])
        const conTilde = letras.findIndex(c => CON_TILDE.includes(c))
        const primeraFuerte = letras.findIndex(c => FUERTES.includes(c))
        const principal = conTilde >= 0 ? conTilde : primeraFuerte >= 0 ? primeraFuerte : letras.length - 1
        deEsta.push({
          vocales: grupo.map(j => desde + j),
          nucleo: desde + grupo[principal],
          vocal: vocalDe(letras[principal]),
          antes: principal > 0 ? vocalDe(letras[principal - 1]) : null,
          despues: principal < letras.length - 1 ? vocalDe(letras[principal + 1]) : null,
          tonica: false,
          palabra: n,
        })
      }
      k++
      while (k < p.length && tipos[k] === 'vocal') {
        if (fuerte(p[k - 1]) && fuerte(p[k])) {
          cerrar()
          grupo = []
        }
        grupo.push(k)
        k++
      }
      cerrar()
    }
    // La tónica.
    if (deEsta.length) {
      const conTilde = deEsta.findIndex(s => s.vocales.some(j => CON_TILDE.includes(t[j].toLowerCase())))
      const ultima = p[p.length - 1]
      const llana = 'aeiouns'.includes(ultima)
      let tonica = conTilde >= 0 ? conTilde : llana && deEsta.length > 1 ? deEsta.length - 2 : deEsta.length - 1
      if (deEsta.length === 1 && conTilde < 0 && ATONAS.has(p)) tonica = -1
      if (tipos.every(x => x === 'digito')) tonica = -2 // los números: todas sus «sílabas» quedan tónicas
      if (tonica >= 0) deEsta.forEach((s, j) => { s.tonica = j === tonica })
    }
    silabas.push(...deEsta)
    palabras.push({ desde, hasta, conPeso: !ATONAS.has(p) && deEsta.length > 0, pregunta: enPregunta[desde] === 1 })
  }
  return { silabas, palabras }
}
