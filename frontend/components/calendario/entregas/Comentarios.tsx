'use client'

/**
 * Comentar en la tarjeta: responder, mencionar con @ y adjuntar (01/12/2026).
 *
 * Ivan: «la parte de las tarjetas le falta la opción de poder responder a los
 * comentarios y eso arrobe a la persona respondida, y la opción de poder
 * arrobar también debe de estar». Y el mismo día, mostrando el cuadro de
 * «Comentarios y actividad»: «acá tendrías que poner adjunto también».
 *
 * - `CampoDeComentario`: el cuadro para escribir. Al escribir «@» se abre la
 *   lista de las personas que pueden ver la tarjeta (la arma el servidor: a
 *   una agencia nunca le ofrece gente de otra), se filtra al seguir
 *   escribiendo y se usa con el teclado (flechas, Enter, Esc) o con el dedo.
 *   «Responder» (en cada comentario) lo arranca con la mención de quien lo
 *   escribió. «Adjuntar» suma archivos con el sistema de adjuntos del pedido
 *   (las fotos se achican antes, como las de las entregas).
 * - `CitaDeRespuesta`, `TextoConMenciones` y `AdjuntosDelComentario`: lo que
 *   se ve de cada comentario. La respuesta no se anida: va en la misma lista,
 *   con una referencia corta al original arriba (tocarla lo trae a la
 *   vista). Anidar desarmaría el orden por fecha de la actividad, y en el
 *   teléfono las sangrías se comen el ancho.
 *
 * Las reglas puras están en lib/calendario/menciones.ts y adjuntos.ts; el
 * servidor vuelve a controlar todo (app/api/routes/entregas.py, `comentar`).
 */

import {
  forwardRef, useEffect, useImperativeHandle, useRef, useState, type KeyboardEvent as EventoDeTecla,
} from 'react'
import { useTranslation } from 'react-i18next'
import { CornerDownRight, Download, Loader2, Paperclip, X } from 'lucide-react'
import { toast } from 'sonner'
import { adjuntosApi, entregasApi } from '@/lib/api'
import {
  ACEPTA_ADJUNTOS, MAX_ADJUNTOS_POR_COMENTARIO, MAX_BYTES_ADJUNTO, esImagen, nombreComoJpg, seComprime, sumarArchivos,
} from '@/lib/calendario/adjuntos'
import { prepararImagen, type AdjuntoDeComentario, type ComentarioDeTarjeta } from '@/lib/calendario/entregas'
import {
  citaCorta, filtrarMencionables, insertarMencion, mencionEnCurso, mencionesDelTexto, partesConMenciones,
  textoAlResponder, type Mencionable,
} from '@/lib/calendario/menciones'
import { pesoLegible } from '@/lib/calendario/zip'
import { llevarALaVista } from '@/lib/scroll'
import { IconoDe, bajarAdjunto } from '../Adjuntos'
import { Aviso, Boton, CAMPO, Iniciales, LINEA, RECUADRO, TEXTO, TEXTO_SUAVE } from './ui'

function detalleDeError(e: unknown): string | null {
  const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof d === 'string' ? d : null
}

/** Lo que el panel le pide al cuadro: «Responder» en un comentario. */
export type CampoDeComentarioRef = { responder: (c: ComentarioDeTarjeta) => void }

type Respuesta = { id: string; autor: number | null; nombre: string | null; texto: string; mio: boolean }

/** Un archivo elegido, listo para mandar (las fotos, ya achicadas), con su
 *  miniatura si es una imagen. `name` y `size` son los del que se manda. */
type Elegido = { name: string; size: number; archivo: File; vista: string | null }

function soltarVista(e: Elegido) {
  if (e.vista) URL.revokeObjectURL(e.vista)
}

/** Que tocar un botón del cuadro no le saque el foco al campo: si no, el
 *  cuadro se cierra antes del clic (el mismo truco que tenía «Comentar»). */
const sinSacarElFoco = (e: { preventDefault: () => void }) => e.preventDefault()

export const CampoDeComentario = forwardRef<CampoDeComentarioRef, {
  tareaId: string
  /** El id del campo: hay dos cuadros (al costado en la notebook y abajo en el teléfono). */
  id: string
  /** Después de guardar: que se traiga la tarjeta de nuevo. */
  onComentado: () => void
}>(function CampoDeComentario({ tareaId, id, onComentado }, ref) {
  const { t } = useTranslation()
  const campo = useRef<HTMLTextAreaElement>(null)
  const selector = useRef<HTMLInputElement>(null)
  const [texto, setTexto] = useState('')
  const [cursor, setCursor] = useState(0)
  const [enfocado, setEnfocado] = useState(false)
  const [mandando, setMandando] = useState(false)
  // La lista de @: se pide una sola vez, la primera vez que se toca el campo.
  const [mencionables, setMencionables] = useState<Mencionable[] | null>(null)
  const [buscando, setBuscando] = useState(false)
  // Los que se eligieron de la lista (para distinguir a dos que se llaman igual).
  const [elegidos, setElegidos] = useState<number[]>([])
  const [activo, setActivo] = useState(0)
  // La @ cuya lista se cerró (con Esc o al elegir): no se vuelve a abrir.
  const [descartada, setDescartada] = useState<number | null>(null)
  const [respuesta, setRespuesta] = useState<Respuesta | null>(null)
  const [archivos, setArchivos] = useState<Elegido[]>([])
  const [preparando, setPreparando] = useState(false)
  const [avisos, setAvisos] = useState<string[]>([])
  const listaId = `${id}-personas`

  // Las miniaturas de lo elegido se sueltan al cerrar la tarjeta.
  const elegidosAhora = useRef<Elegido[]>([])
  useEffect(() => { elegidosAhora.current = archivos }, [archivos])
  useEffect(() => () => elegidosAhora.current.forEach(soltarVista), [])

  const abierto = enfocado || texto.trim() !== '' || respuesta !== null || archivos.length > 0
  const enCurso = enfocado ? mencionEnCurso(texto, cursor) : null
  const mencion = enCurso && enCurso.desde !== descartada ? enCurso : null
  const opciones = mencion && mencionables ? filtrarMencionables(mencionables, mencion.consulta) : []
  // «@valen» y nadie que vea la tarjeta se llama así: se dice. Con un espacio
  // ya no («@Lucía Pérez hola»): es que terminó de escribir el nombre.
  const nadie = !!mencion && mencionables !== null && opciones.length === 0
    && mencion.consulta !== '' && !/\s/.test(mencion.consulta)
  const listaAbierta = !!mencion && (opciones.length > 0 || (buscando && mencionables === null) || nadie)
  const indice = opciones.length > 0 ? Math.min(activo, opciones.length - 1) : 0
  const opcionActiva = listaAbierta && opciones.length > 0 ? `${listaId}-${opciones[indice].id}` : undefined

  function traerMencionables() {
    if (mencionables !== null || buscando) return
    setBuscando(true)
    entregasApi.mencionables(tareaId)
      .then(({ data }) => setMencionables(data))
      // Sin la lista igual se comenta; la @ queda como texto.
      .catch(() => setMencionables([]))
      .finally(() => setBuscando(false))
  }

  function cambiar(nuevo: string, posicion: number) {
    setTexto(nuevo)
    setCursor(posicion)
    setActivo(0)
    // Si borró la @ que había cerrado, una nueva en ese lugar vuelve a abrir la lista.
    if (descartada !== null && nuevo[descartada] !== '@') setDescartada(null)
  }

  function ponerCursor(posicion: number, alCentro = false) {
    requestAnimationFrame(() => {
      const ta = campo.current
      if (!ta) return
      ta.focus({ preventScroll: true })
      ta.setSelectionRange(posicion, posicion)
      // Solo la caja que se desliza, no la hoja de la tarjeta (lib/scroll.ts).
      if (alCentro) llevarALaVista(ta, { bloque: 'center' })
    })
  }

  function elegir(p: Mencionable) {
    if (!mencion) return
    const r = insertarMencion(texto, mencion, cursor, p.nombre)
    setTexto(r.texto)
    setCursor(r.cursor)
    setDescartada(mencion.desde)
    setElegidos(e => (e.includes(p.id) ? e : [...e, p.id]))
    ponerCursor(r.cursor)
  }

  useImperativeHandle(ref, () => ({
    responder(c: ComentarioDeTarjeta) {
      // Una agencia no ve con nombre a todo el equipo: sin nombre, sin
      // mención; igual le llega que le respondieron (lo hace el servidor).
      const nombre = c.mio ? null : c.autorNombre
      setRespuesta({ id: c.id, autor: c.autor, nombre, texto: c.texto, mio: c.mio })
      const nuevo = textoAlResponder(texto, nombre)
      setTexto(nuevo)
      setCursor(nuevo.length)
      // La mención recién puesta no abre la lista.
      setDescartada(nuevo.startsWith('@') ? 0 : null)
      traerMencionables()
      ponerCursor(nuevo.length, true)
    },
  }))

  function noResponder() {
    if (respuesta?.nombre && texto.trim() === `@${respuesta.nombre}`) cambiar('', 0)
    setRespuesta(null)
    ponerCursor(campo.current?.value.length ?? 0)
  }

  function tecla(e: EventoDeTecla<HTMLTextAreaElement>) {
    if (e.nativeEvent.isComposing) return
    if (listaAbierta && mencion) {
      if (opciones.length > 0 && (e.key === 'ArrowDown' || e.key === 'ArrowUp')) {
        e.preventDefault()
        setActivo((indice + (e.key === 'ArrowDown' ? 1 : -1) + opciones.length) % opciones.length)
        return
      }
      if (opciones.length > 0 && (e.key === 'Enter' || (e.key === 'Tab' && !e.shiftKey))) {
        e.preventDefault()
        elegir(opciones[indice])
        return
      }
      if (e.key === 'Escape') {
        // Cierra la lista, no la tarjeta (ver el Esc de VistaEntregas).
        e.preventDefault()
        e.stopPropagation()
        setDescartada(mencion.desde)
        return
      }
    }
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
      e.preventDefault()
      void comentar()
    }
  }

  async function sumar(nuevos: File[]) {
    setPreparando(true)
    const listos: Elegido[] = []
    const problemas: string[] = []
    const tal = (f: File, vista: string | null = null): Elegido => ({ name: f.name, size: f.size, archivo: f, vista })
    for (const f of nuevos) {
      if (!seComprime(f.name)) {
        listos.push(tal(f, esImagen(f.type, f.name) ? URL.createObjectURL(f) : null))
        continue
      }
      // Las fotos se achican en el navegador, como las de las entregas: una
      // del teléfono pesa 3-8 MB y queda en unos cientos de KB. Su
      // miniatura es la que se muestra hasta mandarla.
      try {
        const img = await prepararImagen(f)
        listos.push(tal(new File([img.grande], nombreComoJpg(f.name), { type: 'image/jpeg' }), img.vista))
      } catch {
        // Si el navegador no la pudo leer, va como vino (el servidor la controla).
        if (f.size <= MAX_BYTES_ADJUNTO) listos.push(tal(f))
        else problemas.push(t('calendario.comentarios.noSePudoPreparar', { nombre: f.name }))
      }
    }
    // Mientras se preparan, «Adjuntar» queda ocupado: no se suman otros a la vez.
    const r = sumarArchivos(archivos, listos, 0, { tope: MAX_ADJUNTOS_POR_COMENTARIO, por: 'comentario' })
    listos.filter(e => !r.lista.includes(e)).forEach(soltarVista)
    setArchivos(r.lista)
    setAvisos([...problemas, ...r.avisos])
    setPreparando(false)
  }

  function sacar(e: Elegido) {
    soltarVista(e)
    setArchivos(l => l.filter(x => x !== e))
    setAvisos([])
  }

  async function comentar() {
    const limpio = texto.trim()
    if ((!limpio && archivos.length === 0) || mandando || preparando) return
    // A quien se le responde, aunque la lista todavía no haya llegado.
    const lista: Mencionable[] = [...(mencionables ?? [])]
    if (respuesta?.autor != null && respuesta.nombre && !lista.some(p => p.id === respuesta.autor)) {
      lista.push({ id: respuesta.autor, nombre: respuesta.nombre })
    }
    const datos = {
      id: `co-${crypto.randomUUID()}`, texto: limpio, respuestaA: respuesta?.id ?? null,
      menciones: mencionesDelTexto(limpio, lista, [...elegidos, ...(respuesta?.autor != null ? [respuesta.autor] : [])]),
    }
    setMandando(true)
    try {
      if (archivos.length > 0) await entregasApi.comentarConArchivos(tareaId, datos, archivos.map(e => e.archivo))
      else await entregasApi.comentar(tareaId, datos)
      setTexto('')
      setCursor(0)
      setRespuesta(null)
      archivos.forEach(soltarVista)
      setArchivos([])
      setAvisos([])
      setElegidos([])
      setDescartada(null)
      onComentado()
    } catch (e) {
      toast.error(detalleDeError(e) ?? t('calendario.comentarios.errorAlComentar'))
    } finally {
      setMandando(false)
    }
  }

  return (
    <div
      className="mt-3"
      onFocus={() => { setEnfocado(true); traerMencionables() }}
      onBlur={e => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setEnfocado(false) }}
    >
      {respuesta && (
        <div className="mb-2 flex items-start gap-2 border-l-[3px] border-slate-400 py-0.5 pl-3 text-sm dark:border-slate-500">
          <div className="min-w-0 flex-1">
            <p className={`font-semibold leading-snug ${TEXTO}`}>
              {respuesta.mio
                ? t('calendario.comentarios.respondiendoATi')
                : t('calendario.comentarios.respondiendoA', { nombre: respuesta.nombre ?? t('calendario.comentarios.alguienDelEquipo') })}
            </p>
            {respuesta.texto && <p className={`truncate leading-snug ${TEXTO_SUAVE}`}>«{citaCorta(respuesta.texto, 80)}»</p>}
          </div>
          <button
            type="button"
            onMouseDown={sinSacarElFoco}
            onClick={noResponder}
            aria-label={t('calendario.comentarios.noResponder')}
            title={t('calendario.comentarios.noResponder')}
            className="boton-icono -my-1 shrink-0 rounded"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      )}

      <label htmlFor={id} className="sr-only">{t('calendario.comentarios.escribi')}</label>
      <textarea
        ref={campo}
        id={id}
        value={texto}
        onChange={e => cambiar(e.target.value, e.target.selectionStart ?? e.target.value.length)}
        onSelect={e => setCursor(e.currentTarget.selectionStart ?? 0)}
        onKeyDown={tecla}
        rows={abierto ? 3 : 1}
        maxLength={2000}
        placeholder={t('calendario.comentarios.placeholder')}
        aria-autocomplete="list"
        aria-controls={listaAbierta ? listaId : undefined}
        aria-activedescendant={opcionActiva}
        aria-describedby={listaAbierta ? `${listaId}-ayuda` : undefined}
        // El Esc con la lista abierta la cierra a ella, no a la tarjeta.
        data-lista-de-menciones={listaAbierta ? 'abierta' : undefined}
        className={`${CAMPO} !h-auto min-h-[44px] resize-none py-2.5`}
      />

      {listaAbierta && (
        <div className={`mt-1 overflow-hidden ${RECUADRO}`}>
          <p id={`${listaId}-ayuda`} className="sr-only">{t('calendario.comentarios.ayudaMenciones')}</p>
          {opciones.length > 0 ? (
            <ul id={listaId} role="listbox" aria-label={t('calendario.comentarios.listaDeMenciones')} className="max-h-60 overflow-y-auto overscroll-contain py-1">
              {opciones.map((p, i) => (
                <li
                  key={p.id}
                  id={`${listaId}-${p.id}`}
                  role="option"
                  aria-selected={i === indice}
                  onMouseDown={sinSacarElFoco}
                  onMouseEnter={() => setActivo(i)}
                  onClick={() => elegir(p)}
                  className={`flex min-h-[48px] cursor-pointer items-center gap-2.5 px-3 py-1.5 text-sm sm:min-h-[40px] ${
                    i === indice ? 'bg-slate-100 dark:bg-slate-800' : ''}`}
                >
                  <Iniciales nombre={p.nombre} />
                  <span className={`min-w-0 flex-1 truncate ${TEXTO}`}>
                    <span className="font-semibold">{p.nombre}</span>
                    {p.empresa && <span className={TEXTO_SUAVE}> · {p.empresa}</span>}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p role="status" className={`px-3 py-2.5 text-sm ${TEXTO_SUAVE}`}>
              {nadie ? t('calendario.comentarios.nadieConEseNombre') : t('calendario.comentarios.buscandoPersonas')}
            </p>
          )}
        </div>
      )}

      {archivos.length > 0 && (
        <ul aria-label={t('calendario.comentarios.archivosParaAdjuntar')} className="mt-2 space-y-1.5">
          {archivos.map(a => (
            <li key={`${a.name}-${a.size}`} className={`flex min-h-[48px] items-center gap-2.5 px-2.5 py-1 ${RECUADRO}`}>
              {a.vista
                // eslint-disable-next-line @next/next/no-img-element -- URL local del navegador (blob:)
                ? <img src={a.vista} alt="" className="h-9 w-9 shrink-0 rounded-sm object-cover ring-1 ring-black/10 dark:ring-white/15" />
                : <IconoDe nombre={a.name} />}
              <span className="min-w-0 flex-1 text-sm">
                <span className={`block truncate font-semibold ${TEXTO}`} title={a.name}>{a.name}</span>
                <span className={`block text-xs ${TEXTO_SUAVE}`}>{pesoLegible(a.size)}</span>
              </span>
              <button
                type="button"
                onMouseDown={sinSacarElFoco}
                onClick={() => sacar(a)}
                aria-label={t('calendario.comentarios.sacarArchivo', { nombre: a.name })}
                title={t('calendario.comentarios.sacarArchivo', { nombre: a.name })}
                className="boton-icono shrink-0 rounded"
              >
                <X className="h-4 w-4" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {/* Siempre en la página, aunque el cuadro esté cerrado: al abrirse el
          selector de archivos el campo pierde el foco, y si el selector se
          fuera con el cuadro no llegaría lo elegido. */}
      <input
        ref={selector}
        type="file"
        multiple
        accept={ACEPTA_ADJUNTOS}
        className="sr-only"
        tabIndex={-1}
        aria-hidden
        onChange={e => {
          const nuevos = Array.from(e.target.files ?? [])
          // Vaciarlo: si se elige el mismo archivo otra vez, igual avisa.
          e.target.value = ''
          if (nuevos.length > 0) void sumar(nuevos)
        }}
      />

      {abierto && (
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Boton
            variante="primario"
            onMouseDown={sinSacarElFoco}
            onClick={() => void comentar()}
            disabled={(!texto.trim() && archivos.length === 0) || preparando}
            cargando={mandando}
          >
            {t('calendario.comentarios.comentar')}
          </Boton>
          <Boton
            onMouseDown={sinSacarElFoco}
            onClick={() => selector.current?.click()}
            disabled={archivos.length >= MAX_ADJUNTOS_POR_COMENTARIO || mandando}
            cargando={preparando}
            icono={<Paperclip className="h-4 w-4" aria-hidden />}
            title={t('calendario.comentarios.ayudaAdjuntar', {
              peso: pesoLegible(MAX_BYTES_ADJUNTO), cuantos: MAX_ADJUNTOS_POR_COMENTARIO,
            })}
          >
            {preparando ? t('calendario.comentarios.preparando') : t('calendario.comentarios.adjuntar')}
          </Boton>
        </div>
      )}
      {avisos.map(a => <Aviso key={a} tono="atencion" role="alert" className="mt-2">{a}</Aviso>)}
    </div>
  )
})

/**
 * Arriba de una respuesta, a qué responde: «En respuesta a Lucía Pérez» y el
 * principio del original en un renglón. Tocarlo trae el original a la vista
 * (`onIr`). Si el original ya no está, solo «En respuesta a un comentario».
 */
export function CitaDeRespuesta({ original, onIr }: { original: ComentarioDeTarjeta | null; onIr?: () => void }) {
  const { t } = useTranslation()
  const quien = !original
    ? t('calendario.comentarios.enRespuestaAUnComentario')
    : original.mio
      ? t('calendario.comentarios.enRespuestaATi')
      : t('calendario.comentarios.enRespuestaA', { nombre: original.autorNombre ?? t('calendario.comentarios.alguienDelEquipo') })
  const contenido = (
    <>
      <CornerDownRight className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden />
      <span className="min-w-0 flex-1">
        <span className="font-semibold">{quien}</span>
        {original?.texto && <span className="block truncate">«{citaCorta(original.texto, 90)}»</span>}
      </span>
    </>
  )
  const clase = `mb-1.5 flex w-full items-start gap-1.5 border-l-2 border-slate-300 pl-2 text-left text-xs leading-snug ${TEXTO_SUAVE} dark:border-slate-600`
  return original && onIr ? (
    <button type="button" onClick={onIr} title={t('calendario.comentarios.verOriginal')} className={`${clase} hover:text-slate-900 dark:hover:text-slate-100`}>
      {contenido}
    </button>
  ) : (
    <div className={clase}>{contenido}</div>
  )
}

/** El texto de un comentario con las menciones resaltadas. `nombres`: los de
 *  las personas que el servidor dio por mencionadas en ese comentario. */
export function TextoConMenciones({ texto, nombres }: { texto: string; nombres: string[] }) {
  return (
    <p className="whitespace-pre-line break-words">
      {partesConMenciones(texto, nombres).map((p, i) => (p.mencion
        ? <span key={i} className="font-semibold text-brand-700 dark:text-brand-300">{p.texto}</span>
        : <span key={i}>{p.texto}</span>))}
    </p>
  )
}

/** Lo adjuntado a un comentario: las imágenes en miniatura (tocarlas la abre
 *  entera en otra pestaña) y los demás archivos con su nombre, para bajar. */
export function AdjuntosDelComentario({ adjuntos }: { adjuntos: AdjuntoDeComentario[] }) {
  const { t } = useTranslation()
  if (adjuntos.length === 0) return null
  const imagenes = adjuntos.filter(a => esImagen(a.tipo, a.nombre))
  const otros = adjuntos.filter(a => !esImagen(a.tipo, a.nombre))
  return (
    <div role="group" aria-label={t('calendario.comentarios.archivosDelComentario')} className="mt-2 space-y-2 first:mt-0">
      {imagenes.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {imagenes.map(a => <ImagenAdjunta key={a.id} adjunto={a} />)}
        </div>
      )}
      {otros.length > 0 && (
        <ul className="space-y-1.5">
          {otros.map(a => <li key={a.id}><ArchivoAdjunto adjunto={a} /></li>)}
        </ul>
      )}
    </div>
  )
}

// Las imágenes de los comentarios se piden con la sesión (no hay link
// público), una vez por sesión, y se guardan las últimas en memoria.
const MAX_EN_MEMORIA = 40
const urls = new Map<string, Promise<string>>()
const orden: string[] = []

function urlDeAdjunto(id: string): Promise<string> {
  let promesa = urls.get(id)
  if (!promesa) {
    promesa = adjuntosApi.bajar(id).then(r => URL.createObjectURL(r.data))
    urls.set(id, promesa)
    orden.push(id)
    promesa.catch(() => { urls.delete(id) })
    while (orden.length > MAX_EN_MEMORIA) {
      const vieja = orden.shift()!
      const p = urls.get(vieja)
      urls.delete(vieja)
      void p?.then(u => URL.revokeObjectURL(u)).catch(() => {})
    }
  }
  return promesa
}

function ImagenAdjunta({ adjunto }: { adjunto: AdjuntoDeComentario }) {
  const { t } = useTranslation()
  const lugar = useRef<HTMLSpanElement>(null)
  // Se pide recién cuando se va a ver (en una conversación larga, no todas juntas).
  const [visible, setVisible] = useState(() => typeof IntersectionObserver === 'undefined')
  const [url, setUrl] = useState<string | null>(null)
  const [fallo, setFallo] = useState(false)
  useEffect(() => {
    if (visible || !lugar.current) return
    const io = new IntersectionObserver(es => {
      if (es.some(e => e.isIntersecting)) { setVisible(true); io.disconnect() }
    }, { rootMargin: '200px' })
    io.observe(lugar.current)
    return () => io.disconnect()
  }, [visible])
  useEffect(() => {
    if (!visible) return
    let vivo = true
    urlDeAdjunto(adjunto.id)
      .then(u => { if (vivo) setUrl(u) })
      .catch(() => { if (vivo) setFallo(true) })
    return () => { vivo = false }
  }, [visible, adjunto.id])

  // Si no se pudo traer, queda para bajar con su nombre.
  if (fallo) return <ArchivoAdjunto adjunto={adjunto} />
  if (!url) return <span ref={lugar} className="skeleton block h-24 w-32 shrink-0 rounded-sm" aria-label={adjunto.nombre} />
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      title={t('calendario.comentarios.abrir', { nombre: adjunto.nombre })}
      aria-label={t('calendario.comentarios.abrir', { nombre: adjunto.nombre })}
      className="block max-w-full rounded-sm"
    >
      {/* eslint-disable-next-line @next/next/no-img-element -- URL local del navegador (blob:) */}
      <img src={url} alt={adjunto.nombre} className="max-h-32 max-w-full rounded-sm bg-white object-contain ring-1 ring-black/10 dark:ring-white/15" />
    </a>
  )
}

function ArchivoAdjunto({ adjunto }: { adjunto: AdjuntoDeComentario }) {
  const { t } = useTranslation()
  const [bajando, setBajando] = useState(false)
  async function bajar() {
    if (bajando) return
    setBajando(true)
    try {
      await bajarAdjunto(adjunto.id, adjunto.nombre)
    } catch {
      toast.error(t('calendario.comentarios.noSePudoBajar', { nombre: adjunto.nombre }))
    } finally {
      setBajando(false)
    }
  }
  return (
    <button
      type="button"
      onClick={() => void bajar()}
      disabled={bajando}
      aria-busy={bajando || undefined}
      title={t('calendario.comentarios.bajar', { nombre: adjunto.nombre })}
      aria-label={t('calendario.comentarios.bajar', { nombre: adjunto.nombre })}
      className={`flex min-h-[48px] w-full items-center gap-2.5 rounded border px-2.5 py-1.5 text-left transition-colors hover:bg-slate-50 dark:hover:bg-slate-800 sm:min-h-[40px] ${LINEA}`}
    >
      {bajando ? <Loader2 className="h-5 w-5 shrink-0 animate-spin" aria-hidden /> : <IconoDe nombre={adjunto.nombre} />}
      <span className="min-w-0 flex-1">
        <span className={`block truncate font-semibold ${TEXTO}`}>{adjunto.nombre}</span>
        <span className={`block text-xs ${TEXTO_SUAVE}`}>{pesoLegible(adjunto.tamano)}</span>
      </span>
      <Download className="h-4 w-4 shrink-0 text-brand-700 dark:text-brand-300" aria-hidden />
    </button>
  )
}
