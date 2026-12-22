'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { AlertTriangle, ArrowRight, ExternalLink, GanttChart, List, UserCheck, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { proyectosApi, type LosProyectosDelEscuadron, type ProyectoDelEscuadron } from '@/lib/api'
import { ddmm, escala as armarEscala, estaAtrasada, etapaNombrada, nombreDeEtapa, tituloCorto } from '@/lib/escuadron/proyectos'
import { extractErrorDetail } from '@/lib/errors'
import DetalleDeLaEtapa from './DetalleDeLaEtapa'
import LineaDeTiempo, { ESTILO, FichaDeEstado, MarcaDeAtraso, RAYADO, TEXTO_ATRASADO, useTextosDeEtapa } from './LineaDeTiempo'

/** Cada cuánto se vuelve a leer mientras la pestaña está a la vista. */
const CADA_MS = 60_000

/**
 * «Proyectos», al lado de la pizarra (Ivan, 22/12/2026: «tendríamos que armar un cronograma para ver cómo van los
 * proyectos, cuánto se demora, una línea de tiempo de progreso de cada proyecto que estamos realizando, todo con
 * seguimiento»). Arriba, lo que espera a Ivan. Por proyecto, el porcentaje (ponderado por etapas), cuántas etapas se
 * publicaron y una línea de resumen; en la notebook, la línea de tiempo (lo estimado contra lo real, la marca de hoy y
 * lo atrasado) o, con «Ver como lista», una tabla; en el celular, una lista con barras de progreso. Al tocar una etapa
 * se abre su detalle, con sus tarjetas, sus PR y su historial.
 *
 * Es un diálogo como la pizarra: se cierra con la X, con Escape (si el detalle está abierto, primero el detalle) o
 * tocando afuera, y el foco vuelve a donde estaba (lo resuelve la página).
 */
export default function ProyectosDelEscuadron({ onCerrar, onAbrirPedido, esIvan = false, proyecto: proyectoInicial = null }: {
  onCerrar: () => void
  /** Cierra esto y abre la pizarra en esa tarjeta. */
  onAbrirPedido: (tarjeta: number) => void
  /** Si mira Ivan: «Te toca a vos». */
  esIvan?: boolean
  /** La clave del proyecto que se muestra primero (/escuadron?proyecto=clave). */
  proyecto?: string | null
}) {
  const { t } = useTranslation()
  const textos = useTextosDeEtapa()
  const [datos, setDatos] = useState<LosProyectosDelEscuadron | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [abierta, setAbierta] = useState<number | null>(null)
  const [comoLista, setComoLista] = useState(false)
  const cerrarRef = useRef<HTMLButtonElement>(null)
  const botones = useRef<Record<string, HTMLButtonElement | null>>({})
  // Desde dónde se abrió el detalle, para devolverle el foco.
  const desde = useRef<string | null>(null)

  const traer = useCallback(() => {
    proyectosApi.ver()
      .then(({ data }) => { setDatos(data); setError(null) })
      .catch(e => setError(extractErrorDetail(e, t('proyectos.noSePudo', 'No pude leer los proyectos. Probá de nuevo en un rato.'))))
  }, [t])

  // Al abrir y cada minuto mientras se ve la pestaña.
  useEffect(() => {
    traer()
    const reloj = window.setInterval(() => { if (document.visibilityState === 'visible') traer() }, CADA_MS)
    return () => window.clearInterval(reloj)
  }, [traer])

  useEffect(() => { cerrarRef.current?.focus() }, [])

  const abrir = useCallback((etapaId: number, origen: string) => {
    desde.current = origen
    setAbierta(etapaId)
  }, [])
  const cerrarDetalle = useCallback(() => {
    setAbierta(null)
    const volver = desde.current
    setTimeout(() => { if (volver) botones.current[volver]?.focus() }, 0)
  }, [])

  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (abierta !== null) cerrarDetalle()
      else onCerrar()
    }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [abierta, cerrarDetalle, onCerrar])

  // El proyecto del link (/escuadron?proyecto=clave), a la vista una vez.
  const mostrado = useRef(false)
  useEffect(() => {
    if (!datos || !proyectoInicial || mostrado.current) return
    mostrado.current = true
    document.getElementById(`proyecto-${proyectoInicial}`)?.scrollIntoView({ block: 'start' })
  }, [datos, proyectoInicial])

  // Una sola escala para todos: así se comparan los tiempos de un proyecto con los de otro.
  const escala = useMemo(
    () => (datos ? armarEscala(datos.proyectos.flatMap(p => p.etapas), datos.hoy) : null),
    [datos],
  )

  /** La línea de cada proyecto, con i18n (la del servidor es para las rutinas y los mails). */
  const resumen = (p: ProyectoDelEscuadron) => {
    if (p.total === 0) return t('proyectos.sinEtapas', 'Sin etapas cargadas todavía.')
    if (p.estado === 'terminado') {
      return p.fin_real ? t('proyectos.terminadoEl', 'Terminado el {{fecha}}.', { fecha: ddmm(p.fin_real) }) : t('proyectos.terminado', 'Terminado.')
    }
    const e = etapaNombrada(p)
    if (!e) return ''
    const nombre = nombreDeEtapa(e)
    const que = ({
      en_curso: t('proyectos.rEnCurso', '{{etapa}} en curso', { etapa: nombre }),
      para_ivan: t('proyectos.rParaIvan', '{{etapa}} espera a Ivan', { etapa: nombre }),
      frenada: e.esperando_a
        ? t('proyectos.rFrenadaEspera', '{{etapa}} frenada: espera {{quien}}', { etapa: nombre, quien: e.esperando_a })
        : t('proyectos.rFrenada', '{{etapa}} frenada', { etapa: nombre }),
      en_fila: t('proyectos.rSigue', 'Sigue {{etapa}}', { etapa: nombre }),
    } as Record<string, string>)[e.estado] ?? nombre
    const cuando = estaAtrasada(e.atraso)
      ? textos.atraso(e.atraso)
      : e.fin_estimado ? t('proyectos.seEstima', 'se estima {{fecha}}', { fecha: ddmm(e.fin_estimado) }) : t('proyectos.sinFechaMinuscula', 'sin fecha estimada')
    return `${que} · ${cuando}`
  }

  const espera = datos?.esperando_a_ivan ?? []

  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-slate-900/40 animate-fade-in motion-reduce:animate-none md:items-center md:p-6"
      onMouseDown={e => { if (e.target === e.currentTarget) onCerrar() }}>
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="titulo-de-proyectos"
        className="relative flex max-h-[92vh] w-full flex-col overflow-hidden rounded-t-2xl border border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] shadow-2xl dark:border-slate-700 dark:bg-slate-900 md:max-h-[min(52rem,calc(100vh-3rem))] md:max-w-6xl md:rounded-2xl md:pb-0"
      >
        <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
          <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sky-100 text-sky-800 dark:bg-sky-900/40 dark:text-sky-300">
            <GanttChart size={20} aria-hidden />
          </span>
          <div className="min-w-0 flex-1">
            <h2 id="titulo-de-proyectos" className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {t('proyectos.titulo', 'Los proyectos')}
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              {t('proyectos.bajada', 'Cómo va cada proyecto, etapa por etapa: lo estimado contra lo real, lo atrasado y lo que espera a Ivan. Se mueve solo con la pizarra.')}
            </p>
          </div>
          <button ref={cerrarRef} type="button" onClick={onCerrar} aria-label={t('common.close', 'Cerrar')}
            className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-slate-600 transition hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800">
            <X size={20} aria-hidden />
          </button>
        </div>

        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-4">
          {error && (
            <p role="alert" className="rounded-xl bg-red-50 px-3 py-2.5 text-sm text-red-800 dark:bg-red-950/40 dark:text-red-300">{error}</p>
          )}
          {!datos && !error && (
            <div aria-hidden className="space-y-3">
              {[0, 1, 2].map(i => <div key={i} className="h-28 animate-pulse rounded-2xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />)}
            </div>
          )}

          {/* Lo que espera a Ivan. */}
          {datos && espera.length > 0 && (
            <section aria-labelledby="espera-a-ivan" className="rounded-2xl bg-violet-50 p-3 ring-1 ring-inset ring-violet-200 dark:bg-violet-950/40 dark:ring-violet-800">
              <h3 id="espera-a-ivan" className="flex items-center gap-1.5 text-sm font-semibold text-violet-900 dark:text-violet-100">
                <UserCheck size={16} aria-hidden />
                {esIvan ? t('proyectos.teTocaAVos', 'Te toca a vos') : t('proyectos.esperaAIvan', 'Esperando a Ivan')}
                <span className="rounded-full bg-violet-200/80 px-1.5 text-[11px] tabular-nums text-violet-900 dark:bg-violet-800 dark:text-violet-100">{espera.length}</span>
              </h3>
              <ul className="mt-2 space-y-1.5">
                {espera.map(x => (
                  <li key={x.etapa_id} className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-sm text-violet-950 dark:text-violet-100">
                    <span className="min-w-0"><strong className="font-semibold">{tituloCorto(x.proyecto)}</strong> · {x.etapa}</span>
                    {x.tarjeta_id ? (
                      <button type="button" onClick={() => onAbrirPedido(x.tarjeta_id!)}
                        className="inline-flex min-h-[36px] items-center gap-1 text-sm font-semibold text-violet-800 underline underline-offset-2 dark:text-violet-200">
                        {t('proyectos.decidirEnLaPizarra', 'Decidir en la pizarra')} <ArrowRight size={14} aria-hidden />
                      </button>
                    ) : x.pr ? (
                      <a href={x.pr} target="_blank" rel="noopener noreferrer"
                        className="inline-flex min-h-[36px] items-center gap-1 text-sm font-semibold text-violet-800 underline underline-offset-2 dark:text-violet-200">
                        {t('proyectos.verElPr', 'Ver el PR')} <ExternalLink size={14} aria-hidden />
                        <span className="sr-only">{t('proyectos.seAbreAparte', '(se abre aparte)')}</span>
                      </a>
                    ) : null}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {datos && datos.proyectos.length === 0 && (
            <p className="rounded-xl bg-slate-50 px-3 py-6 text-center text-sm text-slate-600 dark:bg-slate-800/60 dark:text-slate-300">
              {t('proyectos.vacio', 'Todavía no hay proyectos cargados. Los cargan Ivan y las rutinas del Escuadrón.')}
            </p>
          )}

          {/* La leyenda y «Ver como lista» (en la notebook). */}
          {datos && datos.proyectos.length > 0 && (
            <div className="hidden flex-wrap items-center justify-between gap-3 md:flex">
              <ul aria-label={t('proyectos.leyenda', 'Cómo se lee')} className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-700 dark:text-slate-300">
                <li className="flex items-center gap-1.5"><span aria-hidden className="h-3 w-6 rounded bg-slate-200 dark:bg-slate-700" />{t('proyectos.estimado', 'Estimado')}</li>
                <li className="flex items-center gap-1.5">
                  <span aria-hidden className="flex gap-0.5">
                    <span className={`h-2.5 w-3 rounded ${ESTILO.en_curso.barra}`} /><span className={`h-2.5 w-3 rounded ${ESTILO.para_ivan.barra}`} />
                    <span className={`h-2.5 w-3 rounded ${ESTILO.publicada.barra}`} /><span className={`h-2.5 w-3 rounded ${ESTILO.frenada.barra}`} />
                  </span>
                  {t('proyectos.leyendaReal', 'Real (el color de su estado)')}
                </li>
                <li className="flex items-center gap-1.5"><span aria-hidden className={`h-2.5 w-6 rounded ${RAYADO}`} />{t('proyectos.atrasado', 'Atrasado')}</li>
                <li className="flex items-center gap-1.5"><span aria-hidden className="h-3 w-px bg-slate-900 dark:bg-slate-100" />{t('proyectos.hoyLeyenda', 'Hoy')}</li>
                <li className="text-slate-500 dark:text-slate-400">{t('proyectos.diasCorridos', 'Atrasos en días corridos.')}</li>
              </ul>
              <button type="button" onClick={() => setComoLista(v => !v)} aria-pressed={comoLista}
                className="btn-secondary min-h-[40px]">
                {comoLista ? <GanttChart size={16} aria-hidden /> : <List size={16} aria-hidden />}
                {comoLista ? t('proyectos.verLinea', 'Ver la línea de tiempo') : t('proyectos.verLista', 'Ver como lista')}
              </button>
            </div>
          )}

          {datos && escala && datos.proyectos.map(p => (
            <section key={p.id} id={`proyecto-${p.clave}`} aria-labelledby={`titulo-proyecto-${p.id}`}
              className="scroll-mt-3 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm dark:border-slate-700 dark:bg-slate-900 sm:p-4">
              <header className="flex flex-wrap items-start justify-between gap-x-4 gap-y-2">
                <div className="min-w-0 flex-1">
                  <h3 id={`titulo-proyecto-${p.id}`} className="text-sm font-semibold text-slate-900 dark:text-slate-100">{p.titulo}</h3>
                  <p className="mt-0.5 text-xs text-slate-600 dark:text-slate-400">
                    {t('proyectos.publicadasDe', '{{n}} de {{total}} etapas publicadas', { n: p.publicadas, total: p.total })}
                    {resumen(p) ? ` · ${resumen(p)}` : ''}
                  </p>
                </div>
                <div className="flex w-full items-center gap-2 sm:w-48">
                  <span className="text-2xl font-semibold tabular-nums text-slate-900 dark:text-slate-100">{p.porcentaje}%</span>
                  <span role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={p.porcentaje}
                    aria-label={t('proyectos.avanceDe', 'Avance de {{p}}', { p: tituloCorto(p.titulo) })}
                    className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-700">
                    <span className="absolute inset-y-0 left-0 rounded-full bg-slate-900 dark:bg-slate-100" style={{ width: `${p.porcentaje}%` }} />
                  </span>
                </div>
              </header>

              {/* Notebook: la línea de tiempo o la tabla. */}
              <div className="mt-3 hidden md:block">
                {comoLista ? (
                  <TablaDeEtapas proyecto={p} onAbrir={id => abrir(id, `tabla-${id}`)} botones={botones} />
                ) : (
                  <LineaDeTiempo proyecto={p} escala={escala} hoy={datos.hoy} abierta={abierta}
                    onAbrir={id => abrir(id, `linea-${id}`)} botones={botones} />
                )}
              </div>

              {/* Celular: una lista con barras de progreso. */}
              <ul className="mt-3 space-y-1.5 md:hidden">
                {p.etapas.map(e => {
                  const clave = `celu-${e.id}`
                  const fechas = [e.fin_estimado ? t('proyectos.estimadoCorto', 'Estimado {{fecha}}', { fecha: ddmm(e.fin_estimado) }) : '',
                    textos.real(e)].filter(Boolean).join(' · ')
                  return (
                    <li key={e.id}>
                      <button ref={x => { botones.current[clave] = x }} type="button" onClick={() => abrir(e.id, clave)}
                        aria-label={textos.frase(e)} aria-haspopup="dialog"
                        className="w-full rounded-xl border border-slate-200 px-3 py-2.5 text-left transition hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800/60">
                        <span className="flex items-center justify-between gap-2">
                          <span className="min-w-0 truncate text-sm font-medium text-slate-900 dark:text-slate-100">{nombreDeEtapa(e)}</span>
                          <span className="shrink-0 text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">{e.porcentaje}%</span>
                        </span>
                        <span className="mt-1 flex items-center gap-2">
                          <FichaDeEstado estado={e.estado} />
                          <MarcaDeAtraso atraso={e.atraso} />
                        </span>
                        <span aria-hidden className={`mt-2 block h-2 overflow-hidden rounded-full ${ESTILO[e.estado]?.pista ?? ESTILO.en_fila.pista} ${
                          e.estado === 'en_pausa' ? 'opacity-60' : ''}`}>
                          <span className={`block h-full rounded-full ${estaAtrasada(e.atraso) && e.estado !== 'publicada' ? RAYADO : ESTILO[e.estado]?.barra ?? ESTILO.en_fila.barra}`}
                            style={{ width: `${Math.max(e.porcentaje, e.porcentaje > 0 ? 3 : 0)}%` }} />
                        </span>
                        {fechas && <span className="mt-1.5 block text-xs text-slate-600 dark:text-slate-400">{fechas}</span>}
                      </button>
                    </li>
                  )
                })}
              </ul>
            </section>
          ))}
        </div>

        {abierta !== null && (
          <DetalleDeLaEtapa key={abierta} etapaId={abierta} onCerrar={cerrarDetalle} onCambio={traer}
            onAbrirPedido={n => onAbrirPedido(n)} />
        )}
      </div>
    </div>,
    document.body,
  )
}

/** «Ver como lista»: las etapas en una tabla (lo mismo que la línea de tiempo, en filas y columnas). */
function TablaDeEtapas({ proyecto, onAbrir, botones }: {
  proyecto: ProyectoDelEscuadron
  onAbrir: (etapaId: number) => void
  botones: React.MutableRefObject<Record<string, HTMLButtonElement | null>>
}) {
  const { t } = useTranslation()
  const textos = useTextosDeEtapa()
  const celda = 'px-2 py-2 align-top'
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">{t('proyectos.tablaDe', 'Las etapas de {{p}}', { p: proyecto.titulo })}</caption>
        <thead className="text-xs text-slate-500 dark:text-slate-400">
          <tr className="border-b border-slate-200 dark:border-slate-700">
            <th scope="col" className={celda}>{t('proyectos.etapa', 'Etapa')}</th>
            <th scope="col" className={celda}>{t('proyectos.campoEstado', 'Estado')}</th>
            <th scope="col" className={celda}>{t('proyectos.estimado', 'Estimado')}</th>
            <th scope="col" className={celda}>{t('proyectos.real', 'Real')}</th>
            <th scope="col" className={celda}>{t('proyectos.atraso', 'Atraso')}</th>
            <th scope="col" className={`${celda} text-right`}>{t('proyectos.avance', 'Avance')}</th>
          </tr>
        </thead>
        <tbody>
          {proyecto.etapas.map(e => (
            <tr key={e.id} className="border-b border-slate-100 last:border-0 dark:border-slate-800">
              <th scope="row" className={`${celda} font-medium`}>
                <button ref={x => { botones.current[`tabla-${e.id}`] = x }} type="button" onClick={() => onAbrir(e.id)} aria-haspopup="dialog"
                  className="min-h-[32px] text-left text-slate-900 underline-offset-2 hover:underline dark:text-slate-100">
                  {nombreDeEtapa(e)}
                </button>
              </th>
              <td className={celda}><FichaDeEstado estado={e.estado} /></td>
              <td className={`${celda} tabular-nums text-slate-700 dark:text-slate-300`}>{textos.estimado(e) || '—'}</td>
              <td className={`${celda} tabular-nums text-slate-700 dark:text-slate-300`}>{textos.real(e) || '—'}</td>
              <td className={`${celda} text-slate-700 dark:text-slate-300`}>
                {estaAtrasada(e.atraso) ? (
                  <span className={`inline-flex items-center gap-1 font-semibold ${TEXTO_ATRASADO}`}>
                    <AlertTriangle size={13} className="shrink-0" aria-hidden /> {textos.atraso(e.atraso)}
                  </span>
                ) : e.atraso.tipo === 'sin_fecha' ? '—' : textos.atraso(e.atraso)}
              </td>
              <td className={`${celda} text-right font-semibold tabular-nums text-slate-900 dark:text-slate-100`}>{e.porcentaje}%</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
