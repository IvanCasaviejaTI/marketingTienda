'use client'

import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { ChevronLeft, ChevronRight, Plus } from 'lucide-react'
import { esFinde, isoDe, nombreMes, rangoLargo } from '@/lib/calendario/fechas'
import {
  ANCHO_ETIQUETA, MINIMO_CON_DOW, MINIMO_CON_NUMERO, RELLENO_DE_LA_BARRA,
  abarcaDia, anchoDias, columnasDe, diaMarcadoEn, zoomParaNombres,
} from '@/lib/calendario/rejilla'
import { topesDelCelular } from '@/lib/calendario/celular'
import { useCalendario } from '@/lib/calendario/store'
import type { Barra, Mes } from '@/lib/calendario/tipos'
import { CLASE_SEMAFORO, type Semaforo } from '@/lib/calendario/semaforo'
import { textoSobre } from '@/lib/calendario/colores'
import { useEsCelular } from './useCelular'

export { ANCHO_ETIQUETA }

/**
 * El ancho de la columna de etiquetas, como lo usa la pantalla: la variable
 * CSS --ancho-etiqueta (232px en la notebook, 84px en el celular; ver
 * globals.css). El número de rejilla.ts queda de respaldo.
 */
export const ESTILO_ETIQUETA = `var(--ancho-etiqueta, ${ANCHO_ETIQUETA}px)`

/**
 * Alto de cada renglón. Era 30, con la letra en 11px: en una notebook había
 * que acercarse a la pantalla para leer el nombre de una acción (pedido de
 * Ivan, 12/11/2026: "tarjetas más grandes", pensadas para las notebooks y no
 * para un monitor de 27 pulgadas).
 *
 * Son 40 y no 38: un renglón con una acción ya medía 40 (la barra de 32, sus
 * 3 + 3 de aire y los 2 de la línea), y uno vacío quedaba en 38. Con la
 * etiqueta de 42 no se notaba; ahora que la etiqueta mide lo que su renglón,
 * todos tienen que medir lo mismo.
 */
export const ALTO_FILA = 40

// ---------------------------------------------------------------------------
// El ancho de los días de cada calendario
// ---------------------------------------------------------------------------

/**
 * Cada calendario (comercial, envíos, retail) tiene su propio ancho de día:
 * el que hace falta para que sus acciones muestren el nombre entero, y su
 * propio scroll de costado (Ivan, 06/12/2026). Lo reparte MarcoScroll a todo
 * lo que va adentro; afuera de un calendario vale el zoom de la persona.
 */
const ZoomDelCalendario = createContext<number | null>(null)

export function ConZoom({ zoom, children }: { zoom: number; children: ReactNode }) {
  return <ZoomDelCalendario.Provider value={zoom}>{children}</ZoomDelCalendario.Provider>
}

/** El ancho de un día donde se dibuja: el del calendario, o el zoom de la persona. */
export function useZoom(): number {
  const deLaPersona = useCalendario(s => s.zoom)
  return useContext(ZoomDelCalendario) ?? deLaPersona
}

// La letra de la barra (text-[13px] font-semibold), para medir los nombres.
const LETRA_DE_LA_BARRA = '600 13px'
// Lo que ocupan el puntito del semáforo y las flechitas de "viene de antes" y
// "sigue después", cada uno con su separación.
const ANCHO_DEL_PUNTO = 14
const ANCHO_DE_LA_FLECHA = 16
// El contador de tareas ("2/5") va solo si queda lugar después del nombre.
const ANCHO_DEL_CONTADOR = 36

let lienzo: CanvasRenderingContext2D | null | undefined
const medidas = new Map<string, number>()

/** Lo que mide un nombre escrito en la barra, en px (medido una vez y guardado). */
function anchoDelNombre(nombre: string): number {
  const guardada = medidas.get(nombre)
  if (guardada !== undefined) return guardada
  // En el servidor no hay dónde medir: una estimación por letra.
  let ancho = nombre.length * 7.6
  if (typeof document !== 'undefined') {
    if (lienzo === undefined) lienzo = document.createElement('canvas').getContext('2d')
    if (lienzo) {
      lienzo.font = `${LETRA_DE_LA_BARRA} ${getComputedStyle(document.body).fontFamily}`
      ancho = lienzo.measureText(nombre).width
    }
  }
  medidas.set(nombre, ancho)
  return ancho
}

/** Lo que ocupa una barra además de lo escrito: aire, rayita, punto y flechas. */
function rellenoDe(b: Barra, conPunto: boolean): number {
  return RELLENO_DE_LA_BARRA
    + (conPunto ? ANCHO_DEL_PUNTO : 0)
    + (b.vieneDeAntes ? ANCHO_DE_LA_FLECHA : 0)
    + (b.sigueDespues ? ANCHO_DE_LA_FLECHA : 0)
}

/**
 * Cuánto mide hoy 1px de la hoja de estilos: en una notebook la letra de la
 * página baja hasta el 80% y la barra con ella (globals.css, «El tamaño de
 * todo»). Los nombres se miden en 13px y el resultado se pasa a esta escala.
 */
function escalaDeLaLetra(): number {
  if (typeof document === 'undefined') return 1
  return (parseFloat(getComputedStyle(document.documentElement).fontSize) || 16) / 16
}

/** Lo que necesita una barra para mostrar su nombre entero en un renglón. */
function anchoParaLeerla(b: Barra, conPunto: boolean): number {
  return anchoDelNombre(b.nombre) + rellenoDe(b, conPunto)
}

/** Lo que necesita para que su palabra más larga entre sin partirse. */
function anchoDeSuPalabraMasLarga(b: Barra, conPunto: boolean): number {
  const palabras = b.nombre.split(/\s+/)
  return Math.max(0, ...palabras.map(anchoDelNombre)) + rellenoDe(b, conPunto)
}

/**
 * El ancho de un día para que se lean enteros los nombres de estas acciones
 * (ver zoomParaNombres). Se vuelve a medir cuando termina de cargar la letra
 * de la página: medido con la de reemplazo, el ancho quedaba corto.
 */
export function useZoomParaNombres(barras: Barra[], { conPunto = false }: { conPunto?: boolean } = {}): number {
  const deLaPersona = useCalendario(s => s.zoom)
  // Si la persona eligió su zoom, manda ese en los tres calendarios (H-177).
  const elegido = useCalendario(s => s.zoomElegido)
  // En el celular el día no se ensancha más que para ver cinco días (y tres
  // por una palabra larga): con un nombre largo se veían dos (H-051).
  const celular = useEsCelular()
  const [, setLetraLista] = useState(false)
  useEffect(() => {
    let vivo = true
    document.fonts?.ready.then(() => {
      if (!vivo) return
      medidas.clear()
      setLetraLista(true)
    })
    return () => { vivo = false }
  }, [])
  const escala = escalaDeLaLetra()
  const topes = celular ? topesDelCelular(deLaPersona) : null
  return zoomParaNombres(
    barras.map(b => ({
      ancho: anchoParaLeerla(b, conPunto) * escala,
      palabra: anchoDeSuPalabraMasLarga(b, conPunto) * escala,
      dias: b.hasta - b.desde + 1,
    })),
    deLaPersona,
    topes?.tope,
    elegido,
    topes?.techo,
  )
}

/** Ancho total de la rejilla: etiquetas + días (al zoom dado o al de donde se dibuja). */
export function useAnchoTotal(dias: number, zoom?: number): string {
  const donde = useZoom()
  return `calc(${ESTILO_ETIQUETA} + ${anchoDias(dias, zoom ?? donde)}px)`
}

/**
 * Estilo de la franja de días. El ancho va explícito además de las columnas:
 * sin él, el contenedor flex estiraba la franja y las líneas seguían de largo
 * más allá del último día cuando la rejilla no llegaba a llenar la pantalla.
 */
function useFranja(dias: number) {
  const zoom = useZoom()
  return {
    gridTemplateColumns: columnasDe(dias, zoom),
    width: anchoDias(dias, zoom),
  }
}

// ---------------------------------------------------------------------------
// Cabecera de días — se queda pegada arriba al scrollear
// ---------------------------------------------------------------------------

export function CabeceraDias({ mes, hoy, titulo }: { mes: Mes; hoy: number | null; titulo?: string }) {
  const zoom = useZoom()
  const franja = useFranja(mes.dias)
  const conDow = zoom >= MINIMO_CON_DOW
  const conNumero = zoom >= MINIMO_CON_NUMERO
  // Tocar un día marca su columna entera, como en un Excel (pedido del
  // 16/11/2026); tocarlo de nuevo, o Esc, la desmarca.
  const marcado = useCalendario(s => diaMarcadoEn(mes.clave, s.diaMarcado))
  const marcarDia = useCalendario(s => s.marcarDia)

  return (
    <>
    {/* Al bajar la página queda pegada al borde de arriba. El top negativo es
        el margen de la página (p-3 / sm:p-5 / lg:p-6 en el layout, p-6 en
        pantalla completa): con top-0 quedaba a ese margen del borde y por el
        hueco se veían pasar las filas (17/11/2026). */}
    <div className="sticky -top-3 z-30 flex border-b border-slate-300 bg-white dark:border-slate-600 dark:bg-slate-900 sm:-top-5 lg:-top-6">
      <div
        // En el celular la columna mide 84 px: el título más chico y sin
        // separar las letras, para que «Categoría» entre entero (H-051).
        className="sticky left-0 z-40 flex shrink-0 items-end border-r border-slate-300 bg-white px-2 pb-2 pt-2.5 text-[10px] font-semibold uppercase tracking-normal text-slate-500 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-400 md:px-4 md:text-[11px] md:tracking-wider"
        style={{ width: ESTILO_ETIQUETA }}
        data-etiqueta
      >
        {titulo}
      </div>
      <div className="grid shrink-0" style={franja}>
        {Array.from({ length: mes.dias }, (_, i) => i + 1).map(d => {
          const finde = esFinde(mes.clave, d)
          const esHoy = d === hoy
          const esMarcado = d === marcado
          const dia = `${esHoy ? 'Hoy, ' : ''}${mes.dow[String(d)]} ${d}`
          return (
            <button
              key={d}
              type="button"
              onClick={() => marcarDia(isoDe(mes.clave, d))}
              aria-pressed={esMarcado}
              // En el celular, al deslizar el mes se frena en el borde de un
              // día, pegado a la columna de las categorías (ver MarcoScroll).
              style={{ gridColumn: d, gridRow: 1, scrollMarginLeft: ESTILO_ETIQUETA }}
              title={esMarcado ? `${dia} · marcado. Tocá de nuevo para desmarcarlo` : `${dia} · tocá para marcar la columna`}
              data-hoy={esHoy || undefined}
              className={[
                'flex cursor-pointer snap-start flex-col items-center overflow-hidden border-r border-slate-200 px-0.5 pb-1.5 pt-2 transition-colors dark:border-slate-700',
                'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-500',
                // Un solo fondo por día: el marcado le gana a hoy y al fin de semana.
                esMarcado ? 'bg-amber-300 dark:bg-amber-400'
                  : esHoy ? 'bg-brand-50 hover:bg-amber-100 dark:bg-brand-500/10 dark:hover:bg-amber-400/25'
                    : finde ? 'bg-slate-100 hover:bg-amber-100 dark:bg-slate-800/50 dark:hover:bg-amber-400/25'
                      : 'hover:bg-amber-100 dark:hover:bg-amber-400/25',
              ].join(' ')}
            >
              {conDow && (
                <span className={[
                  'block text-[10px] font-semibold uppercase leading-none',
                  esMarcado ? 'font-bold text-slate-900'
                    : esHoy ? 'text-brand-600 dark:text-brand-300' : 'text-slate-500 dark:text-slate-400',
                ].join(' ')}>
                  {mes.dow[String(d)]}
                </span>
              )}
              {/* Hoy va en un círculo lleno: es lo primero que se busca */}
              <span
                className={[
                  conDow ? 'mt-1' : '',
                  'flex h-[22px] min-w-[22px] items-center justify-center rounded-full px-0.5 text-[13px] font-semibold leading-none tabular-nums',
                  esHoy ? 'bg-brand-600 text-white shadow-sm shadow-brand-600/40'
                    : esMarcado ? 'font-bold text-slate-900'
                      : finde ? 'text-slate-500 dark:text-slate-400'
                        : 'text-slate-700 dark:text-slate-300',
                ].join(' ')}
              >
                {conNumero || esHoy || esMarcado || d === 1 || d % 5 === 0 ? d : ''}
              </span>
            </button>
          )
        })}
      </div>
    </div>
    {/* Hermana de la cabecera y no hija: la cabecera es sticky, y adentro de
        ella la franja mediría solo el alto de la cabecera. */}
    <MarcaDeColumna mes={mes} dia={marcado} />
    </>
  )
}

/**
 * La columna del día marcado: una franja de punta a punta con sus dos líneas.
 * Va por encima de las celdas y por DEBAJO de las barras (z-5 contra z-10),
 * como el relleno de una columna elegida en Excel: encima les lavaba el color
 * y las líneas les cruzaban el nombre. Es una sola caja por sección: marcar
 * un día no vuelve a dibujar ninguna fila. Se apoya en el marco de la sección
 * (ver MarcoScroll).
 */
function MarcaDeColumna({ mes, dia }: { mes: Mes; dia: number | null }) {
  const zoom = useZoom()
  if (dia == null || dia > mes.dias) return null
  return (
    <div
      aria-hidden
      data-columna-marcada={dia}
      className="pointer-events-none absolute inset-y-0 z-[5] border-x-2 border-amber-500 bg-amber-300/40 dark:border-amber-400 dark:bg-amber-300/25"
      style={{ left: `calc(${ESTILO_ETIQUETA} + ${(dia - 1) * zoom}px)`, width: zoom }}
    />
  )
}

// ---------------------------------------------------------------------------
// Una fila: el fondo de días y encima las barras
// ---------------------------------------------------------------------------

type FilaProps = {
  mes: Mes
  fila: Barra[]
  hoy: number | null
  alto?: number
  editable: boolean
  onBarra?: (b: Barra) => void
  onDiaVacio?: (dia: number) => void
  /** Barras que no se editan acá (derivadas de otra sección). */
  esDerivada?: (b: Barra) => boolean
  /** Texto accesible de la acción, además de su nombre visible. */
  tituloDe?: (b: Barra) => string
  /** Un dato corto pegado a la derecha de la barra: "2/5" tareas hechas. */
  detalleDe?: (b: Barra) => string | null
  /** El semáforo de la acción (verde, amarillo o rojo), como un puntito antes del nombre. */
  semaforoDe?: (b: Barra) => Semaforo | null
  /** Hay otra fila de la misma categoría abajo: el borde va fino y suave; el
   *  que cierra la categoría va de 2 px, como el de su etiqueta, para que se
   *  vea dónde termina una y empieza la otra (pedido del 16/11/2026). */
  interna?: boolean
}

/** "Fiesta · del 25 de setiembre al 5 de octubre · sigue en octubre" */
function tituloPorDefecto(b: Barra, derivada: boolean): string {
  const partes = [b.nombre, rangoLargo(b.inicio, b.fin)]
  if (b.vieneDeAntes) partes.push(`viene de ${nombreMes(b.inicio.slice(0, 7))}`)
  if (b.sigueDespues) partes.push(`sigue en ${nombreMes(b.fin.slice(0, 7))}`)
  if (derivada) partes.push('se edita en su origen')
  return partes.join(' · ')
}

/**
 * El nombre de una acción que empezó antes de lo que se ve (el calendario
 * arranca mostrando hoy) se queda pegado al borde, al lado de las categorías,
 * en vez de cortarse: «fin de año - Bebidas» se leía sin su «Fiestas de».
 */
const NOMBRE_A_LA_VISTA: React.CSSProperties = { left: `calc(${ESTILO_ETIQUETA} + 6px)` }

// Las clases de cada celda de día se arman una vez por tipo de día, no una
// vez por celda: en un mes con todas las categorías son más de mil celdas.
const CELDA = 'relative border-r border-slate-200 dark:border-slate-700'
const CELDA_FINDE = 'bg-slate-100/70 dark:bg-slate-800/60'
// Hoy: un tinte y una línea de la marca que cruza todas las filas.
const CELDA_HOY = "bg-brand-50/70 dark:bg-brand-500/[.07] before:absolute before:inset-y-0 before:left-1/2 before:w-0.5 before:-translate-x-1/2 before:bg-brand-500/50 before:content-['']"
// Un día libre donde se puede cargar algo muestra un + al pasar.
const CELDA_LIBRE = "cursor-cell transition-colors hover:bg-brand-50 dark:hover:bg-brand-500/10 after:absolute after:inset-0 after:flex after:items-center after:justify-center after:text-base after:font-semibold after:text-brand-500 after:opacity-0 after:transition-opacity after:content-['+'] hover:after:opacity-100"

export function FilaRejilla({
  mes, fila, hoy, alto = ALTO_FILA, editable, onBarra, onDiaVacio, esDerivada, tituloDe, detalleDe, semaforoDe, interna = false,
}: FilaProps) {
  const franja = useFranja(mes.dias)
  const zoom = useZoom()
  const zoomElegido = useCalendario(s => s.zoomElegido)
  const ocupado = new Set<number>()
  fila.forEach(b => { for (let d = b.desde; d <= b.hasta; d++) ocupado.add(d) })

  return (
    <div
      // `grow`: si la etiqueta de la categoría es más alta que sus renglones
      // (un nombre en dos líneas), el renglón llega hasta abajo. Sin esto
      // quedaba una franja blanca entre la fila y la línea de la categoría.
      className={`grid shrink-0 grow ${interna ? 'border-b border-slate-200 dark:border-slate-700/80' : 'border-b-2 border-slate-300 dark:border-slate-600'}`}
      style={{ ...franja, minHeight: `${alto / 16}rem` }}
    >
      {Array.from({ length: mes.dias }, (_, i) => i + 1).map(d => {
        const libre = !ocupado.has(d)
        const seCarga = libre && editable && !!onDiaVacio
        return (
          <div
            key={d}
            style={{ gridColumn: d, gridRow: 1 }}
            onClick={seCarga ? () => onDiaVacio!(d) : undefined}
            className={[
              CELDA,
              esFinde(mes.clave, d) ? CELDA_FINDE : '',
              d === hoy ? CELDA_HOY : '',
              seCarga ? CELDA_LIBRE : '',
            ].join(' ')}
          />
        )
      })}

      {fila.map(b => {
        const derivada = esDerivada?.(b) ?? false
        // Una barra derivada no se edita acá, pero sigue siendo clicable: lleva
        // a donde sí se edita (el calendario de retail o la ficha de la acción).
        const clicable = !!onBarra && (editable || derivada)
        const semaforo = semaforoDe?.(b) ?? null
        // El contador es secundario: va solo si después del nombre entero
        // queda lugar para él.
        const sobra = (b.hasta - b.desde + 1) * zoom - anchoParaLeerla(b, !!semaforo)
        const detalle = sobra >= ANCHO_DEL_CONTADOR ? detalleDe?.(b) : null
        const titulo = tituloDe ? tituloDe(b) : tituloPorDefecto(b, derivada)
        const ocupaHoy = abarcaDia(b.desde, b.hasta, hoy)
        // Toda la acción lleva su color para distinguirla a lo largo de los días
        // que ocupa. La rayita conserva el borde punteado de las derivadas.
        const rayita: React.CSSProperties = {
          borderLeftColor: b.color ?? '#cbd5e1',
          borderLeftStyle: derivada ? 'dashed' : 'solid',
        }
        return (
          <div
            key={b.id}
            style={{ gridColumn: `${b.desde} / ${b.hasta + 1}`, gridRow: 1 }}
            className={[
              'relative my-[3px] min-w-0',
              'z-10',
              b.vieneDeAntes ? 'ml-0' : 'ml-[2px]',
              b.sigueDespues ? 'mr-0' : 'mr-[2px]',
            ].join(' ')}
          >
          <button
            type="button"
            aria-label={semaforo ? `${titulo}. ${semaforo.texto}` : titulo}
            // Con el zoom de la persona el nombre puede ir cortado: entero al
            // pasar el mouse (y en el aria-label, para un lector de pantalla).
            title={zoomElegido ? b.nombre : undefined}
            onClick={clicable ? () => onBarra!(b) : undefined}
            disabled={!clicable}
            style={{
              ...rayita,
              ...(ocupaHoy ? { backgroundColor: b.color ?? '#cbd5e1', color: textoSobre(b.color ?? null) } : {}),
            }}
            className={[
              // overflow-clip y no hidden: con hidden la barra es un
              // contenedor de scroll y el nombre no se puede quedar pegado
              // al borde del calendario (ver NOMBRE_A_LA_VISTA).
              'relative flex min-h-8 w-full items-center gap-1 overflow-clip rounded-lg border-l-4 px-2 py-1 text-left text-[13px] font-semibold leading-tight',
              'bg-white text-slate-900 dark:bg-slate-900 dark:text-slate-100',
              'ring-1 ring-inset ring-black/10',
              'transition duration-150 ease-suave',
              // Una barra que viene del mes anterior o sigue en el próximo
              // llega al borde sin redondear y con una flecha: se ve que no
              // termina acá.
              b.vieneDeAntes ? 'rounded-l-none pl-0.5' : '',
              b.sigueDespues ? 'rounded-r-none pr-0.5' : '',
              clicable
                ? 'cursor-pointer hover:z-20 hover:-translate-y-px hover:shadow-md hover:ring-slate-400 dark:hover:ring-slate-500 active:translate-y-0 active:shadow-sm focus-visible:z-20 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500 focus-visible:ring-offset-1 dark:focus-visible:ring-offset-slate-900'
                : 'cursor-default',
            ].join(' ')}
          >
            {b.vieneDeAntes && <ChevronLeft className="h-3 w-3 shrink-0 opacity-60" aria-hidden />}
            {/* En el celular el nombre no pasa del ancho que se ve: si no, el
                de una acción larga que termina en los días a la vista se
                cortaba por el principio («egalos: La juguetería…»); así baja
                de renglón (H-051). */}
            <span className="sticky flex min-w-0 items-center gap-1 max-md:max-w-[calc(100vw-var(--ancho-etiqueta)-3rem)]" style={NOMBRE_A_LA_VISTA}>
              {semaforo && (
                <span
                  className={`h-2.5 w-2.5 shrink-0 rounded-full ring-2 ring-white/80 ${CLASE_SEMAFORO[semaforo.color]}`}
                  role="img"
                  aria-label={semaforo.texto}
                />
              )}
              {/* En automático, entero y sin puntos suspensivos: el día ya se
                  ensanchó para que entre (useZoomParaNombres); si ni así,
                  sigue abajo, palabra por palabra. Con el zoom que eligió la
                  persona, en un renglón y cortado con «…» (H-177). */}
              <span className={zoomElegido ? 'min-w-0 truncate' : 'min-w-0 break-words max-md:[hyphens:auto]'}>{b.nombre}</span>
            </span>
            <span className="flex-1" aria-hidden />
            {detalle && (
              <span className="shrink-0 rounded-md bg-slate-100 px-1.5 text-[10px] font-bold leading-[18px] tabular-nums text-slate-700 dark:bg-slate-800 dark:text-slate-200">{detalle}</span>
            )}
            {b.sigueDespues && <ChevronRight className="h-3 w-3 shrink-0 opacity-60" aria-hidden />}
          </button>
          </div>
        )
      })}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Etiqueta de banda — se queda pegada a la izquierda al scrollear
// ---------------------------------------------------------------------------

export function EtiquetaBanda({
  children, filas = 1, tono = 'normal', extra, onAgregar, tituloAgregar, titulo, clave,
}: {
  children: React.ReactNode
  filas?: number
  tono?: 'normal' | 'rm' | 'grupo' | 'destacada'
  /** Una línea chica debajo del nombre ("2 envíos"). Con `leading-none`, para
   *  que la etiqueta de un renglón no pase de ALTO_FILA. */
  extra?: React.ReactNode
  /** `seccion:categoría`. Con esto, tocar la etiqueta marca su fila entera,
   *  como el número de fila de un Excel (va con <Renglones clave=...>). */
  clave?: string
  /** Botón + para crear algo en esta banda aunque todos sus renglones estén
   *  ocupados ese día: va al primer renglón libre, o a uno nuevo. */
  onAgregar?: () => void
  tituloAgregar?: string
  /** El nombre entero, para el tooltip, cuando `children` no es un texto. */
  titulo?: string
}) {
  const marcada = useCalendario(s => clave != null && s.filaMarcada === clave)
  const marcarFila = useCalendario(s => s.marcarFila)
  // El fondo es opaco también en oscuro: la etiqueta queda pegada a la
  // izquierda y las barras pasan por debajo al correr el mes.
  const fondo =
    marcada ? 'bg-amber-200 text-slate-900 shadow-[inset_4px_0_0_0_#f59e0b,inset_0_2px_0_0_#f59e0b] dark:bg-[#4a4128] dark:text-amber-50'
      : tono === 'rm' ? 'bg-violet-50 text-violet-900 dark:bg-[#1e1638] dark:text-violet-200'
        : tono === 'grupo' ? 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
          : tono === 'destacada' ? 'bg-white text-slate-900 dark:bg-slate-900 dark:text-white'
            : 'bg-white text-slate-700 dark:bg-slate-900 dark:text-slate-300'
  const nombre = titulo ?? (typeof children === 'string' ? children : undefined)
  // El nombre y su línea chica van juntos, al lado del +: así la etiqueta de
  // un renglón mide lo mismo que el renglón (antes la línea chica iba abajo
  // de todo y la etiqueta quedaba más alta que la fila).
  // En el celular la columna es angosta (84 px, H-051): el nombre en hasta
  // tres renglones, partido en sílabas y no cortado a lo bruto. Tocar la
  // categoría marca la fila y muestra el nombre entero.
  const cuerpo = (
    <>
      <span
        className={`break-words text-[11px] leading-[1.25] [hyphens:auto] md:line-clamp-2 md:text-[12.5px] md:leading-tight ${marcada ? 'max-md:line-clamp-none' : 'max-md:line-clamp-3'} ${tono === 'destacada' ? 'font-bold' : 'font-semibold'}`}
      >
        {children}
      </span>
      {extra}
    </>
  )
  const CAJA = 'flex min-w-0 flex-1 flex-col justify-center gap-0.5 py-1 pl-2 text-left md:py-0.5 md:pl-4'
  return (
    <div
      className={[
        'group/etiqueta sticky left-0 z-20 flex shrink-0 items-stretch gap-0.5 border-b-2 border-r border-slate-300 pr-1 dark:border-slate-600 sm:gap-1 sm:pr-1.5',
        marcada ? 'border-b-amber-500 dark:border-b-amber-400' : '',
        fondo,
      ].join(' ')}
      style={{ width: ESTILO_ETIQUETA, minHeight: `${(filas * ALTO_FILA) / 16}rem` }}
      data-fila-marcada={marcada || undefined}
    >
      {clave ? (
        <button
          type="button"
          onClick={() => marcarFila(clave)}
          aria-pressed={marcada}
          title={[nombre, marcada ? 'fila marcada. Tocá de nuevo para desmarcarla' : 'tocá para marcar la fila'].filter(Boolean).join(' · ')}
          className={`${CAJA} cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-brand-500`}
        >
          {cuerpo}
        </button>
      ) : (
        <div className={CAJA} title={nombre}>{cuerpo}</div>
      )}
      {onAgregar && (
        <button
          type="button"
          onClick={onAgregar}
          title={tituloAgregar}
          aria-label={tituloAgregar}
          // En el celular no va: no entra en la columna angosta, y tocar un
          // día libre de la fila ya crea ahí (y está «Nueva» arriba).
          className={[
            'hidden h-8 w-8 shrink-0 items-center justify-center self-center rounded-lg transition active:scale-90 md:flex',
            marcada
              ? 'text-slate-700 hover:bg-amber-300 hover:text-slate-900 dark:text-amber-100 dark:hover:bg-amber-400/30'
              : 'text-slate-500 hover:bg-brand-50 hover:text-brand-700 group-hover/etiqueta:text-slate-600 dark:text-slate-400 dark:hover:bg-brand-500/15 dark:hover:text-brand-200 dark:group-hover/etiqueta:text-slate-300',
          ].join(' ')}
        >
          <Plus className="h-4 w-4" />
        </button>
      )}
    </div>
  )
}

/**
 * Los renglones de una categoría, a la derecha de su etiqueta. Llenan el alto
 * de la etiqueta (ver `grow` en FilaRejilla) y, si la fila está marcada, llevan
 * la franja con sus dos líneas, igual que la columna de un día (por debajo
 * de las barras, que siguen con su color).
 */
export function Renglones({ clave, children }: { clave?: string; children: React.ReactNode }) {
  const marcada = useCalendario(s => clave != null && s.filaMarcada === clave)
  return (
    <div className="relative flex flex-1 flex-col">
      {children}
      {marcada && (
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 z-[5] border-y-2 border-amber-500 bg-amber-300/40 dark:border-amber-400 dark:bg-amber-300/25"
        />
      )}
    </div>
  )
}

/** La franja de días sola, para el pie contador del header. */
export function useFranjaDias(dias: number) {
  return useFranja(dias)
}
