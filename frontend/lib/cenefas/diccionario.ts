/**
 * El Diccionario (/materiales/diccionario).
 *
 * Al agregar o corregir un SKU, el servidor explica por qué no lo guarda
 * («Esa clave junta varios SKU…», «El código tiene 130 caracteres…»): ese
 * texto es lo que la persona tiene que leer, no un «No se pudo guardar» que no
 * dice qué hacer (H-103).
 *
 * Sin imports a propósito: la prueba lo compila suelto (npm run test:cenefas).
 */

/** El `detail` en texto que mandó el servidor, o null si no mandó uno. */
export function detalleDelError(err: unknown): string | null {
  const detalle = (err as { response?: { data?: { detail?: unknown } } } | null)?.response?.data?.detail;
  return typeof detalle === 'string' && detalle.trim() ? detalle.trim() : null;
}
