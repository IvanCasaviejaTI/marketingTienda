/**
 * Pruebas de lib/precios/productosTi.ts (Productos de Tienda Inglesa, 03/12/2026).
 *
 *     npm run test:precios
 */
import { COMO_EN_LA_FICHA, TOPE_ZIP, horaDeActualizado, linkDeTienda, linkWeb, nombreDeGrupo, pegar, textoBajarFotos } from './productosTi'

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

// La ficha (07/12/2026).
igual('GDU es Disco, Devoto y Géant', nombreDeGrupo('GDU'), 'GDU (Disco, Devoto, Géant)')
igual('El Dorado con espacio', nombreDeGrupo('ElDorado'), 'El Dorado')
igual('las demás, como vienen', nombreDeGrupo('Ta-Ta'), 'Ta-Ta')
igual('cómo se confirmó, para revisar', COMO_EN_LA_FICHA.revisar, 'Para revisar')
igual('link web', linkWeb('https://www.tata.com.uy/x/p'), 'https://www.tata.com.uy/x/p')
igual('un javascript: no es link', linkWeb('javascript:alert(1)'), undefined)
igual('sin link', linkWeb(null), undefined)

// El link a la web de Tienda, con el SKU (08/12/2026).
igual('link de Tienda con el SKU', linkDeTienda('562596'), 'https://www.tiendainglesa.com.uy/.p?562596')
igual('el SKU como número también', linkDeTienda(301536), 'https://www.tiendainglesa.com.uy/.p?301536')
igual('sin espacios de más', linkDeTienda(' 562596 '), 'https://www.tiendainglesa.com.uy/.p?562596')
igual('sin SKU, sin link', linkDeTienda(null), undefined)
igual('algo que no es un SKU no arma link', linkDeTienda('abc&x=1'), undefined)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodas las pruebas de Productos de Tienda Inglesa pasaron')
