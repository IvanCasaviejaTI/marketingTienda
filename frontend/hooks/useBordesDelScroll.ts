'use client'

import { useEffect, useState, type RefObject } from 'react'
import { bordesDelScroll } from '@/lib/calendario/celular'

/**
 * Si lo que se desliza de costado (los filtros y el mes del calendario, la
 * tabla de Campañas) tiene más para ver a la izquierda o a la derecha: para
 * prender la flechita de ese lado (H-051). Se mira al deslizar y cuando
 * cambia el tamaño de la caja o de lo de adentro.
 */
export function useBordesDelScroll(ref: RefObject<HTMLElement | null>): { izquierda: boolean; derecha: boolean } {
  const [bordes, setBordes] = useState({ izquierda: false, derecha: false })
  useEffect(() => {
    const el = ref.current
    if (!el) return
    let cuadro = 0
    const medir = () => {
      cancelAnimationFrame(cuadro)
      cuadro = requestAnimationFrame(() => {
        const b = bordesDelScroll(el.scrollLeft, el.clientWidth, el.scrollWidth)
        setBordes(antes => (antes.izquierda === b.izquierda && antes.derecha === b.derecha ? antes : b))
      })
    }
    medir()
    el.addEventListener('scroll', medir, { passive: true })
    const observador = new ResizeObserver(medir)
    observador.observe(el)
    if (el.firstElementChild) observador.observe(el.firstElementChild)
    return () => {
      cancelAnimationFrame(cuadro)
      el.removeEventListener('scroll', medir)
      observador.disconnect()
    }
  }, [ref])
  return bordes
}
