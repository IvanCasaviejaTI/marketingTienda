'use client'

import { useEffect, useRef, useState, type ReactNode } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { ConZoom, ESTILO_ETIQUETA } from './Rejilla'
import { useCalendario } from '@/lib/calendario/store'
import { useBordesDelScroll } from '@/hooks/useBordesDelScroll'

/**
 * Si el mes no entra a lo ancho (en el teléfono, o con zoom), arranca con hoy
 * a la vista, un día después del borde: abrir el calendario el 20 y ver del 1
 * al 7 obligaba a correrlo cada vez. En un mes sin hoy (otro mes), arranca en
 * el día 1 (H-195, 28/12/2026: la flecha de «mes siguiente» dejaba el scroll
 * donde estaba y caía en el 26 al 31 de enero). Devuelve dónde lo dejó, o null.
 */
function llevarAHoy(el: HTMLDivElement): number | null {
  if (el.scrollWidth <= el.clientWidth) return null
  const hoy = el.querySelector<HTMLElement>('[data-hoy]')
  const etiqueta = el.querySelector<HTMLElement>('[data-etiqueta]')
  if (!hoy) {
    el.scrollLeft = 0
    return 0
  }
  const caja = el.getBoundingClientRect()
  const dia = hoy.getBoundingClientRect()
  const destino = Math.max(0, Math.round(el.scrollLeft + (dia.left - caja.left) - (etiqueta?.offsetWidth ?? 0) - dia.width))
  el.scrollLeft = destino
  return el.scrollLeft
}

/**
 * El marco de un calendario. Con `zoom`, los días de adentro miden eso y no el
 * zoom de la persona: el ancho propio del calendario para que se lean enteros
 * los nombres de sus acciones (useZoomParaNombres).
 */
export function MarcoScroll({ ancho, zoom, children }: { ancho: number | string; zoom?: number; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  const interior = useRef<HTMLDivElement>(null)
  /** Si el mes no entra a lo ancho: solo entonces el marco scrollea (de costado). */
  const [desborda, setDesborda] = useState(false)
  /** Mientras la persona no lo corra a mano, se acomoda solo para mostrar hoy. */
  const solo = useRef(true)

  useEffect(() => {
    const el = ref.current
    const adentro = interior.current
    if (!el || !adentro) return
    const sale = () => adentro.offsetWidth > el.clientWidth + 1
    // La primera vez, ya: en el teléfono hace falta el scroll para llevar a hoy.
    setDesborda(sale())
    // Después, pasar a scrollear espera un momento: mientras el menú se
    // desliza, el mes queda unos píxeles más ancho durante un cuadro (hasta
    // que se reajusta el zoom) y la barra de scroll aparecía y se iba.
    let espera = 0
    const observador = new ResizeObserver(() => {
      window.clearTimeout(espera)
      // Mientras nadie lo corrió, cada cambio de tamaño lo vuelve a acomodar
      // (H-195): la letra, el zoom o el ancho de los nombres pueden terminar
      // de llegar después de los primeros cuadros, y al entrar quedaba en el 1.
      if (solo.current) llevarAHoy(el)
      if (!sale()) setDesborda(false)
      else espera = window.setTimeout(() => setDesborda(sale()), 250)
    })
    observador.observe(el)
    observador.observe(adentro)
    return () => { observador.disconnect(); window.clearTimeout(espera) }
  }, [])
  /** «Hoy» o la tecla T (H-051): vuelve a acomodarse aunque la persona lo haya corrido. */
  const pedidoDeHoy = useCalendario(s => s.pedidoDeHoy)
  const ultimoPedido = useRef(pedidoDeHoy)
  /** Pasar de mes también (H-195): el mes nuevo arranca en hoy o en el día 1. */
  const mes = useCalendario(s => s.mesActivo)
  const ultimoMes = useRef(mes)

  // Cada vez que cambia el ancho (el zoom del teléfono se pone recién al
  // montar, o se pasa de mes) se vuelve a acomodar en hoy, si nadie lo tocó.
  // También cuando el marco pasa a scrollear (H-051, 21/12/2026): eso llega
  // 250 ms tarde (ver arriba), y si el acomodo ya había terminado con el
  // marco sin scroll, abría en el 1.
  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (pedidoDeHoy !== ultimoPedido.current || mes !== ultimoMes.current) {
      ultimoPedido.current = pedidoDeHoy
      ultimoMes.current = mes
      solo.current = true
    }
    if (!solo.current) return
    // Se mide durante unos cuadros: las columnas y el ancho total pueden
    // terminar de acomodarse en cuadros distintos, y una medida a mitad de
    // camino dejaba hoy fuera de la vista.
    let cuadro = 0
    let vueltas = 0
    const acomodar = () => {
      if (!solo.current) return
      llevarAHoy(el)
      if (++vueltas < 6) cuadro = requestAnimationFrame(acomodar)
    }
    cuadro = requestAnimationFrame(acomodar)
    return () => cancelAnimationFrame(cuadro)
  }, [ancho, desborda, pedidoDeHoy, mes])

  // Lo corrió la persona solo si lo tocó: el dedo, el mouse, la rueda o una
  // tecla sobre el marco. Antes contaba cualquier scroll distinto del puesto,
  // y el que hace el navegador solo (recorta el scroll cuando el ancho baja
  // al cargar la letra) apagaba el acomodo para siempre.
  function laTocoLaPersona() { solo.current = false }

  /** En el celular, de qué lado hay más días para ver (la flechita y el desvanecido). */
  const bordes = useBordesDelScroll(ref)

  // Sin alto tope (Ivan, 17/11/2026: "el calendario no debería tener
  // scroll, lo ideal sería que tengamos el alto ajustable automático"):
  // cada sección mide lo que su contenido y baja la página entera. Antes
  // tenía tope y su propia barra para bajar.
  //
  // Cuando el mes entra a lo ancho (lo normal en una notebook: el zoom se
  // ajusta solo), el marco no es un contenedor de scroll y la fila de los
  // días (sticky arriba) queda a la vista al bajar la página, como en un
  // Excel. Si no entra (teléfono, zoom), scrollea de costado: un marco con
  // scroll es el contenedor del sticky, y ahí la fila se va con la página.
  return (
    // relative: las señales de «hay más días» (celular) se apoyan acá, quietas
    // mientras el mes se desliza por debajo.
    <div className="relative">
    <div
      ref={ref}
      onPointerDown={laTocoLaPersona}
      // La rueda solo si es de costado: bajar la página pasando por encima no es correrlo.
      onWheel={e => { if (e.deltaX !== 0 || e.shiftKey) laTocoLaPersona() }}
      onKeyDown={laTocoLaPersona}
      // En el celular, al soltar el dedo el mes se acomoda en el borde de un
      // día (H-051: «desplazamiento suave»), sin frenar en seco.
      className={desborda ? 'overflow-x-auto overscroll-x-contain max-md:snap-x max-md:snap-proximity' : 'overflow-visible'}
    >
      {/* relative: la franja del día marcado (ver CabeceraDias) va de punta
          a punta de este contenido, y se mueve con él al scrollear. */}
      <div ref={interior} className="relative" style={{ width: ancho }}>
        {zoom != null ? <ConZoom zoom={zoom}>{children}</ConZoom> : children}
      </div>
    </div>
    {/* «Hay más días para este lado» (H-051: en el celular no se notaba que
        el mes se desliza). Solo el dibujo: el dedo pasa de largo. */}
    {desborda && bordes.izquierda && (
      <div
        aria-hidden
        // Angosto: el nombre de una acción que viene de antes queda pegado
        // acá, y un desvanecido ancho le comía las primeras letras.
        className="pointer-events-none absolute inset-y-0 z-30 w-3 bg-gradient-to-r from-slate-900/10 to-transparent dark:from-black/30 md:hidden"
        style={{ left: ESTILO_ETIQUETA }}
      >
        <span className="absolute left-1 top-3 flex h-5 w-5 items-center justify-center rounded-full bg-slate-900/75 text-white shadow-sm dark:bg-white/85 dark:text-slate-900">
          <ChevronLeft className="h-3.5 w-3.5" />
        </span>
      </div>
    )}
    {desborda && bordes.derecha && (
      <div
        aria-hidden
        className="pointer-events-none absolute inset-y-0 right-0 z-30 w-8 bg-gradient-to-l from-white/90 to-transparent dark:from-slate-900/90 md:hidden"
      >
        <span className="absolute right-1 top-3 flex h-5 w-5 items-center justify-center rounded-full bg-slate-900/75 text-white shadow-sm dark:bg-white/85 dark:text-slate-900">
          <ChevronRight className="h-3.5 w-3.5" />
        </span>
      </div>
    )}
    </div>
  )
}
