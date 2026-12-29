'use client'

import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Lienzo } from '@/lib/escuadron/pintor'
import {
  ALTO, ANCHO, ARCHIVO, PIZARRA, PRECURSOR, esDeNoche, esHoraDeAlmorzar, minutosEnMontevideo, pintarOficina, quienEstaEn, ubicar, type Caja,
  type EnLaOficina,
} from '@/lib/escuadron/escena'
import { enElMundo, type MundoDe } from '@/lib/escuadron/mundo'

/**
 * Un cuadro cada 33 ms (30 por segundo): los que caminan avanzan un pixel por
 * cuadro, como en las consolas de antes. Cada cuadro se dibuja en menos de
 * 1 ms (el fondo fijo se guarda ya pintado: lib/escuadron/escena.ts).
 */
const CUADRO_MS = 33

function prefiereQuieto(): boolean {
  return typeof window !== 'undefined' && !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}

/**
 * La oficina del Escuadrón en pixel art (14/12/2026): cada uno en su lugar
 * según lo que está haciendo. Tocar (o hacer clic) a alguien abre la
 * conversación con esa persona.
 *
 * Se dibuja a ANCHO×ALTO (lib/escuadron/escena.ts) y ocupa todo el ancho de
 * su tarjeta, con la proporción del dibujo (29/12/2026, Ivan: «la ofi quedó
 * re chiquita»: antes se agrandaba solo de a enteros, 2× o 3×, y en una
 * pantalla de 1440 quedaba en 704 px dentro de una tarjeta de 900, con mucho
 * blanco a los costados). Agrandada va sin suavizar (image-rendering:
 * pixelated), así los pixeles quedan cuadrados y nítidos; achicada (un
 * celular angosto, menos de ANCHO px) va suavizada, para no perder filas ni
 * columnas del dibujo. Los clics se ubican por la proporción (aQuien), así
 * que andan a cualquier tamaño. Se mueve a 30 cuadros por segundo (caminan, se estiran,
 * pasan las nubes) y se dibuja solo cuando cambia el cuadro; con la pestaña
 * oculta no dibuja (requestAnimationFrame se frena solo) y si la persona
 * prefiere menos movimiento, queda quieta (cada uno en su lugar).
 *
 * El micromundo (14/12/2026): de 13 a 14 de Montevideo almuerzan, el reloj de
 * la pared marca la hora de acá, lo que entregaron queda en su escritorio y la
 * biblioteca se toca para abrir el archivo del Escuadrón (`onArchivo`).
 *
 * La pizarra (15/12/2026): el pizarrón de la pared se toca y abre lo que nos
 * pidieron y el plan (`onPizarra`).
 *
 * El mundo (15/12/2026): cuando no trabajan, cada uno decide qué hacer (lo
 * decide el servidor, así todos ven lo mismo: lib/escuadron/mundo.ts) y acá
 * se dibuja dónde está y el camino cuando va de un lado a otro.
 *
 * Para el lector de pantalla y el teclado está la lista de la página (con un
 * botón por integrante y otro para el archivo): el dibujo es una imagen con
 * su descripción.
 */
export default function OficinaPixel({
  integrantes,
  mundos,
  desfase = 0,
  elegido,
  resaltado,
  descripcion,
  onElegir,
  onResaltar,
  onArchivo,
  onPizarra,
  onPrecursor,
}: {
  integrantes: EnLaOficina[]
  /** Lo que decidió cada uno en el mundo del servidor (sin esto, los paseos de siempre). */
  mundos?: Readonly<Record<string, MundoDe | null>>
  /** Cuánto va adelantado el reloj del servidor respecto del de acá, en milisegundos. */
  desfase?: number
  /** Con quién se está hablando. */
  elegido: string | null
  /** El de la lista que tiene el foco o el mouse. */
  resaltado: string | null
  /** Lo que se ve, en palabras. */
  descripcion: string
  onElegir: (clave: string) => void
  onResaltar: (clave: string | null) => void
  /** Se tocó la biblioteca: abrir el archivo. */
  onArchivo: () => void
  /** Se tocó el pizarrón: abrir la pizarra. */
  onPizarra: () => void
  /** Se tocó el cuadro de un precursor colgado en la pared (su clave: «dona_tina»…). */
  onPrecursor?: (clave: string) => void
}) {
  const { t } = useTranslation()
  const marcoRef = useRef<HTMLDivElement>(null)
  const canvasRef = useRef<HTMLCanvasElement>(null)
  const cajasRef = useRef<Caja[]>([])
  const [ancho, setAncho] = useState<number | null>(null)
  const [encima, setEncima] = useState<string | null>(null)

  // El tamaño: todo el ancho que haya (para saber si va agrandada o achicada).
  useEffect(() => {
    const marco = marcoRef.current
    if (!marco) return
    const medir = () => setAncho(marco.clientWidth)
    medir()
    const observador = new ResizeObserver(medir)
    observador.observe(marco)
    return () => observador.disconnect()
  }, [])

  // El dibujo: un cuadro cada 33 ms, solo si cambió el cuadro o los datos.
  const datos = useRef({ integrantes, mundos, desfase, elegido, resaltado: resaltado ?? encima })
  const version = useRef(0)
  useEffect(() => {
    datos.current = { integrantes, mundos, desfase, elegido, resaltado: resaltado ?? encima }
    version.current++
  }, [integrantes, mundos, desfase, elegido, resaltado, encima])

  useEffect(() => {
    const canvas = canvasRef.current
    const ctx = canvas?.getContext('2d')
    if (!canvas || !ctx) return
    const lienzo = new Lienzo(ANCHO, ALTO)
    const imagen = ctx.createImageData(ANCHO, ALTO)
    const quieto = prefiereQuieto()
    let ultimo = ''
    let pedido = 0

    const dibujar = (ahora: number) => {
      const cuadro = quieto ? 0 : Math.floor(ahora / CUADRO_MS)
      const momento = new Date()
      const noche = esDeNoche(momento)
      const almuerzo = esHoraDeAlmorzar(momento)
      const minutos = minutosEnMontevideo(momento)
      const clave = `${cuadro}|${version.current}|${noche}|${minutos}`
      if (clave !== ultimo) {
        ultimo = clave
        const d = datos.current
        // Con el mundo del servidor, cada uno donde decidió estar (si prefiere menos movimiento, sin caminar).
        const lugares = d.mundos
          ? enElMundo(ubicar(d.integrantes, almuerzo), d.mundos, Date.now() + d.desfase, !quieto)
          : null
        cajasRef.current = pintarOficina(lienzo, d.integrantes, {
          t: cuadro * CUADRO_MS, noche, almuerzo, minutos, elegido: d.elegido, lugares,
          resaltado: d.resaltado === ARCHIVO || d.resaltado === PIZARRA || d.resaltado?.startsWith(PRECURSOR) ? null : d.resaltado,
          archivoResaltado: d.resaltado === ARCHIVO, pizarraResaltada: d.resaltado === PIZARRA,
          cuadroResaltado: d.resaltado?.startsWith(PRECURSOR) ? d.resaltado.slice(PRECURSOR.length) : null,
        })
        imagen.data.set(lienzo.datos)
        ctx.putImageData(imagen, 0, 0)
      }
      pedido = requestAnimationFrame(dibujar)
    }
    pedido = requestAnimationFrame(dibujar)
    return () => cancelAnimationFrame(pedido)
  }, [])

  /** El pixel del dibujo bajo el puntero. */
  function aQuien(e: React.PointerEvent<HTMLCanvasElement> | React.MouseEvent<HTMLCanvasElement>): string | null {
    const r = e.currentTarget.getBoundingClientRect()
    if (!r.width || !r.height) return null
    const x = ((e.clientX - r.left) * ANCHO) / r.width
    const y = ((e.clientY - r.top) * ALTO) / r.height
    return quienEstaEn(cajasRef.current, x, y)
  }

  return (
    <div ref={marcoRef} className="flex w-full justify-center">
      <canvas
        ref={canvasRef}
        width={ANCHO}
        height={ALTO}
        role="img"
        aria-label={descripcion}
        title={encima === ARCHIVO
          ? t('escuadron.tocaElArchivo', 'Tocá para abrir el archivo')
          : encima === PIZARRA
            ? t('escuadron.tocaLaPizarra', 'Tocá para ver la pizarra')
            : encima?.startsWith(PRECURSOR)
              ? t('escuadron.tocaElCuadro', 'Tocá para ver el cuadro')
              : encima ? t('escuadron.tocaParaHablar', 'Tocá para hablarle') : undefined}
        onPointerMove={e => {
          const quien = aQuien(e)
          if (quien !== encima) {
            setEncima(quien)
            onResaltar(quien === ARCHIVO || quien === PIZARRA || quien?.startsWith(PRECURSOR) ? null : quien)
          }
        }}
        onPointerLeave={() => {
          setEncima(null)
          onResaltar(null)
        }}
        onClick={e => {
          const quien = aQuien(e)
          if (quien === ARCHIVO) onArchivo()
          else if (quien === PIZARRA) onPizarra()
          else if (quien?.startsWith(PRECURSOR)) onPrecursor?.(quien.slice(PRECURSOR.length))
          else if (quien) onElegir(quien)
        }}
        className={`block rounded-xl border border-slate-200 shadow-sm dark:border-white/10 ${encima ? 'cursor-pointer' : 'cursor-default'}`}
        style={{
          width: '100%',
          aspectRatio: `${ANCHO} / ${ALTO}`,
          imageRendering: ancho !== null && ancho < ANCHO ? 'auto' : 'pixelated',
          touchAction: 'manipulation',
        }}
      />
    </div>
  )
}
