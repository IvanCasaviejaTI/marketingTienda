/**
 * El lienzo de la oficina del Escuadrón (14/12/2026): un buffer RGBA a la
 * resolución nativa del pixel art (lib/escuadron/escena.ts), que la página
 * pasa al <canvas> con putImageData y escala sin suavizar.
 *
 * Puro, sin React ni `window`: lo prueba `npm run test:escuadron` (y se puede
 * guardar en PNG para mirar el dibujo sin navegador).
 */

export type RGBA = readonly [number, number, number, number]

/** Una grilla de pixel art: una fila por string, un carácter por pixel. '.' o ' ' no pinta. */
export type Grilla = readonly string[]
/** Qué color es cada carácter de una grilla ('#rrggbb' o '#rrggbbaa'). */
export type Paleta = Readonly<Record<string, string>>
/** Un rectángulo del dibujo. */
export type Rect = { x: number; y: number; w: number; h: number }

const cache = new Map<string, RGBA>()

/** '#rrggbb' o '#rrggbbaa' a RGBA. Tira si no es un color. */
export function rgba(hex: string): RGBA {
  const ya = cache.get(hex)
  if (ya) return ya
  const m = /^#([0-9a-f]{6})([0-9a-f]{2})?$/i.exec(hex)
  if (!m) throw new Error(`No es un color: ${hex}`)
  const n = parseInt(m[1], 16)
  const c: RGBA = [(n >> 16) & 255, (n >> 8) & 255, n & 255, m[2] ? parseInt(m[2], 16) : 255]
  cache.set(hex, c)
  return c
}

export class Lienzo {
  readonly datos: Uint8ClampedArray

  constructor(readonly ancho: number, readonly alto: number) {
    this.datos = new Uint8ClampedArray(ancho * alto * 4)
  }

  /** Un pixel; lo que cae afuera no se pinta. Con alfa, se mezcla con lo que había. */
  punto(x: number, y: number, color: string | RGBA): void {
    x = Math.floor(x)
    y = Math.floor(y)
    if (x < 0 || y < 0 || x >= this.ancho || y >= this.alto) return
    const [r, g, b, a] = typeof color === 'string' ? rgba(color) : color
    if (a === 0) return
    const i = (y * this.ancho + x) * 4
    const d = this.datos
    if (a === 255) {
      d[i] = r
      d[i + 1] = g
      d[i + 2] = b
      d[i + 3] = 255
      return
    }
    const f = a / 255
    d[i] = Math.round(r * f + d[i] * (1 - f))
    d[i + 1] = Math.round(g * f + d[i + 1] * (1 - f))
    d[i + 2] = Math.round(b * f + d[i + 2] * (1 - f))
    d[i + 3] = Math.max(d[i + 3], a)
  }

  /** El color de un pixel (para las pruebas). */
  leer(x: number, y: number): RGBA {
    const i = (y * this.ancho + x) * 4
    const d = this.datos
    return [d[i], d[i + 1], d[i + 2], d[i + 3]]
  }

  rect(x: number, y: number, w: number, h: number, color: string): void {
    for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) this.punto(x + i, y + j, color)
  }

  /** Un rectángulo con borde de un pixel (y relleno, si se da). */
  marco(x: number, y: number, w: number, h: number, borde: string, relleno?: string): void {
    if (relleno) this.rect(x + 1, y + 1, w - 2, h - 2, relleno)
    this.rect(x, y, w, 1, borde)
    this.rect(x, y + h - 1, w, 1, borde)
    this.rect(x, y, 1, h, borde)
    this.rect(x + w - 1, y, 1, h, borde)
  }

  /**
   * Una grilla con su paleta, con la esquina de arriba a la izquierda en (x, y); `espejo` la da vuelta.
   * Con `recorte`, solo pinta lo que cae adentro de ese rectángulo (las nubes, en el vidrio de la ventana).
   */
  sprite(grilla: Grilla, paleta: Paleta, x: number, y: number, espejo = false, recorte?: Rect): void {
    for (let j = 0; j < grilla.length; j++) {
      const fila = grilla[j]
      for (let i = 0; i < fila.length; i++) {
        const c = fila[i]
        if (c === '.' || c === ' ') continue
        const color = paleta[c]
        if (!color) continue
        const px = espejo ? x + fila.length - 1 - i : x + i
        const py = y + j
        if (recorte && (px < recorte.x || py < recorte.y || px >= recorte.x + recorte.w || py >= recorte.y + recorte.h)) continue
        this.punto(px, py, color)
      }
    }
  }

  /** Un velo de color sobre una zona (la noche, por ejemplo). */
  velo(x: number, y: number, w: number, h: number, color: string): void {
    this.rect(x, y, w, h, color)
  }
}

/** El ancho de una grilla (la fila más larga). */
export function anchoDe(grilla: Grilla): number {
  return grilla.reduce((m, f) => Math.max(m, f.length), 0)
}

// ── Las letras: 3×5, solo mayúsculas sin tildes, números y algunos signos ──

const LETRAS: Record<string, readonly string[]> = {
  A: ['.#.', '#.#', '###', '#.#', '#.#'], B: ['##.', '#.#', '##.', '#.#', '##.'], C: ['.##', '#..', '#..', '#..', '.##'],
  D: ['##.', '#.#', '#.#', '#.#', '##.'], E: ['###', '#..', '##.', '#..', '###'], F: ['###', '#..', '##.', '#..', '#..'],
  G: ['.##', '#..', '#.#', '#.#', '.##'], H: ['#.#', '#.#', '###', '#.#', '#.#'], I: ['###', '.#.', '.#.', '.#.', '###'],
  J: ['..#', '..#', '..#', '#.#', '.#.'], K: ['#.#', '#.#', '##.', '#.#', '#.#'], L: ['#..', '#..', '#..', '#..', '###'],
  M: ['#.#', '###', '###', '#.#', '#.#'], N: ['##.', '#.#', '#.#', '#.#', '#.#'], O: ['.#.', '#.#', '#.#', '#.#', '.#.'],
  P: ['##.', '#.#', '##.', '#..', '#..'], Q: ['.#.', '#.#', '#.#', '##.', '.##'], R: ['##.', '#.#', '##.', '#.#', '#.#'],
  S: ['.##', '#..', '.#.', '..#', '##.'], T: ['###', '.#.', '.#.', '.#.', '.#.'], U: ['#.#', '#.#', '#.#', '#.#', '###'],
  V: ['#.#', '#.#', '#.#', '#.#', '.#.'], W: ['#.#', '#.#', '###', '###', '#.#'], X: ['#.#', '#.#', '.#.', '#.#', '#.#'],
  Y: ['#.#', '#.#', '.#.', '.#.', '.#.'], Z: ['###', '..#', '.#.', '#..', '###'], '0': ['###', '#.#', '#.#', '#.#', '###'],
  '1': ['.#.', '##.', '.#.', '.#.', '###'], '2': ['##.', '..#', '.#.', '#..', '###'], '3': ['##.', '..#', '.#.', '..#', '##.'],
  '4': ['#.#', '#.#', '###', '..#', '..#'], '5': ['###', '#..', '##.', '..#', '##.'], '6': ['.##', '#..', '###', '#.#', '###'],
  '7': ['###', '..#', '.#.', '.#.', '.#.'], '8': ['###', '#.#', '###', '#.#', '###'], '9': ['###', '#.#', '###', '..#', '##.'],
  '?': ['##.', '..#', '.#.', '...', '.#.'], '!': ['.#.', '.#.', '.#.', '...', '.#.'], '.': ['...', '...', '...', '...', '.#.'],
  '-': ['...', '...', '###', '...', '...'], ' ': ['...', '...', '...', '...', '...'],
}

/** Las letras como grillas de 3×5. */
function grillaDeLetra(c: string): readonly string[] | null {
  return LETRAS[c] ?? null
}

/** Un texto en mayúsculas sin tildes, como se escribe con las letras de 3×5. */
export function textoPixel(texto: string): string {
  return texto.normalize('NFD').replace(/[̀-ͯ]/g, '').toUpperCase()
}

/** Cuánto ocupa un texto escrito con las letras de 3×5 (con un pixel entre letras). */
export function anchoDelTexto(texto: string): number {
  const t = textoPixel(texto)
  return t.length ? t.length * 4 - 1 : 0
}

/** Escribe con las letras de 3×5. Lo que no tiene letra, se saltea. */
export function escribir(l: Lienzo, texto: string, x: number, y: number, color: string): void {
  let cx = x
  for (const c of textoPixel(texto)) {
    const g = grillaDeLetra(c)
    if (g) l.sprite(g, { '#': color }, cx, y)
    cx += 4
  }
}

/** Para las pruebas: las letras que hay. */
export const LETRAS_QUE_HAY = Object.keys(LETRAS)
