/**
 * Con qué imagen de antes se compara la de ahora (lib/calendario/comparar.ts).
 *
 *     npm run test:calendario
 */
import { conQueComparar, imagenParaComparar, mismaMedida, type EnvioConImagenes, type ImagenConMedida } from './comparar'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const ronda1 = [{ id: 'a1', orden: 0 }, { id: 'a2', orden: 1 }]

console.log('Comparar con la ronda anterior (la del mismo lugar)')
igual('la del mismo lugar', imagenParaComparar(ronda1, 1, null), { id: 'a2', numero: 2, sinPareja: false })
igual('la ronda 2 trae una imagen 3 y la 1 tenía dos: la primera, avisando',
  imagenParaComparar(ronda1, 2, null), { id: 'a1', numero: 1, sinPareja: true })
igual('la que eligió la persona en la tira de «Antes»', imagenParaComparar(ronda1, 0, 'a2'),
  { id: 'a2', numero: 2, sinPareja: false })
igual('elegida sin pareja: ya no avisa', imagenParaComparar(ronda1, 2, 'a2'), { id: 'a2', numero: 2, sinPareja: false })
igual('una elegida que no es de esa ronda no cuenta', imagenParaComparar(ronda1, 0, 'zz'),
  { id: 'a1', numero: 1, sinPareja: false })
igual('la ronda anterior sin imágenes (vino con un link)', imagenParaComparar([], 0, null),
  { id: null, numero: null, sinPareja: false })
igual('el número es el de su miniatura, no el orden guardado',
  imagenParaComparar([{ id: 'b1', orden: 3 }, { id: 'b2', orden: 7 }], 7, null), { id: 'b2', numero: 2, sinPareja: false })

// La tarjeta de Ivan (26/11/2026): «Publicis nos entrega un key visual y a
// partir de ese key visual sigue entregando más cosas… Yo pido header,
// dobles, triples… los triples y los dobles son solamente de las categorías,
// y de los genéricos pido un header, un search, un menú y un slider». Las
// medidas son las de la imagen guardada (achicada a 1600 px de lado mayor).
const im = (id: string, orden: number, ancho: number, alto: number): ImagenConMedida => ({ id, orden, purgada: false, ancho, alto })
const kv: EnvioConImagenes = { id: 'kv', imagenes: [im('kv-1', 0, 1600, 900)] }
const triples: EnvioConImagenes = {
  id: 'triples',
  imagenes: [im('tr-almacen', 0, 390, 240), im('tr-lacteos', 1, 390, 240), im('tr-doble', 2, 590, 240)],
}
const genericos: EnvioConImagenes = {
  id: 'genericos',
  imagenes: [im('ge-header', 0, 1600, 347), im('ge-search', 1, 1390, 207), im('ge-slider', 2, 1200, 179),
    im('ge-header-mobile', 3, 640, 260)],
}
// Del más nuevo al más viejo, como «Lo que mandaron». El anterior es el de los genéricos.
const anteriores = [genericos, triples, kv]
const ahora = [im('n-almacen', 0, 390, 240), im('n-lacteos', 1, 390, 240), im('n-doble', 2, 590, 240), im('n-cuadruple', 3, 290, 240)]
const comparar = (actual: string, elegida: { envio: string; imagen: string } | null = null) =>
  conQueComparar(actual, ahora, anteriores, 'genericos', elegida)

console.log('Con qué comparar: la anterior de la misma medida')
igual('un triple va con el triple anterior, no con el genérico que llegó después',
  comparar('n-lacteos'), { envio: 'triples', imagen: 'tr-lacteos', numero: 2, por: 'medida', sinMedidaIgual: false })
igual('con dos triples, cada uno con el suyo (el primero con el primero)',
  comparar('n-almacen'), { envio: 'triples', imagen: 'tr-almacen', numero: 1, por: 'medida', sinMedidaIgual: false })
igual('un doble (590×240) no va con el genérico mobile (640×260), aunque tengan casi la misma proporción',
  comparar('n-doble'), { envio: 'triples', imagen: 'tr-doble', numero: 3, por: 'medida', sinMedidaIgual: false })
igual('la más nueva de esa medida: si el envío de los genéricos hubiera traído un triple, ese',
  conQueComparar('n-lacteos', ahora,
    [{ id: 'genericos', imagenes: [...genericos.imagenes.slice(0, 3), im('ge-triple', 3, 390, 240)] }, triples, kv], 'genericos', null),
  { envio: 'genericos', imagen: 'ge-triple', numero: 4, por: 'medida', sinMedidaIgual: false })
igual('el segundo triple, si el envío trae uno solo de esa medida: ese',
  conQueComparar('n-lacteos', ahora, [{ id: 'uno', imagenes: [im('u-triple', 0, 390, 240)] }], null, null),
  { envio: 'uno', imagen: 'u-triple', numero: 1, por: 'medida', sinMedidaIgual: false })
igual('±2 px es la misma medida (el navegador y el servidor redondean distinto al achicar)',
  mismaMedida({ ancho: 1600, alto: 347 }, { ancho: 1600, alto: 346 }), true)
igual('3 px ya es otra medida', mismaMedida({ ancho: 390, alto: 240 }, { ancho: 390, alto: 243 }), false)
igual('sin la medida de alguna, no es la misma', mismaMedida({ ancho: 390, alto: 240 }, { ancho: null, alto: null }), false)

console.log('Con qué comparar: si ninguna mide igual, el envío anterior')
igual('un cuádruple que llega por primera vez: el envío anterior, la del mismo lugar, avisando',
  comparar('n-cuadruple'), { envio: 'genericos', imagen: 'ge-header-mobile', numero: 4, por: 'lugar', sinMedidaIgual: true })
igual('y si en ese lugar no hay nada: la primera',
  conQueComparar('n-cuadruple', ahora, [triples, kv], 'triples', null),
  { envio: 'triples', imagen: 'tr-almacen', numero: 1, por: 'primera', sinMedidaIgual: true })
igual('el anterior no tiene imágenes (vino con un link): el más nuevo que sí',
  conQueComparar('n-cuadruple', ahora, anteriores, 'solo-link', null),
  { envio: 'genericos', imagen: 'ge-header-mobile', numero: 4, por: 'lugar', sinMedidaIgual: true })
igual('sin envíos anteriores con imágenes, con nada',
  conQueComparar('n-lacteos', ahora, [], null, null), { envio: null, imagen: null, numero: null, por: null, sinMedidaIgual: false })

console.log('Con qué comparar: lo que eligió la persona')
igual('el key visual, para ver si el triple sale de él',
  comparar('n-lacteos', { envio: 'kv', imagen: 'kv-1' }), { envio: 'kv', imagen: 'kv-1', numero: 1, por: 'elegida', sinMedidaIgual: false })
igual('lo que eligió y ya no está (otro envío, otra imagen): vuelve a la de su medida',
  comparar('n-lacteos', { envio: 'kv', imagen: 'tr-lacteos' }), { envio: 'triples', imagen: 'tr-lacteos', numero: 2, por: 'medida', sinMedidaIgual: false })

console.log('Con qué comparar: tarjetas de antes')
const sinMedidas = (e: EnvioConImagenes): EnvioConImagenes => ({ id: e.id, imagenes: e.imagenes.map(({ id, orden }) => ({ id, orden, purgada: false })) })
const ahoraSinMedidas = ahora.map(({ id, orden }) => ({ id, orden, purgada: false }))
igual('un servidor de antes (sin medidas): como siempre, el envío anterior y la del mismo lugar, sin avisar',
  conQueComparar('n-lacteos', ahoraSinMedidas, anteriores.map(sinMedidas), 'genericos', null),
  { envio: 'genericos', imagen: 'ge-search', numero: 2, por: 'lugar', sinMedidaIgual: false })
igual('si de alguna de antes no se sabe la medida, no se dice que ninguna mide igual',
  conQueComparar('n-cuadruple', ahora, [genericos, triples, sinMedidas(kv)], 'genericos', null),
  { envio: 'genericos', imagen: 'ge-header-mobile', numero: 4, por: 'lugar', sinMedidaIgual: false })
const conBorrada: EnvioConImagenes = { id: 'triples', imagenes: [{ ...triples.imagenes[0], purgada: true }, ...triples.imagenes.slice(1)] }
igual('una imagen borrada (la purga de antes del 19/11) no cuenta; el número sigue siendo el de su miniatura',
  conQueComparar('n-almacen', ahora, [genericos, conBorrada], 'genericos', null),
  { envio: 'triples', imagen: 'tr-lacteos', numero: 2, por: 'medida', sinMedidaIgual: false })

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
