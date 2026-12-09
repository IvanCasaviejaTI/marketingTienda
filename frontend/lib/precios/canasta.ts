// ¿Dónde conviene comprar esta lista? (Ivan, 08/12/2026: «poder ir viendo
// todos los días en qué lugar es el que me conviene hacer mi surtido y en qué
// lugar no me conviene hacerlo… principalmente en qué lugar me conviene hacer
// el surtido y la explicación de por qué»). No quiere dividir la compra: busca
// UN lugar donde comprar todo. Lo dice Valentina, la economista del equipo,
// arriba de cada lista relacionada (components/precios/Relacionadas.tsx). Acá,
// lo que no es pantalla:
//
// - El surtido son los productos de Tienda Inglesa de la lista (sus
//   relaciones), cada uno con su cantidad (1 si nadie la cambió).
// - Tienda Inglesa: cantidad × la oferta o, si no hay, el precio.
// - Cada cadena de la lista: cantidad × el precio de SU producto en su
//   sucursal de referencia (si tiene más de uno, el más barato). Sin producto
//   en esa cadena, o sin precio, ese producto le «falta». Disco, Devoto y
//   Géant van cada una por su lado (cada una tiene su sucursal).
// - Solo pesos: un precio en otra moneda no se suma, para no mezclar, y
//   cuenta como que falta.
// - El orden: primero los lugares con el surtido completo, del más barato al
//   más caro; después los incompletos, de al que menos le falta al que más (y,
//   entre esos, por el total). Gana el primero.
// - El porqué: lo que sale, cuánto menos que en Tienda Inglesa (o que el
//   segundo, si gana Tienda Inglesa) y los productos que más pesan en esa
//   diferencia. Si alguno de los dos no tiene todo, se compara en los
//   productos que tienen los dos (si no, faltar un producto parecería ahorro).

export const TIENDA_INGLESA = 'Tienda Inglesa'
const PESOS = 'UYU'
/** Cuántos productos se nombran en «Lo que más pesa». */
export const CUANTOS_PESAN = 3
/** Hasta cuánto se puede poner de un producto (como el backend: más que 0 y hasta esto). */
export const TOPE_CANTIDAD = 1000
/** Con menos productos con precio que esto, no hay surtido que comparar. */
export const MINIMO_CON_PRECIO = 2
const CLAVE = 'precios.relacionados.conviene.'

/** El producto de Tienda Inglesa de una relación, con lo que hace falta acá. */
export interface RelacionDelSurtido {
  id: number
  ti_nombre: string
  ti_precio: number | null
  ti_oferta: number | null
  ti_moneda?: string | null
  /** Unidades en el surtido (sin el dato, 1). */
  cantidad?: number | null
}

/** Un producto de otra cadena de la lista. */
export interface ItemDelSurtido {
  relacion_id?: number | null
  tienda: string
  precio_actual: number | null
  moneda?: string | null
  sucursal_nombre?: string | null
}

/** Un lugar donde comprar el surtido: Tienda Inglesa o una cadena. */
export interface Lugar {
  /** «Tienda Inglesa» o la cadena como viene en sus productos («Ta-Ta», «Geant»…). */
  tienda: string
  /** La sucursal de referencia de la cadena (la de sus productos); null en Tienda Inglesa. */
  sucursal: string | null
  /** Lo que sale lo que tiene del surtido (Σ cantidad × precio), en pesos. */
  total: number
  /** Cuántos productos del surtido no tiene (sin producto, sin precio o en otra moneda). */
  faltan: number
  /** El precio por unidad de cada producto que tiene, por id de la relación. */
  precios: Record<number, number>
}

/** El ganador contra quien se compara, en los productos que tienen los dos. */
export interface Comparacion {
  /** Tienda Inglesa o, si gana Tienda Inglesa, el segundo. */
  contra: Lugar
  /** Cuántos productos tienen precio en los dos: la comparación es en esos. */
  comunes: number
  /** Lo que salen esos productos en `contra` menos en el ganador: positivo si el ganador sale menos. */
  ahorro: number
  /** El ganador contra `contra`, en %: negativo si el ganador sale menos. */
  porcentaje: number
  /** Los productos que más explican el ahorro (hasta CUANTOS_PESAN), del que más al que menos. */
  pesan: { relacion_id: number; nombre: string; ahorro: number }[]
}

export interface Veredicto {
  /** Todos los lugares, en orden: el primero es el que conviene. */
  lugares: Lugar[]
  ganador: Lugar
  /** Si el ganador es el único lugar con el surtido completo. */
  unicoCompleto: boolean
  comparacion: Comparacion
}

/** Las unidades de un producto en el surtido: las suyas o, sin un dato que sirva, 1. */
export function cantidadDe(rel: { cantidad?: number | null }): number {
  const c = rel.cantidad
  return typeof c === 'number' && Number.isFinite(c) && c > 0 ? c : 1
}

/** El precio que se suma: un número mayor que 0, en pesos; si no, null. */
function enPesos(precio: number | null | undefined, moneda: string | null | undefined): number | null {
  if (precio == null || !Number.isFinite(precio) || precio <= 0) return null
  return (moneda ?? PESOS) === PESOS ? precio : null
}

const centavos = (n: number) => Math.round(n * 100) / 100

function lugar(tienda: string, sucursal: string | null, precios: Record<number, number>,
               relaciones: RelacionDelSurtido[]): Lugar {
  let total = 0
  let faltan = 0
  for (const r of relaciones) {
    const p = precios[r.id]
    if (p === undefined) faltan++
    else total += cantidadDe(r) * p
  }
  return { tienda, sucursal, total: centavos(total), faltan, precios }
}

/** La que más se repite (a igual cantidad, la primera); null si no hay ninguna. */
function laMasRepetida(cuenta: Map<string, number>): string | null {
  let mejor: string | null = null
  let veces = 0
  for (const [nombre, n] of cuenta) {
    if (n > veces) {
      mejor = nombre
      veces = n
    }
  }
  return mejor
}

/** Primero los completos, del más barato al más caro; después los
 *  incompletos, de al que menos le falta al que más y, entre esos, por el
 *  total. A igual total, Tienda Inglesa primero y después por nombre. */
export function compararLugares(a: Lugar, b: Lugar): number {
  return a.faltan - b.faltan
    || a.total - b.total
    || Number(b.tienda === TIENDA_INGLESA) - Number(a.tienda === TIENDA_INGLESA)
    || a.tienda.localeCompare(b.tienda)
}

/** Cuánto sale el surtido en Tienda Inglesa y en cada cadena de la lista, en orden. */
export function lugaresDelSurtido(relaciones: RelacionDelSurtido[], items: ItemDelSurtido[]): Lugar[] {
  const ids = new Set(relaciones.map((r) => r.id))
  const deTienda: Record<number, number> = {}
  for (const r of relaciones) {
    const p = enPesos(r.ti_oferta ?? r.ti_precio, r.ti_moneda)
    if (p !== null) deTienda[r.id] = p
  }
  // De cada cadena: el más barato de sus productos para cada uno de Tienda, y su sucursal.
  const porCadena = new Map<string, { precios: Record<number, number>; sucursales: Map<string, number> }>()
  for (const it of items) {
    if (it.relacion_id == null || !ids.has(it.relacion_id) || it.tienda === TIENDA_INGLESA) continue
    let cadena = porCadena.get(it.tienda)
    if (!cadena) {
      cadena = { precios: {}, sucursales: new Map() }
      porCadena.set(it.tienda, cadena)
    }
    const sucursal = (it.sucursal_nombre ?? '').trim()
    if (sucursal) cadena.sucursales.set(sucursal, (cadena.sucursales.get(sucursal) ?? 0) + 1)
    const p = enPesos(it.precio_actual, it.moneda)
    const ya = cadena.precios[it.relacion_id]
    if (p !== null && (ya === undefined || p < ya)) cadena.precios[it.relacion_id] = p
  }
  const lugares = [lugar(TIENDA_INGLESA, null, deTienda, relaciones)]
  for (const [tienda, cadena] of porCadena) {
    lugares.push(lugar(tienda, laMasRepetida(cadena.sucursales), cadena.precios, relaciones))
  }
  return lugares.sort(compararLugares)
}

function comparar(ganador: Lugar, contra: Lugar, relaciones: RelacionDelSurtido[]): Comparacion {
  let enGanador = 0
  let enContra = 0
  let comunes = 0
  const pesan: Comparacion['pesan'] = []
  for (const r of relaciones) {
    const pg = ganador.precios[r.id]
    const pc = contra.precios[r.id]
    if (pg === undefined || pc === undefined) continue
    const n = cantidadDe(r)
    comunes++
    enGanador += n * pg
    enContra += n * pc
    const ahorro = centavos(n * (pc - pg))
    if (ahorro > 0) pesan.push({ relacion_id: r.id, nombre: r.ti_nombre, ahorro })
  }
  pesan.sort((a, b) => b.ahorro - a.ahorro)
  return {
    contra,
    comunes,
    ahorro: centavos(enContra - enGanador),
    porcentaje: enContra > 0 ? ((enGanador - enContra) / enContra) * 100 : 0,
    pesan: pesan.slice(0, CUANTOS_PESAN),
  }
}

/** Dónde conviene comprar el surtido de la lista. null si no hay con qué
 *  comparar: menos de MINIMO_CON_PRECIO productos con algún precio en pesos,
 *  o ninguna cadena en la lista. */
export function dondeConviene(relaciones: RelacionDelSurtido[], items: ItemDelSurtido[]): Veredicto | null {
  const lugares = lugaresDelSurtido(relaciones, items)
  if (lugares.length < 2) return null
  const conPrecio = relaciones.filter((r) => lugares.some((l) => l.precios[r.id] !== undefined)).length
  if (conPrecio < MINIMO_CON_PRECIO) return null
  const ganador = lugares[0]
  const contra = ganador.tienda === TIENDA_INGLESA ? lugares[1] : lugares.find((l) => l.tienda === TIENDA_INGLESA)!
  return {
    lugares,
    ganador,
    unicoCompleto: ganador.faltan === 0 && lugares.filter((l) => l.faltan === 0).length === 1,
    comparacion: comparar(ganador, contra, relaciones),
  }
}

/** El espacio que no deja cortar el renglón: «$ 4.210» y «−8 %» van siempre juntos. */
const DURO = '\u00a0'

/** «$ 4.210»: en pesos, sin centavos. */
export function textoPesos(n: number): string {
  return `$${DURO}` + Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, '.')
}

/** «−8 %», «+5 %» (con el signo menos de verdad); si es menos de 1, con un
 *  decimal («−0,4 %»); «0 %» si no hay diferencia. */
export function textoPorcentaje(pct: number): string {
  const abs = Math.abs(pct)
  if (abs < 0.05) return `0${DURO}%`
  const valor = abs < 0.95 ? abs.toFixed(1).replace('.', ',') : String(Math.round(abs))
  return `${pct > 0 ? '+' : '−'}${valor}${DURO}%`
}

/** Lo que se escribió en la cantidad, como número (con coma o punto, hasta
 *  tres decimales); null si no es un número mayor que 0 y hasta TOPE_CANTIDAD. */
export function leerCantidad(texto: string): number | null {
  const limpio = texto.trim().replace(',', '.')
  if (!/^(\d+(\.\d*)?|\.\d+)$/.test(limpio)) return null
  const n = Math.round(Number(limpio) * 1000) / 1000
  return n > 0 && n <= TOPE_CANTIDAD ? n : null
}

/** La cantidad para mostrar: «2», «1,5». */
export function textoCantidad(n: number): string {
  return String(Math.round(n * 1000) / 1000).replace('.', ',')
}

/** El `t` de i18next, con lo que se usa acá. */
export type Traducir = (clave: string, valores?: Record<string, string | number>) => string

/**
 * Lo que dice Valentina, frase por frase (los textos, en precios.relacionados.conviene):
 * 1. Quién gana y lo que sale el surtido ahí; si los dos lugares tienen todo,
 *    en la misma frase, cuánto menos que el otro (o que da lo mismo).
 * 2. Si alguno de los dos no tiene todo: la comparación en lo que tienen los dos.
 * 3. Si el ganador sale menos: los productos que más pesan en esa diferencia.
 * `etiqueta` da el nombre de cada cadena para mostrar («ElDorado» → «El Dorado»).
 */
export function explicar(v: Veredicto, etiqueta: (tienda: string) => string, t: Traducir): string[] {
  const { ganador, comparacion: c } = v
  const ahorro = Math.round(c.ahorro)
  const valores = {
    // Con la sucursal la primera vez («Ta-Ta (Montevideo)»); después, solo la cadena.
    lugar: etiqueta(ganador.tienda) + (ganador.sucursal ? ` (${ganador.sucursal})` : ''),
    ganador: etiqueta(ganador.tienda),
    otro: etiqueta(c.contra.tienda),
    total: textoPesos(ganador.total),
    ahorro: textoPesos(Math.abs(c.ahorro)),
    pct: textoPorcentaje(c.porcentaje),
  }
  const frases: string[] = []
  if (ganador.faltan === 0 && c.contra.faltan === 0) {
    frases.push(t(CLAVE + (ahorro > 0 ? 'hoy' : 'empate'), valores))
  } else {
    frases.push(ganador.faltan > 0
      ? t(CLAVE + 'ninguno', { ...valores, count: ganador.faltan })
      : t(CLAVE + (v.unicoCompleto ? 'hoyUnico' : 'hoySolo'), valores))
    if (c.comunes > 0) {
      const como = ahorro > 0 ? 'enLoComunMenos' : ahorro < 0 ? 'enLoComunMas' : 'enLoComunIgual'
      frases.push(t(CLAVE + como, { ...valores, count: c.comunes }))
    }
  }
  if (ahorro > 0 && c.pesan.length > 0) {
    const productos = c.pesan.map((p) => t(CLAVE + 'productoMenos', { nombre: p.nombre, ahorro: textoPesos(p.ahorro) }))
    frases.push(t(CLAVE + 'pesan', { productos: productos.join(', ') }))
  }
  return frases
}
