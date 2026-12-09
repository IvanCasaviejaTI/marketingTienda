/**
 * Pruebas de lib/precios/tamano.ts: el tamaño que dice el nombre de un
 * producto, para comparar por kilo o por litro cuando el envase es otro
 * (Ivan, 09/12/2026). Los nombres son los de verdad de «Mi surtido» y de las
 * cadenas (09/12/2026).
 *
 *     npm run test:precios
 */
import { cambiaLaCuenta, equivalencia, leerTamano, precioPorMedida, type Tamano } from './tamano'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}
const dos = (n: number) => Math.round(n * 100) / 100

const SUPREMA_TI = 'Suprema de Pollo GRANJA TRES ARROYOS (kg)'
const POR_KILO: Tamano = { g: 1000, porKilo: true }

console.log('Lo que se lee del nombre')
igual('gramos, kilos, litros y centímetros cúbicos, pegados o no', [
  leerTamano('Pan integral PRECIO LÍDER 580g', 'Disco'),
  leerTamano('Arroz Vida 1kg', 'ElDorado'),
  leerTamano('Leche Conaprole Descremada 1Lt .', 'ElDorado'),
  leerTamano('Aceite Uruguay Girasol 900Cc', 'ElDorado'),
  leerTamano('Yogur Bebible Light de Durazno BIOTOP 1.2 L', 'Tienda Inglesa'),
  leerTamano('Pulpón De Vacío Envasado Al Vacío 1,29 Kg', 'Ta-Ta'),
], [{ g: 580 }, { g: 1000 }, { ml: 1000 }, { ml: 900 }, { ml: 1200 }, { g: 1290 }])
igual('las unidades: «15 un.», «15 U», «15Un»', [
  leerTamano('Huevos Colorados DOÑA CLARA (15 un.)', 'Tienda Inglesa'),
  leerTamano('Huevos Colorados TaTa 15 U', 'Ta-Ta'),
  leerTamano('Huevos Eureka Rojos 15Un Oferta.', 'ElDorado'),
], [{ un: 15 }, { un: 15 }, { un: 15 }])
igual('los packs: «x 12», «Pack X6», «6 x 500 ml», «pack de 6 … 354 ml»', [
  leerTamano('Huevos colorados x 12', 'Disco'),
  leerTamano('Galleta Bridge Oblea Pack X6', 'Ta-Ta'),
  leerTamano('Agua sin gas 6 x 500 ml', 'Disco'),
  leerTamano('Cerveza Patricia pack de 6 latas 354 ml', 'Ta-Ta'),
], [{ un: 12 }, { un: 6 }, { ml: 3000, un: 6 }, { ml: 2124, un: 6 }])
igual('«x 1 kg» es la medida, no un pack de 1', leerTamano('Calabaza orgánica x 1 kg', 'Disco'), { g: 1000 })
igual('con tres decimales en gramos o mililitros son miles', [
  leerTamano('Agua Nativa Sin Gas 1.650Cc', 'ElDorado'),
  leerTamano('Vino Tinto chianti FREIXENET bt. 0.750 ml', 'Disco'),
  leerTamano('Colita De Cuadril 1.260 Kg', 'Ta-Ta'),
], [{ ml: 1650 }, { ml: 750 }, { g: 1260 }])
igual('sin tamaño en el nombre, nada', leerTamano('Pechuga de pollo', 'Disco'), {})

console.log('Lo que se vende por kilo')
igual('en Tienda: «(kg)», «x kg», «por kg» y «Kg» sin número', [
  leerTamano(SUPREMA_TI, 'Tienda Inglesa'),
  leerTamano('Zapallo Cabutia x kg', 'Tienda Inglesa'),
  leerTamano('Nalga por kg', 'Tienda Inglesa'),
  leerTamano('Queso Magro Kg', 'Tienda Inglesa'),
], [POR_KILO, POR_KILO, POR_KILO, POR_KILO])
igual('El Dorado: «Kg 0877» y «Kg (3430)» son códigos, no pesos', [
  leerTamano('Zapallo Kabutia Kg 0877', 'ElDorado'),
  leerTamano('Banana Boliviana Kg (3430)', 'ElDorado'),
], [POR_KILO, POR_KILO])
igual('«aprox»: GDU cobra por kilo («Suprema 1 kg aprox» es 1 kg)', [
  leerTamano('Suprema 1 kg aprox', 'Disco'),
  leerTamano('Banana Brasil apro x 150 g', 'Disco'),
  leerTamano('Queso Magro CLALDY Chico sin Sal x 700 g aprox.', 'Devoto'),
], [POR_KILO, POR_KILO, POR_KILO])
igual('Ta-Ta: la pieza de 1 kg o más, contra uno de Tienda por kilo, es el precio del kilo', [
  leerTamano('Lomo De Cerdo 1.4 Kg', 'Ta-Ta', true),
  leerTamano('Suprema De Pollo En Bandeja 690 g', 'Ta-Ta', true),
  leerTamano('Lomo De Cerdo 1.4 Kg', 'Ta-Ta', false),
], [POR_KILO, { g: 690 }, { g: 1400 }])

console.log('Cuánto de la cadena hace uno de Tienda')
const bandeja = equivalencia(SUPREMA_TI, 'Suprema De Pollo En Bandeja 690 g', 'Ta-Ta')!
igual('la bandeja de 690 g contra el kilo de Tienda: $ 639 el kilo', [bandeja.dimension, dos(bandeja.factor),
  dos(precioPorMedida(440.91, bandeja)), dos(1.2 * 440.91 * bandeja.factor)], ['g', 1.45, 639, 766.8])
const arroz = equivalencia('Arroz MEDIO GRANO 1 kg', 'Arroz Patna Vida 2 Kg', 'Ta-Ta')!
igual('arroz de 1 kg contra el de 2 kg: medio paquete', [arroz.factor, dos(precioPorMedida(76, arroz))], [0.5, 38])
const leche = equivalencia('Leche CONAPROLE Ultrapasteurizada Descremada Sachet 1 L', 'Leche Conaprole 6 x 1 L', 'Disco')!
igual('leche de 1 L contra 6 x 1 L: un sexto', [leche.dimension, dos(leche.factor)], ['ml', 0.17])
igual('un nombre sin tamaño queda como antes', equivalencia('Pechuga de pollo', 'Suprema De Pollo En Bandeja 690 g', 'Ta-Ta'), null)
igual('peso contra volumen tampoco se compara', equivalencia('Yogur Bebible Light de Durazno BIOTOP 1.2 L',
  'Yogur VITAL + Biotransit Ananá y Durazno Light 1.2 kg', 'Disco'), null)
igual('por kilo contra por kilo es lo mismo', cambiaLaCuenta(equivalencia(SUPREMA_TI, 'Suprema De Pollo Kg', 'ElDorado')), false)
igual('pan de 600 g contra el de 580 g cambia (un poco)', cambiaLaCuenta(equivalencia('Pan Integral MAGNO Molde 600 g',
  'Pan integral PRECIO LÍDER 580g', 'Disco')), true)
igual('12 unidades contra 6', equivalencia('Huevos colorados x 12', 'Huevos x 6', 'Disco')!.factor, 2)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\ntamano: todo bien')
