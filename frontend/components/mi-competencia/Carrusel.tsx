'use client'

import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'

/**
 * Una fila de tarjetas que se corre de costado (Ivan, 15/12/2026: «múltiples
 * tarjetas en un carrusel… horizontal»). Con el trackpad o Shift + rueda se
 * corre sola; las flechas de arriba avanzan de a una pantalla.
 */
export default function Carrusel({ id, titulo, cuenta, children }: {
  id?: string
  titulo: string
  /** Lo que va al lado del título, más tenue («12 campañas»). */
  cuenta?: string
  children: ReactNode
}) {
  const { t } = useTranslation()
  const pista = useRef<HTMLUListElement>(null)
  const [puede, setPuede] = useState({ atras: false, adelante: false })

  const medir = useCallback(() => {
    const el = pista.current
    if (!el) return
    const atras = el.scrollLeft > 4
    const adelante = el.scrollLeft + el.clientWidth < el.scrollWidth - 4
    setPuede(p => (p.atras === atras && p.adelante === adelante ? p : { atras, adelante }))
  }, [])

  useEffect(() => {
    const el = pista.current
    if (!el) return
    medir()
    if (typeof ResizeObserver === 'undefined') return
    const ro = new ResizeObserver(medir)
    ro.observe(el)
    return () => ro.disconnect()
  }, [medir, children])

  const mover = (sentido: 1 | -1) => {
    const el = pista.current
    if (el) el.scrollBy({ left: sentido * Math.max(200, el.clientWidth - 64), behavior: 'smooth' })
  }

  const flecha = 'flex h-8 w-8 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-700 transition hover:bg-slate-50 disabled:opacity-35 disabled:hover:bg-white dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800'

  return (
    <section id={id} aria-label={titulo} className="min-w-0 scroll-mt-4">
      <div className="mb-2 flex items-center justify-between gap-3">
        <h3 className="min-w-0 truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
          {titulo}
          {cuenta && <span className="ml-2 font-normal text-slate-500 dark:text-slate-400">{cuenta}</span>}
        </h3>
        {(puede.atras || puede.adelante) && (
          <div className="flex shrink-0 gap-1">
            <button type="button" onClick={() => mover(-1)} disabled={!puede.atras} className={flecha}
              aria-label={t('miCompetencia.anteriores', 'Anteriores')}>
              <ChevronLeft size={16} aria-hidden />
            </button>
            <button type="button" onClick={() => mover(1)} disabled={!puede.adelante} className={flecha}
              aria-label={t('miCompetencia.siguientes', 'Siguientes')}>
              <ChevronRight size={16} aria-hidden />
            </button>
          </div>
        )}
      </div>
      <ul ref={pista} onScroll={medir}
        className="-mx-1 flex snap-x snap-mandatory scroll-px-1 gap-3 overflow-x-auto px-1 pb-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {children}
      </ul>
    </section>
  )
}
