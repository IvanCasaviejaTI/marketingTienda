/**
 * Pruebas de lib/precios/soloEste.ts («Solo este producto», 03/12/2026).
 *
 *     npm run test:precios
 */
import {
  candidatosDe, codigosDe, compararPorPrecio, diferenciaConTi, hayOtraMoneda, hayVariasMonedas, listaCorta, precioActualTi,
  resumenSolo, soloLasCoincidencias, textoDiferencia, type FilaPrecio,
} from './soloEste'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

function fila(tienda: string, nombre: string, extra: Partial<FilaPrecio> = {}): FilaPrecio {
  return { tienda, nombre, precio: 100, moneda: 'UYU', marca: null, barcode: null, sucursal_id: null, url: `https://${tienda}/x`, ...extra }
}

// Uno por cadena y nombre, con el código de alguna sucursal si la primera no lo trae.
const filas = [
  fila('Ta-Ta', 'Coca Light 2 L', { sucursal_id: 'mvd' }),
  fila('Ta-Ta', 'Coca Light 2 L', { sucursal_id: 'salto', barcode: '1000049917' }),
  fila('Disco', 'Coca Light 2 L', { barcode: '7730197003661' }),
  fila('Disco', 'Coca Zero 2 L', { barcode: '7730197002428' }),
  fila('Fama', '', {}),
]
igual('candidatos: uno por cadena y nombre', candidatosDe(filas), [
  { tienda: 'Ta-Ta', nombre: 'Coca Light 2 L', marca: null, barcode: '1000049917' },
  { tienda: 'Disco', nombre: 'Coca Light 2 L', marca: null, barcode: '7730197003661' },
  { tienda: 'Disco', nombre: 'Coca Zero 2 L', marca: null, barcode: '7730197002428' },
])

// Solo las coincidencias, con todas sus sucursales, más lo nuevo sin repetir.
const nuevo = fila('AMV', 'Coca Light 2 L', { sucursal_id: 'centro' })
const solo = soloLasCoincidencias(
  filas,
  [{ tienda: 'Ta-Ta', nombre: 'Coca Light 2 L' }, { tienda: 'Disco', nombre: 'Coca Light 2 L' }],
  [nuevo, { ...nuevo }, filas[2]],
)
igual('quedan las dos sucursales de Ta-Ta, Disco y lo nuevo', solo.map((f) => `${f.tienda}/${f.sucursal_id}`), [
  'Ta-Ta/mvd', 'Ta-Ta/salto', 'Disco/null', 'AMV/centro',
])
igual('los códigos, sin repetir', codigosDe(solo), ['1000049917', '7730197003661'])

igual('precio de TI: la oferta si hay', precioActualTi({ precio: 142, oferta: 129 }), 129)
igual('precio de TI: si no, el regular', precioActualTi({ precio: 142, oferta: null }), 142)

const cot = { compra: 39, venta: 41 }
igual('8 % más cara', Math.round(diferenciaConTi(108, 'UYU', 100, 'UYU', null)!), 8)
igual('3 % más barata', Math.round(diferenciaConTi(97, 'UYU', 100, 'UYU', null)!), -3)
igual('en dólares contra pesos, con la venta del BROU', Math.round(diferenciaConTi(10, 'USD', 400, 'UYU', cot)!), 3)
igual('en pesos contra dólares, con la compra', Math.round(diferenciaConTi(3900, 'UYU', 100, 'USD', cot)!), 0)
igual('monedas distintas sin cotización: no se muestra', diferenciaConTi(10, 'USD', 400, 'UYU', null), null)
igual('sin precio: no se muestra', diferenciaConTi(null, 'UYU', 400, 'UYU', cot), null)
igual('TI sin precio: no se muestra', diferenciaConTi(100, 'UYU', null, 'UYU', cot), null)

igual('texto de más cara', textoDiferencia(7.6), '+8 %')
igual('texto de más barata, con el signo menos', textoDiferencia(-3.2), '−3 %')
igual('texto de igual', textoDiferencia(0.3), '0 %')

igual('hay otra moneda', hayOtraMoneda([fila('Fama', 'TV', { moneda: 'USD' })], 'UYU'), true)
igual('todo en pesos', hayOtraMoneda(filas, 'UYU'), false)

// Ordenar por precio sin mezclar pesos con dólares (07/12/2026): U$S 539 no va
// antes que $ 600 por ser «539».
const mezcla = [
  { id: 'tv-pesos', precio: 22099, moneda: 'UYU' },
  { id: 'tv-dolares', precio: 539, moneda: 'USD' },
  { id: 'coca', precio: 120, moneda: 'UYU' },
  { id: 'sin-precio', precio: null, moneda: 'UYU' },
  { id: 'funda', precio: 29, moneda: 'USD' },
]
const ordenar = (sentido: 'asc' | 'desc', cot: { compra: number; venta: number } | null) =>
  [...mezcla].sort((a, b) => compararPorPrecio(a, b, sentido, cot)).map((f) => f.id)
const brou = { compra: 40, venta: 42 } // U$S 539 = $ 22.638, más que los $ 22.099
igual('con cotización, todo en pesos (los dólares con la venta)', ordenar('asc', brou),
  ['coca', 'funda', 'tv-pesos', 'tv-dolares', 'sin-precio'])
igual('con cotización, de mayor a menor', ordenar('desc', brou),
  ['tv-dolares', 'tv-pesos', 'funda', 'coca', 'sin-precio'])
igual('sin cotización, primero los pesos y después los dólares', ordenar('asc', null),
  ['coca', 'tv-pesos', 'funda', 'tv-dolares', 'sin-precio'])
igual('sin cotización, de mayor a menor dentro de cada moneda', ordenar('desc', null),
  ['tv-pesos', 'coca', 'tv-dolares', 'funda', 'sin-precio'])
igual('sin moneda es pesos', compararPorPrecio({ precio: 10, moneda: null }, { precio: 5, moneda: 'USD' }, 'asc', null) < 0, true)
igual('pesos y dólares', hayVariasMonedas(mezcla), true)
igual('todo en pesos: no hace falta cotización', hayVariasMonedas([mezcla[0], mezcla[2], { precio: null, moneda: 'USD' }]), false)

igual('el resumen cuenta productos, no sucursales, y no el elegido', resumenSolo({
  coincidencias: [
    { tienda: 'ElDorado', nombre: 'Coca Light', como: 'elegido' },
    { tienda: 'Disco', nombre: 'Coca Light', como: 'codigo' },
    { tienda: 'Devoto', nombre: 'Coca Light', como: 'codigo' },
    { tienda: 'Fama', nombre: 'Coca Light', como: 'ia' },
  ],
  nuevos: [
    { tienda: 'Ta-Ta', nombre: 'Coca Light', como: 'codigo' },
    { tienda: 'Ta-Ta', nombre: 'Coca Light', como: 'codigo' },
    { tienda: 'AMV', nombre: 'Coca Light', como: 'modelo' },
  ],
}), { codigo: 3, ia: 1, modelo: 1, nuevos: 2 })

igual('lista corta: hasta 5 se muestran todas', listaCorta(['a', 'b', 'c', 'd', 'e']), { visibles: ['a', 'b', 'c', 'd', 'e'], resto: 0 })
igual('lista corta: 12 cadenas, 4 y 8 más', listaCorta('abcdefghijkl'.split('')), { visibles: ['a', 'b', 'c', 'd'], resto: 8 })

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nsoloEste: todo bien')
