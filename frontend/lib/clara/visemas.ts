/**
 * La boca de Clara: qué forma tiene con cada sonido (los «visemas») y en qué
 * momento de la frase va cada uno.
 *
 * La voz es la del navegador (speechSynthesis), que no deja analizar el audio.
 * Por eso la boca sigue una estimación: cada letra dura unas «unidades» (una
 * vocal más que una consonante, una coma o un punto son pausas) y cada unidad,
 * unos milisegundos que se calibran solos con cada frase dicha. Donde el
 * navegador avisa el comienzo de cada palabra (`boundary`: Edge, Safari, las
 * voces del sistema), se vuelve a enganchar con eso.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */

export type Visema = 'reposo' | 'cerrada' | 'a' | 'e' | 'i' | 'o' | 'u' | 'f' | 'consonante' | 'pausa'

/** La forma de la boca, toda entre 0 y 1 (el ancho, alrededor de 1). */
export type Boca = { ancho: number; apertura: number; redondez: number; sonrisa: number }

export const BOCAS: Record<Visema, Boca> = {
  reposo:     { ancho: 1.00, apertura: 0.00, redondez: 0.0, sonrisa: 0.25 },
  cerrada:    { ancho: 0.95, apertura: 0.00, redondez: 0.1, sonrisa: 0.05 }, // m, b, p, v
  a:          { ancho: 1.00, apertura: 0.85, redondez: 0.15, sonrisa: 0.10 },
  e:          { ancho: 1.10, apertura: 0.50, redondez: 0.0, sonrisa: 0.25 },
  i:          { ancho: 1.15, apertura: 0.30, redondez: 0.0, sonrisa: 0.35 }, // i, y vocal
  o:          { ancho: 0.75, apertura: 0.65, redondez: 0.8, sonrisa: 0.00 },
  u:          { ancho: 0.62, apertura: 0.35, redondez: 1.0, sonrisa: 0.00 },
  f:          { ancho: 1.00, apertura: 0.15, redondez: 0.0, sonrisa: 0.10 }, // se ven los dientes
  consonante: { ancho: 1.00, apertura: 0.25, redondez: 0.1, sonrisa: 0.15 }, // s, t, d, n, l, r, c, g, j, k, ñ…
  pausa:      { ancho: 1.00, apertura: 0.05, redondez: 0.0, sonrisa: 0.20 }, // espacios y signos
}

/** Con movimiento reducido, mientras habla la boca queda entreabierta y quieta. */
export const BOCA_QUIETA: Boca = { ancho: 1, apertura: 0.25, redondez: 0, sonrisa: 0.2 }

const VOCALES: Record<string, Visema> = {
  a: 'a', á: 'a', à: 'a',
  e: 'e', é: 'e', è: 'e',
  i: 'i', í: 'i', ì: 'i',
  o: 'o', ó: 'o', ò: 'o',
  u: 'u', ú: 'u', ü: 'u', ù: 'u',
}

/**
 * El visema de una letra, o null si no se pronuncia: la h, y la u de «que»,
 * «qui», «gue», «gui» (la ü de «pingüino» sí suena). La y es vocal (i) salvo
 * que la siga una vocal («yo», «ya»). Espacios y signos: pausa. El resto de
 * las letras y los números: consonante.
 */
export function visemaDeLetra(letra: string, siguiente?: string, anterior?: string): Visema | null {
  const l = (letra ?? '').toLowerCase()
  const sig = (siguiente ?? '').toLowerCase()
  const ant = (anterior ?? '').toLowerCase()
  if (!l) return null
  if (l === 'h') return null
  if (l === 'u' && (ant === 'q' || ant === 'g') && 'eéiíèì'.includes(sig || '_')) return null
  if (l in VOCALES) return VOCALES[l]
  if (l === 'y') return sig in VOCALES ? 'consonante' : 'i'
  if ('mbpv'.includes(l)) return 'cerrada'
  if (l === 'f') return 'f'
  if (/[\p{L}\p{N}]/u.test(l)) return 'consonante'
  return 'pausa'
}

/** Cuántas «unidades» dura cada cosa. Una voz normal dice «Hola, soy Clara.» (≈ 20 unidades) en ≈ 1,25 s. */
function unidadesDe(caracter: string, visema: Visema): number {
  if (visema !== 'pausa') return ['a', 'e', 'i', 'o', 'u'].includes(visema) ? 1.25 : 0.85
  if (',;:'.includes(caracter)) return 3
  if ('.¿?¡!…'.includes(caracter)) return 5
  return 0.5
}

/** Un tramo de la línea: qué visema va desde y hasta qué milisegundo, y de qué letra sale (su índice). */
export type Tramo = { visema: Visema; desde: number; hasta: number; indice: number }

/** Los ms por unidad con los que se arranca, antes de calibrar con la voz. */
export const MS_POR_UNIDAD = 62

/**
 * La línea de tiempo de la boca para una frase: un tramo por letra que se
 * pronuncia, contiguos y desde 0.
 */
export function lineaDeVisemas(texto: string, msPorUnidad = MS_POR_UNIDAD): Tramo[] {
  const tramos: Tramo[] = []
  let t = 0
  for (let i = 0; i < texto.length; i++) {
    const visema = visemaDeLetra(texto[i], texto[i + 1], texto[i - 1])
    if (!visema) continue
    const dura = unidadesDe(texto[i], visema) * msPorUnidad
    tramos.push({ visema, desde: t, hasta: t + dura, indice: i })
    t += dura
  }
  return tramos
}

/** Las unidades de una frase (para calibrar los ms por unidad con lo que tardó la voz). */
export function unidadesDeFrase(texto: string): number {
  const linea = lineaDeVisemas(texto, 1)
  return linea.length ? linea[linea.length - 1].hasta : 0
}

/** El visema en el milisegundo `ms` de la frase: reposo antes de empezar y después de terminar. */
export function visemaEn(linea: Tramo[], ms: number): Visema {
  if (!linea.length || ms < 0 || ms >= linea[linea.length - 1].hasta) return 'reposo'
  let lo = 0
  let hi = linea.length - 1
  while (lo < hi) {
    const medio = (lo + hi) >> 1
    if (linea[medio].hasta <= ms) lo = medio + 1
    else hi = medio
  }
  return linea[lo].visema
}

/** En qué ms de la línea empieza la letra `indice` (para volver a enganchar con el `boundary` de la voz). */
export function msDeIndice(linea: Tramo[], indice: number): number {
  for (const tramo of linea) if (tramo.indice >= indice) return tramo.desde
  return linea.length ? linea[linea.length - 1].hasta : 0
}

/** Recalibra los ms por unidad con lo que tardó de verdad una frase. Entre 35 y 110. */
export function calibrar(msPorUnidad: number, duracionMs: number, unidades: number): number {
  if (!(unidades > 0) || !(duracionMs > 0)) return msPorUnidad
  const medido = Math.min(110, Math.max(35, duracionMs / unidades))
  // Mitad y mitad: con lo guardado por voz (useVozDeClara) llega al ritmo de la voz en dos o tres frases.
  return Math.min(110, Math.max(35, 0.5 * msPorUnidad + 0.5 * medido))
}

/** Un aviso de palabra de la voz (`boundary`): a cuántos ms del `start` llegó y en qué letra empieza la palabra. */
export type AvisoDePalabra = { ms: number; indice: number }

/**
 * Cuánto se estima que calla una voz que no avisa palabras, sumando antes de
 * que se oiga (el `start` llega antes) y después de la última sílaba (el
 * `end` llega después). Con Microsoft Helena son 150 y 750 ms, pero Helena
 * avisa; las que no avisan (las de Google en Chrome) cortan antes.
 */
export const SILENCIO_DE_LAS_PUNTAS_MS = 400
/** Con menos unidades que esto entre el primer aviso y el último, la frase es muy corta para medir el ritmo. */
export const UNIDADES_PARA_MEDIR = 8

/**
 * Cuánto habló de verdad la voz en una frase, para calibrar los ms por
 * unidad: sin el silencio de las puntas. Con la duración de `start` a `end`
 * (como antes) Helena daba 82 ms por unidad y habla a unos 70, así que la boca
 * iba un 17 % más lenta que la voz (revisión del 03/12/2026).
 * - Si la voz avisa palabras (`avisos`, en el orden en que llegaron): del
 *   primer aviso al último. Si no alcanza (una frase de una o dos palabras),
 *   null: esa frase no calibra.
 * - Si no avisa (`avisos` null): de `start` a `end`, menos el silencio
 *   estimado (y nunca menos del 60 %).
 */
export function loQueHablo(
  texto: string, duracionMs: number, avisos: readonly AvisoDePalabra[] | null,
): { duracionMs: number; unidades: number } | null {
  if (avisos) {
    if (avisos.length < 2) return null
    const linea = lineaDeVisemas(texto, 1)
    const primero = avisos[0]
    const ultimo = avisos[avisos.length - 1]
    const unidades = msDeIndice(linea, ultimo.indice) - msDeIndice(linea, primero.indice)
    const dura = ultimo.ms - primero.ms
    return unidades >= UNIDADES_PARA_MEDIR && dura > 0 ? { duracionMs: dura, unidades } : null
  }
  const unidades = unidadesDeFrase(texto)
  if (!(unidades > 0) || !(duracionMs > 200)) return null
  return { duracionMs: Math.max(duracionMs * 0.6, duracionMs - SILENCIO_DE_LAS_PUNTAS_MS), unidades }
}

/**
 * Lo que se aprendió de cada voz del navegador, para la próxima visita: los
 * ms por unidad (cuánto tarda en decir una letra) y si avisa cada palabra.
 * Así la primera frase ya arranca con el ritmo de esa voz (Helena, la de
 * Windows, habla a unos 70 ms por unidad y el valor de arranque es 62).
 */
export type RitmoDeVoz = { ms: number; avisos: boolean }

export const CLAVE_RITMO_DE_VOCES = 'clara-ritmo-de-voces'
/** Cuántas voces se recuerdan (las últimas usadas). */
const VOCES_RECORDADAS = 12

/** Lo guardado para la voz `uri`, o null (lo guardado puede venir roto: se valida). */
export function ritmoGuardado(guardado: string | null, uri: string): RitmoDeVoz | null {
  try {
    const todo = JSON.parse(guardado ?? '{}') as Record<string, unknown>
    const r = todo?.[uri] as Partial<RitmoDeVoz> | undefined
    if (!r || typeof r.ms !== 'number' || !Number.isFinite(r.ms)) return null
    return { ms: Math.min(110, Math.max(35, r.ms)), avisos: r.avisos === true }
  } catch {
    return null
  }
}

/** Lo guardado con el ritmo de `uri` puesto al día (la última usada queda al final; se recuerdan 12). */
export function guardarRitmo(guardado: string | null, uri: string, ritmo: RitmoDeVoz): string {
  let todo: Record<string, RitmoDeVoz> = {}
  try {
    const previo = JSON.parse(guardado ?? '{}')
    if (previo && typeof previo === 'object' && !Array.isArray(previo)) todo = previo
  } catch {
    todo = {}
  }
  delete todo[uri]
  todo[uri] = { ms: Math.round(ritmo.ms * 10) / 10, avisos: ritmo.avisos }
  const claves = Object.keys(todo)
  for (const k of claves.slice(0, Math.max(0, claves.length - VOCES_RECORDADAS))) delete todo[k]
  return JSON.stringify(todo)
}

/** Un número con un decimal, sin «-0.0» (así los strings son estables). */
function n(x: number): string {
  const r = Math.round(x * 10) / 10
  return (r === 0 ? 0 : r).toFixed(1)
}

/** Alto máximo de la boca abierta, en px del dibujo. */
const ALTO_MAXIMO = 22

/** El ancho y el alto de la boca, en px del dibujo, para un ancho base `W`. */
export function medidas(b: Boca, W = 46): { ancho: number; alto: number } {
  return { ancho: W * b.ancho * (1 - 0.35 * b.redondez), alto: ALTO_MAXIMO * b.apertura }
}

/**
 * Los tres trazos de la boca (los labios, el interior y los dientes de
 * arriba), con dos curvas cuadráticas entre las comisuras. Las vocales
 * redondas achican el ancho; `sonrisa` sube las comisuras hasta 5 px; con la
 * apertura por debajo de 0,05 el interior y los dientes van vacíos.
 */
export function bocaPath(b: Boca, cx = 180, cy = 226, W = 46): { labios: string; interior: string; dientes: string } {
  const { ancho, alto } = medidas(b, W)
  const mitad = ancho / 2
  const yComisura = cy - 5 * b.sonrisa
  // Dónde queda el medio de cada labio: arriba sube un poco al abrir; abajo
  // baja más, y con la sonrisa se curva hacia abajo.
  const arriba = cy - 2 - alto * 0.35
  const abajo = cy + 2.5 + alto * 0.65 + 2 * b.sonrisa
  // El punto de control de una cuadrática simétrica queda al doble de lejos que su medio.
  const control = (medio: number, comisura: number) => 2 * medio - comisura
  const izq = cx - mitad
  const der = cx + mitad
  const labios =
    `M${n(izq)} ${n(yComisura)} Q${n(cx)} ${n(control(arriba, yComisura))} ${n(der)} ${n(yComisura)} ` +
    `Q${n(cx)} ${n(control(abajo, yComisura))} ${n(izq)} ${n(yComisura)} Z`
  if (b.apertura < 0.05) return { labios, interior: '', dientes: '' }
  // El interior, un poco más adentro que los labios.
  const adentro = Math.min(3, mitad * 0.25)
  const iIzq = izq + adentro
  const iDer = der - adentro
  const iArriba = arriba + 1.8
  const iAbajo = Math.max(iArriba + 0.6, abajo - 2.4)
  const interior =
    `M${n(iIzq)} ${n(yComisura)} Q${n(cx)} ${n(control(iArriba, yComisura))} ${n(iDer)} ${n(yComisura)} ` +
    `Q${n(cx)} ${n(control(iAbajo, yComisura))} ${n(iIzq)} ${n(yComisura)} Z`
  // Los dientes de arriba: una franja debajo del labio de arriba.
  const franja = Math.min(4.5, (iAbajo - iArriba) * 0.45)
  const dIzq = iIzq + adentro
  const dDer = iDer - adentro
  const dientes =
    `M${n(dIzq)} ${n(yComisura)} Q${n(cx)} ${n(control(iArriba, yComisura))} ${n(dDer)} ${n(yComisura)} ` +
    `L${n(dDer)} ${n(yComisura + franja * 0.6)} Q${n(cx)} ${n(control(iArriba + franja, yComisura + franja * 0.6))} ` +
    `${n(dIzq)} ${n(yComisura + franja * 0.6)} Z`
  return { labios, interior, dientes }
}

/**
 * Acerca la boca de ahora a la que tiene que ir, suave (exponencial): da lo
 * mismo a cualquier cantidad de cuadros por segundo y nunca se pasa.
 */
export function acercar(actual: Boca, objetivo: Boca, dtMs: number, tauMs = 45): Boca {
  if (!(dtMs > 0)) return actual
  if (dtMs >= tauMs * 10) return { ...objetivo }
  const f = 1 - Math.exp(-dtMs / tauMs)
  return {
    ancho: actual.ancho + (objetivo.ancho - actual.ancho) * f,
    apertura: actual.apertura + (objetivo.apertura - actual.apertura) * f,
    redondez: actual.redondez + (objetivo.redondez - actual.redondez) * f,
    sonrisa: actual.sonrisa + (objetivo.sonrisa - actual.sonrisa) * f,
  }
}

/** Si dos bocas ya son la misma (para apagar la animación cuando llegó). */
export function igualesBocas(a: Boca, b: Boca, tolerancia = 0.005): boolean {
  return Math.abs(a.ancho - b.ancho) < tolerancia && Math.abs(a.apertura - b.apertura) < tolerancia
    && Math.abs(a.redondez - b.redondez) < tolerancia && Math.abs(a.sonrisa - b.sonrisa) < tolerancia
}
