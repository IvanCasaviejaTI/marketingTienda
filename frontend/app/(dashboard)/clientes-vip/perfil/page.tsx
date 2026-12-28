"use client";
// Clientes VIP · Perfil de clientes (/clientes-vip/perfil). Ivan (28/12/2026): «¿no tenemos apartado de perfiles de
// clientes como teníamos antes?». Vuelve a tener su página: cómo se reparten los VIP (o los del grupo del filtro) por
// quintil de gasto y canal, a la vista, y por tipo, estado, sucursal, sexo y edad, cerrados con su renglón
// (components/clientes-vip/Perfil.tsx). «Comparar con otro grupo» está en la fila del filtro, arriba. Los
// microsegmentos, la tendencia y «Cómo se mueven» siguen fuera de la pantalla (pedido de Fidelidad, 22/12/2026).
import { useAncla, useVip } from "@/components/clientes-vip/ProveedorVip";
import Perfil from "@/components/clientes-vip/Perfil";

export default function PerfilVip() {
  const { tablero, perfil, perfilAlDia, hay } = useVip();
  useAncla(!!tablero);
  if (!tablero?.ultimo_mes) return null;
  return (
    <Perfil tituloOculto datos={perfil?.datos ?? null} cargando={!perfilAlDia} error={perfilAlDia?.error ?? null} filtrado={hay}
            espera={perfilAlDia?.espera ?? false} />
  );
}
