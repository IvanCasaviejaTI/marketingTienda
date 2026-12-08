/**
 * Pruebas del tablero y el formulario de Packaging (06/12/2026).
 */
import {
  AREAS_PACKAGING, COLUMNAS_PACKAGING, aQuienLeToca, columnaPackaging, datosDe, datosVacios, etapaSiguiente,
  faltaEnElPedido, fechaCortaPackaging, grillaDelTablero, pedidoParaMandar, textoDeOctogonos, type SolicitudPackaging,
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
  id: 1, producto: 'Galletitas 200 g', tipo_trabajo: 'ajustar_legales', detalle_trabajo: null, troquel: null,
  legales: null, tiene_octogonos: true, cantidad_octogonos: 2, codigo_ean: null, referencias: null, manual: 'basico',
  estado: 'diseno', asignado_a_id: null, asignado_a: null, creado_por_id: 3, creado_por: 'Ana', created_at: '2026-12-07T12:00:00Z', updated_at: null,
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

console.log('\na quién le toca')
igual('sin persona, al sector de la etapa', aQuienLeToca(pedido, 9), { texto: 'Le toca a Piso 13: diseño', aMi: false })
igual('con persona, a ella', aQuienLeToca({ ...pedido, asignado_a_id: 4, asignado_a: 'Bea' }, 9), { texto: 'Le toca a Bea: diseño', aMi: false })
igual('si es quien mira, a vos', aQuienLeToca({ ...pedido, asignado_a_id: 9, asignado_a: 'Yo' }, 9), { texto: 'Te toca a vos: diseño', aMi: true })
igual('finalizado, a nadie', aQuienLeToca({ ...pedido, estado: 'finalizados' }, 9), null)

console.log('\nel formulario')
igual('vacío, pide el producto primero', faltaEnElPedido(datosVacios()), 'Escribí el producto o la marca.')
const lleno = { ...datosVacios(), producto: ' Yerba 1 kg ', tipo_trabajo: 'hacer_de_cero' as const, manual: 'premium' as const }
igual('con lo obligatorio, no falta nada', faltaEnElPedido(lleno), null)
igual('«Otros» pide contar qué trabajo', faltaEnElPedido({ ...lleno, tipo_trabajo: 'otros' }), 'Contá qué trabajo necesitás.')
igual('con octógonos, pide cuántos', faltaEnElPedido({ ...lleno, tiene_octogonos: true, cantidad_octogonos: '0' }), 'Indicá cuántos octógonos tiene el producto.')
const mandado = pedidoParaMandar({ ...lleno, detalle_trabajo: 'quedó de antes', troquel: '  ', tiene_octogonos: true, cantidad_octogonos: '3' })
igual('se manda sin espacios de más', mandado.producto, 'Yerba 1 kg')
igual('lo vacío va como null', mandado.troquel, null)
igual('el detalle es solo de «Otros»', mandado.detalle_trabajo, null)
igual('la cantidad, como número', mandado.cantidad_octogonos, 3)
igual('sin octógonos no se manda cantidad', pedidoParaMandar({ ...lleno, cantidad_octogonos: '3' }).cantidad_octogonos, null)
igual('editar arranca con lo guardado', datosDe(pedido).cantidad_octogonos, '2')

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
