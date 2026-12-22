/**
 * La salud de la plataforma (22/12/2026): lo que muestra el panel de la oficina (/escuadron#salud). Ivan: «tienen que
 * probar toda la app… y tener la seguridad de qué anda y qué no anda». El servidor (GET /escuadron/salud) trae cada
 * función del mapa de pruebas con su último resultado en producción y en la copia; acá se decide qué se muestra:
 * hace cuánto se probó (en hora de Montevideo), lo que no anda primero (las críticas arriba), cada área con su peor
 * estado, los filtros y la línea de la última prueba de la mañana.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:escuadron`.
 */

export type EstadoDeSalud = 'anda' | 'no_anda' | 'no_se_pudo'
export type EstadoMostrado = EstadoDeSalud | 'nunca'
export type Critica = 'alta' | 'media' | 'baja'

export interface ResultadoDeSalud {
  estado: EstadoDeSalud
  desde_at: string | null
  probado_at: string | null
  ms: number | null
  avisos: string[]
  error: string | null
  detalle: string | null
  evidencia: boolean
  url: string | null
  origen: string
  quien: string | null
  fallas_seguidas: number
  ultima_vez_anduvo_at: string | null
  vencida: boolean
  historial: { at: string; estado: EstadoDeSalud; ms: number | null }[]
}

export interface FuncionDeSalud {
  clave: string
  area: string
  nombre: string
  ruta: string | null
  tipo: string
  critica: Critica
  usa_ia: boolean
  donde: string
  produccion: ResultadoDeSalud | null
  copia: ResultadoDeSalud | null
}

export interface CorridaDeSalud {
  id: string
  origen: string
  entorno: string
  empezo_at: string
  termino_at: string | null
  commit: string | null
  andan: number
  no_andan: number
  no_se_pudo: number
  costo_ia_usd: number | null
  notas: string | null
  quien: string | null
}

export interface AreaDeSalud {
  clave: string
  nombre: string
  noche: string
  peor: EstadoMostrado
  anda: number
  no_anda: number
  no_se_pudo: number
  nunca: number
}

export interface SaludDeLaPlataforma {
  ahora: string
  corridas: Record<string, CorridaDeSalud | undefined>
  falta_la_de_la_manana: boolean
  resumen: {
    anda: number
    no_anda: number
    no_se_pudo: number
    nunca: number
    vencidas: number
    total: number
    cobertura_7_dias: { probadas: number; total: number }
  }
  areas: AreaDeSalud[]
  funciones: FuncionDeSalud[]
}

export type FiltroDeSalud = 'todo' | 'no_anda' | 'criticas' | 'sin_probar'

const ZONA = 'America/Montevideo'

/** El estado que se muestra de una función: el de producción; sin resultado ahí, «nunca». Pura. */
export function estadoDe(f: FuncionDeSalud): EstadoMostrado {
  return f.produccion?.estado ?? 'nunca'
}

/** El resultado que se cuenta: el de producción, o si no hay, el de la copia (para el detalle). Pura. */
export function resultadoDe(f: FuncionDeSalud): ResultadoDeSalud | null {
  return f.produccion ?? f.copia
}

/** Hace cuánto, en la unidad que se lee mejor: minutos (hasta 1 hora), horas (hasta 2 días) o días. Pura. */
export function haceCuanto(iso: string | null | undefined, ahora: Date): { unidad: 'minutos' | 'horas' | 'dias'; n: number } | null {
  if (!iso) return null
  const t = Date.parse(iso)
  if (Number.isNaN(t)) return null
  const min = Math.max(0, Math.round((ahora.getTime() - t) / 60_000))
  if (min < 60) return { unidad: 'minutos', n: min }
  const horas = Math.round(min / 60)
  if (horas < 48) return { unidad: 'horas', n: horas }
  return { unidad: 'dias', n: Math.round(horas / 24) }
}

function partesEnMontevideo(fecha: Date): { dia: string; hora: string } {
  const dia = new Intl.DateTimeFormat('en-CA', { timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit' }).format(fecha)
  const hora = new Intl.DateTimeFormat('es-UY', { timeZone: ZONA, hour: '2-digit', minute: '2-digit', hour12: false }).format(fecha)
  return { dia, hora }
}

/** «hoy 6:52», «ayer 6:48» o «19/12 6:40», en hora de Montevideo. Pura. */
export function cuandoCorto(iso: string | null | undefined, ahora: Date): { cuando: 'hoy' | 'ayer' | 'fecha'; fecha: string; hora: string } | null {
  if (!iso) return null
  const t = new Date(iso)
  if (Number.isNaN(t.getTime())) return null
  const { dia, hora } = partesEnMontevideo(t)
  const hoy = partesEnMontevideo(ahora).dia
  const ayer = partesEnMontevideo(new Date(ahora.getTime() - 86_400_000)).dia
  const [, mes, d] = dia.split('-')
  return { cuando: dia === hoy ? 'hoy' : dia === ayer ? 'ayer' : 'fecha', fecha: `${d}/${mes}`, hora: hora.replace(/^0(\d):/, '$1:') }
}

/** Cuánto tardó una corrida, en minutos (redondeado, al menos 1), o null si no terminó. Pura. */
export function minutosDe(c: CorridaDeSalud | undefined | null): number | null {
  if (!c?.termino_at) return null
  const ms = Date.parse(c.termino_at) - Date.parse(c.empezo_at)
  if (Number.isNaN(ms)) return null
  return Math.max(1, Math.round(ms / 60_000))
}

/** Los primeros 7 caracteres del commit (o null). Pura. */
export function versionCorta(commit: string | null | undefined): string | null {
  if (!commit || commit === 'dev') return commit ?? null
  return commit.slice(0, 7)
}

const ORDEN_CRITICA: Record<Critica, number> = { alta: 0, media: 1, baja: 2 }

/** Lo que no anda, primero las críticas y después lo que falla hace más tiempo. Pura. */
export function loQueNoAnda(funciones: FuncionDeSalud[]): FuncionDeSalud[] {
  return funciones
    .filter(f => estadoDe(f) === 'no_anda')
    .sort((a, b) => ORDEN_CRITICA[a.critica] - ORDEN_CRITICA[b.critica]
      || (Date.parse(a.produccion?.desde_at ?? '') || 0) - (Date.parse(b.produccion?.desde_at ?? '') || 0)
      || a.clave.localeCompare(b.clave))
}

/**
 * Lo que encontró el Escuadrón en la copia (la sesión de cada noche) y todavía no se vio andar en producción: no anda
 * en la copia y en producción no hay nada más nuevo que diga que anda. Lo que ya no anda en producción no se repite.
 * Pura.
 */
export function loQueNoAndaEnLaCopia(funciones: FuncionDeSalud[]): FuncionDeSalud[] {
  return funciones
    .filter(f => f.copia?.estado === 'no_anda' && estadoDe(f) !== 'no_anda')
    .filter(f => !f.produccion || f.produccion.estado !== 'anda'
      || (Date.parse(f.copia?.probado_at ?? '') || 0) > (Date.parse(f.produccion.probado_at ?? '') || 0))
    .sort((a, b) => ORDEN_CRITICA[a.critica] - ORDEN_CRITICA[b.critica] || a.clave.localeCompare(b.clave))
}

/** El nombre de quien lo probó, con mayúscula («ramiro» → «Ramiro»). Pura. */
export function nombreDeQuien(quien: string | null | undefined): string | null {
  if (!quien) return null
  return quien.charAt(0).toLocaleUpperCase('es') + quien.slice(1)
}

/** Las funciones que pasan el filtro. «Sin probar» son las que nunca se probaron en producción o están vencidas. Pura. */
export function filtrar(funciones: FuncionDeSalud[], filtro: FiltroDeSalud): FuncionDeSalud[] {
  switch (filtro) {
    case 'no_anda': return funciones.filter(f => estadoDe(f) === 'no_anda')
    case 'criticas': return funciones.filter(f => f.critica === 'alta')
    case 'sin_probar': return funciones.filter(f => !f.produccion || f.produccion.vencida)
    default: return funciones
  }
}

const ORDEN_ESTADO: Record<EstadoMostrado, number> = { no_anda: 0, no_se_pudo: 1, nunca: 2, anda: 3 }

/** Las funciones de cada área (en el orden de las áreas del servidor), lo peor primero. Pura. */
export function porArea(areas: AreaDeSalud[], funciones: FuncionDeSalud[]): { area: AreaDeSalud; funciones: FuncionDeSalud[] }[] {
  return areas
    .map(area => ({
      area,
      funciones: funciones
        .filter(f => f.area === area.clave)
        .sort((a, b) => ORDEN_ESTADO[estadoDe(a)] - ORDEN_ESTADO[estadoDe(b)]
          || ORDEN_CRITICA[a.critica] - ORDEN_CRITICA[b.critica]
          || a.nombre.localeCompare(b.nombre, 'es')),
    }))
    .filter(g => g.funciones.length > 0)
}

/** La ruta para «Abrir la pantalla»: solo una ruta propia de la plataforma, sin parámetros raros. Pura. */
export function rutaParaAbrir(f: FuncionDeSalud): string | null {
  const candidatas = [f.produccion?.url, f.ruta]
  for (const r of candidatas) {
    if (!r) continue
    const limpia = r.split(' ')[0].trim()
    if (/^\/[a-z0-9\-/]*$/i.test(limpia) && !limpia.startsWith('//')) return limpia
  }
  return null
}

/** La primera línea del error, para la lista (el resto va en el detalle). Pura. */
export function errorEnUnaFrase(error: string | null | undefined, tope = 160): string {
  if (!error) return ''
  const linea = error.split('\n').map(x => x.trim()).find(Boolean) ?? ''
  return linea.length > tope ? `${linea.slice(0, tope - 1)}…` : linea
}

/** El porcentaje de la cobertura de 7 días (entero, de 0 a 100). Pura. */
export function porcentaje(parte: number, total: number): number {
  if (!total) return 0
  return Math.max(0, Math.min(100, Math.round((parte / total) * 100)))
}
