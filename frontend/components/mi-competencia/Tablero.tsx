'use client'

import { useTranslation } from 'react-i18next'
import type { Filtro, ResumenDelDia } from '@/lib/mi-competencia'

/**
 * Lo de arriba de los carruseles (Ivan, 15/12/2026: «aprovechá el espacio de
 * arriba… info, KPIs, métricas»): las cifras del día, que se tocan para ver
 * solo eso, y cuántas campañas hay por cadena y por sección.
 */
export function Cifras({ resumen, delDia, cadena, filtro, onFiltro, onRebaja, dia = null }: {
  resumen: ResumenDelDia
  /** Todas las campañas del día, también las de fuera de lo suyo. */
  delDia: number
  /** La cadena elegida: las cifras son solo de ella. */
  cadena: string | null
  filtro: Filtro
  onFiltro: (f: Filtro) => void
  onRebaja: (clave: string) => void
  /** El día de la corrida («26/12») si no es la de hoy; null si es de hoy. */
  dia?: string | null
}) {
  const { t } = useTranslation()
  const r = resumen
  const alternar = (f: Filtro) => onFiltro(filtro === f ? 'todas' : f)
  // Con una corrida vieja no se dice «hoy» (H-160): se dice de qué día son.
  const paraVos = dia
    ? (cadena ? t('miCompetencia.kpiEnCadenaElDia', '{{cadena}} el {{dia}}', { cadena, dia })
      : t('miCompetencia.kpiParaVosElDia', 'Para vos el {{dia}}', { dia }))
    : (cadena ? t('miCompetencia.kpiEnCadena', '{{cadena}} hoy', { cadena }) : t('miCompetencia.kpiParaVos', 'Para vos hoy'))
  return (
    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-5">
      <Cifra etiqueta={paraVos} valor={r.total}
        bajada={cadena ? t('miCompetencia.kpiDeLaCadena', 'campañas de esta cadena')
          : delDia > r.total ? t('miCompetencia.kpiDeTotal', 'de {{n}} campañas del día', { n: delDia }) : t('miCompetencia.kpiTodas', 'todas las del día')}
        activo={filtro === 'todas'} onClick={() => onFiltro('todas')} />
      <Cifra etiqueta={dia ? t('miCompetencia.kpiNuevasElDia', 'Nuevas el {{dia}}', { dia }) : t('miCompetencia.kpiNuevas', 'Nuevas hoy')} valor={r.nuevas}
        bajada={dia ? t('miCompetencia.kpiNuevasBajadaElDia', 'no estaban el día anterior') : t('miCompetencia.kpiNuevasBajada', 'no estaban ayer')}
        activo={filtro === 'nuevas'} onClick={() => alternar('nuevas')} />
      <Cifra etiqueta={t('miCompetencia.kpiFuertes', 'Fuertes')} valor={r.fuertes}
        bajada={t('miCompetencia.kpiFuertesBajada', 'por lugar, banco y descuento')}
        activo={filtro === 'fuertes'} onClick={() => alternar('fuertes')} />
      <Cifra etiqueta={t('miCompetencia.kpiPronto', 'Terminan en 3 días')} valor={r.pronto}
        bajada={t('miCompetencia.kpiProntoBajada', 'hoy, mañana o pasado')}
        activo={filtro === 'pronto'} onClick={() => alternar('pronto')} />
      {r.mayorRebaja ? (
        <Cifra etiqueta={t('miCompetencia.kpiRebaja', 'Mayor rebaja')} valor={`-${r.mayorRebaja.pct}%`}
          bajada={`${r.mayorRebaja.cadena} · ${r.mayorRebaja.producto}`}
          onClick={() => onRebaja(r.mayorRebaja!.clave)} />
      ) : (
        <Cifra etiqueta={t('miCompetencia.kpiRebaja', 'Mayor rebaja')} valor="—"
          bajada={t('miCompetencia.kpiSinRebaja', 'ningún producto con precio de antes')} />
      )}
    </div>
  )
}

function Cifra({ etiqueta, valor, bajada, activo, onClick }: {
  etiqueta: string
  valor: number | string
  bajada?: string
  activo?: boolean
  onClick?: () => void
}) {
  const contenido = (
    <>
      <span className="block text-xs font-medium text-slate-600 dark:text-slate-400">{etiqueta}</span>
      <span className="mt-1 block text-2xl font-semibold tabular-nums tracking-tight text-slate-900 dark:text-slate-50">
        {typeof valor === 'number' ? valor.toLocaleString('es-UY') : valor}
      </span>
      {bajada && <span className="mt-0.5 block truncate text-xs text-slate-500 dark:text-slate-400" title={bajada}>{bajada}</span>}
    </>
  )
  const base = 'min-w-0 rounded-xl border bg-white px-4 py-3 text-left dark:bg-slate-900'
  if (!onClick) return <div className={`${base} border-slate-200 dark:border-slate-700`}>{contenido}</div>
  return (
    <button type="button" onClick={onClick} aria-pressed={activo === undefined ? undefined : activo}
      className={`${base} transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 ${
        activo
          ? 'border-slate-900 shadow-[inset_0_0_0_1px_theme(colors.slate.900)] dark:border-slate-100 dark:shadow-[inset_0_0_0_1px_theme(colors.slate.100)]'
          : 'border-slate-200 hover:border-slate-400 dark:border-slate-700 dark:hover:border-slate-500'
      }`}>
      {contenido}
    </button>
  )
}

/**
 * Una lista con barras, de mayor a menor (una sola serie, un solo color).
 * Si se pasa `onElegir`, cada renglón se toca (la cadena lleva a su fila).
 */
export function Ranking({ titulo, filas, tope = 6, elegido = null, onElegir }: {
  titulo: string
  filas: { nombre: string; n: number }[]
  tope?: number
  /** El renglón elegido (la cadena que se está viendo sola). */
  elegido?: string | null
  onElegir?: (nombre: string) => void
}) {
  const { t } = useTranslation()
  const max = Math.max(1, ...filas.map(f => f.n))
  // La elegida se ve aunque no esté entre las primeras.
  const primeras = filas.slice(0, tope)
  const extra = elegido && !primeras.some(f => f.nombre === elegido) ? filas.find(f => f.nombre === elegido) : undefined
  const vistas = extra ? [...primeras, extra] : primeras
  return (
    <section className="min-w-0 rounded-xl border border-slate-200 bg-white px-4 py-3 dark:border-slate-700 dark:bg-slate-900">
      <h3 className="text-xs font-medium text-slate-600 dark:text-slate-400">{titulo}</h3>
      {vistas.length === 0 ? (
        <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">{t('miCompetencia.sinDatos', 'Sin datos')}</p>
      ) : (
        <ul className="mt-2 space-y-1">
          {vistas.map(f => {
            const fila = (
              <>
                <span className="truncate text-slate-700 dark:text-slate-300">{f.nombre}</span>
                <span className="h-2 rounded-full bg-slate-100 dark:bg-slate-800">
                  <span className="block h-2 rounded-full bg-brand-500 dark:bg-brand-400" style={{ width: `${Math.max(4, (f.n / max) * 100)}%` }} />
                </span>
                <span className="text-right tabular-nums text-slate-600 dark:text-slate-400">{f.n}</span>
              </>
            )
            const grilla = 'grid grid-cols-[minmax(0,8rem)_minmax(0,1fr)_2.25rem] items-center gap-3 rounded-md py-1 text-xs'
            return (
              <li key={f.nombre} title={t('miCompetencia.nCampanas', '{{nombre}}: {{n}} campañas', { nombre: f.nombre, n: f.n })}>
                {onElegir ? (
                  <button type="button" onClick={() => onElegir(f.nombre)} aria-pressed={elegido === f.nombre}
                    className={`${grilla} -mx-1.5 w-[calc(100%+0.75rem)] px-1.5 text-left transition ${
                      elegido === f.nombre ? 'bg-slate-100 font-semibold dark:bg-slate-800' : 'hover:bg-slate-50 dark:hover:bg-slate-800'
                    }`}>{fila}</button>
                ) : (
                  <div className={grilla}>{fila}</div>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {filas.length > vistas.length && (
        <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
          {t('miCompetencia.yMas', 'y {{n}} más', { n: filas.length - vistas.length })}
          {onElegir && ` · ${t('miCompetencia.todasEnElFiltro', 'todas en «Cadena», abajo')}`}
        </p>
      )}
    </section>
  )
}
