// Clientes VIP (25/11/2026). Ivan: "dashboard con un agente que analice… prever el comportamiento futuro de los
// clientes VIP… tengo acceso yo y Emi Perdomo… que tenga permiso para ver la sección así se le da a un usuario".
// Ver: clientes_vip.view. Cargar: clientes_vip.cargar. El servidor: backend/app/services/clientes_vip.py.
//
// Desde el 22/12/2026 (Ivan: «no tiene que estar todo pum para abajo en la misma página… un pulpo de otras
// herramientas») es una entrada y seis herramientas, cada una en su sub-ruta: Resumen (/clientes-vip), Análisis,
// Qué hacer, Acciones, Perfil, Clientes y Datos. Este layout no se vuelve a montar al pasar de una a otra: el
// proveedor guarda lo que se pidió, el filtro general y las ventanas, y el marco (el encabezado, la navegación, el
// filtro, los avisos, las ventanas y Valentina) se dibuja una sola vez. Ver lib/clientes-vip/herramientas.ts,
// components/clientes-vip/ProveedorVip.tsx y MarcoVip.tsx.
import { Suspense, type ReactNode } from "react";
import { Loader2 } from "lucide-react";
import MarcoVip from "@/components/clientes-vip/MarcoVip";
import ProveedorVip from "@/components/clientes-vip/ProveedorVip";

/** useSearchParams va adentro de Suspense (si no, falla el build de Next): como en calendario/page.tsx. */
export default function ClientesVipLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<div className="py-20 flex justify-center"><Loader2 className="animate-spin text-slate-400" size={22} /></div>}>
      <ProveedorVip>
        <MarcoVip>{children}</MarcoVip>
      </ProveedorVip>
    </Suspense>
  );
}
