/**
 * Lo que decide el oído de Clara (components/clara/useOidoDeClara.ts) y se
 * puede probar sin navegador: qué hacer cuando el navegador corta la escucha
 * y qué problema del micrófono se le cuenta a la persona.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */
import { turnoValido } from './estado'

/** Cuánto espera para volver a arrancar después de un corte. */
export const REINICIO_MS = 250
/** Más reinicios que estos en un minuto es un bucle: se pausa. */
export const MAX_REINICIOS_POR_MINUTO = 5
/** Sin conexión se reintenta estas veces, cada vez más espaciadas (1, 2 y 4 s). */
export const MAX_REINTENTOS_DE_RED = 3

/** Sin permiso o sin micrófono no tiene sentido reintentar. */
const FATALES = new Set(['not-allowed', 'service-not-allowed', 'audio-capture'])

/** Lo que se lleva contado de los reinicios desde que empezó a escuchar. */
export type CuentaDeReinicios = {
  /** Cuándo fueron los reinicios (ms): cuentan los del último minuto. */
  reinicios: number[]
  /** Cuántas veces se reintentó por falta de conexión. */
  reintentosDeRed: number
}

export const CUENTA_NUEVA: CuentaDeReinicios = { reinicios: [], reintentosDeRed: 0 }

export type SeguirEscuchando =
  | { que: 'reiniciar'; esperaMs: number; cuenta: CuentaDeReinicios }
  | { que: 'pausar'; motivo: 'error' | 'reintentos' }

export type AlCortarse = { que: 'turno'; texto: string } | SeguirEscuchando

/**
 * El navegador cortó la escucha y todavía hay que escuchar, sin un turno
 * para mandar: vuelve a arrancar o, si no tiene sentido, se pausa.
 *
 * - Sin permiso o sin micrófono: se pausa, sin reintentar.
 * - Sin conexión: hasta 3 veces, cada vez más espaciadas.
 * - «No se escuchó nada»: a los 250 ms, sin contarlo (llega después de unos
 *   segundos de silencio, así que no es un bucle; la pausa por silencio es
 *   la de los 90 s).
 * - Cualquier otro corte (Safari y Chrome de Android cortan después de cada
 *   frase, también si fue solo «eh»): a los 250 ms, hasta 5 por minuto.
 */
export function seguirEscuchando(codigo: string | null, cuenta: CuentaDeReinicios, ahora: number): SeguirEscuchando {
  if (codigo && FATALES.has(codigo)) return { que: 'pausar', motivo: 'error' }
  if (codigo === 'network') {
    const reintentosDeRed = cuenta.reintentosDeRed + 1
    if (reintentosDeRed > MAX_REINTENTOS_DE_RED) return { que: 'pausar', motivo: 'error' }
    return { que: 'reiniciar', esperaMs: 1000 * 2 ** (reintentosDeRed - 1), cuenta: { ...cuenta, reintentosDeRed } }
  }
  if (codigo === 'no-speech') return { que: 'reiniciar', esperaMs: REINICIO_MS, cuenta }
  const recientes = cuenta.reinicios.filter(t => ahora - t < 60_000)
  if (recientes.length >= MAX_REINICIOS_POR_MINUTO) return { que: 'pausar', motivo: 'reintentos' }
  return { que: 'reiniciar', esperaMs: REINICIO_MS, cuenta: { ...cuenta, reinicios: [...recientes, ahora] } }
}

/**
 * El navegador cortó la escucha y todavía hay que escuchar. Si lo que quedó
 * pendiente vale como turno, es el fin del turno; si no (nada, o solo una
 * muletilla como «eh» o «mmm»), hay que seguir escuchando: el micrófono no
 * puede quedar apagado con la pantalla diciendo «Te escucho».
 */
export function alCortarseLaEscucha(
  pendiente: string,
  codigo: string | null,
  cuenta: CuentaDeReinicios,
  ahora: number,
): AlCortarse {
  const texto = pendiente.trim()
  if (turnoValido(texto)) return { que: 'turno', texto }
  return seguirEscuchando(codigo, cuenta, ahora)
}

/**
 * Lo que no anda del micrófono, para decírselo a la persona con palabras de
 * Clara. Del oído del servidor (Firefox): «tope_del_dia», ya escuchó lo que
 * podía por hoy; «muy_seguido», muchos audios en un minuto; «sin_servicio»,
 * el servicio de voz no anda (Azure caído, la cuota agotada, la clave mal
 * cargada): no es la conexión de quien habla.
 */
export type ProblemaDelMicrofono =
  | 'sin_permiso' | 'no_deja' | 'sin_microfono' | 'sin_conexion' | 'se_corto'
  | 'tope_del_dia' | 'muy_seguido' | 'sin_servicio'

/**
 * El problema del oído del servidor según lo que contestó POST
 * /clara/escuchar (que no fue un 200). null si no hay nada que decir: un
 * audio muy largo o que no se entiende es como no haber oído, y sigue
 * escuchando. Revisión del 03/12/2026: un 502 (Azure caído) decía «el
 * navegador necesita conexión a internet» y el límite por minuto se tomaba
 * como el tope del día.
 */
export function problemaDelOidoDelServidor(estado: number, topeDelDia: boolean): ProblemaDelMicrofono | null {
  if (estado === 413 || estado === 415 || estado === 422) return null
  if (estado === 429) return topeDelDia ? 'tope_del_dia' : 'muy_seguido'
  if (estado === 401 || estado === 403) return 'no_deja'
  return 'sin_servicio'
}

/**
 * El problema del micrófono según el código del navegador; null si no hay
 * nada que decir («no se escuchó nada» no es un problema en una
 * conversación: vuelve a escuchar callada).
 */
export function problemaDelMicrofono(codigo: string | null): ProblemaDelMicrofono | null {
  switch (codigo) {
    case null:
    case 'no-speech':
    case 'aborted':
      return null
    case 'not-allowed':
      return 'sin_permiso'
    case 'service-not-allowed':
      return 'no_deja'
    case 'audio-capture':
      return 'sin_microfono'
    case 'network':
      return 'sin_conexion'
    default:
      return 'se_corto'
  }
}
