"use client";
// Clientes VIP · Qué hacer (22/12/2026): «¿Qué podemos hacer?» entero. Lo que haría Valentina y los clientes con más
// venta expuesta (con su ficha), la predicción del mes o las del grupo del filtro (con «Bajar la lista para
// Salesforce» y «Registrar acción»), el escenario «con acción», los grupos para accionar (bajar la lista, registrar una
// acción, ver las acciones), las oportunidades y los bloques de la etapa 2. Todas las «Estimación» y las notas de lo
// que no se filtra quedan como estaban.
// Etapa 5 (23/12/2026): el cierre del año de la Predicción sale de /escenarios (sin filtro se pide al abrir; con filtro,
// la tarjeta del grupo lleva el link al de todos los VIP, que se pide al abrir su ventana). Si /escenarios falla o el
// servidor es uno de antes, queda el cierre de antes.
// Etapa 6: cada grupo (y el del filtro) suma «Cómo se compone», que abre su ventana; el grupo de los que hoy no
// calificarían se acciona desde Selección › Hoy (así Qué hacer no pide la selección).
import { Loader2 } from "lucide-react";
import { useVip, useAncla } from "@/components/clientes-vip/ProveedorVip";
import { QueHacemos } from "@/components/clientes-vip/Gestion";
import { BloquesQueHacemos } from "@/components/clientes-vip/Explicacion";
import { filtroDelInforme } from "@/lib/clientes-vip/filtro";
import { LinkAlCierre, ResumenDelCierre, usePedidoEscenarios } from "@/components/clientes-vip/CierreDelAnio";

export default function QueHacerVip() {
  const { g, viendo, exp, informe, prediccion, acciones, sucursalesDelMes, setFicha, setRegistrando, setComponiendo, errorGestion, hay } = useVip();
  useAncla(!!g);
  const esc = usePedidoEscenarios(null, !hay);
  const cierre = hay ? <LinkAlCierre />
    : esc.r?.datos ? <ResumenDelCierre e={esc.r.datos} />
    : esc.cargando || esc.r?.espera ? <div className="mt-4 flex justify-center py-3"><Loader2 className="animate-spin text-slate-400" size={18} /></div>
    : undefined;
  if (!g) return errorGestion ? null : <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>;
  return (
    <div className={`transition-opacity ${viendo && !exp.viejo ? "" : "opacity-60"}`} aria-busy={!viendo || exp.viejo}>
      {/* Las listas para Salesforce se bajan con el filtro del informe que se ve (el que mandó el servidor), no con el
          de la URL: mientras llega el de otro filtro, el de antes queda a la vista. */}
      <QueHacemos g={g} informe={informe} prediccion={prediccion} onAbrirCliente={setFicha}
                  filtro={filtroDelInforme(g.filtro)} etapa2={<BloquesQueHacemos v={exp} />}
                  acciones={acciones.datos} sucursales={sucursalesDelMes} cierreDelServidor={cierre}
                  onRegistrar={(grupo, f) => setRegistrando({ ...grupo, mes: g.mes, filtro: f })}
                  onComponer={(grupo, f) => setComponiendo({ ...grupo, mes: g.mes, filtro: f })} />
    </div>
  );
}
