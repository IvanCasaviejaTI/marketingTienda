// ---------------------------------------------------------------------------
// La ficha de cada archivo que sube la agencia (31/12/2026).
//
// Ivan: «En la preview de las imágenes donde las comparamos o aprobamos o
// marcamos cambios, tenemos que ver la información del archivo: si es JPG,
// PNG, SVG, cuánto mide, cuánto pesa. Es información que precisamos sí o sí
// porque muchas veces eso llega mal».
//
// De cada archivo, lo del ORIGINAL (no la vista previa de 1600 px): el
// formato (el real, por sus primeros bytes, cuando el servidor lo pudo leer;
// si el nombre dice otra cosa, se avisa), la medida en px y lo que pesa. Y
// contra lo pedido, la medida de su pieza: «Pedido 1920×416 · Llegó
// 1920×400», con la palabra («Coincide», «No coincide») y no solo el color.
// Si no es de ninguna medida del pedido, se compara con la más parecida.
//
// El catálogo de tipos de tarea no pide ni formato ni peso: de eso no se
// inventan topes, solo se muestra. Los archivos de antes del 31/12/2026 no
// tienen peso ni formato: «—». Quién es de qué pieza lo decidió el servidor
// al recibirlo (`pieza` y `coincide`, ver nombres_de_archivos.py): acá solo se
// busca la medida de esa pieza en el pedido.
//
// Este archivo es puro (sin React ni '@/') a propósito: se prueba con
// ficha.test.ts.
// ---------------------------------------------------------------------------

import type { ArchivoDeVersion } from './entregas'
import { extensionDe } from './nombres'
import { esExacta, type Pieza } from './piezas'

/** Lo que se muestra cuando un dato no se sabe (los archivos de antes). */
export const SIN_DATO = '—'

/** Lo que mira la ficha de un archivo. */
export type ArchivoParaFicha = Pick<ArchivoDeVersion, 'original' | 'clase' | 'ancho' | 'alto' | 'pieza' | 'coincide'>
  & Partial<Pick<ArchivoDeVersion, 'peso' | 'tipo' | 'nomenclatura'>>

/** Cada formato conocido por su tipo, con las extensiones que le corresponden. */
const FORMATOS: Record<string, { nombre: string; extensiones: string[] }> = {
  'image/jpeg': { nombre: 'JPG', extensiones: ['jpg'] },
  'image/png': { nombre: 'PNG', extensiones: ['png'] },
  'image/svg+xml': { nombre: 'SVG', extensiones: ['svg'] },
  'image/webp': { nombre: 'WebP', extensiones: ['webp'] },
  'image/gif': { nombre: 'GIF', extensiones: ['gif'] },
  'image/avif': { nombre: 'AVIF', extensiones: ['avif'] },
  'image/heic': { nombre: 'HEIC', extensiones: ['heic'] },
  'image/heif': { nombre: 'HEIF', extensiones: ['heif'] },
  'image/bmp': { nombre: 'BMP', extensiones: ['bmp'] },
  'image/tiff': { nombre: 'TIFF', extensiones: ['tif', 'tiff'] },
  'application/pdf': { nombre: 'PDF', extensiones: ['pdf'] },
  'video/mp4': { nombre: 'MP4', extensiones: ['mp4'] },
  'video/quicktime': { nombre: 'MOV', extensiones: ['mov'] },
  'video/x-m4v': { nombre: 'M4V', extensiones: ['m4v'] },
  'video/webm': { nombre: 'WebM', extensiones: ['webm'] },
}

/** «PNG», «SVG», «PDF» por el tipo del original; uno que no está en la lista,
 *  por lo que va después de la barra («image/x-icon» → «ICON»); null si no
 *  hay tipo (un archivo de antes). Pura. */
export function formatoDeTipo(tipo: string | null | undefined): string | null {
  const limpio = (tipo ?? '').trim().toLowerCase()
  if (!limpio) return null
  const conocido = FORMATOS[limpio]
  if (conocido) return conocido.nombre
  const sub = limpio.split('/')[1]?.replace(/^x-/, '').replace(/\+.*$/, '')
  return sub ? sub.toUpperCase() : null
}

/** La extensión con la que llegó el archivo, si no es la de su formato real
 *  («.png» de un JPG: pasa, y es justo lo que «llega mal»); null si coincide,
 *  si no tiene extensión o si el formato no es uno conocido. Pura. */
export function extensionQueNoCoincide(original: string, tipo: string | null | undefined): string | null {
  const conocido = FORMATOS[(tipo ?? '').trim().toLowerCase()]
  const ext = extensionDe(original)
  if (!conocido || !ext) return null
  return conocido.extensiones.includes(ext) ? null : `.${ext}`
}

/** «850 B», «48 KB», «1,2 MB», «1,5 GB»: lo que pesa el original. Pura. */
export function pesoDelArchivo(bytes: number | null | undefined): string {
  if (bytes == null || !Number.isFinite(bytes) || bytes < 0) return SIN_DATO
  if (bytes < 1024) return `${Math.round(bytes)} B`
  const conComa = (n: number) => n.toFixed(1).replace('.', ',').replace(/,0$/, '')
  if (bytes >= 1024 ** 3) return `${conComa(bytes / 1024 ** 3)} GB`
  if (bytes >= 1024 ** 2) return `${conComa(bytes / 1024 ** 2)} MB`
  return `${Math.round(bytes / 1024)} KB`
}

/** «1920×416»; null si no se pudo medir. */
function medida(ancho: number | null, alto: number | null): string | null {
  return ancho && alto ? `${ancho}×${alto}` : null
}

/** «1920×416» de una pieza con medida; «4:5 (proporción)» de una de las que
 *  importa solo la proporción (redes). */
function medidaPedida(p: Pieza): string {
  return p.proporcion ? `${p.ancho}:${p.alto} (proporción)` : `${p.ancho}×${p.alto}`
}

/** La pieza del pedido que más se parece a una imagen que no es de ninguna:
 *  la de menor diferencia de ancho y alto (en proporción a lo pedido); de las
 *  de proporción, por la proporción. A igual diferencia, la primera del
 *  pedido. Null si el pedido no tiene piezas. Pura. */
export function piezaMasParecida(ancho: number, alto: number, piezas: readonly Pieza[]): Pieza | null {
  let mejor: Pieza | null = null
  let menor = Infinity
  for (const p of piezas) {
    if (!(p.ancho > 0 && p.alto > 0)) continue
    const diferencia = p.proporcion
      ? Math.abs((ancho / alto) / (p.ancho / p.alto) - 1) * 2
      : Math.abs(ancho - p.ancho) / p.ancho + Math.abs(alto - p.alto) / p.alto
    if (diferencia < menor) { menor = diferencia; mejor = p }
  }
  return mejor
}

/** Cómo quedó un archivo contra lo pedido. `estado`: 'bien' (es de una medida
 *  del pedido), 'mal' (no es de ninguna) o 'sin-medir' (es una imagen y no se
 *  pudo medir). `veredicto` es la palabra, para no decirlo solo con el color. */
export type ContraLoPedido = {
  estado: 'bien' | 'mal' | 'sin-medir'
  veredicto: string
  /** «Pedido 1920×416»: la de su pieza o, si no coincide, la más parecida. */
  pedido: string | null
  /** «Llegó 1920×400»; null si no se pudo medir. */
  llego: string | null
  /** Lo que aclara: «Más grande, con la misma proporción», «La más parecida: Header (web)». */
  nota: string | null
}

/** El archivo contra lo pedido; null si no hay con qué compararlo (un PDF o
 *  un video, o un pedido sin medidas en px, como las cenefas). Pura. */
export function contraLoPedido(archivo: ArchivoParaFicha, piezas: readonly Pieza[] = []): ContraLoPedido | null {
  if (archivo.clase !== 'imagen') return null
  const llego = medida(archivo.ancho, archivo.alto)
  if (!llego) {
    return piezas.length > 0
      ? { estado: 'sin-medir', veredicto: 'No se pudo medir', pedido: null, llego: null, nota: 'No se puede comparar con lo pedido' }
      : null
  }
  const ancho = archivo.ancho as number
  const alto = archivo.alto as number
  if (archivo.coincide === true) {
    const p = piezas.find(x => x.nombre === archivo.pieza)
    if (!p) {
      // El pedido cambió después de que llegó: se sabe la pieza, no su medida.
      return { estado: 'bien', veredicto: 'Coincide', pedido: null, llego: `Llegó ${llego}`, nota: archivo.pieza ? `Es «${archivo.pieza}»` : null }
    }
    const nota = p.proporcion || esExacta({ ancho, alto }, p) ? null : 'Más grande, con la misma proporción'
    return { estado: 'bien', veredicto: 'Coincide', pedido: `Pedido ${medidaPedida(p)}`, llego: `Llegó ${llego}`, nota }
  }
  if (archivo.coincide === false) {
    const p = piezaMasParecida(ancho, alto, piezas)
    return {
      estado: 'mal', veredicto: 'No coincide', pedido: p ? `Pedido ${medidaPedida(p)}` : null, llego: `Llegó ${llego}`,
      nota: p ? `No es de ninguna medida del pedido. La más parecida: ${p.nombre}` : 'No es de ninguna medida del pedido',
    }
  }
  // null: cuando llegó, el pedido no tenía piezas con medida.
  return null
}

/** La ficha entera de un archivo: formato, medida y peso del original (con
 *  «—» lo que no se sabe), si el nombre dice otro formato y cómo quedó
 *  contra lo pedido. Pura. */
export type Ficha = {
  formato: string
  /** «.png» si el nombre dice otro formato que el real; null si no. */
  extensionDistinta: string | null
  medida: string
  peso: string
  contra: ContraLoPedido | null
}

export function fichaDeArchivo(archivo: ArchivoParaFicha, piezas: readonly Pieza[] = []): Ficha {
  const formato = formatoDeTipo(archivo.tipo)
  const enPx = medida(archivo.ancho, archivo.alto)
  return {
    formato: formato ?? SIN_DATO,
    extensionDistinta: extensionQueNoCoincide(archivo.original, archivo.tipo),
    medida: enPx ? `${enPx} px` : SIN_DATO,
    peso: pesoDelArchivo(archivo.peso),
    contra: contraLoPedido(archivo, piezas),
  }
}
