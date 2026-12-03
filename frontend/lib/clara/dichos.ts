/**
 * Lo que dice Clara sin la IA: los saludos y los errores. Lo arma la pantalla,
 * así es instantáneo y gratis, y se dice en voz alta igual que lo demás.
 *
 * Solo en castellano: Clara habla y escucha en castellano (es-UY) aunque la
 * pantalla esté en inglés o portugués. Los textos de la pantalla (botones,
 * estados) sí van en los tres idiomas, en lib/locales.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */

/** El nombre de pila, para el saludo. */
export function nombreDePila(nombreCompleto: string | null | undefined): string {
  return (nombreCompleto ?? '').trim().split(/\s+/)[0] ?? ''
}

/** La primera vez que se ven en este navegador. */
export function primerSaludo(nombre: string): string {
  const hola = nombre ? `¡Hola, ${nombre}!` : '¡Hola!'
  return `${hola} Soy Clara, la del Escuadrón Lechuza. Preguntame lo que quieras del equipo o de la plataforma.`
}

/** Las otras veces. Sin «Te escucho» si todavía no puede escuchar (primero baja el oído local). */
export function saludoDeNuevo(nombre: string, teEscucho = true): string {
  const hola = nombre ? `¡Hola de nuevo, ${nombre}!` : '¡Hola de nuevo!'
  return teEscucho ? `${hola} Te escucho.` : hola
}

/**
 * Lo que agrega al saludo cuando, para escuchar en este navegador, primero
 * tiene que bajar el oído local (Firefox, 03/12/2026).
 */
export function avisoDeDescarga(megas: number): string {
  return `Para escucharte en este navegador bajo una sola vez unos ${megas} MB: tu voz se pasa a texto acá, en tu computadora, y no sale de ella. Dame un ratito.`
}

export const DICHOS = {
  /** Si solo la nombraron. */
  siMeNombras: '¿Sí? Te escucho.',
  descansando: 'Ahora estoy descansando un rato. Probá más tarde.',
  noTeEscuche: 'No te escuché bien. ¿Me lo repetís?',
  muyRapido: 'Pará un toque, que vamos muy rápido. Probá en un minuto.',
  sinPermiso: 'No tenés permiso para hablar conmigo. Pedíselo a quien administra la plataforma.',
  seMeCorto: 'Perdón, se me cortó. ¿Me lo repetís?',
  sinConexion: 'No llego al servidor. Fijate la conexión y probá de nuevo.',
  algoSalioMal: 'Algo salió mal de mi lado. Probá de nuevo en un ratito.',
  /** Al pausarse sola (por escrito, sin voz). */
  inactividad: 'Dejé de escuchar porque no habló nadie. Tocá Hablar con Clara para seguir.',
  /** Para «Probar la voz» en Ajustes. */
  pruebaDeVoz: 'Hola, soy Clara. Así sueno con esta voz.',
} as const

/**
 * Lo que dice Clara cuando falla el pedido, antes de que empiece la
 * respuesta: según el código HTTP (null = no llegó al servidor) y el detalle
 * que mandó el servidor.
 */
export function dichoDeError(estado: number | null, detalle?: string | null): string {
  if (estado === null) return DICHOS.sinConexion
  if (estado === 503) return DICHOS.descansando
  if (estado === 422 || estado === 400) return DICHOS.noTeEscuche
  // El tope del día trae su frase; el de por minuto (slowapi) no trae `detail`.
  if (estado === 429) return detalle?.trim() ? detalle.trim() : DICHOS.muyRapido
  if (estado === 403 || estado === 401) return DICHOS.sinPermiso
  return DICHOS.algoSalioMal
}
