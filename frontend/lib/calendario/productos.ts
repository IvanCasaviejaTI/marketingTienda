/**
 * La lista de productos de una acción (0134). Ivan (30/12/2026): «que en las
 * acciones esté la opción de subir ese Excel, con SKU, descripción, precio de
 * oferta y precio regular». Lo lee el servidor
 * (backend/app/services/calendario_productos.py); acá, lo que se controla
 * antes de mandarlo y cómo se muestra. Puro.
 */
export type ProductoDeLaAccion = { sku: string; descripcion: string; oferta: number | null; regular: number | null }
export type ListaDeProductos = {
  archivo: string
  cantidad: number
  subidoPor: string | null
  subidoAt: string
  productos: ProductoDeLaAccion[]
}

/** Lo mismo que el servidor (MAX_BYTES). */
export const MAX_BYTES_EXCEL = 5 * 1024 * 1024
/** Cuántos se dibujan: con miles, la ficha se pondría lenta. */
export const PRODUCTOS_A_LA_VISTA = 200

/** Por qué no se puede subir, o null si se puede. */
export function problemaConElExcel(nombre: string, tamano: number): string | null {
  if (!/\.xlsx$/i.test(nombre)) return 'Tiene que ser un Excel .xlsx. Si es .xls o .csv, abrilo y guardalo como .xlsx.'
  if (tamano <= 0) return 'El archivo está vacío.'
  if (tamano > MAX_BYTES_EXCEL) return 'El Excel pesa más de 5 MB: dejá solo la hoja con los productos.'
  return null
}

/** «$ 1.299,50», o una raya si el Excel no lo traía. */
export function precioDelProducto(v: number | null): string {
  if (v === null) return '—'
  const conCentavos = Math.round(v * 100) % 100 !== 0
  return `$ ${v.toLocaleString('es-UY', { minimumFractionDigits: conCentavos ? 2 : 0, maximumFractionDigits: 2 })}`
}

/** Los que tienen ese texto en el SKU o en la descripción (sin tildes ni mayúsculas). */
export function buscarProductos(productos: ProductoDeLaAccion[], texto: string): ProductoDeLaAccion[] {
  const plano = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
  const q = plano(texto.trim())
  return q ? productos.filter(p => p.sku.toLowerCase().includes(q) || plano(p.descripcion).includes(q)) : productos
}
