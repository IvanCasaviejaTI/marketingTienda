// ¿Dónde conviene comprar esta lista? (Ivan, 08/12/2026: «poder ir viendo
// todos los días en qué lugar es el que me conviene hacer mi surtido y en qué
// lugar no me conviene hacerlo… principalmente en qué lugar me conviene hacer
// el surtido y la explicación de por qué»). No quiere dividir la compra: busca
// UN lugar donde comprar todo. Lo dice Valentina, la economista del equipo,
// arriba de su lista «Mi surtido» (components/precios/Relacionadas.tsx). Acá,
// lo que no es pantalla:
//
// - Solo en «Mi surtido» (Ivan, 09/12/2026): en la lista grande de
//   relacionadas decía «le faltan 933» y confundía (esMiSurtido).
// - El surtido son los productos de Tienda Inglesa de la lista (sus
//   relaciones), cada uno con su cantidad (1 si nadie la cambió).
// - Tienda Inglesa: cantidad × la oferta o, si no hay, el precio.
// - Cada cadena de la lista: cantidad × el precio de SU producto en su
//   sucursal de referencia (si tiene más de uno, el que sale menos). Sin
//   producto en esa cadena, o sin precio, ese producto le «falta», y se dice
//   cuál (Ivan, 09/12/2026). Disco, Devoto y Géant van cada una por su lado
//   (cada una tiene su sucursal).
// - Por kilo o por litro si el envase es otro (Ivan, 09/12/2026): la cantidad
//   va en la unidad del producto de Tienda, así que la bandeja de 690 g de
//   Ta-Ta cuenta a lo que sale el kilo (lib/precios/tamano.ts). Si el tamaño
//   no se lee, como antes: cantidad × precio.
// - Solo pesos: un precio en dólares no se suma, para no mezclar. No es que
//   falte: se dice aparte («1 en dólares, no se suma»).
// - La zona (Ivan, 09/12/2026: vive en el Centro, trabaja en Carrasco y
//   prefiere ir a comprar): con una zona elegida, Disco, Devoto y Géant van
//   con los precios de su sucursal cercana a ese punto, que trae el servidor
//   de una vez (itemsEnLaZona). Ta-Ta, El Dorado y Tienda Inglesa tienen un
//   solo precio en Montevideo: quedan igual.
// - El orden: primero los lugares con el surtido completo, del más barato al
//   más caro; después los incompletos, de al que menos le falta al que más (y,
//   entre esos, por el total). Lo que está en dólares cuenta como no sumado:
//   ese total no lo incluye. Gana el primero.
// - El porqué: lo que sale, cuánto menos que en Tienda Inglesa (o que el
//   segundo, si gana Tienda Inglesa) y los productos que más pesan en esa
//   diferencia. Si alguno de los dos no tiene todo, se compara en los
//   productos que tienen los dos (si no, faltar un producto parecería ahorro).

import { cambiaLaCuenta, equivalencia, leerTamano, precioPorMedida, type Equivalencia } from './tamano'

export const TIENDA_INGLESA = 'Tienda Inglesa'
const PESOS = 'UYU'
/** Cuántos productos se nombran en «Lo que más pesa». */
export const CUANTOS_PESAN = 3
/** Cuántos productos se nombran en «le faltan: A, B y 3 más» (la lista entera, al pasar el mouse o al tocar). */
export const CUANTOS_SE_NOMBRAN = 2
/** Hasta cuánto se puede poner de un producto (como el backend: más que 0 y hasta esto). */
export const TOPE_CANTIDAD = 1000
/** Con menos productos con precio que esto, no hay surtido que comparar. */
export const MINIMO_CON_PRECIO = 2
/** Las zonas del panel (Ivan, 09/12/2026); el punto de cada una está en el servidor
 *  (backend/app/services/surtido_por_zona.py). «lista»: las sucursales de referencia de la lista. */
export const ZONAS = ['centro', 'carrasco'] as const
export type Zona = (typeof ZONAS)[number]
export type ZonaElegida = Zona | 'lista'
const CLAVE = 'precios.relacionados.conviene.'

/** La zona elegida para una lista, como quedó guardada en este navegador
 *  (Ivan, 09/12/2026: se recuerda por lista); «lista» si no hay o no sirve. */
export function zonaGuardada(valor: string | null | undefined): ZonaElegida {
  return (ZONAS as readonly string[]).includes(valor ?? '') ? (valor as Zona) : 'lista'
}

/** El panel va solo en las listas que se llaman «Mi surtido» (Ivan,
 *  09/12/2026: tiene sentido solo para su lista de surtido), sin importar
 *  mayúsculas, tildes ni espacios de más. */
export function esMiSurtido(nombre: string | null | undefined): boolean {
  const limpio = (nombre ?? '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/\s+/g, ' ').trim()
  return limpio === 'mi surtido'
}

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
  /** Su nombre: de ahí sale el tamaño, para comparar por kilo o por litro. */
  nombre?: string | null
  precio_actual: number | null
  moneda?: string | null
  sucursal_nombre?: string | null
  /** Con una zona elegida: a cuántos km del punto está su sucursal. */
  km?: number | null
}

/** Un producto del surtido, para nombrarlo («le falta: …»): el de Tienda Inglesa. */
export interface ProductoDelSurtido {
  relacion_id: number
  nombre: string
}

/** Un producto de una cadena que se cuenta por kilo, por litro o por unidad (su envase es otro que el de Tienda). */
export interface PorMedida {
  /** El de la cadena («Suprema De Pollo En Bandeja 690 g»). */
  nombre: string
  /** Lo que sale ese producto. */
  precio: number
  medida: 'kg' | 'l' | 'un'
  /** Lo que sale un kilo, un litro o una unidad. */
  porMedida: number
}

/** Un lugar donde comprar el surtido: Tienda Inglesa o una cadena. */
export interface Lugar {
  /** «Tienda Inglesa» o la cadena como viene en sus productos («Ta-Ta», «Geant»…). */
  tienda: string
  /** La sucursal de la cadena (la de sus productos); null en Tienda Inglesa. */
  sucursal: string | null
  /** Con una zona elegida, a cuántos km está esa sucursal (Disco, Devoto y Géant); si no, null. */
  km: number | null
  /** Lo que sale lo que tiene del surtido en pesos (Σ cantidad × precio). */
  total: number
  /** Los productos del surtido que no tiene (no está en esa cadena o no tiene precio), en el orden del surtido. */
  faltantes: ProductoDelSurtido[]
  /** Los que tiene solo en dólares: no se suman, pero no faltan. */
  enDolares: ProductoDelSurtido[]
  /** Lo que sale una unidad de Tienda de cada producto que tiene (por kilo o por litro si el envase es otro), por id de la relación. */
  precios: Record<number, number>
  /** Los que se cuentan por kilo, por litro o por unidad, por id de la relación. */
  porMedida: Record<number, PorMedida>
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

/** Lo que trae el servidor para una zona (GET /relacionados/lista/{id}/zona/{zona}): de cada
 *  cadena de GDU de la lista, su sucursal cercana y el precio de cada producto ahí. */
export interface SurtidoEnLaZona {
  zona: Zona
  cadenas: {
    tienda: string
    sucursal_id: string
    sucursal_nombre: string
    km: number
    /** null: en esa sucursal no lo venden. */
    items: { item_id: number; precio: number | null; precio_lista?: number | null; moneda?: string | null }[]
  }[]
}

/** Las unidades de un producto en el surtido: las suyas o, sin un dato que sirva, 1. */
export function cantidadDe(rel: { cantidad?: number | null }): number {
  const c = rel.cantidad
  return typeof c === 'number' && Number.isFinite(c) && c > 0 ? c : 1
}

/** Cuántos productos del surtido no entran en el total: los que faltan y los que están en dólares. */
export function sinSumar(l: Lugar): number {
  return l.faltantes.length + l.enDolares.length
}

const tienePrecio = (precio: number | null | undefined): precio is number =>
  precio != null && Number.isFinite(precio) && precio > 0

/** El precio que se suma: un número mayor que 0, en pesos; si no, null. */
function enPesos(precio: number | null | undefined, moneda: string | null | undefined): number | null {
  return tienePrecio(precio) && (moneda ?? PESOS) === PESOS ? precio : null
}

/** Si tiene precio, pero en otra moneda (dólares): no se suma, pero no falta. */
function enOtraMoneda(precio: number | null | undefined, moneda: string | null | undefined): boolean {
  return tienePrecio(precio) && (moneda ?? PESOS) !== PESOS
}

const centavos = (n: number) => Math.round(n * 100) / 100

const MEDIDA: Record<Equivalencia['dimension'], PorMedida['medida']> = { g: 'kg', ml: 'l', un: 'un' }

/** El de la cadena contado en la unidad del de Tienda (por kilo o por
 *  litro si el envase es otro): lo que se suma por cada unidad del surtido,
 *  y cómo se contó (null si es el mismo tamaño o no se lee). */
function costoPorUnidadDeTienda(tiNombre: string, nombre: string | null | undefined, tienda: string,
                                precio: number): { costo: number; porMedida: PorMedida | null } {
  const e = nombre ? equivalencia(tiNombre, nombre, tienda) : null
  if (!cambiaLaCuenta(e)) return { costo: precio, porMedida: null }
  return {
    costo: precio * e.factor,
    porMedida: { nombre: nombre!, precio, medida: MEDIDA[e.dimension], porMedida: precioPorMedida(precio, e) },
  }
}

/** «por kilo: $ 639» en la tarjeta de un producto de otra cadena: null si
 *  se cuenta igual que el de Tienda (mismo tamaño, o no se lee). */
export function porMedidaDelPar(tiNombre: string, nombre: string, tienda: string, precio: number | null,
                                moneda: string | null | undefined): PorMedida | null {
  const p = enPesos(precio, moneda)
  return p === null ? null : costoPorUnidadDeTienda(tiNombre, nombre, tienda, p).porMedida
}

/** En «Buscar parecido»: lo que sale el kilo, el litro o la unidad de una
 *  opción si su tamaño se lee, aunque sea el mismo envase que el de Tienda
 *  (para comparar las opciones entre sí). null si no se lee o no es en pesos. */
export function porMedidaDeOpcion(tiNombre: string, nombre: string, tienda: string, precio: number | null,
                                  moneda: string | null | undefined): PorMedida | null {
  const p = enPesos(precio, moneda)
  if (p === null) return null
  let e = equivalencia(tiNombre, nombre, tienda)
  if (!e) {
    // El de Tienda no dice su tamaño (o es de otra clase): el de la opción, solo.
    const propio = leerTamano(nombre, tienda)
    const d = (['g', 'ml', 'un'] as const).find((x) => propio[x] !== undefined)
    e = d ? { factor: 1, dimension: d, cadena: propio[d]! } : null
  }
  return e ? { nombre, precio: p, medida: MEDIDA[e.dimension], porMedida: precioPorMedida(p, e) } : null
}

function lugar(tienda: string, sucursal: string | null, km: number | null, precios: Record<number, number>,
               porMedida: Record<number, PorMedida>, dolares: Set<number>, relaciones: RelacionDelSurtido[]): Lugar {
  let total = 0
  const faltantes: ProductoDelSurtido[] = []
  const enDolares: ProductoDelSurtido[] = []
  for (const r of relaciones) {
    const p = precios[r.id]
    if (p !== undefined) total += cantidadDe(r) * p
    else (dolares.has(r.id) ? enDolares : faltantes).push({ relacion_id: r.id, nombre: r.ti_nombre })
  }
  return { tienda, sucursal, km, total: centavos(total), faltantes, enDolares, precios, porMedida }
}

/** La que más se repite (a igual cantidad, la primera); null si no hay ninguna. */
function laMasRepetida(cuenta: Map<string, { veces: number; km: number | null }>): { nombre: string; km: number | null } | null {
  let mejor: { nombre: string; km: number | null } | null = null
  let veces = 0
  for (const [nombre, c] of cuenta) {
    if (c.veces > veces) {
      mejor = { nombre, km: c.km }
      veces = c.veces
    }
  }
  return mejor
}

/** Primero los completos, del más barato al más caro; después los
 *  incompletos, de al que menos le falta (o tiene en dólares) al que más y,
 *  entre esos, por el total. A igual total, Tienda Inglesa primero y después
 *  por nombre. */
export function compararLugares(a: Lugar, b: Lugar): number {
  return sinSumar(a) - sinSumar(b)
    || a.total - b.total
    || Number(b.tienda === TIENDA_INGLESA) - Number(a.tienda === TIENDA_INGLESA)
    || a.tienda.localeCompare(b.tienda)
}

/** Cuánto sale el surtido en Tienda Inglesa y en cada cadena de la lista, en orden. */
export function lugaresDelSurtido(relaciones: RelacionDelSurtido[], items: ItemDelSurtido[]): Lugar[] {
  const porId = new Map(relaciones.map((r) => [r.id, r]))
  const deTienda: Record<number, number> = {}
  const tiEnDolares = new Set<number>()
  for (const r of relaciones) {
    const precio = r.ti_oferta ?? r.ti_precio
    const p = enPesos(precio, r.ti_moneda)
    if (p !== null) deTienda[r.id] = p
    else if (enOtraMoneda(precio, r.ti_moneda)) tiEnDolares.add(r.id)
  }
  // De cada cadena: el que sale menos de sus productos para cada uno de Tienda, y su sucursal.
  const porCadena = new Map<string, {
    precios: Record<number, number>
    porMedida: Record<number, PorMedida>
    dolares: Set<number>
    sucursales: Map<string, { veces: number; km: number | null }>
  }>()
  for (const it of items) {
    const rel = it.relacion_id == null ? undefined : porId.get(it.relacion_id)
    if (!rel || it.tienda === TIENDA_INGLESA) continue
    let cadena = porCadena.get(it.tienda)
    if (!cadena) {
      cadena = { precios: {}, porMedida: {}, dolares: new Set(), sucursales: new Map() }
      porCadena.set(it.tienda, cadena)
    }
    const sucursal = (it.sucursal_nombre ?? '').trim()
    if (sucursal) {
      const ya = cadena.sucursales.get(sucursal)
      cadena.sucursales.set(sucursal, { veces: (ya?.veces ?? 0) + 1, km: ya?.km ?? it.km ?? null })
    }
    const p = enPesos(it.precio_actual, it.moneda)
    if (p === null) {
      if (enOtraMoneda(it.precio_actual, it.moneda)) cadena.dolares.add(rel.id)
      continue
    }
    const { costo, porMedida } = costoPorUnidadDeTienda(rel.ti_nombre, it.nombre, it.tienda, p)
    const ya = cadena.precios[rel.id]
    if (ya === undefined || costo < ya) {
      cadena.precios[rel.id] = costo
      if (porMedida) cadena.porMedida[rel.id] = porMedida
      else delete cadena.porMedida[rel.id]
    }
  }
  const lugares = [lugar(TIENDA_INGLESA, null, null, deTienda, {}, tiEnDolares, relaciones)]
  for (const [tienda, cadena] of porCadena) {
    const sucursal = laMasRepetida(cadena.sucursales)
    lugares.push(lugar(tienda, sucursal?.nombre ?? null, sucursal?.km ?? null, cadena.precios, cadena.porMedida,
                       cadena.dolares, relaciones))
  }
  return lugares.sort(compararLugares)
}

/** Los productos de la lista con los precios de la zona: los de cada cadena
 *  que trajo el servidor pasan a su sucursal cercana (sin precio si ahí no lo
 *  venden); los demás quedan como están. */
export function itemsEnLaZona<I extends ItemDelSurtido & { id: number }>(items: I[], zona: SurtidoEnLaZona): I[] {
  const cadenas = new Map(zona.cadenas.map((c) => [c.tienda, c]))
  const precios = new Map(zona.cadenas.flatMap((c) => c.items.map((p) => [p.item_id, p] as const)))
  return items.map((it) => {
    const cadena = cadenas.get(it.tienda)
    if (!cadena) return it
    const p = precios.get(it.id)
    return { ...it, precio_actual: p?.precio ?? null, moneda: p?.moneda ?? it.moneda,
             sucursal_nombre: cadena.sucursal_nombre, km: cadena.km }
  })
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
    unicoCompleto: sinSumar(ganador) === 0 && lugares.filter((l) => sinSumar(l) === 0).length === 1,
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

/** «0,5»: los km hasta la sucursal, con un decimal (sin decimales desde 10). */
export function textoKm(km: number): string {
  return km < 9.95 ? km.toFixed(1).replace('.', ',') : String(Math.round(km))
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

/** «A», «A y B» o «A, B y 3 más» (los primeros CUANTOS_SE_NOMBRAN); la lista entera va aparte. */
export function listaCorta(productos: ProductoDelSurtido[], t: Traducir): string {
  const nombres = productos.map((p) => p.nombre)
  if (nombres.length <= 1) return nombres[0] ?? ''
  if (nombres.length === CUANTOS_SE_NOMBRAN) return t(CLAVE + 'listaDos', { a: nombres[0], b: nombres[1] })
  return t(CLAVE + 'listaMas', { a: nombres[0], b: nombres[1], n: nombres.length - CUANTOS_SE_NOMBRAN })
}

/** Lo que se dice abajo de un lugar del ranking: lo que le falta («le
 *  falta: Suprema de Pollo…», «le faltan: A, B y 3 más») y lo que está en
 *  dólares («1 en dólares, no se suma»). `ayuda` lleva la lista entera (al
 *  pasar el mouse); al tocar, el detalle del lugar la muestra. */
export function avisosDelLugar(l: Lugar, t: Traducir): { cual: 'faltan' | 'dolares'; texto: string; ayuda: string }[] {
  const avisos: { cual: 'faltan' | 'dolares'; texto: string; ayuda: string }[] = []
  const todos = (ps: ProductoDelSurtido[]) => ps.map((p) => p.nombre).join(', ')
  if (l.faltantes.length > 0) {
    const count = l.faltantes.length
    avisos.push({ cual: 'faltan', texto: t(CLAVE + 'faltan', { count, productos: listaCorta(l.faltantes, t) }),
                  ayuda: t(CLAVE + 'faltanAyuda', { count, todos: todos(l.faltantes) }) })
  }
  if (l.enDolares.length > 0) {
    const count = l.enDolares.length
    avisos.push({ cual: 'dolares', texto: t(CLAVE + 'dolares', { count }),
                  ayuda: t(CLAVE + 'dolaresAyuda', { count, todos: todos(l.enDolares) }) })
  }
  return avisos
}

/** «por kilo: $ 639», «por litro: $ 45», «por unidad: $ 11». */
export function textoPorMedida(p: PorMedida, t: Traducir): string {
  return t(CLAVE + 'porMedida.' + p.medida, { precio: textoPesos(p.porMedida) })
}

/** La primera letra en minúscula: la frase va después de «En el Centro, ». */
function seguida(frase: string): string {
  return frase.charAt(0).toLocaleLowerCase() + frase.slice(1)
}

/**
 * Lo que dice Valentina, frase por frase (los textos, en precios.relacionados.conviene):
 * 1. Quién gana y lo que sale el surtido ahí; si los dos lugares tienen todo,
 *    en la misma frase, cuánto menos que el otro (o que da lo mismo). Si al
 *    ganador le falta algo, cuál. Con una zona, empieza por ella («En el
 *    Centro, hoy conviene…») y la sucursal va con sus km.
 * 2. Lo que el ganador tiene en dólares (no se suma).
 * 3. Si alguno de los dos no tiene todo: la comparación en lo que tienen los dos.
 * 4. Si el ganador sale menos: los productos que más pesan en esa diferencia.
 * `etiqueta` da el nombre de cada cadena para mostrar («ElDorado» → «El Dorado»).
 */
export function explicar(v: Veredicto, etiqueta: (tienda: string) => string, t: Traducir,
                         zona: ZonaElegida = 'lista'): string[] {
  const { ganador, comparacion: c } = v
  const ahorro = Math.round(c.ahorro)
  const donde = [ganador.sucursal, ganador.km != null ? t(CLAVE + 'aKm', { km: textoKm(ganador.km) }) : null]
    .filter(Boolean).join(', ')
  const valores = {
    // Con la sucursal la primera vez («Ta-Ta (Montevideo)»); después, solo la cadena.
    lugar: etiqueta(ganador.tienda) + (donde ? ` (${donde})` : ''),
    ganador: etiqueta(ganador.tienda),
    otro: etiqueta(c.contra.tienda),
    total: textoPesos(ganador.total),
    ahorro: textoPesos(Math.abs(c.ahorro)),
    pct: textoPorcentaje(c.porcentaje),
  }
  const frases: string[] = []
  if (sinSumar(ganador) === 0 && sinSumar(c.contra) === 0) {
    frases.push(t(CLAVE + (ahorro > 0 ? 'hoy' : 'empate'), valores))
  } else {
    if (ganador.faltantes.length > 0) {
      frases.push(t(CLAVE + 'ninguno', { ...valores, count: ganador.faltantes.length, productos: listaCorta(ganador.faltantes, t) }))
    } else if (ganador.enDolares.length > 0) {
      frases.push(t(CLAVE + 'ningunoEnPesos', valores))
    } else {
      frases.push(t(CLAVE + (v.unicoCompleto ? 'hoyUnico' : 'hoySolo'), valores))
    }
    if (ganador.enDolares.length > 0) {
      frases.push(t(CLAVE + 'dolaresFrase', { count: ganador.enDolares.length, productos: listaCorta(ganador.enDolares, t) }))
    }
    if (c.comunes > 0) {
      const como = ahorro > 0 ? 'enLoComunMenos' : ahorro < 0 ? 'enLoComunMas' : 'enLoComunIgual'
      frases.push(t(CLAVE + como, { ...valores, count: c.comunes }))
    }
  }
  if (ahorro > 0 && c.pesan.length > 0) {
    const productos = c.pesan.map((p) => t(CLAVE + 'productoMenos', { nombre: p.nombre, ahorro: textoPesos(p.ahorro) }))
    frases.push(t(CLAVE + 'pesan', { productos: productos.join(', ') }))
  }
  if (zona !== 'lista') frases[0] = t(CLAVE + 'enLaZona', { donde: t(CLAVE + `zonas.${zona}.en`), frase: seguida(frases[0]) })
  return frases
}
