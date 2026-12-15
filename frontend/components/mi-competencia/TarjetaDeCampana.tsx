'use client'

import { ExternalLink, Flame, Sparkles, ThumbsDown, ThumbsUp, Undo2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import BannerDeCampana from '@/components/mi-competencia/BannerDeCampana'
import {
  descuentoDicho, diaCorto, diasQueFaltan, precioDicho, seccionDicha,
  type CampanaDelComercial, type NivelDeFuerza, type RazonDeCampana,
} from '@/lib/mi-competencia'

const FUERZA: Record<NivelDeFuerza, string> = {
  fuerte: 'bg-rose-100 text-rose-800 dark:bg-rose-500/15 dark:text-rose-200',
  media: 'bg-amber-100 text-amber-900 dark:bg-amber-500/15 dark:text-amber-200',
  suave: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
}

/**
 * Una campaña de la competencia, como la ve el comercial: el banner, la
 * cadena, qué tan fuerte es, hasta cuándo va, de qué sección es (por sus
 * productos), por qué se la mostramos, algunos productos y los dos botones
 * para afinar lo que ve («Más de esto», «No me interesa»).
 */
export default function TarjetaDeCampana({
  campana: c, hoy, soloLectura, oculta, onReaccion,
}: {
  campana: CampanaDelComercial
  /** La fecha de la corrida (AAAA-MM-DD): para «termina mañana». */
  hoy: string
  /** El ejemplo: los botones no guardan nada. */
  soloLectura: boolean
  /** Recién marcada «No me interesa»: queda una línea para deshacer. */
  oculta: boolean
  onReaccion: (clave: string, reaccion: 'mas' | 'no' | null) => void
}) {
  const { t } = useTranslation()

  if (oculta) {
    return (
      <li className="flex items-center justify-between gap-3 rounded-2xl border border-dashed border-slate-300 px-4 py-3 text-sm text-slate-600 dark:border-slate-700 dark:text-slate-400">
        <span className="min-w-0 truncate">
          {t('miCompetencia.ocultaste', 'Ocultaste «{{promo}}» de {{cadena}}', { promo: c.promo, cadena: c.cadena })}
        </span>
        <button type="button" onClick={() => onReaccion(c.clave, null)} className="btn-secondary min-h-[36px] shrink-0 text-xs">
          <Undo2 size={14} aria-hidden /> {t('miCompetencia.deshacer', 'Deshacer')}
        </button>
      </li>
    )
  }

  const nivel = {
    fuerte: t('miCompetencia.fuerte', 'Fuerte'),
    media: t('miCompetencia.media', 'Media'),
    suave: t('miCompetencia.suave', 'Suave'),
  }[c.fuerza.nivel] ?? c.fuerza.nivel

  const faltan = diasQueFaltan(c.hasta, hoy)
  const hasta = faltan === null ? null
    : faltan < 0 ? t('miCompetencia.termino', 'Terminó el {{dia}}', { dia: diaCorto(c.hasta) })
      : faltan === 0 ? t('miCompetencia.terminaHoy', 'Termina hoy')
        : faltan === 1 ? t('miCompetencia.terminaManana', 'Termina mañana')
          : t('miCompetencia.hasta', 'Hasta el {{dia}}', { dia: diaCorto(c.hasta) })
  const pronto = faltan !== null && faltan >= 0 && faltan <= 3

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

  const secciones = c.subsecciones.length ? c.subsecciones : c.secciones
  const detalle = [c.tipo, c.dias, c.medio_condicion].map(x => x.trim()).filter(Boolean)
  const mas = c.reaccion === 'mas'

  return (
    <li className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-white/10 dark:bg-navy-900">
      {c.banner && <BannerDeCampana huella={c.banner} alt={t('miCompetencia.bannerDe', 'Banner de {{cadena}}: {{promo}}', { cadena: c.cadena, promo: c.promo })} />}
      <div className="space-y-3 p-4">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-sm font-bold text-slate-900 dark:text-slate-100">{c.cadena}</span>
          <span title={c.fuerza.por_que || undefined}
            className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${FUERZA[c.fuerza.nivel] ?? FUERZA.suave}`}>
            <Flame size={11} aria-hidden /> {nivel}
          </span>
          {c.nueva && (
            <span className="inline-flex items-center gap-1 rounded-full bg-brand-100 px-2 py-0.5 text-[11px] font-semibold text-brand-800 dark:bg-brand-500/15 dark:text-brand-200">
              <Sparkles size={11} aria-hidden /> {t('miCompetencia.nueva', 'Nueva hoy')}
            </span>
          )}
          {hasta && (
            <span className={`ml-auto text-xs font-medium ${pronto ? 'text-rose-700 dark:text-rose-300' : 'text-slate-600 dark:text-slate-400'}`}>{hasta}</span>
          )}
        </div>

        <p className="text-[15px] font-semibold leading-snug text-slate-900 dark:text-slate-100">{c.promo}</p>
        {detalle.length > 0 && <p className="text-xs text-slate-600 dark:text-slate-400">{detalle.join(' · ')}</p>}
        {c.fuerza.por_que && (
          <p className="text-xs text-slate-600 dark:text-slate-400">
            {t('miCompetencia.fuerzaPorQue', 'Por qué es {{nivel}}: {{por}}', { nivel: nivel.toLowerCase(), por: c.fuerza.por_que })}
          </p>
        )}

        {secciones.length > 0 && (
          <p className="flex flex-wrap items-center gap-1.5 text-xs text-slate-600 dark:text-slate-400">
            {secciones.map(s => (
              <span key={s} className="rounded-md bg-slate-100 px-1.5 py-0.5 font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-200">{seccionDicha(s)}</span>
            ))}
            {seccionPor && <span>{seccionPor}</span>}
          </p>
        )}

        {c.por_que.length > 0 && (
          <div>
            <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {t('miCompetencia.porQueLaVes', 'Por qué la ves')}
            </p>
            <ul className="flex flex-wrap gap-1.5">
              {c.por_que.map((r, i) => (
                <li key={`${r.tipo}-${r.valor}-${i}`}
                  className="rounded-full border border-brand-200 bg-brand-50 px-2 py-0.5 text-xs font-medium text-brand-800 dark:border-brand-500/30 dark:bg-brand-500/10 dark:text-brand-200">
                  {razon(r)}
                </li>
              ))}
            </ul>
          </div>
        )}

        {c.productos.length > 0 && (
          <div>
            <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
              {c.productos_total > c.productos.length
                ? t('miCompetencia.productosDe', 'Productos ({{n}} de {{total}})', { n: c.productos.length, total: c.productos_total })
                : t('miCompetencia.productos', 'Productos')}
            </p>
            <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 dark:divide-slate-800 dark:border-slate-700">
              {c.productos.map((p, i) => {
                const precio = precioDicho(p.moneda, p.precio)
                const antes = precioDicho(p.moneda, p.precio_antes)
                const desc = descuentoDicho(p.precio, p.precio_antes)
                const nombre = p.nombre || t('miCompetencia.sinNombre', 'Producto')
                const fila = (
                  <>
                    <span className="min-w-0 flex-1">
                      <span className="line-clamp-2 text-xs font-medium text-slate-800 dark:text-slate-200">{nombre}</span>
                      {p.marca && <span className="block text-[11px] text-slate-500 dark:text-slate-400">{p.marca}</span>}
                    </span>
                    <span className="shrink-0 text-right">
                      {precio && <span className="block text-xs font-semibold text-slate-900 dark:text-slate-100">{precio}</span>}
                      {antes && desc && (
                        <span className="block text-[11px] text-slate-500 dark:text-slate-400">
                          <span className="line-through">{antes}</span> <span className="font-semibold text-emerald-700 dark:text-emerald-300">{desc}</span>
                        </span>
                      )}
                    </span>
                  </>
                )
                const enlace = p.link && /^https:\/\//.test(p.link) ? p.link : null
                return (
                  <li key={`${p.link ?? nombre}-${i}`}>
                    {enlace ? (
                      <a href={enlace} target="_blank" rel="noopener noreferrer nofollow"
                        className="flex items-start gap-2 px-3 py-2 transition hover:bg-slate-50 dark:hover:bg-slate-800/60">
                        {fila}
                        <ExternalLink size={12} className="mt-0.5 shrink-0 text-slate-400" aria-label={t('miCompetencia.abreEnLaCadena', 'Se abre en la página de la cadena')} />
                      </a>
                    ) : (
                      <div className="flex items-start gap-2 px-3 py-2">{fila}</div>
                    )}
                  </li>
                )
              })}
            </ul>
          </div>
        )}

        <div className="flex flex-wrap gap-2 pt-1">
          <button type="button" aria-pressed={mas} onClick={() => onReaccion(c.clave, mas ? null : 'mas')}
            title={soloLectura ? t('miCompetencia.enElEjemploNoSeGuarda', 'En el ejemplo no se guarda') : undefined}
            className={`inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border px-3 text-sm font-medium transition ${
              mas
                ? 'border-brand-500 bg-brand-50 text-brand-800 dark:border-brand-400 dark:bg-brand-500/15 dark:text-brand-100'
                : 'border-slate-200 text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800'
            }`}>
            <ThumbsUp size={15} aria-hidden /> {t('miCompetencia.masDeEsto', 'Más de esto')}
          </button>
          <button type="button" onClick={() => onReaccion(c.clave, 'no')}
            title={soloLectura ? t('miCompetencia.enElEjemploNoSeGuarda', 'En el ejemplo no se guarda') : undefined}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-slate-200 px-3 text-sm font-medium text-slate-700 transition hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800">
            <ThumbsDown size={15} aria-hidden /> {t('miCompetencia.noMeInteresa', 'No me interesa')}
          </button>
        </div>
      </div>
    </li>
  )
}
