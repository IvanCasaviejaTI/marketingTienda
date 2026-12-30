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
 *  Excel de noviembre no la trae): sin ella, la venta va a «Sin dato». El costo
 *  de la línea (etapa 5): si el archivo no trae el margen pero trae el costo,
 *  margen = venta − costo (solo con nombres exactos: «Costo», «Costo neto sin
 *  IVA», «Costo de venta», «CMV»; uno con IVA o por unidad no se toma solo). La
 *  cédula (etapa 6): solo para cruzar con Salesforce (ver ALIAS). La promoción
 *  de la línea (Ecosistema, etapa 4, 30/12/2026): cuál es («Promoción»), su
 *  descuento en pesos («Descuento», «Monto descuento») o en % («% descuento»):
 *  con cualquiera de las tres se sabe qué líneas fueron con promoción (ver
 *  esConPromocion en resumen.ts). */
export const OPCIONALES = [
  'sku', 'producto', 'subcategoria', 'marca', 'marca_propia', 'costo', 'cedula', 'promocion', 'descuento', 'descuento_pct',
] as const

/** Las columnas de la promoción de la línea: con alguna, el archivo trae la promoción. */
export const DE_LA_PROMOCION = ['promocion', 'descuento', 'descuento_pct'] as const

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

/** Si la venta es con o sin IVA, por el nombre de su columna y las otras del archivo. */
export type IvaDeLaVenta = 'sin' | 'con' | 'noDice'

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
  /** De qué columna sale la venta y si es con o sin IVA (la pantalla lo dice antes de cargar). */
  venta: { columna: string; iva: IvaDeLaVenta } | null
}

/** El mapa para acordarse la próxima vez que venga el mismo formato: solo si lo eligió quien carga,
 *  las columnas tienen nombre y con él entró alguna compra (con ninguna, seguro está mal). Pura. */
export function paraRecordar(lectura: Lectura | null, compras: number): { firma: string; mapa: Mapa } | null {
  if (!lectura || !lectura.elegidas || lectura.sinCabecera || compras <= 0) return null
  return { firma: lectura.firma, mapa: lectura.mapa }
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
// día del mes, el departamento del país): se usa, pero se pregunta. La venta y
// el margen van aparte del IVA: «Importe s/IVA» es «importe» sin IVA (ver
// reconocer). Lo que adivinaba mal sin preguntar (revisión del 15/12/2026):
// «Tarjeta» sola es la de pago (VISA, OCA), no el cliente; «Documento» puede
// ser la cédula del cliente, no el ticket; «Departamento», Montevideo o
// Canelones; y «Neto» o «Subtotal» le ganan a «Total» (que suele traer IVA).
const NOMBRES: Record<Campo, string[]> = {
  id_cliente: [
    'id cliente', 'nro cliente', 'cod cliente', 'cliente id', 'cliente nro', 'cliente cod', 'id socio', 'nro socio',
    'cod socio', 'socio', 'tarjeta cliente', 'nro tarjeta cliente', 'customer id',
    'nro tarjeta?', 'cliente?', 'customer?',
  ],
  id_ticket: [
    'id ticket', 'nro ticket', 'ticket', 'ticket id', 'ticket nro', 'id comprobante', 'nro comprobante', 'comprobante',
    'id factura', 'nro factura', 'factura', 'id transaccion', 'nro transaccion', 'transaccion', 'nro operacion',
    'operacion', 'id venta', 'nro venta', 'nro boleta', 'boleta', 'id pedido', 'nro pedido', 'pedido',
    'receipt', 'transaction id', 'invoice', 'nro documento?',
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
  categoria: ['categoria', 'nombre categoria', 'seccion', 'rubro', 'familia', 'category', 'departamento?'],
  unidades: [
    'unidades', 'cantidad', 'cantidad unidades', 'unidades vendidas', 'cantidad vendida', 'qty', 'quantity', 'units',
  ],
  venta_neta_sin_iva: [
    'venta neto', 'importe neto', 'monto neto', 'valor neto', 'neto', 'venta', 'importe', 'monto', 'subtotal', 'total',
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
  marca_propia: ['marca propia', 'es marca propia', 'propia', 'private label'],
  // Etapa 6 (#16): la cédula de cada cliente, opcional, solo para cruzar con Salesforce (el servidor la pasa a HMAC
  // al recibirla y no la guarda). Antes «Cédula» era un nombre dudoso del cliente: ahora es este dato.
  cedula: ['cedula', 'nro cedula', 'cedula identidad', 'ci', 'documento identidad', 'nro documento identidad'],
  // El costo de la línea, solo con estos nombres (sin IVA o sin decirlo): «Costo unitario» o «Costo de envío» no.
  costo: ['costo neto', 'costo', 'costo de venta', 'costo venta', 'cmv', 'costo mercaderia vendida'],
  // Ecosistema, etapa 4: la promoción de la línea. «Precio promoción» o «Venta promoción» no (son otra cosa).
  promocion: [
    'promocion', 'nombre promocion', 'cod promocion', 'id promocion', 'tipo promocion', 'descripcion promocion',
    'promocion aplicada', 'con promocion', 'en promocion', 'es promocion', 'promotion',
  ],
  // El descuento de la línea, en pesos (con IVA o sin decirlo, como el costo: se prefiere el sin IVA).
  descuento: [
    'descuento', 'monto descuento', 'importe descuento', 'valor descuento', 'descuento neto', 'descuento promocion',
    'discount',
  ],
  // El descuento en % («% descuento», «Descuento %», «Descuento (%)»): dice qué líneas fueron con promoción, no los pesos.
  descuento_pct: ['porcentaje descuento', 'descuento porcentaje', 'tasa descuento', 'descuento promocion porcentaje'],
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
  promo: 'promocion', promos: 'promocion', promociones: 'promocion', descuentos: 'descuento', dto: 'descuento',
  dcto: 'descuento', pct: 'porcentaje', porc: 'porcentaje',
}
// Las que no dicen nada del dato («Fecha de la venta», «Venta en pesos»). «es» no: «Es socio» es un sí o no.
const RELLENO = new Set(['de', 'del', 'la', 'el', 'los', 'las', 'en', 'por', 'al', 'u', 'uyu', 'uy', 'pesos', 'peso',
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

/** Lo que dicen las otras columnas del archivo sobre el IVA de la venta: si hay una del IVA o un «Total». */
export type Contexto = { hayIva: boolean; hayTotal: boolean }

// Lo que puede acompañar a «IVA» en el nombre de la columna del impuesto («Monto IVA», «IVA 22%»).
const DEL_IVA = new Set(['importe', 'monto', 'valor', 'total', 'totales', 'tasa', 'impuesto', 'imp'])

function palabrasDe(nombre: string): string[] {
  return normalizarColumna(nombre).split('_').filter(Boolean)
}

/** Si es la columna del IVA («IVA», «Monto IVA», «IVA 22%»): no es la venta ni el margen. Pura. */
export function esColumnaDeIva(nombre: string): boolean {
  const p = palabrasDe(nombre).filter(x => !RELLENO.has(x) && !PORCENTAJE.has(x) && !/^\d+$/.test(x))
  return p.includes('iva') && p.every(x => x === 'iva' || DEL_IVA.has(x))
}

/** Lo que dicen todas las columnas del archivo sobre el IVA de la venta. Pura. */
export function contextoDe(nombres: readonly string[]): Contexto {
  let hayIva = false
  let hayTotal = false
  for (const n of nombres) {
    if (esColumnaDeIva(n)) hayIva = true
    else if (palabrasDe(n).some(p => TOTAL.has(p))) hayTotal = true
  }
  return { hayIva, hayTotal }
}

/** El IVA de una venta que su nombre no lo dice: «Neto» es sin IVA; «Subtotal» también si hay un
 *  «Total» o una columna del IVA; «Total», con una columna del IVA al lado, es con IVA. */
function ivaEnContexto(todas: readonly string[], ctx: Contexto | undefined): 'sin' | 'nada' | 'con' {
  if (todas.some(p => p === 'neto' || p === 'neta' || p === 'net')) return 'sin'
  if (!ctx) return 'nada'
  if (todas.includes('subtotal') && (ctx.hayIva || ctx.hayTotal)) return 'sin'
  if (todas.some(p => TOTAL.has(p)) && ctx.hayIva) return 'con'
  return 'nada'
}

/** Si la venta de esa columna es con o sin IVA, por su nombre y los de las demás. Pura. */
export function ivaDeLaVenta(nombres: readonly string[], k: number): IvaDeLaVenta {
  const todas = palabrasDe(nombres[k] ?? '')
  const { iva } = sinElIva(todas)
  const final = iva !== 'nada' ? iva : ivaEnContexto(todas, contextoDe(nombres))
  return final === 'nada' ? 'noDice' : final
}

/**
 * Qué dato es una columna por su nombre, y cuánto lo es: `orden` más bajo gana.
 * `ctx`: lo que dicen las otras columnas del archivo del IVA (ver contextoDe). Pura.
 */
export function reconocer(nombre: string, ctx?: Contexto): { campo: Campo; orden: number; dudosa: boolean; conIva: boolean } | null {
  if (esColumnaDeIva(nombre)) return null
  const todas = palabrasDe(nombre)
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
  // Un porcentaje («Margen %», «Costo %») no es la plata ni las unidades.
  if (porcentaje && (plata || c.campo === 'unidades' || c.campo === 'costo')) return null
  // El costo con IVA no se toma solo (el margen saldría mal): se elige a mano si hace falta.
  if (c.campo === 'costo') return iva === 'con' ? null : { campo: c.campo, orden: (iva === 'sin' ? 0 : 1) * 100 + c.rango, dudosa: false, conIva: false }
  // El descuento de la línea (Ecosistema, etapa 4): con «%» es el porcentaje; el monto, mejor sin IVA (si hay dos).
  if (c.campo === 'descuento' && porcentaje) return { campo: 'descuento_pct', orden: 100 + c.rango, dudosa: false, conIva: false }
  if (c.campo === 'descuento') {
    return { campo: c.campo, orden: (iva === 'sin' ? 0 : iva === 'nada' ? 1 : 2) * 100 + c.rango, dudosa: false, conIva: false }
  }
  if (!plata) return { campo: c.campo, orden: c.rango, dudosa: c.dudosa, conIva: false }
  if (c.campo === 'margen_neto_sin_iva') {
    return { campo: c.campo, orden: (iva === 'sin' ? 0 : iva === 'nada' ? 1 : 2) * 100 + c.rango, dudosa: false, conIva: iva === 'con' }
  }
  // La venta: sin IVA dicho en el nombre, sin IVA por lo que es («Neto», «Subtotal» al lado de un
  // «Total»), lo que no dice nada y al final con IVA: nunca una con IVA si hay una sin.
  const final = iva !== 'nada' ? iva : ivaEnContexto(todas, ctx)
  const nivel = iva === 'sin' ? 0 : final === 'sin' ? 1 : final === 'nada' ? 2 : 3
  // Una venta que no dice si tiene IVA puede tenerlo: se pregunta.
  return { campo: c.campo, orden: nivel * 100 + c.rango, dudosa: final === 'nada', conIva: final === 'con' }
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
  const ctx = contextoDe(nombres)
  const mejor = new Map<Campo, { k: number; orden: number; dudosa: boolean; conIva: boolean; empate: boolean }>()
  nombres.forEach((nombre, k) => {
    const r = reconocer(nombre, ctx)
    if (!r) return
    const m = mejor.get(r.campo)
    if (!m || r.orden < m.orden) mejor.set(r.campo, { k, ...r, empate: false })
    else if (r.orden === m.orden) m.empate = true
  })
  // Un archivo que identifica al cliente solo con «Cédula» o «CI» (sin otra columna de cliente): como antes de la
  // etapa 6, esa columna es el número de cliente, dudoso (se pregunta), y no la cédula para Salesforce.
  const ced = mejor.get('cedula')
  if (ced && !mejor.has('id_cliente')) {
    mejor.delete('cedula')
    mejor.set('id_cliente', { ...ced, dudosa: true, conIva: false, empate: false })
  }
  const mapa: Mapa = {}
  const dudas: Partial<Record<Campo, Duda>> = {}
  for (const [campo, m] of mejor) {
    mapa[campo] = claves[m.k]
    if (!(COLUMNAS as readonly Campo[]).includes(campo)) continue
    if (m.empate) dudas[campo] = 'empate'
    else if (m.conIva) dudas[campo] = 'conIva'
    else if (m.dudosa) dudas[campo] = 'dudosa'
  }
  // El margen falta aunque esté la columna del costo: se le pregunta a quien carga como siempre (el costo puede ser
  // el de una unidad, y el margen del mes es el del tablero). Si dice «No la tengo», el costo de la línea va sugerido.
  return { mapa, faltan: COLUMNAS.filter(c => !mapa[c]), dudas, reconocidas: mejor.size }
}

/** Si hay que preguntarle a quien carga: falta un dato de COLUMNAS o hay dudas. */
export function hayQuePreguntar(a: Adivinanza): boolean {
  return a.faltan.length > 0 || Object.keys(a.dudas).length > 0
}
