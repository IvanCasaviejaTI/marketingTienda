'use strict'
/**
 * Los oídos de Clara que viven en la página (03/12/2026), fuera del
 * navegador: el que graba (useOidoQueGraba) y el oído local (useOidoLocal),
 * con un React de prueba (react-de-prueba.js) y un navegador falso
 * (micrófono, MediaRecorder, AudioContext, Worker, la caché y el reloj).
 *
 *     npm run test:clara   (corre después de lib/clara/clara.test.ts)
 *
 * Lo que se cuida: que no baje nada sin un toque, que primero mire el
 * micrófono, que al pausar o al irse no quede ningún micrófono prendido ni
 * el worker vivo (también si se pausa y se vuelve mientras se prepara el
 * oído o mientras pasa a texto), que una descarga colgada no quede colgada y
 * que la CSP deje bajar el modelo de donde lo manda Hugging Face.
 *
 * Los .ts se cargan tal cual, pasados a CommonJS al vuelo con TypeScript;
 * `react` es el de prueba y `@/lib/api`, uno que no manda nada.
 */
const path = require('path')
const fs = require('fs')
const Module = require('module')
const { pathToFileURL } = require('url')
const ts = require('typescript')

const FRONT = path.resolve(__dirname, '..', '..')
// Lo que en el navegador es la dirección del módulo (el worker y el motor se arman con ella).
const DIRECCION_DEL_MODULO = 'https://core.example/_next/static/chunks/prueba.js'

require.extensions['.ts'] = (mod, archivo) => {
  const { outputText } = ts.transpileModule(fs.readFileSync(archivo, 'utf8'), {
    fileName: archivo,
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, esModuleInterop: true },
  })
  mod._compile(outputText.replace(/import\.meta\.url/g, JSON.stringify(DIRECCION_DEL_MODULO)), archivo)
}

const FALSOS = {
  react: require('./react-de-prueba.js'),
  '@/lib/api': { claraApi: { escuchar: () => Promise.reject(new Error('el oído local no manda audio al servidor')) } },
}
for (const [nombre, exportado] of Object.entries(FALSOS)) {
  const m = new Module(`falso:${nombre}`)
  m.exports = exportado
  m.loaded = true
  require.cache[`falso:${nombre}`] = m
}
const resolver = Module._resolveFilename
Module._resolveFilename = function (pedido, padre, ...resto) {
  if (pedido in FALSOS) return `falso:${pedido}`
  if (pedido.startsWith('@/')) {
    const base = path.join(FRONT, pedido.slice(2))
    for (const ext of ['.ts', '.tsx', '/index.ts']) if (fs.existsSync(base + ext)) return base + ext
  }
  return resolver.call(this, pedido, padre, ...resto)
}

// ---------------------------------------------------------------------------
// El navegador falso
// ---------------------------------------------------------------------------

/** El reloj: los setTimeout y setInterval corren cuando la prueba hace pasar el tiempo. */
const reloj = { ahora: 0, tareas: [], ultima: 0 }
globalThis.setTimeout = (fn, ms = 0, ...args) => {
  const id = ++reloj.ultima
  reloj.tareas.push({ id, cuando: reloj.ahora + Math.max(0, Number(ms) || 0), fn: () => fn(...args) })
  return id
}
globalThis.setInterval = (fn, ms = 0) => {
  const id = ++reloj.ultima
  const cada = Math.max(1, Number(ms) || 0)
  reloj.tareas.push({ id, cuando: reloj.ahora + cada, cada, fn })
  return id
}
globalThis.clearTimeout = id => { reloj.tareas = reloj.tareas.filter(t => t.id !== id) }
globalThis.clearInterval = globalThis.clearTimeout
Object.defineProperty(globalThis, 'performance', { configurable: true, writable: true, value: { now: () => reloj.ahora } })

/** Deja correr lo que quedó esperando (promesas, el micrófono, el worker). */
async function vaciar() {
  for (let i = 0; i < 30; i++) await new Promise(r => setImmediate(r))
}

/** Hace pasar `ms` del reloj, corriendo en orden lo que toque. */
async function pasar(ms) {
  const hasta = reloj.ahora + ms
  for (;;) {
    await vaciar()
    const proxima = reloj.tareas.filter(t => t.cuando <= hasta).sort((a, b) => a.cuando - b.cuando || a.id - b.id)[0]
    if (!proxima) break
    reloj.ahora = proxima.cuando
    if (proxima.cada) proxima.cuando += proxima.cada
    else reloj.tareas = reloj.tareas.filter(t => t !== proxima)
    proxima.fn()
  }
  reloj.ahora = hasta
  await vaciar()
}

const nav = {
  /** 'hay', 'no_hay' (NotFoundError) o 'sin_permiso' (NotAllowedError). */
  microfono: 'hay',
  abiertos: [],
  grabadores: [],
  contextos: [],
  workers: [],
  /** El volumen que mide el analizador (RMS). */
  nivel: 0.001,
}

globalThis.window = globalThis
globalThis.self = globalThis
Object.defineProperty(globalThis, 'location', { configurable: true, writable: true, value: { href: 'https://core.example/clara' } })
Object.defineProperty(globalThis, 'navigator', {
  configurable: true,
  value: {
    userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:161.0) Gecko/20100101 Firefox/161.0',
    mediaDevices: {
      getUserMedia: async () => {
        if (nav.microfono === 'no_hay') throw Object.assign(new Error('No hay micrófono'), { name: 'NotFoundError' })
        if (nav.microfono === 'sin_permiso') throw Object.assign(new Error('Sin permiso'), { name: 'NotAllowedError' })
        const pista = { readyState: 'live', stop() { this.readyState = 'ended' } }
        const flujo = { id: `mic${nav.abiertos.length + 1}`, pista, getTracks: () => [pista] }
        nav.abiertos.push(flujo)
        return flujo
      },
    },
  },
})

globalThis.MediaRecorder = class {
  static isTypeSupported(tipo) { return tipo.startsWith('audio/ogg') }
  constructor(flujo) {
    this.flujo = flujo
    this.state = 'inactive'
    nav.grabadores.push(this)
  }
  start() { this.state = 'recording' }
  stop() {
    if (this.state === 'inactive') return
    this.state = 'inactive'
    this.ondataavailable?.({ data: new Blob(['audio']) })
    this.onstop?.()
  }
}

globalThis.AudioContext = class {
  constructor() {
    this.state = 'running'
    nav.contextos.push(this)
  }
  resume() { return Promise.resolve() }
  close() {
    this.state = 'closed'
    return Promise.resolve()
  }
  createMediaStreamSource() { return { connect() {} } }
  createAnalyser() { return { fftSize: 1024, getFloatTimeDomainData(datos) { datos.fill(nav.nivel) } } }
  async decodeAudioData() {
    return { duration: 1, sampleRate: 16_000, numberOfChannels: 1, getChannelData: () => new Float32Array(16_000) }
  }
}

globalThis.Worker = class {
  constructor(url, opciones) {
    this.url = String(url)
    this.opciones = opciones
    this.pedidos = []
    this.cerrado = false
    nav.workers.push(this)
  }
  postMessage(pedido) { this.pedidos.push(pedido) }
  terminate() { this.cerrado = true }
  /** Lo que avisa el worker a la página. */
  avisar(mensaje) { this.onmessage?.({ data: mensaje }) }
}

// Sin nada guardado en la caché del navegador.
globalThis.caches = { has: async () => false, open: async () => ({ keys: async () => [] }) }

function reiniciar() {
  reloj.ahora = 0
  reloj.tareas = []
  nav.microfono = 'hay'
  nav.abiertos = []
  nav.grabadores = []
  nav.contextos = []
  nav.workers = []
  nav.nivel = 0.001
}

const vivos = () => nav.abiertos.filter(f => f.pista.readyState === 'live').map(f => f.id)
const grabando = () => nav.grabadores.filter(g => g.state === 'recording').length

// ---------------------------------------------------------------------------
// Los hooks
// ---------------------------------------------------------------------------

const React = require('./react-de-prueba.js')
const { useOidoQueGraba } = require('./useOidoQueGraba.ts')
const { useOidoLocal } = require('./useOidoLocal.ts')
const { BYTES_TOTALES } = require('../../lib/clara/oido-local.ts')

/** Un oído local de mentira, para el que graba: la prueba decide cuándo termina de prepararse y qué entendió. */
function localFalso(fase = 'sin_empezar') {
  let terminar
  const preparacion = new Promise(r => { terminar = r })
  const local = {
    fase: { fase },
    faltan: fase === 'listo' ? 0 : BYTES_TOTALES,
    preparaciones: 0,
    entendidos: [],
    preparar() {
      local.preparaciones++
      return preparacion
    },
    terminarDePreparar(ok) {
      local.fase = ok ? { fase: 'listo' } : { fase: 'no_pudo', motivo: 'descarga' }
      terminar(ok)
    },
    transcribir: () => new Promise(r => local.entendidos.push(r)),
  }
  return local
}

/** El oído que graba montado, con el oído local de mentira. */
function montarElQueGraba(local) {
  const pausas = []
  const turnos = []
  const comp = React.montar(useOidoQueGraba)
  const props = escuchar => ({
    escuchar, quien: 'local', local,
    alTurno: texto => { turnos.push(texto); return true },
    alPausa: motivo => pausas.push(motivo),
  })
  let oido = null
  const dibujar = escuchar => { oido = comp.render(props(escuchar)); return oido }
  return { comp, pausas, turnos, dibujar, oido: () => oido }
}

let fallos = 0
function ok(nombre, cond, detalle = '') {
  if (cond) console.log(`  ok    ${nombre}`)
  else {
    fallos++
    console.log(`  FALLA ${nombre}${detalle ? ' — ' + detalle : ''}`)
  }
}
const pruebas = []
const prueba = (nombre, fn) => pruebas.push({ nombre, fn })

// --- El que graba (con el oído local) ---

prueba('sin un toque no prepara el oído ni abre el micrófono', async () => {
  const local = localFalso()
  const g = montarElQueGraba(local)
  g.dibujar(false)
  await pasar(5_000)
  ok('no preparó el oído local', local.preparaciones === 0, `lo preparó ${local.preparaciones} veces`)
  ok('no abrió el micrófono', nav.abiertos.length === 0)
  g.comp.desmontar()
})

prueba('sin micrófono no prepara el oído (no baja nada)', async () => {
  nav.microfono = 'no_hay'
  const local = localFalso()
  const g = montarElQueGraba(local)
  g.dibujar(true)
  await pasar(300)
  const oido = g.dibujar(true)
  ok('no preparó el oído local', local.preparaciones === 0)
  ok('dice que no encuentra el micrófono', oido.problema === 'sin_microfono', `problema: ${oido.problema}`)
  ok('se pausó', g.pausas.join() === 'error', `pausas: ${g.pausas}`)
  g.comp.desmontar()
})

prueba('primero mira el micrófono, lo suelta y después prepara', async () => {
  const local = localFalso()
  const g = montarElQueGraba(local)
  g.dibujar(true)
  await pasar(300)
  const oido = g.dibujar(true)
  ok('mientras se prepara: «preparando», sin punto rojo', oido.etapa === 'preparando' && !oido.escuchando)
  ok('preparó el oído una vez', local.preparaciones === 1)
  ok('el micrófono de prueba ya está cerrado', vivos().length === 0, `vivos: ${vivos()}`)
  local.terminarDePreparar(true)
  await pasar(0)
  const listo = g.dibujar(true)
  ok('listo: escucha con un micrófono y un grabador', listo.escuchando && vivos().length === 1 && grabando() === 1,
    `vivos: ${vivos()}, grabando: ${grabando()}`)
  g.comp.desmontar()
  ok('al irse de la página: ningún micrófono ni grabador', vivos().length === 0 && grabando() === 0)
  ok('…y el contexto de audio, cerrado', nav.contextos.every(c => c.state === 'closed'))
})

prueba('pausa mientras se prepara: al terminar no abre el micrófono', async () => {
  const local = localFalso()
  const g = montarElQueGraba(local)
  g.dibujar(true)
  await pasar(300)
  g.dibujar(false)
  await pasar(100)
  local.terminarDePreparar(true)
  await pasar(1_000)
  ok('ningún micrófono prendido', vivos().length === 0, `vivos: ${vivos()}`)
  ok('ningún grabador', grabando() === 0)
  g.comp.desmontar()
})

prueba('pausa y vuelta mientras se prepara: un solo micrófono, y se apaga al pausar', async () => {
  const local = localFalso()
  const g = montarElQueGraba(local)
  g.dibujar(true)
  await pasar(300)
  // «Dejar de escuchar» mientras baja el modelo…
  g.dibujar(false)
  await pasar(50)
  // …y otra vez «Hablar con Clara»: la página llama a empezar() en el toque y pasa a «escuchando».
  g.oido().empezar()
  g.dibujar(true)
  await pasar(400)
  local.terminarDePreparar(true)
  await pasar(200)
  g.dibujar(true)
  ok('listo: un solo micrófono y un solo grabador', vivos().length === 1 && grabando() === 1,
    `vivos: ${vivos()}, grabando: ${grabando()}`)
  g.dibujar(false)
  await pasar(100)
  ok('después de «Dejar de escuchar»: ningún micrófono ni grabador', vivos().length === 0 && grabando() === 0,
    `vivos: ${vivos()}, grabando: ${grabando()}`)
  g.comp.desmontar()
  ok('después de irse: tampoco', vivos().length === 0 && grabando() === 0, `vivos: ${vivos()}, grabando: ${grabando()}`)
})

prueba('pestaña oculta mientras se prepara y vuelta: un solo micrófono', async () => {
  const local = localFalso()
  const g = montarElQueGraba(local)
  g.dibujar(true)
  await pasar(300)
  // OCULTA: la página llama a cancelar() y el estado deja de ser «escuchando».
  g.oido().cancelar()
  g.dibujar(false)
  await pasar(5_000)
  g.oido().empezar()
  g.dibujar(true)
  await pasar(400)
  local.terminarDePreparar(true)
  await pasar(200)
  ok('un solo micrófono y un solo grabador', vivos().length === 1 && grabando() === 1, `vivos: ${vivos()}, grabando: ${grabando()}`)
  g.comp.desmontar()
  ok('al irse, ninguno', vivos().length === 0 && grabando() === 0)
})

prueba('pausa y vuelta mientras pasa a texto: lo de antes no se manda', async () => {
  const local = localFalso('listo')
  const g = montarElQueGraba(local)
  g.dibujar(true)
  await pasar(300)
  ok('escucha', g.dibujar(true).escuchando && vivos().length === 1)
  // Habla un segundo y se calla: termina el turno y lo pasa a texto.
  nav.nivel = 0.1
  await pasar(1_000)
  ok('oye la voz', g.dibujar(true).etapa === 'oyendo')
  nav.nivel = 0.001
  await pasar(1_500)
  ok('pasa a texto lo que oyó', g.dibujar(true).etapa === 'transcribiendo' && local.entendidos.length === 1)
  // Mientras lo pasa a texto, «Dejar de escuchar» y otra vez «Hablar con Clara».
  g.dibujar(false)
  await pasar(50)
  g.oido().empezar()
  g.dibujar(true)
  await pasar(400)
  local.entendidos[0]('¿Qué tareas tengo para hoy?')
  await pasar(100)
  ok('lo que dijo antes de pausar no se manda', g.turnos.length === 0, `turnos: ${JSON.stringify(g.turnos)}`)
  ok('sigue escuchando con un micrófono y un grabador', vivos().length === 1 && grabando() === 1,
    `vivos: ${vivos()}, grabando: ${grabando()}`)
  g.comp.desmontar()
  ok('al irse, ninguno', vivos().length === 0 && grabando() === 0)
})

// --- El oído local ---

/** El oído local montado. */
function montarElLocal() {
  const comp = React.montar(useOidoLocal)
  let oido = null
  const dibujar = (enUso = true) => { oido = comp.render(enUso); return oido }
  return { comp, dibujar, oido: () => oido }
}

/** Si la promesa ya terminó, con qué; si no, 'esperando'. */
async function comoVa(promesa) {
  let r = 'esperando'
  promesa.then(v => { r = v })
  await vaciar()
  return r
}

const ENC = 'onnx/encoder_model_quantized.onnx'

prueba('al entrar no crea el worker: solo mira cuánto falta bajar', async () => {
  const l = montarElLocal()
  l.dibujar()
  await pasar(1_000)
  const oido = l.dibujar()
  ok('ningún worker', nav.workers.length === 0)
  ok('sabe cuánto falta (sin nada guardado, todo)', oido.faltan === BYTES_TOTALES, `faltan: ${oido.faltan}`)
  l.comp.desmontar()
})

prueba('preparar muchas veces: un solo worker y un solo pedido', async () => {
  const l = montarElLocal()
  l.dibujar()
  const a = l.oido().preparar()
  const b = l.oido().preparar()
  ok('la misma promesa', a === b)
  ok('un worker de módulo', nav.workers.length === 1 && nav.workers[0].opciones?.type === 'module')
  ok('un pedido de preparar', nav.workers[0].pedidos.filter(p => p.tipo === 'preparar').length === 1)
  l.comp.desmontar()
})

prueba('al irse de la página, el worker se cierra', async () => {
  const l = montarElLocal()
  l.dibujar()
  void l.oido().preparar()
  l.comp.desmontar()
  ok('cerrado', nav.workers[0].cerrado)
})

prueba('listo: avisa true y pasa a texto', async () => {
  const l = montarElLocal()
  l.dibujar()
  const p = l.oido().preparar()
  const w = nav.workers[0]
  w.avisar({ tipo: 'progreso', archivo: ENC, cargado: 1_000_000 })
  w.avisar({ tipo: 'cargando' })
  w.avisar({ tipo: 'listo' })
  ok('preparar da true', (await comoVa(p)) === true)
  ok('fase: listo', l.dibujar().fase.fase === 'listo')
  const texto = l.oido().transcribir(new Float32Array(16))
  const pedido = w.pedidos.find(x => x.tipo === 'transcribir')
  w.avisar({ tipo: 'texto', id: pedido.id, texto: 'hola', ms: 5 })
  ok('lo que entendió vuelve', (await comoVa(texto)) === 'hola')
  l.comp.desmontar()
})

prueba('la descarga colgada: a los 30 s sin avanzar, no pudo (la descarga) y cierra el worker', async () => {
  const l = montarElLocal()
  l.dibujar()
  const p = l.oido().preparar()
  const w = nav.workers[0]
  w.avisar({ tipo: 'progreso', archivo: ENC, cargado: 1_000_000 })
  await pasar(29_000)
  ok('a los 29 s sigue esperando', (await comoVa(p)) === 'esperando')
  await pasar(1_500)
  ok('a los 30 s: no pudo', (await comoVa(p)) === false)
  const fase = l.dibujar().fase
  ok('…por la descarga (pide recargar)', fase.fase === 'no_pudo' && fase.motivo === 'descarga', JSON.stringify(fase))
  ok('…y el worker, cerrado', w.cerrado)
  l.comp.desmontar()
})

prueba('el worker que nunca avisa nada (no cargó): también corta', async () => {
  const l = montarElLocal()
  l.dibujar()
  const p = l.oido().preparar()
  await pasar(31_000)
  ok('no pudo', (await comoVa(p)) === false)
  l.comp.desmontar()
})

// --- La CSP ---

/** Si una dirección entra en el connect-src (solo lo que usa la plataforma: 'self', esquemas y hosts, con o sin «*.»). */
function dejaConectar(csp, url) {
  const directiva = csp.split(';').map(d => d.trim().split(/\s+/)).find(([nombre]) => nombre === 'connect-src') ?? []
  const { protocol, host } = new URL(url)
  return directiva.slice(1).some(fuente => {
    if (fuente.startsWith("'") || !fuente.includes('://')) return false
    const comodin = fuente.includes('://*.')
    const permitida = new URL(fuente.replace('://*.', '://comodin.'))
    if (permitida.protocol !== protocol) return false
    return comodin ? host.endsWith(permitida.host.slice('comodin'.length)) : host === permitida.host
  })
}

prueba('la CSP deja bajar el modelo de Hugging Face (de su CDN de hoy y de los de antes)', async () => {
  const config = (await import(pathToFileURL(path.join(FRONT, 'next.config.mjs')).href)).default
  const reglas = await config.headers()
  const csp = reglas.find(r => r.source === '/(.*)').headers.find(h => h.key === 'Content-Security-Policy').value
  ok('los .json, de huggingface.co', dejaConectar(csp, 'https://huggingface.co/onnx-community/whisper-base/resolve/x/config.json'))
  // Seguido con curl -L el 03/12/2026: los .onnx redirigen a us.aws.cdn.hf.co; antes, a los otros dos (siguen vivos).
  for (const cdn of ['https://us.aws.cdn.hf.co/xet-bridge-us/abc', 'https://cas-bridge.xethub.hf.co/xet-bridge-us/abc', 'https://cdn-lfs.hf.co/repos/abc']) {
    ok(`los .onnx, de ${new URL(cdn).host}`, dejaConectar(csp, cdn))
  }
  ok('…y no de cualquier lado', !dejaConectar(csp, 'https://hf.co.otro.example/x') && !dejaConectar(csp, 'https://otro.example/x'))
  ok('…ni sin https', !dejaConectar(csp, 'http://us.aws.cdn.hf.co/x'))
  const scripts = csp.split(';').find(d => d.trim().startsWith('script-src')) ?? ''
  ok('ningún script de ahí', !/hf\.co|huggingface/.test(scripts))
})

prueba('mientras avanza no corta, y armando el modelo («ya casi») tampoco', async () => {
  const l = montarElLocal()
  l.dibujar()
  const p = l.oido().preparar()
  const w = nav.workers[0]
  for (let s = 1; s <= 5; s++) {
    await pasar(20_000)
    w.avisar({ tipo: 'progreso', archivo: ENC, cargado: s * 1_000_000 })
  }
  ok('a los 100 s, bajando de a poco, sigue', (await comoVa(p)) === 'esperando')
  w.avisar({ tipo: 'cargando' })
  // Un avance atrasado que llega después de «ya casi» no vuelve a vigilar.
  w.avisar({ tipo: 'progreso', archivo: ENC, cargado: 6_000_000 })
  await pasar(120_000)
  ok('armando el modelo 2 minutos, sigue', (await comoVa(p)) === 'esperando')
  w.avisar({ tipo: 'listo' })
  ok('y queda listo', (await comoVa(p)) === true)
  l.comp.desmontar()
})

;(async () => {
  console.log('\nLos oídos de Clara en la página (hooks)')
  for (const { nombre, fn } of pruebas) {
    reiniciar()
    console.log(`- ${nombre}`)
    try {
      await fn()
    } catch (e) {
      fallos++
      console.log(`  FALLA (tiró) ${e?.stack ?? e}`)
    }
  }
  console.log(fallos ? `\n${fallos} fallaron` : '\nTodo bien')
  process.exit(fallos ? 1 : 0)
})()
