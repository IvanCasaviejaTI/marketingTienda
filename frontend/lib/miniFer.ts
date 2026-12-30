/**
 * Mini Fer, el asistente personal (Ivan, 30/12/2026), sin React: quién entra a /mini-fer, qué dice la página
 * mientras espera, cada cuánto revisa la bandeja y cómo se cuenta cada borrador.
 *
 * Sin clave API: la página guarda lo que ella escribe y muestra lo que deja la rutina de la nube (de lunes a viernes
 * de 8 a 18, cada 5 minutos). Ver backend/app/services/mini_fer.py.
 *
 * Sin imports de React ni de la API, así se prueba sola (npm run test:mini-fer).
 */

export const RUTA_DE_MINI_FER = '/mini-fer'
export const NOMBRE_DE_MINI_FER = 'Mini Fer'

export type Fuente = { titulo: string; url: string }

export type TipoDeItem = 'mensaje' | 'respuesta' | 'resumen' | 'borrador'

/** Un ítem de la bandeja, como lo devuelve GET /mini-fer/bandeja. */
export type ItemDeMiniFer = {
  id: number
  tipo: TipoDeItem
  /** mensaje: pendiente | contestado. respuesta: lista. resumen: nuevo | visto.
   *  borrador: propuesto | aprobado | enviado | en_borradores | fallo | descartado. */
  estado: string
  texto: string
  respondeA: number | null
  correoId: string
  de: string
  asunto: string
  importancia: string
  recibido: string | null
  para: string[]
  cc: string[]
  aTodos: boolean
  adjuntos: string
  como: string
  fuentes: Fuente[]
  decidido: string | null
  resuelto: string | null
  nota: string
  creado: string | null
}

export type BandejaDeMiniFer = {
  nombre: string
  /** Si tiene su correo de Outlook (es la dueña); un admin que prueba, no. */
  conCorreo: boolean
  /** La última vez que la rutina miró la bandeja. */
  rutinaVista: string | null
  items: ItemDeMiniFer[]
}

export type RecuerdoDeMiniFer = {
  id: number
  tipo: string
  texto: string
  /** «mini_fer» (lo aprendió) o «usuaria» (lo escribió ella). */
  origen: string
  creado: string | null
  cambiado: string | null
}

/** Cómo se nombra cada tipo de recuerdo en «Qué recuerdo de vos». */
export const TIPOS_DE_RECUERDO: Record<string, string> = {
  preferencia: 'Lo que preferís',
  estilo: 'Cómo te escribo',
  persona: 'Con quién trabajás',
  tema: 'Temas tuyos',
  correccion: 'Lo que me corregiste',
  dato: 'Otros datos',
}

type QuienMira = { is_superuser?: boolean; permissions?: string[] | null; es_externo?: boolean; mini_fer?: boolean }

/** Si tiene Mini Fer en lugar de Don Tino (el menú, la burbuja, Inicio y su perfil la llevan a /mini-fer). Pura. */
export function tieneMiniFer(user: QuienMira | null | undefined): boolean {
  return !!user && !user.es_externo && !!user.mini_fer
}

/** Quién entra a /mini-fer: su dueña, y un admin para probar (con su propia conversación). Pura. */
export function puedeEntrarAMiniFer(user: QuienMira | null | undefined): boolean {
  if (!user || user.es_externo) return false
  return !!user.mini_fer || !!user.is_superuser || (user.permissions ?? []).includes('platform.admin')
}

/** Si el login, al volver a esa dirección (ya validada por lib/volver.ts), va derecho sin pedir el mundo: la página
 *  de Mini Fer es solo el chat y no depende de dónde se trabaje. Pura. */
export function vaSinElegirMundo(volver: string | null | undefined): boolean {
  if (!volver) return false
  return volver === RUTA_DE_MINI_FER || /^\/mini-fer[?#]/.test(volver)
}

/** El día de la semana (0 = domingo), la hora y el minuto de ese momento en Montevideo. Pura. */
export function enMontevideo(fecha: Date): { dia: number; hora: number; minuto: number } {
  const partes = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/Montevideo', weekday: 'short', hour: 'numeric', minute: 'numeric', hourCycle: 'h23',
  }).formatToParts(fecha)
  const valor = (t: string) => partes.find(p => p.type === t)?.value ?? ''
  const dias = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
  return { dia: dias.indexOf(valor('weekday')), hora: Number(valor('hour')) % 24, minuto: Number(valor('minute')) }
}

/** Si la rutina está mirando la bandeja: de lunes a viernes, de 8 a 18 (hora de Montevideo). Pura. */
export function enHorario(ahora: Date): boolean {
  const { dia, hora } = enMontevideo(ahora)
  return dia >= 1 && dia <= 5 && hora >= 8 && hora < 18
}

export const FUERA_DE_HORARIO = 'Mini Fer contesta de lunes a viernes de 8 a 18.'
export const LO_ESTA_VIENDO = 'Mini Fer lo está viendo…'

/** Si hay algo que ella le escribió y Mini Fer todavía no contestó. Pura. */
export function estaEsperando(items: ItemDeMiniFer[]): boolean {
  return items.some(i => i.tipo === 'mensaje' && i.estado === 'pendiente')
}

/** Lo que dice la página debajo de lo que escribió, mientras no contesta. null si no espera nada. Pura. */
export function avisoDeEspera(items: ItemDeMiniFer[], ahora: Date): string | null {
  if (!estaEsperando(items)) return null
  return enHorario(ahora) ? LO_ESTA_VIENDO : FUERA_DE_HORARIO
}

/** Cada cuánto revisa la bandeja: cada 30 segundos si espera algo de la rutina (una respuesta o que mande un
 *  borrador), cada 60 si no. Pura. */
export function cadaCuantoRevisar(items: ItemDeMiniFer[]): number {
  const esperaAlgo = estaEsperando(items) || items.some(i => i.tipo === 'borrador' && i.estado === 'aprobado')
  return esperaAlgo ? 30_000 : 60_000
}

/** Lo que se ve de la bandeja: todo, menos los borradores descartados. En orden de llegada. Pura. */
export function itemsVisibles(items: ItemDeMiniFer[]): ItemDeMiniFer[] {
  return items.filter(i => !(i.tipo === 'borrador' && i.estado === 'descartado')).sort((a, b) => a.id - b.id)
}

/** La hora de un momento en Montevideo («10:42»), con el día si no es hoy («29/12 10:42»). Pura. */
export function horaCorta(iso: string | null | undefined, ahora: Date = new Date()): string {
  if (!iso) return ''
  const fecha = new Date(iso)
  if (Number.isNaN(fecha.getTime())) return ''
  const fmt = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat('es-UY', { timeZone: 'America/Montevideo', ...o }).format(fecha)
  const hora = fmt({ hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
  const dia = (d: Date) => new Intl.DateTimeFormat('es-UY', { timeZone: 'America/Montevideo', day: '2-digit', month: '2-digit' }).format(d)
  return dia(fecha) === dia(ahora) ? hora : `${dia(fecha)} ${hora}`
}

export type Tono = 'espera' | 'listo' | 'error' | 'neutro'

/** Cómo va un borrador, en una frase para la tarjeta. Pura. */
export function estadoDelBorrador(item: ItemDeMiniFer, ahora: Date = new Date()): { texto: string; tono: Tono } {
  const nota = item.nota ? `: ${item.nota}` : ''
  switch (item.estado) {
    case 'propuesto':
      return { texto: 'Para que lo revises', tono: 'neutro' }
    case 'aprobado':
      return item.como === 'borrador'
        ? { texto: 'Lo dejo en tus Borradores de Outlook en unos minutos', tono: 'espera' }
        : { texto: 'Lo mando en unos minutos', tono: 'espera' }
    case 'enviado':
      return { texto: `Mandado${item.resuelto ? ` a las ${horaCorta(item.resuelto, ahora)}` : ''}`, tono: 'listo' }
    case 'en_borradores':
      return { texto: `Quedó en tus Borradores de Outlook${nota}`, tono: 'listo' }
    case 'fallo':
      return { texto: `No se pudo mandar${nota}`, tono: 'error' }
    case 'descartado':
      return { texto: 'Descartado', tono: 'neutro' }
    default:
      return { texto: item.estado, tono: 'neutro' }
  }
}

/** Si ella todavía decide ese borrador (Mandar / Cambiar). Pura. */
export function seDecide(item: ItemDeMiniFer): boolean {
  return item.tipo === 'borrador' && (item.estado === 'propuesto' || item.estado === 'fallo')
}

const CORREO = /^[^@\s<>"',;]+@[^@\s<>"',;]+\.[^@\s<>"',;]+$/

/** Si es una dirección de correo (la misma regla que el servidor). Pura. */
export function correoValido(c: string): boolean {
  return c.length <= 254 && CORREO.test(c)
}

/** Las direcciones de un campo («ana@x.uy, beto@y.uy»), sin repetir. Pura. */
export function separarCorreos(texto: string): string[] {
  const vistos = new Set<string>()
  const out: string[] = []
  for (const c of texto.split(/[,;\s]+/).map(s => s.trim()).filter(Boolean)) {
    if (!vistos.has(c.toLowerCase())) {
      vistos.add(c.toLowerCase())
      out.push(c)
    }
  }
  return out
}

/** «Ana Proveedora <ana@x.uy>» → «Ana Proveedora»; sin nombre, la dirección. Pura. */
export function nombreDe(de: string): string {
  const m = /^\s*"?([^"<]*?)"?\s*<([^>]+)>\s*$/.exec(de)
  if (m) return m[1].trim() || m[2].trim()
  return de.trim()
}

/** Lo que queda escrito en la caja al tocar «Contestale» en un resumen. Pura. */
export function textoParaContestar(item: ItemDeMiniFer): string {
  const quien = nombreDe(item.de) || 'esa persona'
  const sobre = item.asunto ? ` («${item.asunto}»)` : ''
  return `Preparame una respuesta para el correo de ${quien}${sobre}: `
}

/** El saludo del chat vacío, con el nombre si se sabe. Pura. */
export function saludoDeMiniFer(nombreCompleto: string | null | undefined): string {
  const nombre = (nombreCompleto ?? '').trim().split(/\s+/)[0] ?? ''
  return `¡Hola${nombre ? `, ${nombre}` : ''}! Soy Mini Fer, tu asistente. Escribime lo que necesites: la plataforma, tu día, tu correo.`
}
