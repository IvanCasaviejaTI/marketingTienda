/**
 * Pruebas de lib/precios/pares.ts («Buscar pares de una lista de SKUs»,
 * 09/12/2026).
 *
 *     npm run test:precios
 */
import {
  comoQuedo, conLoDeLaBase, conRespuesta, empezar, esperaTras429, leerSkus, nombrePorDefecto, normalizarSku, pedido,
  RESUMEN_VACIO, siguiente, sinUnaDeLaBase, sumar, terminada, TOPE_SKUS, type ResultadoDelSku,
} from './pares'
import type { SugerenciaDeLaBase } from './sugerencias'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

const respuesta = (extra: Partial<ResultadoDelSku> = {}): ResultadoDelSku => ({
  sku: '306915', watchlist_id: 7, lista_nombre: 'Pares 09/12', estado: 'buscado', relacion_id: 1, confirmados: 2,
  revisar: 1, sin_par: false, sin_tiempo: [], ...extra,
})

console.log('Leer lo pegado')
igual('uno por línea (como sale de un Excel), con coma, punto y coma o espacio',
  leerSkus('306915\r\n34888, 620576;370\t5101  851').skus, ['306915', '34888', '620576', '370', '5101', '851'])
igual('sin los ceros de adelante, como el catálogo', leerSkus('034888 000370 0').skus, ['34888', '370', '0'])
igual('sin repetir y sin los que ya están en la lista', leerSkus('370 034888 370 851', ['851']).skus, ['370', '34888'])
igual('lo que no es un SKU, aparte', leerSkus('370 coca-cola 12a 370 coca-cola').noSonSkus, ['coca-cola', '12a'])
igual('vacío', leerSkus('  \n ,, ').skus, [])
igual('normalizar', [normalizarSku(' 0034 '), normalizarSku('abc')], ['34', 'abc'])
{
  const muchos = Array.from({ length: TOPE_SKUS + 20 }, (_, n) => String(n + 1)).join('\n')
  const leidos = leerSkus(muchos)
  igual('hasta 500: los demás no entran y se avisa', [leidos.skus.length, leidos.sobran], [TOPE_SKUS, 20])
  const conTres = leerSkus('1 2 3 4 5', ['9', '8'], 4)
  igual('el tope cuenta los que ya estaban', [conTres.skus, conTres.sobran], [['1', '2'], 3])
}

console.log('\nEl nombre de la lista')
igual('el día de Montevideo, no el de UTC', nombrePorDefecto(new Date('2026-12-10T02:30:00Z')), 'Pares 09/12')
igual('a la mañana', nombrePorDefecto(new Date('2026-12-09T12:00:00Z')), 'Pares 09/12')

console.log('\nDe a uno, con el resumen')
{
  let c = empezar(['306915', '999999', '620576', '34888'], '  Pares 09/12 ', 2)
  igual('arranca por el nombre, sin número de lista', pedido(c, siguiente(c)!), { sku: '306915', watchlist_id: null, lista: 'Pares 09/12' })
  c = conRespuesta(c, respuesta())
  igual('después, por el número de la lista', pedido(c, siguiente(c)!), { sku: '999999', watchlist_id: 7, lista: 'Pares 09/12' })
  c = conRespuesta(c, respuesta({ sku: '999999', estado: 'no_esta', confirmados: 0, revisar: 0, relacion_id: null }))
  c = conRespuesta(c, respuesta({ sku: '620576', confirmados: 0, revisar: 0, sin_par: true, sin_tiempo: ['Pigalle'] }))
  igual('todavía falta uno', [terminada(c), siguiente(c)], [false, '34888'])
  c = conRespuesta(c, respuesta({ sku: '34888', estado: 'copiado', confirmados: 3, revisar: 0, sin_tiempo: [] }))
  igual('terminada', [terminada(c), siguiente(c), c.hechos], [true, null, 4])
  igual('el resumen', c.resumen, {
    confirmados: 5, revisar: 1, sinPar: 1, copiados: 1, buscados: 2, yaEstaban: 0, noEstan: 3, noContestaron: ['Pigalle'],
  })
}
{
  const r = [
    respuesta({ sin_tiempo: ['GDU', 'Pigalle'] }),
    respuesta({ estado: 'ya_estaba', sin_tiempo: [] }),
    respuesta({ sin_tiempo: ['Pigalle', 'Ta-Ta'] }),
  ].reduce(sumar, RESUMEN_VACIO)
  igual('las cadenas que no contestaron, sin repetir', r.noContestaron, ['GDU', 'Pigalle', 'Ta-Ta'])
  igual('lo que ya estaba en la lista se cuenta aparte', [r.yaEstaban, r.buscados, r.confirmados], [1, 2, 6])
}
{
  // Un SKU que no está antes de que exista la lista: sigue por el nombre.
  let c = empezar(['1', '2'], 'Pares 09/12')
  c = conRespuesta(c, respuesta({ sku: '1', estado: 'no_esta', watchlist_id: null, lista_nombre: 'Pares 09/12' }))
  igual('sin lista todavía, por el nombre', pedido(c, siguiente(c)!), { sku: '2', watchlist_id: null, lista: 'Pares 09/12' })
}

console.log('\nLo que la base viva conoce y la búsqueda no sumó (02/01/2027)')
{
  const de = (id: string, tienda: string) => ({ id, tienda } as SugerenciaDeLaBase)
  const sinPar = respuesta({ sku: '620576', confirmados: 0, revisar: 0, sin_par: true,
    de_la_base: [de('Disco:744', 'Disco'), de('Ta-Ta:6087', 'Ta-Ta')] })
  const conPares = respuesta({ de_la_base: [de('ElDorado:1', 'ElDorado')] })
  const resumen = [sinPar, conPares].reduce(sumar, RESUMEN_VACIO)
  igual('lo que queda por mirar, en el resumen', conLoDeLaBase(resumen, [sinPar, conPares]).deLaBase, 3)
  const confirmada = sinUnaDeLaBase(sinPar, 'Disco:744', true)
  igual('«Es el mismo»: sale de lo propuesto y suma un par confirmado',
    [confirmada.de_la_base!.map((s) => s.id), comoQuedo(confirmada)],
    [['Ta-Ta:6087'], { confirmados: 1, revisar: 0, sinPar: false }])
  const noEra = sinUnaDeLaBase(confirmada, 'Ta-Ta:6087', false)
  igual('«No es»: sale y no suma', [noEra.de_la_base, comoQuedo(noEra).confirmados], [[], 1])
  const despues = conLoDeLaBase(resumen, [noEra, conPares])
  igual('el resumen con lo que hizo la persona: el que estaba sin par ya no lo está',
    [despues.confirmados, despues.sinPar, despues.deLaBase], [3, 0, 1])
  igual('sin nada de la base, como antes', comoQuedo(respuesta()), { confirmados: 2, revisar: 1, sinPar: false })
}

console.log('\nSi el servidor pide esperar')
igual('lo que dice, entre 2 y 30 s', [esperaTras429('1', 1), esperaTras429('12', 1), esperaTras429('90', 1)], [2000, 12000, 30000])
igual('si no dice, 5 s por intento, hasta 30', [esperaTras429(null, 1), esperaTras429('x', 3), esperaTras429(undefined, 9)],
  [5000, 15000, 30000])

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\npares: todo bien')
