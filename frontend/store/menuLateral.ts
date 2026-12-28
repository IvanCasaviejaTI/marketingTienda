'use client'
// ---------------------------------------------------------------------------
// Si el menú del costado está oculto, en pantallas grandes.
//
// Pedido de Ivan (17/11/2026): "me gustaría que el menú del costado tenga un
// botón para ocultarse y que también tengamos el botón para mostrarlo, así
// cuando no lo precisamos no tenerlo ahí". Es una comodidad de cada persona
// en su navegador, como el mundo elegido: se guarda en localStorage. En el
// teléfono el menú ya es una hoja que se abre y se cierra, y esto no lo toca.
// ---------------------------------------------------------------------------

import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'

type EstadoMenuLateral = {
  oculto: boolean
  ocultar: () => void
  mostrar: () => void
}

export const useMenuLateral = create<EstadoMenuLateral>()(
  persist(
    set => ({
      oculto: false,
      ocultar: () => set({ oculto: true }),
      mostrar: () => set({ oculto: false }),
    }),
    { name: 'core-menu-lateral', storage: createJSONStorage(() => localStorage) },
  ),
)

// ---------------------------------------------------------------------------
// Si el submenú de «Clientes VIP» está desplegado en el menú (28/12/2026).
//
// Lo dice el menú (components/layout/Sidebar.tsx) y lo lee el marco de
// Clientes VIP (components/clientes-vip/MarcoVip.tsx), que deja su fila de
// herramientas solo cuando el submenú no se ve: el menú oculto, el submenú
// cerrado con la flechita o «Herramientas» plegado. Sin eso, con el submenú
// cerrado no quedaba ninguna lista de herramientas en la pantalla. Es de la
// pantalla de ahora, no una preferencia: no se guarda en el navegador.
// `null`: el menú todavía no se dibujó (carga aparte) y no dijo nada.
// ---------------------------------------------------------------------------

type EstadoSubmenuVip = {
  desplegado: boolean | null
  decir: (desplegado: boolean) => void
}

export const useSubmenuVip = create<EstadoSubmenuVip>()(set => ({
  desplegado: null,
  decir: desplegado => set({ desplegado }),
}))
