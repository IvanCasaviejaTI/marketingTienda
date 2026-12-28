"use client";
// Clientes VIP es una sola página desde el 28/12/2026: esta ruta de antes lleva a su parte de /clientes-vip, con el
// mes y el filtro del link (components/clientes-vip/HaciaLaPagina.tsx).
import HaciaLaPagina from "@/components/clientes-vip/HaciaLaPagina";

export default function OportunidadesVip() {
  return <HaciaLaPagina h="oportunidades" />;
}
