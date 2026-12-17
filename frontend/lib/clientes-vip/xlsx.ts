// ---------------------------------------------------------------------------
// Leer el Excel (.xlsx) de Clientes VIP sin librerías y sin cargarlo entero.
//
// Ivan (15/12/2026): «no podés habilitar la subida de archivos de clientes VIP
// también a xlsx, porque eso complica… las chicas quisieron subirlo y no
// pudieron». El de noviembre llega así: un .xlsx de 89 MB con dos hojas
// («Export 1», con los nombres de las columnas, y «Export 2», que sigue sin
// cabecera: Excel no deja más de un millón de filas por hoja). Adentro son
// 670 MB de XML: leerlo entero con una librería tumbaba la pestaña.
//
// Un .xlsx es un zip: se lee el índice (zip.ts), los textos compartidos
// (sharedStrings.xml, chico) y cada hoja de a pedazos con el
// DecompressionStream del navegador. Cada fila se pasa al Resumidor ya en
// celdas y con su número (el «r» de la fila: Excel no guarda las vacías): él
// busca los nombres de las columnas (puede haber un título arriba) y lee las
// fechas, también las de Excel (formatos.ts). Una hoja sin los nombres antes
// de los datos (instrucciones, un resumen) se saltea y se dice. La lista de
// hojas sale del libro (xl/workbook.xml): si una no se pudo leer, se nota.
// ---------------------------------------------------------------------------
import { HayQueElegirColumnas, type HojaDelLibro, type MotivoSinLeer } from './resumen'
import { entradasDelZip, type EntradaZip } from './zip'

export class XlsxInvalido extends Error {}

const ENTIDADES: Record<string, string> = { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" }

/** Los caracteres escapados del XML («&amp;», «&#233;»…), de vuelta. Pura. */
export function desescapar(s: string): string {
  if (!s.includes('&')) return s
  return s.replace(/&(#x[0-9a-f]+|#\d+|[a-z]+);/gi, (todo, e: string) => {
    if (e[0] === '#') {
      const n = e[1] === 'x' || e[1] === 'X' ? parseInt(e.slice(2), 16) : parseInt(e.slice(1), 10)
      return Number.isFinite(n) ? String.fromCodePoint(n) : todo
    }
    return ENTIDADES[e] ?? todo
  })
}

/** Los textos de sharedStrings.xml, en orden (una celda «t="s"» guarda el número). Pura. */
export function textosCompartidos(xml: string): string[] {
  const salida: string[] = []
  const si = /<si>([\s\S]*?)<\/si>|<si\/>/g
  const t = /<t(?:\s[^>]*)?>([\s\S]*?)<\/t>/g
  for (let m = si.exec(xml); m; m = si.exec(xml)) {
    let texto = ''
    const adentro = m[1] ?? ''
    t.lastIndex = 0
    for (let u = t.exec(adentro); u; u = t.exec(adentro)) texto += u[1]
    salida.push(desescapar(texto))
  }
  return salida
}

/** «A2» → 0, «L9» → 11, «AB10» → 27. Pura. */
export function columnaDe(ref: string): number {
  let n = 0
  for (const ch of ref) {
    const c = ch.charCodeAt(0)
    if (c < 65 || c > 90) break
    n = n * 26 + (c - 64)
  }
  return n - 1
}

/** Las hojas, en el orden del libro, con la ruta de su XML adentro del zip y si están ocultas. Pura. */
export function hojasEnOrden(libro: string, relaciones: string): { nombre: string; ruta: string; oculta: boolean }[] {
  const destino = new Map<string, string>()
  for (const m of relaciones.matchAll(/<Relationship\b([^>]*)\/?>/g)) {
    const id = /\bId="([^"]+)"/.exec(m[1])?.[1]
    const target = /\bTarget="([^"]+)"/.exec(m[1])?.[1]
    if (id && target) destino.set(id, target.startsWith('/') ? target.slice(1) : `xl/${target}`)
  }
  const hojas: { nombre: string; ruta: string; oculta: boolean }[] = []
  let n = 0
  for (const m of libro.matchAll(/<sheet\b([^>]*)\/?>/g)) {
    n++
    const nombre = desescapar(/\bname="([^"]*)"/.exec(m[1])?.[1] ?? `Hoja ${n}`)
    const rid = /\br:id="([^"]+)"/.exec(m[1])?.[1]
    const oculta = /\bstate="(hidden|veryHidden)"/.test(m[1])
    hojas.push({ nombre, ruta: (rid && destino.get(rid)) || `xl/worksheets/sheet${n}.xml`, oculta })
  }
  return hojas
}

const CELDA = /<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g

/**
 * Un número como lo guarda Excel (punto decimal, sin separador de miles) en
 * texto para el Resumidor: «1.235» sería ambiguo (¿mil doscientos treinta y
 * cinco?) y va con un cero más («1.2350», el mismo número). Pura.
 */
export function numeroDeExcel(v: string): string {
  return v.length >= 5 && v.charCodeAt(v.length - 4) === 46 && /^-?[1-9]\d{0,2}\.\d{3}$/.test(v) ? `${v}0` : v
}

/** El número de una fila de su etiqueta (`<row r="10" …>`), o undefined si no lo dice. */
function numeroDeFila(buf: string, desde: number, hasta: number): number | undefined {
  const p = buf.indexOf(' r="', desde)
  if (p < 0 || p > hasta) return undefined
  let n = 0
  for (let k = p + 4; ; k++) {
    const c = buf.charCodeAt(k) - 48
    if (c < 0 || c > 9) return k > p + 4 ? n : undefined
    n = n * 10 + c
  }
}

/**
 * Lee el XML de una hoja de a pedazos y devuelve cada fila como una lista de
 * textos (las celdas que faltan, vacías) con su número en la hoja. Los
 * pedazos pueden cortar una fila por la mitad: lo que queda se guarda para el
 * próximo. Una fila sin celdas («<row r="3"/>») va vacía.
 */
export class LectorDeHoja {
  private resto = ''

  constructor(private readonly compartidos: readonly string[],
              private readonly onFila: (celdas: string[], fila: number | undefined) => void) {}

  agregar(texto: string): void {
    const buf = this.resto + texto
    let desde = 0
    for (;;) {
      const i = buf.indexOf('<row', desde)
      if (i < 0) {
        // Puede haber quedado «<ro» cortado al final.
        this.resto = buf.slice(Math.max(desde, buf.length - 4))
        return
      }
      const finEtiqueta = buf.indexOf('>', i)
      if (finEtiqueta < 0) { this.resto = buf.slice(i); return }
      const siguiente = buf[i + 4]
      if (siguiente !== ' ' && siguiente !== '>' && siguiente !== '/') { desde = i + 4; continue } // <rowBreaks…
      if (buf[finEtiqueta - 1] === '/') { // una fila vacía
        this.onFila([], numeroDeFila(buf, i, finEtiqueta))
        desde = finEtiqueta + 1
        continue
      }
      const j = buf.indexOf('</row>', finEtiqueta)
      if (j < 0) { this.resto = buf.slice(i); return }
      this.fila(buf.slice(finEtiqueta + 1, j), numeroDeFila(buf, i, finEtiqueta))
      desde = j + 6
    }
  }

  private fila(xml: string, numero: number | undefined): void {
    const celdas: string[] = []
    let siguiente = 0
    CELDA.lastIndex = 0
    for (let m = CELDA.exec(xml); m; m = CELDA.exec(xml)) {
      const atributos = m[1]
      const ref = /\br="([A-Z]+)\d*"/.exec(atributos)?.[1]
      const col = ref ? columnaDe(ref) : siguiente
      siguiente = col + 1
      const tipo = /\bt="([^"]+)"/.exec(atributos)?.[1]
      const adentro = m[2] ?? ''
      let valor = ''
      if (tipo === 'inlineStr') {
        for (const t of adentro.matchAll(/<t(?:\s[^>]*)?>([\s\S]*?)<\/t>/g)) valor += t[1]
        valor = desescapar(valor)
      } else {
        const v = /<v>([\s\S]*?)<\/v>/.exec(adentro)?.[1] ?? ''
        valor = tipo === 's' ? (this.compartidos[Number(v)] ?? '')
          : tipo === undefined || tipo === 'n' ? numeroDeExcel(v) : desescapar(v)
      }
      while (celdas.length < col) celdas.push('')
      celdas[col] = valor
    }
    this.onFila(celdas, numero)
  }
}

/** Lo que necesita del Resumidor (resumen.ts). */
export type DestinoDelExcel = {
  nuevoArchivo(nombre?: string): void
  continuarEn(nombre: string): void
  agregarFila(celdas: string[], fila?: number): void
  readonly leyoAlgunaCabecera: boolean
  /** Las hojas como las lista el libro (para confirmar que se leyeron todas). */
  libro?(hojas: HojaDelLibro[]): void
  /** Una hoja que no se puede leer (un gráfico, o no está adentro del archivo). */
  hojaSinLeer?(nombre: string, motivo: MotivoSinLeer): void
}

/** Cuánto se reconoció de una hoja: los datos que se encontraron y, si empatan, cuántas columnas tiene. */
const cuanto = (e: HayQueElegirColumnas) => Object.keys(e.pedido.sugerido).length * 1000 + e.pedido.columnas.length

async function texto(archivo: Blob, e: EntradaZip): Promise<string> {
  let flujo: ReadableStream<Uint8Array> = archivo.slice(e.inicio, e.inicio + e.tamano).stream()
  if (e.metodo === 8) flujo = flujo.pipeThrough(new DecompressionStream('deflate-raw') as unknown as TransformStream<Uint8Array, Uint8Array>)
  return new Response(flujo).text()
}

/**
 * Lee todas las hojas del Excel y le pasa las filas al Resumidor. Una hoja
 * que no repite los nombres de las columnas sigue a la anterior (lo que hace
 * Excel cuando no entran en una). Si en una hoja no aparecen los nombres
 * (instrucciones, un resumen), se prueba con la siguiente; si no aparecen en
 * ninguna, se pregunta (HayQueElegirColumnas). `leidos` cuenta los bytes del
 * archivo para la barra de avance.
 */
export async function leerExcel(archivo: Blob, destino: DestinoDelExcel, leidos: (bytes: number) => void,
                                avisar: () => void): Promise<void> {
  if (typeof DecompressionStream === 'undefined') {
    throw new XlsxInvalido('Este navegador no puede abrir el Excel. Usá Chrome o Edge actualizados.')
  }
  const quiero = (n: string) => n === 'xl/workbook.xml' || n === 'xl/_rels/workbook.xml.rels'
    || n === 'xl/sharedStrings.xml' || /^xl\/worksheets\/[^/]+\.xml$/.test(n) || n === 'xl/workbook.bin'
  let entradas: EntradaZip[]
  try {
    entradas = await entradasDelZip(archivo, quiero)
  } catch {
    throw new XlsxInvalido('El archivo no parece un Excel (.xlsx). Si es un .xls viejo, guardalo como .xlsx o como CSV.')
  }
  const por = new Map(entradas.map(e => [e.nombre, e]))
  const libro = por.get('xl/workbook.xml')
  if (!libro) {
    throw new XlsxInvalido(por.has('xl/workbook.bin')
      ? 'Es un Excel binario (.xlsb): abrilo y guardalo como .xlsx (Libro de Excel), y cargalo de nuevo.'
      : 'El archivo no parece un Excel (.xlsx).')
  }
  const rels = por.get('xl/_rels/workbook.xml.rels')
  const compartidos = por.has('xl/sharedStrings.xml') ? textosCompartidos(await texto(archivo, por.get('xl/sharedStrings.xml')!)) : []
  const hojas = hojasEnOrden(await texto(archivo, libro), rels ? await texto(archivo, rels) : '')
  destino.libro?.(hojas.map(h => ({ nombre: h.nombre, oculta: h.oculta })))

  let primera = true
  let sinNombres: HayQueElegirColumnas | null = null
  for (const hoja of hojas) {
    const e = por.get(hoja.ruta)
    if (!e) {
      // Una hoja de gráfico, o una que no está adentro del archivo: no tiene filas, pero se dice.
      destino.hojaSinLeer?.(hoja.nombre, /chartsheets\//i.test(hoja.ruta) ? 'grafico' : 'noEncontrada')
      continue
    }
    if (primera) destino.nuevoArchivo(hoja.nombre)
    else destino.continuarEn(hoja.nombre)
    primera = false
    const lector = new LectorDeHoja(compartidos, (celdas, fila) => destino.agregarFila(celdas, fila))
    let flujo: ReadableStream<Uint8Array> = archivo.slice(e.inicio, e.inicio + e.tamano).stream().pipeThrough(new TransformStream<Uint8Array, Uint8Array>({
      transform(trozo, control) { leidos(trozo.byteLength); control.enqueue(trozo) },
    }))
    if (e.metodo === 8) flujo = flujo.pipeThrough(new DecompressionStream('deflate-raw') as unknown as TransformStream<Uint8Array, Uint8Array>)
    const lector2 = flujo.pipeThrough(new TextDecoderStream('utf-8') as unknown as ReadableWritablePair<string, Uint8Array>).getReader()
    try {
      for (;;) {
        const { value, done } = await lector2.read()
        if (done) break
        lector.agregar(value)
        avisar()
      }
    } catch (err) {
      await lector2.cancel().catch(() => {})
      // Una hoja sin los nombres de las columnas (con cliente, fecha y venta): se sigue con la
      // próxima y, si ninguna los tiene, se pregunta con la hoja que más datos reconoció.
      if (!(err instanceof HayQueElegirColumnas && err.buscando)) throw err
      if (!sinNombres || cuanto(err) > cuanto(sinNombres)) sinNombres = err
    }
  }
  if (sinNombres && !destino.leyoAlgunaCabecera) throw sinNombres
}
