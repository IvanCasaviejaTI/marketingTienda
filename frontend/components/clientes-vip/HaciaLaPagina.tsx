"use client";
// Clientes VIP es una sola página desde el 28/12/2026 (lib/clientes-vip/herramientas.ts, ANCLA_DE). Las sub-rutas de
// antes (/clientes-vip/analisis, /clientes-vip/clientes…) siguen existiendo para que los links guardados, los del mail
// y los de Valentina no den 404: llevan a /clientes-vip con su mes y su filtro, a la parte que le toca. Si el link
// traía un ancla, se respeta (traducida si es de una parte que ya no está).
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { ANCLAS_VIEJAS, linkA, type Herramienta } from "@/lib/clientes-vip/herramientas";

export default function HaciaLaPagina({ h }: { h: Herramienta }) {
  const router = useRouter();
  useEffect(() => {
    const hash = decodeURIComponent(window.location.hash.slice(1));
    const vieja = hash ? ANCLAS_VIEJAS[hash] : undefined;
    const ancla = vieja ? vieja.ancla : hash || null;
    router.replace(linkA(h, window.location.search, ancla), { scroll: false });
  }, [h, router]);
  return <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>;
}
