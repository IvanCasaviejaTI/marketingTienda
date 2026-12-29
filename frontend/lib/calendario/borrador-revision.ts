// ---------------------------------------------------------------------------
// Lo que quien revisa marcó y escribió sin mandar, guardado en el navegador
// (H-095, 26/11/2026; Martina, 22/12/2026: «recargué la revisión con una
// marca y una nota escritas y se perdieron sin aviso»). Pasaba con cualquier
// recarga, y sobre todo cuando la agencia volvía a mandar mientras se
// revisaba: el servidor no deja decidir sobre lo viejo y pedía «recargá»,
// que borraba las marcas.
//
// Como el borrador de la entrega (borrador.ts): de una persona y una
// tarjeta, solo en este navegador, dura un día y se borra al decidir, al
// descartar y al cerrar sesión. Si al volver el envío es el mismo, vuelve
// todo tal cual; si la agencia mandó otro, se ofrece traer las marcas al
// envío nuevo (cada una a la imagen del mismo lugar). Acá las reglas, puras;
// el guardado está en components/calendario/entregas/borradores.ts.
// ---------------------------------------------------------------------------

import { VIDA_DEL_BORRADOR_MS } from './borrador'

/** Una marca puesta y sin mandar: dónde (imagen y punto, de 0 a 1) y qué
 *  dice. `observacionIA` y `desde`: si salió de un renglón de «Para
 *  revisar» (solo valen en el mismo envío). */
export type MarcaSinMandar = {
  imagenId: string; x: number; y: number; texto: string
  observacionIA?: string; desde?: string
}

export type BorradorDeRevision = {
  /** El envío que se estaba revisando. */
  versionId: string
  /** Cuándo se guardó (ms). */
  guardado: number
  marcas: MarcaSinMandar[]
  comentario: string
  notaInterna: string
}

/** Lo que se le devuelve a la revisión. `deOtroEnvio`: lo guardado era de
 *  un envío anterior (se ofrece, no se pone solo). */
export type RevisionRecuperada = {
  deOtroEnvio: boolean
  marcas: MarcaSinMandar[]
  comentario: string
  notaInterna: string
}

type ImagenDelEnvio = { id: string; orden: number; purgada?: boolean }

/** De una persona y una tarjeta, y distinta de la del borrador de la entrega
 *  (`usuario:tarea`), que vive en la misma tabla. */
export function claveDeRevision(usuarioId: number, tareaId: string): string {
  return `revision:${usuarioId}:${tareaId}`
}

const fraccion = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1
const texto = (v: unknown): string => (typeof v === 'string' ? v : '')

/** Lo que se guarda de la revisión, o null si no hay nada que valga la pena
 *  devolver (ni marcas ni nada escrito). */
export function armarBorradorDeRevision(
  cargado: { versionId: string; marcas: readonly MarcaSinMandar[]; comentario: string; notaInterna: string },
  ahora: number,
): BorradorDeRevision | null {
  const marcas = cargado.marcas.map(({ imagenId, x, y, texto: t, observacionIA, desde }) => ({
    imagenId, x, y, texto: t, ...(observacionIA ? { observacionIA } : {}), ...(desde ? { desde } : {}),
  }))
  if (marcas.length === 0 && !cargado.comentario.trim() && !cargado.notaInterna.trim()) return null
  return { versionId: cargado.versionId, guardado: ahora, marcas, comentario: cargado.comentario, notaInterna: cargado.notaInterna }
}

/** Lo guardado, como llega del navegador (`unknown`: lo pudo dejar otra
 *  versión de la pantalla). Las marcas a medias se descartan. Null si no
 *  tiene la forma de un borrador de revisión. Pura. */
export function leerBorradorDeRevision(crudo: unknown): BorradorDeRevision | null {
  if (!crudo || typeof crudo !== 'object') return null
  const b = crudo as Record<string, unknown>
  if (typeof b.versionId !== 'string' || !b.versionId || typeof b.guardado !== 'number' || !Array.isArray(b.marcas)) return null
  const marcas: MarcaSinMandar[] = []
  for (const c of b.marcas) {
    if (!c || typeof c !== 'object') continue
    const m = c as Record<string, unknown>
    if (typeof m.imagenId !== 'string' || !m.imagenId || !fraccion(m.x) || !fraccion(m.y) || typeof m.texto !== 'string') continue
    marcas.push({
      imagenId: m.imagenId, x: m.x, y: m.y, texto: m.texto,
      ...(typeof m.observacionIA === 'string' && m.observacionIA ? { observacionIA: m.observacionIA } : {}),
      ...(typeof m.desde === 'string' && m.desde ? { desde: m.desde } : {}),
    })
  }
  return { versionId: b.versionId, guardado: b.guardado, marcas, comentario: texto(b.comentario), notaInterna: texto(b.notaInterna) }
}

/**
 * Lo guardado, para el envío que se abre a revisar. Null si es de hace un
 * día o más (o «del futuro»: la hora de la compu cambió) o si no quedó nada.
 *
 * - Del mismo envío: todo tal cual.
 * - De otro envío de la tarjeta (la agencia volvió a mandar mientras se
 *   revisaba): cada marca va a la imagen del mismo lugar en el envío nuevo
 *   (la de su `orden`); si no hay, a la primera. Si el envío nuevo no tiene
 *   imágenes (vino solo un link), las marcas pasan al comentario, una por
 *   renglón: no hay dónde ponerlas y así no se pierden. Lo que las ataba a un
 *   renglón de «Para revisar» se suelta: era de aquel envío. Pura.
 */
export function revisionParaElEnvio(
  b: BorradorDeRevision,
  version: { id: string; imagenes: readonly ImagenDelEnvio[] },
  envios: readonly { id: string; imagenes: readonly ImagenDelEnvio[] }[],
  ahora: number,
): RevisionRecuperada | null {
  const edad = ahora - b.guardado
  if (edad < 0 || edad >= VIDA_DEL_BORRADOR_MS) return null
  if (b.versionId === version.id) {
    return { deOtroEnvio: false, marcas: b.marcas.map(m => ({ ...m })), comentario: b.comentario, notaInterna: b.notaInterna }
  }
  const vivas = version.imagenes.filter(i => !i.purgada)
  const ordenEnElViejo = new Map((envios.find(e => e.id === b.versionId)?.imagenes ?? []).map(i => [i.id, i.orden]))
  const conTexto = b.marcas.filter(m => m.texto.trim())
  let comentario = b.comentario
  let marcas: MarcaSinMandar[] = []
  if (vivas.length === 0) {
    const renglones = conTexto.map(m => `- ${m.texto.trim()}`)
    if (renglones.length > 0) comentario = [comentario.trimEnd(), ...renglones].filter(Boolean).join('\n')
  } else {
    marcas = conTexto.map(m => {
      const orden = ordenEnElViejo.get(m.imagenId)
      const imagen = vivas.find(i => i.orden === orden) ?? vivas[0]
      return { imagenId: imagen.id, x: m.x, y: m.y, texto: m.texto }
    })
  }
  if (marcas.length === 0 && !comentario.trim() && !b.notaInterna.trim()) return null
  return { deOtroEnvio: true, marcas, comentario, notaInterna: b.notaInterna }
}

/** Qué quedó sin mandar, en pocas palabras: «2 marcas y el comentario para
 *  quien la hace», «la nota interna». Pura. */
export function resumenDeLoGuardado(r: Pick<RevisionRecuperada, 'marcas' | 'comentario' | 'notaInterna'>): string {
  const partes: string[] = []
  if (r.marcas.length > 0) partes.push(r.marcas.length === 1 ? '1 marca' : `${r.marcas.length} marcas`)
  if (r.comentario.trim()) partes.push('el comentario para quien la hace')
  if (r.notaInterna.trim()) partes.push('la nota interna')
  if (partes.length <= 1) return partes[0] ?? ''
  return `${partes.slice(0, -1).join(', ')} y ${partes[partes.length - 1]}`
}
