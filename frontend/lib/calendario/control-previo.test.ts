/**
 * El control de la IA antes de entregar (lib/calendario/control-previo.ts).
 *
 *     npm run test:calendario
 */
import {
  ESTADO_DEL_VEREDICTO, ETIQUETA_DEL_VEREDICTO, PALABRA_DEL_ESTADO,
  conLugar, enOrden, hayQueControlar, mismasImagenes, type ObservacionDelControl,
} from './control-previo'
import { VEREDICTO_IA } from './revision-ia'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

console.log('Cuándo se pregunta')
// Desde el 21/11/2026 también en la primera entrega (Ivan: "No lo hace en la
// primera entrega, eso está mal"): siempre que haya imágenes, y desde el
// 24/11/2026 aunque no se haya pedido nada (mira la pieza).
igual('con imágenes, sí (la primera entrega o una ronda que volvió)', hayQueControlar(2), true)
igual('solo con un link, no (no hay imágenes que mirar)', hayQueControlar(0), false)

console.log('Tres estados y tres palabras (26/11/2026)')
// Ivan (25-26/11/2026): «un solo estilo, uniforme, prolijo». El mismo
// veredicto se decía «Hecho / Falta / No se ve claro» antes de mandar e «IA:
// hecho / IA: falta / IA: dudoso» al revisar: ahora, lo mismo en los dos lados.
igual('los tres estados, con sus palabras', PALABRA_DEL_ESTADO, { falta: 'Falta', revisar: 'Revisar', bien: 'Bien' })
igual('cada veredicto de la IA cae en un estado: lo dudoso es para revisar', ESTADO_DEL_VEREDICTO,
  { falta: 'falta', dudoso: 'revisar', hecho: 'bien' })
igual('antes de mandar dice lo mismo que al revisar', ETIQUETA_DEL_VEREDICTO, VEREDICTO_IA)
igual('y sin el «IA:» adelante', Object.values(ETIQUETA_DEL_VEREDICTO).some(p => p.startsWith('IA')), false)

console.log('El orden de lo pedido')
// Lo que se le avisa a quien manda (y lo que ve quien aprueba) sale desde el
// 26/11/2026 de la lista única: ver para-revisar.test.ts.
const c = (numero: number, veredicto: 'hecho' | 'falta' | 'dudoso') => ({ numero, texto: `Marca ${numero}`, veredicto, nota: '' })
// Quien aprueba ve todo, en el mismo orden que el aviso y con lo hecho al final (21/11/2026).
igual('en orden: lo que falta, lo dudoso y lo hecho, cada grupo por número',
  enOrden([c(3, 'hecho'), c(4, 'dudoso'), c(2, 'falta'), c(1, 'hecho'), c(5, 'falta')]).map(x => `${x.numero}${x.veredicto[0]}`),
  ['2f', '5f', '4d', '1h', '3h'])
const entrada = [c(2, 'hecho'), c(1, 'falta')]
enOrden(entrada)
igual('no toca la lista de entrada', entrada.map(x => x.numero), [2, 1])

console.log('Dónde lo vio (24/11/2026)')
const o = (texto: string, gravedad: 'importante' | 'a_revisar', imagen: number | null = 1): ObservacionDelControl =>
  ({ id: `ob-${texto}`, tipo: 'otro', texto, gravedad, imagen, x: imagen ? 0.5 : null, y: imagen ? 0.5 : null })
igual('con lugar en una imagen que se va a entregar', conLugar(o('a', 'importante', 2), 2), true)
igual('una imagen que ya no está: sin lugar', conLugar(o('a', 'importante', 3), 2), false)
igual('sin imagen: sin lugar', conLugar(o('a', 'importante', null), 2), false)

console.log('Las mismas imágenes')
const a = new Blob(['a']), b = new Blob(['b'])
igual('las mismas, en el mismo orden', mismasImagenes([a, b], [a, b]), true)
igual('en otro orden, no', mismasImagenes([a, b], [b, a]), false)
igual('una más, no', mismasImagenes([a], [a, b]), false)
igual('otra igual por dentro pero preparada de nuevo, no', mismasImagenes([a], [new Blob(['a'])]), false)

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
