// ---------------------------------------------------------------------------
// Una sola lista para revisar (26/11/2026).
//
// Ivan (25-26/11/2026): la tarjeta y la corrección estaban «feas y
// entreveradas, con estilos distintos»; lo que hay que arreglar «debería
// darte la IA una vez que vos le ponés revisar tarea, pero no deberían ser
// arreglos que aparezcan en la tarjeta»; y la revisión con IA «mira todo el
// pedido aunque llegó otra parte: tiene que mirar lo que llegó».
//
// El servidor junta todo lo que hay para revisar en UNA lista (`hallazgos`,
// en GET /calendario/versiones/{id}/revision-ia y en el control previo; ver
// revision_ia.hallazgos en el backend), con un solo vocabulario y en el orden
// en que conviene leerla: primero lo que pidió el equipo, después lo de las
// piezas que llegaron y al final lo que encontró la IA. Acá se lee esa lista
// (llega de afuera: `unknown`), se completa con lo que la pantalla ya sabe
// (las marcas del envío anterior, aunque la IA todavía no haya mirado) y, si
// el servidor todavía no la manda (Vercel y Render se publican por separado),
// se arma igual con las claves de antes.
//
// Lo que no vino en el envío no es un renglón para corregir: mandar por
// partes es lo normal (primero el key visual, después las adaptaciones).
// Va aparte, como un dato (`piezasDelEnvio`).
// ---------------------------------------------------------------------------

import type { ControlPrevio, EstadoDeControl, VeredictoIA } from './control-previo'
import type { ArchivoDeVersion, FaseDetalle, ImagenDeVersion, Marca, Version } from './entregas'
import { rotuloDeArchivo } from './nombres'
import { archivoDe, cambiosPorMarca, ordenarObservaciones, puntosParaMostrar, type RevisionIA } from './revision-ia'

/** «corregir»: lo pedido no está, o un error seguro. «revisar»: no se sabe,
 *  o algo para mirar. «bien»: se ve hecho. */
export type NivelDeHallazgo = 'corregir' | 'revisar' | 'bien'
/** De dónde sale: lo que se pidió cambiar en el envío anterior (`cambio`), un
 *  punto del pedido (`pedido`), lo que no vino en el envío (`pieza`), lo del
 *  ZIP o el link que no se pudo abrir (`archivo`) o lo que encontró la IA. */
export type OrigenDeHallazgo = 'pedido' | 'pieza' | 'cambio' | 'archivo' | 'ia'
export type EstadoDeObservacion = 'nueva' | 'descartada' | 'marca'

/** Un renglón de la lista. */
export type Hallazgo = {
  id: string
  /** null: sin veredicto (la IA todavía no miró, o quien revisa no la ve). */
  nivel: NivelDeHallazgo | null
  /** Lo pedido, o lo encontrado. */
  texto: string
  /** Lo que se ve (lo que dijo la IA), o de qué archivo es. */
  nota: string | null
  pieza: string | null
  /** Dónde está: una imagen guardada del envío y el punto (0 a 1). */
  imagenId: string | null
  /** El número de la imagen en el envío (1, 2…), también antes de mandar. */
  imagen: number | null
  x: number | null
  y: number | null
  de: OrigenDeHallazgo
  /** El de la marca o el del punto. */
  numero: number | null
  /** El de la observación de la IA: para «Descartar» y «Marcar». */
  observacionId: string | null
  /** Solo en lo de la IA: si quien aprueba ya la descartó o la hizo marca. */
  estado: EstadoDeObservacion | null
}

const NIVELES: readonly string[] = ['corregir', 'revisar', 'bien']
const ORIGENES: readonly string[] = ['pedido', 'pieza', 'cambio', 'archivo', 'ia']
const ESTADOS: readonly string[] = ['nueva', 'descartada', 'marca']

const NIVEL_DEL_VEREDICTO: Record<VeredictoIA, NivelDeHallazgo> = { falta: 'corregir', dudoso: 'revisar', hecho: 'bien' }

const enUnaLinea = (v: unknown): string => (typeof v === 'string' ? v.replace(/\s+/g, ' ').trim() : '')
const textoONull = (v: unknown): string | null => enUnaLinea(v) || null
const enteroONull = (v: unknown): number | null => (typeof v === 'number' && Number.isInteger(v) ? v : null)
const fraccion = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) && v >= 0 && v <= 1 ? v : null)

/** Un renglón vacío, para armar los de la pantalla con lo mismo de siempre. */
function fila(base: Pick<Hallazgo, 'id' | 'de' | 'texto'> & Partial<Hallazgo>): Hallazgo {
  return {
    nivel: null, nota: null, pieza: null, imagenId: null, imagen: null, x: null, y: null, numero: null,
    observacionId: null, estado: null, ...base,
  }
}

/**
 * La lista que mandó el servidor, como llega (`unknown`). Lo que no tenga la
 * forma esperada se descarta (un id repetido vale la primera vez); un lugar
 * a medias (solo x) no es un lugar. null si el servidor no la mandó: es uno
 * de antes y se usan las claves viejas. Pura.
 */
export function leerHallazgos(crudo: unknown): Hallazgo[] | null {
  if (!Array.isArray(crudo)) return null
  const filas: Hallazgo[] = []
  const vistos = new Set<string>()
  for (const c of crudo) {
    if (!c || typeof c !== 'object') continue
    const h = c as Record<string, unknown>
    const id = enUnaLinea(h.id)
    const texto = enUnaLinea(h.texto)
    if (!id || !texto || vistos.has(id)) continue
    if (typeof h.de !== 'string' || !ORIGENES.includes(h.de) || typeof h.nivel !== 'string' || !NIVELES.includes(h.nivel)) continue
    vistos.add(id)
    const x = fraccion(h.x)
    const y = fraccion(h.y)
    const imagen = enteroONull(h.imagen)
    filas.push({
      id, texto, nivel: h.nivel as NivelDeHallazgo, de: h.de as OrigenDeHallazgo,
      nota: textoONull(h.nota), pieza: textoONull(h.pieza), imagenId: textoONull(h.imagenId),
      imagen: imagen != null && imagen >= 1 ? imagen : null,
      x: x != null && y != null ? x : null, y: x != null && y != null ? y : null,
      numero: enteroONull(h.numero), observacionId: textoONull(h.observacionId),
      estado: typeof h.estado === 'string' && ESTADOS.includes(h.estado) ? h.estado as EstadoDeObservacion : null,
    })
  }
  return filas
}

/** Cómo se ve el estado de un renglón (`Etiqueta`, en ui.tsx), con las tres
 *  palabras de siempre: «Falta», «Revisar» y «Bien». Lo de la IA y lo que no
 *  se pudo abrir va siempre como «Revisar» (26/11/2026, Lucía: es una
 *  sugerencia; lo importante va primero). Sin veredicto, sin etiqueta. Pura. */
export function estadoDeHallazgo(h: Pick<Hallazgo, 'nivel' | 'de'>): EstadoDeControl | null {
  if (h.nivel == null) return null
  if (h.de === 'ia' || h.de === 'archivo') return 'revisar'
  return h.nivel === 'corregir' ? 'falta' : h.nivel
}

/** Si un renglón pide que alguien lo mire: lo que no está «Bien» y, de lo de
 *  la IA, lo que nadie resolvió todavía. Pura. */
export function pideAtencion(h: Pick<Hallazgo, 'nivel' | 'de' | 'estado'>): boolean {
  if (h.nivel === 'bien') return false
  return h.de !== 'ia' || h.estado == null || h.estado === 'nueva'
}

const GRUPO: Record<OrigenDeHallazgo, number> = { cambio: 0, pedido: 1, pieza: 2, archivo: 3, ia: 4 }
const pesoDelNivel = (h: Hallazgo) => (h.nivel === 'corregir' ? 0 : h.nivel === 'bien' ? 2 : 1)
const pesoDelEstado = (h: Hallazgo) => (h.estado === 'descartada' ? 2 : h.estado === 'marca' ? 1 : 0)

/**
 * El orden en que conviene leerla: lo que se pidió cambiar en el envío
 * anterior (las marcas por su número, después lo escrito), lo del pedido (lo
 * que falta primero y lo que está bien al final), lo que no se pudo abrir y
 * lo que encontró la IA (lo abierto primero, lo importante antes, y al final
 * lo que ya se hizo marca o se descartó). Lo demás, como vino. Pura.
 */
export function ordenDeLectura(filas: readonly Hallazgo[]): Hallazgo[] {
  const clave = (h: Hallazgo): number[] => {
    if (h.de === 'cambio') return [h.id.startsWith('comentario-') ? 1 : 0, h.numero ?? Number.MAX_SAFE_INTEGER]
    if (h.de === 'pedido') return [pesoDelNivel(h), h.numero ?? Number.MAX_SAFE_INTEGER]
    if (h.de === 'ia') return [pesoDelEstado(h), h.nivel === 'corregir' ? 0 : 1]
    return [0]
  }
  return filas
    .map((h, i) => ({ h, i, k: clave(h) }))
    .sort((a, b) => {
      const g = GRUPO[a.h.de] - GRUPO[b.h.de]
      if (g) return g
      for (let j = 0; j < Math.max(a.k.length, b.k.length); j++) {
        const d = (a.k[j] ?? 0) - (b.k[j] ?? 0)
        if (d) return d
      }
      return a.i - b.i
    })
    .map(x => x.h)
}

const ORDEN_DE_LOS_ESTADOS: readonly EstadoDeControl[] = ['falta', 'revisar', 'bien']

/**
 * Lo que falta, lo que hay que revisar y lo que está bien, en ese orden y sin
 * mezclar (Ivan, 02/12/2026, mirando el panel: «no podés tener las fallas
 * todas intercaladas con las cosas que están bien (…) juntá lo bueno con lo
 * bueno y lo malo con lo malo»). Hasta ese día la lista iba solo por de dónde
 * sale cada cosa (`ordenDeLectura`), y quedaban «Falta», «Bien», «Revisar».
 *
 * Adentro de cada grupo, el orden que ya traía la lista (no se reordena). El
 * estado es el de `estadoDeHallazgo` (lo de la IA y lo que no se pudo abrir,
 * siempre «revisar»); sin veredicto (una marca de antes mientras la IA mira,
 * o si quien revisa no la ve) también va a «revisar»: igual hay que mirarla.
 * Los grupos vacíos no van. No toca la lista que recibe. Pura.
 */
export function porEstado<T>(
  filas: readonly T[], hallazgo: (f: T) => Pick<Hallazgo, 'nivel' | 'de'>,
): { estado: EstadoDeControl; filas: T[] }[] {
  const grupos: Record<EstadoDeControl, T[]> = { falta: [], revisar: [], bien: [] }
  for (const f of filas) grupos[estadoDeHallazgo(hallazgo(f)) ?? 'revisar'].push(f)
  return ORDEN_DE_LOS_ESTADOS.filter(e => grupos[e].length > 0).map(e => ({ estado: e, filas: grupos[e] }))
}

/** La lista con las claves de antes del 26/11/2026, para un servidor que
 *  todavía no manda `hallazgos`: lo mismo que arma revision_ia.hallazgos. */
function hallazgosDeAntes(revision: RevisionIA, marcasAntes: readonly Marca[]): Hallazgo[] {
  if (revision.estado !== 'lista') return []
  const filas: Hallazgo[] = []
  const porMarca = cambiosPorMarca(revision)
  for (const m of marcasAntes) {
    const c = porMarca.get(m.id)
    if (c) filas.push(fila({ id: m.id, de: 'cambio', texto: m.texto, nivel: NIVEL_DEL_VEREDICTO[c.veredicto], nota: c.nota || null, numero: m.numero }))
  }
  const puntos = puntosParaMostrar(revision)
  for (const p of puntos?.puntos ?? []) {
    filas.push(fila({
      id: `${puntos?.inicial ? 'pedido' : 'comentario'}-${p.numero}`, de: puntos?.inicial ? 'pedido' : 'cambio',
      texto: p.texto, nivel: NIVEL_DEL_VEREDICTO[p.veredicto], nota: p.nota || null, numero: p.numero,
    }))
  }
  ;(revision.noSePudoAbrir ?? []).forEach((t, i) => {
    const texto = enUnaLinea(t)
    if (texto) filas.push(fila({ id: `archivo-${i + 1}`, de: 'archivo', texto, nivel: 'revisar' }))
  })
  for (const o of ordenarObservaciones(revision.observaciones ?? [])) {
    if (!o || typeof o.texto !== 'string' || !o.texto.trim()) continue
    const archivo = archivoDe(o)
    filas.push(fila({
      id: o.id, de: 'ia', texto: enUnaLinea(o.texto), nivel: o.gravedad === 'importante' ? 'corregir' : 'revisar',
      nota: archivo ? `En ${archivo}${o.origen === 'zip' ? ' (del ZIP)' : o.origen === 'link' ? ' (del link)' : ''}.` : null,
      imagenId: o.imagenId, x: o.x, y: o.y, observacionId: o.id, estado: o.estado, numero: o.numero,
    }))
  }
  return filas
}

/**
 * Lo que hay para revisar en un envío, para quien lo aprueba (el Revisor), en
 * el orden de lectura y sin lo de las piezas (eso va aparte, como un dato).
 *
 * Sale de `hallazgos` (o de las claves de antes) y se completa con lo que se
 * pidió en el envío anterior: cada marca está siempre, con lo que vio la IA si
 * ya miró (si no, sin etiqueta: igual hay que mirarla); y si la IA no terminó
 * de mirar (o quien revisa no la ve), también lo que se escribió al pedir los
 * cambios. Pura.
 */
export function listaParaElRevisor(
  revision: RevisionIA | null | undefined,
  antes: { marcas: readonly Marca[]; comentarios: readonly string[] },
): Hallazgo[] {
  const base = (revision ? leerHallazgos(revision.hallazgos) ?? hallazgosDeAntes(revision, antes.marcas) : [])
    .filter(h => h.de !== 'pieza')
  const ids = new Set(base.map(h => h.id))
  const filas = [...base]
  for (const m of antes.marcas) {
    if (!ids.has(m.id) && m.texto.trim()) filas.push(fila({ id: m.id, de: 'cambio', texto: enUnaLinea(m.texto), numero: m.numero }))
  }
  if (revision?.estado !== 'lista') {
    antes.comentarios.forEach((c, i) => {
      const texto = enUnaLinea(c)
      if (texto) filas.push(fila({ id: `comentario-antes-${i + 1}`, de: 'cambio', texto }))
    })
  }
  return ordenDeLectura(filas)
}

/** La lista con las claves de antes, para el control previo de un servidor
 *  que todavía no manda `hallazgos`. */
function hallazgosDelControlDeAntes(control: ControlPrevio): Hallazgo[] {
  const filas: Hallazgo[] = []
  for (const c of control.cambios ?? []) {
    if (!c || typeof c.texto !== 'string' || !c.texto.trim() || !Object.prototype.hasOwnProperty.call(NIVEL_DEL_VEREDICTO, c.veredicto)) continue
    filas.push(fila({
      id: `${control.inicial ? 'pedido' : 'cambio'}-${c.numero}`, de: control.inicial ? 'pedido' : 'cambio',
      texto: enUnaLinea(c.texto), nivel: NIVEL_DEL_VEREDICTO[c.veredicto], nota: c.nota || null, numero: c.numero,
    }))
  }
  ;(control.observaciones ?? []).forEach((o, i) => {
    if (!o || typeof o.texto !== 'string' || !o.texto.trim()) return
    const id = o.id ?? `ia-${i + 1}`
    filas.push(fila({
      id, de: 'ia', texto: enUnaLinea(o.texto), nivel: o.gravedad === 'importante' ? 'corregir' : 'revisar',
      imagen: o.imagen, x: o.x, y: o.y, observacionId: o.id, estado: 'nueva',
    }))
  })
  return filas
}

/**
 * Lo que se le muestra a quien manda, antes de mandar (el control previo):
 * los mismos renglones que va a ver quien aprueba, pero solo lo que pide que
 * lo mire (lo que está bien no frena nada) y sin lo de las piezas, que la
 * pantalla mide sola y no es un error. Vacío: no hay nada que avisar. Pura.
 */
export function listaParaQuienManda(control: ControlPrevio | null | undefined): Hallazgo[] {
  if (!control || control.estado !== 'listo') return []
  const base = leerHallazgos(control.hallazgos) ?? hallazgosDelControlDeAntes(control)
  return ordenDeLectura(base.filter(h => h.de !== 'pieza' && pideAtencion(h)))
}

/** Lo que no vino en un envío: un dato, no una alarma. `todas`: se midió y
 *  vinieron todas las piezas del pedido. */
export type PiezasDelEnvio = { todas: true } | { todas: false; faltan: string[]; porQue: string | null }

/**
 * Lo que no vino en un envío, como dato (26/11/2026: hasta ese día, «Faltan 6
 * piezas del pedido» en un recuadro rojo apenas se abría la tarjeta). Null si
 * no se sabe: no se pudo medir (un ZIP con un PDF, solo un link) o es de antes
 * del 21/11/2026, o el pedido no tiene piezas. Pura.
 */
export function piezasDelEnvio(
  faltan: readonly string[] | null | undefined, porQue: string | null | undefined, piezasPedidas: number,
): PiezasDelEnvio | null {
  if (faltan == null) return null
  const nombres = [...new Set(faltan.map(enUnaLinea).filter(Boolean))]
  if (nombres.length === 0) return piezasPedidas > 0 ? { todas: true } : null
  return { todas: false, faltan: nombres, porQue: enUnaLinea(porQue) || null }
}

/** Lo que no vino en un envío, mirando toda la fase: `faltan`, lo que no llegó
 *  en ningún envío (para la pregunta antes de aprobar); `vinieronAntes`, lo
 *  que no está en este pero ya había llegado antes. */
export type FaltanEnLaFase = { faltan: string[]; vinieronAntes: string[] }

/**
 * Lo que falta del pedido mirando los envíos anteriores de la misma fase, no
 * solo este (H-142, 18/12/2026: la agencia mandó los Header y después el
 * Carrito, y «Aprobar y terminar» preguntaba «Faltan 2 piezas: Header (web),
 * Header (mobile)», que ya estaban). Null si no se sabe qué faltó en este
 * envío (`faltan` sin medir): como hasta hoy, no se pregunta.
 *
 * Cuentan los mismos envíos que `versionConLoPedido`: de la misma fase, de
 * antes y sin los que la agencia reemplazó antes de que los revisaran. Una
 * pieza «vino» en uno de ellos si ese envío se midió (`faltan` no null), no
 * está entre sus faltantes y no le quedó una marca pendiente encima. Una marca
 * queda pendiente si nadie la tildó como corregida, o si el envío en el que
 * la tildaron tampoco trajo esa pieza (o no se midió). Si a ese envío le
 * pidieron cambios con marcas y no se sabe de qué pieza es la imagen marcada
 * (los envíos de antes del 02/12/2026 no tienen `archivos`), el envío no
 * cuenta: es mejor preguntar de más que aprobar algo que falta. Tampoco
 * cuenta si le pidieron cambios solo con un comentario, sin marcas: no se
 * sabe de qué pieza habla. Lo que lee el
 * servidor (la IA y reglas.vinieron_todas) sigue mirando el envío solo. Pura.
 */
export function faltanEnLaFase(fases: readonly FaseDetalle[], version: Version): FaltanEnLaFase | null {
  if (version.faltan == null) return null
  const faltan = [...new Set(version.faltan.map(enUnaLinea).filter(Boolean))]
  const fase = fases.find(f => f.id === version.faseId)
  const anteriores = (fase?.versiones ?? []).filter(v => v.ronda < version.ronda && v.estado !== 'reemplazada')
  const deLaFase = new Map((fase?.versiones ?? []).map(v => [v.id, v]))
  const noTrajo = (v: Version | undefined, pieza: string): boolean =>
    v?.faltan == null || v.faltan.some(f => enUnaLinea(f) === pieza)
  const vinieron = new Set<string>()
  for (const envio of anteriores) {
    if (envio.faltan == null) continue
    // Le pidieron cambios solo por escrito («El Header web está mal,
    // rehacelo»): no se sabe a qué pieza va, así que ese envío no aporta nada
    // (ROTO de Ramiro, 18/12/2026: aprobaba sin preguntar con el Header rechazado).
    if (envio.marcas.length === 0 && pidieronCambiosPorEscrito(envio)) continue
    const piezaDe = piezasDeLasImagenes(envio.imagenes, envio.archivos ?? [])
    const pendientes = new Set<string>()
    let sinSaber = false
    for (const m of envio.marcas) {
      const pieza = piezaDe.get(m.imagenId)
      if (pieza === undefined) { sinSaber = true; break }
      if (pieza && (!m.corregida || noTrajo(m.corregidaEn ? deLaFase.get(m.corregidaEn) : undefined, pieza))) pendientes.add(pieza)
    }
    if (sinSaber) continue
    for (const p of faltan) {
      if (!noTrajo(envio, p) && !pendientes.has(p)) vinieron.add(p)
    }
  }
  return { faltan: faltan.filter(p => !vinieron.has(p)), vinieronAntes: faltan.filter(p => vinieron.has(p)) }
}

/** Si a un envío le pidieron cambios con un comentario para quien lo hace
 *  (la nota interna no cuenta: quien lo hace no la ve). */
function pidieronCambiosPorEscrito(envio: Version): boolean {
  return envio.decisiones.some(d => d.decision === 'cambios' && !!d.comentario?.trim())
}

/** Qué pieza del pedido es cada imagen de un envío: su nombre, o null si se
 *  sabe que no es ninguna (una medida que no se pidió). Sin entrada: no se
 *  sabe (envío de antes del 02/12/2026, sin `archivos`). */
function piezasDeLasImagenes(
  imagenes: readonly ImagenDeVersion[], archivos: readonly ArchivoDeVersion[],
): Map<string, string | null> {
  const porId = new Map(archivos.map(a => [a.id, a]))
  const piezas = new Map<string, string | null>()
  for (const im of imagenes) {
    const archivo = im.archivo ? porId.get(im.archivo) : undefined
    if (archivo) piezas.set(im.id, enUnaLinea(archivo.pieza) || null)
  }
  return piezas
}

/** Un archivo del envío que no es de ninguna medida del pedido. `imagen`: su
 *  número en el envío (el de la tira, «imagen 3»), si tiene imagen. */
export type FueraDeMedida = { nombre: string; imagen: number | null }

/**
 * Lo que vino fuera de medida (H-163, 16/12/2026: la agencia ve «No es de
 * ninguna medida del pedido» antes de mandar, pero quien revisa no se
 * enteraba). Solo lo que se sabe que no coincide (`coincide` en false); sin
 * medir (null, un PDF o un envío de antes) no dice nada. Pura.
 */
export function fueraDeMedida(
  archivos: readonly ArchivoDeVersion[] | null | undefined, imagenes: readonly ImagenDeVersion[] = [],
): FueraDeMedida[] {
  return (archivos ?? []).filter(a => a.coincide === false).map(a => {
    const i = imagenes.findIndex(im => im.archivo === a.id)
    return { nombre: rotuloDeArchivo(a.nombre, a.sku), imagen: i === -1 ? null : i + 1 }
  })
}

/**
 * Qué es cada imagen de un envío, para escribirlo debajo de su miniatura
 * (H-114, 26/11/2026: las miniaturas no decían qué pieza era cada una; se
 * leía la medida solo porque las imágenes de prueba la traen escrita
 * adentro, y para saber cuál era el Header había que cruzar medidas con
 * «Lo que se pidió»). La pieza del pedido de su archivo («Header
 * (mobile)»); si no es de ninguna medida del pedido, «Fuera de medida»; si
 * no se sabe la pieza, su medida; null si el envío es de antes del
 * 02/12/2026 (sin archivos). Pura.
 */
export function rotuloDeMiniatura(
  imagen: Pick<ImagenDeVersion, 'archivo'>, archivos: readonly ArchivoDeVersion[] | null | undefined,
): string | null {
  const archivo = imagen.archivo ? (archivos ?? []).find(a => a.id === imagen.archivo) : undefined
  if (!archivo) return null
  const pieza = enUnaLinea(archivo.pieza)
  if (pieza) return pieza
  if (archivo.coincide === false) return 'Fuera de medida'
  return archivo.ancho && archivo.alto ? `${archivo.ancho}×${archivo.alto}` : null
}
