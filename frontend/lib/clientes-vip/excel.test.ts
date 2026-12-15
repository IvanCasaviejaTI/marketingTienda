/**
 * Pruebas de «Descargar Excel» de Clientes VIP (lib/clientes-vip/excel.ts):
 * leer el CSV de a pedazos, el filtro y el nombre del archivo, las hojas (y el
 * corte en varias con un tope chico) y lo que se le dice a la persona cuando
 * algo falla.
 *
 *     npm run test:clientes-vip
 *
 * Todos los datos son INVENTADOS: los de Clientes VIP son confidenciales y el
 * repo es público. El CSV se arma acá como lo arma el servidor (_celda en
 * backend/app/services/clientes_vip.py) y el Excel se lee con SheetJS, como
 * lo abriría cualquiera.
 */
import * as XLSX from 'xlsx'
import { abrirEntrada, leerZip } from '../precios/unir'
import {
  ErrorDeExcel, HOJAS, LectorCsv, MAX_FILAS_POR_HOJA, armarExcelVip, filtroEnPalabras, letraDeColumna, mesAnterior,
  mesesDelPedido, momentoEnUruguay, nombreDelArchivo, problemaDelPedido, rutaDe, serialDelMes,
  type Avance, type Pedido, type Problema, type Traer,
} from './excel'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  ok(nombre, JSON.stringify(obtenido) === JSON.stringify(esperado),
    `obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
}

// ---------------------------------------------------------------------------
// El CSV como lo manda el servidor
// ---------------------------------------------------------------------------

type Valor = string | number | null

/** Lo mismo que _celda del servidor: el apóstrofo anti-fórmula y las comillas cuando hacen falta. */
function celdaCsv(v: Valor): string {
  if (v === null) return ''
  let t = String(v)
  if (typeof v === 'string' && /^[=+\-@\t\r]/.test(t)) t = "'" + t
  return /[;"\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t
}

const COLUMNAS_CLIENTES_MES = ['id_cliente', 'mes', 'venta', 'margen', 'unidades', 'tickets', 'dias', 'venta_ecommerce',
  'venta_smart', 'venta_marca_propia', 'sucursal', 'categorias']
const COLUMNAS_DIMENSIONES = ['mes', 'dimension', 'valor', 'venta', 'margen', 'unidades', 'tickets', 'clientes']
const COLUMNAS_CLIENTES = ['id_cliente', 'segmento', 'riesgo', 'venta_esperada', 'venta_12m', 'venta_3m', 'venta_3m_antes',
  'margen_12m', 'tickets_12m', 'meses_con_compra', 'ultimo_mes', 'sucursal', 'categoria', 'parte_ecommerce']

const csv = (columnas: string[], filas: Valor[][]) =>
  [columnas.join(';'), ...filas.map(f => f.map(celdaCsv).join(';'))].join('\n') + '\n'

// Siete filas inventadas de clientes_mes: con el tope de 3 por hoja van en tres hojas.
const MES_A_MES: Valor[][] = [
  [900001, '2025-11', 12_500, 3_400, 21, 3, 3, 1_000, 0, 2_500, 'Sucursal inventada 01', 'Almacén=6000;Bebidas=4000;Lácteos=2500'],
  [900002, '2025-11', -500, -10, 0, 0, 0, 0, 0, 0, '=SUMA(A1)', '-Otros=-5;@raro=7'],
  [900003, '2025-11', 800, 200, 4, 1, 1, 0, 800, 0, 'La "Barra";', null],
  [900001, '2025-12', 9_000, 2_000, 15, 2, 2, 0, 0, 1_000, 'Ñandú & <Cía>', 'Perfumería=9000'],
  [900002, '2025-12', 1_000, 250, 2, 1, 1, 0, 0, 0, 'dos\nrenglones', 'Bebidas=1000;Almacén=0'],
  [900003, '2025-12', 2_000, 500, 3, 1, 1, 0, 0, 0, ' con espacios ', 'Limpieza=2000'],
  [900004, '2025-12', 3_000, 900, 5, 2, 2, 3_000, 0, 0, null, 'Almacén=3000;Bebidas=0;Lácteos=0'],
]
const TOTALES: Valor[][] = [
  ['2025-11', 'categoria', 'Almacén', 6_000, 1_800, 20, 3, 1],
  ['2025-12', 'canal', '\rE-commerce', 4_000, 1_000, 8, 2, 2],
  ['2025-12', 'marca_propia', 'Marca propia', 3_500, 900, 7, 3, 2],
]
const FOTO: Valor[][] = [
  [900001, 'Estable', 12, 9_500, 120_000, 21_500, 20_000, 30_000, 25, 12, '2025-12', 'Sucursal inventada 01', 'Almacén', 5],
  [900002, 'Perdido', 100, 0, 500, 0, 0, 100, 1, 1, null, '=SUMA(A1)', null, 0],
]
const CSV: Record<string, string> = {
  clientes_mes: csv(COLUMNAS_CLIENTES_MES, MES_A_MES),
  dimensiones: csv(COLUMNAS_DIMENSIONES, TOTALES),
  clientes: csv(COLUMNAS_CLIENTES, FOTO),
}

/** Un cuerpo que llega de a pedacitos de `tamano` bytes (parte letras con tilde a la mitad). */
function cuerpo(texto: string, tamano: number, romperEn = -1): ReadableStream<Uint8Array> {
  const datos = new TextEncoder().encode(texto)
  let i = 0
  return new ReadableStream({
    pull(c) {
      if (romperEn >= 0 && i >= romperEn) { c.error(new TypeError('network error')); return }
      if (i >= datos.length) { c.close(); return }
      c.enqueue(datos.slice(i, i + tamano))
      i += tamano
    },
  })
}

/** Un servidor falso: lo que contesta cada tabla, y qué rutas se pidieron. */
function servidor(respuestas: Partial<Record<string, () => Response>> = {}, tamano = 7) {
  const pedidas: string[] = []
  const traer: Traer = async ruta => {
    pedidas.push(ruta)
    const tabla = new URL(ruta, 'http://x').searchParams.get('tabla') ?? ''
    const propia = respuestas[tabla]
    if (propia) return propia()
    return new Response(cuerpo(CSV[tabla], tamano), { status: 200, headers: { 'Content-Type': 'text/csv; charset=utf-8' } })
  }
  return { traer, pedidas }
}

const AHORA = new Date('2026-12-09T13:41:00Z') // 10:41 en Montevideo
const sinPausa = async () => {}

async function armar(pedido: Partial<Pedido>, traer: Traer, extra: { tope?: number; senal?: AbortSignal; avances?: Avance[] } = {}) {
  return armarExcelVip({ desde: null, hasta: null, ultimoMesCargado: '2025-12', ...pedido }, {
    traer, senal: extra.senal ?? new AbortController().signal, tope: extra.tope, pausa: sinPausa, ahora: () => AHORA,
    alAvanzar: a => extra.avances?.push(a),
  })
}

async function problemaAl(f: () => Promise<unknown>): Promise<{ problema: Problema | 'ninguno' | 'otroError'; detalle: string }> {
  try {
    await f()
    return { problema: 'ninguno', detalle: '' }
  } catch (e) {
    if (e instanceof ErrorDeExcel) return { problema: e.problema, detalle: e.detalle }
    return { problema: 'otroError', detalle: e instanceof Error ? `${e.name}: ${e.message}` : String(e) }
  }
}

// ---------------------------------------------------------------------------
// Pruebas
// ---------------------------------------------------------------------------

function pruebasDeMeses() {
  console.log('Meses, filtro y nombre del archivo')
  igual('el mes anterior', [mesAnterior('2026-01'), mesAnterior('2026-12'), mesAnterior('2025-10')], ['2025-12', '2026-11', '2025-09'])
  // El pedido de Ivan: «desde el inicio hasta el primero de enero de 2026».
  igual('hasta=2026-01 se llama «hasta 2025-12»', nombreDelArchivo(null, '2026-01'), 'Clientes VIP hasta 2025-12.xlsx')
  igual('sin filtro, «(todo)»', nombreDelArchivo(null, null), 'Clientes VIP (todo).xlsx')
  igual('con desde y hasta', nombreDelArchivo('2025-03', '2026-01'), 'Clientes VIP desde 2025-03 hasta 2025-12.xlsx')
  igual('solo desde', nombreDelArchivo('2025-03', null), 'Clientes VIP desde 2025-03.xlsx')
  igual('el filtro en palabras, como lo pidió Ivan', filtroEnPalabras(null, '2026-01'),
    'Hasta diciembre 2025, desde lo primero que hay cargado (enero 2026 no entra).')
  igual('un solo mes', filtroEnPalabras('2025-12', '2026-01'), 'Solo diciembre 2025 (enero 2026 no entra).')
  igual('sin filtro', filtroEnPalabras(null, null), 'Sin filtro: todos los meses cargados.')
  igual('lo que el servidor rechaza, la pantalla también', [
    problemaDelPedido(null, null), problemaDelPedido('2025-01', '2026-01'), problemaDelPedido('2026-01', '2026-01'),
    problemaDelPedido('2026-02', '2026-01'), problemaDelPedido(null, '2026-1'), problemaDelPedido('2026-13', null),
  ], [null, null, 'alReves', 'alReves', 'formato', 'formato'])
  const cargados = ['2025-10', '2025-11', '2025-12', '2026-01', '2026-02']
  igual('los meses que trae el pedido', [
    mesesDelPedido(null, '2026-01', cargados), mesesDelPedido('2025-12', null, cargados), mesesDelPedido(null, '2025-10', cargados),
  ], [['2025-10', '2025-12'], ['2025-12', '2026-02'], null])
  igual('el filtro va a las tablas con mes; la foto va entera', [
    rutaDe('clientes_mes', '2025-03', '2026-01'), rutaDe('dimensiones', null, '2026-01'), rutaDe('clientes', '2025-03', '2026-01'),
  ], ['/clientes-vip/datos?tabla=clientes_mes&desde=2025-03&hasta=2026-01', '/clientes-vip/datos?tabla=dimensiones&hasta=2026-01',
    '/clientes-vip/datos?tabla=clientes'])
  igual('las letras de las columnas', [0, 16, 25, 26, 51, 52, 701, 702].map(letraDeColumna), ['A', 'Q', 'Z', 'AA', 'AZ', 'BA', 'ZZ', 'AAA'])
  igual('el mes como fecha de Excel (1/1/2000 es 36526)', [serialDelMes('2000-01'), serialDelMes('2025-12'), serialDelMes('2025-13')],
    [36526, 45992, null])
  igual('la hora de la descarga es la de Montevideo', momentoEnUruguay(AHORA), '9 de diciembre de 2026, 10:41')
  igual('una hoja de Excel: 1.048.575 filas y el encabezado', MAX_FILAS_POR_HOJA, 1_048_575)
}

function pruebasDelCsv() {
  console.log('Leer el CSV de a pedazos')
  const texto = CSV.clientes_mes
  const entero = new LectorCsv().filas(texto, true)
  igual('el encabezado y las siete filas', entero.length, 8)
  igual('el punto y coma y las comillas adentro de un texto', entero[3][10], 'La "Barra";')
  igual('el salto de línea adentro de un texto', entero[5][10], 'dos\nrenglones')
  igual('las categorías juntas, como vienen', entero[1][11], 'Almacén=6000;Bebidas=4000;Lácteos=2500')
  igual('un texto vacío y uno con espacios', [entero[3][11], entero[6][10]], ['', ' con espacios '])
  // De a una letra: cada fila y cada texto entre comillas queda partido en algún lado.
  const lector = new LectorCsv()
  const deAUna: string[][] = []
  for (const letra of texto) deAUna.push(...lector.filas(letra))
  deAUna.push(...lector.filas('', true))
  igual('de a una letra da lo mismo que entero', deAUna, entero)
  igual('con \\r\\n también', new LectorCsv().filas('a;b\r\n"x;y";2\r\n', true), [['a', 'b'], ['x;y', '2']])
  igual('la última fila sin salto de línea', new LectorCsv().filas('a;b\n1;"2"', true), [['a', 'b'], ['1', '2']])
  let dijo = ''
  try { new LectorCsv().filas('a;b\n1;"sin cerrar', true) } catch (e) { dijo = e instanceof ErrorDeExcel ? e.problema : String(e) }
  igual('unas comillas sin cerrar al final: llegó mal', dijo, 'formato')
}

async function pruebasDelExcel() {
  console.log('Las hojas, con un tope de 3 filas por hoja')
  const { traer, pedidas } = servidor()
  const avances: Avance[] = []
  const x = await armar({ hasta: '2026-01' }, traer, { tope: 3, avances })
  igual('el nombre del archivo', x.nombre, 'Clientes VIP hasta 2025-12.xlsx')
  igual('pide las tres tablas, con el filtro solo en las que tienen mes', pedidas, [
    '/clientes-vip/datos?tabla=clientes_mes&hasta=2026-01', '/clientes-vip/datos?tabla=dimensiones&hasta=2026-01',
    '/clientes-vip/datos?tabla=clientes'])
  igual('las hojas: «Clientes mes a mes» sigue en «… 2» y «… 3»', x.hojas, [
    { hoja: 'Clientes mes a mes', filas: 3 }, { hoja: 'Clientes mes a mes 2', filas: 3 }, { hoja: 'Clientes mes a mes 3', filas: 1 },
    { hoja: 'Totales por mes', filas: 3 }, { hoja: 'Clientes (foto actual)', filas: 2 }, { hoja: 'Léeme', filas: 0 }])
  igual('las filas, todas', x.filas, 12)
  ok('avisa cómo va y al final que está armando, con todas las filas',
    avances.length > 0 && avances[avances.length - 1].armando && avances[avances.length - 1].filas === 12)
  igual('es un .xlsx', x.blob.type, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

  const zip = new Uint8Array(await x.blob.arrayBuffer())
  // Cada parte se descomprime y su CRC da: lo que se anotó en el ZIP es lo que hay.
  const entradas = leerZip(zip)
  const contenido: Record<string, string> = {}
  for (const [nombre, e] of entradas) contenido[nombre] = new TextDecoder().decode(await abrirEntrada(zip, e))
  igual('las partes del libro', [...entradas.keys()], ['[Content_Types].xml', '_rels/.rels', 'xl/workbook.xml',
    'xl/_rels/workbook.xml.rels', 'xl/styles.xml', 'xl/sharedStrings.xml', ...[1, 2, 3, 4, 5, 6].map(k => `xl/worksheets/sheet${k}.xml`)])
  const compartidos = contenido['xl/sharedStrings.xml']
  ok('cada texto va una sola vez para todo el libro', compartidos.split('<t>Almacén</t>').length === 2
    && compartidos.split('<t>Sucursal inventada 01</t>').length === 2 && compartidos.includes('<t xml:space="preserve"> con espacios </t>')
    && compartidos.includes('<t>Ñandú &amp; &lt;Cía&gt;</t>'), compartidos.slice(0, 300))
  // Un retorno suelto, Excel lo leería como salto de línea: va escrito (lo vimos abriéndolo con Excel).
  ok('un retorno al principio va escrito y con sus espacios', compartidos.includes('<t xml:space="preserve">&#13;E-commerce</t>'))
  // La referencia de la celda («L2») va solo si la de antes quedó vacía: la sucursal de 900004 no está.
  ok('la referencia de cada celda, solo después de una vacía', contenido['xl/worksheets/sheet3.xml']
    .includes('<row r="2"><c><v>900004</v></c><c s="2"><v>45992</v></c>')
    && contenido['xl/worksheets/sheet3.xml'].includes('<c r="L2" t="s">'), contenido['xl/worksheets/sheet3.xml'].slice(-700))
  ok('las hojas de datos van comprimidas', [1, 2, 3, 4, 5].every(k => entradas.get(`xl/worksheets/sheet${k}.xml`)!.metodo === 8))
  ok('abre en «Léeme», la única hoja seleccionada', contenido['xl/workbook.xml'].includes('activeTab="5"')
    && Object.entries(contenido).filter(([, t]) => t.includes('tabSelected="1"')).map(([n]) => n).join() === 'xl/worksheets/sheet6.xml')
  ok('el filtro de cada hoja abarca sus filas', contenido['xl/worksheets/sheet1.xml'].includes('<autoFilter ref="A1:Q4"/>')
    && contenido['xl/worksheets/sheet3.xml'].includes('<autoFilter ref="A1:Q2"/>')
    && contenido['xl/workbook.xml'].includes("'Clientes mes a mes 3'!$A$1:$Q$2")
    && contenido['xl/workbook.xml'].includes("'Clientes (foto actual)'!$A$1:$N$3"))
  ok('el encabezado queda fijo', contenido['xl/worksheets/sheet1.xml'].includes('state="frozen"'))

  // Leído como lo abriría cualquiera.
  const libro = XLSX.read(zip, { type: 'array', cellNF: true })
  igual('los nombres de las hojas', libro.SheetNames, ['Clientes mes a mes', 'Clientes mes a mes 2', 'Clientes mes a mes 3',
    'Totales por mes', 'Clientes (foto actual)', 'Léeme'])
  const filas = (hoja: string) => XLSX.utils.sheet_to_json<unknown[]>(libro.Sheets[hoja], { header: 1, raw: true, defval: null })
  const h1 = filas('Clientes mes a mes')
  igual('los nombres de las columnas, claros', h1[0], ['N° de cliente (id_cliente)', 'Mes', 'Venta ($)', 'Margen ($)', 'Unidades',
    'Compras (tickets)', 'Días con compra', 'Venta e-commerce ($)', 'Venta Smart ($)', 'Venta marca propia ($)',
    'Sucursal donde más compró', '1ª categoría', 'Venta 1ª categoría ($)', '2ª categoría', 'Venta 2ª categoría ($)',
    '3ª categoría', 'Venta 3ª categoría ($)'])
  igual('cada hoja repite el encabezado', filas('Clientes mes a mes 3')[0], h1[0])
  igual('una fila: los montos como números y las categorías abiertas', h1[1], [900001, 45962, 12500, 3400, 21, 3, 3, 1000, 0, 2500,
    'Sucursal inventada 01', 'Almacén', 6000, 'Bebidas', 4000, 'Lácteos', 2500])
  const ws = libro.Sheets['Clientes mes a mes']
  ok('el mes es una fecha que se ve 2025-11', ws.B2.t === 'n' && ws.B2.z === 'yyyy-mm' && ws.B2.w === '2025-11', JSON.stringify(ws.B2))
  ok('la venta, con separador de miles', ws.C2.t === 'n' && ws.C2.z === '#,##0', JSON.stringify(ws.C2))
  igual('lo negativo es un número; lo que parecía fórmula, texto sin el apóstrofo', h1[2], [900002, 45962, -500, -10, 0, 0, 0, 0, 0, 0,
    '=SUMA(A1)', '-Otros', -5, '@raro', 7, null, null])
  ok('y no es una fórmula', ws.K3.t === 's' && ws.K3.f === undefined)
  igual('las comillas, el punto y coma y sin categorías', h1[3].slice(10), ['La "Barra";', null, null, null, null, null, null])
  const h2 = filas('Clientes mes a mes 2')
  igual('sigue en la hoja 2, con su mes y los textos raros enteros', h2.slice(1).map(f => [f[0], f[1], f[10]]), [
    [900001, 45992, 'Ñandú & <Cía>'], [900002, 45992, 'dos\nrenglones'], [900003, 45992, ' con espacios ']])
  igual('y termina en la 3', filas('Clientes mes a mes 3').slice(1).map(f => [f[0], f[11], f[12], f[13], f[14]]),
    [[900004, 'Almacén', 3000, 'Bebidas', 0]])

  const totales = filas('Totales por mes')
  igual('los totales, con la dimensión en palabras (y un retorno al principio, que no se pierde)', totales, [
    ['Mes', 'Total por', 'Nombre', 'Venta ($)', 'Margen ($)', 'Unidades', 'Compras (tickets)', 'Clientes que compraron'],
    [45962, 'Categoría', 'Almacén', 6000, 1800, 20, 3, 1], [45992, 'Canal', '\rE-commerce', 4000, 1000, 8, 2, 2],
    [45992, 'Marca propia', 'Marca propia', 3500, 900, 7, 3, 2]])
  const foto = filas('Clientes (foto actual)')
  igual('la foto: sus columnas', foto[0], ['N° de cliente (id_cliente)', 'Segmento', 'Riesgo de dejar de comprar (0 a 100)',
    'Venta esperada el mes que viene ($)', 'Venta últimos 12 meses ($)', 'Venta últimos 3 meses ($)',
    'Venta de los 3 meses anteriores ($)', 'Margen últimos 12 meses ($)', 'Compras últimos 12 meses (tickets)',
    'Meses con compra (de los últimos 12)', 'Último mes con compra', 'Sucursal donde más compra', 'Categoría donde más compra',
    'Parte e-commerce (%)'])
  igual('la foto: los dos clientes, sin último mes el que no compró', foto.slice(1), [
    [900001, 'Estable', 12, 9500, 120000, 21500, 20000, 30000, 25, 12, 45992, 'Sucursal inventada 01', 'Almacén', 5],
    [900002, 'Perdido', 100, 0, 500, 0, 0, 100, 1, 1, null, '=SUMA(A1)', null, 0]])

  const leeme = filas('Léeme').map(f => f.filter(v => v !== null))
  const dato = (titulo: string) => leeme.find(f => f[0] === titulo)?.[1]
  igual('Léeme: cuándo se bajó', dato('Descargado'), '9 de diciembre de 2026, 10:41 (hora de Uruguay)')
  igual('Léeme: el filtro elegido', dato('Filtro'), 'Hasta diciembre 2025, desde lo primero que hay cargado (enero 2026 no entra).')
  igual('Léeme: los meses que trae', dato('Meses que trae'), 'De noviembre 2025 a diciembre 2025.')
  igual('Léeme: cada hoja con sus filas', leeme.filter(f => typeof f[2] === 'number').map(f => [f[0], f[2]]), [
    ['Clientes mes a mes', 3], ['Clientes mes a mes 2', 3], ['Clientes mes a mes 3', 1], ['Totales por mes', 3],
    ['Clientes (foto actual)', 2]])
  ok('Léeme: las hojas que siguen dicen de cuál', String(dato('Clientes mes a mes 2')).startsWith('Sigue «Clientes mes a mes»'))
  ok('Léeme: la foto está calculada con todos los meses cargados', String(dato('Clientes (foto actual)'))
    .includes('No sigue el filtro: está calculada con todos los meses cargados, hasta diciembre 2025.'))
  ok('Léeme: qué es cada segmento', dato('Perdido') === 'No compra hace 3 meses o más.')

  console.log('Sin filtro y sin tope chico')
  const todo = await armar({}, servidor({}, 64 * 1024).traer)
  igual('una hoja por tabla', todo.hojas.map(h => h.hoja), ['Clientes mes a mes', 'Totales por mes', 'Clientes (foto actual)', 'Léeme'])
  igual('y el nombre «(todo)»', todo.nombre, 'Clientes VIP (todo).xlsx')

  console.log('Una tabla vacía')
  const vacia = await armar({ desde: '2026-02' }, servidor({
    clientes_mes: () => new Response(COLUMNAS_CLIENTES_MES.join(';') + '\n'),
    dimensiones: () => new Response(COLUMNAS_DIMENSIONES.join(';') + '\n'),
  }).traer)
  const libroVacio = XLSX.read(new Uint8Array(await vacia.blob.arrayBuffer()), { type: 'array' })
  igual('queda la hoja con el encabezado solo', XLSX.utils.sheet_to_json<unknown[]>(libroVacio.Sheets['Clientes mes a mes'], { header: 1 }).length, 1)
  ok('y «Léeme» dice que no trae ningún mes', XLSX.utils.sheet_to_json<unknown[]>(libroVacio.Sheets['Léeme'], { header: 1 })
    .some(f => f[0] === 'Meses que trae' && String(f[1]).startsWith('Ninguno')))
}

async function pruebasDeErrores() {
  console.log('Lo que sale mal')
  const con = (r: () => Response) => servidor({ clientes_mes: r }).traer
  igual('sin conexión', await problemaAl(() => armar({}, async () => { throw new TypeError('Failed to fetch') })),
    { problema: 'sinConexion', detalle: '' })
  igual('se corta a la mitad', await problemaAl(() => armar({}, con(() => new Response(cuerpo(CSV.clientes_mes, 16, 64))))),
    { problema: 'sinConexion', detalle: '' })
  igual('le sacaron el permiso', (await problemaAl(() => armar({}, con(() => new Response('{"detail":"Permiso requerido"}', { status: 403 }))))).problema, 'sinPermiso')
  igual('cuenta externa', (await problemaAl(() => armar({}, con(() => new Response('', { status: 404 }))))).problema, 'sinPermiso')
  igual('venció la sesión', (await problemaAl(() => armar({}, con(() => new Response('', { status: 401 }))))).problema, 'sesion')
  igual('el servidor dice qué', await problemaAl(() => armar({}, con(() => new Response('{"detail":"«hasta» tiene que ser un mes"}', { status: 400 })))),
    { problema: 'servidor', detalle: '«hasta» tiene que ser un mes' })
  igual('el servidor se cae', await problemaAl(() => armar({}, con(() => new Response('<html>', { status: 502 })))),
    { problema: 'servidor', detalle: 'contestó 502' })
  igual('le falta una columna', await problemaAl(() => armar({}, con(() => new Response('id_cliente;mes\n1;2025-12\n')))),
    { problema: 'formato', detalle: 'falta la columna «venta»' })
  igual('una fila cortada', (await problemaAl(() => armar({}, con(() => new Response(CSV.clientes_mes.slice(0, -40)))))).problema, 'formato')
  const c = new AbortController()
  c.abort()
  const cancelado = await problemaAl(() => armar({}, servidor().traer, { senal: c.signal }))
  ok('cancelar no es un error para mostrar', cancelado.problema === 'otroError' && cancelado.detalle.startsWith('AbortError'), cancelado.detalle)
  ok('las columnas del CSV son las que manda el servidor', HOJAS.clientes_mes.columnas.map(x => x.csv).join() === COLUMNAS_CLIENTES_MES.join()
    && HOJAS.dimensiones.columnas.map(x => x.csv).join() === COLUMNAS_DIMENSIONES.join()
    && HOJAS.clientes.columnas.map(x => x.csv).join() === COLUMNAS_CLIENTES.join())
}

async function main() {
  pruebasDeMeses()
  pruebasDelCsv()
  await pruebasDelExcel()
  await pruebasDeErrores()
  if (fallos) {
    console.log(`\n${fallos} prueba(s) fallaron`)
    process.exit(1)
  }
  console.log('\nTodas las pruebas de «Descargar Excel» de Clientes VIP pasaron')
}

main().catch(e => { console.error(e); process.exit(1) })
