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

const BASE_BOTON = 'inline-flex min-h-[48px] items-center justify-center gap-2 rounded text-sm font-semibold leading-tight '
  + 'transition-colors disabled:cursor-not-allowed sm:min-h-[44px]'

const VARIANTES: Record<VarianteDeBoton, string> = {
  primario: 'bg-brand-600 px-4 text-white hover:bg-brand-700 active:bg-brand-800 '
    + 'disabled:bg-slate-200 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-500',
  secundario: 'border border-slate-400 bg-white px-4 text-slate-900 hover:bg-slate-100 active:bg-slate-200 '
    + 'disabled:border-slate-300 disabled:bg-white disabled:text-slate-400 '
    + 'dark:border-slate-500 dark:bg-slate-900 dark:text-slate-100 dark:hover:bg-slate-800 dark:active:bg-slate-700 '
    + 'dark:disabled:border-slate-700 dark:disabled:bg-slate-900 dark:disabled:text-slate-500',
  peligro: 'bg-red-600 px-4 text-white hover:bg-red-700 active:bg-red-800 '
    + 'disabled:bg-slate-200 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-500',
  link: 'px-2 text-brand-700 underline-offset-2 hover:underline disabled:text-slate-400 disabled:no-underline '
    + 'dark:text-brand-300 dark:disabled:text-slate-500',
  sutil: 'px-2 text-slate-700 underline-offset-2 hover:underline disabled:text-slate-400 disabled:no-underline '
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
 */
export function Seccion({ titulo, cuenta, bajada, nivel = 3, linea = false, accion, id, className = '', children, ...resto }:
  Omit<HTMLAttributes<HTMLElement>, 'title'> & {
    titulo: ReactNode
    /** La cantidad («3») o el lugar que queda («1 de 4»), en gris. */
    cuenta?: ReactNode
    bajada?: ReactNode
    nivel?: 3 | 4
    linea?: boolean
    accion?: ReactNode
    children?: ReactNode
  }) {
  const propio = useId()
  const idTitulo = id ?? `seccion${propio}`
  const Titulo = nivel === 4 ? 'h4' : 'h3'
  return (
    <section aria-labelledby={idTitulo} className={`${linea ? `border-t pt-5 ${LINEA}` : ''} ${className}`} {...resto}>
      <div className="flex items-center justify-between gap-3">
        <Titulo id={idTitulo} className={`${nivel === 4 ? 'text-sm' : 'text-base'} min-w-0 font-semibold leading-snug ${TEXTO}`}>
          {titulo}
          {cuenta != null && (
            <>{' '}<span className="ml-1 font-normal tabular-nums text-slate-500 dark:text-slate-400">{cuenta}</span></>
          )}
        </Titulo>
        {accion}
      </div>
      {bajada != null && (
        <p className={`mt-0.5 ${nivel === 4 ? 'text-xs' : 'text-sm'} leading-snug ${TEXTO_SUAVE}`}>{bajada}</p>
      )}
      {children != null && children !== false && <div className="mt-2">{children}</div>}
    </section>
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
  const sangria = elegible ? 'pl-3' : ''
  const marca = elegido
    ? 'bg-slate-100 shadow-[inset_3px_0_0_0_theme(colors.brand.600)] dark:bg-slate-800 dark:shadow-[inset_3px_0_0_0_theme(colors.brand.400)]'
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

/** El único descargo de lo que dice la IA, al pie de su lista (26/11/2026).
 *  Antes cada pantalla se disculpaba a su manera («Lo dice la IA… puede
 *  equivocarse», «Es una ayuda y se puede equivocar», tres más en el panel). */
export function Descargo({ className = '' }: { className?: string }) {
  const { t } = useTranslation()
  return <p className={`text-xs leading-snug ${TEXTO_SUAVE} ${className}`}>{t('calendario.control.descargo')}</p>
}
