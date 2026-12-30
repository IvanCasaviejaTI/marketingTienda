'use client'

import { useSyncExternalStore } from 'react'
import { CONSULTA_CELULAR } from '@/lib/calendario/celular'

function suscribirAlCelular(avisar: () => void) {
  const m = window.matchMedia(CONSULTA_CELULAR)
  m.addEventListener('change', avisar)
  return () => m.removeEventListener('change', avisar)
}

/**
 * Si la pantalla es la del celular (menos de 768 px). En el servidor, no: la
 * notebook es la que no tiene que cambiar nunca.
 */
export function useEsCelular(): boolean {
  return useSyncExternalStore(
    suscribirAlCelular,
    () => window.matchMedia(CONSULTA_CELULAR).matches,
    () => false,
  )
}
