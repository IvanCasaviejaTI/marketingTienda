// Lo que la base viva de productos propone como par en Productos relacionados (Ivan, 31/12/2026: «quiero una
// plataforma viva e interconectada»; backend/app/services/relacionadas_de_la_base.py). Lo que una búsqueda atada a
// un SKU de Tienda (Valentina) o una persona dio por el mismo producto aparece en la tarjeta de esa relación, y la
// persona dice «Es el mismo» (se guarda como lo que elige en «Buscar gemelos») o «No es». Nunca entra solo.
// Acá lo que no es pantalla: de dónde salió, lo que se manda al guardar y cómo queda la vista.
//
// «Buscar gemelos» (02/01/2027) ofrece lo mismo antes de ir a las cadenas: arriba, tildado y listo para guardar sin
// esperar; cuando llega la búsqueda, lo que trajo repetido de la base no aparece dos veces (juntarConLaBase) y sigue
// habiendo uno solo tildado por cadena (alternarConLaBase). Se guarda solo si la persona toca «Guardar».

import { claveCandidato, type CandidatoGemelo } from './relacionados'

/** Si se puede comprar, como lo publica la cadena (base_viva.SI, NO, SIN_DATO). */
export type Disponible = 'si' | 'no' | 'sin dato'

export interface SugerenciaDeLaBase {
  /** «<cadena>:<código>»: el producto en la base. */
  id: string
  tienda: string
  nombre: string
  marca: string | null
  /** El número de la cadena (null si la cadena no da ninguno). */
  sku: string | null
  barcode: string | null
  url: string
  imagen: string | null
  precio: number | null
  precio_lista: number | null
  moneda: string
  /** Cuándo se vio ese precio (con zona). */
  visto_en: string | null
  disponible: Disponible
  /** Desde qué día (AAAA-MM-DD, de Montevideo) tiene ese precio. */
  precio_sin_cambios_desde: string | null
  /** Quién lo dio por el mismo: Valentina en una búsqueda o una persona. */
  quien: 'ia' | 'persona'
  /** Cuándo (con zona). */
  fecha: string | null
  por_que: string | null
  /** Cómo entra a la lista si la persona dice que es el mismo. */
  como: 'ia' | 'a_mano'
}

/** Lo que propone la base, por id de relación (las que no tienen nada no vienen). */
export type SugerenciasPorRelacion = Record<string, SugerenciaDeLaBase[]>

const UY = 'America/Montevideo'

/** «30/12»: el día y el mes de un momento en Montevideo (nunca el día UTC). null si no hay o no se entiende. */
export function diaYMesUy(iso: string | null | undefined): string | null {
  if (!iso) return null
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return null
  const partes = new Intl.DateTimeFormat('es-UY', { timeZone: UY, day: '2-digit', month: '2-digit' }).formatToParts(d)
  const de = (tipo: string) => partes.find((p) => p.type === tipo)?.value ?? ''
  return `${de('day')}/${de('month')}`
}

/** «20/12/2026» de un día «2026-12-20» (ya es de Montevideo: no se corre de zona). null si no es un día. */
export function diaCompleto(dia: string | null | undefined): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dia ?? '')
  return m ? `${m[3]}/${m[2]}/${m[1]}` : null
}

/** De dónde salió, para el texto: la clave de la traducción y la fecha. */
export function origen(s: Pick<SugerenciaDeLaBase, 'quien' | 'fecha'>): { clave: string; fecha: string | null } {
  const fecha = diaYMesUy(s.fecha)
  const quien = s.quien === 'persona' ? 'dePersona' : 'deBusqueda'
  return { clave: `precios.relacionados.base.${quien}${fecha ? '' : 'SinFecha'}`, fecha }
}

/** Lo que va a POST /relacionados cuando la persona dice «Es el mismo»: la publicación, cómo entra y lo que había
 *  dicho Valentina (`ia`: si la dio ella; así, si la persona la saca después, se lo dice). */
export function paraGuardar(s: SugerenciaDeLaBase) {
  return {
    tienda: s.tienda, nombre: s.nombre, precio: s.precio, precio_lista: s.precio_lista, moneda: s.moneda,
    sku: s.sku, barcode: s.barcode, marca: s.marca, url: s.url, imagen: s.imagen, como: s.como,
    ia: s.quien === 'ia' ? true : null, por_que: s.por_que,
  }
}

/** Las relaciones que se le piden al servidor: las de la página, sin repetir y en orden («3,7,12»). Vacío si no
 *  hay ninguna. */
export function relacionesParaPedir(ids: number[]): string {
  return Array.from(new Set(ids)).sort((a, b) => a - b).join(',')
}

/** Lo que contestó el servidor para las `pedidas`, sobre lo que ya había: las que no vinieron quedan sin nada. */
export function conLasQueLlegaron(antes: SugerenciasPorRelacion, pedidas: string, llegaron: SugerenciasPorRelacion): SugerenciasPorRelacion {
  const salida: SugerenciasPorRelacion = { ...antes }
  for (const id of pedidas.split(',').filter(Boolean)) salida[id] = llegaron[id] ?? []
  return salida
}

/** Sin esa sugerencia (la persona dijo que es o que no es). */
export function sinSugerencia(antes: SugerenciasPorRelacion, relacionId: number, id: string): SugerenciasPorRelacion {
  const clave = String(relacionId)
  if (!antes[clave]) return antes
  return { ...antes, [clave]: antes[clave].filter((s) => s.id !== id) }
}

// ── «Buscar gemelos»: lo de la base antes de ir a las cadenas (02/01/2027) ──

/** Lo que ofrece la base en «Buscar gemelos», con el mismo producto si la búsqueda en las cadenas también lo trajo
 *  (ahí vale su precio de la sucursal de referencia y lo que vio Valentina). */
export interface OfrecidoDeLaBase {
  s: SugerenciaDeLaBase
  vivo: CandidatoGemelo | null
}

/** La clave para tildarlo (no choca con las de los candidatos de la búsqueda: claveCandidato). */
export function claveDeLaBase(s: Pick<SugerenciaDeLaBase, 'id'>): string {
  return `base:${s.id}`
}

/** El link sin lo que va después de «?» ni la barra del final (como _sin_query en el servidor). */
function sinQuery(url: string | null | undefined): string {
  if (!url) return ''
  try {
    const u = new URL(url.trim())
    return `${u.protocol}//${u.host}${u.pathname.replace(/\/+$/, '')}`
  } catch {
    return ''
  }
}

/** Si son la misma publicación: la misma cadena y el mismo número, o el mismo link (la sucursal no cuenta). Como
 *  relacionadas_de_la_base.ya_esta en el servidor. */
export function mismaPublicacion(
  a: { tienda: string; sku: string | null; url: string | null },
  b: { tienda: string; sku: string | null; url: string | null },
): boolean {
  if (a.tienda !== b.tienda) return false
  if (a.sku && b.sku && a.sku.trim() === b.sku.trim()) return true
  const link = sinQuery(a.url)
  return !!link && link === sinQuery(b.url)
}

/** Lo de la base y lo que encontró la búsqueda, para elegir: la base arriba (con su par de la búsqueda, si lo trajo:
 *  el sugerido o el primero) y abajo los candidatos que la base no tenía. Así nada aparece dos veces. */
export function juntarConLaBase(
  base: SugerenciaDeLaBase[], candidatos: CandidatoGemelo[],
): { deLaBase: OfrecidoDeLaBase[]; candidatos: CandidatoGemelo[] } {
  const usados = new Set<CandidatoGemelo>()
  const deLaBase = base.map((s) => {
    const iguales = candidatos.filter((c) => !usados.has(c) && mismaPublicacion(s, c))
    for (const c of iguales) usados.add(c)
    return { s, vivo: iguales.find((c) => c.sugerido) ?? iguales[0] ?? null }
  })
  return { deLaBase, candidatos: candidatos.filter((c) => !usados.has(c)) }
}

/** La cadena de cada clave que se puede tildar (lo de la base y los candidatos). */
function cadenas(base: SugerenciaDeLaBase[], candidatos: CandidatoGemelo[]): Map<string, string> {
  const salida = new Map<string, string>()
  for (const s of base) salida.set(claveDeLaBase(s), s.tienda)
  for (const c of candidatos) salida.set(claveCandidato(c), c.tienda)
  return salida
}

/** Tildar uno deja uno solo por cadena, entre lo de la base y lo de la búsqueda (como `alternar`: la misma cadena no
 *  vende dos veces el mismo producto); destildarlo lo saca. */
export function alternarConLaBase(
  elegidos: Set<string>, base: SugerenciaDeLaBase[], candidatos: CandidatoGemelo[], clave: string,
): Set<string> {
  const nuevo = new Set(elegidos)
  if (nuevo.has(clave)) {
    nuevo.delete(clave)
    return nuevo
  }
  const deCada = cadenas(base, candidatos)
  const cadena = deCada.get(clave)
  if (cadena === undefined) return nuevo
  deCada.forEach((otra, k) => {
    if (otra === cadena) nuevo.delete(k)
  })
  nuevo.add(clave)
  return nuevo
}

/** Al llegar lo de la base: viene tildado (ya es uno por cadena, primero lo de una persona), salvo en las cadenas
 *  donde ya hay algo tildado. */
export function conLaBaseTildada(
  elegidos: Set<string>, base: SugerenciaDeLaBase[], candidatos: CandidatoGemelo[],
): Set<string> {
  const deCada = cadenas(base, candidatos)
  const conAlgo = new Set(Array.from(elegidos, (k) => deCada.get(k)).filter(Boolean))
  const nuevo = new Set(elegidos)
  for (const s of base) {
    if (conAlgo.has(s.tienda)) continue
    nuevo.add(claveDeLaBase(s))
    conAlgo.add(s.tienda)
  }
  return nuevo
}

/** Al llegar la búsqueda (`candidatos`: los que la base no tenía, de juntarConLaBase): queda lo tildado de la base y
 *  se tildan los sugeridos de las cadenas que no tienen nada tildado. Lo que la persona destildó de la base no
 *  vuelve. */
export function alLlegarLaBusqueda(
  elegidos: Set<string>, base: SugerenciaDeLaBase[], candidatos: CandidatoGemelo[],
): Set<string> {
  const nuevo = new Set(base.map(claveDeLaBase).filter((k) => elegidos.has(k)))
  const conAlgo = new Set(base.filter((s) => nuevo.has(claveDeLaBase(s))).map((s) => s.tienda))
  for (const c of candidatos) {
    if (!c.sugerido || conAlgo.has(c.tienda)) continue
    nuevo.add(claveCandidato(c))
    conAlgo.add(c.tienda)
  }
  return nuevo
}

/** Lo que va a POST /relacionados por uno de la base que se eligió. Si la búsqueda también lo trajo, esa
 *  publicación (el precio y la sucursal de ahora, lo que vio Valentina), sin bajarla a «por parecido» si la base ya
 *  lo daba por el mismo; si no, la de la base (paraGuardar). */
export function publicacionDeLaBase(o: OfrecidoDeLaBase) {
  const c = o.vivo
  if (!c) return { ...paraGuardar(o.s), sucursal_id: null, sucursal_nombre: null, termino: null, foto: null }
  return {
    tienda: c.tienda, nombre: c.nombre, precio: c.precio, precio_lista: c.precio_lista, moneda: c.moneda, sku: c.sku,
    barcode: c.barcode, marca: c.marca, url: c.url, sucursal_id: c.sucursal_id, sucursal_nombre: c.sucursal_nombre,
    termino: c.termino, como: c.como === 'parecido' ? o.s.como : c.como, imagen: c.imagen ?? o.s.imagen, foto: c.foto,
    ia: c.ia ?? (o.s.quien === 'ia' ? true : null), por_que: c.por_que ?? o.s.por_que,
  }
}
