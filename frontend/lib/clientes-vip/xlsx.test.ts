// Pruebas del Excel de Clientes VIP (Ivan, 15/12/2026: «las chicas quisieron subirlo y no pudieron»):
// npm run test:clientes-vip. Con datos inventados.
import assert from 'node:assert/strict'
import { normalizarColumna, Resumidor } from './resumen'
import { columnaDe, desescapar, fechaDeSerie, hojasEnOrden, lineaDeCsv, LectorDeHoja, textosCompartidos } from './xlsx'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

prueba('los nombres de las columnas, como salen del sistema, se entienden', () => {
  assert.equal(normalizarColumna('Venta neta s/IVA'), 'venta_neta_sin_iva')
  assert.equal(normalizarColumna('Margen neto s/IVA'), 'margen_neto_sin_iva')
  assert.equal(normalizarColumna('Categoría'), 'categoria')
  assert.equal(normalizarColumna('Subcategoría'), 'subcategoria')
  assert.equal(normalizarColumna('﻿id_cliente'), 'id_cliente')
  assert.equal(normalizarColumna(' SKU '), 'sku')
  assert.equal(normalizarColumna('venta_neta_sin_IVA'), 'venta_neta_sin_iva')   // los CSV de siempre, igual
})

prueba('lo de adentro del Excel: textos compartidos, columnas, fechas y el orden de las hojas', () => {
  assert.equal(desescapar('Jam&#243;n &amp; queso &lt;1kg&gt;'), 'Jamón & queso <1kg>')
  assert.deepEqual(textosCompartidos('<sst><si><t>Salón</t></si><si><r><t>Pan </t></r><r><t xml:space="preserve">dulce</t></r></si><si/></sst>'),
    ['Salón', 'Pan dulce', ''])
  assert.deepEqual(['A2', 'L9', 'Z1', 'AA3', 'AB10'].map(columnaDe), [0, 11, 25, 26, 27])
  assert.equal(fechaDeSerie(46334), '2026-11-08')
  assert.equal(fechaDeSerie(46327.75), '2026-11-01')            // con hora: el día
  const libro = '<workbook><sheets><sheet name="Export 1" sheetId="1" r:id="rId1"/><sheet name="Export 2" sheetId="2" r:id="rId2"/></sheets></workbook>'
  const rels = '<Relationships><Relationship Id="rId2" Type="x/worksheet" Target="worksheets/sheet2.xml"/><Relationship Id="rId1" Type="x/worksheet" Target="/xl/worksheets/sheet1.xml"/></Relationships>'
  assert.deepEqual(hojasEnOrden(libro, rels), [
    { nombre: 'Export 1', ruta: 'xl/worksheets/sheet1.xml' }, { nombre: 'Export 2', ruta: 'xl/worksheets/sheet2.xml' }])
})

prueba('una hoja leída de a pedazos (cortados en cualquier lado) da las mismas filas', () => {
  const compartidos = ['id_cliente', 'Fecha', 'Canal', 'Salón', 'Pan; dulce']
  const xml = '<worksheet><sheetData>'
    + '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
    + '<row r="2"><c r="A2"><v>101</v></c><c r="B2" s="3"><v>46334</v></c><c r="C2" t="s"><v>3</v></c><c r="E2" t="s"><v>4</v></c></row>'
    + '<row r="3"/>'
    + '<row r="4"><c r="A4" t="inlineStr"><is><t>102</t></is></c><c r="C4" t="str"><v>Ecommerce</v></c></row>'
    + '</sheetData></worksheet>'
  const esperadas = [['id_cliente', 'Fecha', 'Canal'], ['101', '46334', 'Salón', '', 'Pan; dulce'], ['102', '', 'Ecommerce']]
  for (const largo of [1, 7, 13, 50, xml.length]) {
    const filas: string[][] = []
    const lector = new LectorDeHoja(compartidos, f => filas.push(f))
    for (let i = 0; i < xml.length; i += largo) lector.agregar(xml.slice(i, i + largo))
    assert.deepEqual(filas, esperadas, `de a ${largo}`)
  }
  // La fila, como línea de CSV: la fecha de Excel como fecha y el «;» de un texto no corta la fila.
  assert.equal(lineaDeCsv(['101', '46334', 'Salón', '', 'Pan; dulce'], 1), '101;2026-11-08;Salón;;Pan  dulce')
})

prueba('el archivo de noviembre: columnas con otro nombre, sin marca propia, «Salón» y «Ecommerce», y dos hojas', () => {
  const r = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  r.nuevoArchivo('Export 1')
  r.agregarTexto('id_cliente;id_ticket;Fecha;Sucursal;Canal;SKU;Producto;Categoría;Subcategoría;Unidades;Venta neta s/IVA;Margen neto s/IVA\n'
    + '7;1;2026-11-08;Carrasco;Salón;13788;JAMON;FRESCOS;FIAMBRES;0.42;335.79;120.22\n'
    + '7;1;2026-11-08;Carrasco;Salón;200;PAN;PANADERIA;PAN;1;100;30\n')
  // La segunda hoja sigue a la primera, sin cabecera.
  r.continuarEn('Export 2')
  r.agregarTexto('8;2;2026-11-09;Pocitos;Ecommerce;300;LECHE;LACTEOS;LECHES;2;64.21;10\n;;;;;;;;;;;\n')
  const res = r.terminar()
  assert.deepEqual(res.meses, ['2026-11'])
  assert.equal(res.clientes, 2)
  assert.equal(res.filas.length, 2)
  const canal = Object.fromEntries(res.dimensiones.filter(d => d.dimension === 'canal').map(d => [d.valor, d.venta]))
  assert.deepEqual(canal, { 'Tienda Inglesa': 436, 'E-commerce': 64 })
  const mp = res.dimensiones.filter(d => d.dimension === 'marca_propia').map(d => d.valor)
  assert.deepEqual(mp, ['Sin dato'])
  // La fila vacía del final de la segunda hoja se cuenta como de esa hoja (la 2 de «Export 2»).
  assert.equal(res.descartadas, 1)
  assert.deepEqual(res.primerasDescartadas.map(d => [d.motivo, d.fila, d.archivo]), [['sinCliente', 2, 'Export 2']])
})

console.log(`Excel de Clientes VIP: ${pasaron} pruebas en verde`)
