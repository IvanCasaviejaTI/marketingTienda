// Pruebas de «El mes» (29/12/2026, la etapa 1 del Ecosistema conectado): npm run test:clientes-vip
// El mes que se mira, el eje, los carriles de la línea de tiempo, las columnas de los precios, el resumen de cada fuente,
// el orden de la lista, los colores (validados como dice dataviz) y los textos en los tres idiomas. Con un mes de ejemplo
// armado acá (MES_DE_EJEMPLO): todas las acciones, campañas, precios y grupos son INVENTADOS.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  A_LA_VISTA, CANALES, COLOR_DE_FUENTE, FUENTES, MEDIDAS, RENGLONES, aLaVista, ubicarCarriles, altoDeColumna, carril, columnasDePrecios, diaDe, diasDelMes,
  finesDeSemana, fuentesDe, hoyEnMontevideo, marcasDelEje, mesDeLaVista, ordenDeLaLista, productosEnUnaLinea, resumenDeFuente, resumenParaLeer,
  textoDeFechas, visibles, type ElMesVip, type EventoDelMes, type Fuente,
} from './el-mes'
import { contraste, distancia } from './aspecto'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

const leer = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')

function ev(id: string, fuente: Fuente, desde: string, hasta = desde, x: Partial<EventoDelMes> = {}): EventoDelMes {
  return {
    id: `${fuente}:${id}`, fuente, desde, hasta, empieza_antes: false, sigue_despues: false, inicio: desde, fin: hasta,
    titulo: id, tipo: 'Tipo', canales: [], quien: null, detalle: null, productos: [], productos_total: 0, categorias: [],
    claves_categoria: [], categorias_por: null, descuento: null, numeros: {}, link: null, ...x,
  }
}

/** Un diciembre de ejemplo, como lo devolvería GET /ecosistema/mes (inventado). */
const MES_DE_EJEMPLO: ElMesVip = {
  mes: '2026-12', desde: '2026-12-01', hasta: '2026-12-31', dias: 31, hoy: '2026-12-29',
  fuentes: {
    calendario: { eventos: 3, estado: 'ok', limitado: false },
    competencia: { eventos: 3, estado: 'ok', dias_leidos: 20, historial: true },
    precios: { eventos: 2, estado: 'ok', listas: 2, con_catalogo: true },
    vip: { eventos: 1, estado: 'ok' },
  },
  eventos: [
    ev('mega', 'calendario', '2026-12-01', '2026-12-08', { tipo: 'MEGA EVENTO', titulo: 'Navidad hasta 40%', empieza_antes: true, inicio: '2026-11-28', canales: ['web-home', 'email'], descuento: 'hasta 40%' }),
    ev('fyv', 'calendario', '2026-12-02', '2026-12-02', { tipo: 'ACTIVIDADES TACTICAS', titulo: 'FyV 30%', categorias: ['Frescos'], claves_categoria: ['FRESCOS'] }),
    ev('fyv2', 'calendario', '2026-12-09', '2026-12-09', { tipo: 'ACTIVIDADES TACTICAS', titulo: 'FyV 30%' }),
    ev('disco', 'competencia', '2026-12-03', '2026-12-10', { quien: 'Disco', numeros: { fuerza: { nivel: 'media', puntos: 3, por_que: '' } } }),
    ev('geant', 'competencia', '2026-12-04', '2026-12-04', { quien: 'Géant', numeros: { fuerza: { nivel: 'fuerte', puntos: 5, por_que: 'hasta 30%' } } }),
    ev('tata', 'competencia', '2026-12-04', '2026-12-06', { quien: 'Ta-Ta', numeros: { fuerza: { nivel: 'suave', puntos: 0, por_que: '' } } }),
    ev('2026-12-09', 'precios', '2026-12-09', '2026-12-09', { numeros: { cambios: 616, suben: 276, bajan: 340 } }),
    ev('2026-12-25', 'precios', '2026-12-25', '2026-12-25', { numeros: { cambios: 2947, suben: 119, bajan: 2828 } }),
    ev('7', 'vip', '2026-12-10', '2026-12-20', { quien: 'Alto riesgo', canales: ['mail'], numeros: { recibieron: 400, control: 100, estado: 'medida' } }),
  ],
  categorias: { secciones: ['Almacén', 'General'], regla: '…' },
}

prueba('el mes que se mira: el del marco, si no el último de Clientes VIP, si no el de hoy (y nada mientras llega el tablero)', () => {
  assert.equal(mesDeLaVista({ mes: '2026-10', ultimoMes: '2026-11', tableroListo: true }), '2026-10')
  assert.equal(mesDeLaVista({ mes: null, ultimoMes: '2026-11', tableroListo: true }), '2026-11')
  assert.equal(mesDeLaVista({ mes: null, ultimoMes: null, tableroListo: true, hoy: '2026-12-29' }), '2026-12')
  assert.equal(mesDeLaVista({ mes: null, ultimoMes: null, tableroListo: false, hoy: '2026-12-29' }), null)
  // Hoy es el de Montevideo: a las 23:30 del 31/12 en Uruguay, en UTC ya es el 1/1.
  assert.equal(hoyEnMontevideo(new Date('2027-01-01T02:30:00Z')), '2026-12-31')
  assert.equal(hoyEnMontevideo(new Date('2027-01-01T03:30:00Z')), '2027-01-01')
})

prueba('los días del mes, los fines de semana y qué días del eje llevan su número', () => {
  assert.equal(diasDelMes('2026-12'), 31)
  assert.equal(diasDelMes('2028-02'), 29)
  assert.equal(diasDelMes('2027-02'), 28)
  assert.equal(diaDe('2026-12-09'), 9)
  assert.deepEqual(finesDeSemana('2026-12'), [5, 6, 12, 13, 19, 20, 26, 27])
  // Con lugar, todos; con menos, uno sí y uno no; con poco, uno por semana (y el último si no queda pegado).
  assert.equal(marcasDelEje(31, 30).length, 31)
  assert.deepEqual(marcasDelEje(31, 14), [1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27, 29, 31])
  assert.deepEqual(marcasDelEje(30, 14), [1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27, 29, 30].filter((d) => d !== 30))
  assert.deepEqual(marcasDelEje(31, 10), [1, 8, 15, 22, 29, 31])
  assert.deepEqual(marcasDelEje(30, 10), [1, 8, 15, 22, 29])
})

prueba('cada evento va en el primer renglón libre de su carril; lo que no entra se cuenta', () => {
  const c = carril('competencia', MES_DE_EJEMPLO.eventos, RENGLONES.competencia)
  // Disco (3–10) va primero; Géant y Ta-Ta empiezan el 4 y se pisan con Disco: cada una en su renglón (la más larga arriba).
  const donde = Object.fromEntries(c.eventos.map((u) => [u.e.id, [u.renglon, u.d0, u.d1]]))
  assert.deepEqual(donde, { 'competencia:disco': [0, 3, 10], 'competencia:tata': [1, 4, 6], 'competencia:geant': [2, 4, 4] })
  assert.equal(c.renglones, 3)
  assert.equal(c.ocultos, 0)
  // El día siguiente al fin del anterior ya entra en el mismo renglón.
  const pegados = carril('calendario', [ev('a', 'calendario', '2026-12-01', '2026-12-03'), ev('b', 'calendario', '2026-12-04', '2026-12-05')], 8)
  assert.deepEqual(pegados.eventos.map((u) => u.renglon), [0, 0])
  // Con el tope, lo que no entra queda fuera del dibujo (y la lista lo tiene igual).
  const muchos = Array.from({ length: 10 }, (_, i) => ev(`x${i}`, 'vip', '2026-12-01', '2026-12-31'))
  const tope = carril('vip', muchos, RENGLONES.vip)
  assert.equal(tope.renglones, RENGLONES.vip)
  assert.equal(tope.eventos.length, RENGLONES.vip)
  assert.equal(tope.ocultos, 10 - RENGLONES.vip)
  // Solo los de su fuente.
  assert.equal(carril('vip', MES_DE_EJEMPLO.eventos, 4).eventos.length, 1)
})

prueba('los precios: una columna por día, en una escala que empieza en cero', () => {
  const { columnas, maximo } = columnasDePrecios(MES_DE_EJEMPLO.eventos)
  assert.deepEqual(columnas.map((c) => [c.dia, c.cambios, c.suben, c.bajan]), [[9, 616, 276, 340], [25, 2947, 119, 2828]])
  assert.equal(maximo, 2947)
  assert.equal(altoDeColumna(2947, 2947, 40), 40)
  assert.equal(altoDeColumna(616, 2947, 40), 8)
  // Un día con pocos no desaparece; sin cambios, sin columna.
  assert.equal(altoDeColumna(1, 100_000, 40), 2)
  assert.equal(altoDeColumna(0, 100, 40), 0)
  assert.equal(altoDeColumna(5, 0, 40), 0)
})

prueba('los carriles van uno abajo del otro, cada uno con su alto (y el nombre arriba en el celular)', () => {
  const { carriles, alto } = ubicarCarriles(FUENTES, MES_DE_EJEMPLO.eventos, false)
  assert.deepEqual(carriles.map((c) => c.f), ['calendario', 'competencia', 'precios', 'vip'])
  // El Calendario tiene dos renglones (la Mega pisa la FyV del 2), la competencia tres, los precios su alto fijo, VIP uno.
  assert.deepEqual(carriles.map((c) => c.alto), [2 * MEDIDAS.renglon + 8, 3 * MEDIDAS.renglon + 8, MEDIDAS.altoPrecios + 16, MEDIDAS.renglon + 8])
  assert.equal(carriles[0].arranque, MEDIDAS.eje + 6)
  for (let i = 1; i < carriles.length; i++) assert.equal(carriles[i].arranque, carriles[i - 1].arranque + carriles[i - 1].alto + MEDIDAS.entre)
  assert.equal(alto, carriles[3].arranque + carriles[3].alto + MEDIDAS.entre)
  assert.ok(carriles[2].precios && !carriles[2].renglones && carriles[0].renglones && !carriles[0].precios)
  // En el celular, cada carril suma el renglón de su nombre.
  const celular = ubicarCarriles(['vip'], MES_DE_EJEMPLO.eventos, true)
  assert.equal(celular.carriles[0].rotulo, MEDIDAS.rotulo)
  assert.equal(celular.carriles[0].alto, MEDIDAS.rotulo + MEDIDAS.renglon + 8)
  // Sin fuentes, igual hay lugar para el eje.
  assert.deepEqual(ubicarCarriles([], [], false), { carriles: [], alto: MEDIDAS.eje + 40 })
})

prueba('las fuentes son las que trajo el servidor, y ocultar una no cambia los colores de las demás', () => {
  assert.deepEqual(fuentesDe(MES_DE_EJEMPLO), ['calendario', 'competencia', 'precios', 'vip'])
  assert.deepEqual(fuentesDe({ fuentes: { vip: { eventos: 0, estado: 'ok' }, calendario: { eventos: 0, estado: 'ok' } } }), ['calendario', 'vip'])
  const sinPrecios = visibles(MES_DE_EJEMPLO.eventos, new Set<Fuente>(['precios']))
  assert.ok(sinPrecios.every((e) => e.fuente !== 'precios') && sinPrecios.length === MES_DE_EJEMPLO.eventos.length - 2)
  // El color es de la fuente (un Record fijo), no del lugar: el componente lo toma de la fuente de cada evento.
  const el = leer('components/clientes-vip/ElMes.tsx')
  assert.ok(el.includes('PINTURA[c.f].relleno') && el.includes('PINTURA[e.fuente].fondo') && !/PINTURA\[i\]/.test(el))
})

prueba('el resumen de cada fuente (lo que dice su tarjeta)', () => {
  const e = MES_DE_EJEMPLO.eventos
  assert.deepEqual(resumenDeFuente('calendario', e), { fuente: 'calendario', n: 3, tipos: [{ tipo: 'ACTIVIDADES TACTICAS', n: 2 }, { tipo: 'MEGA EVENTO', n: 1 }] })
  assert.deepEqual(resumenDeFuente('competencia', e), { fuente: 'competencia', n: 3, cadenas: 3, fuertes: 1 })
  assert.deepEqual(resumenDeFuente('precios', e), { fuente: 'precios', n: 2, cambios: 3563, suben: 395, bajan: 3168 })
  assert.deepEqual(resumenDeFuente('vip', e), { fuente: 'vip', n: 1, medidas: 1, esperando: 0, recibieron: 400 })
  assert.deepEqual(resumenDeFuente('vip', []), { fuente: 'vip', n: 0, medidas: 0, esperando: 0, recibieron: 0 })
})

prueba('la lista: las campañas, la más fuerte primero; lo demás por fecha; las primeras a la vista y la elegida siempre', () => {
  assert.deepEqual(ordenDeLaLista('competencia', MES_DE_EJEMPLO.eventos).map((x) => x.id), ['competencia:geant', 'competencia:disco', 'competencia:tata'])
  assert.deepEqual(ordenDeLaLista('calendario', MES_DE_EJEMPLO.eventos).map((x) => x.id), ['calendario:mega', 'calendario:fyv', 'calendario:fyv2'])
  assert.equal(A_LA_VISTA, 10)
  assert.equal(aLaVista(3, false, false), true)
  assert.equal(aLaVista(12, false, false), false)
  assert.equal(aLaVista(12, true, false), true)
  assert.equal(aLaVista(40, false, true), true)
})

prueba('los textos chicos: las fechas, los productos (o «sin productos») y lo que lee el lector de pantalla', () => {
  const dic = new Intl.DateTimeFormat('es', { month: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(2026, 11, 15)))
  assert.equal(textoDeFechas('2026-12-03', '2026-12-08', 'es'), `3–8 ${dic}`)
  assert.equal(textoDeFechas('2026-12-25', '2026-12-25', 'es'), `25 ${dic}`)
  assert.ok(textoDeFechas('2026-12-03', '2026-12-03', 'en').startsWith('3 '))
  assert.equal(productosEnUnaLinea({ productos: [], productos_total: 0 }), null)
  assert.deepEqual(productosEnUnaLinea({ productos: [], productos_total: 12 }), { nombres: [], mas: 12 })
  assert.deepEqual(productosEnUnaLinea({ productos: [{ nombre: 'Refresco 2 L', nota: '$ 129 → $ 99' }, { nombre: 'Agua 1 L', nota: null }], productos_total: 5 }),
    { nombres: ['Refresco 2 L ($ 129 → $ 99)', 'Agua 1 L'], mas: 3 })
  assert.equal(resumenParaLeer('Diciembre 2026', [{ nombre: 'Calendario', n: 3 }, { nombre: 'Precios', n: 2 }]), 'Diciembre 2026: Calendario 3, Precios 2')
})

prueba('los colores de las fuentes son los cuatro primeros de la paleta de dataviz, en su orden, y pasan en oscuro', () => {
  assert.deepEqual([...FUENTES], ['calendario', 'competencia', 'precios', 'vip'])
  // Los mismos de las partes de una barra (Tablero.tsx, COLORES_DE_LAS_PARTES), en el mismo orden.
  const tablero = leer('components/clientes-vip/Tablero.tsx')
  const el = leer('components/clientes-vip/ElMes.tsx')
  let desde = 0
  for (const f of FUENTES) {
    const { claro, oscuro } = COLOR_DE_FUENTE[f]
    const enLaBarra = tablero.indexOf(`bg-[${claro}] dark:bg-[${oscuro}]`, desde)
    assert.ok(enLaBarra >= 0, f)
    desde = enLaBarra
    // El componente pinta con esos mismos (el fondo y el relleno del dibujo).
    assert.ok(el.includes(`bg-[${claro}] dark:bg-[${oscuro}]`) && el.includes(`fill-[${claro}] dark:fill-[${oscuro}]`), f)
  }
  // En oscuro, 3:1 o más contra la tarjeta (#0f172a); entre vecinas, se distinguen también con daltonismo (ΔE ≥ 8).
  const oscuros = FUENTES.map((f) => COLOR_DE_FUENTE[f].oscuro)
  for (const c of oscuros) assert.ok(contraste(c, '#0f172a') >= 3, c)
  for (let i = 1; i < oscuros.length; i++) {
    assert.ok(distancia(oscuros[i - 1], oscuros[i]) >= 15, `${oscuros[i - 1]}-${oscuros[i]}`)
    for (const v of ['protan', 'deutan'] as const) assert.ok(distancia(oscuros[i - 1], oscuros[i], v) >= 8, `${oscuros[i - 1]}-${oscuros[i]} ${v}`)
  }
  // En claro, el aqua y el amarillo quedan abajo de 3:1 contra la tarjeta: por eso van siempre con su nombre escrito (la
  // tarjeta de la fuente y el rótulo del carril) y con la lista de abajo.
  assert.ok(contraste(COLOR_DE_FUENTE.precios.claro, '#ffffff') < 3 && contraste(COLOR_DE_FUENTE.vip.claro, '#ffffff') < 3)
  assert.ok(el.includes('t(`clientesVip.elMes.fuente.${c.f}`)') && el.includes('<Muestra fuente={fuente} />'))
})

type Nodo = { [k: string]: Nodo | string }
const idioma = (i: string) => JSON.parse(leer(`lib/locales/${i}.json`)) as Nodo
const claves = (n: Nodo, pre = ''): string[] => Object.entries(n).flatMap(([k, v]) => (typeof v === 'string' ? [`${pre}${k}`] : claves(v, `${pre}${k}.`)))

prueba('los textos de El mes están en es, en y pt, con las mismas claves, y nada fijo en castellano en la pantalla', () => {
  const [es, en, pt] = ['es', 'en', 'pt'].map((i) => (idioma(i).clientesVip as Nodo).elMes as Nodo)
  const k = claves(es).sort()
  assert.deepEqual(claves(en).sort(), k)
  assert.deepEqual(claves(pt).sort(), k)
  for (const f of FUENTES) for (const n of [es, en, pt]) {
    for (const grupo of ['fuente', 'fuenteLarga', 'unidad']) assert.ok(((n[grupo] as Nodo)[f] as string).length > 2, `${grupo}.${f}`)
  }
  for (const c of CANALES) for (const n of [es, en, pt]) assert.ok(typeof (n.canal as Nodo)[c] === 'string', c)
  // Las frases largas, traducidas (no copiadas).
  for (const x of ['ayuda', 'ayudaCategorias', 'filtroNoAplica', 'noSeTrajo']) assert.equal(new Set([es[x], en[x], pt[x]]).size, 3, x)
  // Cada clave que usa el componente existe.
  const el = leer('components/clientes-vip/ElMes.tsx')
  for (const m of el.matchAll(/t\("clientesVip\.elMes\.([\w.]+)"/g)) assert.ok(k.includes(m[1]), m[1])
  for (const fijo of ['"Calendario"', '>Calendario<', 'Sin productos', 'Sin categoría', 'Ver en la web', 'Esperando el mes']) {
    assert.ok(!el.includes(fijo), fijo)
  }
  // La herramienta en el menú, con su nombre corto (entra en el celular).
  for (const i of ['es', 'en', 'pt']) {
    const h = (idioma(i).clientesVip as Nodo).herramientas as Nodo
    assert.ok(((h.nombre as Nodo)['el-mes'] as string).length <= 13 && ((h.paraQue as Nodo)['el-mes'] as string).length > 20, i)
  }
})

prueba('la página de El mes dibuja la herramienta y nada más, y pide el mes al servidor', () => {
  const pagina = leer('app/(dashboard)/clientes-vip/el-mes/page.tsx')
  assert.ok(pagina.includes('<ElMes />') && pagina.includes('useAncla(true)'))
  const api = leer('lib/api.ts')
  assert.ok(api.includes('api.get<ElMesVip>("/ecosistema/mes", { params: { mes }'))
  const el = leer('components/clientes-vip/ElMes.tsx')
  // Mientras llega otro mes, se ve el de antes más tenue (sin saltos); el gráfico tiene su texto para el lector de
  // pantalla y la lista es su tabla.
  assert.ok(el.includes('opacity-60') && el.includes('aria-busy={viejo}') && el.includes('role="img"'))
  assert.ok(el.includes('aria-pressed={!oculta}'))
})

console.log(`El mes de Clientes VIP: ${pasaron} pruebas en verde`)
