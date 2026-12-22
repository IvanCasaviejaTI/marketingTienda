// Lo puro del marco común de las ventanas (components/ui/Ventana.tsx, 22/12/2026): qué hace Escape, qué hace tocar el
// velo, a quién vuelve el foco y cuál de las ventanas abiertas manda. Probado en lib/ventana.test.ts
// (npm run test:ventana).

/** Lo que hace una ventana con una tecla: cerrarse, avisar que hay que esperar (está subiendo o bajando algo) o nada.
 *  Solo la de más arriba contesta (con dos abiertas, Escape cierra una sola). Pura. */
export function accionDeLaTecla(tecla: string, x: { arriba: boolean; bloqueada: boolean }): 'cerrar' | 'esperar' | null {
  if (tecla !== 'Escape' || !x.arriba) return null
  return x.bloqueada ? 'esperar' : 'cerrar'
}

/** Tocar el velo (afuera de la ventana): cierra, salvo que esté trabajando. Pura. */
export function accionDelVelo(bloqueada: boolean): 'cerrar' | 'esperar' {
  return bloqueada ? 'esperar' : 'cerrar'
}

/** Adónde vuelve el foco al cerrar: lo que tenía el foco al abrir. Safari no le da el foco a un botón al tocarlo
 *  (queda en el body), así que en ese caso es el último botón que se tocó, si sigue en la página. Pura. */
export function origenDelFoco<T>(activo: T | null, cuerpo: T, ultimoTocado: T | null, sigue: (x: T) => boolean): T | null {
  if (activo && activo !== cuerpo) return activo
  return ultimoTocado && sigue(ultimoTocado) ? ultimoTocado : null
}

/** Las ventanas abiertas, la de más arriba al final. */
export function pilaDeVentanas<T>() {
  const pila: T[] = []
  return {
    abrir(x: T) { pila.push(x) },
    cerrar(x: T) { const i = pila.lastIndexOf(x); if (i !== -1) pila.splice(i, 1) },
    arriba(x: T): boolean { return pila.length > 0 && pila[pila.length - 1] === x },
    cuantas(): number { return pila.length },
  }
}
