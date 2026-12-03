/**
 * El audio de Clara (03/12/2026): lo que se puede probar sin navegador de su
 * voz del servidor (Azure) y de su oído en Firefox.
 *
 * - La boca con audio de verdad: el volumen de la frase (su «envolvente»,
 *   medida una vez al llegar el audio) y la línea de visemas estirada a lo
 *   que dura la voz (sin el silencio del principio y del final).
 * - La cola de frases con audio: se pide el audio de las próximas mientras
 *   suena la de ahora, pero suenan siempre en orden; una que no llegó se le
 *   pasa a la voz del navegador.
 * - El audio que se manda a escuchar: WAV de 16 kHz y 16 bits (lo que acepta
 *   la API de audio corto de Azure, además del OGG/Opus de Firefox).
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`.
 */
import type { Tramo } from './visemas'

// ---------------------------------------------------------------------------
// La envolvente (el volumen a lo largo de la frase)
// ---------------------------------------------------------------------------

export type Envolvente = { niveles: number[]; msPorPaso: number }

export const MS_POR_PASO = 20

/**
 * El volumen de la frase cada `msPorPaso` ms, entre 0 y 1: la raíz del
 * promedio de los cuadrados de cada tramo, dividida por el percentil 95 (así
 * una voz baja también mueve la boca entera y un pico no aplasta el resto).
 */
export function envolvente(muestras: ArrayLike<number>, muestrasPorSegundo: number, msPorPaso = MS_POR_PASO): Envolvente {
  const porPaso = Math.max(1, Math.round(muestrasPorSegundo * msPorPaso / 1000))
  const crudos: number[] = []
  for (let i = 0; i < muestras.length; i += porPaso) {
    let suma = 0
    const hasta = Math.min(muestras.length, i + porPaso)
    for (let j = i; j < hasta; j++) suma += muestras[j] * muestras[j]
    crudos.push(Math.sqrt(suma / (hasta - i)))
  }
  const ordenados = [...crudos].sort((a, b) => a - b)
  const techo = ordenados.length ? ordenados[Math.min(ordenados.length - 1, Math.floor(ordenados.length * 0.95))] : 0
  const niveles = techo > 1e-4 ? crudos.map(x => Math.min(1, x / techo)) : crudos.map(() => 0)
  return { niveles, msPorPaso }
}

/** El volumen en el ms `ms` (interpolado); 0 fuera de la frase. */
export function nivelEn(e: Envolvente | null | undefined, ms: number): number {
  if (!e || !e.niveles.length || !(ms >= 0)) return 0
  const x = ms / e.msPorPaso
  const i = Math.floor(x)
  if (i >= e.niveles.length) return 0
  const a = e.niveles[i]
  const b = e.niveles[Math.min(e.niveles.length - 1, i + 1)]
  return a + (b - a) * (x - i)
}

/**
 * La frase que está sonando, como la ven las caras (la dibujada y la 3D):
 * cuándo empezó, su línea de visemas y el desfase medido con la voz del
 * navegador; con el audio del servidor, además, el reloj del audio de verdad
 * y su volumen.
 */
export type FraseQueSuena = {
  inicio: number
  linea: Tramo[]
  desfase: number
  /** La frase (para afinar las consonantes en la cara 3D). */
  texto?: string
  /** Con audio del servidor: en qué ms de la frase va el audio. */
  reloj?: () => number
  /** Con audio del servidor: su volumen. */
  envolvente?: Envolvente
}

/** En qué ms de la frase se está: el reloj del audio si lo hay; si no, desde que empezó, con el desfase de la voz. */
export function msDeLaFrase(f: FraseQueSuena, ahora: number): number {
  return f.reloj ? f.reloj() : ahora - f.inicio - f.desfase
}

/** El volumen de la frase en el ms `ms`, o null si no hay audio (la voz del navegador). */
export function nivelDeLaFrase(f: FraseQueSuena, ms: number): number | null {
  return f.envolvente ? nivelEn(f.envolvente, ms) : null
}

/** Dónde empieza y termina la voz (ms), sin el silencio de las puntas. null si es todo silencio. */
export function bordesDeLaVoz(e: Envolvente, umbral = 0.12): { desde: number; hasta: number } | null {
  const primero = e.niveles.findIndex(n => n >= umbral)
  if (primero < 0) return null
  let ultimo = e.niveles.length - 1
  while (ultimo > primero && e.niveles[ultimo] < umbral) ultimo--
  return { desde: primero * e.msPorPaso, hasta: (ultimo + 1) * e.msPorPaso }
}

/**
 * La línea de visemas estirada (o encogida) para que empiece en `desde` y
 * termine en `hasta` (ms del audio). La línea sale de una estimación por
 * letras; el audio dice cuánto dura de verdad.
 */
export function estirarLinea(linea: Tramo[], desde: number, hasta: number): Tramo[] {
  if (!linea.length) return []
  const total = linea[linea.length - 1].hasta
  if (!(total > 0) || !(hasta > desde)) return linea.map(t => ({ ...t }))
  const k = (hasta - desde) / total
  return linea.map(t => ({ ...t, desde: desde + t.desde * k, hasta: desde + t.hasta * k }))
}

/** La línea de una frase para su audio: estirada a la voz, o a todo el audio si no se sabe dónde está la voz. */
export function lineaParaElAudio(linea: Tramo[], e: Envolvente | null, duracionMs: number): Tramo[] {
  const bordes = e ? bordesDeLaVoz(e) : null
  return bordes ? estirarLinea(linea, bordes.desde, bordes.hasta) : estirarLinea(linea, 0, duracionMs)
}

// ---------------------------------------------------------------------------
// La cola de frases con audio del servidor
// ---------------------------------------------------------------------------

export type EstadoDeFrase = 'esperando' | 'pidiendo' | 'lista' | 'fallo'

export type FraseEnCola = { id: number; hablar: string; mostrar: string; estado: EstadoDeFrase }

/** Cuántos audios se piden a la vez (la que suena y las próximas). */
export const PEDIDOS_A_LA_VEZ = 2

/** Las frases que hay que pedir ahora: las primeras que esperan, sin pasar de `aLaVez` en vuelo. */
export function aPedir(cola: readonly FraseEnCola[], aLaVez = PEDIDOS_A_LA_VEZ): number[] {
  const enVuelo = cola.filter(f => f.estado === 'pidiendo').length
  const lugar = Math.max(0, aLaVez - enVuelo)
  return cola.filter(f => f.estado === 'esperando').slice(0, lugar).map(f => f.id)
}

/** Lo que pasa con la primera de la cola: suena (su audio llegó), se le pasa al navegador (falló) o se espera. */
export function queHacerConLaPrimera(cola: readonly FraseEnCola[]): { que: 'sonar' | 'navegador'; frase: FraseEnCola } | { que: 'esperar' } | { que: 'vacia' } {
  const primera = cola[0]
  if (!primera) return { que: 'vacia' }
  if (primera.estado === 'lista') return { que: 'sonar', frase: primera }
  if (primera.estado === 'fallo') return { que: 'navegador', frase: primera }
  return { que: 'esperar' }
}

/** Cambia el estado de una frase (si sigue en la cola: una que se calló no vuelve). */
export function marcar(cola: readonly FraseEnCola[], id: number, estado: EstadoDeFrase): FraseEnCola[] {
  return cola.map(f => (f.id === id ? { ...f, estado } : f))
}

/**
 * Si el cuerpo de un 429 de la voz o del oído del servidor es el del tope del
 * día: lo dice con `tope: 'del_dia'`. El del límite por minuto (muchos
 * pedidos seguidos) no lo trae.
 */
export function esElTopeDelDia(cuerpo: unknown): boolean {
  return typeof cuerpo === 'object' && cuerpo !== null && (cuerpo as { tope?: unknown }).tope === 'del_dia'
}

/**
 * Después de un error de la voz del servidor: con 503 (sin configurar o
 * apagada), 401/403 (sin permiso) o el tope del día no tiene sentido
 * insistir en esta visita; con lo demás (la red, Azure caído, el límite por
 * minuto), se vuelve a probar con la respuesta siguiente.
 */
export function trasUnFalloDelServidor(estado: number | null, topeDelDia = false): 'por_la_visita' | 'por_esta_respuesta' {
  if (estado === 429) return topeDelDia ? 'por_la_visita' : 'por_esta_respuesta'
  return estado !== null && [401, 403, 503].includes(estado) ? 'por_la_visita' : 'por_esta_respuesta'
}

// ---------------------------------------------------------------------------
// El audio que se manda a escuchar
// ---------------------------------------------------------------------------

/** La API de audio corto de Azure acepta WAV de esto. */
export const MUESTRAS_POR_SEGUNDO_WAV = 16_000

/** Pasa de una frecuencia a otra (interpolación lineal; alcanza para la voz). */
export function remuestrear(muestras: ArrayLike<number>, de: number, a: number): Float32Array {
  if (de === a) return Float32Array.from(muestras as ArrayLike<number>)
  const largo = Math.max(0, Math.floor(muestras.length * a / de))
  const salida = new Float32Array(largo)
  const paso = de / a
  for (let i = 0; i < largo; i++) {
    const x = i * paso
    const j = Math.floor(x)
    const f = x - j
    const s0 = muestras[j] ?? 0
    const s1 = muestras[Math.min(muestras.length - 1, j + 1)] ?? s0
    salida[i] = s0 + (s1 - s0) * f
  }
  return salida
}

/** Un WAV PCM de 16 bits, mono, con las muestras (entre -1 y 1). */
export function wavPcm16(muestras: ArrayLike<number>, muestrasPorSegundo = MUESTRAS_POR_SEGUNDO_WAV): Uint8Array<ArrayBuffer> {
  const datos = muestras.length * 2
  const b = new Uint8Array(44 + datos)
  const v = new DataView(b.buffer)
  const texto = (en: number, s: string) => { for (let i = 0; i < s.length; i++) b[en + i] = s.charCodeAt(i) }
  texto(0, 'RIFF')
  v.setUint32(4, 36 + datos, true)
  texto(8, 'WAVE')
  texto(12, 'fmt ')
  v.setUint32(16, 16, true)
  v.setUint16(20, 1, true) // PCM
  v.setUint16(22, 1, true) // mono
  v.setUint32(24, muestrasPorSegundo, true)
  v.setUint32(28, muestrasPorSegundo * 2, true)
  v.setUint16(32, 2, true)
  v.setUint16(34, 16, true)
  texto(36, 'data')
  v.setUint32(40, datos, true)
  for (let i = 0; i < muestras.length; i++) {
    const s = Math.max(-1, Math.min(1, muestras[i]))
    v.setInt16(44 + i * 2, s < 0 ? Math.round(s * 0x8000) : Math.round(s * 0x7fff), true)
  }
  return b
}

/**
 * Cómo grabar el turno: OGG/Opus va directo a Azure (Firefox lo graba así);
 * cualquier otro formato que el navegador sepa grabar se pasa a WAV antes de
 * mandarlo. null si el navegador no graba nada.
 */
export function formatoDeGrabacion(soporta: (tipo: string) => boolean): { tipo: string; aWav: boolean } | null {
  if (soporta('audio/ogg;codecs=opus')) return { tipo: 'audio/ogg;codecs=opus', aWav: false }
  for (const tipo of ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/aac']) {
    if (soporta(tipo)) return { tipo, aWav: true }
  }
  return null
}
