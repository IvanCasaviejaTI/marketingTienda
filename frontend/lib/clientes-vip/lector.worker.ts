// ---------------------------------------------------------------------------
// Lee el archivo de Clientes VIP en segundo plano (un Web Worker), para que la
// pantalla no se trabe mientras pasan 2 GB. Recibe el File (y, si quien carga
// eligió las columnas, el mapa); devuelve el avance cada tanto y, al final, el
// resumen (resumen.ts). Si no reconoce las columnas o tiene dudas, devuelve
// lo que hace falta para preguntar (`columnas`) y la pantalla lo vuelve a
// llamar con el mapa. Qué archivo es sale de sus primeros bytes (texto.ts): un
// Excel (.xlsx, con xlsx.ts), un .zip (con un Excel o CSV adentro: zip.ts +
// DecompressionStream), texto (CSV, .txt, .tsv) o una página con una tabla (el
// «.xls» que exportan muchos sistemas web, con tabla.ts).
// ---------------------------------------------------------------------------
import type { Mapa, PedidoDeColumnas } from './columnas'
import { comprimirDetalle, type ParteDetalle } from './detalle'
import { ArchivoInvalido, HayQueElegirColumnas, Resumidor } from './resumen'
import { LectorDeTabla } from './tabla'
import { leerTexto, tipoDeArchivo } from './texto'
import { leerExcel, XlsxInvalido } from './xlsx'
import { csvsDelZip, entradasDelZip, ZipInvalido } from './zip'

export type PedidoAlLector = { archivo: File; mapa?: Mapa; recordados?: Record<string, Mapa> }

export type MensajeDelLector =
  | { tipo: 'avance'; leido: number; total: number; filas: number }
  | { tipo: 'columnas'; pedido: PedidoDeColumnas }
  | { tipo: 'comprimiendo'; partes: number }
  | { tipo: 'listo'; resumen: ReturnType<Resumidor['terminar']>; detalle: ParteDetalle[] }
  | { tipo: 'error'; mensaje: string }

const ctx = self as unknown as {
  postMessage: (m: MensajeDelLector, transferir?: Transferable[]) => void
  onmessage: ((e: MessageEvent) => void) | null
}

function contador(onBytes: (n: number) => void) {
  return new TransformStream<Uint8Array, Uint8Array>({
    transform(trozo, control) {
      onBytes(trozo.byteLength)
      control.enqueue(trozo)
    },
  })
}

ctx.onmessage = async (e: MessageEvent<PedidoAlLector>) => {
  const { archivo, mapa, recordados } = e.data
  const resumidor = new Resumidor(new Date(), { mapa, recordados })
  let leido = 0
  let ultimoAviso = 0
  const avisar = (forzar = false) => {
    const ahora = Date.now()
    if (!forzar && ahora - ultimoAviso < 250) return
    ultimoAviso = ahora
    ctx.postMessage({ tipo: 'avance', leido, total: archivo.size, filas: resumidor.filasArchivo })
  }
  try {
    let tipo = await tipoDeArchivo(archivo, archivo.name)
    if (tipo !== 'texto' && typeof DecompressionStream === 'undefined') {
      throw new ZipInvalido('Este navegador no puede abrir el Excel ni los zips. Usá Chrome o Edge actualizados, o guardalo como CSV.')
    }
    // Un zip con un Excel por dentro es un Excel (un .xlsx con otro nombre).
    if (tipo === 'zip' && (await entradasDelZip(archivo, n => n === 'xl/workbook.xml')).length) tipo = 'excel'
    if (tipo === 'excel') {
      await leerExcel(archivo, resumidor, n => { leido += n }, avisar)
    } else if (tipo === 'zip') {
      // Un CSV del zip que no trae las columnas de compras (un resumen) se saltea; si ninguno las
      // trae, se pregunta con el que más reconoció.
      let sinNombres: HayQueElegirColumnas | null = null
      for (const entrada of await csvsDelZip(archivo)) {
        resumidor.nuevoArchivo(entrada.nombre)
        let flujo = archivo.slice(entrada.inicio, entrada.inicio + entrada.tamano).stream()
          .pipeThrough(contador(n => { leido += n }))
        if (entrada.metodo === 8) flujo = flujo.pipeThrough(new DecompressionStream('deflate-raw') as unknown as TransformStream<Uint8Array, Uint8Array>)
        try {
          await leerTexto(flujo, resumidor, avisar)
        } catch (err) {
          if (!(err instanceof HayQueElegirColumnas && err.buscando)) throw err
          if (!sinNombres || Object.keys(err.pedido.sugerido).length > Object.keys(sinNombres.pedido.sugerido).length) sinNombres = err
        }
      }
      if (sinNombres && !resumidor.leyoAlgunaCabecera) throw sinNombres
    } else if (tipo === 'tabla') {
      const tabla = new LectorDeTabla(resumidor)
      await leerTexto(archivo.stream().pipeThrough(contador(n => { leido += n })), { agregarTexto: t => tabla.agregar(t) }, avisar)
    } else {
      await leerTexto(archivo.stream().pipeThrough(contador(n => { leido += n })), resumidor, avisar)
    }
    avisar(true)
    const resumen = resumidor.terminar()
    // El detalle para Valentina, comprimido (lo que pidió Emilia el 25/11/2026).
    ctx.postMessage({ tipo: 'comprimiendo', partes: 0 })
    const detalle = await comprimirDetalle(resumidor, partes => ctx.postMessage({ tipo: 'comprimiendo', partes }))
    ctx.postMessage({ tipo: 'listo', resumen, detalle }, detalle.map(p => p.datos.buffer as ArrayBuffer))
  } catch (err) {
    if (err instanceof HayQueElegirColumnas) {
      ctx.postMessage({ tipo: 'columnas', pedido: err.pedido })
      return
    }
    const conocido = err instanceof ArchivoInvalido || err instanceof ZipInvalido || err instanceof XlsxInvalido
    ctx.postMessage({
      tipo: 'error',
      mensaje: conocido ? (err as Error).message : `No se pudo leer el archivo: ${(err as Error)?.message ?? err}`,
    })
  }
}
