/**
 * En qué está Clara (escuchando, pensando, hablando…), cómo pasa de un estado
 * a otro, qué cara pone en cada uno y cuándo puede arrancar a escuchar sola.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */
import type { Boca } from './visemas'

export type EstadoClara =
  | 'inicio' // recién entró: «Hablar con Clara»
  | 'escuchando'
  | 'pensando' // esperando la respuesta
  | 'hablando'
  | 'en_pausa' // dejó de escuchar (la persona, 90 s sin voz, la pestaña oculta)
  | 'sin_oido' // el navegador no tiene reconocimiento de voz (Firefox): se le escribe
  | 'descansando' // apagada en el servidor o sin IA

export type EventoDeClara =
  | 'EMPEZAR' // tocó «Hablar con Clara» (o arrancó sola)
  | 'SALUDAR' // la primera vez en la visita: antes de escuchar, saluda
  | 'OYO_TURNO' // la persona terminó de decir algo que vale
  | 'ESCRIBIO' // la persona mandó algo escrito
  | 'PAUSAR' // tocó «Dejar de escuchar»
  | 'INACTIVIDAD' // 90 s escuchando sin que nadie hable
  | 'OCULTA' // la pestaña quedó oculta o se fue de la página
  | 'PRIMERA_FRASE' // llegó lo primero de la respuesta
  | 'CANCELAR' // tocó «Cancelar» mientras pensaba
  | 'CALLAR' // tocó «Callar» (o Escape) mientras hablaba
  | 'TERMINO_DE_HABLAR' // se vació la cola y la respuesta terminó
  | 'ERROR' // falló el pedido: dice el error
  | 'SIN_OIDO' // el navegador no tiene reconocimiento de voz
  | 'DESCANSAR' // el servidor dice que está apagada

export type ContextoDeClara = {
  /** Se está conversando con la voz: al terminar de hablar, vuelve a escuchar. */
  conversando: boolean
  /** El navegador no tiene reconocimiento de voz: lo quieto es «sin_oido», no «en_pausa». */
  sinOido?: boolean
}

/** El estado siguiente. Lo que no aplica en un estado lo deja igual. */
export function siguiente(estado: EstadoClara, evento: EventoDeClara, ctx: ContextoDeClara): EstadoClara {
  if (estado === 'descansando') return estado
  const quieto: EstadoClara = ctx.sinOido ? 'sin_oido' : 'en_pausa'
  switch (evento) {
    case 'DESCANSAR':
      return 'descansando'
    case 'SIN_OIDO':
      // También escuchando: el oído local puede fallar mientras se prepara
      // (no se bajó, el equipo no puede), y nunca «Te escucho» sin escuchar.
      return estado === 'inicio' || estado === 'en_pausa' || estado === 'escuchando' ? 'sin_oido' : estado
    case 'OCULTA':
      // De cualquier estado: se corta el micrófono, la voz y el pedido. No vuelve sola.
      return quieto
    case 'EMPEZAR':
      return (estado === 'inicio' || estado === 'en_pausa') && !ctx.sinOido ? 'escuchando' : estado
    case 'SALUDAR':
      // Dice el saludo y, al terminar, escucha (o queda quieta si no hay oído).
      return estado === 'inicio' || estado === 'en_pausa' || estado === 'sin_oido' ? 'hablando' : estado
    case 'OYO_TURNO':
      return estado === 'escuchando' ? 'pensando' : estado
    case 'ESCRIBIO':
      // Mientras piensa no se manda otra cosa (el botón espera).
      return estado === 'pensando' ? estado : 'pensando'
    case 'PAUSAR':
    case 'INACTIVIDAD':
      return estado === 'escuchando' ? quieto : estado
    case 'PRIMERA_FRASE':
      return estado === 'pensando' ? 'hablando' : estado
    case 'CANCELAR':
    case 'CALLAR':
      if (estado !== 'pensando' && estado !== 'hablando') return estado
      return ctx.conversando ? 'escuchando' : quieto
    case 'TERMINO_DE_HABLAR':
      if (estado !== 'hablando') return estado
      return ctx.conversando ? 'escuchando' : quieto
    case 'ERROR':
      // Lo dice (si ya estaba hablando, después de la frase de ahora).
      return estado === 'pensando' ? 'hablando' : estado
  }
}

export type CondicionesParaArrancar = {
  /** El navegador tiene reconocimiento de voz. */
  hayOido: boolean | null
  /** Lo que dice navigator.permissions del micrófono; «desconocido» si no se pudo saber. */
  microfono: 'granted' | 'denied' | 'prompt' | 'desconocido'
  /** Se llegó tocando algo (navigator.userActivation.hasBeenActive): sin un toque, los navegadores no dejan hablar. */
  tocoAntes: boolean
  /** El ajuste «Empezar a escuchar al entrar». */
  escucharAlEntrar: boolean
  /** GET /clara/estado dijo que está prendida. */
  activa: boolean
}

/** Si al entrar puede saludar y quedar escuchando sola: solo si se cumplen las cinco. */
export function puedeArrancarSola(c: CondicionesParaArrancar): boolean {
  return c.hayOido === true && c.microfono === 'granted' && c.tocoAntes && c.escucharAlEntrar && c.activa
}

function palabras(texto: string): string[] {
  return texto
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .split(/\s+/)
    .filter(Boolean)
}

/**
 * Las muletillas que no son una pregunta («eh», «mmm», «este», «o sea»).
 * «Bueno» no: solo es una de las formas más comunes de decir que sí (Clara
 * suele ofrecer seguir: «¿Querés que te cuente más?»).
 */
const MULETILLA = /^(e+h*|e+m+|m+|h+m+|a+h+|o+h+|este|o|sea)$/

/** Si lo que se escuchó vale como turno: al menos 2 caracteres y no solo muletillas. */
export function turnoValido(texto: string): boolean {
  if ((texto ?? '').trim().length < 2) return false
  return palabras(texto).some(p => !MULETILLA.test(p))
}

/** Si solo la nombró («Clara», «che, Clara»): contesta la pantalla «¿Sí? Te escucho.», sin el servidor. */
export function esSoloMiNombre(texto: string): boolean {
  const resto = palabras(texto).filter(p => !MULETILLA.test(p) && !['che', 'ey', 'hey', 'oye', 'hola'].includes(p))
  return resto.length === 1 && resto[0] === 'clara'
}

// ---------------------------------------------------------------------------
// Las caras
// ---------------------------------------------------------------------------

export type Cara = 'inicio' | 'escuchando' | 'pensando' | 'hablando' | 'error' | 'descansando'

/** Una ceja: cuánto sube (px, negativo = arriba) y cuánto sube su punta de adentro (grados). */
export type Ceja = { y: number; adentro: number; x: number }

export type Expresion = {
  cejaIzq: Ceja
  cejaDer: Ceja
  /** Hacia dónde miran las pupilas (px). */
  mirada: { x: number; y: number }
  /** La inclinación de la cabeza (grados). */
  cabeza: number
  /** Cuánto caen los párpados: 0 abiertos, 1 cerrados. */
  parpado: number
  /** La boca cuando no está hablando (hablando, la llevan los visemas). */
  boca: Boca
  /** La boca corrida hacia un costado (px): el «mmm» de pensar. */
  bocaX: number
}

const CEJA: Ceja = { y: 0, adentro: 0, x: 0 }

export const EXPRESIONES: Record<Cara, Expresion> = {
  // Normales, al frente, el párpado apenas caído y una sonrisa suave.
  inicio: {
    cejaIzq: CEJA, cejaDer: CEJA, mirada: { x: 0, y: 0 }, cabeza: 0, parpado: 0.15,
    boca: { ancho: 1, apertura: 0, redondez: 0, sonrisa: 0.45 }, bocaX: 0,
  },
  // Atenta: las cejas un poco arriba, la cabeza inclinada, bien abierta y una sonrisa cerrada.
  escuchando: {
    cejaIzq: { y: -3, adentro: 0, x: 0 }, cejaDer: { y: -3, adentro: 0, x: 0 }, mirada: { x: 0, y: 0 },
    cabeza: -3, parpado: 0, boca: { ancho: 1.05, apertura: 0, redondez: 0, sonrisa: 0.6 }, bocaX: 0,
  },
  // Una ceja más arriba que la otra, mira arriba a la derecha y la boca chica, de costado.
  pensando: {
    cejaIzq: { y: -1, adentro: 0, x: 0 }, cejaDer: { y: -5, adentro: -4, x: 0 }, mirada: { x: 4, y: -4 },
    cabeza: 2, parpado: 0.35, boca: { ancho: 0.55, apertura: 0, redondez: 0.2, sonrisa: 0.05 }, bocaX: 5,
  },
  // Normal y abierta: la boca la mueven los visemas.
  hablando: {
    cejaIzq: CEJA, cejaDer: CEJA, mirada: { x: 0, y: 0 }, cabeza: 0, parpado: 0.05,
    boca: { ancho: 1, apertura: 0, redondez: 0, sonrisa: 0.25 }, bocaX: 0,
  },
  // Preocupada: las cejas juntas y arriba por dentro, mira un poco abajo, una «o» chica.
  error: {
    cejaIzq: { y: -2, adentro: 8, x: 2 }, cejaDer: { y: -2, adentro: 8, x: -2 }, mirada: { x: 0, y: 2 },
    cabeza: 0, parpado: 0.1, boca: { ancho: 0.7, apertura: 0.18, redondez: 0.9, sonrisa: 0 }, bocaX: 0,
  },
  // Descansando (la apagaron): los ojos entrecerrados y tranquila.
  descansando: {
    cejaIzq: { y: 1, adentro: 0, x: 0 }, cejaDer: { y: 1, adentro: 0, x: 0 }, mirada: { x: 0, y: 2 },
    cabeza: 2, parpado: 0.55, boca: { ancho: 0.95, apertura: 0, redondez: 0, sonrisa: 0.3 }, bocaX: 0,
  },
}

/** Qué cara pone en un estado. `conError`: lo último que pasó fue un error. */
export function caraDe(estado: EstadoClara, conError = false): Cara {
  if (estado === 'descansando') return 'descansando'
  if (estado === 'escuchando') return 'escuchando'
  if (estado === 'pensando') return 'pensando'
  if (conError) return 'error'
  if (estado === 'hablando') return 'hablando'
  return 'inicio'
}
