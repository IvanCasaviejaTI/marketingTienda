/**
 * Pruebas de lib/precios/canasta.ts: «¿Dónde conviene comprar esta lista?»
 * (Ivan, 08/12/2026). Con un surtido de seis productos en Tienda Inglesa y
 * cinco cadenas, y lo que dice Valentina con los textos de verdad (es.json).
 *
 *     npm run test:precios
 */
import * as fs from 'fs'
import * as path from 'path'
import {
  cantidadDe, CUANTOS_PESAN, dondeConviene, explicar, leerCantidad, lugaresDelSurtido, textoCantidad, textoPesos,
  textoPorcentaje, TIENDA_INGLESA, type ItemDelSurtido, type RelacionDelSurtido, type Traducir,
} from './canasta'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

// Los textos de verdad, con un t chiquito: {{valor}} y los plurales _one/_other.
type Nodo = { [clave: string]: Nodo | string }
const leer = (idioma: string) =>
  JSON.parse(fs.readFileSync(path.resolve(process.cwd(), `lib/locales/${idioma}.json`), 'utf8')) as Nodo
const ES = leer('es')

function buscar(raiz: Nodo, clave: string): Nodo | string | undefined {
  let nodo: Nodo | string | undefined = raiz
  for (const parte of clave.split('.')) nodo = typeof nodo === 'object' ? nodo[parte] : undefined
  return nodo
}

const t: Traducir = (clave, valores = {}) => {
  const plural = typeof valores.count === 'number' ? buscar(ES, `${clave}_${valores.count === 1 ? 'one' : 'other'}`) : undefined
  const texto = plural ?? buscar(ES, clave)
  if (typeof texto !== 'string') throw new Error(`Falta el texto ${clave}`)
  return texto.replace(/\{\{(\w+)\}\}/g, (_, k: string) => String(valores[k]))
}

const ETIQUETAS: Record<string, string> = { ElDorado: 'El Dorado', Geant: 'Géant' }
const etiqueta = (tienda: string) => ETIQUETAS[tienda] ?? tienda
// «$ 4.210» y «−8 %» llevan un espacio duro (no se cortan en dos renglones): acá, como uno común.
const conEspacios = (frases: string[]) => frases.map((f) => f.replace(/\u00a0/g, ' '))

const SUCURSAL: Record<string, string> = {
  'Ta-Ta': 'Montevideo', Disco: 'Disco Fresh Market Scoseria', Devoto: 'Devoto Fresh Market Malvín',
  Geant: 'Géant Parque Roosevelt', ElDorado: 'Montevideo',
}

function rel(id: number, nombre: string, cantidad: number | null, precio: number | null, oferta: number | null = null): RelacionDelSurtido {
  return { id, ti_nombre: nombre, ti_precio: precio, ti_oferta: oferta, ti_moneda: 'UYU', cantidad }
}

function item(relacion: number, tienda: string, precio: number | null, extra: Partial<ItemDelSurtido> = {}): ItemDelSurtido {
  return { relacion_id: relacion, tienda, precio_actual: precio, moneda: 'UYU', sucursal_nombre: SUCURSAL[tienda] ?? null, ...extra }
}

// El surtido: en Tienda Inglesa, 600 + 720 + 270 + 300 + 300 + 2.400 = $ 4.590.
const surtido = [
  rel(1, 'Pechuga de pollo', 2, 300),
  rel(2, 'Carne vacuna', 1, 720),
  rel(3, 'Arroz', 3, 90),
  rel(4, 'Leche', 6, 50),
  rel(5, 'Aceite de girasol', 2, 170, 150), // en oferta: cuenta la oferta
  rel(6, 'Yerba', 1, 2400),
]

const productos: ItemDelSurtido[] = [
  // Ta-Ta tiene todo: 450 + 600 + 210 + 330 + 220 + 2.400 = $ 4.210. Dos arroces: cuenta el más barato.
  item(1, 'Ta-Ta', 225), item(2, 'Ta-Ta', 600), item(3, 'Ta-Ta', 85), item(3, 'Ta-Ta', 70), item(4, 'Ta-Ta', 55),
  item(5, 'Ta-Ta', 110), item(6, 'Ta-Ta', 2400),
  // Géant tiene todo, más caro: $ 4.737.
  item(1, 'Geant', 310), item(2, 'Geant', 750), item(3, 'Geant', 95), item(4, 'Geant', 52), item(5, 'Geant', 160),
  item(6, 'Geant', 2450),
  // Disco no tiene la yerba: $ 1.937 de lo demás.
  item(1, 'Disco', 230), item(2, 'Disco', 700), item(3, 'Disco', 75), item(4, 'Disco', 52), item(5, 'Disco', 120),
  // Devoto la tiene, pero sin precio en su sucursal: $ 1.947 de lo demás.
  item(1, 'Devoto', 235), item(2, 'Devoto', 700), item(3, 'Devoto', 75), item(4, 'Devoto', 52), item(5, 'Devoto', 120),
  item(6, 'Devoto', null),
  // El Dorado tiene la carne en dólares: no se mezcla, le falta. $ 3.380 de lo demás.
  item(1, 'ElDorado', 200), item(2, 'ElDorado', 15, { moneda: 'USD' }), item(3, 'ElDorado', 60), item(4, 'ElDorado', 50),
  item(5, 'ElDorado', 100), item(6, 'ElDorado', 2300),
  // Uno sin producto de Tienda y uno de otra relación: no cuentan.
  { relacion_id: null, tienda: 'Ta-Ta', precio_actual: 1, moneda: 'UYU' },
  item(99, 'Ta-Ta', 1),
]

const sin = (lista: ItemDelSurtido[], relacion: number, tienda: string) =>
  lista.filter((it) => !(it.relacion_id === relacion && it.tienda === tienda))

console.log('Cuánto sale el surtido en cada lugar')
const lugares = lugaresDelSurtido(surtido, productos)
igual('primero los completos, del más barato al más caro; después los incompletos', lugares.map((l) => [l.tienda, l.total, l.faltan]), [
  ['Ta-Ta', 4210, 0], [TIENDA_INGLESA, 4590, 0], ['Geant', 4737, 0], ['Disco', 1937, 1], ['Devoto', 1947, 1], ['ElDorado', 3380, 1],
])
igual('la sucursal de referencia de cada cadena sale de sus productos', lugares.map((l) => l.sucursal), [
  'Montevideo', null, 'Géant Parque Roosevelt', 'Disco Fresh Market Scoseria', 'Devoto Fresh Market Malvín', 'Montevideo',
])
igual('Disco, Devoto y Géant van por separado', lugares.filter((l) => ['Disco', 'Devoto', 'Geant'].includes(l.tienda)).length, 3)
igual('de dos productos de la misma cadena, el más barato', lugares[0].precios[3], 70)
igual('en Tienda Inglesa, la oferta', lugares[1].precios[5], 150)
igual('en otra moneda, falta', lugares[5].precios[2], undefined)

console.log('Gana una cadena: contra Tienda Inglesa')
const v = dondeConviene(surtido, productos)!
igual('gana Ta-Ta y se compara con Tienda Inglesa', [v.ganador.tienda, v.comparacion.contra.tienda, v.unicoCompleto],
  ['Ta-Ta', TIENDA_INGLESA, false])
igual('$ 380 menos en los 6 productos (−8,28 %)', [v.comparacion.comunes, v.comparacion.ahorro,
  Math.round(v.comparacion.porcentaje * 100) / 100], [6, 380, -8.28])
igual(`lo que más pesa: los ${CUANTOS_PESAN} que más ahorran (la leche sale más y no entra)`,
  v.comparacion.pesan.map((p) => [p.nombre, p.ahorro]), [['Pechuga de pollo', 150], ['Carne vacuna', 120], ['Aceite de girasol', 80]])
igual('lo que dice Valentina', conEspacios(explicar(v, etiqueta, t)), [
  'Hoy conviene Ta-Ta (Montevideo): el surtido sale $ 4.210, $ 380 menos que en Tienda Inglesa (−8 %).',
  'Lo que más pesa: Pechuga de pollo ($ 150 menos), Carne vacuna ($ 120 menos), Aceite de girasol ($ 80 menos).',
])

console.log('Gana Tienda Inglesa: contra el segundo')
const yerbaCara = productos.map((it) => (it.relacion_id === 6 && it.tienda === 'Ta-Ta' ? { ...it, precio_actual: 2900 } : it))
const v2 = dondeConviene(surtido, yerbaCara)!
igual('gana Tienda Inglesa; el segundo es Ta-Ta', [v2.ganador.tienda, v2.comparacion.contra.tienda], [TIENDA_INGLESA, 'Ta-Ta'])
igual('lo que dice Valentina', conEspacios(explicar(v2, etiqueta, t)), [
  'Hoy conviene Tienda Inglesa: el surtido sale $ 4.590, $ 120 menos que en Ta-Ta (−3 %).',
  'Lo que más pesa: Yerba ($ 500 menos), Leche ($ 30 menos).',
])

console.log('La cantidad cambia dónde conviene')
const muchaLeche = surtido.map((r) => (r.id === 4 ? { ...r, cantidad: 90 } : r))
const v3 = dondeConviene(muchaLeche, productos)!
igual('con 90 leches conviene Tienda Inglesa, por poco', conEspacios(explicar(v3, etiqueta, t)), [
  'Hoy conviene Tienda Inglesa: el surtido sale $ 8.790, $ 40 menos que en Ta-Ta (−0,5 %).',
  'Lo que más pesa: Leche ($ 450 menos).',
])
igual('sin cantidad (o una que no sirve), 1', [cantidadDe({}), cantidadDe({ cantidad: null }), cantidadDe({ cantidad: 0 }),
  cantidadDe({ cantidad: Number.NaN }), cantidadDe({ cantidad: 2.5 })], [1, 1, 1, 1, 2.5])

console.log('Tienda Inglesa es la única con todo')
const sinYerbas = sin(sin(productos, 6, 'Ta-Ta'), 6, 'Geant')
const v4 = dondeConviene(surtido, sinYerbas)!
igual('gana Tienda Inglesa; el segundo es el incompleto más barato', [v4.ganador.tienda, v4.unicoCompleto,
  v4.comparacion.contra.tienda, v4.comparacion.comunes], [TIENDA_INGLESA, true, 'Ta-Ta', 5])
igual('lo dice, y que en lo que tienen los dos sale más (sin «lo que más pesa»)', conEspacios(explicar(v4, etiqueta, t)), [
  'Hoy conviene Tienda Inglesa: es el único lugar con todo el surtido y sale $ 4.590.',
  'En los 5 productos que tienen los dos, Tienda Inglesa sale $ 380 más que Ta-Ta (+21 %).',
])

console.log('Una cadena es la única con todo y a Tienda Inglesa le falta algo')
const sinYerbaEnTi = surtido.map((r) => (r.id === 6 ? { ...r, ti_precio: null } : r))
const v5 = dondeConviene(sinYerbaEnTi, sin(productos, 6, 'Ta-Ta'))!
igual('gana Géant: la comparación con Tienda Inglesa, en lo que tienen los dos', conEspacios(explicar(v5, etiqueta, t)), [
  'Hoy conviene Géant (Géant Parque Roosevelt): es el único lugar con todo el surtido y sale $ 4.737.',
  'En los 5 productos que tienen los dos, Géant sale $ 97 más que Tienda Inglesa (+4 %).',
])

console.log('Ninguno tiene todo: el que menos le falta y, entre esos, el más barato')
const v6 = dondeConviene(sinYerbaEnTi, sinYerbas)!
igual('todos con uno de menos: gana el más barato', v6.lugares.map((l) => [l.tienda, l.faltan]), [
  ['Ta-Ta', 1], ['Disco', 1], ['Devoto', 1], [TIENDA_INGLESA, 1], ['Geant', 1], ['ElDorado', 1],
])
igual('aclara que le falta', conEspacios(explicar(v6, etiqueta, t)), [
  'Ningún lugar tiene todo el surtido. Hoy conviene Ta-Ta (Montevideo): le falta 1 producto y lo que tiene sale $ 1.810.',
  'En los 5 productos que tienen los dos, Ta-Ta sale $ 380 menos que Tienda Inglesa (−17 %).',
  'Lo que más pesa: Pechuga de pollo ($ 150 menos), Carne vacuna ($ 120 menos), Aceite de girasol ($ 80 menos).',
])
const masFaltas = dondeConviene(sinYerbaEnTi, sin(sinYerbas, 1, 'Ta-Ta'))!
igual('a Ta-Ta le faltan dos: gana Disco aunque Ta-Ta sume menos', [masFaltas.ganador.tienda,
  masFaltas.lugares[masFaltas.lugares.length - 1].tienda], ['Disco', 'Ta-Ta'])

console.log('Da lo mismo')
const parejo = [rel(1, 'Fideos', 2, 50), rel(2, 'Salsa', 1, 100)]
const v7 = dondeConviene(parejo, [item(1, 'Ta-Ta', 60), item(2, 'Ta-Ta', 80)])!
igual('a igual total, Tienda Inglesa primero, y lo dice', conEspacios(explicar(v7, etiqueta, t)), [
  'Hoy da lo mismo Tienda Inglesa que Ta-Ta: el surtido sale $ 200 en los dos.',
])

console.log('Cuándo no hay panel')
igual('un solo producto', dondeConviene([rel(1, 'A', 1, 100)], [item(1, 'Ta-Ta', 90)]), null)
igual('ninguna cadena', dondeConviene(surtido, []), null)
igual('dos productos, pero uno sin ningún precio', dondeConviene([rel(1, 'A', 1, 100), rel(2, 'B', 1, null)],
  [item(1, 'Ta-Ta', 90), item(2, 'Ta-Ta', null)]), null)

console.log('Los números como se dicen')
igual('pesos', conEspacios([textoPesos(4210), textoPesos(380.4), textoPesos(1234567), textoPesos(0)]),
  ['$ 4.210', '$ 380', '$ 1.234.567', '$ 0'])
igual('porcentaje', conEspacios([textoPorcentaje(-8.28), textoPorcentaje(4.43), textoPorcentaje(-0.44), textoPorcentaje(0.01),
  textoPorcentaje(0)]), ['−8 %', '+4 %', '−0,4 %', '0 %', '0 %'])
igual('el «$» y el número no se cortan en dos renglones (ni el número y el «%»)',
  [textoPesos(4210).charCodeAt(1), textoPorcentaje(-8.28).charCodeAt(2)], [0xa0, 0xa0])
igual('la cantidad que se escribe', ['2', '1,5', ' 0.25 ', '3.', '.5', '0', '-1', '1001', 'dos', ''].map(leerCantidad),
  [2, 1.5, 0.25, 3, 0.5, null, null, null, null, null])
igual('la cantidad que se muestra', [textoCantidad(2), textoCantidad(1.5), textoCantidad(0.25)], ['2', '1,5', '0,25'])

console.log('Los textos, en los tres idiomas')
const claves = (idioma: string) => Object.keys(buscar(leer(idioma), 'precios.relacionados.conviene') as Nodo).sort()
igual('en tiene los mismos que es', claves('en'), claves('es'))
igual('pt tiene los mismos que es', claves('pt'), claves('es'))
const deLaPantalla = ['titulo', 'firma', 'comoSeCalcula', 'ranking', 'faltan_one', 'faltan_other', 'faltanAyuda_one',
  'faltanAyuda_other', 'cantidad', 'cantidadVer', 'cantidadDe', 'cantidadAyuda', 'cantidadInvalida', 'errorCantidad']
igual('están los de la pantalla', deLaPantalla.filter((k) => !claves('es').includes(k)), [])

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\ncanasta: todo bien')
