// ---------------------------------------------------------------------------
// Clientes VIP: lo que dice la pantalla antes de «Cargar», en criollo.
//
// Ivan (15/12/2026): «el excel puede contener más de una página, debe leerlas
// todas las páginas que tenga el libro… es necesario que confirmes si se leyó
// todo, antes de darle a cargar». Por eso, antes del botón: cada hoja (o cada
// CSV del zip) con todas sus filas contadas, las que no se leyeron y por qué,
// y un «Se leyeron las N hojas del libro» (la lista sale del libro mismo, así
// que si falta una se nota). También lo que se leyó de una forma que podía ser
// otra (números como «15.000», fechas como «03/11/2026», de qué columna sale
// la venta y si tiene IVA), con un ejemplo, para poder cambiarlo. Todo puro
// (lo prueba confirmar.test.ts); lo dibuja components/clientes-vip/CargarArchivo.tsx.
// ---------------------------------------------------------------------------
import type { CampoNumerico, NumeroDudoso, OrdenDeFecha } from './formatos'
import { leerFecha } from './formatos'
import type { IvaDeLaVenta } from './columnas'
import type { FechasDudosas, Motivo, ParteLeida, Resumen } from './resumen'
import { mesLargo, numero } from './tipos'

const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre']

/** «a», «a y b», «a, b y c». */
function enLista(cosas: string[]): string {
  return cosas.length <= 1 ? (cosas[0] ?? '') : `${cosas.slice(0, -1).join(', ')} y ${cosas[cosas.length - 1]}`
}

/** «1 compra», «2 compras». */
function cuantas(n: number, uno: string, varios: string): string {
  return `${numero(n)} ${n === 1 ? uno : varios}`
}

// ---------------------------------------------------------------------------
// Se leyó todo
// ---------------------------------------------------------------------------

export type LineaDeParte = { nombre: string; texto: string; leida: boolean }

export type Confirmacion = {
  /** Se leyeron todas las hojas (o el archivo entero). */
  completo: boolean
  /** «Se leyeron las 2 hojas del libro.», bien visible. */
  titulo: string
  /** Una línea por hoja o por CSV (vacío si es un archivo solo: va en el título). */
  partes: LineaDeParte[]
  /** «Total: 77 filas leídas, 75 de compras.» (con más de una parte). */
  total: string | null
}

const NO_ENTRAN: readonly Motivo[] = ['sinCliente', 'clienteNoNumero', 'sinFecha', 'fechaIlegible', 'mesInexistente', 'fechaVieja', 'fechaFutura']

/** Lo que tiene una hoja o un CSV que se leyó: «31 filas — 1 con los nombres de las columnas y 30
 *  de compras», «46 filas — 45 de compras y 1 de totales». Son filas (líneas de ticket), no tickets. */
function queTiene(p: ParteLeida, filas: [string, string]): string {
  if (!p.lineas) return 'vacía'
  const m = p.motivos
  const n = (k: Motivo) => m[k] ?? 0
  const partes: string[] = []
  if (p.cabeceras) partes.push(p.cabeceras === 1 ? '1 con los nombres de las columnas' : `${numero(p.cabeceras)} con los nombres de las columnas (repetidos)`)
  if (p.arriba) partes.push(`${numero(p.arriba)} arriba de los nombres (títulos o filtros)`)
  if (p.compras) partes.push(cuantas(p.compras, 'de compras', 'de compras')) // filas, no tickets
  const noEntran = NO_ENTRAN.reduce((s, k) => s + n(k), 0)
  if (noEntran) partes.push(`${numero(noEntran)} que no ${noEntran === 1 ? 'entra' : 'entran'} (abajo dice por qué)`)
  if (n('columnasDeMas')) partes.push(`${numero(n('columnasDeMas'))} con más columnas que los nombres (no ${n('columnasDeMas') === 1 ? 'entra' : 'entran'})`)
  if (n('filaDeTotales')) partes.push(`${numero(n('filaDeTotales'))} de totales`)
  if (n('titulo')) partes.push(cuantas(n('titulo'), 'título', 'títulos'))
  const vacias = p.vacias + n('filaVacia')
  if (vacias) partes.push(cuantas(vacias, 'vacía', 'vacías'))
  return `${cuantas(p.lineas, filas[0], filas[1])} — ${enLista(partes)}`
}

/** Por qué no se leyó una hoja o un CSV. */
function porQueNo(p: ParteLeida): string {
  switch (p.sinLeer) {
    case 'sinCabecera':
      return p.cortada
        ? `no se leyó: en sus primeras ${numero(p.lineas)} filas no aparecen los nombres de las columnas de las compras`
        : `no se leyó: no tiene los nombres de las columnas de las compras (${cuantas(p.lineas, 'fila', 'filas')})`
    case 'sinCompras':
      return `no se leyó: ${p.lineas === 1 ? 'su única fila no tiene' : `ninguna de sus ${numero(p.lineas)} filas tiene`} un número de cliente (¿es un resumen?)`
    case 'grafico':
      return 'no se leyó: es un gráfico, no tiene filas'
    case 'noEncontrada':
      return 'no se leyó: no está adentro del archivo (¿se guardó entero?)'
    default:
      return ''
  }
}

/** Cómo se llama cada parte del archivo: hoja del libro, archivo del zip… */
function nombres(r: Pick<Resumen, 'libro' | 'origen' | 'partes'>): { una: string; varias: string; de: string; femenino: boolean } {
  if (r.origen === 'zip' && !r.libro) return { una: 'archivo', varias: 'archivos', de: 'del zip', femenino: false }
  if (r.libro) return { una: 'hoja', varias: 'hojas', de: r.origen === 'zip' ? 'del libro (adentro del zip)' : 'del libro', femenino: true }
  return { una: 'hoja', varias: 'hojas', de: 'del archivo', femenino: true }
}

/**
 * Lo que la pantalla confirma antes de «Cargar»: que se leyó todo el libro
 * (cada hoja con sus filas, y las que no se leyeron con su porqué) o todo el
 * CSV (sus líneas). Si una hoja del libro no apareció al leer, se dice. Pura.
 */
export function confirmarLectura(r: Pick<Resumen, 'partes' | 'libro' | 'origen'>): Confirmacion {
  const filas: [string, string] = r.origen === 'texto' || r.origen === 'zip' ? ['línea', 'líneas'] : ['fila', 'filas']
  const lineas: LineaDeParte[] = r.partes.map(p => ({
    nombre: p.nombre, leida: !p.sinLeer, texto: p.sinLeer ? porQueNo(p) : queTiene(p, p.nombre.includes(' › ') ? ['fila', 'filas'] : filas),
  }))
  // Las hojas del libro que no aparecieron al leer (no debería pasar: si pasa, se ve).
  for (const h of r.libro ?? []) {
    if (!r.partes.some(p => p.nombre === h.nombre)) lineas.push({ nombre: h.nombre, leida: false, texto: 'no se leyó (no apareció al leer el archivo)' })
  }
  for (const l of lineas) {
    const h = r.libro?.find(x => x.nombre === l.nombre)
    if (h?.oculta) l.nombre = `${l.nombre} (oculta)`
  }
  if (!r.libro && lineas.length === 1) {
    const una = lineas[0]
    return { completo: una.leida, titulo: una.leida ? `Se leyó todo el archivo: ${una.texto}.` : `No se leyó el archivo: ${una.texto}.`, partes: [], total: null }
  }
  const n = nombres(r)
  const total = lineas.length
  const leidas = lineas.filter(l => l.leida).length
  const las = n.femenino ? 'las' : 'los'
  const titulo = leidas === total
    ? total === 1 ? `Se leyó ${n.femenino ? 'la única' : 'el único'} ${n.una} ${n.de}.` : `Se leyeron ${las} ${total} ${n.varias} ${n.de}.`
    : `Se ${leidas === 1 ? 'leyó' : 'leyeron'} ${leidas} de ${las} ${total} ${n.varias} ${n.de}.`
  const leidasPartes = r.partes.filter(p => !p.sinLeer)
  const filasTotal = leidasPartes.reduce((s, p) => s + p.lineas, 0)
  const compras = leidasPartes.reduce((s, p) => s + p.compras, 0)
  return {
    completo: leidas === total, titulo, partes: lineas,
    total: `Total: ${cuantas(filasTotal, `${filas[0]} leída`, `${filas[1]} leídas`)}, ${cuantas(compras, 'de compras', 'de compras')}.`,
  }
}

// ---------------------------------------------------------------------------
// Números con palabras (para mostrar cómo se leyó «1.235» sin que vuelva a ser ambiguo)
// ---------------------------------------------------------------------------

const UNIDADES = ['cero', 'uno', 'dos', 'tres', 'cuatro', 'cinco', 'seis', 'siete', 'ocho', 'nueve', 'diez', 'once', 'doce',
  'trece', 'catorce', 'quince', 'dieciséis', 'diecisiete', 'dieciocho', 'diecinueve', 'veinte', 'veintiuno', 'veintidós',
  'veintitrés', 'veinticuatro', 'veinticinco', 'veintiséis', 'veintisiete', 'veintiocho', 'veintinueve']
const DECENAS = ['', '', '', 'treinta', 'cuarenta', 'cincuenta', 'sesenta', 'setenta', 'ochenta', 'noventa']
const CENTENAS = ['', 'ciento', 'doscientos', 'trescientos', 'cuatrocientos', 'quinientos', 'seiscientos', 'setecientos',
  'ochocientos', 'novecientos']

function hastaMil(n: number): string {
  if (n === 100) return 'cien'
  const c = Math.floor(n / 100)
  const r = n % 100
  const partes: string[] = []
  if (c) partes.push(CENTENAS[c])
  if (r) partes.push(r < 30 ? UNIDADES[r] : DECENAS[Math.floor(r / 10)] + (r % 10 ? ` y ${UNIDADES[r % 10]}` : ''))
  return partes.join(' ')
}

/** «uno» → «un» antes de «mil» o «millones» («veintiún mil», «un millón»). */
function apocope(t: string): string {
  return t.replace(/veintiuno$/, 'veintiún').replace(/uno$/, 'un')
}

/**
 * Un número en palabras, como se dice acá: 1235 → «mil doscientos treinta y
 * cinco»; con `decimales` (las cifras después de la coma, como están
 * escritas), 1 y «235» → «uno coma doscientos treinta y cinco». Pura.
 */
export function enPalabras(entero: number, decimales = ''): string {
  if (entero < 0) return `menos ${enPalabras(-entero, decimales)}`
  const n = Math.floor(entero)
  let texto: string
  if (n === 0) texto = 'cero'
  else {
    const millones = Math.floor(n / 1_000_000)
    const miles = Math.floor((n % 1_000_000) / 1000)
    const resto = n % 1000
    const partes: string[] = []
    if (millones) partes.push(millones === 1 ? 'un millón' : `${apocope(enPalabras(millones))} millones`)
    if (miles) partes.push(miles === 1 ? 'mil' : `${apocope(hastaMil(miles))} mil`)
    if (resto) partes.push(hastaMil(resto))
    texto = partes.join(' ')
  }
  const d = decimales.replace(/0+$/, '')
  if (!d) return texto
  // «1,005»: uno coma cero cero cinco; «1,235»: uno coma doscientos treinta y cinco; «1,500»: uno coma cinco.
  const ceros = /^0*/.exec(d)![0].length
  return `${texto} coma ${'cero '.repeat(ceros)}${enPalabras(Number(d.slice(ceros)))}`
}

const DE_LA_COLUMNA: Record<CampoNumerico, string> = {
  venta_neta_sin_iva: 'la venta', margen_neto_sin_iva: 'el margen', unidades: 'las unidades',
}

export type LecturaDeNumero = {
  campo: CampoNumerico
  /** «En la venta, leí «15.000» como quince mil (así se escriben los miles acá y en inglés).» */
  texto: string
  /** El botón para leerlo de la otra forma: «Es quince». */
  cambiar: string
  /** Lo que hay que mandarle al lector para leerlo de la otra forma (el separador decimal). */
  decimal: '.' | ','
}

/** Cómo se leyó una columna con números ambiguos y cómo cambiarlo. Pura. */
export function leidoComo(d: NumeroDudoso): LecturaDeNumero {
  const t = d.ejemplo.trim()
  const negativo = /^[-(]|-$/.test(t)
  const m = /(\d{1,3})([.,])(\d{3})/.exec(t)
  const [, entero = '0', sep = '.', frac = '000'] = m ?? []
  const signo = (x: string) => (negativo ? `menos ${x}` : x)
  const miles = signo(enPalabras(Number(entero + frac)))
  const conComa = signo(enPalabras(Number(entero), frac))
  const leido = d.decimal ? conComa : miles
  const otro = d.decimal ? miles : conComa
  const por = d.por === 'costumbre' ? 'así se escriben los miles acá y en inglés'
    : d.por === 'archivo' ? 'como los demás números del archivo' : 'como elegiste'
  const veces = d.cuantos > 1 ? `, y así los ${numero(d.cuantos)} números como ese` : ''
  return {
    campo: d.campo,
    texto: `En ${DE_LA_COLUMNA[d.campo]}, leí «${t}» como ${leido} (${por}${veces}).`,
    cambiar: `Es ${otro}`,
    // Leído de miles: que el separador pase a ser el decimal; leído con decimales, que sea de miles.
    decimal: d.decimal ? (sep === '.' ? ',' : '.') : (sep as '.' | ','),
  }
}

// ---------------------------------------------------------------------------
// Fechas al derecho o al revés
// ---------------------------------------------------------------------------

/** «3 de noviembre de 2026». */
function fechaLarga(n: number): string {
  const d = n % 100
  const m = Math.floor(n / 100) % 100
  return `${d} de ${MESES[m - 1] ?? '?'} de ${Math.floor(n / 10000)}`
}

export type LecturaDeFechas = {
  texto: string
  /** Los meses que se van a cargar (y reemplazar, si ya estaban), con cuántas filas tiene cada uno. */
  meses: string
  /** El botón para leerlas de la otra forma (null si lo dice el archivo: no hay nada que elegir). */
  cambiar: string | null
  orden: OrdenDeFecha
}

/** Cómo se leyeron unas fechas que podían ser al derecho o al revés, qué meses quedan y cómo cambiarlo. Pura. */
export function fechasLeidas(f: FechasDudosas, filasPorMes: Record<string, number>): LecturaDeFechas {
  const comoDia = leerFecha(f.ejemplo, false)
  const comoMes = leerFecha(f.ejemplo, true)
  const primero = (o: OrdenDeFecha) => (o === 'dia' ? 'el día' : 'el mes')
  const otro: OrdenDeFecha = f.orden === 'dia' ? 'mes' : 'dia'
  const ahora = f.orden === 'dia' ? comoDia : comoMes
  const despues = f.orden === 'dia' ? comoMes : comoDia
  const meses = Object.keys(filasPorMes).sort().reverse()
    .map(m => `${mesLargo(m)} (${cuantas(filasPorMes[m], 'fila', 'filas')})`)
  const porque = f.por === 'archivo'
    ? `, porque «${f.aclara ?? f.ejemplo}» solo puede ser así (al revés de como se escriben acá)`
    : f.por === 'costumbre' && f.orden === 'dia' ? ' (como se escriben acá)' : ''
  return {
    texto: `Leí las fechas con ${primero(f.orden)} primero${porque}: «${f.ejemplo}» es el ${fechaLarga(ahora)}.`
      + (f.por === 'archivo' ? '' : ' Ninguna fecha del archivo lo aclara.'),
    meses: meses.length ? `Así se cargan ${enLista(meses)}: si ya estaban, se reemplazan.` : '',
    cambiar: f.por === 'archivo' ? null : `No: ${primero(otro)} va primero («${f.ejemplo}» es el ${fechaLarga(despues)})`,
    orden: otro,
  }
}

// ---------------------------------------------------------------------------
// La venta y las columnas corridas
// ---------------------------------------------------------------------------

/** «La venta sale de la columna «Neto» (sin IVA).» Pura. */
export function deDondeLaVenta(v: { columna: string; iva: IvaDeLaVenta } | null): string | null {
  if (!v) return null
  if (v.iva === 'sin') return `La venta sale de la columna «${v.columna}», sin IVA.`
  if (v.iva === 'con') return `La venta sale de la columna «${v.columna}», que incluye IVA: si el archivo trae la venta sin IVA, elegila con «Cambiar columnas».`
  return `La venta sale de la columna «${v.columna}» (no dice si es con o sin IVA: tiene que ser sin IVA).`
}

/** Lo que no es una compra (el pie con los totales, una fila vacía, un título): no hay nada que corregir. */
export const NO_SON_COMPRAS: readonly Motivo[] = ['filaDeTotales', 'filaVacia', 'titulo']

/** Si todas las filas que no entran son de esas (se dicen sin alarma). Pura. */
export function soloNoSonCompras(r: Pick<Resumen, 'partes'>): boolean {
  return r.partes.every(p => (Object.keys(p.motivos) as Motivo[]).every(m => NO_SON_COMPRAS.includes(m)))
}

/** El recuadro de «se leyó todo» va en verde solo si se leyó todo Y no hay un aviso rojo de filas que no
 *  entran: un tilde verde al lado de 34 filas que se pierden tranquiliza de más (revisión del 17/12). Pura. */
export function todoBien(r: Resumen): boolean {
  return confirmarLectura(r).completo && avisoDeColumnasCorridas(r) === null
}

/** Si muchas filas de un CSV tienen más columnas que los nombres (una coma sin comillas), el aviso
 *  bien visible antes de cargar; con pocas alcanza con la lista de las que no entran. Pura. */
export function avisoDeColumnasCorridas(r: Pick<Resumen, 'partes' | 'filasArchivo'>): string | null {
  const n = r.partes.reduce((s, p) => s + (p.motivos.columnasDeMas ?? 0), 0)
  if (!n || (n < 20 && n * 20 < r.filasArchivo)) return null
  return `${cuantas(n, 'fila tiene', 'filas tienen')} más columnas que los nombres de arriba y no se ${n === 1 ? 'va' : 'van'} a cargar: casi siempre es una coma sin comillas, en un texto («Lácteos, quesos») o en un número («1234,56»). Guardá el archivo de nuevo separado por punto y coma (o con los textos entre comillas) y cargalo otra vez.`
}

/** Qué se dice antes de cargar de la venta de cada día (21/12/2026: con ella el informe mide los eventos del
 *  Calendario). Sin el día en las fechas, se carga igual el mes, pero se dice qué no se va a poder hacer. Pura. */
export function laVentaDeCadaDia(r: Pick<Resumen, 'dias' | 'sinDia'>): string {
  if (!r.dias.length) {
    return 'Las fechas no traen el día de cada compra (solo el mes): se carga el mes, pero el informe no va a poder medir los eventos del Calendario día por día.'
  }
  const texto = `Trae la venta de cada día (${cuantas(r.dias.length, 'día', 'días')}): con eso el informe mide los eventos del Calendario.`
  return r.sinDia > 0
    ? `${texto} ${cuantas(r.sinDia, 'fila no trae', 'filas no traen')} el día en la fecha: ${r.sinDia === 1 ? 'cuenta' : 'cuentan'} para el mes, no para los días.`
    : texto
}
