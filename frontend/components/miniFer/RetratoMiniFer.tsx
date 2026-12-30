'use client'

import { useEffect, useRef } from 'react'
import { MINI_FER } from '@/lib/escuadron/arte'
import { pintarRetrato } from '@/lib/escuadron/escena'
import { Lienzo } from '@/lib/escuadron/pintor'

const ANCHO = 16

/**
 * Mini Fer en pixel art, como los personajes de La oficina (lib/escuadron/escena.ts, pintarRetrato): de cuerpo
 * (16×21) arriba de su página, o la cara sola (16×16) al lado de lo que contesta. Agrandada sin suavizar. Es
 * decorativa: el nombre va siempre al lado, en texto.
 */
export default function RetratoMiniFer({ tamano = 40, cuerpo = false, className = '' }: {
  tamano?: number
  cuerpo?: boolean
  className?: string
}) {
  const ref = useRef<HTMLCanvasElement>(null)
  const alto = cuerpo ? 21 : 16

  useEffect(() => {
    const ctx = ref.current?.getContext('2d')
    if (!ctx) return
    const l = new Lienzo(ANCHO, alto)
    pintarRetrato(l, MINI_FER)
    const imagen = ctx.createImageData(ANCHO, alto)
    imagen.data.set(l.datos)
    ctx.clearRect(0, 0, ANCHO, alto)
    ctx.putImageData(imagen, 0, 0)
  }, [alto])

  return (
    <canvas
      ref={ref}
      width={ANCHO}
      height={alto}
      aria-hidden="true"
      className={`shrink-0 ${className}`}
      style={{ width: tamano, height: (tamano * alto) / ANCHO, imageRendering: 'pixelated' }}
    />
  )
}
