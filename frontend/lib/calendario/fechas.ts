const MESES_ES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','setiembre','octubre','noviembre','diciembre']

export function nombreMes(clave: string): string {
  const [a, m] = clave.split('-').map(Number)
  return `${MESES_ES[m - 1]} ${a}`
}

export function diasDelMes(clave: string): number {
  const [a, m] = clave.split('-').map(Number)
  return new Date(a, m, 0).getDate()
}

/** Inicial del dia de la semana en espanol, como lo escribe el Excel. */
export function dowDelMes(clave: string): Record<string, string> {
  const [a, m] = clave.split('-').map(Number)
  const letras = ['D', 'L', 'M', 'M', 'J', 'V', 'S']
  const out: Record<string, string> = {}
  for (let d = 1; d <= diasDelMes(clave); d++) out[String(d)] = letras[new Date(a, m - 1, d).getDay()]
  return out
}

export function esFinde(clave: string, dia: number): boolean {
  const [a, m] = clave.split('-').map(Number)
  const g = new Date(a, m - 1, dia).getDay()
  return g === 0 || g === 6
}

export function mesSiguiente(clave: string, paso: number): string {
  const [a, m] = clave.split('-').map(Number)
  const d = new Date(a, m - 1 + paso, 1)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

/**
 * El dia de hoy en Uruguay, o null si hoy no cae dentro del mes que se esta
 * mirando. `cuando` es solo para las pruebas.
 */
export function diaDeHoy(clave: string, cuando: Date = new Date()): number | null {
  const h = diaEnUruguay(cuando)
  return claveDe(h) === clave ? diaDe(h) : null
}

// ---------------------------------------------------------------------------
// Fechas reales, 'YYYY-MM-DD'
// ---------------------------------------------------------------------------
// Desde el 28/09/2026 una barra no es "del dia X al Y de su mes" sino de una
// fecha a otra, y puede cruzar de mes. Se manejan como texto ISO: se comparan
// con < y > sin convertir, y las cuentas se hacen en UTC para que un cambio de
// hora no corra un dia.

/** La fecha del dia `dia` del mes `clave`. */
export function isoDe(clave: string, dia: number): string {
  return `${clave}-${String(dia).padStart(2, '0')}`
}

/** El mes ('YYYY-MM') de una fecha. */
export function claveDe(iso: string): string {
  return iso.slice(0, 7)
}

/** El dia del mes de una fecha. */
export function diaDe(iso: string): number {
  return Number(iso.slice(8, 10))
}

export function primerDiaDe(clave: string): string {
  return isoDe(clave, 1)
}

export function ultimoDiaDe(clave: string): string {
  return isoDe(clave, diasDelMes(clave))
}

function aUTC(iso: string): number {
  const [a, m, d] = iso.split('-').map(Number)
  return Date.UTC(a, m - 1, d)
}

function deUTC(ms: number): string {
  const d = new Date(ms)
  return `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, '0')}-${String(d.getUTCDate()).padStart(2, '0')}`
}

export function sumarDias(iso: string, n: number): string {
  return deUTC(aUTC(iso) + n * 86_400_000)
}

/** Cuantos dias van de `desde` a `hasta` (0 si son el mismo). */
export function diasEntre(desde: string, hasta: string): number {
  return Math.round((aUTC(hasta) - aUTC(desde)) / 86_400_000)
}

/** «1 día», «3 días»: la ficha decía «1 días» en una acción de un solo día
 *  (H-056, 25/11/2026). Pura. */
export function cuantosDias(n: number): string {
  return `${n} ${n === 1 ? 'día' : 'días'}`
}

/** Todas las fechas de `desde` a `hasta`, inclusive. */
export function fechasDe(desde: string, hasta: string): string[] {
  const out: string[] = []
  for (let f = desde; f <= hasta; f = sumarDias(f, 1)) out.push(f)
  return out
}

/**
 * Qué tan cerca vence una tarea (H-132, 01/12/2026): «Vence hoy» y «Vence
 * mañana» tienen que saltar a la vista, no confundirse con «Vence el 09/12».
 * Las fechas son 'aaaa-mm-dd', así que se comparan como texto; mañana sale de
 * sumarDias para que el 30/11 → 01/12 (o el 31/12 → 01/01) no falle.
 */
export type CuandoVence = 'vencida' | 'hoy' | 'manana' | 'despues'

export function cuandoVence(vence: string | null, hoy: string): CuandoVence | null {
  if (!vence) return null
  if (vence < hoy) return 'vencida'
  if (vence === hoy) return 'hoy'
  if (vence === sumarDias(hoy, 1)) return 'manana'
  return 'despues'
}

/** '25/09/2027': con el año siempre (el aviso de cómo quedó una copia). */
export function conAnio(iso: string): string {
  return `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}`
}

/**
 * '25/09', con el año si no es el de `referencia` (hoy, casi siempre):
 * '06/12/2027'. Sin el año, una acción copiada al año que viene se leía
 * como de este (H-150, 07/12/2026). Sin `referencia`, nunca lleva el año.
 */
export function fechaCorta(iso: string, referencia?: string): string {
  return referencia && referencia.slice(0, 4) !== iso.slice(0, 4) ? conAnio(iso) : `${iso.slice(8, 10)}/${iso.slice(5, 7)}`
}

/** '25 de setiembre', con el año si no es el de `referencia`. */
export function fechaLarga(iso: string, referencia?: string): string {
  const [a, m, d] = iso.split('-').map(Number)
  const anio = referencia && referencia.slice(0, 4) === iso.slice(0, 4) ? '' : ` de ${a}`
  return `${d} de ${MESES_ES[m - 1]}${anio}`
}

/** 'del 25 de setiembre al 5 de octubre de 2026' */
export function rangoLargo(desde: string, hasta: string): string {
  if (desde === hasta) return `el ${fechaLarga(desde)}`
  const mismoAnio = desde.slice(0, 4) === hasta.slice(0, 4)
  return `del ${fechaLarga(desde, mismoAnio ? hasta : undefined)} al ${fechaLarga(hasta)}`
}

/**
 * Hoy, 'AAAA-MM-DD', en Uruguay (03/12/2026, pedido de Ivan). Antes era la
 * hora de la computadora: alguien de viaje, o una computadora con la zona
 * mal puesta, veia otro "hoy" que el equipo (vencidas, semaforo, la columna
 * de hoy) y que el servidor. Ahora todos ven el mismo dia. `cuando` es solo
 * para las pruebas.
 */
export function hoyIso(cuando: Date = new Date()): string {
  return diaEnUruguay(cuando)
}

// Se arma una sola vez: hoyIso() se llama en cada tarjeta de cada render.
// 'en-US' con formatToParts no depende de como escribe la fecha cada idioma.
// Si el navegador no sabe de zonas, queda null y se usa la de la computadora.
const FORMATO_URUGUAY: Intl.DateTimeFormat | null = (() => {
  try {
    return new Intl.DateTimeFormat('en-US', { timeZone: 'America/Montevideo', year: 'numeric', month: '2-digit', day: '2-digit' })
  } catch {
    return null
  }
})()

function isoLocal(cuando: Date): string {
  return `${cuando.getFullYear()}-${String(cuando.getMonth() + 1).padStart(2, '0')}-${String(cuando.getDate()).padStart(2, '0')}`
}

/**
 * El día en Uruguay, como lo cuenta el servidor (alcance.hoy_en_uruguay). Para
 * comparar con el `hoy` que manda el tablero: con la hora de la computadora,
 * una con otra zona horaria (alguien de viaje) veía "cambió el día" en cada
 * pregunta y se bajaba el tablero entero cada 15 s. Si el navegador no sabe
 * de zonas, la de la computadora.
 */
export function diaEnUruguay(cuando: Date = new Date()): string {
  if (!FORMATO_URUGUAY) return isoLocal(cuando)
  try {
    const partes = FORMATO_URUGUAY.formatToParts(cuando)
    const parte = (tipo: string) => partes.find(p => p.type === tipo)?.value ?? ''
    const iso = `${parte('year')}-${parte('month')}-${parte('day')}`
    return /^\d{4}-\d{2}-\d{2}$/.test(iso) ? iso : isoLocal(cuando)
  } catch {
    return isoLocal(cuando)
  }
}
