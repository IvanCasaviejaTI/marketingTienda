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
 * El dibujo es a la resolución nativa (ANCHO × ALTO) y lo escala la página
 * sin suavizar. Devuelve dónde quedó cada uno, para saber a quién se tocó.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:escuadron`.
 */
import {
  ALTO_CABEZA, ANCHO_PERSONAJE, ANTEOJOS, AURICULARES, BARBA, BRAZO_ARRIBA, CARA, CONTORNO, EN_LAS_MANOS, MANO,
  OJOS_CERRADOS, PELO_DE_ESPALDA, PELO_DE_FRENTE, PERSONAJES, PERSONAJE_DE, PIERNAS, PIERNAS_SENTADO, TORSO,
  TORSO_DE_ESPALDA, TORSO_DE_ESPALDA_BRAZO_ARRIBA, paletaDe, paletaDeLoQueTiene, type Capa, type ObjetoDelEscritorio,
  type Personaje,
} from './arte'
import { Lienzo, anchoDelTexto, escribir, type Grilla, type Paleta } from './pintor'

export const ANCHO = 352
export const ALTO = 200

export const ESTADOS = ['trabajando', 'buscando', 'descansando'] as const
export type EstadoEnLaOficina = (typeof ESTADOS)[number]

/** Lo que hace falta de cada integrante para dibujarlo. */
export type EnLaOficina = { clave: string; nombre?: string; estado: string }

export type Actividad = 'tecleando' | 'buscando' | 'leyendo' | 'celular' | 'jugando' | 'durmiendo' | 'cafe'
export type Pose = 'escritorio' | 'mesa' | 'sentado' | 'parado' | 'espalda'

/** Dónde está y qué hace. `x`: el borde izquierdo; `y`: el borde de arriba de la cabeza. */
export type Lugar = {
  clave: string
  x: number
  y: number
  pose: Pose
  actividad: Actividad
  /** El rincón: el escritorio de cada uno, «biblioteca», «sillon_izq»… */
  rincon: string
  brazoArriba?: boolean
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
 * Pura.
 */
export function ubicar(integrantes: readonly EnLaOficina[]): Record<string, Lugar> {
  const lugares: Record<string, Lugar> = {}
  let buscando = 0
  integrantes.forEach((integrante, i) => {
    const { clave } = integrante
    const indice = PERSONAJES.findIndex(p => p.clave === clave)
    const escritorio = indice >= 0 ? indice : i
    const estado = estadoValido(integrante.estado)
    if (estado === 'trabajando') {
      lugares[clave] = enSuEscritorio(clave, escritorio, 'tecleando')
    } else if (estado === 'buscando') {
      const lugar = PARA_BUSCAR[buscando++]
      lugares[clave] = lugar ? { clave, ...lugar, actividad: 'buscando' } : enSuEscritorio(clave, escritorio, 'buscando')
    } else {
      lugares[clave] = { clave, ...(PARA_DESCANSAR[clave] ?? DE_PIE) }
    }
  })
  return lugares
}

/**
 * Si es de noche en Montevideo (de 20 a 7): por las ventanas se ven las
 * estrellas. Uruguay no tiene horario de verano. Pura.
 */
export function esDeNoche(momento: Date): boolean {
  const hora = (momento.getUTCHours() + 21) % 24
  return hora < 7 || hora >= 20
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

function fondo(l: Lienzo, noche: boolean): void {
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
  for (let y = PARED, fila = 0; y < ALTO; y += 8, fila++) {
    l.rect(0, y, ANCHO, 8, fila % 2 ? C.piso2 : C.piso)
    l.rect(0, y, ANCHO, 1, C.pisoJunta)
    for (let x = (fila * 23) % 40; x < ANCHO; x += 40) l.rect(x, y, 1, 8, C.pisoJunta)
  }
  ventana(l, 20, 7, noche, 0)
  ventana(l, 146, 7, noche, 1)
  cartelDeLaLechuza(l, 88, 4)
  biblioteca(l, 214, 12)
  pizarron(l, 254, 10)
  cafetera(l, 306, 20)
  alfombra(l, 262, 142, 82, 54)
  planta(l, 196, 30, true)
  planta(l, 0, 168, false)
}

function ventana(l: Lienzo, x: number, y: number, noche: boolean, cual: number): void {
  const w = 40
  const h = 27
  l.marco(x, y, w, h, '#6b5a4a', '#fdf8ee')
  const cielo = noche ? ['#141b3a', '#1b2449', '#232f5a'] : ['#7cc6f2', '#93d1f5', '#addcf8']
  const gx = x + 3
  const gy = y + 3
  const gw = w - 6
  const gh = h - 6
  cielo.forEach((c, i) => l.rect(gx, gy + Math.floor((gh * i) / 3), gw, Math.ceil(gh / 3) + 1, c))
  if (noche) {
    const estrellas = cual ? [[4, 3], [12, 9], [25, 4], [30, 14], [8, 16], [20, 12]] : [[22, 3], [6, 10], [28, 9], [14, 15], [3, 4]]
    for (const [ex, ey] of estrellas) l.punto(gx + ex, gy + ey, '#fff4b0')
    if (!cual) {
      // La luna.
      l.sprite(['.lll.', 'll...', 'l....', 'll...', '.lll.'], { l: '#f6efc8' }, gx + 7, gy + 2)
    }
  } else {
    const nube = ['..www...', '.wwwwww.', 'wwwwwwww']
    l.sprite(nube, { w: '#ffffff' }, gx + (cual ? 18 : 4), gy + (cual ? 4 : 6))
    l.sprite(nube, { w: '#f2fbff' }, gx + (cual ? 3 : 22), gy + (cual ? 12 : 13))
  }
  // El marco del medio y el alféizar.
  l.rect(x + w / 2 - 1, gy, 2, gh, '#fdf8ee')
  l.rect(gx, y + 13, gw, 1, '#fdf8ee')
  l.rect(x - 2, y + h, w + 4, 2, '#d8c49e')
  l.rect(x - 2, y + h + 2, w + 4, 1, '#b39a72')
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

function pizarron(l: Lienzo, x: number, y: number): void {
  const w = 42
  const h = 30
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
  // El mueble.
  l.marco(x, y + 16, 40, 28, CONTORNO, '#b9b2a6')
  l.rect(x + 1, y + 16, 38, 3, '#e6e0d6')
  l.rect(x + 1, y + 19, 38, 1, '#8f897e')
  l.rect(x + 19, y + 21, 1, 21, '#8f897e')
  l.rect(x + 15, y + 28, 2, 3, '#6b665e')
  l.rect(x + 22, y + 28, 2, 3, '#6b665e')
  // La cafetera, con su luz prendida.
  l.marco(x + 8, y, 14, 17, CONTORNO, '#3d3d48')
  l.rect(x + 9, y + 1, 12, 2, '#575766')
  l.rect(x + 11, y + 5, 8, 4, '#232330')
  l.punto(x + 18, y + 3, '#e84a4a')
  l.rect(x + 12, y + 12, 6, 4, '#f8f4ec')
  l.rect(x + 13, y + 13, 4, 2, '#6b4428')
  // Dos tazas.
  l.sprite(['owwo', 'owwoo', 'oooo'], { o: CONTORNO, w: '#f8f4ec' }, x + 27, y + 12)
  l.sprite(['oddo', 'oddoo', 'oooo'], { o: CONTORNO, d: '#d9534f' }, x + 32, y + 12)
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

function escritorio(l: Lienzo, x: number, y: number, nombre: string, ocupado: boolean, objeto: ObjetoDelEscritorio | null): void {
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

function mesaDeJuego(l: Lienzo): void {
  const { x, y, w } = MESA_DE_JUEGO
  const top = y - 13
  l.marco(x, top, w, 14, CONTORNO, C.madera2)
  l.rect(x + 1, top + 1, w - 2, 5, C.pano)
  l.rect(x + 1, top + 1, w - 2, 1, C.panoLuz)
  l.rect(x + 1, top + 6, w - 2, 1, C.maderaOscura)
  l.rect(x + 3, top + 13, 2, 3, CONTORNO)
  l.rect(x + w - 5, top + 13, 2, 3, CONTORNO)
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

function pintarCapa(l: Lienzo, c: Capa, paleta: Paleta, x: number, y: number): void {
  l.sprite(c.grilla, paleta, x + c.dx, y + c.dy)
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

function persona(l: Lienzo, lugar: Lugar, t: number): void {
  const p = PERSONAJE_DE[lugar.clave] ?? PERSONAJES[0]
  const paleta = paletaDe(p)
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
  cabezaDeFrente(l, p, x, y, durmiendo || parpadea)

  const enLasManos = paletaDeLoQueTiene(p)
  if (lugar.actividad === 'leyendo') l.sprite(EN_LAS_MANOS.libro, enLasManos, x, torsoY + 2)
  if (lugar.actividad === 'celular') l.sprite(EN_LAS_MANOS.celular, enLasManos, x, torsoY + 2)
  if (lugar.actividad === 'cafe') l.sprite(EN_LAS_MANOS.taza, enLasManos, x, torsoY + 1)
}

/** Las cartas en la mano, sobre el borde de la mesa (van después de la mesa). */
function cartasEnLaMano(l: Lienzo, lugar: Lugar, t: number): void {
  const p = PERSONAJE_DE[lugar.clave] ?? PERSONAJES[0]
  // Cada tanto juega una carta: las manos suben un pixel.
  const juega = Math.floor((t + fase(lugar.clave) * 23) / 1600) % 3 === 0 ? 1 : 0
  l.sprite(EN_LAS_MANOS.cartas, paletaDeLoQueTiene(p), lugar.x, MESA_DE_JUEGO.y - 15 - juega)
}

/** Las manos sobre el escritorio, tecleando (van después del escritorio). */
function manosTecleando(l: Lienzo, lugar: Lugar, t: number): void {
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
  /** Con quién se está hablando: lleva la flechita y el nombre. */
  elegido?: string | null
  /** Sobre quién está el mouse (o el foco de la lista): lleva el nombre. */
  resaltado?: string | null
}

type Pieza = { base: number; pintar: () => void }

/**
 * Pinta la oficina con cada integrante en su lugar y devuelve dónde quedó
 * cada uno (en el orden en que se pintaron: el último, adelante). Pura: con
 * los mismos datos y el mismo `t`, el mismo dibujo.
 */
export function pintarOficina(l: Lienzo, integrantes: readonly EnLaOficina[], op: Opciones): Caja[] {
  const lugares = ubicar(integrantes)
  const nombres: Record<string, string> = Object.fromEntries(integrantes.map(i => [i.clave, i.nombre ?? i.clave]))
  fondo(l, op.noche)

  const piezas: Pieza[] = []
  const cajas: Caja[] = []

  // Los escritorios de todos, ocupados o no, con sus sillas.
  PERSONAJES.forEach((p, i) => {
    const e = escritorioDe(i)
    const lugar = lugares[p.clave]
    const ocupado = lugar?.pose === 'escritorio'
    const cabeza = e.y - 32
    if (ocupado) piezas.push({ base: e.y - 20, pintar: () => sillaDetras(l, e.x + 14, cabeza, e.y - ESCRITORIO_ALTO + 1) })
    piezas.push({ base: e.y, pintar: () => escritorio(l, e.x, e.y, nombres[p.clave] ?? p.clave, ocupado, p.objeto) })
  })
  piezas.push({ base: MESA_DE_JUEGO.y, pintar: () => mesaDeJuego(l) })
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
    if (lugar.pose === 'escritorio' && lugar.actividad === 'tecleando') {
      piezas.push({ base: lugar.y + 32 + 0.5, pintar: () => manosTecleando(l, lugar, op.t) })
    }
    cajas.push({ clave: lugar.clave, x: lugar.x - 2, y: lugar.y - 3, w: ANCHO_PERSONAJE + 4, h: altoVisible(lugar) + 3 })
  }

  piezas.sort((a, b) => a.base - b.base).forEach(p => p.pintar())

  if (op.noche) l.velo(0, 0, ANCHO, ALTO, '#0b123340')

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
    if (lugar.actividad === 'tecleando') globoTecleando(l, lugar.x + 8, arriba - 8, op.t + fase(lugar.clave) * 50)
    if (lugar.actividad === 'buscando') globoBuscando(l, lugar.x + 8, arriba - 8, op.t + fase(lugar.clave) * 50)
    if (lugar.actividad === 'durmiendo') zetas(l, lugar.x + 9, lugar.y - 2, op.t, fase(lugar.clave))
    if (lugar.actividad === 'cafe') vapor(l, lugar.x + 8, lugar.y + ALTO_CABEZA, op.t)
  }
  return cajas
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

/** La cara de cada uno, de 16×16, para la ventana de la conversación. Pura. */
export function pintarRetrato(l: Lienzo, clave: string, ojosCerrados = false): void {
  const p = PERSONAJE_DE[clave] ?? PERSONAJES[0]
  l.sprite(TORSO, paletaDe(p), 2, 15)
  cabezaDeFrente(l, p, 2, 3, ojosCerrados)
}
