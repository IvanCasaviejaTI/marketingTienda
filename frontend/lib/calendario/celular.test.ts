/**
 * Pruebas del calendario en el celular (H-051). Se corren con las demás:
 *
 *     npm run test:calendario
 */
import {
  agendaPorDia, bordesDelScroll, corrimientoParaVer, diaConNombre, guardar, leerGuardado, topesDelCelular, vistaDelCelular, zoomDelCelular,
} from './celular'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

console.log('\ncon qué vista abre en el celular')
igual('la primera vez, la Lista', vistaDelCelular(null, false), 'lista')
igual('si eligió el Calendario, el Calendario', vistaDelCelular('tiempo', false), 'tiempo')
igual('si eligió la Lista, la Lista', vistaDelCelular('lista', true), 'lista')
igual('Equipo, si reparte tareas', vistaDelCelular('equipo', true), 'equipo')
igual('Equipo sin el permiso: la Lista', vistaDelCelular('equipo', false), 'lista')
igual('algo raro guardado: la Lista', vistaDelCelular('{"x":1}', true), 'lista')

console.log('\nlo guardado en el navegador, sin romperse')
const memoria = new Map<string, string>()
const almacen = { getItem: (c: string) => memoria.get(c) ?? null, setItem: (c: string, v: string) => { memoria.set(c, v) } }
guardar('vista', 'tiempo', almacen)
igual('lo que se guardó se lee', leerGuardado('vista', almacen), 'tiempo')
igual('lo que no está es null', leerGuardado('otra', almacen), null)
const bloqueado = {
  getItem: () => { throw new Error('SecurityError') },
  setItem: () => { throw new Error('QuotaExceededError') },
}
igual('si leer falla, null', leerGuardado('vista', bloqueado), null)
let rompio = false
try { guardar('vista', 'lista', bloqueado) } catch { rompio = true }
igual('si guardar falla, no rompe', rompio, false)
igual('sin navegador, null', leerGuardado('vista', null), null)

console.log('\nla señal de que hay más a los costados')
igual('entra entero: ninguna', bordesDelScroll(0, 300, 300), { izquierda: false, derecha: false })
igual('al principio: solo a la derecha', bordesDelScroll(0, 300, 900), { izquierda: false, derecha: true })
igual('en el medio: las dos', bordesDelScroll(200, 300, 900), { izquierda: true, derecha: true })
igual('al final: solo a la izquierda', bordesDelScroll(600, 300, 900), { izquierda: true, derecha: false })
igual('medio píxel antes del final cuenta como el final', bordesDelScroll(598.5, 300, 900), { izquierda: true, derecha: false })
igual('dos píxeles de más no es desbordar', bordesDelScroll(0, 300, 302), { izquierda: false, derecha: false })

console.log('\nun aviso que aparece abajo, arriba de la barra')
// 390×844: la barra de abajo empieza en 774; la caja que se desliza, en 57.
igual('se ve entero: no se mueve', corrimientoParaVer(600, 700, 57, 774), 0)
igual('justo al borde con el aire: no se mueve', corrimientoParaVer(700, 762, 57, 774), 0)
igual('tapado por la barra (QA 31/12): baja lo justo', corrimientoParaVer(760, 820, 57, 774), 58)
igual('con el teclado abierto, el borde es el teclado', corrimientoParaVer(500, 560, 57, 450), 122)
igual('nunca tanto que se vaya el borde de arriba', corrimientoParaVer(100, 900, 57, 774), 31)
igual('ya arriba de todo: no se mueve', corrimientoParaVer(60, 900, 57, 774), 0)

console.log('\nel ancho de un día en el celular')
// 390 px: la sección mide 364 y la columna de categorías 84 → 280 para los días.
igual('390 px: una semana a la vista', zoomDelCelular(280), 40)
igual('390 px: cinco días para un nombre, tres para una palabra', topesDelCelular(40), { tope: 56, techo: 93 })
// 360 px: 334 − 84 = 250.
igual('360 px: una semana', zoomDelCelular(250), 35)
igual('360 px: los topes', topesDelCelular(35), { tope: 49, techo: 81 })
igual('muy angosto: nunca menos de 32', zoomDelCelular(150), 32)
igual('más ancho: no pasa de 48', zoomDelCelular(600), 48)
const t = topesDelCelular(32)
igual('el tope nunca queda debajo de la base, ni el techo del tope', 32 <= t.tope && t.tope <= t.techo, true)

console.log('\nla lista del celular, por día')
igual('el día con su nombre', diaConNombre('2026-12-31'), 'jueves 31 de diciembre')
igual('cruzando de año', diaConNombre('2027-01-04'), 'lunes 4 de enero')
const b = (nombre: string, desde: string, hasta: string) => ({ nombre, desde, hasta })
const hoy = '2026-12-30'
const grupos = agendaPorDia([
  b('Ciberlunes', '2027-01-04', '2027-01-04'),
  b('Fin de año', '2026-12-26', '2026-12-31'),
  b('Bebidas', '2026-12-31', '2027-01-02'),
  b('Navidad', '2026-12-20', '2026-12-25'),
  b('Brindis', '2026-12-31', '2026-12-31'),
  b('Aguinaldo', '2026-12-01', '2026-12-10'),
  b('Hoy solo', '2026-12-30', '2026-12-30'),
], hoy)
igual('hoy arriba, después cada día que arranca algo, al final lo terminado',
  grupos.map(g => g.id), ['hoy', '2026-12-31', '2027-01-04', 'paso'])
igual('hoy: lo que está en curso, por fecha', grupos[0].barras.map(x => x.nombre), ['Fin de año', 'Hoy solo'])
igual('hoy dice qué día es', [grupos[0].titulo, grupos[0].bajada], ['Hoy', 'miércoles 30 de diciembre'])
igual('mañana se llama «Mañana»', [grupos[1].titulo, grupos[1].bajada], ['Mañana', 'jueves 31 de diciembre'])
igual('los del mismo día van juntos, por nombre', grupos[1].barras.map(x => x.nombre), ['Bebidas', 'Brindis'])
igual('un día más lejos: su nombre y cuánto falta', [grupos[2].titulo, grupos[2].bajada], ['Lunes 4 de enero', 'En 5 días'])
igual('lo terminado, lo más reciente primero', grupos[3].barras.map(x => x.nombre), ['Navidad', 'Aguinaldo'])
igual('nada cargado, ningún grupo', agendaPorDia([], hoy), [])
igual('un mes que viene: solo días', agendaPorDia([b('A', '2027-01-10', '2027-01-12')], hoy).map(g => g.tono), ['viene'])

if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
console.log('\ncelular: todo bien')
