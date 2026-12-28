// ---------------------------------------------------------------------------
// Clientes VIP: el informe del mes para la gerencia (etapa 1, 20/12/2026).
//
// Emilia pidió la pantalla como un informe mensual para el gerente de
// marketing e inteligencia comercial, corto y en tres preguntas: ¿Cómo nos
// fue? ¿Qué lo explica? ¿Qué podemos hacer? Carolina sumó el glosario, el
// panel de calidad de los datos y que la ficha explique el riesgo. Lo que
// devuelve /clientes-vip/gestion (backend/app/services/clientes_vip_gestion.py)
// y las frases que abren cada parte, escritas con esos números. Puro: se
// prueba con npm run test:clientes-vip (gestion.test.ts).
// ---------------------------------------------------------------------------
import { mesLargo, numero, plata } from './tipos'
import type { InfoDelFiltro } from './filtro'

/** Lo que vino de cada uno de los tres efectos (LMDI), en pesos. */
export type Efectos = { clientes: number; compras_por_cliente: number; gasto_por_compra: number }

export type Aporte = {
  valor: string; venta: number; venta_antes: number | null; diferencia: number | null
  variacion: number | null; puntos: number | null; clientes: number
  /** Solo en las categorías: la diferencia repartida en clientes × compras por cliente × gasto por compra. */
  factores?: Efectos | null
}

/** Una categoría o sucursal que pesaba algo el año anterior y no vino en el archivo de este mes; o, al revés (revisión
 *  final del 21/12/2026), una categoría de este mes que no vino en el archivo del año anterior. No es venta perdida ni
 *  ganada. `falta_en`: el mes de cuyo archivo faltó (sin él, un servidor de antes: este mes); la venta es la del otro. */
export type Ausente = { valor: string; venta_antes: number | null; falta_en?: string; venta?: number | null }

/** Un canal o la marca propia contra el mismo mes del año anterior. */
export type Reparto = {
  valor: string; venta: number; venta_antes: number | null; diferencia: number | null; variacion: number | null
  peso: number | null; peso_antes: number | null; margen_pct: number | null; margen_pct_antes: number | null
  clientes: number; clientes_antes: number | null
}

/** Los canales que van en el informe (pedido de Fidelidad, 22/12/2026, punto 1): «en la sección de canal, dejar
 *  únicamente Tienda Inglesa y E-commerce». */
export const CANALES_DEL_INFORME = ['Tienda Inglesa', 'E-commerce'] as const

const claveDeCanal = (v: string) => v.normalize('NFKD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/[^a-z0-9]/g, '')

/** Solo Tienda Inglesa y E-commerce (sin «Sin clasificar» ni Smart), en ese orden, con su parte calculada entre los dos
 *  (antes y ahora): así las partes suman 100 y los puntos comparan lo mismo. El resto de cada fila, como vino. Pura. */
export function canalesDelInforme(canales: readonly Reparto[]): Reparto[] {
  const claves = CANALES_DEL_INFORME.map(claveDeCanal)
  const filas = claves
    .map((k) => canales.find((c) => claveDeCanal(c.valor) === k))
    .filter((c): c is Reparto => !!c)
  const total = filas.reduce((a, f) => a + (f.venta || 0), 0)
  const conAntes = filas.every((f) => f.venta_antes !== null)
  const totalAntes = conAntes ? filas.reduce((a, f) => a + (f.venta_antes ?? 0), 0) : 0
  return filas.map((f) => ({
    ...f,
    peso: total > 0 ? (100 * f.venta) / total : null,
    peso_antes: conAntes && totalAntes > 0 ? (100 * (f.venta_antes ?? 0)) / totalAntes : null,
  }))
}

/** Por qué cambió el margen: volumen, mezcla de categorías y el margen de cada una. */
export type MargenPorCategoria = {
  venta: number; venta_antes: number; margen: number; margen_antes: number; total: number; pct: number; pct_antes: number
  efectos: { efecto: 'volumen' | 'mezcla' | 'tasa'; pesos: number }[]
  categorias: { valor: string; mezcla: number; tasa: number; peso: number; peso_antes: number
                margen_pct: number | null; margen_pct_antes: number | null }[]
}

export type Factor = {
  factor: 'clientes' | 'compras_por_cliente' | 'gasto_por_compra'
  ahora: number; antes: number; variacion: number | null; efecto: number; puntos: number
}

export type Descomposicion = { venta: number; venta_antes: number; total: number; variacion: number | null; factores: Factor[] }

export type VentaPorSegmento = {
  segmento: string; clientes: number; clientes_antes: number; venta: number; venta_antes: number | null
  diferencia: number | null; variacion: number | null; puntos: number | null
}

export type Grupo = {
  clave: string; nombre: string; regla: string; accion: string
  clientes: number | null; venta_en_juego: number | null; falta: string | null
}

export type Expuesto = {
  id_cliente: number; segmento: string; riesgo: number; riesgo_abandono: number
  venta_trimestral: number; venta_expuesta: number; accion: string | null
}

export type Acierto = { mes: string; predicho: number; real: number; error: number; dentro_del_rango: boolean | null }

export type Aviso = { tipo: string; texto: string }

/** Lo que vendieron los VIP los días de una acción del Calendario contra lo esperado (una estimación: la regla va
 *  en `Eventos.regla`). `de`: la venta VIP del día o la de la categoría de la acción (con su peso en la venta, en %). */
export type Medicion = {
  de: 'venta' | 'categoria'; dias: number; dias_base: number; venta_dia: number; esperada_dia: number
  diferencia: number; variacion: number | null; peso?: number; peso_base?: number
}

/** Una acción del Calendario (las que se repiten con el mismo nombre, como «FyV 30%» cada martes, van juntas con
 *  sus tramos [desde, hasta]). `dias`: los del mes. `descuento`: el que dice el nombre. `categoria`: la del archivo,
 *  si el nombre la dice con seguridad. */
export type Evento = {
  nombre: string; tramos: [string, string][]; dias: number; descuento: string | null; categoria: string | null
  medicion: Medicion | null; sin_medir: string | null
}

/** Las acciones de un tipo (la banda del Calendario: Mega evento, Actividades tácticas…) y cuántas hubo el mismo mes
 *  del año anterior. */
export type GrupoDeEventos = {
  clave: string; banda: string; acciones: number; dias: number; acciones_antes: number; dias_antes: number
  eventos: Evento[]
}

/** El bloque «Eventos comerciales» (21/12/2026): las acciones comerciales de Tienda Inglesa que el Calendario tiene
 *  en el mes, medidas con la venta VIP por día si se cargó (si no, `falta` dice qué falta). */
export type Eventos = {
  mes: string; acciones: number; dias_con_accion: number; dias: number
  anterior: { mes: string; acciones: number; dias_con_accion: number; dias: number }
  grupos: GrupoDeEventos[]
  venta_por_dia: { dias: number; venta: number; cubre: number | null; con_categoria: boolean } | null
  regla: string; regla_categoria: string; falta: string | null
}

/** Las predicciones de un grupo del filtro general (etapa 3): de Valentina y de las compras de cada cliente. Todo
 *  es una estimación. La venta esperada es la del mes que viene: solo con el último mes cargado. */
export type PrediccionesDelGrupo = {
  analisis: string | null; de: number; con_analisis: number; probabilidad_promedio: number | null
  alto_riesgo: number; umbral_alto: number
  venta_esperada: { mes: string; total: number; clientes: number } | null
  venta_esperada_motivo: string | null
  proximas: { categoria: string; clientes: number; potencial_mensual: number; probabilidad: number | null }[]
  es_estimacion: boolean
}

// Lo que sumó la revisión del 21/12/2026 va opcional (con «?»): si la pantalla nueva llega antes que el
// servidor nuevo, se ve lo de antes en vez de romperse.
export type Gestion = {
  mes: string; ultimo_mes: string; primer_mes: string; anterior: string; hay_anterior: boolean
  dias: { mes: number; anterior: number }; por_dia: boolean
  serie: { mes: string; venta: number; margen: number; clientes: number; tickets: number }[]
  resumen: {
    venta: { ahora: number; antes: number | null; diferencia: number | null; variacion: number | null }
    margen: {
      ahora: number; antes: number | null; variacion: number | null; pct: number | null; pct_antes: number | null
      /** El cambio del margen sobre la venta, en puntos, sacado de los pesos (no de dos porcentajes redondeados). */
      puntos?: number | null
      /** De dónde sale el margen del mes (etapa 5): «costos» si el archivo no lo traía y se usó el costo por artículo. */
      fuente?: 'archivo' | 'costos'; fuente_antes?: 'archivo' | 'costos' | null; cobertura_pct?: number | null
    }
    clientes: { ahora: number; antes: number | null; variacion: number | null }
    acumulado: {
      desde: string | null; hasta: string; meses: number; meses_comparados: number
      venta: number; margen: number; venta_comparable: number; venta_antes: number | null
      margen_comparable: number; margen_antes: number | null
      variacion: number | null; variacion_margen: number | null; por_dia: boolean
    }
  }
  descomposicion: Descomposicion | null
  sucursales: Aporte[]
  categorias: Aporte[]
  /** Las que pesaban algo el año anterior y este mes no vinieron en el archivo: no son venta perdida. */
  ausentes?: { categoria: Ausente[]; sucursal: Ausente[] }
  /** Si las categorías y las sucursales suman la venta del mes (y la del año anterior): si no, los puntos no suman la variación. */
  cuadra?: { categoria: boolean; sucursal: boolean }
  canales?: Reparto[]
  marca_propia?: Reparto[]
  margen_por_categoria?: MargenPorCategoria | null
  segmentos: VentaPorSegmento[]
  grupos: Grupo[]
  expuestos: Expuesto[]
  valentina: {
    mes: string | null; clientes: number; con_probabilidad: number
    riesgo_alto: { clientes: number; venta_3m: number }
    potencial: { clientes: number; mensual: number }
    proxima: { categoria: string; clientes: number; potencial_mensual: number; probabilidad: number | null }[]
    /** Clientes distintos (quien dejó dos categorías cuenta una vez) y los que tienen algo que no es una categoría del archivo. */
    dejaron?: { clientes: number; sin_clasificar: number }
    descubrieron?: { clientes: number; sin_clasificar: number }
  }
  aciertos: Acierto[]
  recuperar: { clientes: number; venta: number }
  /** Sin él, un servidor de antes: la pantalla dice lo que faltaba. */
  eventos?: Eventos
  sucursal_principal: { sucursal: string | null; clientes: number; venta_12m: number; bajando: number }[]
  calidad: {
    ultima_carga: { archivo: string; meses: string[]; fecha: string | null } | null
    avisos: Aviso[]
    /** Cuántos clientes traen cada dato (null: no viene en el archivo). */
    cobertura: { campo: string; con_dato: number | null; total: number; nota?: string | null }[]
    /** Lo que hicieron los clientes este mes (no es un dato que falte). */
    controles?: { control: string; clientes: number; de: number }[]
  }
  definiciones: {
    segmentos: { segmento: string; regla: string }[]; riesgo: string
    riesgo_alto: number; menos_dias_por_mes: number; meses_frecuencia: number; salto_puntos: number
    peso_minimo?: number
    /** Cómo se lee el filtro general y qué es cada corte (etapa 3). */
    filtro?: Record<string, string>
  }
  /** Con el filtro general (etapa 3): sobre cuántos clientes se calcula. */
  filtro?: InfoDelFiltro
  /** Con el filtro: lo que no se puede filtrar (va como sin filtro), con su motivo. La pantalla pone el aviso en su
   *  lugar y no lo muestra. */
  no_se_puede?: Record<string, string>
  /** Con el filtro: cómo sale el canal y la marca propia del grupo (sin margen). */
  notas?: { canales?: string; marca_propia?: string }
  /** Con el filtro: las predicciones del grupo. */
  predicciones?: PrediccionesDelGrupo
}

/** El motivo por el que un bloque del informe no se filtra (null si se filtra o no hay filtro). Pura. */
export function noSeFiltra(g: Pick<Gestion, 'no_se_puede'>, bloque: string): string | null {
  return g.no_se_puede?.[bloque] ?? null
}

// ---------------------------------------------------------------------------
// Números con signo
// ---------------------------------------------------------------------------

const MENOS = '−'

/** −8,8% · +2,1% (con el signo de verdad, no un guion). */
export function porcentaje(v: number | null | undefined, decimales = 1): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  const r = Number(v.toFixed(decimales))
  return `${r > 0 ? '+' : r < 0 ? MENOS : ''}${numero(Math.abs(r), decimales)}%`
}

/** −0,9 puntos · +1,2 puntos */
export function puntos(v: number | null | undefined, decimales = 1): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  const r = Number(v.toFixed(decimales))
  return `${r > 0 ? '+' : r < 0 ? MENOS : ''}${numero(Math.abs(r), decimales)} ${Math.abs(r) === 1 ? 'punto' : 'puntos'}`
}

/** −$ 20,2 M · +$ 5.000 */
export function plataConSigno(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  const s = plata(Math.abs(v))
  return Math.round(v) === 0 ? s : `${v > 0 ? '+' : MENOS}${s}`
}

/** «bajó 8,8%», «subió 2,1%», «quedó igual». */
export function cambio(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return 'no se puede comparar'
  if (Math.abs(v) < 0.05) return 'quedó igual'
  return `${v > 0 ? 'subió' : 'bajó'} ${numero(Math.abs(v), 1)}%`
}

export const NOMBRE_DEL_FACTOR: Record<Factor['factor'], string> = {
  clientes: 'Clientes activos',
  compras_por_cliente: 'Compras por cliente',
  gasto_por_compra: 'Gasto por compra',
}

const EN_LA_FRASE: Record<Factor['factor'], [string, string]> = {
  clientes: ['menos clientes activos', 'más clientes activos'],
  compras_por_cliente: ['menos compras por cliente', 'más compras por cliente'],
  gasto_por_compra: ['menos gasto por compra', 'más gasto por compra'],
}

function mesSinAnio(mes: string): string {
  return mesLargo(mes).split(' ')[0]
}

// ---------------------------------------------------------------------------
// Las frases: el titular, las tres respuestas y la que abre cada parte
// ---------------------------------------------------------------------------

/** Quiénes compraron, en la frase: «los clientes VIP» o, con el filtro, «los clientes VIP del grupo Ecommerce · Q5 (el
 *  20% que más gasta) (31)». Así la frase, copiada sola (por ejemplo a un mail), no parece de todos. */
function quienesCompraron(g: Gestion): string {
  return g.filtro ? `los clientes VIP del grupo ${g.filtro.texto} (${numero(g.filtro.clientes)})` : 'los clientes VIP'
}

/** El año anterior está cargado pero el grupo no había comprado (por ejemplo, los «Nuevo»): la variación no existe,
 *  pero no faltan los datos. */
function noHabianComprado(g: Gestion): boolean {
  return g.hay_anterior && g.resumen.venta.antes === 0
}

/** La frase de arriba de todo. */
export function titular(g: Gestion): string {
  const v = g.resumen.venta
  const a = g.resumen.acumulado
  const base = `En ${mesLargo(g.mes)} ${quienesCompraron(g)} compraron ${plata(v.ahora)}`
  if (v.variacion === null) {
    if (noHabianComprado(g)) {
      return `${base}. En ${mesLargo(g.anterior)} ${g.filtro ? 'esos clientes' : 'los clientes VIP'} no habían comprado: no hay variación para comparar.`
    }
    return `${base}. No hay datos de ${mesLargo(g.anterior)} para comparar.`
  }
  const cuanto = Math.abs(v.variacion) < 0.05 ? 'lo mismo que' : `${numero(Math.abs(v.variacion), 1)}% ${v.variacion > 0 ? 'más' : 'menos'} que`
  let frase = `${base}, ${cuanto} en ${mesLargo(g.anterior)}`
  if (a.variacion !== null && a.meses > 1) {
    frase += a.meses_comparados === a.meses
      ? `; en el año van ${numero(Math.abs(a.variacion), 1)}% ${a.variacion >= 0 ? 'arriba' : 'abajo'}`
      : `; en los ${a.meses_comparados} meses que se pueden comparar van ${numero(Math.abs(a.variacion), 1)}% ${a.variacion >= 0 ? 'arriba' : 'abajo'}`
  }
  return `${frase}.`
}

/** De dónde sale el margen de este mes y del de comparación, si alguno sale del costo por artículo cargado (el archivo
 *  no traía el margen): la frase que va al lado del margen. null si los dos salen del archivo. Pura. */
export function fuenteDelMargen(m: Gestion['resumen']['margen'], mes: string, anterior: string): string | null {
  const meses = [m.fuente === 'costos' ? mesLargo(mes) : null, m.fuente_antes === 'costos' ? mesLargo(anterior) : null].filter(Boolean)
  if (!meses.length) return null
  const cobertura = m.fuente === 'costos' && m.cobertura_pct !== null && m.cobertura_pct !== undefined && m.cobertura_pct < 99.5
    ? ` (los artículos con costo cubren el ${numero(m.cobertura_pct, 1)}% de la venta)` : ''
  return `El margen de ${meses.join(' y de ')} sale del costo por artículo cargado: el archivo no traía el margen${cobertura}.`
}

/** El cambio del margen sobre la venta, en puntos: el que manda el servidor (sale de los pesos); si no lo manda, la resta. */
export function puntosDelMargen(m: Gestion['resumen']['margen']): number | null {
  if (m.puntos !== undefined) return m.puntos
  return m.pct !== null && m.pct_antes !== null ? m.pct - m.pct_antes : null
}

/** 1. ¿Cómo nos fue? En una o dos líneas. */
export function comoNosFue(g: Gestion): string {
  const { venta, clientes, margen } = g.resumen
  if (venta.variacion === null) {
    const falta = noHabianComprado(g)
      ? `En ${mesLargo(g.anterior)} no habían comprado: no hay variación.`
      : 'Falta el año anterior para comparar.'
    return `Vendimos ${plata(venta.ahora)} a ${numero(clientes.ahora)} clientes activos. ${falta}`
  }
  const partes = [`La venta ${cambio(venta.variacion)} (${plataConSigno(venta.diferencia)}) contra ${mesLargo(g.anterior)}`]
  if (clientes.variacion !== null) partes.push(`compraron ${numero(clientes.ahora)} clientes (${porcentaje(clientes.variacion)})`)
  let frase = partes.join(' y ') + '.'
  const cambioDelMargen = puntosDelMargen(margen)
  if (margen.pct !== null && cambioDelMargen !== null) {
    frase += ` El margen fue ${numero(margen.pct, 1)}% de la venta (${puntos(cambioDelMargen)}).`
  }
  return frase
}

/** «¿Dónde se perdió la venta?» solo si se perdió: el título va con el signo de la variación. */
export function dondeCambio(total: number | null | undefined): string {
  if (total === null || total === undefined || total === 0) return '¿Dónde cambió la venta?'
  return total < 0 ? '¿Dónde se perdió la venta?' : '¿Dónde se ganó la venta?'
}

/** Las categorías (o sucursales) que no vinieron en el archivo del mes, dichas como tales y no como pérdida; y las
 *  categorías de este mes que no vinieron en el archivo del año anterior, que no son venta ganada. */
export function ausentesEnPalabras(g: Gestion, dimension: 'categoria' | 'sucursal' = 'categoria'): string | null {
  const lista = g.ausentes?.[dimension] ?? []
  if (!lista.length) return null
  const una = dimension === 'categoria' ? ['La categoría', 'Las categorías'] : ['La sucursal', 'Las sucursales']
  const frase = (faltaEn: string, vinoEn: string, cuales: Ausente[], que: string) => {
    if (!cuales.length) return null
    const nombres = cuales.map((a) => `${a.valor} (${plata(a.venta ?? a.venta_antes)} en ${mesLargo(vinoEn)})`)
    return cuales.length === 1
      ? `${una[0]} ${nombres[0]} no vino en el archivo de ${mesLargo(faltaEn)}: no se cuenta como venta ${que}.`
      : `${una[1]} ${enumerar(nombres)} no vinieron en el archivo de ${mesLargo(faltaEn)}: no se cuentan como venta ${que}.`
  }
  const antes = lista.filter((a) => a.falta_en === g.anterior)
  return [
    frase(g.mes, g.anterior, lista.filter((a) => a.falta_en !== g.anterior), 'perdida'),
    frase(g.anterior, g.mes, antes, 'ganada'),
  ].filter(Boolean).join(' ')
}

/** «a, b y c». */
export function enumerar(partes: string[]): string {
  return partes.length <= 1 ? (partes[0] ?? '') : `${partes.slice(0, -1).join(', ')} y ${partes[partes.length - 1]}`
}

/** El efecto que más pesa de la descomposición, y el que fue para el otro lado. */
function efectos(d: Descomposicion): { mayor: Factor; contra: Factor | null } {
  const orden = [...d.factores].sort((a, b) => Math.abs(b.efecto) - Math.abs(a.efecto))
  const mayor = orden[0]
  const contra = orden.find((f) => f !== mayor && Math.sign(f.efecto) === -Math.sign(mayor.efecto) && Math.abs(f.puntos) >= 0.5) ?? null
  return { mayor, contra }
}

/** 2. ¿Qué lo explica? */
export function queLoExplica(g: Gestion): string {
  const d = g.descomposicion
  if (!d) return 'Para repartir la variación hace falta el mismo mes del año anterior.'
  const { mayor, contra } = efectos(d)
  let frase = Math.abs(mayor.puntos) < 0.05
    ? 'Clientes, compras por cliente y gasto por compra quedaron casi iguales.'
    : `Sobre todo, ${EN_LA_FRASE[mayor.factor][mayor.efecto < 0 ? 0 : 1]} (${puntos(mayor.puntos)})`
  if (contra) frase += `; ${EN_LA_FRASE[contra.factor][contra.efecto < 0 ? 0 : 1]} compensó ${numero(Math.abs(contra.puntos), 1)} puntos`
  if (Math.abs(mayor.puntos) >= 0.05) frase += '.'
  // Lo que no vino en el archivo no es lo que más restó (el servidor ya lo saca; esto cuida a uno viejo).
  const noVino = new Set([...(g.ausentes?.sucursal ?? []), ...(g.ausentes?.categoria ?? [])].map((a) => a.valor))
  // Con el filtro, las sucursales (y a veces las categorías) son de todos los VIP: no se nombran como del grupo.
  const sucursal = noSeFiltra(g, 'sucursales') ? undefined : g.sucursales.find((s) => (s.diferencia ?? 0) < 0 && !noVino.has(s.valor))
  const categoria = noSeFiltra(g, 'categorias') ? undefined : g.categorias.find((c) => (c.diferencia ?? 0) < 0 && !noVino.has(c.valor))
  const donde = [sucursal && `la sucursal ${sucursal.valor}`, categoria && `la categoría ${categoria.valor}`].filter(Boolean)
  if (donde.length && (d.total ?? 0) < 0) frase += ` Lo que más restó: ${donde.join(' y ')}.`
  return frase
}

/** 3. ¿Qué podemos hacer? Los grupos de Valentina son los de hoy (su último análisis); el de la frecuencia, del mes
 *  elegido: si no es el último, la frase dice de cuándo es cada uno. */
export function queHacemos(g: Gestion): string {
  const riesgo = g.grupos.find((x) => x.clave === 'riesgo')
  const frecuencia = g.grupos.find((x) => x.clave === 'frecuencia')
  // Clientes distintos: el que dejó dos categorías cuenta una vez (no la suma de los grupos).
  const dejaron = g.valentina.dejaron?.clientes ?? 0
  const deHoy: string[] = []
  if (riesgo?.clientes) deHoy.push(`${numero(riesgo.clientes)} clientes con alto riesgo de abandono (${plata(riesgo.venta_en_juego)} por trimestre en juego)`)
  const frec = frecuencia?.clientes ? numero(frecuencia.clientes) : null
  const n = Math.min(10, g.expuestos.length)
  const empezar = n > 1 ? ` Empezar por los ${n} con más venta expuesta.` : n === 1 ? ' Empezar por el cliente con más venta expuesta.' : ''
  if (g.mes === g.ultimo_mes) {
    const partes = [...deHoy]
    if (frec) partes.push(`${frec} que vienen menos que hace un año`)
    if (dejaron) partes.push(`${numero(dejaron)} que dejaron alguna categoría`)
    if (!partes.length) return 'Cuando Valentina publique su análisis de cada cliente, acá van los grupos para accionar.'
    return `Hay ${enumerar(partes)}.${empezar}`
  }
  if (dejaron) deHoy.push(`${numero(dejaron)} que dejaron alguna categoría`)
  const frases: string[] = []
  if (deHoy.length) {
    frases.push(`Hoy${g.valentina.mes ? ` (análisis de Valentina de ${mesLargo(g.valentina.mes)})` : ''} hay ${enumerar(deHoy)}.`)
  }
  if (frec) frases.push(`En ${mesLargo(g.mes)}, ${frec} venían menos que un año antes.`)
  if (!frases.length) return 'Cuando Valentina publique su análisis de cada cliente, acá van los grupos para accionar.'
  return `${frases.join(' ')}${deHoy.length ? empezar : ''}`
}

/** La frase que abre «¿Cómo nos fue?». */
export function fraseComoNosFue(g: Gestion): string {
  const base = 'Mismos clientes contra el mismo mes del año anterior, sin IVA'
  const dia = g.por_dia && g.hay_anterior
    ? `, por día (${mesSinAnio(g.mes)} tuvo ${g.dias.mes} días y ${mesLargo(g.anterior)}, ${g.dias.anterior})` : ''
  const total = g.resumen.venta.diferencia ?? 0
  const frase = `${base}${dia}. ${comoNosFue(g)}`
  // Con el filtro, la venta por sucursal es de todos los VIP (viene en totales, sin cliente): no explica la del grupo.
  if (!total || noSeFiltra(g, 'sucursales')) return frase
  const baja = total < 0
  // Las que más se movieron para el lado de la variación (no las primeras de la lista: vienen de la que más restó).
  const movieron = lasQueMasMovieron(g.sucursales, 5)
  const mismas = baja ? movieron.restaron : movieron.sumaron
  if (!mismas.length) return frase
  const lado = (s: Aporte) => Math.sign(s.diferencia ?? 0) * Math.sign(total)
  const todas = g.sucursales.filter((s) => lado(s) > 0).length
  const contra = g.sucursales.filter((s) => lado(s) < 0)
  const suma = Math.abs(mismas.reduce((s, x) => s + (x.diferencia ?? 0), 0))
  const k = mismas.length
  const [uno, varios] = baja ? ['perdió', 'perdieron'] : ['ganó', 'ganaron']
  if (suma <= Math.abs(total)) {
    const quien = k === 1 ? `La sucursal que más ${uno} explica` : `Las ${k} sucursales que más ${varios} explican`
    return `${frase} ${quien} ${plata(suma)} de la ${baja ? 'caída' : 'suba'}.`
  }
  // Revisión final del 21/12/2026: si otras fueron para el otro lado, las que más se movieron suman más que toda la
  // variación, y «explican $ X de la caída» diría que una parte es más grande que el todo.
  const quien = k === 1 ? `La sucursal que ${uno} vendió` : `Las ${k} sucursales que ${k < todas ? 'más ' : ''}${varios} vendieron`
  const compensaron = Math.abs(contra.reduce((s, x) => s + (x.diferencia ?? 0), 0))
  const otras = baja
    ? (contra.length === 1 ? 'la que ganó compensó' : 'las que ganaron compensaron')
    : (contra.length === 1 ? 'la que perdió restó' : 'las que perdieron restaron')
  return `${frase} ${quien} ${plata(suma)} ${baja ? 'menos' : 'más'}${compensaron ? `; ${otras} ${plata(compensaron)}` : ''}.`
}

/** La frase que abre «¿Qué lo explica?». */
export function fraseQueLoExplica(g: Gestion): string {
  const d = g.descomposicion
  if (!d) return queLoExplica(g)
  const partes = d.factores.map((f) => `${NOMBRE_DEL_FACTOR[f.factor].toLowerCase()} ${porcentaje(f.variacion)}`)
  return `La venta es clientes activos × compras por cliente × gasto por compra. Contra ${mesLargo(g.anterior)}: ${partes.join(', ')}. ${queLoExplica(g)}`
}

/** La frase que abre «¿Qué podemos hacer?». */
export function fraseQueHacemos(g: Gestion): string {
  const v = g.valentina
  const base = queHacemos(g)
  if (!v.mes) return base
  return `${base} Los montos son estimaciones, del análisis de Valentina de ${mesLargo(v.mes)} y de las compras de cada cliente.`
}

// ---------------------------------------------------------------------------
// La pantalla: qué informe se muestra mientras llegan /gestion y /tablero (revisión final del 21/12/2026)
// ---------------------------------------------------------------------------

/** El pedido del informe: el mes elegido (null: el último), la vuelta (sube con cada carga y con «Reintentar») y el
 *  filtro general (su clave canónica, vacía sin filtro: etapa 3). Así, mientras llega el de otro filtro, el de antes
 *  queda más tenue. */
export function claveDelInforme(mes: string | null, version: number, filtro = ''): string {
  return `${mes ?? ''}|${version}|${filtro}`
}

/** Qué informe va en la pantalla, con el pedido de ahora (`clave`), la última respuesta buena (`ok`), el último error
 *  (`fallo`; `sinDatos`: un 404 pedido sin mes) y el último mes del tablero (undefined: el tablero no llegó o falló).
 *  - El informe que llegó se muestra aunque falte el tablero.
 *  - Mientras llega el de otro mes, el de antes queda, pero no `alDia` (más tenue y sin la banda de calidad).
 *  - Si el pedido de ahora falló, solo el error: no el informe de otro mes bajo el título de este.
 *  - Un 404 sin mes es «no hay datos» solo si el tablero lo confirma; si el tablero tiene datos (la API de antes, sin
 *    /gestion, mientras se publica; o se borró todo entre un pedido y otro), es un error que se puede reintentar.
 *  Pura. */
export function informeAMostrar(
  clave: string,
  ok: { clave: string; g: Gestion } | null,
  fallo: { clave: string; texto: string; sinDatos: boolean } | null,
  ultimoMes: string | null | undefined,
): { g: Gestion | null; alDia: boolean; error: string | null } {
  if (fallo && fallo.clave === clave) {
    if (!fallo.sinDatos) return { g: null, alDia: false, error: fallo.texto }
    return { g: null, alDia: false, error: ultimoMes ? 'No se pudo armar el informe del mes.' : null }
  }
  return { g: ok?.g ?? null, alDia: !!ok && ok.clave === clave, error: null }
}

// ---------------------------------------------------------------------------
// El informe de Valentina, repartido
// ---------------------------------------------------------------------------

function sinMarcas(texto: string): string {
  // NFD separa la tilde de su letra: la tilde se va y lo que no es letra o número (emojis, signos) queda como espacio.
  let limpio = ''
  for (const c of texto.normalize('NFD')) {
    const k = c.charCodeAt(0)
    if (k >= 0x300 && k <= 0x36f) continue
    limpio += /[A-Za-z0-9]/.test(c) ? c : ' '
  }
  return limpio.replace(/\s+/g, ' ').trim().toLowerCase()
}

/** Lo que va debajo de un título del informe (### 📌 Lo que no sé todavía), sin el título; null si no está.
 *  Encuentra el título sin mirar emojis, tildes ni mayúsculas. Termina en el próximo título del mismo nivel o más alto. */
export function seccionDelInforme(md: string | null | undefined, titulo: string): string | null {
  if (!md) return null
  const buscado = sinMarcas(titulo)
  const lineas = md.split(/\r?\n/)
  let nivel = 0
  const salida: string[] = []
  for (const linea of lineas) {
    const m = /^(#{1,6})\s+(.*)$/.exec(linea)
    if (nivel) {
      if (m && m[1].length <= nivel) break
      salida.push(linea)
    } else if (m && sinMarcas(m[2]).includes(buscado)) {
      nivel = m[1].length
    }
  }
  if (!nivel) return null
  const texto = salida.join('\n').trim()
  return texto || null
}

// ---------------------------------------------------------------------------
// La ficha: qué mide cada riesgo y cómo leerlos juntos (Carolina)
// ---------------------------------------------------------------------------

export const QUE_MIDE_EL_ESTADO = 'El estado sale de una regla sobre sus últimos 6 meses (ver Definiciones): mira lo que ya pasó.'
export const QUE_MIDE_LA_PROBABILIDAD =
  'La estima el modelo de Valentina: qué tan probable es que deje de comprar en los próximos meses.'

/** Una sola lectura del estado, el puntaje y la probabilidad, con la razón principal. Pura. */
export function lecturaDelRiesgo(segmento: string | null | undefined, riesgo: number | null | undefined,
                                 probabilidad: number | null | undefined, umbral = 0.3): string {
  const alto = probabilidad !== null && probabilidad !== undefined && probabilidad >= umbral
  const pct = probabilidad === null || probabilidad === undefined ? null : `${Math.round(probabilidad * 100)}%`
  const malo = segmento === 'En riesgo' || segmento === 'Perdido' || segmento === 'Bajando'
  if (pct === null) {
    if (!segmento) return 'Sin datos para leer el riesgo.'
    return malo
      ? `Por sus últimos meses está «${segmento}» (puntaje ${riesgo ?? '—'} de 100). Valentina todavía no le calculó la probabilidad de abandono.`
      : `Por sus últimos meses está «${segmento}». Valentina todavía no le calculó la probabilidad de abandono.`
  }
  // Un «Perdido» ya no compra hace 3 meses o más: no se puede decir que «siga comprando» (revisión del 21/12/2026).
  if (segmento === 'Perdido') {
    return alto
      ? `No compra hace 3 meses o más (está «Perdido», puntaje ${riesgo ?? '—'} de 100) y el modelo de Valentina le da ${pct} de probabilidad de abandono: lo más probable es que no vuelva sin una acción.`
      : `No compra hace 3 meses o más (está «Perdido», puntaje ${riesgo ?? '—'} de 100), pero el modelo de Valentina le da ${pct} de probabilidad de abandono: puede que vuelva, conviene contactarlo.`
  }
  if (malo && !alto) {
    return `Compró menos (está «${segmento}», puntaje ${riesgo ?? '—'} de 100), pero el modelo de Valentina le da ${pct} de probabilidad de dejar: lo más probable es que siga comprando.`
  }
  if (malo && alto) {
    return `Compró menos (está «${segmento}», puntaje ${riesgo ?? '—'} de 100) y el modelo de Valentina le da ${pct} de probabilidad de dejar: es de los que hay que cuidar.`
  }
  if (!malo && alto) {
    return `Por ahora compra normal (está «${segmento ?? '—'}»), pero el modelo de Valentina le da ${pct} de probabilidad de dejar: conviene mirarlo antes de que baje.`
  }
  return `Compra normal (está «${segmento ?? '—'}») y el modelo de Valentina le da ${pct} de probabilidad de dejar: sin señales de abandono.`
}

// ---------------------------------------------------------------------------
// Para los gráficos
// ---------------------------------------------------------------------------

const CORTOS = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic']

export type PuntoAnual = {
  mes: string; nombre: string; este: number | null; anterior: number | null
  /** La venta esperada (estimación): el último mes real y el que viene, para el tramo punteado; con su rango. */
  esperada?: number | null; rango?: [number, number] | null
}

type Esperada = { mes: string; venta: number; desde?: number; hasta?: number }

/** Suma a los 12 meses del gráfico la venta esperada del mes que viene, si es de ese año: un tramo punteado desde el
 *  último mes cargado, con su rango. Así hay un solo gráfico de la venta por mes (revisión del 21/12/2026). Pura. */
export function conEsperada(puntos: PuntoAnual[], p: Esperada | null | undefined, ultimoMes: string): PuntoAnual[] {
  const i = puntos.findIndex((x) => x.mes === ultimoMes)
  const j = p?.venta ? puntos.findIndex((x) => x.mes === p.mes) : -1
  if (!p?.venta || i < 0 || j !== i + 1 || puntos[i].este === null) return puntos
  return puntos.map((x, k) => k === i ? { ...x, esperada: x.este }
    : k === j ? { ...x, esperada: p.venta,
                  rango: p.desde !== undefined && p.hasta !== undefined ? [p.venta - p.desde, p.hasta - p.venta] : null }
    : x)
}

function diasDelMes(anio: number, mes: number): number {
  return new Date(anio, mes, 0).getDate()
}

/** La variación de un mes contra el mismo del año anterior como la cuenta la tarjeta: por día si los dos meses
 *  tienen distinta cantidad de días (un febrero bisiesto). Pura. */
export function variacionDelMes(mes: string, este: number, anterior: number): { variacion: number | null; porDia: boolean } {
  const [a, m] = mes.split('-').map(Number)
  const factor = diasDelMes(a, m) / diasDelMes(a - 1, m)
  const antes = anterior * factor
  return { variacion: antes > 0 ? 100 * (este / antes - 1) : null, porDia: Math.abs(factor - 1) > 1e-9 }
}

/** Las rayas de un eje que no arranca en cero (el margen): en números redondos, cada 0,5, 1, 2 o 5 puntos, con el
 *  dominio justo en la primera y la última. Pura. */
export function ejeRedondo(valores: number[]): { dominio: [number, number]; rayas: number[] } | null {
  if (!valores.length) return null
  const bajo = Math.floor(Math.min(...valores) - 0.5)
  const alto = Math.ceil(Math.max(...valores) + 0.5)
  const rango = alto - bajo
  const paso = rango <= 3 ? 0.5 : rango <= 6 ? 1 : rango <= 12 ? 2 : 5
  const desde = Math.floor(bajo / paso) * paso
  const hasta = Math.ceil(alto / paso) * paso
  const rayas: number[] = []
  for (let v = desde; v <= hasta + 1e-9; v += paso) rayas.push(Math.round(v * 10) / 10)
  return { dominio: [desde, hasta], rayas }
}

/** Qué parte de la variación total es la de una sucursal o categoría (la medida de la especificación: su diferencia
 *  sobre la variación total), en palabras. null si la variación total es casi cero (ahí esa cuenta explota). Pura. */
export function parteDeLaVariacion(diferencia: number | null, total: number | null | undefined,
                                   base: number | null | undefined): string | null {
  if (diferencia === null || total === null || total === undefined || !base || Math.abs(total) < 0.005 * base) return null
  const parte = Math.round((100 * diferencia) / total)
  const sentido = total < 0 ? 'caída' : 'suba'
  return parte >= 0 ? `Es el ${numero(parte)}% de la ${sentido} total` : `Compensó el ${numero(-parte)}% de la ${sentido} total`
}

/** De cuándo son las predicciones ya cumplidas: «septiembre a noviembre 2026 (3 meses)». */
export function periodoDePrueba(aciertos: Acierto[]): string | null {
  if (!aciertos.length) return null
  const desde = aciertos[0].mes
  const hasta = aciertos[aciertos.length - 1].mes
  if (aciertos.length === 1) return `${mesLargo(desde)} (1 mes)`
  const inicio = desde.slice(0, 4) === hasta.slice(0, 4) ? mesSinAnio(desde) : mesLargo(desde)
  return `${inicio} a ${mesLargo(hasta)} (${aciertos.length} meses)`
}

export type Cierre = {
  anio: number; vendido: number; esperado: number; total: number
  total_desde: number | null; total_hasta: number | null
  anterior: number | null; variacion: number | null
  /** Los meses que se estiman con la tendencia del año (los que vienen después del que se predijo). */
  con_tendencia: string[]
}

/** El cierre del año (estimación, sin acciones): lo vendido en el año más la venta esperada del mes que viene (la
 *  predicción, con su rango) y, si faltan más meses, esos con la tendencia del año (el mismo mes del año anterior ×
 *  lo que va el año contra el anterior). Contra el año anterior entero. null si el año ya cerró, si la predicción no
 *  es del mes que sigue al último cargado o si falta algún mes para la cuenta. Pura. */
export function cierreDelAnio(serie: { mes: string; venta: number }[], p: Esperada | null | undefined,
                              ultimoMes: string): Cierre | null {
  if (!p?.venta) return null
  const anio = Number(ultimoMes.slice(0, 4))
  const ultimo = Number(ultimoMes.slice(5, 7))
  const mm = (a: number, k: number) => `${a}-${String(k).padStart(2, '0')}`
  if (ultimo === 12 || p.mes !== mm(anio, ultimo + 1)) return null
  const por = new Map(serie.map((s) => [s.mes, s.venta]))
  let vendido = 0
  let mismosAntes = 0
  let hayAntes = true
  for (let k = 1; k <= ultimo; k++) {
    const v = por.get(mm(anio, k))
    if (v === undefined) return null
    vendido += v
    const b = por.get(mm(anio - 1, k))
    if (b === undefined) hayAntes = false
    else mismosAntes += b
  }
  const restantes: number[] = []
  for (let k = ultimo + 2; k <= 12; k++) restantes.push(k)
  let resto = 0
  if (restantes.length) {
    if (!hayAntes || mismosAntes <= 0) return null
    const tendencia = vendido / mismosAntes
    for (const k of restantes) {
      const b = por.get(mm(anio - 1, k))
      if (b === undefined) return null
      resto += b * tendencia
    }
  }
  const total = vendido + p.venta + resto
  // El rango de la predicción, en proporción, también para los meses que se estiman con la tendencia.
  const extremo = (x: number | undefined) => x === undefined ? null : Math.round(vendido + x + resto * (x / p.venta))
  let anterior: number | null = 0
  for (let k = 1; k <= 12; k++) {
    const b = por.get(mm(anio - 1, k))
    if (b === undefined) { anterior = null; break }
    anterior += b
  }
  return {
    anio, vendido, esperado: Math.round(p.venta + resto), total: Math.round(total),
    total_desde: extremo(p.desde), total_hasta: extremo(p.hasta),
    anterior, variacion: anterior ? 100 * (total / anterior - 1) : null,
    con_tendencia: restantes.map((k) => mm(anio, k)),
  }
}

/** Los 12 meses del año del mes elegido, con este año y el anterior (null donde no hay dato), de una medida. Pura. */
export function serieAnual(serie: Gestion['serie'], mes: string,
                           medida: (m: Gestion['serie'][number]) => number | null): PuntoAnual[] {
  const anio = Number(mes.slice(0, 4))
  const por = new Map(serie.map((s) => [s.mes, s]))
  return CORTOS.map((nombre, i) => {
    const mm = String(i + 1).padStart(2, '0')
    const este = por.get(`${anio}-${mm}`)
    const antes = por.get(`${anio - 1}-${mm}`)
    return { mes: `${anio}-${mm}`, nombre, este: este ? medida(este) : null, anterior: antes ? medida(antes) : null }
  })
}

/** El margen como % de la venta de un mes (null si no hubo venta). Sin redondear: se redondea al mostrarlo, así el
 *  cambio en puntos no sale de restar dos números ya redondeados. */
export function margenPct(m: { venta: number; margen: number }): number | null {
  return m.venta > 0 ? (100 * m.margen) / m.venta : null
}

export type Barra = { inicio: number; ancho: number; negativa: boolean }

/** Dónde va el cero y cada barra (en % del ancho) de unas barras que pueden ir para los dos lados.
 *  Si todas restan, el cero queda a la derecha; si todas suman, a la izquierda. Pura. */
export function barrasDivergentes(valores: number[]): { cero: number; barras: Barra[] } {
  const neg = Math.max(0, ...valores.map((v) => -v))
  const pos = Math.max(0, ...valores.map((v) => v))
  const total = neg + pos
  if (!total) return { cero: 0, barras: valores.map(() => ({ inicio: 0, ancho: 0, negativa: false })) }
  const cero = (100 * neg) / total
  return {
    cero,
    barras: valores.map((v) => {
      const ancho = (100 * Math.abs(v)) / total
      return v < 0 ? { inicio: cero - ancho, ancho, negativa: true } : { inicio: cero, ancho, negativa: false }
    }),
  }
}

/** Las que más restaron y las que más sumaron (n de cada lado), sin las que no cambiaron. Pura. */
export function lasQueMasMovieron(filas: Aporte[], n = 5): { restaron: Aporte[]; sumaron: Aporte[] } {
  const con = filas.filter((f) => f.diferencia !== null && f.diferencia !== 0)
  const restaron = con.filter((f) => (f.diferencia ?? 0) < 0).sort((a, b) => (a.diferencia ?? 0) - (b.diferencia ?? 0)).slice(0, n)
  const sumaron = con.filter((f) => (f.diferencia ?? 0) > 0).sort((a, b) => (b.diferencia ?? 0) - (a.diferencia ?? 0)).slice(0, n)
  return { restaron, sumaron }
}

/** El error promedio (en valor absoluto) de las predicciones ya cumplidas. */
export function errorPromedio(aciertos: Acierto[]): number | null {
  if (!aciertos.length) return null
  return Math.round((10 * aciertos.reduce((s, a) => s + Math.abs(a.error), 0)) / aciertos.length) / 10
}

/**
 * La firma de los avisos de la banda de calidad: el mes, cuántos son y el texto de cada uno. Ivan (21/12/2026): «me
 * gusta esto pero debería tener un botón para minimizar la alerta». La banda plegada se recuerda en el navegador
 * con esta firma: si cambian los avisos (otro mes, uno nuevo, otro texto), se vuelve a abrir sola.
 */
export function firmaDeAvisos(mes: string, avisos: Aviso[]): string {
  return [mes, String(avisos.length), ...avisos.map((a) => `${a.tipo}:${a.texto}`)].join('\n')
}

/** Si la banda va plegada: hay avisos y lo que quedó guardado al minimizarla es la firma de estos mismos avisos. */
export function bandaPlegada(guardada: string | null, mes: string, avisos: Aviso[]): boolean {
  return avisos.length > 0 && guardada === firmaDeAvisos(mes, avisos)
}

// ---------------------------------------------------------------------------
// Los eventos comerciales del Calendario (21/12/2026)
// ---------------------------------------------------------------------------

/** "2026-11-04" → «04/11». */
export function fechaCorta(iso: string): string {
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}`
}

/** Las fechas de una acción: «04/11», «11/11 al 16/11», «04/11, 11/11, 18/11 y 25/11». */
export function fechasDelEvento(tramos: [string, string][]): string {
  return enumerar(tramos.map(([d, h]) => (d === h ? fechaCorta(d) : `${fechaCorta(d)} al ${fechaCorta(h)}`)))
}

function acciones(n: number): string {
  return `${numero(n)} ${n === 1 ? 'acción comercial' : 'acciones comerciales'}`
}

/** La frase de arriba del bloque: cuántas acciones y cuántos días con alguna, este mes y el mismo del año anterior. */
export function fraseDeEventos(e: Eventos): string {
  const ahora = e.acciones
    ? `${acciones(e.acciones)} de Tienda Inglesa en el Calendario de ${mesLargo(e.mes)}: ${numero(e.dias_con_accion)} de sus ${numero(e.dias)} días tuvieron alguna.`
    : `El Calendario no tiene acciones comerciales de Tienda Inglesa en ${mesLargo(e.mes)}.`
  const a = e.anterior
  const antes = a.acciones
    ? `En ${mesLargo(a.mes)} fueron ${numero(a.acciones)}, en ${numero(a.dias_con_accion)} de ${numero(a.dias)} días.`
    : `En ${mesLargo(a.mes)} no tiene ninguna.`
  return `${ahora} ${antes}`
}

/** «2 acciones · 7 días (noviembre 2025: 2)». */
export function resumenDelGrupo(g: GrupoDeEventos, anterior: string): string {
  const ahora = g.acciones ? `${numero(g.acciones)} ${g.acciones === 1 ? 'acción' : 'acciones'} · ${numero(g.dias)} ${g.dias === 1 ? 'día' : 'días'}` : 'ninguna'
  return `${ahora} (${mesLargo(anterior)}: ${numero(g.acciones_antes)})`
}

/** Lo que vendieron los VIP esos días contra lo esperado: «Venta VIP: $ 1,2 M por día contra $ 1 M esperados
 *  (+18%)» o, en una de una categoría, «Frutas y verduras: … (pesó 9% de la venta; los otros días, 7,5%)». */
export function medicionEnPalabras(m: Medicion, categoria: string | null): string {
  const quien = m.de === 'categoria' && categoria ? categoria : 'Venta VIP'
  const peso = m.de === 'categoria' && m.peso !== undefined && m.peso_base !== undefined
    ? ` Pesó ${numero(m.peso, 1)}% de la venta VIP esos días; los otros, ${numero(m.peso_base, 1)}%.`
    : ''
  return `${quien}: ${plata(m.venta_dia)} por día contra ${plata(m.esperada_dia)} esperados (${porcentaje(m.variacion)}; ${plataConSigno(m.diferencia)} en ${numero(m.dias)} ${m.dias === 1 ? 'día' : 'días'}).${peso}`
}
