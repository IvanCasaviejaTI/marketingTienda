// ---------------------------------------------------------------------------
// Clientes VIP: qué columna del archivo es cada dato.
//
// Ivan (15/12/2026): «lo ideal es que pueda venir alguien con el formato que
// quiera y subir el excel, el csv o lo que sea que tenga… nos complica que
// tenga que pasarte a vos las cosas para que las subas». Cada dato se
// reconoce por los nombres más comunes («Nro. de cliente», «Comprobante»,
// «Importe s/IVA», «Local», «Rubro»…), sin mirar mayúsculas, tildes ni
// abreviaturas. Si hay dos que sirven, gana la más específica («venta neta
// sin iva» antes que «venta») y nunca una venta o un margen con IVA si hay uno
// sin IVA. Si falta un dato o hay dudas, la pantalla muestra las columnas del
// archivo y quien carga elige (components/clientes-vip/ElegirColumnas.tsx);
// el lector (resumen.ts) recibe ese mapa. Todo puro (columnas.test.ts).
// ---------------------------------------------------------------------------

/** Los datos que tienen que estar (con «No la tengo», los que pueden faltar; ver IMPRESCINDIBLES). */
export const COLUMNAS = [
  'id_cliente', 'id_ticket', 'fecha', 'sucursal', 'canal', 'categoria', 'unidades',
  'venta_neta_sin_iva', 'margen_neto_sin_iva',
] as const

/** Los que no son obligatorios pero, si están, dan el detalle para Valentina
 *  (25/11/2026: lo que pidió Emilia). La marca propia tampoco (15/12/2026: el
 *  Excel de noviembre no la trae): sin ella, la venta va a «Sin dato». */
export const OPCIONALES = ['sku', 'producto', 'subcategoria', 'marca', 'marca_propia'] as const

export type Columna = (typeof COLUMNAS)[number]
export type Opcional = (typeof OPCIONALES)[number]
export type Campo = Columna | Opcional

export const CAMPOS: readonly Campo[] = [...COLUMNAS, ...OPCIONALES]

/** Sin estos no hay resumen: no pueden quedar en «No la tengo». Los demás de
 *  COLUMNAS sí: el canal va a «Sin clasificar», la categoría a «Sin
 *  categoría», la sucursal a «Sin sucursal», el margen y las unidades en 0, y
 *  sin ticket una compra es lo que un cliente compró el mismo día, en la misma
 *  sucursal y por el mismo canal (resumen.ts). */
export const IMPRESCINDIBLES: readonly Campo[] = ['id_cliente', 'fecha', 'venta_neta_sin_iva']

/** Para cada dato, la columna elegida (su clave, ver clavesDeColumnas). Sin el dato: «No la tengo». */
export type Mapa = Partial<Record<Campo, string>>

/** Por qué se pregunta un dato aunque se haya encontrado una columna. */
export type Duda = 'empate' | 'conIva' | 'dudosa'

export type ColumnaDelArchivo = { nombre: string; clave: string; ejemplo: string }

/** Lo que el lector le pide a la pantalla cuando no puede seguir solo. */
export type PedidoDeColumnas = {
  /** El CSV del zip o la hoja del Excel ('' si es el archivo suelto). */
  archivo: string
  columnas: ColumnaDelArchivo[]
  /** La mejor suposición, para que la pantalla venga elegida. */
  sugerido: Mapa
  faltan: Campo[]
  dudas: Partial<Record<Campo, Duda>>
  /** No se reconoció ninguna fila como los nombres de las columnas. */
  sinCabecera: boolean
}

/** Cómo se leyó el archivo: para mostrarlo, cambiarlo y acordarse la próxima vez. */
export type Lectura = {
  archivo: string
  columnas: ColumnaDelArchivo[]
  mapa: Mapa
  /** Las claves de la cabecera, juntas: el mismo formato da la misma firma. */
  firma: string
  /** Las eligió alguien (en la pantalla, o las que se acordaba de la vez anterior). */
  elegidas: boolean
  sinCabecera: boolean
}

/**
 * El nombre de una columna como lo busca el lector: sin mayúsculas, sin tildes
 * y con guiones bajos («Venta neta s/IVA» → «venta_neta_sin_iva»,
 * «Categoría» → «categoria», «IdCliente» → «id_cliente»). Así entra el
 * archivo tal como sale del sistema (Ivan, 15/12/2026: «las chicas quisieron
 * subirlo y no pudieron»). Pura.
 */
export function normalizarColumna(nombre: string): string {
  return nombre.replace(/^\uFEFF/, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .replace(/([a-z])([A-Z])/g, '$1_$2').toLowerCase()
    .replace(/\bs\/\s*iva/g, 'sin iva').replace(/\bc\/\s*iva/g, 'con iva').replace(/%/g, ' porcentaje ')
    .replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '')
}

/** La clave de cada columna para el mapa: su nombre normalizado; si se repite,
 *  «venta#2»; si no tiene nombre, «columna_3». Pura. */
export function clavesDeColumnas(nombres: readonly string[]): string[] {
  const vistas = new Map<string, number>()
  return nombres.map((n, k) => {
    const base = normalizarColumna(n) || `columna_${k + 1}`
    const veces = (vistas.get(base) ?? 0) + 1
    vistas.set(base, veces)
    return veces === 1 ? base : `${base}#${veces}`
  })
}

/** Un archivo sin cabecera: cada columna por su lugar («#1», «#2»…). */
export const clavePorPosicion = (k: number) => `#${k + 1}`
export const esPorPosicion = (mapa: Mapa) => Object.values(mapa).some(k => k?.startsWith('#'))

// Los nombres de cada dato, del más específico al más general: si el archivo
// trae dos que sirven, gana el que está antes. Se comparan sin espacios ni
// palabras de relleno («Número de cliente» = «nro cliente» = «NroCliente»).
// Con «?» al final: el nombre puede ser otra cosa (el nombre del cliente, el
// día del mes): se usa, pero se pregunta. La venta y el margen van aparte del
// IVA: «Importe s/IVA» es «importe» sin IVA (ver reconocer).
const NOMBRES: Record<Campo, string[]> = {
  id_cliente: [
    'id cliente', 'nro cliente', 'cod cliente', 'cliente id', 'cliente nro', 'cliente cod', 'id socio', 'nro socio',
    'cod socio', 'socio', 'nro tarjeta', 'tarjeta', 'tarjeta cliente', 'nro tarjeta cliente', 'customer id',
    'cliente?', 'customer?', 'cedula?', 'ci?',
  ],
  id_ticket: [
    'id ticket', 'nro ticket', 'ticket', 'ticket id', 'ticket nro', 'id comprobante', 'nro comprobante', 'comprobante',
    'id factura', 'nro factura', 'factura', 'id transaccion', 'nro transaccion', 'transaccion', 'nro operacion',
    'operacion', 'id venta', 'nro venta', 'nro boleta', 'boleta', 'id pedido', 'nro pedido', 'pedido', 'nro documento',
    'documento', 'receipt', 'transaction id', 'invoice',
  ],
  fecha: [
    'fecha', 'fecha compra', 'fecha venta', 'fecha ticket', 'fecha factura', 'fecha comprobante', 'fecha emision',
    'fecha operacion', 'fecha transaccion', 'fecha pedido', 'fecha hora', 'fecha y hora', 'date', 'dia?', 'day?',
  ],
  sucursal: [
    'sucursal', 'nombre sucursal', 'sucursal nombre', 'local', 'nombre local', 'tienda', 'punto venta', 'pdv', 'store',
    'cod sucursal', 'id sucursal', 'nro sucursal', 'sucursal id', 'cod local', 'nro local',
  ],
  canal: ['canal', 'canal venta', 'canal compra', 'medio venta', 'channel'],
  categoria: ['categoria', 'nombre categoria', 'seccion', 'rubro', 'familia', 'departamento', 'category'],
  unidades: [
    'unidades', 'cantidad', 'cantidad unidades', 'unidades vendidas', 'cantidad vendida', 'qty', 'quantity', 'units',
  ],
  venta_neta_sin_iva: [
    'venta neto', 'importe neto', 'monto neto', 'valor neto', 'venta', 'importe', 'monto', 'total', 'neto', 'subtotal',
    'facturacion', 'facturado', 'valor', 'importe linea', 'total linea', 'net sales', 'sales', 'amount', 'revenue',
  ],
  margen_neto_sin_iva: ['margen neto', 'margen', 'ganancia', 'utilidad', 'contribucion', 'margen bruto', 'margin', 'profit'],
  sku: [
    'sku', 'cod sku', 'id sku', 'cod producto', 'id producto', 'nro producto', 'cod articulo', 'id articulo',
    'nro articulo', 'cod interno', 'ean', 'cod barras', 'plu', 'product id', 'item id', 'cod',
  ],
  producto: [
    'producto', 'descripcion producto', 'nombre producto', 'producto nombre', 'producto descripcion', 'articulo',
    'descripcion articulo', 'nombre articulo', 'descripcion', 'product', 'item',
  ],
  subcategoria: ['subcategoria', 'subseccion', 'subrubro', 'subfamilia', 'subdepartamento', 'subcategory'],
  marca: ['marca', 'nombre marca', 'brand'],
  marca_propia: ['marca propia', 'propia', 'private label'],
}

// Las palabras que se escriben de varias formas, a una sola.
const IGUALES: Record<string, string> = {
  numero: 'nro', num: 'nro', no: 'nro', n: 'nro', nr: 'nro', number: 'nro',
  codigo: 'cod', code: 'cod',
  cant: 'cantidad', ctd: 'cantidad', cantidades: 'cantidad',
  neta: 'neto', net: 'neto',
  ventas: 'venta', vta: 'venta', vtas: 'venta',
  importes: 'importe', montos: 'monto',
  desc: 'descripcion', descrip: 'descripcion',
  cat: 'categoria', categorias: 'categoria', subcat: 'subcategoria', subcategorias: 'subcategoria',
  suc: 'sucursal', sucursales: 'sucursal',
  prod: 'producto', productos: 'producto', art: 'articulo', articulos: 'articulo',
  unid: 'unidades', uds: 'unidades', un: 'unidades', unidad: 'unidades',
  fec: 'fecha', fch: 'fecha',
  cli: 'cliente', clte: 'cliente', clientes: 'cliente',
  tkt: 'ticket', tk: 'ticket', tickets: 'ticket', tique: 'ticket', tiquet: 'ticket',
  fact: 'factura', fac: 'factura', cbte: 'comprobante', cpte: 'comprobante', comprob: 'comprobante',
  trans: 'transaccion', transac: 'transaccion', trx: 'transaccion',
  mgn: 'margen', pto: 'punto', secc: 'seccion', depto: 'departamento', dpto: 'departamento', fam: 'familia',
  oper: 'operacion', doc: 'documento', tarj: 'tarjeta',
}
// Las que no dicen nada del dato («Fecha de la venta», «Venta en pesos»).
const RELLENO = new Set(['de', 'del', 'la', 'el', 'los', 'las', 'en', 'por', 'al', 'es', 'u', 'uyu', 'uy', 'pesos', 'peso',
  'mn', 'usd', 'dolares'])
// «Venta total» es «venta»; «Total», solo, se queda.
const TOTAL = new Set(['total', 'totales'])
const PORCENTAJE = new Set(['porcentaje', 'pct', 'porc', 'porcentual'])

type Iva = 'sin' | 'nada' | 'con'

/** Si el nombre dice sin IVA o con IVA, y las palabras que quedan sin eso. */
function sinElIva(palabras: readonly string[]): { iva: Iva; resto: string[] } {
  let iva: Iva = 'nada'
  const resto: string[] = []
  for (let k = 0; k < palabras.length; k++) {
    const p = palabras[k]
    const antes = palabras[k - 1]
    const despues = palabras[k + 1]
    if (p === 'siniva' || p === 'siva') { iva = 'sin'; continue }
    if (p === 'coniva' || p === 'civa') { iva = 'con'; continue }
    if ((p === 'impuestos' || p === 'impuesto' || p === 'imp') && (antes === 'sin' || antes === 'con')) {
      iva = antes
      resto.pop()
      continue
    }
    if (p !== 'iva') { resto.push(p); continue }
    if (antes === 'sin' || antes === 's' || antes === 'excl' || antes === 'ex' || antes === 'sn') { iva = 'sin'; resto.pop() }
    else if (antes === 'de' && (palabras[k - 2] === 'neto' || palabras[k - 2] === 'neta')) { iva = 'sin'; resto.pop() } // «neto de IVA»
    else if (antes === 'con' || antes === 'c' || antes === 'incl' || antes === 'inc' || antes === 'mas') { iva = 'con'; resto.pop() }
    else if (despues === 'incluido' || despues === 'incluida' || despues === 'incl' || despues === 'inc') { iva = 'con'; k++ }
    else iva = 'con' // «Venta IVA»: no se sabe; que no le gane a una que no lo dice
  }
  return { iva, resto }
}

function claveDePalabras(palabras: readonly string[]): string {
  const p = palabras.map(x => IGUALES[x] ?? x).filter(x => !RELLENO.has(x))
  const sinTotal = p.filter(x => !TOTAL.has(x))
  return (sinTotal.length ? sinTotal : p).join('')
}

type Conocido = { campo: Campo; rango: number; dudosa: boolean }

const CONOCIDOS = new Map<string, Conocido>()
for (const campo of CAMPOS) {
  NOMBRES[campo].forEach((nombre, rango) => {
    const clave = claveDePalabras(normalizarColumna(nombre.replace('?', '')).split('_'))
    if (!CONOCIDOS.has(clave)) CONOCIDOS.set(clave, { campo, rango, dudosa: nombre.endsWith('?') })
  })
}

/** Los nombres que quedaron en dos datos a la vez (tiene que estar vacío; lo mira columnas.test.ts). */
export function nombresRepetidos(): string[] {
  const visto = new Map<string, Campo>()
  const repetidos: string[] = []
  for (const campo of CAMPOS) {
    for (const nombre of NOMBRES[campo]) {
      const clave = claveDePalabras(normalizarColumna(nombre.replace('?', '')).split('_'))
      const otro = visto.get(clave)
      if (otro && otro !== campo) repetidos.push(`${nombre} (${otro} y ${campo})`)
      visto.set(clave, campo)
    }
  }
  return repetidos
}

/** Qué dato es una columna por su nombre, y cuánto lo es: `orden` más bajo gana. Pura. */
export function reconocer(nombre: string): { campo: Campo; orden: number; dudosa: boolean; conIva: boolean } | null {
  const todas = normalizarColumna(nombre).split('_').filter(Boolean)
  const { iva, resto } = sinElIva(todas)
  const porcentaje = todas.some(p => PORCENTAJE.has(p))
  // Primero el nombre entero; si no, sin lo que esté entre paréntesis («Fecha (dd/mm/aaaa)»).
  let c = CONOCIDOS.get(claveDePalabras(resto))
  if (!c) {
    const afuera = sinElIva(normalizarColumna(nombre.replace(/\([^)]*\)|\[[^\]]*\]/g, ' ')).split('_').filter(Boolean)).resto
    if (afuera.length) c = CONOCIDOS.get(claveDePalabras(afuera))
  }
  if (!c) return null
  const plata = c.campo === 'venta_neta_sin_iva' || c.campo === 'margen_neto_sin_iva'
  // Un porcentaje («Margen %») no es la plata ni las unidades.
  if (porcentaje && (plata || c.campo === 'unidades')) return null
  if (!plata) return { campo: c.campo, orden: c.rango, dudosa: c.dudosa, conIva: false }
  // Sin IVA, después lo que no dice nada y al final con IVA: nunca una con IVA si hay una sin.
  const orden = (iva === 'sin' ? 0 : iva === 'nada' ? 1 : 2) * 100 + c.rango
  // Una venta que no dice «sin IVA» ni «neta» puede tener IVA: se pregunta.
  const dudosa = c.campo === 'venta_neta_sin_iva' && iva === 'nada' && !claveDePalabras(resto).includes('neto')
  return { campo: c.campo, orden, dudosa, conIva: iva === 'con' }
}

export type Adivinanza = {
  mapa: Mapa
  /** Los de COLUMNAS que no están. */
  faltan: Columna[]
  dudas: Partial<Record<Campo, Duda>>
  /** Cuántos datos se reconocieron: con dos o más, la fila es la de los nombres de las columnas. */
  reconocidas: number
}

/** La mejor suposición de qué columna es cada dato, con lo que falta y lo que da dudas. Pura. */
export function adivinarColumnas(nombres: readonly string[]): Adivinanza {
  const claves = clavesDeColumnas(nombres)
  const mejor = new Map<Campo, { k: number; orden: number; dudosa: boolean; conIva: boolean; empate: boolean }>()
  nombres.forEach((nombre, k) => {
    const r = reconocer(nombre)
    if (!r) return
    const m = mejor.get(r.campo)
    if (!m || r.orden < m.orden) mejor.set(r.campo, { k, ...r, empate: false })
    else if (r.orden === m.orden) m.empate = true
  })
  const mapa: Mapa = {}
  const dudas: Partial<Record<Campo, Duda>> = {}
  for (const [campo, m] of mejor) {
    mapa[campo] = claves[m.k]
    if (!(COLUMNAS as readonly Campo[]).includes(campo)) continue
    if (m.empate) dudas[campo] = 'empate'
    else if (m.conIva) dudas[campo] = 'conIva'
    else if (m.dudosa) dudas[campo] = 'dudosa'
  }
  return { mapa, faltan: COLUMNAS.filter(c => !mapa[c]), dudas, reconocidas: mejor.size }
}

/** Si hay que preguntarle a quien carga: falta un dato de COLUMNAS o hay dudas. */
export function hayQuePreguntar(a: Adivinanza): boolean {
  return a.faltan.length > 0 || Object.keys(a.dudas).length > 0
}
