'use client'

import { AlertTriangle, CheckCircle2, CircleDashed, Hammer, Hand, PauseCircle, UserCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { EstadoDeEtapaDelProyecto, EtapaDelProyecto, ProyectoDelEscuadron } from '@/lib/api'
import {
  aDia, barras, ddmm, estaAtrasada, marcas, nombreDeEtapa, posicion, type Escala, type EtapaParaDibujar,
} from '@/lib/escuadron/proyectos'

/**
 * Los colores de cada estado (los mismos tonos que la pizarra: en curso ámbar, esperando a Ivan violeta), validados
 * con el validador de paletas en claro y en oscuro (22/12/2026). El estado nunca va solo con el color: la ficha lleva
 * ícono y texto, y lo atrasado, rayado, ícono y «+N d».
 */
export const ESTILO: Record<EstadoDeEtapaDelProyecto, { barra: string; pista: string; ficha: string }> = {
  en_fila: {
    barra: 'bg-slate-300 dark:bg-slate-600', pista: 'bg-slate-100 dark:bg-slate-800',
    ficha: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  },
  en_curso: {
    barra: 'bg-amber-500', pista: 'bg-amber-100 dark:bg-amber-900/40',
    ficha: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  },
  para_ivan: {
    barra: 'bg-violet-500', pista: 'bg-violet-100 dark:bg-violet-900/40',
    ficha: 'bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-200',
  },
  publicada: {
    barra: 'bg-emerald-600', pista: 'bg-emerald-100 dark:bg-emerald-900/40',
    ficha: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
  },
  frenada: {
    barra: 'bg-slate-400', pista: 'bg-slate-200 dark:bg-slate-700',
    ficha: 'bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-100',
  },
  en_pausa: {
    barra: 'bg-slate-300 dark:bg-slate-600', pista: 'bg-slate-100 dark:bg-slate-800',
    ficha: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400',
  },
}

export const ICONO: Record<EstadoDeEtapaDelProyecto, typeof Hammer> = {
  en_fila: CircleDashed, en_curso: Hammer, para_ivan: UserCheck, publicada: CheckCircle2, frenada: Hand,
  en_pausa: PauseCircle,
}

/** Lo atrasado: rojo con rayado a 45°, para que no dependa solo del color. */
export const RAYADO = 'bg-[repeating-linear-gradient(135deg,#dc2626_0_3px,#fca5a5_3px_6px)] dark:bg-[repeating-linear-gradient(135deg,#ef4444_0_3px,#7f1d1d_3px_6px)]'
export const TEXTO_ATRASADO = 'text-red-700 dark:text-red-300'

/** Los textos de cada etapa: el estado, el atraso, las fechas y la frase entera para el lector de pantalla. */
export function useTextosDeEtapa() {
  const { t } = useTranslation()
  const estado = (e: string) => ({
    en_fila: t('proyectos.enFila', 'En fila'),
    en_curso: t('proyectos.enCurso', 'En curso'),
    para_ivan: t('proyectos.paraIvan', 'Esperando a Ivan'),
    publicada: t('proyectos.publicada', 'Publicada'),
    frenada: t('proyectos.frenada', 'Frenada'),
    en_pausa: t('proyectos.enPausa', 'En pausa'),
  }[e] ?? e)
  const atraso = (a: EtapaDelProyecto['atraso'] | null | undefined): string => {
    if (!a) return ''
    const n = a.dias
    switch (a.tipo) {
      case 'a_tiempo': return t('proyectos.aTiempo', 'A tiempo')
      case 'tarde': return n === 1 ? t('proyectos.tardeUno', 'Se publicó 1 día tarde') : t('proyectos.tarde', 'Se publicó {{n}} días tarde', { n })
      case 'atrasada': return n === 1 ? t('proyectos.atrasadaUno', 'Atrasada 1 día') : t('proyectos.atrasada', 'Atrasada {{n}} días', { n })
      case 'esperando': return n === 1
        ? t('proyectos.esperandoUno', 'Esperando a otros: 1 día de atraso')
        : t('proyectos.esperando', 'Esperando a otros: {{n}} días de atraso', { n })
      case 'no_arranco': return n === 1 ? t('proyectos.noArrancoUno', 'No arrancó: 1 día') : t('proyectos.noArranco', 'No arrancó: {{n}} días', { n })
      case 'sin_fecha': return t('proyectos.sinFechaEstimada', 'Sin fecha estimada')
      case 'en_pausa': return t('proyectos.enPausa', 'En pausa')
      default: return ''
    }
  }
  const estimado = (e: EtapaParaDibujar) => {
    if (e.inicio_estimado && e.fin_estimado && e.inicio_estimado !== e.fin_estimado) {
      return t('proyectos.estimadoDelAl', 'Estimado del {{desde}} al {{hasta}}', { desde: ddmm(e.inicio_estimado), hasta: ddmm(e.fin_estimado) })
    }
    if (e.fin_estimado) return t('proyectos.estimadoPara', 'Estimado para el {{fecha}}', { fecha: ddmm(e.fin_estimado) })
    if (e.inicio_estimado) return t('proyectos.estimadoDesde', 'Estimado desde el {{fecha}}', { fecha: ddmm(e.inicio_estimado) })
    return ''
  }
  const real = (e: EtapaParaDibujar) => {
    if (e.estado === 'publicada') {
      if (e.inicio_real && e.fin_real && e.inicio_real !== e.fin_real) {
        return t('proyectos.realDelAl', 'Real del {{desde}} al {{hasta}}', { desde: ddmm(e.inicio_real), hasta: ddmm(e.fin_real) })
      }
      if (e.fin_real) return t('proyectos.publicadaEl', 'Publicada el {{fecha}}', { fecha: ddmm(e.fin_real) })
      return ''
    }
    if (e.inicio_real) return t('proyectos.realDesde', 'Real desde el {{fecha}}', { fecha: ddmm(e.inicio_real) })
    return ''
  }
  /** «Etapa 2: publicada. Real del 21/12 al 22/12. A tiempo.» */
  const frase = (e: EtapaDelProyecto) => {
    const dicho = estado(e.estado)
    // Solo la primera letra en minúscula: «esperando a Ivan», no «esperando a ivan».
    const partes = [`${nombreDeEtapa(e)}: ${dicho.charAt(0).toLowerCase()}${dicho.slice(1)}`, estimado(e), real(e)]
    const a = atraso(e.atraso)
    if (a && e.atraso.tipo !== 'en_pausa') partes.push(a)
    if (e.estado === 'frenada' && e.esperando_a) partes.push(t('proyectos.espera', 'Espera: {{quien}}', { quien: e.esperando_a }))
    return partes.filter(Boolean).join('. ') + '.'
  }
  return { estado, atraso, estimado, real, frase }
}

/** La ficha de estado: ícono y texto (nunca solo el color). */
export function FichaDeEstado({ estado }: { estado: EstadoDeEtapaDelProyecto }) {
  const { estado: dicho } = useTextosDeEtapa()
  const Icono = ICONO[estado] ?? CircleDashed
  return (
    <span className={`inline-flex max-w-full shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${ESTILO[estado]?.ficha ?? ESTILO.en_fila.ficha}`}>
      <Icono size={12} className="shrink-0" aria-hidden /> <span className="truncate">{dicho(estado)}</span>
    </span>
  )
}

/** La marca de atraso: ícono y «+N d» (con el texto entero para el lector de pantalla). */
export function MarcaDeAtraso({ atraso }: { atraso: EtapaDelProyecto['atraso'] }) {
  const { atraso: dicho } = useTextosDeEtapa()
  if (!estaAtrasada(atraso)) return null
  return (
    <span className={`inline-flex shrink-0 items-center gap-1 text-[11px] font-semibold tabular-nums ${TEXTO_ATRASADO}`} title={dicho(atraso)}>
      <AlertTriangle size={12} className="shrink-0" aria-hidden />
      <span aria-hidden>+{atraso.dias} d</span>
      <span className="sr-only">{dicho(atraso)}</span>
    </span>
  )
}

/**
 * La línea de tiempo de un proyecto (un Gantt simple en HTML y CSS, sin librería): a la izquierda el nombre de cada
 * etapa con su ficha; a la derecha, lo estimado como una franja clara y lo real como una barra fina encima, del color
 * de su estado. Lo atrasado, rayado en rojo con «+N d». La raya de hoy cruza todo. Cada fila es un botón que abre el
 * detalle; las barras son para la vista (el botón dice lo mismo en palabras, y el cartelito al pasar, también).
 */
export default function LineaDeTiempo({ proyecto, escala, hoy, abierta, onAbrir, botones }: {
  proyecto: ProyectoDelEscuadron
  escala: Escala
  hoy: string
  /** La etapa con el detalle abierto. */
  abierta: number | null
  onAbrir: (etapaId: number) => void
  /** Los botones de cada etapa, para devolverles el foco al cerrar el detalle. */
  botones: React.MutableRefObject<Record<string, HTMLButtonElement | null>>
}) {
  const { t } = useTranslation()
  const textos = useTextosDeEtapa()
  const ticks = marcas(escala)
  const medioDia = 50 / escala.dias
  const dHoy = aDia(hoy)
  const hoyAdentro = dHoy >= escala.desde && dHoy <= escala.hasta
  const xHoy = posicion(dHoy, escala) + medioDia

  return (
    <div>
      {/* El eje: los días (dd/mm, hora de Montevideo) y la etiqueta de hoy. */}
      <div aria-hidden className="grid grid-cols-[12rem_minmax(0,1fr)] items-end gap-3 px-1">
        <span className="pb-1 text-[11px] font-medium text-slate-500 dark:text-slate-400">{t('proyectos.etapa', 'Etapa')}</span>
        <div className="relative h-9">
          {ticks.map(m => (
            <span key={m.dia} style={{ left: `${m.izquierda + medioDia}%` }}
              className="absolute bottom-0 -translate-x-1/2 whitespace-nowrap text-[11px] tabular-nums text-slate-500 dark:text-slate-400">
              {m.etiqueta}
            </span>
          ))}
          {hoyAdentro && (
            <span style={{ left: `${xHoy}%` }}
              className="absolute top-0 -translate-x-1/2 whitespace-nowrap rounded bg-slate-900 px-1.5 py-px text-[11px] font-semibold text-white dark:bg-slate-100 dark:text-slate-900">
              {t('proyectos.hoy', 'Hoy {{fecha}}', { fecha: ddmm(hoy) })}
            </span>
          )}
        </div>
      </div>
      <ul className="mt-1 space-y-0.5">
        {proyecto.etapas.map(e => {
          const b = barras(e, escala, hoy)
          const pausa = e.estado === 'en_pausa'
          const frase = textos.frase(e)
          const finAtraso = b.atrasado ? b.atrasado.izquierda + b.atrasado.ancho : null
          const clave = `linea-${e.id}`
          return (
            <li key={e.id}>
              <button
                ref={x => { botones.current[clave] = x }}
                type="button"
                onClick={() => onAbrir(e.id)}
                aria-label={frase}
                aria-haspopup="dialog"
                aria-expanded={abierta === e.id}
                className={`group grid min-h-[48px] w-full grid-cols-[12rem_minmax(0,1fr)] items-center gap-3 rounded-lg px-1 py-1 text-left transition hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-500 dark:hover:bg-slate-800/60 ${
                  abierta === e.id ? 'bg-brand-50 ring-1 ring-brand-300 dark:bg-brand-950/40 dark:ring-brand-700' : ''}`}
              >
                <span className="flex min-w-0 flex-col items-start gap-0.5">
                  <span className="w-full truncate text-sm font-medium text-slate-900 dark:text-slate-100">{nombreDeEtapa(e)}</span>
                  <FichaDeEstado estado={e.estado} />
                </span>
                <span aria-hidden className="relative block h-9">
                  {ticks.map(m => (
                    <span key={m.dia} style={{ left: `${m.izquierda}%` }} className="absolute inset-y-0 w-px bg-slate-100 dark:bg-slate-800" />
                  ))}
                  {b.estimado && (
                    <span style={{ left: `${b.estimado.izquierda}%`, width: `${b.estimado.ancho}%` }}
                      className="absolute top-1/2 h-5 -translate-y-1/2 rounded bg-slate-200 dark:bg-slate-700" />
                  )}
                  {b.real && (
                    <span style={{ left: `${b.real.izquierda}%`, width: `${b.real.ancho}%` }}
                      className={`absolute top-1/2 h-2.5 -translate-y-1/2 rounded ${ESTILO[e.estado]?.barra ?? ESTILO.en_fila.barra}`} />
                  )}
                  {b.atrasado && (
                    <span style={{ left: `${b.atrasado.izquierda}%`, width: `${b.atrasado.ancho}%` }}
                      className={`absolute top-1/2 h-2.5 -translate-y-1/2 rounded ${RAYADO}`} />
                  )}
                  {finAtraso !== null && estaAtrasada(e.atraso) && (
                    <span style={finAtraso > 88 ? { right: `${100 - b.atrasado!.izquierda}%` } : { left: `${finAtraso}%` }}
                      className={`absolute top-1/2 flex -translate-y-1/2 items-center gap-0.5 whitespace-nowrap px-1 text-[11px] font-semibold tabular-nums ${TEXTO_ATRASADO}`}>
                      <AlertTriangle size={12} className="shrink-0" /> +{e.atraso.dias} d
                    </span>
                  )}
                  {/* En fila y ya pasó su inicio estimado: la marca va en hoy, que es hasta donde se atrasó. */}
                  {e.atraso.tipo === 'no_arranco' && e.atraso.dias > 0 && hoyAdentro && (
                    <span style={xHoy > 88 ? { right: `${100 - xHoy}%` } : { left: `${xHoy}%` }}
                      className={`absolute top-1/2 flex -translate-y-1/2 items-center gap-0.5 whitespace-nowrap px-1 text-[11px] font-semibold tabular-nums ${TEXTO_ATRASADO}`}>
                      <AlertTriangle size={12} className="shrink-0" /> +{e.atraso.dias} d
                    </span>
                  )}
                  {b.sinFechas && (
                    <span className="absolute left-1 top-1/2 -translate-y-1/2 text-[11px] italic text-slate-500 dark:text-slate-400">
                      {pausa ? t('proyectos.enPausa', 'En pausa') : t('proyectos.sinFecha', 'sin fecha')}
                    </span>
                  )}
                  {pausa && !b.sinFechas && (
                    <span className="absolute right-1 top-1/2 -translate-y-1/2 text-[11px] italic text-slate-500 dark:text-slate-400">
                      {t('proyectos.enPausa', 'En pausa')}
                    </span>
                  )}
                  {hoyAdentro && (
                    <span style={{ left: `${xHoy}%` }} className="absolute inset-y-0 w-px bg-slate-900 dark:bg-slate-100" />
                  )}
                  {/* El cartelito al pasar o con el foco: dice lo mismo que el botón. */}
                  <span className="pointer-events-none absolute bottom-full left-0 z-20 mb-1 hidden max-w-sm rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs leading-snug text-white shadow-lg group-hover:block group-focus-visible:block dark:bg-slate-100 dark:text-slate-900">
                    {frase}
                  </span>
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
