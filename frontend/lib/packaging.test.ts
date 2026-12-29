/**
 * Pruebas del tablero y el formulario de Packaging (06/12/2026), y de lo del
 * 29/12/2026: la marca aparte (y cuándo aparece el manual premium), la etapa
 * en la que arranca un pedido y los archivos que se pueden subir.
 */
import {
  AREAS_PACKAGING, COLUMNAS_PACKAGING, ETAPA_INICIAL, MAX_ARCHIVOS_POR_SUBIDA, MAX_BYTES_ARCHIVO_PACKAGING, aQuienLeToca,
  columnaPackaging, conMarca, datosDe, datosVacios, esTiendaInglesa, etapaInicial, etapaSiguiente, faltaEnElPedido,
  fechaCortaPackaging, fechaYHoraPackaging, grillaDelTablero, manualesDisponibles, marcaYTrabajo, pedidoParaMandar,
  problemaConArchivoPackaging, sumarArchivosPackaging, textoDeOctogonos, textoEntregasPendientes, textoEtapaInicial,
  type SolicitudPackaging,
} from './packaging'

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

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
