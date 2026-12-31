/**
 * El aviso de la campanita «Fulano comentó en el pedido «…»» de Packaging
 * (31/12/2026, backend/app/services/packaging_comentarios.py). Va aparte de
 * lib/packaging.ts para que la campanita, que está en todas las pantallas, no
 * cargue todo Packaging por una línea. lib/packaging.ts lo vuelve a exportar.
 */

/** A dónde lleva el aviso (referencia «{pedido}:{comentario}»): la ficha de ese pedido en el tablero. */
export function destinoDelAvisoDePackaging(ref: string | null | undefined): string {
  const pedido = (ref ?? "").split(":")[0];
  return /^\d+$/.test(pedido) ? `/packaging/tablero?pedido=${pedido}` : "/packaging/tablero";
}
