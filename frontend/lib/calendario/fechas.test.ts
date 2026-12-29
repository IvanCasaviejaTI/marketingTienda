/**
 * "Hoy" es el día de Uruguay, no el de la computadora (lib/calendario/fechas.ts,
 * 03/12/2026, pedido de Ivan). Se corre con distintas zonas para comprobar que
 * da lo mismo en cualquier lado:
 *
 *     TZ=Asia/Tokyo npm run test:calendario
 *     TZ=America/Los_Angeles npm run test:calendario
 */
import { conAnio, cuantosDias, diaDeHoy, diaEnUruguay, fechaCorta, hoyIso } from './fechas'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

console.log(`fechas.test: zona de esta computadora ${Intl.DateTimeFormat().resolvedOptions().timeZone} (TZ=${process.env.TZ ?? 'sin definir'})`)

// 23:59:59 del 3 de diciembre en Uruguay (UTC−3).
const casiMedianoche = new Date('2026-12-04T02:59:59Z')
igual('a las 23:59 de Uruguay sigue siendo el 3', hoyIso(casiMedianoche), '2026-12-03')
igual('diaDeHoy de diciembre es 3', diaDeHoy('2026-12', casiMedianoche), 3)

// Medianoche en Uruguay: ya es el 4.
const medianoche = new Date('2026-12-04T03:00:00Z')
igual('a la medianoche de Uruguay ya es el 4', hoyIso(medianoche), '2026-12-04')
igual('diaDeHoy de diciembre es 4', diaDeHoy('2026-12', medianoche), 4)

// Fin de año: en UTC ya es 2027, en Uruguay todavía 31/12/2026.
const finDeAnio = new Date('2027-01-01T02:30:00Z')
igual('fin de año: sigue siendo el 31', hoyIso(finDeAnio), '2026-12-31')
igual('diaDeHoy de diciembre es 31', diaDeHoy('2026-12', finDeAnio), 31)
igual('enero todavía no tiene hoy', diaDeHoy('2027-01', finDeAnio), null)

// hoyIso y diaEnUruguay son el mismo día (el tablero compara uno con el otro).
igual('hoyIso() y diaEnUruguay() coinciden', hoyIso(medianoche), diaEnUruguay(medianoche))

// Sin argumento usa el momento actual y devuelve una fecha bien formada.
igual('sin argumento da AAAA-MM-DD', /^\d{4}-\d{2}-\d{2}$/.test(hoyIso()), true)

// La fecha corta lleva el año si no es el de hoy (H-150, 07/12/2026).
igual('otro año: con el año', fechaCorta('2027-12-06', '2026-12-07'), '06/12/2027')
igual('el mismo año: sin el año', fechaCorta('2026-12-06', '2026-12-07'), '06/12')
igual('sin referencia, como antes', fechaCorta('2027-12-06'), '06/12')
igual('del año pasado también lleva el año', fechaCorta('2025-12-31', '2026-01-01'), '31/12/2025')
igual('conAnio, siempre con el año', conAnio('2026-11-30'), '30/11/2026')

// «1 días» en la ficha de una acción de un día (H-056).
igual('un día, en singular', cuantosDias(1), '1 día')
igual('varios, en plural', cuantosDias(3), '3 días')

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
