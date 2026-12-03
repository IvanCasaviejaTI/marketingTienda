/**
 * El oído de Clara donde el navegador no transcribe (Firefox, 03/12/2026):
 * Ivan, «dice Te escucho pero no escucha nada: tiene que andar como ChatGPT,
 * transcribiendo en el servidor».
 *
 * La página graba el micrófono y mide el volumen cada ~50 ms; esto decide,
 * con esas medidas, cuándo empezó a hablar la persona y cuándo terminó su
 * turno (un silencio de 1,2 s después de hablar, como el oído del
 * navegador). Ese pedazo de audio va al servidor (POST /clara/escuchar) o,
 * si el servidor no tiene el servicio de voz, se pasa a texto en el mismo
 * navegador (el oído local, lib/clara/oido-local.ts).
 *
 * También: qué oído se usa en cada navegador.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */

/** El silencio que cierra un turno (el mismo que el oído del navegador). */
export const SILENCIO_FIN_DE_TURNO_MS = 1200
/** Cuánta voz seguida hace falta para decir que empezó a hablar (un golpe o un «tac» no). */
export const VOZ_PARA_EMPEZAR_MS = 160
/** Un turno con menos voz que esto no se manda (una tos, un «eh»). */
export const VOZ_MINIMA_MS = 350
/** Un turno no dura más que esto: se manda lo que hay (el servidor acepta hasta 40 s). */
export const TURNO_MAXIMO_MS = 30_000
/** Escuchando sin que nadie hable, se vuelve a empezar la grabación cada tanto (no se acumula silencio). */
export const SILENCIO_PARA_REEMPEZAR_MS = 8_000
/** El volumen mínimo que cuenta como voz, por más silencioso que sea el lugar (RMS, de 0 a 1). */
export const UMBRAL_MINIMO = 0.012
/** La voz tiene que estar esta cantidad de veces por encima del ruido de fondo. */
export const VECES_EL_RUIDO = 3

export type Detector = {
  /** El ruido de fondo (RMS), que se adapta mientras nadie habla. */
  ruido: number
  /** Si la persona ya empezó a hablar en este turno. */
  hablando: boolean
  /** Cuánta voz viene sonando antes de empezar (ms): crece con la voz y baja con el silencio, sin cortarse por un respiro. */
  seguida: number
  /** La última vez que hubo voz. */
  ultimaVoz: number | null
  /** Cuándo empezó la grabación de este turno. */
  inicio: number
  /** Cuándo empezó a hablar. */
  hablaDesde: number | null
  /** Cuánta voz lleva el turno (ms). */
  vozMs: number
  /** La medida anterior (para sumar la voz). */
  antes: number
  /** Ya avisó el final de esta grabación (fin, muy largo o reempezar): no avisa más hasta `reempezar`. */
  cerrado: boolean
}

export type EventoDelTurno =
  | 'nada'
  | 'empezo' // empezó a hablar
  | 'fin' // terminó el turno: mandar el audio
  | 'muy_largo' // pasó el máximo: mandar lo que hay
  | 'reempezar' // mucho silencio sin que nadie hable: descartar y volver a grabar

export function nuevoDetector(ahora: number, ruido = UMBRAL_MINIMO / VECES_EL_RUIDO): Detector {
  return { ruido, hablando: false, seguida: 0, ultimaVoz: null, inicio: ahora, hablaDesde: null, vozMs: 0, antes: ahora, cerrado: false }
}

/**
 * El ruido de fondo nuevo: baja rápido (los silencios entre palabras lo
 * corrigen), sube lento si no hay voz y muy lento si la hay (un zumbido
 * parejo termina aprendiéndose; una voz que habla de corrido, no).
 */
function aprenderRuido(ruido: number, nivel: number, voz: boolean): number {
  if (nivel < ruido) return ruido * 0.8 + nivel * 0.2
  return voz ? ruido * 0.998 + nivel * 0.002 : ruido * 0.97 + nivel * 0.03
}

/** Si un volumen cuenta como voz con este ruido de fondo. */
export function esVoz(nivel: number, ruido: number): boolean {
  return nivel >= Math.max(UMBRAL_MINIMO, ruido * VECES_EL_RUIDO)
}

/** Una medida más del volumen (RMS, 0 a 1) en el momento `ahora` (ms). */
export function paso(d: Detector, nivel: number, ahora: number): { detector: Detector; evento: EventoDelTurno } {
  if (d.cerrado) return { detector: { ...d, antes: ahora }, evento: 'nada' }
  const dt = Math.max(0, Math.min(250, ahora - d.antes))
  const voz = esVoz(nivel, d.ruido)
  const ruido = aprenderRuido(d.ruido, nivel, voz)
  let { hablando, seguida, ultimaVoz, hablaDesde, vozMs } = d
  let evento: EventoDelTurno = 'nada'
  if (voz) {
    ultimaVoz = ahora
    if (hablando) vozMs += dt
    else {
      seguida += dt
      if (seguida >= VOZ_PARA_EMPEZAR_MS) {
        hablando = true
        hablaDesde = ahora - seguida
        vozMs = seguida
        evento = 'empezo'
      }
    }
  } else if (!hablando) {
    seguida = Math.max(0, seguida - dt)
  }
  const detector: Detector = { ...d, ruido: Math.max(1e-4, ruido), hablando, seguida, ultimaVoz, hablaDesde, vozMs, antes: ahora }
  if (evento !== 'nada') return { detector, evento }
  const cerrar = (e: EventoDelTurno) => ({ detector: { ...detector, cerrado: true }, evento: e })
  if (hablando) {
    if (hablaDesde !== null && ahora - hablaDesde >= TURNO_MAXIMO_MS) return cerrar('muy_largo')
    if (ultimaVoz !== null && ahora - ultimaVoz >= SILENCIO_FIN_DE_TURNO_MS) {
      // Muy poca voz: era un ruido. Se descarta y se sigue escuchando.
      return cerrar(vozMs >= VOZ_MINIMA_MS ? 'fin' : 'reempezar')
    }
    return { detector, evento: 'nada' }
  }
  if (ahora - d.inicio >= SILENCIO_PARA_REEMPEZAR_MS && seguida === 0) return cerrar('reempezar')
  return { detector, evento: 'nada' }
}

/** Para volver a grabar: lo aprendido del ruido se conserva. */
export function reempezar(d: Detector, ahora: number): Detector {
  return nuevoDetector(ahora, d.ruido)
}

// ---------------------------------------------------------------------------
// Qué oído usa cada navegador
// ---------------------------------------------------------------------------

export type CondicionesDelOido = {
  /** El navegador tiene SpeechRecognition (aunque no ande). */
  hayReconocimiento: boolean
  /**
   * El reconocimiento del navegador es de los que andan: Chrome, Edge y
   * Safari (ver reconocimientoConfiable). Opera, Brave, Vivaldi y otros
   * basados en Chromium lo tienen pero sin el servicio de Google detrás, y
   * Firefox no transcribe.
   */
  reconocimientoConfiable: boolean
  /** El servidor puede transcribir (GET /clara/estado). null: todavía no se sabe. */
  servidor: boolean | null
  /** El navegador puede grabar audio (MediaRecorder y getUserMedia). */
  puedeGrabar: boolean
  /** El reconocimiento del navegador falló sin arreglo en esta visita (el servicio no está o no deja). */
  navegadorNoAnda: boolean
  /** El navegador puede correr el oído local (Worker, WebAssembly y OfflineAudioContext). */
  puedeLocal: boolean
  /** El oído local no pudo prepararse en esta visita (no se bajó o el equipo no puede). */
  localNoAnda: boolean
}

export type OidoElegido = 'navegador' | 'servidor' | 'local' | 'ninguno'

/**
 * El oído de la visita: el del navegador donde anda (Chrome, Edge, Safari:
 * gratis y muestra lo que va entendiendo); en todos los demás (Firefox,
 * Opera, Brave, Vivaldi…) y donde el del navegador no anda, el del servidor
 * si tiene el servicio de voz y, si no, el local (Whisper, en el navegador:
 * 03/12/2026); «ninguno» si tampoco se puede (Clara lo dice y pide que le
 * escriban). null mientras no se sabe.
 *
 * Ivan (03/12/2026), desde Opera: «no tenemos que hacer las cosas por
 * navegador, tienen que funcionar en todos». Opera tiene SpeechRecognition
 * pero nunca devuelve nada: Clara decía «te escucho» y quedaba trancada.
 */
export function elegirOido(c: CondicionesDelOido): OidoElegido | null {
  const navegadorSirve = c.hayReconocimiento && c.reconocimientoConfiable && !c.navegadorNoAnda
  if (navegadorSirve) return 'navegador'
  if (c.servidor === null) return null
  if (!c.puedeGrabar) return 'ninguno'
  if (c.servidor) return 'servidor'
  return c.puedeLocal && !c.localNoAnda ? 'local' : 'ninguno'
}

/**
 * Los errores del reconocimiento del navegador que dicen que no va a andar en
 * esta visita: el servicio no está o no deja. «network» también, mientras no
 * haya entendido nada en la visita: es lo que dan los navegadores que tienen
 * SpeechRecognition sin el servicio detrás (Opera, Brave). Si ya entendió
 * algo, «network» es un corte de la red y se sigue con el del navegador.
 */
export function elNavegadorNoAnda(codigo: string | null, yaEntendio = false): boolean {
  if (codigo === 'service-not-allowed' || codigo === 'language-not-supported') return true
  return codigo === 'network' && !yaEntendio
}

/**
 * Si el reconocimiento de voz del navegador es de los que andan: Chrome, Edge
 * y Safari. Con las marcas del navegador (navigator.userAgentData.brands, en
 * los basados en Chromium) se sabe sin adivinar: Chrome dice «Google Chrome»
 * y Edge «Microsoft Edge»; Opera, Brave, Vivaldi o Samsung dicen otra cosa.
 * Sin marcas, por el agente. Brave copia el agente de Chrome: se lo reconoce
 * por navigator.brave.
 */
export function reconocimientoConfiable(agente: string, marcas: readonly string[] | null, esBrave: boolean): boolean {
  if (esBrave) return false
  if (marcas && marcas.length) return marcas.some(m => m === 'Google Chrome' || m === 'Microsoft Edge')
  if (/\b(OPR|OPT|OPX|Opera|Vivaldi|YaBrowser|SamsungBrowser|UCBrowser|DuckDuckGo|Brave|Whale|Firefox|FxiOS|SeaMonkey)\b/i.test(agente)) return false
  if (/\bEdg(e|A|iOS)?\//.test(agente)) return true
  if (/\b(Chrome|CriOS)\//.test(agente)) return true
  return /\bVersion\/[\d.]+.*\bSafari\//.test(agente)
}

/** Si es Firefox (por el agente del navegador). */
export function esFirefox(agente: string): boolean {
  return /\bFirefox\//.test(agente) && !/\bSeamonkey\//i.test(agente)
}
