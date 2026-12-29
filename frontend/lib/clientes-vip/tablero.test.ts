// Pruebas de la estética de tablero de Clientes VIP (28/12/2026, tercera vuelta): npm run test:clientes-vip
// Qué color lleva cada estado, cada nivel y cada tipo de grupo (uno solo en toda la sección, con buen contraste en claro
// y en oscuro), el chip de una variación, el minigráfico, los números de cada tarjeta del Resumen, el orden y la escala
// del gráfico de aporte, los indicadores de Clientes y la cobertura de lo que se carga aparte. Todos los números son
// inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import { SUPERFICIE, contraste } from './aspecto'
import { barrasDeCascada } from './explicacion'
import type { Gestion } from './gestion'
import {
  COLOR_DEL_MATIZ, MATICES, MATIZ_DEL_ESTADO, MATIZ_DEL_GRUPO, MATIZ_DE_LA_OFERTA, chipDeVariacion, coberturaDelDato, escalaDivergente,
  cuentaDeLaDescomposicion, filasDelAporte, frasesDelResumen, indicadoresDeClientes, indicadoresDeLosFactores, porqueDelFactor, lineaDelMinigrafico, matizDeLaProbabilidad, matizDelEstado,
  matizDelNivel, matizDelPuntaje, miniIndicadoresDelResumen, puntosCortos, serieDelAnio, textosDelAporte, tipoDeGrupo, variablesDelMatiz,
} from './tablero'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}
const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')

function gestion(cambios: Partial<Gestion> = {}): Gestion {
  return {
    mes: '2026-11', ultimo_mes: '2026-11', primer_mes: '2025-01', anterior: '2025-11', hay_anterior: true,
    dias: { mes: 30, anterior: 30 }, por_dia: false,
    serie: [
      { mes: '2025-11', venta: 200_000_000, margen: 60_000_000, clientes: 5_000, tickets: 45_000 },
      { mes: '2026-09', venta: 170_000_000, margen: 51_000_000, clientes: 4_700, tickets: 38_000 },
      { mes: '2026-11', venta: 180_000_000, margen: 54_900_000, clientes: 4_800, tickets: 39_600 },
      { mes: '2026-10', venta: 175_000_000, margen: 52_000_000, clientes: 4_750, tickets: 39_000 },
      { mes: '2026-12', venta: 190_000_000, margen: 57_000_000, clientes: 4_900, tickets: 41_000 },
    ],
    resumen: {
      venta: { ahora: 180_000_000, antes: 200_000_000, diferencia: -20_000_000, variacion: -10 },
      margen: { ahora: 54_900_000, antes: 60_000_000, variacion: -8.5, pct: 30.5, pct_antes: 30, puntos: 0.5 },
      clientes: { ahora: 4_800, antes: 5_000, variacion: -4 },
      acumulado: {
        desde: '2026-01', hasta: '2026-11', meses: 11, meses_comparados: 11, venta: 2_000_000_000, margen: 600_000_000,
        venta_comparable: 2_000_000_000, venta_antes: 2_100_000_000, margen_comparable: 600_000_000, margen_antes: 620_000_000,
        variacion: -4.8, variacion_margen: -3.2, por_dia: false,
      },
    },
    descomposicion: {
      venta: 180_000_000, venta_antes: 200_000_000, total: -20_000_000, variacion: -10,
      factores: [
        { factor: 'clientes', ahora: 4_800, antes: 5_000, variacion: -4, efecto: -7_800_000, puntos: -3.9 },
        { factor: 'compras_por_cliente', ahora: 8.25, antes: 9, variacion: -8.3, efecto: -16_500_000, puntos: -8.2 },
        { factor: 'gasto_por_compra', ahora: 4_545, antes: 4_444, variacion: 2.3, efecto: 4_300_000, puntos: 2.2 },
      ],
    },
    sucursales: [], categorias: [], segmentos: [],
    grupos: [
      { clave: 'riesgo', nombre: 'Alto riesgo de abandono', regla: '', accion: '', clientes: 420, venta_en_juego: 6_300_000, falta: null },
      { clave: 'frecuencia', nombre: 'Bajaron la frecuencia', regla: '', accion: '', clientes: 1_500, venta_en_juego: 40_000_000, falta: null },
      { clave: 'dejaron:ALMACEN', nombre: 'Dejaron ALMACEN', regla: '', accion: '', clientes: 45, venta_en_juego: 500_000, falta: null },
      { clave: 'descubrieron:BAZAR', nombre: 'Descubrieron BAZAR', regla: '', accion: '', clientes: 60, venta_en_juego: 300_000, falta: null },
    ],
    expuestos: [
      { id_cliente: 100_001, segmento: 'En riesgo', riesgo: 80, riesgo_abandono: 0.4, venta_trimestral: 500_000, venta_expuesta: 200_000, accion: null },
      { id_cliente: 100_002, segmento: 'En riesgo', riesgo: 60, riesgo_abandono: 0.2, venta_trimestral: 300_000, venta_expuesta: 60_000, accion: null },
    ],
    valentina: { mes: '2026-11', clientes: 6_000, con_probabilidad: 6_000, riesgo_alto: { clientes: 420, venta_3m: 6_300_000 },
                 potencial: { clientes: 3_000, mensual: 12_000_000 }, proxima: [], dejaron: { clientes: 900, sin_clasificar: 12 } },
    aciertos: [], recuperar: { clientes: 2_000, venta: 30_000_000 }, sucursal_principal: [],
    calidad: { ultima_carga: null, avisos: [], cobertura: [] },
    definiciones: { segmentos: [], riesgo: '', riesgo_alto: 0.3, menos_dias_por_mes: 2, meses_frecuencia: 3, salto_puntos: 5 },
    ...cambios,
  }
}

// ---------------------------------------------------------------------------
// Los colores
// ---------------------------------------------------------------------------

prueba('cada matiz tiene sus colores en claro y en oscuro, con buen contraste', () => {
  assert.deepEqual(Object.keys(COLOR_DEL_MATIZ).sort(), [...MATICES].sort())
  for (const m of MATICES) {
    for (const modo of ['claro', 'oscuro'] as const) {
      const c = COLOR_DEL_MATIZ[m][modo]
      // El texto del chip contra su fondo: como texto chico (4,5:1 o más).
      assert.ok(contraste(c.texto, c.fondo) >= 4.5, `${m} ${modo}: texto ${contraste(c.texto, c.fondo).toFixed(2)}`)
      // El texto con color sobre la tarjeta (el número de la venta en juego de un grupo): también.
      assert.ok(contraste(c.texto, SUPERFICIE[modo]) >= 4.5, `${m} ${modo}: texto sobre la tarjeta`)
      // La marca (el punto, la rayita, la barra) contra la tarjeta: 3:1 o más (WCAG 1.4.11).
      assert.ok(contraste(c.marca, SUPERFICIE[modo]) >= 3, `${m} ${modo}: marca ${contraste(c.marca, SUPERFICIE[modo]).toFixed(2)}`)
    }
    // Las ocho variables que lee globals.css ([data-vip-matiz]).
    assert.deepEqual(Object.keys(variablesDelMatiz(m)).sort(), ['--mb-c', '--mb-o', '--mf-c', '--mf-o', '--mm-c', '--mm-o', '--mt-c', '--mt-o'])
    assert.equal(variablesDelMatiz(m)['--mm-c'], COLOR_DEL_MATIZ[m].claro.marca)
    assert.equal(variablesDelMatiz(m)['--mt-o'], COLOR_DEL_MATIZ[m].oscuro.texto)
  }
  const css = leer('app/globals.css')
  assert.ok(css.includes('[data-vip-matiz] { --m-fondo: var(--mf-c); --m-texto: var(--mt-c); --m-borde: var(--mb-c); --m-marca: var(--mm-c); }'))
  assert.ok(css.includes('.dark [data-vip-matiz] { --m-fondo: var(--mf-o); --m-texto: var(--mt-o); --m-borde: var(--mb-o); --m-marca: var(--mm-o); }'))
})

prueba('el color de cada estado es uno solo, venga con su nombre o con su valor corto', () => {
  assert.deepEqual(MATIZ_DEL_ESTADO, { creciendo: 'verde', estable: 'gris', nuevo: 'azul', bajando: 'ambar', 'en riesgo': 'naranja', perdido: 'rojo' })
  assert.equal(matizDelEstado('Creciendo'), 'verde')
  assert.equal(matizDelEstado('En riesgo'), 'naranja')
  assert.equal(matizDelEstado('en_riesgo'), 'naranja')
  assert.equal(matizDelEstado('PERDIDO'), 'rojo')
  assert.equal(matizDelEstado('Otra cosa'), 'gris')
  assert.equal(matizDelEstado(null), 'gris')
  // Lo usan la lista, los indicadores de Clientes, las tarjetas de los más expuestos y el perfil.
  assert.ok(leer('components/clientes-vip/Tablero.tsx').includes('return <Chip m={matizDelEstado(estado)} titulo={titulo}>{texto ?? estado}</Chip>;'))
  assert.ok(leer('components/clientes-vip/ListaClientes.tsx').includes('<ChipDeEstado estado={c.segmento}'))
  assert.ok(leer('components/clientes-vip/Perfil.tsx').includes('matiz(matizDelEstado(v.valor))'))
})

prueba('los niveles, los tipos de oferta, los grupos y el riesgo: pocos colores, siempre con el mismo sentido', () => {
  // «La compraría igual»: Baja es donde la oferta más suma (verde); Alta, la compraría igual (gris).
  assert.equal(matizDelNivel('Baja'), 'verde')
  assert.equal(matizDelNivel('Media'), 'ambar')
  assert.equal(matizDelNivel('Alta'), 'gris')
  assert.equal(matizDelNivel(null), 'gris')
  // Los tipos de oferta son identidad: tres tonos distintos, y ninguno es un color de estado.
  const ofertas = Object.values(MATIZ_DE_LA_OFERTA)
  assert.equal(new Set(ofertas).size, 3)
  for (const m of ofertas) assert.ok(!['verde', 'ambar', 'naranja', 'rojo'].includes(m), m)
  // Los grupos para accionar, por su clave.
  assert.equal(tipoDeGrupo('riesgo'), 'riesgo')
  assert.equal(tipoDeGrupo('frecuencia'), 'frecuencia')
  assert.equal(tipoDeGrupo('dejaron:FRESCOS'), 'dejaron')
  assert.equal(tipoDeGrupo('descubrieron:TECNOLOGIA'), 'descubrieron')
  assert.equal(tipoDeGrupo('segmento'), 'otro')
  assert.deepEqual(MATIZ_DEL_GRUPO, { riesgo: 'rojo', frecuencia: 'ambar', dejaron: 'naranja', descubrieron: 'verde', otro: 'gris' })
  // La probabilidad de abandono contra el umbral del informe, y el puntaje de la plataforma.
  assert.equal(matizDeLaProbabilidad(0.38, 0.3), 'rojo')
  assert.equal(matizDeLaProbabilidad(0.3, 0.3), 'rojo')
  assert.equal(matizDeLaProbabilidad(0.26, 0.3), 'ambar')
  assert.equal(matizDeLaProbabilidad(0.1, 0.3), 'gris')
  assert.equal(matizDeLaProbabilidad(null), 'gris')
  assert.equal(matizDelPuntaje(100), 'rojo')
  assert.equal(matizDelPuntaje(70), 'rojo')
  assert.equal(matizDelPuntaje(40), 'ambar')
  assert.equal(matizDelPuntaje(39), 'gris')
})

prueba('el chip de una variación lleva flecha, signo y color: nunca solo el color', () => {
  assert.deepEqual(chipDeVariacion(-7.4), { flecha: '▼', texto: '−7,4%', matiz: 'rojo', sentido: 'baja' })
  assert.deepEqual(chipDeVariacion(3.52), { flecha: '▲', texto: '+3,5%', matiz: 'verde', sentido: 'sube' })
  assert.deepEqual(chipDeVariacion(-1.8, { puntos: true }), { flecha: '▼', texto: '−1,8 pts', matiz: 'rojo', sentido: 'baja' })
  // Lo que redondea a cero quedó igual: gris, sin signo.
  assert.deepEqual(chipDeVariacion(0.04), { flecha: '=', texto: '0,0%', matiz: 'gris', sentido: 'igual' })
  // Cuando lo que baja es lo bueno, el color se da vuelta (la flecha no).
  assert.equal(chipDeVariacion(-5, { alReves: true })?.matiz, 'verde')
  assert.equal(chipDeVariacion(-5, { alReves: true })?.flecha, '▼')
  assert.equal(chipDeVariacion(null), null)
  assert.equal(chipDeVariacion(Number.NaN), null)
  assert.equal(puntosCortos(-6.5), '−6,5 pts')
  assert.equal(puntosCortos(2.14), '+2,1 pts')
  assert.equal(puntosCortos(null), '—')
})

// ---------------------------------------------------------------------------
// El minigráfico
// ---------------------------------------------------------------------------

prueba('el minigráfico de un indicador: los meses del año hasta el del informe, en orden', () => {
  const g = gestion()
  // De la serie salen el año anterior y el mes que sigue al del informe; quedan los de 2026 hasta noviembre, ordenados.
  assert.deepEqual(serieDelAnio(g.serie, g.mes).map((m) => m.mes), ['2026-09', '2026-10', '2026-11'])
  assert.deepEqual(serieDelAnio(g.serie, '2025-11').map((m) => m.mes), ['2025-11'])
  // Con menos de dos puntos no hay línea.
  assert.equal(lineaDelMinigrafico([5]), null)
  assert.equal(lineaDelMinigrafico([]), null)
  const l = lineaDelMinigrafico([10, 30, 20], 96, 30, 3)!
  // Arranca a la izquierda y termina a la derecha, adentro de la caja; el más alto arriba y el más bajo abajo.
  assert.equal(l.trazo, 'M3,27 L48,3 L93,15')
  assert.deepEqual(l.ultimo, { x: 93, y: 15 })
  assert.ok(l.area.startsWith(l.trazo) && l.area.endsWith('L93,30 L3,30 Z'))
  // Todos iguales: una raya al medio (sin dividir por cero).
  assert.equal(lineaDelMinigrafico([7, 7, 7], 96, 30, 3)!.trazo, 'M3,15 L48,15 L93,15')
})

// ---------------------------------------------------------------------------
// El Resumen
// ---------------------------------------------------------------------------

prueba('los números chicos de cada pregunta salen de los mismos datos que su frase', () => {
  const x = miniIndicadoresDelResumen(gestion())
  assert.deepEqual(x.analisis, [
    { clave: 'venta', etiqueta: 'Venta', valor: '−10,0%', matiz: 'rojo' },
    { clave: 'clientes', etiqueta: 'Clientes', valor: '−4,0%', matiz: 'rojo' },
    // El margen subió medio punto: en verde.
    { clave: 'margen', etiqueta: 'Margen', valor: '30,5%', matiz: 'verde' },
  ])
  assert.deepEqual(x['que-lo-explica'].map((d) => [d.etiqueta, d.valor, d.matiz]), [
    ['Clientes', '−3,9 pts', 'rojo'], ['Compras por cliente', '−8,2 pts', 'rojo'], ['Gasto por compra', '+2,2 pts', 'verde'],
  ])
  // Los grupos: los de alto riesgo y los de la frecuencia, de su grupo; los que dejaron una categoría, clientes
  // distintos (los de Valentina), no la suma de los grupos.
  assert.deepEqual(x['que-hacer'].map((d) => [d.etiqueta, d.valor, d.matiz]), [
    ['Alto riesgo', '420', 'rojo'], ['Bajaron frecuencia', '1.500', 'ambar'], ['Dejaron categoría', '900', 'naranja'],
  ])
})

prueba('lo que no tiene dato no inventa un número chico', () => {
  const g = gestion({ descomposicion: null, grupos: [] })
  g.resumen.venta = { ahora: 180_000_000, antes: null, diferencia: null, variacion: null }
  g.resumen.clientes = { ahora: 4_800, antes: null, variacion: null }
  g.resumen.margen = { ...g.resumen.margen, pct: null }
  g.valentina = { ...g.valentina, dejaron: undefined }
  const x = miniIndicadoresDelResumen(g)
  // Sin el año anterior: la venta y los clientes del mes, en gris (no hay variación que pintar); sin margen, no va.
  assert.deepEqual(x.analisis.map((d) => [d.valor, d.matiz]), [['$ 180 M', 'gris'], ['4.800', 'gris']])
  assert.deepEqual(x['que-lo-explica'], [])
  assert.deepEqual(x['que-hacer'], [])
})

prueba('la frase de cada pregunta va acortada a lo esencial, y la entera queda', () => {
  const f = frasesDelResumen(gestion())
  assert.equal(f.analisis.corta, 'La venta bajó 10,0% (−$ 20 M) contra noviembre 2025.')
  // La entera es la de siempre (la de gestion.ts): dice también los clientes y el margen.
  assert.ok(f.analisis.entera.startsWith('La venta bajó 10,0% (−$ 20 M) contra noviembre 2025 y compraron 4.800 clientes'))
  assert.equal(f['que-lo-explica'].corta, f['que-lo-explica'].entera)
  assert.equal(f['que-hacer'].corta, 'En los de alto riesgo hay $ 6,3 M por trimestre en juego. Empezar por los 2 con más venta expuesta.')
  assert.ok(f['que-hacer'].entera.startsWith('Hay 420 clientes con alto riesgo de abandono'))
  // Un mes que no es el último: los grupos de Valentina son de hoy y la frase lo explica; va entera.
  const viejo = frasesDelResumen(gestion({ mes: '2026-10', ultimo_mes: '2026-11' }))
  assert.equal(viejo['que-hacer'].corta, viejo['que-hacer'].entera)
  // Sin el año anterior, la de ¿Cómo nos fue? también va entera (dice que falta).
  const g = gestion()
  g.resumen.venta = { ahora: 180_000_000, antes: null, diferencia: null, variacion: null }
  assert.equal(frasesDelResumen(g).analisis.corta, frasesDelResumen(g).analisis.entera)
})

// ---------------------------------------------------------------------------
// El gráfico de aporte
// ---------------------------------------------------------------------------

const barras = (total: number) => barrasDeCascada({
  inicio: { nombre: 'antes', valor: 1_000_000 }, fin: { nombre: 'ahora', valor: 1_000_000 + total },
  aportes: [
    { clave: 'c0', nombre: 'Almacén', aporte: -50_000, indice: 0, puntos: -5, parte: 250 },
    { clave: 'c1', nombre: 'Frescos', aporte: 25_000, indice: 1, puntos: 2.5, parte: -125 },
    { clave: 'c2', nombre: 'Bebidas', aporte: -4_000, indice: 2, puntos: -0.4, parte: 20 },
    { clave: 'c3', nombre: 'Bazar', aporte: 8_000, indice: 3, puntos: 0.8, parte: -40 },
    { clave: 'c4', nombre: 'Chica', aporte: -500, indice: 4, puntos: -0.05, parte: 2.5 },
  ],
  n: 4, aparte: { nombre: 'Vino en un solo archivo (1)', valor: 1_000 }, diferencia: { nombre: 'Diferencia con el total del mes', valor: 500 },
})

prueba('las filas del aporte: sin las puntas, ordenadas por aporte y con lo que no es una categoría al final', () => {
  const cayo = filasDelAporte(barras(-20_000), -20_000)
  // La venta cayó: de la que más restó a la que más sumó; después el resto, lo aparte y la diferencia.
  assert.deepEqual(cayo.map((f) => f.nombre), ['Almacén', 'Bebidas', 'Bazar', 'Frescos', 'Resto de las categorías (1)',
    'Vino en un solo archivo (1)', 'Diferencia con el total del mes'])
  assert.deepEqual(cayo.map((f) => f.tipo), ['aporte', 'aporte', 'aporte', 'aporte', 'resto', 'aparte', 'diferencia'])
  // Ninguna punta: el total y la venta de antes van como indicadores, arriba del gráfico.
  assert.ok(!cayo.some((f) => f.nombre === 'antes' || f.nombre === 'ahora'))
  // Lo que se puede abrir trae su índice; el resto y lo demás, no.
  assert.deepEqual(cayo.map((f) => f.indice), [0, 2, 3, 1, undefined, undefined, undefined])
  // La venta subió: primero la que más sumó.
  assert.deepEqual(filasDelAporte(barras(20_000), 20_000).slice(0, 4).map((f) => f.nombre), ['Frescos', 'Bazar', 'Bebidas', 'Almacén'])
  // Las filas suman lo mismo que la cascada (no se pierde nada al sacar las puntas).
  assert.equal(cayo.reduce((s, f) => s + f.valor, 0), -50_000 + 25_000 - 4_000 + 8_000 - 500 + 1_000 + 500)
})

prueba('la escala del aporte: un solo cero, las que restan a la izquierda y las que suman a la derecha', () => {
  const e = escalaDivergente([-50_000, 25_000, -4_000, 8_000])
  // El ancho se reparte entre lo que más resta (50.000) y lo que más suma (25.000): el cero, a dos tercios.
  assert.ok(Math.abs(e.cero - 200 / 3) < 1e-9)
  const resta = e.barra(-50_000)
  assert.ok(resta.negativa && Math.abs(resta.inicio) < 1e-9 && Math.abs(resta.ancho - e.cero) < 1e-9)
  const suma = e.barra(25_000)
  assert.ok(!suma.negativa && Math.abs(suma.inicio - e.cero) < 1e-9 && Math.abs(suma.inicio + suma.ancho - 100) < 1e-9)
  // Las negativas terminan en el cero y las positivas arrancan de él; el ancho es proporcional al valor.
  const chica = e.barra(-4_000)
  assert.ok(Math.abs(chica.inicio + chica.ancho - e.cero) < 1e-9)
  assert.ok(Math.abs(chica.ancho / resta.ancho - 4_000 / 50_000) < 1e-9)
  // Un valor que no es cero se ve (el mínimo), y el cero no dibuja nada.
  assert.equal(e.barra(-1).ancho, 0.6)
  assert.equal(e.barra(0).ancho, 0)
  // Uno más grande que la escala llega hasta el borde, no se sale.
  const pasada = e.barra(90_000)
  assert.ok(Math.abs(pasada.inicio + pasada.ancho - 100) < 1e-9)
  // Si todas restan, el cero queda a la derecha; si todas suman, a la izquierda; sin valores, nada.
  assert.equal(escalaDivergente([-5, -1]).cero, 100)
  assert.equal(escalaDivergente([5, 1]).cero, 0)
  assert.equal(escalaDivergente([]).barra(10).ancho, 0)
})

prueba('el valor principal va en una línea y el secundario, chico, al lado', () => {
  assert.deepEqual(textosDelAporte({ valor: -12_500_000, puntos: -3.21, parte: 40.5 }, -20_000_000),
    { principal: '−$ 12,5 M', secundario: '−3,21 pts · 40,5% de la caída' })
  assert.deepEqual(textosDelAporte({ valor: 1_100_000, puntos: 0.31, parte: -3.5 }, -20_000_000),
    { principal: '+$ 1,1 M', secundario: '+0,31 pts · −3,5% de la caída' })
  assert.equal(textosDelAporte({ valor: 1_100_000, puntos: 0.31, parte: 30 }, 5_000_000).secundario, '+0,31 pts · 30,0% de la suba')
  // El resto y la diferencia no tienen puntos ni parte: solo el valor.
  assert.deepEqual(textosDelAporte({ valor: -900_000 }, -20_000_000), { principal: '−$ 900.000', secundario: null })
  // La parte no se muestra si la variación es casi cero (viene null).
  assert.equal(textosDelAporte({ valor: -1_000, puntos: -0.1, parte: null }, -10).secundario, '−0,10 pts')
})

prueba('el gráfico de aporte se dibuja con esas filas y esa escala, y las categorías se abren con animación', () => {
  const exp = leer('components/clientes-vip/Explicacion.tsx')
  assert.ok(exp.includes('filasDelAporte(cascadaPorCategoria(inf, comp), variacion)') && exp.includes('return escalaDivergente(valores);'))
  // Las subcategorías van en el mismo eje (entran en la misma escala) y se abren adentro de su categoría.
  assert.ok(exp.includes('valores.push(...filasDelAporte(subs, f.valor).map((x) => x.valor));'))
  assert.ok(exp.includes('<Animado abierto={abierta} id={id}>') && exp.includes('aria-expanded={abierta} aria-controls={controla}'))
  // Sin la barra gris del total: el total y las dos ventas son indicadores.
  assert.ok(exp.includes('<Indicador compacto etiqueta={t("clientesVip.tablero.aporte.total")} valor={plataConSigno(variacion)}'))
  assert.ok(!exp.includes('function Cascada(') && !exp.includes('function Migas('))
  // El selector y lo que se podía abrir siguen.
  assert.ok(exp.includes('<ElegirContra inf={inf} contra={elegida} onCambio={v.elegirContra} />') && exp.includes('<Rotulos textos={["Mismos clientes"]} />'))
  assert.ok(exp.includes('ruta={{ cat, sub: f.indice }}') && exp.includes('ruta={{ cat, todaLaCategoria: true }}'))
})

prueba('los tres factores de la descomposición, como indicadores', () => {
  const f = indicadoresDeLosFactores(gestion().descomposicion!.factores)
  assert.deepEqual(f.map((x) => [x.nombre, x.efecto, x.puntos, x.ahora, x.antes, x.variacion, x.matiz]), [
    ['Clientes activos', '−$ 7,8 M', '−3,9 pts', '4.800', '5.000', '−4,0%', 'rojo'],
    ['Compras por cliente', '−$ 16,5 M', '−8,2 pts', '8,25', '9,00', '−8,3%', 'rojo'],
    ['Gasto por compra', '+$ 4,3 M', '+2,2 pts', '$ 4.545', '$ 4.444', '+2,3%', 'verde'],
  ])
  // Los tres efectos suman la variación total.
  assert.equal(f.reduce((s, x) => s + x.valor, 0), -20_000_000)
  // Cada uno dice su porqué en palabras, según para qué lado movió la venta (Ivan, 29/12/2026).
  assert.deepEqual(f.map((x) => x.porque), ['Por menos clientes', 'Porque vinieron menos veces', 'Porque gastaron más por compra'])
  assert.equal(porqueDelFactor('clientes', 1), 'Por más clientes')
  assert.equal(porqueDelFactor('compras_por_cliente', 0), 'Vinieron las mismas veces')
  // Y la cuenta muestra que suman la caída.
  assert.equal(cuentaDeLaDescomposicion(-20_000_000, f.map((x) => x.valor)), '−$ 7,8 M − $ 16,5 M + $ 4,3 M = −$ 20 M')
})

// ---------------------------------------------------------------------------
// Clientes
// ---------------------------------------------------------------------------

prueba('los indicadores de Clientes salen del perfil y del informe que ya están en pantalla', () => {
  const perfil = { clientes: 6_000, estado: { valores: [
    { valor: 'Perdido', clientes: 150, pct: 2.5 }, { valor: 'Creciendo', clientes: 2_100, pct: 35 }, { valor: 'En riesgo', clientes: 600, pct: 10 },
    { valor: 'Estable', clientes: 1_800, pct: 30 }, { valor: 'Nuevo', clientes: 0, pct: 0 }, { valor: 'Bajando', clientes: 1_350, pct: 22.5 },
  ] } }
  const x = indicadoresDeClientes({ perfil, g: gestion() })
  assert.equal(x.total, 6_000)
  // En el orden del ciclo, con su color, y sin los que no tienen a nadie.
  assert.deepEqual(x.estados.map((e) => [e.estado, e.clientes, e.matiz]), [
    ['Creciendo', 2_100, 'verde'], ['Estable', 1_800, 'gris'], ['Bajando', 1_350, 'ambar'], ['En riesgo', 600, 'naranja'], ['Perdido', 150, 'rojo'],
  ])
  // La venta expuesta es la suma de los más expuestos que trae el informe.
  assert.deepEqual(x.expuesta, { total: 200_000 + 60_000, clientes: 2 })
  assert.deepEqual(x.riesgoAlto, { clientes: 420, venta3m: 6_300_000 })
})

prueba('con el filtro, los de alto riesgo son los del grupo; sin el análisis de Valentina, no hay número', () => {
  const conFiltro = gestion({ predicciones: { analisis: '2026-11', de: 31, con_analisis: 30, probabilidad_promedio: 0.2, alto_riesgo: 4, umbral_alto: 0.3,
    venta_esperada: null, venta_esperada_motivo: null, proximas: [], es_estimacion: true } })
  assert.deepEqual(indicadoresDeClientes({ perfil: null, g: conFiltro }).riesgoAlto, { clientes: 4, venta3m: null })
  const sin = gestion()
  sin.valentina = { ...sin.valentina, con_probabilidad: 0 }
  assert.equal(indicadoresDeClientes({ perfil: null, g: sin }).riesgoAlto, null)
  // Sin perfil ni informe: nada inventado.
  assert.deepEqual(indicadoresDeClientes({ perfil: null, g: null }), { total: null, estados: [], expuesta: null, riesgoAlto: null })
  // El estado con «Acá va» (todavía no está): sin estados.
  assert.deepEqual(indicadoresDeClientes({ perfil: { clientes: 5, estado: { aca_va: 'falta' } }, g: null }).estados, [])
  // Tocar un estado filtra la lista: es el filtro general de siempre.
  const numeros = leer('components/clientes-vip/NumerosDeClientes.tsx')
  assert.ok(numeros.includes('onClick={clave ? () => setFiltro({ ...filtro, estado: activo ? null : clave }) : undefined}'))
  assert.ok(leer('components/clientes-vip/Tablero.tsx').includes('aria-pressed={activo}'))
})

// ---------------------------------------------------------------------------
// Datos
// ---------------------------------------------------------------------------

prueba('el sexo y la fecha de nacimiento se cargan aparte: se dice cuántos lo tienen y de dónde sale', () => {
  const persona = { sexo: { con_dato: 5_940, de: 6_000 }, edad: { con_dato: 5_880, de: 6_000 } }
  // Lo que trae el archivo, como siempre.
  assert.deepEqual(coberturaDelDato({ campo: 'Sucursal donde más compró', con_dato: 4_800, total: 4_800 }, persona),
    { tipo: 'numero', conDato: 4_800, total: 4_800, pct: 100, aparte: false })
  // El sexo y la fecha de nacimiento: del perfil (la carga de sexo y edad).
  assert.deepEqual(coberturaDelDato({ campo: 'Sexo', con_dato: null, total: 4_800 }, persona),
    { tipo: 'numero', conDato: 5_940, total: 6_000, pct: 99, aparte: true })
  assert.deepEqual(coberturaDelDato({ campo: 'Fecha de nacimiento', con_dato: null, total: 4_800 }, persona),
    { tipo: 'numero', conDato: 5_880, total: 6_000, pct: 98, aparte: true })
  // Sin esa carga (o con el filtro, que no es el archivo entero): se carga aparte, no «no viene en el archivo».
  assert.deepEqual(coberturaDelDato({ campo: 'Sexo', con_dato: null, total: 4_800 }, null), { tipo: 'aparte' })
  assert.deepEqual(coberturaDelDato({ campo: 'Sexo', con_dato: null, total: 4_800 }, { sexo: null, edad: null }), { tipo: 'aparte' })
  // Lo demás que no viene: la nota del servidor o «no viene en el archivo».
  assert.deepEqual(coberturaDelDato({ campo: 'Promoción en cada línea del ticket', con_dato: null, total: 4_800 }, persona), { tipo: 'no_viene' })
  assert.deepEqual(coberturaDelDato({ campo: 'Canal', con_dato: null, total: 4_800, nota: 'viene desde enero' }, persona), { tipo: 'nota', texto: 'viene desde enero' })
  assert.equal(coberturaDelDato({ campo: 'X', con_dato: 0, total: 0 }).tipo, 'numero')
  const gestionTsx = leer('components/clientes-vip/Gestion.tsx')
  assert.ok(gestionTsx.includes('const x = coberturaDelDato(c, persona);') && gestionTsx.includes('const pp = !hay ? perfil?.datos?.perfil : null;'))
})

// ---------------------------------------------------------------------------
// La pantalla
// ---------------------------------------------------------------------------

prueba('lo que se abre y se cierra lo hace con animación, y sin ella si se pidió menos movimiento', () => {
  const css = leer('app/globals.css')
  assert.ok(css.includes('transition: grid-template-rows 200ms ease, opacity 200ms ease;'))
  assert.ok(css.includes('.vip-plegado[data-abierto="true"] { grid-template-rows: 1fr; opacity: 1; }'))
  // Cerrado no recibe el foco ni lo lee el lector de pantalla.
  assert.ok(css.includes('visibility: hidden;'))
  assert.ok(/@media \(prefers-reduced-motion: reduce\) \{\s*\.vip-plegado, \.vip-plegado > \.vip-plegado-adentro \{ transition: none; \}/.test(css))
  const tablero = leer('components/clientes-vip/Tablero.tsx')
  assert.ok(tablero.includes('className={`vip-plegado ${className}`} data-abierto={abierto}'))
  // La flecha gira (y no, si se pidió menos movimiento) y el botón dice si está abierto.
  assert.ok(tablero.includes('aria-expanded={abierto} aria-controls={controla}') && tablero.includes('motion-reduce:transition-none ${abierto ? "rotate-180" : ""}'))
  // El desplegable de cada herramienta, el filtro, «Ver los N» y el detalle de la banda de calidad lo usan.
  const gestionTsx = leer('components/clientes-vip/Gestion.tsx')
  for (const x of ['<Animado abierto={abierto} id={panel}>', '<Animado abierto={todos} id={`${id}-resto`}>', '<Animado abierto={ver} id="vip-avisos-de-calidad">', '<Animado abierto={verTabla} id={idTabla}>']) {
    assert.ok(gestionTsx.includes(x), x)
  }
  assert.ok(leer('components/clientes-vip/FiltroGeneral.tsx').includes('<Animado abierto={abierto} id={`${id}-campos`}>'))
  assert.ok(leer('components/clientes-vip/Perfil.tsx').includes('<Animado abierto={todas} id={idResto}>'))
  assert.ok(leer('components/clientes-vip/Oportunidades.tsx').includes('<Animado abierto={todasLasCategorias} id="ofertas-mas-categorias">'))
})

prueba('las secciones se distinguen: el fondo gris, cada bloque en su tarjeta y el encabezado con su color', () => {
  const css = leer('app/globals.css')
  // El fondo del área de trabajo de Clientes VIP y el encabezado de las tablas.
  assert.ok(css.includes('main:has([data-vip-marco]) { background-color: rgb(241 245 249);'))
  assert.ok(css.includes('[data-vip-marco] table > thead > tr > th {'))
  const marco = leer('components/clientes-vip/MarcoVip.tsx')
  assert.ok(marco.includes('<div data-vip-marco {...tono(actual ?? "resumen")}'))
  // La tarjeta: blanca, con borde y sombra (la misma en CAJA y en TARJETA).
  const piezas = leer('components/clientes-vip/Piezas.tsx')
  const tablero = leer('components/clientes-vip/Tablero.tsx')
  for (const x of [piezas, tablero]) assert.ok(x.includes('border border-slate-300/90') && x.includes('shadow-card') && x.includes('bg-white'))
  // El encabezado de una sección lleva la rayita del color de la familia de la herramienta.
  assert.ok(tablero.includes('bg-[color:var(--vip-acento,#64748b)]') && piezas.includes('bg-[color:var(--vip-acento,#94a3b8)]'))
  // Cada grupo para accionar es su tarjeta (ya no una fila de una tabla), con el acento de su tipo.
  const gestionTsx = leer('components/clientes-vip/Gestion.tsx')
  assert.ok(gestionTsx.includes('const m = MATIZ_DEL_GRUPO[tipo];') && gestionTsx.includes('<article {...matiz(m)} aria-label={gr.nombre}'))
  assert.ok(!gestionTsx.includes('function FilasDeGrupos('))
  assert.ok(gestionTsx.includes('{fijos.map((gr) => <TarjetaDeGrupo key={gr.clave} gr={gr} {...acciones} />)}'))
  // Oportunidades por categoría y los más expuestos de Clientes: en grillas de tarjetas (3, 2 y 1 por renglón).
  const op = leer('components/clientes-vip/Oportunidades.tsx')
  assert.ok(op.includes('const GRILLA_DE_CATEGORIAS = "grid gap-3 sm:grid-cols-2 lg:grid-cols-3";') && op.includes('function TarjetaDeCategoria('))
  assert.ok(!op.includes('function FilaDeCategoria('))
  assert.ok(gestionTsx.includes('export function TarjetasDeExpuestos('))
})

prueba('los textos nuevos del tablero están en los tres idiomas, con las mismas claves', () => {
  const claves = (o: unknown, pre = ''): string[] => (o && typeof o === 'object'
    ? Object.entries(o as Record<string, unknown>).flatMap(([k, v]) => claves(v, pre ? `${pre}.${k}` : k)) : [pre])
  const de = (idioma: string) => claves(JSON.parse(leer(`lib/locales/${idioma}.json`)).clientesVip.tablero).sort()
  const es = de('es')
  assert.ok(es.length >= 40)
  assert.deepEqual(de('en'), es)
  assert.deepEqual(de('pt'), es)
  // Cada clave que usa la pantalla existe.
  const usadas = new Set<string>()
  for (const a of ['Gestion.tsx', 'Explicacion.tsx', 'Oportunidades.tsx', 'Perfil.tsx', 'NumerosDeClientes.tsx', 'Acciones.tsx']) {
    const texto = leer(`components/clientes-vip/${a}`)
    for (const m of texto.matchAll(/clientesVip\.tablero\.([A-Za-z0-9_.]+)/g)) usadas.add(m[1].replace(/\.$/, ''))
  }
  for (const k of usadas) assert.ok(es.some((c) => c === k || c.startsWith(`${k}.`)), `falta clientesVip.tablero.${k}`)
})

console.log(`tablero: ${pasaron} pruebas OK`)
