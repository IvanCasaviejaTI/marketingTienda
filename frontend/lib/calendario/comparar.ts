/**
 * «Comparar» en el Revisor: con qué imagen de antes se compara la de ahora.
 *
 * Arreglo del 24/11/2026 (Ivan: "cuando se cargan varios archivos, queda el
 * cambio de imagen de la ronda 2 en el lugar de la ronda 1"): la tira de
 * miniaturas que cambia la imagen de ahora quedaba abajo de las dos columnas,
 * debajo de «Antes», y parecía de la ronda anterior. Ahora cada columna
 * tiene su tira: la de ahora debajo de «Ahora» y, si la anterior tenía
 * varias, la suya debajo de «Antes». Y si la de ahora no tiene pareja (la
 * ronda 2 trae una imagen 3 y la 1 tenía dos), antes se mostraba la primera
 * sin decir nada: ahora se dice («no tenía imagen 3»).
 *
 * 26/11/2026, Ivan: «la comparativa termina siendo a trasmano: podés comparar
 * una imagen de un triple o de un doble de una categoría con un material
 * genérico. En la comparación deberíamos poder elegir con qué entrega
 * comparar ese material». Las entregas no son siempre lo mismo retrabajado:
 * primero un key visual, después los genéricos (header, search, menú,
 * slider), después los triples y dobles de cada categoría. Desde ese día, de
 * entrada cada imagen va con la anterior de su MISMA medida (un triple con
 * el triple), aunque haya llegado unos envíos antes; si no hay ninguna, con
 * el envío anterior, como antes. Y se puede elegir cualquier imagen de
 * cualquier envío anterior (`conQueComparar`, con lo que eligió la persona).
 *
 * La medida es la de la imagen guardada (la de 1600 px), que manda el
 * servidor sin que haya que pedir ninguna imagen. Dos imágenes de la misma
 * medida original quedan iguales al achicarse; la proporción sola no alcanza:
 * un doble de 590×240 y un genérico mobile de 640×260 tienen casi la misma.
 *
 * Va sin imports a propósito: así se prueba sola (comparar.test.ts).
 */

export type ImagenOrdenada = { id: string; orden: number }

export type ImagenParaComparar = {
  /** La imagen de la ronda anterior que se ve (null si no tenía ninguna). */
  id: string | null
  /** Su número en esa ronda (1, 2...), el de su miniatura. */
  numero: number | null
  /** Si es la primera porque la de ahora no tiene pareja (y nadie eligió otra). */
  sinPareja: boolean
}

/**
 * La de la ronda anterior que va al lado de la de ahora: la que eligió la
 * persona en la tira de «Antes» (si sigue estando); si no, la del mismo
 * lugar (`orden`) que la de ahora; si no hay, la primera, avisando que no
 * tiene pareja. Pura.
 */
export function imagenParaComparar(
  anteriores: readonly ImagenOrdenada[], ordenActiva: number, elegida: string | null,
): ImagenParaComparar {
  const numeroDe = (id: string) => anteriores.findIndex(i => i.id === id) + 1
  if (elegida && anteriores.some(i => i.id === elegida)) return { id: elegida, numero: numeroDe(elegida), sinPareja: false }
  const pareja = anteriores.find(i => i.orden === ordenActiva)
  if (pareja) return { id: pareja.id, numero: numeroDe(pareja.id), sinPareja: false }
  const primera = anteriores[0]
  return primera ? { id: primera.id, numero: 1, sinPareja: true } : { id: null, numero: null, sinPareja: false }
}

/** Una imagen de un envío con lo que hace falta para compararla: dónde va
 *  (`orden`), si se borró (`purgada`: la purga de antes del 19/11/2026) y
 *  cuánto mide la guardada (un servidor de antes no lo manda). */
export type ImagenConMedida = ImagenOrdenada & { purgada?: boolean; ancho?: number | null; alto?: number | null }

/** Un envío anterior de la tarjeta con sus imágenes (lo que se usa de `Version`). */
export type EnvioConImagenes = { id: string; imagenes: readonly ImagenConMedida[] }

/** Lo que eligió la persona para la imagen de ahora: un envío y una imagen suya. */
export type Eleccion = { envio: string; imagen: string }

/**
 * Por qué se compara con esa:
 *  - `elegida`: la eligió la persona;
 *  - `medida`: es la más nueva de antes con la misma medida que la de ahora;
 *  - `lugar`: ninguna mide igual (o no se sabe), y es la del mismo lugar en
 *    el envío anterior;
 *  - `primera`: tampoco hay una en ese lugar: la primera del envío anterior.
 */
export type PorQueEsa = 'elegida' | 'medida' | 'lugar' | 'primera'

export type Comparacion = {
  /** El envío con el que se compara (null: no hay ninguno con imágenes). */
  envio: string | null
  /** La imagen de ese envío que va al lado. */
  imagen: string | null
  /** Su número en ese envío (1, 2...), el de su miniatura. */
  numero: number | null
  por: PorQueEsa | null
  /** Se sabe cuánto miden todas y ninguna de antes mide como la de ahora:
   *  se compara con el envío anterior, y se dice. */
  sinMedidaIgual: boolean
}

/** Cuánto pueden diferir el ancho y el alto de dos imágenes de la misma
 *  medida: 2 px. Al achicar a 1600 px el navegador y el servidor (lo que
 *  sale de un ZIP) pueden redondear distinto. */
export const TOLERANCIA_MEDIDA = 2

/** Si se sabe cuánto mide una imagen. */
export function medidaConocida(i: { ancho?: number | null; alto?: number | null }): boolean {
  return (i.ancho ?? 0) > 0 && (i.alto ?? 0) > 0
}

/** Si dos imágenes miden lo mismo (±2 px). Sin la medida de alguna, no. Pura. */
export function mismaMedida(
  a: { ancho?: number | null; alto?: number | null }, b: { ancho?: number | null; alto?: number | null },
): boolean {
  return medidaConocida(a) && medidaConocida(b)
    && Math.abs((a.ancho as number) - (b.ancho as number)) <= TOLERANCIA_MEDIDA
    && Math.abs((a.alto as number) - (b.alto as number)) <= TOLERANCIA_MEDIDA
}

/**
 * Con qué se compara la imagen de ahora (`actual`, una de `ahora`, el envío
 * que se revisa). `anteriores`: los envíos anteriores con imágenes, del más
 * nuevo al más viejo (`enviosParaComparar`). `envioAnterior`: el de antes
 * (`versionAnterior`). `elegida`: lo que eligió la persona para esta imagen.
 *
 *  1. Lo que eligió la persona, si sigue estando.
 *  2. La más nueva de antes con la misma medida. Si ese envío trae varias de
 *     esa medida (dos triples), la del mismo puesto entre las de su medida:
 *     el segundo triple con el segundo triple.
 *  3. Si ninguna mide igual (o no se sabe cuánto miden), el envío anterior:
 *     la del mismo lugar, o la primera (`imagenParaComparar`).
 *
 * Las imágenes borradas no cuentan. Pura.
 */
export function conQueComparar(
  actual: string,
  ahora: readonly ImagenConMedida[],
  anteriores: readonly EnvioConImagenes[],
  envioAnterior: string | null,
  elegida: Eleccion | null,
): Comparacion {
  const vivas = (e: EnvioConImagenes) => e.imagenes.filter(i => !i.purgada)
  const numeroEn = (e: EnvioConImagenes, id: string) => e.imagenes.findIndex(i => i.id === id) + 1
  const con = (e: EnvioConImagenes, i: ImagenConMedida, por: PorQueEsa, sinMedidaIgual = false): Comparacion =>
    ({ envio: e.id, imagen: i.id, numero: numeroEn(e, i.id), por, sinMedidaIgual })

  if (elegida) {
    const e = anteriores.find(x => x.id === elegida.envio)
    const i = e ? vivas(e).find(x => x.id === elegida.imagen) : undefined
    if (e && i) return con(e, i, 'elegida')
  }

  const esta = ahora.find(i => i.id === actual)
  if (esta && medidaConocida(esta)) {
    const puesto = Math.max(0, ahora.filter(i => !i.purgada && mismaMedida(i, esta)).findIndex(i => i.id === actual))
    for (const e of anteriores) {
      const iguales = vivas(e).filter(i => mismaMedida(i, esta))
      if (iguales.length > 0) return con(e, iguales[Math.min(puesto, iguales.length - 1)], 'medida')
    }
  }

  const e = anteriores.find(x => x.id === envioAnterior) ?? anteriores[0]
  if (!e) return { envio: null, imagen: null, numero: null, por: null, sinMedidaIgual: false }
  // Que ninguna mide igual se dice solo si se sabe: la de ahora y todas las de antes, con su medida.
  const sinMedidaIgual = !!esta && medidaConocida(esta) && anteriores.every(x => vivas(x).every(medidaConocida))
  const lugar = imagenParaComparar(vivas(e), esta?.orden ?? 0, null)
  const i = vivas(e).find(x => x.id === lugar.id)
  if (!i) return { envio: e.id, imagen: null, numero: null, por: null, sinMedidaIgual }
  return con(e, i, lugar.sinPareja ? 'primera' : 'lugar', sinMedidaIgual)
}
