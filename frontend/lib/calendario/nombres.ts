// ---------------------------------------------------------------------------
// El nombre de cada archivo que sube la agencia (02/12/2026).
//
// Ivan: «en la parte de las tarjetas de Trello, al momento en el que Publicis
// sube los archivos, los nombres de los archivos deben ser descriptivos
// realmente de lo que son esos banners: automáticamente tenés que crearle las
// medidas, asignarlo al tamaño que dé y ponerle el nombre del tipo de banner.
// Además, si son una tarea de destacados, OBLIGADAMENTE DEBEN PONER EL SKU del
// producto: si no ponen el SKU no pueden avanzar ni hacer el envío. Hartos de
// que nos manden con cualquier nombre».
//
// Cada imagen (suelta o del ZIP) se mide en su tamaño ORIGINAL, se asigna a una
// pieza del pedido con el mismo reparto que dice qué falta (piezas.ts) y se
// llama «<pieza> <ancho>x<alto>[ SKU <sku>].<ext>»: «Header (web)
// 1920x416.png», «Destacados 600x600 SKU 580735.png». Los PDF, los videos y
// las imágenes que no se pueden medir conservan su nombre (más el SKU, si la
// tarjeta lo pide); lo demás del ZIP (fuentes, .psd) no se toca.
//
// Es el espejo de backend/app/services/nombres_de_archivos.py: acá se muestra
// cómo se van a llamar mientras se arma el envío, y el servidor los vuelve a
// calcular con sus propias medidas (manda él). Las dos pruebas leen los mismos
// casos (nombres-casos.json): si una cambia, falla la otra.
//
// Este archivo es puro (sin React ni '@/') a propósito: se prueba con
// nombres.test.ts.
// ---------------------------------------------------------------------------

import { asignarPiezas, candidatas, cubre, type Medidas, type Pieza } from './piezas'

/** Hasta cuántas letras la base de un nombre y el nombre del ZIP entero. */
export const LARGO_BASE = 100
export const LARGO_ZIP = 120
/** Si la limpieza deja el texto vacío. */
export const SIN_NOMBRE = 'Pieza'

export type ClaseDeArchivo = 'imagen' | 'pdf' | 'video' | 'otro'
/** Las clases que se nombran (y que llevan el SKU si la tarjeta lo pide). */
export const CLASES: readonly ClaseDeArchivo[] = ['imagen', 'pdf', 'video']
const EXTENSIONES_IMAGEN = ['jpg', 'jpeg', 'png', 'webp']
const EXTENSIONES_VIDEO = ['mp4', 'mov', 'm4v', 'webm']

/** Sin espacios, puntos ni guiones al principio ni al final. */
const bordes = (texto: string) => texto.replace(/^[ .-]+|[ .-]+$/g, '')

/**
 * El texto en ASCII, para que el nombre sirva en Windows, macOS y
 * SharePoint/OneDrive (sin " * : < > ? / \ |):
 *
 * 1. NFKD y sin las marcas U+0300–U+036F (á → a, ñ → n, ü → u).
 * 2. Lo que no sea A-Z, a-z, 0-9, el espacio o ( ) . _ , + & % - pasa a «-»:
 *    «Búsqueda/Categoría» → «Busqueda-Categoria», «Redes 4:5» → «Redes 4-5».
 * 3. Espacios seguidos, uno; guiones seguidos, uno; sin espacios, puntos ni
 *    guiones al principio ni al final.
 * 4. Hasta `largo` letras (se corta al final y se vuelve a limpiar el final).
 *    Si queda vacío, «Pieza». Pura.
 */
export function sinCaracteresRaros(texto: string | null | undefined, largo = LARGO_BASE): string {
  let limpio = (texto ?? '').normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
  limpio = limpio.replace(/[^A-Za-z0-9 ().,_+&%-]/g, '-')
  limpio = bordes(limpio.replace(/ {2,}/g, ' ').replace(/-{2,}/g, '-'))
  limpio = bordes(limpio.slice(0, largo))
  return limpio || SIN_NOMBRE
}

/** ["Banners/", "Artboard 1.png"]: la carpeta (con su «/») y el archivo. */
function partirRuta(nombre: string): [string, string] {
  const corte = nombre.lastIndexOf('/') + 1
  return [nombre.slice(0, corte), nombre.slice(corte)]
}

/** ["Artboard 1", "png"]: sin la extensión y la extensión tal cual. Un punto al
 *  principio («.DS_Store») no es una extensión. */
function partirExtension(archivo: string): [string, string] {
  const punto = archivo.lastIndexOf('.')
  if (punto <= 0) return [archivo, '']
  return [archivo.slice(0, punto), archivo.slice(punto + 1)]
}

/** La extensión del archivo, en minúscula y sin el punto («jpeg» queda «jpg»);
 *  vacía si no tiene. Pura. */
export function extensionDe(nombre: string | null | undefined): string {
  const ext = partirExtension(partirRuta(nombre ?? '')[1])[1].toLowerCase()
  return ext === 'jpeg' ? 'jpg' : ext
}

/** Qué es el archivo para nombrarlo, por su extensión: 'imagen' (JPG, PNG,
 *  WebP), 'pdf', 'video' (MP4, MOV, M4V, WebM) u 'otro' (no se toca). Pura. */
export function claseParaNombre(nombre: string | null | undefined): ClaseDeArchivo {
  const ext = extensionDe(nombre)
  if (EXTENSIONES_IMAGEN.includes(ext)) return 'imagen'
  if (ext === 'pdf') return 'pdf'
  if (EXTENSIONES_VIDEO.includes(ext)) return 'video'
  return 'otro'
}

/** La extensión de una imagen por sus primeros bytes ('jpg', 'png' o 'webp'):
 *  el nombre lleva la del tipo real aunque el archivo diga otra. Pura. */
export function extensionPorBytes(b: Uint8Array): string | null {
  if (b.length >= 3 && b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return 'jpg'
  if (b.length >= 8 && [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a].every((x, i) => b[i] === x)) return 'png'
  if (b.length >= 12 && String.fromCharCode(...b.subarray(0, 4)) === 'RIFF'
    && String.fromCharCode(...b.subarray(8, 12)) === 'WEBP') return 'webp'
  return null
}

/** Lo que se lee de un SKU: el SKU limpio, o el porqué no lo es. */
export type SkuLeido = { sku: string | null; error: string | null }

/** El SKU del producto, limpio: sin espacios y solo números, de 4 a 8 (en la
 *  plataforma se ven de 5 y 6: 580735, 17780), con los ceros de adelante.
 *  Vacío: sin SKU y sin error. Como sku_valido del servidor. Pura. */
export function skuValido(texto: string | null | undefined): SkuLeido {
  const limpio = (texto ?? '').replace(/\s+/g, '')
  if (!limpio) return { sku: null, error: null }
  if (!/^[0-9]{4,8}$/.test(limpio)) return { sku: null, error: `«${limpio}» no es un SKU: son solo números (de 4 a 8)` }
  return { sku: limpio, error: null }
}

/** «Header (web) 1920x416.png», «Destacados 600x600 SKU 580735.png»: la base
 *  limpia, la medida REAL con una «x» minúscula, el SKU si hay y la
 *  extensión. Sin medidas, la base y el SKU («folleto SKU 580735.pdf»). Pura. */
export function nombreDeArchivo(base: string, ext: string | null, medidas?: Medidas | null, sku?: string | null): string {
  const partes = [sinCaracteresRaros(base, LARGO_BASE)]
  if (medidas) partes.push(`${medidas.ancho}x${medidas.alto}`)
  if (sku) partes.push(`SKU ${sku}`)
  const nombre = partes.join(' ')
  return ext ? `${nombre}.${ext}` : nombre
}

/** El nombre de un PDF, un video o una imagen que no se pudo medir: sin SKU,
 *  tal cual llegó; con SKU, la base original limpia más « SKU <sku>», sin
 *  repetirlo si ya lo traía. La carpeta adentro del ZIP se conserva. Pura. */
export function nombreConservado(original: string, sku: string | null): string {
  if (!sku) return original
  const [carpeta, archivo] = partirRuta(original)
  const limpia = sinCaracteresRaros(partirExtension(archivo)[0], LARGO_BASE)
  const ext = extensionDe(archivo)
  const bajo = limpia.toLowerCase()
  if (bajo === `sku ${sku}` || bajo.endsWith(` sku ${sku}`)) return carpeta + (ext ? `${limpia}.${ext}` : limpia)
  return carpeta + nombreDeArchivo(limpia, ext, null, sku)
}

function conNumero(nombre: string, n: number): string {
  const [carpeta, archivo] = partirRuta(nombre)
  const [base, ext] = partirExtension(archivo)
  return `${carpeta}${base} (${n})${ext ? `.${ext}` : ''}`
}

/** Los nombres, únicos sin mirar mayúsculas (Windows y macOS no las
 *  distinguen) y por la ruta entera: el que repite lleva « (2)», « (3)»…
 *  antes de la extensión, en su orden. `ocupados`: los que ya están. Pura. */
export function sinRepetir(nombres: readonly string[], ocupados: readonly string[] = []): string[] {
  const usados = new Set(ocupados.map(n => n.toLowerCase()))
  return nombres.map(nombre => {
    let candidato = nombre
    for (let n = 2; usados.has(candidato.toLowerCase()); n++) candidato = conNumero(nombre, n)
    usados.add(candidato.toLowerCase())
    return candidato
  })
}

/** Un archivo del envío, para nombrarlo. `nombre`: con el que llegó (en el
 *  ZIP, la ruta entera); `medidas`: las del ORIGINAL; `ext`: la del tipo real
 *  (por los primeros bytes); `sku`: lo escrito; `pieza`: la elegida en «¿Qué
 *  pieza es?». */
export type ArchivoParaNombrar = {
  origen: 'suelta' | 'zip'
  nombre: string
  medidas?: Medidas | null
  ext?: string | null
  sku?: string | null
  pieza?: string | null
  /** Lo que pesa el original, si se sabe (31/12/2026: para el aviso de peso de la nomenclatura). */
  peso?: number | null
}

export type ArchivoNombrado = {
  nombre: string
  /** La pieza del pedido que es; null si no es de ninguna. */
  pieza: string | null
  /** Si es de alguna medida del pedido: false avisa; null si no se puede saber. */
  coincide: boolean | null
  sku: string | null
  faltaSku: boolean
  skuMalo: string | null
  clase: ClaseDeArchivo
}

/**
 * El nombre de cada archivo de un envío, en su orden (primero las sueltas,
 * después las del ZIP por su lugar en el índice). `piezas`: las del pedido;
 * `base`: la de la tarjeta (tarea.nombreBase: «Banners», «Cenefas A4»);
 * `ocupados`: nombres que ya están (lo que no se nombra del ZIP, lo que ya
 * tiene el envío al sumar archivos); `cubiertas`: las piezas que ya tiene el
 * envío (al sumar): no entran en el reparto, pero una imagen que las cubre
 * igual es de esa pieza (con « (2)»). La pieza elegida manda siempre que la
 * imagen la cubra, aunque la elija otra imagen o ya esté en `cubiertas`: esa
 * imagen no entra en el reparto y lleva « (2)». Como nombres_del_envio del
 * servidor. Pura.
 */
export function nombresDelEnvio(
  archivos: readonly ArchivoParaNombrar[], piezas: readonly Pieza[], base: string, pideSku: boolean,
  ocupados: readonly string[] = [], cubiertas: readonly string[] = [],
): ArchivoNombrado[] {
  const porNombre = new Map(piezas.map((p, i) => [p.nombre, i] as const))
  const ya = new Set(cubiertas.filter(n => porNombre.has(n)))
  const libres = piezas.map((_, i) => i).filter(i => !ya.has(piezas[i].nombre))

  const salida: ArchivoNombrado[] = []
  const medidasDe = new Map<number, Medidas>() // archivo -> medidas, de las imágenes medidas
  const medidasReparto: Medidas[] = []
  const elegidas = new Map<number, number>()
  const enReparto: number[] = [] // qué archivo es cada imagen del reparto
  const piezaDe = new Map<number, number | null>() // archivo -> su pieza (su lugar en `piezas`)
  const tomadas = new Set<number>() // las elegidas que ya fueron al reparto
  archivos.forEach(a => {
    const clase: ClaseDeArchivo = a.origen === 'suelta' ? 'imagen' : claseParaNombre(a.nombre)
    const nombra = CLASES.includes(clase)
    const { sku, error } = nombra ? skuValido(a.sku) : { sku: null, error: null }
    salida.push({
      nombre: a.nombre ?? '', pieza: null, coincide: null, sku,
      faltaSku: pideSku && nombra && sku == null && error == null, skuMalo: error, clase,
    })
    if (clase !== 'imagen' || !a.medidas) return
    const k = salida.length - 1
    medidasDe.set(k, a.medidas)
    const elegida = porNombre.get(a.pieza ?? '')
    if (elegida != null && cubre(a.medidas, piezas[elegida])) {
      if (!libres.includes(elegida) || tomadas.has(elegida)) {
        // Lo elegido manda aunque esa pieza ya la tenga otra imagen (dos
        // variantes del header) o el envío (al sumar): la imagen sale del
        // reparto, así no le saca una pieza libre a nadie, y lleva « (2)». Si
        // fuera al reparto, le tocaría otra pieza de la misma medida y el
        // nombre diría lo contrario de lo que eligió la persona.
        piezaDe.set(k, elegida)
        return
      }
      tomadas.add(elegida)
      elegidas.set(medidasReparto.length, libres.indexOf(elegida))
    }
    medidasReparto.push(a.medidas)
    enReparto.push(k)
  })

  const asignadas = asignarPiezas(libres.map(i => piezas[i]), medidasReparto, elegidas)
  enReparto.forEach((k, j) => {
    const asignada = asignadas[j]
    // Si el reparto no le dio ninguna (otra imagen ya es de esa pieza): la
    // primera que cubre, primero las exactas. Sale con « (2)».
    piezaDe.set(k, asignada != null ? libres[asignada] : candidatas(medidasReparto[j], piezas)[0] ?? null)
  })
  medidasDe.forEach((medidas, k) => {
    const a = archivos[k]
    const s = salida[k]
    const p = piezaDe.get(k) ?? null
    if (p != null) { s.pieza = piezas[p].nombre; s.coincide = true }
    else if (piezas.length > 0) s.coincide = false
    const ext = a.ext || extensionDe(a.nombre) || 'jpg'
    const carpeta = a.origen === 'zip' ? partirRuta(a.nombre ?? '')[0] : ''
    s.nombre = carpeta + nombreDeArchivo(s.pieza ?? base, ext, medidas, s.sku)
  })
  salida.forEach((s, k) => {
    if (!medidasDe.has(k) && CLASES.includes(s.clase)) s.nombre = nombreConservado(s.nombre, s.sku)
  })

  // Únicos. Lo del ZIP que queda como vino no se toca (y nadie más puede
  // llevar su nombre); el resto, en su orden, con « (2)» si repite.
  const fijos = new Set(archivos.map((a, k) => k).filter(k => archivos[k].origen === 'zip' && salida[k].nombre === archivos[k].nombre))
  const reservados = [...[...fijos].sort((x, y) => x - y).map(k => salida[k].nombre), ...ocupados]
  const otros = salida.map((_, k) => k).filter(k => !fijos.has(k))
  sinRepetir(otros.map(k => salida[k].nombre), reservados).forEach((nombre, i) => { salida[otros[i]].nombre = nombre })
  return salida
}

/** Lo que dice la pantalla de un envío mientras se arma: cómo se va a llamar
 *  cada archivo, qué piezas puede ser cada imagen (para «¿Qué pieza es?»), y
 *  lo que no deja mandar. */
export type RevisionDelEnvio = {
  nombrados: ArchivoNombrado[]
  /** Por archivo, los nombres de las piezas que puede ser (dos o más: elige
   *  la persona). Vacía si no es una imagen medida. */
  candidatas: string[][]
  /** Cuántos archivos no tienen SKU y cuántos lo tienen mal escrito. */
  faltanSku: number
  skuMalos: number
  /** Las medidas («640x260») de las imágenes ambiguas sin pieza elegida. */
  sinElegir: string[]
}

/**
 * `nombresDelEnvio` y lo que falta para poder mandar (02/12/2026): sin el SKU
 * de cada archivo, si la tarjeta lo pide, no se manda (Ivan: «si no ponen el
 * SKU no pueden avanzar ni hacer el envío»); y una imagen de una medida que
 * tienen varias piezas (Header y Slider en mobile, 640×260) tiene que decir
 * cuál es, si no dos imágenes pueden salir con los nombres cruzados. Pura.
 */
export function revisarEnvio(
  archivos: readonly ArchivoParaNombrar[], piezas: readonly Pieza[], base: string, pideSku: boolean,
  ocupados: readonly string[] = [], cubiertas: readonly string[] = [],
): RevisionDelEnvio {
  const nombrados = nombresDelEnvio(archivos, piezas, base, pideSku, ocupados, cubiertas)
  const sinElegir: string[] = []
  const lasCandidatas = archivos.map((a, k) => {
    if (nombrados[k].clase !== 'imagen' || !a.medidas) return []
    const nombres = candidatas(a.medidas, piezas).map(p => piezas[p].nombre)
    const medida = `${a.medidas.ancho}x${a.medidas.alto}`
    if (nombres.length > 1 && !nombres.includes(a.pieza ?? '') && !sinElegir.includes(medida)) sinElegir.push(medida)
    return nombres
  })
  return {
    nombrados, candidatas: lasCandidatas, sinElegir,
    faltanSku: nombrados.filter(n => n.faltaSku).length,
    skuMalos: nombrados.filter(n => n.skuMalo != null).length,
  }
}

/** Cómo se rotula un archivo al revisarlo: el nombre sin la carpeta ni la
 *  extensión y, si el nombre no trae su SKU, « · SKU 580735»: «Header (mobile)
 *  640x260 · SKU 580735». Desde el 31/12/2026 el SKU también puede venir
 *  pegado, como lo pone la nomenclatura («…_SKU580735»). Pura. */
export function rotuloDeArchivo(nombre: string, sku: string | null): string {
  const base = partirExtension(partirRuta(nombre)[1])[0] || nombre
  const loTrae = sku != null && new RegExp(`(^|[^a-z0-9])sku ?${sku}([^0-9]|$)`).test(base.toLowerCase())
  return sku && !loTrae ? `${base} · SKU ${sku}` : base
}

/** El nombre con el que se baja la vista previa (1600 px) de una imagen de un
 *  archivo: «Header (web) 1920x416 - vista previa.jpg»; las páginas de un PDF,
 *  «folleto - pagina 2 - vista previa.jpg». Pura. */
export function nombreDeVistaPrevia(nombre: string, pagina: number | null): string {
  const base = partirExtension(partirRuta(nombre)[1])[0] || nombre
  return `${base}${pagina != null ? ` - pagina ${pagina}` : ''} - vista previa.jpg`
}

/** «Ciberlunes - Banners - 02-12-2026.zip»: la base (la acción y el tipo; sin
 *  tipo, el título), limpia, y el día del envío (`fecha`, «aaaa-mm-dd»). Hasta
 *  120 letras: si la base es muy larga se corta ella, no la fecha. Pura. */
export function nombreDelZip(base: string, fecha: string): string {
  const [anio, mes, dia] = fecha.slice(0, 10).split('-')
  const final = ` - ${dia}-${mes}-${anio}.zip`
  return sinCaracteresRaros(base, LARGO_ZIP - final.length) + final
}
