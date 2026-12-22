// ---------------------------------------------------------------------------
// Copiar una acción a otra fecha ("copiar del año pasado").
//
// Pedido de Ivan (15/11/2026): las acciones se repiten cada año y el
// Ciberlunes 2026 tiene que nacer del 2025 con todo lo que tenía. La copia la
// hace el servidor (POST /calendario/barras/{id}/copiar, ver
// backend/app/services/calendario_copia.py); acá está lo que la pantalla
// necesita saber ANTES de copiar, para mostrarlo: a qué fecha va, cómo queda
// el nombre, si choca con otra y qué se lleva.
// ---------------------------------------------------------------------------

import { diasEntre, fechaCorta, sumarDias } from './fechas'
import type { BarraGuardada } from './tipos'

/** 52 semanas: la copia cae el mismo día de la semana que la original (el
 *  Ciberlunes es lunes los dos años). 365 lo corría un día. */
export const DIAS_AL_ANIO_QUE_VIENE = 364

export function alAnioQueViene(desde: string): string {
  return sumarDias(desde, DIAS_AL_ANIO_QUE_VIENE)
}

/** Dónde termina la copia si arranca en `desde`: dura lo mismo que la original. */
export function rangoDeLaCopia(origen: Pick<BarraGuardada, 'desde' | 'hasta'>, desde: string) {
  return { desde, hasta: sumarDias(desde, diasEntre(origen.desde, origen.hasta)) }
}

// Cuatro dígitos sueltos, con lo que tienen adelante (que no sea un dígito)
// aparte. Sin "lookbehind" a propósito: un Safari de iPhone anterior al 16.4
// no lo entiende y no cargaría el calendario.
const ANIO = /(^|\D)(\d{4})(?!\d)/g

/**
 * El nombre de la copia: si arranca en otro año que la original, los años
 * del nombre se corren lo mismo ("Ciberlunes 2025" → "Ciberlunes 2026").
 * Solo los que tienen que ver con las fechas de la acción (de un año antes de
 * que arranque a uno después de que termine): el "Mundial 2030" de una acción
 * de 2025 queda como está.
 *
 * Es la misma regla que `nombre_para_la_copia` del backend: si cambia una,
 * cambia la otra.
 */
export function nombreParaLaCopia(nombre: string, desde: string, hasta: string, desdeNueva: string): string {
  const anioDesde = Number(desde.slice(0, 4))
  const anioHasta = Number(hasta.slice(0, 4))
  const salto = Number(desdeNueva.slice(0, 4)) - anioDesde
  if (salto === 0) return nombre
  return nombre.replace(ANIO, (todo, antes: string, m: string) => {
    const anio = Number(m)
    if (anio < anioDesde - 1 || anio > anioHasta + 1) return todo
    const nuevo = anio + salto
    return nuevo >= 2000 && nuevo <= 2100 ? `${antes}${nuevo}` : todo
  })
}

/** Para comparar nombres sin que importen mayúsculas, tildes ni espacios de más. */
function clave(nombre: string): string {
  return nombre.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().replace(/\s+/g, ' ').trim()
}

/**
 * Una acción del mismo nombre que ya está en esas fechas: copiar ahí la
 * duplicaría (alguien ya copió el Ciberlunes de este año, o se eligió una
 * fecha que pisa a la original). No frena la copia: se avisa y se decide.
 */
export function chocaCon(
  barras: BarraGuardada[], seccion: BarraGuardada['seccion'], nombre: string, desde: string, hasta: string,
): BarraGuardada | null {
  const buscado = clave(nombre)
  if (!buscado) return null
  return barras.find(b =>
    b.seccion === seccion && clave(b.nombre) === buscado && b.desde <= hasta && desde <= b.hasta,
  ) ?? null
}

export type ResumenDeCopia = {
  piezas: number
  /** Las que se copian: 0 si la persona no puede cargar tareas. */
  tareas: number
  /** Las que NO se copian porque la persona no puede cargar tareas. */
  tareasSinPermiso: number
  /**
   * Tareas que se copian sin responsable: esa persona ya no ve el mundo, o
   * ahora es de una agencia y la tarea es de Tienda (19/11/2026).
   */
  sinResponsable: number
  avisos: number
  /**
   * Personas que salen de algún aviso: ya no ven el mundo, o ahora son de una
   * agencia (21/11/2026: los avisos son internos).
   */
  destinatariosQuitados: number
  /** Avisos que no se copian porque se quedan sin nadie. */
  avisosSinNadie: number
  /**
   * Los archivos del pedido de las tareas que se copian: la copia no los
   * lleva (se guardan en la base y duplicarlos la llena), así que se dice
   * antes, para subirlos de nuevo (H-153, 07/12/2026).
   */
  archivosQueNoViajan: number
  /**
   * Las agencias a las que les nace la tarjeta y les llega el aviso del
   * pedido apenas se copia (H-178, 21/12/2026: la agencia se enteraba y
   * quien copiaba no). Sin repetir, en el orden de la ficha.
   */
  agencias: string[]
  /** El primer vencimiento de las tareas para una agencia, sin correr (o null). */
  venceAgencia: string | null
  /**
   * Las personas del equipo a las que les llega el aviso de sus tareas: las
   * responsables de las tareas de Tienda que siguen con su responsable, sin
   * quien copia (no se avisa a sí mismo). Es lo que hace el servidor con
   * `tareas_por_responsable` y las tarjetas nuevas (calendario_copia.py).
   */
  personasAvisadas: number
}

/**
 * Lo que se va a llevar la copia, para decirlo antes de copiar. `queVen` son
 * los ids de quienes pueden abrir este calendario (la lista de personas del
 * mundo); sin ella (todavía no llegó) no se adivina a quién se saca, y el
 * servidor lo dice después. `deAgencias`, los de esa lista que son de una
 * agencia (cuentas externas): una tarea que no es para la agencia se copia
 * sin ellos (19/11/2026), y salen de los avisos, que son internos
 * (21/11/2026), como hace el servidor.
 */
export function queSeCopia(
  accion: BarraGuardada, queVen: Set<number> | null, cargaTareas: boolean, deAgencias: Set<number> = new Set(),
  quienCopia: number | null = null,
): ResumenDeCopia {
  const tareas = accion.tareas ?? []
  const copiadas = cargaTareas ? tareas : []
  let destinatariosQuitados = 0
  let avisosSinNadie = 0
  for (const a of accion.avisos ?? []) {
    const quedan = queVen
      ? a.destinatarios.filter(u => queVen.has(u) && !deAgencias.has(u)).length
      : a.destinatarios.length
    destinatariosQuitados += a.destinatarios.length - quedan
    if (quedan === 0) avisosSinNadie++
  }
  const paraAgencia = copiadas.filter(t => t.para === 'agencia')
  const agencias = [...new Set(paraAgencia.map(t => (t.agencia ?? '').trim()).filter(Boolean))]
  const vences = paraAgencia.map(t => t.vence).filter((v): v is string => !!v).sort()
  // Las de una agencia no cuentan: no son del equipo, y en una tarea de
  // Tienda la copia las saca (igual que sinResponsable).
  const avisadas = new Set(copiadas
    .filter(t => t.para !== 'agencia' && t.asignadoA != null && t.asignadoA !== quienCopia
      && !deAgencias.has(t.asignadoA) && (!queVen || queVen.has(t.asignadoA)))
    .map(t => t.asignadoA))
  return {
    piezas: (accion.piezas ?? []).length,
    tareas: copiadas.length,
    tareasSinPermiso: cargaTareas ? 0 : tareas.length,
    sinResponsable: queVen
      ? copiadas.filter(t => t.asignadoA != null
        && (!queVen.has(t.asignadoA) || (deAgencias.has(t.asignadoA) && t.para !== 'agencia'))).length
      : 0,
    avisos: (accion.avisos ?? []).length - avisosSinNadie,
    destinatariosQuitados,
    avisosSinNadie,
    archivosQueNoViajan: copiadas.reduce((n, t) => n + (t.archivos ?? 0), 0),
    agencias,
    venceAgencia: vences[0] ?? null,
    personasAvisadas: avisadas.size,
  }
}

const DIAS_DE_LA_SEMANA = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado']

/** 'lunes', para decir "cae lunes, como la original". */
export function diaDeLaSemana(iso: string): string {
  const [a, m, d] = iso.split('-').map(Number)
  return DIAS_DE_LA_SEMANA[new Date(Date.UTC(a, m - 1, d)).getUTCDay()]
}

/** "1 tarea", "3 tareas". */
export function cuantas(n: number, una: string, varias: string): string {
  return `${n} ${n === 1 ? una : varias}`
}

/** "a, b y c". */
export function enLista(cosas: string[]): string {
  if (cosas.length <= 1) return cosas[0] ?? ''
  return `${cosas.slice(0, -1).join(', ')} y ${cosas[cosas.length - 1]}`
}

/**
 * A quién le llega un aviso apenas se copia, para decirlo antes (H-178,
 * 21/12/2026): «A Agencia de prueba le llega el aviso del pedido ahora,
 * para el 22/12/2027, y a 2 personas del equipo el de sus tareas.». La
 * fecha es la primera de las tareas para la agencia, corrida lo mismo que
 * la acción, con el año si no es el de hoy. null si no le llega a nadie.
 */
export function quienSeEntera(resumen: ResumenDeCopia, corrimiento: number, hoy: string): string | null {
  const { agencias, venceAgencia, personasAvisadas: n } = resumen
  if (resumen.tareas === 0 || (agencias.length === 0 && n === 0)) return null
  const personas = n === 1 ? '1 persona del equipo' : `${n} personas del equipo`
  if (agencias.length === 0) return `A ${personas} le${n === 1 ? '' : 's'} llega ahora el aviso de sus tareas.`
  const fecha = venceAgencia ? `, para el ${fechaCorta(sumarDias(venceAgencia, corrimiento), hoy)}` : ''
  const llega = agencias.length === 1 ? 'le llega' : 'les llega'
  const yPersonas = n > 0 ? `, y a ${personas} el de sus tareas` : ''
  return `A ${enLista(agencias)} ${llega} el aviso del pedido ahora${fecha}${yPersonas}.`
}
