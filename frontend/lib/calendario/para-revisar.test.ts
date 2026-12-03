/**
 * Pruebas de la lista única de lo que hay para revisar (26/11/2026). Se
 * corren con las demás:
 *
 *     npm run test:calendario
 *
 * Lo que arma el servidor (`hallazgos`) se prueba en
 * backend/tests/test_revision_ia.py. Acá, cómo lo lee la pantalla, cómo lo
 * completa con lo que ya sabe y cómo lo arma si el servidor es de antes.
 */
import {
  estadoDeHallazgo, leerHallazgos, listaParaElRevisor, listaParaQuienManda, ordenDeLectura, pideAtencion, piezasDelEnvio,
  porEstado, type Hallazgo,
} from './para-revisar'
import type { Marca } from './entregas'
import type { ObservacionIA, RevisionIA } from './revision-ia'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  ok(nombre, JSON.stringify(obtenido) === JSON.stringify(esperado),
    `obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
}

const h = (id: string, de: Hallazgo['de'], nivel: Hallazgo['nivel'], extra: Partial<Hallazgo> = {}): Hallazgo => ({
  id, de, nivel, texto: `texto ${id}`, nota: null, pieza: null, imagenId: null, imagen: null, x: null, y: null,
  numero: null, observacionId: null, estado: null, ...extra,
})
const marca = (id: string, numero: number, texto: string): Marca => ({
  id, numero, texto, imagenId: 'im-viejo', x: 0.2, y: 0.3, autor: 7, corregida: false, corregidaEn: null,
})
const obs = (id: string, extra: Partial<ObservacionIA> = {}): ObservacionIA => ({
  id, tipo: 'ortografia', texto: `dice ${id}`, gravedad: 'a_revisar', imagenId: 'im-1', x: 0.4, y: 0.5,
  estado: 'nueva', numero: null, por: null, porNombre: null, ...extra,
})

console.log('para-revisar')

// Lo que manda el servidor, tal cual (revision_ia.hallazgos).
const delServidor = [
  { id: 'mk-1', nivel: 'corregir', texto: 'Agrandá el  40% off', nota: 'Sigue chico.', pieza: null, imagenId: null,
    imagen: null, x: null, y: null, de: 'cambio', numero: 1, observacionId: null, estado: null },
  { id: 'piezas', nivel: 'revisar', texto: 'No están en este envío: Header y Checkout.', nota: null, pieza: null,
    imagenId: null, imagen: null, x: null, y: null, de: 'pieza', numero: null, observacionId: null, estado: null },
  { id: 'ob-1', nivel: 'revisar', texto: 'Dice "Valido"', nota: null, pieza: null, imagenId: 'im-1', imagen: 1,
    x: 0.3, y: 0.6, de: 'ia', numero: null, observacionId: 'ob-1', estado: 'nueva' },
]
const leidas = leerHallazgos(delServidor)
igual('se leen todas, con un solo espacio entre palabras', leidas?.map(x => [x.id, x.texto]), [
  ['mk-1', 'Agrandá el 40% off'], ['piezas', 'No están en este envío: Header y Checkout.'], ['ob-1', 'Dice "Valido"'],
])
igual('un servidor de antes no la manda: null (se usan las claves viejas)', [leerHallazgos(undefined), leerHallazgos(null), leerHallazgos({})],
  [null, null, null])
igual('lo que no tiene la forma esperada se descarta', leerHallazgos([
  null, 'raro', { id: '', texto: 'x', de: 'ia', nivel: 'revisar' }, { id: 'a', texto: '  ', de: 'ia', nivel: 'revisar' },
  { id: 'b', texto: 'x', de: 'otra', nivel: 'revisar' }, { id: 'c', texto: 'x', de: 'ia', nivel: 'grave' },
  { id: 'd', texto: 'vale', de: 'ia', nivel: 'revisar' }, { id: 'd', texto: 'repetida', de: 'ia', nivel: 'revisar' },
])?.map(x => x.texto), ['vale'])
igual('un lugar a medias (o fuera de la imagen) no es un lugar', leerHallazgos([
  { id: 'a', texto: 'x', de: 'ia', nivel: 'revisar', x: 0.5, y: null },
  { id: 'b', texto: 'x', de: 'ia', nivel: 'revisar', x: 1.4, y: 0.2 },
  { id: 'c', texto: 'x', de: 'ia', nivel: 'revisar', x: 0, y: 1, imagen: 0, estado: 'rara' },
])?.map(x => [x.x, x.y, x.imagen, x.estado]), [[null, null, null, null], [null, null, null, null], [0, 1, null, null]])

// Las tres palabras de siempre.
igual('cómo se ve cada nivel', [
  estadoDeHallazgo(h('a', 'cambio', 'corregir')), estadoDeHallazgo(h('a', 'pedido', 'revisar')),
  estadoDeHallazgo(h('a', 'pedido', 'bien')), estadoDeHallazgo(h('a', 'cambio', null)),
], ['falta', 'revisar', 'bien', null])
igual('lo de la IA y lo que no se pudo abrir: siempre «Revisar» (es una sugerencia)',
  [estadoDeHallazgo(h('a', 'ia', 'corregir')), estadoDeHallazgo(h('a', 'archivo', 'revisar'))], ['revisar', 'revisar'])
igual('qué pide que lo miren', [
  pideAtencion(h('a', 'pedido', 'bien')), pideAtencion(h('a', 'cambio', null)), pideAtencion(h('a', 'ia', 'revisar')),
  pideAtencion(h('a', 'ia', 'revisar', { estado: 'descartada' })), pideAtencion(h('a', 'ia', 'corregir', { estado: 'marca' })),
], [false, true, true, false, false])

igual('el orden de lectura: lo que pidió el equipo, el pedido, lo que no se abrió y al final la IA', ordenDeLectura([
  h('ia-descartada', 'ia', 'corregir', { estado: 'descartada' }),
  h('ia-revisar', 'ia', 'revisar', { estado: 'nueva' }),
  h('pedido-bien', 'pedido', 'bien', { numero: 1 }),
  h('archivo-1', 'archivo', 'revisar'),
  h('comentario-1', 'cambio', 'revisar', { numero: 1 }),
  h('mk-2', 'cambio', 'bien', { numero: 2 }),
  h('ia-importante', 'ia', 'corregir', { estado: 'nueva' }),
  h('pedido-falta', 'pedido', 'corregir', { numero: 2 }),
  h('mk-1', 'cambio', 'corregir', { numero: 1 }),
]).map(x => x.id), [
  'mk-1', 'mk-2', 'comentario-1', 'pedido-falta', 'pedido-bien', 'archivo-1', 'ia-importante', 'ia-revisar', 'ia-descartada',
])

// Para quien aprueba (el Revisor).
const lista = (extra: Partial<RevisionIA> = {}): RevisionIA => ({ estado: 'lista', observaciones: [], ...extra })
const antes = { marcas: [marca('mk-1', 1, 'Agrandá el 40% off'), marca('mk-2', 2, 'El producto es el televisor')], comentarios: ['El precio va más grande'] }
igual('con la lista del servidor: sin lo de las piezas, y la marca que la IA no miró igual está', listaParaElRevisor(
  lista({ hallazgos: delServidor }), antes,
).map(x => [x.id, x.nivel]), [['mk-1', 'corregir'], ['mk-2', null], ['ob-1', 'revisar']])
igual('mientras la IA mira: las marcas y lo que se escribió, sin etiqueta', listaParaElRevisor(
  { estado: 'pendiente', observaciones: [], hallazgos: [] }, antes,
).map(x => [x.id, x.nivel, x.texto]), [
  ['mk-1', null, 'Agrandá el 40% off'], ['mk-2', null, 'El producto es el televisor'],
  ['comentario-antes-1', null, 'El precio va más grande'],
])
igual('quien no ve la IA (sin revisión): lo mismo', listaParaElRevisor(null, antes).map(x => x.id),
  ['mk-1', 'mk-2', 'comentario-antes-1'])
igual('el primer envío, sin nada pedido antes y sin IA: nada', listaParaElRevisor(null, { marcas: [], comentarios: [] }), [])

// Un servidor de antes (sin `hallazgos`): se arma con las claves viejas.
const deAntes = listaParaElRevisor(lista({
  cambiosPedidos: [{ marcaId: 'mk-2', numero: 2, veredicto: 'hecho', nota: 'Ahora es el televisor.' }],
  puntosPedidos: { inicial: true, puntos: [{ numero: 1, texto: 'CTA: Ver ofertas', veredicto: 'falta', nota: 'Dice «Ver oferta».' }] },
  noSePudoAbrir: ['«pieza.psd»: no se pudo abrir'],
  observaciones: [obs('ob-2', { estado: 'descartada' }), obs('ob-1', { gravedad: 'importante' })],
}), antes)
igual('con las claves de antes, en el mismo orden', deAntes.map(x => [x.id, x.de, x.nivel]), [
  ['mk-1', 'cambio', null], ['mk-2', 'cambio', 'bien'], ['pedido-1', 'pedido', 'corregir'],
  ['archivo-1', 'archivo', 'revisar'], ['ob-1', 'ia', 'corregir'], ['ob-2', 'ia', 'revisar'],
])
igual('lo de la IA sabe de qué observación es (para Descartar y Marcar) y dónde está',
  deAntes.filter(x => x.de === 'ia').map(x => [x.observacionId, x.imagenId, x.x, x.y, x.estado]),
  [['ob-1', 'im-1', 0.4, 0.5, 'nueva'], ['ob-2', 'im-1', 0.4, 0.5, 'descartada']])
igual('una del ZIP dice de qué archivo es', listaParaElRevisor(lista({
  observaciones: [obs('z', { imagenId: null, x: null, y: null, archivo: 'feed.jpg', origen: 'zip' })],
}), { marcas: [], comentarios: [] }).map(x => x.nota), ['En «feed.jpg» (del ZIP).'])

// Para quien manda (el aviso antes de mandar).
igual('el control con la lista: solo lo que hay que mirar, sin lo de las piezas', listaParaQuienManda({
  estado: 'listo', cambios: [], controlId: 'cp-1', hallazgos: [
    { id: 'pedido-1', nivel: 'bien', texto: 'Fondo azul', de: 'pedido', numero: 1 },
    { id: 'pedido-2', nivel: 'corregir', texto: 'CTA: Ver ofertas', de: 'pedido', numero: 2 },
    { id: 'piezas', nivel: 'revisar', texto: 'No están en este envío: Header.', de: 'pieza' },
    { id: 'ob-1', nivel: 'revisar', texto: 'Dice "Valido"', de: 'ia', imagen: 1, x: 0.2, y: 0.4, observacionId: 'ob-1' },
  ],
}).map(x => [x.id, x.imagen]), [['pedido-2', null], ['ob-1', 1]])
igual('un control de antes (sin la lista): de cambios y observaciones', listaParaQuienManda({
  estado: 'listo', controlId: 'cp-1', inicial: false,
  cambios: [
    { numero: 1, texto: 'El logo', veredicto: 'hecho', nota: 'Está.' },
    { numero: 2, texto: 'El precio', veredicto: 'dudoso', nota: 'No se lee.' },
  ],
  observaciones: [{ id: 'o-1', tipo: 'ortografia', texto: 'OFERAT', gravedad: 'importante', imagen: 2, x: 0.5, y: 0.5 }],
}).map(x => [x.id, x.de, x.nivel, x.imagen]), [['cambio-2', 'cambio', 'revisar', null], ['o-1', 'ia', 'corregir', 2]])
igual('sin control, o sin IA, nada que avisar', [
  listaParaQuienManda(null), listaParaQuienManda({ estado: 'no-disponible', cambios: [], controlId: null }),
  listaParaQuienManda({ estado: 'sin-pedido', cambios: [], controlId: null, hallazgos: [{ id: 'piezas', nivel: 'revisar', texto: 'x', de: 'pieza' }] }),
], [[], [], []])

// Lo que no vino en un envío: un dato, no una alarma.
igual('lo que no vino, sin repetir, con lo que dijo quien lo mandó',
  piezasDelEnvio(['Header (web)', ' Header  (web) ', 'Checkout'], '  Es el KV  ', 3),
  { todas: false, faltan: ['Header (web)', 'Checkout'], porQue: 'Es el KV' })
igual('se midió y vino todo', piezasDelEnvio([], null, 4), { todas: true })
igual('no se sabe (sin medir, de antes, o sin piezas en el pedido): nada',
  [piezasDelEnvio(null, null, 4), piezasDelEnvio(undefined, 'x', 4), piezasDelEnvio([], null, 0)], [null, null, null])

// ---------------------------------------------------------------------------
// Agrupar por estado (02/12/2026, Ivan: «juntá lo bueno con lo bueno y lo
// malo con lo malo»).
console.log('para-revisar: por estado')
const resumirGrupos = (g: ReturnType<typeof porEstado<Hallazgo>>) => g.map(x => [x.estado, x.filas.map(f => f.id)])

// 1. El caso de la captura: pedido «corregir», pedido «bien», IA «revisar»,
// en ese orden de entrada (así salían intercalados).
igual('la captura: Falta, Revisar y Bien, un renglón cada uno', resumirGrupos(porEstado(
  ordenDeLectura([h('pedido-1', 'pedido', 'corregir'), h('pedido-2', 'pedido', 'bien'), h('o-legal', 'ia', 'revisar')]), f => f,
)), [['falta', ['pedido-1']], ['revisar', ['o-legal']], ['bien', ['pedido-2']]])

// 2. Adentro de cada grupo, el orden de entrada.
igual('adentro de cada grupo, el orden en que vino', resumirGrupos(porEstado([
  h('b', 'pedido', 'corregir'), h('x', 'pedido', 'bien'), h('a', 'pedido', 'corregir'), h('y', 'pedido', 'bien'), h('c', 'cambio', 'corregir'),
], f => f)), [['falta', ['b', 'a', 'c']], ['bien', ['x', 'y']]])

// 3. Sin veredicto (una marca de antes mientras la IA mira) → Revisar.
igual('sin veredicto: a Revisar', resumirGrupos(porEstado([h('m-1', 'cambio', null), h('p', 'pedido', 'bien')], f => f)),
  [['revisar', ['m-1']], ['bien', ['p']]])

// 4. Lo de la IA, aunque sea importante, y lo que no se pudo abrir → Revisar.
igual('la IA importante y lo que no se abrió: a Revisar (regla del 26/11)',
  resumirGrupos(porEstado([h('o-1', 'ia', 'corregir'), h('archivo-1', 'archivo', 'revisar'), h('o-2', 'ia', 'revisar')], f => f)),
  [['revisar', ['o-1', 'archivo-1', 'o-2']]])

// 5. Una marca de antes que la IA vio corregida → Bien; una que no → Falta.
igual('marca de antes corregida a Bien, sin corregir a Falta',
  resumirGrupos(porEstado([h('m-1', 'cambio', 'bien'), h('m-2', 'cambio', 'corregir')], f => f)),
  [['falta', ['m-2']], ['bien', ['m-1']]])

// 6. Los grupos vacíos no aparecen; sin filas, lista vacía.
igual('sin filas, nada', porEstado([], (f: Hallazgo) => f), [])
igual('solo lo que está bien: un grupo', resumirGrupos(porEstado([h('p', 'pedido', 'bien')], f => f)), [['bien', ['p']]])

// 7. Con filas que no son hallazgos (las del Revisor: { h, o }), y sin tocar la lista.
const filasDelRevisor = [{ h: h('p-1', 'pedido', 'bien'), o: null }, { h: h('p-2', 'pedido', 'corregir'), o: null }]
const agrupadas = porEstado(filasDelRevisor, f => f.h)
igual('con las filas del Revisor', agrupadas.map(g => [g.estado, g.filas.map(f => f.h.id)]), [['falta', ['p-2']], ['bien', ['p-1']]])
igual('no toca la lista que recibe', filasDelRevisor.map(f => f.h.id), ['p-1', 'p-2'])
ok('devuelve las mismas filas (no copias)', agrupadas[0].filas[0] === filasDelRevisor[1])

if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
console.log('\npara-revisar: todo bien')
