/**
 * Cómo quedó el filtro de Valentina en Buscar precios (Ivan, 31/12/2026).
 *
 * Ivan buscó «aceite de girasol» y le salió aceite de soja: una parte de los
 * resultados había vuelto sin revisar y la pantalla la mostraba como si
 * estuviera filtrada. Esto decide qué tiene que decir la pantalla con lo que
 * manda el servidor al terminar la búsqueda (el evento «done»). Pura.
 */

/** revisado: Valentina miró todo. parcial: una parte se muestra sin revisar. sin_filtrar: no se revisó nada. */
export type EstadoDelFiltro = "revisado" | "parcial" | "sin_filtrar";

export interface FinDeLaBusqueda {
  /** La lista que mandó el servidor ya filtrada; sin ella (timeout, error) nada pasó por el filtro. */
  itemsFiltrados?: unknown[] | null;
  falloParcial: boolean;
  /** Precios (contando cada sucursal) que se muestran sin revisar. */
  sinRevisar: number;
  /** Precios que se van a ver (contando cada sucursal). */
  total: number;
  /** El error del fin de la búsqueda («timeout», código no encontrado…), si lo hubo. */
  error?: string | null;
}

export function estadoDelFiltro({ itemsFiltrados, falloParcial, sinRevisar, total, error }: FinDeLaBusqueda): EstadoDelFiltro {
  if (error || !itemsFiltrados) return "sin_filtrar";
  if (total <= 0) return "revisado"; // no hay nada que mostrar, ni revisado ni sin revisar
  if (sinRevisar >= total) return "sin_filtrar";
  // falloParcial sin sinRevisar: un servidor de antes que todavía no lo cuenta.
  if (sinRevisar > 0 || falloParcial) return "parcial";
  return "revisado";
}
