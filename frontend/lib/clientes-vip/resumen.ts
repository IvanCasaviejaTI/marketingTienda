// ---------------------------------------------------------------------------
// Clientes VIP: el resumen que arma el navegador con el archivo del mes.
//
// Ivan (25/11/2026): "cargar el excel que pesa 500mb espero no sea necesario".
// No lo es: el CSV (una fila por línea de ticket, 14 millones de filas en
// 2026) se lee acá de a pedazos y se sube solo una fila por cliente y por mes
// (~120.000 por año) y los totales del mes por categoría, sucursal, canal y
// marca propia. El archivo nunca sale de la PC. Lo usa lector.worker.ts; el
// servidor lo recibe en backend/app/api/routes/clientes_vip.py.
//
// Como venga (Ivan, 15/12/2026: «lo ideal es que pueda venir alguien con el
// formato que quiera y subir el excel, el csv o lo que sea que tenga»): el
// separador sale de la línea de los nombres (; , tabulación o |), los textos
// pueden venir entre comillas, arriba puede haber un título, las columnas se
// reconocen por sus nombres más comunes (columnas.ts) y los números y las
// fechas, escritos de cualquier forma (formatos.ts). Si falta un dato o hay
// dudas, se le pregunta a quien carga antes de leer el resto
// (HayQueElegirColumnas) y se vuelve a leer con el mapa que eligió.
//
// Nada se pierde ni cambia sin decirlo (Ivan, 15/12/2026: «es necesario que
// confirmes si se leyó todo, antes de darle a cargar»): cada hoja del Excel o
// CSV del zip queda en `partes` con todas sus filas contadas (los nombres de
// las columnas, lo de arriba, las vacías, las compras y las que no entran, con
// su motivo), y una hoja que no se lee dice por qué. Una hoja que sigue a otra
// se lee entera: si empieza con los nombres repetidos se saltean y todo lo
// demás son filas (como hasta el 15/12/2026). Lo ambiguo («15.000»,
// «03/11/2026») se lee igual en todo el archivo y se muestra antes de cargar.
//
// Las compras se cuentan exactas aunque las filas de una no vengan juntas: si
// una vuelve a aparecer más abajo, se lee de nuevo guardando cada compra
// (HayQueReleer). Lo de siempre (las filas de un ticket juntas) no guarda nada.
//
// La venta de cada día (21/12/2026, para medir los eventos del Calendario en el
// informe): el archivo trae la fecha de cada compra, y además de los totales
// del mes se suben los de cada día y los de cada día y categoría (`dias` y
// `diasCategoria`), sin clientes. Una fecha sin el día («2026-11») cuenta para
// el mes y no para los días (`sinDia`).
//
// La etapa 5 (22/12/2026): también la venta de cada día por canal (`diasCanal`,
// sin clientes) y el margen de cada artículo y mes en producto_mes (la columna
// «margen», al final: el trabajo de la etapa 2 ubica las columnas por nombre,
// así que una parte de antes sin ella se lee igual). El margen sale de la
// columna del margen o, si el archivo no la trae, del costo de la línea
// (margen = venta − costo); sin ninguna de las dos, producto_mes va sin la
// columna y ese mes queda «sin margen por artículo». Con el costo: una celda
// sin costo no es costo 0 (su margen va en 0, como sin margen, y ese artículo
// en ese mes va con «margen_sabe» = 0: queda sin margen por artículo), y si la
// columna parece el costo por unidad y no el de la línea, no se usa (se lee de
// nuevo sin ella: HayQueReleer con `costo: 'no'`).
//
// La promoción de cada línea (Ecosistema, etapa 4, 30/12/2026): si el archivo trae cuál es la promoción, el descuento
// en pesos o el % de descuento (columnas.ts), se suma por cliente y mes la venta de las líneas con promoción y su
// descuento (`promo`, en el orden de `filas`), y va a la tanda como 14.º y 15.º dato (filasParaSubir). Sin ninguna de
// esas columnas, `promo` va vacía y el servidor deja ese mes en «Acá va».
// ---------------------------------------------------------------------------
import {
  adivinarColumnas, clavePorPosicion, clavesDeColumnas, COLUMNAS, DE_LA_PROMOCION, esPorPosicion, hayQuePreguntar,
  IMPRESCINDIBLES, ivaDeLaVenta, OPCIONALES, type Campo, type Columna, type ColumnaDelArchivo, type Lectura, type Mapa,
  type Opcional, type PedidoDeColumnas,
} from './columnas'
import {
  ColumnaDeNumeros, detectarSeparador, HayQueReleer, leerFecha, mesDeNumero, ordenDeLaFecha, pareceDeDatos, partirLinea,
  type Ajustes, type CampoNumerico, type NumeroDudoso, type OrdenDeFecha, type Separador,
} from './formatos'

export { COLUMNAS, normalizarColumna } from './columnas'
export { HayQueReleer, mesDe, numero } from './formatos'
export type { Ajustes, NumeroDudoso, OrdenDeFecha } from './formatos'

/** [id_cliente, "AAAA-MM", venta, margen, unidades, tickets, dias, venta_ecommerce,
 *  venta_smart, venta_marca_propia, sucursal, categorias] — el orden que espera el servidor. */
export type FilaResumen = [number, string, number, number, number, number, number, number, number, number, string | null, string | null]
/** Una fila con la cédula (etapa 6, #16): el 13.º dato, opcional, que el servidor pasa a HMAC y no guarda. */
export type FilaResumenConCedula = [...FilaResumen, string]

/** Las filas para las tandas con la cédula de cada cliente en su primera fila (las demás, como siempre). Pura. */
export function filasConCedula(filas: FilaResumen[], cedulas: [number, string][]): (FilaResumen | FilaResumenConCedula)[] {
  const de = new Map(cedulas)
  const puesta = new Set<number>()
  return filas.map(f => {
    const c = de.get(f[0])
    if (c === undefined || puesta.has(f[0])) return f
    puesta.add(f[0])
    return [...f, c] as FilaResumenConCedula
  })
}

/** [venta de las líneas con promoción, su descuento en pesos (null: el archivo no trae el monto)] de un cliente y mes. */
export type PromoDelMes = [number, number | null]
/** Una fila con la promoción (Ecosistema, etapa 4): la cédula o null, la venta con promoción y el descuento. */
export type FilaResumenConPromo = [...FilaResumen, string | null, number, number | null]

/** Las filas para las tandas: con la cédula (filasConCedula) y, si el archivo trae la promoción (`promo`, en el orden
 *  de `filas`), la venta con promoción y el descuento como 14.º y 15.º dato (el 13.º, la cédula o null). Sin la
 *  promoción, como siempre (12 o 13 datos). Pura. */
export function filasParaSubir(filas: FilaResumen[], cedulas: [number, string][],
                               promo: PromoDelMes[]): (FilaResumen | FilaResumenConCedula | FilaResumenConPromo)[] {
  const con = filasConCedula(filas, cedulas)
  if (!promo.length) return con
  if (promo.length !== filas.length) throw new Error('La promoción no tiene una fila por cliente y mes.')
  return con.map((f, i): FilaResumenConPromo => [
    ...(f.slice(0, 12) as FilaResumen), f.length > 12 ? (f[12] as string) : null, promo[i][0], promo[i][1],
  ])
}

/** Lo que dice una celda de la columna de la promoción que NO es una promoción: «No», «0», «-», «Sin promo»… */
const SIN_PROMOCION = /^(no|n|false|falso|ningun[ao]?|nada|null|none|n\/?a|-+|0+([.,]0+)? ?%?|sin( (promo|promocion|descuento|dato))?)$/

/** Si la celda de la columna de la promoción dice que la línea tiene una («2x1», «Sí», un código; vacía o «No», no).
 *  Pura. */
export function esConPromocion(texto: string | undefined): boolean {
  const t = (texto ?? '').trim()
  if (!t) return false
  return !SIN_PROMOCION.test(t.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/\s+/g, ' '))
}

/** Si la celda del % de descuento dice un descuento («15%», «0,5»; «0» o «0,00 %» no). Pura. */
export function hayPorcentaje(texto: string | undefined): boolean {
  return /[1-9]/.test(texto ?? '')
}

/** [fecha "AAAA-MM-DD", venta, margen, compras, clientes distintos]: los totales de un día (sin clientes). */
export type FilaDia = [string, number, number, number, number]
/** [fecha "AAAA-MM-DD", categoría, venta, margen, compras que la incluyeron]: los de un día y una categoría. */
export type FilaDiaCategoria = [string, string, number, number, number]
/** [fecha "AAAA-MM-DD", canal, venta, margen, compras por ese canal]: los de un día y un canal (etapa 5). */
export type FilaDiaCanal = [string, string, number, number, number]

export type Dimension = 'categoria' | 'sucursal' | 'canal' | 'marca_propia'

export type TotalDelMes = {
  mes: string; dimension: Dimension; valor: string
  venta: number; margen: number; unidades: number; tickets: number; clientes: number
}

/** Por qué una fila del archivo no se tiene en cuenta. `clienteNoNumero`: el
 *  cliente dice otra cosa (un nombre, «0»): casi siempre es que se eligió mal
 *  la columna. `filaDeTotales`, `filaVacia` y `titulo` no son compras (el pie
 *  con los totales, una fila sin nada, un título): se cuentan y se dicen.
 *  `columnasDeMas`: en un CSV, más celdas que nombres (una coma sin comillas
 *  corre las columnas: leída, la venta sería otro dato). */
export type Motivo = 'sinCliente' | 'clienteNoNumero' | 'sinFecha' | 'fechaIlegible' | 'mesInexistente' | 'fechaVieja'
  | 'fechaFutura' | 'filaDeTotales' | 'filaVacia' | 'titulo' | 'columnasDeMas'

/** Una fila que no entra: su número como lo muestra Excel (la cabecera es la 1),
 *  de qué hoja o CSV es ('' si se cargó el CSV suelto), por qué y qué decía. */
export type FilaDescartada = { fila: number; archivo: string; motivo: Motivo; dato: string }

/** Por qué no se leyó una hoja: no tiene los nombres de las columnas de las compras, sigue a otra pero
 *  ninguna fila tiene un número de cliente (un resumen), es un gráfico o no está adentro del archivo. */
export type MotivoSinLeer = 'sinCabecera' | 'sinCompras' | 'grafico' | 'noEncontrada'

/** Una hoja del Excel o un CSV del zip, con todas sus filas contadas. Para confirmar, antes de cargar,
 *  que se leyó todo: lineas = cabeceras + arriba + vacias + compras + descartadas. */
export type ParteLeida = {
  /** La hoja o el CSV ('' si se cargó un CSV suelto). */
  nombre: string
  /** Todas las filas de la hoja (la última, como la numera Excel) o las líneas del CSV. */
  lineas: number
  compras: number
  /** Las que se leyeron como filas de datos y no entran, por motivo. */
  descartadas: number
  motivos: Partial<Record<Motivo, number>>
  /** Las filas con los nombres de las columnas (más de una si se repiten). */
  cabeceras: number
  /** Las de arriba de los nombres (un título, filtros). */
  arriba: number
  vacias: number
  sinLeer: MotivoSinLeer | null
  /** Se dejó de leer en las primeras filas (no aparecieron los nombres): `lineas` son las que se miraron. */
  cortada: boolean
}

/** Una hoja como la lista el libro (xl/workbook.xml): si una no aparece en `partes`, se nota. */
export type HojaDelLibro = { nombre: string; oculta: boolean }

/** Qué archivo era: lo pone lector.worker.ts (para decir «hojas del libro», «archivos del zip»…). */
export type Origen = 'excel' | 'zip' | 'texto' | 'tabla'

/** Cómo se leyeron fechas que pueden ser al derecho o al revés («03/11/2026»): sin ninguna que lo
 *  aclare, con el día primero (la costumbre) o como eligió quien carga; o con el mes primero porque una
 *  fecha del archivo lo dice (`aclara`, «11/15/2026»): no se pregunta, pero se dice. */
export type FechasDudosas = { orden: OrdenDeFecha; por: 'costumbre' | 'elegido' | 'archivo'; ejemplo: string; aclara?: string }

export type Resumen = {
  filas: FilaResumen[]
  dimensiones: TotalDelMes[]
  meses: string[]
  filasArchivo: number
  descartadas: number
  /** Las primeras que no entran, para que quien carga sepa cuál corregir. */
  primerasDescartadas: FilaDescartada[]
  clientes: number
  venta: number
  /** Qué columna fue cada dato (para mostrarlo, cambiarlo y acordarse la próxima vez). */
  lectura: Lectura | null
  /** Las hojas o CSV que no se leyeron (los nombres; el porqué está en `partes`). */
  sinLeer: string[]
  /** Cada hoja del Excel o CSV del zip, en orden, con todas sus filas contadas. */
  partes: ParteLeida[]
  /** Las hojas que dice el libro (solo un .xlsx). */
  libro: HojaDelLibro[] | null
  origen: Origen | null
  /** Las columnas de números con números ambiguos («1.235») que nada aclaró: cómo se leyeron. */
  numeros: NumeroDudoso[]
  /** Las columnas que mezclan formatos («335.79» y «1.234,56»): un ejemplo del que no coincide. */
  mezclas: { campo: CampoNumerico; ejemplo: string }[]
  fechas: FechasDudosas | null
  /** Cuántas filas entran de cada mes (para decir qué se va a reemplazar). */
  filasPorMes: Record<string, number>
  /** Las filas de una compra no venían juntas (se contaron igual, exactas). */
  desordenado: boolean
  /** La venta de cada día y la de cada día y categoría, en orden (vacías si las fechas no traen el día). */
  dias: FilaDia[]
  diasCategoria: FilaDiaCategoria[]
  /** La venta de cada día por canal (etapa 5), en orden (vacía si las fechas no traen el día). */
  diasCanal: FilaDiaCanal[]
  /** Las filas que entran sin un día de verdad en la fecha («2026-11», «31/02/2026»): cuentan para el mes, no para los días. */
  sinDia: number
  /** Si el archivo trae la cédula (etapa 6, opcional): [id_cliente, cédula], la primera de cada cliente. Va solo en las
   *  tandas (filasConCedula), para cruzar con Salesforce: el servidor la pasa a HMAC y no la guarda. */
  cedulas: [number, string][]
  /** Si producto_mes lleva el margen de cada artículo (el archivo trae el margen o el costo, y el sku). */
  margenPorArticulo: boolean
  /** De dónde sale el margen: la columna del margen, el costo de la línea, o ninguna. */
  margenDe: 'margen' | 'costo' | null
  /** Con el costo de la línea: las líneas que vinieron sin costo (su margen va en 0 y su artículo, sin margen). */
  lineasSinCosto: number
  /** Si la columna del costo no se usó (parece el costo de una unidad): por qué, para decirlo antes de cargar. */
  costoNoUsado: 'por_unidad' | null
  /** La promoción de cada cliente y mes (Ecosistema, etapa 4), en el orden de `filas`; vacía si el archivo no la trae. */
  promo: PromoDelMes[]
  /** Lo que trajo el archivo de la promoción, para decirlo antes de cargar (null: no trae ninguna de sus columnas). */
  promocion: PromocionLeida | null
}

/** De qué columnas salió la promoción y cuánto suma: las líneas con promoción, su venta y su descuento (null: el
 *  archivo no trae el monto del descuento). */
export type PromocionLeida = {
  columnas: (typeof DE_LA_PROMOCION)[number][]; lineas: number; venta: number; descuento: number | null
}

/** Las tablas de detalle que van comprimidas a Valentina. */
export const DETALLES = ['cliente_mes_categoria', 'cliente_subcategoria', 'producto_mes', 'productos'] as const
export type NombreDetalle = (typeof DETALLES)[number]

const CANALES = ['Tienda Inglesa', 'E-commerce', 'Smart', 'Sin clasificar'] as const
const MAX_CATEGORIAS = 64
const MAX_MESES = 31 // los meses de un archivo, como bits
const DESCARTADAS_A_MOSTRAR = 5
/** Hasta cuántas compras de un cliente en un mes se buscan en una lista (más, en un Set). */
const COMPRAS_EN_LISTA = 64

type Acum = {
  cliente: number; mes: string
  venta: number; margen: number; unidades: number; tickets: number; dias: number
  canal: Float64Array // venta por canal (CANALES; lo que no está, en "Sin clasificar")
  mp: Float64Array // venta: [marca propia, otras marcas, sin dato]
  sucursal: Map<string, number>
  categoria: Float32Array
  catUnidades: Float32Array
  catTickets: Uint16Array // en cuántos tickets del mes compró algo de cada categoría
  /** Las compras ya contadas (para saber si una vuelve a aparecer más abajo). */
  vistas: (number | string)[] | Set<number | string>
  /** La venta de sus líneas con promoción y el descuento de esas líneas (Ecosistema, etapa 4). */
  ventaPromo: number
  descuento: number
}

type AcumDim = { venta: number; margen: number; unidades: number; tickets: number; ultimoTicket: number }
/** Lo de un día, o de un día y una categoría. */
type AcumDia = { venta: number; margen: number; tickets: number }
type AcumSub = { cliente: number; cat: number; sub: string; meses: number; venta: number; unidades: number }
type AcumSku = { venta: number; margen: number; unidades: number; tickets: number; ultimoTicket: number; sinCosto: boolean }

/** Cuántas líneas (de 2 unidades o más) hay que ver para decir si «Costo» es el de la línea o el de una unidad. */
export const LINEAS_PARA_EL_COSTO = 50
/** El costo de la línea es más que la venta ÷ las unidades; el de una unidad, menos: con 3 de cada 4 así, es por unidad. */
const COSTO_POR_UNIDAD = 3
export const COSTO_NO_USADO = 'la columna del costo parece ser el costo de una unidad y no el de la línea: el margen no ' +
  'se saca de ahí (va como un archivo sin margen)'
/** Una compra, cuando sus filas no vienen juntas: qué se contó ya de ella. */
type EstadoDeCompra = { c0: number; c1: number; mp: number; canales: number; sucursales: string[]; skus: Set<string> | null }

export class ArchivoInvalido extends Error {}

/** El lector no puede seguir solo: falta un dato o hay dudas sobre qué columna
 *  es cuál. Lleva lo que la pantalla necesita para preguntar (las columnas del
 *  archivo, un ejemplo de cada una y la mejor suposición). */
export class HayQueElegirColumnas extends ArchivoInvalido {
  /**
   * `buscando`: no apareció una fila con cliente, fecha y venta en esta hoja (xlsx.ts prueba la siguiente).
   * `inutil`: lo mejor que se encontró tiene menos de tres columnas (cliente, fecha y venta no entran):
   * no tiene sentido preguntar, se dice que no se encontraron los nombres.
   */
  constructor(readonly pedido: PedidoDeColumnas, readonly buscando = false, readonly inutil = false, filasMiradas = 0) {
    super(inutil
      ? `No encontré los nombres de las columnas de las compras${pedido.archivo ? ` en «${pedido.archivo}»` : ''}: miré las primeras ${filasMiradas} filas y ninguna trae los nombres (cliente, fecha, venta…). Si arriba hay muchas líneas de filtros o títulos, borralas; si todo quedó en una sola columna, guardalo de nuevo separado por punto y coma.`
      : pedido.sinCabecera
        ? 'No se encontraron los nombres de las columnas: hay que elegir cuál es cada dato.'
        : `Hay que elegir qué columna es cada dato${pedido.faltan.length ? ` (faltan: ${pedido.faltan.join(', ')})` : ''}.`)
  }
}

/** Lo que el lector necesita saber antes de empezar: el mapa que eligió quien carga (en la pantalla), los
 *  que se acuerda la pantalla (por firma, ver Lectura) y lo que se sabe del formato (ver Ajustes). */
export type OpcionesDeLectura = { mapa?: Mapa; recordados?: Record<string, Mapa> } & Ajustes

/** Cuántas filas se miran buscando los nombres de las columnas (arriba puede haber títulos y filtros). */
export const FILAS_PARA_BUSCAR_CABECERA = 200
/** Un campo entre comillas con saltos de línea: hasta cuántas líneas se espera que cierre. */
const LINEAS_ENTRE_COMILLAS = 50
/** El primer texto de una fila de totales: «Total», «TOTAL GENERAL», «Totales:», «Subtotal», «Suma». */
const TOTALES = /^(sub)?total(es)?\b|^suma\b|^gran total\b/i
/** Una celda que es solo un número (para no tomar un número suelto por un título). */
const SOLO_NUMERO = /^[-+(]?\s*\$?\s*[\d.,]+\s*\)?-?$/

function ejemplo(texto: string | undefined): string {
  return copia((texto ?? '').trim().slice(0, 40))
}

/** Un número de cliente con separador de miles («1.234»), con espacios, con
 *  decimales en cero («123,00») o una cédula con su dígito («1.234.567-8»: solo
 *  los dígitos); 0 si no es un número. */
function clienteEscrito(texto: string | undefined): number {
  const t = (texto ?? '').trim()
  if (/^\d{1,3}([., ]\d{3})+$/.test(t)) return Number(t.replace(/[., ]/g, ''))
  if (/^\d+[.,]0+$/.test(t)) return Number(t.replace(/[.,]0+$/, ''))
  if (/^\d[\d. ]*-\s?\d$/.test(t)) {
    const n = Number(t.replace(/\D/g, ''))
    return Number.isSafeInteger(n) ? n : 0
  }
  return 0
}

/** Por qué un mes ("AAAA-MM") no puede ser el de una compra; null si puede.
 *  Es lo que acepta el servidor (`mes_de` y `meses_de_carga` en
 *  backend/app/services/clientes_vip.py): de enero de 2000 al mes en curso.
 *  Una fila de «30/13/2019» hacía rebotar el archivo entero sin decir cuál
 *  era (H-088, 26/11/2026); un año mal tipeado (2062) pasaba a ser «el último
 *  mes» y cambiaba el segmento de todos los clientes. */
export function problemaDelMes(mes: string, mesActual: string): Motivo | null {
  const m = Number(mes.slice(5, 7))
  if (m < 1 || m > 12) return 'mesInexistente'
  if (mes < '2000-01') return 'fechaVieja'
  if (mes > mesActual) return 'fechaFutura'
  return null
}

/** Los días que tiene el mes "AAAA-MM". Pura. */
export function diasDelMes(mes: string): number {
  return new Date(Date.UTC(Number(mes.slice(0, 4)), Number(mes.slice(5, 7)), 0)).getUTCDate()
}

function contarBits(n: number): number {
  let c = 0
  for (let x = n >>> 0; x; x &= x - 1) c++
  return c
}

/** Cómo puede venir escrito cada canal (15/12/2026: el Excel trae «Salón» y «Ecommerce»). */
const NOMBRES_DE_CANAL: Record<string, number> = {
  tiendainglesa: 0, salon: 0, tienda: 0, local: 0, fisico: 0,
  ecommerce: 1, web: 1, online: 1, tiendaonline: 1,
  smart: 2,
}

function canalDe(texto: string): number {
  const i = (CANALES as readonly string[]).indexOf(texto.trim())
  if (i >= 0) return i
  const clave = texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().replace(/[^a-z]/g, '')
  return NOMBRES_DE_CANAL[clave] ?? 3
}

function marcaPropia(texto: string): 0 | 1 | 2 {
  const t = texto.trim().toLowerCase()
  if (t === 'si' || t === 'sí' || t === 's' || t === 'true' || t === '1') return 0
  if (t === 'no' || t === 'n' || t === 'false' || t === '0') return 1
  return 2
}

const NOMBRE_MP = ['Marca propia', 'Otras marcas', 'Sin dato']

/** Una copia del texto que no depende del pedazo del archivo de donde salió.
 *  Los textos que salen de split/slice/trim siguen apuntando al pedazo entero
 *  (decenas de KB): guardar 700.000 de esos retenía el archivo entero en memoria
 *  (2 GB con el de 2026). Se copia una sola vez cada texto distinto. */
function copia(t: string): string {
  return (' ' + t).slice(1)
}

/** El número de ticket para acordarse de él: un número si lo es (no retiene el pedazo del archivo). */
function claveDeCompra(ticket: string, dia: number): number | string {
  const n = Number(ticket)
  return Number.isSafeInteger(n * 32 + dia) && n >= 0 ? n * 32 + dia : copia(`${ticket}|${dia}`)
}

/** Las columnas del archivo, para mostrarlas en la pantalla (el ejemplo se llena con la primera fila de datos). */
function columnasDe(nombres: readonly string[], claves: readonly string[]): ColumnaDelArchivo[] {
  return nombres.map((n, k) => ({ nombre: copia(n.trim().slice(0, 80)) || `Columna ${k + 1}`, clave: claves[k], ejemplo: '' }))
}

/**
 * Dónde está el lector:
 * - buscando: todavía no apareció la fila con los nombres de las columnas (puede haber un título arriba);
 * - pidiendo: apareció, pero falta un dato o hay dudas: con la fila siguiente (de ejemplo) se pregunta;
 * - primera: la próxima es la primera fila de datos (va de ejemplo, para poder cambiar las columnas);
 * - datos: las filas de compras;
 * - continuando: una hoja de Excel que sigue a la anterior: su primera fila puede repetir los nombres.
 */
type Estado = 'buscando' | 'pidiendo' | 'primera' | 'datos' | 'continuando'

/** La hoja o el CSV que se está leyendo (ver ParteLeida). */
type ParteAbierta = {
  nombre: string
  cabeceras: number; arriba: number; vacias: number
  filas0: number; descartadas0: number
  motivos: Partial<Record<Motivo, number>>
  sinLeer: MotivoSinLeer | null
  cortada: boolean
  /** Sigue a la hoja anterior (no trae sus propios nombres de columnas). */
  continuacion: boolean
  /** La que se abre sola al empezar (un CSV suelto): si no tiene filas, no se cuenta. */
  inicial: boolean
}

const SIN_NUMERO_DE_CLIENTE: ReadonlySet<string> = new Set(['sinCliente', 'clienteNoNumero', 'filaDeTotales', 'filaVacia', 'titulo'])

export class Resumidor {
  private idx: Record<Columna, number> | null = null
  private resto = ''
  /** Cómo terminan las líneas del CSV: «\n» (también «\r\n») o «\r» solo (el CSV de Mac). */
  private finDeLinea: '\n' | '\r' | '' = ''
  private ultimoTicket = ''
  private ultimoAcum: Acum | null = null
  private ultimoDia = -1
  /** Un número por compra (en el orden en que aparecen): las tablas de totales cuentan cada compra una vez. */
  private idTicket = 0
  private porClienteMes = new Map<string, Acum>()
  private dims = new Map<string, AcumDim>()
  private categorias: string[] = []
  private idxCategoria = new Map<string, number>()
  // El detalle para Valentina (si el archivo trae las columnas opcionales)
  private opc: Partial<Record<Opcional, number>> = {}
  private cedulas = new Map<number, string>()
  private mascaraTicket = [0, 0] // las categorías ya vistas en el ticket actual (64 bits en dos)
  private meses: string[] = []
  private idxMes = new Map<string, number>()
  private filasMes: number[] = []
  private iMes = 0
  private porClienteSub = new Map<string, AcumSub>()
  private porSkuMes = new Map<string, AcumSku>()
  private productos = new Map<string, [string, string, string, string, string]>()
  private textos = new Map<string, string>()
  // Para decir qué filas no entran, dónde están y por qué
  private readonly mesActual: string
  private archivo = ''
  private lineaDelArchivo = 0
  private primerasDescartadas: FilaDescartada[] = []
  filasArchivo = 0
  descartadas = 0
  // Cada hoja o CSV, con todas sus filas contadas
  private parte: ParteAbierta | null
  private partes: ParteLeida[] = []
  private hojasDelLibro: HojaDelLibro[] | null = null
  /** Qué archivo es (lo pone lector.worker.ts). */
  origen: Origen | null = null
  // Cómo viene el archivo (ver la cabecera de este archivo)
  private estado: Estado = 'buscando'
  private sep = ';'
  private firma = ''
  private ancho = 0
  private deTexto = false
  private sinTicket = false
  private candidatas: string[][] = []
  private pendientes: string[] = []
  private pedido: PedidoDeColumnas | null = null
  private lectura: Lectura | null = null
  private readonly mapaElegido: Mapa | null
  private readonly recordados: Record<string, Mapa>
  // Los números: cada columna con lo que dicen sus números (y el archivo, lo que dijo cualquiera).
  private readonly decimalDelArchivo: { decimal: Separador | null } = { decimal: null }
  private readonly nVenta: ColumnaDeNumeros
  private readonly nMargen: ColumnaDeNumeros
  private readonly nUnidades: ColumnaDeNumeros
  /** El costo de la línea (etapa 5): sin la columna del margen, margen = venta − costo. */
  private readonly nCosto: ColumnaDeNumeros
  /** Si el archivo trae el margen (o el costo) de cada línea: producto_mes lleva la columna «margen». */
  private conMargen = false
  /** Si el margen sale del costo de la línea (no hay columna del margen y la del costo se usa). */
  private usaCosto = false
  /** `costo: 'no'`: la columna del costo parece ser por unidad (se supo en una lectura anterior). */
  private readonly sinUsarCosto: boolean
  private lineasSinCosto = 0
  /** Las líneas de 2 unidades o más cuyo costo × unidades pasa la venta (costo de la línea) o no (de una unidad). */
  private costoDeLinea = 0
  private costoDeUnidad = 0
  // La promoción de la línea (Ecosistema, etapa 4): si el archivo la trae (alguna de sus columnas) y el monto del
  // descuento; cuántas líneas fueron con promoción, su venta y su descuento (para decirlo antes de cargar).
  private readonly nDescuento: ColumnaDeNumeros
  private conPromo = false
  private conMonto = false
  private columnasPromo = new Set<(typeof DE_LA_PROMOCION)[number]>()
  private lineasPromo = 0
  private ventaPromo = 0
  private descuentoTotal = 0
  // Las fechas: si el día o el mes va primero en «03/11/2026» (ver ordenDeLaFecha).
  private readonly fechasElegidas: OrdenDeFecha | null
  private mesPrimero: boolean
  private ordenVisto: OrdenDeFecha | null = null
  private ejemploDeOrden: Record<OrdenDeFecha, string> = { dia: '', mes: '' }
  private fechasAmbiguas = 0
  private ejemploAmbiguo = ''
  // La última fecha leída: las filas de un ticket la repiten y no hace falta leerla de nuevo.
  private fechaAnterior: string | null = null
  private mesFecha = ''
  private diaFecha = 0
  private problemaFecha: Motivo | null = null
  private canales = new Map<string, number>()
  // La venta de cada día: la clave es un número (mes × 32 + día; y × 64 + categoría), para no armar un texto por
  // fila. `claveDia`: la del día de la fecha que se está leyendo (-1 si la fecha no trae un día de verdad).
  private porDia = new Map<number, AcumDia>()
  private porDiaCat = new Map<number, AcumDia>()
  /** La de cada día y canal (etapa 5): día × 4 + canal. */
  private porDiaCanal = new Map<number, AcumDia>()
  /** Los canales ya vistos en la compra que se está leyendo (para contar cada compra una vez por canal). */
  private canalesTicket = 0
  private claveDia = -1
  private acumDia: AcumDia | null = null
  private sinDia = 0
  // Las compras cuyas filas no vienen juntas (con `desordenado`): cada una con lo que ya se contó.
  private readonly desordenado: boolean
  private compras = new Map<string, EstadoDeCompra>()

  /** `hoy` dice qué meses todavía no llegaron (en las pruebas, una fecha fija). */
  constructor(hoy: Date = new Date(), opciones: OpcionesDeLectura = {}) {
    this.mesActual = `${hoy.getFullYear()}-${String(hoy.getMonth() + 1).padStart(2, '0')}`
    this.mapaElegido = opciones.mapa ?? null
    this.recordados = opciones.recordados ?? {}
    const d = opciones.decimales ?? {}
    this.nVenta = new ColumnaDeNumeros('venta_neta_sin_iva', d.venta_neta_sin_iva ?? null, this.decimalDelArchivo)
    this.nMargen = new ColumnaDeNumeros('margen_neto_sin_iva', d.margen_neto_sin_iva ?? null, this.decimalDelArchivo)
    this.nUnidades = new ColumnaDeNumeros('unidades', d.unidades ?? null, this.decimalDelArchivo)
    this.nCosto = new ColumnaDeNumeros('costo', d.costo ?? null, this.decimalDelArchivo)
    this.nDescuento = new ColumnaDeNumeros('descuento', d.descuento ?? null, this.decimalDelArchivo)
    this.sinUsarCosto = opciones.costo === 'no'
    this.fechasElegidas = opciones.fechas ?? null
    this.mesPrimero = opciones.fechas === 'mes'
    this.desordenado = opciones.desordenado === true
    this.parte = this.abrirParte('', false, true)
  }

  /** Si alguna hoja o algún CSV del zip trajo los nombres de las columnas (para saltear los que no). */
  get leyoAlgunaCabecera(): boolean {
    return this.lectura !== null
  }

  /** Las hojas como las lista el libro (xlsx.ts): la pantalla confirma que se leyeron todas. Con
   *  varios Excel en un zip, las de todos. */
  libro(hojas: HojaDelLibro[]): void {
    this.hojasDelLibro = [...(this.hojasDelLibro ?? []), ...hojas]
  }

  /** Una hoja del libro que no se puede leer (un gráfico, o no está adentro del archivo): se dice. */
  hojaSinLeer(nombre: string, motivo: MotivoSinLeer): void {
    this.cerrarArchivo()
    this.cerrarParte()
    this.partes.push({
      nombre, lineas: 0, compras: 0, descartadas: 0, motivos: {}, cabeceras: 0, arriba: 0, vacias: 0, sinLeer: motivo, cortada: false,
    })
  }

  /** Cada CSV trae su propia primera fila con los nombres de las columnas.
   *  `nombre` es el del CSV adentro del zip, para decir de cuál es una fila. */
  nuevoArchivo(nombre = ''): void {
    this.cerrarArchivo()
    this.cerrarParte()
    this.idx = null
    this.estado = 'buscando'
    this.candidatas = []
    this.archivo = nombre
    this.lineaDelArchivo = 0
    this.finDeLinea = ''
    this.parte = this.abrirParte(nombre, false)
  }

  /** Una hoja de Excel que sigue a la anterior (xlsx.ts): si empieza con los nombres de las columnas
   *  repetidos, se saltean; si no, todas sus filas son más filas con las mismas columnas (Excel no deja
   *  más de un millón por hoja). Si todavía no aparecieron los nombres (una hoja de instrucciones), se
   *  siguen buscando en esta. */
  continuarEn(nombre: string): void {
    this.cerrarArchivo()
    this.cerrarParte()
    const sigue = this.estado === 'datos' || this.estado === 'primera' || this.estado === 'continuando'
    if (sigue) this.estado = 'continuando'
    else if (this.estado === 'buscando') this.candidatas = []
    this.archivo = nombre
    this.lineaDelArchivo = 0
    this.parte = this.abrirParte(nombre, sigue)
  }

  agregarTexto(texto: string): void {
    this.deTexto = true
    const todo = this.resto + texto
    if (!this.finDeLinea && !this.decidirFinDeLinea(todo)) {
      this.resto = todo
      return
    }
    const lineas = todo.split(this.finDeLinea)
    this.resto = lineas.pop() ?? ''
    for (const l of lineas) this.linea(l)
  }

  /** Una fila de una hoja de Excel o de una tabla, ya en celdas (xlsx.ts, tabla.ts). `fila`: su número
   *  en la hoja, si se sabe (Excel no guarda las filas vacías: se cuentan por el salto). */
  agregarFila(celdas: string[], fila?: number): void {
    this.deTexto = false
    if (fila !== undefined && fila > this.lineaDelArchivo) {
      if (this.parte) this.parte.vacias += fila - this.lineaDelArchivo - 1
      this.lineaDelArchivo = fila
    } else {
      this.lineaDelArchivo++
    }
    if (!celdas.length) {
      if (this.parte) this.parte.vacias++
      return
    }
    if (this.estado === 'datos') this.datos(celdas)
    else this.fila(celdas, this.sep)
  }

  /** «\n» (o «\r\n») o «\r» solo: lo dice el primer salto de línea. false si todavía no apareció. */
  private decidirFinDeLinea(t: string): boolean {
    const n = t.indexOf('\n')
    const r = t.indexOf('\r')
    if (n >= 0 && (r < 0 || r >= n - 1)) this.finDeLinea = '\n'
    else if (r >= 0 && r < t.length - 1) this.finDeLinea = '\r'
    else if (t.length > 1 << 20) this.finDeLinea = '\n' // un mega sin saltos: una sola línea
    return this.finDeLinea !== ''
  }

  private abrirParte(nombre: string, continuacion: boolean, inicial = false): ParteAbierta {
    return {
      nombre, cabeceras: 0, arriba: 0, vacias: 0, filas0: this.filasArchivo, descartadas0: this.descartadas, motivos: {},
      sinLeer: null, cortada: false, continuacion, inicial,
    }
  }

  /** Cierra la hoja o el CSV que se estaba leyendo: queda en `partes` con todas sus filas contadas. Una
   *  hoja que sigue a otra en la que ninguna fila tiene un número de cliente (y alguna tiene otra cosa
   *  en su lugar) no son compras (un resumen, una tabla dinámica): no se lee y se dice por qué. Si solo
   *  trae el pie de totales, títulos o vacías, se leyó (no había compras que perder). */
  private cerrarParte(): void {
    const p = this.parte
    if (!p) return
    this.parte = null
    const lineas = this.lineaDelArchivo
    if (p.inicial && !lineas) return
    let filas = this.filasArchivo - p.filas0
    let descartadas = this.descartadas - p.descartadas0
    let sinLeer = p.sinLeer
    if (!sinLeer && this.estado === 'buscando' && this.candidatas.length) sinLeer = 'sinCabecera'
    if (!sinLeer && p.continuacion && filas > 0 && filas === descartadas && (p.motivos.clienteNoNumero || p.motivos.sinCliente)
        && Object.keys(p.motivos).every(m => SIN_NUMERO_DE_CLIENTE.has(m))) {
      this.filasArchivo -= filas
      this.descartadas -= descartadas
      this.primerasDescartadas = this.primerasDescartadas.filter(d => d.archivo !== p.nombre)
      sinLeer = 'sinCompras'
      filas = 0
      descartadas = 0
    }
    this.partes.push({
      nombre: p.nombre, lineas, compras: filas - descartadas, descartadas, motivos: sinLeer ? {} : p.motivos,
      cabeceras: p.cabeceras, arriba: sinLeer ? 0 : p.arriba, vacias: p.vacias, sinLeer, cortada: p.cortada,
    })
  }

  /** Lo que quedó a medio leer del archivo anterior: la última línea sin salto y una comilla que no cerró. */
  private cerrarArchivo(): void {
    if (this.resto) {
      const r = this.resto
      this.resto = ''
      if (!this.finDeLinea) this.finDeLinea = '\n'
      for (const l of r.split(this.finDeLinea)) this.linea(l)
    }
    while (this.pendientes.length) this.soltarPendientes()
  }

  private linea(cruda: string): void {
    const l = cruda.charCodeAt(cruda.length - 1) === 13 ? cruda.slice(0, -1) : cruda
    if (this.pendientes.length) return this.seguirEntreComillas(l)
    this.lineaDelArchivo++ // también las vacías: el número tiene que ser el que se ve al abrirlo
    if (!l.trim()) {
      if (this.parte) this.parte.vacias++
      return
    }
    if (this.estado === 'datos') {
      // El CSV de siempre no trae comillas: se parte directo (14 millones de filas por año).
      if (l.indexOf('"') < 0) return this.datos(l.split(this.sep))
      const c = partirLinea(l, this.sep)
      if (c) return this.datos(c)
      this.pendientes.push(l)
      return
    }
    // Antes de los datos el separador sale de cada línea: el de la cabecera queda para el resto.
    const sep = this.estado === 'buscando' ? detectarSeparador(l) : this.sep
    const c = partirLinea(l, sep)
    if (c) this.fila(c, sep)
    else this.pendientes.push(l)
  }

  /** Una fila con un texto entre comillas que trae saltos de línea: se junta hasta que la comilla
   *  cierra (en Excel es una sola fila, y así se cuenta). */
  private seguirEntreComillas(l: string): void {
    this.pendientes.push(l)
    const sep = this.estado === 'buscando' ? detectarSeparador(this.pendientes[0]) : this.sep
    const c = partirLinea(this.pendientes.join('\n'), sep)
    if (c) {
      this.pendientes = []
      if (this.estado === 'datos') this.datos(c)
      else this.fila(c, sep)
    } else if (this.pendientes.length >= LINEAS_ENTRE_COMILLAS) {
      this.soltarPendientes()
    }
  }

  /** Una comilla que no cierra era una comilla suelta (un «"Super» mal escrito): la primera línea va
   *  tal cual y las que se habían juntado se leen de nuevo. */
  private soltarPendientes(): void {
    const [primera, ...resto] = this.pendientes
    this.pendientes = []
    const sep = this.estado === 'buscando' ? detectarSeparador(primera) : this.sep
    const c = primera.split(sep)
    if (this.estado === 'datos') this.datos(c)
    else this.fila(c, sep)
    for (const l of resto) this.linea(l)
  }

  /** Una fila antes de los datos: los nombres de las columnas, lo que haya arriba de ellos (un
   *  título) o, si hay que preguntar las columnas, la primera fila de datos (de ejemplo). */
  private fila(c: string[], sep: string): void {
    const vacia = c.every(x => !x.trim())
    switch (this.estado) {
      case 'datos':
        return this.datos(c)
      case 'primera':
        if (this.lectura && !this.lectura.columnas.some(x => x.ejemplo)) {
          this.lectura.columnas.forEach((col, k) => { col.ejemplo = ejemplo(c[k]) })
        }
        this.estado = 'datos'
        return this.datos(c)
      case 'continuando': {
        // Una hoja que sigue a la anterior: los nombres repetidos se saltean y todo lo demás son filas.
        if (vacia) {
          if (this.parte) this.parte.vacias++
          return
        }
        if (clavesDeColumnas(c).join('|') === this.firma) {
          if (this.parte) this.parte.cabeceras++
          this.estado = 'datos'
          return
        }
        if (IMPRESCINDIBLES.every(k => adivinarColumnas(c).mapa[k])) {
          // Otra hoja con sus propios nombres (otras columnas u otro orden): se leen de nuevo.
          this.idx = null
          this.estado = 'buscando'
          if (this.parte) this.parte.continuacion = false
          return this.buscarCabecera(c, sep)
        }
        this.estado = 'primera'
        return this.fila(c, sep)
      }
      case 'pidiendo': {
        if (vacia) {
          if (this.parte) this.parte.vacias++
          return
        }
        const p = this.pedido!
        p.columnas.forEach((col, k) => { col.ejemplo = ejemplo(c[k]) })
        throw new HayQueElegirColumnas(p)
      }
      case 'buscando':
        if (vacia) {
          if (this.parte) this.parte.vacias++
          return
        }
        this.buscarCabecera(c, sep)
    }
  }

  /** ¿Es esta fila la de los nombres de las columnas? Con el mapa que eligió quien carga, la que tiene
   *  esas columnas; si no, la que trae dos o más datos conocidos (columnas.ts). Si se reconoce pero
   *  falta algo o hay dudas, se pregunta con la fila siguiente de ejemplo. */
  private buscarCabecera(c: string[], sep: string): void {
    const elegido = this.mapaElegido
    const sinElegir = elegido ? IMPRESCINDIBLES.filter(k => !elegido[k]) : []
    if (sinElegir.length) throw new ArchivoInvalido(`Faltan columnas: ${sinElegir.join(', ')}.`)
    if (elegido && esPorPosicion(elegido)) {
      // Un archivo sin los nombres de las columnas: quien carga eligió cada una por su lugar.
      this.usarCabecera(c.map((_, k) => `Columna ${k + 1}`), c.map((_, k) => clavePorPosicion(k)), elegido, sep, true, false)
      return this.fila(c, sep)
    }
    const claves = clavesDeColumnas(c)
    const tiene = (m: Mapa) => IMPRESCINDIBLES.every(k => m[k]) && Object.values(m).every(k => k && claves.includes(k))
    if (elegido && tiene(elegido)) return this.usarCabecera(c, claves, elegido, sep, true, true)
    const recordado = elegido ? undefined : this.recordados[claves.join('|')]
    if (recordado && tiene(recordado)) return this.usarCabecera(c, claves, recordado, sep, true, true)
    const a = adivinarColumnas(c)
    if (a.reconocidas >= 2) {
      // Sin dudas se lee aunque haya un mapa elegido: es otra hoja u otro CSV del zip, con sus nombres.
      if (!hayQuePreguntar(a)) return this.usarCabecera(c, claves, a.mapa, sep, false, true)
      // Con cliente, fecha y venta se pregunta ya; sin alguno puede ser otra tabla (un resumen antes
      // de los datos): se sigue buscando y, si no aparece nada mejor, se pregunta con esta (rendirse).
      if (!elegido && IMPRESCINDIBLES.every(k => a.mapa[k])) {
        this.sep = sep
        this.estado = 'pidiendo'
        this.pedido = { archivo: this.archivo, columnas: columnasDe(c, claves), sugerido: a.mapa, faltan: a.faltan, dudas: a.dudas, sinCabecera: false }
        return
      }
    }
    this.candidatas.push(c)
    if (this.candidatas.length >= FILAS_PARA_BUSCAR_CABECERA) this.rendirse()
  }

  /** `esFila`: los nombres son una fila del archivo (si no, las columnas van por su lugar). */
  private usarCabecera(nombres: string[], claves: string[], mapa: Mapa, sep: string, elegidas: boolean, esFila: boolean): void {
    const donde = (campo: Campo) => {
      const k = mapa[campo]
      if (!k) return -1
      // Por su lugar («#3»), aunque la primera fila tenga menos celdas que las demás.
      return k.startsWith('#') ? Number(k.slice(1)) - 1 : claves.indexOf(k)
    }
    const faltan = IMPRESCINDIBLES.filter(c => donde(c) < 0)
    if (faltan.length) throw new ArchivoInvalido(`Faltan columnas: ${faltan.join(', ')}.`)
    this.idx = Object.fromEntries(COLUMNAS.map(c => [c, donde(c)])) as Record<Columna, number>
    this.opc = {}
    for (const o of OPCIONALES) if (donde(o) >= 0) this.opc[o] = donde(o)
    this.usaCosto = this.idx.margen_neto_sin_iva < 0 && this.opc.costo !== undefined && !this.sinUsarCosto
    this.conMargen = this.idx.margen_neto_sin_iva >= 0 || this.usaCosto
    // Otra hoja u otro CSV con sus propios nombres: la promoción vale desde el primero que la trae.
    for (const o of DE_LA_PROMOCION) if (this.opc[o] !== undefined) this.columnasPromo.add(o)
    this.conPromo = this.columnasPromo.size > 0
    this.conMonto = this.columnasPromo.has('descuento')
    this.sinTicket = this.idx.id_ticket < 0
    this.sep = sep
    this.firma = claves.join('|')
    // Una fila de un CSV con más celdas que esto corrió las columnas (ver datos).
    this.ancho = nombres.length
    if (!esFila) for (const c of [...COLUMNAS, ...OPCIONALES]) this.ancho = Math.max(this.ancho, donde(c) + 1)
    this.estado = 'primera'
    if (this.parte) {
      this.parte.arriba += this.candidatas.length
      if (esFila) this.parte.cabeceras++
    }
    this.candidatas = []
    this.pedido = null
    const kVenta = donde('venta_neta_sin_iva')
    this.lectura ??= {
      archivo: this.archivo, columnas: columnasDe(nombres, claves), mapa, firma: this.firma, elegidas,
      sinCabecera: esPorPosicion(mapa),
      venta: {
        columna: copia((nombres[kVenta] ?? '').trim()) || `Columna ${kVenta + 1}`,
        iva: esFila ? ivaDeLaVenta(nombres, kVenta) : 'noDice',
      },
    }
  }

  /** No apareció una fila con cliente, fecha y venta: se pregunta con la que más datos reconoce (o, si
   *  ninguna reconoce dos, la primera con más celdas llenas). Si esa parece de datos (números,
   *  fechas), el archivo no tiene cabecera y las columnas van por su lugar («Columna 1»…). Si la mejor
   *  tiene menos de tres columnas, no tiene sentido preguntar: se dice que no se encontraron. */
  private rendirse(): never {
    const llenas = (f: string[]) => f.filter(x => x.trim()).length
    const adivinadas = this.candidatas.map(f => adivinarColumnas(f))
    const puntos = (k: number) => (adivinadas[k].reconocidas >= 2 ? adivinadas[k].reconocidas * 1000 : 0) + llenas(this.candidatas[k])
    let mejor = 0
    for (let k = 1; k < this.candidatas.length; k++) if (puntos(k) > puntos(mejor)) mejor = k
    const fila = this.candidatas[mejor]
    const a = adivinadas[mejor]
    const sinNombres = a.reconocidas < 2
    const porLugar = sinNombres && pareceDeDatos(fila)
    const nombres = porLugar ? fila.map((_, k) => `Columna ${k + 1}`) : fila
    const claves = porLugar ? fila.map((_, k) => clavePorPosicion(k)) : clavesDeColumnas(fila)
    const ej = (porLugar ? fila : this.candidatas[mejor + 1]) ?? []
    const sugerido = porLugar ? {} : a.mapa
    const miradas = this.lineaDelArchivo
    const inutil = llenas(fila) < IMPRESCINDIBLES.length
    this.candidatas = []
    if (this.parte) {
      this.parte.sinLeer = 'sinCabecera'
      this.parte.cortada = miradas >= FILAS_PARA_BUSCAR_CABECERA
    }
    throw new HayQueElegirColumnas({
      archivo: this.archivo,
      columnas: nombres.map((n, k) => ({ nombre: n.trim() || `Columna ${k + 1}`, clave: claves[k], ejemplo: ejemplo(ej[k]) })),
      sugerido, faltan: COLUMNAS.filter(c => !sugerido[c]), dudas: porLugar ? {} : a.dudas, sinCabecera: sinNombres,
    }, true, inutil, miradas)
  }

  private unico(t: string): string {
    let u = this.textos.get(t)
    if (u === undefined) {
      u = copia(t)
      this.textos.set(u, u)
    }
    return u
  }

  private indiceMes(mes: string): number {
    let i = this.idxMes.get(mes)
    if (i === undefined) {
      i = this.meses.length
      this.meses.push(mes)
      this.filasMes.push(0)
      this.idxMes.set(mes, i)
    }
    return i
  }

  private indiceCategoria(nombre: string): number {
    let i = this.idxCategoria.get(nombre)
    if (i === undefined) {
      if (this.categorias.length >= MAX_CATEGORIAS - 1) {
        i = MAX_CATEGORIAS - 1
        this.categorias[i] = 'Otras'
      } else {
        i = this.categorias.length
        this.categorias.push(nombre)
      }
      this.idxCategoria.set(nombre, i)
    }
    return i
  }

  /** Subcategoría por cliente (con los meses en que la compró), producto por mes y el catálogo.
   *  `compra`: la compra entera, si sus filas no vienen juntas (si no, alcanza con idTicket). */
  private sumarDetalle(c: string[], cliente: number, mes: string, ic: number, compra: EstadoDeCompra | null,
                       venta: number, unidades: number, mp: 0 | 1 | 2, margen = 0, sinCosto = false) {
    const o = this.opc
    if (o.subcategoria !== undefined) {
      const sub = this.unico(((c[o.subcategoria] ?? '').trim() || 'Sin subcategoría').slice(0, 120))
      const clave = `${cliente}|${ic}|${sub}`
      let s = this.porClienteSub.get(clave)
      if (!s) {
        s = { cliente, cat: ic, sub, meses: 0, venta: 0, unidades: 0 }
        this.porClienteSub.set(clave, s)
      }
      const im = this.indiceMes(mes)
      if (im < MAX_MESES) s.meses |= 1 << im
      s.venta += venta
      s.unidades += unidades
    }
    if (o.sku !== undefined) {
      const sku = this.unico((c[o.sku] ?? '').trim())
      if (!sku) return
      const clave = `${sku}|${mes}`
      let k = this.porSkuMes.get(clave)
      if (!k) {
        k = { venta: 0, margen: 0, unidades: 0, tickets: 0, ultimoTicket: 0, sinCosto: false }
        this.porSkuMes.set(clave, k)
      }
      k.venta += venta
      k.margen += margen
      if (sinCosto) k.sinCosto = true
      k.unidades += unidades
      if (compra) {
        const skus = compra.skus ??= new Set()
        if (!skus.has(sku)) {
          skus.add(sku)
          k.tickets++
        }
      } else if (k.ultimoTicket !== this.idTicket) {
        k.tickets++
        k.ultimoTicket = this.idTicket
      }
      if (!this.productos.has(sku)) {
        const t = (j: number | undefined) => (j === undefined ? '' : this.unico((c[j] ?? '').trim().slice(0, 160)))
        this.productos.set(sku, [t(o.producto), this.categorias[ic] ?? '', t(o.subcategoria), t(o.marca), NOMBRE_MP[mp]])
      }
    }
  }

  /** Si esta tabla de detalle tiene algo (depende de las columnas del archivo). */
  tieneDetalle(nombre: NombreDetalle): boolean {
    if (nombre === 'cliente_mes_categoria') return this.porClienteMes.size > 0
    if (nombre === 'cliente_subcategoria') return this.porClienteSub.size > 0
    return this.porSkuMes.size > 0
  }

  /** Las filas de una tabla de detalle en CSV (separado por ;), empezando por la cabecera. */
  *lineasDeDetalle(nombre: NombreDetalle): Generator<string> {
    const limpio = (t: string) => (/[;"\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t)
    if (nombre === 'cliente_mes_categoria') {
      yield 'id_cliente;mes;categoria;venta;unidades;tickets'
      for (const a of this.porClienteMes.values()) {
        for (let k = 0; k < a.categoria.length; k++) {
          if (!a.catTickets[k] && !a.categoria[k]) continue
          yield `${a.cliente};${a.mes};${limpio(this.categorias[k] ?? 'Otras')};${Math.round(a.categoria[k])};${Math.round(a.catUnidades[k] * 100) / 100};${a.catTickets[k]}`
        }
      }
    } else if (nombre === 'cliente_subcategoria') {
      yield 'id_cliente;categoria;subcategoria;meses;venta;unidades'
      for (const s of this.porClienteSub.values()) {
        const meses = this.meses.filter((_, i) => s.meses & (1 << i)).sort().join('|')
        yield `${s.cliente};${limpio(this.categorias[s.cat] ?? 'Otras')};${limpio(s.sub)};${meses};${Math.round(s.venta)};${Math.round(s.unidades * 100) / 100}`
      }
    } else if (nombre === 'producto_mes') {
      // El margen va al final y solo si el archivo lo trae (o trae el costo): sin él, el mes queda sin margen por
      // artículo (no con margen 0). Con el costo, «margen_sabe»: 0 si alguna línea de ese artículo vino sin costo.
      yield this.usaCosto ? 'sku;mes;venta;unidades;tickets;margen;margen_sabe'
        : this.conMargen ? 'sku;mes;venta;unidades;tickets;margen' : 'sku;mes;venta;unidades;tickets'
      for (const [clave, k] of this.porSkuMes) {
        const [sku, mes] = clave.split('|')
        const fila = `${limpio(sku)};${mes};${Math.round(k.venta)};${Math.round(k.unidades * 100) / 100};${k.tickets}`
        yield this.usaCosto ? `${fila};${Math.round(k.margen)};${k.sinCosto ? 0 : 1}`
          : this.conMargen ? `${fila};${Math.round(k.margen)}` : fila
      }
    } else {
      yield 'sku;producto;categoria;subcategoria;marca;marca_propia'
      for (const [sku, p] of this.productos) yield [sku, ...p].map(limpio).join(';')
    }
  }

  /** `nueva`: si la compra cuenta para este total (sin saberlo, es nueva si no es la de la fila anterior). */
  private sumarDim(mes: string, dim: Dimension, valor: string, venta: number, margen: number, unidades: number, nueva?: boolean) {
    const clave = `${mes}|${dim}|${valor}`
    let a = this.dims.get(clave)
    if (!a) {
      a = { venta: 0, margen: 0, unidades: 0, tickets: 0, ultimoTicket: 0 }
      this.dims.set(clave, a)
    }
    a.venta += venta
    a.margen += margen
    a.unidades += unidades
    if (nueva === undefined) {
      if (a.ultimoTicket !== this.idTicket) {
        a.tickets++
        a.ultimoTicket = this.idTicket
      }
    } else if (nueva) {
      a.tickets++
    }
  }

  private descartar(motivo: Motivo, dato: string): void {
    this.descartadas++
    if (this.parte) this.parte.motivos[motivo] = (this.parte.motivos[motivo] ?? 0) + 1
    if (this.primerasDescartadas.length < DESCARTADAS_A_MOSTRAR) {
      this.primerasDescartadas.push({ fila: this.lineaDelArchivo, archivo: this.archivo, motivo, dato: copia(dato.trim().slice(0, 40)) })
    }
  }

  /** Una fila sin número de cliente: el pie con los totales, una fila vacía, un título u otra cosa. */
  private sinCliente(c: string[], dato: string): void {
    let llenas = 0
    let primera = ''
    for (const x of c) {
      const t = x.trim()
      if (!t) continue
      llenas++
      if (!primera) primera = t
    }
    if (!llenas) return this.descartar('filaVacia', '')
    if (TOTALES.test(primera)) return this.descartar('filaDeTotales', primera)
    if (llenas === 1 && !SOLO_NUMERO.test(primera)) return this.descartar('titulo', primera)
    this.descartar(dato.trim() ? 'clienteNoNumero' : 'sinCliente', dato)
  }

  /** En un CSV, una fila con más celdas llenas que nombres de columnas: una coma (o un punto y coma)
   *  sin comillas corrió las columnas. Se descarta y se dice (leerla daría otro dato por la venta).
   *  El dato es «celdas:nombres» («11:9»): la pantalla lo dice en cada idioma. */
  private sobranColumnas(c: string[]): boolean {
    for (let k = this.ancho; k < c.length; k++) {
      if (c[k].trim()) {
        this.descartar('columnasDeMas', `${c.length}:${this.ancho}`)
        return true
      }
    }
    return false
  }

  /** La fecha de una fila: el mes, el día y si sirve. Se guarda la última, que las filas de un
   *  mismo ticket repiten. */
  private leerLaFecha(fecha: string): void {
    this.fechaAnterior = fecha
    this.claveDia = -1
    this.acumDia = null
    const orden = ordenDeLaFecha(fecha)
    if (orden) this.verOrden(orden, fecha)
    const n = leerFecha(fecha, this.mesPrimero)
    if (n <= 0) {
      this.problemaFecha = n === 0 ? 'sinFecha' : 'fechaIlegible'
      return
    }
    const crudo = mesDeNumero(n)
    this.problemaFecha = problemaDelMes(crudo, this.mesActual)
    this.mesFecha = this.unico(crudo)
    if (!this.problemaFecha) this.iMes = this.indiceMes(this.mesFecha)
    const d = n % 100
    this.diaFecha = d >= 1 && d <= 31 ? d : 0
    // Para la venta de cada día, solo un día que el mes tiene («31/02» no).
    this.claveDia = !this.problemaFecha && d >= 1 && d <= diasDelMes(crudo) ? this.iMes * 32 + d : -1
    this.acumDia = null
  }

  /** Lo acumulado de un día (o de un día y una categoría): se crea la primera vez. */
  private delDia(mapa: Map<number, AcumDia>, clave: number): AcumDia {
    let a = mapa.get(clave)
    if (!a) {
      a = { venta: 0, margen: 0, tickets: 0 }
      mapa.set(clave, a)
    }
    return a
  }

  /** Lo que dice una fecha «11/02/2026» del orden de todas: si una dice que el mes va primero y otra
   *  que el día, no se puede saber (se dice); si el mes va primero y ya se leyeron fechas ambiguas con
   *  el día primero, se lee todo de nuevo. Mientras ninguna lo diga, el día va primero (como acá). */
  private verOrden(orden: OrdenDeFecha | 'ambigua', fecha: string): void {
    if (orden === 'ambigua') {
      if (!this.ordenVisto) {
        this.fechasAmbiguas++
        if (!this.ejemploAmbiguo) this.ejemploAmbiguo = copia(fecha.trim().slice(0, 30))
      }
      return
    }
    if (!this.ejemploDeOrden[orden]) this.ejemploDeOrden[orden] = copia(fecha.trim().slice(0, 30))
    const otro: OrdenDeFecha = orden === 'dia' ? 'mes' : 'dia'
    if (this.ejemploDeOrden[otro] || this.fechasElegidas === otro) {
      const [delDia, delMes] = orden === 'dia' ? [fecha.trim(), this.ejemploDeOrden.mes] : [this.ejemploDeOrden.dia, fecha.trim()]
      throw new ArchivoInvalido(delDia && delMes
        ? `Las fechas vienen escritas de dos formas: «${delDia}» tiene el día primero y «${delMes}» el mes primero. No puedo saber cuál es cuál: corregí las fechas para que vengan todas igual (por ejemplo 2026-11-15) y cargalo de nuevo.`
        : `Elegiste que en las fechas va primero ${this.fechasElegidas === 'mes' ? 'el mes' : 'el día'}, pero «${fecha.trim()}» dice que no. Cargalo de nuevo sin cambiar las fechas.`)
    }
    if (this.ordenVisto) return
    this.ordenVisto = orden
    if (this.fechasElegidas || orden === 'dia') return
    if (this.fechasAmbiguas > 0) {
      throw new HayQueReleer({ fechas: 'mes' }, `«${this.ejemploAmbiguo}» se leyó con el día primero y «${fecha.trim()}» dice que el mes va primero`)
    }
    this.mesPrimero = true
  }

  private canal(texto: string): number {
    let k = this.canales.get(texto)
    if (k === undefined) {
      k = canalDe(texto)
      if (this.canales.size < 1000) this.canales.set(copia(texto), k)
    }
    return k
  }

  /** Si esta compra ya se había contado para el cliente en el mes (y no es la de la fila anterior). */
  private yaContada(a: Acum, clave: number | string): boolean {
    const v = a.vistas
    if (Array.isArray(v)) {
      if (v.includes(clave)) return true
      v.push(clave)
      if (v.length > COMPRAS_EN_LISTA) a.vistas = new Set(v)
      return false
    }
    if (v.has(clave)) return true
    v.add(clave)
    return false
  }

  /** Una fila de compras, ya en celdas. */
  private datos(c: string[]): void {
    const i = this.idx!
    this.filasArchivo++
    if (this.deTexto && c.length > this.ancho && this.sobranColumnas(c)) return
    const crudoCliente = c[i.id_cliente]
    let cliente = Number(crudoCliente)
    if (!Number.isInteger(cliente) || cliente <= 0) cliente = clienteEscrito(crudoCliente)
    if (cliente <= 0) {
      const dato = crudoCliente ?? ''
      // Los nombres de las columnas otra vez (dos CSV pegados, otra tabla de la página): no es una compra.
      if (dato.trim() && clavesDeColumnas(c).join('|') === this.firma) {
        this.filasArchivo--
        if (this.parte) this.parte.cabeceras++
        return
      }
      return this.sinCliente(c, dato)
    }
    const fecha = c[i.fecha] ?? ''
    if (fecha !== this.fechaAnterior) this.leerLaFecha(fecha)
    if (this.problemaFecha) return this.descartar(this.problemaFecha, fecha)
    const mes = this.mesFecha
    const dia = this.diaFecha
    // La venta y el margen antes que las unidades: si dicen el separador decimal, sirve para ellas.
    const venta = this.nVenta.leer(c[i.venta_neta_sin_iva])
    // Sin la columna del margen y con la del costo (etapa 5): margen = venta − costo. Una celda sin costo no es costo 0
    // (el margen saldría igual a la venta): su margen va en 0, como sin margen, y su artículo queda sin margen.
    let margen: number
    let costo = 0
    let sinCosto = false
    if (this.usaCosto) {
      const celda = c[this.opc.costo!] ?? ''
      if (!/\d/.test(celda)) {
        sinCosto = true
        margen = 0
        this.lineasSinCosto++
      } else {
        costo = this.nCosto.leer(celda)
        margen = venta - costo
      }
    } else {
      margen = this.nMargen.leer(c[i.margen_neto_sin_iva])
    }
    const unidades = this.nUnidades.leer(c[i.unidades])
    if (this.usaCosto && !sinCosto) this.mirarElCosto(costo, venta, unidades)
    const sucursal = this.unico((c[i.sucursal] ?? '').trim() || 'Sin sucursal')
    const categoria = this.unico(((c[i.categoria] ?? '').trim() || 'Sin categoría').replace(/=/g, '-'))
    const canal = this.canal(c[i.canal] ?? '')
    const mp = this.opc.marca_propia !== undefined ? marcaPropia(c[this.opc.marca_propia] ?? '') : 2
    if (this.opc.cedula !== undefined && !this.cedulas.has(cliente)) {
      const ced = (c[this.opc.cedula] ?? '').trim()
      if (ced) this.cedulas.set(cliente, ced.slice(0, 30))
    }
    // Sin número de ticket (no viene la columna o la celda está vacía), una compra es lo que un
    // cliente compró el mismo día, en la misma sucursal y por el mismo canal.
    const crudoTicket = this.sinTicket ? '' : (c[i.id_ticket] ?? '').trim()
    const ticket = crudoTicket || `${cliente}|${mes}-${dia}|${sucursal}|${canal}`

    const clave = `${cliente}|${mes}`
    let a = this.porClienteMes.get(clave)
    if (!a) {
      a = {
        cliente, mes, venta: 0, margen: 0, unidades: 0, tickets: 0, dias: 0,
        canal: new Float64Array(CANALES.length), mp: new Float64Array(3),
        sucursal: new Map(), categoria: new Float32Array(MAX_CATEGORIAS),
        catUnidades: new Float32Array(MAX_CATEGORIAS), catTickets: new Uint16Array(MAX_CATEGORIAS), vistas: [],
        ventaPromo: 0, descuento: 0,
      }
      this.porClienteMes.set(clave, a)
    }
    this.filasMes[this.iMes]++
    if (this.conPromo) this.sumarPromo(c, a, venta)
    a.venta += venta
    a.margen += margen
    a.unidades += unidades
    if (dia) a.dias |= 1 << (dia - 1)
    a.canal[canal] += venta
    a.mp[mp] += venta
    a.sucursal.set(sucursal, (a.sucursal.get(sucursal) ?? 0) + venta)
    const ic = this.indiceCategoria(categoria)
    a.categoria[ic] += venta
    a.catUnidades[ic] += unidades
    const nombreCat = this.categorias[ic]
    // La venta del día y la del día y la categoría (las compras se cuentan abajo, como las del mes).
    let enDia: AcumDia | null = null
    let enDiaCat: AcumDia | null = null
    let enDiaCanal: AcumDia | null = null
    if (this.claveDia >= 0) {
      enDia = this.acumDia ??= this.delDia(this.porDia, this.claveDia)
      enDiaCat = this.delDia(this.porDiaCat, this.claveDia * MAX_CATEGORIAS + ic)
      enDiaCanal = this.delDia(this.porDiaCanal, this.claveDia * CANALES.length + canal)
      enDia.venta += venta
      enDia.margen += margen
      enDiaCat.venta += venta
      enDiaCat.margen += margen
      enDiaCanal.venta += venta
      enDiaCanal.margen += margen
    } else {
      this.sinDia++
    }

    if (this.desordenado) {
      // Cada compra con lo que ya se contó de ella: se cuenta una vez venga donde venga cada fila.
      const id = crudoTicket ? `${cliente}|${mes}|${dia}|${crudoTicket}` : ticket
      let compra = this.compras.get(id)
      if (!compra) {
        compra = { c0: 0, c1: 0, mp: 0, canales: 0, sucursales: [], skus: null }
        this.compras.set(copia(id), compra)
        a.tickets++
        if (enDia) enDia.tickets++
      }
      const bit = 1 << (ic % 32)
      const nuevaCat = ic < 32 ? !(compra.c0 & bit) : !(compra.c1 & bit)
      if (nuevaCat) {
        if (ic < 32) compra.c0 |= bit
        else compra.c1 |= bit
        a.catTickets[ic]++
        if (enDiaCat) enDiaCat.tickets++
      }
      const nuevaSuc = !compra.sucursales.includes(sucursal)
      if (nuevaSuc) compra.sucursales.push(sucursal)
      const nuevoCanal = !(compra.canales & (1 << canal))
      compra.canales |= 1 << canal
      if (nuevoCanal && enDiaCanal) enDiaCanal.tickets++
      const nuevaMp = !(compra.mp & (1 << mp))
      compra.mp |= 1 << mp
      this.sumarDetalle(c, cliente, mes, ic, compra, venta, unidades, mp, margen, sinCosto)
      this.sumarDim(mes, 'categoria', nombreCat, venta, margen, unidades, nuevaCat)
      this.sumarDim(mes, 'sucursal', sucursal, venta, margen, unidades, nuevaSuc)
      this.sumarDim(mes, 'canal', CANALES[canal], venta, margen, unidades, nuevoCanal)
      this.sumarDim(mes, 'marca_propia', NOMBRE_MP[mp], venta, margen, unidades, nuevaMp)
      return
    }

    if (ticket !== this.ultimoTicket || a !== this.ultimoAcum || dia !== this.ultimoDia) {
      // Una compra nueva. Si ya se había contado (sus filas no vienen juntas), se cuenta de otra forma.
      if (this.yaContada(a, crudoTicket ? claveDeCompra(crudoTicket, dia) : ticket)) {
        throw new HayQueReleer({ desordenado: true }, `las filas de una compra no vienen juntas (fila ${this.lineaDelArchivo})`)
      }
      a.tickets++
      if (enDia) enDia.tickets++
      this.idTicket++
      this.ultimoTicket = ticket
      this.ultimoAcum = a
      this.ultimoDia = dia
      this.mascaraTicket = [0, 0]
      this.canalesTicket = 0
    }
    if (!(this.canalesTicket & (1 << canal))) {
      this.canalesTicket |= 1 << canal
      if (enDiaCanal) enDiaCanal.tickets++
    }
    const mitad = ic < 32 ? 0 : 1
    const bit = 1 << (ic % 32)
    if (!(this.mascaraTicket[mitad] & bit)) {
      this.mascaraTicket[mitad] |= bit
      a.catTickets[ic]++
      if (enDiaCat) enDiaCat.tickets++
    }
    this.sumarDetalle(c, cliente, mes, ic, null, venta, unidades, mp, margen, sinCosto)

    this.sumarDim(mes, 'categoria', nombreCat, venta, margen, unidades)
    this.sumarDim(mes, 'sucursal', sucursal, venta, margen, unidades)
    this.sumarDim(mes, 'canal', CANALES[canal], venta, margen, unidades)
    this.sumarDim(mes, 'marca_propia', NOMBRE_MP[mp], venta, margen, unidades)
  }

  /** La promoción de la línea (Ecosistema, etapa 4): si fue con promoción (dice cuál, tiene descuento o un % de
   *  descuento), su venta y su descuento van al cliente en el mes. El descuento va sin signo (hay archivos que lo anotan
   *  negativo); en una devolución (venta negativa), resta. */
  private sumarPromo(c: string[], a: Acum, venta: number): void {
    const o = this.opc
    let descuento = 0
    if (o.descuento !== undefined) {
      descuento = Math.abs(this.nDescuento.leer(c[o.descuento]))
      if (venta < 0) descuento = -descuento
    }
    const con = descuento !== 0 || (o.promocion !== undefined && esConPromocion(c[o.promocion]))
      || (o.descuento_pct !== undefined && hayPorcentaje(c[o.descuento_pct]))
    if (!con) return
    a.ventaPromo += venta
    a.descuento += descuento
    this.lineasPromo++
    this.ventaPromo += venta
    this.descuentoTotal += descuento
  }

  /** Si «Costo» es el de la línea o el de una unidad: en las líneas de 2 unidades o más, el de la línea × las unidades
   *  pasa la venta (con un margen normal) y el de una unidad no. Con 3 de cada 4 como «de una unidad», se lee de nuevo
   *  sin el costo (el margen del mes saldría mal sin ningún aviso). `alFinal`: con menos líneas, al terminar. */
  private mirarElCosto(costo: number, venta: number, unidades: number, alFinal = false) {
    if (!alFinal) {
      if (!(unidades >= 2) || !(venta > 0) || !(costo > 0)) return
      if (costo * unidades > venta * 1.05) this.costoDeLinea++
      else this.costoDeUnidad++
    }
    const vistas = this.costoDeLinea + this.costoDeUnidad
    if ((vistas >= LINEAS_PARA_EL_COSTO || (alFinal && vistas >= 10))
        && this.costoDeUnidad > COSTO_POR_UNIDAD * this.costoDeLinea) {
      throw new HayQueReleer({ costo: 'no' }, COSTO_NO_USADO)
    }
  }

  terminar(): Resumen {
    if (this.usaCosto) this.mirarElCosto(0, 0, 0, true)
    this.cerrarArchivo()
    // Un archivo corto en el que no apareció ninguna fila con los nombres de las columnas (si ya se
    // leyó otra hoja u otro CSV, lo del final sin nombres se deja, pero se dice).
    if (this.estado === 'buscando' && this.candidatas.length && !this.lectura) this.rendirse()
    this.cerrarParte()
    if (!this.filasArchivo) {
      const sinLeer = this.partes.filter(p => p.sinLeer)
      throw new ArchivoInvalido(sinLeer.length
        ? `El archivo no tiene filas de compras: no se leyó ${sinLeer.map(p => `«${p.nombre}»`).join(', ')} (no trae los nombres de las columnas ni números de cliente).`
        : 'El archivo no tiene filas de compras.')
    }
    const filas: FilaResumen[] = []
    const promo: PromoDelMes[] = []
    const clientesPorDim = new Map<string, number>()
    const sumarCliente = (clave: string) => clientesPorDim.set(clave, (clientesPorDim.get(clave) ?? 0) + 1)
    const clientes = new Set<number>()
    let ventaTotal = 0

    for (const a of this.porClienteMes.values()) {
      clientes.add(a.cliente)
      ventaTotal += a.venta
      let sucursal: string | null = null
      let mejor = -Infinity
      for (const [s, v] of a.sucursal) {
        if (v > 0) sumarCliente(`${a.mes}|sucursal|${s}`)
        if (v > mejor) { mejor = v; sucursal = s }
      }
      const cats: [string, number][] = []
      a.categoria.forEach((v, k) => {
        if (v > 0 && this.categorias[k] !== undefined) cats.push([this.categorias[k], v])
      })
      for (const [nombre] of cats) sumarCliente(`${a.mes}|categoria|${nombre}`)
      a.canal.forEach((v, k) => { if (v > 0) sumarCliente(`${a.mes}|canal|${CANALES[k]}`) })
      a.mp.forEach((v, k) => { if (v > 0) sumarCliente(`${a.mes}|marca_propia|${NOMBRE_MP[k]}`) })
      cats.sort((x, y) => y[1] - x[1])
      const top = cats.slice(0, 3).map(([n, v]) => `${n.slice(0, 60)}=${Math.round(v)}`).join(';')
      filas.push([
        a.cliente, a.mes, Math.round(a.venta), Math.round(a.margen), Math.round(a.unidades), a.tickets,
        contarBits(a.dias), Math.round(a.canal[1]), Math.round(a.canal[2]), Math.round(a.mp[0]),
        sucursal ? sucursal.slice(0, 80) : null, top || null,
      ])
      if (this.conPromo) promo.push([Math.round(a.ventaPromo), this.conMonto ? Math.round(a.descuento) : null])
    }

    const dimensiones: TotalDelMes[] = []
    for (const [clave, d] of this.dims) {
      const [mes, dimension, ...resto] = clave.split('|')
      dimensiones.push({
        mes, dimension: dimension as Dimension, valor: resto.join('|').slice(0, 120),
        venta: Math.round(d.venta), margen: Math.round(d.margen), unidades: Math.round(d.unidades),
        tickets: d.tickets, clientes: clientesPorDim.get(clave) ?? 0,
      })
    }
    const meses = [...new Set(filas.map(f => f[1]))].sort()
    const { dias, diasCategoria, diasCanal } = this.losDias()
    const filasPorMes: Record<string, number> = {}
    this.meses.forEach((m, k) => { if (this.filasMes[k]) filasPorMes[m] = this.filasMes[k] })
    const columnas = [this.nVenta, this.nMargen, this.nUnidades]
    return {
      filas, dimensiones, meses, filasArchivo: this.filasArchivo, descartadas: this.descartadas,
      primerasDescartadas: this.primerasDescartadas, clientes: clientes.size, venta: Math.round(ventaTotal),
      lectura: this.lectura, sinLeer: this.partes.filter(p => p.sinLeer).map(p => p.nombre), partes: this.partes,
      libro: this.hojasDelLibro, origen: this.origen,
      numeros: columnas.map(n => n.dudoso()).filter((n): n is NumeroDudoso => n !== null),
      mezclas: columnas.filter(n => n.mezcla).map(n => ({ campo: n.campo as CampoNumerico, ejemplo: n.mezcla })),
      fechas: this.fechasAmbiguas && !this.ordenVisto
        ? { orden: this.mesPrimero ? 'mes' : 'dia', por: this.fechasElegidas ? 'elegido' : 'costumbre', ejemplo: this.ejemploAmbiguo }
        : this.ordenVisto === 'mes'
          // Al revés de como se escribe acá: no hay nada que elegir, pero se dice (y qué meses quedan).
          ? { orden: 'mes', por: 'archivo', ejemplo: this.ejemploAmbiguo || this.ejemploDeOrden.mes, aclara: this.ejemploDeOrden.mes }
          : null,
      filasPorMes, desordenado: this.desordenado, dias, diasCategoria, diasCanal, sinDia: this.sinDia,
      margenPorArticulo: this.conMargen && this.opc.sku !== undefined,
      margenDe: this.usaCosto ? 'costo' : this.conMargen ? 'margen' : null,
      lineasSinCosto: this.lineasSinCosto,
      // Un código (el texto, en clientesVip.carga.costoNoUsado: es, en y pt).
      costoNoUsado: this.sinUsarCosto && this.opc.costo !== undefined ? 'por_unidad' : null,
      cedulas: [...this.cedulas],
      promo,
      promocion: this.conPromo ? {
        columnas: DE_LA_PROMOCION.filter(o => this.columnasPromo.has(o)), lineas: this.lineasPromo,
        venta: Math.round(this.ventaPromo), descuento: this.conMonto ? Math.round(this.descuentoTotal) : null,
      } : null,
    }
  }

  /** La venta de cada día y de cada día y categoría, en orden. Los clientes distintos de cada día salen de los
   *  días en que compró cada cliente en el mes (los bits de `dias`): no hace falta guardar nada más por fila. */
  private losDias(): { dias: FilaDia[]; diasCategoria: FilaDiaCategoria[]; diasCanal: FilaDiaCanal[] } {
    const fecha = (clave: number) => `${this.meses[Math.floor(clave / 32)]}-${String(clave % 32).padStart(2, '0')}`
    const clientes = new Map<number, number>()
    for (const a of this.porClienteMes.values()) {
      const im = this.idxMes.get(a.mes)
      if (im === undefined) continue
      for (let x = a.dias >>> 0; x; x &= x - 1) {
        const clave = im * 32 + 32 - Math.clz32(x & -x)
        if (this.porDia.has(clave)) clientes.set(clave, (clientes.get(clave) ?? 0) + 1)
      }
    }
    const dias: FilaDia[] = [...this.porDia].map(([clave, d]): FilaDia =>
      [fecha(clave), Math.round(d.venta), Math.round(d.margen), d.tickets, clientes.get(clave) ?? 0])
    const diasCategoria: FilaDiaCategoria[] = [...this.porDiaCat].map(([clave, d]): FilaDiaCategoria => [
      fecha(Math.floor(clave / MAX_CATEGORIAS)), (this.categorias[clave % MAX_CATEGORIAS] ?? 'Otras').slice(0, 120),
      Math.round(d.venta), Math.round(d.margen), d.tickets,
    ])
    const diasCanal: FilaDiaCanal[] = [...this.porDiaCanal].map(([clave, d]): FilaDiaCanal => [
      fecha(Math.floor(clave / CANALES.length)), CANALES[clave % CANALES.length], Math.round(d.venta), Math.round(d.margen),
      d.tickets,
    ])
    dias.sort((x, y) => (x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : 0))
    diasCategoria.sort((x, y) => (x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : 0))
    diasCanal.sort((x, y) => (x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : x[1] < y[1] ? -1 : x[1] > y[1] ? 1 : 0))
    return { dias, diasCategoria, diasCanal }
  }
}
