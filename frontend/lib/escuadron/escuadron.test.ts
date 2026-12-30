/**
 * Las pruebas de la oficina del Escuadrón (14/12/2026): el dibujo (las
 * grillas, las letras, dónde está cada uno, a quién se toca) y la
 * conversación (el stream, el historial, los bloques, el saludo, los errores).
 * Sin navegador: `npm run test:escuadron`.
 */
import { Lienzo, LETRAS_QUE_HAY, anchoDe, anchoDelTexto, escribir, rgba, textoPixel, type Grilla, type Paleta, type Rect } from './pintor'
import {
  ALTO_CABEZA, ANCHO_PERSONAJE, ANTEOJOS, AURICULARES, BARBA, BRAZO_ARRIBA, CARA, CARA_DE_COSTADO, CONTORNO, EN_LAS_MANOS, MANO, OJOS_CERRADOS,
  PELO_DE_ESPALDA, PELO_DE_FRENTE, PERSONAJES, PERSONAJE_DE, PIERNAS, PIERNAS_PASO, PIERNAS_SENTADO, TORSO, TORSO_DE_ESPALDA,
  TORSO_DE_ESPALDA_BRAZO_ARRIBA, paletaDe, paletaDeLoQueTiene, shade,
} from './arte'
import {
  ALTO, ANCHO, ARCHIVO, CAFETERA, COLORES_DE_MARGARITA, CUADROS, FUNKO_DE_MARGARITA, MARGARITA_EN, MOSTRADOR, PIZARRA, PRECURSOR, PASEOS, TAZA,
  TECHO, VELOCIDAD, enMovimiento, esDeNoche, esHoraDeAlmorzar, escritorioDe, largoDelCamino, minutosEnMontevideo,
  leTocaHablar, pintarOficina, pintarRetrato, quienEstaEn, ubicar,
  type EnLaOficina, type Lugar,
} from './escena'
import { ESPACIOS, PASILLOS, camino, enElMundo, largo, queHace, type MundoDe } from './mundo'
import {
  DICHOS, MAX_HISTORIAL, MAX_MENSAJE, bloquesDeTexto, dichoDeError, fuentesValidas, historialParaElServidor, leerEventos, leerRespuesta,
  nombreDePila, porQueNoSePuedeHablar, puedeSacarElCartel, saludo, saludoParaPedir, sinElCartel, sinMarkdown,
  type LectorDeBytes, type Mensaje,
} from './chat'
import {
  abreLaBiblioteca, abreLaSalud, enlaceInterno, enlaceSeguro, estadoDelPr, faltan, fechaCorta, haceCuanto, horaCorta, imagenPermitida,
  origenDeLeccion, sitioDe,
} from './archivo'
import { PRECURSORES, mesDicho, periodoDicho, vecesDicho } from './precursores'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}

const CLAVES = ['sofia', 'martina', 'lucia', 'tomas', 'bruno', 'ramiro', 'clara', 'valentina']
const todos = (estado: string): EnLaOficina[] => CLAVES.map(clave => ({ clave, nombre: clave, estado }))
/** Hoy: los siete en pausa descansan y Valentina trabaja. */
const HOY: EnLaOficina[] = CLAVES.map(clave => ({ clave, nombre: clave, estado: clave === 'valentina' ? 'trabajando' : 'descansando' }))
const sentadosDeSiempre = ubicar(HOY)

// ---------------------------------------------------------------------------
console.log('El pintor')
igual('#rrggbb', rgba('#ff8000'), [255, 128, 0, 255])
igual('#rrggbbaa', rgba('#0b123340'), [11, 18, 51, 64])
let tiroColor = false
try { rgba('rojo') } catch { tiroColor = true }
ok('lo que no es un color, tira', tiroColor)

const chico = new Lienzo(4, 3)
chico.punto(1, 1, '#ff0000')
chico.punto(-1, 0, '#ff0000')
chico.punto(4, 0, '#ff0000')
chico.punto(0, 3, '#ff0000')
igual('un punto adentro se pinta', chico.leer(1, 1), [255, 0, 0, 255])
igual('lo de afuera no rompe ni pinta', Array.from(chico.datos).filter((v, i) => i % 4 === 3 && v).length, 1)
chico.punto(1, 1, '#0000ff80')
const mezcla = chico.leer(1, 1)
ok('con alfa, se mezcla', mezcla[0] > 100 && mezcla[0] < 155 && mezcla[2] > 100 && mezcla[2] < 155, JSON.stringify(mezcla))
const espejo = new Lienzo(3, 1)
espejo.sprite(['ab.'], { a: '#ff0000', b: '#00ff00' }, 0, 0, true)
igual('en espejo, al revés', [espejo.leer(0, 0)[3], espejo.leer(1, 0)[1], espejo.leer(2, 0)[0]], [0, 255, 255])

console.log('Las letras')
igual('sin tildes y en mayúsculas', textoPixel('Sofía Ñandú'), 'SOFIA NANDU')
igual('el ancho: cuatro por letra, menos uno', [anchoDelTexto('Ana'), anchoDelTexto('')], [11, 0])
for (const c of ['A', 'Z', '0', '9', '?', '!', '.', '-', ' ']) ok(`hay «${c}»`, LETRAS_QUE_HAY.includes(c))
let letrasBien = true
for (const c of LETRAS_QUE_HAY) {
  const l = new Lienzo(7, 9)
  escribir(l, c, 2, 2, '#000000')
  let afuera = 0
  let adentro = 0
  for (let y = 0; y < 9; y++) for (let x = 0; x < 7; x++) {
    if (!l.leer(x, y)[3]) continue
    if (x >= 2 && x < 5 && y >= 2 && y < 7) adentro++
    else afuera++
  }
  if (afuera || (c !== ' ' && !adentro)) {
    letrasBien = false
    ok(`la «${c}» mide 3×5`, false, `adentro ${adentro}, afuera ${afuera}`)
  }
}
if (letrasBien) ok(`las ${LETRAS_QUE_HAY.length} letras miden 3×5`, true)

// ---------------------------------------------------------------------------
console.log('Los personajes')
igual('los ocho, en el orden del Escuadrón', PERSONAJES.map(p => p.clave), CLAVES)
igual('cada uno se encuentra por su clave', CLAVES.every(c => PERSONAJE_DE[c]?.clave === c), true)
const COLOR = /^#[0-9a-f]{6}([0-9a-f]{2})?$/i
for (const p of PERSONAJES) {
  const malos = Object.entries(paletaDeLoQueTiene(p)).filter(([, c]) => !COLOR.test(c))
  ok(`los colores de ${p.clave} son colores`, malos.length === 0, JSON.stringify(malos))
}
igual('shade oscurece', shade('#808080'), '#606060')

/** Que cada carácter de la grilla tenga color en la paleta (o sea transparente). */
function sinLetrasSueltas(nombre: string, grilla: Grilla, paleta: Paleta, ancho?: number) {
  const sueltas = new Set<string>()
  for (const fila of grilla) for (const c of fila) if (c !== '.' && c !== ' ' && !paleta[c]) sueltas.add(c)
  ok(`${nombre}: cada letra es un color`, sueltas.size === 0, [...sueltas].join(''))
  if (ancho !== undefined) {
    const anchos = [...new Set(grilla.map(f => f.length))]
    igual(`${nombre}: todas las filas de ${ancho}`, anchos, [ancho])
  }
}
const pal = paletaDe(PERSONAJES[0])
const palManos = paletaDeLoQueTiene(PERSONAJES[0])
sinLetrasSueltas('la cara', CARA, pal, ANCHO_PERSONAJE)
sinLetrasSueltas('la cara de costado', CARA_DE_COSTADO, pal, ANCHO_PERSONAJE)
sinLetrasSueltas('los ojos cerrados', OJOS_CERRADOS, pal, ANCHO_PERSONAJE)
for (const [peinado, capa] of Object.entries(PELO_DE_FRENTE)) sinLetrasSueltas(`el pelo ${peinado}`, capa.grilla, pal, ANCHO_PERSONAJE)
for (const [peinado, capa] of Object.entries(PELO_DE_ESPALDA)) sinLetrasSueltas(`el pelo ${peinado} de espaldas`, capa.grilla, pal, ANCHO_PERSONAJE)
for (const [nombre, capa] of [['los anteojos', ANTEOJOS], ['la barba', BARBA], ['los auriculares', AURICULARES]] as const) {
  sinLetrasSueltas(nombre, capa.grilla, pal, ANCHO_PERSONAJE)
}
for (const [nombre, g] of [['el torso', TORSO], ['el torso de espaldas', TORSO_DE_ESPALDA], ['el torso con el brazo arriba', TORSO_DE_ESPALDA_BRAZO_ARRIBA],
  ['las piernas', PIERNAS], ['las piernas sentado', PIERNAS_SENTADO], ['un paso', PIERNAS_PASO[0]], ['el otro paso', PIERNAS_PASO[1]]] as const) {
  sinLetrasSueltas(nombre, g, pal, ANCHO_PERSONAJE)
}
for (const [cosa, g] of Object.entries(EN_LAS_MANOS)) sinLetrasSueltas(`${cosa} en las manos`, g, palManos, ANCHO_PERSONAJE)
sinLetrasSueltas('el brazo arriba', BRAZO_ARRIBA, pal, 3)
sinLetrasSueltas('la mano', MANO, pal, 3)

// ---------------------------------------------------------------------------
console.log('Dónde está cada uno')
const hoy = ubicar(HOY)
igual('hoy: Valentina en su escritorio, tecleando', [hoy.valentina.pose, hoy.valentina.actividad, hoy.valentina.rincon], ['escritorio', 'tecleando', 'escritorio_7'])
igual('…y los otros siete descansando, cada uno en su rincón',
  CLAVES.filter(c => c !== 'valentina').map(c => hoy[c].rincon),
  ['puf_azul', 'sillon_izq', 'almohadon', 'cartas_1', 'cartas_2', 'puf_naranja', 'cafetera'])
igual('ninguno trabajando de los que descansan', CLAVES.filter(c => c !== 'valentina').some(c => hoy[c].actividad === 'tecleando'), false)

const trabajan = ubicar(todos('trabajando'))
igual('todos trabajando: cada uno en su escritorio', CLAVES.map(c => trabajan[c].rincon), CLAVES.map((_, i) => `escritorio_${i}`))
const e0 = escritorioDe(0)
igual('…con la cabeza por arriba de su escritorio', [trabajan.sofia.x, trabajan.sofia.y], [e0.x + 14, e0.y - 32])

const buscan = ubicar(todos('buscando'))
igual('todos buscando: los primeros cuatro, a la biblioteca y al pizarrón',
  CLAVES.slice(0, 4).map(c => buscan[c].rincon), ['biblioteca_1', 'biblioteca_2', 'pizarron_1', 'pizarron_2'])
igual('…y los que sobran, en su escritorio con la lupa',
  CLAVES.slice(4).map(c => [buscan[c].rincon, buscan[c].actividad]), CLAVES.slice(4).map((_, i) => [`escritorio_${i + 4}`, 'buscando']))
const raro = ubicar([{ clave: 'sofia', estado: 'bailando' }])
igual('un estado que no se conoce: descansando', raro.sofia.rincon, 'puf_azul')
const desconocido = ubicar([{ clave: 'nadie', estado: 'descansando' }])
ok('alguien que no es del Escuadrón igual tiene lugar', !!desconocido.nadie)

let nadieSePisa = true
const escenarios: [string, EnLaOficina[]][] = [
  ['hoy', HOY], ['todos trabajando', todos('trabajando')], ['todos buscando', todos('buscando')], ['todos descansando', todos('descansando')],
  ['mezcla', CLAVES.map((clave, i) => ({ clave, nombre: clave, estado: ['trabajando', 'buscando', 'descansando'][i % 3] }))],
]
for (const [nombre, gente] of escenarios) {
  const lugares = Object.values(ubicar(gente))
  const rincones = lugares.map(l => l.rincon)
  if (new Set(rincones).size !== rincones.length) {
    nadieSePisa = false
    ok(`${nombre}: cada uno en un lugar distinto`, false, rincones.join(', '))
  }
}
if (nadieSePisa) ok('en ningún caso dos en el mismo lugar', true)

console.log('El día y la noche (hora de Montevideo)')
igual('las 12 del mediodía: de día', esDeNoche(new Date('2026-12-14T15:00:00Z')), false)
igual('las 19:59: de día', esDeNoche(new Date('2026-12-14T22:59:00Z')), false)
igual('las 20: de noche', esDeNoche(new Date('2026-12-14T23:00:00Z')), true)
igual('las 2 de la mañana: de noche', esDeNoche(new Date('2026-12-15T05:00:00Z')), true)
igual('las 6:59: de noche', esDeNoche(new Date('2026-12-15T09:59:00Z')), true)
igual('las 7: de día', esDeNoche(new Date('2026-12-15T10:00:00Z')), false)

// ---------------------------------------------------------------------------
console.log('El dibujo')
const huella = (l: Lienzo) => {
  let h = 2166136261
  for (let i = 0; i < l.datos.length; i++) h = Math.imul(h ^ l.datos[i], 16777619)
  return h >>> 0
}
for (const [nombre, gente] of escenarios) {
  const l = new Lienzo(ANCHO, ALTO)
  let tiro = ''
  let cajas: ReturnType<typeof pintarOficina> = []
  try { cajas = pintarOficina(l, gente, { t: 1234, noche: false }) } catch (e) { tiro = String(e) }
  ok(`${nombre}: se dibuja sin tirar`, !tiro, tiro)
  igual(`${nombre}: una caja por integrante, la biblioteca, el pizarrón y los cuatro cuadros`, cajas.map(c => c.clave).sort(),
    [ARCHIVO, PIZARRA, ...CUADROS.map(c => PRECURSOR + c.clave), ...CLAVES].sort())
  const afuera = cajas.filter(c => c.x < 0 || c.y < 0 || c.x + c.w > ANCHO || c.y + c.h > ALTO)
  ok(`${nombre}: todos adentro del dibujo`, afuera.length === 0, JSON.stringify(afuera))
  const mal = cajas.filter(c => quienEstaEn(cajas, c.x + Math.floor(c.w / 2), c.y + Math.floor(c.h / 2)) !== c.clave)
  ok(`${nombre}: al tocar a cada uno en el medio, es ese`, mal.length === 0, mal.map(c => c.clave).join(', '))
  const transparentes = (() => { let n = 0; for (let i = 3; i < l.datos.length; i += 4) if (l.datos[i] !== 255) n++; return n })()
  igual(`${nombre}: no queda ningún pixel sin pintar`, transparentes, 0)
}
igual('tocar donde no hay nadie: null', quienEstaEn(pintarOficina(new Lienzo(ANCHO, ALTO), HOY, { t: 0, noche: false }), 1, 1), null)

const a = new Lienzo(ANCHO, ALTO)
const b = new Lienzo(ANCHO, ALTO)
pintarOficina(a, HOY, { t: 5000, noche: false })
pintarOficina(b, HOY, { t: 5000, noche: false })
igual('con el mismo momento, el mismo dibujo', huella(a), huella(b))
const otro = new Lienzo(ANCHO, ALTO)
let cambia = false
for (const t of [5125, 5250, 5500, 6000, 7000, 9000]) {
  otro.datos.fill(0)
  pintarOficina(otro, HOY, { t, noche: false })
  if (huella(otro) !== huella(a)) { cambia = true; break }
}
ok('con el tiempo, se mueve', cambia)
const noche = new Lienzo(ANCHO, ALTO)
pintarOficina(noche, HOY, { t: 5000, noche: true })
ok('de noche se ve distinto', huella(noche) !== huella(a))
let masOscura = 0
for (let i = 0; i < a.datos.length; i += 4) if (noche.datos[i] + noche.datos[i + 1] + noche.datos[i + 2] < a.datos[i] + a.datos[i + 1] + a.datos[i + 2]) masOscura++
ok('…y más oscuro', masOscura > (ANCHO * ALTO) / 2, `${masOscura} de ${ANCHO * ALTO}`)
const elegido = new Lienzo(ANCHO, ALTO)
pintarOficina(elegido, HOY, { t: 5000, noche: false, elegido: 'valentina' })
ok('con quien se habla lleva su marca', huella(elegido) !== huella(a))

// Lo que se mueve en el fondo: las nubes y la lechuza (Ivan: «que se muevan las nubes…»).
// Las zonas de la sala van en sus coordenadas: la sala está debajo de la galería (TECHO).
const zona = (l: Lienzo, x: number, y: number, w: number, h: number) => {
  const pixeles: number[] = []
  for (let j = y + TECHO; j < y + TECHO + h; j++) for (let i = x; i < x + w; i++) pixeles.push(...l.leer(i, j))
  return pixeles.join(',')
}
const nubes0 = new Lienzo(ANCHO, ALTO)
const nubes1 = new Lienzo(ANCHO, ALTO)
pintarOficina(nubes0, HOY, { t: 0, noche: false })
pintarOficina(nubes1, HOY, { t: 10000, noche: false })
ok('las nubes pasan por las ventanas', zona(nubes0, 23, 10, 34, 21) !== zona(nubes1, 23, 10, 34, 21) || zona(nubes0, 149, 10, 34, 21) !== zona(nubes1, 149, 10, 34, 21))
const lechuza0 = new Lienzo(ANCHO, ALTO)
const lechuza1 = new Lienzo(ANCHO, ALTO)
pintarOficina(lechuza0, HOY, { t: 1000, noche: false })
pintarOficina(lechuza1, HOY, { t: 1850, noche: false })
ok('la lechuza de la pared parpadea', zona(lechuza0, 94, 10, 16, 16) !== zona(lechuza1, 94, 10, 16, 16))
// El fondo fijo se guarda pintado: de día, de noche y otra vez de día, igual que la primera.
const diaOtraVez = new Lienzo(ANCHO, ALTO)
pintarOficina(new Lienzo(ANCHO, ALTO), HOY, { t: 5000, noche: true })
pintarOficina(diaOtraVez, HOY, { t: 5000, noche: false })
igual('el fondo guardado no mezcla el día con la noche', huella(diaOtraVez), huella(a))

// ---------------------------------------------------------------------------
console.log('El micromundo: el almuerzo, el reloj, lo que dejan en el escritorio y el archivo')
igual('las 12:59: todavía no almuerzan', esHoraDeAlmorzar(new Date('2026-12-14T15:59:00Z')), false)
igual('las 13: a almorzar', esHoraDeAlmorzar(new Date('2026-12-14T16:00:00Z')), true)
igual('las 13:59: siguen almorzando', esHoraDeAlmorzar(new Date('2026-12-14T16:59:00Z')), true)
igual('las 14: de vuelta', esHoraDeAlmorzar(new Date('2026-12-14T17:00:00Z')), false)
igual('la 1 de la mañana no es el almuerzo', esHoraDeAlmorzar(new Date('2026-12-15T04:30:00Z')), false)
igual('los minutos del día en Montevideo', minutosEnMontevideo(new Date('2026-12-14T16:25:00Z')), 13 * 60 + 25)
igual('…y a medianoche, 0', minutosEnMontevideo(new Date('2026-12-15T03:00:00Z')), 0)

const almuerzan = ubicar(HOY, true)
igual('al mediodía, los que descansan comen (Clara, con el mate)',
  CLAVES.filter(c => c !== 'valentina').map(c => almuerzan[c].actividad),
  ['comiendo', 'comiendo', 'comiendo', 'comiendo', 'comiendo', 'comiendo', 'mate'])
igual('…y el que trabaja de verdad sigue en su escritorio', almuerzan.valentina.pose, 'escritorio')
igual('…cada uno en su rincón de siempre', CLAVES.filter(c => c !== 'valentina').map(c => almuerzan[c].rincon),
  CLAVES.filter(c => c !== 'valentina').map(c => sentadosDeSiempre[c].rincon))
igual('los que buscan por su cuenta también almuerzan', ubicar(todos('buscando'), true).sofia.actividad, 'comiendo')
let salenAlmorzando = 0
for (let t = 0; t < 300000; t += 500) for (const l of Object.values(enMovimiento(almuerzan, t))) if (l.pose === 'caminando') salenAlmorzando++
igual('almorzando nadie sale a pasear', salenAlmorzando, 0)
const conAlmuerzo = new Lienzo(ANCHO, ALTO)
pintarOficina(conAlmuerzo, HOY, { t: 5000, noche: false, almuerzo: true })
ok('el almuerzo se ve distinto', huella(conAlmuerzo) !== huella(a))
const almuerzoCajas = pintarOficina(new Lienzo(ANCHO, ALTO), HOY, { t: 5000, noche: false, almuerzo: true })
const malAlmuerzo = almuerzoCajas.filter(c => quienEstaEn(almuerzoCajas, c.x + Math.floor(c.w / 2), c.y + Math.floor(c.h / 2)) !== c.clave)
ok('almorzando, a cada uno se lo toca igual', malAlmuerzo.length === 0, malAlmuerzo.map(c => c.clave).join(', '))

const RELOJ = [118, 3, 26, 26] as const
const reloj1 = new Lienzo(ANCHO, ALTO)
const reloj2 = new Lienzo(ANCHO, ALTO)
pintarOficina(reloj1, HOY, { t: 5000, noche: false, minutos: 13 * 60 })
pintarOficina(reloj2, HOY, { t: 5000, noche: false, minutos: 13 * 60 + 30 })
ok('el reloj de la pared marca la hora (las agujas se mueven)', zona(reloj1, ...RELOJ) !== zona(reloj2, ...RELOJ))
ok('sin la hora, no hay reloj', zona(a, ...RELOJ) !== zona(reloj1, ...RELOJ))

const conEntrega = HOY.map(i => i.clave === 'valentina' ? { ...i, entrega: true } : i)
const conAlerta = HOY.map(i => i.clave === 'valentina' ? { ...i, alerta: true } : i)
const deValentina = escritorioDe(7)
const ESCRITORIO_DE_VALENTINA = [deValentina.x + 24, deValentina.y - 36, 16, 26] as const
const carpeta = new Lienzo(ANCHO, ALTO)
const cartel = new Lienzo(ANCHO, ALTO)
const cajasEntrega = pintarOficina(carpeta, conEntrega, { t: 5000, noche: false })
const cajasAlerta = pintarOficina(cartel, conAlerta, { t: 5000, noche: false })
ok('lo que dejó hoy: la carpeta en su escritorio', zona(carpeta, ...ESCRITORIO_DE_VALENTINA) !== zona(a, ...ESCRITORIO_DE_VALENTINA))
ok('lo que salió mal: el cartel rojo arriba de su escritorio', zona(cartel, ...ESCRITORIO_DE_VALENTINA) !== zona(a, ...ESCRITORIO_DE_VALENTINA))
let rojos = 0
for (let j = ESCRITORIO_DE_VALENTINA[1]; j < ESCRITORIO_DE_VALENTINA[1] + 26; j++) {
  for (let i = ESCRITORIO_DE_VALENTINA[0]; i < ESCRITORIO_DE_VALENTINA[0] + 16; i++) {
    const [r, g, bl] = cartel.leer(i, j + TECHO)
    if (r > 200 && g < 90 && bl < 90) rojos++
  }
}
ok('…y es rojo', rojos > 10, `${rojos} pixeles rojos`)
igual('tocar la carpeta abre a quien la dejó', quienEstaEn(cajasEntrega, deValentina.x + 31, deValentina.y - 17 + TECHO), 'valentina')
igual('tocar el cartel abre a quien le pasó', quienEstaEn(cajasAlerta, deValentina.x + 32, deValentina.y - 28 + TECHO), 'valentina')
igual('sin carpeta ni cartel, ahí no hay nadie', quienEstaEn(pintarOficina(new Lienzo(ANCHO, ALTO), HOY.map(i => ({ ...i, estado: 'descansando' })), { t: 5000, noche: false }), deValentina.x + 32, deValentina.y - 28 + TECHO), null)

igual('tocar la biblioteca abre el archivo', quienEstaEn(cajasEntrega, 230, 30 + TECHO), ARCHIVO)
const conLaBiblioteca = pintarOficina(new Lienzo(ANCHO, ALTO), todos('buscando'), { t: 5000, noche: false })
igual('…pero si alguien busca adelante, se lo toca a él', quienEstaEn(conLaBiblioteca, 224, 70 + TECHO), 'sofia')
const resaltada = new Lienzo(ANCHO, ALTO)
pintarOficina(resaltada, HOY, { t: 5000, noche: false, archivoResaltado: true })
ok('con el mouse encima, la biblioteca se marca', huella(resaltada) !== huella(a))

igual('tocar el pizarrón abre la pizarra', quienEstaEn(cajasEntrega, 275, 25 + TECHO), PIZARRA)
igual('…y en los que buscan en el pizarrón, se los toca a ellos', quienEstaEn(conLaBiblioteca, 262, 60 + TECHO), 'lucia')
const pizarraMarcada = new Lienzo(ANCHO, ALTO)
pintarOficina(pizarraMarcada, HOY, { t: 5000, noche: false, pizarraResaltada: true })
ok('con el mouse encima, el pizarrón se marca', huella(pizarraMarcada) !== huella(a))

// ---------------------------------------------------------------------------
console.log('El archivo (lo que se muestra de cada PR, mail y commit)')
ok('una imagen del cuaderno del Escuadrón se muestra',
  imagenPermitida('https://raw.githubusercontent.com/IvanCasaviejaTI/marketingTienda/equipo-nocturno/cuaderno/cuaderno/capturas/a.png'))
ok('una imagen subida a GitHub se muestra', imagenPermitida('https://github.com/user-attachments/assets/abc'))
ok('una imagen de otro lado no (queda como link)', !imagenPermitida('https://ejemplo.com/a.png'))
ok('ni de otro repo con el mismo comienzo', !imagenPermitida('https://raw.githubusercontent.com/IvanCasaviejaTI/marketingTiendaFalso/a.png'))
ok('ni por http', !imagenPermitida('http://raw.githubusercontent.com/IvanCasaviejaTI/marketingTienda/a.png'))
ok('sin imagen, nada', !imagenPermitida(undefined) && !imagenPermitida(''))
igual('un link https se abre', enlaceSeguro('https://github.com/x'), 'https://github.com/x')
igual('un javascript: no', enlaceSeguro('javascript:alert(1)'), null)
igual('un http: no', enlaceSeguro('http://ejemplo.com'), null)
igual('un link roto o relativo no', [enlaceSeguro('no es un link'), enlaceSeguro('/precios'), enlaceSeguro(null)], [null, null, null])
igual('lo que dejó alguien lleva link solo a una pantalla de la plataforma',
  ['/clientes-vip', '', null, 'https://ejemplo.com', '//ejemplo.com', '/\\ejemplo.com', 'javascript:alert(1)'].map(enlaceInterno),
  ['/clientes-vip', null, null, null, null, null, null])
// La salud de la plataforma se abre en una ventana (30/12/2026): el link de la prueba de la mañana la abre ahí mismo.
igual('el link a la salud de la oficina abre su ventana; los demás links van a su pantalla',
  ['/escuadron#salud', '/escuadron/#salud', '/escuadron?x=1#salud', '/escuadron', '/escuadron#otra', '/clientes-vip#salud',
    'https://otro.com/escuadron#salud', '//otro.com/escuadron#salud', null].map(abreLaSalud),
  [true, true, true, false, false, false, false, false, false])
// El Escuadrón que aprende (30/12/2026): «Estudié: …» lleva a su biblioteca, en la oficina.
igual('el link de la hora de estudio abre la biblioteca de ese integrante; nada más',
  ['/escuadron?biblioteca=ramiro', '/escuadron/?biblioteca=valentina#x', '/escuadron?x=1&biblioteca=lucia',
    '/escuadron?biblioteca=dona_tina', '/escuadron?biblioteca=', '/escuadron', '/precios?biblioteca=ramiro',
    'https://otro.com/escuadron?biblioteca=ramiro', '//otro.com/escuadron?biblioteca=ramiro', null].map(abreLaBiblioteca),
  ['ramiro', 'valentina', 'lucia', null, null, null, null, null, null, null])
igual('de qué sitio salió una lección (solo https, sin www)',
  ['https://www.w3.org/WAI/WCAG22/quickref/', 'https://support.google.com/google-ads/answer/1', 'http://ejemplo.com/a',
    'javascript:alert(1)', '', null].map(sitioDe),
  ['w3.org', 'support.google.com', '', '', '', ''])
igual('cómo llegó a la lección', ['estudio', 'investigacion', 'publicado', ''].map(origenDeLeccion),
  ['estudio', 'investigacion', null, null])
igual('la fecha en Montevideo (las 2 de la mañana UTC todavía es el día anterior)', fechaCorta('2026-12-15T02:00:00Z'), '14/12/2026')
igual('la hora en Montevideo', [horaCorta('2026-12-14T11:05:00Z'), horaCorta('2026-12-14T03:00:00Z')], ['8:05', '0:00'])
igual('sin fecha o rota, vacío', [fechaCorta(null), fechaCorta('ayer'), horaCorta(undefined), horaCorta('x')], ['', '', '', ''])
igual('los estados que hay', ['publicado', 'abierto', 'cerrado', 'otro', ''].map(estadoDelPr), ['publicado', 'abierto', 'cerrado', null, null])
{
  const ahora = new Date('2026-12-14T15:00:00Z')
  igual('hace cuánto', [
    haceCuanto('2026-12-14T14:59:30Z', ahora), haceCuanto('2026-12-14T14:55:00Z', ahora), haceCuanto('2026-12-14T12:00:00Z', ahora),
    haceCuanto('2026-12-11T15:00:00Z', ahora), haceCuanto('2026-12-14T15:10:00Z', ahora), haceCuanto(null, ahora), haceCuanto('x', ahora),
  ], [
    { unidad: 'recien', n: 0 }, { unidad: 'minutos', n: 5 }, { unidad: 'horas', n: 3 },
    { unidad: 'dias', n: 3 }, { unidad: 'recien', n: 0 }, null, null,
  ])
}
igual('cuántos faltan para ver todo', [faltan(45, 20), faltan(20, 20), faltan(10, 20)], [25, 0, 0])

// ---------------------------------------------------------------------------
console.log('Los paseos')
const sentados = ubicar(HOY)
igual('al empezar, cada uno en su lugar', enMovimiento(sentados, 0), sentados)
for (const [clave, paseo] of Object.entries(PASEOS)) {
  const derecho = paseo.pasos.every((p, i) => i === 0 || p[0] === paseo.pasos[i - 1][0] || p[1] === paseo.pasos[i - 1][1])
  ok(`${clave}: el camino va derecho por los pasillos`, derecho)
  ok(`${clave}: sale de donde descansa`, paseo.pasos[0][0] === sentados[clave].x, `${paseo.pasos[0][0]} y ${sentados[clave].x}`)
  const vuelta = (2 * largoDelCamino(paseo.pasos)) / VELOCIDAD + paseo.quedarse
  ok(`${clave}: vuelve antes del paseo siguiente`, vuelta < paseo.cada, `${vuelta.toFixed(1)} s de ${paseo.cada}`)
}
igual('cada uno va a un lugar distinto', new Set(Object.values(PASEOS).map(p => p.destino)).size, Object.keys(PASEOS).length)

// Diez minutos, cuadro a cuadro (33 ms, como en la página).
const CUADRO = 33
const ALTO_PARADO = 23
let seSale = 0
let saltos = 0
const caminaron = new Set<string>()
const llegaron = new Set<string>()
let antes: Record<string, Lugar> = enMovimiento(sentados, 0)
for (let t = CUADRO; t < 600000; t += CUADRO) {
  const ahora = enMovimiento(sentados, t)
  for (const c of CLAVES) {
    const de = antes[c]
    const a = ahora[c]
    if (a.x < 0 || a.y < 0 || a.x + ANCHO_PERSONAJE > ANCHO || a.y + ALTO_PARADO > ALTO) seSale++
    if (de.pose === 'caminando' && a.pose === 'caminando' && Math.abs(de.x - a.x) + Math.abs(de.y - a.y) > 2) saltos++
    if (a.pose === 'caminando') caminaron.add(c)
    if (PASEOS[c] && a.rincon === PASEOS[c].destino) llegaron.add(c)
  }
  antes = ahora
}
igual('nadie se sale del dibujo', seSale, 0)
igual('caminando avanzan de a un pixel por cuadro (no saltan)', saltos, 0)
const DESPIERTOS = ['bruno', 'clara', 'lucia', 'martina', 'sofia', 'tomas']
igual('en diez minutos salen a caminar los seis que descansan despiertos', [...caminaron].sort(), DESPIERTOS)
igual('…y llegan a donde iban', [...llegaron].sort(), DESPIERTOS)

const martina = PASEOS.martina
const idaMartina = (largoDelCamino(martina.pasos) / VELOCIDAD) * 1000
const saliendo = enMovimiento(sentados, martina.empieza * 1000 + 1000).martina
igual('Martina sale del sillón caminando a la izquierda', [saliendo.pose, saliendo.mira, saliendo.y], ['caminando', 'izq', 146 - ALTO_PARADO])
const enLaVentana = enMovimiento(sentados, martina.empieza * 1000 + idaMartina + 1000).martina
igual('…llega a la ventana y mira para afuera', [enLaVentana.rincon, enLaVentana.pose, enLaVentana.actividad], ['ventana_1', 'espalda', 'mirando'])
const deVuelta = enMovimiento(sentados, martina.empieza * 1000 + 2 * idaMartina + martina.quedarse * 1000 + 500).martina
igual('…y vuelve a su lugar', deVuelta, sentados.martina)
const bruno = PASEOS.bruno
const idaBruno = (largoDelCamino(bruno.pasos) / VELOCIDAD) * 1000
igual('Bruno vuelve de la cafetera con la taza', enMovimiento(sentados, bruno.empieza * 1000 + idaBruno + bruno.quedarse * 1000 + 500).bruno.lleva, 'taza')

// A alguien caminando también se lo toca: Martina por el pasillo de atrás, entre las ventanas.
const tPasillo = martina.empieza * 1000 + ((80 + 78 + 50) / VELOCIDAD) * 1000
const pasillo = enMovimiento(sentados, tPasillo).martina
igual('…Martina va por el pasillo de atrás', [pasillo.pose, pasillo.x, pasillo.y], ['caminando', 150, 68 - ALTO_PARADO])
const cajasCaminando = pintarOficina(new Lienzo(ANCHO, ALTO), HOY, { t: tPasillo, noche: false })
igual('…y tocarla abre su conversación', quienEstaEn(cajasCaminando, pasillo.x + 6, pasillo.y + 12 + TECHO), 'martina')

// Si alguien busca por su cuenta en el lugar adonde iba, no sale.
const conBuscadores = ubicar(CLAVES.map(clave => ({ clave, estado: clave === 'martina' || clave === 'lucia' ? 'buscando' : 'descansando' })))
igual('Martina y Lucía buscan en la biblioteca', [conBuscadores.martina.rincon, conBuscadores.lucia.rincon], ['biblioteca_1', 'biblioteca_2'])
let sofiaSale = false
let claraSale = false
for (let t = 0; t < 600000; t += 250) {
  const m = enMovimiento(conBuscadores, t)
  if (m.sofia.rincon !== 'puf_azul') sofiaSale = true
  if (m.clara.pose === 'caminando') claraSale = true
}
ok('…entonces Sofía (iba a la biblioteca) se queda en el puf', !sofiaSale)
ok('…y Clara (va al pizarrón) sale igual', claraSale)
let alguienTrabajandoSale = false
const trabajando = ubicar(todos('trabajando'))
for (let t = 0; t < 600000; t += 250) {
  const m = enMovimiento(trabajando, t)
  if (CLAVES.some(c => m[c].rincon !== trabajando[c].rincon)) alguienTrabajandoSale = true
}
ok('los que trabajan no se levantan', !alguienTrabajandoSale)

const retrato = new Lienzo(16, 16)
pintarRetrato(retrato, 'valentina')
let pintados = 0
for (let i = 3; i < retrato.datos.length; i += 4) if (retrato.datos[i]) pintados++
ok('el retrato de 16×16 tiene a alguien', pintados > 100, String(pintados))
const dormida = new Lienzo(16, 16)
pintarRetrato(dormida, 'valentina', true)
ok('…y con los ojos cerrados cambia', huella(dormida) !== huella(retrato))
const deNadie = new Lienzo(16, 16)
let tiroRetrato = false
try { pintarRetrato(deNadie, 'nadie') } catch { tiroRetrato = true }
ok('el retrato de alguien que no está no tira', !tiroRetrato)

// ---------------------------------------------------------------------------
console.log('El mundo (lo que decide cada uno)')
{
  const t0 = Date.parse('2026-12-16T13:00:00Z')
  const iso = (ms: number) => new Date(ms).toISOString()
  // Los caminos: derechos, por los pasillos y, entre pasillos distintos, por el del medio.
  for (const [a, b] of [['cafetera', 'puf_azul'], ['cartas_1', 'ventana_1'], ['escritorio_5', 'charla_3'], ['sillon_izq', 'biblioteca_2']]) {
    const c = camino(ESPACIOS[a], ESPACIOS[b])
    const derecho = c.every((p, i) => i === 0 || p[0] === c[i - 1][0] || p[1] === c[i - 1][1])
    ok(`de ${a} a ${b}: tramos derechos`, derecho, JSON.stringify(c))
    const enPasillo = c.slice(1, -1).every(p => (Object.values(PASILLOS) as number[]).includes(p[1]) || p[0] === PASILLOS.medio
      || c.indexOf(p) === 1 || c.indexOf(p) === c.length - 2)
    ok(`de ${a} a ${b}: por los pasillos`, enPasillo, JSON.stringify(c))
  }
  igual('de un lugar a sí mismo no se camina', largo(camino(ESPACIOS.cafetera, ESPACIOS.cafetera)), 0)
  ok('cada rincón queda adentro de la oficina', Object.values(ESPACIOS).every(e => e.x >= 0 && e.x + ANCHO_PERSONAJE <= ANCHO && e.y >= 0 && e.y < ALTO))

  // Va de la cafetera al puf: al salir camina, al rato llegó (con la taza en la mano mientras camina).
  const mundo: MundoDe = {
    pasos: [
      { desde: iso(t0 - 60000), rincon: 'cafetera', actividad: 'cafe', con: '', viene_de: 'puf_azul' },
      { desde: iso(t0), rincon: 'puf_azul', actividad: 'leyendo', con: '', viene_de: 'cafetera' },
    ],
    que: 'Leyendo en el puf',
  }
  const ubicados = ubicar(todos('descansando'))
  const recien = enElMundo(ubicados, { sofia: mundo }, t0 + 1000).sofia
  igual('recién salió: camina con la taza', [recien.pose, recien.lleva], ['caminando', 'taza'])
  const tarda = largo(camino(ESPACIOS.cafetera, ESPACIOS.puf_azul)) / VELOCIDAD * 1000
  const llego = enElMundo(ubicados, { sofia: mundo }, t0 + tarda + 1000).sofia
  igual('al rato llegó al puf, leyendo', [llego.rincon, llego.actividad, llego.x], ['puf_azul', 'leyendo', ESPACIOS.puf_azul.x])
  igual('sin caminar (menos movimiento), aparece donde va', enElMundo(ubicados, { sofia: mundo }, t0 + 1000, false).sofia.rincon, 'puf_azul')
  igual('antes de que empiece lo de después, sigue en lo de antes', enElMundo(ubicados, { sofia: mundo }, t0 - 1).sofia.rincon, 'cafetera')
  igual('sin mundo, donde lo puso ubicar', enElMundo(ubicados, {}, t0).martina, ubicados.martina)
  igual('un rincón que no existe acá: donde lo puso ubicar',
    enElMundo(ubicados, { sofia: { pasos: [{ desde: iso(t0), rincon: 'luna', actividad: 'x' }] } }, t0).sofia, ubicados.sofia)
  const trabajando = ubicar(HOY)
  igual('«trabajo» es su escritorio', enElMundo(trabajando, { valentina: { pasos: [{ desde: iso(t0), rincon: 'trabajo', actividad: 'trabajo' }] } }, t0).valentina,
    trabajando.valentina)
  igual('lo que hace, en palabras', [queHace(mundo), queHace(null), queHace({ pasos: [] })], ['Leyendo en el puf', '', ''])

  // De a dos, hablan por turnos (nunca los dos a la vez) y a veces ninguno.
  const a = { clave: 'bruno', con: 'tomas' } as Lugar
  const b = { clave: 'tomas', con: 'bruno' } as Lugar
  let aLaVez = 0
  let callados = 0
  for (let t = 0; t < 60000; t += 1100) {
    const ha = leTocaHablar(a, t)
    const hb = leTocaHablar(b, t)
    if (ha && hb) aLaVez++
    if (!ha && !hb) callados++
  }
  igual('de a dos no hablan los dos a la vez', aLaVez, 0)
  ok('a veces se quedan callados', callados > 0)
  igual('solo, no habla', leTocaHablar({ clave: 'bruno' } as Lugar, 0), false)
}

console.log('El stream')
const ev = (o: object) => `data: ${JSON.stringify(o)}\n\n`
igual('dos eventos en un trozo', leerEventos(ev({ tipo: 'texto', texto: 'Hola' }) + ev({ tipo: 'texto', texto: ', Ana' })),
  { eventos: [{ tipo: 'texto', texto: 'Hola' }, { tipo: 'texto', texto: ', Ana' }], resto: '' })
const partido = ev({ tipo: 'fin', motivo: 'end_turn', cortada: false })
const primera = leerEventos(partido.slice(0, 12))
igual('un evento partido en dos lecturas: primero nada', primera.eventos, [])
igual('…y después el evento', leerEventos(primera.resto + partido.slice(12)).eventos, [{ tipo: 'fin', motivo: 'end_turn', cortada: false }])
igual('lo que no es data se ignora', leerEventos(': latido\n\nevent: x\nid: 3\n\n' + ev({ tipo: 'error', detalle: 'Se cortó' })).eventos,
  [{ tipo: 'error', detalle: 'Se cortó' }])
let tiro = false
let roto: ReturnType<typeof leerEventos> | null = null
try { roto = leerEventos('data: {roto\n\n' + ev({ tipo: 'texto', texto: 'sigue' }) + 'data: {"tipo": "desconocido"}\n\n') } catch { tiro = true }
igual('un JSON roto se ignora sin tirar', [tiro, roto?.eventos], [false, [{ tipo: 'texto', texto: 'sigue' }]])
igual('con \\r\\n también', leerEventos('data: {"tipo":"texto","texto":"a"}\r\n\r\n').eventos, [{ tipo: 'texto', texto: 'a' }])
igual('las fuentes del fin: solo links, con título, hasta 4',
  leerEventos(ev({ tipo: 'fin', motivo: 'end_turn', cortada: false, fuentes: [
    { titulo: ' BCU ', url: 'https://www.bcu.gub.uy' }, { titulo: 'mala', url: 'javascript:alert(1)' }, { url: 'http://ine.gub.uy' },
    'nada', { titulo: 'c', url: 'https://c.uy' }, { titulo: 'd', url: 'https://d.uy' }, { titulo: 'e', url: 'https://e.uy' },
  ] })).eventos,
  [{ tipo: 'fin', motivo: 'end_turn', cortada: false, fuentes: [
    { titulo: 'BCU', url: 'https://www.bcu.gub.uy' }, { titulo: 'http://ine.gub.uy', url: 'http://ine.gub.uy' },
    { titulo: 'c', url: 'https://c.uy' }, { titulo: 'd', url: 'https://d.uy' },
  ] }])
igual('fuentes que no son lista: ninguna', [fuentesValidas(null), fuentesValidas('x'), fuentesValidas({})], [[], [], []])

console.log('El historial')
const m = (id: number, rol: Mensaje['rol'], texto: string, extra: Partial<Mensaje> = {}): Mensaje => ({ id, rol, texto, ...extra })
const conversacion = [
  m(1, 'integrante', '¡Hola, Ana!', { origen: 'local' }),
  m(2, 'persona', '¿Quiénes son?'),
  m(3, 'integrante', 'Somos ocho.'),
  m(4, 'integrante', 'No llego al servidor.', { origen: 'local' }),
  m(5, 'persona', '   '),
  m(6, 'persona', '¿Y cuándo trabajan?'),
]
igual('sin lo de la pantalla, sin vacíos y sin la pregunta nueva', historialParaElServidor(conversacion),
  [{ rol: 'user', texto: '¿Quiénes son?' }, { rol: 'assistant', texto: 'Somos ocho.' }])
const muchos = Array.from({ length: 30 }, (_, i) => m(i, i % 2 ? 'integrante' : 'persona', `t${i}`))
igual(`hasta ${MAX_HISTORIAL}, los últimos`, historialParaElServidor(muchos).map(t => t.texto), Array.from({ length: 10 }, (_, i) => `t${i + 19}`))
igual('cada uno con el tope del servidor', historialParaElServidor([m(1, 'integrante', 'x'.repeat(5000)), m(2, 'persona', 'y')])[0].texto.length, MAX_MENSAJE)
igual('la primera pregunta va sin historial', historialParaElServidor([m(1, 'integrante', '¡Hola!', { origen: 'local' }), m(2, 'persona', 'Hola')]), [])

console.log('Los bloques para copiar')
igual('solo texto', bloquesDeTexto('Hola.\nChau.'), [{ tipo: 'texto', texto: 'Hola.\nChau.' }])
igual('texto, bloque y texto', bloquesDeTexto('Mirá:\n```excel\n=SUMA(A1:A3)\n```\nListo.'),
  [{ tipo: 'texto', texto: 'Mirá:' }, { tipo: 'codigo', texto: '=SUMA(A1:A3)' }, { tipo: 'texto', texto: 'Listo.' }])
igual('un bloque que todavía llega, para copiar hasta el final', bloquesDeTexto('Te lo armo:\n```\nAsunto: hola\nCuerpo'),
  [{ tipo: 'texto', texto: 'Te lo armo:' }, { tipo: 'codigo', texto: 'Asunto: hola\nCuerpo' }])
igual('un bloque vacío no aparece', bloquesDeTexto('a\n```\n```\nb'), [{ tipo: 'texto', texto: 'a' }, { tipo: 'texto', texto: 'b' }])
igual('sin las marcas de markdown', sinMarkdown('## Título\n- **uno**\n2. [dos](https://x.uy) y `tres`'), 'Título\nuno\ndos y tres')

console.log('Lo que dice la pantalla')
igual('el nombre de pila', [nombreDePila('Ana María Pérez'), nombreDePila('  Ivan  '), nombreDePila(null), nombreDePila('')], ['Ana', 'Ivan', '', ''])
igual('el saludo de Valentina trabajando',
  saludo('Ivan', { nombre: 'Valentina', oficio: 'economista y estadística', estado: 'trabajando', que_hace: 'Analizando Clientes VIP.' }),
  '¡Hola, Ivan! Soy Valentina, del Escuadrón Lechuza (economista y estadística). Estoy trabajando: analizando Clientes VIP. ¿En qué te ayudo?')
igual('el de Sofía descansando, sin nombre de quien pregunta',
  saludo('', { nombre: 'Sofía', oficio: 'analista', estado: 'descansando', que_hace: '' }),
  '¡Hola! Soy Sofía, del Escuadrón Lechuza (analista). Estoy descansando. ¿En qué te ayudo?')
igual('buscando por su cuenta',
  saludo('Ana', { nombre: 'Bruno', oficio: 'desarrollo', estado: 'buscando', que_hace: 'Leyendo sobre Next 16' }),
  '¡Hola, Ana! Soy Bruno, del Escuadrón Lechuza (desarrollo). Ando investigando por mi cuenta: leyendo sobre Next 16. ¿En qué te ayudo?')
igual('un estado raro: descansando', saludo('Ana', { nombre: 'Clara', oficio: '', estado: '???', que_hace: '' }).includes('Estoy descansando.'), true)
// «Tus pedidos» (21/12/2026): quien pide sin la oficina le habla a Clara, que saluda diciendo a qué viene.
{
  const conNombre = saludoParaPedir('Sole', { nombre: 'Clara' })
  ok('el saludo para pedir dice quién es y a qué viene', conNombre.startsWith('¡Hola, Sole! Soy Clara, del Escuadrón Lechuza. Contame qué necesitás cambiar en la plataforma'), conNombre)
  ok('y que lo ve en «Tus pedidos», sin mandarlo al mail',
    conNombre.includes('Lo vas a ver acá, en «Tus pedidos».') && !/mail|correo/i.test(conNombre), conNombre)
  ok('sin nombre de quien pide', saludoParaPedir('', { nombre: 'Clara' }).startsWith('¡Hola! Soy Clara'))
}
igual('se puede hablar: prendido y con lugar en el tope (o sin tope)',
  [porQueNoSePuedeHablar({ activo: true, tope_por_dia: 40, usados_hoy: 3 }), porQueNoSePuedeHablar({ activo: true, tope_por_dia: 0, usados_hoy: 99 })],
  [null, null])
igual('no se puede: apagado, sin saber todavía, o con el tope del día usado',
  [porQueNoSePuedeHablar({ activo: false, tope_por_dia: 40, usados_hoy: 0 }), porQueNoSePuedeHablar(null), porQueNoSePuedeHablar(undefined),
    porQueNoSePuedeHablar({ activo: true, tope_por_dia: 40, usados_hoy: 40 })],
  ['apagado', 'apagado', 'apagado', 'tope'])
igual('los errores', [null, 503, 422, 400, 429, 403, 401, 404, 500].map(e => dichoDeError(e)),
  [DICHOS.sinConexion, DICHOS.apagado, DICHOS.noTeEntendi, DICHOS.noTeEntendi, DICHOS.muyRapido, DICHOS.sinPermiso, DICHOS.sinPermiso, DICHOS.noEsta, DICHOS.algoSalioMal])
igual('el tope del día trae su frase', dichoDeError(429, ' Ya hablaste mucho hoy. '), 'Ya hablaste mucho hoy.')

// ---------------------------------------------------------------------------
function lectorDe(texto: string, cortes: number[] = [], tiraEn = -1) {
  const bytes = new TextEncoder().encode(texto)
  const limites = [0, ...cortes.filter(c => c > 0 && c < bytes.length).sort((x, y) => x - y), bytes.length]
  let i = 0
  const lector: LectorDeBytes & { cancelado: boolean } = {
    cancelado: false,
    async read() {
      if (i === tiraEn) throw new Error('AbortError')
      if (i >= limites.length - 1) return { done: true }
      const value = bytes.slice(limites[i], limites[i + 1])
      i++
      return { done: false, value }
    },
    async cancel() { lector.cancelado = true },
  }
  return lector
}

async function laLecturaDeLaRespuesta() {
  console.log('La lectura de la respuesta')
  const fin = ev({ tipo: 'fin', motivo: 'end_turn', cortada: false, uso: { input_tokens: 9 } })
  const textos = ['¿Qué tal? ', 'Somos ocho: ', 'Sofía, Martina… ', 'y yo, Valentina. ', '¿Querés más? 🦉']
  const entero = textos.map(t => ev({ tipo: 'texto', texto: t })).join('') + fin

  let dicho: string[] = []
  const lector = lectorDe(entero)
  igual('de un trozo: el fin, con lo suyo', await leerRespuesta(lector, t => dicho.push(t)), { como: 'fin', cortada: false, motivo: 'end_turn' })
  igual('…cada pedazo de texto, en orden', dicho, textos)
  ok('…y suelta el lector', lector.cancelado)

  // Cortado en cualquier byte (también a mitad de una «í» o del emoji): lo mismo.
  const largo = new TextEncoder().encode(entero).length
  let sem = 11
  const alAzar = () => { sem = (sem * 48271) % 2147483647; return sem / 2147483647 }
  let igualSiempre = true
  for (let vuelta = 0; vuelta < 40 && igualSiempre; vuelta++) {
    const cortes = Array.from({ length: 1 + Math.floor(alAzar() * 30) }, () => Math.floor(alAzar() * largo))
    dicho = []
    const final = await leerRespuesta(lectorDe(entero, cortes), t => dicho.push(t))
    if (JSON.stringify([final, dicho.join('')]) !== JSON.stringify([{ como: 'fin', cortada: false, motivo: 'end_turn' }, textos.join('')])) {
      igualSiempre = false
      igual(`cortada en ${JSON.stringify(cortes)}`, [final, dicho.join('')], [{ como: 'fin', cortada: false, motivo: 'end_turn' }, textos.join('')])
    }
  }
  if (igualSiempre) ok('cortada en 40 lugares al azar (a mitad de una letra también) da lo mismo', true)

  dicho = []
  const cortada = lectorDe(ev({ tipo: 'texto', texto: 'Te cuento que' }) + ev({ tipo: 'fin', motivo: 'max_tokens', cortada: true }))
  igual('el fin de una cortada (sin tokens o sin tiempo)', await leerRespuesta(cortada, t => dicho.push(t)),
    { como: 'fin', cortada: true, motivo: 'max_tokens' })

  dicho = []
  const despues = lectorDe(ev({ tipo: 'texto', texto: 'Hola.' }) + fin + ev({ tipo: 'texto', texto: 'esto no' }), [5, 40])
  await leerRespuesta(despues, t => dicho.push(t))
  igual('lo que viene después del fin no se lee', dicho, ['Hola.'])

  const conFuentes = lectorDe(ev({ tipo: 'texto', texto: 'Según el INE…' }) +
    ev({ tipo: 'fin', motivo: 'end_turn', cortada: false, fuentes: [{ titulo: 'INE', url: 'https://www.ine.gub.uy' }] }))
  igual('el fin con las páginas que citó', await leerRespuesta(conFuentes, () => {}),
    { como: 'fin', cortada: false, motivo: 'end_turn', fuentes: [{ titulo: 'INE', url: 'https://www.ine.gub.uy' }] })

  dicho = []
  const conError = lectorDe(ev({ tipo: 'texto', texto: 'Te' }) + ev({ tipo: 'error', detalle: 'Se cortó' }))
  igual('un error del servidor', [await leerRespuesta(conError, t => dicho.push(t)), dicho], [{ como: 'error' }, ['Te']])

  dicho = []
  const sinFin = lectorDe(ev({ tipo: 'texto', texto: 'Te cuen' }) + 'data: {"tipo":"tex')
  igual('cerrada sin fin ni error: se cortó en el camino', [await leerRespuesta(sinFin, t => dicho.push(t)), dicho], [{ como: 'sin_fin' }, ['Te cuen']])

  let abortado = false
  try { await leerRespuesta(lectorDe(entero, [10, 20], 1), () => {}) } catch { abortado = true }
  ok('si se aborta el pedido, tira (lo resuelve quien llama)', abortado)
}

console.log('El cuadro de honor (los precursores)')
{
  const l = new Lienzo(ANCHO, ALTO)
  const cajas = pintarOficina(l, HOY, { t: 0, noche: false })
  for (const c of CUADROS) {
    igual(`el cuadro de ${c.clave} cuelga en la pared y se toca`, quienEstaEn(cajas, c.x + 5, c.y + 6), PRECURSOR + c.clave)
    ok(`…el de ${c.clave}, en la galería de arriba`, c.y + 18 <= TECHO)
  }
  ok('los cuadros no se pisan entre sí', CUADROS.every((a, i) => CUADROS.every((b, j) => i === j || Math.abs(a.x - b.x) >= 16 || Math.abs(a.y - b.y) >= 18)))
}
igual('los cuatro, en orden', PRECURSORES.map(p => p.nombre), ['Doña Tina', 'Tinín', 'DogTi', 'CatTi'])
igual('cada uno con quien sigue lo suyo', PRECURSORES.map(p => p.heredo.nombre), ['Valentina', 'Lucía', 'Valentina', 'Ramiro'])
ok('quien lo sigue es del Escuadrón', PRECURSORES.every(p => CLAVES.includes(p.heredo.clave)))
ok('todos trabajaron hasta el 15/12/2026 y empezaron antes', PRECURSORES.every(p => p.hasta === '2026-12-15' && p.desde < p.hasta))
igual('el mes dicho', mesDicho('2026-07-10'), 'julio de 2026')
igual('el período del mismo año', periodoDicho('2026-07-10', '2026-12-15'), 'De julio a diciembre de 2026')
igual('…de años distintos', periodoDicho('2025-11-02', '2026-12-15'), 'De noviembre de 2025 a diciembre de 2026')
igual('…del mismo mes', periodoDicho('2026-12-01', '2026-12-15'), 'En diciembre de 2026')
igual('las veces, como se escriben en Uruguay', vecesDicho({ veces: 10094, enQue: 'consultas de precios' }), '10.094 consultas de precios')

// ---------------------------------------------------------------------------
console.log('El funko de Margarita (en el mostrador de la cafetera)')
{
  // Ivan, 15/12/2026: «adentro de la oficina tenemos que poner un funkopop de Margarita».
  const ancho = anchoDe(FUNKO_DE_MARGARITA)
  const alto = FUNKO_DE_MARGARITA.length
  sinLetrasSueltas('el funko de Margarita', FUNKO_DE_MARGARITA, COLORES_DE_MARGARITA, ancho)

  // La margarita de Tienda Inglesa (regla de marca: docs/equipo-nocturno/CONTEXTO.md y frontend/app/icon.svg): SIETE
  // pétalos alrededor de la cara y abajo ninguno, porque ahí va el palito de la «i»: el cuerpo. La primera vez salió con ocho.
  // Un pétalo es una mancha azul (el azul, su brillo y su sombra) que no toca a otra ni arriba, ni abajo, ni a los costados.
  const AZUL = new Set(['B', 'b', 'd'])
  const azul = (x: number, y: number) => AZUL.has(FUNKO_DE_MARGARITA[y]?.[x] ?? '.')
  const visto = new Set<string>()
  const petalos: { x: number; y: number; pixeles: number; brillo: boolean }[] = []
  FUNKO_DE_MARGARITA.forEach((fila, fy) => [...fila].forEach((_, fx) => {
    if (!azul(fx, fy) || visto.has(`${fx},${fy}`)) return
    const pila: [number, number][] = [[fx, fy]]
    visto.add(`${fx},${fy}`)
    const p = { x: 0, y: 0, pixeles: 0, brillo: false }
    while (pila.length) {
      const [x, y] = pila.pop()!
      p.x += x; p.y += y; p.pixeles++
      if (FUNKO_DE_MARGARITA[y][x] === 'b') p.brillo = true
      for (const [nx, ny] of [[x + 1, y], [x - 1, y], [x, y + 1], [x, y - 1]] as const) {
        if (azul(nx, ny) && !visto.has(`${nx},${ny}`)) { visto.add(`${nx},${ny}`); pila.push([nx, ny]) }
      }
    }
    petalos.push({ ...p, x: p.x / p.pixeles, y: p.y / p.pixeles })
  }))
  igual('siete pétalos, cada uno separado de los otros (la margarita de Tienda Inglesa)', petalos.length, 7)
  ok('…cada uno, un globo con su brillo (de 4 pixeles o más)', petalos.every(p => p.brillo && p.pixeles >= 4),
    JSON.stringify(petalos.map(p => [p.pixeles, p.brillo])))
  // Dónde está cada uno, mirado desde el medio de la cabeza (el medio de todo lo azul): 0° a la derecha, 90° abajo.
  const xs = petalos.map(p => p.x)
  const ys = petalos.map(p => p.y)
  const medio = { x: (Math.min(...xs) + Math.max(...xs)) / 2, y: (Math.min(...ys) + Math.max(...ys)) / 2 }
  const angulos = petalos.map(p => (Math.atan2(p.y - medio.y, p.x - medio.x) * 180) / Math.PI)
  const direcciones = {
    arriba: -90, 'arriba a la derecha': -45, derecha: 0, 'abajo a la derecha': 45, 'abajo a la izquierda': 135, izquierda: 180,
    'arriba a la izquierda': -135,
  }
  const cerca = (a: number, b: number) => Math.abs(((a - b + 540) % 360) - 180) <= 22.5
  igual('…uno en cada lugar: arriba, a los costados y en las cuatro diagonales',
    Object.entries(direcciones).filter(([, g]) => angulos.filter(a => cerca(a, g)).length !== 1).map(([n]) => n), [])
  igual('…y ninguno abajo', angulos.filter(a => cerca(a, 90)).length, 0)
  // Abajo, donde iría el octavo pétalo, sale el cuerpo rojo (el palito de la «i»), derecho hasta las piernas.
  const columna = Math.round(medio.x)
  const abajoDeLaCara = Math.max(...FUNKO_DE_MARGARITA.map((f, y) => ([...f].some((_, x) => azul(x, y)) ? y : -1))) + 1
  const palito = FUNKO_DE_MARGARITA.slice(abajoDeLaCara, abajoDeLaCara + 4).map(f => f[columna]).join('')
  ok('…abajo, de donde iría el octavo, sale el cuerpo rojo (el palito de la «i»)', /^[rR]{4}$/.test(palito), palito)

  // Una figurita de escritorio (la primera medía 15×20: más alta que la cafetera, con la cabeza más grande que la de
  // cualquiera): más baja que la cafetera, y la cabeza con los pétalos del tamaño de la de una persona (12×12; uno más
  // de ancho, para que el pétalo de arriba quede al medio).
  const filasAzules = FUNKO_DE_MARGARITA.map((f, y) => ([...f].some((_, x) => azul(x, y)) ? y : -1)).filter(y => y >= 0)
  const columnasAzules = [...Array(ancho).keys()].filter(x => FUNKO_DE_MARGARITA.some((_, y) => azul(x, y)))
  // La cabeza: lo azul y su contorno (uno más de cada lado).
  const cabeza = { w: Math.max(...columnasAzules) - Math.min(...columnasAzules) + 3, h: Math.max(...filasAzules) - Math.min(...filasAzules) + 3 }
  ok('una figurita: más baja que la cafetera', alto < CAFETERA.h, `${ancho}×${alto}; la cafetera, ${CAFETERA.h} de alto`)
  ok('…con la cabeza del tamaño de la de una persona', cabeza.w <= ANCHO_PERSONAJE + 1 && cabeza.h <= ALTO_CABEZA, `${cabeza.w}×${cabeza.h}`)
  // La cara es la bola ROJA de Tienda con anteojos de alambre: adentro de la cabeza manda el rojo sobre el dorado. Al
  // achicarla, los anteojos llegaron a tener tantos pixeles como la cara, y a 2× y 3× se veía naranja.
  let rojos = 0
  let dorados = 0
  for (let y = Math.min(...filasAzules); y <= Math.max(...filasAzules); y++) {
    for (let x = Math.min(...columnasAzules); x <= Math.max(...columnasAzules); x++) {
      const c = FUNKO_DE_MARGARITA[y][x]
      if ('rRl'.includes(c)) rojos++
      else if (c === 'g') dorados++
    }
  }
  ok('…y la cara, la bola roja de Tienda: manda el rojo sobre el dorado de los anteojos', rojos >= dorados * 1.5,
    `${rojos} rojos, ${dorados} dorados`)
  ok('…y la cabeza, lo más grande (como un funko)', cabeza.h * 3 >= alto * 2, `${cabeza.h} de ${alto}`)

  const l = new Lienzo(ANCHO, ALTO)
  pintarOficina(l, HOY, { t: 5000, noche: false })
  // Un pixel del funko, en coordenadas de la oficina (la sala va debajo de la galería).
  const de = (lienzo: Lienzo, dx: number, dy: number) => lienzo.leer(MARGARITA_EN.x + dx, MARGARITA_EN.y + dy + TECHO)
  igual('la bola de la cara, del rojo de Tienda Inglesa', de(l, 6, 3), rgba('#ee3049'))
  igual('el pétalo de arriba, del azul de Tienda Inglesa', de(l, 6, 1), rgba('#1a55a6'))
  igual('…y el de la izquierda también', de(l, 1, 6), rgba('#1a55a6'))
  igual('los anteojos, dorados', de(l, 4, 4), rgba(COLORES_DE_MARGARITA.g))
  igual('el celular, en la mano: marco oscuro, la pantalla prendida y la mano al lado', [de(l, 11, 10), de(l, 12, 11), de(l, 10, 11)],
    [rgba(CONTORNO), rgba('#ffffff'), rgba(COLORES_DE_MARGARITA.l)])
  igual('parada sobre la tapa del mostrador (abajo de los zapatos, la tapa)', de(l, 5, alto), rgba('#e6e0d6'))
  const deNoche = new Lienzo(ANCHO, ALTO)
  pintarOficina(deNoche, HOY, { t: 5000, noche: true })
  const [r, g, b] = de(deNoche, 6, 3)
  ok('de noche se vela como lo demás', r + g + b < 238 + 48 + 73, JSON.stringify([r, g, b]))

  // Dónde queda: lo que se pinta del funko, en coordenadas de la sala. No tapa la cafetera ni la taza, no se sale del
  // mostrador y está parada en la tapa, como ellas (con el funko corrido encima de algo o afuera, esto falla).
  let [izquierda, arriba, derecha, abajo] = [Infinity, Infinity, -Infinity, -Infinity]
  FUNKO_DE_MARGARITA.forEach((fila, j) => [...fila].forEach((c, i) => {
    if (c === '.' || c === ' ') return
    ;[izquierda, arriba, derecha, abajo] = [Math.min(izquierda, i), Math.min(arriba, j), Math.max(derecha, i), Math.max(abajo, j)]
  }))
  const caja: Rect = { x: MARGARITA_EN.x + izquierda, y: MARGARITA_EN.y + arriba, w: derecha - izquierda + 1, h: abajo - arriba + 1 }
  const seCruzan = (a: Rect, b: Rect) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h
  const dicha = (c: Rect) => `x ${c.x}-${c.x + c.w - 1}, y ${c.y}-${c.y + c.h - 1}`
  ok('no tapa la cafetera', !seCruzan(caja, CAFETERA), `el funko en ${dicha(caja)}; la cafetera en ${dicha(CAFETERA)}`)
  ok('…ni la taza', !seCruzan(caja, TAZA), `el funko en ${dicha(caja)}; la taza en ${dicha(TAZA)}`)
  ok('…y queda adentro del mostrador, sobre la tapa', caja.x > MOSTRADOR.x && caja.x + caja.w < MOSTRADOR.x + MOSTRADOR.w,
    `el funko en ${dicha(caja)}; el mostrador en ${dicha(MOSTRADOR)}`)
  igual('…parada en la tapa, como la cafetera y la taza (los zapatos, en la fila de arriba del mostrador)',
    [caja.y + caja.h, CAFETERA.y + CAFETERA.h, TAZA.y + TAZA.h], [MOSTRADOR.y + 1, MOSTRADOR.y + 1, MOSTRADOR.y + 1])
  // El celular, en alto (a 2x y 3x, uno apoyado parecía una caja o un vaso en el mostrador): debajo de la pantalla va el
  // marco, y entre el marco y la tapa quedan por lo menos dos filas de pared.
  const yPantalla = FUNKO_DE_MARGARITA.findIndex(f => f.includes('p'))
  const xPantalla = FUNKO_DE_MARGARITA[Math.max(0, yPantalla)].indexOf('p')
  let abajoDeLaPantalla = yPantalla
  while ('pw'.includes(FUNKO_DE_MARGARITA[abajoDeLaPantalla + 1]?.[xPantalla] || '.')) abajoDeLaPantalla++
  const marcoDeAbajo = MARGARITA_EN.y + abajoDeLaPantalla + 1
  ok('…con el celular en alto: entre el celular y la tapa, dos filas de pared por lo menos',
    yPantalla >= 0 && MOSTRADOR.y - marcoDeAbajo - 1 >= 2, `el marco de abajo en la fila ${marcoDeAbajo}; la tapa, en la ${MOSTRADOR.y}`)

  // Es de adorno: su caja no se cruza con ninguna que se toca (la gente, la biblioteca, el pizarrón, los cuadros, las
  // carpetas y los carteles), en distintos momentos y escenas, y con alguien en cada rincón del mundo.
  const enLaOficina: Rect = { ...caja, y: caja.y + TECHO }
  const conTodo = HOY.map(i => ({ ...i, entrega: true, alerta: true }))
  const escenas: [string, EnLaOficina[], boolean][] = [
    ...escenarios.map(([n, gente]) => [n, gente, false] as [string, EnLaOficina[], boolean]),
    ['almorzando', HOY, true], ['con carpetas y carteles', conTodo, false],
  ]
  // Lo que se cruza: la clave de la caja, la primera vez y cuántas veces.
  const tapan = new Map<string, { primera: string; veces: number }>()
  const mirar = (cajas: { clave: string; x: number; y: number; w: number; h: number }[], cuando: string) => {
    for (const c of cajas) {
      if (!seCruzan(c, enLaOficina)) continue
      const ya = tapan.get(c.clave)
      if (ya) ya.veces++
      else tapan.set(c.clave, { primera: cuando, veces: 1 })
    }
  }
  for (const [nombre, gente, almuerzo] of escenas) {
    for (let t = 0; t <= 90000; t += 3000) mirar(pintarOficina(new Lienzo(ANCHO, ALTO), gente, { t, noche: false, almuerzo }), `${nombre} a los ${t / 1000} s`)
  }
  const t0 = Date.parse('2026-12-16T13:00:00Z')
  const ubicados = ubicar(todos('descansando'))
  for (const rincon of Object.keys(ESPACIOS)) {
    const lugares = enElMundo(ubicados, { sofia: { pasos: [{ desde: new Date(t0).toISOString(), rincon, actividad: 'cafe' }] } }, t0)
    mirar(pintarOficina(new Lienzo(ANCHO, ALTO), HOY, { t: 0, noche: false, lugares }), `con alguien en ${rincon}`)
  }
  igual('es de adorno: su caja no se cruza con nada que se toca (en distintos momentos, escenas y rincones)',
    [...tapan].map(([clave, { primera, veces }]) => `${clave}, ${primera}${veces > 1 ? ` y ${veces - 1} veces más` : ''}`), [])

  // Nadie se para ni camina encima de ella: ni en un rincón, ni en un paseo, ni por los caminos del mundo.
  const encima = (x: number, arriba: number, abajo: number) =>
    x < MARGARITA_EN.x + ancho && x + ANCHO_PERSONAJE > MARGARITA_EN.x && arriba < MARGARITA_EN.y + alto && abajo > MARGARITA_EN.y
  // De pie en un punto del camino: los pies ahí y la cabeza (con el pelo más alto) arriba.
  const pisa = ([x, y]: readonly [number, number]) => encima(x, y - ALTO_PARADO - 2, y)
  const tramos = (pasos: readonly (readonly [number, number])[]) => {
    const puntos: [number, number][] = []
    for (let i = 1; i < pasos.length; i++) {
      const [x0, y0] = pasos[i - 1]
      const [x1, y1] = pasos[i]
      const n = Math.abs(x1 - x0) + Math.abs(y1 - y0)
      for (let k = 0; k <= n; k++) puntos.push([Math.round(x0 + ((x1 - x0) * k) / (n || 1)), Math.round(y0 + ((y1 - y0) * k) / (n || 1))])
    }
    return puntos
  }
  const rinconesEncima = Object.entries(ESPACIOS).filter(([, e]) => encima(e.x, e.y - 2, e.y + ALTO_PARADO)).map(([n]) => n)
  igual('ningún rincón queda encima de ella', rinconesEncima, [])
  const paseosEncima = Object.entries(PASEOS).filter(([, p]) => tramos(p.pasos).some(pisa)).map(([n]) => n)
  igual('ningún paseo pasa por encima de ella', paseosEncima, [])
  const espacios = Object.values(ESPACIOS)
  let caminosEncima = 0
  for (const a of espacios) for (const b of espacios) if (tramos(camino(a, b)).some(pisa)) caminosEncima++
  igual('ningún camino de un rincón a otro pasa por encima de ella', caminosEncima, 0)
}

console.log('La cafetera y la taza (en el mostrador)')
{
  // Antes había dos tazas flotando sobre la pared; ahora va una, apoyada en la tapa a la izquierda de la cafetera.
  const l = new Lienzo(ANCHO, ALTO)
  pintarOficina(l, HOY, { t: 5000, noche: false })
  const en = (x: number, y: number) => l.leer(x, y + TECHO)
  const esquinas = (c: Rect) => [en(c.x, c.y), en(c.x + c.w - 1, c.y), en(c.x, c.y + c.h - 1), en(c.x + c.w - 1, c.y + c.h - 1)]
  igual('la cafetera está donde dice CAFETERA (el contorno, en las cuatro esquinas)', esquinas(CAFETERA), Array(4).fill(rgba(CONTORNO)))
  igual('…y el mostrador donde dice MOSTRADOR', esquinas(MOSTRADOR), Array(4).fill(rgba(CONTORNO)))
  igual('la taza, apoyada en la tapa: su fila de abajo es la de arriba del mostrador', TAZA.y + TAZA.h - 1, MOSTRADOR.y)
  ok('…a la izquierda de la cafetera, sin tocarla', TAZA.x + TAZA.w <= CAFETERA.x, `la taza termina en ${TAZA.x + TAZA.w - 1}; la cafetera empieza en ${CAFETERA.x}`)
  ok('…adentro del mostrador', TAZA.x > MOSTRADOR.x && TAZA.x + TAZA.w < MOSTRADOR.x + MOSTRADOR.w)
  igual('…y se ve donde dice TAZA: el blanco adentro y el contorno abajo', [en(TAZA.x + 1, TAZA.y), en(TAZA.x, TAZA.y + TAZA.h - 1)],
    [rgba('#f8f4ec'), rgba(CONTORNO)])
}

// «Ya lo leí» del cartel rojo (Ivan, 29/12/2026: «una vez lo leo, basta»).
{
  ok('el superadmin saca el cartel', puedeSacarElCartel({ is_superuser: true, permissions: [] }))
  ok('…un admin también', puedeSacarElCartel({ permissions: ['platform.admin'] }))
  ok('…y la cuenta de agente', puedeSacarElCartel({ permissions: ['escuadron.contar'] }))
  ok('con solo la oficina, no', !puedeSacarElCartel({ permissions: ['escuadron.oficina'] }))
  ok('sin usuario, no', !puedeSacarElCartel(null))

  const alerta = { texto: 'No se pudo leer: Botiga', en: '2026-12-29T07:55:00-03:00' }
  const oficina = { integrantes: [{ clave: 'valentina', estado: 'trabajando', que_hace: 'Campañas', alerta },
    { clave: 'sofia', estado: 'descansando', que_hace: '', alerta }] }
  const sin = sinElCartel(oficina, 'valentina')
  igual('saca solo el de ese agente', sin?.integrantes.map(i => i.alerta), [null, alerta])
  igual('…sin tocar lo que está haciendo', sin?.integrantes[0].que_hace, 'Campañas')
  igual('…ni la oficina de antes', oficina.integrantes[0].alerta, alerta)
  const conLoNuevo = sinElCartel(oficina, 'valentina', { clave: 'valentina', estado: 'descansando', que_hace: 'Listo', alerta })
  igual('con lo que contestó el servidor, ese en su lugar y sin cartel',
    [conLoNuevo?.integrantes[0].estado, conLoNuevo?.integrantes[0].alerta], ['descansando', null])
  igual('sin oficina, nada', sinElCartel(null, 'valentina'), null)
}

laLecturaDeLaRespuesta().then(() => {
  if (fallos) {
    console.log(`\n${fallos} prueba(s) fallaron`)
    process.exit(1)
  }
  console.log('\nescuadron: todo bien')
}, e => {
  console.log('FALLA inesperada', e)
  process.exit(1)
})
