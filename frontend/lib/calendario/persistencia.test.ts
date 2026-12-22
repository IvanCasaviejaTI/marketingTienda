/**
 * Pruebas de lo que el calendario guarda en el navegador. Se corren con las
 * demás:
 *
 *     npm run test:calendario
 */
import { VERSION_GUARDADA, migrarLoGuardado } from './persistencia'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

console.log('\nlo guardado de la versión 1 (H-177, 21/12/2026)')
const v1 = {
  mundo: 'tienda_inglesa', mesActivo: '2026-12', vista: 'lista', filtro: 'envios', ocultarVacias: true,
  zoom: 26, zoomElegido: true, barras: { 'br-1': { id: 'br-1' } }, posicionesRM: {},
}
igual('conserva todo y vuelve al automático', migrarLoGuardado(v1, 1), { ...v1, zoomElegido: false })
igual('lo de la versión de hoy no se toca', migrarLoGuardado(v1, VERSION_GUARDADA), v1)
igual('la versión de hoy es la 2', VERSION_GUARDADA, 2)
igual('nada guardado, nada', migrarLoGuardado(undefined, 1), undefined)

if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
console.log('\npersistencia: todo bien')
