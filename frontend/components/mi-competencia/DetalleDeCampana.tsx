'use client'

import { useEffect, useRef, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { ChevronLeft, ChevronRight, ExternalLink, ThumbsDown, ThumbsUp, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import Portada from '@/components/mi-competencia/Portada'
import { Fuerza, useHasta } from '@/components/mi-competencia/TarjetaDeCampana'
import {
  descuentoDicho, diaCorto, dondeDicho, precioDicho, seccionDicha, tituloDe,
  type CampanaDelComercial, type RazonDeCampana,
} from '@/lib/mi-competencia'

/**
 * Una campaña abierta (Ivan, 15/12/2026: «si quieren expandir puedan abrir la
 * tarjeta a un modal más grande»): el banner grande, todo lo que se sabe de
 * ella, sus productos y los dos botones para afinar lo que se ve. Con las
 * flechas (o ← →) se pasa a la de al lado en su fila; Escape o tocar afuera
 * la cierra.
 */
export default function DetalleDeCampana({
  campana: c, hoy, lugar, total, soloLectura, onAnterior, onSiguiente, onCerrar, onReaccion,
}: {
  campana: CampanaDelComercial
  hoy: string
  /** En qué lugar de su fila está (desde 1) y cuántas hay. */
  lugar: number
  total: number
  soloLectura: boolean
  onAnterior: (() => void) | null
  onSiguiente: (() => void) | null
  onCerrar: () => void
  onReaccion: (clave: string, reaccion: 'mas' | 'no' | null) => void
}) {
  const { t } = useTranslation()
  const marco = useRef<HTMLDivElement>(null)
  const { titulo, etiqueta, completo } = tituloDe(c.promo)
  const hasta = useHasta(c.hasta, hoy)

  // El foco entra al abrir y vuelve a la tarjeta al cerrar.
  useEffect(() => {
    const antes = document.activeElement as HTMLElement | null
    marco.current?.focus()
    return () => { antes?.focus?.() }
  }, [])

  useEffect(() => {
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCerrar()
      else if (e.key === 'ArrowLeft' && onAnterior) onAnterior()
      else if (e.key === 'ArrowRight' && onSiguiente) onSiguiente()
    }
    window.addEventListener('keydown', alTeclear)
    return () => window.removeEventListener('keydown', alTeclear)
  }, [onCerrar, onAnterior, onSiguiente])

  // Al pasar a otra, el texto arranca de arriba.
  useEffect(() => { marco.current?.querySelector('[data-cuerpo]')?.scrollTo({ top: 0 }) }, [c.clave])

  const razon = (r: RazonDeCampana) => {
    switch (r.tipo) {
      case 'seccion': return t('miCompetencia.razonSeccion', 'Seguís {{s}}', { s: seccionDicha(r.valor) })
      case 'marca': return t('miCompetencia.razonMarca', 'Marca {{m}}', { m: r.valor })
      case 'foco': return r.hasta
        ? t('miCompetencia.razonFocoHasta', 'Tu plan: {{p}} (hasta el {{dia}})', { p: r.valor, dia: diaCorto(r.hasta) })
        : t('miCompetencia.razonFoco', 'Tu plan: {{p}}', { p: r.valor })
      case 'general': return t('miCompetencia.razonGeneral', 'Para toda la tienda')
      case 'mas': return t('miCompetencia.razonMas', 'Pediste más de esto')
      default: return r.valor
    }
  }

  const seccionPor = ({
    productos: t('miCompetencia.porProductos', 'según sus productos'),
    'toda la tienda': t('miCompetencia.porTodaLaTienda', 'es para toda la tienda'),
    'la cadena': t('miCompetencia.porCadena', 'según lo que vende la cadena'),
    'el texto': t('miCompetencia.porTexto', 'según lo que dice la promo'),
    'la marca': t('miCompetencia.porMarca', 'según la marca'),
    Valentina: t('miCompetencia.porValentina', 'la leyó Valentina en el banner'),
  } as Record<string, string>)[c.seccion_por]

  const secciones = (c.subsecciones.length ? c.subsecciones : c.secciones).map(seccionDicha)
  const vigencia = c.desde && c.hasta
    ? `${diaCorto(c.desde)} – ${diaCorto(c.hasta)}`
    : c.hasta ? t('miCompetencia.hastaEl', 'hasta el {{dia}}', { dia: diaCorto(c.hasta) }) : (c.vigencia || '')
  const donde = dondeDicho(c.posicion)
  // A dónde lleva la promo (el listado) y dónde la vimos (la portada, las bases).
  const link = /^https:\/\//.test(c.link) ? c.link : null
  const vista = /^https:\/\//.test(c.fuente) && c.fuente !== c.link ? c.fuente : null
  const mas = c.reaccion === 'mas'

  const datos: { nombre: string; valor: ReactNode }[] = []
  if (vigencia) datos.push({ nombre: t('miCompetencia.vigencia', 'Vigencia'), valor: (
    <>{vigencia}{hasta.texto && <span className={`ml-1.5 ${hasta.pronto ? 'font-medium text-rose-700 dark:text-rose-300' : 'text-slate-500 dark:text-slate-400'}`}>· {hasta.texto.toLowerCase()}</span>}</>
  ) })
  if (c.dias.trim()) datos.push({ nombre: t('miCompetencia.dias', 'Días'), valor: c.dias })
  if (c.medio_condicion.trim()) datos.push({ nombre: t('miCompetencia.condicion', 'Con'), valor: c.medio_condicion })
  if (c.tipo.trim()) datos.push({ nombre: t('miCompetencia.tipo', 'Tipo'), valor: c.tipo })
  if (donde || vista) datos.push({ nombre: t('miCompetencia.donde', 'Dónde está'), valor: (
    <>
      {donde}
      {vista && (
        <a href={vista} target="_blank" rel="noopener noreferrer nofollow"
          className={`${donde ? 'ml-1.5 ' : ''}inline-flex items-center gap-1 text-brand-700 hover:underline dark:text-brand-300`}>
          {t('miCompetencia.verLaPagina', 'ver la página')} <ExternalLink size={12} aria-hidden />
        </a>
      )}
    </>
  ) })
  if (secciones.length) datos.push({ nombre: t('miCompetencia.seccion', 'Sección'), valor: (
    <>{secciones.join(', ')}{seccionPor && <span className="text-slate-500 dark:text-slate-400"> ({seccionPor})</span>}</>
  ) })
  datos.push({ nombre: t('miCompetencia.queTanFuerte', 'Qué tan fuerte'), valor: (
    <span className="inline-flex flex-wrap items-center gap-x-2">
      <Fuerza nivel={c.fuerza.nivel} />
      {c.fuerza.por_que && <span className="text-slate-500 dark:text-slate-400">{c.fuerza.por_que}</span>}
    </span>
  ) })
  if (c.por_que.length) datos.push({ nombre: t('miCompetencia.porQueLaVes', 'Por qué la ves'), valor: c.por_que.map(razon).join(' · ') })

  const flecha = 'flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 transition hover:bg-slate-100 disabled:opacity-30 disabled:hover:bg-transparent dark:text-slate-300 dark:hover:bg-slate-800'

  // Directo en el body y sobre el menú (z-50): adentro de la página, el velo no tapaba el menú ni la barra de arriba.
  return createPortal(
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-slate-900/50 animate-fade-in md:items-center md:p-6"
      onMouseDown={e => { if (e.target === e.currentTarget) onCerrar() }}>
      <div ref={marco} tabIndex={-1} role="dialog" aria-modal="true" aria-labelledby="campana-abierta"
        className="flex max-h-[94vh] w-full flex-col overflow-hidden rounded-t-2xl bg-white shadow-panel outline-none dark:bg-slate-900 md:max-h-[min(54rem,calc(100vh-3rem))] md:max-w-5xl md:rounded-2xl">
        <div className="flex shrink-0 items-center gap-2 border-b border-slate-200 py-2 pl-5 pr-2 dark:border-slate-700">
          <p className="min-w-0 flex-1 truncate text-sm">
            <span className="font-semibold text-slate-900 dark:text-slate-100">{c.cadena}</span>
            {c.nueva && <span className="ml-2 text-brand-700 dark:text-brand-300">{t('miCompetencia.nueva', 'Nueva hoy')}</span>}
            {etiqueta && <span className="ml-2 text-slate-500 dark:text-slate-400">{etiqueta}</span>}
          </p>
          {total > 1 && (
            <>
              <span className="text-xs tabular-nums text-slate-500 dark:text-slate-400">{t('miCompetencia.lugar', '{{i}} de {{n}}', { i: lugar, n: total })}</span>
              <button type="button" onClick={onAnterior ?? undefined} disabled={!onAnterior} className={flecha}
                aria-label={t('miCompetencia.anterior', 'Anterior')}>
                <ChevronLeft size={18} aria-hidden />
              </button>
              <button type="button" onClick={onSiguiente ?? undefined} disabled={!onSiguiente} className={flecha}
                aria-label={t('miCompetencia.siguiente', 'Siguiente')}>
                <ChevronRight size={18} aria-hidden />
              </button>
            </>
          )}
          <button type="button" onClick={onCerrar} className={flecha} aria-label={t('common.close', 'Cerrar')}>
            <X size={18} aria-hidden />
          </button>
        </div>

        <div data-cuerpo className="min-h-0 flex-1 overflow-y-auto md:grid md:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          <div className="border-b border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-950/40 md:border-b-0 md:border-r">
            <div className="md:sticky md:top-0">
              {link ? (
                // El banner lleva a donde lleva en la página de la cadena.
                <a href={link} target="_blank" rel="noopener noreferrer nofollow" className="block transition hover:opacity-90"
                  title={t('miCompetencia.irALaPromo', 'Ir a la promo en {{cadena}}', { cadena: c.cadena })}>
                  <Portada key={c.clave} huella={c.banner} cadena={c.cadena} textos={[c.promo, c.tipo]} grande
                    alt={t('miCompetencia.bannerDe', 'Banner de {{cadena}}: {{promo}}', { cadena: c.cadena, promo: titulo })} />
                </a>
              ) : (
                <Portada key={c.clave} huella={c.banner} cadena={c.cadena} textos={[c.promo, c.tipo]} grande
                  alt={t('miCompetencia.bannerDe', 'Banner de {{cadena}}: {{promo}}', { cadena: c.cadena, promo: titulo })} />
              )}
              {link && (
                <div className="px-5 py-4">
                  <a href={link} target="_blank" rel="noopener noreferrer nofollow"
                    className="inline-flex min-h-[38px] items-center gap-2 rounded-lg bg-slate-900 px-4 text-sm font-medium text-white transition hover:bg-slate-700 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-200">
                    {t('miCompetencia.irALaPromo', 'Ir a la promo en {{cadena}}', { cadena: c.cadena })}
                    <ExternalLink size={14} aria-hidden />
                  </a>
                  <p className="mt-1.5 break-all text-xs text-slate-500 dark:text-slate-400">{link.replace(/^https:\/\/(www\.)?/, '')}</p>
                </div>
              )}
            </div>
          </div>

          <div className="space-y-5 p-5">
            <div>
              <h2 id="campana-abierta" className="text-xl font-semibold leading-snug text-slate-900 dark:text-slate-50">{titulo}</h2>
              {!completo && (
                <details className="mt-2 text-sm">
                  <summary className="cursor-pointer text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100">
                    {t('miCompetencia.textoCompleto', 'Ver el texto completo')}
                  </summary>
                  <p className="mt-2 max-h-48 overflow-y-auto whitespace-pre-line rounded-lg bg-slate-50 p-3 text-xs leading-relaxed text-slate-700 dark:bg-slate-800 dark:text-slate-300">{c.promo}</p>
                </details>
              )}
            </div>

            <dl className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-4 gap-y-2 text-sm">
              {datos.map(({ nombre, valor }) => (
                <div key={nombre} className="contents">
                  <dt className="text-slate-500 dark:text-slate-400">{nombre}</dt>
                  <dd className="text-slate-800 dark:text-slate-200">{valor}</dd>
                </div>
              ))}
            </dl>

            {c.productos.length > 0 && (
              <div>
                <h3 className="mb-2 text-sm font-semibold text-slate-900 dark:text-slate-100">
                  {c.productos_total > c.productos.length
                    ? t('miCompetencia.productosDe', 'Productos ({{n}} de {{total}})', { n: c.productos.length, total: c.productos_total })
                    : t('miCompetencia.productos', 'Productos')}
                </h3>
                <ul className="divide-y divide-slate-100 border-y border-slate-200 dark:divide-slate-800 dark:border-slate-700">
                  {c.productos.map((p, i) => {
                    const precio = precioDicho(p.moneda, p.precio)
                    const antes = precioDicho(p.moneda, p.precio_antes)
                    const desc = descuentoDicho(p.precio, p.precio_antes)
                    const nombre = p.nombre || t('miCompetencia.sinNombre', 'Producto')
                    const delProducto = p.link && /^https:\/\//.test(p.link) ? p.link : null
                    const fila = (
                      <>
                        <span className="min-w-0 flex-1">
                          <span className="line-clamp-2 text-sm text-slate-800 dark:text-slate-200">{nombre}</span>
                          {p.marca && <span className="block text-xs text-slate-500 dark:text-slate-400">{p.marca}</span>}
                        </span>
                        <span className="shrink-0 text-right">
                          {precio && <span className="block text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">{precio}</span>}
                          {antes && desc && (
                            <span className="block text-xs tabular-nums text-slate-500 dark:text-slate-400">
                              <span className="line-through">{antes}</span> <span className="font-semibold text-emerald-700 dark:text-emerald-300">{desc}</span>
                            </span>
                          )}
                        </span>
                        {delProducto && <ExternalLink size={13} className="mt-1 shrink-0 text-slate-400" aria-label={t('miCompetencia.abreEnLaCadena', 'Se abre en la página de la cadena')} />}
                      </>
                    )
                    return (
                      <li key={`${p.link ?? nombre}-${i}`}>
                        {delProducto ? (
                          <a href={delProducto} target="_blank" rel="noopener noreferrer nofollow"
                            className="-mx-2 flex items-start gap-3 rounded-md px-2 py-2 transition hover:bg-slate-50 dark:hover:bg-slate-800/60">{fila}</a>
                        ) : (
                          <div className="flex items-start gap-3 py-2">{fila}</div>
                        )}
                      </li>
                    )
                  })}
                </ul>
              </div>
            )}
          </div>
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-2 border-t border-slate-200 px-5 py-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] dark:border-slate-700">
          <button type="button" aria-pressed={mas} onClick={() => onReaccion(c.clave, mas ? null : 'mas')}
            title={soloLectura ? t('miCompetencia.enElEjemploNoSeGuarda', 'En el ejemplo no se guarda') : undefined}
            className={`inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border px-3 text-sm font-medium transition ${
              mas
                ? 'border-brand-500 bg-brand-50 text-brand-800 dark:border-brand-400 dark:bg-brand-500/15 dark:text-brand-100'
                : 'border-slate-200 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800'
            }`}>
            <ThumbsUp size={15} aria-hidden /> {t('miCompetencia.masDeEsto', 'Más de esto')}
          </button>
          <button type="button" onClick={() => onReaccion(c.clave, 'no')}
            title={soloLectura ? t('miCompetencia.enElEjemploNoSeGuarda', 'En el ejemplo no se guarda') : undefined}
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-lg border border-slate-200 px-3 text-sm font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
            <ThumbsDown size={15} aria-hidden /> {t('miCompetencia.noMeInteresa', 'No me interesa')}
          </button>
          <p className="ml-auto hidden text-xs text-slate-500 dark:text-slate-400 sm:block">
            {t('miCompetencia.ayudaTeclas', '← → para pasar · Esc para cerrar')}
          </p>
        </div>
      </div>
    </div>,
    document.body,
  )
}
