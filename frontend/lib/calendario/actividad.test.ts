/**
 * «Comentarios y actividad» de la tarjeta (lib/calendario/actividad.ts) y con
 * qué se puede comparar un envío (enviosParaComparar, en entregas.ts).
 *
 *     npm run test:calendario
 */
import { actividadDeLaTarjeta, inicialesDe, loQueTePidieronCambiar } from './actividad'
import { enviosParaComparar, type DetalleEntregas, type FaseDetalle, type Marca, type MomentoEntrega, type Version } from './entregas'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

function version(id: string, ronda: number, fecha: string | null, extra: Partial<Version> = {}): Version {
  return {
    id, faseId: 'f1', ronda, estado: 'cambios', subidaPor: 7, fecha, decididaEl: null, comentario: null, link: null,
    corregidas: [], imagenes: [{ id: `${id}-i1`, orden: 0, purgada: false }], decisiones: [], marcas: [], ...extra,
  }
}
function fase(id: string, orden: number, versiones: Version[], extra: Partial<FaseDetalle> = {}): FaseDetalle {
  return { id, orden, nombre: 'Pedido', estado: 'en-curso', aprobadaEl: null, versiones, ...extra }
}

console.log('Comentarios y actividad')
{
  const v1 = version('v1', 1, '2026-11-25T13:00:00Z', {
    comentario: '  Te paso el key visual  ',
    decisiones: [{
      aprobador: 3, decididoPor: 3, orden: 0, decision: 'cambios', comentario: 'El precio va más grande',
      notaInterna: 'comercial no confirmó', fecha: '2026-11-25T15:00:00Z',
    }],
    marcas: [
      { id: 'm1', numero: 1, imagenId: 'v1-i1', x: 0.1, y: 0.1, texto: 'Más grande', autor: 3, corregida: false, corregidaEn: null },
      { id: 'm2', numero: 2, imagenId: 'v1-i1', x: 0.2, y: 0.2, texto: 'Otro producto', autor: 3, corregida: false, corregidaEn: null },
    ],
  })
  const v2 = version('v2', 2, '2026-11-26T12:00:00Z', {
    estado: 'revision', imagenes: [{ id: 'v2-a', orden: 0, purgada: false }, { id: 'v2-b', orden: 1, purgada: true }],
  })
  const a = actividadDeLaTarjeta([fase('f1', 0, [v1, v2])], [
    { id: 'c1', autor: 7, autorNombre: 'Pedro Publicis', texto: 'Ahí va', fecha: '2026-11-26T12:05:00Z', mio: false },
    { id: 'c2', autor: 3, autorNombre: 'Lucía Pérez', texto: '¿Y el legal?', fecha: '2026-11-25T14:00:00Z', mio: true },
  ])
  igual('del más nuevo al más viejo, comentarios y envíos mezclados',
    a.map(x => x.clave), ['comentario-c1', 'envio-v2', 'decision-v1-0', 'comentario-c2', 'envio-v1'])
  const envio = a.find(x => x.clave === 'envio-v2')
  igual('el envío trae sus imágenes guardadas (no las vencidas) y cuántas vinieron',
    envio && envio.tipo === 'envio' ? [envio.imagenes, envio.cuantas] : null, [['v2-a'], 2])
  const primero = a.find(x => x.clave === 'envio-v1')
  igual('la nota del envío, sin espacios de más', primero && primero.tipo === 'envio' ? primero.nota : null, 'Te paso el key visual')
  const decision = a.find(x => x.tipo === 'decision')
  igual('pedir cambios: quién, el comentario y sus marcas',
    decision && decision.tipo === 'decision' ? [decision.quien, decision.decision, decision.comentario, decision.marcas] : null,
    [3, 'cambios', 'El precio va más grande', 2])
  igual('la nota interna no va nunca en la actividad', JSON.stringify(a).includes('comercial'), false)
  // 01/12/2026: un servidor de antes no manda a qué responde, a quién
  // menciona ni lo adjuntado; la actividad los trae vacíos.
  const c1 = a.find(x => x.clave === 'comentario-c1')
  igual('un comentario de antes: sin respuesta, menciones ni archivos',
    c1 && c1.tipo === 'comentario' ? [c1.id, c1.respuestaA, c1.menciones, c1.adjuntos] : null, ['c1', null, [], []])
}
{
  // Responder, mencionar y adjuntar (01/12/2026): pasan tal cual.
  const a = actividadDeLaTarjeta([], [{
    id: 'c2', autor: 7, autorNombre: 'Pedro Publicis', texto: '@Lucía Pérez va con precio', fecha: '2026-12-01T12:00:00Z',
    mio: false, respuestaA: 'c1', menciones: [3], adjuntos: [{ id: 'ad-1', nombre: 'foto.jpg', tipo: 'image/jpeg', tamano: 1000 }],
  }])
  const c = a[0]
  igual('a qué responde, a quién menciona y lo adjuntado',
    c.tipo === 'comentario' ? [c.respuestaA, c.menciones, c.adjuntos.map(x => x.nombre)] : null, ['c1', [3], ['foto.jpg']])
}
{
  // La misma fecha: la decisión (que pasó después) va arriba del envío.
  const v = version('v1', 1, '2026-11-26T12:00:00Z', {
    estado: 'aprobada',
    decisiones: [{ aprobador: 3, decididoPor: 9, orden: 0, decision: 'aprobada-con-cambios', comentario: null, fecha: '2026-11-26T12:00:00Z' }],
  })
  const a = actividadDeLaTarjeta([fase('f1', 0, [v])])
  igual('misma fecha: la decisión arriba del envío', a.map(x => x.clave), ['decision-v1-0', 'envio-v1'])
  const d = a[0]
  igual('«aprobada con cambios» (de antes del 19/11) se lee como aprobada; decide el respaldo',
    d.tipo === 'decision' ? [d.decision, d.quien, d.marcas] : null, ['aprobada', 9, 0])
}
{
  // Marcas viejas sin autor: cuentan todas las del envío.
  const v = version('v1', 1, '2026-11-26T12:00:00Z', {
    decisiones: [{ aprobador: 3, decididoPor: null, orden: 0, decision: 'cambios', comentario: null, fecha: '2026-11-26T13:00:00Z' }],
    marcas: [{ id: 'm1', numero: 1, imagenId: 'v1-i1', x: 0.1, y: 0.1, texto: 'x', autor: null, corregida: false, corregidaEn: null }],
  })
  const d = actividadDeLaTarjeta([fase('f1', 0, [v])])[0]
  igual('marcas sin autor (datos viejos): todas las del envío', d.tipo === 'decision' ? [d.quien, d.marcas] : null, [3, 1])
}
{
  // Reabierta después de aprobada: va con su fecha y su motivo; sin fecha, al final.
  const v1 = version('v1', 1, '2026-11-20T12:00:00Z', { estado: 'aprobada' })
  const v2 = version('v2', 1, '2026-11-26T12:00:00Z', { faseId: 'f2', estado: 'revision' })
  const a = actividadDeLaTarjeta([
    fase('f2', 1, [v2], { motivo: ' Cambió el precio: 2x1 ', abiertaPor: 3, abiertaEl: '2026-11-25T10:00:00Z' }),
    fase('f1', 0, [v1]),
  ])
  igual('la reapertura, entre lo que pasó antes y después', a.map(x => x.clave), ['envio-v2', 'reabierta-f2', 'envio-v1'])
  igual('su motivo, sin espacios de más', a[1].tipo === 'reapertura' ? [a[1].motivo, a[1].quien] : null, ['Cambió el precio: 2x1', 3])
  const sinFecha = actividadDeLaTarjeta([fase('f2', 1, [v2], { motivo: 'Otro cambio', abiertaPor: 3 }), fase('f1', 0, [v1])])
  igual('una reapertura sin fecha (servidor de antes) va al final', sinFecha.map(x => x.clave), ['envio-v2', 'envio-v1', 'reabierta-f2'])
}
igual('sin nada: una lista vacía', actividadDeLaTarjeta([]), [])
{
  // H-184 (22/12/2026): la actividad decía solo «1 marca en la imagen» y al
  // tocarlo abría la imagen 1, aunque la marca estaba en la 2.
  const marca = (id: string, numero: number, imagenId: string, texto: string, autor: number | null): Marca => ({
    id, numero, imagenId, x: 0.5, y: 0.5, texto, autor, corregida: false, corregidaEn: null,
  })
  const v = version('v1', 1, '2026-12-22T05:00:00Z', {
    imagenes: [{ id: 'v1-b', orden: 1, purgada: false }, { id: 'v1-a', orden: 0, purgada: false }],
    decisiones: [{ aprobador: 3, decididoPor: 3, orden: 0, decision: 'cambios', comentario: null, fecha: '2026-12-22T05:10:00Z' }],
    marcas: [
      marca('m2', 2, 'v1-a', 'El logo más grande', 3),
      marca('m1', 1, 'v1-b', 'La cuenta regresiva vino 1200×390', 3),
      marca('m9', 3, 'v1-a', 'Esta la puso otro aprobador', 8),
    ],
  })
  const d = actividadDeLaTarjeta([fase('f1', 0, [v])])[0]
  igual('pedir cambios trae cada marca suya, por número, con su texto, su imagen (por el orden del envío) y el id para abrirla',
    d.tipo === 'decision' ? d.marcasPedidas : null, [
      { id: 'm1', numero: 1, texto: 'La cuenta regresiva vino 1200×390', imagen: 2, imagenId: 'v1-b' },
      { id: 'm2', numero: 2, texto: 'El logo más grande', imagen: 1, imagenId: 'v1-a' },
    ])
  igual('…y la cuenta sigue siendo la de sus marcas', d.tipo === 'decision' ? d.marcas : null, 2)
  const unaImagen = actividadDeLaTarjeta([fase('f1', 0, [{ ...v, imagenes: [{ id: 'v1-a', orden: 0, purgada: false }] }])])[0]
  igual('con una sola imagen no se dice en cuál está', unaImagen.tipo === 'decision' ? unaImagen.marcasPedidas.map(m => m.imagen) : null,
    [null, null])
  const aprobo = actividadDeLaTarjeta([fase('f1', 0, [{ ...v, estado: 'aprobada', decisiones: [{ ...v.decisiones[0], decision: 'aprobada' }] }])])[0]
  igual('aprobar no trae marcas', aprobo.tipo === 'decision' ? [aprobo.marcas, aprobo.marcasPedidas] : null, [0, []])
}

console.log('Las iniciales')
igual('nombre y apellido', inicialesDe('Pedro Publicis'), 'PP')
igual('con tilde y de tres palabras: la primera y la última', inicialesDe('lucía de los Ángeles'), 'LÁ')
igual('una sola palabra', inicialesDe('Valeria'), 'V')
igual('sin nombre', inicialesDe(null), '?')
igual('solo signos', inicialesDe(' — '), '?')

console.log('Con qué se puede comparar')
{
  const v1 = version('v1', 1, '2026-11-24T12:00:00Z', { estado: 'avanzar' })
  const v2 = version('v2', 2, '2026-11-25T12:00:00Z', { estado: 'reemplazada', imagenes: [] , link: 'https://x' })
  const v3 = version('v3', 3, '2026-11-25T18:00:00Z', { estado: 'cambios', imagenes: [{ id: 'v3-i1', orden: 0, purgada: true }] })
  const v4 = version('v4', 4, '2026-11-26T12:00:00Z', { estado: 'cambios' })
  const v5 = version('v5', 5, '2026-11-26T18:00:00Z', { estado: 'revision' })
  const fases = [fase('f1', 0, [v1, v2, v3, v4, v5])]
  igual('los anteriores con imágenes guardadas, del más nuevo al más viejo',
    enviosParaComparar(fases, v5).map(v => v.id), ['v4', 'v1'])
  igual('desde uno del medio: solo los de antes', enviosParaComparar(fases, v4).map(v => v.id), ['v1'])
  igual('el primero no tiene con qué', enviosParaComparar(fases, v1).map(v => v.id), [])
  const otraFase = version('w1', 1, '2026-11-23T12:00:00Z', { faseId: 'f0', estado: 'aprobada' })
  igual('también los de otra fase (Boceto, o antes de reabrir)',
    enviosParaComparar([fase('f0', 0, [otraFase]), ...fases], v4).map(v => v.id), ['v1', 'w1'])
}

console.log('Lo que te pidieron cambiar')
{
  const marca = (id: string, numero: number, imagenId: string, texto: string): Marca => ({
    id, numero, imagenId, x: 0.5, y: 0.5, texto, autor: 3, corregida: false, corregidaEn: null,
  })
  const cambios = (comentario: string | null, orden = 0) => ({
    aprobador: 3, decididoPor: 3, orden, decision: 'cambios' as const, comentario, fecha: '2026-12-07T06:40:00Z',
  })
  const tarjeta = (momento: MomentoEntrega, versiones: Version[]) => ({
    resumen: { momento, faseActual: 'f1' } as DetalleEntregas['resumen'],
    fases: [fase('f1', 0, versiones)],
  })
  const vieja = version('v0', 1, '2026-12-06T10:00:00Z', {
    decisiones: [cambios('Esto ya se arregló')], marcas: [marca('m0', 1, 'v0-i1', 'Vieja')],
  })
  const volvio = version('v1', 2, '2026-12-07T06:37:00Z', {
    decisiones: [cambios('  El logo más grande  ')], marcas: [marca('m1', 1, 'v1-i1', 'Acá el logo')],
  })
  igual('comentario y marca juntos, del último envío (sin espacios de más)',
    loQueTePidieronCambiar(tarjeta('cambios', [vieja, volvio])),
    { comentarios: ['El logo más grande'], marcas: [{ id: 'm1', numero: 1, texto: 'Acá el logo', imagen: null }] })

  const dosImagenes = version('v1', 2, '2026-12-07T06:37:00Z', {
    imagenes: [{ id: 'v1-b', orden: 1, purgada: false }, { id: 'v1-a', orden: 0, purgada: false }],
    decisiones: [cambios(null)],
    marcas: [marca('m1', 1, 'v1-b', 'El precio'), marca('m2', 2, 'v1-a', 'El fondo')],
  })
  igual('con varias imágenes, cada marca dice en cuál (por su orden)',
    loQueTePidieronCambiar(tarjeta('cambios', [dosImagenes]))?.marcas.map(m => [m.numero, m.imagen]),
    [[1, 2], [2, 1]])

  igual('si no volvió con cambios, nada', loQueTePidieronCambiar(tarjeta('revision', [volvio])), null)
  igual('en producción (todavía no mandaron nada), nada', loQueTePidieronCambiar(tarjeta('produccion', [])), null)

  const otrasDecisiones = version('v1', 2, '2026-12-07T06:37:00Z', {
    decisiones: [
      { ...cambios('Dale para adelante'), decision: 'avanzar' as const },
      cambios('   ', 1),
      cambios('El fondo más claro', 2),
    ],
  })
  igual('solo los comentarios de «Pedir cambios» que dicen algo',
    loQueTePidieronCambiar(tarjeta('cambios', [otrasDecisiones])), { comentarios: ['El fondo más claro'], marcas: [] })
  const sinNada = version('v1', 2, null, { decisiones: [cambios(null)] })
  igual('volvió sin comentario ni marcas: nada que mostrar', loQueTePidieronCambiar(tarjeta('cambios', [sinNada])), null)
}

if (fallos) {
  console.log(`\n${fallos} prueba(s) fallaron`)
  process.exit(1)
}
console.log('\nTodo bien')
