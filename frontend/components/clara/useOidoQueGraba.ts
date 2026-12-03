'use client'

import { useCallback, useEffect, useRef, useState, useSyncExternalStore } from 'react'
import { INACTIVIDAD_MS, type MotivoDePausa, type OidoDeClara } from './useOidoDeClara'
import type { OidoLocal } from './useOidoLocal'
import { claraApi } from '@/lib/api'
import { turnoValido } from '@/lib/clara/estado'
import { MUESTRAS_POR_SEGUNDO_WAV, esElTopeDelDia, formatoDeGrabacion, remuestrear, wavPcm16 } from '@/lib/clara/audio'
import { MUESTRAS_POR_SEGUNDO_DEL_OIDO, aMono, muestrasA16k } from '@/lib/clara/oido-local'
import { problemaDelOidoDelServidor, type ProblemaDelMicrofono } from '@/lib/clara/oido'
import { nuevoDetector, paso, reempezar, type Detector } from '@/lib/clara/turno'

/**
 * El oído de Clara donde el navegador no transcribe (03/12/2026). Ivan, de
 * Firefox: «dice Te escucho pero no escucha nada: tiene que andar como
 * ChatGPT, transcribiendo en el servidor».
 *
 * - Graba el micrófono (MediaRecorder: en Firefox, OGG/Opus) y mide el
 *   volumen cada 50 ms; lib/clara/turno.ts decide cuándo empezó a hablar la
 *   persona y cuándo terminó su turno (1,2 s de silencio, como el oído del
 *   navegador).
 * - Ese pedazo de audio lo pasa a texto quien diga `quien`:
 *   - «servidor»: va a POST /clara/escuchar (Azure). Lo que no es OGG/Opus
 *     se pasa antes a WAV de 16 kHz.
 *   - «local» (sin el servicio de voz en el servidor, 03/12/2026): se pasa a
 *     16 kHz mono (OfflineAudioContext) y lo transcribe Whisper en el mismo
 *     navegador (useOidoLocal). El audio no sale de la computadora. La
 *     primera vez, antes de prender el micrófono, baja el modelo (etapa
 *     «preparando»); si no puede, se pausa y la página pide que le escriban.
 *   El texto vuelve a la página como un turno, igual que con el oído del
 *   navegador.
 * - El audio no se guarda: ni acá ni en el servidor.
 * - Sin nadie que hable, la grabación vuelve a empezar cada tanto (no se
 *   junta silencio) y a los 90 s se pausa. Mientras Clara habla no escucha
 *   (el estado no es «escuchando»).
 * - Cada vez que empieza a escuchar es una «vuelta»; pausar, ocultar la
 *   pestaña o irse la cierran. Lo que una vuelta cerrada estaba esperando (el
 *   micrófono, el oído local que se baja, el texto de un turno) se descarta
 *   al llegar: si no, al pausar y volver mientras bajaba el modelo quedaban
 *   dos micrófonos prendidos, uno sin punto rojo (revisión del 03/12/2026).
 */

const MEDIR_CADA_MS = 50
const ESPERA_TRAS_HABLAR_MS = 300
const ESPERA_DE_TEXTO_MS = 20_000

function sinSuscripcion() {
  return () => {}
}

function formato(): { tipo: string; aWav: boolean } | null {
  if (typeof window === 'undefined' || typeof MediaRecorder === 'undefined' || !navigator.mediaDevices?.getUserMedia) return null
  return formatoDeGrabacion(tipo => {
    try {
      return MediaRecorder.isTypeSupported(tipo)
    } catch {
      return false
    }
  })
}

type ContextoDeAudio = typeof AudioContext

function claseDeAudioContext(): ContextoDeAudio | null {
  if (typeof window === 'undefined') return null
  return window.AudioContext ?? (window as unknown as { webkitAudioContext?: ContextoDeAudio }).webkitAudioContext ?? null
}

/** El audio grabado, como lo acepta el servidor: OGG/Opus tal cual; lo demás, a WAV de 16 kHz. */
async function paraElServidor(grabado: Blob, aWav: boolean, ctx: AudioContext): Promise<{ audio: Blob; tipo: 'audio/ogg' | 'audio/wav' }> {
  if (!aWav) return { audio: grabado, tipo: 'audio/ogg' }
  const decodificado = await ctx.decodeAudioData(await grabado.arrayBuffer())
  const muestras = remuestrear(decodificado.getChannelData(0), decodificado.sampleRate, MUESTRAS_POR_SEGUNDO_WAV)
  return { audio: new Blob([wavPcm16(muestras, MUESTRAS_POR_SEGUNDO_WAV)], { type: 'audio/wav' }), tipo: 'audio/wav' }
}

/**
 * El audio grabado como lo escucha Whisper: 16 kHz, mono, hasta 30 s. Lo
 * remuestrea el navegador (OfflineAudioContext, que además junta los
 * canales); si no puede, la interpolación de lib/clara/audio.ts.
 */
async function paraElOidoLocal(grabado: Blob, ctx: AudioContext): Promise<Float32Array> {
  const decodificado = await ctx.decodeAudioData(await grabado.arrayBuffer())
  const cuadros = muestrasA16k(decodificado.duration)
  if (!cuadros) return new Float32Array(0)
  try {
    const Offline = window.OfflineAudioContext
      ?? (window as unknown as { webkitOfflineAudioContext?: typeof OfflineAudioContext }).webkitOfflineAudioContext
    const offline = new Offline(1, cuadros, MUESTRAS_POR_SEGUNDO_DEL_OIDO)
    const fuente = offline.createBufferSource()
    fuente.buffer = decodificado
    fuente.connect(offline.destination)
    fuente.start()
    const remuestreado = await offline.startRendering()
    return remuestreado.getChannelData(0).slice()
  } catch {
    const canales = Array.from({ length: decodificado.numberOfChannels }, (_, i) => decodificado.getChannelData(i))
    return remuestrear(aMono(canales), decodificado.sampleRate, MUESTRAS_POR_SEGUNDO_DEL_OIDO).slice(0, cuadros)
  }
}

export function useOidoQueGraba({ escuchar, quien, local, alTurno, alPausa }: {
  escuchar: boolean
  /** Quién pasa a texto lo grabado: el servidor (Azure) o el mismo navegador (el oído local). */
  quien: 'servidor' | 'local'
  /** El oído local (useOidoLocal): lo usa si `quien` es «local». */
  local: OidoLocal
  alTurno: (texto: string) => boolean
  alPausa: (motivo: MotivoDePausa) => void
}): OidoDeClara {
  const disponible = useSyncExternalStore(sinSuscripcion, () => formato() !== null, () => null)
  const [escuchando, setEscuchando] = useState(false)
  const [etapa, setEtapa] = useState<NonNullable<OidoDeClara['etapa']>>('esperando')
  const [problema, setProblema] = useState<ProblemaDelMicrofono | null>(null)

  const avisos = useRef({ alTurno, alPausa })
  useEffect(() => { avisos.current = { alTurno, alPausa } })
  const quienYLocal = useRef({ quien, local })
  useEffect(() => { quienYLocal.current = { quien, local } })
  // Si la página quiere que escuche y si este oído está prendido.
  const quiere = useRef(escuchar)
  const activo = useRef(false)
  // La vuelta de escucha en curso: soltar() la cierra (ver arriba).
  const vuelta = useRef(0)
  const flujo = useRef<MediaStream | null>(null)
  const ctx = useRef<AudioContext | null>(null)
  const analizador = useRef<AnalyserNode | null>(null)
  const grabador = useRef<MediaRecorder | null>(null)
  const trozos = useRef<Blob[]>([])
  const detector = useRef<Detector | null>(null)
  const medidor = useRef<ReturnType<typeof setInterval> | undefined>(undefined)
  const inactividad = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const pedido = useRef<AbortController | null>(null)

  /**
   * Corta todo (el micrófono también: se apaga el indicador del navegador),
   * sin avisar y sin tocar el estado de React (lo que se ve depende además
   * de `escuchar`).
   */
  const soltar = useCallback(() => {
    activo.current = false
    vuelta.current++
    clearInterval(medidor.current)
    clearTimeout(inactividad.current)
    const g = grabador.current
    grabador.current = null
    if (g) {
      g.ondataavailable = null
      g.onstop = null
      if (g.state !== 'inactive') {
        try { g.stop() } catch { /* ya estaba parado */ }
      }
    }
    trozos.current = []
    flujo.current?.getTracks().forEach(p => p.stop())
    flujo.current = null
    analizador.current = null
    pedido.current?.abort()
    pedido.current = null
  }, [])

  /** Corta todo y lo dice. */
  const detener = useCallback(() => {
    soltar()
    setEscuchando(false)
    setEtapa('esperando')
  }, [soltar])

  const pausar = useCallback((motivo: MotivoDePausa) => {
    detener()
    avisos.current.alPausa(motivo)
  }, [detener])

  const programarInactividad = useCallback(() => {
    clearTimeout(inactividad.current)
    inactividad.current = setTimeout(() => { if (activo.current) pausar('inactividad') }, INACTIVIDAD_MS)
  }, [pausar])

  /** Una grabación nueva sobre el mismo micrófono (lo de antes se descarta). */
  const grabarDeNuevo = useCallback(() => {
    const f = formato()
    const stream = flujo.current
    if (!f || !stream) return
    trozos.current = []
    const g = new MediaRecorder(stream, { mimeType: f.tipo })
    g.ondataavailable = e => { if (e.data.size) trozos.current.push(e.data) }
    g.start(250)
    grabador.current = g
    const ahora = performance.now()
    detector.current = detector.current ? reempezar(detector.current, ahora) : nuevoDetector(ahora)
  }, [])

  /**
   * Lo pasa a texto el oído local. null si no anda (la página ya lo sabe:
   * deja de usarlo y pide que le escriban); '' si el audio no se pudo leer
   * (como no haber oído: sigue escuchando).
   */
  const transcribirAca = useCallback(async (grabado: Blob, contexto: AudioContext): Promise<string | null> => {
    let muestras: Float32Array
    try {
      muestras = await paraElOidoLocal(grabado, contexto)
    } catch {
      return ''
    }
    if (!muestras.length) return ''
    try {
      return await quienYLocal.current.local.transcribir(muestras)
    } catch {
      return null
    }
  }, [])

  /**
   * Pasa a texto lo grabado en la vuelta `mia`. null si hubo un problema (y ya
   * se pausó) o si esa vuelta ya se cerró (no dice nada).
   */
  const transcribir = useCallback(async (grabado: Blob, mia: number): Promise<string | null> => {
    const f = formato()
    const contexto = ctx.current
    if (!f || !contexto) return ''
    if (quienYLocal.current.quien === 'local') return transcribirAca(grabado, contexto)
    const ctrl = new AbortController()
    pedido.current = ctrl
    const tope = setTimeout(() => ctrl.abort(), ESPERA_DE_TEXTO_MS)
    try {
      const { audio, tipo } = await paraElServidor(grabado, f.aWav, contexto)
      const r = await claraApi.escuchar(audio, tipo, ctrl.signal)
      if (r.ok) {
        const cuerpo = await r.json().catch(() => null)
        return typeof cuerpo?.texto === 'string' ? cuerpo.texto : ''
      }
      // Muy largo o un audio raro: no se entendió, sigue escuchando. Lo
      // demás se dice con lo que es (el servicio, el tope del día, el apuro).
      const cuerpo = r.status === 429 ? await r.json().catch(() => null) : null
      const problema = problemaDelOidoDelServidor(r.status, esElTopeDelDia(cuerpo))
      if (problema === null) return ''
      if (mia !== vuelta.current) return null
      setProblema(problema)
      pausar('error')
      return null
    } catch {
      if (mia !== vuelta.current || !activo.current) return null
      setProblema('sin_conexion')
      pausar('error')
      return null
    } finally {
      clearTimeout(tope)
      if (pedido.current === ctrl) pedido.current = null
    }
  }, [pausar, transcribirAca])

  /** Terminó el turno: se para la grabación y el audio se pasa a texto. */
  const cerrarTurno = useCallback(() => {
    const g = grabador.current
    if (!g) return
    grabador.current = null
    setEtapa('transcribiendo')
    const mia = vuelta.current
    // Si mientras lo pasa a texto pausaron (y quizás volvieron), se descarta.
    const sigue = () => mia === vuelta.current && activo.current
    g.onstop = async () => {
      const f = formato()
      const grabado = new Blob(trozos.current, { type: f?.tipo ?? 'audio/ogg' })
      trozos.current = []
      const texto = await transcribir(grabado, mia)
      if (!sigue() || texto === null) return
      // Si vale como turno y la página lo toma, Clara piensa (y este oído se corta).
      if (turnoValido(texto) && avisos.current.alTurno(texto.trim())) return
      if (!sigue()) return
      setEtapa('esperando')
      grabarDeNuevo()
    }
    try { g.stop() } catch { /* ya estaba parado */ }
  }, [transcribir, grabarDeNuevo])

  const empezarYa = useCallback(async () => {
    if (activo.current) return
    const f = formato()
    const Clase = claseDeAudioContext()
    if (!f || !Clase) return
    activo.current = true
    const mia = ++vuelta.current
    /** Si esta vuelta sigue en pie (nadie pausó ni empezó otra mientras se esperaba). */
    const sigue = () => mia === vuelta.current && quiere.current
    /** Se cortó mientras se esperaba: suelta lo que consiguió y, si nadie empezó otra vuelta, queda apagado. */
    const abandonar = (stream?: MediaStream) => {
      stream?.getTracks().forEach(p => p.stop())
      if (mia === vuelta.current) activo.current = false
    }
    setProblema(null)
    setEscuchando(false)
    // El contexto de audio se arma (o se despierta) en el toque, antes de
    // esperar el micrófono: después ya no cuenta como toque.
    try {
      ctx.current ??= new Clase()
      void ctx.current.resume?.()
    } catch {
      activo.current = false
      setProblema('no_deja')
      avisos.current.alPausa('error')
      return
    }
    /** El micrófono, o null si no se pudo (y ya se dijo por qué y se pausó). */
    const abrirMicrofono = async (): Promise<MediaStream | null> => {
      try {
        return await navigator.mediaDevices.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
        })
      } catch (e) {
        // Si ya la cortaron, no hay nada que decir (y no se toca la vuelta nueva).
        if (!sigue()) {
          abandonar()
          return null
        }
        const nombre = (e as { name?: string })?.name
        activo.current = false
        setEtapa('esperando')
        setProblema(nombre === 'NotAllowedError' || nombre === 'SecurityError' ? 'sin_permiso'
          : nombre === 'NotFoundError' || nombre === 'OverconstrainedError' ? 'sin_microfono' : 'se_corto')
        avisos.current.alPausa('error')
        return null
      }
    }
    // El oído local, si todavía no está listo, antes de escuchar: primero se
    // fija que haya micrófono y permiso (sin eso no tiene sentido bajar nada)
    // y lo suelta; después baja el modelo la primera vez (la página muestra el
    // avance) o lo saca de la caché.
    const { quien, local } = quienYLocal.current
    if (quien === 'local' && local.fase.fase !== 'listo') {
      setEtapa('preparando')
      const prueba = await abrirMicrofono()
      if (!prueba) return
      prueba.getTracks().forEach(p => p.stop())
      if (!sigue()) {
        abandonar()
        return
      }
      const listo = await local.preparar()
      if (!sigue()) {
        // Lo cortaron mientras se preparaba (lo bajado queda para la próxima).
        abandonar()
        return
      }
      if (!listo) {
        // No pudo: la página deja de usarlo y pide que le escriban.
        activo.current = false
        setEtapa('esperando')
        avisos.current.alPausa('error')
        return
      }
    }
    const stream = await abrirMicrofono()
    if (!stream) return
    if (!sigue()) {
      // Lo cortaron mientras se pedía el micrófono.
      abandonar(stream)
      return
    }
    flujo.current = stream
    const contexto = ctx.current!
    const fuente = contexto.createMediaStreamSource(stream)
    const a = contexto.createAnalyser()
    a.fftSize = 1024
    fuente.connect(a)
    analizador.current = a
    grabarDeNuevo()
    setEscuchando(true)
    setEtapa('esperando')
    programarInactividad()
    const datos = new Float32Array(a.fftSize)
    clearInterval(medidor.current)
    medidor.current = setInterval(() => {
      const an = analizador.current
      if (!an || !grabador.current || !detector.current) return
      an.getFloatTimeDomainData(datos)
      let suma = 0
      for (let i = 0; i < datos.length; i++) suma += datos[i] * datos[i]
      const { detector: d, evento } = paso(detector.current, Math.sqrt(suma / datos.length), performance.now())
      detector.current = d
      if (evento === 'empezo') {
        setEtapa('oyendo')
        programarInactividad()
      } else if (evento === 'fin' || evento === 'muy_largo') {
        cerrarTurno()
      } else if (evento === 'reempezar') {
        const g = grabador.current
        grabador.current = null
        g.ondataavailable = null
        try { g.stop() } catch { /* ya estaba parado */ }
        setEtapa('esperando')
        grabarDeNuevo()
      }
    }, MEDIR_CADA_MS)
  }, [grabarDeNuevo, programarInactividad, cerrarTurno])

  const empezar = useCallback(() => { void empezarYa() }, [empezarYa])

  const cancelar = useCallback(() => {
    detener()
    setProblema(null)
  }, [detener])

  // Escuchar o no, según el estado: al volver a escuchar (después de que
  // Clara habló), 300 ms de aire; si ya se prendió en el toque, no pasa nada.
  useEffect(() => {
    quiere.current = escuchar
    if (!escuchar) {
      soltar()
      return
    }
    const t = setTimeout(() => { void empezarYa() }, ESPERA_TRAS_HABLAR_MS)
    return () => clearTimeout(t)
  }, [escuchar, soltar, empezarYa])

  // Al irse de la página: el micrófono y el contexto de audio, cerrados.
  useEffect(() => () => {
    soltar()
    void ctx.current?.close().catch(() => {})
    ctx.current = null
  }, [soltar])

  return {
    disponible,
    escuchando: escuchar && escuchando,
    provisorio: '',
    pendiente: '',
    problema,
    etapa: escuchar ? etapa : 'esperando',
    empezar,
    cancelar,
  }
}
