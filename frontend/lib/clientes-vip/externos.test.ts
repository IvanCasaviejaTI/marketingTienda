// Pruebas de la lectura de los archivos de costos y de billetera de Clientes VIP (etapa 5): npm run test:clientes-vip.
// Con datos inventados.
import assert from 'node:assert/strict'
import { campoDe, LectorExterno, leerTextoExterno, mesExterno, tandas } from './externos'
import { ArchivoInvalido } from './resumen'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

const HOY = new Date('2026-12-22T12:00:00Z')

prueba('reconoce las columnas por su nombre, sin mayúsculas ni tildes', () => {
  assert.equal(campoDe('Código artículo', 'costos'), 'sku')
  assert.equal(campoDe('Costo unitario s/IVA', 'costos'), 'costo_unitario')
  assert.equal(campoDe('Costo', 'costos'), 'costo_total')
  assert.equal(campoDe('Período', 'costos'), 'mes')
  assert.equal(campoDe('Nro. de cliente', 'billetera_cliente'), 'id_cliente')
  assert.equal(campoDe('Gasto mensual', 'billetera_cliente'), 'gasto_mensual')
  assert.equal(campoDe('Nro. de cliente', 'costos'), null)            // no es de este tipo
  assert.equal(campoDe('Costo de envío', 'costos'), null)              // con duda, no se toma
})

prueba('los meses como vengan', () => {
  assert.equal(mesExterno('2026-11'), '2026-11')
  assert.equal(mesExterno('11/2026'), '2026-11')
  assert.equal(mesExterno('15/11/2026'), '2026-11')
  assert.equal(mesExterno('2026-11-30'), '2026-11')
  assert.equal(mesExterno('13/2026'), null)
  assert.equal(mesExterno('noviembre'), null)
})

prueba('costos con costo unitario, separados por punto y coma y con coma decimal', () => {
  const r = leerTextoExterno(
    'Código artículo;Mes;Costo unitario s/IVA\n' +
    '000123;2026-11;45,50\n' +
    '7730000000017;11/2026;12\n' +
    ';2026-11;3\n' +                 // sin sku
    '999;2027-01;3\n' +              // mes que no llegó
    '998;2026-11;-2\n',              // negativo
    'costos', HOY)
  assert.deepEqual(r.filas, [['000123', '2026-11', 45.5], ['7730000000017', '2026-11', 12]])
  assert.deepEqual(r.meses, ['2026-11'])
  assert.equal(r.leidas, 5)
  assert.equal(r.descartadas, 3)
  assert.deepEqual(r.motivos, { sinSku: 1, mesFuturo: 1, costoNegativo: 1 })
  assert.deepEqual(r.primeras[0], { fila: 4, motivo: 'sinSku', dato: '' })
  assert.deepEqual(r.columnas, { sku: 'Código artículo', mes: 'Mes', costo_unitario: 'Costo unitario s/IVA' })
})

prueba('un costo vacío no es costo 0: la fila no entra y se dice', () => {
  // Revisión: numero('') es 0 y esos artículos entraban con costo 0 (margen 100%).
  const r = leerTextoExterno('sku;mes;costo unitario\nA1;2026-11;10\nA2;2026-11;\nA3;2026-11;n/d\n', 'costos', HOY)
  assert.deepEqual(r.filas, [['A1', '2026-11', 10]])
  assert.deepEqual(r.motivos, { sinCosto: 2 })
  const t = leerTextoExterno('sku,fecha,costo total,unidades\nA1,2026-10-03,,8\nA2,2026-10-04,16,8\n', 'costos', HOY)
  assert.deepEqual(t.filas, [['A2', '2026-10', 2]])
  assert.deepEqual(t.motivos, { sinCosto: 1 })
})

prueba('costos con costo total y unidades: el unitario es total ÷ unidades', () => {
  const r = leerTextoExterno('sku,fecha,costo total,unidades\nA1,2026-10-03,100,8\nA2,2026-10-04,50,0\n', 'costos', HOY)
  assert.deepEqual(r.filas, [['A1', '2026-10', 12.5]])
  assert.deepEqual(r.motivos, { sinUnidades: 1 })
})

prueba('un archivo de costos sin las columnas dice qué falta', () => {
  assert.throws(() => leerTextoExterno('sku;precio\n1;2\n', 'costos', HOY), (e: unknown) =>
    e instanceof ArchivoInvalido && /revisá los nombres/.test((e as Error).message))
  const l = new LectorExterno('costos', HOY)
  for (let k = 0; k < 49; k++) l.agregarFila(['titulo', String(k)])
  assert.throws(() => l.agregarFila(['sku', 'nada']), (e: unknown) => e instanceof ArchivoInvalido && /faltan sku, mes, costo_unitario|faltan mes, costo_unitario/.test((e as Error).message))
})

prueba('la billetera por cliente, con y sin período', () => {
  const r = leerTextoExterno('Nro. de cliente\tGasto mensual\tPeríodo\n9100001\t12.500\t2026-11\n9100008\t8000\t\nabc\t100\t2026-11\n',
    'billetera_cliente', HOY)
  assert.deepEqual(r.filas, [[9100001, 12500, '2026-11'], [9100008, 8000, null]])
  assert.deepEqual(r.meses, ['2026-11'])
  assert.deepEqual(r.motivos, { clienteNoNumero: 1 })
})

prueba('la billetera por segmento', () => {
  const r = leerTextoExterno('dimension|valor|gasto mensual|clientes\nTodos||150000|30\nquintil|Q5|400000|6\nedad|40|1|1\n',
    'billetera_segmento', HOY)
  assert.deepEqual(r.filas, [['todos', 'Todos', 150000, 30, null], ['quintil', 'Q5', 400000, 6, null]])
  assert.deepEqual(r.motivos, { dimensionRara: 1 })
})

prueba('las filas de un Excel (en celdas) y el título arriba', () => {
  const l = new LectorExterno('billetera_cliente', HOY)
  l.agregarFila(['Encuesta de billetera 2026 (inventada)'], 1)
  l.agregarFila(['cliente', 'gasto total'], 3)
  l.agregarFila(['9100001', '1500.5'], 4)
  const r = l.terminar()
  assert.deepEqual(r.filas, [[9100001, 1501, null]])
  assert.equal(r.leidas, 1)
})

prueba('las tandas de 5.000', () => {
  const filas = Array.from({ length: 12_001 }, (_, k) => k)
  const t = tandas(filas)
  assert.deepEqual(t.map(x => x.length), [5000, 5000, 2001])
  assert.deepEqual(tandas([], 10), [])
})

console.log(`externos: ${pasaron} pruebas`)
