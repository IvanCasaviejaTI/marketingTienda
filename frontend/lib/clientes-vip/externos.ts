// ---------------------------------------------------------------------------
// Clientes VIP, etapa 5: leer en el navegador los archivos que no son el del
// mes (lo que se sube en /clientes-vip/externos): el costo por artículo y mes
// y la billetera (el gasto mensual total de cada cliente, o de cada segmento,
// contando lo que gasta afuera, de una fuente externa).
//
// Ivan (22/12/2026): «una cosa es una traba por complicaciones técnicas o
// decisiones mías y otra que no tengas la data». Lo que espera un dato tiene
// su carga: cuando Fidelidad lo tenga, lo sube como venga (CSV con «;», «,»,
// tabulación o «|», o un Excel), como el archivo del mes. Las columnas se
// reconocen por su nombre (sin mayúsculas ni tildes); las filas que no sirven
// se cuentan con su motivo, y nada sale de la PC más que las filas validadas
// (en tandas de 5.000, las mismas que valida el servidor).
//
// - Costos: sku; mes (AAAA-MM o una fecha) y costo unitario sin IVA, o costo
//   total y unidades (costo unitario = total ÷ unidades).
// - Billetera por cliente: número de cliente, gasto mensual y, si viene, el
//   período (mes).
// - Billetera por segmento: dimensión (todos, quintil, tipo, canal, sucursal,
//   estado), valor, gasto mensual, clientes y período (los dos últimos, si
//   vienen).
// Todo puro salvo leerArchivoExterno (que lee el archivo). Lo prueba externos.test.ts.
// ---------------------------------------------------------------------------
import { normalizarColumna } from './columnas'
import { detectarSeparador, leerFecha, mesDeNumero, numero, partirLinea } from './formatos'
import { ArchivoInvalido } from './resumen'
import { leerTexto, tipoDeArchivo } from './texto'
import { leerExcel } from './xlsx'

export type TipoExterno = 'costos' | 'billetera_cliente' | 'billetera_segmento'
export type CampoExterno = 'sku' | 'mes' | 'costo_unitario' | 'costo_total' | 'unidades' | 'id_cliente' | 'gasto_mensual'
  | 'dimension' | 'valor' | 'clientes'

/** Lo que manda el servidor de cada tipo (el cuerpo de POST /clientes-vip/externos). */
export const TIPO_Y_ALCANCE: Record<TipoExterno, { tipo: 'costos' | 'billetera'; alcance: 'articulo' | 'cliente' | 'segmento' }> = {
  costos: { tipo: 'costos', alcance: 'articulo' },
  billetera_cliente: { tipo: 'billetera', alcance: 'cliente' },
  billetera_segmento: { tipo: 'billetera', alcance: 'segmento' },
}

export const DIMENSIONES = ['todos', 'quintil', 'tipo', 'canal', 'sucursal', 'estado'] as const
export const FILAS_POR_TANDA = 5000
const MAX_SKU = 60

// Los nombres de cada columna, ya normalizados («Costo unitario s/IVA» → «costo_unitario_sin_iva»): del más específico
// al más general. Solo nombres exactos: con duda, la pantalla pregunta.
const NOMBRES: Record<CampoExterno, string[]> = {
  sku: ['sku', 'cod_sku', 'codigo_sku', 'cod_articulo', 'codigo_articulo', 'cod_producto', 'codigo_producto', 'ean', 'plu',
        'codigo', 'cod'],
  mes: ['mes', 'periodo', 'mes_ano', 'mes_anio', 'fecha', 'month'],
  costo_unitario: ['costo_unitario_sin_iva', 'costo_unitario_neto', 'costo_unitario', 'costo_unit', 'costo_por_unidad',
                   'cu', 'unit_cost'],
  costo_total: ['costo_total_sin_iva', 'costo_total', 'costo_neto_sin_iva', 'costo_neto', 'costo', 'cmv'],
  unidades: ['unidades', 'cantidad', 'unidades_vendidas', 'qty'],
  id_cliente: ['id_cliente', 'nro_cliente', 'numero_cliente', 'cod_cliente', 'cliente', 'nro_de_cliente', 'numero_de_cliente'],
  gasto_mensual: ['gasto_mensual_sin_iva', 'gasto_mensual', 'gasto_total_mensual', 'gasto_total', 'billetera', 'gasto',
                  'gasto_mensual_total'],
  dimension: ['dimension', 'segmento_tipo', 'corte'],
  valor: ['valor', 'segmento', 'grupo'],
  clientes: ['clientes', 'cantidad_de_clientes', 'n_clientes', 'casos'],
}

/** Lo que tiene que estar en cada tipo (el costo: unitario, o total con unidades). */
const NECESARIOS: Record<TipoExterno, CampoExterno[][]> = {
  costos: [['sku', 'mes', 'costo_unitario'], ['sku', 'mes', 'costo_total', 'unidades']],
  billetera_cliente: [['id_cliente', 'gasto_mensual']],
  billetera_segmento: [['dimension', 'valor', 'gasto_mensual']],
}
const OPCIONALES: Record<TipoExterno, CampoExterno[]> = {
  costos: [],
  billetera_cliente: ['mes'],
  billetera_segmento: ['clientes', 'mes'],
}

export type MotivoExterno = 'sinSku' | 'skuRaro' | 'mesIlegible' | 'mesFuturo' | 'costoNegativo' | 'sinUnidades'
  | 'sinCosto' | 'clienteNoNumero' | 'gastoNoNumero' | 'dimensionRara' | 'sinValor' | 'filaVacia'

export type ResultadoExterno = {
  tipo: TipoExterno
  /** Las filas como las valida el servidor: costos [sku, mes, costo_unitario]; billetera por cliente [id, gasto,
   *  período | null]; por segmento [dimensión, valor, gasto, clientes | null, período | null]. */
  filas: (string | number | null)[][]
  /** Los meses (costos) o los períodos (billetera) que trae; vacío si la billetera no dice el período. */
  meses: string[]
  /** Qué columna del archivo fue cada dato (para mostrarlo antes de cargar). */
  columnas: Partial<Record<CampoExterno, string>>
  leidas: number
  descartadas: number
  motivos: Partial<Record<MotivoExterno, number>>
  /** Las primeras que no entran: su número (la cabecera es la 1), el motivo y qué decía. */
  primeras: { fila: number; motivo: MotivoExterno; dato: string }[]
}

/** Qué dato es una columna, por su nombre (o null). Pura. */
export function campoDe(nombre: string, tipo: TipoExterno): CampoExterno | null {
  const n = normalizarColumna(nombre)
  const validos = new Set([...NECESARIOS[tipo].flat(), ...OPCIONALES[tipo]])
  for (const campo of Object.keys(NOMBRES) as CampoExterno[]) {
    if (validos.has(campo) && NOMBRES[campo].includes(n)) return campo
  }
  return null
}

/** «2026-11», «11/2026», una fecha o una serie de Excel → «AAAA-MM» (null si no se entiende). Pura. */
export function mesExterno(texto: string): string | null {
  const t = (texto ?? '').trim()
  const mmAAAA = /^(\d{1,2})[-/.](\d{4})$/.exec(t)
  if (mmAAAA) {
    const m = Number(mmAAAA[1])
    return m >= 1 && m <= 12 ? `${mmAAAA[2]}-${String(m).padStart(2, '0')}` : null
  }
  const n = leerFecha(t)
  if (n <= 0) return null
  const mes = mesDeNumero(n)
  const m = Number(mes.slice(5))
  return m >= 1 && m <= 12 && mes >= '2000-01' ? mes : null
}

export class LectorExterno {
  private idx: Partial<Record<CampoExterno, number>> | null = null
  private sep = ''
  private resto = ''
  private filasMiradas = 0
  private linea = 0
  private readonly mesActual: string
  private readonly vistos = new Set<string>()
  readonly r: ResultadoExterno

  constructor(readonly tipo: TipoExterno, hoy: Date = new Date()) {
    this.mesActual = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, '0')}`
    this.r = { tipo, filas: [], meses: [], columnas: {}, leidas: 0, descartadas: 0, motivos: {}, primeras: [] }
  }

  get leyoAlgunaCabecera(): boolean {
    return this.idx !== null
  }

  nuevoArchivo(): void {
    this.idx = null
    this.linea = 0
    this.filasMiradas = 0
  }

  continuarEn(): void {
    this.linea = 0
  }

  /** Un pedazo de texto de un CSV (de cualquier tamaño: las líneas se juntan). */
  agregarTexto(texto: string): void {
    const todo = this.resto + texto
    const lineas = todo.split(/\r\n|\n|\r/)
    this.resto = lineas.pop() ?? ''
    for (const l of lineas) this.lineaDeTexto(l)
  }

  private lineaDeTexto(l: string): void {
    if (!this.sep) {
      if (!l.trim()) { this.linea++; return }
      this.sep = detectarSeparador(l)
    }
    this.agregarFila(partirLinea(l, this.sep) ?? l.split(this.sep))
  }

  /** Una fila ya en celdas (de una hoja de Excel o de un CSV). */
  agregarFila(celdas: string[], fila?: number): void {
    this.linea = fila ?? this.linea + 1
    if (!this.idx) return this.buscarCabecera(celdas)
    if (!celdas.some(c => (c ?? '').trim())) return
    this.r.leidas++
    this.dato(celdas)
  }

  private buscarCabecera(celdas: string[]): void {
    this.filasMiradas++
    const idx: Partial<Record<CampoExterno, number>> = {}
    celdas.forEach((c, k) => {
      const campo = campoDe(c ?? '', this.tipo)
      if (campo && idx[campo] === undefined) idx[campo] = k
    })
    // El costo total no cuenta si está el unitario.
    if (idx.costo_unitario !== undefined) delete idx.costo_total
    if (NECESARIOS[this.tipo].some(grupo => grupo.every(c => idx[c] !== undefined))) {
      this.idx = idx
      for (const [campo, k] of Object.entries(idx) as [CampoExterno, number][]) this.r.columnas[campo] = (celdas[k] ?? '').trim()
      return
    }
    if (this.filasMiradas >= 50) {
      const faltan = NECESARIOS[this.tipo][0].filter(c => idx[c] === undefined)
      throw new ArchivoInvalido(`No encontré las columnas del archivo: faltan ${faltan.join(', ')}. Revisá los nombres de la primera fila.`)
    }
  }

  private descartar(motivo: MotivoExterno, dato: string): void {
    this.r.descartadas++
    this.r.motivos[motivo] = (this.r.motivos[motivo] ?? 0) + 1
    if (this.r.primeras.length < 5) this.r.primeras.push({ fila: this.linea, motivo, dato: (dato ?? '').trim().slice(0, 40) })
  }

  private mes(c: string[], obligatorio: boolean): string | null | false {
    const k = this.idx!.mes
    if (k === undefined || !(c[k] ?? '').trim()) {
      if (obligatorio) { this.descartar('mesIlegible', ''); return false }
      return null
    }
    const m = mesExterno(c[k])
    if (!m) { this.descartar('mesIlegible', c[k]); return false }
    if (m > this.mesActual) { this.descartar('mesFuturo', c[k]); return false }
    return m
  }

  private dato(c: string[]): void {
    const i = this.idx!
    const celda = (campo: CampoExterno) => (i[campo] === undefined ? '' : (c[i[campo]!] ?? '').trim())
    if (this.tipo === 'costos') {
      const sku = celda('sku')
      if (!sku) return this.descartar('sinSku', '')
      if (sku.length > MAX_SKU || /[;"\n\r]/.test(sku)) return this.descartar('skuRaro', sku)
      const mes = this.mes(c, true)
      if (mes === false || mes === null) return
      // Una celda de costo vacía (o sin un número) no es costo 0: ese artículo saldría con margen 100%. No entra.
      let costo: number
      if (i.costo_unitario !== undefined) {
        if (!/\d/.test(celda('costo_unitario'))) return this.descartar('sinCosto', celda('costo_unitario'))
        costo = numero(celda('costo_unitario'))
      } else {
        if (!/\d/.test(celda('costo_total'))) return this.descartar('sinCosto', celda('costo_total'))
        const unidades = numero(celda('unidades'))
        if (!(unidades > 0)) return this.descartar('sinUnidades', celda('unidades'))
        costo = numero(celda('costo_total')) / unidades
      }
      if (costo < 0) return this.descartar('costoNegativo', String(costo))
      this.r.filas.push([sku, mes, Math.round(costo * 10_000) / 10_000])
      this.vistos.add(mes)
      return
    }
    const gastoTexto = celda('gasto_mensual')
    const gasto = numero(gastoTexto)
    if (!gastoTexto || !(gasto >= 0)) return this.descartar('gastoNoNumero', gastoTexto)
    const mes = this.mes(c, false)
    if (mes === false) return
    if (mes) this.vistos.add(mes)
    if (this.tipo === 'billetera_cliente') {
      const texto = celda('id_cliente')
      const id = Number(texto.replace(/[.\s]/g, ''))
      if (!Number.isSafeInteger(id) || id <= 0) return this.descartar('clienteNoNumero', texto)
      this.r.filas.push([id, Math.round(gasto), mes])
      return
    }
    const dimension = normalizarColumna(celda('dimension'))
    if (!(DIMENSIONES as readonly string[]).includes(dimension)) return this.descartar('dimensionRara', celda('dimension'))
    const valor = celda('valor') || (dimension === 'todos' ? 'Todos' : '')
    if (!valor) return this.descartar('sinValor', '')
    const clientesTexto = celda('clientes')
    this.r.filas.push([dimension, valor.slice(0, 120), Math.round(gasto), clientesTexto ? Math.round(numero(clientesTexto)) : null, mes])
  }

  terminar(): ResultadoExterno {
    if (this.resto) {
      this.lineaDeTexto(this.resto)
      this.resto = ''
    }
    if (!this.idx) throw new ArchivoInvalido('No encontré las columnas del archivo: revisá los nombres de la primera fila.')
    this.r.meses = [...this.vistos].sort()
    if (!this.r.filas.length) throw new ArchivoInvalido('El archivo no tiene filas que sirvan.')
    return this.r
  }
}

/** Lee un texto entero (para las pruebas y los CSV chicos). Pura. */
export function leerTextoExterno(texto: string, tipo: TipoExterno, hoy?: Date): ResultadoExterno {
  const l = new LectorExterno(tipo, hoy)
  l.agregarTexto(texto)
  return l.terminar()
}

/** Las filas en tandas para POST /clientes-vip/externos/{id}/filas. Pura. */
export function tandas<T>(filas: T[], n = FILAS_POR_TANDA): T[][] {
  const salida: T[][] = []
  for (let k = 0; k < filas.length; k += n) salida.push(filas.slice(k, k + n))
  return salida
}

/** Lee el archivo (CSV o Excel) de una carga externa. */
export async function leerArchivoExterno(archivo: File, tipo: TipoExterno): Promise<ResultadoExterno> {
  const l = new LectorExterno(tipo)
  const t = await tipoDeArchivo(archivo, archivo.name)
  if (t === 'excel') await leerExcel(archivo, l, () => {}, () => {})
  else if (t === 'texto') await leerTexto(archivo.stream(), l)
  else throw new ArchivoInvalido('Para estos datos va un CSV o un Excel (.xlsx), no un zip ni una página.')
  return l.terminar()
}
