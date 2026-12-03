/**
 * Lo que va y viene con el servidor (POST /clara/hablar): la conversación, el
 * historial que viaja con cada pregunta, los eventos del stream (SSE) y la
 * lectura de la respuesta a medida que llega.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */

/** Uso de la IA en una respuesta (lo que manda el servidor en `fin`). */
export type UsoClara = { input_tokens: number; output_tokens: number; total_tokens: number; cost_usd: number }

/** Una página que Clara citó al contestar (si buscó en internet). */
export type FuenteClara = { titulo: string; url: string }

/** Un evento del stream. */
export type EventoClara =
  | { tipo: 'texto'; texto: string }
  | { tipo: 'fin'; motivo: string | null; cortada: boolean; uso?: UsoClara; fuentes?: FuenteClara[] }
  | { tipo: 'error'; detalle: string }

/** Las fuentes que vinieron en el `fin`: solo links http(s), con título, como mucho 4. */
export function fuentesValidas(x: unknown): FuenteClara[] {
  if (!Array.isArray(x)) return []
  const fuentes: FuenteClara[] = []
  for (const f of x) {
    if (!f || typeof f !== 'object') continue
    const { titulo, url } = f as Record<string, unknown>
    if (typeof url !== 'string' || !/^https?:\/\//i.test(url)) continue
    fuentes.push({ titulo: typeof titulo === 'string' && titulo.trim() ? titulo.trim() : url, url })
    if (fuentes.length >= 4) break
  }
  return fuentes
}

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
  /** Las páginas que Clara citó (si buscó en internet). */
  fuentes?: FuenteClara[]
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
      if (e.tipo === 'fin') {
        const fuentes = fuentesValidas(e.fuentes)
        eventos.push({ tipo: 'fin', motivo: e.motivo ?? null, cortada: !!e.cortada, uso: e.uso, ...(fuentes.length ? { fuentes } : {}) })
      }
      else if (e.tipo === 'error') eventos.push({ tipo: 'error', detalle: String(e.detalle ?? '') })
      else eventos.push(e)
    } catch {
      // Un JSON roto no corta la conversación.
    }
  }
  return { eventos, resto }
}

/** Lo que hace falta del lector de la respuesta (`response.body.getReader()`): así se prueba sin navegador. */
export type LectorDeBytes = {
  read(): Promise<{ done: boolean; value?: Uint8Array }>
  cancel(): Promise<void>
}

/** Cómo terminó una respuesta: con su `fin`, con un `error` del servidor, o cerrada sin ninguno de los dos. */
export type FinDeLaRespuesta =
  | { como: 'fin'; cortada: boolean; motivo: string | null; fuentes?: FuenteClara[] }
  | { como: 'error' }
  | { como: 'sin_fin' }

/**
 * Lee la respuesta de POST /clara/hablar a medida que llega: cada pedazo de
 * texto va a `alTexto`, en orden, hasta el primer `fin` o `error` (lo que
 * venga después no se lee: se suelta el lector). Si se cerró sin ninguno de
 * los dos, se cortó en el camino. Si se aborta el pedido (Callar, o se pasó
 * del tiempo), `read()` tira y esto también: lo resuelve quien llama.
 */
export async function leerRespuesta(lector: LectorDeBytes, alTexto: (texto: string) => void): Promise<FinDeLaRespuesta> {
  const decodificador = new TextDecoder()
  let resto = ''
  for (;;) {
    const { done, value } = await lector.read()
    if (value) resto += decodificador.decode(value, { stream: true })
    // Al terminar, lo que quedó cierra su último evento.
    if (done) resto += decodificador.decode() + '\n\n'
    const leido = leerEventos(resto)
    resto = leido.resto
    for (const e of leido.eventos) {
      if (e.tipo === 'texto') {
        alTexto(e.texto)
        continue
      }
      lector.cancel().catch(() => {})
      if (e.tipo === 'error') return { como: 'error' }
      return { como: 'fin', cortada: e.cortada, motivo: e.motivo, ...(e.fuentes?.length ? { fuentes: e.fuentes } : {}) }
    }
    if (done) return { como: 'sin_fin' }
  }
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
