'use client'

import { useEffect, useRef, useState, type MouseEvent as EventoDeMouse } from 'react'
import { ArrowRightLeft, CalendarClock, Ellipsis, Inbox, Package, UserRound } from 'lucide-react'
import {
  aQuienLeToca, columnaPackaging, fechaCortaPackaging, marcaYTrabajo, textoDeOctogonos,
  textoEntregasPendientes, type PackagingEstado, type SolicitudPackaging, type UsuarioAsignablePackaging,
} from '@/lib/packaging'
import { punto, type Rect } from '@/lib/menuFlotante'
import { MenuDelPedido, type MenuAbierto } from '@/components/packaging/MenuDelPedido'

/** Cuánto hay que mantener apretada la tarjeta en el celular para que salga el menú. */
const MANTENER_MS = 500
/** Si el dedo se corre más que esto, está deslizando la pantalla: no es mantener apretado. */
const TOLERANCIA_PX = 10

let vueltas = 0

function rectDe(el: Element): Rect {
  const r = el.getBoundingClientRect()
  return { x: r.left, y: r.top, ancho: r.width, alto: r.height }
}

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
 *
 * 29/12/2026 (Ivan): con clic derecho, manteniéndola apretada en el celular o
 * con «⋯» sale el menú del pedido (MenuDelPedido): abrir, mover, asignar,
 * copiar el link y borrar. «Mover» abre el mismo menú en sus columnas, y ya no
 * se corta contra el borde del tablero.
 */
export function TarjetaPedido({
  solicitud, usuarioId, orden = 0, arrastrandose = false, puedeGestionar, usuarios, ocupado = false,
  onAbrir, onMover, onAsignar, onBorrar, onDragStart, onDragEnd,
}: {
  solicitud: SolicitudPackaging
  usuarioId: number | null
  orden?: number
  arrastrandose?: boolean
  /** Quien coordina (packaging.tablero.manage): arrastra, mueve, asigna y borra. */
  puedeGestionar: boolean
  /** A quién se puede asignar (se carga solo para quien coordina). */
  usuarios: UsuarioAsignablePackaging[]
  ocupado?: boolean
  onAbrir: () => void
  onMover: (estado: PackagingEstado) => void
  onAsignar: (id: number | null) => void
  onBorrar: () => void
  onDragStart: (e: React.DragEvent<HTMLDivElement>) => void
  onDragEnd: () => void
}) {
  const etapa = columnaPackaging(solicitud.estado)
  const turno = aQuienLeToca(solicitud, usuarioId)
  const octogonos = textoDeOctogonos(solicitud)
  const entro = fechaCortaPackaging(solicitud.created_at)
  const paraAprobar = textoEntregasPendientes(solicitud.entregas_pendientes)

  const [menu, setMenu] = useState<(MenuAbierto & { vuelta: number; origen: 'tarjeta' | 'mover' | 'mas' }) | null>(null)
  const botonAbrir = useRef<HTMLButtonElement>(null)
  // Mantener apretado en el celular (Safari no manda el clic derecho): dónde se apoyó el dedo y el reloj.
  const apretado = useRef<{ reloj: number; x: number; y: number } | null>(null)
  // Si el menú salió por mantener apretado, el toque que termina no abre la ficha.
  const tragarToque = useRef(false)

  function abrirMenu(m: Omit<MenuAbierto, 'devolverFocoA'> & { origen: 'tarjeta' | 'mover' | 'mas'; devolverFocoA?: HTMLElement | null }) {
    vueltas += 1
    setMenu({ ...m, devolverFocoA: m.devolverFocoA ?? botonAbrir.current, vuelta: vueltas })
  }
  function cerrarMenu(devolverFoco: boolean) {
    const destino = menu?.devolverFocoA
    setMenu(null)
    if (devolverFoco && destino?.isConnected) destino.focus({ preventScroll: true })
  }
  function soltarDedo() {
    if (apretado.current) window.clearTimeout(apretado.current.reloj)
    apretado.current = null
  }
  useEffect(() => soltarDedo, [])

  function clicDerecho(e: EventoDeMouse<HTMLDivElement>) {
    e.preventDefault()
    soltarDedo()
    // En Android, mantener apretado también manda el clic derecho: si el menú ya salió, no se abre otra vez.
    if (tragarToque.current && menu) return
    // Con la tecla de menú (o Mayús+F10) no hay dónde se hizo clic: sale debajo del pedido.
    const conTeclado = e.clientX === 0 && e.clientY === 0
    const ancla = conTeclado && botonAbrir.current ? rectDe(botonAbrir.current) : punto(e.clientX, e.clientY)
    abrirMenu({ ancla, alinear: 'inicio', panel: 'principal', boton: null, conTeclado, origen: 'tarjeta' })
  }

  /** «Mover» y «⋯»: abren el menú pegado al botón; con el menú abierto desde ese botón, lo cierran. */
  function desdeBoton(e: EventoDeMouse<HTMLButtonElement>, origen: 'mover' | 'mas') {
    if (menu?.origen === origen) { cerrarMenu(false); return }
    const boton = e.currentTarget
    abrirMenu({
      ancla: rectDe(boton), alinear: 'fin', panel: origen === 'mover' ? 'mover' : 'principal', boton,
      devolverFocoA: boton, conTeclado: e.detail === 0, origen,
    })
  }

  return (
    <li style={{ animationDelay: `${Math.min(orden, 8) * 25}ms` }} className="animate-rise">
      <div
        draggable={puedeGestionar}
        onDragStart={e => { soltarDedo(); onDragStart(e) }}
        onDragEnd={onDragEnd}
        onContextMenu={clicDerecho}
        onTouchStart={e => {
          tragarToque.current = false
          soltarDedo()
          if (e.touches.length !== 1) return
          const { clientX: x, clientY: y } = e.touches[0]
          const reloj = window.setTimeout(() => {
            apretado.current = null
            tragarToque.current = true
            abrirMenu({ ancla: punto(x, y), alinear: 'inicio', panel: 'principal', boton: null, conTeclado: false, origen: 'tarjeta' })
          }, MANTENER_MS)
          apretado.current = { reloj, x, y }
        }}
        onTouchMove={e => {
          const a = apretado.current
          const t = e.touches[0]
          if (a && t && Math.hypot(t.clientX - a.x, t.clientY - a.y) > TOLERANCIA_PX) soltarDedo()
        }}
        onTouchEnd={() => {
          soltarDedo()
          // El toque que termina el «mantener apretado» ya pasó: el próximo clic vale.
          if (tragarToque.current) window.setTimeout(() => { tragarToque.current = false }, 400)
        }}
        onTouchCancel={soltarDedo}
        onClickCapture={e => {
          if (!tragarToque.current) return
          tragarToque.current = false
          e.preventDefault()
          e.stopPropagation()
        }}
        data-pedido={solicitud.id}
        className={`group relative rounded border bg-white transition-[border-color,opacity] [-webkit-touch-callout:none] dark:bg-slate-900 [@media(pointer:coarse)]:select-none ${
          arrastrandose ? 'opacity-40 ring-2 ring-dashed ring-slate-400 dark:ring-slate-500' : ''
        } ${
          turno?.aMi ? 'border-brand-500 dark:border-brand-400' : 'border-slate-300 hover:border-slate-500 dark:border-slate-700 dark:hover:border-slate-500'
        } ${puedeGestionar ? 'cursor-grab active:cursor-grabbing' : ''} ${menu ? '!border-slate-500 dark:!border-slate-400' : ''}`}
      >
        {/* El color de la etapa, como un lomo a la izquierda. */}
        <span aria-hidden className={`absolute inset-y-2 left-0 w-1 ${etapa.color}`} />
        <button
          ref={botonAbrir}
          type="button"
          draggable={false}
          onClick={() => { setMenu(null); onAbrir() }}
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
          <div className="ml-auto flex items-center" draggable={false} onDragStart={e => { e.preventDefault(); e.stopPropagation() }}>
            {puedeGestionar && (
              <button
                type="button"
                disabled={ocupado}
                onClick={e => desdeBoton(e, 'mover')}
                aria-expanded={menu?.origen === 'mover'}
                aria-haspopup="menu"
                aria-label={`Mover a… (${solicitud.producto})`}
                title="Mover a otra columna"
                className={`${BOTON_DEL_PIE} gap-1 px-2 text-xs font-semibold`}
              >
                <ArrowRightLeft className="h-3.5 w-3.5" aria-hidden />
                <span className="md:sr-only 2xl:not-sr-only">Mover</span>
              </button>
            )}
            <button
              type="button"
              onClick={e => desdeBoton(e, 'mas')}
              aria-expanded={menu?.origen === 'mas'}
              aria-haspopup="menu"
              aria-label={`Más opciones (${solicitud.producto})`}
              title="Más opciones (o clic derecho en el pedido)"
              className={`${BOTON_DEL_PIE} w-11 justify-center md:w-9`}
            >
              <Ellipsis className="h-4 w-4" aria-hidden />
            </button>
          </div>
        </div>
      </div>
      {menu && (
        <MenuDelPedido
          key={menu.vuelta}
          solicitud={solicitud}
          abierto={menu}
          puedeGestionar={puedeGestionar}
          usuarios={usuarios}
          ocupado={ocupado}
          onCerrar={cerrarMenu}
          onAbrir={onAbrir}
          onMover={onMover}
          onAsignar={onAsignar}
          onBorrar={onBorrar}
        />
      )}
    </li>
  )
}

const BOTON_DEL_PIE =
  'flex min-h-[44px] items-center rounded text-slate-700 transition-colors hover:bg-slate-100 disabled:opacity-50 ' +
  'aria-expanded:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800 dark:aria-expanded:bg-slate-800 md:min-h-[36px]'
