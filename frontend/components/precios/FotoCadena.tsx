"use client";
// La foto de un producto en otra cadena (productos relacionados, 03/12/2026).
// La página solo deja ver directo las fotos de Tienda Inglesa (img-src en
// next.config.mjs), así que la de las otras cadenas la trae el servidor ya
// achicada (GET /relacionados/foto) y se muestra como blob:. Cada foto se
// pide una sola vez por página.
import { useEffect, useState } from "react";
import { ImageOff } from "lucide-react";
import { relacionadosApi } from "@/lib/api";

const pedidas = new Map<string, Promise<string | null>>();

function urlDe(link: string): Promise<string | null> {
  let p = pedidas.get(link);
  if (!p) {
    p = relacionadosApi.foto(link)
      .then(({ data }) => URL.createObjectURL(data))
      .catch(() => null);
    pedidas.set(link, p);
  }
  return p;
}

export default function FotoCadena({ src, alt, className = "w-10 h-10" }: { src: string | null | undefined; alt: string; className?: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [rota, setRota] = useState(false);

  useEffect(() => {
    let vivo = true;
    setUrl(null);
    setRota(false);
    // Las de Tienda Inglesa se ven directo; las demás, por el servidor.
    if (!src) return;
    if (src.startsWith("https://prod-resize.tiendainglesa.com.uy/")) {
      setUrl(src);
      return;
    }
    urlDe(src).then((u) => {
      if (!vivo) return;
      if (u) setUrl(u);
      else setRota(true);
    });
    return () => { vivo = false; };
  }, [src]);

  if (!src || rota) {
    return (
      <div className={`${className} shrink-0 rounded-lg bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-slate-400`}>
        <ImageOff size={14} />
      </div>
    );
  }
  return (
    <div className={`${className} shrink-0 rounded-lg bg-white border border-slate-100 dark:border-slate-800 overflow-hidden flex items-center justify-center`}>
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={url} alt={alt} loading="lazy" decoding="async" onError={() => setRota(true)} className="w-full h-full object-contain" />
      ) : (
        <div className="w-full h-full animate-pulse bg-slate-100 dark:bg-slate-800" />
      )}
    </div>
  );
}
