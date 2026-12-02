/**
 * Qué voz usa Clara: la mejor en castellano que tenga este navegador (y qué
 * hace la cola de frases cuando una termina con un error).
 *
 * Las voces dependen del navegador y de la máquina. En Edge suelen estar las
 * «Natural» de Uruguay y Argentina (rioplatenses de verdad); en Chrome, lo
 * mejor suele ser «Google español de Estados Unidos» (castellano neutro). Se
 * prefiere una voz de mujer, porque Clara lo es; si la persona elige otra en
 * Ajustes, gana la suya.
 *
 * Puro, sin React ni `window` y sin imports de fuera de lib/clara: lo prueba
 * `npm run test:clara`. El tipo es lo mínimo de SpeechSynthesisVoice.
 */

export type VozLike = { name: string; lang: string; voiceURI: string; localService?: boolean }

/** «es_AR», «es-ar» → «es-AR». */
export function normalizarIdioma(lang: string): string {
  const [idioma, region, ...resto] = (lang ?? '').replace(/_/g, '-').split('-')
  return [idioma.toLowerCase(), ...(region ? [region.toUpperCase()] : []), ...resto].join('-')
}

function sinTildes(s: string): string {
  return s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}

const POR_IDIOMA: Record<string, number> = {
  'es-UY': 50, 'es-AR': 48,
  'es-419': 40, 'es-US': 40, 'es-MX': 40, 'es-CL': 40, 'es-CO': 40,
  'es-ES': 30,
}

/** Nombres de voces de mujer conocidas (Microsoft, Apple, Google). */
const DE_MUJER = [
  'valentina', 'elena', 'paulina', 'monica', 'sabina', 'helena', 'laura', 'lucia', 'paloma', 'dalia',
  'ximena', 'catalina', 'camila', 'marisol', 'elvira', 'abril', 'renata', 'salome', 'andrea', 'isabela',
  'google espanol',
]
/** Y de varón. */
const DE_VARON = [
  'tomas', 'mateo', 'diego', 'jorge', 'juan', 'pablo', 'raul', 'alvaro', 'alonso', 'enrique', 'gonzalo',
  'lorenzo', 'federico', 'emilio', 'carlos', 'miguel', 'jose', 'andres', 'gerardo',
]
const DE_CALIDAD = ['natural', 'online', 'neural', 'premium', 'enhanced']

function nombra(nombre: string, palabras: string[]): boolean {
  return palabras.some(p => new RegExp(`\\b${p}\\b`).test(nombre))
}

export function esCastellano(v: VozLike): boolean {
  return normalizarIdioma(v.lang).startsWith('es')
}

/** Los puntos de una voz: el idioma (Uruguay primero), si es de mujer y si suena natural. */
export function puntajeDeVoz(v: VozLike): number {
  if (!esCastellano(v)) return -Infinity
  const idioma = normalizarIdioma(v.lang)
  const nombre = sinTildes(v.name)
  let puntos = POR_IDIOMA[idioma] ?? 25
  if (nombra(nombre, DE_MUJER)) puntos += 30
  else if (nombra(nombre, DE_VARON)) puntos -= 30
  if (nombra(nombre, DE_CALIDAD)) puntos += 10
  return puntos
}

/** Las voces en castellano, de la mejor a la peor (para elegir en Ajustes). */
export function vocesEnCastellano<V extends VozLike>(voces: readonly V[]): V[] {
  return voces
    .map((v, i) => ({ v, i, p: puntajeDeVoz(v) }))
    .filter(x => x.p > -Infinity)
    .sort((a, b) => b.p - a.p || a.i - b.i)
    .map(x => x.v)
}

/**
 * La voz de Clara: la que eligió la persona (por su voiceURI) si sigue
 * estando y es en castellano; si no, la de más puntos. null si no hay ninguna
 * en castellano (Clara contesta solo por escrito).
 */
export function elegirVoz<V extends VozLike>(voces: readonly V[], preferida?: string | null): V | null {
  const enCastellano = vocesEnCastellano(voces)
  if (preferida) {
    const suya = enCastellano.find(v => v.voiceURI === preferida)
    if (suya) return suya
  }
  return enCastellano[0] ?? null
}

/**
 * Qué hace la cola de la voz (components/clara/useVozDeClara.ts) cuando una
 * frase termina con un error: con «not-allowed» el navegador no la deja
 * hablar sin un toque, así que queda bloqueada (y guarda la frase para el
 * toque); con cualquier otro, esa frase terminó y sigue con la próxima (o
 * cierra la cola y la página vuelve a escuchar).
 *
 * También «interrupted» y «canceled»: los cortes de Clara (Callar, el vigía,
 * irse de la página) sueltan los avisos de la frase antes de cancelar, así que
 * esos solo llegan por un corte de afuera (en el iPhone, una llamada o Siri).
 * Si la cola se quedara esperando, la página seguiría en «Hablando» con el
 * micrófono apagado hasta que alguien tocara Callar.
 */
export function trasUnErrorDeVoz(codigo: string): 'seguir' | 'bloquear' {
  return codigo === 'not-allowed' ? 'bloquear' : 'seguir'
}
