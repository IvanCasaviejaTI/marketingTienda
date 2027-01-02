'use client'

import { useState, type FormEvent, type ReactNode } from 'react'
import { Check, CheckCircle2, Download, Send, Trash2, X } from 'lucide-react'
import { packagingApi } from '@/lib/api'
import { extractErrorDetail } from '@/lib/errors'
import { pesoLegible } from '@/lib/calendario/zip'
import { BotonAdjuntar, IconoDe } from '@/components/calendario/Adjuntos'
import { Aviso, Boton, Iniciales, Indicador, LINEA, TEXTO, TEXTO_SUAVE, claseDeBoton, type TonoDeIndicador } from '@/components/calendario/entregas/ui'
import {
  ACEPTA_ARCHIVOS_PACKAGING, AYUDA_ARCHIVOS_PACKAGING, ESTADO_ENTREGA_LABEL, avisoAlMandar, columnaPackaging,
  esComentarioPackaging, estadoAMostrar, fechaYHoraPackaging, seRevisa, sumarArchivosPackaging, textosDelEnvio,
  type ArchivoPackaging, type CampoConArchivos, type EntregaPackaging, type EstadoRevisableEntrega, type PackagingEstado,
} from '@/lib/packaging'

/**
 * Los archivos de Packaging (29/12/2026). Quien coordina Packaging: en el
 * troquel y en los legales «tengo que poder adjuntar archivo, NO LO PONGAS
 * OBLIGATORIO», y «¿dónde me mandan ellos el archivo y comentarios? Todos
 * deberían tener eso, pero que solo vean lo que yo apruebo».
 *
 * - `ElegirArchivosPackaging`: en «Nuevo pedido», antes de que exista: se
 *   suben solos apenas se crea.
 * - `ArchivosDelCampo`: en la ficha, los del troquel o los de los legales, para
 *   bajar; quien puede, adjunta más o saca alguno.
 * - `EntregasDelPedido`: en la ficha, lo que entrega cada área (comentario y
 *   archivos) y el historial, con lo que aprueba o rechaza quien coordina.
 *   Lo que manda quien coordina es un comentario (Ivan, 31/12/2026: «en vez
 *   de entregar sería comentar»): «Comentar», sin «Aprobada» en el historial.
 *
 * Los archivos están en el Storage (no en la base) y se bajan con un link
 * firmado que pide la pantalla con la sesión: `bajarArchivoPackaging`.
 *
 * Lo que sale bien («Listo: comentaste…», «Se adjuntó el archivo.», «Entrega
 * aprobada…») se dice al lado del botón que lo hizo (`ListoAlLado`) y lo que
 * sale mal, en un `Aviso` debajo: nada flota arriba. Los avisos flotantes
 * tapaban el encabezado de la ficha (el nombre del pedido) en el celular y la
 * ✕ en la notebook (QA del 31/12/2026).
 */

const BOTON_ADJUNTAR = claseDeBoton('secundario', 'border-dashed')

/**
 * Lo que se acaba de hacer, al lado del botón que lo hizo, en verde y con el
 * tilde. Siempre está (vacío y sin alto hasta que hay texto): así el lector de
 * pantalla lo lee cuando aparece, como leía el aviso flotante.
 */
export function ListoAlLado({ children, className = '' }: { children?: ReactNode; className?: string }) {
  return (
    <span role="status" className={children ? `flex items-start gap-1.5 text-xs font-medium text-emerald-700 dark:text-emerald-300 ${className}` : ''}>
      {children ? <><CheckCircle2 className="mt-px h-3.5 w-3.5 shrink-0" aria-hidden />{children}</> : null}
    </span>
  )
}

/** Abrir algo del Storage: se pide el link firmado (dura 10 minutos) y se
 *  abre. La pestaña se abre ya, con el toque: si se abriera después de pedir
 *  el link, Safari la bloquearía. Si falla, tira el error. */
export async function abrirConLinkFirmado(pedirLink: () => Promise<string>): Promise<void> {
  const ventana = typeof window !== 'undefined' ? window.open('', '_blank') : null
  try {
    const url = await pedirLink()
    if (ventana) {
      ventana.opener = null
      ventana.location.href = url
    } else {
      window.location.assign(url)
    }
  } catch (e) {
    ventana?.close()
    throw e
  }
}

/** Bajar un archivo del pedido o de una entrega. */
export function bajarArchivoPackaging(id: string): Promise<void> {
  return abrirConLinkFirmado(async () => (await packagingApi.enlace(id)).data.url)
}

/** Los archivos elegidos antes de mandar (al crear el pedido o al entregar). */
export function ElegirArchivosPackaging({ valor, onCambiar, etiqueta = 'Adjuntar archivo' }: {
  valor: File[]
  onCambiar: (archivos: File[]) => void
  etiqueta?: string
}) {
  const [avisos, setAvisos] = useState<string[]>([])
  function sumar(nuevos: File[]) {
    const r = sumarArchivosPackaging(valor, nuevos)
    onCambiar(r.lista)
    setAvisos(r.avisos)
  }
  return (
    <div className="mt-2 min-w-0 space-y-2">
      {valor.length > 0 && (
        <ul className="space-y-1.5" aria-label="Archivos para subir">
          {valor.map(a => (
            <li key={`${a.name}-${a.size}`} className="flex min-h-[44px] items-center gap-2.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 dark:border-slate-700 dark:bg-slate-950">
              <IconoDe nombre={a.name} />
              <span className="min-w-0 flex-1 text-sm">
                <span className={`block truncate font-semibold ${TEXTO}`} title={a.name}>{a.name}</span>
                <span className={`text-xs ${TEXTO_SUAVE}`}>{pesoLegible(a.size)}</span>
              </span>
              <button
                type="button"
                onClick={() => { onCambiar(valor.filter(x => x !== a)); setAvisos([]) }}
                aria-label={`Sacar ${a.name}`}
                className="boton-icono shrink-0 rounded"
              >
                <X className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <BotonAdjuntar onElegidos={sumar} cargando={false} etiqueta={valor.length > 0 ? 'Adjuntar otro' : etiqueta}
          clase={BOTON_ADJUNTAR}
          acepta={ACEPTA_ARCHIVOS_PACKAGING} ayuda={AYUDA_ARCHIVOS_PACKAGING} />
        <span className={`text-xs ${TEXTO_SUAVE}`}>{AYUDA_ARCHIVOS_PACKAGING}</span>
      </div>
      {avisos.map(a => <Aviso key={a} tono="atencion" role="alert">{a}</Aviso>)}
    </div>
  )
}

/** Archivos ya guardados, uno por renglón, con «Bajar» (y la papelera si se puede sacar). */
function ListaDeArchivos({ archivos, etiqueta, onSacar }: {
  archivos: ArchivoPackaging[]
  etiqueta: string
  onSacar?: (a: ArchivoPackaging) => Promise<void>
}) {
  const [bajando, setBajando] = useState<string | null>(null)
  const [confirmando, setConfirmando] = useState<string | null>(null)
  const [sacando, setSacando] = useState<string | null>(null)
  const [errorAlBajar, setErrorAlBajar] = useState<string | null>(null)

  async function bajar(a: ArchivoPackaging) {
    if (bajando) return
    setBajando(a.id)
    setErrorAlBajar(null)
    try {
      await bajarArchivoPackaging(a.id)
    } catch (e) {
      setErrorAlBajar(extractErrorDetail(e, `No se pudo bajar «${a.nombre}». Probá de nuevo.`))
    } finally {
      setBajando(null)
    }
  }

  async function sacar(a: ArchivoPackaging) {
    if (!onSacar) return
    setSacando(a.id)
    try {
      await onSacar(a)
    } finally {
      setSacando(null)
      setConfirmando(null)
    }
  }

  if (archivos.length === 0) return null
  return (
    <>
    <ul className={`divide-y border-y ${LINEA} divide-slate-300 dark:divide-slate-700`} aria-label={etiqueta}>
      {archivos.map(a => (
        <li key={a.id} className="flex min-h-[48px] items-center gap-2.5 py-1">
          <IconoDe nombre={a.nombre} />
          <span className="min-w-0 flex-1 text-sm">
            <span className={`block truncate font-semibold ${TEXTO}`} title={a.nombre}>{a.nombre}</span>
            <span className={`block truncate text-xs ${TEXTO_SUAVE}`}>
              {pesoLegible(a.tamano)}{a.subido_por ? ` · lo subió ${a.subido_por}` : ''}
            </span>
          </span>
          <Boton
            variante="link"
            onClick={() => void bajar(a)}
            disabled={bajando !== null && bajando !== a.id}
            cargando={bajando === a.id}
            icono={<Download className="h-4 w-4" aria-hidden />}
            aria-label={`Bajar ${a.nombre}`}
            title={`Bajar ${a.nombre}`}
            className="shrink-0"
          >
            Bajar
          </Boton>
          {onSacar && a.puedo_sacar && (confirmando === a.id ? (
            <Boton
              variante="peligro"
              autoFocus
              onClick={() => void sacar(a)}
              onBlur={() => { if (sacando !== a.id) setConfirmando(null) }}
              cargando={sacando === a.id}
              className="shrink-0"
            >
              {sacando === a.id ? 'Sacando…' : 'Sí, sacar'}
            </Boton>
          ) : (
            <button
              type="button"
              onClick={() => setConfirmando(a.id)}
              aria-label={`Sacar ${a.nombre} del pedido`}
              title="Sacar del pedido"
              className="boton-icono shrink-0 rounded"
            >
              <Trash2 className="h-4 w-4" />
            </button>
          ))}
        </li>
      ))}
    </ul>
    {errorAlBajar && <Aviso tono="peligro" role="alert" className="mt-2">{errorAlBajar}</Aviso>}
    </>
  )
}

/**
 * Los archivos del troquel o de los legales, en la ficha. Se ven para todos
 * los que entran al tablero; adjuntan y sacan quien pidió el pedido y quien
 * coordina. Nada es obligatorio.
 */
export function ArchivosDelCampo({ solicitudId, campo, archivos, puedoAdjuntar, onCambio }: {
  solicitudId: number
  campo: CampoConArchivos
  /** Todos los del pedido: acá se muestran los de `campo`. */
  archivos: ArchivoPackaging[]
  puedoAdjuntar: boolean
  /** La lista nueva de los archivos del pedido (de los dos campos). */
  onCambio: (archivos: ArchivoPackaging[]) => void
}) {
  const [subiendo, setSubiendo] = useState(false)
  const [avisos, setAvisos] = useState<string[]>([])
  const [listo, setListo] = useState<string | null>(null)
  const propios = archivos.filter(a => a.campo === campo)

  async function subir(elegidos: File[]) {
    const r = sumarArchivosPackaging([], elegidos)
    setAvisos(r.avisos)
    setListo(null)
    if (r.lista.length === 0) return
    setSubiendo(true)
    try {
      const { data } = await packagingApi.adjuntar(solicitudId, campo, r.lista)
      setListo(r.lista.length === 1 ? 'Se adjuntó el archivo.' : `Se adjuntaron ${r.lista.length} archivos.`)
      onCambio(data.archivos)
    } catch (e) {
      setAvisos([extractErrorDetail(e, 'No se pudo adjuntar. Probá de nuevo.')])
    } finally {
      setSubiendo(false)
    }
  }

  async function sacar(a: ArchivoPackaging) {
    setListo(null)
    setAvisos([])
    try {
      await packagingApi.sacarArchivo(a.id)
      setListo(`Se sacó «${a.nombre}» del pedido.`)
      onCambio(archivos.filter(x => x.id !== a.id))
    } catch (e) {
      setAvisos([extractErrorDetail(e, 'No se pudo sacar. Probá de nuevo.')])
    }
  }

  if (propios.length === 0 && !puedoAdjuntar) return null
  return (
    <div className="mt-2 space-y-2">
      <ListaDeArchivos archivos={propios} etiqueta={campo === 'troquel' ? 'Archivos del troquel' : 'Archivos de la información legal'}
        onSacar={puedoAdjuntar ? sacar : undefined} />
      {puedoAdjuntar && (
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <BotonAdjuntar onElegidos={files => void subir(files)} cargando={subiendo}
            etiqueta={propios.length > 0 ? 'Adjuntar otro' : 'Adjuntar archivo'} clase={BOTON_ADJUNTAR}
            acepta={ACEPTA_ARCHIVOS_PACKAGING} ayuda={AYUDA_ARCHIVOS_PACKAGING} />
          {/* Lo de adjuntar y lo de sacar (el renglón sacado ya no está): al lado de «Adjuntar». */}
          <ListoAlLado className="min-w-0 flex-1">{listo}</ListoAlLado>
        </div>
      )}
      {avisos.map(a => <Aviso key={a} tono="atencion" role="alert">{a}</Aviso>)}
    </div>
  )
}

const TONO_DE_ENTREGA: Record<EstadoRevisableEntrega, TonoDeIndicador> = {
  pendiente: 'ambar',
  aprobada: 'verde',
  rechazada: 'rojo',
}

const CAJA_DE_TEXTO = 'mt-1.5 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none transition placeholder:text-slate-400 focus:border-brand-500 focus:ring-2 focus:ring-brand-500/15 disabled:bg-slate-50 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100'

/**
 * Lo que entrega cada área y el historial. Una entrega pendiente la ven solo
 * quien la subió y quien coordina; aprobada, todos los que entran al tablero
 * (lo filtra el servidor: acá llega solo lo que se puede ver).
 *
 * Quien coordina (`puedoRevisar`) no entrega: comenta. Su comentario no se
 * aprueba ni aprueba nada, lo ven todos y les avisa a los del pedido
 * (backend/app/services/packaging_comentarios.py).
 */
export function EntregasDelPedido({ solicitudId, estado, entregas, puedoRevisar, usuarioId, onCambio }: {
  solicitudId: number
  /** La columna en la que está el pedido: la del comentario (Ivan, 29/12/2026: un solo desplegable de columna, el
   *  de arriba de la ficha, como en Trello). */
  estado: PackagingEstado
  entregas: EntregaPackaging[]
  puedoRevisar: boolean
  usuarioId: number | null
  /** Después de entregar o revisar: volver a pedir la ficha (y el tablero). */
  onCambio: () => void
}) {
  const etapa = estado
  const textos = textosDelEnvio(puedoRevisar)
  const [comentario, setComentario] = useState('')
  const [archivos, setArchivos] = useState<File[]>([])
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // «Listo: comentaste…» va al lado del botón, no en el aviso flotante de arriba: en el celular ese aviso
  // tapaba el encabezado de la ficha (el nombre del pedido y la ✕) y, con el historial arriba, el comentario
  // nuevo (QA del 31/12/2026, a 390 px). Queda hasta que empieza a escribir o adjuntar otro.
  const [listo, setListo] = useState<string | null>(null)

  async function mandar(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (!comentario.trim() && archivos.length === 0) {
      setError('Escribí un comentario o adjuntá al menos un archivo.')
      return
    }
    setEnviando(true)
    setError(null)
    setListo(null)
    try {
      const { data } = await packagingApi.entregar(solicitudId, { etapa, comentario, archivos })
      setListo(avisoAlMandar(data.estado, data.avisados))
      setComentario('')
      setArchivos([])
      onCambio()
    } catch (err) {
      setError(extractErrorDetail(err, textos.error))
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="space-y-5">
      <form onSubmit={mandar} noValidate>
        <fieldset disabled={enviando} className="min-w-0 space-y-3">
          {/* Va en la columna de la derecha (como los comentarios de Trello): uno abajo del otro. */}
          <div className="grid gap-y-3">
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-200">
              Comentario
              <textarea className={CAJA_DE_TEXTO} rows={2} maxLength={5000} value={comentario}
                onChange={e => { setComentario(e.target.value); setError(null); setListo(null) }}
                placeholder={textos.placeholder} />
            </label>
          </div>
          <ElegirArchivosPackaging valor={archivos} onCambiar={a => { setArchivos(a); setError(null); setListo(null) }} />
          {error && <Aviso tono="peligro" role="alert">{error}</Aviso>}
          <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
            <p className="min-w-0 flex-1 text-xs">
              <ListoAlLado>{listo}</ListoAlLado>
              {!listo && <span className={TEXTO_SUAVE}>{textos.ayuda}</span>}
            </p>
            <Boton type="submit" variante="primario" cargando={enviando} icono={<Send className="h-4 w-4" aria-hidden />} className="rounded-lg">
              {enviando ? textos.enviando : textos.boton}
            </Boton>
          </div>
        </fieldset>
      </form>

      <div className={`border-t pt-4 ${LINEA}`}>
        <h4 className={`text-sm font-semibold ${TEXTO}`}>Historial</h4>
        {entregas.length === 0 ? (
          <p className={`mt-1 text-sm ${TEXTO_SUAVE}`}>
            {puedoRevisar
              ? 'Todavía no hay comentarios ni entregas.'
              : 'Todavía no hay comentarios ni entregas que puedas ver: las de las otras áreas aparecen cuando quien coordina las aprueba.'}
          </p>
        ) : (
          <ol className="mt-2 space-y-3">
            {entregas.map(e => (
              <RenglonDeEntrega key={e.id} entrega={e} puedoRevisar={puedoRevisar} esMia={e.subido_por_id != null && e.subido_por_id === usuarioId}
                onCambio={onCambio} />
            ))}
          </ol>
        )}
      </div>
    </div>
  )
}

function RenglonDeEntrega({ entrega, puedoRevisar, esMia, onCambio }: {
  entrega: EntregaPackaging
  puedoRevisar: boolean
  esMia: boolean
  onCambio: () => void
}) {
  const [rechazando, setRechazando] = useState(false)
  const [motivo, setMotivo] = useState('')
  const [guardando, setGuardando] = useState<'aprobada' | 'rechazada' | null>(null)
  const [error, setError] = useState<string | null>(null)
  // «Entrega aprobada…» / «Entrega rechazada…», abajo del renglón: al aprobar, los botones se van y queda esto.
  const [listo, setListo] = useState<string | null>(null)
  const etapa = columnaPackaging(entrega.etapa)
  const cuando = fechaYHoraPackaging(entrega.fecha)
  const revisada = fechaYHoraPackaging(entrega.revisado_at)
  // Un comentario de quien coordina no lleva estado: ni «Aprobada» ni quién la revisó (Ivan, 31/12/2026).
  const estadoVisible = estadoAMostrar(entrega)
  const deQuien = entrega.subido_por ?? 'alguien'

  async function revisar(estado: 'aprobada' | 'rechazada') {
    if (estado === 'rechazada' && !motivo.trim()) {
      setError('Contá por qué la rechazás: se lo vamos a mostrar a quien la subió.')
      return
    }
    setGuardando(estado)
    setError(null)
    setListo(null)
    try {
      await packagingApi.revisar(entrega.id, estado === 'rechazada' ? { estado, motivo: motivo.trim() } : { estado })
      setListo(estado === 'aprobada' ? 'Entrega aprobada: ahora la ven todos.' : 'Entrega rechazada: quien la subió ve el motivo.')
      setRechazando(false)
      setMotivo('')
      onCambio()
    } catch (e) {
      setError(extractErrorDetail(e, 'No se pudo guardar. Probá de nuevo.'))
    } finally {
      setGuardando(null)
    }
  }

  return (
    <li className={`rounded border bg-white p-3 dark:bg-slate-900 ${
      entrega.estado === 'pendiente' && puedoRevisar ? 'border-amber-400 dark:border-amber-500/70' : 'border-slate-300 dark:border-slate-700'
    }`}>
      <div className="flex items-start gap-2.5">
        <Iniciales nombre={entrega.subido_por} />
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-sm">
            <span className={`font-semibold ${TEXTO}`}>{entrega.subido_por ?? 'Alguien'}{esMia ? ' (vos)' : ''}</span>
            {cuando && <span className={`text-xs ${TEXTO_SUAVE}`}>{cuando}</span>}
            <span className={`flex items-center gap-1.5 text-xs font-medium ${TEXTO_SUAVE}`}>
              <span aria-hidden className={`h-2.5 w-2.5 shrink-0 rounded-[1px] ${etapa.color}`} />
              {etapa.titulo} ({etapa.grupo})
            </span>
          </p>
          {estadoVisible && (
            <p className="mt-0.5">
              <Indicador tono={TONO_DE_ENTREGA[estadoVisible]} hueco={estadoVisible === 'pendiente'}>
                {ESTADO_ENTREGA_LABEL[estadoVisible]}
              </Indicador>
              {estadoVisible !== 'pendiente' && entrega.revisado_por && (
                <span className={`ml-2 text-xs ${TEXTO_SUAVE}`}>por {entrega.revisado_por}{revisada ? `, ${revisada}` : ''}</span>
              )}
            </p>
          )}
        </div>
      </div>
      {entrega.comentario && (
        <p className={`mt-2 whitespace-pre-wrap break-words text-sm ${TEXTO}`}>{entrega.comentario}</p>
      )}
      {estadoVisible === 'rechazada' && entrega.motivo && (
        <Aviso tono="peligro" titulo="Por qué se rechazó" className="mt-2">{entrega.motivo}</Aviso>
      )}
      {entrega.archivos.length > 0 && (
        <div className="mt-2">
          <ListaDeArchivos archivos={entrega.archivos}
            etiqueta={esComentarioPackaging(entrega) ? `Archivos del comentario de ${deQuien}` : `Archivos de la entrega de ${deQuien}`} />
        </div>
      )}

      {seRevisa(entrega, puedoRevisar) && (
        <div className="mt-3 space-y-2">
          {rechazando && (
            <label className="block text-sm font-medium text-slate-700 dark:text-slate-200">
              Por qué la rechazás
              <textarea className={CAJA_DE_TEXTO} rows={2} maxLength={3000} value={motivo} autoFocus
                onChange={e => { setMotivo(e.target.value); setError(null) }}
                placeholder="Se lo mostramos a quien la subió." />
            </label>
          )}
          {error && <Aviso tono="peligro" role="alert">{error}</Aviso>}
          <div className="flex flex-wrap justify-end gap-2">
            {rechazando ? (
              <>
                <Boton onClick={() => { setRechazando(false); setMotivo(''); setError(null) }} disabled={guardando !== null} className="rounded-lg">
                  Cancelar
                </Boton>
                <Boton variante="peligro" onClick={() => void revisar('rechazada')} cargando={guardando === 'rechazada'} className="rounded-lg">
                  Rechazar
                </Boton>
              </>
            ) : (
              <>
                {entrega.estado === 'pendiente' && (
                  <Boton onClick={() => setRechazando(true)} disabled={guardando !== null} icono={<X className="h-4 w-4" aria-hidden />} className="rounded-lg">
                    Rechazar
                  </Boton>
                )}
                <Boton variante="primario" onClick={() => void revisar('aprobada')} cargando={guardando === 'aprobada'}
                  icono={<Check className="h-4 w-4" aria-hidden />} className="rounded-lg">
                  {entrega.estado === 'rechazada' ? 'Aprobar igual' : 'Aprobar'}
                </Boton>
              </>
            )}
          </div>
        </div>
      )}
      {puedoRevisar && <ListoAlLado className="mt-2 justify-end text-right">{listo}</ListoAlLado>}
    </li>
  )
}
