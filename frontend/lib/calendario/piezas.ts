// ---------------------------------------------------------------------------
// Las piezas del pedido que faltan en una entrega (21/11/2026).
//
// Ivan: "la IA a veces encuentra un problema y a veces no. Si yo pido 4
// banners y me pasan uno, puede ser que lo primero que estén haciendo sea
// pasarme un KV para que yo apruebe, pero cuando son todos los banners ahí es
// donde tiene que analizar y decir 'che, pará, acá faltan también los banners
// X o Y'. Y quizás estaría bueno que le des el espacio a la agencia ahí de
// escribir por qué no los manda."
//
// Que falte una pieza lo dice la plataforma sola, sin la IA, y siempre igual:
// el servidor manda lo pedido, una pieza por medida (tarea.piezas, ver
// piezas_del_pedido en backend/app/services/tipos_de_tarea.py), y acá se lo
// compara con las medidas ORIGINALES de lo que se entrega: las imágenes
// sueltas (antes de achicarlas a 1600) y las del ZIP, todas, también las que
// no entran en las 4 de la ronda (su tamaño se lee del encabezado, sin abrir
// la imagen entera: medidasDeImagen). Las páginas de un PDF no cuentan.
//
// Si falta algo, el formulario de entrega lo avisa antes de mandar (con lo
// que vea la IA, si vio algo) y deja escribir por qué; lo que falta y el
// porqué viajan con la ronda y los ven quien aprueba y la agencia. Cómo se
// muestra, abajo (los chips, desde el 21/11/2026).
//
// Este archivo es puro (sin React ni '@/') a propósito: se prueba con
// piezas.test.ts.
// ---------------------------------------------------------------------------

/** Una pieza del pedido. `proporcion`: de esa pieza importa solo la
 *  proporción (redes: 4:5), y `ancho`/`alto` son esa proporción. */
export type Pieza = { nombre: string; ancho: number; alto: number; proporcion: boolean }

/** El tamaño de una imagen, en px. */
export type Medidas = { ancho: number; alto: number }

/** Cuánto puede variar la proporción de una imagen para cubrir una pieza: 2 %. */
export const TOLERANCIA_PROPORCION = 0.02

/** «Header (mobile) 640×260»; las de proporción, solo el nombre: «Redes 4:5». */
export function textoDePieza(p: Pieza): string {
  return p.proporcion ? p.nombre : `${p.nombre} ${p.ancho}×${p.alto}`
}

/** Si una imagen sirve para esa pieza: la misma proporción (±2 %) y no más
 *  chica que la medida pedida (una @2x vale). De las de proporción, solo la
 *  proporción. Pura. */
export function cubre(imagen: Medidas, pieza: Pieza): boolean {
  if (!(imagen.ancho > 0 && imagen.alto > 0 && pieza.ancho > 0 && pieza.alto > 0)) return false
  const relacion = (imagen.ancho / imagen.alto) / (pieza.ancho / pieza.alto)
  if (Math.abs(relacion - 1) > TOLERANCIA_PROPORCION) return false
  return pieza.proporcion || (imagen.ancho >= pieza.ancho && imagen.alto >= pieza.alto)
}

/** Cuánto puede diferir, de ancho y de alto, una imagen que mide exacto lo
 *  pedido: 2 px. */
export const TOLERANCIA_EXACTA = 2

/** Si una imagen mide exacto lo que pide la pieza (±2 px de ancho y de alto).
 *  De las de proporción no hay medida exacta. Sirve para repartir las
 *  imágenes (`piezasQueFaltan`), entre las que cubren la pieza. Pura. */
export function esExacta(imagen: Medidas, pieza: Pieza): boolean {
  return !pieza.proporcion
    && Math.abs(imagen.ancho - pieza.ancho) <= TOLERANCIA_EXACTA
    && Math.abs(imagen.alto - pieza.alto) <= TOLERANCIA_EXACTA
}

/** Una arista de la red del reparto: a dónde va, si queda lugar (0 o 1), lo
 *  que cuesta y dónde está la de vuelta en el nodo de destino. */
type Arista = { a: number; lugar: number; costo: number; vuelta: number }

/**
 * Qué pieza le toca a cada imagen en el reparto (su lugar en `piezas`, o
 * null): el mismo con el que se dice qué falta (ver `piezasQueFaltan`, abajo,
 * que explica el orden de preferencias). Paso por paso igual que su espejo del
 * servidor (asignar_piezas en backend/app/services/piezas.py): desde el
 * 02/12/2026 con esto se le pone nombre a cada archivo que sube la agencia
 * (nombres.ts), y la pantalla y el servidor tienen que dar lo mismo.
 *
 * `elegidas` (imagen -> pieza) es lo que eligió la persona en «¿Qué pieza
 * es?»: se fija primero, solo si la imagen cubre esa pieza y nadie la tomó
 * antes (en el orden de las imágenes); el resto se reparte como siempre. Una
 * imagen sin medir (null) no cubre nada. Pura.
 */
export function asignarPiezas(
  piezas: readonly Pieza[], imagenes: readonly (Medidas | null)[], elegidas?: ReadonlyMap<number, number>,
): (number | null)[] {
  const asignadas: (number | null)[] = imagenes.map(() => null)
  const tomadas = new Set<number>()
  for (const [i, p] of [...(elegidas ?? new Map<number, number>())].sort((a, b) => a[0] - b[0])) {
    const imagen = imagenes[i]
    if (i >= 0 && i < imagenes.length && p >= 0 && p < piezas.length && !tomadas.has(p) && imagen && cubre(imagen, piezas[p])) {
      asignadas[i] = p
      tomadas.add(p)
    }
  }
  const libres = piezas.map((_, p) => p).filter(p => !tomadas.has(p))
  const sueltas = imagenes.map((_, i) => i).filter(i => asignadas[i] == null)
  const reparto = repartir(libres.map(p => piezas[p]), sueltas.map(i => imagenes[i]))
  sueltas.forEach((i, j) => { const r = reparto[j]; if (r != null) asignadas[i] = libres[r] })
  return asignadas
}

/**
 * Las piezas que puede ser una imagen (su lugar en `piezas`), en el orden del
 * pedido: si mide exacto alguna (±2 px), solo esas; si no, todas las que
 * cubre. Con dos o más, la imagen es ambigua y la persona elige («¿Qué pieza
 * es?», 02/12/2026): pasa seguido, porque Header, Slider y Bases y condiciones
 * miden los tres 640×260 en mobile, y Foto receta y Foto producto, 1200×900.
 * Una de 412×157 no lo es: cubre el Carrito, pero mide exacto el Checkout.
 * Como candidatas en backend/app/services/piezas.py. Pura.
 */
export function candidatas(imagen: Medidas | null, piezas: readonly Pieza[]): number[] {
  if (!imagen) return []
  const cubiertas = piezas.map((_, p) => p).filter(p => cubre(imagen, piezas[p]))
  const exactas = cubiertas.filter(p => esExacta(imagen, piezas[p]))
  return exactas.length > 0 ? exactas : cubiertas
}

/**
 * Las piezas del pedido que no cubre ninguna imagen, en el orden del pedido.
 * Cada imagen cubre una sola pieza: dos piezas iguales (Foto receta y Foto
 * producto, las dos de 1200×900) piden dos imágenes. De todos los repartos
 * posibles se queda con este, en este orden:
 *
 * 1. El que cubre más piezas: una imagen grande que sirve para dos se deja
 *    para la que la otra imagen no alcanza.
 * 2. Entre los que cubren las mismas, el que tiene más piezas con su medida
 *    exacta (±2 px, `esExacta`). Desde el 21/11/2026: en la prueba de la
 *    entrega de Publicis, un checkout de 412×157 se lo quedaba el Carrito
 *    (368×140, casi la misma proporción y más arriba en el pedido), y el
 *    aviso decía que faltaba el Checkout.
 * 3. Si aun así empatan, se la queda la que está más arriba en el pedido.
 *
 * Es un reparto de costo mínimo (un flujo, con el camino más barato cada
 * vez): la fuente da una a cada pieza, cada pieza pasa a una imagen que la
 * cubre y cada imagen, al sumidero. Lo que vale una pieza cubierta, en
 * negativo: si es exacta, más que todas las preferencias por el orden
 * juntas; y la de más arriba, un poco más. Son pocas (una tarjeta pide unas
 * decenas de medidas como mucho, y un ZIP trae unas decenas de imágenes):
 * cada camino se busca con Bellman-Ford, que acepta los costos negativos.
 * Desde el 02/12/2026 el reparto está en `asignarPiezas` (dice además qué
 * pieza es cada imagen): falta la pieza que no le tocó a ninguna. Pura.
 */
export function piezasQueFaltan(piezas: readonly Pieza[], imagenes: readonly Medidas[]): Pieza[] {
  const usadas = new Set(asignarPiezas(piezas, imagenes).filter((p): p is number => p != null))
  return piezas.filter((_, p) => !usadas.has(p))
}

/** El reparto de costo mínimo (ver `piezasQueFaltan`): la pieza que le toca a
 *  cada imagen, o null. */
function repartir(piezas: readonly Pieza[], imagenes: readonly (Medidas | null)[]): (number | null)[] {
  const n = piezas.length
  // Los nodos: 0 es la fuente; de 1 a n, las piezas; de n+1 a n+m, las
  // imágenes; el último, el sumidero.
  const fuente = 0
  const sumidero = n + imagenes.length + 1
  const red: Arista[][] = Array.from({ length: sumidero + 1 }, () => [])
  const unir = (de: number, a: number, costo: number) => {
    red[de].push({ a, lugar: 1, costo, vuelta: red[a].length })
    red[a].push({ a: de, lugar: 0, costo: -costo, vuelta: red[de].length - 1 })
  }
  // Una exacta vale más que n + (n-1) + … + 1: la suma de las preferencias por el orden.
  const exacta = (n * (n + 1)) / 2 + 1
  piezas.forEach((pieza, p) => {
    unir(fuente, 1 + p, 0)
    imagenes.forEach((imagen, i) => {
      if (imagen && cubre(imagen, pieza)) unir(1 + p, 1 + n + i, -((esExacta(imagen, pieza) ? exacta : 0) + (n - p)))
    })
  })
  imagenes.forEach((_, i) => unir(1 + n + i, sumidero, 0))

  // Mientras haya un camino de la fuente al sumidero, por el más barato: cada
  // vuelta cubre una pieza más (y puede pasarle su imagen a otra).
  for (;;) {
    const costo = red.map(() => Infinity)
    const llegaDe: ([number, number] | null)[] = red.map(() => null)
    costo[fuente] = 0
    for (let vuelta = 0, cambio = true; cambio && vuelta < red.length; vuelta++) {
      cambio = false
      red.forEach((aristas, u) => {
        if (costo[u] === Infinity) return
        aristas.forEach((e, k) => {
          if (e.lugar > 0 && costo[u] + e.costo < costo[e.a]) {
            costo[e.a] = costo[u] + e.costo
            llegaDe[e.a] = [u, k]
            cambio = true
          }
        })
      })
    }
    if (costo[sumidero] === Infinity) break
    for (let v = sumidero; v !== fuente;) {
      const [u, k] = llegaDe[v] as [number, number]
      const e = red[u][k]
      e.lugar -= 1
      red[v][e.vuelta].lugar += 1
      v = u
    }
  }
  // De cada pieza, la arista a una imagen que se usó (quedó sin lugar).
  const asignadas: (number | null)[] = imagenes.map(() => null)
  for (let p = 0; p < n; p++) {
    for (const e of red[1 + p]) {
      if (e.a > n && e.a <= n + imagenes.length && e.lugar === 0) asignadas[e.a - 1 - n] = p
    }
  }
  return asignadas
}

/**
 * Lo que falta en una entrega, si se puede saber. `imagenes`: las medidas de
 * todo lo que se entrega, null en una que no se pudo medir; null entero si
 * no se puede saber qué hay (un ZIP que acá no se lee). Sin piezas en el
 * pedido, sin imágenes (solo un link, o un ZIP con solo PDF) o con alguna
 * sin medir no se puede saber, y da null: la plataforma avisa solo lo que
 * puede ver, para no decir que falta algo que capaz está, y tampoco dice que
 * está todo. La lista vacía es otra cosa: se midió y no falta ninguna.
 *
 * Las dos cosas eran la lista vacía (H-035 de la auditoría del 25/11/2026):
 * al revisar, un ZIP con el folleto en PDF, sin medir, decía «Ya están todas
 * las piezas del pedido» con el carrito sin venir. Pura.
 */
export function faltanEnLaEntrega(
  piezas: readonly Pieza[] | null | undefined, imagenes: readonly (Medidas | null)[] | null,
): Pieza[] | null {
  if (!piezas?.length || !imagenes?.length || imagenes.some(m => m == null)) return null
  return piezasQueFaltan(piezas, imagenes as Medidas[])
}

// ---------------------------------------------------------------------------
// Cómo se muestra (21/11/2026)
// ---------------------------------------------------------------------------
// Ivan: "las correcciones de la IA están súper mezcladas, no tiene un formato
// bonito de ver ni nada". Antes, lo que faltaba iba en un renglón con todas
// las piezas seguidas por comas («Faltan estas piezas del pedido: Header
// (web) 1920×416, Slider fila (normal) (mobile) 640×260, …»), que con diez
// piezas era un párrafo y en la ficha se salía de la pantalla. Ahora cada
// pieza es un chip: en el aviso antes de mandar, con el nombre arriba y la
// medida abajo; en la ficha y al revisar, solo el nombre (es lo que viaja con
// la ronda). Si son muchas, se ven las primeras.

/** Cuántas piezas se ven de entrada (Ivan: "si son más de 6, se ven 6 y «Ver
 *  las otras 4»"). */
export const PIEZAS_A_LA_VISTA = 6

/**
 * Las primeras de una lista larga y cuántas quedan para «Ver las otras N».
 * Se corta solo si quedan afuera al menos dos: un botón para mostrar una sola
 * ocupa lo mismo que mostrarla, así que con 7 se ven las 7. Pura.
 */
export function primeras<T>(lista: readonly T[], tope = PIEZAS_A_LA_VISTA): { vistas: T[]; resto: number } {
  if (lista.length <= tope + 1) return { vistas: [...lista], resto: 0 }
  return { vistas: lista.slice(0, tope), resto: lista.length - tope }
}

// ---------------------------------------------------------------------------
// El tamaño de una imagen, del encabezado (JPG, PNG y WebP)
// ---------------------------------------------------------------------------
// Para las imágenes del ZIP que no se abren enteras (las que no entran en las
// 4 de la ronda): alcanza con los primeros bytes. 'faltan-bytes': lo que hay
// se corta antes de llegar al tamaño (hay que leer más); null: no es una
// imagen que se entienda.

const u16be = (b: Uint8Array, i: number) => (b[i] << 8) | b[i + 1]
const u32be = (b: Uint8Array, i: number) => ((b[i] << 24) >>> 0) + (b[i + 1] << 16) + (b[i + 2] << 8) + b[i + 3]
const u16le = (b: Uint8Array, i: number) => b[i] | (b[i + 1] << 8)
const u24le = (b: Uint8Array, i: number) => b[i] | (b[i + 1] << 8) | (b[i + 2] << 16)
const ascii = (b: Uint8Array, i: number, n: number) => String.fromCharCode(...Array.from(b.subarray(i, i + n)))

/** Si los primeros bytes son los de `firma` (lo que hay alcanza para comparar). */
function empiezaCon(b: Uint8Array, firma: readonly number[]): boolean {
  return firma.every((x, i) => i >= b.length || b[i] === x)
}

const FIRMA_PNG = [0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]

/** El ancho y el alto de una imagen JPG, PNG o WebP, leyendo solo su
 *  encabezado. En un JPG se mira además la orientación de la foto (EXIF):
 *  si va de costado, ancho y alto se dan vuelta, como la muestra el
 *  navegador. Pura. */
export function medidasDeImagen(b: Uint8Array): Medidas | 'faltan-bytes' | null {
  if (b.length < 2) return 'faltan-bytes'
  if (b[0] === 0xff && b[1] === 0xd8) return medidasDeJpeg(b)
  if (empiezaCon(b, FIRMA_PNG)) {
    if (b.length < 24) return 'faltan-bytes'
    if (ascii(b, 12, 4) !== 'IHDR') return null
    return medidasValidas(u32be(b, 16), u32be(b, 20))
  }
  if (empiezaCon(b, [0x52, 0x49, 0x46, 0x46])) return medidasDeWebp(b)
  return null
}

function medidasValidas(ancho: number, alto: number): Medidas | null {
  return ancho > 0 && alto > 0 ? { ancho, alto } : null
}

function medidasDeWebp(b: Uint8Array): Medidas | 'faltan-bytes' | null {
  if (b.length < 30) return 'faltan-bytes'
  if (ascii(b, 8, 4) !== 'WEBP') return null
  const trozo = ascii(b, 12, 4)
  if (trozo === 'VP8 ') {
    // Con pérdida: después de la marca 9d 01 2a, 14 bits de ancho y 14 de alto.
    if (b[23] !== 0x9d || b[24] !== 0x01 || b[25] !== 0x2a) return null
    return medidasValidas(u16le(b, 26) & 0x3fff, u16le(b, 28) & 0x3fff)
  }
  if (trozo === 'VP8L') {
    // Sin pérdida: la firma 0x2f y, en 28 bits, ancho-1 y alto-1.
    if (b[20] !== 0x2f) return null
    const bits = (b[21] | (b[22] << 8) | (b[23] << 16) | (b[24] << 24)) >>> 0
    return medidasValidas((bits & 0x3fff) + 1, ((bits >>> 14) & 0x3fff) + 1)
  }
  if (trozo === 'VP8X') {
    // Extendido (con transparencia o animación): el lienzo, ancho-1 y alto-1 en 24 bits.
    return medidasValidas(u24le(b, 24) + 1, u24le(b, 27) + 1)
  }
  return null
}

// Los SOF del JPG (donde está el tamaño): C0 a CF, menos C4 (DHT), C8 y CC (DAC).
const ES_SOF = (m: number) => m >= 0xc0 && m <= 0xcf && m !== 0xc4 && m !== 0xc8 && m !== 0xcc

function medidasDeJpeg(b: Uint8Array): Medidas | 'faltan-bytes' | null {
  let girada = false
  let i = 2
  for (;;) {
    if (i + 4 > b.length) return 'faltan-bytes'
    if (b[i] !== 0xff) return null
    const marca = b[i + 1]
    // Bytes de relleno (0xFF de más) y marcas sin largo.
    if (marca === 0xff) { i += 1; continue }
    if ((marca >= 0xd0 && marca <= 0xd7) || marca === 0x01) { i += 2; continue }
    // Fin de la imagen, o empiezan los datos, sin haber dicho el tamaño.
    if (marca === 0xd9 || marca === 0xda) return null
    const largo = u16be(b, i + 2)
    if (largo < 2) return null
    if (ES_SOF(marca)) {
      if (i + 9 > b.length) return 'faltan-bytes'
      const alto = u16be(b, i + 5)
      const ancho = u16be(b, i + 7)
      return girada ? medidasValidas(alto, ancho) : medidasValidas(ancho, alto)
    }
    if (marca === 0xe1) {
      if (i + 2 + largo > b.length) return 'faltan-bytes'
      girada = vaDeCostado(b.subarray(i + 4, i + 2 + largo)) || girada
    }
    i += 2 + largo
  }
}

/** Si el EXIF de un JPG dice que la foto va de costado (orientación 5 a 8:
 *  el navegador la muestra con el ancho y el alto dados vuelta). */
function vaDeCostado(app1: Uint8Array): boolean {
  if (app1.length < 14 || ascii(app1, 0, 6) !== 'Exif\0\0') return false
  const t = app1.subarray(6)
  const chica = ascii(t, 0, 2) === 'II'
  if (!chica && ascii(t, 0, 2) !== 'MM') return false
  const u16 = (i: number) => (chica ? u16le(t, i) : u16be(t, i))
  const u32 = (i: number) => (chica ? ((t[i] | (t[i + 1] << 8) | (t[i + 2] << 16) | (t[i + 3] << 24)) >>> 0) : u32be(t, i))
  if (u16(2) !== 42) return false
  const ifd = u32(4)
  if (ifd + 2 > t.length) return false
  const n = u16(ifd)
  for (let k = 0; k < n; k++) {
    const e = ifd + 2 + k * 12
    if (e + 12 > t.length) return false
    // 0x0112: la orientación (un SHORT, en los primeros dos bytes del valor).
    if (u16(e) === 0x0112) return u16(e + 8) >= 5 && u16(e + 8) <= 8
  }
  return false
}
