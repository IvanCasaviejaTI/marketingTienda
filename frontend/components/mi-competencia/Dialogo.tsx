'use client'

import { useEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'
import { useTranslation } from 'react-i18next'

/**
 * El marco de los diálogos de Mi competencia (el perfil y la planificación):
 * abajo en el celular, al centro en la notebook. Se cierra con la X, con
 * Escape o tocando afuera; el foco arranca en lo primero que se puede tocar.
 */
export default function Dialogo({ id, titulo, bajada, icono, pie, onCerrar, children }: {
  id: string
  titulo: string
  bajada?: string
  icono: ReactNode
  /** Los botones de abajo (Guardar, Cancelar). */
  pie?: ReactNode
  onCerrar: () => void
  children: ReactNode
}) {
  const { t } = useTranslation()
  const cuerpo = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const primero = cuerpo.current?.querySelector<HTMLElement>('textarea, input, select, button')
    primero?.focus()
  }, [])

  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar() }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [onCerrar])

  // Directo en el body y sobre el menú (z-50): adentro de la página, el velo no tapaba el menú ni la barra de arriba.
  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-slate-900/40 animate-fade-in md:items-center md:p-6"
      onMouseDown={e => { if (e.target === e.currentTarget) onCerrar() }}>
      <div role="dialog" aria-modal="true" aria-labelledby={id}
        className="flex max-h-[92vh] w-full flex-col overflow-hidden rounded-t-2xl border border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl dark:border-slate-700 dark:bg-slate-900 md:max-h-[min(48rem,calc(100vh-3rem))] md:max-w-2xl md:rounded-2xl md:pb-0">
        <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-100 text-brand-700 dark:bg-brand-500/15 dark:text-brand-200">
            {icono}
          </span>
          <div className="min-w-0 flex-1">
            <h2 id={id} className="text-base font-semibold text-slate-900 dark:text-slate-100">{titulo}</h2>
            {bajada && <p className="text-xs text-slate-600 dark:text-slate-400">{bajada}</p>}
          </div>
          <button type="button" onClick={onCerrar} aria-label={t('common.close', 'Cerrar')}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-600 transition hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
            <X size={20} aria-hidden />
          </button>
        </div>
        <div ref={cuerpo} className="min-h-0 flex-1 space-y-5 overflow-y-auto p-4">{children}</div>
        {pie && <div className="flex shrink-0 flex-wrap justify-end gap-2 border-t border-slate-200 px-4 py-3 dark:border-slate-700">{pie}</div>}
      </div>
    </div>,
    document.body,
  )
}
