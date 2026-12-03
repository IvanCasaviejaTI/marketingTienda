"use client";
// La foto de un producto en otra cadena (productos relacionados, 03/12/2026).
// La página solo deja ver directo las fotos de Tienda Inglesa (img-src en
// next.config.mjs), así que la de las otras cadenas la trae el servidor ya
// achicada (GET /relacionados/foto) y se muestra como blob:. Cada foto se
// pide una sola vez por página.
//
// Se pide recién cuando la tarjeta aparece en pantalla, de a CUATRO por vez
// (Ivan, 03/12/2026: con el piloto de 1.432 tarjetas se pedían todas juntas
// al abrir la pestaña; el servidor cortaba a las 120 por minuto, las demás
// quedaban sin foto para siempre y la página se trababa, más con una
// conexión lenta). Si el servidor contesta «demasiados pedidos» (429), se
// espera y se vuelve a probar en vez de dejarla sin foto.
import { useEffect, useRef, useState } from "react";
import { ImageOff, Loader2 } from "lucide-react";
import { relacionadosApi } from "@/lib/api";

const A_LA_VEZ = 4;
const INTENTOS = 3;
const pedidas = new Map<string, Promise<string | null>>();
const enEspera: (() => void)[] = [];
let corriendo = 0;

/** Corre `pedir` cuando hay lugar (como mucho A_LA_VEZ pedidos juntos). */
function enFila<T>(pedir: () => Promise<T>): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const correr = () => {
      corriendo++;
      pedir().then(resolve, reject).finally(() => {
        corriendo--;
        enEspera.shift()?.();
      });
    };
    if (corriendo < A_LA_VEZ) correr();
    else enEspera.push(correr);
  });
}

const esperar = (ms: number) => new Promise((r) => setTimeout(r, ms));

async function bajar(link: string): Promise<string | null> {
  for (let intento = 1; intento <= INTENTOS; intento++) {
    try {
      const { data } = await enFila(() => relacionadosApi.foto(link));
      return URL.createObjectURL(data);
    } catch (e) {
      const estado = (e as { response?: { status?: number } })?.response?.status;
      if (estado !== 429 || intento === INTENTOS) return null;
      await esperar(4000 * intento);
    }
  }
  return null;
}

function urlDe(link: string): Promise<string | null> {
  let p = pedidas.get(link);
  if (!p) {
    p = bajar(link).then((u) => {
      // La que no se pudo traer no queda «sin foto» para siempre: se vuelve a
      // probar la próxima vez que aparezca.
      if (!u) pedidas.delete(link);
      return u;
    });
    pedidas.set(link, p);
  }
  return p;
}

export default function FotoCadena({ src, alt, className = "w-10 h-10" }: { src: string | null | undefined; alt: string; className?: string }) {
  const [url, setUrl] = useState<string | null>(null);
  const [rota, setRota] = useState(false);
  const [aLaVista, setALaVista] = useState(false);
  const caja = useRef<HTMLDivElement>(null);

  // Recién cuando la tarjeta está por aparecer en pantalla.
  useEffect(() => {
    const el = caja.current;
    if (aLaVista || !el) return;
    if (typeof IntersectionObserver === "undefined") {
      setALaVista(true);
      return;
    }
    const mirador = new IntersectionObserver((entradas) => {
      if (entradas.some((e) => e.isIntersecting)) {
        setALaVista(true);
        mirador.disconnect();
      }
    }, { rootMargin: "300px" });
    mirador.observe(el);
    return () => mirador.disconnect();
  }, [aLaVista]);

  useEffect(() => {
    let vivo = true;
    setUrl(null);
    setRota(false);
    // Las de Tienda Inglesa se ven directo; las demás, por el servidor.
    if (!src || !aLaVista) return;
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
  }, [src, aLaVista]);

  if (!src || rota) {
    return (
      <div className={`${className} shrink-0 rounded-lg bg-slate-100 dark:bg-slate-800 flex items-center justify-center text-slate-400`}>
        <ImageOff size={14} />
      </div>
    );
  }
  return (
    <div ref={caja} className={`${className} shrink-0 rounded-lg bg-white border border-slate-100 dark:border-slate-800 overflow-hidden flex items-center justify-center`}>
      {url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={url} alt={alt} loading="lazy" decoding="async" onError={() => setRota(true)} className="w-full h-full object-contain" />
      ) : (
        // Mientras llega, la ruedita va en la foto (Ivan, 03/12/2026: antes
        // giraba en el precio y parecía que el precio se volvía a cargar).
        <div className="w-full h-full bg-slate-50 dark:bg-slate-800 flex items-center justify-center text-slate-300 dark:text-slate-600">
          <Loader2 size={16} className="animate-spin" />
        </div>
      )}
    </div>
  );
}
