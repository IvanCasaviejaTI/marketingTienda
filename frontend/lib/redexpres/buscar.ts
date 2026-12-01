/**
 * El buscador de la Planilla de pedidos (H-044). Ivan, 01/12/2026: es «para
 * usuarios como yo o Valentina, que tenemos forma de ver la planilla total»;
 * entre 60 locales, encontrar uno era bajar mirando o Ctrl+F.
 *
 * Sin tildes ni mayúsculas: «maroñas» y «maronas» encuentran «MAROÑAS (366)».
 * Con varias palabras tienen que estar todas, en cualquier orden: «verde
 * costa» encuentra «Costa Verde (600)».
 *
 * Sin imports de fuera de lib/redexpres: lo compila test:redexpres con tsc
 * sin los alias de Next.
 */

export function normalizarParaBuscar(texto: string): string {
  return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase()
}

export function filtrarLocales<T extends { local_nombre: string }>(filas: T[], busqueda: string): T[] {
  const palabras = normalizarParaBuscar(busqueda).split(/\s+/).filter(Boolean)
  if (palabras.length === 0) return filas
  return filas.filter((f) => {
    const nombre = normalizarParaBuscar(f.local_nombre)
    return palabras.every((p) => nombre.includes(p))
  })
}
