// ---------------------------------------------------------------------------
// Clientes VIP en inglés y portugués: los textos fijos que arma el servidor (pedido #43, 23/12/2026).
//
// Las reglas («cómo se calcula») y los «Acá va» fijos vienen en castellano y, al lado, su código
// (`regla_clave`, `aca_va_clave`...: backend/app/services/vip_textos.py). La pantalla los traduce con
// clientesVip.servidor.* de los locales; si el servidor no manda código (un texto con meses o números, o un servidor
// de antes) o la pantalla no lo conoce, se muestra el castellano tal cual.
// ---------------------------------------------------------------------------
import type { Traducir } from './filtro'

/** El texto del servidor en el idioma de la pantalla: con un código conocido, su traducción; si no, el texto. Pura. */
export function textoServidor(t: Traducir, texto: string, clave?: string | null): string
export function textoServidor(t: Traducir, texto: string | null | undefined, clave?: string | null): string | null | undefined
export function textoServidor(t: Traducir, texto: string | null | undefined, clave?: string | null): string | null | undefined {
  if (!texto || !clave) return texto
  const traducido = t(clave)
  // i18next devuelve la clave misma cuando no la tiene.
  return traducido && traducido !== clave ? traducido : texto
}
