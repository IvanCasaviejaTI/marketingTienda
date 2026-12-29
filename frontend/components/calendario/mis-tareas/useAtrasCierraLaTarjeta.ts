'use client'

import { useEffect } from 'react'
import { useVistaEntregas } from '@/store/entregas'

/**
 * En Mis tareas, «atrás» con una tarjeta abierta la cierra y se queda en Mis
 * tareas (H-199, 28/12/2026: en el celular, «atrás» se iba de la pantalla con
 * la tarjeta abierta encima).
 *
 * Al abrirse la tarjeta deja un paso propio en la historia, con una marca
 * única; «atrás» lo saca y la cierra. Si se cierra de otra forma (la ✕), el
 * paso se saca solo. El formulario de entrega deja su propio paso encima
 * (FormularioEntrega.tsx) copiando la historia de abajo: volver de ese paso
 * trae otra vez la marca y la tarjeta no se cierra.
 */
export function useAtrasCierraLaTarjeta() {
  const abierta = useVistaEntregas(s => s.tareaId != null)
  useEffect(() => {
    if (!abierta) return
    const marca = `tarjeta-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    window.history.pushState({ ...(window.history.state ?? {}), tarjetaMisTareas: marca }, '', window.location.href)
    let porAtras = false
    const alVolver = () => {
      if (window.history.state?.tarjetaMisTareas === marca) return
      porAtras = true
      useVistaEntregas.getState().cerrar()
    }
    window.addEventListener('popstate', alVolver)
    return () => {
      window.removeEventListener('popstate', alVolver)
      // Cerrada con la ✕: se saca el paso que se puso al abrirla.
      if (!porAtras && window.history.state?.tarjetaMisTareas === marca) window.history.back()
    }
  }, [abierta])
}
