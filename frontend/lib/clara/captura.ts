/**
 * El cuerpo de Clara con captura de movimiento real (03/12/2026): qué toma
 * suena en cada momento y con qué peso. Lo que se mueve (los huesos) lo hace
 * la escena (components/clara/escena3d.ts); acá solo se decide.
 *
 * Las tomas son de Microsoft Rocketbox (licencia MIT, el mismo esqueleto que
 * el avatar): una actriz hablando (dos tomas, neutral y relajada) y
 * escuchando, de unos 20 a 27 s cada una. Van dentro de clara.glb como la
 * diferencia con su pose promedio, solo en la columna, el cuello, la cabeza
 * y las clavículas (+58 KB). Así la cabeza se mueve como la de una persona
 * que habla (5 a 9°, 6 a 9° por segundo) en vez de los 2° de antes.
 *
 * - Cada cara tiene sus tomas y cuánto se marcan: hablando, de lleno;
 *   escuchando, casi; en espera, la de escuchar a la mitad; descansando,
 *   apenas.
 * - Entre una toma y otra hay un fundido de 0,8 s, y una toma no llega nunca
 *   al final: antes de terminar se funde con otra (o con la misma desde otro
 *   punto, elegido al azar), así no se nota la vuelta ni que se repite.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:clara`.
 */
import type { Cara } from './estado'
import { azarConSemilla } from './vida'

/** Los nombres de las tomas dentro de clara.glb. */
export const TOMAS = { hablar: ['hablar', 'hablar2'], escuchar: ['escuchar'] } as const

/** Qué tomas usa cada cara. */
export const TOMAS_DE: Record<Cara, readonly string[]> = {
  hablando: TOMAS.hablar,
  escuchando: TOMAS.escuchar,
  inicio: TOMAS.escuchar,
  pensando: TOMAS.escuchar,
  error: TOMAS.escuchar,
  descansando: TOMAS.escuchar,
}

/** Cuánto se marca la captura en cada cara (1: como la actriz). */
export const AMPLITUD: Record<Cara, number> = {
  hablando: 0.9, escuchando: 0.85, inicio: 0.55, pensando: 0.4, error: 0.5, descansando: 0.3,
}

/** El fundido entre tomas (s). */
export const FUNDIDO = 0.8
/** Cuántas tomas pueden sonar a la vez (en los fundidos). */
const LUGARES = 4

/** Una toma sonando: qué clip, en qué segundo va, su peso y hacia dónde va el peso. */
export type Toma = { activa: boolean; clip: number; t: number; peso: number; meta: number }

export class Captura {
  readonly tomas: Toma[]
  /** Cuánto se marca ahora (va hacia AMPLITUD de la cara, con el fundido). */
  amplitud = 0
  private azar: () => number
  private principal = -1
  private grupo: readonly string[] | null = null
  private siguienteDelGrupo = 0

  /** `clips`: el nombre y la duración (s) de cada clip que trae el modelo, en su orden. */
  constructor(private clips: readonly { nombre: string; duracion: number }[], semilla = 7) {
    this.azar = azarConSemilla(semilla)
    this.tomas = Array.from({ length: LUGARES }, () => ({ activa: false, clip: -1, t: 0, peso: 0, meta: 0 }))
  }

  /** Si el modelo trae alguna toma que sirva. */
  get hayTomas(): boolean {
    return this.clips.some(c => c.duracion > 2)
  }

  private indiceDe(nombre: string): number {
    return this.clips.findIndex(c => c.nombre === nombre && c.duracion > 2)
  }

  private empezar(nombre: string, enSeco: boolean) {
    const clip = this.indiceDe(nombre)
    if (clip < 0) return
    let lugar = this.tomas.findIndex(x => !x.activa)
    if (lugar < 0) {
      // Sin lugar: se va la que menos pesa.
      lugar = 0
      for (let i = 1; i < LUGARES; i++) if (this.tomas[i].peso < this.tomas[lugar].peso) lugar = i
    }
    for (const x of this.tomas) x.meta = 0
    const dura = this.clips[clip].duracion
    const x = this.tomas[lugar]
    x.activa = true
    x.clip = clip
    x.t = this.azar() * Math.max(0, dura - FUNDIDO * 3) * 0.7
    x.peso = enSeco ? 1 : 0
    x.meta = 1
    this.principal = lugar
  }

  /** Avanza `dt` segundos con la cara `cara`. */
  paso(dt: number, cara: Cara): void {
    if (!this.hayTomas) return
    const grupo = TOMAS_DE[cara]
    const primera = this.grupo === null
    if (grupo !== this.grupo) {
      this.grupo = grupo
      this.siguienteDelGrupo = Math.floor(this.azar() * grupo.length)
      this.empezar(grupo[this.siguienteDelGrupo % grupo.length], primera)
      if (primera) this.amplitud = AMPLITUD[cara]
    }
    const p = this.tomas[this.principal]
    if (p?.activa && p.meta === 1 && p.t > this.clips[p.clip].duracion - FUNDIDO - 0.1) {
      // Antes de que termine: la próxima del grupo (o la misma, desde otro punto).
      this.siguienteDelGrupo++
      this.empezar(grupo[this.siguienteDelGrupo % grupo.length], false)
    }
    const paso = dt / FUNDIDO
    for (const x of this.tomas) {
      if (!x.activa) continue
      x.t = Math.min(this.clips[x.clip].duracion, x.t + dt)
      x.peso = x.meta > x.peso ? Math.min(x.meta, x.peso + paso) : Math.max(x.meta, x.peso - paso)
      if (x.peso <= 0 && x.meta <= 0) x.activa = false
    }
    const meta = AMPLITUD[cara]
    this.amplitud = meta > this.amplitud ? Math.min(meta, this.amplitud + paso * 0.6) : Math.max(meta, this.amplitud - paso * 0.6)
  }
}
