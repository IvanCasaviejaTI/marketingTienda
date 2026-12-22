/**
 * La carga del equipo (idea aprobada por Ivan, 15/11/2026): antes de repartir
 * el trabajo de un mega evento, ver quién ya está desbordado esa semana.
 *
 * Cuenta las tareas abiertas (no hechas) de cada persona en el mundo que se
 * mira, por semana (de lunes a domingo): las vencidas, las de las próximas
 * semanas, las de más adelante y las que no tienen fecha. Sale de lo que el
 * calendario ya tiene cargado.
 *
 * Si se elige un mes que todavía no llegó, las semanas son las de ese mes
 * (H-053, 21/12/2026: «arriba Febrero 2027, abajo sigue Esta semana»). Lo que
 * vence entre hoy y ese mes va aparte («Hasta el 27/12»), para que ninguna
 * tarea quede sin contar. El mes de hoy o uno pasado se ven desde esta semana:
 * lo de antes ya está en «Vencidas», que siempre es respecto de hoy.
 *
 * Una tarea que hace una agencia es de quien la lleva por Tienda (su
 * responsable, 0090): Ivan, 25/11/2026, mirando la vista vacía con su tarea de
 * Banners para Publicis: "¿no se supone que yo tengo una tarea ahora?".
 */
import { claveDe, primerDiaDe, sumarDias, ultimoDiaDe } from './fechas'
import type { BarraGuardada } from './tipos'

export type TareaDeLaCarga = {
  id: string; titulo: string; vence: string | null; accionId: string; accion: string
  /** Si la hace una agencia: su nombre (la persona la lleva por Tienda). */
  laHace: string | null
}

export type FilaDeCarga = {
  personaId: number
  /** Todas las abiertas. */
  total: number
  vencidas: number
  /** Las que vencen de hoy hasta el día antes de la primera semana (solo con un mes futuro). */
  hastaElMes: number
  /** Una por semana, en el orden de `semanas`. */
  porSemana: number[]
  masAdelante: number
  sinFecha: number
  tareas: TareaDeLaCarga[]
}

export type Semana = { desde: string; hasta: string }

/** A partir de cuántas tareas en una semana se ve en amarillo y en rojo. */
export const CARGA_ALTA = 3
export const CARGA_EXCESIVA = 5

function lunesDe(iso: string): string {
  const d = new Date(Date.UTC(+iso.slice(0, 4), +iso.slice(5, 7) - 1, +iso.slice(8, 10)))
  const dia = (d.getUTCDay() + 6) % 7 // lunes = 0
  return sumarDias(iso, -dia)
}

export type CargaDelEquipo = {
  semanas: Semana[]
  filas: FilaDeCarga[]
  /** De hoy al día antes de la primera semana, si se mira un mes futuro; si no, null. */
  antes: Semana | null
}

/** Las semanas (de lunes a domingo) que cubren el mes entero: 5 o 6. */
function semanasDelMes(mes: string): Semana[] {
  const ultimo = ultimoDiaDe(mes)
  const semanas: Semana[] = []
  for (let desde = lunesDe(primerDiaDe(mes)); desde <= ultimo; desde = sumarDias(desde, 7)) {
    semanas.push({ desde, hasta: sumarDias(desde, 6) })
  }
  return semanas
}

export function cargaDelEquipo(barras: Iterable<BarraGuardada>, hoy: string, cuantasSemanas = 4, mes?: string): CargaDelEquipo {
  const mesFuturo = mes != null && mes > claveDe(hoy)
  const primerLunes = lunesDe(hoy)
  const semanas: Semana[] = mesFuturo ? semanasDelMes(mes) : Array.from({ length: cuantasSemanas }, (_, i) => {
    const desde = sumarDias(primerLunes, 7 * i)
    return { desde, hasta: sumarDias(desde, 6) }
  })
  // Si el mes empieza la semana que viene o después, lo del medio va aparte.
  const antes: Semana | null = mesFuturo && hoy < semanas[0].desde ? { desde: hoy, hasta: sumarDias(semanas[0].desde, -1) } : null
  const ultimoDia = semanas[semanas.length - 1].hasta
  const porPersona = new Map<number, FilaDeCarga>()

  for (const b of barras) {
    for (const t of b.tareas ?? []) {
      const deAgencia = t.asignadoA == null && t.para != null && t.para !== 'tienda'
      const persona = t.asignadoA ?? (deAgencia ? t.responsable ?? null : null)
      if (t.estado === 'hecha' || persona == null) continue
      let fila = porPersona.get(persona)
      if (!fila) {
        fila = { personaId: persona, total: 0, vencidas: 0, hastaElMes: 0, porSemana: semanas.map(() => 0), masAdelante: 0, sinFecha: 0, tareas: [] }
        porPersona.set(persona, fila)
      }
      fila.total++
      fila.tareas.push({
        id: t.id, titulo: t.titulo, vence: t.vence, accionId: b.id, accion: b.nombre,
        laHace: deAgencia ? (t.agencia || 'la agencia') : null,
      })
      if (!t.vence) fila.sinFecha++
      else if (t.vence < hoy) fila.vencidas++
      else if (antes && t.vence <= antes.hasta) fila.hastaElMes++
      else if (t.vence > ultimoDia) fila.masAdelante++
      else fila.porSemana[semanas.findIndex(s => t.vence! >= s.desde && t.vence! <= s.hasta)]++
    }
  }

  const filas = [...porPersona.values()]
  for (const f of filas) {
    // Las que vencen antes, primero; las sin fecha, al final.
    f.tareas.sort((a, b) => (a.vence ?? '9999').localeCompare(b.vence ?? '9999') || a.titulo.localeCompare(b.titulo))
  }
  // Los más cargados arriba: primero lo vencido, después lo de esta semana.
  filas.sort((a, b) => b.vencidas - a.vencidas || b.porSemana[0] - a.porSemana[0] || b.total - a.total || a.personaId - b.personaId)
  return { semanas, filas, antes }
}

export function nivelDeCarga(n: number): 'nada' | 'normal' | 'alta' | 'excesiva' {
  if (n <= 0) return 'nada'
  if (n >= CARGA_EXCESIVA) return 'excesiva'
  if (n >= CARGA_ALTA) return 'alta'
  return 'normal'
}
