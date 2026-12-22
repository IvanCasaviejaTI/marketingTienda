"use client";
// Clientes VIP · Acciones (22/12/2026): la sección de la etapa 4, sin cambios. Cada acción de Fidelidad con su grupo de
// control, su estado y su resultado; bajar la lista, corregir o rehacer, anular con motivo; el rendimiento promedio
// («Estimación») y la regla al pie. Las acciones son de todos los VIP: con el filtro, lo dice. Una nueva se registra
// desde el grupo, en Qué hacer (lo dice con el link).
import { useVip } from "@/components/clientes-vip/ProveedorVip";
import Acciones from "@/components/clientes-vip/Acciones";

export default function AccionesVip() {
  const { acciones, hay, recargarAcciones } = useVip();
  return <Acciones datos={acciones.datos} error={acciones.error} filtrado={hay} onRecargar={recargarAcciones} />;
}
