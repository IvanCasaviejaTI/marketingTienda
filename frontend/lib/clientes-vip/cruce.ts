// Clientes VIP · El mes · «¿Qué movió la compra de los VIP?» (30/12/2026): la etapa 2 del «Ecosistema conectado».
// Ivan (28/12/2026): «…que al analizar Clientes VIP nos dé la respuesta: acá a los VIP les sirvió esa promo porque tenía
// descuento en productos que compran normalmente, o acá estuvo flojo contra el período anterior porque hubo tal
// acción». Las acciones del mes (las de «El mes») cruzadas con la venta VIP: el cálculo lo hace el servidor
// (GET /ecosistema/cruce, backend/app/services/ecosistema_cruce.py), que lo deja listo también para «¿Qué lo explica?» y
// Valentina (la etapa 3).
//
// Acá va lo puro y probado (lib/clientes-vip/cruce.test.ts): los tipos de la respuesta, qué filas se ven (las de las
// fuentes a la vista), cómo se reparten entre lo nuestro y la competencia, el chip de cada veredicto y las frases de
// «de dónde sale», en el idioma de la pantalla (clientesVip.elMes.cruce).
import { mesEn, type Traducir } from './filtro'
import type { Matiz } from './tablero'
import { numero, plata } from './tipos'

export const VEREDICTOS = ['arriba', 'abajo', 'parejo', 'sin_datos'] as const
export type Veredicto = (typeof VEREDICTOS)[number]
export const LADOS = ['nuestras', 'competencia'] as const
export type Lado = (typeof LADOS)[number]

export type GrupoComparado = { n: number; venta: number; venta_antes: number; crecimiento: number | null }

/** Una acción (o un grupo de productos) contra su comparación. */
export type Comparacion = {
  con: GrupoComparado; sin: GrupoComparado
  diferencia: number | null; pesos: number | null; umbral: number | null; umbral_por: 'desvio' | 'fijo' | null
  veredicto: Veredicto
}

export type ComparacionDeAccion = Comparacion & {
  contra: 'sin_accion' | 'resto'; secciones_con: string[]; secciones_contra: string[]
}

export type ControlDelCruce = {
  veredicto: Veredicto; mes: string | null; recibieron: number; control: number; sin_montos: boolean; chico: boolean
  diferencia: number | null; desde: number | null; hasta: number | null; total: number | null
}

export type FilaDelCruce = {
  id: string; fuente: 'calendario' | 'competencia' | 'vip'; lado: Lado
  titulo: string; tipo: string | null; eventos: number; dias: number; desde: string; hasta: string
  secciones: string[]; categorias: string[]; descuento: string | null
  canales?: string[]; quien?: string | null; cadenas?: string[]; fuertes?: number
  muestra?: { titulo: string; quien: string | null }[]
  comparacion: ComparacionDeAccion | null; control: ControlDelCruce | null
  por: 'control' | 'categorias' | null; veredicto: Veredicto
  antes_tambien: number; comparte_con: number; de_donde: string | null
}

export type GrupoDeProductos = {
  grupo: 'bajo' | 'subio'; con_cambio: number; comparacion: Comparacion | null; veredicto: Veredicto
}

export type ProductosDelCruce =
  | { disponible: true; mes: string; anterior: string; seguidos: number; con_cambio: number; comprados_los_dos: number
      sin_cambio: number; grupos: GrupoDeProductos[] }
  | { disponible: false; motivo: 'sin_listas' | 'sin_cambios' | 'sin_articulos' | 'error' }

export type SeccionDelCruce = {
  seccion: string; categorias: string[]; venta: number; venta_antes: number; crecimiento: number | null
  nuestras: string[]; competencia: number
}

export type CruceVip = {
  mes: string; anterior: string; disponible: boolean; motivo: string | null
  falta: { que: 'mes' | 'anterior'; mes: string } | null
  fuentes: string[]; fuentes_con_error?: string[]; aproximacion: string; regla: string
  dias?: [number, number]
  total?: GrupoComparado
  acciones?: FilaDelCruce[]
  sin_categoria?: FilaDelCruce[]
  secciones?: SeccionDelCruce[]
  fuera?: { categorias: string[]; parte: number | null; reclasificadas: string[]; parte_reclasificadas: number | null }
  productos?: ProductosDelCruce | null
  /** La etapa 3 (#59): el cruce en frases, cada una con su número y de dónde sale (backend/app/services/ecosistema_frases.py). */
  frases?: FraseDelCruce[]
}

// ---------------------------------------------------------------------------
// La etapa 3 (pizarra #59): el cruce en frases, para «¿Qué lo explica?» (30/12/2026)
// ---------------------------------------------------------------------------

export const TIPOS_DE_FRASE = ['el_mes', 'seccion', 'accion', 'no_se_repitio', 'productos', 'no_se_nota', 'sin_datos'] as const
export type TipoDeFrase = (typeof TIPOS_DE_FRASE)[number]

/** Una frase del cruce: la arma el servidor en castellano, siempre igual (sin IA), con su número y de dónde sale. */
export type FraseDelCruce = {
  tipo: TipoDeFrase; texto: string; de_donde: string | null; seccion: string | null; acciones: string[]
  veredicto: Exclude<Veredicto, 'sin_datos'> | null
}

/** Cuántas frases se ven sin abrir «Ver todas». */
export const FRASES_A_LA_VISTA = 5

/** Las frases para «¿Qué lo explica?»: las del servidor. Con uno de antes (sin `frases`, durante un despliegue), el
 *  motivo si no hay cruce y, si hay, ninguna (la pantalla lo dice). Pura. */
export function frasesDelCruce(d: CruceVip | null | undefined): FraseDelCruce[] {
  if (!d) return []
  if (d.frases) return d.frases
  if (!d.disponible && d.motivo) {
    return [{ tipo: 'sin_datos', texto: d.motivo, de_donde: null, seccion: null, acciones: [], veredicto: null }]
  }
  return []
}

const ETIQUETA_DEL_TIPO: Record<TipoDeFrase, string> = {
  el_mes: 'El mes', seccion: 'Sección', accion: 'Acción', no_se_repitio: 'No se repitió', productos: 'Precios de la competencia',
  no_se_nota: 'No se nota', sin_datos: 'Sin datos',
}

/** El chip de una frase: qué es (la sección, la acción, la que no se repitió…) y su color, el de su veredicto (verde si
 *  los VIP compraron más que en la comparación, rojo si menos; gris lo que no se nota y lo que no tiene número). Pura. */
export function etiquetaDeLaFrase(f: FraseDelCruce): { texto: string; matiz: Matiz } {
  const texto = f.tipo === 'seccion' && f.seccion ? f.seccion : ETIQUETA_DEL_TIPO[f.tipo] ?? f.tipo
  return { texto, matiz: f.veredicto ? matizDelVeredicto(f.veredicto) : 'gris' }
}

/** Las filas de las fuentes a la vista (las que no se ocultaron en las tarjetas de «El mes»). Pura. */
export function filasALaVista(filas: readonly FilaDelCruce[] | undefined, ocultas: ReadonlySet<string>): FilaDelCruce[] {
  return (filas ?? []).filter((f) => !ocultas.has(f.fuente))
}

/** Las filas de cada lado, en el orden del servidor (primero las que movieron, después las que quedaron abajo, las
 *  parejas y las sin número). Pura. */
export function porLado(filas: readonly FilaDelCruce[]): Record<Lado, FilaDelCruce[]> {
  return { nuestras: filas.filter((f) => f.lado === 'nuestras'), competencia: filas.filter((f) => f.lado === 'competencia') }
}

/** Cuántas filas de cada veredicto. Pura. */
export function cuantasPorVeredicto(filas: readonly FilaDelCruce[]): Record<Veredicto, number> {
  const n: Record<Veredicto, number> = { arriba: 0, abajo: 0, parejo: 0, sin_datos: 0 }
  for (const f of filas) n[f.veredicto] += 1
  return n
}

/** El color del chip de un veredicto: verde si los VIP compraron más que en la comparación, rojo si menos, gris si no
 *  se nota o no hay número (el chip lleva siempre su palabra). Pura. */
export function matizDelVeredicto(v: Veredicto): Matiz {
  return v === 'arriba' ? 'verde' : v === 'abajo' ? 'rojo' : 'gris'
}

/** «+30,0» o «−4,7» (con el signo menos de verdad), o «—» sin dato. Pura. */
export function conSigno(n: number | null | undefined, decimales = 1): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—'
  const texto = numero(Math.abs(n), decimales)
  return `${n < 0 ? '−' : '+'}${texto}`
}

/** «+$ 347» o «−$ 1,2 M». Pura. */
export function plataConSigno(n: number | null | undefined): string {
  if (n === null || n === undefined || !Number.isFinite(n)) return '—'
  return `${n < 0 ? '−' : '+'}${plata(Math.abs(n))}`
}

/** Las secciones en una lista que se lee: «Frescos», «Frescos y Bebidas», «Frescos, Bebidas y Limpieza». Pura. */
export function enLista(cosas: readonly string[], y: string): string {
  if (cosas.length <= 1) return cosas[0] ?? ''
  return `${cosas.slice(0, -1).join(', ')} ${y} ${cosas[cosas.length - 1]}`
}

/** De dónde sale el número de una fila, en una línea y en el idioma de la pantalla (el servidor manda lo mismo en
 *  castellano en `de_donde`, para Valentina). Sin número, por qué. Pura. */
export function deDondeSale(f: FilaDelCruce, d: Pick<CruceVip, 'mes' | 'anterior'>, t: Traducir, idioma: string | undefined): string {
  const base = 'clientesVip.elMes.cruce'
  if (f.por === 'control' && f.control) {
    return t(`${base}.deDonde.control`, {
      recibieron: numero(f.control.recibieron), control: numero(f.control.control),
      mes: f.control.mes ? mesEn(f.control.mes, idioma) : t(`${base}.deDonde.mesSiguiente`),
    })
  }
  const x = f.comparacion
  if (x && x.veredicto !== 'sin_datos') {
    return t(`${base}.deDonde.secciones`, {
      secciones: enLista(x.secciones_con, t(`${base}.y`)), con: conSigno(x.con.crecimiento), anterior: mesEn(d.anterior, idioma),
      contra: t(x.contra === 'resto' ? `${base}.contra.resto` : `${base}.contra.${f.lado}`), sin: conSigno(x.sin.crecimiento),
    })
  }
  if (f.fuente === 'vip' && !x) return t(`${base}.deDonde.esperandoControl`)
  return t(`${base}.deDonde.sinAnterior`, { anterior: mesEn(d.anterior, idioma) })
}

/** El número grande de una fila: con grupo de control, la diferencia por cliente por mes; si no, los puntos de más o de
 *  menos contra la comparación. null si no hay. Pura. */
export function numeroDeLaFila(f: FilaDelCruce, t: Traducir): { grande: string; chico: string | null } | null {
  const base = 'clientesVip.elMes.cruce'
  if (f.por === 'control' && f.control) {
    if (f.control.sin_montos || f.control.diferencia === null) return { grande: t(`${base}.veredicto.${f.lado}.${f.veredicto}`), chico: t(`${base}.control.sinMontos`) }
    const rango = f.control.desde !== null && f.control.hasta !== null
      ? t(`${base}.control.rango`, { desde: plata(f.control.desde), hasta: plata(f.control.hasta) }) : null
    return { grande: t(`${base}.control.porCliente`, { plata: plataConSigno(f.control.diferencia) }), chico: rango }
  }
  const x = f.comparacion
  if (!x || x.diferencia === null) return null
  return {
    grande: t(`${base}.puntos`, { n: conSigno(x.diferencia) }),
    chico: x.pesos === null ? null : t(`${base}.contraLoEsperado`, { plata: plataConSigno(x.pesos) }),
  }
}

/** Las notas de una fila: si comparte la sección con otras acciones del mismo lado (el número es de todas juntas) y si
 *  el mismo mes del año anterior también hubo acciones en esa sección (contra qué se compara). Pura. */
export function notasDeLaFila(f: FilaDelCruce, t: Traducir): string[] {
  const base = 'clientesVip.elMes.cruce'
  const notas: string[] = []
  if (f.por !== 'control' && f.comparte_con > 0) {
    notas.push(t(f.comparte_con === 1 ? `${base}.nota.comparteUna` : `${base}.nota.comparte`, { n: numero(f.comparte_con) }))
  }
  if (f.por !== 'control' && f.lado === 'nuestras' && f.antes_tambien > 0) {
    notas.push(t(f.antes_tambien === 1 ? `${base}.nota.antesUna` : `${base}.nota.antes`, { n: numero(f.antes_tambien) }))
  }
  if (f.comparacion && f.comparacion.veredicto === 'parejo' && f.comparacion.umbral !== null && f.por !== 'control') {
    notas.push(t(`${base}.nota.vara`, { n: numero(f.comparacion.umbral, 1) }))
  }
  return notas
}

/** El renglón de abajo del título: el tipo, los días en el mes y el descuento (o, en la competencia, cuántas campañas y
 *  de cuántas cadenas). Pura. */
export function subtituloDeLaFila(f: FilaDelCruce, t: Traducir): string {
  const base = 'clientesVip.elMes.cruce'
  if (f.fuente === 'competencia') {
    return t(`${base}.campanas`, { n: numero(f.eventos), cadenas: numero(f.cadenas?.length ?? 0) })
  }
  const partes = [f.fuente === 'vip' ? t(`${base}.accionVip`) : f.tipo,
    t(f.dias === 1 ? `${base}.diasUno` : `${base}.dias`, { n: numero(f.dias) })]
  if (f.eventos > 1) partes.push(t(`${base}.veces`, { n: numero(f.eventos) }))
  return partes.filter(Boolean).join(' · ')
}

/** El total del mes, en una línea: «Venta VIP de noviembre 2026: −10,5 % contra noviembre 2025». Pura. */
export function totalDelMes(d: CruceVip, t: Traducir, idioma: string | undefined): string | null {
  if (!d.total || d.total.crecimiento === null) return null
  return t('clientesVip.elMes.cruce.total', {
    mes: mesEn(d.mes, idioma), crecimiento: conSigno(d.total.crecimiento), anterior: mesEn(d.anterior, idioma),
  })
}

/** Por qué no hay cruce, en el idioma de la pantalla (con el castellano del servidor si no dice qué falta). Pura. */
export function motivoSinCruce(d: CruceVip, t: Traducir, idioma: string | undefined): string {
  if (d.falta) return t(`clientesVip.elMes.cruce.falta.${d.falta.que}`, { mes: mesEn(d.falta.mes, idioma) })
  return d.motivo ?? t('clientesVip.elMes.cruce.noSeTrajo')
}
