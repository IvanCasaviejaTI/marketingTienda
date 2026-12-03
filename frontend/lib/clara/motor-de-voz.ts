/**
 * La cola de la voz realista de Clara (03/12/2026): el audio de cada frase lo
 * genera el servidor (POST /clara/voz, con Azure Speech) y acá se decide qué
 * suena, en qué orden y qué pasa si algo falla. Lo usa
 * components/clara/useVozDelServidor.ts.
 *
 * - Se pide el audio de la frase siguiente mientras suena la de ahora (dos a
 *   la vez como mucho), pero suenan siempre en orden.
 * - La boca sigue el audio de verdad: la línea de visemas se estira a lo que
 *   dura la voz y la cara lee el reloj del audio (`currentTime`).
 * - Un solo <audio> para toda la visita (en el iPhone, después del primer
 *   toque ya puede sonar sin otro).
 * - Si un audio no llega (la red, Azure, el tope del día), esa frase y las
 *   que faltan se le pasan a la voz del navegador: Clara nunca queda muda.
 * - Callar, irse de la página y la reproducción bloqueada («Tocá para
 *   escucharla»).
 *
 * Sin React ni `window`: el <audio>, el pedido al servidor y las URL de los
 * audios le llegan de afuera (`PuertosDeLaVoz`), así lo prueba
 * `npm run test:clara` con dobles (revisión del 03/12/2026: no tenía ninguna
 * prueba automática).
 */
import {
  aPedir, esElTopeDelDia, lineaParaElAudio, marcar, queHacerConLaPrimera, trasUnFalloDelServidor, wavPcm16,
  type Envolvente, type FraseEnCola, type FraseQueSuena,
} from './audio'
import { lineaDeVisemas } from './visemas'

/** Lo que le pasa la voz del servidor a la del navegador cuando no puede seguir. */
export type Caida = {
  pendientes: { hablar: string; mostrar: string }[]
  alTerminar: (() => void) | null
  /** Si se vuelve a probar con la respuesta siguiente o no, en esta visita. */
  hasta: 'por_la_visita' | 'por_esta_respuesta'
}

/** Lo que se ve de la voz. */
export type VistaDeLaVoz = { hablando: boolean; bloqueada: boolean; fraseActual: string }

/** El reloj de la boca (el mismo que leen las caras). */
export type RelojDeLaVoz = { current: { frase: FraseQueSuena | null; frases: number } }

/** Lo que hace falta del <audio> del navegador. */
export type AudioDeLaVoz = {
  src: string
  readonly currentTime: number
  readonly duration: number
  onended: ((ev: Event) => unknown) | null
  onerror: ((ev: Event | string) => unknown) | null
  play(): Promise<void>
  pause(): void
  removeAttribute(nombre: string): void
}

/** Lo que hace falta de la respuesta de fetch. */
export type RespuestaDeVoz = {
  ok: boolean
  status: number
  arrayBuffer(): Promise<ArrayBuffer>
  json(): Promise<unknown>
}

/** Lo que el motor usa de afuera: en la página, el navegador; en las pruebas, dobles. */
export type PuertosDeLaVoz = {
  /** POST /clara/voz con la frase. */
  pedirVoz: (texto: string, signal: AbortSignal) => Promise<RespuestaDeVoz>
  /** Mide el volumen y la duración del audio. null si no se puede. */
  medirAudio: (datos: ArrayBuffer) => Promise<{ envolvente: Envolvente; duracionMs: number } | null>
  /** El <audio> de la visita (se crea una sola vez). */
  crearAudio: () => AudioDeLaVoz
  /** Una URL para hacer sonar esos bytes, y soltarla. */
  urlDe: (datos: BlobPart, tipo: string) => string
  soltarUrl: (url: string) => void
  /** El reloj de la página (ms). */
  ahora: () => number
}

type AudioListo = { url: string; envolvente: Envolvente | null; duracionMs: number }

/** Si un audio nunca avisa que terminó, se lo da por terminado tanto después de lo que dura. */
export const MARGEN_FRASE_MS = 3000

export class MotorDeVoz {
  private cola: FraseEnCola[] = []
  private audios = new Map<number, AudioListo>()
  private pedidos = new Map<number, AbortController>()
  private sonando: number | null = null
  private alTerminar: (() => void) | null = null
  private bloqueada = false
  private hablando = false
  private fraseActual = ''
  private fallo: Caida['hasta'] = 'por_esta_respuesta'
  private vigia: ReturnType<typeof setTimeout> | undefined
  private siguienteId = 1
  private elAudio: AudioDeLaVoz | null = null
  private habilitado = false

  constructor(
    private reloj: RelojDeLaVoz,
    private mostrar: (v: VistaDeLaVoz) => void,
    private alCaer: (c: Caida) => void,
    private puertos: PuertosDeLaVoz,
  ) {}

  /** Cambia lo que se ve y se lo cuenta a la página. */
  private vista(cambio: Partial<VistaDeLaVoz>) {
    if (cambio.hablando !== undefined) this.hablando = cambio.hablando
    if (cambio.bloqueada !== undefined) this.bloqueada = cambio.bloqueada
    if (cambio.fraseActual !== undefined) this.fraseActual = cambio.fraseActual
    this.mostrar({ hablando: this.hablando, bloqueada: this.bloqueada, fraseActual: this.fraseActual })
  }

  private audio(): AudioDeLaVoz {
    this.elAudio ??= this.puertos.crearAudio()
    return this.elAudio
  }

  private soltar(id: number) {
    const listo = this.audios.get(id)
    if (listo) this.puertos.soltarUrl(listo.url)
    this.audios.delete(id)
    this.pedidos.get(id)?.abort()
    this.pedidos.delete(id)
  }

  private terminoLaCola() {
    this.reloj.current.frase = null
    const avisar = this.alTerminar
    this.alTerminar = null
    this.vista({ hablando: false, fraseActual: '' })
    avisar?.()
  }

  /** Pide lo que falta y, si no suena nada, hace sonar la primera (o se la pasa al navegador). */
  private bombear() {
    for (const id of aPedir(this.cola)) this.pedir(id)
    if (this.sonando !== null || this.bloqueada) return
    const que = queHacerConLaPrimera(this.cola)
    if (que.que === 'vacia') {
      if (this.alTerminar || this.hablando) this.terminoLaCola()
      return
    }
    if (que.que === 'esperar') return
    if (que.que === 'navegador') {
      // No llegó: esta y las que faltan, a la voz del navegador.
      const pendientes = this.cola.map(f => ({ hablar: f.hablar, mostrar: f.mostrar }))
      for (const f of this.cola) this.soltar(f.id)
      this.cola = []
      const avisar = this.alTerminar
      this.alTerminar = null
      this.reloj.current.frase = null
      this.vista({ hablando: false, fraseActual: '' })
      this.alCaer({ pendientes, alTerminar: avisar, hasta: this.fallo })
      return
    }
    this.sonar(que.frase)
  }

  private pedir(id: number) {
    const frase = this.cola.find(f => f.id === id)
    if (!frase) return
    this.cola = marcar(this.cola, id, 'pidiendo')
    const ctrl = new AbortController()
    this.pedidos.set(id, ctrl)
    const sigue = () => !ctrl.signal.aborted && this.cola.some(f => f.id === id)
    this.puertos.pedirVoz(frase.hablar, ctrl.signal)
      .then(async r => {
        if (!r.ok) {
          // Un 429 puede ser el tope del día o solo el límite por minuto.
          const delDia = r.status === 429 && esElTopeDelDia(await r.json().catch(() => null))
          throw Object.assign(new Error('voz'), { estado: r.status, delDia })
        }
        const datos = await r.arrayBuffer()
        const medido = await this.puertos.medirAudio(datos.slice(0))
        if (!sigue()) return
        const url = this.puertos.urlDe(datos, 'audio/mpeg')
        this.audios.set(id, { url, envolvente: medido?.envolvente ?? null, duracionMs: medido?.duracionMs ?? 0 })
        this.pedidos.delete(id)
        this.cola = marcar(this.cola, id, 'lista')
        this.bombear()
      })
      .catch((e: { estado?: number; delDia?: boolean; name?: string }) => {
        if (!sigue() || e?.name === 'AbortError') return
        this.pedidos.delete(id)
        this.fallo = trasUnFalloDelServidor(typeof e?.estado === 'number' ? e.estado : null, e?.delDia === true)
        this.cola = marcar(this.cola, id, 'fallo')
        this.bombear()
      })
  }

  private sonar(frase: FraseEnCola) {
    const listo = this.audios.get(frase.id)
    if (!listo) return
    const a = this.audio()
    this.sonando = frase.id
    const terminar = () => {
      if (this.sonando !== frase.id) return
      clearTimeout(this.vigia)
      a.onended = null
      a.onerror = null
      this.sonando = null
      this.reloj.current.frase = null
      this.cola = this.cola.filter(f => f.id !== frase.id)
      this.soltar(frase.id)
      this.bombear()
    }
    // Si el audio no se puede reproducir, esa frase (y las que siguen) las dice el navegador.
    const fallar = () => {
      if (this.sonando !== frase.id) return
      clearTimeout(this.vigia)
      a.onended = null
      a.onerror = null
      this.sonando = null
      this.reloj.current.frase = null
      this.cola = marcar(this.cola, frase.id, 'fallo')
      this.bombear()
    }
    a.onended = terminar
    a.onerror = fallar
    a.src = listo.url
    this.vista({ hablando: true })
    a.play()
      .then(() => {
        if (this.sonando !== frase.id) return
        const duracion = listo.duracionMs || (Number.isFinite(a.duration) ? a.duration * 1000 : 0)
        this.reloj.current.frase = {
          inicio: this.puertos.ahora(),
          linea: lineaParaElAudio(lineaDeVisemas(frase.hablar), listo.envolvente, duracion),
          desfase: 0,
          texto: frase.hablar,
          reloj: () => a.currentTime * 1000,
          envolvente: listo.envolvente ?? undefined,
        }
        this.reloj.current.frases += 1
        this.vista({ fraseActual: frase.mostrar })
        clearTimeout(this.vigia)
        // Si nunca avisa que terminó, se la da por terminada.
        this.vigia = setTimeout(terminar, (duracion || 15_000) + MARGEN_FRASE_MS)
      })
      .catch((e: { name?: string }) => {
        if (this.sonando !== frase.id) return
        if (e?.name === 'NotAllowedError') {
          // No la dejan sonar sin un toque: «Tocá para escucharla».
          a.onended = null
          a.onerror = null
          this.sonando = null
          this.vista({ bloqueada: true })
          return
        }
        fallar()
      })
  }

  decir(hablar: string, mostrar?: string) {
    const limpia = hablar.trim()
    if (!limpia) return
    this.cola = [...this.cola, { id: this.siguienteId++, hablar: limpia, mostrar: (mostrar ?? hablar).trim(), estado: 'esperando' }]
    this.vista({ hablando: true })
    this.bombear()
  }

  terminar(avisar: () => void) {
    if (this.sonando === null && this.cola.length === 0) {
      this.vista({ hablando: false })
      avisar()
      return
    }
    this.alTerminar = avisar
  }

  /** Corta ya: vacía la cola, corta los pedidos y el audio, sin avisos. */
  cortar() {
    clearTimeout(this.vigia)
    const a = this.elAudio
    if (a) {
      a.onended = null
      a.onerror = null
      a.pause()
    }
    this.sonando = null
    this.reloj.current.frase = null
    for (const f of this.cola) this.soltar(f.id)
    for (const id of [...this.pedidos.keys()]) this.soltar(id)
    this.cola = []
    this.alTerminar = null
  }

  callar() {
    this.cortar()
    this.vista({ hablando: false, bloqueada: false, fraseActual: '' })
  }

  /** En un toque: repite lo que no sonó. */
  desbloquear() {
    this.vista({ bloqueada: false })
    this.bombear()
  }

  /** En un toque (Hablar con Clara, Enviar): el <audio> queda habilitado para sonar después sin otro toque (iPhone). */
  prepararEnElToque() {
    if (this.habilitado || this.sonando !== null) return
    const a = this.audio()
    // Un instante de silencio: 16 muestras a 8 kHz.
    const url = this.puertos.urlDe(wavPcm16(new Float32Array(16), 8000), 'audio/wav')
    a.src = url
    a.play()
      .then(() => { this.habilitado = true })
      .catch(() => {})
      .finally(() => {
        if (this.sonando === null) a.pause()
        setTimeout(() => this.puertos.soltarUrl(url), 1000)
      })
  }

  destruir() {
    this.cortar()
    this.elAudio?.removeAttribute('src')
  }
}
