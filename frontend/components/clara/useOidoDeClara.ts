'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { useDictado } from '@/components/ia/useDictado'
import { turnoValido } from '@/lib/clara/estado'
import {
  CUENTA_NUEVA, alCortarseLaEscucha, problemaDelMicrofono, seguirEscuchando,
  type CuentaDeReinicios, type ProblemaDelMicrofono,
} from '@/lib/clara/oido'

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
 * - Reinicio solo: si el reconocimiento termina, todavía hay que escuchar y
 *   no quedó un turno para mandar (nada, una muletilla, o la página no lo
 *   tomó), vuelve a arrancar (lib/clara/oido.ts decide cuándo y hasta
 *   cuántas veces). Sin permiso o sin micrófono no reintenta.
 * - 90 s escuchando sin que nadie hable: se pausa.
 */

export const SILENCIO_FIN_DE_TURNO_MS = 1200
export const INACTIVIDAD_MS = 90_000
const ESPERA_TRAS_HABLAR_MS = 300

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
  /** Lo que no anda del micrófono (sin permiso, sin micrófono…); la página lo dice con sus palabras. */
  problema: ProblemaDelMicrofono | null
  /** El código crudo del último error del reconocimiento (para saber si el del navegador no anda). */
  codigo?: string | null
  /**
   * El oído que graba (el del servidor o el local): si está oyendo voz o
   * pasándola a texto; el local, además, si se está preparando (la primera
   * vez baja el modelo) y todavía no prendió el micrófono.
   */
  etapa?: 'preparando' | 'esperando' | 'oyendo' | 'transcribiendo'
  /** Prende el micrófono ya (en el toque de «Hablar con Clara»: Safari pide un toque). */
  empezar: () => void
  /** Lo corta ya, sin mandar lo pendiente. */
  cancelar: () => void
}

export function useOidoDeClara({ escuchar, alTurno, alPausa }: {
  /** Si el estado es «escuchando». */
  escuchar: boolean
  /**
   * La persona terminó de decir algo que vale. Devuelve si la página lo tomó:
   * si no (por ejemplo, todavía se está cerrando el pedido anterior), el oído
   * sigue escuchando.
   */
  alTurno: (texto: string) => boolean
  /** Hay que dejar de escuchar: nadie habla, un error del micrófono o demasiados reinicios. */
  alPausa: (motivo: MotivoDePausa) => void
}): OidoDeClara {
  const [pendiente, setPendiente] = useState('')
  const pendienteRef = useRef('')
  const silencio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const reinicio = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const inactividad = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const cuenta = useRef<CuentaDeReinicios>(CUENTA_NUEVA)
  // Si hay que escuchar (el estado) y si el corte lo pidió la página.
  const quiere = useRef(escuchar)
  const cancelado = useRef(false)
  const avisos = useRef({ alTurno, alPausa })
  useEffect(() => { avisos.current = { alTurno, alPausa } })

  const vaciar = useCallback(() => {
    pendienteRef.current = ''
    setPendiente('')
  }, [])

  /** Manda lo pendiente si vale como turno («eh» no) y devuelve si la página lo tomó. Lo pendiente se suelta igual. */
  const entregar = useCallback((): boolean => {
    clearTimeout(silencio.current)
    const texto = pendienteRef.current.trim()
    vaciar()
    return turnoValido(texto) && avisos.current.alTurno(texto)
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
    cuenta.current = CUENTA_NUEVA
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
    inactividad.current = setTimeout(() => avisos.current.alPausa('inactividad'), INACTIVIDAD_MS)
    return () => clearTimeout(inactividad.current)
  }, [escuchar, dictado.provisorio, pendiente])

  // El navegador cortó solo (después de cada frase, por silencio o por un error).
  const antes = useRef(false)
  useEffect(() => {
    const estaba = antes.current
    antes.current = dictado.escuchando
    if (!estaba || dictado.escuchando || !quiere.current || cancelado.current) return
    clearTimeout(silencio.current)
    const codigo = dictado.codigoDeError
    const ahora = Date.now()
    const texto = pendienteRef.current
    vaciar()
    let decision = alCortarseLaEscucha(texto, codigo, cuenta.current, ahora)
    if (decision.que === 'turno') {
      if (avisos.current.alTurno(decision.texto)) return
      // La página no lo tomó: hay que seguir escuchando igual.
      decision = seguirEscuchando(codigo, cuenta.current, ahora)
    }
    if (decision.que === 'pausar') {
      avisos.current.alPausa(decision.motivo)
      return
    }
    cuenta.current = decision.cuenta
    clearTimeout(reinicio.current)
    reinicio.current = setTimeout(() => {
      if (quiere.current && !cancelado.current) empezarDictado()
    }, decision.esperaMs)
  }, [dictado.escuchando, dictado.codigoDeError, vaciar, empezarDictado])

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
    problema: problemaDelMicrofono(dictado.codigoDeError),
    codigo: dictado.codigoDeError,
    empezar,
    cancelar,
  }
}
