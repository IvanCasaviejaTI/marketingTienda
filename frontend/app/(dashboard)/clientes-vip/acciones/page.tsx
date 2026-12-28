"use client";
// Clientes VIP · Acciones (28/12/2026). Ivan: «me gusta que se pueda entrar a ver las acciones o el historial, pero
// ¿cómo sumamos nuevas acciones?… un listado donde se pida fecha, público al que se afectó… para llevar registro de las
// acciones tomadas y con quién se tomaron». Es la única parte de Clientes VIP con página propia (el informe es una sola
// página): el historial de lo que se hizo y «Registrar una acción», que pregunta primero a quién se le hizo (el grupo del
// filtro de arriba o uno de los grupos para accionar del mes) y después qué, por qué canal y entre qué fechas
// (RegistrarAccion, en el marco). La plataforma guarda la lista con su grupo de control y mide el resultado sola.
import { useState } from "react";
import { ArrowLeft, Users } from "lucide-react";
import Ventana from "@/components/ui/Ventana";
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import Acciones from "@/components/clientes-vip/Acciones";
import EnlaceVip from "@/components/clientes-vip/EnlaceVip";
import { filtroDelInforme } from "@/lib/clientes-vip/filtro";
import { numero } from "@/lib/clientes-vip/tipos";

export default function AccionesVip() {
  const { t, g, hay, acciones, recargarAcciones, setRegistrando, textoDelFiltroActual } = useVip();
  const [eligiendo, setEligiendo] = useState(false);
  useAncla(!!acciones.datos);

  // A quién: el grupo del filtro de arriba (si hay) y los grupos para accionar del mes (adentro del filtro, si hay).
  const filtro = g ? filtroDelInforme(g.filtro) : null;
  const opciones = g ? [
    ...(hay && g.filtro ? [{ clave: "segmento", nombre: textoDelFiltroActual, clientes: g.filtro.clientes ?? null, filtro }] : []),
    ...g.grupos.filter((gr) => gr.clientes).map((gr) => ({
      clave: gr.clave, nombre: g.filtro ? `${gr.nombre} (${g.filtro.texto})` : gr.nombre, clientes: gr.clientes, filtro,
    })),
  ] : [];

  return (
    <div className="space-y-6">
      <EnlaceVip a="resumen" className="inline-flex min-h-[40px] items-center gap-1.5 text-sm font-medium text-[#2a78d6] underline-offset-2 hover:underline dark:text-[#5ea2ee]">
        <ArrowLeft size={15} aria-hidden /> {t("clientesVip.pagina.volverAlInforme")}
      </EnlaceVip>
      <Acciones datos={acciones.datos} error={acciones.error} filtrado={hay} onRecargar={recargarAcciones}
                onNueva={g ? () => setEligiendo(true) : undefined} />

      {eligiendo && g && (
        <Ventana titulo={t("clientesVip.acciones.aQuien")} onCerrar={() => setEligiendo(false)} ancho="media">
          <p className="mb-3 text-sm text-slate-600 dark:text-slate-300">{t("clientesVip.acciones.aQuienFrase")}</p>
          {opciones.length ? (
            <ul className="divide-y divide-slate-200 rounded-xl border border-slate-300 dark:divide-slate-700 dark:border-slate-700">
              {opciones.map((o) => (
                <li key={`${o.clave}-${o.nombre}`}>
                  <button type="button" onClick={() => { setEligiendo(false); setRegistrando({ ...o, mes: g.mes }); }}
                          className="flex min-h-[48px] w-full items-center gap-3 px-4 py-2.5 text-left hover:bg-slate-50 dark:hover:bg-slate-800/60">
                    <Users size={16} aria-hidden className="shrink-0 text-slate-400" />
                    <span className="min-w-0 flex-1 text-sm text-slate-800 dark:text-slate-100">{o.nombre}</span>
                    {o.clientes !== null && (
                      <span className="shrink-0 text-xs tabular-nums text-slate-500 dark:text-slate-400">
                        {t("clientesVip.acciones.clientesN", { n: numero(o.clientes) })}
                      </span>
                    )}
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-slate-600 dark:text-slate-300">{t("clientesVip.acciones.sinGrupos")}</p>
          )}
          {!hay && <p className="mt-3 text-xs text-slate-500 dark:text-slate-400">{t("clientesVip.acciones.usarElFiltro")}</p>}
        </Ventana>
      )}
    </div>
  );
}
