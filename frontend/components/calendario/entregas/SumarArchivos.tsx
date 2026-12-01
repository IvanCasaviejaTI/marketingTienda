'use client'

import { useEffect, useRef, useState } from 'react'
import { ImagePlus, Loader2, X } from 'lucide-react'
import { toast } from 'sonner'
import { entregasApi } from '@/lib/api'
import { fechaDelEnvio, prepararImagen, type DetalleEntregas, type ImagenLista, type Version } from '@/lib/calendario/entregas'
import { piezasQueFaltan } from '@/lib/calendario/piezas'
import { Boton, CAJA, CAMPO, TEXTO, TEXTO_SUAVE } from './ui'

function detalleDeError(e: unknown): string | null {
  const detail = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof detail === 'string' ? detail : null
}

/**
 * Sumar archivos a lo que está esperando revisión, sin mandar otro envío
 * (25/11/2026, Ivan: "si solo les faltó algo, pueden sumarlo a la versión
 * actual sin generar una nueva"). Mientras nadie lo decidió y hasta el tope
 * de imágenes de un envío; si no entra, se manda otro. Lleva una nota corta
 * («faltaba el formato historia») que queda en los comentarios de la
 * tarjeta, y a quien revisa le llega el aviso.
 *
 * Desde el 26/11/2026, con las piezas de ui.tsx: una caja de borde fino (es
 * un formulario adentro de la ficha), los botones de siempre y sin el clip en
 * el título. Y sin números: el envío se nombra por su fecha.
 */
export function SumarArchivos({ detalle, version, onListo, onCancelar }: {
  detalle: DetalleEntregas
  version: Version
  onListo: () => void
  onCancelar: () => void
}) {
  const [imagenes, setImagenes] = useState<ImagenLista[]>([])
  const [preparando, setPreparando] = useState(0)
  const [nota, setNota] = useState('')
  const [subiendo, setSubiendo] = useState<number | null>(null)
  const galeriaRef = useRef<HTMLInputElement>(null)
  const lugar = detalle.limites.imagenes - version.imagenes.length - imagenes.length - preparando
  // Lo que no vino del pedido en ese envío (H-042 de la auditoría del
  // 25/11/2026: entregó una pieza de dos y no podía mandar la otra): a la
  // vista, y al sumar se mide de nuevo con lo que se suma.
  const faltaban = version.faltan ?? []
  const piezasQueFaltaban = (detalle.tarea.piezas ?? []).filter(p => faltaban.includes(p.nombre))

  // Las vistas previas (blob:) se sueltan al salir.
  const vistas = useRef<string[]>([])
  useEffect(() => () => { vistas.current.forEach(v => URL.revokeObjectURL(v)) }, [])

  async function agregar(archivos: FileList | null) {
    if (!archivos || archivos.length === 0) return
    const lista = Array.from(archivos)
    if (lista.length > lugar) {
      toast.error(lugar > 0
        ? `A ese envío le entran ${lugar} más: se tomaron las primeras. Si hace falta más, mandá otro envío.`
        : 'Ese envío ya está completo: mandá otro.')
    }
    const tomadas = lista.slice(0, Math.max(0, lugar))
    setPreparando(n => n + tomadas.length)
    for (const archivo of tomadas) {
      try {
        const preparada = await prepararImagen(archivo)
        vistas.current.push(preparada.vista)
        setImagenes(prev => [...prev, preparada])
      } catch (e) {
        toast.error(e instanceof Error ? e.message : `No se pudo preparar «${archivo.name}»`)
      } finally {
        setPreparando(n => n - 1)
      }
    }
  }

  // «26/11, 14:32»: el envío al que se suma (sin «versión 3»).
  const fecha = fechaDelEnvio(version.fecha)

  async function sumar() {
    if (imagenes.length === 0 || subiendo !== null) return
    const form = new FormData()
    form.append('nota', nota.trim())
    if (piezasQueFaltaban.length > 0) {
      // Las que siguen faltando con lo que se suma (las que ya no están en
      // el pedido quedan como estaban: no se pueden medir).
      const siguen = piezasQueFaltan(piezasQueFaltaban, imagenes.map(im => ({ ancho: im.ancho, alto: im.alto })))
      const sinMedir = faltaban.filter(n => !piezasQueFaltaban.some(p => p.nombre === n))
      form.append('faltan', JSON.stringify([...siguen.map(p => p.nombre), ...sinMedir]))
    }
    imagenes.forEach((im, i) => {
      form.append('imagenes', im.grande, `sumada-${i + 1}.jpg`)
      form.append('miniaturas', im.mini, `miniatura-${i + 1}.jpg`)
    })
    setSubiendo(0)
    try {
      const { data } = await entregasApi.sumarArchivos(version.id, form, f => setSubiendo(f))
      toast.success(`Sumaste ${data.sumadas === 1 ? '1 archivo' : `${data.sumadas} archivos`} al envío del ${fecha}: le avisamos a quien lo revisa.`)
      onListo()
    } catch (e) {
      toast.error(detalleDeError(e) ?? 'No se pudo sumar. Revisá la conexión y probá de nuevo: no se pierde nada.')
      setSubiendo(null)
    }
  }

  return (
    <section aria-labelledby="sumar-archivos" className={`max-w-3xl space-y-3 p-4 ${CAJA}`}>
      <div>
        <h3 id="sumar-archivos" className={`text-base font-semibold leading-snug ${TEXTO}`}>
          {fecha ? `Sumar archivos al envío del ${fecha}` : 'Sumar archivos a lo que mandaste'}
        </h3>
        <p className={`mt-0.5 text-sm ${TEXTO_SUAVE}`}>
          Para lo que faltó, sin mandar otro envío. Si cambia la pieza, mejor mandá otro envío.
        </p>
        {faltaban.length > 0 && (
          <p className="mt-1 text-sm text-slate-800 dark:text-slate-200">
            <span className="font-semibold">No vino en ese envío:</span> {faltaban.join(', ')}
          </p>
        )}
      </div>
      {imagenes.length + preparando > 0 && (
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
          {imagenes.map((im, i) => (
            <div key={im.vista} className={`relative aspect-square overflow-hidden bg-slate-50 dark:bg-slate-800 ${CAJA}`}>
              {/* eslint-disable-next-line @next/next/no-img-element -- vista previa local (blob:) */}
              <img src={im.vista} alt={`Para sumar ${i + 1}: ${im.nombre}`} className="h-full w-full object-contain" />
              <button
                type="button"
                onClick={() => setImagenes(prev => prev.filter((_, j) => j !== i))}
                disabled={subiendo !== null}
                aria-label={`Sacar ${im.nombre}`}
                className="absolute right-1.5 top-1.5 flex h-8 w-8 items-center justify-center rounded-sm bg-black/70 text-white transition-colors hover:bg-black/90"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          ))}
          {Array.from({ length: preparando }).map((_, i) => (
            <div key={`p${i}`} className="skeleton flex aspect-square items-center justify-center rounded-sm">
              <Loader2 className="h-5 w-5 animate-spin text-slate-500" />
            </div>
          ))}
        </div>
      )}
      {lugar > 0 ? (
        <>
          <Boton
            onClick={() => galeriaRef.current?.click()}
            disabled={subiendo !== null}
            icono={<ImagePlus className="h-4 w-4" aria-hidden />}
            className="w-full border-dashed"
          >
            Elegir imágenes <span className={`font-normal ${TEXTO_SUAVE}`}>(entran {lugar} más)</span>
          </Boton>
          <input ref={galeriaRef} type="file" accept="image/jpeg,image/png,image/webp,image/*" multiple className="hidden"
            data-testid="sumar-imagenes" onChange={e => { void agregar(e.target.files); e.target.value = '' }} />
        </>
      ) : imagenes.length === 0 && (
        <p className="text-sm text-slate-700 dark:text-slate-300">Ese envío ya tiene todas las imágenes que entran: mandá otro.</p>
      )}
      <label className="block">
        <span className="etiqueta-campo">Nota (opcional)</span>
        <input
          value={nota}
          onChange={e => setNota(e.target.value)}
          maxLength={1000}
          placeholder="Ej: faltaba el formato historia"
          className={CAMPO}
        />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <Boton onClick={onCancelar} disabled={subiendo !== null}>Cancelar</Boton>
        <Boton
          variante="primario"
          onClick={() => void sumar()}
          disabled={imagenes.length === 0 || preparando > 0}
          cargando={subiendo !== null}
          className="ml-auto"
        >
          {subiendo !== null
            ? `Subiendo… ${Math.round(subiendo * 100)}%`
            : imagenes.length > 1 ? `Sumar ${imagenes.length} archivos` : 'Sumar'}
        </Boton>
      </div>
    </section>
  )
}
