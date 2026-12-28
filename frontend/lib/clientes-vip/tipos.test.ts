// Pruebas de cómo se muestran los números en Clientes VIP: npm run test:clientes-vip
import assert from 'node:assert/strict'
import { categoriasQueDejo, delMes, ejeDePlata, entranTodosLosMeses, mesDelEje, mesesHasta, type FilaDimension, type KpiMes } from './tipos'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

// Las rayas que arma recharts para cada caso (0 y cuatro pasos redondos hasta pasar el más alto).
const rayas = (paso: number) => [0, 1, 2, 3, 4].map(k => k * paso)

// H-087 (26/11/2026): con ventas de miles, las cinco rayas del eje decían «0 M».
prueba('con ventas de miles el eje va en pesos, no «0 M»', () => {
  const eje = ejeDePlata(11_600)
  assert.deepEqual(rayas(3_000).map(eje), ['0', '3.000', '6.000', '9.000', '12.000'])
})

prueba('con ventas de millones sigue en millones', () => {
  const eje = ejeDePlata(280_400_000)
  assert.deepEqual(rayas(70_000_000).map(eje), ['0 M', '70 M', '140 M', '210 M', '280 M'])
})

prueba('entre 1 y 10 millones las rayas no se repiten (antes decían 1 M dos veces)', () => {
  const eje = ejeDePlata(2_500_000)
  assert.deepEqual(rayas(650_000).map(eje), ['0 M', '0,65 M', '1,3 M', '1,95 M', '2,6 M'])
})

prueba('todas las rayas en la misma unidad, aunque la de arriba llegue al millón', () => {
  const eje = ejeDePlata(980_000)
  assert.deepEqual(rayas(250_000).map(eje), ['0', '250.000', '500.000', '750.000', '1.000.000'])
})

// Pedido #7 (15/12/2026): ver los números de un mes (enero) en vez del último.
const kpi = (mes: string) => ({ mes, venta: 1, margen: 0, clientes: 1, tickets: 1, unidades: 1, venta_ecommerce: 0,
  venta_smart: 0, venta_marca_propia: 0, ticket_promedio: 1, frecuencia: 1 }) as KpiMes

prueba('los indicadores de un mes terminan en ese mes (y siguen el anterior y el del año anterior)', () => {
  const meses = ['2025-01', '2025-12', '2026-01', '2026-02', '2026-11'].map(kpi)
  assert.deepEqual(mesesHasta(meses, '2026-01').map(m => m.mes), ['2025-01', '2025-12', '2026-01'])
  assert.equal(mesesHasta(meses, null).length, 5)
  assert.equal(mesesHasta(meses, '2020-01').length, 5)   // un mes de antes de todo: no queda vacío
})

prueba('lo de un mes por categoría: solo lo que vendió ese mes, de mayor a menor', () => {
  const fila = (valor: string, venta_mes: number) => ({ valor, venta_mes, clientes_mes: 1, venta_3m: 9, venta_3m_antes: 9,
    margen_3m: null, contra_3m_antes: null, contra_anio_anterior: null }) as FilaDimension
  assert.deepEqual(delMes([fila('Almacén', 10), fila('Bebidas', 0), fila('Carnes', 30)]).map(f => f.valor), ['Carnes', 'Almacén'])
})

prueba('cada mes con su nombre abajo de la barra: el año solo en enero y en el primero', () => {
  const meses = ['2024-12', '2025-01', '2025-02', '2025-10', '2025-11', '2026-01']
  assert.deepEqual(meses.map((m, i) => mesDelEje(m, i)), ['dic 24', 'ene 25', 'feb', 'oct', 'nov', 'ene 26'])
})

prueba('en la notebook entran los 25 meses; en el celular, no (van los que entren)', () => {
  assert.equal(entranTodosLosMeses(1100, 25), true)
  assert.equal(entranTodosLosMeses(340, 25), false)
  assert.equal(entranTodosLosMeses(0, 25), false)       // antes de medir, lo de siempre
})

prueba('lo que dejó de comprar un cliente: estaba en los 9 meses de antes y no en los últimos 3', () => {
  const m = (mes: string, ...cats: [string, number][]) => ({ mes, categorias: cats.map(([nombre, venta]) => ({ nombre, venta })) })
  const meses = [
    m('2025-10', ['VIEJA', 999]),                         // fuera de los 12 meses: no cuenta
    m('2025-12', ['ALMACEN', 300], ['TEXTIL', 500]),
    m('2026-03', ['ALMACEN', 300], ['ELECTRO', 900], ['TEXTIL', 100]),
    m('2026-08', ['ALMACEN', 300], ['PERFUMERIA', 200]),
    m('2026-09', ['ALMACEN', 300]),
    m('2026-11', ['ALMACEN', 300], ['FRESCOS', 50]),
  ]
  // Hasta noviembre 2026: los últimos 3 son sep, oct y nov; antes, dic 2025 a ago 2026 (cruza el año).
  assert.deepEqual(categoriasQueDejo(meses, '2026-11'), [
    { nombre: 'ELECTRO', ventaAntes: 900, ultimoMes: '2026-03' },
    { nombre: 'TEXTIL', ventaAntes: 600, ultimoMes: '2026-03' },
    { nombre: 'PERFUMERIA', ventaAntes: 200, ultimoMes: '2026-08' },
  ])
  // Lo que sigue comprando (ALMACEN) y lo nuevo (FRESCOS) no va; con tope, las que más pesaban.
  assert.deepEqual(categoriasQueDejo(meses, '2026-11', 1).map((x) => x.nombre), ['ELECTRO'])
  // Sin meses, o todo reciente: nada.
  assert.deepEqual(categoriasQueDejo([], '2026-11'), [])
  assert.deepEqual(categoriasQueDejo([m('2026-11', ['ALMACEN', 1])], '2026-11'), [])
  // Enero: los últimos 3 cruzan el año para atrás (nov, dic y ene).
  assert.deepEqual(categoriasQueDejo([m('2025-11', ['A', 1]), m('2025-10', ['B', 1])], '2026-01').map((x) => x.nombre), ['B'])
})

console.log(`formatos de Clientes VIP: ${pasaron} pruebas en verde`)
