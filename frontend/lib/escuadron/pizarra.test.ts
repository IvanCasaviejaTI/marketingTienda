/**
 * Las pruebas de la pizarra en palabras (20/12/2026): qué sigue con cada cosa según cómo va y a quién le toca, la
 * nota de lo que pasó con la decisión de Ivan, el renglón `lo_construye:` del plan, que va como etiqueta, y la vista
 * corta de los textos largos. Sin navegador: `npm run test:escuadron`.
 */
import { cajaDeDecision, queSigue, separarLoConstruye, sinRenglonesEnBlanco, type ParaQueSigue } from './pizarra'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const pedido = (estado: string, extra: Partial<ParaQueSigue> = {}): ParaQueSigue => ({ estado, es_pedido_de_cambio: true, ...extra })
const clave = (c: ParaQueSigue) => queSigue(c)?.clave ?? null
const PLAN_DE_CLAUDE = 'lo_construye: Claude con Ivan\n\nQué se va a hacer:\n- Tres preguntas arriba\n- El detalle, plegado'

// ---------------------------------------------------------------------------
console.log('El renglón lo_construye del plan')
igual('el renglón se saca del plan y queda quién lo construye', separarLoConstruye(PLAN_DE_CLAUDE),
  { plan: 'Qué se va a hacer:\n- Tres preguntas arriba\n- El detalle, plegado', loConstruye: 'Claude con Ivan' })
igual('un plan sin el renglón vuelve tal cual (con sus saltos de línea)', separarLoConstruye('1. Un filtro\n\n2. Un botón\n'),
  { plan: '1. Un filtro\n\n2. Un botón\n', loConstruye: null })
igual('sin plan, nada', [separarLoConstruye(''), separarLoConstruye(undefined), separarLoConstruye(null)],
  [{ plan: '', loConstruye: null }, { plan: '', loConstruye: null }, { plan: '', loConstruye: null }])
igual('con renglones en blanco antes, con \\r\\n y con punto al final', separarLoConstruye('\n  lo_construye: Claude con Ivan.\r\nPaso 1'),
  { plan: 'Paso 1', loConstruye: 'Claude con Ivan' })
igual('como código o en negrita, también',
  [separarLoConstruye('`lo_construye: Claude con Ivan`\nPaso 1').loConstruye, separarLoConstruye('**lo_construye:** Claude con Ivan\nPaso 1').loConstruye,
    separarLoConstruye('LO_CONSTRUYE : Claude con Ivan').loConstruye],
  ['Claude con Ivan', 'Claude con Ivan', 'Claude con Ivan'])
igual('si es todo el plan, el plan queda vacío', separarLoConstruye('lo_construye: Claude con Ivan'), { plan: '', loConstruye: 'Claude con Ivan' })
igual('el renglón vacío se saca, sin etiqueta', separarLoConstruye('lo_construye:\nPaso 1'), { plan: 'Paso 1', loConstruye: null })
igual('solo si es el primer renglón (en el medio es parte del plan)', separarLoConstruye('Paso 1\nlo_construye: Claude con Ivan').loConstruye, null)
igual('otra palabra que empieza igual no es el renglón', separarLoConstruye('lo_construyendo: algo\nPaso 1').loConstruye, null)

// ---------------------------------------------------------------------------
console.log('Qué sigue con un pedido de cambio')
igual('anotado: el Escuadrón arma el plan', clave(pedido('anotado')), 'armaElPlan')
igual('anotado con lo que quería cambiar: lo rehace', clave(pedido('anotado', { respuesta: 'Que filtre por local' })), 'rehaceElPlan')
igual('…una respuesta en blanco no cuenta', clave(pedido('anotado', { respuesta: '   ' })), 'armaElPlan')
igual('plan listo y quien mira lo puede aprobar: le toca a él (acá abajo)', queSigue(pedido('plan_listo', { puede_responder: true })),
  { clave: 'apruebaVos', teToca: true, termino: false })
igual('…si llegó por mail, también respondiendo el mail', queSigue(pedido('plan_listo', { puede_responder: true, llego_por_correo: true })),
  { clave: 'apruebaVosOMail', teToca: true, termino: false })
igual('plan listo y quien mira no lo aprueba: espera a quien lo pidió', queSigue(pedido('plan_listo')),
  { clave: 'apruebaQuienPidio', teToca: false, termino: false })
igual('…si llegó por mail, acá o por mail', clave(pedido('plan_listo', { llego_por_correo: true })), 'apruebaQuienPidioOMail')
igual('aprobado: lo construye el Escuadrón', clave(pedido('aprobado')), 'loConstruyeElEscuadron')
igual('en curso: lo está construyendo el Escuadrón', queSigue(pedido('en_curso')), { clave: 'loEstaConstruyendo', teToca: false, termino: false })
igual('en curso, si lo construye Claude con Ivan, lo dice (con quién)', queSigue(pedido('en_curso', { plan: PLAN_DE_CLAUDE })),
  { clave: 'loConstruyeAparte', teToca: false, termino: false, quien: 'Claude con Ivan' })
igual('…aprobado o anotado, también (las rutinas no lo tocan)',
  [clave(pedido('aprobado', { plan: PLAN_DE_CLAUDE })), clave(pedido('anotado', { plan: PLAN_DE_CLAUDE, respuesta: 'x' }))],
  ['loConstruyeAparte', 'loConstruyeAparte'])
igual('…con el plan listo igual espera que lo aprueben', clave(pedido('plan_listo', { plan: PLAN_DE_CLAUDE, puede_responder: true })), 'apruebaVos')
igual('para Ivan, visto por Ivan: le toca decidir acá abajo', queSigue(pedido('para_ivan', { puede_decidir: true })),
  { clave: 'decidiVos', teToca: true, termino: false })
igual('para Ivan, visto por otro: Ivan decide', queSigue(pedido('para_ivan')), { clave: 'decideIvan', teToca: false, termino: false })
igual('Ivan ya decidió y falta que el Escuadrón lo haga: eso, y ya no le toca',
  queSigue(pedido('para_ivan', { puede_decidir: true, decision: 'a_produccion', decision_pendiente: true })),
  { clave: 'decisionPendiente', teToca: false, termino: false, decision: 'a_produccion' })
igual('…una decisión que ya se hizo no está pendiente', clave(pedido('para_ivan', { puede_decidir: true, decision: 'a_pruebas', decision_pendiente: false })),
  'decidiVos')
igual('hecho: publicado (lo que pasó)', queSigue(pedido('hecho')), { clave: 'publicado', teToca: false, termino: true })
igual('descartado: no se publica (lo que pasó)', queSigue(pedido('descartado')), { clave: 'descartado', teToca: false, termino: true })
igual('un estado que no se conoce: nada', queSigue(pedido('otro')), null)

// ---------------------------------------------------------------------------
console.log('Qué sigue con lo anotado a mano y el plan grande')
igual('cada estado, su frase simple', ['anotado', 'en_curso', 'hecho', 'descartado', 'plan_listo'].map(estado => clave({ estado })),
  ['simpleAnotado', 'simpleEnCurso', 'simpleHecho', 'simpleDescartado', null])
igual('lo hecho y lo descartado es lo que pasó', ['anotado', 'en_curso', 'hecho', 'descartado'].map(estado => queSigue({ estado })?.termino),
  [false, false, true, true])
igual('a nadie le toca nada, aunque venga con datos de pedido', queSigue({ estado: 'en_curso', puede_decidir: true, puede_responder: true }),
  { clave: 'simpleEnCurso', teToca: false, termino: false })
igual('…pero si está para Ivan con su PR, él decide igual (los botones son del servidor)',
  [clave({ estado: 'para_ivan', puede_decidir: true }), clave({ estado: 'para_ivan' })], ['decidiVos', 'decideIvan'])
igual('…y una decisión de Ivan que falta hacer se dice igual (como antes, en cualquier tarjeta)',
  clave({ estado: 'para_ivan', decision: 'no', decision_pendiente: true }), 'decisionPendiente')

// ---------------------------------------------------------------------------
console.log('La nota de lo que pasó con la decisión de Ivan')
igual('publicado por «A producción»: la nota cuenta eso mismo y va sola',
  queSigue(pedido('hecho', { decision: 'a_produccion', decision_nota: ' Publicado: ya está en la plataforma. ' })),
  { clave: 'publicado', teToca: false, termino: true, nota: 'Publicado: ya está en la plataforma.', soloLaNota: true })
igual('descartado por «No»: también sola', queSigue(pedido('descartado', { decision: 'no', decision_nota: 'Descartado: no se publica.' }))?.soloLaNota, true)
igual('publicado, pero la nota es de antes («A pruebas»): la frase y abajo la nota',
  queSigue(pedido('hecho', { decision: 'a_pruebas', decision_nota: 'Está en el entorno de pruebas.' })),
  { clave: 'publicado', teToca: false, termino: true, nota: 'Está en el entorno de pruebas.', soloLaNota: false })
igual('en pruebas y de vuelta en Ivan: le toca decidir, con la nota de lo que pasó',
  queSigue(pedido('para_ivan', { puede_decidir: true, decision: 'a_pruebas', decision_nota: 'Está en el entorno de pruebas.' })),
  { clave: 'decidiVos', teToca: true, termino: false, nota: 'Está en el entorno de pruebas.', soloLaNota: false })
igual('lo que no se pudo hacer también se cuenta (los botones vuelven)',
  queSigue(pedido('para_ivan', { puede_decidir: true, decision_nota: 'No se publicó: hay pruebas en rojo.' }))?.nota, 'No se publicó: hay pruebas en rojo.')
igual('mientras la decisión está pendiente, la nota vieja no va', queSigue(pedido('para_ivan', { decision: 'a_produccion', decision_pendiente: true, decision_nota: 'vieja' }))?.nota,
  undefined)
igual('sin nota (o en blanco), nada', [queSigue(pedido('hecho'))?.nota, queSigue(pedido('hecho', { decision_nota: '  ' }))?.nota], [undefined, undefined])

// ---------------------------------------------------------------------------
console.log('La vista corta de un texto largo')
igual('sin renglones en blanco, con los saltos de línea', sinRenglonesEnBlanco('Qué se va a hacer:\n- Uno\n\n\nDónde:\n  \nEn la lista'),
  'Qué se va a hacer:\n- Uno\nDónde:\nEn la lista')
igual('con \\r\\n también, y sin blancos al principio ni al final', sinRenglonesEnBlanco('\r\nUno\r\n\r\nDos\r\n'), 'Uno\nDos')
igual('lo que no tiene renglones en blanco queda igual', sinRenglonesEnBlanco('Uno\nDos'), 'Uno\nDos')

// ---------------------------------------------------------------------------
console.log('La caja «Tu decisión» (21/12/2026: «apreté a producción y no pasa nada»)')
igual('sin decidir: los tres botones', cajaDeDecision({ decision: null, decision_pendiente: false }, false, false), 'botones')
igual('ya decidió y el Escuadrón lo está haciendo: lo que decidió, en palabras (no los botones)',
  cajaDeDecision({ decision: 'a_produccion', decision_pendiente: true }, false, false), 'decidida')
igual('con «Cambiar mi decisión»: los botones otra vez', cajaDeDecision({ decision: 'a_produccion', decision_pendiente: true }, false, true), 'botones')
igual('eligiendo: la confirmación, decidida o no',
  [cajaDeDecision({ decision: null, decision_pendiente: false }, true, false), cajaDeDecision({ decision: 'no', decision_pendiente: true }, true, true)],
  ['confirmar', 'confirmar'])
igual('una decisión que ya se hizo no está pendiente: los botones (para decidir otra cosa)',
  cajaDeDecision({ decision: 'a_pruebas', decision_pendiente: false }, false, false), 'botones')

if (fallos) {
  console.log(`\n${fallos} prueba(s) de la pizarra fallaron`)
  process.exit(1)
}
console.log('\npizarra: todo bien')
