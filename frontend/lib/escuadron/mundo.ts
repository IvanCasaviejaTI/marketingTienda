/**
 * El mundo de la oficina: dónde está cada uno según lo que decidió (15/12/2026).
 *
 * Lo decide el servidor (backend/app/services/escuadron_mundo.py): cada uno,
 * cuando no trabaja, elige qué hacer según lo que necesita y su manera de ser,
 * con el horario de verdad (almuerzo de 13 a 14, duermen de 23 a 7). Manda,
 * de cada uno, lo que hace ahora (con de dónde viene) y lo que viene en los
 * próximos minutos. Acá solo se dibuja: dónde queda cada rincón y el camino
 * por los pasillos para ir de uno a otro. Los nombres de los rincones son los
 * mismos que en el servidor (una prueba de allá los mira acá).
 */
import { ALTO_CABEZA } from './arte'
import { VELOCIDAD, escritorioDe, type Direccion, type Lugar, type Pose } from './escena'

/** Lo que hace desde un momento: dónde, cómo, con quién y de dónde viene. */
export type PasoDelMundo = { desde: string; rincon: string; actividad: string; con?: string; viene_de?: string }
/** Lo que manda el servidor de cada uno. `que`: lo que hace, en palabras (para la lista). */
export type MundoDe = { pasos: PasoDelMundo[]; que?: string }

/** Un punto del camino: dónde pisa (x del borde izquierdo, y del piso). */
export type Punto = readonly [number, number]

/** El alto de alguien parado (para pasar de los pies a la cabeza). */
const ALTO_PARADO = ALTO_CABEZA + 6 + 5

/**
 * Un rincón: dónde queda (x e y de la cabeza, como en Lugar), cómo está ahí y
 * cómo se sale al pasillo (`acceso`: de su lugar al pasillo, el último punto
 * sobre un pasillo). Sentado, el camino arranca en el primer punto del acceso.
 */
export type Espacio = {
  x: number
  y: number
  pose: Pose
  sentado: boolean
  mira?: Direccion
  acceso: readonly Punto[]
}

// Los pasillos: el de atrás (junto a la pared), el del medio de los
// escritorios, el de adelante del sillón y el de abajo; los une el de x 200.
export const PASILLOS = { atras: 68, escritorios: 112, sillon: 146, abajo: 196, medio: 200 } as const

const sentado = (x: number, y: number, acceso: Punto[], pose: Pose = 'sentado'): Espacio => ({
  x, y, pose, sentado: true, acceso,
})
const parado = (pies: Punto, acceso: Punto[], pose: Pose = 'parado', mira?: Direccion): Espacio => ({
  x: pies[0], y: pies[1] - ALTO_PARADO, pose, sentado: false, mira, acceso,
})

const FIJOS: Record<string, Espacio> = {
  // Donde descansan (los mismos lugares que PARA_DESCANSAR de escena.ts).
  puf_azul: sentado(326, 168, [[326, 196]]),
  puf_naranja: sentado(228, 160, [[228, 196]]),
  almohadon: sentado(273, 166, [[273, 196]]),
  sillon_izq: sentado(280, 108, [[280, 146]]),
  sillon_medio: sentado(296, 108, [[296, 146]]),
  sillon_der: sentado(312, 108, [[312, 146]]),
  cartas_1: sentado(226, 90, [[226, 100], [200, 100]], 'mesa'),
  cartas_2: sentado(242, 90, [[242, 100], [242, 86], [200, 86]], 'mesa'),
  // De pie.
  cafetera: parado([318, 86], [[318, 68]]),
  cafetera_2: parado([296, 86], [[296, 68]]),
  biblioteca_1: parado([218, 83], [[218, 68]], 'espalda'),
  biblioteca_2: parado([234, 83], [[234, 68]], 'espalda'),
  pizarron_1: parado([258, 70], [[258, 68]], 'espalda'),
  pizarron_2: parado([280, 70], [[280, 68]], 'espalda'),
  ventana_1: parado([34, 52], [[34, 68]], 'espalda'),
  ventana_2: parado([160, 52], [[160, 68]], 'espalda'),
  // Para charlar de pie, mirándose.
  charla_1: parado([206, 140], [[206, 146]], 'caminando', 'der'),
  charla_2: parado([224, 140], [[224, 146]], 'caminando', 'izq'),
  charla_3: parado([52, 182], [[52, 196]], 'caminando', 'der'),
  charla_4: parado([70, 182], [[70, 196]], 'caminando', 'izq'),
}

/** El orden del Escuadrón (el de los escritorios). */
export const ORDEN = ['sofia', 'martina', 'lucia', 'tomas', 'bruno', 'ramiro', 'clara', 'valentina'] as const

/** Su escritorio (sentado atrás) y los dos lugares para ir a ver lo que dejó (parados adelante). */
function deLosEscritorios(): Record<string, Espacio> {
  const espacios: Record<string, Espacio> = {}
  ORDEN.forEach((clave, i) => {
    const e = escritorioDe(i)
    const arriba = i < 4
    const atras: Punto = [e.x + 14, arriba ? PASILLOS.atras : PASILLOS.escritorios]
    espacios[`escritorio_${i}`] = { x: e.x + 14, y: e.y - 32, pose: 'escritorio', sentado: true, acceso: [atras] }
    const pies = arriba ? PASILLOS.escritorios : 172
    for (const [n, dx] of [[1, 6], [2, 22]] as const) {
      const lugar: Punto = [e.x + dx, pies]
      espacios[`visita_${clave}_${n}`] = parado(lugar, arriba ? [] : [[e.x + dx, PASILLOS.abajo]], 'espalda')
    }
  })
  return espacios
}

export const ESPACIOS: Readonly<Record<string, Espacio>> = { ...FIJOS, ...deLosEscritorios() }

// ── Los caminos ──────────────────────────────────────────────────────────────

/** Los pies de alguien parado en ese rincón (o el arranque del camino, si está sentado). */
export function piesEn(espacio: Espacio): Punto {
  return espacio.sentado ? espacio.acceso[0] ?? [espacio.x, espacio.y + ALTO_PARADO] : [espacio.x, espacio.y + ALTO_PARADO]
}

/** De su lugar al pasillo, con los pies de donde está primero. */
function salida(espacio: Espacio): Punto[] {
  const pies = piesEn(espacio)
  const resto = espacio.sentado ? espacio.acceso.slice(1) : espacio.acceso
  return [pies, ...resto]
}

/**
 * El camino de un rincón a otro: de su lugar al pasillo, por los pasillos
 * (si hace falta, por el del medio) y del pasillo al otro lugar. Todos los
 * tramos son derechos (horizontales o verticales). Pura.
 */
export function camino(desde: Espacio, hasta: Espacio): Punto[] {
  if (desde === hasta) return [piesEn(desde)]
  const ida = salida(desde)
  const vuelta = salida(hasta).reverse()
  const a = ida[ida.length - 1]
  const b = vuelta[0]
  // En el mismo pasillo, derecho; si no, por el del medio (que cruza todos).
  const medio: Punto[] = a[1] === b[1] ? [] : [[PASILLOS.medio, a[1]], [PASILLOS.medio, b[1]]]
  const todos = [...ida, ...medio, ...vuelta]
  // Sin puntos repetidos seguidos.
  return todos.filter((p, i) => i === 0 || p[0] !== todos[i - 1][0] || p[1] !== todos[i - 1][1])
}

/** Lo que mide un camino, en pixeles. */
export function largo(pasos: readonly Punto[]): number {
  let total = 0
  for (let i = 1; i < pasos.length; i++) total += Math.abs(pasos[i][0] - pasos[i - 1][0]) + Math.abs(pasos[i][1] - pasos[i - 1][1])
  return total
}

/** Dónde pisa y para dónde mira, a `d` pixeles de la salida. */
function enElCamino(pasos: readonly Punto[], d: number): { x: number; y: number; mira: Direccion } {
  for (let i = 1; i < pasos.length; i++) {
    const [x0, y0] = pasos[i - 1]
    const [x1, y1] = pasos[i]
    const tramo = Math.abs(x1 - x0) + Math.abs(y1 - y0)
    if (d <= tramo || i === pasos.length - 1) {
      const f = tramo ? Math.min(1, d / tramo) : 1
      const mira: Direccion = x1 > x0 ? 'der' : x1 < x0 ? 'izq' : y1 < y0 ? 'arriba' : 'abajo'
      return { x: Math.round(x0 + (x1 - x0) * f), y: Math.round(y0 + (y1 - y0) * f), mira }
    }
    d -= tramo
  }
  return { x: pasos[0][0], y: pasos[0][1], mira: 'abajo' }
}

// ── Lo que se dibuja ─────────────────────────────────────────────────────────

/** Cómo queda en su rincón haciendo eso. */
function quieto(clave: string, rincon: string, espacio: Espacio, actividad: string, con: string): Lugar {
  const base = { clave, x: espacio.x, y: espacio.y, rincon, con: con || undefined }
  switch (actividad) {
    case 'libro':
    case 'pizarron':
      return { ...base, pose: 'espalda', actividad: 'mirando', brazoArriba: true }
    case 'mirando':
    case 'visita':
      return { ...base, pose: 'espalda', actividad: 'mirando' }
    case 'charlando':
      return { ...base, pose: espacio.pose, mira: espacio.mira, paso: 0, actividad: 'charlando' }
    case 'leyendo': case 'celular': case 'durmiendo': case 'cafe': case 'jugando': case 'comiendo': case 'mate':
      return { ...base, pose: espacio.pose, actividad }
    default:
      return { ...base, pose: espacio.pose, actividad: espacio.sentado ? 'leyendo' : 'cafe' }
  }
}

/** El paso que vale en ese momento (el último que ya empezó) y el anterior. */
function pasoDe(mundo: MundoDe, reloj: number): { paso: PasoDelMundo; desde: number } | null {
  let elegido: { paso: PasoDelMundo; desde: number } | null = null
  for (const paso of mundo.pasos) {
    const desde = Date.parse(paso.desde)
    if (Number.isNaN(desde) || desde > reloj) continue
    if (!elegido || desde >= elegido.desde) elegido = { paso, desde }
  }
  return elegido
}

/**
 * Dónde está cada uno en ese momento (`reloj`: milisegundos, la hora del
 * servidor): lo que decidió, caminando si recién salió para allá. Lo que
 * dice el servidor que es «trabajo» es el lugar que le da `ubicados` (su
 * escritorio o donde busca). Sin el mundo de alguien (o si el servidor no
 * lo mandó), queda donde lo puso `ubicados`. Con `caminar` en falso (la
 * persona prefiere menos movimiento), aparece directamente donde va. Pura.
 */
export function enElMundo(
  ubicados: Readonly<Record<string, Lugar>>, mundos: Readonly<Record<string, MundoDe | null | undefined>>, reloj: number,
  caminar = true,
): Record<string, Lugar> {
  const ahora: Record<string, Lugar> = {}
  for (const [clave, ubicado] of Object.entries(ubicados)) {
    const mundo = mundos[clave]
    const vale = mundo ? pasoDe(mundo, reloj) : null
    if (!vale) {
      ahora[clave] = ubicado
      continue
    }
    const { paso, desde } = vale
    const espacioDe = (rincon: string): Espacio | undefined => (rincon === 'trabajo' ? ESPACIOS[ubicado.rincon] : ESPACIOS[rincon])
    const destino = espacioDe(paso.rincon)
    const llegado: Lugar | null = paso.rincon === 'trabajo'
      ? ubicado
      : destino ? quieto(clave, paso.rincon, destino, paso.actividad, paso.con ?? '') : null
    if (!destino || !llegado) {
      ahora[clave] = ubicado
      continue
    }
    const origen = paso.viene_de && paso.viene_de !== paso.rincon ? espacioDe(paso.viene_de) : undefined
    if (caminar && origen && origen !== destino) {
      const pasos = camino(origen, destino)
      const d = ((reloj - desde) / 1000) * VELOCIDAD
      if (d < largo(pasos)) {
        const p = enElCamino(pasos, d)
        ahora[clave] = {
          clave, x: p.x, y: p.y - ALTO_PARADO, pose: 'caminando', actividad: 'caminando', rincon: 'paseo',
          mira: p.mira, paso: Math.floor(d / 4) % 4,
          lleva: paso.viene_de === 'cafetera' || paso.viene_de === 'cafetera_2' ? 'taza' : undefined,
        }
        continue
      }
    }
    ahora[clave] = llegado
  }
  return ahora
}

/** Lo que está haciendo, en palabras, de los que no trabajan (para la lista). */
export function queHace(mundo: MundoDe | null | undefined): string {
  return (mundo?.que ?? '').trim()
}
