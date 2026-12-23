"use client";
// Clientes VIP · Datos (22/12/2026): todo lo de los datos. El panel de calidad, la calidad de la etapa 2 con
// «Rearmar» (solo con el permiso de carga) y, si no se pudo traer, por qué; el historial de cargas con «Cargar archivo»
// (mismo permiso) y las definiciones (el glosario y las de la etapa 2). El «Ver el panel» de la banda de calidad lleva
// acá. Los títulos y las frases nuevas, en es, en y pt.
// Etapa 5 (23/12/2026): después de «Cargas», «Costos y gasto total» (CargasExternas: un pedido al abrir Datos, /externos,
// solo para quien carga) y, en Definiciones, las de la etapa 5.
// Etapa 6: «Otros datos», entre las cargas y las definiciones: una fila por pieza de las tarjetas #14, #15 y #16 (qué
// está, qué falta y quién lo pasa), con «Cargar» (abre la ventana ya en ese tipo) y el historial de otras cargas.
import { FileUp } from "lucide-react";
import { useVip, useAncla } from "@/components/clientes-vip/ProveedorVip";
import { CAJA, Cargas } from "@/components/clientes-vip/Piezas";
import { Glosario, PanelDeCalidad, Seccion } from "@/components/clientes-vip/Gestion";
import { CalidadEtapa2, DefinicionesEtapa2 } from "@/components/clientes-vip/Explicacion";
import SinInforme from "@/components/clientes-vip/SinInforme";
import OtrosDatos from "@/components/clientes-vip/OtrosDatos";
import CargasExternas, { DefinicionesEtapa5 } from "@/components/clientes-vip/CargasExternas";

export default function DatosVip() {
  const { t, g, tablero, informe, exp, carga, abrirCarga } = useVip();
  useAncla(!!g || !!tablero);
  const avisos = g?.calidad.avisos.length ?? 0;
  return (
    <div className="space-y-10">
      <Seccion id="calidad" titulo={t("clientesVip.herramientas.datos.calidad")}
               frase={g ? (avisos ? t("clientesVip.herramientas.datos.calidadFrase", { n: avisos }) : t("clientesVip.herramientas.datos.calidadFraseSin")) : undefined}>
        <div className={`${CAJA} p-5`}>{g ? <PanelDeCalidad g={g} informe={informe} /> : <SinInforme />}</div>
        <div className={`${CAJA} p-5`}><CalidadEtapa2 v={exp} puedeRearmar={carga} /></div>
      </Seccion>

      {tablero && (
        <Seccion id="cargas" titulo={t("clientesVip.herramientas.datos.cargas")} frase={t("clientesVip.herramientas.datos.cargasFrase")}>
          {/* El mismo que el de arriba: pregunta qué se va a cargar (el «Acá va» del margen manda a «Cargar archivo ›
              El costo por artículo»). */}
          {carga && (
            <button type="button" onClick={() => abrirCarga()} className="btn-secondary flex min-h-[44px] items-center gap-2 text-sm md:min-h-[40px]">
              <FileUp size={15} aria-hidden /> {t("clientesVip.herramientas.encabezado.cargar")}
            </button>
          )}
          {tablero.cargas.length ? <Cargas cargas={tablero.cargas} abierta />
            : <p className="text-sm text-slate-500 dark:text-slate-400">{t("clientesVip.herramientas.datos.ningunaCarga")}</p>}
        </Seccion>
      )}

      {tablero && (
        <Seccion id="costos-y-gasto" titulo={t("clientesVip.externos.titulo")} frase={t("clientesVip.externos.frase")}>
          <CargasExternas />
        </Seccion>
      )}

      <Seccion id="otros-datos" titulo={t("clientesVip.herramientas.datos.otrosDatos")} frase={t("clientesVip.herramientas.datos.otrosDatosFrase")}>
        <OtrosDatos />
      </Seccion>

      <Seccion id="definiciones" titulo={t("clientesVip.herramientas.datos.definiciones")} frase={t("clientesVip.herramientas.datos.definicionesFrase")}>
        <div className={`${CAJA} p-5`}>{g ? <Glosario g={g} /> : <SinInforme />}</div>
        {exp.informe && <div className={`${CAJA} p-5`}><DefinicionesEtapa2 v={exp} /></div>}
        <div className={`${CAJA} p-5`}><DefinicionesEtapa5 /></div>
      </Seccion>
    </div>
  );
}
