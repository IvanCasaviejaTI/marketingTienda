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
  estadoDeHallazgo, faltanEnLaFase, fueraDeMedida, leerHallazgos, listaParaElRevisor, listaParaQuienManda, ordenDeLectura, pideAtencion, piezasDelEnvio,
  porEstado, rotuloDeMiniatura, type Hallazgo,
} from './para-revisar'
import type { ArchivoDeVersion, FaseDetalle, Marca, Version } from './entregas'
import {
  armarBorradorDeRevision, claveDeRevision, leerBorradorDeRevision, resumenDeLoGuardado, revisionParaElEnvio,
} from './borrador-revision'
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

// ---------------------------------------------------------------------------
// Lo que falta mirando la fase entera (H-142) y lo que vino fuera de medida
// (H-163), 18/12/2026.
// ---------------------------------------------------------------------------
const PEDIDO = ['Header (web)', 'Header (mobile)', 'Carrito']
const archivo = (id: string, pieza: string | null, coincide: boolean | null, nombre = `${pieza ?? 'Banners'}.png`): ArchivoDeVersion => ({
  id, nombre, original: nombre, origen: 'suelta', clase: 'imagen', ancho: null, alto: null, pieza, coincide, sku: null,
})
/** Un envío con sus imágenes: cada una de un archivo (pieza o null: fuera de medida). */
const envio = (id: string, ronda: number, piezas: (string | null)[], extra: Partial<Version> = {}): Version => ({
  id, faseId: 'fa-1', ronda, estado: 'cambios', subidaPor: 1, fecha: null, decididaEl: null, comentario: null, link: null,
  corregidas: [], decisiones: [], marcas: [],
  imagenes: piezas.map((_, i) => ({ id: `${id}-im${i + 1}`, orden: i, purgada: false, archivo: `${id}-ar${i + 1}` })),
  archivos: piezas.map((p, i) => archivo(`${id}-ar${i + 1}`, p, p != null)),
  faltan: PEDIDO.filter(p => !piezas.includes(p)),
  ...extra,
})
const marcaEn = (id: string, imagenId: string, extra: Partial<Marca> = {}): Marca => ({
  id, numero: 1, texto: 'Cambiá esto', imagenId, x: 0.5, y: 0.5, autor: 7, corregida: false, corregidaEn: null, ...extra,
})
const fase = (versiones: Version[], id = 'fa-1'): FaseDetalle => ({
  id, orden: 1, nombre: 'Arte final', estado: 'en-curso', aprobadaEl: null, versiones,
})

// El caso del 18/12: el 1.º trae los Header y una 1000×500 (marcada); el 2.º, el Carrito.
const primero = envio('v1', 1, ['Header (web)', 'Header (mobile)', null], { marcas: [marcaEn('mk-1', 'v1-im3')] })
const segundo = envio('v2', 2, ['Carrito'], { estado: 'revision' })
igual('los Header vinieron en el envío anterior: no falta nada', faltanEnLaFase([fase([primero, segundo])], segundo),
  { faltan: [], vinieronAntes: ['Header (web)', 'Header (mobile)'] })

// Una pieza que vino antes con una marca sin corregir sigue faltando.
const conMarcaEnElHeader = { ...primero, marcas: [marcaEn('mk-2', 'v1-im1')] }
igual('el Header (web) marcado y sin corregir sigue faltando', faltanEnLaFase([fase([conMarcaEnElHeader, segundo])], segundo),
  { faltan: ['Header (web)'], vinieronAntes: ['Header (mobile)'] })
// Tildada como corregida en este envío, pero este envío no trae esa pieza: sigue faltando.
const tildadaSinMandar = { ...primero, marcas: [marcaEn('mk-2', 'v1-im1', { corregida: true, corregidaEn: 'v2' })] }
igual('tildada como corregida en un envío que no la trae: sigue faltando',
  faltanEnLaFase([fase([tildadaSinMandar, segundo])], segundo)?.faltan, ['Header (web)'])
// Corregida en un envío que sí la trajo: vino.
const intermedio = envio('v2', 2, ['Header (web)'])
const tercero = envio('v3', 3, ['Carrito'], { estado: 'revision' })
const corregidaBien = { ...primero, marcas: [marcaEn('mk-2', 'v1-im1', { corregida: true, corregidaEn: 'v2' })] }
igual('corregida en un envío que la trajo: vino', faltanEnLaFase([fase([corregidaBien, intermedio, tercero])], tercero),
  { faltan: [], vinieronAntes: ['Header (web)', 'Header (mobile)'] })

// Lo que no cuenta.
igual('un envío anterior sin medir no cuenta', faltanEnLaFase([fase([{ ...primero, faltan: null }, segundo])], segundo)?.faltan,
  ['Header (web)', 'Header (mobile)'])
igual('uno reemplazado antes de que lo revisaran no cuenta',
  faltanEnLaFase([fase([{ ...primero, estado: 'reemplazada' }, segundo])], segundo)?.faltan, ['Header (web)', 'Header (mobile)'])
igual('uno de otra fase no cuenta', faltanEnLaFase([fase([{ ...primero, faseId: 'fa-0' }], 'fa-0'), fase([segundo])], segundo)?.faltan,
  ['Header (web)', 'Header (mobile)'])
igual('uno posterior no cuenta', faltanEnLaFase([fase([{ ...primero, ronda: 3 }, segundo])], segundo)?.faltan,
  ['Header (web)', 'Header (mobile)'])
// Le pidieron cambios con marcas y no se sabe qué pieza es cada imagen (antes del 02/12): no cuenta.
const sinArchivos = { ...primero, archivos: [], imagenes: primero.imagenes.map(i => ({ ...i, archivo: null })) }
igual('con marcas y sin saber qué pieza es cada imagen: no cuenta', faltanEnLaFase([fase([sinArchivos, segundo])], segundo)?.faltan,
  ['Header (web)', 'Header (mobile)'])
igual('sin marcas, aunque no se sepa qué pieza es cada imagen: cuenta',
  faltanEnLaFase([fase([{ ...sinArchivos, marcas: [] }, segundo])], segundo)?.faltan, [])
// ROTO de Ramiro (18/12): el equipo pidió rehacer el Header solo con un comentario, sin marcas.
const cambio = (comentario: string | null, notaInterna: string | null = null) => ({
  aprobador: 1, decididoPor: 1, orden: 1, decision: 'cambios' as const, comentario, notaInterna, fecha: null,
})
const soloComentario = { ...primero, marcas: [], decisiones: [cambio('El Header web está mal, rehacelo')] }
igual('le pidieron cambios solo por escrito: ese envío no cuenta', faltanEnLaFase([fase([soloComentario, segundo])], segundo),
  { faltan: ['Header (web)', 'Header (mobile)'], vinieronAntes: [] })
igual('la nota interna sola no cuenta como pedido (la agencia no la ve)',
  faltanEnLaFase([fase([{ ...soloComentario, decisiones: [cambio(null, 'ojo')] }, segundo])], segundo)?.faltan, [])
igual('con marcas, el comentario no anula lo que dicen las marcas',
  faltanEnLaFase([fase([{ ...primero, decisiones: [cambio('Sacá la 1000x500')] }, segundo])], segundo)?.faltan, [])

// Si este envío no se midió, no se sabe: no se pregunta (como hasta hoy).
igual('este envío sin medir: null', faltanEnLaFase([fase([primero, { ...segundo, faltan: null }])], { ...segundo, faltan: null }), null)
igual('los nombres se comparan en una línea', faltanEnLaFase([fase([primero, segundo])], { ...segundo, faltan: ['Header  (web)', ' Header (mobile)'] }),
  { faltan: [], vinieronAntes: ['Header (web)', 'Header (mobile)'] })

// Fuera de medida: solo lo que se sabe que no coincide, con su número de imagen.
igual('fuera de medida: la 1000×500, imagen 3', fueraDeMedida(
  [archivo('ar-1', 'Header (web)', true), archivo('ar-2', null, null, 'folleto.pdf'), archivo('ar-3', null, false, 'Banners 1000x500.png')],
  [{ id: 'im-1', orden: 0, purgada: false, archivo: 'ar-1' }, { id: 'im-2', orden: 1, purgada: false, archivo: 'ar-2' },
    { id: 'im-3', orden: 2, purgada: false, archivo: 'ar-3' }],
), [{ nombre: 'Banners 1000x500', imagen: 3 }])
igual('sin archivos (envío de antes) o sin imagen: nada, o sin número',
  [fueraDeMedida(undefined), fueraDeMedida([]), fueraDeMedida([archivo('ar-9', null, false, 'raro.png')])],
  [[], [], [{ nombre: 'raro', imagen: null }]])

// Qué es cada miniatura (H-114): la pieza, «Fuera de medida» o la medida.
{
  const archivos = [
    archivo('ar-1', ' Header  (mobile) ', true), archivo('ar-2', null, false, 'Banners 1000x500.png'),
    { ...archivo('ar-3', null, null, 'otra.png'), ancho: 1080, alto: 1920 }, archivo('ar-4', null, null, 'folleto.pdf'),
  ]
  igual('la pieza del pedido, en una línea', rotuloDeMiniatura({ archivo: 'ar-1' }, archivos), 'Header (mobile)')
  igual('la que no es de ninguna medida del pedido', rotuloDeMiniatura({ archivo: 'ar-2' }, archivos), 'Fuera de medida')
  igual('sin pieza ni veredicto: su medida', rotuloDeMiniatura({ archivo: 'ar-3' }, archivos), '1080×1920')
  igual('sin pieza ni medida (un PDF): nada', rotuloDeMiniatura({ archivo: 'ar-4' }, archivos), null)
  igual('un envío de antes (sin archivos, o la imagen sin archivo): nada',
    [rotuloDeMiniatura({ archivo: 'ar-1' }, undefined), rotuloDeMiniatura({ archivo: null }, archivos), rotuloDeMiniatura({}, archivos)],
    [null, null, null])
}

// ---------------------------------------------------------------------------
// La revisión sin mandar, guardada en el navegador (H-095): recargar, o que la
// agencia vuelva a mandar mientras se revisa, ya no borra las marcas.
// ---------------------------------------------------------------------------
{
  const AHORA = Date.parse('2026-12-29T15:00:00Z')
  const marcaA = { imagenId: 'v1-im2', x: 0.25, y: 0.5, texto: 'El fondo tiene que ser negro', observacionIA: 'ia-3', desde: 'cambio-1' }
  const cargado = { versionId: 'v1', marcas: [marcaA], comentario: 'Falta el doble mobile', notaInterna: '' }
  const guardado = armarBorradorDeRevision(cargado, AHORA)
  igual('se guarda el envío, cuándo, las marcas (sin la clave de la pantalla) y lo escrito', guardado,
    { versionId: 'v1', guardado: AHORA, marcas: [marcaA], comentario: 'Falta el doble mobile', notaInterna: '' })
  igual('sin marcas ni nada escrito (espacios solos): nada que guardar',
    armarBorradorDeRevision({ versionId: 'v1', marcas: [], comentario: '  ', notaInterna: '\n' }, AHORA), null)
  igual('la clave es de la persona y la tarjeta, y no choca con la del borrador de la entrega',
    claveDeRevision(7, 'ta-1'), 'revision:7:ta-1')

  igual('lo que llega del navegador se lee igual', leerBorradorDeRevision(JSON.parse(JSON.stringify(guardado))), guardado)
  igual('lo que no tiene forma de borrador: nada',
    [leerBorradorDeRevision(null), leerBorradorDeRevision('x'), leerBorradorDeRevision({ versionId: 'v1', guardado: AHORA }),
      leerBorradorDeRevision({ fase: 'f1', ronda: 2, versionId: 'v1', guardado: AHORA, imagenes: [] })],
    [null, null, null, null])
  igual('una marca a medias (sin punto, o fuera de la imagen) se descarta', leerBorradorDeRevision({
    versionId: 'v1', guardado: AHORA, comentario: 'x',
    marcas: [{ imagenId: 'v1-im1', x: 0.1, texto: 'a' }, { imagenId: 'v1-im1', x: 1.4, y: 0.2, texto: 'b' }, marcaA],
  })?.marcas, [marcaA])

  const v1 = { id: 'v1', imagenes: [{ id: 'v1-im1', orden: 0 }, { id: 'v1-im2', orden: 1 }] }
  const v2 = { id: 'v2', imagenes: [{ id: 'v2-im1', orden: 0 }, { id: 'v2-im2', orden: 1 }] }
  const b = guardado as NonNullable<typeof guardado>
  igual('el mismo envío, un rato después: vuelve todo tal cual', revisionParaElEnvio(b, v1, [v1], AHORA + 60_000),
    { deOtroEnvio: false, marcas: [marcaA], comentario: 'Falta el doble mobile', notaInterna: '', veredictos: {} })
  igual('la agencia mandó otro: la marca va a la imagen del mismo lugar, sin lo que la ataba a aquel envío',
    revisionParaElEnvio(b, v2, [v1, v2], AHORA + 60_000),
    { deOtroEnvio: true, marcas: [{ imagenId: 'v2-im2', x: 0.25, y: 0.5, texto: 'El fondo tiene que ser negro' }],
      comentario: 'Falta el doble mobile', notaInterna: '', veredictos: {} })
  igual('si el nuevo trae menos imágenes, a la primera',
    revisionParaElEnvio(b, { id: 'v2', imagenes: [{ id: 'v2-im1', orden: 0 }] }, [v1], AHORA)?.marcas.map(m => m.imagenId), ['v2-im1'])
  igual('las imágenes vencidas no cuentan',
    revisionParaElEnvio(b, { id: 'v2', imagenes: [{ id: 'v2-im1', orden: 0 }, { id: 'v2-im2', orden: 1, purgada: true }] }, [v1], AHORA)
      ?.marcas.map(m => m.imagenId), ['v2-im1'])
  igual('el nuevo vino solo con un link: las marcas pasan al comentario, una por renglón',
    revisionParaElEnvio(b, { id: 'v2', imagenes: [] }, [v1], AHORA),
    { deOtroEnvio: true, marcas: [], comentario: 'Falta el doble mobile\n- El fondo tiene que ser negro', notaInterna: '', veredictos: {} })
  igual('de hace un día o más, o «del futuro»: nada',
    [revisionParaElEnvio(b, v1, [v1], AHORA + 24 * 60 * 60 * 1000), revisionParaElEnvio(b, v1, [v1], AHORA - 1000)], [null, null])

  igual('qué quedó, en pocas palabras', [
    resumenDeLoGuardado({ marcas: [marcaA, marcaA], comentario: 'x', notaInterna: '' }),
    resumenDeLoGuardado({ marcas: [marcaA], comentario: '', notaInterna: '' }),
    resumenDeLoGuardado({ marcas: [marcaA], comentario: 'x', notaInterna: 'y' }),
    resumenDeLoGuardado({ marcas: [], comentario: '', notaInterna: 'y' }),
  ], ['2 marcas y el comentario para quien la hace', '1 marca', '1 marca, el comentario para quien la hace y la nota interna', 'la nota interna'])

  // Imagen por imagen (31/12/2026): lo dicho de cada imagen también se
  // guarda, vuelve en el mismo envío y no se pasa a otro.
  const veredictos = {
    'ar-1': { veredicto: 'cambios' as const, comentario: 'El precio en rojo' },
    'ar-3': { veredicto: 'aprobada' as const, comentario: '' },
    'ar-6': { veredicto: null, comentario: '' },
  }
  const soloVeredictos = armarBorradorDeRevision({ versionId: 'v1', marcas: [], comentario: '', notaInterna: '', veredictos }, AHORA)
  igual('solo con lo dicho de cada imagen ya hay qué guardar', soloVeredictos,
    { versionId: 'v1', guardado: AHORA, marcas: [], comentario: '', notaInterna: '', veredictos })
  igual('sin nada dicho no se guarda la clave', 'veredictos' in (guardado ?? {}), false)
  igual('lo que llega del navegador se lee igual, también lo de cada imagen',
    leerBorradorDeRevision(JSON.parse(JSON.stringify(soloVeredictos))), soloVeredictos)
  igual('lo de cada imagen con otra forma se descarta', leerBorradorDeRevision({
    versionId: 'v1', guardado: AHORA, marcas: [],
    veredictos: { 'ar-1': { veredicto: 'aprobada-con-cambios', comentario: 'x' }, 'no vale': { veredicto: 'aprobada' },
      'ar-2': { veredicto: 'cambios', comentario: 7 }, 'ar-3': 'aprobada', 'ar-4': { veredicto: 'aprobada', comentario: 'ok' } },
  })?.veredictos, { 'ar-2': { veredicto: 'cambios', comentario: '' }, 'ar-4': { veredicto: 'aprobada', comentario: 'ok' } })
  const bv = soloVeredictos as NonNullable<typeof soloVeredictos>
  igual('el mismo envío, después de recargar: vuelve lo de cada imagen',
    revisionParaElEnvio(bv, v1, [v1], AHORA + 60_000)?.veredictos, veredictos)
  igual('de otro envío no vuelve (eran otros archivos) y, sin nada más, no queda nada',
    revisionParaElEnvio(bv, v2, [v1, v2], AHORA + 60_000), null)
  igual('qué quedó, con lo de cada imagen', resumenDeLoGuardado({ marcas: [marcaA], comentario: '', notaInterna: '', veredictos }),
    'lo que dijiste de 3 imágenes y 1 marca')
}

if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
console.log('\npara-revisar: todo bien')
