/**
 * Un menú que flota arriba de todo (29/12/2026, tablero de Packaging). Ivan:
 * «se corta el listado de opciones». El «Mover» de la tarjeta se abría
 * adentro del tablero, que se desliza de costado (overflow), y en la columna
 * de la derecha se veía cortado. Ahora el menú se dibuja en el body, con
 * position fixed, y esto decide dónde va para que entre entero en la
 * pantalla: abajo del ancla y, si no entra, arriba; a la derecha y, si no
 * entra, a la izquierda; y si no entra en ningún lado, pegado al borde y con
 * scroll adentro. Lo usa components/packaging/MenuDelPedido.tsx.
 *
 * Puro, sin el DOM: probado en lib/packaging.test.ts.
 */

/** Un rectángulo de la pantalla, como getBoundingClientRect. Un punto (el clic derecho) tiene ancho y alto 0. */
export type Rect = { x: number; y: number; ancho: number; alto: number };
export type Tamano = { ancho: number; alto: number };

export type PosicionDelMenu = {
  left: number;
  top: number;
  /** Abrió hacia arriba del ancla: abajo no entraba. */
  haciaArriba: boolean;
  /** Abrió hacia la izquierda del ancla: a la derecha no entraba. */
  haciaIzquierda: boolean;
  /** Si no entra entero ni arriba ni abajo: el alto que puede tener (con scroll adentro). Si entra, null. */
  altoMaximo: number | null;
};

/** Lo que queda libre entre el menú y el borde de la pantalla. */
export const MARGEN_DEL_MENU = 8;
/** Lo que se separa de un botón (de un punto, nada: sale justo donde se hizo clic). */
export const SEPARACION_DEL_ANCLA = 4;

/** Un punto como ancla: donde se hizo clic derecho o se mantuvo apretado. */
export function punto(x: number, y: number): Rect {
  return { x, y, ancho: 0, alto: 0 };
}

/**
 * Dónde va el menú. `alinear`: «inicio» arranca en el borde izquierdo del
 * ancla (el clic derecho) y «fin» termina en el derecho (un botón a la derecha
 * de la tarjeta, como «Mover» y «⋯»); si así no entra, prueba del otro lado.
 */
export function posicionDelMenu(
  ancla: Rect,
  menu: Tamano,
  pantalla: Tamano,
  { alinear = "inicio", margen = MARGEN_DEL_MENU, separacion = SEPARACION_DEL_ANCLA }: {
    alinear?: "inicio" | "fin";
    margen?: number;
    separacion?: number;
  } = {},
): PosicionDelMenu {
  const esPunto = ancla.ancho === 0 && ancla.alto === 0;
  const sep = esPunto ? 0 : separacion;

  // De arriba abajo: primero abajo del ancla, después arriba.
  const debajo = ancla.y + ancla.alto + sep;
  const espacioAbajo = pantalla.alto - margen - debajo;
  const espacioArriba = ancla.y - sep - margen;
  let top: number;
  let haciaArriba = false;
  let altoMaximo: number | null = null;
  if (menu.alto <= espacioAbajo) {
    top = debajo;
  } else if (menu.alto <= espacioArriba) {
    top = ancla.y - sep - menu.alto;
    haciaArriba = true;
  } else if (menu.alto <= pantalla.alto - 2 * margen) {
    // No entra ni arriba ni abajo del ancla, pero sí en la pantalla: pegado abajo, aunque tape el ancla.
    top = pantalla.alto - margen - menu.alto;
    haciaArriba = top < ancla.y;
  } else {
    // Más alto que la pantalla: de borde a borde, con scroll adentro.
    top = margen;
    haciaArriba = true;
    altoMaximo = Math.max(0, pantalla.alto - 2 * margen);
  }
  // Un clic justo en el borde (el ancla misma está en el margen): igual queda adentro.
  top = Math.max(margen, Math.min(top, pantalla.alto - margen - (altoMaximo ?? menu.alto)));

  // De costado: del lado que se pidió y, si no entra, del otro.
  const desdeInicio = ancla.x;
  const desdeFin = ancla.x + ancla.ancho - menu.ancho;
  const entra = (left: number) => left >= margen && left + menu.ancho <= pantalla.ancho - margen;
  const preferido = alinear === "inicio" ? desdeInicio : desdeFin;
  const otro = alinear === "inicio" ? desdeFin : desdeInicio;
  let left = entra(preferido) || !entra(otro) ? preferido : otro;
  // Si igual no entra (una pantalla angosta), se corre hasta que entre; si es más ancho que la pantalla, al margen.
  left = Math.min(left, pantalla.ancho - margen - menu.ancho);
  left = Math.max(left, margen);

  return { left: Math.round(left), top: Math.round(top), haciaArriba, haciaIzquierda: left < ancla.x, altoMaximo };
}

/**
 * Qué opción del menú queda marcada después de una tecla: ↓ y ↑ pasan a la
 * siguiente y a la anterior (y dan la vuelta), Inicio y Fin van a la primera
 * y a la última. Se saltean las deshabilitadas. `actual` -1: ninguna marcada
 * todavía (↓ va a la primera y ↑ a la última). Otra tecla, o ninguna opción
 * que se pueda elegir: null.
 */
export function opcionConTecla(
  tecla: string,
  actual: number,
  total: number,
  deshabilitadas: readonly boolean[] = [],
): number | null {
  const habilitadas = Array.from({ length: total }, (_, i) => i).filter((i) => !deshabilitadas[i]);
  if (habilitadas.length === 0) return null;
  const primera = habilitadas[0];
  const ultima = habilitadas[habilitadas.length - 1];
  switch (tecla) {
    case "Home":
      return primera;
    case "End":
      return ultima;
    case "ArrowDown":
      return habilitadas.find((i) => i > actual) ?? primera;
    case "ArrowUp":
      if (actual < 0) return ultima;
      return [...habilitadas].reverse().find((i) => i < actual) ?? ultima;
    default:
      return null;
  }
}
