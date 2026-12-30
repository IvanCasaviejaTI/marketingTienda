// Lo que devuelve /clientes-vip (backend/app/services/clientes_vip.py).
import type { AlertaDeLaFila } from './alertas'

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
  /** Su estado contra su propia historia y, si está en alerta, el motivo (30/12/2026). */
  alerta?: AlertaDeLaFila | null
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

/** El mes AAAA-MM, `k` meses antes. Pura. */
function mesesAntes(mes: string, k: number): string {
  const [a, m] = mes.split('-').map(Number)
  const t = a * 12 + (m - 1) - k
  return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, '0')}`
}

/**
 * Lo que un cliente dejó de comprar (pedido de Fidelidad, 22/12/2026, punto 4: «qué categorías dejó de comprar un
 * cliente específico»). La ficha trae, de cada mes, sus 3 categorías principales: «dejó» es una que estuvo entre ellas en
 * los 9 meses de antes y en ninguno de los últimos 3 (hasta `ultimo`, el último mes con datos), con lo que gastó antes y
 * el último mes en que apareció; de la que más pesaba a la que menos. Pura.
 */
export function categoriasQueDejo(
  meses: readonly { mes: string; categorias: readonly { nombre: string; venta: number }[] }[], ultimo: string, n = 8,
): { nombre: string; ventaAntes: number; ultimoMes: string }[] {
  const recientes = new Set([0, 1, 2].map((k) => mesesAntes(ultimo, k)))
  const desde = mesesAntes(ultimo, 11)
  const antes = new Map<string, { venta: number; ultimo: string }>()
  const ahora = new Set<string>()
  for (const m of meses) {
    if (m.mes < desde || m.mes > ultimo) continue
    for (const c of m.categorias) {
      if (!c.nombre || !(c.venta > 0)) continue
      if (recientes.has(m.mes)) { ahora.add(c.nombre); continue }
      const x = antes.get(c.nombre) ?? { venta: 0, ultimo: m.mes }
      antes.set(c.nombre, { venta: x.venta + c.venta, ultimo: m.mes > x.ultimo ? m.mes : x.ultimo })
    }
  }
  return [...antes]
    .filter(([nombre]) => !ahora.has(nombre))
    .sort((a, b) => b[1].venta - a[1].venta || a[0].localeCompare(b[0]))
    .slice(0, n)
    .map(([nombre, x]) => ({ nombre, ventaAntes: x.venta, ultimoMes: x.ultimo }))
}

export function variacion(ahora: number | null | undefined, antes: number | null | undefined): number | null {
  if (!ahora || !antes) return null
  return Math.round(1000 * (ahora / antes - 1)) / 10
}

// ---------------------------------------------------------------------------
// Etapa 6 (tarjetas #14, #15 y #16): las rutas de app/api/routes/clientes_vip_etapa6.py. Lo que depende de un dato
// que falta trae `aca_va` (qué falta y quién lo pasa) en vez de un número.
// ---------------------------------------------------------------------------

/** `fallo`: el último cálculo aparte (Selección o Loyalty) no terminó; lo de antes queda, con el aviso. */
export type EstadoPiezaVip = 'falta' | 'cargado' | 'parcial' | 'calculando' | 'fallo'

export type PiezaEtapa6Vip = {
  clave: 'persona' | 'documentos' | 'tienda' | 'todos' | 'regla' | 'loyalty' | 'marca_propia' | 'salesforce'
  nombre: string
  estado: EstadoPiezaVip
  quien: string
  tarjeta: string
  columnas: string[]
  aca_va: string | null
  /** El código de un «Acá va» fijo, para mostrarlo en el idioma de la pantalla (textos.ts). Lo mismo los demás `*_clave`. */
  aca_va_clave?: string | null
  ultima: { id: number; fecha: string | null; filas: number; archivo: string; cobertura?: unknown; resultado: Record<string, unknown> } | null
  cobertura?: Record<string, unknown>
  [extra: string]: unknown
}

export type EstadoEtapa6Vip = { piezas: PiezaEtapa6Vip[]; faltan: string[] }

export type OtraCargaVip = {
  id: number; tipo: string; archivo: string; filas: number; filas_archivo: number; estado: 'cargando' | 'lista' | 'fallo'
  creada: string | null; terminada: string | null; contadores: Record<string, number>; resultado: Record<string, unknown>
  opciones: Record<string, unknown>
}

/** La ficha (etapa 6, #14): el sexo, el tramo de hoy y la edad como rango. Nunca la fecha. */
export type PersonaDeLaFichaVip = {
  sexo: string | null
  tramo: string | null
  edad_aproximada: { desde: number; hasta: number; texto: string } | null
  fecha_rara: boolean
  fuente_sexo: string | null
  fuente_edad: string | null
  regla: string
  regla_clave?: string | null
}

/** Cómo se reparte un grupo: `pct` de cada valor y el del «sin dato» van sobre todos los del grupo (suman 100%);
 *  `pct_de_los_con_dato`, sobre los que tienen el dato. */
export type RepartoPctVip = {
  con_dato: number; de: number; sin_dato: { etiqueta: string; pct: number | null }
  valores: { valor: string; pct: number | null; pct_de_los_con_dato: number | null }[]; base: string; regla?: string
  regla_clave?: string | null
} | { aca_va: string; aca_va_clave?: string | null; rearmando?: boolean }

/** Un peso: exacto (`pct`) o, si la tienda vino con IVA, el rango [VIP × 1,00 / T, VIP × 1,22 / T] (hay venta exenta,
 *  de 10% y de 22%) y `pct` en el medio. */
export type PesoVip = { pct: number | null; rango: [number, number] | null }

export type FilaPesoVip = PesoVip & { valor: string; vip: number; tienda: number }

export type CruceVip = {
  filas: FilaPesoVip[]
  no_cruzan: { vip: { valor: string; venta: number; pct_de_la_venta_vip: number | null }[]
               tienda: { valor: string; venta: number; pct_de_la_venta_tienda: number | null }[] }
}

/** GET /tienda/peso: sin la venta de la tienda, solo `aca_va`. */
export type PesoEnLaTiendaVip = {
  aca_va?: string
  aca_va_clave?: string | null
  meses: (PesoVip & { mes: string; venta_vip: number; venta_tienda: number; con_iva: boolean
                      variacion_puntos: { valor: number; rango: [number, number] | null } | null
                      tienda_var_pct: number | null; vip_var_pct: number | null; frase: string | null
                      /** Un año vino con IVA y el otro sin IVA: la variación de la tienda no se compara. */
                      aviso: string | null; aviso_clave?: string | null })[]
  mes?: string
  detalle?: { categoria: CruceVip; sucursal: CruceVip | null }
  con_iva?: boolean
  es_estimacion?: boolean
  regla?: string
  regla_clave?: string | null
  aviso?: string | null
  sin_vip?: string[]
}

export type ReglaDeSeleccionVip = {
  desde: string; hasta: string; criterio: 'top' | 'monto'; n?: number | null; monto_min?: number; meses_min?: number
}

export type LadoDeSeleccionVip = { clientes: number; venta_hoy: number; venta_entonces: number }

/** Una parte de la caída: el valor y, si es una estimación con rango, su 90%. */
export type ParteDeLaCaidaVip = { valor: number; rango?: [number, number] } | null

/** GET /tienda/seleccion: sin la venta de todos los clientes, `aca_va`; mientras se calcula, `calculando`. */
export type SeleccionVip = {
  estado: { estado: string; error?: string | null; segundos?: number | null; pico_mb?: number | null; terminado?: string | null }
  regla_cargada: (ReglaDeSeleccionVip & { cargada?: string }) | null
  aca_va?: string | null
  aca_va_clave?: string | null
  calculando?: boolean
  fallo?: boolean
  mensaje?: string
  desactualizado?: boolean
  calidad?: { vip: number; vip_en_el_archivo: number; pct: number | null; clientes_en_el_resumen: number
              clientes_total: number | null; tope: number; trimestres: string[]; completos?: boolean[]; aviso: string | null }
  /** La coincidencia de una regla cargada mira los dos lados: |elegidos ∩ VIP| / max(elegidos, VIP). */
  regla?: { origen: 'cargada' | 'deducida'; texto?: string; ventana?: string; coincidencia?: number; aca_va?: string
            elegidos?: number; vip_que_elige_pct?: number; elegidos_que_son_vip_pct?: number | null
            /** La regla no empieza o no termina con un trimestre: se calcula con los trimestres que la cubren. */
            aviso_ventana?: string
            coincidencias?: { desde: number; ventana: string; coincidencia: number }[] }
  hoy?: { ventana_entonces: string; ventana_hoy: string; seguirian: LadoDeSeleccionVip; saldrian: LadoDeSeleccionVip
          entrarian: LadoDeSeleccionVip; umbral_entonces: number | null; umbral_hoy: number | null
          aviso_tope: string | null; regla: string; regla_clave?: string | null }
  /** P está a la misma distancia antes de S que L después (`horizonte_trimestres`). */
  caida?: { es_estimacion: true; regla: string; regla_clave?: string | null; supuesto: string; supuesto_clave?: string | null; ventanas: { S: string; L: string; P?: string }
            horizonte_trimestres?: number
            V_S: number; V_L: number; D: number; g: number | null; dejaron?: number; siguen_menos?: number
            A?: ParteDeLaCaidaVip; B?: ParteDeLaCaidaVip; C?: ParteDeLaCaidaVip; BC?: ParteDeLaCaidaVip
            p?: number; p_rango?: [number, number]; aca_va?: string; aca_va_clave?: string | null }
}

/** Un intervalo: el valor y su rango del 95%. */
type ConRango = { diferencia_puntos: number | null; rango_puntos: [number | null, number | null] }

/** GET /loyalty/resumen: sin Loyalty, `aca_va`; mientras se calcula, `calculando`; si falló, `fallo` y `mensaje`. */
export type LoyaltyVip = {
  aca_va?: string; aca_va_clave?: string | null; calculando?: boolean; fallo?: boolean; mensaje?: string; desactualizado?: boolean
  estado: { estado: string; error?: string | null }
  /** El archivo no trajo la cantidad de canjes: cada mes con puntos canjeados cuenta como 1. */
  canjes_aproximados?: { filas: number; aviso: string }
  T?: string
  meses?: { mes: string; puntos_ganados: number; puntos_canjeados: number; canjes: number; socios_con_canje: number
            vip_activos: number | null; pct_activos_que_canjearon: number | null }[]
  mes_pedido?: LoyaltyVip['meses'] extends (infer F)[] | undefined ? F | null : never
  canje_y_permanencia?: {
    /** Con meses que faltan: el código y los meses, para nombrarlos en el idioma de la pantalla (textos.ts). */
    aca_va_params?: { meses?: string[]; mas?: boolean; desde?: string; hasta?: string } | null
    aca_va?: string; aca_va_clave?: string | null; mes?: string; base?: string; despues?: string; clientes?: number
    canjearon?: number; es_estimacion?: true; regla: string; regla_clave?: string | null
    por_quintil?: (Partial<ConRango> & { quintil: number; canjearon: number; no_canjearon: number
                   siguieron_canje_pct?: number; siguieron_sin_canje_pct?: number; diferencia_venta?: number
                   rango_venta?: [number, number]; sin_montos?: string
                   /** Menos de 10 de un lado: solo cuántos son (ni el % que siguió ni la diferencia). */
                   pocos?: string })[]
    ponderada?: (ConRango & { diferencia_venta?: number; rango_venta?: [number, number] }) | null
    /** Por qué no hay ponderada (menos de 10 de un lado en algún quintil). */
    sin_ponderada?: string | null
  }
  cobertura?: { socios_vip: number; vip: number; pct: number | null; desde: string; hasta: string; meses: number
                faltan: string[] }
  /** Con el filtro general: lo del grupo en los meses del blob (solo totales; con menos de 10, solo cuántos son). */
  grupo?: LoyaltyDeUnGrupoVip & { texto: string; sobre: string; mes_del_grupo: string; aviso?: string; aviso_clave?: string | null
                                  regla?: string
                                  regla_clave?: string | null }
  /** Lo mismo de todos los VIP del perfil (la misma medida y los mismos meses): para comparar con el grupo. */
  todos_los_vip?: LoyaltyDeUnGrupoVip
}

export type LoyaltyDeUnGrupoVip = {
  clientes: number; desde?: string; hasta?: string; con_movimientos?: number; puntos_ganados?: number
  puntos_canjeados?: number; canjes?: number; canjearon?: number; pct_que_canjeo?: number | null
}

export type MarcaPropiaVip = {
  articulos: number; de_marca_propia: number; regla: string; aca_va?: string
  cobertura: { mes: string; antes_pct: number | null; despues_pct: number | null; articulos_del_catalogo: number
               completados: number } | null
}

/** GET /salesforce/estado: nunca un valor de la configuración ni un documento, solo conteos. */
export type SalesforceVip = {
  configurada: boolean; clave_de_cedulas: boolean; corriendo: boolean; automatica: boolean
  aca_va?: string; aca_va_clave?: string | null; aviso?: string
  ultima: { estado: string; error: string | null; terminado: string | null } | null
  cruce: {
    fecha: string; parcial: boolean; socios_vip_en_salesforce: number; contactos_leidos: number; cruzan: number
    por_campo: { documento: number; contact_key: number; external_id: number }; ambiguos: number
    sin_documento: number; documento_invalido: number; nuestros_vip: number
    /** De los nuestros: cruzaron (con la marca), sin cédula cargada (no se sabe nada) y con cédula sin cruce (socio
     *  sin la marca o contacto sin el documento: no se sabe cuál). */
    nuestros_con_la_marca: number; nuestros_sin_cedula: number; nuestros_con_cedula_sin_cruce: number
    regla_marca: string; regla_marca_clave?: string | null; anios_completados: number; meses_de_tickets: string[]
    regla_tickets: string; regla_tickets_clave?: string | null
    /** Solo meses cerrados. Con menos de 10 clientes en el mes, solo `clientes` y `aviso`. */
    tickets: ({ mes: string; clientes: number; aviso: string; aviso_clave?: string | null } | {
      mes: string; tickets: number; total: number; puntos: number; clientes: number
      venta_vip_de_esos_clientes: number | null
      pct_de_la_venta_vip: { es_estimacion: true; rango: [number, number]; regla: string } | null })[]
    muestra_de_lineas: { tickets_de_la_muestra: number; lineas: number; con_articulo: number; en_el_catalogo: number }
  } | null
}

/** La ficha (etapa 6, #16): Loyalty de los meses que trajo y Salesforce. */
export type LoyaltyDeLaFichaVip = { desde: string; hasta: string; socio: boolean; texto?: string; puntos_ganados?: number
                                    puntos_canjeados?: number; canjes?: number; ultimo_canje?: string | null }
/** `socio` y `marca_vip` en null cuando no se sabe: sin cédula (`aca_va`) o con cédula y sin cruce (`texto`). */
export type SalesforceDeLaFichaVip = { socio: boolean | null; marca_vip: boolean | null; actualizado?: string | null
                                       texto?: string; aca_va?: string; aca_va_clave?: string | null }

/** Ecosistema, etapa 4: si el cliente compró con promoción y cuánto descuento usó, de sus últimos 12 meses que vinieron
 *  con el dato (`desde` a `hasta`); sin ninguno, el «Acá va». `descuento` en null: ningún mes trajo el monto. */
export type PromoDelClienteVip = { hay: false; aca_va: string; aca_va_clave?: string | null } | {
  hay: true; desde: string; hasta: string; meses_con_dato: number; meses_con_promo: number; compro_con_promo: boolean
  venta: number; venta_con_promo: number; parte_con_promo: number | null; descuento: number | null; meses_con_descuento: number
  regla: string; regla_clave?: string | null
}

/** Ecosistema, etapa 4: de todos los VIP de un mes, cuántos compraron con promoción, qué parte de la venta y cuánto
 *  descuento. Con menos de 10 clientes con promoción, sin montos (`aviso`). */
export type PromoDelMesVip = { mes: string; hay: false; aca_va: string; aca_va_clave?: string | null } | {
  mes: string; hay: true; clientes: number; con_promo: number; pct_clientes: number | null
  regla: string; regla_clave?: string | null; aviso?: string; aviso_clave?: string | null
  venta?: number; venta_con_promo?: number; parte_con_promo?: number | null; descuento?: number | null
}

/** Con menos de 10 clientes en el perfil, `composicion` es null y va `aviso` (solo cuántos son). */
export type ComposicionDelGrupoVip = {
  grupo: string; clave: string; mes: string; clientes_del_grupo: number; en_el_perfil: number; sobre: string
  composicion: Record<'sexo' | 'edad' | 'quintil' | 'canal' | 'tipo', RepartoPctVip> | null
  aviso?: string
}
