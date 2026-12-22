// Pruebas de las acciones de Clientes VIP (etapa 4, Carolina y Emilia, 22/12/2026): npm run test:clientes-vip
// Todos los nombres y números son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  CANALES_DE_ACCION, TIPOS_DE_GRUPO, aMediasEn, avisoDeLaPrevia, avisosDeLaPrevia, avisosDelResultado, bloqueoDeLaPrevia,
  conSigno, decimalesDelRango, escenarioConAccion, escenarioEn, estadoEn, faltaEnLaAccion, fechaCorta, mesesEnPalabras,
  nombreDelSegmento, pesos, pesosConSigno, rangoEn, rendimientoEn, tipoDeGrupo, ventanasDeAccion, veredictoEn,
  type Accion, type Comparacion, type PreviaDeAccion, type Rendimiento, type ResultadoDeAccion,
} from './acciones'
import type { Traducir } from './filtro'

let pasaron = 0
function prueba(nombre: string, fn: () => void) {
  fn()
  pasaron++
  console.log('  ✓', nombre)
}

type Nodo = { [k: string]: Nodo | string }
const leer = (idioma: string) => JSON.parse(readFileSync(join(process.cwd(), `lib/locales/${idioma}.json`), 'utf8')) as Nodo
const traductor = (idioma: string): Traducir => {
  const raiz = leer(idioma)
  return (clave, valores = {}) => {
    const x = clave.split('.').reduce<Nodo | string | undefined>((n, k) => (typeof n === 'object' ? n[k] : undefined), raiz)
    assert.equal(typeof x, 'string', `${idioma}: falta ${clave}`)
    return String(x).replace(/\{\{(\w+)\}\}/g, (_m, k: string) => String(valores[k]))
  }
}
const [es, en, pt] = ['es', 'en', 'pt'].map(traductor)
// El «$» y el número van con un espacio duro (no se separan en el celular): para comparar con el texto del servidor.
const llano = (x: string | null) => (x ?? '').replace(/\u00a0/g, ' ')

const venta = (cambios: Partial<Comparacion>): Comparacion => ({
  r: 9_000, c: 8_000, diferencia: 1_000, ee: 400, desde: 216, hasta: 1_784, minimo: 1_120, minimo_pct: 14,
  chico: false, muy_chico: false, veredicto: 'rindio', ...cambios,
})

prueba('las ventanas son las del servidor (también cruzando el año) y no pasan de 92 días', () => {
  assert.deepEqual(ventanasDeAccion('2027-03-10', '2027-03-20'),
    { despues: ['2027-03', '2027-04'], antes: ['2027-01', '2027-02'], cierre: '2027-04' })
  assert.deepEqual(ventanasDeAccion('2026-12-20', '2027-01-05'),
    { despues: ['2026-12', '2027-01', '2027-02'], antes: ['2026-09', '2026-10', '2026-11'], cierre: '2027-02' })
  assert.equal(ventanasDeAccion('2027-01-01', '2027-04-03')?.despues.length, 5)     // 92 días
  assert.equal(ventanasDeAccion('2027-01-01', '2027-04-04'), null)                   // 93
  assert.equal(ventanasDeAccion('2027-03-20', '2027-03-10'), null)
  assert.equal(ventanasDeAccion('', '2027-03-10'), null)
})

prueba('lo que falta antes de registrar es lo mismo que valida el servidor', () => {
  const bien = { nombre: 'Cupón de marzo', que: 'Un cupón de 10%', canal: 'cupon', desde: '2027-03-10', hasta: '2027-03-20' }
  assert.equal(faltaEnLaAccion(bien), null)
  assert.equal(faltaEnLaAccion({ ...bien, nombre: ' x ' }), 'nombre')
  assert.equal(faltaEnLaAccion({ ...bien, que: '' }), 'que')
  assert.equal(faltaEnLaAccion({ ...bien, canal: 'paloma' }), 'canal')
  assert.equal(faltaEnLaAccion({ ...bien, hasta: '2027-03-01' }), 'fechas')
  assert.equal(faltaEnLaAccion({ ...bien, hasta: '2027-07-01' }), 'largo')
  // Los canales y los tipos son los del servidor (backend/app/services/clientes_vip_efecto.py).
  assert.deepEqual([...CANALES_DE_ACCION], ['mail', 'sms', 'llamada', 'cupon', 'otro'])
  assert.deepEqual(['riesgo', 'frecuencia', 'dejaron:ALMACEN', 'descubrieron:VINOS', 'segmento', 'segmento:canal=salon'].map(tipoDeGrupo),
    ['riesgo', 'frecuencia', 'dejaron', 'descubrieron', 'segmento', 'segmento'])
})

prueba('el estado de cada acción, en los tres idiomas', () => {
  const espera = { mes: '2027-04', termino: false, faltan: [], lista: false, texto: '' }
  assert.equal(estadoEn(es, 'es', { estado: 'esperando', espera }), 'Esperando abril 2027')
  assert.equal(estadoEn(en, 'en', { estado: 'esperando', espera }), 'Waiting for April 2027')
  assert.equal(estadoEn(es, 'es', { estado: 'esperando', espera: { ...espera, termino: true, faltan: ['2027-03', '2027-04'] } }),
    'Falta cargar marzo 2027 y abril 2027')
  assert.equal(estadoEn(pt, 'pt', { estado: 'esperando', espera: { ...espera, termino: true, faltan: ['2027-03'] } }),
    'Falta carregar março de 2027')
  assert.match(estadoEn(es, 'es', { estado: 'esperando', espera: { ...espera, termino: true, lista: true } }), /^Lista para medir/)
  assert.equal(estadoEn(es, 'es', { estado: 'medida', espera: null }), 'Medida')
  assert.equal(estadoEn(en, 'en', { estado: 'anulada', espera: null }), 'Cancelled')
  assert.equal(mesesEnPalabras(es, 'es', ['2027-01', '2027-02', '2027-03']), 'enero 2027, febrero 2027 y marzo 2027')
  assert.equal(fechaCorta('2027-03-05'), '5/3/2027')
  assert.equal(fechaCorta('2027-03-05T10:00:00+00:00'), '5/3/2027')
})

prueba('el veredicto en castellano es el mismo texto que arma el servidor', () => {
  // Los mismos números que backend/tests/test_vip_acciones_efecto.py (test_los_textos_del_veredicto).
  assert.equal(llano(veredictoEn(es, venta({ diferencia: 1_234.4, desde: 300, hasta: 2_168.8 }))),
    'Rindió: los que recibieron compraron $ 1.234 más por cliente por mes (entre $ 300 y $ 2.169).')
  assert.equal(llano(veredictoEn(es, venta({ veredicto: 'menos', diferencia: -900, desde: -1_500, hasta: -300 }))),
    'Los que recibieron compraron menos que el control: $ 900 menos por cliente por mes (entre $ 300 y $ 1.500).')
  assert.equal(llano(veredictoEn(es, venta({ veredicto: 'sin_efecto', diferencia: 100, desde: -2_000, hasta: 2_200, minimo: 3_000, minimo_pct: 33.2 }))),
    'No se ve un efecto. Con estos grupos solo se vería uno de ±$ 3.000 (±33% de lo que compran) o más.')
  assert.equal(veredictoEn(es, venta({ veredicto: 'muy_chico', desde: null, hasta: null })),
    'Muy chico para medir: hace falta al menos 30 clientes de cada lado.')
  assert.match(llano(veredictoEn(en, venta({}))), /^It paid off: those who received it bought \$ 1\.000 more/)
  assert.ok(!/compraron|cliente/.test(veredictoEn(pt, venta({ veredicto: 'sin_efecto' }))))
})

prueba('el aviso de la previa es el de Valentina: con un control chico solo se ve un efecto grande', () => {
  const previa: PreviaDeAccion = {
    grupo: { clave: 'riesgo', nombre: 'Alto riesgo de abandono', tipo: 'riesgo', filtro: '', mes: '2026-11' },
    recibirian: 80, control: 75, meses: ['2026-10', '2026-11'], para_5: 3_600, aviso: null, cambio: null, huella: 'x',
    venta: { r: 9_000, c: 8_900, minimo: 2_970, minimo_pct: 33.4, chico: true, muy_chico: false },
  }
  // El mismo texto que el servidor (clientes_vip_efecto.aviso_de_grupo_chico).
  assert.equal(avisoDeLaPrevia(es, previa),
    'Con 75 de control solo se va a ver un efecto de ±33% o más; para ver uno de 5% harían falta unos 3.600 por grupo.')
  assert.equal(avisoDeLaPrevia(es, { ...previa, venta: { ...previa.venta!, chico: false } }), null)
  assert.match(avisoDeLaPrevia(es, { ...previa, control: 12, venta: { ...previa.venta!, muy_chico: true } }) ?? '', /no se puede medir, así que no se registra/)
  assert.equal(avisoDeLaPrevia(es, { ...previa, venta: null }), null)
})

prueba('los avisos de un resultado: grupo chico primero, el mes recargado, la que se pisa y el riesgo que falta', () => {
  const r: ResultadoDeAccion = {
    v: 1, mes: '2027-04', k: 2, despues: ['2027-03', '2027-04'], antes: ['2027-01', '2027-02'], antes_cargados: [],
    recibieron: 80, control: 75, venta: venta({ chico: true, minimo_pct: 33.4, veredicto: 'sin_efecto' }),
    frecuencia: venta({}), siguieron: { r: 90, c: 85, diferencia: 5, ee: 5, desde: -5, hasta: 15, minimo: 14, muy_chico: false },
    riesgo: { falta: true, mes: '2027-04', texto: '' }, avisos: ['sin_antes', 'recargado', 'desconocido'], texto: '',
    medida: '2027-05-02T03:00:00+00:00', medida_antes: '2027-05-01T03:00:00+00:00',
  }
  const avisos = avisosDelResultado(es, 'es', { resultado: r, superpuesta: [7] } as Pick<Accion, 'resultado' | 'superpuesta'>)
  assert.equal(avisos.length, 5)
  assert.match(avisos[0], /^Grupo chico: con 75 de control solo se ve un efecto grande \(acá, de ±33%/)
  assert.match(avisos[1], /sin descontar/)
  assert.match(avisos[2], /se midió de nuevo \(la medida anterior era del 1\/5\/2027\)/)
  assert.match(avisos[3], /con el mismo sorteo y algún mes de la medición en común/)
  assert.equal(avisos[4], 'El riesgo se suma cuando se arme el perfil de abril 2027.')
})

prueba('el escenario con acción: efecto × clientes de cada tipo, con su rango, y es un techo', () => {
  const rend: Rendimiento = {
    medidas: 3, todas: { efecto: 800, ee: 180, desde: 447, hasta: 1_153, acciones: 3, tau2: 0, distintas: false },
    por_tipo: {
      riesgo: { efecto: 1_000, ee: 300, desde: 412, hasta: 1_588, acciones: 2, tau2: 0, distintas: false },
      dejaron: { efecto: 500, ee: 200, desde: 108, hasta: 892, acciones: 1, tau2: 0, distintas: false },
    },
  }
  const grupos = [{ clave: 'riesgo', clientes: 100 }, { clave: 'dejaron:ALMACEN', clientes: 50 }, { clave: 'dejaron:VINOS', clientes: 30 },
    { clave: 'frecuencia', clientes: 80 }, { clave: 'descubrieron:', clientes: null }]
  const e = escenarioConAccion(grupos, rend)
  assert.equal(e.estado, 'listo')
  if (e.estado !== 'listo') return
  // Riesgo: 1.000 × 100; dejaron: 500 × 80 (las dos categorías usan la misma estimación). Frecuencia no tiene medidas.
  assert.equal(e.total, 140_000)
  const ee = Math.sqrt((300 * 100) ** 2 + (200 * 80) ** 2)
  assert.ok(Math.abs(e.desde - (140_000 - 1.96 * ee)) < 1e-6 && Math.abs(e.hasta - (140_000 + 1.96 * ee)) < 1e-6)
  assert.equal(e.acciones, 3)
  assert.deepEqual(e.porTipo.map((x) => [x.tipo, x.clientes]), [['riesgo', 100], ['dejaron', 80]])
  assert.equal(llano(escenarioEn(es, e)),
    'Si a cada grupo de hoy se le manda una acción como las que ya se midieron (al grupo entero, sin control), sumaría hasta $ 140.000 en el mes (entre $ 73.360 y $ 206.640), con 3 acciones medidas.')
  // Sin ninguna medida, lo dice; con medidas de otros tipos, también.
  assert.deepEqual(escenarioConAccion(grupos, { medidas: 0, todas: null, por_tipo: {} }), { estado: 'sin_medidas' })
  assert.deepEqual(escenarioConAccion(grupos, null), { estado: 'sin_medidas' })
  assert.match(escenarioEn(es, { estado: 'sin_medidas' }), /^Todavía no hay acciones medidas: el escenario con acción sale cuando se mida la primera/)
  // Con una sola acción medida, en singular.
  const una = escenarioConAccion([{ clave: 'riesgo', clientes: 10 }], { ...rend, por_tipo: { riesgo: { ...rend.por_tipo.riesgo!, acciones: 1 } } })
  assert.match(escenarioEn(es, una), /como la que ya se midió .* con 1 acción medida\.$/)
  assert.match(escenarioEn(es, escenarioConAccion([{ clave: 'frecuencia', clientes: 5 }], { ...rend, medidas: 1 })), /^Hay 1 acción medida, pero a otro tipo/)
  const otroTipo = escenarioConAccion([{ clave: 'frecuencia', clientes: 500 }], rend)
  assert.deepEqual(otroTipo, { estado: 'sin_tipo', medidas: 3 })
  assert.match(escenarioEn(en, otroTipo), /^There are 3 measured actions/)
  assert.equal(llano(rendimientoEn(es, rend)), 'Con 3 acciones medidas: en promedio, +$ 800 por cliente por mes (entre $ 447 y $ 1.153).')
  assert.equal(llano(rendimientoEn(es, { ...rend, todas: { ...rend.todas!, acciones: 1 } })),
    'Con 1 acción medida: +$ 800 por cliente por mes (entre $ 447 y $ 1.153).')
  assert.equal(rendimientoEn(es, { medidas: 0, todas: null, por_tipo: {} }), null)
})

prueba('los textos están en es, en y pt con las mismas claves, sin promociones, y cada clave que usa la pantalla existe', () => {
  const claves = (n: Nodo, base = ''): string[] =>
    Object.entries(n).flatMap(([k, v]) => (typeof v === 'string' ? [`${base}${k}`] : claves(v, `${base}${k}.`)))
  const bloque = (idioma: string) => (leer(idioma).clientesVip as Nodo).acciones as Nodo
  const enEs = claves(bloque('es')).sort()
  assert.deepEqual(claves(bloque('en')).sort(), enEs)
  assert.deepEqual(claves(bloque('pt')).sort(), enEs)
  assert.ok(!JSON.stringify(bloque('es')).toLowerCase().includes('promo'), 'nada de promociones')
  // Lo estimado dice «Estimación» y la regla va al pie.
  assert.match(String(bloque('es').regla), /^Estimación\. Se compara a los que recibieron contra su grupo de control/)
  // Las claves fijas que usan los componentes, en los tres idiomas.
  const archivos = ['components/clientes-vip/Acciones.tsx', 'components/clientes-vip/RegistrarAccion.tsx',
    'components/clientes-vip/Gestion.tsx', 'components/clientes-vip/ListaClientes.tsx', 'app/(dashboard)/clientes-vip/page.tsx',
    'lib/clientes-vip/acciones.ts']
  const usadas = new Set<string>()
  for (const a of archivos) {
    const texto = readFileSync(join(process.cwd(), a), 'utf8')
    for (const m of texto.matchAll(/["'`](clientesVip\.acciones\.[\w.]+)["'`]/g)) usadas.add(m[1])
  }
  assert.ok(usadas.size > 60, `solo ${usadas.size} claves`)
  for (const t of [es, en, pt]) {
    for (const k of usadas) t(k, {})
    // Las que se arman con un valor.
    for (const c of CANALES_DE_ACCION) t(`clientesVip.acciones.canal.${c}`)
    for (const x of TIPOS_DE_GRUPO) t(`clientesVip.acciones.tipo.${x}`)
    for (const f of ['nombre', 'que', 'canal', 'fechas', 'largo']) t(`clientesVip.acciones.registrar.falta.${f}`)
    for (const x of ['sin_antes', 'antes_en_parte', 'dispar', 'desparejos']) t(`clientesVip.acciones.aviso.${x}`)
  }
})

// ---------------------------------------------------------------------------
// Lo que encontraron la prueba en la plataforma y la revisión (22/12/2026)
// ---------------------------------------------------------------------------

prueba('las fechas con hora son las de Montevideo, no las de UTC', () => {
  // Registrada a las 21:30 y anulada a las 22:15 del 22/12 en Montevideo: el servidor las manda en UTC (ya es 23).
  assert.equal(fechaCorta('2026-12-23T00:30:00+00:00'), '22/12/2026')
  assert.equal(fechaCorta('2026-12-23T01:15:00.123456+00:00'), '22/12/2026')
  assert.equal(fechaCorta('2026-12-23T03:30:00+00:00'), '23/12/2026')
  assert.equal(fechaCorta('2026-12-22'), '22/12/2026')
  assert.equal(fechaCorta(null), '—')
})

prueba('los negativos y los rangos como el resto de la pantalla: «−$ 1.565», con el «$» pegado al número', () => {
  assert.equal(pesos(-1_565), '−$ 1.565')
  assert.equal(pesos(221), '$ 221')
  assert.equal(pesos(-1_400_000), '−$ 1,4 M')
  assert.equal(pesosConSigno(998), '+$ 998')
  assert.equal(pesosConSigno(-1_565), '−$ 1.565')
  assert.equal(pesosConSigno(0.2), '$ 0')
  const rango = rangoEn(es, -3_350, 221, pesos)
  assert.equal(rango, 'entre −$ 3.350 y $ 221')
  assert.ok(!/\$ |\$-|-\$/.test(rango), rango)
  assert.equal(llano(rangoEn(es, -214_700, 14_400, pesos)), 'entre −$ 214.700 y $ 14.400')
})

prueba('los días y los puntos no pegan la estimación al borde del rango ni dicen «−0,0»', () => {
  assert.equal(decimalesDelRango(0.46, 0.42, 0.54), 2)            // con 1: «+0,5, entre 0,4 y 0,5»
  assert.equal(decimalesDelRango(1.2, 0.4, 2.0), 1)
  assert.equal(decimalesDelRango(null, null, null), 1)
  assert.equal(conSigno(0.46, 2, true), '+0,46')
  assert.equal(conSigno(-0.04, 1), '0,0')
  assert.equal(conSigno(-3.2, 1), '−3,2')
  assert.equal(conSigno(0.5, 1, true), '+0,5')
})

prueba('el escenario con acción solo suma lo que rindió, y lo de un segmento no pasa a otro', () => {
  const combinado = (efecto: number, ee: number, acciones = 1) =>
    ({ efecto, ee, desde: efecto - 1.96 * ee, hasta: efecto + 1.96 * ee, acciones, tau2: 0, distintas: false })
  const rend: Rendimiento = {
    medidas: 3, todas: combinado(500, 300, 3),
    por_tipo: { riesgo: combinado(1_300, 400), descubrieron: combinado(-1_565, 1_100), segmento: combinado(1_800, 60) },
    por_segmento: { 'sucursal=salon': combinado(1_800, 60) },
  }
  // «Descubrieron una categoría» no mostró efecto (su rango cruza el cero): no resta del techo.
  const e = escenarioConAccion([{ clave: 'riesgo', clientes: 450 }, { clave: 'descubrieron:BAZAR', clientes: 297 }], rend)
  assert.equal(e.estado, 'listo')
  if (e.estado !== 'listo') return
  assert.equal(e.total, 1_300 * 450)
  assert.deepEqual(e.porTipo.map((x) => x.tipo), ['riesgo'])
  assert.deepEqual(e.fuera, ['descubrieron'])
  assert.ok(e.desde > 0 && e.hasta > e.total)
  assert.equal(llano(es('clientesVip.acciones.escenario.fuera', { tipos: es('clientesVip.acciones.tipo.descubrieron') })),
    'No suman, porque su rango cruza el cero: Descubrieron una categoría.')
  // Si ninguna rindió, no suma nada (y lo dice).
  const nada = escenarioConAccion([{ clave: 'descubrieron:BAZAR', clientes: 297 }], rend)
  assert.deepEqual(nada, { estado: 'sin_efecto', tipos: ['descubrieron'] })
  assert.match(escenarioEn(es, nada), /no mostraron un efecto que se pueda afirmar/)
  // El cupón a los de Salón no se traslada a los Perdidos: solo vale para el mismo segmento.
  const perdidos = escenarioConAccion([{ clave: 'segmento', clientes: 350, filtro: 'estado=perdido' }], rend)
  assert.deepEqual(perdidos, { estado: 'sin_segmento' })
  assert.match(escenarioEn(es, perdidos), /^Todavía no hay una acción medida a este segmento/)
  const salon = escenarioConAccion([{ clave: 'segmento', clientes: 100, filtro: 'sucursal=salon' }], rend)
  assert.equal(salon.estado === 'listo' && salon.total, 180_000)
})

prueba('si las acciones medidas eran muy chicas, el escenario lo dice (no que eran de otro tipo)', () => {
  const rend: Rendimiento = { medidas: 0, sin_rango: 1, sin_rango_por_tipo: { riesgo: 1 }, todas: null, por_tipo: {} }
  const e = escenarioConAccion([{ clave: 'riesgo:alto', clientes: 120 }], rend)
  assert.deepEqual(e, { estado: 'muy_chicas' })
  assert.match(escenarioEn(es, e), /eran muy chicas para medir/)
  assert.deepEqual(escenarioConAccion([{ clave: 'riesgo', clientes: 120 }], { medidas: 0, todas: null, por_tipo: {} }), { estado: 'sin_medidas' })
})

prueba('los avisos nuevos: lados desparejos, el riesgo de un mes sin detalle y el mes cargado a medias', () => {
  const r = {
    v: 2, mes: '2026-11', k: 2, despues: ['2026-10', '2026-11'], antes: ['2026-08', '2026-09'], antes_cargados: ['2026-08', '2026-09'],
    recibieron: 254, control: 333, venta: venta({}), frecuencia: venta({}),
    siguieron: { r: 90, c: 85, diferencia: 5, ee: 5, desde: -5, hasta: 15, minimo: 14, muy_chico: false },
    riesgo: { falta: true, mes: '2026-11', texto: '', sin_detalle: true }, avisos: ['desparejos'], texto: '', medida: null,
  } as ResultadoDeAccion
  const avisos = avisosDelResultado(es, 'es', { resultado: r, superpuesta: [] })
  assert.match(avisos[0], /^Los lados quedaron desparejos \(254 recibieron y 333 de control/)
  assert.equal(avisos[1], 'Se cargó noviembre 2026 sin el detalle de productos: el riesgo se suma cuando se vuelva a cargar el archivo de ese mes con el detalle.')
  const espera = { mes: '2026-11', termino: true, faltan: [], lista: false, texto: '',
    a_medias: [{ mes: '2026-11', motivo: 'antes' as const, dia: '2026-11-20' }] }
  assert.equal(estadoEn(es, 'es', { estado: 'esperando', espera }), 'Falta noviembre 2026 entero')
  assert.deepEqual(aMediasEn(es, 'es', espera),
    ['Se cargó noviembre 2026 el 20/11/2026, antes de que terminara el mes (el archivo trae solo una parte): se mide cuando se cargue entero.'])
  assert.match(aMediasEn(en, 'en', { ...espera, a_medias: [{ mes: '2026-11', motivo: 'cargando' }] })[0], /upload did not finish/)
})

prueba('la previa: no deja registrar una lista de después del inicio ni un lado con menos de 30, y avisa lo demás', () => {
  const previa: PreviaDeAccion = {
    grupo: { clave: 'riesgo', nombre: 'Alto riesgo de abandono', tipo: 'riesgo', filtro: '', mes: '2026-11' },
    recibirian: 254, control: 333, meses: ['2026-10', '2026-11'], para_5: null, aviso: null, cambio: null, huella: 'x',
    venta: { r: 9_000, c: 8_900, minimo: 900, minimo_pct: 10, chico: false, muy_chico: false },
    bloqueo: null, desparejos: true, sorteo: 2,
    anteriores: [{ nombre: 'Mail de octubre (inventado)', desde: '2026-10-01', hasta: '2026-10-15' }],
    otras: [{ nombre: 'SMS (inventado)', desde: '2026-10-20', hasta: '2026-10-30' }],
  }
  assert.equal(bloqueoDeLaPrevia(es, 'es', previa), null)
  const avisos = avisosDeLaPrevia(es, previa).map((x) => x.texto)
  assert.match(avisos[0], /^Los lados quedan desparejos \(254 que reciben y 333 de control\)/)
  assert.equal(avisos[1], 'Ya hay otra acción a este grupo que se mide con los mismos meses: «SMS (inventado)», del 20/10/2026 al 30/10/2026. Si es la misma, no la registres de nuevo.')
  assert.match(avisos[2], /^Este grupo ya tuvo otra acción \(«Mail de octubre \(inventado\)», del 1\/10\/2026 al 15\/10\/2026\): esta lleva un sorteo nuevo/)
  const tarde = { ...previa, bloqueo: { motivo: 'lista_posterior' as const, mes: '2026-11', de: 'analisis', texto: '' } }
  assert.match(bloqueoDeLaPrevia(es, 'es', tarde) ?? '', /^La lista de este grupo sale del último análisis de Valentina, de noviembre 2026/)
  const chico = { ...previa, recibirian: 0, control: 4, bloqueo: { motivo: 'muy_chico' as const, texto: '' } }
  assert.equal(bloqueoDeLaPrevia(es, 'es', chico), 'Con 4 de control y 0 que reciben no se puede medir, así que no se registra: hace falta al menos 30 de cada lado.')
  assert.equal(avisoDeLaPrevia(es, chico), null)                   // no lo dice dos veces
  // La lista cambió desde que bajó la de una acción, o cambió el sorteo.
  const cambio = { cuando: '2026-12-23T00:30:00+00:00', clientes: 400 }
  assert.match(avisosDeLaPrevia(es, { ...previa, desparejos: false, otras: [], sorteo: 1, cambio: { ...cambio, accion: 'Mail con la fecha mal' } })[0].texto,
    /^La lista cambió desde que bajaste la de «Mail con la fecha mal» el 22\/12\/2026 \(tenía 400 clientes\).*«Corregir»/)
  assert.match(avisosDeLaPrevia(es, { ...previa, desparejos: false, otras: [], sorteo: 1, cambio: { ...cambio, sorteo: true } })[0].texto,
    /cambió el sorteo del control/)
})

prueba('el nombre de un segmento con una sucursal se escribe como lo guarda el servidor', () => {
  const info = { texto: 'Ciudad de la Costa · Electro y no alimentos', parametros: { sucursal: 'ciudad de la costa', tipo: 'electro_y_no_alimentos' } }
  assert.equal(nombreDelSegmento(es, info, ['Ciudad de la Costa', 'Pocitos']), 'Segmento Ciudad de la Costa · Electro y no alimentos')
})

prueba('«Estimación» se traduce, como el resto de la sección', () => {
  const de = (idioma: string) => (leer(idioma).clientesVip as Nodo).estimacion
  assert.deepEqual(['es', 'en', 'pt'].map(de), ['Estimación', 'Estimate', 'Estimativa'])
  const gestion = readFileSync(join(process.cwd(), 'components/clientes-vip/Gestion.tsx'), 'utf8')
  assert.ok(gestion.includes('t("clientesVip.estimacion")') && !gestion.includes('texto = "Estimación"'))
})

prueba('las ventanas (registrar una acción y la ficha) van arriba del botón de Valentina', () => {
  // Se leen del archivo (importarlo cambiaría la carpeta de salida de test:clientes-vip).
  const conversacion = readFileSync(join(process.cwd(), 'lib/chat/conversacion.ts'), 'utf8')
  const capa = (nombre: string) => Number(new RegExp(`export const ${nombre} = 'z-\\[(\\d+)\\]'`).exec(conversacion)?.[1])
  assert.ok(capa('CAPA_DE_UNA_VENTANA') > capa('CAPA_DEL_AYUDANTE') && capa('CAPA_DEL_AYUDANTE') >= 60)
  // Desde las herramientas (22/12/2026) van en el marco común de las ventanas, que lleva la capa.
  const ventana = readFileSync(join(process.cwd(), 'components/ui/Ventana.tsx'), 'utf8')
  assert.ok(ventana.includes('fixed inset-0 ${CAPA_DE_UNA_VENTANA}') && !ventana.includes('fixed inset-0 z-50'))
  for (const a of ['components/clientes-vip/RegistrarAccion.tsx', 'components/clientes-vip/ListaClientes.tsx']) {
    const texto = readFileSync(join(process.cwd(), a), 'utf8')
    assert.ok(texto.includes('<Ventana') && !texto.includes('fixed inset-0 z-50'), a)
  }
  const valentina = readFileSync(join(process.cwd(), 'components/clientes-vip/ValentinaEnClientesVip.tsx'), 'utf8')
  assert.ok(valentina.includes('fixed ${CAPA_DEL_AYUDANTE}'))
})

console.log(`acciones: ${pasaron} pruebas OK`)
