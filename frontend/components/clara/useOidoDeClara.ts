'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { useDictado } from '@/components/ia/useDictado'
import { turnoValido } from '@/lib/clara/estado'

/**
 * El oído de Clara: la escucha de una conversación, encima del dictado del
 * navegador (useDictado). Escucha solo con la página abierta y mientras el
 * estado es «escuchando»; mientras Clara habla, no (se escucharía a sí misma).
 *
 * - Fin del turno: cada tramo que el navegador da por definitivo se suma a lo
 *   pendiente y arranca un reloj de 1,2 s de silencio; si aparece texto
 *   provisorio, el reloj se cancela (la persona sigue hablando). Al
 *   cumplirse, si vale como turno (no solo «eh», «mmm»), se manda. Si el
 *   navegador termina solo con algo pendiente (Safari y Chrome de Android lo
 *   hacen después de cada frase), se manda en ese momento.
 * - Reinicio solo: si el reconocimiento termina y todavía hay que escuchar,
 *   vuelve a arrancar a los 250 ms (hasta 5 veces por minuto). Sin permiso o
 *   sin micrófono no reintenta; sin conexión, hasta 3 veces, cada vez más
 *   espaciadas.
 * - 90 s escuchando sin que nadie hable: se pausa.
 */

export const SILENCIO_FIN_DE_TURNO_MS = 1200
export const INACTIVIDAD_MS = 90_000
const ESPERA_TRAS_HABLAR_MS = 300
const REINICIO_MS = 250
const MAX_REINICIOS_POR_MINUTO = 5
const MAX_REINTENTOS_DE_RED = 3
const FATALES = new Set(['not-allowed', 'service-not-allowed', 'audio-capture'])

export type MotivoDePausa = 'inactividad' | 'error' | 'reintentos'

export type OidoDeClara = {
  /** null hasta saberlo; false si el navegador no tiene reconocimiento de voz (Firefox). */
  disponible: boolean | null
  /** Si el micrófono está prendido. */
  escuchando: boolean
  /** Lo que va entendiendo, todavía sin confirmar. */
  provisorio: string
  /** Lo confirmado que todavía no se mandó. */
  pendiente: string
  /** El problema con el micrófono, dicho para la persona (sin permiso, sin micrófono…). */
  error: string | null
  /** Prende el micrófono ya (en el toque de «Hablar con Clara»: Safari pide un toque). */
  empezar: () => void
  /** Lo corta ya, sin mandar lo pendiente. */
  cancelar: () => void
}

export function useOidoDeClara({ escuchar, alTurno, alPausa }: {
  /** Si el estado es «escuchando». */
  escuchar: boolean
  /** La persona terminó de decir algo que vale. */
  alTurno: (texto: string) => void
  /** Hay que dejar de escuchar: nadie habla, un error del micrófono o demasiados reinicios. */
  alPausa: (motivo: MotivoDePausa, mensaje: string | null) => void
}): OidoDeClara {
  const [pendiente, setPendiente] = useState('')
  const pendienteRef = useRef('')
  const silencio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const reinicio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const inactividad = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const reinicios = useRef<number[]>([])
  const reintentosDeRed = useRef(0)
  // Si hay que escuchar (el estado) y si el corte lo pidió la página.
  const quiere = useRef(escuchar)
  const cancelado = useRef(false)
  const avisos = useRef({ alTurno, alPausa })
  useEffect(() => { avisos.current = { alTurno, alPausa } })

  const vaciar = useCallback(() => {
    pendienteRef.current = ''
    setPendiente('')
  }, [])

  /** Manda lo pendiente si vale como turno; si no («eh»), lo descarta. */
  const entregar = useCallback(() => {
    clearTimeout(silencio.current)
    const texto = pendienteRef.current.trim()
    vaciar()
    if (texto && turnoValido(texto)) avisos.current.alTurno(texto)
  }, [vaciar])

  const dictado = useDictado(tramo => {
    if (!tramo || !quiere.current) return
    pendienteRef.current = pendienteRef.current ? `${pendienteRef.current} ${tramo}` : tramo
    setPendiente(pendienteRef.current)
    clearTimeout(silencio.current)
    silencio.current = setTimeout(entregar, SILENCIO_FIN_DE_TURNO_MS)
  })
  const { empezar: empezarDictado, cancelar: cancelarDictado } = dictado

  const empezar = useCallback(() => {
    cancelado.current = false
    clearTimeout(reinicio.current)
    empezarDictado()
  }, [empezarDictado])

  /** Corta el micrófono y los relojes, y suelta lo pendiente (sin tocar el estado de React). */
  const detener = useCallback(() => {
    cancelado.current = true
    clearTimeout(silencio.current)
    clearTimeout(reinicio.current)
    clearTimeout(inactividad.current)
    pendienteRef.current = ''
    cancelarDictado()
  }, [cancelarDictado])

  const cancelar = useCallback(() => {
    detener()
    vaciar()
  }, [detener, vaciar])

  // Escuchar o no, según el estado. Al volver a escuchar (después de que
  // Clara habló), 300 ms de aire; si ya se prendió en el toque, no pasa nada.
  useEffect(() => {
    quiere.current = escuchar
    if (!escuchar) {
      detener()
      return
    }
    reinicios.current = []
    reintentosDeRed.current = 0
    cancelado.current = false
    const t = setTimeout(() => {
      // Lo que quedó de antes no se muestra.
      if (!pendienteRef.current) setPendiente('')
      empezarDictado()
    }, ESPERA_TRAS_HABLAR_MS)
    return () => clearTimeout(t)
  }, [escuchar, detener, empezarDictado])

  // Si aparece texto provisorio, la persona sigue hablando: no se cierra el turno.
  useEffect(() => {
    if (dictado.provisorio) clearTimeout(silencio.current)
    else if (pendienteRef.current && quiere.current) {
      clearTimeout(silencio.current)
      silencio.current = setTimeout(entregar, SILENCIO_FIN_DE_TURNO_MS)
    }
  }, [dictado.provisorio, entregar])

  // 90 s escuchando sin nada provisorio ni definitivo: se pausa.
  useEffect(() => {
    clearTimeout(inactividad.current)
    if (!escuchar) return
    inactividad.current = setTimeout(() => avisos.current.alPausa('inactividad', null), INACTIVIDAD_MS)
    return () => clearTimeout(inactividad.current)
  }, [escuchar, dictado.provisorio, pendiente])

  // El navegador cortó solo (después de cada frase, por silencio o por un error).
  const antes = useRef(false)
  useEffect(() => {
    const estaba = antes.current
    antes.current = dictado.escuchando
    if (!estaba || dictado.escuchando || !quiere.current || cancelado.current) return
    if (pendienteRef.current.trim()) {
      entregar()
      return
    }
    const codigo = dictado.codigoDeError
    if (codigo && FATALES.has(codigo)) {
      avisos.current.alPausa('error', dictado.error)
      return
    }
    let espera = REINICIO_MS
    if (codigo === 'network') {
      reintentosDeRed.current += 1
      if (reintentosDeRed.current > MAX_REINTENTOS_DE_RED) {
        avisos.current.alPausa('error', dictado.error)
        return
      }
      espera = 1000 * 2 ** (reintentosDeRed.current - 1)
    } else if (codigo !== 'no-speech') {
      // «No se escuchó nada» llega solo después de unos segundos de silencio:
      // no es un bucle, y la pausa por silencio es la de los 90 s.
      const ahora = Date.now()
      reinicios.current = reinicios.current.filter(t => ahora - t < 60_000)
      if (reinicios.current.length >= MAX_REINICIOS_POR_MINUTO) {
        avisos.current.alPausa('reintentos', null)
        return
      }
      reinicios.current.push(ahora)
    }
    clearTimeout(reinicio.current)
    reinicio.current = setTimeout(() => {
      if (quiere.current && !cancelado.current) empezarDictado()
    }, espera)
  }, [dictado.escuchando, dictado.codigoDeError, dictado.error, entregar, empezarDictado])

  useEffect(() => () => {
    clearTimeout(silencio.current)
    clearTimeout(reinicio.current)
    clearTimeout(inactividad.current)
  }, [])

  return {
    disponible: dictado.disponible,
    escuchando: dictado.escuchando,
    provisorio: dictado.provisorio,
    pendiente: escuchar ? pendiente : '',
    // «No se escuchó nada» no es un problema en una conversación: reinicia callada.
    error: dictado.codigoDeError === 'no-speech' ? null : dictado.error,
    empezar,
    cancelar,
  }
}
