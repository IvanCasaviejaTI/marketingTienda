// Pruebas de lo puro de Mi competencia (lib/mi-competencia.ts).
// npm run test:mi-competencia
import {
  buscarSecciones, descuentoDicho, diaCorto, diasQueFaltan, focoValido, perfilVacio, precioDicho, seccionDe,
  seccionDicha, soloGenerales, sumar, type PerfilComercial, type RazonDeCampana,
} from './mi-competencia'

let fallas = 0
function igual(nombre: string, obtenido: unknown, esperado: unknown) {
  const a = JSON.stringify(obtenido)
  const b = JSON.stringify(esperado)
  if (a === b) console.log(`  ok    ${nombre}`)
  else { fallas++; console.log(`  FALLA ${nombre} — obtenido ${a}, esperado ${b}`) }
}

console.log('Las secciones')
igual('una subsección, con su sección entre paréntesis', seccionDicha('Almacén > Copetín'), 'Copetín (Almacén)')
igual('una sección entera queda igual', seccionDicha('Bebidas'), 'Bebidas')
igual('la sección de una subsección', seccionDe('Almacén > Copetín'), 'Almacén')
igual('la de una sección es ella misma', seccionDe('Frescos'), 'Frescos')
igual('buscar sin tildes', buscarSecciones(['Almacén > Copetín', 'Bebidas > Cervezas', 'Almacén > Café'], 'cafe', []), ['Almacén > Café'])
igual('…sin las ya elegidas', buscarSecciones(['Almacén > Copetín', 'Almacén > Café'], 'almacen', ['Almacén > Café']), ['Almacén > Copetín'])
igual('…y nada si no se escribió nada', buscarSecciones(['Almacén'], '  ', []), [])

console.log('Solo campañas para toda la tienda (H-160)')
const general: RazonDeCampana = { tipo: 'general', valor: 'Para toda la tienda' }
const deSeccion: RazonDeCampana = { tipo: 'seccion', valor: 'Perfumería', seccion: 'Perfumería' }
const conSecciones = { secciones: ['Perfumería'] }
igual('todas generales, con secciones elegidas: sí', soloGenerales([{ por_que: [general] }, { por_que: [general] }], conSecciones), true)
igual('una de su sección: no', soloGenerales([{ por_que: [general] }, { por_que: [deSeccion] }], conSecciones), false)
igual('una general que además es de su sección: no', soloGenerales([{ por_que: [general, deSeccion] }], conSecciones), false)
igual('sin secciones elegidas: no', soloGenerales([{ por_que: [general] }], { secciones: [] }), false)
igual('sin campañas: no', soloGenerales([], conSecciones), false)
igual('sin perfil todavía: no', soloGenerales([{ por_que: [general] }], null), false)

console.log('Las fechas')
igual('el día corto', diaCorto('2026-12-21'), '21/12')
igual('…vacío si no es fecha', diaCorto(''), '')
igual('termina hoy', diasQueFaltan('2026-12-15', '2026-12-15'), 0)
igual('termina mañana', diasQueFaltan('2026-12-16', '2026-12-15'), 1)
igual('en una semana', diasQueFaltan('2026-12-22', '2026-12-15'), 7)
igual('cruzando el año', diasQueFaltan('2027-01-02', '2026-12-30'), 3)
igual('ya terminó', diasQueFaltan('2026-12-10', '2026-12-15'), -5)
igual('sin fecha, nada', diasQueFaltan(null, '2026-12-15'), null)

console.log('Los precios')
igual('pesos sin decimales', precioDicho('$', 1299), '$ 1.299')
igual('dólares con centavos', precioDicho('US$', 12.5), 'US$ 12,50')
igual('sin precio, vacío', precioDicho('$', null), '')
igual('el descuento', descuentoDicho(75, 100), '-25%')
igual('…sin precio de antes, nada', descuentoDicho(75, null), '')
igual('…ni si el de antes es menor', descuentoDicho(100, 90), '')

console.log('El perfil')
const vacio: PerfilComercial = { quien_soy: '', secciones: [], cadenas: [], marcas: [], planificacion: '', foco: [], reacciones: {} }
igual('vacío', perfilVacio(vacio), true)
igual('con lo que contó ya no', perfilVacio({ ...vacio, quien_soy: 'Soy de Bebidas' }), false)
igual('con una marca tampoco', perfilVacio({ ...vacio, marcas: ['Salus'] }), false)
igual('sumar sin repetir (sin mayúsculas)', sumar(['Coca-Cola'], ['coca-cola', ' Pepsi ', '']), ['Coca-Cola', 'Pepsi'])
igual('…con tope', sumar(['a'], ['b', 'c'], 2), ['a', 'b'])
igual('un foco bien', focoValido({ seccion: 'Bebidas', desde: '2026-12-15', hasta: '2026-12-29', detalle: '' }), true)
igual('…sin sección no', focoValido({ seccion: ' ', desde: '2026-12-15', hasta: '2026-12-29', detalle: '' }), false)
igual('…con las fechas al revés no', focoValido({ seccion: 'Bebidas', desde: '2026-12-29', hasta: '2026-12-15', detalle: '' }), false)
igual('…de más de 120 días no', focoValido({ seccion: 'Bebidas', desde: '2026-01-01', hasta: '2026-06-30', detalle: '' }), false)

if (fallas) {
  console.log(`\n${fallas} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nmi-competencia: todo bien')
