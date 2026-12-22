// Pruebas de la etapa 2 del informe de Clientes VIP (lo puro de la pantalla): npm run test:clientes-vip
// Todos los números son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  avisoDelMes, barrasDeCascada, cascadaPorCategoria, cascadaPorSubcategoria, categoriaPorNombre, cierra, claveDeNombre,
  contraElegida, contraEnPalabras, contraPorDefecto, disponible, errorDeLaExplicacion, filas, fraseDeLaExplicacion,
  fraseDeLosEfectos, hayQueEsperar, motivo, noVinoEnPalabras, pieDeLosArticulos, resumenDeLaAlerta, textoDeLaParte,
  textoDelAporte, textoPorDia, type Comparacion, type EstadoDeLaExplicacion, type Explicacion,
} from './explicacion'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

const columnasCat = ['cat', 'venta', 'venta_comp', 'venta_comp_por_dia', 'aporte', 'puntos', 'parte', 'clientes', 'clientes_comp',
  'compras', 'compras_comp_por_dia', 'ef_clientes', 'ef_compras_por_cliente', 'ef_gasto_por_compra', 'compras_por_cliente',
  'compras_por_cliente_comp', 'gasto_por_compra', 'gasto_por_compra_comp']

function comparacion(): Comparacion {
  // Base 1.000.000 (por día), llegada 980.000: Almacén resta 50.000, Frescos suma 25.000, Bebidas suma 4.000 y quedan 1.000 de diferencia.
  const cat = (i: number, venta: number, aporte: number, ef: [number, number, number] | null) =>
    [i, venta, venta - aporte, venta - aporte, aporte, (100 * aporte) / 1_000_000, null, 10, 10, 20, 20,
      ...(ef ?? [null, null, null]), 2, 2, 100, 100]
  return {
    disponible: true, mes: '2025-10', dias: 31, factor_dias: 30 / 31,
    total: { venta: 980_000, venta_comp: 1_033_333, base: 1_000_000, variacion: -20_000, variacion_pct: -2, diferencia_con_el_total: 1_000 },
    categorias: { columnas: columnasCat, filas: [cat(0, 450_000, -50_000, [-30_000, -5_000, -15_000]), cat(2, 104_000, 4_000, null),
      cat(1, 325_000, 25_000, [5_000, 2_000, 18_000])] },
    subcategorias: {
      disponible: true, fuente: 'estimada',
      columnas: ['sub', 'venta', 'venta_comp_por_dia', 'aporte', 'puntos', 'parte', 'clientes', 'clientes_comp', 'ef_clientes', 'ef_venta_por_cliente'],
      filas: [[0, 100_000, 140_000, -40_000, -4, null, 5, 6, -20_000, -20_000], [1, 300_000, 305_000, -5_000, -0.5, null, 5, 5, 0, -5_000],
        [2, 325_000, 300_000, 25_000, 2.5, null, 5, 5, 10_000, 15_000]],
      sin_asignar: { columnas: ['cat', 'venta', 'venta_comp_por_dia', 'aporte'], filas: [[0, 50_000, 55_000, -5_000], [1, 0, 0, 0]] },
    },
    articulos: { disponible: false, motivo: 'no disponible: octubre 2025 se cargó sin código de artículo' },
    nuevos: { disponible: false, motivo: 'x' }, dejados: { disponible: false, motivo: 'x' },
    posibles_cambios_de_codigo: [],
    tipos: { columnas: ['tipo'], filas: [], migracion: [] },
  }
}

function informe(): Explicacion {
  return {
    v: 1, version: 1, mes: '2025-11', dias: 30, huella: 'abc', calculado: '2026-12-21T10:04:00-03:00', corrida: 7,
    panel: { regla: '', clientes: 100, excluidos: 0 }, fuentes: {},
    reglas: { umbral_tipo: 0.5, meses_regular: 10, umbral_alerta: 0.3, caida_alerta: -3, parte_minima_de_la_variacion: 0.005,
      grupos: {}, sin_grupo: [], acciones: {} },
    categorias: [['ALMACEN', 'Almacén', 'Almacén y limpieza'], ['FRESCOS', 'Frescos', 'Frescos'], ['BEBIDAS', 'Bebidas', 'Almacén y limpieza']],
    subcategorias: [[0, 'ARROZ', 'Arroz'], [0, 'FIDEOS', 'Fideos'], [1, 'CARNES', 'Carnes']],
    comparaciones: { mes_anterior: comparacion(), anio_anterior: { disponible: false, motivo: 'No hay datos de noviembre 2024.' } },
    tipos: { disponible: true, meses_de_la_ventana: 11, tipos: [], columnas: [], filas: [], estados: [], por_estado: { clientes: [], venta: [] } },
    dejadas: { disponible: false, motivo: 'no disponible: falta diciembre 2024' },
    descubiertas: { disponible: false, motivo: 'no disponible: falta noviembre 2024' },
    alerta: { disponible: false, motivo: 'x' }, donde: { disponible: false, motivo: 'x' }, avisos: [],
    calidad: { cobertura_articulos_pct: null, sin_catalogo: { articulos: 0, venta: 0 }, reclasificados: {}, categorias_juntadas: [],
      otras_en: [], cargas_cortadas: [], tablas_de_distinta_carga: [], diferencia_con_dimension_pct: null,
      clientes_que_entraron: null, clientes_que_salieron: null },
  }
}

prueba('la clave de un nombre es la misma que en el servidor (la lista compartida)', () => {
  const casos = JSON.parse(readFileSync(join(process.cwd(), 'lib/clientes-vip/claves.casos.json'), 'utf8')) as [string, string][]
  assert.ok(casos.length > 5)
  for (const [entrada, esperada] of casos) assert.equal(claveDeNombre(entrada), esperada, entrada)
  assert.equal(categoriaPorNombre(informe(), 'almacén'), 0)
  assert.equal(categoriaPorNombre(informe(), 'Perfumería'), null)
})

prueba('la cascada por categoría arranca en la base, termina en la venta del mes y cierra', () => {
  const inf = informe()
  const b = cascadaPorCategoria(inf, comparacion())
  assert.equal(b[0].valor, 1_000_000)
  assert.equal(b[b.length - 1].valor, 980_000)
  assert.deepEqual(b.slice(1, -1).map((x) => x.nombre), ['Almacén', 'Bebidas', 'Frescos', 'Diferencia con el total del mes'])
  assert.ok(cierra(b))
  assert.equal(b[0].nombre, 'Venta de octubre 2025 (por día)')
  // Cada barra arranca donde terminó la anterior.
  for (let i = 2; i < b.length - 1; i++) assert.equal(b[i].desde, b[i - 1].hasta)
})

prueba('las 12 más grandes y el resto junto; sin diferencia si es menos de un peso', () => {
  const aportes = Array.from({ length: 15 }, (_, i) => ({ clave: `k${i}`, nombre: `C${String(i).padStart(2, '0')}`, aporte: (i % 2 ? 1 : -1) * (i + 1) * 100 }))
  const total = aportes.reduce((s, a) => s + a.aporte, 0)
  const b = barrasDeCascada({ inicio: { nombre: 'antes', valor: 10_000 }, fin: { nombre: 'ahora', valor: 10_000 + total }, aportes,
    diferencia: { nombre: 'Diferencia', valor: 0.4 } })
  assert.equal(b.length, 1 + 12 + 1 + 1)
  assert.equal(b[13].tipo, 'resto')
  assert.equal(b[13].nombre, 'Resto de las categorías (3)')
  assert.ok(cierra(b))
  const medio = b.slice(1, 13).map((x) => x.valor)
  assert.deepEqual(medio, [...medio].sort((x, y) => x - y))
})

prueba('al tocar una categoría, sus subcategorías y «Sin asignar» dan la categoría', () => {
  const inf = informe()
  const b = cascadaPorSubcategoria(inf, comparacion(), 0)!
  assert.ok(b && cierra(b))
  assert.equal(b[0].valor, 500_000)
  assert.equal(b[b.length - 1].valor, 450_000)
  assert.ok(b.some((x) => x.nombre === 'Sin asignar' && x.valor === -5_000))
  assert.equal(cascadaPorSubcategoria(inf, comparacion(), 9), null)
})

prueba('la frase dice qué restó y qué sumó, y dentro de qué', () => {
  const f = fraseDeLaExplicacion(informe(), 'mes_anterior')
  assert.equal(f, 'Contra octubre 2025, lo que más restó fue Almacén (−5,0 puntos), sobre todo Arroz; lo que más sumó, Frescos (+2,5 puntos), sobre todo Carnes.')
  assert.equal(fraseDeLaExplicacion(informe(), 'anio_anterior'), null)
})

prueba('la frase de los efectos y sin efectos no dice nada', () => {
  const filasCat = filas(comparacion().categorias)
  assert.equal(fraseDeLosEfectos('Almacén', filasCat[0]), 'Almacén cae sobre todo porque la compraron menos clientes.')
  assert.equal(fraseDeLosEfectos('Frescos', filasCat[2]), 'Frescos sube sobre todo porque gastaron más cada vez.')
  assert.equal(fraseDeLosEfectos('Bebidas', filasCat[1]), null)
})

prueba('por defecto contra el año anterior; si no está, contra el mes anterior', () => {
  const inf = informe()
  assert.equal(contraPorDefecto(inf), 'mes_anterior')
  inf.comparaciones.anio_anterior = comparacion()
  assert.equal(contraPorDefecto(inf), 'anio_anterior')
})

prueba('comparado por día: lo dice solo si los meses tienen distintos días', () => {
  assert.equal(textoPorDia(informe(), comparacion()),
    'Comparado por día: octubre tiene 31 días y noviembre 30; lo de octubre se lleva a 30 días (× 0,968).')
  assert.equal(textoPorDia(informe(), { ...comparacion(), factor_dias: 1 }), null)
})

prueba('los textos de no disponible y del aporte', () => {
  const inf = informe()
  assert.equal(disponible(inf.comparaciones.anio_anterior), false)
  assert.equal(motivo(inf.dejadas as { motivo: string }), 'No disponible: falta diciembre 2024')
  assert.equal(textoDelAporte(-50_000, -5).texto, '−$ 50.000')
  assert.equal(textoDelAporte(25_000, 2.5).detalle, '+2,50 puntos')
})

prueba('los avisos mientras se arma, si falló o si quedó de antes', () => {
  assert.match(avisoDelMes('2026-11', { estado: 'armandose', mensaje: '' }, null)!, /se están armando \(unos minutos\)/)
  assert.match(avisoDelMes('2026-11', { estado: 'fallo', mensaje: '' }, null)!, /No se pudieron armar los productos de noviembre 2026/)
  const estado: EstadoDeLaExplicacion = { estado: 'armandose', version: 1, listos: [], desactualizados: ['2025-11'], pendientes: [],
    sin_detalle: [], corrida: null, aviso: null }
  assert.match(avisoDelMes('2025-11', informe(), estado)!, /se está recalculando/)
  assert.equal(avisoDelMes('2025-11', informe(), { ...estado, desactualizados: [] }), null)
  assert.equal(hayQueEsperar({ estado: 'pendiente', mensaje: '' }, null), true)
  assert.equal(hayQueEsperar({ estado: 'sin_detalle', mensaje: '' }, null), false)
  assert.equal(hayQueEsperar(informe(), { ...estado, estado: 'al_dia' }), false)
})

prueba('lo que vino en un solo archivo va en su barra, cierra y no es «lo que más restó»', () => {
  // Como PERFUMERIA → «PERFUMERIA Y LIMPIEZA» de un año al otro: el servidor las pone aparte (no en categorías).
  const comp: Comparacion = { ...comparacion(),
    total: { ...comparacion().total, venta: 980_100, no_vino: 100 },
    no_vino: { columnas: ['cat', 'falta_en', 'venta', 'venta_comp', 'venta_comp_por_dia', 'aporte', 'puntos'],
      filas: [[2, '2025-11', 0, 2_000, 2_000, -2_000, -0.2], [1, '2025-10', 2_100, 0, 0, 2_100, 0.21]] } }
  const inf = informe()
  inf.comparaciones.mes_anterior = comp
  const b = cascadaPorCategoria(inf, comp)
  assert.ok(cierra(b))
  const aparte = b.find((x) => x.tipo === 'aparte')!
  assert.equal(aparte.nombre, 'Vino en un solo archivo (2)')
  assert.equal(aparte.valor, 100)
  assert.equal(aparte.indice, undefined)   // no se baja: no es una categoría
  assert.equal(noVinoEnPalabras(inf, comp),
    '«Vino en un solo archivo»: Bebidas (no vino en el de noviembre 2025: −$ 2.000) y Frescos (no vino en el de octubre ' +
    '2025: +$ 2.100). Puede ser un cambio de nombre o que faltó en el archivo: no se cuentan como venta perdida ni ganada, ' +
    'como en «Por categoría».')
  assert.equal(noVinoEnPalabras(inf, comparacion()), null)
  assert.equal(cascadaPorCategoria(inf, comparacion()).some((x) => x.tipo === 'aparte'), false)
})

prueba('la frase de los efectos usa el efecto que va con el aporte, no el más grande para el otro lado', () => {
  // LMDI con 10% más clientes, 6% menos compras por cliente y 5% menos gasto por compra: cae, aunque el efecto más
  // grande (clientes) sube.
  assert.equal(fraseDeLosEfectos('Almacén', { aporte: -100, ef_clientes: 1000, ef_compras_por_cliente: -600, ef_gasto_por_compra: -500 }),
    'Almacén cae sobre todo porque cada cliente la compró menos veces.')
  assert.equal(fraseDeLosEfectos('Frescos', { aporte: 100, ef_clientes: -1000, ef_compras_por_cliente: 500, ef_gasto_por_compra: 600 }),
    'Frescos sube sobre todo porque gastaron más cada vez.')
  assert.equal(fraseDeLosEfectos('Bebidas', { aporte: 0, ef_clientes: 5, ef_compras_por_cliente: -5, ef_gasto_por_compra: 0 }),
    'Bebidas quedó igual.')
})

prueba('la parte de la variación va en las barras y se dice', () => {
  const comp = comparacion()
  comp.categorias.filas[0][6] = 250     // Almacén: −50.000 de una variación de −20.000
  const b = cascadaPorCategoria(informe(), comp)
  assert.equal(b.find((x) => x.nombre === 'Almacén')!.parte, 250)
  assert.equal(b.find((x) => x.nombre === 'Frescos')!.parte, null)
  assert.equal(textoDeLaParte(250, -20_000), '250,0% de la caída')
  assert.equal(textoDeLaParte(-125, -20_000), '−125,0% de la caída')
  assert.equal(textoDeLaParte(35.2, 1_000), '35,2% de la suba')
  assert.equal(textoDeLaParte(null, 1_000), null)
  const conParte = comparacion()
  if (!disponible(conParte.subcategorias)) throw new Error('sin subcategorías')
  conParte.subcategorias.filas = [[0, 100_000, 140_000, -40_000, -4, 200, 5, 6, -20_000, -20_000]]
  assert.equal(cascadaPorSubcategoria(informe(), conParte, 0)!.find((x) => x.nombre === 'Arroz')!.parte, 200)
})

prueba('el pie de los artículos no dice «lo mismo que arriba» si la subcategoría es de los mismos clientes', () => {
  const p = { articulos: 12, resto: -300, total: 1_234 }
  assert.equal(pieDeLosArticulos({ ...p, subcategoria: 'Arroz', exacta: false }),
    'El resto (12 artículos): −$ 300. Entre todos: +$ 1.234, lo mismo que suma Arroz arriba.')
  const exacta = pieDeLosArticulos({ ...p, subcategoria: 'Arroz', exacta: true })
  assert.ok(!exacta.includes('lo mismo que suma'), exacta)
  assert.match(exacta, /Arriba, Arroz es de los mismos clientes; los artículos son de todos los VIP del archivo: pueden no sumar lo mismo\.$/)
  assert.equal(pieDeLosArticulos({ ...p, subcategoria: null, exacta: true }), 'El resto (12 artículos): −$ 300. Entre todos: +$ 1.234.')
})

prueba('los tipos de cliente siguen la comparación elegida y dicen contra qué mes', () => {
  const inf = informe()
  inf.comparaciones.anio_anterior = { ...comparacion(), mes: '2024-11' }
  assert.equal(contraElegida(inf, null), 'anio_anterior')
  assert.equal(contraElegida(inf, { mes: '2025-11', contra: 'mes_anterior' }), 'mes_anterior')
  assert.equal(contraElegida(inf, { mes: '2025-10', contra: 'mes_anterior' }), 'anio_anterior')   // se eligió en otro mes
  inf.comparaciones.mes_anterior = { disponible: false, motivo: 'x' }
  assert.equal(contraElegida(inf, { mes: '2025-11', contra: 'mes_anterior' }), 'anio_anterior')   // ya no está
  assert.equal(contraEnPalabras(inf, 'anio_anterior'), 'contra noviembre 2024 (el mismo mes del año anterior)')
  assert.equal(contraEnPalabras(inf, 'mes_anterior'), null)
  assert.equal(contraEnPalabras(informe(), 'mes_anterior'), 'contra octubre 2025 (el mes anterior)')
})

prueba('si volver a armar un mes falló, lo dice (y no «se está recalculando»)', () => {
  const estado: EstadoDeLaExplicacion = { estado: 'fallo', version: 1, listos: [], desactualizados: ['2025-11'], pendientes: [],
    sin_detalle: [], corrida: null, aviso: null }
  const aviso = avisoDelMes('2025-11', informe(), estado)!
  assert.match(aviso, /^No se pudo volver a armar este mes: lo de abajo es de la versión anterior/)
  assert.ok(!aviso.includes('se está recalculando'))
  assert.equal(hayQueEsperar(informe(), estado), false)
})

prueba('a quien no puede cargar no se le dice que apriete Rearmar', () => {
  const fallo = { estado: 'fallo' as const, mensaje: '' }
  assert.ok(!avisoDelMes('2026-11', fallo, null)!.includes('apretar Rearmar en Calidad'))
  assert.match(avisoDelMes('2026-11', fallo, null)!, /cuando alguien que carga los archivos apriete «Rearmar»/)
  assert.match(avisoDelMes('2026-11', fallo, null, true)!, /también se puede apretar Rearmar en Calidad de los datos/)
  const estado: EstadoDeLaExplicacion = { estado: 'fallo', version: 1, listos: [], desactualizados: ['2025-11'], pendientes: [],
    sin_detalle: [], corrida: null, aviso: null }
  assert.ok(!avisoDelMes('2025-11', informe(), estado)!.includes('apretar Rearmar en Calidad'))
  assert.match(avisoDelMes('2025-11', informe(), estado, true)!, /apretar Rearmar en Calidad de los datos/)
})

prueba('si espera a que baje la memoria del servidor, lo dice (no «unos minutos») y sigue mirando', () => {
  const x = { estado: 'esperando_memoria' as const, mensaje: '' }
  const aviso = avisoDelMes('2026-11', x, null)!
  assert.match(aviso, /esperan a que baje la memoria del servidor/)
  assert.ok(!aviso.includes('unos minutos'))
  assert.equal(hayQueEsperar(x, null), true)
  const estado: EstadoDeLaExplicacion = { estado: 'esperando_memoria', version: 1, listos: [], desactualizados: ['2025-11'],
    pendientes: [], sin_detalle: [], corrida: null, aviso: null }
  assert.match(avisoDelMes('2025-11', informe(), estado)!, /cuando baje la memoria del servidor/)
})

prueba('si la API todavía no tiene la etapa 2 (o se cayó), lo dice en castellano y vuelve a probar sola', () => {
  // Vercel publica antes que Render: la API de antes contesta 404 «Not Found»; sin la tabla migrada, 500.
  for (const e of [{ response: { status: 404, data: { detail: 'Not Found' } } },
    { response: { status: 500, data: { detail: 'Internal server error' } } }, { response: { status: 502 } }, new Error('Network Error')]) {
    const r = errorDeLaExplicacion(e)
    assert.equal(r.reintentar, true)
    assert.ok(!/Not Found|Internal server error/.test(r.texto), r.texto)
    assert.match(r.texto, /Se vuelve a probar solo/)
  }
  // Un error de verdad (sin permiso, un mes que no está): tal cual y sin insistir.
  assert.deepEqual(errorDeLaExplicacion({ response: { status: 404, data: { detail: 'No hay datos de ese mes' } } }),
    { texto: 'No hay datos de ese mes', reintentar: false })
  assert.equal(errorDeLaExplicacion({ response: { status: 403, data: { detail: 'Permiso requerido: clientes_vip.view' } } }).reintentar, false)
})

prueba('lo que casi todos compran y no vino en el archivo no cuenta como alerta', () => {
  assert.equal(resumenDeLaAlerta([{ alerta: true, no_vino: false }, { alerta: false, no_vino: true }, { alerta: false, no_vino: false }]),
    'Hay 1 con alerta. 1 no vino en el archivo de este mes (puede ser un cambio de nombre): no se marca como alerta.')
  assert.equal(resumenDeLaAlerta([{ alerta: false, no_vino: true }, { alerta: false, no_vino: true }]),
    '2 no vinieron en el archivo de este mes (puede ser un cambio de nombre): no se marcan como alerta.')
  assert.equal(resumenDeLaAlerta([{ alerta: false }]), '')
})

console.log(`\n${pasaron} pruebas de la etapa 2 pasaron`)
