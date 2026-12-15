'use client'

import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { RobotMascot, RobotMini } from '@/components/RobotMascot'
import RetratoPixel from '@/components/escuadron/RetratoPixel'
import { CatTiCarita, CatTiMascota } from '@/components/escuadron/precursores/CatTi'
import { DogTiMascot, DogTiMini } from '@/components/escuadron/precursores/DogTi'
import { PRECURSORES, periodoDicho, vecesDicho, type ClaveDePrecursor, type Precursor } from '@/lib/escuadron/precursores'

/** La cara chica de cada uno, quieta, para el cuadrito. */
function Carita({ clave }: { clave: ClaveDePrecursor }) {
  if (clave === 'dona_tina') return <RobotMini variant="tina" />
  if (clave === 'tinin') return <RobotMini variant="tinin" />
  if (clave === 'dogti') return <DogTiMini />
  return <CatTiCarita size={40} />
}

/** Cada uno entero y animado, como de costumbre. */
function Animado({ clave }: { clave: ClaveDePrecursor }) {
  if (clave === 'dona_tina') return <RobotMascot size={120} variant="tina" />
  if (clave === 'tinin') return <RobotMascot size={120} variant="tinin" />
  if (clave === 'dogti') return <DogTiMascot size={120} />
  return <CatTiMascota size={110} trabajando />
}

/**
 * El cuadro de honor de la oficina: un cuadrito por cada precursor (Doña
 * Tina, Tinín, DogTi y CatTi), colgado como en una pared. Tocándolo se abre
 * chico, con su animación de siempre, lo que hacía, cuánto trabajó y quién
 * sigue con lo suyo.
 */
export default function CuadroDeHonor() {
  const { t } = useTranslation()
  const [abierto, setAbierto] = useState<Precursor | null>(null)
  const botones = useRef<Record<string, HTMLButtonElement | null>>({})

  const cerrar = () => {
    const antes = abierto?.clave
    setAbierto(null)
    if (antes) setTimeout(() => botones.current[antes]?.focus(), 0)
  }

  return (
    <section aria-labelledby="cuadro-de-honor">
      <h2 id="cuadro-de-honor" className="text-sm font-semibold text-slate-900 dark:text-slate-100">
        {t('escuadron.cuadroDeHonor', 'Cuadro de honor')}
      </h2>
      <p className="mb-3 text-xs text-slate-600 dark:text-slate-400">
        {t('escuadron.cuadroDeHonorBajada', 'Los precursores: los primeros agentes de Core Tienda. Lo suyo lo siguen Valentina, Lucía y Ramiro.')}
      </p>
      <ul className="flex flex-wrap gap-5">
        {PRECURSORES.map(p => (
          <li key={p.clave}>
            <button type="button" ref={el => { botones.current[p.clave] = el }} onClick={() => setAbierto(p)}
              aria-label={t('escuadron.verPrecursor', 'Ver a {{nombre}}', { nombre: p.nombre })}
              className="group flex flex-col items-center gap-1.5 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-900">
              {/* El marco: madera, con el clavo arriba. */}
              <span className="relative">
                <span aria-hidden className="absolute -top-2 left-1/2 h-1.5 w-1.5 -translate-x-1/2 rounded-full bg-slate-500" />
                <span className="flex h-[4.5rem] w-[4.5rem] items-center justify-center rounded-sm border-[5px] border-amber-800 bg-amber-50 shadow-md transition group-hover:-rotate-2 group-hover:shadow-lg dark:border-amber-700 dark:bg-slate-800">
                  <Carita clave={p.clave} />
                </span>
              </span>
              {/* La plaquita dorada. */}
              <span className="rounded-sm bg-amber-200 px-1.5 py-px text-[11px] font-semibold text-amber-950 shadow-sm dark:bg-amber-300">
                {p.nombre}
              </span>
            </button>
          </li>
        ))}
      </ul>
      {abierto && <PrecursorAbierto precursor={abierto} onCerrar={cerrar} />}
    </section>
  )
}

function PrecursorAbierto({ precursor: p, onCerrar }: { precursor: Precursor; onCerrar: () => void }) {
  const { t } = useTranslation()
  const marco = useRef<HTMLDivElement>(null)

  useEffect(() => {
    marco.current?.focus()
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar() }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [onCerrar])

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
