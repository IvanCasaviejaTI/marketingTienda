"use client";
// Clientes VIP · Datos (22/12/2026): todo lo de los datos. El panel de calidad, la calidad de la etapa 2 con
// «Rearmar» (solo con el permiso de carga), el historial de cargas con «Cargar archivo» (mismo permiso) y las
// definiciones (el glosario y las de la etapa 2). El «Ver el panel» de la banda de calidad lleva acá.
import { FileUp } from "lucide-react";
import { useVip, useAncla } from "@/components/clientes-vip/ProveedorVip";
import { CAJA, Cargas } from "@/components/clientes-vip/Piezas";
import { Glosario, PanelDeCalidad, Seccion } from "@/components/clientes-vip/Gestion";
import { CalidadEtapa2, DefinicionesEtapa2 } from "@/components/clientes-vip/Explicacion";

export default function DatosVip() {
  const { g, tablero, informe, exp, carga, setCargando, errorGestion } = useVip();
  useAncla(!!g || !!tablero);
  const sinInforme = (
    <p className="text-sm text-slate-500 dark:text-slate-400">
      {errorGestion ? "Sale del informe del mes, que no se pudo armar." : "Armando el informe del mes…"}
    </p>
  );
  return (
    <div className="space-y-10">
      <Seccion id="calidad" titulo="Calidad de los datos"
               frase={g ? `Avisos ${g.calidad.avisos.length ? `(${g.calidad.avisos.length})` : "(ninguno)"}, qué trae el archivo y cómo se armaron los productos.` : undefined}>
        <div className={`${CAJA} p-5`}>{g ? <PanelDeCalidad g={g} informe={informe} /> : sinInforme}</div>
        <div className={`${CAJA} p-5`}><CalidadEtapa2 v={exp} puedeRearmar={carga} /></div>
      </Seccion>

      {tablero && (
        <Seccion id="cargas" titulo="Cargas" frase="Los archivos que se cargaron, quién y cuándo.">
          {carga && (
            <button type="button" onClick={() => setCargando(true)} className="btn-secondary flex items-center gap-2 text-sm">
              <FileUp size={15} aria-hidden /> Cargar archivo
            </button>
          )}
          {tablero.cargas.length ? <Cargas cargas={tablero.cargas} abierta />
            : <p className="text-sm text-slate-500 dark:text-slate-400">Todavía no se cargó ningún archivo.</p>}
        </Seccion>
      )}

      <Seccion id="definiciones" titulo="Definiciones" frase="Qué quiere decir cada cosa y cada regla.">
        <div className={`${CAJA} p-5`}>{g ? <Glosario g={g} /> : sinInforme}</div>
        {exp.informe && <div className={`${CAJA} p-5`}><DefinicionesEtapa2 v={exp} /></div>}
      </Seccion>
    </div>
  );
}
