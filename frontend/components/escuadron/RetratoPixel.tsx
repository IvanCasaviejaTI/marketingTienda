'use client'

import { useEffect, useRef } from 'react'
import { Lienzo } from '@/lib/escuadron/pintor'
import { pintarRetrato } from '@/lib/escuadron/escena'

const LADO = 16

/**
 * La cara de un integrante, de 16×16 pixeles, agrandada sin suavizar (la de
 * la lista y la de la ventana de la conversación). Es decorativa: el nombre
 * va siempre al lado, en texto.
 */
export default function RetratoPixel({ clave, tamano = 40, dormido = false }: { clave: string; tamano?: number; dormido?: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null)

  useEffect(() => {
    const ctx = ref.current?.getContext('2d')
    if (!ctx) return
    const l = new Lienzo(LADO, LADO)
    pintarRetrato(l, clave, dormido)
    const imagen = ctx.createImageData(LADO, LADO)
    imagen.data.set(l.datos)
    ctx.clearRect(0, 0, LADO, LADO)
    ctx.putImageData(imagen, 0, 0)
  }, [clave, dormido])

  return (
    <canvas
      ref={ref}
      width={LADO}
      height={LADO}
      aria-hidden="true"
      className="shrink-0 rounded-lg bg-amber-50 dark:bg-slate-700"
      style={{ width: tamano, height: tamano, imageRendering: 'pixelated' }}
    />
  )
}
