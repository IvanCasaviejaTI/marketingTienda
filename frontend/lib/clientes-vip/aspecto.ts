// El color de cada familia de herramientas de Clientes VIP (22/12/2026), en un solo lugar. Ivan, mirando la grilla en
// modo oscuro: «la vista de clientes VIP sigue siendo tara… ¿podés animar un poco con diferentes colores o detalles?».
//
// El color va solo en marcas finas: la rayita de arriba de cada tarjeta, su ícono, su mini gráfico, el subrayado de la
// pestaña activa y la raya de la fila del menú del celular. El texto nunca va en el color de la familia (va en tinta o
// en texto-2) y el color nunca dice algo solo: siempre hay ícono y nombre escrito al lado.
//
// Los tonos no repiten los colores de estado de la plataforma (ámbar = esperando o aviso, verde = bien, rojo = error):
// la revisión encontró el naranja de antes casi igual al ámbar de «1 aviso» (ΔE 6,7; 1,6 con deuteranopia) y el teal,
// casi igual al verde de «Sin avisos» (ΔE 4,9). Por eso, con el azul de dataviz (#2a78d6 / #3987e5, el primero de su
// paleta) van un violeta y un magenta calculados en OKLCH (tono 308 y 0), validados con el script de dataviz
// (validate_palette.js --pairs all) contra la tarjeta y el fondo de la barra:
//   - claro, #2a78d6 · #7c3aad · #b0175f sobre #ffffff: ALL CHECKS PASS; peor par con visión normal ΔE 16,3, con
//     deuteranopia 8,4.
//   - oscuro, #3987e5 · #9457bd · #db4781 sobre #0f172a y #020617: ALL CHECKS PASS; visión normal 15,7, deuteranopia
//     6,5 (en la franja de 6 a 8: vale porque el nombre y el ícono van siempre al lado).
// Contra los estados (ESTADOS_RESERVADOS), ninguna familia queda a menos de ΔE 15 del ámbar ni del verde; del rojo, el
// magenta queda a 11,5 (el rojo solo sale en los errores, nunca en las tarjetas). Las pruebas lo cuidan
// (aspecto.test.ts). El gris de «datos» no es un tono de la paleta: es «lo de atrás».
//
// RESTO es lo que no es lo elegido en un mini gráfico (las columnas de los otros meses, Q1 a Q4): un gris de 3:1 o
// más contra la tarjeta (WCAG 1.4.11), el mismo en todas las familias. Lo elegido va en el color de su familia.
//
// Cómo llega a la pantalla: cada tarjeta, pestaña, fila del menú y link lleva `data-vip-tono` y el style de
// variablesDeTono(h); globals.css elige el valor claro u oscuro (--vip-acento y --vip-resto) y las clases lo usan con
// text-[color:var(--vip-acento)], bg-[color:var(--vip-resto)]…
import { FAMILIA, type Familia, type Herramienta } from './herramientas'

export type Tono = { claro: string; oscuro: string }

/** La tarjeta y el fondo de la barra de las herramientas, en cada modo (slate de Tailwind, como el resto). Con el
 *  mouse encima, la tarjeta pasa a ENCIMA (slate-50 en claro; en oscuro, slate-800 al 60% sobre slate-900). */
export const SUPERFICIE = { claro: '#ffffff', oscuro: '#0f172a' } as const
export const FONDO_DE_LA_BARRA = { claro: '#f8fafc', oscuro: '#020617' } as const
export const ENCIMA = { claro: '#f8fafc', oscuro: '#182234' } as const

/** Los tonos. El Resumen va en tinta: es la entrada, no una familia. */
export const TONO: Record<Familia | 'resumen', Tono> = {
  resumen: { claro: '#0f172a', oscuro: '#f1f5f9' },
  entender: { claro: '#2a78d6', oscuro: '#3987e5' },
  accionar: { claro: '#7c3aad', oscuro: '#9457bd' },
  conocer: { claro: '#b0175f', oscuro: '#db4781' },
  datos: { claro: '#64748b', oscuro: '#94a3b8' },
}

/** Lo que no es lo elegido en un mini gráfico: un gris de 3:1 o más contra la tarjeta (y con el mouse encima). Lo
 *  elegido se separa por el color y, en claro, también por la luz; en oscuro un tono de familia no puede quedar mucho
 *  más claro que un gris de 3:1, así que ayudan el lugar (lo elegido es el último mes, o Q5 con su rótulo en negrita). */
export const RESTO: Tono = { claro: '#8190a6', oscuro: '#5e6e84' }

/** Los colores de estado de la plataforma (Tailwind amber-600/400, emerald-600/400 y red-600/400), en cada modo: son de
 *  los estados y ningún tono de familia se les parece. */
export const ESTADOS_RESERVADOS = {
  claro: { esperando: '#d97706', bien: '#059669', error: '#dc2626' },
  oscuro: { esperando: '#fbbf24', bien: '#34d399', error: '#f87171' },
} as const

/** La familia de una herramienta («resumen» para la entrada). Pura. */
export function familiaDe(h: Herramienta): Familia | 'resumen' {
  return h === 'resumen' ? 'resumen' : FAMILIA[h]
}

/** Las cuatro variables del tono de una herramienta, para el style del elemento que lleva `data-vip-tono`
 *  (globals.css elige claro u oscuro). Pura. */
export function variablesDeTono(h: Herramienta): Record<'--vip-c' | '--vip-o' | '--vip-rc' | '--vip-ro', string> {
  const t = TONO[familiaDe(h)]
  return { '--vip-c': t.claro, '--vip-o': t.oscuro, '--vip-rc': RESTO.claro, '--vip-ro': RESTO.oscuro }
}

// ---------------------------------------------------------------------------
// Las cuentas (para las pruebas: el contraste de WCAG y la distancia entre colores de dataviz)
// ---------------------------------------------------------------------------

function lineal(hex: string): [number, number, number] {
  const h = hex.replace('#', '')
  return [0, 2, 4].map((i) => {
    const s = parseInt(h.slice(i, i + 2), 16) / 255
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  }) as [number, number, number]
}

/** El contraste de WCAG 2 entre dos colores (1 a 21). Pura. */
export function contraste(x: string, y: string): number {
  const luz = (hex: string) => {
    const [r, g, b] = lineal(hex)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const [a, b] = [luz(x), luz(y)].sort((m, n) => n - m)
  return (a + 0.05) / (b + 0.05)
}

// La simulación de Machado, Oliveira y Fernandes (2009) a severidad 1, la misma del validador de dataviz.
const DALTONISMO = {
  protan: [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
  deutan: [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
} as const

function oklab(hex: string, vision?: keyof typeof DALTONISMO): [number, number, number] {
  let [r, g, b] = lineal(hex)
  if (vision) {
    const M = DALTONISMO[vision]
    const lim = (c: number) => Math.max(0, Math.min(1, c))
    ;[r, g, b] = [0, 1, 2].map((i) => lim(M[i][0] * r + M[i][1] * g + M[i][2] * b))
  }
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
  return [
    0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s,
  ]
}

/** La distancia entre dos colores como la mide dataviz: ΔE en OKLab ×100, con visión normal o simulando protanopia o
 *  deuteranopia. Pura. */
export function distancia(x: string, y: string, vision?: keyof typeof DALTONISMO): number {
  const a = oklab(x, vision)
  const b = oklab(y, vision)
  return 100 * Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2])
}
