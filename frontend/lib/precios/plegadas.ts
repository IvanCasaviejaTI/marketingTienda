// Las listas plegadas (Ivan, 08/12/2026: «una persona puede tener más de una
// lista relacionada o más de una lista de monitoreo, por ende la idea sería
// que al inicio las listas estén cerradas o minimizadas y al presionarlas se
// abran»). Cada lista arranca cerrada, con su encabezado. La abre quien la
// toca, o el link que apunta a ella: el del mail de los cambios
// (?cambios=<día>), el de un aviso (?lista=12) o el de un producto
// (?codigo=R-000123, que la busca).

/** Lo que la persona eligió tocando cada encabezado (id de la lista → abierta). */
export type Elegidas = Record<number, boolean>

/** Si la lista se ve abierta: lo que eligió la persona y, si no la tocó, si
 *  la busca el buscador de la pestaña. */
export function estaAbierta(elegidas: Elegidas, id: number, laBusca = false): boolean {
  return elegidas[id] ?? laBusca
}

/** Tocar el encabezado: si se veía abierta, se cierra; si no, se abre. */
export function alternar(elegidas: Elegidas, id: number, seVeiaAbierta: boolean): Elegidas {
  return { ...elegidas, [id]: !seVeiaAbierta }
}

/** Abrir estas listas (las que trae un link, la que se acaba de guardar). */
export function abrir(elegidas: Elegidas, ids: number[]): Elegidas {
  if (ids.every((id) => elegidas[id] === true)) return elegidas
  return { ...elegidas, ...Object.fromEntries(ids.map((id) => [id, true])) }
}

/** El id de la lista que vino en el link («?lista=12»); null si no es un número. */
export function listaDelLink(valor: string | null | undefined): number | null {
  return valor && /^\d{1,9}$/.test(valor) ? Number(valor) : null
}

export type Pestana = 'mias' | 'compartidas' | 'relacionadas' | 'finalizadas'

/** La pestaña donde está una lista. */
export function pestanaDe(lista: { estado: string; es_propia: boolean; tipo?: string }): Pestana {
  if (lista.estado === 'finalizada') return 'finalizadas'
  if (lista.tipo === 'relacionada') return 'relacionadas'
  return lista.es_propia ? 'mias' : 'compartidas'
}
