'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { ArrowLeft, BookOpen, ExternalLink, GitCommitHorizontal, GitPullRequest, Mail, Search, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import PedidosTerminados from '@/components/escuadron/PedidosTerminados'
import RetratoPixel from '@/components/escuadron/RetratoPixel'
import {
  escuadronApi, type CosaDelArchivo, type CosaDelArchivoEntera, type LeccionesDe, type PaginaDelArchivo, type TipoDelArchivo,
} from '@/lib/api'
import { enlaceSeguro, estadoDelPr, faltan, fechaCorta, haceCuanto, imagenPermitida, origenDeLeccion, sitioDe } from '@/lib/escuadron/archivo'
import { extractErrorDetail } from '@/lib/errors'

/** Lo que se ve: el archivo (todo o un tipo) o «Pedidos terminados», lo que salió de la pizarra (21/12/2026). */
type Filtro = TipoDelArchivo | 'todo' | 'terminados'

const ICONO: Record<TipoDelArchivo, typeof GitPullRequest> = {
  pr: GitPullRequest, commit: GitCommitHorizontal, correo: Mail, leccion: BookOpen,
}

/** Cómo llegó a la lección: la hora de estudio (violeta) o algo que buscó porque no lo sabía (celeste). */
const CHIP_DE_ORIGEN: Record<string, string> = {
  estudio: 'bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-200',
  investigacion: 'bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-200',
}

const CHIP: Record<string, string> = {
  publicado: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
  abierto: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-300',
  cerrado: 'bg-slate-200 text-slate-700 dark:bg-slate-700 dark:text-slate-200',
}

/** El texto de un PR o de un mail, con su formato; nada de HTML, y las imágenes solo las del cuaderno. */
const PERMITIDOS = [
  'p', 'strong', 'em', 'del', 'ul', 'ol', 'li', 'a', 'br', 'code', 'pre', 'blockquote', 'hr', 'img',
  'h1', 'h2', 'h3', 'h4', 'table', 'thead', 'tbody', 'tr', 'th', 'td',
]

const COMPONENTES: Components = {
  a: ({ href, children }) => {
    const url = enlaceSeguro(href)
    if (!url) return <span>{children}</span>
    return (
      <a href={url} target="_blank" rel="noopener noreferrer nofollow" className="font-medium text-brand-700 underline underline-offset-2 hover:text-brand-800 dark:text-brand-300">
        {children}
      </a>
    )
  },
  img: ({ src, alt }) => {
    const fuente = typeof src === 'string' ? src : ''
    if (!imagenPermitida(fuente)) {
      const url = enlaceSeguro(fuente)
      return url ? <a href={url} target="_blank" rel="noopener noreferrer nofollow" className="text-brand-700 underline dark:text-brand-300">{alt || url}</a> : null
    }
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={fuente} alt={alt ?? ''} loading="lazy" className="my-2 max-w-full rounded-lg border border-slate-200 dark:border-slate-700" />
  },
  h1: ({ children }) => <h3 className="mb-2 mt-4 text-base font-semibold text-slate-900 first:mt-0 dark:text-slate-100">{children}</h3>,
  h2: ({ children }) => <h3 className="mb-2 mt-4 text-base font-semibold text-slate-900 first:mt-0 dark:text-slate-100">{children}</h3>,
  h3: ({ children }) => <h4 className="mb-1.5 mt-3 text-sm font-semibold text-slate-900 first:mt-0 dark:text-slate-100">{children}</h4>,
  h4: ({ children }) => <h5 className="mb-1 mt-3 text-sm font-semibold text-slate-800 first:mt-0 dark:text-slate-200">{children}</h5>,
  p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
  ul: ({ children }) => <ul className="mb-2 list-disc space-y-0.5 pl-5 last:mb-0">{children}</ul>,
  ol: ({ children }) => <ol className="mb-2 list-decimal space-y-0.5 pl-5 last:mb-0">{children}</ol>,
  strong: ({ children }) => <strong className="font-semibold text-slate-900 dark:text-slate-100">{children}</strong>,
  blockquote: ({ children }) => <blockquote className="mb-2 border-l-4 border-slate-300 pl-3 text-slate-600 dark:border-slate-600 dark:text-slate-400">{children}</blockquote>,
  code: ({ children }) => <code className="rounded bg-slate-100 px-1 text-[13px] dark:bg-slate-800">{children}</code>,
  pre: ({ children }) => <pre className="mb-2 overflow-x-auto rounded-lg bg-slate-100 p-3 text-[13px] dark:bg-slate-800">{children}</pre>,
  hr: () => <hr className="my-3 border-slate-200 dark:border-slate-700" />,
  table: ({ children }) => <div className="mb-2 overflow-x-auto"><table className="w-full border-collapse text-left text-[13px]">{children}</table></div>,
  th: ({ children }) => <th className="border-b border-slate-300 px-2 py-1 font-semibold dark:border-slate-600">{children}</th>,
  td: ({ children }) => <td className="border-b border-slate-200 px-2 py-1 align-top dark:border-slate-700">{children}</td>,
}

function Autores({ claves }: { claves: string[] }) {
  if (!claves.length) return null
  return (
    <span className="flex shrink-0 -space-x-1" aria-hidden>
      {claves.slice(0, 4).map(c => (
        <span key={c} className="rounded-md ring-2 ring-white dark:ring-slate-900">
          <RetratoPixel clave={c} tamano={22} />
        </span>
      ))}
    </span>
  )
}

/**
 * El archivo del Escuadrón Lechuza (14/12/2026): se abre al tocar la
 * biblioteca de la oficina (o con el botón «El archivo»). Todo lo que hizo el
 * Escuadrón: los cambios que propusieron (PR) y en qué quedaron, cada commit
 * (lo que se resolvió) y los mails que mandaron. Se busca, se filtra y se abre
 * cada cosa entera, con sus commits y sus mails si es un PR.
 *
 * «Pedidos terminados» (21/12/2026): lo que se publicó, se hizo o se descartó
 * en la pizarra, que ya no se ve ahí (components/escuadron/PedidosTerminados.tsx).
 * La pizarra abre la biblioteca directo en esa sección.
 *
 * «Lecciones» (30/12/2026, «El Escuadrón que aprende»): lo que estudió cada
 * uno en su hora de estudio (o buscó porque no lo sabía), con de dónde salió.
 * Se mira por integrante; «Lo que estudió» en su chat (o «Estudié: …» en su
 * escritorio) abre directo su biblioteca.
 *
 * Es un diálogo: se cierra con la X o con Escape y el foco vuelve a donde
 * estaba (lo resuelve la página).
 */
export default function ArchivoDelEscuadron({ onCerrar, terminados: enTerminados = false, resaltar = null, agente: deQuien = null }: {
  onCerrar: () => void
  /** Se abre en «Pedidos terminados». */
  terminados?: boolean
  /** El pedido terminado que se abre resaltado (el aviso de la campanita, o el que acaba de salir de la pizarra). */
  resaltar?: number | null
  /** Se abre en las lecciones de ese integrante (su biblioteca). */
  agente?: string | null
}) {
  const { t } = useTranslation()
  const [filtro, setFiltro] = useState<Filtro>(enTerminados ? 'terminados' : deQuien ? 'leccion' : 'todo')
  // En «Lecciones», de quién (null: de todos).
  const [agente, setAgente] = useState<string | null>(deQuien)
  // La biblioteca de cada uno (cuántas lecciones tiene): la última que llegó, para que los botones no salten al cargar.
  const [deCadaUno, setDeCadaUno] = useState<LeccionesDe[]>([])
  // Cuántos pedidos terminados hay: lo cuenta la sección cuando se abre.
  const [totalTerminados, setTotalTerminados] = useState<number | undefined>(undefined)
  const [buscar, setBuscar] = useState('')
  const [q, setQ] = useState('')
  const [pagina, setPagina] = useState<PaginaDelArchivo | null>(null)
  const [items, setItems] = useState<CosaDelArchivo[]>([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [abierta, setAbierta] = useState<CosaDelArchivoEntera | null>(null)
  const [abriendo, setAbriendo] = useState<string | null>(null)
  const pedido = useRef(0)
  const buscarRef = useRef<HTMLInputElement>(null)
  const cuerpoRef = useRef<HTMLDivElement>(null)

  useEffect(() => { buscarRef.current?.focus() }, [])

  // Escribe y, a los 300 ms sin teclear, busca.
  useEffect(() => {
    const espera = setTimeout(() => setQ(buscar.trim()), 300)
    return () => clearTimeout(espera)
  }, [buscar])

  const traer = useCallback((numero: number) => {
    const este = ++pedido.current
    // Los pedidos terminados los trae su sección (PedidosTerminados).
    if (filtro === 'terminados') return
    // El «cargando» se prende un instante después (no en medio del efecto que lo pide).
    Promise.resolve()
      .then(() => {
        if (este !== pedido.current) return null
        setCargando(true)
        setError(null)
        const deUno = filtro === 'leccion' && agente ? agente : undefined
        return escuadronApi.archivo({ tipo: filtro, q: q || undefined, pagina: numero, agente: deUno })
      })
      .then(respuesta => {
        if (!respuesta) return
        const { data } = respuesta
        if (este !== pedido.current) return
        setPagina(data)
        if (data.resumen.lecciones_por_agente?.length) setDeCadaUno(data.resumen.lecciones_por_agente)
        setItems(antes => (numero === 1 ? data.items : [...antes, ...data.items]))
      })
      .catch(e => {
        if (este !== pedido.current) return
        setError(extractErrorDetail(e, t('escuadron.archivoNoSePudo', 'No pude abrir el archivo. Probá de nuevo en un rato.')))
      })
      .finally(() => { if (este === pedido.current) setCargando(false) })
  }, [filtro, q, agente, t])

  useEffect(() => { traer(1) }, [traer])

  const abrir = useCallback((clave: string) => {
    setAbriendo(clave)
    setError(null)
    escuadronApi.cosaDelArchivo(clave)
      .then(({ data }) => {
        setAbierta(data)
        cuerpoRef.current?.scrollTo({ top: 0 })
      })
      .catch(e => setError(extractErrorDetail(e, t('escuadron.archivoNoSePudoAbrir', 'No pude abrir eso. Probá de nuevo.'))))
      .finally(() => setAbriendo(null))
  }, [t])

  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (abierta) setAbierta(null)
      else onCerrar()
    }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [abierta, onCerrar])

  const estadoDicho = (estado: string) => {
    const como = estadoDelPr(estado)
    if (!como) return null
    const dicho = {
      publicado: t('escuadron.archivoPublicado', 'Publicado'),
      abierto: t('escuadron.archivoEsperando', 'Esperando a Ivan'),
      cerrado: t('escuadron.archivoDescartado', 'Descartado'),
    }[como]
    return <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${CHIP[como]}`}>{dicho}</span>
  }

  const tipoDicho = (tipo: TipoDelArchivo) => ({
    pr: t('escuadron.archivoUnCambio', 'Cambio propuesto'),
    commit: t('escuadron.archivoUnCommit', 'Commit'),
    correo: t('escuadron.archivoUnCorreo', 'Correo'),
    leccion: t('escuadron.archivoUnaLeccion', 'Lección'),
  }[tipo])

  const origenDicho = (estado: string) => {
    const como = origenDeLeccion(estado)
    if (!como) return null
    const dicho = {
      estudio: t('escuadron.archivoHoraDeEstudio', 'Hora de estudio'),
      investigacion: t('escuadron.archivoInvestigacion', 'Investigación'),
    }[como]
    return <span className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${CHIP_DE_ORIGEN[como]}`}>{dicho}</span>
  }

  const alDia = (() => {
    const hace = haceCuanto(pagina?.al_dia, new Date())
    if (!hace) return null
    if (hace.unidad === 'recien') return t('escuadron.archivoAlDiaRecien', 'Puesto al día recién')
    return t(`escuadron.archivoAlDia_${hace.unidad}`, {
      minutos: 'Puesto al día hace {{n}} min', horas: 'Puesto al día hace {{n}} h', dias: 'Puesto al día hace {{n}} días',
    }[hace.unidad], { n: hace.n })
  })()

  const FILTROS: { cual: Filtro; dicho: string; cuantos?: number }[] = [
    { cual: 'todo', dicho: t('escuadron.archivoTodo', 'Todo') },
    { cual: 'pr', dicho: t('escuadron.archivoCambios', 'Cambios'), cuantos: pagina?.resumen.prs },
    { cual: 'correo', dicho: t('escuadron.archivoCorreos', 'Correos'), cuantos: pagina?.resumen.correos },
    { cual: 'commit', dicho: t('escuadron.archivoCommits', 'Commits'), cuantos: pagina?.resumen.cambios },
    { cual: 'leccion', dicho: t('escuadron.archivoLecciones', 'Lecciones'), cuantos: pagina?.resumen.lecciones },
    { cual: 'terminados', dicho: t('escuadron.archivoTerminados', 'Pedidos terminados'), cuantos: totalTerminados },
  ]
  const enLosTerminados = filtro === 'terminados'
  const enLasLecciones = filtro === 'leccion'
  const nombreDe = (clave: string | null) => deCadaUno.find(d => d.clave === clave)?.nombre ?? clave ?? ''

  // Una función (no un componente adentro de otro): así la lista no se vuelve a armar entera en cada cambio.
  const fila = (cosa: CosaDelArchivo) => {
    const Icono = ICONO[cosa.tipo] ?? GitPullRequest
    return (
      <li key={cosa.clave}>
        <button
          type="button"
          onClick={() => abrir(cosa.clave)}
          disabled={abriendo !== null}
          aria-busy={abriendo === cosa.clave}
          className="flex w-full items-start gap-3 rounded-xl px-3 py-2.5 text-left transition hover:bg-slate-50 focus-visible:bg-slate-50 disabled:cursor-wait dark:hover:bg-slate-800/60 dark:focus-visible:bg-slate-800/60"
        >
          <Icono size={18} className="mt-0.5 shrink-0 text-slate-500 dark:text-slate-400" aria-label={tipoDicho(cosa.tipo)} />
          <span className="min-w-0 flex-1">
            <span className="line-clamp-2 text-sm font-medium text-slate-900 dark:text-slate-100">{cosa.titulo}</span>
            <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-600 dark:text-slate-400">
              {cosa.fecha && <span>{fechaCorta(cosa.fecha)}</span>}
              {cosa.tipo !== 'pr' && cosa.pr ? <span>PR #{cosa.pr}</span> : null}
              {cosa.tipo === 'pr' && estadoDicho(cosa.estado)}
              {cosa.tipo === 'leccion' && origenDicho(cosa.estado)}
              {/* De dónde salió (el link de verdad está adentro: un link dentro del botón no se puede tocar bien). */}
              {cosa.tipo === 'leccion' && sitioDe(cosa.url) && (
                <span>{t('escuadron.archivoFuente', 'Fuente: {{sitio}}', { sitio: sitioDe(cosa.url) })}</span>
              )}
            </span>
          </span>
          <Autores claves={cosa.autores} />
        </button>
      </li>
    )
  }

  const quedan = faltan(pagina?.total ?? 0, items.length)

  // Directo en el body y sobre el menú (z-50), como la pizarra: ahora que es ancha, adentro de la página el menú le
  // tapaba el costado izquierdo.
  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-slate-900/40 animate-fade-in md:items-center md:p-6" onMouseDown={e => { if (e.target === e.currentTarget) onCerrar() }}>
      {/* Del tamaño de la pizarra, que la abre desde su pie (la revisión del 22/12/2026: de la pizarra casi de pantalla
          entera se pasaba a un diálogo de 600 px). El tope va en el estilo: la hoja de estilos pasa los px a rem. */}
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="titulo-del-archivo"
        style={{ maxWidth: 1100 }}
        className="flex h-[92vh] w-full flex-col overflow-hidden rounded-t-lg border border-slate-200 bg-white pb-[env(safe-area-inset-bottom)] shadow-xl dark:border-slate-700 dark:bg-slate-900 md:h-[90vh] md:w-[calc(100vw-48px)] md:rounded-lg md:pb-0"
      >
        <div className="flex shrink-0 items-center gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
          <div className="min-w-0 flex-1">
            <h2 id="titulo-del-archivo" className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {t('escuadron.archivoTitulo', 'El archivo del Escuadrón')}
            </h2>
            <p className="truncate text-xs text-slate-600 dark:text-slate-400">
              {t('escuadron.archivoBajada', 'Todo lo que hicieron: los cambios que propusieron, lo que se publicó, cada commit, los mails y lo que estudió cada uno.')}
            </p>
          </div>
          <button type="button" onClick={onCerrar} aria-label={t('escuadron.archivoCerrar', 'Cerrar el archivo')} className="boton-icono">
            <X size={18} aria-hidden />
          </button>
        </div>

        {abierta ? (
          <div ref={cuerpoRef} className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
            <button type="button" onClick={() => setAbierta(null)} className="btn-ghost -ml-2 mb-3 min-h-[40px] text-sm">
              <ArrowLeft size={16} aria-hidden />
              {t('escuadron.archivoVolver', 'Volver al archivo')}
            </button>
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {tipoDicho(abierta.tipo)}{abierta.tipo !== 'pr' && abierta.pr ? ` · PR #${abierta.pr}` : ''}
            </p>
            <h3 className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100">{abierta.titulo}</h3>
            <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-600 dark:text-slate-400">
              {abierta.fecha && <span>{fechaCorta(abierta.fecha)}</span>}
              {abierta.tipo === 'pr' && estadoDicho(abierta.estado)}
              {abierta.tipo === 'leccion' && origenDicho(abierta.estado)}
              <Autores claves={abierta.autores} />
              {enlaceSeguro(abierta.url) && (
                <a href={enlaceSeguro(abierta.url) ?? undefined} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 font-medium text-brand-700 underline underline-offset-2 dark:text-brand-300">
                  <ExternalLink size={12} aria-hidden />
                  {abierta.tipo === 'leccion'
                    ? t('escuadron.archivoVerLaFuente', 'Ver la fuente ({{sitio}})', { sitio: sitioDe(abierta.url) })
                    : t('escuadron.archivoEnGithub', 'Ver en GitHub')}
                </a>
              )}
            </div>
            {abierta.texto ? (
              <div className="mt-4 break-words text-sm leading-relaxed text-slate-700 dark:text-slate-300">
                <ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml allowedElements={PERMITIDOS} unwrapDisallowed components={COMPONENTES}>
                  {abierta.texto}
                </ReactMarkdown>
              </div>
            ) : (
              <p className="mt-4 text-sm text-slate-600 dark:text-slate-400">{t('escuadron.archivoSinTexto', 'Esto no tiene más texto que el título.')}</p>
            )}
            {!!abierta.commits?.length && (
              <section className="mt-6">
                <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  {t('escuadron.archivoLoResuelto', 'Lo que se resolvió, commit por commit')}
                </h4>
                <ul className="mt-1 divide-y divide-slate-100 dark:divide-slate-800">
                  {abierta.commits.map(fila)}
                </ul>
              </section>
            )}
            {!!abierta.correos?.length && (
              <section className="mt-6">
                <h4 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{t('escuadron.archivoLosCorreos', 'Los mails')}</h4>
                <ul className="mt-1 divide-y divide-slate-100 dark:divide-slate-800">
                  {abierta.correos.map(fila)}
                </ul>
              </section>
            )}
          </div>
        ) : (
          <>
            <div className="shrink-0 space-y-3 border-b border-slate-200 px-4 py-3 dark:border-slate-700">
              {pagina && !enLosTerminados && (
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  {enLasLecciones
                    ? t('escuadron.archivoResumenLecciones', 'Lo que estudió cada uno en su hora de estudio de los fines de semana (o buscó porque no lo sabía), con de dónde salió.')
                    : t('escuadron.archivoResumen', '{{prs}} cambios propuestos · {{publicados}} publicados · {{correos}} mails · {{cambios}} commits', pagina.resumen)}
                </p>
              )}
              <div className="flex flex-wrap gap-1.5" role="group" aria-label={t('escuadron.archivoQueVer', 'Qué ver')}>
                {FILTROS.map(f => (
                  <button
                    key={f.cual}
                    type="button"
                    aria-pressed={filtro === f.cual}
                    onClick={() => setFiltro(f.cual)}
                    className={`min-h-[36px] rounded-full border px-3 text-sm font-medium transition ${filtro === f.cual
                      ? 'border-brand-600 bg-brand-600 text-white dark:border-brand-500 dark:bg-brand-500'
                      : 'border-slate-300 text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800'}`}
                  >
                    {f.dicho}{f.cuantos !== undefined ? ` · ${f.cuantos}` : ''}
                  </button>
                ))}
              </div>
              {/* La biblioteca de cada uno (30/12/2026): de quién son las lecciones. */}
              {enLasLecciones && deCadaUno.length > 0 && (
                <div className="flex flex-wrap gap-1.5" role="group" aria-label={t('escuadron.archivoDeQuien', 'De quién')}>
                  {[{ clave: null as string | null, nombre: t('escuadron.archivoDeTodos', 'De todos'), n: pagina?.resumen.lecciones }, ...deCadaUno]
                    .map(d => (
                      <button
                        key={d.clave ?? 'todos'}
                        type="button"
                        aria-pressed={agente === d.clave}
                        onClick={() => setAgente(d.clave)}
                        className={`inline-flex min-h-[36px] items-center gap-1.5 rounded-full border py-0.5 pl-1 pr-3 text-sm font-medium transition ${agente === d.clave
                          ? 'border-brand-600 bg-brand-50 text-brand-800 dark:border-brand-400 dark:bg-brand-900/40 dark:text-brand-100'
                          : 'border-slate-300 text-slate-700 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-200 dark:hover:bg-slate-800'}`}
                      >
                        {d.clave
                          ? <span className="overflow-hidden rounded-full" aria-hidden><RetratoPixel clave={d.clave} tamano={24} /></span>
                          : <BookOpen size={16} className="ml-1.5" aria-hidden />}
                        {d.nombre}{d.n !== undefined ? ` · ${d.n}` : ''}
                      </button>
                    ))}
                </div>
              )}
              <label className="relative block">
                <span className="sr-only">{t('escuadron.archivoBuscar', 'Buscar en el archivo')}</span>
                <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" aria-hidden />
                <input
                  ref={buscarRef}
                  type="search"
                  value={buscar}
                  onChange={e => setBuscar(e.target.value)}
                  placeholder={t('escuadron.archivoBuscarEjemplo', 'Buscar: campanita, precios, Ta-Ta…')}
                  className="input pl-9"
                />
              </label>
            </div>

            {enLosTerminados ? (
              <div ref={cuerpoRef} className="min-h-0 flex-1 overflow-y-auto bg-slate-50 px-4 py-4 dark:bg-slate-950">
                <PedidosTerminados q={q} resaltar={resaltar} onTotal={setTotalTerminados} />
              </div>
            ) : (
              <div ref={cuerpoRef} className="min-h-0 flex-1 overflow-y-auto px-2 py-2" aria-busy={cargando}>
                {error && (
                  <div className="m-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300">
                    <span>{error}</span>
                    <button type="button" onClick={() => traer(1)} className="btn-secondary min-h-[36px] text-sm">{t('escuadron.reintentar', 'Probar de nuevo')}</button>
                  </div>
                )}
                {/* Las lecciones viven en el Drive de las lechuzas (31/12/2026): si no contestó, se dice y se ve lo demás. */}
                {!error && !cargando && pagina?.aviso && (
                  <div role="status" className="m-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-900/50 dark:bg-amber-950/40 dark:text-amber-200">
                    <span>{pagina.aviso}</span>
                    <button type="button" onClick={() => traer(1)} className="btn-secondary min-h-[36px] text-sm">{t('escuadron.reintentar', 'Probar de nuevo')}</button>
                  </div>
                )}
                {!error && !cargando && !pagina?.aviso && items.length === 0 && (
                  <p className="px-3 py-8 text-center text-sm text-slate-600 dark:text-slate-400">
                    {q
                      ? t('escuadron.archivoNadaConEso', 'No encontré nada con «{{q}}».', { q })
                      : enLasLecciones && agente
                        ? t('escuadron.archivoSinLeccionesDe', '{{nombre}} todavía no guardó ninguna lección. Su hora de estudio es un fin de semana: lo que aprenda va a aparecer acá, con de dónde salió.', { nombre: nombreDe(agente) })
                        : enLasLecciones
                          ? t('escuadron.archivoSinLecciones', 'Todavía no hay lecciones. La hora de estudio es los fines de semana: lo que aprenda cada uno va a aparecer acá, con de dónde salió.')
                          : t('escuadron.archivoVacio', 'Todavía no hay nada guardado acá. Lo que haga el Escuadrón (cada cambio, cada commit, cada mail) va a ir apareciendo solo.')}
                  </p>
                )}
                <ul className="divide-y divide-slate-100 dark:divide-slate-800">
                  {items.map(fila)}
                </ul>
                {cargando && (
                  <div className="space-y-2 px-3 py-3" aria-hidden>
                    {[0, 1, 2].map(i => <div key={i} className="h-12 animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />)}
                  </div>
                )}
                {!cargando && quedan > 0 && (
                  <div className="flex justify-center py-3">
                    <button type="button" onClick={() => traer((pagina?.pagina ?? 1) + 1)} className="btn-secondary min-h-[40px] text-sm">
                      {t('escuadron.archivoVerMas', 'Ver más ({{n}})', { n: quedan })}
                    </button>
                  </div>
                )}
              </div>
            )}
            {alDia && !enLosTerminados && <p className="shrink-0 border-t border-slate-200 px-4 py-2 text-[11px] text-slate-500 dark:border-slate-700 dark:text-slate-400">{alDia}</p>}
          </>
        )}
      </div>
    </div>,
    document.body,
  )
}
