'use client'

import { useEffect, useRef, useState } from 'react'
import { Check, ImageOff } from 'lucide-react'
import { useImagen, type Tam } from './useImagen'
import { useProporcionMaxima } from './proporcion'

/** Cómo se ve un pin: el que se está poniendo ahora, un cambio pedido, uno
 *  que la agencia ya corrigió (con el tilde), o lo que sugiere la IA (no es
 *  una marca: es dónde vio algo; lo ve solo quien aprueba, y recién es marca
 *  si lo convierte). */
export type TonoPin = 'nuevo' | 'cambio' | 'corregida' | 'ia'

export type Pin = { clave: string; numero: number; x: number; y: number; tono: TonoPin; texto?: string }

// Las marcas van todas del mismo color (Ivan, 19/11/2026: "está todo
// muy colorinche (…) tendría que ser algo mucho más minimalista"). Antes cada
// tipo tenía su color (rojo, ámbar, verde) y la imagen parecía un semáforo.
// Ese color es rojo desde el 24/11/2026 (Ivan: "el color debe ser rojo"):
// son cambios pedidos; antes, el violeta de la marca.
// La sugerencia de la IA NO es una marca todavía (lo es si quien revisa la
// marca): se ve igual que una marca, pero hueca (26/11/2026: «el pin de la
// IA, igual que una marca pero hueco»), con el borde blanco de todas para que
// se vea sobre cualquier pieza, clara u oscura, y deje ver lo que señala.
// Hasta ese día fue un pin rojo con chispas que latía (Ivan: «muy
// inteligencia artificial») y después, por unas horas, un aro oscuro. Va
// igual en claro y en oscuro: está encima de la pieza, no de la pantalla.
const TONO: Record<TonoPin, string> = {
  nuevo: 'bg-red-600 text-white ring-white',
  cambio: 'bg-red-600 text-white ring-white',
  corregida: 'bg-red-600 text-white ring-white',
  ia: 'border-[3px] border-red-600 bg-white/15 ring-white',
}

/**
 * Una imagen de una versión con sus pins encima. Los pins van en % del
 * ancho y del alto: caen en el mismo punto se vea del tamaño que se vea.
 *
 * Con `onTocar`, tocar la imagen pone un pin ahí (para revisar): se pasan las
 * coordenadas de 0 a 1.
 *
 * Con `ronda` (las imágenes entre las que se cambia), el lugar de la imagen
 * tiene el alto de la más alta de ellas, con la elegida centrada adentro: así
 * pasar de una a otra no mueve nada de lo que está abajo (Ivan, 25/11/2026:
 * "esas cosas no deberían de pasar ni acá ni en ningún lado"). Los pins van
 * sobre la imagen, no sobre el lugar: siguen cayendo en el mismo punto.
 *
 * `sinFondo` (26/11/2026): el lugar va sin su gris, porque la imagen ya está
 * sobre el visor de la revisión (ui.tsx, VISOR).
 */
export function ImagenConMarcas({
  imagenId, pines = [], onTocar, onElegirPin, elegido, tam = 'grande', className = '', claseImagen = 'max-h-[60vh]',
  etiqueta, ronda, sinFondo = false,
}: {
  imagenId: string
  pines?: Pin[]
  onTocar?: (x: number, y: number) => void
  onElegirPin?: (clave: string) => void
  elegido?: string | null
  tam?: Tam
  className?: string
  /** El alto máximo de la imagen (cambia entre la vista sola y la comparación). */
  claseImagen?: string
  /** Para el lector de pantalla: qué imagen es. */
  etiqueta: string
  /** Las imágenes entre las que se cambia: el lugar toma el alto de la más alta. */
  ronda?: string[]
  /** Sobre el visor: el lugar sin fondo propio. */
  sinFondo?: boolean
}) {
  const { url, error, cargando } = useImagen(imagenId, tam)
  const imgRef = useRef<HTMLImageElement>(null)
  const proporcion = useProporcionMaxima(ronda ?? [])
  // El lugar: todo el ancho, con la proporción de la más alta y el mismo tope
  // de alto que la imagen (claseImagen). Mientras no se sabe, como antes.
  const fijo = proporcion != null
  // Sobre el visor, lo que sobresale (una marca en el borde de la pieza) se
  // ve entero: el lugar no tiene un gris que cortar.
  const lugar = fijo ? `w-full rounded-sm ${sinFondo ? '' : 'overflow-hidden bg-slate-100 dark:bg-slate-800/60'} ${claseImagen}` : ''
  const estiloLugar = fijo ? { aspectRatio: `${1 / proporcion}` } : undefined
  // La imagen no pasa del alto del lugar (que puede venir de un % de la
  // columna, en el Revisor): se mide, porque un % en la imagen no alcanza.
  const refLugar = useRef<HTMLDivElement>(null)
  const [altoLugar, setAltoLugar] = useState<number | null>(null)
  useEffect(() => {
    const el = refLugar.current
    if (!fijo || !el) return
    const ro = new ResizeObserver(() => setAltoLugar(el.clientHeight || null))
    ro.observe(el)
    return () => ro.disconnect()
  }, [fijo, url])

  function tocar(e: React.MouseEvent<HTMLDivElement>) {
    if (!onTocar || !imgRef.current) return
    const caja = imgRef.current.getBoundingClientRect()
    const x = (e.clientX - caja.left) / caja.width
    const y = (e.clientY - caja.top) / caja.height
    if (x < 0 || x > 1 || y < 0 || y > 1) return
    onTocar(Math.round(x * 1000) / 1000, Math.round(y * 1000) / 1000)
  }

  if (!url) {
    return (
      <div style={estiloLugar} className={`flex w-full items-center justify-center rounded-sm ${fijo ? lugar : 'min-h-[14rem]'} ${error ? (sinFondo ? '' : 'bg-slate-100 dark:bg-slate-800') : 'skeleton'} ${className}`}>
        {error ? (
          <p className="flex items-center gap-2 px-4 text-center text-sm text-slate-500 dark:text-slate-400">
            <ImageOff className="h-5 w-5 shrink-0" /> {error}
          </p>
        ) : cargando ? <span className="sr-only">Cargando la imagen…</span> : null}
      </div>
    )
  }

  return (
    <div ref={refLugar} style={estiloLugar} className={`flex items-center justify-center ${lugar} ${className}`}>
      <div
        className={`relative inline-block max-w-full select-none ${onTocar ? 'cursor-crosshair' : ''}`}
        onClick={tocar}
      >
        {/* eslint-disable-next-line @next/next/no-img-element -- una URL local del navegador (blob:), no algo que Next pueda optimizar */}
        <img
          ref={imgRef}
          src={url}
          alt={etiqueta}
          draggable={false}
          style={fijo && altoLugar ? { maxHeight: altoLugar } : undefined}
          className={`block h-auto w-auto max-w-full rounded-sm bg-white object-contain ring-1 ring-black/10 dark:ring-white/15 ${claseImagen}`}
        />
        {error && (
          <p className="absolute inset-x-2 bottom-2 rounded-sm bg-black/70 px-2 py-1 text-center text-xs text-white">{error} Se ve la miniatura.</p>
        )}
        {pines.map(p => (
          <button
            key={p.clave}
            type="button"
            data-pin={p.clave}
            onClick={e => { e.stopPropagation(); onElegirPin?.(p.clave) }}
            title={p.texto}
            aria-label={p.tono === 'ia'
              ? `Lo que vio la IA${p.texto ? `: ${p.texto}` : ''}`
              : `Marca ${p.numero}${p.texto ? `: ${p.texto}` : ''}`}
            style={{ left: `${p.x * 100}%`, top: `${p.y * 100}%` }}
            className={`absolute flex h-7 w-7 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full text-xs font-bold shadow-md ring-2 transition-transform ${TONO[p.tono]} ${
              elegido === p.clave ? 'z-10 scale-125 ring-4' : 'hover:scale-110'
            }`}
          >
            {/* La sugerencia de la IA va hueca y quieta (sin chispas ni
                latido desde el 26/11/2026): se ve y deja ver lo que señala. */}
            {p.tono === 'corregida' ? <Check className="h-4 w-4" strokeWidth={3} />
              : p.tono === 'ia' ? null : p.numero}
          </button>
        ))}
      </div>
    </div>
  )
}

/** Una miniatura chica (la del tablero, la de la historia).
 *
 * `perezosa`: se pide recién cuando la tarjeta aparece en pantalla (o está
 * por aparecer). En el tablero hay decenas de tarjetas y la mayoría quedan
 * fuera de la vista: así el tablero se pinta enseguida y las imágenes llegan
 * a medida que se ven (16/11/2026: "que se sienta instantáneo"). */
export function Miniatura({ imagenId, etiqueta, className = 'h-16 w-16', perezosa = false, entera = false }: {
  imagenId: string | null; etiqueta: string; className?: string; perezosa?: boolean
  /** Entera, con su forma (26/11/2026, adentro de un comentario): sin
   *  recortar; `className` pone el tope (max-h, max-w). Mientras carga,
   *  un lugar de 64 × 112 px. */
  entera?: boolean
}) {
  const ref = useRef<HTMLSpanElement>(null)
  const [visible, setVisible] = useState(() => !perezosa || typeof IntersectionObserver === 'undefined')
  useEffect(() => {
    if (visible || !ref.current) return
    const io = new IntersectionObserver(es => {
      if (es.some(e => e.isIntersecting)) { setVisible(true); io.disconnect() }
    }, { rootMargin: '200px' })
    io.observe(ref.current)
    return () => io.disconnect()
  }, [visible])
  const { url, error } = useImagen(visible ? imagenId : null, 'mini')
  if (!imagenId) return null
  if (url) {
    return (
      // eslint-disable-next-line @next/next/no-img-element -- URL local del navegador (blob:)
      <img
        src={url}
        alt={etiqueta}
        draggable={false}
        className={`shrink-0 rounded-sm bg-white ring-1 ring-black/10 dark:ring-white/15 ${entera ? 'h-auto w-auto object-contain' : 'object-cover'} ${className}`}
      />
    )
  }
  // Ya vencida (se borró) o sin conexión: un hueco con el ícono, no un "cargando" eterno.
  return error ? (
    <span title={error} className={`flex shrink-0 items-center justify-center rounded-sm bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400 ${entera ? 'h-16 w-28' : className}`}>
      <ImageOff className="h-4 w-4" aria-label={error} />
    </span>
  ) : (
    <span ref={ref} className={`skeleton block shrink-0 rounded-sm ${entera ? 'h-16 w-28' : className}`} aria-hidden />
  )
}
