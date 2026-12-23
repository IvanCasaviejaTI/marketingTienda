"use client";
// Clientes VIP · Oportunidades (23/12/2026, etapa 5): para crecer (recuperar queda en Qué hacer). Qué ofrecer (no es una
// promoción), dónde crecer (lo que compran de menos, el techo y la billetera) y la primera compra y los puentes, con el
// filtro general. Pide GET /ofertas y GET /oportunidades a la vez al abrirse. Ver
// components/clientes-vip/Oportunidades.tsx.
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import Oportunidades from "@/components/clientes-vip/Oportunidades";

export default function OportunidadesVip() {
  const { tablero } = useVip();
  useAncla(!!tablero);
  return <Oportunidades />;
}
