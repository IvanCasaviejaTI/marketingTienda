/**
 * Pruebas de lib/precios/relacionados.ts (productos relacionados, 03/12/2026).
 *
 *     npm run test:precios
 */
import {
  alternar, cambio, claveCandidato, coincideBusqueda, elegidosIniciales, estaDeOferta, motivos, numeroDeCodigo,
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

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nrelacionados: todo bien')
