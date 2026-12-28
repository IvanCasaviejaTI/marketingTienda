"use client";
// Clientes VIP · Clientes (/clientes-vip/clientes). Vuelve a ser una herramienta con su página (28/12/2026, segunda
// vuelta): los clientes con más venta expuesta, la lista completa (con la búsqueda, el orden y la ficha de cada uno) y,
// arriba, buscar a un cliente por su documento (pedido de Fidelidad, punto 4: abre su ficha; también está en el filtro
// general, al abrirlo). La búsqueda, el orden y la página de la lista viven en el proveedor: al ir y volver se ve lo
// mismo sin pedir de nuevo. Valentina, cuando filtra, lleva acá (a #lista).
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import ListaClientes from "@/components/clientes-vip/ListaClientes";
import BuscarPorDocumento from "@/components/clientes-vip/BuscarPorDocumento";
import NumerosDeClientes from "@/components/clientes-vip/NumerosDeClientes";
import { CAJA } from "@/components/clientes-vip/Piezas";
import { Estimacion, TarjetasDeExpuestos } from "@/components/clientes-vip/Gestion";
import { EncabezadoDeSeccion } from "@/components/clientes-vip/Tablero";
import SinInforme from "@/components/clientes-vip/SinInforme";

// Estética de tablero (28/12/2026, tercera vuelta; Ivan: «¿por qué tiene que ser todo en lista? ¿no podemos crear
// cuadros con datos generalizados?»): arriba, los indicadores generales (cuántos clientes, la venta expuesta, los de alto
// riesgo y cuántos hay en cada estado: tocar un estado filtra la lista); después, los clientes con más venta expuesta,
// en tarjetas (con «Ver los N», la tabla); y la lista completa, que sigue siendo una tabla (es lo correcto para buscar y
// ordenar) con chips de color en el estado y la barra de riesgo.
export default function ClientesVipLista() {
  const { t, g, tablero, filtro, hay, mes, sacarFiltro, setFicha } = useVip();
  useAncla(!!g || !!tablero);
  if (!tablero?.ultimo_mes) return null;
  return (
    <div className="space-y-7">
      <section aria-labelledby="clientes-en-numeros" className="space-y-3">
        <EncabezadoDeSeccion id="clientes-en-numeros" titulo={t("clientesVip.tablero.clientes.titulo")} />
        <NumerosDeClientes />
      </section>

      <section id="expuestos" aria-labelledby="expuestos-titulo" className="scroll-mt-20 space-y-3">
        <EncabezadoDeSeccion id="expuestos-titulo" titulo={t("clientesVip.herramientas.clientes.expuestos")} derecha={<Estimacion />}
                             sub={t("clientesVip.herramientas.clientes.expuestosNota")} etiquetaDeAyuda={t("clientesVip.pagina.queMuestra")} />
        {!g ? <div className={`${CAJA} p-5`}><SinInforme /></div>
          : g.expuestos.length
          ? <TarjetasDeExpuestos filas={g.expuestos} onAbrir={setFicha} alto={g.definiciones.riesgo_alto} primeros={10} />
          : <p className={`${CAJA} p-5 text-sm text-slate-600 dark:text-slate-300`}>{t("clientesVip.herramientas.clientes.sinProbabilidad")}</p>}
      </section>

      <section aria-labelledby="clientes-buscar" className="space-y-3">
        <EncabezadoDeSeccion id="clientes-buscar" titulo={t("clientesVip.tablero.clientes.buscar")} />
        {/* Un cliente por su documento: abre su ficha, con todo lo suyo mes a mes. */}
        <div role="group" aria-label={t("clientesVip.documento.etiqueta")} className={`${CAJA} flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3`}>
          <p className="text-sm font-medium text-slate-700 dark:text-slate-200">{t("clientesVip.documento.etiqueta")}</p>
          <BuscarPorDocumento onEncontrado={setFicha} id="clientes-documento" />
        </div>
        <div id="lista" className="scroll-mt-20">
          <ListaClientes filtro={filtro} onSacarFiltro={hay ? sacarFiltro : undefined} mes={mes} onAbrir={setFicha} />
        </div>
      </section>
    </div>
  );
}
