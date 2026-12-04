'use client'

import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore, type MutableRefObject } from 'react'
import type { RelojDeBoca } from './CaraDeClara'
import {
  CLAVE_RITMO_DE_VOCES, MS_POR_UNIDAD, calibrar, guardarRitmo, lineaDeVisemas, loQueHablo, ritmoGuardado,
  type AvisoDePalabra,
} from '@/lib/clara/visemas'
import { fraseQueEmpieza, sinAvisos, trasAvisoDePalabra } from '@/lib/clara/audio'
import { elegirVoz, trasUnErrorDeVoz, vocesEnCastellano } from '@/lib/clara/voces'

/**
 * La voz de Clara: speechSynthesis del navegador, frase por frase.
 *
 * Gratis y sin servicios de afuera (lo que eligió Ivan). Suena distinto en
 * cada navegador: en Edge suele haber voces «Natural» de Uruguay y Argentina;
 * en Chrome, castellano neutro. Se elige la mejor en castellano
 * (lib/clara/voces.ts) o la que la persona eligió en Ajustes.
 *
 * Las mañas de los navegadores, cubiertas:
 * - Chrome pierde el `onend` si el recolector de basura se lleva la
 *   locución: se guarda en un ref hasta que termina.
 * - Después de un `cancel()` se esperan ~50 ms antes del próximo `speak()`
 *   (si no, Chrome a veces la descarta).
 * - Un vigía por frase da por terminada la que no avisó a los (duración
 *   estimada + el silencio de las puntas + 3 s).
 * - Cada corte de Clara (Callar, el vigía, irse de la página) vacía la cola
 *   y suelta los avisos de la frase ANTES de cancelar: Firefox avisa el corte
 *   con `end` y, con la cola llena, seguiría con la frase siguiente.
 * - La reproducción automática: si la primera frase no arranca en 1,5 s, o
 *   llega un error «not-allowed», queda `bloqueada` (la página muestra «Tocá
 *   para escucharla» y en el toque `desbloquear()` repite lo que no salió).
 *
 * Para la boca, cada frase deja en el `reloj` cuándo empezó, su texto y su
 * línea de visemas; con el aviso de cada palabra (`boundary`, donde lo hay)
 * se vuelve a enganchar sin saltos (la boca nunca va para atrás y espera al
 * principio de la palabra siguiente si va adelantada: lib/clara/audio.ts), y
 * al terminar se calibra cuánto dura una unidad con esta voz: del primer
 * aviso de palabra al último, sin el silencio de las puntas (loQueHablo, en
 * lib/clara/visemas.ts). Lo calibrado se guarda por voz para la próxima
 * visita (03/12/2026: antes cada visita arrancaba con 62 ms por unidad;
 * Helena, la de Windows, habla a ~71).
 */

/** Una voz para elegir en Ajustes. */
export type VozDisponible = { uri: string; nombre: string; idioma: string }

export type VozDeClara = {
  /** null hasta saberlo; false si no hay voces en castellano (Clara contesta solo por escrito). */
  disponible: boolean | null
  /** Las de castellano de este dispositivo, de la mejor a la peor. */
  voces: VozDisponible[]
  elegida: VozDisponible | null
  /** Si está sonando (o hay frases esperando). */
  hablando: boolean
  /** El navegador no la dejó hablar sin un toque. */
  bloqueada: boolean
  /** Lo que está diciendo ahora (para el subtítulo). */
  fraseActual: string
  /** Encola una frase: `hablar` es lo que se dice; `mostrar`, lo que va en el subtítulo. */
  decir: (hablar: string, mostrar?: string) => void
  /** Avisa cuando se vacía la cola (si ya está vacía, enseguida). */
  terminar: (alTerminar: () => void) => void
  /** Corta y vacía la cola. */
  callar: () => void
  /** En un toque: repite lo que no salió. */
  desbloquear: () => void
  /** La voz elegida en Ajustes (null: la de siempre). */
  elegir: (uri: string | null) => void
}

const CLAVE_VOZ = 'clara-voz'
const ESPERA_VOCES_MS = 1500
const ESPERA_PRIMERA_MS = 1500
const MARGEN_FRASE_MS = 3000
/**
 * Lo que puede callar la voz entre el `start` y el `end` además de lo que
 * habla (Helena: 150 ms antes de que se oiga y 750 después): el vigía cuenta
 * con eso, porque los ms por unidad son ahora los de lo que habla.
 */
const SILENCIO_DE_LA_FRASE_MS = 1000
const PAUSA_TRAS_CANCELAR_MS = 50
const BOUNDARY_A_TIEMPO_MS = 300
/** Si el navegador no avisó `start` en este tiempo pero ya está hablando, la boca arranca igual. */
const ARRANQUE_SIN_AVISO_MS = 350

type Frase = { hablar: string; mostrar: string }

function sintetizador(): SpeechSynthesis | null {
  return typeof window !== 'undefined' && 'speechSynthesis' in window ? window.speechSynthesis : null
}

// Las voces del navegador, como un «store» externo: getVoices() devuelve un
// arreglo nuevo cada vez, así que se guarda el último mientras no cambie.
const SIN_VOCES: SpeechSynthesisVoice[] = []
let ultimasVoces: SpeechSynthesisVoice[] = SIN_VOCES
let firmaDeVoces = ''

function vocesDelNavegador(): SpeechSynthesisVoice[] {
  const s = sintetizador()
  if (!s) return SIN_VOCES
  const voces = s.getVoices()
  const firma = voces.map(v => v.voiceURI).join('|')
  if (firma !== firmaDeVoces) {
    firmaDeVoces = firma
    ultimasVoces = voces
  }
  return ultimasVoces
}

function suscribirVoces(avisar: () => void): () => void {
  const s = sintetizador()
  if (!s) return () => {}
  s.addEventListener('voiceschanged', avisar)
  return () => s.removeEventListener('voiceschanged', avisar)
}

const sinSuscripcion = () => () => {}
const hayVozEnElNavegador = () => sintetizador() !== null
const noEnElServidor = () => false

function leerPreferida(): string | null {
  try {
    return localStorage.getItem(CLAVE_VOZ)
  } catch {
    return null
  }
}

function leerRitmos(): string | null {
  try {
    return localStorage.getItem(CLAVE_RITMO_DE_VOCES)
  } catch {
    return null
  }
}

function guardarRitmos(valor: string) {
  try {
    localStorage.setItem(CLAVE_RITMO_DE_VOCES, valor)
  } catch {
    // Sin almacenamiento, se vuelve a calibrar en la próxima visita.
  }
}

export function useVozDeClara(reloj: MutableRefObject<RelojDeBoca>): VozDeClara {
  const todas = useSyncExternalStore(suscribirVoces, vocesDelNavegador, () => SIN_VOCES)
  const hayVozDelNavegador = useSyncExternalStore(sinSuscripcion, hayVozEnElNavegador, noEnElServidor)
  // En Chrome las voces llegan tarde: se las espera hasta 1,5 s antes de decir que no hay.
  const [esperando, setEsperando] = useState(true)
  const [preferida, setPreferida] = useState<string | null>(leerPreferida)
  const [hablando, setHablando] = useState(false)
  const [bloqueada, setBloqueada] = useState(false)
  const [fraseActual, setFraseActual] = useState('')

  const cola = useRef<Frase[]>([])
  const actual = useRef<SpeechSynthesisUtterance | null>(null)
  const alTerminar = useRef<(() => void) | null>(null)
  const msPorUnidad = useRef(MS_POR_UNIDAD)
  const ultimoCancel = useRef(0)
  const yaSono = useRef(false)
  const bloqueadaRef = useRef(false)
  const vigia = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const demora = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  // Si el navegador no avisa `start` pero la voz ya suena, la boca arranca igual (ver ARRANQUE_SIN_AVISO_MS).
  const sinInicio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  useEffect(() => {
    const t = setTimeout(() => setEsperando(false), ESPERA_VOCES_MS)
    return () => clearTimeout(t)
  }, [])

  const enCastellano = useMemo(() => vocesEnCastellano(todas), [todas])
  const vozElegida = useMemo(() => elegirVoz(todas, preferida), [todas, preferida])
  const vozRef = useRef<SpeechSynthesisVoice | null>(null)
  // Si la voz avisa cada palabra (lo aprendido en otras visitas): así la boca la espera desde la primera frase.
  // null: todavía no se sabe (la primera vez con esta voz).
  const avisaPalabras = useRef<boolean | null>(null)
  useEffect(() => {
    vozRef.current = vozElegida
    const ritmo = vozElegida ? ritmoGuardado(leerRitmos(), vozElegida.voiceURI) : null
    msPorUnidad.current = ritmo?.ms ?? MS_POR_UNIDAD
    avisaPalabras.current = ritmo ? ritmo.avisos : null
  }, [vozElegida])

  const disponible: boolean | null = !hayVozDelNavegador
    ? false
    : enCastellano.length > 0 ? true : esperando ? null : false

  const soltarActual = useCallback(() => {
    const u = actual.current
    if (u) {
      u.onstart = null
      u.onend = null
      u.onerror = null
      u.onboundary = null
    }
    actual.current = null
    clearTimeout(vigia.current)
    clearTimeout(sinInicio.current)
  }, [])

  const terminoLaCola = useCallback(() => {
    reloj.current.frase = null
    setHablando(false)
    setFraseActual('')
    const avisar = alTerminar.current
    alTerminar.current = null
    avisar?.()
  }, [reloj])

  const hablarSiguiente = useCallback(function siguiente(): void {
    const s = sintetizador()
    const voz = vozRef.current
    if (actual.current || bloqueadaRef.current) return
    if (!s || !voz) {
      cola.current = []
      terminoLaCola()
      return
    }
    const frase = cola.current[0]
    if (!frase) {
      terminoLaCola()
      return
    }
    const espera = PAUSA_TRAS_CANCELAR_MS - (performance.now() - ultimoCancel.current)
    if (espera > 0) {
      clearTimeout(demora.current)
      demora.current = setTimeout(siguiente, espera)
      return
    }
    cola.current.shift()
    const u = new SpeechSynthesisUtterance(frase.hablar)
    u.voice = voz
    u.lang = voz.lang
    u.rate = 1
    u.pitch = 1
    actual.current = u
    const linea = lineaDeVisemas(frase.hablar, msPorUnidad.current)
    const estimado = linea.length ? linea[linea.length - 1].hasta : 0
    let inicio = 0
    // Si llegó a tiempo el primer aviso de palabra (null: todavía ninguno).
    let conAvisos: boolean | null = null
    // Los avisos de palabra de esta frase (para calibrar el ritmo con lo que habla de verdad).
    const avisos: AvisoDePalabra[] = []

    u.onstart = () => {
      // `inicio`: ya arrancó (por el aviso del navegador o por ARRANQUE_SIN_AVISO_MS).
      if (actual.current !== u || inicio) return
      clearTimeout(sinInicio.current)
      yaSono.current = true
      inicio = performance.now()
      reloj.current.frase = fraseQueEmpieza(inicio, linea, frase.hablar, avisaPalabras.current)
      reloj.current.frases += 1
      setFraseActual(frase.mostrar)
      clearTimeout(vigia.current)
      // Si nunca avisa que terminó, se la da por terminada (con el silencio de las puntas: no se corta).
      vigia.current = setTimeout(() => {
        if (actual.current !== u) return
        soltarActual()
        s.cancel()
        ultimoCancel.current = performance.now()
        reloj.current.frase = null
        siguiente()
      }, estimado + SILENCIO_DE_LA_FRASE_MS + MARGEN_FRASE_MS)
    }
    u.onboundary = e => {
      if (actual.current !== u || !inicio) return
      if (e.name && e.name !== 'word') return
      const ahora = performance.now()
      const f = reloj.current.frase
      // Sin un aviso en los primeros 300 ms, esta frase va solo con el reloj (y sin esperar palabras).
      if (conAvisos === null) {
        conAvisos = ahora - inicio <= BOUNDARY_A_TIEMPO_MS
        if (!conAvisos && f) reloj.current.frase = sinAvisos(f, ahora)
      }
      avisos.push({ ms: ahora - inicio, indice: e.charIndex })
      if (!conAvisos || !f) return
      // Se re-engancha con la palabra sin saltar (antes la boca volvía para atrás y repetía letras).
      reloj.current.frase = trasAvisoDePalabra(f, e.charIndex, ahora)
    }
    u.onend = () => {
      if (actual.current !== u) return
      const dura = performance.now() - inicio
      if (inicio && dura > 200) {
        // Con lo que habló de verdad (sin el silencio del principio y del final).
        const hablo = loQueHablo(frase.hablar, dura, conAvisos === true ? avisos : null)
        if (hablo) msPorUnidad.current = calibrar(msPorUnidad.current, hablo.duracionMs, hablo.unidades)
        avisaPalabras.current = conAvisos === true
        guardarRitmos(guardarRitmo(leerRitmos(), voz.voiceURI, { ms: msPorUnidad.current, avisos: avisaPalabras.current }))
      }
      soltarActual()
      reloj.current.frase = null
      siguiente()
    }
    u.onerror = e => {
      if (actual.current !== u) return
      soltarActual()
      reloj.current.frase = null
      if (trasUnErrorDeVoz(e.error) === 'bloquear') {
        // No la dejan hablar sin un toque: se guarda la frase para el toque.
        cola.current.unshift(frase)
        bloqueadaRef.current = true
        setBloqueada(true)
        return
      }
      // Esta frase terminó (también si la cortó algo de afuera, como una
      // llamada en el iPhone): sigue con la próxima o cierra la cola.
      siguiente()
    }

    setHablando(true)
    if (s.paused) s.resume()
    s.speak(u)
    // Ivan (03/12/2026), en Opera: «la mía ni se movía». Si el navegador no
    // avisa `start` pero la voz ya está sonando, la boca arranca igual: no
    // depende de ese aviso.
    clearTimeout(sinInicio.current)
    sinInicio.current = setTimeout(() => {
      if (actual.current !== u || inicio) return
      if (s.speaking && !s.paused) u.onstart?.call(u, new Event('start') as unknown as SpeechSynthesisEvent)
    }, ARRANQUE_SIN_AVISO_MS)
    if (!yaSono.current) {
      // La primera: si no arranca en 1,5 s, el navegador no la deja sin un toque.
      clearTimeout(vigia.current)
      vigia.current = setTimeout(() => {
        if (actual.current !== u || yaSono.current) return
        soltarActual()
        s.cancel()
        ultimoCancel.current = performance.now()
        cola.current.unshift(frase)
        bloqueadaRef.current = true
        setBloqueada(true)
      }, ESPERA_PRIMERA_MS)
    }
  }, [reloj, soltarActual, terminoLaCola])

  const decir = useCallback((hablar: string, mostrar?: string) => {
    const limpia = hablar.trim()
    if (!limpia) return
    cola.current.push({ hablar: limpia, mostrar: (mostrar ?? hablar).trim() })
    setHablando(true)
    hablarSiguiente()
  }, [hablarSiguiente])

  const terminar = useCallback((avisar: () => void) => {
    if (!actual.current && cola.current.length === 0) {
      setHablando(false)
      avisar()
      return
    }
    alTerminar.current = avisar
  }, [])

  /**
   * Corta ya, sin tocar el estado de React: vacía la cola, suelta los avisos
   * de la frase y recién después cancela. En ese orden, ningún aviso del
   * corte (Firefox lo avisa con `end`; Chrome, con un error «interrupted»)
   * llega a la cola, así que no dice la frase siguiente.
   */
  const cortarYa = useCallback(() => {
    cola.current = []
    alTerminar.current = null
    clearTimeout(demora.current)
    soltarActual()
    const s = sintetizador()
    if (s) {
      s.cancel()
      ultimoCancel.current = performance.now()
    }
    reloj.current.frase = null
  }, [reloj, soltarActual])

  const callar = useCallback(() => {
    cortarYa()
    bloqueadaRef.current = false
    setBloqueada(false)
    setHablando(false)
    setFraseActual('')
  }, [cortarYa])

  const desbloquear = useCallback(() => {
    bloqueadaRef.current = false
    setBloqueada(false)
    // Va adentro del toque: así el navegador la deja hablar.
    ultimoCancel.current = 0
    hablarSiguiente()
  }, [hablarSiguiente])

  const elegir = useCallback((uri: string | null) => {
    setPreferida(uri)
    try {
      if (uri) localStorage.setItem(CLAVE_VOZ, uri)
      else localStorage.removeItem(CLAVE_VOZ)
    } catch {
      // Sin almacenamiento, vale solo para esta visita.
    }
  }, [])

  // Al irse de la página, que no siga hablando en otra pantalla: lo mismo
  // que Callar (con cancelar solo, la cola seguía en Firefox).
  useEffect(() => () => cortarYa(), [cortarYa])

  const voces = useMemo(
    () => enCastellano.map(v => ({ uri: v.voiceURI, nombre: v.name, idioma: v.lang })),
    [enCastellano],
  )
  const elegida = vozElegida ? { uri: vozElegida.voiceURI, nombre: vozElegida.name, idioma: vozElegida.lang } : null

  return { disponible, voces, elegida, hablando, bloqueada, fraseActual, decir, terminar, callar, desbloquear, elegir }
}
