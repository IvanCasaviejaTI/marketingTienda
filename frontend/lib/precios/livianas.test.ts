/**
 * Pruebas de lib/precios/livianas.ts (los productos de una lista se bajan al
 * abrirla, 09/12/2026).
 *
 *     npm run test:precios
 */
import {
  cantidadDeProductos, cantidadDeRelaciones, cuantosCambiaron, cuantosDistintos, indiceDeSeguidos, listasConLoBuscado,
  listasQueLoSiguen, relacionesQueCoinciden, separarListas, tieneSinRelacion, type ResultadoDeBusqueda, type Seguido,
} from './livianas'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

const hoy = '2026-12-07'
const cambio = { precio: 100, moneda: 'UYU', desde: '2026-12-07T10:05:00+00:00' }
const it = (id: number, relacion_id: number | null, antes: typeof cambio | null = null, precio_actual: number | null = 90) =>
  ({ id, relacion_id, nombre: `Producto ${id}`, tienda: 'Ta-Ta', precio_actual, moneda: 'UYU', antes })
const rel = (id: number, ti_nombre: string) => ({ id, codigo: `R-${String(id).padStart(6, '0')}`, ti_sku: String(1000 + id), ti_nombre })

console.log('Lo que llega del servidor')
{
  const liviana = { id: 1, estado: 'activa', cantidad_items: 25000, cantidad_relaciones: 10000, items_sin_relacion: 3 }
  const entera = { id: 2, estado: 'activa', items: [it(1, 7), it(2, null)], relaciones: [rel(7, 'Café')] }
  const { listas, productos } = separarListas<{ id: number; estado: string }, ReturnType<typeof it>, ReturnType<typeof rel>>([
    liviana, entera,
  ])
  igual('la liviana, como viene', listas[0], liviana)
  igual('la entera (un servidor de antes), con su resumen contado', listas[1],
    { id: 2, estado: 'activa', cantidad_items: 2, cantidad_relaciones: 1, items_sin_relacion: 1 })
  igual('y sus productos ya bajados', Object.keys(productos), ['2'])
  igual('sin productos colgando de la lista', 'items' in listas[1], false)
}

console.log('El encabezado de una lista cerrada')
{
  const lista = { id: 4, estado: 'activa', cantidad_items: 25000, cantidad_relaciones: 10000, items_sin_relacion: 0 }
  igual('cerrada: lo que contó el servidor', [cantidadDeProductos(lista), cantidadDeRelaciones(lista), tieneSinRelacion(lista)],
    [25000, 10000, false])
  const bajados = { items: [it(1, 7), it(2, null)], relaciones: [rel(7, 'Café')] }
  igual('bajada: lo que tiene ahora (después de sacar uno, al día)',
    [cantidadDeProductos(lista, bajados), cantidadDeRelaciones(lista, bajados), tieneSinRelacion(lista, bajados)], [2, 1, true])
}

console.log('Lo que cambió desde el día del link')
{
  const lista = { id: 4, estado: 'activa', avisos: true, avisos_relaciones: { '8': false } }
  const bajados = { items: [it(1, 7, cambio), it(2, 8, cambio), it(3, null), it(4, null, cambio, null)] }
  igual('bajada: los que cambiaron y se avisaron', cuantosCambiaron(lista, bajados, hoy, { '4': 99 }), 1)
  igual('cerrada: lo que contó el servidor', cuantosCambiaron(lista, null, hoy, { '4': 3 }), 3)
  igual('cerrada y el servidor no dijo nada', cuantosCambiaron(lista, null, hoy, null), 0)
  igual('sin link, ninguno', cuantosCambiaron(lista, bajados, null, { '4': 3 }), 0)
  igual('finalizada, ninguno', cuantosCambiaron({ ...lista, estado: 'finalizada' }, null, hoy, { '4': 3 }), 0)
}

console.log('Productos con otra campanita que la de la lista')
{
  const lista = { avisos: true, avisos_relaciones: { '7': false, '9': true } }
  igual('cerrada: lo que eligió', cuantosDistintos(lista), 1)
  igual('bajada: igual que distintosDeLaLista', cuantosDistintos(lista, { relaciones: [{ id: 7 }, { id: 9 }] }), 1)
  igual('apagada la lista, los prendidos', cuantosDistintos({ avisos: false, avisos_relaciones: { '7': false, '9': true } }), 1)
  igual('sin elegir nada', cuantosDistintos({}), 0)
}

console.log('El buscador: se abren las listas con lo buscado')
{
  const servidor: ResultadoDeBusqueda = { q: 'cafe', listas: [{ id: 1, relaciones: [5, 6], items: [50] }, { id: 2, relaciones: [7], items: [] }] }
  const bajada = { relaciones: [rel(7, 'Té verde')], items: [it(70, 7)] }
  const listas = [{ id: 1, bajados: null }, { id: 2, bajados: bajada }, { id: 3, bajados: null }]
  igual('sin bajar: lo que dijo el servidor; bajada: lo que tiene ahora', [...listasConLoBuscado('cafe', servidor, listas)], [1])
  igual('bajada y con lo buscado, aunque el servidor no conteste', [...listasConLoBuscado('té', null, listas)], [2])
  igual('sin buscar nada, ninguna', [...listasConLoBuscado('  ', servidor, listas)], [])
  igual('cuántas tiene una sin bajar', [relacionesQueCoinciden(1, servidor), relacionesQueCoinciden(3, servidor)], [2, 0])
  igual('sin respuesta, ninguna', relacionesQueCoinciden(1, null), 0)
}

console.log('La estrellita de Buscar precios')
{
  const seguidos: Seguido[] = [
    { watchlist_id: 1, tienda: 'Ta-Ta', sku: '6087', nombre: 'Coca Cola 2 L', sucursal_id: 'tatauymontevideo' },
    { watchlist_id: 2, tienda: 'Ta-Ta', sku: '6087', nombre: 'Coca Cola 2 L', sucursal_id: 'tatauymontevideo' },
    { watchlist_id: 3, tienda: 'Ta-Ta', sku: '6087', nombre: 'Coca Cola 2 L', sucursal_id: 'tatauycanelones' },
    { watchlist_id: 4, tienda: 'DIMM', sku: null, nombre: '  Yerba Canarias 1 Kg ', sucursal_id: null },
  ]
  // El criterio de siempre (WatchlistsContext): la misma cadena y sucursal; el código o, sin código, el nombre.
  const coincide = (s: Seguido, p: { tienda: string; sku: string | null; nombre: string; sucursal_id?: string | null }) =>
    s.tienda === p.tienda && (s.sucursal_id ?? null) === (p.sucursal_id ?? null) &&
    (p.sku ? s.sku === p.sku : s.nombre.trim().toLowerCase() === p.nombre.trim().toLowerCase())
  const indice = indiceDeSeguidos(seguidos)
  const productos = [
    { tienda: 'Ta-Ta', sku: '6087', nombre: 'otro nombre', sucursal_id: 'tatauymontevideo' },
    { tienda: 'Ta-Ta', sku: '6087', nombre: 'Coca Cola 2 L', sucursal_id: 'tatauycanelones' },
    { tienda: 'Ta-Ta', sku: '6087', nombre: 'Coca Cola 2 L', sucursal_id: null },
    { tienda: 'DIMM', sku: null, nombre: 'yerba canarias 1 kg', sucursal_id: null },
    { tienda: 'DIMM', sku: null, nombre: 'yerba canarias 1 kg', sucursal_id: '' },
    { tienda: 'Ta-Ta', sku: null, nombre: 'COCA COLA 2 L ', sucursal_id: 'tatauymontevideo' },
    { tienda: 'Disco', sku: '6087', nombre: 'Coca Cola 2 L', sucursal_id: 'tatauymontevideo' },
  ]
  for (const p of productos) {
    const esperado = seguidos.filter((s) => coincide(s, p)).map((s) => s.watchlist_id)
    igual(`${p.tienda} ${p.sku ?? p.nombre} ${p.sucursal_id}`, [...listasQueLoSiguen(indice, p)], esperado)
  }
}

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nlivianas: todo bien')
