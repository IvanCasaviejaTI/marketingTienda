// Pruebas del informe de gestión de Clientes VIP (Emilia y Carolina, 20/12/2026): npm run test:clientes-vip
// Todos los números son inventados.
import assert from 'node:assert/strict'
import {
  ausentesEnPalabras, bandaPlegada, barrasDivergentes, cierreDelAnio, claveDelInforme, comoNosFue, conEsperada, dondeCambio, ejeRedondo,
  errorPromedio, fechaCorta, fechasDelEvento, firmaDeAvisos, fraseComoNosFue, fraseDeEventos, fraseQueLoExplica, informeAMostrar,
  lasQueMasMovieron, lecturaDelRiesgo, margenPct, medicionEnPalabras, noSeFiltra, parteDeLaVariacion, periodoDePrueba, plataConSigno, porcentaje,
  puntos, queHacemos, queLoExplica, resumenDelGrupo, seccionDelInforme, serieAnual, titular, variacionDelMes,
  canalesDelInforme, type Aporte, type Eventos, type Gestion, type Reparto,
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
    // 122 + 80 en los grupos, pero 150 clientes distintos: 52 dejaron las dos.
    valentina: { mes: '2026-11', clientes: 10_000, con_probabilidad: 10_000, riesgo_alto: { clientes: 2_368, venta_3m: 136_500_000 },
                 potencial: { clientes: 6_000, mensual: 28_000_000 }, proxima: [], dejaron: { clientes: 150, sin_clasificar: 3 } },
    aciertos: [], recuperar: { clientes: 2_000, venta: 30_000_000 }, sucursal_principal: [],
    calidad: { ultima_carga: null, avisos: [], cobertura: [] },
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

prueba('¿Qué podemos hacer? cuenta clientes distintos y dice por dónde empezar (bloqueante del 21/12/2026)', () => {
  // Los grupos suman 122 + 80 = 202, pero el que dejó dos categorías es un cliente: son 150.
  assert.equal(queHacemos(gestion()),
    'Hay 2.368 clientes con alto riesgo de abandono ($ 136,5 M por trimestre en juego), 1.839 que vienen menos que hace un año y 150 que dejaron alguna categoría. Empezar por el cliente con más venta expuesta.')
  const sin = gestion({ grupos: [{ clave: 'riesgo', nombre: '', regla: '', accion: '', clientes: null, venta_en_juego: null, falta: 'x' }], expuestos: [] })
  sin.valentina = { ...sin.valentina, dejaron: { clientes: 0, sin_clasificar: 0 } }
  assert.equal(queHacemos(sin), 'Cuando Valentina publique su análisis de cada cliente, acá van los grupos para accionar.')
})

prueba('en un mes que no es el último, ¿Qué podemos hacer? dice de cuándo es cada grupo', () => {
  const g = gestion({ mes: '2026-03', anterior: '2025-03' })
  assert.equal(queHacemos(g),
    'Hoy (análisis de Valentina de noviembre 2026) hay 2.368 clientes con alto riesgo de abandono ($ 136,5 M por trimestre en juego) y 150 que dejaron alguna categoría. En marzo 2026, 1.839 venían menos que un año antes. Empezar por el cliente con más venta expuesta.')
})

prueba('lo que más restó no es una categoría que no vino en el archivo (bloqueante del 21/12/2026)', () => {
  const g = gestion({
    categorias: [aporte('MASCOTAS', -11_100_000), aporte('FRUTAS Y VERDURAS', -1_300_000)],
    ausentes: { categoria: [{ valor: 'MASCOTAS', venta_antes: 11_100_000 }], sucursal: [] },
  })
  assert.match(queLoExplica(g), /Lo que más restó: la sucursal Sucursal 03 y la categoría FRUTAS Y VERDURAS\.$/)
  assert.equal(ausentesEnPalabras(g),
    'La categoría MASCOTAS ($ 11,1 M en noviembre 2025) no vino en el archivo de noviembre 2026: no se cuenta como venta perdida.')
  assert.equal(ausentesEnPalabras(gestion()), null)
})

prueba('una categoría que no vino en el archivo del año anterior se dice, y no como venta ganada (revisión final del 21/12/2026)', () => {
  const g = gestion({
    ausentes: { categoria: [
      { valor: 'FARMACIA', falta_en: '2025-11', venta_antes: null, venta: 2_000 },
      { valor: 'MASCOTAS', falta_en: '2026-11', venta_antes: 3_000, venta: null },
    ], sucursal: [] },
  })
  assert.equal(ausentesEnPalabras(g),
    'La categoría MASCOTAS ($ 3.000 en noviembre 2025) no vino en el archivo de noviembre 2026: no se cuenta como venta perdida. '
    + 'La categoría FARMACIA ($ 2.000 en noviembre 2026) no vino en el archivo de noviembre 2025: no se cuenta como venta ganada.')
  const dos = gestion({ ausentes: { categoria: [
    { valor: 'FARMACIA', falta_en: '2025-11', venta_antes: null, venta: 2_000 },
    { valor: 'BAZAR', falta_en: '2025-11', venta_antes: null, venta: 1_000 },
  ], sucursal: [] } })
  assert.equal(ausentesEnPalabras(dos),
    'Las categorías FARMACIA ($ 2.000 en noviembre 2026) y BAZAR ($ 1.000 en noviembre 2026) no vinieron en el archivo de noviembre 2025: no se cuentan como venta ganada.')
  // Un servidor de antes (sin `falta_en`): es la que no vino este mes.
  const vieja = gestion({ ausentes: { categoria: [{ valor: 'MASCOTAS', venta_antes: 3_000 }], sucursal: [] } })
  assert.equal(ausentesEnPalabras(vieja),
    'La categoría MASCOTAS ($ 3.000 en noviembre 2025) no vino en el archivo de noviembre 2026: no se cuenta como venta perdida.')
})

prueba('las sucursales que perdieron no «explican» más plata que toda la caída (revisión final del 21/12/2026)', () => {
  // Como vienen del servidor: de la que más restó a la que más sumó.
  const g = gestion({ sucursales: [aporte('Costa', -16_000), aporte('Centro', -1_700), aporte('Pocitos', 5_000)] })
  g.resumen.venta = { ahora: 34_300, antes: 47_000, diferencia: -12_700, variacion: -27 }
  assert.match(fraseComoNosFue(g), /\. Las 2 sucursales que perdieron vendieron \$ 17\.700 menos; la que ganó compensó \$ 5\.000\.$/)
  assert.doesNotMatch(fraseComoNosFue(g), /explican/)
  // Más de 5 que perdieron y dos que ganaron.
  const muchas = gestion({ sucursales: [
    aporte('S1', -9_000), aporte('S2', -8_000), aporte('S3', -7_000), aporte('S4', -6_000), aporte('S5', -5_000),
    aporte('S6', -1_000), aporte('S7', 4_000), aporte('S8', 26_000)] })
  muchas.resumen.venta = { ahora: 100_000, antes: 106_000, diferencia: -6_000, variacion: -5.7 }
  assert.match(fraseComoNosFue(muchas), /Las 5 sucursales que más perdieron vendieron \$ 35\.000 menos; las que ganaron compensaron \$ 30\.000\.$/)
  // Si sube: lo mismo para el otro lado.
  const sube = gestion({ sucursales: [aporte('C', -5_000), aporte('B', 4_000), aporte('A', 8_000)] })
  sube.resumen.venta = { ahora: 107_000, antes: 100_000, diferencia: 7_000, variacion: 7 }
  assert.match(fraseComoNosFue(sube), /Las 2 sucursales que ganaron vendieron \$ 12\.000 más; la que perdió restó \$ 5\.000\.$/)
  // Las que más ganaron son las de abajo de la lista, no las primeras que ganaron.
  const pocas = gestion({ sucursales: [aporte('C', -500), ...Array.from({ length: 6 }, (_, k) => aporte(`S${k}`, 1_000 * (k + 1)))] })
  pocas.resumen.venta = { ahora: 120_500, antes: 100_000, diferencia: 20_500, variacion: 20.5 }
  assert.match(fraseComoNosFue(pocas), /Las 5 sucursales que más ganaron explican \$ 20\.000 de la suba\.$/)
})

prueba('el informe de un mes no queda bajo el título de otro, ni un 404 deja la pantalla girando (revisión final del 21/12/2026)', () => {
  const nov = gestion()
  const ultimo = claveDelInforme(null, 0)
  const ok = { clave: ultimo, g: nov }
  assert.deepEqual(informeAMostrar(ultimo, ok, null, '2026-11'), { g: nov, alDia: true, error: null })
  // Sin el tablero (falló o tarda), el informe que ya llegó se muestra igual.
  assert.deepEqual(informeAMostrar(ultimo, ok, null, undefined), { g: nov, alDia: true, error: null })
  // Mientras llega octubre, el de noviembre queda a la vista, pero no al día (más tenue y sin la banda de calidad).
  const octubre = claveDelInforme('2026-10', 0)
  assert.deepEqual(informeAMostrar(octubre, ok, null, '2026-11'), { g: nov, alDia: false, error: null })
  // Si octubre falla, no queda noviembre bajo el título de octubre: solo el error (con «Reintentar»).
  const falla = { clave: octubre, texto: 'Falla de prueba (502)', sinDatos: false }
  assert.deepEqual(informeAMostrar(octubre, ok, falla, '2026-11'), { g: null, alDia: false, error: 'Falla de prueba (502)' })
  // Reintentar es otro pedido: el error de antes no queda.
  assert.equal(informeAMostrar(claveDelInforme('2026-10', 1), ok, falla, '2026-11').error, null)
  // Un 404 sin mes es «no hay datos» solo si el tablero lo confirma. Si el tablero tiene datos (por ejemplo, la API de
  // antes, sin /gestion, mientras se publica), es un error; si el tablero todavía no llegó, se espera.
  const nada = { clave: ultimo, texto: 'Not Found', sinDatos: true }
  assert.deepEqual(informeAMostrar(ultimo, null, nada, null), { g: null, alDia: false, error: null })
  assert.deepEqual(informeAMostrar(ultimo, null, nada, '2026-11'), { g: null, alDia: false, error: 'No se pudo armar el informe del mes.' })
  assert.deepEqual(informeAMostrar(ultimo, null, nada, undefined), { g: null, alDia: false, error: null })
})

prueba('con el filtro general, el informe de otro filtro queda tenue y el error es del filtro de ahora (etapa 3)', () => {
  const nov = gestion()
  const todos = claveDelInforme(null, 0)
  assert.equal(todos, claveDelInforme(null, 0, ''))
  const ecommerce = claveDelInforme(null, 0, 'canal=ecommerce;quintil=5')
  assert.notEqual(ecommerce, todos)
  const ok = { clave: todos, g: nov }
  // Mientras llega el del grupo, el de todos queda a la vista pero no al día (más tenue).
  assert.deepEqual(informeAMostrar(ecommerce, ok, null, '2026-11'), { g: nov, alDia: false, error: null })
  // Sin perfil del mes (409), solo el motivo: no el informe de todos bajo el filtro.
  const sinPerfil = { clave: ecommerce, texto: 'El filtro de noviembre 2026 se está armando (unos minutos).', sinDatos: false }
  assert.deepEqual(informeAMostrar(ecommerce, ok, sinPerfil, '2026-11'),
    { g: null, alDia: false, error: 'El filtro de noviembre 2026 se está armando (unos minutos).' })
  // Sacar el filtro vuelve al de todos, al día.
  assert.deepEqual(informeAMostrar(todos, ok, sinPerfil, '2026-11'), { g: nov, alDia: true, error: null })
})

prueba('con el filtro, las frases no nombran sucursales ni categorías que no se filtran (etapa 3)', () => {
  const sinFiltro = gestion()
  assert.equal(noSeFiltra(sinFiltro, 'sucursales'), null)
  const g = gestion({ no_se_puede: { sucursales: 'No se puede filtrar: la venta por sucursal del mes viene en totales, sin cliente.' } })
  assert.equal(noSeFiltra(g, 'sucursales'), 'No se puede filtrar: la venta por sucursal del mes viene en totales, sin cliente.')
  // La sucursal que más restó es de todos los VIP: no va; la categoría (del grupo), sí.
  assert.match(queLoExplica(g), /Lo que más restó: la categoría ALMACEN\.$/)
  assert.doesNotMatch(queLoExplica(g), /sucursal/)
  assert.doesNotMatch(fraseComoNosFue(g), /sucursal/)
  assert.match(fraseComoNosFue(sinFiltro), /sucursales que más perdieron/)
  // Si tampoco se filtran las categorías (la sucursal con otro corte), no nombra ninguna.
  const ninguna = gestion({ no_se_puede: { sucursales: 'x', categorias: 'y' } })
  assert.doesNotMatch(queLoExplica(ninguna), /Lo que más restó/)
})

prueba('los títulos van con el signo de la variación', () => {
  assert.equal(dondeCambio(-5), '¿Dónde se perdió la venta?')
  assert.equal(dondeCambio(5), '¿Dónde se ganó la venta?')
  assert.equal(dondeCambio(0), '¿Dónde cambió la venta?')
  const sube = gestion({ sucursales: [aporte('Sucursal 01', 3_000_000), aporte('Sucursal 02', -1_000_000)] })
  sube.resumen.venta = { ahora: 210_000_000, antes: 200_000_000, diferencia: 10_000_000, variacion: 5 }
  assert.match(fraseComoNosFue(sube), /La sucursal que más ganó explica \$ 3 M de la suba\.$/)
})

prueba('el margen en puntos sale de los pesos, no de dos porcentajes redondeados', () => {
  // 24,96% → 25,04%: +0,08 puntos, que se muestra +0,1 (y no 25,0 − 25,0 = 0,0).
  const g = gestion()
  g.resumen.margen = { ahora: 25_040, antes: 24_960, variacion: 0.3, pct: 25, pct_antes: 25, puntos: 0.1 }
  assert.match(comoNosFue(g), /El margen fue 25,0% de la venta \(\+0,1 puntos\)\.$/)
  assert.equal(margenPct({ venta: 100_000, margen: 25_040 }), 25.04)
})

prueba('la ficha de un «Perdido» no dice que va a seguir comprando', () => {
  assert.equal(lecturaDelRiesgo('Perdido', 100, 0.05),
    'No compra hace 3 meses o más (está «Perdido», puntaje 100 de 100), pero el modelo de Valentina le da 5% de probabilidad de abandono: puede que vuelva, conviene contactarlo.')
  assert.match(lecturaDelRiesgo('Perdido', 92, 0.8), /lo más probable es que no vuelva sin una acción\.$/)
  assert.doesNotMatch(lecturaDelRiesgo('Perdido', 92, 0.2), /siga comprando/)
})

prueba('el cierre del año: lo vendido más lo esperado, contra el año anterior', () => {
  const serie = Array.from({ length: 23 }, (_, k) => ({
    mes: `${2025 + Math.floor(k / 12)}-${String((k % 12) + 1).padStart(2, '0')}`, venta: k < 12 ? 100 : 90,
  }))
  // Con datos hasta noviembre 2026: 11 × 90 vendidos más diciembre esperado (90, entre 85 y 95), contra 12 × 100.
  const c = cierreDelAnio(serie, { mes: '2026-12', venta: 90, desde: 85, hasta: 95 }, '2026-11')
  assert.deepEqual(c && [c.anio, c.vendido, c.total, c.total_desde, c.total_hasta, c.anterior, c.con_tendencia],
                   [2026, 990, 1_080, 1_075, 1_085, 1_200, []])
  assert.equal(Math.round(c!.variacion! * 10) / 10, -10)
  // Con datos hasta setiembre: octubre es la predicción y noviembre y diciembre van con la tendencia del año (−10%).
  const c2 = cierreDelAnio(serie.slice(0, 21), { mes: '2026-10', venta: 90 }, '2026-09')
  assert.deepEqual(c2 && [c2.vendido, c2.esperado, c2.con_tendencia], [810, 270, ['2026-11', '2026-12']])
  // El año ya cerró, o la predicción no es del mes que sigue: no hay cierre.
  assert.equal(cierreDelAnio(serie, { mes: '2027-01', venta: 90 }, '2026-12'), null)
  assert.equal(cierreDelAnio(serie, { mes: '2027-01', venta: 90 }, '2026-11'), null)
})

prueba('las dos medidas del error de la predicción dicen de qué período son', () => {
  const a = (mes: string, error: number) => ({ mes, predicho: 1, real: 1, error, dentro_del_rango: null })
  assert.equal(periodoDePrueba([a('2026-09', 1), a('2026-10', -5.7), a('2026-11', -2.1)]), 'septiembre a noviembre 2026 (3 meses)')
  assert.equal(periodoDePrueba([a('2025-12', 1), a('2026-01', 2)]), 'diciembre 2025 a enero 2026 (2 meses)')
  assert.equal(periodoDePrueba([]), null)
})

prueba('el eje del margen tiene rayas en números redondos', () => {
  assert.deepEqual(ejeRedondo([20.6, 22.0, 21.1]), { dominio: [20, 23], rayas: [20, 20.5, 21, 21.5, 22, 22.5, 23] })
  assert.deepEqual(ejeRedondo([15, 30])?.rayas, [10, 15, 20, 25, 30, 35])
  assert.equal(ejeRedondo([]), null)
})

prueba('un febrero bisiesto se compara por día también en la tabla del gráfico', () => {
  const v = variacionDelMes('2025-02', 673_976, 592_915)
  assert.equal(v.porDia, true)
  assert.equal(Math.round(v.variacion! * 10) / 10, 17.7)  // lo mismo que la tarjeta (sin el ajuste daría 13,7%)
  const comun = variacionDelMes('2026-11', 110, 100)
  assert.equal(comun.porDia, false)
  assert.equal(Math.round(comun.variacion! * 10) / 10, 10)
})

prueba('el aporte también como parte de la variación total (lo que pide la especificación)', () => {
  assert.equal(parteDeLaVariacion(-16_000, -11_000, 38_000), 'Es el 145% de la caída total')
  assert.equal(parteDeLaVariacion(5_000, -11_000, 38_000), 'Compensó el 45% de la caída total')
  assert.equal(parteDeLaVariacion(2_000, 4_000, 100_000), 'Es el 50% de la suba total')
  assert.equal(parteDeLaVariacion(100, 10, 100_000), null)  // una variación total casi cero: la cuenta explota
})

prueba('un solo gráfico de la venta por mes, con la esperada punteada y su rango', () => {
  const s = conEsperada(serieAnual(gestion().serie, '2026-11', (m) => m.venta), { mes: '2026-12', venta: 222_000_000, desde: 211_000_000, hasta: 233_000_000 }, '2026-11')
  assert.equal(s[10].esperada, 209_600_000)            // arranca en el último mes cargado…
  assert.equal(s[11].esperada, 222_000_000)            // …y llega a la esperada
  assert.deepEqual(s[11].rango, [11_000_000, 11_000_000])
  assert.equal(s[9].esperada, undefined)
  // Si la esperada es del año que viene, no va en este gráfico.
  const enero = conEsperada(serieAnual(gestion().serie, '2026-11', (m) => m.venta), { mes: '2027-01', venta: 1 }, '2026-11')
  assert.ok(enero.every((p) => p.esperada === undefined))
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

prueba('la banda de calidad plegada se recuerda con la firma de sus avisos y se abre sola si cambian', () => {
  const avisos = [{ tipo: 'sucursal', texto: 'Este mes no vino la sucursal Centro.' }, { tipo: 'categoria', texto: 'Apareció FARMACIA.' }]
  const firma = firmaDeAvisos('2026-11', avisos)
  assert.equal(bandaPlegada(null, '2026-11', avisos), false)
  assert.equal(bandaPlegada(firma, '2026-11', avisos), true)
  // Otro mes, un aviso más, uno menos u otro texto: se vuelve a abrir.
  assert.equal(bandaPlegada(firma, '2026-12', avisos), false)
  assert.equal(bandaPlegada(firma, '2026-11', [...avisos, { tipo: 'carga', texto: 'Falta la farmacia.' }]), false)
  assert.equal(bandaPlegada(firma, '2026-11', avisos.slice(0, 1)), false)
  assert.equal(bandaPlegada(firma, '2026-11', [avisos[0], { tipo: 'categoria', texto: 'Apareció MASCOTAS.' }]), false)
  // Sin avisos, no hay nada que plegar.
  assert.equal(bandaPlegada(firmaDeAvisos('2026-11', []), '2026-11', []), false)
})

// --- Los eventos comerciales del Calendario (21/12/2026; acciones y ventas inventadas) ---

function eventos(cambios: Partial<Eventos> = {}): Eventos {
  return {
    mes: '2026-11', acciones: 3, dias_con_accion: 9, dias: 30,
    anterior: { mes: '2025-11', acciones: 2, dias_con_accion: 6, dias: 30 },
    grupos: [
      { clave: 'MEGA EVENTO', banda: 'MEGA EVENTO', acciones: 1, dias: 5, acciones_antes: 1, dias_antes: 6, eventos: [
        { nombre: 'Gran evento inventado', tramos: [['2026-11-10', '2026-11-14']], dias: 5, descuento: 'hasta 20% +10% CCC',
          categoria: null, medicion: null, sin_medir: null },
      ] },
      { clave: 'ACTIVIDADES TACTICAS', banda: 'ACTIVIDADES TACTICAS', acciones: 2, dias: 2, acciones_antes: 1, dias_antes: 1,
        eventos: [{ nombre: 'FyV 30%', tramos: [['2026-11-03', '2026-11-03'], ['2026-11-17', '2026-11-17']], dias: 2,
                    descuento: '30%', categoria: 'FRUTAS Y VERDURAS', medicion: null, sin_medir: null }] },
    ],
    venta_por_dia: null, regla: 'regla', regla_categoria: 'regla de la categoría',
    falta: 'Para medir si cada evento valió la pena falta la venta por día de noviembre 2026.',
    ...cambios,
  }
}

prueba('las fechas de cada acción del Calendario, en dd/mm', () => {
  assert.equal(fechaCorta('2026-11-04'), '04/11')
  assert.equal(fechasDelEvento([['2026-11-04', '2026-11-04']]), '04/11')
  assert.equal(fechasDelEvento([['2026-10-28', '2026-11-09']]), '28/10 al 09/11')
  assert.equal(fechasDelEvento([['2026-11-03', '2026-11-03'], ['2026-11-10', '2026-11-10'], ['2026-11-20', '2026-11-23']]),
    '03/11, 10/11 y 20/11 al 23/11')
})

prueba('la frase de los eventos: cuántas acciones y cuántos días, este mes y el del año anterior', () => {
  assert.equal(fraseDeEventos(eventos()),
    '3 acciones comerciales de Tienda Inglesa en el Calendario de noviembre 2026: 9 de sus 30 días tuvieron alguna. En noviembre 2025 fueron 2, en 6 de 30 días.')
  assert.equal(fraseDeEventos(eventos({ acciones: 1, dias_con_accion: 1, anterior: { mes: '2025-11', acciones: 0, dias_con_accion: 0, dias: 30 } })),
    '1 acción comercial de Tienda Inglesa en el Calendario de noviembre 2026: 1 de sus 30 días tuvieron alguna. En noviembre 2025 no tiene ninguna.')
  assert.match(fraseDeEventos(eventos({ acciones: 0, dias_con_accion: 0 })), /^El Calendario no tiene acciones comerciales de Tienda Inglesa en noviembre 2026\./)
  const [mega, tacticas] = eventos().grupos
  assert.equal(resumenDelGrupo(mega, '2025-11'), '1 acción · 5 días (noviembre 2025: 1)')
  assert.equal(resumenDelGrupo(tacticas, '2025-11'), '2 acciones · 2 días (noviembre 2025: 1)')
  assert.equal(resumenDelGrupo({ ...mega, acciones: 0, dias: 0, eventos: [] }, '2025-11'), 'ninguna (noviembre 2025: 1)')
})

prueba('lo que vendieron los VIP los días de una acción, contra lo esperado', () => {
  const venta = { de: 'venta' as const, dias: 5, dias_base: 20, venta_dia: 1_200_000, esperada_dia: 1_000_000,
                  diferencia: 1_000_000, variacion: 20 }
  assert.equal(medicionEnPalabras(venta, null), 'Venta VIP: $ 1,2 M por día contra $ 1 M esperados (+20,0%; +$ 1 M en 5 días).')
  const cat = { de: 'categoria' as const, dias: 2, dias_base: 24, venta_dia: 90_000, esperada_dia: 75_000, diferencia: 30_000,
                variacion: 20, peso: 9, peso_base: 7.5 }
  assert.equal(medicionEnPalabras(cat, 'FRUTAS Y VERDURAS'),
    'FRUTAS Y VERDURAS: $ 90.000 por día contra $ 75.000 esperados (+20,0%; +$ 30.000 en 2 días). Pesó 9,0% de la venta VIP esos días; los otros, 7,5%.')
})

prueba('con filtro, la frase principal nombra al grupo (copiada sola, no parece de todos)', () => {
  const g = gestion({ filtro: { clave: 'canal=ecommerce;quintil=5', texto: 'Ecommerce · Q5 (el 20% que más gasta)',
                                mes_del_perfil: '2026-11', clientes: 31, de: 600, sobre: '' } })
  assert.match(titular(g), /^En noviembre 2026 los clientes VIP del grupo Ecommerce · Q5 \(el 20% que más gasta\) \(31\) compraron /)
  assert.match(titular(gestion()), /^En noviembre 2026 los clientes VIP compraron /)
})

prueba('si el grupo no había comprado el año anterior, no dice que faltan los datos', () => {
  // Los «Nuevo»: el año anterior está cargado (hay_anterior), pero el grupo no compraba (venta 0, sin variación).
  const base = gestion()
  const g = gestion({
    filtro: { clave: 'estado=nuevo', texto: 'Nuevo', mes_del_perfil: '2026-11', clientes: 73, de: 600, sobre: '' },
    resumen: { ...base.resumen, venta: { ahora: 996_647, antes: 0, diferencia: 996_647, variacion: null },
               clientes: { ahora: 73, antes: 0, variacion: null } },
  })
  assert.equal(titular(g), 'En noviembre 2026 los clientes VIP del grupo Nuevo (73) compraron $ 996.647. En noviembre 2025 ' +
               'esos clientes no habían comprado: no hay variación para comparar.')
  assert.match(comoNosFue(g), /En noviembre 2025 no habían comprado: no hay variación\.$/)
  assert.ok(!/No hay datos|Falta el año anterior/.test(titular(g) + comoNosFue(g)))
  // Sin el año anterior cargado, sí: faltan los datos.
  const sin = gestion({ hay_anterior: false, resumen: { ...g.resumen } })
  assert.match(titular(sin), /No hay datos de noviembre 2025 para comparar\.$/)
  assert.match(comoNosFue(sin), /Falta el año anterior para comparar\.$/)
})

prueba('canal (pedido de Fidelidad, punto 1): solo Tienda Inglesa y E-commerce, con su parte entre los dos', () => {
  const fila = (valor: string, venta: number, venta_antes: number | null): Reparto => ({
    valor, venta, venta_antes, diferencia: null, variacion: null, peso: 1, peso_antes: 1, margen_pct: 35, margen_pct_antes: 34,
    clientes: 1, clientes_antes: 1,
  })
  // Como en la captura: «Sin clasificar» y Smart en $0 este año, con algo el año anterior.
  const canales = [fila('Smart', 0, 100), fila('E-commerce', 39.5, 18.3), fila('Sin clasificar', 0, 1100), fila('Tienda Inglesa', 243.9, 294.5)]
  const r = canalesDelInforme(canales)
  assert.deepEqual(r.map((c) => c.valor), ['Tienda Inglesa', 'E-commerce'])
  assert.equal(Math.round(10 * (r[0].peso ?? 0)) / 10, 86.1)
  assert.equal(Math.round(10 * ((r[0].peso ?? 0) + (r[1].peso ?? 0))), 1000)
  assert.equal(Math.round(10 * ((r[0].peso_antes ?? 0) + (r[1].peso_antes ?? 0))), 1000)
  // El margen y lo demás, como vino.
  assert.equal(r[0].margen_pct, 35)
  // Con otra forma de escribirlo (sin guion, con mayúsculas) también.
  assert.deepEqual(canalesDelInforme([fila('ECOMMERCE', 10, null), fila('tienda inglesa', 30, null)]).map((c) => [c.valor, c.peso, c.peso_antes]),
    [['tienda inglesa', 75, null], ['ECOMMERCE', 25, null]])
  // Sin ninguno de los dos, nada; sin venta, sin parte.
  assert.deepEqual(canalesDelInforme([fila('Smart', 5, 5)]), [])
  assert.equal(canalesDelInforme([fila('Tienda Inglesa', 0, 0)])[0].peso, null)
})

console.log(`gestion: ${pasaron} pruebas OK`)
