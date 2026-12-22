// «Más barato» y las filas de Buscar precios (H-168, 17/12/2026): lo que no
// es pantalla.
//
// Buscando «arroz saman 1kg», el renglón verde decía «Más barato: Arroz
// Blanco SAMAN 500 g en Devoto — $25»: un paquete de la mitad del tamaño, que
// además no estaba en la lista (se elegía de todos los resultados, sin los
// filtros). Quien arma una oferta lee «$25» y compara contra otra cosa. Ahora
// gana solo lo que se ve y, si la búsqueda dice un tamaño, solo ese tamaño.
//
// Y la pestaña «Todas (5244)» contaba sucursales sueltas, mientras la lista
// junta en una fila las sucursales de una cadena con el mismo precio: el
// número de arriba es el de las filas que se ven.

import { leerTamano } from './tamano'

/** Lo mínimo de una fila de resultados que hace falta acá. */
export interface FilaDePrecio {
  tienda: string
  nombre: string | null
  precio: number | null
  moneda: string | null
  relevancia: number
}

// Medio gramo o medio mililitro: «1.5kg» y «1500 g» son lo mismo.
const MISMO_TAMANO = 0.5

/** El peso o el volumen que dice la búsqueda, si dice uno: es el que filtra
 *  «Más barato». «arroz kg» no es un tamaño, es cómo se vende: null. */
export function tamanoBuscado(termino: string): { dimension: 'g' | 'ml'; cantidad: number } | null {
  const buscado = leerTamano(termino ?? '', '')
  if (buscado.porKilo) return null
  if (buscado.g !== undefined) return { dimension: 'g', cantidad: buscado.g }
  if (buscado.ml !== undefined) return { dimension: 'ml', cantidad: buscado.ml }
  return null
}

/** El tamaño buscado como se escribe en el renglón: «1 kg», «500 g»,
 *  «1,5 kg», «3 L», «750 ml». null si la búsqueda no dice uno (el renglón
 *  queda como siempre). */
export function etiquetaDelTamano(termino: string): string | null {
  const t = tamanoBuscado(termino)
  if (!t) return null
  const [grande, chica] = t.dimension === 'g' ? ['kg', 'g'] : ['L', 'ml']
  if (t.cantidad >= 1000) {
    const n = Math.round((t.cantidad / 1000) * 100) / 100
    return `${String(n).replace('.', ',')} ${grande}`
  }
  return `${Math.round(t.cantidad)} ${chica}`
}

/** El más barato de lo que se ve (`visibles`, ya filtrado).
 *  - En la misma moneda que la fila más relevante: U$S 539 no es más barato
 *    que $ 600 (como ya era).
 *  - Si la búsqueda dice un peso o un volumen («1kg», «1,5 L», «6 x 500 ml»),
 *    solo filas de ese mismo tamaño. Sin tamaño, compiten todas.
 *  - `undefined` si no queda ninguna: mejor no decir nada que comparar contra
 *    otro producto. */
export function masBarato<T extends FilaDePrecio>(visibles: T[], termino: string): T | undefined {
  const conPrecio = visibles.filter((r) => r.precio !== null)
  if (conPrecio.length === 0) return undefined
  const monedaRef = [...conPrecio].sort((a, b) => b.relevancia - a.relevancia)[0].moneda
  let candidatas = conPrecio.filter((r) => r.moneda === monedaRef)

  const buscado = tamanoBuscado(termino)
  if (buscado) {
    candidatas = candidatas.filter((r) => {
      const tiene = leerTamano(r.nombre ?? '', r.tienda)[buscado.dimension]
      return tiene !== undefined && Math.abs(tiene - buscado.cantidad) <= MISMO_TAMANO
    })
  }

  let gana: T | undefined
  for (const r of candidatas) {
    if (!gana || (r.precio as number) < (gana.precio as number)) gana = r
  }
  return gana
}

/** Junta las sucursales de una misma cadena con el mismo producto, precio y
 *  moneda en una sola fila (`_sucursales` guarda cada una, para el modal
 *  «×N»). Las filas sin precio nunca se juntan: «mismo precio» no aplica y se
 *  mezclarían productos sin relación. Es la misma clave que usaba la lista. */
export function agruparEnFilas<T extends FilaDePrecio>(items: T[]): (T & { _sucursales: T[] })[] {
  const porGrupo = new Map<string, T & { _sucursales: T[] }>()
  let sinPrecioIdx = 0
  for (const r of items) {
    const key = r.precio !== null && r.nombre
      ? `${r.tienda}::${r.nombre}::${r.precio}::${r.moneda ?? 'UYU'}`
      : `__sin_precio_${sinPrecioIdx++}`
    const existente = porGrupo.get(key)
    if (existente) existente._sucursales.push(r)
    else porGrupo.set(key, { ...r, _sucursales: [r] })
  }
  return Array.from(porGrupo.values())
}
