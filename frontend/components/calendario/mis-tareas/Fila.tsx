'use client'

import Link from 'next/link'
import { Check } from 'lucide-react'
import { faseActualTexto } from '@/components/calendario/entregas/LineaDeFases'
import { Miniatura } from '@/components/calendario/entregas/ImagenConMarcas'
import { Indicador, LINEA, TEXTO, TEXTO_SUAVE } from '@/components/calendario/entregas/ui'
import { nivelDeCategoria } from '@/lib/calendario/categorias'
import { fechaCorta } from '@/lib/calendario/fechas'
import { cuandoVence, type FilaDeMisTareas, type TareaDeMisTareas } from '@/lib/calendario/mis-tareas'
import { primeras } from '@/lib/calendario/piezas'
import { textoDeFecha } from '@/lib/calendario/tablero'
import { ETIQUETA_ESTADO_TAREA, type EstadoTarea } from '@/lib/calendario/tipos'

/**
 * Las columnas de la lista de Mis tareas, según el ancho (02/12/2026). Las
 * usan la fila, los títulos de columna y el esqueleto, así no se corren.
 *
 *  - celular: el control, la tarea (con todo abajo del título) y la fecha;
 *  - desde 768: lo mismo, con la fecha en su columna de 7rem;
 *  - desde 1280: «Qué sigue» y «La hace» en su columna (la acción, abajo del título);
 *  - desde 1536: también «Acción».
 *
 * Un escalón más arriba que en el boceto: el ancho es el de la ventana y el
 * menú de la izquierda se lleva 256 px. En una notebook de 1366 con las
 * cuatro columnas, al título le quedaban 100 px («TiendaCheck / s Emisión»).
 */
export const COLUMNAS_DE_MIS_TAREAS = 'grid-cols-[2.75rem_minmax(0,1fr)_auto] md:grid-cols-[2.75rem_minmax(0,1fr)_7rem] '
  + 'xl:grid-cols-[2.75rem_minmax(0,1fr)_18rem_9rem_7rem] 2xl:grid-cols-[2.75rem_minmax(0,1fr)_14rem_20rem_10rem_8rem]'

const ESTADOS: EstadoTarea[] = ['pendiente', 'en-proceso', 'hecha']

/** «MEGA EVENTO» → «Mega evento»: la categoría destacada como palabra, en
 *  gris (era una cocarda negra con una estrella, una de las señales «de IA»). */
function categoriaDestacada(banda: string | null): string | null {
  if (!banda || !['mega', 'general', 'especial'].includes(nivelDeCategoria(banda))) return null
  const limpia = banda.trim().replace(/\s+/g, ' ').toLowerCase()
  return limpia.charAt(0).toUpperCase() + limpia.slice(1)
}

/**
 * Una tarea en un renglón (02/12/2026, Ivan: «el diseño está super IA»): sin
 * sombra, sin borde de color, sin pastillas ni íconos de color. El color solo
 * donde informa: la fecha vencida en rojo, hoy y mañana en ámbar, lo que te
 * toca en azul y «Volvió con cambios» en rojo.
 *
 * En una pieza el título abre la tarjeta (Ivan, 19/11/2026: «vos lo que
 * tendrías que abrirme es la tarjeta») y cubre la fila entera; el tilde, la
 * acción y el estado quedan por encima para seguir tocándose. Una pieza no se
 * tilda: queda hecha sola al aprobarse la última fase.
 */
export function Fila({ fila, hoy, nombreDeTipo, onTildar, onEstado, onAbrir }: {
  fila: FilaDeMisTareas
  hoy: string
  /** El nombre del tipo de tarea («Banners»), del catálogo; null si no está. */
  nombreDeTipo: string | null
  onTildar: (t: TareaDeMisTareas) => void
  onEstado: (t: TareaDeMisTareas, estado: EstadoTarea) => void
  onAbrir: (tareaId: string) => void
}) {
  const pieza = fila.entrega != null
  const categoria = categoriaDestacada(fila.accion.banda)
  // Abajo del título, un renglón: en una pieza, el tipo y lo pedido
  // («Banners · Header, Slider fila (normal) +4»); en una común, la descripción.
  const { vistas, resto } = primeras(fila.opciones, 2)
  const loPedido = vistas.length ? `${vistas.join(', ')}${resto ? ` +${resto}` : ''}` : ''
  const bajada = (pieza ? [nombreDeTipo, loPedido].filter(Boolean).join(' · ') : fila.descripcion?.trim() ?? '') || ''
  const bajadaEntera = pieza ? [nombreDeTipo, fila.opciones.join(', ')].filter(Boolean).join(' · ') : fila.descripcion ?? ''
  const titulo = (
    <span className={`line-clamp-2 break-words text-sm font-semibold leading-5 ${fila.hecha ? 'text-slate-500 line-through decoration-slate-400 dark:text-slate-400' : TEXTO}`}>
      {fila.titulo}
    </span>
  )

  return (
    <li className={`relative grid min-h-[56px] items-start gap-x-3 border-b px-4 py-3 last:border-b-0 hover:bg-slate-50 dark:hover:bg-slate-800/50 ${LINEA} ${COLUMNAS_DE_MIS_TAREAS}`}>
      <Control fila={fila} onTildar={onTildar} />

      <div className="min-w-0">
        {pieza ? (
          // Toda la fila abre la tarjeta (el ::after cubre el renglón).
          <button
            type="button"
            onClick={() => onAbrir(fila.id)}
            title={fila.titulo}
            className="block w-full text-left outline-none after:absolute after:inset-0 after:content-[''] hover:underline hover:decoration-slate-400 hover:underline-offset-2 focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-brand-500"
          >
            {titulo}
          </button>
        ) : (
          <p title={fila.titulo}>{titulo}</p>
        )}
        {(bajada || categoria) && (
          <p className={`mt-0.5 truncate text-xs leading-4 ${TEXTO_SUAVE}`} title={[bajadaEntera, categoria].filter(Boolean).join(' · ')}>
            {bajada}
            {bajada && categoria && ' · '}
            {categoria}
          </p>
        )}
        {/* Lo que no entra en columnas: la acción abajo del título hasta 1280;
            qué sigue y quién la hace, hasta 1024. */}
        <div className="mt-1.5 space-y-1.5 2xl:hidden">
          <Accion fila={fila} />
          <div className="space-y-1 xl:hidden">
            <QueSigue fila={fila} onEstado={onEstado} />
            {/* Quién la hace, en su renglón: con «· Publicis» al lado del paso,
                el punto quedaba solo al principio cuando el paso no entraba. */}
            {fila.quienLaHace && (
              <p className={`text-xs leading-4 ${TEXTO_SUAVE}`}>
                {fila.quienLaHace === 'Vos' ? 'La hacés vos' : `La hace ${fila.quienLaHace}`}
                {fila.laLlevoYo && ' · la llevás vos'}
              </p>
            )}
          </div>
        </div>
      </div>

      <div className="hidden min-w-0 pt-px 2xl:block"><Accion fila={fila} /></div>
      <div className="hidden min-w-0 xl:block"><QueSigue fila={fila} onEstado={onEstado} /></div>
      <div className="hidden min-w-0 text-sm xl:block">
        <p className={`truncate leading-5 ${TEXTO}`} title={fila.quienLaHace ?? undefined}>{fila.quienLaHace ?? '—'}</p>
        {fila.laLlevoYo && <p className={`text-xs leading-4 ${TEXTO_SUAVE}`}>la llevás vos</p>}
      </div>
      <Vence fila={fila} hoy={hoy} />
    </li>
  )
}

/** El tilde (tarea común) o la miniatura (pieza), en un lugar de 44 px. */
function Control({ fila, onTildar }: { fila: FilaDeMisTareas; onTildar: (t: TareaDeMisTareas) => void }) {
  const tarea = fila.tarea
  if (fila.entrega || !tarea) {
    return (
      <span className="-mt-1.5 flex h-8 w-11 items-start" title="Queda hecha sola cuando se aprueba la última fase">
        {fila.miniatura && <Miniatura imagenId={fila.miniatura} etiqueta={`Lo último que mandaron de ${fila.titulo}`} className="h-8 w-8" perezosa />}
      </span>
    )
  }
  return (
    <button
      type="button"
      onClick={() => onTildar(tarea)}
      aria-label={fila.hecha ? `Desmarcar ${fila.titulo}` : `Marcar ${fila.titulo} como hecha`}
      aria-pressed={fila.hecha}
      title={fila.hecha ? 'Volver a pendiente' : 'Marcar como hecha'}
      className="group/tilde relative z-[1] -my-3 flex h-11 w-11 items-center justify-center rounded outline-none focus-visible:ring-2 focus-visible:ring-brand-500"
    >
      {/* 20 px con borde de 2 px: slate-500 pasa el 3:1 de los controles. */}
      <span className={`flex h-5 w-5 items-center justify-center rounded-sm border-2 transition-colors duration-150 ${
        fila.hecha
          ? 'border-green-700 bg-green-700 text-white dark:border-green-500 dark:bg-green-500 dark:text-slate-900'
          : 'border-slate-500 bg-white group-hover/tilde:border-slate-700 dark:border-slate-400 dark:bg-slate-900 dark:group-hover/tilde:border-slate-200'
      }`}>
        {fila.hecha && <Check className="h-3.5 w-3.5" strokeWidth={3} aria-hidden />}
      </span>
    </button>
  )
}

/** La acción: un puntito de su color y el nombre (entero en el title). Link
 *  al calendario, salvo que quede fuera de lo que ve o sea «Sin acción». */
function Accion({ fila }: { fila: FilaDeMisTareas }) {
  const a = fila.accion
  const puntito = (
    <span aria-hidden className="h-2 w-2 shrink-0 rounded-[1px] ring-1 ring-inset ring-black/10 dark:ring-white/20" style={{ backgroundColor: a.color ?? '#cbd5e1' }} />
  )
  if (a.sinAccion) {
    return (
      <span className={`flex min-w-0 items-center gap-2 text-sm leading-5 ${TEXTO_SUAVE}`} title="Una tarjeta sin acción del calendario">
        {puntito}<span className="truncate">Sin acción</span>
      </span>
    )
  }
  if (a.fueraDeAlcance) {
    // Se nombra, pero sin enlace a una ficha que no abriría.
    return (
      <span className={`flex min-w-0 items-center gap-2 text-sm leading-5 ${TEXTO_SUAVE}`} title={`${a.nombre} · Esta acción queda fuera de lo que ves del calendario`}>
        {puntito}<span className="truncate">{a.nombre}</span>
      </span>
    )
  }
  return (
    <Link
      href={`/calendario?accion=${encodeURIComponent(a.id)}`}
      title={`${a.nombre} · Abrir la acción en el calendario`}
      className="relative z-[1] flex w-fit min-w-0 max-w-full items-center gap-2 rounded-sm text-sm leading-5 text-slate-700 underline-offset-2 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-brand-500 dark:text-slate-300"
    >
      {puntito}<span className="truncate">{a.nombre}</span>
    </Link>
  )
}

/** Qué sigue: en una pieza, el paso (azul en «Te toca»); en una tarea común,
 *  el estado para cambiarlo, sin fondo de color. */
function QueSigue({ fila, onEstado }: { fila: FilaDeMisTareas; onEstado: (t: TareaDeMisTareas, estado: EstadoTarea) => void }) {
  if (!fila.entrega) {
    const tarea = fila.tarea
    if (!tarea) return null
    return (
      <select
        value={tarea.estado}
        onChange={e => onEstado(tarea, e.target.value as EstadoTarea)}
        aria-label={`Estado de ${fila.titulo}`}
        className="relative z-[1] -my-1 h-11 cursor-pointer rounded border border-slate-500 bg-white px-2 text-sm text-slate-900 outline-none focus-visible:ring-2 focus-visible:ring-brand-500 dark:border-slate-400 dark:bg-slate-900 dark:text-slate-100 md:h-9"
      >
        {ESTADOS.map(e => <option key={e} value={e}>{ETIQUETA_ESTADO_TAREA[e]}</option>)}
      </select>
    )
  }
  // La fase, solo si es de las armadas a mano (Boceto, Arte final).
  const fase = faseActualTexto(fila.entrega)
  const teToca = fila.grupo === 'teToca'
  return (
    <div className="min-w-0 text-sm leading-5">
      {fila.volvioConCambios && !fila.hecha && <p><Indicador tono="rojo">Volvió con cambios</Indicador></p>}
      <p className={teToca ? 'font-semibold text-brand-700 dark:text-brand-300' : TEXTO_SUAVE}>
        {fase && <>{fase} · </>}{fila.paso}
      </p>
    </div>
  )
}

/** La fecha: vencida en rojo, hoy y mañana en ámbar, lo demás en gris. En
 *  una pieza con la fecha atada a la acción, el porqué va en el title. */
function Vence({ fila, hoy }: { fila: FilaDeMisTareas; hoy: string }) {
  if (!fila.vence) return <p className={`whitespace-nowrap text-right text-sm leading-5 ${TEXTO_SUAVE}`}>Sin fecha</p>
  const cuando = fila.hecha ? null : cuandoVence(fila.vence, hoy)
  const texto = cuando === 'vencida' ? `Venció ${fechaCorta(fila.vence)}`
    : cuando === 'hoy' ? 'Vence hoy'
      : cuando === 'manana' ? 'Vence mañana'
        : fechaCorta(fila.vence)
  const tono = cuando === 'vencida' ? 'font-semibold text-red-700 dark:text-red-400'
    : cuando === 'hoy' || cuando === 'manana' ? 'font-semibold text-amber-700 dark:text-amber-400'
      : TEXTO_SUAVE
  const porQue = fila.ancla && fila.anclaDias != null
    ? textoDeFecha({ vence: fila.vence, ancla: fila.ancla, anclaDias: fila.anclaDias, columna: fila.hecha ? 'finalizado' : 'en-proceso', accion: fila.accion }, hoy)?.texto
    : undefined
  return (
    <p className={`whitespace-nowrap text-right text-sm tabular-nums leading-5 ${tono}`} title={porQue}>
      {texto}
    </p>
  )
}
