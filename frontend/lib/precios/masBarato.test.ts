/**
 * Pruebas de lib/precios/masBarato.ts: «Más barato» compara lo mismo que se
 * buscó y «Todas (N)» cuenta las filas que se ven (H-168, 17/12/2026).
 *
 *     npm run test:precios
 */
import { agruparEnFilas, etiquetaDelTamano, masBarato, type FilaDePrecio } from './masBarato'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

function fila(tienda: string, nombre: string | null, precio: number | null, extra: Partial<FilaDePrecio> = {}): FilaDePrecio {
  return { tienda, nombre, precio, moneda: 'UYU', relevancia: 1, ...extra }
}
const nombre = (r: FilaDePrecio | undefined) => r?.nombre ?? null

// La búsqueda de Sofía y Martina (17/12): el de 500 g a $25 ganaba.
const ARROZ = [
  fila('Devoto', 'Arroz Blanco SAMAN 500 g', 25, { relevancia: 3 }),
  fila('Ta-Ta', 'Arroz Blanco SAMAN 1 kg', 52, { relevancia: 5 }),
  fila('Disco', 'Arroz SAMAN Blanco 1kg', 49, { relevancia: 5 }),
  fila('Geant', 'Arroz Integral SAMAN 2 kg', 40, { relevancia: 2 }),
]

console.log('Más barato')
igual('«arroz saman 1kg»: gana el de 1 kg, no el de 500 g', nombre(masBarato(ARROZ, 'arroz saman 1kg')), 'Arroz SAMAN Blanco 1kg')
igual('sin tamaño en la búsqueda compiten todas', nombre(masBarato(ARROZ, 'arroz saman')), 'Arroz Blanco SAMAN 500 g')
igual('«arroz kg» es cómo se vende, no un tamaño: compiten todas', nombre(masBarato(ARROZ, 'arroz kg')), 'Arroz Blanco SAMAN 500 g')
igual('ninguna del tamaño buscado: no dice nada', masBarato(ARROZ, 'arroz saman 5 kg'), undefined)
igual('sin resultados: no dice nada', masBarato([], 'arroz'), undefined)
igual('sin precio no compite', nombre(masBarato([fila('Devoto', 'Arroz 1 kg', null), fila('Ta-Ta', 'Arroz 1 kg', 60)], 'arroz 1 kg')), 'Arroz 1 kg')

igual('«1,5 kg» buscado encuentra «1500 g» y «1.5kg»',
  nombre(masBarato([fila('A', 'Azúcar 1500 g', 90), fila('B', 'Azúcar BELLA UNION 1.5kg', 85), fila('C', 'Azúcar 1 kg', 50)], 'azucar 1,5 kg')),
  'Azúcar BELLA UNION 1.5kg')
igual('«1.5kg» buscado, igual',
  nombre(masBarato([fila('A', 'Azúcar 1500 g', 80), fila('C', 'Azúcar 1 kg', 50)], 'azucar 1.5kg')),
  'Azúcar 1500 g')
igual('«6 x 500 ml» son 3 L: el de 3 L compite, el de 500 ml no',
  nombre(masBarato([fila('A', 'Agua SALUS 500 ml', 30), fila('B', 'Agua SALUS 3 L', 95), fila('C', 'Agua SALUS pack 6 x 500 ml', 120)], 'agua salus 6 x 500 ml')),
  'Agua SALUS 3 L')
igual('litros buscados no comparan contra kilos',
  masBarato([fila('A', 'Detergente 1 kg', 30)], 'detergente 1 l'), undefined)

const MONEDAS = [
  fila('Electrohogar', 'TV 50 pulgadas', 539, { moneda: 'USD', relevancia: 2 }),
  fila('AMV', 'TV 50 pulgadas', 21000, { moneda: 'UYU', relevancia: 5 }),
  fila('Sodimac', 'TV 50 pulgadas', 19990, { moneda: 'UYU', relevancia: 4 }),
]
igual('monedas mezcladas no se mezclan (la de la fila más relevante)', masBarato(MONEDAS, 'tv 50')?.tienda, 'Sodimac')

// La pantalla le pasa lo que se ve: con el filtro de cadena, la de afuera no gana.
const soloTaTa = ARROZ.filter((r) => r.tienda === 'Ta-Ta')
igual('con filtro de cadena, la filtrada no gana', masBarato(soloTaTa, 'arroz saman 1kg')?.tienda, 'Ta-Ta')

console.log('El tamaño en el renglón')
igual('«arroz saman 1kg» → «1 kg»', etiquetaDelTamano('arroz saman 1kg'), '1 kg')
igual('«1,5 kg» → «1,5 kg»', etiquetaDelTamano('azucar 1,5 kg'), '1,5 kg')
igual('«1500 g» → «1,5 kg»', etiquetaDelTamano('azucar 1500 g'), '1,5 kg')
igual('«500 g» → «500 g»', etiquetaDelTamano('arroz 500 g'), '500 g')
igual('«6 x 500 ml» → «3 L»', etiquetaDelTamano('agua salus 6 x 500 ml'), '3 L')
igual('«750 ml» → «750 ml»', etiquetaDelTamano('vino 750 ml'), '750 ml')
igual('sin tamaño: nada', etiquetaDelTamano('arroz saman'), null)
igual('«arroz kg» no es un tamaño: nada', etiquetaDelTamano('arroz kg'), null)

console.log('Filas de la lista')
const sucursales = Array.from({ length: 20 }, (_, i) =>
  fila('Devoto', 'Arroz kansushi SAMAN 1kg', 89, { relevancia: i }))
igual('20 sucursales al mismo precio son 1 fila', agruparEnFilas(sucursales).length, 1)
igual('la fila guarda las 20', agruparEnFilas(sucursales)[0]._sucursales.length, 20)
igual('otro precio es otra fila', agruparEnFilas([...sucursales, fila('Devoto', 'Arroz kansushi SAMAN 1kg', 95)]).length, 2)
igual('otra moneda es otra fila', agruparEnFilas([fila('A', 'X', 10), fila('A', 'X', 10, { moneda: 'USD' })]).length, 2)
igual('las sin precio no se juntan', agruparEnFilas([fila('A', 'X', null), fila('A', 'X', null)]).length, 2)
igual('sin nombre no se juntan', agruparEnFilas([fila('A', null, 10), fila('A', null, 10)]).length, 2)

if (fallos) {
  console.log(`\n${fallos} falla(s)`)
  process.exit(1)
}
console.log('\ntodo ok')
