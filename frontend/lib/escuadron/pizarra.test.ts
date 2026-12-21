/**
 * Las pruebas de la pizarra en palabras (20/12/2026): qué sigue con cada cosa según cómo va y a quién le toca, la
 * nota de lo que pasó con la decisión de Ivan, el renglón `lo_construye:` del plan, que va como etiqueta, y la vista
 * corta de los textos largos. Y sin lo terminado (21/12/2026): las tres partes de cada columna, lo que pasa a la
 * biblioteca y el aviso de un pedido que ya terminó. Sin navegador: `npm run test:escuadron`.
 */
import {
  aQuienSeLoPidieron, avisoEnLaLectura, cajaDeDecision, comoTermino, conElResaltado, decisionDemorada, enPartes, estaTerminada,
  hayDecisionPendiente, leTocaAQuienMira, parteDe, pedidoEnLaBiblioteca, pedidoParaMostrar, queSigue, seFueronALaBiblioteca,
  separarLoConstruye,
  separarLoPensaron,
  sinNovedadesDesde, sinRenglonesEnBlanco, type ParaQueSigue,
} from './pizarra'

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
  { clave: 'decisionPendiente', teToca: false, termino: false, decision: 'a_produccion', demorada: false })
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
console.log('«En curso» honesto (21/12/2026: «¿lo estás haciendo de verdad?»)')
// El lunes 21/12/2026 a las 13:00 de Montevideo (16:00 en UTC).
const LUNES = new Date('2026-12-21T16:00:00Z')
const HACE = (horas: number) => new Date(LUNES.getTime() - horas * 3600_000).toISOString()
igual('una tarjeta en curso cargada el 15/12 que nadie tocó: sin novedades desde esa fecha',
  queSigue({ estado: 'en_curso', actualizado: '2026-12-15T14:00:00+00:00' }, LUNES),
  { clave: 'sinNovedades', teToca: false, termino: false, desde: '15/12/2026' })
igual('…la fecha es la de Montevideo (las 1:00 del 16 en UTC son el 15 acá)',
  queSigue({ estado: 'en_curso', actualizado: '2026-12-16T01:00:00Z' }, LUNES)?.desde, '15/12/2026')
igual('un pedido de cambio en curso o aprobado, también (aunque lo construya Claude con Ivan)',
  [queSigue(pedido('en_curso', { actualizado: HACE(72) }), LUNES)?.clave, queSigue(pedido('aprobado', { actualizado: HACE(72) }), LUNES)?.clave,
    queSigue(pedido('en_curso', { actualizado: HACE(72), plan: PLAN_DE_CLAUDE }), LUNES)?.clave],
  ['sinNovedades', 'sinNovedades', 'sinNovedades'])
igual('con un cambio en los últimos 2 días, sigue diciendo que se está haciendo',
  [queSigue({ estado: 'en_curso', actualizado: HACE(47) }, LUNES)?.clave, queSigue(pedido('en_curso', { actualizado: HACE(1) }), LUNES)?.clave],
  ['simpleEnCurso', 'loEstaConstruyendo'])
igual('lo anotado, para Ivan, hecho o descartado no cambia aunque sea viejo',
  ['anotado', 'para_ivan', 'hecho', 'descartado'].map(estado => queSigue(pedido(estado, { actualizado: HACE(500) }), LUNES)?.clave),
  ['armaElPlan', 'decideIvan', 'publicado', 'descartado'])
igual('sin fecha (o una que no se entiende), como antes',
  [queSigue({ estado: 'en_curso' }, LUNES)?.clave, queSigue({ estado: 'en_curso', actualizado: 'ayer' }, LUNES)?.clave],
  ['simpleEnCurso', 'simpleEnCurso'])
igual('sinNovedadesDesde: más de 2 días, la fecha; si no, nada',
  [sinNovedadesDesde(HACE(49), LUNES), sinNovedadesDesde(HACE(48), LUNES), sinNovedadesDesde(null, LUNES), sinNovedadesDesde('', LUNES)],
  ['19/12/2026', null, null, null])

// ---------------------------------------------------------------------------
console.log('La decisión de Ivan, mientras el publicador la hace (cada 5 minutos)')
const decidida = (minutos: number, extra: Partial<ParaQueSigue> = {}) =>
  pedido('para_ivan', { puede_decidir: true, decision: 'a_produccion', decision_pendiente: true,
    decision_at: new Date(LUNES.getTime() - minutos * 60_000).toISOString(), ...extra })
igual('recién decidida: no está demorada', [queSigue(decidida(1), LUNES)?.demorada, decisionDemorada(decidida(14), LUNES)], [false, false])
igual('más de 15 minutos sin hacerse: demorada (la tarjeta no promete «en unos minutos»)',
  [queSigue(decidida(16), LUNES)?.demorada, decisionDemorada(decidida(90), LUNES)], [true, true])
igual('una decisión ya hecha, o sin fecha, nunca está demorada',
  [decisionDemorada(decidida(90, { decision_pendiente: false }), LUNES), decisionDemorada(decidida(90, { decision_at: null }), LUNES)],
  [false, false])
igual('la pizarra se vuelve a leer sola mientras haya alguna decisión sin hacer',
  [hayDecisionPendiente([pedido('en_curso'), decidida(1)]), hayDecisionPendiente([decidida(1, { decision_pendiente: false })]),
    hayDecisionPendiente([pedido('para_ivan', { decision_pendiente: true })]), hayDecisionPendiente([]), hayDecisionPendiente(undefined)],
  [true, false, false, false, false])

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

// ---------------------------------------------------------------------------
console.log('El pedido del aviso, a la vista una sola vez (21/12/2026: cada 30 s la pantalla volvía a esa tarjeta)')
{
  // Como la pantalla: carga, después cada recarga de 30 s, con el mismo pedido del aviso.
  let mostrado: number | null = null
  const movidas: Array<number | null> = []
  for (const cargada of [false, true, true, true]) {
    const mostrar = pedidoParaMostrar(12, cargada, mostrado)
    movidas.push(mostrar)
    if (mostrar !== null) mostrado = mostrar
  }
  igual('se lleva la pantalla al cargar y nunca más en las recargas', movidas, [null, 12, null, null])
  igual('otro aviso (otro pedido) sí se muestra', pedidoParaMostrar(15, true, 12), 15)
  igual('sin pedido del aviso, nada', [pedidoParaMostrar(null, true, null), pedidoParaMostrar(undefined, true, null), pedidoParaMostrar(0, true, null)],
    [null, null, null])
}

// ---------------------------------------------------------------------------
console.log('Las tres partes de cada columna (21/12/2026: «deberían de estar como a futuro o a desarrollar»)')
{
  const n = (id: number, estado: string, extra: Partial<ParaQueSigue> = {}) => ({ id, titulo: `#${id}`, ...pedido(estado, extra) })
  igual('cada estado abierto en su parte',
    ['para_ivan', 'aprobado', 'en_curso', 'anotado', 'plan_listo'].map(e => parteDe(pedido(e))),
    ['teToca', 'enCurso', 'enCurso', 'aDesarrollar', 'aDesarrollar'])
  igual('lo terminado no va en ninguna (pasa a la biblioteca)', [parteDe(pedido('hecho')), parteDe(pedido('descartado'))], [null, null])
  igual('«Publicando…»: Ivan ya decidió, así que no le toca; está en curso hasta que el publicador lo marca',
    [parteDe(pedido('para_ivan', { decision: 'a_produccion', decision_pendiente: true })),
      parteDe(pedido('hecho', { decision: 'no', decision_pendiente: true }))],
    ['enCurso', 'enCurso'])
  igual('ya en pruebas (la decisión se hizo): le toca de nuevo decidir',
    parteDe(pedido('para_ivan', { decision: 'a_pruebas', decision_pendiente: false })), 'teToca')
  igual('un estado nuevo no se pierde: va a «A desarrollar»', parteDe(pedido('en_revision')), 'aDesarrollar')
  igual('lo del plan grande también', [parteDe({ estado: 'anotado' }), parteDe({ estado: 'en_curso' }), parteDe({ estado: 'hecho' })],
    ['aDesarrollar', 'enCurso', null])
  const columna = [n(1, 'anotado'), n(2, 'hecho'), n(3, 'en_curso'), n(4, 'para_ivan'), n(5, 'plan_listo'), n(6, 'descartado'),
    n(7, 'para_ivan', { decision: 'a_produccion', decision_pendiente: true })]
  igual('en orden: te toca, en curso, a desarrollar; adentro, como vino; sin lo terminado',
    enPartes(columna).map(g => [g.parte, g.cosas.map(c => c.id)]),
    [['teToca', [4]], ['enCurso', [3, 7]], ['aDesarrollar', [1, 5]]])
  igual('la parte que no tiene nada no se muestra', enPartes([n(1, 'anotado'), n(2, 'hecho')]).map(g => g.parte), ['aDesarrollar'])
  igual('sin nada abierto (o sin leer), ninguna', [enPartes([n(2, 'hecho')]).length, enPartes(undefined).length, enPartes(null).length], [0, 0, 0])
  igual('terminada: hecho o descartado, sin una decisión por hacer',
    [estaTerminada(pedido('hecho')), estaTerminada(pedido('descartado')), estaTerminada(pedido('para_ivan')),
      estaTerminada(pedido('hecho', { decision: 'a_produccion', decision_pendiente: true }))],
    [true, true, false, false])
}

// ---------------------------------------------------------------------------
console.log('«Te toca a vos»: lo que tiene que hacer quien mira va arriba (la revisión del 21/12/2026)')
{
  const n = (id: number, estado: string, extra: Partial<ParaQueSigue> = {}) => ({ id, titulo: `#${id}`, ...pedido(estado, extra) })
  igual('el plan listo que te toca aprobar va en «Te toca a vos», no en «A desarrollar»',
    [parteDe(pedido('plan_listo', { puede_responder: true })), parteDe(pedido('plan_listo', { puede_responder: false }))],
    ['teToca', 'aDesarrollar'])
  igual('la tarjeta y la parte dicen lo mismo: «Te toca a vos» adentro y afuera',
    [pedido('plan_listo', { puede_responder: true }), pedido('para_ivan', { puede_decidir: true })]
      .map(c => [parteDe(c), queSigue(c)?.teToca]),
    [['teToca', true], ['teToca', true]])
  igual('le toca a quien mira: decidir (Ivan) o aprobar su plan; lo demás, no',
    [leTocaAQuienMira(pedido('para_ivan', { puede_decidir: true })), leTocaAQuienMira(pedido('plan_listo', { puede_responder: true })),
      leTocaAQuienMira(pedido('para_ivan', { puede_decidir: false })), leTocaAQuienMira(pedido('plan_listo')),
      leTocaAQuienMira(pedido('anotado')), leTocaAQuienMira(pedido('en_curso'))],
    [true, true, false, false, false, false])
  igual('ya decidió («Publicando…»): no le toca de nuevo',
    leTocaAQuienMira(pedido('para_ivan', { puede_decidir: true, decision: 'a_produccion', decision_pendiente: true })), false)
  // Lo que ve Ivan (superadmin: aprueba cualquier plan y decide): arriba, todo lo que espera de él.
  const deIvan = [n(1, 'anotado'), n(2, 'plan_listo', { puede_responder: true }), n(3, 'para_ivan', { puede_decidir: true }),
    n(4, 'en_curso')]
  igual('Ivan: arriba lo que decide y lo que aprueba; abajo, lo anotado',
    enPartes(deIvan).map(g => [g.parte, g.cosas.map(c => c.id)]),
    [['teToca', [2, 3]], ['enCurso', [4]], ['aDesarrollar', [1]]])
}

// ---------------------------------------------------------------------------
console.log('Lo que pasa a la biblioteca (21/12/2026: «deberían desaparecer de la pizarra»)')
{
  const n = (id: number, estado: string, extra: Partial<ParaQueSigue> = {}) => ({ id, titulo: `Pedido ${id}`, ...pedido(estado, extra) })
  const publicando = n(7, 'para_ivan', { decision: 'a_produccion', decision_pendiente: true })
  const descartando = n(8, 'para_ivan', { decision: 'no', decision_pendiente: true })
  const enCurso = n(9, 'en_curso')
  igual('el publicador la marcó: se fue de la pizarra y dice cómo terminó (lo dice el servidor)',
    seFueronALaBiblioteca([publicando, enCurso], [enCurso], [{ id: 7, estado: 'hecho' }]),
    [{ id: 7, titulo: 'Pedido 7', como: 'publicado' }])
  igual('descartada', seFueronALaBiblioteca([descartando], [], [{ id: 8, estado: 'descartado' }]),
    [{ id: 8, titulo: 'Pedido 8', como: 'descartado' }])
  igual('si el servidor no la nombra, por lo que decidió Ivan',
    seFueronALaBiblioteca([publicando, descartando], [], []).map(s => s.como), ['publicado', 'descartado'])
  igual('mientras sigue «Publicando…», nada', seFueronALaBiblioteca([publicando], [publicando], []), [])
  igual('si no se pudo (vuelven los botones), sigue en la pizarra: nada',
    seFueronALaBiblioteca([publicando], [n(7, 'para_ivan', { decision: null, decision_pendiente: false })], []), [])
  igual('una que no esperaba al publicador no cuenta (no se fue por una decisión de Ivan)',
    seFueronALaBiblioteca([enCurso], [], [{ id: 9, estado: 'hecho' }]), [])
  igual('la primera lectura no compara con nada', seFueronALaBiblioteca(null, [], []), [])
  igual('un servidor que todavía trae todo: la tarjeta viene terminada, y se fue igual',
    seFueronALaBiblioteca([publicando, descartando], [n(7, 'hecho', { decision: 'a_produccion', decision_pendiente: false }),
      n(8, 'descartado', { decision: 'no', decision_pendiente: false })], undefined).map(s => [s.id, s.como]),
    [[7, 'publicado'], [8, 'descartado']])
  igual('cómo terminó, para la biblioteca',
    [comoTermino({ estado: 'hecho', es_pedido_de_cambio: true }), comoTermino({ estado: 'hecho', es_pedido_de_cambio: false }),
      comoTermino({ estado: 'descartado', es_pedido_de_cambio: true }), comoTermino({ estado: 'descartado' })],
    ['publicado', 'hecho', 'descartado', 'descartado'])
}

// ---------------------------------------------------------------------------
console.log('El aviso de un pedido terminado (/escuadron?pedido=N) abre la biblioteca')
{
  const abierta = [{ id: 12, ...pedido('en_curso') }, { id: 13, ...pedido('para_ivan', { decision: 'a_produccion', decision_pendiente: true }) }]
  igual('si está en la pizarra, se queda ahí', [pedidoEnLaBiblioteca(12, true, abierta), pedidoEnLaBiblioteca(13, true, abierta)], [false, false])
  igual('si no está (terminó), a la biblioteca', pedidoEnLaBiblioteca(20, true, abierta), true)
  igual('si llegó todo (el servidor de antes) y está terminado, también a la biblioteca',
    pedidoEnLaBiblioteca(20, true, [...abierta, { id: 20, ...pedido('hecho') }]), true)
  igual('sin cargar o sin aviso, nada',
    [pedidoEnLaBiblioteca(20, false, abierta), pedidoEnLaBiblioteca(null, true, abierta), pedidoEnLaBiblioteca(0, true, [])],
    [false, false, false])
  // Con cada lectura de la pizarra (la primera y las de cada 30 segundos), qué hace el aviso: se mira una sola vez.
  const lecturas = (pedidoDelAviso: number | null, cuales: ({ id: number } & ParaQueSigue)[][]) => {
    let atendido = false
    return cuales.map(l => {
      const r = avisoEnLaLectura(pedidoDelAviso, atendido, l)
      atendido = r.atendido
      return r.aLaBiblioteca
    })
  }
  const para42 = { id: 42, titulo: 'Pedido 42', ...pedido('para_ivan', { puede_decidir: true }) }
  const publicando42 = { id: 42, titulo: 'Pedido 42', ...pedido('para_ivan', { puede_decidir: true, decision: 'a_produccion', decision_pendiente: true }) }
  igual('el aviso del 42, que estaba: Ivan decide, el publicador lo marca y la pizarra no se cierra sola',
    lecturas(42, [[para42, ...abierta], [publicando42, ...abierta], abierta, abierta]), [false, false, false, false])
  igual('y la línea «Publicado: pasó a la biblioteca» sale en esa misma lectura',
    seFueronALaBiblioteca([publicando42], abierta, [{ id: 42, estado: 'hecho' }]).map(s => [s.id, s.como]), [[42, 'publicado']])
  igual('el aviso de uno que ya había terminado: a la biblioteca con la primera lectura, y una sola vez',
    lecturas(20, [abierta, abierta, abierta]), [true, false, false])
  igual('mientras la pizarra no cargó, el aviso espera (no cuenta como atendido)',
    [avisoEnLaLectura(20, false, null), avisoEnLaLectura(20, false, undefined)],
    [{ atendido: false, aLaBiblioteca: false }, { atendido: false, aLaBiblioteca: false }])
  igual('cerrada y vuelta a abrir con «La pizarra» (la página borra el aviso al cerrarla): no salta',
    lecturas(null, [abierta, abierta]), [false, false])
  igual('un número que la base no puede tener: a la biblioteca, que dice que no lo encontró',
    lecturas(3_000_000_000, [abierta]), [true])
  const items = [{ id: 3 }, { id: 5 }, { id: 8 }]
  igual('en la biblioteca, el del aviso primero', conElResaltado(items, { id: 9 }).map(i => i.id), [9, 3, 5, 8])
  igual('una sola vez, aunque también esté en la página', conElResaltado(items, { id: 5 }).map(i => i.id), [5, 3, 8])
  igual('sin aviso, la lista tal cual', conElResaltado(items, null).map(i => i.id), [3, 5, 8])
}

// ---------------------------------------------------------------------------
console.log('Quiénes lo pensaron (21/12/2026: el equipo que se ve discutiendo)')
{
  const PLAN = 'Lo que entendimos: un filtro por marca.\n\nQué se va a hacer:\n- Un filtro\n\nLo pensaron: Sofía (producto), Tomás (técnico), Lucía (diseño)'
  igual('el último renglón se saca del plan y queda quiénes', separarLoPensaron(PLAN), {
    plan: 'Lo que entendimos: un filtro por marca.\n\nQué se va a hacer:\n- Un filtro',
    loPensaron: 'Sofía (producto), Tomás (técnico), Lucía (diseño)',
  })
  igual('un plan sin el renglón vuelve tal cual', separarLoPensaron('1. Un filtro\n\n2. Un botón\n'),
    { plan: '1. Un filtro\n\n2. Un botón\n', loPensaron: null })
  igual('sin plan, nada', [separarLoPensaron(''), separarLoPensaron(undefined), separarLoPensaron(null)],
    [{ plan: '', loPensaron: null }, { plan: '', loPensaron: null }, { plan: '', loPensaron: null }])
  igual('en negrita, con viñeta, con punto final, con \\r\\n o en mayúsculas, también',
    [separarLoPensaron('Paso 1\n**Lo pensaron:** Sofía, Tomás.').loPensaron,
      separarLoPensaron('Paso 1\r\n- Lo pensaron: Sofía, Tomás\r\n').loPensaron,
      separarLoPensaron('Paso 1\nLO PENSARON : Sofía, Tomás').loPensaron],
    ['Sofía, Tomás', 'Sofía, Tomás', 'Sofía, Tomás'])
  // La revisión del 21/12/2026: el skill lo mostraba entre « » y en negrita, y la rutina lo copiaba así.
  igual('entre comillas « », " " o “ ”, con negrita, subrayado o comillas de código alrededor, también',
    [separarLoPensaron('Paso 1\n**«Lo pensaron: Sofía (qué necesita), Tomás (técnico y riesgos)»**').loPensaron,
      separarLoPensaron('Paso 1\n«Lo pensaron: Sofía, Tomás».').loPensaron,
      separarLoPensaron('Paso 1\n"Lo pensaron: Sofía, Tomás"').loPensaron,
      separarLoPensaron('Paso 1\n“Lo pensaron: Sofía, Tomás”').loPensaron,
      separarLoPensaron('Paso 1\n_Lo pensaron: Sofía, Tomás_').loPensaron,
      separarLoPensaron('Paso 1\n*«Lo pensaron»: «Sofía, Tomás»*').loPensaron,
      separarLoPensaron('Paso 1\n- **"Lo pensaron:"** Sofía, Tomás').loPensaron,
      separarLoPensaron('Paso 1\n`Lo pensaron: Sofía, Tomás`').loPensaron],
    ['Sofía (qué necesita), Tomás (técnico y riesgos)', 'Sofía, Tomás', 'Sofía, Tomás', 'Sofía, Tomás', 'Sofía, Tomás',
      'Sofía, Tomás', 'Sofía, Tomás', 'Sofía, Tomás'])
  igual('entre comillas y en negrita, el renglón también se saca del plan',
    separarLoPensaron('Qué se va a hacer:\n- Un filtro\n\n**«Lo pensaron: Sofía (producto), Lucía (diseño)»**'),
    { plan: 'Qué se va a hacer:\n- Un filtro', loPensaron: 'Sofía (producto), Lucía (diseño)' })
  igual('entre comillas y vacío, tampoco cuenta', separarLoPensaron('Paso 1\n**«Lo pensaron: »**').loPensaron, null)
  igual('entre comillas, pero en el medio de una frase, no es el renglón',
    separarLoPensaron('Paso 1: «lo pensaron: Sofía y Tomás»').loPensaron, null)
  igual('con renglones en blanco al final, sigue siendo el último', separarLoPensaron('Paso 1\nLo pensaron: Sofía\n\n'),
    { plan: 'Paso 1', loPensaron: 'Sofía' })
  igual('si hay dos, vale el último y el otro queda en el plan',
    separarLoPensaron('Lo pensaron: antes\nPaso 1\nLo pensaron: Sofía, Tomás'),
    { plan: 'Lo pensaron: antes\nPaso 1', loPensaron: 'Sofía, Tomás' })
  igual('vacío no cuenta: el plan queda tal cual', separarLoPensaron('Paso 1\nLo pensaron:'),
    { plan: 'Paso 1\nLo pensaron:', loPensaron: null })
  igual('una frase que lo menciona en el medio no es el renglón',
    separarLoPensaron('Paso 1: lo pensaron: Sofía y Tomás').loPensaron, null)
  // Con el renglón lo_construye arriba: primero se saca ese, después este (como la tarjeta).
  const conLosDos = separarLoPensaron(separarLoConstruye(`lo_construye: Claude con Ivan\n${PLAN}`).plan)
  igual('con lo_construye arriba, también', conLosDos.loPensaron, 'Sofía (producto), Tomás (técnico), Lucía (diseño)')
}

// ---------------------------------------------------------------------------
console.log('A quién se lo pidieron, con su nombre de verdad (la revisión del 21/12/2026: «Tomas», sin tilde)')
igual('el nombre que manda el servidor, con tilde',
  [aQuienSeLoPidieron({ agente: 'tomas', agente_nombre: 'Tomás' }), aQuienSeLoPidieron({ agente: 'lucia', agente_nombre: 'Lucía' }),
    aQuienSeLoPidieron({ agente: 'sofia', agente_nombre: 'Sofía' })],
  ['Tomás', 'Lucía', 'Sofía'])
igual('sin el nombre (un servidor de antes), la clave con mayúscula',
  [aQuienSeLoPidieron({ agente: 'bruno' }), aQuienSeLoPidieron({ agente: 'clara', agente_nombre: null }),
    aQuienSeLoPidieron({ agente: 'ramiro', agente_nombre: '  ' })],
  ['Bruno', 'Clara', 'Ramiro'])
igual('sin agente, nadie', [aQuienSeLoPidieron({}), aQuienSeLoPidieron({ agente: null }), aQuienSeLoPidieron({ agente: '' })],
  [null, null, null])

if (fallos) {
  console.log(`\n${fallos} prueba(s) de la pizarra fallaron`)
  process.exit(1)
}
console.log('\npizarra: todo bien')
