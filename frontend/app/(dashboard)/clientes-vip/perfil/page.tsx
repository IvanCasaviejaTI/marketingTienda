"use client";
// Clientes VIP · Perfil (22/12/2026): quiénes son los del grupo del filtro. Los repartos del Perfil (quintil, canal,
// tipo, estado, sucursal y el «Acá va» de sexo y edad). «Comparar con otro grupo» está en la fila del filtro, justo
// arriba (en el celular, en la barra): no va dos veces en la misma vista.
//
// Abajo, cerrado como en la página de antes (la revisión vio que abierto repetía el estado, la sucursal principal y el
// «Acá va» de edad y sexo): los microsegmentos y su tendencia (tocar un estado lo pone en el filtro y lleva a Clientes;
// con otro corte, el aviso de que esos números son de todos), la sucursal principal con cuántos bajan en cada una y los
// microsegmentos por tipo de la etapa 2.
//
// Etapa 5 (23/12/2026): en el medio, «Cómo se mueven» (EstadosMesAMes: un pedido al abrir Perfil, /estados, con el
// filtro). La barra salta a cada parte: Quiénes son · Cómo se mueven · Más del perfil.
import { useVip, useAncla, llevarA } from "@/components/clientes-vip/ProveedorVip";
import Perfil from "@/components/clientes-vip/Perfil";
import { CAJA, Segmentos } from "@/components/clientes-vip/Piezas";
import { Desplegable, NoSeFiltra, SucursalPrincipal } from "@/components/clientes-vip/Gestion";
import { MicrosegmentosPorTipo } from "@/components/clientes-vip/Explicacion";
import SinInforme from "@/components/clientes-vip/SinInforme";
import EstadosMesAMes from "@/components/clientes-vip/EstadosMesAMes";
import { ESTADOS, resumenDeClientes } from "@/lib/clientes-vip/filtro";

export default function PerfilVip() {
  const { t, g, tablero, perfil, perfilAlDia, hay, filtro, soloEstado, elegirEstado, exp, gDelFiltro, abiertos, cambiarAbierto } = useVip();
  useAncla(!!tablero);
  return (
    <div className="space-y-10">
      <Perfil datos={perfil?.datos ?? null} cargando={!perfilAlDia} error={perfilAlDia?.error ?? null} filtrado={hay}
              espera={perfilAlDia?.espera ?? false} />

      {tablero?.ultimo_mes && <EstadosMesAMes />}

      {tablero?.ultimo_mes && (
        <Desplegable id="microsegmentos" titulo={t("clientesVip.herramientas.perfil.masDelPerfil")}
                     resumen={`${t("clientesVip.herramientas.perfil.masDelPerfilResumen")} · ${resumenDeClientes(tablero.clientes, gDelFiltro?.filtro, hay)}`}
                     abierto={abiertos.has("microsegmentos")} onCambio={cambiarAbierto("microsegmentos")}>
          {/* Los números de cada estado son de todos los VIP (la foto de hoy): con otro corte en el filtro no serían
              del grupo, así que en su lugar va el aviso (el reparto del grupo está arriba, en el Perfil). */}
          {!hay || soloEstado ? (
            <div>
              <Segmentos segmentos={tablero.segmentos} elegido={filtro.estado ? ESTADOS[filtro.estado] ?? null : null} onElegir={elegirEstado} />
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                {t("clientesVip.herramientas.perfil.segmentosNota")} {t("clientesVip.filtro.soloEstadoHoy")}
              </p>
            </div>
          ) : (
            <div className={`${CAJA} p-5`}>
              <NoSeFiltra enLinea motivo={t("clientesVip.filtro.estadosConFiltro")} />
              {/* Un botón, no un link con ancla: ese paso del historial quedaba sin el estado de Next. */}
              <button type="button" onClick={() => llevarA("perfil")}
                      className="mt-2 inline-block text-xs font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">
                {t("clientesVip.filtro.verPerfil")}
              </button>
            </div>
          )}
          <div className={`${CAJA} p-5`}>{g ? <SucursalPrincipal g={g} /> : <SinInforme />}</div>
          <div className={`${CAJA} p-5`}><MicrosegmentosPorTipo v={exp} /></div>
        </Desplegable>
      )}
    </div>
  );
}
