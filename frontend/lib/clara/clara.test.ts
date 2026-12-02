/**
 * Clara, lo que se puede probar sin navegador (lib/clara): las frases, la
 * boca, la voz (y su cola), el stream (y su lectura), los estados, el oído y
 * lo que dice sin la IA.
 *
 *     npm run test:clara
 */
import { MAX_FRASE, limpiarParaHablar, partirEnFrases, sinMarkdown } from './frases'
import {
  BOCAS, acercar, bocaPath, calibrar, lineaDeVisemas, medidas, msDeIndice, unidadesDeFrase, visemaDeLetra, visemaEn,
  type Boca, type Visema,
} from './visemas'
import { elegirVoz, normalizarIdioma, trasUnErrorDeVoz, vocesEnCastellano, type VozLike } from './voces'
import { historialParaClara, leerEventos, leerRespuesta, type LectorDeBytes, type MensajeClara } from './eventos'
import {
  EXPRESIONES, caraDe, esSoloMiNombre, puedeArrancarSola, siguiente, turnoValido,
  type CondicionesParaArrancar, type EstadoClara,
} from './estado'
import {
  CUENTA_NUEVA, MAX_REINICIOS_POR_MINUTO, REINICIO_MS, alCortarseLaEscucha, problemaDelMicrofono, seguirEscuchando,
  type CuentaDeReinicios,
} from './oido'
import { DICHOS, dichoDeError, nombreDePila, primerSaludo, saludoDeNuevo } from './dichos'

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

// ---------------------------------------------------------------------------
console.log('Las frases')

igual('corta después del punto si sigue una mayúscula', partirEnFrases('Hola, Ivan. Soy Clara'),
  { frases: ['Hola, Ivan.'], resto: 'Soy Clara' })
igual('si termina justo en el signo, espera', partirEnFrases('Hola, Ivan.'), { frases: [], resto: 'Hola, Ivan.' })
igual('con final, lo que queda sale', partirEnFrases('Hola, Ivan. Soy Clara', true).frases, ['Hola, Ivan.', 'Soy Clara'])
for (const texto of [
  'Hablá con el Sr. López del local.',
  'Subió un 3.5 por ciento.',
  'Son 1.500 cenefas en total.',
  'Hay cosas, p. ej. las tarjetas.',
  'Cenefas, precios, etc. y lo demás.',
  'Lo firmó J. Pérez ayer.',
  'Lo dijo la Dra. Gómez.',
]) {
  igual(`no corta en «${texto}»`, partirEnFrases(texto, true).frases, [texto])
}
igual('corta en las preguntas y exclamaciones', partirEnFrases('¿Querés? ¡Listo! Te cuento.', true).frases,
  ['¿Querés?', '¡Listo!', 'Te cuento.'])
igual('corta antes de un número', partirEnFrases('Somos ocho. 3 trabajan de día.', true).frases,
  ['Somos ocho.', '3 trabajan de día.'])
igual('no corta si sigue una minúscula', partirEnFrases('Este… quiero saber algo.', true).frases, ['Este… quiero saber algo.'])
igual('los puntos suspensivos sí cortan', partirEnFrases('Bueno... Te cuento.', true).frases, ['Bueno...', 'Te cuento.'])
igual('un renglón nuevo corta', partirEnFrases('Primero esto\nDespués aquello', true).frases, ['Primero esto', 'Después aquello'])
igual('la comilla de cierre va con su frase', partirEnFrases('Dijo «listo.» Y se fue.', true).frases, ['Dijo «listo.»', 'Y se fue.'])

const larga = ('una palabra más ' + 'y otra '.repeat(34)).trim() + '.'
ok('la frase larga mide unos 250', larga.length >= 250 && larga.length < 260, String(larga.length))
const enDos = partirEnFrases(larga, true).frases
ok('una frase de 250 caracteres sale en dos', enDos.length === 2 && enDos.every(f => f.length <= MAX_FRASE),
  JSON.stringify(enDos.map(f => f.length)))
igual('…y no se pierde nada', enDos.join(' '), larga)
const conComa = 'a'.repeat(30) + ', ' + 'b'.repeat(40) + ', después sigue la primera frase. Y otra.'
igual('la primera frase se corta en la primera coma después de 60', partirEnFrases(conComa, true, true).frases,
  ['a'.repeat(30) + ', ' + 'b'.repeat(40) + ',', 'después sigue la primera frase.', 'Y otra.'])
igual('…y si no es la primera, no', partirEnFrases(conComa, true, false).frases,
  ['a'.repeat(30) + ', ' + 'b'.repeat(40) + ', después sigue la primera frase.', 'Y otra.'])

/** Lo que hace la voz: va juntando los trozos y diciendo las frases que se completan. */
function deAPedazos(trozos: string[]): string[] {
  const dichas: string[] = []
  let resto = ''
  for (const t of trozos) {
    const r = partirEnFrases(resto + t, false, dichas.length === 0)
    dichas.push(...r.frases)
    resto = r.resto
  }
  dichas.push(...partirEnFrases(resto, true, dichas.length === 0).frases)
  return dichas
}
igual('de a pedazos da lo mismo que entero', deAPedazos(['Ho', 'la. So', 'y Clara.']), partirEnFrases('Hola. Soy Clara.', true, true).frases)
const respuesta = 'Somos ocho en el Escuadrón Lechuza: Sofía, Martina, Lucía, Tomás, Bruno, Ramiro, Valentina y yo, Clara. ' +
  'Trabajamos de noche, de dos a cinco. ¿Querés saber algo más? Hablá con el Sr. López, que tiene 3.5 kilos ' +
  'de cenefas, p. ej. las del 1.500. ¡Listo! ' + 'Y una frase bien larga que no termina nunca '.repeat(6) + 'hasta acá.'
const entera = partirEnFrases(respuesta, true, true).frases
let semilla = 7
const azar = () => { semilla = (semilla * 48271) % 2147483647; return semilla / 2147483647 }
for (let vuelta = 0; vuelta < 30; vuelta++) {
  const trozos: string[] = []
  for (let i = 0; i < respuesta.length;) {
    const largo = 1 + Math.floor(azar() * 12)
    trozos.push(respuesta.slice(i, i + largo))
    i += largo
  }
  const dichas = deAPedazos(trozos)
  if (JSON.stringify(dichas) !== JSON.stringify(entera)) {
    igual(`de a pedazos al azar (vuelta ${vuelta})`, dichas, entera)
    break
  }
  if (vuelta === 29) ok('30 cortes al azar dan lo mismo que el texto entero', true)
}

console.log('Lo que se dice en voz alta')
igual('sin negritas', limpiarParaHablar('**Hola**, soy __Clara__.'), 'Hola, soy Clara.')
igual('sin viñetas', limpiarParaHablar('- Primero esto\n- Después aquello'), 'Primero esto Después aquello')
igual('el link se dice por su nombre', limpiarParaHablar('Andá al [Calendario](/calendario) y listo.'), 'Andá al Calendario y listo.')
igual('un link suelto desaparece', limpiarParaHablar('Mirá https://ejemplo.invalid/a ahora.'), 'Mirá ahora.')
igual('una ruta suelta desaparece', limpiarParaHablar('Está en /redexpres/mi-pedido para vos.'), 'Está en para vos.')
igual('un emoji desaparece', limpiarParaHablar('¡Listo! 🎉👍'), '¡Listo!')
igual('los dólares se dicen', limpiarParaHablar('Cuesta U$S 120 por mes.'), 'Cuesta 120 dólares por mes.')
igual('sin títulos', limpiarParaHablar('# Hola\nTexto'), 'Hola Texto')
igual('lo que se muestra va sin las marcas', sinMarkdown('**Hola**, [mirá](/x).'), 'Hola, mirá.')

// ---------------------------------------------------------------------------
console.log('La boca')
const visemas = (t: string) => lineaDeVisemas(t).map(x => x.visema)
igual('mamá', visemas('mamá'), ['cerrada', 'a', 'cerrada', 'a'])
igual('la h de «hola» no suma', visemas('hola'), ['o', 'consonante', 'a'])
igual('la u de «queso» no suma', visemas('queso'), ['consonante', 'e', 'consonante', 'o'])
igual('la u de «guiso» no suma', visemas('guiso'), ['consonante', 'i', 'consonante', 'o'])
igual('la ü de «pingüino» sí', visemas('güi'), ['consonante', 'u', 'i'])
igual('café termina en e, con su f', visemas('café'), ['consonante', 'a', 'f', 'e'])
igual('la y sola es i; antes de vocal, consonante', [visemaDeLetra('y', ' '), visemaDeLetra('y', 'o')], ['i', 'consonante'])
igual('espacio y signos son pausas', [visemaDeLetra(' '), visemaDeLetra(','), visemaDeLetra('?')], ['pausa', 'pausa', 'pausa'])
igual('números y otras letras, consonante', [visemaDeLetra('7'), visemaDeLetra('ñ'), visemaDeLetra('R')], ['consonante', 'consonante', 'consonante'])
const coma = lineaDeVisemas('a, a')
ok('la coma es una pausa larga', coma[1].hasta - coma[1].desde > 2 * (coma[0].hasta - coma[0].desde))
const punto = lineaDeVisemas('a. a')
ok('el punto, más larga todavía', punto[1].hasta - punto[1].desde > coma[1].hasta - coma[1].desde)
const linea = lineaDeVisemas('Hola, soy Clara.')
ok('los tramos empiezan en 0 y son contiguos', linea[0].desde === 0 && linea.every((t, i) => i === 0 || t.desde === linea[i - 1].hasta))
const total = (ms: number) => { const l = lineaDeVisemas('Hola, soy Clara.', ms); return l[l.length - 1].hasta }
ok('dura más con más ms por unidad', total(80) > total(62))
ok('«Hola, soy Clara.» dura alrededor de 1,25 s', total(62) > 1100 && total(62) < 1400, String(total(62)))
ok('las unidades de la frase', Math.abs(unidadesDeFrase('Hola, soy Clara.') * 62 - total(62)) < 0.001)
igual('antes de empezar y después de terminar, reposo', [visemaEn(linea, -1), visemaEn(linea, total(62) + 1)], ['reposo', 'reposo'])
igual('en el medio, el del tramo', visemaEn(linea, (linea[2].desde + linea[2].hasta) / 2), linea[2].visema)
igual('sin línea, reposo', visemaEn([], 10), 'reposo')
igual('el índice 0 es el ms 0', msDeIndice(linea, 0), 0)
ok('crece con el índice', msDeIndice(linea, 5) > msDeIndice(linea, 2) && msDeIndice(linea, 10) > msDeIndice(linea, 5))
ok('se calibra con lo que tardó, entre 35 y 110', calibrar(62, 20 * 100, 20) > 62 && calibrar(62, 1, 20) >= 35 && calibrar(100, 99999, 1) <= 110)
igual('sin datos no cambia', calibrar(62, 0, 0), 62)

const todos = Object.keys(BOCAS) as Visema[]
for (const v of todos) {
  const p = bocaPath(BOCAS[v])
  ok(`la boca «${v}» se dibuja bien`, [p.labios, p.interior, p.dientes].every(d => !d.includes('NaN')) && p.labios.startsWith('M')
    && (p.interior === '' || p.interior.startsWith('M')), JSON.stringify(p))
}
igual('cerrada y en reposo no hay interior', [bocaPath(BOCAS.cerrada).interior, bocaPath(BOCAS.reposo).interior], ['', ''])
ok('la a es más alta que la e', medidas(BOCAS.a).alto > medidas(BOCAS.e).alto)
ok('la u es más angosta que la i', medidas(BOCAS.u).ancho < medidas(BOCAS.i).ancho)
ok('la a tiene dientes y la f también', bocaPath(BOCAS.a).dientes !== '' && bocaPath(BOCAS.f).dientes !== '')
igual('los números tienen un decimal', /^M\d+\.\d \d+\.\d Q/.test(bocaPath(BOCAS.e).labios), true)

const desde: Boca = BOCAS.reposo
const hasta: Boca = BOCAS.a
igual('con dt 0 no se mueve', acercar(desde, hasta, 0), desde)
igual('con dt grande llega', acercar(desde, hasta, 5000), hasta)
let b = desde
let nuncaSePasa = true
for (let i = 0; i < 200; i++) {
  b = acercar(b, hasta, 1 + (i % 7) * 5)
  if (b.apertura > hasta.apertura + 1e-9 || b.apertura < desde.apertura - 1e-9) nuncaSePasa = false
}
ok('nunca se pasa', nuncaSePasa)
ok('da lo mismo en dos pasos que en uno', Math.abs(acercar(acercar(desde, hasta, 10), hasta, 10).apertura - acercar(desde, hasta, 20).apertura) < 1e-9)

// ---------------------------------------------------------------------------
console.log('La voz')
const voz = (name: string, lang: string): VozLike => ({ name, lang, voiceURI: name })
const valentinaUY = voz('Microsoft Valentina Online (Natural) - Spanish (Uruguay)', 'es-UY')
const elenaAR = voz('Microsoft Elena Online (Natural) - Spanish (Argentina)', 'es-AR')
const tomasAR = voz('Microsoft Tomas Online (Natural) - Spanish (Argentina)', 'es-AR')
const helenaES = voz('Microsoft Helena - Spanish (Spain)', 'es-ES')
const inglesa = voz('Google UK English Female', 'en-GB')
igual('es-UY mujer le gana a es-AR mujer', elegirVoz([elenaAR, valentinaUY])?.name, valentinaUY.name)
igual('es-ES mujer le gana a es-AR varón', elegirVoz([tomasAR, helenaES])?.name, helenaES.name)
const sinNatural = voz('Microsoft Elena - Spanish (Argentina)', 'es-AR')
igual('una «Natural» le gana a la misma sin «Natural»', elegirVoz([sinNatural, elenaAR])?.name, elenaAR.name)
igual('es_AR cuenta como es-AR', normalizarIdioma('es_AR'), 'es-AR')
igual('…y puntúa igual', elegirVoz([voz('Elena', 'es_AR'), voz('Laura', 'es-ES')])?.name, 'Elena')
igual('la elegida en Ajustes gana si existe', elegirVoz([valentinaUY, tomasAR], tomasAR.voiceURI)?.name, tomasAR.name)
igual('si ya no está, se ignora', elegirVoz([valentinaUY, tomasAR], 'una que ya no existe')?.name, valentinaUY.name)
igual('una elegida que no es en castellano no cuenta', elegirVoz([valentinaUY, inglesa], inglesa.voiceURI)?.name, valentinaUY.name)
igual('sin castellano, ninguna', elegirVoz([inglesa]), null)
igual('las de castellano, de la mejor a la peor', vocesEnCastellano([inglesa, tomasAR, helenaES, valentinaUY]).map(v => v.lang),
  ['es-UY', 'es-ES', 'es-AR'])
igual('«Google español» es de mujer', elegirVoz([voz('Google español', 'es-ES'), voz('Microsoft Pablo - Spanish (Spain)', 'es-ES')])?.name,
  'Google español')

console.log('La cola de la voz')
igual('«not-allowed»: queda bloqueada hasta un toque', trasUnErrorDeVoz('not-allowed'), 'bloquear')
// Los cortes de Clara sueltan los avisos antes de cancelar: estos llegan solo
// por un corte de afuera (una llamada, Siri). Si la cola se quedara esperando,
// la página seguiría en «Hablando» con el micrófono apagado.
igual('«interrupted» y «canceled»: esa frase terminó, sigue la cola',
  [trasUnErrorDeVoz('interrupted'), trasUnErrorDeVoz('canceled')], ['seguir', 'seguir'])
igual('cualquier otro error, también sigue', [trasUnErrorDeVoz('synthesis-failed'), trasUnErrorDeVoz('')], ['seguir', 'seguir'])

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

const m = (id: number, rol: 'persona' | 'clara', texto: string, extra: Partial<MensajeClara> = {}): MensajeClara => ({ id, rol, texto, ...extra })
const conversacion = [
  m(1, 'clara', '¡Hola, Ana!', { origen: 'local' }),
  m(2, 'persona', '¿Quiénes son?'),
  m(3, 'clara', 'Somos ocho.'),
  m(4, 'clara', 'No te escuché bien.', { origen: 'local' }),
  m(5, 'persona', '   '),
  m(6, 'persona', '¿Y cuándo trabajan?'),
]
igual('el historial: sin lo de la pantalla, sin vacíos y sin la pregunta nueva', historialParaClara(conversacion),
  [{ rol: 'user', texto: '¿Quiénes son?' }, { rol: 'assistant', texto: 'Somos ocho.' }])
const muchos = Array.from({ length: 30 }, (_, i) => m(i, i % 2 ? 'clara' : 'persona', `t${i}`))
igual('hasta 10, los últimos', historialParaClara(muchos).map(t => t.texto), Array.from({ length: 10 }, (_, i) => `t${i + 19}`))
igual('cada uno con el tope del servidor', historialParaClara([m(1, 'clara', 'x'.repeat(5000)), m(2, 'persona', 'y')])[0].texto.length, 2000)

// ---------------------------------------------------------------------------
console.log('Los estados')
const voz_ = { conversando: true }
const escrito = { conversando: false }
igual('inicio + EMPEZAR → escuchando', siguiente('inicio', 'EMPEZAR', voz_), 'escuchando')
igual('en pausa + EMPEZAR → escuchando', siguiente('en_pausa', 'EMPEZAR', voz_), 'escuchando')
igual('el primer toque saluda: inicio + SALUDAR → hablando', siguiente('inicio', 'SALUDAR', voz_), 'hablando')
igual('…y al terminar el saludo escucha', siguiente(siguiente('inicio', 'SALUDAR', voz_), 'TERMINO_DE_HABLAR', voz_), 'escuchando')
igual('escuchando no vuelve a saludar', siguiente('escuchando', 'SALUDAR', voz_), 'escuchando')
igual('escuchando + OYO_TURNO → pensando', siguiente('escuchando', 'OYO_TURNO', voz_), 'pensando')
for (const e of ['PAUSAR', 'INACTIVIDAD', 'OCULTA'] as const) igual(`escuchando + ${e} → en pausa`, siguiente('escuchando', e, voz_), 'en_pausa')
igual('pensando + PRIMERA_FRASE → hablando', siguiente('pensando', 'PRIMERA_FRASE', voz_), 'hablando')
for (const e of ['CANCELAR', 'CALLAR'] as const) {
  igual(`pensando + ${e}, conversando → escuchando`, siguiente('pensando', e, voz_), 'escuchando')
  igual(`hablando + ${e}, conversando → escuchando`, siguiente('hablando', e, voz_), 'escuchando')
  igual(`hablando + ${e}, escrito → en pausa`, siguiente('hablando', e, escrito), 'en_pausa')
}
igual('hablando + TERMINO_DE_HABLAR, conversando por voz → escuchando', siguiente('hablando', 'TERMINO_DE_HABLAR', voz_), 'escuchando')
igual('hablando + TERMINO_DE_HABLAR, si se escribió → en pausa', siguiente('hablando', 'TERMINO_DE_HABLAR', escrito), 'en_pausa')
igual('pensando + ERROR → hablando (dice el error)', siguiente('pensando', 'ERROR', voz_), 'hablando')
for (const e of ['inicio', 'escuchando', 'pensando', 'hablando', 'en_pausa'] as EstadoClara[]) {
  igual(`${e} + OCULTA → en pausa`, siguiente(e, 'OCULTA', voz_), 'en_pausa')
}
igual('sin oído, lo quieto es «sin oído»', siguiente('hablando', 'TERMINO_DE_HABLAR', { conversando: false, sinOido: true }), 'sin_oido')
igual('sin oído, EMPEZAR no hace nada', siguiente('sin_oido', 'EMPEZAR', { conversando: false, sinOido: true }), 'sin_oido')
igual('escribir desde sin oído → pensando', siguiente('sin_oido', 'ESCRIBIO', escrito), 'pensando')
igual('descansando no se mueve', siguiente('descansando', 'EMPEZAR', voz_), 'descansando')
igual('lo que no aplica deja todo igual', siguiente('inicio', 'TERMINO_DE_HABLAR', voz_), 'inicio')

const todas: CondicionesParaArrancar = { hayOido: true, microfono: 'granted', tocoAntes: true, escucharAlEntrar: true, activa: true }
igual('arranca sola con las cinco', puedeArrancarSola(todas), true)
igual('sin oído, no', puedeArrancarSola({ ...todas, hayOido: false }), false)
igual('sin saber si hay oído, no', puedeArrancarSola({ ...todas, hayOido: null }), false)
igual('sin el micrófono permitido, no', puedeArrancarSola({ ...todas, microfono: 'prompt' }), false)
igual('si no se sabe del micrófono, no', puedeArrancarSola({ ...todas, microfono: 'desconocido' }), false)
igual('sin un toque antes, no', puedeArrancarSola({ ...todas, tocoAntes: false }), false)
igual('con el ajuste apagado, no', puedeArrancarSola({ ...todas, escucharAlEntrar: false }), false)
igual('apagada, no', puedeArrancarSola({ ...todas, activa: false }), false)

igual('«eh», «mmm» y un espacio no son un turno', [turnoValido('eh'), turnoValido('mmm'), turnoValido(' '), turnoValido('Eh…')],
  [false, false, false, false])
igual('«hola» sí', turnoValido('hola'), true)
igual('«este… quiero saber» sí', turnoValido('este… quiero saber'), true)
// Clara suele ofrecer seguir («¿Querés que te cuente más?»): «Bueno» solo es un sí.
igual('«Bueno» solo sí es un turno', [turnoValido('Bueno'), turnoValido('bueno.'), turnoValido('Bueno, dale')], [true, true, true])
igual('«o sea», «eh, este» y «mmm… eh» no', [turnoValido('o sea'), turnoValido('eh, este'), turnoValido('mmm… eh')], [false, false, false])
igual('un solo carácter no', [turnoValido('a'), turnoValido('¿')], [false, false])
igual('si solo la nombran', [esSoloMiNombre('Clara'), esSoloMiNombre('¿Clara?'), esSoloMiNombre('che, Clara'), esSoloMiNombre('Clara, ¿quiénes son?')],
  [true, true, true, false])

igual('las caras de cada estado', (['inicio', 'escuchando', 'pensando', 'hablando', 'en_pausa', 'descansando', 'sin_oido'] as EstadoClara[])
  .map(e => caraDe(e)), ['inicio', 'escuchando', 'pensando', 'hablando', 'inicio', 'descansando', 'inicio'])
igual('con un error, preocupada', caraDe('hablando', true), 'error')
ok('escuchando, la cabeza inclinada y las cejas arriba', EXPRESIONES.escuchando.cabeza < 0 && EXPRESIONES.escuchando.cejaIzq.y < 0)
ok('pensando mira arriba a la derecha', EXPRESIONES.pensando.mirada.x > 0 && EXPRESIONES.pensando.mirada.y < 0)
ok('pensando, una ceja más arriba que la otra', EXPRESIONES.pensando.cejaIzq.y !== EXPRESIONES.pensando.cejaDer.y)

// ---------------------------------------------------------------------------
console.log('El oído: cuando el navegador corta la escucha')
const T0 = 1_000_000
igual('con una pregunta pendiente, es el fin del turno', alCortarseLaEscucha('  ¿Quiénes son?  ', null, CUENTA_NUEVA, T0),
  { que: 'turno', texto: '¿Quiénes son?' })
igual('«Bueno» pendiente también es un turno', alCortarseLaEscucha('Bueno', null, CUENTA_NUEVA, T0), { que: 'turno', texto: 'Bueno' })
// Safari y Chrome de Android cortan después de cada frase: con solo «eh»
// pendiente, el micrófono no puede quedar apagado diciendo «Te escucho».
for (const pendiente of ['', 'eh…', 'mmm', 'este', 'o sea', 'a']) {
  igual(`con «${pendiente}» pendiente, vuelve a escuchar a los ${REINICIO_MS} ms`,
    alCortarseLaEscucha(pendiente, null, CUENTA_NUEVA, T0),
    { que: 'reiniciar', esperaMs: REINICIO_MS, cuenta: { reinicios: [T0], reintentosDeRed: 0 } })
}
igual('…aunque haya venido con «no se escuchó nada» (no se cuenta)', alCortarseLaEscucha('eh', 'no-speech', CUENTA_NUEVA, T0),
  { que: 'reiniciar', esperaMs: REINICIO_MS, cuenta: CUENTA_NUEVA })
for (const codigo of ['not-allowed', 'service-not-allowed', 'audio-capture']) {
  igual(`«${codigo}»: se pausa sin reintentar`, seguirEscuchando(codigo, CUENTA_NUEVA, T0), { que: 'pausar', motivo: 'error' })
}
igual('…aunque haya una pregunta pendiente, primero se manda', alCortarseLaEscucha('¿Quiénes son?', 'not-allowed', CUENTA_NUEVA, T0).que, 'turno')

/** Corta `veces` veces seguidas, cada `cada` ms, y devuelve lo último que decidió. */
function cortesSeguidos(codigo: string | null, veces: number, cada: number) {
  let cuenta: CuentaDeReinicios = CUENTA_NUEVA
  const decisiones: ReturnType<typeof alCortarseLaEscucha>[] = []
  for (let i = 0; i < veces; i++) {
    const d = alCortarseLaEscucha('eh', codigo, cuenta, T0 + i * cada)
    decisiones.push(d)
    if (d.que === 'reiniciar') cuenta = d.cuenta
  }
  return decisiones
}
const sinRed = cortesSeguidos('network', 4, 1000)
igual('sin conexión: 3 reintentos, a 1, 2 y 4 s', sinRed.slice(0, 3).map(d => d.que === 'reiniciar' && d.esperaMs), [1000, 2000, 4000])
igual('…y el cuarto se pausa', sinRed[3], { que: 'pausar', motivo: 'error' })
const enBucle = cortesSeguidos(null, MAX_REINICIOS_POR_MINUTO + 1, 1000)
ok(`${MAX_REINICIOS_POR_MINUTO} reinicios en un minuto, sí`, enBucle.slice(0, MAX_REINICIOS_POR_MINUTO).every(d => d.que === 'reiniciar'))
igual('…el siguiente es un bucle: se pausa', enBucle[MAX_REINICIOS_POR_MINUTO], { que: 'pausar', motivo: 'reintentos' })
igual('separados por más de un minuto, no es un bucle', cortesSeguidos(null, 12, 13_000).every(d => d.que === 'reiniciar'), true)
igual('«no se escuchó nada» no cuenta para el tope', cortesSeguidos('no-speech', 20, 100).every(d => d.que === 'reiniciar'), true)
igual('no toca la cuenta que recibe', (() => {
  const cuenta: CuentaDeReinicios = { reinicios: [T0 - 1000], reintentosDeRed: 1 }
  seguirEscuchando(null, cuenta, T0)
  seguirEscuchando('network', cuenta, T0)
  return cuenta
})(), { reinicios: [T0 - 1000], reintentosDeRed: 1 })

igual('los problemas del micrófono, con palabras de Clara',
  ['not-allowed', 'service-not-allowed', 'audio-capture', 'network', 'bad-grammar'].map(problemaDelMicrofono),
  ['sin_permiso', 'no_deja', 'sin_microfono', 'sin_conexion', 'se_corto'])
igual('«no se escuchó nada», un corte de la página o nada no son un problema',
  [problemaDelMicrofono('no-speech'), problemaDelMicrofono('aborted'), problemaDelMicrofono(null)], [null, null, null])

// ---------------------------------------------------------------------------
console.log('Lo que dice sin la IA')
igual('el nombre de pila', [nombreDePila('Ivan Casavieja'), nombreDePila('  '), nombreDePila(null)], ['Ivan', '', ''])
ok('el primer saludo, con el nombre', primerSaludo('Ivan').startsWith('¡Hola, Ivan! Soy Clara'))
ok('sin nombre, igual', primerSaludo('').startsWith('¡Hola! Soy Clara'))
igual('de nuevo', saludoDeNuevo('Ivan'), '¡Hola de nuevo, Ivan! Te escucho.')
igual('los errores', [dichoDeError(503), dichoDeError(422), dichoDeError(403), dichoDeError(null), dichoDeError(500)],
  [DICHOS.descansando, DICHOS.noTeEscuche, DICHOS.sinPermiso, DICHOS.sinConexion, DICHOS.algoSalioMal])
igual('el tope del día dice la frase del servidor', dichoDeError(429, 'Por hoy ya hablamos un montón. Mañana seguimos.'),
  'Por hoy ya hablamos un montón. Mañana seguimos.')
igual('el de por minuto no trae frase', dichoDeError(429, null), DICHOS.muyRapido)
ok('nada de mails', !/[\w.+-]+@[\w-]+\.[\w.]+/.test(JSON.stringify(DICHOS) + primerSaludo('Ana') + saludoDeNuevo('Ana')))

// ---------------------------------------------------------------------------
/** Un lector de mentira: da los bytes en los pedazos que digan los cortes, o tira en el pedazo `tiraEn` (como un pedido abortado). */
function lectorDe(texto: string, cortes: number[] = [], tiraEn = -1) {
  const bytes = new TextEncoder().encode(texto)
  const limites = [0, ...cortes.filter(c => c > 0 && c < bytes.length).sort((a, b) => a - b), bytes.length]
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
  const textos = ['¿Qué tal? ', 'Somos ocho: ', 'Sofía, Martina… ', 'y yo, Clara. ', '¿Querés más? 🎉']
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
  igual('byte por byte, también', await (async () => {
    dicho = []
    const final = await leerRespuesta(lectorDe(entero, Array.from({ length: largo }, (_, k) => k)), t => dicho.push(t))
    return [final.como, dicho.join('')]
  })(), ['fin', textos.join('')])

  dicho = []
  const cortada = lectorDe(ev({ tipo: 'texto', texto: 'Te cuento que' }) + ev({ tipo: 'fin', motivo: 'max_tokens', cortada: true }))
  igual('el fin de una cortada (sin tokens o sin tiempo)', await leerRespuesta(cortada, t => dicho.push(t)),
    { como: 'fin', cortada: true, motivo: 'max_tokens' })

  dicho = []
  const despues = lectorDe(ev({ tipo: 'texto', texto: 'Hola.' }) + fin + ev({ tipo: 'texto', texto: 'esto no' }), [5, 40])
  await leerRespuesta(despues, t => dicho.push(t))
  igual('lo que llega después del fin no se dice', dicho, ['Hola.'])

  dicho = []
  const conError = lectorDe(ev({ tipo: 'texto', texto: 'Hola.' }) + ev({ tipo: 'error', detalle: 'Se cortó' }) + ev({ tipo: 'texto', texto: 'no' }))
  igual('un error del servidor con el stream abierto', await leerRespuesta(conError, t => dicho.push(t)), { como: 'error' })
  igual('…lo de antes sí se dijo, lo de después no', dicho, ['Hola.'])
  ok('…y suelta el lector', conError.cancelado)

  dicho = []
  igual('se cerró sin fin ni error: se cortó en el camino', await leerRespuesta(lectorDe(ev({ tipo: 'texto', texto: 'Hola' })), t => dicho.push(t)),
    { como: 'sin_fin' })
  igual('…lo que llegó, se dijo', dicho, ['Hola'])
  igual('el último evento sin su renglón en blanco igual cuenta',
    await leerRespuesta(lectorDe('data: {"tipo":"fin","motivo":"end_turn","cortada":false}'), () => {}),
    { como: 'fin', cortada: false, motivo: 'end_turn' })
  igual('vacía: sin fin', await leerRespuesta(lectorDe(''), () => {}), { como: 'sin_fin' })

  dicho = []
  let tiro = false
  try {
    await leerRespuesta(lectorDe(ev({ tipo: 'texto', texto: 'Hola.' }) + fin, [10], 1), t => dicho.push(t))
  } catch {
    tiro = true
  }
  igual('si se aborta el pedido, tira (lo resuelve quien llama) y no dijo nada a medias', [tiro, dicho], [true, []])
}

laLecturaDeLaRespuesta()
  .catch(e => { fallos++; console.log(`  FALLA la lectura de la respuesta tiró: ${e}`) })
  .then(() => {
    if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
    console.log('\nclara: todo bien')
  })
