'use client'

import { useEffect, useRef } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { RobotMascot } from '@/components/RobotMascot'
import RetratoPixel from '@/components/escuadron/RetratoPixel'
import { CatTiMascota } from '@/components/escuadron/precursores/CatTi'
import { DogTiMascot } from '@/components/escuadron/precursores/DogTi'
import { PRECURSORES, periodoDicho, vecesDicho, type ClaveDePrecursor } from '@/lib/escuadron/precursores'

/** Cada uno entero y animado, como de costumbre. */
function Animado({ clave }: { clave: ClaveDePrecursor }) {
  if (clave === 'dona_tina') return <RobotMascot size={120} variant="tina" />
  if (clave === 'tinin') return <RobotMascot size={120} variant="tinin" />
  if (clave === 'dogti') return <DogTiMascot size={120} />
  return <CatTiMascota size={110} trabajando />
}

/**
 * Los cuadros de los precursores (Doña Tina, Tinín, DogTi y CatTi) cuelgan en
 * la pared de la oficina, dentro del dibujo (Ivan, 15/12/2026: «la idea es que
 * los cuadros estén dentro de la oficina, colgados»; lib/escuadron/escena.ts,
 * CUADROS). Tocando uno se abre esto, chico: su animación de siempre, lo que
 * hacía, cuánto trabajó y quién sigue con lo suyo.
 */
export function PrecursorAbierto({ clave, onCerrar }: { clave: string; onCerrar: () => void }) {
  const { t } = useTranslation()
  const marco = useRef<HTMLDivElement>(null)
  const p = PRECURSORES.find(x => x.clave === clave)

  // El foco entra y, al cerrar, vuelve a donde estaba sin mover la página (30/12/2026: un focus() a secas la desplaza
  // hasta el botón, y cerrar una ventana de la oficina no tiene que llevarte a otro lado).
  useEffect(() => {
    const antes = document.activeElement as HTMLElement | null
    marco.current?.focus({ preventScroll: true })
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar() }
    window.addEventListener('keydown', alTeclear)
    return () => { window.removeEventListener('keydown', alTeclear); antes?.focus?.({ preventScroll: true }) }
  }, [onCerrar])

  if (!p) return null
  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-900/50 p-4 animate-fade-in"
      onMouseDown={e => { if (e.target === e.currentTarget) onCerrar() }}>
      <div ref={marco} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="precursor-abierto"
        className="relative w-full max-w-sm rounded-sm border-[8px] border-amber-800 bg-amber-50 p-5 text-center shadow-panel outline-none dark:border-amber-700 dark:bg-slate-900">
        <button type="button" onClick={onCerrar} aria-label={t('common.close', 'Cerrar')}
          className="absolute right-1.5 top-1.5 flex h-8 w-8 items-center justify-center rounded-md text-slate-600 transition hover:bg-amber-100 dark:text-slate-300 dark:hover:bg-slate-800">
          <X size={16} aria-hidden />
        </button>
        <div className="flex justify-center py-2"><Animado clave={p.clave} /></div>
        <h3 id="precursor-abierto" className="text-lg font-bold text-slate-900 dark:text-slate-50">{p.nombre}</h3>
        <p className="text-xs text-slate-600 dark:text-slate-400">{p.apodo} · {periodoDicho(p.desde, p.hasta)}</p>
        <p className="mt-3 text-sm text-slate-800 dark:text-slate-200">{p.queHacia}</p>
        <p className="mt-2 text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">{vecesDicho(p)}</p>
        <div className="mt-4 flex items-center justify-center gap-2 rounded-md bg-white/70 px-3 py-2 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
          <RetratoPixel clave={p.heredo.clave} tamano={28} />
          <span>{t('escuadron.loSigue', 'Lo suyo lo sigue {{nombre}}, en {{donde}}.', { nombre: p.heredo.nombre, donde: p.heredo.donde })}</span>
        </div>
      </div>
    </div>,
    document.body,
  )
}

/**
 * Para el teclado y el lector de pantalla (el dibujo no se recorre con Tab):
 * los mismos cuadros como botones, que se ven solo cuando tienen el foco.
 */
export default function CuadrosParaElTeclado({ onAbrir }: { onAbrir: (clave: string) => void }) {
  const { t } = useTranslation()
  return (
    <nav aria-label={t('escuadron.cuadroDeHonor', 'Cuadro de honor')} className="sr-only focus-within:not-sr-only">
      <p className="text-xs text-slate-600 dark:text-slate-400">
        {t('escuadron.cuadrosEnLaPared', 'En la pared, los cuadros de los precursores:')}
      </p>
      <ul className="mt-1 flex flex-wrap gap-2">
        {PRECURSORES.map(p => (
          <li key={p.clave}>
            <button type="button" onClick={() => onAbrir(p.clave)} className="btn-secondary min-h-[36px] text-xs">
              {t('escuadron.verPrecursor', 'Ver a {{nombre}}', { nombre: p.nombre })}
            </button>
          </li>
        ))}
      </ul>
    </nav>
  )
}
