// Lo puro del marco común de las ventanas (components/ui/Ventana.tsx, 22/12/2026): qué hace Escape, qué hace tocar el
// velo, a quién vuelve el foco, cuál de las ventanas abiertas manda y cómo «atrás» las cierra. Probado en
// lib/ventana.test.ts (npm run test:ventana).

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

/** Le devuelve el foco a `el` sin mover la página. `focus()` a secas desplaza la página hasta que el elemento se ve: en
 *  la oficina, al cerrar el chat que se abrió tocando a alguien en el dibujo, el foco volvía a su «Hablar con…» de
 *  «Quién es quién», más abajo, y la página bajaba hasta ahí (Ivan, 30/12/2026: «la pantalla scrollea hasta abajo del
 *  todo»). El lector de pantalla lo anuncia igual. Devuelve si había a quién. */
export function enfocarSinMover(el: { focus(opciones?: { preventScroll?: boolean }): void } | null | undefined): boolean {
  if (!el) return false
  el.focus({ preventScroll: true })
  return true
}

// ── «Atrás» cierra la ventana (22/12/2026) ─────────────────────────────────────────────────────────────────────────
// En el celular las ventanas ocupan la pantalla y se ven como una pantalla más: el gesto de volver de Android (o el
// «atrás» del navegador) tiene que cerrarlas, no irse a la herramienta anterior. Al abrir una, se suma un paso al
// historial con la misma dirección y una marca con su nombre; «atrás» saca ese paso y la ventana se cierra. Si se cierra
// con la X, Escape o «Listo», se vuelve ese paso (si sigue arriba). Lo de Next (__NA y su árbol) queda en el estado.

/** Dónde va la marca en history.state. */
export const MARCA_DE_VENTANAS = '__ventanas'

/** Las ventanas que marcó un paso del historial (la de más arriba, al final). Pura. */
export function ventanasDelHistorial(estado: unknown): string[] {
  const x = estado && typeof estado === 'object' ? (estado as Record<string, unknown>)[MARCA_DE_VENTANAS] : undefined
  return Array.isArray(x) ? x.filter((v): v is string => typeof v === 'string') : []
}

/** El estado del paso nuevo que abre la ventana `nombre`: el de ahora (con lo de Next) más la ventana arriba. Pura. */
export function conVentana(estado: unknown, nombre: string): Record<string, unknown> {
  const base = estado && typeof estado === 'object' ? { ...(estado as Record<string, unknown>) } : {}
  return { ...base, [MARCA_DE_VENTANAS]: [...ventanasDelHistorial(estado).filter((v) => v !== nombre), nombre] }
}

/** Para cambiar la dirección (el filtro) con una ventana abierta: solo la marca, sin lo de Next (así Next lee la
 *  dirección nueva y pone lo suyo). Sin ventanas, null, como antes. Pura. */
export function soloLaMarca(estado: unknown): Record<string, unknown> | null {
  const v = ventanasDelHistorial(estado)
  return v.length ? { [MARCA_DE_VENTANAS]: v } : null
}

/** Después de un «atrás»: qué ventanas abiertas se cierran (las que no están en el paso al que se volvió) y cuáles
 *  avisan que hay que esperar (las que están subiendo o bajando algo: esas no se cierran). Pura. */
export function alVolverAtras(abiertas: readonly string[], estado: unknown, trabajando: ReadonlySet<string>): { cerrar: string[]; avisar: string[] } {
  const siguen = new Set(ventanasDelHistorial(estado))
  const fuera = abiertas.filter((v) => !siguen.has(v))
  return { cerrar: fuera.filter((v) => !trabajando.has(v)), avisar: fuera.filter((v) => trabajando.has(v)) }
}

/** Al cerrar la ventana `nombre` con la X, Escape o «Listo»: si el paso de arriba es el suyo, hay que volverlo (si no,
 *  «atrás» después no haría nada). Pura. */
export function hayQueVolverAlCerrar(estado: unknown, nombre: string): boolean {
  const v = ventanasDelHistorial(estado)
  return v.length > 0 && v[v.length - 1] === nombre
}

/** Si la dirección que dejó la ventana (con el filtro que se cambió adentro) hay que volver a ponerla después del
 *  «atrás» que la cerró: misma herramienta y otra búsqueda. Si «atrás» llevó a otra herramienta, no se toca. Pura. */
export function direccionParaVolver(laDeLaVentana: string, laDeAhora: string): string | null {
  const ruta = (x: string) => x.split(/[?#]/)[0]
  return ruta(laDeLaVentana) === ruta(laDeAhora) && laDeLaVentana !== laDeAhora ? laDeLaVentana : null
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
