/**
 * Las pruebas de la oficina del Escuadrón (14/12/2026): el dibujo (las
 * grillas, las letras, dónde está cada uno, a quién se toca) y la
 * conversación (el stream, el historial, los bloques, el saludo, los errores).
 * Sin navegador: `npm run test:escuadron`.
 */
import { Lienzo, LETRAS_QUE_HAY, anchoDe, anchoDelTexto, escribir, rgba, textoPixel, type Grilla, type Paleta } from './pintor'
import {
  ANCHO_PERSONAJE, ANTEOJOS, AURICULARES, BARBA, BRAZO_ARRIBA, CARA, EN_LAS_MANOS, MANO, OJOS_CERRADOS, PELO_DE_ESPALDA, PELO_DE_FRENTE,
  PERSONAJES, PERSONAJE_DE, PIERNAS, PIERNAS_SENTADO, TORSO, TORSO_DE_ESPALDA, TORSO_DE_ESPALDA_BRAZO_ARRIBA, paletaDe, paletaDeLoQueTiene,
  shade,
} from './arte'
import { ALTO, ANCHO, esDeNoche, escritorioDe, pintarOficina, pintarRetrato, quienEstaEn, ubicar, type EnLaOficina } from './escena'
import {
  DICHOS, MAX_HISTORIAL, MAX_MENSAJE, bloquesDeTexto, dichoDeError, fuentesValidas, historialParaElServidor, leerEventos, leerRespuesta,
  nombreDePila, saludo, sinMarkdown, type LectorDeBytes, type Mensaje,
} from './chat'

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
sinLetrasSueltas('los ojos cerrados', OJOS_CERRADOS, pal, ANCHO_PERSONAJE)
for (const [peinado, capa] of Object.entries(PELO_DE_FRENTE)) sinLetrasSueltas(`el pelo ${peinado}`, capa.grilla, pal, ANCHO_PERSONAJE)
for (const [peinado, capa] of Object.entries(PELO_DE_ESPALDA)) sinLetrasSueltas(`el pelo ${peinado} de espaldas`, capa.grilla, pal, ANCHO_PERSONAJE)
for (const [nombre, capa] of [['los anteojos', ANTEOJOS], ['la barba', BARBA], ['los auriculares', AURICULARES]] as const) {
  sinLetrasSueltas(nombre, capa.grilla, pal, ANCHO_PERSONAJE)
}
for (const [nombre, g] of [['el torso', TORSO], ['el torso de espaldas', TORSO_DE_ESPALDA], ['el torso con el brazo arriba', TORSO_DE_ESPALDA_BRAZO_ARRIBA],
  ['las piernas', PIERNAS], ['las piernas sentado', PIERNAS_SENTADO]] as const) {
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
  igual(`${nombre}: ocho cajas, una por integrante`, cajas.map(c => c.clave).sort(), [...CLAVES].sort())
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
