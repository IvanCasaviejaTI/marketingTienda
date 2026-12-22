"use client";
// Clientes VIP · Qué hacer (22/12/2026): «¿Qué podemos hacer?» entero. Lo que haría Valentina y los clientes con más
// venta expuesta (con su ficha), la predicción del mes o las del grupo del filtro (con «Bajar la lista para
// Salesforce» y «Registrar acción»), el escenario «con acción», los grupos para accionar (bajar la lista, registrar una
// acción, ver las acciones), las oportunidades y los bloques de la etapa 2. Todas las «Estimación» y las notas de lo
// que no se filtra quedan como estaban.
import { Loader2 } from "lucide-react";
import { useVip, useAncla } from "@/components/clientes-vip/ProveedorVip";
import { QueHacemos } from "@/components/clientes-vip/Gestion";
import { BloquesQueHacemos } from "@/components/clientes-vip/Explicacion";
import { filtroDelInforme } from "@/lib/clientes-vip/filtro";

export default function QueHacerVip() {
  const { g, viendo, exp, informe, prediccion, acciones, sucursalesDelMes, setFicha, setRegistrando, errorGestion } = useVip();
  useAncla(!!g);
  if (!g) return errorGestion ? null : <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>;
  return (
    <div className={`transition-opacity ${viendo && !exp.viejo ? "" : "opacity-60"}`} aria-busy={!viendo || exp.viejo}>
      {/* Las listas para Salesforce se bajan con el filtro del informe que se ve (el que mandó el servidor), no con el
          de la URL: mientras llega el de otro filtro, el de antes queda a la vista. */}
      <QueHacemos g={g} informe={informe} prediccion={prediccion} onAbrirCliente={setFicha}
                  filtro={filtroDelInforme(g.filtro)} etapa2={<BloquesQueHacemos v={exp} />}
                  acciones={acciones.datos} sucursales={sucursalesDelMes}
                  onRegistrar={(grupo, f) => setRegistrando({ ...grupo, mes: g.mes, filtro: f })} />
    </div>
  );
}
