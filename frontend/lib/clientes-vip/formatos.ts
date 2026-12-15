// ---------------------------------------------------------------------------
// Clientes VIP: leer los números, las fechas y las líneas de un CSV como
// vengan.
//
// Ivan (15/12/2026): «lo ideal es que pueda venir alguien con el formato que
// quiera y subir el excel, el csv o lo que sea que tenga… nos complica que
// tenga que pasarte a vos las cosas para que las subas». Cada sistema escribe
// distinto: el separador (; , tabulación o |), los textos entre comillas, la
// coma o el punto decimal, el separador de miles, la fecha al derecho o al
// revés y la serie de Excel. Todo puro (lo prueba formatos.test.ts).
//
// Lo común va primero y rápido (el CSV de un año son 14 millones de filas):
// «335.79» es un Number() y nada más; lo raro se mira solo si eso falla.
// ---------------------------------------------------------------------------

/** Un número como lo escriba el archivo: «107.38», «107,38», «1.234,56»,
 *  «1,234.56», «$ 1 234», «(12,5)» o «12,5-» (negativos de contabilidad). 0
 *  si no es un número. Con un solo separador, es el decimal («1,234» es 1,234,
 *  como se escribe acá); con los dos, el último es el decimal. */
export function numero(texto: string | undefined): number {
  if (!texto) return 0
  const n = Number(texto)
  if (Number.isFinite(n)) return n
  return numeroEscrito(texto)
}

function numeroEscrito(texto: string): number {
  let t = texto.trim()
  let negativo = false
  if (t.startsWith('(') && t.endsWith(')')) { negativo = true; t = t.slice(1, -1) }
  if (t.endsWith('-')) { negativo = true; t = t.slice(0, -1) }
  t = t.replace(/[^\d.,-]/g, '') // la moneda, los espacios (también los de miles), el %
  if (t.startsWith('-')) { negativo = !negativo; t = t.slice(1) }
  if (!t || t.includes('-')) return 0
  const coma = t.lastIndexOf(',')
  const punto = t.lastIndexOf('.')
  if (coma >= 0 && punto >= 0) {
    t = coma > punto ? t.replace(/\./g, '').replace(',', '.') : t.replace(/,/g, '')
  } else if (coma >= 0) {
    t = t.indexOf(',') !== coma ? t.replace(/,/g, '') : t.replace(',', '.') // «1,234,567» o «107,38»
  } else if (punto >= 0 && t.indexOf('.') !== punto) {
    t = t.replace(/\./g, '') // «1.234.567»
  }
  const n = Number(t)
  return Number.isFinite(n) ? (negativo ? -n : n) : 0
}

const DIA_MS = 86_400_000
const BASE_EXCEL = Date.UTC(1899, 11, 30)
/** La serie de Excel más grande (31/12/9999). */
const MAX_SERIE = 2_958_465

/** Una fecha de Excel (días desde 1900, con la hora como fracción) → «AAAA-MM-DD». Pura. */
export function fechaDeSerie(serie: number): string {
  return new Date(BASE_EXCEL + Math.floor(serie) * DIA_MS).toISOString().slice(0, 10)
}

const MESES: Record<string, number> = {
  ene: 1, jan: 1, feb: 2, mar: 3, abr: 4, apr: 4, may: 5, jun: 6, jul: 7,
  ago: 8, aug: 8, set: 9, sep: 9, oct: 10, nov: 11, dic: 12, dec: 12,
}

/** «26» → 2026, «99» → 1999 (y el servidor no la acepta: es de antes del 2000). */
function anio(texto: string): number {
  const n = Number(texto)
  return texto.length > 2 ? n : n < 70 ? 2000 + n : 1900 + n
}

function delMes(nombre: string): number {
  return MESES[nombre.normalize('NFD').replace(/[\u0300-\u036f]/g, '').slice(0, 3).toLowerCase()] ?? 0
}

/**
 * Una fecha como la escriba el archivo → AAAAMMDD como número (20261108; el
 * día en 0 si solo dice el mes), 0 si está vacía y -1 si no se entiende.
 * «2026-11-08», «2026/11/08», «08/11/2026», «8/11/26», «08-11-2026»,
 * «8-nov-2026», «8 de noviembre de 2026», «Nov 8, 2026», «20261108», la serie
 * de Excel («46334») y cualquiera de esas con la hora atrás. El día va primero
 * (como se escribe acá): «01/13/2026» tiene un mes que no existe. Pura.
 */
export function leerFecha(texto: string | undefined): number {
  const f = (texto ?? '').trim()
  if (!f) return 0
  let m = /^(\d{4})[-/.](\d{1,2})(?:[-/.](\d{1,2}))?(?!\d)/.exec(f)
  if (m) return Number(m[1]) * 10000 + Number(m[2]) * 100 + (m[3] ? Number(m[3]) : 0)
  m = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?!\d)/.exec(f)
  if (m) return anio(m[3]) * 10000 + Number(m[2]) * 100 + Number(m[1])
  if (/^\d+(\.\d+)?$/.test(f)) {
    const n = Number(f)
    if (/^(19|20)\d{6}$/.test(f)) return n // AAAAMMDD
    if (n >= 1 && n <= MAX_SERIE) {
      const d = new Date(BASE_EXCEL + Math.floor(n) * DIA_MS)
      return d.getUTCFullYear() * 10000 + (d.getUTCMonth() + 1) * 100 + d.getUTCDate()
    }
    return -1
  }
  m = /^(\d{1,2})(?:[-/. ]+de)?[-/. ]+([a-zA-Z\u00C0-\u00FF]{3,})\.?(?:[-/. ]+de)?[-/., ]+(\d{4}|\d{2})(?!\d)/.exec(f)
  if (m && delMes(m[2])) return anio(m[3]) * 10000 + delMes(m[2]) * 100 + Number(m[1])
  m = /^([a-zA-Z\u00C0-\u00FF]{3,})\.?[-/. ]+(\d{1,2}),?[-/. ]+(\d{4})(?!\d)/.exec(f)
  if (m && delMes(m[1])) return Number(m[3]) * 10000 + delMes(m[1]) * 100 + Number(m[2])
  return -1
}

/** AAAAMMDD (leerFecha) → «AAAA-MM». */
export function mesDeNumero(n: number): string {
  const mes = Math.floor(n / 100) % 100
  return `${Math.floor(n / 10000)}-${mes < 10 ? '0' : ''}${mes}`
}

/** "2026-03-14…" o "14/03/2026" → "2026-03"; null si no es una fecha. */
export function mesDe(fecha: string | undefined): string | null {
  const n = leerFecha(fecha)
  return n > 0 ? mesDeNumero(n) : null
}

const SEPARADORES = [';', '\t', ',', '|'] // si empatan, gana el primero: «;» es el de siempre

/** El separador de una línea de CSV: el que más aparece fuera de comillas entre
 *  «;», tabulación, «,» y «|». Pura. */
export function detectarSeparador(linea: string): string {
  const cuenta = [0, 0, 0, 0]
  let adentro = false
  for (let k = 0; k < linea.length; k++) {
    const ch = linea[k]
    if (ch === '"') adentro = !adentro
    else if (!adentro) {
      const s = SEPARADORES.indexOf(ch)
      if (s >= 0) cuenta[s]++
    }
  }
  let mejor = 0
  for (let s = 1; s < SEPARADORES.length; s++) if (cuenta[s] > cuenta[mejor]) mejor = s
  return SEPARADORES[mejor]
}

/**
 * Una línea de CSV en sus campos, con comillas: un separador o un salto de
 * línea adentro de comillas no corta y «""» es una comilla. Las comillas solo
 * abren al principio de un campo (como en Excel): un «TV 32"» suelto queda
 * como está. null si una comilla queda abierta: el campo sigue en la línea
 * siguiente (la junta el Resumidor). Pura.
 */
export function partirLinea(linea: string, sep: string): string[] | null {
  const campos: string[] = []
  let k = 0
  for (;;) {
    let j = k
    while (linea.charCodeAt(j) === 32) j++ // « "texto"»: los espacios antes de la comilla no cuentan
    if (linea.charCodeAt(j) === 34) {
      let valor = ''
      let desde = j + 1
      for (;;) {
        const q = linea.indexOf('"', desde)
        if (q < 0) return null
        if (linea.charCodeAt(q + 1) === 34) { valor += linea.slice(desde, q + 1); desde = q + 2; continue }
        valor += linea.slice(desde, q)
        k = q + 1
        break
      }
      // Lo que haya entre la comilla que cierra y el separador va pegado, como hace Excel.
      const fin = linea.indexOf(sep, k)
      if (fin < 0) { campos.push(valor + linea.slice(k)); return campos }
      campos.push(k === fin ? valor : valor + linea.slice(k, fin))
      k = fin + sep.length
    } else {
      const fin = linea.indexOf(sep, k)
      if (fin < 0) { campos.push(linea.slice(k)); return campos }
      campos.push(linea.slice(k, fin))
      k = fin + sep.length
    }
  }
}

/** Si una fila parece de datos y no de nombres de columnas: la mitad o más de
 *  sus celdas llenas son números o fechas. Para un archivo sin cabecera. Pura. */
export function pareceDeDatos(celdas: readonly string[]): boolean {
  let llenas = 0
  let datos = 0
  for (const c of celdas) {
    const t = c.trim()
    if (!t) continue
    llenas++
    if (/^[-+($]*\s*[\d.,]+\s*[)-]?$/.test(t) || leerFecha(t) > 0) datos++
  }
  return llenas > 0 && datos * 2 >= llenas
}
