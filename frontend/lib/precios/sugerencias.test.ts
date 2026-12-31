/**
 * Pruebas de lib/precios/sugerencias.ts (lo que la base viva propone en Productos relacionados, 31/12/2026).
 *
 *     npm run test:precios
 */
import {
  conLasQueLlegaron, diaCompleto, diaYMesUy, origen, paraGuardar, relacionesParaPedir, sinSugerencia,
  type SugerenciaDeLaBase,
} from './sugerencias'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

function sugerencia(id: string, extra: Partial<SugerenciaDeLaBase> = {}): SugerenciaDeLaBase {
  return {
    id, tienda: 'Ta-Ta', nombre: 'Coca Cola Retornable 2 L', marca: 'Coca-Cola', sku: '6087', barcode: null,
    url: 'https://www.tata.com.uy/coca-6087/p', imagen: 'https://img/6087.jpg', precio: 165, precio_lista: null,
    moneda: 'UYU', visto_en: '2026-12-30T15:00:00+00:00', disponible: 'si', precio_sin_cambios_desde: '2026-12-20',
    quien: 'ia', fecha: '2026-12-30T15:00:00+00:00', por_que: 'mismo código', como: 'ia', ...extra,
  }
}

console.log('las fechas, en Montevideo')
// 31/12 a las 01:30 UTC todavía es el 30/12 en Montevideo.
igual('el día de Montevideo, no el UTC', diaYMesUy('2026-12-31T01:30:00+00:00'), '30/12')
igual('de día', diaYMesUy('2026-12-31T15:00:00Z'), '31/12')
igual('sin fecha', diaYMesUy(null), null)
igual('una que no se entiende', diaYMesUy('ayer'), null)
igual('un día entero no se corre de zona', diaCompleto('2026-12-20'), '20/12/2026')
igual('un día que no es día', diaCompleto('2026-12'), null)

console.log('de dónde salió')
igual('de una búsqueda', origen({ quien: 'ia', fecha: '2026-12-30T15:00:00Z' }),
  { clave: 'precios.relacionados.base.deBusqueda', fecha: '30/12' })
igual('de una persona', origen({ quien: 'persona', fecha: '2026-12-29T15:00:00Z' }),
  { clave: 'precios.relacionados.base.dePersona', fecha: '29/12' })
igual('sin fecha', origen({ quien: 'ia', fecha: null }), { clave: 'precios.relacionados.base.deBusquedaSinFecha', fecha: null })

console.log('lo que se guarda')
igual('la de Valentina entra como suya', paraGuardar(sugerencia('Ta-Ta:6087')), {
  tienda: 'Ta-Ta', nombre: 'Coca Cola Retornable 2 L', precio: 165, precio_lista: null, moneda: 'UYU', sku: '6087',
  barcode: null, marca: 'Coca-Cola', url: 'https://www.tata.com.uy/coca-6087/p', imagen: 'https://img/6087.jpg',
  como: 'ia', ia: true, por_que: 'mismo código',
})
const dePersona = paraGuardar(sugerencia('Ta-Ta:6087', { quien: 'persona', como: 'a_mano' }))
igual('la de una persona entra a mano y sin lo de Valentina', [dePersona.como, dePersona.ia], ['a_mano', null])

console.log('la vista')
igual('las relaciones a pedir, sin repetir y en orden', relacionesParaPedir([12, 3, 7, 3]), '3,7,12')
igual('ninguna', relacionesParaPedir([]), '')
const antes = { '1': [sugerencia('a')], '2': [sugerencia('b')], '9': [sugerencia('c')] }
igual('las pedidas quedan como llegaron; las otras, como estaban',
  Object.fromEntries(Object.entries(conLasQueLlegaron(antes, '1,2', { '2': [sugerencia('d')] })).map(([k, v]) => [k, v.map((s) => s.id)])),
  { '1': [], '2': ['d'], '9': ['c'] })
igual('sacar una', sinSugerencia({ '1': [sugerencia('a'), sugerencia('b')] }, 1, 'a')['1'].map((s) => s.id), ['b'])
igual('sacar de una relación sin nada no cambia nada', sinSugerencia(antes, 5, 'a') === antes, true)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nsugerencias: todo bien')
