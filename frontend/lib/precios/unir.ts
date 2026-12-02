// ---------------------------------------------------------------------------
// «Descargar todo»: los precios de la competencia de la semana, con las partes
// unidas en el navegador (02/12/2026).
//
// Ivan: «tener un botón que diga descargar todo y que eso de manera online ya
// convierta todas las partes en Excels únicos y permita su descarga», y que el
// Excel unido no pase por el Storage: que viva en el navegador y desaparezca
// al recargar la página.
//
// Las partes las arma backend/scripts/scrapeo_por_sucursal.py (el Storage
// gratis no acepta archivos de más de 50 MB: Devoto entero pesaría ~100) y
// las sube backend/scripts/subir_precios.py con el manifiesto de la semana,
// que es lo que lee la página (app/descargas/precios).
//
// Un .xlsx es un ZIP. Para unir las partes no se abre ninguna hoja: se copian
// los bytes comprimidos de la hoja «Precios» de cada parte tal cual y se
// escriben a mano los pocos archivos chicos que cambian (el libro, sus
// vínculos y la hoja «Sucursales»). Se puede porque XlsxWriter, en modo
// constant_memory, deja los textos adentro de cada hoja (no hay tabla de
// textos compartida) y el formato (xl/styles.xml) es el mismo en todas las
// partes. Excel no admite más de 1.048.576 filas por hoja: cada parte es una
// hoja («Precios 1», «Precios 2»…) con sus sucursales enteras, y la hoja
// «Sucursales» dice en qué hoja está cada una.
//
// Sin librerías: el ZIP se lee y se escribe acá. Lo único que se descomprime
// es el libro de cada parte (unos cientos de bytes), con
// DecompressionStream('deflate-raw'), que traen los navegadores y Node.
// ---------------------------------------------------------------------------

/** El único lugar del que se bajan los precios: el Storage del proyecto de Supabase de la plataforma. */
export const HOST_DEL_STORAGE = 'hjxdfsvlgybridctpiyu.supabase.co'
/** Lo que aguanta una hoja de Excel, con el encabezado. */
export const FILAS_POR_HOJA = 1_048_576
export const TIPO_XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'

// ---------------------------------------------------------------------------
// CRC32 (el de los ZIP), de a 8 bytes por vuelta: Devoto son ~100 MB
// ---------------------------------------------------------------------------

const TABLA_CRC = (() => {
  const t = new Uint32Array(256 * 8)
  for (let n = 0; n < 256; n++) {
    let c = n
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
    t[n] = c
  }
  for (let n = 0; n < 256; n++) {
    let c = t[n]
    for (let k = 1; k < 8; k++) {
      c = t[c & 0xff] ^ (c >>> 8)
      t[k * 256 + n] = c
    }
  }
  return t
})()

/** El CRC32 de los datos. Con `anterior`, sigue el de lo que venía antes (para ir de a pedazos). */
export function crc32(datos: Uint8Array, anterior = 0): number {
  const t = TABLA_CRC
  let c = ~anterior
  let i = 0
  const n = datos.length
  for (const fin = n - (n % 8); i < fin; i += 8) {
    c ^= datos[i] | (datos[i + 1] << 8) | (datos[i + 2] << 16) | (datos[i + 3] << 24)
    const b = datos[i + 4] | (datos[i + 5] << 8) | (datos[i + 6] << 16) | (datos[i + 7] << 24)
    c = t[0x700 + (c & 0xff)] ^ t[0x600 + ((c >>> 8) & 0xff)] ^ t[0x500 + ((c >>> 16) & 0xff)] ^ t[0x400 + (c >>> 24)]
      ^ t[0x300 + (b & 0xff)] ^ t[0x200 + ((b >>> 8) & 0xff)] ^ t[0x100 + ((b >>> 16) & 0xff)] ^ t[b >>> 24]
  }
  for (; i < n; i++) c = t[(c ^ datos[i]) & 0xff] ^ (c >>> 8)
  return ~c >>> 0
}

const PEDAZO_CRC = 8 * 1024 * 1024

/**
 * Deja que el navegador dibuje y atienda clics. Con MessageChannel y no con
 * setTimeout: en una pestaña que quedó atrás, setTimeout puede esperar hasta
 * un minuto cada vez.
 */
export function respirar(): Promise<void> {
  return new Promise(listo => {
    const canal = new MessageChannel()
    canal.port1.onmessage = () => { canal.port1.close(); listo() }
    canal.port2.postMessage(null)
  })
}

/** El CRC32 de varias piezas seguidas, de a 8 MB, dejando respirar a la pantalla entre pedazo y pedazo. */
export async function crc32DePiezas(piezas: Uint8Array[], pausa: () => Promise<void> = respirar): Promise<number> {
  let crc = 0
  for (const p of piezas) {
    for (let i = 0; i < p.byteLength; i += PEDAZO_CRC) {
      crc = crc32(p.subarray(i, i + PEDAZO_CRC), crc)
      await pausa()
    }
  }
  return crc
}

/** Lo que pesan las piezas juntas. */
export function medida(piezas: { byteLength: number }[]): number {
  return piezas.reduce((n, p) => n + p.byteLength, 0)
}

// ---------------------------------------------------------------------------
// Leer un ZIP: el fin del directorio central → el directorio central → el
// encabezado local de cada entrada → sus bytes comprimidos
// ---------------------------------------------------------------------------

export type EntradaZip = {
  nombre: string
  marcas: number
  /** 0: guardado tal cual; 8: deflate. */
  metodo: number
  crc: number
  comprimido: number
  tamano: number
  /** Dónde empieza su encabezado local. */
  desde: number
}

/** El archivo no es un ZIP, llegó cortado o está dañado. */
export class ZipRoto extends Error {}

const vista = (zip: Uint8Array) => new DataView(zip.buffer, zip.byteOffset, zip.byteLength)

/** Las entradas del ZIP por nombre, según su directorio central. */
export function leerZip(zip: Uint8Array): Map<string, EntradaZip> {
  const v = vista(zip)
  // El fin del directorio central: 22 bytes más un comentario de hasta 64 KB.
  let fin = -1
  for (let i = zip.byteLength - 22; i >= Math.max(0, zip.byteLength - 22 - 0xffff); i--) {
    if (v.getUint32(i, true) === 0x06054b50) { fin = i; break }
  }
  if (fin < 0) throw new ZipRoto('no es un ZIP o llegó cortado')
  const cantidad = v.getUint16(fin + 10, true)
  const largo = v.getUint32(fin + 12, true)
  const inicio = v.getUint32(fin + 16, true)
  if (cantidad === 0xffff || largo === 0xffffffff || inicio === 0xffffffff) throw new ZipRoto('es un ZIP64, que acá no se lee')
  if (inicio + largo > fin) throw new ZipRoto('el índice está dañado')
  const decodificar = new TextDecoder('utf-8')
  const entradas = new Map<string, EntradaZip>()
  let p = inicio
  for (let k = 0; k < cantidad; k++) {
    if (p + 46 > fin || v.getUint32(p, true) !== 0x02014b50) throw new ZipRoto('el índice está dañado')
    const largoNombre = v.getUint16(p + 28, true)
    const e: EntradaZip = {
      nombre: decodificar.decode(zip.subarray(p + 46, p + 46 + largoNombre)),
      marcas: v.getUint16(p + 8, true),
      metodo: v.getUint16(p + 10, true),
      crc: v.getUint32(p + 16, true),
      comprimido: v.getUint32(p + 20, true),
      tamano: v.getUint32(p + 24, true),
      desde: v.getUint32(p + 42, true),
    }
    if (e.comprimido === 0xffffffff || e.tamano === 0xffffffff || e.desde === 0xffffffff) {
      throw new ZipRoto('es un ZIP64, que acá no se lee')
    }
    entradas.set(e.nombre, e)
    p += 46 + largoNombre + v.getUint16(p + 30, true) + v.getUint16(p + 32, true)
  }
  return entradas
}

/** Los bytes de una entrada tal como están en el ZIP (comprimidos, si lo está). */
export function bytesDe<B extends ArrayBufferLike>(zip: Uint8Array<B>, e: EntradaZip): Uint8Array<B> {
  const v = vista(zip)
  if (e.desde + 30 > zip.byteLength || v.getUint32(e.desde, true) !== 0x04034b50) throw new ZipRoto(`«${e.nombre}» está dañado`)
  const inicio = e.desde + 30 + v.getUint16(e.desde + 26, true) + v.getUint16(e.desde + 28, true)
  if (inicio + e.comprimido > zip.byteLength) throw new ZipRoto(`«${e.nombre}» llegó cortado`)
  return zip.subarray(inicio, inicio + e.comprimido)
}

/** Lo de adentro de una entrada chica, descomprimido y con el CRC comprobado. */
export async function abrirEntrada(zip: Uint8Array<ArrayBuffer>, e: EntradaZip): Promise<Uint8Array<ArrayBuffer>> {
  if (e.marcas & 1) throw new ZipRoto(`«${e.nombre}» tiene contraseña`)
  const datos = bytesDe(zip, e)
  let salida: Uint8Array<ArrayBuffer>
  if (e.metodo === 0) salida = datos.slice()
  else if (e.metodo === 8) {
    if (typeof DecompressionStream === 'undefined') {
      throw new Error('este navegador es muy viejo para unir los Excel: probá con Chrome, Edge o Firefox al día')
    }
    const flujo = new Blob([datos]).stream().pipeThrough(new DecompressionStream('deflate-raw'))
    salida = new Uint8Array(await new Response(flujo).arrayBuffer())
  } else throw new ZipRoto(`«${e.nombre}» está comprimido de una forma que acá no se abre`)
  if (salida.byteLength !== e.tamano || crc32(salida) !== e.crc) throw new ZipRoto(`«${e.nombre}» está dañado`)
  return salida
}

// ---------------------------------------------------------------------------
// Escribir un ZIP: lo copiado de otro ZIP va tal cual (comprimido, con su CRC
// y sus tamaños); lo que se genera acá va guardado sin comprimir, con su CRC32
// ---------------------------------------------------------------------------

export type EntradaNueva<T = Uint8Array<ArrayBuffer>> = {
  nombre: string
  metodo: number
  crc: number
  /** Lo que ocupan los datos tal como van en el ZIP. */
  comprimido: number
  tamano: number
  datos: T
}

/** Un archivo generado acá: guardado sin comprimir, con su CRC32. */
export function guardado(nombre: string, datos: Uint8Array<ArrayBuffer>): EntradaNueva {
  return { nombre, metodo: 0, crc: crc32(datos), comprimido: datos.byteLength, tamano: datos.byteLength, datos }
}

/** Una entrada de otro ZIP, copiada tal cual: sin descomprimirla ni mirarla. */
export function copiado(nombre: string, zip: Uint8Array<ArrayBuffer>, e: EntradaZip): EntradaNueva {
  if (e.marcas & 1) throw new ZipRoto(`«${e.nombre}» tiene contraseña`)
  if (e.metodo !== 0 && e.metodo !== 8) throw new ZipRoto(`«${e.nombre}» está comprimido de una forma que acá no se abre`)
  return { nombre, metodo: e.metodo, crc: e.crc, comprimido: e.comprimido, tamano: e.tamano, datos: bytesDe(zip, e) }
}

/** La hora en el formato de los ZIP (el de MS-DOS, hora local). Sin fecha: el 1/1/1980, como XlsxWriter. */
function horaDos(cuando?: Date): [hora: number, dia: number] {
  if (!cuando || cuando.getFullYear() < 1980 || cuando.getFullYear() > 2107) return [0, 0x21]
  return [
    (cuando.getHours() << 11) | (cuando.getMinutes() << 5) | (cuando.getSeconds() >> 1),
    ((cuando.getFullYear() - 1980) << 9) | ((cuando.getMonth() + 1) << 5) | cuando.getDate(),
  ]
}

/** Los nombres van en UTF-8 y lo dicen (bit 11): «Géant» lleva tilde. */
const MARCA_UTF8 = 0x0800

/**
 * Las piezas del ZIP, en orden: encabezados y datos. Los datos van tal cual
 * (pueden ser Blob: no se copian), así que se juntan con new Blob(piezas).
 */
export function escribirZip<T>(entradas: EntradaNueva<T>[], cuando?: Date): (Uint8Array<ArrayBuffer> | T)[] {
  if (entradas.length >= 0xffff) throw new Error('Demasiados archivos para un ZIP')
  const [hora, dia] = horaDos(cuando)
  const codificar = new TextEncoder()
  const piezas: (Uint8Array<ArrayBuffer> | T)[] = []
  const centrales: Uint8Array<ArrayBuffer>[] = []
  let desde = 0
  for (const e of entradas) {
    const nombre = codificar.encode(e.nombre)
    const local = new Uint8Array(30 + nombre.byteLength)
    const l = new DataView(local.buffer)
    l.setUint32(0, 0x04034b50, true)
    l.setUint16(4, 20, true)
    l.setUint16(6, MARCA_UTF8, true)
    l.setUint16(8, e.metodo, true)
    l.setUint16(10, hora, true)
    l.setUint16(12, dia, true)
    l.setUint32(14, e.crc >>> 0, true)
    l.setUint32(18, e.comprimido, true)
    l.setUint32(22, e.tamano, true)
    l.setUint16(26, nombre.byteLength, true)
    local.set(nombre, 30)
    const central = new Uint8Array(46 + nombre.byteLength)
    const c = new DataView(central.buffer)
    c.setUint32(0, 0x02014b50, true)
    c.setUint16(4, 20, true)
    c.setUint16(6, 20, true)
    c.setUint16(8, MARCA_UTF8, true)
    c.setUint16(10, e.metodo, true)
    c.setUint16(12, hora, true)
    c.setUint16(14, dia, true)
    c.setUint32(16, e.crc >>> 0, true)
    c.setUint32(20, e.comprimido, true)
    c.setUint32(24, e.tamano, true)
    c.setUint16(28, nombre.byteLength, true)
    c.setUint32(42, desde, true)
    central.set(nombre, 46)
    piezas.push(local, e.datos)
    centrales.push(central)
    desde += local.byteLength + e.comprimido
    if (desde > 0xffffffff) throw new Error('El archivo pasa de 4 GB: no entra en un ZIP común')
  }
  const largo = medida(centrales)
  const fin = new Uint8Array(22)
  const f = new DataView(fin.buffer)
  f.setUint32(0, 0x06054b50, true)
  f.setUint16(8, entradas.length, true)
  f.setUint16(10, entradas.length, true)
  f.setUint32(12, largo, true)
  f.setUint32(16, desde, true)
  return [...piezas, ...centrales, fin]
}

// ---------------------------------------------------------------------------
// El Excel unido de una cadena
// ---------------------------------------------------------------------------

export type SucursalDeLaParte = { nombre: string; productos: number }

export type ParteBajada = {
  /** El .xlsx de la parte, entero. */
  datos: Uint8Array<ArrayBuffer>
  filas: number
  sucursales: SucursalDeLaParte[]
}

const XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
const NS_HOJA = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
const NS_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
const NS_PAQUETE = 'http://schemas.openxmlformats.org/package/2006/relationships'
const TIPO = 'application/vnd.openxmlformats-officedocument'

/** El texto listo para ir en un XML: escapado y sin los caracteres que XML no admite. */
function xml(texto: string): string {
  const limpio = Array.from(texto, ch => {
    const c = ch.codePointAt(0) ?? 0
    return (c < 0x20 && c !== 0x09 && c !== 0x0a && c !== 0x0d) || c === 0xfffe || c === 0xffff ? '' : ch
  }).join('')
  return limpio.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

function desescapar(texto: string): string {
  return texto.replace(/&(amp|lt|gt|quot|apos|#x[0-9a-f]+|#\d+);/gi, (_, e: string) => {
    const bajo = e.toLowerCase()
    if (bajo.startsWith('#x')) return String.fromCodePoint(parseInt(bajo.slice(2), 16))
    if (bajo.startsWith('#')) return String.fromCodePoint(parseInt(bajo.slice(1), 10))
    return { amp: '&', lt: '<', gt: '>', quot: '"', apos: "'" }[bajo] ?? ''
  })
}

/** Los atributos de una etiqueta XML («<sheet name="Precios" r:id="rId1"/>»). */
function atributos(etiqueta: string): Record<string, string> {
  const salida: Record<string, string> = {}
  for (const m of etiqueta.matchAll(/([\w:.-]+)\s*=\s*"([^"]*)"/g)) salida[m[1]] = desescapar(m[2])
  return salida
}

const texto = (datos: Uint8Array) => new TextDecoder('utf-8').decode(datos)
const bytes = (t: string) => new TextEncoder().encode(t) as Uint8Array<ArrayBuffer>

/** Lo que hace falta de cada parte: su hoja «Precios», el rango de su filtro y lo que se copia de la primera. */
type ParteLeida = {
  zip: Uint8Array<ArrayBuffer>
  entradas: Map<string, EntradaZip>
  hoja: EntradaZip
  /** «$A$1:$J$574058», o null si la hoja no tiene filtro. */
  filtro: string | null
}

async function leerParte(p: ParteBajada, cual: string): Promise<ParteLeida> {
  let entradas: Map<string, EntradaZip>
  try {
    entradas = leerZip(p.datos)
  } catch (e) {
    throw new Error(`${cual} llegó incompleta o dañada (${e instanceof Error ? e.message : e})`)
  }
  const falta = ['xl/workbook.xml', 'xl/_rels/workbook.xml.rels', 'xl/styles.xml'].find(n => !entradas.has(n))
  if (falta) throw new Error(`${cual} no es un Excel como los de los precios (no tiene ${falta})`)
  // Con tabla de textos compartida, cada hoja dependería de la de su libro y no se podría llevar sola.
  if (entradas.has('xl/sharedStrings.xml')) throw new Error(`${cual} tiene los textos aparte: no se puede unir`)
  const libro = texto(await abrirEntrada(p.datos, entradas.get('xl/workbook.xml')!))
  const vinculos = texto(await abrirEntrada(p.datos, entradas.get('xl/_rels/workbook.xml.rels')!))
  const hojas = Array.from(libro.matchAll(/<sheet\b[^>]*>/g), m => atributos(m[0]))
  const k = hojas.findIndex(h => h.name === 'Precios')
  if (k < 0) throw new Error(`${cual} no tiene la hoja «Precios»`)
  const vinculo = Array.from(vinculos.matchAll(/<Relationship\b[^>]*>/g), m => atributos(m[0])).find(v => v.Id === hojas[k]['r:id'])
  const destino = vinculo?.Target ?? ''
  const ruta = destino.startsWith('/') ? destino.slice(1) : `xl/${destino}`
  const hoja = entradas.get(ruta)
  if (!hoja) throw new Error(`${cual} no tiene la hoja «Precios» donde dice`)
  // Una hoja con vínculos propios (links, dibujos) no se puede llevar sola a otro libro.
  if (entradas.has(ruta.replace(/([^/]+)$/, '_rels/$1.rels'))) throw new Error(`${cual} tiene la hoja «Precios» con vínculos: no se puede unir`)
  let filtro: string | null = null
  for (const m of libro.matchAll(/<definedName\b([^>]*)>([^<]*)<\/definedName>/g)) {
    const a = atributos(m[1])
    if (a.name === '_xlnm._FilterDatabase' && a.localSheetId === String(k)) {
      const rango = desescapar(m[2])
      filtro = rango.slice(rango.lastIndexOf('!') + 1)
    }
  }
  // El filtro abarca el encabezado y las filas: si no coincide con la lista de la
  // semana, el archivo no es el que dice el manifiesto.
  const hasta = filtro ? /^\$A\$1:\$[A-Z]{1,3}\$(\d+)$/.exec(filtro) : null
  if (hasta && Number(hasta[1]) - 1 !== Math.max(p.filas, 1)) {
    throw new Error(`${cual} no coincide con la lista de la semana (tiene ${Number(hasta[1]) - 1} filas y la lista dice ${p.filas})`)
  }
  return { zip: p.datos, entradas, hoja, filtro }
}

/** La hoja «Sucursales» del Excel unido: cada sucursal, cuántos productos trae y en qué hoja está. */
function hojaSucursales(cadena: string, fecha: string, filas: { nombre: string; productos: number; hoja: string }[]): string {
  const celda = (ref: string, t: string, estilo = '') =>
    `<c r="${ref}"${estilo} t="inlineStr"><is><t${/^\s|\s$/.test(t) ? ' xml:space="preserve"' : ''}>${xml(t)}</t></is></c>`
  // El estilo 1 es el del encabezado de las partes (blanco sobre azul): el
  // primero que usa scrapeo_por_sucursal.py (lo cuida test_scrapeo_por_sucursal.py).
  const cab = ' s="1"'
  let filasXml = `<row r="1">${celda('A1', 'Sucursal', cab)}${celda('B1', 'Productos', cab)}${celda('C1', 'Está en la hoja', cab)}</row>`
  filas.forEach((f, i) => {
    const r = i + 2
    const n = Number.isFinite(f.productos) ? Math.trunc(f.productos) : 0
    filasXml += `<row r="${r}">${celda(`A${r}`, f.nombre)}<c r="B${r}"><v>${n}</v></c>${celda(`C${r}`, f.hoja)}</row>`
  })
  const nota = filas.length + 3
  filasXml += `<row r="${nota}">${celda(`A${nota}`,
    `${cadena} · precios del ${fecha} · una fila por producto y sucursal, sin agrupar. Excel no admite más de `
    + '1.048.576 filas por hoja: cada sucursal está entera en la hoja que dice la columna C. Para ver una '
    + 'sucursal: esa hoja, filtro de la columna Sucursal.')}</row>`
  return XML + `<worksheet xmlns="${NS_HOJA}" xmlns:r="${NS_REL}"><dimension ref="A1:C${nota}"/>`
    + '<sheetViews><sheetView tabSelected="1" workbookViewId="0"/></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
    + '<cols><col min="1" max="1" width="40.7109375" customWidth="1"/><col min="2" max="2" width="12.7109375" customWidth="1"/>'
    + '<col min="3" max="3" width="16.7109375" customWidth="1"/></cols>'
    + `<sheetData>${filasXml}</sheetData>`
    + '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/></worksheet>'
}

/**
 * El Excel de una cadena, en piezas para new Blob(piezas). Con una sola parte
 * es esa parte tal cual (ya trae «Precios» y «Sucursales»). Con varias, un
 * libro con una hoja «Precios N» por parte (copiada sin abrirla) y una hoja
 * «Sucursales», que es la que abre Excel y la única seleccionada: si hubiera
 * varias seleccionadas, Excel las abriría agrupadas.
 */
export async function armarExcel(cadena: string, fecha: string, partes: ParteBajada[]): Promise<Uint8Array<ArrayBuffer>[]> {
  if (partes.length === 0) throw new Error(`${cadena} no tiene partes`)
  if (partes.length === 1) {
    // Va tal cual, si llegó entero.
    try {
      if (!leerZip(partes[0].datos).has('xl/workbook.xml')) throw new ZipRoto('no es un Excel')
    } catch (e) {
      throw new Error(`El Excel de ${cadena} llegó incompleto o dañado (${e instanceof Error ? e.message : e})`)
    }
    return [partes[0].datos]
  }
  const cual = (k: number) => `La parte ${k + 1} de ${cadena}`
  const leidas: ParteLeida[] = []
  for (const [k, p] of partes.entries()) leidas.push(await leerParte(p, cual(k)))

  // El formato y el tema salen de la primera parte: tienen que ser iguales en todas.
  const primera = leidas[0]
  const estilos = primera.entradas.get('xl/styles.xml')!
  leidas.forEach((l, k) => {
    const e = l.entradas.get('xl/styles.xml')!
    if (e.crc !== estilos.crc || e.tamano !== estilos.tamano) {
      throw new Error(`${cual(k)} no es de la misma corrida que la primera (cambia el formato)`)
    }
  })
  const tema = primera.entradas.get('xl/theme/theme1.xml')
  const propiedades = primera.entradas.get('docProps/core.xml')

  const n = partes.length
  const nombres = partes.map((_, k) => `Precios ${k + 1}`)
  const sucursales = partes.flatMap((p, k) => p.sucursales.map(s => ({ nombre: s.nombre, productos: s.productos, hoja: nombres[k] })))
  const hojas = [...nombres, 'Sucursales']
  const filtros = leidas.flatMap((l, k) => (l.filtro
    ? [`<definedName name="_xlnm._FilterDatabase" localSheetId="${k}" hidden="1">${xml(`'${nombres[k]}'!${l.filtro}`)}</definedName>`]
    : []))

  const libro = XML + `<workbook xmlns="${NS_HOJA}" xmlns:r="${NS_REL}">`
    // La hoja activa es «Sucursales», la última.
    + `<bookViews><workbookView activeTab="${n}"/></bookViews><sheets>`
    + hojas.map((h, k) => `<sheet name="${xml(h)}" sheetId="${k + 1}" r:id="rId${k + 1}"/>`).join('')
    + '</sheets>' + (filtros.length ? `<definedNames>${filtros.join('')}</definedNames>` : '') + '</workbook>'
  const vinculos = XML + `<Relationships xmlns="${NS_PAQUETE}">`
    + hojas.map((_, k) => `<Relationship Id="rId${k + 1}" Type="${NS_REL}/worksheet" Target="worksheets/sheet${k + 1}.xml"/>`).join('')
    + `<Relationship Id="rId${n + 2}" Type="${NS_REL}/styles" Target="styles.xml"/>`
    + (tema ? `<Relationship Id="rId${n + 3}" Type="${NS_REL}/theme" Target="theme/theme1.xml"/>` : '')
    + '</Relationships>'
  const raiz = XML + `<Relationships xmlns="${NS_PAQUETE}">`
    + `<Relationship Id="rId1" Type="${NS_REL}/officeDocument" Target="xl/workbook.xml"/>`
    + (propiedades ? `<Relationship Id="rId2" Type="${NS_PAQUETE}/metadata/core-properties" Target="docProps/core.xml"/>` : '')
    + '</Relationships>'
  const tipos = XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    + '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    + '<Default Extension="xml" ContentType="application/xml"/>'
    + (propiedades ? '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>' : '')
    + `<Override PartName="/xl/styles.xml" ContentType="${TIPO}.spreadsheetml.styles+xml"/>`
    + (tema ? `<Override PartName="/xl/theme/theme1.xml" ContentType="${TIPO}.theme+xml"/>` : '')
    + `<Override PartName="/xl/workbook.xml" ContentType="${TIPO}.spreadsheetml.sheet.main+xml"/>`
    + hojas.map((_, k) => `<Override PartName="/xl/worksheets/sheet${k + 1}.xml" ContentType="${TIPO}.spreadsheetml.worksheet+xml"/>`).join('')
    + '</Types>'

  const entradas: EntradaNueva[] = [
    guardado('[Content_Types].xml', bytes(tipos)),
    guardado('_rels/.rels', bytes(raiz)),
    ...(propiedades ? [copiado('docProps/core.xml', primera.zip, propiedades)] : []),
    guardado('xl/workbook.xml', bytes(libro)),
    guardado('xl/_rels/workbook.xml.rels', bytes(vinculos)),
    copiado('xl/styles.xml', primera.zip, estilos),
    ...(tema ? [copiado('xl/theme/theme1.xml', primera.zip, tema)] : []),
    ...leidas.map((l, k) => copiado(`xl/worksheets/sheet${k + 1}.xml`, l.zip, l.hoja)),
    guardado(`xl/worksheets/sheet${n + 1}.xml`, bytes(hojaSucursales(cadena, fecha, sucursales))),
  ]
  return escribirZip(entradas) as Uint8Array<ArrayBuffer>[]
}

/** Un Excel ya armado, para el ZIP de «Descargar todo». */
export type ExcelListo<T> = { nombre: string; tamano: number; crc: number; contenido: T }

/**
 * El ZIP de «Descargar todo»: un Excel por cadena, guardado tal cual (un .xlsx
 * ya viene comprimido) con su CRC32, y con la hora de ahora, que es la que
 * van a tener los archivos al descomprimirlo.
 */
export function zipDeTodo<T>(excels: ExcelListo<T>[], cuando: Date = new Date()): (Uint8Array<ArrayBuffer> | T)[] {
  return escribirZip(excels.map(x => ({
    nombre: x.nombre, metodo: 0, crc: x.crc, comprimido: x.tamano, tamano: x.tamano, datos: x.contenido,
  })), cuando)
}

// ---------------------------------------------------------------------------
// El manifiesto de la semana y sus links
// ---------------------------------------------------------------------------

/** El link, si es del Storage de la plataforma (https, su host, /storage/v1/); si no, null. */
export function linkDelStorage(link: unknown): URL | null {
  if (typeof link !== 'string' || link.length > 8000) return null
  let u: URL
  try { u = new URL(link) } catch { return null }
  if (u.protocol !== 'https:' || u.hostname !== HOST_DEL_STORAGE || u.port !== '' || u.username || u.password) return null
  return u.pathname.startsWith('/storage/v1/') ? u : null
}

/** Hasta cuándo anda un link firmado (X-Amz-Date más X-Amz-Expires), o null si no lo dice. */
export function venceElLink(u: URL): Date | null {
  const m = /^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z$/.exec(u.searchParams.get('X-Amz-Date') ?? '')
  const segundos = Number(u.searchParams.get('X-Amz-Expires'))
  if (!m || !Number.isFinite(segundos) || segundos <= 0) return null
  return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5], +m[6]) + segundos * 1000)
}

export type ParteDeLaSemana = { url: string; archivo: string; filas: number; mb: number; sucursales: SucursalDeLaParte[] }
export type CadenaDeLaSemana = { cadena: string; archivo: string; filas: number; mb: number; partes: ParteDeLaSemana[] }
export type Manifiesto = { fecha: string; vence: Date; cadenas: CadenaDeLaSemana[]; faltan: string[] }

/** El manifiesto no es como lo arma subir_precios.py: el mensaje dice qué está mal. */
export class ManifiestoInvalido extends Error {}

const esTexto = (x: unknown, max = 200): x is string => typeof x === 'string' && x.trim() !== '' && x.length <= max
const esEntero = (x: unknown, max = Number.MAX_SAFE_INTEGER): x is number => Number.isInteger(x) && (x as number) >= 0 && (x as number) <= max
const esMb = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x) && x >= 0
/** Un nombre de archivo que se puede bajar tal cual: .xlsx y sin barras, comodines ni caracteres de control. */
const esNombreDeExcel = (x: unknown): x is string => esTexto(x, 150) && x.endsWith('.xlsx')
  && !/[\\/:*?"<>|]/.test(x) && !Array.from(x).some(ch => (ch.codePointAt(0) ?? 0) < 0x20)

/** El manifiesto que arma backend/scripts/subir_precios.py, validado. Error con el motivo si no sirve. */
export function leerManifiesto(datos: unknown): Manifiesto {
  const mal = (que: string): never => { throw new ManifiestoInvalido(que) }
  const m = (datos ?? {}) as Record<string, unknown>
  if (typeof datos !== 'object' || datos === null || Array.isArray(datos)) mal('no es un manifiesto')
  if (m.version !== 1) mal('es de otra versión')
  if (typeof m.fecha !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(m.fecha)) mal('no tiene la fecha')
  const vence = new Date(typeof m.vence === 'string' ? m.vence : NaN)
  if (Number.isNaN(vence.getTime())) mal('no dice hasta cuándo andan los links')
  if (!Array.isArray(m.cadenas) || m.cadenas.length === 0 || m.cadenas.length > 30) mal('no trae las cadenas')
  const cadenas = (m.cadenas as unknown[]).map((cx, i): CadenaDeLaSemana => {
    const c = (cx ?? {}) as Record<string, unknown>
    const nombre = esTexto(c.cadena, 60) ? c.cadena : mal(`la cadena ${i + 1} no tiene nombre`)
    if (!esNombreDeExcel(c.archivo)) mal(`${nombre} no tiene un nombre de archivo que sirva`)
    if (!esEntero(c.filas) || !esMb(c.mb)) mal(`${nombre} no dice cuántas filas tiene`)
    if (!Array.isArray(c.partes) || c.partes.length === 0 || c.partes.length > 50) mal(`${nombre} no trae sus partes`)
    const partes = (c.partes as unknown[]).map((px, k): ParteDeLaSemana => {
      const p = (px ?? {}) as Record<string, unknown>
      const cual = `la parte ${k + 1} de ${nombre}`
      const url = linkDelStorage(p.url) ?? mal(`${cual} no tiene un link del Storage de la plataforma`)
      if (!esTexto(p.archivo, 200)) mal(`${cual} no tiene nombre`)
      if (!esEntero(p.filas, FILAS_POR_HOJA - 1) || !esMb(p.mb)) mal(`${cual} no dice cuántas filas tiene`)
      if (!Array.isArray(p.sucursales) || p.sucursales.length === 0 || p.sucursales.length > 1000) mal(`${cual} no trae sus sucursales`)
      const sucursales = (p.sucursales as unknown[]).map((sx): SucursalDeLaParte => {
        const s = (sx ?? {}) as Record<string, unknown>
        if (!esTexto(s.nombre, 200) || !esEntero(s.productos)) mal(`${cual} tiene una sucursal sin nombre o sin productos`)
        return { nombre: s.nombre as string, productos: s.productos as number }
      })
      if (sucursales.reduce((n, s) => n + s.productos, 0) !== p.filas) mal(`en ${cual}, las sucursales no suman sus filas`)
      return { url: url.href, archivo: p.archivo as string, filas: p.filas as number, mb: p.mb as number, sucursales }
    })
    if (partes.reduce((n, p) => n + p.filas, 0) !== c.filas) mal(`las partes de ${nombre} no suman sus filas`)
    return { cadena: nombre, archivo: c.archivo as string, filas: c.filas as number, mb: c.mb as number, partes }
  })
  const faltan = Array.isArray(m.faltan) ? m.faltan.filter((x): x is string => esTexto(x, 60)) : []
  return { fecha: m.fecha as string, vence, cadenas, faltan }
}
