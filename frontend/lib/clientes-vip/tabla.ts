// ---------------------------------------------------------------------------
// Clientes VIP: el «Excel» que exportan muchos sistemas web, que en realidad
// es una página (una tabla HTML) o el XML de Excel 2003, con extensión .xls.
//
// Ivan (15/12/2026): «lo ideal es que pueda venir alguien con el formato que
// quiera y subir el excel, el csv o lo que sea que tenga». Excel abre estos
// archivos sin chistar, así que llegan como si fueran un Excel; leídos como
// texto daban basura. Acá cada <tr> (o <Row>) es una fila y cada <td>/<th> (o
// <Cell>) una celda. Las tablas de una página van seguidas (Excel las muestra
// en una sola hoja: los números de fila siguen, también los de las filas
// vacías); cada <Worksheet> del XML es una hoja, como en un .xlsx. Sin
// librerías y de a pedazos, como xlsx.ts.
// ---------------------------------------------------------------------------
import { desescapar, numeroDeExcel } from './xlsx'

/** Los nombres de HTML que no son de XML (los que salen en una planilla en castellano). */
const DE_HTML: Record<string, string> = {
  nbsp: ' ', aacute: 'á', eacute: 'é', iacute: 'í', oacute: 'ó', uacute: 'ú', ntilde: 'ñ', uuml: 'ü',
  Aacute: 'Á', Eacute: 'É', Iacute: 'Í', Oacute: 'Ó', Uacute: 'Ú', Ntilde: 'Ñ', Uuml: 'Ü',
  ordm: 'º', ordf: 'ª', deg: '°', euro: '€', iexcl: '¡', iquest: '¿', laquo: '«', raquo: '»',
}

/** El texto de una celda: sin etiquetas, sin «&nbsp;» ni «&aacute;» y sin espacios de más. Pura. */
export function textoDeCelda(html: string): string {
  let t = html.replace(/<br\s*\/?>/gi, ' ').replace(/<[^>]*>/g, '')
  if (t.includes('&')) t = desescapar(t.replace(/&([a-zA-Z]+);/g, (todo, e: string) => DE_HTML[e] ?? todo))
  return t.replace(/\s+/g, ' ').trim()
}

// Una fila sin nada adentro («<tr/>», «<Row/>»), una fila con sus celdas, o una hoja del XML de Excel.
const PEDAZO = /<(?:tr|row)\b([^>]*?)\/>|<(?:tr|row)\b([^>]*)>([\s\S]*?)<\/(?:tr|row)\s*>|<worksheet\b([^>]*)>/gi
const CELDA = /<(td|th|cell)\b([^>]*?)(?:\/>|>([\s\S]*?)<\/(?:td|th|cell)\s*>)/gi

/** Lo que necesita del Resumidor (resumen.ts). */
export type DestinoDeTabla = {
  nuevoArchivo(nombre?: string): void
  continuarEn(nombre: string): void
  agregarFila(celdas: string[], fila?: number): void
}

/** Lee una tabla HTML o un XML de Excel 2003 de a pedazos (pueden cortar una fila por la mitad). */
export class LectorDeTabla {
  private resto = ''
  private hojas = 0

  constructor(private readonly destino: DestinoDeTabla) {}

  agregar(texto: string): void {
    const buf = this.resto + texto
    let hecho = 0
    PEDAZO.lastIndex = 0
    for (let m = PEDAZO.exec(buf); m; m = PEDAZO.exec(buf)) {
      hecho = PEDAZO.lastIndex
      if (m[1] !== undefined) { this.destino.agregarFila([], indiceDeFila(m[1])); continue }
      if (m[3] !== undefined) { this.fila(m[3], indiceDeFila(m[2])); continue }
      // Una hoja del XML de Excel 2003: la primera abre el archivo y las otras siguen.
      this.hojas++
      const nombre = desescapar(/\bss:name="([^"]*)"/i.exec(m[4])?.[1] ?? `Hoja ${this.hojas}`)
      if (this.hojas === 1) this.destino.nuevoArchivo(nombre)
      else this.destino.continuarEn(nombre)
    }
    this.resto = buf.slice(hecho)
    // Una página sin tablas (o con 8 MB de estilos antes de la primera) no se guarda entera.
    if (this.resto.length > 1 << 23) this.resto = this.resto.slice(Math.max(0, this.resto.lastIndexOf('<')))
  }

  /** Una fila (vacía, si no tiene celdas: también cuenta para el número de las siguientes). */
  private fila(html: string, numero: number | undefined): void {
    const celdas: string[] = []
    CELDA.lastIndex = 0
    for (let m = CELDA.exec(html); m; m = CELDA.exec(html)) {
      const atributos = m[2]
      // En el XML de Excel una celda puede saltar a otra columna («ss:Index», desde 1).
      const indice = /\bss:index="(\d+)"/i.exec(atributos)?.[1]
      if (indice) while (celdas.length < Math.min(Number(indice), 16_384) - 1) celdas.push('')
      const adentro = m[3] ?? ''
      const texto = textoDeCelda(adentro)
      // Un número del XML de Excel está como lo guarda Excel: «1.235» es uno coma doscientos treinta y cinco.
      celdas.push(/\bss:type="number"/i.test(adentro) ? numeroDeExcel(texto) : texto)
      const ancho = Number(/\bcolspan="?(\d+)/i.exec(atributos)?.[1] ?? 1)
      for (let k = 1; k < ancho && k < 100; k++) celdas.push('')
    }
    this.destino.agregarFila(celdas, numero)
  }
}

/** El número de una fila del XML de Excel 2003 («<Row ss:Index="5">», desde 1), si lo dice. */
function indiceDeFila(atributos: string): number | undefined {
  const n = /\bss:index="(\d+)"/i.exec(atributos)?.[1]
  return n ? Number(n) : undefined
}
