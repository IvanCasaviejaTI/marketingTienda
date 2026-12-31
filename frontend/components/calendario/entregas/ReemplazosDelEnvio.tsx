'use client'

/**
 * Al volver a mandar después de una revisión imagen por imagen (31/12/2026,
 * Ivan: «La agencia no toca los 2 aprobados, cambia los otros 2 y sube los
 * correctos»): lo aprobado ya queda (no hace falta mandarlo) y, de cada uno que
 * necesita cambios, qué archivo nuevo lo reemplaza. La plataforma lo sugiere
 * por la pieza (o la medida), como lo hace el servidor; se puede cambiar. Así
 * cada pieza guarda su historia.
 *
 * Va aparte del formulario (FormularioEntrega solo le pasa los archivos y
 * manda `reemplaza` en cada renglón de `archivos`), para no pisar lo que se
 * está cambiando ahí.
 */

import { Check } from 'lucide-react'
import { NINGUNO, reemplazosSugeridos, type ArchivoDelConjunto } from '@/lib/calendario/veredictos'
import { nombreDeArchivo } from './PorImagen'
import { Seccion, TEXTO, TEXTO_SUAVE } from './ui'

export type NuevoParaReemplazar = {
  clave: string; nombre: string; pieza: string | null; sku?: string | null
  ancho?: number | null; alto?: number | null; clase?: string | null
}

/** Lo que eligió la persona en «Qué va en este envío»: {clave del nuevo: id
 *  del de antes, o NINGUNO}. Elegir para `deAntesId` el nuevo `claveNueva`
 *  ('' = «Todavía no va»: lo que hoy lo reemplaza queda sin reemplazar nada). */
export function elegirReemplazo(
  elegidos: Record<string, string>, quedan: Record<string, string>, deAntesId: string, claveNueva: string,
): Record<string, string> {
  const nuevo = Object.fromEntries(Object.entries(elegidos).filter(([clave, de]) => de !== deAntesId && clave !== claveNueva))
  if (claveNueva) nuevo[claveNueva] = deAntesId
  else for (const [clave, de] of Object.entries(quedan)) if (de === deAntesId) nuevo[clave] = NINGUNO
  return nuevo
}

/** {clave del archivo nuevo: id del de antes que reemplaza}, con lo sugerido y lo elegido. */
export function reemplazosDelEnvio(
  nuevos: readonly NuevoParaReemplazar[],
  deAntes: { esperan: readonly ArchivoDelConjunto[]; aprobados: readonly ArchivoDelConjunto[] },
  elegidos: Record<string, string>,
): Record<string, string> {
  const porLugar: Record<number, string> = {}
  nuevos.forEach((n, i) => { if (elegidos[n.clave]) porLugar[i] = elegidos[n.clave] })
  const sugeridos = reemplazosSugeridos(nuevos, deAntes, porLugar)
  const salida: Record<string, string> = {}
  nuevos.forEach((n, i) => { if (sugeridos[i]) salida[n.clave] = sugeridos[i] as string })
  return salida
}

export function ReemplazosDelEnvio({ deAntes, nuevos, elegidos, onElegir }: {
  deAntes: { esperan: readonly ArchivoDelConjunto[]; aprobados: readonly ArchivoDelConjunto[] }
  nuevos: readonly NuevoParaReemplazar[]
  /** Lo que eligió la persona: {clave del nuevo: id del de antes}. */
  elegidos: Record<string, string>
  /** Lo nuevo de lo elegido (ver `elegirReemplazo`). */
  onElegir: (elegidos: Record<string, string>) => void
}) {
  const quedan = reemplazosDelEnvio(nuevos, deAntes, elegidos)
  const nuevoDe = (id: string) => Object.entries(quedan).find(([, de]) => de === id)?.[0] ?? ''
  return (
    <Seccion nivel={4} titulo="Qué va en este envío" bajada="Mandá solo lo que tenía cambios: lo aprobado ya queda y no se vuelve a revisar.">
      {deAntes.esperan.length > 0 && (
        <ul className="space-y-2">
          {deAntes.esperan.map(a => {
            const elegido = nuevoDe(a.id)
            return (
              <li key={a.id} className="grid gap-1 sm:grid-cols-[minmax(0,1fr)_16rem] sm:items-center sm:gap-3">
                <span className="min-w-0 text-sm">
                  <span className={`block break-words font-semibold ${TEXTO}`}>{nombreDeArchivo(a)}</span>
                  <span className="text-xs text-red-700 dark:text-red-400">Necesita cambios</span>
                </span>
                <label className="block">
                  <span className="sr-only">Qué archivo nuevo reemplaza a {nombreDeArchivo(a)}</span>
                  <select value={elegido} onChange={e => onElegir(elegirReemplazo(elegidos, quedan, a.id, e.target.value))}
                    className="campo rounded text-sm">
                    <option value="">{nuevos.length ? 'Todavía no va' : 'Elegí los archivos arriba'}</option>
                    {nuevos.map(n => <option key={n.clave} value={n.clave}>Lo reemplaza: {n.nombre}</option>)}
                  </select>
                </label>
              </li>
            )
          })}
        </ul>
      )}
      {deAntes.aprobados.length > 0 && (
        <div className={deAntes.esperan.length ? 'mt-3' : ''}>
          <p className={`text-xs font-semibold ${TEXTO_SUAVE}`}>Ya aprobados (no hace falta mandarlos)</p>
          <ul className="mt-1 space-y-0.5 text-sm">
            {deAntes.aprobados.map(a => {
              const loVuelveAMandar = !!nuevoDe(a.id)
              return (
                <li key={a.id} className="flex items-start gap-2">
                  <Check className="mt-0.5 h-4 w-4 shrink-0 text-green-700 dark:text-green-400" strokeWidth={2.5} aria-hidden />
                  <span className={`min-w-0 break-words ${TEXTO}`}>
                    {nombreDeArchivo(a)}
                    {loVuelveAMandar && (
                      <span className="ml-1 text-xs text-amber-800 dark:text-amber-300">
                        · lo estás volviendo a mandar: vuelve a revisión
                      </span>
                    )}
                  </span>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </Seccion>
  )
}
