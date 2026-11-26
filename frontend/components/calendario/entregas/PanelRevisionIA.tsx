'use client'

import { useState } from 'react'
import { Loader2 } from 'lucide-react'
import {
  TIPO_OBSERVACION, agruparIguales, archivoDe, cambiosPorMarca, ordenarObservaciones, puntosParaMostrar, textoDeImagenes,
  textoRevisados, tieneLugar, tituloRevisionIA, type ObservacionIA, type RevisionIA,
} from '@/lib/calendario/revision-ia'
import { Aviso, Boton, LINEA, ListaDeControl, RenglonDeControl, Seccion } from './ui'

/**
 * Lo que encontró la IA en la pieza, en el Revisor.
 *
 * Es una ayuda para quien aprueba, no una decisión. Por eso cada observación
 * tiene dos salidas y ninguna es automática: "Hacer marca" (pasa a ser una
 * marca normal, del aprobador, que puede corregir antes de mandar) o
 * "Descartar". La agencia vio lo mismo antes de mandar (su control previo,
 * 24/11/2026); esta lista, con lo que se descartó o se hizo marca, es del
 * equipo.
 *
 * Tocar una observación muestra en la imagen dónde la vio la IA: un aro
 * oscuro y hueco, que no es una marca.
 *
 * Se ve abierta, sin tocar nada, en el costado junto con lo que falta y lo
 * que se pidió (24/11/2026, Ivan: "siempre se debe abrir por defecto lo que
 * la IA detecta, no esperar que yo presione arriba").
 *
 * Cómo se ve, desde el 26/11/2026 (Ivan: «un solo estilo, uniforme,
 * prolijo», sin la cara de IA): los renglones comunes (RenglonDeControl, en
 * ui.tsx), cada uno con «Revisar» adelante, qué es en negrita y lo que dice la
 * IA; abajo, dónde está, y las dos salidas como links. Sin triángulo ni
 * chispas en el título, sin tarjetas rosas y ámbar, sin el botón rojo con el
 * sello: el rojo es de las marcas. Lo «importante» va primero. Que la IA se
 * puede equivocar lo dice una sola vez el pie del panel del Revisor (antes,
 * tres frases distintas acá).
 *
 * Desde el 19/11/2026 la IA mira también lo que vino en un ZIP o detrás del
 * link: esas observaciones dicen de qué archivo son (no se ven acá, no se
 * guardan), y abajo va qué más miró y qué no pudo abrir (un link vencido o
 * con contraseña, un ZIP roto), para que quien aprueba sepa qué le falta
 * mirar a él. En una ronda que vino solo con el link no hay imagen donde
 * marcar: "Hacer marca" pasa a ser "Pasar al comentario".
 */
export function PanelRevisionIA({
  revision, imagenes, elegida, convertidas, pasadas, deshabilitado, onElegir, onConvertir, onDeshacer, onDescartar,
}: {
  revision: RevisionIA | null
  imagenes: { id: string; orden: number }[]
  elegida: string | null
  /** id de observación -> número de la marca que se hizo con ella en esta revisión (sin mandar todavía). */
  convertidas: Record<string, number>
  /** Las que se pasaron al comentario (ronda sin imágenes). */
  pasadas: string[]
  deshabilitado: boolean
  onElegir: (o: ObservacionIA) => void
  onConvertir: (o: ObservacionIA) => void
  onDeshacer: (o: ObservacionIA) => void
  onDescartar: (o: ObservacionIA, descartada: boolean) => Promise<void>
}) {
  const [ocupada, setOcupada] = useState<string | null>(null)

  if (!revision || revision.estado === 'nada') return null

  if (revision.estado === 'pendiente') {
    return (
      <p id="revision-ia" role="status" className="flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300">
        <Loader2 className="h-4 w-4 shrink-0 animate-spin text-slate-500 dark:text-slate-400" aria-hidden />
        La IA está mirando la pieza (ortografía, mundo, legales, precio, QR)…
      </p>
    )
  }

  const obs = revision.observaciones
  const ordenadas = ordenarObservaciones(obs)
  const revisados = revision.revisados ?? []
  const noSePudo = revision.noSePudoAbrir ?? []
  const ignorados = revision.ignorados ?? []
  // Sin imágenes subidas y sin poder abrir el link: no miró nada. Que no
  // diga "no encontró nada", que suena a que estaba todo bien.
  const nadaMirado = imagenes.length === 0 && revisados.length === 0
  // Si al lado de las marcas de la ronda anterior dice «Falta», sin
  // observaciones el título dice «nada nuevo», no «nada» (19/11/2026). Lo
  // mismo con lo que se pidió sin marcas, que se ve en su lista (21/11/2026).
  const conCambiosPedidos = cambiosPorMarca(revision).size > 0 || puntosParaMostrar(revision) != null
  const sinImagenes = imagenes.length === 0
  const numeroDeImagen = (id: string | null) => {
    const i = imagenes.findIndex(im => im.id === id)
    return i === -1 ? null : i + 1
  }

  async function descartar(o: ObservacionIA, descartada: boolean) {
    setOcupada(o.id)
    try { await onDescartar(o, descartada) } finally { setOcupada(null) }
  }

  // Las que dicen lo mismo en varias imágenes van juntas mientras siguen
  // abiertas (25/11/2026: "¿se repiten?"). Marcarlas pone una marca en cada
  // imagen; descartarlas, las descarta todas.
  const abierta = (o: ObservacionIA) =>
    o.estado === 'nueva' && convertidas[o.id] == null && !pasadas.includes(o.id) && !archivoDe(o)
  const grupos = agruparIguales(ordenadas, abierta)
  const tipo = (o: ObservacionIA) => TIPO_OBSERVACION[o.tipo] ?? 'Otro'
  const textoDeMarcar = (varias: boolean) => (sinImagenes ? 'Pasar al comentario' : varias ? 'Hacer una marca en cada una' : 'Hacer marca')

  return (
    <Seccion
      id="revision-ia-titulo"
      nivel={4}
      titulo={nadaMirado && obs.length === 0 ? 'La IA no pudo mirar la pieza' : tituloRevisionIA(obs, conCambiosPedidos)}
      bajada={nadaMirado && obs.length === 0
        ? 'No pudo abrir lo que entregó la agencia (abajo, el porqué): revisala vos en el link.'
        : obs.length === 0
          ? 'Miró ortografía, mundo, legales, precio y QR.'
          : 'A la agencia le llega solo lo que pases a tus marcas o al comentario.'}
    >
      {obs.length > 0 && (
        <ListaDeControl id="revision-ia-lista" className="-mt-1">
          {grupos.map(g => {
            if (g.length > 1) {
              const o = g[0]
              const ids = g.map(x => x.id)
              const ocupado = ocupada != null && ids.includes(ocupada)
              const numeros = g.map(x => numeroDeImagen(x.imagenId)).filter((n): n is number => n != null)
              return (
                <RenglonDeControl
                  key={ids.join('+')}
                  etiqueta="revisar"
                  prefijo={tipo(o)}
                  texto={o.texto}
                  elegible
                  elegido={g.some(x => x.id === elegida)}
                  nota={(
                    <>
                      {numeros.length > 0 ? `Está en ${textoDeImagenes(numeros)}. Ver dónde:` : `Está en ${g.length} lugares. Ver dónde:`}
                      {g.map((x, i) => (
                        <button
                          key={x.id}
                          type="button"
                          onClick={() => onElegir(x)}
                          aria-pressed={elegida === x.id}
                          className={`ml-1 inline-flex min-h-[32px] items-center px-1 font-semibold underline-offset-2 hover:underline ${
                            elegida === x.id ? 'text-slate-900 underline dark:text-slate-100' : 'text-brand-700 dark:text-brand-300'
                          }`}
                        >
                          {numeroDeImagen(x.imagenId) != null ? `imagen ${numeroDeImagen(x.imagenId)}` : `lugar ${i + 1}`}
                        </button>
                      ))}
                    </>
                  )}
                  acciones={(
                    <>
                      <Boton variante="link" onClick={() => g.forEach(x => onConvertir(x))} disabled={deshabilitado}>
                        {textoDeMarcar(true)}
                      </Boton>
                      <Boton
                        variante="sutil"
                        onClick={() => void (async () => { for (const x of g) await descartar(x, true) })()}
                        disabled={deshabilitado}
                        cargando={ocupado}
                      >
                        Descartar
                      </Boton>
                    </>
                  )}
                />
              )
            }
            const o = g[0]
            const esElegida = elegida === o.id
            const local = convertidas[o.id]
            const conLugar = tieneLugar(o, imagenes)
            const nImagen = imagenes.length > 1 ? numeroDeImagen(o.imagenId) : null
            const pasada = pasadas.includes(o.id)
            const cerrada = o.estado !== 'nueva' || local != null || pasada
            // De un archivo del ZIP o del link (no se ve acá): se dice cuál.
            const archivo = archivoDe(o)
            // De qué archivo es (siempre: es lo que hay que ir a mirar), o
            // dónde está en la imagen mientras sigue abierta.
            const nota = archivo
              ? `En ${archivo} (${o.origen === 'link' ? 'del link' : 'del ZIP'})`
              : !cerrada
                ? (conLugar ? `${esElegida ? 'Marcado en la imagen' : 'Tocá para ver dónde'}${nImagen ? ` (imagen ${nImagen})` : ''}` : 'Sin un lugar exacto en la imagen')
                : null
            return (
              <RenglonDeControl
                key={o.id}
                etiqueta={cerrada ? null : 'revisar'}
                prefijo={tipo(o)}
                texto={o.texto}
                nota={nota}
                onTocar={() => onElegir(o)}
                elegido={esElegida}
                apagado={o.estado === 'descartada'}
                acciones={(
                  <>
                    {!cerrada && (
                      <>
                        <Boton variante="link" onClick={() => onConvertir(o)} disabled={deshabilitado}>
                          {textoDeMarcar(false)}
                        </Boton>
                        <Boton
                          variante="sutil"
                          onClick={() => void descartar(o, true)}
                          disabled={deshabilitado}
                          cargando={ocupada === o.id}
                        >
                          Descartar
                        </Boton>
                      </>
                    )}
                    {local != null && (
                      <>
                        <span className="px-2 text-sm text-slate-700 dark:text-slate-300">Es tu marca {local}: se manda con tu decisión.</span>
                        <Boton variante="link" onClick={() => onDeshacer(o)} disabled={deshabilitado}>Deshacer</Boton>
                      </>
                    )}
                    {pasada && (
                      <span className="px-2 py-1 text-sm text-slate-700 dark:text-slate-300">Está en tu comentario: se manda con tu decisión.</span>
                    )}
                    {o.estado === 'marca' && (
                      <span className="px-2 py-1 text-sm text-slate-700 dark:text-slate-300">
                        Ya es la marca {o.numero}{o.porNombre ? ` (la hizo ${o.porNombre})` : ''}.
                      </span>
                    )}
                    {o.estado === 'descartada' && (
                      <>
                        <span className="px-2 text-sm text-slate-700 dark:text-slate-300">Descartada{o.porNombre ? ` por ${o.porNombre}` : ''}.</span>
                        <Boton
                          variante="link"
                          onClick={() => void descartar(o, false)}
                          disabled={deshabilitado}
                          cargando={ocupada === o.id}
                        >
                          Traerla de vuelta
                        </Boton>
                      </>
                    )}
                  </>
                )}
              />
            )
          })}
        </ListaDeControl>
      )}

      {/* Lo del ZIP y el link: qué más miró, qué no pudo abrir y qué no mira. */}
      {(revisados.length > 0 || noSePudo.length > 0 || ignorados.length > 0) && (
        <div className={`mt-2 space-y-2 border-t pt-2.5 text-xs leading-snug ${LINEA}`}>
          {revisados.length > 0 && (
            <p className="text-slate-600 dark:text-slate-400">
              <span className="font-semibold text-slate-800 dark:text-slate-200">También miró </span>
              {textoRevisados(revisados)}.
            </p>
          )}
          {noSePudo.length > 0 && (
            <Aviso tono="atencion" titulo="No pudo abrir">
              <ul className="space-y-0.5">
                {noSePudo.map((m, i) => <li key={i} className="break-words">{m}</li>)}
              </ul>
            </Aviso>
          )}
          {ignorados.length > 0 && (
            <p className="break-words text-slate-600 dark:text-slate-400">
              No mira lo que no es imagen ni PDF: {ignorados.slice(0, 4).map(n => `«${n}»`).join(', ')}
              {ignorados.length > 4 ? ` y ${ignorados.length - 4} más` : ''}.
            </p>
          )}
        </div>
      )}
    </Seccion>
  )
}
