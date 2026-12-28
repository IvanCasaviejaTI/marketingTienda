// ---------------------------------------------------------------------------
// Clientes VIP en inglés y portugués: los textos fijos que arma el servidor (pedido #43, 23/12/2026).
//
// Las reglas («cómo se calcula») y los «Acá va» fijos vienen en castellano y, al lado, su código
// (`regla_clave`, `aca_va_clave`...: backend/app/services/vip_textos.py). La pantalla los traduce con
// clientesVip.servidor.* de los locales; si el servidor no manda código (un texto con meses o números, o un servidor
// de antes) o la pantalla no lo conoce, se muestra el castellano tal cual.
// ---------------------------------------------------------------------------
import { mesEn, type Traducir } from './filtro'

/** Los datos de un texto con meses (`aca_va_params`): los meses en AAAA-MM (hasta 4), si había más y, a veces, desde
 *  y hasta. La pantalla los nombra en su idioma. */
export type ParamsServidor = { meses?: string[]; mas?: boolean; desde?: string; hasta?: string }

/** El texto del servidor en el idioma de la pantalla: con un código conocido, su traducción; si no, el texto. Con
 *  `params` (los textos con meses), los meses van en el idioma de la pantalla: «lista» (separados por coma, con «…» si
 *  había más), «desde» y «hasta». Pura. */
export function textoServidor(t: Traducir, texto: string, clave?: string | null, params?: ParamsServidor | null, idioma?: string): string
export function textoServidor(t: Traducir, texto: string | null | undefined, clave?: string | null, params?: ParamsServidor | null,
                              idioma?: string): string | null | undefined
export function textoServidor(t: Traducir, texto: string | null | undefined, clave?: string | null, params?: ParamsServidor | null,
                              idioma?: string): string | null | undefined {
  if (!texto || !clave) return texto
  // Un texto con meses al que le falta algo (sin params, params rotos, un mes raro, un idioma que Intl no conoce): el
  // castellano del servidor, que siempre está bien, antes que una plantilla a medias o que se caiga la pantalla.
  let traducido: string
  if (params == null) {
    traducido = t(clave)
  } else {
    const valores = valoresDe(params, idioma)
    if (!valores) return texto
    traducido = t(clave, valores)
  }
  if (/\{\{\w+\}\}/.test(traducido)) return texto
  // i18next devuelve la clave misma cuando no la tiene.
  return traducido && traducido !== clave ? traducido : texto
}

const AAAA_MM = /^\d{4}-(0[1-9]|1[0-2])$/

/** Los valores para la plantilla, o null si los params no sirven. */
function valoresDe(params: ParamsServidor, idioma: string | undefined): Record<string, string> | null {
  if (!Array.isArray(params.meses) || !params.meses.length) return null
  const meses = [...params.meses, params.desde, params.hasta].filter((m) => m !== undefined)
  if (!meses.every((m) => typeof m === 'string' && AAAA_MM.test(m))) return null
  try {
    const valores: Record<string, string> = {
      lista: params.meses.map((m) => mesEn(m, idioma)).join(', ') + (params.mas ? '…' : ''),
    }
    if (params.desde) valores.desde = mesEn(params.desde, idioma)
    if (params.hasta) valores.hasta = mesEn(params.hasta, idioma)
    return valores
  } catch {
    return null
  }
}
