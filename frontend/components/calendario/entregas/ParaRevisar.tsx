'use client'

import { Fragment, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Loader2 } from 'lucide-react'
import { primeras } from '@/lib/calendario/piezas'
import {
  estadoDeHallazgo, pideAtencion, type Hallazgo, type PiezasDelEnvio,
} from '@/lib/calendario/para-revisar'
import {
  TIPO_OBSERVACION, agruparIguales, archivoDe, textoDeImagenes, textoRevisados, tieneLugar,
  type ObservacionIA, type RevisionIA,
} from '@/lib/calendario/revision-ia'
import { Boton, Descargo, LINEA, ListaDeControl, NumeroDeMarca, RenglonDeControl, Seccion, TEXTO, TEXTO_SUAVE } from './ui'

/** Un renglón de la lista con la observación de la IA de la que salió (si es
 *  de la IA): de ahí salen qué es («Ortografía»), quién la resolvió y dónde. */
export type FilaParaRevisar = { h: Hallazgo; o: ObservacionIA | null }

/**
 * «Para revisar»: UNA lista con todo lo que hay que mirar de un envío, en el
 * costado del Revisor (abajo de la imagen en el teléfono). Ivan, 25-26/11/2026:
 * la corrección estaba «fea y entreverada, con estilos distintos, muy
 * inteligencia artificial»; lo que hay que arreglar «debería darte la IA una
 * vez que vos le ponés revisar tarea». Hasta ese día eran cuatro bloques con
 * su título y su paleta (lo que falta, lo que se pidió, lo que se pidió en la
 * versión anterior y lo que encontró la IA) dentro de una caja con borde rojo.
 *
 * En el orden en que conviene leerla (para-revisar.ts): lo que se pidió
 * cambiar en el envío anterior (con el número rojo de la marca), lo del
 * pedido, lo que no se pudo abrir y al final lo que encontró la IA (con qué
 * es adelante: «Ortografía · …»). Cada renglón es el mismo de siempre
 * (RenglonDeControl) con su estado en tres palabras («Falta», «Revisar»,
 * «Bien») y dos salidas: «Marcar» (una marca tuya, que podés corregir antes
 * de mandar; en un envío sin imágenes, al comentario) y «Descartar». Lo de la
 * IA descartado queda guardado (el siguiente de la cadena lo ve descartado);
 * lo demás, solo mientras revisás. Tocar lo de la IA muestra dónde lo vio: un
 * aro hueco, como una marca (ImagenConMarcas).
 *
 * Lo que no vino en el envío va aparte y abajo, como un dato y no como una
 * alarma (`PiezasQueNoVinieron`): mandar por partes es lo normal. Que la IA
 * se puede equivocar lo dice una sola vez el pie (`Descargo`).
 *
 * `conTitulo` en false (26/11/2026): el título va afuera, fijo arriba del
 * panel gris del Revisor, con la cuenta de `cuantasParaRevisar`.
 */
export function ParaRevisar({
  filas, revision, imagenes, verIA, elegida, hechas, pasadas, descartadas, deshabilitado,
  onElegir, onMarcar, onDeshacer, onDescartar, conTitulo = true,
}: {
  filas: FilaParaRevisar[]
  /** La revisión de la IA (null si quien revisa no la ve, o no se pudo traer). */
  revision: RevisionIA | null
  imagenes: { id: string; orden: number }[]
  verIA: boolean
  /** La observación de la IA que se está mirando en la imagen. */
  elegida: string | null
  /** Lo que ya se hizo marca en esta revisión (sin mandar): id del renglón -> número de la marca. */
  hechas: Record<string, number>
  /** Lo que se pasó al comentario (un envío sin imágenes, o lo que no se pudo abrir). */
  pasadas: string[]
  /** Lo que no es de la IA y se descartó mientras se revisa. */
  descartadas: string[]
  deshabilitado: boolean
  onElegir: (f: FilaParaRevisar) => void
  onMarcar: (f: FilaParaRevisar) => void
  onDeshacer: (f: FilaParaRevisar) => void
  onDescartar: (f: FilaParaRevisar, descartada: boolean) => Promise<void> | void
  /** Con su título y su bajada (si no, los pone quien la usa). */
  conTitulo?: boolean
}) {
  const { t } = useTranslation()
  const [ocupada, setOcupada] = useState<string | null>(null)
  const estado = revision?.estado ?? null
  const mirando = verIA && estado === 'pendiente'
  const sinImagenes = imagenes.length === 0
  const numeroDeImagen = (id: string | null) => {
    const i = imagenes.findIndex(im => im.id === id)
    return i === -1 ? null : i + 1
  }
  const resuelta = resueltaCon(hechas, pasadas, descartadas)
  // Sin imágenes ni nada que haya podido abrir: no miró nada. Que no diga
  // «no encontró nada», que suena a que estaba todo bien.
  const nadaMirado = estado === 'lista' && sinImagenes && (revision?.revisados ?? []).length === 0
  const deLaIA = filas.some(f => f.h.de === 'ia' || (f.h.nivel != null && f.h.de !== 'archivo'))
  const revisados = revision?.revisados ?? []
  const ignorados = revision?.ignorados ?? []

  async function descartar(f: FilaParaRevisar, descartada: boolean) {
    setOcupada(f.h.id)
    try { await onDescartar(f, descartada) } finally { setOcupada(null) }
  }

  const grupos = agrupar(filas, resuelta)
  // Cuántas cosas hay para mirar: un grupo (lo mismo en varias imágenes) cuenta una vez.
  const abiertas = grupos.filter(g => g.some(f => pideAtencion(f.h) && !resuelta(f)))

  if (filas.length === 0 && !mirando && estado !== 'lista') return null

  const marcar = (varias: boolean, f?: FilaParaRevisar) =>
    sinImagenes || f?.h.de === 'archivo' ? t('calendario.revisar.pasarAlComentario')
      : varias ? t('calendario.revisar.marcarEnCadaUna') : t('calendario.revisar.marcar')

  const contenido = (
    <>
      {filas.length > 0 && (
        <ListaDeControl className="-mt-1">
          {grupos.map(g => {
            const f = g[0]
            const { h, o } = f
            if (g.length > 1) {
              const ids = g.map(x => x.h.id)
              const numeros = g.map(x => numeroDeImagen(x.h.imagenId)).filter((n): n is number => n != null)
              return (
                <RenglonDeControl
                  key={ids.join('+')}
                  etiqueta="revisar"
                  prefijo={o ? TIPO_OBSERVACION[o.tipo] ?? 'Otro' : null}
                  texto={h.texto}
                  elegible
                  elegido={g.some(x => x.o?.id === elegida)}
                  nota={(
                    <>
                      {numeros.length > 0
                        ? t('calendario.revisar.estaEnImagenes', { imagenes: textoDeImagenes(numeros) })
                        : t('calendario.revisar.estaEnLugares', { count: g.length })}
                      {g.map((x, i) => (
                        <button
                          key={x.h.id}
                          type="button"
                          onClick={() => onElegir(x)}
                          aria-pressed={elegida === x.o?.id}
                          className={`ml-1 inline-flex min-h-[32px] items-center px-1 font-semibold underline-offset-2 hover:underline ${
                            elegida === x.o?.id ? 'text-slate-900 underline dark:text-slate-100' : 'text-brand-700 dark:text-brand-300'
                          }`}
                        >
                          {numeroDeImagen(x.h.imagenId) != null
                            ? t('calendario.revisar.imagenN', { n: numeroDeImagen(x.h.imagenId) })
                            : t('calendario.revisar.lugarN', { n: i + 1 })}
                        </button>
                      ))}
                    </>
                  )}
                  acciones={(
                    <>
                      <Boton variante="link" onClick={() => g.forEach(x => onMarcar(x))} disabled={deshabilitado}>
                        {marcar(true)}
                      </Boton>
                      <Boton
                        variante="sutil"
                        onClick={() => void (async () => { for (const x of g) await descartar(x, true) })()}
                        disabled={deshabilitado}
                        cargando={ocupada != null && ids.includes(ocupada)}
                      >
                        {t('calendario.revisar.descartar')}
                      </Boton>
                    </>
                  )}
                />
              )
            }
            return (
              <Renglon
                key={h.id}
                fila={f}
                imagenes={imagenes}
                elegida={elegida}
                marca={hechas[h.id] ?? null}
                pasada={pasadas.includes(h.id)}
                descartadaAca={descartadas.includes(h.id)}
                ocupada={ocupada === h.id}
                deshabilitado={deshabilitado}
                textoDeMarcar={marcar(false, f)}
                onElegir={onElegir}
                onMarcar={onMarcar}
                onDeshacer={onDeshacer}
                onDescartar={descartar}
              />
            )
          })}
        </ListaDeControl>
      )}

      {/* Lo que dice la IA mientras mira, o si no hubo nada. */}
      {mirando && (
        <p role="status" className={`flex items-center gap-2 text-sm ${filas.length > 0 ? 'mt-2' : ''} ${TEXTO_SUAVE}`}>
          <Loader2 className="h-4 w-4 shrink-0 animate-spin" aria-hidden />
          {t('calendario.revisar.iaMirando')}
        </p>
      )}
      {estado === 'lista' && !filas.some(x => x.h.de === 'ia') && (
        <p className={`text-sm ${filas.length > 0 ? 'mt-2' : ''} ${TEXTO_SUAVE}`}>
          {nadaMirado ? t('calendario.revisar.iaNoPudoMirar') : t('calendario.revisar.iaNadaParaMarcar')}
        </p>
      )}

      {/* Lo del ZIP y el link: qué más miró y qué no mira. */}
      {(revisados.length > 0 || ignorados.length > 0) && (
        <div className={`mt-2 space-y-1 border-t pt-2 text-xs leading-snug ${LINEA} ${TEXTO_SUAVE}`}>
          {revisados.length > 0 && <p>{t('calendario.revisar.tambienMiro', { lista: textoRevisados(revisados) })}</p>}
          {ignorados.length > 0 && (
            <p className="break-words">
              {t('calendario.revisar.noMira', {
                lista: `${ignorados.slice(0, 4).map(n => `«${n}»`).join(', ')}${ignorados.length > 4 ? ` +${ignorados.length - 4}` : ''}`,
              })}
            </p>
          )}
        </div>
      )}
      {deLaIA && estado === 'lista' && <Descargo className="mt-2" />}
    </>
  )
  if (!conTitulo) return <div>{contenido}</div>
  return (
    <Seccion
      id="para-revisar"
      nivel={4}
      titulo={t('calendario.revisar.paraRevisar')}
      cuenta={abiertas.length > 0 ? abiertas.length : null}
      bajada={filas.length > 0 ? t('calendario.revisar.loQueLlega') : null}
    >
      {contenido}
    </Seccion>
  )
}

/** Si un renglón ya se resolvió mientras se revisa: se hizo marca, se pasó
 *  al comentario o se descartó. */
function resueltaCon(hechas: Record<string, number>, pasadas: string[], descartadas: string[]) {
  return (f: FilaParaRevisar) => hechas[f.h.id] != null || pasadas.includes(f.h.id) || descartadas.includes(f.h.id)
}

/** Lo mismo en varias imágenes va una sola vez mientras sigue abierto
 *  (25/11/2026: "¿se repiten?"): marcarlo pone una marca en cada imagen;
 *  descartarlo, los descarta todos. */
function agrupar(filas: FilaParaRevisar[], resuelta: (f: FilaParaRevisar) => boolean): FilaParaRevisar[][] {
  const juntable = (f: FilaParaRevisar) =>
    f.h.de === 'ia' && f.o != null && f.o.estado === 'nueva' && !resuelta(f) && !archivoDe(f.o)
  return agruparIguales(
    filas.map(f => ({ f, tipo: f.o?.tipo ?? f.h.de, gravedad: f.h.nivel ?? '', texto: f.h.texto })),
    x => juntable(x.f),
  ).map(g => g.map(x => x.f))
}

/** Cuántas cosas quedan para mirar (el número al lado de «Para revisar»):
 *  lo mismo en varias imágenes cuenta una vez, y lo resuelto no cuenta. */
export function cuantasParaRevisar(
  filas: FilaParaRevisar[], hechas: Record<string, number>, pasadas: string[], descartadas: string[],
): number {
  const resuelta = resueltaCon(hechas, pasadas, descartadas)
  return agrupar(filas, resuelta).filter(g => g.some(f => pideAtencion(f.h) && !resuelta(f))).length
}

/** Un renglón solo (lo que no se juntó con otros iguales). */
function Renglon({
  fila, imagenes, elegida, marca, pasada, descartadaAca, ocupada, deshabilitado, textoDeMarcar,
  onElegir, onMarcar, onDeshacer, onDescartar,
}: {
  fila: FilaParaRevisar
  imagenes: { id: string; orden: number }[]
  elegida: string | null
  marca: number | null
  pasada: boolean
  descartadaAca: boolean
  ocupada: boolean
  deshabilitado: boolean
  textoDeMarcar: string
  onElegir: (f: FilaParaRevisar) => void
  onMarcar: (f: FilaParaRevisar) => void
  onDeshacer: (f: FilaParaRevisar) => void
  onDescartar: (f: FilaParaRevisar, descartada: boolean) => Promise<void>
}) {
  const { t } = useTranslation()
  const { h, o } = fila
  const esIA = h.de === 'ia' && o != null
  // Lo de la IA ya resuelto por alguien (guardado): hecho marca o descartado.
  const guardada = esIA && o.estado !== 'nueva'
  const descartada = esIA ? o.estado === 'descartada' : descartadaAca
  const cerrada = guardada || descartada || marca != null || pasada
  const conLugar = esIA && tieneLugar(o, imagenes)
  const nImagen = imagenes.length > 1 && h.imagenId ? imagenes.findIndex(im => im.id === h.imagenId) + 1 : 0
  // Abajo: lo que se ve (la IA), de qué archivo es o, de lo de la IA que
  // sigue abierto, dónde está en la imagen.
  const nota = h.nota ?? (esIA && !cerrada
    ? `${conLugar ? (elegida === o.id ? t('calendario.revisar.marcadoEnLaImagen') : t('calendario.revisar.tocaParaVer')) : t('calendario.revisar.sinLugar')}${nImagen > 0 ? ` (${t('calendario.revisar.imagenN', { n: nImagen })})` : ''}`
    : null)
  const acciona = h.nivel !== 'bien' && !cerrada
  return (
    <RenglonDeControl
      antes={h.de === 'cambio' && h.numero != null && !h.id.startsWith('comentario-') ? <NumeroDeMarca numero={h.numero} /> : undefined}
      etiqueta={cerrada ? null : estadoDeHallazgo(h)}
      prefijo={esIA ? TIPO_OBSERVACION[o.tipo] ?? 'Otro' : h.de === 'archivo' ? t('calendario.revisar.archivo') : null}
      texto={h.texto}
      nota={nota}
      onTocar={esIA && !cerrada ? () => onElegir(fila) : undefined}
      elegido={esIA && elegida === o.id}
      apagado={descartada}
      acciones={(acciona || cerrada) ? (
        <>
          {acciona && (
            <>
              <Boton variante="link" onClick={() => onMarcar(fila)} disabled={deshabilitado}>{textoDeMarcar}</Boton>
              <Boton variante="sutil" onClick={() => void onDescartar(fila, true)} disabled={deshabilitado} cargando={ocupada}>
                {t('calendario.revisar.descartar')}
              </Boton>
            </>
          )}
          {marca != null && (
            <>
              <span className={`px-2 text-sm ${TEXTO}`}>{t('calendario.revisar.esTuMarca', { n: marca })}</span>
              <Boton variante="link" onClick={() => onDeshacer(fila)} disabled={deshabilitado}>{t('calendario.revisar.deshacer')}</Boton>
            </>
          )}
          {pasada && <span className={`px-2 py-1 text-sm ${TEXTO}`}>{t('calendario.revisar.enTuComentario')}</span>}
          {esIA && o.estado === 'marca' && (
            <span className={`px-2 py-1 text-sm ${TEXTO}`}>
              {o.porNombre
                ? t('calendario.revisar.yaEsMarcaDe', { n: o.numero, nombre: o.porNombre })
                : t('calendario.revisar.yaEsMarca', { n: o.numero })}
            </span>
          )}
          {descartada && (
            <>
              <span className={`px-2 text-sm ${TEXTO}`}>
                {esIA && o.porNombre ? t('calendario.revisar.descartadaPor', { nombre: o.porNombre }) : t('calendario.revisar.descartada')}
              </span>
              <Boton variante="link" onClick={() => void onDescartar(fila, false)} disabled={deshabilitado} cargando={ocupada}>
                {t('calendario.revisar.traerDeVuelta')}
              </Boton>
            </>
          )}
        </>
      ) : undefined}
    />
  )
}

/**
 * Lo que no vino en el envío, como un dato (26/11/2026): «No vino en este
 * envío: Header (web), Checkout…» y lo que dijo quien lo mandó, o «Vinieron
 * todas las piezas del pedido». Sin raya ni color: hasta ese día era un
 * recuadro rojo con un triángulo («Faltan 6 piezas del pedido»), y mandar por
 * partes es lo normal (primero el key visual, después las adaptaciones). Lo
 * usan el Revisor y el envío de la agencia.
 */
export function PiezasQueNoVinieron({ piezas, quien, enEsteEnvio = true, className = '' }: {
  piezas: PiezasDelEnvio | null
  /** Quién lo dice, si dijo por qué («Publicis»). */
  quien?: string | null
  /** Antes de mandar: «No va en este envío». */
  enEsteEnvio?: boolean
  className?: string
}) {
  const { t } = useTranslation()
  const [todas, setTodas] = useState(false)
  if (!piezas) return null
  if (piezas.todas) {
    return <p className={`text-sm ${TEXTO_SUAVE} ${className}`}>{enEsteEnvio ? t('calendario.revisar.vinieronTodas') : t('calendario.entrega.vanTodas')}</p>
  }
  const { vistas, resto } = primeras(piezas.faltan)
  const lista = todas ? piezas.faltan : vistas
  return (
    <div className={`text-sm leading-relaxed ${TEXTO_SUAVE} ${className}`}>
      <p className="break-words">
        <span className={`font-semibold ${TEXTO}`}>{enEsteEnvio ? t('calendario.revisar.noVino') : t('calendario.entrega.noVa')}</span>{' '}
        {/* Cada pieza entera (se corta entre una y otra, no en «Slider fila / (normal)»). */}
        {lista.map((p, i) => (
          <Fragment key={`${i}-${p}`}>
            {i > 0 && ', '}
            <span className={p.length <= 40 ? 'whitespace-nowrap' : ''}>{p}</span>
          </Fragment>
        ))}
        {resto > 0 && (
          <>
            {' '}
            <button
              type="button"
              onClick={() => setTodas(v => !v)}
              aria-expanded={todas}
              className="-my-1.5 inline-flex min-h-[32px] items-center whitespace-nowrap font-semibold text-brand-700 underline-offset-2 hover:underline dark:text-brand-300"
            >
              {todas ? t('calendario.revisar.verMenos') : t('calendario.revisar.verTodas', { n: piezas.faltan.length })}
            </button>
          </>
        )}
      </p>
      {piezas.porQue && (
        <p className="mt-0.5 break-words">
          <span className={`font-semibold ${TEXTO}`}>{t('calendario.revisar.quienDice', { quien: quien || t('calendario.revisar.laAgencia') })}</span> «{piezas.porQue}»
        </p>
      )}
    </div>
  )
}
