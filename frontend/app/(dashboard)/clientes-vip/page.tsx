"use client";
// Clientes VIP: la entrada (22/12/2026). El informe del mes para la gerencia (Emilia, con el OK de Ivan, 20/12/2026)
// arranca acá con el Resumen de la etapa 1 (el titular, los cuatro indicadores y las tres respuestas), y abajo las
// herramientas, cada una con para qué sirve y una línea con lo que ya llegó (sin pedir nada nuevo). Cada «Ver el
// detalle» lleva a su herramienta. Lo que se comparte (el filtro, el mes, lo que se pidió, las ventanas) está en el
// layout: ver components/clientes-vip/ProveedorVip.tsx y MarcoVip.tsx.
//
// Los links de antes con ancla (#acciones, #perfil, #comparar, #detalle-clientes…) siguen andando: llevan a la
// herramienta que corresponde, con su mes y su filtro (lib/clientes-vip/herramientas.ts, deAnclaVieja).
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { HERRAMIENTAS, deAnclaVieja, lineasDeEstado } from "@/lib/clientes-vip/herramientas";
import EnlaceVip from "@/components/clientes-vip/EnlaceVip";
import { Resumen } from "@/components/clientes-vip/Gestion";
import { useVip } from "@/components/clientes-vip/ProveedorVip";

export default function ResumenVip() {
  const v = useVip();
  const { g, viendo, t, idioma } = v;
  const router = useRouter();

  useEffect(() => {
    const destino = deAnclaVieja(window.location.hash, window.location.search);
    if (destino) router.replace(destino, { scroll: false });
  }, [router]);

  const lineas = lineasDeEstado(t, idioma, {
    gestion: g, acciones: v.acciones.datos, tablero: v.tablero, grupo: v.infoDelGrupo, hayFiltro: v.hay,
  });

  return (
    <div className="space-y-10">
      {!g && !v.errorGestion && <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}
      {g && (
        <div className={`transition-opacity ${viendo ? "" : "opacity-60"}`} aria-busy={!viendo}>
          <Resumen g={g} />
        </div>
      )}

      <section aria-labelledby="vip-herramientas-titulo" className="space-y-4">
        <div>
          <h2 id="vip-herramientas-titulo" className="text-lg font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.herramientas.titulo")}</h2>
          <p className="mt-1 max-w-4xl text-sm leading-relaxed text-slate-600 dark:text-slate-300">{t("clientesVip.herramientas.frase")}</p>
        </div>
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {HERRAMIENTAS.filter((h) => h !== "resumen").map((h) => {
            const linea = lineas[h as Exclude<typeof h, "resumen">];
            return (
              <li key={h} className="min-w-0">
                <EnlaceVip a={h}
                           className="flex h-full min-h-[44px] flex-col rounded-md border border-slate-200 bg-white p-4 transition-colors hover:border-slate-300 hover:bg-slate-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#2a78d6] dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700 dark:hover:bg-slate-800/60">
                  <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">{t(`clientesVip.herramientas.nombre.${h}`)}</span>
                  <span className="mt-1 text-sm leading-relaxed text-slate-600 dark:text-slate-300">{t(`clientesVip.herramientas.paraQue.${h}`)}</span>
                  {linea && <span className="mt-auto pt-3 text-xs tabular-nums text-slate-500 dark:text-slate-400">{linea}</span>}
                </EnlaceVip>
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
