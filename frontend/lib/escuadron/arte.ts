/**
 * Los ocho del Escuadrón en pixel art (14/12/2026). Ivan: «Y que sea tipo
 * pixel art… tipo los juegos de GBA». El estilo es ese (personajes chiquitos
 * de cabeza grande, contorno oscuro de color, paleta cálida), pero todo es
 * dibujo propio: ningún personaje, sprite ni pieza de otro juego.
 *
 * Cada personaje se arma por partes, todas de 12 de ancho: la cara, el pelo
 * (por encima de la cara y, si es largo, cayendo sobre los hombros), el
 * torso según lo que hace (brazos abajo, con un libro, el celular, una taza,
 * las cartas) y las piernas (parado o sentado). Las letras de las grillas son
 * colores de la paleta de cada uno (paletaDe).
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:escuadron`.
 */
import type { Grilla, Paleta } from './pintor'

export const ANCHO_PERSONAJE = 12
export const ALTO_CABEZA = 12
export const ALTO_TORSO = 6

/** El contorno: oscuro y un poco violeta, como en las consolas de antes (no negro). */
export const CONTORNO = '#2a1f33'

// ── La cabeza ────────────────────────────────────────────────────────────────

/** La cara de frente (el pelo va por encima). Ojos: columnas 3 y 8, filas 6 y 7. */
export const CARA: Grilla = [
  '............',
  '............',
  '............',
  '.osssssssso.',
  'osssssssssso',
  'osssssssssso',
  'ossessssesso',
  'ossessssesso',
  'osbssssssbso',
  '.osssmmssso.',
  '..osssssso..',
  '...oooooo...',
]

/**
 * La cara mirando a la derecha, de tres cuartos (camina de costado): un solo
 * ojo, el cachete y la boca corridos adelante. El pelo de atrás tapa la nuca
 * (escena.ts); para la izquierda se pinta en espejo.
 */
export const CARA_DE_COSTADO: Grilla = [
  '............',
  '............',
  '............',
  '.osssssssso.',
  'osssssssssso',
  'osssssssssso',
  'osssssssesso',
  'osssssssesso',
  'ossssssssbso',
  '.osssssmmso.',
  '..osssssso..',
  '...oooooo...',
]

/** Los ojos cerrados (duerme, o parpadea): se pinta encima de la cara. */
export const OJOS_CERRADOS: Grilla = [
  '............', '............', '............', '............', '............', '............',
  '...s....s...',
  '...ee..ee...',
]

export type Peinado = 'corto' | 'largo' | 'costado' | 'ondas' | 'rodete' | 'rulos' | 'gorra'

/** Un pedazo de dibujo con su corrimiento respecto de la esquina de la cabeza. */
export type Capa = { grilla: Grilla; dx: number; dy: number }

const capa = (grilla: Grilla, dy = 0, dx = 0): Capa => ({ grilla, dx, dy })

/** El pelo de frente, por encima de la cara (y de los hombros, si es largo). */
export const PELO_DE_FRENTE: Record<Peinado, Capa> = {
  corto: capa([
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhhllhhho.',
    'ohhhhhhhhhho',
    'ohh.h..h.hho',
    'oh........ho',
  ]),
  largo: capa([
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhhllhhho.',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohH......Hho',
    'ohH......Hho',
    'ohH......Hho',
    'oh........ho',
    'oh........ho',
    'oh........ho',
    'ohh......hho',
    'ohh......hho',
    'ohH......Hho',
    '.oh......ho.',
    '..o......o..',
  ]),
  costado: capa([
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhllhhhho.',
    'ohhhhhhhhhho',
    'ohhhhhhh..ho',
    'ohHhhh....ho',
    'ohH.......ho',
    'ohH.......ho',
    'oh........ho',
    'oh........ho',
    'oh........ho',
    'ohh......hho',
    'ohh......hho',
    'ohH......Hho',
    'ohH......Hho',
    '.oh......ho.',
    '..o......o..',
  ]),
  ondas: capa([
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhhllhhho.',
    'ohhhhhhhhhho',
    'ohhhh..hhhho',
    'ohH......Hho',
    'oHh......hHo',
    'ohH......Hho',
    'oHh......hHo',
    'ohH......Hho',
    'oHh......hHo',
    'ohH......Hho',
    'oHh......hHo',
    'ohH......Hho',
    'oHh......hHo',
    '.oh......ho.',
    '..o......o..',
  ]),
  rodete: capa([
    '....oooo....',
    '...ohhllo...',
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhhllhhho.',
    'ohhhhhhhhhho',
    'ohhhhh.hh.ho',
    'oh........ho',
  ], -2),
  rulos: capa([
    '..oo.oo.oo..',
    '.ohhohhohho.',
    'ohHhhHhhHhho',
    'ohhhlhhlhhho',
    'ohHhhhhhhHho',
    'ohh.hh.hh.ho',
    'oH........Ho',
    'oh........ho',
    'oH........Ho',
    'oh........ho',
    'oHh......hHo',
    '.oh......ho.',
    '..o......o..',
  ], -1),
  gorra: capa([
    '...oooooo...',
    '..oggggggo..',
    '.oggggwgggo.',
    'oggggggggggo',
    'oGGGGGGGGGGo',
    'oh........ho',
  ]),
}

/** La cabeza de espaldas (busca en la biblioteca o escribe en el pizarrón). */
export const PELO_DE_ESPALDA: Record<Peinado, Capa> = {
  corto: capa([
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhhllhhho.',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohHhhhhhhHho',
    'ohHHhhhhHHho',
    '.oHHHHHHHHo.',
    '..osssssso..',
    '...oooooo...',
  ]),
  largo: capa([
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhhllhhho.',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohHhhhhhhHho',
    'ohHhhhhhhHho',
    'ohHHhhhhHHho',
    'ohHHhhhhHHho',
    '.oHHHHHHHHo.',
    '..oooooooo..',
  ]),
  costado: capa([
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhhhllhho.',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohHhhhhhhHho',
    'ohHhhhhhhHho',
    'ohHHhhhhHHho',
    'ohHHhhhhHHho',
    'ohHHHhhHHHho',
    '.oHHHHHHHHo.',
    '..oooooooo..',
  ]),
  ondas: capa([
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhhllhhho.',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohHhhhhhhHho',
    'oHhhhhhhhhHo',
    'ohHhhhhhhHho',
    'oHhhhhhhhhHo',
    'ohHhhhhhhHho',
    'oHhHhhhhHhHo',
    'ohHhHhhHhHho',
    'oHhHhhhhHhHo',
    'ohHhHhhHhHho',
    'oHHHHhhHHHHo',
    '.oHHHHHHHHo.',
    '..oooooooo..',
  ]),
  rodete: capa([
    '....oooo....',
    '...ohhllo...',
    '...oooooo...',
    '..ohhhhhho..',
    '.ohhhllhhho.',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohHhhhhhhHho',
    'ohHHhhhhHHho',
    '.oHHHHHHHHo.',
    '..osssssso..',
    '...oooooo...',
  ], -2),
  rulos: capa([
    '..oo.oo.oo..',
    '.ohhohhohho.',
    'ohHhhHhhHhho',
    'ohhhlhhlhhho',
    'ohHhhhhhhHho',
    'ohhhHhhHhhho',
    'oHhhhhhhhhHo',
    'ohhHhhhhHhho',
    'oHhhhHhhhhHo',
    'ohHhhhhHhhho',
    'oHhHhhhhHhHo',
    '.oHHHHHHHHo.',
    '..osssssso..',
    '...oooooo...',
  ], -1),
  gorra: capa([
    '...oooooo...',
    '..oggggggo..',
    '.oggggggggo.',
    'oggggggggggo',
    'ogGGGoGGGggo',
    'ohhhhhhhhhho',
    'ohhhhhhhhhho',
    'ohHhhhhhhHho',
    'ohHHhhhhHHho',
    '.oHHHHHHHHo.',
    '..osssssso..',
    '...oooooo...',
  ]),
}

/** Los anteojos (se pintan sobre la cara, de frente). */
export const ANTEOJOS: Capa = capa([
  '............', '............', '............', '............', '............',
  '.gggg..gggg.',
  '.gL.gggg.Lg.',
  '.gggg..gggg.',
])

/** La barba, con la boca adentro. */
export const BARBA: Capa = capa([
  '............', '............', '............', '............', '............', '............',
  '............', '............',
  'oh........ho',
  '.oh......ho.',
  '..ohhmmhho..',
  '...oooooo...',
])

/** Los auriculares (el de desarrollo los tiene siempre puestos). */
export const AURICULARES: Capa = capa([
  '...oooooo...',
  '..okkkkkko..',
  '.ok......ko.',
  '.ok......ko.',
  'ok........ko',
  'okk......kko',
  'oak......kao',
  'oak......kao',
  'okk......kko',
], -1)

// ── El cuerpo ────────────────────────────────────────────────────────────────

/** El torso de frente, con los brazos abajo. */
export const TORSO: Grilla = [
  '.occcwwccco.',
  'occcccccccco',
  'oCccccccccCo',
  'oCcoccccocCo',
  'oCcoccccocCo',
  'ossoccccosso',
]

/** El torso de espaldas. */
export const TORSO_DE_ESPALDA: Grilla = [
  '.occcccccco.',
  'occcccccccco',
  'oCccccccccCo',
  'oCcoccccocCo',
  'oCcoccccocCo',
  'ossoccccosso',
]

/** De espaldas, con el brazo derecho levantado (escribe en el pizarrón o saca un libro). */
export const TORSO_DE_ESPALDA_BRAZO_ARRIBA: Grilla = [
  '.occcccccco.',
  'occcccccccco',
  'oCccccccccco',
  'oCcoccccccco',
  'oCcoccccccco',
  'ossocccccco.',
]

/** El brazo levantado: va al costado de la cabeza, del hombro a la mano. */
export const BRAZO_ARRIBA: Grilla = ['oso', 'oso', 'oco', 'oco', 'oCo', 'oCo', 'oCo', 'oCo', 'oco', 'oco']

/** Lo que tiene en las manos, de frente (va sobre el torso, desde la fila 2). */
export const EN_LAS_MANOS = {
  libro: [
    '..oooooooo..',
    '.sowwwowwwos',
    '.sobbbobbbos',
    '..oooooooo..',
  ],
  celular: [
    '....oooo....',
    '...soaaos...',
    '...sokkos...',
    '....oooo....',
  ],
  taza: [
    '.......oooo.',
    '.......owwoo',
    '.......owwoo',
    '......soooo.',
  ],
  cartas: [
    '..owowowowo.',
    '.sowrwkwrwos',
    '..ooooooooo.',
  ],
  /** El plato del almuerzo, en la falda: milanesa, tomate y lechuga (13 a 14, Ivan, 14/12/2026). */
  plato: [
    '...oooooo...',
    '.ooyyyrvvoo.',
    'owwyyyrvvwwo',
    'swwwwwwwwwws',
    '.oooooooooo.',
  ],
  /** El mate (con el termo bajo el brazo): bien de acá. */
  mate: [
    '.oo......n..',
    'oTTo....on..',
    'oTTo...oMno.',
    'oTTo...oMMo.',
    'oTTo..soMMo.',
    '.oo....oooo.',
  ],
} satisfies Record<string, Grilla>

/** Los colores de lo que se come y se toma (van sobre la paleta de cada uno). */
export const COLORES_DEL_ALMUERZO = {
  y: '#e0a04a', r: '#d9534f', v: '#5aa84f', T: '#c8ccd2', M: '#8a5a2b', n: '#d6d6d6',
} as const

/** Las piernas, parado. */
export const PIERNAS: Grilla = [
  '...oppppo...',
  '...oppppo...',
  '...opoopo...',
  '...opoopo...',
  '..ozzoozzo..',
]

/**
 * Las piernas al caminar, como en las consolas de antes: un pie levantado,
 * parado (PIERNAS), el otro pie levantado, parado. Sirven de frente, de
 * espaldas y de costado.
 */
export const PIERNAS_PASO: readonly [Grilla, Grilla] = [
  [
    '...oppppo...',
    '...oppppo...',
    '...opoopo...',
    '..ozzoopo...',
    '......ozzo..',
  ],
  [
    '...oppppo...',
    '...oppppo...',
    '...opoopo...',
    '...opoozzo..',
    '..ozzo......',
  ],
]

/** Las piernas, sentado de frente (en el sillón, el puf o el almohadón). */
export const PIERNAS_SENTADO: Grilla = [
  '..oppppppo..',
  '..opPppPpo..',
  '..ozzoozzo..',
]

/** Las manos sobre el escritorio, al teclear. */
export const MANO: Grilla = ['oso', '.o.']

// ── Quién es quién ───────────────────────────────────────────────────────────

export type Personaje = {
  clave: string
  piel: string
  pielSombra: string
  pelo: string
  peloSombra: string
  peloLuz: string
  ropa: string
  ropaSombra: string
  /** El cuello de la camisa (si no, la ropa). */
  cuello?: string
  pantalon: string
  zapatos: string
  peinado: Peinado
  /** El color del marco de los anteojos. */
  anteojos?: string
  barba?: boolean
  auriculares?: boolean
  /** La gorra: el color y el de la visera. */
  gorra?: [string, string]
  /** El color del libro que lee. */
  libro: string
  /** Lo que tiene en su escritorio. */
  objeto: ObjetoDelEscritorio
}

export type ObjetoDelEscritorio = 'cuaderno' | 'notitas' | 'lapices' | 'planos' | 'lata' | 'patito' | 'sobres' | 'grafico'

/** Los ocho, en el orden del Escuadrón (app/services/escuadron.py). Diseño propio. */
export const PERSONAJES: readonly Personaje[] = [
  {
    clave: 'sofia', piel: '#f3c9a6', pielSombra: '#dea482', pelo: '#5b3a29', peloSombra: '#3f271b', peloLuz: '#8a5a3c',
    ropa: '#2f9c95', ropaSombra: '#1f7470', cuello: '#f8f4ec', pantalon: '#3b4a6b', zapatos: '#5a3a2a', peinado: 'largo',
    libro: '#d9534f', objeto: 'cuaderno',
  },
  {
    clave: 'martina', piel: '#eab58f', pielSombra: '#d09572', pelo: '#b07a45', peloSombra: '#86582d', peloLuz: '#d6a36a',
    ropa: '#f2c14e', ropaSombra: '#c99a2e', cuello: '#f8f4ec', pantalon: '#4a5578', zapatos: '#f8f4ec', peinado: 'rodete',
    libro: '#4f8fd9', objeto: 'notitas',
  },
  {
    clave: 'lucia', piel: '#c98e64', pielSombra: '#a87049', pelo: '#2e2238', peloSombra: '#1c1424', peloLuz: '#5e4778',
    ropa: '#ef7b6b', ropaSombra: '#c65a4c', cuello: '#ef7b6b', pantalon: '#2f3a52', zapatos: '#2a1f33', peinado: 'rulos',
    anteojos: '#6a3fa0', libro: '#f2c14e', objeto: 'lapices',
  },
  {
    clave: 'tomas', piel: '#f0c8a0', pielSombra: '#d6a67c', pelo: '#8d8a94', peloSombra: '#66636e', peloLuz: '#b9b6bf',
    ropa: '#34507a', ropaSombra: '#243a5b', cuello: '#f8f4ec', pantalon: '#55493f', zapatos: '#2a1f33', peinado: 'corto',
    anteojos: '#2a1f33', barba: true, libro: '#3f8f5a', objeto: 'planos',
  },
  {
    clave: 'bruno', piel: '#dba37b', pielSombra: '#bf845d', pelo: '#6b4428', peloSombra: '#4a2e1a', peloLuz: '#9a6a43',
    ropa: '#4f9a5a', ropaSombra: '#377444', pantalon: '#3b4a6b', zapatos: '#e8823a', peinado: 'corto',
    auriculares: true, libro: '#8a5ad0', objeto: 'lata',
  },
  {
    clave: 'ramiro', piel: '#b67651', pielSombra: '#935a39', pelo: '#2a2028', peloSombra: '#160f15', peloLuz: '#4a3a46',
    ropa: '#e8823a', ropaSombra: '#bf6224', pantalon: '#2f3a52', zapatos: '#f8f4ec', peinado: 'gorra',
    gorra: ['#3c6fd1', '#2a4f9e'], libro: '#2f9c95', objeto: 'patito',
  },
  {
    clave: 'clara', piel: '#f5d3b8', pielSombra: '#e0b293', pelo: '#c4552f', peloSombra: '#93391c', peloLuz: '#e87d52',
    ropa: '#a78bd6', ropaSombra: '#8166b3', cuello: '#f8f4ec', pantalon: '#3b4a6b', zapatos: '#8c2f45', peinado: 'ondas',
    libro: '#4f9a5a', objeto: 'sobres',
  },
  {
    clave: 'valentina', piel: '#e3ad87', pielSombra: '#c78d67', pelo: '#231c26', peloSombra: '#120d14', peloLuz: '#4b3d52',
    ropa: '#8c2f45', ropaSombra: '#6a1f33', cuello: '#f8f4ec', pantalon: '#2a2f45', zapatos: '#2a1f33', peinado: 'costado',
    anteojos: '#b8860b', libro: '#34507a', objeto: 'grafico',
  },
]

export const PERSONAJE_DE: Readonly<Record<string, Personaje>> = Object.fromEntries(PERSONAJES.map(p => [p.clave, p]))

/** Mini Fer, el asistente personal (Ivan, 30/12/2026): dibujada como los de la oficina, pero no es del Escuadrón (no
 *  va en PERSONAJES). El pelo con ondas, la ropa azul de la margarita (#0047BA) y el cuello blanco. Diseño propio. */
export const MINI_FER: Personaje = {
  clave: 'mini-fer', piel: '#f1c6a3', pielSombra: '#d9a27f', pelo: '#4a2c1a', peloSombra: '#2e1a0f', peloLuz: '#7d5236',
  ropa: '#0047ba', ropaSombra: '#00348a', cuello: '#f8f4ec', pantalon: '#2f3a52', zapatos: '#2a1f33', peinado: 'ondas',
  libro: '#f6323e', objeto: 'notitas',
}

/** Los colores de cada letra de las grillas, para ese personaje. */
export function paletaDe(p: Personaje): Paleta {
  return {
    o: CONTORNO,
    s: p.piel, S: p.pielSombra, b: '#f0948a', m: '#9c4a43', e: CONTORNO,
    h: p.pelo, H: p.peloSombra, l: p.peloLuz,
    c: p.ropa, C: p.ropaSombra, w: p.cuello ?? '#f8f4ec',
    p: p.pantalon, P: shade(p.pantalon), z: p.zapatos,
    g: p.gorra?.[0] ?? p.anteojos ?? CONTORNO, G: p.gorra?.[1] ?? CONTORNO,
    k: '#3a3a48', a: '#7fd3ff',
    /** El brillo del vidrio de los anteojos. */
    L: '#ffffff55',
  }
}

/** Para el libro, las páginas, la taza, el plato y el mate: blanco, el color de la tapa y lo del almuerzo. */
export function paletaDeLoQueTiene(p: Personaje): Paleta {
  return { ...paletaDe(p), w: '#f8f4ec', b: p.libro, k: CONTORNO, ...COLORES_DEL_ALMUERZO }
}

/** Un color un poco más oscuro (#rrggbb). */
export function shade(hex: string, cuanto = 0.75): string {
  const n = parseInt(hex.slice(1, 7), 16)
  const c = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map(v => Math.round(v * cuanto))
  return '#' + c.map(v => v.toString(16).padStart(2, '0')).join('')
}
