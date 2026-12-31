'use client'

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Check } from 'lucide-react'
import { primeras } from '@/lib/calendario/piezas'
import type { ArchivoNombrado } from '@/lib/calendario/nombres'
import type { ArchivoConNomenclatura, OpcionDePieza } from '@/lib/calendario/nomenclatura'
import { CAMPO, LINEA, TEXTO, TEXTO_SUAVE, claseDeBoton } from './ui'
import { BotonNomenclatura } from './GuiaNomenclatura'

/** Un archivo del envío en la lista: cómo se va a llamar, cómo llegó, lo
 *  escrito como SKU, la pieza elegida y las piezas que puede ser. */
export type FilaDeNombre = {
  clave: string
  original: string
  /** Con la nomenclatura (31/12/2026), trae además su código y su control. */
  nombrado: ArchivoNombrado | ArchivoConNomenclatura
  sku: string
  pieza: string | null
  /** Dos o más: «¿Qué pieza es?» (sin la nomenclatura: un servidor de antes). */
  candidatas: string[]
}

const conNomenclatura = (n: FilaDeNombre['nombrado']): n is ArchivoConNomenclatura => 'faltaPieza' in n

/**
 * «Cómo se van a llamar» (02/12/2026, Ivan: «los nombres de los archivos deben
 * ser descriptivos realmente de lo que son esos banners (…) Hartos de que nos
 * manden con cualquier nombre»). Debajo de los archivos, mientras se arma el
 * envío: el nombre nuevo en negrita y, en gris, con el que llegó. Si la
 * tarjeta pide el SKU (Destacados), un campo por cada imagen, PDF o video, y
 * el nombre cambia mientras se escribe. Con muchos, los primeros 6 y «Ver los
 * otros N».
 *
 * Con la nomenclatura (31/12/2026, Ivan: «que la sigan sí o sí»; `opciones`):
 * cada archivo dice si su nombre la sigue y, si no, por qué; si mide distinto
 * de lo que dice su nombre o va en otro formato, lo dice en palabras (no
 * frena). El que no dice qué pieza es no se manda así: «¿Qué pieza es?» con
 * todas las piezas de la tarjeta (primero lo pedido) y la plataforma le pone
 * el nombre. «Usar las que sugiere la medida» elige de una la de cada uno que
 * la medida deja saber. Esos van arriba de la lista.
 *
 * Lo que se ve acá lo vuelve a calcular el servidor con sus propias medidas:
 * manda él (lib/calendario/nombres.ts y nomenclatura.ts).
 */
export function ComoSeVanALlamar({ filas, pideSku, ocupado, onSku, onPieza, opciones }: {
  filas: FilaDeNombre[]
  pideSku: boolean
  ocupado: boolean
  onSku: (clave: string, sku: string) => void
  onPieza: (clave: string, pieza: string | null) => void
  /** Las piezas para elegir con la nomenclatura; sin esto, como antes. */
  opciones?: OpcionDePieza[]
}) {
  const { t } = useTranslation()
  const [todas, setTodas] = useState(false)
  if (filas.length === 0) return null
  // Con la nomenclatura, primero lo que no se puede mandar así y lo que tiene
  // algo para mirar (en su orden): es lo que hay que tocar.
  const peso = (f: FilaDeNombre) => {
    const n = f.nombrado
    if (!conNomenclatura(n)) return 2
    return n.faltaPieza ? 0 : n.nomenclatura && !n.nomenclatura.ok ? 1 : 2
  }
  const ordenadas = opciones ? [...filas].sort((a, b) => peso(a) - peso(b)) : filas
  const { vistas, resto } = todas ? { vistas: ordenadas, resto: 0 } : primeras(ordenadas)
  const sugeribles = opciones
    ? filas.filter(f => conNomenclatura(f.nombrado) && f.nombrado.faltaPieza && f.nombrado.sugerida)
    : []
  const grupos = opciones ? [...new Set(opciones.map(o => o.grupo))] : []
  return (
    <div className={`mt-3 border-t pt-3 ${LINEA}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3">
        <p className={`text-sm font-semibold ${TEXTO}`}>{t('calendario.entrega.comoSeLlaman')}</p>
        {opciones && <BotonNomenclatura como="link" />}
      </div>
      {sugeribles.length > 0 && (
        <button
          type="button"
          onClick={() => sugeribles.forEach(f => onPieza(f.clave, (f.nombrado as ArchivoConNomenclatura).sugerida))}
          disabled={ocupado}
          className={claseDeBoton('link', '-ml-2')}
        >
          {sugeribles.length === 1
            ? t('calendario.entrega.usarSugeridaUna')
            : t('calendario.entrega.usarSugeridasVarias', { n: sugeribles.length })}
        </button>
      )}
      <ul className="mt-1.5 space-y-3">
        {vistas.map(f => {
          const n = f.nombrado
          const nom = conNomenclatura(n) ? n : null
          const llevaSku = pideSku && n.clase !== 'otro'
          // Con la nomenclatura se elige la pieza del que no la sigue (también
          // para cambiar la elegida); sin ella, solo si mide lo de varias.
          const elige = nom ? nom.nomenclatura != null && !nom.nomenclatura.seguia : f.candidatas.length > 1
          return (
            <li key={f.clave} className="min-w-0">
              <p className={`break-words text-sm font-semibold leading-snug ${TEXTO}`}>{n.nombre}</p>
              {f.original !== n.nombre && (
                <p className={`break-words text-xs ${TEXTO_SUAVE}`}>{t('calendario.entrega.llegoComo', { nombre: f.original })}</p>
              )}
              {nom ? <ControlDelNombre archivo={nom} /> : n.coincide === false && (
                <p className="mt-0.5 text-xs font-medium text-amber-800 dark:text-amber-300">{t('calendario.entrega.noCoincide')}</p>
              )}
              {(llevaSku || elige) && (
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
                  {elige && nom && opciones ? (
                    <label className="block w-full sm:w-80">
                      <span className="sr-only">{t('calendario.entrega.quePiezaEs')}</span>
                      <select
                        value={nom.codigo ?? ''}
                        onChange={e => onPieza(f.clave, e.target.value || null)}
                        disabled={ocupado}
                        aria-label={`${t('calendario.entrega.quePiezaEs')} ${f.original}`}
                        aria-invalid={nom.faltaPieza}
                        className={CAMPO}
                      >
                        <option value="">{t('calendario.entrega.quePiezaEs')}</option>
                        {grupos.map(g => (
                          <optgroup key={g} label={g}>
                            {opciones.filter(o => o.grupo === g).map(o => (
                              <option key={o.codigo} value={o.codigo}>
                                {o.codigo} · {o.nombre}{o.codigo === nom.sugerida ? ` · ${t('calendario.entrega.segunLaMedida')}` : ''}
                              </option>
                            ))}
                          </optgroup>
                        ))}
                      </select>
                    </label>
                  ) : elige && (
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

/** Lo que dice la nomenclatura de un archivo, en palabras y en su color:
 *  rojo lo que no deja mandar, ámbar lo que conviene mirar, verde si está bien. */
function ControlDelNombre({ archivo }: { archivo: ArchivoConNomenclatura }) {
  const { t } = useTranslation()
  if (!archivo.nomenclatura) return null
  const conMayuscula = (texto: string) => texto.charAt(0).toUpperCase() + texto.slice(1)
  if (archivo.faltaPieza) {
    return (
      <p className="mt-0.5 text-xs font-medium text-red-700 dark:text-red-400">
        {t('calendario.entrega.noSigue', { porque: archivo.errorDelNombre ?? '' })}
      </p>
    )
  }
  return (
    <>
      {archivo.errorDelNombre ? (
        <p className="mt-0.5 text-xs font-medium text-amber-800 dark:text-amber-300">
          {t('calendario.entrega.renombrada', { porque: archivo.errorDelNombre })}
        </p>
      ) : archivo.avisos.length === 0 && (
        <p className="mt-0.5 flex items-center gap-1 text-xs font-medium text-emerald-700 dark:text-emerald-400">
          <Check className="h-3.5 w-3.5" aria-hidden /> {t('calendario.entrega.sigue')}
        </p>
      )}
      {archivo.avisos.map(a => (
        <p key={a} className="mt-0.5 text-xs font-medium text-amber-800 dark:text-amber-300">{conMayuscula(a)}</p>
      ))}
    </>
  )
}
