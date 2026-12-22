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

/** Lo mínimo de una fila para saber si es de Ramiro o del lote. */
export interface FilaDeLaPlaca {
  grupo?: string
  severidad?: 'error' | 'aviso' | null
}

/** Cómo salió la placa para Ramiro, dicho como lo dice la persona. «Para revisar» era una duda suya.
 *  `estado` es el de lo que leyó (loQueLeyoRamiro), no el de la pantalla. */
export function dijoRamiro(estado: EstadoPlaca): 'bien' | 'mal' | 'dudas' {
  if (estado === 'ok') return 'bien'
  if (estado === 'avisos') return 'dudas'
  return 'mal'
}

/** Cómo salió la placa por lo que Ramiro leyó en ella, sin las filas del lote: la de las adaptaciones la
 *  escribe al cerrar una regla fija sobre el conjunto (la decidió Ivan), no algo que él haya leído.
 *  Lo mismo que marcas.lo_que_leyo del servidor. */
export function loQueLeyoRamiro(img: { estado: EstadoPlaca; filas?: FilaDeLaPlaca[] }): EstadoPlaca {
  if (img.estado !== 'ok' && img.estado !== 'avisos' && img.estado !== 'diferencias') return img.estado
  const propias = (img.filas ?? []).filter((f) => f.grupo !== 'lote')
  if (propias.some((f) => f.severidad === 'error')) return 'diferencias'
  if (propias.some((f) => f.severidad === 'aviso')) return 'avisos'
  return 'ok'
}

/** Si la regla del lote marcó algo en esta placa (faltan o sobran adaptaciones). */
export function tieneReglaDelLote(img: { filas?: FilaDeLaPlaca[] }): boolean {
  return (img.filas ?? []).some((f) => f.grupo === 'lote' && !!f.severidad)
}

/** Si quien mira puede marcar ahora: quien la hizo (puede_marcar), con el lote terminado y nada en marcha.
 *  Al cerrar el lote el estado de una placa puede cambiar, y la marca tiene que ser sobre el definitivo:
 *  ni mientras valida o cierra, ni en pausa (falta cerrar), ni una que se abrió de «Las de hoy» sin cerrar. */
export function puedeMarcarAhora(
  v: { puede_marcar?: boolean; estado: string },
  fase: 'validando' | 'cerrando' | 'pausada' | 'listo' | null,
): boolean {
  return !!v.puede_marcar && v.estado === 'completada' && (fase === null || fase === 'listo')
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
 *  - 'coincide': dijo lo mismo que él.
 *  `estado` es el de lo que leyó (loQueLeyoRamiro): con el de la pantalla, la regla del lote contaba como
 *  algo que dijo él. */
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
