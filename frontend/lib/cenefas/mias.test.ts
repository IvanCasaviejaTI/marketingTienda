/**
 * Mis cenefas de las últimas 24 horas (lib/cenefas/mias.ts, H-201).
 *
 *     npm run test:cenefas
 */
import { agruparMias, horasRestantes } from './mias'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

function mia(job_id: string, lote_id: string | null, hora: number) {
  const terminada = new Date(Date.UTC(2026, 11, 29, hora)).toISOString()
  const vence = new Date(Date.UTC(2026, 11, 30, hora)).toISOString()
  return { job_id, lote_id, plantilla: `P ${job_id}`, excel: `${job_id}.xlsx`, formato: 'a4', completed_at: terminada, vence_at: vence }
}

console.log('agruparMias')
// Como las manda el servidor: la más nueva primero.
const lista = [mia('s1', null, 10), mia('a1', 'L', 9), mia('s2', null, 8), mia('a2', 'L', 7), mia('b1', 'M', 6)]
const grupos = agruparMias(lista)
igual('un lote es una tarjeta y cada suelta va sola', grupos.map((g) => g.clave), ['s1', 'L', 's2', 'M'])
igual('el lote junta sus cenefas', grupos[1].cenefas.map((c) => c.job_id), ['a1', 'a2'])
igual('la suelta no tiene lote', grupos[0].loteId, null)
igual('el lote muestra la más nueva', grupos[1].completedAt, lista[1].completed_at)
igual('y vence cuando se borra la primera', grupos[1].venceAt, lista[3].vence_at)
igual('sin nada, sin tarjetas', agruparMias([]), [])

console.log('horasRestantes')
const vence = '2026-12-30T10:00:00.000Z'
igual('24 horas justas', horasRestantes(vence, new Date('2026-12-29T10:00:00Z')), 24)
igual('redondea para arriba', horasRestantes(vence, new Date('2026-12-30T09:30:00Z')), 1)
igual('vencida, 0 y no negativo', horasRestantes(vence, new Date('2026-12-30T12:00:00Z')), 0)
igual('fecha rota, 0', horasRestantes('no-es-fecha', 0), 0)
igual('acepta milisegundos', horasRestantes(vence, Date.parse('2026-12-30T04:00:00Z')), 6)

if (fallos) { console.log(`\n${fallos} falla(s)`); process.exit(1) }
console.log('\ntodo bien')
