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

/** Lo que se dijo de una imagen sin mandar (imagen por imagen, 31/12/2026):
 *  «aprobada», «cambios» o null (la reabrió o la dejó sin revisar), con lo
 *  escrito para ella. Solo vale en el mismo envío. */
export type VeredictoSinMandar = { veredicto: 'aprobada' | 'cambios' | null; comentario: string }
export type VeredictosSinMandar = Record<string, VeredictoSinMandar>

export type BorradorDeRevision = {
  /** El envío que se estaba revisando. */
  versionId: string
  /** Cuándo se guardó (ms). */
  guardado: number
  marcas: MarcaSinMandar[]
  comentario: string
  notaInterna: string
  /** Lo que se fue diciendo de cada imagen (31/12/2026), por archivo. Un
   *  borrador de antes no lo trae: se lee como vacío. */
  veredictos?: VeredictosSinMandar
}

/** Lo que se le devuelve a la revisión. `deOtroEnvio`: lo guardado era de
 *  un envío anterior (se ofrece, no se pone solo). */
export type RevisionRecuperada = {
  deOtroEnvio: boolean
  marcas: MarcaSinMandar[]
  comentario: string
  notaInterna: string
  /** Lo dicho de cada imagen: solo vuelve en el mismo envío (vacío si no). */
  veredictos: VeredictosSinMandar
}

type ImagenDelEnvio = { id: string; orden: number; purgada?: boolean }

/** De una persona y una tarjeta, y distinta de la del borrador de la entrega
 *  (`usuario:tarea`), que vive en la misma tabla. */
export function claveDeRevision(usuarioId: number, tareaId: string): string {
  return `revision:${usuarioId}:${tareaId}`
}

const fraccion = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1
const texto = (v: unknown): string => (typeof v === 'string' ? v : '')
const ID_DE_ARCHIVO = /^[A-Za-z0-9_-]{1,64}$/
// Como lo que acepta el servidor para el comentario de una imagen.
const LARGO_COMENTARIO = 2000

/** Los veredictos guardados, controlados: ids con forma de id, veredicto
 *  conocido y el comentario con su tope. Lo demás se descarta. */
function leerVeredictos(crudo: unknown): VeredictosSinMandar {
  const salida: VeredictosSinMandar = {}
  if (!crudo || typeof crudo !== 'object' || Array.isArray(crudo)) return salida
  for (const [id, v] of Object.entries(crudo as Record<string, unknown>)) {
    if (!ID_DE_ARCHIVO.test(id) || !v || typeof v !== 'object') continue
    const { veredicto, comentario } = v as Record<string, unknown>
    if (veredicto !== 'aprobada' && veredicto !== 'cambios' && veredicto !== null) continue
    salida[id] = { veredicto: veredicto as VeredictoSinMandar['veredicto'], comentario: texto(comentario).slice(0, LARGO_COMENTARIO) }
  }
  return salida
}

/** Lo que se guarda de la revisión, o null si no hay nada que valga la pena
 *  devolver (ni marcas ni nada escrito). */
export function armarBorradorDeRevision(
  cargado: {
    versionId: string; marcas: readonly MarcaSinMandar[]; comentario: string; notaInterna: string
    /** Lo dicho de cada imagen (31/12/2026): solo lo que se tocó. */
    veredictos?: VeredictosSinMandar
  },
  ahora: number,
): BorradorDeRevision | null {
  const marcas = cargado.marcas.map(({ imagenId, x, y, texto: t, observacionIA, desde }) => ({
    imagenId, x, y, texto: t, ...(observacionIA ? { observacionIA } : {}), ...(desde ? { desde } : {}),
  }))
  const veredictos = leerVeredictos(cargado.veredictos)
  const conVeredictos = Object.keys(veredictos).length > 0
  if (marcas.length === 0 && !cargado.comentario.trim() && !cargado.notaInterna.trim() && !conVeredictos) return null
  return {
    versionId: cargado.versionId, guardado: ahora, marcas, comentario: cargado.comentario, notaInterna: cargado.notaInterna,
    ...(conVeredictos ? { veredictos } : {}),
  }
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
  const veredictos = leerVeredictos(b.veredictos)
  return {
    versionId: b.versionId, guardado: b.guardado, marcas, comentario: texto(b.comentario), notaInterna: texto(b.notaInterna),
    ...(Object.keys(veredictos).length > 0 ? { veredictos } : {}),
  }
}

/**
 * Lo guardado, para el envío que se abre a revisar. Null si es de hace un
 * día o más (o «del futuro»: la hora de la compu cambió) o si no quedó nada.
 *
 * - Del mismo envío: todo tal cual, también lo dicho de cada imagen.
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
    return {
      deOtroEnvio: false, marcas: b.marcas.map(m => ({ ...m })), comentario: b.comentario, notaInterna: b.notaInterna,
      veredictos: { ...(b.veredictos ?? {}) },
    }
  }
  // De otro envío, lo dicho de cada imagen no vuelve: era de otros archivos.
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
  return { deOtroEnvio: true, marcas, comentario, notaInterna: b.notaInterna, veredictos: {} }
}

/** Qué quedó sin mandar, en pocas palabras: «2 marcas y el comentario para
 *  quien la hace», «la nota interna». Pura. */
export function resumenDeLoGuardado(
  r: Pick<RevisionRecuperada, 'marcas' | 'comentario' | 'notaInterna'> & { veredictos?: VeredictosSinMandar },
): string {
  const partes: string[] = []
  const imagenes = Object.keys(r.veredictos ?? {}).length
  if (imagenes > 0) partes.push(imagenes === 1 ? 'lo que dijiste de 1 imagen' : `lo que dijiste de ${imagenes} imágenes`)
  if (r.marcas.length > 0) partes.push(r.marcas.length === 1 ? '1 marca' : `${r.marcas.length} marcas`)
  if (r.comentario.trim()) partes.push('el comentario para quien la hace')
  if (r.notaInterna.trim()) partes.push('la nota interna')
  if (partes.length <= 1) return partes[0] ?? ''
  return `${partes.slice(0, -1).join(', ')} y ${partes[partes.length - 1]}`
}
