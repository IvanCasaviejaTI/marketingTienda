'use client'
// Los precios de tu sección, por cadena, cada semana (pizarra del Escuadrón,
// tarjetas 3 y 4). Del catálogo de la competencia que arma el scrapeo de los
// lunes: arriba, cada cadena con cuánto cambiaron sus precios semana a semana;
// tocando una, sus productos con el precio de cada semana y el link. Una sección
// de una cadena se puede poner al día a mitad de semana (en segundo plano: solo
// esos productos, con el código o el link que guardó el lunes). El servidor:
// backend/app/services/catalogo_competencia.py.
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { ChevronLeft, ChevronRight, ExternalLink, RefreshCw, Search } from 'lucide-react'
import { miCompetenciaApi } from '@/lib/api'
import { extractErrorDetail } from '@/lib/errors'
import {
  cuandoDicho, diaCorto, haciaDonde, precioDicho, seccionDicha, seccionesParaElegir, signoDeMoneda, variacionDicha,
  type CadenaDeLaSeccion, type OrdenDeProductos, type PreciosDeLaSeccion, type ProductosDeLaSeccion, type SemanaDeCadena,
} from '@/lib/mi-competencia'

const SELECT = 'h-9 rounded-lg border border-slate-200 bg-white pl-2.5 pr-8 text-sm text-slate-900 transition hover:border-slate-300 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/25 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100'
const TONO = {
  sube: 'text-rose-700 dark:text-rose-300',
  baja: 'text-emerald-700 dark:text-emerald-300',
  igual: 'text-slate-700 dark:text-slate-300',
  sin: 'text-slate-400 dark:text-slate-500',
} as const
const FLECHA = { sube: '▲ ', baja: '▼ ', igual: '', sin: '' } as const
/** Cada cuánto se mira cómo va la puesta al día. */
const MIRAR_CADA_MS = 5000

export default function PreciosDeTuSeccion({ ejemplo, secciones }: {
  ejemplo: boolean
  /** Las 14 secciones de Tienda (de /mi-competencia/opciones). */
  secciones: string[]
}) {
  const { t } = useTranslation()
  const [seccion, setSeccion] = useState<string | null>(null)
  const [datos, setDatos] = useState<PreciosDeLaSeccion | null>(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [cadena, setCadena] = useState<string | null>(null)
  const pedido = useRef(0)

  const traer = useCallback((elegida: string | null) => {
    const este = ++pedido.current
    Promise.resolve()
      .then(() => {
        setCargando(true)
        setError(null)
        return miCompetenciaApi.precios({ ...(elegida ? { seccion: elegida } : {}), ejemplo })
      })
      .then(({ data }) => {
        if (este !== pedido.current) return
        setDatos(data)
        setSeccion(data.seccion)
        // La cadena abierta sigue abierta si la sección nueva también la tiene.
        setCadena((c) => (c && data.cadenas.some((x) => x.cadena === c) ? c : null))
      })
      .catch((e) => {
        if (este === pedido.current) setError(extractErrorDetail(e, t('preciosSeccion.noSePudo', 'No pude traer los precios. Probá de nuevo en un rato.')))
      })
      .finally(() => { if (este === pedido.current) setCargando(false) })
  }, [ejemplo, t])

  // Al cambiar entre «Lo mío» y «El ejemplo», de nuevo con la sección por defecto de cada uno.
  useEffect(() => { traer(null) }, [traer])

  const elegirSeccion = (s: string) => {
    setSeccion(s)
    setCadena(null)
    traer(s)
  }

  // Mientras se pone al día una sección, se mira cada 5 segundos; al terminar, se avisa y se trae de nuevo.
  const enCurso = datos?.en_curso ?? null
  useEffect(() => {
    if (!enCurso) return
    const id = setInterval(() => {
      miCompetenciaApi.comoVaLaPuestaAlDia().then(({ data }) => {
        if (data.en_curso) return
        clearInterval(id)
        const u = data.ultimo
        if (u?.ok) {
          toast.success(t('preciosSeccion.terminoAlDia', '{{seccion}} de {{cadena}}, al día: {{n}} con precio de {{total}}.', {
            seccion: seccionDicha(u.seccion), cadena: u.cadena, n: u.con_precio ?? 0, total: u.pedidos ?? 0,
          }))
        } else if (u) {
          toast.error(t('preciosSeccion.noTerminoAlDia', 'No se pudo poner al día {{seccion}} de {{cadena}}. Probá de nuevo más tarde.', {
            seccion: seccionDicha(u.seccion), cadena: u.cadena,
          }))
        }
        traer(seccion)
      }).catch(() => undefined)
    }, MIRAR_CADA_MS)
    return () => clearInterval(id)
  }, [enCurso, seccion, traer, t])

  const ponerAlDia = (c: CadenaDeLaSeccion) => {
    if (!seccion) return
    miCompetenciaApi.ponerAlDia(seccion, c.cadena)
      .then(({ data }) => {
        toast(t('preciosSeccion.poniendo', 'Poniendo al día {{seccion}} de {{cadena}}. Te aviso acá cuando termine.', {
          seccion: seccionDicha(seccion), cadena: c.cadena,
        }))
        setDatos((d) => (d ? { ...d, en_curso: data.en_curso } : d))
      })
      .catch((e) => toast.error(extractErrorDetail(e, t('preciosSeccion.noSePudoPedir', 'No se pudo pedir. Probá de nuevo en un rato.'))))
  }

  // Sin las opciones (no llegaron), al menos la que se está mirando.
  const opciones = useMemo(
    () => seccionesParaElegir(datos?.tuyas ?? [], secciones.length ? secciones : datos ? [datos.seccion] : []),
    [datos, secciones])
  const elegida = datos?.cadenas.find((c) => c.cadena === cadena) ?? null

  return (
    <section aria-labelledby="precios-de-tu-seccion" className="space-y-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <h2 id="precios-de-tu-seccion" className="text-base font-semibold text-slate-900 dark:text-slate-100">
            {t('preciosSeccion.titulo', 'Los precios de tu sección')}
          </h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">
            {datos?.fecha
              ? t('preciosSeccion.bajada', 'Por cadena, semana a semana, con el precio de su web. Último lunes: {{dia}}.', { dia: diaCorto(datos.fecha) })
              : t('preciosSeccion.bajadaSinFecha', 'Por cadena, semana a semana, con el precio de su web.')}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
            {t('preciosSeccion.seccion', 'Sección')}
            <select value={seccion ?? ''} onChange={(e) => elegirSeccion(e.target.value)} className={SELECT} disabled={!datos}>
              {opciones.tuyas.length > 0 && (
                <optgroup label={t('preciosSeccion.lasTuyas', 'Las tuyas')}>
                  {opciones.tuyas.map((s) => <option key={s} value={s}>{seccionDicha(s)}</option>)}
                </optgroup>
              )}
              <optgroup label={t('preciosSeccion.todas', 'Todas')}>
                {opciones.otras.map((s) => <option key={s} value={s}>{seccionDicha(s)}</option>)}
              </optgroup>
            </select>
          </label>
          <button type="button" onClick={() => traer(seccion)} disabled={cargando} aria-label={t('preciosSeccion.actualizar', 'Actualizar')}
            title={t('preciosSeccion.actualizar', 'Actualizar')}
            className="flex h-11 w-11 items-center justify-center rounded-lg border border-slate-200 bg-white text-slate-600 transition hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800 sm:h-9 sm:w-9">
            <RefreshCw size={15} className={cargando ? 'animate-spin motion-reduce:animate-none' : ''} aria-hidden />
          </button>
        </div>
      </div>

      {enCurso && (
        <p role="status" className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-sm text-sky-900 dark:border-sky-500/30 dark:bg-sky-500/10 dark:text-sky-100">
          {t('preciosSeccion.enCurso', 'Poniendo al día {{seccion}} de {{cadena}} (empezó a las {{hora}}). Tarda unos minutos.', {
            seccion: seccionDicha(enCurso.seccion), cadena: enCurso.cadena, hora: cuandoDicho(enCurso.inicio).slice(-5),
          })}
        </p>
      )}

      {error ? (
        <div className="rounded-xl border border-slate-200 bg-white p-6 text-center dark:border-slate-700 dark:bg-slate-900">
          <p className="text-sm text-slate-700 dark:text-slate-300">{error}</p>
          <button type="button" onClick={() => traer(seccion)} className="btn-secondary mx-auto mt-3">{t('preciosSeccion.reintentar', 'Probar de nuevo')}</button>
        </div>
      ) : !datos ? (
        <div aria-hidden className="h-48 animate-pulse rounded-xl bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
      ) : datos.sin_catalogo ? (
        <p className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
          {t('preciosSeccion.sinCatalogo', 'Todavía no hay precios por sección: se arman con el scrapeo de los lunes, de madrugada.')}
        </p>
      ) : datos.cadenas.length === 0 ? (
        <p className="rounded-xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300">
          {t('preciosSeccion.sinCadenas', 'Ninguna cadena tiene productos de {{seccion}} esta semana.', { seccion: seccionDicha(datos.seccion) })}
        </p>
      ) : (
        <>
          <TablaDeCadenas datos={datos} elegida={cadena} enCurso={!!enCurso}
            onElegir={(c) => setCadena((ya) => (ya === c ? null : c))} onPonerAlDia={ponerAlDia} />
          <p className="text-xs text-slate-600 dark:text-slate-400">
            {t('preciosSeccion.comoSeLee', 'Cada semana: cuánto cambiaron en promedio los precios de los mismos productos contra la semana anterior (▲ subieron, ▼ bajaron). Tocá una cadena para ver sus productos.')}
          </p>
          {elegida && seccion && (
            <ProductosDeLaCadena key={`${seccion}|${elegida.cadena}|${elegida.al_dia?.hecho ?? ''}`}
              seccion={seccion} cadena={elegida} onCerrar={() => setCadena(null)} />
          )}
        </>
      )}
    </section>
  )
}

function CeldaDeSemana({ s }: { s: SemanaDeCadena | null }) {
  const { t } = useTranslation()
  if (!s) return <span className={TONO.sin}>—</span>
  const lado = haciaDonde(s.variacion)
  const detalle = s.comparados == null
    ? t('preciosSeccion.sinAnterior', '{{n}} productos (sin semana anterior para comparar)', { n: s.productos })
    : t('preciosSeccion.detalleSemana', 'Subieron {{subieron}} · bajaron {{bajaron}} de {{comparados}} comparados', {
      subieron: s.subieron ?? 0, bajaron: s.bajaron ?? 0, comparados: s.comparados,
    })
  return (
    <span className={`whitespace-nowrap font-medium tabular-nums ${TONO[lado]}`} title={detalle}>
      {FLECHA[lado]}{variacionDicha(s.variacion)}
      <span className="sr-only"> · {detalle}</span>
    </span>
  )
}

function TablaDeCadenas({ datos, elegida, enCurso, onElegir, onPonerAlDia }: {
  datos: PreciosDeLaSeccion
  elegida: string | null
  enCurso: boolean
  onElegir: (cadena: string) => void
  onPonerAlDia: (c: CadenaDeLaSeccion) => void
}) {
  const { t } = useTranslation()
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900">
      <table className="w-full min-w-[40rem] text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs font-medium text-slate-600 dark:border-slate-700 dark:text-slate-400">
            <th scope="col" className="px-3 py-2">{t('preciosSeccion.cadena', 'Cadena')}</th>
            <th scope="col" className="px-3 py-2 text-right">{t('preciosSeccion.productos', 'Productos')}</th>
            {datos.semanas.map((f) => (
              <th key={f} scope="col" className="px-3 py-2 text-right">{diaCorto(f)}</th>
            ))}
            <th scope="col" className="px-3 py-2">{t('preciosSeccion.aMitadDeSemana', 'A mitad de semana')}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
          {datos.cadenas.map((c) => {
            const ultima = c.semanas[c.semanas.length - 1]
            const abierta = elegida === c.cadena
            return (
              <tr key={c.cadena} className={abierta ? 'bg-brand-50/60 dark:bg-brand-500/10' : 'hover:bg-slate-50 dark:hover:bg-slate-800/60'}>
                <th scope="row" className="px-3 py-2 text-left font-normal">
                  <button type="button" onClick={() => onElegir(c.cadena)} aria-expanded={abierta}
                    className="min-h-[44px] text-left sm:min-h-0">
                    <span className="font-medium text-slate-900 underline-offset-2 hover:underline dark:text-slate-100">{c.cadena}</span>
                    {c.es_tuya && <span className="ml-1.5 rounded bg-slate-100 px-1.5 py-0.5 text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">{t('preciosSeccion.tuya', 'tuya')}</span>}
                    {c.sucursal && <span className="block text-xs text-slate-500 dark:text-slate-400">{c.sucursal}</span>}
                  </button>
                </th>
                <td className="px-3 py-2 text-right tabular-nums text-slate-800 dark:text-slate-200">
                  {ultima ? ultima.productos.toLocaleString('es-UY') : '—'}
                  {ultima && ultima.sin_stock > 0 && (
                    <span className="block text-xs text-slate-500 dark:text-slate-400">
                      {t('preciosSeccion.sinStock', '{{n}} sin stock', { n: ultima.sin_stock.toLocaleString('es-UY') })}
                    </span>
                  )}
                </td>
                {c.semanas.map((s, i) => (
                  <td key={datos.semanas[i]} className="px-3 py-2 text-right"><CeldaDeSemana s={s} /></td>
                ))}
                <td className="px-3 py-2 text-xs text-slate-600 dark:text-slate-400">
                  {c.al_dia && (
                    <span className="block">{t('preciosSeccion.puestoAlDia', 'Al día el {{cuando}}', { cuando: cuandoDicho(c.al_dia.hecho) })}</span>
                  )}
                  {!c.se_pone_al_dia ? (
                    <span>{t('preciosSeccion.soloLunes', 'Solo los lunes')}</span>
                  ) : datos.puede_poner_al_dia ? (
                    <button type="button" onClick={() => onPonerAlDia(c)} disabled={enCurso}
                      className="min-h-[36px] font-medium text-brand-700 hover:underline disabled:cursor-not-allowed disabled:opacity-50 dark:text-brand-300">
                      {t('preciosSeccion.ponerAlDia', 'Poner al día')}
                    </button>
                  ) : null}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function ProductosDeLaCadena({ seccion, cadena, onCerrar }: {
  seccion: string
  cadena: CadenaDeLaSeccion
  onCerrar: () => void
}) {
  const { t } = useTranslation()
  const [q, setQ] = useState('')
  const [busqueda, setBusqueda] = useState('')
  const [orden, setOrden] = useState<OrdenDeProductos>('cambio')
  const [pagina, setPagina] = useState(1)
  const [datos, setDatos] = useState<ProductosDeLaSeccion | null>(null)
  const [error, setError] = useState<string | null>(null)
  const pedido = useRef(0)

  // La búsqueda sale un momento después de dejar de escribir.
  useEffect(() => {
    const id = setTimeout(() => { setBusqueda(q.trim()); setPagina(1) }, 300)
    return () => clearTimeout(id)
  }, [q])

  useEffect(() => {
    const este = ++pedido.current
    miCompetenciaApi.productosDeLaSeccion({ seccion, cadena: cadena.cadena, q: busqueda || undefined, orden, pagina })
      .then(({ data }) => { if (este === pedido.current) { setDatos(data); setError(null) } })
      .catch((e) => { if (este === pedido.current) setError(extractErrorDetail(e, t('preciosSeccion.noSePudoProductos', 'No pude traer los productos. Probá de nuevo.'))) })
  }, [seccion, cadena.cadena, busqueda, orden, pagina, t])

  const disponible = (d: string) => (d === 'no'
    ? t('preciosSeccion.disponibleNo', 'Sin stock')
    : d === 'si' ? t('preciosSeccion.disponibleSi', 'Sí') : d === 'no aparece' ? t('preciosSeccion.noAparece', 'Ya no aparece') : t('preciosSeccion.disponibleSinDato', 'Sin dato'))

  return (
    <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-700 dark:bg-slate-900 sm:p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          {t('preciosSeccion.productosDe', '{{seccion}} en {{cadena}}', { seccion: seccionDicha(seccion), cadena: cadena.cadena })}
          {datos && <span className="ml-2 font-normal text-slate-600 dark:text-slate-400">{t('preciosSeccion.nProductos', '{{n}} productos', { n: datos.total.toLocaleString('es-UY') })}</span>}
        </h3>
        <button type="button" onClick={onCerrar} className="text-sm font-medium text-brand-700 hover:underline dark:text-brand-300">
          {t('preciosSeccion.cerrar', 'Cerrar')}
        </button>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <label className="relative min-w-[12rem] flex-1">
          <span className="sr-only">{t('preciosSeccion.buscar', 'Buscar')}</span>
          <Search size={15} className="pointer-events-none absolute left-2.5 top-1/2 -translate-y-1/2 text-slate-400" aria-hidden />
          <input type="search" value={q} onChange={(e) => setQ(e.target.value)} maxLength={80}
            placeholder={t('preciosSeccion.buscarPlaceholder', 'Buscar por nombre, marca o código')}
            className="h-9 w-full rounded-lg border border-slate-200 bg-white pl-8 pr-2 text-sm text-slate-900 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/25 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-100" />
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-600 dark:text-slate-400">
          {t('preciosSeccion.ordenar', 'Ordenar')}
          <select value={orden} onChange={(e) => { setOrden(e.target.value as OrdenDeProductos); setPagina(1) }} className={SELECT}>
            <option value="cambio">{t('preciosSeccion.ordenCambio', 'Lo que más cambió')}</option>
            <option value="nombre">{t('preciosSeccion.ordenNombre', 'Por nombre')}</option>
            <option value="precio">{t('preciosSeccion.ordenPrecio', 'Más baratos primero')}</option>
          </select>
        </label>
      </div>

      {error ? (
        <p className="text-sm text-slate-700 dark:text-slate-300">{error}</p>
      ) : !datos ? (
        <div aria-hidden className="h-40 animate-pulse rounded-lg bg-slate-100 motion-reduce:animate-none dark:bg-slate-800" />
      ) : datos.productos.length === 0 ? (
        <p className="text-sm text-slate-700 dark:text-slate-300">{t('preciosSeccion.ningunProducto', 'Ningún producto así.')}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[44rem] text-sm">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs font-medium text-slate-600 dark:border-slate-700 dark:text-slate-400">
                <th scope="col" className="py-2 pr-3">{t('preciosSeccion.producto', 'Producto')}</th>
                {datos.semanas.map((f) => <th key={f} scope="col" className="px-2 py-2 text-right">{diaCorto(f)}</th>)}
                <th scope="col" className="px-2 py-2 text-right">{t('preciosSeccion.cambio', 'Cambio')}</th>
                {cadena.al_dia && <th scope="col" className="px-2 py-2 text-right">{t('preciosSeccion.hoy', 'Al día')}</th>}
                <th scope="col" className="px-2 py-2">{t('preciosSeccion.disponible', 'Disponible')}</th>
                <th scope="col" className="py-2 pl-2"><span className="sr-only">{t('preciosSeccion.link', 'Link')}</span></th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {datos.productos.map((p) => {
                const signo = signoDeMoneda(p.moneda)
                const lado = haciaDonde(p.cambio)
                return (
                  <tr key={p.codigo}>
                    <td className="py-2 pr-3">
                      <span className="block text-slate-900 dark:text-slate-100">{p.nombre}</span>
                      <span className="block text-xs text-slate-500 dark:text-slate-400">
                        {[p.marca, p.subseccion, `${t('preciosSeccion.codigo', 'código')} ${p.codigo}`].filter(Boolean).join(' · ')}
                      </span>
                    </td>
                    {datos.semanas.map((f, i) => (
                      <td key={f} className={`whitespace-nowrap px-2 py-2 text-right tabular-nums ${i === 0 ? 'font-medium text-slate-900 dark:text-slate-100' : 'text-slate-600 dark:text-slate-400'}`}>
                        {p.precios[i] != null ? precioDicho(signo, p.precios[i]) : '—'}
                      </td>
                    ))}
                    <td className={`whitespace-nowrap px-2 py-2 text-right tabular-nums ${TONO[lado]}`}>
                      {FLECHA[lado]}{variacionDicha(p.cambio)}
                    </td>
                    {cadena.al_dia && (
                      <td className="whitespace-nowrap px-2 py-2 text-right tabular-nums text-slate-900 dark:text-slate-100"
                        title={p.al_dia ? cuandoDicho(p.al_dia.hecho) : undefined}>
                        {p.al_dia ? (p.al_dia.precio != null ? precioDicho(signoDeMoneda(p.al_dia.moneda), p.al_dia.precio) : disponible(p.al_dia.disponible)) : '—'}
                      </td>
                    )}
                    <td className="whitespace-nowrap px-2 py-2 text-slate-700 dark:text-slate-300">{disponible(p.al_dia?.disponible ?? p.disponible)}</td>
                    <td className="py-2 pl-2">
                      {p.link && (
                        <a href={p.link} target="_blank" rel="noopener noreferrer"
                          className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
                          aria-label={t('preciosSeccion.verEnLaWeb', 'Ver «{{nombre}}» en la web de {{cadena}}', { nombre: p.nombre, cadena: cadena.cadena })}>
                          <ExternalLink size={15} aria-hidden />
                        </a>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}

      {datos && datos.paginas > 1 && (
        <div className="flex items-center justify-end gap-2 text-sm text-slate-600 dark:text-slate-400">
          <button type="button" onClick={() => setPagina((n) => Math.max(1, n - 1))} disabled={datos.pagina <= 1}
            aria-label={t('preciosSeccion.anterior', 'Anterior')}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 disabled:opacity-40 dark:border-slate-700">
            <ChevronLeft size={16} aria-hidden />
          </button>
          <span>{t('preciosSeccion.pagina', 'Página {{n}} de {{total}}', { n: datos.pagina, total: datos.paginas })}</span>
          <button type="button" onClick={() => setPagina((n) => Math.min(datos.paginas, n + 1))} disabled={datos.pagina >= datos.paginas}
            aria-label={t('preciosSeccion.siguiente', 'Siguiente')}
            className="flex h-9 w-9 items-center justify-center rounded-lg border border-slate-200 disabled:opacity-40 dark:border-slate-700">
            <ChevronRight size={16} aria-hidden />
          </button>
        </div>
      )}
    </div>
  )
}
