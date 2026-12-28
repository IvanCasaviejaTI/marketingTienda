// Clientes VIP, etapa 5 en la pantalla (23/12/2026, tarjeta #19 de Fidelidad: Carolina Andreani y Emilia Perdomo).
// Lo que devuelve cada pedido (backend/app/api/routes/clientes_vip_etapa5.py) y lo puro que usan las herramientas:
// las claves de lo guardado, «menos de 10 clientes» en lugar de un monto, los niveles de confianza, la matriz de
// estados como lista (celular), la cascada del margen, la serie de cada día y las líneas de estado de la entrada.
// Sin promociones en ningún texto. Lo prueba etapa5.test.ts (npm run test:clientes-vip).
import type { InfoDelFiltro } from './filtro'

// ---------------------------------------------------------------------------
// Lo común
// ---------------------------------------------------------------------------

/** Lo que falta para un cuadro, como lo manda el servidor (reglas.aca_va). */
export type AcaVaDelServidor = { aca_va: string; falta: string; quien: string; como?: string | null }
/** Un cuadro que puede venir con sus datos o con su «Acá va». */
export type ConAcaVa<T> = ({ disponible: true } & T) | ({ disponible: false } & AcaVaDelServidor)
/** El grupo del filtro con menos de 10 clientes: sin montos. */
export type GrupoChico = { grupo_chico: true; aviso: string; aviso_clave?: string | null; clientes: number; filtro?: InfoDelFiltro | null }

/** Hasta dónde un número describe a pocos clientes: con menos, va «menos de 10 clientes» y no el monto. */
export const POCOS = 10

/** Si una fila (o un grupo) viene sin montos porque son menos de 10 clientes. Pura. */
export function esChico(x: { pocos_clientes?: boolean | null; grupo_chico?: boolean | null } | null | undefined): boolean {
  return !!x && (x.pocos_clientes === true || x.grupo_chico === true)
}

/** El grupo chico (con filtro y menos de 10 clientes) en lugar de la respuesta. Pura. */
export function esGrupoChico(x: unknown): x is GrupoChico {
  return !!x && typeof x === 'object' && (x as { grupo_chico?: unknown }).grupo_chico === true
}

/** El monto de una fila o, si es de pocos clientes (o no vino), null: la pantalla dice «menos de 10 clientes» y nunca
 *  un 0 ni una raya que se lea como cero. Pura. */
export function montoOChico(monto: number | null | undefined, fila?: { pocos_clientes?: boolean | null } | null): number | null {
  if (esChico(fila)) return null
  return monto === null || monto === undefined || !Number.isFinite(monto) ? null : monto
}

/** El título de un «Acá va» sin el «Acá va: » del principio (la marca ya lo dice). Pura. */
export function tituloDelAcaVa(texto: string): string {
  return texto.replace(/^\s*Acá va:\s*/i, '').replace(/^./, (c) => c.toUpperCase())
}

/** La clave de un pedido guardado: la sección, el mes, el filtro, lo de más y la vuelta (`version` sube con cada
 *  carga). Pura. */
export function claveE5(seccion: string, x: { mes?: string | null; filtro?: string; extra?: string | number | null; version: number | string }): string {
  return `${seccion}|${x.mes ?? ''}|${x.filtro ?? ''}|${x.extra ?? ''}|${x.version}`
}

/** Lo que quedó de un pedido de la etapa 5. `espera`: 503 (la etapa 5 se está preparando: se dice sin rojo y se
 *  vuelve a pedir solo); `explicacion`: un 409 o un 404 que no es una falla (el mes no tiene ese bloque, se está
 *  armando, un mes viejo): se dice tal cual, sin rojo. */
export type RespuestaE5<T = unknown> = {
  datos: T | null; error: string | null; status: number | null; espera: boolean; explicacion: boolean
}

/** Qué hacer con el código de una respuesta que falló. Pura. */
export function comoTomarElError(status: number | null): { espera: boolean; explicacion: boolean } {
  return { espera: status === 503, explicacion: status === 409 || status === 404 }
}

/** Un servidor de antes (durante un despliegue) no tiene la ruta: 404 «Not Found». Pura. */
export function esDeUnServidorViejo(r: { status: number | null; error: string | null } | null | undefined): boolean {
  return !!r && r.status === 404 && r.error === 'Not Found'
}

/** Cada cuánto se vuelve a pedir lo que se está preparando (503). */
export const ESPERA_PREPARANDO_MS = 20_000

// ---------------------------------------------------------------------------
// Días y canal (GET /dias)
// ---------------------------------------------------------------------------

export type FilaDeSemana = {
  dia: number; nombre: string; dias: number; venta: number; desde: number | null; hasta: number | null
  indice: number; indice_desde: number | null; indice_hasta: number | null; compras: number | null; clientes: number | null
  gasto_por_compra: number | null; venta_anio_anterior?: number | null; variacion?: number | null; indice_anio_anterior?: number | null
}
export type BloqueDeSemana = { dias: number; venta_por_dia: number; filas: FilaDeSemana[] }
export type Semana = {
  mes: BloqueDeSemana; doce_meses: BloqueDeSemana; meses_en_doce: number
  anio_anterior: { mes: boolean; doce_meses: number; meses_comparados: string[] }; aviso: string | null
}
export type DiaDelMes = {
  meses: number
  dias: { dia: number; indice: number; desde: number | null; hasta: number | null; meses: number }[]
  tramos: { dia_desde: number; dia_hasta: number; nombre: string; indice: number; desde: number | null; hasta: number | null; meses: number }[]
}
export type CanalDelMes = {
  venta: number; venta_anio_anterior: number | null; anio_anterior: string
  filas: { canal: string; venta: number; peso: number; venta_anio_anterior: number | null; peso_anio_anterior: number | null; variacion: number | null; clientes: number | null }[]
}
export type CanalPorSemana = { meses: number; canales: Record<string, FilaDeSemana[]>; faltan: string[] }
export type Diaria = { columnas: string[]; filas: unknown[][]; dias_sin_evento: number }
export type MedicionDeEvento = {
  de: string; dias: number; dias_base: number; venta_dia: number; esperada_dia: number; diferencia: number; variacion: number
}
export type EventoDelMes = {
  nombre: string; tramos: [string, string][]; dias: number; descuento: string | null; categoria: string | null
  medicion: MedicionDeEvento | null; sin_medir: string | null
}
export type DiasVip = {
  mes: string; ultimo_mes: string; sin_filtrar: boolean; aviso: string; aviso_clave?: string | null
  reglas: { semana: string; dia_del_mes: string; canal: string; diaria: string }
  /** El código de cada regla fija, para mostrarla en el idioma de la pantalla (textos.ts). Lo mismo los demás. */
  reglas_clave?: Partial<Record<'semana' | 'dia_del_mes' | 'canal' | 'diaria', string>>
  meses_con_dias: string[]; meses_sin_dias: string[]
  semana: ConAcaVa<Semana>
  dia_del_mes: ConAcaVa<DiaDelMes>
  canal: { mes: ConAcaVa<CanalDelMes>; semana: ConAcaVa<CanalPorSemana> }
  diaria: ConAcaVa<Diaria>
  eventos: { acciones: number; dias_con_accion: number; dias: number; grupos: { clave: string; banda: string; eventos: EventoDelMes[] }[]; regla: string; estimacion: boolean } | null
}

/** Un día de la serie diaria (las filas vienen como listas, con sus columnas). */
export type DiaDeLaSerie = {
  fecha: string; dia: number; diaSemana: number; venta: number; base: number | null; contraBase: number | null; eventos: string[]
}

/** Las filas de la venta diaria, con nombre. Pura. */
export function serieDiaria(d: Diaria | null | undefined): DiaDeLaSerie[] {
  if (!d) return []
  const i = (c: string) => d.columnas.indexOf(c)
  const [f, ds, v, b, cb, ev] = ['fecha', 'dia_semana', 'venta', 'base', 'contra_base_pct', 'eventos'].map(i)
  return d.filas.map((x) => {
    const fecha = String(x[f])
    const num = (k: number) => (k < 0 || x[k] === null || x[k] === undefined ? null : Number(x[k]))
    return {
      fecha, dia: Number(fecha.slice(8, 10)), diaSemana: num(ds) ?? 0, venta: num(v) ?? 0, base: num(b),
      contraBase: num(cb), eventos: ev >= 0 && Array.isArray(x[ev]) ? (x[ev] as unknown[]).map(String) : [],
    }
  })
}

// ---------------------------------------------------------------------------
// Margen (GET /margen)
// ---------------------------------------------------------------------------

export const EFECTOS_DEL_MARGEN = ['precio', 'costo', 'volumen', 'mezcla', 'nuevos', 'dejados', 'sin_unidades'] as const
export type EfectoDelMargen = (typeof EFECTOS_DEL_MARGEN)[number]
export type CategoriaDelMargen = {
  categoria: string; total: number; margen: number; margen_antes: number; margen_pct: number | null; margen_pct_antes: number | null
} & Record<EfectoDelMargen, number>
export type ComparacionDelMargen = {
  disponible: true; mes: string; total: number; margen: number; margen_antes: number
  efectos: { efecto: EfectoDelMargen; pesos: number; rango: [number, number] | null }[]
  indice_cantidades?: { laspeyres: number; paasche: number }
  articulos?: { emparejados: number; nuevos: number; dejados: number; sin_unidades: number; sin_margen: number }
  categorias: CategoriaDelMargen[]
  columnas_articulos: string[]; por_precio: unknown[][]; por_costo: unknown[][]
  saltos_de_precio?: { cantidad: number; venta: number; lista: unknown[][] }
  cobertura_pct?: number; fuente?: { mes: string | null; comparacion: string | null }
  categoria?: string; aviso_categoria?: string; factor_dias?: number
}
/** Sin margen por artículo de alguno de los dos meses: el «Acá va» y lo que hay por categoría (la etapa 1). */
export type MargenSinArticulo = {
  disponible: false; mes: string; sin_margen?: string[]; volver_a_cargar?: string[]; motivo?: string
  por_categoria?: unknown; por_categoria_regla?: string
} & Partial<AcaVaDelServidor>
export type MargenVip = {
  mes: string; ultimo_mes: string; contra: 'anio_anterior' | 'mes_anterior'; sin_filtrar: boolean; aviso: string; aviso_clave?: string | null; regla: string
  /** El código de la regla fija, para mostrarla en el idioma de la pantalla (textos.ts). */
  regla_clave?: string | null
  fuente_del_mes: string | null; comparacion: ComparacionDelMargen | MargenSinArticulo
}
export type ArticuloDelMargen = {
  sku: string; producto: string; categoria: string; efecto: number
  precioAntes: number | null; precio: number | null; costoAntes: number | null; costo: number | null
}

/** Las filas de artículos (vienen como listas, con `columnas_articulos`). Pura. */
export function articulosDelMargen(columnas: string[], filas: unknown[][] | null | undefined): ArticuloDelMargen[] {
  const i = (c: string) => columnas.indexOf(c)
  const num = (x: unknown) => (x === null || x === undefined ? null : Number(x))
  return (filas ?? []).map((f) => ({
    sku: String(f[i('sku')]), producto: String(f[i('producto')] ?? ''), categoria: String(f[i('categoria')] ?? ''),
    efecto: Number(f[i('efecto')]) || 0, precioAntes: num(f[i('precio_antes')]), precio: num(f[i('precio')]),
    costoAntes: num(f[i('costo_antes')]), costo: num(f[i('costo')]),
  }))
}

/** Un escalón de la cascada: de dónde a dónde va (el primero arranca en el margen de antes) y si suma o resta. */
export type Escalon = { clave: string; desde: number; hasta: number; pesos: number; tipo: 'base' | 'suma' | 'resta' | 'total' }

/** La cascada del margen: el de antes, cada efecto (los que no son 0) y el de ahora. Los efectos suman la diferencia
 *  al peso (lo arma el servidor): si no cierra, el último escalón lo dice igual (va al margen de ahora). Pura. */
export function cascada(c: { margen: number; margen_antes: number; efectos: { efecto: string; pesos: number }[] }): Escalon[] {
  const salida: Escalon[] = [{ clave: 'antes', desde: 0, hasta: c.margen_antes, pesos: c.margen_antes, tipo: 'base' }]
  let corre = c.margen_antes
  for (const e of c.efectos) {
    if (!e.pesos) continue
    salida.push({ clave: e.efecto, desde: corre, hasta: corre + e.pesos, pesos: e.pesos, tipo: e.pesos > 0 ? 'suma' : 'resta' })
    corre += e.pesos
  }
  salida.push({ clave: 'ahora', desde: 0, hasta: c.margen, pesos: c.margen, tipo: 'total' })
  return salida
}

// ---------------------------------------------------------------------------
// Oportunidades (GET /oportunidades y /oportunidades/categoria) y ofertas (GET /ofertas)
// ---------------------------------------------------------------------------

export type Techo = {
  estimacion: boolean; clientes: number; gasto: number; podrian_75: number | null; podrian_90: number | null
  por_quintil?: { quintil: number; clientes: number; gasto: number | null; techo75: number | null; podrian_75: number | null; podrian_90: number | null; pocos_clientes?: boolean }[]
}
export type FilaCompranDeMenos = {
  categoria: string; clave: string; clientes: number; brecha: number | null; desde: number | null; hasta: number | null
  no_la_compran?: number; pocos_clientes?: boolean
}
export type PrimeraCompra = {
  categoria: string; clave: string; entradas: number
  por_mes: { promedio: number | null; minimo: number | null; maximo: number | null; meses: number }
  gasto_primer_mes: number | null
  vuelven: { medidos: number; vuelven: number; tasa: number | null; desde: number | null; hasta: number | null }
  pocos_clientes?: boolean
}
export type Puente = {
  subcategoria: string; clave: string; categoria_de_la_subcategoria: string; entraron_con: number; parte_entraron: number
  parte_base: number; lift: number; lift_desde: number; tasa_3_meses: number | null; compraron_el_puente: number
  producto: { sku: string; nombre: string; representativo?: boolean } | null
}
export type PuentesDeUnaCategoria = { categoria: string; clave: string; entraron: number; puentes: Puente[] }
export type CuantilesSow = { mediana: number | null; p25: number | null; p75: number | null }
export type Billetera = ({ disponible: false; techo: Techo | null; regla: string; regla_clave?: string | null } & AcaVaDelServidor) | {
  disponible: true; regla: string; regla_clave?: string | null; techo: Techo | null
  por_cliente?: {
    periodo: string; fuente: string; archivo: string; cargada: string; clientes_con_dato: number; de: number
    sow: CuantilesSow; gasto_afuera: number | null; mas_de_100: number; aviso: string | null; aviso_clave?: string | null; aviso_pocos: string | null; aviso_pocos_clave?: string | null
    por_segmento: Record<string, ({ valor: string; clientes: number; pocos_clientes?: boolean } & CuantilesSow)[]>
  }
  por_segmento?: {
    periodo: string; fuente: string; archivo: string; cargada: string; aviso: string | null; aviso_clave?: string | null; aviso_pocos: string | null; aviso_pocos_clave?: string | null
    filas: { dimension: string; valor: string; gasto_mensual_fuente: number; clientes_fuente: number | null; clientes_vip: number
             gasto_vip_mensual: number | null; sow: number | null; gasto_afuera: number | null; mas_de_100: boolean; pocos_clientes?: boolean }[]
  }
}
export type OportunidadesVip = {
  mes: string; ultimo_mes: string; estimacion: boolean; filtro: InfoDelFiltro | null
  reglas: Record<'compra_de_menos' | 'techo' | 'primera_compra' | 'puentes' | 'ofertas', string>
  reglas_clave?: Partial<Record<'compra_de_menos' | 'techo' | 'primera_compra' | 'puentes' | 'ofertas', string>>
  clientes: number; activos: number
  compran_de_menos: { filas: FilaCompranDeMenos[]; total: number | null; desde: number | null; hasta: number | null; clientes: number; nuevos_sin_comparar?: number; aviso_pocos?: string | null; aviso_pocos_clave?: string | null }
  techo: Techo
  primera_compra: PrimeraCompra[]
  puentes: PuentesDeUnaCategoria[]
  billetera: Billetera
  no_se_filtra?: { primera_compra: string; puentes: string; techo_por_quintil: string }
}
export type SubcategoriaAOfrecer = {
  subcategoria: string; categoria: string; clientes: number; valor_mensual: number | null
  producto: { sku: string; nombre: string } | null; pocos_clientes?: boolean
}
export type OportunidadCategoriaVip = {
  mes: string; categoria: string; estimacion: boolean
  primera_compra: PrimeraCompra | null; puentes: PuentesDeUnaCategoria | null; compran_de_menos: FilaCompranDeMenos | null
  ofertas: (CategoriaDeOfertas & { subcategorias?: SubcategoriaAOfrecer[] }) | null
  /** Solo las reglas de lo que la ventana muestra. */
  reglas: Record<string, string>
  reglas_clave?: Record<string, string>
  /** Lo que la categoría no tiene, dicho (las ofertas, compra de menos, la primera compra o los puentes). */
  no_tiene?: Record<string, string>
}
export type TipoDeOferta = 'compra_de_menos' | 'puente' | 'volver'
export const TIPOS_DE_OFERTA: TipoDeOferta[] = ['compra_de_menos', 'puente', 'volver']
export type CategoriaDeOfertas = {
  categoria: string; clave: string; como_primera: number; como_segunda: number; clientes: number
  por_tipo: Record<TipoDeOferta, number>; por_que?: string; valor_mensual: number | null; sin_oferta: number | null
  sin_oferta_desde: number | null; sin_oferta_hasta: number | null; confianza_media: number | null
  nivel: NivelDeConfianza | null; sin_medir: number; pocos_clientes?: boolean
}
export type Calibracion = {
  n: number; compraron: number; tasa: number | null; desde_ic: number | null; hasta_ic: number | null; sin_prueba: boolean
  bandas: { banda: string; n: number; compraron: number; tasa: number | null; desde_ic: number | null; hasta_ic: number | null; usa_tipo: boolean }[]
}
export type OfertasVip = {
  mes: string; ultimo_mes: string; filtro: InfoDelFiltro | null; regla: string; regla_valor: string; estimacion: boolean
  regla_clave?: string | null; regla_valor_clave?: string | null
  calibracion: Record<TipoDeOferta, Calibracion>; niveles: { alta: number; media: number }; sin_prueba: boolean
  aviso_sin_prueba?: string | null; aviso_pocos?: string | null; aviso_pocos_clave?: string | null
  clientes: number; con_oferta: number; por_tipo: Record<TipoDeOferta, number>
  valor_mensual: number | null; sin_oferta: number | null; sin_oferta_desde: number | null; sin_oferta_hasta: number | null; sin_medir: number
  categorias: CategoriaDeOfertas[]
  subcategorias: SubcategoriaAOfrecer[]
}

export type NivelDeConfianza = 'Alta' | 'Media' | 'Baja'

/** Si el techo de sus parecidos queda por debajo de lo que el cliente ya gasta: la ficha lo dice (antes mostraba «Techo
 *  $ 20.400» al lado de «Gasto por mes $ 46.652» sin una palabra). Pura. */
export function yaPasaElTecho(gasto: number | null | undefined, p75: number | null | undefined): boolean {
  return gasto !== null && gasto !== undefined && p75 !== null && p75 !== undefined && p75 > 0 && gasto >= p75
}

/** El nivel de una confianza (la probabilidad de que la compre SIN oferta): Alta desde 40%, Media desde 20%, Baja
 *  por debajo. Sin medir (sin la prueba hacia atrás): null, y la pantalla dice «Sin medir». Pura. */
export function nivelDeConfianza(tasa: number | null | undefined, niveles = { alta: 0.4, media: 0.2 }): NivelDeConfianza | null {
  if (tasa === null || tasa === undefined || !Number.isFinite(tasa)) return null
  return tasa >= niveles.alta ? 'Alta' : tasa >= niveles.media ? 'Media' : 'Baja'
}

// ---------------------------------------------------------------------------
// La ficha (GET /clientes/{id}/etapa5)
// ---------------------------------------------------------------------------

export type OfertaDelCliente = {
  tipo: TipoDeOferta; banda: number; categoria: { clave: string; nombre: string }
  subcategoria: { clave: string; nombre: string; producto: { sku: string; nombre: string } | null } | null
  valor: number | null
  confianza: { tasa: number | null; desde: number | null; hasta: number | null; usa_tipo: boolean; n: number; sin_prueba: boolean; medida: boolean }
  nivel: NivelDeConfianza | null; por_que: string
}
export type ClienteEtapa5Vip = {
  id_cliente: number; estimacion: boolean
  oportunidades: null | { en_la_lista: false; mes?: string; aviso?: string } | {
    mes: string; en_la_lista: true; ofertas: OfertaDelCliente[]; gasto_mensual: number; brecha: number
    compra_de_menos: { categoria: string; brecha: number; parte_parecidos: number }[]
    techo: { p75: number | null; p90: number | null; podria_75: number | null; podria_90: number | null; estimacion?: boolean } | null
    puente: unknown; reglas: unknown; sin_prueba: boolean; aviso_sin_prueba: string | null
  }
  aviso?: string | null
  estados: { mes: string; estado: string | null }[]
  billetera: ({ disponible: false } & AcaVaDelServidor) | { periodo: string; gasto_total_mensual: number; fuente: string; sow: number | null; gasto_afuera: number; disponible?: undefined; aviso?: string | null }
  valentina: { proxima_categoria: string; probabilidad: number | null; potencial_mensual: number | null; mes: string | null; estimacion: boolean } | null
}

// ---------------------------------------------------------------------------
// El cierre del año (GET /escenarios)
// ---------------------------------------------------------------------------

export type MesDelEscenario = {
  mes: string; real: number | null; sin_acciones: number | null; con_acciones?: number | null; fuente: string
  distancia?: number; error_pct?: number; desde?: number | null; hasta?: number | null
}
export type AccionesDelEscenario = {
  medidas: number; aviso: string | null; aviso_clave?: string | null; efecto_por_cliente_mes?: number; desde?: number; hasta?: number
  clientes_por_mes?: number; alcance_elegido?: boolean; alcance_de?: string; meses?: number; suma?: number | null
  suma_desde?: number | null; suma_hasta?: number | null
  por_tipo?: { tipo: string; efecto: number; desde: number; hasta: number; acciones: number; clientes_por_mes: number; suma: number | null }[]
}
export type EscenariosVip = {
  anio: number; ultimo_mes: string; estimacion: boolean; reglas: { sin_acciones: string; con_acciones: string } & Record<string, string>
  reglas_clave?: Partial<Record<'sin_acciones' | 'con_acciones', string>>
  tendencia: number | null; tendencia_con_acciones: number | null
  acciones_en_la_tendencia: { clientes: number; clientes_anio_anterior: number; venta_sacada: number | null; venta_sacada_anio_anterior: number | null; aviso: string | null; aviso_clave?: string | null } | null
  error_medio_pct: number | null; meses_probados?: number
  error_por_distancia: { meses: number; error_pct: number; medido: boolean; probados: number }[]
  meses: MesDelEscenario[]; faltan: string[]; aviso: string | null
  sin_acciones: { total: number; desde: number; hasta: number; real: number; proyectado: number; meses_reales: number; meses_proyectados: number } | null
  con_acciones: { total: number; desde: number; hasta: number; diferencia: number } | null
  acciones: AccionesDelEscenario
  prediccion_de_valentina?: boolean
}

/** Un punto del gráfico del cierre: lo real, lo proyectado sin acciones con su banda (que se abre con la distancia) y,
 *  si hay acciones medidas, con acciones y su banda (la de sin acciones más el rango del efecto × los clientes por
 *  mes). El último mes real arranca las dos proyecciones (así la línea no queda cortada). Pura. */
export type PuntoDelCierre = {
  mes: string; real: number | null; sin: number | null; con: number | null
  banda: [number, number] | null; bandaCon: [number, number] | null
}
export function serieDelCierre(e: Pick<EscenariosVip, 'meses' | 'acciones' | 'ultimo_mes'>): PuntoDelCierre[] {
  const a = e.acciones
  const clientes = a?.clientes_por_mes ?? 0
  const hayCon = e.meses.some((m) => m.con_acciones !== undefined && m.con_acciones !== null)
  return e.meses.map((m) => {
    const proyectado = m.real === null || m.real === undefined
    if (!proyectado) {
      const enlace = m.mes === e.ultimo_mes
      return { mes: m.mes, real: m.real, sin: enlace ? m.real : null, con: enlace && hayCon ? m.real : null,
               banda: enlace ? [m.real!, m.real!] : null, bandaCon: enlace && hayCon ? [m.real!, m.real!] : null }
    }
    const banda: [number, number] | null = m.desde !== null && m.desde !== undefined && m.hasta !== null && m.hasta !== undefined ? [m.desde, m.hasta] : null
    const con = m.con_acciones ?? null
    const bandaCon: [number, number] | null = con !== null && banda && a?.desde !== undefined && a?.hasta !== undefined
      ? [Math.round(banda[0] + a.desde * clientes), Math.round(banda[1] + a.hasta * clientes)] : null
    return { mes: m.mes, real: null, sin: m.sin_acciones, con, banda, bandaCon }
  })
}

// ---------------------------------------------------------------------------
// Estados mes a mes (GET /estados)
// ---------------------------------------------------------------------------

export type EstadosVip = {
  disponible: boolean; mes: string; anterior?: string; ultimo_mes: string; filtro: InfoDelFiltro | null
  filas: string[]; columnas: string[]; motivo?: string | null
  matriz?: { clientes: number[][]; delta_venta: (number | null)[][]; en_el_mes: number[]; en_el_anterior?: number[]; aviso: string | null; aviso_clave?: string | null; aviso_pocos?: string | null; aviso_pocos_clave?: string | null }
  P?: { matrices: number; desde: string; hasta: string; proporciones: number[][]; entradas_promedio: number[]; aviso: string | null } | null
  esperado?: { mes: string; estados: { estado: string; clientes: number; desde?: number | null; hasta?: number | null; hoy?: number }[]; entradas?: number; aviso: string | null; aviso_clave?: string | null } | null
  prueba_hacia_atras?: { meses: { mes: string; matrices: number; proyectado: number[]; real: number[] }[]; errores: { estado: string; error_medio: number | null; error_pct: number | null }[] } | null
  en_juego?: { filas: { estado: string; clientes: number; gasto_mensual: number | null; probabilidad: number | null; clientes_esperados?: number | null; venta_en_juego: number | null; pocos_clientes?: boolean }[]; total: number | null; aviso_pocos?: string | null; aviso_pocos_clave?: string | null } | null
  estimacion?: boolean; regla?: string; regla_clave?: string | null
}

/** Una fila de la matriz leída como lista («De Bajando pasaron a…»), para el celular: cada destino con cuántos, la
 *  parte de la fila y si es una celda de menos de 10. Las celdas en 0 no van. Pura. */
export function matrizALista(e: Pick<EstadosVip, 'filas' | 'columnas' | 'matriz'>, origen: number): { destino: string; clientes: number; parte: number | null; chica: boolean; deltaVenta: number | null }[] {
  const fila = e.matriz?.clientes[origen] ?? []
  const total = fila.reduce((s, x) => s + (x || 0), 0)
  return fila.map((n, j) => ({
    destino: e.columnas[j], clientes: n, parte: total ? Math.round((1000 * n) / total) / 10 : null,
    chica: n > 0 && n < POCOS, deltaVenta: n >= POCOS ? e.matriz?.delta_venta[origen]?.[j] ?? null : null,
  })).filter((x) => x.clientes > 0)
}

// ---------------------------------------------------------------------------
// Las cargas externas (GET /externos)
// ---------------------------------------------------------------------------

export type CargaExterna = {
  id: number; tipo: 'costos' | 'billetera'; alcance: 'articulo' | 'cliente' | 'segmento'; archivo: string; fuente: string
  meses: string[]; filas: number; estado: string; subida_por: string | null; creada: string | null; terminada: string | null
  anulada: string | null; motivo: string | null; manda_en: string[] | null
  /** Los meses de la carga cuyo archivo trae su margen: ahí no se usa el costo. */
  no_se_usa_en?: string[] | null
}

/** Cómo se dice el estado de una carga externa: «en uso», «reemplazada», «anulada» o «a medias» (la que quedó
 *  cargando). Y si se puede anular: también la que quedó a medias (el servidor la deja anular). Pura. */
export function estadoDeLaCarga(estado: string): { clave: 'lista' | 'reemplazada' | 'anulada' | 'cargando'; anulable: boolean } {
  if (estado === 'lista') return { clave: 'lista', anulable: true }
  if (estado === 'reemplazada') return { clave: 'reemplazada', anulable: true }
  if (estado === 'anulada') return { clave: 'anulada', anulable: false }
  return { clave: 'cargando', anulable: true }
}
export type ExternosVip = { cargas: CargaExterna[]; costos_por_mes: Record<string, number>; como: { costos: string; billetera: string } }

/** En qué meses manda cada carga de costos (la última «lista» de cada mes): lo que dice el servidor o, si no lo
 *  dice, lo de `costos_por_mes`. Pura. */
export function mandaEn(c: Pick<CargaExterna, 'id' | 'tipo' | 'meses' | 'manda_en'>, costosPorMes: Record<string, number>): string[] {
  if (c.tipo !== 'costos') return []
  return c.manda_en ?? c.meses.filter((m) => costosPorMes[m] === c.id)
}

// ---------------------------------------------------------------------------
// La entrada: lo que se sabe de las dos herramientas nuevas, sin pedir nada
// ---------------------------------------------------------------------------

/** La línea de estado de «Días y canal» y de «Oportunidades» en la entrada, con lo que ya está guardado (si no se
 *  abrieron, va sin línea). Pura. */
export function lineasDeEstadoE5(t: (k: string, v?: Record<string, unknown>) => string, x: {
  dias: DiasVip | null; ofertas: OfertasVip | GrupoChico | null; oportunidades: OportunidadesVip | GrupoChico | null
  numero: (n: number, d?: number) => string
}): { dias: string | null; oportunidades: string | null } {
  const k = (clave: string, v?: Record<string, unknown>) => t(`clientesVip.herramientas.estado.${clave}`, v)
  let dias: string | null = null
  if (x.dias) {
    const s = x.dias.semana
    if (s.disponible) {
      const filas = s.mes.filas
      const mejor = filas.reduce<FilaDeSemana | null>((m, f) => (!m || f.indice > m.indice ? f : m), null)
      // En palabras: cuánto arriba de un día promedio (antes, «Martes (106)»: un número sin unidad).
      dias = mejor ? k('diasMejor', { dia: mejor.nombre.toLowerCase(), pct: x.numero(Math.max(0, mejor.indice - 100)) }) : null
    } else {
      dias = k('diasSinDatos')
    }
  }
  let oportunidades: string | null = null
  const o = x.ofertas
  if (o) {
    if (esGrupoChico(o)) oportunidades = k('grupoChico')
    else oportunidades = k(o.con_oferta === 1 ? 'conOfertaUno' : 'conOferta', { n: x.numero(o.con_oferta) })
  }
  return { dias, oportunidades }
}

// ---------------------------------------------------------------------------
// El trabajo aparte: cuándo volver a pedir lo de la etapa 5 (la prueba de Fidelidad, 23/12/2026)
// ---------------------------------------------------------------------------

/** Cada cuánto se mira si terminó el trabajo aparte. */
export const ESPERA_DEL_TRABAJO_MS = 5_000
/** Cuántas miradas sin verlo andar, después de una carga, antes de dar por hecho que ya terminó (el trabajo se pide al
 *  terminar la carga, un instante después de la respuesta). */
export const MIRADAS_SIN_VERLO = 3
const ARMANDO = ['armandose', 'esperando_turno', 'pendiente']

/** Qué hacer con lo que dice /gestion/explicacion/estado mientras se mira el trabajo aparte: seguir mirando, «listo»
 *  (volver a pedir lo de la etapa 5: el bloque nuevo ya está) o parar (no había nada armándose). Después de una carga
 *  (`porUnaCarga`) siempre termina en «listo»; si se mira por un 409 «se está armando», solo si se lo vio andar (si no,
 *  un 409 que no se arregla solo, como «se cargó sin el detalle», pediría otra vez sin fin). Pura. */
export function pasoDelTrabajo(x: {
  estado: string; corrida: { estado: string } | null; vioCorriendo: boolean; miradas: number; porUnaCarga: boolean
}): { paso: 'seguir' | 'listo' | 'parar'; corriendo: boolean } {
  const corriendo = ARMANDO.includes(x.estado) || (!!x.corrida && ['pendiente', 'corriendo'].includes(x.corrida.estado))
  if (corriendo) return { paso: 'seguir', corriendo }
  if (x.vioCorriendo) return { paso: 'listo', corriendo }
  if (x.porUnaCarga) return { paso: x.miradas >= MIRADAS_SIN_VERLO ? 'listo' : 'seguir', corriendo }
  return { paso: 'parar', corriendo }
}

/** «jueves 5 de noviembre» (en el idioma de la pantalla) de una fecha AAAA-MM-DD: el día de la semana importa en Días y
 *  canal. Pura. */
export function fechaConDia(fecha: string, idioma: string | undefined): string {
  const [a, m, d] = fecha.split('-').map(Number)
  if (!a || !m || !d) return fecha
  const local = !idioma || idioma.startsWith('es') ? 'es-UY' : idioma
  return new Intl.DateTimeFormat(local, { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' })
    .format(new Date(Date.UTC(a, m - 1, d)))
}

/** «jue 05» para la lista de días. Pura. */
export function diaCorto(fecha: string, idioma: string | undefined): string {
  const [a, m, d] = fecha.split('-').map(Number)
  if (!a || !m || !d) return fecha
  const local = !idioma || idioma.startsWith('es') ? 'es-UY' : idioma
  const dia = new Intl.DateTimeFormat(local, { weekday: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(a, m - 1, d)))
  return `${dia.replace(/\.$/, '')} ${String(d).padStart(2, '0')}`
}

/** La plata entera, sin pasar a millones: en una tabla con montos de un lado y otro del millón, todos en la misma
 *  unidad (antes, «$ 1 M» al lado de «$ 995.457»). Pura. */
export function plataEntera(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—'
  return `$ ${Math.round(n).toLocaleString('es-UY')}`
}

/** Los nombres de las columnas de la vista previa de una carga externa (en el orden de sus filas). Pura. */
export function columnasDeLaPrevia(tipo: 'costos' | 'billetera_cliente' | 'billetera_segmento'): string[] {
  if (tipo === 'costos') return ['sku', 'mes', 'costo_unitario']
  if (tipo === 'billetera_cliente') return ['id_cliente', 'gasto_mensual', 'mes']
  return ['dimension', 'valor', 'gasto_mensual', 'clientes', 'mes']
}

/** Si el archivo del mes que se eligió parece ser el del costo por artículo (sku, mes y costo, sin cliente ni venta):
 *  la carga del mes lo dice y lleva a «El costo por artículo». Pura. */
export function pareceDeCostos(encabezados: readonly string[]): boolean {
  const n = encabezados.map((h) => h.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim())
  const tiene = (...xs: string[]) => n.some((h) => xs.some((x) => h === x || h.includes(x)))
  return tiene('sku', 'articulo', 'codigo') && tiene('costo') && !tiene('cliente', 'venta', 'importe')
}

/** Cuántas categorías y subcategorías de «Qué ofrecer» se ven de entrada en el celular (pedido #44: en 390 px la página
 *  medía ~10.000 px). En notebook se ven todas. */
export const CATEGORIAS_EN_CELULAR = 5
export const SUBCATEGORIAS_EN_CELULAR = 5

/** La clase que esconde una fila en el celular (hasta 767 px) mientras su bloque está cerrado: solo CSS, sin
 *  matchMedia, así la notebook queda igual. Pura. */
export function ocultaEnCelular(i: number, limite: number, abierto: boolean): string {
  return !abierto && i >= limite ? 'max-md:hidden' : ''
}
