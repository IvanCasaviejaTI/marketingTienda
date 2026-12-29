/**
 * La conversación con un integrante del Escuadrón (14/12/2026; antes, la de
 * Clara): lo que va y viene con POST /escuadron/{agente}/hablar, el historial
 * que viaja con cada pregunta, los eventos del stream (SSE), la lectura de la
 * respuesta a medida que llega, los bloques para copiar y lo que dice la
 * pantalla sin la IA (el saludo y los errores).
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/escuadron: lo
 * prueba `npm run test:escuadron`.
 */

/** Uso de la IA en una respuesta (lo que manda el servidor en `fin`). */
export type Uso = { input_tokens: number; output_tokens: number; total_tokens: number; cost_usd: number }

/** Una página que citó al contestar (si buscó en internet). */
export type Fuente = { titulo: string; url: string }

/** Un evento del stream. */
export type Evento =
  | { tipo: 'texto'; texto: string }
  | { tipo: 'fin'; motivo: string | null; cortada: boolean; uso?: Uso; fuentes?: Fuente[] }
  | { tipo: 'error'; detalle: string }

/** Un mensaje de la conversación, como se ve en la pantalla. */
export type Mensaje = {
  id: number
  rol: 'persona' | 'integrante'
  texto: string
  /** «local»: lo dijo la pantalla, no la IA (el saludo, los errores). No viaja al servidor. */
  origen?: 'local'
  /** El del integrante mientras llega; «cortado» si se cortó. */
  estado?: 'llegando' | 'listo' | 'cortado'
  /** Las páginas que citó (si buscó en internet). */
  fuentes?: Fuente[]
}

/** Un turno del historial, como lo pide el servidor. */
export type Turno = { rol: 'user' | 'assistant'; texto: string }

/** Lo mismo que el servidor: 2.000 caracteres por mensaje y los últimos 10. */
export const MAX_MENSAJE = 2000
export const MAX_HISTORIAL = 10

/** Las fuentes que vinieron en el `fin`: solo links http(s), con título, como mucho 4. */
export function fuentesValidas(x: unknown): Fuente[] {
  if (!Array.isArray(x)) return []
  const fuentes: Fuente[] = []
  for (const f of x) {
    if (!f || typeof f !== 'object') continue
    const { titulo, url } = f as Record<string, unknown>
    if (typeof url !== 'string' || !/^https?:\/\//i.test(url)) continue
    fuentes.push({ titulo: typeof titulo === 'string' && titulo.trim() ? titulo.trim() : url, url })
    if (fuentes.length >= 4) break
  }
  return fuentes
}

function esEvento(x: unknown): x is Evento {
  if (!x || typeof x !== 'object') return false
  const e = x as Record<string, unknown>
  if (e.tipo === 'texto') return typeof e.texto === 'string'
  return e.tipo === 'fin' || e.tipo === 'error'
}

/**
 * Los eventos completos de lo que llegó hasta ahora, y lo que quedó a medias
 * (se junta con la próxima lectura: `leerEventos(resto + trozo)`). Cada
 * evento es una o más líneas `data: …` y una línea en blanco; lo demás (y lo
 * que no es JSON) se ignora, sin tirar.
 */
export function leerEventos(pendiente: string): { eventos: Evento[]; resto: string } {
  const bloques = pendiente.replace(/\r\n/g, '\n').split('\n\n')
  const resto = bloques.pop() ?? ''
  const eventos: Evento[] = []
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
      } else if (e.tipo === 'error') eventos.push({ tipo: 'error', detalle: String(e.detalle ?? '') })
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
  | { como: 'fin'; cortada: boolean; motivo: string | null; fuentes?: Fuente[] }
  | { como: 'error' }
  | { como: 'sin_fin' }

/**
 * Lee la respuesta a medida que llega: cada pedazo de texto va a `alTexto`,
 * en orden, hasta el primer `fin` o `error` (lo que venga después no se lee:
 * se suelta el lector). Si se cerró sin ninguno de los dos, se cortó en el
 * camino. Si se aborta el pedido, `read()` tira y esto también: lo resuelve
 * quien llama.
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
export function historialParaElServidor(mensajes: readonly Mensaje[]): Turno[] {
  return mensajes
    .slice(0, -1)
    .filter(m => m.origen !== 'local' && m.texto.trim())
    .slice(-MAX_HISTORIAL)
    .map(m => ({ rol: m.rol === 'persona' ? 'user' as const : 'assistant' as const, texto: m.texto.trim().slice(0, MAX_MENSAJE) }))
}

// ── Lo que se copia: un bloque entre tres comillas invertidas ───────────────

const CERCO = '```'

export type BloqueDeTexto = { tipo: 'texto' | 'codigo'; texto: string }

/**
 * Las partes de un mensaje: texto y bloques para copiar (una fórmula, un
 * mail armado). Un bloque sin cerrar (todavía está llegando) es para copiar
 * hasta el final. Del bloque se saca la primera palabra si va sola en el
 * renglón del cerco («```excel»).
 */
export function bloquesDeTexto(texto: string): BloqueDeTexto[] {
  const partes = (texto ?? '').split(CERCO)
  const bloques: BloqueDeTexto[] = []
  partes.forEach((parte, i) => {
    if (i % 2 === 0) {
      if (parte.trim()) bloques.push({ tipo: 'texto', texto: parte.replace(/^\s*\n|\n\s*$/g, '') })
      return
    }
    const codigo = parte.replace(/^[\w+-]*[ \t]*\n/, '').replace(/^\n+|\s+$/g, '')
    if (codigo) bloques.push({ tipo: 'codigo', texto: codigo })
  })
  return bloques
}

/**
 * Lo que se muestra: el texto tal cual, sin las marcas de markdown que el
 * modelo pudiera poner igual (negritas, títulos, viñetas, links).
 */
export function sinMarkdown(texto: string): string {
  return texto
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/(\*\*|__)(.+?)\1/g, '$2')
    .replace(/(^|[\s(])[*_]([^*_\n]+)[*_](?=[\s.,;:!?)]|$)/g, '$1$2')
    .replace(/^\s{0,3}#{1,6}\s+/gm, '')
    .replace(/^\s*(?:[-*•]|\d+[.)])\s+/gm, '')
    .replace(/`([^`]*)`/g, '$1')
}

// ── Lo que dice la pantalla sin la IA ────────────────────────────────────────

/** El nombre de pila, para el saludo. */
export function nombreDePila(nombreCompleto: string | null | undefined): string {
  return (nombreCompleto ?? '').trim().split(/\s+/)[0] ?? ''
}

/** Lo que hace cada uno ahora, en una frase, para el saludo. */
const QUE_ESTA_HACIENDO: Record<string, string> = {
  trabajando: 'Estoy trabajando',
  buscando: 'Ando investigando por mi cuenta',
  atento: 'Estoy pendiente del correo',
  descansando: 'Estoy descansando',
}

/**
 * El saludo al abrir la conversación: quién es y qué está haciendo, sin
 * llamar a la IA (es instantáneo y gratis). Solo en castellano: el Escuadrón
 * habla en castellano aunque la pantalla esté en otro idioma.
 */
export function saludo(nombre: string, integrante: { nombre: string; oficio: string; estado: string; que_hace: string }): string {
  const hola = nombre ? `¡Hola, ${nombre}!` : '¡Hola!'
  const ahora = QUE_ESTA_HACIENDO[integrante.estado] ?? QUE_ESTA_HACIENDO.descansando
  const detalle = integrante.que_hace.trim().replace(/\.$/, '')
  const enQue = detalle ? `${ahora}: ${detalle.charAt(0).toLowerCase()}${detalle.slice(1)}.` : `${ahora}.`
  const oficio = integrante.oficio.trim() ? ` (${integrante.oficio.trim()})` : ''
  return `${hola} Soy ${integrante.nombre}, del Escuadrón Lechuza${oficio}. ${enQue} ¿En qué te ayudo?`
}

/**
 * El saludo de quien toma los pedidos en «Tus pedidos» (21/12/2026): a qué viene la conversación (pedir un cambio) y
 * qué pasa con lo que pida, sin llamar a la IA. Pura.
 */
export function saludoParaPedir(nombre: string, integrante: { nombre: string }): string {
  const hola = nombre ? `¡Hola, ${nombre}!` : '¡Hola!'
  return `${hola} Soy ${integrante.nombre}, del Escuadrón Lechuza. Contame qué necesitás cambiar en la plataforma `
    + '(algo nuevo, algo que no anda, algo que te haría el trabajo más fácil): te digo si ya se puede con lo que hay '
    + 'y, si no, lo anoto para que el equipo lo piense y arme el plan. Lo vas a ver acá, en «Tus pedidos».'
}

/**
 * Por qué no se le puede escribir ahora: el chat apagado, el tope del día ya usado, o null si se puede. Lo usan la
 * oficina y «Tus pedidos». Pura.
 */
export function porQueNoSePuedeHablar(
  chat: { activo: boolean; tope_por_dia: number; usados_hoy: number } | null | undefined,
): 'apagado' | 'tope' | null {
  if (!chat?.activo) return 'apagado'
  if (chat.tope_por_dia > 0 && chat.usados_hoy >= chat.tope_por_dia) return 'tope'
  return null
}

/**
 * Quién ve «Ya lo leí» en el cartel rojo (Ivan, 29/12/2026: «una vez lo leo, basta»): quien administra el
 * Escuadrón, lo mismo que pide POST /escuadron/alerta/{agente}/leida (platform.admin o escuadron.contar; el
 * superadmin, todo). Pura.
 */
export function puedeSacarElCartel(usuario: { is_superuser?: boolean; permissions?: readonly string[] } | null | undefined): boolean {
  if (!usuario) return false
  return !!usuario.is_superuser || ['platform.admin', 'escuadron.contar'].some(p => usuario.permissions?.includes(p))
}

/**
 * La oficina sin el cartel de `clave`: lo que se ve apenas se toca «Ya lo leí», sin esperar la próxima vuelta
 * (cada minuto). Con lo que contestó el servidor (`integrante`), ese en su lugar. Pura.
 */
export function sinElCartel<I extends { clave: string; alerta?: unknown }, O extends { integrantes: I[] }>(
  oficina: O | null, clave: string, integrante?: I | null,
): O | null {
  if (!oficina) return oficina
  return {
    ...oficina,
    integrantes: oficina.integrantes.map(i => (i.clave !== clave ? i : ({ ...i, ...(integrante ?? {}), alerta: null } as I))),
  }
}

export const DICHOS = {
  apagado: 'Ahora no estamos atendiendo el chat. Probá más tarde.',
  noTeEntendi: 'No te entendí bien. ¿Me lo escribís de nuevo?',
  muyRapido: 'Pará un toque, que vamos muy rápido. Probá en un minuto.',
  sinPermiso: 'No tenés permiso para hablarnos. Pedíselo a quien administra la plataforma.',
  noEsta: 'No encuentro a ese integrante en el Escuadrón.',
  seMeCorto: 'Perdón, se me cortó. ¿Me lo repetís?',
  sinConexion: 'No llego al servidor. Fijate la conexión y probá de nuevo.',
  algoSalioMal: 'Algo salió mal de mi lado. Probá de nuevo en un ratito.',
} as const

/**
 * Lo que dice el integrante cuando falla el pedido, antes de que empiece la
 * respuesta: según el código HTTP (null = no llegó al servidor) y el detalle
 * que mandó el servidor.
 */
export function dichoDeError(estado: number | null, detalle?: string | null): string {
  if (estado === null) return DICHOS.sinConexion
  if (estado === 503) return DICHOS.apagado
  if (estado === 422 || estado === 400) return DICHOS.noTeEntendi
  // El tope del día trae su frase; el de por minuto (slowapi) no trae `detail`.
  if (estado === 429) return detalle?.trim() ? detalle.trim() : DICHOS.muyRapido
  if (estado === 403 || estado === 401) return DICHOS.sinPermiso
  if (estado === 404) return DICHOS.noEsta
  return DICHOS.algoSalioMal
}
