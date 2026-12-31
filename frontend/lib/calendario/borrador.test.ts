/**
 * Lo que se estaba cargando para entregar, guardado en el navegador
 * (lib/calendario/borrador.ts, H-039 de la auditoría del 25/11/2026).
 *
 *     npm run test:calendario
 */
import { VIDA_DEL_BORRADOR_MS, armarBorrador, borradorVigente, claveDeBorrador, hayAlgoEscrito } from './borrador'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const AHORA = Date.UTC(2026, 10, 26, 15, 0)
const imagen = (nombre: string, deZip?: number) => ({
  grande: new Blob(['grande']), mini: new Blob(['mini']), vista: `blob:${nombre}`, nombre, ancho: 1920, alto: 416,
  ...(deZip != null ? { deZip } : {}),
})
const vacio = { versionId: 've-1', comentario: '', link: '', porQue: '', imagenes: [], zip: null }
const entrega = { fase: 'fa-1', ronda: 0 }

console.log('Qué se guarda')
igual('sin nada cargado, nada', armarBorrador(vacio, entrega, AHORA), null)
igual('espacios solos tampoco', armarBorrador({ ...vacio, comentario: '   ' }, entrega, AHORA), null)
igual('un ZIP solo tampoco: no se guarda y no queda nada que devolver',
  armarBorrador({ ...vacio, zip: 'piezas.zip', imagenes: [imagen('de-adentro.jpg', 3)] }, entrega, AHORA), null)
const conTodo = armarBorrador({
  ...vacio, comentario: 'Va la primera, ojo con el ñandú', link: 'https://drive.example.com/x', porQue: 'El mobile mañana',
  imagenes: [imagen('header.jpg'), imagen('de-adentro.jpg', 3)], zip: 'piezas.zip',
}, entrega, AHORA)
igual('la nota, el link y el porqué, tal cual se escribieron',
  conTodo && [conTodo.comentario, conTodo.link, conTodo.porQue],
  ['Va la primera, ojo con el ñandú', 'https://drive.example.com/x', 'El mobile mañana'])
igual('las imágenes sueltas sí; las que salieron del ZIP no (el ZIP se vuelve a elegir)',
  conTodo?.imagenes.map(im => im.nombre), ['header.jpg'])
igual('sin la vista (es de esta página: al volver se arma otra)', conTodo?.imagenes.some(im => 'vista' in im), false)
igual('el nombre del ZIP, para pedir que lo vuelva a elegir', conTodo?.zip, 'piezas.zip')
// 02/12/2026: lo que hace falta para el nombre de cada archivo vuelve con él:
// el SKU escrito, la pieza elegida, la cabecera del original y su extensión.
const cabecera = new Blob(['cabecera'])
const conSku = armarBorrador({
  ...vacio, imagenes: [{ ...imagen('producto.png'), sku: '580735', pieza: 'Header (web)', cabecera, ext: 'png' }],
}, entrega, AHORA)
igual('el SKU y la pieza elegida vuelven', conSku && [conSku.imagenes[0].sku, conSku.imagenes[0].pieza], ['580735', 'Header (web)'])
igual('…y la cabecera y la extensión del original', conSku && [conSku.imagenes[0].cabecera === cabecera, conSku.imagenes[0].ext],
  [true, 'png'])
igual('una sin SKU ni pieza: sin nada de eso', conTodo && [conTodo.imagenes[0].sku, conTodo.imagenes[0].pieza, conTodo.imagenes[0].cabecera],
  [undefined, null, null])
igual('de qué entrega es, con qué versión y cuándo', conTodo && [conTodo.fase, conTodo.ronda, conTodo.versionId, conTodo.guardado],
  ['fa-1', 0, 've-1', AHORA])
// 31/12/2026: y lo que pesa el original y su tipo, para la ficha de cada archivo.
const conFicha = armarBorrador({
  ...vacio, imagenes: [{ ...imagen('logo.svg'), peso: 3100, tipo: 'image/svg+xml' }],
}, entrega, AHORA)
igual('el peso y el tipo del original vuelven', conFicha && [conFicha.imagenes[0].peso, conFicha.imagenes[0].tipo],
  [3100, 'image/svg+xml'])

console.log('Cuándo vuelve')
const guardado = { fase: 'fa-1', ronda: 0, versionId: 've-1', guardado: AHORA }
igual('la misma entrega, un rato después: vuelve',
  borradorVigente(guardado, { fase: 'fa-1', ronda: 0, versiones: [] }, AHORA + 60_000), true)
igual('ya llegó al servidor (la versión está en la tarjeta): no',
  borradorVigente(guardado, { fase: 'fa-1', ronda: 1, versiones: ['ve-1'] }, AHORA + 60_000), false)
igual('la misma versión aunque la ronda no haya cambiado: no',
  borradorVigente(guardado, { fase: 'fa-1', ronda: 0, versiones: ['ve-1'] }, AHORA + 60_000), false)
igual('mientras tanto alguien entregó otra (otra ronda): no',
  borradorVigente(guardado, { fase: 'fa-1', ronda: 1, versiones: ['ve-otra'] }, AHORA + 60_000), false)
igual('otra fase: no', borradorVigente(guardado, { fase: 'fa-2', ronda: 0, versiones: [] }, AHORA + 60_000), false)
igual('de hace más de un día: no',
  borradorVigente(guardado, { fase: 'fa-1', ronda: 0, versiones: [] }, AHORA + VIDA_DEL_BORRADOR_MS), false)
igual('con la hora de la compu atrasada (guardado «en el futuro»): no',
  borradorVigente(guardado, { fase: 'fa-1', ronda: 0, versiones: [] }, AHORA - 60_000), false)

console.log('De quién es')
igual('de una persona y una tarjeta', claveDeBorrador(7, 'ta-1'), '7:ta-1')
igual('otra persona en la misma compu no ve el de otra', claveDeBorrador(8, 'ta-1') === claveDeBorrador(7, 'ta-1'), false)

console.log('Nueva tarjeta y Crear tarea: si cerrar pierde algo (H-183)')
const nada = { titulo: '', descripcion: '', vence: '', archivos: [], elegidas: [], quien: '', quienInicial: '', responsable: '' }
igual('vacío: cierra sin preguntar', hayAlgoEscrito(nada), false)
igual('solo la agencia que venía elegida desde su tablero: tampoco',
  hayAlgoEscrito({ ...nada, quien: 'agencia:Publicis', quienInicial: 'agencia:Publicis' }), false)
igual('cambiar quién la hace: sí', hayAlgoEscrito({ ...nada, quien: 'persona:12', quienInicial: 'agencia:Publicis' }), true)
igual('elegir quién la hace sin que viniera nada: sí', hayAlgoEscrito({ ...nada, quien: 'agencia:Publicis' }), true)
igual('espacios solos: no', hayAlgoEscrito({ ...nada, titulo: '   ', descripcion: '\n  ' }), false)
igual('un nombre escrito: sí', hayAlgoEscrito({ ...nada, titulo: 'Video de fin de año' }), true)
igual('solo el detalle: sí', hayAlgoEscrito({ ...nada, descripcion: 'Para el sábado' }), true)
igual('un tipo elegido: sí', hayAlgoEscrito({ ...nada, elegidas: [{ clave: 'banners' }] }), true)
igual('solo la fecha: sí', hayAlgoEscrito({ ...nada, vence: '2026-12-30' }), true)
igual('solo un archivo: sí', hayAlgoEscrito({ ...nada, archivos: [new Blob(['x'])] }), true)
igual('solo el responsable: sí', hayAlgoEscrito({ ...nada, responsable: '7' }), true)
igual('lo dictado que todavía no se usó: sí', hayAlgoEscrito({ ...nada, dictado: 'Una placa para redes' }), true)
igual('la caja del dictado con espacios solos: no', hayAlgoEscrito({ ...nada, dictado: '  ' }), false)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
