/**
 * Pruebas de lib/precios/cargaEnPartes.ts («Cargar relaciones (archivo)» en
 * partes, 09/12/2026).
 *
 *     npm run test:precios
 */
import { partirArchivo, skuDeLaLinea, sumarCargas, TOPE_PRODUCTOS, type ResultadoDeCarga } from './cargaEnPartes'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

const linea = (ti_sku: unknown, cadena = 'Ta-Ta', extra: Record<string, unknown> = {}) =>
  JSON.stringify({ ti_sku, cadena, id_cadena: '1', nombre: 'Coca', url: 'https://x/p', ...extra })
const quitar = (ti_sku: string) => JSON.stringify({ ti_sku, cadena: 'Disco', id_cadena: '9', quitar: true })
const lineasDe = (parte: string) => parte.split('\n').filter(Boolean)

console.log('De qué producto de Tienda es cada línea')
igual('el número, como texto y sin espacios', [skuDeLaLinea(linea(306915)), skuDeLaLinea(linea(' 34888 '))], ['306915', '34888'])
igual('las «quitar» no son de ningún producto', skuDeLaLinea(quitar('306915')), null)
igual('«quitar» que no es true: es una propuesta', skuDeLaLinea(linea('1', 'Ta-Ta', { quitar: 'si' })), '1')
igual('lo que no se puede leer, tampoco', ['hola', '[1]', '"x"', 'null', linea(''), linea(null)].map(skuDeLaLinea),
  [null, null, null, null, null, null])

console.log('\nCada producto entero en una parte; lo demás, en la última')
{
  const texto = [linea('1'), linea('2'), quitar('1'), linea('1', 'Disco'), 'no es json', linea('3'), linea('2', 'Devoto'),
    linea('4'), '', linea('5')].join('\r\n')
  const partido = partirArchivo(texto, 2)
  if (!partido.ok) throw new Error('no partió')
  igual('cuántos productos', partido.productos, 5)
  igual('tres partes de hasta dos productos', partido.partes.length, 3)
  igual('la primera: el 1 y el 2 con todas sus líneas, en orden',
    lineasDe(partido.partes[0]), [linea('1'), linea('1', 'Disco'), linea('2'), linea('2', 'Devoto')])
  igual('la segunda: el 3 y el 4', lineasDe(partido.partes[1]), [linea('3'), linea('4')])
  igual('la última: el 5, las «quitar» y las que no se pueden leer',
    lineasDe(partido.partes[2]), [linea('5'), quitar('1'), 'no es json'])
  igual('cada parte termina en un salto de línea', partido.partes.every((p) => p.endsWith('\n')), true)
}
{
  const partido = partirArchivo('\uFEFF' + [linea('1'), linea('2')].join('\n') + '\n')
  igual('un archivo chico: una sola parte, sin la marca del principio',
    partido.ok && partido.partes, [[linea('1'), linea('2')].join('\n') + '\n'])
}
{
  const partido = partirArchivo([quitar('1'), 'basura'].join('\n'))
  igual('sin productos: una parte con lo que haya (el servidor dice qué pasa)',
    partido.ok && partido.partes, [[quitar('1'), 'basura'].join('\n') + '\n'])
}
{
  const larga = linea('1', 'Ta-Ta', { nombre: 'x'.repeat(300) })
  const partido = partirArchivo([larga, larga, linea('2'), linea('3')].join('\n'), 1000, 700)
  igual('y una parte no pasa de un largo (el producto entero igual)',
    partido.ok && partido.partes.map((p) => lineasDe(p).length), [2, 2])
}
{
  const muchas = Array.from({ length: TOPE_PRODUCTOS + 1 }, (_, n) => linea(String(n))).join('\n')
  igual('más de 20.000 productos de Tienda: no', partirArchivo(muchas), { ok: false, motivo: 'muchos' })
  const justas = Array.from({ length: TOPE_PRODUCTOS }, (_, n) => linea(String(n))).join('\n')
  const partido = partirArchivo(justas)
  igual('20.000 justos: en 20 partes de 1.000', partido.ok && partido.partes.length, 20)
}

console.log('\nLo de todas las partes junto')
{
  const parte = (n: number, extra: Partial<ResultadoDeCarga> = {}): ResultadoDeCarga => ({
    watchlist_id: 7, lista_nombre: 'Piloto relacionados', relaciones: n, productos: 3 * n, para_revisar: 1,
    invalidas: 2, no_estan: Array.from({ length: 30 }, (_, k) => `${n}-${k}`), cantidad_no_estan: 30, quitados: n, ...extra,
  })
  const junto = [parte(1), parte(2), parte(3, { quitados: undefined })].reduce<ResultadoDeCarga | null>(sumarCargas, null)
  igual('se suman', junto && [junto.relaciones, junto.productos, junto.para_revisar, junto.invalidas,
    junto.cantidad_no_estan, junto.quitados], [6, 18, 3, 6, 90, 3])
  igual('de los que no están, se muestran hasta 50', junto && [junto.no_estan.length, junto.no_estan[49]], [50, '2-19'])
  igual('la lista es la de la última', junto && junto.lista_nombre, 'Piloto relacionados')
}

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\ncargaEnPartes: todo bien')
