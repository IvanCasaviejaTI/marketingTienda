'use client'

import { useEffect, useRef, useState } from 'react'
import { usePathname } from 'next/navigation'
import {
  ArrowRight, Building2, Check, ChevronDown, Clock, Download, ExternalLink, FileArchive, Link2, UserRound, X,
} from 'lucide-react'
import { toast } from 'sonner'
import { calendarioApi, entregasApi } from '@/lib/api'
import {
  camposDe, enviosPorFecha, etiquetaDecision, fechaDelEnvio, fechaYHora, nombreDeFase, pasoEnLaVista, proximoPaso,
  reaperturas, seNombranLasFases, tipoDePieza, versionAnterior,
  type DetalleEntregas, type EnvioDeLaTarjeta, type Marca, type Version,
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
                <span className="flex items-center gap-1"><Building2 className="h-4 w-4" aria-hidden /> La hace {quienLaHaceTexto(t.quienLaHace)}</span>
              ) : (
                // «La hace», como con una agencia: «Entrega Nao» se leía como un sustantivo.
                <span className="flex items-center gap-1"><UserRound className="h-4 w-4" aria-hidden /> La hace {t?.asignadoA != null ? detalle.personas[String(t.asignadoA)] ?? 'alguien' : 'nadie todavía'}</span>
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
 * La tarjeta, mirando: la misma para el equipo y para la agencia, en la
 * notebook y en el teléfono. Ivan, 26/11/2026, mirando una tarjeta de
 * verdad: «El pedido de lo que nosotros realizamos al principio de todo
 * debería ser lo que quede más arriba. Acá la imagen queda arriba del pedido
 * y confunde: tenés que andar bajando a ver dónde está el pedido. Es a
 * trasmano para la agencia». De arriba para abajo:
 *
 *  1. Lo que se pidió, siempre a la vista (ver Pedido).
 *  2. En qué está, en una línea, con un solo botón principal (ver Estado).
 *  3. Lo que mandaron, por fecha: el último envío abierto y los demás
 *     cerrados (ver LoQueMandaron).
 *  4. Los comentarios: al costado desde la notebook grande; en el teléfono,
 *     acá, al final.
 *
 * Sin nada de la IA y sin «Faltan N piezas del pedido» (Ivan: «esos son
 * arreglos que debería darte la IA una vez que vos le ponés revisar tarea,
 * pero no deberían ser arreglos que aparezcan en la tarjeta»): eso vive en la
 * revisión. Sin números (25-26/11: «eliminar entrega 1, entrega 2, entrega
 * 3…»): cada envío se nombra por su fecha. Si volvió con cambios, lo dice el
 * último envío, abierto: las marcas sobre la imagen y lo que escribió el
 * equipo, sin alarmas.
 *
 * Es lo que se abre al tocar una tarjeta, siempre (Ivan, 19/11/2026: "si yo
 * aprieto arriba de la tarjeta, me abre automáticamente la parte de
 * corrección y no me abre la tarjeta en sí"): mandar y revisar salen del
 * botón de la línea del estado.
 */
function Resumen({ detalle, usuarioId, puedeConfigurar, onRecargar }: {
  detalle: DetalleEntregas
  usuarioId: number | null
  puedeConfigurar: boolean
  onRecargar: () => void
}) {
  const setModo = useVistaEntregas(s => s.setModo)
  const envios = enviosPorFecha(detalle.fases)
  return (
    <div className="min-w-0 flex-1 space-y-8 overflow-y-auto overscroll-contain px-4 py-5 pb-[max(1.25rem,env(safe-area-inset-bottom))] sm:px-6 sm:py-6">
      <Pedido detalle={detalle} onRecargar={onRecargar} />
      <Estado detalle={detalle} usuarioId={usuarioId} onRecargar={onRecargar} />
      {envios.length > 0 && <LoQueMandaron detalle={detalle} envios={envios} />}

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
 * En qué está la tarjeta, en una línea, entre dos rayas, con un solo botón
 * principal: lo que le toca hacer a quien mira («Mandar a aprobar», «Volver
 * a mandar», «Revisar ahora»). Si volvió con cambios, se dice arriba, en una
 * palabra en rojo (qué pidieron está en el último envío, abajo). Con una
 * cadena de varios que aprueban, quién ya aprobó. Con fases armadas a mano
 * (Boceto, Arte final), la línea de fases; las que arma la plataforma
 * («Pedido», «Reabierta el 26/11», las viejas «Entrega 2») no se nombran.
 *
 * Esperando que lo revisen, quien la hace igual puede mandar otro envío (que
 * reemplaza al que espera) o sumarle archivos (25/11/2026, «ir y venir»):
 * esos van en blanco, porque no son lo que sigue.
 */
function Estado({ detalle, usuarioId, onRecargar }: {
  detalle: DetalleEntregas
  usuarioId: number | null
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
  const mandar = paso.accion === 'entregar' && puedo.entregar
  const mandaOtro = puedo.entregar && resumen.momento === 'revision'
  const revisar = puedo.decidir && resumen.momento === 'revision'
  const [sumando, setSumando] = useState(false)

  return (
    <section aria-label="En qué está" className={`space-y-4 border-y py-4 ${LINEA}`}>
      {seNombranLasFases(resumen.fases) && <LineaDeFases resumen={resumen} />}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
        <div className="min-w-0">
          {resumen.momento === 'cambios' && (
            <p className="mb-1"><Indicador tono="rojo">Volvió con cambios</Indicador></p>
          )}
          <p className={`text-lg font-semibold leading-snug ${TEXTO}`}>{paso.texto}</p>
          {/* Con una cadena de varios, quién ya aprobó y a quién le toca. */}
          {resumen.momento === 'revision' && enCurso && detalle.aprobadores.length > 1 && (
            <CadenaDeAprobacion detalle={detalle} version={enCurso} />
          )}
        </div>
        {(mandar || mandaOtro || revisar) && (
          <div className="flex shrink-0 flex-wrap gap-2">
            {mandar && (
              <Boton variante="primario" onClick={() => setModo('entregar')} className="flex-1 sm:flex-none">
                {resumen.momento === 'cambios' ? 'Volver a mandar' : 'Mandar a aprobar'}
              </Boton>
            )}
            {mandaOtro && puedo.sumar && !sumando && (
              <Boton onClick={() => setSumando(true)} className="flex-1 sm:flex-none">Sumar archivos</Boton>
            )}
            {mandaOtro && (
              <Boton onClick={() => setModo('entregar')} className="flex-1 sm:flex-none">Mandar otro envío</Boton>
            )}
            {revisar && (
              <Boton variante={puedo.comoRespaldo ? 'secundario' : 'primario'} onClick={() => setModo('revisar')} className="flex-1 sm:flex-none">
                {puedo.comoRespaldo ? 'Revisar como respaldo' : 'Revisar ahora'}
              </Boton>
            )}
          </div>
        )}
      </div>
      {resumen.momento === 'aprobada' && puedo.devolver && <DevolverAprobada tareaId={tarea.id} onListo={onRecargar} />}
      {mandaOtro && sumando && enCurso && (
        <SumarArchivos
          detalle={detalle}
          version={enCurso}
          onListo={() => { setSumando(false); onRecargar(); huboCambios() }}
          onCancelar={() => setSumando(false)}
        />
      )}
    </section>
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
 * previa. La usa cada envío de «Lo que mandaron» al abrirse. El original es
 * el ZIP que mandó la agencia, si vino (19/11/2026: se guarda tal cual), o
 * el link.
 */
function VersionGrande({ detalle, version, claseImagen = 'max-h-[64vh]' }: {
  detalle: DetalleEntregas
  version: Version
  /** El alto máximo de la imagen. */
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

  /** Bajar el ZIP original del envío (19/11/2026, Ivan: "cuando lo subís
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
          Las imágenes de este envío ya se borraron (se guardan hasta un tiempo después de terminada la acción). Quedan las marcas y las decisiones.
        </Aviso>
      ) : activa ? (
        <ImagenConMarcas imagenId={activa} pines={pines} claseImagen={claseImagen} etiqueta={nombreDelEnvio(detalle, version)} ronda={vivas.map(i => i.id)} />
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
              title={`El original de este envío, tal cual lo mandaron: ${zip.nombre}`}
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
 * agencia tildó como corregida (envíos de antes del 19/11/2026: ya no se
 * tilda) lleva el tilde y queda tachada. Si el envío tiene varias imágenes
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
 * La lista con viñetas (cada pieza con su medida, en dos columnas desde la
 * notebook; 18/11/2026: "deberíamos tener las cosas estilo bullet list"), los
 * datos (el CTA), el detalle escrito, los archivos del pedido para bajar y,
 * si se reabrió después de aprobada, lo que se pidió al reabrir con su fecha
 * («Reabierta el 26/11: …»): lo que está en curso con la raya roja de lo que
 * hay que cambiar; lo de antes, en gris. Las tarjetas viejas (las «Entrega
 * 2») se ven igual, por su fecha.
 *
 * El detalle escrito viene con el mismo pedido adelante (así lo arma el
 * servidor): se muestra solo lo que escribió la persona.
 */
function Pedido({ detalle, onRecargar }: { detalle: DetalleEntregas; onRecargar: () => void }) {
  const adjuntos = detalle.adjuntos ?? []
  const { tipos } = useCatalogoDeTipos()
  const pedido = detalle.tarea.pedido ?? null
  const tipo = tipos?.find(t => t.clave === detalle.tarea.tipo) ?? null
  const lista = pedidoEnLista(tipo, detalle.tarea.opciones ?? [], detalle.tarea.detalles ?? {})
  const valorDe = (clave: string) => (clave === 'detalle' ? detalleSinPedido(String(detalle.brief.detalle ?? ''), pedido) : detalle.brief[clave])
  const campos = camposDe(detalle.tipoPieza).filter(c => { const v = valorDe(c.clave); return v != null && v !== '' })
  const reabiertas = reaperturas(detalle.fases, detalle.resumen.momento === 'aprobada' ? null : detalle.resumen.faseActual)
  const nombreDe = (id: number | null) => (id != null ? detalle.personas[String(id)] : null) ?? 'alguien'
  const lineas = (pedido ?? '').split(/\r?\n/).map(l => l.trim()).filter(Boolean)
  const vacio = !lista && lineas.length === 0 && campos.length === 0 && adjuntos.length === 0 && !detalle.puedoAdjuntar
    && reabiertas.length === 0
  const vineta = <span className="mt-[7px] h-1.5 w-1.5 shrink-0 rounded-[1px] bg-slate-500 dark:bg-slate-400" aria-hidden />

  return (
    <Seccion id={`pedido-${detalle.tarea.id}`} titulo="Lo que se pidió">
      <div className="space-y-4 text-sm text-slate-800 dark:text-slate-100">
        {lista ? (
          <div>
            {lista.items.length > 0 && (
              <>
                <p className={`text-xs font-semibold ${TEXTO_SUAVE}`}>{lista.tipo}</p>
                {/* En dos columnas desde la notebook (un pedido de diez piezas no
                    empuja todo para abajo), que se leen de arriba para abajo. */}
                <ul className="mt-1.5 gap-x-8 sm:columns-2">
                  {lista.items.map(i => (
                    <li key={i.nombre} className="mb-1 flex break-inside-avoid gap-2 leading-snug">
                      {vineta}
                      <span className="min-w-0">
                        <span className="font-semibold">{i.nombre}</span>
                        {i.medida && <span className="text-slate-600 dark:text-slate-400"> · {i.medida}</span>}
                      </span>
                    </li>
                  ))}
                </ul>
              </>
            )}
            {lista.datos.length > 0 && (
              <ul className={`space-y-1 ${lista.items.length > 0 ? 'mt-2' : ''}`}>
                {lista.datos.map(d => (
                  <li key={d.nombre} className="flex gap-2 leading-snug">
                    {vineta}
                    <span className="min-w-0 break-words"><span className="font-semibold">{d.nombre}:</span> {d.valor}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : lineas.length > 0 && (
          // Sin el catálogo de tipos (todavía cargando, o un tipo viejo): el
          // texto del servidor, un renglón por punto.
          <ul className="space-y-1">
            {lineas.map(l => (
              <li key={l} className="flex gap-2 leading-snug">{vineta}<span className="min-w-0 break-words">{l}</span></li>
            ))}
          </ul>
        )}

        {campos.length > 0 && (
          <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
            {campos.map(c => {
              const v = String(valorDe(c.clave))
              return (
                <div key={c.clave} className={c.entero ? 'sm:col-span-2' : ''}>
                  <dt className={`text-xs font-semibold ${TEXTO_SUAVE}`}>
                    {/* Con el pedido arriba, lo escrito a mano es "el detalle". */}
                    {c.clave === 'detalle' && (pedido || lista) ? 'Detalle' : c.etiqueta}
                  </dt>
                  <dd className="mt-0.5 whitespace-pre-line break-words leading-relaxed text-slate-800 dark:text-slate-200">
                    {c.tipo === 'fecha' ? fechaCorta(v) : c.tipo === 'url' && /^https?:\/\//i.test(v)
                      ? <a href={v} target="_blank" rel="noopener noreferrer" className="text-brand-700 underline dark:text-brand-300">{v}</a>
                      : v}
                  </dd>
                </div>
              )
            })}
          </dl>
        )}

        {/* Los archivos del pedido (24/11/2026: "como el Excel"), para bajar. */}
        {(adjuntos.length > 0 || detalle.puedoAdjuntar) && (
          <div>
            {adjuntos.length > 0 && (
              <p className={`mb-1 text-xs font-semibold ${TEXTO_SUAVE}`}>Archivos · {cuantosArchivos(adjuntos.length)}</p>
            )}
            <ListaDeAdjuntos desde={detalle.tarea.id} adjuntos={adjuntos} puedeAdjuntar={!!detalle.puedoAdjuntar} onCambio={onRecargar} />
          </div>
        )}

        {/* Lo que se pidió al reabrirla, con su fecha: es otro pedido. */}
        {reabiertas.map(r => (
          <Aviso key={r.faseId} tono={r.actual ? 'peligro' : 'neutro'}>
            <p className="whitespace-pre-line">
              <span className={`font-semibold ${TEXTO}`}>{r.dia ? `Reabierta el ${r.dia}` : 'Reabierta'}:</span> {r.motivo}
            </p>
            {r.abiertaPor != null && <p className={`mt-0.5 text-xs ${TEXTO_SUAVE}`}>Lo pidió {nombreDe(r.abiertaPor)}</p>}
          </Aviso>
        ))}

        {vacio && <p className={TEXTO_SUAVE}>El pedido no tiene detalles cargados.</p>}
      </div>
    </Seccion>
  )
}

/**
 * Lo que mandaron, por fecha (26/11/2026; hasta ese día, «Versiones»: «v2 ·
 * fecha · estado», y la versión en curso aparte, grande, arriba del pedido).
 * Cada envío en un renglón: «Envío del 26/11, 14:32», cómo quedó y quién lo
 * mandó. El último va abierto: lo que vino, la nota y lo que se decidió (si
 * volvió con cambios, ahí están las marcas y lo que escribió el equipo); los
 * demás, cerrados, se abren tocándolos (Ivan, 19/11/2026: "mostralas en
 * versión minimalista, cerraditas, y si la persona quiere expandir (…) que lo
 * pueda hacer"). Las tarjetas de antes (con «Entrega 2», versiones y
 * decisiones viejas) se ven igual, por fecha. Con fases armadas a mano, cada
 * envío dice de cuál es («Arte final · Envío del…»).
 */
function LoQueMandaron({ detalle, envios }: { detalle: DetalleEntregas; envios: EnvioDeLaTarjeta[] }) {
  // Lo que abrió o cerró quien mira. Lo demás: el último abierto, también
  // cuando llega uno nuevo mientras se la mira (la tarjeta se pone al día sola).
  const [tocados, setTocados] = useState<Record<string, boolean>>({})
  const ultimo = envios[0]?.version.id ?? null
  return (
    <Seccion id="lo-que-mandaron" titulo="Lo que mandaron" cuenta={envios.length > 1 ? envios.length : null}>
      <ol className={`divide-y border-y ${LINEA} divide-slate-300 dark:divide-slate-700`}>
        {envios.map(({ version }) => (
          <Envio
            key={version.id}
            detalle={detalle}
            version={version}
            abierto={tocados[version.id] ?? version.id === ultimo}
            onAbrir={v => setTocados(t => ({ ...t, [version.id]: v }))}
          />
        ))}
      </ol>
    </Seccion>
  )
}

function Envio({ detalle, version, abierto, onAbrir }: {
  detalle: DetalleEntregas
  version: Version
  abierto: boolean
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
  return (
    <li>
      <button
        type="button"
        onClick={() => onAbrir(!abierto)}
        aria-expanded={abierto}
        title={abierto ? 'Cerrar' : 'Ver este envío'}
        className={`flex min-h-[48px] w-full items-center gap-2 px-2 text-left text-sm transition-colors sm:min-h-[44px] ${
          abierto ? '' : 'hover:bg-slate-50 dark:hover:bg-slate-800/60'
        }`}
      >
        <span className="flex min-w-0 flex-1 flex-wrap items-center gap-x-3 gap-y-0.5">
          <span className={`font-semibold ${TEXTO}`}>{nombreDelEnvio(detalle, version)}</span>
          <Indicador tono={estado.tono} hueco={estado.hueco}>{estado.texto}</Indicador>
          <span className="text-slate-600 dark:text-slate-400">{quien}</span>
        </span>
        <ChevronDown className={`h-4 w-4 shrink-0 text-slate-500 transition-transform duration-200 dark:text-slate-400 ${abierto ? 'rotate-180' : ''}`} aria-hidden />
      </button>
      {abierto && (
        <div className="space-y-3 px-2 pb-5 pt-1">
          {/* Lo que dijo quien lo mandó, antes de lo que vino. */}
          {version.comentario && (
            <p className="whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">
              <span className={`font-semibold ${TEXTO}`}>Nota:</span> «{version.comentario}»
            </p>
          )}
          {/* key: si llega otro envío mientras se mira, la imagen elegida no queda la del anterior. */}
          <VersionGrande key={version.id} detalle={detalle} version={version} claseImagen="max-h-[56vh]" />
          <Decisiones detalle={detalle} version={version} />
          <ListaDeMarcas marcas={version.marcas} version={version} />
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
