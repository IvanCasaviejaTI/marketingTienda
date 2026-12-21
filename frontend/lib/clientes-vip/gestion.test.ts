// Pruebas del informe de gestión de Clientes VIP (Emilia y Carolina, 20/12/2026): npm run test:clientes-vip
// Todos los números son inventados.
import assert from 'node:assert/strict'
import {
  barrasDivergentes, comoNosFue, errorPromedio, fraseComoNosFue, fraseQueLoExplica, lasQueMasMovieron, lecturaDelRiesgo,
  margenPct, plataConSigno, porcentaje, puntos, queHacemos, queLoExplica, seccionDelInforme, serieAnual, titular,
  type Aporte, type Gestion,
} from './gestion'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

const aporte = (valor: string, diferencia: number | null): Aporte =>
  ({ valor, venta: 0, venta_antes: 0, diferencia, variacion: null, puntos: null, clientes: 0 })

function gestion(cambios: Partial<Gestion> = {}): Gestion {
  return {
    mes: '2026-11', ultimo_mes: '2026-11', primer_mes: '2025-01', anterior: '2025-11', hay_anterior: true,
    dias: { mes: 30, anterior: 30 }, por_dia: false,
    serie: [
      { mes: '2025-10', venta: 220_000_000, margen: 50_000_000, clientes: 9_600, tickets: 50_000 },
      { mes: '2025-11', venta: 229_700_000, margen: 52_000_000, clientes: 9_665, tickets: 53_600 },
      { mes: '2026-10', venta: 205_000_000, margen: 45_000_000, clientes: 9_500, tickets: 45_000 },
      { mes: '2026-11', venta: 209_600_000, margen: 46_100_000, clientes: 9_474, tickets: 44_800 },
    ],
    resumen: {
      venta: { ahora: 209_600_000, antes: 229_700_000, diferencia: -20_100_000, variacion: -8.8 },
      margen: { ahora: 46_100_000, antes: 52_000_000, variacion: -11.3, pct: 22, pct_antes: 22.6 },
      clientes: { ahora: 9_474, antes: 9_665, variacion: -2 },
      acumulado: {
        desde: '2026-01', hasta: '2026-11', meses: 11, meses_comparados: 11, venta: 2_300_000_000, margen: 500_000_000,
        venta_comparable: 2_300_000_000, venta_antes: 2_376_000_000, margen_comparable: 500_000_000, margen_antes: 530_000_000,
        variacion: -3.2, variacion_margen: -5.7, por_dia: false,
      },
    },
    descomposicion: {
      venta: 209_600_000, venta_antes: 229_700_000, total: -20_100_000, variacion: -8.8,
      factores: [
        { factor: 'clientes', ahora: 9_474, antes: 9_665, variacion: -2, efecto: -4_400_000, puntos: -1.9 },
        { factor: 'compras_por_cliente', ahora: 4.73, antes: 5.55, variacion: -14.7, efecto: -34_900_000, puntos: -15.2 },
        { factor: 'gasto_por_compra', ahora: 4_674, antes: 4_283, variacion: 9.1, efecto: 19_200_000, puntos: 8.3 },
      ],
    },
    sucursales: [aporte('Sucursal 03', -6_000_000), aporte('Sucursal 07', -2_000_000), aporte('Sucursal 01', 500_000)],
    categorias: [aporte('ALMACEN', -9_000_000), aporte('BEBIDAS', 1_000_000)],
    segmentos: [],
    grupos: [
      { clave: 'riesgo', nombre: 'Alto riesgo de abandono', regla: '', accion: '', clientes: 2_368, venta_en_juego: 136_500_000, falta: null },
      { clave: 'frecuencia', nombre: 'Bajaron la frecuencia', regla: '', accion: '', clientes: 1_839, venta_en_juego: 39_200_000, falta: null },
      { clave: 'dejaron:ALMACEN', nombre: 'Dejaron ALMACEN', regla: '', accion: '', clientes: 122, venta_en_juego: 718_000, falta: null },
      { clave: 'dejaron:BEBIDAS', nombre: 'Dejaron BEBIDAS', regla: '', accion: '', clientes: 80, venta_en_juego: 500_000, falta: null },
    ],
    expuestos: [{ id_cliente: 500_123, segmento: 'Bajando', riesgo: 40, riesgo_abandono: 0.6, venta_trimestral: 90_000, venta_expuesta: 54_000, accion: null }],
    valentina: { mes: '2026-11', clientes: 10_000, con_probabilidad: 10_000, riesgo_alto: { clientes: 2_368, venta_3m: 136_500_000 },
                 potencial: { clientes: 6_000, mensual: 28_000_000 }, proxima: [] },
    aciertos: [], recuperar: { clientes: 2_000, venta: 30_000_000 }, sucursal_principal: [],
    calidad: { ultima_carga: null, cargas_cortadas: 0, avisos: [], cobertura: [] },
    definiciones: { segmentos: [], riesgo: '', riesgo_alto: 0.3, menos_dias_por_mes: 2, meses_frecuencia: 3, salto_puntos: 5 },
    ...cambios,
  }
}

prueba('los números con signo usan el menos de verdad y la coma decimal', () => {
  assert.equal(porcentaje(-8.8), '−8,8%')
  assert.equal(porcentaje(2.14), '+2,1%')
  assert.equal(porcentaje(0.04), '0,0%')
  assert.equal(porcentaje(null), '—')
  assert.equal(puntos(-0.6), '−0,6 puntos')
  assert.equal(puntos(1), '+1,0 punto')
  assert.equal(plataConSigno(-20_100_000), '−$ 20,1 M')
  assert.equal(plataConSigno(5_000), '+$ 5.000')
  assert.equal(plataConSigno(0), '$ 0')
})

prueba('el titular dice cuánto se vendió, contra qué y cómo va el año', () => {
  assert.equal(titular(gestion()),
    'En noviembre 2026 los clientes VIP compraron $ 209,6 M, 8,8% menos que en noviembre 2025; en el año van 3,2% abajo.')
})

prueba('el titular sin el año anterior no inventa la comparación', () => {
  const g = gestion()
  g.resumen.venta = { ahora: 209_600_000, antes: null, diferencia: null, variacion: null }
  g.resumen.acumulado.variacion = null
  assert.equal(titular(g), 'En noviembre 2026 los clientes VIP compraron $ 209,6 M. No hay datos de noviembre 2025 para comparar.')
})

prueba('si solo se pueden comparar algunos meses del año, lo dice', () => {
  const g = gestion()
  g.resumen.acumulado.meses_comparados = 3
  assert.match(titular(g), /en los 3 meses que se pueden comparar van 3,2% abajo\.$/)
})

prueba('¿Cómo nos fue? con la venta, los clientes y el margen', () => {
  assert.equal(comoNosFue(gestion()),
    'La venta bajó 8,8% (−$ 20,1 M) contra noviembre 2025 y compraron 9.474 clientes (−2,0%). El margen fue 22,0% de la venta (−0,6 puntos).')
})

prueba('¿Qué lo explica? nombra el efecto que más pesa, el que compensó y lo que más restó', () => {
  assert.equal(queLoExplica(gestion()),
    'Sobre todo, menos compras por cliente (−15,2 puntos); más gasto por compra compensó 8,3 puntos. Lo que más restó: la sucursal Sucursal 03 y la categoría ALMACEN.')
  assert.equal(queLoExplica(gestion({ descomposicion: null })), 'Para repartir la variación hace falta el mismo mes del año anterior.')
})

prueba('la frase de ¿Qué lo explica? da la variación de los tres factores', () => {
  assert.match(fraseQueLoExplica(gestion()),
    /^La venta es clientes activos × compras por cliente × gasto por compra\. Contra noviembre 2025: clientes activos −2,0%, compras por cliente −14,7%, gasto por compra \+9,1%\. Sobre todo/)
})

prueba('la frase de ¿Cómo nos fue? avisa cuando se compara por día', () => {
  const g = gestion({ por_dia: true, mes: '2025-02', anterior: '2024-02', dias: { mes: 28, anterior: 29 } })
  assert.match(fraseComoNosFue(g), /^Mismos clientes contra el mismo mes del año anterior, sin IVA, por día \(febrero tuvo 28 días y febrero 2024, 29\)\./)
  assert.match(fraseComoNosFue(gestion()), /Las 2 sucursales que más perdieron explican \$ 8 M de la caída\.$/)
})

prueba('¿Qué podemos hacer? suma los grupos y dice por dónde empezar', () => {
  assert.equal(queHacemos(gestion()),
    'Hay 2.368 clientes con alto riesgo de abandono ($ 136,5 M por trimestre en juego), 1.839 que vienen menos que hace un año, 202 que dejaron alguna categoría. Empezar por el cliente con más venta expuesta.')
  const sin = gestion({ grupos: [{ clave: 'riesgo', nombre: '', regla: '', accion: '', clientes: null, venta_en_juego: null, falta: 'x' }], expuestos: [] })
  assert.equal(queHacemos(sin), 'Cuando Valentina publique su análisis de cada cliente, acá van los grupos para accionar.')
})

prueba('las secciones del informe de Valentina se encuentran sin mirar emojis ni tildes', () => {
  const md = [
    '### 📊 Cómo cerró noviembre', '- bajó la venta', '',
    '### ✅ Qué haría', '1. Llamar a los 50 de más riesgo.', '2. Cupón de perfumería.', '',
    '### 📌 Lo que no sé todavía', '- La venta total de la tienda.',
  ].join('\n')
  assert.equal(seccionDelInforme(md, 'Qué haría'), '1. Llamar a los 50 de más riesgo.\n2. Cupón de perfumería.')
  assert.equal(seccionDelInforme(md, 'lo que no se todavia'), '- La venta total de la tienda.')
  assert.equal(seccionDelInforme(md, 'Lo principal'), null)
  assert.equal(seccionDelInforme(null, 'Qué haría'), null)
  // Un subtítulo adentro de la sección sigue siendo de ella; el próximo título del mismo nivel la corta.
  assert.equal(seccionDelInforme('## Qué haría\n### A\nuno\n## Otra\ndos', 'que haria'), '### A\nuno')
})

prueba('la ficha lee el estado, el puntaje y la probabilidad juntos (Carolina)', () => {
  // El caso que no se entendía: «En riesgo», 53/100 y 5% de probabilidad.
  assert.equal(lecturaDelRiesgo('En riesgo', 53, 0.05),
    'Compró menos (está «En riesgo», puntaje 53 de 100), pero el modelo de Valentina le da 5% de probabilidad de dejar: lo más probable es que siga comprando.')
  assert.match(lecturaDelRiesgo('Bajando', 40, 0.45), /45% de probabilidad de dejar: es de los que hay que cuidar\.$/)
  assert.match(lecturaDelRiesgo('Estable', 10, 0.35), /^Por ahora compra normal .* conviene mirarlo antes de que baje\.$/)
  assert.match(lecturaDelRiesgo('Creciendo', 0, 0.02), /sin señales de abandono\.$/)
  assert.match(lecturaDelRiesgo('En riesgo', 70, null), /todavía no le calculó la probabilidad de abandono\.$/)
  assert.equal(lecturaDelRiesgo(null, null, null), 'Sin datos para leer el riesgo.')
})

prueba('la serie del año pone este año y el anterior en los mismos 12 meses', () => {
  const s = serieAnual(gestion().serie, '2026-11', (m) => m.venta)
  assert.equal(s.length, 12)
  assert.deepEqual(s[10], { mes: '2026-11', nombre: 'nov', este: 209_600_000, anterior: 229_700_000 })
  assert.deepEqual(s[0], { mes: '2026-01', nombre: 'ene', este: null, anterior: null })
  assert.equal(margenPct({ venta: 200, margen: 45 }), 22.5)
  assert.equal(margenPct({ venta: 0, margen: 0 }), null)
})

prueba('las barras para los dos lados ponen el cero donde corresponde', () => {
  const mixto = barrasDivergentes([-300, 100])
  assert.equal(mixto.cero, 75)
  assert.deepEqual(mixto.barras, [{ inicio: 0, ancho: 75, negativa: true }, { inicio: 75, ancho: 25, negativa: false }])
  assert.equal(barrasDivergentes([-10, -5]).cero, 100)
  assert.equal(barrasDivergentes([10, 5]).cero, 0)
  assert.deepEqual(barrasDivergentes([0, 0]).barras, [{ inicio: 0, ancho: 0, negativa: false }, { inicio: 0, ancho: 0, negativa: false }])
})

prueba('las que más restaron y las que más sumaron, sin las que no cambiaron', () => {
  const filas = [aporte('A', -5), aporte('B', 0), aporte('C', 7), aporte('D', -9), aporte('E', null), aporte('F', 2)]
  const { restaron, sumaron } = lasQueMasMovieron(filas, 1)
  assert.deepEqual(restaron.map((f) => f.valor), ['D'])
  assert.deepEqual(sumaron.map((f) => f.valor), ['C'])
  assert.deepEqual(lasQueMasMovieron(filas).restaron.map((f) => f.valor), ['D', 'A'])
})

prueba('el error promedio de la predicción, sin el signo', () => {
  assert.equal(errorPromedio([]), null)
  assert.equal(errorPromedio([
    { mes: '2026-10', predicho: 1, real: 1, error: -5, dentro_del_rango: null },
    { mes: '2026-11', predicho: 1, real: 1, error: 10, dentro_del_rango: null },
  ]), 7.5)
})

console.log(`gestion: ${pasaron} pruebas OK`)
