'use client'

import { useEffect, useRef, useState } from 'react'
import { CheckCircle2, CircleDashed, Inbox, Map as MapaIcono, Presentation, Timer, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { escuadronApi, type EnLaPizarra, type EstadoEnLaPizarra, type LaPizarra } from '@/lib/api'
import { fechaCorta } from '@/lib/escuadron/archivo'
import { extractErrorDetail } from '@/lib/errors'

const CHIP: Record<EstadoEnLaPizarra, string> = {
  en_curso: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  anotado: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  hecho: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
}

const ICONO: Record<EstadoEnLaPizarra, typeof Timer> = { en_curso: Timer, anotado: CircleDashed, hecho: CheckCircle2 }

/**
 * La pizarra de la oficina (Ivan, 15/12/2026: «La pizarra es un pizarrón que
 * yo te pido que armes dentro de la oficina del escuadrón lechuza»): se abre
 * al tocar el pizarrón (o con el botón «La pizarra»). Dos columnas: lo que nos
 * pidieron y el plan grande, cada cosa con cómo va. La escriben los agentes
 * (Valentina anota lo que le piden por mail); acá se lee.
 *
 * Es un diálogo: se cierra con la X, con Escape o tocando afuera, y el foco
 * vuelve a donde estaba (lo resuelve la página).
 */
export default function PizarraDelEscuadron({ onCerrar }: { onCerrar: () => void }) {
  const { t } = useTranslation()
  const [pizarra, setPizarra] = useState<LaPizarra | null>(null)
  const [error, setError] = useState<string | null>(null)
  const cerrarRef = useRef<HTMLButtonElement>(null)

  useEffect(() => { cerrarRef.current?.focus() }, [])

  useEffect(() => {
    let vale = true
    escuadronApi.pizarra()
      .then(({ data }) => { if (vale) setPizarra(data) })
      .catch(e => { if (vale) setError(extractErrorDetail(e, t('escuadron.pizarraNoSePudo', 'No pude leer la pizarra. Probá de nuevo en un rato.'))) })
    return () => { vale = false }
  }, [t])

  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => { if (e.key === 'Escape') onCerrar() }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [onCerrar])

  const estadoDicho = (estado: EstadoEnLaPizarra) => ({
    en_curso: t('escuadron.pizarraEnCurso', 'En curso'),
    anotado: t('escuadron.pizarraAnotado', 'Anotado'),
    hecho: t('escuadron.pizarraHecho', 'Hecho'),
  }[estado])

  const columna = (id: string, titulo: string, bajada: string, Icono: typeof Inbox, cosas: EnLaPizarra[] | undefined, vacio: string) => (
    <section aria-labelledby={id} className="flex min-h-0 flex-col rounded-2xl border border-slate-200 bg-slate-50/60 dark:border-slate-700 dark:bg-slate-800/40">
      <header className="flex items-start gap-2 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
        <Icono size={18} className="mt-0.5 shrink-0 text-brand-600 dark:text-brand-300" aria-hidden />
        <div className="min-w-0">
          <h3 id={id} className="text-sm font-semibold text-slate-900 dark:text-slate-100">{titulo}</h3>
          <p className="text-xs text-slate-600 dark:text-slate-400">{bajada}</p>
        </div>
      </header>
      {!cosas ? (
        <div aria-hidden className="m-4 h-24 animate-pulse rounded-xl bg-slate-200/70 motion-reduce:animate-none dark:bg-slate-700/60" />
      ) : cosas.length === 0 ? (
        <p className="px-4 py-6 text-center text-sm text-slate-600 dark:text-slate-400">{vacio}</p>
      ) : (
        <ul className="space-y-2 overflow-y-auto p-3">
          {cosas.map(c => {
            const IconoEstado = ICONO[c.estado] ?? CircleDashed
            return (
              <li key={c.id} className={`rounded-xl border border-slate-200 bg-white px-3 py-2.5 shadow-sm dark:border-slate-700 dark:bg-slate-900 ${c.estado === 'hecho' ? 'opacity-75' : ''}`}>
                <div className="flex items-start justify-between gap-2">
                  <p className={`text-sm font-medium text-slate-900 dark:text-slate-100 ${c.estado === 'hecho' ? 'line-through decoration-slate-400' : ''}`}>{c.titulo}</p>
                  <span className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${CHIP[c.estado] ?? CHIP.anotado}`}>
                    <IconoEstado size={12} aria-hidden /> {estadoDicho(c.estado)}
                  </span>
                </div>
                {c.detalle && <p className="mt-1 whitespace-pre-line text-xs leading-relaxed text-slate-600 dark:text-slate-400">{c.detalle}</p>}
                {(c.quien || c.actualizado) && (
                  <p className="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">
                    {c.quien ? t('escuadron.pizarraLoPidio', 'Lo pidió {{quien}}', { quien: c.quien }) : null}
                    {c.quien && c.actualizado ? ' · ' : null}
                    {c.actualizado ? fechaCorta(c.actualizado) : null}
                  </p>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )

  return (
    <div className="fixed inset-0 z-[40] flex items-end justify-center bg-slate-900/40 animate-fade-in md:items-center md:p-6" onMouseDown={e => { if (e.target === e.currentTarget) onCerrar() }}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="titulo-de-la-pizarra"
        className="flex max-h-[92vh] w-full flex-col overflow-hidden rounded-t-2xl border border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl dark:border-slate-700 dark:bg-slate-900 md:max-h-[min(46rem,calc(100vh-3rem))] md:max-w-4xl md:rounded-2xl md:pb-0"
      >
        <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300">
            <Presentation size={20} aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <h2 id="titulo-de-la-pizarra" className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {t('escuadron.pizarraTitulo', 'La pizarra del Escuadrón')}
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {t('escuadron.pizarraBajada', 'Lo que nos pidieron y el plan: qué está en curso, qué está anotado y qué ya se hizo.')}
            </p>
          </div>
          <button ref={cerrarRef} type="button" onClick={onCerrar} aria-label={t('common.close', 'Cerrar')}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-600 transition hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
            <X size={20} aria-hidden />
          </button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto p-4">
          {error ? (
            <p role="alert" className="rounded-xl bg-red-50 px-3 py-2.5 text-sm text-red-800 dark:bg-red-950/40 dark:text-red-300">{error}</p>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {columna('pizarra-pedidos', t('escuadron.pizarraPedidos', 'Lo que nos pidieron'),
                t('escuadron.pizarraPedidosBajada', 'Los pedidos que llegan (por mail o en la plataforma), con cómo van.'),
                Inbox, pizarra?.pedido, t('escuadron.pizarraSinPedidos', 'Por ahora no hay pedidos anotados.'))}
              {columna('pizarra-plan', t('escuadron.pizarraPlan', 'El plan'),
                t('escuadron.pizarraPlanBajada', 'Lo grande que se viene armando, paso por paso.'),
                MapaIcono, pizarra?.plan, t('escuadron.pizarraSinPlan', 'El plan todavía está en blanco.'))}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
