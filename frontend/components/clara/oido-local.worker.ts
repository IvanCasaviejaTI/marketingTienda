/// <reference lib="webworker" />
/**
 * El oído local de Clara (03/12/2026): pasa a texto, dentro del navegador,
 * lo que dijo la persona. Ivan: «hacelo con el modelo abierto obvio».
 *
 * - El modelo: Whisper base multilingüe cuantizado (lib/clara/oido-local.ts
 *   dice cuál, en qué revisión y por qué), con transformers.js. Se baja de
 *   Hugging Face la primera vez y queda en la caché del navegador (Cache
 *   API, «transformers-cache»): no se vuelve a bajar.
 * - El motor: ONNX Runtime para WebAssembly, del mismo sitio. También queda
 *   en la caché («clara-oido-motor»). Sin hilos (harían falta los
 *   encabezados de aislamiento, que no tiene la plataforma) y sin WebGPU:
 *   con este modelo, en Firefox, WebGPU tardaba 37 s por frase y WebAssembly
 *   1,8 s (medido el 03/12/2026); para que WebGPU valga la pena habría que
 *   bajar otro modelo, de más de 200 MB.
 * - transformers.js se importa recién acá, con import dinámico: el resto de
 *   la plataforma (y /clara en Chrome o Edge) no lo carga nunca.
 * - Lo que oye no sale de la computadora: el audio llega del hilo de la
 *   página y vuelve solo el texto.
 */
import {
  CACHE_DEL_MODELO, CACHE_DEL_MOTOR, MODELO_DEL_OIDO, MOTOR_DEL_OIDO, avanzar, bajoTodo, descargaNueva, fijarRevision,
  limpiarLoQueEntendio, motivoDelError,
  type MensajeDelOido, type PedidoAlOido,
} from '@/lib/clara/oido-local'

type Resultado = { text: string } | Array<{ text: string }>
type Reconocedor = (audio: Float32Array, opciones: Record<string, unknown>) => Promise<Resultado>

const yo = self as unknown as DedicatedWorkerGlobalScope
const avisar = (m: MensajeDelOido) => yo.postMessage(m)

let reconocedor: Promise<Reconocedor> | null = null
// Para avisar «ya casi» cuando bajó todo (una sola vez).
let descarga = descargaNueva()
let avisoCargando = false

function avance(archivo: string, cargado: number) {
  avisar({ tipo: 'progreso', archivo, cargado })
  descarga = avanzar(descarga, archivo, cargado)
  if (!avisoCargando && bajoTodo(descarga)) {
    avisoCargando = true
    avisar({ tipo: 'cargando' })
  }
}

/** Lee una respuesta entera, avisando cuánto lleva. */
async function leerConAvance(r: Response, alAvanzar: (cargado: number) => void): Promise<ArrayBuffer> {
  if (!r.body) return r.arrayBuffer()
  const lector = r.body.getReader()
  const trozos: Uint8Array[] = []
  let cargado = 0
  for (;;) {
    const { done, value } = await lector.read()
    if (done) break
    trozos.push(value)
    cargado += value.byteLength
    alAvanzar(cargado)
  }
  const todo = new Uint8Array(cargado)
  let en = 0
  for (const t of trozos) {
    todo.set(t, en)
    en += t.byteLength
  }
  return todo.buffer
}

/** El .wasm del motor: de la caché si ya está; si no, se baja y se guarda (y se borra el de otra versión). */
async function elMotor(url: string): Promise<ArrayBuffer> {
  const archivo = MOTOR_DEL_OIDO.wasm.archivo
  let cache: Cache | undefined
  try {
    cache = await caches.open(CACHE_DEL_MOTOR)
  } catch {
    // Sin caché (una ventana privada): se baja igual, cada vez.
  }
  const guardado = await cache?.match(url).catch(() => undefined)
  if (guardado) {
    const datos = await guardado.arrayBuffer()
    avance(archivo, datos.byteLength)
    return datos
  }
  const r = await fetch(url)
  if (!r.ok) throw new Error(`No se pudo bajar el motor del oído (HTTP ${r.status})`)
  const datos = await leerConAvance(r, cargado => avance(archivo, cargado))
  try {
    await cache?.put(url, new Response(datos.slice(0), { headers: { 'Content-Type': 'application/wasm' } }))
    for (const viejo of (await cache?.keys()) ?? []) if (viejo.url !== url) await cache?.delete(viejo)
  } catch {
    // Sin lugar en la caché: anda igual, la próxima vez lo vuelve a bajar.
  }
  return datos
}

/** La dirección de un archivo del modelo, siempre en la revisión fija. */
function enLaRevision(url: string | URL | Request): string {
  return fijarRevision(typeof url === 'string' ? url : url instanceof URL ? url.href : url.url)
}

async function preparar(motor: { wasm: string; mjs: string }): Promise<Reconocedor> {
  const [binario, tf] = await Promise.all([elMotor(motor.wasm), import('@huggingface/transformers')])
  const { env, AutoProcessor, AutoTokenizer, WhisperForConditionalGeneration, AutomaticSpeechRecognitionPipeline } = tf
  env.allowLocalModels = false
  // Todo en la revisión fija, también lo que transformers.js 4.3.2 pide sin
  // revisión (si existe tokenizer_config.json, lo mira en «main»): la caché y
  // la red ven la misma dirección. Así, con todo guardado, no sale a la red
  // (anda aunque Hugging Face no esté) y nunca baja nada de otra versión.
  env.useBrowserCache = false
  env.useCustomCache = true
  env.customCache = {
    match: async (clave: string | Request) => (await caches.open(CACHE_DEL_MODELO)).match(enLaRevision(clave)),
    put: async (clave: string | Request, respuesta: Response) => (await caches.open(CACHE_DEL_MODELO)).put(enLaRevision(clave), respuesta),
  }
  env.fetch = (url: string | URL | Request, init?: RequestInit) => fetch(enLaRevision(url), init)
  // El motor ya lo trae este worker (y lo guarda él): transformers.js no lo
  // tiene que bajar de un CDN ni armarlo como blob: (la CSP no deja).
  env.useWasmCache = false
  const wasm = env.backends.onnx.wasm!
  wasm.wasmPaths = { mjs: motor.mjs }
  wasm.wasmBinary = binario
  wasm.numThreads = 1
  wasm.proxy = false
  const opciones = {
    revision: MODELO_DEL_OIDO.revision,
    progress_callback: (p: { status: string; file?: string; loaded?: number }) => {
      if (p.status === 'progress' && p.file && typeof p.loaded === 'number') avance(p.file, p.loaded)
    },
  }
  const [tokenizer, processor, model] = await Promise.all([
    AutoTokenizer.from_pretrained(MODELO_DEL_OIDO.id, opciones),
    AutoProcessor.from_pretrained(MODELO_DEL_OIDO.id, opciones),
    WhisperForConditionalGeneration.from_pretrained(MODELO_DEL_OIDO.id, {
      ...opciones,
      device: 'wasm',
      dtype: { encoder_model: 'q8', decoder_model_merged: 'q8' },
    }),
  ])
  const asr = new AutomaticSpeechRecognitionPipeline({ task: 'automatic-speech-recognition', model, tokenizer, processor })
  return (audio, o) => asr(audio, o) as Promise<Resultado>
}

yo.onmessage = async ({ data }: MessageEvent<PedidoAlOido>) => {
  if (data.tipo === 'preparar') {
    if (reconocedor) return
    reconocedor = preparar(data.motor)
    reconocedor.then(
      () => avisar({ tipo: 'listo' }),
      e => {
        const detalle = String(e?.message ?? e)
        // Si falló antes de bajar todo, es de la descarga (salvo que el error diga que es del equipo).
        avisar({ tipo: 'no_pudo', motivo: motivoDelError(detalle, avisoCargando), detalle })
      },
    )
    return
  }
  if (data.tipo === 'transcribir') {
    try {
      if (!reconocedor) throw new Error('El oído no está preparado')
      const reconocer = await reconocedor
      const desde = performance.now()
      const r = await reconocer(data.muestras, { language: 'spanish', task: 'transcribe' })
      const texto = Array.isArray(r) ? r.map(x => x.text).join(' ') : r.text
      avisar({ tipo: 'texto', id: data.id, texto: limpiarLoQueEntendio(texto), ms: Math.round(performance.now() - desde) })
    } catch (e) {
      avisar({ tipo: 'fallo', id: data.id, detalle: String((e as Error)?.message ?? e) })
    }
  }
}
