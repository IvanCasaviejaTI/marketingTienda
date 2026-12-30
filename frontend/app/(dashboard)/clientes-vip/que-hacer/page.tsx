"use client";
// Clientes VIP · ¿Qué podemos hacer? (/clientes-vip/que-hacer). Vuelve a ser una herramienta con su página (28/12/2026,
// segunda vuelta). A la vista, lo principal: los grupos para accionar, cada uno en su tarjeta (tercera vuelta: el acento
// de color dice el tipo; los clientes y la venta en juego, en grande), con «Bajar lista» y «Registrar acción»
// (queda en Acciones, con su grupo de control). Cerrados, con su renglón: «Qué haría» (lo de Valentina), la
// predicción y las oportunidades de crecimiento y recuperación. Desde el 30/12/2026, arriba de todo, las alertas de cada
// cliente contra su propia historia: cuántos, cuánta plata, qué cambió y dónde se pierde más.
import { Loader2 } from "lucide-react";
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import { QueHacemos } from "@/components/clientes-vip/Gestion";
import { DetalleDeAlertas, PanoramaDeAlertas } from "@/components/clientes-vip/Alertas";
import { filtroDelInforme } from "@/lib/clientes-vip/filtro";

export default function QueHacerVip() {
  const { alertas, verAlerta, g, viendo, tablero, informe, prediccion, sucursalesDelMes, setFicha, setRegistrando, errorGestion } = useVip();
  useAncla(!!g || !!tablero);

  if (!g) return errorGestion ? null : <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>;
  return (
    <div className={`transition-opacity ${viendo ? "" : "opacity-60"}`} aria-busy={!viendo}>
      {/* Las listas para Salesforce se bajan con el filtro del informe que se ve (el que mandó el servidor), no con el de
          la URL: mientras llega el de otro filtro, el de antes queda a la vista. */}
      <QueHacemos g={g} tituloOculto alertas={alertas.datos} onVerAlerta={verAlerta} panorama={<PanoramaDeAlertas />} detalle={<DetalleDeAlertas />} informe={informe} prediccion={prediccion} onAbrirCliente={setFicha}
                  filtro={filtroDelInforme(g.filtro)} sucursales={sucursalesDelMes}
                  onRegistrar={(grupo, f) => setRegistrando({ ...grupo, mes: g.mes, filtro: f })} />
    </div>
  );
}
