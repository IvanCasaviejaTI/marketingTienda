'use client'

import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { AlignLeft, Columns3, MessageSquare, Package, Pencil, X } from 'lucide-react'
import { Aviso, Bloque, Boton, LINEA, PANEL, TEXTO, TEXTO_SUAVE } from '@/components/calendario/entregas/ui'
import { packagingApi } from '@/lib/api'
import { extractErrorDetail } from '@/lib/errors'
import { CamposDelPedido } from './CamposDelPedido'
import { ArchivosDelCampo, EntregasDelPedido } from './ArchivosYEntregas'
import {
  COLUMNAS_PACKAGING, TIPO_TRABAJO_LABEL, aQuienLeToca, columnaPackaging, datosDe, faltaEnElPedido,
  fechaCortaPackaging, marcaYTrabajo, pedidoParaMandar, type ArchivoPackaging, type DatosDelPedido, type FichaPackaging,
  type PackagingEstado, type SolicitudPackaging, type SolicitudPackagingInput, type UsuarioAsignablePackaging,
} from '@/lib/packaging'

/** Cada cuántos segundos la ficha abierta vuelve a pedir los archivos y las entregas. */
const SEGUNDOS_ENTRE_VUELTAS = 20

/**
 * La ficha de un pedido de Packaging, como la de las tarjetas de las agencias
 * (VistaEntregas; Ivan, 06/12/2026: «guiate con esa nueva tarjeta
 * resultante»): arriba, qué es, el producto en grande y una fila de datos con
 * su rótulo; a la derecha, a quién le toca. Abajo, dos columnas que no se
 * mezclan: a la izquierda, en sus recuadros con la cabecera de color, lo que
 * se pidió y la información del producto (con «Editar»); a la derecha, en su
 * panel gris y como en Trello (Ivan, 29/12/2026: «no son etapas, es cambiar de
 * una columna a otra»), la columna en un desplegable, quién lo tiene y los
 * comentarios y archivos de las áreas. En el teléfono, lo mismo apilado.
 *
 * 29/12/2026 (quien coordina Packaging): la marca aparte del producto, los
 * archivos del troquel y de los legales (los ven todos los del tablero) y,
 * abajo, «Entregas de las áreas»: cada área sube sus archivos y comentarios, y
 * hasta que quien coordina los aprueba los ven solo quien los subió y quien
 * coordina. Eso no viaja con el tablero: la ficha lo pide al abrirse
 * (packagingApi.ficha) y de nuevo después de cada cambio.
 */
export function FichaPedido({
  solicitud, usuarioId, puedeGestionar, usuarios, ocupado, onCerrar, onMover, onAsignar, onGuardar, onCambioEntregas,
}: {
  solicitud: SolicitudPackaging
  usuarioId: number | null
  puedeGestionar: boolean
  usuarios: UsuarioAsignablePackaging[]
  ocupado: boolean
  onCerrar: () => void
  onMover: (estado: PackagingEstado) => void
  onAsignar: (id: number | null) => void
  /** Guarda los datos editados; true si quedaron guardados. */
  onGuardar: (datos: SolicitudPackagingInput) => Promise<boolean>
  /** Después de entregar o revisar una entrega: el tablero vuelve a contar las que esperan aprobación. */
  onCambioEntregas?: () => void
}) {
  const [editando, setEditando] = useState<DatosDelPedido | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [ficha, setFicha] = useState<FichaPackaging | null>(null)
  const [errorFicha, setErrorFicha] = useState<string | null>(null)
  const [vuelta, setVuelta] = useState(0)
  const recargar = useCallback(() => setVuelta(v => v + 1), [])

  // Los archivos y las entregas: al abrir, cuando cambian las que esperan
  // aprobación (las cuenta el tablero cada 6 s) y después de cada cambio.
  useEffect(() => {
    let vivo = true
    packagingApi.ficha(solicitud.id)
      .then(({ data }) => { if (vivo) { setFicha(data); setErrorFicha(null) } })
      .catch(e => { if (vivo) setErrorFicha(extractErrorDetail(e, 'No se pudieron cargar los archivos y las entregas.')) })
    return () => { vivo = false }
  }, [solicitud.id, solicitud.entregas_pendientes, vuelta])

  // Con la ficha abierta, cada tanto: lo que aprueba quien coordina les
  // aparece a los demás sin cerrarla (el tablero no cuenta las entregas para
  // quien no coordina).
  useEffect(() => {
    const cada = window.setInterval(() => {
      if (document.visibilityState === 'visible') setVuelta(v => v + 1)
    }, SEGUNDOS_ENTRE_VUELTAS * 1000)
    return () => window.clearInterval(cada)
  }, [])

  const cambiaronLosArchivos = useCallback((archivos: ArchivoPackaging[]) => {
    setFicha(f => (f ? { ...f, archivos } : f))
  }, [])
  const cambiaronLasEntregas = useCallback(() => {
    recargar()
    onCambioEntregas?.()
  }, [recargar, onCambioEntregas])
  const caja = useRef<HTMLDivElement>(null)
  // Lo último de cada uno, para Esc: el escuchador se pone una sola vez (si se
  // volviera a poner con cada letra, el foco saltaría del campo a la ficha).
  const editandoAhora = useRef(false)
  const cerrar = useRef(onCerrar)
  useEffect(() => {
    editandoAhora.current = editando != null
    cerrar.current = onCerrar
  })

  // El foco entra a la ficha al abrirla; Esc la cierra (o deja de editar).
  useEffect(() => {
    caja.current?.focus()
    const tecla = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      if (editandoAhora.current) setEditando(null)
      else cerrar.current()
    }
    window.addEventListener('keydown', tecla)
    return () => window.removeEventListener('keydown', tecla)
  }, [])

  async function guardar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!editando) return
    const falta = faltaEnElPedido(editando)
    setError(falta)
    if (falta) return
    if (await onGuardar(pedidoParaMandar(editando))) setEditando(null)
  }

  const editar = puedeGestionar && !editando
    ? <Boton onClick={() => { setError(null); setEditando(datosDe(solicitud)) }} icono={<Pencil className="h-4 w-4" aria-hidden />} className="min-h-9 px-3 text-xs">Editar</Boton>
    : null

  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center sm:items-center sm:p-4">
      <div className="velo animate-fade-in" onClick={onCerrar} aria-hidden />
      <div
        ref={caja}
        role="dialog"
        aria-modal="true"
        aria-labelledby="pedido-titulo"
        tabIndex={-1}
        className="relative flex h-[100dvh] w-full animate-sheet-up flex-col overflow-hidden bg-white outline-none dark:bg-slate-900 dark:ring-1 dark:ring-slate-700 sm:h-[94dvh] sm:max-w-[96vw] sm:animate-scale-in sm:rounded xl:max-w-6xl"
      >
        <Encabezado solicitud={solicitud} usuarioId={usuarioId} onCerrar={onCerrar} />

        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto lg:flex-row lg:overflow-hidden">
          <div className="min-w-0 flex-1 space-y-5 px-4 py-5 sm:px-6 lg:overflow-y-auto">
            {editando ? (
              <form onSubmit={guardar} noValidate>
                <fieldset disabled={ocupado} className="min-w-0">
                  <CamposDelPedido datos={editando} onCambiar={d => { setEditando(d); setError(null) }} idPrefijo={`ficha-${solicitud.id}`} />
                </fieldset>
                {error && <Aviso tono="peligro" role="alert" className="mt-4">{error}</Aviso>}
                <div className="mt-5 flex justify-end gap-2">
                  <Boton onClick={() => { setEditando(null); setError(null) }} className="rounded-lg">Cancelar</Boton>
                  <Boton type="submit" variante="primario" cargando={ocupado} className="rounded-lg">Guardar los cambios</Boton>
                </div>
              </form>
            ) : (
              <>
                <Bloque titulo="Lo que se pidió" tono="pedido" icono={<AlignLeft />} accion={editar}>
                  <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
                    <Campo rotulo="Marca">{solicitud.marca}</Campo>
                    <Campo rotulo="Producto">{solicitud.producto}</Campo>
                    <Campo rotulo="Tipo de trabajo">{TIPO_TRABAJO_LABEL[solicitud.tipo_trabajo]}</Campo>
                    <Campo rotulo="Manual de marca">{solicitud.manual === 'premium' ? 'Premium' : 'Básico'}</Campo>
                    {solicitud.tipo_trabajo === 'otros' && (
                      <Campo rotulo="Qué trabajo se necesita" ancho>{solicitud.detalle_trabajo}</Campo>
                    )}
                    <Campo rotulo="Referencias, competencia y lineamientos" ancho>{solicitud.referencias}</Campo>
                  </dl>
                </Bloque>

                <Bloque titulo="Información del producto" tono="archivos" icono={<Package />} accion={editar}>
                  <dl className="grid gap-x-6 gap-y-4 sm:grid-cols-2">
                    <CampoConArchivos rotulo="Troquel (molde)" texto={solicitud.troquel ? <TextoConEnlaces texto={solicitud.troquel} /> : null}
                      hayArchivos={!!ficha?.archivos.some(a => a.campo === 'troquel')}>
                      {ficha && (
                        <ArchivosDelCampo solicitudId={solicitud.id} campo="troquel" archivos={ficha.archivos}
                          puedoAdjuntar={ficha.puedo_adjuntar} onCambio={cambiaronLosArchivos} />
                      )}
                    </CampoConArchivos>
                    <CampoConArchivos rotulo="Información legal" texto={solicitud.legales}
                      hayArchivos={!!ficha?.archivos.some(a => a.campo === 'legales')}>
                      {ficha && (
                        <ArchivosDelCampo solicitudId={solicitud.id} campo="legales" archivos={ficha.archivos}
                          puedoAdjuntar={ficha.puedo_adjuntar} onCambio={cambiaronLosArchivos} />
                      )}
                    </CampoConArchivos>
                    <Campo rotulo="Octógonos">
                      {solicitud.tiene_octogonos
                        ? `Tiene ${solicitud.cantidad_octogonos === 1 ? '1 octógono' : `${solicitud.cantidad_octogonos} octógonos`}`
                        : 'No tiene'}
                    </Campo>
                    <Campo rotulo="Código EAN">{solicitud.codigo_ean}</Campo>
                  </dl>
                </Bloque>

              </>
            )}
          </div>

          <Costado solicitud={solicitud} puedeGestionar={puedeGestionar} usuarios={usuarios} ocupado={ocupado}
            onMover={onMover} onAsignar={onAsignar}>
            {ficha ? (
              <EntregasDelPedido solicitudId={solicitud.id} estado={solicitud.estado} entregas={ficha.entregas}
                puedoRevisar={ficha.puedo_revisar} usuarioId={usuarioId} onCambio={cambiaronLasEntregas} />
            ) : errorFicha ? (
              <Aviso tono="peligro" role="alert">
                {errorFicha}{' '}
                <button type="button" onClick={recargar} className="font-semibold text-brand-700 underline underline-offset-2 dark:text-brand-300">
                  Probar de nuevo
                </button>
              </Aviso>
            ) : (
              <p role="status" className={`text-sm ${TEXTO_SUAVE}`}>Cargando los comentarios…</p>
            )}
          </Costado>
        </div>
      </div>
    </div>
  )
}

function Encabezado({ solicitud, usuarioId, onCerrar }: {
  solicitud: SolicitudPackaging
  usuarioId: number | null
  onCerrar: () => void
}) {
  const etapa = columnaPackaging(solicitud.estado)
  const { t } = useTranslation()
  const turno = aQuienLeToca(solicitud, usuarioId)
  // Las mismas palabras que la tarjeta del calendario (H-158); «Finalizado»
  // en masculino porque es un pedido.
  const estado = t(`calendario.turno.${turno?.aMi ? 'teToca'
    : solicitud.estado === 'finalizados' ? 'finalizado'
      : solicitud.asignado_a ? 'enEspera' : 'sinAsignar'}`)
  const entro = fechaCortaPackaging(solicitud.created_at)
  return (
    <header className="flex shrink-0 flex-wrap items-start gap-3 border-b border-slate-300 px-4 pb-4 pt-4 dark:border-slate-700 sm:flex-nowrap sm:px-6 sm:pt-5">
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs font-semibold text-slate-600 dark:text-slate-400">
          <span className="text-slate-800 dark:text-slate-200">Packaging</span>
          <span aria-hidden>·</span>
          <span className="flex items-center gap-1.5">
            <span aria-hidden className={`h-2.5 w-2.5 shrink-0 rounded-[1px] ${etapa.color}`} />
            {marcaYTrabajo(solicitud)}
          </span>
        </p>
        <h2 id="pedido-titulo" className="mt-1 break-words text-2xl font-semibold leading-tight text-slate-900 dark:text-slate-100">{solicitud.producto}</h2>
        <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2 text-sm">
          <Dato rotulo="Columna">
            <span className="flex items-center gap-1.5 font-semibold">
              <span aria-hidden className={`h-2.5 w-2.5 shrink-0 rounded-[1px] ${etapa.color}`} />
              {etapa.titulo}
            </span>
          </Dato>
          <Dato rotulo="Lo trabaja">{etapa.grupo}</Dato>
          <Dato rotulo="Asignado a">{solicitud.asignado_a ?? 'Nadie todavía'}</Dato>
          {entro && <Dato rotulo="Entró">{entro}{solicitud.creado_por ? `, de ${solicitud.creado_por}` : ''}</Dato>}
        </dl>
      </div>
      <div className="flex w-full min-w-0 flex-wrap items-center justify-end gap-2 sm:w-auto sm:flex-nowrap">
        <span className={`flex min-h-9 items-center gap-2 rounded border px-2.5 text-xs font-semibold ${
          turno?.aMi
            ? 'border-brand-300 bg-brand-50 text-brand-800 dark:border-brand-700 dark:bg-brand-950/40 dark:text-brand-200'
            : 'border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
        }`}>
          <span aria-hidden className={`h-2 w-2 rounded-full ${turno?.aMi ? 'bg-brand-600' : 'bg-slate-400'}`} />
          {estado}
        </span>
        <button type="button" onClick={onCerrar} className="boton-icono -mr-2 -mt-1 rounded" aria-label="Cerrar el pedido" title="Cerrar (Esc)">
          <X className="h-5 w-5" />
        </button>
      </div>
    </header>
  )
}

/** El panel gris de la derecha, como en Trello y en el tablero del calendario: arriba, en qué columna está (un
 *  desplegable: no son etapas en orden, se pasa a cualquiera; Ivan, 29/12/2026) y quién lo tiene; abajo, los
 *  comentarios y archivos de las áreas. */
function Costado({ solicitud, puedeGestionar, usuarios, ocupado, onMover, onAsignar, children }: {
  solicitud: SolicitudPackaging
  puedeGestionar: boolean
  usuarios: UsuarioAsignablePackaging[]
  ocupado: boolean
  onMover: (estado: PackagingEstado) => void
  onAsignar: (id: number | null) => void
  /** Los comentarios y archivos de las áreas (las entregas). */
  children: ReactNode
}) {
  const columna = columnaPackaging(solicitud.estado)
  return (
    <aside aria-label="Columna, quién lo tiene y comentarios"
      className={`${PANEL} ${LINEA} shrink-0 border-t px-5 py-5 lg:w-[26rem] lg:overflow-y-auto lg:border-l lg:border-t-0 xl:w-[30rem]`}>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-1 xl:grid-cols-2">
        <div>
          <label htmlFor="pedido-columna" className={`flex items-center gap-1.5 text-sm font-semibold ${TEXTO}`}>
            <Columns3 aria-hidden className="h-4 w-4 text-slate-600 dark:text-slate-300" /> Columna
          </label>
          {puedeGestionar ? (
            <select id="pedido-columna" value={solicitud.estado} disabled={ocupado}
              onChange={e => onMover(e.target.value as PackagingEstado)} className={DESPLEGABLE}>
              {COLUMNAS_PACKAGING.map(c => <option key={c.estado} value={c.estado}>{c.titulo} · {c.grupo}</option>)}
            </select>
          ) : (
            <p className={`mt-1.5 flex items-center gap-1.5 text-sm ${TEXTO}`}>
              <span aria-hidden className={`h-2.5 w-2.5 shrink-0 rounded-[1px] ${columna.color}`} />
              {columna.titulo} · {columna.grupo}
            </p>
          )}
        </div>
        <div>
          <label htmlFor="pedido-asignado" className={`text-sm font-semibold ${TEXTO}`}>Quién lo tiene</label>
          {puedeGestionar ? (
            <select id="pedido-asignado" value={solicitud.asignado_a_id ?? ''} disabled={ocupado}
              onChange={e => onAsignar(e.target.value ? Number(e.target.value) : null)} className={DESPLEGABLE}>
              <option value="">Sin asignar</option>
              {/* Si la persona ya no está en la lista, igual se ve quién es. */}
              {solicitud.asignado_a_id != null && !usuarios.some(u => u.id === solicitud.asignado_a_id) && (
                <option value={solicitud.asignado_a_id}>{solicitud.asignado_a ?? 'Alguien'}</option>
              )}
              {usuarios.map(u => <option key={u.id} value={u.id}>{u.nombre}</option>)}
            </select>
          ) : (
            <p className={`mt-1.5 text-sm ${TEXTO}`}>{solicitud.asignado_a ?? 'Sin asignar'}</p>
          )}
        </div>
      </div>

      <section aria-labelledby="pedido-comentarios" className={`mt-6 border-t pt-5 ${LINEA}`}>
        <div className="mb-3 flex items-center gap-2">
          <MessageSquare aria-hidden className="h-[18px] w-[18px] shrink-0 text-slate-700 dark:text-slate-300" />
          <h3 id="pedido-comentarios" className={`text-base font-semibold leading-snug ${TEXTO}`}>Comentarios y archivos</h3>
        </div>
        {children}
      </section>
    </aside>
  )
}

const DESPLEGABLE = 'mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/15 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100'

/** Un dato del encabezado con su rótulo arriba, en gris. */
function Dato({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-semibold text-slate-600 dark:text-slate-400">{rotulo}</dt>
      <dd className="mt-0.5 break-words text-slate-900 dark:text-slate-100">{children}</dd>
    </div>
  )
}

/** Un dato del pedido. Si todavía no se cargó, lo dice (así se ve qué falta). */
function Campo({ rotulo, ancho = false, children }: { rotulo: string; ancho?: boolean; children: ReactNode }) {
  const vacio = children == null || children === '' || children === false
  return (
    <div className={ancho ? 'sm:col-span-2' : ''}>
      <dt className="text-xs font-semibold text-slate-600 dark:text-slate-400">{rotulo}</dt>
      <dd className={`mt-1 whitespace-pre-wrap break-words text-sm ${vacio ? 'italic text-slate-500 dark:text-slate-400' : 'text-slate-900 dark:text-slate-100'}`}>
        {vacio ? 'Sin cargar todavía' : children}
      </dd>
    </div>
  )
}

/** El troquel y los legales: el texto y, debajo, sus archivos. Dice «Sin cargar todavía» solo si no hay ninguno de los dos. */
function CampoConArchivos({ rotulo, texto, hayArchivos, children }: {
  rotulo: string
  texto: ReactNode
  hayArchivos: boolean
  children?: ReactNode
}) {
  const sinTexto = texto == null || texto === ''
  return (
    <div className="min-w-0">
      <dt className="text-xs font-semibold text-slate-600 dark:text-slate-400">{rotulo}</dt>
      <dd className="mt-1 text-sm">
        {!sinTexto && <div className="whitespace-pre-wrap break-words text-slate-900 dark:text-slate-100">{texto}</div>}
        {sinTexto && !hayArchivos && <div className="italic text-slate-500 dark:text-slate-400">Sin cargar todavía</div>}
        {children}
      </dd>
    </div>
  )
}

/** El troquel suele ser un enlace al archivo: se puede abrir. */
function TextoConEnlaces({ texto }: { texto: string }) {
  const partes = texto.split(/(https?:\/\/[^\s]+)/g)
  return (
    <>
      {partes.map((p, i) => /^https?:\/\//.test(p)
        ? <a key={i} href={p} target="_blank" rel="noopener noreferrer" className="break-all font-semibold text-brand-700 underline underline-offset-2 dark:text-brand-300">{p}</a>
        : <span key={i}>{p}</span>)}
    </>
  )
}
