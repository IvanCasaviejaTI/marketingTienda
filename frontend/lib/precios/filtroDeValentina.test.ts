/**
 * Pruebas de lib/precios/filtroDeValentina.ts: la pantalla dice cuándo el
 * filtro de Valentina no revisó todo (Ivan, 31/12/2026).
 *
 *     npm run test:precios
 */
import { estadoDelFiltro } from './filtroDeValentina'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

const cuatro = [{}, {}, {}, {}]

igual('revisó todo',
  estadoDelFiltro({ itemsFiltrados: cuatro, falloParcial: false, sinRevisar: 0, total: 4 }), 'revisado')
igual('una parte sin revisar (aceite de girasol con la soja colada)',
  estadoDelFiltro({ itemsFiltrados: cuatro, falloParcial: true, sinRevisar: 2, total: 4 }), 'parcial')
igual('falloParcial de un servidor que todavía no cuenta sin_revisar',
  estadoDelFiltro({ itemsFiltrados: cuatro, falloParcial: true, sinRevisar: 0, total: 4 }), 'parcial')
igual('el filtro se cayó entero: todo sin revisar',
  estadoDelFiltro({ itemsFiltrados: cuatro, falloParcial: true, sinRevisar: 4, total: 4 }), 'sin_filtrar')
igual('timeout: el fin no trae la lista filtrada',
  estadoDelFiltro({ falloParcial: false, sinRevisar: 0, total: 7, error: 'timeout' }), 'sin_filtrar')
igual('sin items_filtrados y sin error, tampoco se filtró',
  estadoDelFiltro({ itemsFiltrados: null, falloParcial: false, sinRevisar: 0, total: 7 }), 'sin_filtrar')
igual('total 0: nada que revisar',
  estadoDelFiltro({ itemsFiltrados: [], falloParcial: false, sinRevisar: 0, total: 0 }), 'revisado')

if (fallos > 0) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nfiltroDeValentina: todo bien')
