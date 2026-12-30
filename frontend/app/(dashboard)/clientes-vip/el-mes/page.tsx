"use client";
// Clientes VIP · El mes (/clientes-vip/el-mes): herramienta nueva del 29/12/2026, la etapa 1 del «Ecosistema
// conectado». Ivan (28/12/2026): «que se conecte todo entre sí: que sepa que este mes hubo X acciones de X cosas y que,
// al analizar Clientes VIP, nos dé la respuesta». Lo que pasó en el mes elegido en el marco (las acciones del
// Calendario, las campañas de la competencia, los cambios de precio y las acciones a clientes VIP), en una línea de
// tiempo y, abajo, la lista de los eventos. No usa el informe del mes: lo pide al servidor por su cuenta
// (GET /ecosistema/mes). Ver components/clientes-vip/ElMes.tsx y lib/clientes-vip/el-mes.ts.
import { useAncla } from "@/components/clientes-vip/ProveedorVip";
import ElMes from "@/components/clientes-vip/ElMes";

export default function ElMesVip() {
  useAncla(true);
  return <ElMes />;
}
