// Pruebas del número y el mini gráfico de cada tarjeta de la entrada de Clientes VIP (22/12/2026):
// npm run test:clientes-vip. Todo sale de lo que ya llegó (el informe del mes, las acciones, el perfil y el tablero),
// nada se pide de nuevo y nada se inventa: sin su dato, la tarjeta va sin número. Todos los nombres y números son
// inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  MESES_DE_LA_SERIE, columnasDeLaVenta, datosDeLasTarjetas, diaYMes, mesCortoEn, pesoDelQuintil5, rankingDeGrupos, tiraDeMeses,
  type Mini,
} from './tarjetas'
import type { LoQueYaLlego } from './herramientas'
import type { AccionesVip } from './acciones'
import { SIN_FILTRO, type PerfilVip, type Reparto, type Traducir } from './filtro'
import { mesesEntre } from './tipos'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

type Nodo = { [k: string]: Nodo | string }
const leerArchivo = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')
const traductor = (idioma: string): Traducir => {
  const raiz = JSON.parse(leerArchivo(`lib/locales/${idioma}.json`)) as Nodo
  return (clave, valores = {}) => {
    const x = clave.split('.').reduce<Nodo | string | undefined>((n, k) => (typeof n === 'object' ? n[k] : undefined), raiz)
    assert.equal(typeof x, 'string', `${idioma}: falta ${clave}`)
    return String(x).replace(/\{\{(\w+)\}\}/g, (_m, k: string) => String(valores[k]))
  }
}
const [es, en, pt] = ['es', 'en', 'pt'].map(traductor)
const llano = (x: string | undefined) => (x ?? '').replace(/\s/g, ' ')

const accion = (estado: 'esperando' | 'medida' | 'anulada', id: number) => ({ id, estado }) as unknown as AccionesVip['acciones'][number]
const serie = mesesEntre('2025-01', '2026-11').map((mes, i) => ({ mes, venta: 20_000_000 + i * 500_000 }))
const quintiles = (valores: [string, number][]): Reparto => ({
  con_dato: 2400, de: 2400, sin_dato: { etiqueta: 'Sin compras en 12 meses', clientes: 0 },
  valores: valores.map(([valor, venta_12m]) => ({ valor, clientes: 480, pct: 20, venta_12m })),
})
const perfil = (q: Reparto): PerfilVip => ({ perfil: { quintil: q } } as unknown as PerfilVip)
const QUINTILES: [string, number][] = [['Q5', 520], ['Q4', 230], ['Q3', 130], ['Q2', 80], ['Q1', 40], ['Sin compras en 12 meses', 999]]

const base: LoQueYaLlego = {
  gestion: {
    mes: '2026-11', anterior: '2025-11', ultimo_mes: '2026-11', resumen: { venta: { ahora: 32_200_000, variacion: 8.6 } },
    grupos: [
      { nombre: 'Alto riesgo de abandono', clientes: 587, venta_en_juego: 17_000_000, falta: null },
      { nombre: 'Bajaron la frecuencia', clientes: 434, venta_en_juego: 16_100_000, falta: null },
      { nombre: 'Sin la predicción', clientes: null, venta_en_juego: 99_000_000, falta: 'falta Valentina' },
      { nombre: 'Dejaron Rotisería', clientes: 132, venta_en_juego: 1_040_000, falta: null },
      { nombre: 'Dejaron Bebidas', clientes: 133, venta_en_juego: 380_000, falta: null },
      { nombre: 'Sin venta', clientes: 0, venta_en_juego: null, falta: null },
    ],
    expuestos: new Array(50).fill(0), calidad: { avisos: [1] }, filtro: null, serie,
  },
  acciones: {
    preparando: false, acciones: [accion('anulada', 1), accion('medida', 2), accion('esperando', 3), accion('medida', 4), accion('medida', 5)],
    rendimiento: { todas: null, por_tipo: {}, medidas: 3 }, regla: '', hay_para_medir: false,
  } as unknown as AccionesVip,
  tablero: {
    clientes: 2_400, ultimo_mes: '2026-11',
    meses: mesesEntre('2025-01', '2026-11').filter((m) => m !== '2025-06' && m !== '2025-07').map((mes) => ({ mes })),
    // La última carga, a la 1:30 del 23/12 en UTC: en Montevideo todavía es el 22/12.
    cargas: [{ fecha: '2026-12-20T14:00:00+00:00' }, { fecha: '2026-12-23T01:30:00+00:00' }, { fecha: null }],
  },
  grupo: null,
  hayFiltro: false,
  perfil: perfil(quintiles(QUINTILES)),
  filtro: SIN_FILTRO,
}
const columnas = (m: Mini | undefined) => {
  assert.ok(m && m.tipo === 'columnas', 'columnas')
  return m as Extract<Mini, { tipo: 'columnas' }>
}

prueba('Análisis: la venta del mes, contra el año anterior, y las columnas de los últimos 12 meses con el mes lleno', () => {
  const d = datosDeLasTarjetas(es, 'es', base)['analisis']!
  assert.equal(llano(d.numero), '$ 32,2 M')
  assert.equal(d.bajada, 'Venta de noviembre 2026, 8,6% más que en noviembre 2025')
  const m = columnas(d.mini)
  assert.equal(m.alturas.length, MESES_DE_LA_SERIE)
  assert.equal(m.resaltada, 11)
  assert.equal(m.alturas[11], 1)
  assert.deepEqual(m.etiquetas, ['dic 25', 'nov 26'])
  assert.equal(m.eje, 'extremos')
  // Baja y sin el año anterior.
  const g = base.gestion!
  assert.equal(datosDeLasTarjetas(es, 'es', { ...base, gestion: { ...g, resumen: { venta: { ahora: 900_000, variacion: -3.25 } } } })['analisis']!.bajada,
    'Venta de noviembre 2026, 3,3% menos que en noviembre 2025')
  assert.equal(datosDeLasTarjetas(es, 'es', { ...base, gestion: { ...g, resumen: { venta: { ahora: 900_000, variacion: null } } } })['analisis']!.bajada,
    'Venta de noviembre 2026')
  // En inglés y en portugués.
  assert.equal(datosDeLasTarjetas(en, 'en', base)['analisis']!.bajada, 'November 2026 sales, 8,6% more than in November 2025')
  assert.deepEqual(columnas(datosDeLasTarjetas(en, 'en', base)['analisis']!.mini).etiquetas, ['Dec 25', 'Nov 26'])
  assert.equal(datosDeLasTarjetas(pt, 'pt', base)['analisis']!.bajada, 'Venda de novembro de 2026, 8,6% a mais que em novembro de 2025')
})

prueba('la serie: con menos de 2 meses no hay columnas, con más de 12 van las últimas 12 y en un mes viejo, ese mes', () => {
  assert.equal(columnasDeLaVenta([{ mes: '2026-11', venta: 5 }], '2026-11', 'es'), null)
  assert.equal(columnasDeLaVenta([], '2026-11', 'es'), null)
  assert.equal(columnasDeLaVenta([{ mes: '2026-10', venta: 0 }, { mes: '2026-11', venta: 0 }], '2026-11', 'es'), null)
  const dos = columnas(columnasDeLaVenta([{ mes: '2026-11', venta: 10 }, { mes: '2026-10', venta: 5 }], '2026-11', 'es') ?? undefined)
  assert.deepEqual(dos.alturas, [0.5, 1])
  // Mirando agosto: hasta agosto (lo de después no va) y agosto lleno.
  const viejo = columnas(columnasDeLaVenta(serie, '2026-08', 'es') ?? undefined)
  assert.equal(viejo.alturas.length, 12)
  assert.equal(viejo.resaltada, 11)
  assert.deepEqual(viejo.etiquetas, ['sep 25', 'ago 26'])
  const conMesViejo = datosDeLasTarjetas(es, 'es', { ...base, gestion: { ...base.gestion!, mes: '2026-08', anterior: '2025-08' } })
  assert.deepEqual(columnas(conMesViejo['analisis']!.mini).etiquetas, ['sep 25', 'ago 26'])
  // Sin la serie (un servidor de antes), el número y la bajada igual; sin dibujo.
  const d = datosDeLasTarjetas(es, 'es', { ...base, gestion: { ...base.gestion!, serie: undefined } })['analisis']!
  assert.ok(d.numero && !d.mini)
})

prueba('Qué hacer: los grupos para accionar y los 3 con más venta en juego (sin los que les falta algo ni sin venta)', () => {
  const d = datosDeLasTarjetas(es, 'es', base)['que-hacer']!
  // La regla de la línea de estado: sin falta y con clientes.
  assert.equal(d.numero, '4')
  assert.equal(d.unidad, 'grupos para accionar')
  assert.equal(d.bajada, '50 clientes con venta expuesta')
  assert.ok(d.mini && d.mini.tipo === 'ranking')
  const r = d.mini as Extract<Mini, { tipo: 'ranking' }>
  assert.deepEqual(r.filas.map((f) => f.nombre), ['Alto riesgo de abandono', 'Bajaron la frecuencia', 'Dejaron Rotisería'])
  assert.equal(r.filas[0].ancho, 1)
  assert.ok(Math.abs(r.filas[1].ancho - 16.1 / 17) < 1e-9)
  assert.deepEqual(r.filas.map((f) => llano(f.monto)), ['$ 17 M', '$ 16,1 M', '$ 1 M'])
  assert.equal(r.pie, 'Venta en juego por trimestre')
  // Sin grupos con venta, sin ranking; un solo grupo, en singular.
  assert.equal(rankingDeGrupos([{ nombre: 'x', venta_en_juego: null, falta: null }, { nombre: 'y', venta_en_juego: 5, falta: 'falta' }], 'pie'), null)
  const uno = datosDeLasTarjetas(es, 'es', { ...base, gestion: { ...base.gestion!, grupos: [base.gestion!.grupos[3]], expuestos: [] } })['que-hacer']!
  assert.equal(uno.unidad, 'grupo para accionar')
  assert.equal(uno.bajada, undefined)
})

prueba('Acciones: cuántas hay y cómo están, en el orden esperando, medidas, anuladas; si se preparan o no hay, solo texto', () => {
  const d = datosDeLasTarjetas(es, 'es', base)['acciones']!
  assert.equal(d.numero, '5')
  assert.equal(d.unidad, 'acciones registradas')
  assert.ok(d.mini && d.mini.tipo === 'estados')
  const partes = (d.mini as Extract<Mini, { tipo: 'estados' }>).partes
  assert.deepEqual(partes.map((p) => [p.estado, p.n, p.texto]), [['esperando', 1, '1 esperando'], ['medida', 3, '3 medidas'], ['anulada', 1, '1 anulada']])
  assert.deepEqual((datosDeLasTarjetas(en, 'en', base)['acciones']!.mini as Extract<Mini, { tipo: 'estados' }>).partes.map((p) => p.texto),
    ['1 waiting', '3 measured', '1 cancelled'])
  const acc = base.acciones!
  assert.deepEqual(datosDeLasTarjetas(es, 'es', { ...base, acciones: { ...acc, preparando: true } })['acciones'], { bajada: 'Se está preparando' })
  assert.deepEqual(datosDeLasTarjetas(es, 'es', { ...base, acciones: { ...acc, acciones: [] } })['acciones'], { bajada: 'Ninguna registrada todavía' })
  const una = datosDeLasTarjetas(es, 'es', { ...base, acciones: { ...acc, acciones: [accion('medida', 9)] } })['acciones']!
  assert.equal(una.unidad, 'acción registrada')
  assert.deepEqual((una.mini as Extract<Mini, { tipo: 'estados' }>).partes.map((p) => p.texto), ['1 medida'])
})

prueba('Perfil: cuánto de la venta de 12 meses hace el quintil 5 (sin el quintil 0), con las columnas de Q1 a Q5', () => {
  const d = datosDeLasTarjetas(es, 'es', base)['perfil']!
  // 520 / (520 + 230 + 130 + 80 + 40) = 52%: «Sin compras en 12 meses» no cuenta.
  assert.equal(d.numero, '52%')
  assert.equal(d.bajada, 'de la venta de 12 meses la hace el quintil 5, el 20% que más gasta')
  const m = columnas(d.mini)
  assert.deepEqual(m.etiquetas, ['Q1', 'Q2', 'Q3', 'Q4', 'Q5'])
  assert.equal(m.resaltada, 4)
  assert.deepEqual(m.alturas.map((a) => Math.round(a * 100)), [8, 15, 25, 44, 100])
  assert.equal(m.eje, 'cada')
  // Sin perfil, con «Acá va», filtrando por quintil o con un solo quintil: sin número (queda la línea de estado).
  assert.equal(datosDeLasTarjetas(es, 'es', { ...base, perfil: null })['perfil'], undefined)
  assert.equal(datosDeLasTarjetas(es, 'es', { ...base, perfil: perfil({ aca_va: 'Falta el quintil' }) })['perfil'], undefined)
  assert.equal(datosDeLasTarjetas(es, 'es', { ...base, filtro: { ...SIN_FILTRO, quintil: 5 } })['perfil'], undefined)
  assert.equal(pesoDelQuintil5({ perfil: perfil(quintiles([['Q5', 10], ['Sin compras en 12 meses', 3]])), filtro: SIN_FILTRO }), null)
  // Sin el Q5 en el grupo (un filtro por estado, por ejemplo), tampoco.
  assert.equal(pesoDelQuintil5({ perfil: perfil(quintiles([['Q2', 10], ['Q1', 3]])), filtro: SIN_FILTRO }), null)
  // Con filtro por otra cosa, el del grupo.
  assert.equal(datosDeLasTarjetas(es, 'es', { ...base, hayFiltro: true, filtro: { ...SIN_FILTRO, canal: 'ecommerce' } })['perfil']!.numero, '52%')
})

prueba('Clientes: sin filtro, todos los VIP; con filtro, los del grupo (y sin el grupo todavía, sin número)', () => {
  const d = datosDeLasTarjetas(es, 'es', base)['clientes']!
  assert.deepEqual(d, { numero: '2.400', unidad: 'clientes VIP', bajada: 'Los 10 con más venta expuesta, primero' })
  const grupo = { clave: 'canal=ecommerce', texto: 'Ecommerce', mes_del_perfil: '2026-11', clientes: 312, de: 2_400, sobre: '' }
  const conGrupo = datosDeLasTarjetas(es, 'es', { ...base, hayFiltro: true, grupo })['clientes']!
  assert.equal(conGrupo.numero, '312')
  assert.equal(conGrupo.unidad, 'clientes del grupo')
  assert.equal(datosDeLasTarjetas(es, 'es', { ...base, hayFiltro: true, grupo: { ...grupo, clientes: 1 } })['clientes']!.unidad, 'cliente del grupo')
  assert.equal(datosDeLasTarjetas(es, 'es', { ...base, hayFiltro: true, grupo: null })['clientes'], undefined)
})

prueba('Datos: los avisos en el lugar del número, hasta qué mes, las cargas (la última, en hora de Montevideo) y los meses que faltan', () => {
  const d = datosDeLasTarjetas(es, 'es', base)['datos']!
  assert.equal(d.estado, 'aviso')
  assert.equal(d.numero, '1 aviso')
  assert.equal(d.bajada, 'Datos hasta noviembre 2026 · 3 cargas · la última el 22/12')
  assert.ok(d.mini && d.mini.tipo === 'meses')
  const m = d.mini as Extract<Mini, { tipo: 'meses' }>
  assert.equal(m.cargado.length, 23)
  assert.equal(m.faltan, 2)
  assert.equal(m.textoFaltan, '2 meses sin cargar')
  assert.deepEqual([m.desde, m.hasta], ['ene 25', 'nov 26'])
  const sin = datosDeLasTarjetas(es, 'es', { ...base, gestion: { ...base.gestion!, calidad: { avisos: [] } } })['datos']!
  assert.equal(sin.estado, 'ok')
  assert.equal(sin.numero, 'Sin avisos')
  // Los últimos 24 meses como mucho; todos cargados, sin el texto de los que faltan.
  const largo = tiraDeMeses(mesesEntre('2023-01', '2026-11').map((mes) => ({ mes })), '2026-11', 'es')!
  assert.equal(largo.cargado.length, 24)
  assert.equal(largo.faltan, 0)
  assert.equal(largo.desde, 'dic 24')
  assert.equal(tiraDeMeses([{ mes: '2026-11' }], '2026-11', 'es'), null)
  // Sin el informe todavía, sin estado (no se dice «sin avisos» sin saberlo).
  const sinInforme = datosDeLasTarjetas(es, 'es', { ...base, gestion: null })['datos']!
  assert.equal(sinInforme.estado, undefined)
  assert.equal(sinInforme.numero, undefined)
  assert.equal(datosDeLasTarjetas(pt, 'pt', base)['datos']!.bajada, 'Dados até novembro de 2026 · 3 cargas · a última em 22/12')
  assert.equal(diaYMes('2026-12-23T02:59:00Z', 'es'), '22/12')
  assert.equal(diaYMes('2026-12-23T03:00:00Z', 'es'), '23/12')
  assert.equal(mesCortoEn('2026-05', 'pt'), 'mai 26')
})

prueba('sin nada de lo que ya llegó, ninguna tarjeta tiene número (nada inventado)', () => {
  const nada = datosDeLasTarjetas(es, 'es', { gestion: null, acciones: null, tablero: null, grupo: null, hayFiltro: false, perfil: null, filtro: null })
  assert.deepEqual(nada, {})
})

prueba('los números y los mini gráficos no piden nada nuevo: salen de lo que el proveedor ya trajo', () => {
  for (const a of ['lib/clientes-vip/tarjetas.ts', 'lib/clientes-vip/aspecto.ts', 'components/clientes-vip/MiniGraficos.tsx',
    'components/clientes-vip/GrillaDeHerramientas.tsx', 'components/clientes-vip/aspecto.tsx']) {
    const texto = leerArchivo(a)
    for (const x of ['clientesVipApi', '@/lib/api', 'fetch(', 'axios', 'useEffect', 'from "recharts"', 'setInterval']) assert.ok(!texto.includes(x), `${a}: ${x}`)
  }
  // La grilla toma todo de useVip(): el informe, las acciones, el tablero, el grupo y el perfil del pedido de ahora.
  const grilla = leerArchivo('components/clientes-vip/GrillaDeHerramientas.tsx')
  assert.ok(grilla.includes('perfil: v.perfilAlDia?.datos ?? null'))
  assert.ok(grilla.includes('gestion: v.g, acciones: v.acciones.datos, tablero: v.tablero'))
  // Y la entrada ya no arma la grilla a mano: la que se extiende sola.
  const entrada = leerArchivo('app/(dashboard)/clientes-vip/page.tsx')
  assert.ok(entrada.includes('<GrillaDeHerramientas />') && !entrada.includes('HERRAMIENTAS.filter'))
})

prueba('los textos nuevos están en es, en y pt (nada fijo en el componente) y «Ver el detalle» ya no está fijo', () => {
  const claves = ['dato.ventaSube', 'dato.ventaBaja', 'dato.ventaSinCambio', 'dato.grupoUnidad', 'dato.gruposUnidad', 'dato.ventaEnJuego',
    'dato.accionUnidad', 'dato.accionesUnidad', 'dato.q5', 'dato.delGrupo', 'dato.primeros', 'dato.sinAvisos',
    'dato.mesSinCargar', 'dato.mesesSinCargar', 'dato.ultimaCarga', 'verDetalleEn', 'familia.conocer']
  for (const k of claves) {
    const textos = [es, en, pt].map((t) => t(`clientesVip.herramientas.${k}`))
    assert.equal(new Set(textos).size, 3, k)
  }
  // «clientes VIP» es igual en castellano y en portugués: solo que esté.
  for (const t of [es, en, pt]) assert.ok(t('clientesVip.herramientas.dato.clientesVip').includes('VIP'))
  for (const t of [es, en, pt]) assert.ok(t('clientesVip.herramientas.verDetalleEn', { herramienta: 'X' }).includes('X'))
  const gestion = leerArchivo('components/clientes-vip/Gestion.tsx')
  assert.ok(!gestion.includes('>Ver el detalle<') && gestion.includes('clientesVip.herramientas.verDetalleEn'))
  for (const a of ['components/clientes-vip/GrillaDeHerramientas.tsx', 'components/clientes-vip/MiniGraficos.tsx']) {
    // Sin los comentarios (citan a Ivan): lo que se ve en la pantalla.
    const texto = leerArchivo(a).replace(/\/\*[\s\S]*?\*\//g, '').replace(/^\s*\/\/.*$/gm, '')
    for (const fijo of ['grupos para accionar', 'acciones registradas', 'clientes VIP', 'Sin avisos', 'sin cargar', 'quintil 5']) assert.ok(!texto.includes(fijo), `${a}: ${fijo}`)
  }
})

console.log(`tarjetas: ${pasaron} pruebas OK`)
