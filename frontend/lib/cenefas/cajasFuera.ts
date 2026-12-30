/**
 * Los cuadros cuya CAJA pasa el borde del papel, explicados en las «cosas para
 * revisar» de la revisión del lote (H-206, Lucía 29/12/2026).
 *
 * El lienzo mide la caja declarada de cada cuadro (Canvas.tsx, `fuera`) y lo
 * escribía en una línea roja de 10 px arriba de la hoja: «Fuera del papel (1):
 * precioOferta (derecha 11,0 cm)». Quien revisaba no sabía si se imprimía así.
 *
 * La respuesta la tiene el servidor: `avisos_desborde` mide la TINTA con todas
 * las filas del Excel (detectar_desbordes en component_renderer.py) y esos
 * avisos ya salen arriba, en rojo. Una caja que pasa el borde SIN aviso de
 * tinta es una caja más ancha que la hoja a propósito (las plantillas usan
 * cajas invisibles anchas para centrar el precio): si es texto, se imprime
 * bien. Eso es lo que hay que decirle a quien revisa, en su idioma y con el
 * tamaño de letra de los demás avisos.
 *
 * Sin imports a propósito: la prueba lo compila suelto (npm run test:cenefas).
 */

export type LadoDeLaHoja = 'izq' | 'der' | 'arr' | 'aba';

/** Un cuadro cuya caja pasa el borde del papel, como lo mide el lienzo. */
export interface CajaFuera {
  id: string;
  nombre: string;
  /** "text" | "image" | "shape" (CenefaComponent.type). */
  tipo: string;
  lado: LadoDeLaHoja;
  /** Cuántos centímetros pasa del borde la caja. */
  cm: number;
  /** false = queda tan lejos que ni se alcanza a ver en el lienzo. */
  visible: boolean;
}

/** Un tema de las «cosas para revisar». */
export interface TemaCajaFuera {
  id: string;
  titulo: string;
  detalle: string;
  queHacer: string;
}

const NOMBRE_DEL_LADO: Record<LadoDeLaHoja, string> = {
  izq: 'izquierdo', der: 'derecho', arr: 'de arriba', aba: 'de abajo',
};

function centimetros(cm: number): string {
  return cm.toFixed(1).replace('.', ',');
}

/**
 * Los temas para las cajas que pasan el borde y NO tienen aviso de tinta del
 * servidor (`conAvisoDeTinta`: ids de los cuadros que ya salen en rojo como
 * «se imprime fuera de la hoja»). `filas` es cuántas filas del Excel se
 * midieron; sin el número se dice «todas».
 */
export function temasDeCajasFuera(
  cajas: CajaFuera[],
  conAvisoDeTinta: string[],
  filas?: number | null,
): TemaCajaFuera[] {
  const yaAvisadas = new Set(conAvisoDeTinta);
  const cuantas = filas && filas > 0 ? `las ${filas} filas` : 'todas las filas';
  return cajas
    .filter((c) => !yaAvisadas.has(c.id))
    .map((c) => {
      const donde = `pasa ${centimetros(c.cm)} cm el borde ${NOMBRE_DEL_LADO[c.lado]} de la hoja`
        + (c.visible ? '' : ' (tan lejos que no se alcanza a ver en el preview)');
      if (c.tipo === 'text') {
        return {
          id: `caja-${c.id}`,
          titulo: `La caja de «${c.nombre}» pasa el borde de la hoja`,
          detalle: `La caja ${donde}, pero el texto queda adentro en ${cuantas} del Excel: se imprime bien.`,
          queHacer: 'Nada: lo que se sale es la caja invisible, no el texto. Si el texto se saliera, '
            + 'lo verías arriba en rojo, como «se imprime fuera de la hoja».',
        };
      }
      return {
        id: `caja-${c.id}`,
        titulo: `«${c.nombre}» pasa el borde de la hoja`,
        detalle: `El cuadro ${donde}. Lo que queda afuera no se imprime: se corta en el borde.`,
        queHacer: 'Si es el fondo o un sangrado, está bien así. Si no, movelo o achicalo en el editor.',
      };
    });
}
