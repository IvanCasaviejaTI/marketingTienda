"use client";
// Días y canal salió de la pantalla (Ivan, 28/12/2026; el código queda en components/clientes-vip/DiasYCanal.tsx): esta
// ruta lleva a la herramienta más cercana, ¿Cómo nos fue? (/clientes-vip/analisis), con el mes y el filtro del link
// (components/clientes-vip/HaciaLaPagina.tsx y lib/clientes-vip/herramientas.ts, FUERA_DE_LA_PANTALLA).
import HaciaLaPagina from "@/components/clientes-vip/HaciaLaPagina";

export default function DiasVip() {
  return <HaciaLaPagina h="dias" />;
}
