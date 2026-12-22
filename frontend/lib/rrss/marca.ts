// La marca de la persona en cada placa de la Validación de RRSS: «Está bien» o «Está mal» (tarjeta #20).
// Lo puro, para la pantalla (components/rrss/MarcaDeLaPlaca.tsx) y sus pruebas (marca.test.ts).
// Las reglas son las mismas que las del servidor (backend/app/services/rrss/marcas.py): si cambian allá,
// cambian acá.
//
// Sin imports de la app a propósito: las pruebas se compilan solas con tsc, sin el resto del proyecto.

export type EstadoPlaca = 'ok' | 'avisos' | 'diferencias' | 'sin_match' | 'error'

export interface Marca {
  correcta: boolean
  que_estaba_mal: string
  cuando: string | null
}

/** Lo mismo que MAX_QUE_ESTABA_MAL del servidor. */
export const MAX_QUE_ESTABA_MAL = 300

/** Cómo salió la placa para Ramiro, dicho como lo dice la persona. «Para revisar» era una duda suya. */
export function dijoRamiro(estado: EstadoPlaca): 'bien' | 'mal' | 'dudas' {
  if (estado === 'ok') return 'bien'
  if (estado === 'avisos') return 'dudas'
  return 'mal'
}

/** Solo una placa validada: una que no se pudo leer no tiene nada de Ramiro para juzgar. */
export function seMarca(estado: EstadoPlaca): boolean {
  return estado !== 'error'
}

/** Como lo guarda el servidor: sin espacios de más y hasta 300 letras. */
export function limpiar(texto: string): string {
  return texto.split(/\s+/).filter(Boolean).join(' ').slice(0, MAX_QUE_ESTABA_MAL)
}

/** Si hay algo que guardar: otra marca, u otro «qué estaba mal». Con «Está bien» el texto no cuenta. */
export function hayCambio(marca: Marca | null | undefined, correcta: boolean, texto: string): boolean {
  if (!marca) return true
  if (marca.correcta !== correcta) return true
  return !correcta && limpiar(texto) !== limpiar(marca.que_estaba_mal)
}

/** Qué le deja la marca a Ramiro, para decírselo a la persona:
 *  - 'nada': todavía no la marcó;
 *  - 'aprende': no coincide con lo que dijo él, o dice qué estaba mal: le queda para aprender;
 *  - 'coincide': dijo lo mismo que él. */
export function queLeDeja(estado: EstadoPlaca, marca: Marca | null | undefined): 'nada' | 'aprende' | 'coincide' {
  if (!marca) return 'nada'
  const persona = marca.correcta ? 'bien' : 'mal'
  if (persona !== dijoRamiro(estado)) return 'aprende'
  return !marca.correcta && limpiar(marca.que_estaba_mal) ? 'aprende' : 'coincide'
}

/** La validación con la marca nueva en esa placa (para el estado de la pantalla). Las demás no se tocan. */
export function conMarca<V extends { imagenes: I[] }, I extends { id: number; marca?: Marca | null }>(
  v: V, imagenId: number, marca: Marca,
): V {
  return { ...v, imagenes: v.imagenes.map((i) => (i.id === imagenId ? { ...i, marca } : i)) }
}

/** Cuántas placas marcó, de las que se pueden marcar. */
export function marcadas(imagenes: { estado: EstadoPlaca; id: number; marca?: Marca | null }[]): {
  hechas: number
  total: number
} {
  const validadas = imagenes.filter((i) => seMarca(i.estado) && i.id > 0)
  return { hechas: validadas.filter((i) => !!i.marca).length, total: validadas.length }
}
