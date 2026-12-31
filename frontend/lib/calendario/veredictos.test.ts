/**
 * Revisar imagen por imagen (lib/calendario/veredictos.ts, 31/12/2026). Ivan,
 * con el ejemplo de Tienda Checks: cuatro imágenes, la 1 y la 2 con cambios,
 * la 3 y la 4 aprobadas; «Avanzar»; a la agencia le llega «de los 4 que
 * mandaste, 2 quedaron aprobados y 2 necesitan cambios»; no toca los
 * aprobados y cambia los otros 2.
 *
 *     npm run test:calendario
 */
import {
  NINGUNO, archivosConHistoria, claveDePieza, comoQueda, comoQuedoLaEntrada, conCambiosSinDecirQue, conjuntoDelEnvio, cuentas, decisionDelEnvio,
  estadosConLoGuardado, estadosIniciales, fraseDelResumen, loQueQuedoDeLaRevision, marcasPorArchivo, paraCompararDeEntrada, paraVolverAMandar,
  preguntarPorSinRevisar, reemplazosSugeridos, resumenDeVeredictos, textoAlMandarPorImagen, textoDeLaCuenta,
  vecesQueSeMando, veredictosParaElBorrador, veredictosParaMandar, type EntradaDelHistorial,
} from './veredictos'
import type { ArchivoDeVersion, DetalleEntregas, Version } from './entregas'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const archivo = (id: string, pieza: string, cambios: Partial<ArchivoDeVersion> = {}): ArchivoDeVersion => ({
  id, nombre: `${pieza}.png`, original: `${id}.png`, origen: 'zip', clase: 'imagen', ancho: 1080, alto: 1080,
  pieza, coincide: true, sku: null, ...cambios,
})

const version = (cambios: Partial<Version> = {}): Version => ({
  id: 've-1', faseId: 'fa-1', ronda: 1, estado: 'revision', subidaPor: 7, fecha: '2026-12-31T13:00:00Z',
  decididaEl: null, comentario: null, link: null, corregidas: [], decisiones: [], marcas: [],
  imagenes: [1, 2, 3, 4].map(n => ({ id: `im-${n}`, orden: n - 1, purgada: false, archivo: `ar-${n}` })),
  archivos: [1, 2, 3, 4].map(n => archivo(`ar-${n}`, `Check ${n}`)),
  ...cambios,
})

console.log('\nel conjunto del envío: lo que mandó y lo arrastrado')
const conArrastrados = version({
  imagenes: [{ id: 'im-5', orden: 0, purgada: false, archivo: 'ar-5' }],
  archivos: [archivo('ar-5', 'Check 1', { anterior: 'ar-1' })],
  arrastrados: [{ ...archivo('ar-6', 'Check 3', { anterior: 'ar-3', arrastrado: true, veredicto: 'aprobada', veniaAprobada: true }),
    imagenes: [{ id: 'im-3', orden: 2, purgada: false, archivo: 'ar-6' }] }],
})
const c2 = conjuntoDelEnvio(conArrastrados)
igual('los archivos, primero lo mandado', c2.archivos.map(a => [a.id, a.arrastrado]), [['ar-5', false], ['ar-6', true]])
igual('las imágenes, con las de lo arrastrado al final', c2.imagenes.map(i => [i.id, i.archivo]), [['im-5', 'ar-5'], ['im-3', 'ar-6']])
igual('un envío de antes: nada', conjuntoDelEnvio({ imagenes: [{ id: 'x', orden: 0, purgada: false }] }).archivos, [])
const iniciales = estadosIniciales(c2.archivos)
igual('lo arrastrado arranca aprobado y bloqueado', iniciales['ar-6'], { veredicto: 'aprobada', comentario: '', bloqueada: true })
igual('lo nuevo, sin revisar', iniciales['ar-5'], { veredicto: null, comentario: '', bloqueada: false })
const deLaCadena = estadosIniciales(conjuntoDelEnvio(version({
  archivos: [archivo('ar-1', 'Check 1', { veredicto: 'aprobada' })],
})).archivos)
igual('lo que dijo el anterior de la cadena, como lo dejó y sin bloquear', deLaCadena['ar-1'], { veredicto: 'aprobada', comentario: '', bloqueada: false })

console.log('\nTienda Checks: la 1 y la 2 con cambios, la 3 y la 4 aprobadas')
const v1 = version()
const c1 = conjuntoDelEnvio(v1)
const marcas = marcasPorArchivo([{ imagenId: 'im-1' }, { imagenId: 'im-1' }], c1)
igual('las marcas, por archivo', marcas, { 'ar-1': 2 })
const estados = {
  ...estadosIniciales(c1.archivos),
  'ar-2': { veredicto: 'cambios' as const, comentario: 'El precio en rojo', bloqueada: false },
  'ar-3': { veredicto: 'aprobada' as const, comentario: '', bloqueada: false },
  'ar-4': { veredicto: 'aprobada' as const, comentario: '', bloqueada: false },
}
igual('una marca ya la deja con cambios', comoQueda('ar-1', estados, marcas), 'cambios')
const cuenta = cuentas(c1.archivos, estados, marcas)
igual('las cuentas', cuenta, { aprobadas: 2, cambios: 2, sinRevisar: 0, total: 4 })
igual('cómo se dice', textoDeLaCuenta(cuenta), '2 aprobadas · 2 con cambios')
igual('con cambios, el botón «Avanzar» manda «cambios»', decisionDelEnvio(cuenta, 'terminar'), 'cambios')
igual('lo que va al servidor', veredictosParaMandar(c1.archivos, estados, marcas), [
  { archivoId: 'ar-1', veredicto: 'cambios', comentario: null },
  { archivoId: 'ar-2', veredicto: 'cambios', comentario: 'El precio en rojo' },
  { archivoId: 'ar-3', veredicto: 'aprobada', comentario: null },
  { archivoId: 'ar-4', veredicto: 'aprobada', comentario: null },
])
igual('el aviso verde', textoAlMandarPorImagen(cuenta, 'Publicis'), 'Listo: a Publicis le llega que 2 quedaron aprobadas y 2 necesitan cambios.')
igual('todas dicen qué cambiar', conCambiosSinDecirQue(c1.archivos, estados, marcas, ''), [])
const sinDecir = { ...estados, 'ar-2': { ...estados['ar-2'], comentario: '  ' } }
igual('la 2 no dice qué cambiar', conCambiosSinDecirQue(c1.archivos, sinDecir, marcas, ''), ['ar-2'])
igual('el comentario general alcanza', conCambiosSinDecirQue(c1.archivos, sinDecir, marcas, 'Todo más grande'), [])

console.log('\nlo que quedó sin revisar')
const aMedias = { ...estadosIniciales(c1.archivos), 'ar-3': { veredicto: 'aprobada' as const, comentario: '', bloqueada: false } }
const cuentaAMedias = cuentas(c1.archivos, aMedias, {})
igual('quedan 3 sin revisar', cuentaAMedias.sinRevisar, 3)
igual('si revisó alguna, se pregunta', preguntarPorSinRevisar(cuentaAMedias, 1), true)
igual('sin tocar nada, no (mandar es aprobar todo, como siempre)', preguntarPorSinRevisar(cuentas(c1.archivos, estadosIniciales(c1.archivos), {}), 0), false)
igual('lo sin revisar va aprobado', veredictosParaMandar(c1.archivos, aMedias, {}).map(v => v.veredicto), ['aprobada', 'aprobada', 'aprobada', 'aprobada'])
igual('sin cambios y con todo: «Aprobar y terminar»', decisionDelEnvio({ cambios: 0 }, 'terminar'), 'aprobada')
igual('sin cambios y faltando algo: «Avanzar»', decisionDelEnvio({ cambios: 0 }, 'avanzar'), 'avanzar')
igual('el aviso verde, todas aprobadas', textoAlMandarPorImagen({ aprobadas: 4, cambios: 0, sinRevisar: 0, total: 4 }, 'Publicis'), 'Listo: quedaron todas aprobadas.')

console.log('\nlo que le llega a la agencia')
const revisada = version({
  estado: 'cambios',
  archivos: [
    archivo('ar-1', 'Check 1', { veredicto: 'cambios' }),
    archivo('ar-2', 'Check 2', { veredicto: 'cambios', comentarioVeredicto: 'El precio va en rojo' }),
    archivo('ar-3', 'Check 3', { veredicto: 'aprobada' }), archivo('ar-4', 'Check 4', { veredicto: 'aprobada' }),
  ],
  marcas: [
    { id: 'mk-2', numero: 2, imagenId: 'im-1', x: 0.5, y: 0.5, texto: 'El botón', autor: 1, corregida: false, corregidaEn: null },
    { id: 'mk-1', numero: 1, imagenId: 'im-1', x: 0.2, y: 0.2, texto: 'El logo más grande', autor: 1, corregida: false, corregidaEn: null },
  ],
  decisiones: [{ aprobador: 1, decididoPor: 1, orden: 0, decision: 'cambios', comentario: 'Gracias!', fecha: null }],
})
const detalle = (v: Version, momento: DetalleEntregas['resumen']['momento'] = 'cambios') => ({
  resumen: { tipoPieza: 'banner' as const, momento, ronda: v.ronda, faseActual: 'fa-1', aprobadorDeTurno: null, aprobadores: [1], fases: [] },
  fases: [{ id: 'fa-1', orden: 0, nombre: 'Pedido', estado: 'en-curso' as const, aprobadaEl: null, versiones: [v] }],
})
const quedo = loQueQuedoDeLaRevision(detalle(revisada))
igual('la frase', quedo?.frase, 'De los 4 que mandaste, 2 quedaron aprobados y 2 necesitan cambios. Solo hace falta volver a mandar esos 2: lo aprobado queda como está.')
igual('los aprobados', quedo?.aprobados.map(a => a.id), ['ar-3', 'ar-4'])
igual('los que tienen cambios, con sus marcas en orden y su comentario', quedo?.conCambios.map(x => [x.archivo.id, x.imagenId, x.comentario, x.marcas.map(m => m.numero)]), [
  ['ar-1', 'im-1', null, [1, 2]], ['ar-2', 'im-2', 'El precio va en rojo', []]])
igual('lo escrito para todo el envío', quedo?.comentarios, ['Gracias!'])
igual('esperando la revisión, nada', loQueQuedoDeLaRevision(detalle({ ...revisada, estado: 'revision' }, 'revision')), null)
igual('revisado de la forma de antes, nada', loQueQuedoDeLaRevision(detalle(version({ estado: 'cambios' }))), null)
igual('con el OK para avanzar, también', loQueQuedoDeLaRevision(detalle({ ...revisada, estado: 'avanzar' }, 'produccion'))?.aprobados.length, 2)
const segunda = resumenDeVeredictos([
  { veredicto: 'aprobada', arrastrado: false }, { veredicto: 'cambios', arrastrado: false },
  { veredicto: 'aprobada', arrastrado: true }, { veredicto: 'aprobada', arrastrado: true },
])
igual('la segunda vuelta', fraseDelResumen(segunda), 'De los 2 que mandaste, 1 quedó aprobado y 1 necesita cambios. Solo hace falta volver a mandar ese: lo aprobado queda como está. Ya van 3 de 4 aprobados.')
igual('todo con cambios', fraseDelResumen(resumenDeVeredictos([{ veredicto: 'cambios', arrastrado: false }, { veredicto: 'cambios', arrastrado: false }])),
  'Los 2 que mandaste necesitan cambios. Te toca corregirlos y volver a mandarlos.')
igual('una reabierta', fraseDelResumen(resumenDeVeredictos([{ veredicto: 'aprobada', arrastrado: false }, { veredicto: 'cambios', arrastrado: true }])),
  'Lo que mandaste quedó aprobado. De lo que ya estaba aprobado, 1 necesita cambios. Solo hace falta volver a mandar ese: lo aprobado queda como está. Por ahora hay 1 aprobado de 2.')

console.log('\nvolver a mandar: qué reemplaza a qué')
const para = paraVolverAMandar(detalle(revisada))
igual('lo que espera reemplazo y lo que ya quedó', [para?.esperan.map(a => a.id), para?.aprobados.map(a => a.id)], [['ar-1', 'ar-2'], ['ar-3', 'ar-4']])
igual('la clave, sin mayúsculas ni espacios de más', claveDePieza({ pieza: '  Header  (Web) ' }), 'pieza|header (web)|')
igual('sin pieza, la medida', claveDePieza({ ancho: 1080, alto: 1350, clase: 'imagen' }), 'medida|1080|1350|imagen')
igual('sin nada, no se empareja', claveDePieza({ clase: 'pdf' }), null)
const deAntes = para ?? { esperan: [], aprobados: [] }
igual('por la pieza, primero lo que tenía cambios', reemplazosSugeridos([{ pieza: 'Check 2' }, { pieza: 'Check 1' }, { pieza: 'Otra' }], deAntes), ['ar-2', 'ar-1', null])
igual('volver a mandar una aprobada la reemplaza', reemplazosSugeridos([{ pieza: 'Check 3' }], deAntes), ['ar-3'])
igual('«Todavía no va»: esa no reemplaza a nada', reemplazosSugeridos([{ pieza: 'Check 1' }, { pieza: 'Check 1' }], deAntes, { 0: NINGUNO }), [null, 'ar-1'])
igual('lo elegido manda y no se repite', reemplazosSugeridos([{ pieza: 'Check 1' }, { pieza: 'Check 1' }], deAntes, { 0: 'ar-2' }), ['ar-2', 'ar-1'])

console.log('\nla historia de una pieza')
const entrada = (cambios: Partial<EntradaDelHistorial> & { arrastrado?: boolean; estado?: Version['estado'] }): EntradaDelHistorial => ({
  archivo: { ...archivo('ar-x', 'Check 1'), anterior: null, arrastrado: !!cambios.arrastrado },
  envio: { id: 've-x', faseId: 'fa-1', ronda: 1, estado: cambios.estado ?? 'cambios', fecha: null, subidaPor: 7 },
  imagenes: cambios.arrastrado ? [] : [{ id: 'im-x', orden: 0, purgada: false }],
  veredictos: [], marcas: [], esEste: false, ...cambios,
})
const personas = { '1': 'Lucía' }
igual('con cambios, quién y lo que escribió', comoQuedoLaEntrada(entrada({ veredictos: [{ veredicto: 'cambios', comentario: 'Más grande', por: 1, fecha: null, venia: false }] }), personas),
  { tono: 'cambios', texto: 'Con cambios · Lucía', comentario: 'Más grande' })
igual('aprobada', comoQuedoLaEntrada(entrada({ veredictos: [{ veredicto: 'aprobada', comentario: null, por: 1, fecha: null, venia: false }] }), personas).texto, 'Aprobada · Lucía')
igual('arrastrada', comoQuedoLaEntrada(entrada({ arrastrado: true, veredictos: [{ veredicto: 'aprobada', comentario: null, por: 1, fecha: null, venia: true }] }), personas).texto,
  'Siguió aprobada: no se volvió a mandar')
igual('reemplazada antes de revisarla', comoQuedoLaEntrada(entrada({ estado: 'reemplazada' }), personas).tono, 'reemplazada')
igual('revisada de la forma de antes', comoQuedoLaEntrada(entrada({}), personas).texto, 'Se revisó todo el envío junto')
const historia = [entrada({}), entrada({ arrastrado: true }), entrada({}), entrada({ arrastrado: true })]
igual('de entrada se comparan las dos últimas que se mandaron', paraCompararDeEntrada(historia), [0, 2])
igual('con una sola, no hay qué comparar', paraCompararDeEntrada([entrada({})]), null)
igual('cuántas veces se mandó', vecesQueSeMando(historia), 2)

igual('quiénes tienen reloj: los que siguen a otro y los que otro sigue', [...archivosConHistoria([{ versiones: [version(), conArrastrados] }])].sort(),
  ['ar-1', 'ar-3', 'ar-5', 'ar-6'])

console.log('\nal recargar no se pierde lo dicho de cada imagen')
{
  const c = conjuntoDelEnvio(conArrastrados)
  const iniciales2 = estadosIniciales(c.archivos)
  const dichos = {
    ...iniciales2,
    'ar-5': { veredicto: 'cambios' as const, comentario: 'El logo más grande', bloqueada: false },
    'ar-6': { veredicto: null, comentario: '', bloqueada: false },
  }
  const paraGuardar = veredictosParaElBorrador(dichos, ['ar-5', 'ar-6'])
  igual('se guarda lo tocado a mano (también la reabierta)', paraGuardar, {
    'ar-5': { veredicto: 'cambios', comentario: 'El logo más grande' }, 'ar-6': { veredicto: null, comentario: '' } })
  igual('lo que llegó así (arrastrado, sin tocar) no se guarda', veredictosParaElBorrador(iniciales2, ['ar-6']), {})
  const vuelta = estadosConLoGuardado(estadosIniciales(c.archivos), { ...paraGuardar, 'ar-viejo': { veredicto: 'aprobada', comentario: '' } }, c.archivos)
  igual('al recargar vuelve igual: la 5 con cambios y su comentario, la 6 reabierta', [vuelta.estados['ar-5'], vuelta.estados['ar-6']], [
    { veredicto: 'cambios', comentario: 'El logo más grande', bloqueada: false }, { veredicto: null, comentario: '', bloqueada: false }])
  igual('y vuelven como tocadas (solo las que siguen en el envío)', vuelta.tocadas, ['ar-5', 'ar-6'])
  igual('mandar lo recuperado es lo mismo que antes de recargar', veredictosParaMandar(c.archivos, vuelta.estados, {}),
    veredictosParaMandar(c.archivos, dichos, {}))
}

if (fallos) { console.log(`\n${fallos} fallaron`); process.exit(1) }
console.log('\nveredictos: todo bien')
