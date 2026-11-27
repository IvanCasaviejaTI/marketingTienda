'use client'

import { forwardRef, useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { ChevronDown } from 'lucide-react'
import { mismaMedida } from '@/lib/calendario/comparar'
import type { ImagenDeVersion, Version } from '@/lib/calendario/entregas'
import { Miniatura } from './ImagenConMarcas'
import { CAJA, TEXTO, TEXTO_SUAVE } from './ui'

/**
 * Elegir con qué se compara al revisar (Ivan, 26/11/2026: «en la comparación
 * deberíamos poder elegir con qué entrega comparar ese material»; un triple
 * de una categoría terminaba al lado de un genérico). Dos piezas que viven en
 * el visor de la revisión, oscuro también con la pantalla en claro:
 *
 *  - `BotonCompararCon`: dice con qué se está comparando (la miniatura y el
 *    envío) y abre la lista. Es como el selector que había, pero con la
 *    imagen: con la fecha sola no se sabía qué era cada envío.
 *  - `ListaParaComparar`: los envíos anteriores de la tarjeta, del más nuevo
 *    al más viejo, cada uno con su fecha, cómo quedó y sus imágenes. Se toca
 *    la imagen: se elige el envío y, dentro de él, la imagen, de una vez. Las
 *    que miden lo mismo que la de ahora dicen «misma medida».
 *
 * Las miniaturas de la lista se piden recién cuando se ven (perezosas) y una
 * sola vez por sesión (useImagen): abrir la lista no pide nada más al
 * servidor. La lista va en el lugar, no flotando: en el teléfono no la tapa
 * la imagen fija, y se cierra al elegir o con Esc.
 */

/** Lo que dicen el botón y cada renglón: «Envío del 25/11, 18:29», lo corto
 *  para el botón («25/11, 18:29», que ya dice «Comparar con» al lado) y
 *  cómo quedó («con cambios»). Con las fases nombradas, adelante la fase. */
export type PartesDelEnvio = { envio: string; corto: string; como: string | null }

export const BotonCompararCon = forwardRef<HTMLButtonElement, {
  imagen: string | null
  partes: PartesDelEnvio
  abierta: boolean
  idLista: string
  onClick: () => void
}>(function BotonCompararCon({ imagen, partes, abierta, idLista, onClick }, ref) {
  const { t } = useTranslation()
  const nombre = partes.como ? `${partes.envio} · ${partes.como}` : partes.envio
  return (
    <div className="flex min-w-0 max-w-full items-center gap-2">
      <span className={`whitespace-nowrap text-sm ${TEXTO_SUAVE}`}>{t('calendario.revisar.compararConElegir')}</span>
      <button
        ref={ref}
        type="button"
        onClick={onClick}
        aria-expanded={abierta}
        aria-controls={idLista}
        aria-label={`${t('calendario.revisar.compararConElegir')}: ${nombre}`}
        className="flex min-h-[48px] min-w-0 items-center gap-2 rounded border border-slate-400 bg-white py-1 pl-1.5 pr-2 text-left text-sm text-slate-900 transition-colors hover:bg-slate-100 dark:border-slate-500 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800 sm:min-h-[44px]"
      >
        {/* Un lugar fijo: mientras llega la miniatura no cambia el alto del botón. */}
        <span className="flex h-8 w-14 shrink-0 items-center justify-center overflow-hidden rounded-sm">
          {imagen && <Miniatura imagenId={imagen} etiqueta="" entera className="max-h-8 max-w-[3.5rem]" />}
        </span>
        <span className="min-w-0 truncate">
          <span className="font-semibold">{partes.corto}</span>
          {/* En el teléfono, la fecha sola: cómo quedó está en la lista. */}
          {partes.como && <span className="hidden text-slate-600 dark:text-slate-400 sm:inline"> · {partes.como}</span>}
        </span>
        <ChevronDown aria-hidden className={`h-4 w-4 shrink-0 transition-transform ${abierta ? 'rotate-180' : ''}`} />
      </button>
    </div>
  )
})

export function ListaParaComparar({ id, envios, partesDe, actual, elegida, onElegir, onCerrar, className = '' }: {
  id: string
  /** Los envíos anteriores con imágenes, del más nuevo al más viejo (enviosParaComparar). */
  envios: readonly Version[]
  partesDe: (v: Version) => PartesDelEnvio
  /** La imagen de ahora: las de su misma medida dicen «misma medida». */
  actual: ImagenDeVersion | null
  /** La que se está comparando. */
  elegida: string | null
  onElegir: (envio: string, imagen: string) => void
  onCerrar: () => void
  className?: string
}) {
  const { t } = useTranslation()
  const caja = useRef<HTMLDivElement>(null)
  // Esc cierra la lista (y no la revisión). Va en la captura, como el Esc
  // de la tarjeta, que mientras se revisa no cierra nada.
  const cerrar = useRef(onCerrar)
  useEffect(() => { cerrar.current = onCerrar })
  useEffect(() => {
    // Al abrir, el foco va a la que se está comparando: con el teclado se
    // sigue desde ahí.
    const lista = caja.current
    const foco = lista?.querySelector<HTMLButtonElement>('button[aria-pressed="true"]') ?? lista?.querySelector<HTMLButtonElement>('button')
    foco?.focus({ preventScroll: true })
    lista?.scrollIntoView({ block: 'nearest' })
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') cerrar.current() }
    window.addEventListener('keydown', tecla, true)
    return () => window.removeEventListener('keydown', tecla, true)
  }, [])

  return (
    <div ref={caja} id={id} role="region" aria-label={t('calendario.revisar.compararConElegir')} className={`${CAJA} ${className}`}>
      <p className={`px-3 pt-2.5 text-sm ${TEXTO_SUAVE}`}>{t('calendario.revisar.tocaParaComparar')}</p>
      <ul className="divide-y divide-slate-300 dark:divide-slate-700">
        {envios.map(v => {
          const partes = partesDe(v)
          return (
            // Como una tabla: el envío en una columna del mismo ancho, así las
            // imágenes de todos los renglones arrancan en el mismo lugar.
            <li key={v.id} className="flex flex-wrap items-center gap-x-4 gap-y-2 px-3 py-2.5">
              <p className="w-full text-sm leading-snug sm:w-64 sm:shrink-0">
                <span className={`font-semibold ${TEXTO}`}>{partes.envio}</span>
                {partes.como && <span className={`whitespace-nowrap ${TEXTO_SUAVE}`}> · {partes.como}</span>}
              </p>
              <div className="flex flex-wrap items-start gap-2">
                {v.imagenes.map((im, i) => {
                  if (im.purgada) return null
                  const igual = actual != null && mismaMedida(im, actual)
                  const esta = im.id === elegida
                  return (
                    <button
                      key={im.id}
                      type="button"
                      onClick={() => onElegir(v.id, im.id)}
                      aria-pressed={esta}
                      aria-label={`${t('calendario.revisar.imagenDe', { envio: partes.envio, n: i + 1 })}${igual ? `, ${t('calendario.revisar.mismaMedida')}` : ''}`}
                      className={`flex min-h-[44px] flex-col items-center justify-center gap-1 rounded-sm p-1 transition ${esta
                        ? 'ring-2 ring-brand-600 dark:ring-brand-400'
                        : 'ring-1 ring-transparent hover:ring-slate-400 dark:hover:ring-slate-500'}`}
                    >
                      {/* Entera, con su forma: un triple y un header no se confunden. */}
                      <span className="flex h-12 max-w-[8rem] items-center justify-center overflow-hidden">
                        <Miniatura imagenId={im.id} etiqueta="" entera perezosa className="max-h-12 max-w-[8rem]" />
                      </span>
                      {igual && (
                        <span className="text-xs leading-none text-slate-700 dark:text-slate-300">{t('calendario.revisar.mismaMedida')}</span>
                      )}
                    </button>
                  )
                })}
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
