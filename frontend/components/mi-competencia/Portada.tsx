'use client'

import { useEffect, useRef, useState } from 'react'
import { miCompetenciaApi } from '@/lib/api'
import { cifraDe, tonoDe } from '@/lib/mi-competencia'

/**
 * Lo que se ve arriba de una campaña: su banner o, si no tiene (las bases de
 * un sorteo, una cinta) o no se pudo traer, una portada con la cadena y la
 * cifra de la promo («40%», «2x1», «Sorteo»).
 *
 * Las imágenes de las cadenas no se pueden pedir directo (la política de
 * seguridad del sitio no las deja): el servidor guarda el banner de cada
 * campaña y acá se pide como archivo, recién cuando la tarjeta aparece en
 * pantalla. Lo ya pedido queda guardado mientras la página esté abierta, así
 * que al abrir la tarjeta grande ya está.
 */
const yaPedidos = new Map<string, Promise<string | null>>()

function pedir(huella: string): Promise<string | null> {
  let p = yaPedidos.get(huella)
  if (!p) {
    p = miCompetenciaApi.banner(huella).then(r => URL.createObjectURL(r.data)).catch(() => null)
    yaPedidos.set(huella, p)
  }
  return p
}

export default function Portada({ huella, cadena, textos, alt, grande = false }: {
  huella: string | null
  cadena: string
  /** La promo y su tipo: de ahí sale la cifra de la portada dibujada. */
  textos: string[]
  alt: string
  /** La de la tarjeta abierta: más alta y con la letra más grande. */
  grande?: boolean
}) {
  const caja = useRef<HTMLDivElement>(null)
  const [url, setUrl] = useState<string | null>(null)
  const [fallo, setFallo] = useState(false)

  useEffect(() => {
    const el = caja.current
    if (!huella || !el) return
    let vale = true
    const traer = () => pedir(huella).then(u => { if (!vale) return; if (u) setUrl(u); else setFallo(true) })
    if (typeof IntersectionObserver === 'undefined') {
      traer()
      return () => { vale = false }
    }
    const mirador = new IntersectionObserver(entradas => {
      if (entradas.some(e => e.isIntersecting)) {
        mirador.disconnect()
        traer()
      }
    }, { rootMargin: '300px' })
    mirador.observe(el)
    return () => { vale = false; mirador.disconnect() }
  }, [huella])

  if (!huella || fallo) {
    const cifra = cifraDe(...textos)
    return (
      <div role="img" aria-label={alt}
        className={`flex flex-col justify-between ${grande ? 'p-6' : 'p-3'} aspect-[16/9] w-full ${tonoDe(cadena)}`}>
        <span className={`font-semibold opacity-75 ${grande ? 'text-base' : 'text-xs'}`}>{cifra ? cadena : ''}</span>
        <span className={`font-bold leading-none tracking-tight ${grande ? 'text-6xl' : 'text-3xl'}`}>{cifra ?? cadena}</span>
      </div>
    )
  }

  return (
    <div ref={caja} className={`relative overflow-hidden bg-slate-100 dark:bg-slate-800 aspect-[16/9] w-full`}>
      {url ? (
        <>
          {/* El mismo banner, borroso, llena el fondo: los banners son muy anchos y sin esto quedaban franjas grises. */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={url} alt="" aria-hidden className="absolute inset-0 h-full w-full scale-110 object-cover opacity-60 blur-xl" />
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={url} alt={alt} className="relative h-full w-full object-contain" />
        </>
      ) : (
        <div aria-hidden className="h-full w-full animate-pulse bg-slate-200/70 motion-reduce:animate-none dark:bg-slate-700/60" />
      )}
    </div>
  )
}
