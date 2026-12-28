"use client";
// Selección salió de la pantalla (Ivan, 28/12/2026; el código queda en components/clientes-vip/Seleccion.tsx): esta ruta
// lleva al Resumen (/clientes-vip), con el mes y el filtro del link (components/clientes-vip/HaciaLaPagina.tsx y
// lib/clientes-vip/herramientas.ts, FUERA_DE_LA_PANTALLA).
import HaciaLaPagina from "@/components/clientes-vip/HaciaLaPagina";

export default function SeleccionVip() {
  return <HaciaLaPagina h="seleccion" />;
}
