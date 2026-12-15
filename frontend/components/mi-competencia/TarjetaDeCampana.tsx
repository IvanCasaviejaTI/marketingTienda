'use client'

import { ExternalLink, ThumbsDown, ThumbsUp } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import Portada from '@/components/mi-competencia/Portada'
import {
  diaCorto, diasQueFaltan, seccionDe, tituloDe,
  type CampanaDelComercial, type NivelDeFuerza,
} from '@/lib/mi-competencia'

const RAYITAS = ['h-[6px]', 'h-[9px]', 'h-[12px]']

/** Qué tan fuerte es: tres rayitas (como la señal del teléfono) y la palabra. */
export function Fuerza({ nivel, porQue }: { nivel: NivelDeFuerza; porQue?: string }) {
  const { t } = useTranslation()
  const n = nivel === 'fuerte' ? 3 : nivel === 'media' ? 2 : 1
  const palabra = {
    fuerte: t('miCompetencia.fuerte', 'Fuerte'),
    media: t('miCompetencia.media', 'Media'),
    suave: t('miCompetencia.suave', 'Suave'),
  }[nivel] ?? nivel
  return (
    <span className="inline-flex items-center gap-1.5" title={porQue || undefined}>
      <span aria-hidden className="flex items-end gap-[2px]">
        {RAYITAS.map((alto, i) => (
          <span key={alto} className={`w-[3px] rounded-[1px] ${alto} ${
            i < n
              ? nivel === 'fuerte' ? 'bg-rose-600 dark:bg-rose-400' : 'bg-slate-700 dark:bg-slate-200'
              : 'bg-slate-300 dark:bg-slate-600'
          }`} />
        ))}
      </span>
      <span className={nivel === 'fuerte' ? 'font-semibold text-slate-900 dark:text-slate-100' : ''}>{palabra}</span>
    </span>
  )
}

/** «Termina hoy», «Termina mañana», «Hasta el 06/01», o nada. */
export function useHasta(hasta: string, hoy: string): { texto: string | null; pronto: boolean } {
  const { t } = useTranslation()
  const faltan = diasQueFaltan(hasta, hoy)
  const texto = faltan === null ? null
    : faltan < 0 ? t('miCompetencia.termino', 'Terminó el {{dia}}', { dia: diaCorto(hasta) })
      : faltan === 0 ? t('miCompetencia.terminaHoy', 'Termina hoy')
        : faltan === 1 ? t('miCompetencia.terminaManana', 'Termina mañana')
          : t('miCompetencia.hasta', 'Hasta el {{dia}}', { dia: diaCorto(hasta) })
  return { texto, pronto: faltan !== null && faltan >= 0 && faltan <= 3 }
}

const ICONO = 'flex h-7 w-7 items-center justify-center rounded-md text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100'

/**
 * Una campaña en el carrusel: la portada, la cadena, hasta cuándo va, el
 * título y qué tan fuerte es. Tocándola se abre entera (DetalleDeCampana).
 * Abajo, ir a la promo en la página de la cadena y los dos botones con los
 * que cada uno afina lo que ve («Más de esto», «No me interesa»).
 */
export default function TarjetaDeCampana({ campana: c, hoy, soloLectura, onAbrir, onReaccion }: {
  campana: CampanaDelComercial
  /** La fecha de la corrida (AAAA-MM-DD): para «termina mañana». */
  hoy: string
  /** El ejemplo: los botones no guardan nada. */
  soloLectura: boolean
  onAbrir: (clave: string) => void
  onReaccion: (clave: string, reaccion: 'mas' | 'no' | null) => void
}) {
  const { t } = useTranslation()
  const { titulo } = tituloDe(c.promo)
  const hasta = useHasta(c.hasta, hoy)
  const seccion = c.secciones[0] ? seccionDe(c.secciones[0]) : null
  const mas = c.reaccion === 'mas'
  const link = /^https:\/\//.test(c.link) ? c.link : null
  const enElEjemplo = soloLectura ? ` (${t('miCompetencia.enElEjemploNoSeGuarda', 'En el ejemplo no se guarda').toLowerCase()})` : ''

  return (
    <li className="flex w-[17rem] shrink-0 snap-start">
      <div className="group flex w-full flex-col overflow-hidden rounded-xl border border-slate-200 bg-white transition hover:border-slate-300 hover:shadow-card-hover dark:border-slate-700 dark:bg-slate-900 dark:hover:border-slate-600">
        <button type="button" onClick={() => onAbrir(c.clave)} data-clave={c.clave}
          className="flex flex-1 flex-col text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-500">
          <Portada huella={c.banner} cadena={c.cadena} textos={[c.promo, c.tipo]}
            alt={t('miCompetencia.bannerDe', 'Banner de {{cadena}}: {{promo}}', { cadena: c.cadena, promo: titulo })} />
          <span className="flex w-full flex-1 flex-col gap-1.5 px-3 pb-2 pt-3">
            <span className="flex items-center justify-between gap-2 text-xs">
              <span className="min-w-0 truncate font-semibold text-slate-900 dark:text-slate-100">
                {c.cadena}
                {c.nueva && <span className="ml-1.5 font-medium text-brand-700 dark:text-brand-300">· {t('miCompetencia.nuevaCorto', 'Nueva')}</span>}
              </span>
              {hasta.texto && (
                <span className={`shrink-0 ${hasta.pronto ? 'font-medium text-rose-700 dark:text-rose-300' : 'text-slate-500 dark:text-slate-400'}`}>{hasta.texto}</span>
              )}
            </span>
            <span className="line-clamp-3 min-h-[3.6em] text-sm font-medium leading-snug text-slate-800 group-hover:text-slate-950 dark:text-slate-200 dark:group-hover:text-white">
              {titulo}
            </span>
          </span>
        </button>
        <div className="flex items-center gap-1.5 border-t border-slate-100 py-1 pl-3 pr-1.5 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
          <Fuerza nivel={c.fuerza.nivel} porQue={c.fuerza.por_que} />
          {seccion && <span className="min-w-0 truncate">· {seccion}</span>}
          <span className="ml-auto flex shrink-0 items-center">
            {link && (
              <a href={link} target="_blank" rel="noopener noreferrer nofollow" className={ICONO}
                title={t('miCompetencia.irALaPromo', 'Ir a la promo en {{cadena}}', { cadena: c.cadena })}
                aria-label={t('miCompetencia.irALaPromo', 'Ir a la promo en {{cadena}}', { cadena: c.cadena })}>
                <ExternalLink size={14} aria-hidden />
              </a>
            )}
            <button type="button" aria-pressed={mas} onClick={() => onReaccion(c.clave, mas ? null : 'mas')}
              title={t('miCompetencia.masDeEsto', 'Más de esto') + enElEjemplo}
              aria-label={t('miCompetencia.masDeEsto', 'Más de esto')}
              className={`${ICONO} ${mas ? '!text-brand-700 dark:!text-brand-300' : ''}`}>
              <ThumbsUp size={14} aria-hidden fill={mas ? 'currentColor' : 'none'} />
            </button>
            <button type="button" onClick={() => onReaccion(c.clave, 'no')}
              title={t('miCompetencia.noMeInteresa', 'No me interesa') + enElEjemplo}
              aria-label={t('miCompetencia.noMeInteresa', 'No me interesa')} className={ICONO}>
              <ThumbsDown size={14} aria-hidden />
            </button>
          </span>
        </div>
      </div>
    </li>
  )
}
