"use client";
// Clientes VIP · Días y canal (23/12/2026, etapa 5): qué días y por qué canal compran (el día de la semana, el día del
// mes, cada canal y la venta de cada día). Pide solo GET /dias al abrirse, guardado por mes y vuelta. No se filtra (la
// venta por día viene sin clientes): con filtro, el aviso arriba. Ver components/clientes-vip/DiasYCanal.tsx.
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import DiasYCanal from "@/components/clientes-vip/DiasYCanal";

export default function DiasVip() {
  const { tablero } = useVip();
  useAncla(!!tablero);
  return <DiasYCanal />;
}
