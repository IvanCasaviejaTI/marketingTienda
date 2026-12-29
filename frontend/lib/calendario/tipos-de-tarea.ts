// ---------------------------------------------------------------------------
// Los tipos de tarea (Banners, Email marketing, Mailing, Cenefas…) con las
// opciones que se tildan y sus medidas (16/11/2026).
//
// El catálogo vive en UN solo lugar: backend/app/services/tipos_de_tarea.py.
// La pantalla lo pide al servidor (GET /calendario/tipos-de-tarea) y no tiene
// una copia: agregar una medida es tocar una línea allá. Acá están los tipos
// y lo que la pantalla arma con ellos (el nombre de la tarjeta, la
// descripción), que tiene que dar lo mismo que arma el servidor.
//
// Este archivo es puro (sin React ni '@/') a propósito.
// ---------------------------------------------------------------------------

export type OpcionDeTipo = { nombre: string; medida: string | null }

export type CampoDeTipo = {
  clave: string
  nombre: string
  /** Se elige una de estas (el CTA, el formato del mailing)… */
  opciones?: string[]
  /** …o es un número entre estos (las páginas, los bloques). */
  minimo?: number
  maximo?: number
  /** Solo si se tildó esta opción ("En bloques"). */
  para?: string
  /** …o un texto (con `largo`), un link o una fecha con hora (17/11/2026: la
   *  push lleva título, link de destino y cuándo sale). */
  tipo?: 'texto' | 'link' | 'fechaHora'
  largo?: number
}

/** Un link que el servidor acepta: http o https, sin espacios. */
export function linkValido(texto: string): boolean {
  return /^https?:\/\/\S+$/i.test(texto.trim())
}

/** Cómo se lee un dato: la fecha y hora como "20/11/2026 18:30", como en el
 *  servidor (valor_para_leer); lo demás, tal cual. */
export function valorParaLeer(campo: Pick<CampoDeTipo, 'tipo'>, valor: string | number): string {
  if (campo.tipo === 'fechaHora' && typeof valor === 'string') {
    const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(valor)
    if (m) return `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}`
  }
  return String(valor)
}

export type TipoDeTarea = {
  clave: string
  nombre: string
  opciones: OpcionDeTipo[]
  /** Si se pueden agregar opciones escritas a mano. */
  otras: boolean
  /** La medida del tipo entero, cuando no hay opciones (WhatsApp). */
  medida: string | null
  campos: CampoDeTipo[]
  bajada: string | null
  /** A qué tipo de pieza de las entregas corresponde (banner, mailing…). */
  pieza?: string | null
  /** Solo en esos mundos (Imprenta, Video monitores… son de Redexpres). Sin esto, en todos. */
  mundos?: string[] | null
  /** Si cada archivo que se entrega lleva el SKU del producto (02/12/2026:
   *  Destacados). Un servidor de antes no lo manda. */
  sku?: boolean
}

/** Los tipos que se ofrecen en una acción de ese mundo (18/11/2026: las
 *  piezas de Valentina, solo en Redexpres). Como vale_en en el servidor. */
export function tiposDelMundo<T extends Pick<TipoDeTarea, 'mundos'>>(tipos: T[] | null, mundo: string | null | undefined): T[] | null {
  if (!tipos) return null
  return tipos.filter(t => !t.mundos?.length || (!!mundo && t.mundos.includes(mundo)))
}

/** «Otro»: el tipo que no dice nada de la pieza. Como tipos_de_tarea.GENERICO
 *  en el servidor. */
export const TIPO_GENERICO = 'otro'

/** Los tipos que se ofrecen para elegir en «¿Qué se pide?». En una tarjeta sin
 *  acción no va «Otro»: al lado de «Otra cosa» es lo mismo dicho dos veces
 *  (H-047), y una tarjeta así se nombra con lo que se escribe (H-182). En una
 *  acción sigue estando. */
export function tiposParaElegir<T extends Pick<TipoDeTarea, 'clave'>>(tipos: T[] | null, sinAccion: boolean): T[] | null {
  if (!tipos || !sinAccion) return tipos
  return tipos.filter(t => t.clave !== TIPO_GENERICO)
}

/** Lo tildado, corto para ir en un nombre: "Cocardas", "Cocardas y Dobles",
 *  "Header, Carrito y 3 más". Como resumen_de_opciones en el servidor. */
export function resumenDeOpciones(opciones: readonly string[] | null | undefined): string {
  const vistas = (opciones ?? []).map(o => o.split(/\s+/).filter(Boolean).join(' ')).filter(Boolean)
  if (vistas.length <= 1) return vistas[0] ?? ''
  if (vistas.length === 2) return `${vistas[0]} y ${vistas[1]}`
  return `${vistas[0]}, ${vistas[1]} y ${vistas.length - 2} más`
}

/** "Ciberlunes - Banners" y, con lo tildado, "Ciberlunes - Banners: Cocardas
 *  y Dobles": como lo arma el servidor (nombre_de_tarjeta). H-131 (01/12/2026):
 *  dos pedidos de banners de la misma acción salían con el mismo nombre. */
export function nombreDeTarjeta(
  accion: string, tipo: Pick<TipoDeTarea, 'nombre'> | null | undefined, opciones?: readonly string[] | null,
): string {
  const a = accion.split(/\s+/).filter(Boolean).join(' ')
  if (!tipo) return a
  const base = a ? `${a} - ${tipo.nombre}` : tipo.nombre
  const piezas = resumenDeOpciones(opciones)
  return piezas ? `${base}: ${piezas}` : base
}

/** Para comparar nombres: sin mayúsculas, sin tildes y con los espacios de a uno. */
function claveDeNombre(nombre: string): string {
  return nombre.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().split(/\s+/).filter(Boolean).join(' ')
}

/**
 * De los nombres que se van a crear, los que ya tiene otra tarea de la misma
 * acción (H-172, 18/12/2026): pedir otra vez las mismas piezas armaba el
 * mismo nombre («Verano en casa - Banners: Header y Carrito»), se creaba sin
 * aviso y la agencia veía dos tarjetas iguales. Cada uno una vez, como se
 * escribió. Pura.
 */
export function nombresRepetidos(nuevos: readonly string[], existentes: readonly string[]): string[] {
  const usados = new Set(existentes.map(claveDeNombre).filter(Boolean))
  const vistos = new Set<string>()
  const repetidos: string[] = []
  for (const n of nuevos) {
    const clave = claveDeNombre(n)
    if (!clave || vistos.has(clave)) continue
    vistos.add(clave)
    if (usados.has(clave)) repetidos.push(n.trim())
  }
  return repetidos
}

/** Los campos de más que corresponden a lo tildado (los bloques, solo "En bloques"). */
export function camposVisibles(tipo: TipoDeTarea, opciones: string[]): CampoDeTipo[] {
  return tipo.campos.filter(c => !c.para || opciones.includes(c.para))
}

/** Lo pedido con sus medidas, como lo arma el servidor (descripcion_del_pedido). */
export function descripcionDelPedido(
  tipo: TipoDeTarea | null | undefined, opciones: string[], detalles: Record<string, string | number>,
): string | null {
  if (!tipo) return null
  const medidas = new Map(tipo.opciones.map(o => [o.nombre, o.medida]))
  const lineas: string[] = []
  if (opciones.length) {
    lineas.push(`${tipo.nombre}: ${opciones.map(o => (medidas.get(o) ? `${o} (${medidas.get(o)})` : o)).join(', ')}`)
  } else if (tipo.medida) {
    lineas.push(`${tipo.nombre}: ${tipo.medida}`)
  }
  for (const c of tipo.campos) {
    const v = detalles[c.clave]
    if (v !== undefined && v !== null && v !== '' && (!c.para || opciones.includes(c.para))) lineas.push(`${c.nombre}: ${valorParaLeer(c, v)}`)
  }
  return lineas.join('\n') || null
}

/** Lo pedido para mostrar como lista (18/11/2026, Ivan: "la forma de ver lo
 *  que se pidió está horrenda, deberíamos tener las cosas estilo bullet
 *  list"): el tipo, cada opción tildada con su medida y los datos de más. */
export type PedidoEnLista = {
  tipo: string
  items: { nombre: string; medida: string | null }[]
  datos: { nombre: string; valor: string }[]
}

export function pedidoEnLista(
  tipo: TipoDeTarea | null | undefined, opciones: string[], detalles: Record<string, string | number>,
): PedidoEnLista | null {
  if (!tipo) return null
  const medidas = new Map(tipo.opciones.map(o => [o.nombre, o.medida]))
  const items = opciones.map(o => ({ nombre: o, medida: medidas.get(o) ?? null }))
  const datos: PedidoEnLista['datos'] = []
  if (!opciones.length && tipo.medida) datos.push({ nombre: 'Medida', valor: tipo.medida })
  for (const c of tipo.campos) {
    const v = detalles[c.clave]
    if (v !== undefined && v !== null && v !== '' && (!c.para || opciones.includes(c.para))) {
      datos.push({ nombre: c.nombre, valor: valorParaLeer(c, v) })
    }
  }
  if (!items.length && !datos.length) return null
  return { tipo: tipo.nombre, items, datos }
}

/**
 * Lo mismo que pedidoEnLista, leído del texto del servidor, para cuando no
 * está el catálogo de tipos (cargando, falló o es un tipo viejo). Hasta el
 * 03/12/2026 se mostraba cada renglón como una pieza: las seis piezas en un
 * párrafo en negrita y «CTA: Ver ofertas» como si fuera otra.
 *
 * El texto es el de descripcion_del_pedido: con opciones tildadas, el primer
 * renglón es «Banners: Header (web 1920×416 · mobile 640×260), Carrito»; los
 * que siguen, «CTA: Ver ofertas». Las piezas se leen en el orden de
 * `opciones` (una opción puede tener comas o paréntesis en el nombre). Si el
 * primer renglón no es así, no se adivina: todo va a los datos. `tipo` queda
 * '' si no se sabe. Pura.
 */
export function pedidoDesdeTexto(pedido: string | null | undefined, opciones: readonly string[]): PedidoEnLista | null {
  const lineas = (pedido ?? '').split(/\r?\n/).map(l => l.trim()).filter(Boolean)
  const enDatos = (l: string) => {
    const i = l.indexOf(': ')
    return i > 0 ? { nombre: l.slice(0, i), valor: l.slice(i + 2).trim() } : { nombre: '', valor: l }
  }
  if (opciones.length && lineas.length) {
    const i = lineas[0].indexOf(': ')
    const items = i > 0 ? piezasDelRenglon(lineas[0].slice(i + 2), opciones) : null
    if (items) return { tipo: lineas[0].slice(0, i), items, datos: lineas.slice(1).map(enDatos) }
  }
  if (!lineas.length) return null
  return { tipo: '', items: [], datos: lineas.map(enDatos) }
}

/** «Header (web 1920×416), Carrito» con las opciones ['Header', 'Carrito'] →
 *  cada una con su medida (lo de entre paréntesis después del nombre). null
 *  si el renglón no es exactamente eso. */
function piezasDelRenglon(texto: string, opciones: readonly string[]): PedidoEnLista['items'] | null {
  const items: PedidoEnLista['items'] = []
  let i = 0
  for (const [n, nombre] of opciones.entries()) {
    if (n > 0) {
      if (!texto.startsWith(', ', i)) return null
      i += 2
    }
    if (!nombre || !texto.startsWith(nombre, i)) return null
    i += nombre.length
    let medida: string | null = null
    if (texto.startsWith(' (', i)) {
      // Hasta el paréntesis que cierra este (la medida puede traer otros).
      let abiertos = 0
      let j = i + 1
      for (; j < texto.length; j++) {
        if (texto[j] === '(') abiertos++
        else if (texto[j] === ')' && --abiertos === 0) break
      }
      if (j >= texto.length) return null
      medida = texto.slice(i + 2, j)
      i = j + 1
    }
    items.push({ nombre, medida })
  }
  return i === texto.length ? items : null
}

/** El detalle escrito sin el pedido que el servidor le pone adelante al
 *  crear la tarjeta (config_por_defecto: pedido + "\n" + lo escrito): así no
 *  se lee dos veces lo mismo. Si no empieza con el pedido, entero. */
export function detalleSinPedido(detalle: string | null | undefined, pedido: string | null | undefined): string {
  const texto = (detalle ?? '').trim()
  const antes = (pedido ?? '').trim()
  if (antes && texto.startsWith(antes)) return texto.slice(antes.length).trim()
  return texto
}
