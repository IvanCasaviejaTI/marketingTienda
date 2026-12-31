// Lo que la base viva de productos propone como par en Productos relacionados (Ivan, 31/12/2026: «quiero una
// plataforma viva e interconectada»; backend/app/services/relacionadas_de_la_base.py). Lo que una búsqueda atada a
// un SKU de Tienda (Valentina) o una persona dio por el mismo producto aparece en la tarjeta de esa relación, y la
// persona dice «Es el mismo» (se guarda como lo que elige en «Buscar gemelos») o «No es». Nunca entra solo.
// Acá lo que no es pantalla: de dónde salió, lo que se manda al guardar y cómo queda la vista.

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
