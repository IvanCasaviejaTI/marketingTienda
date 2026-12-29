// Valentina como soporte en Buscar precios (Ivan, 03/12/2026): lo que no es
// pantalla. Cada cadena dice cómo le fue (trajo productos, no lo tiene, o no
// respondió y por qué); las que no respondieron le llegan a Bruno, del
// Escuadrón, que las arregla y, cuando vuelven a andar, la campanita lleva de
// vuelta a la conversación. Ver backend/app/services/soporte_cadenas.py.

/** Lo mínimo de una cadena que no contestó (NoRespondio en lib/api.ts). */
export interface CadenaSinRespuesta {
  cadena: string
  nombre: string
  motivo: string
  de_afuera: boolean
  /** Lo que dice la pantalla (desde el 29/12/2026): «Electrohogar no deja entrar al servidor de la plataforma». */
  frase?: string
}

/** Lo que dice la pantalla de una cadena que no contestó, sin punto final: la frase del servidor
 *  («Electrohogar no deja entrar al servidor de la plataforma»: Ivan, 29/12/2026, nunca «0
 *  resultados») o, si no vino (un servidor de antes), «FarmaShop no respondió: no contestó a tiempo». */
export function fraseDeLaQueNoRespondio(c: CadenaSinRespuesta): string {
  return c.frase || `${c.nombre} no respondió: ${c.motivo}`
}

/** De las que no contestaron en «Buscar gemelos» (sin_tiempo), las que no dijeron por qué: las que
 *  sí (no_respondieron) van aparte, cada una con su frase. */
export function sinPorQue(sinTiempo: string[] | null | undefined, conPorQue: { cadena: string }[] | null | undefined): string[] {
  const dichas = new Set((conPorQue ?? []).map((c) => c.cadena))
  return (sinTiempo ?? []).filter((c) => !dichas.has(c))
}

/** Las que no contestaron, separadas: las que arregla Bruno, del Escuadrón, y
 *  las de afuera (un sitio que no existe más), que se explican y nada más. */
export function separarNoRespondieron<T extends CadenaSinRespuesta>(lista: T[] | null | undefined): {
  delCodigo: T[]
  deAfuera: T[]
} {
  const todas = lista ?? []
  return {
    delCodigo: todas.filter((c) => !c.de_afuera),
    deAfuera: todas.filter((c) => c.de_afuera),
  }
}

/** «Ta-Ta», «Ta-Ta y El Dorado», «Ta-Ta, El Dorado y Disco». */
export function listaConY(nombres: string[]): string {
  if (nombres.length <= 1) return nombres.join('')
  return `${nombres.slice(0, -1).join(', ')} y ${nombres[nombres.length - 1]}`
}

/** A dónde lleva el aviso «Bruno arregló…» de la campanita: la conversación, si
 *  la hay (lo mismo que destino_del_aviso en el backend). La referencia es
 *  «<conversación o vacío>:<cadena>». */
export function destinoDeCadenaArreglada(origenRef: string | null | undefined): string {
  const conversacion = (origenRef ?? '').split(':')[0]
  return /^\d+$/.test(conversacion) ? `/precios?conversacion=${conversacion}` : '/precios'
}

/** El número de `?conversacion=` en la dirección, o null si no es uno. */
export function conversacionDeLaDireccion(valor: string | null | undefined): number | null {
  if (!valor || !/^\d+$/.test(valor)) return null
  const n = Number(valor)
  return n > 0 ? n : null
}

/** Un mensaje guardado, como lo muestra el chat flotante (el rol de Valentina
 *  se guarda como «tina», el de antes de ella; todo lo que no es «persona» es suyo). */
export function comoMensajeDelChat(m: { rol: string; texto: string }): { role: 'bot' | 'user'; text: string } {
  return { role: m.rol === 'persona' ? 'user' : 'bot', text: m.texto }
}

/** Lo que Valentina trajo al completar una cadena que volvió a andar, sumado
 *  a la lista sin repetir lo que ya estaba (misma tienda, nombre, sucursal y
 *  precio). */
export function sumarSinRepetir<T extends { tienda: string; nombre: string | null; sucursal_id: string | null; precio: number | null }>(
  actuales: T[],
  nuevos: T[],
): T[] {
  const clave = (r: T) => `${r.tienda}|${r.nombre ?? ''}|${r.sucursal_id ?? ''}|${r.precio ?? ''}`
  const vistas = new Set(actuales.map(clave))
  const suma = [...actuales]
  for (const r of nuevos) {
    const k = clave(r)
    if (!vistas.has(k)) {
      vistas.add(k)
      suma.push(r)
    }
  }
  return suma
}
