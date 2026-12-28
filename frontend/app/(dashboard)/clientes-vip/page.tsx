"use client";
// Clientes VIP: la página única (28/12/2026). Fidelidad pidió «Ajustes al informe de clientes VIP» (22/12) e Ivan: «nos
// piden volver a la anterior vista que tenía el estudio… todo lo de análisis debería aparecer junto en la misma
// página». Es la vista del 22/12 (un informe largo, de arriba abajo) con los ajustes del pedido:
//
//   Resumen → ¿Cómo nos fue? → ¿Qué lo explica? → ¿Qué podemos hacer? → Oportunidades → Perfil → Detalle
//
// - Detalle: solo Todas las sucursales, Clientes con más venta expuesta y Calidad de los datos (punto 5).
// - Fuera de la pantalla (el código queda): Días y canal, Selección, Loyalty y Salesforce (Ivan, 28/12: vacías o no
//   pedidas), Acciones (punto 13), «Margen: ¿por qué cambió?» (6), Eventos comerciales (7), «Clientes, visitas y gasto
//   por categoría» (8), las categorías que dejaron y descubrieron (9), «Lo que casi todos compran» (10), el gasto fuera
//   de la tienda (11), «Qué sumó y qué restó: artículos» (12), «Cómo se mueven», el cierre del año por escenarios y los
//   microsegmentos.
//
// Lo que se comparte (el filtro, el mes, lo pedido, las ventanas y Valentina) sigue en el layout (ProveedorVip y
// MarcoVip). Las sub-rutas de antes llevan a su parte de esta página (components/clientes-vip/HaciaLaPagina.tsx).
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";
import { deAnclaVieja } from "@/lib/clientes-vip/herramientas";
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import { CAJA } from "@/components/clientes-vip/Piezas";
import {
  ComoNosFue, Desplegable, Estimacion, PanelDeCalidad, QueHacemos, QueLoExplica, Resumen, Seccion, TablaDeExpuestos,
  TodasLasSucursales,
} from "@/components/clientes-vip/Gestion";
import { BloquesQueLoExplica, CalidadEtapa2, TiposPorLoQueCompran } from "@/components/clientes-vip/Explicacion";
import { IndicadorDelPeso, TarjetaDelPeso } from "@/components/clientes-vip/PesoEnLaTienda";
import Oportunidades from "@/components/clientes-vip/Oportunidades";
import Perfil from "@/components/clientes-vip/Perfil";
import ListaClientes from "@/components/clientes-vip/ListaClientes";
import SinInforme from "@/components/clientes-vip/SinInforme";
import { pesoDelMes } from "@/lib/clientes-vip/etapa6";
import { filtroDelInforme } from "@/lib/clientes-vip/filtro";
import { numero } from "@/lib/clientes-vip/tipos";

export default function ClientesVipPagina() {
  const v = useVip();
  const {
    t, g, viendo, exp, tablero, informe, prediccion, sucursalesDelMes, setFicha, errorGestion, perfil, perfilAlDia, hay,
    filtro, mes, sacarFiltro, abiertos, cambiarAbierto, abrir, carga, e6, setRegistrando,
  } = v;
  const router = useRouter();

  // Los links de antes con un ancla que ya no está (#acciones, #detalle-informe…) van a la parte que la reemplaza.
  useEffect(() => {
    const destino = deAnclaVieja(window.location.hash, window.location.search);
    if (destino) router.replace(destino, { scroll: false });
  }, [router]);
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
  const sinInforme = <SinInforme />;
  const avisos = g?.calidad.avisos.length ?? 0;

  return (
    <div className="space-y-10">
      {!g && !errorGestion && <div className="py-16 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}

      {g && (
        <div className={`space-y-10 transition-opacity ${viendo && !exp.viejo ? "" : "opacity-60"}`} aria-busy={!viendo || exp.viejo}>
          <Resumen g={g} peso={<IndicadorDelPeso g={g} />} />
          {/* La venta esperada (el tramo punteado) es la de todos los VIP: con el filtro no va. */}
          <ComoNosFue g={g} onVerSucursales={tablero ? () => abrir("detalle-sucursales") : undefined}
                      esperada={g.filtro ? null : prediccion.suya?.venta ? prediccion.suya : prediccion.rapida}
                      peso={<TarjetaDelPeso g={g} />} tienda={tienda} />
          <QueLoExplica g={g} etapa2={<BloquesQueLoExplica v={exp} />} porTipo={<TiposPorLoQueCompran v={exp} />} />
          {/* Las listas para Salesforce se bajan con el filtro del informe que se ve (el que mandó el servidor), no con
              el de la URL: mientras llega el de otro filtro, el de antes queda a la vista. */}
          {/* «Registrar acción» desde cada grupo: queda en Acciones (su página), con el grupo de control. */}
          <QueHacemos g={g} informe={informe} prediccion={prediccion} onAbrirCliente={setFicha}
                      filtro={filtroDelInforme(g.filtro)} sucursales={sucursalesDelMes}
                      onRegistrar={(grupo, f) => setRegistrando({ ...grupo, mes: g.mes, filtro: f })} />
        </div>
      )}

      {tablero?.ultimo_mes && (
        <section id="oportunidades" aria-labelledby="vip-oportunidades-titulo" className="scroll-mt-20 space-y-4 border-t-2 border-slate-300 pt-8 dark:border-slate-700">
          <h2 id="vip-oportunidades-titulo" className="text-xl font-semibold text-slate-900 dark:text-slate-100">{t("clientesVip.pagina.oportunidades")}</h2>
          <Oportunidades />
        </section>
      )}

      {tablero?.ultimo_mes && (
        <Perfil datos={perfil?.datos ?? null} cargando={!perfilAlDia} error={perfilAlDia?.error ?? null} filtrado={hay}
                espera={perfilAlDia?.espera ?? false} />
      )}

      {tablero?.ultimo_mes && (
        <Seccion id="detalle" titulo={t("clientesVip.pagina.detalle")}>
          <div className="space-y-3">
            <Desplegable id="detalle-sucursales" titulo={t("clientesVip.pagina.sucursales")}
                         resumen={g ? (g.no_se_puede?.sucursales ? t("clientesVip.pagina.noSeFiltran") : t("clientesVip.pagina.sucursalesN", { n: numero(g.sucursales.length) })) : undefined}
                         abierto={abiertos.has("detalle-sucursales")} onCambio={cambiarAbierto("detalle-sucursales")}>
              <div className={`${CAJA} p-5`}>{g ? <TodasLasSucursales g={g} /> : sinInforme}</div>
            </Desplegable>

            <Desplegable id="detalle-clientes" titulo={t("clientesVip.pagina.clientes")} resumen={t("clientesVip.pagina.clientesResumen")}
                         abierto={abiertos.has("detalle-clientes")} onCambio={cambiarAbierto("detalle-clientes")}>
              <div className={`${CAJA} p-5`}>
                <div className="mb-3 flex items-start justify-between gap-3">
                  <p className="text-xs text-slate-500 dark:text-slate-400">{t("clientesVip.herramientas.clientes.expuestosNota")}</p>
                  <Estimacion />
                </div>
                {!g ? sinInforme
                  : g.expuestos.length
                  ? <TablaDeExpuestos filas={g.expuestos} onAbrir={setFicha} primeros={10} />
                  : <p className="text-sm text-slate-500">{t("clientesVip.herramientas.clientes.sinProbabilidad")}</p>}
              </div>
              <div id="lista" className="scroll-mt-20">
                <ListaClientes filtro={filtro} onSacarFiltro={hay ? sacarFiltro : undefined} mes={mes} onAbrir={setFicha} />
              </div>
            </Desplegable>

            <Desplegable id="detalle-calidad" titulo={t("clientesVip.pagina.calidad")}
                         resumen={g ? (avisos ? t("clientesVip.pagina.calidadN", { count: avisos, n: numero(avisos) }) : t("clientesVip.pagina.calidadSin")) : undefined}
                         abierto={abiertos.has("detalle-calidad")} onCambio={cambiarAbierto("detalle-calidad")}>
              <div className={`${CAJA} p-5`}>{g ? <PanelDeCalidad g={g} informe={informe} /> : sinInforme}</div>
              <div className={`${CAJA} p-5`}><CalidadEtapa2 v={exp} puedeRearmar={carga} /></div>
            </Desplegable>
          </div>
        </Seccion>
      )}
    </div>
  );
}
