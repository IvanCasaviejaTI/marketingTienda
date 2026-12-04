/**
 * Clara en 3D (03/12/2026): lo que decide la cara animada y se puede probar
 * sin navegador ni three.js. Ivan: «un humano tipo juego, que se note que es
 * IA pero que tenga forma realista, full animación, diseño que imite la
 * realidad aumentada».
 *
 * - Qué gestos pone en cada estado (los 52 de ARKit que trae el avatar).
 * - Si hay audio del servidor, cuánto abre la boca según el volumen de verdad.
 * - Cuándo se usa la cara 3D y cuándo la dibujada (sin WebGL, si no carga o
 *   si el equipo es lento).
 *
 * La boca por sílaba está en lib/clara/boca3d.ts (y las sílabas en
 * silabas.ts); el parpadeo, la mirada y los gestos de la cabeza, en vida.ts;
 * la captura de movimiento del cuerpo, en captura.ts.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`. La escena (three.js) está en components/clara/escena3d.ts.
 */
import type { Cara, EstadoClara } from './estado'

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

/** Con movimiento reducido, mientras habla, la boca queda entreabierta y quieta. */
export const BOCA_QUIETA_3D: Gestos = { viseme_E: 0.3 }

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

// ---------------------------------------------------------------------------
// El modo diagnóstico (/clara?diagnostico=1)
// ---------------------------------------------------------------------------

/** Cuántos cuadros recuerda el diagnóstico (los últimos ~5 s a 60 por segundo). */
export const CUADROS_DEL_DIAGNOSTICO = 300
/** Un cuadro de esto o más no es de la animación: la pestaña estuvo oculta o la compu, dormida. */
export const CUADRO_FUERA_MS = 1000

export type ResumenDelDiagnostico = { cuadrosPorSegundo: number; p99: number; cortes: number; largos: number }

/**
 * Lo que cuenta el modo diagnóstico: los cuadros por segundo, el peor de cada
 * 100 (p99), los cortes (cuadros de más de 50 ms) y los cuadros largos que ve
 * el navegador (LoAF). Sirve para decidir con Ivan si el problema es la
 * máquina o la animación, así que cuenta solo lo que es de la animación
 * (revisión del 03/12/2026): ni la carga, ni el hueco de cambiar de pestaña o
 * de ventana (al volver empieza de cero), ni un cuadro de un segundo o más.
 * Los cuadros por segundo son los cuadros contados sobre el tiempo que
 * tardaron (antes, un solo hueco de 4 s hundía el promedio a 30).
 */
export class CuadrosDelDiagnostico {
  private duraciones = new Float32Array(CUADROS_DEL_DIAGNOSTICO)
  private n = 0
  private cortes = 0
  private largos = 0
  /** Desde cuándo se cuenta (el reloj de la página, ms). */
  private desde: number

  constructor(ahora: number, esperaMs = MEDIR_DESDE_MS) {
    this.desde = ahora + esperaMs
  }

  /** Un cuadro que tardó `ms` y terminó en `ahora`; `visible`: si la página se ve. */
  cuadro(ms: number, ahora: number, visible: boolean): void {
    if (!visible || ahora < this.desde || !(ms > 0) || ms >= CUADRO_FUERA_MS) return
    this.duraciones[this.n++ % this.duraciones.length] = ms
    if (ms > CUADRO_TRABADO_MS) this.cortes++
  }

  /** Un cuadro largo que vio el navegador (LoAF), que empezó en `inicio`: cuenta si es de la animación. */
  cuadroLargo(inicio: number): void {
    if (inicio >= this.desde) this.largos++
  }

  /** La página se ocultó o volvió a verse: se empieza de cero (y se esperan unos cuadros). */
  volver(ahora: number, esperaMs = MEDIR_DESDE_MS): void {
    this.n = 0
    this.cortes = 0
    this.largos = 0
    this.desde = ahora + esperaMs
  }

  /** Lo que se muestra, o null si todavía no hay cuadros contados. */
  resumen(): ResumenDelDiagnostico | null {
    const m = Math.min(this.n, this.duraciones.length)
    if (!m) return null
    const v = Array.from(this.duraciones.subarray(0, m)).sort((a, b) => a - b)
    const total = v.reduce((s, x) => s + x, 0)
    return { cuadrosPorSegundo: (m * 1000) / total, p99: v[Math.min(m - 1, Math.floor(m * 0.99))], cortes: this.cortes, largos: this.largos }
  }
}

/** Por qué se dejó la cara 3D (para el log de la consola y las pruebas). */
export type MotivoDeRespaldo = 'sin_webgl' | 'no_cargo' | 'lenta' | 'error'
