"use client";
// Clientes VIP · Perfil (22/12/2026): quiénes son los del grupo del filtro. Los repartos del Perfil (quintil, canal,
// tipo, estado, sucursal y el «Acá va» de sexo y edad) con «Comparar con otro grupo», que abre la ventana. Abajo, lo
// que estaba en el Detalle: los microsegmentos y su tendencia (tocar un estado lo pone en el filtro y lleva a Clientes;
// con otro corte, el aviso de que esos números son de todos), la sucursal principal, los microsegmentos por tipo de la
// etapa 2 y el «Acá va» de edad y sexo.
import { useVip, useAncla } from "@/components/clientes-vip/ProveedorVip";
import Perfil from "@/components/clientes-vip/Perfil";
import { CAJA, Segmentos } from "@/components/clientes-vip/Piezas";
import { AcaVa, NoSeFiltra, Seccion, SucursalPrincipal } from "@/components/clientes-vip/Gestion";
import { MicrosegmentosPorTipo } from "@/components/clientes-vip/Explicacion";
import { ESTADOS, resumenDeClientes } from "@/lib/clientes-vip/filtro";

export default function PerfilVip() {
  const { t, g, tablero, perfil, perfilAlDia, hay, filtro, soloEstado, elegirEstado, exp, abrirComparar, gDelFiltro, errorGestion } = useVip();
  useAncla(!!tablero);
  const sinInforme = (
    <p className="text-sm text-slate-500 dark:text-slate-400">
      {errorGestion ? "Sale del informe del mes, que no se pudo armar." : "Armando el informe del mes…"}
    </p>
  );
  return (
    <div className="space-y-10">
      <Perfil datos={perfil?.datos ?? null} cargando={!perfilAlDia} error={perfilAlDia?.error ?? null} filtrado={hay}
              espera={perfilAlDia?.espera ?? false} onComparar={tablero?.ultimo_mes ? abrirComparar : undefined} />

      {tablero?.ultimo_mes && (
        <Seccion id="microsegmentos" titulo="Microsegmentos y tendencia"
                 frase={`El estado de hoy de cada cliente, cómo vienen y dónde compran más. ${resumenDeClientes(tablero.clientes, gDelFiltro?.filtro, hay)}.`}>
          {/* Los números de cada estado son de todos los VIP (la foto de hoy): con otro corte en el filtro no serían
              del grupo, así que en su lugar va el aviso (el reparto del grupo está arriba, en el Perfil). */}
          {!hay || soloEstado ? (
            <div>
              <Segmentos segmentos={tablero.segmentos} elegido={filtro.estado ? ESTADOS[filtro.estado] ?? null : null} onElegir={elegirEstado} />
              <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                El estado de hoy de cada cliente y cómo vienen sus últimos 3 meses contra los 3 de antes. {t("clientesVip.filtro.soloEstadoHoy")}
              </p>
            </div>
          ) : (
            <div className={`${CAJA} p-5`}>
              <NoSeFiltra enLinea motivo={t("clientesVip.filtro.estadosConFiltro")} />
              <a href="#perfil" className="mt-2 inline-block text-xs font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">{t("clientesVip.filtro.verPerfil")}</a>
            </div>
          )}
          <div className={`${CAJA} p-5`}>{g ? <SucursalPrincipal g={g} /> : sinInforme}</div>
          <div className={`${CAJA} p-5`}><MicrosegmentosPorTipo v={exp} /></div>
          <AcaVa titulo="Edad y sexo" falta="el sexo y la fecha de nacimiento de cada cliente"
                 quien="Fidelidad (tarjeta #14 de la pizarra)"
                 cuando="Con eso llegan el perfil por edad y sexo y esos dos cortes en el filtro general (el filtro, «Comparar» y el «Perfil» ya están)." />
        </Seccion>
      )}
    </div>
  );
}
