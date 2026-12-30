// ---------------------------------------------------------------------------
// Las sugerencias (0137): las agencias (y cualquiera) proponen y ven en qué quedó.
//
// Ivan (25/11/2026, H-082 del cuaderno; OK el 30/12/2026): «una sección o botón
// de Sugerencias donde las agencias puedan dejar comentarios. Cada sugerencia
// tendría un estado visible (Recibida, En evaluación, Implementada), así ven
// que su aporte se tiene en cuenta. Sirve para priorizar con información real
// de quienes la usan».
//
// Las reglas las cuida el servidor (backend/app/services/sugerencias.py): dejar
// una lo puede cualquiera; cada uno ve las suyas (la agencia, también las de su
// agencia); verlas todas y cambiarles el estado pide `sugerencias.gestionar`.
// Acá está lo de la pantalla, puro, para probarlo sin levantar nada
// (sugerencias.test.ts).
// ---------------------------------------------------------------------------

import type { CurrentUser } from '../types'
import { puedeEntrar } from './acceso'
import { esExterno, rutaDeExterno } from './externos'

export type EstadoSugerencia = 'recibida' | 'en_evaluacion' | 'implementada' | 'no_por_ahora'

/** Los estados, en el orden de los filtros (los mismos que ESTADOS en el servidor). */
export const ESTADOS: EstadoSugerencia[] = ['recibida', 'en_evaluacion', 'implementada', 'no_por_ahora']
/** El camino de una sugerencia, en orden: la línea de pasos. «No por ahora» va aparte. */
export const CAMINO: EstadoSugerencia[] = ['recibida', 'en_evaluacion', 'implementada']

// Los mismos topes que el servidor (la prueba lo controla).
export const MAX_TITULO = 120
export const MAX_DETALLE = 4000
export const MAX_RESPUESTA = 2000

export interface Sugerencia {
  id: number
  titulo: string
  detalle: string
  pantalla: string | null
  estado: EstadoSugerencia
  respuesta: string | null
  creadaEl: string | null
  estadoCambiadoEl: string | null
  /** Si la dejó quien mira. */
  propia: boolean
  /** Quién la dejó: a quien las administra y a los compañeros de la misma agencia. */
  quien: string | null
  /** La agencia de quien la dejó (null: alguien del equipo de Tienda). */
  empresa: string | null
  /** Quién le hizo el último cambio (solo a quien las administra). */
  cambiadaPor?: string | null
}

export interface MisSugerencias {
  sugerencias: Sugerencia[]
  puedeGestionar: boolean
  /** Una cuenta de agencia ve también las de sus compañeros. */
  conLasDeSuAgencia: boolean
}

export interface TodasLasSugerencias {
  sugerencias: Sugerencia[]
  porEstado: Record<EstadoSugerencia, number>
  agencias: string[]
}

export type NuevaSugerencia = { titulo: string; detalle: string; pantalla: string | null }
export type CambioDeSugerencia = { estado: EstadoSugerencia; respuesta: string }

// ── De qué pantalla habla ────────────────────────────────────────────────────

export type Pantalla = {
  /** Lo que se guarda (una clave corta) y la que nombra el texto: sugerencias.pantallas.<clave>. */
  clave: string
  /** La ofrece si la persona entra a alguna de estas (lib/acceso.ts). */
  rutas: string[]
  /** Cuando no es cuestión de un permiso (las fotos: tener un local asignado). */
  ve?: (user: CurrentUser) => boolean
}

// El superadmin ve todo, como en lib/acceso.ts.
const esLocal = (user: CurrentUser) => user.is_superuser || (user.assigned_locales?.length ?? 0) > 0

/** Las pantallas que se ofrecen, en el orden del menú. */
export const PANTALLAS: Pantalla[] = [
  { clave: 'tablero', rutas: ['/entregas'] },
  { clave: 'calendario', rutas: ['/calendario'] },
  { clave: 'mis-tareas', rutas: ['/mis-tareas'] },
  { clave: 'colocacion', rutas: ['/colocacion'] },
  { clave: 'fotos', rutas: [], ve: esLocal },
  { clave: 'cenefas', rutas: ['/materiales/cenefas', '/materiales/convertidor', '/materiales/diccionario'] },
  { clave: 'rrss', rutas: ['/redes-sociales/validacion'] },
  { clave: 'medios', rutas: ['/dashboard', '/canales', '/campaigns', '/analytics'] },
  { clave: 'clientes-vip', rutas: ['/clientes-vip'] },
  { clave: 'redexpres', rutas: ['/redexpres/planilla', '/redexpres/mi-pedido'] },
  { clave: 'finanzas', rutas: ['/facturacion'] },
  { clave: 'precios', rutas: ['/precios', '/precios/listas', '/precios/tienda-inglesa'] },
  { clave: 'mi-competencia', rutas: ['/mi-competencia'] },
  { clave: 'packaging', rutas: ['/packaging/pedido', '/packaging/tablero'] },
  { clave: 'escuadron', rutas: ['/escuadron'] },
  { clave: 'guia', rutas: ['/ayuda'] },
]

/**
 * Las pantallas que se le ofrecen a esta persona: las que puede abrir. A una
 * cuenta de agencia, solo las suyas (su tablero, el calendario si se lo
 * habilitaron y la guía). Sin usuario, todas. Pura.
 */
export function pantallasPara(user: CurrentUser | null | undefined): Pantalla[] {
  if (!user) return PANTALLAS
  const externo = esExterno(user)
  return PANTALLAS.filter(p => {
    if (p.ve) return !externo && p.ve(user)
    return p.rutas.some(r => puedeEntrar(r, user) && (!externo || rutaDeExterno(r, user)))
  })
}

/** La clave de una pantalla si es una de la lista (la de la dirección, `?pantalla=tablero`), o null. Pura. */
export function pantallaValida(clave: string | null | undefined): string | null {
  const limpia = (clave ?? '').trim().toLowerCase()
  return PANTALLAS.some(p => p.clave === limpia) ? limpia : null
}

// ── Lo que se escribe ───────────────────────────────────────────────────────

export type ErrorDeSugerencia = 'faltaTitulo' | 'tituloLargo' | 'faltaDetalle' | 'detalleLargo'
export type ErrorDeCambio = 'faltaMotivo' | 'respuestaLarga'

/** Qué le falta a una sugerencia nueva antes de mandarla (lo mismo que el servidor), o null. Pura. */
export function errorDeSugerencia(titulo: string, detalle: string): ErrorDeSugerencia | null {
  const t = titulo.split(/\s+/).filter(Boolean).join(' ')
  if (!t) return 'faltaTitulo'
  if (t.length > MAX_TITULO) return 'tituloLargo'
  const d = detalle.trim()
  if (!d) return 'faltaDetalle'
  if (d.length > MAX_DETALLE) return 'detalleLargo'
  return null
}

/** Qué le falta a un cambio de estado: «No por ahora» lleva el motivo. Pura. */
export function errorDeCambio(estado: EstadoSugerencia, respuesta: string): ErrorDeCambio | null {
  const r = respuesta.trim()
  if (r.length > MAX_RESPUESTA) return 'respuestaLarga'
  if (estado === 'no_por_ahora' && !r) return 'faltaMotivo'
  return null
}

/** Si lo que está en el editor es distinto de lo guardado (si no, «Guardar» no hace nada). Pura. */
export function hayCambios(s: Pick<Sugerencia, 'estado' | 'respuesta'>, estado: EstadoSugerencia, respuesta: string): boolean {
  return s.estado !== estado || (s.respuesta ?? '').trim() !== respuesta.trim()
}

// ── Cómo se muestra ─────────────────────────────────────────────────────────

/** En qué paso del camino está (0, 1 o 2), o -1 si quedó en «No por ahora». Pura. */
export function pasoDelCamino(estado: EstadoSugerencia): number {
  return CAMINO.indexOf(estado)
}

/** La sugerencia que hay que marcar (`?id=N`, el aviso de la campanita), o null. Pura. */
export function idMarcado(valor: string | null | undefined): number | null {
  const v = (valor ?? '').trim()
  return /^\d{1,9}$/.test(v) ? Number(v) : null
}

/** A dónde lleva el aviso de la campanita: la lista, con esa marcada. Lo mismo que
 *  destino_del_aviso en backend/app/services/sugerencias.py. Pura. */
export function destinoDelAviso(ref: string | null | undefined): string {
  const v = (ref ?? '').trim()
  return /^\d+$/.test(v) ? `/sugerencias?id=${v}` : '/sugerencias'
}

/** A dónde lleva «entró una sugerencia nueva» (a quien las administra): «Todas», con esa marcada. Lo mismo que
 *  destino_del_aviso_de_nueva en backend/app/services/sugerencias.py. Pura. */
export function destinoDelAvisoDeNueva(ref: string | null | undefined): string {
  const v = (ref ?? '').trim()
  return /^\d+$/.test(v) ? `/sugerencias?vista=todas&id=${v}` : '/sugerencias?vista=todas'
}

/** Qué pestaña pide la dirección (`?vista=todas`, el aviso de una nueva); si no, «Las mías». Pura. */
export function vistaDeLaDireccion(valor: string | null | undefined): 'mias' | 'todas' {
  return (valor ?? '').trim() === 'todas' ? 'todas' : 'mias'
}

/** La lista con esa sugerencia cambiada (o agregada arriba si no estaba). Pura. */
export function conLaSugerencia(lista: Sugerencia[], s: Sugerencia): Sugerencia[] {
  return lista.some(x => x.id === s.id) ? lista.map(x => (x.id === s.id ? { ...x, ...s } : x)) : [s, ...lista]
}

const UY = 'America/Montevideo'

/** «30 de diciembre» (con el año si no es el de hoy), en la hora de Montevideo. Pura. */
export function fechaCorta(iso: string | null | undefined, idioma = 'es', hoy: Date = new Date()): string {
  if (!iso) return ''
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const anio = (x: Date) => new Intl.DateTimeFormat('en', { year: 'numeric', timeZone: UY }).format(x)
  const conAnio = anio(d) !== anio(hoy)
  return new Intl.DateTimeFormat(idioma, {
    day: 'numeric', month: 'long', ...(conAnio ? { year: 'numeric' } : {}), timeZone: UY,
  }).format(d)
}

// ── Los filtros de quien las administra ─────────────────────────────────────

/** El valor del filtro «Quién»: todas, las del equipo de Tienda o las de una agencia. */
export type FiltroDeQuien = '' | 'equipo' | `agencia:${string}`

/** Lo que se le pide al servidor para ese filtro. Pura. */
export function parametrosDeQuien(valor: FiltroDeQuien | string): { agencia?: string; equipo?: boolean } {
  if (valor === 'equipo') return { equipo: true }
  if (valor.startsWith('agencia:')) {
    const agencia = valor.slice('agencia:'.length).trim()
    return agencia ? { agencia } : {}
  }
  return {}
}
