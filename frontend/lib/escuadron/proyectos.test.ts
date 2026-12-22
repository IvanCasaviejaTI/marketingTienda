/**
 * Las pruebas del cronograma de proyectos (22/12/2026): la escala de días, dónde va cada barra, las marcas del eje, la
 * etapa que nombra el resumen y el historial en palabras. Sin navegador: `npm run test:escuadron`.
 */
import {
  aDia, aIso, alertasDe, barras, ddmm, escala, estaAtrasada, etapaNombrada, marcas, nombreDeEtapa, pasoDeMarcas, posicion, tituloCorto,
  puedeVerLosProyectos, tramo, valorDelHistorial, type EtapaParaDibujar,
} from './proyectos'

let fallos = 0
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  const ok = JSON.stringify(obtenido) === JSON.stringify(esperado)
  if (ok) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre} — obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`) }
}

const etapa = (estado: string, f: Partial<EtapaParaDibujar> = {}): EtapaParaDibujar => ({
  estado, inicio_estimado: null, fin_estimado: null, inicio_real: null, fin_real: null, ...f,
})
const redondo = (t: { izquierda: number; ancho: number } | null) => t && { izquierda: Math.round(t.izquierda * 100) / 100, ancho: Math.round(t.ancho * 100) / 100 }

// ---------------------------------------------------------------------------
console.log('Las fechas son días de Montevideo, sin horas')
igual('ida y vuelta', aIso(aDia('2026-12-23')), '2026-12-23')
igual('días seguidos', aDia('2026-12-23') - aDia('2026-12-22'), 1)
igual('cambio de año', aDia('2027-01-01') - aDia('2026-12-31'), 1)
igual('dd/mm', [ddmm('2026-12-23'), ddmm('2027-01-05'), ddmm(null), ddmm('no')], ['23/12', '05/01', '', ''])

// ---------------------------------------------------------------------------
console.log('La escala')
const HOY = '2026-12-22'
const vip = [
  etapa('publicada', { inicio_real: '2026-12-21', fin_real: '2026-12-21' }),
  etapa('publicada', { inicio_real: '2026-12-21', fin_real: '2026-12-22' }),
  etapa('en_curso', { inicio_real: '2026-12-22', fin_estimado: '2026-12-23' }),
  etapa('en_fila'),
]
const e = escala(vip, HOY)
igual('desde el primer día con fecha menos uno', aIso(e.desde), '2026-12-20')
igual('al menos 14 días, estirando hacia adelante', [e.dias, aIso(e.hasta)], [14, '2027-01-02'])
const larga = escala([etapa('en_curso', { inicio_real: '2026-11-01', fin_estimado: '2027-01-20' })], HOY)
igual('una larga va hasta el último más tres', [aIso(larga.desde), aIso(larga.hasta)], ['2026-10-31', '2027-01-23'])
igual('sin fechas, alrededor de hoy', [aIso(escala([etapa('en_fila')], HOY).desde), escala([], HOY).dias], ['2026-12-18', 14])
igual('hoy después de todo: llega hasta hoy más tres', aIso(escala([etapa('publicada', { fin_real: '2026-12-01' })], '2026-12-30').hasta), '2027-01-02')

// ---------------------------------------------------------------------------
console.log('Las posiciones')
igual('el primer día empieza en 0', posicion(e.desde, e), 0)
igual('un día de 14 mide 1/14', redondo(tramo(aDia('2026-12-21'), aDia('2026-12-21'), e)), { izquierda: 7.14, ancho: 7.14 })
igual('se recorta a la escala', redondo(tramo(aDia('2026-12-01'), aDia('2026-12-20'), e)), { izquierda: 0, ancho: 7.14 })
igual('afuera, null', tramo(aDia('2026-11-01'), aDia('2026-11-02'), e), null)

// ---------------------------------------------------------------------------
console.log('Las barras de cada etapa')
const pub = barras(vip[1], e, HOY)
igual('publicada: lo real de inicio a fin, sin estimado ni atraso', [redondo(pub.real), pub.estimado, pub.atrasado], [{ izquierda: 7.14, ancho: 14.29 }, null, null])
const curso = barras(vip[2], e, HOY)
igual('en curso con solo el fin estimado: lo estimado va desde el inicio real, no solo el último día',
  [redondo(curso.real), redondo(curso.estimado), curso.limite, curso.atrasado],
  [{ izquierda: 14.29, ancho: 7.14 }, { izquierda: 14.29, ancho: 14.29 }, null, null])
const soloFin = barras(etapa('en_fila', { fin_estimado: '2026-12-26' }), e, HOY)
igual('solo el fin estimado y sin inicio: una marca en ese día, no una franja', [redondo(soloFin.estimado), soloFin.limite],
  [{ izquierda: 42.86, ancho: 7.14 }, 'fin'])
igual('con inicio y fin estimados: franja, sin marca', barras(etapa('en_fila', { inicio_estimado: '2026-12-24', fin_estimado: '2026-12-26' }), e, HOY).limite, null)
const tarde = barras(etapa('en_curso', { inicio_estimado: '2026-12-15', fin_estimado: '2026-12-19', inicio_real: '2026-12-16' }),
  escala([etapa('en_curso', { inicio_estimado: '2026-12-15', fin_estimado: '2026-12-19', inicio_real: '2026-12-16' })], HOY), HOY)
igual('atrasada: el tramo después del fin estimado, hasta hoy', tarde.atrasado !== null && tarde.real !== null
  && Math.abs((tarde.atrasado.izquierda + tarde.atrasado.ancho) - (tarde.real.izquierda + tarde.real.ancho)) < 1e-9, true)
const sinArrancar = barras(etapa('para_ivan', { fin_estimado: '2026-12-20' }), e, HOY)
igual('esperando a Ivan sin inicio real y con el fin pasado: el atraso igual se ve', [sinArrancar.real, redondo(sinArrancar.atrasado)],
  [null, { izquierda: 7.14, ancho: 14.29 }])
const publicadaTarde = barras(etapa('publicada', { inicio_real: '2026-12-20', fin_real: '2026-12-22', fin_estimado: '2026-12-21' }), e, HOY)
igual('publicada tarde: el día de más, atrasado', redondo(publicadaTarde.atrasado), { izquierda: 14.29, ancho: 7.14 })
igual('publicada sin inicio real: un día, el del fin', redondo(barras(etapa('publicada', { fin_real: '2026-12-21' }), e, HOY).real), { izquierda: 7.14, ancho: 7.14 })
igual('en fila: sin barra real', barras(etapa('en_fila', { inicio_estimado: '2026-12-24', fin_estimado: '2026-12-26' }), e, HOY).real, null)
igual('en pausa: sin barra real aunque tenga inicio', barras(etapa('en_pausa', { inicio_real: '2026-12-21' }), e, HOY).real, null)
igual('sin ninguna fecha: sinFechas', [barras(etapa('en_fila'), e, HOY).sinFechas, barras(vip[0], e, HOY).sinFechas], [true, false])

// ---------------------------------------------------------------------------
console.log('Las marcas del eje')
igual('el paso según los días', [pasoDeMarcas(14), pasoDeMarcas(20), pasoDeMarcas(45), pasoDeMarcas(90)], [1, 2, 4, 7])
igual('14 días, 14 marcas', marcas(e).length, 14)
igual('la primera es el primer día', [marcas(e)[0].etiqueta, marcas(e)[0].izquierda], ['20/12', 0])
const semanas = marcas({ desde: aDia('2026-10-01'), hasta: aDia('2027-01-10'), dias: aDia('2027-01-10') - aDia('2026-10-01') + 1 })
igual('por semana, en lunes', semanas.slice(0, 2).map(m => m.iso), ['2026-10-05', '2026-10-12'])
igual('por semana, cada 7 días', semanas.every((m, i) => i === 0 || m.dia - semanas[i - 1].dia === 7), true)

// ---------------------------------------------------------------------------
console.log('El resumen y los nombres')
const p = { etapas: [
  { ...etapa('publicada'), titulo: 'La primera', nombre_corto: 'Etapa 1' },
  { ...etapa('en_fila'), titulo: 'La quinta', nombre_corto: 'Etapa 5' },
  { ...etapa('para_ivan'), titulo: 'La pizarra nueva', nombre_corto: null },
  { ...etapa('en_curso'), titulo: 'La cuarta', nombre_corto: 'Etapa 4' },
] }
igual('nombra la primera en curso', etapaNombrada(p)?.titulo, 'La cuarta')
igual('si no, la que espera a Ivan', etapaNombrada({ etapas: p.etapas.filter(x => x.estado !== 'en_curso') })?.titulo, 'La pizarra nueva')
igual('si no, la que sigue en fila', etapaNombrada({ etapas: p.etapas.slice(0, 2) })?.titulo, 'La quinta')
igual('todas publicadas: ninguna', etapaNombrada({ etapas: p.etapas.slice(0, 1) }), null)
igual('el nombre corto o el título', [nombreDeEtapa(p.etapas[0]), nombreDeEtapa(p.etapas[2])], ['Etapa 1', 'La pizarra nueva'])
igual('el título hasta los dos puntos', [tituloCorto('Clientes VIP: el pedido del área'), tituloCorto('La pizarra')], ['Clientes VIP', 'La pizarra'])
igual('qué atraso se marca', [estaAtrasada({ tipo: 'atrasada', dias: 2 }), estaAtrasada({ tipo: 'a_tiempo', dias: 0 }),
  estaAtrasada({ tipo: 'tarde', dias: 1 }), estaAtrasada(null), estaAtrasada({ tipo: 'sin_fecha', dias: 0 })], [true, false, true, false, false])

// ---------------------------------------------------------------------------
console.log('El historial en palabras')
igual('una fecha, dd/mm', valorDelHistorial('fin_estimado', '2026-12-23'), { tipo: 'texto', texto: '23/12' })
igual('las tarjetas, con su número', valorDelHistorial('tarjetas', '14,15,16'), { tipo: 'texto', texto: '#14, #15, #16' })
igual('el estado lo traduce la pantalla', valorDelHistorial('estado', 'en_curso'), { tipo: 'estado', texto: 'en_curso' })
igual('lo vacío, una raya', [valorDelHistorial('fin_real', null).texto, valorDelHistorial('pr', '').texto], ['—', '—'])
igual('el porcentaje', valorDelHistorial('porcentaje', '90').texto, '90%')
igual('el PR, con su número', valorDelHistorial('pr', 'https://github.com/IvanCasaviejaTI/marketingTienda/pull/253').texto, 'PR #253')
igual('un detalle largo, cortado', valorDelHistorial('detalle', 'x'.repeat(120)).texto.length, 80)

// ---------------------------------------------------------------------------
console.log('Lo que hay que mirar de cada proyecto, en orden')
igual('atrasadas primero, después lo que espera a Ivan, lo desfasado y lo que falta estimar',
  alertasDe({ atrasadas: 2, atraso_max: 3, esperan_a_ivan: 1, desfasadas: 1, sin_estimar: 4 }).map(a => a.tipo),
  ['atrasadas', 'esperan_a_ivan', 'desfasadas', 'sin_estimar'])
igual('con el peor atraso', alertasDe({ atrasadas: 2, atraso_max: 3 }), [{ tipo: 'atrasadas', n: 2, dias: 3 }])
igual('nada que mirar', alertasDe({ atrasadas: 0, sin_estimar: 0 }), [])

// ---------------------------------------------------------------------------
console.log('Quién ve el botón «Proyectos» (como el servidor)')
igual('el equipo con la oficina, un admin y el superadmin', [
  puedeVerLosProyectos({ permissions: ['escuadron.oficina', 'calendario.view'] }),
  puedeVerLosProyectos({ permissions: ['platform.admin'] }),
  puedeVerLosProyectos({ is_superuser: true, permissions: [] }),
], [true, true, true])
igual('una agencia, un local, quien solo pide o nadie, no', [
  puedeVerLosProyectos({ es_externo: true, permissions: ['escuadron.oficina', 'calendario.view'] }),
  puedeVerLosProyectos({ permissions: ['escuadron.oficina', 'redexpres.mi_pedido'] }),
  puedeVerLosProyectos({ permissions: ['escuadron.pedir', 'calendario.view'] }),
  puedeVerLosProyectos(null),
], [false, false, false, false])

if (fallos) {
  console.log(`\n${fallos} prueba(s) del cronograma fallaron`)
  process.exit(1)
}
console.log('\nproyectos: todo bien')
