/**
 * Las cantidades que el local escribe en Mi pedido (y el equipo en la
 * planilla) son enteros desde 0 (H-085, 27/11/2026). Antes se podía escribir
 * «-5» o «2.5»: la casilla lo mostraba, el servidor lo rechazaba con 422 y
 * el local no sabía qué había pasado. Ahora se limpia al escribir y se avisa.
 *
 * Va sin imports a propósito, como ediciones.ts: así se prueba sola.
 */

/** Qué se corrigió: el signo (o letras como la «e»), los decimales o el tope. */
export type AvisoCantidad = 'signo' | 'decimal' | 'maximo' | null

/**
 * El valor escrito, como entero desde 0 y sin pasar el tope. «-5» da «5»,
 * «2.5» o «2,5» da «2», «99» con tope 20 da «20». Si se corrigieron varias
 * cosas, el aviso es la primera (signo, decimal, tope). Pura.
 */
export function limpiarCantidad(valor: string, max?: number): { valor: string; aviso: AvisoCantidad } {
  let aviso: AvisoCantidad = null
  let limpio = valor.trim()
  // Lo que no es dígito ni separador decimal (el «-», el «+», la «e» del
  // formato científico que acepta type=number) se saca.
  const sinSigno = limpio.replace(/[^0-9.,]/g, '')
  if (sinSigno !== limpio) aviso = 'signo'
  limpio = sinSigno
  // Desde el primer separador decimal en adelante, afuera: no hay medio afiche.
  const corte = limpio.search(/[.,]/)
  if (corte >= 0) {
    limpio = limpio.slice(0, corte)
    aviso = aviso ?? 'decimal'
  }
  if (max !== undefined && limpio !== '' && parseInt(limpio, 10) > max) {
    limpio = String(max)
    aviso = aviso ?? 'maximo'
  }
  return { valor: limpio, aviso }
}

/**
 * Lo que la persona escribió, si pasa el tope: «502» con tope 200 da «502»
 * (y la casilla queda en 200). null si no lo pasa o no hay tope. Es para
 * decirle debajo de la casilla qué escribió y en cuánto quedó (antes solo
 * salía un aviso que se iba solo, y podía confirmar 200 creyendo que eran 2).
 * Pura.
 */
export function topeSuperado(valor: string, max?: number): string | null {
  if (max === undefined) return null
  const escrito = limpiarCantidad(valor).valor.replace(/^0+(?=\d)/, '')
  return escrito !== '' && parseInt(escrito, 10) > max ? escrito : null
}

/** Lo mínimo de una casilla para marcarle el contenido (en las pruebas, una de mentira). */
export interface CasillaMarcable {
  value: string
  setSelectionRange?(inicio: number, fin: number): void
  select(): void
}

/**
 * Deja marcado todo lo escrito en la casilla, así la próxima tecla lo
 * reemplaza (tocar una casilla con 50 y escribir 2 daba 502). En el iPhone
 * `select()` no marca nada: va `setSelectionRange`, que anda en las casillas
 * de texto de todos los navegadores. Si no se puede (una casilla
 * type=number en Chrome lo rechaza), `select()`. Pura salvo por la casilla.
 */
export function marcarTodo(casilla: CasillaMarcable): void {
  if (casilla.setSelectionRange) {
    try {
      casilla.setSelectionRange(0, casilla.value.length)
      return
    } catch {
      // Sigue con select().
    }
  }
  casilla.select()
}

/** Teclas que en una casilla de cantidad no tienen sentido (Safari en iOS manda "" con un «-» a medio escribir). */
export const TECLAS_NO_CANTIDAD = new Set(['-', '+', 'e', 'E', '.', ','])

/**
 * Qué hacer con una tecla en una casilla de cantidad. `cortado` dice si en
 * esta casilla se acaba de tocar «.» o «,»: desde ahí, los dígitos que siguen
 * son decimales y se ignoran (si no, «2.5» tecleado quedaba «25»). Cualquier
 * otra tecla (borrar, flechas, Inicio/Fin, Ctrl+A) corta esa racha: la persona
 * ya está corrigiendo, y lo que escriba después vale. Hacer clic, seleccionar
 * con el mouse o pegar también la corta (lo hace la pantalla). Pura.
 */
export function teclaEnCantidad(cortado: boolean, tecla: string): { bloquear: boolean; avisar: boolean; cortado: boolean } {
  if (tecla === '.' || tecla === ',') return { bloquear: true, avisar: true, cortado: true }
  if (TECLAS_NO_CANTIDAD.has(tecla)) return { bloquear: true, avisar: true, cortado }
  if (/^[0-9]$/.test(tecla)) return { bloquear: cortado, avisar: false, cortado }
  return { bloquear: false, avisar: false, cortado: false }
}

/**
 * Lo mismo que teclaEnCantidad, pero mirando lo que quedó escrito: hay
 * teclados (el de Android) que no dicen qué tecla se tocó, y el «.» llega
 * recién con el texto. Si lo escrito trae «.» o «,», empieza la racha; con la
 * racha, los dígitos que se agregan al final se ignoran (si no, «2.5» quedaba
 * «25»). Cualquier otro cambio (borrar, escribir en el medio) la corta. Pura.
 */
export function cambioEnCantidad(cortado: boolean, anterior: string, escrito: string): { ignorar: boolean; cortado: boolean } {
  if (/[.,]/.test(escrito)) return { ignorar: false, cortado: true }
  const agregado = escrito.startsWith(anterior) ? escrito.slice(anterior.length) : ''
  if (cortado && /^[0-9]+$/.test(agregado)) return { ignorar: true, cortado: true }
  return { ignorar: false, cortado: false }
}

/**
 * «Notas libres» (otros): el servidor no acepta más que esto (H-190, 29/12/2026:
 * por la API entraba 1 MB). Una nota de verdad no llega.
 */
export const LARGO_NOTAS = 1000

/**
 * Cuántas letras entran en una casilla de texto (H-186, 23/12/2026). «Hojas
 * Amarillas» se guarda en una columna de 50 en la base: con 51 el servidor
 * fallaba y el local perdía lo escrito. Los demás textos de la planilla el
 * servidor los corta en 200. Pura.
 */
export function largoMaximo(key: string): number {
  if (key === 'otros') return LARGO_NOTAS
  return key === 'hojas_amarillas' ? 50 : 200
}

/** Desde cuántas letras se muestra el contador debajo de la casilla. */
export const CONTADOR_DESDE = 40

/**
 * El contador «43/50» debajo de una casilla de texto, o null si todavía no
 * hace falta (menos de 40 letras). `alTope` es para pintarlo de ámbar. Pura.
 */
export function contadorDeLargo(valor: string, max: number): { texto: string; alTope: boolean } | null {
  if (valor.length < CONTADOR_DESDE) return null
  return { texto: `${valor.length}/${max}`, alTope: valor.length >= max }
}
