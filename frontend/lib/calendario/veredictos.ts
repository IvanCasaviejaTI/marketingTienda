// ---------------------------------------------------------------------------
// Revisar imagen por imagen (31/12/2026).
//
// Ivan: «Podemos tener imágenes que estén bien y otras que estén mal. Nos
// pueden entregar 40 banners y 10 están bien y 30 mal. Aprobar por imagen y
// no tanto por tarea entregada: ir dejándolas como aprobadas o en verde, y
// después hacer clic en avanzar o en pedir cambios, y que a la agencia le
// llegue lo que estaba bien y lo que estaba mal. Lo que estaba bien se sigue
// arrastrando en los siguientes envíos (…) manteniendo siempre el histórico».
//
// Cómo funciona en la revisión:
//  - Cada archivo del envío (suelto o del ZIP, y lo que viene aprobado de
//    antes) queda «Aprobada», «Con cambios» o sin revisar. Una marca sobre su
//    imagen ya lo deja «Con cambios».
//  - Lo que viene aprobado de antes llega aprobado y bloqueado: para tocarlo
//    hay que «Reabrir».
//  - Un solo botón manda todo junto: «Avanzar» (con cambios: la pieza vuelve a
//    la agencia con lo aprobado y lo que no; sin cambios y faltando piezas: el
//    OK para seguir) o «Aprobar y terminar» (todo lo pedido, aprobado).
//  - Lo que quedó sin revisar: si no se tocó nada, mandar es aprobar todo
//    (como siempre: «Avanzar» es «lo que mandaron está bien»); si se revisó
//    alguna, se pregunta antes («Quedan 2 sin revisar: ¿las aprobás?»).
//
// El servidor controla lo mismo (backend/app/services/veredictos.py). Puro.
// ---------------------------------------------------------------------------

import type {
  ArchivoDeVersion, DetalleEntregas, EstadoVersion, ImagenDeVersion, TipoDecision, Veredicto, Version,
} from './entregas'

/** Un archivo del conjunto del envío: lo que mandó y lo arrastrado. */
export type ArchivoDelConjunto = ArchivoDeVersion & { arrastrado: boolean }

export type ConjuntoDelEnvio = {
  archivos: ArchivoDelConjunto[]
  /** Las imágenes que se ven al revisar: las del envío y, al final, las de lo
   *  arrastrado (las de su original, con `archivo` = el arrastrado). */
  imagenes: ImagenDeVersion[]
}

export function conjuntoDelEnvio(version: Pick<Version, 'imagenes' | 'archivos' | 'arrastrados'>): ConjuntoDelEnvio {
  const propios = (version.archivos ?? []).map(a => ({ ...a, arrastrado: false }))
  const arrastrados = (version.arrastrados ?? []).map(({ imagenes: _imagenes, ...a }) => ({ ...a, arrastrado: true }))
  const deArrastrados = (version.arrastrados ?? []).flatMap(a => a.imagenes)
  return { archivos: [...propios, ...arrastrados], imagenes: [...version.imagenes, ...deArrastrados] }
}

/** Lo que se va diciendo de cada archivo mientras se revisa. `bloqueada`:
 *  viene aprobada de antes y no se reabrió. */
export type EstadoDeArchivo = { veredicto: Veredicto | null; comentario: string; bloqueada: boolean }
export type Estados = Record<string, EstadoDeArchivo>

/** Cómo arranca la revisión: lo arrastrado, aprobado y bloqueado; lo que ya
 *  dijo el anterior de la cadena, como lo dejó (se puede cambiar); lo demás,
 *  sin revisar. */
export function estadosIniciales(archivos: readonly ArchivoDelConjunto[]): Estados {
  const salida: Estados = {}
  for (const a of archivos) {
    const bloqueada = !!a.veniaAprobada && a.veredicto === 'aprobada'
    salida[a.id] = { veredicto: a.veredicto ?? null, comentario: a.comentarioVeredicto ?? '', bloqueada }
  }
  return salida
}

/** El archivo del conjunto de una imagen (null en las de antes, sin archivo). */
export function archivoDeLaImagen(imagenId: string, conjunto: ConjuntoDelEnvio): ArchivoDelConjunto | null {
  const archivo = conjunto.imagenes.find(i => i.id === imagenId)?.archivo
  return archivo ? conjunto.archivos.find(a => a.id === archivo) ?? null : null
}

/** Cuántas marcas nuevas cayeron en las imágenes de cada archivo. */
export function marcasPorArchivo(nuevas: readonly { imagenId: string }[], conjunto: ConjuntoDelEnvio): Record<string, number> {
  const salida: Record<string, number> = {}
  for (const n of nuevas) {
    const a = archivoDeLaImagen(n.imagenId, conjunto)
    if (a) salida[a.id] = (salida[a.id] ?? 0) + 1
  }
  return salida
}

export type ComoQueda = Veredicto | 'sin-revisar'

/** Cómo queda un archivo: con una marca encima, «Con cambios»; si no, lo que se dijo. */
export function comoQueda(archivoId: string, estados: Estados, marcas: Record<string, number>): ComoQueda {
  if ((marcas[archivoId] ?? 0) > 0) return 'cambios'
  return estados[archivoId]?.veredicto ?? 'sin-revisar'
}

export type Cuentas = { aprobadas: number; cambios: number; sinRevisar: number; total: number }

export function cuentas(archivos: readonly { id: string }[], estados: Estados, marcas: Record<string, number>): Cuentas {
  const c: Cuentas = { aprobadas: 0, cambios: 0, sinRevisar: 0, total: archivos.length }
  for (const a of archivos) {
    const como = comoQueda(a.id, estados, marcas)
    if (como === 'aprobada') c.aprobadas++
    else if (como === 'cambios') c.cambios++
    else c.sinRevisar++
  }
  return c
}

/** «2 aprobadas · 1 con cambios · 1 sin revisar» (lo que es cero no se dice). */
export function textoDeLaCuenta(c: Cuentas): string {
  const partes: string[] = []
  if (c.aprobadas) partes.push(c.aprobadas === 1 ? '1 aprobada' : `${c.aprobadas} aprobadas`)
  if (c.cambios) partes.push(`${c.cambios} con cambios`)
  if (c.sinRevisar) partes.push(`${c.sinRevisar} sin revisar`)
  return partes.join(' · ')
}

/** Si antes de mandar se pregunta por lo que quedó sin revisar: solo si se
 *  revisó alguna a mano (`tocadas`). Sin tocar nada, mandar es aprobar todo,
 *  como siempre. */
export function preguntarPorSinRevisar(c: Cuentas, tocadas: number): boolean {
  return c.sinRevisar > 0 && tocadas > 0
}

/** La decisión que corresponde: con alguna con cambios, 'cambios' (el botón
 *  dice «Avanzar»: la pieza vuelve con lo aprobado y lo que no); si no,
 *  «Aprobar y terminar» si ya vino todo lo pedido, o «Avanzar». Lo lee igual
 *  el servidor (veredictos.decision_de). */
export function decisionDelEnvio(c: Pick<Cuentas, 'cambios'>, grande: 'avanzar' | 'terminar'): TipoDecision {
  if (c.cambios > 0) return 'cambios'
  return grande === 'terminar' ? 'aprobada' : 'avanzar'
}

/** Lo que va al servidor: uno por archivo del conjunto. Lo que quedó sin
 *  revisar va aprobado (ver `preguntarPorSinRevisar`); el comentario, solo de
 *  los que tienen cambios. */
export function veredictosParaMandar(
  archivos: readonly { id: string }[], estados: Estados, marcas: Record<string, number>,
): { archivoId: string; veredicto: Veredicto; comentario: string | null }[] {
  return archivos.map(a => {
    const como = comoQueda(a.id, estados, marcas)
    const veredicto: Veredicto = como === 'cambios' ? 'cambios' : 'aprobada'
    const comentario = veredicto === 'cambios' ? (estados[a.id]?.comentario ?? '').trim() || null : null
    return { archivoId: a.id, veredicto, comentario }
  })
}

/** Las que tienen cambios y no dicen qué: ni marca, ni su comentario, ni el
 *  general. El servidor no las deja pasar. */
export function conCambiosSinDecirQue(
  archivos: readonly { id: string }[], estados: Estados, marcas: Record<string, number>, comentarioGeneral: string,
): string[] {
  if (comentarioGeneral.trim()) return []
  return archivos.filter(a => comoQueda(a.id, estados, marcas) === 'cambios' && !(marcas[a.id] ?? 0)
    && !(estados[a.id]?.comentario ?? '').trim()).map(a => a.id)
}

/** El aviso verde después de mandar. */
export function textoAlMandarPorImagen(c: Cuentas, aQuien: string | null | undefined): string {
  const quien = aQuien?.trim() || 'quien la hace'
  if (c.cambios === 0) return 'Listo: quedaron todas aprobadas.'
  const aprobadas = c.aprobadas === 1 ? '1 quedó aprobada' : `${c.aprobadas} quedaron aprobadas`
  const cambios = c.cambios === 1 ? '1 necesita cambios' : `${c.cambios} necesitan cambios`
  return c.aprobadas > 0
    ? `Listo: a ${quien} le llega que ${aprobadas} y ${cambios}.`
    : `Listo: a ${quien} le llega que ${c.cambios === 1 ? 'necesita cambios' : `las ${c.cambios} necesitan cambios`}.`
}

// ---------------------------------------------------------------------------
// Lo que le llega a la agencia
// ---------------------------------------------------------------------------

export type Resumen = {
  mandados: number; aprobados: number; cambios: number; reabiertos: number; aprobadosEnTotal: number; total: number
}

export function resumenDeVeredictos(archivos: readonly Pick<ArchivoDelConjunto, 'veredicto' | 'arrastrado'>[]): Resumen {
  const r: Resumen = { mandados: 0, aprobados: 0, cambios: 0, reabiertos: 0, aprobadosEnTotal: 0, total: 0 }
  for (const a of archivos) {
    r.total++
    if (a.veredicto === 'aprobada') r.aprobadosEnTotal++
    if (a.arrastrado) {
      if (a.veredicto === 'cambios') r.reabiertos++
      continue
    }
    r.mandados++
    if (a.veredicto === 'aprobada') r.aprobados++
    if (a.veredicto === 'cambios') r.cambios++
  }
  return r
}

/** «De los 4 que mandaste, 2 quedaron aprobados y 2 necesitan cambios.», con
 *  lo que sigue. La misma frase que el aviso (veredictos.frase_del_resumen). */
export function fraseDelResumen(r: Resumen): string {
  const aprobados = (n: number) => (n === 1 ? 'quedó aprobado' : 'quedaron aprobados')
  const necesitan = (n: number) => (n === 1 ? 'necesita cambios' : 'necesitan cambios')
  const { mandados: n, aprobados: a, cambios: c } = r
  const partes: string[] = []
  if (n > 0) {
    if (c === 0) partes.push(n === 1 ? 'Lo que mandaste quedó aprobado.' : `Los ${n} que mandaste quedaron aprobados.`)
    else if (a === 0) partes.push(n === 1 ? 'Lo que mandaste necesita cambios.' : `Los ${n} que mandaste necesitan cambios.`)
    else partes.push(`De los ${n} que mandaste, ${a} ${aprobados(a)} y ${c} ${necesitan(c)}.`)
  }
  if (r.reabiertos) partes.push(`De lo que ya estaba aprobado, ${r.reabiertos} ${necesitan(r.reabiertos)}.`)
  const porMandar = c + r.reabiertos
  if (porMandar) {
    partes.push(r.aprobadosEnTotal
      ? `Solo hace falta volver a mandar ${porMandar === 1 ? 'ese' : `esos ${porMandar}`}: lo aprobado queda como está.`
      : `Te toca corregir${porMandar === 1 ? 'lo' : 'los'} y volver a mandar${porMandar === 1 ? 'lo.' : 'los.'}`)
  }
  if (r.total > r.mandados && r.aprobadosEnTotal) {
    partes.push(r.aprobadosEnTotal === 1
      ? `Por ahora hay 1 aprobado de ${r.total}.`
      : `Ya van ${r.aprobadosEnTotal} de ${r.total} aprobados.`)
  }
  return partes.join(' ')
}

export type CambioDeArchivo = {
  archivo: ArchivoDelConjunto
  /** La miniatura que se muestra (la primera imagen del archivo), si tiene. */
  imagenId: string | null
  comentario: string | null
  marcas: { id: string; numero: number; texto: string }[]
}

export type LoQueQuedo = {
  version: Version
  frase: string
  aprobados: ArchivoDelConjunto[]
  conCambios: CambioDeArchivo[]
  /** Lo que se escribió para todo el envío al decidir. */
  comentarios: string[]
}

/** El último envío decidido de la fase en curso, si se revisó imagen por
 *  imagen y le toca a quien la hace (volvió con cambios, o con el OK para
 *  seguir). Es lo que ve la agencia arriba de la tarjeta y al volver a mandar. */
function ultimoRevisadoPorImagen(detalle: Pick<DetalleEntregas, 'resumen' | 'fases'>): Version | null {
  const { momento, ronda } = detalle.resumen
  if (momento !== 'cambios' && !(momento === 'produccion' && ronda > 0)) return null
  const fase = detalle.fases.find(f => f.id === detalle.resumen.faseActual)
  const volvio = [...(fase?.versiones ?? [])].reverse().find(v => v.estado === 'cambios' || v.estado === 'avanzar')
  if (!volvio) return null
  const conjunto = conjuntoDelEnvio(volvio)
  return conjunto.archivos.some(a => a.veredicto) ? volvio : null
}

/** Qué quedó aprobado y qué tiene que cambiar, con sus marcas y comentarios. */
export function loQueQuedoDeLaRevision(detalle: Pick<DetalleEntregas, 'resumen' | 'fases'>): LoQueQuedo | null {
  const version = ultimoRevisadoPorImagen(detalle)
  if (!version) return null
  const conjunto = conjuntoDelEnvio(version)
  const imagenesDe = (archivoId: string) => conjunto.imagenes.filter(i => i.archivo === archivoId)
  const conCambios = conjunto.archivos.filter(a => a.veredicto === 'cambios').map(archivo => {
    const suyas = new Set(imagenesDe(archivo.id).map(i => i.id))
    return {
      archivo,
      imagenId: imagenesDe(archivo.id)[0]?.id ?? null,
      comentario: archivo.comentarioVeredicto?.trim() || null,
      marcas: version.marcas.filter(m => suyas.has(m.imagenId)).sort((x, y) => x.numero - y.numero)
        .map(m => ({ id: m.id, numero: m.numero, texto: m.texto })),
    }
  })
  return {
    version,
    frase: fraseDelResumen(resumenDeVeredictos(conjunto.archivos)),
    aprobados: conjunto.archivos.filter(a => a.veredicto === 'aprobada'),
    conCambios,
    comentarios: version.decisiones.map(d => (d.comentario ?? '').trim()).filter(c => c !== ''),
  }
}

// ---------------------------------------------------------------------------
// Volver a mandar: qué reemplaza a qué
// ---------------------------------------------------------------------------

/** Con qué se reconoce la misma pieza (la pieza del pedido y su SKU, o la
 *  medida): lo mismo que veredictos.clave en el servidor. */
export function claveDePieza(a: { pieza?: string | null; sku?: string | null; ancho?: number | null; alto?: number | null; clase?: string | null }): string | null {
  const pieza = (a.pieza ?? '').trim()
  if (pieza) return `pieza|${pieza.split(/\s+/).join(' ').toLocaleLowerCase('es')}|${(a.sku ?? '').trim()}`
  if (a.ancho && a.alto) return `medida|${a.ancho}|${a.alto}|${a.clase ?? ''}`
  return null
}

/** Lo que la agencia tiene que volver a mandar y lo que ya quedó (para el
 *  formulario de entrega): null si el último envío no se revisó por imagen. */
export function paraVolverAMandar(
  detalle: Pick<DetalleEntregas, 'resumen' | 'fases'>,
): { aprobados: ArchivoDelConjunto[]; esperan: ArchivoDelConjunto[] } | null {
  const version = ultimoRevisadoPorImagen(detalle)
  if (!version) return null
  const { archivos } = conjuntoDelEnvio(version)
  return { aprobados: archivos.filter(a => a.veredicto === 'aprobada'), esperan: archivos.filter(a => a.veredicto === 'cambios') }
}

/** Lo que va en `reemplaza` cuando un archivo nuevo no reemplaza a ninguno
 *  de antes (veredictos.NINGUNO en el servidor). */
export const NINGUNO = '-'

/** Qué archivo de antes reemplaza cada uno de los nuevos, como lo empareja el
 *  servidor (veredictos.emparejar): primero lo que tenía cambios, después lo
 *  aprobado (volver a mandar una aprobada la vuelve a revisión), cada uno una
 *  vez y por orden. `elegidos`: lo que eligió la persona (`NINGUNO`: que no
 *  reemplaza a nada). */
export function reemplazosSugeridos(
  nuevos: readonly Parameters<typeof claveDePieza>[0][],
  deAntes: { esperan: readonly ArchivoDelConjunto[]; aprobados: readonly ArchivoDelConjunto[] },
  elegidos: Record<number, string | null> = {},
): (string | null)[] {
  const usados = new Set(Object.values(elegidos).filter((x): x is string => !!x && x !== NINGUNO))
  const tiers = [deAntes.esperan, deAntes.aprobados]
  return nuevos.map((n, lugar) => {
    if (lugar in elegidos) return elegidos[lugar] === NINGUNO ? null : elegidos[lugar]
    const k = claveDePieza(n)
    if (!k) return null
    for (const tier of tiers) {
      const cand = tier.find(b => !usados.has(b.id) && claveDePieza(b) === k)
      if (cand) { usados.add(cand.id); return cand.id }
    }
    return null
  })
}

// ---------------------------------------------------------------------------
// La historia de una pieza (el reloj)
// ---------------------------------------------------------------------------

export type VeredictoDeLaHistoria = {
  veredicto: Veredicto; comentario: string | null; por: number | null; fecha: string | null
  /** Es el de lo arrastrado: «venía aprobada». */
  venia: boolean
}

export type EntradaDelHistorial = {
  archivo: ArchivoDeVersion & { anterior: string | null; arrastrado: boolean }
  envio: { id: string; faseId: string; ronda: number; estado: EstadoVersion; fecha: string | null; subidaPor: number | null }
  imagenes: { id: string; orden: number; purgada: boolean }[]
  veredictos: VeredictoDeLaHistoria[]
  marcas: { id: string; numero: number; imagenId: string; x: number; y: number; texto: string; corregida: boolean }[]
  esEste: boolean
}

/** GET /calendario/archivos/{id}/historial */
export type HistorialDeArchivo = {
  archivo: string
  pieza: string | null
  entradas: EntradaDelHistorial[]
  personas: Record<string, string>
}

export type ComoQuedoLaEntrada = {
  tono: 'aprobada' | 'cambios' | 'siguio' | 'reemplazada' | 'sin-revisar'
  /** «Con cambios · Lucía», «Siguió aprobada: no se volvió a mandar». */
  texto: string
  comentario: string | null
}

/** Cómo quedó la pieza en un envío de su historia. */
export function comoQuedoLaEntrada(e: EntradaDelHistorial, personas: Record<string, string>): ComoQuedoLaEntrada {
  const ultimo = e.veredictos[e.veredictos.length - 1]
  const quien = (id: number | null) => (id != null ? personas[String(id)] : null)
  const de = (id: number | null) => (quien(id) ? ` · ${quien(id)}` : '')
  if (e.envio.estado === 'reemplazada') {
    return { tono: 'reemplazada', texto: 'La reemplazaron antes de que la revisaran', comentario: null }
  }
  if (!ultimo) {
    return e.envio.estado === 'revision'
      ? { tono: 'sin-revisar', texto: 'Esperando la revisión', comentario: null }
      : { tono: 'sin-revisar', texto: 'Se revisó todo el envío junto', comentario: null }
  }
  if (ultimo.venia) return { tono: 'siguio', texto: 'Siguió aprobada: no se volvió a mandar', comentario: null }
  if (ultimo.veredicto === 'aprobada') {
    return { tono: e.archivo.arrastrado ? 'siguio' : 'aprobada', texto: `Aprobada${de(ultimo.por)}`, comentario: null }
  }
  return { tono: 'cambios', texto: `Con cambios${de(ultimo.por)}`, comentario: ultimo.comentario }
}

/** Qué se compara de entrada, lado a lado: las dos últimas veces que se
 *  mandó de verdad (lo arrastrado repite la imagen). Índices en `entradas`;
 *  null si hay menos de dos. */
export function paraCompararDeEntrada(entradas: readonly EntradaDelHistorial[]): [number, number] | null {
  const mandadas = entradas.map((e, i) => (!e.archivo.arrastrado && e.imagenes.some(im => !im.purgada) ? i : -1))
    .filter(i => i >= 0)
  return mandadas.length >= 2 ? [mandadas[mandadas.length - 2], mandadas[mandadas.length - 1]] : null
}

/** Cuántas veces se mandó la pieza (sin contar lo arrastrado). */
export function vecesQueSeMando(entradas: readonly EntradaDelHistorial[]): number {
  return entradas.filter(e => !e.archivo.arrastrado).length
}

/** Lo que va al borrador de la revisión (31/12/2026: al recargar no se
 *  pierde): lo dicho de cada imagen que se tocó a mano, con su comentario.
 *  Lo que llegó así (arrastrado, o del anterior de la cadena) no hace falta. */
export function veredictosParaElBorrador(
  estados: Estados, tocadas: readonly string[],
): Record<string, { veredicto: Veredicto | null; comentario: string }> {
  const salida: Record<string, { veredicto: Veredicto | null; comentario: string }> = {}
  for (const id of tocadas) {
    const e = estados[id]
    if (e && !e.bloqueada) salida[id] = { veredicto: e.veredicto, comentario: e.comentario }
  }
  return salida
}

/** Lo guardado, de vuelta en la revisión: solo de los archivos que siguen en
 *  el envío; cada uno, desbloqueado (si se había reabierto, sigue reabierto).
 *  Devuelve los estados y cuáles quedan como tocados. */
export function estadosConLoGuardado(
  estados: Estados, guardados: Record<string, { veredicto: Veredicto | null; comentario: string }>,
  archivos: readonly { id: string }[],
): { estados: Estados; tocadas: string[] } {
  const nuevos: Estados = { ...estados }
  const tocadas: string[] = []
  for (const a of archivos) {
    const g = guardados[a.id]
    if (!g) continue
    nuevos[a.id] = { veredicto: g.veredicto, comentario: g.comentario, bloqueada: false }
    tocadas.push(a.id)
  }
  return { estados: nuevos, tocadas }
}

/** Los archivos que tienen historia (los que siguen a otro, o que otro sigue):
 *  a esos se les muestra el reloj. */
export function archivosConHistoria(fases: readonly { versiones: readonly Pick<Version, 'archivos' | 'arrastrados'>[] }[]): Set<string> {
  const salida = new Set<string>()
  for (const f of fases) {
    for (const v of f.versiones) {
      for (const a of [...(v.archivos ?? []), ...(v.arrastrados ?? [])]) {
        if (a.anterior) { salida.add(a.id); salida.add(a.anterior) }
      }
    }
  }
  return salida
}
