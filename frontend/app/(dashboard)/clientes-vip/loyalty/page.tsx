"use client";
// Clientes VIP · Loyalty (etapa 6, tarjeta #16, 22/12/2026): puntos y canjes de los VIP, si los que canjean siguen
// comprando y cuántos están en Salesforce con la marca VIP. Pide Loyalty y Salesforce en paralelo al abrirse
// (components/clientes-vip/Loyalty.tsx y useEtapa6.ts). Nada de acá escribe en Salesforce.
import Loyalty from "@/components/clientes-vip/Loyalty";

export default function LoyaltyVip() {
  return <Loyalty />;
}
