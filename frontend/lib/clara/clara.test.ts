/**
 * Clara, lo que se puede probar sin navegador (lib/clara): las frases, la
 * boca, la voz (y su cola), el stream (y su lectura), los estados, el oído y
 * lo que dice sin la IA.
 *
 *     npm run test:clara
 */
import { statSync } from 'fs'
import { MAX_FRASE, limpiarParaHablar, partirEnFrases, sinMarkdown } from './frases'
import {
  BOCAS, SILENCIO_DE_LAS_PUNTAS_MS, acercar, bocaPath, calibrar, guardarRitmo, lineaDeVisemas, loQueHablo, medidas, msDeIndice,
  ritmoGuardado, unidadesDeFrase, visemaDeLetra, visemaEn,
  type Boca, type Visema,
} from './visemas'
import { elegirVoz, normalizarIdioma, trasUnErrorDeVoz, vocesEnCastellano, type VozLike } from './voces'
import { historialParaClara, leerEventos, leerRespuesta, type LectorDeBytes, type MensajeClara } from './eventos'
import {
  EXPRESIONES, caraDe, esSoloMiNombre, puedeArrancarSola, siguiente, turnoValido,
  type CondicionesParaArrancar, type EstadoClara,
} from './estado'
import {
  CUENTA_NUEVA, MAX_REINICIOS_POR_MINUTO, REINICIO_MS, alCortarseLaEscucha, problemaDelMicrofono, problemaDelOidoDelServidor,
  seguirEscuchando,
  type CuentaDeReinicios,
} from './oido'
import { DICHOS, avisoDeDescarga, dichoDeError, nombreDePila, primerSaludo, saludoDeNuevo } from './dichos'
import { bloquesDeTexto, fueraDelCodigo } from './frases'
import { fuentesValidas } from './eventos'
import {
  COLOR_DE_ESTADO, CUADROS_MINIMOS, CuadrosDelDiagnostico, GESTOS, MEDIR_DESDE_MS, PARPADO, RECORDAR_LENTA_MS, azarFijo, caraAlEntrar,
  cuadrosPorSegundo, seTraba, factorDeVolumen, suave, trasMedir,
} from './escena3d'
import { silabear } from './silabas'
import { bocaEn, canalDeBoca, planDeBoca, relojSuave, salidaDeBoca, seguirReloj, type PlanDeBoca } from './boca3d'
import { Vida, campana, curvaDeParpadeo, fbm, resorte, ruido, senalesNuevas } from './vida'
import { AMPLITUD, Captura, LIMITE_DE_HUESO, anguloLimitado, limitarGiro } from './captura'
import type { Cara } from './estado'
import {
  aPedir, bordesDeLaVoz, envolvente, esElTopeDelDia, estirarLinea, formatoDeGrabacion, fraseQueEmpieza, lineaParaElAudio, marcar,
  msDeLaBocaDibujada, msDeLaFrase, nivelDeLaFrase, palabraSiguiente, sinAvisos, topeDeLaFrase, trasAvisoDePalabra,
  nivelEn, queHacerConLaPrimera, remuestrear, trasUnFalloDelServidor, wavPcm16, type FraseEnCola,
} from './audio'
import {
  MotorDeVoz, type AudioDeLaVoz, type Caida, type PuertosDeLaVoz, type RespuestaDeVoz, type VistaDeLaVoz,
} from './motor-de-voz'
import type { FraseQueSuena } from './audio'
import {
  SILENCIO_FIN_DE_TURNO_MS, SILENCIO_PARA_REEMPEZAR_MS, TURNO_MAXIMO_MS, UMBRAL_MINIMO, elNavegadorNoAnda, elegirOido, esFirefox, reconocimientoConfiable,
  esVoz, nuevoDetector, paso, reempezar, type CondicionesDelOido, type EventoDelTurno,
} from './turno'
import {
  ARCHIVOS_DEL_MODELO, BYTES_TOTALES, DESCARGA_COLGADA_MS, MODELO_DEL_OIDO, MOTOR_DEL_OIDO, SIN_EMPEZAR, aMono, alAvisoDelOido, avance,
  avanzar, bajaAlSaludar, bajoTodo, descargaNueva, faltaBajar, fijarRevision, hayEntradaDeAudio, limpiarLoQueEntendio, megas,
  motivoDelError, muestrasA16k, urlDelArchivo,
  type FaseDelOido, type MensajeDelOido,
} from './oido-local'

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
// Revisión del 03/12/2026: sin ningún espacio se cortaba a los 180 justo, y
// un emoji en ese lugar quedaba partido (una mitad suelta en cada frase: el
// servidor de la voz la rechazaba).
const mitadSuelta = (s: string) => /[\ud800-\udbff]$/.test(s) || /^[\udc00-\udfff]/.test(s)
const sinEspacios = 'x'.repeat(MAX_FRASE - 1) + '😀' + 'y'.repeat(30)
const partidaSinEspacios = partirEnFrases(sinEspacios, true).frases
ok('sin espacios, no parte un emoji en dos', partidaSinEspacios.length === 2 && !partidaSinEspacios.some(mitadSuelta),
  JSON.stringify(partidaSinEspacios.map(f => f.length)))
igual('…y no se pierde nada', partidaSinEspacios.join(''), sinEspacios)
igual('…sin emoji en el corte, a los 180 como siempre', partirEnFrases('z'.repeat(200), true).frases.map(f => f.length), [MAX_FRASE, 20])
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
// El oído local puede no poder prepararse mientras «escucha» (bajando el modelo): nunca «Te escucho» sin escuchar.
igual('escuchando + SIN_OIDO → sin oído', siguiente('escuchando', 'SIN_OIDO', voz_), 'sin_oido')
igual('…hablando sigue hablando (al terminar, queda quieta)', siguiente('hablando', 'SIN_OIDO', voz_), 'hablando')
igual('…pensando sigue pensando', siguiente('pensando', 'SIN_OIDO', voz_), 'pensando')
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
// El oído del servidor (revisión del 03/12/2026): un 502 decía «el navegador
// necesita conexión a internet» y el límite por minuto, que era el tope del día.
igual('oído del servidor: muy largo o un audio raro no es un problema (sigue escuchando)',
  [413, 415, 422].map(e => problemaDelOidoDelServidor(e, false)), [null, null, null])
igual('oído del servidor: Azure caído o el servicio apagado es el servicio, no la conexión',
  [500, 502, 503, 504].map(e => problemaDelOidoDelServidor(e, false)), ['sin_servicio', 'sin_servicio', 'sin_servicio', 'sin_servicio'])
igual('oído del servidor: el tope del día y el límite por minuto, cada uno con lo suyo',
  [problemaDelOidoDelServidor(429, true), problemaDelOidoDelServidor(429, false)], ['tope_del_dia', 'muy_seguido'])
igual('oído del servidor: sin permiso', [401, 403].map(e => problemaDelOidoDelServidor(e, false)), ['no_deja', 'no_deja'])

// ---------------------------------------------------------------------------
console.log('Lo que dice sin la IA')
igual('el nombre de pila', [nombreDePila('Ivan Casavieja'), nombreDePila('  '), nombreDePila(null)], ['Ivan', '', ''])
ok('el primer saludo, con el nombre', primerSaludo('Ivan').startsWith('¡Hola, Ivan! Soy Clara'))
ok('sin nombre, igual', primerSaludo('').startsWith('¡Hola! Soy Clara'))
igual('de nuevo', saludoDeNuevo('Ivan'), '¡Hola de nuevo, Ivan! Te escucho.')
igual('de nuevo, si primero baja el oído: sin «Te escucho»', saludoDeNuevo('Ivan', false), '¡Hola de nuevo, Ivan!')
ok('el aviso de la descarga dice los MB y que la voz no sale de la computadora',
  avisoDeDescarga(94).includes('unos 94 MB') && avisoDeDescarga(94).includes('no sale de ella'))
igual('los errores', [dichoDeError(503), dichoDeError(422), dichoDeError(403), dichoDeError(null), dichoDeError(500)],
  [DICHOS.descansando, DICHOS.noTeEscuche, DICHOS.sinPermiso, DICHOS.sinConexion, DICHOS.algoSalioMal])
igual('el tope del día dice la frase del servidor', dichoDeError(429, 'Por hoy ya hablamos un montón. Mañana seguimos.'),
  'Por hoy ya hablamos un montón. Mañana seguimos.')
igual('el de por minuto no trae frase', dichoDeError(429, null), DICHOS.muyRapido)
ok('nada de mails', !/[\w.+-]+@[\w-]+\.[\w.]+/.test(JSON.stringify(DICHOS) + primerSaludo('Ana') + saludoDeNuevo('Ana')))

// ---------------------------------------------------------------------------
// Clara en 3D, la voz del servidor y el oído de Firefox (03/12/2026)
// ---------------------------------------------------------------------------
console.log('La cara 3D: cuándo sí y cuándo la dibujada')
const AHORA = 1_800_000_000_000
igual('con WebGL 2 y sin antecedentes, la 3D', caraAlEntrar({ webgl2: true, lentaEn: null, ahora: AHORA }), '3d')
igual('sin WebGL 2, la dibujada', caraAlEntrar({ webgl2: false, lentaEn: null, ahora: AHORA }), 'svg')
igual('si fue lenta hace un día, la dibujada', caraAlEntrar({ webgl2: true, lentaEn: AHORA - 24 * 3600_000, ahora: AHORA }), 'svg')
igual('si fue lenta hace más de tres días, se vuelve a probar', caraAlEntrar({ webgl2: true, lentaEn: AHORA - RECORDAR_LENTA_MS - 1, ahora: AHORA }), '3d')
igual('una fecha del futuro (otro reloj) no cuenta', caraAlEntrar({ webgl2: true, lentaEn: AHORA + 1000, ahora: AHORA }), '3d')
const cuadros = (ms: number, n = 60) => Array.from({ length: n }, () => ms)
igual('los cuadros por segundo, por la mediana', Math.round(cuadrosPorSegundo([...cuadros(16.7, 50), 400, 900])), 60)
igual('sin cuadros, cero', cuadrosPorSegundo([]), 0)
igual('a 30 por segundo, sigue', trasMedir(cuadros(33), 'alta'), 'seguir')
igual(`por debajo de ${CUADROS_MINIMOS}, primero baja la calidad`, trasMedir(cuadros(60), 'alta'), 'bajar')
igual('…y si con la calidad baja sigue lento, la dibujada', trasMedir(cuadros(60), 'baja'), 'svg')
igual('con muy pocos cuadros (pestaña oculta), mide de nuevo', trasMedir(cuadros(200, 5), 'alta'), 'medir_de_nuevo')
// Ivan (03/12/2026): «los movimientos están trancados». La mediana daba 60 por segundo con cortes de 300 ms.
const conCortes = [...cuadros(16.7, 120), 300, 300, 300, 300, 300, 300]
igual('a 60 por segundo pero con cortes de 300 ms: la mediana no lo ve…', Math.round(cuadrosPorSegundo(conCortes)), 60)
igual('…pero se traba', seTraba(conCortes), true)
igual('…y entonces baja la calidad', trasMedir(conCortes, 'alta'), 'bajar')
igual('…y si con la calidad baja se sigue trabando, la dibujada', trasMedir(conCortes, 'baja'), 'svg')
igual('un corte suelto no es trabarse', seTraba([...cuadros(16.7, 200), 120]), false)
igual('sin cuadros no se traba', seTraba([]), false)
ok('se empieza a medir después de compilar', MEDIR_DESDE_MS > 0)

console.log('La cara 3D: el modo diagnóstico (?diagnostico=1) cuenta solo la animación')
// Revisión del 03/12/2026: tras 4 s en otra pestaña mostraba «30 cuadros/s · cortes 1» con la animación perfecta.
const dg = new CuadrosDelDiagnostico(0)
let tdg = 0
const correrDg = (n: number, ms: number, visible = true) => { for (let i = 0; i < n; i++) { tdg += ms; dg.cuadro(ms, tdg, visible) } }
dg.cuadroLargo(-300) // el cuadro largo de la carga
correrDg(240, 1000 / 60)
const dg1 = dg.resumen()!
ok(`a 60 por segundo: 60 cuadros/s, sin cortes y sin el LoAF de la carga (${dg1.cuadrosPorSegundo.toFixed(1)}, ${dg1.cortes}, ${dg1.largos})`,
  Math.round(dg1.cuadrosPorSegundo) === 60 && dg1.cortes === 0 && dg1.largos === 0)
// Otra pestaña 4 s: al ocultarse y al volver empieza de cero; el primer cuadro trae el hueco.
dg.volver(tdg)
tdg += 4000
dg.volver(tdg)
correrDg(1, 4000 + 1000 / 60)
correrDg(90, 1000 / 60)
const dg2 = dg.resumen()!
ok(`al volver de otra pestaña: 60 cuadros/s y ningún corte (${dg2.cuadrosPorSegundo.toFixed(1)}, ${dg2.cortes})`, Math.round(dg2.cuadrosPorSegundo) === 60 && dg2.cortes === 0)
correrDg(1, 4000)
correrDg(30, 1000 / 60, false)
ok('un cuadro de un segundo o más (la compu dormida) y los de la pestaña oculta no cuentan', dg.resumen()!.cortes === 0 && Math.round(dg.resumen()!.cuadrosPorSegundo) === 60)
correrDg(1, 120)
dg.cuadroLargo(tdg - 120)
const dg3 = dg.resumen()!
ok(`un corte de verdad sí cuenta, y su cuadro largo también (${dg3.cortes}, ${dg3.largos}, ${dg3.cuadrosPorSegundo.toFixed(1)} cuadros/s)`,
  dg3.cortes === 1 && dg3.largos === 1 && dg3.cuadrosPorSegundo < 60 && dg3.p99 >= 16)
igual('sin cuadros todavía: nada que mostrar', new CuadrosDelDiagnostico(0).resumen(), null)

console.log('La cara 3D: gestos')
for (const cara of Object.keys(GESTOS) as Array<keyof typeof GESTOS>) {
  ok(`gestos chicos en «${cara}» (nada pasa de 0,5)`, Object.values(GESTOS[cara]).every(v => v >= 0 && v <= 0.5))
  ok(`párpado de «${cara}» entre 0 y 0,5`, PARPADO[cara] >= 0 && PARPADO[cara] <= 0.5)
}
igual('los colores del marco por estado', [COLOR_DE_ESTADO.escuchando, COLOR_DE_ESTADO.pensando, COLOR_DE_ESTADO.hablando],
  ['#22d3ee', '#a78bfa', '#5eead4'])
igual('una curva suave', [suave(0, 1, -1), suave(0, 1, 0.5), suave(0, 1, 2), suave(1, 1, 0), suave(1, 1, 2)], [0, 0.5, 1, 0, 1])
ok('el azar fijo está entre 0 y 1 y se repite', azarFijo(3) >= 0 && azarFijo(3) < 1 && azarFijo(3) === azarFijo(3))
igual('sin audio (la voz del navegador), el volumen no cambia nada', [factorDeVolumen(null), factorDeVolumen(undefined), factorDeVolumen(NaN)], [1, 1, 1])
ok('el factor del volumen crece con el volumen', factorDeVolumen(0) < factorDeVolumen(0.3) && factorDeVolumen(0.3) < factorDeVolumen(0.9))

console.log('La cara 3D: las sílabas (la boca abre una vez por sílaba, no por letra)')
const cuantas = (t: string) => silabear(t).silabas.length
const FRASE3D = 'Hola, soy Clara. ¿En qué te ayudo hoy?'
igual('«Hola, soy Clara. ¿En qué te ayudo hoy?» tiene 12 sílabas', cuantas(FRASE3D), 12)
igual('diptongos: cie-lo, au-to, cui-da-do, hoy, muy', ['cielo', 'auto', 'cuidado', 'hoy', 'muy'].map(cuantas), [2, 2, 3, 1, 1])
igual('hiatos: te-a-tro, dí-a, pa-ís, a-é-re-o, le-er', ['teatro', 'día', 'país', 'aéreo', 'leer'].map(cuantas), [3, 2, 2, 4, 2])
igual('la u de que, qui, gue y gui no suena; la ü sí', ['queso', 'quiso', 'guerra', 'guiso', 'pingüino'].map(cuantas), [2, 2, 2, 2, 3])
igual('la y: vocal al final, consonante antes de vocal (a-yu-do, yo)', ['ayudo', 'yo', 'rey', 'y'].map(cuantas), [3, 1, 1, 1])
igual('cada dígito, una sílaba (la voz dice el número)', cuantas('Son 1500'), 5)
const tonicaDe = (p: string) => { const s = silabear(p).silabas; return s.findIndex(x => x.tonica) }
igual('la tónica: con tilde, llana (vocal, n, s) o aguda', ['canción', 'mesa', 'examen', 'reloj', 'lápiz', 'Uruguay'].map(tonicaDe), [1, 0, 1, 1, 0, 2])
igual('los monosílabos átonos no tienen tónica; con tilde sí', ['de', 'te', 'qué', 'sol'].map(tonicaDe), [-1, -1, 0, 0])
const { palabras: pal3d } = silabear(FRASE3D)
igual('palabras con peso (las que se marcan con la cabeza)', pal3d.filter(p => p.conPeso).map(p => FRASE3D.slice(p.desde, p.hasta)), ['Hola', 'Clara', 'qué', 'ayudo', 'hoy'])
igual('la pregunta va de ¿ a ?', pal3d.filter(p => p.pregunta).map(p => FRASE3D.slice(p.desde, p.hasta)), ['En', 'qué', 'te', 'ayudo', 'hoy'])
const diptongo = silabear('soy').silabas[0]
igual('en un diptongo manda la fuerte y se sabe la que se desliza', [diptongo.vocal, diptongo.despues], ['o', 'i'])

console.log('La cara 3D: la boca por sílaba')
const linea3d = lineaDeVisemas(FRASE3D)
const plan3d = planDeBoca(linea3d, FRASE3D)
const salida3d = salidaDeBoca()
const JAW = canalDeBoca('jawOpen')
const PP = canalDeBoca('viseme_PP')
const AA = canalDeBoca('viseme_aa')
const serieDe = (plan: typeof plan3d, campo: number, paso = 1000 / 60) => {
  const v: number[] = []
  for (let ms = -100; ms < plan.duracion + 200; ms += paso) { bocaEn(plan, ms, salida3d); v.push(salida3d[campo]) }
  return v
}
const picosDe = (v: number[], umbral: number) => {
  let n = 0
  for (let i = 1; i < v.length - 1; i++) if (v[i] > umbral && v[i] >= v[i - 1] && v[i] > v[i + 1]) n++
  return n
}
const jaw3d = serieDe(plan3d, JAW)
const aperturas = picosDe(jaw3d, 0.08)
const porSegundo = aperturas / (plan3d.duracion / 1000)
ok(`la mandíbula abre una vez por sílaba: ${aperturas} aperturas en ${(plan3d.duracion / 1000).toFixed(1)} s = ${porSegundo.toFixed(1)}/s (entre 3 y 6, no 12 como por letra)`,
  aperturas >= 10 && aperturas <= 12 && porSegundo >= 3 && porSegundo <= 6)
ok(`la mandíbula de verdad: llega a ${Math.max(...jaw3d).toFixed(2)} (antes 0,06)`, Math.max(...jaw3d) >= 0.3 && Math.max(...jaw3d) <= 0.6)
// Entre sílabas vuelve a cerrar: entre cada par de picos hay un valle que baja a menos de la mitad del pico más chico.
const idx: number[] = []
for (let i = 1; i < jaw3d.length - 1; i++) if (jaw3d[i] > 0.08 && jaw3d[i] >= jaw3d[i - 1] && jaw3d[i] > jaw3d[i + 1]) idx.push(i)
let valles = 0
for (let i = 1; i < idx.length; i++) {
  const valle = Math.min(...jaw3d.slice(idx[i - 1], idx[i] + 1))
  if (valle < 0.6 * Math.min(jaw3d[idx[i - 1]], jaw3d[idx[i]])) valles++
}
ok(`entre sílaba y sílaba la mandíbula vuelve a subir (${valles} de ${idx.length - 1} valles marcados)`, valles >= idx.length - 3)
ok('todo entre 0 y 1, sin NaN', [JAW, AA, PP].every(cc => serieDe(plan3d, cc).every(x => x >= 0 && x <= 1 && Number.isFinite(x))))
bocaEn(plan3d, plan3d.tiempos[0] - 1, salida3d)
const antes3d = Array.from(salida3d)
bocaEn(plan3d, plan3d.duracion + 500, salida3d)
ok('antes de empezar y después de terminar, la boca en reposo', antes3d.every(x => x === 0) && Array.from(salida3d).every(x => x === 0))
// En la coma de «Hola,» y en el punto de «Clara.» la boca descansa.
const coma3d = plan3d.cortes[0]
const tramoComa = linea3d.find(tr => FRASE3D[tr.indice] === ',')!
bocaEn(plan3d, (tramoComa.desde + tramoComa.hasta) / 2 + 20, salida3d)
ok(`en la coma la boca descansa (mandíbula ${salida3d[JAW].toFixed(3)})`, salida3d[JAW] < 0.03 && coma3d.fin === false)
igual('las pausas: la coma no cierra la oración; el punto y el signo de pregunta sí', plan3d.cortes.map(x => x.fin), [false, true, true])
ok('la última tónica de la pregunta levanta las cejas', plan3d.preguntas.length === 1 && plan3d.preguntas[0] > plan3d.cortes[1].ms)
ok('los énfasis son las tónicas de las palabras con peso (5)', plan3d.enfasis.length === 5)
// La p, la b y la m cierran los labios de verdad.
const MAMA = 'Mamá me mima, Pablo vino.'
const planM = planDeBoca(lineaDeVisemas(MAMA), MAMA)
const pp = serieDe(planM, PP, 5)
ok(`la m, la p y la b cierran del todo (viseme_PP llega a ${Math.max(...pp).toFixed(2)}, ${picosDe(pp, 0.9)} cierres)`, Math.max(...pp) >= 0.95 && picosDe(pp, 0.9) >= 5)
const FE = 'Feliz café.'
const planF = planDeBoca(lineaDeVisemas(FE), FE)
ok('la f apoya el labio en los dientes', Math.max(...serieDe(planF, canalDeBoca('viseme_FF'))) >= 0.8)
// La a abre más que la i.
const planA = planDeBoca(lineaDeVisemas('papa'), 'papa')
const planI = planDeBoca(lineaDeVisemas('pipi'), 'pipi')
ok('la a abre más la mandíbula que la i', Math.max(...serieDe(planA, JAW)) > 2 * Math.max(...serieDe(planI, JAW)))
// Sin el texto (no debería pasar), igual se arma algo parecido con la línea.
const sinTexto = planDeBoca(linea3d)
ok(`sin el texto, la boca igual va por sílaba (${sinTexto.silabas} sílabas)`, sinTexto.silabas >= 10 && sinTexto.silabas <= 14)
igual('una frase vacía: un plan vacío', planDeBoca([], '').tiempos.length, 0)

console.log('La cara 3D: el reloj de la boca (sin saltos y nunca para atrás)')
const r3d = relojSuave()
igual('una frase nueva arranca donde dice la voz', seguirReloj(r3d, 1, 500, 16), 500)
let anterior3d = 500
let paraAtras = false
let ms3d = 500
for (let i = 0; i < 120; i++) {
  // La voz salta 250 ms para atrás a los 30 cuadros (un aviso de palabra de antes).
  const crudo = 500 + (i + 1) * 16.7 - (i >= 30 ? 250 : 0)
  ms3d = seguirReloj(r3d, 1, crudo, 16.7)
  if (ms3d < anterior3d) paraAtras = true
  anterior3d = ms3d
}
ok('si la voz salta para atrás, la boca no vuelve: espera y se re-engancha', !paraAtras && Math.abs(ms3d - (500 + 120 * 16.7 - 250)) < 30)
const r3dB = relojSuave()
seguirReloj(r3dB, 1, 0, 16)
ok('si la voz salta mucho para adelante (arrancó antes de avisar), salta', seguirReloj(r3dB, 1, 900, 16) === 900)
const r3dC = relojSuave()
seguirReloj(r3dC, 1, 100, 16)
let quieto = 100
for (let i = 0; i < 60; i++) quieto = seguirReloj(r3dC, 1, 100, 16.7)
ok(`con la voz en pausa, la boca no se escapa (${Math.round(quieto - 100)} ms de más)`, quieto - 100 <= 61)
igual('otra frase: arranca de cero', seguirReloj(r3dC, 2, 10, 16), 10)

console.log('La voz del navegador: el reloj que se re-engancha con cada palabra')
const lineaV = lineaDeVisemas(FRASE3D)
const conTope = fraseQueEmpieza(1000, lineaV, FRASE3D, true)
igual('la palabra siguiente: de «Hola» a «soy», de «Clara.» a «En» (sin el ¿), y después de la última, ninguna',
  [palabraSiguiente(FRASE3D, 0), palabraSiguiente(FRASE3D, 10), palabraSiguiente(FRASE3D, 34)], [6, 18, -1])
ok('si la voz avisa palabras, la boca espera en reposo a que se oiga la primera (el start llega antes)',
  !!conTope.tope && conTope.tope.ms === 0 && msDeLaFrase(conTope, 1150) === 0 && topeDeLaFrase(conTope, 1150) === 0)
ok('…salvo que pase el tiempo de espera: sigue a velocidad normal desde ahí',
  msDeLaFrase(conTope, conTope.tope!.hasta + 100) === 100)
const conSoy = trasAvisoDePalabra(conTope, 0, 1156)
ok('con el aviso de la primera palabra, arranca y espera al principio de «soy»',
  msDeLaFrase(conSoy, 1156) === 0 && conSoy.tope!.ms === msDeIndice(lineaV, 6) && msDeLaFrase(conSoy, 1156 + 650) === msDeIndice(lineaV, 6))
ok('una voz que no avisa: sin espera', !fraseQueEmpieza(0, lineaV, FRASE3D, false).tope && topeDeLaFrase(fraseQueEmpieza(0, lineaV, FRASE3D, false), 9) === Infinity)
ok('una voz que no se sabe si avisa: espera poco (200 ms)', fraseQueEmpieza(0, lineaV, FRASE3D, null).tope!.hasta === 200)
// Avisos medidos en Edge con «Microsoft Helena» (los de Opera en Windows): la línea estimada va más rápido que la voz.
const HELENA: [number, number][] = [[0, 156], [6, 856], [10, 1106], [18, 2306], [21, 2456], [25, 2606], [28, 2706], [34, 3007]]
let fv = fraseQueEmpieza(0, lineaV, FRASE3D, true)
let ultimo = -Infinity
let atras = 0
let saltos = 0
let k3 = 0
for (let t = 0; t <= 3900; t += 5) {
  while (k3 < HELENA.length && HELENA[k3][1] <= t) { fv = trasAvisoDePalabra(fv, HELENA[k3][0], t); k3++ }
  const m = msDeLaFrase(fv, t)
  if (m < ultimo - 1e-6) atras++
  if (m - ultimo > 60) saltos++
  ultimo = m
}
ok(`con los avisos de Helena, la boca nunca va para atrás (${atras} veces) ni salta (${saltos})`, atras === 0 && saltos <= 1)
// Con el aviso de «Hola», la boca espera al principio de «soy» hasta que la voz llega ahí.
const enHola = trasAvisoDePalabra(fraseQueEmpieza(0, lineaV, FRASE3D, null), 0, 156)
const enSoy = trasAvisoDePalabra(enHola, 6, 856)
ok(`con el aviso de «Hola», la boca espera a la voz en «soy» y sigue juntas (${Math.round(msDeLaFrase(enSoy, 1056) - msDeIndice(lineaV, 6) - 200)} ms de diferencia)`,
  msDeLaFrase(enHola, 840) <= msDeIndice(lineaV, 6) + 1 && Math.abs(msDeLaFrase(enSoy, 1056) - (msDeIndice(lineaV, 6) + 200)) < 60)
const tarde = trasAvisoDePalabra(fraseQueEmpieza(0, lineaV, FRASE3D, false), 10, 50)
igual('si la voz arrancó antes de avisar (los avisos llegan juntos), salta a la palabra', msDeLaFrase(tarde, 50), msDeIndice(lineaV, 10))
const sinAv = sinAvisos(conTope, 1300)
ok('una frase sin avisos: sin tope y desde donde iba', !sinAv.tope && msDeLaFrase(sinAv, 1300) === msDeLaFrase(conTope, 1300))
igual('el ritmo de cada voz se guarda y se lee', ritmoGuardado(guardarRitmo(null, 'voz-a', { ms: 81.96, avisos: true }), 'voz-a'), { ms: 82, avisos: true })
igual('lo guardado roto o de otra voz: nada', [ritmoGuardado('{roto', 'voz-a'), ritmoGuardado('{"voz-b":{"ms":"x"}}', 'voz-b'), ritmoGuardado(null, 'voz-a')], [null, null, null])
igual('…entre 35 y 110', ritmoGuardado('{"v":{"ms":500,"avisos":false}}', 'v'), { ms: 110, avisos: false })
let muchas: string | null = null
for (let i = 0; i < 20; i++) muchas = guardarRitmo(muchas, `voz-${i}`, { ms: 70, avisos: false })
igual('se recuerdan las últimas 12 voces', [Object.keys(JSON.parse(muchas!)).length, ritmoGuardado(muchas, 'voz-0'), !!ritmoGuardado(muchas, 'voz-19')], [12, null, true])

console.log('La voz del navegador: el ritmo, sin el silencio de las puntas')
// Revisión del 03/12/2026: de start a end Helena suena de 120 a 3110 ms y el end llega a los 3897 (750 ms de
// silencio al final): calibrando con eso daba 82 ms por unidad y la boca iba un 17 % más lenta que la voz.
const avisosHelena = HELENA.map(([indice, ms]) => ({ ms, indice }))
const habloHelena = loQueHablo(FRASE3D, 3897, avisosHelena)!
const ritmoHelena = habloHelena.duracionMs / habloHelena.unidades
ok(`con los avisos, Helena habla a unos 70 ms por unidad (${ritmoHelena.toFixed(1)}; de start a end daba ${(3897 / unidadesDeFrase(FRASE3D)).toFixed(1)})`,
  ritmoHelena > 66 && ritmoHelena < 75)
let calibradoHelena = 62
for (let i = 0; i < 8; i++) calibradoHelena = calibrar(calibradoHelena, habloHelena.duracionMs, habloHelena.unidades)
ok(`…y frase tras frase se calibra ahí, no en 82 (${calibradoHelena.toFixed(1)})`, Math.abs(calibradoHelena - ritmoHelena) < 1)
igual('con avisos, una frase de una o dos palabras no alcanza para medir: no calibra',
  [loQueHablo('Hola.', 900, [{ ms: 150, indice: 0 }]), loQueHablo('Hola, vos.', 1300, [{ ms: 150, indice: 0 }, { ms: 700, indice: 6 }])], [null, null])
igual('una voz que no avisa: de start a end, menos el silencio estimado de las puntas',
  loQueHablo(FRASE3D, 3897, null), { duracionMs: 3897 - SILENCIO_DE_LAS_PUNTAS_MS, unidades: unidadesDeFrase(FRASE3D) })
igual('…pero nunca menos del 60 %, y con menos de 200 ms nada', [loQueHablo('Sí.', 500, null)!.duracionMs, loQueHablo('Sí.', 150, null)], [300, null])

console.log('La cara dibujada (el respaldo sin WebGL) esperando la palabra siguiente')
// Dónde calla Helena en esa frase (el WAV de SAPI, corrido 40 ms al reloj del navegador): antes de «Hola», la
// coma, el punto y después de «hoy». Antes la boca dibujada se quedaba abierta ahí: en la «o» de «Hola» antes
// de que sonara, en la «s» de «soy» durante la coma y en la «e» de «En» durante el punto (revisión del 03/12/2026).
const SILENCIOS_HELENA: [number, number][] = [[0, 155], [415, 850], [1415, 2320], [3145, 3897]]
const enSilencio = (a: number, b: number) => SILENCIOS_HELENA.reduce((s, [x, y]) => s + Math.max(0, Math.min(b, y) - Math.max(a, x)), 0)
const bocaDibujadaQuieta = (msPorUnidad: number, avisos: boolean | null): string[] => {
  const linea = lineaDeVisemas(FRASE3D, msPorUnidad)
  let f = fraseQueEmpieza(0, linea, FRASE3D, avisos)
  let conAv: boolean | null = null
  let k = 0
  const malas: string[] = []
  let corrida: { desde: number; visema: Visema } | null = null
  const cerrar = (hasta: number) => {
    if (corrida && hasta - corrida.desde >= 100 && BOCAS[corrida.visema].apertura > 0.1 && enSilencio(corrida.desde, hasta) >= 100)
      malas.push(`«${corrida.visema}» de ${Math.round(corrida.desde)} a ${Math.round(hasta)} ms`)
  }
  for (let t = 0; t <= 3897; t += 1000 / 60) {
    while (k < HELENA.length && HELENA[k][1] <= t) {
      const [indice, ms] = HELENA[k++]
      if (conAv === null) { conAv = ms <= 300; if (!conAv) f = sinAvisos(f, ms) }
      if (conAv) f = trasAvisoDePalabra(f, indice, ms)
    }
    const visema = visemaEn(linea, msDeLaBocaDibujada(f, t))
    if (!corrida || corrida.visema !== visema) { cerrar(t); corrida = { desde: t, visema } }
  }
  cerrar(3897)
  return malas
}
for (const [ms, avisos, cuando] of [[62, null, 'la primera visita'], [62, true, 'sabiendo que avisa'], [71, true, 'con el ritmo calibrado']] as const) {
  const malas = bocaDibujadaQuieta(ms, avisos)
  ok(`con los avisos de Helena (${cuando}): nunca queda abierta y quieta en un silencio${malas.length ? ' (' + malas.join(', ') + ')' : ''}`, malas.length === 0)
}

console.log('La cara 3D: resortes y ruido')
const xr = [0], vr = [0]
let sePaso = false
for (let i = 0; i < 120; i++) { resorte(xr, vr, 0, 1, 0.05, 1 / 60); if (xr[0] > 1 + 1e-6) sePaso = true }
ok('el resorte llega sin pasarse', !sePaso && Math.abs(xr[0] - 1) < 1e-3)
const xa = [0], va = [0], xb = [0], vb = [0]
for (let i = 0; i < 60; i++) resorte(xa, va, 0, 1, 0.1, 1 / 60)
for (let i = 0; i < 144; i++) resorte(xb, vb, 0, 1, 0.1, 1 / 144)
ok('el resorte da lo mismo a 60 y a 144 cuadros por segundo', Math.abs(xa[0] - xb[0]) < 0.02)
const xm = [0], vm = [0]
resorte(xm, vm, 0, 1, 0.1, 0.1)
ok('en una semivida recorre cerca de la mitad del camino', xm[0] > 0.35 && xm[0] < 0.65)
let rmin = 0, rmax = 0
for (let t = 0; t < 200; t += 0.013) { const n = fbm(t, 3); rmin = Math.min(rmin, n); rmax = Math.max(rmax, n) }
ok(`el ruido de la cabeza queda entre -1 y 1 (${rmin.toFixed(2)} a ${rmax.toFixed(2)})`, rmin >= -1 && rmax <= 1 && rmax - rmin > 0.8)
igual('el ruido se repite con la misma semilla', ruido(3.7, 2), ruido(3.7, 2))
igual('el parpadeo: abierto, cerrado y abierto', [curvaDeParpadeo(0), curvaDeParpadeo(0.09), curvaDeParpadeo(0.3)], [0, 1, 0])
igual('una campana: sube, se sostiene y baja', [campana(0, 0.1, 1, 0.2), campana(0.5, 0.1, 1, 0.2), campana(1.2, 0.1, 1, 0.2)], [0, 1, 0])

console.log('La cara 3D: la vida (parpadeo, mirada y cabeza)')
const simular = (cara: Cara, hablando: boolean, segundos: number, plan: PlanDeBoca | null = null, semilla = 1, reducido = false) => {
  const vida = new Vida(semilla)
  const s = senalesNuevas()
  const filas: { t: number; parpadeo: number; cabeceo: number; giro: number; inclinacion: number; cejas: number; ojoX: number }[] = []
  for (let t = 0; t < segundos; t += 1 / 60) {
    const ms = plan ? ((t * 1000) % (plan.duracion + 800)) - 400 : null
    vida.paso(t, 1 / 60, { cara, hablando, plan: plan && ms !== null && ms >= 0 && ms <= plan.duracion ? plan : null, msBoca: ms !== null && ms >= 0 ? ms : null, reducido }, s)
    filas.push({ t, parpadeo: s.parpadeo, cabeceo: s.cabeceo, giro: s.giro, inclinacion: s.inclinacion, cejas: s.cejas, ojoX: s.ojoX })
  }
  return filas
}
const cerrados = (f: { parpadeo: number }[]) => f.filter((x, i) => x.parpadeo >= 0.99 && (i === 0 || f[i - 1].parpadeo < 0.99)).length
const quieta60 = simular('inicio', false, 60)
const hablando60 = simular('hablando', true, 60, plan3d)
const pm = cerrados(quieta60), ph = cerrados(hablando60)
ok(`parpadea como una persona: ${pm} por minuto en espera, ${ph} hablando (más hablando, entre 12 y 32)`, pm >= 10 && pm <= 26 && ph > pm && ph <= 34)
ok('el parpadeo va de 0 a 1', hablando60.every(x => x.parpadeo >= 0 && x.parpadeo <= 1))
const rango = (f: { cabeceo: number }[], k: 'cabeceo' | 'giro' | 'inclinacion') => {
  const v = f.map(x => (x as Record<string, number>)[k] * 180 / Math.PI)
  return Math.max(...v) - Math.min(...v)
}
const rc = rango(hablando60, 'cabeceo')
ok(`hablando, la cabeza asiente en los énfasis (recorrido del cabeceo ${rc.toFixed(1)}°, entre 2 y 8)`, rc >= 2 && rc <= 8)
ok('hablando, las cejas suben (énfasis y preguntas)', Math.max(...hablando60.map(x => x.cejas)) >= 0.3)
const pensando3d = simular('pensando', false, 5)
ok('pensando mira arriba al costado', pensando3d[200].ojoX > 0.15)
ok('escuchando ladea la cabeza', simular('escuchando', false, 3)[100].inclinacion < -0.04)
const reducida = simular('inicio', false, 10, null, 1, true)
ok('con movimiento reducido, quieta (sin parpadeo ni ruido)', reducida.every(x => x.parpadeo === 0 && x.cabeceo === reducida[0].cabeceo && x.giro === 0))
igual('la misma semilla, la misma animación (las capturas se repiten)', simular('hablando', true, 4, plan3d, 5).map(x => x.cabeceo), simular('hablando', true, 4, plan3d, 5).map(x => x.cabeceo))

console.log('La cara 3D: la captura de movimiento (las tomas de Rocketbox)')
const clipsDePrueba = [{ nombre: 'hablar', duracion: 27 }, { nombre: 'hablar2', duracion: 27 }, { nombre: 'escuchar', duracion: 21 }]
const cap = new Captura(clipsDePrueba, 3)
cap.paso(1 / 60, 'hablando')
const activas = () => cap.tomas.filter(x => x.activa)
ok('al empezar suena una toma de hablar, de lleno', activas().length === 1 && cap.tomas.some(x => x.activa && x.peso === 1 && clipsDePrueba[x.clip].nombre.startsWith('hablar')))
for (let i = 0; i < 30; i++) cap.paso(1 / 60, 'escuchando')
ok('al pasar a escuchar, se funden las dos (sin saltos)', activas().length === 2 && activas().every(x => x.peso > 0 && x.peso < 1))
for (let i = 0; i < 60; i++) cap.paso(1 / 60, 'escuchando')
ok('…y después queda solo la de escuchar', activas().length === 1 && clipsDePrueba[activas()[0].clip].nombre === 'escuchar' && activas()[0].peso === 1)
let llegoAlFinal = false
let sumaMala = false
for (let i = 0; i < 60 * 90; i++) {
  cap.paso(1 / 60, 'escuchando')
  for (const x of cap.tomas) if (x.activa && x.meta === 1 && x.t >= clipsDePrueba[x.clip].duracion) llegoAlFinal = true
  const total = cap.tomas.reduce((s, x) => s + (x.activa ? x.peso : 0), 0)
  if (Math.abs(total - 1) > 0.02) sumaMala = true
}
ok('en 90 s ninguna toma llega al final: antes se funde con otra', !llegoAlFinal)
ok('los pesos suman siempre 1 (nunca vuelve de golpe a la pose quieta)', !sumaMala)
ok('cada cara se marca distinto: hablando más que en espera, descansando apenas', AMPLITUD.hablando > AMPLITUD.inicio && AMPLITUD.inicio > AMPLITUD.descansando)
const sinClips = new Captura([], 1)
sinClips.paso(1 / 60, 'hablando')
ok('sin tomas en el modelo, no hace nada', !sinClips.hayTomas && sinClips.tomas.every(x => !x.activa))
// Revisión del 03/12/2026: un gesto de la toma «hablar2» giraba la cabeza 26° (las pistas reales de
// clara.glb las prueba lib/clara/tomas.test.js).
const giroDe = (grados: number, eje: [number, number, number]) => {
  const a = grados * Math.PI / 360
  const l = Math.hypot(...eje)
  return [eje[0] / l * Math.sin(a), eje[1] / l * Math.sin(a), eje[2] / l * Math.sin(a), Math.cos(a)]
}
const gradosDe = (q: number[]) => 2 * Math.atan2(Math.hypot(q[0], q[1], q[2]), Math.abs(q[3])) * 180 / Math.PI
const chico = giroDe(2, [0, 1, 0])
limitarGiro(chico, 6)
ok('el límite suave: un giro chico queda igual', Math.abs(gradosDe(chico) - 2) < 1e-6)
const grande = giroDe(26, [0.3, 1, 0.2])
limitarGiro(grande, 6)
const ejeGrande = Math.hypot(grande[0], grande[1], grande[2])
const mediano = giroDe(5, [0, 1, 0])
limitarGiro(mediano, 6)
ok(`…uno grande se frena sin pasarse del límite y con el mismo eje (con límite 6: 5° queda en ${gradosDe(mediano).toFixed(2)}° y 26° en ${gradosDe(grande).toFixed(4)}°)`,
  gradosDe(grande) < 6 && gradosDe(grande) > 5.5 && gradosDe(mediano) < 5 && gradosDe(mediano) > 4.5
  && Math.abs(grande[1] / ejeGrande - 1 / Math.hypot(0.3, 1, 0.2)) < 1e-6)
const alReves = giroDe(26, [0.3, 1, 0.2]).map(x => -x)
limitarGiro(alReves, 6)
ok('…igual con el cuaternión al revés (el mismo giro)', Math.abs(gradosDe(alReves) - gradosDe(grande)) < 1e-6)
let pareja = true
let previo = 0
let pendiente = 1
for (let x = 0.05; x <= 25; x += 0.05) {
  const y = anguloLimitado(x, 6)
  const p = (y - previo) / 0.05
  if (y <= previo || y >= 6 || p > pendiente + 1e-3 || Math.abs(p - pendiente) > 0.05) pareja = false
  previo = y
  pendiente = p
}
ok('…sube siempre, nunca llega al límite y sin quiebres (la velocidad no salta)', pareja)
ok('el cuello y la cabeza juntos no pasan de 12°, y cada clavícula de 5°',
  LIMITE_DE_HUESO.Bip01_Neck + LIMITE_DE_HUESO.Bip01_Head <= 12 && LIMITE_DE_HUESO.Bip01_L_Clavicle <= 5 && LIMITE_DE_HUESO.Bip01_R_Clavicle <= 5)

console.log('El audio: el volumen y la boca con audio de verdad')
// 1 s de audio a 1000 muestras por segundo: 200 ms de silencio, 600 de voz y 200 de silencio.
const muestras = Array.from({ length: 1000 }, (_, i) => (i >= 200 && i < 800 ? Math.sin(i) * 0.5 : 0.0005))
const env = envolvente(muestras, 1000, 20)
igual('un paso cada 20 ms', env.niveles.length, 50)
ok('el volumen va de 0 a 1', env.niveles.every(n => n >= 0 && n <= 1) && Math.max(...env.niveles) === 1)
ok('el silencio, casi cero', env.niveles[2] < 0.05 && env.niveles[45] < 0.05)
igual('dónde está la voz', bordesDeLaVoz(env), { desde: 200, hasta: 800 })
igual('todo silencio: no hay voz', bordesDeLaVoz(envolvente(new Array(500).fill(0), 1000)), null)
igual('el volumen interpolado y fuera de la frase', [nivelEn(env, 10), nivelEn(env, 500) > 0.5, nivelEn(env, 5000), nivelEn(null, 10)],
  [env.niveles[0] + (env.niveles[1] - env.niveles[0]) * 0.5, true, 0, 0])
const corta = lineaDeVisemas('Hola.')
const estirada = estirarLinea(corta, 200, 800)
igual('la línea estirada a la voz: empieza y termina donde la voz', [estirada[0].desde, Math.round(estirada[estirada.length - 1].hasta)], [200, 800])
ok('…conserva el orden y las letras', estirada.every((t, i) => t.indice === corta[i].indice && t.visema === corta[i].visema))
igual('sin dónde estirar, una copia', estirarLinea(corta, 300, 300), corta)
igual('para el audio: a la voz si se sabe', lineaParaElAudio(corta, env, 1000)[0].desde, 200)
igual('…y si no, a todo el audio', Math.round(lineaParaElAudio(corta, null, 1000).slice(-1)[0].hasta), 1000)
igual('el ms de la frase: el reloj del audio si lo hay', msDeLaFrase({ inicio: 0, linea: corta, desfase: 0, reloj: () => 321 }, 99_999), 321)
igual('…si no, desde que empezó, con el desfase', msDeLaFrase({ inicio: 1000, linea: corta, desfase: 50 }, 1500), 450)
igual('el volumen de la frase: null sin audio', nivelDeLaFrase({ inicio: 0, linea: corta, desfase: 0 }, 100), null)

console.log('El audio: la cola con la voz del servidor')
const frase = (id: number, estado: FraseEnCola['estado'] = 'esperando'): FraseEnCola => ({ id, hablar: `Frase ${id}.`, mostrar: `Frase ${id}.`, estado })
igual('pide de a dos, las primeras', aPedir([frase(1), frase(2), frase(3)]), [1, 2])
igual('con una en vuelo, una más', aPedir([frase(1, 'pidiendo'), frase(2), frase(3)]), [2])
igual('con dos en vuelo, ninguna', aPedir([frase(1, 'lista'), frase(2, 'pidiendo'), frase(3, 'pidiendo'), frase(4)]), [])
igual('la primera lista suena', queHacerConLaPrimera([frase(1, 'lista'), frase(2, 'lista')]), { que: 'sonar', frase: frase(1, 'lista') })
igual('aunque la segunda llegue antes, se espera a la primera (siempre en orden)',
  queHacerConLaPrimera([frase(1, 'pidiendo'), frase(2, 'lista')]), { que: 'esperar' })
igual('si la primera falló, al navegador', queHacerConLaPrimera([frase(1, 'fallo'), frase(2, 'lista')]).que, 'navegador')
igual('vacía', queHacerConLaPrimera([]), { que: 'vacia' })
igual('marcar no resucita una que ya no está (se calló)', marcar([frase(2)], 1, 'lista'), [frase(2)])
igual('marcar cambia solo esa', marcar([frase(1), frase(2)], 2, 'lista').map(f => f.estado), ['esperando', 'lista'])
igual('sin configurar, sin permiso o el tope del día: el navegador por toda la visita',
  [trasUnFalloDelServidor(503), trasUnFalloDelServidor(401), trasUnFalloDelServidor(403), trasUnFalloDelServidor(429, true)],
  ['por_la_visita', 'por_la_visita', 'por_la_visita', 'por_la_visita'])
// Revisión del 03/12/2026: el 429 del límite por minuto apagaba la voz realista por toda la visita.
igual('el límite por minuto (un 429 sin el tope del día): solo esta respuesta', trasUnFalloDelServidor(429), 'por_esta_respuesta')
igual('el tope del día se reconoce por su cuerpo',
  [esElTopeDelDia({ detail: 'Por hoy…', tope: 'del_dia' }), esElTopeDelDia({ error: 'Rate limit exceeded: 60 per 1 minute' }),
    esElTopeDelDia(null), esElTopeDelDia('del_dia')],
  [true, false, false, false])
igual('la red o Azure caído: se vuelve a probar en la próxima respuesta',
  [trasUnFalloDelServidor(null), trasUnFalloDelServidor(502), trasUnFalloDelServidor(500)],
  ['por_esta_respuesta', 'por_esta_respuesta', 'por_esta_respuesta'])

console.log('El audio que se manda a escuchar')
const wav = wavPcm16([0, 1, -1, 0.5], 16000)
const dv = new DataView(wav.buffer)
igual('el WAV: RIFF, WAVE, PCM, mono, 16 kHz, 16 bits',
  [String.fromCharCode(...wav.slice(0, 4)), String.fromCharCode(...wav.slice(8, 12)), dv.getUint16(20, true), dv.getUint16(22, true),
    dv.getUint32(24, true), dv.getUint16(34, true), dv.getUint32(40, true), wav.length],
  ['RIFF', 'WAVE', 1, 1, 16000, 16, 8, 52])
igual('las muestras', [dv.getInt16(44, true), dv.getInt16(46, true), dv.getInt16(48, true)], [0, 32767, -32768])
igual('de 48 kHz a 16 kHz: un tercio de las muestras', remuestrear(new Array(4800).fill(0.25), 48000, 16000).length, 1600)
igual('…sin cambiar el valor', remuestrear([0.25, 0.25, 0.25], 48000, 16000)[0], 0.25)
igual('misma frecuencia: igual', Array.from(remuestrear([0.5, -0.5], 16000, 16000)), [0.5, -0.5])
igual('Firefox graba OGG/Opus: va directo', formatoDeGrabacion(t => t === 'audio/ogg;codecs=opus'), { tipo: 'audio/ogg;codecs=opus', aWav: false })
igual('Chrome graba WebM: se pasa a WAV', formatoDeGrabacion(t => t.startsWith('audio/webm')), { tipo: 'audio/webm;codecs=opus', aWav: true })
igual('Safari graba MP4: se pasa a WAV', formatoDeGrabacion(t => t === 'audio/mp4'), { tipo: 'audio/mp4', aWav: true })
igual('sin grabar nada', formatoDeGrabacion(() => false), null)

console.log('El oído del servidor: el fin del turno por silencio')
/** Pasa una serie de volúmenes (uno cada 50 ms desde `desde`) y devuelve los eventos que no son «nada», con su ms. */
function oir(niveles: number[], d = nuevoDetector(0), desde = 0) {
  const eventos: Array<[number, EventoDelTurno]> = []
  let det = d
  niveles.forEach((n, i) => {
    const r = paso(det, n, desde + (i + 1) * 50)
    det = r.detector
    if (r.evento !== 'nada') eventos.push([desde + (i + 1) * 50, r.evento])
  })
  return { eventos, detector: det }
}
const callado = (ms: number) => new Array(Math.round(ms / 50)).fill(0.003)
/** Una voz con sus sílabas: cada 250 ms, un respiro de 50 ms casi en silencio (como entre palabras). */
const conVoz = (ms: number, nivel = 0.08) => Array.from({ length: Math.round(ms / 50) }, (_, i) => (i % 5 === 4 ? 0.004 : nivel))
const turno = oir([...callado(500), ...conVoz(1000), ...callado(1500)])
igual('empieza a hablar a los ~160 ms de voz y termina después de 1,2 s de silencio',
  turno.eventos.map(([, e]) => e), ['empezo', 'fin'])
igual('…el fin llega 1,2 s después de la última voz (la última sílaba, a los 1450 ms)', turno.eventos[1][0], 1450 + SILENCIO_FIN_DE_TURNO_MS)
igual('una pausa corta (0,8 s) no corta el turno', oir([...conVoz(800), ...callado(800), ...conVoz(800), ...callado(1400)]).eventos.map(([, e]) => e),
  ['empezo', 'fin'])
igual('un golpe (100 ms de ruido) no es voz', oir([...callado(300), ...conVoz(100, 0.2), ...callado(3000)]).eventos, [])
igual('un ruido cortito que pasa el umbral se descarta: vuelve a grabar', oir([...conVoz(250), ...callado(1300)]).eventos.map(([, e]) => e),
  ['empezo', 'reempezar'])
const largo = oir(conVoz(TURNO_MAXIMO_MS + 500))
igual('un turno muy largo se manda igual', largo.eventos.map(([, e]) => e).slice(0, 2), ['empezo', 'muy_largo'])
const nadie = oir(callado(SILENCIO_PARA_REEMPEZAR_MS + 200))
igual('mucho silencio sin que nadie hable: vuelve a grabar (no junta silencio)', nadie.eventos[0][1], 'reempezar')
igual('después del fin no avisa más (hasta volver a grabar)', oir([...conVoz(600), ...callado(4000)]).eventos.map(([, e]) => e), ['empezo', 'fin'])
// Un zumbido parejo (un aire acondicionado): la primera grabación lo puede tomar por voz, pero el ruido se aprende.
let zumbido = nuevoDetector(0)
for (let vuelta = 0; vuelta < 3; vuelta++) {
  zumbido = reempezar(oir(new Array(120).fill(0.02), zumbido, vuelta * 6000).detector, (vuelta + 1) * 6000)
}
ok('con un zumbido parejo, el ruido de fondo se aprende', !esVoz(0.02, zumbido.ruido))
ok('…y la voz sigue contando', esVoz(0.12, zumbido.ruido))
igual('…y ya no dispara turnos', oir(new Array(60).fill(0.02), zumbido, 20_000).eventos, [])
const hablaDeCorrido = oir([...conVoz(6000, 0.1), ...callado(1400)])
igual('una voz que habla 6 s de corrido no se toma por ruido', hablaDeCorrido.eventos.map(([, e]) => e), ['empezo', 'fin'])
ok('el umbral nunca baja del mínimo', !esVoz(UMBRAL_MINIMO * 0.9, 0))
const deNuevo = reempezar(zumbido, 30_000)
ok('al volver a grabar, conserva el ruido aprendido', deNuevo.ruido === zumbido.ruido && deNuevo.inicio === 30_000 && !deNuevo.hablando && !deNuevo.cerrado)

console.log('El oído: cuál en cada navegador')
const c = (o: Partial<CondicionesDelOido>): CondicionesDelOido =>
  ({ hayReconocimiento: true, reconocimientoConfiable: true, servidor: false, puedeGrabar: true, navegadorNoAnda: false, puedeLocal: false, localNoAnda: false, ...o })
igual('Chrome, Edge, Safari: el del navegador', elegirOido(c({})), 'navegador')
igual('Firefox con el oído del servidor: el del servidor (aunque diga que tiene reconocimiento)',
  elegirOido(c({ reconocimientoConfiable: false, servidor: true })), 'servidor')
igual('Firefox sin la clave en el servidor: ninguno (Clara pide que le escriban, no dice «Te escucho»)',
  elegirOido(c({ reconocimientoConfiable: false, servidor: false })), 'ninguno')
igual('Firefox mientras no se sabe del servidor: todavía nada', elegirOido(c({ reconocimientoConfiable: false, servidor: null })), null)
igual('sin reconocimiento y con el servidor: el del servidor', elegirOido(c({ hayReconocimiento: false, servidor: true })), 'servidor')
igual('…pero si no puede grabar, ninguno', elegirOido(c({ hayReconocimiento: false, servidor: true, puedeGrabar: false })), 'ninguno')
igual('si el del navegador no anda, el del servidor', elegirOido(c({ navegadorNoAnda: true, servidor: true })), 'servidor')
igual('qué errores dicen que el del navegador no anda (sin haber entendido nada todavía)',
  ['service-not-allowed', 'language-not-supported', 'not-allowed', 'network', 'no-speech', null].map(x => elNavegadorNoAnda(x)),
  [true, true, false, true, false, false])
igual('…«network» después de haber entendido algo es un corte de la red: se sigue con el del navegador',
  ['service-not-allowed', 'network'].map(x => elNavegadorNoAnda(x, true)), [true, false])

console.log('El oído: en qué navegadores anda el reconocimiento del navegador (Ivan, 03/12/2026: «tienen que funcionar en todos»)')
const UA_CHROME = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36'
igual('Chrome por sus marcas', reconocimientoConfiable(UA_CHROME, ['Chromium', 'Google Chrome', 'Not_A Brand'], false), true)
igual('Edge por sus marcas', reconocimientoConfiable(UA_CHROME + ' Edg/142.0.0.0', ['Chromium', 'Microsoft Edge', 'Not_A Brand'], false), true)
igual('Opera por sus marcas: no (tiene SpeechRecognition pero nunca devuelve nada)',
  reconocimientoConfiable(UA_CHROME + ' OPR/127.0.0.0', ['Chromium', 'Opera', 'Not_A Brand'], false), false)
igual('Opera sin marcas, por el agente: no', reconocimientoConfiable(UA_CHROME + ' OPR/127.0.0.0', null, false), false)
igual('Opera GX y Opera en el celular: no', [
  reconocimientoConfiable(UA_CHROME + ' OPR/127.0.0.0 (Edition GX-CN)', null, false),
  reconocimientoConfiable('Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0 Mobile Safari/537.36 OPR/90.1', null, false),
], [false, false])
igual('Brave (copia el agente y las marcas de Chromium): no, por navigator.brave', reconocimientoConfiable(UA_CHROME, ['Chromium', 'Brave', 'Not_A Brand'], true), false)
igual('Vivaldi (sus marcas no dicen Google Chrome): no', reconocimientoConfiable(UA_CHROME, ['Chromium', 'Not_A Brand'], false), false)
igual('Samsung Internet: no', reconocimientoConfiable('Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/27.0 Chrome/125.0 Mobile Safari/537.36', null, false), false)
igual('Firefox: no', reconocimientoConfiable('Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0', null, false), false)
igual('Safari en la Mac y en el iPhone: sí', [
  reconocimientoConfiable('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15', null, false),
  reconocimientoConfiable('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1', null, false),
], [true, true])
igual('Opera (o cualquiera que no sea Chrome, Edge o Safari) sin servidor: el oído local, no el del navegador',
  elegirOido(c({ reconocimientoConfiable: false, servidor: false, puedeLocal: true })), 'local')
igual('quién es Firefox', [
  esFirefox('Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:140.0) Gecko/20100101 Firefox/140.0'),
  esFirefox('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/142.0.0.0 Safari/537.36 Edg/142.0.0.0'),
  esFirefox('Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'),
], [true, false, false])

console.log('El oído local (Whisper en el navegador, 03/12/2026): cuándo se usa')
igual('Firefox sin el servicio de voz en el servidor y con lo que hace falta: el local',
  elegirOido(c({ reconocimientoConfiable: false, servidor: false, puedeLocal: true })), 'local')
igual('…si el servidor tiene el servicio de voz, el del servidor (aunque pueda el local)',
  elegirOido(c({ reconocimientoConfiable: false, servidor: true, puedeLocal: true })), 'servidor')
igual('…mientras no se sabe del servidor, todavía nada (no se elige el local antes de tiempo)',
  elegirOido(c({ reconocimientoConfiable: false, servidor: null, puedeLocal: true })), null)
igual('…si el local no pudo prepararse en esta visita, ninguno (se le escribe)',
  elegirOido(c({ reconocimientoConfiable: false, servidor: false, puedeLocal: true, localNoAnda: true })), 'ninguno')
igual('…si no puede grabar, ninguno', elegirOido(c({ reconocimientoConfiable: false, servidor: false, puedeLocal: true, puedeGrabar: false })), 'ninguno')
igual('Chrome o Edge con su reconocimiento: el del navegador, nunca el local',
  elegirOido(c({ servidor: false, puedeLocal: true })), 'navegador')
igual('…pero si el del navegador no anda y no hay servidor, el local',
  elegirOido(c({ navegadorNoAnda: true, servidor: false, puedeLocal: true })), 'local')

console.log('El oído local: el modelo, la descarga y lo que entendió')
igual('Whisper base, en una revisión fija (un commit, no «main»)',
  [MODELO_DEL_OIDO.id, /^[0-9a-f]{40}$/.test(MODELO_DEL_OIDO.revision)], ['onnx-community/whisper-base', true])
igual('baja unos 94 MB (el modelo, 80, y el motor, 14)',
  [megas(BYTES_TOTALES), megas(ARCHIVOS_DEL_MODELO.reduce((s, a) => s + a.bytes, 0)), megas(MOTOR_DEL_OIDO.wasm.bytes)], [94, 80, 14])
// Lo que se dice que pesa el motor es lo que pesa el que trae transformers.js (si se actualiza, avisa acá).
igual('el peso del motor es el del instalado', [MOTOR_DEL_OIDO.wasm, MOTOR_DEL_OIDO.mjs].map(m => {
  try { return statSync(`node_modules/onnxruntime-web/dist/${m.archivo}`).size } catch { return 'no está' }
}), [MOTOR_DEL_OIDO.wasm.bytes, MOTOR_DEL_OIDO.mjs.bytes])
igual('la dirección de un archivo (su clave en la caché del navegador)', urlDelArchivo('onnx/encoder_model_quantized.onnx'),
  `https://huggingface.co/onnx-community/whisper-base/resolve/${MODELO_DEL_OIDO.revision}/onnx/encoder_model_quantized.onnx`)
// transformers.js mira si existe tokenizer_config.json en «main»: también va a la revisión fija (en la caché y en la red).
igual('lo pedido en «main» va a la revisión fija',
  fijarRevision('https://huggingface.co/onnx-community/whisper-base/resolve/main/tokenizer_config.json'), urlDelArchivo('tokenizer_config.json'))
igual('…lo demás queda igual', [urlDelArchivo('config.json'), 'https://huggingface.co/otro/modelo/resolve/main/config.json'].map(fijarRevision),
  [urlDelArchivo('config.json'), 'https://huggingface.co/otro/modelo/resolve/main/config.json'])
const MOTOR_URL = 'https://core.example/_next/static/media/ort-wasm-simd-threaded.0abc.wasm'
const todoGuardado = [...ARCHIVOS_DEL_MODELO.map(a => urlDelArchivo(a.archivo)), MOTOR_URL]
igual('sin nada guardado, falta todo', faltaBajar([], MOTOR_URL), BYTES_TOTALES)
igual('con todo guardado, no falta nada (no se avisa la descarga y puede arrancar sola)', faltaBajar(todoGuardado, MOTOR_URL), 0)
igual('con el modelo guardado pero otro motor (se actualizó), falta el motor',
  faltaBajar(todoGuardado.slice(0, -1).concat('https://core.example/viejo.wasm'), MOTOR_URL), MOTOR_DEL_OIDO.wasm.bytes)
igual('lo de otra revisión del modelo no cuenta como guardado',
  faltaBajar(todoGuardado.map(u => u.replace(MODELO_DEL_OIDO.revision, 'main')), MOTOR_URL), BYTES_TOTALES - MOTOR_DEL_OIDO.wasm.bytes)

const ENC = 'onnx/encoder_model_quantized.onnx'
let d = descargaNueva()
d = avanzar(d, ENC, 10_000_000)
d = avanzar(d, ENC, 5_000_000)
igual('un aviso atrasado no resta', d.bajado[ENC], 10_000_000)
d = avanzar(d, ENC, 99_000_000)
igual('un archivo no cuenta más que su peso', d.bajado[ENC], 23201314)
igual('un archivo que no está en la lista no cuenta', avanzar(d, 'otra-cosa.json', 5), d)
igual('el avance, en MB y porcentaje', avance(d), { megasBajados: 23, megasTotales: 94, porcentaje: 24 })
let todo = descargaNueva()
for (const a of ARCHIVOS_DEL_MODELO) todo = avanzar(todo, a.archivo, a.bytes)
ok('sin el motor, todavía no bajó todo', !bajoTodo(todo))
todo = avanzar(todo, MOTOR_DEL_OIDO.wasm.archivo, MOTOR_DEL_OIDO.wasm.bytes)
ok('con el motor, bajó todo', bajoTodo(todo))
igual('…y el avance llega a 100 sin pasarse', avance(todo).porcentaje, 100)

const avisos = (ms: MensajeDelOido[], desde: FaseDelOido = SIN_EMPEZAR) => ms.reduce(alAvisoDelOido, desde).fase
igual('el primer aviso de avance: bajando', avisos([{ tipo: 'progreso', archivo: ENC, cargado: 1000 }]), 'bajando')
igual('bajó todo: «ya casi» (arma el modelo)', avisos([{ tipo: 'progreso', archivo: ENC, cargado: 1000 }, { tipo: 'cargando' }]), 'cargando')
igual('un avance atrasado no vuelve a mostrar la barra',
  avisos([{ tipo: 'cargando' }, { tipo: 'progreso', archivo: ENC, cargado: 2000 }]), 'cargando')
igual('listo', avisos([{ tipo: 'cargando' }, { tipo: 'listo' }]), 'listo')
igual('después de listo, nada lo cambia', avisos([{ tipo: 'listo' }, { tipo: 'progreso', archivo: ENC, cargado: 5 }, { tipo: 'no_pudo', motivo: 'equipo', detalle: '' }]), 'listo')
igual('no pudo: queda así (y dice por qué)', [{ tipo: 'no_pudo', motivo: 'descarga', detalle: 'x' } as MensajeDelOido, { tipo: 'listo' } as MensajeDelOido].reduce(alAvisoDelOido, SIN_EMPEZAR),
  { fase: 'no_pudo', motivo: 'descarga' })
igual('lo que pasa a texto no cambia la fase', avisos([{ tipo: 'listo' }, { tipo: 'texto', id: 1, texto: 'hola', ms: 3 }]), 'listo')

const DE_LA_RED = [
  'TypeError: NetworkError when attempting to fetch resource.',
  'TypeError: Failed to fetch',
  'Could not locate file: "https://huggingface.co/onnx-community/whisper-base/resolve/x/onnx/encoder_model_quantized.onnx".',
  'Error (502) occurred while trying to load file: "https://huggingface.co/x".',
  'No se pudo bajar el motor del oído (HTTP 404)',
  'no available backend found. ERR: [wasm] TypeError: Failed to fetch dynamically imported module',
  // Firefox 161, si la descarga se corta a la mitad (medido en la revisión del 03/12/2026).
  'TypeError: Error in input stream',
  'Error in input stream',
  'AbortError: The operation was aborted. ',
  'TypeError: network error',
]
const DEL_EQUIPO = [
  'RuntimeError: Aborted(OOM)',
  'RangeError: WebAssembly.Memory(): could not allocate memory',
  'no available backend found. ERR: [wasm] RuntimeError: Aborted(CompileError: wasm validation error)',
]
igual('por qué no pudo: lo de la red es la descarga, también armando el modelo',
  [false, true].map(yaBajoTodo => DE_LA_RED.map(d => motivoDelError(d, yaBajoTodo))),
  [DE_LA_RED.map(() => 'descarga'), DE_LA_RED.map(() => 'descarga')])
igual('…lo del equipo es del equipo, aunque falte bajar',
  [false, true].map(yaBajoTodo => DEL_EQUIPO.map(d => motivoDelError(d, yaBajoTodo))),
  [DEL_EQUIPO.map(() => 'equipo'), DEL_EQUIPO.map(() => 'equipo')])
igual('…y si el error no lo dice: bajando, la descarga; armando el modelo, el equipo',
  [motivoDelError('Unexpected end of data', false), motivoDelError('Unexpected end of data', true)], ['descarga', 'equipo'])

igual('una descarga colgada se da por perdida a los 30 s sin avanzar', DESCARGA_COLGADA_MS, 30_000)

// Antes de bajar: que haya micrófono y que el saludo no avise lo que no va a pasar.
ok('con un micrófono conectado, hay entrada de audio',
  hayEntradaDeAudio([{ kind: 'videoinput' }, { kind: 'audiooutput' }, { kind: 'audioinput' }]))
ok('…con solo parlantes o cámara (o nada), no: no se baja nada',
  !hayEntradaDeAudio([{ kind: 'audiooutput' }, { kind: 'videoinput' }]) && !hayEntradaDeAudio([]))
const alSaludar = (o: Partial<Parameters<typeof bajaAlSaludar>[0]>) =>
  bajaAlSaludar({ oido: 'local', fase: 'sin_empezar', faltan: BYTES_TOTALES, microfono: 'desconocido', ...o })
igual('el saludo avisa lo que falta bajar (Firefox, sin saber del permiso)', alSaludar({}), BYTES_TOTALES)
igual('…también si el permiso todavía no se pidió', alSaludar({ microfono: 'prompt' }), BYTES_TOTALES)
igual('…con el micrófono bloqueado no avisa nada (no va a bajar)', alSaludar({ microfono: 'denied' }), 0)
igual('…ni si ya está guardado, ni si ya está listo, ni con otro oído',
  [alSaludar({ faltan: 0 }), alSaludar({ fase: 'listo' }), alSaludar({ oido: 'navegador' }), alSaludar({ oido: 'ninguno' })], [0, 0, 0, 0])
igual('…mientras no se sabe cuánto falta, nada', alSaludar({ faltan: null }), 0)

igual('a 16 kHz: 1,5 s son 24.000 muestras', muestrasA16k(1.5), 24_000)
igual('…y nunca más de 30 s (lo que escucha Whisper de una vez)', muestrasA16k(45), 480_000)
igual('…sin audio, nada', [muestrasA16k(0), muestrasA16k(NaN)], [0, 0])
igual('dos canales a uno: el promedio', Array.from(aMono([[1, 0.5, 0], [0, 0.5, 1]])), [0.5, 0.5, 0.5])
igual('…de largos distintos, el más corto', aMono([[1, 1, 1], [0, 0]]).length, 2)
igual('…sin canales, nada', aMono([]).length, 0)

igual('lo que entendió, sin espacios de más', limpiarLoQueEntendio('  ¿Qué tareas tengo para hoy?  '), '¿Qué tareas tengo para hoy?')
igual('sin las marcas de sonido', limpiarLoQueEntendio('(risas) Armame un texto [Música] para el banner ♪'), 'Armame un texto para el banner')
igual('los inventos de Whisper sin voz clara no son un turno', [
  'Subtítulos realizados por la comunidad de Amara.org',
  '¡Gracias por ver el video!',
  '[Música]',
  '♪♪',
  '¡Suscríbete al canal!',
].map(limpiarLoQueEntendio), ['', '', '', '', ''])
igual('«Gracias» o «Chau» solos sí: se los pueden decir a Clara', [limpiarLoQueEntendio('Gracias.'), limpiarLoQueEntendio('Chau, Clara.')],
  ['Gracias.', 'Chau, Clara.'])

console.log('Lo que se copia no se lee')
igual('los bloques de un mensaje', bloquesDeTexto('Te paso la fórmula:\n```excel\n=SUMA(A1:A3)\n```\nPegala en B1.'), [
  { tipo: 'texto', texto: 'Te paso la fórmula:' },
  { tipo: 'codigo', texto: '=SUMA(A1:A3)' },
  { tipo: 'texto', texto: 'Pegala en B1.' },
])
igual('un bloque sin cerrar (todavía llega) es para copiar', bloquesDeTexto('Mirá:\n```\nHola Ana,\nte escribo'), [
  { tipo: 'texto', texto: 'Mirá:' }, { tipo: 'codigo', texto: 'Hola Ana,\nte escribo' }])
igual('sin bloques, todo texto', bloquesDeTexto('Hola.'), [{ tipo: 'texto', texto: 'Hola.' }])
igual('la frase del cerco no se dice y abre el bloque', fueraDelCodigo('```excel', false), { hablar: '', enCodigo: true })
igual('adentro, nada se dice', fueraDelCodigo('=SI(A1>10;"sí";"no")', true), { hablar: '', enCodigo: true })
igual('el cerco de cierre cierra', fueraDelCodigo('```', true), { hablar: '', enCodigo: false })
igual('en la misma frase: se dice lo de afuera', fueraDelCodigo('Usá ```=SUMA(A1:A3)``` en la celda.', false),
  { hablar: 'Usá en la celda.', enCodigo: false })
igual('las frases de un mensaje con un bloque, una por una', (() => {
  let adentro = false
  const dicho: string[] = []
  for (const f of partirEnFrases('Te paso la fórmula.\n```\n=SUMA(A1:A3)\n```\nPegala en B1.', true).frases) {
    const r = fueraDelCodigo(f, adentro)
    adentro = r.enCodigo
    if (r.hablar) dicho.push(r.hablar)
  }
  return dicho
})(), ['Te paso la fórmula.', 'Pegala en B1.'])

console.log('Las fuentes de la búsqueda web')
igual('el fin trae las fuentes', leerEventos(ev({ tipo: 'fin', motivo: 'end_turn', cortada: false, fuentes: [
  { titulo: 'El pronóstico', url: 'https://www.meteorologia.com.uy/pronostico' }] })).eventos,
[{ tipo: 'fin', motivo: 'end_turn', cortada: false, fuentes: [{ titulo: 'El pronóstico', url: 'https://www.meteorologia.com.uy/pronostico' }] }])
igual('solo links http(s), con título, como mucho 4', fuentesValidas([
  { titulo: 'a', url: 'javascript:alert(1)' }, { url: 'https://x.example/1' }, null, 'https://y.example',
  { titulo: 'b', url: 'https://x.example/2' }, { titulo: 'c', url: 'http://x.example/3' }, { titulo: 'd', url: 'https://x.example/4' },
  { titulo: 'e', url: 'https://x.example/5' },
]), [
  { titulo: 'https://x.example/1', url: 'https://x.example/1' }, { titulo: 'b', url: 'https://x.example/2' },
  { titulo: 'c', url: 'http://x.example/3' }, { titulo: 'd', url: 'https://x.example/4' },
])
igual('sin fuentes, el fin queda como antes', leerEventos(ev({ tipo: 'fin', motivo: 'end_turn', cortada: false, fuentes: [] })).eventos,
  [{ tipo: 'fin', motivo: 'end_turn', cortada: false }])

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

// ---------------------------------------------------------------------------
// La cola de la voz del servidor (MotorDeVoz), con dobles del <audio> y del
// pedido. Revisión del 03/12/2026: no tenía ninguna prueba automática (el
// orden, la caída al navegador a mitad de respuesta, callar, salir).

/** Un <audio> de mentira: anota lo que suena; `terminar()` es el fin de la frase. */
class AudioFalso implements AudioDeLaVoz {
  src = ''
  currentTime = 0
  duration = NaN
  onended: ((ev: Event) => unknown) | null = null
  onerror: ((ev: Event | string) => unknown) | null = null
  sonados: string[] = []
  pausas = 0
  bloqueado = false
  play() {
    if (this.bloqueado) return Promise.reject(Object.assign(new Error('bloqueado'), { name: 'NotAllowedError' }))
    this.sonados.push(this.src)
    return Promise.resolve()
  }
  pause() { this.pausas++ }
  removeAttribute(nombre: string) { if (nombre === 'src') this.src = '' }
  terminar() { this.onended?.(new Event('ended')) }
  romper() { this.onerror?.(new Event('error')) }
}

type PedidoFalso = { texto: string; signal: AbortSignal; responder: (r: RespuestaDeVoz) => void }

function armarMotor() {
  const audio = new AudioFalso()
  const pedidos: PedidoFalso[] = []
  const textoDeLaUrl = new Map<string, string>()
  const soltadas: string[] = []
  const vistas: VistaDeLaVoz[] = []
  const caidas: Caida[] = []
  const reloj = { current: { frase: null as FraseQueSuena | null, frases: 0 } }
  let n = 0
  const puertos: PuertosDeLaVoz = {
    pedirVoz: (texto, signal) => new Promise(responder => pedidos.push({ texto, signal, responder })),
    medirAudio: async () => ({ envolvente: { niveles: [0, 1, 1, 0], msPorPaso: 20 }, duracionMs: 80 }),
    crearAudio: () => audio,
    urlDe: datos => {
      const url = `blob:${++n}`
      textoDeLaUrl.set(url, new TextDecoder().decode(datos as ArrayBuffer))
      return url
    },
    soltarUrl: url => { soltadas.push(url) },
    ahora: () => 0,
  }
  const motor = new MotorDeVoz(reloj, v => vistas.push(v), c => caidas.push(c), puertos)
  const texto = (url: string) => textoDeLaUrl.get(url) ?? ''
  return { motor, audio, pedidos, soltadas, vistas, caidas, reloj, texto }
}
const audioDe = (texto: string): RespuestaDeVoz => ({
  ok: true, status: 200, arrayBuffer: async () => new TextEncoder().encode(texto).buffer as ArrayBuffer, json: async () => null,
})
const errorDe = (status: number, cuerpo: unknown = null): RespuestaDeVoz => ({
  ok: false, status, arrayBuffer: async () => new ArrayBuffer(0), json: async () => cuerpo,
})
const tic = () => new Promise(r => setTimeout(r, 0))

async function laColaDeLaVozDelServidor() {
  console.log('La cola de la voz del servidor (MotorDeVoz)')

  // A, B y C: B llega antes que A, pero suenan en orden.
  const a = armarMotor()
  a.motor.decir('Frase A.')
  a.motor.decir('Frase B.')
  a.motor.decir('Frase C.')
  igual('pide dos a la vez', a.pedidos.map(p => p.texto), ['Frase A.', 'Frase B.'])
  ok('…y ya dice que habla', a.vistas[a.vistas.length - 1].hablando)
  a.pedidos[1].responder(audioDe('Frase B.'))
  await tic()
  igual('si B llega antes que A, no suena nada todavía', a.audio.sonados.length, 0)
  igual('…y pide C (sigue habiendo dos en vuelo)', a.pedidos.map(p => p.texto), ['Frase A.', 'Frase B.', 'Frase C.'])
  a.pedidos[0].responder(audioDe('Frase A.'))
  await tic()
  igual('llega A: suena A', a.texto(a.audio.src), 'Frase A.')
  ok('…la boca sigue la frase A, con el reloj del audio', a.reloj.current.frase?.texto === 'Frase A.' && !!a.reloj.current.frase?.reloj)
  igual('…y se ve la frase A', a.vistas[a.vistas.length - 1].fraseActual, 'Frase A.')
  a.pedidos[2].responder(audioDe('Frase C.'))
  await tic()
  let termino = 0
  a.motor.terminar(() => termino++)
  a.audio.terminar()
  await tic()
  igual('termina A: suena B', a.texto(a.audio.src), 'Frase B.')
  a.audio.terminar()
  await tic()
  igual('termina B: suena C', a.texto(a.audio.src), 'Frase C.')
  igual('…y todavía no avisó que terminó', termino, 0)
  a.audio.terminar()
  await tic()
  igual('A, B y C, en orden', a.audio.sonados.map(a.texto), ['Frase A.', 'Frase B.', 'Frase C.'])
  igual('al final avisa una sola vez', termino, 1)
  ok('…deja de hablar y suelta la boca', !a.vistas[a.vistas.length - 1].hablando && a.reloj.current.frase === null)
  igual('…y suelta las tres URL', a.soltadas.length, 3)
  igual('…sin pasarle nada al navegador', a.caidas.length, 0)
  a.motor.destruir()

  // B no llega (Azure caído): B y C, al navegador, después de A.
  const b = armarMotor()
  b.motor.decir('Frase A.')
  b.motor.decir('Frase B.')
  b.motor.decir('Frase C.')
  b.pedidos[0].responder(audioDe('Frase A.'))
  await tic()
  b.pedidos[1].responder(errorDe(502))
  await tic()
  igual('si B falla, A sigue sonando', b.texto(b.audio.src), 'Frase A.')
  igual('…y no se cae a mitad de A', b.caidas.length, 0)
  let fin = 0
  b.motor.terminar(() => fin++)
  b.audio.terminar()
  await tic()
  igual('termina A: B y C las dice el navegador', b.caidas.map(c => c.pendientes.map(p => p.hablar)), [['Frase B.', 'Frase C.']])
  igual('…solo por esta respuesta', b.caidas[0]?.hasta, 'por_esta_respuesta')
  ok('…con el aviso de que terminó (lo da el navegador)', !!b.caidas[0]?.alTerminar && fin === 0)
  ok('…y el pedido de C, cortado', b.pedidos[2]?.signal.aborted === true)
  igual('…sin volver a sonar nada', b.audio.sonados.length, 1)
  b.motor.destruir()

  // El 429: el tope del día deja la voz del servidor por la visita; el límite por minuto, no.
  for (const [nombre, cuerpo, hasta] of [
    ['el tope del día', { detail: 'Por hoy…', tope: 'del_dia' }, 'por_la_visita'],
    ['el límite por minuto', { error: 'Rate limit exceeded: 60 per 1 minute' }, 'por_esta_respuesta'],
  ] as const) {
    const c = armarMotor()
    c.motor.decir('Frase A.')
    c.pedidos[0].responder(errorDe(429, cuerpo))
    await tic()
    igual(`un 429 por ${nombre}: ${hasta}`, c.caidas.map(x => [x.hasta, x.pendientes.length]), [[hasta, 1]])
    c.motor.destruir()
  }

  // Callar: corta el audio y lo que faltaba pedir, sin avisos.
  const d = armarMotor()
  d.motor.decir('Frase A.')
  d.motor.decir('Frase B.')
  d.pedidos[0].responder(audioDe('Frase A.'))
  await tic()
  let avisado = 0
  d.motor.terminar(() => avisado++)
  d.motor.callar()
  ok('callar pausa el audio', d.audio.pausas === 1)
  ok('…corta el pedido de B', d.pedidos[1].signal.aborted)
  ok('…deja de hablar y suelta la boca', !d.vistas[d.vistas.length - 1].hablando && d.reloj.current.frase === null)
  d.pedidos[1].responder(audioDe('Frase B.'))
  d.audio.terminar()
  await tic()
  igual('…y después no suena ni avisa nada', [d.audio.sonados.length, avisado, d.caidas.length], [1, 0, 0])

  // Salir de la página: lo mismo, y el <audio> sin fuente.
  const e = armarMotor()
  e.motor.decir('Frase A.')
  e.pedidos[0].responder(audioDe('Frase A.'))
  await tic()
  e.motor.destruir()
  ok('al salir, pausa el audio y le saca la fuente', e.audio.pausas === 1 && e.audio.src === '')

  // El navegador no la deja sonar sin un toque: «Tocá para escucharla».
  const f = armarMotor()
  f.audio.bloqueado = true
  f.motor.decir('Frase A.')
  f.pedidos[0].responder(audioDe('Frase A.'))
  await tic()
  ok('bloqueada: lo dice', f.vistas[f.vistas.length - 1].bloqueada)
  f.audio.bloqueado = false
  f.motor.desbloquear()
  await tic()
  igual('…en el toque, suena lo que faltaba', f.audio.sonados.map(f.texto), ['Frase A.'])
  ok('…y ya no está bloqueada', !f.vistas[f.vistas.length - 1].bloqueada)
  f.motor.destruir()

  // El audio no se puede reproducir: esa frase y las que siguen, al navegador.
  const g = armarMotor()
  g.motor.decir('Frase A.')
  g.motor.decir('Frase B.')
  g.pedidos[0].responder(audioDe('Frase A.'))
  g.pedidos[1].responder(audioDe('Frase B.'))
  await tic()
  g.audio.romper()
  await tic()
  igual('si el audio se rompe, A y B al navegador', g.caidas.map(c => c.pendientes.map(p => p.hablar)), [['Frase A.', 'Frase B.']])
  g.motor.destruir()
}

laLecturaDeLaRespuesta()
  .then(laColaDeLaVozDelServidor)
  .catch(e => { fallos++; console.log(`  FALLA una prueba asíncrona tiró: ${e}`) })
  .then(() => {
    if (fallos) { console.log(`\n${fallos} prueba(s) fallaron`); process.exit(1) }
    console.log('\nclara: todo bien')
  })
