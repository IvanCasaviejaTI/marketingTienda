'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { AlertTriangle, CheckCircle2, CircleDashed, Hammer, Hand, PauseCircle, RefreshCw, UserCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import type { EstadoDeEtapaDelProyecto, EtapaDelProyecto, ProyectoDelEscuadron } from '@/lib/api'
import {
  aDia, barras, ddmm, estaAtrasada, marcas, nombreDeEtapa, posicion, type Escala, type EtapaParaDibujar,
} from '@/lib/escuadron/proyectos'

/**
 * Los colores de cada estado (los mismos tonos que la pizarra: en curso ámbar, esperando a Ivan violeta). Las barras
 * tienen al menos 3:1 contra el fondo y contra la franja estimada, en claro y en oscuro (validado con el validador de
 * la skill dataviz el 22/12/2026: ámbar 700 5,0:1 en claro, 500 6,8:1 en oscuro; violeta 500 / 400; esmeralda 600 /
 * 500; pizarra 500 / 400). El estado nunca va solo con el color: la ficha lleva ícono y texto, y lo atrasado, rayado,
 * ícono y «+N d».
 */
export const ESTILO: Record<EstadoDeEtapaDelProyecto, { barra: string; pista: string; ficha: string }> = {
  en_fila: {
    barra: 'bg-slate-500 dark:bg-slate-400', pista: 'bg-slate-100 dark:bg-slate-800',
    ficha: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
  },
  en_curso: {
    barra: 'bg-amber-700 dark:bg-amber-500', pista: 'bg-amber-100 dark:bg-amber-900/40',
    ficha: 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200',
  },
  para_ivan: {
    barra: 'bg-violet-500 dark:bg-violet-400', pista: 'bg-violet-100 dark:bg-violet-900/40',
    ficha: 'bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-200',
  },
  publicada: {
    barra: 'bg-emerald-600 dark:bg-emerald-500', pista: 'bg-emerald-100 dark:bg-emerald-900/40',
    ficha: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300',
  },
  frenada: {
    barra: 'bg-slate-500 dark:bg-slate-400', pista: 'bg-slate-200 dark:bg-slate-700',
    ficha: 'bg-slate-200 text-slate-800 dark:bg-slate-700 dark:text-slate-100',
  },
  en_pausa: {
    barra: 'bg-slate-500 dark:bg-slate-400', pista: 'bg-slate-100 dark:bg-slate-800',
    ficha: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400',
  },
}

/** Lo estimado: una franja clara con borde punteado (el borde tiene 4,8:1 en claro y 7:1 en oscuro). */
export const FRANJA_ESTIMADA = 'border border-dashed border-slate-500 bg-slate-50 dark:border-slate-400 dark:bg-slate-800'
/** El fin estimado de una etapa sin inicio: una marca en ese día. */
export const MARCA_DE_FIN = 'bg-slate-700 dark:bg-slate-200'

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
  /** «1 parte espera a Ivan» (una etapa en partes que sigue en curso). */
  const partes = (n: number) => (n === 1
    ? t('proyectos.parteEsperaUna', '1 parte espera a Ivan')
    : t('proyectos.partesEsperan', '{{n}} partes esperan a Ivan', { n }))
  /** «Sus tarjetas dicen «Publicada»» (el enganche con la pizarra se perdió un cambio). */
  const desfase = (dice: string) => t('proyectos.desfasada', 'Sus tarjetas dicen «{{estado}}»', { estado: estado(dice) })
  /** «Etapa 2: publicada. Real del 21/12 al 22/12. A tiempo.» */
  const frase = (e: EtapaDelProyecto) => {
    const dicho = estado(e.estado)
    // Solo la primera letra en minúscula: «esperando a Ivan», no «esperando a ivan».
    const partesDeLaFrase = [`${nombreDeEtapa(e)}: ${dicho.charAt(0).toLowerCase()}${dicho.slice(1)}`, estimado(e), real(e)]
    const a = atraso(e.atraso)
    if (a && e.atraso.tipo !== 'en_pausa') partesDeLaFrase.push(a)
    if (e.estado === 'frenada' && e.esperando_a) partesDeLaFrase.push(t('proyectos.espera', 'Espera: {{quien}}', { quien: e.esperando_a }))
    if (e.partes_para_ivan) partesDeLaFrase.push(partes(e.partes_para_ivan))
    if (e.desfasada) partesDeLaFrase.push(desfase(e.desfasada))
    return partesDeLaFrase.filter(Boolean).join('. ') + '.'
  }
  return { estado, atraso, estimado, real, frase, partes, desfase }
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

/** Las marcas chicas de una etapa: una parte que espera a Ivan y el desfase con sus tarjetas (ícono y título; el
 * texto entero va en la frase del botón). */
export function MarcasDeLaEtapa({ etapa }: { etapa: EtapaDelProyecto }) {
  const { partes, desfase } = useTextosDeEtapa()
  return (
    <>
      {etapa.partes_para_ivan > 0 && (
        <span className="inline-flex shrink-0 items-center gap-0.5 text-[11px] font-semibold tabular-nums text-violet-800 dark:text-violet-200"
          title={partes(etapa.partes_para_ivan)}>
          <UserCheck size={12} className="shrink-0" aria-hidden /><span aria-hidden>{etapa.partes_para_ivan}</span>
        </span>
      )}
      {etapa.desfasada && (
        <span className="inline-flex shrink-0 items-center text-amber-800 dark:text-amber-200" title={desfase(etapa.desfasada)}>
          <RefreshCw size={12} className="shrink-0" aria-hidden />
        </span>
      )}
    </>
  )
}

type Cartel = { texto: string; x: number; y: number; abajo: boolean }
/** El ancho máximo del cartelito (max-w-xs), para que no se salga de la ventana. */
const ANCHO_CARTEL = 320

/**
 * La línea de tiempo de un proyecto (un Gantt simple en HTML y CSS, sin librería): a la izquierda el nombre de cada
 * etapa con su ficha; a la derecha, lo estimado como una franja con borde punteado (o una marca, si solo tiene el fin)
 * y lo real como una barra fina encima, del color de su estado. Lo atrasado, rayado en rojo con «+N d». La raya de hoy
 * cruza todo. Cada fila es un botón que abre el detalle; las barras son para la vista (el botón dice lo mismo en
 * palabras). Al pasar el mouse o con el foco, un cartelito sobre la barra: va fijo a la ventana, así no lo corta el
 * área que se desplaza ni lo tapa el encabezado del diálogo (si no entra arriba, va abajo).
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
  const pistas = useRef<Record<number, HTMLSpanElement | null>>({})
  const [cartel, setCartel] = useState<Cartel | null>(null)

  /** El cartelito sobre la barra de la etapa (el centro de lo real, o de lo estimado, o el comienzo de la pista). */
  const mostrar = useCallback((etapaId: number, texto: string, centro: number) => {
    const pista = pistas.current[etapaId]
    if (!pista) return
    const r = pista.getBoundingClientRect()
    const mitad = Math.min(ANCHO_CARTEL, window.innerWidth - 16) / 2
    const x = Math.min(Math.max(r.left + (r.width * centro) / 100, mitad + 8), window.innerWidth - mitad - 8)
    // El encabezado del diálogo y su margen: si arriba no hay lugar, abajo.
    const abajo = r.top < 150
    setCartel({ texto, x, y: abajo ? r.bottom + 6 : r.top - 6, abajo })
  }, [])
  const ocultar = useCallback(() => setCartel(null), [])

  // Al desplazar o cambiar el tamaño, el cartelito se va (quedaría fuera de lugar).
  useEffect(() => {
    if (!cartel) return
    window.addEventListener('scroll', ocultar, true)
    window.addEventListener('resize', ocultar)
    return () => { window.removeEventListener('scroll', ocultar, true); window.removeEventListener('resize', ocultar) }
  }, [cartel, ocultar])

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
          const ancla = b.real ?? b.estimado
          const centro = ancla ? ancla.izquierda + ancla.ancho / 2 : 8
          return (
            <li key={e.id}>
              <button
                ref={x => { botones.current[clave] = x }}
                type="button"
                onClick={() => onAbrir(e.id)}
                onMouseEnter={() => mostrar(e.id, frase, centro)}
                onMouseLeave={ocultar}
                onFocus={ev => { if (ev.currentTarget.matches(':focus-visible')) mostrar(e.id, frase, centro) }}
                onBlur={ocultar}
                aria-label={frase}
                aria-haspopup="dialog"
                aria-expanded={abierta === e.id}
                className={`grid min-h-[48px] w-full grid-cols-[12rem_minmax(0,1fr)] items-center gap-3 rounded-lg px-1 py-1 text-left transition hover:bg-slate-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-brand-500 dark:hover:bg-slate-800/60 ${
                  abierta === e.id ? 'bg-brand-50 ring-1 ring-brand-300 dark:bg-brand-950/40 dark:ring-brand-700' : ''}`}
              >
                <span className="flex min-w-0 flex-col items-start gap-0.5">
                  <span className="w-full truncate text-sm font-medium text-slate-900 dark:text-slate-100">{nombreDeEtapa(e)}</span>
                  <span className="flex max-w-full items-center gap-1.5">
                    <FichaDeEstado estado={e.estado} />
                    <MarcasDeLaEtapa etapa={e} />
                  </span>
                </span>
                <span aria-hidden ref={x => { pistas.current[e.id] = x }} className="relative block h-9">
                  {ticks.map(m => (
                    <span key={m.dia} style={{ left: `${m.izquierda}%` }} className="absolute inset-y-0 w-px bg-slate-100 dark:bg-slate-800" />
                  ))}
                  {b.estimado && b.limite !== 'fin' && (
                    <span style={{ left: `${b.estimado.izquierda}%`, width: `${b.estimado.ancho}%` }}
                      className={`absolute top-1/2 h-5 -translate-y-1/2 rounded ${FRANJA_ESTIMADA}`} />
                  )}
                  {b.estimado && b.limite === 'fin' && (
                    <span style={{ left: `calc(${b.estimado.izquierda + b.estimado.ancho}% - 2px)` }}
                      className={`absolute top-1/2 h-6 w-0.5 -translate-y-1/2 rounded-full ${MARCA_DE_FIN}`} />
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
                  {/* Arrancó y no tiene fecha estimada: lo dice al final de su barra. */}
                  {!b.sinFechas && e.sin_estimar && b.real && (
                    <span style={b.real.izquierda + b.real.ancho > 80 ? { right: `${100 - b.real.izquierda}%` } : { left: `${b.real.izquierda + b.real.ancho}%` }}
                      className="absolute top-1/2 -translate-y-1/2 whitespace-nowrap px-1 text-[11px] italic text-slate-600 dark:text-slate-400">
                      {t('proyectos.sinEstimarCorto', 'sin estimar')}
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
                </span>
              </button>
            </li>
          )
        })}
      </ul>
      {cartel && createPortal(
        <span role="presentation" aria-hidden style={{ left: cartel.x, top: cartel.y, maxWidth: ANCHO_CARTEL }}
          className={`pointer-events-none fixed z-[70] w-max -translate-x-1/2 rounded-lg bg-slate-900 px-2.5 py-1.5 text-xs leading-snug text-white shadow-lg dark:bg-slate-100 dark:text-slate-900 ${
            cartel.abajo ? '' : '-translate-y-full'}`}>
          {cartel.texto}
        </span>,
        document.body,
      )}
    </div>
  )
}
