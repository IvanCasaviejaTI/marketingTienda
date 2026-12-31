/**
 * Pruebas de «Descargar todo» (lib/precios/unir.ts): el CRC32, leer y escribir
 * ZIP, el Excel unido de una cadena, el ZIP de todo y el manifiesto.
 *
 *     npm run test:precios
 *
 * Las partes de prueba se arman acá con zlib de Node, parecidas a las que deja
 * XlsxWriter (scrapeo_por_sucursal.py) pero a mano, para poder romperlas, sin
 * pasar por el código que se prueba. Y al final
 * se unen las de verdad (contrato/): las arman los scripts de Python con
 * XlsxWriter, y backend/tests/test_contrato_descargar_todo.py falla si dejan
 * de ser como esas.
 */
import * as fs from 'fs'
import * as path from 'path'
import * as zlib from 'zlib'
import {
  FILAS_POR_HOJA, HOST_DEL_STORAGE, ManifiestoInvalido, ZipRoto, abrirEntrada, armarExcel, bytesDe, copiado, crc32,
  crc32DePiezas, escribirZip, guardado, leerManifiesto, leerZip, linkDelStorage, medida, venceElLink, zipDeTodo,
  type ParteBajada,
} from './unir'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  ok(nombre, JSON.stringify(obtenido) === JSON.stringify(esperado),
    `obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
}
async function falla(nombre: string, f: () => unknown, parte: string, clase?: new (...a: never[]) => Error) {
  try {
    await f()
    ok(nombre, false, 'no falló')
  } catch (e) {
    const m = e instanceof Error ? e.message : String(e)
    ok(nombre, m.includes(parte) && (!clase || e instanceof clase), `dijo «${m}»`)
  }
}

/** El CRC32 bit por bit, para comparar con el de la tabla. */
function crcLento(datos: Uint8Array): number {
  let c = 0xffffffff
  for (const b of datos) {
    c ^= b
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1
  }
  return (c ^ 0xffffffff) >>> 0
}

const txt = (t: string) => new TextEncoder().encode(t) as Uint8Array<ArrayBuffer>
const deTxt = (b: Uint8Array) => new TextDecoder().decode(b)
const juntar = (piezas: Uint8Array[]) => {
  const salida = new Uint8Array(medida(piezas))
  let p = 0
  for (const x of piezas) { salida.set(x, p); p += x.byteLength }
  return salida
}

type Archivo = { nombre: string; datos: string | Uint8Array; comprimir?: boolean }

/** Un ZIP como los de Python (zipfile, que usa XlsxWriter): armado a mano con zlib. */
function armarZip(archivos: Archivo[]): Uint8Array<ArrayBuffer> {
  const locales: Buffer[] = []
  const centrales: Buffer[] = []
  let offset = 0
  for (const a of archivos) {
    const nombre = Buffer.from(a.nombre, 'utf8')
    const crudo = typeof a.datos === 'string' ? Buffer.from(a.datos, 'utf8') : Buffer.from(a.datos)
    const datos = a.comprimir === false ? crudo : zlib.deflateRawSync(crudo)
    const metodo = a.comprimir === false ? 0 : 8
    const crc = crcLento(crudo)
    const local = Buffer.alloc(30)
    local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(20, 4); local.writeUInt16LE(metodo, 8)
    local.writeUInt16LE(0x21, 12); local.writeUInt32LE(crc, 14); local.writeUInt32LE(datos.length, 18)
    local.writeUInt32LE(crudo.length, 22); local.writeUInt16LE(nombre.length, 26)
    const central = Buffer.alloc(46)
    central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE(20, 4); central.writeUInt16LE(20, 6)
    central.writeUInt16LE(metodo, 10); central.writeUInt16LE(0x21, 14); central.writeUInt32LE(crc, 16)
    central.writeUInt32LE(datos.length, 20); central.writeUInt32LE(crudo.length, 24); central.writeUInt16LE(nombre.length, 28)
    central.writeUInt32LE(offset, 42)
    locales.push(local, nombre, datos)
    centrales.push(central, nombre)
    offset += local.length + nombre.length + datos.length
  }
  const indice = Buffer.concat(centrales)
  const fin = Buffer.alloc(22)
  fin.writeUInt32LE(0x06054b50, 0); fin.writeUInt16LE(archivos.length, 8); fin.writeUInt16LE(archivos.length, 10)
  fin.writeUInt32LE(indice.length, 12); fin.writeUInt32LE(offset, 16)
  return new Uint8Array(Buffer.concat([...locales, indice, fin]))
}

const NS = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
  + 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
const ESTILOS = '<styleSheet><cellXfs count="3"><xf/><xf fontId="1"/><xf numFmtId="164"/></cellXfs></styleSheet>'

type OpcionesDeParte = { estilos?: string; compartidos?: boolean; filasDelFiltro?: number; vinculosDeLaHoja?: boolean }

/** Una parte como las de scrapeo_por_sucursal.py: «Precios» con filtro y «Sucursales», que es la activa. */
function parte(sucursales: [string, number][], o: OpcionesDeParte = {}): { datos: Uint8Array<ArrayBuffer>; precios: string } {
  const filas = sucursales.reduce((n, [, p]) => n + p, 0)
  const hasta = (o.filasDelFiltro ?? filas) + 1
  let datos = '<row r="1"><c r="A1" s="1" t="inlineStr"><is><t>Sucursal</t></is></c></row>'
  let r = 2
  for (const [s, p] of sucursales) {
    for (let i = 0; i < p; i++, r++) {
      datos += `<row r="${r}"><c r="A${r}" t="inlineStr"><is><t>${s.replace(/&/g, '&amp;')}</t></is></c>`
        + `<c r="H${r}" s="2"><v>${100 + i}</v></c></row>`
    }
  }
  const precios = `<?xml version="1.0"?><worksheet ${NS}><dimension ref="A1:J${hasta}"/><sheetViews><sheetView workbookViewId="0">`
    + `<pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>`
    + `<sheetData>${datos}</sheetData><autoFilter ref="A1:J${hasta}"/></worksheet>`
  const archivos: Archivo[] = [
    { nombre: '[Content_Types].xml', datos: '<Types/>' },
    { nombre: '_rels/.rels', datos: '<Relationships/>' },
    { nombre: 'xl/_rels/workbook.xml.rels', datos: '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
      + '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
      + '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet2.xml"/>'
      + '</Relationships>' },
    { nombre: 'xl/worksheets/sheet1.xml', datos: precios },
    { nombre: 'xl/worksheets/sheet2.xml', datos: `<worksheet ${NS}><sheetViews><sheetView tabSelected="1" workbookViewId="0"/></sheetViews><sheetData/></worksheet>` },
    { nombre: 'xl/workbook.xml', datos: `<?xml version="1.0"?><workbook ${NS}><bookViews><workbookView xWindow="240" activeTab="1"/></bookViews>`
      + '<sheets><sheet name="Precios" sheetId="1" r:id="rId1"/><sheet name="Sucursales" sheetId="2" r:id="rId2"/></sheets>'
      + `<definedNames><definedName name="_xlnm._FilterDatabase" localSheetId="0" hidden="1">Precios!$A$1:$J$${hasta}</definedName></definedNames></workbook>` },
    { nombre: 'xl/styles.xml', datos: o.estilos ?? ESTILOS },
    { nombre: 'xl/theme/theme1.xml', datos: '<a:theme/>' },
    { nombre: 'docProps/core.xml', datos: '<cp:coreProperties/>' },
    { nombre: 'docProps/app.xml', datos: '<Properties><TitlesOfParts>Precios, Sucursales</TitlesOfParts></Properties>' },
  ]
  if (o.compartidos) archivos.push({ nombre: 'xl/sharedStrings.xml', datos: '<sst/>' })
  if (o.vinculosDeLaHoja) archivos.push({ nombre: 'xl/worksheets/_rels/sheet1.xml.rels', datos: '<Relationships/>' })
  return { datos: armarZip(archivos), precios }
}

const conSucursales = (lista: [string, number][], o?: OpcionesDeParte): ParteBajada & { precios: string } => {
  const p = parte(lista, o)
  return { datos: p.datos, precios: p.precios, filas: lista.reduce((n, [, x]) => n + x, 0),
    sucursales: lista.map(([nombre, productos]) => ({ nombre, productos })) }
}

/** Lo de adentro de una entrada (descomprimido con zlib, no con el código que se prueba). */
function contenido(zip: Uint8Array, nombre: string): Buffer {
  const e = leerZip(zip).get(nombre)
  if (!e) throw new Error(`falta ${nombre}`)
  const datos = Buffer.from(bytesDe(zip, e))
  return e.metodo === 8 ? zlib.inflateRawSync(datos) : datos
}

async function pruebasCrc() {
  console.log('crc32')
  igual('el valor de control de «123456789»', crc32(txt('123456789')).toString(16), 'cbf43926')
  igual('vacío', crc32(new Uint8Array(0)), 0)
  const azar = new Uint8Array(100_003)
  let semilla = 7
  for (let i = 0; i < azar.length; i++) { semilla = (semilla * 1103515245 + 12345) >>> 0; azar[i] = semilla >>> 24 }
  igual('igual que bit por bit (largo que no es múltiplo de 8)', crc32(azar), crcLento(azar))
  for (const corte of [1, 7, 8, 9, 4096, 50_001]) {
    igual(`de a pedazos (corte en ${corte})`, crc32(azar.subarray(corte), crc32(azar.subarray(0, corte))), crcLento(azar))
  }
  igual('crc32DePiezas: varias piezas seguidas', await crc32DePiezas([azar.subarray(0, 10), azar.subarray(10)], async () => {}), crcLento(azar))
  igual('crc32DePiezas respirando entre pedazos (MessageChannel)', await crc32DePiezas([azar]), crcLento(azar))
}

async function pruebasZip() {
  console.log('leer y escribir zip')
  const zip = armarZip([
    { nombre: 'guardado.txt', datos: 'hola', comprimir: false },
    { nombre: 'comprimido.xml', datos: '<a>' + 'x'.repeat(5000) + '</a>' },
  ])
  const entradas = leerZip(zip)
  igual('lee el índice', [...entradas.keys()], ['guardado.txt', 'comprimido.xml'])
  const c = entradas.get('comprimido.xml')!
  igual('método y tamaño', [c.metodo, c.tamano], [8, 5007])
  ok('lo comprimido, tal cual', Buffer.from(bytesDe(zip, c)).equals(zlib.deflateRawSync('<a>' + 'x'.repeat(5000) + '</a>')))
  igual('abrirEntrada descomprime y comprueba el CRC', deTxt(await abrirEntrada(zip, c)).length, 5007)
  igual('abrirEntrada de uno guardado', deTxt(await abrirEntrada(zip, entradas.get('guardado.txt')!)), 'hola')

  const alterado = zip.slice()
  alterado[bytesDe(zip, entradas.get('guardado.txt')!).byteOffset] ^= 1
  await falla('un byte cambiado: el CRC no da', () => abrirEntrada(alterado, leerZip(alterado).get('guardado.txt')!), 'dañado', ZipRoto)
  await falla('cualquier cosa no es un ZIP', () => leerZip(txt('esto no es un zip, es un texto cualquiera')), 'no es un ZIP', ZipRoto)
  await falla('cortado al final (sin índice)', () => leerZip(zip.subarray(0, zip.byteLength - 30)), 'no es un ZIP', ZipRoto)
  const sinMedio = juntar([zip.subarray(0, 40), zip.subarray(zip.byteLength - 200)])
  await falla('cortado en el medio', () => {
    const e = leerZip(sinMedio)
    for (const x of e.values()) bytesDe(sinMedio, x)
  }, '', ZipRoto)

  // Lo escrito acá lo lee zlib (no solo este mismo código).
  const piezas = escribirZip([
    guardado('Precios Géant 2026-12-07.txt', txt('ñandú')),
    copiado('copiado.xml', zip, c),
  ])
  const nuevo = juntar(piezas as Uint8Array[])
  const leido = leerZip(nuevo)
  igual('los nombres, en UTF-8', [...leido.keys()], ['Precios Géant 2026-12-07.txt', 'copiado.xml'])
  ok('con el bit 11 (UTF-8) prendido', [...leido.values()].every(e => (e.marcas & 0x0800) !== 0))
  ok('en el encabezado local también', new DataView(nuevo.buffer).getUint16(6, true) === 0x0800)
  const g = leido.get('Precios Géant 2026-12-07.txt')!
  igual('lo generado va sin comprimir, con su CRC', [g.metodo, g.crc], [0, crcLento(txt('ñandú'))])
  igual('lo generado se lee', contenido(nuevo, 'Precios Géant 2026-12-07.txt').toString('utf8'), 'ñandú')
  const k = leido.get('copiado.xml')!
  igual('lo copiado conserva método, CRC y tamaños', [k.metodo, k.crc, k.comprimido, k.tamano], [c.metodo, c.crc, c.comprimido, c.tamano])
  ok('lo copiado se descomprime igual', contenido(nuevo, 'copiado.xml').toString('utf8') === '<a>' + 'x'.repeat(5000) + '</a>')
  ok('y el CRC de lo copiado da', crcLento(contenido(nuevo, 'copiado.xml')) === k.crc)
}

async function pruebasExcel() {
  console.log('el Excel unido de una cadena')
  const p1 = conSucursales([['Devoto A', 2], ['Devoto Punta & Cía', 1]])
  const p2 = conSucursales([['Devoto Z', 3]])
  const piezas = await armarExcel('Devoto', '2026-12-07', [p1, p2])
  const libro = juntar(piezas)
  const entradas = leerZip(libro)
  igual('los archivos del libro', [...entradas.keys()], [
    '[Content_Types].xml', '_rels/.rels', 'docProps/core.xml', 'xl/workbook.xml', 'xl/_rels/workbook.xml.rels',
    'xl/styles.xml', 'xl/theme/theme1.xml', 'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml', 'xl/worksheets/sheet3.xml',
  ])
  ok('todos con su CRC bien', [...entradas.keys()].every(n => crcLento(contenido(libro, n)) === entradas.get(n)!.crc))
  ok('la hoja de cada parte, copiada byte por byte (comprimida)', [p1, p2].every((p, k) => {
    const original = leerZip(p.datos).get('xl/worksheets/sheet1.xml')!
    return Buffer.from(bytesDe(libro, entradas.get(`xl/worksheets/sheet${k + 1}.xml`)!)).equals(Buffer.from(bytesDe(p.datos, original)))
  }))
  igual('y se lee igual que en la parte', contenido(libro, 'xl/worksheets/sheet2.xml').toString('utf8'), p2.precios)

  const wb = contenido(libro, 'xl/workbook.xml').toString('utf8')
  igual('las hojas: una por parte y Sucursales al final', Array.from(wb.matchAll(/<sheet name="([^"]+)"/g), m => m[1]),
    ['Precios 1', 'Precios 2', 'Sucursales'])
  ok('abre en Sucursales (activeTab)', wb.includes('<workbookView activeTab="2"/>'))
  ok('el filtro de cada hoja', wb.includes(`localSheetId="0" hidden="1">'Precios 1'!$A$1:$J$4<`)
    && wb.includes(`localSheetId="1" hidden="1">'Precios 2'!$A$1:$J$4<`))
  const hojas = [1, 2, 3].map(k => contenido(libro, `xl/worksheets/sheet${k}.xml`).toString('utf8'))
  igual('solo Sucursales está seleccionada (si no, Excel las abre agrupadas)', hojas.map(h => h.includes('tabSelected="1"')), [false, false, true])

  const suc = hojas[2]
  const celdas = Array.from(suc.matchAll(/<c r="([A-C]\d+)"[^>]*>(?:<is><t[^>]*>([^<]*)<\/t><\/is>|<v>([^<]*)<\/v>)<\/c>/g), m => [m[1], m[2] ?? m[3]])
  igual('la hoja Sucursales: cada una, sus productos y su hoja', celdas, [
    ['A1', 'Sucursal'], ['B1', 'Productos'], ['C1', 'Está en la hoja'],
    ['A2', 'Devoto A'], ['B2', '2'], ['C2', 'Precios 1'],
    ['A3', 'Devoto Punta &amp; Cía'], ['B3', '1'], ['C3', 'Precios 1'],
    ['A4', 'Devoto Z'], ['B4', '3'], ['C4', 'Precios 2'],
    ['A6', 'Devoto · precios del 2026-12-07 · una fila por producto y sucursal, sin agrupar. Excel no admite más de 1.048.576 '
      + 'filas por hoja: cada sucursal está entera en la hoja que dice la columna C. Para ver una sucursal: esa hoja, filtro de la columna Sucursal.'],
  ])
  ok('el encabezado con el estilo de las partes', suc.includes('<c r="A1" s="1" t="inlineStr">'))

  const vinculos = contenido(libro, 'xl/_rels/workbook.xml.rels').toString('utf8')
  ok('los vínculos: las tres hojas, el formato y el tema', ['worksheets/sheet1.xml', 'worksheets/sheet2.xml', 'worksheets/sheet3.xml',
    'Target="styles.xml"', 'Target="theme/theme1.xml"'].every(x => vinculos.includes(x)))
  const raiz = contenido(libro, '_rels/.rels').toString('utf8')
  ok('la raíz no apunta a lo que no está (docProps/app.xml)', raiz.includes('xl/workbook.xml') && !raiz.includes('app.xml'))
  const tipos = contenido(libro, '[Content_Types].xml').toString('utf8')
  ok('los tipos de cada parte del libro', ['/xl/worksheets/sheet3.xml', '/xl/workbook.xml', '/xl/styles.xml', '/xl/theme/theme1.xml',
    '/docProps/core.xml'].every(x => tipos.includes(`PartName="${x}"`)) && !tipos.includes('app.xml'))

  console.log('una sola parte')
  const sola = conSucursales([['Géant Nuevocentro', 2]])
  const unica = await armarExcel('Géant', '2026-12-07', [sola])
  ok('va tal cual (ya trae Precios y Sucursales)', unica.length === 1 && unica[0] === sola.datos)
  await falla('si llegó cortada, lo dice', () => armarExcel('Géant', '2026-12-07', [{ ...sola, datos: sola.datos.subarray(0, 200) }]),
    'El Excel de Géant llegó incompleto o dañado')

  console.log('lo que no se puede unir')
  await falla('una parte que llegó cortada', () => armarExcel('Devoto', '2026-12-07', [p1, { ...p2, datos: p2.datos.subarray(0, 300) }]),
    'La parte 2 de Devoto llegó incompleta o dañada')
  await falla('una parte que no es la de la lista (otras filas)', () => armarExcel('Devoto', '2026-12-07', [p1, conSucursales([['Devoto Z', 3]], { filasDelFiltro: 9 })]),
    'La parte 2 de Devoto no coincide con la lista de la semana')
  await falla('otro formato (de otra corrida)', () => armarExcel('Devoto', '2026-12-07', [p1, conSucursales([['Devoto Z', 3]], { estilos: '<styleSheet/>' })]),
    'no es de la misma corrida')
  await falla('textos compartidos', () => armarExcel('Devoto', '2026-12-07', [p1, conSucursales([['Devoto Z', 3]], { compartidos: true })]),
    'tiene los textos aparte')
  await falla('una hoja con vínculos propios', () => armarExcel('Devoto', '2026-12-07', [conSucursales([['Devoto A', 1]], { vinculosDeLaHoja: true }), p2]),
    'con vínculos')
  await falla('sin partes', () => armarExcel('Devoto', '2026-12-07', []), 'no tiene partes')
}

async function pruebasZipDeTodo() {
  console.log('el zip de «Descargar todo»')
  const disco = txt('excel de disco')
  const geant = txt('excel de géant')
  const cuando = new Date(2026, 11, 7, 9, 30, 10)
  const zip = juntar(zipDeTodo([
    { nombre: 'Precios Disco 2026-12-07.xlsx', tamano: disco.byteLength, crc: crc32(disco), contenido: disco },
    { nombre: 'Precios Géant 2026-12-07.xlsx', tamano: geant.byteLength, crc: crc32(geant), contenido: geant },
  ], cuando) as Uint8Array[])
  const e = leerZip(zip)
  igual('un Excel por cadena, con su nombre con tilde', [...e.keys()], ['Precios Disco 2026-12-07.xlsx', 'Precios Géant 2026-12-07.xlsx'])
  const g = e.get('Precios Géant 2026-12-07.xlsx')!
  igual('guardado tal cual, con su CRC32', [g.metodo, g.crc, g.comprimido, g.tamano], [0, crcLento(geant), geant.byteLength, geant.byteLength])
  ok('con el bit de UTF-8', (g.marcas & 0x0800) !== 0)
  ok('se saca igual', contenido(zip, 'Precios Géant 2026-12-07.xlsx').equals(Buffer.from(geant)))
  const v = new DataView(zip.buffer, zip.byteOffset)
  igual('con la hora de ahora (la que van a tener los archivos)', [v.getUint16(10, true), v.getUint16(12, true)],
    [(9 << 11) | (30 << 5) | 5, ((2026 - 1980) << 9) | (12 << 5) | 7])
  const blobs = zipDeTodo([{ nombre: 'a.xlsx', tamano: 3, crc: 0, contenido: 'BLOB' }])
  ok('el contenido va tal cual entre los encabezados (un Blob no se copia)', blobs.length === 4 && blobs[1] === 'BLOB')
}

/** El manifiesto, para tocarlo a mano y romperlo. */
type Tocable = Record<string, any>

function manifiesto(cambios: (m: Tocable) => void = () => {}) {
  const url = (n: string) => `https://${HOST_DEL_STORAGE}/storage/v1/s3/precios-semana/2026-12-07/${encodeURIComponent(n)}`
    + '?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Date=20261207T071200Z&X-Amz-Expires=604800&X-Amz-Signature=abc'
  const m = {
    version: 1, fecha: '2026-12-07', vence: '2026-12-14T07:12:00Z', faltan: ['FarmaShop'],
    cadenas: [
      { cadena: 'Devoto', archivo: 'Precios Devoto 2026-12-07.xlsx', filas: 5, mb: 0.2, partes: [
        { url: url('Precios Devoto 2026-12-07 (parte 1 de 2).xlsx'), archivo: 'Precios Devoto 2026-12-07 (parte 1 de 2).xlsx', filas: 3, mb: 0.1,
          sucursales: [{ nombre: 'Devoto A', productos: 2 }, { nombre: 'Devoto B', productos: 1 }] },
        { url: url('Precios Devoto 2026-12-07 (parte 2 de 2).xlsx'), archivo: 'Precios Devoto 2026-12-07 (parte 2 de 2).xlsx', filas: 2, mb: 0.1,
          sucursales: [{ nombre: 'Devoto C', productos: 2 }] },
      ] },
      { cadena: 'Géant', archivo: 'Precios Géant 2026-12-07.xlsx', filas: 1, mb: 0.1, partes: [
        { url: url('Precios Geant 2026-12-07.xlsx'), archivo: 'Precios Géant 2026-12-07.xlsx', filas: 1, mb: 0.1,
          sucursales: [{ nombre: 'Géant Nuevocentro', productos: 1 }] },
      ] },
    ],
  }
  cambios(m)
  return m
}

async function pruebasManifiesto() {
  console.log('links')
  const bueno = `https://${HOST_DEL_STORAGE}/storage/v1/s3/precios-semana/2026-12-07/manifiesto.json?X-Amz-Date=20261207T071200Z&X-Amz-Expires=604800`
  ok('acepta el link firmado del Storage', linkDelStorage(bueno)?.href === bueno)
  for (const [que, link] of [
    ['http', bueno.replace('https:', 'http:')],
    ['otro host', 'https://ejemplo.com/storage/v1/s3/x'],
    ['un host que empieza igual', `https://${HOST_DEL_STORAGE}.ejemplo.com/storage/v1/s3/x`],
    ['otro proyecto de Supabase', 'https://otroproyecto.supabase.co/storage/v1/s3/x'],
    ['con usuario', `https://alguien@${HOST_DEL_STORAGE}/storage/v1/s3/x`],
    ['con puerto', `https://${HOST_DEL_STORAGE}:8443/storage/v1/s3/x`],
    ['fuera del Storage', `https://${HOST_DEL_STORAGE}/rest/v1/clientes`],
    ['saliendo con ..', `https://${HOST_DEL_STORAGE}/storage/v1/../../rest/v1/clientes`],
    ['saliendo con %2e%2e', `https://${HOST_DEL_STORAGE}/storage/v1/%2e%2e/%2e%2e/rest/v1/clientes`],
    ['javascript', 'javascript:alert(1)'],
    ['vacío', ''],
    ['cualquier cosa', 'no es un link'],
  ]) ok(`rechaza ${que}`, linkDelStorage(link) === null)
  ok('rechaza lo que no es texto', linkDelStorage(undefined) === null && linkDelStorage(42) === null)
  igual('hasta cuándo anda un link firmado', venceElLink(new URL(bueno))?.toISOString(), '2026-12-14T07:12:00.000Z')
  igual('un link sin firma no dice', venceElLink(new URL(`https://${HOST_DEL_STORAGE}/storage/v1/x`)), null)

  console.log('manifiesto')
  const m = leerManifiesto(manifiesto())
  igual('la semana y hasta cuándo', [m.fecha, m.vence.toISOString(), m.faltan], ['2026-12-07', '2026-12-14T07:12:00.000Z', ['FarmaShop']])
  igual('las cadenas, con su Excel unido', m.cadenas.map(c => [c.cadena, c.archivo, c.partes.length]),
    [['Devoto', 'Precios Devoto 2026-12-07.xlsx', 2], ['Géant', 'Precios Géant 2026-12-07.xlsx', 1]])
  igual('las sucursales de cada parte', m.cadenas[0].partes[1].sucursales, [{ nombre: 'Devoto C', productos: 2 }])
  const mal: [string, (m: Tocable) => void, string][] = [
    ['otra versión', x => { x.version = 2 }, 'otra versión'],
    ['sin fecha', x => { x.fecha = 'el lunes' }, 'fecha'],
    ['sin vencimiento', x => { delete x.vence }, 'hasta cuándo'],
    ['sin cadenas', x => { x.cadenas = [] }, 'cadenas'],
    ['una parte de otro lado', x => { x.cadenas[0].partes[1].url = 'https://ejemplo.com/storage/v1/x.xlsx' },
      'la parte 2 de Devoto no tiene un link del Storage'],
    ['un nombre de archivo con barras', x => { x.cadenas[1].archivo = '../Precios.xlsx' }, 'nombre de archivo'],
    ['un nombre que no es .xlsx', x => { x.cadenas[1].archivo = 'Precios Géant.exe' }, 'nombre de archivo'],
    ['más filas de las que entran en una hoja', x => { x.cadenas[1].partes[0].filas = FILAS_POR_HOJA; x.cadenas[1].filas = FILAS_POR_HOJA },
      'cuántas filas'],
    ['las sucursales no suman', x => { x.cadenas[0].partes[0].sucursales[0].productos = 7 }, 'no suman sus filas'],
    ['las partes no suman', x => { x.cadenas[0].filas = 9 }, 'las partes de Devoto no suman'],
    ['una sucursal sin nombre', x => { x.cadenas[0].partes[0].sucursales[0].nombre = '' }, 'sin nombre'],
  ]
  for (const [que, cambio, dice] of mal) await falla(`rechaza: ${que}`, () => leerManifiesto(manifiesto(cambio)), dice, ManifiestoInvalido)
  await falla('rechaza lo que no es un objeto', () => leerManifiesto([1, 2]), 'no es un manifiesto', ManifiestoInvalido)
  await falla('rechaza null', () => leerManifiesto(null), 'no es un manifiesto', ManifiestoInvalido)
}

/**
 * Las partes y el manifiesto de verdad, en contrato/: Devoto en dos partes y
 * Géant en una, como quedan en el Storage (cada archivo, con el nombre de su
 * clave). Las arma backend/tests/test_contrato_descargar_todo.py con
 * scrapeo_por_sucursal.py (XlsxWriter) y subir_precios.py. Si un lado cambia
 * un campo del manifiesto, o XlsxWriter cambia cómo escribe un libro, falla
 * esta prueba o la de Python.
 */
const CONTRATO = path.join(__dirname, '..', '..', 'lib', 'precios', 'contrato')
/** Lo que devolvería el Storage para un link: el archivo de contrato/ con el nombre de su clave. */
const delStorage = (url: string) =>
  new Uint8Array(fs.readFileSync(path.join(CONTRATO, decodeURIComponent(new URL(url).pathname.split('/').pop() ?? ''))))

async function pruebasContrato() {
  console.log('las partes y el manifiesto de verdad (contrato/, de los scripts de Python)')
  const m = leerManifiesto(JSON.parse(fs.readFileSync(path.join(CONTRATO, 'manifiesto.json'), 'utf8')))
  // Desde el 29/12/2026 los lunes se baja el scrapeo total (todas las cadenas que se bajan desde el servidor:
  // Super en Casa y Electrohogar no): faltan todas menos Devoto y Géant, que la muestra sí trae.
  igual('la semana, hasta cuándo y las que faltan', [m.fecha, m.vence.toISOString(), m.faltan],
    ['2026-12-07', '2026-12-14T07:12:00.000Z', ['Disco', 'Ta-Ta', 'El Dorado', 'LOi', 'FarmaShop', 'Pigalle',
      'Cover Company', 'Farmacity', 'San Roque', 'El Clon', 'Mosca', 'Divino', 'Botiga', 'DIMM',
      'Stienda', 'Zona Tecno', 'AMV', 'Fama', 'Estación Hogar', 'Sodimac']])
  igual('cada cadena: su Excel unido, sus filas y sus partes', m.cadenas.map(c => [c.cadena, c.archivo, c.filas, c.partes.length]),
    [['Devoto', 'Precios Devoto 2026-12-07.xlsx', 5, 2], ['Géant', 'Precios Géant 2026-12-07.xlsx', 1, 1]])
  igual('las sucursales de cada parte, con cuántos productos trae cada una', m.cadenas[0].partes.map(p => p.sucursales), [
    [{ nombre: 'Devoto Carrasco', productos: 2 }, { nombre: 'Devoto Pocitos', productos: 1 }],
    [{ nombre: 'Devoto Punta del Este', productos: 2 }],
  ])
  ok('cada link es del Storage y vence cuando dice el manifiesto',
    m.cadenas.every(c => c.partes.every(p => venceElLink(new URL(p.url))?.getTime() === m.vence.getTime())))

  const [devoto, geant] = m.cadenas
  const partes = devoto.partes.map(p => ({ datos: delStorage(p.url), filas: p.filas, sucursales: p.sucursales }))
  const libro = juntar(await armarExcel(devoto.cadena, m.fecha, partes))
  const entradas = leerZip(libro)
  igual('Devoto unido: los archivos del libro', [...entradas.keys()], [
    '[Content_Types].xml', '_rels/.rels', 'docProps/core.xml', 'xl/workbook.xml', 'xl/_rels/workbook.xml.rels',
    'xl/styles.xml', 'xl/theme/theme1.xml', 'xl/worksheets/sheet1.xml', 'xl/worksheets/sheet2.xml', 'xl/worksheets/sheet3.xml',
  ])
  ok('todos con su CRC bien', [...entradas.keys()].every(n => crcLento(contenido(libro, n)) === entradas.get(n)!.crc))
  ok('la hoja «Precios» de cada parte, copiada byte por byte', partes.every((p, k) => Buffer.from(bytesDe(libro,
    entradas.get(`xl/worksheets/sheet${k + 1}.xml`)!)).equals(Buffer.from(bytesDe(p.datos, leerZip(p.datos).get('xl/worksheets/sheet1.xml')!)))))
  const wb = contenido(libro, 'xl/workbook.xml').toString('utf8')
  igual('las hojas: una por parte y «Sucursales» al final', Array.from(wb.matchAll(/<sheet name="([^"]+)"/g), x => x[1]),
    ['Precios 1', 'Precios 2', 'Sucursales'])
  ok('abre en «Sucursales»', wb.includes('<workbookView activeTab="2"/>'))
  // Hasta la columna L: «Disponible» (30/12/2026) y «Precio sin cambios desde» (31/12/2026) van entre
  // «Precio sin descuento» y «Link».
  ok('el filtro de cada hoja, del largo de su parte (el que dejó XlsxWriter)',
    wb.includes(`localSheetId="0" hidden="1">'Precios 1'!$A$1:$L$4<`) && wb.includes(`localSheetId="1" hidden="1">'Precios 2'!$A$1:$L$3<`))
  ok('«Precio sin cambios desde»: una fecha (número con el formato de fecha) o «antes del …», y la parte sin fechas igual',
    contenido(libro, 'xl/worksheets/sheet1.xml').toString('utf8').includes('<c r="K2" s="3"><v>')
    && contenido(libro, 'xl/worksheets/sheet1.xml').toString('utf8').includes('antes del 07/12/2026')
    && !/<c r="K[2-9]/.test(contenido(libro, 'xl/worksheets/sheet2.xml').toString('utf8')))
  const hojas = [1, 2, 3].map(k => contenido(libro, `xl/worksheets/sheet${k}.xml`).toString('utf8'))
  igual('solo «Sucursales» está seleccionada: XlsxWriter deja «Precios» sin seleccionar', hojas.map(h => h.includes('tabSelected="1"')),
    [false, false, true])
  ok('los textos van en la hoja (XlsxWriter en constant_memory)', hojas[0].includes('t="inlineStr"') && !entradas.has('xl/sharedStrings.xml'))

  // El encabezado de «Sucursales» usa el estilo 1: en las partes es el del encabezado (negrita, blanco sobre azul).
  const estilos = contenido(libro, 'xl/styles.xml').toString('utf8')
  const xfs = Array.from(/<cellXfs[^>]*>([\s\S]*?)<\/cellXfs>/.exec(estilos)?.[1].matchAll(/<xf\b[^>]*>/g) ?? [], x => x[0])
  const fuentes = Array.from(estilos.matchAll(/<font>([\s\S]*?)<\/font>/g), x => x[1])
  const rellenos = Array.from(estilos.matchAll(/<fill>([\s\S]*?)<\/fill>/g), x => x[1])
  const fuente = fuentes[Number(/fontId="(\d+)"/.exec(xfs[1] ?? '')?.[1])] ?? ''
  const relleno = rellenos[Number(/fillId="(\d+)"/.exec(xfs[1] ?? '')?.[1])] ?? ''
  ok('el estilo 1 de XlsxWriter es el del encabezado (negrita, blanco sobre azul)',
    fuente.includes('<b/>') && fuente.includes('FFFFFFFF') && relleno.includes('FF1B3A6B'))
  ok('y lo usan el encabezado de «Precios» y el de «Sucursales»',
    hojas[0].includes('<c r="A1" s="1" t="inlineStr">') && hojas[2].includes('<c r="A1" s="1" t="inlineStr">'))
  const celdas = Array.from(hojas[2].matchAll(/<c r="([A-C]\d+)"[^>]*>(?:<is><t[^>]*>([^<]*)<\/t><\/is>|<v>([^<]*)<\/v>)<\/c>/g),
    x => [x[1], x[2] ?? x[3]])
  igual('«Sucursales»: cada una, sus productos y su hoja', celdas.slice(0, 12), [
    ['A1', 'Sucursal'], ['B1', 'Productos'], ['C1', 'Está en la hoja'],
    ['A2', 'Devoto Carrasco'], ['B2', '2'], ['C2', 'Precios 1'],
    ['A3', 'Devoto Pocitos'], ['B3', '1'], ['C3', 'Precios 1'],
    ['A4', 'Devoto Punta del Este'], ['B4', '2'], ['C4', 'Precios 2'],
  ])
  const vinculos = contenido(libro, 'xl/_rels/workbook.xml.rels').toString('utf8')
  ok('los vínculos: las tres hojas, el formato y el tema de XlsxWriter', ['worksheets/sheet1.xml', 'worksheets/sheet2.xml',
    'worksheets/sheet3.xml', 'Target="styles.xml"', 'Target="theme/theme1.xml"'].every(x => vinculos.includes(x)))
  const tipos = contenido(libro, '[Content_Types].xml').toString('utf8')
  ok('los tipos de cada parte del libro, y no los de lo que no se copia (docProps/app.xml)', ['/xl/worksheets/sheet3.xml',
    '/xl/workbook.xml', '/xl/styles.xml', '/xl/theme/theme1.xml', '/docProps/core.xml'].every(x => tipos.includes(`PartName="${x}"`))
    && !tipos.includes('app.xml'))

  const unica = await armarExcel(geant.cadena, m.fecha, geant.partes.map(p => ({ datos: delStorage(p.url), filas: p.filas, sucursales: p.sucursales })))
  ok('Géant, de una parte, va tal cual', unica.length === 1 && Buffer.from(unica[0]).equals(fs.readFileSync(path.join(CONTRATO, 'Precios Geant 2026-12-07.xlsx'))))
}

async function main() {
  await pruebasCrc()
  await pruebasZip()
  await pruebasExcel()
  await pruebasZipDeTodo()
  await pruebasManifiesto()
  await pruebasContrato()
  if (fallos) {
    console.log(`\n${fallos} prueba(s) fallaron`)
    process.exit(1)
  }
  console.log('\nTodas las pruebas de «Descargar todo» pasaron')
}

main().catch(e => { console.error(e); process.exit(1) })
