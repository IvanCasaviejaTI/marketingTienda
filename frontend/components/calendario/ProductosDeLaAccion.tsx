'use client'

import { useEffect, useId, useRef, useState } from 'react'
import { ChevronDown, FileSpreadsheet, Loader2, Search, Trash2, Upload } from 'lucide-react'
import { toast } from 'sonner'
import { productosDeLaAccionApi } from '@/lib/api'
import {
  PRODUCTOS_A_LA_VISTA, buscarProductos, precioDelProducto, problemaConElExcel, type ListaDeProductos,
} from '@/lib/calendario/productos'
import { Aviso, Boton } from './entregas/ui'

/**
 * Los productos de la acción (30/12/2026). Ivan: «subir ese Excel, con SKU,
 * descripción, precio de oferta y precio regular». Uno por acción: subir otro
 * reemplaza la lista. Quien no edita el calendario la ve; si no hay ninguna,
 * no ve nada. Si la lista no se pudo traer (una acción recién creada que
 * todavía se está guardando), quien edita igual la puede subir.
 */
export function ProductosDeLaAccion({ accionId, editable }: { accionId: string; editable: boolean }) {
  const [lista, setLista] = useState<ListaDeProductos | null | undefined>(undefined)
  const [subiendo, setSubiendo] = useState(false)
  const [sacando, setSacando] = useState(false)
  const [confirmando, setConfirmando] = useState(false)
  const [avisos, setAvisos] = useState<{ tono: 'atencion' | 'peligro'; textos: string[] } | null>(null)
  const [abierta, setAbierta] = useState(false)
  const [busqueda, setBusqueda] = useState('')
  const entrada = useRef<HTMLInputElement>(null)
  const idTabla = useId()

  useEffect(() => {
    let vivo = true
    productosDeLaAccionApi.ver(accionId)
      .then(({ data }) => { if (vivo) setLista(data.lista) })
      .catch(() => { if (vivo) setLista(null) })
    return () => { vivo = false }
  }, [accionId])

  const queFallo = (e: unknown, si_no: string) => {
    const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
    return typeof d === 'string' ? d : si_no
  }

  async function subir(archivo: File) {
    const problema = problemaConElExcel(archivo.name, archivo.size)
    if (problema) { setAvisos({ tono: 'peligro', textos: [problema] }); return }
    setSubiendo(true)
    setAvisos(null)
    try {
      const { data } = await productosDeLaAccionApi.subir(accionId, archivo)
      setLista(data.lista)
      setAvisos(data.avisos.length ? { tono: 'atencion', textos: data.avisos } : null)
      toast.success(data.lista.cantidad === 1 ? 'Se cargó un producto.' : `Se cargaron ${data.lista.cantidad.toLocaleString('es-UY')} productos.`)
    } catch (e) {
      setAvisos({ tono: 'peligro', textos: [queFallo(e, 'No se pudo subir. Probá de nuevo.')] })
    } finally {
      setSubiendo(false)
    }
  }

  async function sacar() {
    setSacando(true)
    try {
      await productosDeLaAccionApi.sacar(accionId)
      setLista(null)
      setAvisos(null)
      setAbierta(false)
      toast.success('Se sacó la lista de productos.')
    } catch (e) {
      toast.error(queFallo(e, 'No se pudo sacar. Probá de nuevo.'))
    } finally {
      setSacando(false)
      setConfirmando(false)
    }
  }

  if (lista === undefined || (lista === null && !editable)) return null
  const encontrados = lista && abierta ? buscarProductos(lista.productos, busqueda) : []
  const aLaVista = encontrados.slice(0, PRODUCTOS_A_LA_VISTA)
  return (
    <section className="mt-8 border-t border-slate-200 pt-5 dark:border-slate-800" aria-label="Productos de la acción">
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <h3 className="text-base font-bold text-slate-900 dark:text-slate-100">Productos de la acción</h3>
        {lista && <span className="text-sm tabular-nums text-slate-600 dark:text-slate-400">{lista.cantidad.toLocaleString('es-UY')}</span>}
      </div>
      {lista && (
        <div className="mt-2 flex min-h-[48px] items-center gap-2.5">
          <FileSpreadsheet className="h-5 w-5 shrink-0 text-emerald-700 dark:text-emerald-300" aria-hidden />
          <span className="min-w-0 flex-1 text-sm">
            <span className="block truncate font-semibold text-slate-900 dark:text-slate-100" title={lista.archivo}>{lista.archivo}</span>
            <span className="block text-xs text-slate-600 dark:text-slate-400">
              {lista.subidoPor ? `${lista.subidoPor}, ` : ''}{new Date(lista.subidoAt).toLocaleDateString('es-UY')}
            </span>
          </span>
          {editable && (confirmando ? (
            <Boton variante="peligro" autoFocus onClick={() => void sacar()} cargando={sacando}
                   onBlur={() => { if (!sacando) setConfirmando(false) }} className="shrink-0">
              {sacando ? 'Sacando…' : 'Sí, sacar'}
            </Boton>
          ) : (
            <button type="button" onClick={() => setConfirmando(true)} aria-label="Sacar la lista de productos" title="Sacar la lista"
                    className="boton-icono shrink-0 rounded">
              <Trash2 className="h-4 w-4" />
            </button>
          ))}
        </div>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        {lista && (
          <Boton variante="secundario" onClick={() => setAbierta(a => !a)} aria-expanded={abierta} aria-controls={idTabla}
                 icono={<ChevronDown className={`h-4 w-4 transition-transform ${abierta ? 'rotate-180' : ''}`} aria-hidden />}>
            {abierta ? 'Cerrar la lista' : 'Ver la lista'}
          </Boton>
        )}
        {editable && (
          <>
            <input ref={entrada} type="file" accept=".xlsx" className="sr-only" tabIndex={-1} aria-hidden
                   onChange={e => { const a = e.target.files?.[0]; e.target.value = ''; if (a) void subir(a) }} />
            <Boton variante="secundario" onClick={() => entrada.current?.click()} disabled={subiendo}
                   icono={subiendo ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : <Upload className="h-4 w-4" aria-hidden />}>
              {subiendo ? 'Leyendo el Excel…' : lista ? 'Reemplazar' : 'Subir el Excel de productos'}
            </Boton>
          </>
        )}
      </div>
      {avisos?.textos.map(a => <div key={a} className="mt-2"><Aviso tono={avisos.tono} role="alert">{a}</Aviso></div>)}
      {!lista && (
        <p className="mt-2 text-[13px] leading-relaxed text-slate-600 dark:text-slate-400">
          Con las columnas SKU, Descripción, Precio de oferta y Precio regular. Sirve para saber después qué parte de lo que
          compró un cliente eran productos de esta acción: que los compró, no que los haya comprado por ella.
        </p>
      )}
      {lista && abierta && (
        <div id={idTabla} className="mt-3">
          {lista.cantidad > 10 && (
            <label className="mb-2 flex min-h-[44px] items-center gap-2 rounded-xl border border-slate-300 px-3 dark:border-slate-700">
              <Search className="h-4 w-4 shrink-0 text-slate-500" aria-hidden />
              <span className="sr-only">Buscar un producto</span>
              <input value={busqueda} onChange={e => setBusqueda(e.target.value)} placeholder="Buscar por SKU o descripción"
                     className="min-w-0 flex-1 bg-transparent text-sm text-slate-900 outline-none placeholder:text-slate-500 dark:text-slate-100" />
            </label>
          )}
          <div className="max-h-80 overflow-auto rounded-xl border border-slate-300 dark:border-slate-700" tabIndex={0} role="region" aria-label="Lista de productos">
            <table className="w-full text-left text-sm">
              <thead className="sticky top-0 bg-slate-100 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                <tr>
                  <th scope="col" className="px-3 py-2 font-semibold">SKU</th>
                  <th scope="col" className="px-3 py-2 font-semibold">Descripción</th>
                  <th scope="col" className="px-3 py-2 text-right font-semibold">Oferta</th>
                  <th scope="col" className="px-3 py-2 text-right font-semibold">Regular</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                {aLaVista.map(p => (
                  <tr key={p.sku} className="text-slate-800 dark:text-slate-200">
                    <td className="px-3 py-1.5 tabular-nums">{p.sku}</td>
                    <td className="px-3 py-1.5">{p.descripcion || '—'}</td>
                    <td className="whitespace-nowrap px-3 py-1.5 text-right font-semibold tabular-nums">{precioDelProducto(p.oferta)}</td>
                    <td className="whitespace-nowrap px-3 py-1.5 text-right tabular-nums">{precioDelProducto(p.regular)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {encontrados.length === 0 && <p className="mt-2 text-sm text-slate-600 dark:text-slate-400">Ningún producto con ese texto.</p>}
          {encontrados.length > aLaVista.length && (
            <p className="mt-2 text-xs text-slate-600 dark:text-slate-400">
              Se ven los primeros {PRODUCTOS_A_LA_VISTA} de {encontrados.length.toLocaleString('es-UY')}: buscá para encontrar otro.
            </p>
          )}
        </div>
      )}
    </section>
  )
}
