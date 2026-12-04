/**
 * La boca de Clara en 3D, por SÍLABA (03/12/2026).
 *
 * Ivan: «no se ve un carajo cómo mueve los labios… el problema evidentemente
 * es la animación». Medido: la boca de antes seguía un tramo por letra (35
 * en 2,9 s), la mandíbula se usaba 1 mm de los 18 que da el modelo y las
 * consonantes pesaban casi como las vocales, así que quedaba a medio abrir y
 * sin ritmo (lo que se veía: 3 aperturas por segundo, casi nunca cerrada).
 *
 * Ahora, como en JALI (Edwards et al., SIGGRAPH 2016), la mandíbula y los
 * labios van por separado:
 *
 * - La MANDÍBULA abre una vez por sílaba, con el pico en su vocal (más con
 *   la a, menos con la i y la u, un poco más en la tónica) y vuelve a subir
 *   entre sílaba y sílaba: abre y cierra al ritmo del habla (4 a 7 por
 *   segundo, Chandrasekaran et al. 2009).
 * - Los LABIOS toman la forma de la vocal (los visemas de Oculus del avatar),
 *   un poco más ancha que la mandíbula: la forma de una vocal arrastra a las
 *   consonantes de al lado (coarticulación). La o y la u se redondean antes.
 * - Las consonantes que SE VEN cierran de verdad: p, b, m y v juntan los
 *   labios (viseme_PP a 1) y la f apoya el labio en los dientes (viseme_FF).
 *   Las que no se ven (t, d, n, l, s, r, k…) solo suben la mandíbula y dejan
 *   un toque de su forma.
 * - En las comas y los puntos, la boca descansa.
 *
 * La línea de tiempo sale de la de visemas por letra (lib/clara/visemas.ts),
 * que es la que la voz calibra y engancha: acá solo cambia cómo se mueve la
 * boca, no cuándo. Se arma una vez por frase (planDeBoca) y en cada cuadro se
 * lee (bocaEn) sin crear objetos: una curva monótona por canal entre claves
 * (Fritsch-Carlson), sin rebotes ni temblores.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:clara`.
 */
import { silabear, type Silaba, type Vocal } from './silabas'
import type { Tramo } from './visemas'
import { ESPERA_EN_REPOSO_MS } from './audio'

/** Los canales que mueve la boca (gestos del avatar), en este orden. */
export const CANALES_BOCA = [
  'jawOpen', 'viseme_aa', 'viseme_E', 'viseme_I', 'viseme_O', 'viseme_U',
  'viseme_PP', 'viseme_FF', 'viseme_DD', 'viseme_SS', 'viseme_nn', 'viseme_RR', 'viseme_kk', 'viseme_CH',
] as const
export type CanalDeBoca = (typeof CANALES_BOCA)[number]
const NC = CANALES_BOCA.length
const C = Object.fromEntries(CANALES_BOCA.map((n, i) => [n, i])) as Record<CanalDeBoca, number>

/** Los canales que cierran la boca (no se apagan con el silencio del audio: la p y la b son mudas). */
export const CANALES_DE_CIERRE: readonly number[] = [C.viseme_PP, C.viseme_FF]

/** Cuánto baja la mandíbula en cada vocal (jawOpen 1 = 18 mm en el modelo). */
export const MANDIBULA: Record<Vocal, number> = { a: 0.32, e: 0.22, o: 0.24, i: 0.12, u: 0.13 }
/** Cuánto toman los labios la forma de cada vocal. */
export const LABIOS: Record<Vocal, number> = { a: 0.7, e: 0.62, o: 0.7, i: 0.56, u: 0.72 }
const CANAL_DE_VOCAL: Record<Vocal, number> = { a: C.viseme_aa, e: C.viseme_E, i: C.viseme_I, o: C.viseme_O, u: C.viseme_U }
/** La sílaba tónica abre un poco más. */
export const EXTRA_TONICA = 1.15
/** Entre dos sílabas, con consonantes que no se ven: cuánto queda de la mandíbula y de la forma de los labios. */
export const VALLE_MANDIBULA = 0.3
export const VALLE_LABIOS = 0.15
/** El toque de forma de una consonante que no se ve. */
export const TOQUE_CONSONANTE = 0.16
/** Dos vocales seguidas (hiato o entre palabras, «te ayudo»): la boca casi no cierra. */
const VALLE_SIN_CONSONANTE = 0.62
/** Cuánto antes de su vocal se empiezan a redondear la o y la u (ms). */
export const REDONDEO_ANTES_MS = 140

/** La consonante que se ve (o su forma) de una letra. null: no se ve en los labios. */
function consonante(texto: string, i: number): 'cierre' | 'f' | number {
  const c = (texto[i] ?? '').toLowerCase()
  const sig = (texto[i + 1] ?? '').toLowerCase()
  const ant = (texto[i - 1] ?? '').toLowerCase()
  if ('pbmvw'.includes(c)) return 'cierre'
  if (c === 'f') return 'f'
  if (c === 'c' && sig === 'h') return C.viseme_CH
  if (c === 'h' && ant === 'c') return C.viseme_CH
  if (c === 'l' && (sig === 'l' || ant === 'l')) return C.viseme_CH
  if (c === 'y') return C.viseme_CH
  if (c === 'c') return 'eéiíèì'.includes(sig || '_') ? C.viseme_SS : C.viseme_kk
  if ('szx'.includes(c)) return C.viseme_SS
  if ('nñl'.includes(c)) return C.viseme_nn
  if (c === 'r') return C.viseme_RR
  if ('kqgj'.includes(c)) return C.viseme_kk
  return C.viseme_DD
}

/** Qué tan visible es la forma de cada consonante (para elegir la de un grupo, «str» → la s). */
const VISIBILIDAD: Record<number, number> = {
  [C.viseme_CH]: 5, [C.viseme_SS]: 4, [C.viseme_RR]: 3, [C.viseme_DD]: 2, [C.viseme_nn]: 1, [C.viseme_kk]: 0,
}

/** El plan de la boca de una frase: las claves de cada canal y los momentos que acompaña la cara. */
export type PlanDeBoca = {
  /** Los ms de cada clave, de menor a mayor. */
  tiempos: Float64Array
  /** El valor de cada canal en cada clave (clave × canal). */
  valores: Float32Array
  /** La pendiente de cada canal en cada clave (para la curva suave). */
  pendientes: Float32Array
  /** Cuándo cae la tónica de cada palabra con peso (ms): ahí la cabeza marca. */
  enfasis: number[]
  /** Las pausas (comas y puntos): dónde empiezan y si cierran la oración. */
  cortes: { ms: number; fin: boolean }[]
  /** La tónica de la última palabra de cada pregunta (ms): las cejas suben. */
  preguntas: number[]
  /** Cuántas sílabas y cuánto dura (ms). */
  silabas: number
  duracion: number
}

/** Sin texto (no debería pasar), se arma uno parecido con los visemas de la línea. */
function textoDeLinea(linea: Tramo[]): string {
  const largo = linea.reduce((m, t) => Math.max(m, t.indice + 1), 0)
  const letras = new Array<string>(largo).fill(' ')
  const LETRA: Record<string, string> = { a: 'a', e: 'e', i: 'i', o: 'o', u: 'u', cerrada: 'm', f: 'f', consonante: 't' }
  for (const t of linea) letras[t.indice] = t.visema === 'pausa' || t.visema === 'reposo' ? (t.hasta - t.desde >= 100 ? '.' : ' ') : LETRA[t.visema] ?? 't'
  return letras.join('')
}

type Clave = { t: number; v: Float32Array }

/** Arma el plan de la boca para una frase (una vez por frase). */
export function planDeBoca(linea: Tramo[], texto?: string): PlanDeBoca {
  const vacio: PlanDeBoca = {
    tiempos: new Float64Array(0), valores: new Float32Array(0), pendientes: new Float32Array(0),
    enfasis: [], cortes: [], preguntas: [], silabas: 0, duracion: 0,
  }
  if (!linea.length) return vacio
  const txt = texto && texto.length ? texto : textoDeLinea(linea)
  const { silabas, palabras } = silabear(txt)
  // Qué tramo de la línea tiene cada letra del texto.
  const tramoDe = new Int32Array(txt.length + 1).fill(-1)
  linea.forEach((t, j) => { if (t.indice < tramoDe.length) tramoDe[t.indice] = j })
  // La sílaba de cada vocal.
  const silabaDe = new Int32Array(txt.length + 1).fill(-1)
  silabas.forEach((s, k) => { for (const j of s.vocales) silabaDe[j] = k })

  // El recorrido, en el orden de la línea: sílabas, consonantes y pausas.
  type Nucleo = { s: Silaba; v0: number; v1: number }
  const nucleos: (Nucleo | undefined)[] = []
  const claves: Clave[] = []
  const nueva = (t: number): Float32Array => {
    const v = new Float32Array(NC)
    const ultima = claves[claves.length - 1]
    claves.push({ t: ultima && t <= ultima.t ? ultima.t + 1 : t, v })
    return v
  }
  const enfasis: number[] = []
  const cortes: { ms: number; fin: boolean }[] = []
  const preguntas: number[] = []

  const jawDe = (s: Silaba) => MANDIBULA[s.vocal] * (s.tonica ? EXTRA_TONICA : 1)
  const labiosDe = (s: Silaba) => LABIOS[s.vocal] * (s.tonica ? 1.06 : 1)

  for (let j = 0; j < linea.length; j++) {
    const t = linea[j]
    const k = silabaDe[t.indice]
    if (k >= 0) {
      const n = nucleos[k] ?? (nucleos[k] = { s: silabas[k], v0: t.desde, v1: t.hasta })
      n.v0 = Math.min(n.v0, t.desde)
      n.v1 = Math.max(n.v1, t.hasta)
    }
  }

  let previo: Nucleo | null = null
  let pendientes: Tramo[] = []
  let k = -1

  /** Entre dos sílabas (o antes de la primera / después de la última): la forma de las consonantes. */
  const consonantes = (grupo: Tramo[], antes: Nucleo | null, despues: Nucleo | null) => {
    const jA = antes ? jawDe(antes.s) : 0
    const jD = despues ? jawDe(despues.s) : 0
    const piso = Math.min(antes ? jA : jD, despues ? jD : jA)
    const forma = (v: Float32Array, factor: number) => {
      if (antes) v[CANAL_DE_VOCAL[antes.s.vocal]] = Math.max(v[CANAL_DE_VOCAL[antes.s.vocal]], labiosDe(antes.s) * factor)
      if (despues) {
        // Si viene una o o una u, los labios ya se van redondeando durante la consonante.
        const redonda = despues.s.vocal === 'o' || despues.s.vocal === 'u'
        const f = redonda ? Math.max(factor, 0.45) : factor
        v[CANAL_DE_VOCAL[despues.s.vocal]] = Math.max(v[CANAL_DE_VOCAL[despues.s.vocal]], labiosDe(despues.s) * f)
      }
    }
    if (!grupo.length) {
      if (!antes || !despues) return
      const v = nueva((antes.v1 + despues.v0) / 2)
      v[C.jawOpen] = piso * VALLE_SIN_CONSONANTE
      forma(v, 0.45)
      return
    }
    const cierres = grupo.filter(g => consonante(txt, g.indice) === 'cierre')
    if (cierres.length) {
      // Los labios se juntan: un cierre corto pero completo.
      const a = cierres[0].desde
      const b = cierres[cierres.length - 1].hasta
      const medio = (a + b) / 2
      const mitad = Math.max(12, Math.min(30, (b - a) * 0.22))
      for (const tt of [medio - mitad, medio + mitad]) {
        const v = nueva(tt)
        v[C.viseme_PP] = 1
        v[C.jawOpen] = 0.02
      }
      return
    }
    const efes = grupo.filter(g => consonante(txt, g.indice) === 'f')
    if (efes.length) {
      const v = nueva((efes[0].desde + efes[efes.length - 1].hasta) / 2)
      v[C.viseme_FF] = 0.85
      v[C.jawOpen] = 0.05
      forma(v, 0.1)
      return
    }
    // Las que no se ven: la mandíbula sube y queda un toque de su forma.
    let mejor = C.viseme_DD
    for (const g of grupo) {
      const c = consonante(txt, g.indice)
      if (typeof c === 'number' && (VISIBILIDAD[c] ?? 0) > (VISIBILIDAD[mejor] ?? 0)) mejor = c
    }
    const v = nueva((grupo[0].desde + grupo[grupo.length - 1].hasta) / 2)
    v[C.jawOpen] = (antes && despues ? piso : Math.max(jA, jD) * 0.5) * VALLE_MANDIBULA
    v[mejor] = TOQUE_CONSONANTE
    forma(v, antes && despues ? VALLE_LABIOS : 0.12)
  }

  const clavesDeSilaba = (n: Nucleo) => {
    const s = n.s
    const dura = Math.max(30, n.v1 - n.v0)
    const jaw = Math.min(0.6, jawDe(s))
    const lab = Math.min(0.95, labiosDe(s))
    const canal = CANAL_DE_VOCAL[s.vocal]
    const redonda = s.vocal === 'o' || s.vocal === 'u'
    // La o y la u: los labios se adelantan antes de que abra la mandíbula.
    if (redonda && !s.antes) {
      const ultima = claves[claves.length - 1]
      const t = n.v0 - Math.min(REDONDEO_ANTES_MS, dura)
      if (!ultima || t > ultima.t + 20) {
        const v = nueva(t)
        if (ultima) v.set(ultima.v)
        v[canal] = Math.max(v[canal], lab * 0.45)
      }
    }
    if (s.antes) {
      const v = nueva(n.v0 + dura * 0.12)
      v[C.jawOpen] = jaw * 0.55
      v[CANAL_DE_VOCAL[s.antes]] = LABIOS[s.antes] * 0.6
      v[canal] = lab * 0.3
    }
    const pico = n.v0 + dura * (s.antes ? 0.55 : s.despues ? 0.35 : 0.42)
    const v = nueva(pico)
    v[C.jawOpen] = jaw
    v[canal] = lab
    if (s.despues) {
      const w = nueva(n.v0 + dura * 0.82)
      w[C.jawOpen] = jaw * 0.6
      w[canal] = lab * 0.5
      w[CANAL_DE_VOCAL[s.despues]] = Math.max(w[CANAL_DE_VOCAL[s.despues]], LABIOS[s.despues] * 0.55)
    }
    const palabra = palabras[s.palabra]
    if (s.tonica && palabra?.conPeso) enfasis.push(pico)
    return pico
  }

  const PUNTUACION = ',;:.¿?¡!…'
  let ultimoPicoDePregunta = -1
  for (let j = 0; j < linea.length; j++) {
    const t = linea[j]
    const kk = silabaDe[t.indice]
    if (kk >= 0) {
      if (kk === k) continue // otra vocal de la misma sílaba (diptongo)
      k = kk
      const n = nucleos[kk]!
      if (!previo) {
        // Arranca: desde la boca en reposo, con las consonantes del principio.
        const desde = pendientes.length ? pendientes[0].desde : n.v0
        nueva(desde - 70)
        consonantes(pendientes, null, n)
      } else {
        consonantes(pendientes, previo, n)
      }
      const pico = clavesDeSilaba(n)
      if (palabras[n.s.palabra]?.pregunta && n.s.tonica) ultimoPicoDePregunta = pico
      previo = n
      pendientes = []
      continue
    }
    const letra = txt[t.indice] ?? ' '
    const esPausa = t.visema === 'pausa' || t.visema === 'reposo'
    if (!esPausa) { pendientes.push(t); continue }
    if (!PUNTUACION.includes(letra)) continue // un espacio: el habla sigue de corrido
    // Una coma o un punto: la boca descansa.
    if (previo) {
      consonantes(pendientes, previo, null)
      const fin = '.?!…'.includes(letra)
      const ultimaT = claves[claves.length - 1].t
      const cierre = Math.max(ultimaT + 1, Math.min(t.desde + 60, t.desde + (t.hasta - t.desde) / 3))
      nueva(cierre)
      cortes.push({ ms: t.desde, fin })
      if (letra === '?' && ultimoPicoDePregunta >= 0) preguntas.push(ultimoPicoDePregunta)
      ultimoPicoDePregunta = -1
    }
    previo = null
    pendientes = []
  }
  if (previo) {
    consonantes(pendientes, previo, null)
    const fin = linea[linea.length - 1].hasta
    nueva(Math.max(claves[claves.length - 1].t + 60, fin))
    cortes.push({ ms: fin, fin: true })
    if (ultimoPicoDePregunta >= 0) preguntas.push(ultimoPicoDePregunta)
  }
  if (!claves.length) return { ...vacio, duracion: linea[linea.length - 1].hasta }

  const K = claves.length
  const tiempos = new Float64Array(K)
  const valores = new Float32Array(K * NC)
  claves.forEach((c, i) => { tiempos[i] = c.t; valores.set(c.v, i * NC) })
  // Pendientes monótonas (Fritsch-Carlson): la curva pasa por cada clave sin pasarse ni rebotar.
  const derivadas = new Float32Array(K * NC)
  for (let c = 0; c < NC; c++) {
    for (let i = 0; i < K; i++) {
      if (i === 0 || i === K - 1) continue
      const h0 = tiempos[i] - tiempos[i - 1]
      const h1 = tiempos[i + 1] - tiempos[i]
      const d0 = (valores[i * NC + c] - valores[(i - 1) * NC + c]) / h0
      const d1 = (valores[(i + 1) * NC + c] - valores[i * NC + c]) / h1
      if (d0 * d1 <= 0) continue
      const w1 = 2 * h1 + h0
      const w2 = h1 + 2 * h0
      derivadas[i * NC + c] = (w1 + w2) / (w1 / d0 + w2 / d1)
    }
  }
  return {
    tiempos, valores, pendientes: derivadas, enfasis, cortes, preguntas,
    silabas: silabas.length, duracion: linea[linea.length - 1].hasta,
  }
}

/**
 * La boca en el ms `ms` de la frase: escribe cada canal (en el orden de
 * CANALES_BOCA) en `salida`, sin crear nada. Antes de empezar y después de
 * terminar, todo en 0 (boca en reposo).
 */
export function bocaEn(plan: PlanDeBoca, ms: number, salida: Float32Array): void {
  const { tiempos, valores, pendientes } = plan
  const K = tiempos.length
  if (!K || !(ms > tiempos[0]) || ms >= tiempos[K - 1]) {
    salida.fill(0)
    return
  }
  let lo = 0
  let hi = K - 1
  while (hi - lo > 1) {
    const m = (lo + hi) >> 1
    if (tiempos[m] <= ms) lo = m
    else hi = m
  }
  const h = tiempos[hi] - tiempos[lo]
  const u = (ms - tiempos[lo]) / h
  const u2 = u * u
  const u3 = u2 * u
  const h00 = 2 * u3 - 3 * u2 + 1
  const h10 = u3 - 2 * u2 + u
  const h01 = -2 * u3 + 3 * u2
  const h11 = u3 - u2
  for (let c = 0; c < NC; c++) {
    const a = lo * NC + c
    const b = hi * NC + c
    const v = h00 * valores[a] + h10 * h * pendientes[a] + h01 * valores[b] + h11 * h * pendientes[b]
    salida[c] = v < 0 ? 0 : v > 1 ? 1 : v
  }
}

/** Una salida para bocaEn (una por escena, se reusa en cada cuadro). */
export function salidaDeBoca(): Float32Array {
  return new Float32Array(NC)
}

/** El índice de un canal de la boca. */
export function canalDeBoca(nombre: CanalDeBoca): number {
  return C[nombre]
}

// ---------------------------------------------------------------------------
// El reloj de la boca en cada cuadro
// ---------------------------------------------------------------------------

/**
 * Cuánto se adelanta la boca a la voz (ms). Los labios se mueven antes que el
 * sonido y a la gente le molesta mucho menos ver la boca un poco antes que
 * oírla antes (Schwartz y Savariaux 2014); además el suavizado de la escena
 * atrasa la boca unos 40 ms. TalkingHead anticipa hasta 60 ms.
 */
export const ADELANTO_MS = 85

/** Esperando la palabra siguiente, la boca queda este tanto antes de su principio (la misma espera que la cara dibujada). */
export { ESPERA_EN_REPOSO_MS }

/** El reloj suave de una escena: en qué ms de qué frase va la boca que se ve, y cuánto se adelanta ahora. */
export type RelojSuave = { ms: number; frase: number; listo: boolean; adelanto: number }

export function relojSuave(): RelojSuave {
  return { ms: 0, frase: -1, listo: false, adelanto: 0 }
}

/**
 * En qué ms de la frase se dibuja la boca: adelantada ADELANTO_MS a la voz,
 * pero sin pasar de `tope` (el principio de la palabra que la voz todavía no
 * empezó: ahí espera en reposo). Al arrancar una frase o una palabra que
 * estaba esperando, el adelanto crece de a poco (la boca va un rato un 60 %
 * más rápido) en vez de saltar: si saltara, se comería la primera sílaba.
 */
export function msParaLaBoca(r: RelojSuave, msBoca: number, tope: number, dtMs: number): number {
  const limite = tope - ESPERA_EN_REPOSO_MS
  r.adelanto = Math.min(ADELANTO_MS, r.adelanto + 0.6 * Math.max(0, Math.min(100, dtMs)))
  if (msBoca + r.adelanto > limite) {
    r.adelanto = limite - msBoca
    return limite
  }
  return msBoca + r.adelanto
}

/** Con un salto más grande que esto hacia adelante, se salta (al empezar, con la boca en reposo, no se nota). */
const SALTO_MS = 400
/** Cuánto tarda en corregir la mitad del error (ms). */
const SEMIVIDA_RELOJ_MS = 90
/** Si la voz se detiene (audio en pausa), la boca no se adelanta más que esto: espera. */
const ADELANTE_MAXIMO_MS = 60

/**
 * Lleva el reloj que se ve hacia el de la voz (`crudo`) sin saltos y sin ir
 * nunca para atrás: avanza con el tiempo y corrige de a poco el error (como
 * los reproductores que sincronizan el video con el audio). Sirve para el
 * reloj del audio del servidor (`currentTime` avanza a escalones) y para el
 * de la voz del navegador (que se re-engancha con cada palabra). `frase` es
 * algo que identifica la frase (su `inicio`): con otra frase, arranca de cero.
 */
export function seguirReloj(r: RelojSuave, frase: number, crudo: number, dtMs: number): number {
  if (!r.listo || r.frase !== frase || !Number.isFinite(r.ms)) {
    r.ms = crudo
    r.frase = frase
    r.listo = true
    r.adelanto = 0
    return r.ms
  }
  const dt = Math.max(0, Math.min(100, dtMs))
  const previsto = r.ms + dt
  const error = crudo - previsto
  if (error > SALTO_MS) {
    r.ms = crudo
    return r.ms
  }
  const k = 1 - Math.pow(0.5, dt / SEMIVIDA_RELOJ_MS)
  // Nunca para atrás; si la voz se detuvo, espera un poco más adelante que ella.
  r.ms = Math.max(r.ms, Math.min(previsto + error * k, crudo + ADELANTE_MAXIMO_MS))
  return r.ms
}
