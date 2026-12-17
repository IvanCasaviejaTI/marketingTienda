// ---------------------------------------------------------------------------
// Lee el archivo de Clientes VIP en segundo plano (un Web Worker), para que la
// pantalla no se trabe mientras pasan 2 GB. Recibe el File (y, si quien carga
// eligió las columnas o cómo leer los números y las fechas, eso); devuelve el
// avance cada tanto y, al final, el resumen (resumen.ts). Si no reconoce las
// columnas o tiene dudas, devuelve lo que hace falta para preguntar
// (`columnas`) y la pantalla lo vuelve a llamar con el mapa. Cómo se lee cada
// tipo de archivo (y cuándo se lee de nuevo) está en leer.ts.
// ---------------------------------------------------------------------------
import type { PedidoDeColumnas } from './columnas'
import { comprimirDetalle, type ParteDetalle } from './detalle'
import { resumirArchivo, type Eleccion } from './leer'
import { ArchivoInvalido, HayQueElegirColumnas, type Resumen } from './resumen'
import { XlsxInvalido } from './xlsx'
import { ZipInvalido } from './zip'

export type PedidoAlLector = { archivo: File } & Eleccion

export type MensajeDelLector =
  | { tipo: 'avance'; leido: number; total: number; filas: number; releyendo?: string }
  | { tipo: 'columnas'; pedido: PedidoDeColumnas }
  | { tipo: 'comprimiendo'; partes: number }
  | { tipo: 'listo'; resumen: Resumen; detalle: ParteDetalle[] }
  | { tipo: 'error'; mensaje: string }

const ctx = self as unknown as {
  postMessage: (m: MensajeDelLector, transferir?: Transferable[]) => void
  onmessage: ((e: MessageEvent) => void) | null
}

ctx.onmessage = async (e: MessageEvent<PedidoAlLector>) => {
  const { archivo, ...eleccion } = e.data
  let leido = 0
  let ultimoAviso = 0
  try {
    const { r, resumen } = await resumirArchivo(archivo, eleccion, {
      leidos: n => { leido = n },
      avisar: (r, releyendo) => {
        const ahora = Date.now()
        if (ahora - ultimoAviso < 250 && !releyendo) return
        ultimoAviso = ahora
        ctx.postMessage({ tipo: 'avance', leido, total: archivo.size, filas: r.filasArchivo, releyendo })
      },
    })
    ctx.postMessage({ tipo: 'avance', leido: archivo.size, total: archivo.size, filas: r.filasArchivo })
    // El detalle para Valentina, comprimido (lo que pidió Emilia el 25/11/2026).
    ctx.postMessage({ tipo: 'comprimiendo', partes: 0 })
    const detalle = await comprimirDetalle(r, partes => ctx.postMessage({ tipo: 'comprimiendo', partes }))
    ctx.postMessage({ tipo: 'listo', resumen, detalle }, detalle.map(p => p.datos.buffer as ArrayBuffer))
  } catch (err) {
    if (err instanceof HayQueElegirColumnas && !err.inutil) {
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
