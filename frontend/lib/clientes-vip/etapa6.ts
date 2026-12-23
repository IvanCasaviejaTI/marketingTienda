// ---------------------------------------------------------------------------
// Clientes VIP, etapa 6 (tarjetas #14, #15 y #16 de Fidelidad, 22/12/2026): lo puro de la pantalla.
//
// El texto de un rango («entre 3,1% y 3,8%», siempre en orden), el estado de una pieza como puntito y palabra, qué
// mostrar según venga «Acá va», «calculando», «fallo» o «desactualizado», las barras al 100% de la composición de un
// grupo (que suman 100 aunque el servidor redondee), los tramos de la caída (D = A + B + C), qué hacer con la lista de
// la selección según la respuesta, la acción de cada fila de «Otros datos» y las claves de los pedidos (cada pedido
// una sola vez por mes, filtro y vuelta). Los textos que manda el servidor (aca_va, mensaje, aviso, regla, frase) se
// muestran tal cual; lo demás sale de clientesVip.etapa6 (es, en y pt). Se prueba en Node: etapa6.test.ts.
// ---------------------------------------------------------------------------
import { mesEn, type Traducir } from './filtro'
import { PARTES, type Herramienta } from './herramientas'
import { numero } from './tipos'
import type {
  ComposicionDelGrupoVip, EstadoPiezaVip, LoyaltyVip, PiezaEtapa6Vip, RepartoPctVip, SeleccionVip,
} from './tipos'

// ---------------------------------------------------------------------------
// Rangos y porcentajes
// ---------------------------------------------------------------------------

/** El rango en orden (el más chico primero). Pura. */
export function enOrden(r: readonly [number, number]): [number, number] {
  return r[0] <= r[1] ? [r[0], r[1]] : [r[1], r[0]]
}

/** «3,1%» (o «—» si no hay número). Pura. */
export function pct(x: number | null | undefined, decimales = 1): string {
  return x === null || x === undefined || !Number.isFinite(x) ? '—' : `${numero(x, decimales)}%`
}

/** Un monto o un rango que no se corta entre el signo y el número («$ / 672,1 M» en el celular): los espacios, duros. Pura. */
export function sinCortes(s: string): string {
  return s.replace(/ /g, '\u00a0')
}

/** «+0,4» o «−1,2» (con el signo menos de verdad). Pura. */
export function conSigno(x: number, decimales = 1): string {
  return `${x >= 0 ? '+' : '−'}${numero(Math.abs(x), decimales)}`
}

/** «entre 3,1% y 3,8%», en el idioma de la pantalla y siempre en orden. `unidad`: lo que va después de cada número. Pura. */
export function textoDelRango(t: Traducir, r: readonly [number, number], decimales = 1, unidad = '%'): string {
  const [a, b] = enOrden(r)
  return t('clientesVip.etapa6.entre', { a: `${numero(a, decimales)}${unidad}`, b: `${numero(b, decimales)}${unidad}` })
}

/** El peso de los VIP en la tienda: el % exacto o, si es estimación (la tienda vino con IVA), el rango. Pura. */
export function textoDelPeso(t: Traducir, p: { pct: number | null; rango: [number, number] | null }): string {
  if (p.rango) return textoDelRango(t, p.rango)
  return pct(p.pct)
}

/** La variación en puntos: «+0,4 puntos» y, si hay rango, «(entre −0,2 y +1,1 puntos)», siempre en orden. Pura. */
export function textoDeLaVariacion(t: Traducir, v: { valor: number; rango: [number, number] | null } | null): string | null {
  if (!v) return null
  const valor = t('clientesVip.etapa6.puntos', { n: conSigno(v.valor) })
  if (!v.rango) return valor
  const [a, b] = enOrden(v.rango)
  return t('clientesVip.etapa6.puntosConRango', { valor, a: conSigno(a), b: conSigno(b) })
}

// ---------------------------------------------------------------------------
// Estados
// ---------------------------------------------------------------------------

export type ColorDelPunto = 'gris' | 'verde' | 'ambar' | 'rojo'

/** El estado de una pieza como puntito y palabra (Lucía, regla 8): Falta en gris, Cargado en verde, Parcial o
 *  Calculando en ámbar y Falló (el último cálculo no terminó) en rojo. La regla deducida de la venta no es «Parcial»
 *  (ámbar, al lado de un «Acá va» que decía que faltaba): es «Deducida», en gris. Pura. */
export function estadoDeLaPieza(t: Traducir, estado: EstadoPiezaVip, clave?: PiezaEtapa6Vip['clave']): { color: ColorDelPunto; palabra: string } {
  if (clave === 'regla' && estado === 'parcial') return { color: 'gris', palabra: t('clientesVip.etapa6.estadoPieza.deducida') }
  const color: ColorDelPunto = estado === 'cargado' ? 'verde' : estado === 'falta' ? 'gris' : estado === 'fallo' ? 'rojo' : 'ambar'
  return { color, palabra: t(`clientesVip.etapa6.estadoPieza.${estado}`) }
}

/** Lo que vino de una herramienta que depende de un cálculo aparte (Selección, Loyalty). */
export type DeUnCalculo = { aca_va?: string | null; calculando?: boolean; fallo?: boolean; mensaje?: string; desactualizado?: boolean }

/** Qué mostrar: «cargando» (todavía no llegó), el «Acá va» entero, «calculando» (sin rojo), «fallo» (con Reintentar),
 *  lo anterior más tenue con el aviso («desactualizado») o lo calculado. Pura. */
export type QueMostrar = 'cargando' | 'aca_va' | 'calculando' | 'fallo' | 'desactualizado' | 'listo'
export function queMostrar(x: DeUnCalculo | null | undefined): QueMostrar {
  if (!x) return 'cargando'
  if (x.aca_va) return 'aca_va'
  if (x.calculando) return 'calculando'
  if (x.fallo) return 'fallo'
  return x.desactualizado ? 'desactualizado' : 'listo'
}

/** Si hay que volver a pedir solo (cada 20 s, como el perfil): mientras se calcula, también si se ve lo anterior. Pura. */
export function seVuelveAPedir(x: DeUnCalculo | null | undefined): boolean {
  const q = queMostrar(x)
  return q === 'calculando' || q === 'desactualizado'
}

/** Si lo que se ve es lo de un cálculo anterior que quedó porque el último falló (Selección, Loyalty): se muestra tenue,
 *  con el aviso y «Volver a calcular». Pura. */
export function falloConLoAnterior(x: DeUnCalculo | null | undefined, hayDatos: boolean): boolean {
  return !!x && !x.aca_va && !x.calculando && !!x.fallo && hayDatos
}

/** Si una sincronización que falló puede ser por el permiso del paquete de Salesforce (el token se pide con
 *  data_extensions_read: si el paquete no lo da, el pedido falla con HTTPStatusError). Pura. */
export function puedeFaltarElPermiso(error: string | null | undefined): boolean {
  return !!error && /HTTPStatusError/.test(error)
}

// ---------------------------------------------------------------------------
// La composición de un grupo: barras al 100%
// ---------------------------------------------------------------------------

export const DIMENSIONES_DE_COMPOSICION = ['sexo', 'edad', 'quintil', 'canal', 'tipo'] as const
export type DimensionDeComposicion = (typeof DIMENSIONES_DE_COMPOSICION)[number]

/** Un tramo de la barra: el valor, su % sobre el grupo (con el «sin dato» al final), el % sobre los que tienen el dato
 *  (para el title) y el ancho que ocupa (los anchos suman 100 aunque los % redondeados sumen 99,9 o 100,1). */
export type TramoDeLaBarra = { valor: string; pct: number; deLosConDato: number | null; ancho: number; sinDato: boolean }

/** La barra al 100% de una dimensión: cada valor y el «sin dato» al final; lo que es 0 no ocupa lugar. null si viene
 *  con «Acá va». Pura. */
export function barraAl100(r: RepartoPctVip): TramoDeLaBarra[] | null {
  if ('aca_va' in r) return null
  const tramos: Omit<TramoDeLaBarra, 'ancho'>[] = r.valores.map((v) => ({
    valor: v.valor, pct: v.pct ?? 0, deLosConDato: v.pct_de_los_con_dato, sinDato: false,
  }))
  tramos.push({ valor: r.sin_dato.etiqueta, pct: r.sin_dato.pct ?? 0, deLosConDato: null, sinDato: true })
  const conLugar = tramos.filter((x) => x.pct > 0)
  const suma = conLugar.reduce((a, x) => a + x.pct, 0)
  return conLugar.map((x) => ({ ...x, ancho: suma > 0 ? (100 * x.pct) / suma : 0 }))
}

/** El color de un tramo de la composición, por su VALOR (antes salía del lugar en la lista después de sacar los 0: si un
 *  grupo no tenía Q5, Q4 pasaba a ser azul, y el azul era a la vez Femenino, «18 a 24», Q5, Salón y Frescos). Edad y
 *  quintil tienen orden: un solo tono, de claro a oscuro (`orden`: 0 el primero de la escala, `de` cuántos hay). Sexo,
 *  canal y tipo son categorías: un color fijo de la paleta para cada valor (`cat`, el índice en la paleta categórica;
 *  sin el segundo verde, que no se distinguía del primero). Lo que no se conoce va gris. Pura. */
export type ColorDeTramo = { tipo: 'cat'; i: number } | { tipo: 'orden'; i: number; de: number } | { tipo: 'gris' }
const SIN_ACENTOS = (s: string) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim()
const CATEGORIAS: Record<'sexo' | 'canal' | 'tipo', string[]> = {
  sexo: ['femenino', 'masculino', 'otro'],
  canal: ['salon', 'ecommerce'],
  tipo: ['frescos', 'rotiseria', 'almacen y limpieza', 'electro y no alimentos', 'mixto', 'sin compras'],
}
/** La paleta categórica sin el segundo verde (#008300, que se confundía con #1baf7a). */
export const PALETA_SIN_EL_SEGUNDO_VERDE = [0, 1, 2, 3, 4, 6, 7] as const
export function colorDeTramo(dim: DimensionDeComposicion, valor: string): ColorDeTramo {
  const v = SIN_ACENTOS(valor)
  if (dim === 'edad') {
    const desde = Number(/\d+/.exec(v)?.[0])
    const i = [18, 25, 35, 45, 55, 65, 75].indexOf(desde)
    return i < 0 ? { tipo: 'gris' } : { tipo: 'orden', i, de: 7 }
  }
  if (dim === 'quintil') {
    const q = /^q([1-5])$/.exec(v)
    return q ? { tipo: 'orden', i: Number(q[1]) - 1, de: 5 } : { tipo: 'gris' }
  }
  const i = CATEGORIAS[dim].indexOf(v)
  return i < 0 ? { tipo: 'gris' } : { tipo: 'cat', i: PALETA_SIN_EL_SEGUNDO_VERDE[i % PALETA_SIN_EL_SEGUNDO_VERDE.length] }
}

/** Qué se ve de la composición: solo el aviso (menos de 10 en el perfil) o las cinco barras. Pura. */
export function queMostrarDeLaComposicion(c: ComposicionDelGrupoVip): 'aviso' | 'barras' {
  return c.composicion ? 'barras' : 'aviso'
}

// ---------------------------------------------------------------------------
// La caída: D = A + B + C
// ---------------------------------------------------------------------------

export type ClaveDeLaParte = 'A' | 'B' | 'C' | 'BC'
export type ParteDeLaCaida = { clave: ClaveDeLaParte; valor: number; rango: [number, number] | null; ancho: number }

/** Las partes de la caída, en orden (A, B y C; o A y BC si falta P), con su rango en orden y el ancho de cada una en
 *  una barra partida. `partida`: si se puede dibujar como una sola barra (todas para el mismo lado que la caída); si
 *  no (la tienda creció y A resta), cada parte va con su signo. Pura. */
export function partesDeLaCaida(c: NonNullable<SeleccionVip['caida']>): { partes: ParteDeLaCaida[]; partida: boolean; juntas: boolean } {
  const juntas = !c.B && !c.C && !!c.BC
  const claves: ClaveDeLaParte[] = juntas ? ['A', 'BC'] : ['A', 'B', 'C']
  const partes = claves.flatMap((k) => {
    const x = c[k]
    if (!x) return []
    return [{ clave: k, valor: x.valor, rango: x.rango ? enOrden(x.rango) : null, ancho: 0 }]
  })
  const mismoLado = partes.every((p) => (c.D >= 0 ? p.valor >= 0 : p.valor <= 0))
  const total = partes.reduce((a, p) => a + Math.abs(p.valor), 0)
  for (const p of partes) p.ancho = total > 0 ? (100 * Math.abs(p.valor)) / total : 0
  return { partes, partida: mismoLado && total > 0, juntas }
}

/** Para qué lado va una parte de la caída, en palabras: «suma a la caída» o «la achica». Con la venta que creció (D < 0),
 *  al revés: «suma al crecimiento» o «lo achica». Antes iba «+$ 282,7 M» y «−$ 122,7 M» con una nota: se leía que el grupo
 *  ganó y que la tienda restó, que era al revés. Pura. */
export function ladoDeLaParte(D: number, valor: number): 'sumaCaida' | 'achicaCaida' | 'sumaCrecimiento' | 'achicaCrecimiento' {
  if (D >= 0) return valor >= 0 ? 'sumaCaida' : 'achicaCaida'
  return valor <= 0 ? 'sumaCrecimiento' : 'achicaCrecimiento'
}

// ---------------------------------------------------------------------------
// La lista de la selección (entran o salen)
// ---------------------------------------------------------------------------

/** Qué hacer con la respuesta de «Bajar lista»: 409 trae el «Acá va» (no se baja nada); con la cabecera
 *  X-Lista-Desactualizada: 1, avisar antes («Bajar igual»); si no, bajarla. Pura. */
export function queHacerConLaLista(status: number, desactualizada: string | null): 'acaVa' | 'avisar' | 'bajar' | 'error' {
  if (status === 409) return 'acaVa'
  if (status < 200 || status >= 300) return 'error'
  return desactualizada === '1' ? 'avisar' : 'bajar'
}

// ---------------------------------------------------------------------------
// «Otros datos» (Datos): una fila por pieza
// ---------------------------------------------------------------------------

/** Las piezas en el orden de la sección (las del servidor, aunque lleguen en otro). */
export const PIEZAS = ['persona', 'documentos', 'tienda', 'todos', 'regla', 'loyalty', 'marca_propia', 'salesforce'] as const

/** Los tipos que se cargan con un archivo, en el orden de «¿Qué vas a cargar?» (la regla y Salesforce no). */
export const TIPOS_DE_ARCHIVO = ['persona', 'documentos', 'tienda', 'todos', 'loyalty', 'marca_propia'] as const
export type TipoDeArchivo = (typeof TIPOS_DE_ARCHIVO)[number]

export type AccionDeLaPieza =
  | { tipo: 'cargar'; carga: TipoDeArchivo }
  | { tipo: 'ir'; herramienta: 'seleccion' | 'loyalty'; ancla: string }
  | null

/** La acción de cada fila: «Cargar» abre Cargar archivo ya en ese tipo (solo con permiso de carga); la regla lleva a
 *  Selección › La regla; Salesforce, a Loyalty › En Salesforce. Pura. */
export function accionDeLaPieza(clave: PiezaEtapa6Vip['clave'], puedeCargar: boolean): AccionDeLaPieza {
  if (clave === 'regla') return { tipo: 'ir', herramienta: 'seleccion', ancla: 'regla' }
  if (clave === 'salesforce') return { tipo: 'ir', herramienta: 'loyalty', ancla: 'salesforce' }
  return puedeCargar ? { tipo: 'cargar', carga: clave } : null
}

/** Las piezas en el orden de la sección. Pura. */
export function piezasEnOrden(piezas: PiezaEtapa6Vip[]): PiezaEtapa6Vip[] {
  const pos = (c: string) => {
    const i = (PIEZAS as readonly string[]).indexOf(c)
    return i < 0 ? PIEZAS.length : i
  }
  return [...piezas].sort((a, b) => pos(a.clave) - pos(b.clave))
}

/** La cobertura de una pieza en una línea (sin datos de nadie: solo conteos y meses). null si no hay. Pura. */
export function coberturaEnUnaLinea(t: Traducir, p: PiezaEtapa6Vip, idioma?: string): string | null {
  const c = (p.cobertura ?? {}) as Record<string, unknown>
  const n = (x: unknown) => numero(Number(x))
  switch (p.clave) {
    case 'persona':
      return c.de ? t('clientesVip.etapa6.cobertura.persona', { sexo: n(c.con_sexo), edad: n(c.con_anio), de: n(c.de) }) : null
    case 'documentos':
      return c.de ? t('clientesVip.etapa6.cobertura.documentos', { n: n(c.con_cedula), de: n(c.de) }) : null
    case 'tienda':
      return c.meses ? t(c.con_iva ? 'clientesVip.etapa6.cobertura.tiendaConIva' : 'clientesVip.etapa6.cobertura.tienda',
                          { n: n(c.meses), desde: mesEn(String(c.desde), idioma), hasta: mesEn(String(c.hasta), idioma) }) : null
    case 'marca_propia':
      return c.articulos ? t('clientesVip.etapa6.cobertura.marcaPropia', { n: n(c.articulos) }) : null
    case 'loyalty': {
      // La de la última carga: todos los meses que quedan (cada carga suma meses).
      const u = (p.ultima?.cobertura ?? null) as Record<string, unknown> | null
      return u?.desde && u?.hasta
        ? t('clientesVip.etapa6.cobertura.loyalty', { n: n(u.meses_en_total), desde: mesEn(String(u.desde), idioma), hasta: mesEn(String(u.hasta), idioma) })
        : null
    }
    case 'todos': {
      const u = (p.ultima?.cobertura ?? null) as Record<string, unknown> | null
      return u?.trimestres
        ? t('clientesVip.etapa6.cobertura.todos', { n: n(u.trimestres), resumen: n(u.clientes_en_el_resumen),
                                                    total: u.clientes_total === null || u.clientes_total === undefined ? '—' : n(u.clientes_total) })
        : null
    }
    default:
      return null
  }
}

/** Si las cédulas tienen el aviso de que cambió la clave (hay que volver a subirlas). Pura. */
export function avisoDeLaPieza(p: PiezaEtapa6Vip): string | null {
  return typeof p.aviso === 'string' && p.aviso ? p.aviso : null
}

// ---------------------------------------------------------------------------
// Fechas (en hora de Montevideo) y claves de los pedidos
// ---------------------------------------------------------------------------

/** «22/12/2026 21:03», en hora de Montevideo (nunca la fecha UTC del registro). Pura. */
export function fechaEnMontevideo(iso: string | null | undefined, idioma = 'es'): string | null {
  if (!iso) return null
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return null
  const loc = idioma.startsWith('en') ? 'en-GB' : idioma.startsWith('pt') ? 'pt-BR' : 'es-UY'
  return new Intl.DateTimeFormat(loc, {
    timeZone: 'America/Montevideo', day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit', hour12: false,
  }).format(d).replace(',', '')
}

/** La clave del peso en la tienda: el mes y la vuelta (lo comparten el Resumen y Análisis). Pura. */
export function claveDelPeso(mes: string | null, version: number): string {
  return `${mes ?? ''}|${version}`
}

/** La clave de Loyalty: el mes, el filtro y la vuelta. Pura. */
export function claveDeLoyalty(mes: string | null, filtro: string, version: number): string {
  return `${mes ?? ''}|${filtro}|${version}`
}

/** La clave de la composición de un grupo: el grupo, el mes, el filtro y la vuelta. Pura. */
export function claveDeLaComposicion(clave: string, mes: string | null, filtro: string, version: number | string): string {
  return `${clave}|${mes ?? ''}|${filtro}|${version}`
}

/** El mes de un peso que se muestra: el del informe si la tienda lo tiene; si no, null (y se dice). Pura. */
export function pesoDelMes<T extends { mes: string }>(meses: readonly T[] | undefined, mes: string | null | undefined): T | null {
  if (!meses?.length || !mes) return null
  return meses.find((m) => m.mes === mes) ?? null
}

/** «octubre 2024 a septiembre 2025» de «2024-T4 a 2025-T3» (o de un solo trimestre), en el idioma de la pantalla: nada
 *  de «2024-T4» ni de «2026-11» en lo que se lee. Si no se entiende, tal cual. Pura. */
export function ventanaEnMeses(t: Traducir, etiqueta: string | null | undefined, idioma?: string): string {
  if (!etiqueta) return ''
  const partes = etiqueta.split(' a ').map((x) => /^(\d{4})-T([1-4])$/.exec(x.trim()))
  if (!partes.length || partes.length > 2 || partes.some((p) => !p)) return etiqueta
  const [a, b] = [partes[0]!, partes[partes.length - 1]!]
  const primero = `${a[1]}-${String(3 * (Number(a[2]) - 1) + 1).padStart(2, '0')}`
  const ultimo = `${b[1]}-${String(3 * Number(b[2])).padStart(2, '0')}`
  return t('clientesVip.etapa6.deA', { desde: mesEn(primero, idioma), hasta: mesEn(ultimo, idioma) })
}

/** «enero 2026 a noviembre 2026» (o un solo mes) de dos meses AAAA-MM, en el idioma de la pantalla. Pura. */
export function mesesEnPalabras(t: Traducir, desde: string | null | undefined, hasta: string | null | undefined, idioma?: string): string {
  if (!desde || !hasta) return mesEn(String(desde ?? hasta ?? ''), idioma)
  if (desde === hasta) return mesEn(desde, idioma)
  return t('clientesVip.etapa6.deA', { desde: mesEn(desde, idioma), hasta: mesEn(hasta, idioma) })
}

/** «2025-T4»: el trimestre de un mes. Pura. */
export function trimestreDe(mes: string): string {
  return `${mes.slice(0, 4)}-T${Math.floor((Number(mes.slice(5, 7)) - 1) / 3) + 1}`
}

/** Un mes escrito a mano: «2024-10» (lo que da el campo de mes) o «10/2024» (Firefox y Safari de la Mac lo dejan como
 *  texto libre). AAAA-MM, o null si no se entiende. Pura. */
export function leerMesEscrito(texto: string): string | null {
  const s = texto.trim()
  let m = /^(\d{4})-(\d{1,2})$/.exec(s)
  if (m) return Number(m[2]) >= 1 && Number(m[2]) <= 12 ? `${m[1]}-${m[2].padStart(2, '0')}` : null
  m = /^(\d{1,2})\s*[/.-]\s*(\d{4})$/.exec(s)
  if (m) return Number(m[1]) >= 1 && Number(m[1]) <= 12 ? `${m[2]}-${m[1].padStart(2, '0')}` : null
  return null
}

/** Cuántos trimestres cubren los meses de «desde» a «hasta» (la venta de todos los clientes viene por trimestre). Pura. */
export function trimestresDeLaVentana(desde: string, hasta: string): number {
  const q = (m: string) => Number(m.slice(0, 4)) * 4 + Math.floor((Number(m.slice(5, 7)) - 1) / 3)
  return q(hasta) - q(desde) + 1
}

export type LoQueFaltaEnLaRegla = { clave: string; valores?: Record<string, unknown> } | null

/** Por qué no se puede guardar la regla todavía (clave de clientesVip.etapa6.seleccion.ventana), o null. Siempre dice
 *  algo mientras «Guardar» esté apagado (antes, solo si «desde» o «hasta» tenían algo). Las mismas cuentas que
 *  validar_regla del servidor: de 1 a 12 meses, no más de 4 trimestres y los meses mínimos dentro de la ventana. Pura. */
export function loQueFaltaEnLaRegla(x: { desde: string; hasta: string; criterio: 'top' | 'monto'; n: string; monto: string; meses: string }): LoQueFaltaEnLaRegla {
  if (!x.desde.trim()) return { clave: 'faltaDesde' }
  if (!x.hasta.trim()) return { clave: 'faltaHasta' }
  const desde = leerMesEscrito(x.desde)
  const hasta = leerMesEscrito(x.hasta)
  if (!desde || !hasta) return { clave: 'errorFormato' }
  const meses = (Number(hasta.slice(0, 4)) * 12 + Number(hasta.slice(5))) - (Number(desde.slice(0, 4)) * 12 + Number(desde.slice(5))) + 1
  if (meses < 1) return { clave: 'errorOrden' }
  if (meses > 12) return { clave: 'errorMeses' }
  const tri = trimestresDeLaVentana(desde, hasta)
  if (tri > 4) return { clave: 'errorTrimestres', valores: { n: tri } }
  const n = x.n.trim() ? Number(x.n.replace(/\./g, '')) : null
  if (x.criterio === 'top' && n !== null && (!Number.isInteger(n) || n < 1 || n > 200_000)) return { clave: 'errorN' }
  const monto = Number(x.monto.replace(/\./g, '').replace(',', '.'))
  if (x.criterio === 'monto' && !(monto > 0)) return { clave: 'errorMonto' }
  const mm = Number(x.meses)
  if (!Number.isInteger(mm) || mm < 0 || mm > 12) return { clave: 'errorMesesMin' }
  if (mm > 3 * tri) return { clave: 'errorMesesMinDeMas', valores: { mm, meses: 3 * tri } }
  return null
}

/** Las partes de Selección y de Loyalty que están dibujadas (los saltos de la barra, solo a esas): sin la venta de todos
 *  los clientes, Selección es un «Acá va» y «La regla · Hoy · La caída» no llevaban a ningún lado. Las demás
 *  herramientas, las de siempre. `undefined`: sin partes. Pura. */
export function partesQueSeVen(h: Herramienta, x: { seleccion?: SeleccionVip | null; loyalty?: LoyaltyVip | null }): readonly string[] | undefined {
  if (h === 'seleccion') {
    const d = x.seleccion
    if (!d || d.aca_va || d.calculando) return undefined
    const partes = [d.regla && 'regla', d.hoy && 'hoy', d.caida && 'caida'].filter((p): p is string => !!p)
    return partes.length > 1 ? partes : undefined
  }
  if (h === 'loyalty') {
    const d = x.loyalty
    const conSeQuedan = !!d && !d.aca_va && !d.calculando && !!d.meses && !!d.canje_y_permanencia
    return conSeQuedan ? PARTES.loyalty : ['puntos-y-canjes', 'salesforce']
  }
  return PARTES[h]
}

/** Los tipos de la etapa 6 en «Otros datos» de «¿Qué vas a cargar?», con quién lo pasa (clave del texto) y sus columnas. */
export const QUIEN_PASA: Record<TipoDeArchivo, 'fidelidad' | 'inteligencia' | 'comercial'> = {
  persona: 'fidelidad', documentos: 'fidelidad', tienda: 'inteligencia', todos: 'inteligencia', loyalty: 'fidelidad',
  marca_propia: 'comercial',
}

/** El tope de la venta de todos los clientes: 50.000 por defecto, hasta 200.000 (y no menos de 100). Pura. */
export const TOPE_POR_DEFECTO = 50_000
export const TOPE_MAXIMO = 200_000
export function topeValido(texto: string): number | null {
  const n = Number(String(texto).replace(/[.\s]/g, ''))
  return Number.isInteger(n) && n >= 100 && n <= TOPE_MAXIMO ? n : null
}
