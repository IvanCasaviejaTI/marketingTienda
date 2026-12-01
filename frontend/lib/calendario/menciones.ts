/**
 * Responder y mencionar con @ en los comentarios de la tarjeta (01/12/2026).
 * Ivan: «la parte de las tarjetas le falta la opción de poder responder a los
 * comentarios y eso arrobe a la persona respondida, y la opción de poder
 * arrobar también debe de estar».
 *
 * Cómo anda, en corto:
 *  - Al escribir «@» se abre una lista con las personas que pueden ver la
 *    tarjeta (la arma el servidor: GET /calendario/tareas/{id}/mencionables,
 *    y a una agencia nunca le ofrece gente de otra agencia). Se filtra al
 *    seguir escribiendo; elegir una deja «@Nombre Apellido » en el texto.
 *  - El texto queda como se escribió. Aparte viajan los ids de los
 *    mencionados (`mencionesDelTexto`), y el servidor los vuelve a controlar
 *    uno por uno: la pantalla no decide a quién se avisa.
 *  - «Responder» arranca el campo con la mención de quien escribió ese
 *    comentario, y el comentario nuevo lleva a qué responde.
 *  - Al mostrar, las menciones van resaltadas (`partesConMenciones`).
 *
 * Todo puro y sin imports: se prueba solo (menciones.test.ts).
 */

/** Alguien a quien se puede mencionar, como lo manda el servidor. `empresa`:
 *  de qué agencia es una cuenta externa (solo se la manda al equipo). */
export type Mencionable = { id: number; nombre: string; empresa?: string | null }

/** Una mención que se está escribiendo: dónde está la @ y lo que va después
 *  hasta el cursor (sin la @). */
export type MencionEnCurso = { desde: number; consulta: string }

/** Lo que puede ir justo antes de la @: el principio, un espacio o una
 *  apertura. Así «ivan@tienda.com.uy» no abre la lista ni es una mención. */
const ANTES_DE_LA_ARROBA = /[\s([{¿¡"'«]/
/** Lo que no puede seguir al nombre: otra letra o un número («@Ana» no está
 *  en «@Anabel»). Letras del castellano y del portugués: la pantalla compila
 *  para ES2017, sin \p{L}. */
const LETRA = /[0-9A-Za-zÀ-ÖØ-öø-ÿ]/
/** Hasta dónde se mira para atrás buscando la @: un nombre y un apellido largos. */
const LARGO_DE_LA_CONSULTA = 40

/** Para comparar sin mayúsculas ni tildes: «Lucía» y «lucia» son lo mismo. */
export function normalizar(texto: string): string {
  return texto.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('es')
}

/**
 * Si el cursor está escribiendo una mención: la @ más cercana para atrás,
 * en el mismo renglón, que esté al principio o después de un espacio, y lo
 * escrito desde ahí (puede tener un espacio: «@Lucía Pé»). Null si no: sin @,
 * una @ de un mail, «@ » suelto, dos espacios seguidos o demasiado largo.
 */
export function mencionEnCurso(texto: string, cursor: number): MencionEnCurso | null {
  const hasta = Math.max(0, Math.min(cursor, texto.length))
  const tope = Math.max(0, hasta - LARGO_DE_LA_CONSULTA - 1)
  for (let i = hasta - 1; i >= tope; i--) {
    const c = texto[i]
    if (c === '\n') return null
    if (c !== '@') continue
    if (i > 0 && !ANTES_DE_LA_ARROBA.test(texto[i - 1])) return null
    const consulta = texto.slice(i + 1, hasta)
    if (/^\s/.test(consulta) || /\s\s/.test(consulta)) return null
    return { desde: i, consulta }
  }
  return null
}

/**
 * Las personas que coinciden con lo escrito después de la @, sin mirar
 * tildes ni mayúsculas: primero las que empiezan así, después las que tienen
 * una palabra que empieza así («@pér» → «Lucía Pérez») o son de esa agencia
 * («@publicis»). Sin nada escrito, las primeras de la lista. Como mucho `tope`.
 */
export function filtrarMencionables(lista: readonly Mencionable[], consulta: string, tope = 8): Mencionable[] {
  const q = normalizar(consulta)
  if (!q) return lista.slice(0, tope)
  const alPrincipio: Mencionable[] = []
  const enUnaPalabra: Mencionable[] = []
  for (const p of lista) {
    const nombre = normalizar(p.nombre)
    if (nombre.startsWith(q)) { alPrincipio.push(p); continue }
    const palabras = (texto: string) => texto.split(/\s+/).map((_, i, todas) => todas.slice(i).join(' '))
    const empresa = normalizar(p.empresa ?? '')
    if (palabras(nombre).some(w => w.startsWith(q)) || (empresa && palabras(empresa).some(w => w.startsWith(q)))) {
      enUnaPalabra.push(p)
    }
  }
  return [...alPrincipio, ...enUnaPalabra].slice(0, tope)
}

/**
 * Elegir a alguien de la lista: lo escrito desde la @ hasta el cursor queda
 * como «@Nombre Apellido » (con un espacio para seguir escribiendo; si ya
 * había uno, no se duplica). Devuelve el texto nuevo y dónde queda el cursor.
 */
export function insertarMencion(texto: string, mencion: MencionEnCurso, cursor: number, nombre: string): { texto: string; cursor: number } {
  const antes = texto.slice(0, mencion.desde)
  const despues = texto.slice(Math.max(cursor, mencion.desde))
  const espacio = /^\s/.test(despues) ? '' : ' '
  const insertado = `@${nombre}${espacio}`
  return { texto: `${antes}${insertado}${despues}`, cursor: antes.length + insertado.length + (espacio ? 0 : 1) }
}

/** Dónde hay una mención de alguno de esos nombres en el texto: «@Nombre»
 *  después del principio, un espacio o una apertura, sin otra letra pegada
 *  al final. Si dos nombres empiezan igual («Ana» y «Ana Pérez»), el más
 *  largo. Sin mirar mayúsculas. */
function buscarMenciones(texto: string, nombres: readonly string[]): { desde: number; hasta: number; nombre: string }[] {
  const lista = [...new Set(nombres.map(n => n.trim()).filter(Boolean))].sort((a, b) => b.length - a.length)
  const encontradas: { desde: number; hasta: number; nombre: string }[] = []
  if (lista.length === 0) return encontradas
  const plano = texto.toLocaleLowerCase('es')
  // toLocaleLowerCase puede cambiar el largo (la İ turca): ahí se compara tal cual.
  const mismoLargo = plano.length === texto.length
  for (let i = 0; i < texto.length; i++) {
    if (texto[i] !== '@' || (i > 0 && !ANTES_DE_LA_ARROBA.test(texto[i - 1]))) continue
    const nombre = lista.find(n => {
      const buscado = mismoLargo ? n.toLocaleLowerCase('es') : n
      if (buscado.length !== n.length) return false
      const fin = i + 1 + n.length
      return (mismoLargo ? plano : texto).startsWith(buscado, i + 1) && (fin >= texto.length || !LETRA.test(texto[fin]))
    })
    if (nombre) {
      encontradas.push({ desde: i, hasta: i + 1 + nombre.length, nombre })
      i += nombre.length
    }
  }
  return encontradas
}

/**
 * Los ids de las personas mencionadas en el texto, en orden y sin repetir:
 * las de la lista cuyo «@Nombre» sigue escrito (si se borró antes de
 * mandar, no). Si dos personas se llaman igual, solo la que se eligió de la
 * lista (`elegidos`); si no se eligió ninguna, ninguna: no se adivina.
 */
export function mencionesDelTexto(texto: string, lista: readonly Mencionable[], elegidos: readonly number[] = []): number[] {
  const porNombre = new Map<string, Mencionable[]>()
  for (const p of lista) {
    const clave = p.nombre.trim().toLocaleLowerCase('es')
    if (!clave) continue
    porNombre.set(clave, [...(porNombre.get(clave) ?? []), p])
  }
  const ids: number[] = []
  for (const m of buscarMenciones(texto, lista.map(p => p.nombre))) {
    const mismos = porNombre.get(m.nombre.trim().toLocaleLowerCase('es')) ?? []
    const cuales = mismos.length === 1 ? mismos : mismos.filter(p => elegidos.includes(p.id))
    for (const p of cuales) if (!ids.includes(p.id)) ids.push(p.id)
  }
  return ids
}

/** Un pedazo del comentario: texto común o una mención (para resaltarla). */
export type Parte = { texto: string; mencion: boolean }

/**
 * El comentario en pedazos, con las menciones aparte para resaltarlas.
 * `nombres`: los de las personas que el servidor dio por mencionadas en ese
 * comentario (una «@Valentina» escrita a mano que no es nadie de la tarjeta
 * queda como texto común).
 */
export function partesConMenciones(texto: string, nombres: readonly string[]): Parte[] {
  const partes: Parte[] = []
  let desde = 0
  for (const m of buscarMenciones(texto, nombres)) {
    if (m.desde > desde) partes.push({ texto: texto.slice(desde, m.desde), mencion: false })
    partes.push({ texto: texto.slice(m.desde, m.hasta), mencion: true })
    desde = m.hasta
  }
  if (desde < texto.length || partes.length === 0) partes.push({ texto: texto.slice(desde), mencion: false })
  return partes
}

/**
 * Con qué arranca el campo al tocar «Responder»: la mención de quien
 * escribió el comentario («@Lucía Pérez »), al principio de lo que ya
 * hubiera escrito. Si ya estaba mencionada, el texto queda como está. Sin
 * nombre (alguien del equipo que una agencia no ve con nombre), sin mención:
 * igual le llega que le respondieron.
 */
export function textoAlResponder(textoActual: string, nombre: string | null | undefined): string {
  const n = (nombre ?? '').trim()
  if (!n) return textoActual
  if (buscarMenciones(textoActual, [n]).length > 0) return textoActual
  const resto = textoActual.replace(/^\s+/, '')
  return `@${n} ${resto}`
}

/** Lo que se ve del comentario al que se responde: el texto en un renglón,
 *  cortado con «…». */
export function citaCorta(texto: string, tope = 90): string {
  const plano = texto.split(/\s+/).filter(Boolean).join(' ')
  return plano.length <= tope ? plano : `${plano.slice(0, tope - 1).trimEnd()}…`
}
