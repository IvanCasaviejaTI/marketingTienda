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
// DecompressionStream del navegador. Cada fila se pasa al Resumidor como una
// línea de CSV (separada por ;): de ahí en más es lo mismo que el CSV.
// ---------------------------------------------------------------------------
import { normalizarColumna } from './resumen'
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

const DIA_MS = 86_400_000
const BASE_EXCEL = Date.UTC(1899, 11, 30)

/** Una fecha de Excel (días desde 1900) → «AAAA-MM-DD». Pura. */
export function fechaDeSerie(serie: number): string {
  return new Date(BASE_EXCEL + Math.floor(serie) * DIA_MS).toISOString().slice(0, 10)
}

/** Las hojas, en el orden del libro, con la ruta de su XML adentro del zip. Pura. */
export function hojasEnOrden(libro: string, relaciones: string): { nombre: string; ruta: string }[] {
  const destino = new Map<string, string>()
  for (const m of relaciones.matchAll(/<Relationship\b([^>]*)\/?>/g)) {
    const id = /\bId="([^"]+)"/.exec(m[1])?.[1]
    const target = /\bTarget="([^"]+)"/.exec(m[1])?.[1]
    if (id && target) destino.set(id, target.startsWith('/') ? target.slice(1) : `xl/${target}`)
  }
  const hojas: { nombre: string; ruta: string }[] = []
  let n = 0
  for (const m of libro.matchAll(/<sheet\b([^>]*)\/?>/g)) {
    n++
    const nombre = desescapar(/\bname="([^"]*)"/.exec(m[1])?.[1] ?? `Hoja ${n}`)
    const rid = /\br:id="([^"]+)"/.exec(m[1])?.[1]
    hojas.push({ nombre, ruta: (rid && destino.get(rid)) || `xl/worksheets/sheet${n}.xml` })
  }
  return hojas
}

const CELDA = /<c\b([^>]*?)(?:\/>|>([\s\S]*?)<\/c>)/g

/**
 * Lee el XML de una hoja de a pedazos y devuelve cada fila como una lista de
 * textos (las celdas que faltan, vacías). Los pedazos pueden cortar una fila
 * por la mitad: lo que queda se guarda para el próximo.
 */
export class LectorDeHoja {
  private resto = ''

  constructor(private readonly compartidos: readonly string[], private readonly onFila: (celdas: string[]) => void) {}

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
      if (buf[finEtiqueta - 1] === '/') { desde = finEtiqueta + 1; continue } // una fila vacía
      const j = buf.indexOf('</row>', finEtiqueta)
      if (j < 0) { this.resto = buf.slice(i); return }
      this.fila(buf.slice(finEtiqueta + 1, j))
      desde = j + 6
    }
  }

  private fila(xml: string): void {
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
        valor = tipo === 's' ? (this.compartidos[Number(v)] ?? '') : desescapar(v)
      }
      while (celdas.length < col) celdas.push('')
      celdas[col] = valor
    }
    if (celdas.length) this.onFila(celdas)
  }
}

/** Lo que necesita del Resumidor (resumen.ts). */
export type DestinoDelExcel = {
  nuevoArchivo(nombre?: string): void
  continuarEn(nombre: string): void
  agregarTexto(texto: string): void
}

/** Una fila como línea de CSV para el Resumidor: la fecha de Excel pasa a «AAAA-MM-DD» y un «;» o un
 *  salto de línea adentro de un texto no puede cortar la fila. Pura. */
export function lineaDeCsv(celdas: readonly string[], columnaFecha: number): string {
  return celdas.map((c, i) => {
    if (i === columnaFecha && /^\d+(\.\d+)?$/.test(c)) return fechaDeSerie(Number(c))
    return c.includes(';') || c.includes('\n') || c.includes('\r') ? c.replace(/[;\r\n]+/g, ' ') : c
  }).join(';')
}

async function texto(archivo: Blob, e: EntradaZip): Promise<string> {
  let flujo: ReadableStream<Uint8Array> = archivo.slice(e.inicio, e.inicio + e.tamano).stream()
  if (e.metodo === 8) flujo = flujo.pipeThrough(new DecompressionStream('deflate-raw') as unknown as TransformStream<Uint8Array, Uint8Array>)
  return new Response(flujo).text()
}

/**
 * Lee todas las hojas del Excel y le pasa las filas al Resumidor. La primera
 * hoja tiene que empezar con los nombres de las columnas; una hoja que no los
 * trae sigue a la anterior (lo que hace Excel cuando no entran en una).
 * `leidos` cuenta los bytes del archivo para la barra de avance.
 */
export async function leerExcel(archivo: Blob, destino: DestinoDelExcel, leidos: (bytes: number) => void,
                                avisar: () => void): Promise<void> {
  if (typeof DecompressionStream === 'undefined') {
    throw new XlsxInvalido('Este navegador no puede abrir el Excel. Usá Chrome o Edge actualizados.')
  }
  const quiero = (n: string) => n === 'xl/workbook.xml' || n === 'xl/_rels/workbook.xml.rels'
    || n === 'xl/sharedStrings.xml' || /^xl\/worksheets\/[^/]+\.xml$/.test(n)
  let entradas: EntradaZip[]
  try {
    entradas = await entradasDelZip(archivo, quiero)
  } catch {
    throw new XlsxInvalido('El archivo no parece un Excel (.xlsx). Si es un .xls viejo, guardalo como .xlsx o como CSV.')
  }
  const por = new Map(entradas.map(e => [e.nombre, e]))
  const libro = por.get('xl/workbook.xml')
  if (!libro) throw new XlsxInvalido('El archivo no parece un Excel (.xlsx).')
  const rels = por.get('xl/_rels/workbook.xml.rels')
  const compartidos = por.has('xl/sharedStrings.xml') ? textosCompartidos(await texto(archivo, por.get('xl/sharedStrings.xml')!)) : []
  const hojas = hojasEnOrden(await texto(archivo, libro), rels ? await texto(archivo, rels) : '')

  let columnaFecha = -1
  let hayCabecera = false
  for (const hoja of hojas) {
    const e = por.get(hoja.ruta)
    if (!e) continue
    let primera = true
    const lineas: string[] = []
    const soltar = () => {
      if (lineas.length) destino.agregarTexto(lineas.join('\n') + '\n')
      lineas.length = 0
    }
    const lector = new LectorDeHoja(compartidos, celdas => {
      if (primera) {
        primera = false
        const nombres = celdas.map(normalizarColumna)
        if (nombres.includes('id_cliente')) {
          destino.nuevoArchivo(hoja.nombre)
          columnaFecha = nombres.indexOf('fecha')
          hayCabecera = true
          lineas.push(nombres.join(';'))
          return
        }
        if (!hayCabecera) {
          throw new XlsxInvalido(`La hoja «${hoja.nombre}» no empieza con los nombres de las columnas (id_cliente, id_ticket, fecha…).`)
        }
        destino.continuarEn(hoja.nombre)
      }
      lineas.push(lineaDeCsv(celdas, columnaFecha))
    })
    let flujo: ReadableStream<Uint8Array> = archivo.slice(e.inicio, e.inicio + e.tamano).stream().pipeThrough(new TransformStream<Uint8Array, Uint8Array>({
      transform(trozo, control) { leidos(trozo.byteLength); control.enqueue(trozo) },
    }))
    if (e.metodo === 8) flujo = flujo.pipeThrough(new DecompressionStream('deflate-raw') as unknown as TransformStream<Uint8Array, Uint8Array>)
    const lector2 = flujo.pipeThrough(new TextDecoderStream('utf-8') as unknown as ReadableWritablePair<string, Uint8Array>).getReader()
    for (;;) {
      const { value, done } = await lector2.read()
      if (done) break
      lector.agregar(value)
      soltar()
      avisar()
    }
    soltar()
  }
  if (!hayCabecera) throw new XlsxInvalido('El Excel no tiene ninguna hoja con los nombres de las columnas (id_cliente, id_ticket, fecha…).')
}
