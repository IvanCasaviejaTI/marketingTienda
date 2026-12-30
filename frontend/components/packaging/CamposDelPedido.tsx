'use client'

import type { ReactNode } from 'react'
import { ClipboardList, Package } from 'lucide-react'
import { Bloque } from '@/components/calendario/entregas/ui'
import {
  TIPO_TRABAJO_LABEL, conMarca, manualesDisponibles, textoEtapaInicial, type DatosDelPedido, type TipoTrabajoPackaging,
} from '@/lib/packaging'
import { ManualDelPedido } from './ManualDeMarca'

const CAJA_DE_CAMPO = 'rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-500/15 disabled:bg-slate-50 disabled:text-slate-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:disabled:bg-slate-900'
const CAMPO = `mt-1.5 block w-full ${CAJA_DE_CAMPO}`
const ETIQUETA = 'block text-sm font-medium text-slate-700 dark:text-slate-200'
const OBLIGATORIO = <span className="text-red-600 dark:text-red-400" aria-hidden> *</span>

/** Una opción como una caja que se elige (manual, octógonos): las dos de una fila miden lo mismo que un campo. */
function claseDeOpcion(elegida: boolean): string {
  return `flex min-h-[42px] items-center gap-2.5 whitespace-nowrap rounded-lg border px-3 text-sm font-medium transition ${
    elegida
      ? 'border-brand-500 bg-brand-50 text-brand-900 ring-1 ring-inset ring-brand-500 dark:bg-brand-500/15 dark:text-brand-100'
      : 'border-slate-300 bg-white text-slate-700 hover:border-slate-400 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200 dark:hover:bg-slate-900'
  }`
}

/**
 * Los campos de un pedido de Packaging, en dos recuadros como los de la ficha
 * de las tarjetas (Bloque): lo del pedido y la información del producto.
 * Todo va en una rejilla de dos columnas parejas, así cada fila queda alineada
 * (Ivan, 06/12/2026, del formulario de antes: «no es simétrico»). Lo usan
 * «Pedido» y «Editar» en la ficha del pedido.
 *
 * 29/12/2026, quien coordina Packaging: la marca va aparte del producto, en
 * texto libre («lo escribo yo, no me des opciones»), y el manual premium
 * aparece solo cuando la marca es TI («solo TI tiene manual premium»). El
 * troquel y los legales llevan, debajo del texto, sus archivos (`archivosTroquel`,
 * `archivosLegales`): nada es obligatorio.
 *
 * 30/12/2026: debajo del manual elegido, el enlace al manual de marca si está
 * cargado (ManualDelPedido).
 */
export function CamposDelPedido({
  datos, onCambiar, idPrefijo = 'pedido', conEtapaInicial = false, archivosTroquel, archivosLegales,
}: {
  datos: DatosDelPedido
  onCambiar: (datos: DatosDelPedido) => void
  /** Para que los ids no se repitan si hay dos formularios en la pantalla. */
  idPrefijo?: string
  /** En «Nuevo pedido»: debajo del tipo de trabajo, en qué etapa arranca. Al editar no (no se mueve solo). */
  conEtapaInicial?: boolean
  /** Lo que va debajo del texto del troquel y de los legales: los archivos para adjuntar. */
  archivosTroquel?: ReactNode
  archivosLegales?: ReactNode
}) {
  const poner = <K extends keyof DatosDelPedido>(campo: K, valor: DatosDelPedido[K]) => onCambiar({ ...datos, [campo]: valor })
  const manuales = manualesDisponibles(datos.marca, datos.manual)
  const etapaInicial = conEtapaInicial ? textoEtapaInicial(datos.tipo_trabajo) : null
  return (
    <div className="space-y-5">
      <Bloque titulo="Datos del pedido" tono="pedido" icono={<ClipboardList />}>
        <div className="grid gap-x-4 gap-y-5 sm:grid-cols-2">
          <label className={ETIQUETA}>
            Marca{OBLIGATORIO}
            <input className={CAMPO} value={datos.marca} onChange={e => onCambiar(conMarca(datos, e.target.value))} maxLength={80} required
              autoComplete="off" placeholder="Ej: TI, VDS" />
          </label>
          <label className={ETIQUETA}>
            Producto{OBLIGATORIO}
            <input className={CAMPO} value={datos.producto} onChange={e => poner('producto', e.target.value)} maxLength={180} required
              placeholder="Ej: Galletitas de chocolate 200 g" />
          </label>

          <label className={ETIQUETA}>
            Tipo de trabajo{OBLIGATORIO}
            <select className={CAMPO} value={datos.tipo_trabajo} required
              onChange={e => poner('tipo_trabajo', e.target.value as TipoTrabajoPackaging | '')}>
              <option value="" disabled>Elegí una opción</option>
              {Object.entries(TIPO_TRABAJO_LABEL).map(([valor, nombre]) => <option key={valor} value={valor}>{nombre}</option>)}
            </select>
            {etapaInicial && <span className="mt-1.5 block text-xs font-normal text-slate-600 dark:text-slate-400">{etapaInicial}</span>}
          </label>
          <fieldset>
            <legend className={ETIQUETA}>Manual de marca{OBLIGATORIO}</legend>
            <div className="mt-1.5 flex gap-2">
              {manuales.map(opcion => (
                <label key={opcion} className={`${claseDeOpcion(datos.manual === opcion)} flex-1 cursor-pointer`}>
                  <input type="radio" name={`${idPrefijo}-manual`} value={opcion} checked={datos.manual === opcion} required
                    onChange={() => poner('manual', opcion)} className="h-4 w-4 accent-brand-600" />
                  Manual {opcion === 'basico' ? 'básico' : 'premium'}
                </label>
              ))}
            </div>
            {/* El manual elegido, para abrirlo (si está cargado); quien coordina lo sube desde acá. */}
            <ManualDelPedido marca={datos.marca} manual={datos.manual} />
          </fieldset>

          {datos.tipo_trabajo === 'otros' && (
            <label className={`${ETIQUETA} sm:col-span-2`}>
              ¿Qué trabajo necesitás?{OBLIGATORIO}
              <textarea className={CAMPO} rows={3} maxLength={3000} required value={datos.detalle_trabajo}
                onChange={e => poner('detalle_trabajo', e.target.value)} />
            </label>
          )}
        </div>
      </Bloque>

      <Bloque titulo="Información del producto" cuenta="se puede completar después" tono="archivos" icono={<Package />}>
        <div className="grid gap-x-4 gap-y-5 sm:grid-cols-2">
          <div className="min-w-0">
            <label className={ETIQUETA}>
              Troquel (molde) o enlace al archivo
              <textarea className={CAMPO} rows={3} maxLength={3000} value={datos.troquel} onChange={e => poner('troquel', e.target.value)}
                placeholder="El enlace al archivo o una referencia. También podés adjuntarlo." />
            </label>
            {archivosTroquel}
          </div>
          <div className="min-w-0">
            <label className={ETIQUETA}>
              Información legal
              <textarea className={CAMPO} rows={3} maxLength={5000} value={datos.legales} onChange={e => poner('legales', e.target.value)}
                placeholder="Lo que tiene que decir el envase. También podés adjuntar el archivo." />
            </label>
            {archivosLegales}
          </div>

          <fieldset>
            <legend className={ETIQUETA}>Octógonos</legend>
            <div className="mt-1.5 flex gap-2">
              <button type="button" aria-pressed={!datos.tiene_octogonos}
                onClick={() => onCambiar({ ...datos, tiene_octogonos: false, cantidad_octogonos: '' })}
                className={`${claseDeOpcion(!datos.tiene_octogonos)} flex-1 justify-center`}>
                No tiene
              </button>
              <button type="button" aria-pressed={datos.tiene_octogonos}
                onClick={() => poner('tiene_octogonos', true)}
                className={`${claseDeOpcion(datos.tiene_octogonos)} flex-1 justify-center`}>
                Tiene
              </button>
              {datos.tiene_octogonos && (
                <input
                  className={`${CAJA_DE_CAMPO} w-24 shrink-0 text-center`}
                  type="number" min={1} step={1} required inputMode="numeric"
                  aria-label="Cuántos octógonos" placeholder="Cuántos"
                  value={datos.cantidad_octogonos} onChange={e => poner('cantidad_octogonos', e.target.value)}
                />
              )}
            </div>
          </fieldset>
          <label className={ETIQUETA}>
            Código EAN
            <input className={CAMPO} value={datos.codigo_ean} onChange={e => poner('codigo_ean', e.target.value)} maxLength={32}
              inputMode="numeric" placeholder="Ej: 7730000000017" />
          </label>

          <label className={`${ETIQUETA} sm:col-span-2`}>
            Referencias, competencia y lineamientos de diseño
            <textarea className={CAMPO} rows={4} maxLength={5000} value={datos.referencias} onChange={e => poner('referencias', e.target.value)}
              placeholder="Qué referencias o pautas tiene que tener en cuenta el equipo." />
          </label>
        </div>
      </Bloque>
    </div>
  )
}
