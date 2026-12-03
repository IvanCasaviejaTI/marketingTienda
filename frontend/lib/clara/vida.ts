/**
 * La «vida» de la cara de Clara (03/12/2026): lo que la hace parecer una
 * persona y no un maniquí, encima de la captura de movimiento del cuerpo.
 *
 * Ivan: «no se ve que mueva la cara». Medido: la cabeza se movía unos 2° a
 * 1°/s; una persona hablando mueve la cabeza 5 a 9° a 6-9°/s (Busso et al.
 * 2007) y la acompaña con la voz. Acá, todo chico y con motivo:
 *
 * - Asiente apenas (2-3°) en la tónica de las palabras con peso, no en cada
 *   sílaba (eso se lee como un tic), y un poco más al cerrar la oración.
 * - En las preguntas ladea la cabeza y sube las cejas; en algunos énfasis,
 *   también las cejas (la cabeza y las cejas llevan la entonación).
 * - Parpadea más hablando (unas 20-25 por minuto) que en reposo, y casi
 *   siempre justo después de una coma o un punto (Hömke et al. 2017).
 * - La mirada salta en pasos chicos (sacadas): hablando, más seguido y a
 *   veces mira de costado al arrancar una frase; escuchando, sostiene la
 *   mirada.
 * - Escuchando asiente cada tanto («te sigo»).
 * - Respira, y unos gestos mínimos (hoyuelos, labios, mejillas) cambian de a
 *   ratos: la cara nunca queda congelada.
 * - Un ruido suave (no dos senos que se repiten) en la cabeza.
 *
 * Todo con un azar con semilla: la misma semilla da la misma animación (las
 * capturas se pueden repetir). Con movimiento reducido, quieta.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:clara`.
 */
import type { Cara } from './estado'
import type { PlanDeBoca } from './boca3d'

// ---------------------------------------------------------------------------
// Resortes y ruido
// ---------------------------------------------------------------------------

/**
 * Un resorte críticamente amortiguado (Holden, «Spring-It-On»): lleva `x[i]`
 * hacia `meta` acelerando y frenando sin pasarse, guardando la velocidad en
 * `v[i]`. Exacto con cualquier dt (a 30, 60 o 144 cuadros se ve igual).
 * `semivida`: en cuánto se recorre la mitad del camino (s).
 */
export function resorte(x: Float32Array | number[], v: Float32Array | number[], i: number, meta: number, semivida: number, dt: number): void {
  const y = (2 * Math.LN2) / Math.max(1e-4, semivida)
  const j0 = x[i] - meta
  const j1 = v[i] + j0 * y
  const yd = y * dt
  const e = 1 / (1 + yd + 0.48 * yd * yd + 0.235 * yd * yd * yd)
  x[i] = e * (j0 + j1 * dt) + meta
  v[i] = e * (v[i] - j1 * yd)
}

function hash(n: number): number {
  const x = Math.sin(n * 127.1 + 311.7) * 43758.5453
  return x - Math.floor(x)
}

/** Ruido suave de gradiente (1D), entre -1 y 1, con semilla. */
export function ruido(t: number, semilla: number): number {
  const i = Math.floor(t)
  const f = t - i
  const g0 = hash(i + semilla * 71.3) * 2 - 1
  const g1 = hash(i + 1 + semilla * 71.3) * 2 - 1
  const u = f * f * f * (f * (f * 6 - 15) + 10)
  return 2 * (g0 * f * (1 - u) + g1 * (f - 1) * u)
}

/** Ruido de tres octavas (fBm), entre -1 y 1 aproximadamente. */
export function fbm(t: number, semilla: number): number {
  return 0.62 * ruido(t, semilla) + 0.28 * ruido(t * 2.07 + 13.1, semilla + 1) + 0.1 * ruido(t * 4.31 + 29.7, semilla + 2)
}

/** Un azar con semilla (mulberry32), entre 0 y 1. */
export function azarConSemilla(semilla: number): () => number {
  let a = semilla >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function suave01(x: number): number {
  const t = x < 0 ? 0 : x > 1 ? 1 : x
  return t * t * (3 - 2 * t)
}

/** Sube en `sube` s, se sostiene hasta `dura - baja` y baja en `baja` s (0 fuera). */
export function campana(x: number, sube: number, dura: number, baja: number): number {
  if (x <= 0 || x >= dura) return 0
  if (x < sube) return suave01(x / sube)
  if (x > dura - baja) return suave01((dura - x) / baja)
  return 1
}

/** El parpadeo: cierra en 75 ms, queda cerrado 30 ms y abre en 155 ms (abrir es más lento). */
export const DURA_PARPADEO = 0.26
export function curvaDeParpadeo(x: number): number {
  if (x <= 0 || x >= DURA_PARPADEO) return 0
  if (x < 0.075) return suave01(x / 0.075)
  if (x < 0.105) return 1
  return 1 - suave01((x - 0.105) / 0.155)
}

// ---------------------------------------------------------------------------
// La vida de la cara
// ---------------------------------------------------------------------------

/** Los gestos mínimos que cambian de a ratos (nombres de ARKit). */
export const MICROGESTOS = [
  'mouthDimpleLeft', 'mouthDimpleRight', 'mouthPressLeft', 'mouthPressRight', 'browInnerUp',
  'cheekSquintLeft', 'cheekSquintRight', 'mouthShrugUpper',
] as const

/** Lo que la vida le pide a la escena en este cuadro (radianes y pesos de 0 a 1). */
export type Senales = {
  /** Cabeza (se suma a la captura de movimiento): adelante/atrás, a los costados, ladeada. */
  cabeceo: number
  giro: number
  inclinacion: number
  /** Hacia dónde miran los ojos (sin contar la compensación de la cabeza). */
  ojoX: number
  ojoY: number
  /** Si mira a un punto fijo (pensando) en vez de a quien habla. */
  mirarFijo: boolean
  /** 0 abierto, 1 cerrado. */
  parpadeo: number
  /** Cuánto suben las cejas además del gesto de la cara. */
  cejas: number
  /** Una sonrisa chica de más (al cerrar una oración). */
  sonrisa: number
  /** -1 a 1. */
  respiracion: number
  /** Los microgestos (en el orden de MICROGESTOS). */
  micro: Float32Array
}

export function senalesNuevas(): Senales {
  return {
    cabeceo: 0, giro: 0, inclinacion: 0, ojoX: 0, ojoY: 0, mirarFijo: false, parpadeo: 0, cejas: 0, sonrisa: 0,
    respiracion: 0, micro: new Float32Array(MICROGESTOS.length),
  }
}

export type EntradaDeVida = {
  cara: Cara
  /** Si la voz está sonando. */
  hablando: boolean
  /** La frase que suena y en qué ms va la boca (null entre frases). */
  plan: PlanDeBoca | null
  msBoca: number | null
  reducido: boolean
}

/** La postura de cada cara (rad): escuchando ladea la cabeza, pensando mira arriba al costado… */
export const POSTURA: Record<Cara, { cabeceo: number; giro: number; inclinacion: number; ojoX: number; ojoY: number; fijo: boolean }> = {
  inicio: { cabeceo: 0, giro: 0, inclinacion: 0, ojoX: 0, ojoY: 0, fijo: false },
  escuchando: { cabeceo: -0.02, giro: 0, inclinacion: -0.07, ojoX: 0, ojoY: 0, fijo: false },
  pensando: { cabeceo: -0.05, giro: 0.07, inclinacion: 0.045, ojoX: 0.24, ojoY: -0.2, fijo: true },
  hablando: { cabeceo: 0, giro: 0, inclinacion: 0, ojoX: 0, ojoY: 0, fijo: false },
  error: { cabeceo: 0.03, giro: 0, inclinacion: 0.02, ojoX: 0, ojoY: 0, fijo: false },
  descansando: { cabeceo: 0.06, giro: 0, inclinacion: 0.03, ojoX: 0, ojoY: 0.05, fijo: false },
}

/** Los gestos de la cabeza: asentir, el cierre de una oración y ladear (pregunta). */
const ASENTIR = 0
const CIERRE = 1
const LADEAR = 2
const GOLPES = 6

/** Tiempo mínimo entre dos asentidas (s): más seguido parece un tic. */
export const ENTRE_ASENTIDAS = 0.75

/** El ruido de la cabeza en cada cara (rad): una textura, la captura de movimiento hace el resto. */
const RUIDO: Record<Cara, number> = { inicio: 0.012, escuchando: 0.011, pensando: 0.008, hablando: 0.014, error: 0.01, descansando: 0.006 }

export class Vida {
  private azar: () => number
  private fase = 0
  // El parpadeo.
  private proximoParpadeo = 1.2
  private parpadeoDesde = -10
  private doble = false
  private parpadeoPedido = -1
  // La mirada.
  private proximaSacada = 0
  private miradaX = 0
  private miradaY = 0
  private desvioHasta = -1
  private desvioX = 0
  private desvioY = 0
  // Los gestos de la cabeza (un anillo de GOLPES).
  private golpeDesde = new Float64Array(GOLPES).fill(-10)
  private golpeAmp = new Float32Array(GOLPES)
  private golpeTipo = new Uint8Array(GOLPES)
  private golpeSiguiente = 0
  private ultimaAsentida = -10
  private proximaEscucha = 3
  // Cejas y sonrisa.
  private cejasDesde = -10
  private cejasAmp = 0
  private cejasDura = 0.4
  private sonrisaDesde = -10
  // La frase.
  private planVisto: PlanDeBoca | null = null
  private msPrevio = -Infinity
  // Los microgestos.
  private proximoMicro = 1.5
  private microMeta = new Float32Array(MICROGESTOS.length)

  constructor(semilla = 1) {
    this.azar = azarConSemilla(semilla)
  }

  private golpe(t: number, tipo: number, amp: number) {
    const i = this.golpeSiguiente
    this.golpeSiguiente = (i + 1) % GOLPES
    this.golpeDesde[i] = t
    this.golpeAmp[i] = amp
    this.golpeTipo[i] = tipo
  }

  private cejasArriba(t: number, amp: number, dura: number) {
    this.cejasDesde = t
    this.cejasAmp = amp
    this.cejasDura = dura
  }

  /** Parpadea ahora (si no parpadeó hace menos de 1 s) y elige cuándo toca el próximo al azar. */
  private parpadear(t: number, minimo: number, rango: number) {
    if (t - this.parpadeoDesde < 1) return
    this.parpadeoDesde = t
    this.doble = this.azar() < 0.15
    this.proximoParpadeo = t + minimo + rango * this.azar()
  }

  /** Avanza al segundo `t` (`dt` desde el anterior) y escribe lo que pide la cara en `s`. */
  paso(t: number, dt: number, e: EntradaDeVida, s: Senales): void {
    const postura = POSTURA[e.cara]
    if (e.reducido) {
      s.cabeceo = postura.cabeceo
      s.giro = postura.giro
      s.inclinacion = postura.inclinacion
      s.ojoX = postura.ojoX
      s.ojoY = postura.ojoY
      s.mirarFijo = postura.fijo
      s.parpadeo = 0
      s.cejas = 0
      s.sonrisa = 0
      s.respiracion = 0
      s.micro.fill(0)
      return
    }
    const az = this.azar
    const hablando = e.hablando && e.cara === 'hablando'
    const escuchando = e.cara === 'escuchando'

    // La respiración: unas 13 por minuto, con el ritmo apenas variable.
    this.fase += dt * 2 * Math.PI / (4.6 + 0.6 * ruido(t * 0.07, 9))
    if (this.fase > 2 * Math.PI) this.fase -= 2 * Math.PI
    s.respiracion = Math.sin(this.fase)

    // Lo que pasa en la frase: énfasis, comas y puntos, preguntas.
    if (e.plan !== this.planVisto) {
      this.planVisto = e.plan
      this.msPrevio = -Infinity
      // Al arrancar una frase, a veces mira un momento al costado (como quien ordena lo que va a decir).
      if (e.plan && hablando && az() < 0.35) {
        this.desvioHasta = t + 0.45 + 0.4 * az()
        this.desvioX = (az() < 0.5 ? -1 : 1) * (0.07 + 0.05 * az())
        this.desvioY = -0.02 - 0.03 * az()
      }
    }
    if (e.plan && e.msBoca !== null) {
      const ms = e.msBoca
      const plan = e.plan
      for (let i = 0; i < plan.enfasis.length; i++) {
        const te = plan.enfasis[i]
        if (te > this.msPrevio && te <= ms && t - this.ultimaAsentida > ENTRE_ASENTIDAS) {
          this.ultimaAsentida = t
          this.golpe(t, ASENTIR, 0.03 + 0.018 * az())
          if (az() < 0.4) this.cejasArriba(t, 0.22 + 0.12 * az(), 0.38)
        }
      }
      for (let i = 0; i < plan.cortes.length; i++) {
        const c = plan.cortes[i]
        if (c.ms > this.msPrevio && c.ms <= ms) {
          if (az() < (c.fin ? 0.65 : 0.35)) this.parpadeoPedido = t + 0.1 + 0.12 * az()
          if (c.fin) {
            this.golpe(t, CIERRE, 0.03 + 0.012 * az())
            this.sonrisaDesde = t
          }
        }
      }
      for (let i = 0; i < plan.preguntas.length; i++) {
        const p = plan.preguntas[i]
        if (p > this.msPrevio && p <= ms) {
          this.cejasArriba(t, 0.4, 0.75)
          this.golpe(t, LADEAR, 0.05)
        }
      }
      this.msPrevio = ms
    }

    // Escuchando, asiente cada tanto.
    if (escuchando) {
      if (t >= this.proximaEscucha) {
        this.golpe(t, ASENTIR, 0.022 + 0.012 * az())
        this.proximaEscucha = t + 3.5 + 4 * az()
      }
    } else if (this.proximaEscucha < t + 2.5) this.proximaEscucha = t + 2.5

    // El parpadeo: al azar (más seguido hablando) y después de las comas y los puntos.
    // Con el azar solo, unas 17 por minuto hablando y 14 en espera; con las pausas de la frase, más.
    const minimo = hablando ? 2.2 : escuchando ? 2.4 : 2.8
    const rango = hablando ? 2.6 : escuchando ? 2.8 : 3.6
    if (this.parpadeoPedido > 0 && t >= this.parpadeoPedido) {
      this.parpadear(t, minimo, rango)
      this.parpadeoPedido = -1
    }
    if (t >= this.proximoParpadeo) this.parpadear(t, minimo, rango)
    const x = t - this.parpadeoDesde
    s.parpadeo = Math.max(curvaDeParpadeo(x), this.doble ? curvaDeParpadeo(x - 0.3) : 0)

    // La mirada.
    if (t >= this.proximaSacada) {
      const ax = hablando ? 0.03 : escuchando ? 0.016 : 0.035
      const ay = hablando ? 0.018 : escuchando ? 0.01 : 0.02
      this.miradaX = (az() * 2 - 1) * ax
      this.miradaY = (az() * 2 - 1) * ay
      this.proximaSacada = t + (hablando ? 0.5 + 1.3 * az() : escuchando ? 1.2 + 2 * az() : 0.8 + 1.8 * az())
    }
    const desvio = t < this.desvioHasta
    s.mirarFijo = postura.fijo
    s.ojoX = postura.ojoX + (postura.fijo ? this.miradaX * 0.3 : desvio ? this.desvioX : this.miradaX)
    s.ojoY = postura.ojoY + (postura.fijo ? this.miradaY * 0.3 : desvio ? this.desvioY : this.miradaY)

    // La cabeza: la postura, un ruido suave y los gestos.
    const a = RUIDO[e.cara]
    let cabeceo = postura.cabeceo + a * fbm(t * 0.42, 1) - 0.012 * s.respiracion
    let giro = postura.giro + a * 1.3 * fbm(t * 0.33, 2)
    let inclinacion = postura.inclinacion + a * 0.8 * fbm(t * 0.37, 3)
    for (let i = 0; i < GOLPES; i++) {
      const dx = t - this.golpeDesde[i]
      if (dx <= 0 || dx > 1.2) continue
      const amp = this.golpeAmp[i]
      const tipo = this.golpeTipo[i]
      if (tipo === ASENTIR) cabeceo += amp * campana(dx, 0.13, 0.5, 0.34)
      else if (tipo === CIERRE) cabeceo += amp * campana(dx, 0.2, 0.75, 0.45)
      else {
        const b = campana(dx, 0.25, 1.15, 0.5)
        inclinacion += amp * b
        cabeceo -= amp * 0.35 * b
      }
    }
    s.cabeceo = cabeceo
    s.giro = giro
    s.inclinacion = inclinacion

    // Cejas y sonrisa.
    s.cejas = this.cejasAmp * campana(t - this.cejasDesde, 0.12, this.cejasDura, 0.25)
    s.sonrisa = 0.12 * campana(t - this.sonrisaDesde, 0.25, 1.1, 0.5)

    // Los microgestos: uno por vez, cada 2,5 a 5 s (no pensando ni con error: ahí manda el gesto).
    if (t >= this.proximoMicro) {
      this.microMeta.fill(0)
      if (e.cara !== 'pensando' && e.cara !== 'error' && az() < 0.8) {
        const k = Math.floor(az() * MICROGESTOS.length)
        this.microMeta[k] = 0.05 + 0.1 * az()
      }
      this.proximoMicro = t + 2.5 + 2.5 * az()
    }
    s.micro.set(this.microMeta)
  }
}
