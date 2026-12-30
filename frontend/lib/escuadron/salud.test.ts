/**
 * Las pruebas del panel «Salud de la plataforma» en palabras (22/12/2026): hace cuánto se probó, en hora de
 * Montevideo; lo que no anda primero y las críticas arriba; los filtros; cada área con lo peor primero; la ruta para
 * abrir la pantalla (solo propia); el error en una frase; lo vencido no cuenta como que anda; lo de la copia cuenta;
 * y «todo anda» solo si hoy se probó algo en producción. Sin navegador: `npm run test:escuadron`.
 */
import {
  botonDeSalud, contar, cuandoCorto, errorEnUnaFrase, estadoDe, estadosConCuenta, filtrar, grupoDeArea, haceCuanto, loQueNoAnda,
  loQueNoAndaEnLaCopia, loQueSePuedeDecir, minutosDe, nombreCortoDeArea, nombreDeQuien, peorDe, porArea, porcentaje, restoDelNombreDeArea,
  resultadoDe, rutaParaAbrir, versionCorta, type AreaDeSalud, type FuncionDeSalud, type ResultadoDeSalud,
  type SaludDeLaPlataforma,
} from './salud'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

// El martes 22/12/2026 a las 8:00 de Montevideo (11:00 en UTC).
const AHORA = new Date('2026-12-22T11:00:00Z')
const HACE = (min: number) => new Date(AHORA.getTime() - min * 60_000).toISOString()

const resultado = (estado: ResultadoDeSalud['estado'], extra: Partial<ResultadoDeSalud> = {}): ResultadoDeSalud => ({
  estado, desde_at: HACE(60), probado_at: HACE(60), ms: 1000, avisos: [], error: null, detalle: null, evidencia: false,
  url: null, origen: 'humo', quien: 'ramiro', fallas_seguidas: estado === 'no_anda' ? 1 : 0, ultima_vez_anduvo_at: null,
  vencida: false, historial: [], ...extra,
})
// Lo que hace el servidor (salud_plataforma.actual): producción si no anda o si está al día; si no, la mejor de las dos.
function actualDe(prod: ResultadoDeSalud | null, copia: ResultadoDeSalud | null): FuncionDeSalud['actual'] {
  const como = (r: ResultadoDeSalud, entorno: 'produccion' | 'copia') => ({ entorno, estado: r.estado, vencida: r.vencida, probado_at: r.probado_at })
  if (prod && (prod.estado === 'no_anda' || (prod.estado === 'anda' && !prod.vencida))) return como(prod, 'produccion')
  const candidatos: [ResultadoDeSalud, 'produccion' | 'copia'][] = []
  if (prod) candidatos.push([prod, 'produccion'])
  if (copia) candidatos.push([copia, 'copia'])
  if (!candidatos.length) return null
  const orden = (r: ResultadoDeSalud) => `${r.vencida ? 0 : 1}${r.estado !== 'no_se_pudo' ? 1 : 0}${r.probado_at ?? ''}`
  const [r, e] = candidatos.sort((a, b) => orden(b[0]).localeCompare(orden(a[0])))[0]
  return como(r, e)
}
const funcion = (clave: string, extra: Partial<FuncionDeSalud> = {}): FuncionDeSalud => {
  const f: FuncionDeSalud = {
    clave, area: clave.split('.')[0], nombre: clave, ruta: null, tipo: 'funcion', critica: 'media', usa_ia: false,
    donde: 'produccion', frecuencia: 'diaria', produccion: null, copia: null, actual: null, ...extra,
  }
  return extra.actual !== undefined ? f : { ...f, actual: actualDe(f.produccion, f.copia) }
}

console.log('Hace cuánto y cuándo')
igual('minutos', haceCuanto(HACE(12), AHORA), { unidad: 'minutos', n: 12 })
igual('horas', haceCuanto(HACE(150), AHORA), { unidad: 'horas', n: 3 })
igual('días', haceCuanto(HACE(60 * 24 * 3), AHORA), { unidad: 'dias', n: 3 })
igual('sin fecha', haceCuanto(null, AHORA), null)
igual('hoy, en hora de Montevideo (no la UTC)', cuandoCorto('2026-12-22T09:52:00Z', AHORA), { cuando: 'hoy', fecha: '22/12', hora: '6:52' })
igual('a las 23 de Montevideo del lunes es «ayer», aunque en UTC ya sea martes', cuandoCorto('2026-12-22T02:00:00Z', AHORA),
  { cuando: 'ayer', fecha: '21/12', hora: '23:00' })
igual('otra fecha', cuandoCorto('2026-12-18T09:40:00Z', AHORA), { cuando: 'fecha', fecha: '18/12', hora: '6:40' })

console.log('La corrida')
const corrida = { id: 'x', origen: 'humo', entorno: 'produccion', empezo_at: '2026-12-22T09:40:00Z', termino_at: '2026-12-22T09:54:20Z',
  commit: 'a791b4bc0123', andan: 1, no_andan: 0, no_se_pudo: 0, costo_ia_usd: 0.24, notas: null, quien: 'ramiro' }
igual('tardó 14 minutos', minutosDe(corrida), 14)
igual('sin terminar, null', minutosDe({ ...corrida, termino_at: null }), null)
igual('la versión corta', versionCorta('a791b4bc0123'), 'a791b4b')
igual('en una PC, dev', versionCorta('dev'), 'dev')

console.log('Lo que no anda, primero las críticas')
const rrss = funcion('rrss.validar-planilla', { critica: 'alta', produccion: resultado('no_anda', { desde_at: HACE(30) }) })
const cenefa = funcion('cenefas.generar-lote', { critica: 'alta', produccion: resultado('no_anda', { desde_at: HACE(600) }) })
const guia = funcion('general.guia', { critica: 'baja', produccion: resultado('no_anda', { desde_at: HACE(9000) }) })
const anda = funcion('precios.buscar', { critica: 'alta', produccion: resultado('anda') })
const vip = funcion('clientes-vip.pantalla', { critica: 'alta', produccion: resultado('no_se_pudo', { error: 'sin permiso' }) })
const nunca = funcion('admin.roles', { critica: 'baja' })
const vieja = funcion('listas.cambios', { produccion: resultado('anda', { vencida: true }) })
const todas = [guia, anda, rrss, vip, cenefa, nunca, vieja]
igual('las críticas arriba y, entre ellas, la que falla hace más', loQueNoAnda(todas).map(f => f.clave),
  ['cenefas.generar-lote', 'rrss.validar-planilla', 'general.guia'])
igual('«no se pudo» no cuenta como que anda ni como falla', [estadoDe(vip), estadoDe(nunca)], ['no_se_pudo', 'nunca'])
igual('una verde vieja no cuenta como que anda: está vencida', estadoDe(vieja), 'vencida')

console.log('Lo que solo se prueba en la copia cuenta')
const soloCopia = funcion('tablero.archivadas', { frecuencia: 'semanal', copia: resultado('anda', { origen: 'exploratoria', quien: 'martina' }) })
igual('anda en la copia y nunca en producción: anda (en la copia)', [estadoDe(soloCopia), soloCopia.actual?.entorno], ['anda', 'copia'])
igual('el resultado que se muestra es el de la copia', resultadoDe(soloCopia)?.quien, 'martina')
const grisYCopia = funcion('clientes-vip.cargar', { produccion: resultado('no_se_pudo', { error: 'sin permiso (a propósito)' }), copia: resultado('no_anda', { probado_at: HACE(30) }) })
igual('gris a propósito en producción y roto en la copia: no anda (en la copia)', [estadoDe(grisYCopia), grisYCopia.actual?.entorno], ['no_anda', 'copia'])
igual('y entra en «Lo que no anda»: cuenta en el número, así que va en la lista', loQueNoAnda([grisYCopia]).length, 1)

console.log('El número y la lista coinciden (29/12: arriba decía 4 y la lista roja mostraba 1)')
// Lo que había en producción el 29/12/2026: una falla en producción y tres que vio Ramiro en la copia (dos que en
// producción nunca se probaron y una que en producción «no se pudo»), más una de la copia que producción vio andar
// después.
const comparar = funcion('precios.comparar-con-tienda', { critica: 'alta', produccion: resultado('no_anda', { desde_at: HACE(40), error: '503: No se pudo traer el catálogo' }) })
const cantidades = funcion('redexpres.cargar-cantidades', { critica: 'alta', copia: resultado('no_anda', { origen: 'exploratoria', desde_at: HACE(60 * 24 * 6), probado_at: HACE(60 * 24 * 6) }) })
const factura = funcion('finanzas.confirmar-factura', { copia: resultado('no_anda', { origen: 'exploratoria', desde_at: HACE(60 * 24 * 6), probado_at: HACE(60 * 24 * 6) }) })
const corridas = funcion('cenefas.corridas', { critica: 'baja', produccion: resultado('no_se_pudo', { error: 'sin navegador en la nube', probado_at: HACE(45) }),
  copia: resultado('no_anda', { origen: 'exploratoria', probado_at: HACE(300) }) })
const loteArreglado = funcion('cenefas.generar-lote', { critica: 'alta', produccion: resultado('anda', { probado_at: HACE(40) }),
  copia: resultado('no_anda', { origen: 'exploratoria', probado_at: HACE(300) }) })
const del29 = [loteArreglado, corridas, factura, anda, comparar, cantidades, nunca]
igual('cuenta 4 que no andan', contar(del29).no_anda, 4)
igual('y la lista trae las 4: primero lo de todos los días (producción antes que la copia), después la semanal y la que se usa poco',
  loQueNoAnda(del29).map(f => f.clave),
  ['precios.comparar-con-tienda', 'redexpres.cargar-cantidades', 'finanzas.confirmar-factura', 'cenefas.corridas'])
igual('ninguna de las 4 se repite en los avisos de la copia', loQueNoAndaEnLaCopia(del29).map(f => f.clave), [])
igual('las cuentas suman el total', Object.values(contar(del29)).reduce((s, n) => s + n, 0), del29.length)
for (const [nombre, lista] of [['con las de la prueba', todas], ['con las del 29/12', del29], ['con todas juntas', [...todas, ...del29]]] as const) {
  igual(`número = largo de la lista (${nombre})`, contar([...lista]).no_anda, loQueNoAnda([...lista]).length)
}

console.log('Lo que encontró el Escuadrón en la copia')
const copiaNueva = funcion('tablero.mover', { copia: resultado('no_anda', { origen: 'exploratoria', probado_at: HACE(10) }),
  produccion: resultado('anda', { probado_at: HACE(300) }) })
const copiaVieja = funcion('tablero.buscar', { copia: resultado('no_anda', { probado_at: HACE(900) }),
  produccion: resultado('anda', { probado_at: HACE(60) }) })
const copiaSinProd = funcion('admin.roles', { critica: 'baja', copia: resultado('no_anda') })
const enLasDos = funcion('rrss.excel', { critica: 'alta', copia: resultado('no_anda'), produccion: resultado('no_anda') })
const grisYCopiaVieja = funcion('clientes-vip.subir', { produccion: resultado('no_se_pudo', { probado_at: HACE(30) }),
  copia: resultado('no_anda', { probado_at: HACE(60 * 24 * 20), vencida: true }) })
igual('queda como aviso: la de la copia más nueva que una verde de producción al día, y una vieja con producción en gris',
  loQueNoAndaEnLaCopia([copiaNueva, copiaVieja, copiaSinProd, enLasDos, grisYCopiaVieja]).map(f => f.clave), ['clientes-vip.subir', 'tablero.mover'])
igual('esas dos no cuentan como «no anda» (por eso van aparte)', [estadoDe(copiaNueva), estadoDe(grisYCopiaVieja)], ['anda', 'no_se_pudo'])
igual('la que nunca se probó en producción ya está en «Lo que no anda»: no se repite', loQueNoAnda([copiaSinProd]).map(f => f.clave), ['admin.roles'])
igual('el nombre de quien, con mayúscula', [nombreDeQuien('ramiro'), nombreDeQuien(null)], ['Ramiro', null])

console.log('Los filtros')
igual('no anda', filtrar(todas, 'no_anda').length, 3)
igual('críticas', filtrar(todas, 'criticas').map(f => f.clave).sort(),
  ['cenefas.generar-lote', 'clientes-vip.pantalla', 'precios.buscar', 'rrss.validar-planilla'])
igual('sin probar: nunca o vencidas', filtrar(todas, 'sin_probar').map(f => f.clave), ['admin.roles', 'listas.cambios'])
igual('todo', filtrar(todas, 'todo').length, 7)

console.log('«Todo anda» solo si hoy se probó algo')
const panel = (funciones: FuncionDeSalud[], hoy: number): SaludDeLaPlataforma => ({
  ahora: AHORA.toISOString(), corridas: {}, falta_la_de_la_manana: false, areas: [], funciones,
  resumen: { anda: 0, no_anda: 0, no_se_pudo: 0, nunca: 0, vencidas: 0, total: funciones.length, probadas_en_produccion_hoy: hoy, cobertura_7_dias: { probadas: 0, total: 1 } },
})
igual('sin nada probado en producción (la cuenta no está, el login falló): no se dice que anda', loQueSePuedeDecir(panel([nunca, vieja], 0)), 'nada_probado')
igual('con pruebas de hoy y nada rojo: todo anda', loQueSePuedeDecir(panel([anda], 12)), 'todo_anda')
igual('con algo rojo en producción: hay fallas', loQueSePuedeDecir(panel([anda, rrss], 12)), 'hay_fallas')

console.log('El botón de la oficina (30/12: el panel se abre en una ventana; en la página, una línea)')
igual('mientras se pide por primera vez: está mirando', botonDeSalud(null, false), { tipo: 'cargando' })
igual('si no se pudo traer: lo dice (y el botón vuelve a probar)', botonDeSalud(null, true), { tipo: 'error' })
const conLaDeLaManana = { ...panel(del29, 30), corridas: { 'humo-produccion': corrida } }
igual('«4 cosas no andan · última prueba hoy 6:40»: las mismas 4 de la lista de la ventana',
  botonDeSalud(conLaDeLaManana, false),
  { tipo: 'listo', dice: 'hay_fallas', fallas: 4, ultima: { cuando: 'hoy', fecha: '22/12', hora: '6:40' }, desactualizado: false })
igual('el número del botón es el largo de la lista de la ventana', (() => {
  const b = botonDeSalud(conLaDeLaManana, false)
  return b.tipo === 'listo' ? b.fallas : -1
})(), loQueNoAnda(del29).length)
igual('todo anda, sin la prueba de la mañana: sin hora', botonDeSalud(panel([anda], 12), false),
  { tipo: 'listo', dice: 'todo_anda', fallas: 0, ultima: null, desactualizado: false })
igual('hoy no se probó nada: no dice que anda', (() => {
  const b = botonDeSalud(panel([nunca, vieja], 0), false)
  return b.tipo === 'listo' ? b.dice : b.tipo
})(), 'nada_probado')
igual('la de la mañana de ayer dice «ayer», en hora de Montevideo',
  (() => {
    const b = botonDeSalud({ ...panel([anda], 3), corridas: { 'humo-produccion': { ...corrida, empezo_at: '2026-12-21T09:41:00Z' } } }, false)
    return b.tipo === 'listo' ? b.ultima : null
  })(), { cuando: 'ayer', fecha: '21/12', hora: '6:41' })
igual('si después no se pudo actualizar: lo último que se supo, marcado', (() => {
  const b = botonDeSalud(conLaDeLaManana, true)
  return b.tipo === 'listo' ? [b.fallas, b.desactualizado] : null
})(), [4, true])

console.log('Por área')
const areas: AreaDeSalud[] = [
  { clave: 'rrss', nombre: 'RRSS', noche: 'martes', peor: 'no_anda', anda: 0, no_anda: 1, no_se_pudo: 0, vencida: 0, nunca: 0 },
  { clave: 'precios', nombre: 'Precios', noche: 'jueves', peor: 'anda', anda: 1, no_anda: 0, no_se_pudo: 0, vencida: 0, nunca: 0 },
  { clave: 'medios', nombre: 'Medios', noche: 'miercoles', peor: 'nunca', anda: 0, no_anda: 0, no_se_pudo: 0, vencida: 0, nunca: 0 },
]
const rrssBien = funcion('rrss.excel', { critica: 'alta', produccion: resultado('anda') })
igual('sin las áreas vacías', porArea(areas, [anda, rrssBien, rrss]).map(g => g.area.clave), ['rrss', 'precios'])
igual('dentro del área, lo que no anda primero', porArea(areas, [rrssBien, rrss])[0].funciones.map(f => f.clave),
  ['rrss.validar-planilla', 'rrss.excel'])
// En el orden del menú: precios (anda todo), medios (nunca probada), listas (no se pudo), rrss (no anda), cenefas (no anda x2).
const delMenu: AreaDeSalud[] = ['precios', 'medios', 'listas', 'rrss', 'cenefas'].map(clave => (
  { clave, nombre: clave, noche: 'lunes', peor: 'anda', anda: 0, no_anda: 0, no_se_pudo: 0, vencida: 0, nunca: 0 }))
const deTodas = [
  anda,
  funcion('medios.ga4'),
  funcion('listas.crear', { produccion: resultado('no_se_pudo') }), funcion('listas.borrar', { produccion: resultado('anda') }),
  rrss, rrssBien,
  cenefa, funcion('cenefas.editor', { produccion: resultado('no_anda') }), funcion('cenefas.informe', { produccion: resultado('no_se_pudo') }),
]
igual('por gravedad: primero lo que no anda (la que tiene más, antes), después lo que no se pudo probar, lo sin probar y al final lo que anda todo',
  porArea(delMenu, deTodas).map(g => g.area.clave), ['cenefas', 'rrss', 'listas', 'medios', 'precios'])
igual('los chips de un área cuentan todas sus funciones, aunque el filtro muestre menos',
  porArea(delMenu, deTodas, filtrar(deTodas, 'no_anda')).map(g => [g.area.clave, g.cuentas.no_anda, g.cuentas.no_se_pudo, g.cuentas.anda, g.funciones.length]),
  [['cenefas', 2, 1, 0, 2], ['rrss', 1, 0, 1, 1]])
igual('la suma de «no anda» de las áreas es el número de arriba',
  porArea(delMenu, deTodas).reduce((s, g) => s + g.cuentas.no_anda, 0), contar(deTodas).no_anda)
igual('el peor de unas cuentas', [peorDe(contar([anda, vieja])), peorDe(contar([anda])), peorDe(contar([]))], ['vencida', 'anda', 'nunca'])

console.log('La tarjeta y la ventana de un área (29/12: todo el detalle en ventanas)')
igual('los chips de la tarjeta: solo lo que tiene algo, del peor al mejor',
  estadosConCuenta(contar(deTodas.filter(f => f.area === 'cenefas'))), ['no_anda', 'no_se_pudo'])
igual('sin funciones, sin chips', estadosConCuenta(contar([])), [])
const deCenefas = grupoDeArea(delMenu, deTodas, 'cenefas')
igual('la ventana de un área: sus cuentas y sus funciones, lo peor primero (y lo de todos los días antes)',
  [deCenefas?.area.clave, deCenefas?.cuentas.no_anda, deCenefas?.funciones.map(f => f.clave)],
  ['cenefas', 2, ['cenefas.generar-lote', 'cenefas.editor', 'cenefas.informe']])
const cenefasNoAnda = grupoDeArea(delMenu, deTodas, 'cenefas', 'no_anda')
igual('con un filtro, la ventana muestra lo que pasa el filtro (los chips siguen contando todo)',
  [cenefasNoAnda?.funciones.length, cenefasNoAnda?.cuentas.no_se_pudo], [2, 1])
igual('es el mismo grupo que su tarjeta', JSON.stringify(grupoDeArea(delMenu, deTodas, 'rrss')),
  JSON.stringify(porArea(delMenu, deTodas).find(g => g.area.clave === 'rrss')))
igual('si con el filtro no queda nada, no se abre vacía', grupoDeArea(delMenu, deTodas, 'precios', 'no_anda'), null)
igual('un área que ya no está, tampoco', grupoDeArea(delMenu, deTodas, 'no-existe'), null)

console.log('El nombre corto de un área')
igual('lo de antes de los dos puntos', nombreCortoDeArea('Redexpres: la planilla de pedidos y Mi pedido'), 'Redexpres')
igual('hasta « y »', nombreCortoDeArea('Buscar precios y Buscar gemelos'), 'Buscar precios')
igual('sin paréntesis', nombreCortoDeArea('Clientes VIP (confidencial)'), 'Clientes VIP')
igual('hasta la primera coma', nombreCortoDeArea('Listas de monitoreo, Relacionadas, Buscar pares y Mi surtido'), 'Listas de monitoreo')
igual('el que ya es corto queda igual', nombreCortoDeArea('Mis tareas'), 'Mis tareas')
igual('el resto: lo de después de los dos puntos, con mayúscula', restoDelNombreDeArea('General: inicio, Materiales y la Guía'), 'Inicio, Materiales y la Guía')
igual('el resto: el nombre entero si el corto lo recortó', restoDelNombreDeArea('Buscar precios y Buscar gemelos'), 'Buscar precios y Buscar gemelos')
igual('sin resto si el corto lo dice todo', restoDelNombreDeArea('Mis tareas'), null)

console.log('Abrir la pantalla y el error')
igual('la url que dejó la prueba', rutaParaAbrir(funcion('a.b', { ruta: '/x', produccion: resultado('no_anda', { url: '/materiales/cenefas' }) })), '/materiales/cenefas')
igual('si no, la ruta del mapa (sin lo que va después del espacio)', rutaParaAbrir(funcion('a.b', { ruta: '/redes-sociales/validacion (Legales)' })), '/redes-sociales/validacion')
igual('nunca otro sitio', rutaParaAbrir(funcion('a.b', { ruta: '//otro.com', produccion: resultado('no_anda', { url: 'https://otro.com' }) })), null)
igual('nunca javascript:', rutaParaAbrir(funcion('a.b', { ruta: 'javascript:alert(1)' })), null)
igual('el error en una frase', errorEnUnaFrase('\n  502 al validar la placa\nTraceback…'), '502 al validar la placa')
igual('recortado', errorEnUnaFrase('x'.repeat(200), 10), 'xxxxxxxxx…')
igual('el porcentaje', [porcentaje(212, 347), porcentaje(1, 0), porcentaje(5, 4)], [61, 0, 100])

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
