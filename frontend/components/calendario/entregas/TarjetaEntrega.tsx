'use client'

import { useEffect, useRef, useState } from 'react'
import { ArrowRightLeft, Building2, CalendarClock, FileImage, UserRound } from 'lucide-react'
import { proximoPaso, seNombranLasFases, type Columna, type Tarjeta } from '@/lib/calendario/entregas'
import {
  avisoDeColumnaAMano, defColumna, ladoDelMenu, modoAlTocar, queHaceMover, quienLaHaceTexto, rotuloDePieza, textoDeFecha,
} from '@/lib/calendario/tablero'
import { mundoDe } from '@/lib/mundos'
import { useVistaEntregas } from '@/store/entregas'
import { FasesCompactas } from './LineaDeFases'
import { Miniatura } from './ImagenConMarcas'
import { Indicador } from './ui'

/**
 * Una tarjeta del tablero (y de "Mis tareas" y el buscador): qué pieza es, de
 * qué acción (con el color de su mundo), para cuándo, quién la hace y —lo
 * importante— a quién le toca. Tocarla abre su detalle (brief, versiones,
 * marcas, entregar, revisar).
 *
 * En el tablero además se arrastra (ver app/(dashboard)/entregas/page.tsx) y
 * tiene "Mover a…", que hace lo mismo sin arrastrar: en el teléfono es lo más
 * cómodo, y con el teclado, lo único.
 *
 * Cómo se ve, desde el 26/11/2026 (Ivan: «la tarjeta está tosca»; «una imagen
 * un poco más dura»): esquinas de 4 px, borde de 1 px y sin sombra (al pasar
 * el mouse se oscurece el borde); los estados como una palabra con su
 * cuadradito (Indicador, en ui.tsx), sin pastillas de color; y a quién le
 * toca, en una línea con una raya a la izquierda (azul si te toca a vos), sin
 * caja de fondo.
 */
export function TarjetaEntrega({
  tarjeta, usuarioId, hoy, orden = 0, onMoverA, onPointerDown, arrastrandose = false, fantasma = false, mostrarQuien = true,
  conMundo = false,
}: {
  tarjeta: Tarjeta
  usuarioId: number | null
  hoy: string
  orden?: number
  /** Con esto, la tarjeta ofrece "Mover a…" (las columnas que el servidor dice que puede). */
  onMoverA?: (a: Columna) => void
  /** Para arrastrarla (el tablero). */
  onPointerDown?: (e: React.PointerEvent<HTMLDivElement>) => void
  /** Es la que se está arrastrando: queda su lugar marcado. */
  arrastrandose?: boolean
  /** La copia que sigue al puntero mientras se arrastra. */
  fantasma?: boolean
  /** Quién la hace. La agencia no necesita leer su propio nombre en cada tarjeta. */
  mostrarQuien?: boolean
  /** De qué mundo es, escrito: el tablero de la agencia junta todos (25/11/2026). */
  conMundo?: boolean
}) {
  const abrir = useVistaEntregas(s => s.abrir)
  const r = tarjeta.entrega
  const nombreDe = (id: number | null) => (id != null && id === r.aprobadorDeTurno ? tarjeta.turno : tarjeta.responsable) ?? 'alguien'
  // `false` y no `puedo.decidir`: quien tiene calendario.tareas puede decidir
  // CUALQUIERA como respaldo, y con eso todas las tarjetas le decían "Te toca:
  // revisar". A quien le toca de verdad lo reconoce proximoPaso por el turno.
  const paso = proximoPaso(r, tarjeta.asignadoA, usuarioId, nombreDe, false, {
    entregoYo: tarjeta.puedo?.entregar, hace: tarjeta.hace,
  })
  const meToca = paso.aQuien === 'vos'
  const fecha = textoDeFecha(tarjeta, hoy)
  const mundo = mundoDe(tarjeta.accion.mundo)
  const quien = mostrarQuien ? quienLaHaceTexto(tarjeta.hace) : null
  const destinos = tarjeta.puedo?.mover ?? []
  const terminada = tarjeta.columna === 'finalizado' || tarjeta.columna === 'archivado'
  // Las barritas de las fases, solo con fases armadas a mano (Boceto, Arte
  // final): las que arma la plataforma («Entrega 2») no se muestran.
  const conFases = seNombranLasFases(r.fases)
  // Movida a mano a una columna que no es la de su momento (H-093): por qué
  // la columna dice una cosa y el turno otra.
  const aMano = avisoDeColumnaAMano(tarjeta.columna, r.momento)

  return (
    <li
      style={fantasma ? undefined : { animationDelay: `${Math.min(orden, 8) * 25}ms` }}
      className={fantasma ? '' : 'animate-rise'}
    >
      <div
        onPointerDown={onPointerDown}
        data-tarjeta={tarjeta.tareaId}
        className={`group relative rounded border bg-white transition-[border-color,opacity] dark:bg-slate-900 ${
          arrastrandose ? 'opacity-40 ring-2 ring-dashed ring-slate-400 dark:ring-slate-500' : ''
        } ${fantasma ? 'rotate-[1.5deg] shadow-pop ring-2 ring-brand-500' : ''} ${
          meToca && !terminada
            ? 'border-brand-500 dark:border-brand-400'
            : 'border-slate-300 hover:border-slate-500 dark:border-slate-700 dark:hover:border-slate-500'
        } ${onPointerDown ? 'cursor-grab touch-pan-y select-none [-webkit-touch-callout:none] active:cursor-grabbing' : ''}`}
      >
        {/* El color del mundo, como un lomo a la izquierda. */}
        <span aria-hidden className="absolute inset-y-2 left-0 w-1" style={{ backgroundColor: mundo?.color ?? '#94a3b8' }} />
        {/* Tocar la tarjeta abre la tarjeta, mirando: lo que se pidió, en qué
            está, lo que mandaron y los comentarios. Mandar a aprobar y revisar
            salen del botón de la ficha (Ivan, 19/11/2026; ver modoAlTocar). */}
        <button
          type="button"
          onClick={() => abrir(tarjeta.tareaId, modoAlTocar(paso.accion, r))}
          className="flex w-full flex-col gap-2 rounded py-3 pl-4 pr-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
        >
          <span className="flex min-w-0 items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">
            <span className="h-2.5 w-2.5 shrink-0 rounded-[1px] ring-1 ring-inset ring-black/10 dark:ring-white/40" style={{ backgroundColor: tarjeta.accion.color ?? mundo?.color ?? '#cbd5e1' }} />
            <span className="truncate" title={mundo ? `${tarjeta.accion.nombre} · ${mundo.nombre}` : tarjeta.accion.nombre}>{tarjeta.accion.nombre}</span>
          </span>

          <span className="flex items-start gap-2.5">
            <span className="min-w-0 flex-1 text-[15px] font-semibold leading-snug text-slate-900 line-clamp-3 dark:text-slate-50">
              {tarjeta.titulo}
            </span>
            {tarjeta.miniatura ? (
              <Miniatura imagenId={tarjeta.miniatura} etiqueta={`Lo último que mandaron de ${tarjeta.titulo}`} className="h-12 w-12" perezosa />
            ) : !tarjeta.tipo ? (
              // El tipo con un rótulo corto y entero ("EMM", "Banner") en 12 px
              // oscuro: en 8 px gris y recortado ("EMAIL M") no se leía.
              <span className="flex h-12 w-12 shrink-0 flex-col items-center justify-center gap-0.5 rounded-sm border border-slate-300 text-slate-700 dark:border-slate-700 dark:text-slate-200" aria-hidden>
                <FileImage className="h-4 w-4" />
                <span className="text-xs font-semibold leading-none">{rotuloDePieza(r.tipoPieza)}</span>
              </span>
            ) : null}
          </span>

          {(tarjeta.opciones?.length ?? 0) > 0 && (
            <span className="line-clamp-2 text-xs text-slate-600 dark:text-slate-300" title={tarjeta.opciones!.join(' · ')}>{tarjeta.opciones!.join(' · ')}</span>
          )}

          {fecha && (
            // Vence hoy o mañana: en ámbar, como en Mis tareas (H-132).
            <span className={`flex items-start gap-1.5 text-xs ${
              fecha.vencida ? 'font-medium text-red-700 dark:text-red-400'
                : fecha.cuando === 'hoy' || fecha.cuando === 'manana' ? 'font-semibold text-amber-700 dark:text-amber-400'
                  : 'font-medium text-slate-600 dark:text-slate-300'
            }`}>
              <CalendarClock className="mt-px h-3.5 w-3.5 shrink-0" aria-hidden />
              <span>{fecha.vencida ? `Venció · ${fecha.texto}` : fecha.texto}</span>
            </span>
          )}

          {/* Sin «Versión N» (26/11/2026, Ivan: "eliminar «entrega 1, entrega 2,
              entrega 3…»"): lo que importa es en qué está y a quién le toca. */}
          {(tarjeta.cancelada || tarjeta.volvioConCambios || conFases) && (
            <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
              {tarjeta.cancelada && <Indicador hueco>Cancelada</Indicador>}
              {/* Rojo: son cambios pedidos, como las marcas. */}
              {tarjeta.volvioConCambios && <Indicador tono="rojo">Volvió con cambios</Indicador>}
              {conFases && <FasesCompactas resumen={r} />}
            </span>
          )}

          {!terminada && (
            // A quién le toca: una línea con su raya, azul si es a vos (era una cajita de color).
            <span className={`border-l-2 pl-2 text-xs font-semibold leading-snug ${
              meToca ? 'border-brand-600 text-brand-700 dark:border-brand-400 dark:text-brand-300' : 'border-slate-300 text-slate-700 dark:border-slate-600 dark:text-slate-200'
            }`}>
              {paso.texto}
            </span>
          )}
          {aMano && <span className="text-xs leading-snug text-slate-600 dark:text-slate-300">{aMano}</span>}
        </button>

        {(quien || (conMundo && mundo) || (onMoverA && destinos.length > 0)) && (
          <div className="flex items-center gap-2 border-t border-slate-300 py-1.5 pl-4 pr-1.5 dark:border-slate-700">
            {quien ? (
              <span className="flex min-w-0 flex-1 items-center gap-1 text-xs text-slate-600 dark:text-slate-300">
                {tarjeta.hace?.tipo === 'tienda' ? <UserRound className="h-3.5 w-3.5 shrink-0" /> : <Building2 className="h-3.5 w-3.5 shrink-0" />}
                {/* En dos renglones si no entra (H-022): «Agencia de prue…» cortado era justo el dato a confirmar. */}
                <span className="line-clamp-2 break-words leading-snug" title={quien}>{quien}</span>
              </span>
            ) : conMundo && mundo ? (
              // De qué mundo es: el tablero de la agencia junta todos (25/11/2026).
              <span className="flex min-w-0 flex-1 items-center gap-1.5 text-xs font-medium text-slate-600 dark:text-slate-300">
                <span aria-hidden className="h-2 w-2 shrink-0 rounded-[1px]" style={{ backgroundColor: mundo.color }} />
                <span className="truncate">{mundo.nombre}</span>
              </span>
            ) : null}
            {onMoverA && destinos.length > 0 && !fantasma && (
              <MoverA tarjeta={tarjeta} destinos={destinos} onMoverA={onMoverA} />
            )}
          </div>
        )}
      </div>
    </li>
  )
}

/** Hasta dónde se ve lo que se sale de una tarjeta, de costado: el primer
 *  contenedor de arriba que corta lo que se sale (el tablero se desliza de
 *  costado y corta), dentro de la ventana. */
function limiteVisible(el: HTMLElement): { left: number; right: number } {
  for (let p = el.parentElement; p; p = p.parentElement) {
    const overflow = getComputedStyle(p).overflowX
    if (overflow !== 'visible') {
      const r = p.getBoundingClientRect()
      return { left: Math.max(0, r.left), right: Math.min(window.innerWidth, r.right) }
    }
  }
  return { left: 0, right: window.innerWidth }
}

/** "Mover a…": las columnas a las que la puede llevar quien mira, con lo que
 *  hace cada una ("Pedir cambios", "Aprobar"). Es lo mismo que arrastrar. */
function MoverA({ tarjeta, destinos, onMoverA }: { tarjeta: Tarjeta; destinos: Columna[]; onMoverA: (a: Columna) => void }) {
  const [abierto, setAbierto] = useState(false)
  // De qué lado del botón se abre (H-092): en la primera columna, hacia la
  // derecha, así el tablero no lo corta.
  const [lado, setLado] = useState<'derecha' | 'izquierda'>('derecha')
  const caja = useRef<HTMLDivElement>(null)
  const boton = useRef<HTMLButtonElement>(null)
  function abrirOCerrar() {
    if (!abierto && boton.current) {
      // El menú mide w-56 (14rem); lo que lo corta es lo primero de arriba
      // que no deja ver lo que se sale (el tablero, que se desliza de costado).
      const ancho = 14 * (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16)
      setLado(ladoDelMenu(boton.current.getBoundingClientRect(), ancho, limiteVisible(boton.current)))
    }
    setAbierto(v => !v)
  }
  useEffect(() => {
    if (!abierto) return
    const fuera = (e: PointerEvent) => { if (!caja.current?.contains(e.target as Node)) setAbierto(false) }
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); setAbierto(false) } }
    document.addEventListener('pointerdown', fuera)
    window.addEventListener('keydown', tecla, true)
    return () => { document.removeEventListener('pointerdown', fuera); window.removeEventListener('keydown', tecla, true) }
  }, [abierto])
  return (
    <div ref={caja} className="relative ml-auto" onPointerDown={e => e.stopPropagation()}>
      <button
        ref={boton}
        type="button"
        onClick={abrirOCerrar}
        aria-expanded={abierto}
        aria-haspopup="menu"
        aria-label={`Mover a… (${tarjeta.titulo})`}
        title="Mover a otra columna"
        // En el teléfono es la forma cómoda de mover: 44 px para el dedo.
        className="flex min-h-[44px] items-center gap-1 rounded px-2 text-xs font-semibold text-slate-700 transition-colors hover:bg-slate-100 dark:text-slate-200 dark:hover:bg-slate-800 md:min-h-[36px]"
      >
        <ArrowRightLeft className="h-3.5 w-3.5" aria-hidden />
        {/* En la notebook las columnas son angostas y se arrastra: el ícono
            alcanza (y deja leer quién la hace). En el teléfono, con texto. */}
        <span className="md:sr-only 2xl:not-sr-only">Mover</span>
      </button>
      {abierto && (
        <div role="menu" aria-label={`Mover ${tarjeta.titulo}`}
          className={`absolute bottom-full ${lado === 'derecha' ? 'right-0' : 'left-0'} z-20 mb-1 w-56 animate-scale-in overflow-hidden rounded border border-slate-300 bg-white py-1 shadow-pop dark:border-slate-700 dark:bg-slate-900`}>
          {destinos.map(a => (
            <button
              key={a}
              type="button"
              role="menuitem"
              onClick={() => { setAbierto(false); onMoverA(a) }}
              className="flex min-h-[44px] w-full items-center gap-2.5 px-3 text-left text-sm text-slate-800 transition hover:bg-slate-100 dark:text-slate-100 dark:hover:bg-slate-800"
            >
              <span className={`h-2.5 w-2.5 shrink-0 rounded-[1px] ${defColumna(a).punto}`} aria-hidden />
              <span className="min-w-0">
                <span className="block font-semibold">{defColumna(a).titulo}</span>
                <span className="block text-xs text-slate-500 dark:text-slate-400">{queHaceMover(tarjeta.columna, a, tarjeta.puedo)}</span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
