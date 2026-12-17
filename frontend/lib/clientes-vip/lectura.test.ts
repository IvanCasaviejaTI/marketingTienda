// Pruebas de la lectura entera de un archivo de Clientes VIP (lo que hace el worker): un Excel de
// verdad con varias hojas, un zip con un Excel adentro, un .xlsb, una página con montos enteros.
// Ivan (15/12/2026): «el excel puede contener más de una página, debe leerlas todas… es necesario
// que confirmes si se leyó todo, antes de darle a cargar». npm run test:clientes-vip. Con datos inventados.
import assert from 'node:assert/strict'
import { confirmarLectura } from './confirmar'
import { resumirArchivo } from './leer'
import { ArchivoInvalido } from './resumen'
import { ES_XLSB } from './texto'
import { XlsxInvalido } from './xlsx'
import { ZipInvalido } from './zip'

let pasaron = 0
async function prueba(nombre: string, fn: () => Promise<void>) {
  await fn()
  pasaron++
  console.log('  ✓', nombre)
}

const HOY = new Date('2026-12-15T12:00:00Z')

// --- Un zip mínimo (sin comprimir) y un .xlsx mínimo, para armar archivos de prueba ---

const bytes = (t: string) => new TextEncoder().encode(t)

function zip(entradas: { nombre: string; datos: Uint8Array }[]): Uint8Array {
  const partes: Uint8Array[] = []
  const central: Uint8Array[] = []
  let off = 0
  const cab = (largo: number) => { const b = new Uint8Array(largo); return { b, v: new DataView(b.buffer) } }
  for (const e of entradas) {
    const nombre = bytes(e.nombre)
    const l = cab(30)
    l.v.setUint32(0, 0x04034b50, true); l.v.setUint16(4, 20, true); l.v.setUint32(18, e.datos.length, true)
    l.v.setUint32(22, e.datos.length, true); l.v.setUint16(26, nombre.length, true)
    partes.push(l.b, nombre, e.datos)
    const c = cab(46)
    c.v.setUint32(0, 0x02014b50, true); c.v.setUint16(4, 20, true); c.v.setUint16(6, 20, true); c.v.setUint32(20, e.datos.length, true)
    c.v.setUint32(24, e.datos.length, true); c.v.setUint16(28, nombre.length, true); c.v.setUint32(42, off, true)
    central.push(c.b, nombre)
    off += 30 + nombre.length + e.datos.length
  }
  const tamCentral = central.reduce((s, b) => s + b.length, 0)
  const fin = cab(22)
  fin.v.setUint32(0, 0x06054b50, true); fin.v.setUint16(8, entradas.length, true); fin.v.setUint16(10, entradas.length, true)
  fin.v.setUint32(12, tamCentral, true); fin.v.setUint32(16, off, true)
  const todo = [...partes, ...central, fin.b]
  const salida = new Uint8Array(todo.reduce((s, b) => s + b.length, 0))
  let o = 0
  for (const b of todo) { salida.set(b, o); o += b.length }
  return salida
}

const letra = (k: number) => String.fromCharCode(65 + k)
type Fila = { r: number; celdas: (string | number | null)[] }
function hoja(filas: Fila[]): string {
  const esc = (t: string) => t.replace(/&/g, '&amp;').replace(/</g, '&lt;')
  return '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
    + filas.map(f => `<row r="${f.r}">${f.celdas.map((v, k) => (v === null ? '' : typeof v === 'number'
      ? `<c r="${letra(k)}${f.r}"><v>${v}</v></c>` : `<c r="${letra(k)}${f.r}" t="inlineStr"><is><t>${esc(v)}</t></is></c>`)).join('')}</row>`).join('')
    + '</sheetData></worksheet>'
}
/** Un .xlsx con esas hojas; `grafico`: una hoja de gráfico al final (no tiene filas). */
function xlsx(hojas: { nombre: string; filas: Fila[] }[], grafico = ''): Uint8Array {
  const todas = grafico ? [...hojas.map(h => h.nombre), grafico] : hojas.map(h => h.nombre)
  const libro = `<workbook xmlns:r="r"><sheets>${todas.map((n, k) => `<sheet name="${n}" sheetId="${k + 1}" r:id="rId${k + 1}"/>`).join('')}</sheets></workbook>`
  const rels = `<Relationships>${hojas.map((_, k) => `<Relationship Id="rId${k + 1}" Type="x/worksheet" Target="worksheets/sheet${k + 1}.xml"/>`).join('')}`
    + (grafico ? `<Relationship Id="rId${hojas.length + 1}" Type="x/chartsheet" Target="chartsheets/sheet1.xml"/>` : '') + '</Relationships>'
  return zip([
    { nombre: '[Content_Types].xml', datos: bytes('<Types/>') },
    { nombre: 'xl/workbook.xml', datos: bytes(libro) },
    { nombre: 'xl/_rels/workbook.xml.rels', datos: bytes(rels) },
    ...hojas.map((h, k) => ({ nombre: `xl/worksheets/sheet${k + 1}.xml`, datos: bytes(hoja(h.filas)) })),
    ...(grafico ? [{ nombre: 'xl/chartsheets/sheet1.xml', datos: bytes('<chartsheet/>') }] : []),
  ])
}

const NOMBRES = ['id_cliente', 'id_ticket', 'Fecha', 'Sucursal', 'Canal', 'Categoría', 'Subcategoría', 'Producto', 'Marca',
  'Unidades', 'Venta neta s/IVA', 'Margen neto s/IVA']
// Compras inventadas, con más textos que números (como el Excel de noviembre). 46331 = 5/11/2026.
const compra = (k: number): (string | number)[] => [5000 + k, 90000 + k, 46331, 'Centro', 'Salón', 'Almacén', 'Varios',
  `Producto ${k}`, 'Marca X', 1, 100, 10]

/** El Excel de cada mes, inventado: «Export 1» con los nombres y «Export 2» que sigue sin ellos, con un pie de totales. */
function excelDelMes(enLaPrimera: number, enLaSegunda: number, grafico = ''): Uint8Array {
  return xlsx([
    { nombre: 'Export 1', filas: [{ r: 1, celdas: NOMBRES }, ...Array.from({ length: enLaPrimera }, (_, k) => ({ r: 2 + k, celdas: compra(k) }))] },
    { nombre: 'Export 2', filas: [
      ...Array.from({ length: enLaSegunda }, (_, k) => ({ r: 1 + k, celdas: compra(enLaPrimera + k) })),
      { r: enLaSegunda + 1, celdas: ['Total', null, null, null, null, null, null, null, null, enLaPrimera + enLaSegunda, 100 * (enLaPrimera + enLaSegunda), 0] },
    ] },
  ], grafico)
}

const archivo = (datos: Uint8Array | string, nombre: string) => new File([typeof datos === 'string' ? bytes(datos) : datos.slice()], nombre)

;(async () => {
  await prueba('el Excel de dos hojas (la segunda sin los nombres): las lee enteras y confirma cada una antes de cargar', async () => {
    const { resumen: r } = await resumirArchivo(archivo(excelDelMes(30, 45), 'noviembre.xlsx'), {}, {}, HOY)
    assert.equal(r.filasArchivo, 76) // 30 + 45 + el pie
    assert.equal(r.clientes, 75)
    assert.equal(r.venta, 7500)
    assert.deepEqual(r.libro, [{ nombre: 'Export 1', oculta: false }, { nombre: 'Export 2', oculta: false }])
    assert.deepEqual(r.primerasDescartadas.map(d => [d.fila, d.archivo, d.motivo]), [[46, 'Export 2', 'filaDeTotales']])
    const c = confirmarLectura(r)
    assert.equal(c.completo, true)
    assert.equal(c.titulo, 'Se leyeron las 2 hojas del libro.')
    assert.deepEqual(c.partes.map(p => [p.nombre, p.texto]), [
      ['Export 1', '31 filas — 1 con los nombres de las columnas y 30 de compras'],
      ['Export 2', '46 filas — 45 de compras y 1 de totales'],
    ])
    assert.equal(c.total, 'Total: 77 filas leídas, 75 de compras.')
  })

  await prueba('una hoja que no se puede leer (un gráfico) sale en la cuenta, con su porqué', async () => {
    const { resumen: r } = await resumirArchivo(archivo(excelDelMes(2, 2, 'Gráfico'), 'con-grafico.xlsx'), {}, {}, HOY)
    const c = confirmarLectura(r)
    assert.equal(c.completo, false)
    assert.equal(c.titulo, 'Se leyeron 2 de las 3 hojas del libro.')
    assert.deepEqual(c.partes[2], { nombre: 'Gráfico', leida: false, texto: 'no se leyó: es un gráfico, no tiene filas' })
  })

  await prueba('un zip con un Excel adentro se lee (antes decía que no había ningún Excel)', async () => {
    const z = zip([{ nombre: 'compras/noviembre.xlsx', datos: excelDelMes(3, 2) }])
    const { resumen: r } = await resumirArchivo(archivo(z, 'noviembre.zip'), {}, {}, HOY)
    assert.equal(r.clientes, 5)
    assert.deepEqual(r.partes.map(p => p.nombre), ['noviembre.xlsx › Export 1', 'noviembre.xlsx › Export 2'])
    assert.equal(confirmarLectura(r).titulo, 'Se leyeron las 2 hojas del libro (adentro del zip).')
    // Si el Excel de adentro está roto, se dice cuál y qué pasa (sin contradecirse).
    const roto = zip([{ nombre: 'ventas.xlsx', datos: new Uint8Array(64) }])
    await assert.rejects(resumirArchivo(archivo(roto, 'roto.zip'), {}, {}, HOY),
      (e: unknown) => e instanceof XlsxInvalido && /^«ventas\.xlsx», adentro del zip, no se puede abrir/.test((e as Error).message))
  })

  await prueba('un .xlsb (con su nombre o adentro de un zip) dice qué hacer', async () => {
    const binario = zip([{ nombre: '[Content_Types].xml', datos: bytes('<Types/>') }, { nombre: 'xl/workbook.bin', datos: new Uint8Array(64) }])
    for (const nombre of ['compras.xlsb', 'compras.zip']) {
      await assert.rejects(resumirArchivo(archivo(binario, nombre), {}, {}, HOY),
        (e: unknown) => e instanceof ArchivoInvalido && (e as Error).message === ES_XLSB, nombre)
    }
    const conXlsb = zip([{ nombre: 'compras.xlsb', datos: new Uint8Array(64) }])
    await assert.rejects(resumirArchivo(archivo(conXlsb, 'compras.zip'), {}, {}, HOY),
      (e: unknown) => e instanceof ZipInvalido && /Adentro del zip está «compras\.xlsb», que no se puede leer acá/.test((e as Error).message))
  })

  await prueba('una página con los montos enteros («15.000») los lee de miles, todos igual', async () => {
    const filas = [['1001', '03/11/2026', '1.235'], ['1002', '04/11/2026', '15.000'], ['1003', '05/11/2026', '980']]
    const pagina = '<html><body><table><tr><th>Nro. cliente</th><th>Fecha</th><th>Importe neto</th></tr>'
      + filas.map(f => `<tr>${f.map(v => `<td>${v}</td>`).join('')}</tr>`).join('') + '</table></body></html>'
    const { resumen: r } = await resumirArchivo(archivo(pagina, 'ventas.xls'),
      { mapa: { id_cliente: 'nro_cliente', fecha: 'fecha', venta_neta_sin_iva: 'importe_neto' } }, {}, HOY)
    assert.equal(r.venta, 17215)
    assert.deepEqual(r.numeros, [{ campo: 'venta_neta_sin_iva', ejemplo: '1.235', decimal: false, cuantos: 2, por: 'costumbre' }])
    // Quien carga dice que el punto es la coma decimal: 1,235 + 15 + 980.
    const otra = await resumirArchivo(archivo(pagina, 'ventas.xls'),
      { mapa: { id_cliente: 'nro_cliente', fecha: 'fecha', venta_neta_sin_iva: 'importe_neto' }, decimales: { venta_neta_sin_iva: '.' } }, {}, HOY)
    assert.equal(otra.resumen.venta, 996)
    assert.equal(otra.resumen.numeros[0].por, 'elegido')
  })

  await prueba('si se supo algo que cambia lo leído (unidades, fechas, texto), se lee de nuevo y se avisa', async () => {
    const texto = 'id_cliente;id_ticket;fecha;sucursal;canal;categoria;unidades;venta_neta_sin_iva;margen_neto_sin_iva\n'
      + '1;1;02/11/2026;A;Smart;X;1.235;100;10\n2;2;15/11/2026;A;Smart;X;0.5;50;5\n'
    const releidas: string[] = []
    const { resumen: r } = await resumirArchivo(archivo(texto, 'compras.csv'), {},
      { avisar: (_r, porque) => { if (porque && !releidas.includes(porque)) releidas.push(porque) } }, HOY)
    assert.equal(releidas.length, 1)
    assert.match(releidas[0], /«1\.235» se había leído de miles y «0\.5» dice que no/)
    const unidades = r.filas.reduce((s, f) => s + f[4], 0)
    assert.equal(unidades, 2) // 1,235 + 0,5 redondeado; leído de miles hubiera dado 1236
    assert.equal(r.numeros.length, 0) // lo aclaró la columna: no hay nada que preguntar
  })

  console.log(`lectura entera de Clientes VIP: ${pasaron} pruebas en verde`)
})().catch(e => { console.error(e); process.exit(1) })
