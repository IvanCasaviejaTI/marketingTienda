"use client";
import { createContext, useContext, useState, useEffect, useCallback, useMemo, type ReactNode } from "react";
import { watchlistApi, type ListaLiviana } from "@/lib/api";
import { useCurrentUser } from "@/hooks/useCurrentUser";
import { hasPermission } from "@/lib/permissions";
import {
  indiceDeSeguidos, listasQueLoSiguen, separarListas, type ProductoParaMatch, type Seguido,
} from "@/lib/precios/livianas";

interface WatchlistsContextValue {
  /** Si tiene la casilla de Listas de monitoreo (03/12/2026): sin ella no hay estrellita. */
  puede: boolean;
  listas: ListaLiviana[];
  loading: boolean;
  refrescar: () => Promise<void>;
  listasConProducto: (producto: ProductoParaMatch) => Set<number>;
}

const WatchlistsContext = createContext<WatchlistsContextValue | null>(null);

// Mismo criterio que watchlist_service.py del lado del backend: match por sku
// si el producto lo tiene, si no por nombre exacto (case-insensitive) — DIMM
// y Stienda son las únicas cadenas sin sku. En cadenas multi-sucursal
// (Ta-Ta/ElDorado/GDU) también exige la misma sucursal — si no, la estrellita
// mostraría "ya seguís esto" en una sucursal que en realidad no se monitorea.
// Ver listasQueLoSiguen (lib/precios/livianas.ts).

// Se carga una sola vez por página (no una vez por fila) y se comparte entre
// todos los <SeguirButton> montados — así la estrellita refleja de entrada
// qué está guardado de verdad (persistido por usuario), no solo lo que se
// tocó en esta sesión. Desde el 09/12/2026 baja las listas sin sus productos
// y, aparte, solo lo que compara (GET /watchlist/seguidos): antes bajaba
// todas las listas enteras, y con una relacionada de 25.000 productos eran
// más de 20 MB cada vez que se abría Buscar precios. Lo seguido va en un
// índice: cada fila de la búsqueda lo mira sin recorrer los 25.000.
export function WatchlistsProvider({ children }: { children: ReactNode }) {
  const [listas, setListas] = useState<ListaLiviana[]>([]);
  const [seguidos, setSeguidos] = useState<Seguido[]>([]);
  const [loading, setLoading] = useState(true);
  const { user } = useCurrentUser();
  const puede = hasPermission(user, "precios.listas");

  const refrescar = useCallback(async () => {
    if (!puede) {
      setListas([]);
      setSeguidos([]);
      setLoading(false);
      return;
    }
    try {
      const [{ data }, delServidor] = await Promise.all([
        watchlistApi.listar(),
        watchlistApi.seguidos().then(({ data: s }) => s).catch(() => null),
      ]);
      const { listas: todas, productos } = separarListas(data);
      // La estrellita solo debe ofrecer agregar a listas propias y activas —
      // no tiene sentido agregar un producto a una lista ajena (compartida
      // conmigo, de solo lectura) o a una ya finalizada.
      const propias = todas.filter((l) => l.es_propia && l.estado === "activa");
      setListas(propias);
      // Un servidor de antes no tiene /seguidos, pero manda cada lista entera.
      setSeguidos(delServidor ?? propias.flatMap((l) => productos[l.id]?.items ?? []));
    } catch {
      // silencioso — el feature de seguir queda inerte pero no rompe la página
    } finally {
      setLoading(false);
    }
  }, [puede]);

  useEffect(() => {
    refrescar();
  }, [refrescar]);

  const indice = useMemo(() => indiceDeSeguidos(seguidos), [seguidos]);
  const listasConProducto = useCallback((producto: ProductoParaMatch) => listasQueLoSiguen(indice, producto), [indice]);

  return (
    <WatchlistsContext.Provider value={{ puede, listas, loading, refrescar, listasConProducto }}>
      {children}
    </WatchlistsContext.Provider>
  );
}

export function useWatchlists(): WatchlistsContextValue {
  const ctx = useContext(WatchlistsContext);
  if (!ctx) throw new Error("useWatchlists debe usarse dentro de <WatchlistsProvider>");
  return ctx;
}
