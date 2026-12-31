/**
 * Pruebas del tablero y el formulario de Packaging (06/12/2026), y de lo del
 * 29/12/2026: la marca aparte (y cuándo aparece el manual premium), la etapa
 * en la que arranca un pedido y los archivos que se pueden subir. Y del
 * 30/12/2026: cuándo se muestra el manual de marca del pedido. Y del
 * 31/12/2026: lo de quien coordina es un comentario, sin «Aprobada».
 */
import {
  avisoAlMandar, destinoDelAvisoDePackaging, esComentarioPackaging, estadoAMostrar, seRevisa, textosDelEnvio,
  AREAS_PACKAGING, COLUMNAS_PACKAGING, ETAPA_INICIAL, MAX_ARCHIVOS_POR_SUBIDA, MAX_BYTES_ARCHIVO_PACKAGING, aQuienLeToca,
  columnaPackaging, conMarca, datosDe, datosVacios, esTiendaInglesa, etapaInicial, etapaSiguiente, faltaEnElPedido,
  fechaCortaPackaging, fechaYHoraPackaging, grillaDelTablero, manualesDisponibles, marcaYTrabajo, pedidoParaMandar,
  problemaConArchivoPackaging, sumarArchivosPackaging, textoDeOctogonos, textoEntregasPendientes, textoEtapaInicial,
  columnasParaMover, linkDelPedido, opcionesDelMenuDelPedido, pedidoDelLink, personasParaAsignar, preguntaParaBorrar,
  conManualCargado, etiquetaParaSubirManual, manualDelPedido, manualParaMostrar, nombreDelManual, problemaConManual,
  textoDelManual, type ManualesPackaging, type SolicitudPackaging,
} from './packaging'
import { MARGEN_DEL_MENU, SEPARACION_DEL_ANCLA, opcionConTecla, posicionDelMenu, punto } from './menuFlotante'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const a = JSON.stringify(obtenido)
  const b = JSON.stringify(esperado)
  ok(nombre, a === b, `${a} en vez de ${b}`)
}

const pedido: SolicitudPackaging = {
  id: 1, marca: 'VDS', producto: 'Galletitas 200 g', tipo_trabajo: 'ajustar_legales', detalle_trabajo: null, troquel: null,
  legales: null, tiene_octogonos: true, cantidad_octogonos: 2, codigo_ean: null, referencias: null, manual: 'basico',
  estado: 'diseno', asignado_a_id: null, asignado_a: null, creado_por_id: 3, creado_por: 'Ana', entregas_pendientes: 0,
  created_at: '2026-12-07T12:00:00Z', updated_at: null,
}

console.log('\nlas etapas')
igual('siete etapas, de Diseño a Finalizados', COLUMNAS_PACKAGING.map(c => c.estado),
  ['diseno', 'legales', 'mia', 'pendiente_validacion', 'a_proveedor', 'ings', 'finalizados'])
igual('después de Diseño viene Legales', etapaSiguiente('diseno'), 'legales')
igual('después de Ings, Finalizados', etapaSiguiente('ings'), 'finalizados')
igual('Finalizados es la última', etapaSiguiente('finalizados'), null)

console.log('\nlas áreas, como el boceto de Mia')
igual('cinco áreas, en el orden del boceto', AREAS_PACKAGING.map(a => a.nombre), ['Piso 13', 'Mia', 'Comercial', 'Ings', 'Finalizados'])
igual('las áreas tienen todas las etapas, en el mismo orden', AREAS_PACKAGING.flatMap(a => a.etapas), COLUMNAS_PACKAGING.map(c => c.estado))
igual('Piso 13: Diseño y Legales', AREAS_PACKAGING[0].etapas, ['diseno', 'legales'])
igual('Comercial: Pendiente de validación y A proveedor', AREAS_PACKAGING[2].etapas, ['pendiente_validacion', 'a_proveedor'])
ok('las etapas de un área llevan su color', AREAS_PACKAGING.every(a => new Set(a.etapas.map(e => columnaPackaging(e).color)).size === 1))
ok('cada área, otro color', new Set(AREAS_PACKAGING.map(a => columnaPackaging(a.etapas[0]).color)).size === AREAS_PACKAGING.length)
const grilla = grillaDelTablero()
igual('siete etapas y cuatro separaciones entre áreas', grilla.columnas.split(' ').length, 11)
igual('Piso 13 ocupa las dos primeras columnas', grilla.areas[0], { nombre: 'Piso 13', desde: 1, ocupa: 2, etapas: ['diseno', 'legales'] })
igual('Comercial, sus dos columnas después de Mia', [grilla.etapas.pendiente_validacion, grilla.etapas.a_proveedor], [6, 7])
igual('Finalizados es la última columna', grilla.etapas.finalizados, 11)
ok('Finalizados es más ancha', grilla.columnas.split(' ').pop()!.includes('16rem') && grilla.columnas.split(' ')[0].includes('12rem'))
igual('el ancho mínimo suma las etapas y las separaciones', grilla.minimoRem, 6 * 12 + 16 + 4 * 0.75)

console.log('\nlos octógonos se dicen enteros')
igual('dos', textoDeOctogonos(pedido), '2 octógonos')
igual('uno', textoDeOctogonos({ tiene_octogonos: true, cantidad_octogonos: 1 }), '1 octógono')
igual('sin octógonos, nada', textoDeOctogonos({ tiene_octogonos: false, cantidad_octogonos: null }), null)

console.log('\nla fecha, como en las tarjetas de las agencias')
igual('con dos cifras, en hora de Uruguay', fechaCortaPackaging('2026-12-07T12:00:00Z'), '07/12')
igual('la medianoche en Uruguay ya es el día siguiente en UTC', fechaCortaPackaging('2026-12-08T02:30:00Z'), '07/12')
igual('sin fecha, nada', fechaCortaPackaging(null), null)
igual('con la hora, en hora de Uruguay', fechaYHoraPackaging('2026-12-29T17:05:00Z'), '29/12, 14:05')
igual('con la hora, sin fecha, nada', fechaYHoraPackaging(null), null)

console.log('\na quién le toca')
igual('sin persona, al sector de la etapa', aQuienLeToca(pedido, 9), { texto: 'Le toca a Piso 13: diseño', aMi: false })
igual('con persona, a ella', aQuienLeToca({ ...pedido, asignado_a_id: 4, asignado_a: 'Bea' }, 9), { texto: 'Le toca a Bea: diseño', aMi: false })
igual('si es quien mira, a vos', aQuienLeToca({ ...pedido, asignado_a_id: 9, asignado_a: 'Yo' }, 9), { texto: 'Te toca a vos: diseño', aMi: true })
igual('finalizado, a nadie', aQuienLeToca({ ...pedido, estado: 'finalizados' }, 9), null)

console.log('\nel formulario')
igual('vacío, pide la marca primero', faltaEnElPedido(datosVacios()), 'Escribí la marca (por ejemplo, TI o VDS).')
igual('con marca, pide el producto', faltaEnElPedido({ ...datosVacios(), marca: 'TI' }), 'Escribí el producto.')
const lleno = { ...datosVacios(), marca: ' TI ', producto: ' Yerba 1 kg ', tipo_trabajo: 'hacer_de_cero' as const, manual: 'premium' as const }
igual('con lo obligatorio, no falta nada', faltaEnElPedido(lleno), null)
igual('premium con otra marca, no', faltaEnElPedido({ ...lleno, marca: 'VDS' }), 'El manual premium es solo de Tienda Inglesa (TI). Elegí el manual básico.')
igual('«Otros» pide contar qué trabajo', faltaEnElPedido({ ...lleno, tipo_trabajo: 'otros' }), 'Contá qué trabajo necesitás.')
igual('con octógonos, pide cuántos', faltaEnElPedido({ ...lleno, tiene_octogonos: true, cantidad_octogonos: '0' }), 'Indicá cuántos octógonos tiene el producto.')
const mandado = pedidoParaMandar({ ...lleno, detalle_trabajo: 'quedó de antes', troquel: '  ', tiene_octogonos: true, cantidad_octogonos: '3' })
igual('se manda sin espacios de más', [mandado.marca, mandado.producto], ['TI', 'Yerba 1 kg'])
igual('lo vacío va como null', mandado.troquel, null)
igual('el detalle es solo de «Otros»', mandado.detalle_trabajo, null)
igual('la cantidad, como número', mandado.cantidad_octogonos, 3)
igual('sin octógonos no se manda cantidad', pedidoParaMandar({ ...lleno, cantidad_octogonos: '3' }).cantidad_octogonos, null)
igual('editar arranca con lo guardado', datosDe(pedido).cantidad_octogonos, '2')
igual('un pedido de antes, sin marca, arranca con la marca vacía', datosDe({ ...pedido, marca: null }).marca, '')

console.log('\nla marca y cuándo aparece el manual premium')
for (const marca of ['TI', 'ti', ' T I ', 'T.I.', 'Tienda Inglesa', 'tienda inglesa', 'TIENDA  INGLESA', 'Tiénda Inglésa']) {
  ok(`«${marca}» es Tienda Inglesa`, esTiendaInglesa(marca))
}
for (const marca of ['VDS', '', 'TIX', 'Tienda', 'La Tienda Inglesa', 'Otra TI']) {
  ok(`«${marca}» no es Tienda Inglesa`, !esTiendaInglesa(marca))
}
ok('sin marca, no es Tienda Inglesa', !esTiendaInglesa(null))
igual('con TI se ofrecen los dos manuales', manualesDisponibles('TI', 'basico'), ['basico', 'premium'])
igual('con otra marca, solo el básico', manualesDisponibles('VDS', 'basico'), ['basico'])
igual('sin marca todavía, solo el básico', manualesDisponibles('', ''), ['basico'])
igual('un pedido de antes en premium, sin marca: se sigue viendo hasta que se escribe', manualesDisponibles('', 'premium'), ['basico', 'premium'])
igual('si estaba en premium y la marca pasa a otra, vuelve a básico', conMarca({ ...lleno, marca: 'TI', manual: 'premium' }, 'VDS').manual, 'basico')
igual('con TI, el premium elegido se queda', conMarca({ ...lleno, marca: 'T', manual: 'premium' }, 'TI').manual, 'premium')
igual('con otra marca, el básico queda elegido (es el único)', conMarca(datosVacios(), 'VDS').manual, 'basico')
igual('con TI y nada elegido, arranca en básico', conMarca(datosVacios(), 'Tienda Inglesa').manual, 'basico')
igual('la marca se guarda tal cual se escribe', conMarca(datosVacios(), 'Tienda Ingl').marca, 'Tienda Ingl')
igual('en la tarjeta, la marca con el trabajo', marcaYTrabajo(pedido), 'VDS · Ajustar legales')
igual('un pedido de antes, sin marca: solo el trabajo', marcaYTrabajo({ ...pedido, marca: null }), 'Ajustar legales')

console.log('\nla etapa en la que arranca')
igual('«Ajustar legales» va directo a Legales', etapaInicial('ajustar_legales'), 'legales')
igual('«Ajustar diseño», a Diseño', etapaInicial('ajustar_diseno'), 'diseno')
igual('«Hacer de cero», a Diseño', etapaInicial('hacer_de_cero'), 'diseno')
igual('«Otros», a Diseño, como siempre', etapaInicial('otros'), 'diseno')
igual('sin tipo elegido, nada', etapaInicial(''), null)
ok('cada tipo de trabajo tiene su etapa', Object.values(ETAPA_INICIAL).every(e => COLUMNAS_PACKAGING.some(c => c.estado === e)))
igual('se dice en el formulario', textoEtapaInicial('ajustar_legales'), 'Arranca en Legales (Piso 13).')
igual('sin tipo, no dice nada', textoEtapaInicial(''), null)

console.log('\nlos archivos')
igual('hasta 25 MB por archivo', MAX_BYTES_ARCHIVO_PACKAGING, 25 * 1024 * 1024)
igual('un .ai pasa', problemaConArchivoPackaging('Envase.ai', 5_000_000), null)
igual('un .PSD en mayúsculas pasa', problemaConArchivoPackaging('ARTE.PSD', 5_000_000), null)
ok('un .exe no', (problemaConArchivoPackaging('virus.exe', 100) ?? '').includes('no se puede subir'))
ok('un .svg no', (problemaConArchivoPackaging('logo.svg', 100) ?? '').includes('no se puede subir'))
ok('vacío no', (problemaConArchivoPackaging('troquel.pdf', 0) ?? '').includes('vacío'))
ok('uno de 26 MB no, y dice que deje el enlace', (problemaConArchivoPackaging('pesado.pdf', 26 * 1024 * 1024) ?? '').includes('dejá el enlace'))
igual('justo 25 MB, sí', problemaConArchivoPackaging('justo.pdf', MAX_BYTES_ARCHIVO_PACKAGING), null)
const a1 = { name: 'a.pdf', size: 10 }
const r1 = sumarArchivosPackaging([a1], [a1, { name: 'b.exe', size: 5 }, { name: 'c.png', size: 7 }])
igual('sumar: sin repetir y sin los que no van', r1.lista.map(a => a.name), ['a.pdf', 'c.png'])
igual('sumar: avisa lo que no va', r1.avisos.length, 1)
const muchos = Array.from({ length: MAX_ARCHIVOS_POR_SUBIDA + 2 }, (_, i) => ({ name: `f${i}.pdf`, size: 10 }))
const r2 = sumarArchivosPackaging([], muchos)
igual('sumar: hasta 10 por vez', r2.lista.length, MAX_ARCHIVOS_POR_SUBIDA)
igual('sumar: dice cuántos quedaron afuera', r2.avisos, ['Hasta 10 archivos por vez: 2 quedaron afuera.'])

console.log('\nlas entregas para aprobar')
igual('ninguna, nada', textoEntregasPendientes(0), null)
igual('una', textoEntregasPendientes(1), '1 entrega para aprobar')
igual('varias', textoEntregasPendientes(3), '3 entregas para aprobar')

// Ivan (31/12/2026): «en vez de entregar sería comentar» y «si yo en el
// comentario pido cambios, ¿por qué me aparece como aprobado?».
console.log('\nlos comentarios de quien coordina')
igual('quien coordina comenta', textosDelEnvio(true).boton, 'Comentar')
igual('y lo ven todos los del pedido', textosDelEnvio(true).ayuda, 'Lo ven todos los del pedido.')
ok('la ayuda de quien coordina no dice «aprobado»', !/aprob/i.test(Object.values(textosDelEnvio(true)).join(' ')))
igual('un área sigue entregando', textosDelEnvio(false).boton, 'Entregar')
ok('y su entrega espera la aprobación', textosDelEnvio(false).ayuda.includes('cuando lo aprueba'))
igual('un comentario no muestra estado', estadoAMostrar({ estado: 'comentario' }), null)
igual('una entrega aprobada sí', estadoAMostrar({ estado: 'aprobada' }), 'aprobada')
igual('una pendiente también', estadoAMostrar({ estado: 'pendiente' }), 'pendiente')
ok('es un comentario', esComentarioPackaging({ estado: 'comentario' }) && !esComentarioPackaging({ estado: 'aprobada' }))
ok('un comentario no se aprueba ni se rechaza', !seRevisa({ estado: 'comentario' }, true))
ok('una entrega pendiente sí, a quien coordina', seRevisa({ estado: 'pendiente' }, true) && !seRevisa({ estado: 'pendiente' }, false))
ok('una rechazada se puede aprobar igual', seRevisa({ estado: 'rechazada' }, true))
ok('una aprobada ya no', !seRevisa({ estado: 'aprobada' }, true))
igual('al comentar, sin nadie a quien avisar', avisoAlMandar('comentario', 0), 'Listo: comentaste en el pedido.')
igual('al comentar, con avisos', avisoAlMandar('comentario', 2), 'Listo: comentaste en el pedido. Les avisamos a 2 personas del pedido.')
igual('a una sola persona', avisoAlMandar('comentario', 1), 'Listo: comentaste en el pedido. Les avisamos a 1 persona del pedido.')
ok('nunca dice «aprobada», ni con un servidor de antes', !/aprob/i.test(avisoAlMandar('aprobada')))
ok('una entrega le llega a quien coordina', avisoAlMandar('pendiente').includes('le llegó a quien coordina'))
igual('el aviso abre la ficha del pedido', destinoDelAvisoDePackaging('12:40'), '/packaging/tablero?pedido=12')
igual('una referencia rara no navega a cualquier lado', destinoDelAvisoDePackaging('../admin'), '/packaging/tablero')
igual('sin referencia, el tablero', destinoDelAvisoDePackaging(null), '/packaging/tablero')

console.log('\nel menú del pedido: qué ve cada uno')
igual('quien coordina: abrir, mover, asignar, copiar y borrar (al final)', opcionesDelMenuDelPedido(true),
  ['abrir', 'mover', 'asignar', 'copiar', 'borrar'])
igual('los demás: abrir y copiar el link', opcionesDelMenuDelPedido(false), ['abrir', 'copiar'])
ok('sin coordinar no hay borrar, mover ni asignar',
  !opcionesDelMenuDelPedido(false).some(o => o === 'borrar' || o === 'mover' || o === 'asignar'))

console.log('\nel menú del pedido: mover y asignar')
const paraMover = columnasParaMover('mia')
igual('mover: las siete columnas, en orden', paraMover.map(c => c.estado), COLUMNAS_PACKAGING.map(c => c.estado))
igual('mover: la actual, marcada (y solo esa)', paraMover.filter(c => c.actual).map(c => c.estado), ['mia'])
const equipo = [{ id: 7, nombre: 'Mia' }, { id: 8, nombre: 'Bruno' }]
igual('asignar: «Sin asignar» primero y marcado si no lo tiene nadie',
  personasParaAsignar(equipo, { asignado_a_id: null, asignado_a: null }).map(p => [p.id, p.nombre, p.actual]),
  [[null, 'Sin asignar', true], [7, 'Mia', false], [8, 'Bruno', false]])
igual('asignar: quien lo tiene, marcado',
  personasParaAsignar(equipo, { asignado_a_id: 8, asignado_a: 'Bruno' }).filter(p => p.actual).map(p => p.id), [8])
igual('asignar: quien lo tiene y ya no está en la lista igual aparece (como en la ficha)',
  personasParaAsignar(equipo, { asignado_a_id: 3, asignado_a: 'Ana' }).map(p => [p.id, p.actual]),
  [[null, false], [3, true], [7, false], [8, false]])

console.log('\nel menú del pedido: el link y borrar')
igual('el link abre el pedido en el tablero', linkDelPedido('https://core.example/', 12), 'https://core.example/packaging/tablero?pedido=12')
igual('el link se lee', pedidoDelLink(new URL(linkDelPedido('https://core.example', 12)).search), 12)
igual('sin pedido en la dirección, nada', pedidoDelLink('?otra=1'), null)
igual('un pedido que no es un número, nada', pedidoDelLink('?pedido=12abc'), null)
igual('el pedido 0 no existe', pedidoDelLink('?pedido=0'), null)
const borrar = preguntaParaBorrar(pedido)
igual('borrar: pregunta por el pedido con su marca', borrar.texto, '¿Borrar el pedido «VDS · Galletitas 200 g»?')
ok('borrar: dice que se van el pedido, sus archivos y sus comentarios',
  /el pedido/.test(borrar.detalle) && /archivos/.test(borrar.detalle) && /comentarios/.test(borrar.detalle) && /No se puede deshacer/.test(borrar.detalle))
igual('borrar: un pedido de antes, sin marca', preguntaParaBorrar({ marca: null, producto: 'Yerba' }).texto, '¿Borrar el pedido «Yerba»?')

console.log('\nel menú no se sale de la pantalla')
const pantalla = { ancho: 1280, alto: 800 }
const menu = { ancho: 256, alto: 300 }
const m = MARGEN_DEL_MENU
let p = posicionDelMenu(punto(100, 100), menu, pantalla)
igual('clic derecho con lugar: abajo a la derecha del clic', [p.left, p.top, p.haciaArriba, p.haciaIzquierda], [100, 100, false, false])
p = posicionDelMenu(punto(1200, 100), menu, pantalla)
igual('en la columna de la derecha: abre hacia la izquierda', [p.left, p.haciaIzquierda], [1200 - 256, true])
p = posicionDelMenu(punto(100, 700), menu, pantalla)
igual('abajo de todo: abre hacia arriba', [p.top, p.haciaArriba], [700 - 300, true])
p = posicionDelMenu(punto(1270, 790), menu, pantalla)
igual('en la esquina de abajo a la derecha: arriba y a la izquierda', [p.left, p.top, p.haciaArriba, p.haciaIzquierda],
  [1270 - 256, 790 - 300, true, true])
const boton = { x: 1180, y: 400, ancho: 36, alto: 36 }
p = posicionDelMenu(boton, menu, pantalla, { alinear: 'fin' })
igual('desde «⋯»: debajo del botón y terminando en su borde derecho', [p.left, p.top],
  [1180 + 36 - 256, 400 + 36 + SEPARACION_DEL_ANCLA])
p = posicionDelMenu({ x: 1180, y: 600, ancho: 36, alto: 36 }, menu, pantalla, { alinear: 'fin' })
igual('desde «⋯» cerca de abajo: arriba del botón', [p.top, p.haciaArriba], [600 - SEPARACION_DEL_ANCLA - 300, true])
p = posicionDelMenu({ x: 4, y: 100, ancho: 36, alto: 36 }, menu, pantalla, { alinear: 'fin' })
igual('desde un botón pegado a la izquierda: arranca en el borde', [p.left, p.haciaIzquierda], [m, false])
p = posicionDelMenu(punto(200, 300), { ancho: 256, alto: 700 }, pantalla)
igual('alto que no entra ni arriba ni abajo: se corre para entrar, sin scroll', [p.top, p.altoMaximo], [800 - m - 700, null])
p = posicionDelMenu(punto(200, 300), { ancho: 256, alto: 2000 }, pantalla)
igual('más alto que la pantalla: de borde a borde, con scroll', [p.top, p.altoMaximo], [m, 800 - 2 * m])
const celular = { ancho: 390, alto: 844 }
p = posicionDelMenu(punto(200, 400), menu, celular)
ok('en el celular entra entero a lo ancho', p.left >= m && p.left + menu.ancho <= celular.ancho - m, JSON.stringify(p))
p = posicionDelMenu(punto(50, 400), { ancho: 500, alto: 300 }, celular)
igual('más ancho que la pantalla: arranca en el margen', p.left, m)
for (const [x, y] of [[0, 0], [1280, 800], [640, 0], [0, 800], [1279, 1]]) {
  const q = posicionDelMenu(punto(x, y), menu, pantalla)
  ok(`nunca se sale (${x}, ${y})`, q.left >= m && q.top >= m && q.left + menu.ancho <= pantalla.ancho - m && q.top + menu.alto <= pantalla.alto - m,
    JSON.stringify(q))
}

console.log('\nel menú con el teclado')
igual('↓ pasa a la siguiente', opcionConTecla('ArrowDown', 0, 4), 1)
igual('↓ en la última vuelve a la primera', opcionConTecla('ArrowDown', 3, 4), 0)
igual('↑ en la primera va a la última', opcionConTecla('ArrowUp', 0, 4), 3)
igual('sin ninguna marcada, ↓ va a la primera', opcionConTecla('ArrowDown', -1, 4), 0)
igual('sin ninguna marcada, ↑ va a la última', opcionConTecla('ArrowUp', -1, 4), 3)
igual('Inicio y Fin', [opcionConTecla('Home', 2, 4), opcionConTecla('End', 1, 4)], [0, 3])
igual('se saltea las deshabilitadas', opcionConTecla('ArrowDown', 0, 4, [false, true, true, false]), 3)
igual('Inicio se saltea la primera si está deshabilitada', opcionConTecla('Home', 3, 4, [true, false, false, false]), 1)
igual('otra tecla: nada', opcionConTecla('a', 0, 4), null)
igual('todas deshabilitadas: nada', opcionConTecla('ArrowDown', 0, 2, [true, true]), null)

console.log('\nel manual de marca del pedido (30/12/2026)')
igual('el texto del enlace', [textoDelManual('premium'), textoDelManual('basico')],
  ['Manual de marca premium (PDF)', 'Manual de marca básico (PDF)'])
igual('para una frase y para subirlo', [nombreDelManual('premium'), etiquetaParaSubirManual('basico')],
  ['manual de marca premium', 'Subir el manual de marca básico (PDF)'])
igual('premium con TI: el premium', manualDelPedido({ marca: 'TI', manual: 'premium' }), 'premium')
igual('premium con «Tienda Inglesa»: el premium', manualDelPedido({ marca: 'Tienda Inglesa', manual: 'premium' }), 'premium')
igual('premium sin marca (uno de antes): ninguno', manualDelPedido({ marca: null, manual: 'premium' }), null)
igual('premium con otra marca: ninguno', manualDelPedido({ marca: 'VDS', manual: 'premium' }), null)
igual('básico, con cualquier marca: el básico', [manualDelPedido({ marca: 'VDS', manual: 'basico' }), manualDelPedido({ marca: 'TI', manual: 'basico' })],
  ['basico', 'basico'])
igual('sin manual elegido: ninguno', manualDelPedido({ marca: 'TI', manual: '' }), null)

const soloPremium: ManualesPackaging = {
  manuales: [
    { tipo: 'premium', cargado: true, nombre: 'Manual de marca premium.pdf', tamano: 3_355_443, fecha: null },
    { tipo: 'basico', cargado: false, nombre: 'Manual de marca basico.pdf', tamano: null, fecha: null },
  ],
  puedo_subir: false,
}
const coordina: ManualesPackaging = { ...soloPremium, puedo_subir: true }
igual('TI premium y está cargado: el enlace', manualParaMostrar({ marca: 'TI', manual: 'premium' }, soloPremium),
  { tipo: 'premium', accion: 'bajar', puedoReemplazar: false })
igual('a quien coordina, también «Reemplazar»', manualParaMostrar({ marca: 'TI', manual: 'premium' }, coordina),
  { tipo: 'premium', accion: 'bajar', puedoReemplazar: true })
igual('básico sin cargar: nada', manualParaMostrar({ marca: 'VDS', manual: 'basico' }, soloPremium), null)
igual('básico sin cargar, a quien coordina: «Subir el manual»', manualParaMostrar({ marca: 'VDS', manual: 'basico' }, coordina),
  { tipo: 'basico', accion: 'subir', puedoReemplazar: false })
igual('premium de otra marca: nada aunque esté cargado', manualParaMostrar({ marca: 'VDS', manual: 'premium' }, coordina), null)
igual('mientras no se sabe cuáles hay: nada', manualParaMostrar({ marca: 'TI', manual: 'premium' }, null), null)
const conBasico = conManualCargado(soloPremium, { tipo: 'basico', cargado: true, nombre: 'Manual de marca basico.pdf', tamano: 10, fecha: null })
igual('con el básico recién subido: los dos cargados, en orden', conBasico.manuales.map(m => [m.tipo, m.cargado, m.tamano]),
  [['premium', true, 3_355_443], ['basico', true, 10]])
igual('y el básico ya se muestra', manualParaMostrar({ marca: 'VDS', manual: 'basico' }, conBasico)?.accion, 'bajar')
const reemplazado = conManualCargado(soloPremium, { tipo: 'premium', cargado: true, nombre: 'Manual de marca premium.pdf', tamano: 99, fecha: null })
igual('reemplazar no duplica', reemplazado.manuales.map(m => [m.tipo, m.tamano]), [['premium', 99], ['basico', null]])

igual('el manual va en PDF', problemaConManual('Manual TI Premium-1.pdf', 3_355_443), null)
ok('un .ai no va como manual', (problemaConManual('Manual.ai', 1000) ?? '').includes('va en PDF'))
ok('una imagen tampoco', (problemaConManual('Manual.png', 1000) ?? '').includes('va en PDF'))
ok('vacío, no', (problemaConManual('Manual.pdf', 0) ?? '').includes('está vacío'))
ok('más de 25 MB, no', (problemaConManual('Manual.pdf', MAX_BYTES_ARCHIVO_PACKAGING + 1) ?? '').includes('hasta 25 MB'))

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
