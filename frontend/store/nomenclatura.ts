"use client";
import { useEffect } from "react";
import { create } from "zustand";
import { calendarioApi } from "@/lib/api";
import type { TablaDeNomenclatura } from "@/lib/calendario/nomenclatura";

/**
 * La nomenclatura de lo que entrega la agencia (31/12/2026), pedida una sola
 * vez por sesión: sale del catálogo, en el servidor, y no cambia mientras se
 * usa la pantalla. La usan la guía del tablero («Nomenclatura») y el
 * formulario de entrega (lib/calendario/nomenclatura.ts).
 */
interface EstadoNomenclatura {
  tabla: TablaDeNomenclatura | null;
  error: boolean;
  pedido: boolean;
  traer: () => void;
}

const useEstado = create<EstadoNomenclatura>((set, get) => ({
  tabla: null,
  error: false,
  pedido: false,
  traer: () => {
    if (get().pedido && !get().error) return;
    set({ pedido: true, error: false });
    calendarioApi.nomenclatura()
      .then(({ data }) => set({ tabla: data }))
      .catch(() => set({ error: true, pedido: false }));
  },
}));

/** La tabla de la nomenclatura (la pide la primera vez que se necesita). */
export function useNomenclatura(): { tabla: TablaDeNomenclatura | null; error: boolean; reintentar: () => void } {
  const tabla = useEstado((s) => s.tabla);
  const error = useEstado((s) => s.error);
  const traer = useEstado((s) => s.traer);
  useEffect(() => { traer(); }, [traer]);
  return { tabla, error, reintentar: traer };
}
