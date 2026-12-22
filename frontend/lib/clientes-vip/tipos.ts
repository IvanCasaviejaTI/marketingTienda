// Lo que devuelve /clientes-vip (backend/app/services/clientes_vip.py).

export const SEGMENTOS = ['Creciendo', 'Estable', 'Nuevo', 'Bajando', 'En riesgo', 'Perdido'] as const
export type Segmento = (typeof SEGMENTOS)[number]

/** Qué quiere decir cada segmento, en una línea (lo mismo que `perfil` en el servidor). */
export const QUE_ES: Record<Segmento, string> = {
  Creciendo: 'Sus últimos 3 meses subieron más de 10% contra los 3 de antes',
  Estable: 'Compra parecido a los meses anteriores',
  Nuevo: 'Empezó a comprar en los últimos 3 meses',
  Bajando: 'Sus últimos 3 meses bajaron entre 10% y 40%',
  'En riesgo': 'No compró el último mes, o sus compras cayeron más de 40%',
  Perdido: 'No compra hace 3 meses o más',
}

export type KpiMes = {
  mes: string; venta: number; margen: number; clientes: number; tickets: number; unidades: number
  venta_ecommerce: number; venta_smart: number; venta_marca_propia: number
  ticket_promedio: number; frecuencia: number
}

export type FilaDimension = {
  valor: string; venta_mes: number; clientes_mes: number; venta_3m: number; venta_3m_antes: number
  margen_3m: number | null; contra_3m_antes: number | null; contra_anio_anterior: number | null
}

export type SegmentoResumen = {
  segmento: Segmento; clientes: number; venta_3m: number; venta_3m_antes: number; venta_esperada: number
}

export type Prediccion = {
  mes: string; venta: number; desde?: number; hasta?: number; margen_error?: number
  contra_este_mes?: number | null; contra_anio_anterior?: number | null; como?: string
}

export type Informe = {
  id: number; mes: string; analisis: string; prediccion: Prediccion | Record<string, never>
  con_ia: boolean; enviado_a: number; autor: string; fecha: string | null
}

export type NotaDeMemoria = {
  id: number; tema: string; texto: string; fuente: string; activo: boolean; fecha: string | null; actualizado: string | null
}

export type Carga = {
  id: number; archivo: string; meses: string[]; filas_archivo: number; filas: number; clientes: number
  venta: number; estado: 'cargando' | 'lista'; subido_por: string | null; fecha: string | null
}

export type Tablero = {
  ultimo_mes: string | null
  meses: KpiMes[]
  dimensiones: Record<'categoria' | 'sucursal' | 'canal' | 'marca_propia', FilaDimension[]>
  segmentos: SegmentoResumen[]
  prediccion: Prediccion | null
  prediccion_valentina: Prediccion | null
  memoria: number
  informe: Informe | null
  cargas: Carga[]
  clientes: number
}

export type ClienteVip = {
  id_cliente: number; segmento: Segmento; riesgo: number; venta_esperada: number; venta_12m: number
  venta_3m: number; venta_3m_antes: number; margen_12m: number; tickets_12m: number; meses_con_compra: number
  ultimo_mes: string | null; sucursal: string | null; categoria: string | null; parte_ecommerce: number
  /** Con la lista de un mes: lo que compró ese mes. */
  mes?: DelMes
  /** Etapa 3 (Carolina): cómo estaba en el mes (o en el último), como lo calculó el trabajo de la etapa 2. */
  perfil?: PerfilDelCliente | null
}

/** El perfil de un cliente en un mes (etapa 3): quintil de gasto (5: el 20% que más gasta; null: no compró en 12
 *  meses), canal principal (null: no se sabe o no compró), la parte online de sus compras de 12 meses, el tipo, la
 *  sucursal principal y el estado de ese mes. La lista y la ficha lo leen tal cual (no se recalcula). */
export type PerfilDelCliente = {
  mes: string; sucursal: string | null; canal: 'Salón' | 'Ecommerce' | null; online_pct: number | null
  /** Si el archivo de ese mes trae la venta online de cada cliente (sin eso, el canal va «Acá va»). */
  hay_canal?: boolean
  estado: string; quintil: number | null; tipo: string; venta_12m: number
}

/** Lo de un cliente en un mes (la lista con `mes`). */
export type DelMes = {
  mes: string; venta: number; margen: number; unidades: number; tickets: number; dias: number; sucursal: string | null
}

/**
 * Los meses hasta el elegido (para los indicadores de ese mes: el último de la
 * lista es el elegido y el anterior y el del año anterior siguen estando). Sin
 * mes, todos. Pura.
 */
export function mesesHasta(meses: KpiMes[], mes: string | null): KpiMes[] {
  if (!mes) return meses
  const hasta = meses.filter((m) => m.mes <= mes)
  return hasta.length ? hasta : meses
}

/** Lo de un mes por categoría, sucursal…: solo lo que vendió ese mes, de mayor a menor. Pura. */
export function delMes(filas: FilaDimension[]): FilaDimension[] {
  return filas.filter((f) => f.venta_mes > 0).sort((a, b) => b.venta_mes - a.venta_mes)
}

/** Lo que Valentina ve y predice de un cliente (lo publica desde la nube). */
export type LoQueVeValentina = {
  mes: string; riesgo_abandono: number | null; proxima_categoria: string | null; probabilidad_proxima: number | null
  potencial_mensual: number | null; descubrio: string | null; dejo: string | null; frecuencia: string | null
  mix: string | null; accion: string | null
}

export type MesDeCliente = {
  mes: string; venta: number; margen: number; unidades: number; tickets: number; dias: number
  venta_ecommerce: number; venta_smart: number; venta_marca_propia: number; sucursal: string | null
  categorias: { nombre: string; venta: number }[]
}

const MESES_CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']
const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

/**
 * El nombre de un mes en el eje de la gráfica, cuando entran todos (Ivan, 15/12/2026: «la gráfica no
 * tiene los nombres abreviados de los meses»): «oct», y con el año en enero y en el primero
 * («ene 26», «dic 24»), así no se repite en cada mes. Pura.
 */
export function mesDelEje(mes: string, indice: number): string {
  const [a, m] = mes.split('-')
  const corto = MESES_CORTOS[Number(m) - 1] ?? mes
  return indice === 0 || m === '01' ? `${corto} ${a.slice(2)}` : corto
}

/** Si en ese ancho (px) entran los nombres de todos los meses, uno por barra. Pura. */
export function entranTodosLosMeses(ancho: number, barras: number): boolean {
  return ancho > 0 && barras > 0 && (ancho - 64) / barras >= 30
}

/** "2026-10" → "oct 26" */
export function mesCorto(mes: string): string {
  const [a, m] = mes.split('-')
  return `${MESES_CORTOS[Number(m) - 1]} ${a.slice(2)}`
}

/** "2026-10" → "octubre 2026" */
export function mesLargo(mes: string): string {
  const [a, m] = mes.split('-')
  return `${MESES[Number(m) - 1]} ${a}`
}

/** Plata en corto: $ 280,4 M · $ 45.300 */
export function plata(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—'
  const abs = Math.abs(n)
  if (abs >= 1_000_000) return `$ ${(n / 1_000_000).toLocaleString('es-UY', { maximumFractionDigits: 1 })} M`
  return `$ ${Math.round(n).toLocaleString('es-UY')}`
}

/** Las rayas del eje de un gráfico de plata, todas en la misma unidad, como
 *  `plata`: en millones si el valor más alto llega al millón y, si no, en pesos.
 *  Con ventas de miles las cinco rayas decían «0 M» (H-087, 26/11/2026). Con
 *  dos decimales, 0,65 M y 1,3 M ya no dicen las dos «1 M». */
export function ejeDePlata(maximo: number): (v: number) => string {
  if (Math.abs(maximo) >= 1_000_000) {
    return (v) => `${(v / 1_000_000).toLocaleString('es-UY', { maximumFractionDigits: 2 })} M`
  }
  return (v) => v.toLocaleString('es-UY', { maximumFractionDigits: 2 })
}

export function numero(n: number | null | undefined, decimales = 0): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—'
  return n.toLocaleString('es-UY', { maximumFractionDigits: decimales, minimumFractionDigits: decimales })
}

/** Los meses de `desde` a `hasta` ("AAAA-MM"), los dos incluidos. */
export function mesesEntre(desde: string, hasta: string): string[] {
  const salida: string[] = []
  let [a, m] = desde.split('-').map(Number)
  const [ah, mh] = hasta.split('-').map(Number)
  while (a < ah || (a === ah && m <= mh)) {
    salida.push(`${a}-${String(m).padStart(2, '0')}`)
    m++
    if (m > 12) { m = 1; a++ }
  }
  return salida
}

export function variacion(ahora: number | null | undefined, antes: number | null | undefined): number | null {
  if (!ahora || !antes) return null
  return Math.round(1000 * (ahora / antes - 1)) / 10
}
