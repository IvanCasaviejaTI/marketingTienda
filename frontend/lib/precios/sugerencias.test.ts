/**
 * Pruebas de lib/precios/sugerencias.ts (lo que la base viva propone en Productos relacionados, 31/12/2026).
 *
 *     npm run test:precios
 */
import {
  alLlegarLaBusqueda, alternarConLaBase, claveDeLaBase, conLasQueLlegaron, conLaBaseTildada, diaCompleto, diaYMesUy,
  juntarConLaBase, mismaPublicacion, origen, paraGuardar, publicacionDeLaBase, relacionesParaPedir, sinSugerencia,
  type SugerenciaDeLaBase,
} from './sugerencias'
import { claveCandidato, type CandidatoGemelo } from './relacionados'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  if (JSON.stringify(obtenido) === JSON.stringify(esperado)) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
  }
}

function sugerencia(id: string, extra: Partial<SugerenciaDeLaBase> = {}): SugerenciaDeLaBase {
  return {
    id, tienda: 'Ta-Ta', nombre: 'Coca Cola Retornable 2 L', marca: 'Coca-Cola', sku: '6087', barcode: null,
    url: 'https://www.tata.com.uy/coca-6087/p', imagen: 'https://img/6087.jpg', precio: 165, precio_lista: null,
    moneda: 'UYU', visto_en: '2026-12-30T15:00:00+00:00', disponible: 'si', precio_sin_cambios_desde: '2026-12-20',
    quien: 'ia', fecha: '2026-12-30T15:00:00+00:00', por_que: 'mismo código', como: 'ia', ...extra,
  }
}

console.log('las fechas, en Montevideo')
// 31/12 a las 01:30 UTC todavía es el 30/12 en Montevideo.
igual('el día de Montevideo, no el UTC', diaYMesUy('2026-12-31T01:30:00+00:00'), '30/12')
igual('de día', diaYMesUy('2026-12-31T15:00:00Z'), '31/12')
igual('sin fecha', diaYMesUy(null), null)
igual('una que no se entiende', diaYMesUy('ayer'), null)
igual('un día entero no se corre de zona', diaCompleto('2026-12-20'), '20/12/2026')
igual('un día que no es día', diaCompleto('2026-12'), null)

console.log('de dónde salió')
igual('de una búsqueda', origen({ quien: 'ia', fecha: '2026-12-30T15:00:00Z' }),
  { clave: 'precios.relacionados.base.deBusqueda', fecha: '30/12' })
igual('de una persona', origen({ quien: 'persona', fecha: '2026-12-29T15:00:00Z' }),
  { clave: 'precios.relacionados.base.dePersona', fecha: '29/12' })
igual('sin fecha', origen({ quien: 'ia', fecha: null }), { clave: 'precios.relacionados.base.deBusquedaSinFecha', fecha: null })

console.log('lo que se guarda')
igual('la de Valentina entra como suya', paraGuardar(sugerencia('Ta-Ta:6087')), {
  tienda: 'Ta-Ta', nombre: 'Coca Cola Retornable 2 L', precio: 165, precio_lista: null, moneda: 'UYU', sku: '6087',
  barcode: null, marca: 'Coca-Cola', url: 'https://www.tata.com.uy/coca-6087/p', imagen: 'https://img/6087.jpg',
  como: 'ia', ia: true, por_que: 'mismo código',
})
const dePersona = paraGuardar(sugerencia('Ta-Ta:6087', { quien: 'persona', como: 'a_mano' }))
igual('la de una persona entra a mano y sin lo de Valentina', [dePersona.como, dePersona.ia], ['a_mano', null])

console.log('la vista')
igual('las relaciones a pedir, sin repetir y en orden', relacionesParaPedir([12, 3, 7, 3]), '3,7,12')
igual('ninguna', relacionesParaPedir([]), '')
const antes = { '1': [sugerencia('a')], '2': [sugerencia('b')], '9': [sugerencia('c')] }
igual('las pedidas quedan como llegaron; las otras, como estaban',
  Object.fromEntries(Object.entries(conLasQueLlegaron(antes, '1,2', { '2': [sugerencia('d')] })).map(([k, v]) => [k, v.map((s) => s.id)])),
  { '1': [], '2': ['d'], '9': ['c'] })
igual('sacar una', sinSugerencia({ '1': [sugerencia('a'), sugerencia('b')] }, 1, 'a')['1'].map((s) => s.id), ['b'])
igual('sacar de una relación sin nada no cambia nada', sinSugerencia(antes, 5, 'a') === antes, true)

console.log('«Buscar gemelos»: lo de la base antes de ir a las cadenas')
function candidato(tienda: string, sku: string, extra: Partial<CandidatoGemelo> = {}): CandidatoGemelo {
  return {
    tienda, cadena: tienda, nombre: `Coca ${sku}`, precio: 170, precio_lista: null, moneda: 'UYU', sku, barcode: null,
    marca: null, url: `https://${tienda.toLowerCase()}.uy/p/${sku}?sc=2`, sucursal_id: '5', sucursal_nombre: 'Centro',
    sucursales: 1, termino: 'coca', coincidencia: 90,
    detalle: { nombre: 80, marca: true, variante: true, faltan: [], tamano: true, codigo: null, precio: 100 },
    ia: null, foto: null, por_que: null, imagen: null, sugerido: false, como: 'codigo', ...extra,
  }
}
const tata = sugerencia('Ta-Ta:6087', { quien: 'persona', como: 'a_mano' })
const disco = sugerencia('Disco:744', { tienda: 'Disco', sku: '744', url: 'https://www.disco.com.uy/coca/p' })
const base = [tata, disco]
igual('la misma publicación por el número de la cadena', mismaPublicacion(tata, candidato('Ta-Ta', '6087')), true)
igual('o por el link, sin lo de después de «?» ni la barra final',
  mismaPublicacion(disco, candidato('Disco', 'otro', { url: 'https://www.disco.com.uy/coca/p/?sc=1' })), true)
igual('otra cadena no', mismaPublicacion(tata, candidato('Disco', '6087')), false)
igual('sin número ni link igual, no', mismaPublicacion(tata, candidato('Ta-Ta', '1', { url: 'no es un link' })), false)

const busqueda = [
  candidato('Ta-Ta', '6087', { sugerido: true, ia: true, por_que: 'misma foto', foto: 'igual' }),
  candidato('Ta-Ta', '1'),
  candidato('ElDorado', '27540', { sugerido: true }),
  candidato('Disco', '9', { sugerido: true }),
]
const juntos = juntarConLaBase(base, busqueda)
igual('lo que trajo repetido la búsqueda va con lo de la base (una sola vez)',
  juntos.deLaBase.map((o) => [o.s.id, o.vivo?.sku ?? null]), [['Ta-Ta:6087', '6087'], ['Disco:744', null]])
igual('abajo, lo que la base no tenía', juntos.candidatos.map((c) => `${c.tienda}:${c.sku}`), ['Ta-Ta:1', 'ElDorado:27540', 'Disco:9'])

// Antes de la búsqueda: todo lo de la base tildado.
const antesDeBuscar = conLaBaseTildada(new Set(), base, [])
igual('lo de la base viene tildado', Array.from(antesDeBuscar), ['base:Ta-Ta:6087', 'base:Disco:744'])
igual('salvo en una cadena donde ya hay algo tildado',
  Array.from(conLaBaseTildada(new Set([claveCandidato(busqueda[3])]), base, busqueda)), [claveCandidato(busqueda[3]), 'base:Ta-Ta:6087'])
// Llega la búsqueda: queda lo de la base y se tilda el sugerido de El Dorado (Disco ya tiene el de la base).
igual('al llegar la búsqueda, lo de la base y los sugeridos de las cadenas sin nada',
  Array.from(alLlegarLaBusqueda(antesDeBuscar, base, juntos.candidatos)),
  ['base:Ta-Ta:6087', 'base:Disco:744', claveCandidato(busqueda[2])])
const sinDisco = alternarConLaBase(antesDeBuscar, base, [], claveDeLaBase(disco))
igual('destildar uno de la base', Array.from(sinDisco), ['base:Ta-Ta:6087'])
igual('lo que la persona destildó de la base no vuelve; su cadena toma el sugerido de la búsqueda',
  Array.from(alLlegarLaBusqueda(sinDisco, base, juntos.candidatos)),
  ['base:Ta-Ta:6087', claveCandidato(busqueda[2]), claveCandidato(busqueda[3])])
igual('tildar otro de Ta-Ta destilda el de la base (uno por cadena)',
  Array.from(alternarConLaBase(antesDeBuscar, base, juntos.candidatos, claveCandidato(busqueda[1]))),
  ['base:Disco:744', claveCandidato(busqueda[1])])

igual('sin la búsqueda, se guarda la publicación de la base', publicacionDeLaBase(juntos.deLaBase[1]),
  { ...paraGuardar(disco), sucursal_id: null, sucursal_nombre: null, termino: null, foto: null })
const conVivo = publicacionDeLaBase(juntos.deLaBase[0])
igual('con la búsqueda, su precio y sucursal de ahora y lo que vio Valentina',
  [conVivo.precio, conVivo.sucursal_id, conVivo.como, conVivo.ia, conVivo.por_que], [170, '5', 'codigo', true, 'misma foto'])
const porParecido = publicacionDeLaBase({ s: tata, vivo: candidato('Ta-Ta', '6087', { como: 'parecido' }) })
igual('no baja a «por parecido» lo que la base daba por el mismo; sin foto de la búsqueda, la de la base',
  [porParecido.como, porParecido.imagen, porParecido.ia], ['a_mano', 'https://img/6087.jpg', null])

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nsugerencias: todo bien')
