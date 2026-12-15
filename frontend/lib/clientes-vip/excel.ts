// ---------------------------------------------------------------------------
// «Descargar Excel» de Clientes VIP (09/12/2026).
//
// Ivan: «Bajame la lista de clientes VIP, toda la base de datos, en un Excel
// que tenga la data desde el inicio hasta el primero de enero de 2026».
//
// El Excel se arma acá, en el navegador, como «Descargar todo» de precios
// (lib/precios/unir.ts, de donde sale el ZIP): las tres tablas llegan de
// /clientes-vip/datos en CSV y de a pedazos, cada pedazo se vuelve filas de la
// hoja y la hoja se comprime mientras llega (CompressionStream). Nunca están
// enteros en memoria ni el CSV ni la hoja sin comprimir: con 1,5 millones de
// filas son ~200 MB de CSV y ~600 MB de hoja, que comprimida queda en ~27 MB
// (medido el 09/12/2026 con datos inventados: ~22 s en Edge). No pasa por
// otro servidor ni se guarda en ningún lado: al recargar, no queda nada.
//
// Excel no admite más de 1.048.576 filas por hoja, con el encabezado: si una
// tabla pasa de 1.048.575 filas, sigue en otra hoja («Clientes mes a mes 2»,
// «… 3»). «Léeme» dice qué es cada hoja, el filtro y cuándo se bajó.
//
// Sin React, para probarlo con tsc + node (excel.test.ts); la pantalla
// (components/clientes-vip/DescargarExcel.tsx) solo lo muestra.
// ---------------------------------------------------------------------------
import { FILAS_POR_HOJA, TIPO_XLSX, crc32, escribirZip, guardado, respirar, type EntradaNueva } from '../precios/unir'
import { QUE_ES, SEGMENTOS, mesLargo } from './tipos'

/** Las filas de datos que entran en una hoja: las de Excel menos el encabezado. */
export const MAX_FILAS_POR_HOJA = FILAS_POR_HOJA - 1

export type Tabla = 'clientes_mes' | 'dimensiones' | 'clientes'
const TABLAS: Tabla[] = ['clientes_mes', 'dimensiones', 'clientes']
/** Las que tienen mes: el filtro va solo a estas. La foto de cada cliente va entera. */
const CON_MES: Tabla[] = ['clientes_mes', 'dimensiones']

// ---------------------------------------------------------------------------
// Qué sale mal, para que la pantalla lo diga con sus palabras (lib/locales)
// ---------------------------------------------------------------------------

export type Problema = 'sinConexion' | 'sesion' | 'sinPermiso' | 'servidor' | 'formato' | 'memoria' | 'navegador' | 'otro'

export class ErrorDeExcel extends Error {
  constructor(readonly problema: Problema, readonly detalle = '') {
    super(detalle || problema)
  }
}

/** Cualquier error, como un ErrorDeExcel. Lo que no se esperaba, con su mensaje en el detalle. */
export function comoErrorDeExcel(e: unknown): ErrorDeExcel {
  if (e instanceof ErrorDeExcel) return e
  const mensaje = e instanceof Error ? e.message : String(e)
  if (e instanceof RangeError || /memory|allocation|quota/i.test(mensaje)) return new ErrorDeExcel('memoria', mensaje)
  return new ErrorDeExcel('otro', mensaje)
}

// ---------------------------------------------------------------------------
// Meses y nombres
// ---------------------------------------------------------------------------

const MES = /^\d{4}-(0[1-9]|1[0-2])$/

/** «2026-01» → «2025-12». */
export function mesAnterior(mes: string): string {
  const a = Number(mes.slice(0, 4))
  const m = Number(mes.slice(5, 7))
  return m === 1 ? `${a - 1}-12` : `${a}-${String(m - 1).padStart(2, '0')}`
}

/** Qué tiene de malo el pedido, o null si sirve: lo mismo que controla el servidor (filtro_de_meses). */
export function problemaDelPedido(desde: string | null, hasta: string | null): 'formato' | 'alReves' | null {
  if ((desde && !MES.test(desde)) || (hasta && !MES.test(hasta))) return 'formato'
  if (desde && hasta && desde >= hasta) return 'alReves'
  return null
}

/** El primer y el último mes que trae el pedido, con los meses cargados (ordenados). Null si no trae ninguno. */
export function mesesDelPedido(desde: string | null, hasta: string | null, cargados: string[]): [string, string] | null {
  const dentro = cargados.filter(m => (!desde || m >= desde) && (!hasta || m < hasta))
  return dentro.length ? [dentro[0], dentro[dentro.length - 1]] : null
}

/** «Clientes VIP hasta 2025-12.xlsx» (con hasta=2026-01, que no entra), o «Clientes VIP (todo).xlsx». */
export function nombreDelArchivo(desde: string | null, hasta: string | null): string {
  const ultimo = hasta ? mesAnterior(hasta) : null
  if (desde && ultimo) return `Clientes VIP desde ${desde} hasta ${ultimo}.xlsx`
  if (ultimo) return `Clientes VIP hasta ${ultimo}.xlsx`
  if (desde) return `Clientes VIP desde ${desde}.xlsx`
  return 'Clientes VIP (todo).xlsx'
}

/** El filtro, en palabras, para «Léeme». */
export function filtroEnPalabras(desde: string | null, hasta: string | null): string {
  const ultimo = hasta ? mesAnterior(hasta) : null
  const noEntra = hasta ? ` (${mesLargo(hasta)} no entra)` : ''
  if (desde && ultimo) {
    return desde === ultimo ? `Solo ${mesLargo(desde)}${noEntra}.` : `De ${mesLargo(desde)} a ${mesLargo(ultimo)}${noEntra}.`
  }
  if (ultimo) return `Hasta ${mesLargo(ultimo)}, desde lo primero que hay cargado${noEntra}.`
  if (desde) return `Desde ${mesLargo(desde)} hasta el último mes cargado.`
  return 'Sin filtro: todos los meses cargados.'
}

/** Un momento en hora de Uruguay: «9 de diciembre de 2026, 10:41». */
export function momentoEnUruguay(d: Date): string {
  const partes = new Intl.DateTimeFormat('es-UY', {
    timeZone: 'America/Montevideo', day: 'numeric', month: 'long', year: 'numeric',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(d)
  const p = (tipo: string) => partes.find(x => x.type === tipo)?.value ?? ''
  return `${p('day')} de ${p('month')} de ${p('year')}, ${p('hour')}:${p('minute')}`
}

// ---------------------------------------------------------------------------
// Leer el CSV de /clientes-vip/datos de a pedazos (separado por «;», con
// comillas cuando un texto trae «;», comillas o un salto de línea:
// _celda en backend/app/services/clientes_vip.py)
// ---------------------------------------------------------------------------

/** Una línea con comillas, en campos. */
function partirConComillas(linea: string): string[] {
  const campos: string[] = []
  const n = linea.length
  let i = 0
  for (;;) {
    if (linea.charCodeAt(i) === 34) {
      let valor = ''
      let j = i + 1
      for (;;) {
        const k = linea.indexOf('"', j)
        if (k < 0) throw new ErrorDeExcel('formato', 'unas comillas sin cerrar')
        valor += linea.slice(j, k)
        if (linea.charCodeAt(k + 1) === 34) {
          valor += '"'
          j = k + 2
          continue
        }
        i = k + 1
        break
      }
      campos.push(valor)
      if (i >= n) break
      if (linea.charCodeAt(i) !== 59) throw new ErrorDeExcel('formato', 'algo después de unas comillas')
      i++
    } else {
      const k = linea.indexOf(';', i)
      if (k < 0) {
        campos.push(linea.slice(i))
        break
      }
      campos.push(linea.slice(i, k))
      i = k + 1
    }
  }
  return campos
}

/** La línea de `inicio` a `fin` (sin el salto), sin el retorno del final si viene con \r\n. */
function lineaEntre(datos: string, inicio: number, fin: number): string {
  return fin > inicio && datos.charCodeAt(fin - 1) === 13 ? datos.slice(inicio, fin - 1) : datos.slice(inicio, fin)
}

/**
 * El CSV, de a pedazos de texto. Una fila puede quedar partida entre dos
 * pedazos, y un texto entre comillas puede traer un salto de línea: lo que
 * no terminó queda para el próximo pedazo.
 */
export class LectorCsv {
  private resto = ''

  /** Las filas completas con este pedazo. Con `ultimo`, también la que no terminó en salto de línea. */
  filas(texto: string, ultimo = false): string[][] {
    const datos = this.resto + texto
    const salida: string[][] = []
    let inicio = 0
    // La próxima comilla: cada una se mira una sola vez (las filas de clientes_mes traen
    // las categorías entre comillas, porque llevan «;»).
    let comilla = datos.indexOf('"')
    for (;;) {
      let fin = datos.indexOf('\n', inicio)
      if (fin < 0) break
      if (comilla < 0 || comilla > fin) {
        const linea = lineaEntre(datos, inicio, fin)
        if (linea) salida.push(linea.split(';'))
        inicio = fin + 1
        continue
      }
      let comillas = 0
      for (; comilla >= 0 && comilla < fin; comilla = datos.indexOf('"', comilla + 1)) comillas++
      // Comillas sin cerrar: el salto de línea es parte de un texto.
      while (comillas % 2 === 1) {
        const otro = datos.indexOf('\n', fin + 1)
        if (otro < 0) break
        for (; comilla >= 0 && comilla < otro; comilla = datos.indexOf('"', comilla + 1)) comillas++
        fin = otro
      }
      if (comillas % 2 === 1) break
      salida.push(partirConComillas(lineaEntre(datos, inicio, fin)))
      inicio = fin + 1
    }
    this.resto = datos.slice(inicio)
    if (ultimo) {
      const linea = this.resto.endsWith('\r') ? this.resto.slice(0, -1) : this.resto
      this.resto = ''
      if (linea) salida.push(linea.includes('"') ? partirConComillas(linea) : linea.split(';'))
    }
    return salida
  }
}

// ---------------------------------------------------------------------------
// Las celdas
// ---------------------------------------------------------------------------

const XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
const NS_HOJA = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
const NS_REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
const NS_PAQUETE = 'http://schemas.openxmlformats.org/package/2006/relationships'
const TIPO = 'application/vnd.openxmlformats-officedocument'

// Los estilos de xl/styles.xml (ESTILOS, abajo), por número.
const ENCABEZADO = 1 // blanco y negrita sobre el azul de la margarita
const ES_MES = 2 // 2025-12
const MILES = 3 // 1.234.567
const NEGRITA = 4
const AJUSTADO = 5 // texto largo, en varias líneas

const ESTILOS = XML + `<styleSheet xmlns="${NS_HOJA}">`
  + '<numFmts count="1"><numFmt numFmtId="164" formatCode="yyyy-mm"/></numFmts>'
  + '<fonts count="3"><font><sz val="11"/><name val="Calibri"/><family val="2"/></font>'
  + '<font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/><family val="2"/></font>'
  + '<font><b/><sz val="11"/><name val="Calibri"/><family val="2"/></font></fonts>'
  + '<fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'
  + '<fill><patternFill patternType="solid"><fgColor rgb="FF0047BA"/><bgColor indexed="64"/></patternFill></fill></fills>'
  + '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
  + '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
  + '<cellXfs count="6"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
  + '<xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/>'
  + '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
  + '<xf numFmtId="3" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/>'
  + '<xf numFmtId="0" fontId="2" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
  + '<xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="top" wrapText="1"/></xf>'
  + '</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>'

/** El texto listo para un XML: escapado y sin los caracteres que XML no admite. */
function xml(texto: string): string {
  return texto.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/g, '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
    // Un retorno suelto lo cambiaría por un salto de línea quien lea el XML: va escrito.
    .replace(/\r/g, '&#13;')
}

const RARO = /[&<>"\r\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/
const ESPACIO_EN_LA_PUNTA = /^\s|\s$/

/** El `<t>` de un texto, cuidando los espacios de las puntas (que Excel, si no, se come). */
function etiquetaT(texto: string): string {
  const t = RARO.test(texto) ? xml(texto) : texto
  return `<t${ESPACIO_EN_LA_PUNTA.test(texto) ? ' xml:space="preserve"' : ''}>${t}</t>`
}

/** Una celda de texto con el texto adentro, para «Léeme» (que es chica). */
function celdaTexto(ref: string, texto: string, estilo = 0): string {
  return texto === '' ? '' : `<c r="${ref}"${estilo ? ` s="${estilo}"` : ''} t="inlineStr"><is>${etiquetaT(texto)}</is></c>`
}

/** Una celda de número, para «Léeme». */
function celdaNumero(ref: string, valor: number, estilo = 0): string {
  return `<c r="${ref}"${estilo ? ` s="${estilo}"` : ''}><v>${valor}</v></c>`
}

// En las hojas de datos, cada celda es «<c» (o «<c r="K5"») más su cuerpo: lo
// que sigue, ya armado.

/** Hasta cuántos textos distintos van una sola vez para todo el libro. */
const MAX_TEXTOS = 100_000

/**
 * Los textos de las hojas (sucursales, categorías, segmentos), una sola vez
 * para todo el libro, en xl/sharedStrings.xml, como los guarda Excel: cada
 * celda lleva solo su número. Se repiten en cada fila y así la hoja pesa
 * mucho menos. Con tope: pasado, cada texto nuevo va adentro de su celda.
 */
class Textos {
  private readonly cuerpos = new Map<string, string>()
  private readonly lista: string[] = []

  cuerpo(texto: string): string {
    let c = this.cuerpos.get(texto)
    if (c === undefined) {
      if (this.lista.length >= MAX_TEXTOS) return ` t="inlineStr"><is>${etiquetaT(texto)}</is></c>`
      c = ` t="s"><v>${this.lista.length}</v></c>`
      this.lista.push(texto)
      this.cuerpos.set(texto, c)
    }
    return c
  }

  xml(): string {
    return XML + `<sst xmlns="${NS_HOJA}" uniqueCount="${this.lista.length}">`
      + this.lista.map(t => `<si>${etiquetaT(t)}</si>`).join('') + '</sst>'
  }
}

const NUMERO = /^-?\d{1,15}(\.\d+)?$/
const CON_MILES = ` s="${MILES}"><v>`

/** Un número como número (no como texto). Si no lo es, va como texto: no se pierde. '' si está vacía. */
function cuerpoNumero(valor: string, miles: boolean, textos: Textos): string {
  if (valor === '') return ''
  if (!NUMERO.test(valor)) return textos.cuerpo(valor)
  return (miles ? CON_MILES : '><v>') + valor + '</v></c>'
}

const seriales = new Map<string, number>()

/** «2025-12» → el número con que Excel guarda el 1/12/2025 (días desde el 30/12/1899). */
export function serialDelMes(mes: string): number | null {
  let s = seriales.get(mes)
  if (s === undefined) {
    if (!MES.test(mes)) return null
    s = Date.UTC(Number(mes.slice(0, 4)), Number(mes.slice(5, 7)) - 1, 1) / 86_400_000 + 25_569
    seriales.set(mes, s)
  }
  return s
}

/** Un mes como fecha de Excel, que se ve «2025-12» y se puede filtrar por año. */
function cuerpoMes(mes: string, textos: Textos): string {
  if (mes === '') return ''
  const s = serialDelMes(mes)
  return s === null ? textos.cuerpo(mes) : ` s="${ES_MES}"><v>${s}</v></c>`
}

/** «0» → A, «25» → Z, «26» → AA. */
export function letraDeColumna(k: number): string {
  let s = ''
  for (let n = k + 1; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + ((n - 1) % 26)) + s
  return s
}

/**
 * El servidor le pone un apóstrofo adelante a un texto que empieza con
 * = + - @ (o tabulación o retorno), para que Excel no lo tome como fórmula al
 * abrir el CSV. En el .xlsx cada texto va como texto: el apóstrofo se saca.
 */
function sinApostrofo(texto: string): string {
  if (texto.charCodeAt(0) !== 39) return texto
  const c = texto.charAt(1)
  return c === '=' || c === '+' || c === '-' || c === '@' || c === '\t' || c === '\r' ? texto.slice(1) : texto
}

// ---------------------------------------------------------------------------
// Las hojas: qué columna del CSV va en cuál, con qué nombre y formato
// ---------------------------------------------------------------------------

type Tipo = 'entero' | 'miles' | 'mes' | 'texto' | 'dimension' | 'categorias'
type Columna = { csv: string; tipo: Tipo; titulo: string; ancho: number }
type Hoja = { nombre: string; columnas: Columna[] }

const DIMENSIONES: Record<string, string> = {
  categoria: 'Categoría', sucursal: 'Sucursal', canal: 'Canal', marca_propia: 'Marca propia',
}
const CATEGORIAS = 3

export const HOJAS: Record<Tabla, Hoja> = {
  clientes_mes: {
    nombre: 'Clientes mes a mes',
    columnas: [
      { csv: 'id_cliente', tipo: 'entero', titulo: 'N° de cliente (id_cliente)', ancho: 22 },
      { csv: 'mes', tipo: 'mes', titulo: 'Mes', ancho: 10 },
      { csv: 'venta', tipo: 'miles', titulo: 'Venta ($)', ancho: 13 },
      { csv: 'margen', tipo: 'miles', titulo: 'Margen ($)', ancho: 13 },
      { csv: 'unidades', tipo: 'miles', titulo: 'Unidades', ancho: 11 },
      { csv: 'tickets', tipo: 'miles', titulo: 'Compras (tickets)', ancho: 18 },
      { csv: 'dias', tipo: 'entero', titulo: 'Días con compra', ancho: 16 },
      { csv: 'venta_ecommerce', tipo: 'miles', titulo: 'Venta e-commerce ($)', ancho: 21 },
      { csv: 'venta_smart', tipo: 'miles', titulo: 'Venta Smart ($)', ancho: 16 },
      { csv: 'venta_marca_propia', tipo: 'miles', titulo: 'Venta marca propia ($)', ancho: 23 },
      { csv: 'sucursal', tipo: 'texto', titulo: 'Sucursal donde más compró', ancho: 28 },
      // «Almacén=4523;Bebidas=1200;Lácteos=800» → tres pares de columnas, nombre y venta (un número).
      { csv: 'categorias', tipo: 'categorias', titulo: 'categoría', ancho: 26 },
    ],
  },
  dimensiones: {
    nombre: 'Totales por mes',
    columnas: [
      { csv: 'mes', tipo: 'mes', titulo: 'Mes', ancho: 10 },
      { csv: 'dimension', tipo: 'dimension', titulo: 'Total por', ancho: 14 },
      { csv: 'valor', tipo: 'texto', titulo: 'Nombre', ancho: 32 },
      { csv: 'venta', tipo: 'miles', titulo: 'Venta ($)', ancho: 16 },
      { csv: 'margen', tipo: 'miles', titulo: 'Margen ($)', ancho: 16 },
      { csv: 'unidades', tipo: 'miles', titulo: 'Unidades', ancho: 13 },
      { csv: 'tickets', tipo: 'miles', titulo: 'Compras (tickets)', ancho: 18 },
      { csv: 'clientes', tipo: 'miles', titulo: 'Clientes que compraron', ancho: 23 },
    ],
  },
  clientes: {
    nombre: 'Clientes (foto actual)',
    columnas: [
      { csv: 'id_cliente', tipo: 'entero', titulo: 'N° de cliente (id_cliente)', ancho: 22 },
      { csv: 'segmento', tipo: 'texto', titulo: 'Segmento', ancho: 12 },
      { csv: 'riesgo', tipo: 'entero', titulo: 'Riesgo de dejar de comprar (0 a 100)', ancho: 36 },
      { csv: 'venta_esperada', tipo: 'miles', titulo: 'Venta esperada el mes que viene ($)', ancho: 35 },
      { csv: 'venta_12m', tipo: 'miles', titulo: 'Venta últimos 12 meses ($)', ancho: 27 },
      { csv: 'venta_3m', tipo: 'miles', titulo: 'Venta últimos 3 meses ($)', ancho: 26 },
      { csv: 'venta_3m_antes', tipo: 'miles', titulo: 'Venta de los 3 meses anteriores ($)', ancho: 35 },
      { csv: 'margen_12m', tipo: 'miles', titulo: 'Margen últimos 12 meses ($)', ancho: 28 },
      { csv: 'tickets_12m', tipo: 'miles', titulo: 'Compras últimos 12 meses (tickets)', ancho: 34 },
      { csv: 'meses_con_compra', tipo: 'entero', titulo: 'Meses con compra (de los últimos 12)', ancho: 36 },
      { csv: 'ultimo_mes', tipo: 'mes', titulo: 'Último mes con compra', ancho: 22 },
      { csv: 'sucursal', tipo: 'texto', titulo: 'Sucursal donde más compra', ancho: 28 },
      { csv: 'categoria', tipo: 'texto', titulo: 'Categoría donde más compra', ancho: 28 },
      { csv: 'parte_ecommerce', tipo: 'entero', titulo: 'Parte e-commerce (%)', ancho: 20 },
    ],
  },
}

type ColumnaDeExcel = { titulo: string; ancho: number }

/** Las columnas como quedan en Excel: «categorias» se abre en tres pares (nombre y venta). */
export function columnasDeExcel(hoja: Hoja): ColumnaDeExcel[] {
  return hoja.columnas.flatMap(c => c.tipo !== 'categorias' ? [{ titulo: c.titulo, ancho: c.ancho }]
    : Array.from({ length: CATEGORIAS }, (_, k) => [
      { titulo: `${k + 1}ª ${c.titulo}`, ancho: c.ancho },
      { titulo: `Venta ${k + 1}ª ${c.titulo} ($)`, ancho: 22 },
    ]).flat())
}

type Conversor = (campos: string[], fila: string) => string

/** Lo que convierte una fila del CSV en una fila de la hoja, según el encabezado que mandó el servidor. */
function conversor(hoja: Hoja, encabezado: string[], textos: Textos): { convertir: Conversor; columnaMes: number } {
  const indices = hoja.columnas.map(c => {
    const i = encabezado.indexOf(c.csv)
    if (i < 0) throw new ErrorDeExcel('formato', `falta la columna «${c.csv}»`)
    return i
  })
  const tipos = hoja.columnas.map(c => c.tipo)
  const letras = columnasDeExcel(hoja).map((_, k) => letraDeColumna(k))
  const largo = encabezado.length
  // La referencia de una celda («K5») va solo si no es la de al lado de la
  // anterior (porque la del medio está vacía): sin ella, Excel la pone en la
  // que sigue. Con los textos una sola vez, la hoja pesa la mitad.
  let x = ''
  let fila = ''
  let siguiente = 0
  const poner = (k: number, cuerpo: string) => {
    if (!cuerpo) return
    x += (k === siguiente ? '<c' : '<c r="' + letras[k] + fila + '"') + cuerpo
    siguiente = k + 1
  }
  const texto = (valor: string) => (valor === '' ? '' : textos.cuerpo(valor))
  const convertir: Conversor = (campos, numero) => {
    if (campos.length < largo) throw new ErrorDeExcel('formato', 'una fila llegó incompleta')
    x = '<row r="' + numero + '">'
    fila = numero
    siguiente = 0
    let k = 0
    for (let j = 0; j < tipos.length; j++) {
      const valor = campos[indices[j]]
      switch (tipos[j]) {
        case 'entero': poner(k++, cuerpoNumero(valor, false, textos)); break
        case 'miles': poner(k++, cuerpoNumero(valor, true, textos)); break
        case 'mes': poner(k++, cuerpoMes(valor, textos)); break
        case 'texto': poner(k++, texto(sinApostrofo(valor))); break
        case 'dimension': poner(k++, texto(DIMENSIONES[valor] ?? valor)); break
        case 'categorias': {
          const partes = valor === '' ? [] : sinApostrofo(valor).split(';')
          for (let p = 0; p < CATEGORIAS; p++, k += 2) {
            const parte = partes[p]
            if (!parte) continue
            const igual = parte.lastIndexOf('=')
            poner(k, texto(igual >= 0 ? parte.slice(0, igual) : parte))
            if (igual >= 0) poner(k + 1, cuerpoNumero(parte.slice(igual + 1), true, textos))
          }
          break
        }
      }
    }
    return x + '</row>'
  }
  return { convertir, columnaMes: encabezado.indexOf('mes') }
}

// ---------------------------------------------------------------------------
// Una hoja que se comprime mientras se escribe
// ---------------------------------------------------------------------------

/** Lo que se junta antes de pasarlo a bytes, sacarle el CRC y comprimirlo. */
const PEDAZO = 1 << 20

/** Una hoja terminada: comprimida, con lo que el ZIP necesita saber. */
type HojaLista = EntradaNueva<Blob> & { hoja: string; filas: number; ultimaColumna: string }

function inicioDeHoja(columnas: ColumnaDeExcel[], textos: Textos): string {
  return XML + `<worksheet xmlns="${NS_HOJA}" xmlns:r="${NS_REL}">`
    // El encabezado queda fijo al bajar.
    + '<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/>'
    + '<selection pane="bottomLeft" activeCell="A2" sqref="A2"/></sheetView></sheetViews>'
    + '<sheetFormatPr defaultRowHeight="15"/><cols>'
    + columnas.map((c, k) => `<col min="${k + 1}" max="${k + 1}" width="${c.ancho}" customWidth="1"/>`).join('')
    + '</cols><sheetData><row r="1">'
    + columnas.map((c, k) => `<c r="${letraDeColumna(k)}1" s="${ENCABEZADO}"${textos.cuerpo(c.titulo)}`).join('')
    + '</row>'
}

const codificar = new TextEncoder()

class HojaEnArmado {
  filas = 0
  private crc = 0
  private tamano = 0
  private partes: string[] = []
  private largo = 0
  private readonly escritor: WritableStreamDefaultWriter<BufferSource>
  private readonly comprimido: Promise<Blob>

  constructor(readonly nombre: string, private readonly columnas: ColumnaDeExcel[], textos: Textos) {
    let compresor: CompressionStream
    try {
      compresor = new CompressionStream('deflate-raw')
    } catch {
      throw new ErrorDeExcel('navegador')
    }
    this.escritor = compresor.writable.getWriter()
    // Lo comprimido se va juntando en un Blob, que el navegador guarda fuera de la memoria de la página.
    this.comprimido = new Response(compresor.readable).blob()
    this.comprimido.catch(() => {}) // si se corta, el error lo da quien escribe
    this.agregar(inicioDeHoja(columnas, textos))
  }

  agregar(x: string): void {
    this.partes.push(x)
    this.largo += x.length
  }

  async vaciarSiHaceFalta(): Promise<void> {
    if (this.largo >= PEDAZO) await this.vaciar()
  }

  private async vaciar(): Promise<void> {
    if (!this.partes.length) return
    const bytes = codificar.encode(this.partes.join(''))
    this.partes = []
    this.largo = 0
    this.crc = crc32(bytes, this.crc)
    this.tamano += bytes.byteLength
    if (this.tamano > 0xffffffff) throw new ErrorDeExcel('otro', 'una hoja pasa de 4 GB')
    await this.escritor.write(bytes)
  }

  async cerrar(): Promise<HojaLista> {
    const ultimaColumna = letraDeColumna(this.columnas.length - 1)
    this.agregar(`</sheetData><autoFilter ref="A1:${ultimaColumna}${this.filas + 1}"/>`
      + '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/></worksheet>')
    await this.vaciar()
    await this.escritor.close()
    const datos = await this.comprimido
    return {
      nombre: '', hoja: this.nombre, filas: this.filas, ultimaColumna,
      metodo: 8, crc: this.crc, comprimido: datos.size, tamano: this.tamano, datos,
    }
  }

  abortar(): void {
    this.escritor.abort().catch(() => {})
  }
}

/** Una tabla, en una hoja o en varias si pasa del tope de Excel. */
class TablaEnArmado {
  filas = 0
  primerMes: string | null = null
  ultimoMes: string | null = null
  private readonly hojas: HojaEnArmado[] = []
  private readonly cierres: Promise<HojaLista>[] = []
  private convertir: Conversor | null = null
  private columnaMes = -1
  private readonly columnas: ColumnaDeExcel[]

  constructor(private readonly hoja: Hoja, private readonly tope: number, private readonly textos: Textos) {
    this.columnas = columnasDeExcel(hoja)
  }

  encabezado(campos: string[]): void {
    const c = conversor(this.hoja, campos, this.textos)
    this.convertir = c.convertir
    this.columnaMes = c.columnaMes
  }

  fila(campos: string[]): void {
    if (!this.convertir) throw new ErrorDeExcel('formato', 'llegó sin encabezado')
    let hoja = this.hojas[this.hojas.length - 1]
    if (!hoja || hoja.filas >= this.tope) hoja = this.otraHoja()
    hoja.filas++
    hoja.agregar(this.convertir(campos, String(hoja.filas + 1)))
    this.filas++
    if (this.columnaMes >= 0) {
      const mes = campos[this.columnaMes]
      if (mes && (this.primerMes === null || mes < this.primerMes)) this.primerMes = mes
      if (mes && (this.ultimoMes === null || mes > this.ultimoMes)) this.ultimoMes = mes
    }
  }

  private otraHoja(): HojaEnArmado {
    const anterior = this.hojas[this.hojas.length - 1]
    if (anterior) this.cerrarLa(anterior)
    const k = this.hojas.length + 1
    const hoja = new HojaEnArmado(k === 1 ? this.hoja.nombre : `${this.hoja.nombre} ${k}`, this.columnas, this.textos)
    this.hojas.push(hoja)
    return hoja
  }

  private cerrarLa(hoja: HojaEnArmado): void {
    const cierre = hoja.cerrar()
    cierre.catch(() => {}) // se espera en terminar(); acá solo que no quede como rechazo sin atender
    this.cierres.push(cierre)
  }

  async vaciar(): Promise<void> {
    await this.hojas[this.hojas.length - 1]?.vaciarSiHaceFalta()
  }

  /** Las hojas terminadas, en orden. Sin filas, una hoja con el encabezado solo. */
  async terminar(): Promise<HojaLista[]> {
    const ultima = this.hojas[this.hojas.length - 1] ?? this.otraHoja()
    this.cerrarLa(ultima)
    return Promise.all(this.cierres)
  }

  abortar(): void {
    for (const h of this.hojas) h.abortar()
  }
}

// ---------------------------------------------------------------------------
// «Léeme» y el libro
// ---------------------------------------------------------------------------

type DatosDelLeeme = {
  desde: string | null
  hasta: string | null
  ahora: Date
  hojas: { hoja: string; filas: number }[]
  /** El primer y el último mes de «Clientes mes a mes». */
  meses: [string, string] | null
  ultimoMesCargado: string | null
}

const QUE_ES_CADA_HOJA: Record<Tabla, (d: DatosDelLeeme) => string> = {
  clientes_mes: () => 'Una fila por cliente y por mes: lo que compró ese mes (venta, margen, unidades, compras, días con compra, '
    + 'e-commerce, Smart y marca propia), la sucursal donde más compró y sus 3 categorías principales, con lo que compró en cada una.',
  dimensiones: () => 'Los totales de cada mes de todos los clientes VIP juntos, por categoría, sucursal, canal y marca propia.',
  clientes: d => 'Una fila por cliente: su segmento, el riesgo de que deje de comprar, lo que se espera que compre el mes que viene '
    + 'y lo que compró en los últimos 12 meses. No sigue el filtro: está calculada con todos los meses cargados'
    + `${d.ultimoMesCargado ? `, hasta ${mesLargo(d.ultimoMesCargado)}` : ''}.`,
}

/** La hoja «Léeme»: qué es cada hoja, el filtro, cuándo se bajó y que la foto no sigue el filtro. */
export function hojaLeeme(d: DatosDelLeeme): string {
  const filas: string[] = []
  /** Una fila: hasta tres celdas (A, B, C), cada una [texto o número, estilo]. */
  const fila = (celdas: ([string, number] | [number, number] | null)[], alto = 0) => {
    const r = filas.length + 1
    const xmlDe = celdas.map((c, k) => {
      if (!c) return ''
      const ref = `${letraDeColumna(k)}${r}`
      return typeof c[0] === 'number' ? celdaNumero(ref, c[0], c[1]) : celdaTexto(ref, c[0], c[1])
    })
    filas.push(`<row r="${r}"${alto ? ` ht="${alto}" customHeight="1"` : ''}>${xmlDe.join('')}</row>`)
  }
  // Excel no agranda solo una fila con el texto en varias líneas: se le da el alto (~100 letras por línea).
  const alto = (texto: string) => (texto.length > 100 ? 15 * Math.ceil(texto.length / 100) : 0)
  const dato = (titulo: string, texto: string) => fila([[titulo, NEGRITA], [texto, AJUSTADO]], alto(texto))

  fila([['Clientes VIP · Core Tienda', NEGRITA]])
  fila([['Confidencial: son datos de clientes. No lo reenvíes ni lo subas a otro lado.', 0]])
  fila([])
  dato('Descargado', `${momentoEnUruguay(d.ahora)} (hora de Uruguay)`)
  dato('Filtro', filtroEnPalabras(d.desde, d.hasta))
  dato('Meses que trae', d.meses
    ? (d.meses[0] === d.meses[1] ? `${mesLargo(d.meses[0])}.` : `De ${mesLargo(d.meses[0])} a ${mesLargo(d.meses[1])}.`)
    : 'Ninguno: no hay compras cargadas en esos meses.')
  dato('Montos', 'En pesos, sin IVA, redondeados al peso.')
  fila([])
  fila([['Hoja', ENCABEZADO], ['Qué tiene', ENCABEZADO], ['Filas', ENCABEZADO]])
  for (const h of d.hojas) {
    const tabla = TABLAS.find(t => HOJAS[t].nombre === h.hoja)
    const base = TABLAS.find(t => h.hoja.startsWith(`${HOJAS[t].nombre} `))
    const texto = tabla ? QUE_ES_CADA_HOJA[tabla](d)
      : `Sigue «${base ? HOJAS[base].nombre : h.hoja}»: Excel no admite más de ${FILAS_POR_HOJA.toLocaleString('es-UY')} filas por hoja.`
    fila([[h.hoja, 0], [texto, AJUSTADO], [h.filas, MILES]], alto(texto))
  }
  fila([])
  fila([['Segmentos', NEGRITA]])
  for (const s of SEGMENTOS) fila([[s, 0], [`${QUE_ES[s]}.`, AJUSTADO]])

  return XML + `<worksheet xmlns="${NS_HOJA}" xmlns:r="${NS_REL}">`
    // Es la hoja que abre Excel: la única seleccionada (si hubiera varias, las abriría agrupadas).
    + '<sheetViews><sheetView tabSelected="1" workbookViewId="0"/></sheetViews><sheetFormatPr defaultRowHeight="15"/>'
    + '<cols><col min="1" max="1" width="24" customWidth="1"/><col min="2" max="2" width="100" customWidth="1"/>'
    + '<col min="3" max="3" width="12" customWidth="1"/></cols>'
    + `<sheetData>${filas.join('')}</sheetData>`
    + '<pageMargins left="0.7" right="0.7" top="0.75" bottom="0.75" header="0.3" footer="0.3"/></worksheet>'
}

const bytes = (t: string) => codificar.encode(t) as Uint8Array<ArrayBuffer>

/** El .xlsx: las hojas (ya comprimidas, en orden), «Léeme» al final (es la que abre Excel) y los textos. */
function armarLibro(hojas: HojaLista[], leeme: string, textos: Textos, ahora: Date): Blob {
  const nombres = [...hojas.map(h => h.hoja), 'Léeme']
  const n = nombres.length
  const filtros = hojas.map((h, k) => `<definedName name="_xlnm._FilterDatabase" localSheetId="${k}" hidden="1">`
    + `${xml(`'${h.hoja.replace(/'/g, "''")}'!$A$1:$${h.ultimaColumna}$${h.filas + 1}`)}</definedName>`)
  const libro = XML + `<workbook xmlns="${NS_HOJA}" xmlns:r="${NS_REL}">`
    + `<bookViews><workbookView activeTab="${n - 1}"/></bookViews><sheets>`
    + nombres.map((h, k) => `<sheet name="${xml(h)}" sheetId="${k + 1}" r:id="rId${k + 1}"/>`).join('')
    + `</sheets><definedNames>${filtros.join('')}</definedNames></workbook>`
  const vinculos = XML + `<Relationships xmlns="${NS_PAQUETE}">`
    + nombres.map((_, k) => `<Relationship Id="rId${k + 1}" Type="${NS_REL}/worksheet" Target="worksheets/sheet${k + 1}.xml"/>`).join('')
    + `<Relationship Id="rId${n + 1}" Type="${NS_REL}/styles" Target="styles.xml"/>`
    + `<Relationship Id="rId${n + 2}" Type="${NS_REL}/sharedStrings" Target="sharedStrings.xml"/></Relationships>`
  const raiz = XML + `<Relationships xmlns="${NS_PAQUETE}">`
    + `<Relationship Id="rId1" Type="${NS_REL}/officeDocument" Target="xl/workbook.xml"/></Relationships>`
  const tipos = XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    + '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    + '<Default Extension="xml" ContentType="application/xml"/>'
    + `<Override PartName="/xl/workbook.xml" ContentType="${TIPO}.spreadsheetml.sheet.main+xml"/>`
    + `<Override PartName="/xl/styles.xml" ContentType="${TIPO}.spreadsheetml.styles+xml"/>`
    + `<Override PartName="/xl/sharedStrings.xml" ContentType="${TIPO}.spreadsheetml.sharedStrings+xml"/>`
    + nombres.map((_, k) => `<Override PartName="/xl/worksheets/sheet${k + 1}.xml" ContentType="${TIPO}.spreadsheetml.worksheet+xml"/>`).join('')
    + '</Types>'
  const entradas: EntradaNueva<Uint8Array<ArrayBuffer> | Blob>[] = [
    guardado('[Content_Types].xml', bytes(tipos)),
    guardado('_rels/.rels', bytes(raiz)),
    guardado('xl/workbook.xml', bytes(libro)),
    guardado('xl/_rels/workbook.xml.rels', bytes(vinculos)),
    guardado('xl/styles.xml', bytes(ESTILOS)),
    guardado('xl/sharedStrings.xml', bytes(textos.xml())),
    ...hojas.map((h, k) => ({ ...h, nombre: `xl/worksheets/sheet${k + 1}.xml` })),
    guardado(`xl/worksheets/sheet${n}.xml`, bytes(leeme)),
  ]
  return new Blob(escribirZip(entradas, ahora), { type: TIPO_XLSX })
}

// ---------------------------------------------------------------------------
// Bajar las tres tablas y armar el Excel
// ---------------------------------------------------------------------------

/** Como fetch, con la sesión: la pantalla pasa fetchConSesion; las pruebas, uno falso. */
export type Traer = (ruta: string, senal: AbortSignal) => Promise<Response>

export type Pedido = {
  /** «AAAA-MM», incluido. */
  desde: string | null
  /** «AAAA-MM», sin incluir: hasta=2026-01 trae hasta diciembre de 2025. */
  hasta: string | null
  /** El último mes cargado (el del tablero), para decir con qué se calculó la foto. */
  ultimoMesCargado: string | null
}

export type Avance = { filas: number; armando: boolean }

export type Opciones = {
  traer: Traer
  senal: AbortSignal
  alAvanzar?: (a: Avance) => void
  /** Las filas por hoja: 1.048.575, lo que admite Excel. Las pruebas lo achican. */
  tope?: number
  /** Deja que el navegador dibuje y atienda clics. */
  pausa?: () => Promise<void>
  ahora?: () => Date
}

export type ExcelVip = { blob: Blob; nombre: string; filas: number; hojas: { hoja: string; filas: number }[] }

/** La ruta de una tabla, con el filtro donde se aplica. */
export function rutaDe(tabla: Tabla, desde: string | null, hasta: string | null): string {
  const q = new URLSearchParams({ tabla })
  if (CON_MES.includes(tabla)) {
    if (desde) q.set('desde', desde)
    if (hasta) q.set('hasta', hasta)
  }
  return `/clientes-vip/datos?${q}`
}

async function errorDeRespuesta(r: Response): Promise<ErrorDeExcel> {
  if (r.status === 401) return new ErrorDeExcel('sesion')
  if (r.status === 403 || r.status === 404) return new ErrorDeExcel('sinPermiso')
  let detalle = ''
  try {
    const cuerpo = await r.json()
    if (typeof cuerpo?.detail === 'string') detalle = cuerpo.detail
  } catch { /* no era JSON */ }
  return new ErrorDeExcel('servidor', detalle || `contestó ${r.status}`)
}

/** Una tabla: la baja de a pedazos y la va pasando a su hoja. */
async function bajarTabla(ruta: string, tabla: TablaEnArmado, o: Opciones, avisar: () => Promise<void>): Promise<void> {
  let r: Response
  try {
    r = await o.traer(ruta, o.senal)
  } catch (e) {
    if (o.senal.aborted) throw e
    throw new ErrorDeExcel('sinConexion')
  }
  if (!r.ok) throw await errorDeRespuesta(r)
  if (!r.body) throw new ErrorDeExcel('sinConexion')
  const lector = r.body.getReader()
  const texto = new TextDecoder('utf-8')
  const csv = new LectorCsv()
  let conEncabezado = false
  try {
    for (;;) {
      let leido: ReadableStreamReadResult<Uint8Array>
      try {
        leido = await lector.read()
      } catch (e) {
        if (o.senal.aborted) throw e
        throw new ErrorDeExcel('sinConexion')
      }
      const pedazo = leido.done ? texto.decode() : texto.decode(leido.value, { stream: true })
      for (const campos of csv.filas(pedazo, leido.done)) {
        if (conEncabezado) tabla.fila(campos)
        else {
          tabla.encabezado(campos)
          conEncabezado = true
        }
      }
      await tabla.vaciar()
      if (leido.done) break
      o.senal.throwIfAborted()
      await avisar()
    }
  } catch (e) {
    lector.cancel().catch(() => {})
    throw e
  }
  if (!conEncabezado) throw new ErrorDeExcel('formato', 'llegó vacía')
}

/**
 * El Excel de Clientes VIP: «Clientes mes a mes» (y «… 2», «… 3» si pasa del
 * tope), «Totales por mes», «Clientes (foto actual)» y «Léeme». Baja las
 * tablas de a una y avisa cuántas filas van. Un error que no es de cancelar
 * sale como ErrorDeExcel, con el problema para la pantalla.
 */
export async function armarExcelVip(pedido: Pedido, o: Opciones): Promise<ExcelVip> {
  if (typeof CompressionStream === 'undefined') throw new ErrorDeExcel('navegador')
  const pausa = o.pausa ?? respirar
  const tope = Math.max(1, Math.min(o.tope ?? MAX_FILAS_POR_HOJA, MAX_FILAS_POR_HOJA))
  const textos = new Textos()
  const tablas = TABLAS.map(t => new TablaEnArmado(HOJAS[t], tope, textos))
  const filas = () => tablas.reduce((n, t) => n + t.filas, 0)
  let ultimoAviso = 0
  let ultimaPausa = performance.now()
  const avisar = async () => {
    const ahora = performance.now()
    // Se avisa cada décima de segundo, no con cada pedacito que llega.
    if (ahora - ultimoAviso >= 100) {
      ultimoAviso = ahora
      o.alAvanzar?.({ filas: filas(), armando: false })
    }
    if (ahora - ultimaPausa >= 50) {
      await pausa()
      ultimaPausa = performance.now()
    }
  }
  try {
    for (const [k, t] of TABLAS.entries()) {
      o.senal.throwIfAborted()
      await bajarTabla(rutaDe(t, pedido.desde, pedido.hasta), tablas[k], o, avisar)
    }
    o.alAvanzar?.({ filas: filas(), armando: true })
    const hojas = (await Promise.all(tablas.map(t => t.terminar()))).flat()
    o.senal.throwIfAborted()
    const ahora = o.ahora?.() ?? new Date()
    const mesAMes = tablas[0]
    const leeme = hojaLeeme({
      desde: pedido.desde, hasta: pedido.hasta, ahora, ultimoMesCargado: pedido.ultimoMesCargado,
      hojas: hojas.map(h => ({ hoja: h.hoja, filas: h.filas })),
      meses: mesAMes.primerMes && mesAMes.ultimoMes ? [mesAMes.primerMes, mesAMes.ultimoMes] : null,
    })
    return {
      blob: armarLibro(hojas, leeme, textos, ahora),
      nombre: nombreDelArchivo(pedido.desde, pedido.hasta),
      filas: filas(),
      hojas: [...hojas.map(h => ({ hoja: h.hoja, filas: h.filas })), { hoja: 'Léeme', filas: 0 }],
    }
  } catch (e) {
    for (const t of tablas) t.abortar()
    if (o.senal.aborted) throw e
    throw comoErrorDeExcel(e)
  }
}
