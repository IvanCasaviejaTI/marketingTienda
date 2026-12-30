/**
 * «Cambiar el pedido» abre lo que se pidió, con sus valores (H-054,
 * lib/calendario/cambiar-pedido.ts).
 *
 *     npm run test:calendario
 */
import {
  cambiosDelPedido, esOtraCosa, faltaEnPedido, hayQueElegir, loDelFormularioDeAntes, nombreDeLoQueSePide, pedidoInicial,
  pedidoSinCatalogo, type TarjetaParaCambiar,
} from './cambiar-pedido'
import { descripcionDelPedido, type TipoDeTarea } from './tipos-de-tarea'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  ok(nombre, JSON.stringify(obtenido) === JSON.stringify(esperado),
    `obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
}

const redes: TipoDeTarea = {
  clave: 'redes', nombre: 'Redes sociales', otras: false, medida: null, bajada: null, pieza: 'redes', campos: [],
  opciones: [{ nombre: '1:1', medida: null }, { nombre: '4:5', medida: null }, { nombre: '9:16', medida: null }, { nombre: '16:9', medida: null }],
}
const banners: TipoDeTarea = {
  clave: 'banners', nombre: 'Banners', otras: true, medida: null, bajada: 'Medidas en px.', pieza: 'banner',
  opciones: [{ nombre: 'Header', medida: 'web 1920×416 · mobile 640×260' }, { nombre: 'Carrito', medida: 'web 368×140' }],
  campos: [{ clave: 'cta', nombre: 'CTA', opciones: ['Ver ofertas', 'Ver más'] }],
}
const push: TipoDeTarea = {
  clave: 'push', nombre: 'Push', otras: false, medida: null, bajada: null, pieza: 'otro', opciones: [],
  campos: [{ clave: 'link', nombre: 'Link de destino', tipo: 'link' }],
}
const totem: TipoDeTarea = { clave: 'totem', nombre: 'Tótem', otras: false, medida: null, bajada: null, opciones: [], campos: [] }

// La tarjeta de Martina (H-054, 22/12): Redes sociales 1:1, con un detalle
// escrito, que vence el 04/12. El servidor guarda el pedido adelante del detalle.
const pedidoRedes = descripcionDelPedido(redes, ['1:1'], {})
const tarjeta: TarjetaParaCambiar = {
  tarea: { tipo: 'redes', opciones: ['1:1'], detalles: {}, pedido: pedidoRedes, vence: '2026-12-04' },
  tipoPieza: 'redes',
  brief: { detalle: `${pedidoRedes}\nPlaca de Año Nuevo con el logo arriba` },
  fases: [{ id: 'fa-1', nombre: 'Pedido', estado: 'en-curso', versiones: [] }],
  aprobadores: [7],
}

console.log('Arranca con los valores de la tarjeta')
const inicial = pedidoInicial(tarjeta)
igual('lo tildado: 1:1, y nada más', inicial.opciones, ['1:1'])
igual('el detalle, sin «Redes sociales: 1:1» adelante', inicial.detalle, 'Placa de Año Nuevo con el logo arriba')
igual('la fecha en que vence', inicial.vence, '2026-12-04')
igual('las fases', inicial.fases, [{ id: 'fa-1', nombre: 'Pedido', bloqueada: false }])
igual('quiénes aprueban', inicial.aprobadores, [7])
ok('sin «Cada archivo lleva el SKU» si el servidor no lo dice', !('pideSku' in inicial))
igual('el CTA y lo demás como texto', pedidoInicial({
  ...tarjeta, tarea: { ...tarjeta.tarea, tipo: 'banners', opciones: ['Header'], detalles: { cta: 'Ver más', bloques: 3 } },
}).detalles, { cta: 'Ver más', bloques: '3' })
ok('una fase con algo entregado no se saca ni se mueve', pedidoInicial({
  ...tarjeta, fases: [{ id: 'fa-1', nombre: 'Boceto', estado: 'en-curso', versiones: [{}] }],
}).fases[0].bloqueada === true)
igual('si el detalle no empieza con el pedido, entero (no se adivina)', pedidoInicial({
  ...tarjeta, brief: { detalle: 'Lo escribí a mano' },
}).detalle, 'Lo escribí a mano')
igual('sin vencimiento, vacío', pedidoInicial({ ...tarjeta, tarea: { ...tarjeta.tarea, vence: null } }).vence, '')

console.log('No aparecen tipos que no se eligieron')
igual('se llama como el tipo que se pidió', nombreDeLoQueSePide('redes', redes, false), 'Redes sociales')
igual('sin tipo es «Otra cosa»', nombreDeLoQueSePide(null, null, false), 'Otra cosa')
igual('la «Otra cosa» de una tarjeta sin acción (guardada como «Otro»)', nombreDeLoQueSePide('otro', { nombre: 'Otro' }, true), 'Otra cosa')
igual('«Otro» elegido en una acción sigue siendo «Otro»', nombreDeLoQueSePide('otro', { nombre: 'Otro' }, false), 'Otro')
igual('un tipo que ya no está en el catálogo, por su clave', nombreDeLoQueSePide('banners_viejo', null, false), 'banners_viejo')
igual('sin el catálogo, como lo escribió el servidor', nombreDeLoQueSePide('redes', null, false, pedidoRedes, ['1:1']), 'Redes sociales')
ok('«Otra cosa» es sin tipo, o «Otro» en una sin acción', esOtraCosa(null, false) && esOtraCosa('otro', true) && !esOtraCosa('otro', false) && !esOtraCosa('redes', true))
ok('Redes y Banners tienen qué tildar', hayQueElegir(redes) && hayQueElegir(banners))
ok('la Push tiene qué completar', hayQueElegir(push))
ok('el Tótem no: no se ofrece «Cambiar»', !hayQueElegir(totem) && !hayQueElegir(null))

console.log('Lo del formulario de antes, tal cual y de solo lectura')
igual('las medidas y las fechas con su nombre', loDelFormularioDeAntes('banner', {
  medidas: '1920x480', desde: '2026-12-01', hasta: '2026-12-04', detalle: 'va aparte',
}), [
  { nombre: 'Medidas', valor: '1920x480' }, { nombre: 'Desde', valor: '01/12/2026' }, { nombre: 'Hasta', valor: '04/12/2026' },
])
igual('el formato de redes de antes (Post, Story…)', loDelFormularioDeAntes('redes', { formato: 'Post', detalle: 'x' }),
  [{ nombre: 'Formato', valor: 'Post' }])
igual('una tarjeta nacida con el formulario de ahora no tiene nada de antes', loDelFormularioDeAntes('redes', tarjeta.brief), [])
igual('lo vacío no se muestra', loDelFormularioDeAntes('cenefa', { medidas: '  ', cantidad: 120 }), [{ nombre: 'Cantidad', valor: '120' }])
igual('un dato de otro tipo de pieza, con su clave', loDelFormularioDeAntes('otro', { medidas: 'A4' }), [{ nombre: 'medidas', valor: 'A4' }])
igual('un tipo que no está en el catálogo: lo tildado y sus datos', pedidoSinCatalogo(['Header', 'Carrito'], { cta: 'Ver más', vacio: ' ' }),
  [{ nombre: 'Lo tildado', valor: 'Header, Carrito' }, { nombre: 'cta', valor: 'Ver más' }])

console.log('Guardar manda solo lo que se tocó')
ok('sin tocar nada, nada', cambiosDelPedido(inicial, { ...inicial }) === null)
ok('espacios de más en el detalle no son un cambio', cambiosDelPedido(inicial, { ...inicial, detalle: `  ${inicial.detalle} ` }) === null)
igual('solo el detalle', cambiosDelPedido(inicial, { ...inicial, detalle: 'Otra placa' }), { pedido: { detalle: 'Otra placa' } })
igual('borrar el detalle', cambiosDelPedido(inicial, { ...inicial, detalle: '  ' }), { pedido: { detalle: null } })
igual('lo tildado', cambiosDelPedido(inicial, { ...inicial, opciones: ['1:1', '9:16'] }), { pedido: { opciones: ['1:1', '9:16'] } })
igual('la fecha', cambiosDelPedido(inicial, { ...inicial, vence: '2026-12-10' }), { pedido: { vence: '2026-12-10' } })
igual('sacarle la fecha', cambiosDelPedido(inicial, { ...inicial, vence: '' }), { pedido: { vence: null } })
const conCta = pedidoInicial({ ...tarjeta, tarea: { ...tarjeta.tarea, tipo: 'banners', opciones: ['Header'], detalles: { cta: 'Ver ofertas' } } })
igual('el CTA, sin los vacíos', cambiosDelPedido(conCta, { ...conCta, detalles: { cta: 'Ver más', otro: '' } }), { pedido: { detalles: { cta: 'Ver más' } } })
igual('sacar el CTA', cambiosDelPedido(conCta, { ...conCta, detalles: { cta: '' } }), { pedido: { detalles: {} } })
ok('un dato vacío de más no es un cambio', cambiosDelPedido(conCta, { ...conCta, detalles: { cta: 'Ver ofertas', bloques: '' } }) === null)
igual('solo quiénes aprueban', cambiosDelPedido(inicial, { ...inicial, aprobadores: [7, 9] }), { aprobadores: [7, 9] })
igual('una fase nueva', cambiosDelPedido(inicial, { ...inicial, fases: [...inicial.fases, { nombre: ' Arte final ' }] }), {
  fases: [{ id: 'fa-1', nombre: 'Pedido' }, { id: null, nombre: 'Arte final' }],
})
ok('el SKU solo si el servidor lo sabe y cambió',
  cambiosDelPedido({ ...inicial, pideSku: false }, { ...inicial, pideSku: false }) === null
  && JSON.stringify(cambiosDelPedido({ ...inicial, pideSku: false }, { ...inicial, pideSku: true })) === '{"pideSku":true}')

console.log('Lo que falta para guardar')
ok('con todo, nada', faltaEnPedido(inicial, inicial, null, redes) === null)
ok('sin fases', faltaEnPedido(inicial, { ...inicial, fases: [] }, null, redes) === 'Agregá al menos una fase.')
ok('una fase sin nombre', faltaEnPedido(inicial, { ...inicial, fases: [{ nombre: ' ' }] }, null, redes) === 'Cada fase necesita un nombre.')
ok('sin nadie que apruebe', faltaEnPedido(inicial, { ...inicial, aprobadores: [] }, null, redes) === 'Elegí al menos una persona que apruebe.')
ok('quien entrega no se suma a aprobar', faltaEnPedido(inicial, { ...inicial, aprobadores: [7, 3] }, 3, redes) === 'Quien entrega no puede aprobar su propia pieza.')
ok('pero la cadena que ya estaba no frena cambiar el detalle',
  faltaEnPedido({ ...inicial, aprobadores: [3] }, { ...inicial, aprobadores: [3], detalle: 'otro' }, 3, redes) === null)
const conPush = { ...inicial, opciones: [], detalles: { link: 'www.tiendainglesa.com.uy' } }
ok('un link mal escrito, como al crearla', faltaEnPedido(conPush, conPush, null, push) === 'Push · Link de destino: tiene que empezar con https://')
ok('una fecha con el año mal', faltaEnPedido(inicial, { ...inicial, vence: '0202-12-04' }, null, redes) === 'La fecha de vencimiento no parece real: revisá el año.')

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
