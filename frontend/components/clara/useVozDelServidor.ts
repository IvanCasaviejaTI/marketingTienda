'use client'

import { useCallback, useEffect, useRef, useState, type MutableRefObject } from 'react'
import type { RelojDeBoca } from './CaraDeClara'
import { useVozDeClara, type VozDeClara } from './useVozDeClara'
import { claraApi } from '@/lib/api'
import { envolvente, type Envolvente } from '@/lib/clara/audio'
import { MotorDeVoz, type Caida, type PuertosDeLaVoz, type VistaDeLaVoz } from '@/lib/clara/motor-de-voz'

/**
 * La voz realista de Clara (03/12/2026): el audio lo genera el servidor
 * (POST /clara/voz, con Azure Speech) frase por frase, a medida que llega la
 * respuesta. Ivan: «la voz debe ser lo más real».
 *
 * La cola (qué suena, en qué orden, qué pasa si algo falla) es MotorDeVoz,
 * en lib/clara/motor-de-voz.ts, fuera de React y con sus pruebas en
 * test:clara: recibe avisos de la red y del <audio> a cualquier hora y le
 * cuenta a la página solo lo que se ve (si habla, si está bloqueada, la
 * frase de ahora). Acá se le dan las piezas del navegador: el <audio>, el
 * pedido al servidor, las URL de los audios y cómo medirlos.
 */

export type { Caida } from '@/lib/clara/motor-de-voz'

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

/** Las piezas del navegador para el motor. */
const DEL_NAVEGADOR: PuertosDeLaVoz = {
  pedirVoz: (texto, signal) => claraApi.voz(texto, signal),
  medirAudio,
  crearAudio: () => {
    const a = new Audio()
    a.preload = 'auto'
    return a
  },
  urlDe: (datos, tipo) => URL.createObjectURL(new Blob([datos], { type: tipo })),
  soltarUrl: url => URL.revokeObjectURL(url),
  ahora: () => performance.now(),
}

export function useVozDelServidor(
  reloj: MutableRefObject<RelojDeBoca>,
  alCaer: (caida: Caida) => void,
): VozDeClara & { prepararEnElToque: () => void } {
  const [vista, setVista] = useState<VistaDeLaVoz>({ hablando: false, bloqueada: false, fraseActual: '' })
  // El aviso de caída de este render (el motor lo lee recién cuando se cae).
  const aviso = useRef(alCaer)
  useEffect(() => { aviso.current = alCaer })
  // El motor se arma la primera vez que hace falta (nunca al dibujar).
  const motorRef = useRef<MotorDeVoz | null>(null)
  const motor = useCallback(
    () => (motorRef.current ??= new MotorDeVoz(reloj, setVista, c => aviso.current(c), DEL_NAVEGADOR)),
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
