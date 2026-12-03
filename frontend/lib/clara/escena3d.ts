/**
 * Clara en 3D (03/12/2026): lo que decide la cara animada y se puede probar
 * sin navegador ni three.js. Ivan: «un humano tipo juego, que se note que es
 * IA pero que tenga forma realista, full animación, diseño que imite la
 * realidad aumentada».
 *
 * - Qué gestos pone en cada estado (los 52 de ARKit que trae el avatar).
 * - La boca: la misma línea de visemas que mueve la cara dibujada
 *   (lib/clara/visemas.ts), pasada a los 15 visemas de Oculus del avatar,
 *   con un fundido entre uno y otro y, si hay audio del servidor, abriendo
 *   más o menos según el volumen de verdad.
 * - El parpadeo, las miradas chicas y los movimientos de la cabeza: todo sale
 *   del tiempo, así una captura puede congelar un instante exacto.
 * - Cuándo se usa la cara 3D y cuándo la dibujada (sin WebGL, si no carga o
 *   si el equipo es lento).
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`. La escena (three.js) está en components/clara/escena3d.ts.
 */
import type { Cara, EstadoClara } from './estado'
import type { Tramo, Visema } from './visemas'

/** Una curva suave de 0 a 1 entre `a` y `b`. */
export function suave(a: number, b: number, x: number): number {
  if (a === b) return x < a ? 0 : 1
  const t = Math.min(1, Math.max(0, (x - a) / (b - a)))
  return t * t * (3 - 2 * t)
}

/** Un número «al azar» pero fijo para cada n (entre 0 y 1). */
export function azarFijo(n: number): number {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453
  return x - Math.floor(x)
}

// ---------------------------------------------------------------------------
// Los gestos (ARKit)
// ---------------------------------------------------------------------------

export type Gestos = Record<string, number>

/**
 * Lo que pone la cara en cada estado, con los nombres de ARKit. Gestos
 * chicos: con más de 0,4 la cara del avatar se deforma y deja de parecer
 * real.
 */
export const GESTOS: Record<Cara, Gestos> = {
  // Atenta y cálida: una sonrisa suave.
  inicio: { mouthSmileLeft: 0.2, mouthSmileRight: 0.2 },
  // Escucha: las cejas un poco arriba, los ojos bien abiertos y una sonrisa cerrada.
  escuchando: {
    browInnerUp: 0.22, browOuterUpLeft: 0.16, browOuterUpRight: 0.16, mouthSmileLeft: 0.34, mouthSmileRight: 0.34,
    cheekSquintLeft: 0.14, cheekSquintRight: 0.14, eyeWideLeft: 0.06, eyeWideRight: 0.06,
  },
  // Piensa: una ceja más arriba que la otra, los labios apretados hacia un costado.
  pensando: {
    browOuterUpLeft: 0.5, browInnerUp: 0.18, browDownRight: 0.22, mouthPressLeft: 0.3, mouthPressRight: 0.3,
    mouthLeft: 0.34, eyeSquintLeft: 0.16, eyeSquintRight: 0.22, mouthRollLower: 0.12,
  },
  // Habla: tranquila, con una sonrisa chica (la boca la llevan los visemas).
  hablando: { mouthSmileLeft: 0.16, mouthSmileRight: 0.16, browInnerUp: 0.06 },
  // Preocupada: las cejas juntas y arriba por dentro.
  error: {
    browInnerUp: 0.45, browDownLeft: 0.12, browDownRight: 0.12, mouthFrownLeft: 0.22, mouthFrownRight: 0.22,
    mouthPucker: 0.08,
  },
  // Descansando: los ojos entrecerrados y tranquila.
  descansando: { eyeBlinkLeft: 0.45, eyeBlinkRight: 0.45, mouthSmileLeft: 0.18, mouthSmileRight: 0.18 },
}

/** Cuánto caen los párpados en cada cara (el parpadeo se suma encima). */
export const PARPADO: Record<Cara, number> = {
  inicio: 0.05, escuchando: 0.02, pensando: 0.12, hablando: 0.05, error: 0.08, descansando: 0.45,
}

// ---------------------------------------------------------------------------
// La boca
// ---------------------------------------------------------------------------

/** Nuestro visema → el de Oculus (los que trae el avatar). Las consonantes se afinan con la letra. */
export const VISEMA_OCULUS: Record<Visema, string> = {
  reposo: 'viseme_sil', pausa: 'viseme_sil', cerrada: 'viseme_PP', f: 'viseme_FF',
  a: 'viseme_aa', e: 'viseme_E', i: 'viseme_I', o: 'viseme_O', u: 'viseme_U', consonante: 'viseme_DD',
}

const POR_CONSONANTE: Record<string, string> = {
  s: 'viseme_SS', z: 'viseme_SS', c: 'viseme_SS', x: 'viseme_SS',
  n: 'viseme_nn', ñ: 'viseme_nn', l: 'viseme_nn',
  r: 'viseme_RR', t: 'viseme_DD', d: 'viseme_DD',
  k: 'viseme_kk', g: 'viseme_kk', j: 'viseme_kk', q: 'viseme_kk',
  y: 'viseme_CH', ll: 'viseme_CH',
}

/** Cuánto se marca cada visema (con 1 el avatar exagera). */
export const FUERZA_VISEMA: Record<string, number> = {
  viseme_aa: 0.62, viseme_O: 0.6, viseme_E: 0.55, viseme_I: 0.5, viseme_U: 0.58, viseme_PP: 0.9, viseme_FF: 0.7,
}
const FUERZA_POR_DEFECTO = 0.45
/** Cuánto baja la mandíbula con las vocales abiertas. */
export const MANDIBULA: Record<string, number> = { viseme_aa: 0.1, viseme_O: 0.08, viseme_E: 0.05, viseme_U: 0.03 }

/** El visema de Oculus de un tramo; `texto` es la frase (para saber la letra de una consonante). */
export function visemaOculus(tramo: Tramo, texto?: string): string {
  if (tramo.visema !== 'consonante') return VISEMA_OCULUS[tramo.visema]
  const letra = (texto?.[tramo.indice] ?? '').toLowerCase()
  return POR_CONSONANTE[letra] ?? 'viseme_DD'
}

/** Cuánto dura el fundido entre un visema y el siguiente (coarticulación), en ms. */
export const FUNDIDO_MS = 70

/** El tramo en el milisegundo `ms`, o -1 antes de empezar y después de terminar. */
export function tramoEn(linea: Tramo[], ms: number): number {
  if (!linea.length || ms < 0 || ms >= linea[linea.length - 1].hasta) return -1
  let lo = 0
  let hi = linea.length - 1
  while (lo < hi) {
    const medio = (lo + hi) >> 1
    if (linea[medio].hasta <= ms) lo = medio + 1
    else hi = medio
  }
  return lo
}

/**
 * Cuánto abre la boca según el volumen del audio (0 a 1): en silencio se
 * cierra aunque la línea diga otra cosa, y con la voz fuerte marca más. Sin
 * audio (la voz del navegador), 1.
 */
export function factorDeVolumen(nivel: number | null | undefined): number {
  if (nivel === null || nivel === undefined || !Number.isFinite(nivel)) return 1
  const n = Math.min(1, Math.max(0, nivel))
  return n < 0.06 ? n / 0.06 * 0.25 : Math.min(1.15, 0.25 + n * 1.1)
}

/**
 * Los visemas de Oculus en el ms `ms` de la frase, con el fundido con el
 * anterior y el siguiente, y la mandíbula. `nivel`: el volumen del audio en
 * ese momento (0 a 1), si se sabe.
 */
export function pesosDeBoca(linea: Tramo[], ms: number, texto?: string, nivel?: number | null): { pesos: Gestos; mandibula: number } {
  const pesos: Gestos = {}
  let mandibula = 0
  const i = tramoEn(linea, ms)
  if (i < 0) return { pesos, mandibula }
  const volumen = factorDeVolumen(nivel)
  for (const j of [i - 1, i, i + 1]) {
    const tramo = linea[j]
    if (!tramo) continue
    const v = visemaOculus(tramo, texto)
    if (v === 'viseme_sil') continue
    const entra = suave(tramo.desde - FUNDIDO_MS, tramo.desde + 25, ms)
    const sale = 1 - suave(tramo.hasta - 25, tramo.hasta + FUNDIDO_MS, ms)
    const w = Math.min(entra, sale) * (FUERZA_VISEMA[v] ?? FUERZA_POR_DEFECTO) * volumen
    if (w <= 0) continue
    pesos[v] = Math.max(pesos[v] ?? 0, w)
    mandibula = Math.max(mandibula, w * (MANDIBULA[v] ?? 0))
  }
  return { pesos, mandibula }
}

/** Con movimiento reducido, mientras habla, la boca queda entreabierta y quieta. */
export const BOCA_QUIETA_3D: Gestos = { viseme_E: 0.3 }

// ---------------------------------------------------------------------------
// El parpadeo, la mirada y la cabeza
// ---------------------------------------------------------------------------

/** El parpadeo en el segundo `t`: 0 abierto, 1 cerrado. Cada 2,5 a 6 s, a veces doble. */
export function parpadeo(t: number): number {
  let inicio = 0.8
  let k = 0
  while (inicio + 0.35 < t) {
    inicio += 2.5 + azarFijo(k) * 3.5
    k++
  }
  const ver = (t0: number) => {
    const x = t - t0
    if (x < 0 || x > 0.24) return 0
    return x < 0.07 ? x / 0.07 : x < 0.1 ? 1 : 1 - (x - 0.1) / 0.14
  }
  const anterior = k > 0 ? inicio - (2.5 + azarFijo(k - 1) * 3.5) : -9
  return Math.max(ver(inicio), ver(anterior), azarFijo(k + 50) > 0.8 ? ver(inicio + 0.32) : 0)
}

/** Las miradas chicas (sacadas): cada 0,7 a 2,4 s la mirada salta un poquito. Radianes [x, y]. */
export function sacada(t: number): [number, number] {
  let inicio = 0
  let k = 0
  for (;;) {
    const dura = 0.7 + azarFijo(k + 200) * 1.7
    if (inicio + dura > t) break
    inicio += dura
    k++
  }
  return [(azarFijo(k + 400) - 0.5) * 0.06, (azarFijo(k + 600) - 0.5) * 0.035]
}

/** Hacia dónde va la cabeza y los ojos (radianes) y cuánto respira (-1 a 1). */
export type Pose = { cabeceo: number; giro: number; inclinacion: number; ojoX: number; ojoY: number; respiracion: number; mirarFijo: boolean }

/**
 * La pose en el segundo `t`: movimientos chicos de cabeza, la respiración y
 * las miradas; escuchando inclina la cabeza, pensando mira arriba al costado,
 * hablando acompaña con la cabeza. Con movimiento reducido, quieta (solo la
 * inclinación de cada estado).
 */
export function poseEn(t: number, cara: Cara, apertura: number, reducido: boolean): Pose {
  const m = reducido ? 0 : 1
  const respiracion = reducido ? 0 : Math.sin(t * Math.PI * 2 / 4.6)
  let giro = m * (0.035 * Math.sin(t * 0.31) + 0.018 * Math.sin(t * 0.73 + 1.3))
  let cabeceo = m * (0.018 * Math.sin(t * 0.41 + 0.5) + 0.01 * Math.sin(t * 1.1)) - 0.015 * respiracion * m
  let inclinacion = m * 0.014 * Math.sin(t * 0.27 + 2)
  let [ojoX, ojoY] = reducido ? [0, 0] : sacada(t)
  let mirarFijo = false
  if (cara === 'escuchando') {
    inclinacion += -0.07
    cabeceo += -0.02 + m * 0.015 * Math.max(0, Math.sin(t * 1.6))
  } else if (cara === 'pensando') {
    giro += 0.07
    cabeceo += -0.05
    inclinacion += 0.045
    ojoX = 0.24 + ojoX * 0.3
    ojoY = -0.2 + ojoY * 0.3
    mirarFijo = true
  } else if (cara === 'hablando') {
    cabeceo += m * apertura * 0.12
    giro += m * 0.02 * Math.sin(t * 0.9)
  } else if (cara === 'error') {
    cabeceo += 0.03
    inclinacion += 0.02
  } else if (cara === 'descansando') {
    cabeceo += 0.06
    inclinacion += 0.03
  }
  return { cabeceo, giro, inclinacion, ojoX, ojoY, respiracion, mirarFijo }
}

// ---------------------------------------------------------------------------
// La realidad aumentada
// ---------------------------------------------------------------------------

/** El color de cada estado: el borde de la piel, el polvo de luz y el marco. */
export const COLOR_DE_ESTADO: Record<EstadoClara, string> = {
  inicio: '#94a3b8',
  en_pausa: '#94a3b8',
  sin_oido: '#94a3b8',
  descansando: '#64748b',
  escuchando: '#22d3ee',
  pensando: '#a78bfa',
  hablando: '#5eead4',
}

// ---------------------------------------------------------------------------
// Cuándo la cara 3D y cuándo la dibujada
// ---------------------------------------------------------------------------

/** Si el equipo fue lento hace menos de esto, va directo la cara dibujada. */
export const RECORDAR_LENTA_MS = 3 * 24 * 60 * 60 * 1000

/**
 * Qué cara se intenta al entrar: la 3D si hay WebGL 2 y el equipo no fue
 * lento hace poco. (Con movimiento reducido también la 3D, pero quieta.)
 */
export function caraAlEntrar(c: { webgl2: boolean; lentaEn: number | null; ahora: number }): '3d' | 'svg' {
  if (!c.webgl2) return 'svg'
  if (c.lentaEn !== null && c.ahora - c.lentaEn >= 0 && c.ahora - c.lentaEn < RECORDAR_LENTA_MS) return 'svg'
  return '3d'
}

/** Los primeros cuadros no cuentan (se están compilando los shaders). */
export const MEDIR_DESDE_MS = 600
/** Cuánto se mide. */
export const MEDIR_DURANTE_MS = 2500
/** Por debajo de esto se baja la calidad, y si sigue, la cara dibujada. */
export const CUADROS_MINIMOS = 24

/** Los cuadros por segundo de una tanda de duraciones de cuadro (ms), por la mediana. */
export function cuadrosPorSegundo(duraciones: number[]): number {
  const validas = duraciones.filter(d => Number.isFinite(d) && d > 0).sort((a, b) => a - b)
  if (!validas.length) return 0
  const mediana = validas[Math.floor(validas.length / 2)]
  return 1000 / mediana
}

/** Un cuadro que tarda más que esto se ve como un corte. */
export const CUADRO_TRABADO_MS = 50
/** Si más de esta parte del tiempo se va en cuadros trabados, la animación se traba. */
export const TRABA_MAXIMA = 0.2

/**
 * Si la animación se traba aunque la mayoría de los cuadros salgan bien: la
 * mediana no ve los cortes sueltos de 100 o 300 ms, que son lo que se nota
 * («los movimientos están trancados», Ivan, 03/12/2026).
 */
export function seTraba(duraciones: number[]): boolean {
  const validas = duraciones.filter(d => Number.isFinite(d) && d > 0)
  const total = validas.reduce((s, d) => s + d, 0)
  if (total <= 0) return false
  const trabado = validas.filter(d => d > CUADRO_TRABADO_MS).reduce((s, d) => s + d, 0)
  return trabado / total > TRABA_MAXIMA
}

/**
 * Qué hacer después de medir: seguir; con calidad alta y lenta o trabada,
 * bajar la calidad (sin sombras, menos píxeles) y volver a medir; con calidad
 * baja y lenta o trabada, la cara dibujada. Con muy pocos cuadros (la pestaña
 * estuvo oculta), se vuelve a medir.
 */
export function trasMedir(duraciones: number[], calidad: 'alta' | 'baja'): 'seguir' | 'bajar' | 'svg' | 'medir_de_nuevo' {
  if (duraciones.length < 10) return 'medir_de_nuevo'
  if (cuadrosPorSegundo(duraciones) >= CUADROS_MINIMOS && !seTraba(duraciones)) return 'seguir'
  return calidad === 'alta' ? 'bajar' : 'svg'
}

/** Después de la primera medición se sigue midiendo toda la visita, en tandas de esto. */
export const MEDIR_SIEMPRE_MS = 5000
/** Cuántas tandas malas seguidas hacen falta para bajar la calidad o pasar a la cara dibujada. */
export const TANDAS_MALAS_PARA_ACTUAR = 2

/** Por qué se dejó la cara 3D (para el log de la consola y las pruebas). */
export type MotivoDeRespaldo = 'sin_webgl' | 'no_cargo' | 'lenta' | 'error'
