// Clientes VIP, etapa 4: las acciones de Fidelidad con su grupo de control (Carolina Andreani y Emilia Perdomo,
// 22/12/2026: «Registrar cada acción con su grupo de control y que la plataforma mida el resultado al mes siguiente»).
// Lo puro de la pantalla: los tipos de lo que manda el servidor (/clientes-vip/acciones), el estado y el veredicto en
// el idioma de la pantalla, las ventanas de la medición, lo que se valida antes de registrar y el escenario «con
// acción» de la predicción. La cuenta la hace el servidor (backend/app/services/clientes_vip_efecto.py): acá solo se
// muestra. Ninguna respuesta trae ids de cliente.
import { mesEn, textoDelGrupo, type Traducir } from './filtro'
import { numero, plata } from './tipos'

export const CANALES_DE_ACCION = ['mail', 'sms', 'llamada', 'cupon', 'otro'] as const
export type CanalDeAccion = (typeof CANALES_DE_ACCION)[number]
export const TIPOS_DE_GRUPO = ['riesgo', 'frecuencia', 'dejaron', 'descubrieron', 'segmento', 'alerta'] as const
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
  /** `sin_detalle`: el mes de cierre se cargó sin el detalle de productos (su perfil no se arma hasta recargarlo). */
  | { falta: true; mes: string; texto: string; sin_detalle?: boolean }

export type ResultadoDeAccion = {
  v: number; mes: string; k: number; despues: string[]; antes: string[]; antes_cargados: string[]
  recibieron: number; control: number
  venta: Comparacion; frecuencia: Comparacion; siguieron: Proporcion; riesgo: RiesgoDeAccion
  avisos: string[]; texto: string; medida: string | null; medida_antes?: string | null
}

/** Un mes de la medición cargado a medias: antes de que terminara («antes», el día de la carga) o con una carga que
 *  no terminó («cargando»). */
export type MesAMedias = { mes: string; motivo: 'antes' | 'cargando'; dia?: string }

export type EsperaDeAccion = {
  mes: string; termino: boolean; faltan: string[]; lista: boolean; texto: string; a_medias?: MesAMedias[]
}

export type Accion = {
  id: number; nombre: string; que: string; canal: CanalDeAccion; desde: string; hasta: string
  grupo: { clave: string; tipo: TipoDeGrupo; nombre: string; filtro: string; mes: string | null }
  recibieron: number; control: number; huella_lista: string
  creada_por: string | null; creada: string | null; editada: string | null
  estado: 'esperando' | 'medida' | 'anulada'
  espera: EsperaDeAccion | null
  anulada: { cuando: string | null; motivo: string | null } | null
  resultado: ResultadoDeAccion | null
  /** `puede_editar`: mientras espera; `puede_rehacer`: ya medida, se corrige registrándola de nuevo con la misma lista. */
  puede_editar: boolean; puede_rehacer?: boolean; puede_anular: boolean; superpuesta: number[]
}

/** Lo que rindieron varias acciones juntas (DerSimonian-Laird), en pesos por cliente por mes. */
export type Combinado = {
  efecto: number; ee: number; desde: number; hasta: number; acciones: number; tau2: number; distintas: boolean
}

/** `medidas`: las que entran (con rango; las que se midieron juntas, una vez). `por_segmento`: lo de los segmentos del
 *  filtro, por la clave de cada filtro. `sin_rango`: las medidas muy chicas para medir. `juntas`: las que se midieron
 *  junto con otra y no cuentan aparte. */
export type Rendimiento = {
  todas: Combinado | null; por_tipo: Partial<Record<TipoDeGrupo, Combinado>>; medidas: number
  por_segmento?: Record<string, Combinado>; sin_rango?: number; sin_rango_por_tipo?: Partial<Record<TipoDeGrupo, number>>
  juntas?: number
}

export type AccionesVip = {
  preparando: boolean; acciones: Accion[]; rendimiento: Rendimiento; regla: string; hay_para_medir: boolean
  ultimo_mes?: string | null
}

export type PreviaDeAccion = {
  grupo: { clave: string; nombre: string; tipo: TipoDeGrupo; filtro: string; mes: string | null }
  recibirian: number; control: number; meses: string[]
  venta: { r: number | null; c: number | null; minimo: number | null; minimo_pct: number | null; chico: boolean; muy_chico: boolean } | null
  para_5: number | null; aviso: string | null
  /** La lista o el sorteo cambiaron desde la última vez que esta persona bajó la lista (del grupo o de una acción). */
  cambio: { cuando: string | null; clientes: number | null; accion?: string | null; sorteo?: boolean } | null
  huella: string | null
  /** No se puede registrar: la lista es de después del inicio o un lado queda con menos de 30. */
  bloqueo?: { motivo: 'lista_posterior' | 'muy_chico'; mes?: string; de?: string; texto: string } | null
  desparejos?: boolean
  /** El sorteo que le toca (1 si el grupo no tuvo otra acción) y las acciones vigentes a este grupo. */
  sorteo?: number
  anteriores?: { nombre: string; desde: string; hasta: string }[]
  /** Las acciones a este grupo que se miden con algún mes en común (por si es la misma registrada dos veces). */
  otras?: { nombre: string; desde: string; hasta: string }[]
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

const MENOS = '\u2212'
const DURO = '\u00a0'

/** «3/5/2027» de una fecha AAAA-MM-DD; de un instante (registrada, anulada, medida, la última descarga: llegan en UTC),
 *  el día en hora de Montevideo (una anulada a las 22 del 22/12 es del 22, no del 23). */
export function fechaCorta(iso: string | null | undefined): string {
  if (!iso) return '—'
  if (iso.length > 10) {
    const t = Date.parse(iso)
    if (Number.isFinite(t)) {
      const partes = new Intl.DateTimeFormat('en-US', { timeZone: 'America/Montevideo', year: 'numeric', month: 'numeric', day: 'numeric' })
        .formatToParts(new Date(t))
      const de = (tipo: string) => partes.find((p) => p.type === tipo)?.value ?? ''
      return `${de('day')}/${de('month')}/${de('year')}`
    }
  }
  const [a, m, d] = iso.slice(0, 10).split('-').map(Number)
  return `${d}/${m}/${a}`
}

/** Pesos como el resto de la pantalla: «$ 1.565», «−$ 1.565», «−$ 1,4 M». El «$» y el número no se separan (espacio
 *  duro) y el negativo lleva el signo menos, adelante. Pura. */
export function pesos(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—'
  const s = plata(Math.abs(n)).replace(/ /g, DURO)
  return Math.round(n) < 0 ? `${MENOS}${s}` : s
}

/** Una diferencia en pesos, con su signo: «+$ 998», «−$ 1.565», «$ 0». Pura. */
export function pesosConSigno(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—'
  return Math.round(n) > 0 ? `+${pesos(n)}` : pesos(n)
}

/** Un número con `d` decimales y el signo menos de verdad (sin «−0,0»); con `signo`, también el «+». Pura. */
export function conSigno(x: number, d: number, signo = false): string {
  const r = Number(x.toFixed(d))
  if (r === 0) return numero(0, d)
  return `${r > 0 ? (signo ? '+' : '') : MENOS}${numero(Math.abs(r), d)}`
}

/** Los decimales para mostrar una estimación con su rango (días, puntos): 1, o 2 si con 1 la estimación queda pegada a
 *  un borde del rango («+0,5, entre 0,4 y 0,5»). Pura. */
export function decimalesDelRango(dif: number | null, desde: number | null, hasta: number | null): number {
  if (dif === null || desde === null || hasta === null) return 1
  const r = (x: number) => Number(x.toFixed(1))
  return r(dif) === r(desde) || r(dif) === r(hasta) ? 2 : 1
}

/** Una lista de meses en palabras: «marzo 2027 y abril 2027». */
export function mesesEnPalabras(t: Traducir, idioma: string | undefined, meses: string[]): string {
  const nombres = meses.map((m) => mesEn(m, idioma))
  if (nombres.length <= 1) return nombres.join('')
  return `${nombres.slice(0, -1).join(', ')} ${t('clientesVip.acciones.y')} ${nombres[nombres.length - 1]}`
}

/** El estado de una acción: «Esperando abril 2027», «Falta cargar marzo 2027», «Falta marzo 2027 entero», «Lista para
 *  medir…», «Medida», «Anulada». */
export function estadoEn(t: Traducir, idioma: string | undefined, a: Pick<Accion, 'estado' | 'espera'>): string {
  if (a.estado === 'anulada') return t('clientesVip.acciones.estado.anulada')
  if (a.estado === 'medida') return t('clientesVip.acciones.estado.medida')
  const e = a.espera
  if (!e) return t('clientesVip.acciones.estado.esperando', { mes: '—' })
  if (e.lista) return t('clientesVip.acciones.estado.lista')
  if (!e.termino) return t('clientesVip.acciones.estado.esperando', { mes: mesEn(e.mes, idioma) })
  if (!e.faltan.length && e.a_medias?.length) {
    return t('clientesVip.acciones.estado.aMedias', { meses: mesesEnPalabras(t, idioma, e.a_medias.map((x) => x.mes)) })
  }
  return t('clientesVip.acciones.estado.faltan', { meses: mesesEnPalabras(t, idioma, e.faltan) })
}

/** Por qué espera una con un mes cargado a medias, en el idioma de la pantalla (una frase por mes). */
export function aMediasEn(t: Traducir, idioma: string | undefined, e: EsperaDeAccion | null): string[] {
  if (!e || !e.termino || e.faltan.length) return []
  return (e.a_medias ?? []).map((x) => x.motivo === 'antes' && x.dia
    ? t('clientesVip.acciones.espera.antes', { mes: mesEn(x.mes, idioma), dia: fechaCorta(x.dia) })
    : t('clientesVip.acciones.espera.cargando', { mes: mesEn(x.mes, idioma) }))
}

/** La frase del resultado de la venta, como la arma el servidor (en castellano da lo mismo que `texto`). */
export function veredictoEn(t: Traducir, v: Comparacion): string {
  if (v.veredicto === 'rindio' && v.diferencia !== null) {
    return t('clientesVip.acciones.veredicto.rindio', { dif: pesos(v.diferencia), desde: pesos(v.desde), hasta: pesos(v.hasta) })
  }
  if (v.veredicto === 'menos' && v.diferencia !== null && v.desde !== null && v.hasta !== null) {
    return t('clientesVip.acciones.veredicto.menos', { dif: pesos(-v.diferencia), desde: pesos(-v.hasta), hasta: pesos(-v.desde) })
  }
  if (v.veredicto === 'sin_efecto') {
    return v.minimo_pct !== null
      ? t('clientesVip.acciones.veredicto.sinEfecto', { minimo: pesos(v.minimo), pct: numero(v.minimo_pct, 0) })
      : t('clientesVip.acciones.veredicto.sinEfectoSinPct', { minimo: pesos(v.minimo) })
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
  if (r.venta.chico && !r.venta.muy_chico) {
    salida.push(r.venta.minimo_pct !== null
      ? t('clientesVip.acciones.aviso.chico', { pct: numero(r.venta.minimo_pct, 0), c: numero(r.control) })
      : t('clientesVip.acciones.aviso.chicoSinPct', { c: numero(r.control) }))
  }
  for (const x of r.avisos) {
    if (x === 'recargado') salida.push(t('clientesVip.acciones.aviso.recargado', { fecha: fechaCorta(r.medida_antes) }))
    else if (x === 'desparejos') salida.push(t('clientesVip.acciones.aviso.desparejos', { r: numero(r.recibieron), c: numero(r.control) }))
    else if (x === 'sin_antes' || x === 'antes_en_parte' || x === 'dispar') salida.push(t(`clientesVip.acciones.aviso.${x}`))
  }
  if (a.superpuesta.length) salida.push(t('clientesVip.acciones.aviso.superpuesta'))
  if (r.riesgo.falta) {
    salida.push(t(r.riesgo.sin_detalle ? 'clientesVip.acciones.aviso.riesgoSinDetalle' : 'clientesVip.acciones.aviso.riesgoFalta',
      { mes: mesEn(r.riesgo.mes, idioma) }))
  }
  return salida
}

/** El aviso de la previa (lo que advirtió Valentina: con un control chico, solo se ve un efecto grande), o null. Si no
 *  se puede registrar porque un lado queda muy chico, lo dice `bloqueoDeLaPrevia`. */
export function avisoDeLaPrevia(t: Traducir, p: PreviaDeAccion): string | null {
  const v = p.venta
  if (!v || p.bloqueo) return null
  if (v.muy_chico) return t('clientesVip.acciones.registrar.muyChico', { c: numero(p.control), r: numero(p.recibirian) })
  if (!v.chico || v.minimo_pct === null) return null
  return p.para_5
    ? t('clientesVip.acciones.registrar.chico', { c: numero(p.control), pct: numero(v.minimo_pct, 0), n: numero(p.para_5) })
    : t('clientesVip.acciones.registrar.chicoSinN', { c: numero(p.control), pct: numero(v.minimo_pct, 0) })
}

/** Por qué no se puede registrar (la lista es de después del inicio o un lado queda con menos de 30), o null. */
export function bloqueoDeLaPrevia(t: Traducir, idioma: string | undefined, p: PreviaDeAccion | null | undefined): string | null {
  const b = p?.bloqueo
  if (!b || !p) return null
  if (b.motivo === 'muy_chico') return t('clientesVip.acciones.registrar.muyChico', { c: numero(p.control), r: numero(p.recibirian) })
  const mes = b.mes ? mesEn(b.mes, idioma) : '—'
  return t(b.de === 'analisis' ? 'clientesVip.acciones.registrar.posteriorAnalisis' : 'clientesVip.acciones.registrar.posteriorDatos', { mes })
}

/** Lo demás que avisa la previa: los lados desparejos, otra acción a este grupo con los mismos meses (por si es la
 *  misma), el sorteo nuevo de una acción que no es la primera al grupo y si la lista o el sorteo cambiaron desde que
 *  esta persona la bajó. */
export function avisosDeLaPrevia(t: Traducir, p: PreviaDeAccion): { texto: string; fuerte: boolean }[] {
  const salida: { texto: string; fuerte: boolean }[] = []
  const nombres = (xs: { nombre: string; desde: string; hasta: string }[]) => xs
    .map((x) => t('clientesVip.acciones.registrar.unaAccion', { nombre: x.nombre, desde: fechaCorta(x.desde), hasta: fechaCorta(x.hasta) }))
    .join('; ')
  if (p.desparejos) salida.push({ texto: t('clientesVip.acciones.registrar.desparejos', { r: numero(p.recibirian), c: numero(p.control) }), fuerte: true })
  if (p.otras?.length) salida.push({ texto: t('clientesVip.acciones.registrar.otras', { nombres: nombres(p.otras) }), fuerte: true })
  if ((p.sorteo ?? 1) > 1 && p.anteriores?.length) {
    salida.push({ texto: t('clientesVip.acciones.registrar.sorteoNuevo', { nombres: nombres(p.anteriores.slice(0, 1)) }), fuerte: false })
  }
  const c = p.cambio
  if (c) {
    const valores = { fecha: fechaCorta(c.cuando), n: numero(c.clientes), accion: c.accion ?? '' }
    salida.push({
      texto: c.sorteo ? t('clientesVip.acciones.registrar.cambioSorteo', valores)
        : c.accion ? t('clientesVip.acciones.registrar.cambioAccion', valores)
          : t('clientesVip.acciones.registrar.cambio', valores),
      fuerte: true,
    })
  }
  return salida
}

/** El nombre del grupo de un segmento del filtro, como lo guarda el servidor («Segmento Ciudad de la Costa · Electro y
 *  no alimentos»): con las sucursales del mes, que el filtro trae como clave («ciudad de la costa»). Pura. */
export function nombreDelSegmento(t: Traducir, info: { texto: string; parametros?: Record<string, string> } | null | undefined,
                                  sucursales: string[]): string {
  return `${t('clientesVip.acciones.segmento')} ${textoDelGrupo(t, info, sucursales)}`
}

// ---------------------------------------------------------------------------
// El escenario «con acción» de la predicción
// ---------------------------------------------------------------------------

export type Escenario =
  | { estado: 'sin_medidas' }
  | { estado: 'sin_tipo'; medidas: number }
  | { estado: 'sin_segmento' }
  | { estado: 'muy_chicas' }
  | { estado: 'sin_efecto'; tipos: TipoDeGrupo[] }
  | {
      estado: 'listo'; total: number; desde: number; hasta: number; acciones: number
      porTipo: { tipo: TipoDeGrupo; clientes: number; efecto: number; total: number }[]
      /** Los tipos medidos cuyo rango cruza el cero (o queda abajo): no suman. */
      fuera: TipoDeGrupo[]
    }

/** Lo que sumaría en un mes mandarle a cada grupo de hoy (entero, sin control) una acción como las que ya se midieron
 *  de su tipo: efecto × clientes, sumado, solo de los tipos cuyo rango queda todo arriba de 0 (los que rindieron): una
 *  que no mostró efecto no suma ni resta. Es un techo (un cliente puede estar en más de un grupo). El rango junta las
 *  varianzas de cada tipo. Un segmento del filtro (`filtro`: la clave del filtro) usa solo lo que rindieron las
 *  acciones a ese mismo segmento: lo de otro segmento no dice nada de este. Pura. */
export function escenarioConAccion(grupos: { clave: string; clientes: number | null; filtro?: string }[],
                                   rend: Rendimiento | null | undefined): Escenario {
  if (!rend || (!rend.medidas && !rend.sin_rango)) return { estado: 'sin_medidas' }
  const deUnSegmento = grupos.some((g) => tipoDeGrupo(g.clave) === 'segmento')
  const clientes = new Map<string, { tipo: TipoDeGrupo; n: number; c: Combinado }>()
  let muyChicas = 0
  for (const g of grupos) {
    if (!g.clientes || g.clientes <= 0) continue
    const tipo = tipoDeGrupo(g.clave)
    const c = tipo === 'segmento' ? rend.por_segmento?.[g.filtro ?? ''] : rend.por_tipo[tipo]
    if (!c) {
      if (tipo !== 'segmento') muyChicas += rend.sin_rango_por_tipo?.[tipo] ?? 0
      continue
    }
    const clave = tipo === 'segmento' ? `segmento:${g.filtro ?? ''}` : tipo
    const antes = clientes.get(clave)
    clientes.set(clave, { tipo, n: (antes?.n ?? 0) + g.clientes, c })
  }
  if (!clientes.size) {
    if (muyChicas) return { estado: 'muy_chicas' }
    if (deUnSegmento) return { estado: 'sin_segmento' }
    return { estado: 'sin_tipo', medidas: rend.medidas }
  }
  const suman = [...clientes.values()].filter((x) => x.c.desde > 0)
  const fuera = [...new Set([...clientes.values()].filter((x) => x.c.desde <= 0).map((x) => x.tipo))]
  if (!suman.length) return { estado: 'sin_efecto', tipos: fuera }
  let total = 0
  let varianza = 0
  let acciones = 0
  const porTipo = suman.map(({ tipo, n, c }) => {
    total += c.efecto * n
    varianza += (c.ee * n) ** 2
    acciones += c.acciones
    return { tipo, clientes: n, efecto: c.efecto, total: c.efecto * n }
  })
  const ee = Math.sqrt(varianza)
  return { estado: 'listo', total, desde: total - Z95 * ee, hasta: total + Z95 * ee, acciones, porTipo, fuera }
}

/** El escenario en una frase, en el idioma de la pantalla. */
export function escenarioEn(t: Traducir, e: Escenario): string {
  if (e.estado === 'sin_medidas') return t('clientesVip.acciones.escenario.sinMedidas')
  if (e.estado === 'sin_segmento') return t('clientesVip.acciones.escenario.sinSegmento')
  if (e.estado === 'muy_chicas') return t('clientesVip.acciones.escenario.muyChicas')
  if (e.estado === 'sin_efecto') return t('clientesVip.acciones.escenario.sinEfecto')
  if (e.estado === 'sin_tipo') {
    return t(e.medidas === 1 ? 'clientesVip.acciones.escenario.sinTipoUna' : 'clientesVip.acciones.escenario.sinTipo', { n: numero(e.medidas) })
  }
  return t(e.acciones === 1 ? 'clientesVip.acciones.escenario.textoUna' : 'clientesVip.acciones.escenario.texto', {
    total: pesos(e.total), desde: pesos(e.desde), hasta: pesos(e.hasta), n: numero(e.acciones),
  })
}

/** Lo que rindieron todas juntas, en una frase (o null si no hay ninguna medida con rango). */
export function rendimientoEn(t: Traducir, r: Rendimiento | null | undefined): string | null {
  const x = r?.todas
  if (!x) return null
  const valores = { n: numero(x.acciones), efecto: pesosConSigno(x.efecto), desde: pesos(x.desde), hasta: pesos(x.hasta) }
  return t(x.acciones === 1 ? 'clientesVip.acciones.rendimientoUna' : 'clientesVip.acciones.rendimiento', valores)
}
