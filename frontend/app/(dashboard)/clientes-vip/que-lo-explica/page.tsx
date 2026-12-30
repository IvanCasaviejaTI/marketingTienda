"use client";
// Clientes VIP · ¿Qué lo explica? (/clientes-vip/que-lo-explica): herramienta nueva del 28/12/2026 (segunda vuelta). Era
// la segunda parte de Análisis y después una parte de la página única; Ivan: «quiero que volvamos a tener las cosas
// divididas en herramientas». A la vista, lo principal: la descomposición de la variación (clientes × compras × gasto) y
// el aporte de cada categoría (barras que salen de un cero común; cada categoría se abre, con animación, en sus
// subcategorías y cada una en sus artículos). Cerrados, con su renglón: los artículos
// que empezaron y dejaron de comprarse y la venta por tipo de cliente. La etapa 2 (productos y subcategorías) se pide al
// abrir esta herramienta o el Resumen, y queda (ProveedorVip, USAN_LA_EXPLICACION).
// Ecosistema, etapa 3 (30/12/2026, pizarra #59): debajo de la descomposición, «Las acciones del mes»: el cruce de las
// acciones del mes con la venta VIP en frases, cada una con su número y de dónde sale (AccionesDelMes).
import { Loader2 } from "lucide-react";
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import { QueLoExplica } from "@/components/clientes-vip/Gestion";
import { BloquesQueLoExplica, TiposPorLoQueCompran } from "@/components/clientes-vip/Explicacion";
import AccionesDelMes from "@/components/clientes-vip/AccionesDelMes";

export default function QueLoExplicaVip() {
  const { g, viendo, exp, tablero, errorGestion, filtro } = useVip();
  useAncla(!!g || !!tablero);

  if (!g) return errorGestion ? null : <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>;
  return (
    <div className={`transition-opacity ${viendo && !exp.viejo ? "" : "opacity-60"}`} aria-busy={!viendo || exp.viejo}>
      <QueLoExplica g={g} tituloOculto etapa2={<BloquesQueLoExplica v={exp} />} porTipo={<TiposPorLoQueCompran v={exp} />}
                    acciones={<AccionesDelMes mes={g.mes} filtro={filtro} />} />
    </div>
  );
}
