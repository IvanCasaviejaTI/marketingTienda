// Pruebas de lo puro de Mi competencia (lib/mi-competencia.ts).
// npm run test:mi-competencia
import {
  buscarSecciones, cifraDe, descuentoDicho, diaCorto, semanasDeLaMasNueva, diasQueFaltan, dondeDicho, filtrar, focoDeAccion, focoValido, perfilVacio,
  ordenar, porCadena, precioDicho, resumenDelDia, seccionDe, seccionDicha, sinTusSecciones, sumar, tituloDe, tonoDe,
  cuandoDicho, haciaDonde, seccionesParaElegir, signoDeMoneda, variacionDicha,
  type CampanaDelComercial, type PerfilComercial,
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

console.log('Las fechas')
igual('el día corto', diaCorto('2026-12-21'), '21/12')
igual('…vacío si no es fecha', diaCorto(''), '')
igual('las semanas de la tabla: la más nueva primero, con su índice',
  semanasDeLaMasNueva(['2026-12-14', '2026-12-21']), [{ fecha: '2026-12-21', i: 1 }, { fecha: '2026-12-14', i: 0 }])
igual('…una sola semana, igual', semanasDeLaMasNueva(['2026-12-21']), [{ fecha: '2026-12-21', i: 0 }])
igual('…sin semanas, ninguna columna', semanasDeLaMasNueva([]), [])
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

console.log('Los títulos de las tarjetas')
igual('saca la marca [Banner] y la deja de etiqueta',
  tituloDe('[Banner] Juguetes y Regalos: bicicleta infantil rodado 12 a $1.990'),
  { titulo: 'Juguetes y Regalos: bicicleta infantil rodado 12 a $1.990', etiqueta: 'Banner', completo: true })
const bases = 'BASES Y CONDICIONES – SORTEO 4 PASAJES: 1. Organizador La presente promoción es organizada por Mosca Hnos. S.A. RUT 210002810018, con domicilio en 18 de Julio 1578, en adelante, el “Organizador”'
igual('el texto legal entero: lo de antes de los dos puntos, en minúscula',
  tituloDe(bases), { titulo: 'Bases y condiciones – sorteo 4 pasajes', etiqueta: null, completo: false })
const largo = 'Promo de verano en toda la tienda con descuentos en bebidas, almacén, limpieza, perfumería, frescos y congelados para disfrutar con la familia y los amigos'
igual('…uno largo sin dos puntos se corta en una palabra', tituloDe(largo).titulo.endsWith('…') && tituloDe(largo).titulo.length <= 141, true)
igual('…y dice que no está completo', tituloDe(largo).completo, false)

console.log('La portada sin banner')
igual('el descuento más grande', cifraDe('Hasta 40% y 25% en bebidas'), '40%')
igual('un 2x1', cifraDe('Llevá 2x1 en galletitas'), '2x1')
igual('las cuotas', cifraDe('Hasta 12 cuotas sin recargo'), '12 cuotas')
igual('un precio', cifraDe('Bicicleta rodado 12 a $1.990'), '$ 1.990')
igual('un sorteo', cifraDe('BASES Y CONDICIONES – SORTEO 4 PASAJES'), 'Sorteo')
igual('…y nada si no dice ninguna', cifraDe('Navidad en la tienda'), null)
igual('cada cadena tiene siempre el mismo color', tonoDe('Disco') === tonoDe('Disco'), true)
igual('dónde está', dondeDicho('Carrusel principal 1/8; Cinta'), 'Carrusel principal, lugar 1 de 8 · Cinta')

console.log('El tablero y los carruseles')
function campana(clave: string, cadena: string, extra: Partial<CampanaDelComercial> = {}): CampanaDelComercial {
  return {
    clave, cadena, promo: clave, tipo: '', dias: '', medio_condicion: '', desde: '', hasta: '', vigencia: '',
    posicion: '', fuente: '', link: '', secciones: [], subsecciones: [], seccion_por: '', banner: null, nueva: false,
    fuerza: { nivel: 'suave', puntos: 0, por_que: '' }, productos_total: 0, productos: [], por_que: [],
    reaccion: null, puntaje: 0, ...extra,
  }
}
const dia = [
  campana('a', 'Disco', { nueva: true, fuerza: { nivel: 'fuerte', puntos: 5, por_que: '' }, secciones: ['Almacén > Copetín', 'Almacén > Café'] }),
  campana('b', 'Ta-Ta', { hasta: '2026-12-16', secciones: ['Bebidas'],
    productos: [{ nombre: 'Agua', marca: null, moneda: '$', precio: 60, precio_antes: 100, link: null }] }),
  campana('c', 'Disco', { hasta: '2026-12-30', secciones: ['Almacén'] }),
]
const r = resumenDelDia(dia, '2026-12-15')
igual('las cuentas de arriba', [r.total, r.nuevas, r.fuertes, r.pronto], [3, 1, 1, 1])
igual('por cadena, la de más primero', r.porCadena, [{ nombre: 'Disco', n: 2 }, { nombre: 'Ta-Ta', n: 1 }])
igual('por sección, una vez por campaña aunque toque dos subsecciones', r.porSeccion, [{ nombre: 'Almacén', n: 2 }, { nombre: 'Bebidas', n: 1 }])
igual('la mayor rebaja', r.mayorRebaja, { pct: 40, producto: 'Agua', cadena: 'Ta-Ta', clave: 'b' })
igual('filtrar las nuevas', filtrar(dia, 'nuevas', '2026-12-15').map(c => c.clave), ['a'])
igual('…las que terminan pronto', filtrar(dia, 'pronto', '2026-12-15').map(c => c.clave), ['b'])
igual('ordenar: la más fuerte primero', ordenar(dia, 'fuerza').map(c => c.clave), ['a', 'b', 'c'])
igual('…las que terminan antes primero (sin fecha al final)', ordenar(dia, 'vencen').map(c => c.clave), ['b', 'c', 'a'])
igual('…y por importancia, como viene', ordenar(dia, 'importancia').map(c => c.clave), ['a', 'b', 'c'])
igual('una fila por cadena, en el orden de su más importante',
  porCadena(dia).map(f => [f.cadena, f.campanas.map(c => c.clave)]), [['Disco', ['a', 'c']], ['Ta-Ta', ['b']]])

console.log('Las acciones del calendario (Ivan, 15/12/2026)')
igual('una acción del calendario, como acción propia: la sección la elige el comercial',
  focoDeAccion({ id: 'br-1', nombre: 'Fiestas: espumantes', tipo: 'MEGA EVENTO', desde: '2026-12-18', hasta: '2026-12-31' }),
  { seccion: '', desde: '2026-12-18', hasta: '2026-12-31', detalle: 'Fiestas: espumantes', accion_id: 'br-1' })
igual('una acción larga dura lo que dura un foco (120 días)',
  focoDeAccion({ id: 'br-2', nombre: 'Todo el verano', tipo: '', desde: '2026-12-01', hasta: '2027-06-30' }).hasta, '2027-03-31')
igual('sin sección no se guarda (hay que elegirla)', focoValido(focoDeAccion({ id: 'br-1', nombre: 'x', tipo: '', desde: '2026-12-18', hasta: '2026-12-31' })), false)

console.log('Lo que no es de tus secciones (H-160)')
const perfumeria: PerfilComercial = { ...vacio, secciones: ['Perfumería'] }
const general = (clave: string) => campana(clave, 'Disco', { por_que: [{ tipo: 'general', valor: 'Para toda la tienda' }] })
igual('Perfumería con dos generales: falta, y son todas generales',
  sinTusSecciones(perfumeria, [general('g1'), general('g2')]), { falta: true, todasGenerales: true })
igual('con una de su sección no falta',
  sinTusSecciones(perfumeria, [general('g1'), campana('s', 'Disco', { por_que: [{ tipo: 'seccion', valor: 'Perfumería' }] })]).falta, false)
igual('con una de un foco suyo tampoco',
  sinTusSecciones(perfumeria, [general('g1'), campana('f', 'Disco', { por_que: [{ tipo: 'foco', valor: 'Fiestas', seccion: 'Perfumería' }] })]).falta, false)
igual('una de su marca y una general: falta, pero no son todas generales',
  sinTusSecciones(perfumeria, [general('g1'), campana('m', 'Disco', { por_que: [{ tipo: 'marca', valor: 'Nivea' }] })]),
  { falta: true, todasGenerales: false })
igual('sin secciones en el perfil no hay aviso', sinTusSecciones(vacio, [general('g1')]).falta, false)
igual('sin campañas tampoco (para eso está «nadaParaVos»)', sinTusSecciones(perfumeria, []).falta, false)
igual('«general» más «más de esto» sigue siendo general',
  sinTusSecciones(perfumeria, [campana('gm', 'Disco', { por_que: [{ tipo: 'general', valor: 'Para toda la tienda' }, { tipo: 'mas', valor: 'Marcaste más de esto' }] })]),
  { falta: true, todasGenerales: true })
igual('si ocultó una («No me interesa»), no se dice que no hubo nada: puede ser la suya',
  sinTusSecciones(perfumeria, [general('g1')], 1), { falta: false, todasGenerales: false })
igual('…sin ocultas, sí', sinTusSecciones(perfumeria, [general('g1')], 0).falta, true)
igual('una con solo «más de esto» (sin «general») no es general',
  sinTusSecciones(perfumeria, [general('g1'), campana('m2', 'Disco', { secciones: ['Almacén'], por_que: [{ tipo: 'mas', valor: 'Marcaste más de esto' }] })]),
  { falta: true, todasGenerales: false })

console.log('Los precios de tu sección')
igual('pesos', signoDeMoneda('UYU'), '$')
igual('dólares', signoDeMoneda('USD'), 'US$')
igual('sin moneda, pesos', signoDeMoneda(null), '$')
igual('subió', variacionDicha(0.012), '+1,2 %')
igual('bajó', variacionDicha(-0.005), '-0,5 %')
igual('casi nada es 0', variacionDicha(0.0001), '0 %')
igual('sin dato', variacionDicha(null), '—')
igual('para qué lado', [haciaDonde(0.02), haciaDonde(-0.02), haciaDonde(0), haciaDonde(null)], ['sube', 'baja', 'igual', 'sin'])
igual('cuándo se puso al día', cuandoDicho('2026-12-30T10:20:00-03:00'), '30/12 10:20')
igual('…o el día si no trae hora', cuandoDicho('2026-12-30'), '30/12')
igual('las suyas primero y las demás sin repetir',
  seccionesParaElegir(['Bebidas', 'Almacén > Galletas'], ['Almacén', 'Bebidas', 'Frescos']),
  { tuyas: ['Bebidas', 'Almacén > Galletas'], otras: ['Almacén', 'Frescos'] })

if (fallas) {
  console.log(`\n${fallas} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nmi-competencia: todo bien')
