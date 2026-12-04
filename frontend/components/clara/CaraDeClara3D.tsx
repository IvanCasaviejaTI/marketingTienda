'use client'

import { useEffect, useRef, useState, useSyncExternalStore, type CSSProperties, type MutableRefObject } from 'react'
import { useTranslation } from 'react-i18next'
import { useMovimientoReducido, type RelojDeBoca } from './CaraDeClara'
import type { EscenaDeClara } from './escena3d'
import { caraDe, type EstadoClara } from '@/lib/clara/estado'
import {
  COLOR_DE_ESTADO, CuadrosDelDiagnostico, MEDIR_DESDE_MS, MEDIR_DURANTE_MS, MEDIR_SIEMPRE_MS, TANDAS_MALAS_PARA_ACTUAR, caraAlEntrar,
  trasMedir,
  type MotivoDeRespaldo,
} from '@/lib/clara/escena3d'

/**
 * Clara en 3D (03/12/2026). Ivan: «la quiero ver con el diseño y la voz
 * realista… un humano tipo juego, que se note que es IA pero que tenga forma
 * realista, full animación, diseño que imite la realidad aumentada, la piel
 * bronceada, brillos, sombras». Linda y con presencia, pero profesional: ropa
 * de trabajo, nada sexualizado (la usa todo el equipo y la agencia).
 *
 * Un panel oscuro, como una pantalla de realidad aumentada: la rejilla y el
 * resplandor del color del estado, el anillo detrás de la cabeza, las
 * esquinas del marco, las líneas de escaneo, el chip del estado y, siempre a
 * la vista, «Asistente virtual hecha con IA». La cara la dibuja three.js
 * (components/clara/escena3d.ts, con un import dinámico: solo se baja acá).
 *
 * Usa los mismos estados que la cara dibujada y el mismo reloj de la boca
 * (la línea de visemas de la voz). Si no hay WebGL 2, si el modelo no carga
 * o si el equipo es lento (se miden los cuadros por segundo los primeros
 * segundos; primero se baja la calidad), avisa con `onFallo` y la página
 * vuelve a la cara dibujada. Con movimiento reducido, quieta.
 *
 * Con /clara?diagnostico=1 muestra arriba los cuadros por segundo, los cortes
 * y la placa de video (para medir en cualquier compu, 03/12/2026).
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

/**
 * El modo diagnóstico (/clara?diagnostico=1): arriba a la izquierda, los
 * cuadros por segundo, el peor cuadro de cada 100 (p99), los cortes (cuadros
 * de más de 50 ms), los cuadros largos que ve el navegador (LoAF), la placa
 * de video y la calidad. Para leer los números en cualquier compu en vez de
 * discutir si es la máquina o la animación. Cuenta solo la animación: ni la
 * carga ni el hueco de cambiar de pestaña o de ventana (al volver empieza de
 * cero: CuadrosDelDiagnostico, en lib/clara/escena3d.ts). Se actualiza dos
 * veces por segundo escribiendo el texto (sin React).
 */
function diagnosticoEnPantalla(panel: HTMLElement, escena: EscenaDeClara) {
  const caja = document.createElement('div')
  caja.className = 'clara3d-diagnostico'
  caja.setAttribute('aria-hidden', 'true')
  panel.appendChild(caja)
  // Los primeros cuadros no cuentan (se están compilando los shaders), igual que en el medidor.
  const medidas = new CuadrosDelDiagnostico(performance.now())
  let observador: PerformanceObserver | null = null
  try {
    observador = new PerformanceObserver(l => { for (const e of l.getEntries()) medidas.cuadroLargo(e.startTime) })
    observador.observe({ type: 'long-animation-frame' })
  } catch {
    observador = null
  }
  // Al ocultarse la pestaña o volver a verse, de cero: lo de mientras no se veía no es de la animación.
  const alCambiar = () => medidas.volver(performance.now())
  document.addEventListener('visibilitychange', alCambiar)
  const reloj = setInterval(() => {
    const r = medidas.resumen()
    const { placa, pixeles, calidad } = escena.info()
    const linea1 = r
      ? `${r.cuadrosPorSegundo.toFixed(0)} cuadros/s · p99 ${r.p99.toFixed(1)} ms · cortes ${r.cortes}` + (observador ? ` · LoAF ${r.largos}` : '')
      : 'midiendo…'
    caja.textContent = [linea1, placa, `${pixeles}x · calidad ${calidad}`].join('\n')
  }, 500)
  return {
    cuadro(ms: number) {
      medidas.cuadro(ms, performance.now(), document.visibilityState === 'visible')
    },
    soltar() {
      clearInterval(reloj)
      observador?.disconnect()
      document.removeEventListener('visibilitychange', alCambiar)
      caja.remove()
    },
  }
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
  const [cabezaY, setCabezaY] = useState<number | null>(null)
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
    let diagnostico: ReturnType<typeof diagnosticoEnPantalla> | null = null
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
    // Un lienzo nuevo en cada intento: el navegador da el mismo contexto WebGL
    // para un mismo lienzo, y el destruir() de la escena anterior (React
    // StrictMode en desarrollo, o al cambiar «reducir movimiento» con la
    // página abierta) mataba el de la nueva (revisión del 03/12/2026).
    const lienzo = document.createElement('canvas')
    lienzo.className = 'clara3d-lienzo'
    lienzo.setAttribute('aria-hidden', 'true')
    panel.appendChild(lienzo)
    const tope = setTimeout(() => { if (!escena) fallar('no_cargo') }, ESPERA_DE_CARGA_MS)
    // La escena lee la frase en cada cuadro (sin crear nada: calcula ella en qué ms va).
    const boca = () => reloj.current.frase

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
          setCabezaY(e.cabezaEnPantalla()?.y ?? null)
        }
        ajustar()
        observador = new ResizeObserver(ajustar)
        observador.observe(panel)
        e.fijar(estadoRef.current)
        if (instante !== undefined) e.congelarEn(instante)
        else {
          const medir = medirRendimiento ? medidor(e) : undefined
          if (new URLSearchParams(window.location.search).has('diagnostico')) diagnostico = diagnosticoEnPantalla(panel, e)
          const d = diagnostico
          e.arrancar(d ? ms => { medir?.(ms); d.cuadro(ms) } : medir)
        }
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
      diagnostico?.soltar()
      escena?.destruir()
      escenaRef.current = null
      lienzo.remove()
    }
    // La escena se arma una vez (y de nuevo si cambia el movimiento reducido).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reducido])

  const chip = {
    escuchando: t('clara.chipEscuchando', 'Escuchando'),
    pensando: t('clara.chipPensando', 'Pensando'),
    hablando: t('clara.chipHablando', 'Hablando'),
    descansando: t('clara.chipDescansando', 'Descansando'),
    inicio: t('clara.chipEnEspera', 'En espera'),
    en_pausa: t('clara.chipEnEspera', 'En espera'),
    sin_oido: t('clara.chipEnEspera', 'En espera'),
  }[estado]

  const estilo = {
    '--acento': COLOR_DE_ESTADO[estado],
    '--cabeza-y': cabezaY === null ? '34%' : `${(cabezaY * 100).toFixed(1)}%`,
  } as CSSProperties

  return (
    <div
      ref={panelRef}
      role="img"
      aria-label={`${t('clara.descripcion3d', 'Clara, la asistente virtual del Escuadrón Lechuza, hecha con IA y animada en 3D.')} ${descripcion ?? ''}`.trim()}
      className={`clara3d ${className ?? ''}`}
      data-estado={estado}
      data-cargando={cargando ? 'true' : 'false'}
      style={estilo}
    >
      <style>{ESTILOS}</style>
      <div className="clara3d-rejilla" aria-hidden />
      <div className="clara3d-anillo" aria-hidden>
        <svg viewBox="0 0 200 200">
          <g className="gira" fill="none" stroke="currentColor">
            <circle cx="100" cy="100" r="96" strokeWidth=".6" strokeDasharray="1 5" />
            <circle cx="100" cy="100" r="88" strokeWidth=".4" opacity=".5" />
            <path d="M100 4 v7 M196 100 h-7 M100 196 v-7 M4 100 h7" strokeWidth="1.2" />
          </g>
          <g className="arco" fill="none" stroke="currentColor">
            <path d="M100 12 A88 88 0 0 1 176 56" strokeWidth="2" strokeLinecap="round" />
          </g>
        </svg>
      </div>
      {/* El lienzo de la escena lo agrega el efecto (uno nuevo en cada intento). */}
      <div className="clara3d-hud" aria-hidden>
        <div className="lineas" />
        <div className="barrido-marco"><div className="barrido" /></div>
        <div className="esquinas">
          <svg viewBox="0 0 100 100" preserveAspectRatio="none" fill="none" stroke="currentColor" strokeWidth="1.6">
            <path d="M0 9 V0 H9" vectorEffect="non-scaling-stroke" />
            <path d="M91 0 H100 V9" vectorEffect="non-scaling-stroke" />
            <path d="M100 91 V100 H91" vectorEffect="non-scaling-stroke" />
            <path d="M9 100 H0 V91" vectorEffect="non-scaling-stroke" />
            <path d="M0 46 V54 M100 46 V54" strokeWidth=".8" opacity=".6" vectorEffect="non-scaling-stroke" />
          </svg>
        </div>
        <div className="rotulo arriba-izq"><span className="punto" />{t('clara.rotuloIa', 'Clara · IA')}</div>
        <div className="rotulo arriba-der">{t('clara.rotuloEscuadron', 'Escuadrón Lechuza')}</div>
        {cargando && <div className="cargando">{t('clara.cargando3d', 'Conectando con Clara…')}</div>}
        <div className="chip">
          <span className="ondas"><i /><i /><i /><i /><i /></span>
          <span>{chip}</span>
        </div>
        <div className="ia">{t('clara.hechaConIa', 'Asistente virtual hecha con IA')}</div>
      </div>
    </div>
  )
}

// El marco de realidad aumentada. Oscuro en el tema claro y en el oscuro: es
// una pantalla. Nada pasa por delante de la cara; con movimiento reducido,
// nada se mueve.
const ESTILOS = `
.clara3d { position: relative; aspect-ratio: 9 / 10; border-radius: 1.5rem; overflow: hidden; isolation: isolate;
  container-type: inline-size;
  background: radial-gradient(120% 80% at 50% 30%, #1e1b4b 0%, #0f172a 55%, #020617 100%);
  box-shadow: 0 24px 60px -24px rgba(30, 27, 75, .55), 0 0 0 1px rgba(99, 102, 241, .25);
  --acento-suave: color-mix(in srgb, var(--acento) 18%, transparent); }
.clara3d-rejilla { position: absolute; inset: 0; z-index: 0; pointer-events: none;
  background:
    radial-gradient(60% 45% at 50% 38%, var(--acento-suave), transparent 70%),
    linear-gradient(rgba(148, 163, 184, .07) 1px, transparent 1px) 0 0 / 28px 28px,
    linear-gradient(90deg, rgba(148, 163, 184, .07) 1px, transparent 1px) 0 0 / 28px 28px;
  -webkit-mask-image: radial-gradient(85% 75% at 50% 40%, #000 35%, transparent 100%);
  mask-image: radial-gradient(85% 75% at 50% 40%, #000 35%, transparent 100%); }
.clara3d-anillo { position: absolute; z-index: 0; width: 62%; aspect-ratio: 1; left: 50%; top: var(--cabeza-y);
  transform: translate(-50%, -50%); pointer-events: none; color: var(--acento); opacity: .55; transition: color .6s ease; }
.clara3d-anillo svg { width: 100%; height: 100%; overflow: visible; }
.clara3d-anillo .gira { transform-origin: 50% 50%; animation: clara3d-girar 40s linear infinite; }
.clara3d[data-estado="pensando"] .clara3d-anillo .gira { animation-duration: 6s; }
.clara3d-anillo .arco { opacity: 0; transition: opacity .4s; transform-origin: 50% 50%; animation: clara3d-girar 1.6s linear infinite; }
.clara3d[data-estado="pensando"] .clara3d-anillo .arco { opacity: 1; }
.clara3d-lienzo { position: absolute; inset: 0; width: 100%; height: 100%; z-index: 1; display: block;
  transition: opacity .6s ease; }
.clara3d[data-cargando="true"] .clara3d-lienzo { opacity: 0; }
.clara3d-hud { position: absolute; inset: 0; z-index: 2; pointer-events: none; color: var(--acento); }
/* El marco anima solo transform y opacity (los corre el compositor). Antes el barrido animaba «top»,
   las ondas «height» y había mezclas (mix-blend-mode, backdrop-filter) encima del lienzo: la página se
   recalculaba entera en cada cuadro (medido el 03/12/2026). La mezcla «screen» del barrido, además, nunca
   llegó a la cara: el HUD (z-index) es un grupo aparte y se mezclaba con nada. Al pasar, el barrido teñía
   la cara con una franja de borde recto; ahora una máscara quieta deja la cara afuera (el hueco sigue a la
   cabeza, --cabeza-y) y la franja se ve solo alrededor, sobre el fondo (revisión del 03/12/2026). */
.clara3d-hud .lineas { position: absolute; inset: 0; opacity: .5;
  background: repeating-linear-gradient(0deg, rgba(255,255,255,.03) 0 1px, transparent 1px 3px); }
.clara3d-hud .barrido-marco { position: absolute; inset: 0; overflow: hidden;
  -webkit-mask-image: radial-gradient(closest-side at 50% calc(var(--cabeza-y) + 8%), transparent 62%, #000 100%);
  mask-image: radial-gradient(closest-side at 50% calc(var(--cabeza-y) + 8%), transparent 62%, #000 100%); }
.clara3d-hud .barrido { position: absolute; left: 0; right: 0; height: 22%; top: 0; opacity: .45; will-change: transform;
  transform: translateY(-100%);
  background: linear-gradient(180deg, transparent, var(--acento-suave) 70%, rgba(255,255,255,.08) 98%, transparent);
  animation: clara3d-barrer 7s cubic-bezier(.45,0,.55,1) infinite; }
.clara3d-hud .esquinas { position: absolute; inset: 14px; transition: color .6s ease; }
.clara3d-hud .esquinas svg { width: 100%; height: 100%; overflow: visible; }
.clara3d-hud .rotulo { position: absolute; font: 600 10.5px/1 ui-monospace, "Cascadia Mono", Consolas, monospace; letter-spacing: .14em;
  text-transform: uppercase; color: rgba(226, 232, 240, .85); display: flex; align-items: center; gap: 7px; }
.clara3d-hud .arriba-izq { top: 28px; left: 32px; }
.clara3d-hud .arriba-der { top: 28px; right: 32px; color: rgba(165, 180, 252, .85); }
.clara3d-hud .punto { width: 7px; height: 7px; border-radius: 50%; background: var(--acento); box-shadow: 0 0 10px var(--acento);
  animation: clara3d-latir 2.4s ease-in-out infinite; }
.clara3d-hud .cargando { position: absolute; left: 50%; top: 46%; transform: translate(-50%, -50%);
  font: 600 12px/1.3 ui-monospace, "Cascadia Mono", Consolas, monospace; letter-spacing: .14em; text-transform: uppercase;
  color: rgba(226, 232, 240, .8); white-space: nowrap; animation: clara3d-latir 1.6s ease-in-out infinite; }
.clara3d-hud .chip { position: absolute; left: 50%; bottom: 34px; transform: translateX(-50%); display: flex; align-items: center; gap: 10px;
  padding: 8px 14px 8px 12px; border-radius: 999px; background: rgba(2, 6, 23, .78);
  border: 1px solid color-mix(in srgb, var(--acento) 45%, transparent); color: #e2e8f0; white-space: nowrap;
  font: 600 11px/1 ui-monospace, "Cascadia Mono", Consolas, monospace; letter-spacing: .12em; text-transform: uppercase; }
.clara3d-hud .ondas { display: flex; align-items: center; gap: 2px; height: 14px; }
.clara3d-hud .ondas i { display: block; width: 3px; border-radius: 2px; background: var(--acento); height: 100%;
  transform: scaleY(.3); animation: clara3d-onda 1.1s ease-in-out infinite; }
.clara3d-hud .ondas i:nth-child(2) { animation-delay: -.2s } .clara3d-hud .ondas i:nth-child(3) { animation-delay: -.45s }
.clara3d-hud .ondas i:nth-child(4) { animation-delay: -.7s } .clara3d-hud .ondas i:nth-child(5) { animation-delay: -.9s }
.clara3d[data-estado="pensando"] .clara3d-hud .ondas i { animation-duration: 1.8s; }
.clara3d:is([data-estado="inicio"], [data-estado="en_pausa"], [data-estado="sin_oido"], [data-estado="descansando"]) .clara3d-hud .ondas i { animation: none; }
/* «Asistente virtual hecha con IA», siempre en su renglón, debajo del chip, centrada y con fondo (se
   lee sobre la ropa). Al costado del chip se pisaban: en la página el panel mide como mucho 480 px
   (30rem) y en una notebook unos 360 (62vh), y con «Descansando» o «Standing by» ya no entraba
   (revisión del 03/12/2026). */
.clara3d-hud .ia { position: absolute; left: 50%; bottom: 8px; transform: translateX(-50%); white-space: nowrap;
  font: 600 9px/1.25 ui-monospace, "Cascadia Mono", Consolas, monospace; letter-spacing: .12em; color: rgba(148, 163, 184, .9);
  text-align: center; text-transform: uppercase; padding: 3px 9px; border-radius: 999px; background: rgba(2, 6, 23, .6); }
/* El modo diagnóstico (?diagnostico=1). */
.clara3d-diagnostico { position: absolute; left: 14px; top: 52px; z-index: 3; pointer-events: none; white-space: pre-wrap;
  font: 600 10px/1.45 ui-monospace, "Cascadia Mono", Consolas, monospace; color: #a7f3d0;
  background: rgba(2, 6, 23, .8); padding: 6px 9px; border-radius: 8px; max-width: calc(100% - 28px); overflow: hidden; }
/* Con el panel angosto (por su ancho, no el de la ventana), los rótulos de arriba más cerca del borde. */
@container (max-width: 460px) {
  .clara3d-hud .arriba-izq { left: 24px; top: 24px; } .clara3d-hud .arriba-der { right: 24px; top: 24px; }
}
@keyframes clara3d-girar { to { transform: rotate(360deg); } }
/* De arriba (-100% de su alto, fuera del panel) hasta abajo: el panel mide 100/22 veces el barrido. */
@keyframes clara3d-barrer { 0% { transform: translateY(-100%); } 60%, 100% { transform: translateY(454.5%); } }
@keyframes clara3d-latir { 50% { opacity: .35; } }
@keyframes clara3d-onda { 50% { transform: scaleY(1); } }
@media (prefers-reduced-motion: reduce) {
  .clara3d * { animation: none !important; transition: none !important; }
  .clara3d-hud .barrido { transform: translateY(318%); opacity: .3; }
}
`
