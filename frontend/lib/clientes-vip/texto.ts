// ---------------------------------------------------------------------------
// Clientes VIP: qué archivo trajo quien carga y cómo se lee su texto.
//
// Ivan (15/12/2026): «lo ideal es que pueda venir alguien con el formato que
// quiera y subir el excel, el csv o lo que sea que tenga». El tipo sale de
// los primeros bytes y no solo del nombre: un .xlsx renombrado, un .csv que
// en realidad es un zip o un .xls viejo de verdad (ese no se puede leer acá y
// se dice cómo guardarlo). El texto se lee en la codificación en que viene:
// UTF-8 (el de siempre), Windows-1252 (el «CSV (delimitado por comas)» que
// guarda Excel en Windows: leído como UTF-8, «Categoría» salía «Categor�a» y
// la columna no se reconocía) o UTF-16 (el «Texto Unicode» de Excel). El
// «Excel» que en realidad es una página (una tabla HTML o el XML de Excel
// 2003) se lee con tabla.ts.
// ---------------------------------------------------------------------------
import { ArchivoInvalido } from './resumen'

export type TipoDeArchivo = 'excel' | 'zip' | 'texto' | 'tabla'

/** Lo que no es una tabla, por la extensión, con qué decirle a quien carga. */
const NO_SIRVEN: [RegExp, string][] = [
  [/\.ods$/i, 'Es una planilla de LibreOffice (.ods): abrila y guardala como .xlsx o como CSV.'],
  [/\.(pdf|docx?|pptx?|jpe?g|png|gif|heic|webp)$/i, 'Ese archivo no es una planilla: hace falta el Excel, el CSV o el .txt con las compras.'],
]

/** Qué es el archivo, por sus primeros bytes y su nombre. Avisa (ArchivoInvalido) si no se puede leer. */
export async function tipoDeArchivo(archivo: Blob, nombre: string): Promise<TipoDeArchivo> {
  for (const [patron, mensaje] of NO_SIRVEN) if (patron.test(nombre)) throw new ArchivoInvalido(mensaje)
  const b = new Uint8Array(await archivo.slice(0, 4096).arrayBuffer())
  const empieza = (...x: number[]) => x.every((v, k) => b[k] === v)
  if (empieza(0x50, 0x4b)) return /\.xls[xm]$/i.test(nombre) ? 'excel' : 'zip' // «PK»: un zip (un .xlsx también lo es)
  if (empieza(0xd0, 0xcf, 0x11, 0xe0)) {
    throw new ArchivoInvalido('Es un Excel viejo (.xls): abrilo y guardalo como .xlsx (Libro de Excel), y cargalo de nuevo.')
  }
  if (empieza(0x25, 0x50, 0x44, 0x46)) throw new ArchivoInvalido(NO_SIRVEN[1][1]) // «%PDF»
  // Una página o el XML de Excel 2003: empieza con «<» (después de la marca de la codificación y espacios).
  const inicio = new TextDecoder(codificacionDe(b)).decode(b).replace(/^[\s\uFEFF]+/, '')
  if (inicio.startsWith('<') && /<(html|table|tr)\b|<workbook\b|urn:schemas-microsoft-com:office:spreadsheet/i.test(inicio)) return 'tabla'
  return 'texto'
}

/** La codificación de un texto por sus primeros bytes: la marca de UTF-16 o
 *  UTF-8, si no, UTF-8 si los bytes lo son y si no, Windows-1252. Pura. */
export function codificacionDe(b: Uint8Array): string {
  if (b[0] === 0xff && b[1] === 0xfe) return 'utf-16le'
  if (b[0] === 0xfe && b[1] === 0xff) return 'utf-16be'
  try {
    new TextDecoder('utf-8', { fatal: true }).decode(b, { stream: true })
    return 'utf-8'
  } catch {
    return 'windows-1252'
  }
}

/** Cuántos bytes se miran para elegir la codificación (con unas filas alcanza: en el CSV de Excel
 *  las tildes de «Categoría» están en la primera). */
const MUESTRA = 1 << 20

function unir(partes: Uint8Array[], total: number): Uint8Array {
  if (partes.length === 1) return partes[0]
  const todo = new Uint8Array(total)
  let o = 0
  for (const p of partes) { todo.set(p, o); o += p.byteLength }
  return todo
}

/** Lee un CSV o un .txt de a pedazos y se lo pasa al Resumidor. `avisar`, para la barra de avance. */
export async function leerTexto(flujo: ReadableStream<Uint8Array>, destino: { agregarTexto(texto: string): void },
                                avisar: () => void = () => {}): Promise<void> {
  const lector = flujo.getReader()
  let decodificador: TextDecoder | null = null
  let primeros: Uint8Array[] = []
  let juntados = 0
  for (;;) {
    const { value, done } = await lector.read()
    if (!decodificador) {
      if (value) { primeros.push(value); juntados += value.byteLength }
      if (!done && juntados < MUESTRA) continue
      const muestra = unir(primeros, juntados)
      primeros = []
      decodificador = new TextDecoder(codificacionDe(muestra))
      destino.agregarTexto(decodificador.decode(muestra, { stream: true }))
    } else if (value) {
      destino.agregarTexto(decodificador.decode(value, { stream: true }))
    }
    if (done) break
    avisar()
  }
  const fin = decodificador?.decode() ?? ''
  if (fin) destino.agregarTexto(fin)
}
