// Las herramientas de Clientes VIP (22/12/2026). Ivan: «la comparación de dos grupos estaría buena que se abra en un
// modal, o sea no tiene que estar todo pum para abajo en la misma página… y quizás todo este pedido de loyalty pueda
// extenderse en un pulpo de otras herramientas». La página larga pasa a ser una entrada (el Resumen) y seis
// herramientas, cada una en su sub-ruta: la herramienta queda en la URL (el botón «atrás» funciona y el link se
// comparte) y el filtro general y el mes viajan de una a otra en la búsqueda.
//
// Acá va lo puro y probado (lib/clientes-vip/herramientas.test.ts): la lista, el link de cada una conservando el
// filtro, qué herramienta es una ruta, los links viejos con ancla (#acciones, #detalle-clientes…), abrir y cerrar
// «Comparar» en la búsqueda y las líneas de estado de la entrada. Los nombres y lo que hace cada una, en
// clientesVip.herramientas (es, en y pt): cambiarlos es barato.
//
// La etapa 5 (23/12/2026) suma dos herramientas, en el orden de la pregunta (cómo nos fue → cuándo y por dónde compran
// → qué hacer → qué ofrecer → qué hicimos): «Días y canal» y «Oportunidades». Lo demás de la etapa entra como partes de
// las que ya había (el margen por artículo en Análisis, el cierre del año en Qué hacer, «Cómo se mueven» en Perfil y
// «Costos y gasto total» en Datos), nunca apilado abajo de todo.
//
// La etapa 6 suma dos herramientas: Selección (quiénes serían VIP hoy con la regla de Fidelidad y
// cuánto de la caída viene de la selección) y Loyalty (puntos y canjes, si los que canjean se quedan y Salesforce). Lo
// demás de la etapa entra en las que ya estaban (el peso en la tienda en Análisis, sexo y edad en Perfil y en el
// filtro, la composición de un grupo en Qué hacer, «Otros datos» en Datos): nada apilado abajo de todo.
//
// La página única (28/12/2026). Fidelidad («Ajustes al informe de clientes VIP», 22/12) e Ivan: «nos piden volver a la
// anterior vista que tenía el estudio… todo lo de análisis debería aparecer junto en la misma página». Clientes VIP
// vuelve a ser una sola página (/clientes-vip), como el 22/12: Resumen, ¿Cómo nos fue?, ¿Qué lo explica?, ¿Qué podemos
// hacer?, Oportunidades, Perfil y Detalle. Salen de la pantalla Días y canal, Selección, Loyalty y Acciones (Ivan, 28/12:
// están vacías o no se pidieron; el código queda). Las sub-rutas de antes llevan a su parte de la página (ANCLA_DE): los
// links guardados, los del mail y los de Valentina siguen andando.
//
// Acciones vuelve a tener su página (Ivan, 28/12/2026: «me gusta que se pueda entrar a ver las acciones o el historial…
// cómo sumamos nuevas acciones?»): el registro de lo que se hizo, a quién y cuándo (PAGINAS_PROPIAS).
import type { AccionesVip } from './acciones'
import { hayGrupoB, mesEn, nuevaBusqueda, type Filtro, type InfoDelFiltro, type PerfilVip, type Traducir } from './filtro'
import { numero, plata, type LoyaltyVip, type SeleccionVip } from './tipos'

export const RAIZ = '/clientes-vip'

/** En el orden de la navegación. «resumen» es la entrada (/clientes-vip). */
export const HERRAMIENTAS = [
  'resumen', 'analisis', 'dias', 'que-hacer', 'oportunidades', 'acciones', 'perfil', 'clientes', 'seleccion', 'loyalty', 'datos',
] as const
export type Herramienta = (typeof HERRAMIENTAS)[number]

/** Las herramientas de la grilla de la entrada (todas menos el Resumen, que es la entrada). */
export type HerramientaDeLaGrilla = Exclude<Herramienta, 'resumen'>

/** Las familias de las herramientas (Ivan, 22/12/2026: «la vista de clientes VIP sigue siendo tara… ¿podés animar un
 *  poco con diferentes colores o detalles?»). Cada familia tiene su color (lib/clientes-vip/aspecto.ts) y cada
 *  herramienta, su ícono (components/clientes-vip/aspecto.tsx): una herramienta nueva solo declara su familia acá y su
 *  ícono allá (el type-check obliga a las dos), y hereda la rayita, la pestaña, el botón del celular y la fila del menú.
 *  Son cuatro a propósito: un cuarto color no pasa el piso de visión normal de dataviz; lo que no entra en las tres
 *  con color va a «datos». En este orden se agrupa la grilla cuando hay muchas herramientas. */
export const FAMILIAS = ['entender', 'accionar', 'conocer', 'datos'] as const
export type Familia = (typeof FAMILIAS)[number]

export const FAMILIA: Record<HerramientaDeLaGrilla, Familia> = {
  'analisis': 'entender',
  'dias': 'entender',
  'que-hacer': 'accionar',
  'oportunidades': 'accionar',
  'acciones': 'accionar',
  'perfil': 'conocer',
  'clientes': 'conocer',
  'seleccion': 'entender',
  'loyalty': 'conocer',
  'datos': 'datos',
}

/** Desde cuántas herramientas la grilla y el menú del celular se agrupan por familia, con un título cada una. */
export const AGRUPAR_DESDE = 7

export type GrupoDeLaGrilla<T extends string = HerramientaDeLaGrilla> = { familia: Familia | null; herramientas: T[] }

/** Cómo va la grilla de la entrada (y el menú del celular): con pocas herramientas, un solo grupo sin título; con
 *  AGRUPAR_DESDE o más, un grupo por familia en el orden de FAMILIAS (sin grupos vacíos) y, adentro, en el orden de la
 *  lista. Así la familia también queda dicha en texto, no solo con el color. Pura. */
export function gruposDeLaGrilla<T extends string = HerramientaDeLaGrilla>(
  lista: readonly T[], familiaDe: (h: T) => Familia = (h) => FAMILIA[h as unknown as HerramientaDeLaGrilla],
): GrupoDeLaGrilla<T>[] {
  if (lista.length < AGRUPAR_DESDE) return [{ familia: null, herramientas: [...lista] }]
  return FAMILIAS
    .map((familia) => ({ familia, herramientas: lista.filter((h) => familiaDe(h) === familia) }))
    .filter((g) => g.herramientas.length > 0)
}

/** Las de la grilla, en el orden de la navegación. */
export const DE_LA_GRILLA = HERRAMIENTAS.filter((h): h is HerramientaDeLaGrilla => h !== 'resumen')

/** Qué pestañas entran en la barra de la notebook (la revisión del 22/12/2026: con los íconos, a 768 px «Datos» quedaba
 *  cortada contra el borde y el botón del filtro tapaba «Clientes»; con las herramientas de las etapas 5 y 6 tampoco
 *  iban a entrar a 1366). Si entran todas, todas; si no, las primeras que entran con el botón «Más» al final (abre el
 *  menú con todas) y la de ahora siempre a la vista, en su lugar. `anchos`: lo que mide cada pestaña; `disponible`: el
 *  ancho de la fila; `mas`: lo que mide el botón; `separacion`: el espacio entre una y otra. Devuelve las que se ven
 *  (índices, en orden) y cuántas quedan en «Más». Pura. */
export function pestanasQueEntran(
  anchos: readonly number[], disponible: number, mas: number, separacion: number, actual: number,
): { visibles: number[]; enMas: number } {
  const n = anchos.length
  const mide = (cuales: readonly number[], conMas: boolean) =>
    cuales.reduce((a, i) => a + anchos[i], 0) + (conMas ? mas : 0) + separacion * Math.max(0, cuales.length + (conMas ? 1 : 0) - 1)
  const todas = anchos.map((_, i) => i)
  if (!n || mide(todas, false) <= disponible) return { visibles: todas, enMas: 0 }
  for (let k = n - 1; k >= 1; k--) {
    // Las primeras k; si la de ahora quedó afuera, toma el lugar de la última.
    const cuales = todas.slice(0, k)
    if (actual >= k && actual < n) cuales[k - 1] = actual
    if (mide(cuales, true) <= disponible) return { visibles: cuales, enMas: n - k }
  }
  // Ni una entra con «Más»: la de ahora sola (o la primera) y el resto en «Más».
  const una = actual >= 0 && actual < n ? actual : 0
  return { visibles: [una], enMas: n - 1 }
}

/** Las que usan la etapa 2 (productos y subcategorías): se pide recién cuando se abre una de estas. Desde la página
 *  única, también la entrada (/clientes-vip), que la dibuja entera. */
export const USAN_LA_EXPLICACION: ReadonlySet<Herramienta> = new Set<Herramienta>(['resumen', 'analisis', 'que-hacer', 'perfil', 'datos'])

/** Las partes de la página única, en orden: los id de sus secciones (la barra salta a cada una). Los nombres, en
 *  clientesVip.pagina.partes. */
export const PARTES_DE_LA_PAGINA = ['resumen', 'como-nos-fue', 'que-lo-explica', 'que-hacemos', 'oportunidades', 'perfil', 'detalle'] as const
export type ParteDeLaPagina = (typeof PARTES_DE_LA_PAGINA)[number]

/** Adónde lleva, en la página única, cada herramienta de antes. Las que salieron de la pantalla, a lo más cercano:
 *  Días y canal a ¿Cómo nos fue?, Acciones a ¿Qué podemos hacer?, Loyalty a Perfil y Selección arriba de todo. Clientes y
 *  Datos son desplegables del Detalle (se abren al llegar). null: arriba de todo. */
export const ANCLA_DE: Record<Herramienta, string | null> = {
  'resumen': null,
  'analisis': 'como-nos-fue',
  'dias': 'como-nos-fue',
  'que-hacer': 'que-hacemos',
  'oportunidades': 'oportunidades',
  'acciones': null,
  'perfil': 'perfil',
  'clientes': 'detalle-clientes',
  'seleccion': null,
  'loyalty': 'perfil',
  'datos': 'detalle-calidad',
}

/** Las partes de adentro de una herramienta larga, para saltar a cada una desde la barra (Análisis apila tres: la
 *  revisión del 22/12/2026 vio que, sin eso, para llegar a «Más del mes» había que bajar todo). Son los id de sus
 *  secciones; los nombres, en clientesVip.herramientas.partes. */
export const PARTES: Partial<Record<Herramienta, readonly string[]>> = {
  analisis: ['como-nos-fue', 'que-lo-explica', 'mas-del-mes'],
  dias: ['dia-de-la-semana', 'dia-del-mes', 'canal', 'cada-dia'],
  oportunidades: ['que-ofrecer', 'donde-crecer', 'primera-compra'],
  perfil: ['perfil', 'como-se-mueven', 'microsegmentos'],
  // Etapa 6: las dos herramientas nuevas y Datos, que suma «Costos y gasto total» (etapa 5) y «Otros datos» (etapa 6)
  // entre las cargas y las definiciones.
  seleccion: ['regla', 'hoy', 'caida'],
  loyalty: ['puntos-y-canjes', 'se-quedan', 'salesforce'],
  datos: ['calidad', 'cargas', 'costos-y-gasto', 'otros-datos', 'definiciones'],
}

/** El parámetro de la búsqueda que deja abierta la ventana de «Comparar dos grupos». */
export const COMPARAR = 'comparar'

/** La ruta de una herramienta. Pura. */
export function rutaDe(h: Herramienta): string {
  return h === 'resumen' ? RAIZ : `${RAIZ}/${h}`
}

/** Qué herramienta es una ruta (null: no es de Clientes VIP o no existe). Pura. */
export function herramientaDeLaRuta(ruta: string | null | undefined): Herramienta | null {
  const limpia = (ruta ?? '').split(/[?#]/)[0].replace(/\/+$/, '')
  if (limpia === RAIZ) return 'resumen'
  if (!limpia.startsWith(`${RAIZ}/`)) return null
  const resto = limpia.slice(RAIZ.length + 1)
  return resto !== 'resumen' && (HERRAMIENTAS as readonly string[]).includes(resto) ? (resto as Herramienta) : null
}

/** Las que tienen su página aparte (las demás son partes de /clientes-vip). */
export const PAGINAS_PROPIAS: ReadonlySet<Herramienta> = new Set<Herramienta>(['acciones'])

/** El link a una herramienta con el mes y el filtro de ahora (y el grupo B de «Comparar», para la próxima vez). La
 *  ventana de «Comparar» no viaja: se abre donde se pidió. Desde la página única (28/12/2026) todas llevan a
 *  /clientes-vip, a su parte (ANCLA_DE) o a la que se pida. Pura. */
export function linkA(h: Herramienta, busqueda: string, ancla?: string | null): string {
  const p = new URLSearchParams(busqueda.replace(/^\?/, ''))
  p.delete(COMPARAR)
  const q = p.toString()
  const a = ancla ?? ANCLA_DE[h]
  return `${PAGINAS_PROPIAS.has(h) ? rutaDe(h) : RAIZ}${q ? `?${q}` : ''}${a ? `#${a}` : ''}`
}

/** Si la ventana de «Comparar» está abierta en el link. Pura. */
export function comparaAbierto(params: { get(k: string): string | null }): boolean {
  return params.get(COMPARAR) === '1'
}

/** La búsqueda con la ventana de «Comparar» abierta o cerrada; lo demás (el mes, el filtro, el grupo B) queda igual.
 *  Pura. */
export function conComparar(busqueda: string, abierta: boolean): string {
  const p = new URLSearchParams(busqueda.replace(/^\?/, ''))
  if (abierta) p.set(COMPARAR, '1')
  else p.delete(COMPARAR)
  return p.toString()
}

/** La búsqueda para abrir «Comparar»: la de ahora con la ventana abierta y, si el link no trae un grupo B, el que se
 *  eligió la última vez (queda para la próxima, cierre como se cierre la ventana). Pura. */
export function busquedaAlAbrirComparar(busqueda: string, bRecordado: Filtro | null): string {
  const p = new URLSearchParams(busqueda.replace(/^\?/, ''))
  const conB = !bRecordado || hayGrupoB(p) ? p.toString() : nuevaBusqueda(p.toString(), { b: bRecordado })
  return conComparar(conB, true)
}

/** Adónde lleva cada ancla vieja en la página única (los links compartidos y los que alguien tenga guardados): la de la
 *  página de antes del 22/12 y las partes de las herramientas que ya no están. `ancla`: la parte nueva (null: arriba de
 *  todo); `comparar`: abre la ventana. Las que siguen existiendo en la página (como-nos-fue, detalle-calidad…) no están:
 *  se quedan como vienen. */
export const ANCLAS_VIEJAS: Record<string, { ancla: string | null; comparar?: boolean; pagina?: Herramienta }> = {
  'acciones': { ancla: null, pagina: 'acciones' },
  'comparar': { ancla: 'perfil', comparar: true },
  'mas-del-mes': { ancla: 'detalle' },
  'detalle-donde': { ancla: 'detalle' },
  'detalle-indicadores': { ancla: 'detalle' },
  'detalle-informe': { ancla: 'detalle' },
  'detalle-microsegmentos': { ancla: 'perfil' },
  'microsegmentos': { ancla: 'perfil' },
  'como-se-mueven': { ancla: 'perfil' },
  'detalle-definiciones': { ancla: 'detalle-calidad' },
  'definiciones': { ancla: 'detalle-calidad' },
  'calidad': { ancla: 'detalle-calidad' },
  'cargas': { ancla: 'detalle-calidad' },
  'lista': { ancla: 'detalle-clientes' },
  'expuestos': { ancla: 'detalle-clientes' },
}

/** El link nuevo para un link viejo con ancla (/clientes-vip?canal=ecommerce#acciones →
 *  /clientes-vip?canal=ecommerce#que-hacemos), con su mes y su filtro. null: se queda como está (sin ancla o una que la
 *  página tiene). Pura. */
export function deAnclaVieja(hash: string, busqueda: string): string | null {
  const destino = ANCLAS_VIEJAS[hash.replace(/^#/, '')]
  if (!destino) return null
  const b = destino.comparar ? conComparar(busqueda, true) : busqueda
  const p = new URLSearchParams(b.replace(/^\?/, ''))
  const q = p.toString()
  return `${destino.pagina ? rutaDe(destino.pagina) : RAIZ}${q ? `?${q}` : ''}${destino.ancla ? `#${destino.ancla}` : ''}`
}

/** Lo que la entrada sabe sin pedir nada nuevo: lo que ya llegó para el encabezado, el filtro y el Resumen. Lo
 *  opcional lo usan los números y los mini gráficos de las tarjetas (lib/clientes-vip/tarjetas.ts): también ya llegó
 *  (el informe del mes, el perfil y el tablero que pide el proveedor). */
export type LoQueYaLlego = {
  gestion: {
    mes: string; anterior: string; ultimo_mes: string; resumen: { venta: { ahora: number; variacion: number | null } }
    grupos: { nombre?: string; clientes: number | null; venta_en_juego?: number | null; falta: string | null }[]
    expuestos: unknown[]
    calidad: { avisos: unknown[] }; filtro?: InfoDelFiltro | null
    /** La venta de cada mes (del grupo, con filtro). */
    serie?: { mes: string; venta: number }[]
  } | null
  acciones: AccionesVip | null
  /** El total del tablero (todos los VIP), sus cargas y los meses cargados. */
  tablero: { clientes: number; cargas: unknown[]; ultimo_mes: string | null; meses?: { mes: string }[] } | null
  /** El grupo del filtro (del informe o del perfil), si hay filtro. */
  grupo: InfoDelFiltro | null
  hayFiltro: boolean
  /** El perfil del mes y del filtro de ahora (null mientras llega o si es de otro pedido). */
  perfil?: PerfilVip | null
  /** El filtro general de ahora. */
  filtro?: Filtro | null
  /** false mientras `gestion` es el informe del pedido de antes (todavía llega el del filtro o el mes nuevo). */
  informeAlDia?: boolean
  /** El mes que se mira ahora. */
  mes?: string | null
  /** Las líneas de las dos herramientas de la etapa 5, de lo que ya está guardado (lib/clientes-vip/etapa5.ts,
   *  lineasDeEstadoE5): si no se abrieron, sin línea. */
  etapa5?: { dias: string | null; oportunidades: string | null }
  /** Etapa 6: lo de Selección y de Loyalty, solo si ya llegó (la entrada no lo pide). */
  seleccion?: SeleccionVip | null
  loyalty?: LoyaltyVip | null
}

/** La línea de estado de cada tarjeta de la entrada, en el idioma de la pantalla; null si todavía no llegó lo que la
 *  arma (la tarjeta va sin línea, no con un número inventado). Pura. */
export function lineasDeEstado(t: Traducir, idioma: string | undefined, x: LoQueYaLlego): Record<Exclude<Herramienta, 'resumen'>, string | null> {
  const g = x.gestion
  const k = (clave: string, valores?: Record<string, unknown>) => t(`clientesVip.herramientas.estado.${clave}`, valores)
  const cuantos = (n: number, uno: string, varios: string) => k(n === 1 ? uno : varios, { n: numero(n) })

  let analisis: string | null = null
  if (g) {
    const v = g.resumen.venta
    const anterior = mesEn(g.anterior, idioma)
    // Arranca con el mes: con mayúscula («Noviembre 2026: …»).
    const mes = mesEn(g.mes, idioma).replace(/^./, (c) => c.toUpperCase())
    analisis = v.variacion === null
      ? k('analisisSinCambio', { mes, venta: plata(v.ahora) })
      : k(v.variacion >= 0 ? 'analisisSube' : 'analisisBaja',
          { mes, venta: plata(v.ahora), pct: numero(Math.abs(v.variacion), 1), anterior })
  }

  let queHacer: string | null = null
  if (g) {
    const grupos = g.grupos.filter((x) => !x.falta && (x.clientes ?? 0) > 0).length
    const partes = [cuantos(grupos, 'grupo', 'grupos')]
    if (g.expuestos.length) partes.push(cuantos(g.expuestos.length, 'expuesto', 'expuestos'))
    queHacer = partes.join(' · ')
  }

  let acciones: string | null = null
  const d = x.acciones
  if (d) {
    if (d.preparando) acciones = k('accionesPreparando')
    else if (!d.acciones.length) acciones = k('accionesNinguna')
    else {
      const por = (e: string) => d.acciones.filter((a) => a.estado === e).length
      const partes: string[] = []
      if (por('esperando')) partes.push(k('accionesEsperando', { n: numero(por('esperando')) }))
      if (por('medida')) partes.push(cuantos(por('medida'), 'accionMedida', 'accionesMedidas'))
      if (por('anulada')) partes.push(cuantos(por('anulada'), 'accionAnulada', 'accionesAnuladas'))
      acciones = partes.join(' · ')
    }
  }

  // Sin filtro, sobre todos los VIP del tablero; con filtro, sobre los del grupo (cuando ya llegó).
  const clientes = x.hayFiltro ? x.grupo?.clientes ?? null : x.tablero?.clientes ?? null
  const perfil = clientes === null ? null
    : x.hayFiltro ? cuantos(clientes, 'perfilGrupoUno', 'perfilGrupo') : cuantos(clientes, 'perfilTodosUno', 'perfilTodos')
  let lista: string | null = null
  if (clientes !== null) {
    lista = cuantos(clientes, 'clienteUno', 'clientes')
    if (g?.expuestos.length) lista += ` · ${k('primeros', { n: numero(Math.min(10, g.expuestos.length)) })}`
  }

  let datos: string | null = null
  const ultimo = x.tablero?.ultimo_mes ?? g?.ultimo_mes ?? null
  if (ultimo) {
    const partes = [k('datosHasta', { mes: mesEn(ultimo, idioma) })]
    if (g) partes.push(g.calidad.avisos.length ? cuantos(g.calidad.avisos.length, 'aviso', 'avisos') : k('sinAvisos'))
    if (x.tablero?.cargas.length) partes.push(cuantos(x.tablero.cargas.length, 'carga', 'cargas'))
    datos = partes.join(' · ')
  }

  // Selección y Loyalty: solo si ya se abrieron (la entrada no pide nada de más). Lo que falta, lo que calcula o falló,
  // en una palabra; si no, lo principal.
  const deUnCalculo = (x: { aca_va?: string | null; calculando?: boolean; fallo?: boolean } | null | undefined) =>
    !x ? null : x.aca_va ? k('acaVa') : x.calculando ? k('calculando') : x.fallo ? k('fallo') : undefined
  const sel = x.seleccion
  let seleccion = deUnCalculo(sel)
  if (seleccion === undefined) {
    seleccion = sel?.hoy
      ? k('seleccion', { salen: numero(sel.hoy.saldrian.clientes), entran: numero(sel.hoy.entrarian.clientes) })
      : null
  }
  const loy = x.loyalty
  let loyalty = deUnCalculo(loy)
  if (loyalty === undefined) {
    const ultimo = loy?.meses?.length ? loy.meses[loy.meses.length - 1] : null
    loyalty = ultimo && ultimo.pct_activos_que_canjearon !== null
      ? k('loyalty', { pct: `${numero(ultimo.pct_activos_que_canjearon, 1)}%`, mes: mesEn(ultimo.mes, idioma) })
      : loy?.cobertura ? k('loyaltyCobertura', { desde: mesEn(loy.cobertura.desde, idioma), hasta: mesEn(loy.cobertura.hasta, idioma) })
      : null
  }

  return {
    'analisis': analisis, 'dias': x.etapa5?.dias ?? null, 'que-hacer': queHacer, 'oportunidades': x.etapa5?.oportunidades ?? null,
    'acciones': acciones, 'perfil': perfil, 'clientes': lista, 'seleccion': seleccion, 'loyalty': loyalty, 'datos': datos,
  }
}

/** Cuántas respuestas de «Comparar» y de la lista de clientes se guardan (al ir y volver no se piden de nuevo). */
export const MAX_GUARDADAS = 20

/** Guarda una respuesta por la clave de su pedido, como la última usada; si pasan de `max`, se van las más viejas.
 *  Devuelve un mapa nuevo (para el estado de React). Pura. */
export function guardarRespuesta<T>(mapa: ReadonlyMap<string, T>, clave: string, valor: T, max = MAX_GUARDADAS): Map<string, T> {
  const nuevo = new Map(mapa)
  nuevo.delete(clave)
  nuevo.set(clave, valor)
  for (const k of nuevo.keys()) {
    if (nuevo.size <= max) break
    nuevo.delete(k)
  }
  return nuevo
}

/** La clave de un pedido de la lista de clientes: el filtro, la búsqueda, el orden, el mes, la página y la vuelta
 *  (`version` sube con cada carga). Pura. */
export function claveDeLaLista(x: { filtro: string; buscar: string; orden: string; mes: string | null; pagina: number; version: number }): string {
  return `${x.filtro}|${x.buscar}|${x.orden}|${x.mes ?? ''}|${x.pagina}|${x.version}`
}

/** La clave de una comparación: el mes, los dos grupos y la vuelta. Pura. */
export function claveDeLaComparacion(mes: string | null, claveA: string, claveB: string, version: number): string {
  return `${mes ?? ''}|${claveA}|${claveB}|${version}`
}

/** La ventana de la carga se puede cerrar mientras lee el archivo (la lectura pasa entera en la computadora: cortarla
 *  no deja nada a medias en el servidor); solo se traba mientras sube. Pura. */
export function cargaTrabada(paso: string): boolean {
  return paso === 'subiendo'
}

/** El mes de la etapa 2: el elegido o, si no, el último del tablero o del informe, pero solo si están al día. Después
 *  de una carga, el tablero y el informe de antes dicen el mes anterior: pedir con ese mes era un pedido de más (la
 *  explicación del mes viejo con la vuelta nueva). Pura. */
export function mesDeLaExplicacion(x: { mes: string | null; tablero: string | null; tableroAlDia: boolean; informe: string | null; informeAlDia: boolean }): string | null {
  return x.mes ?? (x.tableroAlDia ? x.tablero : null) ?? (x.informeAlDia ? x.informe : null) ?? null
}

/** Qué dice una parte que sale del informe del mes cuando el informe no está: se arma, el filtro todavía no se puede
 *  usar en ese mes (409: el perfil se está armando, y se vuelve a pedir solo), el filtro trae algo que ese mes no
 *  existe (400) o falló. Antes decía «no se pudo armar» justo abajo del aviso de que se estaba armando. Pura. */
export type FaltaElInforme = 'armando' | 'esperaElFiltro' | 'noSePuedeConElFiltro' | 'fallo'
export function faltaElInforme(x: { error: boolean; delFiltro: boolean; status: number | null }): FaltaElInforme {
  if (!x.error) return 'armando'
  if (x.delFiltro && x.status === 409) return 'esperaElFiltro'
  if (x.delFiltro) return 'noSePuedeConElFiltro'
  return 'fallo'
}

/** Cada cuánto se vuelve a pedir el informe y el perfil mientras el perfil del mes se arma (409). */
export const ESPERA_DEL_PERFIL_MS = 20_000

/** Si hay que volver a pedir solo: el perfil del mes se está armando (409), para el informe con filtro o para el
 *  perfil. Pura. */
export function hayQueVolverAPedir(informe: { status: number | null; delFiltro: boolean } | null, perfilEspera: boolean): boolean {
  return perfilEspera || (!!informe && informe.delFiltro && informe.status === 409)
}

/** Dónde queda la página al cambiar de herramienta. Con «atrás», donde estaba. En el celular, donde empieza la barra
 *  de las herramientas (que queda fija): lo de la herramienta se ve en la primera pantalla, sin bajar (antes arrancaba
 *  abajo del título, el mes, los botones, la grilla y el filtro: a 786 px en una pantalla de 664). En la notebook todo
 *  eso entra en la primera pantalla: arriba, o donde empieza la barra si ya se había bajado más. Pura. */
export function scrollAlCambiar(x: { celular: boolean; ahora: number; barra: number; volver?: number }): number {
  if (x.volver !== undefined) return x.volver
  return x.celular ? x.barra : Math.min(x.ahora, x.barra)
}
