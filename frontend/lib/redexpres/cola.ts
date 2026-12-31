/**
 * Los guardados de la planilla de Redexpres, en fila por pedido
 * (`año-mes-local`): el segundo sale recién cuando volvió el primero.
 *
 * H-208/H-209 (Ramiro, 30/12/2026): si un guardado tardaba y el siguiente
 * llegaba antes, el servidor se quedaba con el valor viejo y la pantalla
 * decía «Guardado» (escribió 6, corrigió a 18, quedó 6). En serie, el último
 * que se escribió es el último que llega.
 *
 * Va sin imports a propósito: así se prueba sola.
 */

export type ColaDeGuardados = {
  /** Suma la tarea al final de la fila de esa clave. Devuelve su resultado. */
  encolar<T>(clave: string, tarea: () => Promise<T>): Promise<T>
  /** Resuelve cuando terminó todo lo que había en la fila de esa clave (bien o mal). */
  esperar(clave: string): Promise<void>
}

export function claveDeGuardado(year: number, month: number, local: string): string {
  return `${year}-${month}-${local}`
}

export function crearCola(): ColaDeGuardados {
  // El final de cada fila. Nunca rechaza: un fallo no traba al siguiente.
  const colas = new Map<string, Promise<void>>()
  return {
    encolar<T>(clave: string, tarea: () => Promise<T>): Promise<T> {
      const anterior = colas.get(clave) ?? Promise.resolve()
      const resultado = anterior.then(() => tarea())
      const fin = resultado.then(() => undefined, () => undefined)
      colas.set(clave, fin)
      // Cuando la fila queda vacía se borra, así el mapa no crece.
      fin.then(() => { if (colas.get(clave) === fin) colas.delete(clave) })
      return resultado
    },
    esperar(clave: string): Promise<void> {
      return colas.get(clave) ?? Promise.resolve()
    },
  }
}
