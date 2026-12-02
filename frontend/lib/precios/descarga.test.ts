/**
 * Pruebas de lib/precios/descarga.ts, lo que hace la página «Descargar todo»
 * por abajo: bajar del Storage, leer la semana, qué decir cuando algo falla,
 * lo que queda en la pestaña y Cancelar (revisión del 02/12/2026).
 *
 *     npm run test:precios
 *
 * Con un Storage falso que sirve las partes y el manifiesto de verdad de
 * contrato/ (los arman los scripts de Python; ver unir.test.ts) y cuenta cada
 * pedido: lo que se pide de más es transferencia del plan gratis.
 */
import * as fs from 'fs'
import * as path from 'path'
import {
  Descargas, LinkRechazado, PEDILE_LOS_NUEVOS, SinConexion, YaNoEsta, bajar, explicar, leerLaSemana, type Avance, type Traer,
} from './descarga'
import { HOST_DEL_STORAGE, armarExcel, bytesDe, crc32, leerManifiesto, leerZip, type Manifiesto } from './unir'

let fallos = 0
function ok(nombre: string, cond: boolean, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else { fallos++; console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`) }
}
function igual<T>(nombre: string, obtenido: T, esperado: T) {
  ok(nombre, JSON.stringify(obtenido) === JSON.stringify(esperado),
    `obtenido ${JSON.stringify(obtenido)}, esperado ${JSON.stringify(esperado)}`)
}
async function falla(nombre: string, f: () => unknown, cumple: (e: unknown) => boolean) {
  try {
    await f()
    ok(nombre, false, 'no falló')
  } catch (e) {
    ok(nombre, cumple(e), `falló con ${e instanceof Error ? `${e.name}: ${e.message}` : String(e)}`)
  }
}
const cancelado = (e: unknown) => e instanceof Error && e.name === 'AbortError'

const CONTRATO = path.join(__dirname, '..', '..', 'lib', 'precios', 'contrato')
const leer = (nombre: string) => new Uint8Array(fs.readFileSync(path.join(CONTRATO, nombre)))
const MANIFIESTO = leer('manifiesto.json')
const manifiesto = (): Manifiesto => leerManifiesto(JSON.parse(new TextDecoder().decode(MANIFIESTO)))
/** El archivo de contrato/ que corresponde a un link del Storage: el nombre de su clave. */
const archivoDe = (url: string) => decodeURIComponent(new URL(url).pathname.split('/').pop() ?? '')
const PARTE_1 = 'Precios Devoto 2026-12-07 (parte 1 de 2).xlsx'
const PARTE_2 = 'Precios Devoto 2026-12-07 (parte 2 de 2).xlsx'
const GEANT = 'Precios Geant 2026-12-07.xlsx'
const sinPausa = async () => {}
const aBytes = async (b: Blob) => new Uint8Array(await b.arrayBuffer())

/** Lo que contesta el Storage falso: un archivo, un status, que no hay red, o una respuesta armada con la señal. */
type Respuesta = Uint8Array<ArrayBuffer> | number | 'sin-red' | ((senal: AbortSignal) => Response)

/**
 * Un Storage falso: anota cada pedido (por archivo; las pruebas vacían la lista
 * entre intentos) y contesta lo que diga `contestar` para esa vez que se pide
 * el archivo o, si no dice, el archivo de contrato/.
 */
function storage(contestar: (archivo: string, vez: number) => Respuesta | undefined = () => undefined) {
  const pedidos: string[] = []
  const veces = new Map<string, number>()
  const traer: Traer = async (url, init) => {
    const senal = init.signal as AbortSignal
    if (senal.aborted) throw senal.reason
    const archivo = archivoDe(url)
    pedidos.push(archivo)
    veces.set(archivo, (veces.get(archivo) ?? 0) + 1)
    const r = contestar(archivo, veces.get(archivo)!) ?? leer(archivo)
    if (r === 'sin-red') throw new TypeError('Failed to fetch')
    if (typeof r === 'number') return new Response('<Error/>', { status: r })
    if (typeof r === 'function') return r(senal)
    return new Response(r, { headers: { 'content-length': String(r.byteLength) } })
  }
  return { traer, pedidos }
}

/** Un cuerpo que manda los primeros bytes y se corta al cancelar, como el de fetch con la señal abortada. */
function cuerpoQueSeCorta(datos: Uint8Array<ArrayBuffer>, senal: AbortSignal): ReadableStream<Uint8Array> {
  return new ReadableStream<Uint8Array>({
    start(c) {
      c.enqueue(datos.slice(0, 100))
      // Si la prueba no cancela, termina mal en vez de quedar colgada.
      const reloj = setTimeout(() => c.error(new TypeError('la prueba no canceló')), 2000)
      senal.addEventListener('abort', () => { clearTimeout(reloj); c.error(senal.reason) }, { once: true })
    },
  })
}

async function pruebasBajar() {
  console.log('bajar del Storage')
  const url = `https://${HOST_DEL_STORAGE}/storage/v1/s3/precios-semana/2026-12-07/${encodeURIComponent(GEANT)}?X-Amz-Signature=abc`
  const datos = leer(GEANT)
  const nada = new AbortController().signal
  let avisado = 0
  const bajado = await bajar(url, nada, b => { avisado += b }, storage().traer)
  ok('baja el archivo entero', Buffer.from(bajado).equals(Buffer.from(datos)))
  igual('y avisa lo que va llegando', avisado, datos.byteLength)
  const enPedazos = new ReadableStream<Uint8Array>({
    start(c) {
      for (let i = 0; i < datos.byteLength; i += 1000) c.enqueue(datos.slice(i, i + 1000))
      c.close()
    },
  })
  const sinLargo = await bajar(url, nada, () => {}, async () => new Response(enPedazos))
  ok('sin el largo y en pedazos, también', Buffer.from(sinLargo).equals(Buffer.from(datos)))
  let pedido: RequestInit = {}
  await bajar(url, nada, () => {}, async (_u, init) => { pedido = init; return new Response(datos) })
  igual('sin caché, sin cookies y sin decir de qué página viene', [pedido.cache, pedido.credentials, pedido.referrerPolicy],
    ['no-store', 'omit', 'no-referrer'])

  const contesta = (status: number): Traer => async () => new Response('<Error/>', { status })
  for (const status of [400, 401, 403]) {
    await falla(`un ${status}: el Storage no aceptó el link`, () => bajar(url, nada, () => {}, contesta(status)), e => e instanceof LinkRechazado)
  }
  await falla('un 404: el archivo ya no está', () => bajar(url, nada, () => {}, contesta(404)), e => e instanceof YaNoEsta)
  await falla('un 503: un error que dice el status', () => bajar(url, nada, () => {}, contesta(503)),
    e => e instanceof Error && !(e instanceof LinkRechazado) && e.message === 'El Storage contestó 503')
  await falla('sin red: SinConexion', () => bajar(url, nada, () => {}, async () => { throw new TypeError('Failed to fetch') }),
    e => e instanceof SinConexion)
  const cortado = new ReadableStream<Uint8Array>({ start(c) { c.enqueue(datos.slice(0, 10)); c.error(new TypeError('network error')) } })
  await falla('se corta a mitad: SinConexion', () => bajar(url, nada, () => {}, async () => new Response(cortado)), e => e instanceof SinConexion)
  const c = new AbortController()
  c.abort()
  await falla('cancelado: el error de la señal, no «se cortó la conexión»', () => bajar(url, c.signal, () => {}, storage().traer), cancelado)
}

async function pruebasSemana() {
  console.log('leer la semana (el manifiesto, desde «m»)')
  const nada = new AbortController().signal
  const link = `https://${HOST_DEL_STORAGE}/storage/v1/s3/precios-semana/2026-12-07/manifiesto.json`
    + '?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Date=20261207T071200Z&X-Amz-Expires=604800&X-Amz-Signature=abc'
  const martes = Date.UTC(2026, 11, 8, 12) // los links andan hasta el lunes 14 a las 7:12 (UTC)
  const martesQueViene = Date.UTC(2026, 11, 15, 12)
  const semana = (m: string | null, r: Respuesta | undefined, ahora: number, s = storage(() => r)) =>
    leerLaSemana(m, nada, s.traer, () => ahora)

  igual('sin «m»: el link no sirve', (await semana(null, undefined, martes)).tipo, 'no-sirve')
  igual('de otro lado: el link no sirve', (await semana('https://ejemplo.com/storage/v1/s3/x', undefined, martes)).tipo, 'no-sirve')
  const lista = await semana(link, MANIFIESTO, martes)
  igual('el link bien: la lista de la semana', lista.tipo === 'lista' ? lista.manifiesto.cadenas.map(c => c.cadena) : lista.tipo,
    ['Devoto', 'Géant'])

  // Lo que encontró la revisión: antes, cualquier 400/403/404 era «vencieron», con una fecha que todavía no había llegado.
  igual('un 403 antes de que venza: no sirve (cortado o tocado), no «vencieron»', (await semana(link, 403, martes)).tipo, 'no-sirve')
  igual('un 400 antes de que venza (la firma no da): lo mismo', (await semana(link.replace('abc', 'xyz'), 400, martes)).tipo, 'no-sirve')
  igual('cortado antes de la firma, el Storage lo rechaza: no sirve', (await semana(link.split('?')[0], 400, martes)).tipo, 'no-sirve')
  igual('un 404 antes de que venza: ya no están (el lunes se cambiaron)', (await semana(link, 404, martes)).tipo, 'ya-no-esta')

  const s = storage()
  const vencida = await semana(link, undefined, martesQueViene, s)
  igual('pasada la fecha del link: vencieron, con esa fecha', vencida.tipo === 'vencida' ? vencida.vence.toISOString() : vencida.tipo,
    '2026-12-14T07:12:00.000Z')
  igual('y sin pedirle nada al Storage', s.pedidos, [])
  igual('el link no dice la fecha, pero el manifiesto dice que ya pasó: vencieron',
    (await semana(link.split('?')[0], MANIFIESTO, martesQueViene)).tipo, 'vencida')
  let hora = Date.UTC(2026, 11, 14, 7, 11, 59)
  const enElBorde = await leerLaSemana(link, nada, storage(() => { hora += 2000; return 403 }).traer, () => hora)
  igual('vence mientras baja y el Storage dice 403: vencieron', enElBorde.tipo, 'vencida')

  const sinRed = await semana(link, 'sin-red', martes)
  ok('sin red: que revise la conexión', sinRed.tipo === 'error' && sinRed.mensaje.includes('Revisá la conexión'))
  const roto = await semana(link, new TextEncoder().encode('{no es json') as Uint8Array<ArrayBuffer>, martes)
  ok('lo que bajó no es un manifiesto: que pida los nuevos', roto.tipo === 'error' && roto.mensaje.includes('como se espera')
    && roto.mensaje.endsWith(PEDILE_LOS_NUEVOS))
  const otro = await semana(link, new TextEncoder().encode('{"version": 2}') as Uint8Array<ArrayBuffer>, martes)
  ok('un manifiesto de otra versión: dice el motivo', otro.tipo === 'error' && otro.mensaje.includes('(es de otra versión)'))
}

function pruebasExplicar() {
  console.log('qué decir cuando algo falla a mitad de camino')
  const vence = new Date(Date.UTC(2026, 11, 14, 7, 12))
  const martes = Date.UTC(2026, 11, 8, 12)
  const martesQueViene = Date.UTC(2026, 11, 15, 12)
  const nada = { armadas: [], algoBajado: false }

  const rechazado = explicar(new LinkRechazado('El Storage contestó 403'), vence, nada, martes)
  ok('403 antes de que venza: «no sirve», no «vencieron»', rechazado.startsWith('Este link no sirve') && !rechazado.includes('vencieron'),
    rechazado)
  ok('403 pasada la fecha: vencieron', explicar(new LinkRechazado(''), vence, nada, martesQueViene).startsWith('Los links de esta semana ya vencieron'))
  const noEstan = explicar(new YaNoEsta(''), vence, nada, martes)
  ok('404 antes de que venza: ya no están, cada lunes se cambian', noEstan.includes('ya no están') && noEstan.includes('cada lunes')
    && !noEstan.includes('vencieron'), noEstan)
  ok('404 pasada la fecha: vencieron', explicar(new YaNoEsta(''), vence, nada, martesQueViene).includes('ya vencieron'))
  igual('se cortó la conexión', explicar(new SinConexion(), vence, nada, martes), 'Se cortó la conexión mientras bajaba. Probá de nuevo.')
  igual('se cortó con algo ya bajado: al probar de nuevo baja solo lo que falta',
    explicar(new SinConexion(), vence, { armadas: ['Devoto'], algoBajado: true }, martes),
    'Se cortó la conexión mientras bajaba. Probá de nuevo. Lo que ya se bajó queda en esta pestaña: al probar de nuevo se baja solo lo que falta.')
  ok('sin memoria', explicar(new RangeError('Array buffer allocation failed'), vence, nada, martes).startsWith('Tu navegador se quedó sin memoria'))
  igual('otro error, con su motivo', explicar(new Error('El Storage contestó 503'), vence, nada, martes),
    'No se pudo armar: el Storage contestó 503. Probá de nuevo; si vuelve a pasar, avisale a Valentina respondiendo su mail.')
  igual('vencieron con cadenas ya armadas: que las baje con su botón',
    explicar(new LinkRechazado(''), vence, { armadas: ['Disco', 'Devoto', 'Géant'], algoBajado: true }, martesQueViene),
    `Los links de esta semana ya vencieron (duran 7 días). ${PEDILE_LOS_NUEVOS} Lo que ya se armó (Disco, Devoto y Géant) lo podés `
    + 'bajar igual con su botón, sin volver a bajar nada.')
}

async function pruebasLoQueQueda() {
  console.log('lo que queda en la pestaña (cada pedido es transferencia del plan gratis)')
  const m = manifiesto()
  const [devoto, geant] = m.cadenas
  const nada = new AbortController().signal
  const s = storage()
  const d = new Descargas(m, s.traer, sinPausa)
  const avisos: Avance[] = []
  const todo = await d.descargar(m.cadenas, true, nada, a => avisos.push(a))
  igual('«Descargar todo» baja cada parte una vez', s.pedidos, [PARTE_1, PARTE_2, GEANT])
  igual('y entrega el .zip de la semana', todo.nombre, 'Precios competencia 2026-12-07.zip')
  const zip = await aBytes(todo.blob)
  const e = leerZip(zip)
  igual('con un Excel por cadena', [...e.keys()], ['Precios Devoto 2026-12-07.xlsx', 'Precios Géant 2026-12-07.xlsx'])
  const unido = await aBytes(new Blob(await armarExcel('Devoto', m.fecha,
    devoto.partes.map(p => ({ datos: leer(archivoDe(p.url)), filas: p.filas, sucursales: p.sucursales })))))
  const enElZip = bytesDe(zip, e.get('Precios Devoto 2026-12-07.xlsx')!)
  ok('Devoto, el que arma armarExcel con sus partes', Buffer.from(enElZip).equals(Buffer.from(unido)))
  ok('con su CRC bien', crc32(enElZip) === e.get('Precios Devoto 2026-12-07.xlsx')!.crc)
  igual('los avisos: cada parte que baja y el .zip', [...new Set(avisos.map(a => a.texto))],
    ['Uniendo Devoto: parte 1 de 2…', 'Uniendo Devoto: parte 2 de 2…', 'Bajando Géant…', 'Armando el .zip…'])
  igual('el avance cuenta todo lo que bajó', avisos[avisos.length - 1].hechos, [PARTE_1, PARTE_2, GEANT].reduce((n, a) => n + leer(a).byteLength, 0))

  // Lo que encontró la revisión: cada intento volvía a bajar todo (~160 MB).
  const solo = await d.descargar([geant], false, nada, () => {})
  igual('una cadena después de «todo»: no le pide nada al Storage', s.pedidos.length, 3)
  ok('y es la parte tal cual, con el nombre con tilde', Buffer.from(await aBytes(solo.blob)).equals(Buffer.from(leer(GEANT)))
    && solo.nombre === 'Precios Géant 2026-12-07.xlsx')
  const otraVez = await d.descargar(m.cadenas, true, nada, () => {})
  igual('«todo» otra vez: tampoco', s.pedidos.length, 3)
  ok('y entrega lo mismo', Buffer.from(bytesDe(await aBytes(otraVez.blob), leerZip(await aBytes(otraVez.blob)).get('Precios Devoto 2026-12-07.xlsx')!))
    .equals(Buffer.from(unido)))

  const conMb: Manifiesto = { ...m, cadenas: m.cadenas.map(c => ({ ...c, partes: c.partes.map(p => ({ ...p, mb: 10 })) })) }
  const conPeso = new Descargas(conMb, storage().traer, sinPausa)
  igual('lo que falta bajar, según el manifiesto', conPeso.faltaBajar(conMb.cadenas), 30 * 1024 * 1024)
  await conPeso.descargar([conMb.cadenas[0]], false, nada, () => {})
  igual('después de bajar Devoto, falta solo Géant', conPeso.faltaBajar(conMb.cadenas), 10 * 1024 * 1024)

  console.log('si falla una cadena, se guarda lo que salió y el próximo intento baja solo lo que falta')
  {
    const s2 = storage((archivo, vez) => (archivo === GEANT && vez === 1 ? 'sin-red' : undefined))
    const d2 = new Descargas(m, s2.traer, sinPausa)
    await falla('se corta la conexión con Géant, la última', () => d2.descargar(m.cadenas, true, nada, () => {}), e => e instanceof SinConexion)
    igual('Devoto quedó armado', d2.queda(), { armadas: ['Devoto'], algoBajado: true })
    s2.pedidos.length = 0
    const listo = await d2.descargar(m.cadenas, true, nada, () => {})
    igual('al probar de nuevo, baja solo Géant', s2.pedidos, [GEANT])
    igual('y entrega el .zip entero', [...leerZip(await aBytes(listo.blob)).keys()], ['Precios Devoto 2026-12-07.xlsx', 'Precios Géant 2026-12-07.xlsx'])
  }
  {
    const s3 = storage(archivo => (archivo === GEANT ? 403 : undefined))
    const d3 = new Descargas(m, s3.traer, sinPausa)
    let error: unknown
    try { await d3.descargar(m.cadenas, true, nada, () => {}) } catch (e) { error = e }
    ok('vencieron a mitad (Géant da 403)', error instanceof LinkRechazado)
    ok('el mensaje dice que Devoto se puede bajar igual', explicar(error, m.vence, d3.queda(), Date.UTC(2026, 11, 15)).includes(
      'Lo que ya se armó (Devoto) lo podés bajar igual con su botón'))
    s3.pedidos.length = 0
    await d3.descargar([devoto], false, nada, () => {})
    igual('y bajarlo no le pide nada al Storage', s3.pedidos, [])
  }
  {
    const s4 = storage((archivo, vez) => (archivo === PARTE_2 && vez === 1 ? new Uint8Array(200) : undefined))
    const d4 = new Descargas(m, s4.traer, sinPausa)
    await falla('una parte que llegó como cualquier cosa: no se puede unir', () => d4.descargar([devoto], false, nada, () => {}),
      e => e instanceof Error && e.message.startsWith('La parte 2 de Devoto'))
    igual('no se queda con las partes de Devoto (una no servía)', d4.queda(), { armadas: [], algoBajado: false })
    s4.pedidos.length = 0
    await d4.descargar([devoto], false, nada, () => {})
    igual('al probar de nuevo, las vuelve a bajar', s4.pedidos, [PARTE_1, PARTE_2])
  }
}

async function pruebasCancelar() {
  console.log('Cancelar')
  const m = manifiesto()
  {
    // Cancelar mientras baja la parte 2 de Devoto: la parte 1 queda en la pestaña.
    const c = new AbortController()
    const s = storage(archivo => (archivo === PARTE_2 && !c.signal.aborted ? senal => new Response(cuerpoQueSeCorta(leer(PARTE_2), senal)) : undefined))
    const d = new Descargas(m, s.traer, sinPausa)
    let despues = 0
    const parte1 = leer(PARTE_1).byteLength
    await falla('Cancelar mientras baja: termina con el error de la señal', () => d.descargar(m.cadenas, true, c.signal, a => {
      if (c.signal.aborted) despues++
      if (a.texto === 'Uniendo Devoto: parte 2 de 2…' && a.hechos > parte1) c.abort()
    }), cancelado)
    igual('y no avisa nada después', despues, 0)
    igual('la parte 1 quedó en la pestaña', d.queda(), { armadas: [], algoBajado: true })
    s.pedidos.length = 0
    await d.descargar(m.cadenas, true, new AbortController().signal, () => {})
    igual('al volver a tocar el botón, no la vuelve a bajar', s.pedidos, [PARTE_2, GEANT])
  }
  // Lo que encontró la revisión: con Cancelar mientras se calculaba el CRC de una cadena (entre que termina de
  // bajarla y empieza la siguiente), lo que seguía corriendo avisaba «Bajando Géant…» o «Armando el .zip…» y la
  // pantalla volvía a «trabajando», con los botones deshabilitados.
  for (const [cuando, cadena] of [['durante el CRC de Devoto (no es la última)', 'Devoto'], ['durante el CRC de Géant (la última)', 'Géant']]) {
    const c = new AbortController()
    let ultimo = ''
    const avisosDespues: string[] = []
    // La pausa entre pedazos del CRC: ahí toca Cancelar la persona.
    const d = new Descargas(m, storage().traer, async () => { if (ultimo.includes(cadena)) c.abort() })
    await falla(`Cancelar ${cuando}: termina con el error de la señal`, () => d.descargar(m.cadenas, true, c.signal, a => {
      if (c.signal.aborted) avisosDespues.push(a.texto)
      ultimo = a.texto
    }), cancelado)
    igual(`  y no avisa nada después (la pantalla queda en «nada»)`, avisosDespues, [])
  }
  {
    // Lo que se termina de armar después de Cancelar no se pierde: el próximo intento no lo vuelve a bajar.
    const c = new AbortController()
    const s = storage()
    const d = new Descargas(m, s.traer, async () => { c.abort() })
    await falla('Cancelar en el CRC de Devoto', () => d.descargar(m.cadenas, true, c.signal, () => {}), cancelado)
    s.pedidos.length = 0
    await d.descargar(m.cadenas, true, new AbortController().signal, () => {})
    igual('al volver a tocar el botón, baja solo Géant', s.pedidos, [GEANT])
  }
}

async function main() {
  await pruebasBajar()
  await pruebasSemana()
  pruebasExplicar()
  await pruebasLoQueQueda()
  await pruebasCancelar()
  if (fallos) {
    console.log(`\n${fallos} prueba(s) fallaron`)
    process.exit(1)
  }
  console.log('\nTodas las pruebas de la descarga pasaron')
}

main().catch(e => { console.error(e); process.exit(1) })
