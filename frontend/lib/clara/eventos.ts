/**
 * Lo que va y viene con el servidor (POST /clara/hablar): la conversación, el
 * historial que viaja con cada pregunta y los eventos del stream (SSE).
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */

/** Uso de la IA en una respuesta (lo que manda el servidor en `fin`). */
export type UsoClara = { input_tokens: number; output_tokens: number; total_tokens: number; cost_usd: number }

/** Un evento del stream. */
export type EventoClara =
  | { tipo: 'texto'; texto: string }
  | { tipo: 'fin'; motivo: string | null; cortada: boolean; uso?: UsoClara }
  | { tipo: 'error'; detalle: string }

/** Un mensaje de la conversación, como se ve en la pantalla. */
export type MensajeClara = {
  id: number
  rol: 'persona' | 'clara'
  texto: string
  /** «local»: lo dijo la pantalla, no la IA (el saludo, los errores). No viaja al servidor. */
  origen?: 'local'
  /** El de Clara mientras llega; «cortado» si la persona la calló o se cortó. */
  estado?: 'llegando' | 'listo' | 'cortado'
  /** Si la persona lo dijo con la voz. */
  porVoz?: boolean
}

/** Un turno del historial, como lo pide el servidor. */
export type TurnoClara = { rol: 'user' | 'assistant'; texto: string }

/** Lo mismo que el servidor: 2.000 caracteres por mensaje y los últimos 10. */
export const MAX_MENSAJE = 2000
export const MAX_HISTORIAL = 10

function esEvento(x: unknown): x is EventoClara {
  if (!x || typeof x !== 'object') return false
  const e = x as Record<string, unknown>
  if (e.tipo === 'texto') return typeof e.texto === 'string'
  if (e.tipo === 'fin') return true
  if (e.tipo === 'error') return true
  return false
}

/**
 * Los eventos completos de lo que llegó hasta ahora, y lo que quedó a medias
 * (se junta con la próxima lectura: `leerEventos(resto + trozo)`). Cada
 * evento es una o más líneas `data: …` y una línea en blanco; lo demás (y lo
 * que no es JSON) se ignora, sin tirar.
 */
export function leerEventos(pendiente: string): { eventos: EventoClara[]; resto: string } {
  const texto = pendiente.replace(/\r\n/g, '\n')
  const bloques = texto.split('\n\n')
  const resto = bloques.pop() ?? ''
  const eventos: EventoClara[] = []
  for (const bloque of bloques) {
    const datos = bloque
      .split('\n')
      .filter(l => l.startsWith('data:'))
      .map(l => l.slice(5).replace(/^ /, ''))
      .join('\n')
      .trim()
    if (!datos) continue
    try {
      const e = JSON.parse(datos)
      if (!esEvento(e)) continue
      if (e.tipo === 'fin') eventos.push({ tipo: 'fin', motivo: e.motivo ?? null, cortada: !!e.cortada, uso: e.uso })
      else if (e.tipo === 'error') eventos.push({ tipo: 'error', detalle: String(e.detalle ?? '') })
      else eventos.push(e)
    } catch {
      // Un JSON roto no corta la conversación.
    }
  }
  return { eventos, resto }
}

/**
 * El historial que viaja con una pregunta. `mensajes` es la conversación con
 * la pregunta nueva al final: esa va aparte. Sin lo que dijo la pantalla
 * (el saludo y los errores, origen «local»), sin los vacíos, los últimos 10 y
 * cada uno con el mismo tope que el servidor.
 */
export function historialParaClara(mensajes: MensajeClara[]): TurnoClara[] {
  return mensajes
    .slice(0, -1)
    .filter(m => m.origen !== 'local' && m.texto.trim())
    .slice(-MAX_HISTORIAL)
    .map(m => ({ rol: m.rol === 'persona' ? 'user' as const : 'assistant' as const, texto: m.texto.trim().slice(0, MAX_MENSAJE) }))
}
