/**
 * Buscar precios con la base viva de productos de la competencia (Ivan, 31/12/2026: «que cuando tenga
 * que volver a buscar, además de buscar nuevos resultados, pueda contar con la base que ya se fue
 * guardando»). Lo que ya se conocía se ve enseguida, marcado «De la base» y con cuán fresco es su
 * precio; lo demás, «Nuevo». Puro: lo usa app/(dashboard)/precios/page.tsx.
 *
 * Los campos los manda el servidor en cada producto (backend/app/services/buscar_con_la_base.py):
 * - origen: «base» (ya estaba confirmado para esta búsqueda: Ivan, 01/01/2027) o «nuevo» (no lo estaba,
 *   aunque la base ya lo tuviera de la semilla o de otra búsqueda).
 * - precio_visto: cuándo se vio ese precio (ISO). El de una cadena que contestó ahora es de ahora; el
 *   de la base que no se pudo poner al día, el de la última vez.
 * - precio_desde: desde qué día el precio es el mismo, si la base lo sabe.
 * - disponible: «si», «no» o «sin dato» (si se puede comprar hoy en esa cadena).
 * - id_base: el producto en la base («Ta-Ta:123»).
 */

export type Origen = 'base' | 'nuevo'

export interface ConLaBase {
  origen?: Origen | null
  precio_visto?: string | null
  precio_desde?: string | null
  disponible?: string | null
  id_base?: string | null
}

const ZONA = 'America/Montevideo'
// Hasta acá, el precio se vio «ahora» (en esta búsqueda o en la puesta al día de recién).
const AHORA_MIN = 15

function fecha(iso: string | null | undefined): Date | null {
  if (!iso) return null
  const d = new Date(iso)
  return Number.isNaN(d.getTime()) ? null : d
}

/** El día de Montevideo de un momento, como número para restar (nunca el día UTC). */
function diaEnMontevideo(d: Date): number {
  return Date.parse(new Intl.DateTimeFormat('en-CA', { timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit' }).format(d))
}

/** Días de calendario de Montevideo entre `iso` y `ahora`. Un día solo («2026-12-20») es ese día de
 *  Montevideo. Null sin fecha o si es del futuro. */
export function diasDesde(iso: string | null | undefined, ahora: Date): number | null {
  if (!iso) return null
  const soloDia = /^\d{4}-\d{2}-\d{2}$/.test(iso)
  const d = soloDia ? Date.parse(iso) : (fecha(iso) ? diaEnMontevideo(fecha(iso)!) : NaN)
  if (Number.isNaN(d)) return null
  const dias = Math.round((diaEnMontevideo(ahora) - d) / 86_400_000)
  return dias < 0 ? null : dias
}

export type Frescura =
  | { tipo: 'ahora' }
  | { tipo: 'hoy' }
  | { tipo: 'ayer' }
  | { tipo: 'dias'; dias: number }
  | { tipo: 'sin_dato' }

/** Cuán fresco es el precio que se ve: de ahora (esta búsqueda), de hoy, de ayer o de hace N días. */
export function frescuraDelPrecio(precioVisto: string | null | undefined, ahora: Date): Frescura {
  const d = fecha(precioVisto)
  if (!d) return { tipo: 'sin_dato' }
  if (ahora.getTime() - d.getTime() <= AHORA_MIN * 60_000) return { tipo: 'ahora' }
  const dias = diasDesde(precioVisto, ahora)
  if (dias === null || dias === 0) return { tipo: 'hoy' }
  if (dias === 1) return { tipo: 'ayer' }
  return { tipo: 'dias', dias }
}

/** «20/12»: desde qué día el precio no cambia, si es de antes de hoy. Null si no se sabe o es de hoy. */
export function sinCambiosDesde(precioDesde: string | null | undefined, ahora: Date): string | null {
  const dias = diasDesde(precioDesde, ahora)
  if (!precioDesde || dias === null || dias < 1) return null
  const [a, m, d] = precioDesde.slice(0, 10).split('-')
  return a && m && d ? `${d}/${m}` : null
}

/** «si» o «no»; con «sin dato» o nada, null (no se dice nada). */
export function disponibilidad(disponible: string | null | undefined): 'si' | 'no' | null {
  return disponible === 'si' || disponible === 'no' ? disponible : null
}

/** Lo que trajo la puesta al día directa: los productos con su precio de ahora (por id_base) y sin
 *  los de link muerto. No cambia `items`. */
export function aplicarAlDia<T extends ConLaBase>(items: T[], alDia: T[], muertos: string[]): T[] {
  const porId = new Map(alDia.filter((r) => r.id_base).map((r) => [r.id_base as string, r]))
  const fuera = new Set(muertos)
  return items
    .filter((it) => !it.id_base || !fuera.has(it.id_base))
    .map((it) => (it.id_base && porId.has(it.id_base) ? { ...it, ...porId.get(it.id_base)! } : it))
}

/** Lo que completó Valentina en el chat (las cadenas que no habían contestado y ya andan): cada
 *  producto que ya se veía (el de la base, con su precio guardado) se saca si ahora vino de la cadena
 *  (mismo id_base), para sumar lo de ahora en su lugar. No cambia `actuales`. Sin id_base (con la base
 *  apagada), nada se saca. */
export function sinLoQueVuelve<T extends ConLaBase>(actuales: T[], nuevos: T[]): T[] {
  const vuelven = new Set(nuevos.map((n) => n.id_base).filter((id): id is string => !!id))
  return vuelven.size === 0 ? actuales : actuales.filter((it) => !it.id_base || !vuelven.has(it.id_base))
}

/** Cuántos de lo que se ve ya estaban confirmados para esta búsqueda y cuántos son nuevos. */
export function contarOrigen(items: ConLaBase[]): { base: number; nuevo: number } {
  let base = 0
  let nuevo = 0
  for (const it of items) {
    if (it.origen === 'base') base++
    else if (it.origen === 'nuevo') nuevo++
  }
  return { base, nuevo }
}
