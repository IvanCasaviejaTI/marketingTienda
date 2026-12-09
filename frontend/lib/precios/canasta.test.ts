/**
 * Pruebas de lib/precios/canasta.ts: «¿Dónde conviene comprar esta lista?»
 * (Ivan, 08/12/2026 y 09/12/2026). Con un surtido de seis productos en
 * Tienda Inglesa y cinco cadenas, y lo que dice Valentina con los textos de
 * verdad (es.json). Después: el panel solo en «Mi surtido», lo que falta con
 * su nombre, lo que está en dólares, el envase distinto (por kilo o por
 * litro) y la zona.
 *
 *     npm run test:precios
 */
import * as fs from 'fs'
import * as path from 'path'
import {
  avisosDelLugar, cantidadDe, CUANTOS_PESAN, dondeConviene, esMiSurtido, explicar, itemsEnLaZona, leerCantidad, listaCorta,
  lugaresDelSurtido, porMedidaDelPar, porMedidaDeOpcion, sinSumar, textoCantidad, textoKm, textoPesos, textoPorcentaje, textoPorMedida,
  TIENDA_INGLESA, zonaGuardada, type ItemDelSurtido, type RelacionDelSurtido, type SurtidoEnLaZona, type Traducir,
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
  // El Dorado tiene la carne en dólares: no se mezcla ni falta. $ 3.380 de lo demás.
  item(1, 'ElDorado', 200), item(2, 'ElDorado', 15, { moneda: 'USD' }), item(3, 'ElDorado', 60), item(4, 'ElDorado', 50),
  item(5, 'ElDorado', 100), item(6, 'ElDorado', 2300),
  // Uno sin producto de Tienda y uno de otra relación: no cuentan.
  { relacion_id: null, tienda: 'Ta-Ta', precio_actual: 1, moneda: 'UYU' },
  item(99, 'Ta-Ta', 1),
]

const sin = (lista: ItemDelSurtido[], relacion: number, tienda: string) =>
  lista.filter((it) => !(it.relacion_id === relacion && it.tienda === tienda))
const nombres = (ps: { nombre: string }[]) => ps.map((p) => p.nombre)

console.log('El panel, solo en «Mi surtido»')
igual('sin importar mayúsculas, tildes ni espacios de más', ['Mi surtido', 'MI SURTIDO', '  mi   súrtido ',
  'Mi Surtido', 'Mí surtido'].map(esMiSurtido), [true, true, true, true, true])
igual('las demás listas, no', ['Relacionada grande', 'Mi surtido 2', 'Surtido', 'mi-surtido', '', null, undefined]
  .map(esMiSurtido), [false, false, false, false, false, false, false])

console.log('Cuánto sale el surtido en cada lugar')
const lugares = lugaresDelSurtido(surtido, productos)
igual('primero los completos, del más barato al más caro; después los incompletos',
  lugares.map((l) => [l.tienda, l.total, l.faltantes.length, l.enDolares.length]), [
    ['Ta-Ta', 4210, 0, 0], [TIENDA_INGLESA, 4590, 0, 0], ['Geant', 4737, 0, 0], ['Disco', 1937, 1, 0], ['Devoto', 1947, 1, 0],
    ['ElDorado', 3380, 0, 1],
  ])
igual('la sucursal de referencia de cada cadena sale de sus productos', lugares.map((l) => l.sucursal), [
  'Montevideo', null, 'Géant Parque Roosevelt', 'Disco Fresh Market Scoseria', 'Devoto Fresh Market Malvín', 'Montevideo',
])
igual('sin zona, ninguno dice a cuántos km', lugares.map((l) => l.km), [null, null, null, null, null, null])
igual('Disco, Devoto y Géant van por separado', lugares.filter((l) => ['Disco', 'Devoto', 'Geant'].includes(l.tienda)).length, 3)
igual('de dos productos de la misma cadena, el más barato', lugares[0].precios[3], 70)
igual('en Tienda Inglesa, la oferta', lugares[1].precios[5], 150)
igual('lo que falta, con su nombre: a Disco la yerba, a Devoto también (no tiene precio)',
  [nombres(lugares[3].faltantes), nombres(lugares[4].faltantes)], [['Yerba'], ['Yerba']])
igual('en dólares no se suma, pero no falta: va aparte', [lugares[5].precios[2], nombres(lugares[5].enDolares),
  lugares[5].faltantes, sinSumar(lugares[5])], [undefined, ['Carne vacuna'], [], 1])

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
igual('todos con uno de menos (El Dorado, la carne en dólares): gana el más barato', v6.lugares.map((l) => [l.tienda, sinSumar(l)]), [
  ['Ta-Ta', 1], ['Disco', 1], ['Devoto', 1], [TIENDA_INGLESA, 1], ['Geant', 1], ['ElDorado', 1],
])
igual('aclara qué le falta, con su nombre', conEspacios(explicar(v6, etiqueta, t)), [
  'Ningún lugar tiene todo el surtido. Hoy conviene Ta-Ta (Montevideo): le falta Yerba y lo que tiene sale $ 1.810.',
  'En los 5 productos que tienen los dos, Ta-Ta sale $ 380 menos que Tienda Inglesa (−17 %).',
  'Lo que más pesa: Pechuga de pollo ($ 150 menos), Carne vacuna ($ 120 menos), Aceite de girasol ($ 80 menos).',
])
const masFaltas = dondeConviene(sinYerbaEnTi, sin(sinYerbas, 1, 'Ta-Ta'))!
igual('a Ta-Ta le faltan dos: gana Disco aunque Ta-Ta sume menos', [masFaltas.ganador.tienda,
  masFaltas.lugares[masFaltas.lugares.length - 1].tienda], ['Disco', 'Ta-Ta'])
const tresFaltas = dondeConviene(surtido.map((r) => (r.id <= 4 ? { ...r, ti_precio: null } : r)),
  [item(5, 'Ta-Ta', 100), item(6, 'Ta-Ta', 2000)])!
igual('si le faltan varios, nombra los primeros dos y cuántos más', conEspacios(explicar(tresFaltas, etiqueta, t)).slice(0, 1), [
  'Ningún lugar tiene todo el surtido. Hoy conviene Ta-Ta (Montevideo): le faltan Pechuga de pollo, Carne vacuna y 2 más y lo que tiene sale $ 2.200.',
])

console.log('Lo que falta, con su nombre, abajo de cada lugar')
const suprema = rel(7, 'Suprema de Pollo GRANJA TRES ARROYOS (kg)', 1.2, 450)
const conSuprema = [...surtido, suprema]
const deDisco = lugaresDelSurtido(conSuprema, productos).find((l) => l.tienda === 'Disco')!
igual('le faltan dos: los dos, por su nombre; la lista entera, al pasar el mouse', avisosDelLugar(deDisco, t), [{
  cual: 'faltan',
  texto: 'le faltan: Yerba y Suprema de Pollo GRANJA TRES ARROYOS (kg)',
  ayuda: 'El total es de lo que tiene. Le faltan 2: Yerba, Suprema de Pollo GRANJA TRES ARROYOS (kg) (no están en esa cadena o no tienen precio en su sucursal).',
}])
const deTaTa = lugaresDelSurtido(conSuprema, productos).find((l) => l.tienda === 'Ta-Ta')!
igual('le falta uno: «le falta: Suprema de Pollo GRANJA TRES ARROYOS (kg)»', avisosDelLugar(deTaTa, t).map((a) => a.texto),
  ['le falta: Suprema de Pollo GRANJA TRES ARROYOS (kg)'])
const deDorado = lugaresDelSurtido(conSuprema, productos).find((l) => l.tienda === 'ElDorado')!
igual('lo que está en dólares va aparte, no como faltante', avisosDelLugar(deDorado, t), [
  { cual: 'faltan', texto: 'le falta: Suprema de Pollo GRANJA TRES ARROYOS (kg)',
    ayuda: 'El total es de lo que tiene. Le falta: Suprema de Pollo GRANJA TRES ARROYOS (kg) (no está en esa cadena o no tiene precio en su sucursal).' },
  { cual: 'dolares', texto: '1 en dólares, no se suma', ayuda: 'Tiene el precio en dólares y no se suma, para no mezclar: Carne vacuna.' },
])
const cinco = ['A', 'B', 'C', 'D', 'E'].map((nombre, i) => ({ relacion_id: i, nombre }))
igual('la lista corta: uno, dos, o los primeros dos y cuántos más', [listaCorta(cinco.slice(0, 1), t),
  listaCorta(cinco.slice(0, 2), t), listaCorta(cinco, t)], ['A', 'A y B', 'A, B y 3 más'])
igual('al que no le falta nada, nada', avisosDelLugar(lugares[0], t), [])

console.log('Lo que está en dólares, en lo que dice Valentina')
// A Tienda le falta la yerba; El Dorado tiene todo, pero la carne en dólares.
const soloDorado = dondeConviene([rel(1, 'Carne vacuna', 1, 720), rel(2, 'Arroz', 2, 90), rel(3, 'Yerba', 1, null)],
  [item(1, 'ElDorado', 15, { moneda: 'USD' }), item(2, 'ElDorado', 60), item(3, 'ElDorado', 200)])!
igual('gana El Dorado: no le falta nada, pero la carne está en dólares', conEspacios(explicar(soloDorado, etiqueta, t)), [
  'Ningún lugar tiene todo el surtido en pesos. Hoy conviene El Dorado (Montevideo): lo que tiene en pesos sale $ 320.',
  'Carne vacuna está en dólares y no se suma.',
  'En el producto que tienen los dos, El Dorado sale $ 60 menos que Tienda Inglesa (−33 %).',
  'Lo que más pesa: Arroz ($ 60 menos).',
])

console.log('Por kilo o por litro, si el envase es otro')
const fresco = [rel(1, 'Suprema de Pollo GRANJA TRES ARROYOS (kg)', 1.2, 450), rel(2, 'Arroz MEDIO GRANO 1 kg', 2, 40)]
const deFresco: ItemDelSurtido[] = [
  item(1, 'Ta-Ta', 440.91, { nombre: 'Suprema De Pollo En Bandeja 690 g' }),
  item(2, 'Ta-Ta', 38, { nombre: 'Arroz Patna Vida 1 Kg' }), item(2, 'Ta-Ta', 70, { nombre: 'Arroz Patna Vida 2 Kg' }),
  item(1, 'ElDorado', 589, { nombre: 'Suprema De Pollo Kg' }), item(2, 'ElDorado', 34.9, { nombre: 'Arroz Vida 1kg' }),
]
const porKilo = lugaresDelSurtido(fresco, deFresco)
const tata = porKilo.find((l) => l.tienda === 'Ta-Ta')!
igual('la bandeja de 690 g: 1,2 kg × $ 639 = $ 767 (no 1,2 × $ 440,91); el arroz de 2 kg, a $ 35 el kilo',
  [Math.round(tata.precios[1] * 100) / 100, Math.round(1.2 * tata.precios[1]), tata.precios[2], tata.total], [639, 767, 35, 836.8])
igual('lo dice «por kilo: $ 639» (y el arroz de 2 kg, «por kilo: $ 35»)', [tata.porMedida[1].nombre,
  conEspacios([textoPorMedida(tata.porMedida[1], t), textoPorMedida(tata.porMedida[2], t)])],
  ['Suprema De Pollo En Bandeja 690 g', ['por kilo: $ 639', 'por kilo: $ 35']])
const dorado = porKilo.find((l) => l.tienda === 'ElDorado')!
igual('el kilo de El Dorado contra el kilo de Tienda: igual que antes, sin «por kilo»', [dorado.total, dorado.porMedida], [776.6, {}])
igual('el orden, con el por kilo', porKilo.map((l) => [l.tienda, l.total]), [[TIENDA_INGLESA, 620], ['ElDorado', 776.6], ['Ta-Ta', 836.8]])
igual('sin el nombre (no se lee el tamaño), como antes: cantidad × precio',
  lugaresDelSurtido(fresco, [item(1, 'Ta-Ta', 440.91)]).find((l) => l.tienda === 'Ta-Ta')!.precios[1], 440.91)
const enLaTarjeta = porMedidaDelPar('Leche CONAPROLE Ultrapasteurizada Descremada Sachet 1 L', 'Leche Conaprole 6 x 1 L', 'Disco', 270, 'UYU')
igual('en la tarjeta: la leche de 6 x 1 L, «por litro: $ 45»', conEspacios([textoPorMedida(enLaTarjeta!, t)]), ['por litro: $ 45'])
igual('en la tarjeta, nada si es el mismo tamaño, no se lee o está en dólares', [
  porMedidaDelPar('Arroz 1 kg', 'Arroz Vida 1kg', 'ElDorado', 35, 'UYU'),
  porMedidaDelPar('Pechuga', 'Suprema De Pollo En Bandeja 690 g', 'Ta-Ta', 440, 'UYU'),
  porMedidaDelPar('Arroz 1 kg', 'Arroz 2 kg', 'Disco', 3, 'USD'),
], [null, null, null])

console.log('La zona: Disco, Devoto y Géant en su sucursal cercana')
type ItemConId = ItemDelSurtido & { id: number }
const deLaLista: ItemConId[] = [
  { ...item(1, 'Disco', 33, { nombre: 'Leche 1 L' }), id: 1 }, { ...item(2, 'Disco', 42, { nombre: 'Arroz 1 kg' }), id: 2 },
  { ...item(1, 'Devoto', 34, { nombre: 'Leche 1 L' }), id: 3 }, { ...item(2, 'Devoto', 41, { nombre: 'Arroz 1 kg' }), id: 4 },
  { ...item(1, 'Ta-Ta', 45.5, { nombre: 'Leche 1 L' }), id: 5 }, { ...item(2, 'Ta-Ta', 38, { nombre: 'Arroz 1 Kg' }), id: 6 },
]
const leche = [rel(1, 'Leche 1 L', 2, 45), rel(2, 'Arroz 1 kg', 1, 40)]
const centro: SurtidoEnLaZona = {
  zona: 'centro',
  cadenas: [
    { tienda: 'Disco', sucursal_id: '117', sucursal_nombre: 'Disco Calle Maldonado', km: 0.52,
      items: [{ item_id: 1, precio: 30 }, { item_id: 2, precio: 35 }] },
    // En Express Canelones no hay arroz.
    { tienda: 'Devoto', sucursal_id: '3121', sucursal_nombre: 'Express Canelones', km: 0.38,
      items: [{ item_id: 3, precio: 31 }, { item_id: 4, precio: null }] },
  ],
}
const enCentro = itemsEnLaZona(deLaLista, centro)
igual('los de GDU pasan a su sucursal cercana; Ta-Ta queda como está', enCentro.map((it) => [it.tienda, it.precio_actual,
  it.sucursal_nombre, it.km ?? null]), [
  ['Disco', 30, 'Disco Calle Maldonado', 0.52], ['Disco', 35, 'Disco Calle Maldonado', 0.52],
  ['Devoto', 31, 'Express Canelones', 0.38], ['Devoto', null, 'Express Canelones', 0.38],
  ['Ta-Ta', 45.5, 'Montevideo', null], ['Ta-Ta', 38, 'Montevideo', null],
])
const vCentro = dondeConviene(leche, enCentro)!
igual('el orden con las sucursales del Centro, con sus km', vCentro.lugares.map((l) => [l.tienda, l.sucursal, l.km, l.total,
  nombres(l.faltantes)]), [
  ['Disco', 'Disco Calle Maldonado', 0.52, 95, []], ['Ta-Ta', 'Montevideo', null, 129, []], [TIENDA_INGLESA, null, null, 130, []],
  ['Devoto', 'Express Canelones', 0.38, 62, ['Arroz 1 kg']],
])
igual('Valentina dice la zona y a cuántos km está la sucursal', conEspacios(explicar(vCentro, etiqueta, t, 'centro')), [
  'En el Centro, hoy conviene Disco (Disco Calle Maldonado, a 0,5 km): el surtido sale $ 95, $ 35 menos que en Tienda Inglesa (−27 %).',
  'Lo que más pesa: Leche 1 L ($ 30 menos), Arroz 1 kg ($ 5 menos).',
])
const vCarrasco = dondeConviene(leche, itemsEnLaZona(deLaLista, { zona: 'carrasco', cadenas: [] }))!
igual('en Carrasco, también lo dice (aunque gane una sin zona)', conEspacios(explicar(vCarrasco, etiqueta, t, 'carrasco')).slice(0, 1), [
  'En Carrasco, hoy conviene Disco (Disco Fresh Market Scoseria): el surtido sale $ 108, $ 22 menos que en Tienda Inglesa (−17 %).',
])
igual('con «Las de la lista», como antes', conEspacios(explicar(vCarrasco, etiqueta, t, 'lista')).slice(0, 1), [
  'Hoy conviene Disco (Disco Fresh Market Scoseria): el surtido sale $ 108, $ 22 menos que en Tienda Inglesa (−17 %).',
])
igual('la zona guardada de cada lista: si no hay o no sirve, «Las de la lista»', ['centro', 'carrasco', 'lista', null, 'pocitos']
  .map(zonaGuardada), ['centro', 'carrasco', 'lista', 'lista', 'lista'])
igual('los km, con un decimal (sin decimales desde 10)', [textoKm(0.52), textoKm(0.04), textoKm(3.92), textoKm(15.97)],
  ['0,5', '0,0', '3,9', '16'])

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

console.log('«Buscar parecido»: lo que sale el kilo o el litro de cada opción')
const deLaOpcion = (nombre: string, tienda: string, precio: number | null, ti = SUPREMA_TI, moneda = 'UYU') => {
  const m = porMedidaDeOpcion(ti, nombre, tienda, precio, moneda)
  return m ? conEspacios([textoPorMedida(m, t)])[0] : null
}
const SUPREMA_TI = 'Suprema de Pollo GRANJA TRES ARROYOS (kg)'
igual('la bandeja de 690 g, la de 500 g y la de por kilo (aunque sea igual que la de Tienda)', [
  deLaOpcion('Suprema De Pollo En Bandeja 690 g', 'Ta-Ta', 440.91), deLaOpcion('Suprema de pollo congelada 500 g', 'Disco', 379),
  deLaOpcion('Suprema De Pollo Kg', 'ElDorado', 589),
], ['por kilo: $ 639', 'por kilo: $ 758', 'por kilo: $ 589'])
igual('sin tamaño, sin precio o en dólares, nada', [deLaOpcion('Suprema', 'Disco', 659),
  deLaOpcion('Suprema De Pollo Congeladas 1 Kg', 'Ta-Ta', null), deLaOpcion('Suprema 1 kg', 'Disco', 20, SUPREMA_TI, 'USD')],
  [null, null, null])
igual('si el de Tienda no dice su tamaño, el de la opción solo', deLaOpcion('Leche Descremada 6 x 1 L', 'Disco', 270, 'Leche'),
  'por litro: $ 45')

console.log('Los textos, en los tres idiomas')
/** Todas las claves de un nodo, con las de adentro («zonas.centro.en»). */
const todas = (nodo: Nodo, antes = ''): string[] => Object.entries(nodo).flatMap(([k, v]) =>
  typeof v === 'object' ? todas(v, `${antes}${k}.`) : [`${antes}${k}`]).sort()
const claves = (idioma: string) => todas(buscar(leer(idioma), 'precios.relacionados.conviene') as Nodo)
igual('en tiene los mismos que es', claves('en'), claves('es'))
igual('pt tiene los mismos que es', claves('pt'), claves('es'))
const deLaPantalla = ['titulo', 'firma', 'comoSeCalcula', 'ranking', 'faltan_one', 'faltan_other', 'faltanAyuda_one',
  'faltanAyuda_other', 'dolares_one', 'dolares_other', 'dolaresAyuda_one', 'dolaresAyuda_other', 'detalle',
  'detalleFaltan_one', 'detalleFaltan_other', 'detalleDolares_one', 'detalleDolares_other', 'detallePorMedida',
  'porMedida.kg', 'porMedida.l', 'porMedida.un', 'porMedidaAyuda', 'zona', 'zonaAyuda', 'zonas.centro.nombre',
  'zonas.carrasco.nombre', 'zonas.lista.nombre', 'aKm', 'buscandoZona', 'errorZona', 'reintentar', 'sinComparar',
  'cantidad', 'cantidadVer', 'cantidadDe', 'cantidadAyuda', 'cantidadInvalida', 'errorCantidad']
igual('están los de la pantalla', deLaPantalla.filter((k) => !claves('es').includes(k)), [])
// Con una zona, la primera frase va después de «En el Centro, » con minúscula: tiene que empezar por una palabra.
const primeras = ['hoy', 'empate', 'hoyUnico', 'hoySolo', 'ninguno_one', 'ninguno_other', 'ningunoEnPesos']
igual('las primeras frases empiezan por una palabra (no por un nombre)', ['es', 'en', 'pt'].flatMap((idioma) =>
  primeras.filter((k) => /^\{\{/.test(String(buscar(leer(idioma), `precios.relacionados.conviene.${k}`))))), [])
const filtrar = (idioma: string) => ['filtrar', 'filtrarActivos', 'filtrarAyuda'].map((k) =>
  typeof buscar(leer(idioma), `precios.relacionados.${k}`))
const deParecido = (idioma: string) => todas(buscar(leer(idioma), 'precios.relacionados.parecido') as Nodo)
igual('«Buscar parecido», con los mismos textos en los tres', [deParecido('en'), deParecido('pt')], [deParecido('es'), deParecido('es')])
igual('«Buscar parecido», con los de la pantalla', ['boton', 'botonCorto', 'ayudaBoton', 'titulo', 'ayuda', 'buscadoCon', 'buscando',
  'ninguno', 'error', 'reintentar', 'elegir', 'sinPrecio', 'verEnLaCadena', 'guardado', 'errorGuardar']
  .filter((k) => !deParecido('es').includes(k)), [])
igual('«Filtrar», en los tres', [filtrar('es'), filtrar('en'), filtrar('pt')], [1, 2, 3].map(() => ['string', 'string', 'string']))

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\ncanasta: todo bien')
