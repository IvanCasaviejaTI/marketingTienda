import { test } from 'node:test'
import assert from 'node:assert/strict'
import { MAX_BYTES_EXCEL, buscarProductos, precioDelProducto, problemaConElExcel } from './productos'

test('solo un .xlsx que no pese de más', () => {
  assert.equal(problemaConElExcel('Navidad.XLSX', 1000), null)
  assert.match(problemaConElExcel('Navidad.xls', 1000) ?? '', /guardalo como \.xlsx/)
  assert.match(problemaConElExcel('Navidad.xlsx', 0) ?? '', /vacío/)
  assert.match(problemaConElExcel('Navidad.xlsx', MAX_BYTES_EXCEL + 1) ?? '', /5 MB/)
})

test('el precio, con centavos solo si tiene', () => {
  assert.equal(precioDelProducto(199), '$ 199')
  assert.equal(precioDelProducto(1299.5), '$ 1.299,50')
  assert.equal(precioDelProducto(null), '—')
})

test('buscar por SKU o por descripción, sin tildes', () => {
  const p = [{ sku: '10', descripcion: 'Turrón de maní', oferta: 1, regular: 2 }, { sku: '22', descripcion: 'Sidra', oferta: 1, regular: 2 }]
  assert.deepEqual(buscarProductos(p, 'turron').map(x => x.sku), ['10'])
  assert.deepEqual(buscarProductos(p, '22').map(x => x.sku), ['22'])
  assert.equal(buscarProductos(p, '  ').length, 2)
})
