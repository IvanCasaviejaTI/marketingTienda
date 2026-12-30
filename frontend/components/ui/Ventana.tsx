'use client'
// El marco común de las ventanas (22/12/2026, Clientes VIP: comparar dos grupos, cargar el archivo, bajar el Excel,
// registrar una acción, la ficha de un cliente y el filtro en el celular). Sale de lo que ya había en el repo:
// useDialogo del calendario (el foco entra, Tab da la vuelta adentro y vuelve al botón que la abrió; pila para dos
// ventanas) y el armado del diálogo de Mi competencia (directo en el body, Escape y el velo). Lo nuevo:
//  - debajo de 768 px ocupa toda la pantalla (100dvh, con el lugar del notch y de la barra del iPhone); arriba,
//    centrada con un ancho máximo y 8 px de radio;
//  - el velo es gris liso, sin desenfoque (Lucía), y va arriba de la burbuja de Valentina (CAPA_DE_UNA_VENTANA);
//  - `bloqueada`: mientras sube o baja algo no se cierra con Escape ni tocando afuera, y la X dice que hay que esperar;
//  - guarda el botón que la abrió: Safari no le da el foco a un botón al tocarlo, y sin eso el foco no volvía;
//  - en oscuro el velo es negro (el gris de antes, sobre las tarjetas slate-900, quedaba del mismo color que la
//    ventana: no se separaba de lo de atrás);
//  - `intentoDeCerrar`: «atrás» (el gesto de Android) mientras trabaja no la cierra; quien la abre suma uno y la
//    ventana avisa que hay que esperar. Que «atrás» la cierre lo maneja quien la abre (lib/ventana.ts, el historial).
//  - `hoja` (29/12/2026, la salud de la oficina): en el celular sube desde abajo, como una hoja (la misma animación
//    que el editor del calendario); en la compu, igual que siempre. Las que no la piden quedan como estaban.
//  - `ancho="enorme"` (30/12/2026, la salud de la oficina entera en una ventana): en la compu, hasta 72rem, para un
//    tablero con columnas; las demás quedan con su ancho.
//  - `arriba` (30/12/2026, la ficha de un cliente VIP, con pestañas): en la compu va arriba y no centrada, así al
//    cambiar de pestaña crece o se achica hacia abajo y lo de arriba (la barra de pestañas) no se mueve debajo del
//    mouse. Las que no la piden quedan como estaban.
// Lo puro (qué hace cada tecla, a quién vuelve el foco, la pila) está probado en lib/ventana.test.ts.
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode, type RefObject } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useDialogo } from '@/components/calendario/useDialogo'
import { CAPA_DE_UNA_VENTANA } from '@/lib/chat/conversacion'
import { accionDeLaTecla, accionDelVelo, origenDelFoco, pilaDeVentanas } from '@/lib/ventana'

/** El último botón (o link) que se tocó: en Safari, tocarlo no le da el foco. */
let ultimoTocado: HTMLElement | null = null
if (typeof document !== 'undefined') {
  document.addEventListener('pointerdown', (e) => {
    const b = (e.target as Element | null)?.closest?.('button, a[href], [role="button"], summary')
    if (b instanceof HTMLElement) ultimoTocado = b
  }, true)
}

const pila = pilaDeVentanas<string>()

const ANCHOS = { chica: 'md:max-w-xl', media: 'md:max-w-2xl', grande: 'md:max-w-4xl', enorme: 'md:max-w-6xl' } as const

export default function Ventana({
  titulo, bajada, onCerrar, children, pie, bloqueada = false, avisoBloqueada, ancho = 'media', inicial, intentoDeCerrar = 0,
  hoja = false, arriba = false,
}: {
  titulo: ReactNode
  bajada?: ReactNode
  onCerrar: () => void
  children: ReactNode
  /** Los botones de abajo (en el celular quedan a mano del pulgar). */
  pie?: ReactNode
  /** Mientras trabaja (lee, sube, baja): no se cierra con Escape, el velo ni la X. */
  bloqueada?: boolean
  /** Lo que dice si se intenta cerrar mientras está bloqueada. */
  avisoBloqueada?: string
  ancho?: keyof typeof ANCHOS
  /** Dónde arranca el foco (si no, en la ventana misma: el lector de pantalla lee el título). */
  inicial?: RefObject<HTMLElement | null>
  /** Sube cuando se intentó cerrar desde afuera (con «atrás») mientras está bloqueada: avisa que hay que esperar. */
  intentoDeCerrar?: number
  /** En el celular (donde ocupa toda la pantalla) entra subiendo desde abajo, como una hoja. */
  hoja?: boolean
  /** En la compu va arriba, no centrada (con pestañas: cambiar de una a otra no mueve lo de arriba). */
  arriba?: boolean
}) {
  const { t } = useTranslation()
  const id = useId()
  const caja = useRef<HTMLDivElement>(null)
  const [avisando, setAvisando] = useState(false)
  // Lo último, para los oyentes (Escape) sin volver a armarlos en cada cambio.
  const actual = useRef({ bloqueada, onCerrar })
  useLayoutEffect(() => { actual.current = { bloqueada, onCerrar } })

  // Antes de que useDialogo guarde de dónde venía el foco: si quedó en el body (Safari), el botón que se tocó.
  useLayoutEffect(() => {
    const activo = document.activeElement as HTMLElement | null
    const destino = origenDelFoco(activo, document.body, ultimoTocado, (x) => document.contains(x) && !caja.current?.contains(x))
    if (destino && destino !== activo) destino.focus({ preventScroll: true })
  }, [])
  useDialogo(true, caja, inicial)

  useEffect(() => {
    pila.abrir(id)
    const tecla = (e: KeyboardEvent) => {
      const accion = accionDeLaTecla(e.key, { arriba: pila.arriba(id), bloqueada: actual.current.bloqueada })
      if (!accion) return
      e.preventDefault()
      e.stopPropagation()
      if (accion === 'cerrar') actual.current.onCerrar()
      else setAvisando(true)
    }
    document.addEventListener('keydown', tecla)
    return () => { document.removeEventListener('keydown', tecla); pila.cerrar(id) }
  }, [id])

  // Cuando termina de trabajar, el aviso de esperar ya no corre (se mira al dibujar: el patrón de React para lo que
  // sale de una prop).
  const [bloqueadaAntes, setBloqueadaAntes] = useState(bloqueada)
  if (bloqueadaAntes !== bloqueada) {
    setBloqueadaAntes(bloqueada)
    if (!bloqueada) setAvisando(false)
  }
  const [intentoAntes, setIntentoAntes] = useState(intentoDeCerrar)
  if (intentoAntes !== intentoDeCerrar) {
    setIntentoAntes(intentoDeCerrar)
    if (bloqueada) setAvisando(true)
  }

  const intentarCerrar = () => {
    if (accionDelVelo(bloqueada) === 'cerrar') onCerrar()
    else setAvisando(true)
  }
  const aviso = avisoBloqueada ?? t('ventana.esperar')

  if (typeof document === 'undefined') return null
  return createPortal(
    <div className={`fixed inset-0 ${CAPA_DE_UNA_VENTANA} flex items-stretch justify-center bg-slate-900/40 dark:bg-black/70 motion-safe:animate-[fadeIn_150ms_ease-out] ${arriba ? 'md:items-start md:px-6 md:pb-6 md:pt-[6vh]' : 'md:items-center md:p-6'}`}
         onMouseDown={(e) => { if (e.target === e.currentTarget) intentarCerrar() }}>
      <div ref={caja} role="dialog" aria-modal="true" aria-labelledby={`${id}-titulo`} aria-describedby={bajada ? `${id}-bajada` : undefined}
           tabIndex={-1} aria-busy={bloqueada || undefined}
           className={`flex h-[100dvh] w-full flex-col bg-white outline-none dark:bg-slate-900 md:h-auto ${arriba ? 'md:max-h-[min(54rem,calc(94dvh-1.5rem))]' : 'md:max-h-[min(54rem,calc(100dvh-3rem))]'} md:rounded-lg md:border md:border-slate-200 md:shadow-xl md:dark:border-slate-700 ${ANCHOS[ancho]} ${hoja ? 'max-md:motion-safe:animate-sheet-up' : ''}`}>
        <div className="flex shrink-0 items-start gap-3 border-b border-slate-200 pl-4 pr-2 pb-2 pt-[max(0.5rem,env(safe-area-inset-top))] dark:border-slate-800 md:pl-5 md:pr-3 md:pt-3">
          <div className="min-w-0 flex-1 pt-2">
            <h2 id={`${id}-titulo`} className="text-base font-semibold text-slate-900 dark:text-slate-100">{titulo}</h2>
            {bajada && <p id={`${id}-bajada`} className="mt-0.5 text-sm text-slate-600 dark:text-slate-400">{bajada}</p>}
          </div>
          <button type="button" onClick={intentarCerrar} aria-disabled={bloqueada || undefined}
                  aria-label={bloqueada ? aviso : t('common.close', 'Cerrar')} title={bloqueada ? aviso : t('common.close', 'Cerrar')}
                  className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-md text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800 md:h-10 md:w-10 ${bloqueada ? 'opacity-50' : ''}`}>
            <X size={18} aria-hidden />
          </button>
        </div>
        {avisando && bloqueada && (
          <p role="status" className="shrink-0 border-b border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-900 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-200 md:px-5">
            {aviso}
          </p>
        )}
        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-4 md:px-5">{children}</div>
        {pie && (
          <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 border-t border-slate-200 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] dark:border-slate-800 md:px-5">
            {pie}
          </div>
        )}
      </div>
    </div>,
    document.body,
  )
}
