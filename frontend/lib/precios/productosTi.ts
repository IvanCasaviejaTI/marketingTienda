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

const DIA_EN_URUGUAY = new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/Montevideo', year: 'numeric', month: '2-digit', day: '2-digit',
})

/**
 * «hoy a las 11:40», «ayer a las 11:40» o «el 28/12 a las 11:40», en la hora
 * de Uruguay (01/01/2027). Uruguay no cambia la hora: el día anterior es 24 h antes.
 */
export function cuandoFue(iso: string, ahora: Date = new Date()): string {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return ''
  const [fecha, hora] = horaDeActualizado(iso).split(' ')
  const dia = DIA_EN_URUGUAY.format(d)
  if (dia === DIA_EN_URUGUAY.format(ahora)) return `hoy a las ${hora}`
  if (dia === DIA_EN_URUGUAY.format(new Date(ahora.getTime() - 86_400_000))) return `ayer a las ${hora}`
  return `el ${fecha} a las ${hora}`
}

/**
 * De dónde sale lo que se ve y de cuándo (01/01/2027: el feed del e-commerce
 * no contesta desde el 29/12). Lo mismo que ORIGEN_* en
 * backend/app/services/productos_ti.py. `aviso` es true cuando no es el feed:
 * la pantalla lo muestra en ámbar.
 */
export function deDondeSale(origen: string | undefined, iso: string, ahora: Date = new Date()): { texto: string; aviso: boolean } {
  const cuando = cuandoFue(iso, ahora)
  if (origen === 'copia') {
    return { texto: `De la copia guardada del catálogo del e-commerce, ${cuando}: el e-commerce no contesta.`, aviso: true }
  }
  if (origen === 'web') {
    return { texto: `De la web de Tienda, ${cuando}. Sin precio: la web no se lo muestra a la plataforma.`, aviso: true }
  }
  return { texto: `Del catálogo del e-commerce, ${cuando}.`, aviso: false }
}

/** Solo números (un SKU o una lista): lo que se puede buscar en la web cuando no hay catálogo. */
export function sonSkus(texto: string): boolean {
  return /^[\d\s,;]+$/.test(texto.trim()) && /\d/.test(texto)
}

// ── La ficha (07/12/2026) ────────────────────────────────────────────────────
// El número de cada cadena para cada SKU: backend/app/services/fichas.py.

const NOMBRE_DE_GRUPO: Record<string, string> = { GDU: 'GDU (Disco, Devoto, Géant)', ElDorado: 'El Dorado' }

/** El nombre de la cadena en la ficha: GDU es un solo número para Disco, Devoto y Géant. */
export function nombreDeGrupo(grupo: string): string {
  return NOMBRE_DE_GRUPO[grupo] ?? grupo
}

/** Cómo se confirmó (lo mismo que COMO_SE_CONFIRMO en fichas.py). */
export const COMO_EN_LA_FICHA: Record<string, string> = {
  persona: 'Lo confirmó una persona',
  ia: 'Valentina con las fotos',
  foto: 'Mismo código y misma foto',
  codigo: 'Mismo código de barras',
  revisar: 'Para revisar',
  parecido: 'Por parecido (sin confirmar)',
}

/** El link a la publicación, solo si es web (un «javascript:» no se abre). */
export function linkWeb(url: string | null | undefined): string | undefined {
  return url && /^https?:\/\//i.test(url) ? url : undefined
}

/**
 * El link al producto en la web de Tienda Inglesa, armado con el SKU (Ivan,
 * 08/12/2026: «el link constructor de tienda inglesa es así
 * http://tiendainglesa.com.uy/.p? después del signo ponés el sku y te forma el
 * link real»): el sitio redirige a la página del producto. Sin SKU, nada.
 */
export function linkDeTienda(sku: string | number | null | undefined): string | undefined {
  const limpio = String(sku ?? '').trim()
  return /^\d+$/.test(limpio) ? `https://www.tiendainglesa.com.uy/.p?${limpio}` : undefined
}
