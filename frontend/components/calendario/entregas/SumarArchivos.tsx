'use client'

import { useEffect, useRef, useState } from 'react'
import { ImagePlus, Loader2, X } from 'lucide-react'
import { toast } from 'sonner'
import { useTranslation } from 'react-i18next'
import { entregasApi } from '@/lib/api'
import {
  datosDelOriginal, fechaDelEnvio, prepararImagen, type DetalleEntregas, type ImagenLista, type Version,
} from '@/lib/calendario/entregas'
import { revisarEnvio } from '@/lib/calendario/nombres'
import { revisarConNomenclatura } from '@/lib/calendario/nomenclatura'
import { useNomenclatura } from '@/store/nomenclatura'
import { piezasQueFaltan } from '@/lib/calendario/piezas'
import { avisoDeOriginales, originalesQueViajan } from '@/lib/calendario/aprobados'
import { pesoDelFormulario } from '@/lib/calendario/zip'
import { ComoSeVanALlamar, type FilaDeNombre } from './ComoSeVanALlamar'
import { Aviso, Boton, CAJA, CAMPO, TEXTO, TEXTO_SUAVE } from './ui'

/** Lo que se suma, con el SKU escrito y la pieza elegida (02/12/2026). */
type ParaSumar = ImagenLista & { sku?: string; pieza?: string | null }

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
 *
 * Desde el 02/12/2026 lo que se suma también se nombra («Header (web)
 * 1920x416.png»), sin repetir los nombres que ya tiene el envío, y si la
 * tarjeta pide el SKU (Destacados), cada imagen lo lleva: sin él no se suma.
 *
 * Desde el 31/12/2026, con la nomenclatura, como al mandar a aprobar
 * (FormularioEntrega): la que no dice qué pieza es no se suma así.
 */
export function SumarArchivos({ detalle, version, onListo, onCancelar }: {
  detalle: DetalleEntregas
  version: Version
  onListo: () => void
  onCancelar: () => void
}) {
  const { t } = useTranslation()
  const [imagenes, setImagenes] = useState<ParaSumar[]>([])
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

  // Cómo se va a llamar lo que se suma (02/12/2026): sin repetir los nombres
  // del envío ni quitarle a lo de antes su pieza. Un servidor de antes no
  // manda la base: no se nombra.
  const pideSku = !!detalle.pideSku
  const nombreBase = detalle.tarea.nombreBase
  const yaEstan = version.archivos ?? []
  const paraNombrar = imagenes.map(im => ({
    clave: im.vista, origen: 'suelta' as const, nombre: im.nombre,
    medidas: im.ancho > 0 && im.alto > 0 ? { ancho: im.ancho, alto: im.alto } : null,
    ext: im.ext ?? null, sku: im.sku ?? '', pieza: im.pieza ?? null, peso: im.peso ?? null,
  }))
  const ocupados = yaEstan.map(a => a.nombre)
  const cubiertas = yaEstan.flatMap(a => (a.pieza ? [a.pieza] : []))
  // Con la nomenclatura (31/12/2026), si el servidor la manda.
  const contextoNom = detalle.tarea.nomenclatura ?? null
  const { tabla: tablaNom, error: errorNom } = useNomenclatura()
  const revisionNom = contextoNom && tablaNom && nombreBase != null
    ? revisarConNomenclatura(paraNombrar, detalle.tarea.piezas ?? [], nombreBase, pideSku, tablaNom, contextoNom, ocupados,
      cubiertas)
    : null
  const esperandoNom = !!contextoNom && !tablaNom && !errorNom
  const revision = !revisionNom && nombreBase != null
    ? revisarEnvio(paraNombrar, detalle.tarea.piezas ?? [], nombreBase, pideSku, ocupados, cubiertas)
    : null
  const nombrados = revisionNom?.nombrados ?? revision?.nombrados ?? null
  const contados = revisionNom ?? revision
  const filasDeNombres: FilaDeNombre[] = nombrados
    ? paraNombrar.map((a, k) => ({
      clave: a.clave, original: a.nombre, nombrado: nombrados[k], sku: a.sku, pieza: a.pieza,
      candidatas: revision?.candidatas[k] ?? [],
    }))
    : []
  const nombreDe = new Map(filasDeNombres.map(f => [f.clave, f.nombrado.nombre]))
  const motivo: string | null =
    contados && contados.skuMalos > 0
      ? (contados.skuMalos === 1 ? t('calendario.entrega.skuMaloUno') : t('calendario.entrega.skuMaloVarios', { n: contados.skuMalos }))
      : contados && contados.faltanSku > 0
        ? (contados.faltanSku === 1 ? t('calendario.entrega.faltaSkuUno') : t('calendario.entrega.faltaSkuVarios', { n: contados.faltanSku }))
        : revisionNom && revisionNom.faltanPieza > 0
          ? (revisionNom.faltanPieza === 1 ? t('calendario.entrega.faltaPiezaUno')
            : t('calendario.entrega.faltaPiezaVarios', { n: revisionNom.faltanPieza }))
          : esperandoNom && paraNombrar.length > 0 ? t('calendario.entrega.revisandoNombres')
            : revision && revision.sinElegir.length > 0 ? t('calendario.entrega.elegiPieza', { medidas: revision.sinElegir.join(', ') })
              : null
  const cambiar = (clave: string, cambios: Partial<ParaSumar>) =>
    setImagenes(prev => prev.map(im => (im.vista === clave ? { ...im, ...cambios } : im)))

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
  // Lo que va sin el original (01/01/2027, pesa más de 25 MB): se dice antes de sumar.
  const avisoSinOriginal = avisoDeOriginales(imagenes, originalesQueViajan(
    imagenes, imagenes.reduce((n, im) => n + im.grande.size + im.mini.size + (im.cabecera?.size ?? 0), 0)))

  async function sumar() {
    if (imagenes.length === 0 || subiendo !== null || motivo) return
    const form = new FormData()
    form.append('nota', nota.trim())
    // Lo que sabe la pantalla de cada imagen (02/12/2026): como al mandar a aprobar.
    form.append('archivos', JSON.stringify(imagenes.map((im, i) => ({
      parte: i, nombre: im.nombre.slice(0, 255), ...(im.ancho > 0 && im.alto > 0 ? { ancho: im.ancho, alto: im.alto } : {}),
      sku: im.sku || undefined, pieza: im.pieza || undefined, ...datosDelOriginal(im),
    }))))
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
      form.append('cabeceras', im.cabecera ?? new Blob([]), im.cabecera ? `cabecera-${i + 1}` : `sin-cabecera-${i + 1}`)
    })
    // El original de cada una (01/01/2027, lo aprobado al Drive), como al mandar a aprobar.
    const viajan = originalesQueViajan(imagenes, pesoDelFormulario(form))
    imagenes.forEach((im, i) => {
      const original = viajan[i] ? im.original : null
      form.append('originales', original ?? new Blob([]), original ? `original-${i + 1}` : `sin-original-${i + 1}`)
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
      {pideSku && <Aviso tono="atencion">{t('calendario.entrega.conSku')}</Aviso>}
      {imagenes.length + preparando > 0 && (
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-4">
          {imagenes.map((im, i) => {
            const nombre = nombreDe.get(im.vista)
            return (
              <div key={im.vista} className="min-w-0">
                <div className={`relative aspect-square overflow-hidden bg-slate-50 dark:bg-slate-800 ${CAJA}`}>
                  {/* eslint-disable-next-line @next/next/no-img-element -- vista previa local (blob:) */}
                  <img src={im.vista} alt={`Para sumar ${i + 1}: ${nombre ?? im.nombre}`} className="h-full w-full object-contain" />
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
                {nombre && <p className={`mt-1 truncate text-xs ${TEXTO_SUAVE}`} title={nombre}>{nombre}</p>}
              </div>
            )
          })}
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
      <ComoSeVanALlamar
        filas={filasDeNombres} pideSku={pideSku} ocupado={subiendo !== null}
        onSku={(clave, sku) => cambiar(clave, { sku })} onPieza={(clave, pieza) => cambiar(clave, { pieza })}
        opciones={revisionNom?.opciones}
      />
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
      {motivo && imagenes.length > 0 && preparando === 0 && (
        <p role="status" className="text-sm font-medium text-amber-800 dark:text-amber-300">{motivo}</p>
      )}
      {avisoSinOriginal && preparando === 0 && <p className={`text-sm ${TEXTO_SUAVE}`}>{avisoSinOriginal}</p>}
      <div className="flex flex-wrap items-center gap-2">
        <Boton onClick={onCancelar} disabled={subiendo !== null}>Cancelar</Boton>
        <Boton
          variante="primario"
          onClick={() => void sumar()}
          disabled={imagenes.length === 0 || preparando > 0 || !!motivo}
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
