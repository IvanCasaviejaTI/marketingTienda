"use client";
// Clientes VIP · Oportunidades (/clientes-vip/oportunidades). Vuelve a ser una herramienta con su página (28/12/2026,
// segunda vuelta): para crecer, no para recuperar. A la vista, «Qué ofrecer»; «Dónde crecer» y «Primera compra y
// puentes» van cerrados y se piden al abrirlos (components/clientes-vip/Oportunidades.tsx).
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import Oportunidades from "@/components/clientes-vip/Oportunidades";

export default function OportunidadesVip() {
  const { tablero } = useVip();
  useAncla(!!tablero);
  return tablero?.ultimo_mes ? <Oportunidades /> : null;
}
