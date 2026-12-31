'use client'

/**
 * Revisar imagen por imagen (31/12/2026). Ivan: «Aprobar por imagen y no
 * tanto por tarea entregada: ir dejándolas como aprobadas o en verde, y
 * después hacer clic en avanzar o en pedir cambios, y que a la agencia le
 * llegue lo que estaba bien y lo que estaba mal».
 *
 * Las piezas de la pantalla (la lógica, en lib/calendario/veredictos.ts):
 *  - `EstadoDeImagen`: «Aprobada», «Con cambios», «Sin revisar» o «Aprobada
 *    antes», siempre con la palabra (no solo el color), como `Indicador`.
 *  - `BotonesDeVeredicto`: «Aprobar esta» y «Pedir cambios en esta» sobre la
 *    pieza, con el reloj de su historia; lo que viene aprobado de antes, con
 *    «Reabrir». Teclas: A, C y H.
 *  - `ListaPorImagen`: todas las del envío en el panel, cada una con su estado,
 *    los mismos botones y, si tiene cambios, qué cambiar en ella.
 *  - `ResumenDeLaRevision`: lo que ve la agencia arriba de la tarjeta («De los
 *    4 que mandaste, 2 quedaron aprobados y 2 necesitan cambios»).
 */

import { Check, History, Lock, PenLine } from 'lucide-react'
import type { ReactNode } from 'react'
import { rotuloDeArchivo } from '@/lib/calendario/nombres'
import {
  comoQueda, textoDeLaCuenta, type ArchivoDelConjunto, type ComoQueda, type ConjuntoDelEnvio, type Cuentas, type Estados,
  type LoQueQuedo,
} from '@/lib/calendario/veredictos'
import { Miniatura } from './ImagenConMarcas'
import { Aviso, Boton, CAMPO, Indicador, NumeroDeMarca, TEXTO, TEXTO_SUAVE, type TonoDeIndicador } from './ui'

const PALABRA: Record<ComoQueda, string> = { aprobada: 'Aprobada', cambios: 'Con cambios', 'sin-revisar': 'Sin revisar' }
const TONO: Record<ComoQueda, TonoDeIndicador> = { aprobada: 'verde', cambios: 'rojo', 'sin-revisar': 'gris' }

/** El estado de una imagen en una palabra. `bloqueada`: viene aprobada de antes. */
export function EstadoDeImagen({ como, bloqueada = false, className = '' }: {
  como: ComoQueda; bloqueada?: boolean; className?: string
}) {
  return (
    <Indicador tono={TONO[como]} hueco={como === 'sin-revisar'} className={className}>
      {bloqueada ? 'Aprobada antes' : PALABRA[como]}
    </Indicador>
  )
}

/** El nombre corto de un archivo para la lista y los avisos. */
export function nombreDeArchivo(a: Pick<ArchivoDelConjunto, 'nombre' | 'sku'>): string {
  return rotuloDeArchivo(a.nombre, a.sku)
}

// Apretado, cada uno en su color: el verde de «bien» y el rojo de las marcas.
const APRETADO = {
  aprobada: 'border-green-700 bg-green-700 text-white hover:bg-green-800 dark:border-green-600 dark:bg-green-700',
  cambios: 'border-red-600 bg-red-600 text-white hover:bg-red-700 dark:border-red-500 dark:bg-red-600',
}
const SUELTO = 'border-slate-400 bg-white text-slate-900 hover:bg-slate-100 dark:border-slate-500 dark:bg-slate-900 '
  + 'dark:text-slate-100 dark:hover:bg-slate-800'
const BOTON_CHICO = 'inline-flex min-h-[44px] items-center justify-center gap-1.5 rounded border px-3 text-sm font-semibold '
  + 'leading-tight transition-colors disabled:cursor-not-allowed disabled:opacity-50 sm:min-h-[36px]'

function Tecla({ children }: { children: ReactNode }) {
  return (
    <kbd className="hidden rounded-sm border border-current px-1 font-sans text-[11px] font-normal leading-4 opacity-70 lg:inline">
      {children}
    </kbd>
  )
}

/**
 * «Aprobar esta» y «Pedir cambios en esta», para la imagen que se mira. Lo que
 * viene aprobado de antes no se toca sin «Reabrir». El reloj abre la historia
 * de la pieza (si ya tiene más de una vez).
 */
export function BotonesDeVeredicto({
  como, bloqueada, conMarcas, deshabilitado, conHistoria, onAprobar, onCambios, onReabrir, onHistoria, compacto = false,
}: {
  como: ComoQueda
  bloqueada: boolean
  /** Tiene marcas tuyas: para aprobarla, primero se borran. */
  conMarcas: boolean
  deshabilitado?: boolean
  conHistoria: boolean
  onAprobar: () => void
  onCambios: () => void
  onReabrir: () => void
  onHistoria: () => void
  /** En la lista del panel: solo los íconos (con su nombre para el lector). */
  compacto?: boolean
}) {
  const historia = conHistoria && (
    <button
      type="button"
      onClick={onHistoria}
      className={`${BOTON_CHICO} ${SUELTO} ${compacto ? '!px-2.5' : ''}`}
      aria-label="Ver la historia de esta pieza"
      title="La historia de esta pieza: cada vez que se mandó y qué se dijo (H)"
    >
      <History className="h-4 w-4" aria-hidden />
      {!compacto && <span className="hidden sm:inline">Historia</span>}
    </button>
  )
  if (bloqueada) {
    return (
      <div className="flex flex-wrap items-center gap-2">
        <button type="button" onClick={onReabrir} disabled={deshabilitado} className={`${BOTON_CHICO} ${SUELTO}`}
          title="Viene aprobada de antes. Reabrila para aprobarla de nuevo o pedirle cambios">
          <Lock className="h-4 w-4" aria-hidden /> Reabrir
        </button>
        {historia}
      </div>
    )
  }
  return (
    <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Qué pasa con esta imagen">
      <button
        type="button"
        onClick={onAprobar}
        disabled={deshabilitado || conMarcas}
        aria-pressed={como === 'aprobada'}
        aria-label={compacto ? 'Aprobar esta' : undefined}
        title={conMarcas ? 'Tiene marcas tuyas: borralas para aprobarla' : 'Aprobar esta imagen (A)'}
        className={`${BOTON_CHICO} ${como === 'aprobada' ? APRETADO.aprobada : SUELTO} ${compacto ? '!px-2.5' : ''}`}
      >
        <Check className="h-4 w-4" strokeWidth={2.5} aria-hidden />
        {!compacto && <>Aprobar esta <Tecla>A</Tecla></>}
      </button>
      <button
        type="button"
        onClick={onCambios}
        disabled={deshabilitado}
        aria-pressed={como === 'cambios'}
        aria-label={compacto ? 'Pedir cambios en esta' : undefined}
        title="Pedir cambios en esta imagen: tocala donde va el cambio o escribí qué cambiar (C)"
        className={`${BOTON_CHICO} ${como === 'cambios' ? APRETADO.cambios : SUELTO} ${compacto ? '!px-2.5' : ''}`}
      >
        <PenLine className="h-4 w-4" aria-hidden />
        {!compacto && <>Pedir cambios en esta <Tecla>C</Tecla></>}
      </button>
      {historia}
    </div>
  )
}

/**
 * Todas las imágenes del envío en el panel: lo que mandó y, al final, lo que
 * viene aprobado de antes. Tocar una la muestra grande. Con cambios, abajo va
 * qué cambiar en ella (lo ve la agencia, con sus marcas).
 */
export function ListaPorImagen({
  conjunto, estados, marcas, activo, cuenta, deshabilitado, conHistoria, onElegir, onAprobar, onCambios, onReabrir,
  onComentario, onHistoria, onAprobarSinRevisar,
}: {
  conjunto: ConjuntoDelEnvio
  estados: Estados
  marcas: Record<string, number>
  /** El archivo de la imagen que se mira. */
  activo: string | null
  cuenta: Cuentas
  deshabilitado?: boolean
  conHistoria: (a: ArchivoDelConjunto) => boolean
  onElegir: (a: ArchivoDelConjunto) => void
  onAprobar: (id: string) => void
  onCambios: (id: string) => void
  onReabrir: (id: string) => void
  onComentario: (id: string, texto: string) => void
  onHistoria: (id: string) => void
  onAprobarSinRevisar: () => void
}) {
  return (
    <section aria-labelledby="por-imagen">
      <div className="flex min-h-[32px] flex-wrap items-center gap-x-3 gap-y-1">
        <h4 id="por-imagen" className={`min-w-0 flex-1 text-sm font-semibold leading-snug ${TEXTO}`}>
          Imagen por imagen
          <span className="ml-2 font-normal text-slate-600 dark:text-slate-400">{textoDeLaCuenta(cuenta)}</span>
        </h4>
        {cuenta.sinRevisar > 0 && (
          <Boton variante="link" onClick={onAprobarSinRevisar} disabled={deshabilitado} className="-mr-2">
            Aprobar {cuenta.sinRevisar === 1 ? 'la que falta' : `las ${cuenta.sinRevisar} que faltan`}
          </Boton>
        )}
      </div>
      <p className={`text-xs leading-snug ${TEXTO_SUAVE}`}>
        Dejá cada una aprobada o con cambios; abajo, un solo botón manda todo junto.
      </p>
      <ol className="mt-2 divide-y divide-slate-300 dark:divide-slate-700">
        {conjunto.archivos.map(a => {
          const como = comoQueda(a.id, estados, marcas)
          const estado = estados[a.id]
          const bloqueada = !!estado?.bloqueada
          const imagen = conjunto.imagenes.find(i => i.archivo === a.id && !i.purgada)
          const elegido = a.id === activo
          const cuantas = marcas[a.id] ?? 0
          return (
            <li key={a.id} className={`py-2.5 pl-3 pr-1 ${elegido
              ? 'bg-brand-50 shadow-[inset_3px_0_0_0_theme(colors.brand.600)] dark:bg-brand-500/15 dark:shadow-[inset_3px_0_0_0_theme(colors.brand.400)]'
              : ''}`}>
              <div className="flex items-start gap-3">
                <button
                  type="button"
                  onClick={() => onElegir(a)}
                  aria-pressed={elegido}
                  className="flex min-w-0 flex-1 items-start gap-3 rounded-sm text-left"
                >
                  {imagen ? (
                    <Miniatura imagenId={imagen.id} etiqueta={nombreDeArchivo(a)} perezosa className="h-10 w-10 shrink-0 rounded-sm" />
                  ) : (
                    <span className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-sm border border-dashed border-slate-400 text-[10px] leading-tight ${TEXTO_SUAVE}`}>
                      sin vista
                    </span>
                  )}
                  <span className="min-w-0">
                    <span className={`block break-words text-sm font-semibold leading-snug ${TEXTO}`}>{nombreDeArchivo(a)}</span>
                    <span className="mt-0.5 flex flex-wrap items-baseline gap-x-2">
                      <EstadoDeImagen como={como} bloqueada={bloqueada} />
                      {cuantas > 0 && (
                        <span className={`text-xs ${TEXTO_SUAVE}`}>{cuantas === 1 ? '1 marca' : `${cuantas} marcas`}</span>
                      )}
                    </span>
                  </span>
                </button>
                <BotonesDeVeredicto
                  compacto
                  como={como}
                  bloqueada={bloqueada}
                  conMarcas={cuantas > 0}
                  deshabilitado={deshabilitado}
                  conHistoria={conHistoria(a)}
                  onAprobar={() => onAprobar(a.id)}
                  onCambios={() => onCambios(a.id)}
                  onReabrir={() => onReabrir(a.id)}
                  onHistoria={() => onHistoria(a.id)}
                />
              </div>
              {como === 'cambios' && (
                <label className="mt-2 block">
                  <span className="sr-only">Qué cambiar en {nombreDeArchivo(a)}</span>
                  <textarea
                    data-comentario-archivo={a.id}
                    value={estado?.comentario ?? ''}
                    onChange={e => onComentario(a.id, e.target.value)}
                    rows={2}
                    maxLength={2000}
                    disabled={deshabilitado}
                    placeholder={cuantas > 0 ? 'Algo más para esta imagen (opcional)' : 'Qué cambiar en esta imagen (o tocala donde va el cambio)'}
                    className={`${CAMPO} !h-auto py-2 text-sm`}
                  />
                </label>
              )}
            </li>
          )
        })}
      </ol>
    </section>
  )
}

/**
 * Lo que le llega a la agencia, arriba de la tarjeta y al volver a mandar
 * (Ivan: «a la agencia le llega: de los 4 que mandaste, 2 están aprobados y 2
 * precisan cambios»). Lo que tiene que cambiar, cada uno con su imagen, lo
 * que se le escribió y sus marcas; lo aprobado, aparte: no hace falta volver
 * a mandarlo.
 */
export function ResumenDeLaRevision({ quedo, onHistoria, tieneHistoria, onVer, className = '' }: {
  quedo: LoQueQuedo
  /** El reloj de cada uno (si se puede abrir su historia). */
  onHistoria?: (archivoId: string) => void
  /** Si un archivo ya tiene historia (si no, no se ofrece el reloj). */
  tieneHistoria?: (archivoId: string) => boolean
  /** Ver la imagen en el envío (abre el historial de la tarjeta en esa imagen). */
  onVer?: (versionId: string, imagenId: string) => void
  className?: string
}) {
  const { conCambios, aprobados, comentarios, frase, version } = quedo
  return (
    <Aviso tono={conCambios.length > 0 ? 'peligro' : 'neutro'} titulo="Cómo quedó lo que mandaste" className={className}>
      <p className={`font-semibold ${TEXTO}`}>{frase}</p>
      {comentarios.map((c, i) => <p key={i} className="mt-1 whitespace-pre-line">«{c}»</p>)}
      {conCambios.length > 0 && (
        <div className="mt-3">
          <p className={`text-xs font-semibold uppercase tracking-wide ${TEXTO_SUAVE}`}>
            {conCambios.length === 1 ? 'Necesita cambios' : `Necesitan cambios (${conCambios.length})`}
          </p>
          <ul className="mt-1.5 space-y-3">
            {conCambios.map(({ archivo, imagenId, comentario, marcas }) => (
              <li key={archivo.id} className="flex items-start gap-3">
                {imagenId ? (
                  <button type="button" onClick={() => onVer?.(version.id, imagenId)} disabled={!onVer}
                    className="shrink-0 rounded-sm" aria-label={`Ver ${nombreDeArchivo(archivo)} con sus marcas`}>
                    <Miniatura imagenId={imagenId} etiqueta={nombreDeArchivo(archivo)} perezosa className="h-12 w-12 rounded-sm" />
                  </button>
                ) : null}
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-baseline gap-x-2">
                    <span className={`break-words font-semibold ${TEXTO}`}>{nombreDeArchivo(archivo)}</span>
                    {onHistoria && (tieneHistoria?.(archivo.id) ?? true) && (
                      <button type="button" onClick={() => onHistoria(archivo.id)}
                        className="inline-flex items-center gap-1 text-xs font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300">
                        <History className="h-3.5 w-3.5" aria-hidden /> Historia
                      </button>
                    )}
                  </p>
                  {comentario && <p className="mt-0.5 whitespace-pre-line">«{comentario}»</p>}
                  {marcas.length > 0 && (
                    <ol className="mt-1 space-y-0.5">
                      {marcas.map(m => (
                        <li key={m.id} className="flex items-start gap-2">
                          <NumeroDeMarca numero={m.numero} className="mt-px !h-5 !min-w-[1.25rem]" />
                          <span className="min-w-0">{m.texto}</span>
                        </li>
                      ))}
                    </ol>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      )}
      {aprobados.length > 0 && (
        <div className="mt-3">
          <p className={`text-xs font-semibold uppercase tracking-wide ${TEXTO_SUAVE}`}>
            {aprobados.length === 1 ? 'Aprobado' : `Aprobados (${aprobados.length})`}
            <span className="font-normal normal-case tracking-normal">
              {`: no hace falta volver a ${aprobados.length === 1 ? 'mandarlo' : 'mandarlos'}`}
            </span>
          </p>
          <ul className="mt-1 space-y-0.5">
            {aprobados.map(a => (
              <li key={a.id} className="flex items-start gap-2">
                <Check className="mt-0.5 h-4 w-4 shrink-0 text-green-700 dark:text-green-400" strokeWidth={2.5} aria-hidden />
                <span className="min-w-0 break-words">{nombreDeArchivo(a)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </Aviso>
  )
}
