/**
 * Pruebas de lib/precios/avisos.ts (los avisos a elección, 08/12/2026).
 *
 *     npm run test:precios
 */
import {
  avisaElProducto, avisaLaLista, cambioAvisado, conAvisosDeLaLista, conAvisosDelProducto, distintosDeLaLista, type ConAvisos,
} from './avisos'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

console.log('Sin elegir nada, avisa (como siempre)')
igual('sin el dato del servidor', avisaLaLista({}), true)
igual('un producto sin elegir', avisaElProducto({}, 5), true)
igual('un producto de una lista de monitoreo', avisaElProducto({ avisos: false }, null), false)

console.log('Lo del producto manda sobre lo de la lista')
const apagada: ConAvisos = { avisos: false, avisos_relaciones: { '5': true } }
igual('la lista apagada', avisaLaLista(apagada), false)
igual('pero la Pepsi prendida', avisaElProducto(apagada, 5), true)
igual('el resto sigue a la lista', avisaElProducto(apagada, 6), false)
const prendida: ConAvisos = { avisos: true, avisos_relaciones: { '6': false } }
igual('la lista prendida y este producto no', [avisaElProducto(prendida, 6), avisaElProducto(prendida, 7)], [false, true])

console.log('Cuántos eligieron distinto (para decirlo al lado de la campanita)')
const relaciones = [{ id: 5 }, { id: 6 }, { id: 7 }]
igual('uno prendido en una lista apagada', distintosDeLaLista(apagada, relaciones), 1)
igual('lo que ya es igual que la lista no cuenta', distintosDeLaLista({ avisos: true, avisos_relaciones: { '5': true } }, relaciones), 0)
igual('de una relación que ya no está, tampoco', distintosDeLaLista({ avisos: true, avisos_relaciones: { '99': false } }, relaciones), 0)

console.log('Cambiar las campanitas (como lo guarda el servidor)')
igual('apagar la lista no toca lo de cada producto', conAvisosDeLaLista(prendida, false),
  { avisos: false, avisos_relaciones: { '6': false } })
igual('apagar un producto de una lista prendida', conAvisosDelProducto<ConAvisos>({ avisos: true }, 5, false),
  { avisos: true, avisos_relaciones: { '5': false } })
igual('volver a ponerlo igual que la lista: sigue a la lista', conAvisosDelProducto(prendida, 6, true),
  { avisos: true, avisos_relaciones: {} })
igual('prender uno en una lista apagada', conAvisosDelProducto<ConAvisos>({ avisos: false, avisos_relaciones: {} }, 7, true),
  { avisos: false, avisos_relaciones: { '7': true } })
igual('no cambia la lista original', prendida.avisos_relaciones, { '6': false })

console.log('El link de los cambios marca solo lo que avisó')
const hoy = '2026-12-07'
const bajo = { precio_actual: 90, moneda: 'UYU', relacion_id: 5, antes: { precio: 100, moneda: 'UYU', desde: '2026-12-07T10:05:00+00:00' } }
igual('cambió y avisa', cambioAvisado({}, bajo, hoy), true)
igual('cambió pero la lista está apagada', cambioAvisado({ avisos: false }, { ...bajo, relacion_id: null }, hoy), false)
igual('la lista apagada y el producto prendido', cambioAvisado(apagada, bajo, hoy), true)
igual('avisa pero no cambió desde ese día', cambioAvisado({}, { ...bajo, antes: null }, hoy), false)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\navisos: todo bien')
