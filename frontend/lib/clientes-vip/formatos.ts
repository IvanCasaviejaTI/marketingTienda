// ---------------------------------------------------------------------------
// Clientes VIP: leer los números, las fechas y las líneas de un CSV como
// vengan.
//
// Ivan (15/12/2026): «lo ideal es que pueda venir alguien con el formato que
// quiera y subir el excel, el csv o lo que sea que tenga… nos complica que
// tenga que pasarte a vos las cosas para que las subas». Cada sistema escribe
// distinto: el separador (; , tabulación o |), los textos entre comillas, la
// coma o el punto decimal, el separador de miles, la fecha al derecho o al
// revés y la serie de Excel. Todo puro (lo prueba formatos.test.ts), salvo
// ColumnaDeNumeros, que junta lo que dice cada número de una columna.
//
// Nunca se cambia un dato sin decirlo: «15.000» puede ser quince mil o quince,
// y «11/02/2026» el 11 de febrero o el 2 de noviembre. Eso no se decide número
// por número (daba escalas mezcladas en una misma columna) sino con lo que
// dice toda la columna o todo el archivo; lo que sigue ambiguo se lee de una
// forma, se muestra antes de cargar y se puede cambiar (CargarArchivo.tsx).
//
// Lo común va primero y rápido (el CSV de un año son 14 millones de filas):
// «335.79» es un Number() y nada más; lo raro se mira solo si eso no alcanza.
// ---------------------------------------------------------------------------

/** El separador decimal de una columna de números. */
export type Separador = '.' | ','
/** Las columnas de números del resumen que se muestran antes de cargar. */
export type CampoNumerico = 'venta_neta_sin_iva' | 'margen_neto_sin_iva' | 'unidades'
/** Y el costo de la línea (etapa 5: sin margen, margen = venta − costo) y el descuento de la línea (Ecosistema, etapa
 *  4), que no se muestran aparte. */
export type CampoDeNumeros = CampoNumerico | 'costo' | 'descuento'
/** Qué va primero en una fecha «11/02/2026»: el día (como se escribe acá) o el mes (en inglés). */
export type OrdenDeFecha = 'dia' | 'mes'

/** Lo que cambia una lectura del archivo: lo que eligió quien carga o lo que se supo leyendo. */
export type Ajustes = {
  /** El separador decimal de cada columna de números (para sus números ambiguos, «1.235»). */
  decimales?: Partial<Record<CampoDeNumeros, Separador>>
  fechas?: OrdenDeFecha
  /** Las filas de una compra no vienen juntas: se cuentan con la compra entera en memoria. */
  desordenado?: boolean
  /** La codificación de cada CSV (por su nombre; '' es el archivo suelto) que no era UTF-8. */
  codificacion?: Record<string, string>
  /** La columna del costo no es el costo de la línea (parece el de una unidad): no se usa para el margen. */
  costo?: 'no'
}

/**
 * Lo leído hasta acá se leyó mal y hay que empezar de nuevo con estos ajustes:
 * un número ambiguo se leyó de miles y después la columna dijo que era
 * decimal, una fecha dijo que el mes va primero, una compra volvió a aparecer
 * más abajo o el texto no era UTF-8. Lo hace lector.worker.ts (en la mayoría
 * de los archivos se sabe en las primeras filas y no cuesta nada).
 */
export class HayQueReleer extends Error {
  constructor(readonly ajustes: Ajustes, readonly porque: string) {
    super(`Hay que leer el archivo de nuevo: ${porque}.`)
  }
}

// Lo que deja numeroConForma (para no crear un objeto por número): qué separador decimal dice el
// número, si dice alguno, y si es ambiguo («1.235»: tres cifras después de un solo separador).
let decimalQueDice: Separador | null = null
let separadorAmbiguo: Separador | null = null

/**
 * Un número escrito de cualquier forma: «107.38», «107,38», «1.234,56»,
 * «1,234.56», «1.234.567», «$ 1 234», «(12,5)» o «12,5-» (negativos de
 * contabilidad). 0 si no es un número. Lo que dice del separador decimal: con
 * los dos, el de la derecha es el decimal; uno repetido es de miles; con una o
 * dos cifras después (o más de tres, o «0,420») es decimal. Con exactamente
 * tres cifras después de un solo separador («1.235», «15,000») es ambiguo y se
 * lee con `decimal` (null: de miles).
 */
function numeroConForma(texto: string, decimal: Separador | null): number {
  decimalQueDice = null
  separadorAmbiguo = null
  let t = texto.trim()
  let negativo = false
  if (t.startsWith('(') && t.endsWith(')')) { negativo = true; t = t.slice(1, -1).trim() }
  if (t.endsWith('-')) { negativo = true; t = t.slice(0, -1) }
  t = t.replace(/[^\d.,-]/g, '') // la moneda, los espacios (también los de miles), el %
  if (t.startsWith('-')) { negativo = !negativo; t = t.slice(1) }
  if (!t || t.includes('-') || !/\d/.test(t)) return 0
  const coma = t.lastIndexOf(',')
  const punto = t.lastIndexOf('.')
  let n: number
  if (coma >= 0 && punto >= 0) {
    const dec: Separador = coma > punto ? ',' : '.'
    decimalQueDice = dec
    n = Number(t.split(dec === ',' ? '.' : ',').join('').replace(dec, '.'))
  } else if (coma >= 0 || punto >= 0) {
    const sep: Separador = coma >= 0 ? ',' : '.'
    const p = coma >= 0 ? coma : punto
    if (t.indexOf(sep) !== p) {
      decimalQueDice = sep === '.' ? ',' : '.' // «1.234.567»: repetido, es de miles
      n = Number(t.split(sep).join(''))
    } else {
      const entero = t.slice(0, p)
      const despues = t.slice(p + 1)
      if (despues.length === 3 && entero.length >= 1 && entero.length <= 3 && entero[0] !== '0') {
        separadorAmbiguo = sep
        n = decimal === sep ? Number(`${entero}.${despues}`) : Number(entero + despues)
      } else {
        if (despues.length) decimalQueDice = sep
        n = Number(`${entero || '0'}.${despues || '0'}`)
      }
    }
  } else {
    n = Number(t)
  }
  return Number.isFinite(n) ? (negativo ? -n : n) : 0
}

/** Si el número, como está escrito, es ambiguo («1.235», «15,000», «-1.235»). Pura. */
export function esAmbiguo(texto: string): boolean {
  return /^\s*[-+(]?\s*\$?\s*[1-9]\d{0,2}[.,]\d{3}\s*\)?-?\s*$/.test(texto)
}

/**
 * Un número suelto, sin saber nada de su columna: lo ambiguo («15.000»), de
 * miles, como se escriben los montos acá y en inglés. Las columnas del archivo
 * se leen con ColumnaDeNumeros. Pura.
 */
export function numero(texto: string | undefined): number {
  if (!texto) return 0
  const n = Number(texto)
  if (Number.isFinite(n) && !esAmbiguo(texto)) return n
  return numeroConForma(texto, null)
}

/** Lo que hay que mostrar de una columna con números ambiguos (y cómo se leyeron). */
export type NumeroDudoso = {
  campo: CampoNumerico
  /** El primer número ambiguo, como está escrito («1.235»). */
  ejemplo: string
  /** Cómo se leyó: el separador de los ambiguos es el decimal (1,235) o de miles (1235). */
  decimal: boolean
  /** Por qué: lo dicen los otros números del archivo, la costumbre (de miles) o lo eligió quien carga. */
  por: 'archivo' | 'costumbre' | 'elegido'
  cuantos: number
}

/**
 * Los números de una columna (la venta, el margen o las unidades), leídos con lo
 * que dice toda la columna. Un número ambiguo se lee con el separador decimal
 * que ya dijo la columna. Si todavía no dijo nada: en la venta y el margen, de
 * miles (así se escriben los montos acá y en inglés); en las unidades, con el
 * que dijo otra columna del archivo («2.500» kilos en un archivo con «335.79»)
 * y, si tampoco, de miles. Desde el primer ambiguo todos se leen igual (nunca
 * dos escalas en una columna) y, si después la columna dice otra cosa, se lee
 * el archivo de nuevo (HayQueReleer) con lo que dijo. Lo que quedó ambiguo se
 * muestra antes de cargar y se puede cambiar (dudoso).
 */
export class ColumnaDeNumeros {
  /** El separador decimal que dijo la columna (el primer número que lo dice). */
  decimal: Separador | null = null
  /** Cómo se leyeron los ambiguos mientras la columna no decía nada. */
  private lectura: Separador | 'miles' | null = null
  private porArchivo = false
  private ambiguos: Record<Separador, number> = { '.': 0, ',': 0 }
  /** Solo las unidades usan lo que dijeron las otras columnas (un monto ambiguo es de miles). */
  private readonly usaElArchivo: boolean
  cuantos = 0
  ejemplo = ''
  /** Un número que dice otro separador decimal que el de la columna: la columna mezcla formatos. */
  mezcla = ''

  /**
   * `forzado`: lo que eligió quien carga o lo que se supo en una lectura anterior.
   * `archivo`: el separador decimal que dijo cualquier columna (lo comparten).
   */
  constructor(readonly campo: CampoDeNumeros, private readonly forzado: Separador | null,
              private readonly archivo: { decimal: Separador | null }) {
    this.usaElArchivo = campo === 'unidades'
  }

  leer(t: string | undefined): number {
    if (!t) return 0
    const p = t.indexOf('.')
    if (p < 0) {
      if (t.indexOf(',') < 0) {
        const n = Number(t) // «100», «-5»: lo de siempre
        if (Number.isFinite(n)) return n
      }
    } else {
      const despues = t.length - p - 1
      if (despues !== 3 && despues > 0 && t.indexOf(',') < 0 && t.indexOf('.', p + 1) < 0) {
        const n = Number(t) // «335.79»: punto decimal
        if (Number.isFinite(n)) {
          if (this.decimal !== '.') this.dice('.', t)
          return n
        }
      }
    }
    return this.lento(t)
  }

  private lento(t: string): number {
    let usar: Separador | null
    if (this.forzado) usar = this.forzado
    else if (this.decimal) usar = this.decimal
    else if (this.lectura) usar = this.lectura === 'miles' ? null : this.lectura
    else usar = this.usaElArchivo ? this.archivo.decimal : null // si es ambiguo, se fija abajo
    const n = numeroConForma(t, usar)
    const sep = separadorAmbiguo
    if (decimalQueDice) this.dice(decimalQueDice, t)
    if (sep) {
      if (!this.forzado && !this.decimal && !this.lectura) {
        this.lectura = usar ?? 'miles'
        this.porArchivo = usar !== null
      }
      this.ambiguos[sep]++
      this.cuantos++
      if (!this.ejemplo) this.ejemplo = t.trim().slice(0, 20)
    }
    return n
  }

  /** Un número dijo cuál es el separador decimal. */
  private dice(d: Separador, t: string): void {
    if (this.archivo.decimal === null) this.archivo.decimal = d
    if (this.decimal !== null) {
      if (this.decimal !== d && !this.mezcla) this.mezcla = t.trim().slice(0, 20)
      return
    }
    this.decimal = d
    if (this.forzado) {
      if (this.forzado !== d && !this.mezcla) this.mezcla = t.trim().slice(0, 20)
      return
    }
    const antes = this.lectura
    if (antes === null) return
    // Los ambiguos que ya se leyeron, ¿se leyeron como dice ahora la columna?
    for (const s of ['.', ','] as const) {
      if (this.ambiguos[s] && (antes === s) !== (d === s)) {
        const decimales: Partial<Record<CampoDeNumeros, Separador>> = {}
        decimales[this.campo] = d
        throw new HayQueReleer({ decimales },
          `«${this.ejemplo}» se había leído ${antes === s ? 'con decimales' : 'de miles'} y «${t.trim()}» dice que no`)
      }
    }
  }

  /** Si hubo números ambiguos que la columna no aclaró: cómo se leyeron, para mostrarlo y poder cambiarlo. */
  dudoso(): NumeroDudoso | null {
    if (!this.cuantos) return null
    // Lo dijo la columna misma (de entrada o en una lectura anterior): no hay duda.
    if (this.decimal && (!this.forzado || this.forzado === this.decimal)) return null
    const sep: Separador = this.ambiguos['.'] >= this.ambiguos[','] ? '.' : ','
    const usado = this.forzado ?? (this.lectura === 'miles' ? null : this.lectura)
    return {
      // El costo no se muestra aparte (no llega acá: ver Resumidor.terminar).
      campo: this.campo as CampoNumerico, ejemplo: this.ejemplo, decimal: usado === sep, cuantos: this.cuantos,
      por: this.forzado ? 'elegido' : this.porArchivo ? 'archivo' : 'costumbre',
    }
  }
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

const CON_BARRAS = /^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})(?!\d)/

/**
 * Una fecha como la escriba el archivo → AAAAMMDD como número (20261108; el
 * día en 0 si solo dice el mes), 0 si está vacía y -1 si no se entiende.
 * «2026-11-08», «2026/11/08», «08/11/2026», «8/11/26», «08-11-2026»,
 * «8-nov-2026», «8 de noviembre de 2026», «Nov 8, 2026», «20261108», la serie
 * de Excel («46334») y cualquiera de esas con la hora atrás. En «08/11/2026» el
 * día va primero (como se escribe acá) salvo con `mesPrimero` (el archivo lo
 * dijo: ver ordenDeLaFecha). Pura.
 */
export function leerFecha(texto: string | undefined, mesPrimero = false): number {
  const f = (texto ?? '').trim()
  if (!f) return 0
  let m = /^(\d{4})[-/.](\d{1,2})(?:[-/.](\d{1,2}))?(?!\d)/.exec(f)
  if (m) return Number(m[1]) * 10000 + Number(m[2]) * 100 + (m[3] ? Number(m[3]) : 0)
  m = CON_BARRAS.exec(f)
  if (m) {
    const a = Number(m[1])
    const b = Number(m[2])
    return anio(m[3]) * 10000 + (mesPrimero ? a * 100 + b : b * 100 + a)
  }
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

/**
 * Qué dice una fecha «11/02/2026» de su archivo: «dia» si la primera parte
 * pasa de 12 («15/11/2026»: el día va primero), «mes» si la segunda
 * («11/15/2026»), «ambigua» si las dos son de 1 a 12 y null si no es una fecha
 * con barras (o ninguna de las dos partes puede ser un mes). Pura.
 */
export function ordenDeLaFecha(texto: string | undefined): OrdenDeFecha | 'ambigua' | null {
  const m = CON_BARRAS.exec((texto ?? '').trim())
  if (!m) return null
  const a = Number(m[1])
  const b = Number(m[2])
  if (a < 1 || b < 1) return null
  if (a > 12 && b <= 12) return 'dia'
  if (b > 12 && a <= 12) return 'mes'
  return a <= 12 && b <= 12 ? 'ambigua' : null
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

/** Si una celda es un número o una fecha (lo que trae una fila de compras y no la de los nombres). */
function esDato(t: string): boolean {
  return /^[-+($]*\s*[\d.,]+\s*[)-]?$/.test(t) || (/\d/.test(t) && leerFecha(t) > 0)
}

/**
 * Si una fila parece de datos y no de nombres de columnas: dos o más celdas son
 * números o fechas (una compra trae el cliente, la fecha y la venta) y son por
 * lo menos un tercio de las llenas (una fila de compras puede traer muchos
 * textos: sucursal, canal, producto, marca…). Solo para decidir si un archivo
 * no tiene los nombres de las columnas: las filas de compras nunca se eligen
 * con esto (en una hoja que sigue a otra, todo es datos). Pura.
 */
export function pareceDeDatos(celdas: readonly string[]): boolean {
  let llenas = 0
  let datos = 0
  for (const c of celdas) {
    const t = c.trim()
    if (!t) continue
    llenas++
    if (esDato(t)) datos++
  }
  return datos >= 2 && datos * 3 >= llenas
}
