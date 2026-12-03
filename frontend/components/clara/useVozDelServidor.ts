'use client'

import { useCallback, useEffect, useRef, useState, type MutableRefObject } from 'react'
import type { RelojDeBoca } from './CaraDeClara'
import { useVozDeClara, type VozDeClara } from './useVozDeClara'
import { claraApi } from '@/lib/api'
import {
  aPedir, envolvente, esElTopeDelDia, lineaParaElAudio, marcar, queHacerConLaPrimera, trasUnFalloDelServidor,
  type Envolvente, type FraseEnCola,
} from '@/lib/clara/audio'
import { lineaDeVisemas } from '@/lib/clara/visemas'

/**
 * La voz realista de Clara (03/12/2026): el audio lo genera el servidor
 * (POST /clara/voz, con Azure Speech) frase por frase, a medida que llega la
 * respuesta. Ivan: «la voz debe ser lo más real».
 *
 * - La cola: se pide el audio de la frase siguiente mientras suena la de
 *   ahora (dos a la vez como mucho), pero suenan siempre en orden
 *   (lib/clara/audio.ts decide).
 * - La boca sigue el audio de verdad: al llegar, se mide su volumen (su
 *   envolvente) y la línea de visemas se estira a lo que dura la voz; la cara
 *   lee el reloj del audio (`currentTime`).
 * - Un solo <audio> para toda la visita: en el iPhone, después del primer
 *   toque ya puede sonar sin otro (y suena aunque el teléfono esté en
 *   silencio, a diferencia de Web Audio).
 * - Si un audio no llega (la red, Azure, el tope del día), esa frase y las
 *   que faltan se le pasan a la voz del navegador: Clara nunca queda muda.
 * - Callar, irse de la página y la reproducción bloqueada («Tocá para
 *   escucharla») andan igual que con la voz del navegador.
 *
 * La cola vive en una clase (MotorDeVoz), fuera de React: recibe avisos de
 * la red y del <audio> a cualquier hora, y le cuenta a la página solo lo que
 * se ve (si habla, si está bloqueada, la frase de ahora).
 */

/** Lo que le pasa la voz del servidor a la del navegador cuando no puede seguir. */
export type Caida = {
  pendientes: { hablar: string; mostrar: string }[]
  alTerminar: (() => void) | null
  /** Si se vuelve a probar con la respuesta siguiente o no, en esta visita. */
  hasta: 'por_la_visita' | 'por_esta_respuesta'
}

type AudioListo = { url: string; envolvente: Envolvente | null; duracionMs: number }

/** Lo que se ve de la voz. */
type Vista = { hablando: boolean; bloqueada: boolean; fraseActual: string }

/** Un instante de silencio (WAV): para habilitar el <audio> en el primer toque. */
function silencio(): Blob {
  const b = new Uint8Array(44 + 32)
  const v = new DataView(b.buffer)
  const t = (en: number, s: string) => { for (let i = 0; i < s.length; i++) b[en + i] = s.charCodeAt(i) }
  t(0, 'RIFF'); v.setUint32(4, 36 + 32, true); t(8, 'WAVE'); t(12, 'fmt ')
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true)
  v.setUint32(24, 8000, true); v.setUint32(28, 16000, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true)
  t(36, 'data'); v.setUint32(40, 32, true)
  return new Blob([b], { type: 'audio/wav' })
}

/** Decodifica el MP3 para medir su volumen y su duración. null si el navegador no puede. */
async function medirAudio(datos: ArrayBuffer): Promise<{ envolvente: Envolvente; duracionMs: number } | null> {
  try {
    const Offline = window.OfflineAudioContext
      ?? (window as unknown as { webkitOfflineAudioContext?: typeof OfflineAudioContext }).webkitOfflineAudioContext
    if (!Offline) return null
    const ctx = new Offline(1, 2, 24_000)
    const buffer = await ctx.decodeAudioData(datos)
    return { envolvente: envolvente(buffer.getChannelData(0), buffer.sampleRate), duracionMs: buffer.duration * 1000 }
  } catch {
    return null
  }
}

const MARGEN_FRASE_MS = 3000

class MotorDeVoz {
  private cola: FraseEnCola[] = []
  private audios = new Map<number, AudioListo>()
  private pedidos = new Map<number, AbortController>()
  private sonando: number | null = null
  private alTerminar: (() => void) | null = null
  private bloqueada = false
  private hablando = false
  private fallo: Caida['hasta'] = 'por_esta_respuesta'
  private vigia: ReturnType<typeof setTimeout> | undefined
  private siguienteId = 1
  private elAudio: HTMLAudioElement | null = null
  private habilitado = false

  constructor(
    private reloj: MutableRefObject<RelojDeBoca>,
    private mostrar: (v: Vista) => void,
    private alCaer: (c: Caida) => void,
  ) {}

  private fraseActual = ''

  /** Cambia lo que se ve y se lo cuenta a la página. */
  private vista(cambio: Partial<Vista>) {
    if (cambio.hablando !== undefined) this.hablando = cambio.hablando
    if (cambio.bloqueada !== undefined) this.bloqueada = cambio.bloqueada
    if (cambio.fraseActual !== undefined) this.fraseActual = cambio.fraseActual
    this.mostrar({ hablando: this.hablando, bloqueada: this.bloqueada, fraseActual: this.fraseActual })
  }

  private audio(): HTMLAudioElement {
    if (!this.elAudio) {
      this.elAudio = new Audio()
      this.elAudio.preload = 'auto'
    }
    return this.elAudio
  }

  private soltar(id: number) {
    const listo = this.audios.get(id)
    if (listo) URL.revokeObjectURL(listo.url)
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
    claraApi.voz(frase.hablar, ctrl.signal)
      .then(async r => {
        if (!r.ok) {
          // Un 429 puede ser el tope del día o solo el límite por minuto.
          const delDia = r.status === 429 && esElTopeDelDia(await r.json().catch(() => null))
          throw Object.assign(new Error('voz'), { estado: r.status, delDia })
        }
        const datos = await r.arrayBuffer()
        const medido = await medirAudio(datos.slice(0))
        if (!sigue()) return
        const url = URL.createObjectURL(new Blob([datos], { type: 'audio/mpeg' }))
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
          inicio: performance.now(),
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
    const url = URL.createObjectURL(silencio())
    a.src = url
    a.play()
      .then(() => { this.habilitado = true })
      .catch(() => {})
      .finally(() => {
        if (this.sonando === null) a.pause()
        setTimeout(() => URL.revokeObjectURL(url), 1000)
      })
  }

  destruir() {
    this.cortar()
    this.elAudio?.removeAttribute('src')
  }
}

export function useVozDelServidor(
  reloj: MutableRefObject<RelojDeBoca>,
  alCaer: (caida: Caida) => void,
): VozDeClara & { prepararEnElToque: () => void } {
  const [vista, setVista] = useState<Vista>({ hablando: false, bloqueada: false, fraseActual: '' })
  // El aviso de caída de este render (el motor lo lee recién cuando se cae).
  const aviso = useRef(alCaer)
  useEffect(() => { aviso.current = alCaer })
  // El motor se arma la primera vez que hace falta (nunca al dibujar).
  const motorRef = useRef<MotorDeVoz | null>(null)
  const motor = useCallback(
    () => (motorRef.current ??= new MotorDeVoz(reloj, setVista, c => aviso.current(c))),
    [reloj],
  )

  const decir = useCallback((hablar: string, mostrar?: string) => motor().decir(hablar, mostrar), [motor])
  const terminar = useCallback((avisar: () => void) => motor().terminar(avisar), [motor])
  const callar = useCallback(() => motor().callar(), [motor])
  const desbloquear = useCallback(() => motor().desbloquear(), [motor])
  const prepararEnElToque = useCallback(() => motor().prepararEnElToque(), [motor])
  // Al irse de la página: nada sigue sonando ni pidiendo.
  useEffect(() => () => motorRef.current?.destruir(), [])

  return {
    disponible: true, voces: [], elegida: null, ...vista,
    decir, terminar, callar, desbloquear, elegir: () => {}, prepararEnElToque,
  }
}

/** La voz de la página: la del servidor si está, la del navegador si no (o si se cayó). */
export type VozCompleta = VozDeClara & {
  /** De dónde sale la voz ahora. */
  origen: 'servidor' | 'navegador'
  /** En un toque: habilita el audio para después (iPhone). */
  prepararEnElToque: () => void
}

/**
 * Las dos voces detrás de una: la página no sabe cuál suena. Si la del
 * servidor se cae a mitad de una respuesta, lo que falta lo dice el
 * navegador (y el aviso de «terminó» pasa con lo que falta). Con un 503 o el
 * tope del día, el resto de la visita va con el navegador; con un error de
 * la red, se vuelve a probar en la respuesta siguiente.
 */
export function useVozCompleta(reloj: MutableRefObject<RelojDeBoca>, delServidor: boolean): VozCompleta {
  const navegador = useVozDeClara(reloj)
  // Si se cayó la del servidor: «no», por esta respuesta o por toda la visita.
  // El estado es para la pantalla; la ref, para los avisos (se cambian juntos).
  const [caida, setCaida] = useState<'no' | 'respuesta' | 'visita'>('no')
  const caidaRef = useRef<'no' | 'respuesta' | 'visita'>('no')
  const cambiarCaida = useCallback((c: 'no' | 'respuesta' | 'visita') => {
    caidaRef.current = c
    setCaida(c)
  }, [])
  const delServidorRef = useRef(delServidor)
  useEffect(() => { delServidorRef.current = delServidor }, [delServidor])

  const nav = useRef(navegador)
  useEffect(() => { nav.current = navegador })

  const servidor = useVozDelServidor(reloj, (c: Caida) => {
    if (caidaRef.current !== 'visita') cambiarCaida(c.hasta === 'por_la_visita' ? 'visita' : 'respuesta')
    if (nav.current.disponible === false) {
      // Sin voces en el navegador: lo que faltaba solo queda escrito.
      c.alTerminar?.()
      return
    }
    for (const p of c.pendientes) nav.current.decir(p.hablar, p.mostrar)
    if (c.alTerminar) nav.current.terminar(c.alTerminar)
  })
  const srv = useRef(servidor)
  useEffect(() => { srv.current = servidor })

  /** La voz que habla ahora (solo en los avisos, nunca al dibujar). */
  const actual = useCallback(() => (delServidorRef.current && caidaRef.current === 'no' ? srv.current : nav.current), [])

  const decir = useCallback((hablar: string, mostrar?: string) => actual().decir(hablar, mostrar), [actual])

  const terminar = useCallback((avisar: () => void) => {
    // Al terminar la respuesta, la próxima vuelve a probar con el servidor
    // (salvo que se haya caído por toda la visita).
    actual().terminar(() => {
      if (caidaRef.current === 'respuesta') cambiarCaida('no')
      avisar()
    })
  }, [actual, cambiarCaida])

  const callar = useCallback(() => {
    srv.current.callar()
    nav.current.callar()
  }, [])

  const desbloquear = useCallback(() => {
    if (srv.current.bloqueada) srv.current.desbloquear()
    if (nav.current.bloqueada) nav.current.desbloquear()
  }, [])

  const prepararEnElToque = useCallback(() => {
    if (actual() === srv.current) srv.current.prepararEnElToque()
  }, [actual])

  const conServidor = delServidor && caida === 'no'
  return {
    disponible: conServidor ? true : navegador.disponible,
    voces: conServidor ? [] : navegador.voces,
    elegida: conServidor ? null : navegador.elegida,
    hablando: servidor.hablando || navegador.hablando,
    bloqueada: servidor.bloqueada || navegador.bloqueada,
    fraseActual: servidor.fraseActual || navegador.fraseActual,
    decir, terminar, callar, desbloquear,
    elegir: navegador.elegir,
    origen: conServidor ? 'servidor' : 'navegador',
    prepararEnElToque,
  }
}
