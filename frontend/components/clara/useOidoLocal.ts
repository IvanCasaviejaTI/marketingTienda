'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { urlsDelMotor } from './motor-del-oido'
import {
  BYTES_TOTALES, CACHE_DEL_MODELO, CACHE_DEL_MOTOR, DESCARGA_COLGADA_MS, SIN_EMPEZAR, alAvisoDelOido, faltaBajar,
  type FaseDelOido, type MensajeDelOido, type PedidoAlOido,
} from '@/lib/clara/oido-local'

/**
 * El oído local de Clara desde la página (03/12/2026): arma el worker que
 * pasa la voz a texto en el navegador (oido-local.worker.ts) recién cuando
 * hace falta, y cuenta en qué está (bajando, «ya casi», listo, no pudo).
 *
 * - Al entrar no baja nada: solo mira, en la caché del navegador, cuánto
 *   falta bajar (para decirlo y para no arrancar sola si falta).
 * - `preparar()` (en el toque del micrófono) crea el worker y baja el
 *   modelo; se puede llamar muchas veces: prepara una sola.
 * - Si no pudo (no se bajó, el equipo no puede, o falla al pasar a texto),
 *   queda «no_pudo» por el resto de la visita y la página pide que le
 *   escriban.
 * - Si la descarga se cuelga (30 s sin avanzar: DESCARGA_COLGADA_MS), no
 *   pudo bajarse: se cierra el worker (corta lo que estaba bajando) y la
 *   página pide recargar.
 */

export type OidoLocal = {
  fase: FaseDelOido
  /** Lo que falta bajar (bytes) antes de poder escuchar; null mientras no se sabe. */
  faltan: number | null
  /** Baja y arma el modelo (una sola vez). true cuando está listo; false si no pudo. */
  preparar: () => Promise<boolean>
  /** Pasa a texto el audio (16 kHz, mono). Falla si el oído no anda. */
  transcribir: (muestras: Float32Array) => Promise<string>
}

/** Cuánto falta bajar según la caché del navegador (sin crear cachés ni bajar nada). */
async function cuantoFalta(): Promise<number> {
  try {
    const claves: string[] = []
    for (const nombre of [CACHE_DEL_MODELO, CACHE_DEL_MOTOR]) {
      if (!(await caches.has(nombre))) continue
      const cache = await caches.open(nombre)
      claves.push(...(await cache.keys()).map(r => r.url))
    }
    return faltaBajar(claves, urlsDelMotor().wasm)
  } catch {
    // Sin caché (una ventana privada): hay que bajar todo.
    return BYTES_TOTALES
  }
}

type Pendiente = { ok: (texto: string) => void; mal: (e: Error) => void }

export function useOidoLocal(enUso: boolean): OidoLocal {
  const [fase, setFase] = useState<FaseDelOido>(SIN_EMPEZAR)
  const [faltan, setFaltan] = useState<number | null>(null)
  const worker = useRef<Worker | null>(null)
  const preparando = useRef<Promise<boolean> | null>(null)
  const pendientes = useRef(new Map<number, Pendiente>())
  const ultimo = useRef(0)
  // El vigía de la descarga: si no avanza, no pudo.
  const vigia = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  // Si este es el oído de la visita: cuánto falta bajar (una vez).
  useEffect(() => {
    if (!enUso || faltan !== null) return
    let vigente = true
    void cuantoFalta().then(f => { if (vigente) setFaltan(f) })
    return () => { vigente = false }
  }, [enUso, faltan])

  const noPudo = useCallback((motivo: 'descarga' | 'equipo') => {
    clearTimeout(vigia.current)
    setFase(f => alAvisoDelOido(f, { tipo: 'no_pudo', motivo, detalle: '' }))
    pendientes.current.forEach(p => p.mal(new Error('El oído local no anda')))
    pendientes.current.clear()
    worker.current?.terminate()
    worker.current = null
  }, [])

  const preparar = useCallback((): Promise<boolean> => {
    if (preparando.current) return preparando.current
    preparando.current = new Promise<boolean>(resolver => {
      let w: Worker
      try {
        w = new Worker(new URL('./oido-local.worker.ts', import.meta.url), { type: 'module' })
      } catch {
        noPudo('equipo')
        resolver(false)
        return
      }
      worker.current = w
      // Bajado todo («ya casi»: arma el modelo), ya no se vigila.
      let bajado = false
      const vigilar = () => {
        clearTimeout(vigia.current)
        vigia.current = setTimeout(() => {
          noPudo('descarga')
          resolver(false)
        }, DESCARGA_COLGADA_MS)
      }
      vigilar()
      w.onmessage = ({ data }: MessageEvent<MensajeDelOido>) => {
        if (data.tipo === 'texto' || data.tipo === 'fallo') {
          const p = pendientes.current.get(data.id)
          pendientes.current.delete(data.id)
          if (data.tipo === 'texto') p?.ok(data.texto)
          else {
            p?.mal(new Error(data.detalle))
            // Si no puede pasar a texto, no va a poder la próxima: que le escriban.
            noPudo('equipo')
          }
          return
        }
        if (data.tipo === 'no_pudo') {
          noPudo(data.motivo)
          resolver(false)
          return
        }
        // Mientras baja, cada avance vuelve a dar tiempo.
        if (data.tipo === 'progreso' && !bajado) vigilar()
        if (data.tipo === 'cargando' || data.tipo === 'listo') {
          bajado = true
          clearTimeout(vigia.current)
        }
        setFase(f => alAvisoDelOido(f, data))
        if (data.tipo === 'listo') resolver(true)
      }
      // El worker no cargó (no llegó su archivo, o el navegador no lo deja).
      w.onerror = () => {
        noPudo('descarga')
        resolver(false)
      }
      const pedido: PedidoAlOido = { tipo: 'preparar', motor: urlsDelMotor() }
      w.postMessage(pedido)
    })
    return preparando.current
  }, [noPudo])

  const transcribir = useCallback((muestras: Float32Array): Promise<string> => {
    const w = worker.current
    if (!w) return Promise.reject(new Error('El oído local no está preparado'))
    const id = ++ultimo.current
    return new Promise<string>((ok, mal) => {
      pendientes.current.set(id, { ok, mal })
      const pedido: PedidoAlOido = { tipo: 'transcribir', id, muestras }
      w.postMessage(pedido, [muestras.buffer])
    })
  }, [])

  // Al irse de la página: el worker se cierra (lo bajado queda en la caché).
  useEffect(() => () => {
    clearTimeout(vigia.current)
    pendientes.current.forEach(p => p.mal(new Error('Se fue de la página')))
    pendientes.current.clear()
    worker.current?.terminate()
    worker.current = null
    preparando.current = null
  }, [])

  return { fase, faltan, preparar, transcribir }
}
