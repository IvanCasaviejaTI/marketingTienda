// ---------------------------------------------------------------------------
// «Cambiar el pedido, las fases o quiénes aprueban» (H-054 del cuaderno, OK
// de Ivan del 30/12/2026).
//
// Abría otro formulario, el de antes por tipo de pieza: otras palabras,
// «Medidas» y «Desde/Hasta» vacías aunque la tarea vencía en una fecha, tipos
// de pieza que nadie eligió, «Formato: Elegí…» vacío aunque la tarjeta decía
// 1:1 y el pedido mezclado con lo escrito en «Qué se necesita (texto libre)».
// «Parece otro pedido; no se sabe qué vale.»
//
// Ahora abre lo que se pidió, con los mismos campos y palabras del formulario
// con el que se creó la tarjeta (FormularioDeTarea): ¿Qué se pide? con lo
// tildado y sus datos, el detalle escrito y el vencimiento, ya completos; y
// además las fases y quiénes aprueban. Lo que cargó el formulario de antes y
// no tiene lugar en esos campos se muestra tal cual, de solo lectura, y queda
// guardado como está. Guardar manda solo lo que se tocó (PUT
// /calendario/tareas/{id}/entregas, backend/app/api/routes/entregas.py).
//
// Puro: sin React ni '@/'.
// ---------------------------------------------------------------------------

import { camposDe, type TipoPieza } from './entregas'
import { camposVisibles, detalleSinPedido, linkValido, pedidoDesdeTexto, type TipoDeTarea } from './tipos-de-tarea'

export type FaseEditable = { id?: string | null; nombre: string; bloqueada?: boolean }

/** Lo que se ve y se cambia en el formulario. Todo como está en los campos. */
export type PedidoEditable = {
  /** Lo tildado del tipo de tarea (Header, Carrito… o 1:1). */
  opciones: string[]
  /** Los datos de más del tipo (el CTA, los bloques…), como texto. */
  detalles: Record<string, string>
  /** Lo escrito a mano, sin el pedido que el servidor le pone adelante. */
  detalle: string
  /** AAAA-MM-DD, o '' si no vence. */
  vence: string
  fases: FaseEditable[]
  aprobadores: number[]
  /** Solo si el servidor lo sabe (uno de antes no lo manda, y no se muestra). */
  pideSku?: boolean
}

/** Lo que hace falta de la tarjeta abierta (DetalleEntregas) para armarlo. */
export type TarjetaParaCambiar = {
  tarea: {
    tipo?: string | null
    opciones?: string[]
    detalles?: Record<string, string | number>
    /** Lo pedido con sus medidas, como lo arma el servidor. */
    pedido?: string | null
    vence: string | null
  }
  tipoPieza: TipoPieza
  brief: Record<string, string | number>
  fases: { id: string; nombre: string; estado: string; versiones: unknown[] }[]
  aprobadores: number[]
  pideSku?: boolean
}

/** El formulario arranca con lo que tiene guardado la tarjeta: nada vacío
 *  que tenga valor, y nada elegido que no se haya elegido. */
export function pedidoInicial(t: TarjetaParaCambiar): PedidoEditable {
  const escrito = t.brief.detalle == null ? '' : String(t.brief.detalle)
  return {
    opciones: [...(t.tarea.opciones ?? [])],
    detalles: Object.fromEntries(Object.entries(t.tarea.detalles ?? {}).map(([k, v]) => [k, String(v)])),
    detalle: detalleSinPedido(escrito, t.tarea.pedido),
    vence: t.tarea.vence ?? '',
    // Las que ya tienen algo entregado (o están aprobadas) no se sacan ni se
    // mueven: el servidor tampoco lo deja (plan_de_fases).
    fases: t.fases.map(f => ({ id: f.id, nombre: f.nombre, bloqueada: f.versiones.length > 0 || f.estado === 'aprobada' })),
    aprobadores: [...t.aprobadores],
    ...(t.pideSku !== undefined ? { pideSku: t.pideSku } : {}),
  }
}

/** Si se pidió «Otra cosa»: sin tipo de tarea, lo que se pide va en el
 *  detalle. Una tarjeta sin acción pedida así se guarda como «Otro»
 *  (sin_accion.TIPO_POR_DEFECTO), y al crearla no se ofrece «Otro» (H-182). */
export function esOtraCosa(clave: string | null | undefined, sinAccion: boolean): boolean {
  return !clave || (sinAccion && clave === 'otro')
}

/** Cómo se llama lo que se pidió en «¿Qué se pide?»: el tipo de tarea, o
 *  «Otra cosa» (se dice como se eligió). Sin el catálogo (cargando o falló),
 *  el nombre como lo escribió el servidor en el pedido («Banners: Header…»);
 *  si tampoco, su clave. */
export function nombreDeLoQueSePide(
  clave: string | null | undefined, tipo: Pick<TipoDeTarea, 'nombre'> | null | undefined, sinAccion: boolean,
  pedido?: string | null, opciones: readonly string[] = [],
): string {
  if (esOtraCosa(clave, sinAccion)) return 'Otra cosa'
  if (tipo) return tipo.nombre
  return (opciones.length > 0 ? pedidoDesdeTexto(pedido, opciones)?.tipo : '') || clave || 'Otra cosa'
}

/** Si hay algo para tildar o completar en el tipo (abre el mismo cuadro que
 *  al crearla). En «Tótem» u «Otro», no. */
export function hayQueElegir(tipo: TipoDeTarea | null | undefined): boolean {
  return !!tipo && (tipo.opciones.length > 0 || tipo.otras || tipo.campos.length > 0)
}

/** AAAA-MM-DD → DD/MM/AAAA; lo demás, tal cual. */
function fechaParaLeer(v: string): string {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v)
  return m ? `${m[3]}/${m[2]}/${m[1]}` : v
}

/**
 * Lo que cargó el formulario de antes (el de cada tipo de pieza: medidas,
 * cantidad, fechas, link…) y no tiene lugar en los campos con que se pide
 * ahora: cada dato con el nombre con que se cargó y su valor, para mostrarlo
 * de solo lectura en «Lo que se pidió». Queda guardado como está (el servidor
 * no lo toca si no se manda el brief). El detalle escrito no va: tiene su
 * campo. Pura.
 */
export function loDelFormularioDeAntes(
  tipoPieza: TipoPieza, brief: Record<string, string | number>,
): { nombre: string; valor: string }[] {
  const campos = camposDe(tipoPieza)
  const filas: { nombre: string; valor: string }[] = []
  for (const [clave, v] of Object.entries(brief)) {
    if (clave === 'detalle' || v == null || String(v).trim() === '') continue
    const campo = campos.find(c => c.clave === clave)
    const valor = String(v).trim()
    filas.push({ nombre: campo?.etiqueta ?? clave, valor: campo?.tipo === 'fecha' ? fechaParaLeer(valor) : valor })
  }
  return filas
}

/** Lo que se pidió con un tipo que ya no está en el catálogo: lo tildado y
 *  sus datos tal cual, para leer (no hay con qué armar el cuadro). Pura. */
export function pedidoSinCatalogo(
  opciones: readonly string[], detalles: Record<string, string>,
): { nombre: string; valor: string }[] {
  const filas = opciones.length > 0 ? [{ nombre: 'Lo tildado', valor: opciones.join(', ') }] : []
  for (const [clave, valor] of Object.entries(detalles)) if (valor.trim()) filas.push({ nombre: clave, valor })
  return filas
}

/** Una fecha que el servidor acepta (años 2000 a 2100). */
function fechaRazonable(v: string): boolean {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v)
  return !!m && Number(m[1]) >= 2000 && Number(m[1]) <= 2100
}

const igualLista = <T>(a: readonly T[], b: readonly T[]) => a.length === b.length && a.every((x, i) => x === b[i])

/** Los datos de más sin los vacíos, para comparar. */
function sinVacios(d: Record<string, string>): Record<string, string> {
  return Object.fromEntries(Object.entries(d).map(([k, v]) => [k, v.trim()]).filter(([, v]) => v !== ''))
}

function igualesDatos(a: Record<string, string>, b: Record<string, string>): boolean {
  const x = sinVacios(a)
  const y = sinVacios(b)
  const claves = Object.keys(x)
  return claves.length === Object.keys(y).length && claves.every(k => x[k] === y[k])
}

const clavesDeFases = (fases: FaseEditable[]) => fases.map(f => `${f.id ?? ''}\u0000${f.nombre.trim()}`)

/** Lo que falta para poder guardar, dicho para la persona; null si está
 *  todo. Quiénes aprueban se mira solo si se tocó: la cadena que ya estaba
 *  no frena cambiar el detalle. */
export function faltaEnPedido(
  antes: PedidoEditable, ahora: PedidoEditable, responsableId: number | null, tipo: TipoDeTarea | null,
): string | null {
  if (ahora.fases.length === 0) return 'Agregá al menos una fase.'
  if (ahora.fases.some(f => !f.nombre.trim())) return 'Cada fase necesita un nombre.'
  if (ahora.aprobadores.length === 0) return 'Elegí al menos una persona que apruebe.'
  if (!igualLista(antes.aprobadores, ahora.aprobadores) && responsableId != null && ahora.aprobadores.includes(responsableId)) {
    return 'Quien entrega no puede aprobar su propia pieza.'
  }
  if (tipo) {
    // Como al crearla (linkMaloEn, en FormularioDeTarea).
    const malo = camposVisibles(tipo, ahora.opciones)
      .find(c => c.tipo === 'link' && ahora.detalles[c.clave]?.trim() && !linkValido(ahora.detalles[c.clave]))
    if (malo) return `${tipo.nombre} · ${malo.nombre}: tiene que empezar con https://`
  }
  if (ahora.vence && !fechaRazonable(ahora.vence)) return 'La fecha de vencimiento no parece real: revisá el año.'
  return null
}

/** Lo que viaja al servidor: solo lo que se tocó. */
export type CambiosDelPedido = {
  pedido?: {
    opciones?: string[]
    detalles?: Record<string, string>
    /** null: se borró lo escrito. */
    detalle?: string | null
    /** null: ya no vence. */
    vence?: string | null
  }
  fases?: { id: string | null; nombre: string }[]
  aprobadores?: number[]
  pideSku?: boolean
}

/** Qué cambió entre lo que abrió el formulario y lo que hay ahora; null si
 *  nada. Lo que no se tocó no viaja, y en el servidor queda como está (otra
 *  persona puede haber cambiado eso mientras tanto). Pura. */
export function cambiosDelPedido(antes: PedidoEditable, ahora: PedidoEditable): CambiosDelPedido | null {
  const pedido: NonNullable<CambiosDelPedido['pedido']> = {}
  if (!igualLista(antes.opciones, ahora.opciones)) pedido.opciones = [...ahora.opciones]
  if (!igualesDatos(antes.detalles, ahora.detalles)) pedido.detalles = sinVacios(ahora.detalles)
  if (antes.detalle.trim() !== ahora.detalle.trim()) pedido.detalle = ahora.detalle.trim() || null
  if (antes.vence !== ahora.vence) pedido.vence = ahora.vence || null

  const cambios: CambiosDelPedido = {}
  if (Object.keys(pedido).length > 0) cambios.pedido = pedido
  if (!igualLista(clavesDeFases(antes.fases), clavesDeFases(ahora.fases))) {
    cambios.fases = ahora.fases.map(f => ({ id: f.id ?? null, nombre: f.nombre.trim() }))
  }
  if (!igualLista(antes.aprobadores, ahora.aprobadores)) cambios.aprobadores = [...ahora.aprobadores]
  if (ahora.pideSku !== undefined && ahora.pideSku !== antes.pideSku) cambios.pideSku = ahora.pideSku
  return Object.keys(cambios).length > 0 ? cambios : null
}
