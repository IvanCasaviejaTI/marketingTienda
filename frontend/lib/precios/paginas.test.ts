/**
 * Pruebas de lib/precios/paginas.ts (una lista relacionada se mira por
 * páginas, 09/12/2026) y del contrato con el servidor: paginas.contrato.json
 * tiene una lista chica y lo que la pantalla mostraba con ella entera
 * (relacionesALaVista y cadenasDeLaLista). Acá se comprueba que la pantalla
 * sigue mostrando eso; backend/tests/test_lista_por_paginas.py, que el
 * servidor muestra lo mismo por páginas.
 *
 *     npm run test:paginas (y con test:externos, en el CI)
 *     REGENERAR_CONTRATO=1 npm run test:paginas   (vuelve a escribir lo esperado)
 */
import * as fs from 'fs'
import * as path from 'path'
import { cambioAvisado } from './avisos'
import {
  POR_PAGINA, POR_PEDIDO, cadenasDeLaBarra, claveDeLaVista, paginasDe, pedidoDe, pedidoDeLaVista, todasLasPaginas,
  type CadenaDeLaLista,
} from './paginas'
import {
  agruparPorRelacion, cadenasDeLaLista, filasDeRelaciones, ORDENES_DE_RELACIONES, relacionesALaVista, VISTA_DE_SIEMPRE,
  type OrdenRelaciones, type RangoCoincidencia, type VistaRelaciones,
} from './relacionados'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

// ── El contrato ──────────────────────────────────────────────────────────────

interface Antes { precio: number; moneda: string; desde: string | null }
interface Item {
  id: number; relacion_id: number | null; tienda: string; nombre: string; coincidencia: number | null
  precio_actual: number | null; moneda: string; antes: Antes | null
}
interface Caso {
  q: string; rangos: RangoCoincidencia[]; orden: OrdenRelaciones; cadenas: string[]; cambios: string | null
  avisos: boolean; ids?: number[]
}
interface Contrato {
  _que_es: string
  lista: { avisos: boolean; avisos_relaciones: Record<string, boolean> }
  relaciones: { id: number; ti_sku: string; ti_nombre: string }[]
  items: Item[]
  casos: Caso[]
  cadenas: { tienda: string; productos: number }[]
  items_por_cadena: Record<string, number>
  sueltos: number[]
}

const RUTA = path.join(__dirname, '..', '..', 'lib', 'precios', 'paginas.contrato.json')
const contrato = JSON.parse(fs.readFileSync(RUTA, 'utf8')) as Contrato
const codigo = (id: number) => `R-${String(id).padStart(6, '0')}`
const relaciones = contrato.relaciones.map((r) => ({ ...r, codigo: codigo(r.id) }))
const items = contrato.items

/** «{codigo:6}» es el código de la relación 6 y «{r:6}», «r 6» (con su número
 *  de acá; el servidor pone el suyo). */
function conCodigos(q: string, numero: (id: number) => number): string {
  return q.replace(/\{codigo:(\d+)\}/g, (_, n) => codigo(numero(Number(n)))).replace(/\{r:(\d+)\}/g, (_, n) => `r ${numero(Number(n))}`)
}

const BUSQUEDAS = ['cafe', 'CAFÉ molido', 'conaprole', 'disco', 'ta-ta', 'hornimans te', '{codigo:6}', '{r:14}', '0934888',
  '934888', 'R-0934888', 'R-999999999', 'zzz', '  ', 'maná', 'gomes', 'macro mercado']

/** Las formas de ver la lista que se comprueban (también del lado del servidor). */
function lasDeSiempre(): Caso[] {
  const base: Caso = { q: '', rangos: [], orden: 'como_siempre', cadenas: [], cambios: null, avisos: true }
  const salida: Caso[] = []
  const rangos: RangoCoincidencia[][] = [[], ['baja'], ['media', 'alta'], ['baja', 'media', 'alta']]
  for (const r of rangos) {
    for (const orden of ORDENES_DE_RELACIONES) {
      for (const cadenas of [[], ['Disco'], ['Ta-Ta', 'Geant'], ['Kinko']]) {
        for (const cambios of [null, '2026-12-07']) salida.push({ ...base, rangos: r, orden, cadenas, cambios })
      }
    }
  }
  for (const q of BUSQUEDAS) {
    salida.push({ ...base, q })
    salida.push({ ...base, q, rangos: ['media', 'alta'], orden: 'baja_primero', cadenas: ['Disco', 'Ta-Ta'], cambios: '2026-12-07' })
  }
  for (const cambios of ['2026-12-06', '2026-12-07', '2026-12-08']) {
    for (const avisos of [true, false]) {
      for (const orden of ['como_siempre', 'alta_primero'] as OrdenRelaciones[]) salida.push({ ...base, cambios, avisos, orden })
    }
  }
  return salida
}

/** Lo que mostraba la pantalla con la lista entera. */
function aLaVista(caso: Caso): number[] {
  const lista = { avisos: caso.avisos, avisos_relaciones: contrato.lista.avisos_relaciones }
  const vista: VistaRelaciones = { rangos: caso.rangos, orden: caso.orden, cadenas: caso.cadenas }
  const dia = caso.cambios
  return relacionesALaVista(relaciones, agruparPorRelacion(items), conCodigos(caso.q, (n) => n), vista,
    dia ? (pares) => pares.some((it) => cambioAvisado(lista, it, dia)) : undefined).map((r) => r.id)
}

const casos = lasDeSiempre().map((c) => ({ ...c, ids: aLaVista(c) }))
const cadenas = cadenasDeLaLista(items)
const itemsPorCadena: Record<string, number> = {}
for (const it of items) itemsPorCadena[it.tienda] = (itemsPorCadena[it.tienda] ?? 0) + 1
const sueltos = items.filter((it) => it.relacion_id == null).map((it) => it.id)

if (process.env.REGENERAR_CONTRATO) {
  const linea = (x: unknown) => JSON.stringify(x)
  const lista = (xs: unknown[]) => `[\n${xs.map((x) => `    ${linea(x)}`).join(',\n')}\n  ]`
  fs.writeFileSync(RUTA, `{
  "_que_es": ${linea(contrato._que_es)},
  "lista": ${linea(contrato.lista)},
  "relaciones": ${lista(contrato.relaciones)},
  "items": ${lista(contrato.items)},
  "casos": ${lista(casos)},
  "cadenas": ${linea(cadenas)},
  "items_por_cadena": ${linea(itemsPorCadena)},
  "sueltos": ${linea(sueltos)}
}
`)
  Object.assign(contrato, JSON.parse(fs.readFileSync(RUTA, 'utf8')))
  console.log(`contrato regenerado: ${casos.length} casos`)
}

console.log('El contrato: lo que mostraba la pantalla con la lista entera')
const sinLoEsperado = (c: Caso) => ({ ...c, ids: undefined })
igual('los mismos casos que el contrato', contrato.casos.map(sinLoEsperado), casos.map(sinLoEsperado))
let distintos = 0
for (const [i, c] of casos.entries()) {
  if (JSON.stringify(contrato.casos[i]?.ids) !== JSON.stringify(c.ids)) {
    distintos++
    igual(`caso ${i}: ${JSON.stringify(sinLoEsperado(c))}`, c.ids, contrato.casos[i]?.ids)
  }
}
igual(`los ${casos.length} casos dan lo mismo que antes`, distintos, 0)
igual('las cadenas de la barra', cadenas, contrato.cadenas)
igual('los productos de cada cadena', itemsPorCadena, contrato.items_por_cadena)
igual('los que no tienen producto de Tienda', sueltos, contrato.sueltos)
// Que el contrato tenga de todo: algunos casos vacíos, otros enteros, y el orden cambie.
const conAlgo = casos.filter((c) => c.ids.length > 0 && c.ids.length < relaciones.length).length
igual('casos con algunos productos (ni ninguno ni todos)', conAlgo > casos.length / 3, true)
igual('con el link de los cambios, primero los que cambiaron', aLaVista({ ...casos[0], cambios: '2026-12-07' }).slice(0, 4),
  [1, 10, 17, 24])

// ── Lo que se le pide al servidor ────────────────────────────────────────────

console.log('Lo que se le pide al servidor')
{
  igual('sin nada, nada', pedidoDeLaVista('  ', VISTA_DE_SIEMPRE, null), {})
  igual('con todo', pedidoDeLaVista(' café molido ', { rangos: ['media', 'alta'], orden: 'baja_primero', cadenas: ['Disco', 'Ta-Ta'] },
    '2026-12-07'), { q: 'café molido', rangos: 'media,alta', orden: 'baja_primero', cadenas: 'Disco,Ta-Ta', cambios: '2026-12-07' })
  const clave = claveDeLaVista('cafe', VISTA_DE_SIEMPRE, null)
  igual('la misma búsqueda con espacios, la misma clave', claveDeLaVista(' cafe ', VISTA_DE_SIEMPRE, null), clave)
  const otras = [
    claveDeLaVista('café', VISTA_DE_SIEMPRE, null),
    claveDeLaVista('cafe', { ...VISTA_DE_SIEMPRE, rangos: ['baja'] }, null),
    claveDeLaVista('cafe', { ...VISTA_DE_SIEMPRE, orden: 'alta_primero' }, null),
    claveDeLaVista('cafe', { ...VISTA_DE_SIEMPRE, cadenas: ['Disco'] }, null),
    claveDeLaVista('cafe', VISTA_DE_SIEMPRE, '2026-12-07'),
  ]
  igual('cualquier otra cosa, otra clave', new Set([clave, ...otras]).size, 6)
}

console.log('Las páginas de la pantalla y los pedidos al servidor')
{
  igual('de a 10, cinco por pedido', [POR_PAGINA, POR_PEDIDO], [10, 50])
  igual('páginas', [paginasDe(0), paginasDe(10), paginasDe(11), paginasDe(11722)], [1, 1, 2, 1173])
  igual('la 1', pedidoDe(1), { pedido: 1, desde: 0 })
  igual('la 5, del primer pedido', pedidoDe(5), { pedido: 1, desde: 40 })
  igual('la 6, del segundo', pedidoDe(6), { pedido: 2, desde: 0 })
  igual('la última de la lista grande', pedidoDe(1173), { pedido: 235, desde: 20 })
  // Recorrer las páginas de la pantalla con los pedidos da la lista en orden.
  const visibles = aLaVista({ ...casos[0], orden: 'baja_primero' })
  const porPedido = (n: number) => visibles.slice((n - 1) * POR_PEDIDO, n * POR_PEDIDO)
  const recorrido: number[] = []
  for (let p = 1; p <= paginasDe(visibles.length); p++) {
    const { pedido, desde } = pedidoDe(p)
    recorrido.push(...porPedido(pedido).slice(desde, desde + POR_PAGINA))
  }
  igual('página por página, la lista entera', recorrido, visibles)
}

console.log('La barra de cadenas con lo que cuenta el servidor')
{
  const delServidor: CadenaDeLaLista[] = Object.entries(itemsPorCadena).map(([tienda, n]) => ({
    tienda, items: n, productos: new Set(items.filter((it) => it.tienda === tienda && it.relacion_id != null).map((it) => it.relacion_id)).size,
  })).reverse()
  igual('igual que con la lista entera (sin la que solo tiene sueltos)', cadenasDeLaBarra(delServidor), cadenas)
  igual('Kinko tiene un producto, sin producto de Tienda', delServidor.find((c) => c.tienda === 'Kinko'), { tienda: 'Kinko', items: 1, productos: 0 })
}

// ── El Excel por partes ──────────────────────────────────────────────────────

/** Un servidor de mentira con la lista del contrato: la página `n` de a `porPagina`. */
function servidor(caso: Caso, porPagina: number, antesDeLa?: (pagina: number) => void) {
  return async (pagina: number) => {
    antesDeLa?.(pagina)
    const ids = aLaVista(caso)
    const deLaPagina = new Set(ids.slice((pagina - 1) * porPagina, pagina * porPagina))
    return {
      paginas: paginasDe(ids.length, porPagina),
      relaciones: relaciones.filter((r) => deLaPagina.has(r.id))
        .sort((a, b) => ids.indexOf(a.id) - ids.indexOf(b.id)),
      items: items.filter((it) => it.relacion_id != null && deLaPagina.has(it.relacion_id)),
    }
  }
}

const aExportar = (r: (typeof relaciones)[number]) => ({ ...r, ti_precio: 100, ti_oferta: null, ti_moneda: 'UYU', ti_gtin: null })
const comoItem = (it: Item) => ({ ...it, sku: `s${it.id}`, url: `https://cadena.uy/${it.id}`, sucursal_nombre: null })
const link = (sku: string) => `https://www.tiendainglesa.com.uy/.p?${sku}`

async function excel() {
  console.log('«Bajar relaciones (Excel)» por partes')
  for (const caso of [casos[0], { ...casos[0], orden: 'baja_primero' as OrdenRelaciones, cambios: '2026-12-07' },
    { ...casos[0], q: 'conaprole', rangos: ['media', 'alta'] as RangoCoincidencia[] }]) {
    const avance: string[] = []
    const { relaciones: rels, items: its } = await todasLasPaginas(servidor(caso, 4), (h, t) => avance.push(`${h}/${t}`))
    const visibles = aLaVista(caso)
    igual(`${JSON.stringify(caso.q)} ${caso.orden}: las mismas, en el mismo orden`, rels.map((r) => r.id), visibles)
    const deAntes = filasDeRelaciones(visibles.map((id) => aExportar(relaciones.find((r) => r.id === id)!)), items.map(comoItem), link)
    igual('las mismas filas que con la lista entera', filasDeRelaciones(rels.map(aExportar), its.map(comoItem), link), deAntes)
    igual('avisa cada parte', avance, Array.from({ length: paginasDe(visibles.length, 4) }, (_, i) => `${i + 1}/${paginasDe(visibles.length, 4)}`))
  }
  // Si mientras tanto se borra uno de la primera parte, el primero de la
  // segunda se corre a la primera: no sale dos veces.
  let borrado = false
  const quitar = contrato.relaciones[0].id
  const conBorrado = servidor(casos[0], 4, (pagina) => {
    if (pagina === 2 && !borrado) {
      borrado = true
      relaciones.splice(relaciones.findIndex((r) => r.id === quitar), 1)
    }
  })
  const { relaciones: rels } = await todasLasPaginas(conBorrado)
  igual('ninguno dos veces', rels.length, new Set(rels.map((r) => r.id)).size)
  relaciones.unshift({ ...contrato.relaciones[0], codigo: codigo(quitar) })
}

excel().then(() => {
  if (fallos) {
    console.log(`\n${fallos} prueba(s) fallaron`)
    process.exit(1)
  }
  console.log('\npaginas: todo bien')
})
