// ---------------------------------------------------------------------------
// La IA revisa la pieza antes que el aprobador.
//
// Pedido de Ivan (idea 5): "IA que revisa la pieza antes que vos: ortografía,
// logo de otro mundo, falta del legal, QR roto". La revisión la hace el
// servidor en segundo plano después de cada entrega
// (backend/app/services/revision_ia.py), y quién la ve también lo decide el
// servidor: los aprobadores y quien gestiona, nunca quien entrega.
//
// Acá está cómo se muestra. Es una ayuda para el aprobador, no una decisión:
// después de entregar, a la agencia le llega solo lo que el aprobador
// convierta en una marca suya. Antes de entregar, la agencia ve lo mismo que
// encontró la IA en su control previo (24/11/2026, ver control-previo.ts).
//
// Desde el 19/11/2026 dice además, de cada marca de la ronda anterior, si en
// la pieza nueva se ve hecho (Ivan: "debería de hacerlo"): va al lado de cada
// marca, en «Lo que se pidió en la ronda N» del Revisor (`cambiosPorMarca`).
//
// Y desde el 21/11/2026, lo que se pidió sin marcas (los puntos del pedido
// inicial, o lo escrito en el comentario al pedir cambios), con el mismo
// diseño que el aviso de la agencia antes de mandar (`puntosParaMostrar`): si
// entregó las imágenes que controló, es lo mismo que vio ella. Ivan, con su
// prueba de Publicis: "estaría bueno que se reconozcan los mismos".
// ---------------------------------------------------------------------------

import { ETIQUETA_DEL_VEREDICTO, enOrden, type CambioControlado } from './control-previo'

export type TipoObservacionIA = 'ortografia' | 'marca' | 'legal' | 'precio_vigencia' | 'codigo' | 'otro'

/** De dónde salió lo que miró la IA (19/11/2026): una imagen subida en la
 *  entrega, un archivo del ZIP o lo que había detrás del link. */
export type OrigenIA = 'subida' | 'zip' | 'link'

export type ObservacionIA = {
  id: string
  tipo: TipoObservacionIA
  texto: string
  gravedad: 'importante' | 'a_revisar'
  /** Dónde está, si la IA lo pudo ubicar: la imagen y el punto (0 a 1), como una marca. */
  imagenId: string | null
  x: number | null
  y: number | null
  /** De qué archivo es, si salió del ZIP o del link (19/11/2026). Esos
   *  archivos no se guardan: la observación no trae imagenId ni lugar. Las
   *  observaciones de antes no traen estos campos. */
  archivo?: string | null
  pagina?: number | null
  origen?: OrigenIA | null
  /** 'nueva'; 'descartada'; o 'marca' (alguien la convirtió en marca al decidir). */
  estado: 'nueva' | 'descartada' | 'marca'
  /** El número de la marca, si es 'marca'. */
  numero: number | null
  por: number | null
  porNombre: string | null
}

/** 'pendiente': la IA la está mirando. 'lista': terminó (aunque no haya
 *  encontrado nada). 'nada': no se revisó o falló: no se muestra nada. */
export type RevisionIA = {
  estado: 'pendiente' | 'lista' | 'nada'
  observaciones: ObservacionIA[]
  /** Lo que miró además de las imágenes subidas: archivos del ZIP o del link
   *  (`paginas`: cuántas páginas de un PDF). Vacío si no hubo. */
  revisados?: MaterialRevisado[]
  /** Lo que no pudo abrir, con el porqué (un link vencido o con contraseña, un ZIP roto…). */
  noSePudoAbrir?: string[]
  /** Lo que venía en el ZIP sin ser imagen ni PDF (un PSD, una fuente). */
  ignorados?: string[]
  /** Si se ve hecho lo que pedía cada marca de la ronda anterior (19/11/2026).
   *  Vacío si no había marcas que controlar, si la IA no llegó a mirar y en
   *  las revisiones de antes. */
  cambiosPedidos?: CambioPedidoIA[]
  /** Lo que se pidió sin marcas y lo que vio la IA de cada cosa (21/11/2026).
   *  null si no hay (se controlaron marcas, o nada) y en las revisiones de
   *  antes. */
  puntosPedidos?: PuntosPedidosIA | null
  /** Todo lo de arriba en UNA lista, en el orden de lectura (26/11/2026). Llega
   *  de afuera: se lee con leerHallazgos (para-revisar.ts). Un servidor de
   *  antes no la manda. */
  hallazgos?: unknown
}

/** En la primera ronda de una fase, los puntos del pedido inicial
 *  (`inicial`); en una que vuelve después de cambios pedidos solo con texto,
 *  cada pedido del comentario. Cada uno como lo vio la agencia antes de
 *  mandar: lo pedido, el veredicto y lo que vio la IA. */
export type PuntosPedidosIA = { inicial: boolean; puntos: CambioControlado[] }

export type MaterialRevisado = { nombre: string; origen: OrigenIA; paginas: number | null }

/** Lo que dice la IA de una marca de la ronda anterior: si en la pieza nueva
 *  se ve hecho, si falta o si no se puede saber mirando las imágenes. */
export type VeredictoIA = 'hecho' | 'falta' | 'dudoso'

export type CambioPedidoIA = {
  /** La marca de la ronda anterior (la de «Lo que se pidió en la ronda N»). */
  marcaId: string
  numero: number
  veredicto: VeredictoIA
  /** Una frase corta: «Ahora dice "Válido", con tilde.» */
  nota: string
}

/** Cómo se muestra al lado de cada marca: con las mismas tres palabras que el
 *  resto de los controles (26/11/2026; ver ESTADO_DEL_VEREDICTO en
 *  control-previo.ts). Hasta ese día decía «IA: hecho», «IA: falta» e «IA:
 *  dudoso»: otro vocabulario para lo mismo. Que son sugerencias de la IA lo
 *  dice una sola vez el pie de la lista. */
export const VEREDICTO_IA: Record<VeredictoIA, string> = ETIQUETA_DEL_VEREDICTO

export const TIPO_OBSERVACION: Record<TipoObservacionIA, string> = {
  ortografia: 'Ortografía',
  marca: 'Marca o mundo',
  legal: 'Legales',
  precio_vigencia: 'Precio o vigencia',
  codigo: 'QR o código',
  otro: 'Otro',
}

/** "La IA encontró 3 cosas para mirar". Cuenta todas, también las que ya se
 *  descartaron o se hicieron marca: el título no cambia mientras se trabaja.
 *  `conCambiosPedidos`: si además dijo algo de las marcas de la ronda
 *  anterior. Sin observaciones decía «no encontró nada para marcar» mientras
 *  al lado de una marca decía «IA: falta»: ahí dice «nada nuevo» (revisión
 *  del 19/11/2026). */
export function tituloRevisionIA(observaciones: ObservacionIA[], conCambiosPedidos = false): string {
  const n = observaciones.length
  if (n === 0) return conCambiosPedidos ? 'La IA no encontró nada nuevo para marcar' : 'La IA no encontró nada para marcar'
  return n === 1 ? 'La IA encontró 1 cosa para mirar' : `La IA encontró ${n} cosas para mirar`
}

/** Las que siguen abiertas primero (las importantes antes), después las que
 *  ya son marca y al final las descartadas. Dentro de cada grupo, en el orden
 *  en que las dio la IA. */
/**
 * Junta las observaciones que dicen lo mismo (mismo tipo, gravedad y texto)
 * en distintas imágenes (25/11/2026, Ivan: "¿se repiten?"). La IA mira cada
 * imagen por separado y repetía lo mismo una vez por imagen («Dice "Del 2 al
 * 4 de diciembre"…» en la 1 y en la 2). Solo junta las que `juntable` deja
 * (las que siguen abiertas): una ya marcada o descartada va sola. Cada grupo
 * queda donde estaba la primera.
 */
export function agruparIguales<T extends { tipo: string; texto: string; gravedad: string }>(
  lista: T[], juntable: (o: T) => boolean = () => true,
): T[][] {
  const clave = (o: T) => `${o.tipo}|${o.gravedad}|${o.texto.replace(/\s+/g, ' ').trim().toLowerCase()}`
  const grupos: T[][] = []
  const porClave = new Map<string, T[]>()
  for (const o of lista) {
    if (!juntable(o)) { grupos.push([o]); continue }
    const k = clave(o)
    const grupo = porClave.get(k)
    if (grupo) grupo.push(o)
    else { const nuevo = [o]; porClave.set(k, nuevo); grupos.push(nuevo) }
  }
  return grupos
}

/** «la imagen 2», «las imágenes 1 y 2», «las imágenes 1, 2 y 3». */
export function textoDeImagenes(numeros: number[]): string {
  const n = [...new Set(numeros)].sort((a, b) => a - b)
  if (n.length === 0) return ''
  if (n.length === 1) return `la imagen ${n[0]}`
  return `las imágenes ${n.slice(0, -1).join(', ')} y ${n[n.length - 1]}`
}

export function ordenarObservaciones(observaciones: ObservacionIA[]): ObservacionIA[] {
  const peso = (o: ObservacionIA) =>
    o.estado === 'descartada' ? 3 : o.estado === 'marca' ? 2 : o.gravedad === 'importante' ? 0 : 1
  return observaciones
    .map((o, i) => ({ o, i }))
    .sort((a, b) => peso(a.o) - peso(b.o) || a.i - b.i)
    .map(x => x.o)
}

/** El archivo de una observación del ZIP o del link: «feed.jpg» o «folleto.pdf», página 2.
 *  null si es de una imagen subida (esas van por su número). */
export function archivoDe(o: Pick<ObservacionIA, 'archivo' | 'pagina' | 'origen'>): string | null {
  if (!o.archivo || (o.origen !== 'zip' && o.origen !== 'link')) return null
  return o.pagina ? `«${o.archivo}», página ${o.pagina}` : `«${o.archivo}»`
}

/** "«feed.jpg», «folleto.pdf» (3 páginas) y 2 más": lo que miró además de las imágenes subidas. */
export function textoRevisados(revisados: MaterialRevisado[], cuantos = 4): string {
  const uno = (m: MaterialRevisado) => (m.paginas && m.paginas > 1 ? `«${m.nombre}» (${m.paginas} páginas)` : `«${m.nombre}»`)
  const vistos = revisados.slice(0, cuantos).map(uno)
  const resto = revisados.length - vistos.length
  if (resto > 0) return `${vistos.join(', ')} y ${resto} más`
  if (vistos.length <= 1) return vistos.join('')
  return `${vistos.slice(0, -1).join(', ')} y ${vistos[vistos.length - 1]}`
}

/** Si la IA dijo dónde está: tiene imagen de esta versión y un punto. */
export function tieneLugar(o: ObservacionIA, imagenes: { id: string }[]): boolean {
  return o.x != null && o.y != null && imagenes.some(i => i.id === o.imagenId)
}

/**
 * La marca que sale de una observación ("Hacer marca"): en el punto que dijo
 * la IA y con su texto, que el aprobador puede corregir antes de mandar. Si
 * la IA no la pudo ubicar (por ejemplo, "faltan los legales"), va en el
 * medio de su imagen (o de la que se está mirando): el aprobador la puede
 * borrar y tocar donde va. Si es de un archivo del ZIP o del link (que no
 * se ve acá), el texto arranca con el archivo, para que la agencia sepa en
 * cuál es.
 */
export function marcaDesdeObservacion(
  o: ObservacionIA, imagenes: { id: string }[], activa: string,
): { imagenId: string; x: number; y: number; texto: string } {
  if (tieneLugar(o, imagenes)) return { imagenId: o.imagenId as string, x: o.x as number, y: o.y as number, texto: o.texto }
  const imagenId = imagenes.some(i => i.id === o.imagenId) ? (o.imagenId as string) : activa
  return { imagenId, x: 0.5, y: 0.5, texto: textoConArchivo(o) }
}

/** El texto de la observación, con el archivo adelante si es del ZIP o del link. */
export function textoConArchivo(o: ObservacionIA): string {
  const archivo = archivoDe(o)
  return archivo ? `En ${archivo}: ${o.texto}` : o.texto
}

/**
 * Lo que dijo la IA de cada marca de la ronda anterior, por id de marca, para
 * ponerlo al lado de cada una (19/11/2026). Solo con la revisión lista:
 * mientras la IA mira, o si no se pudo, no se muestra nada. Lo que no tenga
 * la forma esperada (un veredicto que no existe) no se muestra; si una marca
 * viene dos veces, vale la primera.
 */
export function cambiosPorMarca(revision: RevisionIA | null | undefined): Map<string, CambioPedidoIA> {
  const porMarca = new Map<string, CambioPedidoIA>()
  if (!revision || revision.estado !== 'lista') return porMarca
  for (const c of revision.cambiosPedidos ?? []) {
    if (!c || typeof c.marcaId !== 'string' || !Object.prototype.hasOwnProperty.call(VEREDICTO_IA, c.veredicto)) continue
    if (!porMarca.has(c.marcaId)) porMarca.set(c.marcaId, c)
  }
  return porMarca
}

/**
 * Lo que se pidió sin marcas y lo que vio la IA de cada cosa, para la caja
 * «Lo que se pidió» del Revisor (21/11/2026): en el orden del aviso de la
 * agencia (lo que falta, lo que no se ve claro y al final lo hecho). Solo con
 * la revisión lista. Lo que no tenga la forma esperada no se muestra; null si
 * no queda nada. Pura.
 */
export function puntosParaMostrar(revision: RevisionIA | null | undefined): PuntosPedidosIA | null {
  if (!revision || revision.estado !== 'lista' || !revision.puntosPedidos) return null
  const crudos: unknown = revision.puntosPedidos.puntos
  if (!Array.isArray(crudos)) return null
  const puntos = crudos.filter((c): c is CambioControlado =>
    !!c && typeof c === 'object' && typeof c.numero === 'number' && typeof c.texto === 'string' && c.texto.trim() !== ''
    && typeof c.nota === 'string' && Object.prototype.hasOwnProperty.call(ETIQUETA_DEL_VEREDICTO, c.veredicto))
  return puntos.length ? { inicial: revision.puntosPedidos.inicial === true, puntos: enOrden(puntos) } : null
}
