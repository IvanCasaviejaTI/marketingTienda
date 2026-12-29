/**
 * Pruebas del tablero de tarjetas (16/11/2026). Se corren con las demás:
 *
 *     npm run test:calendario
 *
 * Lo que decide el servidor (la columna, quién mueve qué) se prueba en
 * backend/tests/test_tablero_agencia*.py. Acá, lo de la pantalla: cómo se
 * dice la fecha, el orden de cada columna, el filtro por quién la hace y
 * dónde se puede soltar una tarjeta.
 */
import {
  COLUMNAS_DEL_TABLERO, OTRAS, alSoltarEnFinalizado, avisoDeAgenciasSinCuentas, avisoDeColumnaAMano, botonDestacadoAlEsperar, ladoDelMenu, cambioDeQuien, etiquetaDelTurno, conservarArchivadas, deQuien, enLaPestana,
  filtroVigente, grupoDeQuien, modoAlTocar, opcionesDeQuien, ordenar, pestanasDeTableros, queHaceMover,
  quienDeLaTarjeta, quienLaHaceTexto, rotuloDePieza, seMovioElDedo, sePuedeSoltar, tableroDeTarjeta, temaDelTablero, textoDeFecha,
} from './tablero'
import { diaEnUruguay } from './fechas'
import {
  avanzarSinDecirQueFalta, botonGrandeAlRevisar, conOk, diaDelEnvio, enviosPorFecha, esFaseAutomatica, estadoDeFase,
  etiquetaDecision, faltanAlAprobar, fechaDelEnvio, fechaDia, nombreDeFase, pasoEnLaVista, proximoPaso, reaperturas,
  preguntarSinAbrir, quienesDecidieron, seNombranLasFases, textoAlPedirCambios, textoDeAprobar, type FaseDetalle, type ResumenEntrega, type Tarjeta, type Version,
} from './entregas'
import {
  descripcionDelPedido, detalleSinPedido, linkValido, nombreDeTarjeta, pedidoDesdeTexto, pedidoEnLista, type TipoDeTarea,
} from './tipos-de-tarea'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  ok(nombre, JSON.stringify(obtenido) === JSON.stringify(esperado),
    `obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
}

const base: Tarjeta = {
  tareaId: 'ta-1', titulo: 'Ciberlunes - Banners', estado: 'pendiente', columna: 'ingresado', volvioConCambios: false,
  vence: '2026-11-27', ancla: 'inicio', anclaDias: -3, asignadoA: null, responsable: null, turno: null,
  hace: { tipo: 'agencia', nombre: 'Agencia Pampa' },
  accion: { id: 'br-1', mundo: 'tienda_inglesa', nombre: 'Ciberlunes', color: null, desde: '2026-11-30', hasta: '2026-12-01' },
  entrega: { tipoPieza: 'otro', momento: 'produccion', ronda: 0, faseActual: null, aprobadorDeTurno: null, aprobadores: [], fases: [] },
  miniatura: null, puedo: { entregar: true, decidir: false, mover: ['en-proceso', 'esperando'] }, actualizada: null,
}
const t = (extra: Partial<Tarjeta>): Tarjeta => ({ ...base, ...extra })

console.log('tablero')
igual('las cinco columnas, en orden', COLUMNAS_DEL_TABLERO.map(c => c.titulo),
  ['Ingresado', 'En proceso', 'Esperando feedback', 'Finalizado', 'Archivado'])

igual('la fecha dice de dónde sale', textoDeFecha(base, '2026-11-16'),
  { texto: 'Para el 27/11 · 3 días antes del inicio de Ciberlunes', vencida: false, cuando: 'despues' })
igual('el día que arranca', textoDeFecha(t({ anclaDias: 0 }), '2026-11-16')?.texto, 'Para el 27/11 · el día que arranca Ciberlunes')
igual('un día después del fin', textoDeFecha(t({ ancla: 'fin', anclaDias: 1 }), '2026-11-16')?.texto,
  'Para el 27/11 · 1 día después del fin de Ciberlunes')
igual('una fecha fija no dice de dónde sale', textoDeFecha(t({ ancla: null, anclaDias: null }), '2026-11-16')?.texto, 'Para el 27/11')
ok('vencida si pasó y no está terminada', textoDeFecha(base, '2026-11-28')!.vencida)
ok('una finalizada no se marca vencida', !textoDeFecha(t({ columna: 'finalizado' }), '2026-11-28')!.vencida)
igual('sin fecha, nada', textoDeFecha(t({ vence: null }), '2026-11-16'), null)
// «Vence hoy» y «Vence mañana» (resto de H-132, 07/12/2026).
const fija = (extra: Parameters<typeof t>[0] = {}) => t({ ancla: null, anclaDias: null, ...extra })
igual('vence hoy', textoDeFecha(fija({ vence: '2026-12-07' }), '2026-12-07'), { texto: 'Vence hoy', vencida: false, cuando: 'hoy' })
igual('vence mañana', textoDeFecha(fija({ vence: '2026-12-08' }), '2026-12-07'), { texto: 'Vence mañana', vencida: false, cuando: 'manana' })
igual('mañana, del 31/12 al 01/01', textoDeFecha(fija({ vence: '2027-01-01' }), '2026-12-31')?.texto, 'Vence mañana')
igual('una finalizada que vence hoy no apura',
  textoDeFecha(fija({ vence: '2026-12-07', columna: 'finalizado' }), '2026-12-07'), { texto: 'Para el 07/12', vencida: false, cuando: null })
igual('con ancla, el porqué sigue', textoDeFecha(t({ vence: '2026-12-07', anclaDias: 0 }), '2026-12-07')?.texto,
  'Vence hoy · el día que arranca Ciberlunes')
igual('la que venció ayer sigue vencida', textoDeFecha(fija({ vence: '2026-12-06' }), '2026-12-07'),
  { texto: 'Para el 06/12', vencida: true, cuando: 'vencida' })
igual('una tarjeta de otro año lleva el año (H-150)', textoDeFecha(t({ vence: '2027-12-06', ancla: null, anclaDias: null }), '2026-12-07')?.texto, 'Para el 06/12/2027')

igual('qué hace cada movimiento', [
  queHaceMover('ingresado', 'en-proceso'), queHaceMover('en-proceso', 'esperando'), queHaceMover('esperando', 'en-proceso'),
  queHaceMover('esperando', 'finalizado'), queHaceMover('finalizado', 'archivado'), queHaceMover('archivado', 'finalizado'),
], ['Arrancar', 'Mandar a aprobar', 'Pedir cambios', 'Aprobar', 'Archivar', 'Sacar del archivo'])
// Libre, como Trello (18/11/2026): quien no entrega ni decide la mueve a mano.
const nada = { entregar: false, decidir: false }
igual('el equipo la mueve a mano', [
  queHaceMover('en-proceso', 'esperando', nada), queHaceMover('esperando', 'en-proceso', nada),
  queHaceMover('esperando', 'finalizado', nada), queHaceMover('en-proceso', 'finalizado', nada),
  queHaceMover('en-proceso', 'esperando', { entregar: true, decidir: false }),
], ['Moverla a mano, sin mandar nada', 'Volverla a mano, sin decidir', 'Darla por terminada', 'Darla por terminada', 'Mandar a aprobar'])

ok('se suelta donde el servidor dice', sePuedeSoltar(base, 'en-proceso') && sePuedeSoltar(base, 'esperando'))
ok('no donde no puede', !sePuedeSoltar(base, 'finalizado') && !sePuedeSoltar(base, 'ingresado') && !sePuedeSoltar(base, null))
ok('sin permisos, en ningún lado', !sePuedeSoltar(t({ puedo: undefined }), 'en-proceso'))

// Soltar en Finalizado (H-005, 15/12/2026): aprobar sin ver la pieza, nunca.
const delEquipo = { entregar: false, decidir: true, mover: ['ingresado', 'en-proceso', 'finalizado', 'archivado'] as Tarjeta['columna'][] }
igual('desde Esperando feedback, a quien le toca decidir, abre la revisión',
  alSoltarEnFinalizado(t({ columna: 'esperando', puedo: delEquipo })), 'revisar')
igual('desde Esperando feedback, si no le toca decidir, pregunta',
  alSoltarEnFinalizado(t({ columna: 'esperando', puedo: { ...delEquipo, decidir: false } })), 'preguntar')
igual('desde Ingresado pregunta', alSoltarEnFinalizado(t({ columna: 'ingresado', puedo: delEquipo })), 'preguntar')
igual('desde En proceso pregunta', alSoltarEnFinalizado(t({ columna: 'en-proceso', puedo: delEquipo })), 'preguntar')
igual('sacar del archivo una aprobada no pregunta', alSoltarEnFinalizado(t({ columna: 'archivado', puedo: delEquipo })), 'mover')
igual('sacar del archivo una cancelada a Finalizado la aprueba: pregunta',
  alSoltarEnFinalizado(t({ columna: 'archivado', cancelada: true, puedo: delEquipo })), 'preguntar')

igual('quién la hace, dicho', [
  quienLaHaceTexto({ tipo: 'agencia', nombre: 'Agencia Pampa' }),
  quienLaHaceTexto({ tipo: 'fuera', nombre: 'Estudio X', carga: 'Lucía' }),
  quienLaHaceTexto({ tipo: 'tienda', nombre: 'Nao' }),
  quienLaHaceTexto(null),
], ['Agencia Pampa', 'Estudio X · lo carga Lucía', 'Nao (Tienda)', null])

const lista = [
  t({ tareaId: 'a', hace: { tipo: 'agencia', nombre: 'Agencia Pampa' } }),
  t({ tareaId: 'b', hace: { tipo: 'agencia', nombre: 'agencia pampa' } }),
  t({ tareaId: 'c', hace: { tipo: 'tienda', nombre: 'Nao' } }),
  t({ tareaId: 'd', hace: { tipo: 'tienda', nombre: 'Ana' } }),
  t({ tareaId: 'e', hace: { tipo: 'fuera', nombre: 'Estudio X', carga: 'Lucía' } }),
]
igual('el filtro agrupa por agencia y todo lo de Tienda junto', opcionesDeQuien(lista).map(o => [o.nombre, o.cuantas]),
  [['Agencia Pampa', 2], ['Diseño de Tienda', 2], ['Estudio X (de afuera)', 1]])
igual('filtrar por una agencia', lista.filter(x => deQuien(x, grupoDeQuien({ tipo: 'agencia', nombre: 'Agencia Pampa' }).clave)).map(x => x.tareaId), ['a', 'b'])
igual('sin filtro, todas', lista.filter(x => deQuien(x, null)).length, 5)

const columna = [
  t({ tareaId: 'tarde', vence: '2026-12-01', titulo: 'B' }),
  t({ tareaId: 'temprano', vence: '2026-11-20', titulo: 'C' }),
  t({ tareaId: 'mia', vence: '2026-12-20', titulo: 'A' }),
]
igual('lo mío primero, después lo que vence antes', ordenar(columna, 'en-proceso', x => x.tareaId === 'mia').map(x => x.tareaId),
  ['mia', 'temprano', 'tarde'])
igual('en Archivado, lo más reciente arriba', ordenar([
  t({ tareaId: 'vieja', archivadaEl: '2026-10-20' }), t({ tareaId: 'nueva', archivadaEl: '2026-11-10' }),
], 'archivado', () => false).map(x => x.tareaId), ['nueva', 'vieja'])

// --- Revisión del 16/11: arreglos de pantalla ---

// "Ver más" de Archivado no se borra con cada refresco.
const antes = [
  t({ tareaId: 'activa', columna: 'en-proceso' }),
  t({ tareaId: 'arch-1', columna: 'archivado' }),
  t({ tareaId: 'arch-21', columna: 'archivado' }),
  t({ tareaId: 'arch-22', columna: 'archivado' }),
  t({ tareaId: 'desarchivada', columna: 'archivado' }),
]
const llegan = [
  t({ tareaId: 'activa', columna: 'esperando' }),
  t({ tareaId: 'arch-1', columna: 'archivado' }),
  t({ tareaId: 'desarchivada', columna: 'finalizado' }),
]
const juntas = conservarArchivadas(antes, llegan)
igual('quedan las archivadas traídas con "Ver más"', juntas.map(x => x.tareaId),
  ['activa', 'arch-1', 'desarchivada', 'arch-21', 'arch-22'])
igual('lo que llegó manda (la desarchivada está en su columna nueva)',
  juntas.filter(x => x.tareaId === 'desarchivada').map(x => x.columna), ['finalizado'])
ok('sin nada de antes, es lo que llegó', conservarArchivadas([], llegan) === llegan)
ok('una activa de antes que no vino no se conserva',
  !conservarArchivadas([t({ tareaId: 'borrada', columna: 'en-proceso' })], llegan).some(x => x.tareaId === 'borrada'))

// El filtro "¿Quién la hace?" que quedó sin opción no deja el tablero vacío.
const opciones = [{ clave: 'tienda' }, { clave: 'agencia:pampa' }]
igual('el filtro elegido vale si está entre las opciones', filtroVigente('agencia:pampa', opciones), 'agencia:pampa')
igual('si la opción desapareció, sin filtro', filtroVigente('agencia:sur', opciones), null)
igual('con una sola opción (sin chips), sin filtro', filtroVigente('tienda', [{ clave: 'tienda' }]), null)
igual('sin filtro, sin filtro', filtroVigente(null, opciones), null)

// Tocar una tarjeta abre la tarjeta, siempre (Ivan, 19/11/2026): entregar y
// revisar salen de los botones de la ficha, no del toque.
igual('nueva, sin nada entregado: se abre mirando', modoAlTocar('entregar', { ronda: 0, momento: 'produccion' }), 'ver')
igual('volvió con cambios: también mirando (el botón «Volver a mandar» está en la ficha)', modoAlTocar('entregar', { ronda: 1, momento: 'cambios' }), 'ver')
igual('a revisar: también mirando (el botón "Revisar ahora" está en la ficha)', modoAlTocar('revisar', { ronda: 1, momento: 'revision' }), 'ver')
igual('nada que hacer: mirando', modoAlTocar(null, { ronda: 2, momento: 'revision' }), 'ver')

// El rótulo del tipo, entero y legible.
igual('rótulos cortos', ['cenefa', 'mailing', 'banner', 'redes', 'otro', null].map(rotuloDePieza),
  ['Cenefa', 'EMM', 'Banner', 'Redes', 'Otro', 'Otro'])

// El anillo de "soltá acá" tiene variante clara y oscura, y no queda en -400 en claro.
ok('cada destino se ve en claro y en oscuro', COLUMNAS_DEL_TABLERO.every(c => /\bring-\w+-(500|600)\b/.test(c.destino) && /dark:ring-/.test(c.destino)))

// Un toque largo sin mover el dedo no suelta la tarjeta.
ok('temblor del dedo: no se movió', !seMovioElDedo({ x: 100, y: 100 }, 104, 103))
ok('arrastre de verdad: se movió', seMovioElDedo({ x: 100, y: 100 }, 100, 140))
ok('sin arrastre empezado, no se movió', !seMovioElDedo(null, 300, 300))

// El aviso de la plantilla con agencias sin cuentas.
igual('sin agencias sin cuentas, nada', avisoDeAgenciasSinCuentas([]), null)
igual('una agencia', avisoDeAgenciasSinCuentas(['Publisis']),
  '«Publisis» no tiene ninguna cuenta: la agencia no va a ver esas tarjetas. Revisá el nombre en la plantilla.')
igual('varias, sin repetir', avisoDeAgenciasSinCuentas(['A', 'B', 'A', ' C ']),
  '«A», «B» y «C» no tienen ninguna cuenta: esas agencias no van a ver sus tarjetas. Revisá los nombres en la plantilla.')

// El día de Uruguay (UTC−3), no el de la computadora.
igual('a las 23 h de Uruguay sigue siendo ese día', diaEnUruguay(new Date('2026-11-17T02:30:00Z')), '2026-11-16')
igual('a la medianoche de Uruguay ya es el siguiente', diaEnUruguay(new Date('2026-11-17T03:00:00Z')), '2026-11-17')

// El próximo paso (17/11/2026). En las listas (tablero, ficha, Mis tareas)
// se muestra el turno de la cadena: ahí no se sabe quién subió la versión.
// En la vista de la entrega sí: a quien le toca por la cadena pero la subió,
// no se le dice "Te toca" (nadie aprueba lo que entregó). Antes decía "Te
// toca" y no aparecía ningún botón.
const enRevision: ResumenEntrega = {
  tipoPieza: 'banner', momento: 'revision', ronda: 1, faseActual: 'fa-1', aprobadorDeTurno: 7, aprobadores: [7],
  fases: [{ id: 'fa-1', nombre: 'Entrega', estado: 'en-curso', rondas: 1 }],
}
const nombreDe = () => 'Lucía'
igual('le toca y puede decidir: te toca revisar', proximoPaso(enRevision, 9, 7, nombreDe, true).accion, 'revisar')
const enLaLista = proximoPaso(enRevision, 7, 7, nombreDe, false)
igual('en la lista, a quien le toca por la cadena le dice revisar', enLaLista.accion, 'revisar')
igual('en la vista, si puede decidir, sigue igual', pasoEnLaVista(enLaLista, true, false).accion, 'revisar')
const laSubio = pasoEnLaVista(enLaLista, false, true)
igual('en la vista, si la subió y no puede decidir: no es su turno', [laSubio.accion, laSubio.aQuien], [null, 'otro'])
ok('y dice que lo revisa otra persona', laSubio.texto.startsWith('Lo mandaste vos'), laSubio.texto)
// Reabierta después de aprobada: le toca a quien la hace. La fase de antes
// del 26/11/2026 («Entrega 2») no se nombra (Ivan: "eliminar «entrega 1,
// entrega 2, entrega 3…»").
const devuelta: ResumenEntrega = {
  ...enRevision, momento: 'produccion', ronda: 0, faseActual: 'fa-2', aprobadorDeTurno: null,
  fases: [
    { id: 'fa-1', nombre: 'Entrega', estado: 'aprobada', rondas: 2 },
    { id: 'fa-2', nombre: 'Entrega 2', estado: 'en-curso', rondas: 0, motivo: 'Cambió el precio' },
  ],
}
igual('reabierta (una fase vieja «Entrega 2»): le toca mandar a aprobar, sin nombrar la fase',
  proximoPaso(devuelta, 9, 9, nombreDe).texto, 'Te toca: mandar a aprobar')
const aprobada: ResumenEntrega = { ...devuelta, momento: 'aprobada', faseActual: null, fases: devuelta.fases.map(f => ({ ...f, estado: 'aprobada' as const })) }
igual('aprobada otra vez: sin próximo paso', proximoPaso(aprobada, 9, 9, nombreDe).accion, null)
igual('y dice que está aprobada, sin hablar de fases', proximoPaso(aprobada, 9, 9, nombreDe).texto, 'Finalizada: está aprobada')

// Los tres tableros (17/11/2026): cada tarjeta va al de su agencia, escrita como sea.
const tableros = ['Publicis', 'Another Monday', 'Diseñadores']
const tarjetaDe = (hace: Tarjeta['hace']) => ({ ...base, hace })
igual('una de Publicis va a Publicis', tableroDeTarjeta(tarjetaDe({ tipo: 'agencia', nombre: '  publicis ' }), tableros), 'Publicis')
igual('Another Monday, con espacios de más', tableroDeTarjeta(tarjetaDe({ tipo: 'agencia', nombre: 'ANOTHER   monday' }), tableros), 'Another Monday')
igual('una de Tienda no es de ninguno', tableroDeTarjeta(tarjetaDe({ tipo: 'tienda', nombre: 'Fer' }), tableros), null)
igual('otra agencia no es de ninguno', tableroDeTarjeta(tarjetaDe({ tipo: 'agencia', nombre: 'Agencia Pampa' }), tableros), null)
igual('las pestañas: los tres siempre, y Otras si hay', pestanasDeTableros([
  tarjetaDe({ tipo: 'agencia', nombre: 'Publicis' }), tarjetaDe({ tipo: 'agencia', nombre: 'publicis' }),
  tarjetaDe({ tipo: 'agencia', nombre: 'Diseñadores' }), tarjetaDe({ tipo: 'tienda', nombre: 'Fer' }),
], tableros).map(p => `${p.nombre}:${p.cuantas}`), ['Publicis:2', 'Another Monday:0', 'Diseñadores:1', 'Otras:1'])
igual('sin otras, no hay pestaña Otras', pestanasDeTableros([tarjetaDe({ tipo: 'agencia', nombre: 'Publicis' })], tableros).length, 3)
// 19/11/2026: la empresa se escribía a mano. Una tarjeta guardada para
// «Disenadores» (sin ñ) o «DISEÑADORES » es de Diseñadores, no de «Otras».
igual('sin ñ, va a Diseñadores', tableroDeTarjeta(tarjetaDe({ tipo: 'agencia', nombre: 'Disenadores' }), tableros), 'Diseñadores')
igual('en mayúsculas y con espacios, también', tableroDeTarjeta(tarjetaDe({ tipo: 'agencia', nombre: ' DISEÑADORES ' }), tableros), 'Diseñadores')
igual('las dos escrituras suman en la misma pestaña', pestanasDeTableros([
  tarjetaDe({ tipo: 'agencia', nombre: 'Diseñadores' }), tarjetaDe({ tipo: 'agencia', nombre: 'Disenadores' }),
], tableros).map(p => `${p.nombre}:${p.cuantas}`), ['Publicis:0', 'Another Monday:0', 'Diseñadores:2'])
igual('y en el filtro «¿Quién la hace?» son una sola agencia',
  grupoDeQuien({ tipo: 'agencia', nombre: 'Disenadores' }).clave, grupoDeQuien({ tipo: 'agencia', nombre: 'Diseñadores' }).clave)

// Una pestaña por agencia (26/11/2026, H-090): la que no es de las tres va
// con su nombre y no a «Otras», esté o no en la lista del servidor. «Otras»
// queda para lo de Tienda y lo de una agencia de afuera.
const agencias = [...tableros, 'Agencia de prueba']
const variasAgencias = [
  tarjetaDe({ tipo: 'agencia', nombre: 'Publicis' }), tarjetaDe({ tipo: 'agencia', nombre: 'agencia de  PRUEBA' }),
  tarjetaDe({ tipo: 'agencia', nombre: 'Agencia Pampa' }), tarjetaDe({ tipo: 'agencia', nombre: ' agencia pampa' }),
  tarjetaDe({ tipo: 'tienda', nombre: 'Fer' }), tarjetaDe({ tipo: 'fuera', nombre: 'Estudio X', carga: 'Fer' }),
]
const pestanasDeVarias = pestanasDeTableros(variasAgencias, agencias)
igual('cada agencia en su pestaña, por su nombre', pestanasDeVarias.map(p => `${p.nombre}:${p.cuantas}`),
  ['Publicis:1', 'Another Monday:0', 'Diseñadores:0', 'Agencia de prueba:1', 'Agencia Pampa:2', 'Otras:2'])
ok('la de la agencia de prueba va en su pestaña', enLaPestana(variasAgencias[1], 'Agencia de prueba', pestanasDeVarias))
ok('y no en Otras', !enLaPestana(variasAgencias[1], OTRAS, pestanasDeVarias))
ok('una agencia que no está en la lista también tiene la suya', enLaPestana(variasAgencias[3], 'Agencia Pampa', pestanasDeVarias))
ok('lo de Tienda va en Otras', enLaPestana(variasAgencias[4], OTRAS, pestanasDeVarias))
ok('lo de una agencia de afuera, también', enLaPestana(variasAgencias[5], OTRAS, pestanasDeVarias))
igual('sin tarjetas igual está cada agencia de la lista', pestanasDeTableros([], agencias).map(p => p.nombre), agencias)

// Pasar una tarjeta a otra agencia (26/11/2026, H-018): el valor del selector
// y lo que se le manda al servidor.
igual('la de una agencia, escrita como en la lista', quienDeLaTarjeta({ tipo: 'agencia', nombre: 'PUBLICIS' }, null, agencias), 'agencia:Publicis')
igual('una agencia que no está en la lista, con su nombre', quienDeLaTarjeta({ tipo: 'agencia', nombre: 'Agencia Pampa' }, null, agencias), 'agencia:Agencia Pampa')
igual('aunque la tenga alguien de la agencia, es de la agencia', quienDeLaTarjeta({ tipo: 'agencia', nombre: 'Publicis' }, 7, agencias), 'agencia:Publicis')
igual('la de alguien de Tienda', quienDeLaTarjeta({ tipo: 'tienda', nombre: 'Fer' }, 12, agencias), 'persona:12')
igual('la de una agencia de afuera', quienDeLaTarjeta({ tipo: 'fuera', nombre: 'Estudio X' }, 12, agencias), 'fuera')
igual('de Publicis a la agencia de prueba: a la agencia entera',
  cambioDeQuien('agencia:Publicis', 'agencia:Agencia de prueba'), { agencia: 'Agencia de prueba' })
igual('de alguien de Tienda a una agencia', cambioDeQuien('persona:12', 'agencia:Publicis'), { agencia: 'Publicis' })
igual('de una agencia a alguien de Tienda', cambioDeQuien('agencia:Publicis', 'persona:12'), { asignadoA: 12 })
igual('la misma agencia escrita distinto no es un cambio', cambioDeQuien('agencia:Publicis', 'agencia:publicis '), null)
igual('la misma persona tampoco', cambioDeQuien('persona:12', 'persona:12'), null)
igual('lo de afuera, sin tocar, tampoco', cambioDeQuien('fuera', 'fuera'), null)

// La push (17/11/2026): título, link de destino y fecha y hora, leída como en el servidor.
const push: TipoDeTarea = {
  clave: 'push', nombre: 'Push', opciones: [], otras: false, medida: null, bajada: null, pieza: 'otro',
  campos: [
    { clave: 'titulo', nombre: 'Título de la push', tipo: 'texto', largo: 120 },
    { clave: 'link', nombre: 'Link de destino', tipo: 'link' },
    { clave: 'envio', nombre: 'Fecha y hora de envío', tipo: 'fechaHora' },
  ],
}
igual('la push se lee con la fecha en criollo', descripcionDelPedido(push, [], {
  titulo: 'Llegó el Ciberlunes', link: 'https://www.tiendainglesa.com.uy/ciber', envio: '2026-11-20T18:30',
}), 'Título de la push: Llegó el Ciberlunes\nLink de destino: https://www.tiendainglesa.com.uy/ciber\nFecha y hora de envío: 20/11/2026 18:30')
ok('un link con https vale', linkValido(' https://tiendainglesa.com.uy/x '))
ok('sin http no vale', !linkValido('tiendainglesa.com.uy'))
ok('javascript: no vale', !linkValido('javascript:alert(1)'))

// Lo que se pidió, como lista (18/11/2026): cada opción con su medida y los datos aparte.
const banners: TipoDeTarea = {
  clave: 'banner', nombre: 'Banners', otras: true, medida: null, bajada: null, pieza: 'banner',
  opciones: [{ nombre: 'Header', medida: 'web 1920×416 · mobile 640×260' }, { nombre: 'Carrito', medida: 'web 368×140' }],
  campos: [{ clave: 'cta', nombre: 'CTA', tipo: 'texto', largo: 60 }],
}
igual('cada opción con su medida', pedidoEnLista(banners, ['Header', 'Carrito', 'A mano'], { cta: 'Ver más' }), {
  tipo: 'Banners',
  items: [
    { nombre: 'Header', medida: 'web 1920×416 · mobile 640×260' },
    { nombre: 'Carrito', medida: 'web 368×140' },
    { nombre: 'A mano', medida: null },
  ],
  datos: [{ nombre: 'CTA', valor: 'Ver más' }],
})
igual('sin tipo, no hay lista', pedidoEnLista(null, ['Header'], {}), null)
igual('sin nada tildado ni datos, tampoco', pedidoEnLista(banners, [], {}), null)
igual('la push: solo datos', pedidoEnLista(push, [], { titulo: 'Hola' })?.datos, [{ nombre: 'Título de la push', valor: 'Hola' }])
const pedidoBanners = descripcionDelPedido(banners, ['Header'], { cta: 'Ver más' })
igual('el detalle sin el pedido repetido', detalleSinPedido(`${pedidoBanners}\nAdaptar kv a medidas`, pedidoBanners), 'Adaptar kv a medidas')
igual('si es solo el pedido, nada', detalleSinPedido(pedidoBanners, pedidoBanners), '')
igual('si no empieza con el pedido, entero', detalleSinPedido('Otra cosa', pedidoBanners), 'Otra cosa')
igual('sin pedido, entero', detalleSinPedido(' Algo ', null), 'Algo')

// Sin el catálogo (03/12/2026): lo pedido leído del texto del servidor, con
// las piezas aparte y «CTA: Ver ofertas» en los datos, no como otra pieza.
const opcionesBanners = ['Header', 'Carrito', 'A mano']
igual('del texto sale lo mismo que con el catálogo',
  pedidoDesdeTexto(descripcionDelPedido(banners, opcionesBanners, { cta: 'Ver más' }), opcionesBanners),
  pedidoEnLista(banners, opcionesBanners, { cta: 'Ver más' }))
igual('una opción con paréntesis en el nombre y la medida después',
  pedidoDesdeTexto('Banners: Slider fila (normal) (web 1920×200 · mobile 640×200), Triples (web 600×300)\nCTA: Ver ofertas',
    ['Slider fila (normal)', 'Triples']),
  { tipo: 'Banners', items: [{ nombre: 'Slider fila (normal)', medida: 'web 1920×200 · mobile 640×200' }, { nombre: 'Triples', medida: 'web 600×300' }],
    datos: [{ nombre: 'CTA', valor: 'Ver ofertas' }] })
igual('una opción con coma en el nombre',
  pedidoDesdeTexto('Cartelería: Cocardas, dobles (10×10 cm), Cenefas', ['Cocardas, dobles', 'Cenefas'])?.items,
  [{ nombre: 'Cocardas, dobles', medida: '10×10 cm' }, { nombre: 'Cenefas', medida: null }])
igual('sin opciones tildadas (la push), todo son datos',
  pedidoDesdeTexto('Título de la push: Hola\nLink de destino: https://x.uy', []),
  { tipo: '', items: [], datos: [{ nombre: 'Título de la push', valor: 'Hola' }, { nombre: 'Link de destino', valor: 'https://x.uy' }] })
igual('si el primer renglón no son las opciones, no se adivina',
  pedidoDesdeTexto('Banners: Otra cosa\nCTA: Ver más', ['Header']),
  { tipo: '', items: [], datos: [{ nombre: 'Banners', valor: 'Otra cosa' }, { nombre: 'CTA', valor: 'Ver más' }] })
igual('sin texto, nada', [pedidoDesdeTexto(null, ['Header']), pedidoDesdeTexto('  \n ', [])], [null, null])

// Las decisiones, para leer (19/11/2026: se sacó «Aprobado con cambios»; una
// ronda vieja que la trae se lee como aprobada, que es lo que fue).
igual('cómo se lee cada decisión', [etiquetaDecision('aprobada'), etiquetaDecision('cambios'), etiquetaDecision('aprobada-con-cambios')],
  ['Aprobó', 'Pidió cambios', 'Aprobó'])
// «Avanzar» (Ivan, 25/11/2026): el OK a una ronda, la agencia sigue con lo que falta.
igual('cómo se lee el OK', etiquetaDecision('avanzar'), 'Dio el OK para avanzar')
const conElOk: ResumenEntrega = { ...enRevision, momento: 'produccion', ronda: 1, aprobadorDeTurno: null }
igual('con el OK: le toca a la agencia y ya hubo una ronda', [conOk(conElOk), conOk(devuelta), conOk(enRevision)], [true, false, false])
const aLaAgencia = proximoPaso(conElOk, null, 3, nombreDe, false, { entregoYo: true })
igual('a la agencia se le dice que le dieron el OK', [aLaAgencia.texto, aLaAgencia.accion],
  ['Te dieron el OK: mandá lo que falta', 'entregar'])
igual('al equipo, que le toca a la agencia lo que falta',
  proximoPaso(conElOk, null, 7, nombreDe, false, { hace: { tipo: 'agencia', nombre: 'Publicis' } }).texto,
  'Le toca a Publicis: mandar lo que falta')
igual('la fase dice que tuvo el OK', estadoDeFase(conElOk.fases[0], conElOk).texto, 'Con el OK · falta lo demás')
// El botón grande al revisar: Avanzar, salvo que ya estén todas las piezas.
igual('faltan piezas: Avanzar', botonGrandeAlRevisar(4, 1, ['Header (mobile)']), 'avanzar')
igual('no se sabe (el pedido no tiene piezas): Avanzar', botonGrandeAlRevisar(0, 2, undefined), 'avanzar')
igual('solo un link: Avanzar', botonGrandeAlRevisar(4, 0, undefined), 'avanzar')
igual('vino todo: Aprobar y terminar', botonGrandeAlRevisar(4, 4, []), 'terminar')
// H-035 (25/11/2026): «Ya están todas las piezas del pedido» con el carrito
// sin venir. La lista vacía es solo lo medido; sin medir (null o sin mandar)
// no se sabe, aunque las imágenes alcancen.
igual('una imagen para dos piezas: Avanzar', botonGrandeAlRevisar(2, 1, []), 'avanzar')
igual('diez piezas y las cuatro imágenes que entran (lo demás en el ZIP, medido): Aprobar y terminar',
  botonGrandeAlRevisar(10, 4, [], 4), 'terminar')
igual('un ZIP con el folleto en PDF (sin medir: el servidor llena la versión con sus páginas): Avanzar',
  [botonGrandeAlRevisar(3, 4, null, 4), botonGrandeAlRevisar(3, 4, undefined, 4)], ['avanzar', 'avanzar'])
// H-036 (25/11/2026): con todas las piezas, «¿Falta algo? Avanzar» le decía
// a la agencia «entregá lo que falta» y no faltaba nada. Ahí, hay que decir
// qué falta (backend/tests/test_tablero_agencia.py, los mismos casos).
igual('avanzar con todo y sin decir qué falta: se frena',
  [avanzarSinDecirQueFalta('terminar', ''), avanzarSinDecirQueFalta('terminar', '  \n ')], [true, true])
igual('diciendo qué falta, sí', avanzarSinDecirQueFalta('terminar', 'Falta el PDF con las medidas'), false)
igual('si falta algo (o no se sabe), Avanzar anda sin escribir nada', avanzarSinDecirQueFalta('avanzar', ''), false)
igual('aprobar termina solo si es lo último', [textoDeAprobar(true, 0), textoDeAprobar(false, 0), textoDeAprobar(true, 1)],
  ['Aprobar y terminar', 'Aprobar', 'Aprobar'])
// H-135 (01/12/2026): una ronda que es solo un link se aprobaba sin que nadie
// la abriera. Ahora pregunta, salvo que se haya abierto desde la revisión.
igual('solo un link, sin abrir: aprobar pregunta', preguntarSinAbrir('aprobada', 0, 'https://we.tl/abc', false), true)
igual('solo un link, sin abrir: avanzar también pregunta', preguntarSinAbrir('avanzar', 0, 'https://we.tl/abc', false), true)
igual('solo un link, ya abierto: no pregunta', preguntarSinAbrir('aprobada', 0, 'https://we.tl/abc', true), false)
igual('pedir cambios no pregunta', preguntarSinAbrir('cambios', 0, 'https://we.tl/abc', false), false)
igual('con imágenes no pregunta (se ven en la pantalla)', preguntarSinAbrir('aprobada', 2, 'https://we.tl/abc', false), false)
igual('sin link ni imágenes no hay qué abrir', preguntarSinAbrir('aprobada', 0, '  ', false), false)

// H-131 (01/12/2026): dos pedidos de la misma acción salían con el mismo nombre.
const tipoBanners = { nombre: 'Banners' }
igual('con lo tildado en el nombre', nombreDeTarjeta('Navidad semana 1', tipoBanners, ['Cocardas', 'Dobles']),
  'Navidad semana 1 - Banners: Cocardas y Dobles')
igual('con muchas, las dos primeras y cuántas más', nombreDeTarjeta('Navidad', tipoBanners, ['Header', 'Carrito', 'Checkout']),
  'Navidad - Banners: Header, Carrito y 1 más')
igual('sin nada tildado, como siempre', nombreDeTarjeta('Navidad', tipoBanners, []), 'Navidad - Banners')

// H-023 (25/11/2026): «¿Ya está todo? Aprobar y terminar» aprobaba sin
// preguntar con «Falta 1 pieza del pedido» al lado. Ahora pregunta, y dice cuáles.
igual('aprobar con una pieza que falta: pregunta', faltanAlAprobar('aprobada', ['Carrito']),
  { count: 1, piezas: 'Carrito', otras: 0 })
const diezQueFaltan = ['Carrito', 'Checkout', 'Cocardas', 'Header (mobile)', 'Dobles (web)', 'Dobles (mobile)', 'Quíntuples',
  'Séxtuples', 'Séptuples', 'Óctuples']
igual('con muchas, las primeras tres y cuántas más («…, Cocardas y 7 más»)', faltanAlAprobar('aprobada', diezQueFaltan),
  { count: 10, piezas: 'Carrito, Checkout, Cocardas', otras: 7 })
igual('con cuatro, las cuatro: «y 1 más» ocupa lo mismo que nombrarla', faltanAlAprobar('aprobada', diezQueFaltan.slice(0, 4)),
  { count: 4, piezas: 'Carrito, Checkout, Cocardas, Header (mobile)', otras: 0 })
igual('sin piezas que falten (o sin medir): no pregunta',
  [faltanAlAprobar('aprobada', []), faltanAlAprobar('aprobada', null), faltanAlAprobar('aprobada', undefined)], [null, null, null])
igual('avanzar y pedir cambios no preguntan', [faltanAlAprobar('avanzar', ['Carrito']), faltanAlAprobar('cambios', ['Carrito'])],
  [null, null])
// El día de cada ronda, en el renglón cerrado.
igual('el día de una ronda', [fechaDia(null), fechaDia('x'), fechaDia('2026-11-19T12:00:00')], ['', '', '19/11'])

// Sin números (Ivan, 25-26/11/2026: "eliminar «entrega 1, entrega 2, entrega
// 3…»"). La ronda sigue por dentro; a la gente se le dice qué y cuándo.
console.log('sin números')
const publicis = { tipo: 'agencia' as const, nombre: 'Publicis' }
const nueva: ResumenEntrega = { ...enRevision, momento: 'produccion', ronda: 0, aprobadorDeTurno: null }
const conCambios: ResumenEntrega = { ...enRevision, momento: 'cambios', ronda: 2, aprobadorDeTurno: null }
const pasos = [
  proximoPaso(nueva, null, 3, nombreDe, false, { entregoYo: true, hace: publicis }).texto,
  proximoPaso(nueva, null, 7, nombreDe, false, { hace: publicis }).texto,
  proximoPaso(conCambios, null, 3, nombreDe, false, { entregoYo: true, hace: publicis }).texto,
  proximoPaso(conCambios, null, 7, nombreDe, false, { hace: publicis }).texto,
  proximoPaso(enRevision, null, 7, nombreDe, true, { hace: publicis }).texto,
  proximoPaso(enRevision, null, 8, nombreDe, false, { hace: publicis }).texto,
  proximoPaso({ ...enRevision, aprobadorDeTurno: null }, null, 8, nombreDe, false, { hace: publicis }).texto,
  proximoPaso(enRevision, 12, 7, nombreDe, true, { hace: { tipo: 'tienda', nombre: 'Nao' } }).texto,
  proximoPaso(nueva, null, 7, nombreDe, false).texto,
  proximoPaso(enRevision, null, 3, nombreDe, false, { entregoYo: true, hace: publicis }).texto,
]
igual('cada paso, dicho sin números', pasos, [
  'Te toca: mandar a aprobar',
  'Le toca a Publicis: mandar a aprobar',
  'Te toca: corregir y volver a mandar',
  'Le toca a Publicis: corregir y volver a mandar',
  'Te toca: revisar lo que mandó Publicis',
  'Le toca a Lucía: revisar lo que mandó Publicis',
  'Falta quién revise lo que mandó Publicis',
  'Te toca: revisar lo que mandó Nao',
  'Falta asignar quién la hace: mandar a aprobar',
  'Le toca a Lucía: revisar lo que mandaste',
])
ok('ningún paso habla de versiones, rondas ni «Entrega N»', pasos.every(p => !/versi|ronda|entrega \d|entregar/i.test(p)), pasos.join(' | '))
ok('la fase de estado tampoco', [nueva, conCambios, enRevision, conElOk].every(r => !/versi|ronda|\d/.test(estadoDeFase(r.fases[0], r).texto)))
igual('aprobada a la primera, o aprobada', [
  estadoDeFase({ id: 'f', nombre: 'Boceto', estado: 'aprobada', rondas: 1 }, aprobada).texto,
  estadoDeFase({ id: 'f', nombre: 'Boceto', estado: 'aprobada', rondas: 3 }, aprobada).texto,
], ['Aprobada a la primera', 'Aprobada'])

// Las fases que arma la plataforma no se nombran; las armadas a mano, sí.
igual('qué fases son de la plataforma', [
  'Entrega', 'Entrega 2', '  entrega   10 ', 'Pedido', 'Reabierta el 26/11', 'Reabierta el 3/1',
  'Boceto', 'Arte final', 'Entrega final', 'Pedido especial',
].map(nombre => esFaseAutomatica({ nombre })), [true, true, true, true, true, true, false, false, false, false])
igual('manda lo que dice el servidor', [
  esFaseAutomatica({ nombre: 'Entrega', automatica: false }), esFaseAutomatica({ nombre: 'Boceto', automatica: true }),
], [false, true])
const f = (nombre: string) => ({ nombre })
igual('las fases se nombran con dos o más armadas a mano', [
  seNombranLasFases([f('Entrega')]), seNombranLasFases([f('Entrega'), f('Entrega 2')]), seNombranLasFases([f('Boceto')]),
  seNombranLasFases([f('Boceto'), f('Arte final')]), seNombranLasFases([f('Boceto'), f('Arte final'), f('Reabierta el 26/11')]),
], [false, false, false, true, true])
igual('el nombre de una fase, solo si se nombra', [
  nombreDeFase(f('Arte final'), [f('Boceto'), f('Arte final')]),
  nombreDeFase(f('Reabierta el 26/11'), [f('Boceto'), f('Arte final'), f('Reabierta el 26/11')]),
  nombreDeFase(f('Arte final'), [f('Arte final')]), nombreDeFase(null, []),
], ['Arte final', null, null, null])
const porFases: ResumenEntrega = {
  ...enRevision, faseActual: 'fa-2',
  fases: [
    { id: 'fa-1', nombre: 'Boceto', estado: 'aprobada', rondas: 1 },
    { id: 'fa-2', nombre: 'Arte final', estado: 'en-curso', rondas: 1 },
  ],
}
igual('con fases armadas a mano, el paso dice cuál', proximoPaso(porFases, null, 7, nombreDe, true, { hace: publicis }).texto,
  'Te toca: revisar lo que mandó Publicis (Arte final)')
const reabiertaConFases: ResumenEntrega = {
  ...porFases, momento: 'produccion', ronda: 0, faseActual: 'fa-3', aprobadorDeTurno: null,
  fases: [
    ...porFases.fases.map(x => ({ ...x, estado: 'aprobada' as const })),
    { id: 'fa-3', nombre: 'Reabierta el 26/11', estado: 'en-curso', rondas: 0, motivo: 'Cambió el precio', automatica: true },
  ],
}
igual('reabierta: la fase de la reapertura no se nombra', proximoPaso(reabiertaConFases, null, 3, nombreDe, false, { entregoYo: true }).texto,
  'Te toca: mandar a aprobar')

// Cada envío por su fecha, en la hora de Uruguay (como el servidor).
igual('la fecha de un envío', [
  fechaDelEnvio('2026-11-26T17:32:00Z'), fechaDelEnvio('2026-11-27T02:30:00+00:00'), fechaDelEnvio(null), fechaDelEnvio('x'),
], ['26/11, 14:32', '26/11, 23:30', '', ''])
igual('el día de un envío', [diaDelEnvio('2026-11-26T17:32:00Z'), diaDelEnvio('2026-12-01T02:59:00Z'), diaDelEnvio(undefined)],
  ['26/11', '30/11', ''])

const version = (id: string, faseId: string, ronda: number, fecha: string | null): Version => ({
  id, faseId, ronda, estado: 'aprobada', subidaPor: 3, fecha, decididaEl: null, comentario: null, link: null,
  corregidas: [], imagenes: [], decisiones: [], marcas: [],
})
const fase = (id: string, orden: number, nombre: string, versiones: Version[], extra: Partial<FaseDetalle> = {}): FaseDetalle => ({
  id, orden, nombre, estado: 'aprobada', aprobadaEl: null, versiones, ...extra,
})
const historia: FaseDetalle[] = [
  fase('fa-1', 1, 'Entrega', [version('v1', 'fa-1', 1, '2026-11-20T13:00:00Z'), version('v2', 'fa-1', 2, '2026-11-21T13:00:00Z')]),
  fase('fa-2', 2, 'Entrega 2', [version('v3', 'fa-2', 1, '2026-11-25T13:00:00Z'), version('v4', 'fa-2', 2, null)],
    { motivo: 'Cambió el precio', abiertaPor: 7 }),
  fase('fa-3', 3, 'Reabierta el 26/11', [], { motivo: '  Otro cambio ', abiertaEl: '2026-11-26T22:10:00Z', estado: 'en-curso' }),
]
igual('lo que mandaron, del más nuevo al más viejo, de todas las fases', enviosPorFecha(historia).map(e => e.version.id),
  ['v3', 'v2', 'v1', 'v4'])
igual('las reaperturas, en orden, con su día (de antes: sin día)', reaperturas(historia, 'fa-3'), [
  { faseId: 'fa-2', dia: null, motivo: 'Cambió el precio', abiertaPor: 7, actual: false },
  { faseId: 'fa-3', dia: '26/11', motivo: 'Otro cambio', abiertaPor: null, actual: true },
])
igual('un servidor de antes no manda el día: sale del nombre', reaperturas([
  fase('fa-9', 4, 'Reabierta el 3/1', [], { motivo: 'Algo' }),
], null).map(r => [r.dia, r.actual]), [['03/01', false]])

console.log('\nel color de cada tablero (06/12/2026)')
igual('Publicis tiene su color, se escriba como se escriba', temaDelTablero('Publicis').fondo, temaDelTablero('  publicis ').fondo)
ok('las tres de siempre tienen colores distintos', new Set(['Publicis', 'Another Monday', 'Diseñadores'].map(n => temaDelTablero(n).fondo)).size === 3)
ok('Diseñadores con o sin tilde es el mismo tablero', temaDelTablero('Diseñadores').fondo === temaDelTablero('Disenadores').fondo)
ok('otra agencia no repite el color de las tres', !['Publicis', 'Another Monday', 'Diseñadores'].map(n => temaDelTablero(n).fondo).includes(temaDelTablero('Agencia de prueba').fondo))
igual('la misma agencia, siempre el mismo color', temaDelTablero('Agencia de prueba').fondo, temaDelTablero('agencia  de prueba').fondo)
ok('«Otras» va en gris', temaDelTablero(OTRAS).fondo.includes('slate'))
ok('sin nombre también', temaDelTablero(null).fondo.includes('slate'))

console.log('\nla insignia del turno y el botón destacado al esperar (H-154 y H-158, 15/12/2026)')
igual('la agencia mandó y espera la revisión: le toca al equipo', etiquetaDelTurno('otro', 'revision', true), 'leTocaAlEquipo')
igual('le toca a quien mira: te toca', etiquetaDelTurno('vos', 'revision', false), 'teToca')
igual('le toca a quien la entrega: te toca', etiquetaDelTurno('vos', 'cambios', true), 'teToca')
igual('el equipo mira y le toca a la agencia: en espera', etiquetaDelTurno('otro', 'cambios', false), 'enEspera')
igual('el equipo mira una en revisión de otra persona: en espera', etiquetaDelTurno('otro', 'revision', false), 'enEspera')
igual('aprobada: finalizada', etiquetaDelTurno('nadie', 'aprobada', true), 'finalizada')
igual('sin quien la haga: sin asignar', etiquetaDelTurno('nadie', 'produccion', false), 'sinAsignar')
igual('al envío le faltaron piezas: Sumar archivos destacado', botonDestacadoAlEsperar(['Banner 300x250']), 'sumar')
igual('no faltó ninguna: ninguno destacado', botonDestacadoAlEsperar([]), null)
igual('no se midió: ninguno destacado', botonDestacadoAlEsperar(null), null)

console.log('El menú «Mover», de qué lado se abre (H-092)')
{
  const tablero = { left: 100, right: 1300 }
  igual('en la segunda columna entra pegado a la derecha del botón',
    ladoDelMenu({ left: 480, right: 520 }, 224, tablero), 'derecha')
  igual('en «Ingresado» se saldría del tablero por la izquierda: se abre hacia la derecha',
    ladoDelMenu({ left: 260, right: 300 }, 224, tablero), 'izquierda')
  igual('justo en el borde: entra', ladoDelMenu({ left: 284, right: 324 }, 224, tablero), 'derecha')
  igual('si no entra de ningún lado, donde se corta menos',
    ladoDelMenu({ left: 150, right: 190 }, 224, { left: 100, right: 300 }), 'izquierda')
  igual('…y si a la derecha se corta más, pegado a la derecha del botón',
    ladoDelMenu({ left: 240, right: 280 }, 224, { left: 100, right: 300 }), 'derecha')
}

console.log('Una tarjeta movida a mano (H-093)')
igual('a «Esperando feedback» sin haber mandado nada: lo dice',
  avisoDeColumnaAMano('esperando', 'produccion'), 'La movieron a mano: todavía no mandaron nada para revisar')
igual('a «Esperando feedback» después de pedir cambios: todavía no volvieron a mandar',
  avisoDeColumnaAMano('esperando', 'cambios'), 'La movieron a mano: todavía no volvieron a mandar los cambios')
igual('a «En proceso» con un envío esperando: lo dice',
  avisoDeColumnaAMano('en-proceso', 'revision'), 'La movieron a mano: hay un envío esperando revisión')
igual('a «Ingresado» con un envío esperando: también', avisoDeColumnaAMano('ingresado', 'revision'),
  'La movieron a mano: hay un envío esperando revisión')
igual('cada una en la columna de su momento: nada que aclarar', [
  avisoDeColumnaAMano('esperando', 'revision'), avisoDeColumnaAMano('en-proceso', 'cambios'),
  avisoDeColumnaAMano('ingresado', 'produccion'), avisoDeColumnaAMano('en-proceso', 'produccion'),
  avisoDeColumnaAMano('finalizado', 'aprobada'), avisoDeColumnaAMano('archivado', 'produccion'),
  avisoDeColumnaAMano(undefined, 'revision'),
], [null, null, null, null, null, null, null])

console.log('Quién decidió cada envío (H-113)')
{
  const decision = (
    aprobador: number | null, d: Version['decisiones'][number]['decision'], orden: number, fecha: string,
    decididoPor: number | null = aprobador,
  ) => ({ aprobador, decididoPor, orden, decision: d, comentario: null, fecha })
  const aprobada = { ...version('v1', 'f1', 1, null), decisiones: [
    decision(5, 'aprobada', 1, '2026-11-26T05:15:00Z'), decision(4, 'aprobada', 0, '2026-11-26T05:10:00Z'),
  ] }
  igual('aprobada por la cadena: los dos, en el orden de la cadena, y la fecha de la última',
    quienesDecidieron(aprobada), { personas: [4, 5], fecha: '2026-11-26T05:15:00Z' })
  igual('con cambios: solo quien los pidió (no quien aprobó antes en la cadena)', quienesDecidieron({
    ...version('v2', 'f1', 2, null), estado: 'cambios',
    decisiones: [decision(4, 'aprobada', 0, '2026-11-26T05:10:00Z'), decision(5, 'cambios', 1, '2026-11-26T05:20:00Z')],
  }), { personas: [5], fecha: '2026-11-26T05:20:00Z' })
  igual('decidió otra persona como respaldo: esa persona', quienesDecidieron({
    ...version('v3', 'f1', 3, null), decisiones: [decision(4, 'aprobada', 0, '2026-11-26T05:10:00Z', 9)],
  }), { personas: [9], fecha: '2026-11-26T05:10:00Z' })
  igual('el «aprobada con cambios» de antes del 19/11 cuenta como aprobada', quienesDecidieron({
    ...version('v4', 'f1', 4, null), decisiones: [decision(4, 'aprobada-con-cambios', 0, '2026-11-18T05:10:00Z')],
  })?.personas, [4])
  igual('el OK para avanzar: quien lo dio', quienesDecidieron({
    ...version('v5', 'f1', 5, null), estado: 'avanzar', decisiones: [decision(6, 'avanzar', 0, '2026-11-26T06:00:00Z')],
  })?.personas, [6])
  igual('en revisión, reemplazado o sin decisiones (datos viejos): nada', [
    quienesDecidieron({ ...version('v6', 'f1', 6, null), estado: 'revision' }),
    quienesDecidieron({ ...version('v7', 'f1', 7, null), estado: 'reemplazada' }),
    quienesDecidieron(version('v8', 'f1', 8, null)),
  ], [null, null, null])
}

console.log('El aviso al pedir cambios (H-097)')
igual('con una marca', textoAlPedirCambios(1, 'Agencia de prueba'), 'Listo: volvió a Agencia de prueba con tu marca.')
igual('con varias', textoAlPedirCambios(3, 'Agencia de prueba'), 'Listo: volvió a Agencia de prueba con tus 3 marcas.')
igual('solo con un comentario: no dice «tus marcas»', textoAlPedirCambios(0, 'Agencia de prueba'),
  'Listo: volvió a Agencia de prueba con tu comentario.')
igual('la hace alguien de Tienda: su nombre', textoAlPedirCambios(1, 'Lucía'), 'Listo: volvió a Lucía con tu marca.')
igual('sin saber quién la hace', textoAlPedirCambios(0, null), 'Listo: volvió a quien la hace con tu comentario.')

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
