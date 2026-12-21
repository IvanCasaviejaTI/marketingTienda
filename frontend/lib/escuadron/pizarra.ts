/**
 * La pizarra de la oficina, en palabras (Ivan, 20/12/2026: «la pizarra literal no se entiende porque no me das ni
 * la opción de aprobar o desaprobar los cambios»). Para cada cosa de la pizarra: qué sigue y a quién le toca hacer
 * algo, según cómo va (el circuito está en el skill pedidos-de-cambios). Y el renglón con que empieza el plan de lo
 * que construye Claude con Ivan (`lo_construye: Claude con Ivan`), que no se muestra como texto: va como etiqueta.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:escuadron`. Acá se decide qué frase va; las palabras las pone
 * la pantalla con t() (components/escuadron/PizarraDelEscuadron.tsx).
 *
 * Honesta (Ivan, 21/12/2026: «¿lo estás haciendo de verdad? ¿por qué no veo a los agentes laburando?»): lo que Ivan
 * decide lo hace solo el publicador cada 5 minutos (.github/workflows/publicar-decisiones.yml), y si tarda más de lo
 * normal la tarjeta lo dice; algo «en curso» que no se movió en días dice desde cuándo, no «se está haciendo ahora».
 */

import { fechaCorta } from './archivo'

/** Lo que decide Ivan de un pedido hecho (DecisionDeIvan, en lib/api). */
export type Decision = 'a_pruebas' | 'a_produccion' | 'no'

/** Lo que hace falta de una cosa de la pizarra para saber qué sigue (EnLaPizarra, de lib/api, lo cumple). */
export type ParaQueSigue = {
  estado: string
  es_pedido_de_cambio?: boolean
  plan?: string
  respuesta?: string
  puede_responder?: boolean
  llego_por_correo?: boolean
  puede_decidir?: boolean
  decision?: Decision | null
  decision_at?: string | null
  decision_pendiente?: boolean
  decision_nota?: string
  /** La última vez que cambió (el servidor lo pone solo en cada cambio). */
  actualizado?: string | null
}

/** Pasados estos días sin cambios, algo «en curso» o «aprobado» dice «Sin novedades desde…». */
export const DIAS_SIN_NOVEDADES = 2
/** El publicador pasa cada 5 minutos: pasados estos minutos con la decisión sin hacer, la tarjeta dice que tarda. */
export const MINUTOS_DE_DEMORA = 15

/** Cuál frase va. Las de los pedidos de cambio siguen el circuito; las «simple…», lo anotado a mano y el plan grande. */
export type ClaveDeQueSigue =
  | 'armaElPlan' | 'rehaceElPlan'
  | 'apruebaVos' | 'apruebaVosOMail' | 'apruebaQuienPidio' | 'apruebaQuienPidioOMail'
  | 'loConstruyeElEscuadron' | 'loEstaConstruyendo' | 'loConstruyeAparte'
  | 'decidiVos' | 'decideIvan' | 'decisionPendiente'
  | 'publicado' | 'descartado'
  | 'sinNovedades'
  | 'simpleAnotado' | 'simpleEnCurso' | 'simpleHecho' | 'simpleDescartado'

export type QueSigue = {
  clave: ClaveDeQueSigue
  /** Le toca a quien mira (aprobar el plan o decidir): la pantalla lo resalta. */
  teToca: boolean
  /** Ya terminó (hecho o descartado): la pantalla dice «Qué pasó» en vez de «Qué sigue». */
  termino: boolean
  /** Quién lo construye, si el plan lo dice (`lo_construye: Claude con Ivan`). */
  quien?: string
  /** Lo que decidió Ivan, mientras el publicador lo hace. */
  decision?: Decision
  /** La decisión lleva más de MINUTOS_DE_DEMORA sin hacerse: la tarjeta lo dice, no promete «en unos minutos». */
  demorada?: boolean
  /** Desde cuándo no hay novedades («15/12/2026», en la hora de Montevideo). */
  desde?: string
  /** Lo que contó el Escuadrón de la decisión de Ivan, ya hecha: va con la frase. */
  nota?: string
  /** La nota cuenta justo lo que dice la frase (publicado por «A producción», descartado por «No»): va sola. */
  soloLaNota?: boolean
}

/**
 * El renglón técnico del plan: `lo_construye: Claude con Ivan` (con comillas de código o negrita, también). Lo leen
 * las rutinas para no construir ese pedido (lo hace Ivan con Claude, por etapas).
 */
const LO_CONSTRUYE = /^[`*\s]*lo_construye[`*\s]*:[`*\s]*(.*?)[`*\s.]*$/i

/**
 * El plan sin el renglón `lo_construye: …` (si es el primero) y quién lo construye, para la etiqueta. Si el plan no
 * empieza con ese renglón, vuelve tal cual. Pura.
 */
export function separarLoConstruye(plan: string | null | undefined): { plan: string; loConstruye: string | null } {
  const texto = plan ?? ''
  const renglones = texto.split('\n')
  const primero = renglones.findIndex(r => r.trim() !== '')
  const marca = primero >= 0 ? LO_CONSTRUYE.exec(renglones[primero].trim()) : null
  if (!marca) return { plan: texto, loConstruye: null }
  return { plan: renglones.slice(primero + 1).join('\n').trim(), loConstruye: marca[1].trim() || null }
}

/**
 * Qué sigue con algo de la pizarra y a quién le toca. Un pedido de cambio va de «anotado» (el Escuadrón arma el
 * plan) a «plan_listo» (lo aprueba quien lo pidió, acá o por mail si llegó por mail), «aprobado» y «en_curso» (lo
 * construye el Escuadrón, o Claude con Ivan si el plan lo dice) y «para_ivan» (Ivan decide: A pruebas, A
 * producción o No), hasta «hecho» o «descartado». Lo demás (anotado a mano, el plan grande) dice simplemente cómo
 * va. Con la nota del Escuadrón de lo que pasó con la decisión de Ivan, si la hay. null si el estado no se
 * conoce. Pura.
 */
export function queSigue(c: ParaQueSigue, ahora: Date = new Date()): QueSigue | null {
  const q = sinLaNota(c, ahora)
  const nota = c.decision_pendiente ? '' : (c.decision_nota ?? '').trim()
  if (!q || !nota) return q
  // «Ya está publicado» y «Publicado: ya está en la plataforma» dicen lo mismo: si la nota es de la decisión que
  // lo llevó ahí, va ella sola. Si no (una nota de antes, de «A pruebas»), la frase y abajo la nota.
  const soloLaNota = (q.clave === 'publicado' && c.decision === 'a_produccion') || (q.clave === 'descartado' && c.decision === 'no')
  return { ...q, nota, soloLaNota }
}

function sinLaNota(c: ParaQueSigue, ahora: Date): QueSigue | null {
  const es = (clave: ClaveDeQueSigue, extra: Partial<QueSigue> = {}): QueSigue => ({ clave, teToca: false, termino: false, ...extra })
  // Ivan ya decidió y el publicador lo hace solo (cada 5 minutos); si tarda más de lo normal, se dice.
  if (c.decision_pendiente && c.decision) return es('decisionPendiente', { decision: c.decision, demorada: decisionDemorada(c, ahora) })
  // Listo para que decida Ivan: los botones los ve solo él (el servidor dice a quién, con puede_decidir).
  if (c.estado === 'para_ivan') return c.puede_decidir ? es('decidiVos', { teToca: true }) : es('decideIvan')
  // «En curso» (o aprobado) sin un cambio en días: desde cuándo, no «se está haciendo ahora».
  const desde = (c.estado === 'en_curso' || c.estado === 'aprobado') ? sinNovedadesDesde(c.actualizado, ahora) : null
  if (desde) return es('sinNovedades', { desde })
  if (!c.es_pedido_de_cambio) {
    switch (c.estado) {
      case 'anotado': return es('simpleAnotado')
      case 'en_curso': return es('simpleEnCurso')
      case 'hecho': return es('simpleHecho', { termino: true })
      case 'descartado': return es('simpleDescartado', { termino: true })
      default: return null
    }
  }
  const quien = separarLoConstruye(c.plan).loConstruye
  const aparte = quien ? es('loConstruyeAparte', { quien }) : null
  const porMail = !!c.llego_por_correo
  switch (c.estado) {
    case 'anotado': return aparte ?? es(c.respuesta?.trim() ? 'rehaceElPlan' : 'armaElPlan')
    case 'plan_listo':
      return c.puede_responder
        ? es(porMail ? 'apruebaVosOMail' : 'apruebaVos', { teToca: true })
        : es(porMail ? 'apruebaQuienPidioOMail' : 'apruebaQuienPidio')
    case 'aprobado': return aparte ?? es('loConstruyeElEscuadron')
    case 'en_curso': return aparte ?? es('loEstaConstruyendo')
    case 'hecho': return es('publicado', { termino: true })
    case 'descartado': return es('descartado', { termino: true })
    default: return null
  }
}

/**
 * Si algo lleva más de DIAS_SIN_NOVEDADES sin cambios, desde cuándo («15/12/2026», en la hora de Montevideo); si no
 * (o sin fecha), null. Pura.
 */
export function sinNovedadesDesde(actualizado: string | null | undefined, ahora: Date): string | null {
  const t = Date.parse(actualizado ?? '')
  if (Number.isNaN(t) || ahora.getTime() - t <= DIAS_SIN_NOVEDADES * 86_400_000) return null
  return fechaCorta(actualizado) || null
}

/** Si la decisión de Ivan lleva más de MINUTOS_DE_DEMORA sin hacerse (el publicador pasa cada 5). Pura. */
export function decisionDemorada(c: Pick<ParaQueSigue, 'decision' | 'decision_pendiente' | 'decision_at'>, ahora: Date): boolean {
  const t = Date.parse(c.decision_at ?? '')
  return !!c.decision && !!c.decision_pendiente && !Number.isNaN(t) && ahora.getTime() - t > MINUTOS_DE_DEMORA * 60_000
}

/**
 * Si la pizarra tiene que volver a leerse sola: mientras alguna decisión de Ivan esté sin hacer, cada 30 segundos, así
 * la tarjeta pasa sola a «hecho» (o vuelven los botones, con el porqué) apenas el publicador la marca. Pura.
 */
export function hayDecisionPendiente(cosas: ReadonlyArray<Pick<ParaQueSigue, 'decision' | 'decision_pendiente'>> | null | undefined): boolean {
  return (cosas ?? []).some(c => !!c.decision && !!c.decision_pendiente)
}

/**
 * El pedido del aviso (/escuadron?pedido=N) al que hay que llevar la pantalla: una sola vez, cuando la pizarra carga.
 * Mientras hay una decisión sin hacer la pizarra se vuelve a leer cada 30 segundos, y antes cada lectura volvía a
 * llevar la pantalla a esa tarjeta: Ivan decidía, seguía leyendo más abajo y lo subía de nuevo (la revisión del
 * 21/12/2026). null si no hay que mover nada. Pura.
 */
export function pedidoParaMostrar(pedido: number | null | undefined, cargada: boolean, yaMostrado: number | null): number | null {
  if (!pedido || !cargada || yaMostrado === pedido) return null
  return pedido
}

/** Qué muestra la caja «Tu decisión» de una tarjeta: confirmar lo que eligió, lo que ya decidió o los tres botones. */
export type CajaDeDecision = 'confirmar' | 'decidida' | 'botones'

/**
 * La caja «Tu decisión» (Ivan, 21/12/2026: «apreté a producción y no pasa nada, vuelven los botones a como
 * estaban»). Eligiendo, la confirmación. Con una decisión que el Escuadrón todavía no hizo, lo que decidió, dicho en
 * palabras («Cambiar mi decisión» vuelve a los botones: `cambiando`). Si no, los tres botones. Pura.
 */
export function cajaDeDecision(c: Pick<ParaQueSigue, 'decision' | 'decision_pendiente'>, eligiendo: boolean,
  cambiando: boolean): CajaDeDecision {
  if (eligiendo) return 'confirmar'
  if (c.decision && c.decision_pendiente && !cambiando) return 'decidida'
  return 'botones'
}

/**
 * La vista corta de un texto largo, sin los renglones en blanco: si no, los «…» del corte pueden quedar solos en un
 * renglón vacío, y entra menos. Los saltos de línea quedan; abierto, el texto se ve tal cual. Pura.
 */
export function sinRenglonesEnBlanco(texto: string): string {
  return texto.replace(/\r\n?/g, '\n').replace(/\n\s*\n/g, '\n').trim()
}
