/**
 * Pruebas de los permisos en Administración (lib/admin/permisos.ts): cada
 * permiso del servidor tiene su lugar, una sola vez, y en el orden del menú.
 *
 *     npm run test:permisos
 */
import * as fs from 'fs'
import * as path from 'path'
import {
  NECESITA, SECCIONES, alternarPermiso, armarSecciones, cambiarElRolPierdeAjustes, clavesConLugar, permisosDelRol,
} from './permisos'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}

// Los permisos del servidor, leídos de ALL_PERMISSIONS en role.py.
function permisosDelServidor(): string[] {
  const candidatos = [
    path.resolve(process.cwd(), '../backend/app/models/role.py'),
    path.resolve(process.cwd(), 'backend/app/models/role.py'),
  ]
  const archivo = candidatos.find(c => fs.existsSync(c))
  if (!archivo) throw new Error('No encontré backend/app/models/role.py')
  const texto = fs.readFileSync(archivo, 'utf8')
  const desde = texto.indexOf('ALL_PERMISSIONS')
  const hasta = texto.indexOf('\n}', desde)
  const bloque = texto.slice(desde, hasta)
  return Array.from(bloque.matchAll(/^\s+"([a-z0-9_.]+)":/gm)).map(m => m[1])
}

const delServidor = permisosDelServidor()
const conLugar = clavesConLugar()

console.log('Cada permiso del servidor tiene su lugar')
ok('se leyeron los permisos del servidor', delServidor.length > 30, String(delServidor.length))
const sinLugar = delServidor.filter(p => !conLugar.includes(p))
ok('ninguno sin lugar en el panel', sinLugar.length === 0, sinLugar.join(', '))
const deMas = conLugar.filter(p => !delServidor.includes(p))
ok('ninguno en el panel que el servidor no tenga', deMas.length === 0, deMas.join(', '))
const repetidos = conLugar.filter((p, i) => conLugar.indexOf(p) !== i)
ok('ninguno dos veces', repetidos.length === 0, repetidos.join(', '))

console.log('Una casilla por pantalla (Ivan, 03/12/2026)')
const entrar = SECCIONES.flatMap(s => s.pantallas.map(p => p.permisos[0]))
const entrarRepetidos = entrar.filter((p, i) => entrar.indexOf(p) !== i)
ok('ninguna pantalla comparte la casilla de entrar con otra', entrarRepetidos.length === 0, entrarRepetidos.join(', '))
const pantalla = (nombre: string) => SECCIONES.flatMap(s => s.pantallas).find(p => p.nombre === nombre)
const pantallaDe = (seccion: string, nombre: string) =>
  SECCIONES.find(s => s.titulo === seccion)?.pantallas.find(p => p.nombre === nombre)
for (const [nombre, permiso] of [
  ['Calendario', 'calendario.view'], ['Mis tareas', 'tareas.view'], ['Tablero', 'tablero.view'],
  ['Colocación', 'colocacion.view'], ['Cenefas', 'cenefas.view'], ['Convertidor', 'cenefas.convertidor.view'],
  ['Diccionario', 'cenefas.diccionario'], ['Validación de RRSS', 'rrss.view'], ['Dashboard', 'analytics.view'],
  ['Analytics GA4', 'analytics.ga4.view'], ['Campañas', 'analytics.campanas.view'],
  ['Análisis IA (La Triada)', 'ai.triada'], ['Conexiones', 'connections.view'], ['Clientes VIP', 'clientes_vip.view'],
  ['Planilla de pedidos', 'redexpres.view'], ['Dashboard de Finanzas', 'facturacion.view'], ['Cuentas', 'facturacion.manage'],
  ['Buscar precios', 'precios.search'], ['Listas de monitoreo', 'precios.listas'],
  ['Productos Tienda Inglesa', 'precios.productos_ti'], ['La oficina del Escuadrón', 'escuadron.oficina'], ['Don Tino, el asistente', 'ai.don_tino'],
] as const) {
  ok(`${nombre}: se entra con ${permiso}`, pantalla(nombre)?.permisos[0] === permiso, pantalla(nombre)?.permisos[0])
}
ok('Packaging / Pedido: se entra con su permiso',
  pantallaDe('Packaging', 'Pedido')?.permisos[0] === 'packaging.pedido.view',
  pantallaDe('Packaging', 'Pedido')?.permisos[0])
ok('Packaging / Tablero: se entra con su permiso',
  pantallaDe('Packaging', 'Tablero')?.permisos[0] === 'packaging.tablero.view',
  pantallaDe('Packaging', 'Tablero')?.permisos[0])
// Ivan (20/12/2026): «en los permisos de la oficina, agregar el listado de personas habilitadas».
ok('pedirle cambios al Escuadrón va en los permisos de la oficina, abajo de entrar',
  pantallaDe('Escuadrón Lechuza', 'La oficina del Escuadrón')?.permisos.join() === 'escuadron.oficina,escuadron.pedir',
  pantallaDe('Escuadrón Lechuza', 'La oficina del Escuadrón')?.permisos.join())

console.log('En el orden del menú')
const titulos = SECCIONES.map(s => s.titulo)
ok('las secciones van como en el menú', titulos.join(' > ') ===
  'Calendario y tareas > Materiales > Redes sociales > Medios > Loyalty > Redexpres > Finanzas > Comercial > Packaging > Escuadrón Lechuza > Guía > Administración',
  titulos.join(' > '))

console.log('Cómo se arma')
const defs = delServidor.map(key => ({ key, description: key }))
const todo = armarSecciones(defs)
ok('con todos, ninguna sección «Otros»', !todo.some(s => s.titulo === 'Otros'))
const soloVer = armarSecciones(defs.filter(d => d.key.endsWith('.view')))
ok('solo lectura: no aparece Buscar precios (no tiene nada .view)',
  !soloVer.flatMap(s => s.pantallas).some(p => p.nombre === 'Buscar precios'))
ok('solo lectura: Mis tareas sí', soloVer.flatMap(s => s.pantallas).some(p => p.nombre === 'Mis tareas'))
ok('solo lectura: del Calendario, solo entrar',
  soloVer.flatMap(s => s.pantallas).find(p => p.nombre === 'Calendario')?.permisos.map(d => d.key).join() === 'calendario.view')
const conUnoNuevo = armarSecciones([...defs, { key: 'algo.nuevo', description: 'Algo nuevo' }])
ok('uno sin lugar sale al final, en «Otros»', conUnoNuevo[conUnoNuevo.length - 1].titulo === 'Otros' &&
  conUnoNuevo[conUnoNuevo.length - 1].pantallas[0].permisos[0].key === 'algo.nuevo')

// Pedirle cambios alcanza solo (21/12/2026; a la mañana iba con la oficina): Ivan, «cualquier usuario que tenga el
// permiso habilitado para poder pedir cambios dentro de la plataforma». Sin la oficina ve y aprueba su plan en «Tus
// pedidos». Las casillas se tildan cada una por su lado.
console.log('Pedirle cambios alcanza solo, sin la oficina')
const lista = (s: Set<string>) => [...s].sort().join()
const soloCalendario = new Set(['calendario.view'])
const conPedir = alternarPermiso(soloCalendario, 'escuadron.pedir')
ok('tildar «Pedirle cambios…» no tilda la oficina',
  lista(conPedir) === 'calendario.view,escuadron.pedir', lista(conPedir))
ok('no toca lo que recibe', lista(soloCalendario) === 'calendario.view', lista(soloCalendario))
const conLasDos = alternarPermiso(conPedir, 'escuadron.oficina')
ok('se puede sumar la oficina aparte', lista(conLasDos) === 'calendario.view,escuadron.oficina,escuadron.pedir', lista(conLasDos))
const sinOficina = alternarPermiso(conLasDos, 'escuadron.oficina')
ok('destildar la oficina deja pedir', lista(sinOficina) === 'calendario.view,escuadron.pedir', lista(sinOficina))
const sinPedir = alternarPermiso(conLasDos, 'escuadron.pedir')
ok('destildar pedir deja la oficina', lista(sinPedir) === 'calendario.view,escuadron.oficina', lista(sinPedir))
const soloOficina = alternarPermiso(soloCalendario, 'escuadron.oficina')
ok('tildar la oficina no tilda pedir', lista(soloOficina) === 'calendario.view,escuadron.oficina', lista(soloOficina))
ok('los demás se alternan solos', lista(alternarPermiso(soloCalendario, 'calendario.edit')) === 'calendario.edit,calendario.view'
  && lista(alternarPermiso(soloCalendario, 'calendario.view')) === '')
ok('una clave del prototipo no suma nada raro', lista(alternarPermiso(new Set(), 'constructor')) === 'constructor',
  lista(alternarPermiso(new Set(), 'constructor')))
// Lo mismo que el servidor (escuadron_pizarra.puede_pedir_cambios): pedir no necesita la oficina.
ok('pedir no necesita la oficina, como en el servidor', !('escuadron.pedir' in NECESITA))
for (const [permiso, necesita] of Object.entries(NECESITA)) {
  ok(`${permiso} y ${necesita} existen en el servidor`, delServidor.includes(permiso) && delServidor.includes(necesita))
}

// H-011: cambiar el rol en la fila reemplaza los permisos; si se habían ajustado a mano, se pregunta antes.
console.log('Cambiar el rol avisa si se pierden ajustes a mano')
const usuario = { permissions: ['calendario.view', 'calendario.edit', 'tareas.view'] }
const lector = { permissions: ['calendario.view', 'calendario.edit', 'tareas.view'], view_only: true }
ok('lo que siembra un rol es lo suyo', permisosDelRol(usuario).join() === 'calendario.view,calendario.edit,tareas.view')
ok('uno de solo lectura siembra solo los «.view»', permisosDelRol(lector).join() === 'calendario.view,tareas.view')
ok('sin rol, nada', permisosDelRol(null).length === 0)
ok('con los del rol tal cual, no pregunta',
  !cambiarElRolPierdeAjustes(['tareas.view', 'calendario.edit', 'calendario.view'], usuario))
ok('con uno sumado a mano, pregunta', cambiarElRolPierdeAjustes([...usuario.permissions, 'precios.search'], usuario))
ok('con uno sacado a mano, pregunta', cambiarElRolPierdeAjustes(['calendario.view', 'tareas.view'], usuario))
ok('sin rol y sin permisos, no pregunta', !cambiarElRolPierdeAjustes([], null))
ok('sin rol y con permisos tildados, pregunta', cambiarElRolPierdeAjustes(['calendario.view'], null))
ok('de solo lectura con sus «.view», no pregunta', !cambiarElRolPierdeAjustes(['calendario.view', 'tareas.view'], lector))

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
