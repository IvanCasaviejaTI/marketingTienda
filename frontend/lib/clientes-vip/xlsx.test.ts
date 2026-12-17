// Pruebas del Excel de Clientes VIP (Ivan, 15/12/2026: «las chicas quisieron subirlo y no pudieron»):
// npm run test:clientes-vip. Con datos inventados.
import assert from 'node:assert/strict'
import { fechaDeSerie } from './formatos'
import { HayQueElegirColumnas, normalizarColumna, Resumidor } from './resumen'
import { LectorDeTabla, textoDeCelda } from './tabla'
import { columnaDe, desescapar, hojasEnOrden, LectorDeHoja, numeroDeExcel, textosCompartidos } from './xlsx'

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
    { nombre: 'Export 1', ruta: 'xl/worksheets/sheet1.xml', oculta: false }, { nombre: 'Export 2', ruta: 'xl/worksheets/sheet2.xml', oculta: false }])
  assert.equal(hojasEnOrden('<sheets><sheet name="Notas" state="hidden" r:id="rId1"/></sheets>', '')[0].oculta, true)
})

prueba('una hoja leída de a pedazos (cortados en cualquier lado) da las mismas filas', () => {
  const compartidos = ['id_cliente', 'Fecha', 'Canal', 'Salón', 'Pan; dulce']
  const xml = '<worksheet><sheetData>'
    + '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c><c r="C1" t="s"><v>2</v></c></row>'
    + '<row r="2"><c r="A2"><v>101</v></c><c r="B2" s="3"><v>46334</v></c><c r="C2" t="s"><v>3</v></c><c r="E2" t="s"><v>4</v></c></row>'
    + '<row r="3"/>'
    + '<row r="4"><c r="A4" t="inlineStr"><is><t>102</t></is></c><c r="C4" t="str"><v>Ecommerce</v></c></row>'
    + '</sheetData></worksheet>'
  // Cada fila con su número de Excel (la 3 está vacía: no tiene celdas).
  const esperadas = [[['id_cliente', 'Fecha', 'Canal'], 1], [['101', '46334', 'Salón', '', 'Pan; dulce'], 2], [[], 3], [['102', '', 'Ecommerce'], 4]]
  for (const largo of [1, 7, 13, 50, xml.length]) {
    const filas: [string[], number | undefined][] = []
    const lector = new LectorDeHoja(compartidos, (f, n) => filas.push([f, n]))
    for (let i = 0; i < xml.length; i += largo) lector.agregar(xml.slice(i, i + largo))
    assert.deepEqual(filas, esperadas, `de a ${largo}`)
  }
})

prueba('el número de fila que se muestra es el de Excel, aunque haya filas vacías (que no están en el archivo)', () => {
  // Revisión del 15/12/2026: sin el «r» de la fila, la fila 10 de Excel se mostraba como la 9.
  const xml = '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>id_cliente</t></is></c><c r="B1" t="inlineStr"><is><t>Fecha</t></is></c>'
    + '<c r="C1" t="inlineStr"><is><t>Venta neta s/IVA</t></is></c></row>'
    + '<row r="2"><c r="A2"><v>101</v></c><c r="B2"><v>46334</v></c><c r="C2"><v>50</v></c></row>'
    + '<row r="5"><c r="A5"><v>102</v></c><c r="C5"><v>60</v></c></row></sheetData>'
  const mapa = { id_cliente: 'id_cliente', fecha: 'fecha', venta_neta_sin_iva: 'venta_neta_sin_iva' }
  const r = new Resumidor(new Date('2026-12-15T12:00:00Z'), { mapa })
  r.nuevoArchivo('Datos')
  new LectorDeHoja([], (f, n) => r.agregarFila(f, n)).agregar(xml)
  const res = r.terminar()
  assert.deepEqual(res.primerasDescartadas.map(d => [d.fila, d.motivo]), [[5, 'sinFecha']])
  assert.deepEqual(res.partes.map(p => [p.lineas, p.cabeceras, p.compras, p.descartadas, p.vacias]), [[5, 1, 1, 1, 2]])
  // En una página, una fila vacía (<tr></tr>) también cuenta para el número de las de abajo.
  const t = new Resumidor(new Date('2026-12-15T12:00:00Z'), { mapa })
  new LectorDeTabla(t).agregar('<table><tr><th>id_cliente</th><th>Fecha</th><th>Venta neta s/IVA</th></tr><tr></tr><tr/>'
    + '<tr><td>101</td><td>2026-11-08</td><td>50</td></tr><tr><td>Total</td><td></td><td>50</td></tr></table>')
  assert.deepEqual(t.terminar().primerasDescartadas.map(d => [d.fila, d.motivo]), [[5, 'filaDeTotales']])
})

prueba('un número de Excel nunca queda ambiguo («1.235» es uno coma doscientos treinta y cinco)', () => {
  assert.equal(numeroDeExcel('1.235'), '1.2350')
  assert.equal(numeroDeExcel('-12.345'), '-12.3450')
  for (const v of ['1235', '335.79', '0.420', '1234.567', '46334.427', '1.5E-3']) assert.equal(numeroDeExcel(v), v)
})

/** Las filas de una compra inventada con muchos textos (como el Excel de noviembre: 7 números y 6 textos). */
const CON_TEXTOS = ['id_cliente', 'id_ticket', 'Fecha', 'Sucursal', 'Canal', 'Categoría', 'Unidades', 'Venta neta s/IVA',
  'Margen neto s/IVA', 'Subcategoría', 'Producto', 'Marca', 'Marca propia']
const conTextos = (k: number) => [String(3000 + k), `T${k}`, '46331', 'Centro', 'Tienda Inglesa', 'Almacén', '1', '100', '10',
  'Almacén varios', `Producto ${k}`, 'Marca X', 'No']

prueba('una hoja que sigue a otra se lee entera, aunque sus filas tengan más textos que números', () => {
  // Revisión del 15/12/2026: en «Export 2» (sin cabecera) se salteaban hasta 30 filas sin contarlas.
  const r = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  r.nuevoArchivo('Export 1')
  r.agregarFila(CON_TEXTOS)
  for (let k = 0; k < 5; k++) r.agregarFila(conTextos(k))
  r.continuarEn('Export 2')
  for (let k = 5; k < 45; k++) r.agregarFila(conTextos(k))
  r.continuarEn('Export 3') // empieza con los nombres repetidos y un título: se cuentan y se dicen
  r.agregarFila(CON_TEXTOS)
  r.agregarFila(['Ventas VIP (continuación)'])
  r.agregarFila(conTextos(45))
  const res = r.terminar()
  assert.equal(res.filasArchivo, 47)
  assert.equal(res.clientes, 46)
  assert.equal(res.venta, 4600)
  assert.deepEqual(res.partes.map(p => [p.nombre, p.lineas, p.cabeceras, p.compras, p.descartadas]), [
    ['Export 1', 6, 1, 5, 0], ['Export 2', 40, 0, 40, 0], ['Export 3', 3, 1, 1, 1]])
  assert.deepEqual(res.primerasDescartadas.map(d => [d.fila, d.archivo, d.motivo]), [[2, 'Export 3', 'titulo']])

  // Una última hoja con solo el pie de totales se leyó (dice que es de totales), no es «un resumen».
  const pie = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  pie.nuevoArchivo('Export 1')
  pie.agregarFila(CON_TEXTOS)
  pie.agregarFila(conTextos(0))
  pie.continuarEn('Export 2')
  pie.agregarFila(['Total', '', '', '', '', '', '1', '100', '10'])
  const conPie = pie.terminar()
  assert.deepEqual(conPie.partes.map(p => [p.nombre, p.sinLeer, p.lineas, p.compras, p.descartadas]), [
    ['Export 1', null, 2, 1, 0], ['Export 2', null, 1, 0, 1]])
  assert.deepEqual(conPie.primerasDescartadas.map(d => [d.fila, d.archivo, d.motivo]), [[1, 'Export 2', 'filaDeTotales']])
})

prueba('en el XML de Excel 2003 también: la segunda hoja, sin los nombres, se lee entera', () => {
  const fila = (c: string[]) => `<Row>${c.map(v => `<Cell><Data ss:Type="${/^\d+$/.test(v) ? 'Number' : 'String'}">${v}</Data></Cell>`).join('')}</Row>`
  const xml = '<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
    + `<Worksheet ss:Name="Uno"><Table>${fila(CON_TEXTOS)}${fila(conTextos(0))}</Table></Worksheet>`
    + `<Worksheet ss:Name="Dos"><Table>${[1, 2, 3].map(k => fila(conTextos(k))).join('')}</Table></Worksheet></Workbook>`
  const r = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  new LectorDeTabla(r).agregar(xml)
  const res = r.terminar()
  assert.equal(res.filasArchivo, 4)
  assert.equal(res.venta, 400)
})

prueba('las filas del Excel van en celdas: la fecha de Excel es fecha y un «;» de un texto no corta nada', () => {
  const r = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  r.nuevoArchivo('Export 1')
  r.agregarFila(['Reporte de compras VIP — noviembre']) // un título arriba de los nombres
  r.agregarFila(['id_cliente', 'id_ticket', 'Fecha', 'Sucursal', 'Canal', 'Categoría', 'Unidades', 'Venta neta s/IVA', 'Margen neto s/IVA'])
  r.agregarFila(['101', '1', '46334', 'Carrasco', 'Salón', 'Pan; dulce', '1', '100', '30'])
  r.agregarFila(['101', '1', '46334.5', 'Carrasco', 'Salón', 'Almacén', '2', '50', '10'])
  const res = r.terminar()
  assert.deepEqual(res.meses, ['2026-11'])
  assert.equal(res.filasArchivo, 2)
  assert.deepEqual(res.filas[0].slice(0, 7), [101, '2026-11', 150, 40, 3, 1, 1])
  assert.ok(res.dimensiones.some(d => d.dimension === 'categoria' && d.valor === 'Pan; dulce'))
  // Lo que se leyó, para poder cambiarlo: la columna y su primer dato.
  assert.deepEqual(res.lectura?.columnas[5], { nombre: 'Categoría', clave: 'categoria', ejemplo: 'Pan; dulce' })
})

prueba('una hoja de instrucciones antes de los datos se saltea; si ninguna trae los nombres, se pregunta', () => {
  const r = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  r.nuevoArchivo('Instrucciones')
  r.agregarFila(['Cómo leer este archivo'])
  r.agregarFila(['Una fila por línea de ticket'])
  r.continuarEn('Datos')
  r.agregarFila(['Nro. de cliente', 'Nº Ticket', 'Fecha de compra', 'Local', 'Canal de venta', 'Rubro', 'Cantidad', 'Importe s/IVA', 'Ganancia'])
  r.agregarFila(['7', '1', '08/11/2026', 'Pocitos', 'Ecommerce', 'Lácteos', '2', '64,21', '10'])
  const res = r.terminar()
  assert.equal(res.clientes, 1)
  assert.equal(res.venta, 64)
  assert.equal(r.leyoAlgunaCabecera, true)

  // Una hoja de resumen (una tabla dinámica) antes o después de los datos no hace preguntar nada, no
  // cuenta como compras y se dice que no se leyó (y por qué: ver confirmar.ts).
  const conResumen = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  conResumen.nuevoArchivo('Resumen')
  conResumen.agregarFila(['Sucursal', 'Venta'])
  conResumen.agregarFila(['Pocitos', '64'])
  conResumen.continuarEn('Datos')
  conResumen.agregarFila(['id_cliente', 'id_ticket', 'Fecha', 'Sucursal', 'Canal', 'Categoría', 'Unidades', 'Venta neta s/IVA', 'Margen neto s/IVA'])
  conResumen.agregarFila(['7', '1', '2026-11-08', 'Pocitos', 'Salón', 'Lácteos', '2', '64', '10'])
  conResumen.continuarEn('Por sucursal')
  conResumen.agregarFila(['Total de noviembre'])
  conResumen.agregarFila(['Sucursal', 'Venta'])
  const conR = conResumen.terminar()
  assert.equal(conR.filasArchivo, 1)
  assert.equal(conR.descartadas, 0)
  assert.equal(conR.venta, 64)
  assert.deepEqual(conR.sinLeer, ['Resumen', 'Por sucursal'])
  assert.deepEqual(conR.partes.map(p => [p.nombre, p.sinLeer, p.lineas]), [
    ['Resumen', 'sinCabecera', 2], ['Datos', null, 2], ['Por sucursal', 'sinCompras', 2]])

  // Una hoja larga sin los nombres se deja de leer (xlsx.ts sigue con la próxima) y se dice cuál fue.
  const larga = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  larga.nuevoArchivo('Notas')
  assert.throws(() => { for (let k = 0; k < 250; k++) larga.agregarFila([`nota ${k}`, 'texto']) },
    (e: unknown) => e instanceof HayQueElegirColumnas && e.buscando)
  larga.continuarEn('Datos')
  larga.agregarFila(['id_cliente', 'id_ticket', 'Fecha', 'Sucursal', 'Canal', 'Categoría', 'Unidades', 'Venta neta s/IVA', 'Margen neto s/IVA'])
  larga.agregarFila(['7', '1', '2026-11-08', 'Pocitos', 'Salón', 'Lácteos', '2', '64', '10'])
  assert.deepEqual(larga.terminar().sinLeer, ['Notas'])

  const sinNada = new Resumidor(new Date('2026-12-15T12:00:00Z'))
  sinNada.nuevoArchivo('Hoja1')
  for (let k = 0; k < 3; k++) sinNada.agregarFila(['x', 'y', 'z'])
  assert.throws(() => sinNada.terminar(), (e: unknown) => e instanceof HayQueElegirColumnas && e.pedido.sinCabecera)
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
  // La fila vacía del final de la segunda hoja se cuenta como de esa hoja (la 2 de «Export 2») y dice
  // que está vacía (no que le falta el cliente).
  assert.equal(res.descartadas, 1)
  assert.deepEqual(res.primerasDescartadas.map(d => [d.motivo, d.fila, d.archivo]), [['filaVacia', 2, 'Export 2']])
})

// El «.xls» que exporta un sistema web: una página con una tabla (y un título en otra tabla arriba).
const PAGINA = '<html><head><meta charset="utf-8"><style>td{mso-number-format:"\\@"}</style></head><body>'
  + '<table><tr><td colspan="3"><b>Compras VIP</b> &ndash; noviembre</td></tr></table>'
  + '<table border="1"><thead><tr><th>Nro. Cliente</th><th>N&ordm; Ticket</th><th>Fecha</th><th>Sucursal</th><th>Canal</th>'
  + '<th>Categor&iacute;a</th><th>Cantidad</th><th>Importe s/IVA</th><th>Margen</th></tr></thead><tbody>'
  + '<tr><td>101</td><td>1</td><td>08/11/2026</td><td>Carrasco</td><td>Sal&oacute;n</td><td>Panader&iacute;a</td><td>1</td><td>1.234,50</td><td>300</td></tr>\n'
  + '<tr class="par"><td>102</td><td>2</td><td>09/11/2026</td><td>Pocitos</td><td>Ecommerce</td><td>L&aacute;cteos &amp;<br>quesos</td><td>2</td><td>100</td><td>10</td></tr>'
  + '<tr><th>Nro. Cliente</th><th>N&ordm; Ticket</th><th>Fecha</th><th>Sucursal</th><th>Canal</th><th>Categor&iacute;a</th><th>Cantidad</th><th>Importe s/IVA</th><th>Margen</th></tr>'
  + '<tr><td>103</td><td>3</td><td>10/11/2026</td><td>Pocitos</td><td>Smart</td><td>Bebidas</td><td>1</td><td>50</td><td>5</td></tr>'
  + '</tbody></table></body></html>'

prueba('una página con una tabla (el «.xls» de los sistemas web) se lee como una hoja, cortada en cualquier lado', () => {
  assert.equal(textoDeCelda(' <b>L&aacute;cteos</b> &amp;<br/>quesos&nbsp;'), 'Lácteos & quesos')
  for (const largo of [1, 7, 50, PAGINA.length]) {
    const r = new Resumidor(new Date('2026-12-15T12:00:00Z'))
    const tabla = new LectorDeTabla(r)
    for (let k = 0; k < PAGINA.length; k += largo) tabla.agregar(PAGINA.slice(k, k + largo))
    const res = r.terminar()
    assert.equal(res.filasArchivo, 3, `de a ${largo}`)
    assert.equal(res.descartadas, 0) // los nombres repetidos en el medio no son una compra
    assert.equal(res.venta, 1385)
    const valores = (dim: string) => res.dimensiones.filter(d => d.dimension === dim).map(d => d.valor).sort()
    assert.deepEqual(valores('categoria'), ['Bebidas', 'Lácteos & quesos', 'Panadería'])
    assert.deepEqual(valores('canal'), ['E-commerce', 'Smart', 'Tienda Inglesa'])
  }
})

prueba('el XML de Excel 2003: cada hoja sigue a la anterior y una celda puede saltar columnas', () => {
  const xml = '<?xml version="1.0"?><Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
    + '<Worksheet ss:Name="Compras"><Table>'
    + '<Row><Cell><Data ss:Type="String">id_cliente</Data></Cell><Cell><Data ss:Type="String">Fecha</Data></Cell><Cell><Data ss:Type="String">Venta neta s/IVA</Data></Cell></Row>'
    + '<Row><Cell><Data ss:Type="Number">101</Data></Cell><Cell ss:Index="3"><Data ss:Type="Number">50</Data></Cell></Row>'
    + '<Row><Cell><Data ss:Type="Number">101</Data></Cell><Cell><Data ss:Type="DateTime">2026-11-08T00:00:00.000</Data></Cell><Cell><Data ss:Type="Number">60</Data></Cell></Row>'
    + '</Table></Worksheet><Worksheet ss:Name="M&#225;s"><Table>'
    + '<Row><Cell><Data ss:Type="Number">102</Data></Cell><Cell><Data ss:Type="DateTime">2026-11-09T10:30:00.000</Data></Cell><Cell><Data ss:Type="Number">70</Data></Cell></Row>'
    + '<Row/></Table></Worksheet></Workbook>'
  const r = new Resumidor(new Date('2026-12-15T12:00:00Z'), { mapa: { id_cliente: 'id_cliente', fecha: 'fecha', venta_neta_sin_iva: 'venta_neta_sin_iva' } })
  const tabla = new LectorDeTabla(r)
  for (let k = 0; k < xml.length; k += 11) tabla.agregar(xml.slice(k, k + 11))
  const res = r.terminar()
  assert.equal(res.filasArchivo, 3)
  assert.equal(res.venta, 130)
  assert.deepEqual(res.primerasDescartadas, [{ fila: 2, archivo: 'Compras', motivo: 'sinFecha', dato: '' }])
})

console.log(`Excel de Clientes VIP: ${pasaron} pruebas en verde`)
