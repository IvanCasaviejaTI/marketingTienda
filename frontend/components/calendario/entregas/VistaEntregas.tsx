'use client'

import { Fragment, useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { Trans, useTranslation } from 'react-i18next'
import { usePathname } from 'next/navigation'
import {
  AlignLeft, ChevronDown, Download, ExternalLink, FileArchive, History, Images, Link2,
  MessageSquareText, Paperclip, Pencil, X,
} from 'lucide-react'
import { toast } from 'sonner'
import { calendarioApi, entregasApi } from '@/lib/api'
import { LO_QUE_HIZO, actividadDeLaTarjeta, loQueTePidieronCambiar, type Actividad } from '@/lib/calendario/actividad'
import {
  camposDe, enviosPorFecha, etiquetaDecision, fechaDelEnvio, fechaYHora, nombreDeFase, pasoEnLaVista, proximoPaso,
  quienesDecidieron, reaperturas, seNombranLasFases, tipoDePieza, versionAnterior,
  type ComentarioDeTarjeta, type DetalleEntregas, type EnvioDeLaTarjeta, type Marca, type Version,
} from '@/lib/calendario/entregas'
import { enLista } from '@/lib/calendario/copiar'
import { rotuloDeMiniatura } from '@/lib/calendario/para-revisar'
import { cuandoVence, fechaCorta, hoyIso } from '@/lib/calendario/fechas'
import { avisoZipSinGuardar, pesoLegible } from '@/lib/calendario/zip'
import { nombreDeVistaPrevia } from '@/lib/calendario/nombres'
import { useCalendario } from '@/lib/calendario/store'
import type { Persona } from '@/lib/calendario/tipos'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import { veCalendario } from '@/lib/alcance'
import { esExterno } from '@/lib/externos'
import { useVistaEntregas, type ModoEntregas } from '@/store/entregas'
import { useAvisos } from '@/store/avisos'
import { useCatalogoDeTipos } from '@/store/tiposDeTarea'
import { detalleSinPedido, pedidoDesdeTexto, pedidoEnLista } from '@/lib/calendario/tipos-de-tarea'
import { avisoDeColumnaAMano, botonDestacadoAlEsperar, defColumna, etiquetaDelTurno, quienLaHaceTexto } from '@/lib/calendario/tablero'
import { llevarALaVista } from '@/lib/scroll'
import { useDialogo } from '../useDialogo'
import { AYUDA, BotonAdjuntar, ListaDeAdjuntos, useAdjuntar } from '../Adjuntos'
import { MAX_ADJUNTOS } from '@/lib/calendario/adjuntos'
import { FormularioEntrega } from './FormularioEntrega'
import { EditarTarjetaSinAccion } from './EditarTarjetaSinAccion'
import { FormularioEntregas } from './FormularioEntregas'
import {
  cambiosDelPedido, esOtraCosa, faltaEnPedido, loDelFormularioDeAntes, nombreDeLoQueSePide, pedidoInicial,
  pedidoSinCatalogo, type PedidoEditable,
} from '@/lib/calendario/cambiar-pedido'
import { ImagenConMarcas, Miniatura, type Pin } from './ImagenConMarcas'
import { LineaDeFases } from './LineaDeFases'
import { SumarArchivos } from './SumarArchivos'
import { Revisor, type SalidaDelRevisor } from './Revisor'
import { FichaDeArchivo } from './FichaDeArchivo'
import { HistorialDePieza } from './HistorialDePieza'
import { EstadoDeImagen, ResumenDeLaRevision, nombreDeArchivo } from './PorImagen'
import { LoAprobadoEnElDrive } from '../LoAprobadoEnElDrive'
import { archivosConHistoria, loQueQuedoDeLaRevision } from '@/lib/calendario/veredictos'
import {
  AdjuntosDelComentario, CampoDeComentario, CitaDeRespuesta, TextoConMenciones, type CampoDeComentarioRef,
} from './Comentarios'
import { urlDeImagen } from './useImagen'
import {
  Aviso, Bloque, Boton, CAJA, CAMPO, Indicador, Iniciales, LINEA, LoQueTePidieronCambiar, NumeroDeMarca, PANEL, RECUADRO, TEXTO, TEXTO_SUAVE,
  claseDeBoton, type TonoDeIndicador,
} from './ui'

function detalleDeError(e: unknown): string | null {
  const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof d === 'string' ? d : null
}

/**
 * La tarjeta, encima de todo: lo que se pidió, en qué está con su botón, lo
 * que mandaron por fecha y los comentarios (ver Resumen). Desde acá se manda
 * a aprobar y se revisa. Vive una sola vez, en el layout: la abren la ficha
 * de la acción, el tablero, "Mis tareas" y los avisos (ver store/entregas.ts).
 */
export default function VistaEntregas() {
  const tareaId = useVistaEntregas(s => s.tareaId)
  if (!tareaId) return null
  return <Contenido key={tareaId} tareaId={tareaId} />
}

/** Una imagen de un envío que se pidió ver desde la actividad (H-184). */
type ImagenPedida = { versionId: string; imagenId: string; vez: number }

/** Cada cuánto pregunta la tarjeta abierta si cambió algo. Era 10 s; Ivan
 *  (24/11/2026): "entregué la entrega 2 y no se me actualizó en mi tarjeta
 *  de Tienda Inglesa instantáneamente, hubo una demora hasta que apareció".
 *  Sin cambios la respuesta es una línea (una consulta chica, ver
 *  `_huella_de_la_tarjeta` en el servidor). */
const SEGUNDOS_ENTRE_VISTAS = 4

function Contenido({ tareaId }: { tareaId: string }) {
  const modo = useVistaEntregas(s => s.modo)
  const setModo = useVistaEntregas(s => s.setModo)
  const cerrar = useVistaEntregas(s => s.cerrar)
  const huboCambios = useVistaEntregas(s => s.huboCambios)
  // Abierta desde el tablero para una sola cosa (entregar o revisar al
  // soltar la tarjeta): al terminar o cancelar, se vuelve al tablero.
  const soloEsto = useVistaEntregas(s => s.soloEsto)
  const { user } = useCurrentUser()
  const pathname = usePathname()
  const [detalle, setDetalle] = useState<DetalleEntregas | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [recarga, setRecarga] = useState(0)
  const [sumandoArchivos, setSumandoArchivos] = useState(false)
  const cajaRef = useRef<HTMLDivElement>(null)
  const cerrarRef = useRef<HTMLButtonElement>(null)
  useDialogo(true, cajaRef, cerrarRef)
  // Revisando, la ✕ y el Esc salen como «Cancelar» del Revisor (31/12/2026).
  const salidaDelRevisor = useRef<SalidaDelRevisor>(null)
  // Los envíos del historial que abrió o cerró quien mira. Acá arriba porque
  // también los abre el costado: tocar una imagen en la actividad lo trae.
  const [enviosTocados, setEnviosTocados] = useState<Record<string, boolean>>({})
  // La imagen que se pidió ver desde la actividad (H-184, 22/12/2026: tocar
  // una marca abría el envío en la imagen 1, aunque la marca estaba en la
  // 2). `vez`: tocar la misma otra vez la vuelve a mostrar.
  const [imagenPedida, setImagenPedida] = useState<ImagenPedida | null>(null)
  const verEnvio = useCallback((versionId: string, imagenId?: string) => {
    setEnviosTocados(t => ({ ...t, [versionId]: true }))
    if (imagenId) setImagenPedida(p => ({ versionId, imagenId, vez: (p?.vez ?? 0) + 1 }))
    window.setTimeout(() => {
      llevarALaVista(document.getElementById(`envio-${versionId}`), { bloque: 'start' })
    }, 60)
  }, [])

  useEffect(() => {
    let vivo = true
    entregasApi.detalle(tareaId)
      .then(({ data }) => { if (vivo) { setDetalle(data); setError(null) } })
      .catch(e => { if (vivo) setError(detalleDeError(e) ?? 'No se pudieron traer las entregas. Probá de nuevo.') })
    return () => { vivo = false }
  }, [tareaId, recarga])

  const version = detalle ? versionEnCurso(detalle) : null
  // Si de verdad hay un formulario abierto (entregar, revisar, configurar).
  // Si no se pudo abrir (falló la carga, la tarjeta ya cambió y no le toca,
  // la versión ya se decidió), se ve el resumen y se tiene que poder cerrar:
  // antes no había X ni Esc y el único botón era "Probar de nuevo".
  const formulario = !!detalle && (
    (modo === 'entregar' && detalle.puedo.entregar)
    || (modo === 'revisar' && detalle.puedo.decidir && !!version)
    || (modo === 'configurar' && detalle.puedo.configurar)
  )
  const sePuedeCerrar = !formulario
  // Revisando de verdad (el Revisor en pantalla): la ✕ y el Esc hacen lo de
  // «Cancelar» (Ivan, 31/12/2026: «Agregá una crucecita arriba a la derecha
  // para cerrarlo. Dejalo con el botón de cancelar»).
  const revisando = formulario && modo === 'revisar'
  const salirDeRevisar = useCallback((conEsc: boolean) => salidaDelRevisor.current?.salir(conEsc), [])

  // Se pone al día sola (Ivan, 20/11/2026: "si se completa una tarea o una
  // entrega y tengo abierta la tarjeta, su estado no se actualiza solo"):
  // mientras se la mira, cada pocos segundos, al volver a la pestaña y
  // (desde el 24/11/2026) al volver a la ventana, pregunta con su huella si
  // cambió (si no, la respuesta es una línea). En medio de entregar, revisar
  // o configurar no: no se le cambia nada a quien está escribiendo.
  const huella = detalle?.huella ?? null
  useEffect(() => {
    if (formulario || !huella) return
    let vivo = true
    // Una pregunta a la vez: si el servidor tarda más que la vuelta, no se
    // amontonan (y la pestaña y la ventana a veces avisan juntas).
    let enVuelo = false
    const mirar = () => {
      if (document.visibilityState !== 'visible' || enVuelo) return
      enVuelo = true
      entregasApi.detalleSiCambio(tareaId, huella)
        .then(({ data }) => {
          if (!vivo || ('sinCambios' in data && data.sinCambios)) return
          setDetalle(data as DetalleEntregas)
          setError(null)
        })
        .catch(() => { /* la próxima vuelta lo vuelve a intentar */ })
        .finally(() => { enVuelo = false })
    }
    const cada = window.setInterval(mirar, SEGUNDOS_ENTRE_VISTAS * 1000)
    document.addEventListener('visibilitychange', mirar)
    window.addEventListener('focus', mirar)
    return () => {
      vivo = false
      window.clearInterval(cada)
      document.removeEventListener('visibilitychange', mirar)
      window.removeEventListener('focus', mirar)
    }
  }, [tareaId, huella, formulario])

  // Abrir la tarjeta es leer sus avisos (H-111, 26/11/2026): los míos de esta
  // tarjeta quedan leídos y el número de la campanita (y el de la barra de
  // abajo del teléfono) se pone al día ya, sin esperar la vuelta del menú.
  // Recién con la tarjeta cargada (la huella), y otra vez si cambia: un aviso
  // que llega mientras se la está mirando también queda leído. El GET de la
  // tarjeta no marca nada: se pregunta cada pocos segundos. Si falla, silencio.
  useEffect(() => {
    if (!huella) return
    let vivo = true
    entregasApi.avisosLeidos(tareaId)
      .then(({ data }) => { if (vivo) useAvisos.getState().setNoLeidos(data.noLeidos) })
      .catch(() => { /* la próxima vuelta del menú trae el número */ })
    return () => { vivo = false }
  }, [tareaId, huella])

  // Escape cierra mirando. Revisando, desde el 31/12/2026 hace lo de
  // «Cancelar», como la ✕: si hay algo sin mandar, pregunta (ver
  // SalidaDelRevisor). Entregando o configurando, se sale con Cancelar. Va en
  // la captura para que no cierre también la ficha que puede estar abajo.
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      // Con la lista de @ abierta, el Esc la cierra a ella y no a la tarjeta
      // (01/12/2026, ver CampoDeComentario).
      if ((e.target as HTMLElement | null)?.dataset?.listaDeMenciones === 'abierta') return
      // Lo que va encima de la tarjeta (la historia de una pieza, 31/12/2026)
      // se cierra con su propio Esc: la tarjeta no.
      if (document.querySelector('[data-encima-de-la-tarjeta]')) return
      e.stopPropagation()
      if (sePuedeCerrar) cerrar()
      else if (revisando) salirDeRevisar(true)
    }
    window.addEventListener('keydown', tecla, true)
    return () => window.removeEventListener('keydown', tecla, true)
  }, [sePuedeCerrar, cerrar, revisando, salirDeRevisar])

  /** Después de entregar, decidir o configurar: se trae todo de nuevo y se
   *  avisa al resto de la pantalla (el calendario, el tablero, Mis tareas). */
  function listo() {
    setSumandoArchivos(false)
    if (soloEsto) cerrar()
    else setModo('ver')
    setRecarga(n => n + 1)
    huboCambios()
    // Si el calendario está en pantalla (se abrió desde la ficha), se pone al
    // día ya. Desde el tablero o Mis tareas no: el calendario se trae solo al
    // volver, y bajar /datos entero (lo más pesado) con cada entrega no sirve.
    if (pathname?.startsWith('/calendario') && useCalendario.getState().rev != null) {
      void useCalendario.getState().sincronizar()
    }
  }

  // La caja ocupa casi toda la pantalla de la notebook, en todos los modos
  // (Ivan, 19/11/2026: "me resulta un poco pequeña la pantalla de aprobación
  // de los materiales. Debería ser más grande el modal (…) el espacio libre
  // da tranquilidad"): la imagen se ve grande y hay aire alrededor. Siempre
  // del mismo tamaño, así no pega un salto al pasar de mirar a entregar o
  // revisar (los formularios van centrados, con un ancho de lectura). En el
  // teléfono, la pantalla entera, como antes. Viendo la tarjeta, al costado
  // van los comentarios y la actividad (17/11/2026, "como tiene Trello en un
  // costado"; desde el 26/11/2026, en su propio panel gris).
  //
  // Revisando, más ancha (Ivan, 31/12/2026: «Agrandá todavía más el modal de
  // corrección de materiales… el width puede ser hasta 90vw. No importa si
  // ocupa casi toda la pantalla»): en pantalla grande hasta el 90 % del ancho,
  // nunca menos que antes (80rem), y lo que gana es de la pieza (el panel de
  // la derecha queda igual). Debajo de xl ya era el 96 %; en el teléfono, la
  // pantalla entera, como siempre. Es el único salto de tamaño, al entrar a
  // revisar: ahí lo que importa es ver la pieza grande.
  const ancho = `sm:h-[94dvh] sm:max-w-[96vw] ${revisando ? 'xl:max-w-[max(80rem,90vw)]' : 'xl:max-w-7xl'}`

  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center sm:items-center sm:p-4">
      <div className="velo animate-fade-in" onClick={() => { if (sePuedeCerrar) cerrar() }} aria-hidden />
      <div
        ref={cajaRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="entregas-titulo"
        tabIndex={-1}
        // La hoja no se desliza nunca: lo que se mueve es lo de adentro. Pero
        // por código sí se corre (un scrollIntoView, un focus) y quedaba
        // corrida para siempre, sin encabezado ni ✕ (H-149, 07/12/2026). Si
        // algo la corre, vuelve a 0.
        onScroll={e => { if (e.currentTarget.scrollTop) e.currentTarget.scrollTop = 0 }}
        // Esquinas casi rectas y sin sombra (26/11/2026): el velo ya la separa.
        className={`relative flex h-[100dvh] w-full animate-sheet-up flex-col overflow-hidden bg-white outline-none dark:bg-slate-900 dark:ring-1 dark:ring-slate-700 sm:animate-scale-in sm:rounded ${ancho}`}
      >
        <Encabezado
          detalle={detalle}
          usuarioId={user?.id ?? null}
          modo={modo}
          onSumar={() => setSumandoArchivos(true)}
          sePuedeCerrar={sePuedeCerrar}
          onCerrar={cerrar}
          onSalirDeRevisar={revisando ? () => salirDeRevisar(false) : undefined}
          cerrarRef={cerrarRef}
        />

        {error && !detalle && (
          <div className="flex flex-1 flex-col items-center justify-center gap-3 p-6 text-center">
            <p className="text-sm text-slate-600 dark:text-slate-300">{error}</p>
            <Boton variante="primario" onClick={() => setRecarga(n => n + 1)}>Probar de nuevo</Boton>
          </div>
        )}
        {!detalle && !error && (
          <div className="flex-1 space-y-4 p-5" role="status" aria-label="Cargando las entregas…">
            <div className="skeleton h-16 rounded" />
            <div className="skeleton h-20 rounded" />
            <div className="skeleton h-64 rounded" />
          </div>
        )}

        {detalle && modo === 'entregar' && detalle.puedo.entregar && (
          <FormularioEntrega detalle={detalle} onListo={listo} onCancelar={() => (soloEsto ? cerrar() : setModo('ver'))} />
        )}
        {detalle && modo === 'revisar' && detalle.puedo.decidir && version && (
          // Por envío (H-095): si la agencia vuelve a mandar mientras se
          // revisa, «Traer lo último» abre el nuevo de cero y ofrece pasarle
          // lo que se había marcado.
          <Revisor
            key={version.id}
            detalle={detalle}
            version={version}
            anterior={versionAnterior(detalle.fases, version)}
            onListo={listo}
            onCancelar={() => (soloEsto ? cerrar() : setModo('ver'))}
            onTraerLoUltimo={() => setRecarga(n => n + 1)}
            salida={salidaDelRevisor}
          />
        )}
        {detalle && modo === 'configurar' && detalle.puedo.configurar && (
          <EditarConfiguracion detalle={detalle} onListo={listo} onCancelar={() => setModo('ver')} />
        )}
        {detalle && (modo === 'ver'
          || (modo === 'entregar' && !detalle.puedo.entregar)
          || (modo === 'revisar' && (!detalle.puedo.decidir || !version))
          || (modo === 'configurar' && !detalle.puedo.configurar)) && (
          <div className="flex min-h-0 flex-1 flex-col lg:flex-row">
            <Resumen
              detalle={detalle}
              // Cambiar la configuración necesita la lista de personas, que es
              // del calendario: con "No lo ve" el servidor no la da y el
              // formulario quedaba sin nombres. A esa persona no se le ofrece.
              puedeConfigurar={detalle.puedo.configurar && veCalendario(user)}
              onRecargar={() => setRecarga(n => n + 1)}
              enviosTocados={enviosTocados}
              imagenPedida={imagenPedida}
              sumandoArchivos={sumandoArchivos}
              onCancelarSumar={() => setSumandoArchivos(false)}
              onListoSumar={() => { setSumandoArchivos(false); setRecarga(n => n + 1); huboCambios() }}
              onAbrirEnvio={(id, abierto) => setEnviosTocados(t => ({ ...t, [id]: abierto }))}
              onVerEnvio={verEnvio}
            />
            {/* En pantalla grande, los comentarios y la actividad al costado,
                en su panel gris; en una chica, van al final (ver Resumen). */}
            <ComentariosYActividad
              detalle={detalle}
              onRecargar={() => setRecarga(n => n + 1)}
              onVerEnvio={verEnvio}
              donde="costado"
              className="hidden min-h-0 lg:block lg:w-[22rem] lg:shrink-0 xl:w-[26rem]"
            />
          </div>
        )}
      </div>
    </div>
  )
}

/** La versión de la fase en curso que está esperando, si hay. */
function versionEnCurso(d: DetalleEntregas): Version | null {
  const fase = d.fases.find(f => f.id === d.resumen.faseActual)
  const ultima = fase?.versiones[fase.versiones.length - 1]
  return ultima && ultima.estado === 'revision' ? ultima : null
}

function Encabezado({ detalle, usuarioId, modo, onSumar, sePuedeCerrar, onCerrar, onSalirDeRevisar, cerrarRef }: {
  detalle: DetalleEntregas | null
  usuarioId: number | null
  modo: ModoEntregas
  onSumar: () => void
  sePuedeCerrar: boolean
  onCerrar: () => void
  /** Revisando (31/12/2026): la ✕ hace lo de «Cancelar» del Revisor. */
  onSalirDeRevisar?: () => void
  cerrarRef: React.Ref<HTMLButtonElement>
}) {
  const hoy = hoyIso()
  const t = detalle?.tarea
  const vencida = t?.vence && t.vence < hoy && detalle?.resumen.momento !== 'aprobada'
  // Vence hoy o mañana (H-132): lo dice con palabras y en ámbar, como la tarjeta.
  const apura = t?.vence && detalle?.resumen.momento !== 'aprobada' ? cuandoVence(t.vence, hoy) : null
  // Lo que es: el tipo de tarea del catálogo ("Mailing", "Pantallas",
  // "Tótem") cuando la tarjeta tiene uno. El tipo de pieza de las entregas
  // los junta a todos en "Otro".
  const { tipos } = useCatalogoDeTipos()
  const queEs = (t?.tipo && tipos?.find(x => x.clave === t.tipo)?.nombre) || (detalle ? tipoDePieza(detalle.tipoPieza).nombre : '')
  const columna = detalle?.columna ? defColumna(detalle.columna) : null
  // Movida a mano a una columna que no es la de su momento (H-093): arriba
  // «Esperando feedback» y el turno «Le toca a la agencia: mandar a aprobar».
  const aMano = detalle ? avisoDeColumnaAMano(detalle.columna, detalle.resumen.momento) : null
  // «La hace», como con una agencia: «Entrega Nao» se leía como un sustantivo.
  const laHace = t?.quienLaHace && t.quienLaHace.tipo !== 'tienda'
    ? quienLaHaceTexto(t.quienLaHace)
    : t?.asignadoA != null ? detalle?.personas[String(t.asignadoA)] ?? 'alguien' : 'nadie todavía'
  return (
    // Como la tarjeta de Trello (26/11/2026): el título grande y abajo una
    // fila de datos, cada uno con su rótulo (en qué columna está, quién la
    // hace y cuándo vence). Lo que se hace con ellos va más abajo.
    <header className="flex shrink-0 flex-wrap items-start gap-3 border-b border-slate-300 px-4 pb-4 pt-4 dark:border-slate-700 sm:flex-nowrap sm:px-6 sm:pt-5">
      <div className="min-w-0 flex-1">
        {detalle ? (
          <>
            {/* Qué es y de qué acción, en texto: sin pastillas (26/11/2026). */}
            <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs font-semibold text-slate-600 dark:text-slate-400">
              <span className="text-slate-800 dark:text-slate-200">{queEs}</span>
              <span aria-hidden>·</span>
              <span className="flex min-w-0 items-center gap-1.5">
                <span className="h-2.5 w-2.5 shrink-0 rounded-[1px] ring-1 ring-inset ring-black/10" style={{ backgroundColor: detalle.accion.color ?? '#cbd5e1' }} />
                <span className="truncate">{detalle.accion.nombre}</span>
              </span>
            </p>
            <h2 id="entregas-titulo" className="mt-1 break-words text-2xl font-semibold leading-tight text-slate-900 dark:text-slate-100">{t?.titulo}</h2>
            <dl className="mt-3 flex flex-wrap gap-x-8 gap-y-2 text-sm">
              {columna && (
                <Dato rotulo="Estado">
                  <span className="flex items-center gap-1.5 font-semibold">
                    <span aria-hidden className={`h-2.5 w-2.5 shrink-0 rounded-[1px] ${columna.punto}`} />
                    {columna.titulo}
                  </span>
                  {aMano && <span className={`mt-0.5 block text-xs ${TEXTO_SUAVE}`}>{aMano}</span>}
                </Dato>
              )}
              <Dato rotulo="La hace">{laHace}</Dato>
              {t?.vence && (
                <Dato rotulo={vencida ? 'Venció' : 'Vence'}>
                  <span className={vencida ? 'font-semibold text-red-700 dark:text-red-400'
                    : apura === 'hoy' || apura === 'manana' ? 'font-semibold text-amber-700 dark:text-amber-400' : ''}>
                    {apura === 'hoy' ? 'hoy' : apura === 'manana' ? 'mañana' : fechaCorta(t.vence, hoy)}
                  </span>
                </Dato>
              )}
            </dl>
          </>
        ) : (
          <h2 id="entregas-titulo" className="text-2xl font-semibold text-slate-900 dark:text-slate-100">Entregas</h2>
        )}
      </div>
      {/* En el teléfono la ✕ va arriba, al lado del título, y el turno con
          sus botones en la fila de abajo: con «Le toca al equipo» y dos
          botones, la ✕ caía sola a una tercera fila (revisión del 15/12/2026).
          En pantalla grande, todo en la esquina como siempre. */}
      {detalle && modo === 'ver' && (
        <div className="order-last flex w-full min-w-0 items-center justify-end sm:order-none sm:w-auto">
          <EstadoCompacto detalle={detalle} usuarioId={usuarioId} onSumar={onSumar} />
        </div>
      )}
      {sePuedeCerrar ? (
        <button ref={cerrarRef} type="button" onClick={onCerrar} className="boton-icono -mr-2 -mt-1 shrink-0 rounded" aria-label="Cerrar las entregas" title="Cerrar (Esc)">
          <X className="h-5 w-5" />
        </button>
      ) : onSalirDeRevisar && (
        // Revisando (31/12/2026): la misma ✕, que hace lo de «Cancelar» (si
        // hay algo sin mandar, abajo pregunta si salir igual).
        <button ref={cerrarRef} type="button" onClick={onSalirDeRevisar} className="boton-icono -mr-2 -mt-1 shrink-0 rounded" aria-label="Cancelar la revisión" title="Cancelar (Esc)">
          <X className="h-5 w-5" />
        </button>
      )}
    </header>
  )
}

/** Un dato del encabezado con su rótulo arriba, en gris («Vence» / «26/11»). */
function Dato({ rotulo, children }: { rotulo: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs font-semibold text-slate-600 dark:text-slate-400">{rotulo}</dt>
      <dd className="mt-0.5 break-words text-slate-900 dark:text-slate-100">{children}</dd>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Mirando
// ---------------------------------------------------------------------------

/**
 * La tarjeta, mirando: la misma para el equipo y para la agencia, en la
 * notebook y en el teléfono. Ivan, 26/11/2026, mirando una tarjeta de
 * verdad: «El pedido de lo que nosotros realizamos al principio de todo
 * debería ser lo que quede más arriba. Acá la imagen queda arriba del pedido
 * y confunde: tenés que andar bajando a ver dónde está el pedido. Es a
 * trasmano para la agencia». Y esa misma tarde, con una tarjeta de Trello al
 * lado: «no diferencia la sección de comentarios de la sección del pedido,
 * está entreverada». Como en Trello, dos columnas que no se mezclan: a la
 * izquierda, sobre blanco, las partes de la tarjeta; a la derecha, en su
 * panel gris, los comentarios y la actividad (ver ComentariosYActividad).
 * Desde el 02/12/2026 cada parte va en su recuadro con una cabecera gris
 * (`Bloque`, en ui.tsx): Ivan, «acá aún no hay divisiones, está todo como en
 * el mismo bloque (…) el resto no tiene contraste». De arriba para abajo, a
 * la izquierda:
 *
 *  1. Lo que se pidió, siempre a la vista, con «Editar» si se puede (ver Pedido).
 *  2. Los archivos del pedido (ver Archivos).
 *  3. Historial, cerrado hasta que la persona elija un envío.
 *
 * En el teléfono, lo mismo apilado: primero todo eso y al final los
 * comentarios y la actividad, con su gris de punta a punta.
 *
 * Sin nada de la IA y sin «Faltan N piezas del pedido» (Ivan: «esos son
 * arreglos que debería darte la IA una vez que vos le ponés revisar tarea,
 * pero no deberían ser arreglos que aparezcan en la tarjeta»): eso vive en la
 * revisión. Sin números (25-26/11: «eliminar entrega 1, entrega 2, entrega
 * 3…»): cada envío se nombra por su fecha. Si volvió con cambios, lo dice el
 * envío correspondiente, dentro del historial: las marcas sobre la imagen y lo que escribió el
 * equipo, sin alarmas.
 *
 * Es lo que se abre al tocar una tarjeta, siempre (Ivan, 19/11/2026: "si yo
 * aprieto arriba de la tarjeta, me abre automáticamente la parte de
 * corrección y no me abre la tarjeta en sí"): mandar y revisar salen del
 * botón de la línea del estado.
 */
function Resumen({ detalle, puedeConfigurar, onRecargar, enviosTocados, imagenPedida, sumandoArchivos, onCancelarSumar, onListoSumar, onAbrirEnvio, onVerEnvio }: {
  detalle: DetalleEntregas
  puedeConfigurar: boolean
  onRecargar: () => void
  /** Los envíos que abrió o cerró quien mira; los demás empiezan cerrados. */
  enviosTocados: Record<string, boolean>
  /** La imagen que se pidió ver desde la actividad (H-184). */
  imagenPedida: ImagenPedida | null
  sumandoArchivos: boolean
  onCancelarSumar: () => void
  onListoSumar: () => void
  onAbrirEnvio: (versionId: string, abierto: boolean) => void
  onVerEnvio: (versionId: string, imagenId?: string) => void
}) {
  const { t } = useTranslation()
  const setModo = useVistaEntregas(s => s.setModo)
  const envios = enviosPorFecha(detalle.fases)
  const versionActual = versionEnCurso(detalle)
  // Volvió con cambios y le toca a quien mira (la agencia): lo que le pidieron
  // cambiar, arriba de todo (H-123, 07/12/2026). Antes había que bajar hasta
  // el historial y abrir el envío. El equipo no lo ve acá: lo pidió él.
  const pidieronCambiar = detalle.puedo.entregar ? loQueTePidieronCambiar(detalle) : null
  // Si se revisó imagen por imagen (31/12/2026), en su lugar: «De los 4 que
  // mandaste, 2 quedaron aprobados y 2 necesitan cambios», con lo que tiene
  // que cambiar cada uno y lo aprobado aparte (no hace falta volver a mandarlo).
  const quedo = detalle.puedo.entregar ? loQueQuedoDeLaRevision(detalle) : null
  const conHistoria = archivosConHistoria(detalle.fases)
  const [historiaDe, setHistoriaDe] = useState<string | null>(null)
  // Mandó y espera la revisión: qué hace cada botón de arriba (H-154,
  // 15/12/2026). La agencia a la que le faltó una pieza tocaba «Mandar otro»
  // y armaba una versión nueva que el equipo revisaba de cero.
  const esperaLaRevision = detalle.puedo.entregar && detalle.resumen.momento === 'revision'
  // «Sumar archivos» se abre abajo de todo lo demás: en el teléfono no se
  // veía y parecía que el botón no hacía nada (H-154). Se trae a la vista
  // moviendo solo la caja que se desliza, nunca con scrollIntoView (H-149:
  // corre la hoja fija del teléfono y la deja desacomodada).
  const sumarRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!sumandoArchivos) return
    // Un cuadro después: que el bloque ya esté pintado y tenga su lugar.
    const cuadro = requestAnimationFrame(() => llevarALaVista(sumarRef.current, { bloque: 'start' }))
    return () => cancelAnimationFrame(cuadro)
  }, [sumandoArchivos])
  return (
    <div className="min-w-0 flex-1 overflow-y-auto overscroll-contain">
      {/* Cada parte en su recuadro (Bloque, 02/12/2026): ya se separan por
          el borde, no hace falta tanto aire entre una y otra. */}
      <div className="space-y-4 px-4 py-5 sm:px-6 sm:py-6 lg:space-y-6">
        {esperaLaRevision && (
          <p className={`text-sm ${TEXTO_SUAVE}`}>
            <Trans i18nKey="calendario.entrega.sumarOMandar" components={{ strong: <strong className={TEXTO} /> }} />
          </p>
        )}
        {quedo ? (
          <ResumenDeLaRevision quedo={quedo} onVer={onVerEnvio} onHistoria={setHistoriaDe} tieneHistoria={id => conHistoria.has(id)} />
        ) : pidieronCambiar && <LoQueTePidieronCambiar pedido={pidieronCambiar} />}
        {historiaDe && <HistorialDePieza archivoId={historiaDe} onCerrar={() => setHistoriaDe(null)} />}
        {/* Lo aprobado, al Drive (0143, 01/01/2027): la carpeta de su acción, con lo de esta tarjeta. Solo el equipo. */}
        <LoAprobadoEnElDrive tareaId={detalle.tarea.id} recarga={detalle.huella ?? null} />
        <Pedido detalle={detalle} onEditar={puedeConfigurar ? () => setModo('configurar') : undefined} />
        <Archivos detalle={detalle} onRecargar={onRecargar} />
        {sumandoArchivos && versionActual && detalle.puedo.sumar && (
          <div ref={sumarRef}>
            <Bloque tono="archivos" icono={<Paperclip />} titulo={t('calendario.entrega.sumarArchivos')}>
              <SumarArchivos detalle={detalle} version={versionActual} onListo={onListoSumar} onCancelar={onCancelarSumar} />
            </Bloque>
          </div>
        )}
        {envios.length > 0 && (
          <Historial detalle={detalle} envios={envios} tocados={enviosTocados} imagenPedida={imagenPedida} onAbrir={onAbrirEnvio} onRecargar={onRecargar} />
        )}

        {/* Una tarjeta sin acción (24/11/2026) no tiene ficha en el calendario:
            su nombre, su fecha y su responsable se cambian acá. */}
        {puedeConfigurar && detalle.accion.sinAccion && <EditarTarjetaSinAccion detalle={detalle} onListo={onRecargar} />}
      </div>

      {/* En pantalla chica, los comentarios y la actividad van acá, al final,
          en su gris de punta a punta; en grande, al costado. */}
      <ComentariosYActividad detalle={detalle} onRecargar={onRecargar} onVerEnvio={onVerEnvio} donde="abajo" className="lg:hidden" />
    </div>
  )
}

/** El turno y las acciones principales, compactos en la esquina del encabezado. */
function EstadoCompacto({ detalle, usuarioId, onSumar }: {
  detalle: DetalleEntregas
  usuarioId: number | null
  onSumar: () => void
}) {
  const { t } = useTranslation()
  const setModo = useVistaEntregas(s => s.setModo)
  const { resumen, tarea, puedo } = detalle
  const nombreDe = (id: number | null) => (id != null ? detalle.personas[String(id)] : null) ?? 'alguien'
  const enCurso = versionEnCurso(detalle)
  const paso = pasoEnLaVista(
    proximoPaso(resumen, tarea.asignadoA, usuarioId, nombreDe, puedo.decidir && !puedo.comoRespaldo, {
      entregoYo: puedo.entregar, hace: tarea.quienLaHace,
    }),
    puedo.decidir, usuarioId != null && enCurso?.subidaPor === usuarioId,
  )
  const mandar = paso.accion === 'entregar' && puedo.entregar
  const mandaOtro = puedo.entregar && resumen.momento === 'revision'
  const revisar = puedo.decidir && resumen.momento === 'revision'
  // La agencia que mandó y espera ve «Le toca al equipo», no «En espera» (H-158).
  const estado = t(`calendario.turno.${etiquetaDelTurno(paso.aQuien, resumen.momento, puedo.entregar)}`)
  // Mientras espera, «Mandar otro» va secundario: «Sumar archivos» se
  // destaca solo si al envío le faltaron piezas (H-154).
  const sumarDestacado = botonDestacadoAlEsperar(enCurso?.faltan) === 'sumar'

  return (
    <div className="flex max-w-full flex-wrap items-center justify-end gap-1.5">
      {/* Un estado, no un botón (H-185): con caja y borde parecía uno más al
          lado de «Volver a mandar» o «Revisar», y tocarlo no hacía nada. */}
      <span className={`flex min-h-9 items-center gap-2 px-1 text-xs font-semibold ${
        paso.aQuien === 'vos' ? 'text-brand-700 dark:text-brand-300' : 'text-slate-600 dark:text-slate-300'
      }`}>
        <span aria-hidden className={`h-2 w-2 rounded-full ${paso.aQuien === 'vos' ? 'bg-brand-600' : 'bg-slate-400'}`} />
        {estado}
      </span>
      {mandar && (
        <Boton variante="primario" onClick={() => setModo('entregar')} className="min-h-9 px-2.5 text-xs">
          {resumen.momento === 'cambios' ? 'Volver a mandar' : 'Entregar'}
        </Boton>
      )}
      {mandaOtro && puedo.sumar && (
        <Boton variante={sumarDestacado ? 'primario' : 'secundario'} onClick={onSumar} className="min-h-9 px-2.5 text-xs">
          {t('calendario.entrega.sumarArchivos')}
        </Boton>
      )}
      {mandaOtro && (
        <Boton onClick={() => setModo('entregar')} className="min-h-9 px-2.5 text-xs">{t('calendario.entrega.mandarOtro')}</Boton>
      )}
      {revisar && (
        <Boton variante={puedo.comoRespaldo ? 'secundario' : 'primario'} onClick={() => setModo('revisar')} className="min-h-9 px-2.5 text-xs">
          Revisar
        </Boton>
      )}
    </div>
  )
}

/**
 * Los comentarios y la actividad de la tarjeta, como en Trello (17/11/2026:
 * "deberíamos tener una opción de poner comentario como tiene Trello en un
 * costado, para así poder explicar cambios y cosas así"; 26/11/2026, con una
 * tarjeta de Trello al lado: «no diferencia la sección de comentarios de la
 * sección del pedido, está entreverada»). Su propio panel gris, con su borde
 * y su título; el campo para escribir arriba y, abajo, del más nuevo al más
 * viejo, cada comentario en su recuadro blanco con el círculo de iniciales,
 * el nombre y la hora. La actividad va mezclada por fecha: cada envío con sus
 * imágenes adentro (tocarlas lo abre en «Historial»), lo que se decidió
 * y cada reapertura (lib/calendario/actividad.ts). Los ve y los escribe
 * cualquiera que ve la tarjeta: el equipo y el tablero al que va; a los demás
 * les llega a la campanita.
 *
 * Desde el 01/12/2026 cada comentario se puede responder, en el texto se
 * menciona con @ y se le adjuntan archivos (ver Comentarios.tsx). La
 * respuesta va en la misma lista, con a qué responde arriba.
 */
function ComentariosYActividad({ detalle, onRecargar, onVerEnvio, donde, className = '' }: {
  detalle: DetalleEntregas
  onRecargar: () => void
  onVerEnvio: (versionId: string, imagenId?: string) => void
  /** Al costado (notebook: su columna, que se desplaza sola) o abajo, al
   *  final de todo (teléfono: el gris de punta a punta). */
  donde: 'costado' | 'abajo'
  className?: string
}) {
  const { t } = useTranslation()
  const actividad = actividadDeLaTarjeta(detalle.fases, detalle.comentarios ?? [])
  const campo = useRef<CampoDeComentarioRef>(null)
  const id = `comentar-${detalle.tarea.id}-${donde}`
  const nombreDe = (quien: number | null) => (quien != null ? detalle.personas[String(quien)] : null) ?? 'Alguien'
  const comentarios = new Map((detalle.comentarios ?? []).map(c => [c.id, c]))
  // Cada comentario tiene su lugar en la lista: la cita de una respuesta lo
  // trae a la vista. Con «donde»: hay dos paneles (uno escondido).
  const lugarDe = (comentarioId: string) => `${donde}-comentario-${comentarioId}`
  const irAlComentario = (comentarioId: string) => {
    const el = document.getElementById(lugarDe(comentarioId))
    llevarALaVista(el, { bloque: 'center' })
    el?.focus({ preventScroll: true })
  }

  const lugar = donde === 'costado'
    ? 'overflow-y-auto overscroll-contain border-l px-5 py-5'
    : 'border-t px-4 pt-5 pb-[max(1.5rem,env(safe-area-inset-bottom))] sm:px-6'
  return (
    <section aria-labelledby={`${id}-titulo`} className={`${PANEL} ${LINEA} ${lugar} ${className}`}>
      <div className="flex min-h-[32px] items-center gap-3">
        <MessageSquareText aria-hidden className="h-[18px] w-[18px] shrink-0 text-slate-700 dark:text-slate-300" />
        <h3 id={`${id}-titulo`} className={`text-base font-semibold leading-snug ${TEXTO}`}>{t('calendario.comentarios.titulo')}</h3>
      </div>

      <CampoDeComentario ref={campo} tareaId={detalle.tarea.id} id={id} onComentado={onRecargar} />

      {actividad.length === 0 ? (
        <p className={`mt-4 text-sm ${TEXTO_SUAVE}`}>Todavía no hay comentarios. Usalos para explicar cambios o hacer preguntas.</p>
      ) : (
        <ol className="mt-5 space-y-5">
          {actividad.map(a => (
            <Suceso
              key={a.clave}
              a={a}
              nombreDe={nombreDe}
              onVerEnvio={onVerEnvio}
              lugar={a.tipo === 'comentario' ? lugarDe(a.id) : undefined}
              original={a.tipo === 'comentario' && a.respuestaA ? comentarios.get(a.respuestaA) ?? null : undefined}
              onIrAlOriginal={a.tipo === 'comentario' && a.respuestaA && comentarios.has(a.respuestaA)
                ? () => irAlComentario(a.respuestaA!) : undefined}
              nombresMencionados={a.tipo === 'comentario'
                ? a.menciones.map(m => detalle.personas[String(m)]).filter((n): n is string => !!n) : []}
              onResponder={a.tipo === 'comentario' && !a.mio
                ? () => { const c = comentarios.get(a.id); if (c) campo.current?.responder(c) } : undefined}
            />
          ))}
        </ol>
      )}
    </section>
  )
}

/** Un comentario o algo que pasó, como un comentario de Trello: el círculo
 *  de iniciales, el nombre (con lo que hizo) y la hora, y abajo, en su
 *  recuadro, lo que dijo o lo que mandó. Un comentario lleva además a qué
 *  responde, las menciones resaltadas, lo adjuntado y «Responder» (01/12/2026). */
function Suceso({ a, nombreDe, onVerEnvio, lugar, original, onIrAlOriginal, nombresMencionados = [], onResponder }: {
  a: Actividad
  nombreDe: (quien: number | null) => string
  onVerEnvio: (versionId: string, imagenId?: string) => void
  /** El id del renglón (para traer un comentario a la vista). */
  lugar?: string
  /** El comentario al que responde: null si ya no está; undefined si no responde a ninguno. */
  original?: ComentarioDeTarjeta | null
  onIrAlOriginal?: () => void
  nombresMencionados?: string[]
  onResponder?: () => void
}) {
  const { t } = useTranslation()
  const nombre = a.tipo === 'comentario' ? (a.nombre ?? (a.mio ? 'Vos' : 'Alguien del equipo')) : nombreDe(a.quien)
  const hizo = a.tipo === 'comentario' ? null : a.tipo === 'decision' ? LO_QUE_HIZO[a.decision] : LO_QUE_HIZO[a.tipo]
  const cuando = fechaDelEnvio(a.fecha)
  let cuerpo: ReactNode = null
  if (a.tipo === 'comentario') {
    cuerpo = (
      <>
        {original !== undefined && <CitaDeRespuesta original={original} onIr={onIrAlOriginal} />}
        {a.texto && <TextoConMenciones texto={a.texto} nombres={nombresMencionados} />}
        <AdjuntosDelComentario adjuntos={a.adjuntos} />
      </>
    )
  } else if (a.tipo === 'reapertura') {
    cuerpo = <p className="whitespace-pre-line break-words">{a.motivo}</p>
  } else if (a.tipo === 'envio') {
    cuerpo = (
      <div className="space-y-2">
        {a.nota && <p className="whitespace-pre-line break-words">{a.nota}</p>}
        {a.imagenes.length > 0 && (
          // Cada imagen abre el envío en esa imagen (H-184: abría siempre la primera).
          <div className="flex max-w-full flex-wrap items-start gap-2">
            {a.imagenes.map((im, i) => (
              <button
                key={im}
                type="button"
                onClick={() => onVerEnvio(a.versionId, im)}
                title="Ver esta imagen en el historial"
                aria-label={`Ver la imagen ${i + 1} de este envío en el historial`}
                className="max-w-full rounded-sm text-left"
              >
                <Miniatura imagenId={im} etiqueta={`Imagen ${i + 1}`} entera perezosa className="max-h-24 max-w-full" />
              </button>
            ))}
          </div>
        )}
        {a.cuantas > 0 && a.imagenes.length === 0 && <p className={TEXTO_SUAVE}>Las imágenes ya se borraron.</p>}
        {(a.link || a.zip) && (
          <p className={`break-words ${TEXTO_SUAVE}`}>
            {a.zip && <>Con el ZIP «{a.zip}»{a.link ? ' y ' : ''}</>}
            {a.link && (
              <a href={a.link} target="_blank" rel="noopener noreferrer" className="font-semibold text-brand-700 underline underline-offset-2 dark:text-brand-300">
                {a.zip ? 'un link' : 'Abrir el link'}
              </a>
            )}
          </p>
        )}
      </div>
    )
  } else if (a.comentario || a.marcas > 0) {
    // Lo que se pidió con cada marca, con su número y su imagen (H-184,
    // 22/12/2026: decía solo «1 marca en la imagen» y el texto no aparecía
    // en ningún lado). Tocar una abre el envío justo en esa imagen.
    cuerpo = (
      <div className="space-y-1.5">
        {a.comentario && <p className="whitespace-pre-line break-words">{a.comentario}</p>}
        {a.marcasPedidas.length > 0 && (
          <ol className="space-y-0.5" aria-label={a.marcas === 1 ? '1 marca en la imagen' : `${a.marcas} marcas en la imagen`}>
            {a.marcasPedidas.map(m => (
              <li key={m.id}>
                <button
                  type="button"
                  onClick={() => onVerEnvio(a.versionId, m.imagenId)}
                  title="Ver la marca en la imagen"
                  className="-mx-1 flex min-h-[32px] w-[calc(100%+0.5rem)] items-start gap-2 rounded-sm px-1 py-1 text-left hover:bg-slate-100 dark:hover:bg-slate-800"
                >
                  <NumeroDeMarca numero={m.numero} className="mt-px !h-5 !min-w-[1.25rem]" />
                  <span className="min-w-0 break-words">
                    {m.imagen != null && <span className={TEXTO_SUAVE}>Imagen {m.imagen}: </span>}
                    {m.texto}
                  </span>
                </button>
              </li>
            ))}
          </ol>
        )}
      </div>
    )
  }
  return (
    <li id={lugar} tabIndex={lugar ? -1 : undefined} className="flex gap-3 rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-brand-500">
      <Iniciales nombre={nombre === 'Vos' ? null : nombre} />
      <div className="min-w-0 flex-1">
        <p className={`text-sm leading-snug ${TEXTO}`}>
          <span className="font-semibold">{nombre}</span>
          {hizo && <> {hizo}</>}
          {cuando && (
            <time dateTime={a.fecha ?? undefined} className={`ml-2 whitespace-nowrap text-xs ${TEXTO_SUAVE}`}>{cuando}</time>
          )}
        </p>
        {cuerpo != null && <div className={`mt-1.5 px-3 py-2.5 text-sm leading-relaxed ${TEXTO} ${RECUADRO}`}>{cuerpo}</div>}
        {onResponder && (
          <Boton
            variante="sutil"
            onClick={onResponder}
            aria-label={t('calendario.comentarios.responderA', { nombre })}
            className="-ml-2 mt-0.5"
          >
            {t('calendario.comentarios.responder')}
          </Boton>
        )}
      </div>
    </li>
  )
}

/**
 * Reabrir una pieza que ya estaba aprobada, con lo que hay que cambiar.
 *
 * Pedido de Ivan (17/11/2026): con la entrega aprobada "no aparece algo para
 * evaluar, un cuadro de texto o algo donde poder escribir algo para que
 * podamos volver para atrás el arte". Vuelve a En proceso y le avisa a quien
 * la hace, con el texto, que queda en «Lo que se pidió» con su fecha
 * («Reabierta el 26/11: …»). Por dentro abre otra fase; hasta el 26/11/2026
 * se llamaba «Entrega 2», «Entrega 3»… y se mostraba.
 */
function DevolverAprobada({ tareaId, onListo }: { tareaId: string; onListo: () => void }) {
  const huboCambios = useVistaEntregas(s => s.huboCambios)
  const [abierto, setAbierto] = useState(false)
  const [texto, setTexto] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function devolver() {
    const comentario = texto.trim()
    if (!comentario || enviando) return
    setEnviando(true)
    try {
      await entregasApi.devolver(tareaId, comentario)
      toast.success('Reabierta: le avisamos a quien la hace.')
      setTexto('')
      setAbierto(false)
      onListo()
      huboCambios()
      if (useCalendario.getState().rev != null) void useCalendario.getState().sincronizar()
    } catch (e) {
      toast.error(detalleDeError(e) ?? 'No se pudo reabrir. Probá de nuevo.')
    } finally {
      setEnviando(false)
    }
  }

  if (!abierto) {
    return (
      <div>
        <Boton onClick={() => setAbierto(true)}>Reabrir para otro cambio</Boton>
      </div>
    )
  }
  return (
    <div className="max-w-3xl space-y-2">
      <label htmlFor={`devolver-${tareaId}`} className={`block text-sm font-semibold ${TEXTO}`}>
        ¿Qué hay que cambiar?
      </label>
      <textarea
        id={`devolver-${tareaId}`}
        value={texto}
        onChange={e => setTexto(e.target.value)}
        rows={3}
        maxLength={5000}
        autoFocus
        placeholder="Por ejemplo: cambió el precio, ahora es 2x1."
        className={`${CAMPO} !h-auto py-2`}
      />
      <p className={`text-xs ${TEXTO_SUAVE}`}>
        Vuelve a «En proceso» y le llega el aviso a quien la hace, con este texto.
      </p>
      <div className="flex flex-wrap gap-2">
        {/* Rojo como «Pedir cambios»: reabrir es pedir otro cambio. */}
        <Boton variante="peligro" onClick={() => void devolver()} disabled={!texto.trim()} cargando={enviando}>
          Reabrir
        </Boton>
        <Boton onClick={() => { setAbierto(false); setTexto('') }}>Cancelar</Boton>
      </div>
    </div>
  )
}

/** Cómo quedó cada envío, en una palabra con su cuadradito (Indicador, en
 *  ui.tsx). El rojo es solo para el que volvió con cambios (Ivan,
 *  19/11/2026: "está bueno que aparezca en rojo para resaltar que son
 *  cambios"); lo demás, sin color de más. */
type ComoSeVe = { texto: string; tono: TonoDeIndicador; hueco?: boolean }
const ESTADO_VERSION: Record<Version['estado'], ComoSeVe> = {
  revision: { texto: 'En revisión', tono: 'gris', hueco: true },
  aprobada: { texto: 'Aprobado', tono: 'verde' },
  cambios: { texto: 'Volvió con cambios', tono: 'rojo' },
  // El OK para avanzar con lo que falta (25/11/2026): no es «Aprobado».
  avanzar: { texto: 'OK para avanzar', tono: 'verde', hueco: true },
  // La agencia mandó otro antes de que lo revisaran (25/11/2026, ir y venir).
  reemplazada: { texto: 'Lo reemplazó otro envío', tono: 'gris' },
}
/** Cómo sigue la palabra del estado con quién lo decidió (H-113): «Aprobado
 *  por Lucía y Juan», «Volvió con cambios que pidió Lucía», «OK para avanzar
 *  de Lucía». */
const POR_QUIEN: Partial<Record<Version['estado'], string>> = { aprobada: 'por', cambios: 'que pidió', avanzar: 'de' }

/** «Envío del 26/11, 14:32»: cómo se nombra un envío (26/11/2026; antes,
 *  «Versión 3»). Con fases armadas a mano, adelante la fase («Arte final ·
 *  Envío del…»). */
function nombreDelEnvio(detalle: DetalleEntregas, version: Version): string {
  const fecha = fechaDelEnvio(version.fecha)
  const fase = nombreDeFase(detalle.fases.find(f => f.id === version.faseId), detalle.fases)
  return `${fase ? `${fase} · ` : ''}${fecha ? `Envío del ${fecha}` : 'Envío'}`
}

/**
 * Lo que vino en un envío, grande: la imagen con sus marcas, las otras
 * imágenes como miniaturas y, abajo, de dónde bajar el original y la vista
 * previa. La usa cada envío del «Historial» al abrirse. El original es
 * el ZIP que mandó la agencia, si vino (19/11/2026: se guarda tal cual), o
 * el link.
 */
function VersionGrande({ detalle, version, activa, onElegir, grandeRef, claseImagen = 'max-h-[64vh]' }: {
  detalle: DetalleEntregas
  version: Version
  /** La imagen que se mira (la elige el envío: también las marcas de abajo
   *  y la actividad del costado). */
  activa: string | null
  onElegir: (imagenId: string) => void
  /** Lo que se trae a la vista al elegir otra imagen (H-127). */
  grandeRef: React.Ref<HTMLDivElement>
  /** El alto máximo de la imagen. */
  claseImagen?: string
}) {
  const pines: Pin[] = version.marcas.filter(m => m.imagenId === activa).map(m => ({
    clave: m.id, numero: m.numero, x: m.x, y: m.y, texto: m.texto, tono: m.corregida ? 'corregida' : 'cambio',
  }))
  const todasPurgadas = version.imagenes.length > 0 && version.imagenes.every(i => i.purgada)
  const vivas = version.imagenes.filter(i => !i.purgada)
  const [bajando, setBajando] = useState(false)
  const { user } = useCurrentUser()
  // A quien la hizo (o a la agencia) no se le dice que se la pida a sí misma.
  const laHizoQuienMira = esExterno(user) || (user?.id != null && user.id === version.subidaPor)
  // El ZIP de la ronda, si vino; `guardado` en false si no había lugar.
  const zip = version.zip ?? null
  // Cada archivo del envío con su nombre (02/12/2026; vacía en los de antes).
  const archivos = version.archivos ?? []
  // Lo que va bajando el ZIP (0 a 1), o null si no se está bajando.
  const [bajandoZip, setBajandoZip] = useState<number | null>(null)
  // Imagen por imagen (31/12/2026): lo que venía aprobado de antes y el reloj
  // de cada archivo que tiene historia.
  const arrastrados = version.arrastrados ?? []
  const conHistoria = archivosConHistoria(detalle.fases)
  const [historiaDe, setHistoriaDe] = useState<string | null>(null)

  /** Bajar el ZIP original del envío (19/11/2026, Ivan: "cuando lo subís
   *  deberías de subir la carpeta comprimida"): el que mandó la agencia, con
   *  los archivos de adentro ya nombrados por la plataforma (02/12/2026) y
   *  su nombre. Viaja con la sesión, como las imágenes. */
  async function bajarZip() {
    if (!zip || bajandoZip !== null) return
    setBajandoZip(0)
    try {
      const { data } = await entregasApi.zip(version.id, f => setBajandoZip(f))
      const url = URL.createObjectURL(data)
      const a = document.createElement('a')
      a.href = url
      a.download = zip.nombre
      document.body.appendChild(a)
      a.click()
      a.remove()
      // Que el navegador alcance a empezar la descarga antes de soltarlo.
      setTimeout(() => URL.revokeObjectURL(url), 60_000)
    } catch {
      toast.error('No se pudo bajar el ZIP. Probá de nuevo.')
    } finally {
      setBajandoZip(null)
    }
  }

  /** Bajar las imágenes de este envío (16/11/2026: "para no andar pidiéndolos
   *  por mail"). Son las mismas imágenes comprimidas que se ven (no se guarda
   *  nada nuevo: la base es de 500 MB): sirven para revisar, no para
   *  publicar. El archivo final es el original, que es el ZIP (si vino) o el
   *  link; por eso el botón dice qué es lo que baja. */
  async function descargar() {
    setBajando(true)
    try {
      // «Ciberlunes - Banners - Envío del 26-11, 14-32 - vista previa.jpg»: sin «v3».
      const base = `${detalle.tarea.titulo} - ${nombreDelEnvio(detalle, version)} - vista previa`.replace(/[\\/:*?"<>|]+/g, '-')
      for (const [i, im] of vivas.entries()) {
        const url = await urlDeImagen(im.id, 'grande')
        const a = document.createElement('a')
        a.href = url
        // Desde el 02/12/2026, con el nombre de su archivo: «Header (web)
        // 1920x416 - vista previa.jpg» (las páginas de un PDF, «- pagina 2»).
        // Los envíos de antes, como siempre.
        const archivo = archivos.find(x => x.id === im.archivo)
        const paginas = archivo ? vivas.filter(x => x.archivo === archivo.id) : []
        a.download = archivo
          ? nombreDeVistaPrevia(archivo.nombre, archivo.clase === 'pdf' ? paginas.indexOf(im) + 1 : null)
          : vivas.length > 1 ? `${base} - ${i + 1}.jpg` : `${base}.jpg`
        document.body.appendChild(a)
        a.click()
        a.remove()
      }
      // Con varias, el navegador puede preguntar (o bloquear sin decir nada)
      // si se permiten varias descargas: no se da por hecho que bajaron todas.
      toast.success(vivas.length === 1
        ? 'Empezó a bajar la vista previa.'
        : `Empezaron a bajar ${vivas.length} imágenes: si el navegador pregunta, permití descargar varios archivos.`)
    } catch {
      toast.error('No se pudieron bajar las imágenes. Probá de nuevo.')
    } finally {
      setBajando(false)
    }
  }

  return (
    <div className="space-y-2">
      {todasPurgadas ? (
        <Aviso>
          Las imágenes de este envío ya se borraron (se guardan hasta un tiempo después de terminada la acción). Quedan las marcas y las decisiones.
        </Aviso>
      ) : activa ? (
        <div ref={grandeRef} className="scroll-mt-4">
          <ImagenConMarcas imagenId={activa} pines={pines} claseImagen={claseImagen} etiqueta={nombreDelEnvio(detalle, version)} ronda={vivas.map(i => i.id)} />
        </div>
      ) : null}

      {!todasPurgadas && version.imagenes.length > 1 && (
        // Cada miniatura dice qué pieza es (H-114, 26/11/2026: decían solo la
        // medida, y porque las de prueba la traen escrita adentro).
        <div className="flex justify-center gap-2 overflow-x-auto pb-1">
          {version.imagenes.map((im, i) => {
            const que = rotuloDeMiniatura(im, archivos)
            const elegida = im.id === activa
            return (
              <button key={im.id} type="button" onClick={() => onElegir(im.id)} aria-pressed={elegida}
                aria-label={`Ver la imagen ${i + 1}${que ? `: ${que}` : ''}`} title={que ?? undefined}
                className={`flex w-20 shrink-0 flex-col items-center gap-1 rounded-sm text-center ${elegida ? '' : 'opacity-70 hover:opacity-100'}`}>
                <span className={`rounded-sm p-0.5 ${elegida ? 'ring-2 ring-brand-600' : ''}`}>
                  <Miniatura imagenId={im.id} etiqueta={`Imagen ${i + 1}`} className="h-14 w-14" />
                </span>
                {que && (
                  <span className={`line-clamp-2 w-full break-words text-xs leading-tight ${elegida ? 'font-semibold text-brand-700 dark:text-brand-300' : TEXTO_SUAVE}`}>
                    {que}
                  </span>
                )}
              </button>
            )
          })}
        </div>
      )}

      {/* Un envío que vino solo con un link (16/11/2026: "imágenes y/o un link"). */}
      {version.imagenes.length === 0 && version.link && (
        <a href={version.link} target="_blank" rel="noopener noreferrer" title={version.link}
          className={`flex min-h-[48px] items-center gap-2 px-3 text-sm font-semibold text-brand-700 transition-colors hover:border-brand-500 dark:text-brand-300 sm:min-h-[44px] ${CAJA}`}>
          <Link2 className="h-4 w-4 shrink-0" /> <span className="min-w-0 truncate">Materiales en el link: {version.link}</span>
        </a>
      )}

      {/* De dónde bajar. 44 px para el dedo en el teléfono; en la compu, más
          chicos. Primero el original: el ZIP que mandó la agencia, si vino
          (19/11/2026), o el link. Después la vista previa, que se dice qué
          es, para que nadie publique una imagen achicada creyendo que es el
          archivo final. */}
      {(zip || (version.imagenes.length > 0 && (version.link || vivas.length > 0))) && (
        // De a links, sin cajas: el original en azul (es lo que se baja), lo demás en gris.
        <div className={`-ml-2 flex flex-wrap items-center gap-x-1 gap-y-1 text-xs ${TEXTO_SUAVE}`}>
          {zip?.guardado && (
            <Boton
              variante="link"
              onClick={() => void bajarZip()}
              cargando={bajandoZip !== null}
              icono={<FileArchive className="h-4 w-4" aria-hidden />}
              title={zip.renombrado
                ? `El original de este envío, con cada archivo nombrado por su pieza y su medida: ${zip.nombre}`
                : `El original de este envío: ${zip.nombre}`}
            >
              {bajandoZip !== null && bajandoZip > 0
                ? `Bajando el ZIP… ${Math.round(bajandoZip * 100)}%`
                : `Bajar el ZIP (${pesoLegible(zip.tamano)})`}
            </Boton>
          )}
          {version.link && version.imagenes.length > 0 && (
            <a
              href={version.link}
              target="_blank"
              rel="noopener noreferrer"
              className={claseDeBoton(zip?.guardado ? 'sutil' : 'link')}
              title={`El link que dejaron: ${version.link}`}
            >
              {/* Con el ZIP guardado, el original es el ZIP: el link es uno más. */}
              <ExternalLink className="h-4 w-4" aria-hidden /> {zip?.guardado ? 'Abrir el link' : todasPurgadas ? 'Abrir el original' : 'Bajar el original'}
            </a>
          )}
          {vivas.length > 0 && (
            <Boton
              variante="sutil"
              onClick={() => void descargar()}
              cargando={bajando}
              icono={<Download className="h-4 w-4" aria-hidden />}
              title="Las imágenes de este envío, achicadas para revisar (1600 px, JPEG): no son el archivo final"
            >
              Vista previa (1600 px)
            </Boton>
          )}
          {zip && !zip.guardado ? (
            // No había lugar al mandarlo (el tope de los ZIP o la base): el
            // envío quedó, el ZIP no (y no se borra nada para hacerle lugar).
            <span className="px-2 font-medium text-amber-800 dark:text-amber-300">
              {avisoZipSinGuardar(!!version.link, laHizoQuienMira)}
            </span>
          ) : zip && zip.renombrado === false ? (
            // Hacía falta renombrar lo de adentro y no se pudo (02/12/2026): se
            // guardó como vino; los nombres nuevos igual están abajo.
            <span className="px-2 font-medium text-amber-800 dark:text-amber-300">
              El ZIP quedó con los nombres que traía (tiene contraseña o un formato raro).
            </span>
          ) : !zip && !version.link && vivas.length > 0 && (
            <span className="px-2">
              {laHizoQuienMira ? 'Sin link al original: lo que se baja es la vista previa.' : 'Sin link al original: pedíselo a quien la hace.'}
            </span>
          )}
        </div>
      )}

      {/* Los archivos del envío con el nombre que les puso la plataforma
          (02/12/2026, Ivan: «los nombres de los archivos deben ser
          descriptivos realmente de lo que son esos banners»): la pieza, la
          medida y, en Destacados, el SKU; con qué nombre llegó cada uno y si
          alguno no es de ninguna medida del pedido. Tocar uno que tiene
          imagen la muestra arriba. Los envíos de antes no tienen. Desde el
          31/12/2026, cada uno con su ficha (formato, medida y peso del
          original, y contra lo pedido): la misma que en la revisión, y la ve
          igual la agencia en lo que mandó. */}
      {archivos.length > 0 && (
        <ul className="space-y-3 pt-1" aria-label="Archivos de este envío">
          {archivos.map(a => {
            const imagen = version.imagenes.find(im => im.archivo === a.id && !im.purgada)
            return (
              <li key={a.id} className="min-w-0 text-sm leading-snug">
                {imagen ? (
                  <button
                    type="button"
                    onClick={() => onElegir(imagen.id)}
                    aria-pressed={imagen.id === activa}
                    className={`break-words text-left font-semibold underline-offset-2 hover:underline ${imagen.id === activa ? 'text-brand-700 dark:text-brand-300' : TEXTO}`}
                  >
                    {a.nombre}
                  </button>
                ) : (
                  <span className={`break-words font-semibold ${TEXTO}`}>{a.nombre}</span>
                )}
                {a.original !== a.nombre && (
                  <span className={`block break-words text-xs ${TEXTO_SUAVE}`}>Llegó como «{a.original}»</span>
                )}
                <FichaDeArchivo archivo={a} piezas={detalle.tarea.piezas} className="mt-1" />
                {/* Cómo quedó al revisarlo imagen por imagen (31/12/2026), con
                    lo que se le escribió; y su historia, si la tiene. */}
                {(a.veredicto || conHistoria.has(a.id)) && (
                  <span className="mt-1 flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
                    {a.veredicto && <EstadoDeImagen como={a.veredicto} />}
                    {conHistoria.has(a.id) && (
                      <button type="button" onClick={() => setHistoriaDe(a.id)}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300">
                        <History className="h-3.5 w-3.5" aria-hidden /> Historia
                      </button>
                    )}
                  </span>
                )}
                {a.veredicto === 'cambios' && a.comentarioVeredicto && (
                  <span className="mt-0.5 block whitespace-pre-line break-words text-sm text-slate-700 dark:text-slate-300">«{a.comentarioVeredicto}»</span>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {/* Lo que venía aprobado de antes y no se volvió a mandar (31/12/2026). */}
      {arrastrados.length > 0 && (
        <div className="pt-1">
          <p className={`text-xs font-semibold ${TEXTO_SUAVE}`}>Venían aprobados de antes (no se volvieron a mandar)</p>
          <ul className="mt-1 space-y-1" aria-label="Venían aprobados de antes">
            {arrastrados.map(a => (
              <li key={a.id} className="flex flex-wrap items-baseline gap-x-3 text-sm">
                <span className={`break-words font-semibold ${TEXTO}`}>{nombreDeArchivo(a)}</span>
                {a.veredicto && <EstadoDeImagen como={a.veredicto} bloqueada={!!a.veniaAprobada} />}
                <button type="button" onClick={() => setHistoriaDe(a.id)}
                  className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300">
                  <History className="h-3.5 w-3.5" aria-hidden /> Historia
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      {historiaDe && <HistorialDePieza archivoId={historiaDe} onCerrar={() => setHistoriaDe(null)} />}
    </div>
  )
}

/**
 * Las marcas, numeradas como en la imagen y del mismo color. La que la
 * agencia tildó como corregida (envíos de antes del 19/11/2026: ya no se
 * tilda) lleva el tilde y queda tachada. Si el envío tiene varias imágenes
 * se dice en cuál está.
 */
function ListaDeMarcas({ marcas, version, activa, onVer }: {
  marcas: Marca[]
  version: Version
  /** La imagen que se mira arriba. */
  activa: string | null
  /** Con varias imágenes, tocar una marca muestra la suya arriba (H-127:
   *  la marca decía «imagen 1» y la grande mostraba la 2). */
  onVer: (imagenId: string) => void
}) {
  if (marcas.length === 0) return null
  const variasImagenes = version.imagenes.length > 1
  return (
    <ol className="space-y-1.5">
      {marcas.map(m => {
        const nImagen = variasImagenes ? version.imagenes.findIndex(i => i.id === m.imagenId) + 1 : 0
        const contenido = (
          <>
            <NumeroDeMarca numero={m.numero} corregida={m.corregida} className="mt-px" />
            <span className={`min-w-0 leading-relaxed ${m.corregida ? 'text-slate-500 line-through decoration-slate-400 dark:text-slate-400' : 'text-slate-800 dark:text-slate-200'}`}>
              {m.texto}
              {nImagen > 0 && (
                <span className={`ml-1.5 text-xs no-underline ${m.imagenId === activa ? 'font-semibold text-brand-700 dark:text-brand-300' : 'text-slate-500 dark:text-slate-400'}`}>
                  imagen {nImagen}
                </span>
              )}
            </span>
          </>
        )
        return (
          <li key={m.id} className="text-sm">
            {nImagen > 0 ? (
              <button
                type="button"
                onClick={() => onVer(m.imagenId)}
                title={`Ver la imagen ${nImagen}`}
                className="-mx-1 flex w-[calc(100%+0.5rem)] items-start gap-2.5 rounded-sm px-1 py-0.5 text-left hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                {contenido}
              </button>
            ) : (
              <div className="flex items-start gap-2.5">{contenido}</div>
            )}
          </li>
        )
      })}
    </ol>
  )
}

/** Quién decidió qué sobre un envío, con lo que escribió (lo que pidió
 *  cambiar, el OK para avanzar). La nota interna, solo para el equipo. */
function Decisiones({ detalle, version }: { detalle: DetalleEntregas; version: Version }) {
  const nombreDe = (id: number | null) => (id != null ? detalle.personas[String(id)] : null) ?? 'Alguien'
  if (version.decisiones.length === 0) return null
  return (
    <ul className="space-y-1.5">
      {version.decisiones.map((d, i) => (
        <li key={i} className="text-sm">
          <p className="flex flex-wrap items-center gap-x-1.5 text-slate-800 dark:text-slate-200">
            <span aria-hidden className={`h-2 w-2 shrink-0 rounded-[1px] ${d.decision === 'cambios' ? 'bg-red-600 dark:bg-red-400' : 'bg-green-700 dark:bg-green-400'}`} />
            <span className="font-semibold">{nombreDe(d.aprobador)} {etiquetaDecision(d.decision).replace(/^./, c => c.toLowerCase())}</span>
            {d.decididoPor !== d.aprobador && d.decididoPor != null && (
              <span className="text-xs text-slate-500 dark:text-slate-400">(decidió {nombreDe(d.decididoPor)} como respaldo)</span>
            )}
            <span className="text-xs text-slate-500 dark:text-slate-400">{fechaYHora(d.fecha)}</span>
          </p>
          {d.comentario && <p className="mt-0.5 whitespace-pre-line text-slate-700 dark:text-slate-300">«{d.comentario}»</p>}
          {/* La nota interna (como los comentarios internos de Basecamp): la
              ve el equipo; a la agencia el servidor no se la manda nunca. */}
          {d.notaInterna && (
            <Aviso className="mt-1.5">
              <span className="font-semibold">Nota interna (la agencia no la ve):</span> {d.notaInterna}
            </Aviso>
          )}
        </li>
      ))}
    </ul>
  )
}

/**
 * Lo que se pidió, arriba de todo y siempre a la vista (Ivan, 26/11/2026:
 * «el pedido de lo que nosotros realizamos al principio de todo debería ser
 * lo que quede más arriba»; hasta ese día iba abajo de la imagen y cerrado).
 * Dividido en partes, cada una con su rótulo y una línea entre una y otra
 * (02/12/2026, Ivan: «la descripción debería estar más dividida»): las
 * piezas, cada una con su medida (en dos columnas desde 640 px; 18/11/2026:
 * "deberíamos tener las cosas estilo bullet list"), los datos (el CTA, las
 * fechas, el SKU), el detalle escrito y,
 * si se reabrió después de aprobada, lo que se pidió al reabrir con su fecha
 * («Reabierta el 26/11: …»): lo que está en curso con la raya roja de lo que
 * hay que cambiar; lo de antes, en gris. Las tarjetas viejas (las «Entrega
 * 2») se ven igual, por su fecha.
 *
 * El detalle escrito viene con el mismo pedido adelante (así lo arma el
 * servidor): se muestra solo lo que escribió la persona.
 *
 * Como «Description» en Trello (26/11/2026): su ícono, su título y, a la
 * derecha, «Editar» para quien puede cambiar el pedido (abre «Cambiar el
 * pedido, las fases o quiénes aprueban», que antes era un link al final de
 * la tarjeta). Los archivos van aparte, abajo (ver Archivos).
 */
function Pedido({ detalle, onEditar }: { detalle: DetalleEntregas; onEditar?: () => void }) {
  const { tipos } = useCatalogoDeTipos()
  const pedido = detalle.tarea.pedido ?? null
  const tipo = tipos?.find(t => t.clave === detalle.tarea.tipo) ?? null
  const opciones = detalle.tarea.opciones ?? []
  // Las piezas con su medida y los datos del tipo. Sin el catálogo de tipos
  // (todavía cargando, falló o es un tipo viejo), lo mismo leído del texto
  // del servidor: las piezas aparte y «CTA: Ver ofertas» en los datos.
  const lista = pedidoEnLista(tipo, opciones, detalle.tarea.detalles ?? {}) ?? pedidoDesdeTexto(pedido, opciones)
  const valorDe = (clave: string) => (clave === 'detalle' ? detalleSinPedido(String(detalle.brief.detalle ?? ''), pedido) : detalle.brief[clave])
  const campos = camposDe(detalle.tipoPieza).filter(c => { const v = valorDe(c.clave); return v != null && v !== '' })
  const reabiertas = reaperturas(detalle.fases, detalle.resumen.momento === 'aprobada' ? null : detalle.resumen.faseActual)
  const nombreDe = (id: number | null) => (id != null ? detalle.personas[String(id)] : null) ?? 'alguien'
  const vacio = !lista && campos.length === 0 && reabiertas.length === 0 && !detalle.pideSku
  const piezas = lista?.items ?? []
  const escrito = campos.find(c => c.clave === 'detalle') ?? null
  // Los datos: los del tipo (el CTA), los campos del brief que no son lo
  // escrito (fechas, links) y si cada archivo lleva el SKU.
  const datos: { nombre: string; valor: ReactNode }[] = [
    ...(lista?.datos ?? []),
    ...campos.filter(c => c.clave !== 'detalle').map(c => {
      const v = String(valorDe(c.clave))
      return {
        nombre: c.etiqueta,
        valor: c.tipo === 'fecha' ? fechaCorta(v) : c.tipo === 'url' && /^https?:\/\//i.test(v)
          ? <a href={v} target="_blank" rel="noopener noreferrer" className="text-brand-700 underline dark:text-brand-300">{v}</a>
          : v,
      }
    }),
    // Destacados (02/12/2026): la agencia lo sabe desde que la recibe.
    // En negrita, como antes de pasar a «Datos»: es una instrucción.
    ...(detalle.pideSku ? [{ nombre: 'SKU', valor: <span className="font-semibold">Cada archivo que mandes lleva el SKU del producto.</span> }] : []),
  ]

  return (
    <Bloque
      id={`pedido-${detalle.tarea.id}`}
      tono="pedido"
      icono={<AlignLeft />}
      titulo="Lo que se pidió"
      sinRelleno
      accion={onEditar && (
        <Boton
          onClick={onEditar}
          icono={<Pencil className="h-4 w-4" aria-hidden />}
          title="Cambiar el pedido, las fases o quiénes aprueban"
          aria-label="Editar: cambiar el pedido, las fases o quiénes aprueban"
          className="shrink-0 px-3 sm:!min-h-[36px]"
        >
          Editar
        </Boton>
      )}
    >
      {vacio ? (
        <p className={`px-4 py-4 text-sm ${TEXTO_SUAVE}`}>El pedido no tiene detalles cargados.</p>
      ) : (
        // Cada parte con su rótulo y una línea entre una y otra: el CTA y el
        // detalle ya no quedan sueltos abajo de las piezas.
        <div className="divide-y divide-slate-300 text-sm dark:divide-slate-700">
          {piezas.length > 0 && (
            <ParteDelPedido titulo={lista?.tipo ? `Piezas · ${lista.tipo}` : 'Piezas'} cuenta={piezas.length}>
              <ListaDePiezas piezas={piezas} />
            </ParteDelPedido>
          )}
          {datos.length > 0 && (
            <ParteDelPedido titulo="Datos">
              <dl className="grid grid-cols-[minmax(0,7rem)_minmax(0,1fr)] gap-x-4 gap-y-1.5 leading-snug sm:grid-cols-[minmax(0,10rem)_minmax(0,1fr)]">
                {datos.map((d, i) => (
                  <Fragment key={`${i}-${d.nombre}`}>
                    <dt className={TEXTO_SUAVE}>{d.nombre}</dt>
                    <dd className={`min-w-0 whitespace-pre-line break-words ${TEXTO}`}>{d.valor}</dd>
                  </Fragment>
                ))}
              </dl>
            </ParteDelPedido>
          )}
          {escrito && (
            // Con el pedido arriba, lo escrito a mano es «el detalle».
            <ParteDelPedido titulo={pedido || lista ? 'Detalle' : escrito.etiqueta}>
              <p className={`max-w-prose whitespace-pre-line break-words leading-[1.6] ${TEXTO}`}>{String(valorDe('detalle'))}</p>
            </ParteDelPedido>
          )}
          {/* Lo que se pidió al reabrirla, con su fecha: es otro pedido. */}
          {reabiertas.length > 0 && (
            <ParteDelPedido titulo={reabiertas.length === 1 ? 'Reapertura' : 'Reaperturas'}>
              <div className="space-y-3">
                {reabiertas.map(r => (
                  <Aviso key={r.faseId} tono={r.actual ? 'peligro' : 'neutro'}>
                    <p className="whitespace-pre-line">
                      <span className={`font-semibold ${TEXTO}`}>{r.dia ? `Reabierta el ${r.dia}` : 'Reabierta'}:</span> {r.motivo}
                    </p>
                    {r.abiertaPor != null && <p className={`mt-0.5 text-xs ${TEXTO_SUAVE}`}>Lo pidió {nombreDe(r.abiertaPor)}</p>}
                  </Aviso>
                ))}
              </div>
            </ParteDelPedido>
          )}
        </div>
      )}
    </Bloque>
  )
}

/** Una parte de «Lo que se pidió» (02/12/2026): su rótulo de 12 px en gris
 *  (y, si hay, la cantidad a la derecha) y lo suyo abajo. Van separadas por
 *  una línea, adentro del recuadro del pedido. */
function ParteDelPedido({ titulo, cuenta, children }: { titulo: string; cuenta?: number | null; children: ReactNode }) {
  return (
    <div className="px-4 py-3.5">
      <h4 className={`flex items-baseline justify-between gap-3 text-xs font-semibold leading-4 ${TEXTO_SUAVE}`}>
        <span>{titulo}</span>
        {cuenta != null && <span className="font-normal tabular-nums">{cuenta}</span>}
      </h4>
      <div className="mt-2">{children}</div>
    </div>
  )
}

/**
 * Las piezas del pedido, una por renglón: el nombre en negrita y abajo su
 * medida en gris, con una línea fina entre renglón y renglón y sin viñetas
 * (hasta el 02/12/2026 el CTA y el detalle llevaban la misma viñeta y se
 * leían como una pieza más). Desde 640 px, en dos columnas que se leen de
 * arriba para abajo (la mitad en cada una): un pedido de diez piezas no
 * empuja todo para abajo. La medida va siempre abajo: al lado del nombre no
 * entraba en las dos columnas («Búsqueda/Categoría» la mandaba abajo y
 * «Header» no), y los renglones quedaban desparejos.
 */
function ListaDePiezas({ piezas }: { piezas: { nombre: string; medida: string | null }[] }) {
  const mitad = Math.ceil(piezas.length / 2)
  const columnas = piezas.length > 1 ? [piezas.slice(0, mitad), piezas.slice(mitad)] : [piezas]
  return (
    <div className="grid gap-x-8 sm:grid-cols-2">
      {columnas.map((columna, c) => (
        <ul
          key={c}
          className={`divide-y divide-slate-200 dark:divide-slate-800 ${c > 0 ? 'border-t border-slate-200 dark:border-slate-800 sm:border-t-0' : ''}`}
        >
          {columna.map((p, i) => (
            <li key={`${i}-${p.nombre}`} className="py-2 leading-snug">
              <span className={`block break-words font-semibold ${TEXTO}`}>{p.nombre}</span>
              {p.medida && <span className={`block tabular-nums ${TEXTO_SUAVE}`}>{p.medida}</span>}
            </li>
          ))}
        </ul>
      ))}
    </div>
  )
}

/** Los archivos del pedido (24/11/2026: "como el Excel"), para bajar; quien
 *  puede, adjunta más o saca alguno. Su propia parte, como «Attachments» en
 *  Trello (26/11/2026; antes iban adentro de «Lo que se pidió»), con
 *  «Adjuntar» a la derecha del título, como «Editar» en el pedido. Sin
 *  archivos y sin poder adjuntar (la agencia), no aparece. */
function Archivos({ detalle, onRecargar }: { detalle: DetalleEntregas; onRecargar: () => void }) {
  const adjuntos = detalle.adjuntos ?? []
  const { subir, subiendo, avisos } = useAdjuntar(detalle.tarea.id, adjuntos.length, () => onRecargar())
  if (adjuntos.length === 0 && !detalle.puedoAdjuntar) return null
  const puedeSumar = !!detalle.puedoAdjuntar && adjuntos.length < MAX_ADJUNTOS
  return (
    <Bloque
      id={`archivos-${detalle.tarea.id}`}
      tono="archivos"
      icono={<Paperclip />}
      titulo="Archivos del pedido"
      cuenta={adjuntos.length > 0 ? adjuntos.length : null}
      sinRelleno
      accion={puedeSumar && (
        <BotonAdjuntar
          onElegidos={archivos => void subir(archivos)}
          cargando={subiendo}
          etiqueta="Adjuntar"
          clase={claseDeBoton('secundario', 'shrink-0 px-3 sm:!min-h-[36px]')}
        />
      )}
    >
      {adjuntos.length > 0 ? (
        <ListaDeAdjuntos
          desde={detalle.tarea.id}
          adjuntos={adjuntos}
          puedeAdjuntar={!!detalle.puedoAdjuntar}
          onCambio={onRecargar}
          conBoton={false}
          conBordes={false}
        />
      ) : (
        // Son los que adjuntó Tienda al pedido, no lo que mandaron (H-176,
        // 18/12/2026: «Archivos: todavía no hay» en una entrega con tres
        // imágenes). Lo mandado está en el Historial, si ya hay envíos.
        <p className={`px-4 py-4 text-sm ${TEXTO_SUAVE}`}>
          Tienda no adjuntó archivos a este pedido.
          {detalle.fases.some(f => f.versiones.length > 0) && ' Lo que mandaron está en «Historial».'}
          <span className="mt-1 block">{AYUDA}.</span>
        </p>
      )}
      {avisos.length > 0 && (
        <div className={`space-y-2 border-t px-4 py-3 ${LINEA}`}>
          {avisos.map(a => <Aviso key={a} tono="atencion" role="alert">{a}</Aviso>)}
        </div>
      )}
    </Bloque>
  )
}

/**
 * Historial de entregas, por fecha (26/11/2026; hasta ese día, «Versiones»: «v2 ·
 * fecha · estado», y la versión en curso aparte, grande, arriba del pedido).
 * Cada envío en un renglón: «Envío del 26/11, 14:32», cómo quedó y quién lo
 * mandó. Todos empiezan cerrados; se abren tocando cada envío para ver lo que
 * vino, la nota y lo que se decidió (si volvió con cambios, ahí están las
 * marcas y lo que escribió el equipo). Así no ocupa la tarjeta al abrirla:
 * "mostralas en
 * versión minimalista, cerraditas, y si la persona quiere expandir (…) que lo
 * pueda hacer"). Las tarjetas de antes (con «Entrega 2», versiones y
 * decisiones viejas) se ven igual, por fecha. Con fases armadas a mano, cada
 * envío dice de cuál es («Arte final · Envío del…»).
 */
function Historial({ detalle, envios, tocados, imagenPedida, onAbrir, onRecargar }: {
  detalle: DetalleEntregas
  envios: EnvioDeLaTarjeta[]
  /** Lo que abrió quien mira acá o desde la actividad del costado. */
  tocados: Record<string, boolean>
  /** La imagen que se pidió ver desde la actividad (H-184). */
  imagenPedida: ImagenPedida | null
  onAbrir: (versionId: string, abierto: boolean) => void
  onRecargar: () => void
}) {
  return (
    <Bloque id="historial" tono="historial" icono={<Images />} titulo="Historial" cuenta={envios.length} sinRelleno>
      {seNombranLasFases(detalle.resumen.fases) && (
        <div className={`border-b px-4 py-3 ${LINEA}`}>
          <LineaDeFases resumen={detalle.resumen} />
        </div>
      )}
      {detalle.resumen.momento === 'aprobada' && detalle.puedo.devolver && (
        <div className={`border-b px-4 py-3 ${LINEA}`}>
          <DevolverAprobada tareaId={detalle.tarea.id} onListo={onRecargar} />
        </div>
      )}
      <ol className="divide-y divide-slate-300 dark:divide-slate-700">
        {envios.map(({ version }) => (
          <Envio
            key={version.id}
            detalle={detalle}
            version={version}
            abierto={tocados[version.id] ?? false}
            pedida={imagenPedida?.versionId === version.id ? imagenPedida : null}
            onAbrir={v => onAbrir(version.id, v)}
          />
        ))}
      </ol>
    </Bloque>
  )
}

function Envio({ detalle, version, abierto, pedida, onAbrir }: {
  detalle: DetalleEntregas
  version: Version
  abierto: boolean
  /** La imagen que se pidió ver desde la actividad (H-184), si es de este envío. */
  pedida: ImagenPedida | null
  onAbrir: (abierto: boolean) => void
}) {
  const nombreDe = (id: number | null) => (id != null ? detalle.personas[String(id)] : null) ?? 'Alguien'
  // Un estado que la pantalla todavía no conoce (el servidor se publica
  // aparte): su palabra, en gris, en lugar de romper la ficha.
  const estado: ComoSeVe = ESTADO_VERSION[version.estado] ?? { texto: String(version.estado), tono: 'gris' }
  // Quién lo mandó: la agencia por su nombre (es como la nombra Ivan:
  // "Publicis · 19/11"); si la hace alguien de Tienda, esa persona.
  const hace = detalle.tarea.quienLaHace
  const quien = hace && hace.tipo !== 'tienda' && hace.nombre ? hace.nombre : nombreDe(version.subidaPor)
  // Quién de Tienda lo decidió (H-113, 26/11/2026: «Aprobado · Agencia de
  // prueba» se leía como si lo hubiera aprobado la agencia).
  const decidieron = quienesDecidieron(version)
  const quienDecidio = decidieron && decidieron.personas.length > 0
    ? enLista(decidieron.personas.map(nombreDe)) : null
  const estadoConQuien = quienDecidio ? `${estado.texto} ${POR_QUIEN[version.estado] ?? 'por'} ${quienDecidio}` : estado.texto

  // La imagen que se mira: la primera, o la que se eligió acá (una
  // miniatura, una marca) o se pidió desde la actividad (H-184). Gana lo
  // último: un pedido nuevo de la actividad trae su `vez`.
  const existe = (id: string) => version.imagenes.some(i => i.id === id)
  const [elegida, setElegida] = useState<{ imagenId: string | null; vez: number }>(() => ({
    imagenId: pedida && existe(pedida.imagenId) ? pedida.imagenId : version.imagenes[0]?.id ?? null,
    vez: pedida?.vez ?? 0,
  }))
  const activa = pedida && pedida.vez > elegida.vez && existe(pedida.imagenId) ? pedida.imagenId : elegida.imagenId
  const grandeRef = useRef<HTMLDivElement>(null)
  /** Elegir otra imagen y, si la grande quedó fuera de la vista (se bajó
   *  hasta las miniaturas o las marcas), traerla (H-127, 27/11/2026: en el
   *  teléfono se tocaba la otra miniatura y no se veía que cambiara nada). */
  function verImagen(imagenId: string) {
    setElegida({ imagenId, vez: pedida?.vez ?? 0 })
    window.requestAnimationFrame(() => {
      const el = grandeRef.current
      if (!el) return
      const r = el.getBoundingClientRect()
      const caja = el.closest('.overflow-y-auto')?.getBoundingClientRect()
      const arriba = caja?.top ?? 0
      const abajo = caja?.bottom ?? window.innerHeight
      if (r.top < arriba || r.top > abajo - Math.min(r.height, 160)) llevarALaVista(el, { bloque: 'start' })
    })
  }
  return (
    // El id: la actividad del costado lo trae a la vista (ver verEnvio).
    <li id={`envio-${version.id}`} className="scroll-mt-4">
      <button
        type="button"
        onClick={() => onAbrir(!abierto)}
        aria-expanded={abierto}
        title={abierto ? 'Cerrar' : 'Ver este envío'}
        className={`flex min-h-[48px] w-full items-center gap-2 px-4 text-left text-sm transition-colors sm:min-h-[44px] ${
          abierto ? '' : 'hover:bg-slate-50 dark:hover:bg-slate-800/60'
        }`}
      >
        <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-0.5">
          <span className={`font-semibold ${TEXTO}`}>{nombreDelEnvio(detalle, version)}</span>
          <Indicador tono={estado.tono} hueco={estado.hueco}>{estadoConQuien}</Indicador>
          <span className="text-slate-600 dark:text-slate-400">Lo mandó {quien}</span>
        </span>
        <ChevronDown className={`h-4 w-4 shrink-0 text-slate-500 transition-transform duration-200 dark:text-slate-400 ${abierto ? 'rotate-180' : ''}`} aria-hidden />
      </button>
      {abierto && (
        <div className="space-y-3 px-4 pb-5 pt-1">
          {/* Lo que dijo quien lo mandó, antes de lo que vino. */}
          {version.comentario && (
            <p className="whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">
              <span className={`font-semibold ${TEXTO}`}>Nota:</span> «{version.comentario}»
            </p>
          )}
          {/* key: si llega otro envío mientras se mira, la imagen elegida no queda la del anterior. */}
          <VersionGrande
            key={version.id}
            detalle={detalle}
            version={version}
            activa={activa}
            onElegir={verImagen}
            grandeRef={grandeRef}
            claseImagen="max-h-[56vh]"
          />
          <Decisiones detalle={detalle} version={version} />
          <ListaDeMarcas marcas={version.marcas} version={version} activa={activa} onVer={verImagen} />
        </div>
      )}
    </li>
  )
}

// ---------------------------------------------------------------------------
// Cambiar el pedido, las fases o los aprobadores
// ---------------------------------------------------------------------------

/**
 * Abre lo que se pidió, con los mismos campos y palabras que el formulario
 * con el que se creó la tarjeta y sus valores (H-054, 30/12/2026; ver
 * lib/calendario/cambiar-pedido.ts). Guardar manda solo lo que se tocó; sin
 * tocar nada, cierra.
 */
function EditarConfiguracion({ detalle, onListo, onCancelar }: {
  detalle: DetalleEntregas
  onListo: () => void
  onCancelar: () => void
}) {
  const { user } = useCurrentUser()
  const catalogo = useCatalogoDeTipos()
  const [personas, setPersonas] = useState<Persona[]>([])
  const [guardando, setGuardando] = useState(false)
  // Lo que tiene guardado la tarjeta al abrir: con qué se compara al guardar.
  const [antes] = useState<PedidoEditable>(() => pedidoInicial(detalle))
  const [config, setConfig] = useState<PedidoEditable>(antes)
  const clave = detalle.tarea.tipo ?? null
  const tipo = (clave && catalogo.tipos?.find(t => t.clave === clave)) || null
  // Un tipo que ya no está en el catálogo: lo tildado se lee tal cual.
  const sinCatalogo = !!clave && !!catalogo.tipos && !tipo
  const deAntes = [
    ...(sinCatalogo ? pedidoSinCatalogo(antes.opciones, antes.detalles) : []),
    ...loDelFormularioDeAntes(detalle.tipoPieza, detalle.brief),
  ]
  const sinAccion = !!detalle.accion.sinAccion

  useEffect(() => {
    let vivo = true
    calendarioApi.personas(detalle.accion.mundo)
      .then(({ data }) => { if (vivo) setPersonas(data) })
      .catch(() => { if (vivo) toast.error('No se pudo traer la lista de personas.') })
    return () => { vivo = false }
  }, [detalle.accion.mundo])

  // De una agencia de afuera, `asignadoA` es quien del equipo CARGA lo que
  // manda, no quien la hace: puede aprobar (es lo común: la carga y la
  // aprueba la misma persona). La regla "quien entrega no aprueba" no va.
  const responsableId = detalle.tarea.quienLaHace?.tipo === 'fuera' ? null : detalle.tarea.asignadoA
  const falta = faltaEnPedido(antes, config, responsableId, tipo)

  async function guardar() {
    if (falta || guardando) return
    const cambios = cambiosDelPedido(antes, config)
    if (!cambios) {
      onCancelar()
      return
    }
    setGuardando(true)
    try {
      await entregasApi.configurar(detalle.tarea.id, { tipoPieza: detalle.tipoPieza, ...cambios })
      toast.success('Listo: se guardaron los cambios.')
      onListo()
    } catch (e) {
      toast.error(detalleDeError(e) ?? 'No se pudo guardar.')
      setGuardando(false)
    }
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      {/* La caja es ancha (19/11/2026): el formulario va al medio, con aire. */}
      <div className="flex-1 overflow-y-auto overscroll-contain px-4 py-5 sm:px-6">
        <div className="mx-auto w-full max-w-3xl">
          <FormularioEntregas
            valor={config}
            onCambiar={setConfig}
            nombreDelPedido={nombreDeLoQueSePide(clave, tipo, sinAccion, detalle.tarea.pedido, antes.opciones)}
            otraCosa={esOtraCosa(clave, sinAccion)}
            tipo={tipo}
            pedidoDelServidor={tipo ? null : detalle.tarea.pedido ?? null}
            catalogo={{
              cargando: !!clave && !catalogo.tipos && !catalogo.error,
              error: !!clave && !catalogo.tipos && catalogo.error,
              reintentar: catalogo.reintentar,
            }}
            deAntes={deAntes}
            personas={personas}
            responsableId={responsableId}
            usuarioId={user?.id ?? null}
            idDetalle={`detalle-pedido-${detalle.tarea.id}`}
            skuFijo={!!detalle.pideSkuFijo}
          />
        </div>
      </div>
      <div className="shrink-0 border-t border-slate-300 px-4 py-3 pb-[max(.75rem,env(safe-area-inset-bottom))] dark:border-slate-700 sm:px-6">
      <div className="mx-auto flex w-full max-w-3xl items-center gap-2">
        {falta && <p className="flex-1 text-xs text-amber-700 dark:text-amber-300">{falta}</p>}
        <Boton onClick={onCancelar} className="ml-auto">Cancelar</Boton>
        <Boton variante="primario" onClick={() => void guardar()} disabled={!!falta} cargando={guardando}>
          Guardar
        </Boton>
      </div>
      </div>
    </div>
  )
}
