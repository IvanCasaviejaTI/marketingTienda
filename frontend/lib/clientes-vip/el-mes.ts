// Clientes VIP · El mes (29/12/2026): la etapa 1 del «Ecosistema conectado». Ivan (28/12/2026): «la idea es que la
// plataforma tenga casi vida propia, que se conecte todo entre sí: que sepa que este mes hubo X acciones de X cosas…».
// Una herramienta más del submenú de Clientes VIP, después de «¿Qué lo explica?»: lo que pasó en el mes elegido en el
// marco, en una línea de tiempo (los días en el eje, un carril por fuente con su color) y, abajo, la lista de los
// eventos en tarjetas. Las fuentes las arma el servidor (GET /ecosistema/mes, backend/app/services/ecosistema_mes.py):
// las acciones del Calendario, las campañas de la competencia, los cambios de precio de las listas y las acciones de
// Clientes VIP, cada una solo si la persona la puede ver.
//
// Acá va lo puro y probado (lib/clientes-vip/el-mes.test.ts): los tipos de la respuesta, el mes que se mira, los
// carriles (cada evento en el primer renglón libre de su fuente, con un tope de renglones), las columnas de los precios,
// qué días del eje llevan su número, los fines de semana, el resumen de cada fuente y el orden de la lista. Los textos,
// en clientesVip.elMes (es, en y pt).
//
// Los colores de las fuentes son los cuatro primeros de la paleta categórica de dataviz, en su orden fijo (azul,
// naranja, aqua y amarillo: los mismos de COLORES_DE_LAS_PARTES), validados juntos con su script
// (validate_palette.js): en claro contra la tarjeta (#ffffff) pasan todo salvo el contraste del aqua (2,82) y el
// amarillo (2,17), que van siempre con su nombre escrito (la tarjeta de la fuente, el rótulo del carril) y con la lista
// de abajo (la tabla de la línea de tiempo); en oscuro contra #0f172a pasan todo (peor par con daltonismo ΔE 8,4). El
// color sigue a la fuente, nunca al orden: si se oculta una, las demás no cambian de color.

/** Hoy en Montevideo, «AAAA-MM-DD» (como hoyIso de lib/calendario/fechas.ts; acá aparte para que las pruebas de Clientes
 *  VIP compilen solas, sin salir de su carpeta). Pura salvo por la hora. */
export function hoyEnMontevideo(cuando: Date = new Date()): string {
  try {
    const partes = new Intl.DateTimeFormat('en-US', { timeZone: 'America/Montevideo', year: 'numeric', month: '2-digit', day: '2-digit' })
      .formatToParts(cuando)
    const de = (tipo: string) => partes.find((p) => p.type === tipo)?.value ?? ''
    return `${de('year')}-${de('month')}-${de('day')}`
  } catch {
    return cuando.toISOString().slice(0, 10)
  }
}

export const FUENTES = ['calendario', 'competencia', 'precios', 'vip'] as const
export type Fuente = (typeof FUENTES)[number]

/** El color de cada fuente, en claro y en oscuro (ver arriba). */
export const COLOR_DE_FUENTE: Record<Fuente, { claro: string; oscuro: string }> = {
  calendario: { claro: '#2a78d6', oscuro: '#3987e5' },
  competencia: { claro: '#eb6834', oscuro: '#d95926' },
  precios: { claro: '#1baf7a', oscuro: '#199e70' },
  vip: { claro: '#eda100', oscuro: '#c98500' },
}

/** Los canales que manda el servidor (una clave fija; el nombre, en clientesVip.elMes.canal.<clave>). */
export const CANALES = [
  'web-home', 'web-landing', 'fisico', 'email', 'whatsapp', 'push', 'retail-media', 'web-cadena', 'mail', 'sms',
  'llamada', 'cupon', 'otro',
] as const

export type ProductoDelEvento = { nombre: string; nota: string | null }
export type Fuerza = { nivel: 'fuerte' | 'media' | 'suave'; puntos: number; por_que: string }

/** Los números de un evento: cada fuente manda los suyos. */
export type NumerosDelEvento = {
  // El Calendario
  seccion?: string; piezas?: number
  // La competencia
  fuerza?: Fuerza; visto?: [string, string]; dias_visto?: number; de_quien?: string | null
  // Los precios
  cambios?: number; suben?: number; bajan?: number; productos?: number; cadenas?: number
  por_cadena?: { cadena: string; suben: number; bajan: number }[]
  por_lista?: { lista: string; cambios: number }[]
  por_seccion?: { seccion: string; clave: string; suben: number; bajan: number }[]
  sin_seccion?: number; con_catalogo?: boolean
  // Clientes VIP (solo totales)
  recibieron?: number; control?: number; estado?: 'medida' | 'esperando'
}

export type EventoDelMes = {
  id: string; fuente: Fuente
  /** Las fechas recortadas al mes (AAAA-MM-DD) y las de verdad (`inicio` y `fin`, que pueden ser de otro mes). */
  desde: string; hasta: string; empieza_antes: boolean; sigue_despues: boolean; inicio: string; fin: string
  titulo: string; tipo: string; canales: string[]; quien: string | null; detalle: string | null
  /** Los productos de muestra; sin el dato, vacío (la pantalla dice «sin productos»). */
  productos: ProductoDelEvento[]; productos_total: number
  /** Las secciones de Tienda (y la subsección cuando se sabe) y sus claves normalizadas, para la etapa 2. */
  categorias: string[]; claves_categoria: string[]; categorias_por: string | null
  descuento: string | null; numeros: NumerosDelEvento; link: string | null
}

export type InfoDeFuente = {
  eventos: number; estado: 'ok' | 'error'; error?: string
  /** El Calendario: si la persona ve una parte (su alcance). */
  limitado?: boolean
  /** La competencia: cuántos días guardados se leyeron y si hay historial (el Storage). */
  dias_leidos?: number; historial?: boolean
  /** Los precios: cuántas listas ve y si hubo catálogo para las secciones. */
  listas?: number; con_catalogo?: boolean
  /** Un mes viejo con parte en el Drive del Escuadrón que no contestó (backend/app/services/historia.py). */
  aviso?: string
}

/** Lo que devuelve GET /ecosistema/mes. `fuentes` trae solo las que la persona ve. */
export type ElMesVip = {
  mes: string; desde: string; hasta: string; dias: number; hoy: string
  fuentes: Partial<Record<Fuente, InfoDeFuente>>
  eventos: EventoDelMes[]
  categorias: { secciones: string[]; regla: string }
}

// ---------------------------------------------------------------------------
// El mes que se mira
// ---------------------------------------------------------------------------

/** El mes de la vista: el elegido en el marco o, si no, el último cargado de Clientes VIP (el que dice el marco). Sin
 *  datos de Clientes VIP (o si el tablero falló), el mes de hoy en Montevideo. Mientras el tablero no llegó, null: no se
 *  pide un mes para cambiarlo enseguida por otro. Pura. */
export function mesDeLaVista(x: { mes: string | null; ultimoMes: string | null; tableroListo: boolean; hoy?: string }): string | null {
  if (x.mes) return x.mes
  if (x.ultimoMes) return x.ultimoMes
  return x.tableroListo ? (x.hoy ?? hoyEnMontevideo()).slice(0, 7) : null
}

/** Cuántos días tiene el mes «AAAA-MM». Pura. */
export function diasDelMes(mes: string): number {
  const [a, m] = mes.split('-').map(Number)
  return new Date(Date.UTC(a, m, 0)).getUTCDate()
}

/** El número de día de una fecha «AAAA-MM-DD». Pura. */
export function diaDe(fecha: string): number {
  return Number(fecha.slice(8, 10))
}

/** Los días del mes que son sábado o domingo (para el fondo gris de la línea de tiempo). Pura. */
export function finesDeSemana(mes: string): number[] {
  const [a, m] = mes.split('-').map(Number)
  const out: number[] = []
  for (let d = 1; d <= diasDelMes(mes); d++) {
    const dia = new Date(Date.UTC(a, m - 1, d)).getUTCDay()
    if (dia === 0 || dia === 6) out.push(d)
  }
  return out
}

/** Qué días del eje llevan su número, según el ancho de cada día (`paso`, en px): todos si entran (24 px o más), uno
 *  sí y uno no si no tanto, y si no, uno por semana (el 1, el 8, el 15…). El último día del mes va siempre, salvo que
 *  quede pegado al anterior. Pura. */
export function marcasDelEje(dias: number, paso: number): number[] {
  const cada = paso >= 24 ? 1 : paso >= 12 ? 2 : 7
  const out: number[] = []
  for (let d = 1; d <= dias; d += cada) out.push(d)
  const ultimo = out[out.length - 1]
  if (ultimo !== dias && (dias - ultimo) * paso >= 18) out.push(dias)
  return out
}

// ---------------------------------------------------------------------------
// Los carriles de la línea de tiempo
// ---------------------------------------------------------------------------

/** Cuántos renglones se dibujan como mucho en el carril de cada fuente (lo demás queda en la lista, con «y N más»). Los
 *  precios no van en renglones: son una columna por día. */
export const RENGLONES: Record<Exclude<Fuente, 'precios'>, number> = { calendario: 8, competencia: 6, vip: 4 }

export type EventoUbicado = { e: EventoDelMes; d0: number; d1: number; renglon: number }
export type Carril = { fuente: Fuente; renglones: number; eventos: EventoUbicado[]; ocultos: number }

/** El carril de una fuente: cada evento en el primer renglón donde entra (sin pisarse con otro: el día siguiente al fin
 *  del anterior ya entra), del que empieza antes al que empieza después y, el mismo día, el más largo primero. Lo que
 *  no entra en `tope` renglones queda fuera del dibujo y se cuenta en `ocultos`. Pura. */
export function carril(fuente: Fuente, eventos: readonly EventoDelMes[], tope: number): Carril {
  const propios = eventos
    .filter((e) => e.fuente === fuente)
    .map((e) => ({ e, d0: diaDe(e.desde), d1: Math.max(diaDe(e.desde), diaDe(e.hasta)) }))
    .sort((a, b) => a.d0 - b.d0 || b.d1 - a.d1 || a.e.titulo.localeCompare(b.e.titulo) || a.e.id.localeCompare(b.e.id))
  const finDeCadaRenglon: number[] = []
  const ubicados: EventoUbicado[] = []
  let ocultos = 0
  for (const x of propios) {
    let renglon = finDeCadaRenglon.findIndex((fin) => fin < x.d0)
    if (renglon < 0 && finDeCadaRenglon.length < tope) {
      renglon = finDeCadaRenglon.length
      finDeCadaRenglon.push(0)
    }
    if (renglon < 0) {
      ocultos++
      continue
    }
    finDeCadaRenglon[renglon] = x.d1
    ubicados.push({ ...x, renglon })
  }
  return { fuente, renglones: finDeCadaRenglon.length, eventos: ubicados, ocultos }
}

export type ColumnaDePrecios = { dia: number; cambios: number; suben: number; bajan: number; e: EventoDelMes }

/** Las columnas del carril de los precios: una por día con cambios (cuántos, y cuántos suben y bajan) y la más alta,
 *  para la escala (empieza en cero). Pura. */
export function columnasDePrecios(eventos: readonly EventoDelMes[]): { columnas: ColumnaDePrecios[]; maximo: number } {
  const columnas = eventos
    .filter((e) => e.fuente === 'precios')
    .map((e) => ({
      dia: diaDe(e.desde), cambios: e.numeros.cambios ?? 0, suben: e.numeros.suben ?? 0, bajan: e.numeros.bajan ?? 0, e,
    }))
    .sort((a, b) => a.dia - b.dia)
  return { columnas, maximo: columnas.reduce((m, c) => Math.max(m, c.cambios), 0) }
}

/** Las medidas del dibujo (px): el alto de la fila de los días, de cada renglón, de la columna más alta de los precios,
 *  el aire entre carriles y el del nombre del carril cuando va arriba (en el celular). */
export const MEDIDAS = { eje: 24, renglon: 16, barra: 10, altoPrecios: 40, entre: 10, rotulo: 18 } as const

export type CarrilUbicado = {
  f: Fuente
  /** Dónde empieza el carril, cuánto ocupa el nombre arriba (0 si va a la izquierda) y su alto total. */
  arranque: number; rotulo: number; alto: number
  precios: { columnas: ColumnaDePrecios[]; maximo: number } | null
  renglones: Carril | null
}

/** Los carriles de las fuentes que se ven, uno abajo del otro: los precios con sus columnas y las demás con sus
 *  renglones (carril, con el tope de RENGLONES). `arriba`: el nombre de cada carril va arriba de sus marcas. Devuelve los
 *  carriles y el alto de todo el dibujo. Pura. */
export function ubicarCarriles(fuentes: readonly Fuente[], eventos: readonly EventoDelMes[], arriba: boolean): { carriles: CarrilUbicado[]; alto: number } {
  const carriles: CarrilUbicado[] = []
  let y = MEDIDAS.eje + 6
  const rotulo = arriba ? MEDIDAS.rotulo : 0
  for (const f of fuentes) {
    if (f === 'precios') {
      const alto = rotulo + MEDIDAS.altoPrecios + 16
      carriles.push({ f, arranque: y, rotulo, alto, precios: columnasDePrecios(eventos), renglones: null })
      y += alto + MEDIDAS.entre
    } else {
      const c = carril(f, eventos, RENGLONES[f])
      const alto = rotulo + Math.max(1, c.renglones) * MEDIDAS.renglon + 8
      carriles.push({ f, arranque: y, rotulo, alto, precios: null, renglones: c })
      y += alto + MEDIDAS.entre
    }
  }
  return { carriles, alto: Math.max(y, MEDIDAS.eje + 40) }
}

/** La altura de una columna de los precios (px), en una escala que empieza en cero: al menos 2 px si hubo cambios
 *  (un día con pocos no desaparece). Pura. */
export function altoDeColumna(cambios: number, maximo: number, alto: number): number {
  if (!(cambios > 0) || !(maximo > 0)) return 0
  return Math.max(2, Math.round((alto * cambios) / maximo))
}

// ---------------------------------------------------------------------------
// Las fuentes: qué se ve y su resumen
// ---------------------------------------------------------------------------

/** Las fuentes que trajo el servidor (las que la persona ve), en el orden de siempre. Pura. */
export function fuentesDe(datos: Pick<ElMesVip, 'fuentes'>): Fuente[] {
  return FUENTES.filter((f) => datos.fuentes[f] !== undefined)
}

/** Los eventos de las fuentes que no se ocultaron con el filtro. Pura. */
export function visibles(eventos: readonly EventoDelMes[], ocultas: ReadonlySet<Fuente>): EventoDelMes[] {
  return eventos.filter((e) => !ocultas.has(e.fuente))
}

/** Lo que dice la tarjeta de cada fuente, en datos (la pantalla lo escribe en su idioma):
 *  - calendario: los dos tipos de acción con más acciones;
 *  - competencia: en cuántas cadenas y cuántas fuertes;
 *  - precios: cuántos cambios, cuántos suben y bajan, y en cuántos días;
 *  - vip: cuántas medidas y cuántas esperando, y a cuántos clientes llegaron.
 *  Pura. */
export type ResumenDeFuente =
  | { fuente: 'calendario'; n: number; tipos: { tipo: string; n: number }[] }
  | { fuente: 'competencia'; n: number; cadenas: number; fuertes: number }
  | { fuente: 'precios'; n: number; cambios: number; suben: number; bajan: number }
  | { fuente: 'vip'; n: number; medidas: number; esperando: number; recibieron: number }

export function resumenDeFuente(fuente: Fuente, eventos: readonly EventoDelMes[]): ResumenDeFuente {
  const propios = eventos.filter((e) => e.fuente === fuente)
  const n = propios.length
  if (fuente === 'calendario') {
    const cuenta = new Map<string, number>()
    for (const e of propios) cuenta.set(e.tipo, (cuenta.get(e.tipo) ?? 0) + 1)
    const tipos = [...cuenta].map(([tipo, k]) => ({ tipo, n: k })).sort((a, b) => b.n - a.n || a.tipo.localeCompare(b.tipo)).slice(0, 2)
    return { fuente, n, tipos }
  }
  if (fuente === 'competencia') {
    return {
      fuente, n, cadenas: new Set(propios.map((e) => e.quien ?? '')).size,
      fuertes: propios.filter((e) => e.numeros.fuerza?.nivel === 'fuerte').length,
    }
  }
  if (fuente === 'precios') {
    const suma = (k: 'cambios' | 'suben' | 'bajan') => propios.reduce((s, e) => s + (e.numeros[k] ?? 0), 0)
    return { fuente, n, cambios: suma('cambios'), suben: suma('suben'), bajan: suma('bajan') }
  }
  return {
    fuente, n, medidas: propios.filter((e) => e.numeros.estado === 'medida').length,
    esperando: propios.filter((e) => e.numeros.estado !== 'medida').length,
    recibieron: propios.reduce((s, e) => s + (e.numeros.recibieron ?? 0), 0),
  }
}

/** El orden de la lista de una fuente: las campañas de la competencia, la más fuerte primero (después por fecha); lo
 *  demás, por fecha (como viene del servidor). Pura. */
export function ordenDeLaLista(fuente: Fuente, eventos: readonly EventoDelMes[]): EventoDelMes[] {
  const propios = eventos.filter((e) => e.fuente === fuente)
  if (fuente !== 'competencia') return propios
  return [...propios].sort((a, b) => (b.numeros.fuerza?.puntos ?? 0) - (a.numeros.fuerza?.puntos ?? 0)
    || a.desde.localeCompare(b.desde) || a.titulo.localeCompare(b.titulo))
}

/** Cuántos renglones de la lista de una fuente se ven antes de «Ver los N». */
export const A_LA_VISTA = 10

/** Si un evento tiene que quedar a la vista en la lista (está entre los primeros o es el que se tocó en la línea de
 *  tiempo, aunque la lista esté plegada). Pura. */
export function aLaVista(indice: number, abierta: boolean, elegido: boolean): boolean {
  return abierta || elegido || indice < A_LA_VISTA
}

// ---------------------------------------------------------------------------
// Los textos chicos
// ---------------------------------------------------------------------------

/** «3 dic.» o «3–8 dic.» (el mismo mes: los eventos ya vienen recortados al mes), en el idioma de la pantalla. Pura. */
export function textoDeFechas(desde: string, hasta: string, idioma: string | undefined): string {
  const mes = mesCorto(desde, idioma)
  const d0 = diaDe(desde)
  const d1 = diaDe(hasta)
  return d0 === d1 ? `${d0} ${mes}` : `${d0}–${d1} ${mes}`
}

function mesCorto(fecha: string, idioma: string | undefined): string {
  const [a, m] = fecha.split('-').map(Number)
  try {
    return new Intl.DateTimeFormat(idioma || 'es', { month: 'short', timeZone: 'UTC' }).format(new Date(Date.UTC(a, m - 1, 15)))
  } catch {
    return fecha.slice(5, 7)
  }
}

/** Los productos de un evento en una línea: los de muestra y, si hay más, cuántos más. null si no hay (la pantalla dice
 *  «sin productos»). Pura. */
export function productosEnUnaLinea(e: Pick<EventoDelMes, 'productos' | 'productos_total'>): { nombres: string[]; mas: number } | null {
  if (!e.productos.length) return e.productos_total > 0 ? { nombres: [], mas: e.productos_total } : null
  return { nombres: e.productos.map((p) => (p.nota ? `${p.nombre} (${p.nota})` : p.nombre)), mas: Math.max(0, e.productos_total - e.productos.length) }
}

/** El texto que el lector de pantalla lee de la línea de tiempo: el mes y cuántos eventos de cada fuente (los nombres,
 *  ya traducidos). Pura. */
export function resumenParaLeer(mes: string, cuantos: readonly { nombre: string; n: number }[]): string {
  return `${mes}: ${cuantos.map((c) => `${c.nombre} ${c.n}`).join(', ')}`
}
