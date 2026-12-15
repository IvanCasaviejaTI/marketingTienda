'use client'

import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Ban, CheckCircle2, CircleDashed, ClipboardList, ExternalLink, FlaskConical, Hammer, Inbox, Map as MapaIcono, Presentation, Rocket, ThumbsUp, Timer, UserCheck, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { escuadronApi, type DecisionDeIvan, type EnLaPizarra, type EstadoEnLaPizarra, type LaPizarra } from '@/lib/api'
import { fechaCorta } from '@/lib/escuadron/archivo'
import { extractErrorDetail } from '@/lib/errors'

const CHIP: Record<EstadoEnLaPizarra, string> = {
  en_curso: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  anotado: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  plan_listo: 'bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-200',
  aprobado: 'bg-indigo-100 text-indigo-900 dark:bg-indigo-900/40 dark:text-indigo-200',
  para_ivan: 'bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-200',
  hecho: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
  descartado: 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400',
}

const ICONO: Record<EstadoEnLaPizarra, typeof Timer> = {
  en_curso: Hammer, anotado: CircleDashed, plan_listo: ClipboardList, aprobado: ThumbsUp, para_ivan: UserCheck,
  hecho: CheckCircle2, descartado: Ban,
}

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
export default function PizarraDelEscuadron({ onCerrar, pedido }: {
  onCerrar: () => void
  /** El pedido que se abre resaltado (el aviso de la campanita lleva a /escuadron?pedido=N). */
  pedido?: number | null
}) {
  const { t } = useTranslation()
  const [pizarra, setPizarra] = useState<LaPizarra | null>(null)
  const [error, setError] = useState<string | null>(null)
  const cerrarRef = useRef<HTMLButtonElement>(null)
  // Responder un plan: «Me parece bien» o «Quiero cambiar algo» (con qué).
  const [cambiando, setCambiando] = useState<number | null>(null)
  const [comentario, setComentario] = useState('')
  const [respondiendo, setRespondiendo] = useState<number | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  // La decisión de Ivan (0117): primero elige y después confirma, ahí mismo (sin ventanitas del navegador).
  const [eligiendo, setEligiendo] = useState<{ id: number; decision: DecisionDeIvan } | null>(null)
  const [decidiendo, setDecidiendo] = useState<number | null>(null)

  const decisionDicha = (d: DecisionDeIvan) => ({
    a_pruebas: t('escuadron.aPruebas', 'A pruebas'),
    a_produccion: t('escuadron.aProduccion', 'A producción'),
    no: t('escuadron.no', 'No'),
  }[d])

  const queHace = (d: DecisionDeIvan) => ({
    a_pruebas: t('escuadron.aPruebasQueHace', 'Lo suben al entorno de pruebas para que lo mires antes. Después decidís A producción o No.'),
    a_produccion: t('escuadron.aProduccionQueHace', 'Se publica en la plataforma para todos, si las pruebas están en verde.'),
    no: t('escuadron.noQueHace', 'Se descarta: el cambio no se publica.'),
  }[d])

  const decidir = (c: EnLaPizarra, decision: DecisionDeIvan) => {
    setDecidiendo(c.id)
    setAviso(null)
    escuadronApi.decidir(c.id, decision)
      .then(({ data }) => {
        setPizarra(p => p && { ...p, pedido: p.pedido.map(x => (x.id === data.id ? data : x)) })
        setEligiendo(null)
        setAviso(t('escuadron.decisionAnotada', 'Listo: el Escuadrón lo hace en unos minutos (de lunes a viernes, de 8 a 18) y te avisa en la campanita.'))
      })
      .catch(e => setAviso(extractErrorDetail(e, t('escuadron.decisionNoSePudo', 'No pude guardar tu decisión. Probá de nuevo.'))))
      .finally(() => setDecidiendo(null))
  }

  const responder = (c: EnLaPizarra, ok: boolean) => {
    setRespondiendo(c.id)
    setAviso(null)
    escuadronApi.responderPlan(c.id, ok, ok ? '' : comentario.trim())
      .then(({ data }) => {
        setPizarra(p => p && { ...p, pedido: p.pedido.map(x => (x.id === data.id ? data : x)) })
        setCambiando(null)
        setComentario('')
        setAviso(ok
          ? t('escuadron.planAprobado', 'Listo: el Escuadrón lo construye y después Ivan decide si se publica.')
          : t('escuadron.planACambiar', 'Listo: el Escuadrón rehace el plan con lo que dijiste.'))
      })
      .catch(e => setAviso(extractErrorDetail(e, t('escuadron.planNoSePudo', 'No pude guardar tu respuesta. Probá de nuevo.'))))
      .finally(() => setRespondiendo(null))
  }

  // El pedido del aviso, a la vista.
  useEffect(() => {
    if (pedido && pizarra) document.getElementById(`pedido-${pedido}`)?.scrollIntoView({ block: 'center' })
  }, [pedido, pizarra])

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
    plan_listo: t('escuadron.pizarraPlanListo', 'Plan listo'),
    aprobado: t('escuadron.pizarraAprobado', 'Aprobado'),
    para_ivan: t('escuadron.pizarraParaIvan', 'Para Ivan'),
    hecho: t('escuadron.pizarraHecho', 'Hecho'),
    descartado: t('escuadron.pizarraDescartado', 'Descartado'),
  }[estado] ?? estado)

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
              <li key={c.id} id={`${c.lado}-${c.id}`} className={`rounded-xl border bg-white px-3 py-2.5 shadow-sm dark:bg-slate-900 ${
                c.lado === 'pedido' && c.id === pedido ? 'border-brand-500 ring-2 ring-brand-500/30' : 'border-slate-200 dark:border-slate-700'
              } ${c.estado === 'hecho' || c.estado === 'descartado' ? 'opacity-75' : ''}`}>
                <div className="flex items-start justify-between gap-2">
                  <p className={`text-sm font-medium text-slate-900 dark:text-slate-100 ${c.estado === 'hecho' ? 'line-through decoration-slate-400' : ''}`}>{c.titulo}</p>
                  <span className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${CHIP[c.estado] ?? CHIP.anotado}`}>
                    <IconoEstado size={12} aria-hidden /> {estadoDicho(c.estado)}
                  </span>
                </div>
                {c.detalle && <p className="mt-1 whitespace-pre-line text-xs leading-relaxed text-slate-600 dark:text-slate-400">{c.detalle}</p>}
                {c.es_pedido_de_cambio && c.agente && (
                  <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                    {t('escuadron.pedidoA', 'Se lo pidieron a {{agente}}', { agente: c.agente.charAt(0).toUpperCase() + c.agente.slice(1) })}
                    {c.pantalla ? ` · ${c.pantalla}` : ''}
                  </p>
                )}
                {c.plan && (
                  <div className="mt-2 rounded-lg bg-sky-50 px-2.5 py-2 dark:bg-sky-950/30">
                    <p className="text-[11px] font-semibold text-sky-900 dark:text-sky-200">{t('escuadron.elPlan', 'El plan del Escuadrón')}</p>
                    <p className="mt-0.5 whitespace-pre-line text-xs leading-relaxed text-slate-700 dark:text-slate-300">{c.plan}</p>
                  </div>
                )}
                {c.respuesta && c.estado === 'anotado' && (
                  <p className="mt-1.5 text-[11px] text-slate-600 dark:text-slate-400">
                    {t('escuadron.pidioCambiar', 'Pidió cambiar: {{que}}', { que: c.respuesta })}
                  </p>
                )}
                {c.pr && (
                  <a href={c.pr} target="_blank" rel="noopener noreferrer" className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-brand-700 hover:underline dark:text-brand-300">
                    {t('escuadron.verElCambio', 'Ver el cambio')} <ExternalLink size={12} aria-hidden />
                  </a>
                )}
                {c.decision && c.decision_pendiente && (
                  <p className="mt-1.5 text-[11px] font-medium text-violet-800 dark:text-violet-300">
                    {t('escuadron.decisionPendiente', 'Ivan decidió «{{decision}}»: el Escuadrón lo está haciendo.', { decision: decisionDicha(c.decision) })}
                  </p>
                )}
                {c.decision_nota && !c.decision_pendiente && (
                  <p className="mt-1.5 text-[11px] text-slate-700 dark:text-slate-300">{c.decision_nota}</p>
                )}
                {c.puede_decidir && (
                  <div className="mt-2 rounded-lg border border-violet-200 bg-violet-50/70 px-2.5 py-2 dark:border-violet-900 dark:bg-violet-950/30">
                    <p className="text-[11px] font-semibold text-violet-900 dark:text-violet-200">{t('escuadron.tuDecision', 'Tu decisión')}</p>
                    {eligiendo?.id === c.id ? (
                      <div className="mt-1.5 space-y-2">
                        <p className="text-xs text-slate-700 dark:text-slate-300">
                          <strong>{decisionDicha(eligiendo.decision)}</strong>: {queHace(eligiendo.decision)}
                        </p>
                        <div className="flex flex-wrap gap-2">
                          <button type="button" disabled={decidiendo === c.id} onClick={() => decidir(c, eligiendo.decision)}
                            className="inline-flex min-h-[32px] items-center rounded-lg bg-violet-700 px-3 text-xs font-semibold text-white transition hover:bg-violet-800 disabled:opacity-50">
                            {t('escuadron.confirmarDecision', 'Confirmar «{{decision}}»', { decision: decisionDicha(eligiendo.decision) })}
                          </button>
                          <button type="button" onClick={() => setEligiendo(null)}
                            className="inline-flex min-h-[32px] items-center rounded-lg px-3 text-xs font-medium text-slate-700 hover:bg-white dark:text-slate-300 dark:hover:bg-slate-800">
                            {t('common.cancel', 'Cancelar')}
                          </button>
                        </div>
                      </div>
                    ) : (
                      <div className="mt-1.5 flex flex-wrap gap-2">
                        {(['a_pruebas', 'a_produccion', 'no'] as const).map(d => {
                          const IconoDecision = d === 'a_pruebas' ? FlaskConical : d === 'a_produccion' ? Rocket : Ban
                          const elegida = c.decision === d && c.decision_pendiente
                          return (
                            <button key={d} type="button" aria-pressed={elegida} disabled={decidiendo === c.id} onClick={() => setEligiendo({ id: c.id, decision: d })}
                              className={`inline-flex min-h-[32px] items-center gap-1.5 rounded-lg px-3 text-xs font-semibold transition disabled:opacity-50 ${
                                d === 'a_produccion'
                                  ? 'bg-violet-700 text-white hover:bg-violet-800'
                                  : 'border border-slate-300 bg-white text-slate-800 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800'
                              } ${elegida ? 'ring-2 ring-violet-500 ring-offset-1 dark:ring-offset-slate-900' : ''}`}>
                              <IconoDecision size={13} aria-hidden /> {decisionDicha(d)}
                            </button>
                          )
                        })}
                      </div>
                    )}
                  </div>
                )}
                {c.puede_responder && (
                  <div className="mt-2 space-y-2">
                    {cambiando === c.id ? (
                      <>
                        <label className="sr-only" htmlFor={`cambiar-${c.id}`}>{t('escuadron.queCambiar', '¿Qué le cambiarías?')}</label>
                        <textarea id={`cambiar-${c.id}`} value={comentario} onChange={e => setComentario(e.target.value)} rows={3} maxLength={1000}
                          placeholder={t('escuadron.queCambiar', '¿Qué le cambiarías?')}
                          className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 text-xs text-slate-800 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/25 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100" />
                        <div className="flex flex-wrap gap-2">
                          <button type="button" disabled={respondiendo === c.id || comentario.trim().length < 3} onClick={() => responder(c, false)}
                            className="inline-flex min-h-[32px] items-center rounded-lg bg-slate-900 px-3 text-xs font-medium text-white transition hover:bg-slate-700 disabled:opacity-50 dark:bg-white dark:text-slate-900">
                            {t('escuadron.mandarCambio', 'Mandar al Escuadrón')}
                          </button>
                          <button type="button" onClick={() => { setCambiando(null); setComentario('') }}
                            className="inline-flex min-h-[32px] items-center rounded-lg px-3 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
                            {t('common.cancel', 'Cancelar')}
                          </button>
                        </div>
                      </>
                    ) : (
                      <div className="flex flex-wrap gap-2">
                        <button type="button" disabled={respondiendo === c.id} onClick={() => responder(c, true)}
                          className="inline-flex min-h-[32px] items-center gap-1.5 rounded-lg bg-brand-600 px-3 text-xs font-semibold text-white transition hover:bg-brand-700 disabled:opacity-50">
                          <ThumbsUp size={13} aria-hidden /> {t('escuadron.meParecebien', 'Me parece bien')}
                        </button>
                        <button type="button" disabled={respondiendo === c.id} onClick={() => setCambiando(c.id)}
                          className="inline-flex min-h-[32px] items-center rounded-lg border border-slate-300 px-3 text-xs font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
                          {t('escuadron.quieroCambiar', 'Quiero cambiar algo')}
                        </button>
                      </div>
                    )}
                  </div>
                )}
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

  // Directo en el body y sobre el menú (z-50): adentro de la página, el velo no tapaba el menú.
  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-slate-900/40 animate-fade-in md:items-center md:p-6" onMouseDown={e => { if (e.target === e.currentTarget) onCerrar() }}>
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
          {aviso && (
            <p role="status" className="mb-3 rounded-xl bg-sky-50 px-3 py-2.5 text-sm text-sky-900 dark:bg-sky-950/40 dark:text-sky-200">{aviso}</p>
          )}
          {error ? (
            <p role="alert" className="rounded-xl bg-red-50 px-3 py-2.5 text-sm text-red-800 dark:bg-red-950/40 dark:text-red-300">{error}</p>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {columna('pizarra-pedidos', t('escuadron.pizarraPedidos', 'Lo que nos pidieron'),
                t('escuadron.pizarraPedidosBajada', 'Los pedidos que llegan (por mail o a un agente en su chat), con su plan y cómo van.'),
                Inbox, pizarra?.pedido, t('escuadron.pizarraSinPedidos', 'Por ahora no hay pedidos anotados.'))}
              {columna('pizarra-plan', t('escuadron.pizarraPlan', 'El plan'),
                t('escuadron.pizarraPlanBajada', 'Lo grande que se viene armando, paso por paso.'),
                MapaIcono, pizarra?.plan, t('escuadron.pizarraSinPlan', 'El plan todavía está en blanco.'))}
            </div>
          )}
        </div>
      </div>
    </div>,
    document.body,
  )
}
