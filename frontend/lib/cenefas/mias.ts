/**
 * «Volver a bajar las de antes» (H-201): cómo se muestran mis cenefas de las
 * últimas 24 horas. Puro, sin React, para poder probarlo
 * (lib/cenefas/mias.test.ts).
 */

/** Lo que hace falta de cada cenefa (CenefaMia, en types/cenefas.ts). No se
 * importa de ahí para que la prueba compile sola, sin el resto de los tipos. */
export interface MiaParaAgrupar {
  job_id: string
  lote_id: string | null
  completed_at: string
  vence_at: string
}

/** Una tarjeta de la pantalla: un lote entero (se baja en un ZIP) o una cenefa suelta. */
export interface GrupoDeMias<T extends MiaParaAgrupar = MiaParaAgrupar> {
  /** Para la key de React: el lote o, si es suelta, la corrida. */
  clave: string
  loteId: string | null
  cenefas: T[]
  /** La más nueva del grupo: es la fecha que se muestra. */
  completedAt: string
  /** La primera que se borra: desde ahí el ZIP ya no sale entero. */
  venceAt: string
}

/**
 * Junta las de un mismo lote en una tarjeta; las sueltas van solas. Respeta el
 * orden que manda el servidor (la más nueva primero): cada lote queda donde
 * apareció su primera cenefa.
 */
export function agruparMias<T extends MiaParaAgrupar>(mias: T[]): GrupoDeMias<T>[] {
  const grupos: GrupoDeMias<T>[] = []
  const porLote = new Map<string, GrupoDeMias<T>>()
  for (const m of mias) {
    if (m.lote_id) {
      const ya = porLote.get(m.lote_id)
      if (ya) {
        ya.cenefas.push(m)
        if (m.completed_at > ya.completedAt) ya.completedAt = m.completed_at
        if (m.vence_at < ya.venceAt) ya.venceAt = m.vence_at
        continue
      }
      const nuevo: GrupoDeMias<T> = {
        clave: m.lote_id, loteId: m.lote_id, cenefas: [m], completedAt: m.completed_at, venceAt: m.vence_at,
      }
      porLote.set(m.lote_id, nuevo)
      grupos.push(nuevo)
    } else {
      grupos.push({ clave: m.job_id, loteId: null, cenefas: [m], completedAt: m.completed_at, venceAt: m.vence_at })
    }
  }
  return grupos
}

/**
 * Cuántas horas le quedan antes de que se borre el archivo, redondeado para
 * arriba (con 30 minutos dice «1 h», no «0 h»). Nunca menos de 0: si el reloj
 * del navegador va adelantado, no dice «-1 h».
 */
export function horasRestantes(venceAt: string, ahora: Date | number = Date.now()): number {
  const vence = new Date(venceAt).getTime()
  if (Number.isNaN(vence)) return 0
  const ms = vence - (typeof ahora === 'number' ? ahora : ahora.getTime())
  return Math.max(0, Math.ceil(ms / 3_600_000))
}
