// Productos de Tienda Inglesa (03/12/2026): lo que no es pantalla.

/** Fotos por ZIP: lo mismo que TOPE_ZIP en backend/app/services/productos_ti.py. */
export const TOPE_ZIP = 200

/**
 * Pegar en el buscador una columna copiada de un Excel. Un <input> de una
 * línea pega los renglones todos juntos («370\n851» queda «370851»), así que
 * los saltos de línea y tabulaciones pasan a ser espacios. Devuelve el texto
 * nuevo y dónde queda el cursor.
 */
export function pegar(valor: string, desde: number, hasta: number, pegado: string): { valor: string; cursor: number } {
  const limpio = pegado.replace(/[\r\n\t]+/g, ' ').trim()
  const antes = valor.slice(0, desde)
  const despues = valor.slice(hasta)
  const separarAntes = antes && !antes.endsWith(' ') && limpio ? ' ' : ''
  const separarDespues = despues && !despues.startsWith(' ') && limpio ? ' ' : ''
  const nuevo = antes + separarAntes + limpio + separarDespues + despues
  return { valor: nuevo, cursor: (antes + separarAntes + limpio).length }
}

/** El texto del botón de las fotos: cuántas van en el ZIP. */
export function textoBajarFotos(total: number): string {
  if (total <= 1) return 'Bajar la foto'
  return total > TOPE_ZIP ? `Bajar fotos (las primeras ${TOPE_ZIP})` : `Bajar las ${total} fotos`
}

/** «03/12 11:40» en la hora de Uruguay. Armado a mano: según la máquina,
 *  toLocaleString('es-UY') da «3/12, 11:40 a. m.» o «03/12 11:40». */
export function horaDeActualizado(iso: string): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const partes = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'America/Montevideo', day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(d)
  const de = (tipo: string) => partes.find(p => p.type === tipo)?.value ?? ''
  return `${de('day')}/${de('month')} ${de('hour')}:${de('minute')}`
}
