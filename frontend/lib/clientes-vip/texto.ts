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
// UTF-8 se controla en todo el archivo, no solo al principio: si una tilde
// rompe más abajo, se vuelve a leer en Windows-1252 (HayQueReleer). El
// «Excel» que en realidad es una página (una tabla HTML o el XML de Excel
// 2003) se lee con tabla.ts.
// ---------------------------------------------------------------------------
import { HayQueReleer } from './formatos'
import { ArchivoInvalido } from './resumen'

export type TipoDeArchivo = 'excel' | 'zip' | 'texto' | 'tabla'

/** El Excel binario: hay que guardarlo como .xlsx (adentro de un zip también). */
export const ES_XLSB = 'Es un Excel binario (.xlsb): abrilo con Excel y guardalo como «Libro de Excel (.xlsx)», y cargá ese.'

/** Lo que no es una tabla, por la extensión, con qué decirle a quien carga. */
const NO_SIRVEN: [RegExp, string][] = [
  [/\.ods$/i, 'Es una planilla de LibreOffice (.ods): abrila y guardala como .xlsx o como CSV.'],
  [/\.xlsb$/i, ES_XLSB],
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
  if (empieza(0x25, 0x50, 0x44, 0x46)) throw new ArchivoInvalido(NO_SIRVEN[2][1]) // «%PDF»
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

/** Cuántos bytes se miran para elegir la codificación (en el CSV de Excel las tildes de «Categoría»
 *  suelen estar en la primera fila; si aparecen después, el UTF-8 estricto lo nota igual). */
const MUESTRA = 1 << 20

function unir(partes: Uint8Array[], total: number): Uint8Array {
  if (partes.length === 1) return partes[0]
  const todo = new Uint8Array(total)
  let o = 0
  for (const p of partes) { todo.set(p, o); o += p.byteLength }
  return todo
}

/**
 * Lee un CSV o un .txt de a pedazos y se lo pasa al Resumidor. `avisar`, para la barra de avance.
 * `nombre`: el del CSV adentro del zip ('' si es el archivo suelto); `codificacion`: la que se supo en
 * una lectura anterior. Si se eligió UTF-8 y más abajo aparece algo que no lo es (una tilde de
 * Windows-1252 después del primer mega), se avisa para leerlo de nuevo en Windows-1252.
 */
export async function leerTexto(flujo: ReadableStream<Uint8Array>, destino: { agregarTexto(texto: string): void },
                                avisar: () => void = () => {}, nombre = '', codificacion?: string): Promise<void> {
  const lector = flujo.getReader()
  let decodificador: TextDecoder | null = null
  let primeros: Uint8Array[] = []
  let juntados = 0
  const decodificar = (b: Uint8Array | undefined, seguir: boolean) => {
    try {
      return decodificador!.decode(b, { stream: seguir })
    } catch {
      throw new HayQueReleer({ codificacion: { [nombre]: 'windows-1252' } },
        `${nombre ? `«${nombre}»` : 'el archivo'} no es UTF-8: tiene tildes de Windows`)
    }
  }
  try {
    for (;;) {
      const { value, done } = await lector.read()
      if (!decodificador) {
        if (value) { primeros.push(value); juntados += value.byteLength }
        if (!done && juntados < MUESTRA) continue
        const muestra = unir(primeros, juntados)
        primeros = []
        const cod = codificacion ?? codificacionDe(muestra)
        // UTF-8 estricto: si algo no lo es, avisa (en vez de poner «�» y seguir).
        decodificador = new TextDecoder(cod, cod === 'utf-8' ? { fatal: true } : undefined)
        destino.agregarTexto(decodificar(muestra, true))
      } else if (value) {
        destino.agregarTexto(decodificar(value, true))
      }
      if (done) break
      avisar()
    }
    const fin = decodificador ? decodificar(undefined, false) : ''
    if (fin) destino.agregarTexto(fin)
  } catch (err) {
    await lector.cancel().catch(() => {})
    throw err
  }
}
