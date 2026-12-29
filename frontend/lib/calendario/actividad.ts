/**
 * «Comentarios y actividad», el costado de la tarjeta (26/11/2026), como en
 * Trello. Ivan, mirando una tarjeta de Trello de verdad: «yo te pedí que
 * hicieras algo parecido a lo que se usa en Trello (…) esa tarjeta no
 * diferencia la sección de comentarios de la sección del pedido». En Trello
 * el costado es la conversación de la tarjeta: cada comentario en su
 * recuadro, con quién y cuándo, y la imagen adentro cuando alguien la sube.
 *
 * Acá la conversación con la agencia no son solo los comentarios: también es
 * lo que mandó (con sus imágenes), lo que se decidió (pedir cambios, el OK,
 * aprobar) y cada vez que se reabrió. Todo junto, del más nuevo al más viejo.
 * La nota interna del equipo no va nunca: es solo para el equipo y vive en
 * «Historial» (a la agencia el servidor ni se la manda).
 *
 * Solo tipos de entregas.ts: así se prueba sola (actividad.test.ts).
 */

import type { AdjuntoDeComentario, ComentarioDeTarjeta, DetalleEntregas, FaseDetalle, Marca, TipoDecision } from './entregas'

export type Actividad =
  | {
    tipo: 'comentario'; clave: string; fecha: string | null
    /** Quién lo escribió (id) y su nombre, como lo manda el servidor. */
    quien: number | null; nombre: string | null; mio: boolean; texto: string
    /** El id del comentario, a cuál responde y a quiénes menciona, y lo
     *  adjuntado (01/12/2026: responder, mencionar con @ y adjuntar). */
    id: string; respuestaA: string | null; menciones: number[]; adjuntos: AdjuntoDeComentario[]
  }
  | {
    tipo: 'envio'; clave: string; fecha: string | null; quien: number | null; versionId: string
    /** Lo que escribió quien lo mandó. */
    nota: string | null
    /** Las imágenes que siguen guardadas (las vencidas no). */
    imagenes: string[]
    /** Cuántas imágenes trajo (también las vencidas). */
    cuantas: number
    link: string | null
    /** El nombre del ZIP, si vino uno. */
    zip: string | null
  }
  | {
    tipo: 'decision'; clave: string; fecha: string | null
    /** Quién decidió (el respaldo, si decidió por otro). */
    quien: number | null; versionId: string
    decision: TipoDecision
    comentario: string | null
    /** Las marcas que puso sobre la imagen al pedir cambios. */
    marcas: number
    /** Esas marcas, por su número, con lo que dicen y en qué imagen están
     *  (H-184, 22/12/2026: la actividad decía solo «1 marca en la imagen» y
     *  el texto no aparecía en ningún lado). */
    marcasPedidas: MarcaDeLaDecision[]
  }
  | { tipo: 'reapertura'; clave: string; fecha: string | null; quien: number | null; motivo: string }

/**
 * Todo lo que pasó en la tarjeta, del más nuevo al más viejo: los
 * comentarios, cada envío, cada decisión y cada reapertura. Si dos cosas
 * tienen la misma fecha, arriba la que pasó después (la decisión sobre el
 * envío que decide); lo que no tiene fecha (datos viejos), al final. Las
 * decisiones «aprobada con cambios» de antes del 19/11/2026 se leen como
 * aprobadas. Pura.
 */
export function actividadDeLaTarjeta(
  fases: readonly FaseDetalle[], comentarios: readonly ComentarioDeTarjeta[] = [],
): Actividad[] {
  const todo: { a: Actividad; orden: number }[] = []
  const sumar = (a: Actividad) => todo.push({ a, orden: todo.length })

  for (const f of [...fases].sort((a, b) => a.orden - b.orden)) {
    if ((f.motivo ?? '').trim() !== '') {
      sumar({ tipo: 'reapertura', clave: `reabierta-${f.id}`, fecha: f.abiertaEl ?? null, quien: f.abiertaPor ?? null, motivo: (f.motivo ?? '').trim() })
    }
    for (const v of [...f.versiones].sort((a, b) => a.ronda - b.ronda)) {
      sumar({
        tipo: 'envio', clave: `envio-${v.id}`, fecha: v.fecha, quien: v.subidaPor, versionId: v.id,
        nota: (v.comentario ?? '').trim() || null,
        imagenes: v.imagenes.filter(i => !i.purgada).map(i => i.id),
        cuantas: v.imagenes.length,
        link: v.link, zip: v.zip?.nombre ?? null,
      })
      v.decisiones.forEach((d, i) => {
        const decision: TipoDecision = d.decision === 'cambios' || d.decision === 'avanzar' ? d.decision : 'aprobada'
        const quien = d.decididoPor ?? d.aprobador
        // Las marcas de quien pidió los cambios; si las marcas no dicen de
        // quién son (datos viejos), todas las del envío.
        const suyas = v.marcas.filter(m => m.autor != null && m.autor === quien)
        const deEsta = decision !== 'cambios' ? []
          : suyas.length > 0 ? suyas : v.marcas.every(m => m.autor == null) ? v.marcas : []
        const imagenes = ordenDeLasImagenes(v.imagenes)
        sumar({
          tipo: 'decision', clave: `decision-${v.id}-${i}`, fecha: d.fecha, quien, versionId: v.id, decision,
          comentario: (d.comentario ?? '').trim() || null, marcas: deEsta.length,
          marcasPedidas: [...deEsta].sort((a, b) => a.numero - b.numero)
            .map(m => ({ ...marcaPedida(m, imagenes), imagenId: m.imagenId })),
        })
      })
    }
  }
  for (const c of comentarios) {
    sumar({
      tipo: 'comentario', clave: `comentario-${c.id}`, fecha: c.fecha, quien: c.autor, nombre: c.autorNombre, mio: c.mio,
      texto: c.texto, id: c.id, respuestaA: c.respuestaA ?? null, menciones: c.menciones ?? [], adjuntos: c.adjuntos ?? [],
    })
  }

  const cuando = (fecha: string | null) => {
    const t = fecha ? Date.parse(fecha) : NaN
    return Number.isNaN(t) ? -Infinity : t
  }
  return todo
    .sort((x, y) => (cuando(y.a.fecha) - cuando(x.a.fecha)) || (y.orden - x.orden))
    .map(x => x.a)
}

/** Una marca de lo que pidieron cambiar: su número (el del pin rojo), lo que
 *  dice y en qué imagen está (1, 2…), solo si el envío trajo más de una. */
export type MarcaPedida = { id: string; numero: number; texto: string; imagen: number | null }

/** Una marca de un pedido de cambios en la actividad: además, el id de su
 *  imagen, para abrir el envío justo en esa (H-184: abría la imagen 1). */
export type MarcaDeLaDecision = MarcaPedida & { imagenId: string }

/** Los ids de las imágenes de un envío, en su orden (el de la tira). */
function ordenDeLasImagenes(imagenes: readonly { id: string; orden: number }[]): string[] {
  return [...imagenes].sort((a, b) => a.orden - b.orden).map(i => i.id)
}

/** Una marca para mostrar: en qué imagen está, por el orden del envío; con
 *  una sola imagen, no se dice. */
function marcaPedida(m: Pick<Marca, 'id' | 'numero' | 'texto' | 'imagenId'>, imagenes: readonly string[]): MarcaPedida {
  return {
    id: m.id, numero: m.numero, texto: m.texto,
    imagen: imagenes.length > 1 && imagenes.includes(m.imagenId) ? imagenes.indexOf(m.imagenId) + 1 : null,
  }
}

/**
 * «Lo que te pidieron cambiar» (H-037 y H-123): lo escrito al pedir cambios y
 * las marcas del último envío de la fase en curso, para quien tiene que
 * volver a mandar. Lo usan la ficha de la tarjeta (arriba de todo, 07/12/2026:
 * antes la agencia tenía que bajar hasta el historial) y «Volver a mandar».
 * Null si la tarjeta no volvió con cambios o si no dejaron nada escrito ni
 * marcado. Pura.
 */
export function loQueTePidieronCambiar(
  detalle: Pick<DetalleEntregas, 'resumen' | 'fases'>,
): { comentarios: string[]; marcas: MarcaPedida[] } | null {
  if (detalle.resumen.momento !== 'cambios') return null
  const fase = detalle.fases.find(f => f.id === detalle.resumen.faseActual)
  const volvio = fase?.versiones[fase.versiones.length - 1]
  if (!volvio) return null
  const comentarios = volvio.decisiones
    .filter(d => d.decision === 'cambios')
    .map(d => (d.comentario ?? '').trim())
    .filter(c => c !== '')
  // En qué imagen está cada marca, por el orden del envío; con una sola, no se dice.
  const imagenes = ordenDeLasImagenes(volvio.imagenes)
  const marcas = volvio.marcas.map(m => marcaPedida(m, imagenes))
  return comentarios.length > 0 || marcas.length > 0 ? { comentarios, marcas } : null
}

/** Lo que hizo cada uno, en minúscula para ir después del nombre:
 *  «Pedro Publicis mandó a aprobar», «Lucía pidió cambios». */
export const LO_QUE_HIZO: Record<Exclude<Actividad['tipo'], 'comentario'> | TipoDecision, string> = {
  envio: 'mandó a aprobar',
  decision: 'decidió',
  reapertura: 'la reabrió',
  cambios: 'pidió cambios',
  avanzar: 'dio el OK para avanzar',
  aprobada: 'aprobó',
}

/** El círculo de quien habla: «Pedro Publicis» → «PP»; «Lucía» → «L»; sin
 *  nombre, «?». Las de la primera y la última palabra, como Trello. Pura. */
export function inicialesDe(nombre: string | null | undefined): string {
  // Letras del castellano y del portugués (la pantalla compila para ES2017:
  // sin \p{L}).
  const letra = /[A-Za-zÀ-ÖØ-öø-ÿ]/
  const palabras = (nombre ?? '').trim().split(/\s+/).filter(p => letra.test(p))
  if (palabras.length === 0) return '?'
  const primera = (p: string) => (p.match(letra)?.[0] ?? '').toLocaleUpperCase('es')
  return palabras.length === 1 ? primera(palabras[0]) : `${primera(palabras[0])}${primera(palabras[palabras.length - 1])}`
}
