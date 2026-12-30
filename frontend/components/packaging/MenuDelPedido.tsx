'use client'

import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent as EventoDeTecla, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { ArrowRightLeft, Check, ChevronLeft, ChevronRight, Link2, SquareArrowOutUpRight, Trash2, UserRound } from 'lucide-react'
import { toast } from 'sonner'
import { opcionConTecla, posicionDelMenu, type Rect } from '@/lib/menuFlotante'
import {
  columnasParaMover, linkDelPedido, opcionesDelMenuDelPedido, personasParaAsignar,
  type OpcionDelPedido, type PackagingEstado, type SolicitudPackaging, type UsuarioAsignablePackaging,
} from '@/lib/packaging'

/** Lo que muestra el menú: lo principal, o las columnas o las personas (como submenú, en el mismo lugar). */
export type PanelDelMenu = 'principal' | 'mover' | 'asignar'

/** Cómo se abrió el menú. */
export type MenuAbierto = {
  /** El punto del clic derecho (o de mantener apretado) o el botón que lo abrió. */
  ancla: Rect
  /** Con un botón a la derecha de la tarjeta, el menú termina en su borde derecho. */
  alinear: 'inicio' | 'fin'
  /** «Mover» abre directo en las columnas; lo demás, en lo principal. */
  panel: 'principal' | 'mover'
  /** A dónde vuelve el foco al cerrarlo con Esc o al elegir algo. */
  devolverFocoA: HTMLElement | null
  /** El botón que lo abre y lo cierra: tocarlo con el menú abierto no cuenta como tocar afuera. */
  boton: HTMLElement | null
  /** Abierto con el teclado: el foco va a la primera opción. Con el mouse o el dedo, al menú (↓ entra). */
  conTeclado: boolean
}

const ITEM =
  'flex min-h-[44px] w-full items-center gap-2.5 px-3 text-left text-sm text-slate-800 outline-none transition-colors ' +
  'hover:bg-slate-100 focus:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50 ' +
  'dark:text-slate-100 dark:hover:bg-slate-800 dark:focus:bg-slate-800 md:min-h-[36px]'
const ICONO = 'h-4 w-4 shrink-0 text-slate-500 dark:text-slate-400'
const RAYA = 'my-1 border-t border-slate-200 dark:border-slate-700'

function opcionesDe(caja: HTMLElement): HTMLButtonElement[] {
  return Array.from(caja.querySelectorAll<HTMLButtonElement>('[role="menuitem"], [role="menuitemradio"]'))
}

/**
 * El menú de un pedido del tablero de Packaging (29/12/2026). Ivan: «se corta
 * el listado de opciones» y «me gustaría que al hacerle clic derecho aparezca
 * la opción de borrar y alguna que otra opción que veas, como el select para
 * mandar a diferentes columnas».
 *
 * Se dibuja en el body, con position fixed (el tablero, que se desliza de
 * costado, ya no lo corta), y se acomoda solo para no salirse de la pantalla
 * (lib/menuFlotante.ts). Abrir, Mover a ▸, Asignar a ▸, Copiar link del pedido
 * y, al final y en rojo, Borrar; quien no coordina ve Abrir y Copiar link
 * (opcionesDelMenuDelPedido). «Mover a» y «Asignar a» se abren en el mismo
 * lugar, con «‹» para volver: entra igual en el celular.
 *
 * Teclado: ↑ ↓ Inicio Fin recorren, Enter elige, → entra a un submenú, ← o Esc
 * vuelven, y Esc (o Tab) lo cierra y devuelve el foco a donde estaba.
 */
export function MenuDelPedido({
  solicitud, abierto, puedeGestionar, usuarios, ocupado, onCerrar, onAbrir, onMover, onAsignar, onBorrar,
}: {
  solicitud: SolicitudPackaging
  abierto: MenuAbierto
  puedeGestionar: boolean
  usuarios: UsuarioAsignablePackaging[]
  /** Mientras se guarda un cambio del pedido: no se mueve, asigna ni borra. */
  ocupado: boolean
  /** `devolverFoco`: con Esc, Tab o al elegir algo, el foco vuelve a donde estaba; tocando afuera, no. */
  onCerrar: (devolverFoco: boolean) => void
  onAbrir: () => void
  onMover: (estado: PackagingEstado) => void
  onAsignar: (id: number | null) => void
  onBorrar: () => void
}) {
  const [panel, setPanel] = useState<PanelDelMenu>(abierto.panel)
  // Al volver de un submenú, el foco va a la opción que lo abrió.
  const [volverA, setVolverA] = useState<OpcionDelPedido | null>(null)
  const desdePrincipal = abierto.panel === 'principal'
  const caja = useRef<HTMLDivElement>(null)
  const cerrar = useRef(onCerrar)
  useLayoutEffect(() => { cerrar.current = onCerrar })

  // Dónde va (se mide ya dibujado, antes de que se vea) y a qué opción va el foco.
  useLayoutEffect(() => {
    const el = caja.current
    if (!el) return
    el.style.maxHeight = ''
    const { width, height } = el.getBoundingClientRect()
    const pantalla = { ancho: document.documentElement.clientWidth, alto: document.documentElement.clientHeight }
    const p = posicionDelMenu(abierto.ancla, { ancho: width, alto: height }, pantalla, { alinear: abierto.alinear })
    el.style.left = `${p.left}px`
    el.style.top = `${p.top}px`
    el.style.maxHeight = p.altoMaximo != null ? `${p.altoMaximo}px` : ''
    el.style.transformOrigin = `${p.haciaArriba ? 'bottom' : 'top'} ${p.haciaIzquierda ? 'right' : 'left'}`
    el.style.visibility = 'visible'
    // Recién abierto con el mouse o el dedo, el foco va al menú (sin marcar ninguna); con el teclado, o al pasar a
    // un submenú, a una opción.
    const navego = panel !== abierto.panel || volverA != null
    if (!navego && !abierto.conTeclado) {
      el.focus({ preventScroll: true })
      return
    }
    const opciones = opcionesDe(el)
    const destino = (volverA ? opciones.find(o => o.dataset.opcion === volverA && !o.disabled) : undefined)
      ?? opciones.find(o => o.getAttribute('aria-checked') === 'true' && !o.disabled)
      ?? opciones.find(o => !o.disabled)
    ;(destino ?? el).focus({ preventScroll: true })
  }, [panel, volverA, abierto])

  // Se cierra al tocar afuera, si el foco se va a otro lado, al deslizar la página o al cambiar el tamaño de la
  // ventana (el menú quedaría lejos de su tarjeta).
  useEffect(() => {
    const adentro = (destino: EventTarget | null) => !!caja.current && caja.current.contains(destino as Node)
    const tocarAfuera = (e: Event) => {
      if (adentro(e.target) || abierto.boton?.contains(e.target as Node)) return
      cerrar.current(false)
    }
    // El foco que vuelve a la tarjeta no lo cierra: al soltar el dedo después de mantener apretado, el navegador
    // se lo da (y con el mouse, tocarla ya lo cerró en pointerdown).
    const focoAfuera = (e: Event) => {
      if (adentro(e.target) || abierto.boton?.contains(e.target as Node) || abierto.devolverFocoA?.contains(e.target as Node)) return
      cerrar.current(false)
    }
    const deslizar = (e: Event) => { if (!adentro(e.target)) cerrar.current(false) }
    const siempre = () => cerrar.current(false)
    document.addEventListener('pointerdown', tocarAfuera, true)
    document.addEventListener('focusin', focoAfuera, true)
    window.addEventListener('scroll', deslizar, true)
    window.addEventListener('resize', siempre)
    window.addEventListener('blur', siempre)
    return () => {
      document.removeEventListener('pointerdown', tocarAfuera, true)
      document.removeEventListener('focusin', focoAfuera, true)
      window.removeEventListener('scroll', deslizar, true)
      window.removeEventListener('resize', siempre)
      window.removeEventListener('blur', siempre)
    }
  }, [abierto.boton, abierto.devolverFocoA])

  function entrar(a: 'mover' | 'asignar') {
    setVolverA(null)
    setPanel(a)
  }
  function volver() {
    setVolverA(panel === 'principal' ? null : panel)
    setPanel('principal')
  }
  /** Elegir algo: se cierra y, después, se hace. */
  function elegir(accion: () => void, devolverFoco = true) {
    onCerrar(devolverFoco)
    accion()
  }

  function tecla(e: EventoDeTecla<HTMLDivElement>) {
    const el = caja.current
    if (!el) return
    const opciones = opcionesDe(el)
    const actual = opciones.indexOf(document.activeElement as HTMLButtonElement)
    const siguiente = opcionConTecla(e.key, actual, opciones.length, opciones.map(o => o.disabled))
    if (siguiente != null) {
      e.preventDefault()
      opciones[siguiente].focus({ preventScroll: false })
      return
    }
    const enfocada = actual >= 0 ? opciones[actual] : null
    const sub = enfocada?.dataset.sub
    if (e.key === 'ArrowRight' && (sub === 'mover' || sub === 'asignar') && !enfocada?.disabled) {
      e.preventDefault()
      entrar(sub)
    } else if (e.key === 'ArrowLeft' && panel !== 'principal' && desdePrincipal) {
      e.preventDefault()
      volver()
    } else if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      if (panel !== 'principal' && desdePrincipal) volver()
      else onCerrar(true)
    } else if (e.key === 'Tab') {
      e.preventDefault()
      onCerrar(true)
    }
  }

  const opciones = opcionesDelMenuDelPedido(puedeGestionar)
  const cual = solicitud.marca?.trim() ? `${solicitud.marca.trim()} · ${solicitud.producto}` : solicitud.producto

  let contenido: ReactNode
  if (panel === 'mover') {
    contenido = (
      <>
        <Cabecera titulo="Mover a" onVolver={desdePrincipal ? volver : undefined} />
        {columnasParaMover(solicitud.estado).map(c => (
          <button key={c.estado} type="button" role="menuitemradio" aria-checked={c.actual} disabled={ocupado}
            onPointerMove={e => e.currentTarget.focus({ preventScroll: true })}
            onClick={() => elegir(() => { if (!c.actual) onMover(c.estado) })} className={ITEM}>
            <span className={`h-2.5 w-2.5 shrink-0 rounded-[1px] ${c.color}`} aria-hidden />
            <span className="min-w-0 flex-1">
              <span className="block font-semibold leading-tight">{c.titulo}</span>
              <span className="block text-xs leading-tight text-slate-500 dark:text-slate-400">{c.grupo}</span>
            </span>
            {c.actual && <Check className="h-4 w-4 shrink-0 text-brand-600 dark:text-brand-400" aria-hidden />}
            {c.actual && <span className="sr-only">(está acá)</span>}
          </button>
        ))}
      </>
    )
  } else if (panel === 'asignar') {
    const personas = personasParaAsignar(usuarios, solicitud)
    contenido = (
      <>
        <Cabecera titulo="Asignar a" onVolver={desdePrincipal ? volver : undefined} />
        {personas.map(p => (
          <button key={p.id ?? 'nadie'} type="button" role="menuitemradio" aria-checked={p.actual} disabled={ocupado}
            onPointerMove={e => e.currentTarget.focus({ preventScroll: true })}
            onClick={() => elegir(() => { if (!p.actual) onAsignar(p.id) })} className={ITEM}>
            <UserRound className={ICONO} aria-hidden />
            <span className={`min-w-0 flex-1 truncate ${p.id == null ? 'italic' : ''}`}>{p.nombre}</span>
            {p.actual && <Check className="h-4 w-4 shrink-0 text-brand-600 dark:text-brand-400" aria-hidden />}
          </button>
        ))}
        {usuarios.length === 0 && (
          <p className="px-3 py-2 text-xs text-slate-500 dark:text-slate-400">Todavía no se cargó la lista de personas.</p>
        )}
      </>
    )
  } else {
    contenido = (
      <>
        <p className="truncate px-3 pb-1 pt-1.5 text-xs font-semibold text-slate-500 dark:text-slate-400" title={cual}>{cual}</p>
        {opciones.includes('abrir') && (
          <Opcion opcion="abrir" icono={<SquareArrowOutUpRight className={ICONO} aria-hidden />} onClick={() => elegir(onAbrir, false)}>
            Abrir
          </Opcion>
        )}
        {opciones.includes('mover') && (
          <Opcion opcion="mover" sub="mover" disabled={ocupado} icono={<ArrowRightLeft className={ICONO} aria-hidden />} onClick={() => entrar('mover')}>
            Mover a
          </Opcion>
        )}
        {opciones.includes('asignar') && (
          <Opcion opcion="asignar" sub="asignar" disabled={ocupado} icono={<UserRound className={ICONO} aria-hidden />} onClick={() => entrar('asignar')}>
            Asignar a
          </Opcion>
        )}
        {opciones.includes('copiar') && (
          <Opcion opcion="copiar" icono={<Link2 className={ICONO} aria-hidden />} onClick={() => elegir(() => void copiarLink(solicitud.id))}>
            Copiar link del pedido
          </Opcion>
        )}
        {opciones.includes('borrar') && (
          <>
            <div role="separator" className={RAYA} />
            <Opcion opcion="borrar" peligro disabled={ocupado} icono={<Trash2 className="h-4 w-4 shrink-0" aria-hidden />} onClick={() => elegir(onBorrar)}>
              Borrar
            </Opcion>
          </>
        )}
      </>
    )
  }

  return createPortal(
    <div
      ref={caja}
      role="menu"
      aria-label={panel === 'mover' ? `Mover ${solicitud.producto} a` : panel === 'asignar' ? `Asignar ${solicitud.producto} a` : `Opciones de ${solicitud.producto}`}
      tabIndex={-1}
      onKeyDown={tecla}
      onContextMenu={e => e.preventDefault()}
      style={{ left: 0, top: 0, visibility: 'hidden' }}
      className="fixed z-[60] w-64 max-w-[calc(100vw-16px)] animate-scale-in overflow-y-auto overscroll-contain rounded border border-slate-300 bg-white py-1 shadow-pop outline-none dark:border-slate-700 dark:bg-slate-900"
    >
      {contenido}
    </div>,
    document.body,
  )
}

function Opcion({ opcion, sub, peligro = false, disabled = false, icono, onClick, children }: {
  opcion: OpcionDelPedido
  sub?: 'mover' | 'asignar'
  peligro?: boolean
  disabled?: boolean
  icono: ReactNode
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      role="menuitem"
      data-opcion={opcion}
      data-sub={sub}
      aria-haspopup={sub ? 'menu' : undefined}
      disabled={disabled}
      onPointerMove={e => e.currentTarget.focus({ preventScroll: true })}
      onClick={onClick}
      className={`${ITEM} ${peligro ? '!text-red-700 hover:!bg-red-50 focus:!bg-red-50 dark:!text-red-400 dark:hover:!bg-red-950/40 dark:focus:!bg-red-950/40' : ''}`}
    >
      {icono}
      <span className="min-w-0 flex-1 truncate">{children}</span>
      {sub && <ChevronRight className="h-4 w-4 shrink-0 text-slate-500 dark:text-slate-400" aria-hidden />}
    </button>
  )
}

/** Arriba de las columnas o de las personas: «‹ Mover a» para volver (o solo el título, si se abrió directo). */
function Cabecera({ titulo, onVolver }: { titulo: string; onVolver?: () => void }) {
  return (
    <>
      {onVolver ? (
        <button type="button" role="menuitem" onClick={onVolver} aria-label={`Volver (${titulo})`}
          onPointerMove={e => e.currentTarget.focus({ preventScroll: true })}
          className={`${ITEM} font-semibold`}>
          <ChevronLeft className={ICONO} aria-hidden />
          <span className="min-w-0 flex-1 truncate">{titulo}</span>
        </button>
      ) : (
        <p className="px-3 pb-1 pt-1.5 text-xs font-semibold text-slate-500 dark:text-slate-400">{titulo}</p>
      )}
      <div role="separator" className={RAYA} />
    </>
  )
}

/** Copia el link que abre la ficha del pedido y dice si salió. */
async function copiarLink(id: number) {
  const link = linkDelPedido(window.location.origin, id)
  if (await copiar(link)) toast.success('Link copiado: quien lo abra va directo a este pedido.')
  else toast.error(`No se pudo copiar el link. Es este: ${link}`)
}

async function copiar(texto: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(texto)
    return true
  } catch {
    // Sin permiso para el portapapeles (algunos navegadores): con un campo escondido.
    try {
      const campo = document.createElement('textarea')
      campo.value = texto
      campo.setAttribute('readonly', '')
      campo.style.position = 'fixed'
      campo.style.opacity = '0'
      document.body.appendChild(campo)
      campo.select()
      const salio = document.execCommand('copy')
      campo.remove()
      return salio
    } catch {
      return false
    }
  }
}
