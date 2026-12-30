/**
 * Pruebas de las sugerencias (lib/sugerencias.ts): lo que se escribe, qué
 * pantallas se ofrecen a cada uno, el camino de estados, el aviso y los filtros.
 * Lo que de verdad cuida es el servidor (backend/app/services/sugerencias.py).
 *
 *     npm run test:sugerencias
 */
import * as fs from 'fs'
import * as path from 'path'
import {
  CAMINO, ESTADOS, MAX_DETALLE, MAX_RESPUESTA, MAX_TITULO, PANTALLAS, conLaSugerencia, destinoDelAviso, errorDeCambio,
  errorDeSugerencia, fechaCorta, hayCambios, idMarcado, pantallaValida, pantallasPara, parametrosDeQuien, pasoDelCamino,
  destinoDelAvisoDeNueva, vistaDeLaDireccion, type Sugerencia,
} from './sugerencias'
import type { CurrentUser } from '../types'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}

const usuario = (extra: Partial<CurrentUser>): CurrentUser => ({
  id: 1, email: 'a@b.uy', full_name: 'Ana', is_active: true, is_superuser: false, role_id: null, role_name: null,
  permissions: [], assigned_locales: [], mundos: ['tienda_inglesa'], must_change_password: false,
  calendario_alcance: 'todo', ...extra,
} as CurrentUser)

// ── Lo mismo que el servidor ────────────────────────────────────────────────
console.log('Los mismos topes y estados que el servidor')
function delServidor(): string {
  const candidatos = [
    path.resolve(process.cwd(), '../backend/app/services/sugerencias.py'),
    path.resolve(process.cwd(), 'backend/app/services/sugerencias.py'),
  ]
  const archivo = candidatos.find(c => fs.existsSync(c))
  if (!archivo) throw new Error('No encontré backend/app/services/sugerencias.py')
  return fs.readFileSync(archivo, 'utf8')
}
const servidor = delServidor()
const numero = (nombre: string) => Number(new RegExp(`^${nombre} = (\\d+)`, 'm').exec(servidor)?.[1])
ok('el título, el mismo tope', numero('MAX_TITULO') === MAX_TITULO, String(numero('MAX_TITULO')))
ok('el detalle, el mismo tope', numero('MAX_DETALLE') === MAX_DETALLE, String(numero('MAX_DETALLE')))
ok('la respuesta, el mismo tope', numero('MAX_RESPUESTA') === MAX_RESPUESTA, String(numero('MAX_RESPUESTA')))
const estadosDelServidor = /^ESTADOS = \(([^)]*)\)/m.exec(servidor)?.[1].match(/"([a-z_]+)"/g)?.map(x => x.replace(/"/g, ''))
ok('los mismos estados, en el mismo orden', JSON.stringify(estadosDelServidor) === JSON.stringify(ESTADOS), String(estadosDelServidor))
ok('el camino es Recibida → En evaluación → Implementada', CAMINO.join() === 'recibida,en_evaluacion,implementada')
ok('las claves de pantalla tienen la forma que acepta el servidor', PANTALLAS.every(p => /^[a-z0-9-]{1,40}$/.test(p.clave)))
ok('ninguna clave de pantalla repetida', new Set(PANTALLAS.map(p => p.clave)).size === PANTALLAS.length)

// ── Lo que se escribe ───────────────────────────────────────────────────────
console.log('Lo que se escribe')
ok('sin título, lo dice', errorDeSugerencia('   ', 'algo') === 'faltaTitulo')
ok('sin detalle, lo dice', errorDeSugerencia('Filtro por fecha', ' \n ') === 'faltaDetalle')
ok('título largo', errorDeSugerencia('x'.repeat(MAX_TITULO + 1), 'algo') === 'tituloLargo')
ok('los espacios de más no cuentan en el título', errorDeSugerencia(`  ${'x'.repeat(MAX_TITULO)}   `, 'algo') === null)
ok('detalle largo', errorDeSugerencia('Filtro', 'x'.repeat(MAX_DETALLE + 1)) === 'detalleLargo')
ok('título y detalle: lista para mandar', errorDeSugerencia('Filtro por fecha', 'En el tablero') === null)
ok('«No por ahora» sin motivo, no', errorDeCambio('no_por_ahora', '  ') === 'faltaMotivo')
ok('«No por ahora» con motivo, sí', errorDeCambio('no_por_ahora', 'No entra este mes') === null)
ok('los otros estados no piden respuesta', ESTADOS.filter(e => e !== 'no_por_ahora').every(e => errorDeCambio(e, '') === null))
ok('respuesta larga', errorDeCambio('en_evaluacion', 'x'.repeat(MAX_RESPUESTA + 1)) === 'respuestaLarga')
const guardada = { estado: 'en_evaluacion' as const, respuesta: 'Lo miramos' }
ok('sin cambios no hay nada que guardar', !hayCambios(guardada, 'en_evaluacion', ' Lo miramos '))
ok('otro estado es un cambio', hayCambios(guardada, 'implementada', 'Lo miramos'))
ok('otra respuesta es un cambio', hayCambios(guardada, 'en_evaluacion', 'Ya está'))
ok('sin respuesta guardada y en blanco, nada', !hayCambios({ estado: 'recibida', respuesta: null }, 'recibida', ''))

// ── Qué pantallas se ofrecen ────────────────────────────────────────────────
console.log('Qué pantallas se ofrecen a cada uno')
const claves = (u: CurrentUser | null) => pantallasPara(u).map(p => p.clave)
const agencia = usuario({ es_externo: true, empresa: 'Publicis', calendario_alcance: 'nada', permissions: ['tablero.view', 'tareas.view', 'calendario.view'] })
ok('a la agencia sin calendario: su tablero y la guía', claves(agencia).join() === 'tablero,guia', claves(agencia).join())
const agenciaConCalendario = { ...agencia, calendario_alcance: '1m' as const }
ok('con calendario, también el calendario y Mis tareas',
  claves(agenciaConCalendario).join() === 'tablero,calendario,mis-tareas,guia', claves(agenciaConCalendario).join())
const equipo = usuario({ permissions: ['calendario.view', 'tareas.view', 'tablero.view', 'cenefas.view', 'precios.search'] })
ok('al equipo, lo que tiene', claves(equipo).join() === 'tablero,calendario,mis-tareas,cenefas,precios,guia', claves(equipo).join())
const local = usuario({ permissions: ['ai.don_tino'], assigned_locales: ['Pocitos'], mundos: ['redexpres'] })
ok('a un local: sus fotos, su pedido y la guía', claves(local).join() === 'fotos,redexpres,guia', claves(local).join())
ok('al superadmin, todas', claves(usuario({ is_superuser: true })).length === PANTALLAS.length)
ok('sin usuario (todavía no cargó), todas', claves(null).length === PANTALLAS.length)
ok('a la agencia nunca las fotos aunque tenga un local', !claves({ ...agencia, assigned_locales: ['Pocitos'] }).includes('fotos'))
ok('una pantalla de la lista, sí', pantallaValida(' Tablero ') === 'tablero')
ok('una inventada, no', pantallaValida('<script>') === null && pantallaValida('') === null && pantallaValida(null) === null)

// ── El camino, el aviso y la lista ──────────────────────────────────────────
console.log('El camino, el aviso y la lista')
ok('cada estado del camino, su paso', pasoDelCamino('recibida') === 0 && pasoDelCamino('en_evaluacion') === 1 && pasoDelCamino('implementada') === 2)
ok('«No por ahora» va aparte', pasoDelCamino('no_por_ahora') === -1)
ok('el aviso lleva a la sugerencia', destinoDelAviso('12') === '/sugerencias?id=12')
ok('una referencia rara no navega a cualquier lado', destinoDelAviso('../admin') === '/sugerencias' && destinoDelAviso(null) === '/sugerencias')
ok('el aviso de una nueva lleva a «Todas», con esa marcada', destinoDelAvisoDeNueva('12') === '/sugerencias?vista=todas&id=12')
ok('…y con una referencia rara, a «Todas» sin marcar', destinoDelAvisoDeNueva('../admin') === '/sugerencias?vista=todas'
  && destinoDelAvisoDeNueva(undefined) === '/sugerencias?vista=todas')
const backend = delServidor()
ok('el servidor manda al mismo lugar', backend.includes('f"/sugerencias?vista=todas&id={ref}"') && backend.includes('f"/sugerencias?id={ref}"'))
ok('la pestaña de la dirección', vistaDeLaDireccion('todas') === 'todas' && vistaDeLaDireccion(' todas ') === 'todas')
ok('sin pestaña o con una rara, «Las mías»', vistaDeLaDireccion(null) === 'mias' && vistaDeLaDireccion('admin') === 'mias')
ok('el id de la dirección', idMarcado('7') === 7 && idMarcado(' 42 ') === 42)
ok('un id raro no marca nada', idMarcado('abc') === null && idMarcado('') === null && idMarcado('1e3') === null && idMarcado(null) === null)
const s = (id: number, extra: Partial<Sugerencia> = {}): Sugerencia => ({
  id, titulo: `S${id}`, detalle: 'd', pantalla: null, estado: 'recibida', respuesta: null, creadaEl: null,
  estadoCambiadoEl: null, propia: true, quien: null, empresa: null, ...extra,
})
const lista = [s(2), s(1)]
ok('una nueva va arriba', conLaSugerencia(lista, s(3)).map(x => x.id).join() === '3,2,1')
const cambiada = conLaSugerencia(lista, s(1, { estado: 'implementada' }))
ok('una cambiada queda en su lugar, con lo nuevo', cambiada.map(x => `${x.id}:${x.estado}`).join() === '2:recibida,1:implementada')
ok('la lista de antes no se toca', lista[1].estado === 'recibida')

// ── Fechas y filtros ────────────────────────────────────────────────────────
console.log('Fechas y filtros')
const hoy = new Date('2026-12-30T15:00:00Z')
ok('la fecha, en castellano y sin el año de hoy', fechaCorta('2026-12-30T12:00:00Z', 'es', hoy) === '30 de diciembre', fechaCorta('2026-12-30T12:00:00Z', 'es', hoy))
ok('de otro año, con el año', fechaCorta('2025-11-25T12:00:00Z', 'es', hoy).includes('2025'))
ok('el día es el de Montevideo (la 1 de la mañana UTC es el día anterior)', fechaCorta('2026-12-30T01:00:00Z', 'es', hoy) === '29 de diciembre', fechaCorta('2026-12-30T01:00:00Z', 'es', hoy))
ok('sin fecha o rota, nada', fechaCorta(null) === '' && fechaCorta('no') === '')
ok('todas: sin parámetros', JSON.stringify(parametrosDeQuien('')) === '{}')
ok('las del equipo', JSON.stringify(parametrosDeQuien('equipo')) === '{"equipo":true}')
ok('las de una agencia', JSON.stringify(parametrosDeQuien('agencia:Another Monday')) === '{"agencia":"Another Monday"}')
ok('una agencia vacía es todas', JSON.stringify(parametrosDeQuien('agencia:  ')) === '{}')

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
