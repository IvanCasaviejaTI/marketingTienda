/**
 * Las pruebas de la pizarra en palabras (20/12/2026): el renglón `lo_construye:` del plan, la decisión de Ivan
 * mientras el publicador la hace y la vista corta de los textos largos. Sin lo terminado (21/12/2026): lo que pasa a la
 * biblioteca y el aviso de un pedido que ya terminó. Y las columnas por estado y las tarjetas que dicen cada cosa una
 * vez (22/12/2026): en qué columna va cada cosa y en qué orden, el estado, la línea de quién y dónde, el plan en sus
 * partes y qué sigue, solo cuando es algo concreto; al final, las tarjetas abiertas de producción del 22/12/2026. Sin
 * navegador: `npm run test:escuadron`.
 */
import {
  avisoDeLaRespuesta, avisoEnLaLectura, cajaDeDecision, conLaTarjeta, columnaInicial, comoTermino, conElResaltado, contenidoDeLaTarjeta, decisionDemorada, diaCorto,
  dondeSeVe, enColumnas, enPartes, estaEnPausa, estaTerminada, estadoDeLaTarjeta, hayDecisionPendiente, leTocaAQuienMira, loQueSuma,
  normalizar, notaDeLoTerminado, notaDelMail, parteDe, partesDelPlan, pedidoEnLaBiblioteca, pedidoParaMostrar, queSigueEnLaTarjeta, quienYDonde,
  seFueronALaBiblioteca, separarLoConstruye, separarLoPensaron, sinArticulo, sinLaPausaDelPlan, sinNegritas, sinNovedadesDesde,
  sinPrefijoDeEstado, sinRenglonesEnBlanco, soloLosNombres, sumaAlTexto, tituloSinPausa, yaEstaDicho, type ParaQueSigue,
} from './pizarra'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const pedido = (estado: string, extra: Partial<ParaQueSigue> = {}): ParaQueSigue => ({ estado, es_pedido_de_cambio: true, ...extra })
const PLAN_DE_CLAUDE = 'lo_construye: Claude con Ivan\n\nQué se va a hacer:\n- Tres preguntas arriba\n- El detalle, plegado'
// El lunes 21/12/2026 a las 13:00 de Montevideo (16:00 en UTC).
const LUNES = new Date('2026-12-21T16:00:00Z')
const HACE = (horas: number) => new Date(LUNES.getTime() - horas * 3600_000).toISOString()
const sigue = (c: ParaQueSigue, soloTuyos = false) => queSigueEnLaTarjeta(c, { ahora: LUNES, soloTuyos })
const tipo = (c: ParaQueSigue, soloTuyos = false) => sigue(c, soloTuyos)?.tipo ?? null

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
console.log('Qué sigue: solo cuando hay algo concreto (22/12/2026: «repetís dos veces qué se va a hacer en cada tarjeta»)')
igual('para Ivan, visto por Ivan: los botones, sin frase de relleno', sigue(pedido('para_ivan', { puede_decidir: true })),
  { tipo: 'decidir', notas: [] })
igual('…con lo que contó el Escuadrón arriba de los botones',
  sigue(pedido('para_ivan', { puede_decidir: true, respuesta: 'Listo y probado (más de 8.000 pruebas en verde). Con «A producción» se publica.' })),
  { tipo: 'decidir', notas: ['Listo y probado (más de 8.000 pruebas en verde). Con «A producción» se publica.'] })
igual('…y lo que no se pudo hacer con la decisión anterior (los botones vuelven)',
  sigue(pedido('para_ivan', { puede_decidir: true, respuesta: 'Listo y probado.', decision_nota: 'No se publicó: hay pruebas en rojo.' })),
  { tipo: 'decidir', notas: ['Listo y probado.', 'No se publicó: hay pruebas en rojo.'] })
igual('…ya en pruebas, con la nota de lo que pasó',
  sigue(pedido('para_ivan', { puede_decidir: true, decision: 'a_pruebas', decision_pendiente: false, decision_nota: 'Está en el entorno de pruebas.' })),
  { tipo: 'decidir', notas: ['Está en el entorno de pruebas.'] })
igual('…la misma nota dos veces va una sola',
  sigue(pedido('para_ivan', { puede_decidir: true, respuesta: 'Listo y probado.', decision_nota: 'Listo y probado.' })),
  { tipo: 'decidir', notas: ['Listo y probado.'] })
igual('para Ivan, visto por otro: nada (lo que contó el Escuadrón es para quien decide; el estado dice «Para Ivan»)',
  [sigue(pedido('para_ivan', { respuesta: 'Listo y probado. Con «A producción» se publica.' })), sigue(pedido('para_ivan'))],
  [null, null])
igual('plan listo y quien mira lo aprueba: los dos botones', sigue(pedido('plan_listo', { puede_responder: true })),
  { tipo: 'aprobar', porMail: false })
igual('…si llegó por mail, también se aprueba respondiendo el mail', sigue(pedido('plan_listo', { puede_responder: true, llego_por_correo: true })),
  { tipo: 'aprobar', porMail: true })
igual('plan listo de otra persona: espera que lo apruebe ella, con su nombre de pila',
  [sigue(pedido('plan_listo', { quien: 'Emilia Perdomo' })), sigue(pedido('plan_listo', { quien: null })),
    sigue(pedido('plan_listo', { quien: 'Emilia Perdomo' }), true)],
  [{ tipo: 'esperaAprobacion', quien: 'Emilia', podesResponder: false }, { tipo: 'esperaAprobacion', quien: null, podesResponder: false },
    { tipo: 'esperaAprobacion', quien: null, podesResponder: false }])
igual('el plan de otra persona, visto por un admin: espera que lo apruebe ella, y él puede responder en su lugar (no le toca)',
  [sigue(pedido('plan_listo', { quien: 'Ana Gómez', puede_responder: true, es_tuyo: false })),
    leTocaAQuienMira(pedido('plan_listo', { puede_responder: true, es_tuyo: false })),
    parteDe(pedido('plan_listo', { puede_responder: true, es_tuyo: false }))],
  [{ tipo: 'esperaAprobacion', quien: 'Ana', podesResponder: true }, false, 'aDesarrollar'])
igual('su propio plan (o un servidor que no dice es_tuyo): los dos botones, en «Te toca a vos»',
  [tipo(pedido('plan_listo', { puede_responder: true, es_tuyo: true })), parteDe(pedido('plan_listo', { puede_responder: true, es_tuyo: true })),
    parteDe(pedido('plan_listo', { puede_responder: true }))],
  ['aprobar', 'teToca', 'teToca'])
igual('una propuesta del Escuadrón que espera a Ivan: él la decide en «Te toca a vos»; los demás ven que la espera él',
  [tipo({ estado: 'plan_listo', lado: 'plan', quien: 'Lucía, del Escuadrón', puede_responder: true, es_tuyo: true }),
    parteDe({ estado: 'plan_listo', puede_responder: true, es_tuyo: true }),
    sigue({ estado: 'plan_listo', lado: 'plan', quien: 'Lucía, del Escuadrón' }),
    parteDe({ estado: 'plan_listo' })],
  ['aprobar', 'teToca', { tipo: 'esperaAprobacion', quien: 'Ivan', podesResponder: false }, 'aDesarrollar'])
igual('aprobado o en curso sin nota: nada (antes, «El Escuadrón lo construye…» en todas las tarjetas)',
  [sigue(pedido('aprobado')), sigue(pedido('en_curso')), sigue(pedido('aprobado', { plan: PLAN_DE_CLAUDE })),
    sigue({ estado: 'en_curso' }), sigue({ estado: 'anotado' })],
  [null, null, null, null, null])
igual('aprobado con la nota del Escuadrón: la nota, sin etiqueta',
  sigue(pedido('aprobado', { plan: PLAN_DE_CLAUDE, respuesta: 'Paso 4 de la fila: arranca cuando la etapa 3 esté publicada y funcionando.' })),
  { tipo: 'nota', nota: 'Paso 4 de la fila: arranca cuando la etapa 3 esté publicada y funcionando.', desde: null })
igual('…si la nota ya está en el plan, no va de nuevo',
  sigue(pedido('aprobado', { plan: 'lo_construye: Claude con Ivan\n\nEspera el dato. Arranca después del registro de acciones.', respuesta: 'Arranca después del registro de acciones' })),
  null)
igual('anotado con lo que quien lo pidió quiere cambiar del plan: eso (la tarjeta dice que el plan se rehace)',
  [sigue(pedido('anotado', { plan: '1. Un filtro', respuesta: 'Que filtre por local' })),
    sigue(pedido('anotado', { plan: '1. Un filtro', respuesta: 'Que filtre por local' }), true)],
  [{ tipo: 'pidioCambiar', que: 'Que filtre por local', vos: false }, { tipo: 'pidioCambiar', que: 'Que filtre por local', vos: true }])
igual('…una respuesta en blanco no cuenta', sigue(pedido('anotado', { respuesta: '   ' })), null)
igual('anotado de Claude con Ivan (o del plan) con una nota: no es «Pidió cambiar», es la nota sin el estado del principio',
  [sigue(pedido('anotado', { plan: PLAN_DE_CLAUDE, respuesta: 'A desarrollar: quedó olvidado desde el 15/12.' })),
    sigue({ estado: 'anotado', lado: 'plan', respuesta: 'Paso 2 de la fila.' })],
  [{ tipo: 'nota', nota: 'Quedó olvidado desde el 15/12.', desde: null }, { tipo: 'nota', nota: 'Paso 2 de la fila.', desde: null }])
igual('anotado sin plan, en «Tus pedidos»: cuándo llega el plan; en la oficina, nada (se repetiría en cada tarjeta)',
  [tipo(pedido('anotado'), true), tipo(pedido('anotado')), tipo(pedido('anotado', { plan: PLAN_DE_CLAUDE }), true),
    tipo({ estado: 'anotado', lado: 'plan' }, true)],
  ['armaElPlan', null, null, null])
igual('un estado que no se conoce: nada', sigue(pedido('otro', { respuesta: 'algo' })), null)

// ---------------------------------------------------------------------------
console.log('La nota de la decisión, en lo terminado («Tus pedidos»)')
igual('la nota del publicador que solo repite cómo terminó, no (la revisión del 22/12/2026: «● Publicado» y «Ya está en la plataforma.»)',
  [sigue(pedido('hecho', { decision: 'a_produccion', decision_nota: ' Publicado: ya está en la plataforma (Render y Vercel tardan unos minutos). ' })),
    sigue(pedido('descartado', { decision: 'no', decision_nota: 'Descartado: no se publica.' })),
    sigue(pedido('hecho', { decision: 'a_produccion', decision_nota: 'Ya estaba publicado.' }))],
  [null, null, null])
igual('una nota que dice algo más, sí, sin el estado del principio ni la jerga del publicador',
  sigue(pedido('descartado', { decision: 'no', decision_nota: 'Descartado: lo reemplazó el pedido #40 (Render y Vercel tardan unos minutos).' })),
  { tipo: 'nota', nota: 'Lo reemplazó el pedido #40.', desde: null })
igual('notaDeLoTerminado: lo mismo, para la biblioteca',
  [notaDeLoTerminado('Publicado: ya está en la plataforma (Render y Vercel tardan unos minutos).'), notaDeLoTerminado('Descartado: no se publica.'),
    notaDeLoTerminado(''), notaDeLoTerminado(null), notaDeLoTerminado('Hecho: quedó en la ficha de cada cliente.')],
  [null, null, null, null, 'Quedó en la ficha de cada cliente.'])
igual('sin nota (o solo el estado), nada',
  [sigue(pedido('hecho')), sigue(pedido('hecho', { decision_nota: '  ' })), sigue(pedido('descartado', { decision_nota: 'Descartado.' }))],
  [null, null, null])

// ---------------------------------------------------------------------------
console.log('«En curso» honesto (21/12/2026: «¿lo estás haciendo de verdad?»)')
igual('una tarjeta en curso cargada el 15/12 que nadie tocó: sin novedades desde ese día',
  sigue({ estado: 'en_curso', actualizado: '2026-12-15T14:00:00+00:00' }), { tipo: 'sinNovedades', desde: '15/12' })
igual('…el día es el de Montevideo (las 1:00 del 16 en UTC son el 15 acá)',
  sigue({ estado: 'en_curso', actualizado: '2026-12-16T01:00:00Z' }), { tipo: 'sinNovedades', desde: '15/12' })
igual('un pedido en curso o aprobado, también (aunque lo construya Claude con Ivan)',
  [tipo(pedido('en_curso', { actualizado: HACE(72) })), tipo(pedido('aprobado', { actualizado: HACE(72) })),
    tipo(pedido('en_curso', { actualizado: HACE(72), plan: PLAN_DE_CLAUDE }))],
  ['sinNovedades', 'sinNovedades', 'sinNovedades'])
igual('con la nota del Escuadrón, la nota y desde cuándo',
  sigue(pedido('aprobado', { actualizado: HACE(72), respuesta: 'Paso 5 de la fila: después del registro de acciones (#13).' })),
  { tipo: 'nota', nota: 'Paso 5 de la fila: después del registro de acciones (#13).', desde: '18/12' })
igual('con un cambio en los últimos 2 días, nada', [sigue({ estado: 'en_curso', actualizado: HACE(47) }), sigue(pedido('en_curso', { actualizado: HACE(1) }))],
  [null, null])
igual('lo anotado, para Ivan, hecho o descartado no cambia aunque sea viejo',
  ['anotado', 'para_ivan', 'hecho', 'descartado'].map(estado => tipo(pedido(estado, { actualizado: HACE(500) }))),
  [null, null, null, null])
igual('sinNovedadesDesde: más de 2 días, el día; si no (o sin fecha), nada',
  [sinNovedadesDesde(HACE(49), LUNES), sinNovedadesDesde(HACE(48), LUNES), sinNovedadesDesde(null, LUNES), sinNovedadesDesde('', LUNES),
    sinNovedadesDesde('ayer', LUNES)],
  ['19/12', null, null, null, null])
igual('…de otro año, con el año', sinNovedadesDesde('2025-12-30T15:00:00Z', LUNES), '30/12/2025')

// ---------------------------------------------------------------------------
console.log('La decisión de Ivan, mientras el publicador la hace (cada 5 minutos)')
const decidida = (minutos: number, extra: Partial<ParaQueSigue> = {}) =>
  pedido('para_ivan', { puede_decidir: true, decision: 'a_produccion', decision_pendiente: true,
    decision_at: new Date(LUNES.getTime() - minutos * 60_000).toISOString(), ...extra })
igual('recién decidida: «Publicando», sin demora (lo decidió quien mira)', [sigue(decidida(1)), decisionDemorada(decidida(14), LUNES)],
  [{ tipo: 'publicando', decision: 'a_produccion', demorada: false, decidioVos: true, porMail: null }, false])
igual('…vista por otro: lo decidió Ivan', sigue(decidida(1, { puede_decidir: false })),
  { tipo: 'publicando', decision: 'a_produccion', demorada: false, decidioVos: false, porMail: null })
igual('más de 15 minutos sin hacerse: demorada (la tarjeta no promete «en unos minutos»)',
  [sigue(decidida(16)), decisionDemorada(decidida(90), LUNES)],
  [{ tipo: 'publicando', decision: 'a_produccion', demorada: true, decidioVos: true, porMail: null }, true])
igual('una decisión ya hecha, o sin fecha, nunca está demorada',
  [decisionDemorada(decidida(90, { decision_pendiente: false }), LUNES), decisionDemorada(decidida(90, { decision_at: null }), LUNES)],
  [false, false])
// Por mail (22/12/2026): `decision_at` es la hora del mail y la rutina del correo la pasa hasta una hora después. La
// demora se cuenta desde que llegó a la pizarra (la revisión del 22/12/2026: apenas llegaba, decía «está tardando»).
const porMail = 'Ivan, por mail (21/12 12:59)'
igual('una decisión por mail de hace una hora que recién llega a la pizarra no está demorada',
  [sigue(decidida(60, { decision_llego: HACE(0.01), decision_nota: porMail })),
    decisionDemorada(decidida(60, { decision_llego: HACE(0.01) }), LUNES)],
  [{ tipo: 'publicando', decision: 'a_produccion', demorada: false, decidioVos: true, porMail }, false])
igual('…y 16 minutos después de llegar, sí', decisionDemorada(decidida(76, { decision_llego: new Date(LUNES.getTime() - 16 * 60_000).toISOString() }), LUNES), true)
igual('la nota «Ivan, por mail» se ve mientras se hace, también para los demás (la vieja no)',
  [sigue(decidida(1, { puede_decidir: false, decision_nota: porMail })),
    notaDelMail(decidida(1, { decision_nota: porMail })), notaDelMail(decidida(1, { decision_nota: 'vieja' })),
    notaDelMail(decidida(1, { decision_nota: porMail, decision_pendiente: false })), sigue(decidida(1, { decision_nota: 'vieja' }))],
  [{ tipo: 'publicando', decision: 'a_produccion', demorada: false, decidioVos: false, porMail }, porMail, '', '',
    { tipo: 'publicando', decision: 'a_produccion', demorada: false, decidioVos: true, porMail: null }])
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
console.log('La decisión de Ivan en la tarjeta (21/12/2026: «apreté a producción y no pasa nada»)')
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
console.log('Las tres columnas (21/12/2026: «deberían de estar como a futuro o a desarrollar»)')
{
  const n = (id: number, estado: string, extra: Partial<ParaQueSigue> = {}) => ({ id, titulo: `#${id}`, ...pedido(estado, extra) })
  igual('cada estado abierto en su parte (visto por quien no decide ni aprueba)',
    ['para_ivan', 'aprobado', 'en_curso', 'anotado', 'plan_listo'].map(e => parteDe(pedido(e))),
    ['enCurso', 'aDesarrollar', 'enCurso', 'aDesarrollar', 'aDesarrollar'])
  igual('lo aprobado espera su turno: «A desarrollar», no «En curso» (la revisión del 22/12/2026: «Paso 4 de la fila» con el puntito verde)',
    [parteDe(pedido('aprobado', { respuesta: 'Paso 4 de la fila: arranca cuando la etapa 3 esté publicada.' })), parteDe(pedido('en_curso'))],
    ['aDesarrollar', 'enCurso'])
  igual('«Para Ivan», visto por otro (Emilia): «En curso», nunca en la columna de lo urgente; visto por Ivan, le toca',
    [parteDe(pedido('para_ivan', { puede_decidir: false })), parteDe(pedido('para_ivan', { puede_decidir: true }))],
    ['enCurso', 'teToca'])
  igual('lo terminado no va en ninguna (pasa a la biblioteca)', [parteDe(pedido('hecho')), parteDe(pedido('descartado'))], [null, null])
  igual('«Publicando…»: Ivan ya decidió, así que no le toca; está en curso hasta que el publicador lo marca',
    [parteDe(pedido('para_ivan', { decision: 'a_produccion', decision_pendiente: true })),
      parteDe(pedido('hecho', { decision: 'no', decision_pendiente: true }))],
    ['enCurso', 'enCurso'])
  igual('ya en pruebas (la decisión se hizo): a Ivan le toca de nuevo decidir',
    parteDe(pedido('para_ivan', { puede_decidir: true, decision: 'a_pruebas', decision_pendiente: false })), 'teToca')
  igual('un estado nuevo no se pierde: va a «A desarrollar»', parteDe(pedido('en_revision')), 'aDesarrollar')
  igual('lo del plan grande también', [parteDe({ estado: 'anotado' }), parteDe({ estado: 'en_curso' }), parteDe({ estado: 'hecho' })],
    ['aDesarrollar', 'enCurso', null])
  const columna = [n(1, 'anotado'), n(2, 'hecho'), n(3, 'en_curso'), n(4, 'para_ivan', { puede_decidir: true }), n(5, 'plan_listo'), n(6, 'descartado'),
    n(7, 'para_ivan', { decision: 'a_produccion', decision_pendiente: true })]
  igual('en orden: te toca, en curso (lo que se publica primero), a desarrollar (el plan listo antes); sin lo terminado',
    enPartes(columna).map(g => [g.parte, g.cosas.map(c => c.id)]),
    [['teToca', [4]], ['enCurso', [7, 3]], ['aDesarrollar', [5, 1]]])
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
  igual('lo que te toca según la columna es lo que la tarjeta te deja hacer: aprobar o decidir',
    [pedido('plan_listo', { puede_responder: true }), pedido('para_ivan', { puede_decidir: true })]
      .map(c => [parteDe(c), queSigueEnLaTarjeta(c)?.tipo]),
    [['teToca', 'aprobar'], ['teToca', 'decidir']])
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
console.log('Columnas por estado, no por lado (22/12/2026: «¿por qué está esta tarea en la columna izquierda si está pendiente?»)')
{
  const n = (id: number, estado: string, extra: Partial<ParaQueSigue> = {}) => ({ id, titulo: `#${id}`, lado: 'pedido', ...pedido(estado, extra) })
  const p = (id: number, estado: string, extra: Partial<ParaQueSigue> = {}) => ({ id, titulo: `#${id}`, lado: 'plan', estado, ...extra })
  const ids = (columnas: { parte: string; cosas: { id: number }[] }[]) => columnas.map(g => [g.parte, g.cosas.map(c => c.id)])
  igual('siempre las tres, aunque estén vacías (o sin leer)',
    [ids(enColumnas<ReturnType<typeof n>>([], [])), ids(enColumnas<ReturnType<typeof n>>(null, undefined))],
    [[['teToca', []], ['enCurso', []], ['aDesarrollar', []]], [['teToca', []], ['enCurso', []], ['aDesarrollar', []]]])
  igual('lo que nos pidieron y el plan, juntos y por cómo van (sin lo terminado)',
    ids(enColumnas([n(1, 'anotado'), n(2, 'en_curso'), n(3, 'hecho')], [p(4, 'en_curso'), p(5, 'anotado'), p(6, 'hecho')])),
    [['teToca', []], ['enCurso', [2, 4]], ['aDesarrollar', [1, 5]]])
  igual('«Te toca a vos»: solo lo que le toca a quien mira (lo que espera a Ivan, visto por otro, va a «En curso»)',
    ids(enColumnas([n(1, 'para_ivan', { puede_decidir: false }), n(2, 'plan_listo', { puede_responder: true }), n(3, 'para_ivan', { puede_decidir: true })], [])),
    [['teToca', [2, 3]], ['enCurso', [1]], ['aDesarrollar', []]])
  igual('«En curso»: lo que se publica, lo que espera a Ivan y lo que se construye; lo aprobado, arriba de «A desarrollar»',
    ids(enColumnas([n(1, 'aprobado'), n(2, 'en_curso'), n(3, 'para_ivan', { decision: 'a_produccion', decision_pendiente: true }), n(4, 'aprobado'),
      n(7, 'para_ivan'), n(8, 'anotado')], [p(5, 'en_curso'), p(6, 'aprobado')])),
    [['teToca', []], ['enCurso', [3, 7, 2, 5]], ['aDesarrollar', [1, 4, 6, 8]]])
  igual('«A desarrollar»: el plan listo de otra persona, lo anotado y, al final, lo que está en pausa',
    ids(enColumnas([n(1, 'anotado', { respuesta: 'En pausa: lo pidió Emilia.' }), n(2, 'anotado'), n(3, 'plan_listo')],
      [p(4, 'anotado'), p(5, 'anotado', { titulo: 'Algo (en pausa)' })])),
    [['teToca', []], ['enCurso', []], ['aDesarrollar', [3, 2, 4, 1, 5]]])
  igual('lo que está en pausa nunca va a la columna de lo urgente, aunque esté aprobado o en curso',
    [parteDe(pedido('aprobado', { respuesta: 'En pausa: lo pidió Emilia.' })), parteDe(pedido('en_curso', { titulo: 'X (en pausa)' })),
      parteDe(pedido('anotado', { titulo: 'Clientes VIP: promociones (en pausa)' }))],
    ['aDesarrollar', 'aDesarrollar', 'aDesarrollar'])
  igual('«Tus pedidos»: el mismo reparto y orden, sin las partes vacías',
    enPartes([n(1, 'anotado'), n(2, 'aprobado'), n(3, 'para_ivan', { decision: 'no', decision_pendiente: true }), n(4, 'hecho')])
      .map(g => [g.parte, g.cosas.map(c => c.id)]),
    [['enCurso', [3]], ['aDesarrollar', [2, 1]]])
  // En el celular se ve una columna por vez (la revisión del 22/12/2026).
  const tres = enColumnas([n(1, 'anotado'), n(2, 'en_curso'), n(3, 'plan_listo', { puede_responder: true })], [p(4, 'anotado')])
  igual('en el celular arranca en la columna del pedido del aviso; si no, en la primera con algo; si no hay nada, «Te toca a vos»',
    [columnaInicial(tres, 1), columnaInicial(tres, 2), columnaInicial(tres, null), columnaInicial(enColumnas([n(2, 'en_curso')], []), null),
      columnaInicial(enColumnas([], []), null), columnaInicial(tres, 4), columnaInicial(tres, 99)],
    ['aDesarrollar', 'enCurso', 'teToca', 'enCurso', 'teToca', 'teToca', 'teToca'])
}

// ---------------------------------------------------------------------------
console.log('El estado de la tarjeta: una palabra, la de verdad')
igual('cada estado abierto, el suyo',
  ['anotado', 'plan_listo', 'aprobado', 'en_curso', 'para_ivan'].map(e => estadoDeLaTarjeta(pedido(e))),
  ['anotado', 'plan_listo', 'aprobado', 'en_curso', 'para_ivan'])
igual('con la decisión de Ivan sin hacer, lo que se está haciendo (nunca «Para Ivan» algo que Ivan ya decidió)',
  (['a_produccion', 'a_pruebas', 'no'] as const).map(d => estadoDeLaTarjeta(pedido('para_ivan', { decision: d, decision_pendiente: true }))),
  ['publicando', 'subiendoAPruebas', 'descartando'])
igual('…una decisión ya hecha no cambia el estado', estadoDeLaTarjeta(pedido('para_ivan', { decision: 'a_pruebas', decision_pendiente: false })), 'para_ivan')
igual('terminado: publicado (un pedido de cambio), hecho (el plan) o descartado',
  [estadoDeLaTarjeta(pedido('hecho')), estadoDeLaTarjeta({ estado: 'hecho' }), estadoDeLaTarjeta(pedido('descartado'))],
  ['publicado', 'hecho', 'descartado'])
igual('un estado que no se conoce: «otro» (la pantalla pone el del servidor)', estadoDeLaTarjeta(pedido('en_revision')), 'otro')
igual('en pausa: por la respuesta del Escuadrón o por el título',
  [estadoDeLaTarjeta(pedido('anotado', { respuesta: 'En pausa: lo pidió Emilia.' })),
    estadoDeLaTarjeta(pedido('aprobado', { titulo: 'Clientes VIP: promociones (En Pausa) ' })),
    estadoDeLaTarjeta(pedido('en_curso', { respuesta: 'en pausa hasta enero' }))],
  ['enPausa', 'enPausa', 'enPausa'])
igual('…pero no lo que solo nombra una pausa, ni lo que espera a Ivan, ni lo que se está publicando',
  [estaEnPausa(pedido('anotado', { respuesta: 'Se retoma después de la pausa de enero.' })), estaEnPausa(pedido('anotado', { respuesta: 'Pausado' })),
    estaEnPausa(pedido('para_ivan', { respuesta: 'En pausa: x' })), estaEnPausa(pedido('plan_listo', { respuesta: 'En pausa: x' })),
    estaEnPausa(pedido('aprobado', { respuesta: 'En pausa: x', decision: 'no', decision_pendiente: true }))],
  [false, false, false, false, false])
igual('el título sin el «(en pausa)» del final (lo dice el estado)',
  [tituloSinPausa('Clientes VIP: promociones (en pausa)'), tituloSinPausa('Promos ( En Pausa )'), tituloSinPausa('Sin pausa'),
    tituloSinPausa('(en pausa)')],
  ['Clientes VIP: promociones', 'Promos', 'Sin pausa', '(en pausa)'])

// ---------------------------------------------------------------------------
console.log('La línea de quién y dónde: cada dato una vez («Emilia · Clientes VIP · 21/12 · lo construye Claude con Ivan»)')
{
  // Como requisitoDe de lib/acceso.ts: gana el primero que coincide.
  const PANTALLAS: [string, string][] = [['/precios/listas', 'Las listas de monitoreo'], ['/precios', 'Los precios'], ['/clientes-vip', 'Clientes VIP'],
    ['/escuadron', 'La oficina del Escuadrón']]
  const nombreDe = (ruta: string) => PANTALLAS.find(([p]) => ruta === p || ruta.startsWith(`${p}/`))?.[1] ?? null
  const HOY = new Date('2026-12-22T15:00:00Z')
  igual('un pedido, en la oficina',
    quienYDonde({ lado: 'pedido', quien: 'Emilia Perdomo', pantalla: '/clientes-vip', creado: '2026-12-21T20:27:33Z', plan: PLAN_DE_CLAUDE },
      { ahora: HOY, nombreDe }),
    { delPlan: false, quien: 'Emilia', donde: 'Clientes VIP', cuando: '21/12', loConstruye: 'Claude con Ivan', conQuienLoPidio: false })
  igual('en «Tus pedidos» no se dice quién (lo pidió quien mira)',
    quienYDonde({ lado: 'pedido', quien: 'Emilia Perdomo', pantalla: '/precios', creado: '2026-12-21T20:27:33Z' }, { ahora: HOY, nombreDe, soloTuyos: true }),
    { delPlan: false, quien: null, donde: 'Precios', cuando: '21/12', loConstruye: null, conQuienLoPidio: false })
  igual('lo del plan grande empieza con «Del plan», sin el día en que se anotó (chocaba con la nota); sin quién si el servidor no lo manda',
    quienYDonde({ lado: 'plan', quien: null, pantalla: null, creado: '2026-12-15T04:21:58Z', plan: '' }, { ahora: HOY, nombreDe }),
    { delPlan: true, quien: null, donde: null, cuando: '', loConstruye: null, conQuienLoPidio: false })
  igual('quien lo pidió va una vez: «Ivan · … · lo construye con Claude», no «Ivan · … · lo construye Claude con Ivan»',
    quienYDonde({ lado: 'pedido', estado: 'aprobado', quien: 'Ivan Casavieja', pantalla: '/precios', creado: '2026-12-21T20:27:33Z', plan: PLAN_DE_CLAUDE },
      { ahora: HOY, nombreDe }),
    { delPlan: false, quien: 'Ivan', donde: 'Precios', cuando: '21/12', loConstruye: 'Claude', conQuienLoPidio: true })
  igual('quién lo construye, solo mientras falta construirlo (no en pausa, ni esperando a Ivan, ni publicándose)',
    [{ estado: 'aprobado' }, { estado: 'en_curso' }, { estado: 'anotado', respuesta: 'En pausa: lo pidió Emilia.' }, { estado: 'para_ivan' },
      { estado: 'para_ivan', decision: 'a_produccion' as const, decision_pendiente: true }]
      .map(e => quienYDonde({ lado: 'pedido', quien: 'Emilia Perdomo', creado: null, plan: PLAN_DE_CLAUDE, ...e }, { ahora: HOY }).loConstruye),
    ['Claude con Ivan', 'Claude con Ivan', null, null, null])
  igual('quién lo construye, sin lo que va entre paréntesis',
    quienYDonde({ plan: 'lo_construye: Claude con Ivan (lo armó la noche del Escuadrón)\n\n1. Algo' }, { ahora: HOY }).loConstruye, 'Claude con Ivan')
  igual('la pantalla, por su nombre y sin el artículo; si la ruta no se conoce, dicha como nombre (nunca la ruta cruda)',
    [dondeSeVe('/precios', nombreDe), dondeSeVe('/precios/listas?lista=3', nombreDe), dondeSeVe('/escuadron', nombreDe), dondeSeVe('/rrss', nombreDe),
      dondeSeVe('/rrss'), dondeSeVe('/algo-nuevo/sub'), dondeSeVe('/'), dondeSeVe(''), dondeSeVe(null)],
    ['Precios', 'Listas de monitoreo', 'Oficina del Escuadrón', 'RRSS', 'RRSS', 'Algo nuevo', null, null, null])
  igual('desde dónde se pidió no es una pantalla: «Tus pedidos» y «La oficina del Escuadrón» no van (Ivan leía que eran suyos)',
    [dondeSeVe('Tus pedidos'), dondeSeVe('La oficina del Escuadrón'), dondeSeVe('la oficina del escuadron'), dondeSeVe('Mi pedido')],
    [null, null, null, 'Mi pedido'])
  igual('sin el artículo, con mayúscula', [sinArticulo('Los precios'), sinArticulo('el convertidor de Excel'), sinArticulo('Mi pedido'), sinArticulo('Las')],
    ['Precios', 'Convertidor de Excel', 'Mi pedido', 'Las'])
  igual('el día, en la hora de Montevideo; con el año solo si no es este',
    [diaCorto('2026-12-22T01:00:00Z', HOY), diaCorto('2025-12-21T15:00:00Z', HOY), diaCorto('', HOY), diaCorto(null, HOY), diaCorto('ayer', HOY)],
    ['21/12', '21/12/2025', '', '', ''])
}

// ---------------------------------------------------------------------------
console.log('Qué se va a hacer: el plan en sus partes, sin los ** (22/12/2026: se veían tal cual)')
{
  const PLAN = '**Lo que entendimos:** un filtro por marca.\n\n**Qué se va a hacer:**\n1. Un filtro\n2. Un botón\n\n**Lo que pensamos:**\n- Tomás: **ojo** con la base.\n\n**Dónde se va a ver.**\nEn Precios.\n\n**Cuánto lleva**: la tarde.'
  const partes = partesDelPlan(PLAN)
  igual('lo principal es «Qué se va a hacer», sin su título', [partes.principal, partes.tituloDelPrincipal], ['1. Un filtro\n2. Un botón', 'Qué se va a hacer'])
  igual('el resto, en orden, cada parte con su título y sin los **', partes.resto, [
    { titulo: 'Lo que entendimos', texto: 'un filtro por marca.' },
    { titulo: 'Lo que pensamos', texto: '- Tomás: ojo con la base.' },
    { titulo: 'Dónde se va a ver', texto: 'En Precios.' },
    { titulo: 'Cuánto lleva', texto: 'la tarde.' },
  ])
  igual('dice «Lo que entendimos» (el detalle no va de nuevo)', partes.entendimos, true)
  const palabras = (t: string) => normalizar(t).split(' ').sort().join(' ')
  igual('no se pierde texto: las partes juntas son el plan sin los **',
    palabras([partes.tituloDelPrincipal, partes.principal, ...partes.resto.flatMap(s => [s.titulo ?? '', s.texto])].join(' ')),
    palabras(sinNegritas(PLAN)))
  igual('un plan sin títulos (el de Claude con Ivan) va entero, sin los **',
    partesDelPlan('1. Anotar cada acción.\n2. Medirla al mes **siguiente**.'),
    { principal: '1. Anotar cada acción.\n2. Medirla al mes siguiente.', tituloDelPrincipal: null, resto: [], entendimos: false })
  igual('una negrita en medio de una frase no es un título',
    partesDelPlan('Esto es **importante** para Fidelidad.\n**Ojo** que tarda.').resto, [])
  igual('con viñeta y con \\r\\n, también',
    partesDelPlan('- **Qué se va a hacer:** un filtro.\r\n- **Riesgos:** ninguno.'),
    { principal: 'un filtro.', tituloDelPrincipal: 'Qué se va a hacer', resto: [{ titulo: 'Riesgos', texto: 'ninguno.' }], entendimos: false })
  igual('lo que va antes del primer título («Con tu elección: …») queda, sin título',
    partesDelPlan('Con tu elección: B.\n\n**Qué se va a hacer:** el B.').resto, [{ titulo: null, texto: 'Con tu elección: B.' }])
  igual('sin «Qué se va a hacer», lo principal es la primera parte con texto',
    partesDelPlan('**El plan:**\n\n**Pasos:** uno y dos.\n**Riesgos:** ninguno.'),
    { principal: 'uno y dos.', tituloDelPrincipal: 'Pasos', resto: [{ titulo: 'El plan', texto: '' }, { titulo: 'Riesgos', texto: 'ninguno.' }], entendimos: false })
  igual('sin plan, nada', [partesDelPlan(''), partesDelPlan(null)].map(p => [p.principal, p.resto.length]), [['', 0], ['', 0]])
}

// ---------------------------------------------------------------------------
console.log('Una nota va solo si suma algo')
igual('lo que no está en el plan ni en el detalle, suma',
  sumaAlTexto('Paso 4 de la fila: arranca cuando la etapa 3 esté publicada.', '1. Anotar cada acción.', 'Del pedido #8.'), true)
igual('lo que ya está (sin importar tildes, mayúsculas ni puntuación), no',
  [sumaAlTexto('En pausa por pedido de Emilia', 'EN PAUSA, por pedido de Emilia (21/12).'), sumaAlTexto('Arranca despues del registro', 'Arranca después del registro de acciones.')],
  [false, false])
igual('vacía, no', [sumaAlTexto('', 'x'), sumaAlTexto('  ¡! ', 'x'), sumaAlTexto(undefined)], [false, false, false])
igual('sin el estado del principio, con mayúscula',
  [sinPrefijoDeEstado('Publicado: ya está en la plataforma.'), sinPrefijoDeEstado('En pausa: lo pidió Emilia.'),
    sinPrefijoDeEstado('A desarrollar: quedó olvidado.'), sinPrefijoDeEstado('Paso 4 de la fila: arranca.'),
    sinPrefijoDeEstado('No se publicó: hay pruebas en rojo.'), sinPrefijoDeEstado('Descartado.'), sinPrefijoDeEstado(undefined)],
  ['Ya está en la plataforma.', 'Lo pidió Emilia.', 'Quedó olvidado.', 'Paso 4 de la fila: arranca.', 'No se publicó: hay pruebas en rojo.', '', ''])
igual('…y sin la jerga del publicador entre paréntesis (Render, Vercel)',
  [sinPrefijoDeEstado('Publicado: ya está en la plataforma (Render y Vercel tardan unos minutos).'),
    sinPrefijoDeEstado('Está en pruebas (Render y Vercel tardan unos minutos más). Después decidí.'), sinPrefijoDeEstado('Listo (con sus pruebas).')],
  ['Ya está en la plataforma.', 'Está en pruebas. Después decidí.', 'Listo (con sus pruebas).'])

// ---------------------------------------------------------------------------
console.log('Lo que ya está dicho no va de nuevo (la revisión del 22/12/2026)')
{
  igual('yaEstaDicho: tres de cada cuatro palabras que cuentan ya están (sin tildes, mayúsculas ni plurales)',
    [yaEstaDicho('filtrar las cenefas por marca.', ['Filtrar las cenefas por marca']),
      yaEstaDicho('bajar a Excel el grupo de control de cada acción.', ['Clientes VIP: bajar el grupo de control a Excel']),
      yaEstaDicho('en Cenefas, arriba de la lista.', ['Ana · Cenefas · 22/12', '1. Un filtro por marca arriba de la lista de cenefas.']),
      yaEstaDicho('no cambia nada en pantalla. Se ve en las lecciones de Lucía.', ['1. Lucía lee lo que aprendió.']),
      yaEstaDicho('una hora.', ['Un filtro']), yaEstaDicho('', ['x']), yaEstaDicho('y de la', [])],
    [true, true, true, false, false, true, true])
  igual('la nota del Escuadrón, sin lo que ya cuenta el plan (#14: «Paso 6 de la fila: la carga del sexo…»)',
    loQueSuma('Paso 6 de la fila: la carga del sexo y la fecha de nacimiento (se guarda el año), tramos, ficha y filtro. Arranca después del registro de acciones.',
      'Espera el dato: el sexo y la fecha de nacimiento de cada cliente VIP (lo sube Fidelidad, dijo Carolina). Con eso: tramos de edad, sobre cuántos clientes hay dato, sexo y edad en la ficha, en el filtro general y en los grupos para accionar.'),
    'Paso 6 de la fila. Arranca después del registro de acciones.')
  igual('#19: «Paso 5 de la fila: después del registro de acciones (#13).», con un plan que ya lo dice, queda en el paso',
    loQueSuma('Paso 5 de la fila: después del registro de acciones (#13).', '1. Venta por día.\nVa después del registro de acciones (#13) y antes de las cargas.'),
    'Paso 5 de la fila.')
  igual('#13: lo que no está en el plan queda entero',
    loQueSuma('Paso 4 de la fila: arranca cuando la etapa 3 esté publicada y funcionando.', '1. Anotar cada acción.\n2. Medirla al mes siguiente.'),
    'Paso 4 de la fila: arranca cuando la etapa 3 esté publicada y funcionando.')
  igual('lo que ya está entero, nada; lo que no termina con punto, con punto; un número solo no es una frase',
    [loQueSuma('Arranca después del registro de acciones', 'Arranca después del registro de acciones.'), loQueSuma('Listo y probado', ''),
      loQueSuma('Se ve en 2. Precios y en 3. Finanzas.', ''), loQueSuma('', 'x'), loQueSuma(null)],
    [null, 'Listo y probado.', 'Se ve en 2. Precios y en 3. Finanzas.', null, null])
  igual('si lo que se saca es lo del medio, el resto sigue bien puntuado',
    loQueSuma('Hecho. La carga del sexo y la edad. Falta la ficha.', 'La carga del sexo y la edad, en tramos.'), 'Hecho. Falta la ficha.')
}

// ---------------------------------------------------------------------------
console.log('Quiénes lo pensaron, solo los nombres (la revisión del 22/12/2026: los oficios se repetían en todas)')
igual('sin lo que va entre paréntesis',
  soloLosNombres('Sofía (qué necesita), Tomás (técnico y riesgos), Bruno (al que se lo pidieron), Lucía (la que aprende), Ramiro (qué se rompe)'),
  ['Sofía', 'Tomás', 'Bruno', 'Lucía', 'Ramiro'])
igual('con «y», con paréntesis adentro de otros, en negrita o vacío',
  [soloLosNombres('Sofía y Tomás'), soloLosNombres('Sofía (producto (y datos)), Lucía'), soloLosNombres('**Sofía**, Tomás.'), soloLosNombres(null),
    soloLosNombres('')],
  [['Sofía', 'Tomás'], ['Sofía', 'Lucía'], ['Sofía', 'Tomás'], [], []])

// ---------------------------------------------------------------------------
console.log('Las tarjetas abiertas de producción (22/12/2026), como las ve Ivan')
{
  const HOY = new Date('2026-12-22T15:00:00Z')
  const VIP = { lado: 'pedido', es_pedido_de_cambio: true, quien: 'Emilia Perdomo', pantalla: '/clientes-vip', creado: '2026-12-21T20:27:33Z',
    actualizado: '2026-12-21T21:00:00Z' }
  const t17 = { id: 17, ...VIP, estado: 'anotado', titulo: 'Clientes VIP: promociones (en pausa)',
    detalle: 'Del pedido #8 (Carolina): qué clientes compran por promo y cómo responde cada uno a cada campaña. Emilia (21/12): «Olvidemos toda la parte asociada a promociones por ahora».',
    plan: 'lo_construye: Claude con Ivan\n\nEn pausa por pedido de Emilia (21/12). Cuando se retome hace falta la marca de promoción en cada línea del ticket.',
    respuesta: 'En pausa: lo pidió Emilia.' }
  const t13 = { id: 13, ...VIP, estado: 'aprobado', titulo: 'Clientes VIP, etapa 4: registrar cada acción y medirla contra su grupo de control',
    detalle: 'Del pedido #8 (Carolina): «Registrar cada acción con su grupo de control y que la plataforma mida el resultado al mes siguiente».',
    plan: 'lo_construye: Claude con Ivan\n\n1. Anotar en la plataforma cada acción: a qué grupo, cuándo y qué se mandó; la lista exportada ya trae el grupo de control.\n2. Al mes siguiente, la plataforma mide el resultado contra el grupo de control y lo muestra donde hoy dice «Acá va».\nNo espera a Salesforce: se registra en la plataforma.',
    respuesta: 'Paso 4 de la fila: arranca cuando la etapa 3 esté publicada y funcionando.' }
  const vip = (id: number, respuesta: string) => ({ ...t13, id, titulo: `Clientes VIP #${id}`, plan: `lo_construye: Claude con Ivan\n\nEspera el dato (#${id}).`, respuesta })
  const otros = [vip(14, 'Paso 6 de la fila: la carga del sexo y la fecha de nacimiento.'), vip(15, 'Paso 7 de la fila: la venta total de la tienda.'),
    vip(16, 'Paso 8 de la fila: Loyalty y Salesforce.'), vip(19, 'Paso 5 de la fila: después del registro de acciones (#13).')]
  const t21 = { id: 21, lado: 'pedido', es_pedido_de_cambio: true, quien: 'Ivan Casavieja', pantalla: '/precios', creado: '2026-12-21T21:28:56Z',
    estado: 'aprobado', titulo: 'Sacar el alias viejo /dogti/consultar', detalle: 'Pendiente del cambio de Don Tino (#201).', respuesta: '',
    plan: '**Lo que entendimos:** cerrar dos pendientes del cambio de los agentes (#201).\n\n**Qué se va a hacer:**\n1. Se borra la dirección vieja.\n2. Se anota la corrección.\n3. Lucía la lee.\n4. Pruebas de cada cosa.\n\n**Lo que pensamos:**\n- Lucía: una señal que no se lee no enseña nada.\n\n**Lo que tenés que decidir:**\n- ¿Solo las correcciones? Recomendamos que sí.\n\n**Dónde se va a ver:** no cambia nada en pantalla.\n\n**Qué no cambia:** el chat de Finanzas.\n\n**Cuánto lleva:** la tarde.\n\n**Riesgos:** un choque chico con otros dos PR.\n\nLo pensaron: Sofía (qué necesita), Tomás (técnico y riesgos), Bruno (al que se lo pidieron), Lucía (la que aprende), Ramiro (qué se rompe)' }
  const t3 = { id: 3, lado: 'plan', quien: null, pantalla: null, creado: '2026-12-15T04:21:58Z', estado: 'anotado', titulo: 'El catálogo de la competencia',
    detalle: 'Guardar el link y el código de cada producto del scrapeo de los lunes.', plan: '', respuesta: '' }
  const t4 = { ...t3, id: 4, titulo: 'Los precios de tu sección, por cadena, cada semana', detalle: 'En Mi competencia, cuando esté el catálogo.' }
  const t20 = { id: 20, lado: 'plan', quien: 'Ivan', pantalla: '/rrss', creado: '2026-12-21T21:28:56Z', estado: 'anotado',
    titulo: 'Ramiro aprende de lo que la gente corrige en RRSS', detalle: 'Prometido el 15/12.',
    plan: 'lo_construye: Claude con Ivan\n\n1. Marcar cada placa como correcta o incorrecta.\n2. Se registra la señal.\n3. Con su prueba.',
    respuesta: 'A desarrollar: quedó olvidado desde el 15/12.' }
  type Tarjeta = ParaQueSigue & { id: number }
  const pedidos: Tarjeta[] = [t13, ...otros, t17, t21]
  const delPlan: Tarjeta[] = [t3, t4, t20]
  igual('las columnas: nada te toca ni está en curso; lo aprobado espera su turno arriba de «A desarrollar», después lo anotado y, al fondo, la pausa',
    enColumnas(pedidos, delPlan).map(g => [g.parte, g.cosas.map(c => c.id)]),
    [['teToca', []], ['enCurso', []], ['aDesarrollar', [13, 14, 15, 16, 19, 21, 3, 4, 20, 17]]])
  const nombreVip = (ruta: string) => (ruta === '/clientes-vip' ? 'Clientes VIP' : null)
  igual('#17: «En pausa» en el estado; el título sin «(en pausa)»; la línea sin «lo construye» (está frenado); abajo, una vez, quién lo pausó',
    [estadoDeLaTarjeta(t17), tituloSinPausa(t17.titulo), quienYDonde(t17, { ahora: HOY, nombreDe: nombreVip }), queSigueEnLaTarjeta(t17, { ahora: HOY })],
    ['enPausa', 'Clientes VIP: promociones',
      { delPlan: false, quien: 'Emilia', donde: 'Clientes VIP', cuando: '21/12', loConstruye: null, conQuienLoPidio: false },
      { tipo: 'enPausa', quien: 'Emilia', nota: null }])
  igual('#17: qué se va a hacer, sin «En pausa por pedido de Emilia (21/12).» (lo dicen el estado y la línea de abajo); el pedido, en «Ver todo»',
    contenidoDeLaTarjeta(t17, queSigueEnLaTarjeta(t17, { ahora: HOY }), ['Emilia · Clientes VIP · 21/12']),
    { principal: 'Cuando se retome hace falta la marca de promoción en cada línea del ticket.', resto: [], loQueSePidio: t17.detalle,
      planAnterior: '', pregunta: null, loPensaron: [] })
  igual('sinLaPausaDelPlan: las frases del principio que cuentan la pausa, y quién la pidió',
    [sinLaPausaDelPlan('En pausa por pedido de Emilia (21/12). Cuando se retome, la marca.'), sinLaPausaDelPlan('En pausa.\nEn pausa: lo pidió Ana.\n1. Algo'),
      sinLaPausaDelPlan('1. Algo. En pausa por ahora.'), sinLaPausaDelPlan('En pausa')],
    [{ plan: 'Cuando se retome, la marca.', quien: 'Emilia' }, { plan: '1. Algo', quien: 'Ana' }, { plan: '1. Algo. En pausa por ahora.', quien: null },
      { plan: '', quien: null }])
  igual('en pausa con algo más en la respuesta: quién y eso, una vez',
    queSigueEnLaTarjeta({ ...t17, plan: 'Cuando se retome hace falta la marca.', respuesta: 'En pausa: lo pidió Emilia. Se retoma en marzo.' }, { ahora: HOY }),
    { tipo: 'enPausa', quien: 'Emilia', nota: 'Se retoma en marzo.' })
  igual('#13 y las otras de Clientes VIP: cada una con su paso, sin un texto repetido',
    [t13, ...otros].map(c => { const s = queSigueEnLaTarjeta(c, { ahora: HOY }); return s?.tipo === 'nota' ? s.nota : s?.tipo }),
    ['Paso 4 de la fila: arranca cuando la etapa 3 esté publicada y funcionando.', 'Paso 6 de la fila: la carga del sexo y la fecha de nacimiento.',
      'Paso 7 de la fila: la venta total de la tienda.', 'Paso 8 de la fila: Loyalty y Salesforce.', 'Paso 5 de la fila: después del registro de acciones (#13).'])
  const p21 = partesDelPlan(separarLoPensaron(t21.plan).plan)
  igual('#21: lo principal es «Qué se va a hacer», sin asteriscos; el resto, en «Ver todo», en orden',
    [p21.principal, p21.resto.map(s => s.titulo), p21.entendimos, JSON.stringify(p21).includes('**')],
    ['1. Se borra la dirección vieja.\n2. Se anota la corrección.\n3. Lucía la lee.\n4. Pruebas de cada cosa.',
      ['Lo que entendimos', 'Lo que pensamos', 'Lo que tenés que decidir', 'Dónde se va a ver', 'Qué no cambia', 'Cuánto lleva', 'Riesgos'], true, false])
  igual('#21: «Lo pensaron», aparte (al pie del plan)', separarLoPensaron(t21.plan).loPensaron,
    'Sofía (qué necesita), Tomás (técnico y riesgos), Bruno (al que se lo pidieron), Lucía (la que aprende), Ramiro (qué se rompe)')
  igual('#3, del plan: «Del plan», el detalle y nada más',
    [quienYDonde(t3, { ahora: HOY }), contenidoDeLaTarjeta(t3, null).principal, queSigueEnLaTarjeta(t3, { ahora: HOY })],
    [{ delPlan: true, quien: null, donde: null, cuando: '', loConstruye: null, conQuienLoPidio: false }, t3.detalle, null])
  igual('#20, del plan: «Del plan · Ivan · RRSS · lo construye con Claude», sin la ruta cruda ni un día que choque con la nota',
    quienYDonde(t20, { ahora: HOY }), { delPlan: true, quien: 'Ivan', donde: 'RRSS', cuando: '', loConstruye: 'Claude', conQuienLoPidio: true })
  igual('#20, del plan: la nota sin «A desarrollar:» (ya lo dice la columna)', queSigueEnLaTarjeta(t20, { ahora: HOY }),
    { tipo: 'nota', nota: 'Quedó olvidado desde el 15/12.', desde: null })
}

// ---------------------------------------------------------------------------
console.log('Los planes para aprobar, cada cosa una vez (la revisión del 22/12/2026)')
{
  const t30 = { id: 30, lado: 'pedido', es_pedido_de_cambio: true, quien: 'Ana Gómez', pantalla: '/materiales', estado: 'plan_listo',
    titulo: 'Filtrar las cenefas por marca', detalle: 'Que en Cenefas se pueda filtrar por marca, para no buscar una por una.',
    plan: '**Lo que entendimos:** filtrar las cenefas por marca.\n\n**Qué se va a hacer:**\n1. Un filtro por marca arriba de la lista de cenefas.\n2. Recuerda la última marca elegida.\n3. Se puede elegir más de una marca a la vez.\n\n**Lo que tenés que decidir:**\n- ¿Una marca o varias? Recomendamos varias.\n\n**Dónde se va a ver:** en Cenefas, arriba de la lista.\n\n**Cuánto lleva:** una hora.\n\nLo pensaron: Sofía (qué necesita), Lucía (cómo se ve)' }
  const deAna = { ...t30, puede_responder: true, es_tuyo: true }
  const deIvan = { ...t30, puede_responder: true, es_tuyo: false }
  const linea = ['Ana · Cenefas · 22/12']
  igual('#30 visto por Ana: lo que entendimos (es el título) y dónde se ve (es la línea y el punto 1) no van; lo que hay que decidir, arriba de los botones',
    contenidoDeLaTarjeta(deAna, queSigueEnLaTarjeta(deAna), linea),
    { principal: '1. Un filtro por marca arriba de la lista de cenefas.\n2. Recuerda la última marca elegida.\n3. Se puede elegir más de una marca a la vez.',
      resto: [{ titulo: 'Cuánto lleva', texto: 'una hora.' }], loQueSePidio: '', planAnterior: '', pregunta: '- ¿Una marca o varias? Recomendamos varias.',
      loPensaron: ['Sofía', 'Lucía'] })
  igual('#30 visto por Ivan: espera a Ana; lo que hay que decidir queda en el plan («Ver todo»)',
    [queSigueEnLaTarjeta(deIvan)?.tipo, contenidoDeLaTarjeta(deIvan, queSigueEnLaTarjeta(deIvan), linea).resto.map(s => s.titulo)],
    ['esperaAprobacion', ['Lo que tenés que decidir', 'Cuánto lleva']])
  const t33 = { id: 33, lado: 'pedido', es_pedido_de_cambio: true, quien: 'Emilia Perdomo', pantalla: '/clientes-vip', estado: 'plan_listo',
    puede_responder: true, es_tuyo: true, titulo: 'Clientes VIP: bajar el grupo de control a Excel',
    detalle: 'Bajar a Excel el grupo de control de cada acción, con el mismo formato que la lista.',
    plan: '**Lo que entendimos:** bajar a Excel el grupo de control de cada acción.\n\n**Qué se va a hacer:**\n1. Un botón «Bajar el grupo de control» al lado de «Bajar la lista».\n2. El Excel con las mismas columnas que la lista.\n\n**Cuánto lleva:** una hora.\n\nLo pensaron: Sofía (qué necesita), Tomás (técnico y riesgos)' }
  igual('#33: «Lo que entendimos» repetía el título: no va',
    contenidoDeLaTarjeta(t33, queSigueEnLaTarjeta(t33), ['Emilia · Clientes VIP · 22/12']).resto, [{ titulo: 'Cuánto lleva', texto: 'una hora.' }])
  const t36 = { id: 36, lado: 'pedido', es_pedido_de_cambio: true, quien: 'Emilia Perdomo', pantalla: '/clientes-vip', estado: 'anotado',
    titulo: 'Clientes VIP: el resumen del mes en el mail del lunes', detalle: 'Que el mail del lunes traiga el resumen del mes de los VIP.',
    plan: '**Lo que entendimos:** el resumen del mes de los VIP, en el mail del lunes.\n\n**Qué se va a hacer:**\n1. Un bloque con la venta del mes, la variación y los 5 clientes que más cayeron.\n\nLo pensaron: Sofía (qué necesita)',
    respuesta: 'Que sea por semana y no por mes, y que traiga también los que más crecieron.' }
  igual('#36, con el plan a cambiar: lo principal es el pedido (no el plan viejo), que queda en «Ver todo»',
    [queSigueEnLaTarjeta(t36)?.tipo, contenidoDeLaTarjeta(t36, queSigueEnLaTarjeta(t36))],
    ['pidioCambiar', { principal: 'Que el mail del lunes traiga el resumen del mes de los VIP.', resto: [], loQueSePidio: '',
      planAnterior: 'Lo que entendimos: el resumen del mes de los VIP, en el mail del lunes.\n\nQué se va a hacer:\n1. Un bloque con la venta del mes, la variación y los 5 clientes que más cayeron.',
      pregunta: null, loPensaron: [] }])
  igual('el detalle, con plan y sin «Lo que entendimos», va en «Ver todo» solo si no repite el título y lo principal',
    [contenidoDeLaTarjeta({ estado: 'aprobado', titulo: 'Precios: la fecha', detalle: 'Que se vea la fecha del chequeo de cada cadena.', plan: '1. La fecha al lado de cada precio.' }, null).loQueSePidio,
      contenidoDeLaTarjeta({ estado: 'aprobado', titulo: 'Exportar el grupo', detalle: 'Exportar el grupo.', plan: '1. Un botón para exportar el grupo.' }, null).loQueSePidio],
    ['Que se vea la fecha del chequeo de cada cadena.', ''])
  igual('una parte del plan sin texto no va',
    contenidoDeLaTarjeta({ estado: 'aprobado', titulo: 'X', plan: '**El plan:**\n\n**Qué se va a hacer:** uno y dos.\n**Riesgos:** ninguno.' }, null).resto,
    [{ titulo: 'Riesgos', texto: 'ninguno.' }])
}

// ---------------------------------------------------------------------------
console.log('La tarjeta que devuelve el servidor, en su lado (la revisión del 22/12/2026)')
{
  const antes = {
    pedido: [{ id: 12, lado: 'pedido', estado: 'plan_listo' }, { id: 13, lado: 'pedido', estado: 'en_curso' }],
    plan: [{ id: 31, lado: 'plan', estado: 'plan_listo' }, { id: 32, lado: 'plan', estado: 'en_curso' }],
  }
  const aprobada = { id: 31, lado: 'plan', estado: 'aprobado' }
  const despues = conLaTarjeta(antes, aprobada)
  igual('Ivan aprueba una propuesta del Escuadrón: cambia en «El plan» y deja de pedirle que decida',
    [despues.plan[0], despues.plan[1], despues.pedido], [aprobada, antes.plan[1], antes.pedido])
  igual('un pedido que vuelve del servidor cambia en lo que nos pidieron, y «El plan» queda igual',
    [conLaTarjeta(antes, { id: 12, lado: 'pedido', estado: 'aprobado' }).pedido[0], conLaTarjeta(antes, { id: 12, lado: 'pedido', estado: 'aprobado' }).plan],
    [{ id: 12, lado: 'pedido', estado: 'aprobado' }, antes.plan])
  igual('la tarjeta aprobada ya no le toca a Ivan (se va de «Te toca a vos»)',
    [parteDe({ estado: 'plan_listo', puede_responder: true, es_tuyo: true }), parteDe({ estado: 'aprobado' })],
    ['teToca', 'aDesarrollar'])
  igual('el aviso dice lo que pasa con una propuesta, no que se construye para publicar',
    [avisoDeLaRespuesta({ lado: 'plan' }, true), avisoDeLaRespuesta({ lado: 'plan' }, false),
      avisoDeLaRespuesta({ lado: 'pedido' }, true), avisoDeLaRespuesta({}, false)],
    ['propuestaAprobada', 'propuestaACambiar', 'planAprobado', 'planACambiar'])
}

if (fallos) {
  console.log(`\n${fallos} prueba(s) de la pizarra fallaron`)
  process.exit(1)
}
console.log('\npizarra: todo bien')

