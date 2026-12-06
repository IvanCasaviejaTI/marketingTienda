'use client'

import { useEffect, useRef, useState, useSyncExternalStore, type MutableRefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { useMovimientoReducido, type RelojDeBoca } from './CaraDeClara'
import type { EscenaDeClara } from './escena3d'
import { caraDe, type EstadoClara } from '@/lib/clara/estado'
import { msDeLaFrase, nivelDeLaFrase } from '@/lib/clara/audio'
import {
  MEDIR_DESDE_MS, MEDIR_DURANTE_MS, MEDIR_SIEMPRE_MS, TANDAS_MALAS_PARA_ACTUAR, caraAlEntrar, trasMedir,
  type MotivoDeRespaldo,
} from '@/lib/clara/escena3d'

/**
 * Clara en 3D (03/12/2026). Ivan: «la quiero ver con el diseño y la voz
 * realista… un humano tipo juego, que se note que es IA pero que tenga forma
 * realista, full animación, diseño que imite la realidad aumentada, la piel
 * bronceada, brillos, sombras». Linda y con presencia, pero profesional: ropa
 * de trabajo, nada sexualizado (la usa todo el equipo y la agencia).
 *
 * Una presentación simple, integrada con el resto de Core Tienda. La cara la
 * dibuja three.js (components/clara/escena3d.ts, con un import dinámico: solo
 * se baja acá).
 *
 * Usa los mismos estados que la cara dibujada y el mismo reloj de la boca
 * (la línea de visemas de la voz). Si no hay WebGL 2, si el modelo no carga
 * o si el equipo es lento (se miden los cuadros por segundo los primeros
 * segundos; primero se baja la calidad), avisa con `onFallo` y la página
 * vuelve a la cara dibujada. Con movimiento reducido, conserva la boca
 * sincronizada con la voz y omite los movimientos decorativos.
 */

const MODELO = '/clara/clara.glb'
/** Si en este tiempo no cargó, la cara dibujada. */
const ESPERA_DE_CARGA_MS = 20_000
const CLAVE_LENTA = 'clara-3d-lenta'

function sinSuscripcion() {
  return () => {}
}

/** Si el navegador tiene WebGL 2 (three.js no anda sin él). El contexto de la prueba se suelta enseguida. */
export function hayWebGL2(): boolean {
  try {
    const gl = document.createElement('canvas').getContext('webgl2')
    gl?.getExtension('WEBGL_lose_context')?.loseContext()
    return !!gl
  } catch {
    return false
  }
}

function leerLenta(): number | null {
  try {
    const v = Number(localStorage.getItem(CLAVE_LENTA))
    return Number.isFinite(v) && v > 0 ? v : null
  } catch {
    return null
  }
}

function guardarLenta() {
  try {
    localStorage.setItem(CLAVE_LENTA, String(Date.now()))
  } catch {
    // Sin almacenamiento: la próxima vez vuelve a medir.
  }
}

let decidida: '3d' | 'svg' | null = null
/** Qué cara se intenta en esta visita (en el servidor, null). */
export function useCaraAlEntrar(): '3d' | 'svg' | null {
  return useSyncExternalStore(
    sinSuscripcion,
    () => (decidida ??= caraAlEntrar({ webgl2: hayWebGL2(), lentaEn: leerLenta(), ahora: Date.now() })),
    () => null,
  )
}

function esMovil(): boolean {
  try {
    return window.matchMedia('(pointer: coarse)').matches || window.innerWidth < 640
  } catch {
    return false
  }
}

export default function CaraDeClara3D({
  estado,
  conError = false,
  hablando = false,
  reloj,
  descripcion,
  onFallo,
  onLista,
  instante,
  medirRendimiento = true,
  className,
}: {
  estado: EstadoClara
  conError?: boolean
  /** Si la voz está sonando (la boca se mueve solo con la voz). */
  hablando?: boolean
  /** El reloj de la voz (el mismo que mueve la cara dibujada). */
  reloj: MutableRefObject<RelojDeBoca>
  /** El estado, dicho (para el lector de pantalla). */
  descripcion?: string
  /** No se puede la 3D: la página vuelve a la cara dibujada. */
  onFallo: (motivo: MotivoDeRespaldo) => void
  /** Ya se ve. */
  onLista?: () => void
  /** Para capturas: la escena quieta en ese segundo. */
  instante?: number
  /** Medir los cuadros por segundo al empezar (las capturas no lo necesitan). */
  medirRendimiento?: boolean
  className?: string
}) {
  const { t } = useTranslation()
  const reducido = useMovimientoReducido()
  const panelRef = useRef<HTMLDivElement>(null)
  const escenaRef = useRef<EscenaDeClara | null>(null)
  const [cargando, setCargando] = useState(true)
  const cara = caraDe(estado, conError)

  // Lo último que dijo la página, para la escena (que vive fuera de React).
  const estadoRef = useRef({ cara, estado, hablando })
  useEffect(() => {
    estadoRef.current = { cara, estado, hablando }
    escenaRef.current?.fijar(estadoRef.current)
  }, [cara, estado, hablando])
  const avisos = useRef({ onFallo, onLista })
  useEffect(() => { avisos.current = { onFallo, onLista } })

  useEffect(() => {
    const panel = panelRef.current
    if (!panel) return
    let vivo = true
    let escena: EscenaDeClara | null = null
    let observador: ResizeObserver | null = null
    const fallar = (motivo: MotivoDeRespaldo) => {
      if (!vivo) return
      vivo = false
      // En esta visita no se vuelve a intentar (la plataforma no recarga al cambiar de pantalla).
      decidida = 'svg'
      avisos.current.onFallo(motivo)
    }
    if (!hayWebGL2()) {
      fallar('sin_webgl')
      return
    }
    // Un lienzo nuevo en cada intento evita reutilizar un contexto WebGL que
    // React StrictMode o un cambio de preferencia ya hubiera liberado.
    const lienzo = document.createElement('canvas')
    lienzo.className = 'clara3d-lienzo'
    lienzo.setAttribute('aria-hidden', 'true')
    panel.appendChild(lienzo)
    const tope = setTimeout(() => { if (!escena) fallar('no_cargo') }, ESPERA_DE_CARGA_MS)
    const boca = () => {
      const f = reloj.current.frase
      if (!f) return null
      const ms = msDeLaFrase(f, performance.now())
      return { linea: f.linea, ms, texto: f.texto, nivel: nivelDeLaFrase(f, ms) }
    }

    import('./escena3d')
      .then(({ crearEscena }) => crearEscena(lienzo, { url: MODELO, reducido, movil: esMovil(), boca }))
      .then(e => {
        if (!vivo) {
          e.destruir()
          return
        }
        escena = e
        escenaRef.current = e
        clearTimeout(tope)
        const ajustar = () => {
          const r = panel.getBoundingClientRect()
          e.ajustar(r.width, r.height)
        }
        ajustar()
        observador = new ResizeObserver(ajustar)
        observador.observe(panel)
        e.fijar(estadoRef.current)
        if (instante !== undefined) e.congelarEn(instante)
        else e.arrancar(medirRendimiento ? medidor(e) : undefined)
        setCargando(false)
        avisos.current.onLista?.()
      })
      .catch(err => {
        console.warn('Clara 3D: no se pudo cargar la escena', err)
        fallar('no_cargo')
      })

    // Se miden los cuadros toda la visita: si es lenta o se traba, primero
    // menos calidad y, si sigue, la cara dibujada (y se recuerda unos días).
    // Al principio decide con la primera tanda; después, con tandas más
    // largas y solo si salen mal dos seguidas (un corte suelto no alcanza).
    // Ivan (03/12/2026): «los movimientos están trancados»: antes se medía
    // solo los primeros 3 segundos y por la mediana, que no ve los cortes.
    function medidor(e: EscenaDeClara) {
      let desde = performance.now()
      let calidad: 'alta' | 'baja' = 'alta'
      let primera = true
      let malas = 0
      let duraciones: number[] = []
      let listo = false
      return (ms: number) => {
        if (listo || !vivo) return
        const transcurrido = performance.now() - desde
        if (primera && transcurrido < MEDIR_DESDE_MS) return
        if (ms < 1000) duraciones.push(ms)
        const dura = primera ? MEDIR_DESDE_MS + MEDIR_DURANTE_MS : MEDIR_SIEMPRE_MS
        if (transcurrido < dura) return
        const que = trasMedir(duraciones, calidad)
        duraciones = []
        desde = performance.now()
        if (que === 'medir_de_nuevo') return
        if (que === 'seguir') {
          primera = false
          malas = 0
          return
        }
        malas++
        if (!primera && malas < TANDAS_MALAS_PARA_ACTUAR) return
        primera = false
        malas = 0
        if (que === 'bajar') {
          calidad = 'baja'
          e.bajarCalidad()
        } else {
          listo = true
          guardarLenta()
          fallar('lenta')
        }
      }
    }

    return () => {
      vivo = false
      clearTimeout(tope)
      observador?.disconnect()
      escena?.destruir()
      escenaRef.current = null
      lienzo.remove()
    }
    // La escena se arma una vez (y de nuevo si cambia el movimiento reducido).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reducido])

  return (
    <div
      ref={panelRef}
      role="img"
      aria-label={`${t('clara.descripcion3d', 'Clara, asistente del equipo.')} ${descripcion ?? ''}`.trim()}
      className={`clara3d ${className ?? ''}`}
      data-estado={estado}
      data-cargando={cargando ? 'true' : 'false'}
    >
      <style>{ESTILOS}</style>
      {/* El lienzo de la escena lo agrega el efecto (uno nuevo en cada intento). */}
      {cargando && <div className="clara3d-cargando">{t('clara.cargando3d', 'Conectando con Clara…')}</div>}
    </div>
  )
}

// Un fondo neutro y liviano para que la cara siga el lenguaje visual de Core Tienda.
const ESTILOS = `
.clara3d { position: relative; aspect-ratio: 9 / 10; overflow: hidden; isolation: isolate;
  border: 1px solid #e2e8f0; border-radius: 1rem; background: #f8fafc;
  box-shadow: 0 8px 24px -20px rgba(15, 23, 42, .35); }
.dark .clara3d { border-color: #334155; background: #1e293b; }
.clara3d-lienzo { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
.clara3d[data-cargando="true"] .clara3d-lienzo { opacity: 0; }
.clara3d-cargando { position: absolute; inset: 0; display: grid; place-items: center; color: #64748b;
  background: rgba(248, 250, 252, .88); font: 500 13px/1.4 system-ui, sans-serif; }
.dark .clara3d-cargando { color: #cbd5e1; background: rgba(30, 41, 59, .88); }
`
