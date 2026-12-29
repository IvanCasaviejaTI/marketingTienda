'use client'

import Link from 'next/link'
import { Check } from 'lucide-react'
import { faseActualTexto } from '@/components/calendario/entregas/LineaDeFases'
import { Miniatura } from '@/components/calendario/entregas/ImagenConMarcas'
import { Indicador, LINEA, TEXTO, TEXTO_SUAVE } from '@/components/calendario/entregas/ui'
import { nivelDeCategoria } from '@/lib/calendario/categorias'
import { fechaCorta } from '@/lib/calendario/fechas'
import { cuandoVence, porQueDeLaFecha, type FilaDeMisTareas, type TareaDeMisTareas } from '@/lib/calendario/mis-tareas'
import { primeras } from '@/lib/calendario/piezas'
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
 * tendrías que abrirme es la tarjeta») y cubre la fila entera. En una tarea
 * común abre su acción en el calendario, donde está la tarea (H-056: tocar
 * el título no hacía nada y solo abría el chip de la acción). El tilde, la
 * acción y el estado quedan por encima para seguir tocándose, y también (desde
 * 768) la bajada y «La hace», para que se lea su title cuando no entran. Lo
 * que no puede quedar en un title (en el celular no se lee) va escrito: el
 * porqué de la fecha, abajo de la fecha. Una pieza no se tilda: queda hecha
 * sola al aprobarse la última fase.
 *
 * «La hace» solo cuando no sos vos (03/12/2026): en Mis tareas lo normal es
 * que la hagas vos, y «Vos» en cada fila era relleno.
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
  // Quién la hace, si no es quien mira (una agencia, otra persona).
  const laHaceOtro = fila.quienLaHace && fila.quienLaHace !== 'Vos' ? fila.quienLaHace : null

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
            aria-label={`${fila.titulo}: abrir la tarjeta`}
            className="block w-full text-left outline-none after:absolute after:inset-0 after:content-[''] hover:underline hover:decoration-slate-400 hover:underline-offset-2 focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-brand-500"
          >
            {titulo}
          </button>
        ) : seAbreLaAccion(fila) ? (
          <Link
            href={`/calendario?accion=${encodeURIComponent(fila.accion.id)}`}
            title={`${fila.titulo} · Abrir la acción en el calendario`}
            className="block w-full text-left outline-none after:absolute after:inset-0 after:content-[''] hover:underline hover:decoration-slate-400 hover:underline-offset-2 focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-brand-500"
          >
            {titulo}
          </Link>
        ) : (
          <p title={fila.titulo}>{titulo}</p>
        )}
        {(bajada || categoria) && (
          // w-fit: lo que queda por encima de la fila es el texto, no el renglón entero.
          <p className={`mt-0.5 w-fit max-w-full truncate text-xs leading-4 md:relative md:z-[1] ${TEXTO_SUAVE}`} title={[bajadaEntera, categoria].filter(Boolean).join(' · ')}>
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
            {(laHaceOtro || fila.laLlevoYo) && (
              <p className={`text-xs leading-4 ${TEXTO_SUAVE}`}>
                {laHaceOtro && `La hace ${laHaceOtro}`}
                {fila.laLlevoYo && (laHaceOtro ? ' · la llevás vos' : 'La llevás vos')}
              </p>
            )}
          </div>
        </div>
      </div>

      <div className="hidden min-w-0 pt-px 2xl:block"><Accion fila={fila} /></div>
      <div className="hidden min-w-0 xl:block"><QueSigue fila={fila} onEstado={onEstado} /></div>
      {/* Vacía si la hacés vos; «—» si no se sabe quién. */}
      <div className="hidden min-w-0 text-sm xl:block">
        {fila.quienLaHace !== 'Vos' && (
          <p className={`relative z-[1] w-fit max-w-full truncate leading-5 ${TEXTO}`} title={laHaceOtro ?? undefined}>
            <span className="sr-only">La hace: </span>{laHaceOtro ?? '—'}
          </p>
        )}
        {fila.laLlevoYo && <p className={`text-xs leading-4 ${TEXTO_SUAVE}`}>la llevás vos</p>}
      </div>
      <Vence fila={fila} hoy={hoy} />
    </li>
  )
}

/** Si la acción de la fila tiene ficha que abrir: no si es «Sin acción» ni
 *  si queda fuera de lo que ve del calendario. */
function seAbreLaAccion(fila: FilaDeMisTareas): boolean {
  return !fila.accion.sinAccion && !fila.accion.fueraDeAlcance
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
      // 44 px de alto en el celular, como «También tenés pendientes en».
      className="relative z-[1] flex min-h-[44px] w-fit min-w-0 max-w-full items-center gap-2 rounded-sm text-sm leading-5 text-slate-700 underline-offset-2 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-brand-500 dark:text-slate-300 md:min-h-0"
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
        // 16 px en el celular: con menos, el iPhone agranda la página (como .campo).
        className="relative z-[1] -my-1 h-11 cursor-pointer rounded border border-slate-500 bg-white px-2 text-base text-slate-900 sm:text-sm outline-none focus-visible:ring-2 focus-visible:ring-brand-500 dark:border-slate-400 dark:bg-slate-900 dark:text-slate-100 md:h-9"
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
        <span className="sr-only">Qué sigue: </span>{fase && <>{fase} · </>}{fila.paso}
      </p>
    </div>
  )
}

/** La fecha: vencida en rojo, hoy y mañana en ámbar, lo demás en gris. Si
 *  está atada a la acción, el porqué abajo, escrito en 12 px gris («3 días
 *  antes del inicio»), como lo decía la tarjeta: en un title no se leía. */
function Vence({ fila, hoy }: { fila: FilaDeMisTareas; hoy: string }) {
  if (!fila.vence) return <p className={`whitespace-nowrap text-right text-sm leading-5 ${TEXTO_SUAVE}`}><span className="sr-only">Vence: </span>Sin fecha</p>
  const cuando = fila.hecha ? null : cuandoVence(fila.vence, hoy)
  const texto = cuando === 'vencida' ? `Venció ${fechaCorta(fila.vence, hoy)}`
    : cuando === 'hoy' ? 'Vence hoy'
      : cuando === 'manana' ? 'Vence mañana'
        : fechaCorta(fila.vence, hoy)
  const tono = cuando === 'vencida' ? 'font-semibold text-red-700 dark:text-red-400'
    : cuando === 'hoy' || cuando === 'manana' ? 'font-semibold text-amber-700 dark:text-amber-400'
      : TEXTO_SUAVE
  // Lo hecho ya no necesita el porqué.
  const porQue = fila.hecha ? null : porQueDeLaFecha(fila.ancla, fila.anclaDias)
  return (
    <div className="min-w-0 text-right">
      <p className={`whitespace-nowrap text-sm tabular-nums leading-5 ${tono}`}>
        {/* «Venció 26/11» y «Vence hoy» ya lo dicen; «26/11» solo, no. */}
        {cuando === 'despues' || cuando == null ? <span className="sr-only">Vence: </span> : null}{texto}
      </p>
      {/* En el celular la columna es tan ancha como lo que tiene: angosto y en dos renglones parejos. */}
      {porQue && <p className={`ml-auto mt-0.5 max-w-[5.5rem] text-balance text-xs leading-4 md:max-w-none ${TEXTO_SUAVE}`}>{porQue}</p>}
    </div>
  )
}
