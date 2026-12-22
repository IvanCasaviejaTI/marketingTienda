/**
 * El cronograma de los proyectos de la oficina (22/12/2026). Ivan: «tendríamos que armar un cronograma para ver cómo
 * van los proyectos, cuánto se demora, una línea de tiempo de progreso de cada proyecto que estamos realizando, todo
 * con seguimiento». Lo que trae el servidor (GET /escuadron/proyectos) y cómo se dibuja: la escala de días, dónde va
 * cada barra (en % del ancho), las marcas del eje, la etapa que nombra el resumen y el texto para el lector de
 * pantalla. Las fechas son días de Montevideo («2026-12-23»): se cuentan como días enteros, sin horas.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:escuadron`.
 */

export type EstadoDeEtapa = 'en_fila' | 'en_curso' | 'para_ivan' | 'publicada' | 'frenada' | 'en_pausa'
export type TipoDeAtraso = 'a_tiempo' | 'tarde' | 'atrasada' | 'esperando' | 'no_arranco' | 'sin_fecha' | 'en_pausa'

/** Lo justo de una etapa para dibujarla (la del servidor trae más). */
export type EtapaParaDibujar = {
  estado: EstadoDeEtapa | string
  inicio_estimado: string | null
  fin_estimado: string | null
  inicio_real: string | null
  fin_real: string | null
  atraso?: { tipo: TipoDeAtraso | string; dias: number } | null
}

export type Escala = { desde: number; hasta: number; dias: number }
export type Tramo = { izquierda: number; ancho: number }
/** `limite`: lo estimado es un solo día que no se puede volver franja (solo el fin, sin inicio): se dibuja como una marca. */
export type Barras = { estimado: Tramo | null; limite: 'fin' | 'inicio' | null; real: Tramo | null; atrasado: Tramo | null; sinFechas: boolean }
export type Marca = { dia: number; iso: string; izquierda: number; etiqueta: string }

const DIA_MS = 86_400_000
/** Lo mínimo que muestra el eje, en días; y desde cuántos las marcas van por semana. */
export const MINIMO_DE_DIAS = 14
export const POR_SEMANA_DESDE = 60

/** «2026-12-23» → el número de día (desde 1970, en UTC: es un día de calendario, sin hora). NaN si no es una fecha. */
export function aDia(iso: string | null | undefined): number {
  if (!iso) return NaN
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso)
  if (!m) return NaN
  return Math.round(Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) / DIA_MS)
}

/** El número de día → «2026-12-23». */
export function aIso(dia: number): string {
  return new Date(dia * DIA_MS).toISOString().slice(0, 10)
}

/** «2026-12-23» → «23/12». Vacío si no es una fecha. */
export function ddmm(iso: string | null | undefined): string {
  const d = aDia(iso)
  if (Number.isNaN(d)) return ''
  const f = new Date(d * DIA_MS)
  return `${String(f.getUTCDate()).padStart(2, '0')}/${String(f.getUTCMonth() + 1).padStart(2, '0')}`
}

const FECHAS = ['inicio_estimado', 'fin_estimado', 'inicio_real', 'fin_real'] as const

/**
 * Los días que muestra la línea de tiempo: desde el primer día con fecha menos uno hasta el último (o hoy, si es
 * después) más tres, con MINIMO_DE_DIAS como mínimo (se estira hacia adelante). Sin ninguna fecha, alrededor de hoy.
 */
export function escala(etapas: EtapaParaDibujar[], hoy: string): Escala {
  const dHoy = aDia(hoy)
  const dias = etapas.flatMap(e => FECHAS.map(f => aDia(e[f]))).filter(d => !Number.isNaN(d))
  const primero = dias.length ? Math.min(...dias, dHoy) : dHoy - 3
  const ultimo = Math.max(...dias, dHoy)
  const desde = primero - 1
  const hasta = Math.max(ultimo + 3, desde + MINIMO_DE_DIAS - 1)
  return { desde, hasta, dias: hasta - desde + 1 }
}

/** Dónde empieza un día, en % del ancho. */
export function posicion(dia: number, e: Escala): number {
  return ((dia - e.desde) / e.dias) * 100
}

/** Un tramo de días enteros (los dos incluidos), en % del ancho, recortado a la escala. null si queda afuera. */
export function tramo(desdeDia: number, hastaDia: number, e: Escala): Tramo | null {
  if (Number.isNaN(desdeDia) || Number.isNaN(hastaDia)) return null
  const a = Math.max(Math.min(desdeDia, hastaDia), e.desde)
  const b = Math.min(Math.max(desdeDia, hastaDia), e.hasta)
  if (b < a) return null
  const izquierda = posicion(a, e)
  return { izquierda, ancho: posicion(b + 1, e) - izquierda }
}

/** Cada cuántos días va una marca del eje: todos los días si entran, y por semana desde POR_SEMANA_DESDE. */
export function pasoDeMarcas(dias: number): number {
  if (dias > POR_SEMANA_DESDE) return 7
  if (dias > 32) return 4
  if (dias > 16) return 2
  return 1
}

/** Las marcas del eje (dd/mm), con su posición. Por semana, caen en lunes. */
export function marcas(e: Escala): Marca[] {
  const paso = pasoDeMarcas(e.dias)
  let primero = e.desde
  if (paso === 7) {
    // El 1/1/1970 fue jueves: el lunes siguiente es el día 4.
    while (((primero - 4) % 7 + 7) % 7 !== 0) primero++
  }
  const lista: Marca[] = []
  for (let d = primero; d <= e.hasta; d += paso) {
    const iso = aIso(d)
    lista.push({ dia: d, iso, izquierda: posicion(d, e), etiqueta: ddmm(iso) })
  }
  return lista
}

/** Si la etapa está abierta (su barra real llega hasta hoy). */
export function estaAbierta(estado: string): boolean {
  return estado === 'en_curso' || estado === 'para_ivan' || estado === 'frenada'
}

/**
 * Las barras de una etapa (estilo bullet): lo estimado, una franja con borde; lo real, una barra fina encima, del
 * color de su estado (una abierta llega hasta hoy); y el tramo atrasado, lo real después del fin estimado (o, si nunca
 * arrancó del todo, de ahí a hoy). Con solo el fin estimado, la franja va desde el inicio real; si tampoco hay inicio,
 * es una marca en ese día (`limite`), no una franja de un día que parece el comienzo. En fila y en pausa no tienen
 * barra real. Sin ninguna fecha, `sinFechas`.
 */
export function barras(etapa: EtapaParaDibujar, e: Escala, hoy: string): Barras {
  const dHoy = aDia(hoy)
  const ie = aDia(etapa.inicio_estimado)
  const fe = aDia(etapa.fin_estimado)
  const ir = aDia(etapa.inicio_real)
  const fr = aDia(etapa.fin_real)
  const conEstimado = !Number.isNaN(ie) || !Number.isNaN(fe)
  let estimado: Tramo | null = null
  let limite: Barras['limite'] = null
  if (!Number.isNaN(ie) && !Number.isNaN(fe)) estimado = tramo(ie, fe, e)
  else if (!Number.isNaN(fe) && !Number.isNaN(ir) && ir <= fe) estimado = tramo(ir, fe, e)
  else if (!Number.isNaN(fe)) { estimado = tramo(fe, fe, e); limite = 'fin' }
  else if (!Number.isNaN(ie)) { estimado = tramo(ie, ie, e); limite = 'inicio' }
  let real: Tramo | null = null
  let finReal = NaN
  let inicioReal = NaN
  if (etapa.estado === 'publicada') {
    finReal = Number.isNaN(fr) ? (Number.isNaN(ir) ? NaN : ir) : fr
    inicioReal = Number.isNaN(ir) ? finReal : ir
  } else if (estaAbierta(etapa.estado) && !Number.isNaN(ir)) {
    inicioReal = ir
    finReal = Math.max(dHoy, ir)
  }
  if (!Number.isNaN(inicioReal) && !Number.isNaN(finReal)) real = tramo(inicioReal, finReal, e)
  let atrasado: Tramo | null = null
  if (!Number.isNaN(fe)) {
    if (!Number.isNaN(finReal) && finReal > fe) {
      atrasado = tramo(Math.max(fe + 1, inicioReal), finReal, e)
    } else if (Number.isNaN(finReal) && estaAbierta(etapa.estado) && dHoy > fe) {
      atrasado = tramo(fe + 1, dHoy, e)
    }
  }
  const sinFechas = !conEstimado && FECHAS.every(f => !etapa[f])
  return { estimado, limite: estimado ? limite : null, real, atrasado, sinFechas }
}

/** Lo que hay que mirar de un proyecto, en el orden en que importa (para el resumen de arriba y su encabezado). */
export type Alerta =
  | { tipo: 'atrasadas'; n: number; dias: number }
  | { tipo: 'esperan_a_ivan'; n: number }
  | { tipo: 'desfasadas'; n: number }
  | { tipo: 'sin_estimar'; n: number }

export function alertasDe(p: { atrasadas?: number; atraso_max?: number; esperan_a_ivan?: number; desfasadas?: number; sin_estimar?: number }): Alerta[] {
  const lista: Alerta[] = []
  if (p.atrasadas) lista.push({ tipo: 'atrasadas', n: p.atrasadas, dias: p.atraso_max ?? 0 })
  if (p.esperan_a_ivan) lista.push({ tipo: 'esperan_a_ivan', n: p.esperan_a_ivan })
  if (p.desfasadas) lista.push({ tipo: 'desfasadas', n: p.desfasadas })
  if (p.sin_estimar) lista.push({ tipo: 'sin_estimar', n: p.sin_estimar })
  return lista
}

/** Lo justo de un proyecto para el resumen. */
export type ProyectoParaResumir = {
  etapas: (EtapaParaDibujar & { nombre_corto?: string | null; titulo: string; cuenta?: boolean })[]
}

/** La etapa que nombra el resumen: la primera en curso, la que espera a Ivan, la frenada o la que sigue en fila. */
export function etapaNombrada<T extends ProyectoParaResumir>(p: T): T['etapas'][number] | null {
  for (const estado of ['en_curso', 'para_ivan', 'frenada', 'en_fila']) {
    const e = p.etapas.find(x => x.estado === estado)
    if (e) return e
  }
  return null
}

/** El nombre corto de una etapa («Etapa 4») o, si no tiene, su título. */
export function nombreDeEtapa(e: { nombre_corto?: string | null; titulo: string }): string {
  return (e.nombre_corto ?? '').trim() || e.titulo
}

/** El título del proyecto hasta los dos puntos («Clientes VIP: el pedido de…» → «Clientes VIP»), para lo corto. */
export function tituloCorto(titulo: string): string {
  return (titulo.split(': ')[0] ?? '').trim() || titulo
}

/** Si el atraso se marca (rojo, rayado, ícono y «+N d»). */
export function estaAtrasada(atraso: EtapaParaDibujar['atraso']): boolean {
  return !!atraso && (atraso.tipo === 'atrasada' || atraso.tipo === 'esperando' || atraso.tipo === 'tarde' || atraso.tipo === 'no_arranco') && atraso.dias > 0
}

/** Lo que el historial guarda como clave o fecha ISO, en palabras simples para la pantalla (sin i18n: el estado lo traduce
 * quien llama). Las fechas, dd/mm; las tarjetas, «#13, #19»; lo vacío, «—». */
export function valorDelHistorial(campo: string, valor: string | null | undefined): { tipo: 'estado' | 'texto'; texto: string } {
  if (valor === null || valor === undefined || valor === '') return { tipo: 'texto', texto: '—' }
  if (campo === 'estado') return { tipo: 'estado', texto: valor }
  if (/^\d{4}-\d{2}-\d{2}$/.test(valor)) return { tipo: 'texto', texto: ddmm(valor) }
  if (campo === 'tarjetas' && /^[\d,]+$/.test(valor)) return { tipo: 'texto', texto: valor.split(',').map(n => `#${n}`).join(', ') }
  if (campo === 'porcentaje') return { tipo: 'texto', texto: `${valor}%` }
  const pr = /\/pull\/(\d+)$/.exec(valor)
  if (campo === 'pr' && pr) return { tipo: 'texto', texto: `PR #${pr[1]}` }
  if (campo === 'detalle' && valor.length > 80) return { tipo: 'texto', texto: `${valor.slice(0, 79).trimEnd()}…` }
  return { tipo: 'texto', texto: valor }
}

/** Los permisos que están en todos los mundos (como app/core/mundos.py): con solo esos, no es del equipo de Tienda. */
const DE_TODOS_LOS_MUNDOS = ['ai.don_tino', 'escuadron.oficina', 'escuadron.pedir']

/**
 * Si ve el botón «Proyectos»: como el servidor (escuadron_proyectos.puede_ver), quien entra a la oficina y es del
 * equipo de Tienda (no una agencia ni un local de Redexpres), un admin o el superadmin. El servidor igual lo cuida.
 */
export function puedeVerLosProyectos(u: { is_superuser?: boolean; es_externo?: boolean; permissions?: string[] } | null | undefined): boolean {
  if (!u || u.es_externo) return false
  if (u.is_superuser) return true
  const p = u.permissions ?? []
  if (p.includes('platform.admin')) return true
  return p.includes('escuadron.oficina') && p.some(x => !x.startsWith('redexpres.') && !DE_TODOS_LOS_MUNDOS.includes(x))
}
