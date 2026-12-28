"use client";
// Loyalty salió de la pantalla (Ivan, 28/12/2026; el código queda en components/clientes-vip/Loyalty.tsx): esta ruta
// lleva a la herramienta más cercana, Perfil de clientes (/clientes-vip/perfil), con el mes y el filtro del link
// (components/clientes-vip/HaciaLaPagina.tsx y lib/clientes-vip/herramientas.ts, FUERA_DE_LA_PANTALLA).
import HaciaLaPagina from "@/components/clientes-vip/HaciaLaPagina";

export default function LoyaltyVip() {
  return <HaciaLaPagina h="loyalty" />;
}
