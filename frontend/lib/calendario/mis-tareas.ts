/**
 * Mis tareas: qué filas hay, en qué grupo va cada una, qué se dice arriba y
 * qué cartel de vacío se muestra.
 *
 * Desde el 02/12/2026 es UNA lista, una fila por tarea, agrupada por a quién
 * le toca (Ivan: «toda esta vista no aprovecha el tamaño total de la pantalla
 * y además el diseño está super IA»). Hasta ese día la página mezclaba dos
 * criterios (las tarjetas «Para revisar» arriba y los grupos por fecha
 * abajo), y una tarea que la persona lleva por Tienda y además le toca
 * revisar salía dos veces: en «Para revisar» y en «Vencidas», con dos textos
 * distintos. Agrupada por a quién le toca, una tarea no puede caer en dos
 * grupos.
 *
 * Si no se pudieron traer las tareas o las piezas para revisar, la pantalla no
 * puede decir «No tenés nada pendiente»: sería mentirle a quien la mira. En
 * ese caso se avisa qué faltó y se cuenta solo lo que hay.
 *
 * Lógica pura, sin React ni '@/', para poder probarla (mis-tareas.test.ts).
 */

import { cuandoVence, sumarDias } from './fechas'
import { proximoPaso, type QuienLaHace, type ResumenEntrega, type Tarjeta } from './entregas'
import { quienLaHaceTexto } from './tablero'
import type { Tarea } from './tipos'

// ---------------------------------------------------------------------------
// Las filas y los grupos
// ---------------------------------------------------------------------------

/** Una tarea de GET /calendario/mis-tareas: la tarea con su acción. */
export type TareaDeMisTareas = Tarea & {
  accion: {
    id: string; mundo: string; nombre: string; banda: string; color: string | null; desde?: string; hasta?: string
    /** La acción queda fuera de lo que esta persona ve del calendario: la
     *  tarea es suya y la ve, pero la ficha no la va a poder abrir. */
    fueraDeAlcance?: boolean
    /** Una tarjeta sin acción (24/11/2026): no hay acción que abrir. */
    sinAccion?: boolean
  }
}

/**
 * - `teToca`: lo que espera algo de quien mira (revisar, corregir, mandar, hacer).
 * - `esperando`: lo que sigue pero hoy hace otro (la agencia, otro aprobador).
 * - `hechas`: lo terminado de los últimos 30 días.
 */
export type GrupoDeMisTareas = 'teToca' | 'esperando' | 'hechas'

export type FilaDeMisTareas = {
  /** El id de la tarea: hay una fila por tarea. */
  id: string
  titulo: string
  descripcion: string | null
  vence: string | null
  ancla: 'inicio' | 'fin' | null
  anclaDias: number | null
  accion: {
    id: string; mundo: string; nombre: string; color: string | null
    /** La categoría (para «Mega evento»); una tarjeta de mis-entregas no la trae. */
    banda: string | null
    fueraDeAlcance: boolean
    sinAccion: boolean
  }
  /** El tipo de tarea (clave del catálogo: «banners») y lo tildado. */
  tipo: string | null
  opciones: string[]
  /** La de Mis tareas, si vino ahí: con ella se tilda y se cambia el estado. */
  tarea: TareaDeMisTareas | null
  /** Si lleva entregas, es una pieza: se abre la tarjeta y no se tilda. */
  entrega: ResumenEntrega | null
  /** Lo último que mandaron (solo viene en las de mis-entregas). */
  miniatura: string | null
  grupo: GrupoDeMisTareas
  /** Lo que sigue en una pieza. En «Te toca», sin «Te toca:» adelante (lo
   *  dice la banda): «Revisar lo que mandó Publicis». En una tarea común, null. */
  paso: string | null
  volvioConCambios: boolean
  /** Quien mira la lleva por Tienda y la hace otro (`responsable`, 0090). */
  laLlevoYo: boolean
  /** «Publicis», «Vos», «Ana (Tienda)»; null si no se sabe. */
  quienLaHace: string | null
  /** Hecha (o aprobada entera), aunque todavía se vea en su grupo (recién tildada). */
  hecha: boolean
}

export type GruposDeMisTareas = Record<GrupoDeMisTareas, FilaDeMisTareas[]>

/** «Te toca: revisar lo que mandó Publicis» → «Revisar lo que mandó
 *  Publicis»: en el grupo «Te toca» ya lo dice la banda. Lo demás, igual. Pura. */
export function pasoSinTeToca(texto: string): string {
  const PREFIJO = 'Te toca: '
  if (!texto.startsWith(PREFIJO)) return texto
  const resto = texto.slice(PREFIJO.length)
  return resto.charAt(0).toUpperCase() + resto.slice(1)
}

function laHaceUnaAgencia(t: Pick<Tarea, 'para' | 'agencia'>): QuienLaHace | null {
  return t.para && t.para !== 'tienda' && t.agencia ? { tipo: t.para, nombre: t.agencia } : null
}

/** Una de mis-entregas (para revisar o con cambios), con lo que agrega la de
 *  Mis tareas si también vino ahí. */
function filaDeTarjeta(
  tarjeta: Tarjeta, tarea: TareaDeMisTareas | null, motivo: 'revisar' | 'cambios', usuarioId: number | null,
): FilaDeMisTareas {
  const r = tarjeta.entrega
  const nombreDe = (id: number | null) => (id != null && id === r.aprobadorDeTurno ? tarjeta.turno : tarjeta.responsable) ?? 'alguien'
  // `false` y no `puedo.decidir`, como en la tarjeta del tablero: a quien le
  // toca de verdad lo reconoce proximoPaso por el turno.
  const p = proximoPaso(r, tarjeta.asignadoA, usuarioId, nombreDe, false, { entregoYo: tarjeta.puedo?.entregar, hace: tarjeta.hace })
  // El servidor ya dijo que es de quien mira (es el aprobador de turno, o la
  // hace y volvió): si el resumen dijera otra cosa, igual le toca.
  const deRespaldo = motivo === 'revisar'
    ? `Revisar lo que ${tarjeta.hace?.nombre && tarjeta.hace.tipo !== 'tienda' ? `mandó ${tarjeta.hace.nombre}` : 'mandaron'}`
    : 'Corregir y volver a mandar'
  const quien = tarjeta.hace?.tipo === 'tienda' && usuarioId != null && tarjeta.asignadoA === usuarioId
    ? 'Vos'
    : quienLaHaceTexto(tarjeta.hace) ?? (usuarioId != null && tarjeta.asignadoA === usuarioId ? 'Vos' : null)
  return {
    id: tarjeta.tareaId,
    titulo: tarjeta.titulo,
    descripcion: tarea?.descripcion ?? null,
    vence: tarjeta.vence,
    ancla: tarjeta.ancla ?? null,
    anclaDias: tarjeta.anclaDias ?? null,
    accion: {
      id: tarjeta.accion.id, mundo: tarjeta.accion.mundo, nombre: tarjeta.accion.nombre, color: tarjeta.accion.color,
      banda: tarea?.accion.banda ?? null,
      fueraDeAlcance: !!tarea?.accion.fueraDeAlcance,
      sinAccion: !!(tarjeta.accion.sinAccion || tarea?.accion.sinAccion),
    },
    tipo: tarjeta.tipo ?? tarea?.tipo ?? null,
    opciones: tarjeta.opciones ?? tarea?.opciones ?? [],
    tarea,
    entrega: r,
    miniatura: tarjeta.miniatura,
    grupo: 'teToca',
    paso: p.aQuien === 'vos' ? pasoSinTeToca(p.texto) : deRespaldo,
    volvioConCambios: motivo === 'cambios' || tarjeta.volvioConCambios,
    laLlevoYo: usuarioId != null && tarea != null && tarea.responsable === usuarioId && tarea.asignadoA !== usuarioId,
    quienLaHace: quien,
    hecha: false,
  }
}

/** Una que vino solo en Mis tareas. */
function filaDeTarea(t: TareaDeMisTareas, usuarioId: number | null, saliendo: boolean): FilaDeMisTareas {
  const entrega = t.entrega ?? null
  const laLlevoYo = usuarioId != null && t.responsable === usuarioId && t.asignadoA !== usuarioId
  const hace = laHaceUnaAgencia(t)
  // Una pieza aprobada entera queda hecha sola; si el estado tardara, igual.
  const hecha = t.estado === 'hecha' || entrega?.momento === 'aprobada'
  let paso: string | null = null
  let meToca: boolean
  if (entrega) {
    // Si la tengo asignada, mandar me toca a mí; si la llevo por Tienda, le
    // toca a la agencia. Mis tareas no trae nombres: el de la agencia, o «otra
    // persona».
    const p = proximoPaso(entrega, t.asignadoA, usuarioId, () => 'otra persona', false, { hace })
    // Sin nadie que la haga («Falta asignar quién la hace: …»), asignarla le
    // toca a quien la lleva: no espera a nadie (03/12/2026).
    meToca = p.aQuien === 'vos' || (p.aQuien === 'nadie' && laLlevoYo)
    // En revisión de otro aprobador (si fuera mía, vendría en «para revisar»).
    paso = meToca ? pasoSinTeToca(p.texto) : entrega.momento === 'revision' ? 'Esperando que lo revisen' : p.texto
  } else {
    // Una tarea común es de quien la tiene, salvo que solo la lleve por Tienda
    // y la haga otro. La que llevo y no tiene a nadie me toca: hacerla o asignarla.
    meToca = !laLlevoYo || t.asignadoA == null
  }
  const quien = hace ? quienLaHaceTexto(hace) : usuarioId != null && t.asignadoA === usuarioId ? 'Vos' : null
  return {
    id: t.id,
    titulo: t.titulo,
    descripcion: t.descripcion,
    vence: t.vence,
    ancla: t.ancla ?? null,
    anclaDias: t.anclaDias ?? null,
    accion: {
      id: t.accion.id, mundo: t.accion.mundo, nombre: t.accion.nombre, color: t.accion.color, banda: t.accion.banda ?? null,
      fueraDeAlcance: !!t.accion.fueraDeAlcance, sinAccion: !!t.accion.sinAccion,
    },
    tipo: t.tipo ?? null,
    opciones: t.opciones ?? [],
    tarea: t,
    entrega,
    miniatura: null,
    // Lo recién tildado se queda en su grupo un momento, con el tilde.
    grupo: hecha && !saliendo ? 'hechas' : meToca ? 'teToca' : 'esperando',
    paso,
    volvioConCambios: entrega?.momento === 'cambios',
    laLlevoYo,
    quienLaHace: quien,
    hecha,
  }
}

/**
 * Las filas de Mis tareas, una por tarea, en sus tres grupos (02/12/2026).
 *
 * - **Te toca:** lo de `paraRevisar` (soy el aprobador de turno) y lo de
 *   `conCambios` (la hago yo y volvió), siempre; las piezas cuyo próximo paso
 *   es de quien mira; y las tareas comunes sin hacer, salvo que solo la lleve
 *   por Tienda y la haga otro.
 * - **Esperando a otros:** lo demás sin terminar (la agencia, otro aprobador).
 * - **Hechas:** lo hecho (lo recién tildado se queda en su grupo).
 *
 * Si la misma tarea viene en más de una lista, gana `paraRevisar`, después
 * `conCambios`, después `tareas`; de la de `tareas` se conserva lo que la
 * tarjeta no trae (la categoría, si la acción se puede abrir, «la llevás
 * vos», el estado). Solo lo del mundo en el que está (`mundo` null: todos).
 * Cada grupo, por vencimiento (lo vencido arriba, lo sin fecha al final, los
 * empates en el orden de llegada). Pura.
 */
export function armarMisTareas({ tareas, paraRevisar, conCambios, usuarioId, mundo, saliendo }: {
  tareas: readonly TareaDeMisTareas[]
  paraRevisar: readonly Tarjeta[]
  conCambios: readonly Tarjeta[]
  usuarioId: number | null
  mundo: string | null
  /** Las recién tildadas. */
  saliendo?: ReadonlySet<string>
}): GruposDeMisTareas {
  const delMundo = (x: { accion: { mundo: string } }) => !mundo || x.accion.mundo === mundo
  const deMisTareas = new Map<string, TareaDeMisTareas>()
  for (const t of tareas) if (delMundo(t) && !deMisTareas.has(t.id)) deMisTareas.set(t.id, t)

  const filas: FilaDeMisTareas[] = []
  const vistas = new Set<string>()
  const listas: [readonly Tarjeta[], 'revisar' | 'cambios'][] = [[paraRevisar, 'revisar'], [conCambios, 'cambios']]
  for (const [lista, motivo] of listas) {
    for (const tarjeta of lista) {
      if (!delMundo(tarjeta) || vistas.has(tarjeta.tareaId)) continue
      vistas.add(tarjeta.tareaId)
      filas.push(filaDeTarjeta(tarjeta, deMisTareas.get(tarjeta.tareaId) ?? null, motivo, usuarioId))
    }
  }
  for (const t of deMisTareas.values()) {
    if (vistas.has(t.id)) continue
    vistas.add(t.id)
    filas.push(filaDeTarea(t, usuarioId, !!saliendo?.has(t.id)))
  }

  const grupos: GruposDeMisTareas = { teToca: [], esperando: [], hechas: [] }
  for (const f of filas) grupos[f.grupo].push(f)
  // sort es estable (ES2019): los empates quedan en el orden de llegada.
  for (const g of Object.values(grupos)) g.sort(porVencimiento)
  return grupos
}

/**
 * Lo urgente, contado (el renglón de arriba): cuántas están vencidas, cuántas
 * vencen hoy y cuántas en lo que queda de la semana (de mañana a 7 días), de
 * «Te toca» y «Esperando a otros»; lo hecho y lo recién tildado no cuenta.
 * `pendientes`: las que no están hechas. Pura.
 *
 * «Hoy» aparte desde H-056 (28/12/2026): «¿qué tengo hoy?» no tenía respuesta
 * directa; lo de hoy iba mezclado en «vencen esta semana».
 */
export function contarPendientes(grupos: GruposDeMisTareas, hoy: string): {
  pendientes: number; vencidas: number; vencenHoy: number; estaSemana: number
} {
  const abiertas = [...grupos.teToca, ...grupos.esperando].filter(f => !f.hecha)
  const enUnaSemana = sumarDias(hoy, 7)
  return {
    pendientes: abiertas.length,
    vencidas: abiertas.filter(f => f.vence && f.vence < hoy).length,
    vencenHoy: abiertas.filter(f => f.vence === hoy).length,
    estaSemana: abiertas.filter(f => f.vence && f.vence > hoy && f.vence <= enUnaSemana).length,
  }
}

/** Lo pendiente de cada mundo (clave → cuántas), cada tarea una vez: para
 *  «También tenés pendientes en…». Pura. */
export function pendientesPorMundo(
  tareas: readonly TareaDeMisTareas[], paraRevisar: readonly Tarjeta[], conCambios: readonly Tarjeta[],
): Record<string, number> {
  const ids = new Map<string, string>()
  for (const t of [...paraRevisar, ...conCambios]) ids.set(t.tareaId, t.accion.mundo)
  for (const t of tareas) if (t.estado !== 'hecha' && t.entrega?.momento !== 'aprobada') ids.set(t.id, t.accion.mundo)
  const cuenta: Record<string, number> = {}
  for (const m of ids.values()) cuenta[m] = (cuenta[m] ?? 0) + 1
  return cuenta
}

// ---------------------------------------------------------------------------
// El encabezado y los vacíos
// ---------------------------------------------------------------------------

export type FallosDeCarga = {
  /** No se pudo traer la lista de tareas (calendarioApi.misTareas). */
  falloTareas: boolean
  /** No se pudieron traer las piezas para revisar (entregasApi.misEntregas). */
  falloEntregas: boolean
}

export type VacioDeMisTareas = 'sinAsignar' | 'alDia'

/**
 * La frase de vacío que corresponde, o null si no va ninguna. Con cualquier
 * falla no va ninguna: no sabemos si de verdad no hay nada.
 */
export function vacioQueSeMuestra({
  falloTareas, falloEntregas, cantidadDelMundo, cantidadAbiertas,
}: FallosDeCarga & {
  /** Filas de este mundo, hechas o no (ya no hay «entregas arriba»: todo es una lista). */
  cantidadDelMundo: number
  /** Filas de este mundo en «Te toca» y «Esperando a otros». */
  cantidadAbiertas: number
}): VacioDeMisTareas | null {
  if (falloTareas || falloEntregas) return null
  if (cantidadDelMundo === 0) return 'sinAsignar'
  if (cantidadAbiertas === 0) return 'alDia'
  return null
}

/**
 * Lo que dice la lista cuando no hay nada abierto (H-144 y H-194, 28/12/2026):
 * una tarjeta con un título y una línea, en vez de una caja de borde a borde.
 * «No tenés tareas pendientes» y no «Todavía no te asignaron ninguna»: a quien
 * le reasignaron o le borraron una tarea, la campanita le dijo que sí le
 * asignaron una. El renglón de arriba ya no lo repite (ver resumenEnPartes). Pura.
 */
export function textoDelVacio(vacio: VacioDeMisTareas, nombreMundo?: string | null): { titulo: string; bajada: string } {
  const enMundo = nombreMundo ? ` en ${nombreMundo}` : ''
  if (vacio === 'sinAsignar') {
    return {
      titulo: `No tenés tareas pendientes${enMundo}`,
      bajada: 'Cuando alguien te asigne una, te llega un aviso a la campanita y aparece acá.',
    }
  }
  return { titulo: 'Estás al día', bajada: `No te queda nada pendiente${enMundo}. Lo que terminaste está abajo, en «Hechas».` }
}

/** Un pedazo del renglón de arriba. `vencida`: va en rojo; `hoy`: en ámbar. */
export type ParteDelResumen = { texto: string; vencida?: boolean; hoy?: boolean }

/**
 * El renglón de abajo del título, en partes para pintar «1 vencida» en rojo
 * (02/12/2026; antes eran dos renglones y dos pastillas):
 * «Tienda Inglesa · 1 vencida · 1 vence hoy · 2 vencen esta semana»,
 * «Tienda Inglesa · Nada vencido» o, sin nada pendiente, solo «Tienda
 * Inglesa» (la tarjeta de abajo dice «No tenés tareas pendientes»). Con una
 * falla no se afirma nada que no se sepa: ni que no hay nada ni «Nada
 * vencido» (el aviso de abajo dice qué faltó). Pura.
 */
export function resumenEnPartes({
  falloTareas, falloEntregas, pendientes, vencidas, vencenHoy = 0, estaSemana, nombreMundo,
}: FallosDeCarga & {
  pendientes: number
  vencidas: number
  /** Las que vencen hoy (H-056). */
  vencenHoy?: number
  estaSemana: number
  nombreMundo?: string | null
}): ParteDelResumen[] {
  const falla = falloTareas || falloEntregas
  const enMundo = nombreMundo ? ` en ${nombreMundo}` : ''
  if (pendientes === 0) {
    if (falla) return [{ texto: `No se pudo traer todo lo que tenés${enMundo}.` }]
    // «No tenés tareas pendientes» lo dice la tarjeta de abajo (H-144): acá,
    // solo el mundo.
    return nombreMundo ? [{ texto: nombreMundo }] : []
  }
  const partes: ParteDelResumen[] = []
  if (vencidas > 0) partes.push({ texto: vencidas === 1 ? '1 vencida' : `${vencidas} vencidas`, vencida: true })
  if (vencenHoy > 0) partes.push({ texto: vencenHoy === 1 ? '1 vence hoy' : `${vencenHoy} vencen hoy`, hoy: true })
  if (estaSemana > 0) partes.push({ texto: estaSemana === 1 ? '1 vence esta semana' : `${estaSemana} vencen esta semana` })
  if (vencidas === 0 && vencenHoy === 0 && estaSemana === 0 && !falla) partes.push({ texto: 'Nada vencido' })
  // Con una falla y nada urgente, lo que hay: el nombre del mundo solo no dice nada.
  if (partes.length === 0) partes.push({ texto: pendientes === 1 ? '1 pendiente' : `${pendientes} pendientes` })
  return nombreMundo ? [{ texto: nombreMundo }, ...partes] : partes
}

/** Un renglón por cada cosa que no se pudo traer, en el orden de la pantalla. */
export function avisosDeFalla({ falloTareas, falloEntregas }: FallosDeCarga): string[] {
  const avisos: string[] = []
  if (falloTareas) avisos.push('No se pudieron traer tus tareas.')
  if (falloEntregas) avisos.push('No se pudieron traer las piezas para revisar.')
  return avisos
}

// ---------------------------------------------------------------------------
// Las fechas
// ---------------------------------------------------------------------------

// cuandoVence vive en fechas.ts desde el 07/12/2026: la usa también la
// tarjeta (tablero.ts), que no puede importar de acá (este archivo importa de ella).
export { cuandoVence, type CuandoVence } from './fechas'

/**
 * El porqué de la fecha, corto, para escribirlo abajo de la fecha en la fila
 * (03/12/2026; en el title no se leía: la fila entera abre la tarjeta y lo
 * tapaba): «3 días antes del inicio», «1 día después del fin», «El día del
 * inicio». Sin el nombre de la acción, que está en la misma fila. Sin ancla
 * (la fecha la puso alguien a mano), null. Pura.
 */
export function porQueDeLaFecha(ancla: 'inicio' | 'fin' | null | undefined, anclaDias: number | null | undefined): string | null {
  if (!ancla || anclaDias == null) return null
  const cual = ancla === 'inicio' ? 'del inicio' : 'del fin'
  if (anclaDias === 0) return `El día ${cual}`
  const n = Math.abs(anclaDias)
  return `${n} ${n === 1 ? 'día' : 'días'} ${anclaDias < 0 ? 'antes' : 'después'} ${cual}`
}

/**
 * Para ordenar con .sort(): la fecha más cercana primero y lo sin fecha al
 * final. Los empates devuelven 0 y Array.prototype.sort es estable (ES2019),
 * así que quedan en el orden en que llegaron.
 */
export function porVencimiento<T extends { vence: string | null }>(a: T, b: T): number {
  if (a.vence === b.vence) return 0
  if (!a.vence) return 1
  if (!b.vence) return -1
  return a.vence < b.vence ? -1 : 1
}
