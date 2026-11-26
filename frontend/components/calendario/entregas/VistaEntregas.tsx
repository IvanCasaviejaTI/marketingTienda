'use client'

import { useEffect, useRef, useState } from 'react'
import { usePathname } from 'next/navigation'
import {
  ArrowRight, Building2, Check, ChevronDown, Clock, Download, ExternalLink, FileArchive, Link2, UserRound, X,
} from 'lucide-react'
import { toast } from 'sonner'
import { calendarioApi, entregasApi } from '@/lib/api'
import {
  camposDe, conOk, etiquetaDecision, fechaYHora, pasoEnLaVista, proximoPaso, tipoDePieza, versionAnterior,
  type DetalleEntregas, type FaseDetalle, type Marca, type Version,
} from '@/lib/calendario/entregas'
import { fechaCorta, hoyIso } from '@/lib/calendario/fechas'
import { avisoZipSinGuardar, pesoLegible } from '@/lib/calendario/zip'
import { useCalendario } from '@/lib/calendario/store'
import type { Persona } from '@/lib/calendario/tipos'
import { useCurrentUser } from '@/hooks/useCurrentUser'
import { veCalendario } from '@/lib/alcance'
import { esExterno } from '@/lib/externos'
import { useVistaEntregas } from '@/store/entregas'
import { useAvisos } from '@/store/avisos'
import { useCatalogoDeTipos } from '@/store/tiposDeTarea'
import { detalleSinPedido, pedidoEnLista } from '@/lib/calendario/tipos-de-tarea'
import { defColumna, quienLaHaceTexto } from '@/lib/calendario/tablero'
import { useDialogo } from '../useDialogo'
import { ListaDeAdjuntos } from '../Adjuntos'
import { cuantosArchivos } from '@/lib/calendario/adjuntos'
import { FormularioEntrega } from './FormularioEntrega'
import { EditarTarjetaSinAccion } from './EditarTarjetaSinAccion'
import {
  FormularioEntregas, configParaEnviar, faltaEnConfig, type ConfigEntregas,
} from './FormularioEntregas'
import { ImagenConMarcas, Miniatura, type Pin } from './ImagenConMarcas'
import { LineaDeFases } from './LineaDeFases'
import { LoQueFalta } from './LoQueFalta'
import { SumarArchivos } from './SumarArchivos'
import { Revisor } from './Revisor'
import { urlDeImagen } from './useImagen'
import {
  Aviso, Boton, CAJA, CAMPO, Indicador, LINEA, NumeroDeMarca, Seccion, TEXTO, TEXTO_SUAVE, claseDeBoton,
  type TonoDeIndicador,
} from './ui'

function detalleDeError(e: unknown): string | null {
  const d = (e as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail
  return typeof d === 'string' ? d : null
}

/**
 * Las entregas de una tarea, encima de todo: el estado en una línea con su
 * botón, la versión en curso (o lo que hay que corregir) y las rondas
 * cerradas (ver Resumen). Desde acá se entrega y se revisa. Vive una sola
 * vez, en el layout: la abren la ficha de la acción, el tablero, "Mis
 * tareas" y los avisos (ver store/entregas.ts).
 */
export default function VistaEntregas() {
  const tareaId = useVistaEntregas(s => s.tareaId)
  if (!tareaId) return null
  return <Contenido key={tareaId} tareaId={tareaId} />
}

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
  const cajaRef = useRef<HTMLDivElement>(null)
  const cerrarRef = useRef<HTMLButtonElement>(null)
  useDialogo(true, cajaRef, cerrarRef)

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

  // Escape cierra (solo mirando: entregando o revisando, se sale con Cancelar,
  // que avisa si hay algo sin mandar). Va en la captura para que no cierre
  // también la ficha que puede estar abajo.
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      e.stopPropagation()
      if (sePuedeCerrar) cerrar()
    }
    window.addEventListener('keydown', tecla, true)
    return () => window.removeEventListener('keydown', tecla, true)
  }, [sePuedeCerrar, cerrar])

  /** Después de entregar, decidir o configurar: se trae todo de nuevo y se
   *  avisa al resto de la pantalla (el calendario, el tablero, Mis tareas). */
  function listo() {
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
  // van los comentarios (17/11/2026, "como tiene Trello en un costado").
  const ancho = 'sm:h-[94dvh] sm:max-w-[96vw] xl:max-w-7xl'

  return (
    <div className="fixed inset-0 z-[70] flex items-end justify-center sm:items-center sm:p-4">
      <div className="velo animate-fade-in" onClick={() => { if (sePuedeCerrar) cerrar() }} aria-hidden />
      <div
        ref={cajaRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="entregas-titulo"
        tabIndex={-1}
        // Esquinas casi rectas y sin sombra (26/11/2026): el velo ya la separa.
        className={`relative flex h-[100dvh] w-full animate-sheet-up flex-col overflow-hidden bg-white outline-none dark:bg-slate-900 dark:ring-1 dark:ring-slate-700 sm:animate-scale-in sm:rounded ${ancho}`}
      >
        <Encabezado detalle={detalle} sePuedeCerrar={sePuedeCerrar} onCerrar={cerrar} cerrarRef={cerrarRef} />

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
          <Revisor
            detalle={detalle}
            version={version}
            anterior={versionAnterior(detalle.fases, version)}
            onListo={listo}
            onCancelar={() => (soloEsto ? cerrar() : setModo('ver'))}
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
              usuarioId={user?.id ?? null}
              // Cambiar la configuración necesita la lista de personas, que es
              // del calendario: con "No lo ve" el servidor no la da y el
              // formulario quedaba sin nombres. A esa persona no se le ofrece.
              puedeConfigurar={detalle.puedo.configurar && veCalendario(user)}
              onRecargar={() => setRecarga(n => n + 1)}
            />
            {/* En pantalla grande, los comentarios al costado; en una chica,
                van al final del resumen (ver Resumen). */}
            <Comentarios
              detalle={detalle}
              onRecargar={() => setRecarga(n => n + 1)}
              donde="costado"
              className="hidden min-h-0 border-l border-slate-200 dark:border-slate-800 lg:flex lg:w-80 lg:shrink-0 lg:flex-col xl:w-96"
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

function Encabezado({ detalle, sePuedeCerrar, onCerrar, cerrarRef }: {
  detalle: DetalleEntregas | null
  sePuedeCerrar: boolean
  onCerrar: () => void
  cerrarRef: React.Ref<HTMLButtonElement>
}) {
  const hoy = hoyIso()
  const t = detalle?.tarea
  const vencida = t?.vence && t.vence < hoy && detalle?.resumen.momento !== 'aprobada'
  // Lo que es: el tipo de tarea del catálogo ("Mailing", "Pantallas",
  // "Tótem") cuando la tarjeta tiene uno. El tipo de pieza de las entregas
  // los junta a todos en "Otro".
  const { tipos } = useCatalogoDeTipos()
  const queEs = (t?.tipo && tipos?.find(x => x.clave === t.tipo)?.nombre) || (detalle ? tipoDePieza(detalle.tipoPieza).nombre : '')
  return (
    <header className="flex shrink-0 items-start gap-3 border-b border-slate-300 px-4 pb-3 pt-4 dark:border-slate-700 sm:px-6">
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
            <h2 id="entregas-titulo" className="mt-1 text-xl font-semibold leading-tight text-slate-900 dark:text-slate-100">{t?.titulo}</h2>
            <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-slate-600 dark:text-slate-400">
              {detalle.columna && (
                <Indicador claseMarca={defColumna(detalle.columna).punto}>{defColumna(detalle.columna).titulo}</Indicador>
              )}
              {t?.quienLaHace && t.quienLaHace.tipo !== 'tienda' ? (
                <span className="flex items-center gap-1"><Building2 className="h-4 w-4" /> La hace {quienLaHaceTexto(t.quienLaHace)}</span>
              ) : (
                <span className="flex items-center gap-1"><UserRound className="h-4 w-4" /> Entrega {t?.asignadoA != null ? detalle.personas[String(t.asignadoA)] ?? 'alguien' : 'nadie todavía'}</span>
              )}
              {t?.vence && (
                <span className={`flex items-center gap-1 ${vencida ? 'font-semibold text-red-700 dark:text-red-400' : ''}`}>
                  <Clock className="h-4 w-4" /> {vencida ? 'Venció el' : 'Vence el'} {fechaCorta(t.vence)}
                </span>
              )}
            </p>
          </>
        ) : (
          <h2 id="entregas-titulo" className="text-xl font-semibold text-slate-900 dark:text-slate-100">Entregas</h2>
        )}
      </div>
      {sePuedeCerrar && (
        <button ref={cerrarRef} type="button" onClick={onCerrar} className="boton-icono -mr-2 -mt-1 rounded" aria-label="Cerrar las entregas" title="Cerrar (Esc)">
          <X className="h-5 w-5" />
        </button>
      )}
    </header>
  )
}

// ---------------------------------------------------------------------------
// Mirando
// ---------------------------------------------------------------------------

/**
 * La ficha de una tarjeta, mirando. Ivan la vio en producción (19/11/2026):
 * "está todo muy colorinche (…) veo que se repite: me ponés lo que hay que
 * corregir y ponés los 4 puntos y abajo dice la última versión, ronda 1,
 * volvió con cambios y volvés a repetir los cambios que se pidieron". Quedó
 * así, de arriba para abajo, y cada cosa una sola vez:
 *
 *  1. Una línea de estado: la fase, la ronda y a quién le toca, con su botón.
 *     La línea de fases solo cuando hay varias: con una sola, "Entrega · Con
 *     cambios · ronda 1" encima del estado era decir lo mismo dos veces.
 *  2. La versión en curso, grande ("la última versión en realidad siempre va
 *     a estar arriba del todo"). Si volvió con cambios, es "Lo que hay que
 *     corregir": las marcas numeradas sobre la imagen y su lista, acá y no
 *     en otra tarjeta más abajo.
 *  3. "Lo que se pidió", cerrado.
 *  4. "Rondas": cada ronda en un renglón cerrado, que se abre tocándolo,
 *     como las tareas en el calendario (BloqueTareas).
 *
 * Y menos color: el rojo queda para "volvió con cambios"; las marcas van
 * todas del color de la marca.
 *
 * Desde el 26/11/2026, con las piezas de ui.tsx (Ivan: «la tarjeta está
 * tosca»; «una imagen un poco más dura»): un solo botón principal azul, los
 * demás blancos con borde, sin íconos de adorno (el confeti de aprobada se
 * fue); las partes con su título y una línea arriba, sin cajas de color; lo
 * que falta de un envío, una raya ámbar y no un recuadro rojo.
 *
 * Es lo que se abre al tocar una tarjeta, siempre (Ivan, 19/11/2026: "si yo
 * aprieto arriba de la tarjeta, me abre automáticamente la parte de
 * corrección y no me abre la tarjeta en sí"): entregar y revisar salen de
 * los botones de acá arriba.
 */
function Resumen({ detalle, usuarioId, puedeConfigurar, onRecargar }: {
  detalle: DetalleEntregas
  usuarioId: number | null
  puedeConfigurar: boolean
  onRecargar: () => void
}) {
  const setModo = useVistaEntregas(s => s.setModo)
  const huboCambios = useVistaEntregas(s => s.huboCambios)
  const { resumen, tarea, puedo } = detalle
  const nombreDe = (id: number | null) => (id != null ? detalle.personas[String(id)] : null) ?? 'alguien'
  const enCurso = versionEnCurso(detalle)
  const paso = pasoEnLaVista(
    proximoPaso(resumen, tarea.asignadoA, usuarioId, nombreDe, puedo.decidir && !puedo.comoRespaldo, {
      entregoYo: puedo.entregar, hace: tarea.quienLaHace,
    }),
    puedo.decidir, usuarioId != null && enCurso?.subidaPor === usuarioId,
  )
  // La fase que se mira: la que está en curso o, si ya se aprobó todo, la
  // última (la pieza que salió). Su última versión es la que se ve grande.
  const faseActual = detalle.fases.find(f => f.id === resumen.faseActual)
    ?? (resumen.momento === 'aprobada' ? detalle.fases[detalle.fases.length - 1] : undefined)
  const ultimaDeFase = faseActual?.versiones[faseActual.versiones.length - 1] ?? null
  // La fase en curso, si la abrió una devolución: su texto va arriba de todo.
  const faseDevuelta = detalle.fases.find(f => f.id === resumen.faseActual && f.motivo) ?? null
  // Volvió con cambios: lo que hay que corregir son las marcas de la ronda
  // que volvió (la agencia ya no tilda qué corrigió, 19/11/2026: lo que
  // falte lo vuelve a marcar quien revisa la ronda siguiente), más lo que
  // quien revisó escribió aparte de las marcas.
  const aCorregir = resumen.momento === 'cambios' && ultimaDeFase ? ultimaDeFase.marcas : []
  const comentariosDeVuelta = resumen.momento === 'cambios' && ultimaDeFase
    ? ultimaDeFase.decisiones.filter(d => d.decision === 'cambios' && d.comentario)
    : []
  // Con el OK para avanzar, lo que escribió quien lo dio, a la vista: si ya
  // vinieron todas las piezas, «Avanzar» pide decir qué falta (H-036 de la
  // auditoría del 25/11/2026), y la agencia lo tiene que leer acá, no solo
  // en el aviso o adentro de la versión cerrada.
  const comentariosDelOk = conOk(resumen) && ultimaDeFase
    ? ultimaDeFase.decisiones.filter(d => d.decision === 'avanzar' && d.comentario)
    : []
  const unaFase = resumen.fases.length === 1
  // El renglón chico arriba del estado, solo si suma algo: con varias fases
  // la línea de fases ya dice fase, estado y ronda; en revisión y en
  // producción la ronda ya la nombra el texto del paso. Queda para la ronda
  // que volvió con cambios ("Ronda 2 · Volvió con cambios") y para cuántas
  // rondas llevó la aprobada.
  const rondas = faseActual?.versiones.length ?? 0
  const cabecera = !unaFase ? null
    : resumen.momento === 'aprobada' ? (rondas > 0 ? `${rondas} ${rondas === 1 ? 'versión' : 'versiones'}` : null)
      : resumen.momento === 'cambios' && resumen.ronda > 0 ? `Versión ${resumen.ronda}` : null
  // Ir y venir (25/11/2026): esperando feedback, quien la hace igual puede
  // mandar una versión nueva (reemplaza a la que espera) o sumarle archivos.
  const mandaOtra = puedo.entregar && resumen.momento === 'revision'
  const [sumando, setSumando] = useState(false)
  const hayBoton = (paso.accion === 'entregar' && puedo.entregar) || (puedo.decidir && resumen.momento === 'revision') || mandaOtra

  return (
    <div className="min-w-0 flex-1 space-y-8 overflow-y-auto overscroll-contain px-4 py-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] sm:px-6 sm:py-6">
      {/* 1. Dónde está y a quién le toca: una sola línea, con su botón. */}
      <section aria-label="Dónde está la pieza" className="space-y-4">
        {!unaFase && <LineaDeFases resumen={resumen} />}
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
          <div className="min-w-0">
            {cabecera && (
              <p className="mb-1 text-xs font-semibold text-slate-600 dark:text-slate-400">
                {cabecera}
                {resumen.momento === 'cambios' && (
                  <> · <span className="text-red-700 dark:text-red-400">Volvió con cambios</span></>
                )}
              </p>
            )}
            <p className="text-lg font-semibold leading-snug text-slate-900 dark:text-slate-100">{paso.texto}</p>
            {/* Con una cadena de varios, quién ya aprobó y a quién le toca. */}
            {resumen.momento === 'revision' && enCurso && detalle.aprobadores.length > 1 && (
              <CadenaDeAprobacion detalle={detalle} version={enCurso} />
            )}
          </div>
          {hayBoton && (
            <div className="flex shrink-0 flex-wrap gap-2">
              {paso.accion === 'entregar' && puedo.entregar && (
                <Boton variante="primario" onClick={() => setModo('entregar')} className="flex-1 sm:flex-none">
                  {resumen.momento === 'cambios' ? `Entregar versión ${resumen.ronda + 1}` : 'Entregar'}
                </Boton>
              )}
              {mandaOtra && puedo.sumar && !sumando && (
                <Boton onClick={() => setSumando(true)} className="flex-1 sm:flex-none">Sumar archivos</Boton>
              )}
              {mandaOtra && (
                <Boton onClick={() => setModo('entregar')} className="flex-1 sm:flex-none">Mandar versión nueva</Boton>
              )}
              {puedo.decidir && resumen.momento === 'revision' && (
                <Boton variante={puedo.comoRespaldo ? 'secundario' : 'primario'} onClick={() => setModo('revisar')} className="flex-1 sm:flex-none">
                  {puedo.comoRespaldo ? 'Revisar como respaldo' : 'Revisar ahora'}
                </Boton>
              )}
            </div>
          )}
        </div>
        {resumen.momento === 'aprobada' && puedo.devolver && (
          <DevolverAprobada tareaId={tarea.id} siguiente={`Entrega ${detalle.fases.length + 1}`} onListo={onRecargar} />
        )}
        {mandaOtra && sumando && enCurso && (
          <SumarArchivos
            detalle={detalle}
            version={enCurso}
            onListo={() => { setSumando(false); onRecargar(); huboCambios() }}
            onCancelar={() => setSumando(false)}
          />
        )}
      </section>

      {faseDevuelta?.motivo && resumen.momento !== 'aprobada' && (
        // Rojo: es un cambio pedido (una raya, no una caja).
        <Aviso tono="peligro" titulo={`Reabierta después de aprobada: ${faseDevuelta.nombre}`}>
          <p className="whitespace-pre-line">{faseDevuelta.motivo}</p>
          {faseDevuelta.abiertaPor != null && (
            <p className={`mt-1 text-xs ${TEXTO_SUAVE}`}>Lo pidió {nombreDe(faseDevuelta.abiertaPor)}</p>
          )}
        </Aviso>
      )}

      {/* 2. La versión en curso, grande. Si volvió con cambios, es lo que hay que corregir. */}
      {ultimaDeFase && (resumen.momento === 'cambios' ? (
        // El número, solo si hay marcas: los cambios pueden venir solo
        // escritos (desde el tablero es lo común), y "(0)" decía que no había
        // nada que corregir. Lo escrito va arriba de la imagen.
        <Seccion id="hay-que-corregir" titulo="Lo que hay que corregir" cuenta={aCorregir.length > 0 ? aCorregir.length : null}>
          <div className="space-y-3">
          {comentariosDeVuelta.map((d, i) => (
            <p key={i} className="whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">
              {/* Quien lo escribió: el respaldo, si decidió por otro. */}
              <span className="font-semibold text-slate-900 dark:text-slate-100">{nombreDe(d.decididoPor ?? d.aprobador)}:</span> «{d.comentario}»
            </p>
          ))}
          {/* key: al entregar, la ficha pasa de la ronda que volvió a la nueva
              y la imagen elegida no tiene que quedar la de la ronda vieja. */}
          <VersionGrande key={ultimaDeFase.id} detalle={detalle} version={ultimaDeFase} />
          <ListaDeMarcas marcas={aCorregir} version={ultimaDeFase} />
          </div>
        </Seccion>
      ) : (
        <section aria-label={`Versión ${ultimaDeFase.ronda}`} className="space-y-3">
          <p className={`text-sm ${TEXTO_SUAVE}`}>
            v{ultimaDeFase.ronda} · {fechaYHora(ultimaDeFase.fecha)} · la subió {nombreDe(ultimaDeFase.subidaPor)}
          </p>
          {comentariosDelOk.map((d, i) => (
            <p key={i} className="whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">
              <span className="font-semibold text-slate-900 dark:text-slate-100">{nombreDe(d.decididoPor ?? d.aprobador)}:</span> «{d.comentario}»
            </p>
          ))}
          <VersionGrande key={ultimaDeFase.id} detalle={detalle} version={ultimaDeFase} />
          {ultimaDeFase.comentario && (
            <p className="whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">
              <span className="font-semibold text-slate-900 dark:text-slate-100">Nota:</span> «{ultimaDeFase.comentario}»
            </p>
          )}
          {/* Las piezas del pedido que no venían, y por qué (21/11/2026). */}
          <LoQueFalta detalle={detalle} version={ultimaDeFase} />
          <ListaDeMarcas marcas={ultimaDeFase.marcas} version={ultimaDeFase} />
        </section>
      ))}

      {/* 3. Antes de la primera entrega, lo que se pidió es lo que hay que leer: abierto. */}
      <Brief detalle={detalle} abiertoAlInicio={resumen.ronda === 0 && resumen.momento === 'produccion' && !detalle.fases.some(f => f.versiones.length > 0)} onRecargar={onRecargar} />

      {/* 4. Todas las versiones, cerradas. */}
      <Rondas detalle={detalle} />

      {/* En pantalla chica, los comentarios van acá; en grande, al costado. */}
      <Comentarios detalle={detalle} onRecargar={onRecargar} donde="abajo" className="flex flex-col lg:hidden" />

      {/* Una tarjeta sin acción (24/11/2026) no tiene ficha en el calendario:
          su nombre, su fecha y su responsable se cambian acá. */}
      {puedeConfigurar && detalle.accion.sinAccion && <EditarTarjetaSinAccion detalle={detalle} onListo={onRecargar} />}
      {puedeConfigurar && (
        <Boton variante="link" onClick={() => setModo('configurar')} className="-ml-2">
          Cambiar el pedido, las fases o quiénes aprueban
        </Boton>
      )}
    </div>
  )
}

/**
 * Los comentarios de la tarjeta, como en Trello (17/11/2026: "deberíamos tener
 * una opción de poner comentario como tiene Trello en un costado, para así
 * poder explicar cambios y cosas así"). Los ve y los escribe cualquiera que ve
 * la tarjeta: el equipo y el tablero al que va; a los demás les llega a la
 * campanita.
 */
function Comentarios({ detalle, onRecargar, donde, className = '' }: {
  detalle: DetalleEntregas
  onRecargar: () => void
  /** Al costado (pantalla grande, su propia columna con margen) o abajo, como
   *  una parte más de la ficha: alineada con las otras y con su línea arriba. */
  donde: 'costado' | 'abajo'
  className?: string
}) {
  const comentarios = detalle.comentarios ?? []
  const [texto, setTexto] = useState('')
  const [mandando, setMandando] = useState(false)
  const id = `comentar-${detalle.tarea.id}-${donde}`
  const margen = donde === 'costado' ? 'px-4' : ''

  async function comentar() {
    const t = texto.trim()
    if (!t || mandando) return
    setMandando(true)
    try {
      await entregasApi.comentar(detalle.tarea.id, { id: `co-${crypto.randomUUID()}`, texto: t })
      setTexto('')
      onRecargar()
    } catch (e) {
      toast.error(detalleDeError(e) ?? 'No se pudo guardar el comentario. Probá de nuevo.')
    } finally {
      setMandando(false)
    }
  }

  return (
    <section aria-labelledby={`${id}-titulo`} className={`${donde === 'abajo' ? `border-t pt-5 ${LINEA}` : ''} ${className}`}>
      {/* Desde el 26/11/2026, sin burbujas de color: cada comentario en su
          renglón, con quién y cuándo arriba (el tuyo dice «Vos»). */}
      <h3 id={`${id}-titulo`} className={`${donde === 'costado' ? 'px-4 pt-4' : ''} text-base font-semibold ${TEXTO}`}>
        Comentarios
        {comentarios.length > 0 && <>{' '}<span className="ml-1 font-normal tabular-nums text-slate-500 dark:text-slate-400">{comentarios.length}</span></>}
      </h3>
      <div className={`min-h-0 flex-1 overflow-y-auto py-2 ${margen}`}>
        {comentarios.length === 0 ? (
          <p className={`py-1 text-sm ${TEXTO_SUAVE}`}>Todavía no hay comentarios. Usalos para explicar cambios o hacer preguntas.</p>
        ) : (
          <ol className="divide-y divide-slate-200 dark:divide-slate-800">
            {comentarios.map(c => (
              <li key={c.id} className="py-2.5">
                <p className="text-xs font-semibold text-slate-700 dark:text-slate-300">
                  {c.mio ? 'Vos' : (c.autorNombre ?? 'Alguien del equipo')}
                  {c.fecha && <span className="font-normal text-slate-500 dark:text-slate-400"> · {fechaYHora(c.fecha)}</span>}
                </p>
                <p className={`mt-0.5 whitespace-pre-line break-words text-sm ${TEXTO}`}>{c.texto}</p>
              </li>
            ))}
          </ol>
        )}
      </div>
      <div className={`space-y-2 border-t py-3 ${margen} ${LINEA}`}>
        <label htmlFor={id} className="sr-only">Escribí un comentario</label>
        <textarea
          id={id}
          value={texto}
          onChange={e => setTexto(e.target.value)}
          onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) { e.preventDefault(); void comentar() } }}
          rows={2}
          maxLength={2000}
          placeholder="Escribí un comentario…"
          className={`${CAMPO} !h-auto py-2`}
        />
        {/* Secundario: el botón principal de la ficha es el de arriba (entregar o revisar). */}
        <Boton onClick={() => void comentar()} disabled={!texto.trim()} cargando={mandando} className="w-full">
          Comentar
        </Boton>
      </div>
    </section>
  )
}

/**
 * Devolver una pieza que ya estaba aprobada, con lo que hay que cambiar.
 *
 * Pedido de Ivan (17/11/2026): con la entrega aprobada "no aparece algo para
 * evaluar, un cuadro de texto o algo donde poder escribir algo para que
 * podamos volver para atrás el arte". Esto abre la Entrega siguiente (2, 3...
 * sin tope) y le avisa a quien entrega, con el texto.
 */
function DevolverAprobada({ tareaId, siguiente, onListo }: { tareaId: string; siguiente: string; onListo: () => void }) {
  const huboCambios = useVistaEntregas(s => s.huboCambios)
  const [abierto, setAbierto] = useState(false)
  const [texto, setTexto] = useState('')
  const [enviando, setEnviando] = useState(false)

  async function devolver() {
    const comentario = texto.trim()
    if (!comentario || enviando) return
    setEnviando(true)
    try {
      const { data } = await entregasApi.devolver(tareaId, comentario)
      toast.success(`Reabierta: le toca entregar ${data.fase.nombre}.`)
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
        Se abre la {siguiente} y le llega el aviso a quien la hace, con este texto.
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

/** "Marta ✓ → Carlos (le toca) → …": quién ya aprobó esta versión y a quién le toca. */
function CadenaDeAprobacion({ detalle, version }: { detalle: DetalleEntregas; version: Version }) {
  const nombreDe = (id: number | null) => (id != null ? detalle.personas[String(id)] : null) ?? 'alguien'
  const turno = detalle.resumen.aprobadorDeTurno
  return (
    <ol className="mt-1.5 flex flex-wrap items-center gap-1.5 text-sm">
      {detalle.aprobadores.map((id, i) => {
        const d = version.decisiones.find(x => x.aprobador === id)
        const toca = id === turno
        return (
          <li key={id} className="flex items-center gap-1.5">
            {i > 0 && <ArrowRight className="h-3.5 w-3.5 text-slate-400" aria-hidden />}
            <span className={`flex items-center gap-1 ${
              d ? 'text-green-700 dark:text-green-400' : toca ? 'font-semibold text-slate-900 dark:text-slate-100' : 'text-slate-600 dark:text-slate-400'
            }`}>
              {d && <Check className="h-3.5 w-3.5" strokeWidth={3} aria-hidden />}
              {nombreDe(id)}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

/** Cómo está cada ronda, en una palabra con su cuadradito (Indicador, en
 *  ui.tsx). El rojo es solo para la que volvió con cambios (Ivan,
 *  19/11/2026: "está bueno que aparezca en rojo para resaltar que son
 *  cambios"); lo demás, sin color de más. */
type ComoSeVe = { texto: string; tono: TonoDeIndicador; hueco?: boolean }
const ESTADO_VERSION: Record<Version['estado'], ComoSeVe> = {
  revision: { texto: 'En revisión', tono: 'gris', hueco: true },
  aprobada: { texto: 'Aprobada', tono: 'verde' },
  cambios: { texto: 'Volvió con cambios', tono: 'rojo' },
  // El OK para avanzar con lo que falta (25/11/2026): no es «Aprobada».
  avanzar: { texto: 'OK para avanzar', tono: 'verde', hueco: true },
  // La agencia mandó otra antes de que la revisaran (25/11/2026, ir y venir).
  reemplazada: { texto: 'Reemplazada por una nueva', tono: 'gris' },
}

/**
 * Una versión, grande: la imagen con sus marcas, las otras imágenes como
 * miniaturas y, abajo, de dónde bajar el original y la vista previa. La usa
 * la ficha para la versión en curso y cada ronda al abrirse. El original es
 * el ZIP que mandó la agencia, si vino (19/11/2026: se guarda tal cual), o
 * el link.
 */
function VersionGrande({ detalle, version, claseImagen = 'max-h-[64vh]' }: {
  detalle: DetalleEntregas
  version: Version
  /** El alto máximo de la imagen: más chica adentro de una ronda abierta. */
  claseImagen?: string
}) {
  const [activa, setActiva] = useState(version.imagenes[0]?.id ?? null)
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
  // Lo que va bajando el ZIP (0 a 1), o null si no se está bajando.
  const [bajandoZip, setBajandoZip] = useState<number | null>(null)

  /** Bajar el ZIP original de la ronda (19/11/2026, Ivan: "cuando lo subís
   *  deberías de subir la carpeta comprimida"): el que mandó la agencia, tal
   *  cual y con su nombre. Viaja con la sesión, como las imágenes. */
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

  /** Bajar las imágenes de esta ronda (16/11/2026: "para no andar pidiéndolos
   *  por mail"). Son las mismas imágenes comprimidas que se ven (no se guarda
   *  nada nuevo: la base es de 500 MB): sirven para revisar, no para
   *  publicar. El archivo final es el original, que es el ZIP (si vino) o el
   *  link; por eso el botón dice qué es lo que baja. */
  async function descargar() {
    setBajando(true)
    try {
      const fase = detalle.fases.find(f => f.id === version.faseId)?.nombre ?? 'Entrega'
      const base = `${detalle.tarea.titulo} - ${fase} - v${version.ronda} - vista previa`.replace(/[\\/:*?"<>|]+/g, '-')
      for (const [i, im] of vivas.entries()) {
        const url = await urlDeImagen(im.id, 'grande')
        const a = document.createElement('a')
        a.href = url
        a.download = vivas.length > 1 ? `${base} - ${i + 1}.jpg` : `${base}.jpg`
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
          Las imágenes de esta ronda ya se borraron (se guardan hasta un tiempo después de terminada la acción). Quedan las marcas y las decisiones.
        </Aviso>
      ) : activa ? (
        <ImagenConMarcas imagenId={activa} pines={pines} claseImagen={claseImagen} etiqueta={`Versión ${version.ronda}`} ronda={vivas.map(i => i.id)} />
      ) : null}

      {!todasPurgadas && version.imagenes.length > 1 && (
        <div className="flex justify-center gap-2 overflow-x-auto">
          {version.imagenes.map((im, i) => (
            <button key={im.id} type="button" onClick={() => setActiva(im.id)} aria-pressed={im.id === activa} aria-label={`Ver la imagen ${i + 1}`}
              className={`shrink-0 rounded-sm p-0.5 ${im.id === activa ? 'ring-2 ring-brand-600' : 'opacity-70 hover:opacity-100'}`}>
              <Miniatura imagenId={im.id} etiqueta={`Imagen ${i + 1}`} className="h-14 w-14" />
            </button>
          ))}
        </div>
      )}

      {/* Una ronda que vino solo con un link (16/11/2026: "imágenes y/o un link"). */}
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
              title={`El original de esta versión, tal cual lo mandaron: ${zip.nombre}`}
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
              title="Las imágenes de esta versión, achicadas para revisar (1600 px, JPEG): no son el archivo final"
            >
              Vista previa (1600 px)
            </Boton>
          )}
          {zip && !zip.guardado ? (
            // No había lugar al entregar (el tope de los ZIP o la base): la
            // ronda quedó, el ZIP no (y no se borra nada para hacerle lugar).
            <span className="px-2 font-medium text-amber-800 dark:text-amber-300">
              {avisoZipSinGuardar(!!version.link, laHizoQuienMira)}
            </span>
          ) : !zip && !version.link && vivas.length > 0 && (
            <span className="px-2">
              {laHizoQuienMira ? 'Sin link al original: lo que se baja es la vista previa.' : 'Sin link al original: pedíselo a quien la hace.'}
            </span>
          )}
        </div>
      )}
    </div>
  )
}

/**
 * Las marcas, numeradas como en la imagen y del mismo color. La que la
 * agencia tildó como corregida (rondas de antes del 19/11/2026: ya no se
 * tilda) lleva el tilde y queda tachada. Si la ronda tiene varias imágenes
 * se dice en cuál está.
 */
function ListaDeMarcas({ marcas, version }: { marcas: Marca[]; version: Version }) {
  if (marcas.length === 0) return null
  const variasImagenes = version.imagenes.length > 1
  return (
    <ol className="space-y-1.5">
      {marcas.map(m => {
        const nImagen = variasImagenes ? version.imagenes.findIndex(i => i.id === m.imagenId) + 1 : 0
        return (
          <li key={m.id} className="flex items-start gap-2.5 text-sm">
            <NumeroDeMarca numero={m.numero} corregida={m.corregida} className="mt-px" />
            <span className={`min-w-0 leading-relaxed ${m.corregida ? 'text-slate-500 line-through decoration-slate-400 dark:text-slate-400' : 'text-slate-800 dark:text-slate-200'}`}>
              {m.texto}
              {nImagen > 0 && <span className="ml-1.5 text-xs text-slate-500 no-underline dark:text-slate-400">imagen {nImagen}</span>}
            </span>
          </li>
        )
      })}
    </ol>
  )
}

/** Quién decidió qué en una ronda, con lo que escribió. */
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

function Brief({ detalle, abiertoAlInicio = false, onRecargar }: { detalle: DetalleEntregas; abiertoAlInicio?: boolean; onRecargar: () => void }) {
  const [abierto, setAbierto] = useState(abiertoAlInicio)
  // Los archivos del pedido (24/11/2026: "como el Excel"): cuántos hay se ve
  // aunque esté cerrado.
  const adjuntos = detalle.adjuntos ?? []
  const { tipos } = useCatalogoDeTipos()
  // Lo tildado con sus medidas va arriba, como lista (18/11/2026: "deberíamos
  // tener las cosas estilo bullet list"). El detalle escrito viene con ese
  // mismo pedido adelante (así lo arma el servidor): se muestra solo lo que
  // escribió la persona, no el pedido dos veces.
  const pedido = detalle.tarea.pedido ?? null
  const tipo = tipos?.find(t => t.clave === detalle.tarea.tipo) ?? null
  const lista = pedidoEnLista(tipo, detalle.tarea.opciones ?? [], detalle.tarea.detalles ?? {})
  const valorDe = (clave: string) => (clave === 'detalle' ? detalleSinPedido(String(detalle.brief.detalle ?? ''), pedido) : detalle.brief[clave])
  const campos = camposDe(detalle.tipoPieza).filter(c => { const v = valorDe(c.clave); return v != null && v !== '' })
  return (
    // Una parte más de la ficha: su título (que la abre y la cierra) con una
    // línea arriba, y el pedido en listas, sin la caja azul ni la grilla gris
    // (26/11/2026).
    <section aria-labelledby={`pedido-${detalle.tarea.id}`} className={`border-t pt-5 ${LINEA}`}>
      <h3 id={`pedido-${detalle.tarea.id}`}>
        <button
          type="button"
          onClick={() => setAbierto(v => !v)}
          aria-expanded={abierto}
          className={`-ml-2 flex min-h-[44px] items-center gap-2 rounded px-2 text-left text-base font-semibold transition-colors hover:bg-slate-100 dark:hover:bg-slate-800 ${TEXTO}`}
        >
          Lo que se pidió
          {adjuntos.length > 0 && (
            <span className="text-sm font-normal text-slate-500 dark:text-slate-400">· {cuantosArchivos(adjuntos.length)}</span>
          )}
          <ChevronDown className={`h-4 w-4 text-slate-500 transition-transform dark:text-slate-400 ${abierto ? 'rotate-180' : ''}`} aria-hidden />
        </button>
      </h3>
      {abierto && (lista || pedido) && (
        <div className="mt-2 text-sm text-slate-800 dark:text-slate-100">
          {lista ? (
            <>
              {lista.items.length > 0 && (
                <>
                  <p className={`text-xs font-semibold ${TEXTO_SUAVE}`}>{lista.tipo}</p>
                  <ul className="mt-1.5 space-y-1">
                    {lista.items.map(i => (
                      <li key={i.nombre} className="flex gap-2 leading-snug">
                        <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-[1px] bg-slate-500 dark:bg-slate-400" aria-hidden />
                        <span className="min-w-0">
                          <span className="font-semibold">{i.nombre}</span>
                          {i.medida && <span className="text-slate-500 dark:text-slate-400"> · {i.medida}</span>}
                        </span>
                      </li>
                    ))}
                  </ul>
                </>
              )}
              {lista.datos.length > 0 && (
                <ul className={`space-y-1 ${lista.items.length > 0 ? `mt-2.5 border-t pt-2.5 ${LINEA}` : ''}`}>
                  {lista.datos.map(d => (
                    <li key={d.nombre} className="flex gap-2 leading-snug">
                      <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-[1px] bg-slate-500 dark:bg-slate-400" aria-hidden />
                      <span className="min-w-0 break-words"><span className="font-semibold">{d.nombre}:</span> {d.valor}</span>
                    </li>
                  ))}
                </ul>
              )}
            </>
          ) : (
            // Sin el catálogo de tipos (todavía cargando, o un tipo viejo): el
            // texto del servidor, un renglón por punto.
            <ul className="space-y-1">
              {(pedido ?? '').split(/\r?\n/).filter(l => l.trim()).map(l => (
                <li key={l} className="flex gap-2 leading-snug">
                  <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-[1px] bg-slate-500 dark:bg-slate-400" aria-hidden />
                  <span className="min-w-0 break-words">{l}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
      {abierto && (
        campos.length === 0 ? (
          pedido || lista || adjuntos.length > 0 ? null : <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">El pedido no tiene detalles cargados.</p>
        ) : (
          <dl className={`mt-3 grid gap-x-6 gap-y-3 border-t pt-3 text-sm sm:grid-cols-2 ${LINEA}`}>
            {campos.map(c => {
              const v = String(valorDe(c.clave))
              return (
                <div key={c.clave} className={c.entero ? 'sm:col-span-2' : ''}>
                  <dt className="text-xs font-semibold text-slate-600 dark:text-slate-400">
                    {/* Con el pedido arriba, lo escrito a mano es "el detalle". */}
                    {c.clave === 'detalle' && (pedido || lista) ? 'Detalle' : c.etiqueta}
                  </dt>
                  <dd className="whitespace-pre-line break-words text-slate-800 dark:text-slate-200">
                    {c.tipo === 'fecha' ? fechaCorta(v) : c.tipo === 'url' && /^https?:\/\//i.test(v)
                      ? <a href={v} target="_blank" rel="noopener noreferrer" className="text-brand-700 underline dark:text-brand-300">{v}</a>
                      : v}
                  </dd>
                </div>
              )
            })}
          </dl>
        )
      )}
      {abierto && (adjuntos.length > 0 || detalle.puedoAdjuntar) && (
        <div className="mt-2">
          <ListaDeAdjuntos desde={detalle.tarea.id} adjuntos={adjuntos} puedeAdjuntar={!!detalle.puedoAdjuntar} onCambio={onRecargar} />
        </div>
      )}
    </section>
  )
}

/**
 * Todas las rondas, de la más nueva a la más vieja, cada una en un renglón
 * cerrado ("Ronda 1 · Volvió con cambios · Publicis · 19/11"). Tocarlo la
 * abre: la imagen con sus marcas, la lista y quién decidió qué. Es el mismo
 * gesto de las tareas en el calendario. Ivan (19/11/2026): "Si querés mostrar
 * un historial de rondas, abajo del todo, tipo ronda 1, ronda 2, ronda 3…
 * mostralas en versión minimalista, cerraditas, y si la persona quiere
 * expandir la ronda 1 para ver el detalle de qué ocurrió en esa ronda, que
 * lo pueda hacer". Sin "La última versión" ni "Rondas anteriores": la de
 * arriba ya es la última, y acá están todas.
 */
function Rondas({ detalle }: { detalle: DetalleEntregas }) {
  const filas = detalle.fases
    .flatMap(f => f.versiones.map(v => ({ fase: f, version: v })))
    .sort((a, b) => b.fase.orden - a.fase.orden || b.version.ronda - a.version.ronda)
  if (filas.length === 0) return null
  return (
    // Una tabla: un renglón por versión, separados por una línea (eran cajas
    // redondeadas una abajo de la otra, 26/11/2026).
    <Seccion id="rondas" titulo="Versiones" cuenta={filas.length} linea>
      <ol className={`divide-y border-y ${LINEA} divide-slate-300 dark:divide-slate-700`}>
        {filas.map(({ fase, version }) => (
          <Ronda key={version.id} detalle={detalle} fase={fase} version={version} conFase={detalle.fases.length > 1} />
        ))}
      </ol>
    </Seccion>
  )
}

function Ronda({ detalle, fase, version, conFase }: {
  detalle: DetalleEntregas
  fase: FaseDetalle
  version: Version
  /** Con varias fases, el renglón dice de cuál es ("Boceto · v2"). */
  conFase: boolean
}) {
  const [abierta, setAbierta] = useState(false)
  const nombreDe = (id: number | null) => (id != null ? detalle.personas[String(id)] : null) ?? 'Alguien'
  // Un estado que la pantalla todavía no conoce (el servidor se publica
  // aparte): su palabra, en gris, en lugar de romper la ficha.
  const estado: ComoSeVe = ESTADO_VERSION[version.estado] ?? { texto: String(version.estado), tono: 'gris' }
  // Quién la entregó: la agencia por su nombre (es como la nombra Ivan:
  // "Publicis · 19/11"); si la hace alguien de Tienda, esa persona.
  const hace = detalle.tarea.quienLaHace
  const quien = hace && hace.tipo !== 'tienda' && hace.nombre ? hace.nombre : nombreDe(version.subidaPor)
  return (
    <li>
      <button
        type="button"
        onClick={() => setAbierta(v => !v)}
        aria-expanded={abierta}
        title={abierta ? 'Cerrar' : 'Ver esta versión'}
        className={`flex min-h-[48px] w-full items-center gap-2 px-2 text-left text-sm transition-colors sm:min-h-[44px] ${
          abierta ? '' : 'hover:bg-slate-50 dark:hover:bg-slate-800/60'
        }`}
      >
        <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-1.5 gap-y-0.5">
          <span className="font-semibold text-slate-900 dark:text-slate-100">{conFase ? `${fase.nombre} · ` : ''}v{version.ronda}</span>
          <span className="text-slate-600 dark:text-slate-400">· {fechaYHora(version.fecha)}</span>
          <Indicador tono={estado.tono} hueco={estado.hueco} className="mx-1.5">{estado.texto}</Indicador>
          <span className="text-slate-600 dark:text-slate-400">{quien}</span>
        </span>
        <ChevronDown className={`h-4 w-4 shrink-0 text-slate-500 transition-transform duration-200 dark:text-slate-400 ${abierta ? 'rotate-180' : ''}`} aria-hidden />
      </button>
      {abierta && (
        <div className="space-y-3 px-2 pb-4 pt-1">
          <p className={`text-xs ${TEXTO_SUAVE}`}>La subió {nombreDe(version.subidaPor)} · {fechaYHora(version.fecha)}</p>
          <VersionGrande detalle={detalle} version={version} claseImagen="max-h-[50vh]" />
          {version.comentario && (
            <p className="whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">
              <span className="font-semibold text-slate-900 dark:text-slate-100">Nota:</span> «{version.comentario}»
            </p>
          )}
          <LoQueFalta detalle={detalle} version={version} />
          <ListaDeMarcas marcas={version.marcas} version={version} />
          <Decisiones detalle={detalle} version={version} />
        </div>
      )}
    </li>
  )
}

// ---------------------------------------------------------------------------
// Cambiar el pedido, las fases o los aprobadores
// ---------------------------------------------------------------------------

function EditarConfiguracion({ detalle, onListo, onCancelar }: {
  detalle: DetalleEntregas
  onListo: () => void
  onCancelar: () => void
}) {
  const { user } = useCurrentUser()
  const [personas, setPersonas] = useState<Persona[]>([])
  const [guardando, setGuardando] = useState(false)
  const [config, setConfig] = useState<ConfigEntregas>(() => ({
    tipoPieza: detalle.tipoPieza,
    brief: Object.fromEntries(Object.entries(detalle.brief).map(([k, v]) => [k, String(v)])),
    fases: detalle.fases.map(f => ({ id: f.id, nombre: f.nombre, bloqueada: f.versiones.length > 0 || f.estado === 'aprobada' })),
    aprobadores: detalle.aprobadores,
  }))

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
  const falta = faltaEnConfig(config, responsableId)

  async function guardar() {
    if (falta || guardando) return
    setGuardando(true)
    try {
      await entregasApi.configurar(detalle.tarea.id, configParaEnviar(config))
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
            personas={personas}
            responsableId={responsableId}
            usuarioId={user?.id ?? null}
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
