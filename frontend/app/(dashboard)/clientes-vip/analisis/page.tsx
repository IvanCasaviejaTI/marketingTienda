"use client";
// Clientes VIP · ¿Cómo nos fue? (/clientes-vip/analisis). Vuelve a ser una herramienta con su página (28/12/2026, segunda
// vuelta; Ivan: «quiero que volvamos a tener las cosas divididas en herramientas… reducir el ruido»). A la vista, lo
// principal: la venta contra el año anterior (una fila de indicadores, con el de la tienda), el peso en la tienda y la venta por mes. Lo
// demás, en desplegables cerrados con un renglón de resumen: el margen porcentual, dónde cambió la venta por sucursal y
// por categoría, el canal y, al final, «Todas las sucursales». «¿Qué lo explica?», que hasta el 28/12 era la segunda
// parte de esta página, tiene la suya (/clientes-vip/que-lo-explica): un link viejo con ese ancla lleva ahí (MarcoVip).
import { Loader2 } from "lucide-react";
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import { ComoNosFue, Plegable, TodasLasSucursales } from "@/components/clientes-vip/Gestion";
import { TarjetaDelPeso } from "@/components/clientes-vip/PesoEnLaTienda";
import { pesoDelMes } from "@/lib/clientes-vip/etapa6";
import { numero } from "@/lib/clientes-vip/tipos";

export default function ComoNosFueVip() {
  const { t, g, viendo, tablero, prediccion, hay, abrir, errorGestion, e6 } = useVip();
  useAncla(!!g || !!tablero);

  // La venta de la tienda del mes del informe (y la del mismo mes del año anterior), si está: la fila del total en
  // «La venta contra el año anterior». Con el filtro, con «no se filtra» en el nombre (viene sin cliente). Si un año
  // vino con IVA y el otro sin IVA, no se ponen uno al lado del otro: lo dice.
  const pesoMeses = e6.peso.datos?.meses;
  const delMesDeLaTienda = g ? pesoDelMes(pesoMeses, g.mes) : null;
  const delAnioAnterior = delMesDeLaTienda && g ? pesoDelMes(pesoMeses, g.anterior) : null;
  const otroIva = !!delAnioAnterior && delAnioAnterior.con_iva !== delMesDeLaTienda?.con_iva;
  const tienda = delMesDeLaTienda ? {
    nombre: t(hay ? (delMesDeLaTienda.con_iva ? "clientesVip.etapa6.peso.totalNoSeFiltraConIva" : "clientesVip.etapa6.peso.totalNoSeFiltra")
      : (delMesDeLaTienda.con_iva ? "clientesVip.etapa6.peso.totalConIva" : "clientesVip.etapa6.peso.total")),
    ahora: delMesDeLaTienda.venta_tienda, antes: otroIva ? null : delAnioAnterior?.venta_tienda ?? null,
    variacion: otroIva ? null : delMesDeLaTienda.tienda_var_pct,
    sinComparar: otroIva ? t("clientesVip.etapa6.peso.sinComparar") : null,
  } : null;

  if (!g) return errorGestion ? null : <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>;
  return (
    <div className={`transition-opacity ${viendo ? "" : "opacity-60"}`} aria-busy={!viendo}>
      {/* La venta esperada (el tramo punteado) es la de todos los VIP: con el filtro no va. */}
      <ComoNosFue g={g} tituloOculto onVerSucursales={() => abrir("detalle-sucursales")}
                  esperada={g.filtro ? null : prediccion.suya?.venta ? prediccion.suya : prediccion.rapida}
                  peso={<TarjetaDelPeso g={g} />} tienda={tienda}
                  abajo={(
                    <Plegable plano id="detalle-sucursales" titulo={t("clientesVip.pagina.sucursales")}
                              resumen={g.no_se_puede?.sucursales ? t("clientesVip.pagina.noSeFiltran") : t("clientesVip.pagina.sucursalesN", { n: numero(g.sucursales.length) })}>
                      <TodasLasSucursales g={g} />
                    </Plegable>
                  )} />
    </div>
  );
}
