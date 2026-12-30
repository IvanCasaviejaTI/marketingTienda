'use client'

import { Eye, Plus } from 'lucide-react'
import { SIN_CATEGORIA } from '@/lib/calendario/categorias'
import { useCalendario } from '@/lib/calendario/store'
import { MARCA } from '@/lib/mundos'

/**
 * Crear una acción: "nueva acción y punto" (pedido de Ivan, 12/11/2026). No se
 * pregunta de qué tipo es antes de crearla: nace sin categoría, se abre su
 * ficha y la categoría se le pone después, adentro. Está en la lista y en el
 * calendario, para que crear sea lo mismo en las dos vistas.
 */
export function NuevaAccion({ diaInicial, corta = false }: {
  diaInicial: string
  /** En la cabecera del celular (H-051): un botón chico, «Nueva», al lado de la vista. */
  corta?: boolean
}) {
  const abrirEditor = useCalendario(s => s.abrirEditor)
  return (
    <button
      type="button"
      onClick={() => abrirEditor({ seccion: 'comercial', banda: SIN_CATEGORIA, carril: 0, barra: null, fechaInicial: diaInicial })}
      title="Nueva acción (N)"
      aria-label={corta ? 'Nueva acción' : undefined}
      aria-keyshortcuts="N"
      className={`group flex min-h-[44px] items-center justify-center rounded-xl bg-brand-600 text-sm font-semibold text-white shadow-sm shadow-brand-600/25 transition hover:bg-brand-700 hover:shadow-md hover:shadow-brand-600/25 active:scale-[.98] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-900 ${
        corta ? 'shrink-0 gap-1.5 px-3.5' : 'w-full gap-2 px-4 sm:min-h-[40px] sm:w-auto'
      }`}
    >
      <Plus className="h-4 w-4 transition-transform duration-200 group-hover:rotate-90" /> {corta ? 'Nueva' : 'Nueva acción'}
    </button>
  )
}

/**
 * En el lugar de «Nueva acción», para quien solo puede mirar el calendario
 * (sin calendario.edit). Antes no había nada: buscaba un «+», tocaba días
 * vacíos y arrastraba sin que pasara nada, y nada le decía que no tenía
 * permiso ni a quién pedirlo (H-193, 28/12/2026: «¿Dónde cargo el
 * Ciberlunes? Lo mando por mail»).
 */
export function SoloMirar() {
  return (
    <p className="flex min-h-[40px] w-full items-center gap-2 text-xs leading-snug text-slate-600 dark:text-slate-400 sm:w-auto sm:max-w-xs">
      <Eye className="h-4 w-4 shrink-0" aria-hidden />
      <span>Podés mirar el calendario. Para cargar una acción, pedíselo a quien administra {MARCA}.</span>
    </p>
  )
}
