// ---------------------------------------------------------------------------
// Clientes VIP, etapa 6: leer en el navegador los archivos nuevos (sexo y edad, cédulas, la venta de la tienda, la de
// todos los clientes, Loyalty y marca propia) y armar lo que se manda a /clientes-vip/otras-cargas.
//
// Se manda solo lo necesario: de la fecha de nacimiento, el año (la fecha entera nunca sale de la PC); de la venta de
// todos los clientes, el resumen por trimestre de los que más compran (y los totales de todos). Las columnas se
// reconocen por sus nombres (con alias, sin tildes ni mayúsculas); si falta una imprescindible, se dice cuál.
//
// Lo usa la herramienta de «Otras cargas» de Clientes VIP (la pantalla la conecta el trabajo de «herramientas»):
//   const r = await leerOtraCarga(archivo, 'persona')   // { filas, opciones, cierre, contadores, avisos, … }
//   y después, con lib/api.ts: empezar, tandas de 5.000 (con `desde`) y terminar.
// Las cuentas son puras (sin el archivo) y se prueban en Node: otras-cargas.test.ts.
// ---------------------------------------------------------------------------
import { ivaDeLaVenta, normalizarColumna } from './columnas'
import { detectarSeparador, fechaDeSerie, leerFecha, mesDeNumero, numero, partirLinea } from './formatos'
import { mesLargo, numero as conMiles } from './tipos'

export type TipoOtraCarga = 'persona' | 'documentos' | 'tienda' | 'todos' | 'loyalty' | 'marca_propia'

/** Lo que sale de leer un archivo: lo que se manda en las tandas y en el cierre, y lo que se le muestra a quien carga. */
export type OtraCargaLeida = {
  tipo: TipoOtraCarga
  /** Las filas de las tandas (lo que espera el servidor para ese tipo). */
  filas: unknown[][]
  /** Las opciones de POST /otras-cargas (con IVA, las columnas que trajo, el tope…). */
  opciones: Record<string, unknown>
  /** El cuerpo de /terminar (los totales de «todos»). */
  cierre: Record<string, unknown>
  /** Filas leídas del archivo (sin la cabecera) y cuántas se descartaron y por qué (solo conteos). */
  filasDelArchivo: number
  contadores: Record<string, number>
  avisos: string[]
  /** Lo que es solo información (qué hace la carga con lo que ya estaba): va sin el triángulo de advertencia. */
  notas?: string[]
  /** Si el archivo de sexo y edad (o el de clientes) trae la cédula: los pares para la carga «documentos». */
  documentos?: unknown[][]
  /** Las columnas que se reconocieron (campo → nombre en el archivo). */
  columnas: Record<string, string>
}

/** Un archivo que no se puede leer. `faltan`: las columnas que no encontró (los nombres de COLUMNAS_OTRAS, o
 *  «sexo o fecha_nacimiento»): la pantalla las dice con palabras, en su idioma (antes salía «id_cliente», solo en
 *  castellano). */
export class OtraCargaInvalida extends Error {
  faltan?: string[]
  constructor(mensaje: string, faltan?: string[]) {
    super(mensaje)
    this.faltan = faltan
  }
}

// ---------------------------------------------------------------------------
// Las columnas de cada tipo (normalizadas como normalizarColumna)
// ---------------------------------------------------------------------------

type Campos = Record<string, { alias: string[]; imprescindible?: boolean }>

const ID = { alias: ['id_cliente', 'cliente', 'nro_cliente', 'numero_cliente', 'numero_de_cliente', 'codigo_cliente', 'idcliente', 'id'], imprescindible: true }
const CEDULA = { alias: ['cedula', 'ci', 'documento', 'nro_documento', 'numero_documento', 'cedula_de_identidad', 'doc', 'dni'] }
const MES = { alias: ['mes', 'periodo', 'fecha', 'anio_mes', 'ano_mes', 'mes_ano', 'mes_anio'], imprescindible: true }

export const COLUMNAS_OTRAS: Record<TipoOtraCarga, Campos> = {
  persona: {
    id_cliente: ID,
    sexo: { alias: ['sexo', 'genero', 'sex', 'gender'] },
    nacimiento: { alias: ['fecha_nacimiento', 'fecha_de_nacimiento', 'nacimiento', 'fec_nac', 'f_nacimiento', 'birthdate', 'anio_nacimiento', 'ano_nacimiento', 'anio', 'ano'] },
    // La edad en años (28/12/2026: el archivo de Fidelidad trae «Edad», no la fecha): se guarda el año que da hoy.
    edad: { alias: ['edad', 'edad_actual', 'anios', 'anos', 'age'] },
    cedula: CEDULA,
  },
  documentos: {
    id_cliente: ID,
    cedula: { ...CEDULA, imprescindible: true },
    pais: { alias: ['pais', 'pais_documento', 'pais_del_documento', 'nacionalidad'] },
  },
  tienda: {
    mes: MES,
    // Opcional desde el 28/12/2026: Fidelidad pasó «venta de tienda x mes.csv» con el mes y el total, sin categoría.
    categoria: { alias: ['categoria', 'seccion', 'rubro', 'familia'] },
    sucursal: { alias: ['sucursal', 'local', 'tienda'] },
    venta: { alias: ['venta', 'venta_neta', 'venta_neta_sin_iva', 'venta_con_iva', 'venta_neta_con_iva', 'importe', 'ventas', 'venta_total'], imprescindible: true },
    margen: { alias: ['margen', 'margen_neto', 'margen_neto_sin_iva'] },
    unidades: { alias: ['unidades', 'cantidad'] },
    tickets: { alias: ['tickets', 'compras', 'transacciones'] },
    clientes: { alias: ['clientes', 'compradores'] },
  },
  todos: {
    id_cliente: ID,
    mes: MES,
    venta: { alias: ['venta', 'venta_neta', 'venta_neta_sin_iva', 'importe', 'ventas', 'venta_total'], imprescindible: true },
    tickets: { alias: ['tickets', 'compras'] },
  },
  loyalty: {
    id_cliente: ID,
    mes: MES,
    ganados: { alias: ['puntos_ganados', 'ganados', 'puntos_acumulados', 'acumulados', 'puntos'], imprescindible: true },
    canjeados: { alias: ['puntos_canjeados', 'canjeados', 'puntos_usados', 'redimidos', 'puntos_redimidos'], imprescindible: true },
    canjes: { alias: ['canjes', 'cantidad_canjes', 'redenciones', 'nro_canjes'] },
  },
  marca_propia: {
    sku: { alias: ['sku', 'codigo', 'codigo_articulo', 'articulo', 'cod_articulo', 'ean'], imprescindible: true },
    marca_propia: { alias: ['marca_propia', 'es_marca_propia', 'mp', 'propia'], imprescindible: true },
    marca: { alias: ['marca', 'nombre_marca'] },
  },
}

/** Cuántas filas se miran para encontrar los nombres de las columnas. */
const FILAS_CABECERA = 30

/** De los nombres de la cabecera, qué columna es cada campo (o null si falta uno imprescindible). Pura. */
export function reconocerColumnas(tipo: TipoOtraCarga, nombres: readonly string[]): { columnas: Record<string, number>; faltan: string[] } {
  const norm = nombres.map(n => normalizarColumna(n ?? ''))
  const columnas: Record<string, number> = {}
  const usadas = new Set<number>()
  for (const [campo, def] of Object.entries(COLUMNAS_OTRAS[tipo])) {
    for (const alias of def.alias) {
      const k = norm.findIndex((n, i) => !usadas.has(i) && n === alias)
      if (k >= 0) { columnas[campo] = k; usadas.add(k); break }
    }
  }
  const faltan = Object.entries(COLUMNAS_OTRAS[tipo]).filter(([c, d]) => d.imprescindible && !(c in columnas)).map(([c]) => c)
  if (tipo === 'persona' && !('sexo' in columnas) && !('nacimiento' in columnas) && !('edad' in columnas)) faltan.push('sexo o fecha_nacimiento')
  return { columnas, faltan }
}

// ---------------------------------------------------------------------------
// Los acumuladores de cada tipo (puros)
// ---------------------------------------------------------------------------

export interface Acumulador {
  fila(v: (campo: string) => string, n: number): void
  terminar(): Pick<OtraCargaLeida, 'filas' | 'opciones' | 'cierre' | 'contadores' | 'avisos' | 'documentos'>
  /** Cuando aparecen los nombres de las columnas (lo que dicen los nombres, como el IVA de la venta). */
  columnasReconocidas?(nombres: readonly string[], columnas: Record<string, number>): void
}

const contar = (c: Record<string, number>, k: string) => { c[k] = (c[k] ?? 0) + 1 }

/** El número de cliente como texto de dígitos («00123» → «123»), o null. */
export function idDeCliente(t: string): string | null {
  const s = t.trim().replace(/\.0+$/, '')
  if (!/^\d{1,18}$/.test(s)) return null
  const sin = s.replace(/^0+/, '')
  return sin && sin !== '0' ? sin : null
}

/** El año de nacimiento de cualquier fecha (o del año solo), o null. La fecha entera no sale de acá. Pura. */
export function anioDeNacimiento(t: string): number | null {
  const s = t.trim()
  if (!s) return null
  if (/^\d{4}$/.test(s)) return Number(s)
  // Una serie de Excel (los días desde 1900): 5 dígitos.
  if (/^\d{4,5}(\.\d+)?$/.test(s)) return Number(fechaDeSerie(Number(s)).slice(0, 4))
  const n = leerFecha(s)
  return n > 0 ? Math.floor(n / 10000) : null
}

/**
 * El sexo y la fecha de nacimiento. El servidor toca solo lo que el archivo trae (las columnas van en opciones.columnas):
 * el sexo y la fecha pueden venir en dos archivos. Por defecto, el archivo ACTUALIZA a los clientes que trae; con
 * `opciones.reemplazar` (la casilla «es la lista entera»), lo que no venga de ese dato se borra.
 */
export class AcumuladorPersona implements Acumulador {
  private porCliente = new Map<string, [string, number | '']>()
  private docs = new Map<string, string>()
  private c: Record<string, number> = {}
  private reemplazar: boolean
  constructor(opciones: Record<string, unknown> = {}, private hoy = new Date()) {
    this.reemplazar = Boolean(opciones.reemplazar)
  }

  fila(v: (campo: string) => string, _n: number) {
    const id = idDeCliente(v('id_cliente'))
    if (!id) { contar(this.c, 'sin_numero_de_cliente'); return }
    const crudoSexo = v('sexo').trim().slice(0, 20)
    // «NO DEFINIDO» (así viene en el archivo de Fidelidad), «sin dato», «N/D»: sin dato, no un sexo que no se reconoce.
    const sexo = /^(no ?definid[oa]|sin ?definir|sin ?dato|n\/?d|-+)$/i.test(crudoSexo) ? '' : crudoSexo
    const crudo = v('nacimiento')
    let anio: number | '' = ''
    if (crudo.trim()) {
      const a = anioDeNacimiento(crudo)
      if (a && a >= 1900 && a <= this.hoy.getFullYear()) anio = a
      else contar(this.c, 'fecha_no_leida')
    } else if (v('edad').trim()) {
      // La edad de hoy: el año de nacimiento es este año menos la edad (puede errar en 1, como ya dice la regla). Una
      // edad imposible (158) queda sin edad y se cuenta.
      const e = Number(v('edad').trim().replace(',', '.'))
      if (Number.isInteger(e) && e >= 0 && e <= 120) anio = this.hoy.getFullYear() - e
      else contar(this.c, 'fecha_no_leida')
    }
    if (this.porCliente.has(id)) contar(this.c, 'repetidos')
    this.porCliente.set(id, [sexo, anio])
    const ced = v('cedula').trim()
    if (ced) this.docs.set(id, ced)
  }

  terminar() {
    const filas = [...this.porCliente].map(([id, [s, a]]) => [Number(id), s, a])
    const avisos: string[] = []
    if (this.c.fecha_no_leida) avisos.push(`${conMiles(this.c.fecha_no_leida)} fechas de nacimiento o edades no se pudieron leer: esos clientes quedan sin edad.`)
    if (this.docs.size) avisos.push(`El archivo trae la cédula de ${conMiles(this.docs.size)} clientes: va aparte, como «Cédulas» (para cruzar con Salesforce).`)
    const notas = [this.reemplazar
      ? 'Es la lista entera: de lo que trae el archivo (sexo, fecha o los dos), lo que no venga se borra.'
      : 'Se actualizan los clientes del archivo; los demás quedan como están.']
    return {
      filas, opciones: { reemplazar: this.reemplazar }, cierre: {}, contadores: { ...this.c, clientes: filas.length }, avisos, notas,
      documentos: this.docs.size ? [...this.docs].map(([id, c]) => [Number(id), c]) : undefined,
    }
  }
}

/** «AAAA-MM» de una celda de mes o fecha («2025-11», «2025-11-03», «11/2025», «nov-25», una serie de Excel), o null. */
export function mesDeCelda(t: string): string | null {
  const s = t.trim()
  if (!s) return null
  const mmaaaa = /^(\d{1,2})[-/.](\d{4})$/.exec(s)
  if (mmaaaa && Number(mmaaaa[1]) >= 1 && Number(mmaaaa[1]) <= 12) return `${mmaaaa[2]}-${mmaaaa[1].padStart(2, '0')}`
  const n = leerFecha(s.length <= 7 && /^\d{4}[-/.]\d{1,2}$/.test(s) ? `${s}-01` : s)
  if (n <= 0) {
    const m = /^([a-zA-Z\u00C0-\u00FF]{3,})\.?[-/ ]+(\d{2}|\d{4})$/.exec(s)   // «nov-25», «noviembre 2025»
    if (!m) return null
    const meses = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'set', 'oct', 'nov', 'dic']
    const nombre = m[1].normalize('NFD').replace(/[\u0300-\u036f]/g, '').slice(0, 3).toLowerCase()
    const k = meses.indexOf(nombre === 'sep' ? 'set' : nombre)
    if (k < 0) return null
    const anio = m[2].length === 2 ? 2000 + Number(m[2]) : Number(m[2])
    return `${anio}-${String(k + 1).padStart(2, '0')}`
  }
  return mesDeNumero(n)
}

/** Un número de una celda (vacío: null). Lo ambiguo («1.234»), de miles, como los montos acá. */
function numeroOVacio(t: string): number | null {
  return t.trim() ? numero(t.trim()) : null
}

/** Si una celda de categoría o sucursal es una fila de totales («Total», «Subtotal», «Total general»…). Pura. */
export function esFilaDeTotal(t: string): boolean {
  const s = t.trim().toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-z ]/g, ' ').replace(/\s+/g, ' ').trim()
  return /^(sub ?)?totale?s?( general| del mes| mes| tienda| de la tienda)?$/.test(s)
}

export const SIN_CATEGORIA = 'Sin categoría'

/**
 * La venta de la tienda: suma por (mes, categoría) y por (mes, sucursal), y el total del mes (cada fila del archivo,
 * una sola vez). Una fila con la categoría vacía va a «Sin categoría» (antes caía en la clave del total y se sumaba dos
 * veces); una fila «Total» o «Subtotal» no se suma (ya está en las otras) y se avisa. El IVA sale del nombre de la
 * columna de la venta («Venta con IVA») si lo dice; si no, de la casilla (opciones.con_iva).
 *
 * Un archivo sin la columna de la categoría (28/12/2026: «venta de tienda x mes.csv», «Mes» y «Venta neta s/IVA»)
 * trae el total de cada mes: va solo como total del mes (sin una categoría «Sin categoría» inventada), y el peso de los
 * VIP sale por mes. Se avisa.
 */
export class AcumuladorTienda implements Acumulador {
  private por = new Map<string, number[]>()   // «mes|cat|suc» → [venta, margen, unidades, tickets, clientes]
  private c: Record<string, number> = {}
  private conSucursal = false
  private sinColumnaDeCategoria = false
  private meses = new Set<string>()
  private ivaDelNombre: 'sin' | 'con' | 'noDice' = 'noDice'
  constructor(private opciones: Record<string, unknown> = {}) {}

  columnasReconocidas(nombres: readonly string[], columnas: Record<string, number>) {
    if (columnas.venta !== undefined) this.ivaDelNombre = ivaDeLaVenta(nombres, columnas.venta)
    this.sinColumnaDeCategoria = columnas.categoria === undefined
  }

  private sumar(clave: string, x: (number | null)[]) {
    const a = this.por.get(clave) ?? [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    x.forEach((v, k) => { if (v !== null) { a[k] += v; a[k + 5] = 1 } })
    this.por.set(clave, a)
  }

  fila(v: (campo: string) => string, _n: number) {
    const mes = mesDeCelda(v('mes'))
    if (!mes) { contar(this.c, 'mes_no_leido'); return }
    const venta = numeroOVacio(v('venta'))
    if (venta === null) { contar(this.c, 'sin_venta'); return }
    const crudaCat = v('categoria').trim().slice(0, 120)
    const suc = v('sucursal').trim().slice(0, 80)
    // Una fila de totales ya está sumada en las demás: no se suma otra vez.
    if (esFilaDeTotal(crudaCat) || (suc && esFilaDeTotal(suc))) { contar(this.c, 'filas_de_total'); return }
    if (!crudaCat && !this.sinColumnaDeCategoria) contar(this.c, 'sin_categoria')
    const cat = crudaCat || SIN_CATEGORIA
    if (suc) this.conSucursal = true
    const x = [venta, numeroOVacio(v('margen')), numeroOVacio(v('unidades')), numeroOVacio(v('tickets')), numeroOVacio(v('clientes'))]
    this.meses.add(mes)
    // Sin la columna de la categoría, la fila es el total del mes (va abajo, en «mes||»).
    if (!this.sinColumnaDeCategoria) this.sumar(`${mes}|${cat}|`, x)
    if (suc) this.sumar(`${mes}||${suc}`, x)
    this.sumar(`${mes}||`, x)
  }

  terminar() {
    const filas: unknown[][] = []
    for (const [clave, a] of [...this.por].sort(([x], [y]) => (x < y ? -1 : x > y ? 1 : 0))) {
      const [mes, cat, suc] = clave.split('|')
      // Los tickets y los clientes no se suman entre categorías ni sucursales (una compra trae varias): solo en el
      // nivel en que vinieron en el archivo (mes y categoría, si no hay sucursal).
      const nivelDelArchivo = !this.conSucursal && cat !== ''
      const val = (k: number) => (a[k + 5] ? Math.round(a[k]) : null)
      filas.push([mes, cat, suc, Math.round(a[0]), val(1), val(2), nivelDelArchivo ? val(3) : null, nivelDelArchivo ? val(4) : null])
    }
    // El nombre de la columna manda sobre la casilla («Venta con IVA» es con IVA aunque no se haya marcado).
    const casilla = Boolean(this.opciones.con_iva)
    const conIva = this.ivaDelNombre === 'noDice' ? casilla : this.ivaDelNombre === 'con'
    const avisos: string[] = []
    if (this.ivaDelNombre !== 'noDice' && conIva !== casilla) {
      avisos.push(`El nombre de la columna de la venta dice ${conIva ? 'con' : 'sin'} IVA: se toma así (la casilla decía otra cosa).`)
    }
    if (conIva) avisos.push('La venta vino con IVA: el peso de los VIP va como rango (hay venta exenta, de 10% y de 22%), y como «Estimación».')
    if (this.c.mes_no_leido) avisos.push(`${this.c.mes_no_leido} filas sin un mes que se entienda: no se cargan.`)
    if (this.c.filas_de_total) avisos.push(`${this.c.filas_de_total} filas de totales («Total», «Subtotal»): no se suman (ya están en las demás).`)
    if (this.c.sin_categoria) avisos.push(`${this.c.sin_categoria} filas sin categoría: van a «${SIN_CATEGORIA}» (cuentan en el total del mes).`)
    if (this.sinColumnaDeCategoria && this.meses.size) {
      avisos.push('El archivo trae el total de cada mes, sin categoría: el peso de los VIP en la tienda sale por mes (por categoría, no).')
    }
    // Un mes que todavía no terminó trae un total a medias (el archivo del 28/12/2026 traía diciembre): se avisa.
    const hoy = typeof this.opciones.hoy === 'string' ? this.opciones.hoy : new Date().toISOString().slice(0, 7)
    if (this.meses.has(hoy)) avisos.push(`${mesLargo(hoy)} todavía no terminó: su total está incompleto. Volvé a cargarlo cuando cierre el mes.`)
    return { filas, opciones: { con_iva: conIva, meses: [...this.meses].sort() }, cierre: {}, contadores: { ...this.c }, avisos }
  }
}

export type TotalTrimestre = { venta: number; compradores: number; p50: number | null; p90: number | null; p99: number | null }

/** El percentil q (0 a 1) de un arreglo ya ordenado. */
function percentil(ordenado: Float64Array, q: number): number | null {
  if (!ordenado.length) return null
  const i = Math.min(ordenado.length - 1, Math.max(0, Math.round(q * (ordenado.length - 1))))
  return Math.round(ordenado[i] * 100) / 100
}

/** «2025-T3» → el número de trimestre desde el año 0 (para recorrer el calendario), y al revés. */
const trimestreAbs = (t: string) => Number(t.slice(0, 4)) * 4 + Number(t.slice(6)) - 1
const trimestreTxt = (a: number) => `${Math.floor(a / 4)}-T${(a % 4) + 1}`

/**
 * La venta de todos los clientes, resumida: por trimestre (hasta 12), los clientes que estuvieron entre los `tope` que
 * más compraron en alguna ventana de 4 trimestres completos, y los totales de TODOS por trimestre (venta, cuántos
 * compraron y los percentiles). La venta de cada cliente y mes no sale de la PC.
 *
 * Los trimestres van seguidos en el calendario (uno que falta en el archivo va igual, como incompleto: si no, una
 * «ventana de 4» abarcaría 5 de calendario). Primero se sacan los incompletos de las puntas (el de hoy, a medias, o el
 * primero si el archivo arranca a mitad de un trimestre) y después se toman los últimos 12: así un archivo que llega
 * hasta el último mes cerrado no pierde el año más viejo por un trimestre a medias. Un mes de hoy o del futuro no cuenta
 * como completo.
 */
export class AcumuladorTodos implements Acumulador {
  private idx = new Map<number, number>()
  private ids: number[] = []
  private venta = new Map<string, Float64Array>()     // trimestre → venta de cada cliente
  private meses = new Map<string, Uint8Array>()       // trimestre → meses con compra (3 bits)
  private vistos = new Set<string>()
  private cap = 1024
  private c: Record<string, number> = {}
  readonly tope: number
  constructor(opciones: Record<string, unknown> = {}, private hoy = new Date()) {
    this.tope = Math.min(200_000, Math.max(100, Number(opciones.tope ?? 50_000)))
  }

  private columna(t: string) {
    let v = this.venta.get(t)
    if (!v) { v = new Float64Array(this.cap); this.venta.set(t, v); this.meses.set(t, new Uint8Array(this.cap)) }
    return [v, this.meses.get(t)!] as const
  }

  private crecer() {
    this.cap *= 2
    for (const [t, v] of this.venta) {
      const nv = new Float64Array(this.cap); nv.set(v); this.venta.set(t, nv)
      const nm = new Uint8Array(this.cap); nm.set(this.meses.get(t)!); this.meses.set(t, nm)
    }
  }

  fila(v: (campo: string) => string, _n: number) {
    const id = idDeCliente(v('id_cliente'))
    if (!id) { contar(this.c, 'sin_numero_de_cliente'); return }
    const mes = mesDeCelda(v('mes'))
    if (!mes) { contar(this.c, 'mes_no_leido'); return }
    const venta = numeroOVacio(v('venta'))
    if (venta === null) { contar(this.c, 'sin_venta'); return }
    const n = Number(id)
    let k = this.idx.get(n)
    if (k === undefined) {
      k = this.ids.length
      if (k >= this.cap) this.crecer()
      this.idx.set(n, k)
      this.ids.push(n)
    }
    const t = `${mes.slice(0, 4)}-T${Math.floor((Number(mes.slice(5, 7)) - 1) / 3) + 1}`
    const [cv, cm] = this.columna(t)
    cv[k] += venta
    if (venta > 0) cm[k] |= 1 << ((Number(mes.slice(5, 7)) - 1) % 3)
    this.vistos.add(mes)
  }

  /** Los trimestres que se usan (seguidos, sin los incompletos de las puntas, hasta 12) y los avisos de eso. */
  private elegirTrimestres(): { trimestres: string[]; avisos: string[] } {
    const presentes = [...this.venta.keys()].sort()
    if (!presentes.length) return { trimestres: [], avisos: [] }
    const mesDeHoy = `${this.hoy.getFullYear()}-${String(this.hoy.getMonth() + 1).padStart(2, '0')}`
    const calendario: string[] = []
    for (let a = trimestreAbs(presentes[0]); a <= trimestreAbs(presentes[presentes.length - 1]); a++) calendario.push(trimestreTxt(a))
    const completo = (t: string) => this.mesesDe(t).every(m => this.vistos.has(m) && m < mesDeHoy)
    let i = 0
    let j = calendario.length
    while (i < j && !completo(calendario[i])) i++
    while (j > i && !completo(calendario[j - 1])) j--
    const avisos: string[] = []
    const usados = i < j ? calendario.slice(i, j) : calendario
    if (i < j) {
      if (j < calendario.length) avisos.push(`${calendario.slice(j).join(', ')}: incompleto (o en curso), no se usa.`)
      if (i > 0) avisos.push(`${calendario.slice(0, i).join(', ')}: incompleto al principio del archivo, no se usa.`)
    }
    const trimestres = usados.slice(-12)
    const huecos = trimestres.filter(t => !this.venta.has(t))
    if (huecos.length) avisos.push(`El archivo no trae ninguna fila de ${huecos.join(', ')}: va como incompleto (ninguna ventana lo usa).`)
    if (usados.length > 12) avisos.push(`El archivo trae ${usados.length} trimestres completos o seguidos: se usan los últimos 12 (${trimestres[0]} a ${trimestres[trimestres.length - 1]}).`)
    return { trimestres, avisos }
  }

  private mesesDe(t: string): string[] {
    const a = Number(t.slice(0, 4)); const q = Number(t.slice(6))
    return [0, 1, 2].map(j => `${a}-${String(3 * (q - 1) + j + 1).padStart(2, '0')}`)
  }

  terminar() {
    const { trimestres, avisos: avisosTrimestres } = this.elegirTrimestres()
    const n = this.ids.length
    const ceros = new Float64Array(n)
    const sinMeses = new Uint8Array(n)
    const ventaDe = (t: string) => this.venta.get(t) ?? ceros
    const mesesConCompra = (t: string) => this.meses.get(t) ?? sinMeses
    const bits = (x: number) => (x & 1) + ((x >> 1) & 1) + ((x >> 2) & 1)
    const mesDeHoy = `${this.hoy.getFullYear()}-${String(this.hoy.getMonth() + 1).padStart(2, '0')}`
    const desc = trimestres.map(t => {
      const meses = this.mesesDe(t)
      return { t, meses: meses.filter(m => this.vistos.has(m)), completo: meses.every(m => this.vistos.has(m) && m < mesDeHoy) }
    })
    const totales: TotalTrimestre[] = trimestres.map(t => {
      const v = ventaDe(t).subarray(0, n)
      let suma = 0
      const positivas: number[] = []
      for (let k = 0; k < n; k++) { suma += v[k]; if (v[k] > 0) positivas.push(v[k]) }
      const ord = Float64Array.from(positivas).sort()
      return { venta: Math.round(suma * 100) / 100, compradores: positivas.length, p50: percentil(ord, 0.5), p90: percentil(ord, 0.9), p99: percentil(ord, 0.99) }
    })
    // Los que estuvieron entre los `tope` que más compraron en alguna ventana de 4 trimestres completos (si no hay
    // ninguna, en todo el archivo).
    const marcados = new Uint8Array(n)
    const Q = trimestres.length
    const W = Math.min(4, Q)
    let ventanas = 0
    for (let s = 0; s + W <= Q; s++) {
      if (!desc.slice(s, s + W).every(d => d.completo) && Q >= 4) continue
      ventanas++
      const suma = new Float64Array(n)
      for (let q = s; q < s + W; q++) { const v = ventaDe(trimestres[q]); for (let k = 0; k < n; k++) suma[k] += v[k] }
      const orden = Float64Array.from(suma).sort().reverse()
      const corte = orden[Math.min(this.tope, n) - 1] ?? Infinity
      for (let k = 0; k < n; k++) if (suma[k] > 0 && suma[k] >= corte) marcados[k] = 1
    }
    const filas: unknown[][] = []
    for (let k = 0; k < n; k++) {
      if (!marcados[k]) continue
      filas.push([this.ids[k], trimestres.map(t => Math.round(ventaDe(t)[k] * 100) / 100),
                  trimestres.map(t => bits(mesesConCompra(t)[k]))])
    }
    filas.sort((a, b) => (a[0] as number) - (b[0] as number))
    const avisos: string[] = [...avisosTrimestres]
    if (!ventanas) avisos.push('No hay 4 trimestres completos seguidos: no se va a poder deducir la regla de selección.')
    return {
      filas, opciones: { trimestres: desc, tope: this.tope },
      cierre: { totales, clientes_total: n }, contadores: { ...this.c, clientes: n, en_el_resumen: filas.length }, avisos,
    }
  }
}

/** Las cédulas (número de cliente → cédula): [id, cédula, país]. La cédula va como está: el servidor la normaliza y la
 *  pasa a HMAC al recibirla. */
export class AcumuladorDocumentos implements Acumulador {
  private por = new Map<string, [string, string]>()
  private c: Record<string, number> = {}

  fila(v: (campo: string) => string, _n: number) {
    const id = idDeCliente(v('id_cliente'))
    if (!id) { contar(this.c, 'sin_numero_de_cliente'); return }
    const ced = v('cedula').trim().slice(0, 30)
    if (!ced) { contar(this.c, 'sin_cedula'); return }
    if (this.por.has(id)) contar(this.c, 'repetidos')
    this.por.set(id, [ced, v('pais').trim().slice(0, 30)])
  }

  terminar() {
    const filas = [...this.por].map(([id, [c, p]]) => (p ? [Number(id), c, p] : [Number(id), c]))
    return { filas, opciones: {}, cierre: {}, contadores: { ...this.c, clientes: filas.length }, avisos: [] }
  }
}

/** Loyalty: [id, mes, puntos ganados, puntos canjeados, canjes], sumado por cliente y mes. */
export class AcumuladorLoyalty implements Acumulador {
  private por = new Map<string, (number | null)[]>()
  private c: Record<string, number> = {}

  fila(v: (campo: string) => string, _n: number) {
    const id = idDeCliente(v('id_cliente'))
    if (!id) { contar(this.c, 'sin_numero_de_cliente'); return }
    const mes = mesDeCelda(v('mes'))
    if (!mes) { contar(this.c, 'mes_no_leido'); return }
    const clave = `${id}|${mes}`
    const a = this.por.get(clave) ?? [0, 0, null]
    a[0] = (a[0] as number) + (numeroOVacio(v('ganados')) ?? 0)
    a[1] = (a[1] as number) + (numeroOVacio(v('canjeados')) ?? 0)
    const k = numeroOVacio(v('canjes'))
    if (k !== null) a[2] = (a[2] ?? 0) + k
    this.por.set(clave, a)
  }

  terminar() {
    const meses = new Set<string>()
    const filas = [...this.por].map(([clave, [g, c, k]]) => {
      const [id, mes] = clave.split('|')
      meses.add(mes)
      return [Number(id), mes, Math.round(g as number), Math.round(c as number), k === null ? null : Math.round(k)]
    })
    // Los meses que trae el archivo: el servidor reemplaza solo esos (la historia de los otros meses se queda).
    const lista = [...meses].sort()
    const notas = lista.length
      ? [`Trae ${lista.length} meses (${mesLargo(lista[0])} a ${mesLargo(lista[lista.length - 1])}): reemplazan esos meses; los demás meses de Loyalty que ya estaban se quedan.`]
      : []
    return { filas, opciones: { meses: lista }, cierre: {}, contadores: { ...this.c }, avisos: [], notas }
  }
}

/** Sí o no de una celda de marca propia, o null. */
export function siONo(t: string): boolean | null {
  const s = t.trim().toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '')
  if (['si', 's', 'true', '1', 'verdadero', 'x', 'mp', 'propia', 'marca propia'].includes(s)) return true
  if (['no', 'n', 'false', '0', 'falso', 'otras marcas', 'otra'].includes(s)) return false
  return null
}

/** El catálogo de marca propia: [sku, sí o no, marca]. */
export class AcumuladorMarcaPropia implements Acumulador {
  private por = new Map<string, [boolean, string]>()
  private c: Record<string, number> = {}

  fila(v: (campo: string) => string, _n: number) {
    const sku = v('sku').trim()
    if (!sku || sku.length > 40) { contar(this.c, 'sin_codigo'); return }
    const mp = siONo(v('marca_propia'))
    if (mp === null) { contar(this.c, 'marca_propia_no_leida'); return }
    this.por.set(sku, [mp, v('marca').trim().slice(0, 80)])
  }

  terminar() {
    const filas = [...this.por].map(([sku, [mp, m]]) => [sku, mp, m || null])
    return { filas, opciones: {}, cierre: {}, contadores: { ...this.c, articulos: filas.length }, avisos: [] }
  }
}

/** El acumulador de cada tipo. */
export const ACUMULADORES: Partial<Record<TipoOtraCarga, (opciones: Record<string, unknown>) => Acumulador>> = {
  persona: o => new AcumuladorPersona(o),
  tienda: o => new AcumuladorTienda(o),
  todos: o => new AcumuladorTodos(o),
  documentos: () => new AcumuladorDocumentos(),
  loyalty: () => new AcumuladorLoyalty(),
  marca_propia: () => new AcumuladorMarcaPropia(),
}

// ---------------------------------------------------------------------------
// La tabla: de las filas del archivo (CSV o Excel) al acumulador
// ---------------------------------------------------------------------------

/** Recibe las filas (de un CSV de a pedazos o de una hoja de Excel), encuentra los nombres de las columnas en las
 *  primeras filas y le pasa cada fila al acumulador. */
export class TablaOtraCarga {
  columnas: Record<string, number> | null = null
  nombres: string[] = []
  filas = 0
  private pendiente = ''
  private sep: string | null = null
  private mirando = 0
  private mejor: { faltan: string[]; nombres: string[] } | null = null
  private abierta: string | null = null

  constructor(readonly tipo: TipoOtraCarga, readonly acumulador: Acumulador) {}

  get leyoAlgunaCabecera() { return this.columnas !== null }
  nuevoArchivo() {}
  continuarEn() {}

  agregarFila(celdas: string[], numeroDeFila?: number) {
    if (!this.columnas) {
      if (celdas.every(c => !c?.trim())) return
      const { columnas, faltan } = reconocerColumnas(this.tipo, celdas)
      if (!faltan.length) {
        this.columnas = columnas
        this.nombres = celdas.map(c => (c ?? '').trim())
        this.acumulador.columnasReconocidas?.(this.nombres, columnas)
        return
      }
      if (!this.mejor || faltan.length < this.mejor.faltan.length) this.mejor = { faltan, nombres: celdas }
      if (++this.mirando >= FILAS_CABECERA) this.sinColumnas()
      return
    }
    if (celdas.every(c => !c?.trim())) return
    this.filas++
    const cols = this.columnas
    this.acumulador.fila(campo => (campo in cols ? (celdas[cols[campo]] ?? '') : ''), numeroDeFila ?? this.filas)
  }

  private sinColumnas(): never {
    const faltan = this.mejor?.faltan ?? Object.keys(COLUMNAS_OTRAS[this.tipo])
    throw new OtraCargaInvalida(`No encontré las columnas ${faltan.map(f => `«${f}»`).join(', ')} en las primeras filas del archivo. `
      + `Van: ${Object.keys(COLUMNAS_OTRAS[this.tipo]).join(', ')}.`, faltan)
  }

  /** Un pedazo de un CSV (puede cortar una línea o un campo entre comillas por la mitad). */
  agregarTexto(texto: string) {
    this.pendiente += texto
    let corte = this.pendiente.lastIndexOf('\n')
    if (corte < 0) return
    const lineas = this.pendiente.slice(0, corte).split('\n')
    this.pendiente = this.pendiente.slice(corte + 1)
    for (const l of lineas) this.linea(l.replace(/\r$/, ''))
    corte = 0
  }

  private linea(l: string) {
    if (this.abierta !== null) { l = `${this.abierta}\n${l}`; this.abierta = null }
    if (!l.trim() && !this.columnas) return
    // Hasta encontrar los nombres de las columnas, el separador sale de cada línea (arriba puede haber un título);
    // desde ahí, el de la cabecera.
    const sep = this.columnas && this.sep !== null ? this.sep : detectarSeparador(l.replace(/^﻿/, ''))
    const celdas = partirLinea(l.replace(/^﻿/, ''), sep)
    if (celdas === null) { this.abierta = l; return }
    this.agregarFila(celdas)
    if (this.columnas && this.sep === null) this.sep = sep
  }

  /** Al final del archivo: la última línea (sin salto) y, si nunca aparecieron los nombres, el error. */
  cerrar() {
    if (this.pendiente || this.abierta !== null) {
      const l = this.pendiente
      this.pendiente = ''
      if (l || this.abierta !== null) this.linea(l)
    }
    if (!this.columnas) this.sinColumnas()
  }

  resultado(): OtraCargaLeida {
    this.cerrar()
    const r = this.acumulador.terminar()
    const columnas = Object.fromEntries(Object.entries(this.columnas!).map(([c, k]) => [c, this.nombres[k] ?? `#${k + 1}`]))
    return { tipo: this.tipo, filasDelArchivo: this.filas, columnas, ...r,
             opciones: { ...r.opciones, columnas: Object.keys(columnas) } }
  }
}

/** Lee un texto entero (un CSV chico, o las pruebas). Pura. */
export function leerTextoDeOtraCarga(tipo: TipoOtraCarga, texto: string, opciones: Record<string, unknown> = {}): OtraCargaLeida {
  const crear = ACUMULADORES[tipo]
  if (!crear) throw new OtraCargaInvalida('Ese tipo de carga no existe')
  const t = new TablaOtraCarga(tipo, crear(opciones))
  t.agregarTexto(texto)
  return t.resultado()
}

/** Lee filas ya partidas (una hoja de Excel, o las pruebas). Pura. */
export function leerFilasDeOtraCarga(tipo: TipoOtraCarga, filas: string[][], opciones: Record<string, unknown> = {}): OtraCargaLeida {
  const crear = ACUMULADORES[tipo]
  if (!crear) throw new OtraCargaInvalida('Ese tipo de carga no existe')
  const t = new TablaOtraCarga(tipo, crear(opciones))
  for (const f of filas) t.agregarFila(f)
  return t.resultado()
}

/**
 * Lee el archivo entero (CSV, Excel .xlsx o un zip con uno de esos) y lo resume para su tipo. En el navegador (usa
 * DecompressionStream para el Excel y el zip). Tira OtraCargaInvalida con qué hacer.
 */
export async function leerOtraCarga(archivo: File, tipo: TipoOtraCarga, opciones: Record<string, unknown> = {},
                                    avance: (bytes: number) => void = () => {}): Promise<OtraCargaLeida> {
  const { tipoDeArchivo, leerTexto } = await import('./texto')
  const { leerExcel } = await import('./xlsx')
  const { entradasDelZip } = await import('./zip')
  const crear = ACUMULADORES[tipo]
  if (!crear) throw new OtraCargaInvalida('Ese tipo de carga no existe')
  const t = new TablaOtraCarga(tipo, crear(opciones))
  const clase = await tipoDeArchivo(archivo, archivo.name)
  let leido = 0
  const contar = (n: number) => { leido += n; avance(leido) }
  if (clase === 'excel') {
    await leerExcel(archivo, t, contar, () => {})
  } else if (clase === 'zip') {
    const e = (await entradasDelZip(archivo, n => /\.(csv|txt|tsv)$/i.test(n) && !n.startsWith('__MACOSX/')))[0]
    if (!e) throw new OtraCargaInvalida('Adentro del zip no hay ningún CSV: cargá el CSV o el Excel suelto.')
    let flujo: ReadableStream<Uint8Array> = archivo.slice(e.inicio, e.inicio + e.tamano).stream()
    if (e.metodo === 8) flujo = flujo.pipeThrough(new DecompressionStream('deflate-raw') as unknown as TransformStream<Uint8Array, Uint8Array>)
    await leerTexto(flujo, t)
  } else if (clase === 'texto') {
    await leerTexto(archivo.stream(), t)
  } else {
    throw new OtraCargaInvalida('Ese archivo es una página, no una planilla: guardalo como .xlsx o como CSV y cargalo de nuevo.')
  }
  return t.resultado()
}

/** Las tandas para /otras-cargas/{id}/filas: {desde, filas} de a 5.000 (el `desde` es para que los errores digan el
 *  número de fila). Pura. */
export function tandas(filas: unknown[][], porTanda = 5000): { desde: number; filas: unknown[][] }[] {
  const salida = []
  for (let k = 0; k < filas.length; k += porTanda) salida.push({ desde: k, filas: filas.slice(k, k + porTanda) })
  return salida
}

// Para los acumuladores de las partes 2 y 3.
export { mesDeNumero, numero }
