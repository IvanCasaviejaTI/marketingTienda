// Clientes VIP, etapa 4: las acciones de Fidelidad con su grupo de control (Carolina Andreani y Emilia Perdomo,
// 22/12/2026: «Registrar cada acción con su grupo de control y que la plataforma mida el resultado al mes siguiente»).
// Lo puro de la pantalla: los tipos de lo que manda el servidor (/clientes-vip/acciones), el estado y el veredicto en
// el idioma de la pantalla, las ventanas de la medición, lo que se valida antes de registrar y el escenario «con
// acción» de la predicción. La cuenta la hace el servidor (backend/app/services/clientes_vip_efecto.py): acá solo se
// muestra. Ninguna respuesta trae ids de cliente.
import { mesEn, type Traducir } from './filtro'
import { numero, plata } from './tipos'

export const CANALES_DE_ACCION = ['mail', 'sms', 'llamada', 'cupon', 'otro'] as const
export type CanalDeAccion = (typeof CANALES_DE_ACCION)[number]
export const TIPOS_DE_GRUPO = ['riesgo', 'frecuencia', 'dejaron', 'descubrieron', 'segmento'] as const
export type TipoDeGrupo = (typeof TIPOS_DE_GRUPO)[number]
/** Lo mismo que el servidor: una acción dura hasta 92 días; el rango es del 95%. */
export const MAX_DIAS = 92
export const Z95 = 1.96
export const MINIMO_POR_LADO = 30

export type Veredicto = 'rindio' | 'menos' | 'sin_efecto' | 'muy_chico'

/** Los que recibieron (r) contra el control (c): promedios por cliente por mes, la diferencia ajustada y su rango. */
export type Comparacion = {
  r: number | null; c: number | null; antes_r?: number | null; antes_c?: number | null
  diferencia: number | null; ee: number | null; desde: number | null; hasta: number | null
  minimo: number | null; minimo_pct: number | null; chico: boolean; muy_chico: boolean
  ajuste?: boolean; dispar?: boolean; theta?: number; veredicto: Veredicto
  total?: { total: number; desde: number; hasta: number } | null
}

/** Una diferencia de proporciones, en puntos (0 a 100). */
export type Proporcion = {
  r: number | null; c: number | null; diferencia: number | null; ee: number | null
  desde: number | null; hasta: number | null; minimo: number | null; muy_chico: boolean
}

export type RiesgoDeAccion =
  | (Proporcion & { falta: false; mes: string; antes: { mes: string; r: number; c: number } | null })
  | { falta: true; mes: string; texto: string }

export type ResultadoDeAccion = {
  v: number; mes: string; k: number; despues: string[]; antes: string[]; antes_cargados: string[]
  recibieron: number; control: number
  venta: Comparacion; frecuencia: Comparacion; siguieron: Proporcion; riesgo: RiesgoDeAccion
  avisos: string[]; texto: string; medida: string | null; medida_antes?: string | null
}

export type EsperaDeAccion = { mes: string; termino: boolean; faltan: string[]; lista: boolean; texto: string }

export type Accion = {
  id: number; nombre: string; que: string; canal: CanalDeAccion; desde: string; hasta: string
  grupo: { clave: string; tipo: TipoDeGrupo; nombre: string; filtro: string; mes: string | null }
  recibieron: number; control: number; huella_lista: string
  creada_por: string | null; creada: string | null; editada: string | null
  estado: 'esperando' | 'medida' | 'anulada'
  espera: EsperaDeAccion | null
  anulada: { cuando: string | null; motivo: string | null } | null
  resultado: ResultadoDeAccion | null
  puede_editar: boolean; puede_anular: boolean; superpuesta: number[]
}

/** Lo que rindieron varias acciones juntas (DerSimonian-Laird), en pesos por cliente por mes. */
export type Combinado = {
  efecto: number; ee: number; desde: number; hasta: number; acciones: number; tau2: number; distintas: boolean
}

export type Rendimiento = { todas: Combinado | null; por_tipo: Partial<Record<TipoDeGrupo, Combinado>>; medidas: number }

export type AccionesVip = {
  preparando: boolean; acciones: Accion[]; rendimiento: Rendimiento; regla: string; hay_para_medir: boolean
  ultimo_mes?: string | null
}

export type PreviaDeAccion = {
  grupo: { clave: string; nombre: string; tipo: TipoDeGrupo; filtro: string; mes: string | null }
  recibirian: number; control: number; meses: string[]
  venta: { r: number | null; c: number | null; minimo: number | null; minimo_pct: number | null; chico: boolean; muy_chico: boolean } | null
  para_5: number | null; aviso: string | null; cambio: { cuando: string | null; clientes: number | null } | null
  huella: string | null
}

/** Lo que se registra: qué se hizo y el grupo (con los mismos parámetros que «Bajar lista»). */
export type AccionNueva = {
  nombre: string; que: string; canal: CanalDeAccion; desde: string; hasta: string
  clave: string; mes: string | null; filtro: Record<string, string>
}

/** Una acción en la ficha de un cliente: de qué lado estuvo. */
export type AccionDelCliente = {
  id: number; nombre: string; canal: CanalDeAccion; desde: string; hasta: string; control: boolean
  estado: 'esperando' | 'medida'
}

// ---------------------------------------------------------------------------
// Las fechas y las ventanas (las mismas reglas que el servidor)
// ---------------------------------------------------------------------------

const DIA = 86_400_000

function fecha(iso: string): number {
  const [a, m, d] = iso.split('-').map(Number)
  return Date.UTC(a, m - 1, d)
}

function sumarMeses(mes: string, n: number): string {
  const [a, m] = mes.split('-').map(Number)
  const t = a * 12 + (m - 1) + n
  return `${Math.floor(t / 12)}-${String((t % 12) + 1).padStart(2, '0')}`
}

/** Los días entre dos fechas AAAA-MM-DD. */
export function diasEntre(desde: string, hasta: string): number {
  return Math.round((fecha(hasta) - fecha(desde)) / DIA)
}

/** D (después: del mes de inicio al mes siguiente al fin), A (antes: los k meses antes del inicio) y el mes que
 *  cierra la medición. null si las fechas no van. */
export function ventanasDeAccion(desde: string, hasta: string): { despues: string[]; antes: string[]; cierre: string } | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(desde) || !/^\d{4}-\d{2}-\d{2}$/.test(hasta)) return null
  const d = diasEntre(desde, hasta)
  if (!Number.isFinite(d) || d < 0 || d > MAX_DIAS) return null
  const inicio = desde.slice(0, 7)
  const cierre = sumarMeses(hasta.slice(0, 7), 1)
  const [a1, m1] = inicio.split('-').map(Number)
  const [a2, m2] = cierre.split('-').map(Number)
  const k = (a2 - a1) * 12 + (m2 - m1) + 1
  return {
    despues: Array.from({ length: k }, (_x, i) => sumarMeses(inicio, i)),
    antes: Array.from({ length: k }, (_x, i) => sumarMeses(inicio, i - k)),
    cierre,
  }
}

export type FaltaEnLaAccion = 'nombre' | 'que' | 'canal' | 'fechas' | 'largo'

/** Lo que falta o no va antes de registrar (la clave del texto), o null. Lo mismo que valida el servidor. */
export function faltaEnLaAccion(a: { nombre: string; que: string; canal: string; desde: string; hasta: string }): FaltaEnLaAccion | null {
  if (a.nombre.trim().length < 3) return 'nombre'
  if (a.que.trim().length < 3) return 'que'
  if (!(CANALES_DE_ACCION as readonly string[]).includes(a.canal)) return 'canal'
  if (!/^\d{4}-\d{2}-\d{2}$/.test(a.desde) || !/^\d{4}-\d{2}-\d{2}$/.test(a.hasta) || diasEntre(a.desde, a.hasta) < 0) return 'fechas'
  if (diasEntre(a.desde, a.hasta) > MAX_DIAS) return 'largo'
  return null
}

/** El tipo de un grupo por su clave (riesgo, frecuencia, dejaron:…, descubrieron:…, segmento). */
export function tipoDeGrupo(clave: string): TipoDeGrupo {
  const base = clave.split(':')[0]
  return (TIPOS_DE_GRUPO as readonly string[]).includes(base) ? (base as TipoDeGrupo) : 'segmento'
}

// ---------------------------------------------------------------------------
// Los textos, en el idioma de la pantalla
// ---------------------------------------------------------------------------

/** «3/5/2027» de una fecha AAAA-MM-DD (o de un instante ISO). */
export function fechaCorta(iso: string | null | undefined): string {
  if (!iso) return '—'
  const [a, m, d] = iso.slice(0, 10).split('-').map(Number)
  return `${d}/${m}/${a}`
}

/** Una lista de meses en palabras: «marzo 2027 y abril 2027». */
export function mesesEnPalabras(t: Traducir, idioma: string | undefined, meses: string[]): string {
  const nombres = meses.map((m) => mesEn(m, idioma))
  if (nombres.length <= 1) return nombres.join('')
  return `${nombres.slice(0, -1).join(', ')} ${t('clientesVip.acciones.y')} ${nombres[nombres.length - 1]}`
}

/** El estado de una acción: «Esperando abril 2027», «Falta cargar marzo 2027», «Lista para medir…», «Medida»,
 *  «Anulada». */
export function estadoEn(t: Traducir, idioma: string | undefined, a: Pick<Accion, 'estado' | 'espera'>): string {
  if (a.estado === 'anulada') return t('clientesVip.acciones.estado.anulada')
  if (a.estado === 'medida') return t('clientesVip.acciones.estado.medida')
  const e = a.espera
  if (!e) return t('clientesVip.acciones.estado.esperando', { mes: '—' })
  if (e.lista) return t('clientesVip.acciones.estado.lista')
  if (!e.termino) return t('clientesVip.acciones.estado.esperando', { mes: mesEn(e.mes, idioma) })
  return t('clientesVip.acciones.estado.faltan', { meses: mesesEnPalabras(t, idioma, e.faltan) })
}

/** La frase del resultado de la venta, como la arma el servidor (en castellano da lo mismo que `texto`). */
export function veredictoEn(t: Traducir, v: Comparacion): string {
  if (v.veredicto === 'rindio' && v.diferencia !== null) {
    return t('clientesVip.acciones.veredicto.rindio', { dif: plata(v.diferencia), desde: plata(v.desde), hasta: plata(v.hasta) })
  }
  if (v.veredicto === 'menos' && v.diferencia !== null && v.desde !== null && v.hasta !== null) {
    return t('clientesVip.acciones.veredicto.menos', { dif: plata(-v.diferencia), desde: plata(-v.hasta), hasta: plata(-v.desde) })
  }
  if (v.veredicto === 'sin_efecto') {
    return v.minimo_pct !== null
      ? t('clientesVip.acciones.veredicto.sinEfecto', { minimo: plata(v.minimo), pct: numero(v.minimo_pct, 0) })
      : t('clientesVip.acciones.veredicto.sinEfectoSinPct', { minimo: plata(v.minimo) })
  }
  return t('clientesVip.acciones.veredicto.muyChico')
}

/** «entre $ A y $ B» de un rango, con el formato que se pase; «—» sin rango. */
export function rangoEn(t: Traducir, desde: number | null, hasta: number | null, formato: (x: number) => string): string {
  if (desde === null || hasta === null) return '—'
  return t('clientesVip.acciones.rango', { desde: formato(desde), hasta: formato(hasta) })
}

/** Los avisos de un resultado, en el idioma de la pantalla (el de grupo chico, primero). */
export function avisosDelResultado(t: Traducir, idioma: string | undefined, a: Pick<Accion, 'resultado' | 'superpuesta'>): string[] {
  const r = a.resultado
  if (!r) return []
  const salida: string[] = []
  if (r.venta.chico && !r.venta.muy_chico && r.venta.minimo_pct !== null) {
    salida.push(t('clientesVip.acciones.aviso.chico', { pct: numero(r.venta.minimo_pct, 0) }))
  }
  for (const x of r.avisos) {
    if (x === 'recargado') salida.push(t('clientesVip.acciones.aviso.recargado', { fecha: fechaCorta(r.medida_antes) }))
    else if (x === 'sin_antes' || x === 'antes_en_parte' || x === 'dispar') salida.push(t(`clientesVip.acciones.aviso.${x}`))
  }
  if (a.superpuesta.length) salida.push(t('clientesVip.acciones.aviso.superpuesta'))
  if (r.riesgo.falta) salida.push(t('clientesVip.acciones.aviso.riesgoFalta', { mes: mesEn(r.riesgo.mes, idioma) }))
  return salida
}

/** El aviso de la previa (lo que advirtió Valentina: con un control chico, solo se ve un efecto grande), o null. */
export function avisoDeLaPrevia(t: Traducir, p: PreviaDeAccion): string | null {
  const v = p.venta
  if (!v) return null
  if (v.muy_chico) return t('clientesVip.acciones.registrar.muyChico', { c: numero(p.control), r: numero(p.recibirian) })
  if (!v.chico || v.minimo_pct === null) return null
  return p.para_5
    ? t('clientesVip.acciones.registrar.chico', { c: numero(p.control), pct: numero(v.minimo_pct, 0), n: numero(p.para_5) })
    : t('clientesVip.acciones.registrar.chicoSinN', { c: numero(p.control), pct: numero(v.minimo_pct, 0) })
}

// ---------------------------------------------------------------------------
// El escenario «con acción» de la predicción
// ---------------------------------------------------------------------------

export type Escenario =
  | { estado: 'sin_medidas' }
  | { estado: 'sin_tipo'; medidas: number }
  | {
      estado: 'listo'; total: number; desde: number; hasta: number; acciones: number
      porTipo: { tipo: TipoDeGrupo; clientes: number; efecto: number; total: number }[]
    }

/** Lo que sumaría en un mes mandarle a cada grupo de hoy (entero, sin control) una acción como las que ya se midieron
 *  de su tipo: efecto × clientes, sumado. Es un techo (un cliente puede estar en más de un grupo). El rango junta las
 *  varianzas de cada tipo (los grupos del mismo tipo usan la misma estimación: se suman sus clientes). Pura. */
export function escenarioConAccion(grupos: { clave: string; clientes: number | null }[], rend: Rendimiento | null | undefined): Escenario {
  if (!rend || !rend.medidas) return { estado: 'sin_medidas' }
  const clientes = new Map<TipoDeGrupo, number>()
  for (const g of grupos) {
    if (!g.clientes || g.clientes <= 0) continue
    const tipo = tipoDeGrupo(g.clave)
    if (!rend.por_tipo[tipo]) continue
    clientes.set(tipo, (clientes.get(tipo) ?? 0) + g.clientes)
  }
  if (!clientes.size) return { estado: 'sin_tipo', medidas: rend.medidas }
  let total = 0
  let varianza = 0
  let acciones = 0
  const porTipo = [...clientes.entries()].map(([tipo, n]) => {
    const c = rend.por_tipo[tipo] as Combinado
    total += c.efecto * n
    varianza += (c.ee * n) ** 2
    acciones += c.acciones
    return { tipo, clientes: n, efecto: c.efecto, total: c.efecto * n }
  })
  const ee = Math.sqrt(varianza)
  return { estado: 'listo', total, desde: total - Z95 * ee, hasta: total + Z95 * ee, acciones, porTipo }
}

/** El escenario en una frase, en el idioma de la pantalla. */
export function escenarioEn(t: Traducir, e: Escenario): string {
  if (e.estado === 'sin_medidas') return t('clientesVip.acciones.escenario.sinMedidas')
  if (e.estado === 'sin_tipo') {
    return t(e.medidas === 1 ? 'clientesVip.acciones.escenario.sinTipoUna' : 'clientesVip.acciones.escenario.sinTipo', { n: numero(e.medidas) })
  }
  return t(e.acciones === 1 ? 'clientesVip.acciones.escenario.textoUna' : 'clientesVip.acciones.escenario.texto', {
    total: plata(e.total), desde: plata(e.desde), hasta: plata(e.hasta), n: numero(e.acciones),
  })
}

/** Lo que rindieron todas juntas, en una frase (o null si no hay ninguna medida con rango). */
export function rendimientoEn(t: Traducir, r: Rendimiento | null | undefined): string | null {
  const x = r?.todas
  if (!x) return null
  const valores = { n: numero(x.acciones), efecto: plata(x.efecto), desde: plata(x.desde), hasta: plata(x.hasta) }
  return t(x.acciones === 1 ? 'clientesVip.acciones.rendimientoUna' : 'clientesVip.acciones.rendimiento', valores)
}
