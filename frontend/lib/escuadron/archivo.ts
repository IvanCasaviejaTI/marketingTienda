/**
 * El archivo del Escuadrón (la biblioteca de la oficina, 14/12/2026). Ivan:
 * «que la biblioteca fuese como una sección de archivo… se guardan los PR que
 * hizo el Escuadrón Lechuza… los correos… los cambios comiteados y las cosas
 * que se resolvieron». Lo que trae el servidor (GET /escuadron/archivo) y lo
 * que se muestra: qué imágenes y links del texto de un PR se dejan, la fecha
 * corta, el estado en palabras y hace cuánto se puso al día.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:escuadron`.
 */

/** Las imágenes que se muestran: las del cuaderno del Escuadrón y las que se suben a GitHub. Lo demás, como link. */
const IMAGENES_DE_CONFIANZA = [
  'https://raw.githubusercontent.com/IvanCasaviejaTI/marketingTienda/',
  'https://github.com/IvanCasaviejaTI/marketingTienda/',
  'https://github.com/user-attachments/',
  'https://user-images.githubusercontent.com/',
  'https://private-user-images.githubusercontent.com/',
]

/** Si una imagen del texto se muestra (solo https y de los lugares de arriba). Pura. */
export function imagenPermitida(src: string | undefined | null): boolean {
  if (!src) return false
  return IMAGENES_DE_CONFIANZA.some(base => src.startsWith(base))
}

/** El link, si es https (se abre aparte); si no, null y queda como texto. Pura. */
export function enlaceSeguro(href: string | undefined | null): string | null {
  if (!href) return null
  try {
    const url = new URL(href)
    return url.protocol === 'https:' ? url.toString() : null
  } catch {
    return null
  }
}

/** El link de lo que dejó alguien: solo una ruta de la plataforma («/clientes-vip»); si no, null y va sin link. Pura. */
export function enlaceInterno(enlace: string | undefined | null): string | null {
  if (!enlace || !enlace.startsWith('/') || enlace.startsWith('//') || enlace.includes('\\')) return null
  return enlace
}

/** Si el link de lo que dejó alguien es el de la salud de la plataforma en la oficina («/escuadron#salud», el que deja
 *  la prueba de la mañana). Desde el 30/12/2026 la salud se abre en una ventana (antes era un recuadro de la página y
 *  el link bajaba hasta ahí): ese link la abre ahí mismo, sin salir de la oficina. Pura. */
export function abreLaSalud(enlace: string | undefined | null): boolean {
  const interno = enlaceInterno(enlace)
  if (!interno) return false
  const [ruta, ancla] = interno.split('#')
  return ancla === 'salud' && ruta.split('?')[0].replace(/\/+$/, '') === '/escuadron'
}

/** «14/12/2026», en la hora de Montevideo (UTC−3, sin horario de verano). Pura. */
export function fechaCorta(iso: string | null | undefined): string {
  if (!iso) return ''
  const t = Date.parse(iso)
  if (Number.isNaN(t)) return ''
  const d = new Date(t - 3 * 3600_000)
  const dos = (n: number) => String(n).padStart(2, '0')
  return `${dos(d.getUTCDate())}/${dos(d.getUTCMonth() + 1)}/${d.getUTCFullYear()}`
}

/** «8:05», en la hora de Montevideo. Pura. */
export function horaCorta(iso: string | null | undefined): string {
  if (!iso) return ''
  const t = Date.parse(iso)
  if (Number.isNaN(t)) return ''
  const d = new Date(t - 3 * 3600_000)
  return `${d.getUTCHours()}:${String(d.getUTCMinutes()).padStart(2, '0')}`
}

export type EstadoDelPr = 'publicado' | 'abierto' | 'cerrado'

/** Lo que pasó con un PR (las palabras las pone la pantalla: Publicado, Esperando a Ivan, Descartado). Pura. */
export function estadoDelPr(estado: string): EstadoDelPr | null {
  return estado === 'publicado' || estado === 'abierto' || estado === 'cerrado' ? estado : null
}

/** Hace cuánto (para «Puesto al día hace 5 minutos»): la unidad y cuántas; las palabras las pone la pantalla. Pura. */
export function haceCuanto(iso: string | null | undefined, ahora: Date): { unidad: 'recien' | 'minutos' | 'horas' | 'dias'; n: number } | null {
  if (!iso) return null
  const t = Date.parse(iso)
  if (Number.isNaN(t)) return null
  const min = Math.max(0, Math.floor((ahora.getTime() - t) / 60_000))
  if (min < 1) return { unidad: 'recien', n: 0 }
  if (min < 60) return { unidad: 'minutos', n: min }
  const horas = Math.floor(min / 60)
  if (horas < 24) return { unidad: 'horas', n: horas }
  return { unidad: 'dias', n: Math.floor(horas / 24) }
}

/** Cuántos faltan para ver todo (para «Ver más»). Pura. */
export function faltan(total: number, vistos: number): number {
  return Math.max(0, total - vistos)
}
