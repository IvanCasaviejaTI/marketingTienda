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

export type Aporte = {
  valor: string; venta: number; venta_antes: number | null; diferencia: number | null
  variacion: number | null; puntos: number | null; clientes: number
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

export type Gestion = {
  mes: string; ultimo_mes: string; primer_mes: string; anterior: string; hay_anterior: boolean
  dias: { mes: number; anterior: number }; por_dia: boolean
  serie: { mes: string; venta: number; margen: number; clientes: number; tickets: number }[]
  resumen: {
    venta: { ahora: number; antes: number | null; diferencia: number | null; variacion: number | null }
    margen: { ahora: number; antes: number | null; variacion: number | null; pct: number | null; pct_antes: number | null }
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
  segmentos: VentaPorSegmento[]
  grupos: Grupo[]
  expuestos: Expuesto[]
  valentina: {
    mes: string | null; clientes: number; con_probabilidad: number
    riesgo_alto: { clientes: number; venta_3m: number }
    potencial: { clientes: number; mensual: number }
    proxima: { categoria: string; clientes: number; potencial_mensual: number; probabilidad: number | null }[]
  }
  aciertos: Acierto[]
  recuperar: { clientes: number; venta: number }
  sucursal_principal: { sucursal: string | null; clientes: number; venta_12m: number; bajando: number }[]
  calidad: {
    ultima_carga: { archivo: string; meses: string[]; fecha: string | null } | null
    cargas_cortadas: number
    avisos: Aviso[]
    cobertura: { campo: string; con_dato: number | null; total: number }[]
  }
  definiciones: {
    segmentos: { segmento: string; regla: string }[]; riesgo: string
    riesgo_alto: number; menos_dias_por_mes: number; meses_frecuencia: number; salto_puntos: number
  }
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

/** La frase de arriba de todo. */
export function titular(g: Gestion): string {
  const v = g.resumen.venta
  const a = g.resumen.acumulado
  const base = `En ${mesLargo(g.mes)} los clientes VIP compraron ${plata(v.ahora)}`
  if (v.variacion === null) return `${base}. No hay datos de ${mesLargo(g.anterior)} para comparar.`
  const cuanto = Math.abs(v.variacion) < 0.05 ? 'lo mismo que' : `${numero(Math.abs(v.variacion), 1)}% ${v.variacion > 0 ? 'más' : 'menos'} que`
  let frase = `${base}, ${cuanto} en ${mesLargo(g.anterior)}`
  if (a.variacion !== null && a.meses > 1) {
    frase += a.meses_comparados === a.meses
      ? `; en el año van ${numero(Math.abs(a.variacion), 1)}% ${a.variacion >= 0 ? 'arriba' : 'abajo'}`
      : `; en los ${a.meses_comparados} meses que se pueden comparar van ${numero(Math.abs(a.variacion), 1)}% ${a.variacion >= 0 ? 'arriba' : 'abajo'}`
  }
  return `${frase}.`
}

/** 1. ¿Cómo nos fue? En una o dos líneas. */
export function comoNosFue(g: Gestion): string {
  const { venta, clientes, margen } = g.resumen
  if (venta.variacion === null) {
    return `Vendimos ${plata(venta.ahora)} a ${numero(clientes.ahora)} clientes activos. Falta el año anterior para comparar.`
  }
  const partes = [`La venta ${cambio(venta.variacion)} (${plataConSigno(venta.diferencia)}) contra ${mesLargo(g.anterior)}`]
  if (clientes.variacion !== null) partes.push(`compraron ${numero(clientes.ahora)} clientes (${porcentaje(clientes.variacion)})`)
  let frase = partes.join(' y ') + '.'
  if (margen.pct !== null && margen.pct_antes !== null) {
    frase += ` El margen fue ${numero(margen.pct, 1)}% de la venta (${puntos(margen.pct - margen.pct_antes)}).`
  }
  return frase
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
  const sucursal = g.sucursales.find((s) => (s.diferencia ?? 0) < 0)
  const categoria = g.categorias.find((c) => (c.diferencia ?? 0) < 0)
  const donde = [sucursal && `la sucursal ${sucursal.valor}`, categoria && `la categoría ${categoria.valor}`].filter(Boolean)
  if (donde.length && (d.total ?? 0) < 0) frase += ` Lo que más restó: ${donde.join(' y ')}.`
  return frase
}

/** 3. ¿Qué podemos hacer? */
export function queHacemos(g: Gestion): string {
  const riesgo = g.grupos.find((x) => x.clave === 'riesgo')
  const frecuencia = g.grupos.find((x) => x.clave === 'frecuencia')
  const partes: string[] = []
  if (riesgo?.clientes) partes.push(`${numero(riesgo.clientes)} clientes con alto riesgo de abandono (${plata(riesgo.venta_en_juego)} por trimestre en juego)`)
  if (frecuencia?.clientes) partes.push(`${numero(frecuencia.clientes)} que vienen menos que hace un año`)
  const dejaron = g.grupos.filter((x) => x.clave.startsWith('dejaron:') && x.clientes)
  if (dejaron.length) partes.push(`${numero(dejaron.reduce((s, x) => s + (x.clientes ?? 0), 0))} que dejaron alguna categoría`)
  if (!partes.length) return 'Cuando Valentina publique su análisis de cada cliente, acá van los grupos para accionar.'
  const n = Math.min(10, g.expuestos.length)
  const empezar = n > 1 ? ` Empezar por los ${n} con más venta expuesta.` : n === 1 ? ' Empezar por el cliente con más venta expuesta.' : ''
  return `Hay ${partes.join(', ')}.${empezar}`
}

/** La frase que abre «¿Cómo nos fue?». */
export function fraseComoNosFue(g: Gestion): string {
  const base = 'Mismos clientes contra el mismo mes del año anterior, sin IVA'
  const dia = g.por_dia ? `, por día (${mesSinAnio(g.mes)} tuvo ${g.dias.mes} días y ${mesLargo(g.anterior)}, ${g.dias.anterior})` : ''
  const perdio = g.sucursales.filter((s) => (s.diferencia ?? 0) < 0)
  const restan = perdio.slice(0, 5).reduce((s, x) => s + (x.diferencia ?? 0), 0)
  const total = g.resumen.venta.diferencia ?? 0
  let frase = `${base}${dia}. ${comoNosFue(g)}`
  if (total < 0 && perdio.length) {
    frase += ` Las ${Math.min(5, perdio.length)} sucursales que más perdieron explican ${plata(Math.abs(restan))} de la caída.`
  }
  return frase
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

export type PuntoAnual = { mes: string; nombre: string; este: number | null; anterior: number | null }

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

/** El margen como % de la venta de un mes (null si no hubo venta). */
export function margenPct(m: { venta: number; margen: number }): number | null {
  return m.venta > 0 ? Math.round((1000 * m.margen) / m.venta) / 10 : null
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
