/**
 * Las pruebas del panel «Salud de la plataforma» en palabras (22/12/2026): hace cuánto se probó, en hora de
 * Montevideo; lo que no anda primero y las críticas arriba; los filtros; cada área con lo peor primero; la ruta para
 * abrir la pantalla (solo propia) y el error en una frase. Sin navegador: `npm run test:escuadron`.
 */
import {
  cuandoCorto, errorEnUnaFrase, estadoDe, filtrar, haceCuanto, loQueNoAnda, loQueNoAndaEnLaCopia, minutosDe,
  nombreDeQuien, porArea, porcentaje, rutaParaAbrir, versionCorta, type AreaDeSalud, type FuncionDeSalud, type ResultadoDeSalud,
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
const funcion = (clave: string, extra: Partial<FuncionDeSalud> = {}): FuncionDeSalud => ({
  clave, area: clave.split('.')[0], nombre: clave, ruta: null, tipo: 'funcion', critica: 'media', usa_ia: false,
  donde: 'produccion', produccion: null, copia: null, ...extra,
})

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

console.log('Lo que encontró el Escuadrón en la copia')
const copiaNueva = funcion('tablero.mover', { copia: resultado('no_anda', { origen: 'exploratoria', probado_at: HACE(10) }),
  produccion: resultado('anda', { probado_at: HACE(300) }) })
const copiaVieja = funcion('tablero.buscar', { copia: resultado('no_anda', { probado_at: HACE(900) }),
  produccion: resultado('anda', { probado_at: HACE(60) }) })
const copiaSinProd = funcion('admin.roles', { critica: 'baja', copia: resultado('no_anda') })
const enLasDos = funcion('rrss.excel', { critica: 'alta', copia: resultado('no_anda'), produccion: resultado('no_anda') })
igual('la de la copia más nueva que la de producción, y la que nunca se probó en producción',
  loQueNoAndaEnLaCopia([copiaNueva, copiaVieja, copiaSinProd, enLasDos]).map(f => f.clave), ['tablero.mover', 'admin.roles'])
igual('el nombre de quien, con mayúscula', [nombreDeQuien('ramiro'), nombreDeQuien(null)], ['Ramiro', null])

console.log('Los filtros')
igual('no anda', filtrar(todas, 'no_anda').length, 3)
igual('críticas', filtrar(todas, 'criticas').map(f => f.clave).sort(),
  ['cenefas.generar-lote', 'clientes-vip.pantalla', 'precios.buscar', 'rrss.validar-planilla'])
igual('sin probar: nunca o vencidas', filtrar(todas, 'sin_probar').map(f => f.clave), ['admin.roles', 'listas.cambios'])
igual('todo', filtrar(todas, 'todo').length, 7)

console.log('Por área')
const areas: AreaDeSalud[] = [
  { clave: 'rrss', nombre: 'RRSS', noche: 'martes', peor: 'no_anda', anda: 0, no_anda: 1, no_se_pudo: 0, nunca: 0 },
  { clave: 'precios', nombre: 'Precios', noche: 'jueves', peor: 'anda', anda: 1, no_anda: 0, no_se_pudo: 0, nunca: 0 },
  { clave: 'medios', nombre: 'Medios', noche: 'miercoles', peor: 'nunca', anda: 0, no_anda: 0, no_se_pudo: 0, nunca: 0 },
]
const rrssBien = funcion('rrss.excel', { critica: 'alta', produccion: resultado('anda') })
igual('en el orden del servidor, sin las áreas vacías', porArea(areas, [anda, rrssBien, rrss]).map(g => g.area.clave), ['rrss', 'precios'])
igual('dentro del área, lo que no anda primero', porArea(areas, [rrssBien, rrss])[0].funciones.map(f => f.clave),
  ['rrss.validar-planilla', 'rrss.excel'])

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
