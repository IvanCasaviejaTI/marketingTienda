'use client'

import { useEffect, useRef, useState } from 'react'
import { ArrowRightLeft, CalendarClock, Inbox, Package, UserRound } from 'lucide-react'
import {
  COLUMNAS_PACKAGING, aQuienLeToca, columnaPackaging, fechaCortaPackaging, marcaYTrabajo, textoDeOctogonos,
  textoEntregasPendientes, type PackagingEstado, type SolicitudPackaging,
} from '@/lib/packaging'

/**
 * Un pedido en el tablero de Packaging. Es la tarjeta del tablero de las
 * agencias (TarjetaEntrega) con lo que tiene un pedido (Ivan, 06/12/2026:
 * «guiate con las tarjetas que ya tenemos creadas con el Trello de las
 * agencias (…) normalmente no tendrán la misma info, pero el comportamiento
 * es casi idéntico»): esquinas de 4 px, borde de 1 px y un lomo del color de
 * la etapa; arriba qué trabajo es, el producto en grande y a la derecha el
 * manual; cuándo entró; a quién le toca, en una línea con una raya (azul si
 * te toca a vos); y abajo quién lo tiene y «Mover a…». Tocarla abre la
 * ficha; se arrastra de una etapa a otra.
 *
 * 29/12/2026: arriba va la marca con el trabajo («TI · Ajustar legales») y,
 * a quien coordina, cuántas entregas de las áreas esperan su aprobación.
 */
export function TarjetaPedido({
  solicitud, usuarioId, orden = 0, arrastrandose = false, puedeMover, ocupado = false,
  onAbrir, onMover, onDragStart, onDragEnd,
}: {
  solicitud: SolicitudPackaging
  usuarioId: number | null
  orden?: number
  arrastrandose?: boolean
  puedeMover: boolean
  ocupado?: boolean
  onAbrir: () => void
  onMover: (estado: PackagingEstado) => void
  onDragStart: (e: React.DragEvent<HTMLDivElement>) => void
  onDragEnd: () => void
}) {
  const etapa = columnaPackaging(solicitud.estado)
  const turno = aQuienLeToca(solicitud, usuarioId)
  const octogonos = textoDeOctogonos(solicitud)
  const entro = fechaCortaPackaging(solicitud.created_at)
  const paraAprobar = textoEntregasPendientes(solicitud.entregas_pendientes)
  return (
    <li style={{ animationDelay: `${Math.min(orden, 8) * 25}ms` }} className="animate-rise">
      <div
        draggable={puedeMover}
        onDragStart={onDragStart}
        onDragEnd={onDragEnd}
        data-pedido={solicitud.id}
        className={`group relative rounded border bg-white transition-[border-color,opacity] dark:bg-slate-900 ${
          arrastrandose ? 'opacity-40 ring-2 ring-dashed ring-slate-400 dark:ring-slate-500' : ''
        } ${
          turno?.aMi ? 'border-brand-500 dark:border-brand-400' : 'border-slate-300 hover:border-slate-500 dark:border-slate-700 dark:hover:border-slate-500'
        } ${puedeMover ? 'cursor-grab active:cursor-grabbing' : ''}`}
      >
        {/* El color de la etapa, como un lomo a la izquierda. */}
        <span aria-hidden className={`absolute inset-y-2 left-0 w-1 ${etapa.color}`} />
        <button
          type="button"
          draggable={false}
          onClick={onAbrir}
          aria-label={`Abrir el pedido de ${solicitud.producto}`}
          className="flex w-full flex-col gap-2 rounded py-3 pl-4 pr-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        >
          <span className="flex min-w-0 items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">
            <span className={`h-2.5 w-2.5 shrink-0 rounded-[1px] ${etapa.color}`} aria-hidden />
            <span className="truncate">{marcaYTrabajo(solicitud)}</span>
          </span>

          <span className="flex items-start gap-2.5">
            <span className="min-w-0 flex-1 break-words text-[15px] font-semibold leading-snug text-slate-900 line-clamp-3 dark:text-slate-50">
              {solicitud.producto}
            </span>
            {/* Donde la de las agencias lleva la pieza, el manual. */}
            <span className="flex h-12 min-w-12 shrink-0 flex-col items-center justify-center gap-0.5 rounded-sm border border-slate-300 px-1.5 text-slate-700 dark:border-slate-700 dark:text-slate-200" aria-hidden>
              <Package className="h-4 w-4" />
              <span className="text-[11px] font-semibold leading-none">{solicitud.manual === 'premium' ? 'Premium' : 'Básico'}</span>
            </span>
          </span>

          {(entro || octogonos) && (
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs font-medium text-slate-600 dark:text-slate-300">
              {entro && (
                <span className="flex items-center gap-1.5">
                  <CalendarClock className="h-3.5 w-3.5 shrink-0" aria-hidden />
                  Entró el {entro}
                </span>
              )}
              {octogonos && (
                <span className="flex items-center gap-1.5 text-slate-700 dark:text-slate-200">
                  <span aria-hidden className="h-2 w-2 shrink-0 rounded-[1px] bg-slate-900 dark:bg-slate-100" />
                  {octogonos}
                </span>
              )}
            </span>
          )}

          {paraAprobar && (
            <span className="flex items-center gap-1.5 border-l-2 border-amber-500 pl-2 text-xs font-semibold leading-snug text-amber-800 dark:border-amber-400 dark:text-amber-300">
              <Inbox className="h-3.5 w-3.5 shrink-0" aria-hidden />
              {paraAprobar}
            </span>
          )}

          {turno && (
            <span className={`border-l-2 pl-2 text-xs font-semibold leading-snug ${
              turno.aMi ? 'border-brand-600 text-brand-700 dark:border-brand-400 dark:text-brand-300' : 'border-slate-300 text-slate-700 dark:border-slate-600 dark:text-slate-200'
            }`}>
              {turno.texto}
            </span>
          )}
        </button>

        <div className="flex items-center gap-2 border-t border-slate-300 py-1.5 pl-4 pr-1.5 dark:border-slate-700">
          <span className="flex min-w-0 flex-1 items-center gap-1 text-xs text-slate-600 dark:text-slate-300">
            <UserRound className="h-3.5 w-3.5 shrink-0" aria-hidden />
            <span className="truncate">{solicitud.asignado_a ?? 'Sin asignar'}</span>
          </span>
          {puedeMover && (
            <MoverPedidoA solicitud={solicitud} deshabilitado={ocupado} onMover={onMover} />
          )}
        </div>
      </div>
    </li>
  )
}

/** «Mover a…»: las otras etapas, con quién las trabaja. Es lo mismo que arrastrar. */
function MoverPedidoA({ solicitud, deshabilitado, onMover }: {
  solicitud: SolicitudPackaging
  deshabilitado: boolean
  onMover: (estado: PackagingEstado) => void
}) {
  const [abierto, setAbierto] = useState(false)
  const caja = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!abierto) return
    const fuera = (e: PointerEvent) => { if (!caja.current?.contains(e.target as Node)) setAbierto(false) }
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setAbierto(false) } }
    document.addEventListener('pointerdown', fuera)
    window.addEventListener('keydown', tecla, true)
    return () => { document.removeEventListener('pointerdown', fuera); window.removeEventListener('keydown', tecla, true) }
  }, [abierto])
  return (
    <div ref={caja} className="relative ml-auto" draggable={false} onDragStart={e => { e.preventDefault(); e.stopPropagation() }}>
      <button
        type="button"
        disabled={deshabilitado}
        onClick={() => setAbierto(v => !v)}
        aria-expanded={abierto}
        aria-haspopup="menu"
        aria-label={`Mover a… (${solicitud.producto})`}
        title="Mover a otra etapa"
        className="flex min-h-[44px] items-center gap-1 rounded px-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-100 disabled:opacity-50 dark:text-slate-200 dark:hover:bg-slate-800 md:min-h-[36px]"
      >
        <ArrowRightLeft className="h-3.5 w-3.5" aria-hidden />
        <span className="md:sr-only 2xl:not-sr-only">Mover</span>
      </button>
      {abierto && (
        <div role="menu" aria-label={`Mover ${solicitud.producto}`}
          className="absolute bottom-full right-0 z-20 mb-1 w-56 animate-scale-in overflow-hidden rounded border border-slate-300 bg-white py-1 shadow-pop dark:border-slate-700 dark:bg-slate-900">
          {COLUMNAS_PACKAGING.filter(c => c.estado !== solicitud.estado).map(c => (
            <button
              key={c.estado}
              type="button"
              role="menuitem"
              onClick={() => { setAbierto(false); onMover(c.estado) }}
              className="flex min-h-[44px] w-full items-center gap-2.5 px-3 text-left text-sm text-slate-800 transition hover:bg-slate-100 dark:text-slate-100 dark:hover:bg-slate-800"
            >
              <span className={`h-2.5 w-2.5 shrink-0 rounded-[1px] ${c.color}`} aria-hidden />
              <span className="min-w-0">
                <span className="block font-semibold">{c.titulo}</span>
                <span className="block text-xs text-slate-500 dark:text-slate-400">{c.grupo}</span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
