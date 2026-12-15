/**
 * Pruebas de lib/precios/relacionados.ts (productos relacionados, 03/12/2026).
 *
 *     npm run test:precios
 */
import {
  agruparPorRelacion, alternar, alternarRango, cambio, claveCandidato, coincideBusqueda, coincideLaLista, elegidosIniciales, estaDeOferta,
  filasDeRelaciones, menorCoincidencia, motivos, numeroDeCodigo, porTienda, rangoDeCoincidencia, relacionesALaVista, tonoCoincidencia,
  vistaCambiada, vistaFiltra, VISTA_DE_SIEMPRE, alternarCadena, cadenasDeLaLista, filtrosActivos, type CandidatoGemelo,
  type VistaRelaciones,
} from './relacionados'
import { pedidoDeGemelos, propuestosDescartados, TOPE_INDICACIONES, veredicto } from './relacionados'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

function candidato(tienda: string, nombre: string, extra: Partial<CandidatoGemelo> = {}): CandidatoGemelo {
  return {
    tienda, cadena: tienda, nombre, precio: 100, precio_lista: null, moneda: 'UYU', sku: nombre, barcode: null, marca: null,
    url: `https://${tienda}/x`, sucursal_id: null, sucursal_nombre: null, sucursales: 1, termino: 'x', coincidencia: 90,
    detalle: { nombre: 80, marca: true, variante: true, faltan: [], tamano: true, codigo: null, precio: 100 },
    ia: true, foto: 'igual', por_que: null, imagen: null, sugerido: false, como: 'parecido', ...extra,
  }
}

const candidatos = [
  candidato('Ta-Ta', 'Coca Cola Retornable 2 L', { sugerido: true }),
  candidato('Ta-Ta', 'Coca Cola Zero Retornable 2 L'),
  candidato('ElDorado', 'Refresco Coca Cola Retornable 2Lt', { sugerido: true, sucursal_id: '5' }),
]

// Vienen tildados los sugeridos, uno por tienda.
const iniciales = elegidosIniciales(candidatos)
igual('sugeridos tildados', Array.from(iniciales).sort(), [claveCandidato(candidatos[2]), claveCandidato(candidatos[0])].sort())

// Tildar la Zero destilda la otra de Ta-Ta; El Dorado sigue.
const conZero = alternar(iniciales, candidatos, claveCandidato(candidatos[1]))
igual('uno por tienda', Array.from(conZero).sort(), [claveCandidato(candidatos[2]), claveCandidato(candidatos[1])].sort())
igual('destildar', alternar(conZero, candidatos, claveCandidato(candidatos[1])).has(claveCandidato(candidatos[1])), false)

igual('por tienda', porTienda(candidatos).map((g) => [g.tienda, g.candidatos.length]), [['Ta-Ta', 2], ['ElDorado', 1]])

igual('motivos', motivos({ nombre: 84, marca: true, variante: false, faltan: ['bridge'], tamano: false, codigo: true, precio: 0 }), [
  'Nombre 84 %', 'Misma marca', 'Otra variante', 'Otro tamaño', 'Le falta: bridge', 'Mismo código de barras', 'Precio muy distinto',
])
igual('tono', [tonoCoincidencia(93), tonoCoincidencia(70), tonoCoincidencia(45), tonoCoincidencia(null)], ['alto', 'medio', 'bajo', 'bajo'])

// El código de la relación, como lo escriba la persona.
igual('códigos', ['R-000123', 'r123', '123', ' R - 7 ', 'bridge'].map(numeroDeCodigo), [123, 123, 123, 7, null])

const rel = { id: 123, codigo: 'R-000123', ti_sku: '34888', ti_nombre: 'Galletas Obleas Bridge Rellenas EL TRIGAL 140 g' }
const items = [
  { relacion_id: 123, nombre: 'Obleas chocolate bridge EL TRIGAL', tienda: 'Disco' },
  { relacion_id: 9, nombre: 'Coca Cola', tienda: 'Ta-Ta' },
]
igual('busca por código', coincideBusqueda('R-000123', rel, items), true)
igual('otro código no', coincideBusqueda('R-000124', rel, items), false)
igual('busca por SKU', coincideBusqueda('34888', rel, items), true)
igual('busca por nombre sin tildes', coincideBusqueda('BRIDGE trígal', rel, items), true)
igual('busca por la cadena', coincideBusqueda('disco', rel, items), true)
igual('no la de otra relación', coincideBusqueda('coca', rel, items), false)
igual('vacío muestra todo', coincideBusqueda('  ', rel, items), true)

// Las listas arrancan plegadas: se abre sola la que tiene lo buscado (08/12/2026).
const coca = { id: 9, codigo: 'R-000009', ti_sku: '306915', ti_nombre: 'Coca-Cola 2 L' }
igual('la lista con el código del link', coincideLaLista('R-000123', [coca, rel], items), true)
igual('la lista sin ese código', coincideLaLista('R-000123', [coca], items), false)
igual('por el nombre de un producto de otra cadena', coincideLaLista('disco trigal', [coca, rel], items), true)
igual('sin buscar nada, ninguna se abre por el buscador', coincideLaLista('  ', [coca, rel], items), false)

// Filtrar y ordenar por coincidencia, y bajar lo que se ve (08/12/2026).
{
  const r = (id: number, nombre: string) => ({ id, codigo: `R-${String(id).padStart(6, '0')}`, ti_sku: String(1000 + id), ti_nombre: nombre })
  const par = (relacion_id: number, coincidencia: number | null, tienda = 'Disco') =>
    ({ relacion_id, coincidencia, nombre: `Par de ${relacion_id}`, tienda })
  const relaciones = [r(1, 'Coca-Cola 2 L'), r(2, 'Pepsi 2 L'), r(3, 'Agua Salus'), r(4, 'Sprite 2 L'), r(5, 'Fanta 2 L')]
  const pares = [
    par(1, 95), par(1, 62, 'Ta-Ta'), // la Coca: su par más dudoso es de 62
    par(2, 90),
    par(3, 70), par(3, null, 'ElDorado'),
    par(4, null),                     // sin porcentaje
    par(5, 89),
  ]
  const porRel = agruparPorRelacion(pares)
  const ids = (xs: { id: number }[]) => xs.map((x) => x.id)
  const ver = (vista: VistaRelaciones, filtro = '', primeroSi?: (p: typeof pares) => boolean) =>
    ids(relacionesALaVista(relaciones, porRel, filtro, vista, primeroSi))

  igual('el score es el par más dudoso', [menorCoincidencia(porRel.get(1)!), menorCoincidencia(porRel.get(3)!), menorCoincidencia(porRel.get(4)!)], [62, 70, null])
  igual('rangos: baja < 70, media 70 a 89, alta 90 o más',
    [69.9, 70, 89, 89.9, 90, 100].map(rangoDeCoincidencia), ['baja', 'media', 'media', 'media', 'alta', 'alta'])
  igual('sin porcentaje, sin rango', rangoDeCoincidencia(null), null)

  igual('sin filtro ni orden, como siempre', ver(VISTA_DE_SIEMPRE), [1, 2, 3, 4, 5])
  igual('solo las bajas', ver({ rangos: ['baja'], orden: 'como_siempre' }), [1])
  igual('medias y altas', ver({ rangos: ['media', 'alta'], orden: 'como_siempre' }), [2, 3, 5])
  igual('la que no tiene porcentaje no entra en ningún rango', ver({ rangos: ['baja', 'media', 'alta'], orden: 'como_siempre' }), [1, 2, 3, 5])
  igual('más baja primero (las sin porcentaje al final)', ver({ rangos: [], orden: 'baja_primero' }), [1, 3, 5, 2, 4])
  igual('más alta primero (las sin porcentaje al final)', ver({ rangos: [], orden: 'alta_primero' }), [2, 5, 3, 1, 4])
  igual('el filtro, el orden y el buscador juntos', ver({ rangos: ['media', 'alta'], orden: 'baja_primero' }, '2 L'), [5, 2])
  igual('primero las que cambiaron, cada grupo en su orden',
    ver({ rangos: [], orden: 'baja_primero' }, '', (p) => p.some((it) => it.relacion_id === 2 || it.relacion_id === 5)), [5, 2, 1, 3, 4])
  igual('a igual coincidencia, como estaban', ids(relacionesALaVista([r(7, 'a'), r(8, 'b')], agruparPorRelacion([par(7, 80), par(8, 80)]), '', { rangos: [], orden: 'alta_primero' })), [7, 8])

  igual('tildar y destildar rangos (quedan en orden)', [
    alternarRango(VISTA_DE_SIEMPRE, 'alta').rangos,
    alternarRango({ rangos: ['alta'], orden: 'baja_primero' }, 'baja'),
    alternarRango({ rangos: ['baja', 'alta'], orden: 'como_siempre' }, 'baja').rangos,
  ], [['alta'], { rangos: ['baja', 'alta'], orden: 'baja_primero' }, ['alta']])
  igual('si la vista cambia algo', [vistaCambiada(VISTA_DE_SIEMPRE), vistaCambiada({ rangos: ['baja'], orden: 'como_siempre' }),
    vistaCambiada({ rangos: [], orden: 'alta_primero' }), vistaCambiada({ ...VISTA_DE_SIEMPRE, cadenas: ['Ta-Ta'] })], [false, true, true, true])
  igual('si deja afuera algo (el orden solo, no)', [vistaFiltra({ rangos: [], orden: 'alta_primero' }),
    vistaFiltra({ ...VISTA_DE_SIEMPRE, cadenas: ['Ta-Ta'] }), vistaFiltra({ rangos: ['alta'], orden: 'como_siempre' })], [false, true, true])
  igual('cuántos filtros dice el botón cerrado («Filtrar (3)»)', [filtrosActivos(VISTA_DE_SIEMPRE),
    filtrosActivos({ rangos: ['baja', 'alta'], orden: 'como_siempre' }), filtrosActivos({ rangos: [], orden: 'alta_primero' }),
    filtrosActivos({ rangos: ['media'], orden: 'baja_primero', cadenas: ['Ta-Ta'] })], [0, 2, 1, 3])

  // Las cadenas de la lista (08/12/2026: «sigo sin ver las nuevas empresas»).
  igual('las cadenas, de más a menos productos de Tienda', cadenasDeLaLista([...pares, { relacion_id: null, tienda: 'FarmaShop' }]),
    [{ tienda: 'Disco', productos: 5 }, { tienda: 'ElDorado', productos: 1 }, { tienda: 'Ta-Ta', productos: 1 }])
  igual('solo las de una cadena', ver({ ...VISTA_DE_SIEMPRE, cadenas: ['Ta-Ta'] }), [1])
  igual('las de dos cadenas', ver({ ...VISTA_DE_SIEMPRE, cadenas: ['Ta-Ta', 'ElDorado'] }), [1, 3])
  igual('la cadena con el rango', ver({ rangos: ['media'], orden: 'como_siempre', cadenas: ['ElDorado', 'Disco'] }), [3, 5])
  igual('una vista vieja, sin cadenas, ve todas', ver({ rangos: [], orden: 'como_siempre' }), [1, 2, 3, 4, 5])
  igual('tildar y destildar cadenas', [alternarCadena(VISTA_DE_SIEMPRE, 'Pigalle').cadenas,
    alternarCadena({ ...VISTA_DE_SIEMPRE, cadenas: ['Pigalle', 'LOi'] }, 'Pigalle').cadenas,
    alternarCadena({ rangos: ['alta'], orden: 'baja_primero' }, 'LOi')],
  [['Pigalle'], ['LOi'], { rangos: ['alta'], orden: 'baja_primero', cadenas: ['LOi'] }])

  // El Excel baja lo que se ve, en ese orden.
  const conDatos = relacionesALaVista(
    relaciones.map((x) => ({ ...x, ti_precio: 10, ti_oferta: null, ti_moneda: 'UYU', ti_gtin: null })), porRel, '',
    { rangos: ['baja', 'media'], orden: 'baja_primero' },
  )
  const filas = filasDeRelaciones(conDatos, pares.map((p, i) => ({ ...p, id: i + 1, sku: null, url: '', precio_actual: 1, moneda: 'UYU', sucursal_nombre: null })), () => undefined)
  igual('el Excel con el filtro y el orden', filas.map((f) => [f['Código'], f['Coincidencia %']]),
    [['R-000001', 95], ['R-000001', 62], ['R-000003', 70], ['R-000003', null], ['R-000005', 89]])
}

igual('oferta', [estaDeOferta({ precio_actual: 155, precio_lista: 165 }), estaDeOferta({ precio_actual: 155, precio_lista: null })], [true, false])
igual('cambio', [
  cambio({ precio_actual: 155, antes: { precio: 165 } }),
  cambio({ precio_actual: 170, antes: { precio: 165 } }),
  cambio({ precio_actual: 165, antes: null }),
], ['baja', 'sube', null])
// De pesos a dólares no subió ni bajó (07/12/2026): «▼ $ 22.099 → U$S 539» era una baja falsa.
igual('cambio de moneda', [
  cambio({ precio_actual: 539, moneda: 'USD', antes: { precio: 22099, moneda: 'UYU' } }),
  cambio({ precio_actual: 22099, moneda: 'UYU', antes: { precio: 539, moneda: 'USD' } }),
  cambio({ precio_actual: 100, moneda: 'USD', antes: { precio: 100, moneda: 'UYU' } }),
  cambio({ precio_actual: 529, moneda: 'USD', antes: { precio: 539, moneda: 'USD' } }),
], ['moneda', 'moneda', 'moneda', 'baja'])
// «No está cargado en esta sucursal» (Ivan, 03/12/2026): sin precio no hay oferta ni flecha.
igual('sin precio en la sucursal', [
  estaDeOferta({ precio_actual: null, precio_lista: 165 }),
  cambio({ precio_actual: null, antes: { precio: 165 } }),
], [false, null])

// Bajar las relaciones en un Excel para revisarlas (08/12/2026).
{
  const rels = [
    { id: 5, codigo: 'R-000005', ti_sku: '555646', ti_nombre: 'Vino PENFOLDS Koonunga Hill 750 ml', ti_precio: 1418,
      ti_oferta: null, ti_moneda: 'UYU', ti_gtin: '012354002708' },
    { id: 6, codigo: 'R-000006', ti_sku: '100', ti_nombre: 'Sin pares', ti_precio: 50, ti_oferta: 45, ti_moneda: 'UYU', ti_gtin: null },
  ]
  const items = [
    { id: 11, relacion_id: 5, tienda: 'Disco', sku: '562373', nombre: 'Vino tinto syrah cabernet sauvignon Penfolds 750 ml',
      url: 'https://www.disco.com.uy/product/p/562373', barcode: '9310297010905', precio_actual: 1375, moneda: 'UYU',
      sucursal_nombre: 'Disco Fresh Market', coincidencia: 78, como: 'ia', foto_distinta: true, imagen: 'https://foto' },
    { id: 12, relacion_id: 5, tienda: 'Geant', sku: '562373', nombre: 'Vino tinto syrah cabernet sauvignon Penfolds 750 ml',
      url: 'https://www.geant.com.uy/product/p/562373', precio_actual: 1418, moneda: 'UYU', sucursal_nombre: null },
    { id: 13, relacion_id: null, tienda: 'Ta-Ta', sku: '1', nombre: 'suelto', url: 'x', precio_actual: 1, moneda: 'UYU', sucursal_nombre: null },
  ]
  const filas = filasDeRelaciones(rels, items, (sku) => `https://tienda/.p?${sku}`)
  igual('una fila por par, y la relación sin pares también; el suelto no', filas.length, 3)
  igual('el par con todo lo de Tienda y lo de la cadena', [filas[0]['Código'], filas[0]['Link Tienda'], filas[0]['Cadena'],
    filas[0]['Número en la cadena'], filas[0]['Cómo se relacionó'], filas[0]['Otra foto'], filas[0]['Coincidencia %']],
    ['R-000005', 'https://tienda/.p?555646', 'Disco', '562373', 'Valentina con las fotos', 'sí', 78])
  igual('sin datos opcionales, vacío', [filas[1]['Cómo se relacionó'], filas[1]['Otra foto'], filas[1]['Foto cadena']], [null, null, null])
  igual('la relación sin pares, con el precio de oferta de Tienda', [filas[2]['Código'], filas[2]['Cadena'], filas[2]['Precio Tienda']],
    ['R-000006', null, 45])
}

// «Buscar gemelos» con indicaciones para Valentina (non food, 09/12/2026).
{
  igual('el mismo producto: el pedido de siempre', pedidoDeGemelos('mismo', 'algo'), {})
  igual('sin modo: el pedido de siempre', pedidoDeGemelos(undefined, 'algo'), {})
  igual('equivalente, con las indicaciones sin espacios en las puntas (los renglones quedan)',
    pedidoDeGemelos('equivalente', '  Split 12.000 BTU inverter,\ncualquier marca  '),
    { modo: 'equivalente', indicaciones: 'Split 12.000 BTU inverter,\ncualquier marca' })
  igual('equivalente sin decir nada', pedidoDeGemelos('equivalente', '   '), { modo: 'equivalente', indicaciones: null })
  igual('hasta el tope de letras', pedidoDeGemelos('equivalente', 'x'.repeat(500)).indicaciones?.length, TOPE_INDICACIONES)

  igual('equivalente que sirve, con el porqué', veredicto({ ia: true, por_que: '12000 BTU inverter, frío/calor' }, 'equivalente'),
    { tono: 'si', clave: 'precios.relacionados.equivalente.sirve', por_que: '12000 BTU inverter, frío/calor' })
  igual('equivalente que no sirve', veredicto({ ia: false, por_que: 'es de 9000 BTU' }, 'equivalente'),
    { tono: 'no', clave: 'precios.relacionados.equivalente.noSirve', por_que: 'es de 9000 BTU' })
  igual('el mismo: sin porqué si es', veredicto({ ia: true, por_que: 'x' }, 'mismo'),
    { tono: 'si', clave: 'precios.relacionados.esElMismo', por_que: null })
  igual('el mismo: con porqué si no es', veredicto({ ia: false, por_que: 'otro tamaño' }, 'mismo'),
    { tono: 'no', clave: 'precios.relacionados.noEsElMismo', por_que: 'otro tamaño' })
  igual('sin Valentina, nada', veredicto({ ia: null, por_que: null }, 'equivalente'), null)
}

// Lo que la persona le corrige a Valentina al guardar (15/12/2026): los que
// ella propuso y la persona destildó, para que lo revise en su rutina.
{
  const propuesto = candidato('Ta-Ta', 'Coca 2 L', { sugerido: true, ia: true, por_que: 'misma foto' })
  const otroDeTata = candidato('Ta-Ta', 'Coca Zero 2 L', { ia: false })
  const porLaFicha = candidato('Disco', 'Coca 2 L Disco', { sugerido: true, ia: null, como: 'ficha' })
  const todos = [propuesto, otroDeTata, porLaFicha]
  igual('si guarda lo que propuso, nada', propuestosDescartados(todos, elegidosIniciales(todos)), [])
  igual('si lo destilda, va con lo que dijo ella',
    propuestosDescartados(todos, new Set([claveCandidato(otroDeTata), claveCandidato(porLaFicha)])),
    [{ tienda: 'Ta-Ta', nombre: 'Coca 2 L', sku: 'Coca 2 L', por_que: 'misma foto' }])
  igual('lo que no propuso ella (la ficha) no cuenta', propuestosDescartados([porLaFicha], new Set()), [])
}

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nrelacionados: todo bien')
