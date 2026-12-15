'use client'

import { useEffect, useRef, useState } from 'react'
import { ImageOff } from 'lucide-react'
import { miCompetenciaApi } from '@/lib/api'

/**
 * Las imágenes de las cadenas no se pueden pedir directo (la política de
 * seguridad del sitio no las deja): el servidor guarda el banner de cada
 * campaña y acá se pide como archivo, recién cuando la tarjeta aparece en
 * pantalla. Lo ya pedido queda guardado mientras la página esté abierta.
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

export default function BannerDeCampana({ huella, alt }: { huella: string; alt: string }) {
  const caja = useRef<HTMLDivElement>(null)
  const [url, setUrl] = useState<string | null>(null)
  const [fallo, setFallo] = useState(false)

  useEffect(() => {
    const el = caja.current
    if (!el) return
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

  return (
    <div ref={caja} className="flex min-h-[96px] items-center justify-center overflow-hidden bg-slate-100 dark:bg-slate-800">
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={url} alt={alt} className="max-h-56 w-full object-contain" />
      ) : fallo ? (
        <ImageOff size={20} className="text-slate-400" aria-hidden />
      ) : (
        <div aria-hidden className="h-24 w-full animate-pulse bg-slate-200/70 motion-reduce:animate-none dark:bg-slate-700/60" />
      )}
    </div>
  )
}
