/**
 * ¿El archivo que se está cargando puede ser un Excel (.xlsx)? (H-203, Ramiro 29/12/2026)
 *
 * Un Excel vacío o un PDF renombrado a .xlsx se aceptaba en Cenefas sin decir
 * nada y recién al generar salía «File is not a zip file». Un .xlsx es un ZIP:
 * sus primeros cuatro bytes son siempre "PK\x03\x04". Mirarlos alcanza para
 * avisar al cargarlo; el servidor lo vuelve a revisar al crear el lote
 * (backend/app/services/cenefas/excel_valido.py).
 *
 * Sin imports a propósito: la prueba lo compila suelto (npm run test:cenefas).
 */

/** Cuántos bytes del principio del archivo hay que leer para decidir. */
export const BYTES_A_MIRAR = 4;

const FIRMA_ZIP = [0x50, 0x4b, 0x03, 0x04];

/** true si el archivo empieza como un .xlsx (un ZIP). Vacío = false. */
export function pareceExcel(inicio: Uint8Array): boolean {
  if (inicio.length < FIRMA_ZIP.length) return false;
  return FIRMA_ZIP.every((byte, i) => inicio[i] === byte);
}
