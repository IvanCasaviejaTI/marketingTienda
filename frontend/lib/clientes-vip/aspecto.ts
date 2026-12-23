// El color de cada familia de herramientas de Clientes VIP (22/12/2026), en un solo lugar. Ivan, mirando la grilla en
// modo oscuro: «la vista de clientes VIP sigue siendo tara… ¿podés animar un poco con diferentes colores o detalles?».
//
// El color va solo en marcas finas: la rayita de arriba de cada tarjeta, su ícono, su mini gráfico, el subrayado de la
// pestaña activa y la raya de la fila del menú del celular. El texto nunca va en el color de la familia (va en tinta o
// en texto-2) y el color nunca dice algo solo: siempre hay ícono y nombre escrito al lado.
//
// Los tres tonos con color salen de la paleta de dataviz y pasan su validador (validate_palette.js --pairs all), en
// claro sobre #ffffff y en oscuro sobre #0f172a (y contra el fondo de la barra, #f8fafc y #020617): peor par con
// daltonismo, #ea580c↔#0d9488, ΔE 13,8; peor par con visión normal, 16,4 en claro y 16,1 en oscuro. El gris de «datos»
// no es un tono de la paleta: es «lo de atrás». Un cuarto tono con color no pasa el piso de visión normal: las
// herramientas nuevas entran en una de estas cuatro familias (lib/clientes-vip/herramientas.ts, FAMILIA).
//
// El tenue (las columnas que no son la elegida, como en el gráfico mensual de Piezas) es la mezcla al 35% del acento
// sobre la tarjeta, ya calculada: sin color-mix() ni opacidad sobre una variable (Safari viejo y el JIT de Tailwind).
// Queda entre 1,5 y 1,9:1 contra la tarjeta: va siempre con su número escrito al lado (la regla de alivio de dataviz).
//
// Cómo llega a la pantalla: cada tarjeta, pestaña, fila del menú y link lleva `data-vip-tono` y el style de
// variablesDeTono(h); globals.css elige el valor claro u oscuro (--vip-acento y --vip-tenue) y las clases lo usan con
// text-[color:var(--vip-acento)], bg-[color:var(--vip-tenue)]… Las pruebas (aspecto.test.ts) cuidan el contraste.
import { FAMILIA, type Familia, type Herramienta } from './herramientas'

export type Tono = { claro: string; oscuro: string; tenueClaro: string; tenueOscuro: string }

/** La tarjeta y el fondo de la barra de las herramientas, en cada modo (slate de Tailwind, como el resto). */
export const SUPERFICIE = { claro: '#ffffff', oscuro: '#0f172a' } as const
export const FONDO_DE_LA_BARRA = { claro: '#f8fafc', oscuro: '#020617' } as const

/** Cuánto del acento lleva el tenue (el mismo 35% de las columnas no elegidas de Piezas). */
export const PARTE_DEL_TENUE = 0.35

/** Los tonos. El Resumen va en tinta: es la entrada, no una familia. */
export const TONO: Record<Familia | 'resumen', Tono> = {
  resumen: { claro: '#0f172a', oscuro: '#f1f5f9', tenueClaro: '#abaeb4', tenueOscuro: '#5e6572' },
  entender: { claro: '#2a78d6', oscuro: '#3987e5', tenueClaro: '#b4d0f1', tenueOscuro: '#1e3e6b' },
  accionar: { claro: '#0d9488', oscuro: '#0d9488', tenueClaro: '#aadad5', tenueOscuro: '#0e434b' },
  conocer: { claro: '#ea580c', oscuro: '#ea580c', tenueClaro: '#f8c5aa', tenueOscuro: '#5c2e20' },
  datos: { claro: '#64748b', oscuro: '#94a3b8', tenueClaro: '#c9ced6', tenueOscuro: '#3e485c' },
}

/** La familia de una herramienta («resumen» para la entrada). Pura. */
export function familiaDe(h: Herramienta): Familia | 'resumen' {
  return h === 'resumen' ? 'resumen' : FAMILIA[h]
}

/** Las cuatro variables del tono de una herramienta, para el style del elemento que lleva `data-vip-tono`
 *  (globals.css elige claro u oscuro). Pura. */
export function variablesDeTono(h: Herramienta): Record<'--vip-c' | '--vip-o' | '--vip-tc' | '--vip-to', string> {
  const t = TONO[familiaDe(h)]
  return { '--vip-c': t.claro, '--vip-o': t.oscuro, '--vip-tc': t.tenueClaro, '--vip-to': t.tenueOscuro }
}

// ---------------------------------------------------------------------------
// Las cuentas (para las pruebas: el contraste de WCAG y la mezcla del tenue)
// ---------------------------------------------------------------------------

function rgb(hex: string): [number, number, number] {
  const h = hex.replace('#', '')
  return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)) as [number, number, number]
}

/** La mezcla de `color` sobre `fondo`, con `parte` de color (0 a 1), en hex. Pura. */
export function mezcla(color: string, fondo: string, parte: number): string {
  const a = rgb(color)
  const b = rgb(fondo)
  return `#${a.map((c, i) => Math.round(b[i] + (c - b[i]) * parte).toString(16).padStart(2, '0')).join('')}`
}

/** El contraste de WCAG 2 entre dos colores (1 a 21). Pura. */
export function contraste(x: string, y: string): number {
  const luz = (hex: string) => {
    const [r, g, b] = rgb(hex).map((c) => {
      const s = c / 255
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
    })
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const [a, b] = [luz(x), luz(y)].sort((m, n) => n - m)
  return (a + 0.05) / (b + 0.05)
}
