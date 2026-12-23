"use client";
// Clientes VIP: la entrada (22/12/2026). El informe del mes para la gerencia (Emilia, con el OK de Ivan, 20/12/2026)
// arranca acá con el Resumen de la etapa 1 (el titular, los cuatro indicadores y las tres respuestas), y abajo las
// herramientas, cada una con su color, su ícono, para qué sirve y el número que importa con lo que ya llegó (sin pedir
// nada nuevo: components/clientes-vip/GrillaDeHerramientas.tsx). Cada «Ver el detalle» lleva a su herramienta. Lo que
// se comparte (el filtro, el mes, lo que se pidió, las ventanas) está en el layout: ver
// components/clientes-vip/ProveedorVip.tsx y MarcoVip.tsx.
//
// Etapa 6: el cuarto indicador es el peso de los VIP en la tienda (el mismo pedido que Análisis) y la grilla suma
// Selección y Loyalty; su línea de estado sale solo si lo de esa herramienta ya llegó (la entrada no lo pide).
//
// Los links de antes con ancla (#acciones, #perfil, #comparar, #detalle-clientes…) siguen andando: llevan a la
// herramienta que corresponde, con su mes y su filtro (lib/clientes-vip/herramientas.ts, deAnclaVieja).
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { deAnclaVieja } from "@/lib/clientes-vip/herramientas";
import GrillaDeHerramientas from "@/components/clientes-vip/GrillaDeHerramientas";
import { Resumen } from "@/components/clientes-vip/Gestion";
import { IndicadorDelPeso } from "@/components/clientes-vip/PesoEnLaTienda";
import { useVip } from "@/components/clientes-vip/ProveedorVip";

export default function ResumenVip() {
  const v = useVip();
  const { g, viendo, t } = v;
  const router = useRouter();

  useEffect(() => {
    const destino = deAnclaVieja(window.location.hash, window.location.search);
    if (destino) router.replace(destino, { scroll: false });
  }, [router]);

  return (
    <div className="space-y-10">
      {!g && !v.errorGestion && <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}
      {g && (
        <div className={`transition-opacity ${viendo ? "" : "opacity-60"}`} aria-busy={!viendo}>
          <Resumen g={g} peso={<IndicadorDelPeso g={g} />} />
        </div>
      )}

      <section aria-labelledby="vip-herramientas-titulo" className="space-y-4">
        <div>
          <h2 id="vip-herramientas-titulo" className="text-lg font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.herramientas.titulo")}</h2>
          <p className="mt-1 max-w-4xl text-sm leading-relaxed text-slate-600 dark:text-slate-300">{t("clientesVip.herramientas.frase")}</p>
        </div>
        <GrillaDeHerramientas />
      </section>
    </div>
  );
}
