/**
 * Pruebas de lib/precios/productosTi.ts (Productos de Tienda Inglesa, 03/12/2026).
 *
 *     npm run test:precios
 */
import { TOPE_ZIP, horaDeActualizado, pegar, textoBajarFotos } from './productosTi'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

// Una columna de un Excel: cada SKU en su renglón, con el salto de Windows.
igual('una columna de Excel queda separada por espacios', pegar('', 0, 0, '370\r\n851\r\n950\r\n'), { valor: '370 851 950', cursor: 11 })
igual('dos columnas (tabulación) también', pegar('', 0, 0, '370\tLeche\r\n851\tTrapo'), { valor: '370 Leche 851 Trapo', cursor: 19 })
igual('pegar al final de lo que ya había', pegar('370', 3, 3, '851\n950'), { valor: '370 851 950', cursor: 11 })
igual('pegar en el medio', pegar('370 999', 4, 4, '851\n950'), { valor: '370 851 950 999', cursor: 11 })
igual('pegar reemplazando lo marcado', pegar('370 111 999', 4, 7, '851'), { valor: '370 851 999', cursor: 7 })
igual('texto común no cambia', pegar('', 0, 0, 'leche conaprole'), { valor: 'leche conaprole', cursor: 15 })

igual('botón con una foto', textoBajarFotos(1), 'Bajar la foto')
igual('botón con varias', textoBajarFotos(37), 'Bajar las 37 fotos')
igual('botón con más del tope', textoBajarFotos(609), `Bajar fotos (las primeras ${TOPE_ZIP})`)

igual('hora de Uruguay', horaDeActualizado('2026-12-03T14:40:00+00:00'), '03/12 11:40')
igual('la medianoche es 00, no 24', horaDeActualizado('2026-12-04T03:05:00Z'), '04/12 00:05')
igual('fecha rota no rompe', horaDeActualizado('nada'), '')

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodas las pruebas de Productos de Tienda Inglesa pasaron')
