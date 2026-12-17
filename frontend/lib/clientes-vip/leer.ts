// ---------------------------------------------------------------------------
// Clientes VIP: leer el archivo entero, venga como venga, y resumirlo. Lo usa
// lector.worker.ts (en segundo plano) y lo prueban las pruebas en Node.
//
// Qué archivo es sale de sus primeros bytes (texto.ts): un Excel (.xlsx, con
// xlsx.ts), un .zip (con CSV o Excel adentro: zip.ts + DecompressionStream),
// texto (CSV, .txt, .tsv) o una página con una tabla (el «.xls» que exportan
// muchos sistemas web, con tabla.ts). Un .xlsb, adentro de un zip o suelto,
// dice qué hacer.
//
// Si leyendo se supo algo que cambia lo ya leído (un número ambiguo que la
// columna aclaró después, fechas con el mes primero, las filas de una compra
// separadas, un CSV que no era UTF-8), se lee de nuevo con eso (HayQueReleer):
// nunca quedan dos formas de leer lo mismo en un archivo. En casi todos los
// archivos se sabe en las primeras filas, así que no cuesta nada.
// ---------------------------------------------------------------------------
import type { Mapa } from './columnas'
import type { Ajustes } from './formatos'
import { ArchivoInvalido, HayQueElegirColumnas, HayQueReleer, Resumidor, type Resumen } from './resumen'
import { LectorDeTabla } from './tabla'
import { ES_XLSB, leerTexto, tipoDeArchivo, type TipoDeArchivo } from './texto'
import { leerExcel, XlsxInvalido, type DestinoDelExcel } from './xlsx'
import { entradasDelZip, ZipInvalido, type EntradaZip } from './zip'

/** Lo que eligió quien carga: las columnas y, si los mostró la revisión, cómo leer los números y las fechas. */
export type Eleccion = { mapa?: Mapa; recordados?: Record<string, Mapa> } & Pick<Ajustes, 'decimales' | 'fechas'>

/** Cuántas veces se puede volver a leer (una por cosa que se supo: números, fechas, compras, texto). */
const MAX_VUELTAS = 6

function contador(onBytes: (n: number) => void) {
  return new TransformStream<Uint8Array, Uint8Array>({
    transform(trozo, control) {
      onBytes(trozo.byteLength)
      control.enqueue(trozo)
    },
  })
}

const sinCarpeta = (nombre: string) => nombre.split('/').pop() ?? nombre

/** Lo de adentro de un zip (un Excel) como un archivo aparte, descomprimido si hace falta. */
async function deAdentro(archivo: Blob, e: EntradaZip): Promise<Blob> {
  const crudo = archivo.slice(e.inicio, e.inicio + e.tamano)
  if (e.metodo === 0) return crudo
  return new Response(crudo.stream().pipeThrough(new DecompressionStream('deflate-raw') as unknown as TransformStream<Uint8Array, Uint8Array>)).blob()
}

/** Un zip: los CSV y los Excel (.xlsx) que trae, cada uno con sus nombres de columnas. Un CSV o una
 *  hoja sin las columnas de compras (un resumen) se saltea y se dice; si ninguno las trae, se pregunta
 *  con el que más reconoció. */
async function leerZip(archivo: Blob, r: Resumidor, ajustes: Ajustes, contar: (n: number) => void, avisar: () => void) {
  const todas = await entradasDelZip(archivo, n => !n.endsWith('/') && !n.startsWith('__MACOSX/') && !sinCarpeta(n).startsWith('.'))
  // Un .xlsx con otro nombre (o un .xlsb): es un Excel, no un zip de archivos.
  if (todas.some(e => e.nombre === 'xl/workbook.xml')) {
    r.origen = 'excel'
    return leerExcel(archivo, r, contar, avisar)
  }
  if (todas.some(e => e.nombre === 'xl/workbook.bin')) throw new ArchivoInvalido(ES_XLSB)
  const sirven = todas.filter(e => /\.(csv|txt|tsv|xlsx|xlsm)$/i.test(e.nombre))
  if (!sirven.length) {
    const viejos = todas.filter(e => /\.(xls|xlsb|ods)$/i.test(e.nombre)).map(e => `«${sinCarpeta(e.nombre)}»`)
    const hay = todas.slice(0, 3).map(e => `«${sinCarpeta(e.nombre)}»`).join(', ')
    throw new ZipInvalido(viejos.length
      ? `Adentro del zip está ${viejos.join(', ')}, que no se puede leer acá: descomprimilo, abrilo con Excel, guardalo como «Libro de Excel (.xlsx)» o como CSV, y cargá ese.`
      : `Adentro del zip no hay ningún CSV ni Excel (.xlsx)${hay ? `: hay ${hay}${todas.length > 3 ? ' y más' : ''}` : ''}. Cargá el archivo con las compras.`)
  }
  for (const e of sirven) {
    if (e.metodo !== 0 && e.metodo !== 8) {
      throw new ZipInvalido(`«${sinCarpeta(e.nombre)}» está comprimido de una forma que no se puede leer acá. Volvé a comprimirlo con el compresor de Windows, o cargalo suelto.`)
    }
  }
  let sinNombres: HayQueElegirColumnas | null = null
  const cuanto = (err: HayQueElegirColumnas) => Object.keys(err.pedido.sugerido).length
  for (const e of sirven) {
    try {
      if (/\.xls[xm]$/i.test(e.nombre)) {
        // Un Excel adentro del zip: sus hojas, con el nombre del archivo adelante.
        const nombre = sinCarpeta(e.nombre)
        const con = (hoja: string) => `${nombre} › ${hoja}`
        const destino: DestinoDelExcel = {
          get leyoAlgunaCabecera() { return r.leyoAlgunaCabecera },
          nuevoArchivo: hoja => r.nuevoArchivo(con(hoja ?? '')),
          continuarEn: hoja => r.continuarEn(con(hoja)),
          agregarFila: (celdas, fila) => r.agregarFila(celdas, fila),
          libro: hojas => r.libro(hojas.map(h => ({ ...h, nombre: con(h.nombre) }))),
          hojaSinLeer: (hoja, motivo) => r.hojaSinLeer(con(hoja), motivo),
        }
        try {
          await leerExcel(await deAdentro(archivo, e), destino, contar, avisar)
        } catch (err) {
          if (err instanceof XlsxInvalido) throw new XlsxInvalido(`«${nombre}», adentro del zip, no se puede abrir: ${err.message}`)
          throw err
        }
      } else {
        r.nuevoArchivo(e.nombre)
        let flujo = archivo.slice(e.inicio, e.inicio + e.tamano).stream().pipeThrough(contador(contar))
        if (e.metodo === 8) flujo = flujo.pipeThrough(new DecompressionStream('deflate-raw') as unknown as TransformStream<Uint8Array, Uint8Array>)
        await leerTexto(flujo, r, avisar, e.nombre, ajustes.codificacion?.[e.nombre])
      }
    } catch (err) {
      if (!(err instanceof HayQueElegirColumnas && err.buscando)) throw err
      if (!sinNombres || cuanto(err) > cuanto(sinNombres)) sinNombres = err
    }
  }
  if (sinNombres && !r.leyoAlgunaCabecera) throw sinNombres
}

/** Pasa todo el archivo por el Resumidor, según qué archivo es. */
export async function leerArchivo(archivo: Blob, tipo: TipoDeArchivo, r: Resumidor, ajustes: Ajustes,
                                  contar: (n: number) => void = () => {}, avisar: () => void = () => {}): Promise<void> {
  r.origen = tipo
  if (tipo === 'excel') return leerExcel(archivo, r, contar, avisar)
  if (tipo === 'zip') return leerZip(archivo, r, ajustes, contar, avisar)
  const flujo = archivo.stream().pipeThrough(contador(contar))
  if (tipo === 'tabla') {
    const tabla = new LectorDeTabla(r)
    return leerTexto(flujo, { agregarTexto: t => tabla.agregar(t) }, avisar, '', ajustes.codificacion?.[''])
  }
  return leerTexto(flujo, r, avisar, '', ajustes.codificacion?.[''])
}

function juntar(a: Ajustes, b: Ajustes): Ajustes {
  return { ...a, ...b, decimales: { ...a.decimales, ...b.decimales }, codificacion: { ...a.codificacion, ...b.codificacion } }
}

export type Avisos = {
  /** Bytes leídos del archivo (vuelve a 0 si se lee de nuevo). */
  leidos?: (bytes: number) => void
  /** Cada tanto, para la barra de avance; `releyendo`: por qué se está leyendo de nuevo. */
  avisar?: (r: Resumidor, releyendo?: string) => void
}

/**
 * Lee el archivo entero y lo resume, leyéndolo de nuevo si hace falta (ver la
 * cabecera). `hoy` dice qué meses todavía no llegaron. Tira ArchivoInvalido
 * (con qué hacer), HayQueElegirColumnas (hay que preguntar), ZipInvalido o
 * XlsxInvalido.
 */
export async function resumirArchivo(archivo: File, eleccion: Eleccion = {}, avisos: Avisos = {},
                                     hoy: Date = new Date()): Promise<{ r: Resumidor; resumen: Resumen }> {
  const tipo = await tipoDeArchivo(archivo, archivo.name)
  if (tipo !== 'texto' && typeof DecompressionStream === 'undefined') {
    throw new ZipInvalido('Este navegador no puede abrir el Excel ni los zips. Usá Chrome o Edge actualizados, o guardalo como CSV.')
  }
  const { mapa, recordados, decimales, fechas } = eleccion
  let ajustes: Ajustes = { decimales, fechas }
  let releyendo: string | undefined
  for (let vuelta = 1; ; vuelta++) {
    const r = new Resumidor(hoy, { mapa, recordados, ...ajustes })
    let leido = 0
    try {
      await leerArchivo(archivo, tipo, r, ajustes, n => { leido += n; avisos.leidos?.(leido) }, () => avisos.avisar?.(r, releyendo))
      return { r, resumen: r.terminar() }
    } catch (err) {
      // Se supo algo que cambia lo ya leído: se lee de nuevo con eso (pocas veces: una por cosa).
      if (!(err instanceof HayQueReleer) || vuelta >= MAX_VUELTAS) throw err
      ajustes = juntar(ajustes, err.ajustes)
      releyendo = err.porque
      avisos.leidos?.(0)
      avisos.avisar?.(r, releyendo)
    }
  }
}
