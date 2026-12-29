/**
 * Pruebas de lib/precios/cambios.ts (los productos que cambiaron de precio,
 * 07/12/2026).
 *
 *     npm run test:precios
 */
import {
  alReactivar, cambioDeMoneda, cambioDesde, destinoDelAviso, diaCorto, diaDelLink, diaUy, primero, rangoDelAviso,
} from './cambios'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

console.log('El día es el de Uruguay')
igual('mediodía', diaUy('2026-12-07T15:00:00+00:00'), '2026-12-07')
igual('las 23:30 del 7 en Montevideo son las 2:30 del 8 en Greenwich', diaUy('2026-12-08T02:30:00Z'), '2026-12-07')
igual('las 0:10 del 8 en Montevideo', diaUy('2026-12-08T03:10:00Z'), '2026-12-08')
igual('una fecha rota', diaUy('nada'), null)

console.log('El día del link')
igual('un día', diaDelLink('2026-12-07'), '2026-12-07')
igual('cualquier otra cosa no', diaDelLink('<script>'), null)
igual('sin nada', diaDelLink(null), null)
igual('para mostrar', diaCorto('2026-12-07'), '07/12')

console.log('Qué cambió desde ese día')
const hoy = '2026-12-07'
const bajo = { precio_actual: 90, moneda: 'UYU', antes: { precio: 100, moneda: 'UYU', desde: '2026-12-07T10:05:00+00:00' } }
igual('bajó hoy', cambioDesde(bajo, hoy), true)
igual('cambió ayer: no', cambioDesde({ ...bajo, antes: { ...bajo.antes, desde: '2026-12-06T21:00:00+00:00' } }, hoy), false)
igual('cambió anoche tarde (día 6 en Uruguay): no', cambioDesde({ ...bajo, antes: { ...bajo.antes, desde: '2026-12-07T02:59:00Z' } }, hoy), false)
igual('el link de ayer también lo incluye', cambioDesde(bajo, '2026-12-06'), true)
igual('sin precio anterior', cambioDesde({ precio_actual: 90, moneda: 'UYU', antes: null }, hoy), false)
igual('ya no está cargado', cambioDesde({ ...bajo, precio_actual: null }, hoy), false)
igual('mismo precio, otra moneda', cambioDesde({ precio_actual: 100, moneda: 'USD', antes: { precio: 100, moneda: 'UYU', desde: '2026-12-07T10:00:00Z' } }, hoy), true)
igual('mismo precio y moneda', cambioDesde({ ...bajo, precio_actual: 100 }, hoy), false)

console.log('El aviso único de la campanita')
igual('sus productos', rangoDelAviso('120-4580'), { de: 120, hasta: 4580 })
igual('uno solo', rangoDelAviso('7-7'), { de: 7, hasta: 7 })
igual('cualquier otra cosa no', [null, undefined, '', '7', '0-5', '9-3', '1-2-3', '1-<b>'].map(rangoDelAviso), Array(8).fill(null))
igual('lleva a su lista', destinoDelAviso('120-4580'), '/precios/listas/cambios?aviso=120-4580')
igual('sin la referencia, a las listas', destinoDelAviso(null), '/precios/listas')

console.log('Cambio de moneda')
igual('de pesos a dólares', cambioDeMoneda('UYU', 'USD'), true)
igual('la misma', cambioDeMoneda('USD', 'USD'), false)
igual('sin el dato, la misma', [cambioDeMoneda(undefined, 'USD'), cambioDeMoneda('UYU', null)], [false, false])

console.log('Primero los que cambiaron, sin desordenar el resto')
igual('orden', primero([1, 2, 3, 4, 5, 6], (n) => n % 3 === 0), [3, 6, 1, 2, 4, 5])
igual('ninguno', primero([1, 2], () => false), [1, 2])

// Reactivar una lista finalizada sin querer (08/12/2026).
const elOcho = new Date('2026-12-08T15:00:00Z')
igual('sin fecha de fin, solo se activa', alReactivar(null, elOcho), { estado: 'activa' })
igual('con la fecha de fin por delante, la conserva', alReactivar('2026-12-31', elOcho), { estado: 'activa' })
igual('si vence hoy, todavía no pasó', alReactivar('2026-12-08', elOcho), { estado: 'activa' })
igual('si ya pasó, queda sin límite (si no, se finaliza sola esa noche)', alReactivar('2026-12-05', elOcho),
  { estado: 'activa', fecha_fin: null })
igual('el día es el de Uruguay', alReactivar('2026-12-07', new Date('2026-12-08T02:30:00Z')), { estado: 'activa' })

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
