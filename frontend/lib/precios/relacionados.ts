// Productos relacionados (Ivan, 03/12/2026, pedido de Santiago de pricing):
// lo que no es pantalla. Quién es el mismo producto lo decide el backend
// (backend/app/services/relacionados.py); acá se elige, se filtra y se arma
// lo que se muestra.

import { cambioDeMoneda, primero } from './cambios'

export interface CandidatoGemelo {
  tienda: string
  cadena: string
  nombre: string
  /** null: no está cargado en la sucursal de referencia. */
  precio: number | null
  precio_lista: number | null
  moneda: string
  sku: string | null
  barcode: string | null
  marca: string | null
  url: string
  sucursal_id: string | null
  sucursal_nombre: string | null
  sucursales: number
  termino: string
  coincidencia: number
  detalle: DetalleCoincidencia
  ia: boolean | null
  foto: 'igual' | 'distinta' | 'sin_foto' | null
  por_que: string | null
  imagen: string | null
  sugerido: boolean
  como: 'codigo' | 'ia' | 'parecido' | 'a_mano' | 'ficha'
  /** Si está en la ficha de la cadena, cómo se confirmó ahí (07/12/2026). */
  ficha?: string | null
}

export interface DetalleCoincidencia {
  nombre: number
  marca: boolean | null
  variante: boolean
  faltan: string[]
  tamano: boolean | null
  codigo: boolean | null
  precio: number | null
}

/** Una publicación, de una cadena y sucursal. */
export function claveCandidato(c: { tienda: string; sku: string | null; nombre: string; sucursal_id: string | null }): string {
  return `${c.tienda}::${c.sku ?? c.nombre}::${c.sucursal_id ?? ''}`
}

/** Los que vienen tildados: los que sugiere el backend (uno por tienda). */
export function elegidosIniciales(candidatos: CandidatoGemelo[]): Set<string> {
  return new Set(candidatos.filter((c) => c.sugerido).map(claveCandidato))
}

/** Lo que la persona le corrige a Valentina al guardar los gemelos (para que
 *  aprenda, 15/12/2026): los que ella propuso (dijo que es el mismo) y la
 *  persona destildó. Van al servidor con lo que se guarda. */
export function propuestosDescartados(
  candidatos: CandidatoGemelo[],
  elegidos: Set<string>,
): { tienda: string; nombre: string; sku: string | null; por_que: string | null }[] {
  return candidatos
    .filter((c) => c.sugerido && c.ia === true && !elegidos.has(claveCandidato(c)))
    .map((c) => ({ tienda: c.tienda, nombre: c.nombre, sku: c.sku, por_que: c.por_que }))
}

/** Tildar uno deja uno solo por tienda: la misma tienda no vende dos veces
 *  el mismo producto. Destildar lo saca. */
export function alternar(elegidos: Set<string>, candidatos: CandidatoGemelo[], clave: string): Set<string> {
  const nuevo = new Set(elegidos)
  if (nuevo.has(clave)) {
    nuevo.delete(clave)
    return nuevo
  }
  const c = candidatos.find((x) => claveCandidato(x) === clave)
  if (!c) return nuevo
  for (const otro of candidatos) {
    if (otro.tienda === c.tienda) nuevo.delete(claveCandidato(otro))
  }
  nuevo.add(clave)
  return nuevo
}

/** Los candidatos de cada tienda, las tiendas en el orden en que llegan
 *  (primero las que tienen sugerido). */
export function porTienda(candidatos: CandidatoGemelo[]): { tienda: string; candidatos: CandidatoGemelo[] }[] {
  const grupos = new Map<string, CandidatoGemelo[]>()
  for (const c of candidatos) {
    const lista = grupos.get(c.tienda) ?? []
    lista.push(c)
    grupos.set(c.tienda, lista)
  }
  return Array.from(grupos, ([tienda, lista]) => ({ tienda, candidatos: lista }))
}

/** Por qué coincide, en palabras, para el cartelito del porcentaje. */
export function motivos(d: DetalleCoincidencia): string[] {
  const salida: string[] = [`Nombre ${d.nombre} %`]
  if (d.marca !== null) salida.push(d.marca ? 'Misma marca' : 'Otra marca')
  if (!d.variante) salida.push('Otra variante')
  if (d.tamano !== null) salida.push(d.tamano ? 'Mismo tamaño' : 'Otro tamaño')
  if (d.faltan.length) salida.push(`Le falta: ${d.faltan.join(', ')}`)
  if (d.codigo !== null) salida.push(d.codigo ? 'Mismo código de barras' : 'Otro código de barras')
  if (d.precio !== null) salida.push(d.precio >= 75 ? 'Precio parecido' : 'Precio muy distinto')
  return salida
}

/** El color del porcentaje: verde desde 85, ámbar desde 60, gris abajo. */
export function tonoCoincidencia(pct: number | null): 'alto' | 'medio' | 'bajo' {
  if (pct === null) return 'bajo'
  if (pct >= 85) return 'alto'
  if (pct >= 60) return 'medio'
  return 'bajo'
}

/** Sin tildes ni mayúsculas, para buscar. */
export function normalizar(texto: string): string {
  return texto.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim()
}

/** «R-000123», «r123», «123» o «R-123» → 123; null si no es un código. */
export function numeroDeCodigo(q: string): number | null {
  const m = /^\s*(?:r\s*-?\s*)?(\d{1,9})\s*$/i.exec(q)
  return m ? Number(m[1]) : null
}

export interface RelacionParaFiltrar {
  id: number
  codigo: string
  ti_sku: string
  ti_nombre: string
}

export interface ItemParaFiltrar {
  relacion_id?: number | null
  nombre: string
  tienda: string
}

/** Si la relación sale en la búsqueda de la pestaña: por su código
 *  (R-000123, con o sin ceros), por el SKU de Tienda, o por el nombre de
 *  Tienda o de alguno de sus productos de las otras cadenas. */
export function coincideBusqueda(q: string, rel: RelacionParaFiltrar, items: ItemParaFiltrar[]): boolean {
  const texto = normalizar(q)
  if (!texto) return true
  const numero = numeroDeCodigo(q)
  if (numero !== null && (numero === rel.id || String(numero) === rel.ti_sku.replace(/^0+/, ''))) return true
  if (/^\s*r\s*-?\s*\d+\s*$/i.test(q)) return false // pidió un código y no es este
  const palabras = texto.split(/\s+/)
  const enTexto = (t: string) => palabras.every((p) => normalizar(t).includes(p))
  return enTexto(rel.ti_nombre) || items.some((it) => it.relacion_id === rel.id && enTexto(`${it.nombre} ${it.tienda}`))
}

/** Si alguna relación de la lista sale en la búsqueda (sin buscar nada, no):
 *  las listas arrancan plegadas y se abren solas las que tienen lo buscado
 *  (08/12/2026). Los productos se agrupan una vez: el piloto tiene 416
 *  relaciones y 1.432 productos, y se mira en cada letra. */
export function coincideLaLista(q: string, relaciones: RelacionParaFiltrar[], items: ItemParaFiltrar[]): boolean {
  if (!normalizar(q)) return false
  const porRelacion = agruparPorRelacion(items)
  return relaciones.some((r) => coincideBusqueda(q, r, porRelacion.get(r.id) ?? []))
}

// Filtrar y ordenar por coincidencia (Ivan, 08/12/2026: «necesitamos revisar
// lo que sea con score alto y lo que sea con score bajo, agregar un filtro
// para eso para poder ordenar los que tengan score bajo o alto y estaría
// bueno poder descargar en un Excel también»). El «score» de una relación es
// el de su par MÁS dudoso: la menor coincidencia entre sus productos de las
// otras cadenas (los que no tienen porcentaje no cuentan).

export type RangoCoincidencia = 'baja' | 'media' | 'alta'
export type OrdenRelaciones = 'como_siempre' | 'baja_primero' | 'alta_primero'
export const RANGOS_DE_COINCIDENCIA: RangoCoincidencia[] = ['baja', 'media', 'alta']
export const ORDENES_DE_RELACIONES: OrdenRelaciones[] = ['como_siempre', 'baja_primero', 'alta_primero']

/** Cómo se miran las relaciones de una lista: los rangos tildados (ninguno:
 *  todos), el orden y las cadenas tildadas (ninguna: todas). */
export interface VistaRelaciones {
  rangos: RangoCoincidencia[]
  orden: OrdenRelaciones
  /** Solo los productos de Tienda con algún par en estas cadenas (Ivan,
   *  08/12/2026: «sigo sin ver las nuevas empresas»). */
  cadenas?: string[]
}

export const VISTA_DE_SIEMPRE: VistaRelaciones = { rangos: [], orden: 'como_siempre', cadenas: [] }

/** Si la vista filtra o reordena algo. */
export function vistaCambiada(vista: VistaRelaciones): boolean {
  return vista.rangos.length > 0 || vista.orden !== 'como_siempre' || (vista.cadenas?.length ?? 0) > 0
}

/** Si la vista deja afuera alguna relación (el orden solo no deja afuera nada). */
export function vistaFiltra(vista: VistaRelaciones): boolean {
  return vista.rangos.length > 0 || (vista.cadenas?.length ?? 0) > 0
}

/** Cuántos filtros hay puestos, para el botón cerrado («Filtrar (2)»; Ivan,
 *  09/12/2026: los filtros arrancan cerrados y se abren cuando él quiere
 *  filtrar): cada cadena tildada, cada rango de coincidencia y el orden si
 *  no es el de siempre. La sucursal de referencia no es un filtro. */
export function filtrosActivos(vista: VistaRelaciones): number {
  return (vista.cadenas?.length ?? 0) + vista.rangos.length + (vista.orden !== 'como_siempre' ? 1 : 0)
}

/** Las cadenas de la lista con cuántos productos de Tienda tienen par en
 *  cada una, de más a menos (a igual cantidad, por nombre). */
export function cadenasDeLaLista(items: { relacion_id?: number | null; tienda: string }[]): { tienda: string; productos: number }[] {
  const porCadena = new Map<string, Set<number>>()
  for (const it of items) {
    if (it.relacion_id == null) continue
    const rels = porCadena.get(it.tienda) ?? new Set<number>()
    rels.add(it.relacion_id)
    porCadena.set(it.tienda, rels)
  }
  return Array.from(porCadena, ([tienda, rels]) => ({ tienda, productos: rels.size }))
    .sort((a, b) => b.productos - a.productos || a.tienda.localeCompare(b.tienda))
}

/** Tildar o destildar una cadena. */
export function alternarCadena(vista: VistaRelaciones, tienda: string): VistaRelaciones {
  const tildadas = vista.cadenas ?? []
  return { ...vista, cadenas: tildadas.includes(tienda) ? tildadas.filter((c) => c !== tienda) : [...tildadas, tienda] }
}

/** La menor coincidencia de los pares de una relación; null si ninguno tiene. */
export function menorCoincidencia(pares: { coincidencia?: number | null }[]): number | null {
  let menor: number | null = null
  for (const it of pares) {
    if (it.coincidencia == null) continue
    if (menor === null || it.coincidencia < menor) menor = it.coincidencia
  }
  return menor
}

/** Baja: menos de 70 %; media: de 70 a 89 %; alta: 90 % o más. */
export function rangoDeCoincidencia(pct: number | null): RangoCoincidencia | null {
  if (pct === null) return null
  if (pct >= 90) return 'alta'
  if (pct >= 70) return 'media'
  return 'baja'
}

/** Tildar o destildar un rango (quedan en el orden de siempre: baja, media, alta). */
export function alternarRango(vista: VistaRelaciones, rango: RangoCoincidencia): VistaRelaciones {
  const tildados = vista.rangos.includes(rango) ? vista.rangos.filter((r) => r !== rango) : [...vista.rangos, rango]
  return { ...vista, rangos: RANGOS_DE_COINCIDENCIA.filter((r) => tildados.includes(r)) }
}

/** Los productos de cada relación, agrupados una sola vez. */
export function agruparPorRelacion<I extends { relacion_id?: number | null }>(items: I[]): Map<number, I[]> {
  const m = new Map<number, I[]>()
  for (const it of items) {
    if (it.relacion_id == null) continue
    const pares = m.get(it.relacion_id)
    if (pares) pares.push(it)
    else m.set(it.relacion_id, [it])
  }
  return m
}

/**
 * Las relaciones como se ven en la lista (y como se bajan en el Excel): las
 * que salen en el buscador, con algún par en las cadenas tildadas y en los
 * rangos tildados (una sin porcentaje no
 * entra en ninguno), en el orden elegido (las sin porcentaje, al final; a
 * igual coincidencia, como estaban) y, si se pide, primero las que cumplen
 * `primeroSi` (las que cambiaron de precio desde el día del link del mail).
 */
export function relacionesALaVista<R extends RelacionParaFiltrar, I extends ItemParaFiltrar & { coincidencia?: number | null }>(
  relaciones: R[],
  porRelacion: Map<number, I[]>,
  filtro: string,
  vista: VistaRelaciones,
  primeroSi?: (pares: I[]) => boolean,
): R[] {
  const pares = (r: R) => porRelacion.get(r.id) ?? []
  let salida = relaciones.filter((r) => coincideBusqueda(filtro, r, pares(r)))
  const cadenas = vista.cadenas ?? []
  if (cadenas.length) salida = salida.filter((r) => pares(r).some((it) => cadenas.includes(it.tienda)))
  if (vista.rangos.length) {
    salida = salida.filter((r) => {
      const rango = rangoDeCoincidencia(menorCoincidencia(pares(r)))
      return rango !== null && vista.rangos.includes(rango)
    })
  }
  if (vista.orden !== 'como_siempre') {
    const signo = vista.orden === 'baja_primero' ? 1 : -1
    const conPct = salida.map((r, i) => ({ r, i, pct: menorCoincidencia(pares(r)) }))
    conPct.sort((a, b) => {
      if (a.pct === null || b.pct === null) return a.pct === b.pct ? a.i - b.i : a.pct === null ? 1 : -1
      return (a.pct - b.pct) * signo || a.i - b.i
    })
    salida = conPct.map((x) => x.r)
  }
  return primeroSi ? primero(salida, (r) => primeroSi(pares(r))) : salida
}

/** Si un producto de otra cadena está de oferta: su precio de lista es más alto. */
export function estaDeOferta(it: { precio_actual: number | null; precio_lista: number | null }): boolean {
  return it.precio_actual !== null && it.precio_lista !== null && it.precio_lista > it.precio_actual
}

export interface RelacionParaExportar {
  id: number
  codigo: string
  ti_sku: string
  ti_nombre: string
  ti_precio: number | null
  ti_oferta: number | null
  ti_moneda: string
  ti_gtin: string | null
}

export interface ItemParaExportar {
  id: number
  relacion_id?: number | null
  tienda: string
  sku: string | null
  nombre: string
  url: string
  barcode?: string | null
  precio_actual: number | null
  moneda: string
  sucursal_nombre: string | null
  coincidencia?: number | null
  como?: string | null
  foto_distinta?: boolean | null
  imagen?: string | null
}

const COMO_EXPORTADO: Record<string, string> = {
  codigo: 'Por código', ia: 'Valentina con las fotos', parecido: 'Por parecido', a_mano: 'A mano',
  revisar: 'Para revisar', foto: 'Mismo código y misma foto', ficha: 'Por la ficha',
}

/**
 * Las relaciones de una lista para bajarlas en un Excel y revisarlas (Ivan,
 * 08/12/2026: «revisá todos los productos»): una fila por par, el producto de
 * Tienda y su par en una cadena, con los links y las fotos para mirarlos. Una
 * relación sin pares sale igual, con las columnas de la cadena vacías.
 */
export function filasDeRelaciones(
  relaciones: RelacionParaExportar[],
  items: ItemParaExportar[],
  linkDeTienda: (sku: string) => string | undefined,
): Record<string, string | number | null>[] {
  const porRelacion = new Map<number, ItemParaExportar[]>()
  for (const it of items) {
    if (!it.relacion_id) continue
    porRelacion.set(it.relacion_id, [...(porRelacion.get(it.relacion_id) ?? []), it])
  }
  const filas: Record<string, string | number | null>[] = []
  for (const rel of relaciones) {
    const tienda = {
      'Código': rel.codigo,
      'SKU Tienda': rel.ti_sku,
      'Producto Tienda': rel.ti_nombre,
      'Precio Tienda': rel.ti_oferta ?? rel.ti_precio,
      'Moneda Tienda': rel.ti_moneda,
      'Código de barras Tienda': rel.ti_gtin,
      'Link Tienda': linkDeTienda(rel.ti_sku) ?? null,
    }
    const pares = porRelacion.get(rel.id) ?? []
    if (pares.length === 0) {
      filas.push({ ...tienda, 'Cadena': null, 'Número en la cadena': null, 'Producto en la cadena': null })
      continue
    }
    for (const it of pares) {
      filas.push({
        ...tienda,
        'Cadena': it.tienda,
        'Número en la cadena': it.sku,
        'Producto en la cadena': it.nombre,
        'Código de barras cadena': it.barcode ?? null,
        'Precio cadena': it.precio_actual,
        'Moneda cadena': it.moneda,
        'Sucursal': it.sucursal_nombre,
        'Coincidencia %': it.coincidencia ?? null,
        'Cómo se relacionó': it.como ? COMO_EXPORTADO[it.como] ?? it.como : null,
        'Otra foto': it.foto_distinta === true ? 'sí' : it.foto_distinta === false ? 'no' : null,
        'Link cadena': it.url,
        'Foto cadena': it.imagen ?? null,
        'ID relación': rel.id,
        'ID ítem': it.id,
      })
    }
  }
  return filas
}

/** De cuánto a cuánto cambió (si se sabe): «▼ 165 → 155». Si pasó de pesos a
 *  dólares (o al revés) no subió ni bajó: 'moneda' (de $ 22.099 a U$S 539 no
 *  es una baja; son otra moneda). */
export function cambio(it: {
  precio_actual: number | null
  moneda?: string | null
  antes: { precio: number; moneda?: string | null } | null
}): 'sube' | 'baja' | 'moneda' | null {
  if (!it.antes || it.precio_actual === null) return null
  if (cambioDeMoneda(it.antes.moneda, it.moneda)) return 'moneda'
  if (it.antes.precio === it.precio_actual) return null
  return it.precio_actual > it.antes.precio ? 'sube' : 'baja'
}

// «Buscar gemelos» con indicaciones para Valentina (Ivan, 09/12/2026, por
// non food): además del mismo producto, uno de otra marca que sirve igual
// (los aires acondicionados), con lo que Valentina tiene que tener en cuenta.

/** Qué busca «Buscar gemelos»: el mismo producto (lo de siempre) o uno de
 *  otra marca que sirve igual. */
export type ModoGemelos = 'mismo' | 'equivalente'

/** Letras de las indicaciones para Valentina (las mismas que acepta el servidor). */
export const TOPE_INDICACIONES = 300

/** Lo que se suma al pedido de gemelos: nada para el mismo producto (el pedido
 *  de siempre); con «equivalente», el modo y las indicaciones sin espacios de
 *  más en las puntas y hasta TOPE_INDICACIONES letras (null si no dijo nada). */
export function pedidoDeGemelos(
  modo?: ModoGemelos,
  indicaciones?: string | null,
): { modo?: ModoGemelos; indicaciones?: string | null } {
  if (modo !== 'equivalente') return {}
  const texto = (indicaciones ?? '').trim().slice(0, TOPE_INDICACIONES).trim()
  return { modo, indicaciones: texto || null }
}

/** Lo que dijo Valentina de un candidato, para la fila: en «equivalente»,
 *  si sirve o no (con el porqué); en el mismo producto, si es el mismo. */
export function veredicto(
  c: Pick<CandidatoGemelo, 'ia' | 'por_que'>,
  modo: ModoGemelos,
): { tono: 'si' | 'no'; clave: string; por_que: string | null } | null {
  if (c.ia === null || c.ia === undefined) return null
  const si = c.ia === true
  const clave = modo === 'equivalente'
    ? (si ? 'precios.relacionados.equivalente.sirve' : 'precios.relacionados.equivalente.noSirve')
    : (si ? 'precios.relacionados.esElMismo' : 'precios.relacionados.noEsElMismo')
  // En el mismo producto el porqué se muestra solo si no es (como siempre).
  return { tono: si ? 'si' : 'no', clave, por_que: modo === 'equivalente' || !si ? c.por_que : null }
}
