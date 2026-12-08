// Los avisos a elección (Ivan, 08/12/2026: «no quiero que me llegue siempre
// que se cambia, quiero poder marcar cuál quiero notificación y de cuál no
// quiero»). Cada persona tiene una campanita por lista y, en una relacionada,
// una por producto de Tienda Inglesa. Lo del producto manda sobre lo de la
// lista; sin elegir nada, avisa (como siempre). La misma regla que el chequeo
// diario: backend/app/services/avisos_de_listas.py.
//
// El link del mail del resumen (?cambios=<día>) marca y pone primero solo lo
// que avisó: lo apagado no está en el mail, y tampoco se destaca acá.

import { cambioDesde, type ConPrecioAnterior } from './cambios'

export interface ConAvisos {
  /** La campanita de la lista de quien la mira (sin el dato: prendida). */
  avisos?: boolean
  /** Lo que eligió distinto para cada producto de Tienda (la relación), por id. */
  avisos_relaciones?: Record<string, boolean>
}

/** Si la campanita de la lista está prendida. */
export function avisaLaLista(lista: ConAvisos): boolean {
  return lista.avisos ?? true
}

/** Si le avisamos cuando cambia el precio de un producto de la lista (de la
 *  relación `relacionId`, si es de una relacionada). */
export function avisaElProducto(lista: ConAvisos, relacionId?: number | null): boolean {
  if (relacionId != null) {
    const propio = lista.avisos_relaciones?.[String(relacionId)]
    if (propio !== undefined) return propio
  }
  return avisaLaLista(lista)
}

/** Cuántos productos de Tienda eligieron distinto que la campanita de la lista
 *  (para decirlo al lado: «2 productos sin avisos»). */
export function distintosDeLaLista(lista: ConAvisos, relaciones: { id: number }[]): number {
  const deLaLista = avisaLaLista(lista)
  return relaciones.filter((r) => avisaElProducto(lista, r.id) !== deLaLista).length
}

/** La lista con su campanita cambiada: lo de cada producto queda como estaba. */
export function conAvisosDeLaLista<T extends ConAvisos>(lista: T, avisos: boolean): T {
  return { ...lista, avisos }
}

/** La lista con la campanita de un producto cambiada. Si queda igual que la
 *  de la lista, vuelve a seguirla (como lo guarda el servidor). */
export function conAvisosDelProducto<T extends ConAvisos>(lista: T, relacionId: number, avisos: boolean): T {
  const relaciones = { ...(lista.avisos_relaciones ?? {}) }
  if (avisos === avisaLaLista(lista)) delete relaciones[String(relacionId)]
  else relaciones[String(relacionId)] = avisos
  return { ...lista, avisos_relaciones: relaciones }
}

/** Si el producto cambió de precio desde ese día y se avisó (el link del mail
 *  del resumen y de la campanita: lo marcado y primero). */
export function cambioAvisado(
  lista: ConAvisos,
  item: ConPrecioAnterior & { relacion_id?: number | null },
  dia: string,
): boolean {
  return avisaElProducto(lista, item.relacion_id) && cambioDesde(item, dia)
}
