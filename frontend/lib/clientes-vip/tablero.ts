// La estética de tablero de Clientes VIP (28/12/2026, tercera vuelta). Ivan: «no todo tiene que ser listas y palabras,
// las cosas en tarjetas con números y algunos colores están buenas para distinguir. Basate en la estética de Looker
// Studio», y, mirando ¿Qué podemos hacer?: «está horrendo, no se ven las divisiones de las diferentes secciones; ese es
// el contraste que debería lograr con los colores y el diseño».
//
// Acá va lo puro y probado (tablero.test.ts) de esa vuelta: qué color lleva cada estado, cada nivel y cada tipo de grupo
// (un solo lugar para toda la sección, siempre con el mismo significado), el chip de una variación (con flecha y signo:
// nunca solo el color), el minigráfico de un indicador, los números chicos de las tres preguntas del Resumen (sacados
// de los mismos datos que arman la frase), el orden y la escala del gráfico de aporte (barras que salen de un cero
// común) y los indicadores de Clientes. No se agrega ni se saca información: cambia la forma.
//
// Los colores: pocos y siempre con el mismo sentido. Verde = bien o crece; ámbar = atención; naranja = en riesgo o se
// dejó; rojo = riesgo alto, perdido o cae; azul, violeta y magenta = identidad (un tipo, no un juicio: son los tonos de
// las familias de lib/clientes-vip/aspecto.ts); gris = neutro. Cada chip lleva su palabra y, si mide algo, su número:
// el color acompaña, nunca dice algo solo.
import type { BarraDeCascada } from './explicacion'
import type { Factor, Gestion } from './gestion'
import { NOMBRE_DEL_FACTOR, cambio, comoNosFue, plataConSigno, porcentaje, puntosDelMargen, queHacemos, queLoExplica } from './gestion'
import { mesLargo, numero, plata } from './tipos'

// ---------------------------------------------------------------------------
// Los matices: un color con sentido, definido una vez
// ---------------------------------------------------------------------------

export const MATICES = ['verde', 'ambar', 'naranja', 'rojo', 'azul', 'violeta', 'magenta', 'gris'] as const
export type Matiz = (typeof MATICES)[number]

/** Un matiz en un modo: el fondo y el borde del chip, su texto y la marca (el puntito, la rayita de acento de la
 *  tarjeta, la barra de un medidor). */
export type ColoresDelMatiz = { fondo: string; texto: string; borde: string; marca: string }

/** Los colores de cada matiz, en claro y en oscuro (los de Tailwind: 50/800/200/600 en claro; 950/300/800/400 en
 *  oscuro; el azul, el violeta y el magenta llevan de marca el tono de su familia). El texto pasa 4,5:1 contra su fondo
 *  y la marca, 3:1 contra la tarjeta (tablero.test.ts). */
export const COLOR_DEL_MATIZ: Record<Matiz, { claro: ColoresDelMatiz; oscuro: ColoresDelMatiz }> = {
  verde: {
    claro: { fondo: '#ecfdf5', texto: '#065f46', borde: '#a7f3d0', marca: '#059669' },
    oscuro: { fondo: '#022c22', texto: '#6ee7b7', borde: '#065f46', marca: '#34d399' },
  },
  ambar: {
    claro: { fondo: '#fffbeb', texto: '#92400e', borde: '#fde68a', marca: '#d97706' },
    oscuro: { fondo: '#451a03', texto: '#fcd34d', borde: '#92400e', marca: '#fbbf24' },
  },
  naranja: {
    claro: { fondo: '#fff7ed', texto: '#9a3412', borde: '#fed7aa', marca: '#ea580c' },
    oscuro: { fondo: '#431407', texto: '#fdba74', borde: '#9a3412', marca: '#fb923c' },
  },
  rojo: {
    claro: { fondo: '#fef2f2', texto: '#991b1b', borde: '#fecaca', marca: '#dc2626' },
    oscuro: { fondo: '#450a0a', texto: '#fca5a5', borde: '#991b1b', marca: '#f87171' },
  },
  azul: {
    claro: { fondo: '#eff6ff', texto: '#1e40af', borde: '#bfdbfe', marca: '#2a78d6' },
    oscuro: { fondo: '#172554', texto: '#93c5fd', borde: '#1e40af', marca: '#3987e5' },
  },
  violeta: {
    claro: { fondo: '#f5f3ff', texto: '#5b21b6', borde: '#ddd6fe', marca: '#7c3aad' },
    oscuro: { fondo: '#2e1065', texto: '#c4b5fd', borde: '#5b21b6', marca: '#9457bd' },
  },
  magenta: {
    claro: { fondo: '#fdf2f8', texto: '#9d174d', borde: '#fbcfe8', marca: '#b0175f' },
    oscuro: { fondo: '#500724', texto: '#f9a8d4', borde: '#9d174d', marca: '#db4781' },
  },
  gris: {
    claro: { fondo: '#f1f5f9', texto: '#334155', borde: '#cbd5e1', marca: '#64748b' },
    oscuro: { fondo: '#1e293b', texto: '#e2e8f0', borde: '#475569', marca: '#94a3b8' },
  },
}

/** Las variables del matiz para el style del elemento que lleva `data-vip-matiz` (globals.css elige claro u oscuro y
 *  deja --m-fondo, --m-texto, --m-borde y --m-marca). Pura. */
export function variablesDelMatiz(m: Matiz): Record<string, string> {
  const { claro, oscuro } = COLOR_DEL_MATIZ[m]
  return {
    '--mf-c': claro.fondo, '--mt-c': claro.texto, '--mb-c': claro.borde, '--mm-c': claro.marca,
    '--mf-o': oscuro.fondo, '--mt-o': oscuro.texto, '--mb-o': oscuro.borde, '--mm-o': oscuro.marca,
  }
}

const llave = (s: string) => s.normalize('NFKD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim().replace(/[\s_]+/g, ' ')

/** El estado de un cliente: el mismo color en la lista, en los indicadores, en el perfil y en la ficha. */
export const MATIZ_DEL_ESTADO: Record<string, Matiz> = {
  creciendo: 'verde', estable: 'gris', nuevo: 'azul', bajando: 'ambar', 'en riesgo': 'naranja', perdido: 'rojo',
}

/** El matiz de un estado, venga con su nombre («En riesgo») o con su valor corto («en_riesgo»). Lo que no es un estado
 *  conocido, gris. Pura. */
export function matizDelEstado(estado: string | null | undefined): Matiz {
  return (estado && MATIZ_DEL_ESTADO[llave(estado)]) || 'gris'
}

/** «La compraría igual: Alta / Media / Baja» (la probabilidad de que la compre SIN oferta). «Baja» es donde la oferta
 *  más puede sumar: va en verde; «Media», en ámbar; «Alta» (la compraría igual), en gris; sin medir, gris. Pura. */
export function matizDelNivel(nivel: string | null | undefined): Matiz {
  const n = nivel ? llave(nivel) : ''
  return n === 'baja' ? 'verde' : n === 'media' ? 'ambar' : 'gris'
}

/** El tipo de una oferta es identidad (no un juicio): los tres tonos de familia, en orden fijo. */
export const MATIZ_DE_LA_OFERTA: Record<'compra_de_menos' | 'puente' | 'volver', Matiz> = {
  compra_de_menos: 'azul', puente: 'violeta', volver: 'magenta',
}

export type TipoDeGrupo = 'riesgo' | 'frecuencia' | 'dejaron' | 'descubrieron' | 'otro'

/** Qué tipo de grupo para accionar es, por su clave («riesgo», «frecuencia», «dejaron:FRESCOS»…). Pura. */
export function tipoDeGrupo(clave: string): TipoDeGrupo {
  if (clave === 'riesgo' || clave === 'frecuencia') return clave
  if (clave.startsWith('dejaron:')) return 'dejaron'
  if (clave.startsWith('descubrieron:')) return 'descubrieron'
  return 'otro'
}

/** El acento de cada tipo de grupo: riesgo en rojo, frecuencia en ámbar, categoría dejada en naranja y descubierta en
 *  verde (es venta ganada). */
export const MATIZ_DEL_GRUPO: Record<TipoDeGrupo, Matiz> = {
  riesgo: 'rojo', frecuencia: 'ambar', dejaron: 'naranja', descubrieron: 'verde', otro: 'gris',
}

/** La probabilidad de abandono de un cliente (0 a 1) contra el umbral de «alto riesgo» del informe: desde el umbral,
 *  rojo; desde la mitad, ámbar; menos, gris. Pura. */
export function matizDeLaProbabilidad(p: number | null | undefined, alto = 0.3): Matiz {
  if (p === null || p === undefined || !Number.isFinite(p)) return 'gris'
  return p >= alto ? 'rojo' : p >= alto / 2 ? 'ambar' : 'gris'
}

/** El puntaje de riesgo de la plataforma (0 a 100): 70 o más, rojo; 40 o más, ámbar; menos, gris (como siempre). Pura. */
export function matizDelPuntaje(v: number | null | undefined): Matiz {
  if (v === null || v === undefined || !Number.isFinite(v)) return 'gris'
  return v >= 70 ? 'rojo' : v >= 40 ? 'ambar' : 'gris'
}

// ---------------------------------------------------------------------------
// El chip de una variación
// ---------------------------------------------------------------------------

export type ChipDeVariacion = { flecha: '▲' | '▼' | '='; texto: string; matiz: Matiz; sentido: 'sube' | 'baja' | 'igual' }

/** El chip de una variación: la flecha, el número con su signo y el color (verde si sube, rojo si baja, gris si quedó
 *  igual). Con `puntos`, en puntos («−1,8 pts»); si no, en por ciento. `alReves`: lo que baja es lo bueno. Null si no
 *  hay con qué comparar. Pura. */
export function chipDeVariacion(v: number | null | undefined, o: { puntos?: boolean; alReves?: boolean; decimales?: number } = {}): ChipDeVariacion | null {
  if (v === null || v === undefined || !Number.isFinite(v)) return null
  const d = o.decimales ?? 1
  const r = Number(v.toFixed(d))
  const abs = numero(Math.abs(r), d)
  const unidad = o.puntos ? ' pts' : '%'
  if (r === 0) return { flecha: '=', texto: `${abs}${unidad}`, matiz: 'gris', sentido: 'igual' }
  const sube = r > 0
  const bueno = o.alReves ? !sube : sube
  return { flecha: sube ? '▲' : '▼', texto: `${sube ? '+' : '−'}${abs}${unidad}`, matiz: bueno ? 'verde' : 'rojo', sentido: sube ? 'sube' : 'baja' }
}

// ---------------------------------------------------------------------------
// El minigráfico de un indicador (los meses del año)
// ---------------------------------------------------------------------------

/** Los meses del año de `mes` que ya están en la serie del informe, hasta `mes`, en orden. Pura. */
export function serieDelAnio<T extends { mes: string }>(serie: readonly T[], mes: string): T[] {
  const anio = mes.slice(0, 4)
  return serie.filter((s) => s.mes.slice(0, 4) === anio && s.mes <= mes).sort((a, b) => a.mes.localeCompare(b.mes))
}

export type Linea = { trazo: string; area: string; ultimo: { x: number; y: number } }

/** La línea de un minigráfico en una caja de `ancho` × `alto`: el trazo, el área de abajo y el último punto. La escala
 *  va del mínimo al máximo (un minigráfico muestra la forma, no la magnitud: el número va escrito al lado). Con menos
 *  de 2 valores no hay línea (null); si todos son iguales, una raya al medio. Pura. */
export function lineaDelMinigrafico(valores: readonly number[], ancho = 96, alto = 28, margen = 3): Linea | null {
  const v = valores.filter((x) => Number.isFinite(x))
  if (v.length < 2) return null
  const min = Math.min(...v)
  const max = Math.max(...v)
  const x = (i: number) => margen + (i * (ancho - 2 * margen)) / (v.length - 1)
  const y = (n: number) => (max === min ? alto / 2 : alto - margen - ((n - min) / (max - min)) * (alto - 2 * margen))
  const pts = v.map((n, i) => ({ x: Number(x(i).toFixed(1)), y: Number(y(n).toFixed(1)) }))
  const trazo = pts.map((p, i) => `${i ? 'L' : 'M'}${p.x},${p.y}`).join(' ')
  const ultimo = pts[pts.length - 1]
  return { trazo, area: `${trazo} L${ultimo.x},${alto} L${pts[0].x},${alto} Z`, ultimo }
}

// ---------------------------------------------------------------------------
// El Resumen: los números chicos de cada pregunta
// ---------------------------------------------------------------------------

export type MiniIndicador = { clave: string; etiqueta: string; valor: string; matiz: Matiz }

const signoAMatiz = (v: number | null | undefined): Matiz => (v === null || v === undefined || Math.abs(v) < 0.05 ? 'gris' : v > 0 ? 'verde' : 'rojo')

const NOMBRE_CORTO_DEL_FACTOR: Record<Factor['factor'], string> = {
  clientes: 'Clientes', compras_por_cliente: 'Compras por cliente', gasto_por_compra: 'Gasto por compra',
}

/** «−6,5 pts» (los puntos de la variación, cortos, para un número chico). Pura. */
export function puntosCortos(v: number | null | undefined, decimales = 1): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return '—'
  const r = Number(v.toFixed(decimales))
  return `${r > 0 ? '+' : r < 0 ? '−' : ''}${numero(Math.abs(r), decimales)} pts`
}

/** Los dos o tres números clave de cada pregunta del Resumen, de los mismos datos que arman su frase (comoNosFue,
 *  queLoExplica y queHacemos de gestion.ts): la variación de la venta y de los clientes y el margen; los tres factores
 *  de la descomposición, en puntos; y los clientes de los grupos para accionar. Lo que no tiene dato no va. Pura. */
export function miniIndicadoresDelResumen(g: Gestion): Record<'analisis' | 'que-lo-explica' | 'que-hacer', MiniIndicador[]> {
  const { venta, clientes, margen } = g.resumen
  const como: MiniIndicador[] = []
  if (venta.variacion !== null) como.push({ clave: 'venta', etiqueta: 'Venta', valor: porcentaje(venta.variacion), matiz: signoAMatiz(venta.variacion) })
  else como.push({ clave: 'venta', etiqueta: 'Venta', valor: plata(venta.ahora), matiz: 'gris' })
  if (clientes.variacion !== null) como.push({ clave: 'clientes', etiqueta: 'Clientes', valor: porcentaje(clientes.variacion), matiz: signoAMatiz(clientes.variacion) })
  else como.push({ clave: 'clientes', etiqueta: 'Clientes', valor: numero(clientes.ahora), matiz: 'gris' })
  if (margen.pct !== null) {
    const pts = puntosDelMargen(margen)
    como.push({ clave: 'margen', etiqueta: 'Margen', valor: `${numero(margen.pct, 1)}%`, matiz: pts === null ? 'gris' : signoAMatiz(pts) })
  }

  const explica: MiniIndicador[] = (g.descomposicion?.factores ?? []).map((f) => ({
    clave: f.factor, etiqueta: NOMBRE_CORTO_DEL_FACTOR[f.factor], valor: puntosCortos(f.puntos), matiz: signoAMatiz(f.puntos),
  }))

  const grupo = (clave: string) => g.grupos.find((x) => x.clave === clave)
  const hacer: MiniIndicador[] = []
  const riesgo = grupo('riesgo')
  if (riesgo?.clientes) hacer.push({ clave: 'riesgo', etiqueta: 'Alto riesgo', valor: numero(riesgo.clientes), matiz: MATIZ_DEL_GRUPO.riesgo })
  const frecuencia = grupo('frecuencia')
  if (frecuencia?.clientes) hacer.push({ clave: 'frecuencia', etiqueta: 'Bajaron frecuencia', valor: numero(frecuencia.clientes), matiz: MATIZ_DEL_GRUPO.frecuencia })
  const dejaron = g.valentina.dejaron?.clientes ?? 0
  if (dejaron) hacer.push({ clave: 'dejaron', etiqueta: 'Dejaron categoría', valor: numero(dejaron), matiz: MATIZ_DEL_GRUPO.dejaron })

  return { analisis: como, 'que-lo-explica': explica, 'que-hacer': hacer }
}

/** La frase de cada pregunta del Resumen, acortada a lo esencial: lo que ya dicen los números chicos de al lado no se
 *  repite (los clientes y el margen en ¿Cómo nos fue?; cuántos hay en cada grupo en ¿Qué podemos hacer?). `entera` es
 *  la de siempre (gestion.ts), que queda al pasar el mouse y abre la herramienta de cada pregunta. Cuando no hay con
 *  qué comparar, o el mes que se mira no es el último (los grupos de Valentina son de hoy y la frase lo explica), va
 *  la entera. Pura. */
export function frasesDelResumen(g: Gestion): Record<'analisis' | 'que-lo-explica' | 'que-hacer', { corta: string; entera: string }> {
  const { venta } = g.resumen
  const como = comoNosFue(g)
  const explica = queLoExplica(g)
  const hacer = queHacemos(g)
  const riesgo = g.grupos.find((x) => x.clave === 'riesgo')
  const n = Math.min(10, g.expuestos.length)
  const empezar = n > 1 ? ` Empezar por los ${n} con más venta expuesta.` : n === 1 ? ' Empezar por el cliente con más venta expuesta.' : ''
  return {
    analisis: {
      corta: venta.variacion === null ? como : `La venta ${cambio(venta.variacion)} (${plataConSigno(venta.diferencia)}) contra ${mesLargo(g.anterior)}.`,
      entera: como,
    },
    'que-lo-explica': { corta: explica, entera: explica },
    'que-hacer': {
      corta: g.mes === g.ultimo_mes && riesgo?.clientes && riesgo.venta_en_juego !== null
        ? `En los de alto riesgo hay ${plata(riesgo.venta_en_juego)} por trimestre en juego.${empezar}` : hacer,
      entera: hacer,
    },
  }
}

// ---------------------------------------------------------------------------
// El gráfico de aporte: barras que salen de un cero común
// ---------------------------------------------------------------------------

export type FilaDeAporte = {
  clave: string; nombre: string
  /** `aporte`: una categoría o subcategoría (se puede abrir si trae `indice`); lo demás va al final y en gris: el resto
   *  de las chicas, lo que vino en un solo archivo y la diferencia con el total. */
  tipo: 'aporte' | 'resto' | 'aparte' | 'diferencia'
  valor: number; puntos?: number | null; parte?: number | null; indice?: number
}

/** Las filas del gráfico de aporte, a partir de las barras de la cascada (explicacion.ts, que ya eligió las más
 *  grandes y juntó el resto): sin las dos puntas (el total y la venta de antes van como indicadores, arriba), ordenadas
 *  por aporte —si la venta cayó, de la que más restó a la que más sumó; si subió, al revés— y, al final, lo que no es
 *  una categoría (resto, «vino en un solo archivo» y la diferencia con el total). Pura. */
export function filasDelAporte(barras: readonly BarraDeCascada[], variacion: number): FilaDeAporte[] {
  const medio = barras.filter((b) => b.tipo !== 'inicio' && b.tipo !== 'fin')
  const sentido = variacion > 0 ? -1 : 1
  const aportes = medio.filter((b) => b.tipo === 'aporte')
    .sort((a, b) => sentido * (a.valor - b.valor) || a.nombre.localeCompare(b.nombre))
  const orden = { resto: 0, aparte: 1, diferencia: 2 } as const
  const otras = medio.filter((b) => b.tipo !== 'aporte')
    .sort((a, b) => orden[a.tipo as keyof typeof orden] - orden[b.tipo as keyof typeof orden])
  return [...aportes, ...otras].map((b) => ({
    clave: b.clave, nombre: b.nombre, tipo: b.tipo as FilaDeAporte['tipo'], valor: b.valor, puntos: b.puntos, parte: b.parte, indice: b.indice,
  }))
}

export type EscalaDivergente = {
  /** Dónde va el cero, en % del ancho del gráfico. */
  cero: number
  /** Dónde empieza y cuánto mide la barra de un valor, en %: las negativas terminan en el cero y las positivas arrancan
   *  de él. */
  barra: (valor: number) => { inicio: number; ancho: number; negativa: boolean }
}

/** La escala de unas barras que salen de un cero común: el ancho se reparte entre el mayor valor que resta y el mayor
 *  que suma (si todas restan, el cero queda a la derecha; si todas suman, a la izquierda). Una sola escala para todas
 *  las filas que se le pasen (las categorías y sus subcategorías): así se comparan entre sí. `minimo`: lo que mide,
 *  como poco, la barra de un valor que no es cero (para que se vea). Pura. */
export function escalaDivergente(valores: readonly number[], minimo = 0.6): EscalaDivergente {
  const finitos = valores.filter((v) => Number.isFinite(v))
  const neg = Math.max(0, ...finitos.map((v) => -v))
  const pos = Math.max(0, ...finitos.map((v) => v))
  const total = neg + pos
  const cero = total ? (100 * neg) / total : 0
  return {
    cero,
    barra: (valor: number) => {
      if (!total || !Number.isFinite(valor) || valor === 0) return { inicio: cero, ancho: 0, negativa: false }
      const ancho = Math.min(100, Math.max(minimo, (100 * Math.abs(valor)) / total))
      // Un valor más grande que la escala (no estaba entre los que la armaron) llega hasta el borde, no se sale.
      if (valor < 0) {
        const a = Math.min(ancho, cero)
        return { inicio: cero - a, ancho: a, negativa: true }
      }
      return { inicio: cero, ancho: Math.min(ancho, 100 - cero), negativa: false }
    },
  }
}

/** El valor principal de una fila, en una línea («−$ 12,5 M»), y el secundario, chico («−3,21 pts · 40,5% de la
 *  caída»). Pura. */
export function textosDelAporte(f: Pick<FilaDeAporte, 'valor' | 'puntos' | 'parte'>, variacion: number): { principal: string; secundario: string | null } {
  const partes: string[] = []
  if (f.puntos !== undefined && f.puntos !== null && Number.isFinite(f.puntos)) partes.push(puntosCortos(f.puntos, 2))
  if (f.parte !== undefined && f.parte !== null && Number.isFinite(f.parte)) {
    partes.push(`${f.parte < 0 ? '−' : ''}${numero(Math.abs(f.parte), 1)}% de la ${variacion < 0 ? 'caída' : 'suba'}`)
  }
  return { principal: plataConSigno(f.valor), secundario: partes.length ? partes.join(' · ') : null }
}

// ---------------------------------------------------------------------------
// Los tres factores de la descomposición, como indicadores
// ---------------------------------------------------------------------------

export type IndicadorDeFactor = {
  factor: Factor['factor']; nombre: string
  /** El porqué en palabras, según para qué lado movió la venta: «Por menos clientes», «Porque vinieron menos veces»,
   *  «Porque gastaron más por compra» (Ivan, 29/12/2026: con «Clientes activos −$ 10 M» no se entendía que las tres
   *  partes suman la caída). */
  porque: string
  /** El efecto en la venta, con signo («−$ 16,5 M»), y sus puntos («−8,2 pts»). */
  efecto: string; puntos: string
  /** El valor de ahora y el de antes, ya escritos, y su variación. */
  ahora: string; antes: string; variacion: string
  valor: number; matiz: Matiz
}

const PORQUE: Record<Factor['factor'], [menos: string, mas: string, igual: string]> = {
  clientes: ['Por menos clientes', 'Por más clientes', 'Los mismos clientes'],
  compras_por_cliente: ['Porque vinieron menos veces', 'Porque vinieron más veces', 'Vinieron las mismas veces'],
  gasto_por_compra: ['Porque gastaron menos por compra', 'Porque gastaron más por compra', 'Gastaron lo mismo por compra'],
}

/** El porqué de un factor según el signo de su efecto en la venta. Pura. */
export function porqueDelFactor(factor: Factor['factor'], efecto: number): string {
  const [menos, mas, igual] = PORQUE[factor]
  return efecto < 0 ? menos : efecto > 0 ? mas : igual
}

/** La cuenta que muestra que las tres partes suman la variación: «−$ 10 M − $ 30,2 M + $ 6,7 M = −$ 33,5 M». Pura. */
export function cuentaDeLaDescomposicion(total: number, efectos: readonly number[]): string {
  const partes = efectos.map((e, i) => {
    const texto = plataConSigno(Math.abs(e)).replace(/^[+−-]\s*/, '')
    return i === 0 ? `${e < 0 ? '−' : ''}${texto}` : `${e < 0 ? '−' : '+'} ${texto}`
  })
  return `${partes.join(' ')} = ${plataConSigno(total)}`
}

/** Los tres factores (clientes × compras por cliente × gasto por compra), cada uno con su efecto, sus puntos y de
 *  cuánto a cuánto pasó. Los tres efectos suman la variación total. Pura. */
export function indicadoresDeLosFactores(factores: readonly Factor[]): IndicadorDeFactor[] {
  const valor = (f: Factor, x: number) => (f.factor === 'gasto_por_compra' ? plata(x) : numero(x, f.factor === 'compras_por_cliente' ? 2 : 0))
  return factores.map((f) => ({
    factor: f.factor, nombre: NOMBRE_DEL_FACTOR[f.factor], porque: porqueDelFactor(f.factor, f.efecto),
    efecto: plataConSigno(f.efecto), puntos: puntosCortos(f.puntos),
    ahora: valor(f, f.ahora), antes: valor(f, f.antes), variacion: porcentaje(f.variacion), valor: f.efecto, matiz: signoAMatiz(f.puntos),
  }))
}

// ---------------------------------------------------------------------------
// Clientes: los indicadores generales
// ---------------------------------------------------------------------------

export type EstadoEnNumeros = { estado: string; clientes: number; pct: number | null; matiz: Matiz }

export type IndicadoresDeClientes = {
  /** Cuántos clientes hay en el grupo que se mira (todos los VIP o los del filtro). Null si el perfil no llegó. */
  total: number | null
  /** Cuántos hay en cada estado, en el orden del ciclo (de Creciendo a Perdido), con su color. */
  estados: EstadoEnNumeros[]
  /** La venta expuesta que suman los clientes más expuestos (los que trae el informe) y cuántos son. */
  expuesta: { total: number; clientes: number } | null
  /** Los de alto riesgo de abandono (según Valentina) y la venta de sus últimos 3 meses. Null si todavía no lo publicó. */
  riesgoAlto: { clientes: number; venta3m: number | null } | null
}

const ORDEN_DE_LOS_ESTADOS = ['creciendo', 'estable', 'nuevo', 'bajando', 'en riesgo', 'perdido']

/** Los indicadores de arriba de Clientes, con lo que la pantalla ya trae (el perfil del mes y el informe): ningún
 *  pedido nuevo. Pura. */
export function indicadoresDeClientes(x: {
  perfil: { clientes: number; estado: { valores: { valor: string; clientes: number; pct: number | null }[] } | { aca_va: string } } | null | undefined
  g: Pick<Gestion, 'expuestos' | 'valentina' | 'predicciones'> | null | undefined
}): IndicadoresDeClientes {
  const reparto = x.perfil && 'valores' in x.perfil.estado ? x.perfil.estado.valores : []
  const estados = reparto
    .filter((v) => v.clientes > 0)
    .map((v) => ({ estado: v.valor, clientes: v.clientes, pct: v.pct, matiz: matizDelEstado(v.valor) }))
    .sort((a, b) => {
      const [i, j] = [ORDEN_DE_LOS_ESTADOS.indexOf(llave(a.estado)), ORDEN_DE_LOS_ESTADOS.indexOf(llave(b.estado))]
      return (i < 0 ? 99 : i) - (j < 0 ? 99 : j)
    })
  const expuestos = x.g?.expuestos ?? []
  const expuesta = expuestos.length ? { total: expuestos.reduce((s, e) => s + e.venta_expuesta, 0), clientes: expuestos.length } : null
  // Con el filtro, los de alto riesgo son los del grupo (sus predicciones); sin él, los de todos los VIP.
  const p = x.g?.predicciones
  const riesgoAlto = p ? (p.con_analisis > 0 ? { clientes: p.alto_riesgo, venta3m: null } : null)
    : x.g && x.g.valentina.con_probabilidad ? { clientes: x.g.valentina.riesgo_alto.clientes, venta3m: x.g.valentina.riesgo_alto.venta_3m } : null
  return { total: x.perfil ? x.perfil.clientes : null, estados, expuesta, riesgoAlto }
}

// ---------------------------------------------------------------------------
// Datos: la cobertura de lo que se carga aparte (sexo y fecha de nacimiento)
// ---------------------------------------------------------------------------

/** Los datos que no vienen en el archivo del mes porque se cargan aparte (la carga «Sexo y edad»), y de qué reparto
 *  del perfil sale cuántos clientes lo tienen. */
export const SE_CARGA_APARTE: Record<string, 'sexo' | 'edad'> = { 'sexo': 'sexo', 'fecha de nacimiento': 'edad' }

export type CoberturaDelDato =
  | { tipo: 'numero'; conDato: number; total: number; pct: number; aparte: boolean }
  | { tipo: 'nota'; texto: string }
  | { tipo: 'aparte' }
  | { tipo: 'no_viene' }

/** Qué se dice de un dato en «Cobertura de cada dato»: cuántos clientes lo traen; si no viene en el archivo, la nota
 *  del servidor o «no viene en el archivo»; y, para el sexo y la fecha de nacimiento (que se cargan aparte), cuántos lo
 *  tienen según el perfil del mes (`persona`: sin filtro, o no es del archivo entero) o, si el perfil no lo trae, que
 *  se carga aparte. Pura. */
export function coberturaDelDato(
  c: { campo: string; con_dato: number | null; total: number; nota?: string | null },
  persona?: { sexo?: { con_dato: number; de: number } | null; edad?: { con_dato: number; de: number } | null } | null,
): CoberturaDelDato {
  if (c.con_dato !== null) {
    return { tipo: 'numero', conDato: c.con_dato, total: c.total, pct: c.total ? Math.round((100 * c.con_dato) / c.total) : 0, aparte: false }
  }
  const cual = SE_CARGA_APARTE[llave(c.campo)]
  if (cual) {
    const r = persona?.[cual]
    if (r && r.de > 0) return { tipo: 'numero', conDato: r.con_dato, total: r.de, pct: Math.round((100 * r.con_dato) / r.de), aparte: true }
    return { tipo: 'aparte' }
  }
  return c.nota ? { tipo: 'nota', texto: c.nota } : { tipo: 'no_viene' }
}
