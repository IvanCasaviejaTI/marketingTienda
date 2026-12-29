/**
 * Los archivos del pedido de una tarea (0089). Ivan (24/11/2026): "en el
 * brief de las tareas deberíamos poder adjuntar archivos, como el Excel por
 * ejemplo".
 *
 * Lo mismo que controla el servidor (backend/app/services/adjuntos.py), para
 * decirlo antes de mandar: qué tipos, cuánto pesa cada uno y cuántos por
 * tarea. El servidor además mira que adentro sea lo que dice la extensión.
 *
 * Puro (sin React ni la API): se prueba solo con `npm run test:adjuntos`.
 */
import { pesoLegible } from './zip'

/** Lo que viene del servidor por cada archivo. */
export type Adjunto = {
  id: string
  nombre: string
  /** El tipo (application/pdf, image/png…). */
  tipo: string
  tamano: number
  fecha: string | null
  puedoSacar: boolean
}

export const MAX_BYTES_ADJUNTO = 10 * 1024 * 1024
export const MAX_ADJUNTOS = 5
/** Los comentarios de la tarjeta también llevan archivos (01/12/2026, Ivan:
 *  «acá tendrías que poner adjunto también»), con este mismo sistema: los
 *  mismos tipos y pesos, hasta estos por comentario. No cuentan entre los
 *  del pedido. */
export const MAX_ADJUNTOS_POR_COMENTARIO = 5

const EXTENSIONES: Record<string, ClaseDeArchivo> = {
  xlsx: 'excel', xls: 'excel', csv: 'csv', pdf: 'pdf', docx: 'word', doc: 'word',
  jpg: 'imagen', jpeg: 'imagen', png: 'imagen', webp: 'imagen', gif: 'imagen', zip: 'zip',
}

export type ClaseDeArchivo = 'excel' | 'csv' | 'pdf' | 'word' | 'imagen' | 'zip' | 'otro'

/** Para el `accept` del selector de archivos: el navegador muestra solo estos. */
export const ACEPTA_ADJUNTOS = Object.keys(EXTENSIONES).map(e => `.${e}`).join(',')

export const QUE_SE_PUEDE = 'Excel, CSV, PDF, Word, imágenes (JPG, PNG, WEBP o GIF) y ZIP'

export function extension(nombre: string): string {
  const i = nombre.lastIndexOf('.')
  return i >= 0 ? nombre.slice(i + 1).toLowerCase() : ''
}

/** Qué es, por la extensión: para el ícono. Pura. */
export function claseDeArchivo(nombre: string): ClaseDeArchivo {
  return EXTENSIONES[extension(nombre)] ?? 'otro'
}

/** Por qué no se puede adjuntar, o null si se puede. Pura. */
export function problemaConArchivo(nombre: string, tamano: number): string | null {
  if (!(extension(nombre) in EXTENSIONES)) return `«${nombre}»: ese tipo de archivo no se puede adjuntar. Se puede: ${QUE_SE_PUEDE}.`
  if (tamano <= 0) return `«${nombre}» está vacío.`
  if (tamano > MAX_BYTES_ADJUNTO) {
    return `«${nombre}» pesa ${pesoLegible(tamano)}: hasta ${pesoLegible(MAX_BYTES_ADJUNTO)} por archivo. Si es más grande, dejá el link en el detalle.`
  }
  return null
}

/** Cuántos bytes del principio se leen para saber qué es (lo mismo que mira el servidor en un CSV). */
export const BYTES_PARA_RECONOCER = 65536

const empiezaCon = (b: Uint8Array, firma: number[], desde = 0) => firma.every((x, i) => b[desde + i] === x)
const ZIP = [0x50, 0x4b, 0x03, 0x04]
const OLE = [0xd0, 0xcf, 0x11, 0xe0, 0xa1, 0xb1, 0x1a, 0xe1]
const conTexto = (b: Uint8Array, texto: string, hasta: number) => {
  const firma = [...texto].map(c => c.charCodeAt(0))
  for (let i = 0; i + firma.length <= Math.min(b.length, hasta); i++) if (empiezaCon(b, firma, i)) return true
  return false
}

/** Qué tiene que tener adentro cada extensión, y cómo se dice: lo mismo que
 *  TIPOS en backend/app/services/adjuntos.py (un Excel o un Word nuevos son
 *  un ZIP: acá se mira solo eso, el servidor además mira las carpetas). */
const CONTENIDO: Record<string, { como: string; es: (b: Uint8Array) => boolean }> = {
  xlsx: { como: 'un Excel', es: b => empiezaCon(b, ZIP) },
  xls: { como: 'un Excel', es: b => empiezaCon(b, OLE) },
  csv: { como: 'un CSV', es: b => !b.includes(0) },
  pdf: { como: 'un PDF', es: b => conTexto(b, '%PDF-', 1024) },
  docx: { como: 'un Word', es: b => empiezaCon(b, ZIP) },
  doc: { como: 'un Word', es: b => empiezaCon(b, OLE) },
  jpg: { como: 'una imagen JPG', es: b => empiezaCon(b, [0xff, 0xd8, 0xff]) },
  jpeg: { como: 'una imagen JPG', es: b => empiezaCon(b, [0xff, 0xd8, 0xff]) },
  png: { como: 'una imagen PNG', es: b => empiezaCon(b, [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]) },
  webp: { como: 'una imagen WEBP', es: b => conTexto(b, 'RIFF', 4) && empiezaCon(b, [0x57, 0x45, 0x42, 0x50], 8) },
  gif: { como: 'una imagen GIF', es: b => conTexto(b, 'GIF87a', 6) || conTexto(b, 'GIF89a', 6) },
  zip: { como: 'un ZIP', es: b => empiezaCon(b, ZIP) || empiezaCon(b, [0x50, 0x4b, 0x05, 0x06]) },
}

/**
 * Si lo de adentro no es lo que dice la extensión (un .svg renombrado a
 * .png), por qué: con las mismas palabras que el servidor. Null si coincide
 * o si no se sabe. Se mira al elegirlo (H-096, 26/11/2026): antes lo
 * rechazaba el servidor recién después de crear la tarea, y el pedido le
 * llegaba a la agencia sin el archivo. `inicio`: los primeros
 * BYTES_PARA_RECONOCER bytes. Pura.
 */
export function contenidoQueNoCoincide(nombre: string, inicio: Uint8Array): string | null {
  const tipo = CONTENIDO[extension(nombre)]
  if (!tipo || inicio.length === 0 || tipo.es(inicio)) return null
  return `«${nombre}» dice ser ${tipo.como} pero adentro es otra cosa (¿le cambiaron la extensión?). Guardalo de nuevo desde el programa con el que se hizo.`
}

type ArchivoElegido = { name: string; size: number }

/**
 * Los archivos elegidos después de sumar `nuevos` a `actuales`: sin los que
 * no se pueden adjuntar, sin repetir uno que ya estaba (mismo nombre y
 * peso) y hasta completar el tope (MAX_ADJUNTOS por tarea, o lo que diga
 * `tope`, con el `por` del aviso: «por comentario») contando los
 * `yaGuardados`. Lo que quedó afuera va en `avisos`, para decírselo a la
 * persona. Pura.
 */
export function sumarArchivos<T extends ArchivoElegido>(
  actuales: T[], nuevos: T[], yaGuardados = 0, { tope = MAX_ADJUNTOS, por = 'tarea' }: { tope?: number; por?: string } = {},
): { lista: T[]; avisos: string[] } {
  const lista = [...actuales]
  const avisos: string[] = []
  let sinLugar = 0
  for (const a of nuevos) {
    const problema = problemaConArchivo(a.name, a.size)
    if (problema) { avisos.push(problema); continue }
    if (lista.some(x => x.name === a.name && x.size === a.size)) continue
    if (yaGuardados + lista.length >= tope) { sinLugar++; continue }
    lista.push(a)
  }
  if (sinLugar > 0) {
    avisos.push(`Hasta ${tope} archivos por ${por}: ${sinLugar === 1 ? 'uno quedó afuera' : `${sinLugar} quedaron afuera`}.`)
  }
  return { lista, avisos }
}

/** Si es una imagen que se comprime en el navegador antes de subirla, como
 *  las de las entregas (1600 px, JPEG): una foto del teléfono pesa 3-8 MB y
 *  queda en unos cientos de KB (la base es de 500 MB para todo). El GIF
 *  no: se perdería la animación, y suelen ser chicos. Pura. */
export function seComprime(nombre: string): boolean {
  return ['jpg', 'jpeg', 'png', 'webp'].includes(extension(nombre))
}

/** El nombre de la imagen ya comprimida (sale en JPEG): «Foto 1.PNG» →
 *  «Foto 1.jpg». Pura. */
export function nombreComoJpg(nombre: string): string {
  const i = nombre.lastIndexOf('.')
  const base = (i > 0 ? nombre.slice(0, i) : nombre).trim() || 'imagen'
  return `${base}.jpg`
}

/** Si un archivo adjunto se muestra como imagen (miniatura que se abre), por
 *  su tipo o, si no vino, por la extensión. Pura. */
export function esImagen(tipo: string | null | undefined, nombre: string): boolean {
  return (tipo ?? '').startsWith('image/') || claseDeArchivo(nombre) === 'imagen'
}

/** "1 archivo", "3 archivos". */
export function cuantosArchivos(n: number): string {
  return `${n} ${n === 1 ? 'archivo' : 'archivos'}`
}

/** El aviso de que cambiaron los archivos de una tarea (se subieron desde
 *  el formulario de alta, que ya se cerró): la ficha que los muestra los
 *  vuelve a pedir. */
export const EVENTO_ADJUNTOS = 'calendario:adjuntos'

export function avisarQueCambiaronAdjuntos(tareaId: string): void {
  if (typeof window !== 'undefined') window.dispatchEvent(new CustomEvent(EVENTO_ADJUNTOS, { detail: tareaId }))
}
