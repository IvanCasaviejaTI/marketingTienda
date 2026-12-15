// ---------------------------------------------------------------------------
// Clientes VIP: el resumen que arma el navegador con el archivo del mes.
//
// Ivan (25/11/2026): "cargar el excel que pesa 500mb espero no sea necesario".
// No lo es: el CSV (una fila por línea de ticket, 14 millones de filas en
// 2026) se lee acá de a pedazos y se sube solo una fila por cliente y por mes
// (~120.000 por año) y los totales del mes por categoría, sucursal, canal y
// marca propia. El archivo nunca sale de la PC. Lo usa lector.worker.ts; el
// servidor lo recibe en backend/app/api/routes/clientes_vip.py.
//
// Supone lo que muestran los archivos: separado por ";", las filas de un
// mismo ticket vienen juntas (así se cuentan los tickets sin guardarlos) y los
// números con punto decimal (si viene coma, también se lee).
// ---------------------------------------------------------------------------

/** [id_cliente, "AAAA-MM", venta, margen, unidades, tickets, dias, venta_ecommerce,
 *  venta_smart, venta_marca_propia, sucursal, categorias] — el orden que espera el servidor. */
export type FilaResumen = [number, string, number, number, number, number, number, number, number, number, string | null, string | null]

export type Dimension = 'categoria' | 'sucursal' | 'canal' | 'marca_propia'

export type TotalDelMes = {
  mes: string; dimension: Dimension; valor: string
  venta: number; margen: number; unidades: number; tickets: number; clientes: number
}

/** Por qué una fila del archivo no se tiene en cuenta. */
export type Motivo = 'sinCliente' | 'sinFecha' | 'fechaIlegible' | 'mesInexistente' | 'fechaVieja' | 'fechaFutura'

/** Una fila que no entra: su número como lo muestra Excel (la cabecera es la 1),
 *  de qué CSV del zip es ('' si se cargó el CSV suelto), por qué y qué decía. */
export type FilaDescartada = { fila: number; archivo: string; motivo: Motivo; dato: string }

export type Resumen = {
  filas: FilaResumen[]
  dimensiones: TotalDelMes[]
  meses: string[]
  filasArchivo: number
  descartadas: number
  /** Las primeras que no entran, para que quien carga sepa cuál corregir. */
  primerasDescartadas: FilaDescartada[]
  clientes: number
  venta: number
}

export const COLUMNAS = [
  'id_cliente', 'id_ticket', 'fecha', 'sucursal', 'canal', 'categoria', 'unidades',
  'venta_neta_sin_iva', 'margen_neto_sin_iva',
] as const

type Columna = (typeof COLUMNAS)[number]

/** Columnas que no son obligatorias pero, si están, dan el detalle para
 *  Valentina (25/11/2026: lo que pidió Emilia). La marca propia tampoco es
 *  obligatoria (15/12/2026: el Excel de noviembre no la trae): sin ella, la
 *  venta va a «Sin dato». */
const OPCIONALES = ['sku', 'producto', 'subcategoria', 'marca', 'marca_propia'] as const
type Opcional = (typeof OPCIONALES)[number]

/** Las tablas de detalle que van comprimidas a Valentina. */
export const DETALLES = ['cliente_mes_categoria', 'cliente_subcategoria', 'producto_mes', 'productos'] as const
export type NombreDetalle = (typeof DETALLES)[number]

const CANALES = ['Tienda Inglesa', 'E-commerce', 'Smart', 'Sin clasificar'] as const
const MAX_CATEGORIAS = 64
const MAX_MESES = 31 // los meses de un archivo, como bits
const DESCARTADAS_A_MOSTRAR = 5

type Acum = {
  cliente: number; mes: string
  venta: number; margen: number; unidades: number; tickets: number; dias: number
  canal: Float64Array // venta por canal (CANALES; lo que no está, en "Sin clasificar")
  mp: Float64Array // venta: [marca propia, otras marcas, sin dato]
  sucursal: Map<string, number>
  categoria: Float32Array
  catUnidades: Float32Array
  catTickets: Uint16Array // en cuántos tickets del mes compró algo de cada categoría
}

type AcumDim = { venta: number; margen: number; unidades: number; tickets: number; ultimoTicket: string }
type AcumSub = { cliente: number; cat: number; sub: string; meses: number; venta: number; unidades: number }
type AcumSku = { venta: number; unidades: number; tickets: number; ultimoTicket: string }

export class ArchivoInvalido extends Error {}

/**
 * El nombre de una columna como lo busca el lector: sin mayúsculas, sin tildes
 * y con guiones bajos («Venta neta s/IVA» → «venta_neta_sin_iva»,
 * «Categoría» → «categoria»). Así entra el archivo tal como sale del sistema
 * (Ivan, 15/12/2026: «las chicas quisieron subirlo y no pudieron»). Pura.
 */
export function normalizarColumna(nombre: string): string {
  return nombre.replace(/^\uFEFF/, '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
    .replace(/s\/\s*iva/g, 'sin iva').replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '')
}

export function numero(texto: string | undefined): number {
  if (!texto) return 0
  let t = texto.trim()
  if (t.includes(',') && !t.includes('.')) t = t.replace(',', '.')
  const n = Number(t)
  return Number.isFinite(n) ? n : 0
}

/** "2026-03-14…" o "14/03/2026" → "2026-03"; null si no es una fecha. */
export function mesDe(fecha: string | undefined): string | null {
  const f = (fecha ?? '').trim()
  let m = /^(\d{4})-(\d{2})/.exec(f)
  if (m) return `${m[1]}-${m[2]}`
  m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})/.exec(f)
  if (m) return `${m[3]}-${m[2].padStart(2, '0')}`
  return null
}

/** Por qué un mes ("AAAA-MM") no puede ser el de una compra; null si puede.
 *  Es lo que acepta el servidor (`mes_de` y `meses_de_carga` en
 *  backend/app/services/clientes_vip.py): de enero de 2000 al mes en curso.
 *  Una fila de «30/13/2019» hacía rebotar el archivo entero sin decir cuál
 *  era (H-088, 26/11/2026); un año mal tipeado (2062) pasaba a ser «el último
 *  mes» y cambiaba el segmento de todos los clientes. */
export function problemaDelMes(mes: string, mesActual: string): Motivo | null {
  const m = Number(mes.slice(5, 7))
  if (m < 1 || m > 12) return 'mesInexistente'
  if (mes < '2000-01') return 'fechaVieja'
  if (mes > mesActual) return 'fechaFutura'
  return null
}

function diaDe(fecha: string): number {
  const m = /^\d{4}-\d{2}-(\d{2})/.exec(fecha) ?? /^(\d{1,2})\//.exec(fecha)
  const d = m ? Number(m[1]) : 0
  return d >= 1 && d <= 31 ? d : 0
}

function contarBits(n: number): number {
  let c = 0
  for (let x = n >>> 0; x; x &= x - 1) c++
  return c
}

/** Cómo puede venir escrito cada canal (15/12/2026: el Excel trae «Salón» y «Ecommerce»). */
const NOMBRES_DE_CANAL: Record<string, number> = {
  tiendainglesa: 0, salon: 0, tienda: 0, local: 0, fisico: 0,
  ecommerce: 1, web: 1, online: 1, tiendaonline: 1,
  smart: 2,
}

function canalDe(texto: string): number {
  const i = (CANALES as readonly string[]).indexOf(texto.trim())
  if (i >= 0) return i
  const clave = texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z]/g, '')
  return NOMBRES_DE_CANAL[clave] ?? 3
}

function marcaPropia(texto: string): 0 | 1 | 2 {
  const t = texto.trim().toLowerCase()
  if (t === 'si' || t === 'sí' || t === 's' || t === 'true' || t === '1') return 0
  if (t === 'no' || t === 'n' || t === 'false' || t === '0') return 1
  return 2
}

const NOMBRE_MP = ['Marca propia', 'Otras marcas', 'Sin dato']

/** Una copia del texto que no depende del pedazo del archivo de donde salió.
 *  Los textos que salen de split/slice/trim siguen apuntando al pedazo entero
 *  (decenas de KB): guardar 700.000 de esos retenía el archivo entero en memoria
 *  (2 GB con el de 2026). Se copia una sola vez cada texto distinto. */
function copia(t: string): string {
  return (' ' + t).slice(1)
}

export class Resumidor {
  private idx: Record<Columna, number> | null = null
  private resto = ''
  private ultimoTicket = ''
  private porClienteMes = new Map<string, Acum>()
  private dims = new Map<string, AcumDim>()
  private categorias: string[] = []
  private idxCategoria = new Map<string, number>()
  // El detalle para Valentina (si el archivo trae las columnas opcionales)
  private opc: Partial<Record<Opcional, number>> = {}
  private mascaraTicket = [0, 0] // las categorías ya vistas en el ticket actual (64 bits en dos)
  private meses: string[] = []
  private idxMes = new Map<string, number>()
  private porClienteSub = new Map<string, AcumSub>()
  private porSkuMes = new Map<string, AcumSku>()
  private productos = new Map<string, [string, string, string, string, string]>()
  private textos = new Map<string, string>()
  // Para decir qué filas no entran, dónde están y por qué
  private readonly mesActual: string
  private archivo = ''
  private lineaDelArchivo = 0
  private primerasDescartadas: FilaDescartada[] = []
  filasArchivo = 0
  descartadas = 0

  /** `hoy` dice qué meses todavía no llegaron (en las pruebas, una fecha fija). */
  constructor(hoy: Date = new Date()) {
    this.mesActual = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, '0')}`
  }

  /** Cada CSV trae su propia primera fila con los nombres de las columnas.
   *  `nombre` es el del CSV adentro del zip, para decir de cuál es una fila. */
  nuevoArchivo(nombre = ''): void {
    if (this.resto) this.linea(this.resto)
    this.resto = ''
    this.idx = null
    this.archivo = nombre
    this.lineaDelArchivo = 0
  }

  /** Una hoja de Excel que sigue a la anterior, sin cabecera (las mismas columnas): solo cambia de
   *  dónde son las filas, para decir cuál no entra (xlsx.ts). */
  continuarEn(nombre: string): void {
    if (this.resto) this.linea(this.resto)
    this.resto = ''
    this.archivo = nombre
    this.lineaDelArchivo = 0
  }

  agregarTexto(texto: string): void {
    const todo = this.resto + texto
    const lineas = todo.split('\n')
    this.resto = lineas.pop() ?? ''
    for (const l of lineas) this.linea(l)
  }

  private cabecera(linea: string): void {
    const nombres = linea.split(';').map(normalizarColumna)
    const faltan = COLUMNAS.filter(c => !nombres.includes(c))
    if (faltan.length) {
      throw new ArchivoInvalido(
        `Al archivo le faltan columnas: ${faltan.join(', ')}. Tiene que ser el Excel o el CSV de compras de los clientes VIP (el CSV, separado por punto y coma).`,
      )
    }
    this.idx = Object.fromEntries(COLUMNAS.map(c => [c, nombres.indexOf(c)])) as Record<Columna, number>
    this.opc = {}
    for (const c of OPCIONALES) if (nombres.includes(c)) this.opc[c] = nombres.indexOf(c)
  }

  private unico(t: string): string {
    let u = this.textos.get(t)
    if (u === undefined) {
      u = copia(t)
      this.textos.set(u, u)
    }
    return u
  }

  private indiceMes(mes: string): number {
    let i = this.idxMes.get(mes)
    if (i === undefined) {
      i = this.meses.length
      this.meses.push(mes)
      this.idxMes.set(mes, i)
    }
    return i
  }

  private indiceCategoria(nombre: string): number {
    let i = this.idxCategoria.get(nombre)
    if (i === undefined) {
      if (this.categorias.length >= MAX_CATEGORIAS - 1) {
        i = MAX_CATEGORIAS - 1
        this.categorias[i] = 'Otras'
      } else {
        i = this.categorias.length
        this.categorias.push(nombre)
      }
      this.idxCategoria.set(nombre, i)
    }
    return i
  }

  /** Subcategoría por cliente (con los meses en que la compró), producto por mes y el catálogo. */
  private sumarDetalle(c: string[], cliente: number, mes: string, ic: number, ticket: string,
                       venta: number, unidades: number, mp: 0 | 1 | 2) {
    const o = this.opc
    if (o.subcategoria !== undefined) {
      const sub = this.unico(((c[o.subcategoria] ?? '').trim() || 'Sin subcategoría').slice(0, 120))
      const clave = `${cliente}|${ic}|${sub}`
      let s = this.porClienteSub.get(clave)
      if (!s) {
        s = { cliente, cat: ic, sub, meses: 0, venta: 0, unidades: 0 }
        this.porClienteSub.set(clave, s)
      }
      const im = this.indiceMes(mes)
      if (im < MAX_MESES) s.meses |= 1 << im
      s.venta += venta
      s.unidades += unidades
    }
    if (o.sku !== undefined) {
      const sku = this.unico((c[o.sku] ?? '').trim())
      if (!sku) return
      const clave = `${sku}|${mes}`
      let k = this.porSkuMes.get(clave)
      if (!k) {
        k = { venta: 0, unidades: 0, tickets: 0, ultimoTicket: '' }
        this.porSkuMes.set(clave, k)
      }
      k.venta += venta
      k.unidades += unidades
      if (k.ultimoTicket !== ticket) {
        k.tickets++
        k.ultimoTicket = ticket
      }
      if (!this.productos.has(sku)) {
        const t = (j: number | undefined) => (j === undefined ? '' : this.unico((c[j] ?? '').trim().slice(0, 160)))
        this.productos.set(sku, [t(o.producto), this.categorias[ic] ?? '', t(o.subcategoria), t(o.marca), NOMBRE_MP[mp]])
      }
    }
  }

  /** Si esta tabla de detalle tiene algo (depende de las columnas del archivo). */
  tieneDetalle(nombre: NombreDetalle): boolean {
    if (nombre === 'cliente_mes_categoria') return this.porClienteMes.size > 0
    if (nombre === 'cliente_subcategoria') return this.porClienteSub.size > 0
    return this.porSkuMes.size > 0
  }

  /** Las filas de una tabla de detalle en CSV (separado por ;), empezando por la cabecera. */
  *lineasDeDetalle(nombre: NombreDetalle): Generator<string> {
    const limpio = (t: string) => (/[;"\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t)
    if (nombre === 'cliente_mes_categoria') {
      yield 'id_cliente;mes;categoria;venta;unidades;tickets'
      for (const a of this.porClienteMes.values()) {
        for (let k = 0; k < a.categoria.length; k++) {
          if (!a.catTickets[k] && !a.categoria[k]) continue
          yield `${a.cliente};${a.mes};${limpio(this.categorias[k] ?? 'Otras')};${Math.round(a.categoria[k])};${Math.round(a.catUnidades[k] * 100) / 100};${a.catTickets[k]}`
        }
      }
    } else if (nombre === 'cliente_subcategoria') {
      yield 'id_cliente;categoria;subcategoria;meses;venta;unidades'
      for (const s of this.porClienteSub.values()) {
        const meses = this.meses.filter((_, i) => s.meses & (1 << i)).sort().join('|')
        yield `${s.cliente};${limpio(this.categorias[s.cat] ?? 'Otras')};${limpio(s.sub)};${meses};${Math.round(s.venta)};${Math.round(s.unidades * 100) / 100}`
      }
    } else if (nombre === 'producto_mes') {
      yield 'sku;mes;venta;unidades;tickets'
      for (const [clave, k] of this.porSkuMes) {
        const [sku, mes] = clave.split('|')
        yield `${limpio(sku)};${mes};${Math.round(k.venta)};${Math.round(k.unidades * 100) / 100};${k.tickets}`
      }
    } else {
      yield 'sku;producto;categoria;subcategoria;marca;marca_propia'
      for (const [sku, p] of this.productos) yield [sku, ...p].map(limpio).join(';')
    }
  }

  private sumarDim(mes: string, dim: Dimension, valor: string, ticket: string, venta: number, margen: number, unidades: number) {
    const clave = `${mes}|${dim}|${valor}`
    let a = this.dims.get(clave)
    if (!a) {
      a = { venta: 0, margen: 0, unidades: 0, tickets: 0, ultimoTicket: '' }
      this.dims.set(clave, a)
    }
    a.venta += venta
    a.margen += margen
    a.unidades += unidades
    if (a.ultimoTicket !== ticket) {
      a.tickets++
      a.ultimoTicket = ticket
    }
  }

  private descartar(motivo: Motivo, dato: string): void {
    this.descartadas++
    if (this.primerasDescartadas.length < DESCARTADAS_A_MOSTRAR) {
      this.primerasDescartadas.push({ fila: this.lineaDelArchivo, archivo: this.archivo, motivo, dato: copia(dato.trim().slice(0, 40)) })
    }
  }

  private linea(cruda: string): void {
    this.lineaDelArchivo++ // también las vacías: el número tiene que ser el que se ve al abrirlo
    const l = cruda.endsWith('\r') ? cruda.slice(0, -1) : cruda
    if (!l.trim()) return
    if (!this.idx) return this.cabecera(l)
    const i = this.idx
    const c = l.split(';')
    this.filasArchivo++
    const cliente = Number(c[i.id_cliente])
    const fecha = c[i.fecha] ?? ''
    const crudo = mesDe(fecha)
    if (!Number.isInteger(cliente) || cliente <= 0) return this.descartar('sinCliente', c[i.id_cliente] ?? '')
    if (crudo === null) return this.descartar(fecha.trim() ? 'fechaIlegible' : 'sinFecha', fecha)
    const problema = problemaDelMes(crudo, this.mesActual)
    if (problema) return this.descartar(problema, fecha)
    const mes = this.unico(crudo)
    const ticket = c[i.id_ticket] ?? ''
    const venta = numero(c[i.venta_neta_sin_iva])
    const margen = numero(c[i.margen_neto_sin_iva])
    const unidades = numero(c[i.unidades])
    const sucursal = this.unico((c[i.sucursal] ?? '').trim() || 'Sin sucursal')
    const categoria = this.unico(((c[i.categoria] ?? '').trim() || 'Sin categoría').replace(/=/g, '-'))
    const canal = canalDe(c[i.canal] ?? '')
    const mp = this.opc.marca_propia !== undefined ? marcaPropia(c[this.opc.marca_propia] ?? '') : 2

    const clave = `${cliente}|${mes}`
    let a = this.porClienteMes.get(clave)
    if (!a) {
      a = {
        cliente, mes, venta: 0, margen: 0, unidades: 0, tickets: 0, dias: 0,
        canal: new Float64Array(CANALES.length), mp: new Float64Array(3),
        sucursal: new Map(), categoria: new Float32Array(MAX_CATEGORIAS),
        catUnidades: new Float32Array(MAX_CATEGORIAS), catTickets: new Uint16Array(MAX_CATEGORIAS),
      }
      this.porClienteMes.set(clave, a)
    }
    a.venta += venta
    a.margen += margen
    a.unidades += unidades
    if (ticket !== this.ultimoTicket) {
      a.tickets++
      this.ultimoTicket = ticket
      this.mascaraTicket = [0, 0]
    }
    const dia = diaDe(fecha)
    if (dia) a.dias |= 1 << (dia - 1)
    a.canal[canal] += venta
    a.mp[mp] += venta
    a.sucursal.set(sucursal, (a.sucursal.get(sucursal) ?? 0) + venta)
    const ic = this.indiceCategoria(categoria)
    a.categoria[ic] += venta
    a.catUnidades[ic] += unidades
    const mitad = ic < 32 ? 0 : 1
    const bit = 1 << (ic % 32)
    if (!(this.mascaraTicket[mitad] & bit)) {
      this.mascaraTicket[mitad] |= bit
      a.catTickets[ic]++
    }
    this.sumarDetalle(c, cliente, mes, ic, ticket, venta, unidades, mp)

    this.sumarDim(mes, 'categoria', this.categorias[this.indiceCategoria(categoria)], ticket, venta, margen, unidades)
    this.sumarDim(mes, 'sucursal', sucursal, ticket, venta, margen, unidades)
    this.sumarDim(mes, 'canal', CANALES[canal], ticket, venta, margen, unidades)
    this.sumarDim(mes, 'marca_propia', NOMBRE_MP[mp], ticket, venta, margen, unidades)
  }

  terminar(): Resumen {
    this.nuevoArchivo()
    if (!this.filasArchivo) throw new ArchivoInvalido('El archivo no tiene filas de compras.')
    const filas: FilaResumen[] = []
    const clientesPorDim = new Map<string, number>()
    const sumarCliente = (clave: string) => clientesPorDim.set(clave, (clientesPorDim.get(clave) ?? 0) + 1)
    const clientes = new Set<number>()
    let ventaTotal = 0

    for (const a of this.porClienteMes.values()) {
      clientes.add(a.cliente)
      ventaTotal += a.venta
      let sucursal: string | null = null
      let mejor = -Infinity
      for (const [s, v] of a.sucursal) {
        if (v > 0) sumarCliente(`${a.mes}|sucursal|${s}`)
        if (v > mejor) { mejor = v; sucursal = s }
      }
      const cats: [string, number][] = []
      a.categoria.forEach((v, k) => {
        if (v > 0 && this.categorias[k] !== undefined) cats.push([this.categorias[k], v])
      })
      for (const [nombre] of cats) sumarCliente(`${a.mes}|categoria|${nombre}`)
      a.canal.forEach((v, k) => { if (v > 0) sumarCliente(`${a.mes}|canal|${CANALES[k]}`) })
      a.mp.forEach((v, k) => { if (v > 0) sumarCliente(`${a.mes}|marca_propia|${NOMBRE_MP[k]}`) })
      cats.sort((x, y) => y[1] - x[1])
      const top = cats.slice(0, 3).map(([n, v]) => `${n.slice(0, 60)}=${Math.round(v)}`).join(';')
      filas.push([
        a.cliente, a.mes, Math.round(a.venta), Math.round(a.margen), Math.round(a.unidades), a.tickets,
        contarBits(a.dias), Math.round(a.canal[1]), Math.round(a.canal[2]), Math.round(a.mp[0]),
        sucursal ? sucursal.slice(0, 80) : null, top || null,
      ])
    }

    const dimensiones: TotalDelMes[] = []
    for (const [clave, d] of this.dims) {
      const [mes, dimension, ...resto] = clave.split('|')
      dimensiones.push({
        mes, dimension: dimension as Dimension, valor: resto.join('|').slice(0, 120),
        venta: Math.round(d.venta), margen: Math.round(d.margen), unidades: Math.round(d.unidades),
        tickets: d.tickets, clientes: clientesPorDim.get(clave) ?? 0,
      })
    }
    const meses = [...new Set(filas.map(f => f[1]))].sort()
    return { filas, dimensiones, meses, filasArchivo: this.filasArchivo, descartadas: this.descartadas,
             primerasDescartadas: this.primerasDescartadas, clientes: clientes.size, venta: Math.round(ventaTotal) }
  }
}
