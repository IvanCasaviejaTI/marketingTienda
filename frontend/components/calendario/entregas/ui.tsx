'use client'

/**
 * Las piezas comunes de las tarjetas: el botón, la etiqueta de estado, el
 * aviso, la sección y el renglón de un control (26/11/2026). Una sola forma
 * para lo mismo en la ficha, al mandar a aprobar y al revisar.
 *
 * Por qué. Ivan, 25-26/11/2026: la ficha y la corrección estaban «feas y
 * entreveradas, con estilos distintos, muy inteligencia artificial, con
 * emojis de advertencia»; «un solo estilo, uniforme, prolijo». Y mirando una
 * tarjeta de verdad: «una visión minimalista que no parezca IA, que no tenga
 * todos los rebordes redondeados (…) una imagen un poco más dura: al ser todo
 * tan blando la gente se puede llegar a confundir. Hay que lograr un
 * equilibrio». Hasta ese día cada pantalla armaba sus botones, chips y cajas
 * (tres paletas para el mismo veredicto, seis cajas de aviso distintas).
 *
 * El criterio, para quien sume algo acá:
 *  - Esquinas casi rectas: 4 px botones, campos y cajas; 1-2 px lo chico.
 *    Nada de pastillas. Lo único redondo son las marcas (el pin numerado
 *    sobre la imagen y su número en las listas): ese es el equilibrio.
 *  - Bordes de 1 px nítidos y sin sombras: lo apoyado lleva borde.
 *  - Sin cajas de color para cada cosa: se separa con aire y una línea. Un
 *    aviso es una raya a la izquierda con su título y su texto, sin íconos de
 *    alarma.
 *  - La jerarquía la da la letra (tamaño y peso), no el color.
 *  - El color se gana: azul = tocá acá; rojo = las marcas y lo que hay que
 *    cambiar («Pedir cambios», «Volvió con cambios», lo que falta); ámbar =
 *    mirá esto; verde = bien. Lo demás, gris.
 *  - Los botones, de un solo alto: 44 px en la notebook y 48 en el celular.
 *    Los links de un renglón, 32 en la notebook y 44 en el celular.
 *  - Lo de la IA no lleva destellos ni latidos: es una sugerencia, y lo dice
 *    una sola vez el pie de la lista (`Descargo`).
 *
 * Los colores son los tokens de Tailwind de la plataforma (`brand` es el azul
 * de la marca): si cambia el token, cambia acá también.
 */

import { forwardRef, useId, type ButtonHTMLAttributes, type HTMLAttributes, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Check, Loader2 } from 'lucide-react'
import { PALABRA_DEL_ESTADO, type EstadoDeControl } from '@/lib/calendario/control-previo'
import { inicialesDe, type MarcaPedida } from '@/lib/calendario/actividad'

// ---------------------------------------------------------------------------
// La paleta, en un solo lugar
// ---------------------------------------------------------------------------

/** El texto principal (17,9:1 en claro) y el secundario (7,6:1; 7:1 en oscuro). */
export const TEXTO = 'text-slate-900 dark:text-slate-100'
export const TEXTO_SUAVE = 'text-slate-600 dark:text-slate-400'
/** Las líneas que separan y los bordes de las cajas. */
export const LINEA = 'border-slate-300 dark:border-slate-700'
/** Una caja apoyada: borde de 1 px, esquinas de 4 px, sin sombra ni fondo. */
export const CAJA = `rounded border ${LINEA}`
/** Texto, fecha o nota de estas pantallas: el campo de siempre, con las esquinas de acá. */
export const CAMPO = 'campo rounded'

/**
 * Las tres zonas de la tarjeta y de la revisión, como en Trello (Ivan,
 * 26/11/2026: «no diferencia la sección de comentarios de la sección del
 * pedido, está entreverada»; en la revisión, «no está diferenciada la parte
 * de la inteligencia artificial del costado con la parte de la izquierda»).
 * Cada zona se reconoce por su fondo, su borde y su título:
 *
 *  - lo principal, sobre la superficie de siempre (blanco; en oscuro, slate-900);
 *  - `PANEL`: el costado gris (los comentarios de la tarjeta, «Para revisar»
 *    en la revisión), más hundido que la superficie en los dos modos;
 *  - `RECUADRO`: cada cosa apoyada en el panel (un comentario), de nuevo en
 *    la superficie, con su borde;
 *  - `VISOR`: donde se mira la pieza al revisar, un gris oscuro neutro (sin
 *    el azul de los slate, para no teñir la pieza) igual en claro y en
 *    oscuro. Lleva la clase `dark`: lo de adentro (textos, botones, la tira
 *    de miniaturas) toma sus colores de modo oscuro aunque la pantalla esté
 *    en claro, y los controles del navegador también (`color-scheme`).
 */
export const PANEL = 'bg-slate-100 dark:bg-slate-950'
export const RECUADRO = 'rounded border border-slate-300 bg-white dark:border-slate-700 dark:bg-slate-900'
export const VISOR = 'dark bg-neutral-800 [color-scheme:dark]'

// ---------------------------------------------------------------------------
// Boton
// ---------------------------------------------------------------------------

/**
 * - `primario`: lo que sigue (uno por pantalla): azul liso.
 * - `secundario`: blanco con borde (Cancelar, Sumar archivos…).
 * - `peligro`: solo «Pedir cambios» (y reabrir una aprobada, que es pedir
 *   otro cambio): rojo, como las marcas.
 * - `link`: una acción chica dentro de un renglón («Hacer marca», «Bajar el
 *   ZIP»), en azul.
 * - `sutil`: lo mismo que `link`, en gris: la salida de al lado, que no tiene
 *   que llamar la atención («Descartar», la vista previa).
 */
export type VarianteDeBoton = 'primario' | 'secundario' | 'peligro' | 'link' | 'sutil'

const BASE_BOTON = 'inline-flex items-center justify-center gap-2 rounded text-sm font-semibold leading-tight '
  + 'transition-colors disabled:cursor-not-allowed'

// El alto, según lo que es. Un botón: 48 px en el teléfono y 44 en la
// notebook. Un link dentro de un renglón («Marcar», «Descartar», «Bajar»):
// 44 para el dedo en el teléfono y 32 en la notebook, donde se apunta con el
// mouse (26/11/2026: con 44, cada renglón de «Para revisar» quedaba alto).
const ALTO_BOTON = 'min-h-[48px] sm:min-h-[44px]'
const ALTO_LINK = 'min-h-[44px] sm:min-h-[32px]'

const VARIANTES: Record<VarianteDeBoton, string> = {
  primario: `${ALTO_BOTON} bg-brand-600 px-4 text-white hover:bg-brand-700 active:bg-brand-800 `
    + 'disabled:bg-slate-200 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-500',
  secundario: `${ALTO_BOTON} border border-slate-400 bg-white px-4 text-slate-900 hover:bg-slate-100 active:bg-slate-200 `
    + 'disabled:border-slate-300 disabled:bg-white disabled:text-slate-400 '
    + 'dark:border-slate-500 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800 dark:active:bg-slate-700 '
    + 'dark:disabled:border-slate-700 dark:disabled:bg-slate-900 dark:disabled:text-slate-500',
  peligro: `${ALTO_BOTON} bg-red-600 px-4 text-white hover:bg-red-700 active:bg-red-800 `
    + 'disabled:bg-slate-200 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-500',
  link: `${ALTO_LINK} px-2 text-brand-700 underline-offset-2 hover:underline disabled:text-slate-400 disabled:no-underline `
    + 'dark:text-brand-300 dark:disabled:text-slate-500',
  sutil: `${ALTO_LINK} px-2 text-slate-700 underline-offset-2 hover:underline disabled:text-slate-400 disabled:no-underline `
    + 'dark:text-slate-300 dark:disabled:text-slate-500',
}

/** Las clases de un botón, para lo que no es un <button> (un link que se ve como botón). */
export function claseDeBoton(variante: VarianteDeBoton = 'secundario', extra = ''): string {
  return `${BASE_BOTON} ${VARIANTES[variante]} ${extra}`.trim()
}

type PropsDeBoton = ButtonHTMLAttributes<HTMLButtonElement> & {
  variante?: VarianteDeBoton
  /** Mientras se guarda: el circulito en lugar del ícono, y no se puede volver a tocar. */
  cargando?: boolean
  /** Un ícono de línea, solo si suma (bajar, abrir afuera); de 16 px. */
  icono?: ReactNode
}

export const Boton = forwardRef<HTMLButtonElement, PropsDeBoton>(function Boton(
  { variante = 'secundario', cargando = false, icono, className = '', disabled, children, type = 'button', ...resto },
  ref,
) {
  return (
    <button
      ref={ref}
      type={type}
      disabled={disabled || cargando}
      aria-busy={cargando || undefined}
      className={claseDeBoton(variante, className)}
      {...resto}
    >
      {cargando ? <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden /> : icono}
      {children}
    </button>
  )
})

// ---------------------------------------------------------------------------
// Indicador y Etiqueta
// ---------------------------------------------------------------------------

export type TonoDeIndicador = 'rojo' | 'ambar' | 'verde' | 'azul' | 'gris'

// El texto, en el tono más oscuro que pasa 4,5:1 (rojo 6,5:1, ámbar y verde
// 5:1 en claro; 6,5:1 a 10,7:1 en oscuro). El cuadradito toma el mismo color.
const TONOS: Record<TonoDeIndicador, string> = {
  rojo: 'text-red-700 dark:text-red-400',
  ambar: 'text-amber-700 dark:text-amber-400',
  verde: 'text-green-700 dark:text-green-400',
  azul: 'text-brand-700 dark:text-brand-300',
  gris: 'text-slate-700 dark:text-slate-300',
}

/**
 * Un estado en una palabra con un cuadradito de su color: «Volvió con
 * cambios», «Cancelada», la columna. Nunca solo el color: la palabra va
 * siempre. Sin pastilla ni fondo (eran la «cara de IA»).
 *
 * `hueco`: el cuadradito vacío (lo que todavía no se sabe). `claseMarca`: el
 * color del cuadradito si no es el del texto (el punto de una columna).
 */
export function Indicador({ tono = 'gris', hueco = false, claseMarca, className = '', children }: {
  tono?: TonoDeIndicador
  hueco?: boolean
  claseMarca?: string
  className?: string
  children: ReactNode
}) {
  // Alineado por la base: el cuadradito se apoya en la línea del texto, como
  // un «■», y dentro de una frase la palabra queda en el mismo renglón.
  return (
    <span className={`inline-flex items-baseline gap-1.5 whitespace-nowrap text-xs font-semibold ${TONOS[tono]} ${className}`}>
      <span
        aria-hidden
        className={`h-2 w-2 shrink-0 rounded-[1px] ${claseMarca ?? (hueco ? 'border-2 border-current' : 'bg-current')}`}
      />
      {children}
    </span>
  )
}

const TONO_DEL_ESTADO: Record<EstadoDeControl, TonoDeIndicador> = {
  falta: 'rojo',
  revisar: 'ambar',
  bien: 'verde',
}

/**
 * El estado de algo controlado, en tres palabras y una sola paleta: «Falta»
 * (rojo: lo pedido no está; termina en «Pedir cambios»), «Revisar» (ámbar,
 * cuadradito hueco: no se sabe, mirala vos) y «Bien» (verde). La usan el
 * aviso de la agencia antes de mandar, el Revisor y lo que encontró la IA
 * (lib/calendario/control-previo.ts, ESTADO_DEL_VEREDICTO).
 */
export function Etiqueta({ estado, className = '' }: { estado: EstadoDeControl; className?: string }) {
  const { t } = useTranslation()
  return (
    <Indicador tono={TONO_DEL_ESTADO[estado]} hueco={estado === 'revisar'} className={className}>
      {t(`calendario.control.${estado}`, { defaultValue: PALABRA_DEL_ESTADO[estado] })}
    </Indicador>
  )
}

// ---------------------------------------------------------------------------
// Aviso
// ---------------------------------------------------------------------------

/**
 * - `neutro`: un dato (reemplaza a la que espera, la nota interna).
 * - `atencion`: algo para mirar (faltan piezas de este envío).
 * - `peligro`: lo que hay que cambiar (lo que pidieron cambiar, la reapertura).
 */
export type TonoDeAviso = 'neutro' | 'atencion' | 'peligro'

const RAYAS: Record<TonoDeAviso, string> = {
  neutro: 'border-slate-400 dark:border-slate-500',
  atencion: 'border-amber-500 dark:border-amber-400',
  peligro: 'border-red-600 dark:border-red-400',
}

/**
 * Un aviso: una raya a la izquierda, del color de lo que es, con un título y
 * un texto. Sin fondo, sin borde alrededor y sin íconos de alarma (los
 * triángulos rojos eran los «emojis de advertencia» que veía Ivan).
 */
export function Aviso({ tono = 'neutro', titulo, className = '', children, ...resto }: Omit<HTMLAttributes<HTMLDivElement>, 'title'> & {
  tono?: TonoDeAviso
  titulo?: ReactNode
  children?: ReactNode
}) {
  return (
    <div className={`border-l-[3px] py-0.5 pl-3 ${RAYAS[tono]} ${className}`} {...resto}>
      {titulo != null && <p className={`text-sm font-semibold leading-snug ${TEXTO}`}>{titulo}</p>}
      {children != null && children !== false && (
        <div className={`break-words text-sm leading-snug text-slate-700 dark:text-slate-300 ${titulo != null ? 'mt-1' : ''}`}>
          {children}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Seccion
// ---------------------------------------------------------------------------

/**
 * Una parte de la pantalla: su título (con la cantidad en gris, sin
 * pastilla) y lo suyo abajo. `nivel` 3 (16 px) para las partes de la ficha;
 * 4 (14 px) para lo de adentro de un panel. `bajada`: una línea en gris abajo
 * del título, si hace falta. `linea`: una raya arriba, para separar de lo
 * anterior sin poner una caja. `accion`: algo a la derecha del título.
 * `id`: el del título (si no, uno propio).
 *
 * `icono` (26/11/2026, como las partes de una tarjeta de Trello: «Description»
 * con su ícono): un ícono de línea de 18 px (en un lugar de 20) adelante del título, y lo de
 * adentro corrido para que empiece donde empieza el título (en el teléfono
 * no se corre: el ancho es para la pieza).
 */
export function Seccion({ titulo, cuenta, bajada, nivel = 3, linea = false, accion, icono, id, className = '', children, ...resto }:
  Omit<HTMLAttributes<HTMLElement>, 'title'> & {
    titulo: ReactNode
    /** La cantidad («3») o el lugar que queda («1 de 4»), en gris. */
    cuenta?: ReactNode
    bajada?: ReactNode
    nivel?: 3 | 4
    linea?: boolean
    accion?: ReactNode
    /** Un ícono de lucide, sin tamaño (lo pone la sección). */
    icono?: ReactNode
    children?: ReactNode
  }) {
  const propio = useId()
  const idTitulo = id ?? `seccion${propio}`
  const Titulo = nivel === 4 ? 'h4' : 'h3'
  const corrido = icono != null ? 'sm:pl-8' : ''
  return (
    <section aria-labelledby={idTitulo} className={`${linea ? `border-t pt-5 ${LINEA}` : ''} ${className}`} {...resto}>
      <div className="flex min-h-[32px] items-center gap-3">
        {icono != null && (
          <span aria-hidden className="flex h-5 w-5 shrink-0 items-center justify-center text-slate-700 dark:text-slate-300 [&>svg]:h-[18px] [&>svg]:w-[18px]">
            {icono}
          </span>
        )}
        <Titulo id={idTitulo} className={`${nivel === 4 ? 'text-sm' : 'text-base'} min-w-0 flex-1 font-semibold leading-snug ${TEXTO}`}>
          {titulo}
          {cuenta != null && (
            <>{' '}<span className="ml-1 font-normal tabular-nums text-slate-500 dark:text-slate-400">{cuenta}</span></>
          )}
        </Titulo>
        {accion}
      </div>
      {bajada != null && (
        <p className={`mt-0.5 ${corrido} ${nivel === 4 ? 'text-xs' : 'text-sm'} leading-snug ${TEXTO_SUAVE}`}>{bajada}</p>
      )}
      {children != null && children !== false && <div className={`mt-2 ${corrido}`}>{children}</div>}
    </section>
  )
}

/** Fondo neutral para los encabezados de bloque que no necesitan tono propio. */
export const CABECERA = 'bg-slate-100 dark:bg-slate-800/60'

const CABECERA_POR_TONO = {
  pedido: 'border-blue-200 bg-blue-50 dark:border-blue-900/70 dark:bg-blue-950/30',
  archivos: 'border-teal-200 bg-teal-50 dark:border-teal-900/70 dark:bg-teal-950/30',
  historial: 'border-violet-200 bg-violet-50 dark:border-violet-900/70 dark:bg-violet-950/30',
} as const

/**
 * Una parte de la ficha encerrada en su recuadro, con una cabecera gris
 * (02/12/2026). Ivan, mirando la ficha: «acá aún no hay divisiones, está todo
 * como en el mismo bloque (…) ya separaste los comentarios, pero el resto no
 * tiene contraste». Hasta ese día «Lo que se pidió», «Archivos», «Lo que
 * sigue» y «Lo que mandaron» eran cuatro títulos (`Seccion`) sobre el mismo
 * blanco, separados solo por aire. Es el patrón de los comentarios (cada
 * cosa en su recuadro con borde): el contraste lo da la superficie y la
 * línea, no el color.
 *
 * - Cabecera: 44 px de mínimo, su ícono de línea de 18 px, el título de 16 px,
 *   la cantidad en gris y, a la derecha, `accion` («Editar», «Adjuntar»).
 * - Cuerpo: con relleno, o `sinRelleno` para listas que van de borde a borde.
 * - `tono`: una franja suave distinta para separar el pedido, los archivos y
 *   el historial sin llenar el contenido de colores.
 *
 * Nunca un Bloque adentro de otro. `Seccion` sigue para lo demás (la usa el
 * formulario de entrega).
 */
export function Bloque({ titulo, cuenta, accion, icono, id, tono, sinRelleno = false, destacado = false, className = '', children, ...resto }:
  Omit<HTMLAttributes<HTMLElement>, 'title'> & {
    titulo: ReactNode
    cuenta?: ReactNode
    accion?: ReactNode
    /** Un ícono de lucide, sin tamaño (lo pone el bloque). */
    icono?: ReactNode
    tono?: keyof typeof CABECERA_POR_TONO
    sinRelleno?: boolean
    destacado?: boolean
    children?: ReactNode
  }) {
  const propio = useId()
  const idTitulo = id ?? `bloque${propio}`
  const raya = destacado ? 'border-l-[3px] border-l-brand-600 dark:border-l-brand-400' : ''
  return (
    <section aria-labelledby={idTitulo} className={`${RECUADRO} ${raya} ${className}`} {...resto}>
      {/* rounded-t: sin overflow-hidden, el gris taparía las esquinas. */}
      <div className={`flex min-h-[44px] items-center gap-3 rounded-t-[3px] border-b px-4 py-1.5 ${tono ? CABECERA_POR_TONO[tono] : `${LINEA} ${CABECERA}`}`}>
        {icono != null && (
          <span aria-hidden className="flex h-5 w-5 shrink-0 items-center justify-center text-slate-700 dark:text-slate-300 [&>svg]:h-[18px] [&>svg]:w-[18px]">
            {icono}
          </span>
        )}
        <h3 id={idTitulo} className={`min-w-0 flex-1 text-base font-semibold leading-snug ${TEXTO}`}>
          {titulo}
          {cuenta != null && (
            <>{' '}<span className="ml-1 font-normal tabular-nums text-slate-600 dark:text-slate-400">{cuenta}</span></>
          )}
        </h3>
        {accion}
      </div>
      {children != null && children !== false && <div className={sinRelleno ? '' : 'px-4 py-4'}>{children}</div>}
    </section>
  )
}

/**
 * El círculo con las iniciales de quien habla (como en Trello), en un gris
 * parejo para todos: identifica sin sumar colores. `nombre` «Pedro Publicis»
 * → «PP»; una sola palabra → su inicial.
 */
export function Iniciales({ nombre, className = '' }: { nombre: string | null; className?: string }) {
  return (
    <span
      aria-hidden
      className={`flex h-8 w-8 shrink-0 select-none items-center justify-center rounded-full bg-slate-600 text-xs font-semibold text-white dark:bg-slate-500 ${className}`}
    >
      {inicialesDe(nombre)}
    </span>
  )
}


// ---------------------------------------------------------------------------
// RenglonDeControl
// ---------------------------------------------------------------------------

/** Los renglones van en esta lista: separados por una línea, sin cajas. */
export function ListaDeControl({ className = '', children, ...resto }: HTMLAttributes<HTMLUListElement>) {
  return (
    <ul className={`divide-y divide-slate-300 dark:divide-slate-700 ${className}`} {...resto}>
      {children}
    </ul>
  )
}

/**
 * Un renglón de un control: lo pedido (o lo encontrado) con su Etiqueta
 * adelante, una nota abajo en gris (lo que vio la IA, dónde está) y, si hay,
 * las acciones (links: «Hacer marca», «Descartar»). Es el mismo renglón en el
 * aviso de la agencia antes de mandar y en el Revisor.
 *
 * - `antes`: lo que va a la izquierda (el número de la marca, la miniatura).
 * - `prefijo`: qué es, en negrita, antes del texto («Ortografía»).
 * - `onTocar`: el renglón se elige (muestra dónde está en la imagen);
 *   `elegido`, el que está a la vista: fondo gris y la raya azul.
 *   `elegible`: deja el lugar de la raya aunque se elija desde adentro (un
 *   renglón con varios lugares); con `onTocar` va solo.
 * - `apagado`: ya resuelto (descartado): tachado y más claro.
 */
export function RenglonDeControl({
  etiqueta, antes, prefijo, texto, nota, acciones, onTocar, elegido = false, elegible = onTocar != null, apagado = false,
  className = '',
}: {
  etiqueta?: EstadoDeControl | null
  antes?: ReactNode
  prefijo?: ReactNode
  texto: ReactNode
  nota?: ReactNode
  acciones?: ReactNode
  onTocar?: () => void
  elegido?: boolean
  elegible?: boolean
  apagado?: boolean
  className?: string
}) {
  const cuerpo = (
    <>
      <span className={`block break-words text-sm leading-snug ${TEXTO}`}>
        {etiqueta && <Etiqueta estado={etiqueta} className="mr-2" />}
        <span className={apagado ? 'line-through decoration-slate-400' : ''}>
          {prefijo != null && <span className="font-semibold">{prefijo} · </span>}
          {texto}
        </span>
      </span>
      {nota != null && <span className={`mt-0.5 block break-words text-sm leading-snug ${TEXTO_SUAVE}`}>{nota}</span>}
    </>
  )
  // Elegible: una sangría fija, así la raya del elegido no corre el texto.
  // El elegido, en el azul suave de «estás acá» con su raya: se ve igual
  // sobre el blanco (antes de mandar) y sobre el gris del panel (al revisar).
  const sangria = elegible ? 'pl-3' : ''
  const marca = elegido
    ? 'bg-brand-50 shadow-[inset_3px_0_0_0_theme(colors.brand.600)] dark:bg-brand-500/15 dark:shadow-[inset_3px_0_0_0_theme(colors.brand.400)]'
    : ''
  return (
    <li className={`flex items-start gap-3 py-2.5 pr-1 ${sangria} ${marca} ${apagado ? 'opacity-70' : ''} ${className}`}>
      {antes != null && <div className="shrink-0">{antes}</div>}
      <div className="min-w-0 flex-1">
        {onTocar ? (
          <button type="button" onClick={onTocar} aria-pressed={elegido} className="block w-full rounded-sm text-left">
            {cuerpo}
          </button>
        ) : cuerpo}
        {acciones != null && <div className="-ml-2 mt-1 flex flex-wrap items-center gap-x-1">{acciones}</div>}
      </div>
    </li>
  )
}

// ---------------------------------------------------------------------------
// Las marcas y el pie de lo automático
// ---------------------------------------------------------------------------

/** El número de una marca, como el pin sobre la imagen: rojo y redondo (son
 *  lo único redondo). La que la agencia tildó como corregida (rondas de
 *  antes del 19/11/2026) lleva el tilde. */
export function NumeroDeMarca({ numero, corregida = false, className = '' }: {
  numero: number
  corregida?: boolean
  className?: string
}) {
  return (
    <span className={`inline-flex h-6 min-w-[1.5rem] shrink-0 items-center justify-center rounded-full bg-red-600 px-1 text-xs font-semibold tabular-nums text-white ${className}`}>
      {corregida ? <Check className="h-3.5 w-3.5" strokeWidth={3} aria-label={`Marca ${numero}, corregida`} /> : numero}
    </span>
  )
}

/** «Lo que te pidieron cambiar» (H-037): lo escrito entre comillas y cada
 *  marca con su número rojo, como en la imagen (y en cuál, si el envío trajo
 *  varias). Va en la ficha, arriba de todo (H-123, 07/12/2026), y al volver a
 *  mandar. Lo arma `loQueTePidieronCambiar` (lib/calendario/actividad.ts). */
export function LoQueTePidieronCambiar({ pedido, className = '' }: {
  pedido: { comentarios: string[]; marcas: MarcaPedida[] }
  className?: string
}) {
  const { comentarios, marcas } = pedido
  return (
    <Aviso tono="peligro" titulo="Lo que te pidieron cambiar" className={className}>
      {comentarios.map((c, i) => <p key={i} className="whitespace-pre-line">«{c}»</p>)}
      {marcas.length > 0 && (
        <ol className={`space-y-1 ${comentarios.length > 0 ? 'mt-1.5' : ''}`}>
          {marcas.map(m => (
            <li key={m.id} className="flex items-start gap-2">
              <NumeroDeMarca numero={m.numero} className="mt-px !h-5 !min-w-[1.25rem]" />
              <span className="min-w-0">
                {m.imagen != null && <span className={TEXTO_SUAVE}>Imagen {m.imagen}: </span>}
                {m.texto}
              </span>
            </li>
          ))}
        </ol>
      )}
    </Aviso>
  )
}

/** El único descargo de lo que dice la IA, al pie de su lista (26/11/2026).
 *  Antes cada pantalla se disculpaba a su manera («Lo dice la IA… puede
 *  equivocarse», «Es una ayuda y se puede equivocar», tres más en el panel). */
export function Descargo({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  return <p className={`text-xs leading-snug ${TEXTO_SUAVE} ${className}`}>{t('calendario.control.descargo')}</p>
}
