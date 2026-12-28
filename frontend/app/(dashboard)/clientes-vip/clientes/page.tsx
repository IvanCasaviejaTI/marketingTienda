"use client";
// Clientes VIP · Clientes (/clientes-vip/clientes). Vuelve a ser una herramienta con su página (28/12/2026, segunda
// vuelta): los clientes con más venta expuesta, la lista completa (con la búsqueda, el orden y la ficha de cada uno) y,
// arriba, buscar a un cliente por su documento (pedido de Fidelidad, punto 4: abre su ficha; también está en el filtro
// general, al abrirlo). La búsqueda, el orden y la página de la lista viven en el proveedor: al ir y volver se ve lo
// mismo sin pedir de nuevo. Valentina, cuando filtra, lleva acá (a #lista).
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import ListaClientes from "@/components/clientes-vip/ListaClientes";
import BuscarPorDocumento from "@/components/clientes-vip/BuscarPorDocumento";
import { CAJA } from "@/components/clientes-vip/Piezas";
import { Tarjeta, TablaDeExpuestos } from "@/components/clientes-vip/Gestion";
import SinInforme from "@/components/clientes-vip/SinInforme";

export default function ClientesVipLista() {
  const { t, g, tablero, filtro, hay, mes, sacarFiltro, setFicha } = useVip();
  useAncla(!!g || !!tablero);
  if (!tablero?.ultimo_mes) return null;
  return (
    <div className="space-y-4">
      {/* Un cliente por su documento: abre su ficha, con todo lo suyo mes a mes. */}
      <section aria-label={t("clientesVip.documento.etiqueta")} className={`${CAJA} flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3`}>
        <p className="text-sm font-medium text-slate-700 dark:text-slate-200">{t("clientesVip.documento.etiqueta")}</p>
        <BuscarPorDocumento onEncontrado={setFicha} id="clientes-documento" />
      </section>

      <Tarjeta id="expuestos" estimacion titulo={t("clientesVip.herramientas.clientes.expuestos")} sub={t("clientesVip.herramientas.clientes.expuestosNota")}>
        {!g ? <SinInforme />
          : g.expuestos.length
          ? <TablaDeExpuestos filas={g.expuestos} onAbrir={setFicha} primeros={10} />
          : <p className="text-sm text-slate-500 dark:text-slate-400">{t("clientesVip.herramientas.clientes.sinProbabilidad")}</p>}
      </Tarjeta>

      <div id="lista" className="scroll-mt-20">
        <ListaClientes filtro={filtro} onSacarFiltro={hay ? sacarFiltro : undefined} mes={mes} onAbrir={setFicha} />
      </div>
    </div>
  );
}
