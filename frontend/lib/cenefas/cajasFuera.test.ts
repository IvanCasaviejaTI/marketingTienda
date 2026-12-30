/**
 * Las cajas que pasan el borde del papel, explicadas en la revisión del lote
 * (lib/cenefas/cajasFuera.ts).
 *
 *     npm run test:cenefas
 *
 * H-206 (29/12/2026): con la plantilla de ejemplo, el único aviso era «Fuera
 * del papel (1): precioOferta (derecha 11,0 cm)» en letra de 10 px, y quien
 * revisaba no sabía si se imprimía así.
 */
import { temasDeCajasFuera, type CajaFuera } from './cajasFuera'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const precio: CajaFuera = { id: 'c1', nombre: 'precioOferta', tipo: 'text', lado: 'der', cm: 11, visible: true }
const fondo: CajaFuera = { id: 'c2', nombre: 'Fondo', tipo: 'image', lado: 'izq', cm: 0.11, visible: true }

console.log('\nla caja del precio que pasa el borde (el caso de Lucía)')
const [tema] = temasDeCajasFuera([precio], [], 5)
igual('es una de las cosas para revisar, con su nombre', tema.titulo, 'La caja de «precioOferta» pasa el borde de la hoja')
igual('dice cuánto, de qué lado y que se imprime bien', tema.detalle,
  'La caja pasa 11,0 cm el borde derecho de la hoja, pero el texto queda adentro en las 5 filas del Excel: se imprime bien.')
igual('dice qué hacer: nada', tema.queHacer.startsWith('Nada: lo que se sale es la caja invisible'), true)
igual('sin el número de filas dice «todas»', temasDeCajasFuera([precio], [])[0].detalle.includes('en todas las filas del Excel'), true)

console.log('\nlo que ya avisa el servidor (tinta fuera de la hoja) no se repite')
igual('con aviso de tinta, la caja no suma un tema', temasDeCajasFuera([precio], ['c1'], 5), [])

console.log('\nlo que no es texto se corta en el borde')
const [deFondo] = temasDeCajasFuera([fondo], [], 5)
igual('lo dice', deFondo.detalle, 'El cuadro pasa 0,1 cm el borde izquierdo de la hoja. Lo que queda afuera no se imprime: se corta en el borde.')
igual('un fondo o un sangrado está bien', deFondo.queHacer.startsWith('Si es el fondo o un sangrado, está bien así.'), true)

console.log('\nla que ni se ve en el preview')
igual('se dice', temasDeCajasFuera([{ ...precio, visible: false }], [], 5)[0].detalle.includes('no se alcanza a ver en el preview'), true)
igual('cada tema con su id', temasDeCajasFuera([precio, fondo], []).map((t) => t.id), ['caja-c1', 'caja-c2'])

console.log(fallos ? `\n${fallos} prueba(s) fallaron` : '\ntodo ok')
if (fallos) process.exit(1)
