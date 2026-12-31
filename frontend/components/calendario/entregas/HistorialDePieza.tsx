'use client'

/**
 * La historia de una pieza (31/12/2026, Ivan: «La plataforma mantiene el
 * histórico: con el botoncito de un reloj, dentro de esa imagen, veo el
 * histórico de esa imagen»). Cada vez que se mandó, del primero al último,
 * con la fecha, quién la mandó, cómo quedó (y quién lo dijo), sus marcas y lo
 * que se le escribió. «En secuencia» las muestra una abajo de la otra; «Lado
 * a lado», dos para comparar (de entrada, las dos últimas que se mandaron).
 * Lo que siguió aprobado sin volver a mandarse va en una línea. Nada se borra.
 *
 * Va encima de la tarjeta o de la revisión: el Esc la cierra solo a ella
 * (`data-encima-de-la-tarjeta`, ver VistaEntregas) y el foco vuelve a donde
 * estaba (useDialogo).
 */

import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { History, X } from 'lucide-react'
import { entregasApi } from '@/lib/api'
import { fechaDelEnvio } from '@/lib/calendario/entregas'
import {
  comoQuedoLaEntrada, paraCompararDeEntrada, vecesQueSeMando, type EntradaDelHistorial, type HistorialDeArchivo,
} from '@/lib/calendario/veredictos'
import { useDialogo } from '../useDialogo'
import { ImagenConMarcas, type Pin } from './ImagenConMarcas'
import { nombreDeArchivo } from './PorImagen'
import { Aviso, Boton, Indicador, LINEA, NumeroDeMarca, TEXTO, TEXTO_SUAVE, type TonoDeIndicador } from './ui'

const TONO: Record<ReturnType<typeof comoQuedoLaEntrada>['tono'], TonoDeIndicador> = {
  aprobada: 'verde', siguio: 'verde', cambios: 'rojo', reemplazada: 'gris', 'sin-revisar': 'gris',
}

function pinesDe(e: EntradaDelHistorial, imagenId: string): Pin[] {
  return e.marcas.filter(m => m.imagenId === imagenId).map(m => ({
    clave: m.id, numero: m.numero, x: m.x, y: m.y, texto: m.texto, tono: 'cambio' as const,
  }))
}

export function HistorialDePieza({ archivoId, onCerrar, cargarHistoria = entregasApi.historialDeArchivo }: {
  archivoId: string
  onCerrar: () => void
  /** De dónde sale (la API; en las pruebas, otra cosa). */
  cargarHistoria?: (id: string) => Promise<{ data: HistorialDeArchivo }>
}) {
  const caja = useRef<HTMLDivElement>(null)
  const cerrarRef = useRef<HTMLButtonElement>(null)
  useDialogo(true, caja, cerrarRef)
  const [historia, setHistoria] = useState<HistorialDeArchivo | null>(null)
  const [error, setError] = useState(false)
  const [modo, setModo] = useState<'secuencia' | 'lado'>('secuencia')
  const [lado, setLado] = useState<[number, number] | null>(null)

  useEffect(() => {
    let vivo = true
    cargarHistoria(archivoId)
      .then(({ data }) => { if (vivo) { setHistoria(data); setLado(paraCompararDeEntrada(data.entradas)) } })
      .catch(() => { if (vivo) setError(true) })
    return () => { vivo = false }
  }, [archivoId, cargarHistoria])

  // El Esc cierra la historia y nada más (la tarjeta lo deja pasar: ver
  // `data-encima-de-la-tarjeta` en VistaEntregas).
  const cerrar = useRef(onCerrar)
  useEffect(() => { cerrar.current = onCerrar })
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => { if (e.key === 'Escape') { e.stopPropagation(); cerrar.current() } }
    window.addEventListener('keydown', tecla, true)
    return () => window.removeEventListener('keydown', tecla, true)
  }, [])

  const personas = historia?.personas ?? {}
  const nombre = (id: number | null) => (id != null ? personas[String(id)] : null) ?? null
  const entradas = historia?.entradas ?? []
  const esta = entradas.find(e => e.esEste) ?? entradas[entradas.length - 1]
  const titulo = esta ? nombreDeArchivo(esta.archivo) : 'esta pieza'
  const veces = vecesQueSeMando(entradas)
  const conImagen = entradas.map((e, i) => ({ e, i })).filter(({ e }) => !e.archivo.arrastrado && e.imagenes.some(im => !im.purgada))

  function cuando(e: EntradaDelHistorial): string {
    const f = fechaDelEnvio(e.envio.fecha)
    return f ? `Envío del ${f}` : 'Envío'
  }

  function cabecera(e: EntradaDelHistorial) {
    const como = comoQuedoLaEntrada(e, personas)
    const quien = nombre(e.envio.subidaPor)
    return (
      <div className="min-w-0">
        <p className={`text-sm font-semibold ${TEXTO}`}>
          {cuando(e)}
          {e.esEste && <span className="ml-2 text-xs font-semibold text-brand-700 dark:text-brand-300">Esta</span>}
        </p>
        <p className={`text-xs ${TEXTO_SUAVE}`}>
          {quien ? `Lo mandó ${quien}` : 'Mandado'}{e.archivo.original !== e.archivo.nombre ? ` · llegó como «${e.archivo.original}»` : ''}
        </p>
        <Indicador tono={TONO[como.tono]} hueco={como.tono === 'sin-revisar' || como.tono === 'reemplazada'} className="mt-1">
          {como.texto}
        </Indicador>
        {como.comentario && <p className="mt-1 whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">«{como.comentario}»</p>}
        {e.marcas.length > 0 && (
          <ol className="mt-1.5 space-y-0.5 text-sm text-slate-700 dark:text-slate-300">
            {e.marcas.map(m => (
              <li key={m.id} className="flex items-start gap-2">
                <NumeroDeMarca numero={m.numero} className="mt-px !h-5 !min-w-[1.25rem]" />
                <span className="min-w-0">{m.texto}</span>
              </li>
            ))}
          </ol>
        )}
      </div>
    )
  }

  function pieza(e: EntradaDelHistorial, claseImagen: string) {
    const imagen = e.imagenes.find(im => !im.purgada)
    if (!imagen) return <p className={`text-sm ${TEXTO_SUAVE}`}>Sin vista previa (un PDF o un video, o ya se borró).</p>
    return (
      <ImagenConMarcas imagenId={imagen.id} pines={pinesDe(e, imagen.id)} claseImagen={claseImagen}
        etiqueta={`${titulo}, ${cuando(e)}`} />
    )
  }

  // En el body: la tarjeta puede estar en una caja con transformación, y ahí
  // lo «fijo» quedaría adentro de ella.
  return createPortal(
    <div className="fixed inset-0 z-[70] flex items-stretch justify-center bg-black/50 sm:items-center sm:p-6" data-encima-de-la-tarjeta=""
      onMouseDown={e => { if (e.target === e.currentTarget) onCerrar() }}>
      <div
        ref={caja}
        role="dialog"
        aria-modal="true"
        aria-labelledby="historia-de-la-pieza"
        tabIndex={-1}
        className="flex max-h-full w-full max-w-5xl flex-col bg-white outline-none dark:bg-slate-900 sm:max-h-[90vh] sm:rounded sm:border sm:border-slate-300 dark:sm:border-slate-700"
      >
        <div className={`flex flex-wrap items-start gap-3 border-b px-4 py-3 sm:px-6 ${LINEA}`}>
          <History className="mt-0.5 h-5 w-5 shrink-0 text-slate-700 dark:text-slate-300" aria-hidden />
          <div className="min-w-0 flex-1">
            <h2 id="historia-de-la-pieza" className={`break-words text-base font-semibold leading-snug ${TEXTO}`}>
              La historia de «{titulo}»
            </h2>
            {historia && (
              <p className={`text-xs ${TEXTO_SUAVE}`}>
                {veces === 1 ? 'Se mandó 1 vez' : `Se mandó ${veces} veces`} · nada se borra
              </p>
            )}
          </div>
          {conImagen.length >= 2 && (
            <div className="segmentado order-last w-full rounded sm:order-none sm:w-auto" role="tablist" aria-label="Cómo verla">
              <button type="button" role="tab" aria-selected={modo === 'secuencia'} onClick={() => setModo('secuencia')} className="segmento rounded-sm">
                En secuencia
              </button>
              <button type="button" role="tab" aria-selected={modo === 'lado'} onClick={() => setModo('lado')} className="segmento rounded-sm">
                Lado a lado
              </button>
            </div>
          )}
          <button ref={cerrarRef} type="button" onClick={onCerrar} className="boton-icono rounded" aria-label="Cerrar la historia">
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-4 sm:px-6">
          {error ? (
            <Aviso tono="atencion">No se pudo traer la historia. Probá de nuevo en un rato.</Aviso>
          ) : !historia ? (
            <p className={`text-sm ${TEXTO_SUAVE}`}>Buscando cada vez que se mandó…</p>
          ) : modo === 'lado' && lado ? (
            <div className="grid gap-4 sm:grid-cols-2">
              {lado.map((indice, columna) => (
                <figure key={columna} className="min-w-0 space-y-2">
                  <label className="block">
                    <span className="etiqueta-campo">{columna === 0 ? 'Antes' : 'Después'}</span>
                    <select
                      value={indice}
                      onChange={ev => setLado(prev => {
                        const nuevo: [number, number] = prev ? [...prev] as [number, number] : [indice, indice]
                        nuevo[columna] = Number(ev.target.value)
                        return nuevo
                      })}
                      className="campo rounded"
                    >
                      {conImagen.map(({ e, i }) => (
                        <option key={e.archivo.id} value={i}>{cuando(e)} · {comoQuedoLaEntrada(e, personas).texto}</option>
                      ))}
                    </select>
                  </label>
                  {pieza(entradas[indice], 'max-h-[40vh] sm:max-h-[55vh]')}
                  <figcaption>{cabecera(entradas[indice])}</figcaption>
                </figure>
              ))}
            </div>
          ) : (
            <ol className="space-y-5">
              {entradas.map(e => (
                <li key={e.archivo.id} className={`border-l-[3px] pl-3 ${e.esEste ? 'border-brand-600 dark:border-brand-400' : 'border-slate-300 dark:border-slate-700'}`}>
                  {e.archivo.arrastrado ? cabecera(e) : (
                    <div className="grid gap-3 md:grid-cols-[minmax(0,1fr)_18rem]">
                      {pieza(e, 'max-h-[38vh]')}
                      {cabecera(e)}
                    </div>
                  )}
                </li>
              ))}
            </ol>
          )}
        </div>
        <div className={`flex justify-end border-t px-4 py-2.5 sm:px-6 ${LINEA}`}>
          <Boton onClick={onCerrar}>Cerrar</Boton>
        </div>
      </div>
    </div>,
    document.body,
  )
}
