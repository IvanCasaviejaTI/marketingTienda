/**
 * Pruebas de Mis tareas (24/11/2026). Se corren con las demás:
 *
 *     npm run test:calendario
 *
 * Que la pantalla no diga «No tenés nada pendiente» cuando no pudo traer
 * todo; (01/12/2026) qué tan cerca vence cada tarea y que la lista vaya por
 * fecha; y (02/12/2026) una fila por tarea, en «Te toca», «Esperando a otros»
 * o «Hechas»: la tarea de la captura de Ivan salía dos veces.
 */
import {
  armarMisTareas, avisosDeFalla, contarPendientes, cuandoVence, pasoSinTeToca, pendientesPorMundo, porQueDeLaFecha,
  porVencimiento, resumenEnPartes, textoDelVacio, vacioQueSeMuestra, type TareaDeMisTareas,
} from './mis-tareas'
import type { ResumenEntrega, Tarjeta } from './entregas'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  ok(nombre, JSON.stringify(obtenido) === JSON.stringify(esperado),
    `obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
}

const sinFallas = { falloTareas: false, falloEntregas: false }

// ---------------------------------------------------------------------------
// Datos de prueba
// ---------------------------------------------------------------------------

const YO = 7
const accion = (mundo = 'tienda_inglesa') => ({ id: 'a-1', mundo, nombre: 'TiendaChecks Emisión', banda: 'MEGA EVENTO', color: '#84cc16' })
const resumen = (momento: ResumenEntrega['momento'], extra: Partial<ResumenEntrega> = {}): ResumenEntrega => ({
  tipoPieza: 'banner', momento, ronda: momento === 'produccion' ? 0 : 1, faseActual: 'f1',
  aprobadorDeTurno: momento === 'revision' ? YO : null, aprobadores: [YO],
  fases: [{ id: 'f1', nombre: 'Pedido', estado: 'en-curso', rondas: 1, automatica: true }], ...extra,
})
const tarea = (id: string, extra: Partial<TareaDeMisTareas> = {}): TareaDeMisTareas => ({
  id, parentId: null, titulo: `Tarea ${id}`, descripcion: null, estado: 'pendiente', asignadoA: YO, vence: null, creadoPor: 1,
  accion: accion(), ...extra,
})
const tarjeta = (id: string, entrega: ResumenEntrega, extra: Partial<Tarjeta> = {}): Tarjeta => ({
  tareaId: id, titulo: `Tarea ${id}`, estado: 'pendiente', columna: 'esperando', volvioConCambios: entrega.momento === 'cambios',
  vence: null, asignadoA: 12, responsable: 'Pedro', turno: 'Ivan', accion: { id: 'a-1', mundo: 'tienda_inglesa', nombre: 'TiendaChecks Emisión', color: '#84cc16', desde: '2026-11-01', hasta: '2026-12-31' },
  entrega, miniatura: 'img-1', actualizada: null, ...extra,
})
const armar = (o: { tareas?: TareaDeMisTareas[]; paraRevisar?: Tarjeta[]; conCambios?: Tarjeta[]; saliendo?: Set<string>; mundo?: string | null }) =>
  armarMisTareas({
    tareas: o.tareas ?? [], paraRevisar: o.paraRevisar ?? [], conCambios: o.conCambios ?? [], usuarioId: YO,
    mundo: o.mundo === undefined ? 'tienda_inglesa' : o.mundo, saliendo: o.saliendo,
  })
const ids = (g: ReturnType<typeof armar>) => ({ teToca: g.teToca.map(f => f.id), esperando: g.esperando.map(f => f.id), hechas: g.hechas.map(f => f.id) })

// ---------------------------------------------------------------------------
console.log('Mis tareas: una fila por tarea (02/12/2026)')

// 1. El caso de la captura: la lleva quien mira, la hace Publicis, está en
// revisión y le toca revisarla. Venía en las dos listas y salía dos veces.
const captura = tarea('t-banners', {
  titulo: 'TiendaChecks Emisión - Banners', asignadoA: 12, responsable: YO, para: 'agencia', agencia: 'Publicis',
  vence: '2026-11-26', descripcion: 'Search con ver mas y sin cta porfavor', entrega: resumen('revision'),
  accion: { ...accion(), fueraDeAlcance: true },
})
const g1 = armar({
  tareas: [captura],
  paraRevisar: [tarjeta('t-banners', resumen('revision'), { hace: { tipo: 'agencia', nombre: 'Publicis' }, vence: '2026-11-26' })],
})
igual('la tarea de la captura sale una sola vez, en «Te toca»', ids(g1), { teToca: ['t-banners'], esperando: [], hechas: [] })
igual('con el paso sin «Te toca:» adelante', g1.teToca[0].paso, 'Revisar lo que mandó Publicis')
igual('y conserva lo que solo trae Mis tareas', [g1.teToca[0].laLlevoYo, g1.teToca[0].accion.banda, g1.teToca[0].accion.fueraDeAlcance, g1.teToca[0].descripcion],
  [true, 'MEGA EVENTO', true, 'Search con ver mas y sin cta porfavor'])
igual('la miniatura y quién la hace salen de la tarjeta', [g1.teToca[0].miniatura, g1.teToca[0].quienLaHace], ['img-1', 'Publicis'])

// 2. Volvió con cambios y también está en Mis tareas.
const g2 = armar({
  tareas: [tarea('t-mail', { entrega: resumen('cambios') })],
  conCambios: [tarjeta('t-mail', resumen('cambios'), { asignadoA: YO, hace: { tipo: 'tienda', nombre: 'Ivan' }, puedo: { entregar: true, decidir: false, mover: [] } })],
})
igual('con cambios: una fila, en «Te toca»', ids(g2), { teToca: ['t-mail'], esperando: [], hechas: [] })
igual('marcada como «volvió con cambios», con su paso y «Vos»', [g2.teToca[0].volvioConCambios, g2.teToca[0].paso, g2.teToca[0].quienLaHace],
  [true, 'Corregir y volver a mandar', 'Vos'])

// 3. Solo aprobador: viene en paraRevisar y no en Mis tareas.
const g3 = armar({ paraRevisar: [tarjeta('t-solo', resumen('revision'), { hace: { tipo: 'agencia', nombre: 'Another Monday' } })] })
igual('solo aprobador: una fila en «Te toca»', ids(g3), { teToca: ['t-solo'], esperando: [], hechas: [] })
igual('sin la de Mis tareas no se tilda ni dice «la llevás vos»', [g3.teToca[0].tarea, g3.teToca[0].laLlevoYo], [null, false])

// 4. Una pieza que me toca mandar (la tengo asignada; pedido o cambios).
const g4 = armar({ tareas: [tarea('t-mandar', { entrega: resumen('produccion') }), tarea('t-volver', { entrega: resumen('cambios') })] })
igual('lo que me toca mandar va en «Te toca»', ids(g4), { teToca: ['t-mandar', 't-volver'], esperando: [], hechas: [] })
igual('con su paso', g4.teToca.map(f => f.paso), ['Mandar a aprobar', 'Corregir y volver a mandar'])

// 5. En revisión de otro aprobador (no viene en paraRevisar).
const g5 = armar({ tareas: [tarea('t-otro', { entrega: resumen('revision', { aprobadorDeTurno: 16 }) })] })
igual('en revisión de otro: «Esperando a otros»', ids(g5), { teToca: [], esperando: ['t-otro'], hechas: [] })
igual('«Esperando que lo revisen»', g5.esperando[0].paso, 'Esperando que lo revisen')

// 6. La hace una agencia y yo la llevo por Tienda.
const g6 = armar({ tareas: [tarea('t-placas', { asignadoA: 14, responsable: YO, para: 'agencia', agencia: 'Publicis', entrega: resumen('produccion') })] })
igual('la hace la agencia: «Esperando a otros»', ids(g6), { teToca: [], esperando: ['t-placas'], hechas: [] })
igual('con «la llevás vos», quién la hace y a quién le toca', [g6.esperando[0].laLlevoYo, g6.esperando[0].quienLaHace, g6.esperando[0].paso],
  [true, 'Publicis', 'Le toca a Publicis: mandar a aprobar'])

// 7. Tareas comunes.
const g7 = armar({
  tareas: [
    tarea('pend'), tarea('proc', { estado: 'en-proceso' }), tarea('hecha', { estado: 'hecha' }),
    tarea('recien', { estado: 'hecha' }), tarea('llevo', { asignadoA: 20, responsable: YO }),
  ],
  saliendo: new Set(['recien']),
})
igual('pendiente y en proceso en «Te toca», hecha en «Hechas», la recién tildada se queda, la que llevo espera', ids(g7),
  { teToca: ['pend', 'proc', 'recien'], esperando: ['llevo'], hechas: ['hecha'] })
igual('la recién tildada se ve hecha', g7.teToca.find(f => f.id === 'recien')?.hecha, true)
igual('una tarea común no tiene paso', g7.teToca[0].paso, null)

// 8. Otro mundo.
const g8 = armar({
  tareas: [tarea('aca'), tarea('alla', { accion: accion('redexpres') })],
  paraRevisar: [tarjeta('alla-rev', resumen('revision'), { accion: { ...tarjeta('x', resumen('revision')).accion, mundo: 'redexpres' } })],
})
igual('lo de otro mundo no aparece', ids(g8), { teToca: ['aca'], esperando: [], hechas: [] })
igual('sin mundo elegido, todo', ids(armar({ tareas: [tarea('aca'), tarea('alla', { accion: accion('redexpres') })], mundo: null })).teToca, ['aca', 'alla'])
igual('y cuenta para «También tenés pendientes en» (cada tarea una vez, sin las hechas)', Object.entries(pendientesPorMundo(
  [tarea('aca'), tarea('alla', { accion: accion('redexpres') }), tarea('alla-hecha', { estado: 'hecha', accion: accion('redexpres') })],
  [tarjeta('alla-rev', resumen('revision'), { accion: { ...tarjeta('x', resumen('revision')).accion, mundo: 'redexpres' } })],
  [tarjeta('alla', resumen('cambios'), { accion: { ...tarjeta('x', resumen('revision')).accion, mundo: 'redexpres' } })],
)).sort(), [['redexpres', 2], ['tienda_inglesa', 1]])

// 9. Orden por vencimiento en cada grupo.
const g9 = armar({
  tareas: [
    tarea('a', { vence: '2026-12-07' }), tarea('b'), tarea('c', { vence: '2026-12-04' }), tarea('d', { vence: '2026-12-07' }),
    tarea('e', { vence: '2026-11-30' }),
  ],
  paraRevisar: [tarjeta('rev', resumen('revision'), { vence: '2026-12-05' })],
})
igual('por vencimiento, sin fecha al final, empates en el orden de llegada', g9.teToca.map(f => f.id), ['e', 'c', 'rev', 'a', 'd', 'b'])

// 10. Conteos: «Te toca» y «Esperando a otros», no «Hechas» ni lo recién tildado.
const g10 = armar({
  tareas: [
    tarea('vencida', { vence: '2026-11-30' }), tarea('hoy', { vence: '2026-12-01' }),
    tarea('espera', { vence: '2026-12-08', asignadoA: 20, responsable: YO }), tarea('lejos', { vence: '2026-12-20' }),
    tarea('hecha-vencida', { estado: 'hecha', vence: '2026-11-20' }), tarea('recien', { estado: 'hecha', vence: '2026-11-29' }),
  ],
  saliendo: new Set(['recien']),
})
igual('cuenta vencidas, de hoy y de esta semana, de los dos grupos abiertos (H-056: hoy aparte)', contarPendientes(g10, '2026-12-01'),
  { pendientes: 4, vencidas: 1, vencenHoy: 1, estaSemana: 1 })
igual('cambio de año: 31/12 → la semana llega al 07/01', contarPendientes(armar({ tareas: [tarea('x', { vence: '2027-01-07' }), tarea('y', { vence: '2027-01-08' })] }), '2026-12-31'),
  { pendientes: 2, vencidas: 0, vencenHoy: 0, estaSemana: 1 })

// 10b. Lo que llevo y no hace nadie no espera a nadie (03/12/2026): me toca
// hacerlo o asignarlo. Una tarea común sin asignado y una pieza de Tienda sin
// quién la haga («Falta asignar quién la hace»).
const g10b = armar({
  tareas: [
    tarea('comun-sin-nadie', { asignadoA: null, responsable: YO }),
    tarea('pieza-sin-nadie', { asignadoA: null, responsable: YO, para: 'tienda', entrega: resumen('produccion') }),
    tarea('pieza-de-otro', { asignadoA: 20, responsable: YO, para: 'tienda', entrega: resumen('produccion') }),
  ],
})
igual('lo que llevo sin nadie que lo haga va a «Te toca»; lo que hace otro, espera', ids(g10b),
  { teToca: ['comun-sin-nadie', 'pieza-sin-nadie'], esperando: ['pieza-de-otro'], hechas: [] })
igual('la pieza sin nadie dice qué falta', g10b.teToca[1].paso, 'Falta asignar quién la hace: mandar a aprobar')

// 11. El paso sin «Te toca:».
igual('pasoSinTeToca', [
  pasoSinTeToca('Te toca: revisar lo que mandó Publicis'), pasoSinTeToca('Te dieron el OK: mandá lo que falta'),
  pasoSinTeToca('Le toca a Publicis: mandar a aprobar'),
], ['Revisar lo que mandó Publicis', 'Te dieron el OK: mandá lo que falta', 'Le toca a Publicis: mandar a aprobar'])

// ---------------------------------------------------------------------------
console.log('Mis tareas: el renglón de arriba (12)')
igual('una vencida, marcada', resumenEnPartes({ ...sinFallas, pendientes: 3, vencidas: 1, estaSemana: 2, nombreMundo: 'Tienda Inglesa' }),
  [{ texto: 'Tienda Inglesa' }, { texto: '1 vencida', vencida: true }, { texto: '2 vencen esta semana' }])
igual('en plural, una de esta semana', resumenEnPartes({ ...sinFallas, pendientes: 3, vencidas: 2, estaSemana: 1, nombreMundo: 'Tienda Inglesa' }),
  [{ texto: 'Tienda Inglesa' }, { texto: '2 vencidas', vencida: true }, { texto: '1 vence esta semana' }])
igual('nada urgente', resumenEnPartes({ ...sinFallas, pendientes: 2, vencidas: 0, estaSemana: 0, nombreMundo: 'Tienda Inglesa' }),
  [{ texto: 'Tienda Inglesa' }, { texto: 'Nada vencido' }])
igual('sin nada pendiente: solo el mundo, la tarjeta de abajo lo dice (H-144)', resumenEnPartes({ ...sinFallas, pendientes: 0, vencidas: 0, estaSemana: 0, nombreMundo: 'Redexpres' }),
  [{ texto: 'Redexpres' }])
igual('sin nada pendiente y sin mundo: nada', resumenEnPartes({ ...sinFallas, pendientes: 0, vencidas: 0, estaSemana: 0, nombreMundo: null }), [])
igual('lo de hoy aparte, en ámbar (H-056)', resumenEnPartes({ ...sinFallas, pendientes: 4, vencidas: 1, vencenHoy: 2, estaSemana: 1, nombreMundo: 'Tienda Inglesa' }),
  [{ texto: 'Tienda Inglesa' }, { texto: '1 vencida', vencida: true }, { texto: '2 vencen hoy', hoy: true }, { texto: '1 vence esta semana' }])
igual('una sola hoy no dice «Nada vencido»', resumenEnPartes({ ...sinFallas, pendientes: 1, vencidas: 0, vencenHoy: 1, estaSemana: 0, nombreMundo: null }),
  [{ texto: '1 vence hoy', hoy: true }])
const conFalla = resumenEnPartes({ falloTareas: true, falloEntregas: false, pendientes: 0, vencidas: 0, estaSemana: 0, nombreMundo: 'Tienda Inglesa' })
igual('con una falla y nada: no dice «No tenés nada pendiente»', conFalla, [{ texto: 'No se pudo traer todo lo que tenés en Tienda Inglesa.' }])
const conFallaYAlgo = resumenEnPartes({ falloTareas: false, falloEntregas: true, pendientes: 2, vencidas: 0, estaSemana: 0, nombreMundo: 'Tienda Express' })
ok('con una falla tampoco dice «Nada vencido»', !conFallaYAlgo.some(p => p.texto === 'Nada vencido'), JSON.stringify(conFallaYAlgo))
igual('con una falla y nada urgente, el mundo y cuántas hay (no el mundo solo)', conFallaYAlgo,
  [{ texto: 'Tienda Express' }, { texto: '2 pendientes' }])
igual('lo mismo sin mundo', resumenEnPartes({ falloTareas: true, falloEntregas: false, pendientes: 1, vencidas: 0, estaSemana: 0, nombreMundo: null }),
  [{ texto: '1 pendiente' }])
igual('con una falla, cuenta lo que hay', resumenEnPartes({ falloTareas: true, falloEntregas: false, pendientes: 3, vencidas: 1, estaSemana: 0, nombreMundo: null }),
  [{ texto: '1 vencida', vencida: true }])

console.log('Mis tareas: los vacíos y los avisos')
igual('sin tareas asignadas', vacioQueSeMuestra({ ...sinFallas, cantidadDelMundo: 0, cantidadAbiertas: 0 }), 'sinAsignar')
igual('todas hechas', vacioQueSeMuestra({ ...sinFallas, cantidadDelMundo: 3, cantidadAbiertas: 0 }), 'alDia')
// H-194: la campanita le dijo «te asignó una tarea» y la tarea ya no estaba: no se le dice «todavía no te asignaron».
igual('sin nada: «No tenés tareas pendientes», no «todavía no te asignaron»', textoDelVacio('sinAsignar', 'Tienda Inglesa').titulo,
  'No tenés tareas pendientes en Tienda Inglesa')
ok('ningún vacío dice «Todavía no te asignaron»', !['sinAsignar', 'alDia'].some(v =>
  JSON.stringify(textoDelVacio(v as 'sinAsignar' | 'alDia', null)).includes('Todavía no te asignaron')))
igual('al día, lo hecho está abajo', textoDelVacio('alDia', null).titulo, 'Estás al día')
igual('con abiertas (también una pieza para revisar) no va ningún vacío', vacioQueSeMuestra({ ...sinFallas, cantidadDelMundo: 1, cantidadAbiertas: 1 }), null)
igual('sin fallas no hay avisos', avisosDeFalla(sinFallas), [])
igual('falló tareas y no hay ninguna: sin vacío',
  vacioQueSeMuestra({ falloTareas: true, falloEntregas: false, cantidadDelMundo: 0, cantidadAbiertas: 0 }), null)
igual('falló entregas y nada pendiente: sin «al día»',
  vacioQueSeMuestra({ falloTareas: false, falloEntregas: true, cantidadDelMundo: 2, cantidadAbiertas: 0 }), null)
igual('dos fallas, dos avisos en orden', avisosDeFalla({ falloTareas: true, falloEntregas: true }),
  ['No se pudieron traer tus tareas.', 'No se pudieron traer las piezas para revisar.'])
igual('solo entregas', avisosDeFalla({ falloTareas: false, falloEntregas: true }), ['No se pudieron traer las piezas para revisar.'])

console.log('Mis tareas: cuándo vence (H-132, 01/12/2026)')
igual('ayer: vencida', cuandoVence('2026-12-03', '2026-12-04'), 'vencida')
igual('hoy', cuandoVence('2026-12-04', '2026-12-04'), 'hoy')
igual('mañana', cuandoVence('2026-12-05', '2026-12-04'), 'manana')
igual('en 5 días: después', cuandoVence('2026-12-09', '2026-12-04'), 'despues')
igual('sin fecha', cuandoVence(null, '2026-12-04'), null)
igual('cambio de mes: 30/11 → 01/12 es mañana', cuandoVence('2026-12-01', '2026-11-30'), 'manana')
igual('cambio de mes: 30/11 visto el 01/12 está vencida', cuandoVence('2026-11-30', '2026-12-01'), 'vencida')
igual('cambio de año: 31/12 → 01/01 es mañana', cuandoVence('2027-01-01', '2026-12-31'), 'manana')

console.log('Mis tareas: el porqué de la fecha, abajo de la fecha (03/12/2026)')
igual('antes, después, el mismo día y sin ancla', [
  porQueDeLaFecha('inicio', -3), porQueDeLaFecha('fin', 1), porQueDeLaFecha('inicio', 0), porQueDeLaFecha('fin', -1),
  porQueDeLaFecha(null, -3), porQueDeLaFecha('inicio', null),
], ['3 días antes del inicio', '1 día después del fin', 'El día del inicio', '1 día antes del fin', null, null])

console.log('Mis tareas: orden por vencimiento')
const lista = [
  { id: 'a', vence: '2026-12-07' },
  { id: 'b', vence: null },
  { id: 'c', vence: '2026-12-04' },
  { id: 'd', vence: '2026-12-07' },
  { id: 'e', vence: null },
]
const ordenada = [...lista].sort(porVencimiento).map(t => t.id)
igual('hoy antes que en 3 días, sin fecha al final, empates en el orden de llegada', ordenada, ['c', 'a', 'd', 'b', 'e'])
igual('no toca la lista original', lista.map(t => t.id), ['a', 'b', 'c', 'd', 'e'])

if (fallos > 0) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien.')
