/**
 * Pruebas de la carga del equipo. Se corren con las demás:
 *
 *     npm run test:calendario
 */
import { cargaDelEquipo, nivelDeCarga } from './carga'
import type { BarraGuardada, Tarea } from './tipos'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  ok(nombre, JSON.stringify(obtenido) === JSON.stringify(esperado),
    `obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
}

let n = 0
const t = (asignadoA: number | null, vence: string | null, estado: Tarea['estado'] = 'pendiente'): Tarea =>
  ({ id: `t${++n}`, parentId: null, titulo: `Tarea ${n}`, descripcion: null, estado, asignadoA, vence, creadoPor: null })
const accion = (nombre: string, tareas: Tarea[]): BarraGuardada =>
  ({ id: nombre, seccion: 'comercial', banda: 'MEGA EVENTO', carril: 0, nombre, color: null, desde: '2026-12-01', hasta: '2026-12-03', tareas })

console.log('carga')
// Hoy es lunes 16/11/2026: semanas 16-22, 23-29, 30/11-6/12, 7-13/12.
const HOY = '2026-11-16'
const { semanas, filas } = cargaDelEquipo([
  accion('Ciberlunes', [t(1, '2026-11-10'), t(1, '2026-11-18'), t(1, '2026-11-22'), t(1, '2026-11-25'), t(1, null), t(1, '2027-01-10'), t(1, '2026-11-17', 'hecha')]),
  accion('Navidad', [t(2, '2026-11-20'), t(2, '2026-12-13'), t(null, '2026-11-18')]),
], HOY)
igual('cuatro semanas de lunes a domingo', semanas.map(s => `${s.desde}..${s.hasta}`),
  ['2026-11-16..2026-11-22', '2026-11-23..2026-11-29', '2026-11-30..2026-12-06', '2026-12-07..2026-12-13'])
igual('los más cargados arriba (primero lo vencido)', filas.map(f => f.personaId), [1, 2])
const ana = filas[0]
igual('las hechas no cuentan', ana.total, 6)
igual('vencidas, por semana, más adelante y sin fecha',
  [ana.vencidas, ana.porSemana, ana.masAdelante, ana.sinFecha], [1, [2, 1, 0, 0], 1, 1])
igual('el domingo entra en su semana y el domingo de la última también', filas[1].porSemana, [1, 0, 0, 1])
igual('la lista de tareas va por fecha, las sin fecha al final', ana.tareas.map(x => x.vence), ['2026-11-10', '2026-11-18', '2026-11-22', '2026-11-25', '2027-01-10', null])
igual('una tarea sin asignar no es de nadie', filas.length, 2)
const domingo = cargaDelEquipo([], '2026-11-22').semanas[0]
igual('un domingo pertenece a la semana que empezó el lunes', [domingo.desde, domingo.hasta], ['2026-11-16', '2026-11-22'])
igual('niveles', [0, 1, 3, 5].map(nivelDeCarga), ['nada', 'normal', 'alta', 'excesiva'])

console.log('la que hace una agencia es de su responsable (25/11/2026)')
{
  const banners: Tarea = { ...t(null, '2026-11-26'), titulo: 'TiendaChecks Emisión - Banners', para: 'agencia', agencia: 'Publicis', responsable: 7 }
  const sinResponsable: Tarea = { ...t(null, '2026-11-26'), para: 'agencia', agencia: 'Publicis', responsable: null }
  const deTienda: Tarea = { ...t(null, '2026-11-26'), responsable: 7 } // sin agencia: el responsable no aplica
  const { filas: f } = cargaDelEquipo([accion('TiendaChecks', [banners, sinResponsable, deTienda])], HOY)
  igual('cuenta para quien la lleva por Tienda', f.map(x => [x.personaId, x.total]), [[7, 1]])
  igual('dice quién la hace', f[0].tareas.map(x => x.laHace), ['Publicis'])
  const { filas: g } = cargaDelEquipo([accion('Ciberlunes', [t(3, '2026-11-18')])], HOY)
  igual('una de Tienda no dice agencia', g[0].tareas[0].laHace, null)
}

console.log('la vista Equipo muestra el mes elegido (H-053, 21/12/2026)')
{
  // Hoy es lunes 21/12/2026.
  const HOY2 = '2026-12-21'
  const lasDeVerano = [accion('Verano', [
    t(4, '2026-12-10'), // vencida
    t(4, '2026-12-23'), // antes de enero: «Hasta el 27/12»
    t(4, '2026-12-27'), // domingo, último día de «Hasta…»
    t(4, '2026-12-28'), // lunes: ya es la primera semana de enero
    t(4, '2027-01-05'), // segunda semana (04/01 al 10/01)
    t(4, '2027-01-31'), // domingo de la última semana
    t(4, '2027-02-01'), // febrero: «Más adelante»
    t(4, null),
  ])]
  const sinMes = cargaDelEquipo(lasDeVerano, HOY2)
  const conMesActual = cargaDelEquipo(lasDeVerano, HOY2, 4, '2026-12')
  const conMesPasado = cargaDelEquipo(lasDeVerano, HOY2, 4, '2026-11')
  igual('sin mes: cuatro semanas desde esta', sinMes.semanas.map(s => s.desde), ['2026-12-21', '2026-12-28', '2027-01-04', '2027-01-11'])
  igual('sin mes: nada aparte', [sinMes.antes, sinMes.filas[0].hastaElMes], [null, 0])
  igual('el mes de hoy se ve igual que sin mes', conMesActual, sinMes)
  igual('un mes pasado se ve igual que sin mes', conMesPasado, sinMes)

  const enero = cargaDelEquipo(lasDeVerano, HOY2, 4, '2027-01')
  igual('enero: semanas del lunes 28/12 al domingo 31/01',
    enero.semanas.map(s => `${s.desde}..${s.hasta}`),
    ['2026-12-28..2027-01-03', '2027-01-04..2027-01-10', '2027-01-11..2027-01-17', '2027-01-18..2027-01-24', '2027-01-25..2027-01-31'])
  igual('enero: lo de hoy al 27/12 va aparte', enero.antes, { desde: '2026-12-21', hasta: '2026-12-27' })
  const f = enero.filas[0]
  igual('enero: vencidas, hasta el mes, por semana, más adelante y sin fecha',
    [f.vencidas, f.hastaElMes, f.porSemana, f.masAdelante, f.sinFecha], [1, 2, [1, 1, 0, 0, 1], 1, 1])
  const suma = (x: typeof f) => x.vencidas + x.hastaElMes + x.porSemana.reduce((a, b) => a + b, 0) + x.masAdelante + x.sinFecha
  igual('enero: ninguna tarea queda sin contar', suma(f), f.total)
  igual('sin mes: ninguna tarea queda sin contar', suma(sinMes.filas[0]), sinMes.filas[0].total)

  const mayo = cargaDelEquipo([], HOY2, 4, '2027-05')
  igual('un mes de seis semanas (mayo 2027 arranca sábado)', [mayo.semanas.length, mayo.semanas[0].desde, mayo.semanas[5].hasta], [6, '2027-04-26', '2027-06-06'])
  igual('febrero 2027: cuatro semanas justas', cargaDelEquipo([], HOY2, 4, '2027-02').semanas.length, 4)

  // Hoy 30/12: la primera semana de enero ya empezó, no hay nada aparte.
  const fin = cargaDelEquipo([accion('Fin', [t(5, '2026-12-29'), t(5, '2026-12-30')])], '2026-12-30', 4, '2027-01')
  igual('si la primera semana ya empezó, no hay «Hasta…»', [fin.antes, fin.filas[0].vencidas, fin.filas[0].porSemana[0]], [null, 1, 1])
}

if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
console.log('\ncarga: todo bien')
