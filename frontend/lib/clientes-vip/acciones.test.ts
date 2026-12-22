// Pruebas de las acciones de Clientes VIP (etapa 4, Carolina y Emilia, 22/12/2026): npm run test:clientes-vip
// Todos los nombres y números son inventados.
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  CANALES_DE_ACCION, TIPOS_DE_GRUPO, avisoDeLaPrevia, avisosDelResultado, escenarioConAccion, escenarioEn, estadoEn,
  faltaEnLaAccion, fechaCorta, mesesEnPalabras, rendimientoEn, tipoDeGrupo, ventanasDeAccion, veredictoEn,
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
  assert.equal(veredictoEn(es, venta({ diferencia: 1_234.4, desde: 300, hasta: 2_168.8 })),
    'Rindió: los que recibieron compraron $ 1.234 más por cliente por mes (entre $ 300 y $ 2.169).')
  assert.equal(veredictoEn(es, venta({ veredicto: 'menos', diferencia: -900, desde: -1_500, hasta: -300 })),
    'Los que recibieron compraron menos que el control: $ 900 menos por cliente por mes (entre $ 300 y $ 1.500).')
  assert.equal(veredictoEn(es, venta({ veredicto: 'sin_efecto', diferencia: 100, desde: -2_000, hasta: 2_200, minimo: 3_000, minimo_pct: 33.2 })),
    'No se ve un efecto. Con estos grupos solo se vería uno de ±$ 3.000 (±33% de lo que compran) o más.')
  assert.equal(veredictoEn(es, venta({ veredicto: 'muy_chico', desde: null, hasta: null })),
    'Muy chico para medir: hace falta al menos 30 clientes de cada lado.')
  assert.match(veredictoEn(en, venta({})), /^It paid off: those who received it bought \$ 1\.000 more/)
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
  assert.match(avisoDeLaPrevia(es, { ...previa, control: 12, venta: { ...previa.venta!, muy_chico: true } }) ?? '', /no se va a poder medir/)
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
  assert.match(avisos[0], /^Grupo chico: solo se ve un efecto grande \(de ±33%/)
  assert.match(avisos[1], /sin descontar/)
  assert.match(avisos[2], /se midió de nuevo \(la medida anterior era del 1\/5\/2027\)/)
  assert.match(avisos[3], /se pisan/)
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
  assert.equal(escenarioEn(es, e),
    'Si a cada grupo de hoy se le manda una acción como las que ya se midieron (al grupo entero, sin control), sumaría hasta $ 140.000 en el mes (entre $ 73.360 y $ 206.640), con 3 acciones medidas.')
  // Sin ninguna medida, lo dice; con medidas de otros tipos, también.
  assert.deepEqual(escenarioConAccion(grupos, { medidas: 0, todas: null, por_tipo: {} }), { estado: 'sin_medidas' })
  assert.deepEqual(escenarioConAccion(grupos, null), { estado: 'sin_medidas' })
  assert.match(escenarioEn(es, { estado: 'sin_medidas' }), /^Todavía no hay acciones medidas: el escenario con acción sale cuando se mida la primera/)
  // Con una sola acción medida, en singular.
  const una = escenarioConAccion([{ clave: 'riesgo', clientes: 10 }], { ...rend, por_tipo: { riesgo: { ...rend.por_tipo.riesgo!, acciones: 1 } } })
  assert.match(escenarioEn(es, una), /como la que ya se midió .* con 1 acción medida\.$/)
  assert.match(escenarioEn(es, escenarioConAccion([{ clave: 'segmento', clientes: 5 }], { ...rend, medidas: 1 })), /^Hay 1 acción medida, pero a otro tipo/)
  const soloSegmento = escenarioConAccion([{ clave: 'segmento', clientes: 500 }], rend)
  assert.deepEqual(soloSegmento, { estado: 'sin_tipo', medidas: 3 })
  assert.match(escenarioEn(en, soloSegmento), /^There are 3 measured actions/)
  assert.equal(rendimientoEn(es, rend), 'Con 3 acciones medidas: en promedio, $ 800 por cliente por mes (entre $ 447 y $ 1.153).')
  assert.equal(rendimientoEn(es, { ...rend, todas: { ...rend.todas!, acciones: 1 } }),
    'Con 1 acción medida: $ 800 por cliente por mes (entre $ 447 y $ 1.153).')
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
    for (const x of ['sin_antes', 'antes_en_parte', 'dispar']) t(`clientesVip.acciones.aviso.${x}`)
  }
})

console.log(`acciones: ${pasaron} pruebas OK`)
