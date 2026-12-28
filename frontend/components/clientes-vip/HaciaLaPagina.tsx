"use client";
// Las herramientas de Clientes VIP que salieron de la pantalla (Días y canal, Selección y Loyalty; Ivan, 28/12/2026:
// vacías o no pedidas) conservan su ruta para que los links guardados, los del mail y los de Valentina no den 404: llevan
// a la herramienta más cercana con su mes y su filtro (lib/clientes-vip/herramientas.ts, FUERA_DE_LA_PANTALLA y
// adondeLleva). Las partes que se mudaron de una herramienta a otra las lleva el marco (MarcoVip, useLinksDeAntes).
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { adondeLleva, linkA, type Herramienta } from "@/lib/clientes-vip/herramientas";

export default function HaciaLaPagina({ h }: { h: Herramienta }) {
  const router = useRouter();
  useEffect(() => {
    const hash = decodeURIComponent(window.location.hash);
    router.replace(adondeLleva(h, hash, window.location.search) ?? linkA(h, window.location.search), { scroll: false });
  }, [h, router]);
  return <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>;
}
