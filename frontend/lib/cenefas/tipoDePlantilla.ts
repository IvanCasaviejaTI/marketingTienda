/**
 * Una plantilla de cenefa tiene que decir para qué tipo de cenefa es (H-043).
 *
 * Al hacer cenefas se eligen las plantillas de UN tipo (Cenefas → Elegir
 * plantillas lista por categoría). El editor guardaba la plantilla sin
 * categoría: decía «Template creado» y en Cenefas salía «Todavía no hay
 * plantillas guardadas», así que había que volver a subirla como PPTX. Ahora
 * el editor pide el tipo y sin tipo no guarda.
 *
 * Sin imports a propósito: la prueba lo compila suelto (npm run test:cenefas).
 */

export const FALTA_EL_TIPO =
  "Elegí para qué tipo de cenefa es la plantilla: sin el tipo no aparece al hacer cenefas.";

/** true si todavía no se eligió el tipo (vacío o solo espacios). */
export function faltaElTipo(categoria: string | null | undefined): boolean {
  return !categoria || !categoria.trim();
}
