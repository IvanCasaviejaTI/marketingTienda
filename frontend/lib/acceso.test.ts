/**
 * Pruebas de la pantalla "No tenés acceso" (lib/acceso.ts): qué permiso pide
 * cada herramienta. Lo que de verdad cuida es el servidor.
 *
 *     npm run test:acceso
 */
import { REQUISITOS, aLaHerramienta, puedeEntrar, requisitoDe, veTusPedidos } from './acceso'
import { RUTAS_DE_MUNDO, rutaEnMundo } from './mundos'
import type { CurrentUser } from '../types'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}

const usuario = (extra: Partial<CurrentUser>): CurrentUser => ({
  id: 1, email: 'a@b.uy', full_name: 'Ana', is_active: true, is_superuser: false, role_id: null, role_name: null,
  permissions: ['calendario.view'], assigned_locales: [], mundos: ['tienda_inglesa'], must_change_password: false,
  ...extra,
} as CurrentUser)

const ana = usuario({})
console.log('Qué pide cada herramienta')
ok('el diccionario pide el suyo, no el de cenefas', requisitoDe('/materiales/diccionario')?.permisos.join() === 'cenefas.diccionario')
ok('el convertidor tiene el suyo (03/12/2026)', requisitoDe('/materiales/convertidor')?.permisos.join() === 'cenefas.convertidor.view')
ok('las cenefas siguen con el suyo', requisitoDe('/materiales/cenefas')?.permisos.includes('cenefas.view') === true)
ok('las cuentas de Finanzas piden más que Finanzas', requisitoDe('/facturacion/cuentas')?.permisos.join() === 'facturacion.manage')
ok('las listas de monitoreo tienen el suyo', requisitoDe('/precios/listas')?.permisos.join() === 'precios.listas')
ok('Productos Tienda Inglesa tiene el suyo', requisitoDe('/precios/tienda-inglesa')?.permisos.join() === 'precios.productos_ti')
ok('Buscar precios sigue con el suyo', requisitoDe('/precios')?.permisos.join() === 'precios.search')
ok('Analytics GA4 tiene el suyo', requisitoDe('/canales')?.permisos.join() === 'analytics.ga4.view')
ok('Campañas tiene el suyo', requisitoDe('/campaigns')?.permisos.join() === 'analytics.campanas.view')
ok('el Dashboard de medios sigue con el suyo', requisitoDe('/dashboard')?.permisos.join() === 'analytics.view')
ok('Colocación tiene el suyo', requisitoDe('/colocacion')?.permisos.join() === 'colocacion.view')
ok('Mis tareas tiene el suyo', requisitoDe('/mis-tareas')?.permisos.join() === 'tareas.view')
ok('el Tablero tiene el suyo', requisitoDe('/entregas')?.permisos.join() === 'tablero.view')
ok('Pedido de Packaging tiene su permiso de entrada', requisitoDe('/packaging/pedido')?.permisos.join() === 'packaging.pedido.view')
ok('Tablero de Packaging tiene su permiso de entrada', requisitoDe('/packaging/tablero')?.permisos.join() === 'packaging.tablero.view')
// H-003: el calendario era el único con su propio cartel (escudo rojo, una línea y sin botón).
ok('el calendario pide el suyo (el mismo cartel que las demás)', requisitoDe('/calendario')?.permisos.join() === 'calendario.view')
ok('se dice «al calendario»', aLaHerramienta(requisitoDe('/calendario')?.nombre ?? '') === 'al calendario')
ok('el perfil no pasa por acá', requisitoDe('/perfil') === null)
ok('ni el inicio ni la ayuda', requisitoDe('/home') === null && requisitoDe('/ayuda') === null)
ok('una ruta que empieza igual no se confunde', requisitoDe('/preciosos') === null)

console.log('Cómo se dice')
ok('al diccionario', aLaHerramienta('El diccionario') === 'al diccionario')
ok('a la planilla', aLaHerramienta('La planilla de pedidos') === 'a la planilla de pedidos')
ok('a los precios', aLaHerramienta('Los precios') === 'a los precios')
ok('a Finanzas', aLaHerramienta('Finanzas') === 'a Finanzas')

console.log('Quién entra')
ok('sin el permiso, no', !puedeEntrar('/facturacion', ana))
ok('con el permiso, sí', puedeEntrar('/facturacion', usuario({ permissions: ['facturacion.view'] })))
ok('con uno de los que valen alcanza', puedeEntrar('/redexpres/planilla', usuario({ permissions: ['redexpres.manage'] })))
ok('el superadmin entra a todo', puedeEntrar('/admin', usuario({ is_superuser: true, permissions: [] })))
ok('Mi pedido: con un local asignado', puedeEntrar('/redexpres/mi-pedido', usuario({ assigned_locales: ['L1'] })))
ok('Mi pedido: sin local, no', !puedeEntrar('/redexpres/mi-pedido', ana))
ok('lo que no pide nada, todos', puedeEntrar('/ayuda', ana))
ok('con el calendario solo, al tablero no', !puedeEntrar('/entregas', ana))
ok('con el calendario, al calendario sí', puedeEntrar('/calendario', ana))
ok('sin el calendario (un local), al calendario no', !puedeEntrar('/calendario', usuario({ permissions: ['ai.don_tino'] })))
ok('con Mis tareas solo, a Mis tareas sí', puedeEntrar('/mis-tareas', usuario({ permissions: ['tareas.view'] })))
ok('con Buscar precios solo, a las listas no', !puedeEntrar('/precios/listas', usuario({ permissions: ['precios.search'] })))
ok('con las listas solas, a Buscar precios no', !puedeEntrar('/precios', usuario({ permissions: ['precios.listas'] })))
ok('Mi competencia: con su permiso', puedeEntrar('/mi-competencia', usuario({ permissions: ['mi_competencia.view'] })))
ok('Mi competencia: sin el permiso, no', !puedeEntrar('/mi-competencia', ana))
ok('sin usuario (falló la red) no se le dice que no', puedeEntrar('/facturacion', null))

console.log('La oficina del Escuadrón (14/12/2026; antes Clara): con su permiso, en todos los mundos')
ok('/escuadron pide escuadron.oficina o escuadron.pedir',
  requisitoDe('/escuadron')?.permisos.join() === 'escuadron.oficina,escuadron.pedir')
// Con «Pedirle cambios al Escuadrón» solo (21/12/2026) entra a «Tus pedidos»: ahí ve y aprueba su plan.
ok('con el permiso de pedir solo, también (ve sus pedidos)', puedeEntrar('/escuadron', usuario({ permissions: ['escuadron.pedir'] })))
// Un admin pide cambios aunque no tenga ninguno de los dos (como en el servidor): entra a «Tus pedidos».
ok('un admin sin la oficina ni el permiso, también', puedeEntrar('/escuadron', usuario({ permissions: ['platform.admin'] })))

console.log('«Tus pedidos» (21/12/2026): quien puede pedir cambios y no entra a la oficina')
ok('con el permiso de pedir y sin la oficina, sí', veTusPedidos(usuario({ permissions: ['calendario.view', 'escuadron.pedir'] })))
ok('un admin sin la oficina, sí', veTusPedidos(usuario({ permissions: ['platform.admin'] })))
ok('con la oficina, no (ve la oficina entera)',
  !veTusPedidos(usuario({ permissions: ['escuadron.oficina', 'escuadron.pedir'] })))
ok('el superadmin, no (ve la oficina entera)', !veTusPedidos(usuario({ is_superuser: true, permissions: [] })))
ok('sin poder pedir, no', !veTusPedidos(usuario({ permissions: ['calendario.view', 'escuadron.contar'] })))
ok('una cuenta externa, nunca', !veTusPedidos(usuario({ es_externo: true, permissions: ['escuadron.pedir'] })))
ok('sin usuario, no', !veTusPedidos(null))
ok('se dice «a la oficina del Escuadrón»', aLaHerramienta(requisitoDe('/escuadron')?.nombre ?? '') === 'a la oficina del Escuadrón')
ok('sin el permiso no entra', !puedeEntrar('/escuadron', usuario({ permissions: ['calendario.view', 'ai.don_tino'] })))
ok('con el permiso, sí', puedeEntrar('/escuadron', usuario({ permissions: ['escuadron.oficina'] })))
ok('el permiso de antes (ai.clara) ya no alcanza', !puedeEntrar('/escuadron', usuario({ permissions: ['ai.clara'] })))
ok('el superadmin, sí', puedeEntrar('/escuadron', usuario({ is_superuser: true, permissions: [] })))
for (const mundo of ['tienda_inglesa', 'tienda_express', 'redexpres', 'tienda_viajes', 'tienda_farma']) {
  ok(`/escuadron está en ${mundo}`, rutaEnMundo('/escuadron', mundo))
}

console.log('Medios y finanzas en todos los mundos; la planilla, solo en Redexpres (20/11/2026)')
for (const ruta of ['/dashboard', '/canales', '/campaigns', '/analytics', '/settings', '/facturacion', '/facturacion/cuentas']) {
  ok(`${ruta} está en Redexpres`, rutaEnMundo(ruta, 'redexpres'))
  ok(`${ruta} está en Tienda Viajes`, rutaEnMundo(ruta, 'tienda_viajes'))
}
ok('la planilla no está en Tienda Inglesa', !rutaEnMundo('/redexpres/planilla', 'tienda_inglesa'))
ok('la planilla está en Redexpres', rutaEnMundo('/redexpres/planilla', 'redexpres'))
// '/redexpres' agrupa la planilla y Mi pedido, que piden cosas distintas: vale
// que tengan su permiso las pantallas de adentro.
const sinPermiso = RUTAS_DE_MUNDO.filter(r =>
  !requisitoDe(r.prefijo) && !REQUISITOS.some(q => q.prefijo.startsWith(r.prefijo + '/')))
ok('cada herramienta de un mundo tiene su permiso', sinPermiso.length === 0, sinPermiso.map(r => r.prefijo).join())

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
