/**
 * La oficina del Escuadrón Lechuza en pixel art (14/12/2026): el lugar, dónde
 * está cada uno según lo que hace y el dibujo de un momento.
 *
 * Ivan: «si está jugando, si está descansando, si está haciendo algo, si está
 * trabajando, si está buscando cosas por su cuenta». Lo que cuenta el
 * servidor (GET /escuadron) es uno de tres estados y acá se vuelve un lugar:
 * - trabajando: en su escritorio, tecleando en la compu;
 * - buscando (por su cuenta): en la biblioteca o en el pizarrón (si ya están
 *   ocupados, en su escritorio con la lupa);
 * - descansando: cada uno en su rincón: el sillón, los pufs, el almohadón,
 *   la mesa de las cartas (jugando) o la cafetera.
 *
 * Con movimiento (Ivan, 14/12/2026: «armales movimiento… que se muevan las
 * nubes… típica animación GBA»): los que descansan despiertos se levantan
 * cada tanto y caminan a la ventana, la biblioteca, el pizarrón o la
 * cafetera, y vuelven; el que trabaja se estira; las nubes pasan por las
 * ventanas (de noche titilan las estrellas y cada tanto cae una fugaz), la
 * lechuza de la pared mira para los costados y parpadea, la cafetera gotea y
 * flota polvo en la luz del sol.
 *
 * Un micromundo (Ivan, 14/12/2026: «que realmente ellos sientan que tienen
 * vida… su hora de descanso para almorzar… de 1 de la tarde a 2 de la
 * tarde»): de 13 a 14 de Montevideo almuerzan en su rincón (Tomás y Bruno en
 * la mesa, Clara con el mate) y el reloj de la pared marca la hora de acá.
 * Lo que entregan de verdad queda en su escritorio (una carpeta) y, si algo
 * salió mal, arriba aparece un cartel rojo. La biblioteca es el archivo: se
 * toca y se abre todo lo que hizo el Escuadrón.
 *
 * El dibujo es a la resolución nativa (ANCHO × ALTO) y lo escala la página
 * sin suavizar. Devuelve dónde quedó cada uno, para saber a quién se tocó.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:escuadron`.
 */
import {
  ALTO_CABEZA, ANCHO_PERSONAJE, ANTEOJOS, AURICULARES, BARBA, BRAZO_ARRIBA, CARA, CARA_DE_COSTADO, COLORES_DEL_ALMUERZO, CONTORNO, EN_LAS_MANOS,
  MANO, OJOS_CERRADOS, PELO_DE_ESPALDA, PELO_DE_FRENTE, PERSONAJES, PERSONAJE_DE, PIERNAS, PIERNAS_PASO, PIERNAS_SENTADO,
  TORSO, TORSO_DE_ESPALDA, TORSO_DE_ESPALDA_BRAZO_ARRIBA, paletaDe, paletaDeLoQueTiene, type Capa, type ObjetoDelEscritorio,
  type Peinado, type Personaje,
} from './arte'
import { Lienzo, anchoDe, anchoDelTexto, escribir, type Grilla, type Paleta, type Rect } from './pintor'

export const ANCHO = 352
/**
 * La renovación de la oficina (Ivan, 15/12/2026: «quedan como amontonados…
 * quizás podemos subir más las paredes… ¡renovación de oficina!»): la pared
 * sube y arriba queda una galería con los cuadros de los precursores. La sala
 * de siempre (ALTO_SALA) se pinta igual que antes, con sus mismas medidas, y
 * va debajo de la galería (TECHO).
 */
export const TECHO = 30
const ALTO_SALA = 200
export const ALTO = ALTO_SALA + TECHO

export const ESTADOS = ['trabajando', 'buscando', 'atento', 'descansando'] as const
export type EstadoEnLaOficina = (typeof ESTADOS)[number]

/**
 * Lo que hace falta de cada integrante para dibujarlo. `entrega`: hoy dejó
 * algo terminado (la carpeta en su escritorio); `alerta`: algo le salió mal
 * (el cartel rojo arriba de su escritorio).
 */
export type EnLaOficina = { clave: string; nombre?: string; estado: string; entrega?: boolean; alerta?: boolean }

export type Actividad =
  | 'tecleando' | 'buscando' | 'leyendo' | 'celular' | 'jugando' | 'durmiendo' | 'cafe' | 'mirando' | 'caminando'
  | 'comiendo' | 'mate' | 'charlando'
export type Pose = 'escritorio' | 'mesa' | 'sentado' | 'parado' | 'espalda' | 'caminando'
export type Direccion = 'arriba' | 'abajo' | 'izq' | 'der'

/** Dónde está y qué hace. `x`: el borde izquierdo; `y`: el borde de arriba de la cabeza. */
export type Lugar = {
  clave: string
  x: number
  y: number
  pose: Pose
  actividad: Actividad
  /** El rincón: el escritorio de cada uno, «biblioteca», «sillon_izq»… («paseo» mientras camina). */
  rincon: string
  brazoArriba?: boolean
  /** Caminando: para dónde va y el cuadro del paso (0 a 3). */
  mira?: Direccion
  paso?: number
  /** Lo que lleva en la mano al volver. */
  lleva?: 'taza'
  /** Con quién está (charlando, jugando a las cartas o tomando un café): se turnan para hablar. */
  con?: string
}

/** Dónde quedó cada uno en el dibujo, para saber a quién se tocó. */
export type Caja = { clave: string; x: number; y: number; w: number; h: number }

// ── El lugar ─────────────────────────────────────────────────────────────────

const PARED = 48 // de 0 a 47, la pared; de ahí para abajo, el piso
const ESCRITORIO_ANCHO = 40
const ESCRITORIO_ALTO = 16
/** La parte de abajo de cada fila de escritorios: la fila de arriba y la de abajo. */
const FILAS_DE_ESCRITORIOS = [88, 150]

/** El escritorio de cada uno: en el orden del Escuadrón, de a cuatro por fila. */
export function escritorioDe(indice: number): { x: number; y: number } {
  return { x: 8 + (indice % 4) * 48, y: FILAS_DE_ESCRITORIOS[Math.floor(indice / 4)] }
}

/** Los lugares para buscar por su cuenta, en orden: la biblioteca y el pizarrón. */
const PARA_BUSCAR: readonly Omit<Lugar, 'clave' | 'actividad'>[] = [
  { x: 218, y: 60, pose: 'espalda', rincon: 'biblioteca_1', brazoArriba: true },
  { x: 234, y: 60, pose: 'espalda', rincon: 'biblioteca_2' },
  { x: 258, y: 47, pose: 'espalda', rincon: 'pizarron_1', brazoArriba: true },
  { x: 280, y: 47, pose: 'espalda', rincon: 'pizarron_2' },
]

const MESA_DE_JUEGO = { x: 222, y: 118, w: 34 }
const SILLON = { x: 268, y: 110, w: 68 }
const MESITA = { x: 284, y: 152, w: 32 }
const PUFS = [{ x: 220, y: 160, color: '#e8823a' }, { x: 318, y: 168, color: '#5b7fd1' }]
const ALMOHADON = { x: 268, y: 181 }

/** El rincón de cada uno cuando descansa: no se pisan. */
const PARA_DESCANSAR: Record<string, Omit<Lugar, 'clave'>> = {
  sofia: { x: PUFS[1].x + 8, y: PUFS[1].y, pose: 'sentado', actividad: 'leyendo', rincon: 'puf_azul' },
  martina: { x: SILLON.x + 12, y: SILLON.y - 2, pose: 'sentado', actividad: 'celular', rincon: 'sillon_izq' },
  lucia: { x: ALMOHADON.x + 5, y: ALMOHADON.y - 15, pose: 'sentado', actividad: 'leyendo', rincon: 'almohadon' },
  tomas: { x: MESA_DE_JUEGO.x + 4, y: MESA_DE_JUEGO.y - 28, pose: 'mesa', actividad: 'jugando', rincon: 'cartas_1' },
  bruno: { x: MESA_DE_JUEGO.x + 20, y: MESA_DE_JUEGO.y - 28, pose: 'mesa', actividad: 'jugando', rincon: 'cartas_2' },
  ramiro: { x: PUFS[0].x + 8, y: PUFS[0].y, pose: 'sentado', actividad: 'durmiendo', rincon: 'puf_naranja' },
  clara: { x: 318, y: 63, pose: 'parado', actividad: 'cafe', rincon: 'cafetera' },
  valentina: { x: SILLON.x + 44, y: SILLON.y - 2, pose: 'sentado', actividad: 'durmiendo', rincon: 'sillon_der' },
}
/**
 * El almuerzo (de 13 a 14, como en Tienda): cada uno en su rincón, con su
 * plato; Tomás y Bruno en la mesa (sin cartas) y Clara con el mate. Nadie
 * duerme ni sale a pasear: están comiendo.
 */
const PARA_ALMORZAR: Record<string, Omit<Lugar, 'clave'>> = Object.fromEntries(
  Object.entries(PARA_DESCANSAR).map(([clave, lugar]) => [
    clave,
    { ...lugar, actividad: clave === 'clara' ? 'mate' : 'comiendo' },
  ]),
)

/** Para alguien que no está en la lista de arriba (no debería pasar): de pie junto a la planta. */
const DE_PIE = { x: 196, y: 70, pose: 'parado' as const, actividad: 'cafe' as const, rincon: 'planta' }

function estadoValido(estado: string): EstadoEnLaOficina {
  return (ESTADOS as readonly string[]).includes(estado) ? (estado as EstadoEnLaOficina) : 'descansando'
}

function enSuEscritorio(clave: string, indice: number, actividad: Actividad): Lugar {
  const e = escritorioDe(indice)
  return { clave, x: e.x + 14, y: e.y - 32, pose: 'escritorio', actividad, rincon: `escritorio_${indice}` }
}

/**
 * Dónde está cada uno según lo que hace. Los que buscan toman los lugares de
 * búsqueda en el orden del Escuadrón; si sobran, buscan en su escritorio.
 * A la hora del almuerzo (`almuerzo`), todos los que no están trabajando en
 * algo de verdad almuerzan en su rincón. Pura.
 */
export function ubicar(integrantes: readonly EnLaOficina[], almuerzo = false): Record<string, Lugar> {
  const lugares: Record<string, Lugar> = {}
  let buscando = 0
  integrantes.forEach((integrante, i) => {
    const { clave } = integrante
    const indice = PERSONAJES.findIndex(p => p.clave === clave)
    const escritorio = indice >= 0 ? indice : i
    const estado = estadoValido(integrante.estado)
    if (estado === 'trabajando') {
      lugares[clave] = enSuEscritorio(clave, escritorio, 'tecleando')
    } else if (almuerzo) {
      lugares[clave] = { clave, ...(PARA_ALMORZAR[clave] ?? DE_PIE) }
    } else if (estado === 'buscando') {
      const lugar = PARA_BUSCAR[buscando++]
      lugares[clave] = lugar ? { clave, ...lugar, actividad: 'buscando' } : enSuEscritorio(clave, escritorio, 'buscando')
    } else {
      lugares[clave] = { clave, ...(PARA_DESCANSAR[clave] ?? DE_PIE) }
    }
  })
  return lugares
}

// ── Los paseos: los que descansan despiertos se levantan cada tanto ──────────

/** El alto de alguien parado: la cabeza, el torso y las piernas. */
const ALTO_PARADO = ALTO_CABEZA + 6 + 5
/** Pixeles por segundo: a 30 cuadros por segundo, uno por cuadro (como en las consolas de antes). */
export const VELOCIDAD = 30

/** Un punto del camino: dónde pisa (x del borde izquierdo, y del piso). */
type Punto = readonly [number, number]

/**
 * Un paseo: de su rincón a otro lugar de la oficina, un rato ahí y de vuelta.
 * Cada uno va a un lugar suyo, así dos no caen en el mismo; si ese lugar está
 * ocupado (alguien busca ahí por su cuenta), no sale. Los caminos van derecho
 * por los pasillos (todos los tramos son horizontales o verticales): el de
 * atrás, junto a la pared (y 68), el del medio (x 200) y los de adelante del
 * sillón (y 146) y de los pufs (y 196).
 */
export type Paseo = {
  destino: string
  pasos: readonly Punto[]
  alLlegar: Pick<Lugar, 'pose' | 'actividad' | 'brazoArriba'>
  /** Segundos que se queda. */
  quedarse: number
  /** Segundos de un paseo al otro (contando el paseo). */
  cada: number
  /** A los cuántos segundos sale la primera vez (así no salen todos juntos, ni en t = 0). */
  empieza: number
  /** Lo que trae en la mano al volver. */
  vuelveCon?: 'taza'
}

const MIRA_AFUERA = { pose: 'espalda', actividad: 'mirando' } as const
/** Saca un libro o anota en el pizarrón: de espaldas, con el brazo arriba. */
const CON_LA_MANO = { pose: 'espalda', actividad: 'mirando', brazoArriba: true } as const

export const PASEOS: Readonly<Record<string, Paseo>> = {
  sofia: {
    destino: 'biblioteca_2', pasos: [[326, 196], [200, 196], [200, 83], [234, 83]], alLlegar: CON_LA_MANO,
    quedarse: 6, cada: 55, empieza: 4,
  },
  martina: {
    destino: 'ventana_1', pasos: [[280, 146], [200, 146], [200, 68], [34, 68], [34, 52]], alLlegar: MIRA_AFUERA,
    quedarse: 6, cada: 63, empieza: 12,
  },
  lucia: {
    destino: 'pizarron_1', pasos: [[273, 196], [200, 196], [200, 70], [258, 70]], alLlegar: CON_LA_MANO,
    quedarse: 6, cada: 58, empieza: 24,
  },
  tomas: {
    destino: 'ventana_2', pasos: [[226, 100], [200, 100], [200, 68], [160, 68], [160, 52]], alLlegar: MIRA_AFUERA,
    quedarse: 6, cada: 47, empieza: 33,
  },
  bruno: {
    destino: 'cafetera_2', pasos: [[242, 100], [242, 86], [296, 86]], alLlegar: { pose: 'parado', actividad: 'cafe' },
    quedarse: 7, cada: 51, empieza: 18, vuelveCon: 'taza',
  },
  clara: {
    destino: 'pizarron_2', pasos: [[318, 86], [280, 86], [280, 70]], alLlegar: CON_LA_MANO,
    quedarse: 6, cada: 66, empieza: 40,
  },
}

/** Lo que mide un camino, en pixeles. */
export function largoDelCamino(pasos: readonly Punto[]): number {
  let largo = 0
  for (let i = 1; i < pasos.length; i++) largo += Math.abs(pasos[i][0] - pasos[i - 1][0]) + Math.abs(pasos[i][1] - pasos[i - 1][1])
  return largo
}

/** Dónde pisa y para dónde mira, a `d` pixeles de la salida. */
function enElCamino(pasos: readonly Punto[], d: number): { x: number; y: number; mira: Direccion } {
  for (let i = 1; i < pasos.length; i++) {
    const [x0, y0] = pasos[i - 1]
    const [x1, y1] = pasos[i]
    const tramo = Math.abs(x1 - x0) + Math.abs(y1 - y0)
    if (d <= tramo || i === pasos.length - 1) {
      const f = tramo ? Math.min(1, d / tramo) : 1
      const mira: Direccion = x1 > x0 ? 'der' : x1 < x0 ? 'izq' : y1 < y0 ? 'arriba' : 'abajo'
      return { x: Math.round(x0 + (x1 - x0) * f), y: Math.round(y0 + (y1 - y0) * f), mira }
    }
    d -= tramo
  }
  return { x: pasos[0][0], y: pasos[0][1], mira: 'abajo' }
}

/** Dónde anda alguien que salió a pasear, o null si está en su lugar. */
function dondeAnda(lugar: Lugar, t: number, ocupados: ReadonlySet<string>): Lugar | null {
  const paseo = PASEOS[lugar.clave]
  if (!paseo || lugar.rincon !== PARA_DESCANSAR[lugar.clave]?.rincon) return null
  // Dormido no sale, y almorzando tampoco: está comiendo.
  if (lugar.actividad === 'durmiendo' || lugar.actividad === 'comiendo' || lugar.actividad === 'mate') return null
  if (ocupados.has(paseo.destino)) return null
  const s = t / 1000 - paseo.empieza
  if (s < 0) return null
  const c = s % paseo.cada
  const ida = largoDelCamino(paseo.pasos) / VELOCIDAD
  const caminando = (d: number, pasos: readonly Punto[], lleva?: 'taza'): Lugar => {
    const p = enElCamino(pasos, d)
    return {
      clave: lugar.clave, x: p.x, y: p.y - ALTO_PARADO, pose: 'caminando', actividad: 'caminando', rincon: 'paseo',
      mira: p.mira, paso: Math.floor(d / 4) % 4, lleva,
    }
  }
  if (c < ida) return caminando(c * VELOCIDAD, paseo.pasos)
  if (c < ida + paseo.quedarse) {
    const [x, y] = paseo.pasos[paseo.pasos.length - 1]
    return { clave: lugar.clave, x, y: y - ALTO_PARADO, ...paseo.alLlegar, rincon: paseo.destino }
  }
  if (c < 2 * ida + paseo.quedarse) {
    return caminando((c - ida - paseo.quedarse) * VELOCIDAD, [...paseo.pasos].reverse(), paseo.vuelveCon)
  }
  return null
}

/**
 * Dónde está cada uno en el momento `t` (milisegundos): los que descansan
 * despiertos salen a pasear cada tanto (PASEOS); los demás, donde los puso
 * `ubicar`. Pura.
 */
export function enMovimiento(lugares: Readonly<Record<string, Lugar>>, t: number): Record<string, Lugar> {
  const ocupados = new Set(Object.values(lugares).map(l => l.rincon))
  const ahora: Record<string, Lugar> = {}
  for (const [clave, lugar] of Object.entries(lugares)) ahora[clave] = dondeAnda(lugar, t, ocupados) ?? lugar
  return ahora
}

/**
 * Si es de noche en Montevideo (de 20 a 7): por las ventanas se ven las
 * estrellas. Uruguay no tiene horario de verano. Pura.
 */
export function esDeNoche(momento: Date): boolean {
  const hora = (momento.getUTCHours() + 21) % 24
  return hora < 7 || hora >= 20
}

/** Los minutos del día en Montevideo (UTC−3, sin horario de verano): 0 a 1439. Pura. */
export function minutosEnMontevideo(momento: Date): number {
  return (((momento.getUTCHours() + 21) % 24) * 60) + momento.getUTCMinutes()
}

/**
 * Si es la hora del almuerzo: de 13:00 a 13:59 de Montevideo, como en Tienda
 * (Ivan, 14/12/2026: «tiene que ser igual al nuestro, de 1 de la tarde a 2 de
 * la tarde»). Pura.
 */
export function esHoraDeAlmorzar(momento: Date): boolean {
  return Math.floor(minutosEnMontevideo(momento) / 60) === 13
}

// ── Los colores del lugar ────────────────────────────────────────────────────

const C = {
  pared: '#efe3c8', paredRaya: '#e6d7b6', moldura: '#a8703f', molduraLuz: '#d39a6a', zocalo: '#b9835a',
  zocaloRaya: '#9c6a45', guarda: '#6e4630', piso: '#d9a66c', piso2: '#d29d62', pisoJunta: '#b98450',
  madera: '#c58a4f', maderaLuz: '#e0a96b', maderaFrente: '#a66b3d', maderaOscura: '#7d4f2c', madera2: '#8a5a36',
  placa: '#3a2a30', placaTexto: '#f5e6c8', silla: '#4a5b78', sillaLuz: '#6a7ea0', compu: '#c3c9d3', compuLuz: '#dde2ea',
  compuBorde: '#5d6470', blanco: '#f8f4ec', alfombra: '#6fa6a0', alfombraBorde: '#4d7f7a', alfombraDibujo: '#8cc0b8',
  sillon: '#c4544a', sillonSombra: '#9a3c35', sillonLuz: '#e07a6a', pano: '#3f8f5a', panoLuz: '#56a872',
  maceta: '#c0643c', macetaSombra: '#954a2a', hoja: '#4f9a4a', hojaOscura: '#3b7a3a', hojaLuz: '#74c06a',
  burbuja: '#ffffff', etiqueta: '#2a1f33', etiquetaTexto: '#fff6dc', elegido: '#ffd23f',
}

// ── La pared, el piso y lo que está colgado ──────────────────────────────────

const VENTANAS = [{ x: 20, y: 7 }, { x: 146, y: 7 }] as const
/** La biblioteca, que es el archivo del Escuadrón (se toca y se abre). */
const BIBLIOTECA = { x: 214, y: 12, w: 32, h: 52 } as const
/** La clave de la caja de la biblioteca (no es nadie del Escuadrón). */
export const ARCHIVO = '#archivo'
/** El pizarrón, que es la pizarra del Escuadrón (se toca y se abre: lo que nos pidieron y el plan). */
const PIZARRON = { x: 254, y: 10, w: 42, h: 30 } as const
/** La clave de la caja del pizarrón (no es nadie del Escuadrón). */
export const PIZARRA = '#pizarra'
/** El reloj de la pared: marca la hora de Montevideo. */
const RELOJ_EN = { x: 124, y: 9 }
const VENTANA_ANCHO = 40
const VENTANA_ALTO = 27
const LECHUZA_EN = { x: 88, y: 4 }
const CAFETERA_EN = { x: 306, y: 20 }
/**
 * El mostrador de la cafetera (el escritorio más grande de la oficina), la
 * cafetera y la taza, en coordenadas de la sala. La cafetera, la taza y el
 * funko de Margarita se apoyan en la tapa del mostrador: su fila de abajo es
 * la de arriba del mostrador (MOSTRADOR.y). Con esto las pruebas miran que
 * el funko no tape nada y quede adentro.
 */
export const MOSTRADOR: Rect = { x: CAFETERA_EN.x, y: CAFETERA_EN.y + 16, w: 40, h: 28 }
export const CAFETERA: Rect = { x: CAFETERA_EN.x + 8, y: CAFETERA_EN.y, w: 14, h: 17 }
const TAZA_DIBUJO: Grilla = ['owwo', 'owwoo', 'oooo']
/** La taza, a la izquierda de la cafetera (a la derecha está el funko de Margarita). */
export const TAZA: Rect = { x: CAFETERA_EN.x + 2, y: MOSTRADOR.y - (TAZA_DIBUJO.length - 1), w: anchoDe(TAZA_DIBUJO), h: TAZA_DIBUJO.length }

/**
 * Los cuadros de los precursores, colgados en la pared (Ivan, 15/12/2026: «la
 * idea es que los cuadros estén dentro de la oficina, colgados»): Doña Tina,
 * Tinín, DogTi y CatTi, los primeros agentes. Dos entre la ventana y la
 * lechuza y dos arriba de la planta. Se tocan y se abren (lib/escuadron/precursores.ts).
 */
export const PRECURSOR = '#precursor:'
export const CUADROS: readonly { clave: 'dona_tina' | 'tinin' | 'dogti' | 'catti'; x: number; y: number }[] = [
  // En la galería de arriba (coordenadas de toda la oficina), repartidos, con la placa en el medio.
  { clave: 'dona_tina', x: 62, y: 8 },
  { clave: 'tinin', x: 126, y: 8 },
  { clave: 'dogti', x: 210, y: 8 },
  { clave: 'catti', x: 274, y: 8 },
]
const CUADRO_ANCHO = 16
const CUADRO_ALTO = 18
// Las caras llenan el cuadro (Ivan: «el gato está bien pero el resto están re chiquitos»): 14×14 cada una.
const CARA_ROBOT = [
  '.oooooooooooo.', 'oggggggggggggo', 'oggggggggggggo', 'oggwwwggwwwggo', 'oggwkwggwkwggo', 'oggwwwggwwwggo',
  'oggggggggggggo', 'ogggmmmmmmgggo', 'oggggggggggggo', '.oooooooooooo.', '....oooooo....',
]
const ROBOT = { o: '#3730a3', g: '#818cf8', w: '#f8fafc', k: '#1e1b4b', m: '#3730a3' }
const CARITAS: Record<string, { grilla: Grilla; paleta: Paleta }> = {
  // Doña Tina, con su moño.
  dona_tina: { grilla: ['...ppp..ppp...', '...pppppppp...', '...ppp..ppp...', ...CARA_ROBOT], paleta: { ...ROBOT, p: '#f472b6' } },
  // Tinín, con su gorrita.
  tinin: { grilla: ['....aaaaaa....', '...aaaaaaaa...', '..aaaaaaaaaaaa', ...CARA_ROBOT], paleta: { ...ROBOT, a: '#f59e0b' } },
  // DogTi, el perro.
  dogti: {
    grilla: [
      'dd..........dd', 'ddd........ddd', 'dddbbbbbbbbddd', '.ddbbbbbbbbdd.', '..bbbbbbbbbb..', '..bbebbbbebb..',
      '..bbbbbbbbbb..', '..bbbbnnbbbb..', '...bbbnnbbb...', '...bbbbbbbb...', '....bbttbb....', '......tt......',
    ],
    paleta: { d: '#6b4226', b: '#b07a4a', e: '#1f1a17', n: '#1f1a17', t: '#f472b6' },
  },
  // CatTi, la gata.
  catti: {
    grilla: [
      'k............k', 'kk..........kk', 'kkk........kkk', 'kkkk......kkkk', 'kkkkkkkkkkkkkk', 'kkkkkkkkkkkkkk',
      'kkvvkkkkkkvvkk', 'kkvekkkkkkvekk', 'kkkkkkkkkkkkkk', 'kkkkkknnkkkkkk', '.kkkkkkkkkkkk.', '..kkkkkkkkkk..',
      '...kkkkkkkk...',
    ],
    paleta: { k: '#a78bfa', v: '#34d399', e: '#1f1a17', n: '#f472b6' },
  },
}

function cuadroColgado(l: Lienzo, clave: string, x: number, y: number): void {
  // La lucecita de galería de arriba (un brazo y la barra de bronce).
  l.rect(x + CUADRO_ANCHO / 2, y - 4, 1, 2, '#8a6a2a')
  l.rect(x + 4, y - 3, CUADRO_ANCHO - 8, 2, '#c9a24a')
  l.marco(x, y, CUADRO_ANCHO, CUADRO_ALTO, '#6b4226', '#f4ead8')
  const cara = CARITAS[clave]
  if (cara) l.sprite(cara.grilla, cara.paleta, x + 1, y + 1)
  l.rect(x + 3, y + CUADRO_ALTO - 2, CUADRO_ANCHO - 6, 1, '#d6b46a')   // la plaquita dorada
}

/** La galería de arriba: la pared que sigue, la moldura del techo, los cuadros y su placa. */
function galeria(l: Lienzo, op: Opciones): void {
  l.rect(0, 0, ANCHO, TECHO, C.pared)
  for (let x = 4; x < ANCHO; x += 8) l.rect(x, 0, 1, TECHO, C.paredRaya)
  l.rect(0, 0, ANCHO, 3, C.moldura)
  l.rect(0, 3, ANCHO, 1, C.molduraLuz)
  for (const c of CUADROS) cuadroColgado(l, c.clave, c.x, c.y)
  // La placa «PRECURSORES», entre el segundo y el tercero.
  const texto = 'PRECURSORES'
  const ancho = anchoDelTexto(texto)
  const x = Math.floor((CUADROS[1].x + CUADRO_ANCHO + CUADROS[2].x - ancho - 4) / 2)
  const y = CUADROS[1].y + 5
  l.marco(x, y, ancho + 4, 8, CONTORNO, C.placa)
  escribir(l, texto, x + 2, y + 2, C.placaTexto)
  l.punto(x + 1, y - 1, '#9aa3ad')
  l.punto(x + ancho + 2, y - 1, '#9aa3ad')
  // El cuadro con el mouse encima: el borde amarillo de siempre.
  const marcado = CUADROS.find(c => c.clave === op.cuadroResaltado)
  if (marcado) {
    l.rect(marcado.x - 1, marcado.y - 1, CUADRO_ANCHO + 2, 1, C.elegido)
    l.rect(marcado.x - 1, marcado.y + CUADRO_ALTO, CUADRO_ANCHO + 2, 1, C.elegido)
    l.rect(marcado.x - 1, marcado.y - 1, 1, CUADRO_ALTO + 2, C.elegido)
    l.rect(marcado.x + CUADRO_ANCHO, marcado.y - 1, 1, CUADRO_ALTO + 2, C.elegido)
  }
  if (op.noche) l.velo(0, 0, ANCHO, TECHO, '#0b123340')
}

function vidrioDe(v: { x: number; y: number }): Rect {
  return { x: v.x + 3, y: v.y + 3, w: VENTANA_ANCHO - 6, h: VENTANA_ALTO - 6 }
}

/**
 * Lo que no se mueve (la pared, el piso y los muebles de la pared) se pinta
 * una vez y se guarda: cada cuadro arranca de una copia y le pinta encima lo
 * que se mueve. Así se puede ir a 30 cuadros por segundo sin gastar.
 */
let fondoGuardado: { noche: boolean; datos: Uint8ClampedArray } | null = null

function fondo(l: Lienzo, noche: boolean, t: number, minutos: number | null): void {
  if (fondoGuardado && fondoGuardado.noche === noche && fondoGuardado.datos.length === l.datos.length) {
    l.datos.set(fondoGuardado.datos)
  } else {
    fondoFijo(l, noche)
    fondoGuardado = { noche, datos: l.datos.slice() }
  }
  VENTANAS.forEach((v, cual) => cielo(l, v, noche, t, cual))
  ojosDeLaLechuza(l, t)
  cafeteraAndando(l, t)
  if (minutos !== null) reloj(l, minutos)
}

function fondoFijo(l: Lienzo, noche: boolean): void {
  // La pared, con rayas suaves, la moldura y el zócalo de madera.
  l.rect(0, 0, ANCHO, 34, C.pared)
  for (let x = 4; x < ANCHO; x += 8) l.rect(x, 0, 1, 34, C.paredRaya)
  l.rect(0, 33, ANCHO, 1, C.molduraLuz)
  l.rect(0, 34, ANCHO, 1, C.moldura)
  l.rect(0, 35, ANCHO, 11, C.zocalo)
  l.rect(0, 35, ANCHO, 1, C.molduraLuz)
  for (let x = 15; x < ANCHO; x += 16) l.rect(x, 36, 1, 10, C.zocaloRaya)
  l.rect(0, 46, ANCHO, 2, C.guarda)
  // El piso de tablas, con las juntas corridas fila por fila.
  for (let y = PARED, fila = 0; y < ALTO_SALA; y += 8, fila++) {
    l.rect(0, y, ANCHO, 8, fila % 2 ? C.piso2 : C.piso)
    l.rect(0, y, ANCHO, 1, C.pisoJunta)
    for (let x = (fila * 23) % 40; x < ANCHO; x += 40) l.rect(x, y, 1, 8, C.pisoJunta)
  }
  for (const v of VENTANAS) marcoDeVentana(l, v.x, v.y)
  if (!noche) for (const v of VENTANAS) luzDelSol(l, v.x)
  cartelDeLaLechuza(l, LECHUZA_EN.x, LECHUZA_EN.y)
  biblioteca(l, BIBLIOTECA.x, BIBLIOTECA.y)
  placaDelArchivo(l)
  pizarron(l, PIZARRON.x, PIZARRON.y)
  cafetera(l, CAFETERA_EN.x, CAFETERA_EN.y)
  funkoDeMargarita(l)
  alfombra(l, 262, 142, 82, 54)
  planta(l, 196, 30, true)
  planta(l, 0, 168, false)
}

/** El marco y el alféizar (el vidrio, con el cielo, se pinta en cada cuadro). */
function marcoDeVentana(l: Lienzo, x: number, y: number): void {
  l.marco(x, y, VENTANA_ANCHO, VENTANA_ALTO, '#6b5a4a', '#fdf8ee')
  l.rect(x - 2, y + VENTANA_ALTO, VENTANA_ANCHO + 4, 2, '#d8c49e')
  l.rect(x - 2, y + VENTANA_ALTO + 2, VENTANA_ANCHO + 4, 1, '#b39a72')
}

/** La luz que entra por la ventana y cae en el piso, corrida a la derecha; el marco del medio deja su sombra. */
function luzDelSol(l: Lienzo, x: number): void {
  const ancho = VENTANA_ANCHO - 6
  for (let y = PARED + 1; y < PARED + 44; y++) {
    const corre = Math.floor((y - PARED) / 2)
    const color = y < PARED + 34 ? '#fff3c824' : '#fff3c812'
    for (let i = 0; i < ancho; i++) {
      if (i === ancho / 2 - 1 || i === ancho / 2) continue
      l.punto(x + 3 + corre + i, y, color)
    }
  }
}

// ── Lo que se mueve en el fondo: el cielo, la lechuza, la cafetera, el polvo ─

/** Las nubes: andan por un cielo que pasa por detrás de las dos ventanas (salen de una y entran en la otra). */
const NUBES: readonly { forma: Grilla; y: number; velocidad: number; desde: number }[] = [
  { forma: ['...wwww.....', '.wwwwwwwww..', 'wwwwwwwwwwww', '.ssssssssss.'], y: 2, velocidad: 3, desde: 0 },
  { forma: ['.www....', 'wwwwww..', 'wwwwwww.', 'ssssssss'], y: 12, velocidad: 5, desde: 95 },
  { forma: ['....www......', '..wwwwwww....', '.wwwwwwwwww..', 'wwwwwwwwwwwww', '.sssssssssss.'], y: 6, velocidad: 2, desde: 175 },
  { forma: ['.www..', 'wwwww.', 'ssssss'], y: 15, velocidad: 4, desde: 40 },
  { forma: ['..ww.....', '.wwwwww..', 'wwwwwwwww', '.sssssss.'], y: 9, velocidad: 3, desde: 230 },
  { forma: ['.ww...', 'wwwww.', 'ssssss'], y: 4, velocidad: 6, desde: 140 },
]
const ANCHO_DEL_CIELO = 300

const ESTRELLAS: readonly (readonly [number, number])[][] = [
  [[22, 3], [6, 10], [28, 9], [14, 15], [3, 4]],
  [[4, 3], [12, 9], [25, 4], [30, 14], [8, 16], [20, 12]],
]

function cielo(l: Lienzo, v: { x: number; y: number }, noche: boolean, t: number, cual: number): void {
  const vidrio = vidrioDe(v)
  const { x: gx, y: gy, w: gw, h: gh } = vidrio
  const colores = noche ? ['#141b3a', '#1b2449', '#232f5a'] : ['#7cc6f2', '#93d1f5', '#addcf8']
  colores.forEach((c, i) => l.rect(gx, gy + Math.floor((gh * i) / 3), gw, Math.ceil(gh / 3) + 1, c))
  if (noche) {
    // Las estrellas titilan, cada una a su tiempo.
    ESTRELLAS[cual].forEach(([ex, ey], i) => {
      const apagada = (t + i * 977 + cual * 331) % 3100 < 280
      l.punto(gx + ex, gy + ey, apagada ? '#6f6a52' : '#fff4b0')
    })
    if (!cual) {
      // La luna.
      l.sprite(['.lll.', 'll...', 'l....', 'll...', '.lll.'], { l: '#f6efc8' }, gx + 7, gy + 2)
    } else {
      // Cada tanto, una estrella fugaz.
      const c = t % 19000
      if (c < 600) {
        const p = c / 600
        const fx = gx + 30 - Math.floor(p * 26)
        const fy = gy + 2 + Math.floor(p * 11)
        l.sprite(['f..', '.F.', '..F'], { f: '#fffbe6', F: '#fff4b066' }, fx, fy, false, vidrio)
      }
    }
  } else {
    for (const n of NUBES) {
      const nx = Math.floor((n.desde + (n.velocidad * t) / 1000) % ANCHO_DEL_CIELO) - 30
      l.sprite(n.forma, { w: '#ffffff', s: '#d8effd' }, nx, gy + n.y, false, vidrio)
    }
  }
  // El marco del medio, por delante del cielo.
  l.rect(v.x + VENTANA_ANCHO / 2 - 1, gy, 2, gh, '#fdf8ee')
  l.rect(gx, v.y + 13, gw, 1, '#fdf8ee')
}

/** La lechuza de la placa mira para un lado, para el otro y parpadea. */
function ojosDeLaLechuza(l: Lienzo, t: number): void {
  // La lechuza está a 6 de la esquina de la placa; los ojos, en las columnas 3 a 5 y 10 a 12, filas 5 a 7.
  const ox = LECHUZA_EN.x + 6
  const oy = LECHUZA_EN.y + 6
  const c = t % 8000
  const mira = c >= 2600 && c < 3700 ? -1 : c >= 4600 && c < 5700 ? 1 : 0
  const parpadea = (c >= 1800 && c < 1950) || (c >= 6600 && c < 6750) || (c >= 6950 && c < 7100)
  for (const ex of [3, 10]) {
    if (parpadea) {
      l.rect(ox + ex, oy + 5, 3, 3, '#8b6a4e')
      l.rect(ox + ex, oy + 6, 3, 1, CONTORNO)
    } else {
      l.rect(ox + ex, oy + 5, 3, 3, '#ffd23f')
      l.punto(ox + ex + 1 + mira, oy + 6, CONTORNO)
    }
  }
}

/** La cafetera: la luz titila y cae una gota en la taza. */
function cafeteraAndando(l: Lienzo, t: number): void {
  const { x, y } = CAFETERA_EN
  l.punto(x + 18, y + 3, t % 1600 < 800 ? '#ff5a5a' : '#8a2a2a')
  const c = t % 1300
  if (c < 520) l.punto(x + 15, y + 9 + Math.floor(c / 130), '#9a6a3c')
}

/** El polvo que flota en la luz del sol (de día): sube despacio y se mece. */
function polvo(l: Lienzo, t: number): void {
  VENTANAS.forEach((v, cual) => {
    for (let i = 0; i < 4; i++) {
      const periodo = 7000 + i * 1300 + cual * 500
      const p = ((t + i * 2311 + cual * 977) % periodo) / periodo
      const y = PARED + 4 + Math.floor((1 - p) * 34)
      const x = v.x + 3 + Math.floor((y - PARED) / 2) + ((i * 9 + cual * 5) % 30) + Math.round(Math.sin(t / 900 + i * 2) * 1.5)
      l.punto(x, y, p > 0.1 && p < 0.9 ? '#fffbe6cc' : '#fffbe666')
    }
  })
}

const LECHUZA: Grilla = [
  '..o..........o..',
  '..oo........oo..',
  '..oboooooooobo..',
  '.obbbbbbbbbbbbo.',
  '.obwwwbbbbwwwbo.',
  'obwyyywbbwyyywbo',
  'obwykywbbwykywbo',
  'obwyyywbbwyyywbo',
  'obbwwwbaabwwwbbo',
  'obbbbbbaabbbbbbo',
  'obBcBcBccBcBcBbo',
  'obcBcBcBBcBcBcbo',
  '.obBcBcBBcBcBbo.',
  '..oobbbbbbbboo..',
  '....oooooooo....',
  '.....aa..aa.....',
]

function cartelDeLaLechuza(l: Lienzo, x: number, y: number): void {
  // Una placa redonda de madera, con la lechuza del Escuadrón (dibujo propio).
  const r = 13
  const cx = x + 14
  const cy = y + 14
  for (let j = -r - 1; j <= r + 1; j++) {
    for (let i = -r - 1; i <= r + 1; i++) {
      const d = Math.sqrt(i * i + j * j)
      if (d <= r - 2) l.punto(cx + i, cy + j, '#b77d47')
      else if (d <= r) l.punto(cx + i, cy + j, '#8a5a36')
      else if (d <= r + 1) l.punto(cx + i, cy + j, CONTORNO)
    }
  }
  l.sprite(LECHUZA, {
    o: CONTORNO, b: '#8b6a4e', B: '#6e5038', c: '#c9a57e', w: '#efe0c2', y: '#ffd23f', k: CONTORNO, a: '#f29b38',
  }, cx - 8, cy - 8)
}

function biblioteca(l: Lienzo, x: number, y: number): void {
  const w = 32
  const h = 52
  l.marco(x, y, w, h, CONTORNO, C.madera2)
  l.rect(x + 1, y + 1, w - 2, 2, '#a87048')
  const colores = ['#d9534f', '#4f8fd9', '#f2c14e', '#3f8f5a', '#8a5ad0', '#e8823a', '#2f9c95', '#f8f4ec', '#c4552f']
  for (let estante = 0; estante < 4; estante++) {
    const ey = y + 4 + estante * 12
    l.rect(x + 3, ey, w - 6, 10, '#5e3c24')
    let bx = x + 4
    let n = estante * 3
    while (bx < x + w - 5) {
      const ancho = 2 + ((n * 7) % 3 === 0 ? 1 : 0)
      const alto = 7 + ((n * 5) % 3)
      if ((n * 11) % 9 !== 4) {
        l.rect(bx, ey + 10 - alto, ancho, alto, colores[(n * 4 + estante) % colores.length])
        l.rect(bx, ey + 10 - alto + 2, ancho, 1, '#00000033')
      }
      bx += ancho + 1
      n++
    }
    l.rect(x + 2, ey + 10, w - 4, 2, '#a87048')
  }
}

/** La placa de arriba de la biblioteca: ahí se guarda todo lo que hizo el Escuadrón. */
function placaDelArchivo(l: Lienzo): void {
  const texto = 'ARCHIVO'
  const ancho = anchoDelTexto(texto)
  const x = BIBLIOTECA.x + Math.floor((BIBLIOTECA.w - ancho) / 2) - 2
  l.marco(x, BIBLIOTECA.y - 9, ancho + 4, 8, CONTORNO, C.placa)
  escribir(l, texto, x + 2, BIBLIOTECA.y - 7, C.placaTexto)
  // Los dos clavitos que la cuelgan.
  l.punto(x + 1, BIBLIOTECA.y - 10, '#9aa3ad')
  l.punto(x + ancho + 2, BIBLIOTECA.y - 10, '#9aa3ad')
}

/** El reloj de la pared, con la hora de Montevideo (las agujas se mueven de verdad). */
function reloj(l: Lienzo, minutos: number): void {
  const r = 6
  const cx = RELOJ_EN.x + r
  const cy = RELOJ_EN.y + r
  for (let j = -r - 1; j <= r + 1; j++) {
    for (let i = -r - 1; i <= r + 1; i++) {
      const d = Math.sqrt(i * i + j * j)
      if (d <= r - 1) l.punto(cx + i, cy + j, '#fdf8ee')
      else if (d <= r + 0.5) l.punto(cx + i, cy + j, CONTORNO)
    }
  }
  // Las marcas de las 12, las 3, las 6 y las 9.
  l.punto(cx, cy - r + 1, '#9aa3ad')
  l.punto(cx + r - 1, cy, '#9aa3ad')
  l.punto(cx, cy + r - 1, '#9aa3ad')
  l.punto(cx - r + 1, cy, '#9aa3ad')
  const aguja = (angulo: number, largo: number, color: string) => {
    for (let k = 1; k <= largo; k++) {
      l.punto(cx + Math.round(Math.sin(angulo) * k), cy - Math.round(Math.cos(angulo) * k), color)
    }
  }
  const horas = (minutos / 60) % 12
  aguja((minutos % 60) / 60 * Math.PI * 2, 4, '#3a2a30')
  aguja(horas / 12 * Math.PI * 2, 3, '#d9534f')
  l.punto(cx, cy, CONTORNO)
}

function pizarron(l: Lienzo, x: number, y: number): void {
  const { w, h } = PIZARRON
  l.marco(x, y, w, h, '#7d8590', '#fbfcfd')
  l.rect(x + 1, y + 1, w - 2, 1, '#c7ccd3')
  // Lo que anotaron: un gráfico de barras, una flecha y notitas.
  escribir(l, 'PLAN', x + 4, y + 4, '#3c6fd1')
  l.rect(x + 4, y + 11, 16, 1, '#9aa3ad')
  l.rect(x + 5, y + 21, 2, 4, '#e8823a')
  l.rect(x + 9, y + 18, 2, 7, '#3f8f5a')
  l.rect(x + 13, y + 15, 2, 10, '#d9534f')
  l.rect(x + 4, y + 25, 14, 1, '#7d8590')
  l.rect(x + 22, y + 17, 6, 1, '#d9534f')
  l.sprite(['o.', 'oo', 'o.'], { o: '#d9534f' }, x + 27, y + 16)
  l.rect(x + 31, y + 4, 7, 6, '#ffe27a')
  l.rect(x + 31, y + 12, 7, 6, '#ff9fb0')
  l.rect(x + 33, y + 6, 3, 1, '#b8962b')
  l.rect(x + 33, y + 14, 3, 1, '#c0607a')
  // La bandeja de los marcadores.
  l.rect(x + 6, y + h, w - 12, 2, '#9aa3ad')
  l.rect(x + 10, y + h - 1, 4, 1, '#3c6fd1')
  l.rect(x + 16, y + h - 1, 4, 1, '#d9534f')
}

function cafetera(l: Lienzo, x: number, y: number): void {
  // El mueble, con la tapa clara arriba.
  l.marco(MOSTRADOR.x, MOSTRADOR.y, MOSTRADOR.w, MOSTRADOR.h, CONTORNO, '#b9b2a6')
  l.rect(x + 1, y + 16, 38, 3, '#e6e0d6')
  l.rect(x + 1, y + 19, 38, 1, '#8f897e')
  l.rect(x + 19, y + 21, 1, 21, '#8f897e')
  l.rect(x + 15, y + 28, 2, 3, '#6b665e')
  l.rect(x + 22, y + 28, 2, 3, '#6b665e')
  // La cafetera, con su luz prendida.
  l.marco(CAFETERA.x, CAFETERA.y, CAFETERA.w, CAFETERA.h, CONTORNO, '#3d3d48')
  l.rect(x + 9, y + 1, 12, 2, '#575766')
  l.rect(x + 11, y + 5, 8, 4, '#232330')
  l.punto(x + 18, y + 3, '#e84a4a')
  l.rect(x + 12, y + 12, 6, 4, '#f8f4ec')
  l.rect(x + 13, y + 13, 4, 2, '#6b4428')
  // La taza, a la izquierda, apoyada en la tapa como la cafetera (a la derecha está el funko de Margarita).
  l.sprite(TAZA_DIBUJO, { o: CONTORNO, w: '#f8f4ec' }, TAZA.x, TAZA.y)
}

/**
 * El funko de Margarita, la asistente de e-commerce de Tienda Inglesa (Ivan,
 * 15/12/2026: «adentro de la oficina tenemos que poner un funkopop de
 * Margarita… quizás en el escritorio más grande»): una figurita de
 * escritorio, parada en el mostrador a la derecha de la cafetera y más baja
 * que ella. Como un funko, la cabeza es lo más grande (11 filas de 16), del
 * tamaño de la de una persona: la bola roja de Tienda con los anteojos
 * redondos dorados, los ojos negros grandes con pestañas y la sonrisa con la
 * lengua; alrededor, los SIETE pétalos azules, redondos como globos, cada uno
 * con su brillo y separados por el contorno. Es la margarita de Tienda
 * Inglesa (frontend/app/icon.svg, que cuida backend/tests/test_logo_margarita.py):
 * siete pétalos alrededor del punto y abajo, en vez de un octavo pétalo, el
 * palito de la «i»; acá, de ahí sale el cuerpo rojo y finito. Con una mano
 * sostiene el celular a la altura del pecho (marco oscuro y la pantalla
 * prendida, lejos de la tapa) y con la otra lo señala. Va en el fondo: no se
 * toca y nadie se para ni camina por ahí.
 */
export const FUNKO_DE_MARGARITA: Grilla = [
  '.....ooo......',
  '..ooobBBooo...',
  '.obBoBBdobBo..',
  'oBBdlrrrrBBdo.',
  '.ookggrggkoo..',
  'obBrwkgwkrbBo.',
  'oBdrkkgkkrBdo.',
  '.oorggrggroo..',
  'obBBmrrrmbBBo.',
  '.oBdrmtmrBdooo',
  '..oooRRRoooopo',
  '...orrrrrrlowo',
  '...orRRRlooooo',
  '....orrro.....',
  '....ororo.....',
  '...oRRoRRo....',
]
/**
 * Los colores de Margarita: el rojo y el azul de Tienda Inglesa, con sus
 * luces y sombras. B, b y d: el azul de los pétalos, su brillo y su sombra;
 * p y w: la pantalla del celular.
 */
export const COLORES_DE_MARGARITA: Paleta = {
  o: CONTORNO,
  r: '#ee3049', R: '#b81d38', l: '#ff6f84',
  B: '#1a55a6', b: '#d6e6ff', d: '#123d7c',
  g: '#f0c03a', k: '#140c18', w: '#ffffff', m: '#6e1428', t: '#ff9bb0', p: '#a8d8ff',
}
/** La esquina de arriba a la izquierda del funko: a dos de la cafetera, con los zapatos (la última fila) en la tapa del mostrador. */
export const MARGARITA_EN = { x: CAFETERA.x + CAFETERA.w + 2, y: MOSTRADOR.y - (FUNKO_DE_MARGARITA.length - 1) }

function funkoDeMargarita(l: Lienzo): void {
  l.sprite(FUNKO_DE_MARGARITA, COLORES_DE_MARGARITA, MARGARITA_EN.x, MARGARITA_EN.y)
}

function alfombra(l: Lienzo, x: number, y: number, w: number, h: number): void {
  l.marco(x, y, w, h, '#3b625e', C.alfombraBorde)
  l.rect(x + 3, y + 3, w - 6, h - 6, C.alfombra)
  for (let i = x + 8; i < x + w - 8; i += 8) {
    l.rect(i, y + 6, 4, 1, C.alfombraDibujo)
    l.rect(i + 1, y + 5, 2, 3, C.alfombraDibujo)
    l.rect(i, y + h - 7, 4, 1, C.alfombraDibujo)
    l.rect(i + 1, y + h - 8, 2, 3, C.alfombraDibujo)
  }
}

function planta(l: Lienzo, x: number, y: number, alta: boolean): void {
  const hojas: Grilla = alta
    ? [
      '.....oo.........',
      '....oLlo..oo....',
      '...oLllo.oLlo...',
      '..oLlloooLllo...',
      '..olllolllLllo..',
      '.oolloLlllollo..',
      'oLlloLllllolloo.',
      'olllollloLlllLlo',
      'oollllooLllllllo',
      '.oLllllollllloo.',
      '.olllLlllllLllo.',
      '..oolllllllloo..',
      '....ooolllooo...',
      '......oDDo......',
      '......oDDo......',
      '......oDDo......',
      '......oDDo......',
      '......oDDo......',
    ]
    : [
      '...oo..oo...',
      '..oLlooLlo..',
      '.oLlllLlllo.',
      'oLlllolllllo',
      'olllLlllLllo',
      '.ooolllllooo',
      '....oDDo....',
    ]
  const paleta = { o: CONTORNO, l: C.hoja, L: C.hojaLuz, D: C.hojaOscura }
  l.sprite(hojas, paleta, x, y)
  const maceta: Grilla = alta
    ? ['oooooooooooooooo', 'oMMMMMMMMMMMMMMo', '.ommmmmmmmmmmmo.', '.ommmmmmmmmmmmo.', '.ommmmmmmmmmmmo.', '..ommmmmmmmmmo..', '..oooooooooooo..']
    : ['oooooooooooo', 'oMMMMMMMMMMo', '.ommmmmmmmo.', '.ommmmmmmmo.', '..oooooooo..']
  l.sprite(maceta, { o: CONTORNO, M: C.maceta, m: C.macetaSombra }, x, y + hojas.length)
}

// ── Los muebles que van delante o detrás de la gente ─────────────────────────

/** La carpeta que deja en el escritorio quien terminó algo hoy. */
const CARPETA: Grilla = [
  'oooo....',
  'oYYYoooo',
  'oYwwwwYo',
  'oYwkkwYo',
  'oYYYYYYo',
  'oooooooo',
]

function escritorio(
  l: Lienzo, x: number, y: number, nombre: string, ocupado: boolean, objeto: ObjetoDelEscritorio | null, entrega = false,
): void {
  const top = y - ESCRITORIO_ALTO + 1
  // La tapa y el frente.
  l.marco(x, top, ESCRITORIO_ANCHO, ESCRITORIO_ALTO, CONTORNO, C.madera)
  l.rect(x + 1, top + 1, ESCRITORIO_ANCHO - 2, 1, C.maderaLuz)
  l.rect(x + 1, top + 5, ESCRITORIO_ANCHO - 2, 1, C.maderaOscura)
  l.rect(x + 1, top + 6, ESCRITORIO_ANCHO - 2, ESCRITORIO_ALTO - 7, C.maderaFrente)
  l.rect(x + 1, y - 1, ESCRITORIO_ANCHO - 2, 1, C.maderaOscura)
  // La placa con el nombre.
  const texto = nombre
  const ancho = anchoDelTexto(texto)
  l.rect(x + Math.floor((ESCRITORIO_ANCHO - ancho) / 2) - 1, top + 7, ancho + 2, 7, C.placa)
  escribir(l, texto, x + Math.floor((ESCRITORIO_ANCHO - ancho) / 2), top + 8, C.placaTexto)
  // La compu (se ve de atrás): abierta si está, cerrada si no.
  const cx = x + 15
  if (ocupado) {
    l.marco(cx, top - 4, 10, 7, C.compuBorde, C.compu)
    l.rect(cx + 1, top - 3, 8, 1, C.compuLuz)
    l.rect(cx + 4, top - 1, 2, 2, C.blanco)
  } else {
    l.marco(cx, top + 1, 10, 3, C.compuBorde, C.compu)
  }
  if (objeto) objetoDelEscritorio(l, objeto, x + 3, top)
  if (entrega) l.sprite(CARPETA, { o: CONTORNO, Y: '#f2c14e', w: '#f8f4ec', k: '#9aa3ad' }, x + 28, top - 2)
}

/** Lo de cada uno arriba de su escritorio (a la izquierda). */
function objetoDelEscritorio(l: Lienzo, objeto: ObjetoDelEscritorio, x: number, top: number): void {
  const o = CONTORNO
  switch (objeto) {
    case 'cuaderno':
      l.sprite(['oooooo', 'orrwwo', 'orrwwo', 'oooooo'], { o, r: '#d9534f', w: '#f8f4ec' }, x, top + 1)
      break
    case 'notitas':
      l.rect(x, top + 1, 3, 3, '#ffe27a')
      l.rect(x + 4, top + 2, 3, 3, '#ff9fb0')
      l.rect(x + 2, top - 1, 3, 3, '#9fe0ff')
      break
    case 'lapices':
      l.sprite(['r.y.b', 'oycbo', 'oMMMo', 'oMMMo', 'ooooo'], {
        r: '#d9534f', y: '#f2c14e', b: '#3c6fd1', c: '#3f8f5a', o, M: '#ef7b6b',
      }, x, top - 3)
      break
    case 'planos':
      l.sprite(['ooooooo', 'obbbbbo', 'ooooooo'], { o, b: '#5b8fd9' }, x, top + 1)
      l.rect(x + 2, top + 2, 1, 1, '#ffffff')
      break
    case 'lata':
      l.sprite(['oo', 'gg', 'gg', 'ss', 'oo'].map(f => `o${f}o`), { o, g: '#4f9a5a', s: '#c3c9d3' }, x, top - 3)
      break
    case 'patito':
      l.sprite(['.oo..', 'oyyoa', 'oyyyo', 'ooooo'], { o, y: '#ffd23f', a: '#f29b38' }, x, top - 1)
      break
    case 'sobres':
      l.sprite(['oooooo', 'owwwwo', 'owoowo', 'oooooo'], { o, w: '#f8f4ec' }, x, top + 1)
      break
    case 'grafico':
      l.sprite(['oooooo', 'ow..wo', 'owbrwo', 'owbrgo', 'oooooo'], { o, w: '#f8f4ec', b: '#3c6fd1', r: '#d9534f', g: '#3f8f5a' }, x, top - 2)
      break
  }
}

function sillaDetras(l: Lienzo, x: number, cabeza: number, hasta: number): void {
  // El respaldo de la silla de escritorio (solo con alguien sentado): asoma
  // por los costados, redondeado arriba.
  const arriba = cabeza + 9
  const w = ANCHO_PERSONAJE + 2
  l.rect(x, arriba, w - 2, 1, CONTORNO)
  l.rect(x - 1, arriba + 1, w, hasta - arriba - 1, CONTORNO)
  l.rect(x, arriba + 1, w - 2, hasta - arriba - 1, C.silla)
  l.rect(x + 1, arriba + 1, w - 4, 1, C.sillaLuz)
}

function mesaDeJuego(l: Lienzo, almuerzo: boolean): void {
  const { x, y, w } = MESA_DE_JUEGO
  const top = y - 13
  l.marco(x, top, w, 14, CONTORNO, C.madera2)
  l.rect(x + 1, top + 1, w - 2, 5, C.pano)
  l.rect(x + 1, top + 1, w - 2, 1, C.panoLuz)
  l.rect(x + 1, top + 6, w - 2, 1, C.maderaOscura)
  l.rect(x + 3, top + 13, 2, 3, CONTORNO)
  l.rect(x + w - 5, top + 13, 2, 3, CONTORNO)
  if (almuerzo) {
    // Al mediodía, sin cartas: los dos platos y la panera en el medio.
    const plato = ['.oooooo.', 'owyyrvwo', '.oooooo.']
    const colores = { o: CONTORNO, w: C.blanco, ...COLORES_DEL_ALMUERZO }
    l.sprite(plato, colores, x + 3, top + 2)
    l.sprite(plato, colores, x + w - 11, top + 2)
    l.sprite(['.oooo.', 'oMyyMo', '.oooo.'], { o: CONTORNO, M: '#a8703f', y: '#e8c27a' }, x + 14, top + 1)
    return
  }
  // El mazo y una carta dada vuelta.
  l.marco(x + 14, top + 2, 5, 4, CONTORNO, C.blanco)
  l.marco(x + 15, top + 1, 5, 4, CONTORNO, '#d9534f')
}

function sillon(l: Lienzo): void {
  const { x, y, w } = SILLON
  // El respaldo.
  l.marco(x + 4, y, w - 8, 16, CONTORNO, C.sillon)
  l.rect(x + 5, y + 1, w - 10, 2, C.sillonLuz)
  l.rect(x + w / 2, y + 3, 1, 12, C.sillonSombra)
  // El asiento y el frente.
  l.marco(x, y + 14, w, 16, CONTORNO, C.sillon)
  l.rect(x + 1, y + 15, w - 2, 2, C.sillonLuz)
  l.rect(x + 1, y + 21, w - 2, 1, C.sillonSombra)
  l.rect(x + 1, y + 22, w - 2, 7, C.sillonSombra)
  // Los apoyabrazos.
  for (const ax of [x, x + w - 7]) {
    l.marco(ax, y + 8, 7, 22, CONTORNO, C.sillon)
    l.rect(ax + 1, y + 9, 5, 2, C.sillonLuz)
    l.rect(ax + 1, y + 22, 5, 7, C.sillonSombra)
  }
  // Las patas.
  l.rect(x + 3, y + 30, 2, 2, CONTORNO)
  l.rect(x + w - 5, y + 30, 2, 2, CONTORNO)
}

function mesita(l: Lienzo): void {
  const { x, y, w } = MESITA
  l.marco(x, y, w, 6, CONTORNO, C.madera)
  l.rect(x + 1, y + 1, w - 2, 1, C.maderaLuz)
  l.rect(x + 2, y + 6, 2, 3, CONTORNO)
  l.rect(x + w - 4, y + 6, 2, 3, CONTORNO)
  // Una plantita y una revista.
  l.sprite(['.oo.', 'oLlo', 'olLo', '.oo.', 'oMMo', 'oMMo', 'oooo'], { o: CONTORNO, l: C.hoja, L: C.hojaLuz, M: C.maceta }, x + 4, y - 6)
  l.marco(x + 14, y + 1, 9, 4, CONTORNO, '#9fe0ff')
}

function puf(l: Lienzo, x: number, y: number, color: string, parte: 'atras' | 'adelante'): void {
  const w = 28
  const h = 24
  const cx = x + w / 2
  const cy = y + h / 2
  const oscuro = '#00000033'
  for (let j = 0; j < h; j++) {
    for (let i = 0; i < w; i++) {
      const dx = (i + 0.5 - w / 2) / (w / 2)
      const dy = (j + 0.5 - h / 2) / (h / 2)
      const d = dx * dx + dy * dy
      if (d > 1) continue
      // Adelante: solo el borde de abajo, que tapa las piernas de quien está sentado.
      if (parte === 'adelante' && j < h - 7) continue
      const borde = d > 0.8
      l.punto(x + i, y + j, borde ? CONTORNO : color)
      if (!borde && dy > 0.35) l.punto(x + i, y + j, oscuro)
      if (!borde && dy < -0.5 && dx < -0.1) l.punto(x + i, y + j, '#ffffff33')
    }
  }
  if (parte === 'atras') l.punto(cx, cy - 6, '#ffffff55')
}

function almohadon(l: Lienzo): void {
  const { x, y } = ALMOHADON
  l.sprite([
    '.oooooooooooooooooooo.',
    'oyyyyyyyyyyyyyyyyyyyyo',
    'oyYyyyyyyyyyyyyyyyyYyo',
    'oYYYYYYYYYYYYYYYYYYYYo',
    '.oooooooooooooooooooo.',
  ], { o: CONTORNO, y: '#f2c14e', Y: '#c99a2e' }, x, y + 4)
}

// ── La gente ─────────────────────────────────────────────────────────────────

/** La fase de cada uno, para que no parpadeen ni tecleen todos a la vez. */
function fase(clave: string): number {
  let h = 0
  for (const c of clave) h = (h * 31 + c.charCodeAt(0)) % 997
  return h
}

function pintarCapa(l: Lienzo, c: Capa, paleta: Paleta, x: number, y: number, espejo = false): void {
  l.sprite(c.grilla, paleta, x + c.dx, y + c.dy, espejo)
}

/** Solo las columnas de `desde` a `hasta` de una grilla (lo demás, vacío). */
function columnas(g: Grilla, desde: number, hasta: number): Grilla {
  return g.map(f => [...f].map((c, i) => (i >= desde && i <= hasta ? c : '.')).join(''))
}

/** De costado, el pelo de atrás tapa la nuca: las primeras columnas del pelo de espaldas. */
const NUCAS = new Map<Peinado, Capa>()
function nuca(peinado: Peinado): Capa {
  let c = NUCAS.get(peinado)
  if (!c) {
    const atras = PELO_DE_ESPALDA[peinado]
    c = { ...atras, grilla: columnas(atras.grilla, 0, 4) }
    NUCAS.set(peinado, c)
  }
  return c
}
/** De costado se ve un solo vidrio de los anteojos (y la patilla). */
const ANTEOJO_DE_COSTADO: Capa = { ...ANTEOJOS, grilla: columnas(ANTEOJOS.grilla, 6, 11) }

/** La cabeza de tres cuartos, mirando a la derecha (o a la izquierda, en espejo). */
function cabezaDeCostado(l: Lienzo, p: Personaje, x: number, y: number, aLaIzquierda: boolean): void {
  const paleta = paletaDe(p)
  l.sprite(CARA_DE_COSTADO, paleta, x, y, aLaIzquierda)
  if (p.barba) pintarCapa(l, BARBA, paleta, x, y, aLaIzquierda)
  pintarCapa(l, PELO_DE_FRENTE[p.peinado], paleta, x, y, aLaIzquierda)
  pintarCapa(l, nuca(p.peinado), paleta, x, y, aLaIzquierda)
  if (p.anteojos) pintarCapa(l, ANTEOJO_DE_COSTADO, { ...paleta, g: p.anteojos }, x, y, aLaIzquierda)
  if (p.auriculares) pintarCapa(l, AURICULARES, paleta, x, y, aLaIzquierda)
}

/** La cabeza de frente, con lo que tenga puesto. */
function cabezaDeFrente(l: Lienzo, p: Personaje, x: number, y: number, ojosCerrados: boolean): void {
  const paleta = paletaDe(p)
  l.sprite(CARA, paleta, x, y)
  if (ojosCerrados) l.sprite(OJOS_CERRADOS, paleta, x, y)
  if (p.barba) pintarCapa(l, BARBA, paleta, x, y)
  pintarCapa(l, PELO_DE_FRENTE[p.peinado], paleta, x, y)
  if (p.anteojos && !ojosCerrados) pintarCapa(l, ANTEOJOS, { ...paleta, g: p.anteojos }, x, y)
  if (p.auriculares) pintarCapa(l, AURICULARES, paleta, x, y)
}

function cabezaDeEspalda(l: Lienzo, p: Personaje, x: number, y: number): void {
  const paleta = paletaDe(p)
  pintarCapa(l, PELO_DE_ESPALDA[p.peinado], paleta, x, y)
  if (p.auriculares) pintarCapa(l, AURICULARES, paleta, x, y)
}

/** El alto de lo que se ve de cada uno (para la caja que se toca). */
function altoVisible(lugar: Lugar): number {
  if (lugar.pose === 'escritorio') return ALTO_CABEZA + 6
  if (lugar.pose === 'mesa') return ALTO_CABEZA + 4
  if (lugar.pose === 'sentado') return ALTO_CABEZA + 6 + 3
  return ALTO_CABEZA + 6 + 5
}

/** El que teclea, cada tanto se estira: los brazos arriba y los ojos cerrados. */
function seEstira(lugar: Lugar, t: number): boolean {
  return lugar.pose === 'escritorio' && lugar.actividad === 'tecleando' && (t + fase(lugar.clave) * 101) % 26000 < 1600
}

/** Caminando: el paso de las piernas y la cabeza para donde va. */
function caminante(l: Lienzo, lugar: Lugar, p: Personaje, paleta: Paleta): void {
  const { x, y } = lugar
  const torsoY = y + ALTO_CABEZA
  const piernas = lugar.paso === 1 ? PIERNAS_PASO[0] : lugar.paso === 3 ? PIERNAS_PASO[1] : PIERNAS
  if (lugar.mira === 'arriba') {
    l.sprite(TORSO_DE_ESPALDA, paleta, x, torsoY)
    l.sprite(piernas, paleta, x, torsoY + 6)
    cabezaDeEspalda(l, p, x, y)
    return
  }
  l.sprite(TORSO, paleta, x, torsoY)
  l.sprite(piernas, paleta, x, torsoY + 6)
  if (lugar.mira === 'izq' || lugar.mira === 'der') cabezaDeCostado(l, p, x, y, lugar.mira === 'izq')
  else cabezaDeFrente(l, p, x, y, false)
  if (lugar.lleva === 'taza') l.sprite(EN_LAS_MANOS.taza, paletaDeLoQueTiene(p), x, torsoY + 1, lugar.mira === 'izq')
}

function persona(l: Lienzo, lugar: Lugar, t: number): void {
  const p = PERSONAJE_DE[lugar.clave] ?? PERSONAJES[0]
  const paleta = paletaDe(p)
  if (lugar.pose === 'caminando') {
    caminante(l, lugar, p, paleta)
    return
  }
  const { x } = lugar
  const f = fase(lugar.clave)
  const durmiendo = lugar.actividad === 'durmiendo'
  // Dormido respira: la cabeza baja un pixel cada tanto.
  const respira = durmiendo && Math.floor((t + f * 13) / 1400) % 2 === 1 ? 1 : 0
  const y = lugar.y + respira
  const torsoY = lugar.y + ALTO_CABEZA

  if (lugar.pose === 'espalda') {
    l.sprite(lugar.brazoArriba ? TORSO_DE_ESPALDA_BRAZO_ARRIBA : TORSO_DE_ESPALDA, paleta, x, torsoY)
    l.sprite(PIERNAS, paleta, x, torsoY + 6)
    cabezaDeEspalda(l, p, x, y)
    if (lugar.brazoArriba) {
      // Escribe o saca un libro: la mano sube y baja un poquito.
      const mueve = Math.floor((t + f * 7) / 500) % 2
      l.sprite(BRAZO_ARRIBA, paleta, x + 9, y - 1 + mueve)
      l.sprite(['oco', 'oCo'], paleta, x + 9, y + 9)
    }
    return
  }

  l.sprite(TORSO, paleta, x, torsoY)
  if (lugar.pose === 'parado') l.sprite(PIERNAS, paleta, x, torsoY + 6)
  if (lugar.pose === 'sentado') l.sprite(PIERNAS_SENTADO, paleta, x, torsoY + 6)
  const parpadea = (t + f * 977) % 4200 < 140
  const estira = seEstira(lugar, t)
  cabezaDeFrente(l, p, x, y, durmiendo || parpadea || estira)
  if (estira) {
    l.sprite(BRAZO_ARRIBA, paleta, x - 2, y - 3)
    l.sprite(BRAZO_ARRIBA, paleta, x + 11, y - 3)
  }

  const enLasManos = paletaDeLoQueTiene(p)
  if (lugar.actividad === 'leyendo') {
    l.sprite(EN_LAS_MANOS.libro, enLasManos, x, torsoY + 2)
    // Cada tanto pasa la página.
    if ((t + f * 31) % 5200 < 320) l.sprite(['.oo', 'oww'], { o: CONTORNO, w: '#f8f4ec' }, x + 6, torsoY + 1)
  }
  if (lugar.actividad === 'celular') {
    // La pantalla cambia cuando toca algo.
    const toca = (t + f * 17) % 1700 < 500
    l.sprite(EN_LAS_MANOS.celular, toca ? { ...enLasManos, a: '#c9efff' } : enLasManos, x, torsoY + 2)
  }
  if (lugar.actividad === 'cafe') l.sprite(EN_LAS_MANOS.taza, enLasManos, x, torsoY + 1)
  if (lugar.actividad === 'comiendo' && lugar.pose !== 'mesa') {
    l.sprite(EN_LAS_MANOS.plato, enLasManos, x, torsoY + 1)
    // Cada tanto se lleva un bocado: el tenedor sube a la boca.
    if (pinchaUnBocado(lugar, t)) l.sprite(['n', 'n', 'n', 's'], { ...paleta, n: COLORES_DEL_ALMUERZO.n }, x + 8, y + 8)
  }
  if (lugar.actividad === 'mate') l.sprite(EN_LAS_MANOS.mate, enLasManos, x, torsoY)
}

/** El que almuerza, cada tanto se lleva un bocado. */
function pinchaUnBocado(lugar: Lugar, t: number): boolean {
  return (t + fase(lugar.clave) * 41) % 3600 < 420
}

/** Las cartas en la mano, sobre el borde de la mesa (van después de la mesa). */
function cartasEnLaMano(l: Lienzo, lugar: Lugar, t: number): void {
  const p = PERSONAJE_DE[lugar.clave] ?? PERSONAJES[0]
  // Cada tanto juega una carta: las manos suben un pixel.
  const juega = Math.floor((t + fase(lugar.clave) * 23) / 1600) % 3 === 0 ? 1 : 0
  l.sprite(EN_LAS_MANOS.cartas, paletaDeLoQueTiene(p), lugar.x, MESA_DE_JUEGO.y - 15 - juega)
}

/** En la mesa, al mediodía: las manos con los cubiertos, y cada tanto un bocado. */
function cubiertos(l: Lienzo, lugar: Lugar, t: number): void {
  const p = PERSONAJE_DE[lugar.clave] ?? PERSONAJES[0]
  const paleta = { ...paletaDe(p), n: COLORES_DEL_ALMUERZO.n }
  const borde = MESA_DE_JUEGO.y - 15
  if (pinchaUnBocado(lugar, t)) {
    l.sprite(['n', 'n', 's'], paleta, lugar.x + 8, lugar.y + 8)
    l.sprite(MANO, paleta, lugar.x - 1, borde + 1)
  } else {
    l.sprite(['n.', 'oso'], paleta, lugar.x - 1, borde)
    l.sprite(['.n', 'oso'], paleta, lugar.x + 9, borde)
  }
}

/** Las manos sobre el escritorio, tecleando (van después del escritorio). */
function manosTecleando(l: Lienzo, lugar: Lugar, t: number): void {
  if (seEstira(lugar, t)) return
  const paleta = paletaDe(PERSONAJE_DE[lugar.clave] ?? PERSONAJES[0])
  const tapa = lugar.y + 17
  const paso = Math.floor((t + fase(lugar.clave) * 11) / 180) % 2
  l.sprite(MANO, paleta, lugar.x - 1, tapa + 1 - paso)
  l.sprite(MANO, paleta, lugar.x + 10, tapa + paso)
}

// ── Lo que flota: globitos, zetas, vapor, el nombre ──────────────────────────

const GLOBO: Grilla = [
  '.ooooooooo.',
  'owwwwwwwwwo',
  'owwwwwwwwwo',
  'owwwwwwwwwo',
  'owwwwwwwwwo',
  'owwwwwwwwwo',
  '.oooooowoo.',
  '.......oo..',
]

function globo(l: Lienzo, x: number, y: number): void {
  l.sprite(GLOBO, { o: CONTORNO, w: C.burbuja }, x, y)
}

function globoTecleando(l: Lienzo, x: number, y: number, t: number): void {
  globo(l, x, y)
  const puntos = 1 + (Math.floor(t / 350) % 3)
  for (let i = 0; i < puntos; i++) l.rect(x + 3 + i * 2, y + 3, 1, 2, CONTORNO)
}

function globoBuscando(l: Lienzo, x: number, y: number, t: number): void {
  globo(l, x, y)
  // La lupa, que se mueve un poquito.
  const dx = Math.floor(t / 600) % 2
  l.sprite(['.oo..', 'oLLo.', 'oLLo.', '.ooo.', '....o'], { o: '#3c6fd1', L: '#cfe9ff' }, x + 2 + dx, y + 1)
}

function zetas(l: Lienzo, x: number, y: number, t: number, f: number): void {
  for (let i = 0; i < 2; i++) {
    const ciclo = ((t + f * 17 + i * 1200) % 2400) / 2400
    const zy = y - Math.floor(ciclo * 10)
    const zx = x + i * 4 + Math.floor(ciclo * 3)
    const z = i === 0 ? ['###', '..#', '.#.', '#..', '###'] : ['##.', '.#.', '.##']
    l.sprite(z, { '#': ciclo > 0.8 ? '#3c6fd199' : '#3c6fd1' }, zx, zy)
  }
}

function vapor(l: Lienzo, x: number, y: number, t: number): void {
  for (let i = 0; i < 3; i++) {
    const ciclo = ((t + i * 400) % 1200) / 1200
    const vy = y - Math.floor(ciclo * 6)
    const vx = x + (Math.floor((t / 300 + i) % 2))
    l.punto(vx, vy, ciclo > 0.66 ? '#ffffff66' : '#ffffffbb')
  }
}

/** El cartel rojo de algo que salió mal, arriba del escritorio: salta un poquito. */
function cartelDeAlerta(l: Lienzo, x: number, y: number, t: number): void {
  const salto = Math.floor(t / 450) % 2
  l.sprite([
    '.ooooo.',
    'orrwrro',
    'orrwrro',
    'orrwrro',
    'orrrrro',
    'orrwrro',
    '.ooooo.',
    '...o...',
    '...o...',
  ], { o: CONTORNO, r: '#e0413a', w: '#ffffff' }, x, y + salto)
}

/** Un brillito que llama la atención sobre la carpeta, cada tanto. */
function brillo(l: Lienzo, x: number, y: number, t: number): void {
  const c = t % 2600
  if (c > 500) return
  const grande = c > 120 && c < 380
  l.sprite(grande ? ['..b..', '..b..', 'bbBbb', '..b..', '..b..'] : ['.b.', 'bBb', '.b.'], { b: '#fff4b0', B: '#ffffff' },
    x - (grande ? 2 : 1), y - (grande ? 2 : 1))
}

function etiqueta(l: Lienzo, texto: string, centro: number, y: number, elegido: boolean): void {
  const ancho = anchoDelTexto(texto)
  const x = Math.max(1, Math.min(ANCHO - ancho - 5, Math.round(centro - ancho / 2) - 2))
  l.marco(x, y, ancho + 4, 9, elegido ? C.elegido : CONTORNO, C.etiqueta)
  escribir(l, texto, x + 2, y + 2, C.etiquetaTexto)
}

function flecha(l: Lienzo, centro: number, y: number, t: number): void {
  const salto = Math.floor(t / 300) % 2
  l.sprite(['ooooooo', '.oyyyo.', '..oyo..', '...o...'], { o: CONTORNO, y: C.elegido }, centro - 3, y + salto)
}

// ── El dibujo de un momento ──────────────────────────────────────────────────

export type Opciones = {
  /** Milisegundos (para las animaciones). Con el mismo t, el mismo dibujo. */
  t: number
  noche: boolean
  /** La hora del almuerzo (de 13 a 14): almuerzan en su rincón. */
  almuerzo?: boolean
  /** Los minutos del día en Montevideo, para el reloj de la pared (sin esto, no hay reloj). */
  minutos?: number | null
  /** El mouse (o el foco) sobre la biblioteca: se marca y dice «ARCHIVO». */
  archivoResaltado?: boolean
  /** El mouse (o el foco) sobre el pizarrón: se marca. */
  pizarraResaltada?: boolean
  /** El cuadro de un precursor con el mouse encima (su clave: «dona_tina»…): se marca. */
  cuadroResaltado?: string | null
  /** Con quién se está hablando: lleva la flechita y el nombre. */
  elegido?: string | null
  /** Sobre quién está el mouse (o el foco de la lista): lleva el nombre. */
  resaltado?: string | null
  /**
   * Dónde está cada uno, si ya se sabe (lo que decidió cada uno en el mundo
   * del servidor: mundo.ts). Sin esto, cada uno donde lo pone `ubicar`, con
   * los paseos de siempre.
   */
  lugares?: Readonly<Record<string, Lugar>> | null
}

type Pieza = { base: number; pintar: () => void }

let sala: Lienzo | null = null

/**
 * Pinta la oficina entera: la galería de arriba (TECHO) y, debajo, la sala con
 * cada integrante en su lugar. Devuelve dónde quedó cada cosa que se toca, en
 * coordenadas de toda la oficina. Pura: con los mismos datos y el mismo `t`,
 * el mismo dibujo.
 */
export function pintarOficina(l: Lienzo, integrantes: readonly EnLaOficina[], op: Opciones): Caja[] {
  if (!sala) sala = new Lienzo(ANCHO, ALTO_SALA)
  const cajas = pintarSala(sala, integrantes, op)
  galeria(l, op)
  l.datos.set(sala.datos, TECHO * ANCHO * 4)
  return [
    ...CUADROS.map(c => ({ clave: PRECURSOR + c.clave, x: c.x - 1, y: c.y - 4, w: CUADRO_ANCHO + 2, h: CUADRO_ALTO + 5 })),
    ...cajas.map(c => ({ ...c, y: c.y + TECHO })),
  ]
}

/**
 * La sala de siempre (sin la galería), en sus coordenadas, con cada integrante
 * en su lugar; devuelve dónde quedó cada uno (en el orden en que se pintaron:
 * el último, adelante).
 */
function pintarSala(l: Lienzo, integrantes: readonly EnLaOficina[], op: Opciones): Caja[] {
  const lugares = op.lugares ?? enMovimiento(ubicar(integrantes, op.almuerzo ?? false), op.t)
  const nombres: Record<string, string> = Object.fromEntries(integrantes.map(i => [i.clave, i.nombre ?? i.clave]))
  const de: Record<string, EnLaOficina> = Object.fromEntries(integrantes.map(i => [i.clave, i]))
  fondo(l, op.noche, op.t, op.minutos ?? null)

  const piezas: Pieza[] = []
  // La biblioteca, primero: cualquiera que esté parado adelante la tapa.
  const cajas: Caja[] = [
    { clave: ARCHIVO, x: BIBLIOTECA.x - 1, y: BIBLIOTECA.y - 10, w: BIBLIOTECA.w + 2, h: BIBLIOTECA.h + 11 },
    // El pizarrón, con la bandeja de los marcadores.
    { clave: PIZARRA, x: PIZARRON.x - 1, y: PIZARRON.y - 1, w: PIZARRON.w + 2, h: PIZARRON.h + 4 },
  ]

  // Los escritorios de todos, ocupados o no, con sus sillas.
  PERSONAJES.forEach((p, i) => {
    const e = escritorioDe(i)
    const lugar = lugares[p.clave]
    const ocupado = lugar?.pose === 'escritorio'
    const cabeza = e.y - 32
    if (ocupado) piezas.push({ base: e.y - 20, pintar: () => sillaDetras(l, e.x + 14, cabeza, e.y - ESCRITORIO_ALTO + 1) })
    const entrega = !!de[p.clave]?.entrega
    piezas.push({ base: e.y, pintar: () => escritorio(l, e.x, e.y, nombres[p.clave] ?? p.clave, ocupado, p.objeto, entrega) })
    // La carpeta y el cartel también se tocan: abren la conversación con quien los dejó.
    if (entrega || de[p.clave]?.alerta) {
      cajas.push({ clave: p.clave, x: e.x + 26, y: e.y - ESCRITORIO_ALTO - 16, w: 12, h: 18 })
    }
  })
  piezas.push({ base: MESA_DE_JUEGO.y, pintar: () => mesaDeJuego(l, op.almuerzo ?? false) })
  piezas.push({ base: SILLON.y + 20, pintar: () => sillon(l) })
  piezas.push({ base: MESITA.y + 9, pintar: () => mesita(l) })
  piezas.push({ base: ALMOHADON.y + 5, pintar: () => almohadon(l) })
  PUFS.forEach(p => {
    piezas.push({ base: p.y + 1, pintar: () => puf(l, p.x, p.y, p.color, 'atras') })
    piezas.push({ base: p.y + 24, pintar: () => puf(l, p.x, p.y, p.color, 'adelante') })
  })

  for (const lugar of Object.values(lugares)) {
    let base = lugar.y + altoVisible(lugar)
    if (lugar.pose === 'escritorio') base = lugar.y + 16
    if (lugar.pose === 'mesa') base = MESA_DE_JUEGO.y - 14
    if (lugar.rincon.startsWith('sillon')) base = SILLON.y + 21
    if (lugar.rincon === 'almohadon') base = ALMOHADON.y + 6
    if (lugar.rincon.startsWith('puf')) base = lugar.y + 20
    piezas.push({ base, pintar: () => persona(l, lugar, op.t) })
    if (lugar.pose === 'mesa' && lugar.actividad === 'jugando') {
      piezas.push({ base: MESA_DE_JUEGO.y + 0.5, pintar: () => cartasEnLaMano(l, lugar, op.t) })
    }
    if (lugar.pose === 'mesa' && lugar.actividad === 'comiendo') {
      piezas.push({ base: MESA_DE_JUEGO.y + 0.5, pintar: () => cubiertos(l, lugar, op.t) })
    }
    if (lugar.pose === 'escritorio' && lugar.actividad === 'tecleando') {
      piezas.push({ base: lugar.y + 32 + 0.5, pintar: () => manosTecleando(l, lugar, op.t) })
    }
    cajas.push({ clave: lugar.clave, x: lugar.x - 2, y: lugar.y - 3, w: ANCHO_PERSONAJE + 4, h: altoVisible(lugar) + 3 })
  }

  piezas.sort((a, b) => a.base - b.base).forEach(p => p.pintar())

  if (op.noche) l.velo(0, 0, ANCHO, ALTO_SALA, '#0b123340')
  else polvo(l, op.t)

  // La biblioteca marcada (el mouse encima): el borde amarillo y su nombre.
  if (op.archivoResaltado) {
    const { x, y, w, h } = BIBLIOTECA
    l.rect(x - 2, y - 11, w + 4, 1, C.elegido)
    l.rect(x - 2, y + h, w + 4, 1, C.elegido)
    l.rect(x - 2, y - 11, 1, h + 12, C.elegido)
    l.rect(x + w + 1, y - 11, 1, h + 12, C.elegido)
  }
  // El pizarrón marcado: el mismo borde amarillo.
  if (op.pizarraResaltada) {
    const { x, y, w, h } = PIZARRON
    l.rect(x - 2, y - 2, w + 4, 1, C.elegido)
    l.rect(x - 2, y + h + 3, w + 4, 1, C.elegido)
    l.rect(x - 2, y - 2, 1, h + 6, C.elegido)
    l.rect(x + w + 1, y - 2, 1, h + 6, C.elegido)
  }

  // Lo que dejaron en los escritorios: el brillito de la carpeta y el cartel rojo.
  PERSONAJES.forEach((p, i) => {
    const e = escritorioDe(i)
    const top = e.y - ESCRITORIO_ALTO + 1
    if (de[p.clave]?.entrega) brillo(l, e.x + 36, top - 2, op.t + fase(p.clave) * 37)
    if (de[p.clave]?.alerta) cartelDeAlerta(l, e.x + 29, top - 16, op.t + fase(p.clave) * 13)
  })

  // Lo que flota, arriba de todo.
  for (const lugar of Object.values(lugares)) {
    const centro = lugar.x + ANCHO_PERSONAJE / 2
    const arriba = lugar.y - 2 + (PELO_DE_FRENTE[(PERSONAJE_DE[lugar.clave] ?? PERSONAJES[0]).peinado].dy)
    const marcado = op.elegido === lugar.clave || op.resaltado === lugar.clave
    if (marcado) {
      etiqueta(l, nombres[lugar.clave] ?? lugar.clave, centro, arriba - 10, op.elegido === lugar.clave)
      if (op.elegido === lugar.clave) flecha(l, centro, arriba - 15, op.t)
      continue
    }
    if (lugar.actividad === 'tecleando' && !seEstira(lugar, op.t)) globoTecleando(l, lugar.x + 8, arriba - 8, op.t + fase(lugar.clave) * 50)
    if (lugar.actividad === 'buscando') globoBuscando(l, lugar.x + 8, arriba - 8, op.t + fase(lugar.clave) * 50)
    if (lugar.actividad === 'durmiendo') zetas(l, lugar.x + 9, lugar.y - 2, op.t, fase(lugar.clave))
    if (lugar.con && lugar.pose !== 'caminando' || lugar.actividad === 'charlando') {
      if (leTocaHablar(lugar, op.t)) globoTecleando(l, lugar.x + 8, arriba - 8, op.t)
    }
    if (lugar.actividad === 'cafe') vapor(l, lugar.x + 8, lugar.y + ALTO_CABEZA, op.t)
    if (lugar.actividad === 'mate') vapor(l, lugar.x + 9, lugar.y + ALTO_CABEZA - 1, op.t + 300)
    if (lugar.actividad === 'comiendo' && lugar.pose !== 'mesa') vapor(l, lugar.x + 5, lugar.y + ALTO_CABEZA + 1, op.t + fase(lugar.clave) * 9)
  }
  return cajas
}

/**
 * Los que están juntos se turnan para hablar: un rato uno, un rato el otro, y
 * a veces se quedan callados. Pura.
 */
export function leTocaHablar(lugar: Lugar, t: number): boolean {
  if (!lugar.con) return false
  const turno = Math.floor(t / 2200) + fase(lugar.con < lugar.clave ? lugar.con : lugar.clave)
  if (turno % 5 === 4) return false
  return (turno % 2 === 0) === (lugar.clave < lugar.con)
}

/** A quién se tocó (el de más adelante, si se pisan), o null. Pura. */
export function quienEstaEn(cajas: readonly Caja[], x: number, y: number): string | null {
  let quien: Caja | null = null
  for (const c of cajas) {
    if (x >= c.x && x < c.x + c.w && y >= c.y && y < c.y + c.h) {
      if (!quien || c.y + c.h >= quien.y + quien.h) quien = c
    }
  }
  return quien?.clave ?? null
}

/** La cara de cada uno, de 16×16, para la ventana de la conversación. En un lienzo más alto (16×21) sale también
 *  el torso entero: así se dibuja Mini Fer arriba de su página (components/miniFer/RetratoMiniFer). Pura. */
export function pintarRetrato(l: Lienzo, clave: string | Personaje, ojosCerrados = false): void {
  const p = typeof clave === 'string' ? (PERSONAJE_DE[clave] ?? PERSONAJES[0]) : clave
  l.sprite(TORSO, paletaDe(p), 2, 15)
  cabezaDeFrente(l, p, 2, 3, ojosCerrados)
}
