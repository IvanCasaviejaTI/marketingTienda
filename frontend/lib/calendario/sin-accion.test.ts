/**
 * Las tarjetas sin acción (lib/calendario/sin-accion.ts).
 *
 *     npm run test:calendario
 */
import { destinoDeAvisoSinAccion, esSinAccion } from './sin-accion'
import { tiposParaElegir } from './tipos-de-tarea'

let fallos = 0
function ok(nombre: string, cond: boolean) {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}`) }
}

console.log('Sin acción')
ok('la de Tienda Inglesa', esSinAccion('sin-accion-tienda_inglesa'))
ok('una acción común no', !esSinAccion('br-ciberlunes'))
ok('sin id no', !esSinAccion(null) && !esSinAccion(''))
ok('el aviso lleva a la tarjeta', destinoDeAvisoSinAccion('sin-accion-redexpres:ta-123') === '/entregas?tarea=ta-123')
ok('el de una acción común no cambia', destinoDeAvisoSinAccion('br-1:ta-123') === null)
ok('sin tarea no hay a dónde', destinoDeAvisoSinAccion('sin-accion-redexpres') === null)

console.log('Qué se ofrece para elegir (H-182)')
const tipos = [{ clave: 'banners' }, { clave: 'redes' }, { clave: 'otro' }]
const claves = (l: { clave: string }[] | null) => (l ?? []).map(t => t.clave).join(',')
ok('sin acción no va «Otro»', claves(tiposParaElegir(tipos, true)) === 'banners,redes')
ok('en una acción sí', claves(tiposParaElegir(tipos, false)) === 'banners,redes,otro')
ok('sin la lista todavía, nada', tiposParaElegir(null, true) === null)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
