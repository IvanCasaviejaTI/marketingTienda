/**
 * Pruebas de lib/precios/relacionados.ts (productos relacionados, 03/12/2026).
 *
 *     npm run test:precios
 */
import {
  alternar, cambio, claveCandidato, coincideBusqueda, coincideLaLista, elegidosIniciales, estaDeOferta, filasDeRelaciones, motivos, numeroDeCodigo,
  porTienda, tonoCoincidencia, type CandidatoGemelo,
} from './relacionados'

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
    ['R-000005', 'https://tienda/.p?555646', 'Disco', '562373', 'Doña Tina con las fotos', 'sí', 78])
  igual('sin datos opcionales, vacío', [filas[1]['Cómo se relacionó'], filas[1]['Otra foto'], filas[1]['Foto cadena']], [null, null, null])
  igual('la relación sin pares, con el precio de oferta de Tienda', [filas[2]['Código'], filas[2]['Cadena'], filas[2]['Precio Tienda']],
    ['R-000006', null, 45])
}

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nrelacionados: todo bien')
