"use client";
// Clientes VIP · Datos (/clientes-vip/datos). Vuelve a ser una herramienta con su página (28/12/2026, segunda vuelta). A
// la vista, la calidad de los datos del mes (los avisos, qué trae el archivo y los controles); cerrado, con su renglón,
// cómo se armaron los productos y las subcategorías (y «Rearmar», para quien carga). Las cargas, los costos, los otros
// datos y las definiciones siguen fuera de la pantalla (pedido de Fidelidad, 22/12/2026, punto 5); cargar un archivo
// sigue arriba, en la cabecera.
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import { PanelDeCalidad, Plegable, Tarjeta } from "@/components/clientes-vip/Gestion";
import { CalidadEtapa2 } from "@/components/clientes-vip/Explicacion";
import SinInforme from "@/components/clientes-vip/SinInforme";

export default function DatosVip() {
  const { t, g, tablero, informe, exp, carga } = useVip();
  useAncla(!!g || !!tablero);
  if (!tablero?.ultimo_mes && !g) return null;
  return (
    <div className="space-y-3">
      <Tarjeta id="calidad" titulo={t("clientesVip.pagina.calidad")}>
        {g ? <PanelDeCalidad g={g} informe={informe} /> : <SinInforme />}
      </Tarjeta>
      <Plegable plano id="productos-y-subcategorias" titulo={t("clientesVip.herramientas.datos.comoSeArmaron")}
                resumen={t("clientesVip.herramientas.datos.comoSeArmaronResumen")}>
        <CalidadEtapa2 v={exp} puedeRearmar={carga} />
      </Plegable>
    </div>
  );
}
