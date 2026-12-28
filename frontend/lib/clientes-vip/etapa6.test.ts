// Pruebas de la pantalla de la etapa 6 de Clientes VIP (tarjetas #14, #15 y #16, 22/12/2026): npm run test:clientes-vip
// Los rangos siempre en orden, el estado de una pieza como puntito y palabra, qué mostrar con «Acá va», «calculando»,
// «fallo» o «desactualizado», las barras al 100% de la composición, las partes de la caída, la lista de la selección,
// las filas de «Otros datos», las fechas en hora de Montevideo y las claves de los pedidos. Además: las dos
// herramientas nuevas en la URL y en el menú, sus estados vacíos con «Acá va», que cada una pida lo suyo una sola vez y
// que todos los textos nuevos estén en es, en y pt. Todos los números son inventados.
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import {
  DIMENSIONES_DE_COMPOSICION, PIEZAS, TIPOS_DE_ARCHIVO, TOPE_POR_DEFECTO, accionDeLaPieza, barraAl100, claveDeLaComposicion,
  claveDeLoyalty, claveDelPeso, coberturaEnUnaLinea, colorDeTramo, conSigno, enOrden, estadoDeLaPieza, falloConLoAnterior,
  fechaEnMontevideo, ladoDeLaParte, leerMesEscrito, loQueFaltaEnLaRegla, mesesEnPalabras, partesDeLaCaida, partesQueSeVen,
  pesoDelMes, piezasEnOrden, puedeFaltarElPermiso, queHacerConLaLista, queMostrar, queMostrarDeLaComposicion, seVuelveAPedir,
  sinCortes, textoDeLaVariacion, textoDelPeso, textoDelRango, topeValido, trimestreDe, trimestresDeLaVentana, ventanaEnMeses,
} from './etapa6'
import { HERRAMIENTAS, HERRAMIENTAS_DEL_MENU, PARTES, herramientaDeLaRuta, linkA, lineasDeEstado, rutaDe, type LoQueYaLlego } from './herramientas'
import type { Traducir } from './filtro'
import type { LoyaltyVip, PiezaEtapa6Vip, SeleccionVip } from './tipos'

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
const llano = (x: string | null) => (x ?? '').replace(/ /g, ' ')
const archivo = (a: string) => readFileSync(join(process.cwd(), a), 'utf8')

prueba('el rango va siempre en orden y dice «entre X% y Y%» en el idioma de la pantalla', () => {
  assert.deepEqual(enOrden([3.8, 3.1]), [3.1, 3.8])
  assert.deepEqual(enOrden([1, 2]), [1, 2])
  assert.equal(textoDelRango(es, [3.8, 3.1]), 'entre 3,1% y 3,8%')
  assert.equal(textoDelRango(en, [3.1, 3.8]), 'between 3,1% and 3,8%')
  assert.equal(textoDelRango(pt, [3.1, 3.8]), 'entre 3,1% e 3,8%')
  // El peso: exacto o, con IVA, el rango («Estimación»: el piso es × 1,00 por la venta exenta).
  assert.equal(textoDelPeso(es, { pct: 12.34, rango: null }), '12,3%')
  assert.equal(textoDelPeso(es, { pct: 11.2, rango: [12.1, 10.3] }), 'entre 10,3% y 12,1%')
  assert.equal(textoDelPeso(es, { pct: null, rango: null }), '—')
  // La variación en puntos, con su rango en orden y el signo menos de verdad.
  assert.equal(conSigno(-1.25), '−1,3')
  assert.equal(textoDeLaVariacion(es, { valor: 0.4, rango: null }), '+0,4 puntos')
  assert.equal(textoDeLaVariacion(es, { valor: 0.4, rango: [1.1, -0.2] }), '+0,4 puntos (entre −0,2 y +1,1)')
  assert.equal(textoDeLaVariacion(es, null), null)
})

prueba('el estado de una pieza es un puntito y una palabra (Falta gris, Cargado verde, Parcial o Calculando ámbar)', () => {
  assert.deepEqual(estadoDeLaPieza(es, 'falta'), { color: 'gris', palabra: 'Falta' })
  assert.deepEqual(estadoDeLaPieza(es, 'cargado'), { color: 'verde', palabra: 'Cargado' })
  assert.deepEqual(estadoDeLaPieza(es, 'parcial'), { color: 'ambar', palabra: 'Parcial' })
  assert.deepEqual(estadoDeLaPieza(en, 'calculando'), { color: 'ambar', palabra: 'Calculating' })
  // Nada de fondos pastel: la pieza usa PuntoYPalabra. El rojo, solo para un error de verdad (un cálculo que falló),
  // como puntito.
  const piezas = archivo('components/clientes-vip/Etapa6Piezas.tsx')
  assert.ok(/export function PuntoYPalabra/.test(piezas) && !/bg-(red|amber|emerald)-(50|100|200)(?![0-9])/.test(piezas))
  for (const e of ['falta', 'cargado', 'parcial', 'calculando'] as const) assert.notEqual(estadoDeLaPieza(es, e).color, 'rojo')
})

prueba('qué mostrar: «Acá va», calculando, falló, desactualizado o lo calculado; y cuándo se vuelve a mirar', () => {
  assert.equal(queMostrar(null), 'cargando')
  assert.equal(queMostrar({ aca_va: 'Acá va: falta la venta de todos los clientes; la pasa inteligencia comercial.' }), 'aca_va')
  assert.equal(queMostrar({ aca_va: null, calculando: true, mensaje: 'Se está calculando…' }), 'calculando')
  assert.equal(queMostrar({ fallo: true, mensaje: 'No se pudo calcular: error.' }), 'fallo')
  assert.equal(queMostrar({ desactualizado: true }), 'desactualizado')
  assert.equal(queMostrar({ desactualizado: false }), 'listo')
  // Se vuelve a mirar mientras calcula (también si se ve lo anterior y recalcula); con «Acá va» o falló, no.
  assert.equal(seVuelveAPedir({ calculando: true }), true)
  assert.equal(seVuelveAPedir({ desactualizado: true }), true)
  assert.equal(seVuelveAPedir({ aca_va: 'Acá va: …' }), false)
  assert.equal(seVuelveAPedir({ fallo: true }), false)
  assert.equal(seVuelveAPedir(null), false)
  // Una sincronización que falló por el permiso del paquete de Salesforce.
  assert.equal(puedeFaltarElPermiso('HTTPStatusError: 401'), true)
  assert.equal(puedeFaltarElPermiso('TimeoutError'), false)
  assert.equal(puedeFaltarElPermiso(null), false)
})

prueba('la composición: cada barra suma 100% con el «sin dato» al final; con «Acá va», sin barra; con menos de 10, el aviso', () => {
  const r = {
    con_dato: 80, de: 100, sin_dato: { etiqueta: 'Sin dato', pct: 20 }, base: 'pct: sobre todos los del grupo',
    valores: [{ valor: 'Femenino', pct: 45.1, pct_de_los_con_dato: 56.4 }, { valor: 'Masculino', pct: 34.8, pct_de_los_con_dato: 43.5 },
              { valor: 'Otro', pct: 0, pct_de_los_con_dato: 0 }],
  }
  const b = barraAl100(r)!
  assert.deepEqual(b.map((x) => x.valor), ['Femenino', 'Masculino', 'Sin dato'])   // lo que es 0 no ocupa lugar
  assert.equal(b[b.length - 1].sinDato, true)
  assert.ok(Math.abs(b.reduce((a, x) => a + x.ancho, 0) - 100) < 1e-9)               // 45,1 + 34,8 + 20 = 99,9 → 100
  assert.equal(b[0].deLosConDato, 56.4)
  assert.equal(barraAl100({ aca_va: 'Acá va: falta el sexo…' }), null)
  assert.deepEqual([...DIMENSIONES_DE_COMPOSICION], ['sexo', 'edad', 'quintil', 'canal', 'tipo'])
  const base = { grupo: 'Bajaron la frecuencia', clave: 'frecuencia', mes: '2026-11', clientes_del_grupo: 8, en_el_perfil: 8, sobre: 'Sobre 8' }
  assert.equal(queMostrarDeLaComposicion({ ...base, composicion: null, aviso: 'El grupo tiene menos de 10 clientes en el perfil: solo cuántos son.' }), 'aviso')
})

const caida = (cambios: Partial<NonNullable<SeleccionVip['caida']>>): NonNullable<SeleccionVip['caida']> => ({
  es_estimacion: true, regla: 'Estimación…', supuesto: 'Supuesto…', ventanas: { S: '2024-T1 a 2024-T4', L: '2025-T3 a 2026-T2', P: '2022-T3 a 2023-T2' },
  horizonte_trimestres: 6, V_S: 1000, V_L: 700, D: 300, g: 0.95,
  A: { valor: 50 }, B: { valor: 150, rango: [180, 120] }, C: { valor: 100, rango: [70, 130] }, ...cambios,
})

prueba('la caída: D = A + B + C en una barra partida, con el rango en orden; sin P, A sola y B y C juntas', () => {
  const x = partesDeLaCaida(caida({}))
  assert.deepEqual(x.partes.map((p) => p.clave), ['A', 'B', 'C'])
  assert.equal(x.partida, true)
  assert.equal(x.juntas, false)
  assert.deepEqual(x.partes[1].rango, [120, 180])
  assert.ok(Math.abs(x.partes.reduce((a, p) => a + p.ancho, 0) - 100) < 1e-9)
  assert.equal(x.partes[0].valor + x.partes[1].valor + x.partes[2].valor, 300)
  // Sin P: A y BC (y el «Acá va» del servidor lo dice).
  const sinP = partesDeLaCaida(caida({ B: null, C: null, BC: { valor: 250 }, aca_va: 'Acá va: hacen falta 6 trimestres…' }))
  assert.deepEqual(sinP.partes.map((p) => p.clave), ['A', 'BC'])
  assert.equal(sinP.juntas, true)
  // La tienda creció (A resta): no se dibuja como una barra partida, cada parte va con su signo.
  const conSignos = partesDeLaCaida(caida({ A: { valor: -80 }, B: { valor: 230 }, C: { valor: 150 } }))
  assert.equal(conSignos.partida, false)
})

prueba('bajar la lista: 409 es el «Acá va» (no baja nada); desactualizada, avisa antes; si no, baja', () => {
  assert.equal(queHacerConLaLista(409, null), 'acaVa')
  assert.equal(queHacerConLaLista(200, '1'), 'avisar')
  assert.equal(queHacerConLaLista(200, '0'), 'bajar')
  assert.equal(queHacerConLaLista(200, null), 'bajar')
  assert.equal(queHacerConLaLista(500, null), 'error')
  // La pantalla lee la cabecera expuesta y el detail del 409.
  const s = archivo('components/clientes-vip/Seleccion.tsx')
  assert.ok(s.includes('r.headers.get("X-Lista-Desactualizada")'))
  assert.ok(s.includes('{t(`${K}.hoy.bajarIgual`)}'))
})

const pieza = (clave: PiezaEtapa6Vip['clave'], cambios: Partial<PiezaEtapa6Vip> = {}): PiezaEtapa6Vip => ({
  clave, nombre: clave, estado: 'falta', quien: 'Fidelidad', tarjeta: '#14', columnas: [], aca_va: null, ultima: null, ...cambios,
})

prueba('«Otros datos»: una fila por pieza en orden, la acción de cada una y la cobertura en una línea', () => {
  const desordenadas = ['salesforce', 'tienda', 'persona', 'regla', 'marca_propia', 'documentos', 'loyalty', 'todos']
    .map((c) => pieza(c as PiezaEtapa6Vip['clave']))
  assert.deepEqual(piezasEnOrden(desordenadas).map((p) => p.clave), [...PIEZAS])
  // «Cargar» solo con permiso de carga; la regla lleva a Selección › La regla; Salesforce, a Loyalty › En Salesforce.
  assert.deepEqual(accionDeLaPieza('persona', true), { tipo: 'cargar', carga: 'persona' })
  assert.equal(accionDeLaPieza('persona', false), null)
  assert.deepEqual(accionDeLaPieza('regla', false), { tipo: 'ir', herramienta: 'seleccion', ancla: 'regla' })
  assert.deepEqual(accionDeLaPieza('salesforce', true), { tipo: 'ir', herramienta: 'loyalty', ancla: 'salesforce' })
  for (const t of TIPOS_DE_ARCHIVO) assert.deepEqual(accionDeLaPieza(t, true), { tipo: 'cargar', carga: t })
  // La ancla de cada «ir» es una parte de esa herramienta.
  assert.ok(PARTES.seleccion!.includes('regla') && PARTES.loyalty!.includes('salesforce'))
  // La cobertura, solo con conteos.
  assert.equal(llano(coberturaEnUnaLinea(es, pieza('persona', { cobertura: { con_sexo: 1200, con_anio: 900, de: 1500 } }))),
    'Sexo de 1.200 y edad de 900, de 1.500 VIP')
  // Los meses en palabras, como el resto de la plataforma (antes «de 2024-12 a 2026-11»).
  assert.equal(coberturaEnUnaLinea(es, pieza('tienda', { cobertura: { meses: 24, desde: '2024-12', hasta: '2026-11', con_iva: true } })),
    '24 meses, de diciembre 2024 a noviembre 2026 (con IVA)')
  assert.equal(coberturaEnUnaLinea(es, pieza('loyalty', {
    ultima: { id: 1, fecha: null, filas: 10, archivo: 'x.csv', resultado: {}, cobertura: { meses_en_total: 12, desde: '2025-12', hasta: '2026-11' } } })),
    '12 meses, de diciembre 2025 a noviembre 2026')
  assert.equal(coberturaEnUnaLinea(es, pieza('regla')), null)
  // Sin la conexión a Marketing Cloud: lo conecta Ivan, y lo mismo en Loyalty y en Datos (antes, dos frases distintas
  // para el mismo faltante). La pantalla nunca escribe en Salesforce.
  for (const t of [es, en, pt]) assert.equal(t('clientesVip.etapa6.otrosDatos.sinConectar'), t('clientesVip.etapa6.loyalty.sf.sinConexion'))
  assert.equal(es('clientesVip.etapa6.otrosDatos.sinConectar'), 'Acá va: falta conectar Salesforce (Marketing Cloud), solo para leer; lo conecta Ivan.')
  // Sin números de tarjeta de la pizarra en lo que se lee.
  assert.ok(!otrosTexto().includes('p.tarjeta'))
  const otros = archivo('components/clientes-vip/OtrosDatos.tsx')
  assert.ok(otros.includes('p.configurada === false') && otros.includes('`${K}.sinConectar`'))
})

prueba('las fechas, en hora de Montevideo (nunca la UTC del registro)', () => {
  // 00:03 UTC del 23/12 son las 21:03 del 22/12 en Montevideo.
  assert.equal(fechaEnMontevideo('2026-12-23T00:03:22Z'), '22/12/2026 21:03')
  assert.equal(fechaEnMontevideo(null), null)
  assert.equal(fechaEnMontevideo('no es una fecha'), null)
  assert.equal(trimestreDe('2026-11'), '2026-T4')
  assert.equal(trimestreDe('2026-01'), '2026-T1')
})

prueba('cada pedido una sola vez: las claves cambian con lo que cambia el pedido y con nada más', () => {
  assert.equal(claveDelPeso('2026-10', 2), claveDelPeso('2026-10', 2))
  assert.notEqual(claveDelPeso(null, 2), claveDelPeso('2026-10', 2))
  assert.notEqual(claveDelPeso('2026-10', 2), claveDelPeso('2026-10', 3))
  assert.notEqual(claveDeLoyalty(null, 'canal=salon', 0), claveDeLoyalty(null, '', 0))
  assert.notEqual(claveDeLaComposicion('frecuencia', '2026-10', '', 0), claveDeLaComposicion('en_riesgo', '2026-10', '', 0))
  assert.deepEqual(pesoDelMes([{ mes: '2026-10' }, { mes: '2026-11' }], '2026-11'), { mes: '2026-11' })
  assert.equal(pesoDelMes([{ mes: '2026-10' }], '2026-11'), null)
  // El tope de la venta de todos los clientes.
  assert.equal(TOPE_POR_DEFECTO, 50_000)
  assert.equal(topeValido('50.000'), 50_000)
  assert.equal(topeValido('200000'), 200_000)
  assert.equal(topeValido('250000'), null)
  assert.equal(topeValido('99'), null)
})

prueba('Selección y Loyalty salieron de la pantalla (28/12/2026): sus links llevan a la herramienta más cercana', () => {
  // Siguen en HERRAMIENTAS (sus links guardados y la ruta), pero no están en el menú: Ivan, 28/12, «sacar las tres».
  assert.ok(HERRAMIENTAS.includes('seleccion') && HERRAMIENTAS.includes('loyalty'))
  assert.equal(rutaDe('seleccion'), '/clientes-vip/seleccion')
  assert.equal(herramientaDeLaRuta('/clientes-vip/loyalty?canal=ecommerce#salesforce'), 'loyalty')
  // Loyalty lleva al Perfil de clientes y Selección al Resumen, con el mes y el filtro.
  assert.equal(linkA('loyalty', 'mes=2026-10&sexo=femenino'), '/clientes-vip/perfil?mes=2026-10&sexo=femenino')
  assert.equal(linkA('seleccion', 'mes=2026-10'), '/clientes-vip?mes=2026-10')
  assert.ok(!(HERRAMIENTAS_DEL_MENU as readonly string[]).includes('seleccion') && !(HERRAMIENTAS_DEL_MENU as readonly string[]).includes('loyalty'))
  for (const h of ['seleccion', 'loyalty'] as const) {
    assert.ok(existsSync(join(process.cwd(), `app/(dashboard)/clientes-vip/${h}/page.tsx`)), h)
    assert.ok(archivo(`app/(dashboard)/clientes-vip/${h}/page.tsx`).includes(`<HaciaLaPagina h="${h}" />`), h)
  }
  // Datos volvió a tener su página (la calidad de los datos), sin «Otros datos».
  const datos = archivo('app/(dashboard)/clientes-vip/datos/page.tsx')
  assert.ok(datos.includes('<PanelDeCalidad ') && !datos.includes('<HaciaLaPagina') && !datos.includes('<OtrosDatos'))
  // Los componentes quedan (con sus partes), por si llegan los datos.
  const sel = archivo('components/clientes-vip/Seleccion.tsx')
  for (const p of PARTES.seleccion!) assert.ok(sel.includes(`id="${p}"`), p)
  const loy = archivo('components/clientes-vip/Loyalty.tsx')
  for (const p of PARTES.loyalty!) assert.ok(loy.includes(`id="${p}"`), p)
  for (const t of [es, en, pt]) for (const p of PARTES.loyalty!) assert.ok(t(`clientesVip.herramientas.partes.${p}`).length >= 3, p)
  // La fila del celular recorre las del menú (sin estas dos), no todas las herramientas.
  const marco = archivo('components/clientes-vip/MarcoVip.tsx')
  assert.equal(marco.split('HERRAMIENTAS.map(').length - 1, 0)
  assert.ok(marco.includes('HERRAMIENTAS_DEL_MENU.map('))
})

prueba('la línea de estado de Selección y Loyalty sale solo si lo de esa herramienta ya llegó', () => {
  const base: LoQueYaLlego = { gestion: null, acciones: null, tablero: null, grupo: null, hayFiltro: false }
  assert.equal(lineasDeEstado(es, 'es', base)['seleccion'], null)
  assert.equal(lineasDeEstado(es, 'es', base)['loyalty'], null)
  const hoy = { ventana_entonces: 'x', ventana_hoy: 'y', seguirian: { clientes: 900, venta_hoy: 1, venta_entonces: 1 },
    saldrian: { clientes: 120, venta_hoy: 1, venta_entonces: 1 }, entrarian: { clientes: 95, venta_hoy: 1, venta_entonces: 1 },
    umbral_entonces: null, umbral_hoy: null, aviso_tope: null, regla: '' }
  const seleccion = { estado: { estado: 'lista' }, regla_cargada: null, hoy } as SeleccionVip
  assert.equal(lineasDeEstado(es, 'es', { ...base, seleccion })['seleccion'], 'Saldrían 120 · entrarían 95')
  assert.equal(lineasDeEstado(es, 'es', { ...base, seleccion: { ...seleccion, hoy: undefined, aca_va: 'Acá va: …' } })['seleccion'], 'Acá va: falta un dato')
  assert.equal(lineasDeEstado(en, 'en', { ...base, seleccion: { ...seleccion, hoy: undefined, calculando: true } })['seleccion'], 'Calculating…')
  const loyalty = { estado: { estado: 'lista' }, meses: [{ mes: '2026-11', puntos_ganados: 1, puntos_canjeados: 1, canjes: 1,
    socios_con_canje: 1, vip_activos: 10, pct_activos_que_canjearon: 12.5 }] }
  assert.equal(lineasDeEstado(es, 'es', { ...base, loyalty })['loyalty'], '12,5% de los activos canjeó en noviembre 2026')
  assert.equal(lineasDeEstado(pt, 'pt', { ...base, loyalty: { estado: { estado: 'fallo' }, fallo: true } })['loyalty'], 'Não foi possível calcular')
  // La entrada (su grilla) no pide la selección ni Loyalty: los toma de lo que ya llegó.
  const entrada = archivo('components/clientes-vip/GrillaDeHerramientas.tsx')
  assert.ok(entrada.includes('seleccion: v.e6.seleccion.datos, loyalty: v.e6.loyalty.datos'))
  assert.ok(!/clientesVipEtapa6Api/.test(entrada))
})

prueba('que no pida de más: cada herramienta pide lo suyo al abrirse, y la composición y el historial al abrirlos', () => {
  const g = archivo('components/clientes-vip/useEtapa6.ts')
  // El peso: en el Resumen y en Análisis, con el mismo pedido (una vez por mes y vuelta).
  assert.ok(g.includes('ve && (herramienta === "resumen" || herramienta === "analisis")'))
  assert.equal(g.split('clientesVipEtapa6Api.peso(').length - 1, 1)
  // Selección, Loyalty y Salesforce, y «qué falta» y la marca propia, solo en su herramienta.
  assert.ok(g.includes('const enSeleccion = ve && herramienta === "seleccion";'))
  assert.ok(g.includes('const enLoyalty = ve && herramienta === "loyalty";'))
  assert.ok(g.includes('const enDatos = ve && herramienta === "datos";'))
  // «Qué falta» y la marca propia son de «Otros datos», que salió de la pantalla: se piden recién cuando ese bloque se
  // dibuja (28/12/2026: Datos volvió a tener página y, sin esto, salían dos pedidos que nadie leía).
  assert.equal(g.split('usePedido<EstadoEtapa6Vip>(enDatos && quiereOtrosDatos,').length - 1, 1)
  assert.equal(g.split('usePedido<MarcaPropiaVip>(enDatos && quiereOtrosDatos,').length - 1, 1)
  assert.ok(archivo('components/clientes-vip/OtrosDatos.tsx').includes('useEffect(() => { abrirOtrosDatos(); }, [abrirOtrosDatos]);'))
  for (const f of ['seleccion', 'loyalty', 'salesforce', 'estado', 'marcaPropia', 'cargas', 'composicion']) {
    assert.equal(g.split(`clientesVipEtapa6Api.${f}(`).length - 1, 1, f)
  }
  // El historial, recién al abrir el desplegable; la composición, una vez por clave.
  assert.ok(g.includes('enDatos && quiereHistorial'))
  // Una que está en camino no sale de nuevo; una que salió de lo guardado (hasta 20) o que falló, sí (antes quedaba
  // «Trayendo…» para siempre: la clave seguía en `pedidas` aunque ya no estuviera guardada).
  assert.ok(g.includes('if (pedidas.current.has(clave) || (ya && !ya.error && !otraVez)) return;'))
  assert.ok(g.includes('.finally(() => { pedidas.current.delete(clave); })'))
  // Lo que ya llegó para ese pedido no se vuelve a pedir, y cada pedido sale un instante después (setTimeout 0).
  assert.ok(g.includes('if (ya?.clave === clave && !ya.error) return;'))
  assert.ok(g.includes('return () => { vigente = false; clearTimeout(salir); };'))
  // Mientras calcula se vuelve a mirar cada 20 s, y solo mientras se está en la herramienta.
  assert.ok(g.includes('const CADA = 20_000;'))
  assert.ok(g.includes('useVolverAMirar(enSeleccion && seleccion.alDia && seVuelveAPedir(seleccion.datos)'))
  // Ningún componente nuevo pide por su cuenta lo que ya guarda el proveedor.
  for (const c of ['Seleccion', 'Loyalty', 'PesoEnLaTienda', 'OtrosDatos', 'Composicion']) {
    const texto = archivo(`components/clientes-vip/${c}.tsx`)
    for (const f of ['peso', 'seleccion', 'loyalty', 'salesforce', 'estado', 'marcaPropia', 'composicion']) {
      assert.ok(!texto.includes(`clientesVipEtapa6Api.${f}(`), `${c}: ${f}`)
    }
  }
})

prueba('los estados vacíos dicen «Acá va» con qué falta y quién lo pasa, y con permiso se puede cargar', () => {
  const sel = archivo('components/clientes-vip/Seleccion.tsx')
  assert.ok(/que === "aca_va" && d\?\.aca_va && \(\s*<AcaVaDelServidor/.test(sel))
  assert.ok(sel.includes('v.setCargando("todos")'))
  const loy = archivo('components/clientes-vip/Loyalty.tsx')
  assert.ok(loy.includes('v.setCargando("loyalty")'))
  // Salesforce sin conexión: «Acá va», la pasa Ivan.
  assert.match(es('clientesVip.etapa6.loyalty.sf.sinConexion'), /^Acá va: .*Ivan/)
  // Los «Acá va» dicen quién lo pasa.
  assert.match(es('clientesVip.etapa6.seleccion.acaVa.quien'), /inteligencia comercial.*Fidelidad/)
  // Perfil: sexo y edad con su reparto o el «Acá va» del servidor (ya no un «Acá va» fijo).
  const perfil = archivo('components/clientes-vip/Perfil.tsx')
  assert.ok(perfil.includes('r={p.sexo}') && perfil.includes('r={p.edad}') && !perfil.includes('sexoYEdadFalta'))
  // La ficha: el «Acá va» de abajo queda solo para los 10 artículos; nunca la fecha de nacimiento.
  const ficha = archivo('components/clientes-vip/ListaClientes.tsx')
  assert.ok(ficha.includes('t("clientesVip.etapa6.ficha.articulos")') && !/fecha_nacimiento|nacimiento/.test(ficha))
})

prueba('las cargas nuevas van adentro de «Cargar archivo» y se leen en el lector aparte (Cancelar corta)', () => {
  const carga = archivo('components/clientes-vip/CargarArchivo.tsx')
  assert.ok(carga.includes('<QueArchivoEs') && carga.includes('<OtraCarga'))
  assert.ok(carga.includes('filasConCedula(r.filas, r.cedulas ?? [])') && carga.includes('data.cedulas?.sin_clave'))
  const otra = archivo('components/clientes-vip/OtraCarga.tsx')
  assert.ok(otra.includes('new Worker(new URL("../../lib/clientes-vip/lector.worker.ts", import.meta.url))'))
  assert.ok(otra.includes('lector.current?.terminate()'))
  assert.ok(!otra.includes('await leerOtraCarga('))     // no lee en la pantalla
  const lector = archivo('lib/clientes-vip/lector.worker.ts')
  assert.ok(lector.includes('leerOtraCarga(archivo, tipo, opciones'))
  // La casilla de «es la lista entera» arranca sin marcar.
  assert.ok(otra.includes('reemplazar: false'))
  // Un solo botón principal por vista: «Subir».
  assert.equal(otra.split('btn-primary').length - 1, 2)   // «Elegir archivo» (paso elegir) y «Subir» (paso revisar)
})

prueba('los textos nuevos están en es, en y pt, y ninguno queda fijo en el componente', () => {
  type N = { [k: string]: N | string }
  const claves = (n: N, base = ''): string[] =>
    Object.entries(n).flatMap(([k, v]) => (typeof v === 'string' ? [`${base}${k}`] : claves(v, `${base}${k}.`)))
  const de = (idioma: string) => ((leer(idioma).clientesVip as N).etapa6 as N)
  const enEs = claves(de('es')).sort()
  assert.deepEqual(claves(de('en')).sort(), enEs)
  assert.deepEqual(claves(de('pt')).sort(), enEs)
  // Cada clave que usan los componentes nuevos existe en los tres idiomas (las de `${K}.…` se resuelven con su K).
  const nuevos = ['Seleccion', 'Loyalty', 'PesoEnLaTienda', 'Composicion', 'OtrosDatos', 'OtraCarga', 'Etapa6Piezas']
  let usadas = 0
  for (const c of nuevos) {
    const texto = archivo(`components/clientes-vip/${c}.tsx`)
    const k = /const K = "([^"]+)";/.exec(texto)?.[1]
    const fijas = [...texto.matchAll(/\bt\("(clientesVip\.[\w.-]+)"/g)].map((m) => m[1])
    const conK = k ? [...texto.matchAll(/\bt\(`\$\{K\}\.([\w.-]+)`/g)].map((m) => `${k}.${m[1]}`) : []
    for (const clave of [...fijas, ...conK]) {
      for (const t of [es, en, pt]) t(clave)
      usadas++
    }
  }
  assert.ok(usadas > 150, String(usadas))
  // Nada debajo de 12 px ni en mayúsculas espaciadas en lo nuevo (Lucía, regla 2).
  for (const c of nuevos) {
    const texto = archivo(`components/clientes-vip/${c}.tsx`)
    assert.ok(!/text-\[(9|10|11)px\]/.test(texto) && !/uppercase/.test(texto), c)
  }
  // Nada de promociones (Emilia).
  assert.ok(!JSON.stringify(de('es')).toLowerCase().includes('promo'))
  // Los nombres de las dos herramientas entran en la barra del celular.
  for (const t of [es, en, pt]) for (const h of ['seleccion', 'loyalty']) assert.ok(t(`clientesVip.herramientas.nombre.${h}`).length <= 12)
})

// ---------------------------------------------------------------------------
// Lo que encontraron la prueba y la revisión (23/12/2026)
// ---------------------------------------------------------------------------

function otrosTexto() { return archivo('components/clientes-vip/OtrosDatos.tsx') }

prueba('los meses y los trimestres en palabras, en los tres idiomas', () => {
  assert.equal(ventanaEnMeses(es, '2024-T4 a 2025-T3', 'es'), 'octubre 2024 a septiembre 2025')
  assert.equal(ventanaEnMeses(es, '2025-T4', 'es'), 'octubre 2025 a diciembre 2025')
  assert.equal(ventanaEnMeses(en, '2024-T1 a 2024-T4', 'en'), 'January 2024 to December 2024')
  assert.equal(ventanaEnMeses(es, 'otra cosa', 'es'), 'otra cosa')
  assert.equal(mesesEnPalabras(es, '2026-01', '2026-11', 'es'), 'enero 2026 a noviembre 2026')
  assert.equal(mesesEnPalabras(es, '2026-11', '2026-11', 'es'), 'noviembre 2026')
  // Ningún «2026-11» ni «2024-T4» en lo que arma la pantalla de Selección y Loyalty.
  for (const c of ['Seleccion', 'Loyalty']) {
    const texto = archivo(`components/clientes-vip/${c}.tsx`)
    assert.ok(!/>\{m\.mes\}<|>\{f\.mes\}<|ventanas\.S,|desde: c\.desde,/.test(texto), c)
  }
})

prueba('la caída: cada parte dice si suma o achica (no «+» y «−»), y los montos no se cortan', () => {
  assert.equal(ladoDeLaParte(100, 50), 'sumaCaida')
  assert.equal(ladoDeLaParte(100, -30), 'achicaCaida')
  assert.equal(ladoDeLaParte(-100, -50), 'sumaCrecimiento')
  assert.equal(ladoDeLaParte(-100, 20), 'achicaCrecimiento')
  assert.equal(es('clientesVip.etapa6.seleccion.caida.lado.achicaCaida'), 'achica la caída')
  assert.ok(!sinCortes('$ 672,1 M').includes(' '))
  // Sin las letras S, L y P en lo que se lee.
  for (const t of [es, en, pt]) {
    assert.ok(!/\b[SLP]:/.test(t('clientesVip.etapa6.seleccion.caida.ventanasConP', { S: 'a', L: 'b', P: 'c' })))
    assert.ok(!/\bP está|\bS\b/.test(t('clientesVip.etapa6.seleccion.caida.horizonte', { h: 4 })))
  }
})

prueba('la regla: siempre dice por qué no se puede guardar, con las mismas cuentas que el servidor', () => {
  const base = { desde: '2024-10', hasta: '2025-09', criterio: 'top' as const, n: '', monto: '', meses: '0' }
  assert.equal(loQueFaltaEnLaRegla(base), null)
  assert.deepEqual(loQueFaltaEnLaRegla({ ...base, desde: '' }), { clave: 'faltaDesde' })
  assert.deepEqual(loQueFaltaEnLaRegla({ ...base, hasta: '' }), { clave: 'faltaHasta' })
  // Los últimos 12 meses que no empiezan con un trimestre tocan 5 (antes se guardaba y Selección entera daba «Acá va»).
  assert.deepEqual(loQueFaltaEnLaRegla({ ...base, desde: '2024-12', hasta: '2025-11' }), { clave: 'errorTrimestres', valores: { n: 5 } })
  assert.equal(trimestresDeLaVentana('2024-12', '2025-11'), 5)
  assert.equal(trimestresDeLaVentana('2025-02', '2025-04'), 2)
  // Tres meses con 6 meses mínimos: nadie calificaría.
  assert.deepEqual(loQueFaltaEnLaRegla({ ...base, desde: '2025-07', hasta: '2025-09', meses: '6' }),
    { clave: 'errorMesesMinDeMas', valores: { mm: 6, meses: 3 } })
  assert.deepEqual(loQueFaltaEnLaRegla({ ...base, desde: '2025-09', hasta: '2025-07' }), { clave: 'errorOrden' })
  // Firefox y Safari de la Mac dejan el campo de mes como texto: «10/2024» se entiende; lo que no, dice cómo escribirlo.
  assert.equal(leerMesEscrito('10/2024'), '2024-10')
  assert.equal(leerMesEscrito('2024-3'), '2024-03')
  assert.equal(leerMesEscrito('13/2024'), null)
  assert.equal(loQueFaltaEnLaRegla({ ...base, desde: '10/2024', hasta: '09/2025' }), null)
  assert.deepEqual(loQueFaltaEnLaRegla({ ...base, desde: 'octubre' }), { clave: 'errorFormato' })
  for (const t of [es, en, pt]) {
    for (const k of ['faltaDesde', 'faltaHasta', 'errorFormato', 'errorOrden', 'errorMeses', 'errorN', 'errorMonto', 'errorMesesMin']) t(`clientesVip.etapa6.seleccion.ventana.${k}`)
    assert.ok(t('clientesVip.etapa6.seleccion.ventana.errorTrimestres', { n: 5 }).includes('5'))
    assert.ok(t('clientesVip.etapa6.seleccion.ventana.errorMesesMinDeMas', { mm: 6, meses: 3 }).includes('6'))
  }
  const sel = archivo('components/clientes-vip/Seleccion.tsx')
  assert.ok(sel.includes('loQueFaltaEnLaRegla(x)') && !sel.includes('(x.desde || x.hasta) &&'))
  assert.ok(sel.includes('aria-describedby={falta ? "regla-falta" : undefined}'))
})

prueba('«Bajar lista»: el nombre del botón empieza con lo que se ve (WCAG 2.5.3)', () => {
  for (const q of ['entran', 'salen']) assert.ok(es(`clientesVip.etapa6.seleccion.hoy.bajarDe.${q}`).startsWith(es('clientesVip.etapa6.seleccion.hoy.bajarLista')))
})

prueba('un recálculo que falló encima de uno anterior se muestra (tenue, con el aviso)', () => {
  assert.equal(falloConLoAnterior({ fallo: true, mensaje: 'no terminó' }, true), true)
  assert.equal(falloConLoAnterior({ fallo: true, mensaje: 'no terminó' }, false), false)
  assert.equal(falloConLoAnterior({ aca_va: 'Acá va', fallo: true }, true), false)
  assert.equal(falloConLoAnterior({}, true), false)
  assert.deepEqual(estadoDeLaPieza(es, 'fallo'), { color: 'rojo', palabra: 'Falló' })
  // La regla deducida no es «Parcial» en ámbar al lado de un «Acá va»: «Deducida», en gris.
  assert.deepEqual(estadoDeLaPieza(es, 'parcial', 'regla'), { color: 'gris', palabra: 'Deducida' })
  const sel = archivo('components/clientes-vip/Seleccion.tsx')
  assert.ok(sel.includes('e6.recalcular("seleccion")') && sel.includes('falloConLoAnterior(d, hayLoCalculado)'))
  assert.ok(archivo('components/clientes-vip/Loyalty.tsx').includes('e6.recalcular("loyalty")'))
})

prueba('los saltos de la barra, solo a las partes que están dibujadas', () => {
  const sin = { aca_va: 'Acá va: falta la venta de todos los clientes', estado: { estado: 'falta' }, regla_cargada: null } as SeleccionVip
  assert.equal(partesQueSeVen('seleccion', { seleccion: sin }), undefined)
  assert.equal(partesQueSeVen('seleccion', { seleccion: null }), undefined)
  assert.equal(partesQueSeVen('seleccion', { seleccion: { ...sin, aca_va: null, calculando: true } }), undefined)
  const con = { ...sin, aca_va: null, regla: { origen: 'deducida' }, hoy: {}, caida: {} } as unknown as SeleccionVip
  assert.deepEqual(partesQueSeVen('seleccion', { seleccion: con }), ['regla', 'hoy', 'caida'])
  assert.deepEqual(partesQueSeVen('loyalty', { loyalty: { aca_va: 'Acá va', estado: { estado: 'falta' } } as LoyaltyVip }), ['puntos-y-canjes', 'salesforce'])
  const loy = { estado: { estado: 'lista' }, meses: [], canje_y_permanencia: { regla: 'x' } } as unknown as LoyaltyVip
  assert.deepEqual(partesQueSeVen('loyalty', { loyalty: loy }), PARTES.loyalty)
  assert.deepEqual(partesQueSeVen('analisis', {}), PARTES.analisis)
  // Desde el 28/12/2026 la barra no salta a estas partes: lleva las herramientas del menú (HERRAMIENTAS_DEL_MENU).
})

prueba('«Cómo se compone»: el color sale del valor (no del lugar) y edad y quintil van en un solo tono', () => {
  assert.deepEqual(colorDeTramo('quintil', 'Q5'), { tipo: 'orden', i: 4, de: 5 })
  assert.deepEqual(colorDeTramo('quintil', 'Q4'), { tipo: 'orden', i: 3, de: 5 })   // con o sin Q5 en el grupo
  assert.deepEqual(colorDeTramo('edad', '18 a 24'), { tipo: 'orden', i: 0, de: 7 })
  assert.deepEqual(colorDeTramo('edad', '75 o más'), { tipo: 'orden', i: 6, de: 7 })
  assert.deepEqual(colorDeTramo('sexo', 'Femenino'), colorDeTramo('sexo', 'femenino'))
  assert.deepEqual(colorDeTramo('canal', 'Salón'), colorDeTramo('canal', 'Salon'))
  assert.deepEqual(colorDeTramo('tipo', 'Desconocido'), { tipo: 'gris' })
  // Sin el segundo verde (#008300), que no se distinguía del primero.
  const cats = ['Frescos', 'Rotisería', 'Almacén y limpieza', 'Electro y no alimentos', 'Mixto', 'Sin compras']
    .map((v) => colorDeTramo('tipo', v)).map((c) => (c.tipo === 'cat' ? c.i : -1))
  assert.ok(!cats.includes(5) && new Set(cats).size === cats.length)
})

prueba('Loyalty: puntos porcentuales, de Q5 a Q1, con escala, y en el celular las cinco columnas', () => {
  const loy = archivo('components/clientes-vip/Loyalty.tsx')
  assert.ok(loy.includes('clientesVip.etapa6.puntosPorcentuales') && loy.includes('b.quintil - a.quintil'))
  assert.ok(!loy.includes('hidden sm:table-cell`}>{t(`${K}.col.ganados`)'))
  assert.ok(loy.includes('marcas.map'))
  for (const t of [es, en, pt]) assert.ok(t('clientesVip.etapa6.puntosPorcentuales', { n: '+17,6' }).includes('+17,6'))
  // «Sincronizar» vuelve cuando llega la respuesta siguiente (antes quedaba en «Sincronizando…» para siempre).
  assert.ok(loy.includes('sinc.antes === sf'))
  // Sin nombres técnicos al fallar.
  for (const t of [es, en, pt]) assert.ok(!/data_extensions_read|HTTPStatusError/.test(t('clientesVip.etapa6.loyalty.sf.faltaPermiso')))
  assert.ok(puedeFaltarElPermiso('no terminó (HTTPStatusError)'))
})

prueba('el peso: sin variación si un año vino con IVA y el otro no, y con el filtro dice que es de todos', () => {
  const peso = archivo('components/clientes-vip/PesoEnLaTienda.tsx')
  assert.ok(peso.includes('fila.aviso ?') && peso.includes('`${K}.noSeCompara`') && peso.includes('`${K}.deTodos`'))
  assert.ok(peso.includes('onReintentar={e6.reintentarPeso}'))
  // La fila del total de la tienda la arma ¿Cómo nos fue? (/clientes-vip/analisis).
  const analisis = archivo('app/(dashboard)/clientes-vip/analisis/page.tsx')
  assert.ok(analisis.includes('sinComparar') && !analisis.includes('g && !hay ? pesoDelMes'))
  // Un solo rótulo «Estimación» en toda Clientes VIP.
  assert.ok(archivo('components/clientes-vip/Gestion.tsx').includes('className={ROTULO_ESTIMACION}'))
})

prueba('la carga: «¿Qué vas a cargar?» en un solo lugar, desplegable en el celular, foco y anuncios, y textos traducidos', () => {
  const carga = archivo('components/clientes-vip/CargarArchivo.tsx')
  assert.ok(carga.includes('{enElegir && <div className="mb-5"><QueArchivoEs'))
  assert.ok(carga.includes('id="que-archivo-cel"') && carga.includes('<optgroup'))
  assert.ok(!carga.includes('Elegir archivo</button>') && !carga.includes('aria-label="Cargar archivo de clientes VIP"'))
  const otra = archivo('components/clientes-vip/OtraCarga.tsx')
  assert.ok(otra.includes('role="status" aria-live="polite"') && otra.includes('titulo.current?.focus()'))
  assert.ok(otra.includes('`${K}.cargarOtro`') && otra.includes('`${K}.cerrar`') && otra.includes('`${K}.coberturaDocumentos`'))
  assert.ok(otra.includes('`${K}.faltanColumnas`'))
  for (const t of [es, en, pt]) {
    for (const c of ['id_cliente', 'sexo', 'fecha_nacimiento', 'nacimiento', 'cedula', 'mes', 'categoria', 'venta', 'ganados', 'canjeados', 'sku', 'marca_propia']) {
      t(`clientesVip.etapa6.otraCarga.columna.${c}`)
    }
  }
  // Los errores de useEtapa6, en el idioma de la pantalla.
  const u = archivo('components/clientes-vip/useEtapa6.ts')
  assert.ok(!/"No se pudo traer/.test(u))
})

prueba('después de subir «Sexo y edad», el perfil, el filtro y la composición se vuelven a pedir sin recargar', () => {
  const p = archivo('components/clientes-vip/ProveedorVip.tsx')
  // La vuelta de la persona va en el pedido del perfil; sube con la carga y cuando el perfil deja de estar «rearmando».
  assert.ok(p.includes('const pedidoPerfil = `${mes ?? ""}|${version}.${vueltaPersona}|${claveA}`;'))
  assert.ok(p.includes('if (tipo === "persona") setVueltaPersona((n) => n + 1);'))
  assert.ok(p.includes('hayQueVolverAPedir(null, !!perfilAlDia?.espera) || rearmando'))
  assert.ok(p.includes('if (estabaRearmando.current && !rearmando && perfilAlDia?.datos) setVueltaPersona((n) => n + 1);'))
  const u = archivo('components/clientes-vip/useEtapa6.ts')
  assert.ok(u.includes('const versionDeLaComposicion = `${version}.${vueltaPersona}`;'))
  assert.ok(u.includes('|${vueltaPersona}`') && u.includes('alCargarRef.current?.(tipo)'))
  assert.ok(archivo('components/clientes-vip/OtraCarga.tsx').includes('v.e6.despuesDeOtraCarga(r.tipo as TipoDeArchivo)'))
  assert.ok(archivo('components/clientes-vip/Composicion.tsx').includes('e6.claveDeComposicion(grupo)'))
})

prueba('las descripciones de las herramientas dicen lo que ahora vive en cada una', () => {
  assert.ok(es('clientesVip.herramientas.paraQue.perfil').includes('sexo, edad'))
  assert.ok(es('clientesVip.herramientas.paraQue.datos').includes('otros datos'))
})

console.log(`etapa6: ${pasaron} pruebas OK`)
