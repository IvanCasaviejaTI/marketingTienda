"use client";
// Clientes VIP · Clientes (22/12/2026): uno por uno. Los clientes con más venta expuesta (los 10 primeros, con
// «Estimación») y la lista completa (búsqueda, orden, mes, páginas, quintil y canal; «ver todos» con el filtro).
// Tocar un cliente (o su número, con el teclado) abre su ficha. Acá aterriza Valentina cuando filtra: el filtro y el
// mes en la URL, y la búsqueda y el orden que pidió en la lista. La lista guarda sus respuestas en el proveedor: al
// volver no pide de nuevo.
import { useVip, useAncla } from "@/components/clientes-vip/ProveedorVip";
import ListaClientes from "@/components/clientes-vip/ListaClientes";
import { CAJA } from "@/components/clientes-vip/Piezas";
import { Estimacion, Seccion, TablaDeExpuestos } from "@/components/clientes-vip/Gestion";
import SinInforme from "@/components/clientes-vip/SinInforme";

export default function ClientesVipLista() {
  const { t, g, filtro, hay, mes, sacarFiltro, setFicha } = useVip();
  useAncla(true);
  return (
    <div className="space-y-10">
      <Seccion id="expuestos" titulo={t("clientesVip.herramientas.clientes.expuestos")}
               frase={g?.expuestos.length ? t("clientesVip.herramientas.clientes.expuestosFrase", { n: Math.min(10, g.expuestos.length) }) : undefined}>
        <div className={`${CAJA} p-5`}>
          <div className="mb-3 flex items-start justify-between gap-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">{t("clientesVip.herramientas.clientes.expuestosNota")}</p>
            <Estimacion />
          </div>
          {!g ? <SinInforme />
            : g.expuestos.length
            ? <TablaDeExpuestos filas={g.expuestos} onAbrir={setFicha} primeros={10} />
            : <p className="text-sm text-slate-500">{t("clientesVip.herramientas.clientes.sinProbabilidad")}</p>}
        </div>
      </Seccion>
      <div id="lista" className="scroll-mt-20">
        <ListaClientes filtro={filtro} onSacarFiltro={hay ? sacarFiltro : undefined} mes={mes} onAbrir={setFicha} />
      </div>
    </div>
  );
}
