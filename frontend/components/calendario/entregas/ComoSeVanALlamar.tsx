'use client'

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { primeras } from '@/lib/calendario/piezas'
import type { ArchivoNombrado } from '@/lib/calendario/nombres'
import { CAMPO, LINEA, TEXTO, TEXTO_SUAVE } from './ui'

/** Un archivo del envío en la lista: cómo se va a llamar, cómo llegó, lo
 *  escrito como SKU, la pieza elegida y las piezas que puede ser. */
export type FilaDeNombre = {
  clave: string
  original: string
  nombrado: ArchivoNombrado
  sku: string
  pieza: string | null
  /** Dos o más: «¿Qué pieza es?». */
  candidatas: string[]
}

/**
 * «Cómo se van a llamar» (02/12/2026, Ivan: «los nombres de los archivos deben
 * ser descriptivos realmente de lo que son esos banners (…) Hartos de que nos
 * manden con cualquier nombre»). Debajo de los archivos, mientras se arma el
 * envío: el nombre nuevo en negrita y, en gris, con el que llegó. Si la
 * tarjeta pide el SKU (Destacados), un campo por cada imagen, PDF o video, y
 * el nombre cambia mientras se escribe. Si una imagen mide lo que miden varias
 * piezas del pedido, «¿Qué pieza es?». Si no es de ninguna medida del pedido,
 * el aviso en ámbar (no frena). Con muchos, los primeros 6 y «Ver los otros N».
 *
 * Lo que se ve acá lo vuelve a calcular el servidor con sus propias medidas:
 * manda él (lib/calendario/nombres.ts).
 */
export function ComoSeVanALlamar({ filas, pideSku, ocupado, onSku, onPieza }: {
  filas: FilaDeNombre[]
  pideSku: boolean
  ocupado: boolean
  onSku: (clave: string, sku: string) => void
  onPieza: (clave: string, pieza: string | null) => void
}) {
  const { t } = useTranslation()
  const [todas, setTodas] = useState(false)
  if (filas.length === 0) return null
  const { vistas, resto } = todas ? { vistas: filas, resto: 0 } : primeras(filas)
  return (
    <div className={`mt-3 border-t pt-3 ${LINEA}`}>
      <p className={`text-sm font-semibold ${TEXTO}`}>{t('calendario.entrega.comoSeLlaman')}</p>
      <ul className="mt-1.5 space-y-3">
        {vistas.map(f => {
          const n = f.nombrado
          const llevaSku = pideSku && n.clase !== 'otro'
          return (
            <li key={f.clave} className="min-w-0">
              <p className={`break-words text-sm font-semibold leading-snug ${TEXTO}`}>{n.nombre}</p>
              {f.original !== n.nombre && (
                <p className={`break-words text-xs ${TEXTO_SUAVE}`}>{t('calendario.entrega.llegoComo', { nombre: f.original })}</p>
              )}
              {n.coincide === false && (
                <p className="mt-0.5 text-xs font-medium text-amber-800 dark:text-amber-300">{t('calendario.entrega.noCoincide')}</p>
              )}
              {(llevaSku || f.candidatas.length > 1) && (
                <div className="mt-1.5 flex flex-wrap items-start gap-2">
                  {llevaSku && (
                    <label className="block w-full sm:w-44">
                      <span className="sr-only">{t('calendario.entrega.skuDe', { nombre: n.nombre })}</span>
                      <input
                        value={f.sku}
                        onChange={e => onSku(f.clave, e.target.value)}
                        disabled={ocupado}
                        inputMode="numeric"
                        autoComplete="off"
                        maxLength={32}
                        placeholder={t('calendario.entrega.skuEjemplo')}
                        aria-label={t('calendario.entrega.skuDe', { nombre: n.nombre })}
                        aria-invalid={!!n.skuMalo || n.faltaSku}
                        className={CAMPO}
                      />
                      {n.skuMalo && <span className="mt-1 block text-xs text-red-700 dark:text-red-400">{n.skuMalo}</span>}
                    </label>
                  )}
                  {f.candidatas.length > 1 && (
                    <label className="block w-full sm:w-64">
                      <span className="sr-only">{t('calendario.entrega.quePiezaEs')}</span>
                      <select
                        value={f.candidatas.includes(f.pieza ?? '') ? f.pieza ?? '' : ''}
                        onChange={e => onPieza(f.clave, e.target.value || null)}
                        disabled={ocupado}
                        aria-label={`${t('calendario.entrega.quePiezaEs')} ${n.nombre}`}
                        className={CAMPO}
                      >
                        <option value="">{t('calendario.entrega.quePiezaEs')}</option>
                        {f.candidatas.map(c => <option key={c} value={c}>{c}</option>)}
                      </select>
                    </label>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ul>
      {resto > 0 && (
        <button
          type="button"
          onClick={() => setTodas(true)}
          className="mt-2 min-h-[44px] text-sm font-semibold text-brand-700 hover:underline dark:text-brand-300 sm:min-h-0"
        >
          {t('calendario.entrega.verLosOtros', { n: resto })}
        </button>
      )}
    </div>
  )
}
