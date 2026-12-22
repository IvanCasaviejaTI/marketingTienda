"use client";
// Clientes VIP · Clientes (22/12/2026): uno por uno. Los clientes con más venta expuesta (los 10 primeros, con
// «Estimación») y la lista completa (búsqueda, orden, mes, páginas, quintil y canal; «ver todos» con el filtro).
// Tocar un cliente abre su ficha. Acá aterriza Valentina cuando filtra: el filtro y el mes en la URL, y la búsqueda y
// el orden que pidió en la lista. La lista guarda sus respuestas en el proveedor: al volver no pide de nuevo.
import { useVip, useAncla } from "@/components/clientes-vip/ProveedorVip";
import ListaClientes from "@/components/clientes-vip/ListaClientes";
import { CAJA } from "@/components/clientes-vip/Piezas";
import { Estimacion, Seccion, TablaDeExpuestos } from "@/components/clientes-vip/Gestion";

export default function ClientesVipLista() {
  const { g, filtro, hay, mes, sacarFiltro, setFicha, errorGestion } = useVip();
  useAncla(true);
  return (
    <div className="space-y-10">
      <Seccion id="expuestos" titulo="Clientes con más venta expuesta"
               frase={g?.expuestos.length ? `Los ${Math.min(10, g.expuestos.length)} primeros; la lista completa, abajo.` : undefined}>
        <div className={`${CAJA} p-5`}>
          <div className="mb-3 flex items-start justify-between gap-3">
            <p className="text-xs text-slate-500 dark:text-slate-400">Lo que compran por trimestre × su probabilidad de abandono. Tocá un número de cliente para ver su ficha.</p>
            <Estimacion />
          </div>
          {!g ? (
            <p className="text-sm text-slate-500 dark:text-slate-400">
              {errorGestion ? "Sale del informe del mes, que no se pudo armar." : "Armando el informe del mes…"}
            </p>
          ) : g.expuestos.length
            ? <TablaDeExpuestos filas={g.expuestos} onAbrir={setFicha} primeros={10} />
            : <p className="text-sm text-slate-500">Falta que Valentina publique la probabilidad de abandono de cada cliente.</p>}
        </div>
      </Seccion>
      <div id="lista" className="scroll-mt-20">
        <ListaClientes filtro={filtro} onSacarFiltro={hay ? sacarFiltro : undefined} mes={mes} onAbrir={setFicha} />
      </div>
    </div>
  );
}
