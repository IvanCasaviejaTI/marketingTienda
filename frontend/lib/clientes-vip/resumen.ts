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
// Supone que las filas de un mismo ticket vienen juntas (así se cuentan los
// tickets sin guardarlos). Lo demás, como venga (Ivan, 15/12/2026: «lo ideal
// es que pueda venir alguien con el formato que quiera y subir el excel, el
// csv o lo que sea que tenga»): el separador sale de la línea de los nombres
// (; , tabulación o |), los textos pueden venir entre comillas, arriba puede
// haber un título, las columnas se reconocen por sus nombres más comunes
// (columnas.ts) y los números y las fechas, escritos de cualquier forma
// (formatos.ts). Si falta un dato o hay dudas, se le pregunta a quien carga
// antes de leer el resto (HayQueElegirColumnas) y se vuelve a leer con el mapa
// que eligió.
// ---------------------------------------------------------------------------
import {
  adivinarColumnas, clavePorPosicion, clavesDeColumnas, COLUMNAS, esPorPosicion, hayQuePreguntar, IMPRESCINDIBLES,
  OPCIONALES, type Campo, type Columna, type ColumnaDelArchivo, type Lectura, type Mapa, type Opcional,
  type PedidoDeColumnas,
} from './columnas'
import { detectarSeparador, leerFecha, mesDeNumero, numero, pareceDeDatos, partirLinea } from './formatos'

export { COLUMNAS, normalizarColumna } from './columnas'
export { mesDe, numero } from './formatos'

/** [id_cliente, "AAAA-MM", venta, margen, unidades, tickets, dias, venta_ecommerce,
 *  venta_smart, venta_marca_propia, sucursal, categorias] — el orden que espera el servidor. */
export type FilaResumen = [number, string, number, number, number, number, number, number, number, number, string | null, string | null]

export type Dimension = 'categoria' | 'sucursal' | 'canal' | 'marca_propia'

export type TotalDelMes = {
  mes: string; dimension: Dimension; valor: string
  venta: number; margen: number; unidades: number; tickets: number; clientes: number
}

/** Por qué una fila del archivo no se tiene en cuenta. `clienteNoNumero`: el
 *  cliente dice otra cosa (un nombre, «0»): casi siempre es que se eligió mal
 *  la columna. */
export type Motivo = 'sinCliente' | 'clienteNoNumero' | 'sinFecha' | 'fechaIlegible' | 'mesInexistente' | 'fechaVieja' | 'fechaFutura'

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
  /** Qué columna fue cada dato (para mostrarlo, cambiarlo y acordarse la próxima vez). */
  lectura: Lectura | null
  /** Las hojas del Excel o los CSV del zip que se saltearon porque no traían los nombres de las
   *  columnas de compras (instrucciones, un resumen… o compras en otro formato: hay que decirlo). */
  sinLeer: string[]
}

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

/** El lector no puede seguir solo: falta un dato o hay dudas sobre qué columna
 *  es cuál. Lleva lo que la pantalla necesita para preguntar (las columnas del
 *  archivo, un ejemplo de cada una y la mejor suposición). */
export class HayQueElegirColumnas extends ArchivoInvalido {
  /** `buscando`: no apareció una fila con cliente, fecha y venta en esta hoja (xlsx.ts prueba la siguiente). */
  constructor(readonly pedido: PedidoDeColumnas, readonly buscando = false) {
    super(pedido.sinCabecera
      ? 'No se encontraron los nombres de las columnas: hay que elegir cuál es cada dato.'
      : `Hay que elegir qué columna es cada dato${pedido.faltan.length ? ` (faltan: ${pedido.faltan.join(', ')})` : ''}.`)
  }
}

/** Lo que el lector necesita saber antes de empezar: el mapa que eligió quien
 *  carga (en la pantalla) y los que se acuerda la pantalla, por firma (ver Lectura). */
export type OpcionesDeLectura = { mapa?: Mapa; recordados?: Record<string, Mapa> }

/** Cuántas filas se miran buscando los nombres de las columnas (puede haber un título arriba). */
const FILAS_PARA_BUSCAR_CABECERA = 30
/** Un campo entre comillas con saltos de línea: hasta cuántas líneas se espera que cierre. */
const LINEAS_ENTRE_COMILLAS = 50

function ejemplo(texto: string | undefined): string {
  return copia((texto ?? '').trim().slice(0, 40))
}

/** Un número de cliente con separador de miles («1.234»), con espacios o con
 *  decimales en cero («123,00»); 0 si no es un número. */
function clienteEscrito(texto: string | undefined): number {
  const t = (texto ?? '').trim()
  if (/^\d{1,3}([., ]\d{3})+$/.test(t)) return Number(t.replace(/[., ]/g, ''))
  if (/^\d+[.,]0+$/.test(t)) return Number(t.replace(/[.,]0+$/, ''))
  return 0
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

/** Las columnas del archivo, para mostrarlas en la pantalla (el ejemplo se llena con la primera fila de datos). */
function columnasDe(nombres: readonly string[], claves: readonly string[]): ColumnaDelArchivo[] {
  return nombres.map((n, k) => ({ nombre: copia(n.trim().slice(0, 80)) || `Columna ${k + 1}`, clave: claves[k], ejemplo: '' }))
}

/**
 * Dónde está el lector:
 * - buscando: todavía no apareció la fila con los nombres de las columnas (puede haber un título arriba);
 * - pidiendo: apareció, pero falta un dato o hay dudas: con la fila siguiente (de ejemplo) se pregunta;
 * - primera: la próxima es la primera fila de datos (va de ejemplo, para poder cambiar las columnas);
 * - datos: las filas de compras;
 * - continuando: una hoja de Excel que sigue a la anterior: su primera fila puede repetir los nombres.
 */
type Estado = 'buscando' | 'pidiendo' | 'primera' | 'datos' | 'continuando'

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
  // Cómo viene el archivo (ver la cabecera de este archivo)
  private estado: Estado = 'buscando'
  private sep = ';'
  private firma = ''
  private sinTicket = false
  private candidatas: string[][] = []
  private salteadas = 0
  private sinLeer: string[] = []
  private pendientes: string[] = []
  private pedido: PedidoDeColumnas | null = null
  private lectura: Lectura | null = null
  private readonly mapaElegido: Mapa | null
  private readonly recordados: Record<string, Mapa>
  // La última fecha leída: las filas de un ticket la repiten y no hace falta leerla de nuevo.
  private fechaAnterior: string | null = null
  private mesFecha = ''
  private diaFecha = 0
  private problemaFecha: Motivo | null = null
  private canales = new Map<string, number>()

  /** `hoy` dice qué meses todavía no llegaron (en las pruebas, una fecha fija). */
  constructor(hoy: Date = new Date(), opciones: OpcionesDeLectura = {}) {
    this.mesActual = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, '0')}`
    this.mapaElegido = opciones.mapa ?? null
    this.recordados = opciones.recordados ?? {}
  }

  /** Si alguna hoja o algún CSV del zip trajo los nombres de las columnas (para saltear los que no). */
  get leyoAlgunaCabecera(): boolean {
    return this.lectura !== null
  }

  /** Cada CSV trae su propia primera fila con los nombres de las columnas.
   *  `nombre` es el del CSV adentro del zip, para decir de cuál es una fila. */
  nuevoArchivo(nombre = ''): void {
    this.cerrarArchivo()
    this.idx = null
    this.estado = 'buscando'
    this.candidatas = []
    this.archivo = nombre
    this.lineaDelArchivo = 0
  }

  /** Una hoja de Excel que sigue a la anterior (xlsx.ts): si repite los nombres de las columnas, se
   *  saltean; si no, son más filas con las mismas columnas (Excel no deja más de un millón por
   *  hoja). Si todavía no aparecieron los nombres (una hoja de instrucciones), se siguen buscando. */
  continuarEn(nombre: string): void {
    this.cerrarArchivo()
    if (this.estado === 'datos' || this.estado === 'primera' || this.estado === 'continuando') this.estado = 'continuando'
    else if (this.estado === 'buscando') this.candidatas = []
    this.salteadas = 0
    this.archivo = nombre
    this.lineaDelArchivo = 0
  }

  agregarTexto(texto: string): void {
    const todo = this.resto + texto
    const lineas = todo.split('\n')
    this.resto = lineas.pop() ?? ''
    for (const l of lineas) this.linea(l)
  }

  /** Una fila de una hoja de Excel, ya en celdas (xlsx.ts). */
  agregarFila(celdas: string[]): void {
    this.lineaDelArchivo++
    if (this.estado === 'datos') this.datos(celdas)
    else this.fila(celdas, this.sep)
  }

  /** Lo que quedó a medio leer del archivo anterior: la última línea sin salto y una comilla que no cerró. */
  private cerrarArchivo(): void {
    if (this.resto) {
      const r = this.resto
      this.resto = ''
      this.linea(r)
    }
    while (this.pendientes.length) this.soltarPendientes()
  }

  private linea(cruda: string): void {
    const l = cruda.charCodeAt(cruda.length - 1) === 13 ? cruda.slice(0, -1) : cruda
    if (this.pendientes.length) return this.seguirEntreComillas(l)
    this.lineaDelArchivo++ // también las vacías: el número tiene que ser el que se ve al abrirlo
    if (!l.trim()) return
    if (this.estado === 'datos') {
      // El CSV de siempre no trae comillas: se parte directo (14 millones de filas por año).
      if (l.indexOf('"') < 0) return this.datos(l.split(this.sep))
      const c = partirLinea(l, this.sep)
      if (c) return this.datos(c)
      this.pendientes.push(l)
      return
    }
    // Antes de los datos el separador sale de cada línea: el de la cabecera queda para el resto.
    const sep = this.estado === 'buscando' ? detectarSeparador(l) : this.sep
    const c = partirLinea(l, sep)
    if (c) this.fila(c, sep)
    else this.pendientes.push(l)
  }

  /** Una fila con un texto entre comillas que trae saltos de línea: se junta hasta que la comilla
   *  cierra (en Excel es una sola fila, y así se cuenta). */
  private seguirEntreComillas(l: string): void {
    this.pendientes.push(l)
    const sep = this.estado === 'buscando' ? detectarSeparador(this.pendientes[0]) : this.sep
    const c = partirLinea(this.pendientes.join('\n'), sep)
    if (c) {
      this.pendientes = []
      if (this.estado === 'datos') this.datos(c)
      else this.fila(c, sep)
    } else if (this.pendientes.length >= LINEAS_ENTRE_COMILLAS) {
      this.soltarPendientes()
    }
  }

  /** Una comilla que no cierra era una comilla suelta (un «"Super» mal escrito): la primera línea va
   *  tal cual y las que se habían juntado se leen de nuevo. */
  private soltarPendientes(): void {
    const [primera, ...resto] = this.pendientes
    this.pendientes = []
    const sep = this.estado === 'buscando' ? detectarSeparador(primera) : this.sep
    const c = primera.split(sep)
    if (this.estado === 'datos') this.datos(c)
    else this.fila(c, sep)
    for (const l of resto) this.linea(l)
  }

  /** Una fila antes de los datos: los nombres de las columnas, lo que haya arriba de ellos (un
   *  título) o, si hay que preguntar las columnas, la primera fila de datos (de ejemplo). */
  private fila(c: string[], sep: string): void {
    const vacia = c.every(x => !x.trim())
    switch (this.estado) {
      case 'datos':
        return this.datos(c)
      case 'primera':
        if (this.lectura && !this.lectura.columnas.some(x => x.ejemplo)) {
          this.lectura.columnas.forEach((col, k) => { col.ejemplo = ejemplo(c[k]) })
        }
        this.estado = 'datos'
        return this.datos(c)
      case 'continuando': {
        if (clavesDeColumnas(c).join('|') === this.firma) { this.estado = 'datos'; return }
        if (vacia || pareceDeDatos(c)) { this.estado = 'datos'; return this.datos(c) }
        if (IMPRESCINDIBLES.every(k => adivinarColumnas(c).mapa[k])) {
          // Otra hoja con sus propios nombres (otras columnas u otro orden): se leen de nuevo.
          this.idx = null
          this.estado = 'buscando'
          return this.buscarCabecera(c, sep)
        }
        // Un título u otra tabla (un resumen, una tabla dinámica): no es una compra.
        if (++this.salteadas >= FILAS_PARA_BUSCAR_CABECERA) this.estado = 'datos'
        return
      }
      case 'pidiendo': {
        if (vacia) return
        const p = this.pedido!
        p.columnas.forEach((col, k) => { col.ejemplo = ejemplo(c[k]) })
        throw new HayQueElegirColumnas(p)
      }
      case 'buscando':
        if (!vacia) this.buscarCabecera(c, sep)
    }
  }

  /** ¿Es esta fila la de los nombres de las columnas? Con el mapa que eligió quien carga, la que tiene
   *  esas columnas; si no, la que trae dos o más datos conocidos (columnas.ts). Si se reconoce pero
   *  falta algo o hay dudas, se pregunta con la fila siguiente de ejemplo. */
  private buscarCabecera(c: string[], sep: string): void {
    const elegido = this.mapaElegido
    const sinElegir = elegido ? IMPRESCINDIBLES.filter(k => !elegido[k]) : []
    if (sinElegir.length) throw new ArchivoInvalido(`Faltan columnas: ${sinElegir.join(', ')}.`)
    if (elegido && esPorPosicion(elegido)) {
      // Un archivo sin los nombres de las columnas: quien carga eligió cada una por su lugar.
      this.usarCabecera(c.map((_, k) => `Columna ${k + 1}`), c.map((_, k) => clavePorPosicion(k)), elegido, sep, true)
      return this.fila(c, sep)
    }
    const claves = clavesDeColumnas(c)
    const tiene = (m: Mapa) => IMPRESCINDIBLES.every(k => m[k]) && Object.values(m).every(k => k && claves.includes(k))
    if (elegido && tiene(elegido)) return this.usarCabecera(c, claves, elegido, sep, true)
    const recordado = elegido ? undefined : this.recordados[claves.join('|')]
    if (recordado && tiene(recordado)) return this.usarCabecera(c, claves, recordado, sep, true)
    const a = adivinarColumnas(c)
    if (a.reconocidas >= 2) {
      // Sin dudas se lee aunque haya un mapa elegido: es otra hoja u otro CSV del zip, con sus nombres.
      if (!hayQuePreguntar(a)) return this.usarCabecera(c, claves, a.mapa, sep, false)
      // Con cliente, fecha y venta se pregunta ya; sin alguno puede ser otra tabla (un resumen antes
      // de los datos): se sigue buscando y, si no aparece nada mejor, se pregunta con esta (rendirse).
      if (!elegido && IMPRESCINDIBLES.every(k => a.mapa[k])) {
        this.sep = sep
        this.estado = 'pidiendo'
        this.pedido = { archivo: this.archivo, columnas: columnasDe(c, claves), sugerido: a.mapa, faltan: a.faltan, dudas: a.dudas, sinCabecera: false }
        return
      }
    }
    this.candidatas.push(c)
    if (this.candidatas.length >= FILAS_PARA_BUSCAR_CABECERA) this.rendirse()
  }

  private usarCabecera(nombres: string[], claves: string[], mapa: Mapa, sep: string, elegidas: boolean): void {
    const donde = (campo: Campo) => {
      const k = mapa[campo]
      if (!k) return -1
      // Por su lugar («#3»), aunque la primera fila tenga menos celdas que las demás.
      return k.startsWith('#') ? Number(k.slice(1)) - 1 : claves.indexOf(k)
    }
    const faltan = IMPRESCINDIBLES.filter(c => donde(c) < 0)
    if (faltan.length) throw new ArchivoInvalido(`Faltan columnas: ${faltan.join(', ')}.`)
    this.idx = Object.fromEntries(COLUMNAS.map(c => [c, donde(c)])) as Record<Columna, number>
    this.opc = {}
    for (const o of OPCIONALES) if (donde(o) >= 0) this.opc[o] = donde(o)
    this.sinTicket = this.idx.id_ticket < 0
    this.sep = sep
    this.firma = claves.join('|')
    this.estado = 'primera'
    this.candidatas = []
    this.pedido = null
    this.lectura ??= {
      archivo: this.archivo, columnas: columnasDe(nombres, claves), mapa, firma: this.firma, elegidas,
      sinCabecera: esPorPosicion(mapa),
    }
  }

  /** No apareció una fila con cliente, fecha y venta: se pregunta con la que más datos reconoce (o, si
   *  ninguna reconoce dos, la primera con más celdas llenas). Si esa parece de datos (números,
   *  fechas), el archivo no tiene cabecera y las columnas van por su lugar («Columna 1»…). */
  private rendirse(): never {
    const llenas = (f: string[]) => f.filter(x => x.trim()).length
    const adivinadas = this.candidatas.map(f => adivinarColumnas(f))
    const puntos = (k: number) => (adivinadas[k].reconocidas >= 2 ? adivinadas[k].reconocidas * 1000 : 0) + llenas(this.candidatas[k])
    let mejor = 0
    for (let k = 1; k < this.candidatas.length; k++) if (puntos(k) > puntos(mejor)) mejor = k
    const fila = this.candidatas[mejor]
    const a = adivinadas[mejor]
    const sinNombres = a.reconocidas < 2
    const porLugar = sinNombres && pareceDeDatos(fila)
    const nombres = porLugar ? fila.map((_, k) => `Columna ${k + 1}`) : fila
    const claves = porLugar ? fila.map((_, k) => clavePorPosicion(k)) : clavesDeColumnas(fila)
    const ej = (porLugar ? fila : this.candidatas[mejor + 1]) ?? []
    const sugerido = porLugar ? {} : a.mapa
    this.candidatas = []
    if (this.archivo) this.sinLeer.push(this.archivo)
    throw new HayQueElegirColumnas({
      archivo: this.archivo,
      columnas: nombres.map((n, k) => ({ nombre: n.trim() || `Columna ${k + 1}`, clave: claves[k], ejemplo: ejemplo(ej[k]) })),
      sugerido, faltan: COLUMNAS.filter(c => !sugerido[c]), dudas: porLugar ? {} : a.dudas, sinCabecera: sinNombres,
    }, true)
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

  /** La fecha de una fila: el mes, el día y si sirve. Se guarda la última, que las filas de un
   *  mismo ticket repiten. */
  private leerLaFecha(fecha: string): void {
    this.fechaAnterior = fecha
    const n = leerFecha(fecha)
    if (n <= 0) {
      this.problemaFecha = n === 0 ? 'sinFecha' : 'fechaIlegible'
      return
    }
    const crudo = mesDeNumero(n)
    this.problemaFecha = problemaDelMes(crudo, this.mesActual)
    this.mesFecha = this.unico(crudo)
    const d = n % 100
    this.diaFecha = d >= 1 && d <= 31 ? d : 0
  }

  private canal(texto: string): number {
    let k = this.canales.get(texto)
    if (k === undefined) {
      k = canalDe(texto)
      if (this.canales.size < 1000) this.canales.set(copia(texto), k)
    }
    return k
  }

  /** Una fila de compras, ya en celdas. */
  private datos(c: string[]): void {
    const i = this.idx!
    this.filasArchivo++
    const crudoCliente = c[i.id_cliente]
    let cliente = Number(crudoCliente)
    if (!Number.isInteger(cliente) || cliente <= 0) cliente = clienteEscrito(crudoCliente)
    const fecha = c[i.fecha] ?? ''
    if (fecha !== this.fechaAnterior) this.leerLaFecha(fecha)
    if (cliente <= 0) {
      const dato = crudoCliente ?? ''
      // Los nombres de las columnas otra vez (dos CSV pegados, otra tabla de la página): no es una compra.
      if (dato.trim() && clavesDeColumnas(c).join('|') === this.firma) {
        this.filasArchivo--
        return
      }
      return this.descartar(dato.trim() ? 'clienteNoNumero' : 'sinCliente', dato)
    }
    if (this.problemaFecha) return this.descartar(this.problemaFecha, fecha)
    const mes = this.mesFecha
    const dia = this.diaFecha
    const venta = numero(c[i.venta_neta_sin_iva])
    const margen = numero(c[i.margen_neto_sin_iva])
    const unidades = numero(c[i.unidades])
    const sucursal = this.unico((c[i.sucursal] ?? '').trim() || 'Sin sucursal')
    const categoria = this.unico(((c[i.categoria] ?? '').trim() || 'Sin categoría').replace(/=/g, '-'))
    const canal = this.canal(c[i.canal] ?? '')
    const mp = this.opc.marca_propia !== undefined ? marcaPropia(c[this.opc.marca_propia] ?? '') : 2
    // Sin número de ticket (no viene la columna o la celda está vacía), una compra es lo que un
    // cliente compró el mismo día, en la misma sucursal y por el mismo canal.
    const ticket = (this.sinTicket ? '' : c[i.id_ticket]) || `${cliente}|${mes}-${dia}|${sucursal}|${canal}`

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
    this.cerrarArchivo()
    // Un archivo corto en el que no apareció ninguna fila con los nombres de las columnas (si ya se
    // leyó otra hoja u otro CSV, lo del final sin nombres se deja, pero se dice).
    if (this.estado === 'buscando' && this.candidatas.length) {
      if (!this.lectura) this.rendirse()
      if (this.archivo) this.sinLeer.push(this.archivo)
    }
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
             primerasDescartadas: this.primerasDescartadas, clientes: clientes.size, venta: Math.round(ventaTotal),
             lectura: this.lectura, sinLeer: [...new Set(this.sinLeer)] }
  }
}
