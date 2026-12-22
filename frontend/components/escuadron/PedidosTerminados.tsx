'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { ChevronDown, ExternalLink } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { escuadronApi, type PedidosTerminados as PaginaDeTerminados, type TerminadoDeLaPizarra } from '@/lib/api'
import { enlaceSeguro, faltan, fechaCorta } from '@/lib/escuadron/archivo'
import { nombreDePila } from '@/lib/escuadron/chat'
import {
  comoTermino, conElResaltado, notaDeLoTerminado, separarLoConstruye, separarLoPensaron, sinNegritas, type ComoTermino,
} from '@/lib/escuadron/pizarra'
import { extractErrorDetail } from '@/lib/errors'

/** El puntito de cómo terminó, como en la pizarra (de adorno: la palabra lleva el significado). */
const PUNTO: Record<ComoTermino, string> = {
  publicado: 'bg-emerald-500',
  hecho: 'bg-emerald-500',
  descartado: 'bg-slate-400 dark:bg-slate-500',
}

/**
 * «Pedidos terminados», en la biblioteca (Ivan, 21/12/2026: «todas las tareas completadas deberían estar archivadas
 * en la biblioteca, deberían desaparecer de la pizarra»): lo que se publicó, se hizo o se descartó en la pizarra, del
 * más reciente al más viejo, con quién lo pidió, cuándo terminó, el PR, la nota de la decisión y el plan (plegado).
 * El pedido del aviso de la campanita (`resaltar`) va primero y abierto. Lo usa components/escuadron/ArchivoDelEscuadron.tsx.
 *
 * Como las tarjetas de la pizarra (la revisión del 22/12/2026: al pasar de la pizarra a la biblioteca se notaba el
 * salto): cómo terminó una vez (el puntito y la palabra, sin la nota que lo repite), una línea de quién y cuándo, y
 * el plan abierto ahí mismo, sin una caja adentro de la tarjeta.
 */
export default function PedidosTerminados({ q, resaltar, onTotal }: {
  /** Lo que se busca (en el título, el detalle y el plan). */
  q: string
  /** El pedido que se abre resaltado (el de /escuadron?pedido=N, ya terminado). */
  resaltar: number | null
  /** Cuántos terminados hay (sin buscar): para el botón de la sección. */
  onTotal: (n: number) => void
}) {
  const { t } = useTranslation()
  const [pagina, setPagina] = useState<PaginaDeTerminados | null>(null)
  const [items, setItems] = useState<TerminadoDeLaPizarra[]>([])
  const [resaltado, setResaltado] = useState<TerminadoDeLaPizarra | null>(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const pedido = useRef(0)

  const traer = useCallback((numero: number) => {
    const este = ++pedido.current
    // El «cargando» se prende un instante después (no en medio del efecto que lo pide), como en el archivo.
    Promise.resolve()
      .then(() => {
        if (este !== pedido.current) return null
        setCargando(true)
        setError(null)
        // El pedido del aviso va aparte, arriba; buscando, solo lo que se busca.
        const conResaltado = numero === 1 && !q && resaltar ? resaltar : undefined
        return escuadronApi.pizarraTerminados({ pagina: numero, q: q || undefined, resaltar: conResaltado })
      })
      .then(respuesta => {
        if (!respuesta || este !== pedido.current) return
        const { data } = respuesta
        setPagina(data)
        setItems(antes => (numero === 1 ? data.items : [...antes, ...data.items]))
        if (numero === 1) setResaltado(data.resaltado)
        if (numero === 1 && !q) onTotal(data.total)
      })
      .catch(e => {
        if (este !== pedido.current) return
        setError(extractErrorDetail(e, t('escuadron.terminadosNoSePudo', 'No pude traer los pedidos terminados. Probá de nuevo en un rato.')))
      })
      .finally(() => { if (este === pedido.current) setCargando(false) })
  }, [q, resaltar, onTotal, t])

  useEffect(() => { traer(1) }, [traer])

  const comoDicho = (como: ComoTermino) => ({
    publicado: t('escuadron.archivoPublicado', 'Publicado'),
    hecho: t('escuadron.pizarraHecho', 'Hecho'),
    descartado: t('escuadron.pizarraDescartado', 'Descartado'),
  }[como])

  // Una función (no un componente adentro de otro): así la lista no se vuelve a armar entera en cada cambio.
  const tarjeta = (c: TerminadoDeLaPizarra) => {
    const como = comoTermino(c)
    const delAviso = c.id === resaltado?.id
    // Sin el renglón lo_construye, sin «Lo pensaron» y sin los ** de los títulos: acá no se muestra Markdown.
    const plan = sinNegritas(separarLoPensaron(separarLoConstruye(c.plan).plan).plan).trim()
    const pr = enlaceSeguro(c.pr)
    const fecha = fechaCorta(c.terminado ?? c.actualizado)
    const datos = [
      c.lado === 'plan' ? t('escuadron.terminadoDelPlan', 'Del plan') : null,
      nombreDePila(c.quien) || null,
      fecha ? t('escuadron.terminadoCuando', 'Terminó el {{fecha}}', { fecha }) : null,
    ].filter(Boolean).join(' · ')
    // La nota del publicador solo si dice algo más que cómo terminó («Publicado: ya está en la plataforma» no).
    const nota = notaDeLoTerminado(c.decision_nota)
    const desplegable = plan || c.detalle
    return (
      <li key={c.id} id={`terminado-${c.id}`} className={`rounded-md border bg-white px-4 py-3 dark:bg-slate-900 ${
        delAviso ? 'border-brand-500 ring-2 ring-brand-500/30' : 'border-slate-200 dark:border-slate-700'}`}>
        <div className="flex items-start justify-between gap-3">
          <p className="min-w-0 break-words text-base font-semibold leading-snug text-slate-900 dark:text-slate-50">{c.titulo}</p>
          <p className="flex shrink-0 items-center gap-1.5 pt-0.5 text-sm text-slate-700 dark:text-slate-300">
            <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${PUNTO[como]}`} />
            {comoDicho(como)}
          </p>
        </div>
        {datos && <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">{datos}</p>}
        {nota && <p className="mt-2 break-words text-[15px] leading-relaxed text-slate-800 dark:text-slate-200">{nota}</p>}
        {pr && (
          <p className="mt-1">
            <a href={pr} target="_blank" rel="noopener noreferrer nofollow"
              className="inline-flex min-h-[40px] items-center gap-1 text-[15px] font-medium text-brand-700 underline-offset-2 hover:underline dark:text-brand-300 md:min-h-[32px]">
              {t('escuadron.verElCambio', 'Ver el cambio')} <ExternalLink size={14} aria-hidden />
            </a>
          </p>
        )}
        {desplegable && (
          <details open={delAviso} className="group">
            <summary className="inline-flex min-h-[40px] cursor-pointer list-none items-center gap-1 text-[15px] font-medium text-brand-700 underline-offset-2 hover:underline dark:text-brand-300 md:min-h-[32px] [&::-webkit-details-marker]:hidden">
              {plan ? t('escuadron.terminadoVerPlan', 'Ver el plan') : t('escuadron.terminadoVerDetalle', 'Ver el detalle')}
              <ChevronDown size={15} className="shrink-0 transition group-open:rotate-180 motion-reduce:transition-none" aria-hidden />
            </summary>
            <p className="mt-1 whitespace-pre-line break-words text-[15px] leading-relaxed text-slate-800 dark:text-slate-200">
              {desplegable}
            </p>
          </details>
        )}
      </li>
    )
  }

  const lista = conElResaltado(items, resaltado)
  const quedan = faltan(pagina?.total ?? 0, items.length)
  // El aviso era de un pedido que no está ni en la pizarra ni acá (lo borraron, o el link está mal).
  const noEsta = !!resaltar && !q && !!pagina && !resaltado

  return (
    <div aria-busy={cargando}>
      {pagina && !error && lista.length > 0 && (
        <p className="px-1 pb-3 text-sm text-slate-600 dark:text-slate-400">
          {t('escuadron.terminadosResumen', '{{count}} pedidos terminados, del más reciente al más viejo.', { count: pagina.total })}
        </p>
      )}
      {noEsta && (
        <p role="status" className="mb-2 rounded-xl bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
          {t('escuadron.terminadoNoEsta', 'No encontré el pedido #{{n}}: no está en la pizarra ni entre los terminados.', { n: resaltar })}
        </p>
      )}
      {error && (
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800 dark:border-red-900/50 dark:bg-red-950/40 dark:text-red-300">
          <span>{error}</span>
          <button type="button" onClick={() => traer(1)} className="btn-secondary min-h-[36px] text-sm">{t('escuadron.reintentar', 'Probar de nuevo')}</button>
        </div>
      )}
      {!error && !cargando && lista.length === 0 && (
        <p className="px-3 py-8 text-center text-sm text-slate-600 dark:text-slate-400">
          {q
            ? t('escuadron.archivoNadaConEso', 'No encontré nada con «{{q}}».', { q })
            : t('escuadron.terminadosVacio', 'Todavía no hay pedidos terminados. Lo que se publica o se descarta en la pizarra aparece acá.')}
        </p>
      )}
      <ul className="space-y-3">{lista.map(tarjeta)}</ul>
      {cargando && (
        <div className="mt-2 space-y-2" aria-hidden>
          {[0, 1, 2].map(i => <div key={i} className="h-16 animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />)}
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
  )
}
