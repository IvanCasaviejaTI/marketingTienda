/**
 * El oído local de Clara (03/12/2026): donde el navegador no transcribe
 * (Firefox) y el servidor no tiene el servicio de voz, lo que dice la
 * persona se pasa a texto dentro del navegador, con un modelo abierto de
 * reconocimiento de voz (Whisper, de OpenAI, en ONNX) que corre con
 * transformers.js en un Web Worker. Ivan: «hacelo con el modelo abierto
 * obvio». Sin cuentas ni pagos, y el audio no sale de la computadora.
 *
 * Lo que se puede probar sin navegador: qué modelo y qué archivos baja (con
 * su peso, para decirlo antes de bajar), cuánto falta bajar según lo que ya
 * está guardado, el avance de la descarga, en qué está el oído según lo que
 * avisa el worker, por qué no pudo, el audio que se le pasa (16 kHz, mono,
 * hasta 30 s) y la limpieza de lo que entendió.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */
import type { CondicionesParaArrancar } from './estado'
import type { OidoElegido } from './turno'

// ---------------------------------------------------------------------------
// El modelo
// ---------------------------------------------------------------------------

/**
 * Whisper base multilingüe, cuantizado (q8), en la revisión fija de
 * Hugging Face. Medido el 03/12/2026 con 8 frases de Clara dichas por 4
 * voces en castellano (Edge: Valentina de Uruguay, Elena y Tomás de
 * Argentina; Windows: Helena), en Firefox 161: entiende mal 17 de cada 100
 * palabras (tiny, 29) y tarda unos 3,6 s por frase en una notebook con un
 * Ryzen 5 7430U (tiny, 1,8 s); en una PC más vieja, más.
 * Tiny pesa la mitad (44 MB), pero no entiende «armame un texto para el
 * banner» ni «¿qué tareas tengo?».
 */
export const MODELO_DEL_OIDO = {
  id: 'onnx-community/whisper-base',
  revision: '27a07b4b52b3a4c5886134bb4320e93e1a4bbc7c',
} as const

/** Los archivos que baja el modelo en esa revisión, con su peso (bytes). */
export const ARCHIVOS_DEL_MODELO: ReadonlyArray<{ archivo: string; bytes: number }> = [
  { archivo: 'config.json', bytes: 2243 },
  { archivo: 'generation_config.json', bytes: 3832 },
  { archivo: 'preprocessor_config.json', bytes: 339 },
  { archivo: 'tokenizer.json', bytes: 2480466 },
  { archivo: 'tokenizer_config.json', bytes: 282682 },
  { archivo: 'onnx/encoder_model_quantized.onnx', bytes: 23201314 },
  { archivo: 'onnx/decoder_model_merged_quantized.onnx', bytes: 53693315 },
]

/**
 * El motor: ONNX Runtime para WebAssembly, sin hilos ni GPU (el de
 * onnxruntime-web que trae transformers.js). El build lo copia de
 * node_modules y la plataforma lo sirve desde el mismo sitio
 * (components/clara/motor-del-oido.ts). Si se actualiza transformers.js, la
 * prueba avisa si cambió el peso.
 */
export const MOTOR_DEL_OIDO = {
  wasm: { archivo: 'ort-wasm-simd-threaded.wasm', bytes: 14264838 },
  mjs: { archivo: 'ort-wasm-simd-threaded.mjs', bytes: 24381 },
} as const

/** La caché del navegador (Cache API) donde transformers.js guarda el modelo. */
export const CACHE_DEL_MODELO = 'transformers-cache'
/** La caché donde se guarda el motor. */
export const CACHE_DEL_MOTOR = 'clara-oido-motor'

/** La dirección de un archivo del modelo: también es su clave en la caché. */
export function urlDelArchivo(archivo: string): string {
  return `https://huggingface.co/${MODELO_DEL_OIDO.id}/resolve/${MODELO_DEL_OIDO.revision}/${archivo}`
}

/**
 * Una dirección del modelo pedida sin revisión («main»: transformers.js
 * 4.3.2 lo hace al ver si existe tokenizer_config.json), llevada a la
 * revisión fija. Las demás quedan igual.
 */
export function fijarRevision(url: string): string {
  return url.replace(`https://huggingface.co/${MODELO_DEL_OIDO.id}/resolve/main/`, urlDelArchivo(''))
}

/** Todo lo que hay que bajar la primera vez (bytes): el modelo y el motor. */
export const BYTES_TOTALES =
  ARCHIVOS_DEL_MODELO.reduce((s, a) => s + a.bytes, 0) + MOTOR_DEL_OIDO.wasm.bytes

/** Megas para decirle a la persona (redondeado, como «unos 94 MB»). */
export function megas(bytes: number): number {
  return Math.round(bytes / 1e6)
}

/**
 * Cuánto falta bajar (bytes), según las claves que ya están en la caché del
 * navegador: las del modelo son sus direcciones; la del motor, la dirección
 * del .wasm en este sitio (`urlDelMotor`). 0: ya está todo guardado.
 */
export function faltaBajar(guardadas: readonly string[], urlDelMotor: string): number {
  const hay = new Set(guardadas)
  let falta = ARCHIVOS_DEL_MODELO.reduce((s, a) => s + (hay.has(urlDelArchivo(a.archivo)) ? 0 : a.bytes), 0)
  if (!hay.has(urlDelMotor)) falta += MOTOR_DEL_OIDO.wasm.bytes
  return falta
}

// ---------------------------------------------------------------------------
// La descarga
// ---------------------------------------------------------------------------

/**
 * Si la descarga pasa este tiempo sin avanzar (la red se cayó sin cortar la
 * conexión, o el worker no cargó), no pudo bajarse: Firefox espera más de
 * 90 s sin avisar nada y quedaba «Preparando el oído…» con la barra quieta
 * (revisión del 03/12/2026). Recargando, lo intenta de nuevo. No corre
 * mientras arma el modelo («ya casi»): eso es del equipo, no de la red.
 */
export const DESCARGA_COLGADA_MS = 30_000

/** Lo que se lleva bajado de cada archivo (bytes); el total es el que se sabe de antemano. */
export type Descarga = { bajado: Record<string, number>; total: number }

export function descargaNueva(total = BYTES_TOTALES): Descarga {
  return { bajado: {}, total }
}

/**
 * Un aviso de avance de un archivo (`cargado` bytes de ese archivo). Lo que
 * se bajó nunca vuelve atrás (un aviso viejo que llega tarde no resta), un
 * archivo no cuenta más que su peso conocido y uno que no está en la lista
 * no cuenta (la barra no se pasa).
 */
export function avanzar(d: Descarga, archivo: string, cargado: number): Descarga {
  const tope = ARCHIVOS_DEL_MODELO.find(a => a.archivo === archivo)?.bytes
    ?? (archivo === MOTOR_DEL_OIDO.wasm.archivo ? MOTOR_DEL_OIDO.wasm.bytes : undefined)
  if (tope === undefined || !(cargado > 0)) return d
  const nuevo = Math.min(tope, Math.max(d.bajado[archivo] ?? 0, cargado))
  if (nuevo === (d.bajado[archivo] ?? 0)) return d
  return { ...d, bajado: { ...d.bajado, [archivo]: nuevo } }
}

/** Para mostrar: los megas bajados, los totales y el porcentaje (0 a 100, sin pasarse). */
export function avance(d: Descarga): { megasBajados: number; megasTotales: number; porcentaje: number } {
  const bajado = Math.min(d.total, Object.values(d.bajado).reduce((s, x) => s + x, 0))
  return {
    megasBajados: megas(bajado),
    megasTotales: megas(d.total),
    porcentaje: d.total > 0 ? Math.min(100, Math.floor((bajado / d.total) * 100)) : 100,
  }
}

// ---------------------------------------------------------------------------
// El worker y en qué está el oído
// ---------------------------------------------------------------------------

/** Lo que la página le pide al worker. */
export type PedidoAlOido =
  | { tipo: 'preparar'; motor: { wasm: string; mjs: string } }
  | { tipo: 'transcribir'; id: number; muestras: Float32Array }

/** Por qué no pudo prepararse: no se pudo bajar (la red) o el equipo no puede (WebAssembly, memoria). */
export type MotivoSinOido = 'descarga' | 'equipo'

/** Lo que avisa el worker. */
export type MensajeDelOido =
  | { tipo: 'progreso'; archivo: string; cargado: number }
  | { tipo: 'cargando' } // ya bajó todo: arma el modelo en memoria
  | { tipo: 'listo' }
  | { tipo: 'no_pudo'; motivo: MotivoSinOido; detalle: string }
  | { tipo: 'texto'; id: number; texto: string; ms: number }
  | { tipo: 'fallo'; id: number; detalle: string }

/** En qué está el oído local. */
export type FaseDelOido =
  | { fase: 'sin_empezar' }
  | { fase: 'bajando'; descarga: Descarga }
  | { fase: 'cargando' }
  | { fase: 'listo' }
  | { fase: 'no_pudo'; motivo: MotivoSinOido }

export const SIN_EMPEZAR: FaseDelOido = { fase: 'sin_empezar' }

/**
 * La fase después de un aviso del worker. La barra cuenta todo lo que hay
 * que tener (lo que ya estaba guardado también avisa su avance: sale de la
 * caché en un momento). Un aviso de avance atrasado no vuelve atrás («ya
 * casi», «listo»), y lo que llega después de «listo» o de «no pudo» no
 * cambia nada.
 */
export function alAvisoDelOido(f: FaseDelOido, m: MensajeDelOido): FaseDelOido {
  if (f.fase === 'listo' || f.fase === 'no_pudo') return f
  switch (m.tipo) {
    case 'progreso':
      if (f.fase === 'cargando') return f
      return { fase: 'bajando', descarga: avanzar(f.fase === 'bajando' ? f.descarga : descargaNueva(), m.archivo, m.cargado) }
    case 'cargando':
      return { fase: 'cargando' }
    case 'listo':
      return { fase: 'listo' }
    case 'no_pudo':
      return { fase: 'no_pudo', motivo: m.motivo }
    default:
      return f
  }
}

/** Si ya bajó todo (para avisar «ya casi»): lo bajado llega al total. */
export function bajoTodo(d: Descarga): boolean {
  return Object.values(d.bajado).reduce((s, x) => s + x, 0) >= d.total
}

/**
 * Lo que dice el navegador cuando falla la red: no llegó un archivo, se
 * cortó a la mitad o la CSP lo bloqueó. Firefox: «NetworkError…» y, si se
 * corta mientras baja, «Error in input stream» (transformers.js no lo
 * envuelve); Chrome: «Failed to fetch», «network error»; Safari: «Load
 * failed»; transformers.js: «Could not locate file…» o «Error (502) occurred
 * while trying to load file…»; un pedido cortado: «The operation was
 * aborted».
 */
const DE_LA_RED = /networkerror|network error|failed to fetch|load failed|could not locate file|unauthorized access|occurred while trying to load file|internal server error|no se pudo bajar|timed? ?out|offline|input stream|body ?stream|operation was aborted|signal is aborted|aborterror/i
/** Lo que dice cuando el equipo no puede: no compila el WebAssembly o falta memoria («Aborted(OOM)»). */
const DEL_EQUIPO = /oom|memory|compileerror|wasm validation|webassembly|runtimeerror|rangeerror/i

/**
 * Por qué no pudo: lo que es de la red, «descarga» (recargando lo intenta de
 * nuevo); lo que es del equipo, «equipo». Si el error no lo dice, según la
 * etapa (revisión del 03/12/2026): si todavía no había bajado todo
 * (`yaBajoTodo`, el «ya casi»), «descarga»; armando el modelo, «equipo».
 */
export function motivoDelError(detalle: string, yaBajoTodo: boolean): MotivoSinOido {
  if (DE_LA_RED.test(detalle)) return 'descarga'
  if (DEL_EQUIPO.test(detalle)) return 'equipo'
  return yaBajoTodo ? 'equipo' : 'descarga'
}

// ---------------------------------------------------------------------------
// Antes de bajar
// ---------------------------------------------------------------------------

/**
 * Si entre los dispositivos del navegador (enumerateDevices) hay una entrada
 * de audio. Con el permiso del micrófono ya dado el navegador no pregunta
 * nada, y sin esto bajaba igual los 94 MB sin un micrófono conectado
 * (revisión del 03/12/2026).
 */
export function hayEntradaDeAudio(dispositivos: ReadonlyArray<{ kind: string }>): boolean {
  return dispositivos.some(d => d.kind === 'audioinput')
}

/**
 * Lo que el saludo avisa que va a bajar (bytes; 0: no avisa nada): solo si
 * el oído es el local, todavía no está listo y falta algo, y si el micrófono
 * no está bloqueado (sin permiso no baja nada: avisaría una descarga que no
 * va a pasar).
 */
export function bajaAlSaludar(c: {
  oido: OidoElegido | null
  fase: FaseDelOido['fase']
  faltan: number | null
  microfono: CondicionesParaArrancar['microfono'] | null
}): number {
  if (c.oido !== 'local' || c.fase === 'listo' || c.microfono === 'denied') return 0
  return c.faltan ?? 0
}

// ---------------------------------------------------------------------------
// El audio y lo que entendió
// ---------------------------------------------------------------------------

/** Whisper escucha audio de 16 kHz, mono. */
export const MUESTRAS_POR_SEGUNDO_DEL_OIDO = 16_000
/** Y hasta 30 s por vez (el turno más largo también es de 30 s). */
export const SEGUNDOS_MAXIMOS_DEL_OIDO = 30

/** Cuántas muestras a 16 kHz tiene un audio de `segundos` (hasta 30 s). */
export function muestrasA16k(segundos: number): number {
  if (!(segundos > 0)) return 0
  return Math.ceil(Math.min(segundos, SEGUNDOS_MAXIMOS_DEL_OIDO) * MUESTRAS_POR_SEGUNDO_DEL_OIDO)
}

/** Varios canales a uno (el promedio), por si el remuestreo del navegador no está. */
export function aMono(canales: ReadonlyArray<ArrayLike<number>>): Float32Array {
  if (!canales.length) return new Float32Array(0)
  const largo = Math.min(...canales.map(c => c.length))
  const salida = new Float32Array(largo)
  for (let i = 0; i < largo; i++) {
    let suma = 0
    for (const c of canales) suma += c[i]
    salida[i] = suma / canales.length
  }
  return salida
}

/**
 * Lo que Whisper «oye» cuando no hay voz clara (lo aprendió de los
 * subtítulos de videos): si lo entendido es solo eso, no es un turno. Un
 * «Gracias» o un «Chau» solos no: se los pueden decir a Clara.
 */
const INVENTOS = [
  /^subt[ií]tulos? (realizados? )?(por|de) /,
  /\bamara org\b/,
  /^(muchas )?gracias por (ver|mirar)( el (video|v[ií]deo))?$/,
  /^suscr[ií]b[ea]te/,
]

/**
 * Lo que entendió, limpio: sin las marcas de sonido («[Música]», «(risas)»,
 * «♪») y sin los inventos de Whisper cuando no oye una voz clara. '' si no
 * queda nada que valga.
 */
export function limpiarLoQueEntendio(texto: string): string {
  const sinMarcas = (texto ?? '')
    .replace(/\[[^\]]*\]|\([^)]*\)|\*[^*]*\*|[♪♫]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  const comparar = sinMarcas.toLowerCase().replace(/[¡!¿?.,…]+/g, ' ').replace(/\s+/g, ' ').trim()
  if (!comparar || INVENTOS.some(re => re.test(comparar))) return ''
  return sinMarcas
}
